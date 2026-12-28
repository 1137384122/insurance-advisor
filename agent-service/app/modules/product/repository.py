from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from decimal import Decimal

class ProductRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def query_by_category(
        self,
        category: str | None = None,
    ) -> list[Product]:
        # 1.组装查询条件
        # 1.1.默认只查询active状态的产品
        conditions = [Product.status == "active"]
        # 1.2.如果有category，则添加category过滤
        if category:
            conditions.append(Product.category == category)

        # 2.查询产品列表
        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(Product.id.asc())
        )
        return products.all()

    async def query_product_page(
        self,
        category: str | None = None,
        product_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Product], int]:
        """分页查询产品，返回 (当前页数据, 总条数)"""
        # 1.组装查询条件
        conditions = [Product.status == "active"]
        if category:
            conditions.append(Product.category == category)
        if product_name:
            conditions.append(Product.name.ilike(f"%{product_name}%"))

        # 2.先统计总条数（前端要靠它算总页数）
        total = await self.session.scalar(
            select(func.count()).select_from(Product).where(*conditions)
        )

        # 3.再查当前页：offset 跳过前面几页，limit 只取一页
        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(Product.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(products.all()), int(total or 0)

    async def find_limited_by_category(
            self,
            category: str,
            premium_min: Decimal | None,
            limit: int,
    ) -> list[Product]:
        conditions = [
            Product.status == "active",
            Product.category == category,
        ]
        if premium_min is not None:
            conditions.append(Product.min_premium < premium_min)

        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(
                Product.min_premium.asc().nullslast(),
                Product.id.asc(),
            )
            .limit(limit)
        )
        return products.all()
