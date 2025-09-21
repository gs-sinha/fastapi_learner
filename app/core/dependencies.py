"""
Dependency injection patterns for FastAPI.

Key concepts:
1. Dependency injection for services
2. Authentication dependencies
3. Database session management
4. Request context management
5. Rate limiting and caching
"""
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_async_session
from app.services.user_service import UserService
from app.services.external_service import external_api_service
from app.core.config import settings
from jose import JWTError, jwt
from typing import Optional, AsyncGenerator
import logging

logger = logging.getLogger(__name__)

# Security scheme for JWT authentication
security = HTTPBearer(auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Database dependency - provides async database session.
    
    This is the core dependency injection pattern in FastAPI.
    The session is automatically managed (created, committed, closed).
    """
    async for session in get_async_session():
        yield session


async def get_external_api_service():
    """
    External API service dependency.
    
    Demonstrates service injection pattern.
    """
    return external_api_service


async def get_request_id(request: Request) -> str:
    """
    Get request ID from middleware.
    
    Useful for logging and tracing in microservices.
    """
    return getattr(request.state, 'request_id', 'unknown')


import time

async def verify_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Optional[str]:
    """
    Verify JWT token and extract username.
    
    This is a reusable dependency for authentication.
    Returns None if no token provided, raises exception for invalid tokens.
    """
    if not credentials:
        return None
    
    try:
        payload = jwt.decode(
            credentials.credentials, 
            settings.secret_key, 
            algorithms=[settings.algorithm]
        )
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return username
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    username: str = Depends(verify_token)
):
    """
    Get current authenticated user.
    
    This dependency combines token verification with user lookup.
    Used for endpoints that require authentication.
    """
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = await UserService.get_user_by_username(db, username)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user


async def get_current_active_user(
    current_user = Depends(get_current_user)
):
    """
    Ensure user is active.
    
    Additional layer of validation for sensitive operations.
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )
    return current_user


async def get_current_superuser(
    current_user = Depends(get_current_user)
):
    """
    Ensure user is a superuser.
    
    Dependency for admin-only endpoints.
    """
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions"
        )
    return current_user


class PaginationParams:
    """
    Pagination dependency class.
    
    Demonstrates custom dependency classes for reusable parameters.
    """
    
    def __init__(self, skip: int = 0, limit: int = 100):
        if skip < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Skip must be non-negative"
            )
        if limit <= 0 or limit > 1000:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Limit must be between 1 and 1000"
            )
        self.skip = skip
        self.limit = limit


async def get_pagination(skip: int = 0, limit: int = 100) -> PaginationParams:
    """
    Pagination dependency function.
    
    Alternative to class-based dependency.
    """
    return PaginationParams(skip, limit)


class SearchParams:
    """Search parameters dependency."""
    
    def __init__(self, search: Optional[str] = None):
        self.search = search.strip() if search else None


async def get_optional_user(
    db: AsyncSession = Depends(get_db),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    """
    Get current user if authenticated, otherwise None.
    
    For endpoints that work differently for authenticated vs anonymous users.
    """
    if not credentials:
        return None
    
    try:
        username = await verify_token(credentials)
        if username:
            return await UserService.get_user_by_username(db, username)
    except HTTPException:
        # Invalid token, but we want to continue as anonymous
        pass
    
    return None


# Rate limiting dependency (simplified version)
class RateLimiter:
    """
    Simple rate limiting dependency.
    
    In production, you'd use Redis or similar for distributed rate limiting.
    """
    
    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.requests = {}  # In production, use Redis
    
    async def __call__(self, request: Request):
        client_ip = request.client.host if request.client else "unknown"
        
        # In production, implement proper sliding window rate limiting
        # This is a simplified example
        current_time = int(time.time() / 60)  # Current minute
        
        if client_ip not in self.requests:
            self.requests[client_ip] = {}
        
        requests_this_minute = self.requests[client_ip].get(current_time, 0)
        
        if requests_this_minute >= self.requests_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded"
            )
        
        self.requests[client_ip][current_time] = requests_this_minute + 1
        
        # Cleanup old entries (keep only current minute)
        self.requests[client_ip] = {current_time: self.requests[client_ip][current_time]}


# Create rate limiter instances
standard_rate_limit = RateLimiter(requests_per_minute=60)
strict_rate_limit = RateLimiter(requests_per_minute=10)
