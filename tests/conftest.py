"""测试公共配置：路径、模型缓存、用例分层标签兜底。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Tuple

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_deep_researcher.config import build_chat_model  # noqa: E402

# 历史用例（重构前已存在）没有显式标签，按文件维度补齐 layer/tag/risk，
# 保证"所有用例均有唯一分类"；新增用例使用 tests/meta.py 的 @case 显式标注。
LEGACY_DEFAULTS: Dict[str, Tuple[str, str, str]] = {
    "test_config.py": ("layer_unit", "tag_positive", "risk_p2"),
    "test_prompts.py": ("layer_unit", "tag_positive", "risk_p1"),
    "test_prompt_fingerprints.py": ("layer_unit", "tag_positive", "risk_p0"),
    "test_read_link.py": ("layer_unit", "tag_boundary", "risk_p1"),
    "test_search_api.py": ("layer_unit", "tag_positive", "risk_p1"),
    "test_translate_api.py": ("layer_unit", "tag_positive", "risk_p2"),
    "test_research_service.py": ("layer_unit", "tag_positive", "risk_p1"),
    "test_graph.py": ("layer_unit", "tag_positive", "risk_p2"),
    "test_streamlit_app.py": ("layer_unit", "tag_positive", "risk_p2"),
    "test_research_server.py": ("layer_unit", "tag_positive", "risk_p1"),
    "test_client_server_contract.py": ("layer_unit", "tag_positive", "risk_p0"),
    "test_package_layout.py": ("layer_unit", "tag_positive", "risk_p2"),
}

DEFAULT_MARKERS = ("layer_unit", "tag_positive", "risk_p2")


def pytest_collection_modifyitems(config, items):
    """为缺少 layer/tag/risk 的用例补充默认标签（不覆盖 @case 显式标注）。"""
    for item in items:
        existing = {marker.name for marker in item.iter_markers()}
        if any(name.startswith("layer_") for name in existing):
            continue
        defaults = LEGACY_DEFAULTS.get(Path(str(item.fspath)).name, DEFAULT_MARKERS)
        for marker_name in defaults:
            item.add_marker(getattr(pytest.mark, marker_name))


@pytest.fixture(autouse=True)
def clear_model_cache():
    """每个用例前后清理模型缓存，避免环境变量/实例跨用例污染。"""
    build_chat_model.cache_clear()
    yield
    build_chat_model.cache_clear()
