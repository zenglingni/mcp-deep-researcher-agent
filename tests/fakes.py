"""离线测试替身：模型、MCP 客户端、ReAct 代理、消息。

所有替身都只做确定性行为，不发起网络请求；用于满足"单元层隔离真实 LLM"的要求。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, List, Optional, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class FakeChatModel:
    """最小聊天模型替身，支持同步 ``invoke`` 与异步 ``astream``。"""

    def __init__(
        self,
        responses: Optional[Iterable[str]] = None,
        stream_chunks: Optional[Iterable[str]] = None,
    ) -> None:
        self._responses: List[str] = list(responses or [])
        self._stream_chunks: List[str] = list(stream_chunks or [])
        self.invocations: List[Any] = []
        self.stream_prompts: List[Any] = []

    def invoke(self, messages: Any, config: Any = None, **kwargs: Any) -> AIMessage:
        self.invocations.append(messages)
        content = self._responses.pop(0) if self._responses else f"response-{len(self.invocations)}"
        return AIMessage(content=content)

    async def astream(self, prompt: Any, config: Any = None, **kwargs: Any):
        self.stream_prompts.append(prompt)
        for chunk in self._stream_chunks:
            yield AIMessage(content=chunk)


class FakeToolCallingModel(BaseChatModel):
    """脚本化"工具调用模型"替身，可直接传给 ``create_react_agent``。

    通过 ``responses`` 预置 AIMessage 序列（可含 ``tool_calls``），记录每次
    模型收到的消息，便于断言 ReAct 的工具调用顺序、参数与终止时机。
    """

    responses: List[AIMessage] = Field(default_factory=list)
    invocations: List[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-tool-calling"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "FakeToolCallingModel":
        """create_react_agent 会先 bind_tools；替身直接返回自身。"""
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self.invocations.append(list(messages))
        message = self.responses.pop(0) if self.responses else AIMessage(content="done")
        return ChatResult(generations=[ChatGeneration(message=message)])


@dataclass
class FakeMessage:
    """带 ``type`` 属性的消息替身（tool / ai 等）。"""

    type: str
    content: str


class FakeMCPClient:
    """MCP 客户端替身。"""

    def __init__(self, tools: Sequence[Any] = ()) -> None:
        self.tools = list(tools)

    async def get_tools(self) -> List[Any]:
        return self.tools


class FakeAgent:
    """ReAct 代理替身，记录调用参数并返回固定结果。"""

    def __init__(self, response: Optional[dict] = None) -> None:
        self.response = response if response is not None else {"messages": []}
        self.calls: List[Any] = []

    async def ainvoke(self, payload: Any, config: Any = None) -> dict:
        self.calls.append((payload, config))
        return self.response
