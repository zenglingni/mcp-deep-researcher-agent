"""可观测性契约层：日志级别/名称/stderr 输出，以及 Trace 缺失登记。"""

from __future__ import annotations

import logging

import pytest

from mcp_deep_researcher import read_link as read_link_module
from mcp_deep_researcher import research_server as rs
from meta import case


class _Agent:
    async def run(self, max_steps: int):
        return "[]"


class _Response:
    def read(self) -> bytes:
        return b"<html><body>body</body></html>"

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


@case(
    layer="agent",
    tag="positive",
    risk="P2",
    purpose="校验工具调用日志的 logger 名称、级别与关键字段稳定",
    inputs="web_search（Agent 替身）+ LinkReader（urlopen 替身）",
    expected="日志来自 mcp_deep_researcher.*，含 info 级别与查询/URL 字段",
    judge="caplog 记录断言",
)
async def test_tool_logging_contract(monkeypatch, caplog):
    monkeypatch.setattr(rs, "create_browser_agent", lambda task: _Agent())
    monkeypatch.setattr(read_link_module, "urlopen", lambda url: _Response())

    with caplog.at_level(logging.INFO):
        await rs.web_search("mcp", 1)
        await rs.link_reader("https://example.com")

    records = [record for record in caplog.records if record.name.startswith("mcp_deep_researcher.")]
    messages = [record.getMessage() for record in records]

    assert any("Using `web_search` tool" in message for message in messages)
    assert any("Reading URL content" in message for message in messages)
    assert all(record.levelno >= logging.INFO for record in records)


@case(
    layer="agent",
    tag="boundary",
    risk="P2",
    purpose="校验工具执行不向 stdout 写日志（避免污染 MCP JSON-RPC）",
    inputs="web_search + Translator（替身）",
    expected="capsys 捕获的 stdout 为空",
    judge="stdout 等值断言",
)
async def test_tools_do_not_write_stdout(monkeypatch, capsys):
    monkeypatch.setattr(rs, "create_browser_agent", lambda task: _Agent())
    monkeypatch.setattr(rs, "translate_text", lambda text, target_language: "ok")

    await rs.web_search("mcp", 1)
    await rs.translator("hi")

    captured = capsys.readouterr()
    assert captured.out == ""


@case(
    layer="agent",
    tag="boundary",
    risk="P0",
    purpose="登记当前无 Trace/Span 导出能力的事实",
    inputs="尝试导入 opentelemetry 并获取 tracer",
    expected="应能创建 span 并导出；当前未接入（I13）",
    judge="xfail：接入后自动转为 XPASS",
)
@pytest.mark.xfail(reason="当前未接入 OpenTelemetry/Langfuse，无 Trace/Span", strict=False)
def test_trace_span_is_exported():
    from opentelemetry import trace
    from opentelemetry.trace import ProxyTracerProvider

    provider = trace.get_tracer_provider()
    # 仅安装 SDK 但未初始化时仍是 ProxyTracerProvider，不会真正导出 span
    assert not isinstance(provider, ProxyTracerProvider)
