from decimal import Decimal

from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from langgraph.config import get_stream_writer
from langgraph.types import interrupt

from app.agents.schemas import InsuranceAgentContext
from app.infra.database import AsyncSessionFactory
from app.modules.insurance_plan.schemas import InsurancePlanCreate
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.product.models import Product
from app.modules.product.service import ProductService


@tool
async def query_candidate_products(
    categories: list[str],
    premium_min: Decimal | None = None,
    limit_per_category: int = 5
):
    """
    根据险种和保费条件查询可用于推荐的候选保险产品。当用户咨询具体保险产品或需要保险产品推荐时使用。

    Args:
        categories: 产品分类列表，可选值为 medical、critical_illness、life、accident。
        premium_min: 最低保费上限，可选参数，只返回最低保费小于该值的产品。
        limit_per_category: 每个险种最多返回的产品数量，可选参数，默认5。
    """

    async with AsyncSessionFactory() as session:
        # 1.初始化Service
        service = ProductService(session)
        # 2.调用Service，得到候选产品
        products: list[Product] = await service.list_candidates(
            categories,
            premium_min,
            limit_per_category
        )
        # 3.返回给AI，最好把Product处理成json返回
        return jsonable_encoder(products)


@tool
async def search_products_by_name(name: str):
    """根据产品名称关键字查询保险产品。

    当用户提到某个具体产品、但你还不知道它的 product_id 时使用，
    返回结果里包含产品的 id、名称、险种等信息。

    Args:
        name: 产品名称的关键字，例如“达尔文12号”。
    """
    async with AsyncSessionFactory() as session:
        service = ProductService(session)
        products, _ = await service.query_product_page(
            product_name=name,
            page_size=10,
        )
    return jsonable_encoder(products)


@tool
async def query_product_clause(
        query: str,
        k: int,
        product_id: int,
) -> str:
    """查询指定保险产品的条款内容。

    Args:
        query: 需要从保险条款中查询的问题。
        product_id: 保险产品ID。
    """
    from app.rag import retriever

    chunks = await retriever.retrieve(query, k, product_id)
    if not chunks:
        return "没有查询到相关保险条款。"

    # 1.为每个条款片段生成引用编号，并组装引用信息
    sources: list[dict] = []
    parts: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        source_id = f"ref-{index:03d}"
        section_path = " > ".join(chunk.section_path)
        sources.append(
            {
                "source_id": source_id,
                "clause_name": chunk.clause_name,
                "document_name": chunk.clause_name,
                "section_path": section_path,
                "content": chunk.content,
            }
        )
        parts.append(
            f"[{source_id}] 章节：{section_path}\n"
            f"内容：{chunk.content}"
        )

    # 2.通过 custom 事件把引用片段实时推给前端
    try:
        writer = get_stream_writer()
        writer(
            {
                "type": "additional_info",
                "data": {"clause_sources": sources},
            }
        )
    except Exception:
        # 不在 Graph 运行上下文中调用工具时没有 stream writer，忽略即可
        pass

    return "\n\n".join(parts)


@tool
async def save_insurance_plan(
    plan: InsurancePlanCreate,
    runtime: ToolRuntime[InsuranceAgentContext],
) -> dict[str, str]:
    """请用户确认后，保存当前保险推荐方案。

    当你查询完候选产品后，根据用户画像、候选产品生成保险组合方案，
    并需要保存到数据库时使用。
    """

    # 1.中断执行，把方案发给用户确认
    decision = interrupt(
        {
            "plan": plan.model_dump(mode="json"),
            "confirm_info": "是否确认保存这份保险推荐方案？",
            "action": ["approve", "reject"],
        }
    )

    # 2.用户拒绝，则不保存
    if decision.get("action") != "approve":
        return {
            "message": f"用户取消保存保险方案, 原因: {decision.get('reject_reason')}"
        }

    # 3.用户确认，保存方案（用户身份来自后端传入的 Context）
    async with AsyncSessionFactory() as session:
        service = InsurancePlanService(session)
        plan_id = await service.create_plan(
            user_id=runtime.context.user_id,
            data=plan,
        )

    return {
        "plan_id": str(plan_id),
        "message": "保险方案保存成功",
    }
