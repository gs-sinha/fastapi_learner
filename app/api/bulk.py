"""
Bulk operations API endpoints demonstrating background task patterns.

Key concepts:
1. Starting bulk background tasks
2. Progress tracking for long-running operations
3. Concurrent processing patterns
4. Bulk database operations
"""
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import get_db, get_current_superuser, get_current_user
from app.services.bulk_service import (
    BulkProcessingService, 
    bulk_task_manager,
    process_user_batch,
    bulk_external_api_calls
)
from app.schemas.user import UserCreate, User
from app.schemas.product import ProductCreate, Product
from typing import List, Dict, Any, Optional
import logging
import uuid
import asyncio
import json
import csv
import io

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/bulk", tags=["bulk operations"])


@router.post("/users/import", status_code=status.HTTP_202_ACCEPTED)
async def bulk_import_users(
    users_data: List[UserCreate],
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Import users in bulk using background tasks.
    
    Returns immediately with task_id for progress tracking.
    """
    if len(users_data) > 10000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 10,000 users per batch"
        )
    
    task_id = f"user_import_{uuid.uuid4().hex[:8]}"
    
    # Start background task
    background_tasks.add_task(
        bulk_import_users_task,
        task_id,
        users_data,
        current_user.id
    )
    
    logger.info(f"Started bulk user import task: {task_id} ({len(users_data)} users)")
    
    return {
        "task_id": task_id,
        "status": "started",
        "total_users": len(users_data),
        "message": f"Bulk import started for {len(users_data)} users"
    }


@router.post("/users/import-csv", status_code=status.HTTP_202_ACCEPTED)
async def bulk_import_users_from_csv(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_superuser)
):
    """
    Import users from CSV file.
    
    Demonstrates file upload processing in background tasks.
    """
    if not file.filename.endswith('.csv'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be CSV format"
        )
    
    try:
        # Read and parse CSV
        content = await file.read()
        csv_data = content.decode('utf-8')
        
        users_data = []
        csv_reader = csv.DictReader(io.StringIO(csv_data))
        
        for row in csv_reader:
            try:
                user_data = UserCreate(
                    email=row['email'],
                    username=row['username'],
                    password=row['password'],
                    is_active=row.get('is_active', 'true').lower() == 'true'
                )
                users_data.append(user_data)
            except Exception as e:
                logger.warning(f"Skipping invalid row: {row}, error: {e}")
                continue
        
        if not users_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid user data found in CSV"
            )
        
        task_id = f"csv_import_{uuid.uuid4().hex[:8]}"
        
        # Start background task
        background_tasks.add_task(
            bulk_import_users_task,
            task_id,
            users_data,
            current_user.id
        )
        
        return {
            "task_id": task_id,
            "status": "started",
            "total_users": len(users_data),
            "message": f"CSV import started for {len(users_data)} users"
        }
        
    except Exception as e:
        logger.error(f"Error processing CSV file: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error processing CSV file: {str(e)}"
        )


@router.post("/products/update", status_code=status.HTTP_202_ACCEPTED)
async def bulk_update_products(
    updates: List[Dict[str, Any]],
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Bulk update products (prices, stock, etc.).
    
    Example payload:
    [
        {"id": 1, "price": 29.99, "stock_quantity": 100},
        {"id": 2, "price": 19.99}
    ]
    """
    if len(updates) > 5000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 5,000 products per batch"
        )
    
    task_id = f"product_update_{uuid.uuid4().hex[:8]}"
    
    # Start background task
    background_tasks.add_task(
        bulk_update_products_task,
        task_id,
        updates,
        current_user.id
    )
    
    return {
        "task_id": task_id,
        "status": "started",
        "total_updates": len(updates),
        "message": f"Bulk update started for {len(updates)} products"
    }


@router.post("/data/process-concurrent", status_code=status.HTTP_202_ACCEPTED)
async def process_data_concurrently(
    items: List[Dict[str, Any]],
    max_concurrent: int = 10,
    batch_size: int = 100,
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_user)
):
    """
    Process data items concurrently with controlled concurrency.
    
    Useful for:
    - Data enrichment from external APIs
    - File processing
    - Data transformation
    """
    if len(items) > 50000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 50,000 items per batch"
        )
    
    task_id = f"concurrent_process_{uuid.uuid4().hex[:8]}"
    
    # Start background task
    background_tasks.add_task(
        concurrent_processing_task,
        task_id,
        items,
        max_concurrent,
        batch_size,
        current_user.id
    )
    
    return {
        "task_id": task_id,
        "status": "started",
        "total_items": len(items),
        "max_concurrent": max_concurrent,
        "batch_size": batch_size,
        "message": f"Concurrent processing started for {len(items)} items"
    }


@router.get("/tasks/{task_id}/progress")
async def get_task_progress(
    task_id: str,
    current_user = Depends(get_current_user)
):
    """
    Get progress information for a bulk task.
    
    Returns current status, progress, and any errors.
    """
    progress = bulk_task_manager.get_task_progress(task_id)
    
    if not progress:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Calculate progress percentage
    if progress["total_items"] > 0:
        progress_percent = (progress["processed_items"] / progress["total_items"]) * 100
    else:
        progress_percent = 0
    
    return {
        **progress,
        "progress_percent": round(progress_percent, 2)
    }


@router.post("/tasks/{task_id}/cancel")
async def cancel_bulk_task(
    task_id: str,
    current_user = Depends(get_current_user)
):
    """Cancel a running bulk task."""
    
    success = await bulk_task_manager.cancel_task(task_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found or not running"
        )
    
    return {
        "task_id": task_id,
        "status": "cancelled",
        "message": "Task cancellation requested"
    }


@router.get("/tasks/active")
async def list_active_tasks(
    current_user = Depends(get_current_superuser)
):
    """List all active bulk tasks (admin only)."""
    
    active_tasks = bulk_task_manager.list_active_tasks()
    
    tasks_info = []
    for task_id in active_tasks:
        progress = bulk_task_manager.get_task_progress(task_id)
        if progress:
            tasks_info.append({
                "task_id": task_id,
                "status": progress["status"],
                "total_items": progress["total_items"],
                "processed_items": progress["processed_items"],
                "started_at": progress["started_at"]
            })
    
    return {
        "active_tasks_count": len(tasks_info),
        "tasks": tasks_info
    }


# Background task functions
async def bulk_import_users_task(task_id: str, users_data: List[UserCreate], user_id: int):
    """Background task for bulk user import."""
    try:
        logger.info(f"Starting bulk user import task {task_id}")
        
        # Get database session for background task
        from app.core.database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            
            # Use the bulk processing service with progress tracking
            async def import_batch(batch: List[UserCreate], **kwargs):
                return await BulkProcessingService.bulk_insert_users(
                    db, batch, batch_size=kwargs.get("batch_size", 500)
                )
            
            # Start the managed bulk task
            await bulk_task_manager.start_bulk_task(
                task_id=task_id,
                task_func=import_batch,
                items=users_data,
                batch_size=500
            )
        
        logger.info(f"Completed bulk user import task {task_id}")
        
    except Exception as e:
        logger.error(f"Error in bulk user import task {task_id}: {e}")
        raise


async def bulk_update_products_task(
    task_id: str, 
    updates: List[Dict[str, Any]], 
    user_id: int
):
    """Background task for bulk product updates."""
    try:
        logger.info(f"Starting bulk product update task {task_id}")
        
        from app.core.database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            
            async def update_batch(batch: List[Dict[str, Any]], **kwargs):
                return await BulkProcessingService.bulk_update_products(
                    db, batch, batch_size=kwargs.get("batch_size", 1000)
                )
            
            await bulk_task_manager.start_bulk_task(
                task_id=task_id,
                task_func=update_batch,
                items=updates,
                batch_size=1000
            )
        
        logger.info(f"Completed bulk product update task {task_id}")
        
    except Exception as e:
        logger.error(f"Error in bulk product update task {task_id}: {e}")
        raise


async def concurrent_processing_task(
    task_id: str,
    items: List[Dict[str, Any]],
    max_concurrent: int,
    batch_size: int,
    user_id: int
):
    """Background task for concurrent data processing."""
    try:
        logger.info(f"Starting concurrent processing task {task_id}")
        
        # Example: Process items with external API enrichment
        async def process_batch(batch: List[Dict[str, Any]], **kwargs):
            # Simulate external API calls or data processing
            processed_items = []
            
            # Use semaphore to limit concurrent operations within batch
            semaphore = asyncio.Semaphore(max_concurrent)
            
            async def process_item(item: Dict[str, Any]):
                async with semaphore:
                    # Simulate processing time
                    await asyncio.sleep(0.1)
                    
                    # Add processing metadata
                    return {
                        **item,
                        "processed": True,
                        "processed_at": "2023-01-01T00:00:00Z",
                        "task_id": task_id
                    }
            
            # Process all items in batch concurrently
            tasks = [process_item(item) for item in batch]
            processed_items = await asyncio.gather(*tasks)
            
            return processed_items
        
        await bulk_task_manager.start_bulk_task(
            task_id=task_id,
            task_func=process_batch,
            items=items,
            batch_size=batch_size
        )
        
        logger.info(f"Completed concurrent processing task {task_id}")
        
    except Exception as e:
        logger.error(f"Error in concurrent processing task {task_id}: {e}")
        raise


# Example: WebSocket endpoint for real-time progress updates
from fastapi import WebSocket, WebSocketDisconnect

@router.websocket("/tasks/{task_id}/progress-ws")
async def task_progress_websocket(websocket: WebSocket, task_id: str):
    """
    WebSocket endpoint for real-time task progress updates.
    
    Clients can connect to get live progress updates.
    """
    await websocket.accept()
    
    try:
        while True:
            progress = bulk_task_manager.get_task_progress(task_id)
            
            if not progress:
                await websocket.send_json({"error": "Task not found"})
                break
            
            # Send progress update
            await websocket.send_json(progress)
            
            # Check if task is completed
            if progress["status"] in ["completed", "failed", "cancelled"]:
                break
            
            # Wait before next update
            await asyncio.sleep(1)
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for task {task_id}")
    except Exception as e:
        logger.error(f"WebSocket error for task {task_id}: {e}")
        await websocket.send_json({"error": str(e)})
