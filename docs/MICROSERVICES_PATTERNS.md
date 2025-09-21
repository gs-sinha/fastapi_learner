# Microservices Patterns in FastAPI

This document explains the microservices patterns and architectural decisions implemented in this FastAPI project.

## Table of Contents
1. [Service Layer Architecture](#service-layer-architecture)
2. [Dependency Injection](#dependency-injection)
3. [Middleware Patterns](#middleware-patterns)
4. [Configuration Management](#configuration-management)
5. [Error Handling Strategy](#error-handling-strategy)
6. [Database Patterns](#database-patterns)
7. [Background Task Patterns](#background-task-patterns)
8. [API Design Patterns](#api-design-patterns)

## Service Layer Architecture

### Layered Architecture

```
┌─────────────────────┐
│   API Layer        │  ← Controllers/Routers
│   (app/api/)       │
├─────────────────────┤
│   Service Layer    │  ← Business Logic
│   (app/services/)  │
├─────────────────────┤
│   Model Layer      │  ← Data Models
│   (app/models/)    │
├─────────────────────┤
│   Database Layer   │  ← SQLAlchemy Core
│   (app/core/)      │
└─────────────────────┘
```

### Service Layer Pattern

**Purpose**: Separate business logic from API controllers and database operations.

```python
# app/services/user_service.py
class UserService:
    """
    Service layer for user operations.
    
    Benefits:
    - Encapsulates business logic
    - Reusable across different API endpoints
    - Easier to test in isolation
    - Consistent error handling
    """
    
    @staticmethod
    async def create_user(db: AsyncSession, user_data: UserCreate) -> User:
        # Business logic: validation, transformation, rules
        existing_user = await UserService.get_user_by_email(db, user_data.email)
        if existing_user:
            raise ValueError("User with this email already exists")
        
        # Password hashing (business rule)
        hashed_password = User.hash_password(user_data.password)
        
        # Database operation
        db_user = User(
            email=user_data.email,
            username=user_data.username,
            hashed_password=hashed_password,
            is_active=user_data.is_active,
        )
        
        db.add(db_user)
        await db.flush()
        await db.refresh(db_user)
        
        return db_user
```

**Controller Layer** (thin, focused on HTTP concerns):
```python
# app/api/users.py
@router.post("/", response_model=User, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Controller is thin - delegates to service layer.
    
    Responsibilities:
    - HTTP request/response handling
    - Authentication/authorization
    - Input validation (via Pydantic)
    - Error translation to HTTP status codes
    """
    try:
        user = await UserService.create_user(db, user_data)
        logger.info(f"Admin {current_user.username} created user: {user.username}")
        return user
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
```

### Domain-Driven Design Elements

**Entities and Value Objects**:
```python
# app/models/order.py
class Order(Base):
    """
    Aggregate root for order domain.
    
    Contains business logic and invariants.
    """
    def add_item(self, product: Product, quantity: int):
        """Business rule: Can't add items to shipped orders."""
        if self.status in [OrderStatus.SHIPPED, OrderStatus.DELIVERED]:
            raise ValueError("Cannot modify shipped orders")
        
        item = OrderItem(
            product_id=product.id,
            quantity=quantity,
            unit_price=product.price,
            total_price=product.price * quantity
        )
        self.items.append(item)
        self.update_total()
    
    def update_total(self):
        """Business rule: Total is sum of all items."""
        self.total_amount = sum(item.total_price for item in self.items)
```

## Dependency Injection

### Dependency Inversion Principle

FastAPI's dependency injection system implements the Dependency Inversion Principle:

```python
# app/core/dependencies.py

# High-level modules depend on abstractions (interfaces)
async def get_db() -> AsyncSession:
    """Database dependency - can be easily mocked or replaced."""
    async for session in get_async_session():
        yield session

async def get_external_api_service():
    """Service dependency - swappable implementation."""
    return external_api_service

# Controllers depend on abstractions, not concrete implementations
@router.get("/users/{user_id}")
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),  # ← Injected dependency
    external_service = Depends(get_external_api_service)  # ← Injected dependency
):
    """Controller doesn't know about concrete database or service implementations."""
    user = await UserService.get_user_by_id(db, user_id)
    external_data = await external_service.fetch_user(user_id)
    return {"user": user, "external_data": external_data}
```

### Authentication Dependencies

**Layered Authentication**:
```python
# Basic token verification
async def verify_token(credentials = Depends(security)) -> Optional[str]:
    """Extract and verify JWT token."""
    # Implementation...

# User lookup
async def get_current_user(
    db: AsyncSession = Depends(get_db),
    username: str = Depends(verify_token)
):
    """Get authenticated user from database."""
    # Implementation...

# Additional authorization layers
async def get_current_superuser(current_user = Depends(get_current_user)):
    """Ensure user has admin privileges."""
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return current_user

# Usage in endpoints
@router.get("/admin/users")
async def admin_endpoint(admin_user = Depends(get_current_superuser)):
    """Only superusers can access this endpoint."""
    pass
```

### Custom Dependency Classes

```python
class PaginationParams:
    """Reusable pagination dependency."""
    
    def __init__(self, skip: int = 0, limit: int = 100):
        if skip < 0:
            raise HTTPException(400, detail="Skip must be non-negative")
        if limit <= 0 or limit > 1000:
            raise HTTPException(400, detail="Limit must be between 1 and 1000")
        self.skip = skip
        self.limit = limit

# Usage
@router.get("/products")
async def get_products(
    pagination: PaginationParams = Depends(),  # Automatic validation
    db: AsyncSession = Depends(get_db)
):
    products = await ProductService.get_products(
        db, skip=pagination.skip, limit=pagination.limit
    )
    return products
```

## Middleware Patterns

### Request/Response Lifecycle

```python
# app/core/middleware.py
class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Centralized request logging and timing.
    
    Microservices pattern: Cross-cutting concerns handled in middleware.
    """
    
    async def dispatch(self, request: Request, call_next):
        # Pre-processing
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        start_time = time.time()
        
        logger.info(f"Request started: {request.method} {request.url.path} [ID: {request_id}]")
        
        # Process request
        response = await call_next(request)
        
        # Post-processing
        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = str(process_time)
        response.headers["X-Request-ID"] = request_id
        
        logger.info(f"Request completed: [ID: {request_id}] [Time: {process_time:.4f}s]")
        
        return response
```

### Security Middleware

```python
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Add security headers to all responses.
    
    Microservices pattern: Security as a cross-cutting concern.
    """
    
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        
        # Security headers for all responses
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
        
        return response
```

### CORS Configuration

```python
def setup_cors_middleware(app):
    """
    Configure CORS for microservices architecture.
    
    Allows frontend applications to consume the API.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],  # React dev server
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Process-Time", "X-Request-ID"]
    )
```

## Configuration Management

### Environment-Based Configuration

```python
# app/core/config.py
class Settings(BaseSettings):
    """
    Centralized configuration management.
    
    Microservices pattern: 12-factor app configuration.
    """
    # Database
    database_url: str = "sqlite+aiosqlite:///./fastapi_learn.db"
    
    # Security
    secret_key: str = "dev-secret-key"
    
    # External services
    jsonplaceholder_base_url: str = "https://jsonplaceholder.typicode.com"
    
    # Performance tuning
    max_connections_per_pool: int = 20
    
    class Config:
        env_file = ".env"  # Load from environment file
        case_sensitive = False

# Global settings instance
settings = Settings()
```

**Environment-Specific Overrides**:
```bash
# .env.development
DATABASE_URL=sqlite+aiosqlite:///./dev.db
SECRET_KEY=dev-secret-key
DEBUG=true

# .env.production
DATABASE_URL=postgresql+asyncpg://user:pass@db:5432/prod
SECRET_KEY=super-secure-production-key
DEBUG=false
```

## Error Handling Strategy

### Layered Error Handling

```python
# Service layer - domain-specific errors
class UserService:
    @staticmethod
    async def create_user(db: AsyncSession, user_data: UserCreate):
        try:
            # Business logic
            if await UserService.get_user_by_email(db, user_data.email):
                raise ValueError("User already exists")  # Domain error
            
            # Database operation
            user = User(**user_data.dict())
            db.add(user)
            await db.flush()
            return user
            
        except IntegrityError:
            raise ValueError("Database constraint violation")  # Translate to domain error

# API layer - HTTP-specific errors
@router.post("/users/")
async def create_user(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    try:
        user = await UserService.create_user(db, user_data)
        return user
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))  # HTTP error

# Global error handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Catch-all error handler for unhandled exceptions.
    
    Provides consistent error responses and logging.
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "request_id": getattr(request.state, 'request_id', 'unknown')
        }
    )
```

### Circuit Breaker Pattern

```python
class CircuitBreaker:
    """
    Circuit breaker for external service calls.
    
    Microservices pattern: Fault tolerance and resilience.
    """
    
    def __init__(self, failure_threshold=5, timeout=60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
    
    async def call(self, func, *args, **kwargs):
        if self.state == "OPEN":
            if time.time() - self.last_failure_time > self.timeout:
                self.state = "HALF_OPEN"
            else:
                raise Exception("Circuit breaker is OPEN")
        
        try:
            result = await func(*args, **kwargs)
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failure_count = 0
            return result
            
        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
            
            raise e
```

## Database Patterns

### Repository Pattern

```python
# Abstract repository interface
class UserRepository:
    """Abstract repository for user operations."""
    
    async def get_by_id(self, user_id: int) -> Optional[User]:
        raise NotImplementedError
    
    async def get_by_email(self, email: str) -> Optional[User]:
        raise NotImplementedError
    
    async def create(self, user: User) -> User:
        raise NotImplementedError

# Concrete implementation
class SQLAlchemyUserRepository(UserRepository):
    """SQLAlchemy implementation of user repository."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def get_by_id(self, user_id: int) -> Optional[User]:
        stmt = select(User).where(User.id == user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_email(self, email: str) -> Optional[User]:
        stmt = select(User).where(User.email == email)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create(self, user: User) -> User:
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        return user
```

### Unit of Work Pattern

```python
class UnitOfWork:
    """
    Unit of Work pattern for transaction management.
    
    Ensures all operations in a business transaction succeed or fail together.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.users = SQLAlchemyUserRepository(db)
        self.products = SQLAlchemyProductRepository(db)
        self.orders = SQLAlchemyOrderRepository(db)
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            await self.rollback()
        else:
            await self.commit()
    
    async def commit(self):
        await self.db.commit()
    
    async def rollback(self):
        await self.db.rollback()

# Usage
async def create_order_with_inventory_update(order_data: OrderCreate, user_id: int):
    async with UnitOfWork(db) as uow:
        # Create order
        order = await uow.orders.create(order_data, user_id)
        
        # Update inventory for each item
        for item in order_data.items:
            product = await uow.products.get_by_id(item.product_id)
            product.stock_quantity -= item.quantity
            await uow.products.update(product)
        
        # Transaction commits automatically if no exceptions
        return order
```

## Background Task Patterns

### Task Queue Pattern

```python
# app/core/tasks.py
class TaskManager:
    """
    Background task manager for async processing.
    
    Microservices pattern: Asynchronous processing and job queues.
    """
    
    def __init__(self):
        self.running = False
        self.tasks = []
        self.queue = asyncio.Queue()
    
    async def start(self):
        """Start background task workers."""
        self.running = True
        
        # Start worker tasks
        for i in range(3):  # 3 worker tasks
            worker = asyncio.create_task(self.worker(f"worker-{i}"))
            self.tasks.append(worker)
        
        logger.info("Task manager started with 3 workers")
    
    async def worker(self, name: str):
        """Worker task that processes jobs from queue."""
        while self.running:
            try:
                # Get task from queue
                task_func, args, kwargs = await self.queue.get()
                
                logger.info(f"{name} processing task: {task_func.__name__}")
                
                # Execute task
                await task_func(*args, **kwargs)
                
                # Mark task as done
                self.queue.task_done()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in {name}: {e}")
    
    async def add_task(self, func, *args, **kwargs):
        """Add task to queue."""
        await self.queue.put((func, args, kwargs))
        logger.info(f"Task added to queue: {func.__name__}")
    
    async def stop(self):
        """Stop task manager and workers."""
        self.running = False
        
        # Cancel all worker tasks
        for task in self.tasks:
            task.cancel()
        
        await asyncio.gather(*self.tasks, return_exceptions=True)
        logger.info("Task manager stopped")

# Usage in endpoints
@router.post("/orders/")
async def create_order(
    order_data: OrderCreate,
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_user)
):
    order = await OrderService.create_order(db, current_user.id, order_data)
    
    # Add background task for order processing
    background_tasks.add_task(process_order_payment, order.id)
    background_tasks.add_task(send_order_confirmation, order.id)
    
    return order
```

### Retry Pattern

```python
async def retry_task(func, max_retries=3, backoff_factor=2):
    """
    Retry pattern for background tasks.
    
    Provides resilience for transient failures.
    """
    for attempt in range(max_retries + 1):
        try:
            return await func()
        except Exception as e:
            if attempt == max_retries:
                logger.error(f"Task failed after {max_retries} retries: {e}")
                raise
            
            wait_time = backoff_factor ** attempt
            logger.warning(f"Task failed, retrying in {wait_time}s: {e}")
            await asyncio.sleep(wait_time)

# Usage
async def send_email_with_retry(order_id: int):
    await retry_task(
        lambda: send_order_confirmation_email(order_id),
        max_retries=3
    )
```

## API Design Patterns

### RESTful Resource Design

```python
# User resource
users_router = APIRouter(prefix="/users", tags=["users"])

@users_router.get("/")                    # GET /users - List users
@users_router.post("/")                   # POST /users - Create user
@users_router.get("/{user_id}")           # GET /users/123 - Get user
@users_router.put("/{user_id}")           # PUT /users/123 - Update user
@users_router.delete("/{user_id}")        # DELETE /users/123 - Delete user

# Nested resources
@users_router.get("/{user_id}/orders")    # GET /users/123/orders
@users_router.post("/{user_id}/orders")   # POST /users/123/orders
```

### Response Model Patterns

```python
# Different models for different use cases
class UserCreate(BaseModel):
    """Request model for user creation."""
    email: EmailStr
    username: str
    password: str

class User(BaseModel):
    """Public response model (no sensitive data)."""
    id: int
    email: EmailStr
    username: str
    is_active: bool
    created_at: datetime

class UserInDB(User):
    """Internal model with sensitive data."""
    hashed_password: str

# Endpoint with proper response models
@router.post("/users/", response_model=User)  # Returns User, not UserInDB
async def create_user(user_data: UserCreate):
    # Implementation...
```

### Pagination Pattern

```python
class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response."""
    items: List[T]
    total: int
    page: int
    size: int
    pages: int

@router.get("/users/", response_model=PaginatedResponse[User])
async def get_users(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    # Calculate offset
    offset = (page - 1) * size
    
    # Get total count
    total = await UserService.count_users(db)
    
    # Get users for current page
    users = await UserService.get_users(db, skip=offset, limit=size)
    
    return PaginatedResponse(
        items=users,
        total=total,
        page=page,
        size=size,
        pages=(total + size - 1) // size  # Ceiling division
    )
```

### API Versioning

```python
# Version-specific routers
v1_router = APIRouter(prefix="/v1")
v2_router = APIRouter(prefix="/v2")

# Include version-specific endpoints
v1_router.include_router(users_v1.router, prefix="/users")
v2_router.include_router(users_v2.router, prefix="/users")

app.include_router(v1_router)
app.include_router(v2_router)

# Client specifies version in URL:
# GET /v1/users/ - Version 1 API
# GET /v2/users/ - Version 2 API
```

These patterns provide the foundation for building scalable, maintainable microservices with FastAPI. Each pattern addresses specific concerns in distributed systems and can be combined to create robust applications.
