"""注释完整性守卫：业务包内所有模块/类/函数必须带 docstring。"""

from __future__ import annotations

import ast
from pathlib import Path

from meta import case

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "src" / "mcp_deep_researcher"


@case(
    layer="unit",
    tag="positive",
    risk="P2",
    purpose="保证业务代码具备可维护的注释基线",
    inputs="src/mcp_deep_researcher 下全部 Python 文件",
    expected="每个模块、类、函数（含嵌套函数）均有 docstring",
    judge="AST 扫描 docstring 缺失项",
)
def test_all_definitions_have_docstrings():
    missing = []
    for path in sorted(PACKAGE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if not ast.get_docstring(tree):
            missing.append(f"{path.name}:<module>")
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if not ast.get_docstring(node):
                    missing.append(f"{path.name}:{node.name}@{node.lineno}")

    assert not missing, f"缺少 docstring: {missing}"
