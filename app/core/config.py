"""
Configuration management for the FastAPI application.
This demonstrates how to handle environment-specific settings in a microservice.
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """
    Application settings with environment variable support.
    
    Key async programming concept: Configuration should be loaded once
    and shared across the application to avoid blocking I/O operations.
    """
    # Database settings
    database_url: str = "sqlite+aiosqlite:///./fastapi_learn.db"
    database_url_sync: str = "sqlite:///./fastapi_learn.db"  # For Alembic migrations
    
    # Redis settings for caching and background tasks
    redis_url: str = "redis://localhost:6379"
    
    # API settings
    api_title: str = "FastAPI Async Learning Project"
    api_version: str = "1.0.0"
    api_description: str = """
    A comprehensive FastAPI application demonstrating:
    - Async programming patterns
    - Database operations with SQLAlchemy
    - Microservices patterns
    - Background tasks
    - HTTP client operations
    """
    
    # Security
    secret_key: str = "your-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    
    # External API settings
    jsonplaceholder_base_url: str = "https://jsonplaceholder.typicode.com"
    
    # Performance settings
    max_connections_per_pool: int = 20
    max_overflow: int = 0
    pool_pre_ping: bool = True
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance - loaded once and reused
settings = Settings()
