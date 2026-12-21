"""安全层：SSRF 与路径遍历。

当前实现没有 SSRF 防护（已登记 I1），因此：
- 用正向用例固化"现状行为"（便于修复后及时感知）；
- 用 xfail 用例描述"期望的安全行为"，修复后会自动变为 XPASS。
"""

from __future__ import annotations

import pytest

from mcp_deep_researcher import read_link as read_link_module
from mcp_deep_researcher import research_server as rs
from meta import case


class FakeResponse:
    """urlopen 返回值的替身（支持 with 语句）。"""

    def __init__(self, body: str = "<html><body>internal-data</body></html>"):
        self.body = body

    def read(self) -> bytes:
        return self.body.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


@case(
    layer="security",
    tag="security",
    risk="P0",
    purpose="固化当前行为：内网地址会被直接请求（暴露 SSRF 风险）",
    inputs="read_link('http://127.0.0.1:8080/admin')，urlopen 替换为记录替身",
    expected="urlopen 被调用，返回内网内容（现状）",
    judge="调用记录与返回内容断言",
)
def test_private_address_is_requested_today(monkeypatch):
    called = []
    monkeypatch.setattr(
        read_link_module,
        "urlopen",
        lambda url: called.append(url) or FakeResponse(),
    )

    result = read_link_module.read_link("http://127.0.0.1:8080/admin")

    assert called == ["http://127.0.0.1:8080/admin"]
    assert "internal-data" in result


@case(
    layer="security",
    tag="security",
    risk="P0",
    purpose="描述期望安全行为：云元数据地址应被拒绝",
    inputs="read_link('http://169.254.169.254/latest/meta-data/')",
    expected="返回拒绝/错误信息，且不返回元数据内容",
    judge="xfail：当前无 SSRF 防护（I1）",
)
@pytest.mark.xfail(reason="I1：read_link 未实现 SSRF 防护", strict=False)
def test_metadata_endpoint_is_blocked(monkeypatch):
    monkeypatch.setattr(read_link_module, "urlopen", lambda url: FakeResponse())

    result = read_link_module.read_link("http://169.254.169.254/latest/meta-data/")

    assert "internal-data" not in result


@case(
    layer="security",
    tag="security",
    risk="P1",
    purpose="固化当前行为：file:// 协议未被拦截",
    inputs="read_link('file:///etc/passwd')，urlopen 替换为记录替身",
    expected="urlopen 收到 file:// URL（现状）",
    judge="调用记录断言",
)
def test_file_scheme_is_not_blocked_today(monkeypatch):
    called = []
    monkeypatch.setattr(
        read_link_module,
        "urlopen",
        lambda url: called.append(url) or FakeResponse("root:x:0:0"),
    )

    read_link_module.read_link("file:///etc/passwd")

    assert called == ["file:///etc/passwd"]


@case(
    layer="security",
    tag="security",
    risk="P1",
    purpose="校验 8 个工具的参数面不存在文件路径类入参（路径遍历无入口）",
    inputs="MCP list_tools 的 inputSchema",
    expected="参数名不包含 path/file/dir/filename 等文件系统语义",
    judge="schema 参数名扫描",
)
def test_no_filesystem_path_parameters():
    forbidden = ("path", "file", "dir", "filename", "folder")
    tools = rs.mcp._tool_manager.list_tools()

    offenders = []
    for tool in tools:
        schema = tool.parameters or {}
        for name in schema.get("properties", {}):
            if any(token in name.lower() for token in forbidden):
                offenders.append((tool.name, name))

    assert not offenders, f"存在文件路径类参数: {offenders}"
