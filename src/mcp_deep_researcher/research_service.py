"""研究报告编排核心。

把原先内联在 FastAPI 路由里的提示词拼装、工具消息提取、引用源抽取、流式协议
拆成纯函数 + 依赖注入的异步生成器，便于离线替身测试；对外流式协议保持不变：
文本块 → ``\\nENDOFTEXTSTREAM\\n{json}``；异常时仅返回 ``{"error": ..., "sources": []}``。

执行顺序：
1. 通过工厂创建 MCP 客户端并拉取工具列表；
2. 通过工厂创建 ReAct 代理，注入取数提示词并执行（recursion_limit=10）；
3. 抽取 ``type == "tool"`` 的消息文本，空则使用固定兜底文案；
4. 用取数结果拼报告提示词，``astream`` 逐块产出并累积全文；
5. 从"取数文本 + 报告全文"按出现顺序抽取 URL 去重；
6. 追加流式尾包；任何异常都转为错误包，不向 HTTP 层抛出（保持原 200 语义）。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, AsyncIterator, Callable, Dict, List, Mapping, Sequence

from .config import current_date_str
from .prompts import (
    build_research_agent_prompt,
    build_source_report_prompt,
    resolve_depth_instruction,
)

logger = logging.getLogger(__name__)

# 流式协议分隔标记（客户端依赖该常量，禁止随意修改）
END_OF_TEXT_STREAM_MARKER = "\nENDOFTEXTSTREAM\n"

# ReAct 代理单次研究允许的最大递归步数
RESEARCH_RECURSION_LIMIT = 10

# ReAct 消息中工具结果的 type 取值
TOOL_MESSAGE_TYPE = "tool"

NO_INFORMATION_FALLBACK = "No information was gathered by the agent."

URL_PATTERN = re.compile(r"https?://[^\s]+")


def extract_tool_output(messages: Sequence[Any]) -> str:
    """拼接 ReAct 消息里工具消息的文本内容，无内容时返回兜底文案。"""
    output = "\n".join(
        message.content
        for message in messages
        if hasattr(message, "content") and message.content and message.type == TOOL_MESSAGE_TYPE
    )
    return output or NO_INFORMATION_FALLBACK


def extract_source_urls(*texts: str) -> List[Dict[str, str]]:
    """按出现顺序抽取 URL 并去重，返回 ``[{"url": ...}]`` 结构。"""
    sources: List[Dict[str, str]] = []
    seen: set[str] = set()
    for text in texts:
        for url in URL_PATTERN.findall(text):
            if url not in seen:
                seen.add(url)
                sources.append({"url": url})
    return sources


def build_stream_metadata(sources: Sequence[Mapping[str, str]]) -> str:
    """构造流式响应尾包：报告完整标记 + 引用源。"""
    return END_OF_TEXT_STREAM_MARKER + json.dumps(
        {"report_complete": True, "sources": list(sources)}
    )


def build_error_payload(error: BaseException) -> str:
    """构造流内错误包（不抛出异常，保持原 HTTP 200 语义）。"""
    return json.dumps({"error": str(error), "sources": []})


async def stream_research(
    *,
    topic: str,
    depth: str | None,
    output_format: str | None,
    model: Any,
    mcp_client_factory: Callable[[], Any],
    agent_factory: Callable[[Any, Sequence[Any]], Any],
    today: str | None = None,
) -> AsyncIterator[str]:
    """执行一次研究的流式编排。

    Args:
        topic: 研究主题。
        depth: 研究深度（未知值回落 medium）。
        output_format: 报告格式（原样透传到提示词）。
        model: 聊天模型（需提供 ``astream``）。
        mcp_client_factory: 返回 MCP 客户端的工厂，客户端需提供 ``get_tools``。
        agent_factory: 创建 ReAct 代理的工厂，签名 ``(model, tools)``。
        today: 提示词中的日期，默认取当天，便于测试注入。
    """
    current_date = today or current_date_str()
    try:
        # 1) 连接 MCP 并获取工具：工厂注入，测试可替换为 FakeMCPClient
        mcp_client = mcp_client_factory()
        tools = await mcp_client.get_tools()
        logger.debug("MCP tools: %s", tools)

        # 2) 创建 ReAct 代理（测试可注入 FakeAgent，避免真实 LLM/浏览器）
        agent = agent_factory(model, tools)

        research_prompt = build_research_agent_prompt(
            current_date=current_date,
            topic=topic,
            depth_instruction=resolve_depth_instruction(depth),
            output_format=output_format,
        )
        logger.debug("research prompt: %s", research_prompt)

        # 3) 取数：保持原 recursion_limit=10，消息以纯字符串传入
        agent_response_data = await agent.ainvoke(
            {"messages": research_prompt},
            {"recursion_limit": RESEARCH_RECURSION_LIMIT},
        )
        logger.debug("agent response: %s", agent_response_data)

        # 3.1) 仅拼接工具消息；无工具输出时使用固定兜底文案
        gathered_information_text = extract_tool_output(agent_response_data.get("messages", []))
        logger.debug("gathered information: %s", gathered_information_text)

        report_prompt = build_source_report_prompt(
            gathered_information=gathered_information_text,
            topic=topic,
            depth=depth,
            output_format=output_format,
        )
        logger.debug("report generation prompt: %s", report_prompt)

        # 4) 流式生成报告：逐块 yield，同时累积全文用于抽取引用源
        full_report_content = ""
        async for chunk in model.astream(report_prompt):
            if hasattr(chunk, "content") and chunk.content:
                content_piece = chunk.content
                full_report_content += content_piece
                yield content_piece

        # 5) 引用源 = 取数文本 + 报告全文中的 URL，按出现顺序去重
        sources = extract_source_urls(gathered_information_text, full_report_content)
        # 6) 尾包：客户端依赖该标记切分正文与元数据
        yield build_stream_metadata(sources)
    except Exception as error:  # noqa: BLE001 - 与原实现一致：流内兜底，不向客户端抛错
        logger.exception("Error during research streaming")
        yield build_error_payload(error)


__all__ = [
    "END_OF_TEXT_STREAM_MARKER",
    "NO_INFORMATION_FALLBACK",
    "RESEARCH_RECURSION_LIMIT",
    "build_error_payload",
    "build_stream_metadata",
    "extract_source_urls",
    "extract_tool_output",
    "stream_research",
]
