# 结构重构报告

## 1. 范围与原则

- 范围：目录结构调整（`src` 包化）、注释补全、测试适配与新增守卫、文档交付。
- 原则：契约不变、行为等价、可测试性优先、可观测不中断、提示词零改动。
- 明确不做：修复任何既有缺陷（见 §7）、修改提示词/协议/安全逻辑、接入 Langfuse/OTel、调整 MCP 传输。

## 2. 变更清单

### 2.1 移动（`git mv`，内容按注释需求补充）

| 原路径 | 新路径 |
|---|---|
| `config.py` | `src/mcp_deep_researcher/config.py` |
| `prompts.py` | `src/mcp_deep_researcher/prompts.py` |
| `research_service.py` | `src/mcp_deep_researcher/research_service.py` |
| `graph.py` | `src/mcp_deep_researcher/graph.py` |
| `client_server.py` | `src/mcp_deep_researcher/client_server.py` |
| `research_server.py` | `src/mcp_deep_researcher/research_server.py` |
| `streamlit_app.py` | `src/mcp_deep_researcher/streamlit_app.py` |
| `read_link.py` | `src/mcp_deep_researcher/read_link.py` |
| `search_api.py` | `src/mcp_deep_researcher/search_api.py` |
| `translate_api.py` | `src/mcp_deep_researcher/translate_api.py` |
| `use_browser.py` | `examples/browser_demo.py` |

### 2.2 新增

- `src/mcp_deep_researcher/__init__.py`：包元信息（`__version__`），导入无副作用。
- 根级兼容入口：`research_server.py`、`client_server.py`、`streamlit_app.py`（仅做 `src` 路径注入 + `main()`）。
- `tests/test_package_layout.py`：包可导入、入口 shim、`run_*.sh` 命令保持不变。
- `tests/test_prompt_fingerprints.py`：10 个提示词模板 SHA-256 指纹。
- `docs/01-current-state.md`、`docs/02-refactor-plan.md`、`docs/architecture.md`、`docs/development.md`、本报告。

### 2.3 修改

- 包内所有模块：改为包内相对导入；补充模块/类/函数/关键分支注释；`client_server` / `research_server` 增加 `main()` 入口函数。
- `tests/` 12 个既有用例：导入路径改为 `mcp_deep_researcher.*`；`test_client_server_contract.py` 的源码路径指向 `src/`。
- `pyproject.toml`：新增 `pythonpath = ["src"]`、包元数据与 setuptools 配置、coverage 作用域。
- `README.md`：更新快速开始、目录结构、测试与文档索引。

### 2.4 未改动（有意保留）

`browser_use/`、`requirements.txt`、`requirements-dev.txt`、`run_*.sh`、`docker/`、`docker-compose.yml`、
`.env.example`、`output_report/`、`assets/`。

## 3. 行为等价保证

| 守卫 | 结果 |
|---|---|
| 10 个提示词模板 SHA-256 | 与重构前一致 |
| HTTP 契约（路由/字段/默认值/媒体类型） | 一致（AST 契约用例） |
| 8 个 MCP 工具名称/参数/默认值/description | 一致（schema 断言） |
| 流式尾包与错误包 | 逐字节一致（用例精确断言） |
| 错误文案与异常语义 | 一致（`KeyError` / `read_link` / `first_lines`） |
| 日志埋点 | 调用点、级别、字段、stderr 输出均未变 |

## 4. 测试结果

```text
python -m pytest tests -q
104 passed
```

| 模块 | 覆盖率 |
|---|---|
| `config` / `prompts` / `research_service` / `graph` / `read_link` / `search_api` / `translate_api` / `__init__` | 100% |
| `research_server` | 98%（仅 `main()` 未执行） |
| `streamlit_app` | 30%（UI 主循环离线不可测） |
| `client_server` | 0%（当前环境 `fastapi/starlette` 冲突，不可导入） |
| 合计 | 77%（601 statements / 138 missed） |

## 5. 回归验证步骤

```bash
# 1) 结构与时序
python -m pytest tests/test_package_layout.py -q

# 2) 契约与提示词
python -m pytest tests/test_client_server_contract.py tests/test_prompt_fingerprints.py -q

# 3) 全量
python -m pytest tests -q

# 4) 无环境变量导入（不应触发 IO）
env -u OPENAI_API_KEY -u OPENAI_BASE_URL PYTHONPATH=src \
  python -c "import mcp_deep_researcher, mcp_deep_researcher.research_server; print('ok')"

# 5) 入口冒烟（不实际启动端口，可 Ctrl-C 退出）
python research_server.py    # 应开始监听 8000
python client_server.py      # 应开始监听 8080（需先修复 fastapi/starlette 版本）
streamlit run streamlit_app.py
```

## 6. 变更目的说明（按文件）

| 文件 | 目的 |
|---|---|
| `src/.../__init__.py` | 建立包边界，避免 `import mcp_deep_researcher` 触发重初始化 |
| `src/.../config.py` | 说明懒加载动机与 `KeyError` 兼容语义 |
| `src/.../prompts.py` | 标注"提示词冻结 + 指纹守卫 + 禁止格式化缩进" |
| `src/.../research_service.py` | 用编号注释固定 6 步编排，明确注入点与错误兜底 |
| `src/.../graph.py` | 标注未接线现状、state 字段契约、原地修改语义 |
| `src/.../client_server.py` | 固定 HTTP 契约注释、常量含义、`main()` 入口 |
| `src/.../research_server.py` | 补充工具清单、重依赖懒加载与 FastMCP 注解限制 |
| `src/.../streamlit_app.py` | 说明 UI 边界、流式行解析规则 |
| `src/.../read_link.py` | 记录既有 SSRF/超时/ignore 标记缺陷（不修） |
| `src/.../search_api.py` | 标注 Tavily 请求体字段属于对外约定 |
| `src/.../translate_api.py` | 说明懒加载与 `strip()` 返回语义 |
| `tests/*` | 导入路径适配 + 新增布局/指纹守卫 |
| `pyproject.toml` | `src` 布局的 pytest/coverage/打包配置 |
| 根级 3 个 shim | 保持原启动命令与 `streamlit run` 可用 |

## 7. 未修复问题（转后续专项）

沿用 [01-current-state.md](01-current-state.md) §11 的 I1–I14，重点包括：

- `read_link` 无超时 + 无 SSRF 防护（I1）、`head/meta` 忽略标记缺陷（I2）
- 服务无鉴权、绑定 `0.0.0.0`（I3）
- Docker `.env` 入镜像、引用不存在脚本、缺 COPY（I4/I5）
- 依赖清单重复/缺失、版本冲突（I6/I7）
- `graph.py` 死链路（I12）、无可观测链路、无 CI（I13/I14）

## 8. 残留风险

| 风险 | 说明 | 建议 |
|---|---|---|
| 旧 Python 导入路径失效 | 仅保留 3 个入口 shim，`import graph` 等不再可用 | 如存在外部脚本，补 re-export 或改用包路径 |
| `client_server` 未真实导入 | 受环境依赖冲突限制 | 修复版本后补集成用例 |
| Docker 不可用 | 未随结构同步 | 单独任务修复并补 `.dockerignore` |
| vendor `browser_use` | 未锁定版本的快照 | 后续改为固定版本依赖 + 补丁文件 |
| 可观测缺口 | 无 Trace/Span | 单独接入 Langfuse/OTel 并设计脱敏与采样 |
