# FastAPI Async Learning Project

A comprehensive FastAPI application demonstrating async programming patterns, microservices architecture, and modern Python web development practices.

## 🎯 Project Overview

This project is designed for senior engineers transitioning from synchronous frameworks (like Django) to async programming with FastAPI. It covers:

- **Async Programming**: Non-blocking I/O operations with SQLAlchemy and HTTP clients
- **Microservices Patterns**: Dependency injection, middleware, and service layer architecture
- **Database Operations**: Async SQLAlchemy with complex relationships and transactions
- **External API Integration**: Async HTTP client with retry logic and concurrent requests
- **Background Tasks**: Async task processing and job management
- **Authentication & Authorization**: JWT-based auth with role-based access control
- **Production Patterns**: Health checks, monitoring, error handling, and graceful shutdown

## 🏗️ Architecture

```
app/
├── api/           # API endpoints (routers)
│   ├── auth.py    # Authentication endpoints
│   ├── users.py   # User management
│   ├── products.py # Product catalog
│   ├── orders.py  # Order processing
│   └── external.py # External API integration
├── core/          # Core application components
│   ├── config.py  # Configuration management
│   ├── database.py # Async database setup
│   ├── middleware.py # Request/response middleware
│   └── dependencies.py # Dependency injection
├── models/        # SQLAlchemy models
│   ├── user.py    # User model
│   ├── product.py # Product model
│   └── order.py   # Order and OrderItem models
├── schemas/       # Pydantic schemas
│   ├── user.py    # User request/response schemas
│   ├── product.py # Product schemas
│   └── order.py   # Order schemas
├── services/      # Business logic layer
│   ├── user_service.py # User operations
│   ├── product_service.py # Product operations
│   ├── order_service.py # Order processing
│   └── external_service.py # External API client
└── main.py        # FastAPI application
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- pip or poetry for dependency management

### Installation

1. **Clone and navigate to the project:**
   ```bash
   cd fastapi_learn
   ```

2. **Create and activate virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\\Scripts\\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application:**
   ```bash
   python -m app.main
   ```
   
   Or using uvicorn directly:
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. **Access the application:**
   - API Documentation: http://localhost:8000/docs
   - ReDoc Documentation: http://localhost:8000/redoc
   - Health Check: http://localhost:8000/health

## 📚 Key Learning Concepts

### 1. Async Programming Fundamentals

**Why Async?**
- **Higher Concurrency**: Handle thousands of concurrent requests with fewer resources
- **Non-blocking I/O**: Database and HTTP operations don't block the event loop
- **Better Performance**: Especially for I/O-bound applications like web APIs

**Key Patterns:**
```python
# Async endpoint
@router.get("/users/{user_id}")
async def get_user(user_id: int, db: AsyncSession = Depends(get_db)):
    # Non-blocking database query
    user = await UserService.get_user_by_id(db, user_id)
    return user

# Concurrent operations
async def fetch_user_with_posts(user_id: int):
    # Both operations run concurrently
    user_task = fetch_user(user_id)
    posts_task = fetch_posts_for_user(user_id)
    user, posts = await asyncio.gather(user_task, posts_task)
    return {"user": user, "posts": posts}
```

### 2. Database Operations with Async SQLAlchemy

**Session Management:**
```python
# Dependency injection for database sessions
async def get_async_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
```

**Complex Queries:**
```python
# Async query with relationships
async def get_user_with_orders(db: AsyncSession, user_id: int):
    stmt = (
        select(User)
        .options(selectinload(User.orders))  # Eager loading
        .where(User.id == user_id)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()
```

### 3. Microservices Patterns

**Dependency Injection:**
```python
# Service injection
async def get_external_api_service():
    return external_api_service

# Authentication dependency
async def get_current_user(
    db: AsyncSession = Depends(get_db),
    username: str = Depends(verify_token)
):
    user = await UserService.get_user_by_username(db, username)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user
```

**Middleware:**
```python
class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = str(process_time)
        return response
```

### 4. External API Integration

**Async HTTP Client:**
```python
class ExternalAPIService:
    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_connections=100)
        )
    
    async def fetch_user(self, user_id: int):
        response = await self.client.get(f"/users/{user_id}")
        response.raise_for_status()
        return response.json()
```

**Retry Logic:**
```python
async def fetch_with_retry(self, url: str, max_retries: int = 3):
    for attempt in range(max_retries + 1):
        try:
            response = await self.client.get(url)
            return response.json()
        except httpx.RequestError:
            if attempt == max_retries:
                raise
            await asyncio.sleep(2 ** attempt)  # Exponential backoff
```

### 5. Background Tasks

**Simple Background Tasks:**
```python
@router.post("/orders/")
async def create_order(
    order_data: OrderCreate,
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    order = await OrderService.create_order(db, current_user.id, order_data)
    background_tasks.add_task(process_order_async, order.id)
    return order
```

**Long-running Background Services:**
```python
class BackgroundTaskManager:
    async def cleanup_task(self):
        while self.running:
            # Periodic cleanup operations
            await asyncio.sleep(300)  # Run every 5 minutes
```

## 🔐 Authentication Flow

1. **Register**: `POST /auth/register`
2. **Login**: `POST /auth/login` → Returns JWT token
3. **Use Token**: Include `Authorization: Bearer <token>` in headers
4. **Protected Endpoints**: Automatically validate token via dependencies

Example:
```bash
# Register
curl -X POST "http://localhost:8000/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "username": "testuser", "password": "password123"}'

# Login
curl -X POST "http://localhost:8000/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=testuser&password=password123"

# Use token
curl -X GET "http://localhost:8000/users/me" \
  -H "Authorization: Bearer <your-token>"
```

## 🛠️ API Endpoints

### Authentication
- `POST /auth/register` - Register new user
- `POST /auth/login` - Login and get JWT token
- `POST /auth/refresh` - Refresh access token

### Users
- `GET /users/me` - Get current user profile
- `PUT /users/me` - Update current user profile
- `GET /users/me/orders` - Get user's orders
- `GET /users/` - List all users (admin only)
- `POST /users/` - Create user (admin only)

### Products
- `GET /products/` - List products with filtering
- `GET /products/{id}` - Get product by ID
- `GET /products/stats` - Get product statistics
- `POST /products/` - Create product (admin only)
- `PUT /products/{id}` - Update product (admin only)

### Orders
- `POST /orders/` - Create new order
- `GET /orders/` - Get user's orders
- `GET /orders/{id}` - Get order by ID
- `PUT /orders/{id}/cancel` - Cancel order
- `GET /orders/summary` - Get order summary

### External API
- `GET /external/users/{id}` - Fetch external user data
- `GET /external/users/` - Fetch multiple users
- `POST /external/users/batch` - Batch fetch users concurrently

## 🧪 Testing the Application

### Manual Testing with curl

1. **Health Check:**
   ```bash
   curl http://localhost:8000/health
   ```

2. **Create User and Login:**
   ```bash
   # Create user
   curl -X POST "http://localhost:8000/auth/register" \
     -H "Content-Type: application/json" \
     -d '{
       "email": "admin@example.com",
       "username": "admin",
       "password": "adminpass123"
     }'
   
   # Login
   curl -X POST "http://localhost:8000/auth/login" \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "username=admin&password=adminpass123"
   ```

3. **Create Product (requires admin token):**
   ```bash
   curl -X POST "http://localhost:8000/products/" \
     -H "Authorization: Bearer <your-token>" \
     -H "Content-Type: application/json" \
     -d '{
       "name": "Test Product",
       "description": "A test product",
       "price": 29.99,
       "sku": "TEST001",
       "category": "Electronics",
       "stock_quantity": 100
     }'
   ```

4. **Create Order:**
   ```bash
   curl -X POST "http://localhost:8000/orders/" \
     -H "Authorization: Bearer <your-token>" \
     -H "Content-Type: application/json" \
     -d '{
       "shipping_address": "123 Test St",
       "items": [
         {
           "product_id": 1,
           "quantity": 2
         }
       ]
     }'
   ```

### Testing External API Integration

```bash
# Fetch external user
curl "http://localhost:8000/external/users/1"

# Test concurrent batch fetch
curl -X POST "http://localhost:8000/external/users/batch" \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '[1, 2, 3, 4, 5]'
```

## 🚀 Production Considerations

### Environment Variables
Create a `.env` file for production:
```env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/dbname
REDIS_URL=redis://localhost:6379
SECRET_KEY=your-super-secret-key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

### Docker Deployment
```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app/ ./app/
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Production Settings
- Use PostgreSQL instead of SQLite
- Configure proper logging
- Set up monitoring (Prometheus/Grafana)
- Implement proper error tracking
- Use Redis for caching and session storage
- Configure rate limiting
- Set up health checks for containers

## 📊 Performance Benefits

### Async vs Sync Comparison

**Synchronous (Django-style):**
```python
def get_user_with_posts(user_id):
    user = User.objects.get(id=user_id)           # Blocks thread
    posts = Post.objects.filter(user=user)       # Blocks thread
    return {"user": user, "posts": posts}
```

**Asynchronous (FastAPI):**
```python
async def get_user_with_posts(user_id):
    # Both operations run concurrently - no thread blocking
    user_task = fetch_user(user_id)
    posts_task = fetch_posts_for_user(user_id)
    user, posts = await asyncio.gather(user_task, posts_task)
    return {"user": user, "posts": posts}
```

**Benefits:**
- **Concurrency**: Handle 1000+ concurrent requests with single process
- **Resource Efficiency**: Lower memory usage per request
- **Latency**: Reduced response times for I/O-bound operations
- **Scalability**: Better performance under high load

## 🔧 Advanced Patterns

### 1. Connection Pooling
```python
async_engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=0,
    pool_pre_ping=True
)
```

### 2. Rate Limiting
```python
@router.get("/users/")
async def get_users(
    _rate_limit = Depends(standard_rate_limit)  # 60 requests/minute
):
    pass
```

### 3. Caching Patterns
```python
from functools import lru_cache

@lru_cache(maxsize=128)
async def get_cached_product(product_id: int):
    # Implementation would use Redis in production
    pass
```

### 4. Circuit Breaker Pattern
```python
class CircuitBreaker:
    def __init__(self, failure_threshold=5, timeout=60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = None
        
    async def call(self, func, *args, **kwargs):
        # Implementation of circuit breaker logic
        pass
```

## 📝 Learning Path

1. **Start with Basic Endpoints**: Understand async/await syntax
2. **Database Operations**: Learn SQLAlchemy async patterns
3. **Authentication**: Implement JWT-based auth
4. **External APIs**: Practice with httpx and concurrent requests
5. **Background Tasks**: Implement async job processing
6. **Middleware**: Add cross-cutting concerns
7. **Error Handling**: Implement comprehensive error management
8. **Testing**: Write async tests with pytest-asyncio
9. **Deployment**: Containerize and deploy to production

## 🤝 Contributing

This is a learning project, but contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## 📖 Additional Resources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [SQLAlchemy Async Documentation](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [HTTPX Documentation](https://www.python-httpx.org/)
- [Python Asyncio Documentation](https://docs.python.org/3/library/asyncio.html)
- [Async Programming in Python](https://realpython.com/async-io-python/)

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.
