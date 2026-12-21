"""提示词集中管理。

所有模板与重构前逐字符一致（含缩进与空行），便于版本管理与回归比对；
业务代码只负责传参，不再各自拼接提示词。

维护约束：
- 本文件内容受 ``tests/test_prompt_fingerprints.py`` 的 SHA-256 指纹保护，
  任何字符（含行尾空格、空行）发生变化都会导致测试失败；
- 如需调整提示词，必须先有明确的优化指令，并同步更新指纹基线；
- 模板中的缩进来自原实现代码缩进（8/12 空格），不要"美化"。
"""

from __future__ import annotations

from typing import Any, Dict, Sequence

# graph 节点提示词原始缩进（8 空格）与 MCP 客户端提示词原始缩进（12 空格）
GRAPH_PROMPT_INDENT = " " * 8
AGENT_PROMPT_INDENT = " " * 12

DEFAULT_DEPTH = "medium"

# 深度指令：未知/缺省深度回落 medium（与原 dict.get 行为一致）
DEPTH_INSTRUCTIONS: Dict[str, str] = {
    "shallow": "Conduct a brief overview of the topic, focusing on key points.",
    "medium": "Conduct a comprehensive analysis of the topic, including key aspects and some details.",
    "deep": "Conduct an in-depth analysis of the topic, exploring all relevant aspects in detail.",
}


def resolve_depth_instruction(depth: str | None) -> str:
    """把 depth 参数解析为对应指令文本，未知值回落 medium。

    Args:
        depth: ``"shallow" | "medium" | "deep"``，也可能是任意脏值或 None。

    Returns:
        对应深度的指令句子；未知/None 一律返回 medium（保持原行为）。
    """
    return DEPTH_INSTRUCTIONS.get(depth, DEPTH_INSTRUCTIONS[DEFAULT_DEPTH])


def _join(lines: Sequence[str]) -> str:
    """按原始换行结构拼接：首行前保留一个空行，行间以单个换行连接。

    原实现是行内 f-string 三引号，首字符即为换行、末行带缩进；
    这里用显式行列表复刻该结构，避免缩进被代码格式化工具改动。
    """
    return "\n" + "\n".join(lines)


# ---------------------------------------------------------------------------
# LangGraph 五节点提示词
# 每个 builder 只做字符串拼装，无 IO、无状态，可直接用指纹测试锁定。
# ---------------------------------------------------------------------------


def build_task_understanding_prompt(*, current_date: str, last_message: str) -> str:
    """graph.understand_task 节点提示词。

    Args:
        current_date: 注入的日期字符串（YYYY-MM-DD）。
        last_message: 会话中最后一条用户消息内容。

    Returns:
        完整提示词（含原始 8 空格缩进与首部空行）。
    """
    i = GRAPH_PROMPT_INDENT
    return _join([
        f"{i}Current Date: {current_date}",
        f"{i}----------------------------",
        f"{i}I need to understand the research task and plan my approach. The user has requested:",
        i,
        f"{i}{last_message}",
        i,
        f"{i}I should:",
        f"{i}1. Identify the main research topic",
        f"{i}2. Determine key questions to answer",
        f"{i}3. Plan what information sources to use",
        f"{i}4. Outline the structure of the final report",
        i,
        f"{i}Let me analyze this request and create a research plan.",
        i,
    ])


def build_data_collection_prompt(*, current_date: str, research_plan: str) -> str:
    """graph.collect_data 节点提示词。"""
    i = GRAPH_PROMPT_INDENT
    return _join([
        f"{i}Current Date: {current_date}",
        f"{i}----------------------------",
        f"{i}Based on my research plan:",
        i,
        f"{i}{research_plan}",
        i,
        f"{i}I need to collect relevant data. I should:",
        f"{i}1. Identify key search queries, use `LinkReader` tool to read the content",
        f"{i}2. Determine what specific information to extract",
        f"{i}3. Plan how to organize the collected data",
        i,
        f"{i}Let me outline my data collection strategy.",
        i,
    ])


def build_data_analysis_prompt(*, current_date: str, research_data: Any) -> str:
    """graph.analyze_data 节点提示词。"""
    i = GRAPH_PROMPT_INDENT
    return _join([
        f"{i}Current Date: {current_date}",
        f"{i}----------------------------",
        f"{i}I have collected the following research data:",
        i,
        f"{i}{research_data}",
        i,
        f"{i}I need to analyze this data to extract key insights. I should:",
        f"{i}1. Identify patterns and trends",
        f"{i}2. Extract key facts and figures",
        f"{i}3. Evaluate the reliability of sources",
        f"{i}4. Synthesize the information",
        i,
        f"{i}Let me analyze this data and prepare for report generation.",
        i,
    ])


def build_report_prompt(*, current_date: str, analysis: str) -> str:
    """graph.generate_report 节点提示词。"""
    i = GRAPH_PROMPT_INDENT
    return _join([
        f"{i}Current Date: {current_date}",
        f"{i}----------------------------",
        f"{i}Based on my analysis:",
        i,
        f"{i}{analysis}",
        i,
        f"{i}I need to generate a comprehensive research report. The report should:",
        f"{i}1. Have a clear structure with sections",
        f"{i}2. Present findings in a logical order",
        f"{i}3. Include supporting evidence",
        f"{i}4. Provide actionable recommendations",
        i,
        f"{i}Let me create this report in markdown format.",
        i,
    ])


def build_translation_prompt(*, current_date: str, analysis: str) -> str:
    """graph.translate_report 节点提示词。"""
    i = GRAPH_PROMPT_INDENT
    return _join([
        f"{i}Current Date: {current_date}",
        f"{i}----------------------------",
        f"{i}Based on my analysis:",
        i,
        f"{i}{analysis}",
        i,
        f"{i}I need to translate the research report.",
        i,
    ])


def build_research_agent_prompt(
    *,
    current_date: str,
    topic: str,
    depth_instruction: str,
    output_format: str | None,
) -> str:
    """ReAct 研究代理的取数提示词。"""
    i = AGENT_PROMPT_INDENT
    return _join([
        f"{i}Current Date: {current_date}",
        f"{i}----------------------------",
        f"{i}I need you to research the following topic: {topic}",
        i,
        f"{i}{depth_instruction}",
        i,
        f"{i}Please follow these steps:",
        f"{i}1. According to the user query, choose the best tool to Search the web data for relevant information, tools to choose: `web_search`(for search general information), `search_arxiv`(for search in arxiv papers), `search_by_api`(for search in specific api)",
        f"{i}2. Browse specific URLs for more detailed information using the `LinkReader` tool",
        f"{i}3. After gathering all necessary information, synthesize it into a comprehensive research report.",
        f"{i}4. Translate the report using the `Translator` tool if requested (this part can be enhanced later).",
        i,
        f"{i}The final report should be in {output_format} format and include:",
        f"{i}- A clear title and summary",
        f"{i}- Well-structured sections covering all aspects of the topic",
        f"{i}- Proper citations and references (extract these from the gathered information)",
        f"{i}- Actionable insights and recommendations",
        i,
        f"{i}You MUST now gather the information using the available tools. Once you have sufficient information, use the information to generate the final report.",
        i,
    ])


def build_source_report_prompt(
    *,
    gathered_information: str,
    topic: str,
    depth: str | None,
    output_format: str | None,
) -> str:
    """基于取数结果生成最终报告的提示词。

    注意：原实现中该提示词不含 ``Current Date`` 段，空行为真正的空行，此处保持一致。
    """
    i = AGENT_PROMPT_INDENT
    return _join([
        f"{i}Based on the following research information:",
        f"{i}--- START OF RESEARCH INFORMATION ---",
        f"{i}{gathered_information}",
        f"{i}--- END OF RESEARCH INFORMATION ---",
        "",
        f"{i}And the original research request:",
        f"{i}Topic: {topic}",
        f"{i}Depth: {depth}",
        f"{i}Format: {output_format}",
        "",
        f"{i}Please generate a comprehensive research report. The report should be in {output_format} format and include:",
        f"{i}- A clear title and summary",
        f"{i}- Well-structured sections covering all aspects of the topic",
        f"{i}- Proper citations and references (ensure these are based on the research information)",
        f"{i}- Actionable insights and recommendations",
        "",
        f"{i}The output should be ONLY the report content in the specified format.",
        i,
    ])


def build_web_search_task(*, query: str, num_results: int) -> str:
    """browser-use 搜索任务描述。"""
    return (
        f"Search for information about '{query}'. Find {num_results} high-quality sources. "
        "For each source, extract the title, URL, and relevant content. "
        "Return the results as a JSON array with 'title', 'url', 'content', and 'source' fields."
    )


def build_browse_url_task(*, url: str) -> str:
    """browser-use 页面浏览任务描述。"""
    return (
        f"Visit the URL '{url}'. Extract all relevant content including title, main text, "
        "and any important data. Format the content in a readable way."
    )


def build_translate_prompt(*, text: str, target_language: str) -> str:
    """翻译提示词。"""
    return f"Translate the following text to {target_language}:\n\n{text}"
