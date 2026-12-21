# 全链路结构重构方案（待确认）

> 本方案只调整**代码结构、可测试性组织、注释与文档**，不改变任何业务行为、提示词、协议与安全逻辑。
> 上一轮已完成"依赖注入 / 纯函数抽离 / 提示词集中 / 75 个离线测试"；本轮聚焦剩余的结构性问题：`src` 包化、入口兼容、注释补全、工程化与文档。

## 1. 目标与非目标

### 1.1 目标

1. 业务代码统一收敛到 `src/mcp_deep_researcher/` 包，测试统一在 `tests/`，入口与库代码分离。
2. 消除平铺布局的顶层命名空间污染，建立可安装、可引用的包边界。
3. 补全模块/类/函数/关键分支注释，保持提示词字符串**一个字节都不改**。
4. 保持既有 75 个测试全绿，并新增"布局/契约/提示词指纹"守卫用例。
5. 交付可落地的文档：现状、架构、开发与测试指南、重构报告。

### 1.2 非目标（本轮明确不做）

- 不修改任何提示词、工具选择策略、ReAct 步数、流式协议、错误文案。
- 不修复 `docs/01-current-state.md` §11 中登记的 I1–I14（含 SSRF、超时、Docker、依赖冲突）。
- 不新增 Langfuse/OTel 依赖与埋点（当前不存在，新增属于行为/依赖变更）。
- 不调整 MCP 传输方式（仍为 SSE）、不改端口、不改环境变量名。
- 不改 `browser_use/` vendor 内容与位置。

## 2. 五条核心原则的落地方式

| 原则 | 具体措施 | 验证手段 |
|---|---|---|
| 契约不变 | 移动文件 + 改导入，不改函数签名/默认值/返回；HTTP 与 MCP 契约测试继续固化 | `test_client_server_contract.py`、`test_research_server.py` 工具 schema 快照 |
| 行为等价 | 逐字符提示词指纹、流式尾包精确断言、异常文案断言 | 新增 `test_prompt_fingerprints.py`（SHA-256 指纹） |
| 可测试性 | 保持 DI 接缝（model/MCP 工厂/agent 工厂/date）；新增 Memory 替身扩展点 | `tests/fakes.py`；离线 `stream_research` 集成用例 |
| 可观测不中断 | 保留现有 `logging` 调用点、级别、字段、stderr 输出；不新增/删除埋点 | 日志断言 + 代码审查清单 |
| 提示词即配置 | `prompts.py` 整体移动不改内容；指纹测试防漂移 | 指纹用例 + 人工 diff |

## 3. 目标目录结构

```text
.
├── src/
│   └── mcp_deep_researcher/
│       ├── __init__.py            # 包元信息与公共导出（不触发 IO）
│       ├── config.py              # 环境变量、模型工厂、日期
│       ├── prompts.py             # 提示词模板（内容冻结）
│       ├── research_service.py    # ReAct 取数 + 报告流编排（纯逻辑 + DI）
│       ├── graph.py               # LangGraph 5 节点流水线（保持未接线）
│       ├── client_server.py       # FastAPI 应用与入口 main()
│       ├── research_server.py     # FastMCP 工具与入口 main()
│       ├── streamlit_app.py       # Streamlit UI 与入口 main()
│       ├── read_link.py           # HTML → 文本
│       ├── search_api.py          # Tavily / SerpAPI
│       └── translate_api.py       # 翻译
├── examples/
│   └── browser_demo.py            # 原 use_browser.py（示例，非业务）
├── research_server.py             # 根级入口 shim（保持原命令可用）
├── client_server.py               # 根级入口 shim
├── streamlit_app.py               # 根级入口 shim（streamlit run 仍可用）
├── tests/                         # 保持位置；导入改为包路径
├── docs/
│   ├── 01-current-state.md
│   ├── 02-refactor-plan.md
│   ├── architecture.md
│   ├── development.md
│   └── refactor-report.md
├── pyproject.toml                 # pytest/coverage + 包元数据与打包配置
├── requirements.txt / requirements-dev.txt   # 不改
├── run_*.sh / docker / docker-compose.yml    # 不改（入口命令由 shim 兜住）
└── browser_use/                   # 第三方 vendor，不动
```

## 4. 迁移映射表

| 原路径 | 新路径 | 说明 |
|---|---|---|
| `config.py` | `src/mcp_deep_researcher/config.py` | 内容基本不变，补注释 |
| `prompts.py` | `src/mcp_deep_researcher/prompts.py` | **仅移动**，字符串零改动 |
| `research_service.py` | `src/mcp_deep_researcher/research_service.py` | 补注释，逻辑不变 |
| `graph.py` | `src/mcp_deep_researcher/graph.py` | 补注释，逻辑不变 |
| `client_server.py` | `src/mcp_deep_researcher/client_server.py` | 内部导入改相对导入；新增 `main()` |
| `research_server.py` | `src/mcp_deep_researcher/research_server.py` | 同上；保留"禁止 PEP 563"约束 |
| `streamlit_app.py` | `src/mcp_deep_researcher/streamlit_app.py` | 同上；新增 `main()` |
| `read_link.py` | `src/mcp_deep_researcher/read_link.py` | 逻辑不变 |
| `search_api.py` | `src/mcp_deep_researcher/search_api.py` | 逻辑不变 |
| `translate_api.py` | `src/mcp_deep_researcher/translate_api.py` | 逻辑不变 |
| `use_browser.py` | `examples/browser_demo.py` | 示例脚本移出业务包 |
| — | 根级 3 个入口 shim | 兼容 `run_*.sh` 与 `streamlit run` |

## 5. 关键设计决策

### 5.1 包与导入策略

- 采用标准 src layout：`src/mcp_deep_researcher/`，包内全部改为**相对导入**（`from .config import ...`），消除顶层名字冲突。
- `pyproject.toml` 增加 `[tool.pytest.ini_options] pythonpath = ["src"]`，测试直接 `from mcp_deep_researcher.x import y`。
- 不引入 `src/__init__.py`（`src` 只是源码根，不是包）。

### 5.2 入口兼容（不破坏原有命令）

根级 shim 示例（3 个入口保持一致）：

```python
"""兼容入口：保持 `python client_server.py` 原有命令可用。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from mcp_deep_researcher.client_server import main  # noqa: E402

if __name__ == "__main__":
    main()
```

- `run_all.sh` / `run_client.sh` / `run_research_server.sh` / `run_app.sh` 内容不变。
- `streamlit run streamlit_app.py` 仍可用（shim 内调用包内 `main()`）。
- 包内新增 `main()`：把原 `if __name__ == "__main__"` 的 `logging.basicConfig` 与启动逻辑搬入函数，shim 只负责调用。

### 5.3 打包与开发安装（可选增强）

- `pyproject.toml` 增加 `[project]`（名称、版本、`requires-python`、依赖引用）与 setuptools `where = ["src"]`，支持 `pip install -e .`。
- 不改变现有"直接运行脚本"的开发方式。

### 5.4 注释规范

- 每个模块：职责、边界、契约、注意事项（如 `research_server` 的 PEP 563 限制、流式尾包设计）。
- 每个函数：入参/返回/异常/副作用；纯函数标注"无 IO"。
- 关键分支：为什么兜底（如 tool 消息为空）、为什么未知 depth 回落 medium、为什么错误不 re-raise。
- 提示词字符串与 f-string 内容**不添加任何字符**（包括空格），只允许在函数外层加注释。

### 5.5 测试组织

- 现有 12 个测试文件全部保留，仅更新导入路径。
- 新增：
  - `tests/test_package_layout.py`：包可导入、入口 shim 可导入且不产生副作用、`browser_use` 仍可解析。
  - `tests/test_prompt_fingerprints.py`：7 个提示词模板 SHA-256 指纹，任何字符漂移立即失败。
- 保持离线：不依赖 `.env`、不发起网络请求。

### 5.6 可观测策略

- 保持现有 `logging` 调用点、级别与文案，输出仍为 stderr。
- 不新增 Langfuse/OTel；在文档中标注为缺口与后续专项。

## 6. 分步执行计划（每步独立可回滚）

| 步骤 | 内容 | 涉及文件 | 验证 | 回滚点 |
|---|---|---|---|---|
| S0 | 基线固化：记录 75 用例结果、提示词指纹、MCP schema 快照 | 仅新增测试/记录 | `pytest -q` 全绿 | 无需回滚 |
| S1 | 建包骨架，迁移 `config`/`prompts`，其余文件加临时根 shim | `src/.../config.py`、`prompts.py`、根 shim | 全量测试 + 指纹 | `git revert` 单步 |
| S2 | 迁移 `read_link`/`search_api`/`translate_api`，改相对导入 | 3 个模块 + 测试导入 | 全量测试 | 同上 |
| S3 | 迁移 `research_service`/`graph`，`client_server` 暂留根级并改导入 | 2 个模块 + shim | 流式协议用例 + 全量 | 同上 |
| S4 | 迁移 `client_server`/`research_server`，新增 `main()`，根级改为入口 shim | 2 个模块 + 2 个 shim | 工具 schema、契约用例 | 同上 |
| S5 | 迁移 `streamlit_app`，`use_browser.py` → `examples/` | 2 个文件 + shim | UI 纯函数用例、命令冒烟 | 同上 |
| S6 | 注释补全（按模块分批）+ 文档编写 + 全量回归 | 全部 src + docs + README | 全量测试 + 覆盖率 + 手工冒烟 | 同上 |

> 每步结束都会粘贴该步 `git diff --stat` 与变更目的说明；单步不跨超过 3 个核心模块。

## 7. 改动文件清单

**新增**

- `src/mcp_deep_researcher/__init__.py`
- `examples/browser_demo.py`（由 `use_browser.py` 改名迁移）
- 根级入口 shim：`research_server.py`、`client_server.py`、`streamlit_app.py`（文件名不变，内容改为 shim）
- `tests/test_package_layout.py`、`tests/test_prompt_fingerprints.py`
- `docs/architecture.md`、`docs/development.md`、`docs/refactor-report.md`

**移动/修改**

- 10 个业务模块迁移并补注释（`config`、`prompts`、`research_service`、`graph`、`client_server`、`research_server`、`streamlit_app`、`read_link`、`search_api`、`translate_api`）
- `tests/` 12 个文件的导入路径
- `pyproject.toml`（pythonpath、打包元数据）、`README.md`（快速开始与结构说明）

**不动**

- `browser_use/`、`requirements*.txt`、`run_*.sh`、`docker/`、`docker-compose.yml`、`.env.example`、`output_report/`、`assets/`

## 8. 风险清单

| 风险 | 触发点 | 影响 | 缓解 |
|---|---|---|---|
| 提示词字符漂移 | 移动/加注释时误改字符串 | 输出风格变化 | SHA-256 指纹用例 + 只移动不改内容 |
| MCP 工具注册失败 | 包内新增 `from __future__ import annotations` | FastMCP `issubclass` 报错 | 保留模块级告警注释 + `test_research_server` 覆盖 |
| 入口命令失效 | shim 路径计算错误 / cwd 变化 | `run_*.sh`、`streamlit run` 失败 | shim 用 `__file__` 绝对路径；冒烟验证 3 条命令 |
| `browser_use` 解析失败 | 包内导入时 `sys.path` 不含仓库根 | MCP 工具调用失败 | 文档标注 vendor 位置；入口 shim 保证仓库根在 `sys.path`；测试断言可导入 |
| 导入循环 | 相对导入改造 | 启动失败 | 依赖图单向；每步全量导入检查 |
| 测试适配遗漏 | 导入路径批量修改 | 用例收集失败 | 每步 `pytest --collect-only` + 全量执行 |
| 误改业务行为 | 顺手"优化" | 契约破坏 | 本方案明令禁止；diff 审查只看结构 |
| Docker 进一步失效 | 文件移动后镜像 COPY 不到 | 部署失败 | 现状已损坏（I4/I5），本轮不修，文档标注 |

## 9. 回归验证方案

| 类型 | 范围 | 执行方式 | 通过标准 |
|---|---|---|---|
| 单元测试 | 75 个既有用例 + 新增布局/指纹用例 | `python -m pytest tests -q` | 全绿 |
| 契约测试 | HTTP 请求体/路由/媒体类型、8 个 MCP 工具 schema、流式尾包、错误文案 | 既有用例 + schema 快照断言 | 与基线完全一致 |
| 集成替代（离线） | `stream_research` + FakeChatModel/FakeMCPClient/FakeAgent 全链路 | 既有 `test_research_service.py` | 输出块序列与元数据精确匹配 |
| E2E（需环境） | Streamlit → FastAPI → MCP SSE → 工具 | 按 `docs/development.md` 手工步骤 + `curl` 流式校验 | 报告流正常、尾包可解析 |
| 语义评测 | 提示词指纹（强约束）；真实模型评测需 API Key | `test_prompt_fingerprints.py` | 指纹一致；真实评测另立任务 |
| 安全测试 | 无新增输入面；密钥不落日志/不入库；SSRF 逻辑未被改动 | 代码审查 + grep + 既有用例 | 无新增风险；I1 仍登记未修 |
| 性能 | MCP 模块导入耗时、模型懒加载 | `python -X importtime` / 计时脚本 | `research_server` 导入 ≤ 基线（0.35s 量级），无额外运行时开销 |
| 协议/日志 | MCP 仍 SSE；日志走 stderr | 启动冒烟 + 代码检查 | 无 stdout 污染 |

## 10. 文档交付

| 文档 | 内容 |
|---|---|
| `docs/architecture.md` | 模块职责、依赖图、HTTP/MCP/LangGraph 执行流、契约清单、可观测现状 |
| `docs/development.md` | 环境准备、`.env` 配置、启动 3 个服务、测试命令、离线替身用法、排障、已知问题 |
| `docs/refactor-report.md` | 分步变更清单、`git diff` 摘要、测试与覆盖率结果、回归步骤、issue 登记 |
| `README.md` | 精简快速开始 + 指向 docs |

## 11. 验收标准

1. `python -m pytest tests -q` 全绿（≥75 用例）。
2. 提示词指纹与重构前一致；MCP 工具 schema 与重构前一致；流式尾包逐字节一致。
3. `python research_server.py`、`python client_server.py`、`streamlit run streamlit_app.py` 三条命令的启动路径不变（无 `.env` 时允许按原逻辑在首次调用时报错）。
4. `src/` 外无业务代码；`tests/` 外无测试；根级只保留入口 shim 与配置/脚本。
5. 无新增循环依赖、无硬编码密钥、无新增 stdout 日志。
6. 文档齐全且命令可直接执行。

## 12. 已确认决策（2026-12-21）

1. **包结构**：采用 `src/mcp_deep_researcher/` 包 + 包内相对导入。
2. **旧 Python 导入路径兼容**：仅保留 3 个入口 shim；`import graph` 等旧路径不再保证（如外部脚本依赖，需另加 re-export）。
3. **可观测**：保持现状仅 `logging`，不新增 Langfuse/OTel 依赖与埋点；缺口转入后续专项。

> 执行结果见 [refactor-report.md](refactor-report.md)。

