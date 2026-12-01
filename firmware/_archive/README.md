# firmware/_archive —— 已归档的历史工程（2026-12-01）

本目录内容仅作课程留档/学习参考，**不是当前在用的固件**，不要让它们参与构建或实机试验。

| 目录 | 说明 | 归档原因 |
|---|---|---|
| `Axis1Test/` | 早期单轴测试固件（单电机 + 简单串口） | 已被四轴固件 `firmware/Axis3Test` 完全取代 |
| `ArmCtl/` | 早期三轴控制工程（含限位引脚规划） | 同上，功能已并入 Axis3Test |
| `esp32_bridge/` | ESP32-C3 无线网页桥接固件 | 课程演示不需要无线（前提：无线模块可留空不用）；其 Z 按钮按 1600 步/mm 编写，与现固件 800 冲突 |

当前固件：`firmware/Axis3Test/Project.uvprojx`（Keil MDK + ARMCC 5.06，`main.c` 保持 UTF-8 with BOM）。
当前上位机：`firmware/tools/robot_panel.ps1`（手动点动/轨迹）与 `firmware/tools/scara_pickplace.py`（自动夹取）。