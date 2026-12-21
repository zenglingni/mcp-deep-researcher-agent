"""搜索 API 封装（Tavily / SerpAPI）。

环境变量改为调用时读取，模块导入不再依赖密钥；返回内容与异常行为保持不变。
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict

import requests

from .config import require_env

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_TOPIC = "general"
TAVILY_SEARCH_DEPTH = "basic"
TAVILY_CHUNKS_PER_SOURCE = 3
TAVILY_MAX_RESULTS = 2
TAVILY_DAYS = 7

SERPAPI_ENGINE = "google"
SERPAPI_GOOGLE_DOMAIN = "google.com"
SERPAPI_GL = "us"
SERPAPI_HL = "en"

TAVILY_API_KEY_ENV = "TAVILY_API_KEY"
SERPAPI_KEY_ENV = "SERPAPI_KEY"


def get_tavily_api_key() -> str:
    """读取 Tavily 密钥（缺失时抛出 KeyError）。"""
    return require_env(TAVILY_API_KEY_ENV)


def get_serpapi_key() -> str:
    """读取 SerpAPI 密钥（缺失时抛出 KeyError）。"""
    return require_env(SERPAPI_KEY_ENV)


def build_tavily_payload(query: str) -> Dict[str, Any]:
    """构造 Tavily 搜索请求体（字段与取值保持原样，禁止增减字段）。

    其中 ``max_results``、``days``、``search_depth`` 等均为原实现硬编码值，
    属于对外调用约定的一部分，调整需单独评审。
    """
    return {
        "query": query,
        "topic": TAVILY_TOPIC,
        "search_depth": TAVILY_SEARCH_DEPTH,
        "chunks_per_source": TAVILY_CHUNKS_PER_SOURCE,
        "max_results": TAVILY_MAX_RESULTS,
        "time_range": None,
        "days": TAVILY_DAYS,
        "include_answer": True,
        "include_raw_content": True,
        "include_images": False,
        "include_image_descriptions": False,
        "include_domains": [],
        "exclude_domains": [],
        "country": None,
    }


def search_by_tavily(q: str) -> str:
    """调用 Tavily 搜索接口，返回原始响应文本。

    Args:
        q: 搜索关键词。

    Returns:
        HTTP 响应体原文（不解析、不改写）。

    Raises:
        KeyError: 缺少 ``TAVILY_API_KEY``。
        requests.RequestException: 网络或 HTTP 错误（不吞异常，保持原行为）。
    """
    payload = build_tavily_payload(q)
    headers = {
        "Authorization": f"Bearer {get_tavily_api_key()}",
        "Content-Type": "application/json",
    }

    response = requests.request("POST", TAVILY_SEARCH_URL, json=payload, headers=headers)

    logger.debug("Tavily raw response: %s", response.text)

    return response.text


def search_by_serpapi(q: str) -> str:
    """调用 SerpAPI 搜索，返回结果 JSON 字符串。

    Args:
        q: 搜索关键词。

    Returns:
        ``json.dumps(results.data)`` 字符串。

    Raises:
        ModuleNotFoundError: 未安装可选依赖 ``serpapi``。
        KeyError: 缺少 ``SERPAPI_KEY``。
    """
    import serpapi  # 可选依赖，懒导入

    params = {
        # 搜索关键词
        "q": q,
        # 获取API密钥（需在SerpAPI官网: https://serpapi.com/ 注册免费账号）
        "api_key": get_serpapi_key(),
        "engine": SERPAPI_ENGINE,  # 搜索引擎类型
        "google_domain": SERPAPI_GOOGLE_DOMAIN,
        "gl": SERPAPI_GL,
        "hl": SERPAPI_HL,
    }

    # https://serpapi.com/search-api
    results = serpapi.search(params)

    logger.debug("SerpAPI response: %s", results)

    return json.dumps(results.data)


if __name__ == "__main__":
    from pprint import pprint

    q = "Model Context Protocol"

    # results = search_by_serpapi(q)
    results = search_by_tavily(q)

    pprint(results)
