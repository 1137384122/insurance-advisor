# 保险条款检索评测

## 结论

- 已自建 **50 条**面向投保人视角的评测问题，覆盖 **10 份条款、4 个险种**，每份条款 5 条。
- 在“按 `product_id` 过滤、检索 top-5 子块并映射到父章节”的口径下，**所有方案的 Recall@5 都是 50/50 = 100%**。这个指标在当前小知识库上已经饱和，**不能写成“混合检索 Recall@5 由 X 提升到 Y”**。
- 能拉开差距的是排序质量。当前生产配置（`qwen3.7-text-rerank`）：

| 方法 | Recall@5 | Top-1 | MRR@5 | 平均检索耗时（不含 query embedding） |
|---|---:|---:|---:|---:|
| BM25 稀疏检索 | 100% (50/50) | 78% | 0.875 | 8 ms |
| 稠密向量检索 | 100% (50/50) | 88% | 0.928 | 7 ms |
| 混合检索（稠密 + BM25，RRF） | 100% (50/50) | 86% | 0.923 | 9 ms |
| 混合检索 + qwen3.7-text-rerank 重排 | 100% (50/50) | 96% | 0.980 | 544 ms |

因此，**这里能证明的是重排对排序质量的提升**：相对混合检索无重排，Top-1 从 86% 提升到 96%，MRR@5 从 0.923 提升到 0.980；相对纯稠密检索，Top-1 从 88% 提升到 96%。混合召回（RRF）本身在这 50 题上没有超过纯稠密，不能宣称“混合检索带来了召回提升”。

## 评测集

- 文件：`data/eval/retrieval_eval_50.json`
- 50 条问题均由人工编写，参考投保人口吻；答案依据已入库的 `data/processed/*.md` 条款。
- 覆盖条款：`product_id` 1、2、3、4、6、7、8、9、10、12（对应 10 份 PDF，避开重复录入的演示产品）。
- 每题只有 1 个金标父条款章节；金标由 `scripts/eval/build_retrieval_eval.py` 按完整章节路径唯一匹配。附有参考答案，便于人工核对。
- 题型覆盖：等待期、犹豫期、给付比例、免赔额、续保、宽限期、责任免除、保单权益、理赔时效等。

## 指标口径

- 检索对象是 **子块**（collection 内共 1355 条）；答案金标是 **父条款章节**（共 1094 条父块）。
- top-5 子块映射到 `parent_id`，其中任意一个属于金标父章节即算命中。
- 每题单个金标，因此 `Recall@5 = 命中题数 / 50`，等价于 `Hit@5`。
- `Top-1`：金标章节出现在第 1 位的问题占比；`MRR@5`：首个命中位置倒数的平均值。
- 生产代码 `ParentChunkRetriever.retrieve` 会在 top-5 子块后按 `parent_id` 去重，实际最终返回的父块平均约 4.3 个（最少 1 个）。简历里如写“Recall@5”，应与代码口径说明一致，不能说成“最终返回 5 个父块”。

## 为什么 Recall@5 都是 100%

1. 当前知识库只有 10 份条款，按 `product_id` 过滤后单个产品只有约 26–73 个父章节；top-5 已覆盖其中较大比例。
2. 50 条问题与条款正文有较多自然词汇重叠，BM25 和稠密检索都能轻松命中。
3. 数据量偏小，检索任务的区分度有限；要把 Recall@5 作为区分性指标，更适合把条款扩充到 30–50 份，并加入更口语化/跨条款的问题后重测。

## 模型与运行注意

- 混合检索与重排模型已做成配置项：`.env` 中 `RERANK_MODEL=qwen3.7-text-rerank`，`app/rag/retriever.py` 读取该配置。
- 实测 `gte-rerank-v2` 和截图中的 `qwen3-rerank` 当前调用会返回 `Arrearage`（阿里云百炼账号余额/账户状态问题）；`qwen3.7-text-rerank` 可正常调用。
- 旧模型 `gte-rerank-v2` 的 50 题结果保留在 `data/eval/retrieval_eval_results_gte-rerank-v2.json`：Top-1 88%、MRR@5 0.940、Recall@5 仍为 100%。

重跑：

```powershell
uv run python scripts/eval/build_retrieval_eval.py
uv run python scripts/eval/evaluate_retrieval.py
# 只看不依赖重排的方案：
uv run python scripts/eval/evaluate_retrieval.py --methods bm25,dense,hybrid_rrf --output data/eval/retrieval_eval_results_no_rerank.json
```

输出：

- `data/eval/retrieval_eval_results.json`：当前 `qwen3.7-text-rerank` 结果，含逐题 top-5 子块映射的父块 id、是否命中、命中名次。
- `data/eval/retrieval_eval_results_no_rerank.json`：BM25 / 纯稠密 / 混合 RRF 对照。
- `data/eval/retrieval_eval_results_gte-rerank-v2.json`：旧重排模型结果备份。

## 下一步（如果要拿到 Recall@5 的提升）

- 当前 50 题的 Recall@5 已经饱和；想让 Recall@5 有区分度，优先把条款库扩到 **30–50 份**，或加入更口语化、跨章节的问题，而不是继续加简单题。
- 目前金标是“父章节级”，相对宽松；如果要更严格，可标注具体答案子块后重算。
- 24 个 product 记录对应 10 份唯一条款，重复产品也在各自 `product_id` 下重复写入父/子块。扩大知识库或做跨产品检索前，建议按条款文件去重，避免重复文档占召回名额。

## 简历里的可选写法

不要把“Recall@5 从 X 提升到 Y”写上去，因为实测 X = Y = 100%。可以考虑：

- 强调重排收益：  
  **自建 50 条投保人视角评测集（10 份条款、4 类险种）；混合检索接入 qwen3.7-text-rerank 后，Top-1 命中率 86%→96%，MRR@5 0.923→0.980。**
- 强调整体链路相对纯稠密：  
  **自建 50 条评测集；检索 Top-1 命中率 88%→96%，MRR@5 0.928→0.980。**
- 如果确实想保留“召回提升”的说法，需要先扩大知识库和/或提高题目难度后重测；当前 50 题不支持。
