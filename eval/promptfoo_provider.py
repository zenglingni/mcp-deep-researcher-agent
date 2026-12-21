"""promptfoo exec provider：把 prompt 作为主题调用本地 /research，返回报告正文。

promptfoo 通过 stdin 传入 prompt，stdout 输出即为模型回答（此处为报告正文）。
缺少服务或请求失败时退出码非 0，由 promptfoo 记为 provider error（不阻断 CI）。
"""

from __future__ import annotations

import os
import sys

import requests

END_MARKER = "ENDOFTEXTSTREAM"


def main() -> int:
    """从 stdin 读取主题，调用本地研究服务并输出报告正文。"""
    topic = sys.stdin.read().strip()
    if not topic:
        print("empty prompt", file=sys.stderr)
        return 2

    base_url = os.environ.get("API_URL", "http://localhost:8080").rstrip("/")
    try:
        response = requests.post(
            f"{base_url}/research",
            json={"topic": topic, "depth": "deep", "format": "markdown"},
            stream=True,
            timeout=int(os.environ.get("RESEARCH_TIMEOUT", "180")),
        )
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - provider 错误交由 promptfoo 记录
        print(f"request failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    chunks = []
    for line in response.iter_lines(decode_unicode=True):
        if not line:
            continue
        if END_MARKER in line:
            break
        chunks.append(line)

    print("\n".join(chunks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
