"""兼容入口：保持 `python research_server.py` 原有命令可用。

实际实现位于 ``src/mcp_deep_researcher/research_server.py``；本文件只做
``src`` 路径注入与 ``main()`` 调用，不包含任何业务逻辑。
"""

import os
import sys

_SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from mcp_deep_researcher.research_server import main  # noqa: E402  (需先注入 src 路径)

if __name__ == "__main__":
    main()
