"""用例元数据工具。

统一为每条用例附加三类标签，并生成四段式 docstring：
- ``layer_*``：所属测试层（unit/tool/agent/semantic/e2e/security）
- ``tag_*``：用例类型（positive/boundary/error/security/hallucination）
- ``risk_*``：风险等级（P0~P3）

用法::

    @case(
        layer="tool", tag="error", risk="P1",
        purpose="验证 web_search 解析失败时返回错误前缀",
        inputs="browser agent 返回非法 JSON",
        expected="返回以 Error parsing search results: 开头的字符串",
        judge="字符串前缀断言",
    )
    async def test_xxx(): ...
"""

from __future__ import annotations

from typing import Callable, TypeVar

import pytest

F = TypeVar("F", bound=Callable)

LAYER_MARKERS = {
    "unit": "layer_unit",
    "tool": "layer_tool",
    "agent": "layer_agent",
    "semantic": "layer_semantic",
    "e2e": "layer_e2e",
    "security": "layer_security",
}

TAG_MARKERS = {
    "positive": "tag_positive",
    "boundary": "tag_boundary",
    "error": "tag_error",
    "security": "tag_security",
    "hallucination": "tag_hallucination",
}

RISK_MARKERS = {
    "P0": "risk_p0",
    "P1": "risk_p1",
    "P2": "risk_p2",
    "P3": "risk_p3",
}


def case(
    *,
    layer: str,
    tag: str,
    risk: str,
    purpose: str,
    inputs: str,
    expected: str,
    judge: str,
    semantic: bool = False,
    flaky: bool = False,
) -> Callable[[F], F]:
    """为用例附加统一标签与四段式 docstring。

    Args:
        layer: ``unit/tool/agent/semantic/e2e/security`` 之一。
        tag: ``positive/boundary/error/security/hallucination`` 之一。
        risk: ``P0/P1/P2/P3`` 之一。
        purpose: 测试目的。
        inputs: 输入参数描述。
        expected: 预期行为（禁止写固定 LLM 回答文本）。
        judge: 判定方法。
        semantic: 是否依赖 LLM judge（True 时不进 CI 门禁）。
        flaky: 是否已知不稳定（需在报告中给出改造方案）。

    Raises:
        KeyError: layer/tag/risk 取值非法。
    """
    doc = (
        f"目的: {purpose}\n"
        f"输入: {inputs}\n"
        f"预期行为: {expected}\n"
        f"判定方法: {judge}"
    )
    marker_names = [LAYER_MARKERS[layer], TAG_MARKERS[tag], RISK_MARKERS[risk]]
    if semantic:
        marker_names.append("semantic")
    if flaky:
        marker_names.append("flaky")

    def decorator(func: F) -> F:
        """写入 docstring 与标签后返回原函数。"""
        func.__doc__ = doc
        setattr(func, "__case_meta__", True)
        for name in reversed(marker_names):
            func = getattr(pytest.mark, name)(func)  # type: ignore[assignment]
        return func

    return decorator
