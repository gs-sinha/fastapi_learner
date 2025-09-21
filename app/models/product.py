"""
Product model for demonstrating async database operations.
"""
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base
from typing import Optional


class Product(Base):
    """
    Product model for e-commerce-like functionality.
    
    Demonstrates:
    - Basic async model structure
    - Indexing for performance
    - Relationships in async context
    """
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    description = Column(Text)
    price = Column(Float, nullable=False)
    sku = Column(String, unique=True, index=True, nullable=False)
    category = Column(String, index=True)
    in_stock = Column(Boolean, default=True)
    stock_quantity = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    order_items = relationship("OrderItem", back_populates="product", lazy="select")

    def __repr__(self):
        return f"<Product(id={self.id}, name='{self.name}', price={self.price})>"
