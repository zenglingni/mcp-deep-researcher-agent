"""提示词测试：锁定原文缩进、日期注入与深度兜底。"""

from __future__ import annotations

from mcp_deep_researcher.prompts import (
    DEPTH_INSTRUCTIONS,
    build_data_analysis_prompt,
    build_data_collection_prompt,
    build_report_prompt,
    build_research_agent_prompt,
    build_source_report_prompt,
    build_task_understanding_prompt,
    build_translation_prompt,
    resolve_depth_instruction,
)

DATE = "2026-01-01"


def test_task_understanding_prompt_keeps_original_layout():
    prompt = build_task_understanding_prompt(current_date=DATE, last_message="量子计算")

    assert prompt.startswith(f"\n        Current Date: {DATE}\n        ----------------------------\n")
    assert "\n        量子计算\n" in prompt
    # 原文末尾保留 8 空格缩进且没有多余换行
    assert prompt.endswith("\n        ")
    assert prompt.count("Current Date") == 1


def test_graph_prompts_inject_inputs():
    assert "my-plan" in build_data_collection_prompt(current_date=DATE, research_plan="my-plan")
    assert "data-x" in build_data_analysis_prompt(current_date=DATE, research_data="data-x")
    assert "analysis-y" in build_report_prompt(current_date=DATE, analysis="analysis-y")
    assert "analysis-y" in build_translation_prompt(current_date=DATE, analysis="analysis-y")

    for prompt in (
        build_data_collection_prompt(current_date=DATE, research_plan="p"),
        build_data_analysis_prompt(current_date=DATE, research_data="d"),
        build_report_prompt(current_date=DATE, analysis="a"),
        build_translation_prompt(current_date=DATE, analysis="a"),
    ):
        assert f"Current Date: {DATE}" in prompt


def test_resolve_depth_instruction():
    assert resolve_depth_instruction("shallow") == DEPTH_INSTRUCTIONS["shallow"]
    assert resolve_depth_instruction("deep") == DEPTH_INSTRUCTIONS["deep"]
    # 未知值与缺省值均回落 medium（保持原 dict.get 语义）
    assert resolve_depth_instruction("unknown") == DEPTH_INSTRUCTIONS["medium"]
    assert resolve_depth_instruction(None) == DEPTH_INSTRUCTIONS["medium"]


def test_research_agent_prompt_contains_steps_and_format():
    prompt = build_research_agent_prompt(
        current_date=DATE,
        topic="MCP",
        depth_instruction=DEPTH_INSTRUCTIONS["deep"],
        output_format="markdown",
    )

    assert prompt.startswith(f"\n            Current Date: {DATE}")
    assert "research the following topic: MCP" in prompt
    assert DEPTH_INSTRUCTIONS["deep"] in prompt
    assert "`web_search`" in prompt and "`LinkReader`" in prompt
    assert "in markdown format" in prompt
    assert prompt.endswith("\n            ")


def test_source_report_prompt_has_no_date_and_keeps_blank_lines():
    prompt = build_source_report_prompt(
        gathered_information="INFO",
        topic="MCP",
        depth=None,
        output_format="text",
    )

    assert "Current Date" not in prompt
    assert "--- START OF RESEARCH INFORMATION ---\n            INFO\n" in prompt
    assert "Topic: MCP" in prompt
    # 原实现中 depth 为 None 时直接字符串化为 None
    assert "Depth: None" in prompt
    assert "Format: text" in prompt
    assert "\n\n            And the original research request:" in prompt
    assert prompt.endswith("\n            ")
