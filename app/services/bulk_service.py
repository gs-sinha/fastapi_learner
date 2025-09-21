"""
Bulk processing service demonstrating async bulk operations and background tasks.

Key concepts:
1. Bulk database operations for performance
2. Concurrent processing with semaphores
3. Batch processing patterns
4. Progress tracking for long-running tasks
5. Error handling for bulk operations
"""
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from app.models.user import User
from app.models.product import Product
from app.schemas.user import UserCreate
from app.schemas.product import ProductCreate
from typing import List, Dict, Any, Optional, Callable
import logging
from datetime import datetime
import uuid

logger = logging.getLogger(__name__)


class BulkProcessingService:
    """
    Service for handling bulk operations efficiently.
    
    Demonstrates various patterns for bulk processing:
    - Bulk database inserts
    - Concurrent processing with limits
    - Batch processing with progress tracking
    - Error handling and retry logic
    """

    @staticmethod
    async def bulk_insert_users(
        db: AsyncSession, 
        users_data: List[UserCreate],
        batch_size: int = 1000
    ) -> Dict[str, Any]:
        """
        Bulk insert users with batching for memory efficiency.
        
        This is much faster than individual inserts for large datasets.
        """
        total_users = len(users_data)
        inserted_count = 0
        errors = []
        
        try:
            # Process in batches to avoid memory issues
            for i in range(0, total_users, batch_size):
                batch = users_data[i:i + batch_size]
                
                # Prepare data for bulk insert
                bulk_data = []
                for user_data in batch:
                    bulk_data.append({
                        "email": user_data.email,
                        "username": user_data.username,
                        "hashed_password": User.hash_password(user_data.password),
                        "is_active": user_data.is_active,
                        "created_at": datetime.utcnow(),
                    })
                
                # Bulk insert using SQLAlchemy core
                stmt = insert(User).values(bulk_data)
                
                # For PostgreSQL, you can use ON CONFLICT for upserts
                # stmt = pg_insert(User).values(bulk_data)
                # stmt = stmt.on_conflict_do_nothing(index_elements=['email'])
                
                await db.execute(stmt)
                await db.commit()
                
                inserted_count += len(batch)
                logger.info(f"Inserted batch {i//batch_size + 1}: {len(batch)} users")
        
        except Exception as e:
            await db.rollback()
            logger.error(f"Error in bulk user insert: {e}")
            errors.append(str(e))
            raise
        
        return {
            "total_processed": total_users,
            "inserted_count": inserted_count,
            "errors": errors,
            "success": len(errors) == 0
        }

    @staticmethod
    async def bulk_update_products(
        db: AsyncSession,
        product_updates: List[Dict[str, Any]],
        batch_size: int = 1000
    ) -> Dict[str, Any]:
        """
        Bulk update products using batch operations.
        
        Example updates: [{"id": 1, "price": 29.99}, {"id": 2, "stock_quantity": 100}]
        """
        total_updates = len(product_updates)
        updated_count = 0
        errors = []
        
        try:
            # Group updates by fields being updated for efficiency
            price_updates = [u for u in product_updates if "price" in u]
            stock_updates = [u for u in product_updates if "stock_quantity" in u]
            
            # Bulk update prices
            if price_updates:
                for i in range(0, len(price_updates), batch_size):
                    batch = price_updates[i:i + batch_size]
                    
                    # Create case-when statement for bulk update
                    product_ids = [item["id"] for item in batch]
                    
                    # Use bulk update with mappings
                    await db.execute(
                        update(Product),
                        [{"id": item["id"], "price": item["price"]} for item in batch]
                    )
                    
                    updated_count += len(batch)
                    logger.info(f"Updated prices for {len(batch)} products")
            
            # Bulk update stock
            if stock_updates:
                for i in range(0, len(stock_updates), batch_size):
                    batch = stock_updates[i:i + batch_size]
                    
                    await db.execute(
                        update(Product),
                        [{"id": item["id"], "stock_quantity": item["stock_quantity"]} for item in batch]
                    )
                    
                    updated_count += len(batch)
                    logger.info(f"Updated stock for {len(batch)} products")
            
            await db.commit()
        
        except Exception as e:
            await db.rollback()
            logger.error(f"Error in bulk product update: {e}")
            errors.append(str(e))
            raise
        
        return {
            "total_processed": total_updates,
            "updated_count": updated_count,
            "errors": errors,
            "success": len(errors) == 0
        }

    @staticmethod
    async def concurrent_bulk_processing(
        items: List[Any],
        process_func: Callable,
        max_concurrent: int = 10,
        batch_size: int = 100
    ) -> List[Any]:
        """
        Process items concurrently with controlled concurrency.
        
        This pattern is useful for:
        - API calls to external services
        - File processing
        - Data transformation
        """
        semaphore = asyncio.Semaphore(max_concurrent)
        results = []
        
        async def process_batch(batch: List[Any]) -> List[Any]:
            async with semaphore:  # Limit concurrent operations
                return await process_func(batch)
        
        # Create batches
        batches = [items[i:i + batch_size] for i in range(0, len(items), batch_size)]
        
        # Process all batches concurrently (but limited by semaphore)
        batch_results = await asyncio.gather(
            *[process_batch(batch) for batch in batches],
            return_exceptions=True
        )
        
        # Flatten results and handle exceptions
        for result in batch_results:
            if isinstance(result, Exception):
                logger.error(f"Batch processing error: {result}")
                continue
            results.extend(result)
        
        return results


class BulkTaskManager:
    """
    Manager for tracking and executing bulk background tasks.
    
    Provides progress tracking and cancellation for long-running bulk operations.
    """
    
    def __init__(self):
        self.active_tasks = {}
        self.task_progress = {}
    
    async def start_bulk_task(
        self,
        task_id: str,
        task_func: Callable,
        items: List[Any],
        **kwargs
    ) -> str:
        """Start a bulk task and track its progress."""
        
        if task_id in self.active_tasks:
            raise ValueError(f"Task {task_id} is already running")
        
        # Create progress tracking
        self.task_progress[task_id] = {
            "status": "running",
            "total_items": len(items),
            "processed_items": 0,
            "errors": [],
            "started_at": datetime.utcnow(),
            "completed_at": None
        }
        
        # Start the task
        task = asyncio.create_task(
            self._execute_bulk_task(task_id, task_func, items, **kwargs)
        )
        self.active_tasks[task_id] = task
        
        return task_id
    
    async def _execute_bulk_task(
        self,
        task_id: str,
        task_func: Callable,
        items: List[Any],
        progress_callback: Optional[Callable] = None,
        **kwargs
    ):
        """Execute bulk task with progress tracking."""
        
        try:
            progress = self.task_progress[task_id]
            
            # Process items in batches with progress updates
            batch_size = kwargs.get("batch_size", 100)
            
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                
                # Process batch
                await task_func(batch, **kwargs)
                
                # Update progress
                progress["processed_items"] += len(batch)
                
                if progress_callback:
                    await progress_callback(task_id, progress)
                
                logger.info(
                    f"Task {task_id}: {progress['processed_items']}/{progress['total_items']} processed"
                )
            
            # Mark as completed
            progress["status"] = "completed"
            progress["completed_at"] = datetime.utcnow()
            
        except Exception as e:
            # Mark as failed
            progress = self.task_progress[task_id]
            progress["status"] = "failed"
            progress["errors"].append(str(e))
            progress["completed_at"] = datetime.utcnow()
            
            logger.error(f"Bulk task {task_id} failed: {e}")
            raise
        
        finally:
            # Clean up active task
            if task_id in self.active_tasks:
                del self.active_tasks[task_id]
    
    def get_task_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get progress information for a task."""
        return self.task_progress.get(task_id)
    
    async def cancel_task(self, task_id: str) -> bool:
        """Cancel a running task."""
        if task_id in self.active_tasks:
            task = self.active_tasks[task_id]
            task.cancel()
            
            # Update progress
            if task_id in self.task_progress:
                self.task_progress[task_id]["status"] = "cancelled"
                self.task_progress[task_id]["completed_at"] = datetime.utcnow()
            
            return True
        return False
    
    def list_active_tasks(self) -> List[str]:
        """List all active task IDs."""
        return list(self.active_tasks.keys())


# Global instance
bulk_task_manager = BulkTaskManager()


# Example bulk processing functions
async def process_user_batch(user_batch: List[Dict[str, Any]], db: AsyncSession) -> List[Dict[str, Any]]:
    """Example: Process a batch of users (validation, transformation, etc.)"""
    processed = []
    
    for user_data in user_batch:
        try:
            # Simulate some processing (validation, enrichment, etc.)
            await asyncio.sleep(0.01)  # Simulate work
            
            # Add processing timestamp
            user_data["processed_at"] = datetime.utcnow().isoformat()
            processed.append(user_data)
            
        except Exception as e:
            logger.error(f"Error processing user {user_data.get('id', 'unknown')}: {e}")
            continue
    
    return processed


async def bulk_external_api_calls(
    items: List[Dict[str, Any]], 
    api_endpoint: str,
    max_concurrent: int = 5
) -> List[Dict[str, Any]]:
    """
    Example: Make bulk API calls with concurrency control.
    
    Useful for enriching data from external sources.
    """
    import httpx
    
    semaphore = asyncio.Semaphore(max_concurrent)
    results = []
    
    async def call_api(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        async with semaphore:
            try:
                async with httpx.AsyncClient() as client:
                    response = await client.get(f"{api_endpoint}/{item['id']}")
                    response.raise_for_status()
                    return {**item, "external_data": response.json()}
            except Exception as e:
                logger.error(f"API call failed for item {item['id']}: {e}")
                return {**item, "external_data": None, "error": str(e)}
    
    # Process all items concurrently
    tasks = [call_api(item) for item in items]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Filter out exceptions
    return [r for r in results if not isinstance(r, Exception)]


# Example usage patterns
async def example_bulk_operations():
    """
    Examples of different bulk processing patterns.
    
    This shows how to use the bulk processing service in real scenarios.
    """
    
    # Example 1: Bulk insert with progress tracking
    async def bulk_user_import(db: AsyncSession, users_data: List[UserCreate]):
        task_id = f"user_import_{uuid.uuid4().hex[:8]}"
        
        async def import_batch(batch: List[UserCreate], **kwargs):
            return await BulkProcessingService.bulk_insert_users(
                db, batch, batch_size=kwargs.get("batch_size", 500)
            )
        
        # Start bulk task with progress tracking
        await bulk_task_manager.start_bulk_task(
            task_id=task_id,
            task_func=import_batch,
            items=users_data,
            batch_size=500
        )
        
        return task_id
    
    # Example 2: Concurrent processing with external API calls
    async def enrich_products_with_external_data(products: List[Dict[str, Any]]):
        enriched_products = await BulkProcessingService.concurrent_bulk_processing(
            items=products,
            process_func=lambda batch: bulk_external_api_calls(
                batch, 
                "https://api.example.com/products",
                max_concurrent=5
            ),
            max_concurrent=3,  # Limit concurrent batches
            batch_size=50     # Items per batch
        )
        
        return enriched_products
    
    # Example 3: Bulk database operations
    async def bulk_price_update(db: AsyncSession, price_updates: List[Dict[str, Any]]):
        result = await BulkProcessingService.bulk_update_products(
            db, price_updates, batch_size=1000
        )
        
        return result
