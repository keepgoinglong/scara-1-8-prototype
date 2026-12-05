# -*- coding: utf-8 -*-
"""SCARA 1/8 统一上位机入口。

运行方式（在 firmware/tools 目录）：
    py -3 -m scara_host
或双击 启动上位机.bat
"""

import os
import sys

if __package__ in (None, ""):
    # 直接 python main.py 启动时，把 firmware/tools 加入路径
    _TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, _TOOLS)
    from scara_host.app import run  # noqa: E402
else:
    from .app import run  # noqa: E402


def main():
    run()


if __name__ == "__main__":
    main()