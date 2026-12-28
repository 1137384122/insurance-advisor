"""RAG 用的向量化模型（构建知识库和在线检索必须用同一个）。

注意：构建（ingest）和检索（retriever）用的 embedding 模型必须一致——
不同模型算出来的向量不在同一个语义空间里，混用会导致检索结果完全不对。
"""

from langchain_community.embeddings import DashScopeEmbeddings

from app.core.config import settings


class BatchedDashScopeEmbeddings(DashScopeEmbeddings):
    """DashScope 的 embedding 接口单次有条数上限（qwen3.7-text-embedding 最多 20 条），
    这里把长列表分批调用，避免一次传几百条报错。
    """

    batch_size: int = 20

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            results.extend(super().embed_documents(batch))
        return results


def create_embeddings() -> BatchedDashScopeEmbeddings:
    return BatchedDashScopeEmbeddings(
        model="qwen3.7-text-embedding",          # 1024 维（默认）
        dashscope_api_key=settings.rag.dashscope_api_key,
    )
