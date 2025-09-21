"""
Order endpoints demonstrating complex async transactions.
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
from app.services.order_service import OrderService
from app.schemas.order import Order, OrderCreate, OrderUpdate, OrderSummary
from app.models.order import OrderStatus
from typing import List, Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/", response_model=Order, status_code=status.HTTP_201_CREATED)
async def create_order(
    order_data: OrderCreate,
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new order.
    
    Demonstrates:
    - Complex async transactions
    - Background task integration
    - Business logic enforcement
    """
    try:
        order = await OrderService.create_order(db, current_user.id, order_data)
        
        # Add background task for order processing
        background_tasks.add_task(process_order_async, order.id)
        
        logger.info(f"Order created by user {current_user.username}: {order.id}")
        return order
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating order: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/", response_model=List[Order])
async def get_user_orders(
    pagination: PaginationParams = Depends(get_pagination),
    status_filter: Optional[OrderStatus] = Query(None, alias="status", description="Filter by order status"),
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current user's orders.
    
    Demonstrates user-scoped data access.
    """
    try:
        orders = await OrderService.get_user_orders(
            db,
            user_id=current_user.id,
            skip=pagination.skip,
            limit=pagination.limit,
            status=status_filter
        )
        
        logger.info(f"User {current_user.username} fetched their orders")
        return orders
        
    except Exception as e:
        logger.error(f"Error fetching user orders: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/summary", response_model=Dict[str, Any])
async def get_user_order_summary(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get order summary for current user.
    
    Demonstrates async aggregation for user data.
    """
    try:
        summary = await OrderService.get_order_summary(db, user_id=current_user.id)
        logger.info(f"Order summary fetched for user: {current_user.username}")
        return summary
        
    except Exception as e:
        logger.error(f"Error fetching order summary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/{order_id}", response_model=Order)
async def get_order(
    order_id: int,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get order by ID (user can only access their own orders).
    
    Demonstrates authorization with data ownership.
    """
    try:
        order = await OrderService.get_order_by_id(db, order_id, user_id=current_user.id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found"
            )
        
        return order
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching order {order_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.put("/{order_id}/cancel", response_model=Order)
async def cancel_order(
    order_id: int,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancel an order.
    
    Demonstrates business logic with state transitions.
    """
    try:
        order = await OrderService.cancel_order(db, order_id, user_id=current_user.id)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found"
            )
        
        logger.info(f"Order {order_id} cancelled by user {current_user.username}")
        return order
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error cancelling order {order_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


# Admin endpoints
@router.get("/admin/all", response_model=List[Order])
async def get_all_orders(
    pagination: PaginationParams = Depends(get_pagination),
    status_filter: Optional[OrderStatus] = Query(None, alias="status", description="Filter by order status"),
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all orders (admin only).
    
    Demonstrates admin-level data access.
    """
    try:
        orders = await OrderService.get_orders(
            db,
            skip=pagination.skip,
            limit=pagination.limit,
            status=status_filter
        )
        
        logger.info(f"Admin {current_user.username} fetched all orders")
        return orders
        
    except Exception as e:
        logger.error(f"Error fetching all orders: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/admin/summary", response_model=Dict[str, Any])
async def get_admin_order_summary(
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Get overall order summary (admin only).
    """
    try:
        summary = await OrderService.get_order_summary(db)
        logger.info(f"Admin order summary fetched by: {current_user.username}")
        return summary
        
    except Exception as e:
        logger.error(f"Error fetching admin order summary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.put("/admin/{order_id}/status", response_model=Order)
async def update_order_status(
    order_id: int,
    new_status: OrderStatus,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Update order status (admin only).
    
    Demonstrates admin-level order management.
    """
    try:
        order = await OrderService.update_order_status(db, order_id, new_status)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found"
            )
        
        logger.info(f"Admin {current_user.username} updated order {order_id} status to {new_status}")
        return order
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating order status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


async def process_order_async(order_id: int):
    """
    Background task for order processing.
    
    Demonstrates async background task patterns.
    This would typically include:
    - Payment processing
    - Inventory updates
    - Email notifications
    - External service calls
    """
    import asyncio
    
    try:
        # Simulate order processing time
        await asyncio.sleep(5)
        
        # Here you would:
        # 1. Process payment
        # 2. Update inventory
        # 3. Send confirmation email
        # 4. Update order status
        
        logger.info(f"Background processing completed for order: {order_id}")
        
    except Exception as e:
        logger.error(f"Error in background order processing: {e}")
        # In production, you'd want to handle failures appropriately
        # - Retry logic
        # - Dead letter queue
        # - Alert administrators
