# 代码导读

> 面向第一次接手项目的开发者：按"入口 → 编排 → 工具 → 能力 → 基础设施"的顺序阅读，
> 每个模块列出关键符号、调用方与修改注意事项。

## 1. 推荐阅读顺序

1. `README.md`：项目能力与启动方式；
2. `src/mcp_deep_researcher/research_service.py`：核心编排，理解流式协议；
3. `src/mcp_deep_researcher/research_server.py`：MCP 工具与返回格式；
4. `src/mcp_deep_researcher/client_server.py` / `streamlit_app.py`：两端接口；
5. `src/mcp_deep_researcher/config.py` / `prompts.py`：配置与提示词；
6. `tests/test_research_service.py` + `tests/test_mcp_protocol_memory.py`：可执行的行为说明。

## 2. 模块地图

### 2.1 `config.py` — 配置与模型工厂

| 符号 | 作用 | 调用方 |
|---|---|---|
| `load_env()` | 幂等加载 `.env`，不覆盖已有 env | `require_env` / `env_or_default` |
| `require_env(name)` | 必填 env，缺失抛 `KeyError(name)` | `model_settings`、`search_api` |
| `env_or_default(name, default)` | 可选 env | `client_server`、`streamlit_app` |
| `ModelSettings` | 不可变配置值对象 | `model_settings` |
| `build_chat_model(key)` | 懒加载 + `lru_cache` 的 ChatOpenAI | 三个入口模块 |
| `current_date_str()` | 当天日期（YYYY-MM-DD） | `research_service`、`graph` |

修改注意：

- 新增模型端点时只加常量，不要在模块导入阶段读取 env；
- `require_env` 必须保持 `os.environ[name]` 语义（异常类型与 args 都被测试锁定）。

### 2.2 `prompts.py` — 提示词模板

| 符号 | 作用 |
|---|---|
| `resolve_depth_instruction(depth)` | 深度指令，未知值回落 `medium` |
| `build_task_understanding_prompt` 等 5 个 | LangGraph 节点提示词 |
| `build_research_agent_prompt` / `build_source_report_prompt` | HTTP 链路取数/报告提示词 |
| `build_web_search_task` / `build_browse_url_task` | browser-use 任务描述 |
| `build_translate_prompt` | 翻译提示词 |

修改注意：

- 模板字符（含缩进、空行）被 `tests/test_prompt_fingerprints.py` 的 SHA-256 锁定；
- 改模板必须同步更新指纹，并在提交说明中写明动机；
- 不要在模板里插入由代码动态计算的业务逻辑。

### 2.3 `research_service.py` — 编排核心

| 符号 | 作用 |
|---|---|
| `extract_tool_output(messages)` | 仅拼接 `type == "tool"` 的非空内容 |
| `extract_source_urls(*texts)` | 按出现顺序抽 URL 去重 |
| `build_stream_metadata(sources)` | 生成 `\nENDOFTEXTSTREAM\n{...}` 尾包 |
| `build_error_payload(error)` | 生成 `{"error": ..., "sources": []}` |
| `stream_research(...)` | 异步生成器：取数 → 报告流 → 尾包/错误包 |

关键点：

- 依赖全部通过参数注入（model / mcp_client_factory / agent_factory / today），便于离线测试；
- 任何异常都在生成器内兜底，不向 HTTP 层抛出（保持 200 + 流内错误包）；
- `RESEARCH_RECURSION_LIMIT = 10` 是契约的一部分，不要随意调整。

### 2.4 `graph.py` — LangGraph 流水线

| 符号 | 作用 |
|---|---|
| `AgentState` | `messages` / `research_data` / `report` |
| `make_graph(llm=None, current_date=None)` | 编译五节点图 |

注意：当前未被任何入口调用；节点原地修改 state；`collect_data` 为模拟数据。

### 2.5 `client_server.py` — HTTP 入口

| 符号 | 作用 |
|---|---|
| `ResearchRequest` | `topic` / `depth='shallow'` / `format='markdown'` |
| `create_mcp_client()` | MultiServerMCPClient（SSE） |
| `create_agent(model, tools)` | `create_react_agent` |
| `research(request)` | 返回 `StreamingResponse(..., media_type="text/plain")` |
| `main()` | uvicorn 启动（`0.0.0.0:8080`） |

修改注意：路由契约由 `tests/test_client_server_contract.py` 用 AST 固化；
当前环境 `client_server` 可能因 fastapi/starlette 冲突不可导入。

### 2.6 `research_server.py` — MCP 工具

| 符号 | 作用 |
|---|---|
| `parse_search_results` / `format_search_results` | 搜索结果解析与格式化（纯函数） |
| `run_browser_task` / `create_browser_agent` | browser-use 任务执行 |
| `get_articles_content` / `Article` | Arxiv 检索与序列化 |
| `get_article_content_str` / `first_lines` | docling 解析与 tiktoken 截断 |
| `web_search` / `browse_url` / `get_articles` / `get_article_content` / `get_article_first_lines` / `search_by_api_tool` / `link_reader` / `translator` | 8 个 MCP 工具 |
| `main()` | SSE 服务启动（`:8000`） |

修改注意：

- 工具 `name` / 参数顺序 / 默认值 / `description` 都是契约；
- 不能加 `from __future__ import annotations`（FastMCP 注解解析限制）；
- 重依赖只在函数内导入，保持模块可导入。

### 2.7 `streamlit_app.py` — UI

| 符号 | 作用 |
|---|---|
| `parse_stream_line(line, current)` | 纯函数：解析正文/尾包 |
| `query_research_api(topic, depth, format)` | 发起流式 POST |
| `save_report` / `load_reports` / `load_report` | 报告落盘与读取 |
| `main()` | 页面渲染与事件循环 |

### 2.8 `read_link.py` / `search_api.py` / `translate_api.py`

| 模块 | 关键符号 | 说明 |
|---|---|---|
| `read_link` | `extract_plain_text` / `read_link` | HTML 提纯，错误串前缀固定 |
| `search_api` | `build_tavily_payload` / `search_by_tavily` / `search_by_serpapi` | 请求体字段属于外部约定 |
| `translate_api` | `get_translate_model` / `translate_text` | 模型懒加载，返回 `strip()` 文本 |

## 3. 关键调用关系

```text
Streamlit
  └─ query_research_api
       └─ HTTP /research
            └─ client_server.research
                 └─ stream_research
                      ├─ mcp_client_factory → MCP 工具
                      ├─ agent_factory → create_react_agent
                      ├─ build_research_agent_prompt → resolve_depth_instruction
                      ├─ extract_tool_output
                      ├─ build_source_report_prompt
                      ├─ model.astream
                      ├─ extract_source_urls
                      └─ build_stream_metadata / build_error_payload
```

## 4. 常见修改路径

| 需求 | 改动位置 | 必做验证 |
|---|---|---|
| 新增 MCP 工具 | `research_server.py` | 工具集成测试 + Memory 协议测试 + 文档工具表 |
| 调整报告结构 | `prompts.py`（需明确指令） | 更新指纹 + 语义评测 |
| 新增模型端点 | `.env` + `config.py` 常量 | `test_config.py` |
| 修改流式协议 | **不建议**；如必须，需评审 | `test_research_service.py` 尾包断言 + UI 解析 |
| 接入 Trace | 新模块 + 入口初始化 | `test_observability.py` 的 xfail 转正 |
| 修复 SSRF/超时/脱敏 | `read_link.py` 等 | `test_security_ssrf.py` / `test_security_leakage.py` 的 xfail 转正 |
| 修复 Docker | `docker/` + compose | 先对齐入口路径与 `.env` 注入方式 |

## 5. 注释规范（本仓库约定）

1. 模块 docstring：职责、边界、契约、已知限制；
2. 公共函数：说明入参/返回/异常/副作用，纯函数显式标注"无 IO"；
3. 关键分支：解释"为什么"（兜底原因、兼容原因、常量来源）；
4. 提示词字符串内禁止插入注释或改动空格；
5. 测试用 `@case` 写四段式 docstring（目的/输入/预期/判定）；
6. `tests/test_docstrings.py` 会扫描业务包，缺少 docstring 直接失败。

## 6. 测试与代码的对应关系

| 想了解的行为 | 建议先读 |
|---|---|
| 流式协议细节 | `tests/test_research_service.py`、`tests/test_e2e_offline.py` |
| 工具返回格式与错误前缀 | `tests/test_research_server.py`、`tests/test_tools_integration.py` |
| MCP 协议行为 | `tests/test_mcp_protocol_memory.py` |
| ReAct 调用顺序 | `tests/test_agent_flow.py` |
| 安全边界现状 | `tests/test_security_*.py`（含 xfail 说明） |
| 提示词是否被改动 | `tests/test_prompt_fingerprints.py` |
