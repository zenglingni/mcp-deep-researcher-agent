"""Streamlit 前端：研究报告生成与流式展示。

职责边界：
- 只负责 UI 状态与 HTTP 调用，不承载业务编排；
- ``parse_stream_line`` 是纯函数，负责把服务端"正文 + 尾包"协议解析为
  累积正文与引用源，便于离线单测；
- 运行方式保持 ``streamlit run streamlit_app.py``（根级 shim 转发到本模块）。
"""

import datetime
import json
from typing import Dict, List, Optional, Tuple

import requests
import streamlit as st

from .config import env_or_default

# API endpoint
API_URL_ENV = "API_URL"
DEFAULT_API_URL = "http://localhost:8080"
API_URL = env_or_default(API_URL_ENV, DEFAULT_API_URL)

DEPTH_OPTIONS = ["shallow", "medium", "deep"]
FORMAT_OPTIONS = ["markdown", "text"]
DEFAULT_DEPTH = "medium"
DEFAULT_FORMAT = "markdown"


def parse_stream_line(
    line: str, current_content: str
) -> Tuple[str, Optional[List[Dict[str, str]]]]:
    """解析流式响应中的一行。

    Args:
        line: 服务端返回的单行（不含换行符）。
        current_content: 已累积的正文。

    Returns:
        ``(累积正文, 引用源)``。该行是引用源 JSON 时返回解析出的 sources（可能是空列表），
        否则返回 ``None``，调用方据此判断是否结束读取。

    解析规则（保持原实现的启发式）：
    - 仅当 ``strip()`` 后首尾均为大括号时尝试 ``json.loads``；
    - 解析失败或不是含 ``sources`` 的 dict，则按正文追加一行；
    - 命中 ``sources`` 时不修改正文，直接返回引用源。
    """
    stripped = line.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            return current_content + line + "\n", None
        if isinstance(payload, dict) and "sources" in payload:
            return current_content, payload.get("sources", [])
    return current_content + line + "\n", None


def query_research_api(
    topic: str, depth: str = DEFAULT_DEPTH, format: str = DEFAULT_FORMAT
) -> Optional[requests.Response]:
    """调用研究 API 并返回可迭代的流式响应。

    Args:
        topic: 研究主题。
        depth: 研究深度，默认 medium。
        format: 报告格式，默认 markdown。

    Returns:
        成功时返回 ``requests.Response``（``stream=True``）；连接或请求异常时
        展示 ``st.error`` 并返回 ``None``（保持原 UI 行为）。
    """
    try:
        response = requests.post(
            f"{API_URL}/research",
            headers={"accept": "application/json", "Content-Type": "application/json"},
            json={"topic": topic, "depth": depth, "format": format},
            stream=True  # Enable streaming
        )
        response.raise_for_status() # Raise an exception for bad status codes
        # For streaming, we will process the response line by line or chunk by chunk
        # The actual processing will happen where this function is called.
        return response
    except requests.exceptions.RequestException as e:
        st.error(f"Error connecting to API: {e}")
        return None
    except Exception as e:
        st.error(f"An unexpected error occurred: {e}")
        print(e)
        return None


def save_report(report: str, filename: str) -> str:
    """Save the report to a file"""
    with open(filename, "w", encoding="utf-8") as f:
        f.write(report)
    return filename


def main() -> None:
    """渲染 Streamlit 页面（侧边栏报告列表 + 主区生成/展示）。"""
    # Set up the page
    st.set_page_config(
        page_title="Deep Research Report Generator",
        page_icon="📚",
        layout="wide"
    )

    st.title("📚 Deep Research Report Generator")
    st.subheader("Generate comprehensive research reports on any topic")

    # Initialize session state
    if "reports" not in st.session_state:
        st.session_state.reports = {}

    if "current_report_id" not in st.session_state:
        st.session_state.current_report_id = None

    if "next_report_id" not in st.session_state:
        st.session_state.next_report_id = 1

    # Sidebar for navigation and settings
    with st.sidebar:
        st.header("Navigation")

        # New report button
        if st.button("New Report", key="new_report_btn"):
            new_id = st.session_state.next_report_id
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            st.session_state.reports[new_id] = {
                "title": f"Report {new_id} ({timestamp})",
                "content": "",
                "sources": [],
                "timestamp": timestamp
            }
            st.session_state.current_report_id = new_id
            st.session_state.next_report_id += 1
            st.rerun()

        # Display list of reports
        st.write("### Your Reports")
        report_options = {
            str(report_id): report_data["title"]
            for report_id, report_data in st.session_state.reports.items()
        }

        if report_options:
            selected_report = str(st.session_state.current_report_id or list(report_options.keys())[0])
            selected_report = st.radio(
                "Select a report:",
                options=list(report_options.keys()),
                format_func=lambda x: report_options[x],
                label_visibility="collapsed",
                index=list(report_options.keys()).index(selected_report) if selected_report in report_options else 0
            )

            if int(selected_report) != st.session_state.current_report_id:
                st.session_state.current_report_id = int(selected_report)
                st.rerun()

        # Settings
        st.header("Settings")
        research_depth = st.select_slider(
            "Research Depth",
            options=DEPTH_OPTIONS,
            value=DEFAULT_DEPTH,
            help="Controls how detailed the research will be"
        )

        output_format = st.radio(
            "Output Format",
            options=FORMAT_OPTIONS,
            index=0,
            help="Format of the generated report"
        )

    # Main content area
    if not st.session_state.reports:
        # No reports yet, show welcome message
        st.info("Welcome! Click 'New Report' in the sidebar to get started.")
    else:
        # Show the current report
        current_report = st.session_state.reports[st.session_state.current_report_id]

        # Input form
        with st.form("research_form"):
            topic = st.text_input("Research Topic", placeholder="Enter a topic to research...")
            col1, col2 = st.columns([3, 1])
            with col1:
                submit_button = st.form_submit_button("Generate Report")
            with col2:
                clear_button = st.form_submit_button("Clear")

        if submit_button and topic:
            report_placeholder = st.empty() # Placeholder for streaming the report
            current_report_content = ""
            current_report_sources = []
            
            with st.spinner("Researching and generating report... This may take a few minutes."):
                response_stream = query_research_api(topic, research_depth, output_format)

                if response_stream:
                    try:
                        # 服务端先流式返回正文，最后返回一行引用源 JSON
                        for line_bytes in response_stream.iter_lines():
                            line = line_bytes.decode('utf-8')
                            current_report_content, parsed_sources = parse_stream_line(
                                line, current_report_content
                            )
                            if parsed_sources is not None:
                                current_report_sources = parsed_sources
                                # 收到引用源即视为正文流结束
                                break
                            report_placeholder.markdown(current_report_content)

                        # 确保流结束后展示最终内容（含引用源为最后一行的情况）
                        report_placeholder.markdown(current_report_content)

                        if not current_report_content and not current_report_sources:
                            st.error("Received empty response from server.")
                            current_report_content = "Error: Empty response."
                            report_placeholder.markdown(current_report_content)

                    except requests.exceptions.RequestException as e:
                        st.error(f"Error during streaming: {e}")
                        current_report_content = f"Error: Could not stream report. {e}"
                        report_placeholder.markdown(current_report_content)
                    except Exception as e:
                        st.error(f"Error processing streamed response: {e}")
                        current_report_content = f"Error: {e}"
                        report_placeholder.markdown(current_report_content)

                    # Update the current report in session state
                    current_report["content"] = current_report_content
                    current_report["sources"] = current_report_sources
                    current_report["title"] = f"Report on: {topic}"
                    current_report["timestamp"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                    st.session_state.reports[st.session_state.current_report_id] = current_report
                    st.rerun() # Rerun to update the display properly after spinner
                else:
                    st.error("Failed to connect to the research API.")
                    current_report["content"] = "Error: Could not connect to API."
                    report_placeholder.markdown(current_report["content"])

        if clear_button:
            current_report["content"] = ""
            current_report["sources"] = []
            st.session_state.reports[st.session_state.current_report_id] = current_report

        # Display the report
        if current_report["content"]:
            st.header(current_report["title"])
            st.write(f"*Generated on: {current_report['timestamp']}*")

            # Display tabs for report and sources
            tab1, tab2 = st.tabs(["Report", "Sources"])

            with tab1:
                st.markdown(current_report["content"])

                # Download button
                report_filename = f"report_{st.session_state.current_report_id}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.md"
                st.download_button(
                    label="Download Report",
                    data=current_report["content"],
                    file_name=report_filename,
                    mime="text/markdown"
                )

            with tab2:
                if current_report["sources"]:
                    for i, source in enumerate(current_report["sources"], 1):
                        st.write(f"{i}. [{source.get('url', 'Unknown source')}]({source.get('url', '#')})")
                else:
                    st.info("No sources found for this report.")
        else:
            st.info("Enter a research topic and click 'Generate Report' to create a new report.")

    # Footer
    st.caption("Deep Research Report Generator powered by browser-use, LangGraph, and MCP")


if __name__ == "__main__":
    main()
