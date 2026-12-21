"""research_service 模块测试：流式协议、引用源抽取与异常兜底。"""

from __future__ import annotations

import json

import pytest

from fakes import FakeAgent, FakeChatModel, FakeMCPClient, FakeMessage
from mcp_deep_researcher.prompts import DEPTH_INSTRUCTIONS
from mcp_deep_researcher.research_service import (
    END_OF_TEXT_STREAM_MARKER,
    NO_INFORMATION_FALLBACK,
    RESEARCH_RECURSION_LIMIT,
    build_error_payload,
    build_stream_metadata,
    extract_source_urls,
    extract_tool_output,
    stream_research,
)

DATE = "2026-01-01"


async def collect(async_iterator):
    return [chunk async for chunk in async_iterator]


def build_factories(agent):
    calls = []

    def agent_factory(model, tools):
        calls.append((model, tools))
        return agent

    return agent_factory, calls


def test_extract_tool_output_joins_tool_messages():
    messages = [
        FakeMessage("tool", "first"),
        FakeMessage("ai", "ignored"),
        FakeMessage("tool", "second"),
        FakeMessage("tool", ""),
    ]
    assert extract_tool_output(messages) == "first\nsecond"


def test_extract_tool_output_falls_back_when_no_tool_messages():
    assert extract_tool_output([FakeMessage("ai", "text")]) == NO_INFORMATION_FALLBACK
    assert extract_tool_output([]) == NO_INFORMATION_FALLBACK


def test_extract_source_urls_dedupes_and_keeps_order():
    sources = extract_source_urls("see https://a.com and https://b.com", "https://a.com again")

    assert sources == [{"url": "https://a.com"}, {"url": "https://b.com"}]


def test_build_stream_metadata_keeps_protocol_format():
    payload = build_stream_metadata([{"url": "https://a.com"}])

    assert payload == (
        '\nENDOFTEXTSTREAM\n{"report_complete": true, "sources": [{"url": "https://a.com"}]}'
    )
    assert payload.startswith(END_OF_TEXT_STREAM_MARKER)


def test_build_error_payload_keeps_protocol_format():
    assert build_error_payload(RuntimeError("boom")) == '{"error": "boom", "sources": []}'


async def test_stream_research_emits_text_then_metadata():
    model = FakeChatModel(stream_chunks=["Hello", "", " world"])
    agent = FakeAgent({"messages": [FakeMessage("tool", "see https://a.com/x"), FakeMessage("ai", "ignored")]})
    agent_factory, calls = build_factories(agent)

    chunks = await collect(
        stream_research(
            topic="MCP",
            depth="deep",
            output_format="markdown",
            model=model,
            mcp_client_factory=lambda: FakeMCPClient(["tool-1"]),
            agent_factory=agent_factory,
            today=DATE,
        )
    )

    assert chunks[:-1] == ["Hello", " world"]
    payload = chunks[-1]
    assert payload.startswith(END_OF_TEXT_STREAM_MARKER)
    assert json.loads(payload[len(END_OF_TEXT_STREAM_MARKER):]) == {
        "report_complete": True,
        "sources": [{"url": "https://a.com/x"}],
    }

    assert calls[0][1] == ["tool-1"]
    research_prompt = agent.calls[0][0]["messages"]
    assert f"Current Date: {DATE}" in research_prompt
    assert DEPTH_INSTRUCTIONS["deep"] in research_prompt
    assert agent.calls[0][1] == {"recursion_limit": RESEARCH_RECURSION_LIMIT}
    assert "Topic: MCP" in model.stream_prompts[0]


async def test_stream_research_unknown_depth_falls_back_to_medium():
    model = FakeChatModel(stream_chunks=["ok"])
    agent = FakeAgent({"messages": [FakeMessage("tool", "info")]})
    agent_factory, _ = build_factories(agent)

    await collect(
        stream_research(
            topic="MCP",
            depth="unknown-depth",
            output_format="text",
            model=model,
            mcp_client_factory=lambda: FakeMCPClient(),
            agent_factory=agent_factory,
            today=DATE,
        )
    )

    research_prompt = agent.calls[0][0]["messages"]
    assert DEPTH_INSTRUCTIONS["medium"] in research_prompt
    report_prompt = model.stream_prompts[0]
    # 原始 depth 值原样透传到报告提示词
    assert "Depth: unknown-depth" in report_prompt
    assert "Format: text" in report_prompt


async def test_stream_research_uses_fallback_when_agent_gathers_nothing():
    model = FakeChatModel(stream_chunks=["report"])
    agent = FakeAgent({"messages": [FakeMessage("ai", "no tools used")]})
    agent_factory, _ = build_factories(agent)

    chunks = await collect(
        stream_research(
            topic="MCP",
            depth="shallow",
            output_format="markdown",
            model=model,
            mcp_client_factory=lambda: FakeMCPClient(),
            agent_factory=agent_factory,
            today=DATE,
        )
    )

    assert NO_INFORMATION_FALLBACK in model.stream_prompts[0]
    assert json.loads(chunks[-1][len(END_OF_TEXT_STREAM_MARKER):]) == {
        "report_complete": True,
        "sources": [],
    }


async def test_stream_research_collects_sources_from_report_too():
    model = FakeChatModel(stream_chunks=["https://a.com https://c.com"])
    agent = FakeAgent({"messages": [FakeMessage("tool", "https://a.com https://b.com")]})
    agent_factory, _ = build_factories(agent)

    chunks = await collect(
        stream_research(
            topic="MCP",
            depth="shallow",
            output_format="markdown",
            model=model,
            mcp_client_factory=lambda: FakeMCPClient(),
            agent_factory=agent_factory,
            today=DATE,
        )
    )

    metadata = json.loads(chunks[-1][len(END_OF_TEXT_STREAM_MARKER):])
    assert metadata["sources"] == [
        {"url": "https://a.com"},
        {"url": "https://b.com"},
        {"url": "https://c.com"},
    ]


async def test_stream_research_yields_error_payload_instead_of_raising():
    def boom():
        raise RuntimeError("boom")

    chunks = await collect(
        stream_research(
            topic="MCP",
            depth="shallow",
            output_format="markdown",
            model=FakeChatModel(),
            mcp_client_factory=boom,
            agent_factory=lambda model, tools: FakeAgent(),
            today=DATE,
        )
    )

    assert chunks == ['{"error": "boom", "sources": []}']


async def test_stream_research_error_from_agent_is_caught():
    class BrokenAgent:
        async def ainvoke(self, payload, config=None):
            raise ValueError("agent failed")

    chunks = await collect(
        stream_research(
            topic="MCP",
            depth="shallow",
            output_format="markdown",
            model=FakeChatModel(),
            mcp_client_factory=lambda: FakeMCPClient(),
            agent_factory=lambda model, tools: BrokenAgent(),
            today=DATE,
        )
    )

    assert chunks == ['{"error": "agent failed", "sources": []}']


@pytest.mark.parametrize("depth", [None, "", "SHALLOW", "medium "])
async def test_stream_research_depth_variants_never_raise(depth):
    model = FakeChatModel(stream_chunks=["ok"])
    agent = FakeAgent({"messages": []})
    agent_factory, _ = build_factories(agent)

    chunks = await collect(
        stream_research(
            topic="MCP",
            depth=depth,
            output_format="markdown",
            model=model,
            mcp_client_factory=lambda: FakeMCPClient(),
            agent_factory=agent_factory,
            today=DATE,
        )
    )

    assert chunks[0] == "ok"
    assert DEPTH_INSTRUCTIONS["medium"] in agent.calls[0][0]["messages"]
