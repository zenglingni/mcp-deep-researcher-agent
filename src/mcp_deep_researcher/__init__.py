"""mcp-deep-researcher-agent 业务包。

模块划分（均为"导入即安全"，不在此处触发环境变量读取或网络 IO）：

- :mod:`config`：环境变量、模型工厂、日期
- :mod:`prompts`：全部提示词模板（内容冻结，改动需走指纹测试）
- :mod:`research_service`：ReAct 取数 + 报告流式编排
- :mod:`graph`：LangGraph 五节点研究流水线（当前未接线）
- :mod:`client_server`：FastAPI ``POST /research`` 入口
- :mod:`research_server`：FastMCP 8 个工具入口
- :mod:`streamlit_app`：Streamlit UI 入口
- :mod:`read_link` / :mod:`search_api` / :mod:`translate_api`：工具能力实现

包本身不导出任何重对象，避免 `import mcp_deep_researcher` 触发 LLM / MCP 初始化。
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
