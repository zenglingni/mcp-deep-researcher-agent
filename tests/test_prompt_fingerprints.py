"""提示词指纹守卫。

对 7 个业务提示词 + 3 个任务/翻译模板计算 SHA-256，任何字符级改动（含空格、
缩进、空行）都会导致用例失败。指纹基线来自重构前的实现，用于保证"提示词零改动"。
"""

from __future__ import annotations

import hashlib
from typing import Callable, Dict, Tuple

import pytest

from mcp_deep_researcher import prompts

DATE = "2026-01-01"

# name -> (构建函数, 期望的 SHA-256)
PROMPT_FINGERPRINTS: Dict[str, Tuple[Callable[[], str], str]] = {
    "task_understanding": (
        lambda: prompts.build_task_understanding_prompt(current_date=DATE, last_message="topic"),
        "3a6ce1e4b837738671009d4d0d6eaf2f02271324d814314b72d22381ab6991b0",
    ),
    "data_collection": (
        lambda: prompts.build_data_collection_prompt(current_date=DATE, research_plan="plan"),
        "8c3c58bdcee4117d3257aa707f8ef8812fc457010927416721d398706acb585b",
    ),
    "data_analysis": (
        lambda: prompts.build_data_analysis_prompt(current_date=DATE, research_data=[{"k": "v"}]),
        "f00546245635df443a5275dd949926c2ba4d424c6dcb4b64730081ceaa7853c2",
    ),
    "report": (
        lambda: prompts.build_report_prompt(current_date=DATE, analysis="analysis"),
        "01da7056667ea0f14c966ec51b6252a2954da92d6dbdd8f6fc9bf6dcbda36452",
    ),
    "translation": (
        lambda: prompts.build_translation_prompt(current_date=DATE, analysis="analysis"),
        "1ed0d38fd972c35d86d0eafb7648084a459c40733b1fc84c1365744344da769c",
    ),
    "research_agent": (
        lambda: prompts.build_research_agent_prompt(
            current_date=DATE,
            topic="topic",
            depth_instruction=prompts.resolve_depth_instruction("medium"),
            output_format="markdown",
        ),
        "2dcf60c240abff40346080431d265148be8985162fbf063ba3a3eef55d83fdae",
    ),
    "source_report": (
        lambda: prompts.build_source_report_prompt(
            gathered_information="info",
            topic="topic",
            depth="medium",
            output_format="markdown",
        ),
        "356a19acc82df5b2aa0ca16d215d23e446ec3fb32375fe37c79e1d16dbf00ff7",
    ),
    "web_search_task": (
        lambda: prompts.build_web_search_task(query="q", num_results=3),
        "56d20c74369d5d613f225130ab81567dcafd3bc7b28216f4ed6c377aebd2da6a",
    ),
    "browse_url_task": (
        lambda: prompts.build_browse_url_task(url="https://example.com"),
        "7206041842b785294d02c9ad673d10605de17bdc5935f4af2b7654882f688cc8",
    ),
    "translate_prompt": (
        lambda: prompts.build_translate_prompt(text="text", target_language="zh"),
        "7ecbdc107bb06d7e426b1daa51c9db783be24166c780909908bfdee32c53a022",
    ),
}


@pytest.mark.parametrize("name", sorted(PROMPT_FINGERPRINTS))
def test_prompt_fingerprint_is_unchanged(name):
    builder, expected = PROMPT_FINGERPRINTS[name]

    actual = hashlib.sha256(builder().encode("utf-8")).hexdigest()

    assert actual == expected, f"{name} 提示词发生字符级变化"
