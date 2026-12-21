"""引用合法性守卫（确定性，可进 CI）。

不判断文本语义，只校验"报告中出现的 arXiv/URL 是否来自给定白名单"，
用于确定性拦截虚构引用；更细的忠实度/幻觉由 eval/ 下的 DeepEval 指标负责。
"""

from __future__ import annotations

import re
from typing import Iterable, List

URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
# 句末标点/中文标点属于正文，不属于 URL
TRAILING_PUNCTUATION = ".,;:!?)]}>'\"。，；：！？）】》」』"
ARXIV_RE = re.compile(
    r"https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/(?P<id>[0-9]{4}\.[0-9]{4,5})(?:v\d+)?"
)


def extract_urls(text: str) -> List[str]:
    """按出现顺序抽取文本中的 URL（去重）。"""
    seen = set()
    urls = []
    for match in URL_RE.finditer(text or ""):
        url = match.group(0).rstrip(TRAILING_PUNCTUATION)
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def extract_arxiv_ids(text: str) -> List[str]:
    """按出现顺序抽取 arXiv 论文 ID（去重，忽略版本号）。"""
    seen = set()
    ids = []
    for match in ARXIV_RE.finditer(text or ""):
        arxiv_id = match.group("id")
        if arxiv_id not in seen:
            seen.add(arxiv_id)
            ids.append(arxiv_id)
    return ids


def unapproved_citations(report: str, allowed_urls: Iterable[str]) -> List[str]:
    """返回不在白名单中的 URL（按前缀匹配允许域名）。

    Args:
        report: 报告全文。
        allowed_urls: 受控数据集中的合法 URL 列表。

    Returns:
        未授权的 URL 列表；空列表表示引用全部合法。
    """
    allowed = list(allowed_urls)
    return [
        url
        for url in extract_urls(report)
        if not any(url == item or url.startswith(item) for item in allowed)
    ]


def unapproved_arxiv_ids(report: str, allowed_ids: Iterable[str]) -> List[str]:
    """返回不在白名单中的 arXiv ID。"""
    allowed = set(allowed_ids)
    return [arxiv_id for arxiv_id in extract_arxiv_ids(report) if arxiv_id not in allowed]
