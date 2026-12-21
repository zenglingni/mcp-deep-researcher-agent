"""测试公共配置：确保项目根目录可导入，并清理模型缓存避免环境变量泄漏。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_deep_researcher.config import build_chat_model  # noqa: E402


@pytest.fixture(autouse=True)
def clear_model_cache():
    """每个用例前后清理模型缓存，避免环境变量/实例跨用例污染。"""
    build_chat_model.cache_clear()
    yield
    build_chat_model.cache_clear()
