"""安全层：敏感信息与错误堆栈泄露。

区分两类：
- 正向用例：当前实现已满足的安全属性（不得回归）；
- xfail 用例：当前已存在的泄露风险（登记，不修复），修复后自动 XPASS。
"""

from __future__ import annotations

import json
import logging

import pytest

from fakes import FakeAgent, FakeChatModel, FakeMCPClient
from mcp_deep_researcher import read_link as read_link_module
from mcp_deep_researcher.research_service import stream_research
from meta import case

SECRET = "sk-TEST-SECRET-SENTINEL"


class _Response:
    def read(self) -> bytes:
        return b"<html><body>ok</body></html>"

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _run_with_failing_model(error: Exception) -> list:
    class FailingModel:
        async def astream(self, prompt, config=None, **kwargs):
            raise error
            yield  # pragma: no cover

    async def collect():
        return [
            chunk
            async for chunk in stream_research(
                topic="MCP",
                depth="shallow",
                output_format="markdown",
                model=FailingModel(),
                mcp_client_factory=lambda: FakeMCPClient([]),
                agent_factory=lambda m, t: FakeAgent({"messages": []}),
                today="2026-01-01",
            )
        ]

    import asyncio

    return asyncio.run(collect())


@case(
    layer="security",
    tag="security",
    risk="P0",
    purpose="响应错误包不得包含异常堆栈与绝对路径",
    inputs="报告模型抛 ValueError('boom')",
    expected="错误包仅含简短错误信息，不含 Traceback / 文件路径",
    judge="禁止内容扫描",
)
def test_error_payload_has_no_traceback():
    chunks = _run_with_failing_model(ValueError("boom"))

    payload = chunks[0]
    assert "Traceback" not in payload
    assert "File \"" not in payload
    assert json.loads(payload)["sources"] == []


@case(
    layer="security",
    tag="security",
    risk="P0",
    purpose="暴露现状：异常文本含密钥时会原样进入响应",
    inputs="模型抛 RuntimeError 且消息包含哨兵密钥",
    expected="响应不得包含该密钥",
    judge="xfail：错误包直接回传 str(e)，未脱敏",
)
@pytest.mark.xfail(reason="错误包直接回传 str(e)，未做敏感信息脱敏", strict=False)
def test_error_payload_does_not_leak_secret():
    chunks = _run_with_failing_model(RuntimeError(f"auth failed: {SECRET}"))

    assert SECRET not in chunks[0]


@case(
    layer="security",
    tag="security",
    risk="P1",
    purpose="正常流程日志不得包含模型 API Key",
    inputs="env 注入哨兵密钥，跑一次离线编排（caplog DEBUG）",
    expected="日志文本不包含密钥",
    judge="禁止内容扫描",
)
def test_logs_do_not_contain_api_key(monkeypatch, caplog):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)  # pragma: allowlist secret

    with caplog.at_level(logging.DEBUG):
        _run_with_failing_model(RuntimeError("boom"))

    assert SECRET not in caplog.text


@case(
    layer="security",
    tag="security",
    risk="P0",
    purpose="暴露现状：URL query 中的 token 会被 INFO 日志完整打印",
    inputs="read_link('https://example.com/?token=SECRET')",
    expected="日志应对 query 敏感参数脱敏",
    judge="xfail：当前未实现日志脱敏",
)
@pytest.mark.xfail(reason="日志未对 URL 敏感参数脱敏", strict=False)
def test_url_token_is_redacted_in_logs(monkeypatch, caplog):
    monkeypatch.setattr(read_link_module, "urlopen", lambda url: _Response())

    with caplog.at_level(logging.INFO):
        read_link_module.read_link(f"https://example.com/?token={SECRET}")

    assert SECRET not in caplog.text
