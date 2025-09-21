"""
Async database configuration using SQLAlchemy 2.0+.

Key concepts demonstrated:
1. Async database sessions for non-blocking I/O
2. Connection pooling for microservices
3. Dependency injection pattern
4. Proper session lifecycle management
"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all database models."""
    pass


# Create async engine with connection pooling
# Key async concept: Engine handles connection pooling automatically
async_engine = create_async_engine(
    settings.database_url,
    echo=True,  # Log SQL queries for learning purposes
    future=True,
    # Connection pool settings for microservices
    pool_size=settings.max_connections_per_pool,
    max_overflow=settings.max_overflow,
    pool_pre_ping=settings.pool_pre_ping,
    # For SQLite, we need to configure threading
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
    poolclass=StaticPool if "sqlite" in settings.database_url else None,
)

# Create async session factory
# This is the recommended pattern for SQLAlchemy 2.0+
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Important for async operations
    autoflush=False,  # Manual control over when to flush
    autocommit=False,
)


async def get_async_session() -> AsyncSession:
    """
    Dependency function to get database session.
    
    This is a key microservices pattern - dependency injection.
    FastAPI will automatically:
    1. Create a new session for each request
    2. Close the session when the request completes
    3. Handle exceptions and rollback if needed
    """
    async with AsyncSessionLocal() as session:
        try:
            logger.debug("Creating new async database session")
            yield session
            await session.commit()
            logger.debug("Database session committed successfully")
        except Exception as e:
            logger.error(f"Database session error: {e}")
            await session.rollback()
            raise
        finally:
            await session.close()
            logger.debug("Database session closed")


async def init_db():
    """
    Initialize database tables.
    
    In production, you'd use Alembic for migrations,
    but this is useful for development.
    """
    async with async_engine.begin() as conn:
        # Import all models to ensure they're registered
        from app.models import user, product, order
        
        # Create all tables
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created successfully")


async def close_db():
    """
    Clean shutdown of database connections.
    
    Important for graceful shutdown in microservices.
    """
    await async_engine.dispose()
    logger.info("Database connections closed")
