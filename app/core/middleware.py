"""
Middleware demonstrating microservices patterns.

Key concepts:
1. Request/response lifecycle management
2. Logging and monitoring
3. Performance tracking
4. Security headers
5. CORS handling
"""
import time
import uuid
from fastapi import Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for request/response logging and timing.
    
    This is essential for microservices monitoring and debugging.
    """
    
    async def dispatch(self, request: Request, call_next):
        # Generate unique request ID for tracing
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Log incoming request
        start_time = time.time()
        logger.info(
            f"Request started: {request.method} {request.url.path} "
            f"[ID: {request_id}] [Client: {request.client.host if request.client else 'unknown'}]"
        )
        
        try:
            # Process request
            response = await call_next(request)
            
            # Calculate processing time
            process_time = time.time() - start_time
            
            # Add timing header
            response.headers["X-Process-Time"] = str(process_time)
            response.headers["X-Request-ID"] = request_id
            
            # Log response
            logger.info(
                f"Request completed: {request.method} {request.url.path} "
                f"[ID: {request_id}] [Status: {response.status_code}] "
                f"[Time: {process_time:.4f}s]"
            )
            
            return response
            
        except Exception as e:
            # Log errors with request context
            process_time = time.time() - start_time
            logger.error(
                f"Request failed: {request.method} {request.url.path} "
                f"[ID: {request_id}] [Error: {str(e)}] "
                f"[Time: {process_time:.4f}s]"
            )
            raise


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add security headers.
    
    Important for production microservices security.
    """
    
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        
        # Add security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        return response


class DatabaseSessionMiddleware(BaseHTTPMiddleware):
    """
    Middleware for database session management.
    
    Demonstrates centralized resource management for microservices.
    """
    
    async def dispatch(self, request: Request, call_next):
        # This could be extended to handle database session cleanup,
        # connection monitoring, etc.
        
        try:
            response = await call_next(request)
            return response
        except Exception as e:
            # Here you could add database rollback logic,
            # connection cleanup, etc.
            logger.error(f"Database session error: {e}")
            raise


def setup_cors_middleware(app):
    """
    Configure CORS middleware for cross-origin requests.
    
    Essential for microservices that serve web frontends.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://localhost:8080"],  # React/Vue dev servers
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Process-Time", "X-Request-ID"]
    )


def setup_middleware(app):
    """
    Configure all middleware in the correct order.
    
    Order matters: middleware is processed in LIFO order for requests,
    and FIFO order for responses.
    """
    # Security headers (outermost)
    app.add_middleware(SecurityHeadersMiddleware)
    
    # Request logging and timing
    app.add_middleware(RequestLoggingMiddleware)
    
    # Database session management
    app.add_middleware(DatabaseSessionMiddleware)
    
    # CORS (should be one of the first)
    setup_cors_middleware(app)
    
    logger.info("Middleware configured successfully")
