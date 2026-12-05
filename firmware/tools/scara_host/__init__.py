# -*- coding: utf-8 -*-
"""scara_host —— 1/8 SCARA 统一 Python 上位机（视觉定位 + 门字形规划 + 数字孪生）

模块划分：
    config.py         配置加载（标定口径 / 视觉参数 / 串口参数）
    link.py           串口链路：后台读线程 + OK 确认 + P 指令 T 全零到位握手 + 急停
    vision.py         俯拍单目：四点单应性标定、无标签目标识别、J4 对齐角
    planner_bridge.py 接入 scara_gate_planner.py（门字形 Z/XY 严格分时编译）
    recorder.py       黑匣子 CSV（~10 Hz）
    twin.py           matplotlib 3D 数字孪生（规划双轨 + 实走轨迹）
    app.py            tkinter 桌面端
    main.py           入口
"""

__version__ = "1.0.0"