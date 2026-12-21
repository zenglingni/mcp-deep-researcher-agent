# iResearcher — MCP + ReAct 深度研究智能体

一个可本地部署的深度研究应用：用户在 Streamlit 输入主题，后端通过 **MCP 工具**完成网页检索、
网页正文读取、Arxiv 论文检索、PDF 解析与翻译，最终由 LLM **流式输出**带引用来源的研究报告。

技术栈：Python 3.12、FastAPI、Streamlit、LangChain / LangGraph（ReAct）、MCP（FastMCP，SSE）、
browser-use、docling、Tavily / SerpAPI、pytest + DeepEval + promptfoo。

## 1. 功能概览

| 能力 | 说明 |
|---|---|
| 主题研究 | 支持 `shallow` / `medium` / `deep` 三档深度与多种输出格式 |
| 流式报告 | 正文逐块返回，结束后附带引用源尾包 |
| 网页搜索 / 浏览 | browser-use 驱动浏览器执行搜索与页面读取 |
| Arxiv 检索 | 只保留带 PDF 链接的论文 |
| PDF 解析 | docling 提取全文与首页预览（tiktoken 截断） |
| Tavily / SerpAPI | 通过搜索 API 获取结构化结果 |
| URL 正文读取 | HTML → 纯文本，最长 10000 字符 |
| 翻译 | 独立模型端点，默认中文 |
| 多报告管理 | Streamlit 侧边栏保存/切换历史报告（无对话记忆） |

## 2. 架构

```text
┌──────────────────────┐
│ Streamlit UI :8501   │  输入主题、展示流式报告与引用源
└──────────┬───────────┘
           │ POST /research  (topic/depth/format, stream)
┌──────────▼───────────┐
│ FastAPI :8080        │  依赖注入：模型 / MCP 客户端 / ReAct 代理 / 日期
│ client_server        │
└──────────┬───────────┘
           │ research_service.stream_research
           │ 1. 拉取 MCP 工具  2. ReAct 取数  3. 报告流式生成
           │ 4. 抽取引用源     5. 输出尾包 / 错误包
┌──────────▼───────────┐
│ FastMCP :8000 (SSE)  │  8 个工具：web_search / browse_url / search_arxiv /
│ research_server      │  extract_article_content / get_article_preview /
└──────────┬───────────┘  search_by_api / LinkReader / Translator
           │
   browser-use · arxiv · docling · Tavily · urllib · LLM
```

`graph.py` 是独立的 LangGraph 五节点流水线，当前**未被任何入口调用**（历史遗留，已登记）。

## 3. 目录结构

```text
.
├── src/mcp_deep_researcher/     # 业务代码（唯一实现来源）
│   ├── __init__.py              # 包元信息，导入无副作用
│   ├── config.py                # 环境变量、模型工厂（懒加载 + 缓存）、日期
│   ├── prompts.py               # 全部提示词模板（受 SHA-256 指纹保护）
│   ├── research_service.py      # 取数 + 报告流式编排（纯逻辑 + 依赖注入）
│   ├── graph.py                 # LangGraph 五节点流水线（未接线）
│   ├── client_server.py         # FastAPI：POST /research
│   ├── research_server.py       # FastMCP：8 个工具
│   ├── streamlit_app.py         # Streamlit UI 与流式行解析
│   ├── read_link.py             # HTML → 纯文本
│   ├── search_api.py            # Tavily / SerpAPI
│   └── translate_api.py         # 翻译
├── tests/                       # 单元/工具/Agent/E2E/安全/幻觉守卫（全离线）
│   ├── meta.py                  # layer/tag/risk + 四段式 docstring
│   ├── fakes.py                 # FakeChatModel / FakeToolCallingModel / FakeMCPClient
│   └── test_*.py
├── eval/                        # DeepEval / promptfoo 语义评测（不阻断）
├── docs/                        # 架构、开发、测试、代码导读、重构记录
├── examples/browser_demo.py     # browser-use 示例
├── research_server.py           # 入口 shim（MCP）
├── client_server.py             # 入口 shim（FastAPI）
├── streamlit_app.py             # 入口 shim（Streamlit）
├── browser_use/                 # 第三方 vendor 快照（勿改）
├── run_*.sh / kill_all.sh
├── requirements.txt / requirements-dev.txt
├── pyproject.toml               # pytest / coverage / 打包配置
└── .github/workflows/quality.yml
```

## 4. 快速开始

```bash
# 1. 依赖
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt

# 2. 配置
cp .env.example .env    # 填写模型端点、API Key、搜索密钥

# 3. 启动
sh run_research_server.sh   # MCP SSE  :8000
sh run_client.sh            # FastAPI  :8080
sh run_app.sh               # Streamlit:8501
# 或一键启动
sh run_all.sh

# 4. 停止
sh kill_all.sh
```

根级三个 `.py` 只是**入口 shim**：把 `src` 注入 `sys.path` 后调用包内 `main()`，
因此原有 `run_*.sh` 与 `streamlit run streamlit_app.py` 命令保持不变。

## 5. 配置

| 变量 | 必填 | 用途 |
|---|---|---|
| `OPENAI_API_KEY` | 是 | 模型网关密钥 |
| `OPENAI_BASE_URL` | 是 | OpenAI 兼容网关地址 |
| `DeepSeek_R1_0528` | 是 | HTTP 服务 / LangGraph 模型端点 |
| `Doubao_Seed_16` | 是 | browser-use 代理模型端点 |
| `Doubao_Seed_16_Flash` | 是 | 翻译模型端点 |
| `TAVILY_API_KEY` | 使用 `search_by_api` 时 | Tavily 密钥 |
| `SERPAPI_KEY` | 使用 SerpAPI 时 | SerpAPI 密钥 |
| `BROWSER_SERVER_URL` | 否 | MCP SSE 地址，默认 `http://localhost:8000/sse` |
| `API_URL` | 否 | Streamlit 访问的后端地址，默认 `http://localhost:8080` |

约定：**变量名即模型端点配置键**，模型 ID 不写入代码；`.env` 已被忽略，禁止提交密钥。

## 6. 测试与质量门禁

```bash
# 全量（离线、无需 .env / 网络）
python -m pytest tests -o addopts=""

# 分层
python -m pytest tests -m layer_unit
python -m pytest tests -m layer_tool
python -m pytest tests -m layer_agent
python -m pytest tests -m layer_e2e
python -m pytest tests -m layer_security
python -m pytest tests -m layer_semantic

# CI 口径（覆盖率阈值 75%）
python -m pytest tests -m "not semantic" --strict-markers \
  --cov=mcp_deep_researcher --cov-report=term-missing --cov-fail-under=75
```

| 层 | 覆盖内容 |
|---|---|
| 单元 | 纯函数、提示词指纹、参数解析、工具输出解析 |
| 工具集成 | 8 工具 × 入参/异常/超时/错误格式/脱敏 + MCP Memory 协议 |
| Agent 流程 | ReAct 顺序、工具选择、终止、recursion_limit、日志契约 |
| 语义/幻觉 | 虚构 arXiv/URL 确定性守卫（CI 可跑） |
| E2E | 离线闭环 + HTTP 端点（依赖可用时） |
| 安全 | 注入、超长、SSRF、路径面、密钥/堆栈/日志泄露 |

语义指标（DeepEval / promptfoo）在 `eval/`，只做看板、不阻断；详见 [eval/README.md](eval/README.md)。

## 7. 对外契约（不要随意修改）

| 契约 | 内容 |
|---|---|
| HTTP | `POST /research`；`topic` / `depth`（默认 `shallow`）/ `format`（默认 `markdown`）；`text/plain` 流 |
| 流式协议 | 正文块 + `\nENDOFTEXTSTREAM\n` + `{"report_complete": true, "sources": [{"url": ...}]}` |
| 异常流 | `{"error": "<str(e)>", "sources": []}`，HTTP 仍 200 |
| MCP | 8 个工具的名称、参数顺序、默认值（5 / 1000 / `'zh'`）、description |
| 提示词 | 10 个模板受 `tests/test_prompt_fingerprints.py` 的 SHA-256 锁定 |
| 异常语义 | `KeyError('NAME')`、`Error reading URL:`、`Unexpected error:`、空文本 `first_lines` 抛 `IndexError` |

## 8. 已知问题（只登记，未修复）

`read_link` 无超时/SSRF 防护、日志未脱敏、错误包直接回传 `str(e)`、Docker 编排失效、
`fastapi/starlette` 与 `mcp` 版本冲突、`graph.py` 未接线、未接入 Trace。
完整清单见 [docs/01-current-state.md](docs/01-current-state.md) §11。

## 9. 文档索引

| 文档 | 内容 |
|---|---|
| [docs/01-current-state.md](docs/01-current-state.md) | 重构前基线、契约清单、已登记缺陷 |
| [docs/02-refactor-plan.md](docs/02-refactor-plan.md) | 结构重构方案与风险/回归矩阵 |
| [docs/architecture.md](docs/architecture.md) | 分层架构、模块职责、链路与协议细节 |
| [docs/development.md](docs/development.md) | 环境、配置、启动、调试、测试、排障 |
| [docs/03-test-strategy.md](docs/03-test-strategy.md) | 6 层测试策略、用例设计表、CI 门禁 |
| [docs/04-test-report.md](docs/04-test-report.md) | 执行结果、xfail 风险、flaky 清单 |
| [docs/05-code-guide.md](docs/05-code-guide.md) | 代码导读：关键函数、调用关系、修改指南 |
| [docs/refactor-report.md](docs/refactor-report.md) | 结构重构变更清单与回归步骤 |
