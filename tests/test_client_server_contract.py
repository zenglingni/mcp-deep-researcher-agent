"""client_server 对外 HTTP 契约测试。

当前环境存在 fastapi/starlette 版本冲突，无法直接 import 该模块，
因此用 AST 静态校验对外契约（路由、请求体默认值、响应媒体类型），
避免重构破坏上游调用方。
"""

from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_PATH = PROJECT_ROOT / "src" / "mcp_deep_researcher" / "client_server.py"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def _class_fields(name: str):
    for node in TREE.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return {
                stmt.target.id: (
                    ast.unparse(stmt.annotation),
                    ast.unparse(stmt.value) if stmt.value is not None else None,
                )
                for stmt in node.body
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
            }
    raise AssertionError(f"未找到模型定义: {name}")


def _research_route():
    for node in TREE.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "post"
                and decorator.args
            ):
                return node, ast.literal_eval(decorator.args[0])
    raise AssertionError("未找到 POST 路由")


def test_research_request_schema_is_unchanged():
    fields = _class_fields("ResearchRequest")

    assert list(fields) == ["topic", "depth", "format"]
    assert fields["topic"] == ("str", None)
    assert fields["depth"][0] == "Optional[str]"
    assert fields["depth"][1] == "'shallow'"
    assert fields["format"][1] == "'markdown'"


def test_research_response_schema_is_unchanged():
    fields = _class_fields("ResearchResponse")

    assert list(fields) == ["report", "sources"]
    assert fields["report"] == ("str", None)
    assert fields["sources"][0] == "List[Dict[str, str]]"


def test_research_route_path_is_unchanged():
    _, path = _research_route()

    assert path == "/research"


def test_research_route_returns_plain_text_stream():
    route, _ = _research_route()
    streaming_calls = [
        node
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "StreamingResponse"
    ]

    assert streaming_calls, "路由必须返回 StreamingResponse"
    media_types = {
        keyword.value.value
        for call in streaming_calls
        for keyword in call.keywords
        if keyword.arg == "media_type" and isinstance(keyword.value, ast.Constant)
    }
    assert media_types == {"text/plain"}
