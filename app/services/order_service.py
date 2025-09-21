"""
Order service demonstrating complex async transactions and relationships.

Key concepts:
1. Complex async transactions with multiple models
2. Relationship handling in async context
3. Business logic separation
4. Atomic operations for data consistency
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from app.models.order import Order, OrderItem, OrderStatus
from app.models.product import Product
from app.schemas.order import OrderCreate, OrderUpdate
from app.services.product_service import ProductService
from typing import Optional, List
import logging

logger = logging.getLogger(__name__)


class OrderService:
    """Async order service handling complex business transactions."""

    @staticmethod
    async def create_order(db: AsyncSession, user_id: int, order_data: OrderCreate) -> Order:
        """
        Create order with items in a single async transaction.
        
        This demonstrates:
        - Complex async transactions
        - Multiple model operations
        - Business rule enforcement
        - Inventory management
        """
        try:
            # Validate all products exist and have sufficient stock
            total_amount = 0.0
            validated_items = []
            
            for item_data in order_data.items:
                product = await ProductService.get_product_by_id(db, item_data.product_id)
                if not product:
                    raise ValueError(f"Product {item_data.product_id} not found")
                
                if not product.in_stock or product.stock_quantity < item_data.quantity:
                    raise ValueError(f"Insufficient stock for product {product.name}")
                
                item_total = product.price * item_data.quantity
                total_amount += item_total
                
                validated_items.append({
                    "product": product,
                    "quantity": item_data.quantity,
                    "unit_price": product.price,
                    "total_price": item_total
                })

            # Create order
            db_order = Order(
                user_id=user_id,
                total_amount=total_amount,
                shipping_address=order_data.shipping_address,
                status=OrderStatus.PENDING
            )
            
            db.add(db_order)
            await db.flush()  # Get order ID without committing

            # Create order items and update inventory
            for item_info in validated_items:
                order_item = OrderItem(
                    order_id=db_order.id,
                    product_id=item_info["product"].id,
                    quantity=item_info["quantity"],
                    unit_price=item_info["unit_price"],
                    total_price=item_info["total_price"]
                )
                db.add(order_item)

                # Update product stock
                await ProductService.update_stock(
                    db, 
                    item_info["product"].id, 
                    -item_info["quantity"]
                )

            await db.flush()
            await db.refresh(db_order)
            
            logger.info(f"Created order {db_order.id} for user {user_id}")
            return db_order
            
        except Exception as e:
            logger.error(f"Error creating order: {e}")
            raise

    @staticmethod
    async def get_order_by_id(db: AsyncSession, order_id: int, user_id: Optional[int] = None) -> Optional[Order]:
        """
        Get order by ID with optional user filtering.
        
        Demonstrates eager loading of relationships.
        """
        try:
            stmt = (
                select(Order)
                .options(
                    selectinload(Order.items).selectinload(OrderItem.product),
                    selectinload(Order.user)
                )
                .where(Order.id == order_id)
            )
            
            if user_id:
                stmt = stmt.where(Order.user_id == user_id)
            
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
            
        except Exception as e:
            logger.error(f"Error fetching order {order_id}: {e}")
            raise

    @staticmethod
    async def get_user_orders(
        db: AsyncSession, 
        user_id: int, 
        skip: int = 0, 
        limit: int = 100,
        status: Optional[OrderStatus] = None
    ) -> List[Order]:
        """Get orders for a specific user with filtering."""
        try:
            stmt = (
                select(Order)
                .options(selectinload(Order.items).selectinload(OrderItem.product))
                .where(Order.user_id == user_id)
            )
            
            if status:
                stmt = stmt.where(Order.status == status)
            
            stmt = stmt.order_by(Order.created_at.desc()).offset(skip).limit(limit)
            
            result = await db.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error fetching orders for user {user_id}: {e}")
            raise

    @staticmethod
    async def get_orders(
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100,
        status: Optional[OrderStatus] = None
    ) -> List[Order]:
        """Get all orders with optional status filtering."""
        try:
            stmt = (
                select(Order)
                .options(
                    selectinload(Order.items).selectinload(OrderItem.product),
                    selectinload(Order.user)
                )
            )
            
            if status:
                stmt = stmt.where(Order.status == status)
            
            stmt = stmt.order_by(Order.created_at.desc()).offset(skip).limit(limit)
            
            result = await db.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error fetching orders: {e}")
            raise

    @staticmethod
    async def update_order_status(
        db: AsyncSession, 
        order_id: int, 
        new_status: OrderStatus,
        user_id: Optional[int] = None
    ) -> Optional[Order]:
        """
        Update order status with business rule validation.
        
        Demonstrates status transition logic and async updates.
        """
        try:
            order = await OrderService.get_order_by_id(db, order_id, user_id)
            if not order:
                return None

            # Business rule: validate status transitions
            valid_transitions = {
                OrderStatus.PENDING: [OrderStatus.PROCESSING, OrderStatus.CANCELLED],
                OrderStatus.PROCESSING: [OrderStatus.SHIPPED, OrderStatus.CANCELLED],
                OrderStatus.SHIPPED: [OrderStatus.DELIVERED],
                OrderStatus.DELIVERED: [],  # Final state
                OrderStatus.CANCELLED: []   # Final state
            }

            if new_status not in valid_transitions.get(order.status, []):
                raise ValueError(f"Invalid status transition from {order.status} to {new_status}")

            # Handle inventory restoration for cancelled orders
            if new_status == OrderStatus.CANCELLED and order.status != OrderStatus.CANCELLED:
                for item in order.items:
                    await ProductService.update_stock(db, item.product_id, item.quantity)

            order.status = new_status
            await db.flush()
            await db.refresh(order)
            
            logger.info(f"Updated order {order_id} status to {new_status}")
            return order
            
        except Exception as e:
            logger.error(f"Error updating order status: {e}")
            raise

    @staticmethod
    async def cancel_order(db: AsyncSession, order_id: int, user_id: Optional[int] = None) -> Optional[Order]:
        """Cancel order and restore inventory."""
        return await OrderService.update_order_status(db, order_id, OrderStatus.CANCELLED, user_id)

    @staticmethod
    async def get_order_summary(db: AsyncSession, user_id: Optional[int] = None) -> dict:
        """
        Get order summary statistics.
        
        Demonstrates async aggregation queries.
        """
        try:
            from sqlalchemy import func
            
            base_stmt = select(func.count(Order.id), func.sum(Order.total_amount))
            if user_id:
                base_stmt = base_stmt.where(Order.user_id == user_id)
            
            result = await db.execute(base_stmt)
            total_orders, total_amount = result.one()
            
            # Get status breakdown
            status_stmt = select(Order.status, func.count(Order.id)).group_by(Order.status)
            if user_id:
                status_stmt = status_stmt.where(Order.user_id == user_id)
            
            status_result = await db.execute(status_stmt)
            status_breakdown = {status.value: count for status, count in status_result.all()}
            
            return {
                "total_orders": total_orders or 0,
                "total_amount": float(total_amount or 0),
                "status_breakdown": status_breakdown
            }
            
        except Exception as e:
            logger.error(f"Error fetching order summary: {e}")
            raise
