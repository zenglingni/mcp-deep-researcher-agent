# 现状梳理（重构前基线）

> 本文件记录本轮"结构重构"开始前的真实状态，作为行为等价回归的基线。所有结论均来自当前仓库代码与实测，不包含推测。

## 1. 结论摘要

| 维度 | 现状 |
|---|---|
| 代码规模 | 第一方 11 个 Python 文件、1529 行；`browser_use/` 为 38 个 py 文件的第三方 vendor 快照 |
| 目录结构 | 业务代码全部平铺在仓库根目录，无 `src/`，无 Python 包 |
| 外部依赖边界 | LLM（OpenAI 兼容网关）、MCP（SSE）、browser-use、arxiv、docling、Tavily/SerpAPI、urllib |
| 测试 | `tests/` 下 75 个离线用例全绿；核心模块覆盖率 100%，整体 83% |
| 可观测 | **未接入 Langfuse / OpenTelemetry**，仅有标准库 `logging`（stderr） |
| 已知环境问题 | `fastapi/starlette` 版本冲突、`langchain_mcp_adapters` 与 `mcp` 不兼容、未安装 `patchright`/`serpapi` |

> 说明：需求描述中的"可观测链路（Langfuse / OpenTelemetry）"在当前代码中并不存在（全仓 grep 无命中）。按"不改变行为、不擅自引入依赖"的要求，本轮只保留既有 `logging` 语义，不新增 SDK 接入。

## 2. 运行时拓扑

```text
Browser
  │
  ▼
Streamlit UI (streamlit_app.py, :8501)
  │  POST /research  (JSON: topic/depth/format, stream=True)
  ▼
FastAPI client_server.py (:8080)
  │  1) 读取 .env / 懒加载 LLM(DeepSeek_R1_0528)
  │  2) MultiServerMCPClient 连接 BROWSER_SERVER_URL (默认 http://localhost:8000/sse)
  │  3) create_react_agent(model, tools) 取数
  │  4) model.astream(报告提示词) 流式输出
  │  5) 追加 "\nENDOFTEXTSTREAM\n{...sources}" 尾包
  ▼
MCP 服务 research_server.py (FastMCP, SSE :8000)
  ├─ web_search / browse_url      → browser_use.Agent（Doubao_Seed_16）
  ├─ search_arxiv                 → arxiv
  ├─ extract_article_content      → docling（按 URL 解析 PDF）
  ├─ get_article_preview          → docling + tiktoken 截断
  ├─ search_by_api                → search_api.search_by_tavily
  ├─ LinkReader                   → read_link.read_link（urllib）
  └─ Translator                   → translate_api.translate_text（Doubao_Seed_16_Flash）
```

补充：`graph.py`（LangGraph 5 节点流水线）当前**没有被任何入口调用**，属于独立模块（历史遗留）。本轮重构不改变该事实。

## 3. 代码清单

| 文件 | 行数 | 职责 | 是否被运行时调用 |
|---|---|---|---|
| `config.py` | 88 | 环境变量懒加载、`require_env`、模型工厂、日期 | 是（多处） |
| `prompts.py` | 219 | 全部提示词模板与深度映射 | 是 |
| `research_service.py` | 149 | ReAct 取数 + 报告流式编排、引用源抽取、错误包 | 是 |
| `client_server.py` | 93 | FastAPI `/research` 契约与依赖装配 | 是（入口） |
| `research_server.py` | 294 | FastMCP 8 个工具 | 是（入口） |
| `graph.py` | 139 | LangGraph 5 节点流水线 | 否（未接线） |
| `streamlit_app.py` | 256 | Streamlit UI + 流式行解析 | 是（入口） |
| `read_link.py` | 73 | HTML → 纯文本 | 是（被 MCP 工具调用） |
| `search_api.py` | 110 | Tavily / SerpAPI 封装 | 是 |
| `translate_api.py` | 44 | 翻译封装 | 是 |
| `use_browser.py` | 64 | browser-use 示例脚本 | 否（示例） |

其他：`browser_use/`（vendor）、`tests/`（75 用例）、`output_report/`（产物）、`assets/`、`docker/`、`run_*.sh`、`requirements*.txt`、`.env.example`。

## 4. 第一方依赖图

```text
config ◄── prompts                 （prompts 只依赖标准库）
config ◄── graph ──► prompts
config ◄── research_service ──► prompts
config ◄── read_link / search_api / translate_api ◄── prompts
config, prompts, read_link, search_api, translate_api
        ◄── research_server（MCP 入口）
config, research_service ◄── client_server（HTTP 入口）
config ◄── streamlit_app（UI 入口）
```

- 无循环依赖。
- `research_server` 的重依赖（`browser_use`、`docling`、`serpapi`）已改为调用时导入，模块在无浏览器栈环境下可导入（实测 0.35s）。
- 平铺布局带来的隐患：`config`、`graph` 等通用名占据顶层命名空间，可能与第三方包同名冲突。

## 5. Agent 执行流程（HTTP 链路，逐行对应）

1. `streamlit_app.query_research_api` 向 `/research` 发起流式 POST。
2. `client_server.research`：`get_research_model()`（`config.build_chat_model`，懒加载 + 缓存）。
3. `research_service.stream_research` 调 `mcp_client_factory()` → `await get_tools()`。
4. `agent_factory(model, tools)` → `create_react_agent`。
5. 拼取数提示词（`prompts.build_research_agent_prompt`，深度未知值回落 `medium`），`agent.ainvoke(..., {"recursion_limit": 10})`。
6. `extract_tool_output` 拼接 `type == "tool"` 的消息；为空则使用固定兜底文案。
7. 拼报告提示词（`build_source_report_prompt`，不含 `Current Date`），`model.astream` 逐块 yield。
8. `extract_source_urls` 从"取数文本 + 报告正文"按出现顺序抽 URL 去重。
9. 尾包 `\nENDOFTEXTSTREAM\n{"report_complete": true, "sources": [...]}`；异常时仅返回 `{"error": ..., "sources": []}`（HTTP 仍为 200）。

## 6. 契约基线（重构期间必须冻结）

| 契约 | 基线值 |
|---|---|
| HTTP | `POST /research`，请求体 `topic`、`depth`（默认 `"shallow"`）、`format`（默认 `"markdown"`）；响应 `text/plain` 流 |
| 流式协议 | 正文块 → `\nENDOFTEXTSTREAM\n` + `{"report_complete": true, "sources": [{"url": ...}]}` |
| 异常流 | `{"error": "<str(e)>", "sources": []}`，不 re-raise |
| MCP 工具 | 8 个：`web_search` / `browse_url` / `search_arxiv` / `extract_article_content` / `get_article_preview` / `search_by_api` / `LinkReader` / `Translator`；名称、参数顺序、默认值（`num_results=5`、`chunk_size=1000`、`lang='zh'`）、description 全部冻结 |
| 工具返回格式 | 搜索结果 `Title/URL/Source/Content[:500]...`、`\n\n---\n\n` 分隔；Arxiv `\n\n-------\n\n` 分隔；错误前缀 `Error parsing search results: ` |
| 提示词 | 7 个模板与重构前**逐字符一致**（含 8/12 空格缩进与空行），已有测试与脚本双重校验 |
| 异常语义 | `require_env` 缺失抛 `KeyError('NAME')`；`read_link` 返回 `Error reading URL:` / `Unexpected error:` 字符串；`first_lines("")` 抛 `IndexError` |
| 配置 | 环境变量名不变（`DeepSeek_R1_0528`、`Doubao_Seed_16`、`Doubao_Seed_16_Flash`、`OPENAI_API_KEY`、`OPENAI_BASE_URL`、`SERPAPI_KEY`、`TAVILY_API_KEY`、`BROWSER_SERVER_URL`、`API_URL`） |

## 7. 配置与环境变量

- `.env` 由 `config.load_env()` 幂等加载（`python-dotenv`），未被 git 跟踪（`.gitignore:131`）。
- 模型端点全部通过环境变量间接引用，无硬编码模型名与密钥。
- `.env.example` 中 `REPORT_SERVER_URL`、`MODEL` 当前无代码引用（历史遗留）。
- 服务端口：Streamlit 8501、FastAPI 8080、MCP SSE 8000；绑定地址 `0.0.0.0`。

## 8. 测试现状

```text
tests/
├── conftest.py                      # 路径注入 + 模型缓存清理
├── fakes.py                         # FakeChatModel / FakeMCPClient / FakeAgent / FakeMessage
├── test_client_server_contract.py   # AST 校验 HTTP 契约（当前环境无法 import FastAPI）
├── test_config.py                   # env 语义、缓存
├── test_prompts.py                  # 缩进/日期/深度兜底
├── test_graph.py                    # 5 节点顺序与 state
├── test_read_link.py                # 提纯/截断/错误文案
├── test_research_server.py          # 解析纯函数、Article、8 工具契约
├── test_research_service.py         # 流式协议、源去重、异常包
├── test_search_api.py               # payload/密钥/两种实现
├── test_streamlit_app.py            # 流式行解析、API 调用、落盘
└── test_translate_api.py            # 提示词与替身注入
```

- 75 个用例全部离线、确定性；`pytest tests -q` 全绿。
- 覆盖率：`config/prompts/research_service/graph/research_server/read_link/search_api/translate_api` 均 100%，`streamlit_app` 30%（仅 UI 主循环未覆盖），合计 83%。
- 缺口：无 MCP Memory Transport 集成用例、无 E2E（受环境依赖冲突限制）、无语义评测集、无 CI 门禁。

## 9. 可观测现状

- 仅有 `logging.getLogger(__name__)`，级别使用：`info`（工具调用与结果）、`debug`（提示词、Agent 对象、原文内容）、`exception`（流内错误）。
- 无 Trace/Span、无链路 ID、无 Langfuse/OTel、无指标与事件上报。
- 日志统一走 stderr；MCP 当前仅使用 SSE 传输，未启用 stdio，因此不存在污染 JSON-RPC 的路径（若未来切 stdio，现有实现已符合"日志走 stderr"要求）。
- 未发现日志中输出 `API Key` / `Authorization`。

## 10. 结构性问题清单

| 编号 | 类别 | 位置 | 问题 |
|---|---|---|---|
| S1 | 布局 | 仓库根目录 | 业务代码平铺，无 `src/` 与包边界；`config`、`graph` 等通用名占顶层命名空间，存在与三方包冲突风险 |
| S2 | 布局 | 根目录 | 入口脚本（`research_server.py` 等）与业务模块混杂，无法区分"可执行入口"与"可复用库" |
| S3 | 工程化 | 无 | 未提供包元数据/可安装能力（无 `[project]`），只能靠 cwd 运行 |
| S4 | 可移植性 | `browser_use/` | 第三方库以未锁定版本的 vendor 快照存在，且修改过 `__init__`（monkeypatch）；升级/审计困难 |
| S5 | 可测试性 | `client_server` | 当前环境 `fastapi/starlette` 冲突导致模块不可 import，只能 AST 校验契约 |
| S6 | 可观测 | 全局 | 需求假设的 Langfuse/OTel 链路实际不存在，无链路 ID 与 span 语义 |
| S7 | 注释 | 多文件 | 模块/函数已有 docstring，但缺少"为什么"的上下文注释（如兜底文案、流式尾包设计、PEP 563 限制） |
| S8 | 文档 | `README.md` | 仅有时序图与功能描述，缺少环境准备、启动、测试、契约与故障排查说明 |
| S9 | 配置 | `config.py` | 尚无统一的日志级别/超时配置（保持现状，避免行为变化） |

## 11. 已登记缺陷（本轮**不修复**，另立任务）

| 编号 | 位置 | 缺陷/风险 | 影响 |
|---|---|---|---|
| I1 | `read_link.py:64` | `urlopen` 无超时；未做 SSRF 防护（可访问内网/元数据地址） | 挂起、内网探测 |
| I2 | `read_link.py:22,36` | `head`/`meta` 共用单一 `ignore` 标记，嵌套标签会提前解除忽略（`<head><meta>` 后正文被采集） | 提纯结果偏差 |
| I3 | `client_server.py:21` | 服务绑定 `0.0.0.0` 且无鉴权；MCP 服务同样无鉴权 | 未授权访问 |
| I4 | `docker/Dockerfile.*` | `COPY .env .` 将密钥烘进镜像层；`Dockerfile.browser`/`.report` 引用不存在的 `browser_server.py`/`report_server.py`；未 COPY `config.py`/`prompts.py`/`research_service.py` | 构建失败、密钥泄露 |
| I5 | `docker-compose.yml:15,28` | 挂载/依赖不存在的脚本；服务名与实际入口不一致 | 容器无法启动 |
| I6 | `requirements.txt:13,19` | `tiktoken` 重复声明；缺 `requests`；`browser-use` 被注释但实际依赖 vendor | 安装结果不确定 |
| I7 | 环境 | `fastapi` 与 `starlette` 版本不匹配；`langchain_mcp_adapters` 与 `mcp` 的 `ElicitationFnT` 不兼容；未安装 `patchright`/`serpapi` | `client_server` 不可 import，MCP 客户端路径不可用 |
| I8 | `research_server.py:204` | `get_articles(query, max_results)` 的 `max_results` 无默认值，与其他工具风格不一致 | 调用方需显式传参 |
| I9 | `research_server.py:113` | `web_search` 对非 JSON 结果静默返回空串；解析失败时把原始结果拼进错误文案回传模型 | 信息丢失/上下文膨胀 |
| I10 | `research_server.py` `first_lines` | 空文本触发 `IndexError`（已作为既有行为锁定） | 工具调用异常 |
| I11 | `streamlit_app.py:32` | 用"首尾是 `{}`"猜测引用源 JSON，正文含行内 JSON 时可能误判 | 展示错乱 |
| I12 | `graph.py` | 5 节点流水线未被任何入口使用（死链路），且 `collect_data` 为模拟数据 | 维护成本/误导 |
| I13 | 全局 | 无 CI、无 pre-commit、无依赖锁定（requirements 未固定版本） | 质量门禁缺失 |
| I14 | 测试 | 无 MCP Memory Transport 集成用例、无语义评测集 | 集成风险 |

## 12. 本地环境限制（影响验证方式）

- `python3 -m pytest tests -q`：75 passed。
- 无 `.env` 时：`config/prompts/research_service/graph/research_server/read_link/search_api/translate_api/streamlit_app` 均可导入；`client_server` 因 I7 不可导入。
- 真实端到端需要：`.env`（模型端点 + API Key、`SERPAPI_KEY`/`TAVILY_API_KEY`）、可用的 MCP 服务、浏览器运行时（playwright/patchright）。
