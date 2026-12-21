"""search_api 模块测试：请求体、密钥读取与两种搜索实现。"""

from __future__ import annotations

import json
import sys
import types

import pytest

from mcp_deep_researcher import search_api


class FakeTavilyResponse:
    text = '{"results": []}'


def test_build_tavily_payload_keeps_all_fields():
    assert search_api.build_tavily_payload("mcp") == {
        "query": "mcp",
        "topic": "general",
        "search_depth": "basic",
        "chunks_per_source": 3,
        "max_results": 2,
        "time_range": None,
        "days": 7,
        "include_answer": True,
        "include_raw_content": True,
        "include_images": False,
        "include_image_descriptions": False,
        "include_domains": [],
        "exclude_domains": [],
        "country": None,
    }


def test_search_by_tavily_sends_expected_request(monkeypatch):
    captured = {}

    def fake_request(method, url, json=None, headers=None):  # noqa: A002 - 与 requests 形参一致
        captured.update(method=method, url=url, json=json, headers=headers)
        return FakeTavilyResponse()

    monkeypatch.setenv("TAVILY_API_KEY", "tavly-key")
    monkeypatch.setattr(search_api.requests, "request", fake_request)

    assert search_api.search_by_tavily("mcp") == '{"results": []}'

    assert captured["method"] == "POST"
    assert captured["url"] == "https://api.tavily.com/search"
    assert captured["json"] == search_api.build_tavily_payload("mcp")
    assert captured["headers"] == {
        "Authorization": "Bearer tavly-key",
        "Content-Type": "application/json",
    }


def test_search_by_tavily_missing_key_raises(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    with pytest.raises(KeyError) as exc_info:
        search_api.search_by_tavily("mcp")

    assert exc_info.value.args == ("TAVILY_API_KEY",)


def test_search_by_serpapi_builds_params_and_serializes(monkeypatch):
    captured = {}

    def fake_search(params):
        captured.update(params)
        return types.SimpleNamespace(data={"organic_results": []})

    monkeypatch.setitem(sys.modules, "serpapi", types.SimpleNamespace(search=fake_search))
    monkeypatch.setenv("SERPAPI_KEY", "serp-key")

    result = search_api.search_by_serpapi("mcp")

    assert json.loads(result) == {"organic_results": []}
    assert captured == {
        "q": "mcp",
        "api_key": "serp-key",
        "engine": "google",
        "google_domain": "google.com",
        "gl": "us",
        "hl": "en",
    }


def test_search_by_serpapi_missing_key_raises(monkeypatch):
    monkeypatch.setitem(sys.modules, "serpapi", types.SimpleNamespace(search=lambda params: None))
    monkeypatch.delenv("SERPAPI_KEY", raising=False)

    with pytest.raises(KeyError) as exc_info:
        search_api.search_by_serpapi("mcp")

    assert exc_info.value.args == ("SERPAPI_KEY",)
