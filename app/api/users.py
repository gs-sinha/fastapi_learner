"""
User endpoints demonstrating async CRUD operations.

Key concepts:
1. Async endpoint handlers
2. Dependency injection
3. Error handling
4. Response models and status codes
5. Authorization patterns
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import (
    get_db, 
    get_current_user, 
    get_current_superuser,
    get_pagination,
    PaginationParams
)
from app.services.user_service import UserService
from app.schemas.user import User, UserCreate, UserUpdate, UserWithOrders
from typing import List, Optional
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=User)
async def get_current_user_profile(
    current_user = Depends(get_current_user)
):
    """
    Get current user profile.
    
    Demonstrates simple authenticated endpoint.
    """
    return current_user


@router.put("/me", response_model=User)
async def update_current_user_profile(
    user_data: UserUpdate,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update current user profile.
    
    Demonstrates async update operations with authentication.
    """
    try:
        updated_user = await UserService.update_user(db, current_user.id, user_data)
        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        logger.info(f"User profile updated: {updated_user.username}")
        return updated_user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user profile: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/me/orders", response_model=UserWithOrders)
async def get_current_user_with_orders(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current user with their orders.
    
    Demonstrates async relationship loading.
    """
    try:
        user_with_orders = await UserService.get_user_with_orders(db, current_user.id)
        if not user_with_orders:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return user_with_orders
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user with orders: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


# Admin endpoints (require superuser privileges)
@router.get("/", response_model=List[User])
async def get_users(
    pagination: PaginationParams = Depends(get_pagination),
    search: Optional[str] = Query(None, description="Search by username or email"),
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all users (admin only).
    
    Demonstrates:
    - Admin authorization
    - Pagination
    - Search functionality
    - Query parameters
    """
    try:
        users = await UserService.get_users(
            db, 
            skip=pagination.skip, 
            limit=pagination.limit,
            search=search
        )
        
        logger.info(f"Admin {current_user.username} fetched users list")
        return users
        
    except Exception as e:
        logger.error(f"Error fetching users: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.post("/", response_model=User, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new user (admin only).
    
    Demonstrates admin-only user creation.
    """
    try:
        user = await UserService.create_user(db, user_data)
        logger.info(f"Admin {current_user.username} created user: {user.username}")
        return user
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/{user_id}", response_model=User)
async def get_user(
    user_id: int,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Get user by ID (admin only).
    
    Demonstrates parameterized routes with authorization.
    """
    try:
        user = await UserService.get_user_by_id(db, user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.put("/{user_id}", response_model=User)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Update user by ID (admin only).
    
    Demonstrates admin user management.
    """
    try:
        updated_user = await UserService.update_user(db, user_id, user_data)
        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        logger.info(f"Admin {current_user.username} updated user: {updated_user.username}")
        return updated_user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete (deactivate) user by ID (admin only).
    
    Demonstrates soft delete operations.
    """
    try:
        success = await UserService.delete_user(db, user_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        logger.info(f"Admin {current_user.username} deleted user ID: {user_id}")
        return {"detail": "User deactivated successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )
