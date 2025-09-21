"""
User service demonstrating async database operations.

Key async concepts:
1. Service layer pattern for business logic
2. Async database queries with SQLAlchemy
3. Error handling in async context
4. Transaction management
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate
from typing import Optional, List
import logging

logger = logging.getLogger(__name__)


class UserService:
    """
    Async user service handling all user-related database operations.
    
    This demonstrates the service layer pattern commonly used in microservices.
    """

    @staticmethod
    async def create_user(db: AsyncSession, user_data: UserCreate) -> User:
        """
        Create a new user asynchronously.
        
        Key concepts:
        - Async database transaction
        - Password hashing before storage
        - Error handling for unique constraints
        """
        try:
            # Check if user already exists
            existing_user = await UserService.get_user_by_email(db, user_data.email)
            if existing_user:
                raise ValueError("User with this email already exists")
            
            existing_username = await UserService.get_user_by_username(db, user_data.username)
            if existing_username:
                raise ValueError("User with this username already exists")

            # Create new user with hashed password
            hashed_password = User.hash_password(user_data.password)
            db_user = User(
                email=user_data.email,
                username=user_data.username,
                hashed_password=hashed_password,
                is_active=user_data.is_active,
            )
            
            db.add(db_user)
            await db.flush()  # Flush to get ID without committing
            await db.refresh(db_user)  # Refresh to get all fields
            
            logger.info(f"Created user: {db_user.username}")
            return db_user
            
        except Exception as e:
            logger.error(f"Error creating user: {e}")
            raise

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
        """Get user by ID with async query."""
        try:
            stmt = select(User).where(User.id == user_id)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error fetching user by ID {user_id}: {e}")
            raise

    @staticmethod
    async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
        """Get user by email with async query."""
        try:
            stmt = select(User).where(User.email == email)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error fetching user by email {email}: {e}")
            raise

    @staticmethod
    async def get_user_by_username(db: AsyncSession, username: str) -> Optional[User]:
        """Get user by username with async query."""
        try:
            stmt = select(User).where(User.username == username)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error fetching user by username {username}: {e}")
            raise

    @staticmethod
    async def get_users(
        db: AsyncSession, 
        skip: int = 0, 
        limit: int = 100,
        search: Optional[str] = None
    ) -> List[User]:
        """
        Get multiple users with pagination and search.
        
        Demonstrates:
        - Pagination in async queries
        - Dynamic query building
        - Search functionality
        """
        try:
            stmt = select(User)
            
            # Add search filter if provided
            if search:
                search_pattern = f"%{search}%"
                stmt = stmt.where(
                    or_(
                        User.username.ilike(search_pattern),
                        User.email.ilike(search_pattern)
                    )
                )
            
            # Add pagination
            stmt = stmt.offset(skip).limit(limit)
            
            result = await db.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error fetching users: {e}")
            raise

    @staticmethod
    async def get_user_with_orders(db: AsyncSession, user_id: int) -> Optional[User]:
        """
        Get user with related orders using async eager loading.
        
        Key concept: Async relationship loading with selectinload.
        This avoids the N+1 query problem in async context.
        """
        try:
            stmt = (
                select(User)
                .options(selectinload(User.orders))
                .where(User.id == user_id)
            )
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error fetching user with orders: {e}")
            raise

    @staticmethod
    async def update_user(db: AsyncSession, user_id: int, user_data: UserUpdate) -> Optional[User]:
        """
        Update user with async transaction.
        
        Demonstrates partial updates and async transactions.
        """
        try:
            user = await UserService.get_user_by_id(db, user_id)
            if not user:
                return None

            # Update only provided fields
            update_data = user_data.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(user, field, value)

            await db.flush()
            await db.refresh(user)
            
            logger.info(f"Updated user: {user.username}")
            return user
            
        except Exception as e:
            logger.error(f"Error updating user {user_id}: {e}")
            raise

    @staticmethod
    async def delete_user(db: AsyncSession, user_id: int) -> bool:
        """
        Soft delete user (mark as inactive).
        
        In production, you might want hard delete or proper soft delete patterns.
        """
        try:
            user = await UserService.get_user_by_id(db, user_id)
            if not user:
                return False

            user.is_active = False
            await db.flush()
            
            logger.info(f"Deactivated user: {user.username}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting user {user_id}: {e}")
            raise

    @staticmethod
    async def authenticate_user(db: AsyncSession, username: str, password: str) -> Optional[User]:
        """
        Authenticate user with username/password.
        
        Demonstrates async authentication flow.
        """
        try:
            user = await UserService.get_user_by_username(db, username)
            if not user or not user.is_active:
                return None
            
            if not user.verify_password(password):
                return None
            
            return user
            
        except Exception as e:
            logger.error(f"Error authenticating user: {e}")
            raise
