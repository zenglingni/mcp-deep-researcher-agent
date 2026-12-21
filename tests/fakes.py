"""离线测试替身：模型、MCP 客户端、ReAct 代理、消息。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, List, Optional, Sequence

from langchain_core.messages import AIMessage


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
