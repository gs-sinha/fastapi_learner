"""
Batched database operations using the smart batch processor.

This demonstrates how to use the batch processor for real database operations.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import insert, update
from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.models.product import Product
from app.models.order import Order, OrderItem
from app.schemas.user import UserCreate
from app.schemas.product import ProductCreate
from app.core.batch_processor import batch_manager
from typing import List, Dict, Any
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


# Batch processor functions for different operations

async def batch_create_users(users_data: List[UserCreate]) -> List[Dict[str, Any]]:
    """
    Batch process user creation.
    
    This function receives a list of users and creates them all in a single transaction.
    """
    async with AsyncSessionLocal() as db:
        try:
            # Prepare bulk insert data
            bulk_data = []
            for user_data in users_data:
                bulk_data.append({
                    "email": user_data.email,
                    "username": user_data.username,
                    "hashed_password": User.hash_password(user_data.password),
                    "is_active": user_data.is_active,
                    "created_at": datetime.utcnow(),
                })
            
            # Perform bulk insert
            stmt = insert(User).values(bulk_data).returning(User.id, User.email, User.username)
            result = await db.execute(stmt)
            created_users = result.fetchall()
            
            await db.commit()
            
            logger.info(f"Batch created {len(created_users)} users")
            
            # Return results for each user
            return [
                {
                    "id": user.id,
                    "email": user.email,
                    "username": user.username,
                    "status": "created"
                }
                for user in created_users
            ]
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Error in batch user creation: {e}")
            
            # Return error for each user
            return [
                {"error": str(e), "status": "failed"}
                for _ in users_data
            ]


async def batch_update_product_views(product_updates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Batch process product view count updates.
    
    Example use case: When users view products, increment view count in batches.
    """
    async with AsyncSessionLocal() as db:
        try:
            # Group updates by product_id to combine multiple views
            view_counts = {}
            for update in product_updates:
                product_id = update["product_id"]
                view_counts[product_id] = view_counts.get(product_id, 0) + update.get("increment", 1)
            
            # Prepare bulk update data
            bulk_updates = [
                {"id": product_id, "view_count": Product.view_count + increment}
                for product_id, increment in view_counts.items()
            ]
            
            # Perform bulk update (assuming we add view_count field to Product model)
            # For now, we'll simulate by updating updated_at timestamp
            bulk_updates = [
                {"id": product_id, "updated_at": datetime.utcnow()}
                for product_id in view_counts.keys()
            ]
            
            await db.execute(update(Product), bulk_updates)
            await db.commit()
            
            logger.info(f"Batch updated view counts for {len(view_counts)} products")
            
            # Return results
            results = []
            for update in product_updates:
                results.append({
                    "product_id": update["product_id"],
                    "status": "updated",
                    "timestamp": datetime.utcnow().isoformat()
                })
            
            return results
            
        except Exception as e:
            await db.rollback()
            logger.error(f"Error in batch product view update: {e}")
            
            return [
                {"product_id": update["product_id"], "error": str(e), "status": "failed"}
                for update in product_updates
            ]


async def batch_create_audit_logs(log_entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Batch process audit log creation.
    
    Example use case: Log user actions in batches instead of individual inserts.
    """
    # For this example, we'll simulate audit log creation
    # In a real application, you'd have an AuditLog model
    
    try:
        # Simulate batch processing
        logger.info(f"Processing batch of {len(log_entries)} audit logs")
        
        # In real implementation, you'd do:
        # async with AsyncSessionLocal() as db:
        #     stmt = insert(AuditLog).values(log_entries)
        #     await db.execute(stmt)
        #     await db.commit()
        
        # For now, just log them
        for entry in log_entries:
            logger.info(f"Audit log: {entry}")
        
        return [
            {
                "id": f"audit_{i}",
                "status": "logged",
                "timestamp": datetime.utcnow().isoformat()
            }
            for i in range(len(log_entries))
        ]
        
    except Exception as e:
        logger.error(f"Error in batch audit log creation: {e}")
        return [
            {"error": str(e), "status": "failed"}
            for _ in log_entries
        ]


async def batch_send_notifications(notifications: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Batch process notification sending.
    
    Example use case: Send emails/SMS in batches instead of individually.
    """
    try:
        # Group notifications by type for efficient processing
        email_notifications = [n for n in notifications if n.get("type") == "email"]
        sms_notifications = [n for n in notifications if n.get("type") == "sms"]
        
        results = []
        
        # Process email notifications in batch
        if email_notifications:
            # Simulate batch email sending
            logger.info(f"Sending batch of {len(email_notifications)} emails")
            # In real implementation: await send_bulk_emails(email_notifications)
            
            for notification in email_notifications:
                results.append({
                    "id": notification.get("id"),
                    "type": "email",
                    "status": "sent",
                    "timestamp": datetime.utcnow().isoformat()
                })
        
        # Process SMS notifications in batch
        if sms_notifications:
            # Simulate batch SMS sending
            logger.info(f"Sending batch of {len(sms_notifications)} SMS messages")
            # In real implementation: await send_bulk_sms(sms_notifications)
            
            for notification in sms_notifications:
                results.append({
                    "id": notification.get("id"),
                    "type": "sms",
                    "status": "sent",
                    "timestamp": datetime.utcnow().isoformat()
                })
        
        return results
        
    except Exception as e:
        logger.error(f"Error in batch notification sending: {e}")
        return [
            {"id": n.get("id"), "error": str(e), "status": "failed"}
            for n in notifications
        ]


def setup_batch_processors():
    """
    Set up all batch processors with appropriate configurations.
    
    Call this during application startup.
    """
    # User creation processor - small batches, quick processing
    batch_manager.register_processor(
        name="user_creation",
        batch_processor=batch_create_users,
        max_batch_size=50,          # Process up to 50 users at once
        max_wait_time=1.0,          # Wait max 1 second before processing
        max_concurrent_batches=2    # Allow 2 concurrent batches
    )
    
    # Product view tracking - larger batches, can wait longer
    batch_manager.register_processor(
        name="product_views",
        batch_processor=batch_update_product_views,
        max_batch_size=200,         # Process up to 200 view updates at once
        max_wait_time=5.0,          # Wait max 5 seconds before processing
        max_concurrent_batches=1    # Only 1 concurrent batch (avoid conflicts)
    )
    
    # Audit logging - large batches, can wait
    batch_manager.register_processor(
        name="audit_logs",
        batch_processor=batch_create_audit_logs,
        max_batch_size=500,         # Process up to 500 logs at once
        max_wait_time=10.0,         # Wait max 10 seconds before processing
        max_concurrent_batches=1    # Only 1 concurrent batch
    )
    
    # Notifications - medium batches, moderate wait time
    batch_manager.register_processor(
        name="notifications",
        batch_processor=batch_send_notifications,
        max_batch_size=100,         # Process up to 100 notifications at once
        max_wait_time=3.0,          # Wait max 3 seconds before processing
        max_concurrent_batches=3    # Allow 3 concurrent batches
    )
    
    logger.info("Batch processors configured")


# Convenience functions for easy use in API endpoints

async def queue_user_creation(user_data: UserCreate, wait_for_result: bool = True) -> Dict[str, Any]:
    """
    Queue a user for batch creation.
    
    Args:
        user_data: User data to create
        wait_for_result: If True, waits for batch processing and returns actual result.
                        If False, returns immediately with queue confirmation.
    """
    return await batch_manager.add_item("user_creation", user_data, wait_for_result=wait_for_result)


async def queue_product_view(product_id: int, user_id: int = None, wait_for_result: bool = True) -> Dict[str, Any]:
    """
    Queue a product view for batch processing.
    
    Args:
        product_id: ID of the product being viewed
        user_id: ID of the user viewing (optional for anonymous views)
        wait_for_result: If True, waits for batch processing.
                        If False, returns immediately (fire-and-forget).
    """
    view_data = {
        "product_id": product_id,
        "user_id": user_id,
        "increment": 1,
        "timestamp": datetime.utcnow().isoformat()
    }
    return await batch_manager.add_item("product_views", view_data, wait_for_result=wait_for_result)


async def queue_audit_log(action: str, user_id: int, details: Dict[str, Any], wait_for_result: bool = False) -> Dict[str, Any]:
    """
    Queue an audit log entry for batch processing.
    
    Note: Default is wait_for_result=False since audit logs are typically fire-and-forget.
    """
    log_data = {
        "action": action,
        "user_id": user_id,
        "details": details,
        "timestamp": datetime.utcnow().isoformat()
    }
    return await batch_manager.add_item("audit_logs", log_data, wait_for_result=wait_for_result)


async def queue_notification(notification_type: str, recipient: str, message: str, wait_for_result: bool = False) -> Dict[str, Any]:
    """
    Queue a notification for batch sending.
    
    Note: Default is wait_for_result=False since notifications are often fire-and-forget.
    """
    notification_data = {
        "id": f"notif_{datetime.utcnow().timestamp()}",
        "type": notification_type,
        "recipient": recipient,
        "message": message,
        "timestamp": datetime.utcnow().isoformat()
    }
    return await batch_manager.add_item("notifications", notification_data, wait_for_result=wait_for_result)


# Example of how to use in background tasks (if you still want to use them)

async def smart_background_task(operation: str, data: Any):
    """
    Smart background task that uses batch processing.
    
    This shows how you can combine background tasks with batch processing.
    """
    try:
        if operation == "user_creation":
            return await queue_user_creation(data)
        elif operation == "product_view":
            return await queue_product_view(data["product_id"], data.get("user_id"))
        elif operation == "audit_log":
            return await queue_audit_log(data["action"], data["user_id"], data["details"])
        elif operation == "notification":
            return await queue_notification(data["type"], data["recipient"], data["message"])
        else:
            raise ValueError(f"Unknown operation: {operation}")
    
    except Exception as e:
        logger.error(f"Error in smart background task {operation}: {e}")
        raise
