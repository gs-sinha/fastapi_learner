"""
Product endpoints demonstrating async CRUD with complex queries.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import (
    get_db, 
    get_current_user, 
    get_current_superuser,
    get_pagination,
    PaginationParams,
    get_optional_user
)
from app.services.product_service import ProductService
from app.schemas.product import Product, ProductCreate, ProductUpdate, ProductSummary
from typing import List, Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/products", tags=["products"])


@router.get("/", response_model=List[Product])
async def get_products(
    pagination: PaginationParams = Depends(get_pagination),
    category: Optional[str] = Query(None, description="Filter by category"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    in_stock_only: bool = Query(False, description="Show only in-stock products"),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_optional_user)  # Optional authentication
):
    """
    Get products with filtering and search.
    
    Demonstrates:
    - Complex query parameters
    - Optional authentication
    - Advanced filtering
    """
    try:
        products = await ProductService.get_products(
            db,
            skip=pagination.skip,
            limit=pagination.limit,
            category=category,
            search=search,
            in_stock_only=in_stock_only
        )
        
        user_info = f" (user: {current_user.username})" if current_user else " (anonymous)"
        logger.info(f"Products fetched{user_info}")
        return products
        
    except Exception as e:
        logger.error(f"Error fetching products: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/stats", response_model=Dict[str, Any])
async def get_product_stats(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)  # Require authentication for stats
):
    """
    Get product statistics.
    
    Demonstrates async aggregation queries.
    """
    try:
        stats = await ProductService.get_product_stats(db)
        logger.info(f"Product stats fetched by user: {current_user.username}")
        return stats
        
    except Exception as e:
        logger.error(f"Error fetching product stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/{product_id}", response_model=Product)
async def get_product(
    product_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get product by ID.
    
    Public endpoint, no authentication required.
    """
    try:
        product = await ProductService.get_product_by_id(db, product_id)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found"
            )
        
        return product
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching product {product_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


# Admin endpoints
@router.post("/", response_model=Product, status_code=status.HTTP_201_CREATED)
async def create_product(
    product_data: ProductCreate,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new product (admin only).
    """
    try:
        product = await ProductService.create_product(db, product_data)
        logger.info(f"Admin {current_user.username} created product: {product.name}")
        return product
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating product: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.put("/{product_id}", response_model=Product)
async def update_product(
    product_id: int,
    product_data: ProductUpdate,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Update product (admin only).
    """
    try:
        updated_product = await ProductService.update_product(db, product_id, product_data)
        if not updated_product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found"
            )
        
        logger.info(f"Admin {current_user.username} updated product: {updated_product.name}")
        return updated_product
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating product {product_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.delete("/{product_id}")
async def delete_product(
    product_id: int,
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete product (admin only).
    """
    try:
        success = await ProductService.delete_product(db, product_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found"
            )
        
        logger.info(f"Admin {current_user.username} deleted product ID: {product_id}")
        return {"detail": "Product deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting product {product_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.post("/{product_id}/stock", response_model=Product)
async def update_product_stock(
    product_id: int,
    quantity_change: int = Query(..., description="Quantity to add (positive) or remove (negative)"),
    current_user = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db)
):
    """
    Update product stock (admin only).
    
    Demonstrates atomic stock operations.
    """
    try:
        updated_product = await ProductService.update_stock(db, product_id, quantity_change)
        if not updated_product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found"
            )
        
        logger.info(
            f"Admin {current_user.username} updated stock for product {product_id}: "
            f"{quantity_change:+d} (new: {updated_product.stock_quantity})"
        )
        return updated_product
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating stock for product {product_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )
