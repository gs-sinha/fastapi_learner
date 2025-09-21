# Async Programming Concepts in FastAPI

This document explains the key async programming concepts demonstrated in this project, particularly for engineers coming from synchronous frameworks like Django.

## Table of Contents
1. [Why Async Programming?](#why-async-programming)
2. [The Event Loop](#the-event-loop)
3. [Async vs Sync Comparison](#async-vs-sync-comparison)
4. [Database Operations](#database-operations)
5. [HTTP Client Operations](#http-client-operations)
6. [Concurrency Patterns](#concurrency-patterns)
7. [Error Handling](#error-handling)
8. [Performance Considerations](#performance-considerations)

## Why Async Programming?

### The Problem with Synchronous Code

In traditional synchronous web frameworks like Django, each request is handled by a separate thread or process:

```python
# Django-style synchronous view
def get_user_profile(request, user_id):
    user = User.objects.get(id=user_id)              # Database I/O - blocks thread
    external_data = requests.get(f"api.com/users/{user_id}")  # HTTP I/O - blocks thread
    posts = Post.objects.filter(user=user)          # Database I/O - blocks thread
    
    return JsonResponse({
        "user": user,
        "external_data": external_data.json(),
        "posts": list(posts.values())
    })
```

**Problems:**
- Each I/O operation blocks the entire thread
- Need many threads to handle concurrent requests
- High memory usage (each thread uses ~8MB)
- Context switching overhead between threads
- Limited scalability (typically 100-1000 concurrent requests)

### The Async Solution

With async programming, I/O operations don't block the thread:

```python
# FastAPI async endpoint
@router.get("/users/{user_id}/profile")
async def get_user_profile(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    external_service: ExternalAPIService = Depends(get_external_api_service)
):
    # All three operations can run concurrently
    user_task = UserService.get_user_by_id(db, user_id)
    external_task = external_service.fetch_user(user_id)
    posts_task = PostService.get_user_posts(db, user_id)
    
    # Wait for all to complete
    user, external_data, posts = await asyncio.gather(
        user_task,
        external_task,
        posts_task
    )
    
    return {
        "user": user,
        "external_data": external_data,
        "posts": posts
    }
```

**Benefits:**
- Single thread handles thousands of concurrent requests
- No blocking on I/O operations
- Much lower memory usage
- Better CPU utilization
- Higher throughput (10,000+ concurrent requests possible)

## The Event Loop

The event loop is the heart of async programming in Python:

```python
import asyncio

async def main():
    # Schedule multiple coroutines
    tasks = [
        fetch_user(1),
        fetch_user(2),
        fetch_user(3)
    ]
    
    # Event loop manages execution
    results = await asyncio.gather(*tasks)
    return results

# The event loop runs the coroutines
asyncio.run(main())
```

**Key Concepts:**
- **Coroutine**: A function defined with `async def`
- **Awaitable**: An object that can be waited for with `await`
- **Task**: A coroutine scheduled for execution
- **Event Loop**: Manages and executes tasks

## Async vs Sync Comparison

### Database Operations

**Synchronous (Django ORM):**
```python
def get_user_orders(user_id):
    user = User.objects.get(id=user_id)           # Blocks
    orders = Order.objects.filter(user=user)     # Blocks
    for order in orders:
        order.items = OrderItem.objects.filter(order=order)  # Blocks for each order
    return orders
```

**Asynchronous (SQLAlchemy):**
```python
async def get_user_orders(db: AsyncSession, user_id: int):
    # Single query with eager loading - non-blocking
    stmt = (
        select(User)
        .options(
            selectinload(User.orders)
            .selectinload(Order.items)
        )
        .where(User.id == user_id)
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    return user.orders if user else []
```

### HTTP Client Operations

**Synchronous (requests):**
```python
import requests

def fetch_multiple_users(user_ids):
    results = []
    for user_id in user_ids:
        response = requests.get(f"api.com/users/{user_id}")  # Blocks for each request
        results.append(response.json())
    return results

# For 10 users with 100ms latency each = 1000ms total
```

**Asynchronous (httpx):**
```python
import httpx
import asyncio

async def fetch_multiple_users(user_ids):
    async with httpx.AsyncClient() as client:
        tasks = [
            client.get(f"api.com/users/{user_id}") 
            for user_id in user_ids
        ]
        responses = await asyncio.gather(*tasks)  # All requests concurrent
        return [r.json() for r in responses]

# For 10 users with 100ms latency each = ~100ms total
```

## Database Operations

### Session Management

**Connection Pooling:**
```python
# Configure async engine with connection pool
async_engine = create_async_engine(
    "postgresql+asyncpg://user:pass@localhost/db",
    pool_size=20,          # Number of connections in pool
    max_overflow=0,        # Additional connections beyond pool_size
    pool_pre_ping=True,    # Validate connections before use
    echo=True             # Log SQL queries
)
```

**Session Lifecycle:**
```python
async def get_async_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()    # Commit transaction
        except Exception:
            await session.rollback()  # Rollback on error
            raise
        finally:
            await session.close()    # Always close session
```

### Query Patterns

**Basic Async Query:**
```python
async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()
```

**Relationship Loading:**
```python
# Eager loading (single query)
async def get_user_with_orders(db: AsyncSession, user_id: int):
    stmt = (
        select(User)
        .options(selectinload(User.orders))  # Load orders in same query
        .where(User.id == user_id)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()

# Lazy loading (multiple queries)
async def get_user_orders_lazy(db: AsyncSession, user_id: int):
    user = await get_user_by_id(db, user_id)
    if user:
        # This triggers a separate query
        orders_stmt = select(Order).where(Order.user_id == user.id)
        result = await db.execute(orders_stmt)
        user.orders = result.scalars().all()
    return user
```

**Complex Queries:**
```python
async def get_product_stats(db: AsyncSession):
    # Aggregation query
    stmt = select(
        func.count(Product.id).label('total'),
        func.sum(Product.stock_quantity).label('total_stock'),
        func.avg(Product.price).label('avg_price')
    )
    result = await db.execute(stmt)
    return result.one()

# Category breakdown
async def get_category_stats(db: AsyncSession):
    stmt = (
        select(Product.category, func.count(Product.id))
        .group_by(Product.category)
        .order_by(func.count(Product.id).desc())
    )
    result = await db.execute(stmt)
    return result.all()
```

### Transaction Management

**Explicit Transactions:**
```python
async def transfer_inventory(db: AsyncSession, from_product: int, to_product: int, quantity: int):
    async with db.begin():  # Explicit transaction
        # Decrease stock from source
        stmt1 = update(Product).where(Product.id == from_product).values(
            stock_quantity=Product.stock_quantity - quantity
        )
        await db.execute(stmt1)
        
        # Increase stock in destination
        stmt2 = update(Product).where(Product.id == to_product).values(
            stock_quantity=Product.stock_quantity + quantity
        )
        await db.execute(stmt2)
        
        # Transaction commits automatically or rolls back on exception
```

## HTTP Client Operations

### Basic Async HTTP Client

```python
class ExternalAPIService:
    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(
                max_keepalive_connections=20,
                max_connections=100
            )
        )
    
    async def fetch_user(self, user_id: int):
        response = await self.client.get(f"/users/{user_id}")
        response.raise_for_status()
        return response.json()
    
    async def close(self):
        await self.client.aclose()  # Clean up connections
```

### Concurrent Requests

```python
async def fetch_multiple_users_concurrent(user_ids: List[int]):
    async with httpx.AsyncClient() as client:
        # Create tasks for all requests
        tasks = [
            client.get(f"https://api.example.com/users/{user_id}")
            for user_id in user_ids
        ]
        
        # Execute all requests concurrently
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        results = []
        for i, response in enumerate(responses):
            if isinstance(response, Exception):
                logger.error(f"Error fetching user {user_ids[i]}: {response}")
                results.append(None)
            else:
                results.append(response.json())
        
        return results
```

### Retry Logic

```python
async def fetch_with_retry(url: str, max_retries: int = 3):
    for attempt in range(max_retries + 1):
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url)
                response.raise_for_status()
                return response.json()
                
        except httpx.HTTPStatusError as e:
            if e.response.status_code < 500:  # Don't retry client errors
                raise
            if attempt == max_retries:
                raise
                
        except httpx.RequestError as e:
            if attempt == max_retries:
                raise
        
        # Exponential backoff
        wait_time = 2 ** attempt
        await asyncio.sleep(wait_time)
```

## Concurrency Patterns

### asyncio.gather()

```python
# Wait for all tasks to complete
async def fetch_user_profile(user_id: int):
    user_task = fetch_user(user_id)
    posts_task = fetch_user_posts(user_id)
    friends_task = fetch_user_friends(user_id)
    
    # All requests run concurrently
    user, posts, friends = await asyncio.gather(
        user_task,
        posts_task,
        friends_task
    )
    
    return {"user": user, "posts": posts, "friends": friends}
```

### asyncio.as_completed()

```python
# Process results as they complete
async def fetch_and_process_users(user_ids: List[int]):
    tasks = [fetch_user(user_id) for user_id in user_ids]
    
    results = []
    for task in asyncio.as_completed(tasks):
        user = await task
        processed_user = process_user(user)  # Process immediately
        results.append(processed_user)
    
    return results
```

### asyncio.wait()

```python
# More control over task completion
async def fetch_with_timeout(user_ids: List[int], timeout: float):
    tasks = [fetch_user(user_id) for user_id in user_ids]
    
    done, pending = await asyncio.wait(
        tasks,
        timeout=timeout,
        return_when=asyncio.FIRST_EXCEPTION
    )
    
    # Cancel pending tasks
    for task in pending:
        task.cancel()
    
    # Get results from completed tasks
    results = []
    for task in done:
        try:
            result = await task
            results.append(result)
        except Exception as e:
            logger.error(f"Task failed: {e}")
    
    return results
```

### Semaphores for Rate Limiting

```python
# Limit concurrent operations
class RateLimitedService:
    def __init__(self, max_concurrent=10):
        self.semaphore = asyncio.Semaphore(max_concurrent)
    
    async def fetch_user(self, user_id: int):
        async with self.semaphore:  # Only 10 concurrent requests
            async with httpx.AsyncClient() as client:
                response = await client.get(f"/users/{user_id}")
                return response.json()
```

## Error Handling

### Exception Handling in Async Code

```python
async def robust_user_fetch(user_id: int):
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"/users/{user_id}")
            response.raise_for_status()
            return response.json()
            
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None  # User not found
        logger.error(f"HTTP error {e.response.status_code}: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"External API error: {e}"
        )
        
    except httpx.RequestError as e:
        logger.error(f"Request error: {e}")
        raise HTTPException(
            status_code=503,
            detail="External service unavailable"
        )
        
    except asyncio.TimeoutError:
        logger.error(f"Timeout fetching user {user_id}")
        raise HTTPException(
            status_code=504,
            detail="Request timeout"
        )
```

### Database Error Handling

```python
async def create_user_safe(db: AsyncSession, user_data: UserCreate):
    try:
        # Create user
        db_user = User(**user_data.dict())
        db.add(db_user)
        await db.flush()  # Get ID without committing
        await db.refresh(db_user)
        return db_user
        
    except IntegrityError as e:
        await db.rollback()
        if "unique constraint" in str(e).lower():
            raise HTTPException(
                status_code=400,
                detail="User already exists"
            )
        raise HTTPException(
            status_code=400,
            detail="Database constraint violation"
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating user: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )
```

## Performance Considerations

### When to Use Async

**Good for Async:**
- I/O-bound operations (database, HTTP requests, file operations)
- High-concurrency applications
- Real-time applications (WebSocket, SSE)
- Microservices with many external calls

**Not Ideal for Async:**
- CPU-intensive tasks (use multiprocessing instead)
- Simple CRUD applications with low concurrency
- Legacy code that can't be easily converted

### Measuring Performance

```python
import time
import asyncio

# Benchmark sync vs async
def sync_fetch_all(user_ids):
    start = time.time()
    results = []
    for user_id in user_ids:
        # Simulate 100ms I/O operation
        time.sleep(0.1)
        results.append(f"User {user_id}")
    
    duration = time.time() - start
    return results, duration

async def async_fetch_all(user_ids):
    start = time.time()
    
    async def fetch_user(user_id):
        await asyncio.sleep(0.1)  # Simulate 100ms I/O
        return f"User {user_id}"
    
    tasks = [fetch_user(user_id) for user_id in user_ids]
    results = await asyncio.gather(*tasks)
    
    duration = time.time() - start
    return results, duration

# Test with 10 users
user_ids = list(range(1, 11))

# Sync: ~1000ms (10 * 100ms)
sync_results, sync_time = sync_fetch_all(user_ids)

# Async: ~100ms (concurrent execution)
async_results, async_time = asyncio.run(async_fetch_all(user_ids))

print(f"Sync time: {sync_time:.2f}s")
print(f"Async time: {async_time:.2f}s")
print(f"Speedup: {sync_time / async_time:.1f}x")
```

### Memory Usage

```python
# Async uses much less memory
import tracemalloc

# Sync version - one thread per request
def sync_handler():
    # Each thread uses ~8MB stack space
    data = [i for i in range(10000)]
    return sum(data)

# Async version - single thread, multiple coroutines
async def async_handler():
    # Coroutines use minimal memory (~1KB each)
    data = [i for i in range(10000)]
    return sum(data)

# 1000 concurrent requests:
# Sync: ~8GB memory (1000 threads * 8MB)
# Async: ~1MB memory (1000 coroutines * 1KB)
```

### Best Practices

1. **Use Connection Pooling:**
   ```python
   # Configure appropriate pool sizes
   async_engine = create_async_engine(
       DATABASE_URL,
       pool_size=20,        # Adjust based on load
       max_overflow=0,      # Prevent connection leaks
       pool_pre_ping=True   # Verify connections
   )
   ```

2. **Batch Operations:**
   ```python
   # Instead of multiple single queries
   async def get_users_inefficient(db: AsyncSession, user_ids: List[int]):
       users = []
       for user_id in user_ids:
           user = await get_user_by_id(db, user_id)  # N queries
           users.append(user)
       return users
   
   # Use a single batch query
   async def get_users_efficient(db: AsyncSession, user_ids: List[int]):
       stmt = select(User).where(User.id.in_(user_ids))
       result = await db.execute(stmt)
       return result.scalars().all()
   ```

3. **Limit Concurrency:**
   ```python
   # Prevent overwhelming external services
   semaphore = asyncio.Semaphore(10)  # Max 10 concurrent requests
   
   async def fetch_with_limit(url):
       async with semaphore:
           async with httpx.AsyncClient() as client:
               return await client.get(url)
   ```

4. **Use Timeouts:**
   ```python
   # Always set timeouts for external calls
   async with httpx.AsyncClient(timeout=30.0) as client:
       response = await client.get(url)
   ```

This covers the essential async programming concepts demonstrated in the FastAPI project. The key is understanding that async programming is about efficiently managing I/O operations, not making individual operations faster, but allowing many operations to run concurrently.
