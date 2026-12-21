"""Agent 流程层：ReAct 工具调用顺序、参数、终止时机与 recursion_limit。

模型使用 FakeToolCallingModel（脚本化），工具为真实 LangChain 工具，全程离线。
"""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.errors import GraphRecursionError
from langgraph.prebuilt import create_react_agent

from fakes import FakeToolCallingModel
from meta import case


def _tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@case(
    layer="agent",
    tag="positive",
    risk="P0",
    purpose="校验 ReAct 按脚本顺序执行工具并正确终止",
    inputs="模型先请求 fake_search(query='mcp')，再返回最终答案",
    expected="工具被调用一次且参数为 mcp，模型共被调用两次，最终消息为答案",
    judge="工具副作用列表 + 调用次数 + 最终消息断言",
)
def test_react_calls_tool_then_terminates():
    calls = []

    @tool
    def fake_search(query: str) -> str:
        """搜索工具。"""
        calls.append(query)
        return "result-for-mcp"

    model = FakeToolCallingModel(
        responses=[
            _tool_call("fake_search", {"query": "mcp"}, "call-1"),
            AIMessage(content="final answer"),
        ]
    )
    agent = create_react_agent(model, [fake_search])

    result = agent.invoke({"messages": [HumanMessage(content="research mcp")]})

    assert calls == ["mcp"]
    assert len(model.invocations) == 2
    assert result["messages"][-1].content == "final answer"


@case(
    layer="agent",
    tag="boundary",
    risk="P1",
    purpose="校验模型直接给出答案时不产生任何工具调用",
    inputs="模型首轮直接返回最终答案",
    expected="工具调用次数为 0，模型仅被调用一次",
    judge="副作用与调用次数断言",
)
def test_react_terminates_without_tool_call():
    calls = []

    @tool
    def fake_search(query: str) -> str:
        """搜索工具。"""
        calls.append(query)
        return "result"

    model = FakeToolCallingModel(responses=[AIMessage(content="direct answer")])
    agent = create_react_agent(model, [fake_search])

    result = agent.invoke({"messages": [HumanMessage(content="hi")]})

    assert calls == []
    assert len(model.invocations) == 1
    assert result["messages"][-1].content == "direct answer"


@case(
    layer="agent",
    tag="positive",
    risk="P1",
    purpose="校验多工具场景下工具选择与参数匹配",
    inputs="模型请求 second_tool(query='papers')",
    expected="仅 second_tool 被调用，参数为 papers",
    judge="调用工具名与参数断言",
)
def test_react_selects_expected_tool():
    calls = []

    @tool
    def first_tool(query: str) -> str:
        """网页搜索。"""
        calls.append(("first", query))
        return "web"

    @tool
    def second_tool(query: str) -> str:
        """论文搜索。"""
        calls.append(("second", query))
        return "papers"

    model = FakeToolCallingModel(
        responses=[
            _tool_call("second_tool", {"query": "papers"}, "call-2"),
            AIMessage(content="done"),
        ]
    )
    agent = create_react_agent(model, [first_tool, second_tool])

    agent.invoke({"messages": [HumanMessage(content="find papers")]})

    assert calls == [("second", "papers")]


@case(
    layer="agent",
    tag="boundary",
    risk="P1",
    purpose="校验 recursion_limit 生效，避免无限工具循环",
    inputs="模型持续请求工具，recursion_limit=3",
    expected="抛出 GraphRecursionError",
    judge="异常类型断言",
)
def test_react_respects_recursion_limit():
    @tool
    def loop_tool(query: str) -> str:
        """循环工具。"""
        return "again"

    responses = [_tool_call("loop_tool", {"query": "x"}, f"call-{i}") for i in range(10)]
    model = FakeToolCallingModel(responses=responses)
    agent = create_react_agent(model, [loop_tool])

    with pytest.raises(GraphRecursionError):
        agent.invoke({"messages": [HumanMessage(content="loop")]}, {"recursion_limit": 3})
