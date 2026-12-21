"""streamlit_app 模块测试：流式行解析、API 调用与落盘。"""

from __future__ import annotations

import json

from mcp_deep_researcher import streamlit_app
from mcp_deep_researcher.streamlit_app import parse_stream_line


def test_plain_text_line_is_appended_with_newline():
    content, sources = parse_stream_line("hello", "prefix")

    assert content == "prefixhello\n"
    assert sources is None


def test_sources_line_returns_sources_and_keeps_content():
    line = json.dumps({"report_complete": True, "sources": [{"url": "https://a"}]})

    content, sources = parse_stream_line(line, "report body")

    assert content == "report body"
    assert sources == [{"url": "https://a"}]


def test_sources_line_with_empty_list_is_detected():
    content, sources = parse_stream_line('{"sources": []}', "body")

    assert content == "body"
    assert sources == []


def test_json_object_without_sources_is_treated_as_content():
    line = '{"foo": 1}'

    content, sources = parse_stream_line(line, "")

    assert content == line + "\n"
    assert sources is None


def test_invalid_json_like_line_is_treated_as_content():
    line = "{not json}"

    content, sources = parse_stream_line(line, "x")

    assert content == "x" + line + "\n"
    assert sources is None


def test_query_research_api_sends_expected_request(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            captured["checked"] = True

    def fake_post(url, headers=None, json=None, stream=False):  # noqa: A002 - 与 requests 形参一致
        captured.update(url=url, headers=headers, json=json, stream=stream)
        return FakeResponse()

    monkeypatch.setattr(streamlit_app.requests, "post", fake_post)

    response = streamlit_app.query_research_api("量子计算", "deep", "text")

    assert isinstance(response, FakeResponse)
    assert captured["url"] == f"{streamlit_app.API_URL}/research"
    assert captured["json"] == {"topic": "量子计算", "depth": "deep", "format": "text"}
    assert captured["headers"]["Content-Type"] == "application/json"
    assert captured["stream"] is True
    assert captured["checked"] is True


def test_query_research_api_returns_none_on_request_error(monkeypatch):
    messages = []
    monkeypatch.setattr(streamlit_app.st, "error", lambda message: messages.append(message))

    def fake_post(url, headers=None, json=None, stream=False):  # noqa: A002
        raise streamlit_app.requests.exceptions.RequestException("connection refused")

    monkeypatch.setattr(streamlit_app.requests, "post", fake_post)

    assert streamlit_app.query_research_api("topic") is None
    assert messages == ["Error connecting to API: connection refused"]


def test_query_research_api_returns_none_on_unexpected_error(monkeypatch):
    messages = []
    monkeypatch.setattr(streamlit_app.st, "error", lambda message: messages.append(message))

    def fake_post(url, headers=None, json=None, stream=False):  # noqa: A002
        raise ValueError("weird")

    monkeypatch.setattr(streamlit_app.requests, "post", fake_post)

    assert streamlit_app.query_research_api("topic") is None
    assert messages == ["An unexpected error occurred: weird"]


def test_save_report_writes_utf8_content(tmp_path):
    target = tmp_path / "report.md"

    result = streamlit_app.save_report("# 报告", str(target))

    assert result == str(target)
    assert target.read_text(encoding="utf-8") == "# 报告"
