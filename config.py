"""配置与模型工厂。

统一环境变量读取，避免各业务模块在 import 阶段就硬依赖 env / LLM 实例：
- ``load_env`` 幂等加载 .env（保持原 ``load_dotenv()`` 语义，不覆盖已有环境变量）；
- ``require_env`` 缺失时抛出与 ``os.environ[name]`` 完全一致的 ``KeyError``；
- ``build_chat_model`` 按模型环境变量键懒加载并缓存 ChatOpenAI 实例。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import TYPE_CHECKING

from dotenv import load_dotenv

if TYPE_CHECKING:  # pragma: no cover - 仅用于类型提示
    from langchain_openai import ChatOpenAI

# 各业务模块使用的模型端点环境变量键（保持原有约定，禁止硬编码模型名）
GRAPH_MODEL_ENV = "DeepSeek_R1_0528"
BROWSER_MODEL_ENV = "Doubao_Seed_16"
TRANSLATE_MODEL_ENV = "Doubao_Seed_16_Flash"

OPENAI_API_KEY_ENV = "OPENAI_API_KEY"
OPENAI_BASE_URL_ENV = "OPENAI_BASE_URL"

DATE_FORMAT = "%Y-%m-%d"

_env_loaded = False


def load_env() -> None:
    """幂等加载 .env 文件。"""
    global _env_loaded
    if not _env_loaded:
        load_dotenv()
        _env_loaded = True


def require_env(name: str) -> str:
    """读取必填环境变量，缺失时抛出与原实现一致的 ``KeyError('NAME')``。"""
    load_env()
    return os.environ[name]


def env_or_default(name: str, default: str) -> str:
    """读取可选环境变量，缺失时返回默认值。"""
    load_env()
    return os.environ.get(name, default)


@dataclass(frozen=True)
class ModelSettings:
    """OpenAI 兼容模型的连接配置。"""

    model: str
    api_key: str
    base_url: str


def model_settings(model_env_key: str) -> ModelSettings:
    """从环境变量解析模型配置。"""
    return ModelSettings(
        model=require_env(model_env_key),
        api_key=require_env(OPENAI_API_KEY_ENV),
        base_url=require_env(OPENAI_BASE_URL_ENV),
    )


@lru_cache(maxsize=None)
def build_chat_model(model_env_key: str) -> "ChatOpenAI":
    """按环境变量键构建 ChatOpenAI（首次调用才读取环境变量）。"""
    from langchain_openai import ChatOpenAI

    settings = model_settings(model_env_key)
    return ChatOpenAI(
        model=settings.model,
        api_key=settings.api_key,
        base_url=settings.base_url,
    )


def current_date_str() -> str:
    """返回当前日期字符串（YYYY-MM-DD）。"""
    return datetime.now().strftime(DATE_FORMAT)
