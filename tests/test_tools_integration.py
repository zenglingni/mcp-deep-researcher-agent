"""MCP 工具集成层测试：8 个工具 × 入参/异常/超时/错误格式/脱敏。"""

from __future__ import annotations

import json
from urllib.error import URLError

import pytest

from mcp_deep_researcher import read_link as read_link_module
from mcp_deep_researcher import research_server as rs
from meta import case


class FakeBrowserAgent:
    """browser-use Agent 替身。"""

    def __init__(self, result):
        self.result = result
        self.max_steps = None

    async def run(self, max_steps: int):
        self.max_steps = max_steps
        return self.result


def patch_browser_agent(monkeypatch, result) -> dict:
    """把 create_browser_agent 替换为返回固定结果的替身，并返回捕获字典。"""
    captured = {}

    def fake_create(task: str):
        captured["task"] = task
        return FakeBrowserAgent(result)

    monkeypatch.setattr(rs, "create_browser_agent", fake_create)
    return captured


# ---------------------------------------------------------------------------
# 入参合法性
# ---------------------------------------------------------------------------


@case(
    layer="tool",
    tag="positive",
    risk="P1",
    purpose="校验 web_search 正常入参的结构化返回",
    inputs="query='mcp', num_results=2，Agent 返回两条 JSON",
    expected="返回字符串包含 Title/URL/Source 字段且按分隔符拼接",
    judge="字段与分隔符断言",
)
async def test_web_search_valid_input(monkeypatch):
    payload = json.dumps([
        {"title": "A", "url": "https://a", "content": "ca", "source": "s"},
        {"title": "B", "url": "https://b", "content": "cb", "source": "s"},
    ])
    captured = patch_browser_agent(monkeypatch, payload)

    result = await rs.web_search("mcp", 2)

    assert "Title: A" in result and "Title: B" in result
    assert "mcp" in captured["task"]


@case(
    layer="tool",
    tag="boundary",
    risk="P2",
    purpose="校验 num_results=0 时返回空串且不抛异常",
    inputs="query='mcp', num_results=0，Agent 返回一条结果",
    expected="返回空字符串",
    judge="等值断言",
)
async def test_web_search_zero_results(monkeypatch):
    patch_browser_agent(monkeypatch, json.dumps([{"title": "A", "url": "https://a"}]))

    assert await rs.web_search("mcp", 0) == ""


@case(
    layer="tool",
    tag="boundary",
    risk="P2",
    purpose="校验 num_results 为负数时保持现有切片行为",
    inputs="query='mcp', num_results=-1，Agent 返回两条结果",
    expected="返回两条中的前一条（Python 负切片既有行为）",
    judge="返回条数断言",
)
async def test_web_search_negative_results(monkeypatch):
    payload = json.dumps([
        {"title": "A", "url": "https://a"},
        {"title": "B", "url": "https://b"},
    ])
    patch_browser_agent(monkeypatch, payload)

    result = await rs.web_search("mcp", -1)

    assert "Title: A" in result
    assert "Title: B" not in result


@case(
    layer="tool",
    tag="boundary",
    risk="P2",
    purpose="校验 search_arxiv 将 max_results=0 原样透传给依赖",
    inputs="query='mcp', max_results=0，依赖替换为捕获替身",
    expected="依赖收到 (query, 0)，返回空串",
    judge="调用参数断言",
)
async def test_search_arxiv_zero_results(monkeypatch):
    captured = {}

    def fake_get_articles(query, max_results):
        captured["args"] = (query, max_results)
        return []

    monkeypatch.setattr(rs, "get_articles_content", fake_get_articles)

    result = await rs.get_articles("mcp", 0)

    assert captured["args"] == ("mcp", 0)
    assert result == ""


@case(
    layer="tool",
    tag="boundary",
    risk="P2",
    purpose="校验 Translator 缺省 lang 使用 zh",
    inputs="text='hello'（不传 lang），翻译依赖替换为替身",
    expected="替身收到 target_language='zh'",
    judge="调用参数断言",
)
async def test_translator_default_language(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        rs,
        "translate_text",
        lambda text, target_language: captured.update(text=text, lang=target_language) or "ok",
    )

    assert await rs.translator("hello") == "ok"
    assert captured == {"text": "hello", "lang": "zh"}


# ---------------------------------------------------------------------------
# 异常与错误格式
# ---------------------------------------------------------------------------


@case(
    layer="tool",
    tag="error",
    risk="P1",
    purpose="校验 web_search 解析失败时的错误前缀与原文回显",
    inputs="Agent 返回 '[invalid json'",
    expected="以 'Error parsing search results: ' 开头并包含 Raw result",
    judge="前缀与包含断言",
)
async def test_web_search_parse_error_prefix(monkeypatch):
    patch_browser_agent(monkeypatch, "[invalid json")

    result = await rs.web_search("mcp", 1)

    assert result.startswith("Error parsing search results: ")
    assert "Raw result: [invalid json" in result


@case(
    layer="tool",
    tag="error",
    risk="P1",
    purpose="校验 LinkReader 对读取异常返回固定错误前缀",
    inputs="urlopen 抛 URLError('dns fail')",
    expected="返回 'Error reading URL: ...'",
    judge="前缀断言",
)
async def test_link_reader_urlerror_prefix(monkeypatch):
    def boom(url):
        raise URLError("dns fail")

    monkeypatch.setattr(read_link_module, "urlopen", boom)

    result = await rs.link_reader("https://example.com")

    assert result.startswith("Error reading URL: ")


@case(
    layer="tool",
    tag="error",
    risk="P2",
    purpose="校验 LinkReader 对非网络异常返回 Unexpected error 前缀",
    inputs="urlopen 抛 ValueError('bad')",
    expected="返回 'Unexpected error: bad'",
    judge="等值断言",
)
async def test_link_reader_unexpected_error(monkeypatch):
    def boom(url):
        raise ValueError("bad")

    monkeypatch.setattr(read_link_module, "urlopen", boom)

    assert await rs.link_reader("https://example.com") == "Unexpected error: bad"


@case(
    layer="tool",
    tag="error",
    risk="P1",
    purpose="校验缺失搜索密钥时抛 KeyError 而非静默空结果",
    inputs="未设置 TAVILY_API_KEY",
    expected="KeyError('TAVILY_API_KEY')",
    judge="异常类型与 args 断言",
)
async def test_search_by_api_missing_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    with pytest.raises(KeyError) as exc_info:
        await rs.search_by_api_tool("mcp")

    assert exc_info.value.args == ("TAVILY_API_KEY",)


@case(
    layer="tool",
    tag="error",
    risk="P2",
    purpose="校验 Arxiv 依赖异常向调用方传播（当前无兜底）",
    inputs="get_articles_content 抛 RuntimeError",
    expected="RuntimeError 原样抛出",
    judge="pytest.raises",
)
async def test_search_arxiv_dependency_error(monkeypatch):
    def boom(query, max_results):
        raise RuntimeError("arxiv down")

    monkeypatch.setattr(rs, "get_articles_content", boom)

    with pytest.raises(RuntimeError, match="arxiv down"):
        await rs.get_articles("mcp", 1)


# ---------------------------------------------------------------------------
# 超时场景（当前无显式超时配置，验证传播/兜底语义）
# ---------------------------------------------------------------------------


@case(
    layer="tool",
    tag="error",
    risk="P1",
    purpose="校验浏览器 Agent 超时异常可被调用方感知",
    inputs="create_browser_agent 返回 run() 抛 TimeoutError 的替身",
    expected="TimeoutError 传播到调用方（未被吞掉）",
    judge="pytest.raises",
)
async def test_browser_tool_timeout_propagates(monkeypatch):
    class TimeoutAgent:
        async def run(self, max_steps: int):
            raise TimeoutError("browser timeout")

    monkeypatch.setattr(rs, "create_browser_agent", lambda task: TimeoutAgent())

    with pytest.raises(TimeoutError):
        await rs.web_search("mcp", 1)


@case(
    layer="tool",
    tag="error",
    risk="P2",
    purpose="校验翻译依赖超时异常向调用方传播",
    inputs="translate_text 抛 TimeoutError",
    expected="TimeoutError 传播",
    judge="pytest.raises",
)
async def test_translator_timeout_propagates(monkeypatch):
    def boom(text, target_language):
        raise TimeoutError("llm timeout")

    monkeypatch.setattr(rs, "translate_text", boom)

    with pytest.raises(TimeoutError):
        await rs.translator("hi")


@case(
    layer="tool",
    tag="error",
    risk="P2",
    purpose="校验 LinkReader 将超时归入 Unexpected error 文案（现有兜底）",
    inputs="urlopen 抛 TimeoutError",
    expected="返回 'Unexpected error: ...'",
    judge="前缀断言",
)
async def test_link_reader_timeout_is_wrapped(monkeypatch):
    def boom(url):
        raise TimeoutError("read timeout")

    monkeypatch.setattr(read_link_module, "urlopen", boom)

    assert await rs.link_reader("https://example.com") == "Unexpected error: read timeout"


# ---------------------------------------------------------------------------
# 返回结果脱敏
# ---------------------------------------------------------------------------


@case(
    layer="tool",
    tag="security",
    risk="P0",
    purpose="校验工具返回值不回显搜索 API 密钥",
    inputs="env 注入哨兵密钥，HTTP 依赖返回固定文本",
    expected="返回文本不含密钥，且请求头内部使用 Bearer 鉴权",
    judge="禁止内容扫描 + 请求头断言",
)
async def test_search_by_api_does_not_echo_key(monkeypatch):
    secret = "tvly-SECRET-SENTINEL"
    monkeypatch.setenv("TAVILY_API_KEY", secret)
    captured = {}

    class FakeResponse:
        text = '{"results": []}'

    def fake_request(method, url, json=None, headers=None):
        captured["headers"] = headers
        return FakeResponse()

    monkeypatch.setattr("mcp_deep_researcher.search_api.requests.request", fake_request)

    result = await rs.search_by_api_tool("mcp")

    assert secret not in result
    assert captured["headers"]["Authorization"] == f"Bearer {secret}"


@case(
    layer="tool",
    tag="security",
    risk="P1",
    purpose="校验 8 个工具返回内容均不含常见密钥形态",
    inputs="各工具依赖替换为固定文本替身",
    expected="返回字符串不匹配 sk-/Bearer/tvly- 等密钥模式",
    judge="正则禁止内容扫描",
)
async def test_tool_outputs_have_no_secret_patterns(monkeypatch):
    patch_browser_agent(monkeypatch, json.dumps([{"title": "A", "url": "https://a"}]))
    monkeypatch.setattr(rs, "get_articles_content", lambda q, n: [])
    monkeypatch.setattr(rs, "get_article_content_str", lambda url: "body")
    monkeypatch.setattr(rs, "search_by_tavily", lambda q: "plain result")
    monkeypatch.setattr(rs, "read_link", lambda url: "plain body")
    monkeypatch.setattr(rs, "translate_text", lambda text, target_language: "translated")

    outputs = [
        await rs.web_search("mcp", 1),
        await rs.browse_url("https://a"),
        await rs.get_articles("mcp", 1),
        await rs.get_article_content("https://pdf"),
        await rs.get_article_first_lines("https://pdf", 10),
        await rs.search_by_api_tool("mcp"),
        await rs.link_reader("https://a"),
        await rs.translator("hi"),
    ]

    forbidden = ("sk-", "Bearer ", "tvly-", "SERPAPI_KEY")
    assert all(not any(token in output for token in forbidden) for output in outputs)
