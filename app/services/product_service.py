"""
Product service demonstrating async database operations and business logic.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from app.models.product import Product
from app.schemas.product import ProductCreate, ProductUpdate
from typing import Optional, List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class ProductService:
    """Async product service for all product-related operations."""

    @staticmethod
    async def create_product(db: AsyncSession, product_data: ProductCreate) -> Product:
        """Create a new product with async database operations."""
        try:
            # Check if SKU already exists
            existing_product = await ProductService.get_product_by_sku(db, product_data.sku)
            if existing_product:
                raise ValueError("Product with this SKU already exists")

            # Create new product
            db_product = Product(
                **product_data.model_dump(),
                in_stock=product_data.stock_quantity > 0
            )
            
            db.add(db_product)
            await db.flush()
            await db.refresh(db_product)
            
            logger.info(f"Created product: {db_product.name} (SKU: {db_product.sku})")
            return db_product
            
        except Exception as e:
            logger.error(f"Error creating product: {e}")
            raise

    @staticmethod
    async def get_product_by_id(db: AsyncSession, product_id: int) -> Optional[Product]:
        """Get product by ID."""
        try:
            stmt = select(Product).where(Product.id == product_id)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error fetching product by ID {product_id}: {e}")
            raise

    @staticmethod
    async def get_product_by_sku(db: AsyncSession, sku: str) -> Optional[Product]:
        """Get product by SKU."""
        try:
            stmt = select(Product).where(Product.sku == sku)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error fetching product by SKU {sku}: {e}")
            raise

    @staticmethod
    async def get_products(
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100,
        category: Optional[str] = None,
        search: Optional[str] = None,
        in_stock_only: bool = False
    ) -> List[Product]:
        """
        Get products with advanced filtering.
        
        Demonstrates complex async queries with multiple conditions.
        """
        try:
            stmt = select(Product)
            
            # Build dynamic filters
            conditions = []
            
            if category:
                conditions.append(Product.category == category)
            
            if search:
                search_pattern = f"%{search}%"
                conditions.append(
                    or_(
                        Product.name.ilike(search_pattern),
                        Product.description.ilike(search_pattern)
                    )
                )
            
            if in_stock_only:
                conditions.append(Product.in_stock == True)
            
            if conditions:
                stmt = stmt.where(and_(*conditions))
            
            # Add ordering and pagination
            stmt = stmt.order_by(Product.created_at.desc()).offset(skip).limit(limit)
            
            result = await db.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error fetching products: {e}")
            raise

    @staticmethod
    async def update_product(db: AsyncSession, product_id: int, product_data: ProductUpdate) -> Optional[Product]:
        """Update product with async transaction."""
        try:
            product = await ProductService.get_product_by_id(db, product_id)
            if not product:
                return None

            # Update only provided fields
            update_data = product_data.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(product, field, value)

            # Update in_stock status based on quantity
            if 'stock_quantity' in update_data:
                product.in_stock = product.stock_quantity > 0

            await db.flush()
            await db.refresh(product)
            
            logger.info(f"Updated product: {product.name}")
            return product
            
        except Exception as e:
            logger.error(f"Error updating product {product_id}: {e}")
            raise

    @staticmethod
    async def delete_product(db: AsyncSession, product_id: int) -> bool:
        """Delete product."""
        try:
            product = await ProductService.get_product_by_id(db, product_id)
            if not product:
                return False

            await db.delete(product)
            await db.flush()
            
            logger.info(f"Deleted product: {product.name}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting product {product_id}: {e}")
            raise

    @staticmethod
    async def get_product_stats(db: AsyncSession) -> Dict[str, Any]:
        """
        Get product statistics using async aggregation queries.
        
        Demonstrates async aggregation functions.
        """
        try:
            # Count total products
            total_count_stmt = select(func.count(Product.id))
            total_result = await db.execute(total_count_stmt)
            total_count = total_result.scalar()

            # Count in-stock products
            in_stock_stmt = select(func.count(Product.id)).where(Product.in_stock == True)
            in_stock_result = await db.execute(in_stock_stmt)
            in_stock_count = in_stock_result.scalar()

            # Get categories with counts
            categories_stmt = (
                select(Product.category, func.count(Product.id))
                .group_by(Product.category)
                .order_by(func.count(Product.id).desc())
            )
            categories_result = await db.execute(categories_stmt)
            categories = [
                {"category": cat, "count": count}
                for cat, count in categories_result.all()
            ]

            return {
                "total_products": total_count,
                "in_stock_products": in_stock_count,
                "out_of_stock_products": total_count - in_stock_count,
                "categories": categories
            }
            
        except Exception as e:
            logger.error(f"Error fetching product stats: {e}")
            raise

    @staticmethod
    async def update_stock(db: AsyncSession, product_id: int, quantity_change: int) -> Optional[Product]:
        """
        Update product stock atomically.
        
        Demonstrates atomic operations for inventory management.
        """
        try:
            product = await ProductService.get_product_by_id(db, product_id)
            if not product:
                return None

            new_quantity = product.stock_quantity + quantity_change
            if new_quantity < 0:
                raise ValueError("Insufficient stock")

            product.stock_quantity = new_quantity
            product.in_stock = new_quantity > 0

            await db.flush()
            await db.refresh(product)
            
            logger.info(f"Updated stock for {product.name}: {quantity_change} (new: {new_quantity})")
            return product
            
        except Exception as e:
            logger.error(f"Error updating stock for product {product_id}: {e}")
            raise
