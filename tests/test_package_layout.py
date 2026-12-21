"""包结构与入口兼容性守卫。

覆盖三类结构性契约，防止后续调整破坏：
1. 业务包可导入，且包 `__init__` 不导出重对象；
2. 根级入口 shim 仍暴露 `main`，且导入 shim 不会启动服务；
3. `run_*.sh` 中的启动命令保持原样（保留原有开发环境）。
"""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 业务包内模块（client_server 依赖 FastAPI，本机环境不可导入，改为静态契约测试覆盖）
PACKAGE_MODULES = [
    "config",
    "prompts",
    "research_service",
    "graph",
    "read_link",
    "search_api",
    "translate_api",
    "research_server",
    "streamlit_app",
]

ENTRY_SHIMS = ["research_server.py", "client_server.py", "streamlit_app.py"]


def _load_shim(filename: str) -> ModuleType:
    """按文件路径加载根级 shim，模块名不会触发 `__main__` 分支。"""
    path = PROJECT_ROOT / filename
    spec = importlib.util.spec_from_file_location(f"shim_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_package_is_importable_and_exposes_only_version():
    package = importlib.import_module("mcp_deep_researcher")

    assert package.__version__ == "0.1.0"
    assert package.__all__ == ["__version__"]


@pytest.mark.parametrize("module_name", PACKAGE_MODULES)
def test_package_modules_are_importable(module_name):
    assert importlib.import_module(f"mcp_deep_researcher.{module_name}") is not None


def test_research_server_shim_exposes_main():
    module = _load_shim("research_server.py")

    assert callable(module.main)


def test_streamlit_shim_exposes_main_without_starting_ui():
    module = _load_shim("streamlit_app.py")

    assert callable(module.main)


def test_client_server_shim_bootstraps_src_path():
    # fastapi 在当前环境不可导入，改为静态校验 shim 行为
    source = (PROJECT_ROOT / "client_server.py").read_text(encoding="utf-8")

    assert "_SRC_DIR" in source
    assert "sys.path.insert(0, _SRC_DIR)" in source
    assert "from mcp_deep_researcher.client_server import main" in source


@pytest.mark.parametrize("shim", ENTRY_SHIMS)
def test_entry_shims_exist_and_bootstrap_src(shim):
    source = (PROJECT_ROOT / shim).read_text(encoding="utf-8")

    assert "sys.path.insert(0, _SRC_DIR)" in source
    assert "from mcp_deep_researcher." in source


@pytest.mark.parametrize(
    ("script", "command"),
    [
        ("run_research_server.sh", "python research_server.py"),
        ("run_client.sh", "python client_server.py"),
        ("run_app.sh", "streamlit run streamlit_app.py"),
    ],
)
def test_run_scripts_keep_original_commands(script, command):
    content = (PROJECT_ROOT / script).read_text(encoding="utf-8")

    assert command in content
