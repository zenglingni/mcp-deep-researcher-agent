"""config 模块测试：环境变量语义、模型配置与缓存。"""

from __future__ import annotations

import re

import pytest

from mcp_deep_researcher.config import (
    build_chat_model,
    current_date_str,
    env_or_default,
    model_settings,
    require_env,
)


def test_require_env_missing_raises_same_key_error(monkeypatch):
    monkeypatch.delenv("__MISSING_TEST_KEY__", raising=False)

    with pytest.raises(KeyError) as exc_info:
        require_env("__MISSING_TEST_KEY__")

    # 与 os.environ[name] 行为一致：args == (name,)
    assert exc_info.value.args == ("__MISSING_TEST_KEY__",)


def test_require_env_returns_value(monkeypatch):
    monkeypatch.setenv("__EXISTING_TEST_KEY__", "value")
    assert require_env("__EXISTING_TEST_KEY__") == "value"


def test_env_or_default(monkeypatch):
    monkeypatch.delenv("__OPTIONAL_TEST_KEY__", raising=False)
    assert env_or_default("__OPTIONAL_TEST_KEY__", "fallback") == "fallback"

    monkeypatch.setenv("__OPTIONAL_TEST_KEY__", "set")
    assert env_or_default("__OPTIONAL_TEST_KEY__", "fallback") == "set"


def test_model_settings_maps_env(monkeypatch):
    monkeypatch.setenv("__MODEL_TEST_KEY__", "endpoint-model")
    monkeypatch.setenv("OPENAI_API_KEY", "key-value")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/api/v3")

    settings = model_settings("__MODEL_TEST_KEY__")

    assert settings.model == "endpoint-model"
    assert settings.api_key == "key-value"
    assert settings.base_url == "https://example.com/api/v3"


def test_model_settings_missing_model_key_raises_key_error(monkeypatch):
    monkeypatch.delenv("__MODEL_MISSING_KEY__", raising=False)

    with pytest.raises(KeyError) as exc_info:
        model_settings("__MODEL_MISSING_KEY__")

    assert exc_info.value.args == ("__MODEL_MISSING_KEY__",)


def test_build_chat_model_is_cached(monkeypatch):
    monkeypatch.setenv("__CACHED_MODEL_KEY__", "endpoint-model")
    monkeypatch.setenv("OPENAI_API_KEY", "key-value")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/api/v3")

    first = build_chat_model("__CACHED_MODEL_KEY__")
    second = build_chat_model("__CACHED_MODEL_KEY__")

    assert first is second


def test_current_date_str_format():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", current_date_str())
