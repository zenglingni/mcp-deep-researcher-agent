"""研究流水线（LangGraph）。

节点顺序：理解任务 → 收集数据 → 分析数据 → 生成报告 → 翻译报告。
模型与日期均可注入，默认按 ``GRAPH_MODEL_ENV`` 懒加载 ChatOpenAI。

现状说明：该流水线当前**未被任何入口调用**（HTTP 入口走 ``research_service``），
属于历史遗留模块；本次结构重构保持其行为与可导入性，是否下线另立任务评估。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.graph import END, StateGraph

from .config import GRAPH_MODEL_ENV, build_chat_model, current_date_str
from .prompts import (
    build_data_analysis_prompt,
    build_data_collection_prompt,
    build_report_prompt,
    build_task_understanding_prompt,
    build_translation_prompt,
)

logger = logging.getLogger(__name__)

# 模拟取数条目的固定文案（保持原有占位行为）
SIMULATED_RESEARCH_SOURCE = "Simulated data collection"
SIMULATED_RESEARCH_CONTENT = (
    "This is where the actual data collection would happen using the browser_server tools."
)


class AgentState(TypedDict):
    """研究流水线状态（字段名与结构为对外契约，不可改动）。

    Attributes:
        messages: 会话消息序列，节点按顺序追加 AI 消息。
        research_data: 收集到的研究数据（当前为模拟占位条目）。
        report: 最终报告文本（生成节点写入，翻译节点覆盖）。
    """

    messages: List[BaseMessage]
    research_data: List[Dict[str, Any]]
    report: str


def make_graph(
    *,
    llm: Optional[BaseChatModel] = None,
    current_date: Optional[str] = None,
):
    """构建并编译研究流水线。

    Args:
        llm: 聊天模型，缺省时按环境变量懒加载。
        current_date: 提示词中的日期（YYYY-MM-DD），缺省取当天。

    Returns:
        LangGraph 编译后的可执行图（同步 ``invoke`` / 异步 ``ainvoke``）。

    注意：节点沿用原实现的"原地修改 state 并返回"语义，不做不可变拷贝，
    以免改变 LangGraph 的状态合并行为。
    """
    model = llm if llm is not None else build_chat_model(GRAPH_MODEL_ENV)
    today = current_date or current_date_str()

    def understand_task(state: AgentState) -> AgentState:
        """节点 1：理解任务并生成研究计划。

        追加一条 AI 消息，并重置 ``research_data``；原地修改并返回 state。
        """
        messages = state["messages"]
        last_message = messages[-1].content if messages else ""

        prompt = build_task_understanding_prompt(current_date=today, last_message=last_message)
        logger.debug("understand_task prompt: %s", prompt)

        response = model.invoke([HumanMessage(content=prompt)])
        state["messages"].append(AIMessage(content=response.content))
        state["research_data"] = []
        return state

    def collect_data(state: AgentState) -> AgentState:
        """节点 2：按研究计划收集数据。

        当前使用固定模拟条目（``SIMULATED_RESEARCH_*``），不调用真实工具。
        """
        messages = state["messages"]
        research_plan = messages[-1].content if messages else ""

        prompt = build_data_collection_prompt(current_date=today, research_plan=research_plan)
        logger.debug("collect_data prompt: %s", prompt)

        response = model.invoke([HumanMessage(content=prompt)])
        state["messages"].append(AIMessage(content=response.content))

        # 模拟收集数据（真实实现会通过 browser_server 工具完成）
        state["research_data"].append(
            {"source": SIMULATED_RESEARCH_SOURCE, "content": SIMULATED_RESEARCH_CONTENT}
        )
        return state

    def analyze_data(state: AgentState) -> AgentState:
        """节点 3：分析已收集数据并追加 AI 消息。"""
        research_data = state["research_data"]

        prompt = build_data_analysis_prompt(current_date=today, research_data=research_data)
        logger.debug("analyze_data prompt: %s", prompt)

        response = model.invoke([HumanMessage(content=prompt)])
        state["messages"].append(AIMessage(content=response.content))
        return state

    def generate_report(state: AgentState) -> AgentState:
        """节点 4：生成最终报告，并写入 ``state['report']``。"""
        messages = state["messages"]
        analysis = messages[-1].content if messages else ""

        prompt = build_report_prompt(current_date=today, analysis=analysis)
        logger.debug("generate_report prompt: %s", prompt)

        response = model.invoke([HumanMessage(content=prompt)])
        state["messages"].append(AIMessage(content=response.content))
        state["report"] = response.content
        return state

    def translate_report(state: AgentState) -> AgentState:
        """节点 5：翻译报告并覆盖 ``state['report']``（保持原行为）。"""
        messages = state["messages"]
        analysis = messages[-1].content if messages else ""

        prompt = build_translation_prompt(current_date=today, analysis=analysis)
        logger.debug("translate_report prompt: %s", prompt)

        response = model.invoke([HumanMessage(content=prompt)])
        state["messages"].append(AIMessage(content=response.content))
        state["report"] = response.content
        return state

    workflow = StateGraph(AgentState)

    workflow.add_node("understand_task", understand_task)
    workflow.add_node("collect_data", collect_data)
    workflow.add_node("analyze_data", analyze_data)
    workflow.add_node("generate_report", generate_report)
    workflow.add_node("translate_report", translate_report)

    workflow.add_edge("understand_task", "collect_data")
    workflow.add_edge("collect_data", "analyze_data")
    workflow.add_edge("analyze_data", "generate_report")
    workflow.add_edge("generate_report", "translate_report")
    workflow.add_edge("translate_report", END)

    workflow.set_entry_point("understand_task")

    return workflow.compile()
