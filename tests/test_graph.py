"""graph 模块测试：节点顺序、状态更新与注入。"""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from fakes import FakeChatModel
from mcp_deep_researcher.graph import SIMULATED_RESEARCH_CONTENT, SIMULATED_RESEARCH_SOURCE, make_graph

DATE = "2026-01-01"


def _prompts(model: FakeChatModel):
    return [invocation[0].content for invocation in model.invocations]


def test_make_graph_runs_five_nodes_in_order():
    model = FakeChatModel(responses=["plan", "collection", "analysis", "report", "translated"])
    graph = make_graph(llm=model, current_date=DATE)

    result = graph.invoke(
        {"messages": [HumanMessage(content="量子计算")], "research_data": [], "report": ""}
    )

    prompts = _prompts(model)
    assert len(prompts) == 5
    assert "I need to understand the research task" in prompts[0]
    assert "Based on my research plan" in prompts[1]
    assert "I have collected the following research data" in prompts[2]
    assert "I need to generate a comprehensive research report" in prompts[3]
    assert "I need to translate the research report" in prompts[4]

    assert all(f"Current Date: {DATE}" in prompt for prompt in prompts)
    assert "量子计算" in prompts[0]
    assert "plan" in prompts[1]
    assert "Simulated data collection" in prompts[2]
    assert "analysis" in prompts[3]
    assert "report" in prompts[4]


def test_make_graph_updates_state_like_before():
    model = FakeChatModel(responses=["plan", "collection", "analysis", "report", "translated"])
    graph = make_graph(llm=model, current_date=DATE)

    result = graph.invoke(
        {"messages": [HumanMessage(content="topic")], "research_data": [], "report": ""}
    )

    assert result["report"] == "translated"
    assert [message.content for message in result["messages"]] == [
        "topic",
        "plan",
        "collection",
        "analysis",
        "report",
        "translated",
    ]
    assert result["research_data"] == [
        {"source": SIMULATED_RESEARCH_SOURCE, "content": SIMULATED_RESEARCH_CONTENT}
    ]


def test_make_graph_handles_empty_messages():
    model = FakeChatModel()
    graph = make_graph(llm=model, current_date=DATE)

    result = graph.invoke({"messages": [], "research_data": [], "report": ""})

    prompts = _prompts(model)
    assert len(prompts) == 5
    assert "Current Date: 2026-01-01" in prompts[0]
    assert result["report"] == "response-5"
    assert len(result["messages"]) == 5
