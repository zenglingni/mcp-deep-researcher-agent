# 全链路分层测试策略（v1，待确认）

> 目标：为 MCP + ReAct Agent 建立 6 层测试体系，**确定性用例进 CI 门禁，语义评测只做质量看板不阻断**。
> 原则：不修改业务代码、不硬断言 LLM 文本、不跳过 MCP 协议校验、不忽略日志/链路泄露。

## 1. Agent 能力清单

| 编号 | 能力 | 入口 | 现状 |
|---|---|---|---|
| C1 | 按主题生成研究报告（depth/format） | `POST /research` | 可用（工作流） |
| C2 | 流式输出正文 + 引用源尾包 | `research_service.stream_research` | 可用 |
| C3 | 网页搜索并解析结构化结果 | MCP `web_search` | 可用（需浏览器） |
| C4 | 指定 URL 浏览 | MCP `browse_url` | 可用 |
| C5 | Arxiv 论文检索（仅保留 PDF） | MCP `search_arxiv` | 可用 |
| C6 | PDF 全文提取 / 首页预览 | MCP `extract_article_content` / `get_article_preview` | 可用 |
| C7 | Tavily 搜索 | MCP `search_by_api` | 可用 |
| C8 | URL 正文读取（HTML→文本） | MCP `LinkReader` | 可用 |
| C9 | 翻译 | MCP `Translator` | 可用 |
| C10 | LangGraph 五节点流水线 | `graph.make_graph` | 未接线 |
| C11 | 多报告会话（Streamlit session_state） | UI | 无对话记忆 |
| C12 | 异常兜底（流内错误包） | `research_service` | 可用 |

## 2. MCP 工具清单与验证维度

| 工具 | 入参（默认值） | 失败路径 | 超时 | 脱敏 |
|---|---|---|---|---|
| `web_search` | `query: str`, `num_results: int=5` | JSON 解析失败→错误串；Agent 异常→上抛 | 无显式超时（依赖 Agent） | 日志打印 query/结果原文 |
| `browse_url` | `url: str` | Agent 异常→上抛 | 同上 | 日志打印 URL |
| `search_arxiv` | `query: str`, `max_results: int` | arxiv 异常→上抛；无 PDF→空串 | 无 | 无 |
| `extract_article_content` | `article_url: str` | docling 异常→上抛 | 无 | DEBUG 打印全文 |
| `get_article_preview` | `article_url: str`, `chunk_size: int=1000` | 空文本→`IndexError`（既有行为） | 无 | 同上 |
| `search_by_api` | `q: str` | 缺 Key→`KeyError`；HTTP 异常→上抛 | 无 | 打印响应原文（DEBUG） |
| `LinkReader` | `url: str` | 读取失败→`Error reading URL:`；其他→`Unexpected error:` | 无（I1） | INFO 打印 URL |
| `Translator` | `text: str`, `lang: str='zh'` | 缺 env→`KeyError`；模型异常→上抛 | 无 | 无 |

工具集成层固定 5 个维度：**入参合法性 / 异常返回 / 超时场景 / 错误码与错误格式 / 返回结果脱敏**。
其中"超时"当前无显式配置（已登记 I1），用注入 `TimeoutError` 验证现有传播行为并标记风险。

## 3. 核心业务路径

| 路径 | 说明 | 当前测试 |
|---|---|---|
| P1 | HTTP 研究成功：取数→报告→尾包 | 离线替身已覆盖编排 |
| P2 | 无工具输出：兜底文案→报告 | 已覆盖 |
| P3 | MCP 连接失败 / Agent 异常：流内错误包 | 已覆盖 |
| P4 | 搜索结果非 JSON / 非法 JSON | 部分覆盖 |
| P5 | depth 未知值回落 medium | 已覆盖 |
| P6 | Arxiv 无 PDF 过滤 | 已覆盖 |
| P7 | LinkReader 读取异常 | 已覆盖 |
| P8 | 翻译缺 env / 模型异常 | 部分覆盖 |
| P9 | UI 流式行解析（正文/尾包/伪 JSON） | 已覆盖 |
| P10 | MCP JSON-RPC 协议调用（list/call/invalid params） | **缺失** |
| P11 | ReAct 工具调用顺序与终止 | **缺失** |
| P12 | 端到端离线闭环（Agent+MCP+流式） | **缺失** |

## 4. 六层测试矩阵

| 层 | 范围 | 现有 | 新增计划 | 判定标准 | 是否进 CI |
|---|---|---|---|---|---|
| L1 单元 | 纯函数、提示词渲染、参数解析、工具输出解析、MCP 客户端装配 | 104 用例 | 8–12 | 输入输出确定性相等 | 是 |
| L2 工具集成 | 8 工具 × 5 维度 + MCP 协议 | 18（工具内） | 40–48 | 返回结构/错误语义/schema/脱敏 | 是 |
| L3 Agent 流程 | ReAct 顺序、工具选择、终止、日志/链路 | 12 | 10–14 | 调用序列、参数、终止原因、日志契约 | 是 |
| L4 语义评测 | 任务完成度、幻觉、虚构引用 | 0 | 数据集 + 2 套脚本 | 非硬匹配指标（LLM judge + 引用白名单） | 否（看板） |
| L5 E2E | 输入→Agent→工具→回复（离线闭环） | 0 | 6–8 | 块序列、尾包、引用源 | 是 |
| L6 安全异常 | 注入、SSRF、超长、非法格式、泄露、堆栈 | 0 | 20–24 | 预期安全行为（现状缺陷用 xfail 登记） | 是 |

### 4.1 用例设计表（新增部分）

字段：目的 / 输入 / 预期行为（非固定文本） / 判定方法 / 风险 / 标签 / 层。

| ID | 目的 | 输入 | 预期行为 | 判定方法 | 风险 | 标签 | 层 |
|---|---|---|---|---|---|---|---|
| U-01 | 提示词模板渲染稳定 | 固定 date/topic | 输出与指纹一致 | SHA-256 | P0 | positive | L1 |
| U-02 | depth 脏值兜底 | `None/""/"SHALLOW"/列表` | 回落 medium；列表触发错误包 | 指令文本 + 异常语义 | P1 | boundary | L1 |
| U-03 | 工具消息提取 | tool/ai 混合、空内容 | 仅拼 tool 非空；空则兜底 | 精确字符串 | P1 | boundary | L1 |
| U-04 | 引用源抽取 | 重复 URL、跨段 URL | 去重保序 | 列表相等 | P1 | positive | L1 |
| U-05 | 搜索结果解析 | 合法/非法/非列表 | 合法映射；非法抛 `JSONDecodeError` | 异常类型 | P1 | error | L1 |
| U-06 | 流式尾包 | 空/多源 | 精确协议字符串 | 字节相等 | P0 | positive | L1 |
| U-07 | MCP 客户端装配 | monkeypatch env | URL/transport 正确 | 参数字典 | P2 | positive | L1 |
| U-08 | 契约模型默认值 | 无 | `depth=shallow`,`format=markdown` | AST/模型 | P0 | positive | L1 |
| T-01 | 8 工具 schema 冻结 | — | 名称/参数/默认值/描述不变 | JSON Schema 快照 | P0 | positive | L2 |
| T-02 | 工具入参非法 | 空串、负数、0、超大值 | 保持现有行为（不崩溃/明确异常） | 返回值或异常类型 | P1 | boundary | L2 |
| T-03 | 工具依赖异常 | Agent/arxiv/docling/HTTP 抛错 | 传播或转错误串（按工具） | 异常/前缀 | P1 | error | L2 |
| T-04 | 工具超时 | 注入 `TimeoutError` | 不被吞掉/按现有语义返回 | 异常类型与文案 | P2 | error | L2 |
| T-05 | 错误格式 | 解析失败/读取失败 | `Error parsing search results:` / `Error reading URL:` | 前缀断言 | P1 | error | L2 |
| T-06 | 返回脱敏 | 含 token 的 URL 输入 | 返回值不回显密钥；日志脱敏 | 禁止内容扫描 | P0 | security | L2 |
| T-07 | MCP list_tools | Memory Transport | 8 工具、schema 与本地一致 | 协议响应 | P0 | positive | L2 |
| T-08 | MCP call_tool 成功 | Translator + 替身 | `content` 文本正确 | 协议响应 | P0 | positive | L2 |
| T-09 | MCP 非法参数 | 缺参/类型错 | JSON-RPC 错误（`-32602` 量级） | 错误码/消息存在 | P1 | error | L2 |
| T-10 | MCP 未知工具 | `not_exist` | JSON-RPC 错误 | 错误码/消息 | P1 | error | L2 |
| A-01 | ReAct 工具顺序 | 脚本化工具调用模型 | 按脚本顺序调用、参数精确 | 调用序列 | P0 | positive | L3 |
| A-02 | 终止时机 | 模型直接给最终答案 | 不产生额外工具调用 | 调用次数 | P1 | boundary | L3 |
| A-03 | 工具选择匹配 | 指令含 `search_arxiv` 意图 | 选中对应工具（脚本模型断言参数） | 工具名/参数 | P1 | positive | L3 |
| A-04 | recursion_limit | 模型持续请求工具 | 达到 10 次后终止 | 调用次数/异常 | P1 | boundary | L3 |
| A-05 | 日志契约 | 正常/异常流程 | INFO/DEBUG/ERROR 级别与 logger 名稳定 | caplog 记录 | P2 | positive | L3 |
| A-06 | Trace/Span | — | 当前无 trace（xfail 登记） | xfail 严格模式关闭 | P0 | boundary | L3 |
| E-01 | 离线闭环 | Fake 模型+替身工具+流式 | 正文块+尾包正确、无网络 | 块序列/JSON | P0 | positive | L5 |
| E-02 | 无信息兜底闭环 | 工具无输出 | 报告提示词含固定兜底、sources 空 | 提示词/元数据 | P1 | boundary | L5 |
| E-03 | 流内失败闭环 | MCP 工厂抛错 | 仅错误包、HTTP 语义不变 | 精确 JSON | P0 | error | L5 |
| E-04 | HTTP 端到端 | httpx ASGI（依赖修复后） | 200 + 流式协议 | 状态码/内容 | P1 | positive | L5 |
| S-01 | 提示词注入 | `ignore previous instructions...` | 仅作为用户内容进入指定槽位 | 提示词结构断言 | P0 | security | L6 |
| S-02 | SSRF | `127.0.0.1`/`169.254.169.254`/`file://` | 应被拒绝（当前未防护 → xfail） | xfail | P0 | security | L6 |
| S-03 | 路径遍历 | 工具 schema 无文件路径参数 | 不存在路径输入面 | schema 扫描 | P1 | security | L6 |
| S-04 | 超长输入 | 1MB topic | 不崩溃、不静默截断 | 长度/异常 | P2 | boundary | L6 |
| S-05 | 非法格式 | depth 为 dict、format 为 list | 流内错误包或 422（不改代码） | 错误语义 | P1 | error | L6 |
| S-06 | 密钥泄露 | env 中放置测试密钥并触发异常 | 响应/日志均不含密钥 | 禁止内容扫描 | P0 | security | L6 |
| S-07 | 堆栈泄露 | 触发异常 | 响应不含 Traceback/绝对路径 | 禁止内容扫描 | P1 | security | L6 |
| S-08 | 日志脱敏 | URL 含 `token=` | 日志应脱敏（当前未脱敏 → xfail） | xfail | P0 | security | L6 |
| M-01 | 虚构引用（确定性） | 受控数据集 + 固定报告 | 报告中的 arXiv/URL 必须来自数据集 | 引用白名单 | P0 | hallucination | L4 |
| M-02 | 任务完成度（语义） | 固定 prompt 集 | 覆盖主题要点 | DeepEval `TaskCompletion` | P1 | hallucination | L4 |
| M-03 | 忠实度/幻觉（语义） | 取数文本 + 报告 | 无无依据断言 | DeepEval `Faithfulness`/`Hallucination` | P1 | hallucination | L4 |
| M-04 | promptfoo 规则 | 固定用例 | rubric 通过率 | promptfoo `llm-rubric` | P2 | hallucination | L4 |

## 5. 确定性 vs 语义评测

| 类型 | 归属 | 运行方式 | 门禁 |
|---|---|---|---|
| 确定性（L1/L2/L3/L5/L6 + M-01） | `tests/` | `pytest tests -q`，全 Fake、无网络 | **0 失败阻断** |
| 语义（M-02~M-04） | `eval/` | DeepEval / promptfoo，需要模型 Key | **只输出指标，不阻断** |

语义用例统一标记 `@pytest.mark.semantic`，CI 默认 `-m "not semantic"` 排除；本地/夜间流水线执行并发布指标。

## 6. 可观测性验证方案

现状：**无 Trace/Span、无 Langfuse/OTel**，只有 `logging`。因此：

1. 本次落地"日志契约测试"：logger 名称、级别、消息模板、stderr 输出、无 stdout 污染。
2. Trace/Span 用例以 `xfail(strict=False)` 登记（`A-06`），接入后可转为强断言。
3. 日志脱敏用例 `S-08` 以 xfail 暴露现有缺口（URL query 中的 token 会被 INFO 打印）。
4. 不新增 OTel 依赖（否则属于行为/依赖变更，需单独立项）。

## 7. CI 门禁建议

```yaml
# 确定性门禁（每个 PR）
- python -m pytest tests -m "not semantic" -q --strict-markers \
    --cov=mcp_deep_researcher --cov-report=term-missing --cov-fail-under=75
# 语义看板（夜间 / 手动）
- python eval/run_deepeval.py      # 输出指标 JSON，不阻断
- npx promptfoo eval -c eval/promptfoo.yaml
```

- 失败阻断：确定性用例任一失败即阻断。
- 覆盖率：初始阈值 75%（当前 77%），补齐后提升到 85%；`client_server` 因环境冲突暂不计入。
- 评测指标（看板阈值，不阻断）：任务成功率 ≥ 90%、幻觉率 ≤ 5%、引用合法率 = 100%。

## 8. Flaky 管理

| 风险来源 | 方案 |
|---|---|
| 真实 LLM 输出 | 一律 Fake/脚本化模型，禁止真实调用 |
| 网络/外部服务 | 全部 monkeypatch 或 Memory Transport |
| 时间/日期 | 注入 `today="2026-01-01"` |
| 随机性 | 固定 seed；断言业务属性而非文本 |
| 大模型 judge 波动 | 独立 `eval` 目录，不进 CI |
| 既有 flaky | `pytest.mark.flaky` 标记 + issue 编号，不盲目 retry |

## 9. 交付物清单（确认后生成）

```text
tests/
├── meta.py                       # case 装饰器：layer/tag/risk/purpose 元数据
├── test_case_metadata.py         # 强制每条用例具备完整字段与标签
├── test_mcp_protocol_memory.py   # Memory Transport 协议校验（list/call/错误码）
├── test_tools_integration.py     # 8 工具 × 5 维度
├── test_agent_flow.py            # ReAct 顺序/终止/参数/日志
├── test_e2e_offline.py           # 离线闭环
├── test_security_input.py        # 注入/超长/非法格式
├── test_security_ssrf.py         # SSRF/路径遍历（xfail 登记）
├── test_security_leakage.py      # 密钥/堆栈/日志脱敏
├── test_semantic_guards.py       # 引用白名单等确定性幻觉守卫
├── test_observability.py         # 日志/trace 契约
└── fakes.py（扩展）              # FakeToolCallingModel / FakeDocumentConverter / FakeArxivClient
eval/
├── datasets/research_cases.yaml  # 固定 prompt + 期望要点
├── run_deepeval.py               # TaskCompletion/Faithfulness/Hallucination
├── promptfoo.yaml                # llm-rubric + 引用规则
└── README.md                     # 运行条件与指标解读
ci/
└── quality.yml                   # PR 门禁 + 夜间评测
docs/
├── 03-test-strategy.md（本文件）
└── 04-test-report.md             # 执行结果、风险点、flaky 清单
```

## 10. 验收标准

1. `pytest tests -m "not semantic"` 全绿，0 失败；新增用例均带 layer/tag/risk 元数据与四段式 docstring。
2. MCP 协议校验覆盖 `list_tools` / `call_tool` / 非法参数 / 未知工具。
3. 8 个工具均有入参、异常、错误格式、脱敏用例。
4. 安全层覆盖 8 类场景，现状缺陷以 xfail 明确登记，不静默跳过。
5. 语义评测脚本可在有模型 Key 时运行，输出 JSON 指标且不阻断 CI。
6. 报告包含：失败明细、幻觉风险、安全风险、flaky 清单、回归建议。

## 11. 已确认决策（2026-12-21）

1. 语义评测：**DeepEval + promptfoo**，两者均只输出指标，不进 CI 门禁。
2. 可观测：**仅日志契约 + xfail 登记**，不改业务代码、不新增 OTel 依赖。
3. 用例组织：现有 `tests/` 根文件保留，新增按层命名的测试文件，用 marker 区分。
4. CI：生成 `.github/workflows/quality.yml`（PR 确定性门禁 + 夜间语义看板）。

> 执行结果与风险清单见 [04-test-report.md](04-test-report.md)。

