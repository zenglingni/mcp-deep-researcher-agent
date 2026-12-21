# 开发与测试指南

> 命令均在仓库根目录执行（`/Users/zengzini/agent/mcp-deep-researcher-agent`）。

## 1. 环境要求

- Python ≥ 3.11（当前开发环境 3.12）
- 可访问模型网关（OpenAI 兼容）与 Tavily / SerpAPI
- 使用 `web_search` / `browse_url` 时需要浏览器运行时（playwright / patchright）
- 解析 PDF 需要 docling 及其模型文件

## 2. 安装依赖

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # 运行时依赖
pip install -r requirements-dev.txt      # 测试依赖（含 pytest / pytest-asyncio / pytest-cov）
```

可选：以可编辑包方式安装（获得 `mcp_deep_researcher` 导入能力）

```bash
pip install -e .
```

## 3. 配置 `.env`

```bash
cp .env.example .env
```

| 变量 | 必填 | 用途 |
|---|---|---|
| `OPENAI_API_KEY` | 是 | 模型网关密钥 |
| `OPENAI_BASE_URL` | 是 | 模型网关地址（OpenAI 兼容） |
| `DeepSeek_R1_0528` | 是 | HTTP 服务 / LangGraph 使用的模型端点 |
| `Doubao_Seed_16` | 是 | browser-use 代理使用的多模态模型端点 |
| `Doubao_Seed_16_Flash` | 是 | 翻译模型端点 |
| `TAVILY_API_KEY` | 使用 `search_by_api` 时必填 | Tavily 搜索密钥 |
| `SERPAPI_KEY` | 使用 SerpAPI 时必填 | SerpAPI 密钥 |
| `BROWSER_SERVER_URL` | 否 | MCP SSE 地址，默认 `http://localhost:8000/sse` |
| `API_URL` | 否 | Streamlit 访问的 HTTP 服务地址，默认 `http://localhost:8080` |

约定：**变量名即"模型端点"配置键**，模型 ID 不写进代码；`.env` 已被 `.gitignore` 忽略。

## 4. 启动服务

```bash
sh run_research_server.sh   # MCP SSE 服务，:8000
sh run_client.sh            # FastAPI，:8080
sh run_app.sh               # Streamlit，:8501
# 或一键
sh run_all.sh
```

根目录的 `research_server.py` / `client_server.py` / `streamlit_app.py` 只是**入口 shim**：
注入 `src` 到 `sys.path` 后调用包内 `main()`，因此原有命令与 `run_*.sh` 无需修改。

等价的模块方式（可选）：

```bash
PYTHONPATH=src python -m mcp_deep_researcher.research_server
PYTHONPATH=src python -m mcp_deep_researcher.client_server
PYTHONPATH=src streamlit run src/mcp_deep_researcher/streamlit_app.py
```

停止服务：

```bash
sh kill_all.sh
```

## 5. 运行测试

```bash
# 全量（离线、无需 .env、无网络）
python -m pytest tests -q

# 覆盖率
python -m pytest tests -q --cov=mcp_deep_researcher --cov-report=term-missing

# 只跑契约/指纹守卫
python -m pytest tests/test_client_server_contract.py tests/test_prompt_fingerprints.py tests/test_package_layout.py -q
```

说明：

- `pyproject.toml` 已配置 `pythonpath = ["src"]`，无需手动设置 `PYTHONPATH`。
- 测试全部使用确定性替身，不依赖真实 LLM / MCP / 网络。
- `client_server.py` 在存在 `fastapi/starlette` 版本冲突的环境里无法导入，此时由
  `tests/test_client_server_contract.py` 做 AST 契约校验；修复依赖后应补充真实导入用例。

## 6. 离线替身用法

`tests/fakes.py` 提供 `FakeChatModel`、`FakeMCPClient`、`FakeAgent`、`FakeMessage`。
手工验证编排逻辑（不发网络请求）：

```python
import asyncio
from mcp_deep_researcher.research_service import stream_research
from tests.fakes import FakeAgent, FakeChatModel, FakeMCPClient, FakeMessage

async def demo():
    model = FakeChatModel(stream_chunks=["# 报告", " 正文"])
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

替换入口：模型 → `config.build_chat_model`；MCP 客户端 → `client_server.create_mcp_client`；
代理 → `client_server.create_agent`；browser 代理 → `research_server.create_browser_agent`；
docling → `research_server.get_article_content_str`。测试中通过 `monkeypatch` 替换即可。

## 7. 提示词维护

- 全部模板位于 `src/mcp_deep_researcher/prompts.py`。
- `tests/test_prompt_fingerprints.py` 对 10 个模板做 SHA-256 校验。
- 调整提示词必须：① 获得明确优化指令；② 修改模板；③ 更新指纹基线；④ 在提交说明中注明。

## 8. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `KeyError: 'DeepSeek_R1_0528'` | 未配置模型端点环境变量 | 检查 `.env` 键名与值 |
| `ImportError: cannot import name 'body_limit'` | `fastapi` 与 `starlette` 版本不匹配（既有环境问题） | 对齐版本后重启；临时用契约测试验证 |
| `cannot import name 'ElicitationFnT'` | `langchain_mcp_adapters` 与 `mcp` 版本不兼容 | 对齐 `mcp` 版本 |
| `No module named 'patchright'` | browser-use 运行时缺失 | `pip install patchright` 并安装浏览器 |
| `No module named 'serpapi'` | 可选依赖缺失 | `pip install serpapi`（仅 SerpAPI 路径需要） |
| Streamlit 页面上报连接失败 | `API_URL` 不可达 | 确认 FastAPI 已启动、端口一致 |
| 测试找不到包 | 未在仓库根目录执行 | 回到根目录再跑 `pytest` |

## 9. 已知限制

- Docker/Compose 当前不可用（引用不存在的脚本、`.env` 入镜像），见 [01-current-state.md](01-current-state.md) §11。
- 未接入 Langfuse/OpenTelemetry，无分布式链路。
- 无 CI / pre-commit / 依赖锁定。
