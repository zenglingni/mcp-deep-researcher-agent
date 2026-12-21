# 架构说明

> 适用代码版本：`src/mcp_deep_researcher/` 包化之后。本文描述"代码现在如何工作"，
> 契约与历史缺陷见 [01-current-state.md](01-current-state.md)。

## 1. 设计目标与约束

| 目标 | 落地方式 |
|---|---|
| 对外契约不变 | HTTP 路由/字段/流式尾包、8 个 MCP 工具 schema、提示词指纹全部锁定 |
| 行为等价 | 只做结构性调整；所有已知 bug 只登记不修复 |
| 可测试性 | LLM / MCP / Agent / 日期全部可注入；`tests/fakes.py` 提供替身 |
| 无导入副作用 | 模块导入不读 env、不建连接、不加载浏览器栈；首次调用才初始化 |
| 可观测不中断 | 保留原 logging 调用点与级别（stderr），未新增/删除埋点 |
| 提示词即配置 | 所有模板集中在 `prompts.py`，由 SHA-256 指纹守护 |

## 2. 分层视图

```text
┌─────────────────────────────────────────────────────────────┐
│ 展示层      Streamlit UI（streamlit_app.py）                  │
│             - 表单、进度、报告渲染、历史报告列表              │
├─────────────────────────────────────────────────────────────┤
│ 接口层      FastAPI（client_server.py）                       │
│             - POST /research，流式响应，依赖装配              │
├─────────────────────────────────────────────────────────────┤
│ 编排层      research_service.stream_research                  │
│             - ReAct 取数 → 报告生成 → 引用源 → 尾包/错误包    │
│             graph.py（LangGraph 五节点，未接线）              │
├─────────────────────────────────────────────────────────────┤
│ 工具层      FastMCP（research_server.py）                     │
│             - 8 个工具 + 纯函数解析/格式化                    │
├─────────────────────────────────────────────────────────────┤
│ 能力层      read_link / search_api / translate_api            │
│             - HTTP、搜索 API、LLM 翻译                        │
├─────────────────────────────────────────────────────────────┤
│ 基础设施    config（env/模型工厂/日期）、prompts、logging      │
└─────────────────────────────────────────────────────────────┘
```

## 3. 模块清单

| 模块 | 职责 | 主要输入 | 主要输出 | 副作用 | 离线可测 |
|---|---|---|---|---|---|
| `config` | env 读取、模型工厂、日期 | 环境变量名 | ChatOpenAI、日期串 | 读取 `.env`（懒） | 是 |
| `prompts` | 10 个提示词模板 | 业务参数 | 提示词字符串 | 无 | 是（指纹） |
| `research_service` | 取数与报告流式编排 | topic/depth/format + 注入依赖 | 文本块 + 尾包 | 依赖注入的 IO | 是 |
| `graph` | LangGraph 五节点流水线 | messages | 最终 state | LLM 调用 | 是（替身） |
| `client_server` | HTTP 接口 | HTTP JSON | `text/plain` 流 | 网络/LLM/MCP | 部分（环境） |
| `research_server` | MCP 工具服务 | MCP 调用 | 文本结果 | 浏览器/网络/LLM | 工具级 |
| `streamlit_app` | UI 与流式解析 | 用户输入、HTTP 流 | 页面 | HTTP | 纯函数可 |
| `read_link` | HTML → 文本 | URL | 文本/错误串 | urllib | 是（替身） |
| `search_api` | Tavily/SerpAPI | query | 原始响应 | requests | 是（替身） |
| `translate_api` | 翻译 | text/lang | 文本 | LLM | 是（替身） |

## 4. 依赖关系

```text
prompts（仅标准库）
config
  ▲
  ├── research_service ──► prompts
  ├── graph ─────────────► prompts
  ├── read_link
  ├── search_api
  ├── translate_api ─────► prompts
  ├── research_server ───► prompts / read_link / search_api / translate_api
  ├── client_server ─────► research_service
  └── streamlit_app
```

- 全部为包内相对导入，依赖方向单向，无循环依赖。
- 重依赖（`browser_use`、`docling`、`serpapi`、`langchain_mcp_adapters`）均在函数内导入，
  `python -c "import mcp_deep_researcher.research_server"` 不会加载浏览器栈。

## 5. 启动方式

| 进程 | 命令 | 端口 | 实现 |
|---|---|---|---|
| MCP 服务 | `python research_server.py` | 8000（SSE） | 包内 `research_server.main()` |
| HTTP 服务 | `python client_server.py` | 8080 | 包内 `client_server.main()` |
| UI | `streamlit run streamlit_app.py` | 8501 | 包内 `streamlit_app.main()` |

根级脚本只做两件事：把 `src` 加入 `sys.path`、调用 `main()`。
`browser_use/` 仍位于仓库根，入口脚本运行时仓库根天然在 `sys.path` 中。

## 6. HTTP 研究链路（逐步）

```text
UI → POST /research {topic, depth, format}
  → client_server.research
      model = get_research_model()                  # 懒加载 + 缓存
      return StreamingResponse(stream_research(...))
  → research_service.stream_research
      1. mcp_client = mcp_client_factory(); tools = await get_tools()
      2. agent = agent_factory(model, tools)
      3. research_prompt = build_research_agent_prompt(...)
         └─ resolve_depth_instruction(depth)：未知值回落 medium
      4. agent.ainvoke({"messages": research_prompt}, {"recursion_limit": 10})
      5. gathered = 拼接 type == "tool" 的消息（空则固定兜底文案）
      6. report_prompt = build_source_report_prompt(gathered, topic, depth, format)
      7. async for chunk in model.astream(report_prompt):
             yield chunk.content；同时累积全文
      8. sources = 从 gathered + 全文按出现顺序抽 URL 去重
      9. yield "\nENDOFTEXTSTREAM\n" + {"report_complete": true, "sources": [...]}
      except Exception:
             yield '{"error": "<str(e)>", "sources": []}'
```

### 6.1 流式协议（字节级）

```text
<正文块 1><正文块 2>...<正文块 N>
\nENDOFTEXTSTREAM\n
{"report_complete": true, "sources": [{"url": "https://..."}]}
```

- 客户端以 `ENDOFTEXTSTREAM` 为分隔符切分正文与元数据；
- 错误包是**单条 JSON**，不含标记，也不含正文；
- HTTP 状态始终 200（下游靠 payload 判错），与重构前一致。

## 7. MCP 工具服务

### 7.1 工具契约

| 工具 | 参数（默认值） | 返回 | 主要失败语义 |
|---|---|---|---|
| `web_search` | `query: str`, `num_results: int = 5` | `Title/URL/Source/Content...`，`\n\n---\n\n` 分隔 | 解析失败返回 `Error parsing search results: ...Raw result: ...` |
| `browse_url` | `url: str` | 页面正文 | Agent 异常上抛 |
| `search_arxiv` | `query: str`, `max_results: int` | 论文概要，`\n\n-------\n\n` 分隔 | SDK 异常上抛；无 PDF 的结果被过滤 |
| `extract_article_content` | `article_url: str` | PDF 全文 | docling 异常上抛 |
| `get_article_preview` | `article_url: str`, `chunk_size: int = 1000` | 首页预览 | 空文本触发 `IndexError`（既有行为） |
| `search_by_api` | `q: str` | Tavily 原始响应 | 缺 Key → `KeyError` |
| `LinkReader` | `url: str` | 纯文本（≤10000 字符） | `Error reading URL:` / `Unexpected error:` |
| `Translator` | `text: str`, `lang: str = 'zh'` | 翻译文本 | 缺 env → `KeyError` |

### 7.2 协议与注册

- 传输：SSE（`mcp.run_sse_async()`），端口 8000；未启用 stdio。
- 工具通过 `@mcp.tool(name=..., description=...)` 注册，**同名参数默认值即 schema 契约**。
- `research_server.py` 禁止 `from __future__ import annotations`，否则参数注解变字符串，
  FastMCP 注册时 `issubclass` 失败。
- 工具内部异常由 FastMCP 转为 `isError=True` 的协议响应；工具级兜底（如 `read_link`）仍返回字符串。

## 8. LangGraph 流水线（未接线）

```text
START → understand_task → collect_data → analyze_data → generate_report → translate_report → END
```

- state：`messages` / `research_data` / `report`；
- 节点原地修改并返回 state，保持 LangGraph 合并语义；
- `collect_data` 使用固定模拟条目，不调用真实工具；
- 当前无入口调用该图，测试仅验证节点顺序与 state 结构。

## 9. 配置与懒加载

| 机制 | 说明 |
|---|---|
| `load_env()` | 幂等加载 `.env`，不覆盖已有环境变量 |
| `require_env(name)` | 缺失时抛 `KeyError(name)`，与原实现一致 |
| `build_chat_model(key)` | `lru_cache` 复用实例，首次调用才读取 env |
| 模型端点变量 | `DeepSeek_R1_0528` / `Doubao_Seed_16` / `Doubao_Seed_16_Flash` |
| 日期注入 | `stream_research(today=...)`、`make_graph(current_date=...)`，测试固定日期 |

## 10. 错误语义矩阵

| 场景 | 表现 |
|---|---|
| 缺少模型 env | 首次调用模型时 `KeyError('NAME')` |
| MCP 连接/工具异常 | 流内 `{"error": "...", "sources": []}` |
| 搜索结果非 JSON | `Error parsing search results: ...` |
| URL 读取失败 | `Error reading URL: ...` |
| URL 其他异常 | `Unexpected error: ...` |
| 空文本预览 | `IndexError`（既有行为，测试锁定） |
| 未知 depth | 回落 `medium` |
| 非法 HTTP 请求体 | FastAPI/Pydantic 422（依赖修复后可测） |

## 11. 安全与可观测现状

- **无鉴权**：FastAPI 与 MCP 均监听 `0.0.0.0`，属于已登记风险。
- **无 SSRF 防护 / 无超时**：`read_link` 直接 `urlopen`，属已登记缺陷。
- **日志**：标准库 `logging` 输出 stderr；INFO 记录工具调用，DEBUG 记录提示词与原文。
- **脱敏**：当前未实现 URL query / 错误文本脱敏，已用 xfail 用例登记。
- **Trace**：未接入 OpenTelemetry/Langfuse，无 Trace/Span/链路 ID。

## 12. 扩展点

| 需求 | 修改位置 | 注意事项 |
|---|---|---|
| 新增 MCP 工具 | `research_server.py` | 保持 name/参数/description 稳定；补协议与工具集成测试 |
| 新增提示词 | `prompts.py` | 同步更新指纹测试；禁止改已有模板字符 |
| 更换模型 | `.env` 的模型端点变量 | 不改代码；确认网关兼容 ChatOpenAI |
| 替换 UI | `streamlit_app.py` | 保持 `parse_stream_line` 协议解析 |
| 接入可观测 | 新增独立模块，在入口初始化 | 需评估采样、脱敏与无 collector 时的降级 |
| 上线部署 | `docker/`、`docker-compose.yml` | 当前配置失效，需先修复 I4/I5 |

## 13. 模块与测试映射

| 模块 | 主要测试文件 |
|---|---|
| `config` / `prompts` / `graph` | `test_config.py` / `test_prompts.py` / `test_prompt_fingerprints.py` / `test_graph.py` |
| `research_service` | `test_research_service.py`、`test_e2e_offline.py` |
| `research_server` | `test_research_server.py`、`test_tools_integration.py`、`test_mcp_protocol_memory.py` |
| `read_link` / `search_api` / `translate_api` | 对应单元测试 + `test_tools_integration.py` |
| `client_server` | `test_client_server_contract.py`（AST）、`test_e2e_offline.py`（依赖可用时） |
| `streamlit_app` | `test_streamlit_app.py` |
| 安全/可观测/幻觉 | `test_security_*.py`、`test_observability.py`、`test_semantic_guards.py` |
