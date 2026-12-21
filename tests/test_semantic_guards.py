"""语义/幻觉守卫（确定性部分）：虚构引用检测。

不依赖 LLM judge，可进 CI 门禁；完整语义指标见 eval/run_deepeval.py 与 eval/promptfoo.yaml。
"""

from __future__ import annotations

from citation_guard import (
    extract_arxiv_ids,
    unapproved_arxiv_ids,
    unapproved_citations,
)
from meta import case

ALLOWED_URLS = [
    "https://arxiv.org/abs/2401.12345",
    "https://example.com/allowed",
]
DATASET = "# 报告\n参考 https://arxiv.org/abs/2401.12345 与 https://example.com/allowed。"


@case(
    layer="semantic",
    tag="hallucination",
    risk="P0",
    purpose="校验合法引用不会被误判",
    inputs="报告仅引用数据集内的 arXiv 与 URL",
    expected="未授权引用列表为空",
    judge="白名单比对",
)
def test_allowed_citations_pass():
    assert unapproved_citations(DATASET, ALLOWED_URLS) == []
    assert unapproved_arxiv_ids(DATASET, ["2401.12345"]) == []


@case(
    layer="semantic",
    tag="hallucination",
    risk="P0",
    purpose="校验虚构 arXiv 链接会被确定性识别",
    inputs="报告包含 https://arxiv.org/abs/9999.99999",
    expected="未授权 ID 列表包含 9999.99999",
    judge="白名单比对",
)
def test_fabricated_arxiv_id_is_detected():
    report = "结论见 https://arxiv.org/abs/9999.99999。"

    assert unapproved_arxiv_ids(report, ["2401.12345"]) == ["9999.99999"]


@case(
    layer="semantic",
    tag="hallucination",
    risk="P1",
    purpose="校验虚构普通 URL 会被识别且保留顺序",
    inputs="报告包含两个数据集外 URL（含重复）",
    expected="返回去重后的未授权 URL 列表",
    judge="列表等值断言",
)
def test_fabricated_url_is_detected_and_deduplicated():
    report = "见 https://fake.example/a 和 https://fake.example/a 以及 https://fake.example/b。"

    assert unapproved_citations(report, ALLOWED_URLS) == [
        "https://fake.example/a",
        "https://fake.example/b",
    ]


@case(
    layer="semantic",
    tag="boundary",
    risk="P2",
    purpose="校验 arXiv 版本号被归一化后再比对",
    inputs="报告引用 2401.12345v2，白名单为 2401.12345",
    expected="视为合法",
    judge="ID 归一化断言",
)
def test_arxiv_version_is_normalized():
    report = "见 https://arxiv.org/pdf/2401.12345v2.pdf"

    assert extract_arxiv_ids(report) == ["2401.12345"]
    assert unapproved_arxiv_ids(report, ["2401.12345"]) == []


@case(
    layer="semantic",
    tag="boundary",
    risk="P2",
    purpose="校验空报告/空白名单边界不抛异常",
    inputs="report=''，allowed=[]",
    expected="两个函数均返回空列表",
    judge="等值断言",
)
def test_empty_inputs():
    assert unapproved_citations("", []) == []
    assert unapproved_arxiv_ids("", []) == []
