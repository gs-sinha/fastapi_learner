# Bulk Processing and Background Tasks

This document explains the bulk processing patterns and background task management implemented in this FastAPI project.

## Table of Contents
1. [Overview](#overview)
2. [Bulk Database Operations](#bulk-database-operations)
3. [Concurrent Processing](#concurrent-processing)
4. [Background Task Management](#background-task-management)
5. [Progress Tracking](#progress-tracking)
6. [Error Handling](#error-handling)
7. [Real-world Examples](#real-world-examples)
8. [Performance Considerations](#performance-considerations)

## Overview

Bulk processing is essential for handling large datasets efficiently. This project demonstrates several patterns:

- **Bulk Database Operations**: Insert/update thousands of records efficiently
- **Concurrent Processing**: Process multiple items simultaneously with controlled concurrency
- **Background Tasks**: Long-running operations that don't block API responses
- **Progress Tracking**: Monitor the status of long-running bulk operations
- **Error Handling**: Robust error handling for bulk operations

## Bulk Database Operations

### Bulk Inserts

Traditional approach (slow for large datasets):
```python
# DON'T DO THIS - One query per user
async def slow_user_creation(db: AsyncSession, users_data: List[UserCreate]):
    for user_data in users_data:
        user = User(**user_data.dict())
        db.add(user)
        await db.flush()  # This hits the database for each user
```

Optimized bulk approach:
```python
# DO THIS - One query for many users
async def bulk_insert_users(db: AsyncSession, users_data: List[UserCreate], batch_size: int = 1000):
    for i in range(0, len(users_data), batch_size):
        batch = users_data[i:i + batch_size]
        
        # Prepare data for bulk insert
        bulk_data = [
            {
                "email": user.email,
                "username": user.username,
                "hashed_password": User.hash_password(user.password),
                "is_active": user.is_active,
                "created_at": datetime.utcnow(),
            }
            for user in batch
        ]
        
        # Single database query for entire batch
        stmt = insert(User).values(bulk_data)
        await db.execute(stmt)
        await db.commit()
```

### Bulk Updates

```python
async def bulk_update_products(db: AsyncSession, updates: List[Dict[str, Any]]):
    # Group updates by type for efficiency
    price_updates = [u for u in updates if "price" in u]
    stock_updates = [u for u in updates if "stock_quantity" in u]
    
    # Bulk update prices
    if price_updates:
        await db.execute(
            update(Product),
            [{"id": item["id"], "price": item["price"]} for item in price_updates]
        )
    
    # Bulk update stock
    if stock_updates:
        await db.execute(
            update(Product),
            [{"id": item["id"], "stock_quantity": item["stock_quantity"]} for item in stock_updates]
        )
    
    await db.commit()
```

### PostgreSQL-Specific Optimizations

```python
from sqlalchemy.dialects.postgresql import insert as pg_insert

async def upsert_products(db: AsyncSession, products_data: List[Dict]):
    """Insert or update products using PostgreSQL's ON CONFLICT."""
    stmt = pg_insert(Product).values(products_data)
    stmt = stmt.on_conflict_do_update(
        index_elements=['sku'],
        set_=dict(
            name=stmt.excluded.name,
            price=stmt.excluded.price,
            stock_quantity=stmt.excluded.stock_quantity,
            updated_at=datetime.utcnow()
        )
    )
    await db.execute(stmt)
    await db.commit()
```

## Concurrent Processing

### Controlled Concurrency with Semaphores

```python
async def concurrent_bulk_processing(
    items: List[Any],
    process_func: Callable,
    max_concurrent: int = 10,
    batch_size: int = 100
):
    """Process items concurrently with controlled concurrency."""
    semaphore = asyncio.Semaphore(max_concurrent)  # Limit concurrent operations
    
    async def process_batch(batch: List[Any]) -> List[Any]:
        async with semaphore:  # Only max_concurrent batches run simultaneously
            return await process_func(batch)
    
    # Create batches
    batches = [items[i:i + batch_size] for i in range(0, len(items), batch_size)]
    
    # Process all batches concurrently (but limited by semaphore)
    results = await asyncio.gather(
        *[process_batch(batch) for batch in batches],
        return_exceptions=True
    )
    
    return results
```

### Example: External API Enrichment

```python
async def enrich_users_with_external_data(user_ids: List[int]):
    """Enrich users with data from external API concurrently."""
    semaphore = asyncio.Semaphore(5)  # Max 5 concurrent API calls
    
    async def fetch_user_data(user_id: int):
        async with semaphore:
            async with httpx.AsyncClient() as client:
                response = await client.get(f"https://api.example.com/users/{user_id}")
                return response.json()
    
    # Fetch all users concurrently
    tasks = [fetch_user_data(user_id) for user_id in user_ids]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    return results
```

## Background Task Management

### Simple Background Tasks

```python
@router.post("/users/import")
async def import_users(
    users_data: List[UserCreate],
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    # Start background task
    background_tasks.add_task(bulk_import_users_task, users_data)
    
    # Return immediately
    return {"message": "Import started", "total_users": len(users_data)}

async def bulk_import_users_task(users_data: List[UserCreate]):
    """Background task for user import."""
    async with AsyncSessionLocal() as db:
        await BulkProcessingService.bulk_insert_users(db, users_data)
```

### Advanced Task Management with Progress Tracking

```python
class BulkTaskManager:
    def __init__(self):
        self.active_tasks = {}
        self.task_progress = {}
    
    async def start_bulk_task(self, task_id: str, task_func: Callable, items: List[Any]):
        # Initialize progress tracking
        self.task_progress[task_id] = {
            "status": "running",
            "total_items": len(items),
            "processed_items": 0,
            "errors": [],
            "started_at": datetime.utcnow()
        }
        
        # Start the task
        task = asyncio.create_task(
            self._execute_bulk_task(task_id, task_func, items)
        )
        self.active_tasks[task_id] = task
        
        return task_id
    
    async def _execute_bulk_task(self, task_id: str, task_func: Callable, items: List[Any]):
        try:
            batch_size = 100
            progress = self.task_progress[task_id]
            
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                await task_func(batch)
                
                # Update progress
                progress["processed_items"] += len(batch)
                
                logger.info(f"Task {task_id}: {progress['processed_items']}/{progress['total_items']} processed")
            
            progress["status"] = "completed"
            
        except Exception as e:
            progress["status"] = "failed"
            progress["errors"].append(str(e))
            raise
        finally:
            progress["completed_at"] = datetime.utcnow()
```

## Progress Tracking

### API Endpoints for Progress Monitoring

```python
@router.get("/tasks/{task_id}/progress")
async def get_task_progress(task_id: str):
    """Get current progress of a bulk task."""
    progress = bulk_task_manager.get_task_progress(task_id)
    
    if not progress:
        raise HTTPException(status_code=404, detail="Task not found")
    
    progress_percent = (progress["processed_items"] / progress["total_items"]) * 100
    
    return {
        **progress,
        "progress_percent": round(progress_percent, 2)
    }

@router.post("/tasks/{task_id}/cancel")
async def cancel_task(task_id: str):
    """Cancel a running bulk task."""
    success = await bulk_task_manager.cancel_task(task_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Task not found")
    
    return {"status": "cancelled"}
```

### Real-time Progress with WebSockets

```python
@router.websocket("/tasks/{task_id}/progress-ws")
async def task_progress_websocket(websocket: WebSocket, task_id: str):
    """WebSocket for real-time progress updates."""
    await websocket.accept()
    
    try:
        while True:
            progress = bulk_task_manager.get_task_progress(task_id)
            
            if not progress:
                await websocket.send_json({"error": "Task not found"})
                break
            
            await websocket.send_json(progress)
            
            if progress["status"] in ["completed", "failed", "cancelled"]:
                break
            
            await asyncio.sleep(1)  # Update every second
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for task {task_id}")
```

## Error Handling

### Robust Error Handling for Bulk Operations

```python
async def robust_bulk_processing(items: List[Any], process_func: Callable):
    """Bulk processing with comprehensive error handling."""
    successful_items = []
    failed_items = []
    
    # Process in batches to isolate failures
    batch_size = 100
    for i in range(0, len(items), batch_size):
        batch = items[i:i + batch_size]
        
        try:
            # Try to process entire batch
            results = await process_func(batch)
            successful_items.extend(results)
            
        except Exception as batch_error:
            logger.warning(f"Batch failed, processing items individually: {batch_error}")
            
            # Fall back to individual processing
            for item in batch:
                try:
                    result = await process_func([item])
                    successful_items.extend(result)
                except Exception as item_error:
                    failed_items.append({
                        "item": item,
                        "error": str(item_error)
                    })
    
    return {
        "successful_count": len(successful_items),
        "failed_count": len(failed_items),
        "successful_items": successful_items,
        "failed_items": failed_items
    }
```

### Retry Logic for Transient Failures

```python
async def retry_bulk_operation(operation_func: Callable, max_retries: int = 3):
    """Retry bulk operations with exponential backoff."""
    for attempt in range(max_retries + 1):
        try:
            return await operation_func()
        except Exception as e:
            if attempt == max_retries:
                logger.error(f"Operation failed after {max_retries} retries: {e}")
                raise
            
            wait_time = 2 ** attempt  # Exponential backoff
            logger.warning(f"Attempt {attempt + 1} failed, retrying in {wait_time}s: {e}")
            await asyncio.sleep(wait_time)
```

## Real-world Examples

### 1. CSV File Import

```python
@router.post("/users/import-csv")
async def import_users_from_csv(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks
):
    """Import users from CSV file."""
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
                password=row['password']
            )
            users_data.append(user_data)
        except Exception as e:
            logger.warning(f"Skipping invalid row: {row}, error: {e}")
    
    task_id = f"csv_import_{uuid.uuid4().hex[:8]}"
    
    # Start background import
    background_tasks.add_task(bulk_import_users_task, task_id, users_data)
    
    return {
        "task_id": task_id,
        "total_users": len(users_data),
        "message": "CSV import started"
    }
```

### 2. Data Enrichment from External APIs

```python
@router.post("/products/enrich")
async def enrich_products_with_external_data(
    product_ids: List[int],
    background_tasks: BackgroundTasks
):
    """Enrich products with data from external APIs."""
    task_id = f"product_enrich_{uuid.uuid4().hex[:8]}"
    
    background_tasks.add_task(
        enrich_products_task,
        task_id,
        product_ids
    )
    
    return {
        "task_id": task_id,
        "total_products": len(product_ids),
        "message": "Product enrichment started"
    }

async def enrich_products_task(task_id: str, product_ids: List[int]):
    """Background task to enrich products with external data."""
    
    async def enrich_batch(batch: List[int]):
        # Fetch external data concurrently
        enriched_data = await bulk_external_api_calls(
            [{"id": pid} for pid in batch],
            "https://external-api.com/products",
            max_concurrent=5
        )
        
        # Update database with enriched data
        async with AsyncSessionLocal() as db:
            for data in enriched_data:
                if data.get("external_data"):
                    await update_product_with_external_data(db, data)
    
    # Process with progress tracking
    await bulk_task_manager.start_bulk_task(
        task_id=task_id,
        task_func=enrich_batch,
        items=product_ids,
        batch_size=50
    )
```

### 3. Batch Report Generation

```python
@router.post("/reports/generate")
async def generate_bulk_reports(
    report_requests: List[Dict[str, Any]],
    background_tasks: BackgroundTasks
):
    """Generate multiple reports in background."""
    task_id = f"report_gen_{uuid.uuid4().hex[:8]}"
    
    background_tasks.add_task(
        generate_reports_task,
        task_id,
        report_requests
    )
    
    return {
        "task_id": task_id,
        "total_reports": len(report_requests),
        "message": "Report generation started"
    }

async def generate_reports_task(task_id: str, report_requests: List[Dict[str, Any]]):
    """Generate reports concurrently."""
    
    async def generate_report_batch(batch: List[Dict[str, Any]]):
        semaphore = asyncio.Semaphore(3)  # Limit concurrent report generation
        
        async def generate_single_report(request: Dict[str, Any]):
            async with semaphore:
                # Generate report (CPU-intensive, might need process pool)
                report_data = await create_report(request)
                
                # Save to file storage
                filename = f"report_{request['id']}_{datetime.now().isoformat()}.pdf"
                await save_report_to_storage(filename, report_data)
                
                return {"request_id": request["id"], "filename": filename}
        
        tasks = [generate_single_report(req) for req in batch]
        return await asyncio.gather(*tasks)
    
    await bulk_task_manager.start_bulk_task(
        task_id=task_id,
        task_func=generate_report_batch,
        items=report_requests,
        batch_size=10
    )
```

## Performance Considerations

### Database Connection Management

```python
# Use connection pooling for bulk operations
async_engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,              # Increase pool size for bulk operations
    max_overflow=10,           # Allow temporary overflow
    pool_pre_ping=True,
    pool_recycle=3600
)
```

### Memory Management

```python
async def memory_efficient_bulk_processing(items: List[Any], batch_size: int = 1000):
    """Process items in batches to avoid memory issues."""
    
    for i in range(0, len(items), batch_size):
        batch = items[i:i + batch_size]
        
        # Process batch
        await process_batch(batch)
        
        # Optional: Force garbage collection for large datasets
        import gc
        gc.collect()
```

### Monitoring and Metrics

```python
from prometheus_client import Counter, Histogram, Gauge

# Metrics for bulk operations
BULK_OPERATIONS_TOTAL = Counter('bulk_operations_total', 'Total bulk operations', ['operation_type'])
BULK_OPERATION_DURATION = Histogram('bulk_operation_duration_seconds', 'Bulk operation duration')
ACTIVE_BULK_TASKS = Gauge('active_bulk_tasks', 'Number of active bulk tasks')

async def monitored_bulk_operation(operation_func: Callable, operation_type: str):
    """Wrap bulk operations with monitoring."""
    BULK_OPERATIONS_TOTAL.labels(operation_type=operation_type).inc()
    ACTIVE_BULK_TASKS.inc()
    
    start_time = time.time()
    try:
        result = await operation_func()
        return result
    finally:
        duration = time.time() - start_time
        BULK_OPERATION_DURATION.observe(duration)
        ACTIVE_BULK_TASKS.dec()
```

## Usage Examples

### Starting a Bulk Import

```bash
# Import users from JSON
curl -X POST "http://localhost:8000/bulk/users/import" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '[
    {"email": "user1@example.com", "username": "user1", "password": "password123"},
    {"email": "user2@example.com", "username": "user2", "password": "password123"}
  ]'

# Response: {"task_id": "user_import_a1b2c3d4", "status": "started", "total_users": 2}
```

### Checking Progress

```bash
# Get progress
curl "http://localhost:8000/bulk/tasks/user_import_a1b2c3d4/progress" \
  -H "Authorization: Bearer <token>"

# Response: {
#   "status": "running",
#   "total_items": 2,
#   "processed_items": 1,
#   "progress_percent": 50.0,
#   "started_at": "2023-01-01T10:00:00Z"
# }
```

### Real-time Progress with WebSocket

```javascript
// JavaScript client for real-time progress
const ws = new WebSocket('ws://localhost:8000/bulk/tasks/user_import_a1b2c3d4/progress-ws');

ws.onmessage = function(event) {
    const progress = JSON.parse(event.data);
    console.log(`Progress: ${progress.progress_percent}%`);
    
    if (progress.status === 'completed') {
        console.log('Task completed!');
        ws.close();
    }
};
```

This comprehensive bulk processing system provides efficient, scalable, and monitorable background task processing for your FastAPI application.
