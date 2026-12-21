# 开发与测试指南

> 所有命令在仓库根目录执行。默认 shell：bash/zsh；Windows 请自行替换路径分隔符。

## 1. 环境准备

| 项 | 要求 | 检查命令 |
|---|---|---|
| Python | ≥ 3.11（开发环境 3.12） | `python --version` |
| pip | ≥ 23 | `pip --version` |
| 浏览器运行时 | browser-use 需要 playwright/patchright | `python -c "import patchright"` |
| PDF 解析 | docling 及其模型文件 | `python -c "import docling"` |
| 网络 | 模型网关、Tavily/SerpAPI | 视使用场景 |

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
# 可选：以可编辑包安装
pip install -e .
```

## 2. 配置

```bash
cp .env.example .env
```

| 变量 | 必填 | 说明 |
|---|---|---|
| `OPENAI_API_KEY` | 是 | 模型网关密钥 |
| `OPENAI_BASE_URL` | 是 | OpenAI 兼容网关地址 |
| `DeepSeek_R1_0528` | 是 | HTTP/LangGraph 模型端点 |
| `Doubao_Seed_16` | 是 | browser-use 多模态模型端点 |
| `Doubao_Seed_16_Flash` | 是 | 翻译模型端点 |
| `TAVILY_API_KEY` | 条件 | 使用 `search_by_api` 时 |
| `SERPAPI_KEY` | 条件 | 使用 SerpAPI 时 |
| `BROWSER_SERVER_URL` | 否 | MCP SSE 地址，默认 `http://localhost:8000/sse` |
| `API_URL` | 否 | UI 访问的后端地址，默认 `http://localhost:8080` |

注意：

- 变量名就是"模型端点配置键"，值由 `.env` 注入，代码中不出现模型 ID。
- `.env` 已被 `.gitignore` 忽略；禁止把密钥写入镜像、日志或测试用例。
- 配置读取是懒加载：没有 `.env` 时模块仍可导入，首次调用模型才报 `KeyError`。

## 3. 启动与停止

```bash
sh run_research_server.sh   # MCP SSE :8000
sh run_client.sh            # FastAPI  :8080
sh run_app.sh               # Streamlit:8501
sh run_all.sh               # 一键启动
sh kill_all.sh              # 停止全部
```

等价模块方式：

```bash
PYTHONPATH=src python -m mcp_deep_researcher.research_server
PYTHONPATH=src python -m mcp_deep_researcher.client_server
PYTHONPATH=src streamlit run src/mcp_deep_researcher/streamlit_app.py
```

冒烟检查：

```bash
curl -N -X POST http://localhost:8080/research \
  -H 'Content-Type: application/json' \
  -d '{"topic":"MCP 是什么","depth":"shallow","format":"markdown"}'
```

预期：正文流式输出，最后一行是 `ENDOFTEXTSTREAM` + JSON。

## 4. 测试

### 4.1 全量

```bash
python -m pytest tests -o addopts=""
```

- 全部离线：不需要 `.env`、不访问网络；
- 覆盖率：`--cov=mcp_deep_researcher --cov-report=term-missing`；
- 当前基线见 [04-test-report.md](04-test-report.md)。

### 4.2 分层

```bash
python -m pytest tests -m layer_unit        # 纯函数/提示词/解析
python -m pytest tests -m layer_tool        # 8 工具 + MCP 协议
python -m pytest tests -m layer_agent       # ReAct 流程/日志契约
python -m pytest tests -m layer_semantic    # 引用白名单守卫
python -m pytest tests -m layer_e2e         # 离线闭环 + HTTP
python -m pytest tests -m layer_security    # 注入/SSRF/泄露
```

### 4.3 CI 口径

```bash
python -m pytest tests -m "not semantic" --strict-markers \
  --cov=mcp_deep_researcher --cov-report=term-missing --cov-fail-under=75
```

## 5. 替身与依赖注入

`tests/fakes.py` 提供：

| 替身 | 用途 |
|---|---|
| `FakeChatModel` | 同步 `invoke` + 异步 `astream`，用于报告流/图节点 |
| `FakeToolCallingModel` | 脚本化 `tool_calls`，用于真实 `create_react_agent` |
| `FakeMCPClient` | 返回预置工具列表 |
| `FakeAgent` | 记录 `ainvoke(payload, config)` 并返回固定结果 |
| `FakeMessage` | 带 `type` 的消息对象（tool/ai） |

手工跑一次编排：

```python
import asyncio
from mcp_deep_researcher.research_service import stream_research
from tests.fakes import FakeAgent, FakeChatModel, FakeMCPClient, FakeMessage

async def demo():
    model = FakeChatModel(stream_chunks=["# 报告", "\n正文"])
    agent = FakeAgent({"messages": [FakeMessage("tool", "https://example.com")]})
    chunks = [
        c async for c in stream_research(
            topic="MCP",
            depth="deep",
            output_format="markdown",
            model=model,
            mcp_client_factory=lambda: FakeMCPClient(["web_search"]),
            agent_factory=lambda m, tools: agent,
            today="2026-01-01",
        )
    ]
    print(chunks)

asyncio.run(demo())
```

可替换的注入点：

| 注入点 | 默认实现 | 替换方式 |
|---|---|---|
| `client_server.get_research_model` | `config.build_chat_model` | monkeypatch |
| `client_server.create_mcp_client` | `MultiServerMCPClient` | monkeypatch |
| `client_server.create_agent` | `langgraph.prebuilt.create_react_agent` | monkeypatch |
| `research_server.create_browser_agent` | browser-use Agent | monkeypatch |
| `research_server.get_article_content_str` | docling | monkeypatch |
| `research_service` 的 `model/mcp_client_factory/agent_factory/today` | — | 直接传参 |

## 6. 新增/修改功能

### 6.1 新增 MCP 工具

1. 在 `research_server.py` 用 `@mcp.tool(name=..., description=...)` 注册；
2. 参数必须写完整类型注解与默认值（默认值就是 schema 契约）；
3. 不要在模块顶部引入重依赖，放在函数内导入；
4. 补三类测试：工具集成（入参/异常/超时/脱敏）、MCP Memory 协议、契约快照；
5. 更新 [architecture.md](architecture.md) 工具表。

### 6.2 修改提示词

1. 只有收到明确优化指令才允许修改 `prompts.py`；
2. 修改后同步更新 `tests/test_prompt_fingerprints.py` 的 SHA-256；
3. 在提交说明中写清改动动机与影响面。

### 6.3 更换模型

只改 `.env` 中的模型端点变量；若网关不兼容 OpenAI 协议，需要改 `config.build_chat_model`，
并补一条契约测试。

## 7. 调试

| 手段 | 用法 |
|---|---|
| 日志 | `logging` 默认 INFO；需要提示词/原文时把级别调到 DEBUG |
| 固定日期 | 传 `today="2026-01-01"`，避免指纹/断言随日期变化 |
| 跳过真实模型 | 用 `FakeChatModel` / `FakeToolCallingModel` |
| 协议调试 | MCP Memory Transport：`create_connected_server_and_client_session(mcp._mcp_server)` |
| 契约调试 | `pytest tests/test_client_server_contract.py -q`（AST，无需导入 FastAPI） |

## 8. 排障矩阵

| 现象 | 原因 | 处理 |
|---|---|---|
| `KeyError: 'DeepSeek_R1_0528'` | 未配置模型端点 | 检查 `.env` 键名与值 |
| `cannot import name 'body_limit' from 'starlette.middleware'` | fastapi/starlette 版本不匹配 | 对齐版本；临时用契约测试 |
| `cannot import name 'ElicitationFnT'` | `langchain_mcp_adapters` 与 `mcp` 不兼容 | 对齐 `mcp` 版本 |
| `No module named 'patchright'` | 浏览器运行时缺失 | `pip install patchright` 并安装浏览器 |
| `No module named 'serpapi'` | 可选依赖缺失 | `pip install serpapi` |
| UI 请求失败 | `API_URL` 不可达/端口不一致 | 检查 FastAPI 是否启动 |
| 测试提示找不到 `mcp_deep_researcher` | 不在仓库根执行 / 未装包 | 回根目录；或 `pip install -e .` |
| MCP 工具调用超时 | 无显式超时配置（已登记） | 先检查浏览器/网络；超时治理需单独立项 |

## 9. 代码规范

- 业务代码只放 `src/mcp_deep_researcher/`，测试只放 `tests/`；
- 每个模块/类/函数必须有 docstring（`tests/test_docstrings.py` 强制）；
- 新增测试用 `tests/meta.py` 的 `@case` 标注 layer/tag/risk 与四段式 docstring；
- 禁止硬编码密钥、模型 ID、端口魔法值（端口在模块常量中集中定义）；
- 日志使用 `logging`，禁止 `print` 到 stdout（MCP 场景会污染协议）；
- 外部输入只在系统边界校验；不要为内部不可能场景添加兜底。

## 10. CI

`.github/workflows/quality.yml`：

| Job | 触发 | 内容 | 阻断 |
|---|---|---|---|
| `deterministic` | PR / push / 手动 | 全量确定性用例 + 覆盖率 ≥ 75% | 是 |
| `semantic` | 夜间 / 手动 | DeepEval + promptfoo 指标并上传报告 | 否 |

语义评测运行条件见 [eval/README.md](../eval/README.md)。
