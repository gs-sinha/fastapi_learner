"""
Main FastAPI application demonstrating async programming and microservices patterns.

Key concepts:
1. Application lifecycle management
2. Middleware configuration
3. Router inclusion
4. Startup/shutdown events
5. Error handling
6. Background task management
"""
from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import asyncio
from typing import Dict, Any

# Import core components
from app.core.config import settings
from app.core.database import init_db, close_db
from app.core.middleware import setup_middleware
from app.services.external_service import external_api_service

# Import routers
from app.api import auth, users, products, orders, external, bulk, smart_batch

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager for startup and shutdown events.
    
    This is the modern way to handle startup/shutdown in FastAPI.
    Demonstrates proper resource management in async applications.
    """
    # Startup
    logger.info("Starting FastAPI application...")
    
    try:
        # Initialize database
        await init_db()
        logger.info("Database initialized successfully")
        
        # Initialize external services
        # external_api_service is already initialized
        logger.info("External services initialized")
        
        # Initialize batch processors
        from app.services.batched_operations import setup_batch_processors, batch_manager
        setup_batch_processors()
        await batch_manager.start_all()
        logger.info("Smart batch processors initialized")
        
        # Start background tasks
        background_task_manager = BackgroundTaskManager()
        asyncio.create_task(background_task_manager.start())
        logger.info("Background task manager started")
        
        logger.info("Application startup completed")
        
        yield  # This is where the application runs
        
    except Exception as e:
        logger.error(f"Error during startup: {e}")
        raise
    finally:
        # Shutdown
        logger.info("Shutting down FastAPI application...")
        
        try:
            # Stop batch processors
            await batch_manager.stop_all()
            logger.info("Smart batch processors stopped")
            
            # Close external service connections
            await external_api_service.close()
            logger.info("External service connections closed")
            
            # Close database connections
            await close_db()
            logger.info("Database connections closed")
            
            # Stop background tasks
            await background_task_manager.stop()
            logger.info("Background tasks stopped")
            
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")
        
        logger.info("Application shutdown completed")


# Create FastAPI application with async lifespan
app = FastAPI(
    title=settings.api_title,
    version=settings.api_version,
    description=settings.api_description,
    lifespan=lifespan,
    # OpenAPI documentation configuration
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Setup middleware
setup_middleware(app)

# Include routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(external.router)
app.include_router(bulk.router)
app.include_router(smart_batch.router)


@app.get("/", tags=["root"])
async def root():
    """
    Root endpoint providing API information.
    
    Simple async endpoint for health checks and basic info.
    """
    return {
        "message": "FastAPI Async Learning Project",
        "version": settings.api_version,
        "docs_url": "/docs",
        "features": [
            "Async database operations with SQLAlchemy",
            "JWT authentication",
            "Background tasks",
            "External API integration",
            "Microservices patterns",
            "Rate limiting",
            "Comprehensive error handling"
        ]
    }


@app.get("/health", tags=["health"])
async def health_check():
    """
    Health check endpoint for monitoring.
    
    Essential for microservices deployment and monitoring.
    """
    try:
        # Check database connectivity
        from app.core.database import async_engine
        async with async_engine.begin() as conn:
            await conn.execute("SELECT 1")
        
        # Check external service
        await external_api_service.fetch_user(1)
        
        return {
            "status": "healthy",
            "database": "connected",
            "external_service": "available",
            "timestamp": "2023-01-01T00:00:00Z"  # In production, use actual timestamp
        }
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e),
                "timestamp": "2023-01-01T00:00:00Z"
            }
        )


@app.get("/metrics", tags=["monitoring"])
async def get_metrics():
    """
    Basic metrics endpoint for monitoring.
    
    In production, you'd use Prometheus or similar.
    """
    return {
        "request_count": "N/A",  # Would track actual requests
        "active_connections": "N/A",  # Would track DB connections
        "response_times": {
            "avg": "N/A",
            "p95": "N/A",
            "p99": "N/A"
        },
        "error_rate": "N/A"
    }


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global exception handler for unhandled errors.
    
    Important for microservices to provide consistent error responses.
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "request_id": getattr(request.state, 'request_id', 'unknown'),
            "path": str(request.url.path)
        }
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """
    HTTP exception handler for proper error responses.
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "request_id": getattr(request.state, 'request_id', 'unknown'),
            "path": str(request.url.path)
        }
    )


class BackgroundTaskManager:
    """
    Background task manager for async processing.
    
    Demonstrates background task patterns in async applications.
    """
    
    def __init__(self):
        self.running = False
        self.tasks = []
    
    async def start(self):
        """Start background tasks."""
        self.running = True
        
        # Start periodic tasks
        self.tasks.append(asyncio.create_task(self.cleanup_task()))
        self.tasks.append(asyncio.create_task(self.health_monitor_task()))
        
        logger.info("Background tasks started")
    
    async def stop(self):
        """Stop background tasks."""
        self.running = False
        
        # Cancel all tasks
        for task in self.tasks:
            task.cancel()
        
        # Wait for tasks to complete
        await asyncio.gather(*self.tasks, return_exceptions=True)
        
        logger.info("Background tasks stopped")
    
    async def cleanup_task(self):
        """
        Periodic cleanup task.
        
        Demonstrates long-running background processes.
        """
        while self.running:
            try:
                # Perform cleanup operations
                logger.debug("Running cleanup task...")
                
                # Example cleanup operations:
                # - Clean expired sessions
                # - Remove old logs
                # - Update statistics
                
                await asyncio.sleep(300)  # Run every 5 minutes
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup task: {e}")
                await asyncio.sleep(60)  # Wait before retrying
    
    async def health_monitor_task(self):
        """
        Health monitoring background task.
        
        Demonstrates monitoring patterns in async applications.
        """
        while self.running:
            try:
                # Monitor application health
                logger.debug("Running health monitoring...")
                
                # Example monitoring:
                # - Check database connections
                # - Monitor memory usage
                # - Check external service availability
                
                await asyncio.sleep(60)  # Run every minute
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in health monitoring: {e}")
                await asyncio.sleep(30)  # Wait before retrying


# Background task manager instance
background_task_manager = BackgroundTaskManager()


# Task queue endpoint for demonstration
@app.post("/tasks/demo", tags=["tasks"])
async def create_demo_task(
    background_tasks: BackgroundTasks,
    duration: int = 10
):
    """
    Create a demonstration background task.
    
    Shows how to integrate background tasks with endpoints.
    """
    task_id = f"demo_{asyncio.get_event_loop().time()}"
    
    background_tasks.add_task(demo_background_task, task_id, duration)
    
    return {
        "message": "Demo task created",
        "task_id": task_id,
        "duration": duration
    }


async def demo_background_task(task_id: str, duration: int):
    """
    Demo background task showing async processing.
    """
    try:
        logger.info(f"Starting demo task {task_id} for {duration} seconds")
        
        # Simulate work with async sleep
        await asyncio.sleep(duration)
        
        logger.info(f"Completed demo task {task_id}")
        
    except Exception as e:
        logger.error(f"Error in demo task {task_id}: {e}")


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,  # Enable auto-reload for development
        log_level="info"
    )
