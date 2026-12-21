"""配置与模型工厂。

统一环境变量读取，避免各业务模块在 import 阶段就硬依赖 env / LLM 实例：
- ``load_env`` 幂等加载 .env（保持原 ``load_dotenv()`` 语义，不覆盖已有环境变量）；
- ``require_env`` 缺失时抛出与 ``os.environ[name]`` 完全一致的 ``KeyError``；
- ``build_chat_model`` 按模型环境变量键懒加载并缓存 ChatOpenAI 实例。

为什么懒加载：原实现每个模块在 import 时直接 ``os.environ[...]`` + 构造 LLM，
导致无 .env 时整个模块不可导入、无法离线测试。改为"首次调用才读取"后，
模块导入无副作用，报错时机推迟到真正使用模型时，异常类型与报文保持一致。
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
# 变量名即"模型端点"的配置键，具体模型 ID 由 .env 注入
GRAPH_MODEL_ENV = "DeepSeek_R1_0528"      # HTTP 服务 / LangGraph 流水线
BROWSER_MODEL_ENV = "Doubao_Seed_16"      # browser-use ReAct 代理
TRANSLATE_MODEL_ENV = "Doubao_Seed_16_Flash"  # 翻译

OPENAI_API_KEY_ENV = "OPENAI_API_KEY"
OPENAI_BASE_URL_ENV = "OPENAI_BASE_URL"

DATE_FORMAT = "%Y-%m-%d"

# 防止重复 load_dotenv 的进程级标记（模块内私有，不对外暴露）
_env_loaded = False


def load_env() -> None:
    """幂等加载 .env 文件。

    说明：``load_dotenv()`` 默认不覆盖已存在的环境变量，因此测试/容器中
    已显式注入的配置优先生效，与重构前各模块直接调用 ``load_dotenv()`` 等价。
    """
    global _env_loaded
    if not _env_loaded:
        load_dotenv()
        _env_loaded = True


def require_env(name: str) -> str:
    """读取必填环境变量，缺失时抛出与原实现一致的 ``KeyError('NAME')``。

    这里刻意直接使用 ``os.environ[name]`` 而不是 ``os.environ.get``，
    以保证异常类型与 ``args`` 内容（``(name,)``）与重构前完全一致。
    """
    load_env()
    return os.environ[name]


def env_or_default(name: str, default: str) -> str:
    """读取可选环境变量，缺失时返回默认值（不抛异常）。"""
    load_env()
    return os.environ.get(name, default)


@dataclass(frozen=True)
class ModelSettings:
    """OpenAI 兼容模型的连接配置（不可变值对象，便于测试断言与缓存）。"""

    model: str      # 模型端点，来自模型环境变量键
    api_key: str    # OPENAI_API_KEY
    base_url: str   # OPENAI_BASE_URL（兼容私有化/第三方网关）


def model_settings(model_env_key: str) -> ModelSettings:
    """从环境变量解析模型配置。

    Args:
        model_env_key: 模型端点的环境变量名（如 ``DeepSeek_R1_0528``）。

    Returns:
        ModelSettings: 三元组配置。

    Raises:
        KeyError: 任一变量缺失，报文与 ``os.environ[name]`` 一致。
    """
    return ModelSettings(
        model=require_env(model_env_key),
        api_key=require_env(OPENAI_API_KEY_ENV),
        base_url=require_env(OPENAI_BASE_URL_ENV),
    )


@lru_cache(maxsize=None)
def build_chat_model(model_env_key: str) -> "ChatOpenAI":
    """按环境变量键构建 ChatOpenAI（首次调用才读取环境变量）。

    使用 ``lru_cache`` 复用实例，等价于原实现的模块级单例，避免每次请求
    重复建立 HTTP 客户端。测试可用 ``build_chat_model.cache_clear()`` 清理。
    """
    from langchain_openai import ChatOpenAI

    settings = model_settings(model_env_key)
    return ChatOpenAI(
        model=settings.model,
        api_key=settings.api_key,
        base_url=settings.base_url,
    )


def current_date_str() -> str:
    """返回当前日期字符串（YYYY-MM-DD），用于提示词中的 ``Current Date``。"""
    return datetime.now().strftime(DATE_FORMAT)
