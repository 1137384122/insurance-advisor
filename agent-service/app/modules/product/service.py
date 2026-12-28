from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from app.modules.product.repository import ProductRepository
from decimal import Decimal

class ProductService:
    def __init__(self, session: AsyncSession):
        #管理事务
        self.session = session
        self.repository = ProductRepository(session)

    async def list_products(
        self,
        category: str | None = None,
    ) -> list[Product]:
        return await self.repository.query_by_category(category)

    async def query_product_page(
        self,
        category: str | None = None,
        product_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Product], int]:
        """分页查询产品，返回 (当前页数据, 总条数)"""
        # 参数兜底，防止前端传 0 或负数把 SQL 拼坏
        page = max(page, 1)
        page_size = min(max(page_size, 1), 100)
        return await self.repository.query_product_page(
            category=category,
            product_name=product_name,
            page=page,
            page_size=page_size,
        )

    async def list_candidates(
            self,
            categories: list[str],
            premium_min: Decimal | None,
            limit_per_category: int,
    ) -> list[Product]:
        candidate_products: list[Product] = []

        for category in dict.fromkeys(categories):
            products = await self.repository.find_limited_by_category(
                category=category,
                premium_min=premium_min,
                limit=limit_per_category,
            ) 
            candidate_products.extend(products)

        return candidate_products
