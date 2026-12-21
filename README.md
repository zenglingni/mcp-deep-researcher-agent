# iResearcher — MCP 深度研究智能体

基于 **MCP（Model Context Protocol）+ ReAct + LangGraph** 的深度研究报告生成应用：
Streamlit 前端输入主题，后端通过 MCP 工具完成网页检索、网页正文读取、Arxiv 论文检索、
PDF 解析、翻译，最终流式输出带引用来源的研究报告。

## 架构

```text
Streamlit (:8501) ──HTTP──▶ FastAPI (:8080) ──MCP SSE──▶ FastMCP (:8000)
                                 │                        ├─ web_search / browse_url
                                 │                        ├─ search_arxiv / PDF 解析
                                 └─ research_service      ├─ search_by_api (Tavily)
                                    (取数 + 报告流式编排)   ├─ LinkReader
                                                             └─ Translator
```

- 业务代码：`src/mcp_deep_researcher/`
- 测试代码：`tests/`（全部离线、确定性，替身见 `tests/fakes.py`）
- 入口脚本：根目录 3 个 shim，保持原有 `run_*.sh` 命令不变

详细设计见 [docs/architecture.md](docs/architecture.md)。

## 快速开始

```bash
# 1. 依赖
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt

# 2. 配置
cp .env.example .env   # 填写 OPENAI_API_KEY / OPENAI_BASE_URL / 各模型端点 / 搜索密钥

# 3. 启动（三个终端或一键）
sh run_research_server.sh   # MCP SSE :8000
sh run_client.sh            # FastAPI  :8080
sh run_app.sh               # Streamlit:8501
# 或
sh run_all.sh
```

停止：`sh kill_all.sh`。变量说明与排障见 [docs/development.md](docs/development.md)。

## 测试

```bash
python -m pytest tests -q
python -m pytest tests -q --cov=mcp_deep_researcher --cov-report=term-missing
```

- 提示词、MCP 工具 schema、HTTP 路由与流式尾包均有契约/指纹守卫。
- 无需 `.env`、无需网络即可跑完全部用例。

## 目录结构

```text
├── src/mcp_deep_researcher/   # 业务代码（config/prompts/service/graph/servers/...）
├── tests/                     # 单元 + 契约 + 离线集成（fakes）
├── examples/browser_demo.py   # browser-use 示例
├── docs/                      # 现状、方案、架构、开发指南、重构报告
├── research_server.py         # 入口 shim（MCP 服务）
├── client_server.py           # 入口 shim（FastAPI）
├── streamlit_app.py           # 入口 shim（Streamlit）
├── browser_use/               # 第三方 vendor 快照（勿改）
├── run_*.sh / kill_all.sh
└── requirements*.txt / pyproject.toml
```

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/01-current-state.md](docs/01-current-state.md) | 重构前基线、契约清单、已登记缺陷 |
| [docs/02-refactor-plan.md](docs/02-refactor-plan.md) | 重构方案与风险/回归矩阵 |
| [docs/architecture.md](docs/architecture.md) | 模块职责、依赖图、执行链路、契约 |
| [docs/development.md](docs/development.md) | 环境、配置、启动、测试、替身、排障 |
| [docs/03-test-strategy.md](docs/03-test-strategy.md) | 6 层测试策略、用例设计表、CI 门禁建议 |
| [docs/04-test-report.md](docs/04-test-report.md) | 分层执行结果、xFAIL 风险、幻觉/安全风险、flaky 清单 |
| [docs/refactor-report.md](docs/refactor-report.md) | 变更清单、测试结果、回归步骤 |

## 对外契约（不要随意改动）

- `POST /research`：`topic` / `depth`（默认 `shallow`）/ `format`（默认 `markdown`），响应 `text/plain` 流。
- 流式尾包：`\nENDOFTEXTSTREAM\n{"report_complete": true, "sources": [...]}`；异常流：`{"error": ..., "sources": []}`。
- MCP 8 个工具的名称、参数、默认值与描述。
- 提示词模板由 `tests/test_prompt_fingerprints.py` 做 SHA-256 锁定。

## 已知问题

见 [docs/01-current-state.md](docs/01-current-state.md) §11，例如：`read_link` 无超时/SSRF 防护、
Docker 配置失效、`fastapi/starlette` 与 `mcp` 版本冲突、`graph.py` 未接线、未接入 Langfuse/OTel。
本轮结构重构**未修复**这些缺陷，仅登记。
