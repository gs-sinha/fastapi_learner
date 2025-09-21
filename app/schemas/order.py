"""
Order schemas demonstrating complex relationships.
"""
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from app.models.order import OrderStatus
from app.schemas.product import ProductSummary


class OrderItemBase(BaseModel):
    """Base order item schema."""
    product_id: int
    quantity: int = Field(..., gt=0)


class OrderItemCreate(OrderItemBase):
    """Schema for creating order items."""
    pass


class OrderItem(OrderItemBase):
    """Order item response schema."""
    id: int
    unit_price: float
    total_price: float
    product: Optional[ProductSummary] = None

    class Config:
        from_attributes = True


class OrderBase(BaseModel):
    """Base order schema."""
    shipping_address: Optional[str] = Field(None, max_length=500)


class OrderCreate(OrderBase):
    """Schema for order creation."""
    items: List[OrderItemCreate] = Field(..., min_items=1)


class OrderUpdate(BaseModel):
    """Schema for order updates."""
    status: Optional[OrderStatus] = None
    shipping_address: Optional[str] = Field(None, max_length=500)


class Order(OrderBase):
    """Order response schema."""
    id: int
    user_id: int
    status: OrderStatus
    total_amount: float
    created_at: datetime
    updated_at: Optional[datetime] = None
    items: List[OrderItem] = []

    class Config:
        from_attributes = True


class OrderSummary(BaseModel):
    """Lightweight order schema for user profiles."""
    id: int
    status: OrderStatus
    total_amount: float
    created_at: datetime

    class Config:
        from_attributes = True


# Forward reference resolution for circular imports
from app.schemas.user import UserWithOrders
OrderSummary.model_rebuild()
