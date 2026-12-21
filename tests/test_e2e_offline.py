"""E2E 离线闭环层：输入 → ReAct + 工具 → 报告流 → 尾包。

优先使用受控模型替身，保证块序列与元数据完全确定可复现。
"""

from __future__ import annotations

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

from fakes import FakeAgent, FakeChatModel, FakeMCPClient
from mcp_deep_researcher.research_service import stream_research
from meta import case

END_MARKER = "\nENDOFTEXTSTREAM\n"


def _stream_kwargs(chunks, agent=None, tools=None):
    """构造 stream_research 的最小注入参数。"""
    return {
        "topic": "MCP",
        "depth": "deep",
        "output_format": "markdown",
        "model": agent or FakeChatModel(stream_chunks=chunks),
        "mcp_client_factory": lambda: FakeMCPClient(tools or []),
        "agent_factory": lambda model, tool_list: FakeAgent(
            {"messages": [type("M", (), {"type": "tool", "content": "https://example.com/a"})()]}
        ),
        "today": "2026-01-01",
    }


@case(
    layer="e2e",
    tag="positive",
    risk="P0",
    purpose="校验离线全链路：取数 → 报告流 → 引用源尾包",
    inputs="FakeAgent 返回含 URL 的工具消息，报告模型输出两段文本",
    expected="正文块按序输出，尾包 JSON report_complete=true 且 sources 含该 URL",
    judge="块序列与 JSON 字段断言",
)
async def test_offline_end_to_end_stream():
    kwargs = _stream_kwargs(["# 报告", "\n正文"])

    chunks = [chunk async for chunk in stream_research(**kwargs)]

    assert chunks[0] == "# 报告"
    assert chunks[1] == "\n正文"
    assert chunks[2].startswith(END_MARKER)
    payload = json.loads(chunks[2][len(END_MARKER):])
    assert payload == {"report_complete": True, "sources": [{"url": "https://example.com/a"}]}


@case(
    layer="e2e",
    tag="boundary",
    risk="P1",
    purpose="校验工具无输出时的兜底闭环",
    inputs="FakeAgent 返回空消息列表，报告模型输出一段文本",
    expected="报告提示词包含固定兜底文案，sources 为空列表",
    judge="提示词包含断言 + 尾包 JSON",
)
async def test_offline_end_to_end_without_tool_output():
    model = FakeChatModel(stream_chunks=["report"])
    kwargs = _stream_kwargs(["report"], agent=model)
    kwargs["agent_factory"] = lambda m, t: FakeAgent({"messages": []})

    chunks = [chunk async for chunk in stream_research(**kwargs)]

    prompt = model.stream_prompts[0]
    assert "No information was gathered by the agent." in prompt
    payload = json.loads(chunks[-1][len(END_MARKER):])
    assert payload["sources"] == []


@case(
    layer="e2e",
    tag="error",
    risk="P0",
    purpose="校验 MCP 客户端创建失败时只输出流内错误包",
    inputs="mcp_client_factory 抛 RuntimeError('mcp down')",
    expected="唯一输出为 {'error': 'mcp down', 'sources': []}",
    judge="精确 JSON 断言",
)
async def test_offline_end_to_end_error_payload():
    def boom():
        raise RuntimeError("mcp down")

    kwargs = _stream_kwargs(["unused"])
    kwargs["mcp_client_factory"] = boom

    chunks = [chunk async for chunk in stream_research(**kwargs)]

    assert chunks == ['{"error": "mcp down", "sources": []}']


@case(
    layer="e2e",
    tag="positive",
    risk="P0",
    purpose="校验真实 create_react_agent 与流式报告的组合闭环",
    inputs="FakeToolCallingModel 调用真实 search 工具，报告模型输出文本",
    expected="工具真实执行、报告流输出、尾包来源包含工具返回 URL",
    judge="副作用 + 块序列断言",
)
async def test_offline_end_to_end_with_real_react_agent():
    tool_calls = []

    @tool
    def search_tool(query: str) -> str:
        """搜索并返回链接。"""
        tool_calls.append(query)
        return "https://example.com/from-tool"

    from fakes import FakeToolCallingModel

    agent_model = FakeToolCallingModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "search_tool", "args": {"query": "mcp"}, "id": "c1"}],
            ),
            AIMessage(content="gathered"),
        ]
    )
    report_model = FakeChatModel(stream_chunks=["final report"])

    chunks = [
        chunk
        async for chunk in stream_research(
            topic="MCP",
            depth="shallow",
            output_format="markdown",
            model=report_model,
            mcp_client_factory=lambda: FakeMCPClient([search_tool]),
            agent_factory=lambda model, tools: create_react_agent(agent_model, tools),
            today="2026-01-01",
        )
    ]

    assert tool_calls == ["mcp"]
    payload = json.loads(chunks[-1][len(END_MARKER):])
    assert payload["sources"] == [{"url": "https://example.com/from-tool"}]


@case(
    layer="e2e",
    tag="positive",
    risk="P1",
    purpose="校验 HTTP /research 端点契约（依赖可用时执行）",
    inputs="httpx ASGITransport + 替身模型/MCP/代理",
    expected="200、text/plain、正文 + ENDOFTEXTSTREAM + sources",
    judge="状态码/媒体类型/协议标记断言",
)
async def test_http_endpoint_end_to_end(monkeypatch):
    try:
        from mcp_deep_researcher import client_server
    except Exception as exc:  # pragma: no cover - 依赖冲突环境
        pytest.skip(f"client_server 当前不可导入: {exc}")

    httpx = pytest.importorskip("httpx")

    monkeypatch.setattr(client_server, "get_research_model", lambda: FakeChatModel(stream_chunks=["http report"]))
    monkeypatch.setattr(client_server, "create_mcp_client", lambda: FakeMCPClient([]))
    monkeypatch.setattr(
        client_server,
        "create_agent",
        lambda model, tools: FakeAgent({"messages": []}),
    )

    transport = httpx.ASGITransport(app=client_server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/research",
            json={"topic": "MCP", "depth": "deep", "format": "markdown"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "http report" in body
    assert END_MARKER in body
    payload = json.loads(body.split(END_MARKER)[1])
    assert payload == {"report_complete": True, "sources": []}
