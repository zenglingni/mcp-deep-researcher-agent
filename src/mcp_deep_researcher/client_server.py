"""研究服务 FastAPI 入口。

对外契约保持不变：``POST /research`` 接收 topic/depth/format，返回 ``text/plain`` 流式响应；
流式协议与错误包由 :mod:`research_service` 统一实现。本模块只做契约声明与依赖装配。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

import uvicorn
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .config import GRAPH_MODEL_ENV, build_chat_model, current_date_str, env_or_default
from .research_service import stream_research

SERVICE_PORT = 8080          # 保持原端口
SERVICE_HOST = "0.0.0.0"     # 保持原绑定地址（无鉴权为既有风险，已登记）
MCP_SERVER_NAME = "research"  # MCP 客户端里的服务标识
DEFAULT_BROWSER_SERVER_URL = "http://localhost:8000/sse"  # MCP SSE 默认地址
BROWSER_SERVER_URL_ENV = "BROWSER_SERVER_URL"

app = FastAPI(title="Deep Research Report API")

current_date = current_date_str()


class ResearchRequest(BaseModel):
    """研究请求体（保持原有字段与默认值）。"""

    topic: str
    depth: Optional[str] = "shallow"  # "shallow", "medium", "deep"
    format: Optional[str] = "markdown"  # "markdown", "text"


class ResearchResponse(BaseModel):
    """研究响应体（保留原有结构，供上游按需引用）。"""

    report: str
    sources: List[Dict[str, str]]


def get_research_model() -> Any:
    """懒加载报告模型（按环境变量键缓存）。"""
    return build_chat_model(GRAPH_MODEL_ENV)


def create_mcp_client() -> Any:
    """创建 MCP 客户端；重依赖在调用时导入，避免模块导入即依赖 MCP 协议栈。"""
    from langchain_mcp_adapters.client import MultiServerMCPClient

    return MultiServerMCPClient({
        MCP_SERVER_NAME: {
            "url": env_or_default(BROWSER_SERVER_URL_ENV, DEFAULT_BROWSER_SERVER_URL),
            "transport": "sse",
        }
    })


def create_agent(model: Any, tools: Sequence[Any]) -> Any:
    """创建 ReAct 代理。"""
    from langgraph.prebuilt import create_react_agent

    return create_react_agent(model, tools)


@app.post("/research")
async def research(request: ResearchRequest):
    """处理研究请求并以流式方式返回报告与引用源。

    对外契约（不可变）：
    - 路由：``POST /research``；
    - 请求体：``topic`` / ``depth`` / ``format``；
    - 响应：``text/plain`` 流，正文块 + ``\\nENDOFTEXTSTREAM\\n{...}`` 尾包；
    - 异常：流内返回 ``{"error": ..., "sources": []}``，HTTP 状态仍为 200。
    """
    model = get_research_model()

    async def stream_report_content():
        """把编排生成器适配为 StreamingResponse 所需的异步迭代器。"""
        async for chunk in stream_research(
            topic=request.topic,
            depth=request.depth,
            output_format=request.format,
            model=model,
            mcp_client_factory=create_mcp_client,
            agent_factory=create_agent,
            today=current_date,
        ):
            yield chunk

    return StreamingResponse(stream_report_content(), media_type="text/plain")


def main() -> None:
    """启动 FastAPI 服务（保持原有 host/port 与日志配置不变）。"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(app, host=SERVICE_HOST, port=SERVICE_PORT)


if __name__ == "__main__":
    main()
