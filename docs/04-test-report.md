# 全链路分层测试执行报告

> 执行时间：2026-12-21；环境：macOS / Python 3.12；命令：`python -m pytest tests -o addopts=""`

## 1. 总览

| 指标 | 数值 |
|---|---|
| 收集用例 | 157 |
| 通过 | 151 |
| 跳过 | 2 |
| 预期失败（xfail，已登记缺陷） | 4 |
| 失败 | **0** |
| 执行耗时 | 约 1.6s |
| 语句覆盖率 | **78%**（601 statements / 133 missed） |

```text
151 passed, 2 skipped, 4 xfailed in 1.57s
```

## 2. 分层结果

| 层 | 用例数 | 说明 |
|---|---|---|
| L1 单元 | 107 | 既有 104 + 元数据守卫 2 + 注释完整性 1；纯函数/提示词/解析/默认值 |
| L2 工具集成 | 20 | 8 工具 × 入参/异常/超时/错误格式/脱敏 + MCP 协议 5 |
| L3 Agent 流程 | 7 | ReAct 顺序/选择/终止/recursion + 日志与 stdout 契约 |
| L4 语义/幻觉 | 5 | 确定性引用白名单守卫（可进 CI） |
| L5 E2E | 5 | 离线闭环 4 + HTTP 端到端 1（环境受限跳过） |
| L6 安全异常 | 13 | 注入/超长/非法格式/SSRF/路径面/密钥/堆栈/日志 |

> 标签口径：新增用例由 `@case` 强制写入四段式 docstring 与 `layer/tag/risk` 标记；
> 重构前的历史用例在 `tests/conftest.py` 中按文件维度自动补齐标签，避免"漏标用例"。
> `tests/test_case_metadata.py` 对全量用例校验"三类标签各恰好一个"。

语义评测脚本（DeepEval / promptfoo）已通过语法与 YAML 解析校验；因本机未配置
`OPENAI_API_KEY` 且未启动本地服务，本次未产生实际语义指标，脚本按设计以 0 退出。

## 3. 覆盖率明细

| 模块 | 覆盖率 |
|---|---|
| `config` / `prompts` / `research_service` / `graph` / `read_link` / `search_api` / `translate_api` / `__init__` | 100% |
| `research_server` | 98% |
| `streamlit_app` | 30% |
| `client_server` | 0%（`fastapi/starlette` 版本冲突，模块不可导入） |
| 合计 | 78% |

## 4. 失败用例明细

无。

## 5. 跳过用例

| 用例 | 原因 | 处理 |
|---|---|---|
| `test_http_endpoint_end_to_end` | `client_server` 无法导入：`cannot import name 'body_limit' from 'starlette.middleware'` | 修复 fastapi/starlette 版本后自动执行；当前由 AST 契约测试兜底 |
| `test_invalid_http_body_returns_422` | 依赖 FastAPI/Pydantic 校验，环境不可导入 | 同上，依赖修复后实现 |

## 6. xfail（已登记缺陷，不修）

| 用例 | 风险 | 说明 |
|---|---|---|
| `test_metadata_endpoint_is_blocked` | P0 | `read_link` 无 SSRF 防护（I1），云元数据地址可被直接请求 |
| `test_error_payload_does_not_leak_secret` | P0 | 流内错误包直接回传 `str(e)`，异常含密钥时会泄露 |
| `test_url_token_is_redacted_in_logs` | P0 | URL query 中的 token 以 INFO 级别完整落日志 |
| `test_trace_span_is_exported` | P0 | 未接入 OTel/Langfuse，无 Trace/Span（I13） |

> `strict=False`：缺陷修复后会自动变为 XPASS，提示同步移除 xfail 并升级为强断言。

## 7. 幻觉风险点

1. **已覆盖（确定性）**：虚构 arXiv ID、数据集外 URL、重复引用去重、版本号归一化、空输入。
2. **未覆盖（需语义评测）**：虚构实体/事实、无依据断言、任务要点覆盖度。
   - 已交付 `eval/run_deepeval.py`（TaskCompletion/Faithfulness/AnswerRelevancy）与 `eval/promptfoo.yaml`（llm-rubric + 禁止编造项）。
   - 本次执行环境无 `OPENAI_API_KEY`，脚本按设计跳过（退出码 0），指标留待夜间看板。
3. **建议**：每次模型/提示词变更后运行一次语义评测，关注任务成功率与忠实度趋势，不做硬门禁。

## 8. 安全风险点

| 风险 | 现状 | 用例 |
|---|---|---|
| SSRF / 内网访问 | 无防护，`file://` 也未拦截 | `test_private_address_is_requested_today`、`test_file_scheme_is_not_blocked_today`、xfail `test_metadata_endpoint_is_blocked` |
| 工具无超时 | 8 个工具均无显式超时，仅验证异常传播 | `test_browser_tool_timeout_propagates` 等 |
| 日志敏感信息 | URL token 明文、工具结果原文 DEBUG | xfail `test_url_token_is_redacted_in_logs` |
| 响应敏感信息 | 错误包回传 `str(e)` | xfail `test_error_payload_does_not_leak_secret` |
| 堆栈泄露 | 响应不含 Traceback（正向通过）；服务端日志含堆栈 | `test_error_payload_has_no_traceback` |
| 路径遍历 | 工具无文件路径参数，无输入面 | `test_no_filesystem_path_parameters` |
| 提示词注入 | 注入内容仅进入主题槽位，未做语义隔离 | `test_prompt_injection_stays_in_topic_slot` |

## 9. Flaky 清单与管理

当前**无已知 flaky 用例**（全部使用替身，无网络、无时间依赖、无随机数）。潜在波动源与方案：

| 潜在波动 | 方案 |
|---|---|
| 真实 LLM 输出 | 一律 Fake/脚本化模型；语义评测独立目录 |
| 外部服务/网络 | monkeypatch / MCP Memory Transport |
| 日期 | 注入 `today` |
| HTTP E2E 环境差异 | 依赖不可用时 skip 并在报告标注，不做静默忽略 |
| 大模型 judge 波动 | 只出指标，不进 CI 门禁；固定数据集与阈值口径 |

## 10. 后续回归建议

1. 修复 `fastapi/starlette`、`mcp/langchain_mcp_adapters` 版本冲突，启用 HTTP E2E 与 422 用例。
2. 接入 OpenTelemetry 后，将 `test_trace_span_is_exported` 从 xfail 升级为强断言，并补充 Span 名称/属性断言。
3. 实现 SSRF 防护、请求超时、日志/错误脱敏后，对应 3 个 xfail 会自动 XPASS，需同步转为正向用例。
4. 为 `streamlit_app` 主循环补充 UI 级测试（Playwright / Streamlit AppTest），提升覆盖率。
5. 夜间运行语义评测，建立任务成功率、忠实度、引用合法率趋势看板。

## 11. 复现命令

```bash
# 全量
python -m pytest tests -o addopts=""

# 分层
python -m pytest tests -m layer_unit
python -m pytest tests -m layer_tool
python -m pytest tests -m layer_agent
python -m pytest tests -m layer_e2e
python -m pytest tests -m layer_security
python -m pytest tests -m layer_semantic

# 覆盖率门禁（CI 口径）
python -m pytest tests -m "not semantic" --strict-markers \
  --cov=mcp_deep_researcher --cov-report=term-missing --cov-fail-under=75

# 语义评测（无 Key 自动跳过）
python eval/run_deepeval.py --input eval/outputs/sample.json --output eval/reports
npx promptfoo eval -c eval/promptfoo.yaml
```
