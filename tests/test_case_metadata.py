"""用例元数据完整性守卫：每条用例必须有唯一的 layer/tag/risk 标签。"""

from __future__ import annotations

import pytest

from meta import case


@case(
    layer="unit",
    tag="positive",
    risk="P0",
    purpose="保证全量用例均带且仅带一组 layer/tag/risk 标签",
    inputs="收集到的所有 pytest 用例",
    expected="每条用例各有且仅有一个 layer_*、tag_*、risk_* 标记",
    judge="遍历 session.items 检查 marker 数量",
)
def test_every_case_has_unique_layer_tag_risk(request):
    problems = []
    for item in request.session.items:
        if not isinstance(item, pytest.Function):
            continue
        names = {marker.name for marker in item.iter_markers()}
        layers = [name for name in names if name.startswith("layer_")]
        tags = [name for name in names if name.startswith("tag_")]
        risks = [name for name in names if name.startswith("risk_")]
        if len(layers) != 1 or len(tags) != 1 or len(risks) != 1:
            problems.append((item.nodeid, layers, tags, risks))

    assert not problems, f"标签不合规用例: {problems}"


@case(
    layer="unit",
    tag="boundary",
    risk="P1",
    purpose="保证新增用例具备四段式 docstring（目的/输入/预期/判定）",
    inputs="带有 __case_meta__ 标记的用例函数",
    expected="docstring 同时包含四个字段",
    judge="字符串包含断言",
)
def test_new_cases_have_four_field_docstring(request):
    missing = []
    for item in request.session.items:
        func = getattr(item, "function", None)
        if func is None or not getattr(func, "__case_meta__", False):
            continue
        doc = func.__doc__ or ""
        if not all(key in doc for key in ("目的:", "输入:", "预期行为:", "判定方法:")):
            missing.append(item.nodeid)

    assert not missing, f"缺少四段式 docstring: {missing}"
