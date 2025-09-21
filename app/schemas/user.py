"""
User schemas for request/response validation.

Key concepts:
1. Pydantic models for data validation
2. Separation of concerns (schemas vs models)
3. Different schemas for different use cases
"""
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime


class UserBase(BaseModel):
    """Base user schema with common fields."""
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50)
    is_active: bool = True


class UserCreate(UserBase):
    """Schema for user creation."""
    password: str = Field(..., min_length=8, max_length=128)


class UserUpdate(BaseModel):
    """Schema for user updates (all fields optional)."""
    email: Optional[EmailStr] = None
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    is_active: Optional[bool] = None


class UserInDB(UserBase):
    """Schema representing user as stored in database."""
    id: int
    hashed_password: str
    is_superuser: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True  # Allows creation from SQLAlchemy models


class User(UserBase):
    """Public user schema (without sensitive data)."""
    id: int
    is_superuser: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserWithOrders(User):
    """User schema with related orders (demonstrates async loading)."""
    orders: List["OrderSummary"] = []

    class Config:
        from_attributes = True


# Token schemas for authentication
class Token(BaseModel):
    """JWT token response."""
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Token payload data."""
    username: Optional[str] = None
