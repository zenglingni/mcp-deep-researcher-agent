# 架构说明

> 适用版本：`refactor: 迁移业务代码到 src 包` 之后。所有业务代码位于 `src/mcp_deep_researcher/`。

## 1. 系统拓扑

```text
Browser
  │
  ▼
Streamlit UI  (src/mcp_deep_researcher/streamlit_app.py, :8501)
  │  POST /research  (topic/depth/format, stream=True)
  ▼
FastAPI       (src/mcp_deep_researcher/client_server.py, :8080)
  │  依赖注入：model / MCP 客户端工厂 / ReAct 代理工厂 / 日期
  ▼
research_service.stream_research  ── MCP SSE ──▶  FastMCP (research_server.py, :8000)
                                                     ├─ browser_use.Agent
                                                     ├─ arxiv
                                                     ├─ docling
                                                     ├─ Tavily / SerpAPI
                                                     ├─ read_link (urllib)
                                                     └─ translate_api (LLM)
```

`graph.py` 是独立的 LangGraph 五节点流水线，**当前未被任何入口调用**（历史遗留）。

## 2. 目录结构与模块职责

```text
src/mcp_deep_researcher/
├── __init__.py           # 包元信息，仅导出 __version__，导入无副作用
├── config.py             # 环境变量、模型工厂（懒加载 + 缓存）、日期
├── prompts.py            # 全部提示词模板（内容冻结，受指纹测试保护）
├── research_service.py   # ReAct 取数 + 报告流式编排（纯逻辑 + DI）
├── graph.py              # LangGraph 五节点流水线（未接线）
├── client_server.py      # FastAPI 应用：POST /research
├── research_server.py    # FastMCP：8 个研究工具
├── streamlit_app.py      # Streamlit UI
├── read_link.py          # HTML → 纯文本
├── search_api.py         # Tavily / SerpAPI
└── translate_api.py      # 翻译
```

| 模块 | 是否入口 | 外部 IO | 可离线测试 |
|---|---|---|---|
| `config` | 否 | `.env` | 是 |
| `prompts` | 否 | 无 | 是（指纹） |
| `research_service` | 否 | 通过注入的 model/MCP/agent | 是 |
| `graph` | 否 | 注入的 LLM | 是 |
| `client_server` | 是 | HTTP | 部分（环境受限时用 AST 契约测试） |
| `research_server` | 是 | browser/arxiv/docling/http | 工具逻辑可（依赖替身） |
| `streamlit_app` | 是 | HTTP | 纯函数可 |
| `read_link` / `search_api` / `translate_api` | 否 | urllib / requests / LLM | 是（替身） |

## 3. 依赖关系

```text
config ◄── prompts（prompts 只依赖标准库）
config ◄── graph ──► prompts
config ◄── research_service ──► prompts
config ◄── read_link / search_api / translate_api ◄── prompts
config, prompts, read_link, search_api, translate_api ◄── research_server
config, research_service ◄── client_server
config ◄── streamlit_app
```

- 全部为包内相对导入，无循环依赖。
- 重依赖（`browser_use`、`docling`、`serpapi`、`langchain_mcp_adapters`）均在函数内导入，模块导入不拉起外部栈。

## 4. 执行链路

### 4.1 HTTP 研究链路

1. Streamlit 发起流式 POST。
2. `client_server.research` 获取模型（`config.build_chat_model`，缓存）。
3. `research_service.stream_research`：
   1. `mcp_client_factory()` → `get_tools()`；
   2. `agent_factory(model, tools)` → ReAct 代理；
   3. 取数提示词（未知 depth 回落 medium）→ `ainvoke(..., recursion_limit=10)`；
   4. 抽取 `type == "tool"` 消息；为空用固定兜底文案；
   5. 报告提示词 → `model.astream` 逐块产出，同时累积全文；
   6. 从"取数文本 + 报告全文"抽 URL 去重；
   7. 输出尾包 `\nENDOFTEXTSTREAM\n{"report_complete": true, "sources": [...]}`。
4. 任意异常 → 只输出 `{"error": ..., "sources": []}`，HTTP 仍 200。

### 4.2 MCP 工具链路

| 工具 | 实现 | 依赖 |
|---|---|---|
| `web_search` | `browser_use.Agent` 搜索并解析 JSON | browser-use、browser |
| `browse_url` | `browser_use.Agent` 打开页面 | browser-use |
| `search_arxiv` | `arxiv.Client` + PDF 链接过滤 | arxiv |
| `extract_article_content` | docling 解析 PDF | docling |
| `get_article_preview` | docling + tiktoken 截断 | docling、tiktoken |
| `search_by_api` | Tavily | requests、`TAVILY_API_KEY` |
| `LinkReader` | urllib 抓取 + HTML 提纯 | urllib |
| `Translator` | LLM 翻译 | `Doubao_Seed_16_Flash` |

传输：SSE（`:8000`），未启用 stdio；日志统一 stderr，不会污染 JSON-RPC。

### 4.3 LangGraph 链路

`make_graph(llm=..., current_date=...)` 编译后按 `understand_task → collect_data →
analyze_data → generate_report → translate_report` 顺序执行；`collect_data` 使用固定
模拟条目。**未接入 HTTP 入口**。

## 5. 对外契约（冻结项）

| 契约 | 内容 |
|---|---|
| HTTP | `POST /research`；`topic` / `depth`(默认 `"shallow"`) / `format`(默认 `"markdown"`)；`text/plain` 流 |
| 流式协议 | 正文块 + `\nENDOFTEXTSTREAM\n` + `{"report_complete": true, "sources": [{"url": ...}]}` |
| 异常流 | `{"error": "<str(e)>", "sources": []}`，HTTP 200 |
| MCP | 8 个工具的名称、参数顺序、默认值（5 / 1000 / `'zh'`）、description |
| 工具返回 | `Title/URL/Source/Content[:500]...`、`\n\n---\n\n`；Arxiv `\n\n-------\n\n` |
| 提示词 | 10 个模板的 SHA-256 指纹（`tests/test_prompt_fingerprints.py`） |
| 异常语义 | `KeyError('NAME')`、`Error reading URL:`、`Unexpected error:`、空文本 `first_lines` 抛 `IndexError` |

## 6. 可观测现状

- 仅使用标准库 `logging`：`info`（工具调用/结果）、`debug`（提示词、Agent、原文）、`exception`（流内错误）。
- 输出 stderr；未接入 Langfuse / OpenTelemetry，无 Trace/Span/链路 ID。
- 该缺口已登记，接入属于独立任务（会新增依赖与初始化逻辑）。

## 7. 已知缺陷

见 [01-current-state.md](01-current-state.md) §11（I1–I14）。本轮结构重构**未修复**任何缺陷，以保持行为等价。
