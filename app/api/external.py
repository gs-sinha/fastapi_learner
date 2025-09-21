"""
External API endpoints demonstrating async HTTP client operations.

Key concepts:
1. Async HTTP client usage
2. External API integration
3. Concurrent request handling
4. Error handling for external services
5. Background task integration
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from app.core.dependencies import get_external_api_service, get_current_user, standard_rate_limit
from app.services.external_service import ExternalAPIService
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/external", tags=["external"])


@router.get("/users/{user_id}")
async def get_external_user(
    user_id: int,
    external_service: ExternalAPIService = Depends(get_external_api_service),
    _rate_limit = Depends(standard_rate_limit)
):
    """
    Fetch user data from external API.
    
    Demonstrates:
    - Async HTTP client usage
    - Rate limiting
    - External API integration
    """
    try:
        user_data = await external_service.fetch_user(user_id)
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="External user not found"
            )
        
        return user_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching external user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error communicating with external service"
        )


@router.get("/users")
async def get_external_users(
    limit: int = Query(10, ge=1, le=100, description="Number of users to fetch"),
    external_service: ExternalAPIService = Depends(get_external_api_service),
    _rate_limit = Depends(standard_rate_limit)
):
    """
    Fetch multiple users from external API.
    
    Demonstrates pagination with external APIs.
    """
    try:
        users_data = await external_service.fetch_users(limit)
        return {
            "users": users_data,
            "count": len(users_data)
        }
        
    except Exception as e:
        logger.error(f"Error fetching external users: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error communicating with external service"
        )


@router.get("/users/{user_id}/posts")
async def get_user_posts(
    user_id: int,
    external_service: ExternalAPIService = Depends(get_external_api_service),
    _rate_limit = Depends(standard_rate_limit)
):
    """
    Fetch posts for a specific user from external API.
    
    Demonstrates parameterized external API calls.
    """
    try:
        posts_data = await external_service.fetch_posts_for_user(user_id)
        return {
            "user_id": user_id,
            "posts": posts_data,
            "count": len(posts_data)
        }
        
    except Exception as e:
        logger.error(f"Error fetching posts for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error communicating with external service"
        )


@router.get("/users/{user_id}/profile")
async def get_user_profile_with_posts(
    user_id: int,
    external_service: ExternalAPIService = Depends(get_external_api_service),
    _rate_limit = Depends(standard_rate_limit)
):
    """
    Fetch user profile with posts concurrently.
    
    Demonstrates concurrent async operations for better performance.
    """
    try:
        profile_data = await external_service.fetch_user_with_posts(user_id)
        if not profile_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="External user not found"
            )
        
        return profile_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user profile with posts: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error communicating with external service"
        )


@router.post("/posts")
async def create_external_post(
    title: str,
    body: str,
    user_id: int,
    current_user = Depends(get_current_user),
    external_service: ExternalAPIService = Depends(get_external_api_service)
):
    """
    Create a post via external API.
    
    Demonstrates:
    - Authenticated external API operations
    - HTTP POST with async client
    """
    try:
        post_data = await external_service.create_post(title, body, user_id)
        
        logger.info(f"User {current_user.username} created external post: {post_data.get('id')}")
        return post_data
        
    except Exception as e:
        logger.error(f"Error creating external post: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error communicating with external service"
        )


@router.post("/users/batch")
async def fetch_users_batch(
    user_ids: List[int],
    background_tasks: BackgroundTasks,
    current_user = Depends(get_current_user),
    external_service: ExternalAPIService = Depends(get_external_api_service)
):
    """
    Fetch multiple users concurrently.
    
    Demonstrates:
    - Concurrent async operations
    - Background task integration
    - Batch processing patterns
    """
    if len(user_ids) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many user IDs (max 50)"
        )
    
    try:
        # Fetch users concurrently
        users_data = await external_service.fetch_multiple_concurrent(user_ids)
        
        # Add background task for analytics
        background_tasks.add_task(
            log_batch_request,
            current_user.username,
            len(user_ids),
            len([u for u in users_data.values() if u is not None])
        )
        
        return {
            "requested_count": len(user_ids),
            "found_count": len([u for u in users_data.values() if u is not None]),
            "users": users_data
        }
        
    except Exception as e:
        logger.error(f"Error in batch user fetch: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error in batch processing"
        )


@router.get("/resilience/retry/{user_id}")
async def test_retry_mechanism(
    user_id: int,
    max_retries: int = Query(3, ge=1, le=10, description="Maximum retry attempts"),
    external_service: ExternalAPIService = Depends(get_external_api_service),
    current_user = Depends(get_current_user)
):
    """
    Test retry mechanism with external API.
    
    Demonstrates resilience patterns for external service calls.
    """
    try:
        url = f"/users/{user_id}"
        user_data = await external_service.fetch_with_retry(url, max_retries=max_retries)
        
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found after retries"
            )
        
        return {
            "user": user_data,
            "retry_config": {
                "max_retries": max_retries,
                "backoff": "exponential"
            }
        }
        
    except Exception as e:
        logger.error(f"Error in retry test: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error in retry mechanism test"
        )


async def log_batch_request(username: str, requested: int, found: int):
    """
    Background task for logging batch requests.
    
    Demonstrates async background task patterns.
    """
    import asyncio
    
    try:
        # Simulate some async processing
        await asyncio.sleep(1)
        
        logger.info(
            f"Batch request analytics: user={username}, "
            f"requested={requested}, found={found}, "
            f"success_rate={found/requested*100:.1f}%"
        )
        
        # In production, you might:
        # - Store analytics in database
        # - Send metrics to monitoring system
        # - Update user usage statistics
        
    except Exception as e:
        logger.error(f"Error in batch request logging: {e}")
