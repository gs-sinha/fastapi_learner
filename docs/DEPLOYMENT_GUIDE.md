# Deployment Guide

This guide covers deploying the FastAPI async application to production environments.

## Table of Contents
1. [Local Development Setup](#local-development-setup)
2. [Production Configuration](#production-configuration)
3. [Docker Deployment](#docker-deployment)
4. [Database Setup](#database-setup)
5. [Environment Variables](#environment-variables)
6. [Performance Tuning](#performance-tuning)
7. [Monitoring and Logging](#monitoring-and-logging)
8. [Security Considerations](#security-considerations)

## Local Development Setup

### Quick Start
```bash
# Clone the repository
git clone <repository-url>
cd fastapi_learn

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the application
python -m app.main
```

### Development with Auto-reload
```bash
# Using uvicorn directly for development
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# With custom settings
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --log-level debug
```

## Production Configuration

### Environment Setup

Create production environment files:

```bash
# .env.production
DATABASE_URL=postgresql+asyncpg://username:password@db-host:5432/database_name
REDIS_URL=redis://redis-host:6379/0
SECRET_KEY=your-super-secure-secret-key-generate-with-openssl-rand-hex-32
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# Database connection pool settings
MAX_CONNECTIONS_PER_POOL=20
MAX_OVERFLOW=0
POOL_PRE_PING=true

# External API settings
JSONPLACEHOLDER_BASE_URL=https://jsonplaceholder.typicode.com

# Application settings
API_TITLE=FastAPI Production API
API_VERSION=1.0.0
DEBUG=false
```

### Production ASGI Server

Use Gunicorn with Uvicorn workers for production:

```bash
# Install gunicorn
pip install gunicorn

# Run with multiple workers
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000

# With configuration file
gunicorn app.main:app -c gunicorn.conf.py
```

Create `gunicorn.conf.py`:
```python
# gunicorn.conf.py
bind = "0.0.0.0:8000"
workers = 4
worker_class = "uvicorn.workers.UvicornWorker"
worker_connections = 1000
max_requests = 1000
max_requests_jitter = 100
timeout = 30
keepalive = 5
preload_app = True

# Logging
accesslog = "-"
errorlog = "-"
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# Worker processes
worker_tmp_dir = "/dev/shm"  # Use memory for worker temporary files
```

## Docker Deployment

### Multi-stage Dockerfile

```dockerfile
# Dockerfile
FROM python:3.11-slim as builder

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Production stage
FROM python:3.11-slim

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd --create-home --shell /bin/bash app

# Set working directory
WORKDIR /app

# Copy Python packages from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .

# Change ownership to app user
RUN chown -R app:app /app

# Switch to app user
USER app

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Default command
CMD ["gunicorn", "app.main:app", "-c", "gunicorn.conf.py"]
```

### Docker Compose for Development

```yaml
# docker-compose.dev.yml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql+asyncpg://postgres:password@db:5432/fastapi_dev
      - REDIS_URL=redis://redis:6379/0
    depends_on:
      - db
      - redis
    volumes:
      - ./app:/app/app  # Mount for development
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  db:
    image: postgres:15
    environment:
      POSTGRES_DB: fastapi_dev
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: password
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  redis_data:
```

### Docker Compose for Production

```yaml
# docker-compose.prod.yml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql+asyncpg://postgres:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}
      - REDIS_URL=redis://redis:6379/0
      - SECRET_KEY=${SECRET_KEY}
    depends_on:
      - db
      - redis
    restart: unless-stopped
    deploy:
      replicas: 3
      resources:
        limits:
          cpus: '0.5'
          memory: 512M

  db:
    image: postgres:15
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./backup:/backup
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/data
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - app
    restart: unless-stopped

volumes:
  postgres_data:
  redis_data:
```

### Nginx Configuration

```nginx
# nginx.conf
events {
    worker_connections 1024;
}

http {
    upstream app {
        server app:8000;
    }

    server {
        listen 80;
        server_name your-domain.com;
        
        # Redirect HTTP to HTTPS
        return 301 https://$server_name$request_uri;
    }

    server {
        listen 443 ssl http2;
        server_name your-domain.com;

        # SSL configuration
        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512;

        # Gzip compression
        gzip on;
        gzip_types text/plain application/json application/javascript text/css;

        # Rate limiting
        limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;

        location / {
            limit_req zone=api burst=20 nodelay;
            
            proxy_pass http://app;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            # Timeouts
            proxy_connect_timeout 30s;
            proxy_send_timeout 30s;
            proxy_read_timeout 30s;
        }

        # Health check endpoint (no rate limiting)
        location /health {
            proxy_pass http://app/health;
            access_log off;
        }
    }
}
```

## Database Setup

### PostgreSQL Configuration

```sql
-- Create database and user
CREATE DATABASE fastapi_prod;
CREATE USER fastapi_user WITH PASSWORD 'secure_password';
GRANT ALL PRIVILEGES ON DATABASE fastapi_prod TO fastapi_user;

-- Connect to the database
\c fastapi_prod

-- Grant schema permissions
GRANT ALL ON SCHEMA public TO fastapi_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO fastapi_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO fastapi_user;
```

### Database Migrations with Alembic

```bash
# Initialize Alembic (already done in this project)
alembic init alembic

# Create migration
alembic revision --autogenerate -m "Initial migration"

# Apply migrations
alembic upgrade head

# Downgrade if needed
alembic downgrade -1
```

Configure `alembic.ini`:
```ini
[alembic]
script_location = alembic
sqlalchemy.url = postgresql://fastapi_user:password@localhost/fastapi_prod

[post_write_hooks]
hooks = black
black.type = console_scripts
black.entrypoint = black
black.options = -l 79
```

### Database Backup Strategy

```bash
#!/bin/bash
# backup.sh

DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/backup"
DB_NAME="fastapi_prod"

# Create backup
pg_dump -h db -U postgres $DB_NAME | gzip > $BACKUP_DIR/backup_$DATE.sql.gz

# Keep only last 7 days
find $BACKUP_DIR -name "backup_*.sql.gz" -mtime +7 -delete

echo "Backup completed: backup_$DATE.sql.gz"
```

## Environment Variables

### Production Environment Variables

```bash
# Required
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/dbname
SECRET_KEY=your-super-secret-key
REDIS_URL=redis://host:6379/0

# Optional with defaults
ACCESS_TOKEN_EXPIRE_MINUTES=30
MAX_CONNECTIONS_PER_POOL=20
ALGORITHM=HS256

# External services
JSONPLACEHOLDER_BASE_URL=https://jsonplaceholder.typicode.com

# Monitoring
SENTRY_DSN=https://your-sentry-dsn
LOG_LEVEL=INFO
```

### Environment Management

```python
# app/core/config.py
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Database
    database_url: str
    database_pool_size: int = 20
    
    # Security
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    
    # Redis
    redis_url: Optional[str] = None
    
    # Monitoring
    sentry_dsn: Optional[str] = None
    log_level: str = "INFO"
    
    # Feature flags
    enable_cors: bool = True
    enable_docs: bool = False  # Disable in production
    
    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()
```

## Performance Tuning

### Database Optimization

```python
# Connection pool tuning
async_engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,              # Base number of connections
    max_overflow=0,            # Additional connections (0 = no overflow)
    pool_pre_ping=True,        # Validate connections
    pool_recycle=3600,         # Recycle connections after 1 hour
    echo=False,                # Disable SQL logging in production
    connect_args={
        "server_settings": {
            "application_name": "fastapi_app",
            "jit": "off",      # Disable JIT for better performance
        }
    }
)
```

### Redis Caching

```python
# app/core/cache.py
import redis.asyncio as redis
from typing import Optional, Any
import json

class Cache:
    def __init__(self, redis_url: str):
        self.redis = redis.from_url(redis_url)
    
    async def get(self, key: str) -> Optional[Any]:
        value = await self.redis.get(key)
        return json.loads(value) if value else None
    
    async def set(self, key: str, value: Any, expire: int = 300):
        await self.redis.setex(key, expire, json.dumps(value))
    
    async def delete(self, key: str):
        await self.redis.delete(key)

# Usage in services
class UserService:
    @staticmethod
    async def get_user_cached(db: AsyncSession, user_id: int):
        cache_key = f"user:{user_id}"
        
        # Try cache first
        cached_user = await cache.get(cache_key)
        if cached_user:
            return cached_user
        
        # Fetch from database
        user = await UserService.get_user_by_id(db, user_id)
        if user:
            await cache.set(cache_key, user.dict(), expire=600)
        
        return user
```

### Application Performance

```python
# gunicorn.conf.py - Production settings
workers = 4  # Usually 2x CPU cores
worker_class = "uvicorn.workers.UvicornWorker"
worker_connections = 1000
max_requests = 1000  # Restart workers after 1000 requests
max_requests_jitter = 100  # Add randomness to prevent thundering herd
timeout = 30
keepalive = 5
preload_app = True  # Load app before forking workers
```

## Monitoring and Logging

### Structured Logging

```python
# app/core/logging.py
import logging
import json
from datetime import datetime

class StructuredFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        if hasattr(record, 'request_id'):
            log_entry["request_id"] = record.request_id
        
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        
        return json.dumps(log_entry)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)

# Set formatter for all handlers
for handler in logging.root.handlers:
    handler.setFormatter(StructuredFormatter())
```

### Health Checks

```python
# app/api/health.py
@router.get("/health")
async def health_check():
    checks = {}
    
    # Database check
    try:
        async with async_engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "healthy"
    except Exception as e:
        checks["database"] = f"unhealthy: {e}"
    
    # Redis check
    try:
        await cache.redis.ping()
        checks["redis"] = "healthy"
    except Exception as e:
        checks["redis"] = f"unhealthy: {e}"
    
    # External API check
    try:
        await external_api_service.fetch_user(1)
        checks["external_api"] = "healthy"
    except Exception as e:
        checks["external_api"] = f"unhealthy: {e}"
    
    status = "healthy" if all("healthy" in check for check in checks.values()) else "unhealthy"
    
    return {
        "status": status,
        "timestamp": datetime.utcnow().isoformat(),
        "checks": checks
    }

@router.get("/metrics")
async def metrics():
    # Prometheus-style metrics
    return {
        "request_count": request_counter.value,
        "response_time_avg": response_time_histogram.mean,
        "active_connections": active_connections.value,
        "error_rate": error_counter.value / request_counter.value if request_counter.value > 0 else 0
    }
```

### Prometheus Integration

```python
# app/core/metrics.py
from prometheus_client import Counter, Histogram, Gauge, generate_latest

# Metrics
REQUEST_COUNT = Counter('requests_total', 'Total requests', ['method', 'endpoint', 'status'])
REQUEST_DURATION = Histogram('request_duration_seconds', 'Request duration')
ACTIVE_CONNECTIONS = Gauge('active_connections', 'Active database connections')

# Middleware to collect metrics
class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        response = await call_next(request)
        
        # Record metrics
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code
        ).inc()
        
        REQUEST_DURATION.observe(time.time() - start_time)
        
        return response

# Metrics endpoint
@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")
```

## Security Considerations

### Security Headers

```python
# Enhanced security middleware
class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        
        return response
```

### Rate Limiting

```python
# Redis-based rate limiting
class RedisRateLimiter:
    def __init__(self, redis_client, requests_per_minute: int = 60):
        self.redis = redis_client
        self.requests_per_minute = requests_per_minute
    
    async def is_allowed(self, identifier: str) -> bool:
        key = f"rate_limit:{identifier}"
        current_requests = await self.redis.incr(key)
        
        if current_requests == 1:
            await self.redis.expire(key, 60)  # 1 minute window
        
        return current_requests <= self.requests_per_minute

# Usage in dependency
async def rate_limit_check(request: Request):
    client_ip = request.client.host
    rate_limiter = RedisRateLimiter(cache.redis)
    
    if not await rate_limiter.is_allowed(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
```

### Environment Secrets

```bash
# Use Docker secrets in production
echo "super-secret-key" | docker secret create api_secret_key -

# Reference in docker-compose.yml
version: '3.8'
services:
  app:
    image: fastapi-app
    secrets:
      - api_secret_key
    environment:
      - SECRET_KEY_FILE=/run/secrets/api_secret_key

secrets:
  api_secret_key:
    external: true
```

### SSL/TLS Configuration

```bash
# Generate SSL certificate with Let's Encrypt
certbot certonly --standalone -d your-domain.com

# Or use self-signed for development
openssl req -x509 -newkey rsa:4096 -keyout key.pem -out cert.pem -days 365 -nodes
```

This deployment guide provides a comprehensive approach to deploying the FastAPI application in production environments with proper security, monitoring, and performance considerations.
