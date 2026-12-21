# 语义评测使用说明（非阻断）

本目录只承载**语义/能力评测**，不进入 PR 硬门禁：

- `run_deepeval.py`：DeepEval 指标（任务完成度、忠实度、相关性）+ 引用白名单校验。
- `promptfoo.yaml`：promptfoo `llm-rubric` 规则 + 禁止编造项。
- `datasets/research_cases.yaml`：固定主题、期望要点、引用白名单。
- `outputs/`：评测输入样例（可替换为真实运行产物）。
- `reports/`：脚本生成的指标 JSON（建议加入产物目录，不入库）。

## 运行条件

1. 已配置 `OPENAI_API_KEY` / `OPENAI_BASE_URL`（judge 模型）；
2. promptfoo 方案还需本地服务：FastAPI `:8080` + MCP `:8000`。

## 命令

```bash
# DeepEval（无 Key 时自动跳过，退出码 0）
python eval/run_deepeval.py --input eval/outputs/sample.json --output eval/reports

# promptfoo
npx promptfoo eval -c eval/promptfoo.yaml
```

## 指标口径（看板阈值，不阻断）

| 指标 | 说明 | 建议阈值 |
|---|---|---|
| 任务完成度 | 是否覆盖 `expected_points` | ≥ 0.90 通过率 |
| 忠实度 | 报告是否由检索上下文支撑 | ≥ 0.70 均分 |
| 相关性 | 是否回答主题 | ≥ 0.70 均分 |
| 引用合法率 | URL/arXiv 是否全部在白名单 | 100% |

> 不要把这些指标设为 CI 必过项；语义波动较大，硬门禁会造成误阻断。
