"""
External service demonstrating async HTTP client operations.

Key concepts:
1. Async HTTP client with httpx
2. Connection pooling and session management
3. Error handling for external APIs
4. Retry logic and circuit breaker patterns
5. Background tasks integration
"""
import httpx
import asyncio
from typing import Optional, Dict, Any, List
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class ExternalAPIService:
    """
    Service for making async HTTP calls to external APIs.
    
    This demonstrates:
    - Async HTTP client patterns
    - Connection pooling
    - Error handling and retries
    - Performance optimizations
    """
    
    def __init__(self):
        # Configure httpx client with connection pooling
        self.client = httpx.AsyncClient(
            base_url=settings.jsonplaceholder_base_url,
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(
                max_keepalive_connections=20,
                max_connections=100,
                keepalive_expiry=30.0
            )
        )

    async def close(self):
        """Clean up HTTP client connections."""
        await self.client.aclose()

    async def fetch_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        Fetch user data from external API.
        
        Demonstrates basic async HTTP GET with error handling.
        """
        try:
            response = await self.client.get(f"/users/{user_id}")
            response.raise_for_status()
            
            user_data = response.json()
            logger.info(f"Fetched external user data for ID: {user_id}")
            return user_data
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.warning(f"External user {user_id} not found")
                return None
            logger.error(f"HTTP error fetching user {user_id}: {e}")
            raise
        except httpx.RequestError as e:
            logger.error(f"Request error fetching user {user_id}: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error fetching user {user_id}: {e}")
            raise

    async def fetch_users(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Fetch multiple users from external API.
        
        Demonstrates async list operations and pagination.
        """
        try:
            response = await self.client.get("/users", params={"_limit": limit})
            response.raise_for_status()
            
            users_data = response.json()
            logger.info(f"Fetched {len(users_data)} external users")
            return users_data
            
        except Exception as e:
            logger.error(f"Error fetching external users: {e}")
            raise

    async def fetch_posts_for_user(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Fetch posts for a specific user.
        
        Demonstrates parameterized async requests.
        """
        try:
            response = await self.client.get("/posts", params={"userId": user_id})
            response.raise_for_status()
            
            posts_data = response.json()
            logger.info(f"Fetched {len(posts_data)} posts for user {user_id}")
            return posts_data
            
        except Exception as e:
            logger.error(f"Error fetching posts for user {user_id}: {e}")
            raise

    async def create_post(self, title: str, body: str, user_id: int) -> Dict[str, Any]:
        """
        Create a new post via external API.
        
        Demonstrates async HTTP POST operations.
        """
        try:
            post_data = {
                "title": title,
                "body": body,
                "userId": user_id
            }
            
            response = await self.client.post("/posts", json=post_data)
            response.raise_for_status()
            
            created_post = response.json()
            logger.info(f"Created external post: {created_post.get('id')}")
            return created_post
            
        except Exception as e:
            logger.error(f"Error creating external post: {e}")
            raise

    async def fetch_with_retry(
        self, 
        url: str, 
        max_retries: int = 3, 
        backoff_factor: float = 1.0
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch data with exponential backoff retry logic.
        
        Demonstrates resilience patterns for external API calls.
        """
        for attempt in range(max_retries + 1):
            try:
                response = await self.client.get(url)
                response.raise_for_status()
                return response.json()
                
            except httpx.HTTPStatusError as e:
                if e.response.status_code in [404, 400, 401, 403]:
                    # Don't retry for client errors
                    logger.warning(f"Client error {e.response.status_code}, not retrying")
                    return None
                    
                if attempt == max_retries:
                    logger.error(f"Max retries reached for {url}")
                    raise
                    
            except (httpx.RequestError, asyncio.TimeoutError) as e:
                if attempt == max_retries:
                    logger.error(f"Max retries reached for {url}: {e}")
                    raise
                    
            # Exponential backoff
            wait_time = backoff_factor * (2 ** attempt)
            logger.warning(f"Retry {attempt + 1}/{max_retries} for {url} in {wait_time}s")
            await asyncio.sleep(wait_time)

    async def fetch_multiple_concurrent(self, user_ids: List[int]) -> Dict[int, Optional[Dict[str, Any]]]:
        """
        Fetch multiple users concurrently.
        
        Demonstrates async concurrency patterns with asyncio.gather.
        This is much faster than sequential requests.
        """
        async def fetch_single_user(user_id: int) -> tuple[int, Optional[Dict[str, Any]]]:
            try:
                user_data = await self.fetch_user(user_id)
                return user_id, user_data
            except Exception as e:
                logger.error(f"Error fetching user {user_id} in concurrent batch: {e}")
                return user_id, None

        try:
            # Execute all requests concurrently
            results = await asyncio.gather(
                *[fetch_single_user(user_id) for user_id in user_ids],
                return_exceptions=True
            )
            
            # Process results
            user_data_map = {}
            for result in results:
                if isinstance(result, Exception):
                    logger.error(f"Exception in concurrent fetch: {result}")
                    continue
                user_id, user_data = result
                user_data_map[user_id] = user_data
            
            logger.info(f"Fetched {len(user_data_map)} users concurrently")
            return user_data_map
            
        except Exception as e:
            logger.error(f"Error in concurrent fetch: {e}")
            raise

    async def fetch_user_with_posts(self, user_id: int) -> Dict[str, Any]:
        """
        Fetch user and their posts concurrently.
        
        Demonstrates concurrent async operations for related data.
        """
        try:
            # Fetch user and posts concurrently
            user_task = self.fetch_user(user_id)
            posts_task = self.fetch_posts_for_user(user_id)
            
            user_data, posts_data = await asyncio.gather(user_task, posts_task)
            
            if user_data is None:
                return None
            
            # Combine the data
            result = {
                **user_data,
                "posts": posts_data or []
            }
            
            logger.info(f"Fetched user {user_id} with {len(posts_data or [])} posts")
            return result
            
        except Exception as e:
            logger.error(f"Error fetching user with posts: {e}")
            raise


# Global instance - will be initialized in main.py
external_api_service = ExternalAPIService()
