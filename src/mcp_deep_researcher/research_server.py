"""MCP 研究工具服务。

对外暴露 8 个工具（名称/参数/默认值/description 均为契约）：
``web_search``、``browse_url``、``search_arxiv``、``extract_article_content``、
``get_article_preview``、``search_by_api``、``LinkReader``、``Translator``。

设计要点：
- browser-use / docling / serpapi 等重依赖改为调用时导入，模块导入不拉起浏览器栈；
- 解析、格式化、文章转换等逻辑拆为可单测的纯函数；
- 日志统一走 logging（stderr），不污染 stdout。

注意：本模块不能使用 ``from __future__ import annotations``，否则工具参数注解
会变成字符串，导致 FastMCP 注册工具时 ``issubclass`` 失败。
"""

import asyncio
import json
import logging
from functools import lru_cache
from typing import Any, List, Optional

import arxiv
import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

from .config import BROWSER_MODEL_ENV, build_chat_model
from .prompts import build_browse_url_task, build_web_search_task
from .read_link import read_link
from .search_api import search_by_tavily
from .translate_api import translate_text

logger = logging.getLogger(__name__)

MCP_SERVER_NAME = "Web Browser Provider"  # MCP 服务名（客户端可见）
MCP_SERVER_PORT = 8000                    # SSE 端口，保持原值

# 工具默认值与浏览器代理步数（均为对外契约的组成部分）
DEFAULT_NUM_RESULTS = 5
BROWSER_AGENT_MAX_STEPS = 10
DEFAULT_PREVIEW_TOKENS = 1000
SEARCH_RESULT_PREVIEW_CHARS = 500
DEFAULT_TARGET_LANGUAGE = "zh"
TOKENIZER_MODEL = "gpt-4"

# 返回字符串分隔符（客户端/模型均依赖，禁止修改）
SEARCH_RESULT_SEPARATOR = "\n\n---\n\n"
ARTICLE_SEPARATOR = "\n\n-------\n\n"

# Initialize MCP server
mcp = FastMCP(MCP_SERVER_NAME, port=MCP_SERVER_PORT)


@lru_cache(maxsize=None)
def get_browser_llm() -> Any:
    """browser-use 所需的多模态模型（懒加载，可被测试替身替换）。"""
    return build_chat_model(BROWSER_MODEL_ENV)


def create_browser_agent(task: str) -> Any:
    """创建 browser-use Agent；重依赖在调用时导入。"""
    from browser_use import Agent

    return Agent(task=task, llm=get_browser_llm())


async def run_browser_task(task: str) -> Any:
    """执行一次浏览器自动化任务。"""
    agent = create_browser_agent(task)
    logger.debug("browser agent: %s", agent)
    return await agent.run(max_steps=BROWSER_AGENT_MAX_STEPS)


class SearchResult(BaseModel):
    """单条网页搜索结果。"""

    title: str
    url: str
    content: str
    source: str

    def __str__(self) -> str:
        """按对外契约格式输出（内容截断到 500 字符）。"""
        return (
            f"Title: {self.title}\nURL: {self.url}\nSource: {self.source}\n\n"
            f"Content:\n{self.content[:SEARCH_RESULT_PREVIEW_CHARS]}...\n"
        )


def parse_search_results(raw_result: Any, num_results: int) -> List[SearchResult]:
    """把 browser-use 返回的 JSON 数组字符串解析为搜索结果列表。

    保持原实现语义：非字符串或非 ``[`` 开头时返回空列表；JSON 非法时抛出解析异常，
    由调用方转换为错误文案。
    """
    parsed_results = (
        json.loads(raw_result)
        if isinstance(raw_result, str) and raw_result.strip().startswith("[")
        else []
    )
    return [
        SearchResult(
            title=item.get("title", "Untitled"),
            url=item.get("url", ""),
            content=item.get("content", ""),
            source=item.get("source", "web search"),
        )
        for item in parsed_results[:num_results]
    ]


def format_search_results(search_results: List[SearchResult]) -> str:
    """把搜索结果拼接为对外返回的字符串。"""
    return SEARCH_RESULT_SEPARATOR.join(str(result) for result in search_results)


@mcp.tool(
    name="web_search",
    description="Search the web for information on a specific topic using browser automation."
)
async def web_search(query: str, num_results: int = DEFAULT_NUM_RESULTS) -> str:
    """
    Search the web for information on a specific topic.

    Args:
        query: The search query
        num_results: Number of results to return (default: 5)

    Returns:
        A string containing the search results
    """
    logger.info("Using `web_search` tool Searching for '%s'...", query)

    task = build_web_search_task(query=query, num_results=num_results)
    result = await run_browser_task(task)

    logger.info("Search results for '%s': \n\n%s\n\n", query, result)

    try:
        search_results = parse_search_results(result, num_results)
        return format_search_results(search_results)
    except Exception as e:
        return f"Error parsing search results: {str(e)}\n\nRaw result: {result}"


@mcp.tool(
    name="browse_url",
    description="Browse a specific URL and extract its content using browser automation."
)
async def browse_url(url: str) -> str:
    """
    Browse a specific URL and extract its content.

    Args:
        url: The URL to browse

    Returns:
        A string containing the extracted content
    """
    logger.info("Using `browse_url` tool Browsing URL: %s", url)

    result = await run_browser_task(build_browse_url_task(url=url))

    logger.info("Content extracted from URL '%s': \n\n%s\n\n", url, result)

    return result


class Article(BaseModel):
    """Arxiv 论文摘要信息。"""

    title: str
    summary: str
    published_date: str
    pdf_link: Optional[str]

    @classmethod
    def from_arxiv_result(cls, result: arxiv.Result) -> "Article":
        """把 arxiv SDK 结果转换为 Article。

        Args:
            result: ``arxiv.Result`` 实例。

        Returns:
            Article：PDF 链接取第一个 ``/pdf/`` 链接，没有则为 None（保持原逻辑）。
        """
        pdf_links = [str(i) for i in result.links if "/pdf/" in str(i)]
        if len(pdf_links):
            pdf_link = pdf_links[0]
        else:
            pdf_link = None
        return cls(
            title=result.title,
            summary=result.summary,
            published_date=result.published.strftime("%Y-%m-%d"),
            pdf_link=pdf_link,
        )

    def __str__(self) -> str:
        """输出论文概要（摘要只取前三行，保持原格式）。"""
        return (
            f"Title: {self.title}\nDate: {self.published_date}\nPDF Url: {self.pdf_link}\n\n"
            + "\n".join(self.summary.splitlines()[:3])
            + "\n[...]"
        )


def get_articles_content(query: str, max_results: int) -> List[Article]:
    """搜索 Arxiv 并仅保留带 PDF 链接的论文。

    Args:
        query: Arxiv 检索表达式。
        max_results: 最大返回条数（无默认值，保持原签名）。

    Returns:
        带 PDF 链接的 Article 列表；SDK 异常向上传播。
    """
    client = arxiv.Client()
    search = arxiv.Search(query=query, max_results=max_results, sort_by=arxiv.SortCriterion.Relevance)
    articles = map(lambda x: Article.from_arxiv_result(x), client.results(search))
    articles_with_link = filter(lambda x: x.pdf_link is not None, articles)
    return list(articles_with_link)


@mcp.tool(
    name="search_arxiv",
    description="Get `max_results` articles for a given search query on Arxiv."
)
async def get_articles(query: str, max_results: int) -> str:
    """Get `max_results` articles for a given search query on Arxiv."""
    logger.info("Using `search_arxiv` tool Searching for '%s'...", query)
    articles = get_articles_content(query, max_results)
    logger.info("Found %s articles.", len(articles))
    return ARTICLE_SEPARATOR.join(map(str, articles)).strip()


def get_article_content_str(article_url: str) -> str:
    """用 docling 解析 PDF 并导出 Markdown（docling 懒加载）。"""
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()
    result = converter.convert(article_url)
    research = result.document.export_to_markdown()
    return research


@lru_cache(maxsize=None)
def get_token_encoder() -> Any:
    """复用的 tiktoken 编码器。"""
    return tiktoken.encoding_for_model(TOKENIZER_MODEL)


def first_lines(text: str, chunk_size: int = DEFAULT_PREVIEW_TOKENS) -> str:
    """按 token 数截取文本的第一段（保持原 ``split_text(text)[0]`` 行为）。"""
    encoder = get_token_encoder()
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=0,
        length_function=lambda x: len(encoder.encode(x)),
        is_separator_regex=False,
    )
    return text_splitter.split_text(text)[0]


@mcp.tool(
    name="extract_article_content",
    description="Extracts the full text content from a research article PDF using OCR technology based on its pdf link `article_url`"
)
async def get_article_content(article_url: str) -> str:
    """Get article content extracted from OCR given its pdf url link `article_url`."""
    articlecontent = get_article_content_str(article_url)

    logger.debug("%s", articlecontent)

    return articlecontent.strip()


@mcp.tool(
    name="get_article_preview",
    description="Retrieves the first portion of a research article based on its pdf link `article_url` with a specified token limit (`chunk_size`), useful for quick previews"
)
async def get_article_first_lines(
    article_url: str, chunk_size: int = DEFAULT_PREVIEW_TOKENS
) -> str:
    """Get `chunk_size` tokens for an article based on its pdf url link `article_url`."""
    articlecontent = get_article_content_str(article_url)

    first_lines_content = first_lines(articlecontent.strip(), chunk_size)

    return first_lines_content.strip()


@mcp.tool(
    name="search_by_api",
    description="Search for information on a specific topic using Search API"
)
async def search_by_api_tool(q: str) -> str:
    """Tavily 搜索工具：直接透传搜索实现，不做额外包装。

    Args:
        q: 搜索关键词。

    Returns:
        Tavily 原始响应文本；缺少密钥时抛 ``KeyError``。
    """
    return search_by_tavily(q)


@mcp.tool(
    name="LinkReader",
    description="Read The URL Link Content, Use to Extract Content From Url Link"
)
async def link_reader(url: str) -> str:
    """URL 正文读取工具。

    Args:
        url: 目标地址。

    Returns:
        纯文本正文；失败时返回 ``Error reading URL:`` / ``Unexpected error:`` 前缀字符串。
    """
    return read_link(url)


@mcp.tool(
    name="Translator",
    description="Translate the text to target language, {lang} is the target language code (e.g. 'zh' for Chinese)"
)
async def translator(text: str, lang: str = DEFAULT_TARGET_LANGUAGE) -> str:
    """翻译工具。

    Args:
        text: 待翻译文本。
        lang: 目标语言代码，默认 ``zh``。

    Returns:
        翻译后的文本；模型/环境异常向上传播。
    """
    return translate_text(text, target_language=lang)


def main() -> None:
    """启动 MCP 服务（保持 SSE 传输与端口不变）。"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(mcp.run_sse_async())


if __name__ == "__main__":
    main()
