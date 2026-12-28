"""保险条款检索评测：比较稠密检索、混合检索与混合+重排的 Recall@5。

评测口径：
- 每道题有且仅有 1 个金标父条款章节（由 build_retrieval_eval.py 解析生成）。
- 检索对象仍是子块；top-5 子块映射到 parent_id。
- 只要 top-5 子块中有任意一个属于金标父章节，即命中。
- Recall@5 = 命中题数 / 总题数（每题单个金标，等价于 Hit@5）。
- 重排模型由 .env 的 RERANK_MODEL 决定（当前默认 qwen3.7-text-rerank）。

运行：
    uv run python scripts/eval/evaluate_retrieval.py

加 --methods dense,hybrid_rrf 可以只跑部分方法。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

import asyncpg
from pymilvus import AnnSearchRequest, RRFRanker

from app.core.config import settings
from app.rag import retriever
from app.rag.retriever import create_reranker


DEFAULT_EVAL = PROJECT_ROOT / "data" / "eval" / "retrieval_eval_50.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "eval" / "retrieval_eval_results.json"
K = 5
FETCH_K = 10


async def load_gold_parent_ids(questions: list[dict]) -> dict[str, str]:
    """根据产品 id + 完整章节路径解析唯一金标父块 id。"""
    conn = await asyncpg.connect(settings.db.url.replace("postgresql+asyncpg", "postgresql"))
    try:
        rows = await conn.fetch(
            "select id, product_id, section_path from parent_chunks"
        )
    finally:
        await conn.close()

    by_key: dict[tuple[int, tuple[str, ...]], list[str]] = {}
    for r in rows:
        by_key.setdefault((r["product_id"], tuple(r["section_path"])), []).append(str(r["id"]))

    gold: dict[str, str] = {}
    for q in questions:
        key = (q["product_id"], tuple(q["gold_section_path"]))
        ids = by_key.get(key, [])
        if len(ids) != 1:
            raise RuntimeError(f"{q['id']} 的金标章节不唯一或不存在: {len(ids)} 个: {key}")
        gold[q["id"]] = ids[0]
    return gold


def top5_parent_ids(hits) -> list[str]:
    return [str(h["entity"]["parent_id"]) for h in hits]


def rank_of_gold(parent_ids: list[str], gold_id: str) -> int | None:
    for i, pid in enumerate(parent_ids, start=1):
        if pid == gold_id:
            return i
    return None


def eval_hit(top5: list[str], gold_id: str) -> tuple[bool, int | None]:
    rank = rank_of_gold(top5, gold_id)
    return rank is not None, rank


def search_dense(vs, query: str, embedding: list[float], product_id: int) -> list[str]:
    res = vs.client.search(
        collection_name=vs.collection_name,
        data=[embedding],
        anns_field="dense",
        search_params=vs.search_params[0],
        limit=K,
        filter=f"product_id == {product_id}",
        output_fields=["parent_id"],
    )
    return top5_parent_ids(res[0])


def _hybrid_reqs(vs, query: str, embedding: list[float], product_id: int):
    expr = f"product_id == {product_id}"
    return [
        AnnSearchRequest(
            data=[embedding],
            anns_field="dense",
            param=vs.search_params[0],
            limit=FETCH_K,
            expr=expr,
        ),
        AnnSearchRequest(
            data=[query],
            anns_field="sparse",
            param=vs.search_params[1],
            limit=FETCH_K,
            expr=expr,
        ),
    ]


def search_hybrid_rrf(vs, query: str, embedding: list[float], product_id: int) -> list[str]:
    res = vs.client.hybrid_search(
        collection_name=vs.collection_name,
        reqs=_hybrid_reqs(vs, query, embedding, product_id),
        ranker=RRFRanker(),
        limit=K,
        output_fields=["parent_id"],
    )
    return top5_parent_ids(res[0])


def search_hybrid_rerank(vs, query: str, embedding: list[float], product_id: int) -> list[str]:
    res = vs.client.hybrid_search(
        collection_name=vs.collection_name,
        reqs=_hybrid_reqs(vs, query, embedding, product_id),
        ranker=create_reranker(query),
        limit=K,
        output_fields=["parent_id"],
    )
    return top5_parent_ids(res[0])


def search_bm25(vs, query: str, embedding: list[float], product_id: int) -> list[str]:
    """仅 BM25 稀疏检索，作为混合检索的对照基线。embedding 参数仅为统一签名。"""
    res = vs.client.search(
        collection_name=vs.collection_name,
        data=[query],
        anns_field="sparse",
        search_params=vs.search_params[1],
        limit=K,
        filter=f"product_id == {product_id}",
        output_fields=["parent_id"],
    )
    return top5_parent_ids(res[0])


METHODS = {
    "bm25": ("BM25 稀疏检索", search_bm25),
    "dense": ("稠密向量检索", search_dense),
    "hybrid_rrf": ("混合检索（稠密+BM25，RRF）", search_hybrid_rrf),
    "hybrid_rerank": (f"混合检索+{settings.rag.rerank_model}", search_hybrid_rerank),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-file", type=Path, default=DEFAULT_EVAL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--methods",
        default="bm25,dense,hybrid_rrf,hybrid_rerank",
        help="逗号分隔: bm25,dense,hybrid_rrf,hybrid_rerank",
    )
    args = parser.parse_args()

    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in METHODS:
            raise SystemExit(f"未知方法: {m}")

    eval_data = json.loads(args.eval_file.read_text(encoding="utf-8"))
    questions = eval_data["questions"]
    gold_ids = asyncio.run(load_gold_parent_ids(questions))

    vs = retriever.vector_store
    bm25_embeddings = vs.embedding_func.embed_documents([q["question"] for q in questions])
    if len(bm25_embeddings) != len(questions):
        raise RuntimeError("embedding 数量与问题数量不一致")
    embeddings = dict(zip([q["id"] for q in questions], bm25_embeddings))

    per_question = []
    summary: dict[str, dict] = {}
    for method in methods:
        label, fn = METHODS[method]
        hits = 0
        top1_hits = 0
        top3_hits = 0
        reciprocal_sum = 0.0
        latencies: list[float] = []
        detail_by_question = {}
        for q in questions:
            t0 = time.perf_counter()
            try:
                top5 = fn(vs, q["question"], embeddings[q["id"]], q["product_id"])
            except Exception as exc:  # 保留失败诊断，不静默吞掉
                print(f"[{method}] {q['id']} 检索失败: {type(exc).__name__}: {exc}", file=sys.stderr)
                raise
            latencies.append((time.perf_counter() - t0) * 1000)
            hit, rank = eval_hit(top5, gold_ids[q["id"]])
            if hit:
                hits += 1
                reciprocal_sum += 1.0 / rank
            if rank == 1:
                top1_hits += 1
            if rank is not None and rank <= 3:
                top3_hits += 1
            detail_by_question[q["id"]] = {
                "top5_parent_ids": top5,
                "hit": hit,
                "gold_rank": rank,
            }
        n = len(questions)
        summary[method] = {
            "label": label,
            "n": n,
            "recall_at_5": hits / n,
            "hit_count": hits,
            "top1_accuracy": top1_hits / n,
            "top3_accuracy": top3_hits / n,
            "mrr_at_5": reciprocal_sum / n,
            "avg_latency_ms": sum(latencies) / n,
        }
        per_question.append({"method": method, "details": detail_by_question})
        print(
            f"{method:14s} {label}: Recall@5 = {hits}/{n} = {hits/n:.2%}, "
            f"Top-1 = {top1_hits/n:.2%}, MRR@5 = {reciprocal_sum/n:.4f}, "
            f"平均检索耗时 = {sum(latencies)/n:.0f} ms"
        )

    # 按题输出（每种方法一行），方便核对
    detailed = []
    for q in questions:
        d = {
            "id": q["id"],
            "product_id": q["product_id"],
            "question": q["question"],
            "gold_section_path": q["gold_section_path"],
            "gold_parent_id": gold_ids[q["id"]],
            "methods": {},
        }
        for pq in per_question:
            d["methods"][pq["method"]] = pq["details"][q["id"]]
        detailed.append(d)

    # 增加方法间对比
    comparison = {}
    pairs = [
        ("dense", "hybrid_rerank"),
        ("dense", "hybrid_rrf"),
        ("bm25", "hybrid_rrf"),
        ("bm25", "hybrid_rerank"),
        ("hybrid_rrf", "hybrid_rerank"),
    ]
    for left, right in pairs:
        if left not in summary or right not in summary:
            continue
        comparison[f"{left}_to_{right}"] = {
            "recall_at_5_left": summary[left]["recall_at_5"],
            "recall_at_5_right": summary[right]["recall_at_5"],
            "delta_recall_at_5_pp": (summary[right]["recall_at_5"] - summary[left]["recall_at_5"]) * 100,
            "top1_left": summary[left]["top1_accuracy"],
            "top1_right": summary[right]["top1_accuracy"],
            "delta_top1_pp": (summary[right]["top1_accuracy"] - summary[left]["top1_accuracy"]) * 100,
            "mrr_at_5_left": summary[left]["mrr_at_5"],
            "mrr_at_5_right": summary[right]["mrr_at_5"],
            "delta_mrr_at_5": summary[right]["mrr_at_5"] - summary[left]["mrr_at_5"],
            "n": len(questions),
        }

    result = {
        "eval_set": eval_data["name"],
        "eval_file": str(args.eval_file),
        "k": K,
        "fetch_k": FETCH_K,
        "n": len(questions),
        "metric": "Recall@5（每题金标父条款章节；top-5 子块映射父块后任一命中即算命中）",
        "reranker_model": settings.rag.rerank_model,
        "summary": summary,
        "comparison": comparison,
        "questions": detailed,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n已写入 {args.output}")


if __name__ == "__main__":
    main()
