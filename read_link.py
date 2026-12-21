"""URL 正文读取：把 HTML 转为纯文本。

保持原有返回与错误文案不变：
- 读取失败：``Error reading URL: ...``
- 其他异常：``Unexpected error: ...``
- 正文最多返回 10000 字符
"""

from __future__ import annotations

import logging
from html.parser import HTMLParser
from typing import List, Optional, Tuple
from urllib.error import URLError
from urllib.request import urlopen

logger = logging.getLogger(__name__)

MAX_CONTENT_CHARS = 10_000

# 需要忽略内容的标签
IGNORED_TAGS = frozenset({"script", "style", "head", "meta"})
# 需要补充换行的块级标签
LINE_BREAK_TAGS = frozenset({"p", "br", "div", "section", "article"})


class HTMLTextExtractor(HTMLParser):
    """提取 HTML 中的纯文本片段。"""

    def __init__(self) -> None:
        super().__init__()
        self.text: List[str] = []
        self.current_ignore_tag: Optional[str] = None

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag in IGNORED_TAGS:
            self.current_ignore_tag = tag

    def handle_endtag(self, tag: str) -> None:
        if tag == self.current_ignore_tag:
            self.current_ignore_tag = None
        # 添加换行使内容更可读
        if tag in LINE_BREAK_TAGS:
            self.text.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.current_ignore_tag:
            stripped = data.strip()
            if stripped:
                self.text.append(stripped)


def extract_plain_text(html: str) -> str:
    """把 HTML 字符串转换为空格分隔的纯文本。"""
    parser = HTMLTextExtractor()
    parser.feed(html)
    return " ".join(parser.text)


def read_link(url: str) -> str:
    """使用 urllib 读取 URL 内容并提取纯文本。"""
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
