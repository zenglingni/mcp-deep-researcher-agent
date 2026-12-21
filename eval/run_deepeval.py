"""DeepEval 语义评测脚本（质量看板，不阻断 CI）。

用法::

    # 1) 准备评测输入（JSON 列表），字段：input / actual_output / retrieval_context / expected_points
    python eval/run_deepeval.py --input eval/outputs/sample.json

    # 2) 未配置模型 Key 时脚本会跳过并以 0 退出
    python eval/run_deepeval.py --input eval/outputs/sample.json --output eval/reports

说明：
- 只输出量化指标（任务完成度、忠实度、相关性），不设置阻断规则；
- 不硬编码模型回答文本；判定由 judge 模型 + 指标完成；
- 引用合法性由 tests/citation_guard.py 做确定性校验，两者互补。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from citation_guard import unapproved_citations  # noqa: E402


def load_samples(path: Path) -> List[Dict[str, Any]]:
    """读取评测输入 JSON（支持单个列表文件或目录下的多个 JSON）。"""
    if path.is_dir():
        samples: List[Dict[str, Any]] = []
        for file in sorted(path.glob("*.json")):
            samples.extend(json.loads(file.read_text(encoding="utf-8")))
        return samples
    return json.loads(path.read_text(encoding="utf-8"))


def citation_report(sample: Dict[str, Any]) -> Dict[str, Any]:
    """确定性引用校验：报告中的 URL 必须属于允许列表（为空则不校验）。"""
    allowed = sample.get("allowed_urls") or []
    if not allowed:
        return {"checked": False, "unapproved": []}
    unapproved = unapproved_citations(sample["actual_output"], allowed)
    return {"checked": True, "unapproved": unapproved, "passed": not unapproved}


def build_metrics() -> List[Any]:
    """构建 DeepEval 指标（阈值仅用于单条判定展示，不阻断流水线）。"""
    from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, TaskCompletionMetric

    return [
        TaskCompletionMetric(threshold=0.7),
        FaithfulnessMetric(threshold=0.7),
        AnswerRelevancyMetric(threshold=0.7),
    ]


def evaluate(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """逐条运行指标，返回结构化结果。"""
    from deepeval.test_case import LLMTestCase

    metrics = build_metrics()
    results = []
    for index, sample in enumerate(samples, start=1):
        test_case = LLMTestCase(
            input=sample["input"],
            actual_output=sample["actual_output"],
            retrieval_context=sample.get("retrieval_context") or [sample.get("context", "")],
        )
        row: Dict[str, Any] = {"index": index, "input": sample["input"]}
        for metric in metrics:
            try:
                metric.measure(test_case)
                row[metric.__name__] = {
                    "score": round(float(metric.score), 4),
                    "passed": bool(metric.is_successful()),
                    "reason": getattr(metric, "reason", ""),
                }
            except Exception as exc:  # noqa: BLE001 - judge 失败不影响其他指标
                row[metric.__name__] = {"error": f"{type(exc).__name__}: {exc}"}
        row["citation"] = citation_report(sample)
        results.append(row)
    return results


def summarize(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """汇总均值与通过率（只用于看板）。"""
    summary: Dict[str, Any] = {"cases": len(results)}
    metric_names = [key for key in results[0] if key not in {"index", "input", "citation"}] if results else []
    for name in metric_names:
        scores = [row[name]["score"] for row in results if "score" in row.get(name, {})]
        passed = [row[name]["passed"] for row in results if "passed" in row.get(name, {})]
        summary[name] = {
            "mean_score": round(sum(scores) / len(scores), 4) if scores else None,
            "pass_rate": round(sum(passed) / len(passed), 4) if passed else None,
        }
    citation_checked = [row["citation"] for row in results if row["citation"].get("checked")]
    summary["citation"] = {
        "checked_cases": len(citation_checked),
        "passed_cases": sum(1 for item in citation_checked if item["passed"]),
    }
    return summary


def main() -> int:
    """执行评测入口：读取输入、计算指标、写出报告并返回退出码。

    退出码约定：0 表示执行成功或因缺少 Key 跳过；1 表示输入读取失败。
    """
    parser = argparse.ArgumentParser(description="DeepEval 语义评测（不阻断）")
    parser.add_argument("--input", required=True, help="评测输入 JSON 或目录")
    parser.add_argument("--output", default="eval/reports", help="报告输出目录")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("[eval] 未配置 OPENAI_API_KEY，跳过大模型评测（退出码 0，不阻断）。")
        return 0

    try:
        samples = load_samples(Path(args.input))
    except Exception as exc:  # noqa: BLE001
        print(f"[eval] 读取评测输入失败: {exc}")
        return 1

    results = evaluate(samples)
    summary = summarize(results)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report_path = output_dir / f"semantic-{stamp}.json"
    report_path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"[eval] 报告已写入 {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
