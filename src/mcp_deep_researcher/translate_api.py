"""翻译能力封装。

模型改为首次调用时懒加载，模块导入不再依赖环境变量。
返回值为模型输出 ``strip()`` 后的文本；提示词由 :mod:`prompts` 统一管理。
"""

from __future__ import annotations

from typing import Any

from .config import TRANSLATE_MODEL_ENV, build_chat_model
from .prompts import build_translate_prompt

DEFAULT_TARGET_LANGUAGE = "zh"


def get_translate_model() -> Any:
    """翻译模型（按环境变量键缓存，可被测试替身替换）。"""
    return build_chat_model(TRANSLATE_MODEL_ENV)


def translate_text(text: str, target_language: str = DEFAULT_TARGET_LANGUAGE) -> str:
    """
    Translate text to a specified language.

    Args:
        text: The text to be translated.
        target_language: The target language code (e.g., 'zh' for Chinese).
    Returns:
        str: The translated text.
    """
    prompt = build_translate_prompt(text=text, target_language=target_language)
    response = get_translate_model().invoke(prompt)
    return response.content.strip()


if __name__ == "__main__":
    from pprint import pprint

    q = "Model Context Protocol"

    # results = search_by_serpapi(q)
    results = translate_text(q)

    pprint(results)
