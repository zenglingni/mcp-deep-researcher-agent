"""URL 正文读取：把 HTML 转为纯文本。

保持原有返回与错误文案不变：
- 读取失败：``Error reading URL: ...``
- 其他异常：``Unexpected error: ...``
- 正文最多返回 10000 字符

注意（已登记，不在结构重构中修复）：
- ``urlopen`` 未设置超时，且未做 SSRF 防护（可访问内网/元数据地址）；
- ``head``/``meta`` 共用单一 ``current_ignore_tag`` 标记，``<head><meta>``
  这类嵌套会提前解除忽略状态，导致标题等内容可能被采集。
以上均为既有行为，本次只做结构整理，保持输出逐字符一致。
"""

from __future__ import annotations

import logging
from html.parser import HTMLParser
from typing import List, Optional, Tuple
from urllib.error import URLError
from urllib.request import urlopen

logger = logging.getLogger(__name__)

# 对外返回的正文长度上限（保持原值 10000）
MAX_CONTENT_CHARS = 10_000

# 需要忽略内容的标签
IGNORED_TAGS = frozenset({"script", "style", "head", "meta"})
# 需要补充换行的块级标签（仅用于可读性，不影响正文提取语义）
LINE_BREAK_TAGS = frozenset({"p", "br", "div", "section", "article"})


class HTMLTextExtractor(HTMLParser):
    """提取 HTML 中的纯文本片段。

    提取规则（与原实现一致）：
    - 忽略 ``script/style/head/meta`` 内部的文本；
    - 块级标签结束时追加 ``"\\n"``；
    - 其他文本按 ``strip()`` 后保留非空片段。

    注意：``current_ignore_tag`` 只记录"最后进入的忽略标签"，这是原实现的
    历史行为，测试与线上输出均依赖它，改动会改变提纯结果。
    """

    def __init__(self) -> None:
        """初始化缓冲区与"当前忽略标签"状态。"""
        super().__init__()
        self.text: List[str] = []
        self.current_ignore_tag: Optional[str] = None

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        """进入忽略标签时记录当前状态。"""
        if tag in IGNORED_TAGS:
            self.current_ignore_tag = tag

    def handle_endtag(self, tag: str) -> None:
        """离开忽略标签时恢复；块级标签追加换行。"""
        if tag == self.current_ignore_tag:
            self.current_ignore_tag = None
        # 添加换行使内容更可读
        if tag in LINE_BREAK_TAGS:
            self.text.append("\n")

    def handle_data(self, data: str) -> None:
        """仅收集非忽略标签内的非空文本。"""
        if not self.current_ignore_tag:
            stripped = data.strip()
            if stripped:
                self.text.append(stripped)


def extract_plain_text(html: str) -> str:
    """把 HTML 字符串转换为空格分隔的纯文本（纯函数，无 IO，可独立单测）。"""
    parser = HTMLTextExtractor()
    parser.feed(html)
    return " ".join(parser.text)


def read_link(url: str) -> str:
    """使用 urllib 读取 URL 内容并提取纯文本。

    Returns:
        截断到 ``MAX_CONTENT_CHARS`` 的纯文本；异常时返回固定前缀的错误字符串，
        不向上抛异常（与 MCP 工具调用契约一致）。

    说明：``URLError`` 单独分支以保持 ``Error reading URL:`` 文案；其余异常
    （含解码失败）统一走 ``Unexpected error:``。
    """
    try:
        logger.info("Reading URL content: %s", url)
        with urlopen(url) as response:
            content = response.read().decode("utf-8")
            return extract_plain_text(content)[:MAX_CONTENT_CHARS]
    except URLError as e:
        return f"Error reading URL: {str(e)}"
    except Exception as e:
        return f"Unexpected error: {str(e)}"


__all__ = ["HTMLTextExtractor", "MAX_CONTENT_CHARS", "extract_plain_text", "read_link"]
