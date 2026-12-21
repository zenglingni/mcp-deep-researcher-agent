"""research_server 模块测试：解析纯函数、Arxiv 模型与工具委托。"""

from __future__ import annotations

import json
import sys
import types
from datetime import datetime

import pytest

from mcp_deep_researcher import research_server


class FakeArxivLink:
    def __init__(self, href: str) -> None:
        self.href = href

    def __str__(self) -> str:
        return self.href


class FakeArxivResult:
    def __init__(self, title: str, summary: str, published: datetime, links) -> None:
        self.title = title
        self.summary = summary
        self.published = published
        self.links = links


class FakeBrowserAgent:
    def __init__(self, result) -> None:
        self.result = result
        self.max_steps = None

    async def run(self, max_steps: int):
        self.max_steps = max_steps
        return self.result


def test_parse_search_results_parses_and_slices():
    raw = json.dumps([
        {"title": "A", "url": "https://a", "content": "ca", "source": "s"},
        {"url": "https://b"},
        {"title": "C", "url": "https://c", "content": "cc", "source": "s"},
    ])

    results = research_server.parse_search_results(raw, 2)

    assert len(results) == 2
    assert results[0].title == "A"
    assert results[1].title == "Untitled"
    assert results[1].content == ""
    assert results[1].source == "web search"


def test_parse_search_results_returns_empty_for_non_list_input():
    assert research_server.parse_search_results({"x": 1}, 5) == []
    assert research_server.parse_search_results("no json here", 5) == []
    assert research_server.parse_search_results("   ", 5) == []
    assert research_server.parse_search_results(None, 5) == []


def test_parse_search_results_invalid_json_raises():
    with pytest.raises(json.JSONDecodeError):
        research_server.parse_search_results("[{bad json]", 5)


def test_format_search_results_uses_separator_and_preview():
    result = research_server.SearchResult(title="T", url="u", content="x" * 600, source="s")

    text = research_server.format_search_results([result])

    assert text.startswith("Title: T\nURL: u\nSource: s\n\nContent:\n")
    assert ("x" * research_server.SEARCH_RESULT_PREVIEW_CHARS) + "...\n" in text
    assert ("x" * (research_server.SEARCH_RESULT_PREVIEW_CHARS + 1)) not in text

    combined = research_server.format_search_results([result, result])
    assert combined.count(research_server.SEARCH_RESULT_SEPARATOR) == 1


def test_article_from_arxiv_result_extracts_pdf_link():
    raw = FakeArxivResult(
        title="Paper",
        summary="line1\nline2\nline3\nline4",
        published=datetime(2024, 1, 2),
        links=[FakeArxivLink("https://arxiv.org/abs/123"), FakeArxivLink("https://arxiv.org/pdf/123")],
    )

    article = research_server.Article.from_arxiv_result(raw)

    assert article.pdf_link == "https://arxiv.org/pdf/123"
    assert article.published_date == "2024-01-02"
    assert str(article) == (
        "Title: Paper\nDate: 2024-01-02\nPDF Url: https://arxiv.org/pdf/123\n\n"
        "line1\nline2\nline3\n[...]"
    )


def test_article_from_arxiv_result_without_pdf_link():
    raw = FakeArxivResult(
        title="Paper",
        summary="s",
        published=datetime(2024, 1, 2),
        links=[FakeArxivLink("https://arxiv.org/abs/123")],
    )

    assert research_server.Article.from_arxiv_result(raw).pdf_link is None


def test_get_articles_content_filters_articles_without_pdf(monkeypatch):
    with_pdf = FakeArxivResult(
        title="with-pdf",
        summary="s",
        published=datetime(2024, 1, 2),
        links=[FakeArxivLink("https://arxiv.org/pdf/1")],
    )
    without_pdf = FakeArxivResult(
        title="without-pdf",
        summary="s",
        published=datetime(2024, 1, 2),
        links=[],
    )

    class FakeClient:
        def results(self, search):
            return [with_pdf, without_pdf]

    monkeypatch.setattr(research_server.arxiv, "Client", lambda: FakeClient())

    articles = research_server.get_articles_content("query", 5)

    assert [article.title for article in articles] == ["with-pdf"]


def test_first_lines_returns_first_chunk_and_keeps_index_error():
    text = " ".join(["token"] * 5000)

    first = research_server.first_lines(text, 100)

    assert first
    assert len(first) < len(text)
    # 保持原实现行为：空文本调用 split_text(...)[0] 会抛 IndexError
    with pytest.raises(IndexError):
        research_server.first_lines("", 100)


async def test_web_search_formats_browser_result(monkeypatch):
    agent = FakeBrowserAgent(
        json.dumps([{"title": "A", "url": "https://a", "content": "c", "source": "s"}])
    )
    captured = {}

    def fake_create(task):
        captured["task"] = task
        return agent

    monkeypatch.setattr(research_server, "create_browser_agent", fake_create)

    result = await research_server.web_search("mcp", 1)

    assert "Title: A" in result
    assert "https://a" in result
    assert agent.max_steps == research_server.BROWSER_AGENT_MAX_STEPS
    assert "mcp" in captured["task"]
    assert "Find 1 high-quality sources" in captured["task"]


async def test_web_search_returns_empty_for_non_json_result(monkeypatch):
    monkeypatch.setattr(
        research_server, "create_browser_agent", lambda task: FakeBrowserAgent("plain text")
    )

    assert await research_server.web_search("mcp", 1) == ""


async def test_web_search_wraps_parse_error(monkeypatch):
    monkeypatch.setattr(
        research_server, "create_browser_agent", lambda task: FakeBrowserAgent("[invalid json")
    )

    result = await research_server.web_search("mcp", 1)

    assert result.startswith("Error parsing search results: ")
    assert "Raw result: [invalid json" in result


async def test_browse_url_returns_agent_result(monkeypatch):
    captured = {}

    def fake_create(task):
        captured["task"] = task
        return FakeBrowserAgent("page content")

    monkeypatch.setattr(research_server, "create_browser_agent", fake_create)

    assert await research_server.browse_url("https://example.com") == "page content"
    assert "https://example.com" in captured["task"]


async def test_article_tools_strip_content(monkeypatch):
    monkeypatch.setattr(research_server, "get_article_content_str", lambda url: "  body  ")

    assert await research_server.get_article_content("https://pdf") == "body"
    assert await research_server.get_article_first_lines("https://pdf", 10) == "body"


async def test_tools_delegate_to_dependencies(monkeypatch):
    monkeypatch.setattr(
        research_server,
        "translate_text",
        lambda text, target_language: f"{text}|{target_language}",
    )
    monkeypatch.setattr(research_server, "read_link", lambda url: f"read:{url}")
    monkeypatch.setattr(research_server, "search_by_tavily", lambda q: f"search:{q}")

    assert await research_server.translator("hi", "en") == "hi|en"
    assert await research_server.translator("hi") == "hi|zh"
    assert await research_server.link_reader("u") == "read:u"
    assert await research_server.search_by_api_tool("q") == "search:q"


def test_tool_contract_is_registered_with_expected_schema():
    tools = {tool.name: tool for tool in research_server.mcp._tool_manager.list_tools()}

    assert sorted(tools) == sorted([
        "web_search",
        "browse_url",
        "search_arxiv",
        "extract_article_content",
        "get_article_preview",
        "search_by_api",
        "LinkReader",
        "Translator",
    ])
    assert tools["web_search"].parameters["properties"]["num_results"]["default"] == 5
    assert tools["get_article_preview"].parameters["properties"]["chunk_size"]["default"] == 1000
    assert tools["Translator"].parameters["properties"]["lang"]["default"] == "zh"


def test_create_browser_agent_uses_lazy_import_and_browser_model(monkeypatch):
    captured = {}

    class FakeAgent:
        def __init__(self, task=None, llm=None):
            captured.update(task=task, llm=llm)

    monkeypatch.setitem(sys.modules, "browser_use", types.SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setenv("Doubao_Seed_16", "browser-endpoint")
    monkeypatch.setenv("OPENAI_API_KEY", "key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/api/v3")
    research_server.get_browser_llm.cache_clear()

    try:
        agent = research_server.create_browser_agent("task-x")

        assert isinstance(agent, FakeAgent)
        assert captured["task"] == "task-x"
        assert captured["llm"] is not None
    finally:
        research_server.get_browser_llm.cache_clear()


async def test_get_articles_tool_formats_and_joins(monkeypatch):
    articles = [
        research_server.Article(title="A", summary="s1\ns2", published_date="2024-01-02", pdf_link="p1"),
        research_server.Article(title="B", summary="s1", published_date="2024-01-03", pdf_link="p2"),
    ]
    monkeypatch.setattr(research_server, "get_articles_content", lambda query, n: articles)

    result = await research_server.get_articles("query", 2)

    assert result.startswith("Title: A")
    assert result.count(research_server.ARTICLE_SEPARATOR) == 1
    assert "Title: B" in result


def test_get_article_content_str_delegates_to_docling(monkeypatch):
    class FakeDocument:
        def export_to_markdown(self):
            return "# markdown"

    class FakeConverter:
        def convert(self, url):
            assert url == "https://pdf"
            return types.SimpleNamespace(document=FakeDocument())

    fake_docling = types.ModuleType("docling")
    fake_document_converter = types.ModuleType("docling.document_converter")
    fake_document_converter.DocumentConverter = FakeConverter
    fake_docling.document_converter = fake_document_converter

    monkeypatch.setitem(sys.modules, "docling", fake_docling)
    monkeypatch.setitem(sys.modules, "docling.document_converter", fake_document_converter)

    assert research_server.get_article_content_str("https://pdf") == "# markdown"

