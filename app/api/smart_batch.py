"""
Smart batching API endpoints.

This demonstrates how to use the smart batch processor in real API endpoints
where individual requests are automatically batched for efficiency.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import get_db, get_current_user, get_optional_user
from app.services.batched_operations import (
    queue_user_creation,
    queue_product_view,
    queue_audit_log,
    queue_notification,
    batch_manager
)
from app.schemas.user import UserCreate, User
from app.models.user import User as UserModel
from typing import Dict, Any, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/smart-batch", tags=["smart batching"])


@router.post("/users/create", response_model=Dict[str, Any])
async def create_user_batched(
    user_data: UserCreate,
    current_user = Depends(get_current_user)
):
    """
    Create a user using smart batching.
    
    This endpoint will:
    1. Add the user creation to a batch queue
    2. Wait for the batch to be processed (max 1 second or 50 users)
    3. Return the result once the user is actually created
    
    Multiple concurrent requests will be batched together automatically.
    """
    try:
        # Queue the user creation - this will wait until the batch is processed
        result = await queue_user_creation(user_data, wait_for_result=True)
        
        # Log the action (this will also be batched)
        await queue_audit_log(
            action="user_created",
            user_id=current_user.id,
            details={
                "created_user_email": user_data.email,
                "created_user_username": user_data.username
            }
        )
        
        return {
            "message": "User created successfully",
            "user": result,
            "processed_via": "smart_batching"
        }
        
    except Exception as e:
        logger.error(f"Error creating user via smart batch: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating user: {str(e)}"
        )


@router.post("/products/{product_id}/view")
async def track_product_view(
    product_id: int,
    request: Request,
    wait_for_result: bool = True,
    current_user = Depends(get_optional_user)
):
    """
    Track a product view using smart batching.
    
    Args:
        wait_for_result: If True, waits for batch processing and returns result.
                        If False, returns immediately (fire-and-forget).
    
    This endpoint will:
    1. Add the view tracking to a batch queue
    2. Multiple views will be batched together (max 5 seconds or 200 views)
    3. View counts will be updated in bulk
    
    Perfect for high-traffic scenarios where you have many product views.
    """
    try:
        user_id = current_user.id if current_user else None
        
        # Queue the product view - optionally wait for result
        result = await queue_product_view(product_id, user_id, wait_for_result=wait_for_result)
        
        # Log the view action (fire-and-forget for performance)
        await queue_audit_log(
            action="product_viewed",
            user_id=user_id or 0,  # Use 0 for anonymous users
            details={
                "product_id": product_id,
                "ip_address": request.client.host if request.client else "unknown",
                "user_agent": request.headers.get("user-agent", "unknown")
            },
            wait_for_result=False  # Fire-and-forget for audit logs
        )
        
        return {
            "message": "Product view tracked",
            "product_id": product_id,
            "result": result,
            "wait_for_result": wait_for_result,
            "processed_via": "smart_batching"
        }
        
    except Exception as e:
        logger.error(f"Error tracking product view: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error tracking view: {str(e)}"
        )


@router.post("/notifications/send")
async def send_notification_batched(
    notification_type: str,
    recipient: str,
    message: str,
    current_user = Depends(get_current_user)
):
    """
    Send a notification using smart batching.
    
    This endpoint will:
    1. Add the notification to a batch queue
    2. Multiple notifications will be batched together (max 3 seconds or 100 notifications)
    3. Notifications will be sent in bulk
    
    Useful for scenarios like:
    - Welcome emails
    - Order confirmations
    - Marketing messages
    """
    try:
        # Queue the notification - this will be batched with other notifications
        result = await queue_notification(notification_type, recipient, message)
        
        # Log the notification action
        await queue_audit_log(
            action="notification_sent",
            user_id=current_user.id,
            details={
                "notification_type": notification_type,
                "recipient": recipient,
                "message_length": len(message)
            }
        )
        
        return {
            "message": "Notification queued for sending",
            "result": result,
            "processed_via": "smart_batching"
        }
        
    except Exception as e:
        logger.error(f"Error sending notification: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error sending notification: {str(e)}"
        )


@router.post("/audit/log")
async def create_audit_log_batched(
    action: str,
    details: Dict[str, Any],
    current_user = Depends(get_current_user)
):
    """
    Create an audit log entry using smart batching.
    
    This is useful for logging user actions where you want to reduce
    database write load by batching multiple log entries together.
    """
    try:
        # Queue the audit log - this will be batched with other log entries
        result = await queue_audit_log(action, current_user.id, details)
        
        return {
            "message": "Audit log entry created",
            "result": result,
            "processed_via": "smart_batching"
        }
        
    except Exception as e:
        logger.error(f"Error creating audit log: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating audit log: {str(e)}"
        )


@router.get("/stats")
async def get_batch_stats(current_user = Depends(get_current_user)):
    """
    Get statistics for all batch processors.
    
    Shows how the batching system is performing.
    """
    try:
        stats = batch_manager.get_all_stats()
        
        return {
            "batch_processors": stats,
            "summary": {
                "total_processors": len(stats),
                "active_processors": len([s for s in stats.values() if s["is_running"]]),
                "total_items_processed": sum(s["total_items_processed"] for s in stats.values()),
                "total_batches_processed": sum(s["total_batches_processed"] for s in stats.values())
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting batch stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting stats: {str(e)}"
        )


@router.post("/demo/load-test")
async def demo_load_test(
    num_requests: int = 10,
    current_user = Depends(get_current_user)
):
    """
    Demo endpoint to simulate load and show batching in action.
    
    This creates multiple concurrent requests to demonstrate how they get batched.
    """
    if num_requests > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 100 requests for demo"
        )
    
    import asyncio
    import uuid
    
    try:
        # Create multiple concurrent user creation requests
        async def create_demo_user(i: int):
            user_data = UserCreate(
                email=f"demo_user_{i}_{uuid.uuid4().hex[:8]}@example.com",
                username=f"demo_user_{i}_{uuid.uuid4().hex[:8]}",
                password="password123"
            )
            
            start_time = datetime.utcnow()
            result = await queue_user_creation(user_data)
            end_time = datetime.utcnow()
            
            return {
                "request_id": i,
                "result": result,
                "processing_time": (end_time - start_time).total_seconds()
            }
        
        # Run all requests concurrently
        start_time = datetime.utcnow()
        tasks = [create_demo_user(i) for i in range(num_requests)]
        results = await asyncio.gather(*tasks)
        end_time = datetime.utcnow()
        
        total_time = (end_time - start_time).total_seconds()
        
        return {
            "message": f"Processed {num_requests} requests using smart batching",
            "total_time": total_time,
            "avg_time_per_request": total_time / num_requests,
            "results": results,
            "batch_stats": batch_manager.get_processor("user_creation").get_stats()
        }
        
    except Exception as e:
        logger.error(f"Error in load test: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in load test: {str(e)}"
        )


# Comparison endpoint to show the difference

@router.post("/users/create-traditional", response_model=Dict[str, Any])
async def create_user_traditional(
    user_data: UserCreate,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a user using traditional individual database operations.
    
    This is for comparison with the batched version.
    Each request hits the database individually.
    """
    try:
        # Traditional approach - individual database operations
        from app.services.user_service import UserService
        
        user = await UserService.create_user(db, user_data)
        
        return {
            "message": "User created successfully",
            "user": {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "status": "created"
            },
            "processed_via": "traditional_individual_db_operations"
        }
        
    except Exception as e:
        logger.error(f"Error creating user traditionally: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating user: {str(e)}"
        )


@router.post("/users/create-fast", response_model=Dict[str, Any])
async def create_user_fire_and_forget(
    user_data: UserCreate,
    current_user = Depends(get_current_user)
):
    """
    Create a user using fire-and-forget batching.
    
    This endpoint will:
    1. Add the user creation to a batch queue
    2. Return immediately with queue confirmation (doesn't wait for processing)
    3. User creation happens in background via batching
    
    Perfect for scenarios where you need fast response times and don't need
    immediate confirmation of the database operation.
    """
    try:
        # Queue the user creation - return immediately without waiting
        result = await queue_user_creation(user_data, wait_for_result=False)
        
        # Log the action (also fire-and-forget)
        await queue_audit_log(
            action="user_creation_queued",
            user_id=current_user.id,
            details={
                "queued_user_email": user_data.email,
                "queued_user_username": user_data.username
            },
            wait_for_result=False
        )
        
        return {
            "message": "User creation queued successfully",
            "queue_info": result,
            "note": "User will be created in background via batching",
            "processed_via": "fire_and_forget_batching"
        }
        
    except Exception as e:
        logger.error(f"Error queuing user creation: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error queuing user creation: {str(e)}"
        )


@router.post("/products/{product_id}/view-fast")
async def track_product_view_fast(
    product_id: int,
    request: Request,
    current_user = Depends(get_optional_user)
):
    """
    Track a product view with fire-and-forget batching.
    
    This is optimized for high-traffic scenarios where you need
    the fastest possible response time for view tracking.
    """
    try:
        user_id = current_user.id if current_user else None
        
        # Fire-and-forget product view tracking
        result = await queue_product_view(product_id, user_id, wait_for_result=False)
        
        # Fire-and-forget audit logging
        await queue_audit_log(
            action="product_viewed_fast",
            user_id=user_id or 0,
            details={
                "product_id": product_id,
                "ip_address": request.client.host if request.client else "unknown"
            },
            wait_for_result=False
        )
        
        return {
            "message": "View tracked (fire-and-forget)",
            "product_id": product_id,
            "queue_info": result,
            "processed_via": "fire_and_forget_batching"
        }
        
    except Exception as e:
        logger.error(f"Error tracking view (fast): {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error tracking view: {str(e)}"
        )


@router.post("/analytics/event")
async def track_analytics_event(
    event_type: str,
    event_data: Dict[str, Any],
    current_user = Depends(get_optional_user)
):
    """
    Track analytics events with fire-and-forget batching.
    
    Perfect for high-volume analytics tracking where you need
    fast response times and eventual consistency is acceptable.
    """
    try:
        user_id = current_user.id if current_user else None
        
        # Fire-and-forget analytics logging
        result = await queue_audit_log(
            action=f"analytics_{event_type}",
            user_id=user_id or 0,
            details={
                "event_type": event_type,
                "event_data": event_data,
                "timestamp": datetime.utcnow().isoformat()
            },
            wait_for_result=False
        )
        
        return {
            "message": "Analytics event queued",
            "event_type": event_type,
            "queue_info": result,
            "processed_via": "fire_and_forget_batching"
        }
        
    except Exception as e:
        logger.error(f"Error tracking analytics event: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error tracking event: {str(e)}"
        )


@router.post("/notifications/send-fast")
async def send_notification_fast(
    notification_type: str,
    recipient: str,
    message: str,
    current_user = Depends(get_current_user)
):
    """
    Send a notification with fire-and-forget batching.
    
    Perfect for scenarios like welcome emails, notifications, etc.
    where you want fast API response and eventual delivery.
    """
    try:
        # Fire-and-forget notification sending
        result = await queue_notification(
            notification_type, 
            recipient, 
            message, 
            wait_for_result=False
        )
        
        # Log the action (also fire-and-forget)
        await queue_audit_log(
            action="notification_queued",
            user_id=current_user.id,
            details={
                "notification_type": notification_type,
                "recipient": recipient,
                "message_length": len(message)
            },
            wait_for_result=False
        )
        
        return {
            "message": "Notification queued for sending",
            "queue_info": result,
            "note": "Notification will be sent in background via batching",
            "processed_via": "fire_and_forget_batching"
        }
        
    except Exception as e:
        logger.error(f"Error queuing notification: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error queuing notification: {str(e)}"
        )


@router.post("/demo/fire-and-forget-load-test")
async def demo_fire_and_forget_load_test(
    num_requests: int = 100,
    current_user = Depends(get_current_user)
):
    """
    Demo fire-and-forget batching with high load.
    
    This shows how fire-and-forget can handle much higher throughput
    since it doesn't wait for database operations to complete.
    """
    if num_requests > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 1000 requests for fire-and-forget demo"
        )
    
    import asyncio
    import uuid
    
    try:
        # Create multiple concurrent fire-and-forget requests
        async def queue_demo_user(i: int):
            user_data = UserCreate(
                email=f"ff_user_{i}_{uuid.uuid4().hex[:8]}@example.com",
                username=f"ff_user_{i}_{uuid.uuid4().hex[:8]}",
                password="password123"
            )
            
            start_time = datetime.utcnow()
            # Fire-and-forget - returns immediately
            result = await queue_user_creation(user_data, wait_for_result=False)
            end_time = datetime.utcnow()
            
            return {
                "request_id": i,
                "queue_result": result,
                "response_time": (end_time - start_time).total_seconds()
            }
        
        # Run all requests concurrently
        start_time = datetime.utcnow()
        tasks = [queue_demo_user(i) for i in range(num_requests)]
        results = await asyncio.gather(*tasks)
        end_time = datetime.utcnow()
        
        total_time = (end_time - start_time).total_seconds()
        avg_response_time = sum(r["response_time"] for r in results) / len(results)
        
        return {
            "message": f"Queued {num_requests} requests using fire-and-forget batching",
            "total_time": total_time,
            "avg_response_time": avg_response_time,
            "requests_per_second": num_requests / total_time if total_time > 0 else float('inf'),
            "note": "Users will be created in background via batching",
            "batch_stats": batch_manager.get_processor("user_creation").get_stats()
        }
        
    except Exception as e:
        logger.error(f"Error in fire-and-forget load test: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in load test: {str(e)}"
        )


@router.post("/demo/comparison")
async def demo_batched_vs_traditional(
    num_requests: int = 10,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Compare batched vs traditional processing performance.
    
    This demonstrates the performance difference between batched and individual operations.
    """
    if num_requests > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 50 requests for comparison demo"
        )
    
    import asyncio
    import uuid
    from app.services.user_service import UserService
    
    try:
        # Test batched approach
        async def create_user_batched_test(i: int):
            user_data = UserCreate(
                email=f"batch_user_{i}_{uuid.uuid4().hex[:8]}@example.com",
                username=f"batch_user_{i}_{uuid.uuid4().hex[:8]}",
                password="password123"
            )
            return await queue_user_creation(user_data)
        
        # Test traditional approach
        async def create_user_traditional_test(i: int):
            user_data = UserCreate(
                email=f"trad_user_{i}_{uuid.uuid4().hex[:8]}@example.com",
                username=f"trad_user_{i}_{uuid.uuid4().hex[:8]}",
                password="password123"
            )
            
            # Use a separate DB session for each request (simulating real scenario)
            from app.core.database import AsyncSessionLocal
            async with AsyncSessionLocal() as session:
                return await UserService.create_user(session, user_data)
        
        # Run batched test
        start_time = datetime.utcnow()
        batched_tasks = [create_user_batched_test(i) for i in range(num_requests)]
        batched_results = await asyncio.gather(*batched_tasks, return_exceptions=True)
        batched_time = (datetime.utcnow() - start_time).total_seconds()
        
        # Run traditional test
        start_time = datetime.utcnow()
        traditional_tasks = [create_user_traditional_test(i) for i in range(num_requests)]
        traditional_results = await asyncio.gather(*traditional_tasks, return_exceptions=True)
        traditional_time = (datetime.utcnow() - start_time).total_seconds()
        
        # Calculate success rates
        batched_success = len([r for r in batched_results if not isinstance(r, Exception)])
        traditional_success = len([r for r in traditional_results if not isinstance(r, Exception)])
        
        speedup = traditional_time / batched_time if batched_time > 0 else float('inf')
        
        return {
            "comparison_results": {
                "num_requests": num_requests,
                "batched": {
                    "total_time": batched_time,
                    "avg_time_per_request": batched_time / num_requests,
                    "success_count": batched_success,
                    "success_rate": batched_success / num_requests
                },
                "traditional": {
                    "total_time": traditional_time,
                    "avg_time_per_request": traditional_time / num_requests,
                    "success_count": traditional_success,
                    "success_rate": traditional_success / num_requests
                },
                "speedup": f"{speedup:.2f}x faster with batching",
                "time_saved": traditional_time - batched_time
            }
        }
        
    except Exception as e:
        logger.error(f"Error in comparison demo: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in comparison: {str(e)}"
        )
