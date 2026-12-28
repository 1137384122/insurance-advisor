# 未雨 · 智能保险条款问答与保障方案助手

一个面向投保人的保险条款问答与保障方案助手：回答条款问题时给出原文引用，支持候选产品筛选、保障方案生成，方案经用户确认后入库。

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.15-3776AB?logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.139-009688?logo=fastapi&logoColor=white" />
  <img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-1.x-1C3C3C" />
  <img alt="Milvus" src="https://img.shields.io/badge/Milvus-3.0-00A1EA" />
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" />
</p>

## 项目简介

保险条款又长又专业，普通人很难看懂；而通用大模型不了解具体产品的条款，容易“一本正经地胡说”。

**未雨**把条款文档做成了可检索的知识库：

- 用 **RAG** 回答条款问题，并给出条款原文的引用（`ref-001`）和来源，避免编造；
- 用 **LangGraph 多工作流 Agent** 做意图识别和任务分发：条款问答 / 方案推荐 / 理赔 / 转人工 / 兜底；
- 用 **工具调用** 查询真实产品、检索条款、保存方案；
- 用 **interrupt 人工确认** 保护“保存方案”这类写操作；
- 用 **SSE 流式输出** 提升打字机式回答的体验。

## 功能特性

- **条款 RAG**：MinerU 解析条款 PDF → 大模型修正表格错位 → 按章节切父块、按 500/50 递归切子块并拼接章节路径 → 父块存 PostgreSQL、子块入 Milvus。
- **混合检索**：Milvus 融合稠密向量 + BM25 稀疏召回，经 `qwen3.7-text-rerank` 重排；按 `product_id` 过滤、按父块去重后组装上下文。
- **多工作流编排**：主图 `route` 节点用结构化输出做意图识别，再路由到对应子图/节点。
- **子 Agent 工具**：候选产品查询、按名称查产品、条款问答（带引用）、保存方案。
- **引用溯源**：检索片段自动编号 `ref-001…`，回答文本带引用标记，引用信息随流推送并写回 State，刷新后仍可恢复。
- **人工确认**：保存方案前用 `interrupt` 暂停，前端确认后以恢复命令继续执行；中断状态随 Checkpointer 持久化，服务重启/页面刷新后可继续确认。
- **会话记忆**：以 `thread_id` 为分区键，Checkpointer 保存多轮消息、引用和中断状态；支持会话列表、重命名、历史查询、删除。
- **身份隔离**：用户身份经运行时 Context 注入工具，不进入模型可见的参数，降低提示注入伪造身份的风险。
- **流式输出**：LangGraph 事件流 + SSE 推送 `message` / `additional_info` / `interrupt` / `done` 事件。
- **评测**：自建 50 条投保人视角的评测问题，对检索链路做过消融对比。

## 系统架构

```mermaid
flowchart TD
    U["用户（浏览器）"] --> FE["前端 React + Vite :5173"]
    FE -->|"POST /api/v1/chat（SSE）"| API["FastAPI agent-service :8001"]
    API --> CS["ChatService"]
    CS --> G["LangGraph 主图 orchestrator"]
    G --> R["route 意图路由"]
    R -->|chitchat| CC["闲聊子 Agent"]
    R -->|"recommendation_plan"| IA["保险顾问子 Agent"]
    R -->|"claim / human_handoff / fallback"| FB["其余节点"]
    IA --> T["工具：产品查询 / 条款检索 / 保存方案"]
    T --> PG[("PostgreSQL")]
    T --> MV[("Milvus 稠密 + BM25")]
    CS --> CP[("Checkpointer（PostgreSQL）")]
    subgraph OFF["离线知识库"]
        PDF["条款 PDF（10 份）"] --> MU["MinerU 解析 + LLM 修正"] --> CH["父块 / 子块切分"]
        CH --> MV
        CH --> PG
    end
```

## 技术栈

| 层次 | 技术 |
|---|---|
| 语言 / 框架 | Python 3.15、FastAPI、SQLAlchemy 2.0（asyncpg / psycopg） |
| Agent | LangChain、LangGraph（StateGraph、Checkpointer、interrupt） |
| 大模型 | DeepSeek（对话）、DashScope（embedding：qwen3.7-text-embedding；rerank：qwen3.7-text-rerank） |
| 检索 | MinerU（PDF 解析）、Milvus（稠密向量 + BM25 稀疏向量混合检索） |
| 数据库 | PostgreSQL 16（业务数据 + LangGraph Checkpointer） |
| 前端 | React + Vite + TypeScript |
| 部署 | Docker Compose |

## 目录结构

```text
insurance-advisor/
├── agent-service/                 # FastAPI 后端
│   ├── app/
│   │   ├── agents/                # 主图 orchestrator、意图路由、保险顾问、闲聊、工具
│   │   ├── modules/               # product / chat / chat_threads / insurance_plan
│   │   ├── rag/                   # 入库 pipeline、retriever、embeddings
│   │   ├── infra/                 # 数据库、checkpointer
│   │   └── core/                  # 配置、日志、异常
│   ├── scripts/                   # 知识库构建脚本、检索评测脚本
│   ├── data/                      # 条款原文、解析缓存、评测集
│   └── pyproject.toml             # 依赖管理（uv）
├── frontend/                      # React + Vite 前端
├── deploy/                        # docker-compose（PostgreSQL、Milvus、MinIO、Attu）
└── README.md
```

## 快速开始

### 1. 环境要求

- Python 3.14+（使用 [uv](https://docs.astral.sh/uv/) 管理依赖）
- Node.js 18+
- Docker（用于 PostgreSQL、Milvus 等依赖服务）

### 2. 配置环境变量

```bash
cp agent-service/.env.example agent-service/.env
# 填入自己的 key：DEEPSEEK_API_KEY、DASHSCOPE_API_KEY、MINERU_TOKEN
```

### 3. 启动依赖服务

```bash
docker compose -f deploy/docker-compose.yml up -d
```

> 若需要 Milvus 的 rerank 能力，请按 `deploy/milvus/user.yaml.example` 配置 `deploy/milvus/user.yaml`（文件已被 gitignore，不会提交）。

### 4. 构建知识库

```bash
cd agent-service
uv sync
uv run python scripts/ingest_rag.py
```

### 5. 启动后端

```bash
uv run python -m app.main        # http://127.0.0.1:8001
```

健康检查：`GET http://127.0.0.1:8001/health`

### 6. 启动前端

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

## 主要接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| GET | `/api/v1/products` | 分页查询产品（`page`、`page_size`、`category`） |
| GET | `/api/v1/products/candidates` | 按险种/保费上限查询候选产品 |
| POST | `/api/v1/chat` | 流式对话（SSE：`message` / `additional_info` / `interrupt` / `done`） |
| GET / POST | `/api/v1/chat-threads` | 会话列表 / 新建会话 |
| GET | `/api/v1/chat-threads/{id}/messages` | 会话历史（含引用、未处理的中断） |
| PATCH / DELETE | `/api/v1/chat-threads/{id}` | 重命名 / 删除会话 |

## 检索评测

自建 50 条投保人视角的评测问题（覆盖 10 份条款、4 个险种），评测集和结果位于 `agent-service/data/eval/`。

| 方法 | Recall@5 | Top-1 | MRR@5 | 平均检索耗时 |
|---|---:|---:|---:|---:|
| BM25 稀疏检索 | 100% | 78% | 0.875 | 8 ms |
| 稠密向量检索 | 100% | 88% | 0.928 | 7 ms |
| 混合检索（稠密 + BM25，RRF） | 100% | 86% | 0.923 | 9 ms |
| 混合检索 + qwen3.7-text-rerank 重排 | 100% | **96%** | **0.980** | 544 ms |

> 结论：重排对排序质量提升明显（Top-1 86% → 96%，MRR@5 0.923 → 0.980）。当前知识库规模下 Recall@5 已饱和（50/50），不作为区分指标。

## License

MIT
