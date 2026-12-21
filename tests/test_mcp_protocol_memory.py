"""MCP 协议规范测试（Memory Transport，离线、真实 JSON-RPC 调用）。

覆盖：list_tools 契约、call_tool 成功路径、非法参数、未知工具。
不依赖网络与 `.env`，可进 CI 门禁。
"""

from __future__ import annotations

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

from mcp_deep_researcher import research_server
from meta import case

EXPECTED_TOOLS = {
    "web_search",
    "browse_url",
    "search_arxiv",
    "extract_article_content",
    "get_article_preview",
    "search_by_api",
    "LinkReader",
    "Translator",
}


def _client():
    """返回连接 FastMCP 底层 Server 的 Memory Transport 会话上下文。"""
    return connect(research_server.mcp._mcp_server)


@case(
    layer="tool",
    tag="positive",
    risk="P0",
    purpose="校验 MCP 服务通过协议暴露的工具集合与 schema 契约",
    inputs="Memory Transport list_tools()",
    expected="恰好 8 个工具，web_search/get_article_preview/Translator 默认值分别为 5/1000/'zh'",
    judge="工具名集合与 inputSchema.default 断言",
)
async def test_list_tools_matches_contract():
    async with _client() as session:
        await session.initialize()
        response = await session.list_tools()

    tools = {tool.name: tool for tool in response.tools}
    assert set(tools) == EXPECTED_TOOLS

    web_search_props = tools["web_search"].inputSchema["properties"]
    preview_props = tools["get_article_preview"].inputSchema["properties"]
    translator_props = tools["Translator"].inputSchema["properties"]
    assert web_search_props["num_results"]["default"] == 5
    assert preview_props["chunk_size"]["default"] == 1000
    assert translator_props["lang"]["default"] == "zh"


@case(
    layer="tool",
    tag="positive",
    risk="P0",
    purpose="校验 call_tool 成功路径返回文本内容",
    inputs="Translator(text='hi', lang='en')，翻译依赖替换为替身",
    expected="isError=False 且返回替身拼接文本 hi:en",
    judge="协议响应字段断言",
)
async def test_call_tool_success(monkeypatch):
    monkeypatch.setattr(
        research_server,
        "translate_text",
        lambda text, target_language: f"{text}:{target_language}",
    )

    async with _client() as session:
        await session.initialize()
        result = await session.call_tool("Translator", {"text": "hi", "lang": "en"})

    assert result.isError is False
    assert result.content[0].text == "hi:en"


@case(
    layer="tool",
    tag="error",
    risk="P1",
    purpose="校验非法参数在协议层被拒绝且返回可诊断信息",
    inputs="Translator 缺少必填参数 text",
    expected="isError=True，错误信息包含 Field required",
    judge="协议响应 isError 与文本包含断言",
)
async def test_call_tool_invalid_params():
    async with _client() as session:
        await session.initialize()
        result = await session.call_tool("Translator", {})

    assert result.isError is True
    assert "Field required" in result.content[0].text


@case(
    layer="tool",
    tag="error",
    risk="P1",
    purpose="校验未知工具调用返回协议级错误而不是进程崩溃",
    inputs="工具名 not_exist",
    expected="isError=True，错误信息包含 Unknown tool",
    judge="协议响应 isError 与文本包含断言",
)
async def test_call_unknown_tool():
    async with _client() as session:
        await session.initialize()
        result = await session.call_tool("not_exist", {})

    assert result.isError is True
    assert "Unknown tool" in result.content[0].text


@case(
    layer="tool",
    tag="error",
    risk="P2",
    purpose="校验工具内部异常经协议返回 isError 而非中断会话",
    inputs="search_arxiv 依赖抛 RuntimeError，max_results=1",
    expected="isError=True 且会话仍可用（后续 list_tools 成功）",
    judge="isError 断言 + 会话复用",
)
async def test_tool_exception_is_reported_and_session_survives(monkeypatch):
    def boom(query, max_results):
        raise RuntimeError("arxiv down")

    monkeypatch.setattr(research_server, "get_articles_content", boom)

    async with _client() as session:
        await session.initialize()
        result = await session.call_tool("search_arxiv", {"query": "mcp", "max_results": 1})
        tools_after = await session.list_tools()

    assert result.isError is True
    assert len(tools_after.tools) == len(EXPECTED_TOOLS)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
