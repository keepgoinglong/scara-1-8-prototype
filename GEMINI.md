# SCARA 1/8 缩比样机 —— 仓库上下文

> 本文件供 Gemini CLI 自动加载。默认用中文回答。
> 详细的交接材料在 `gemini_handoff/`，索引见 `gemini_handoff/README.md`。

## 项目是什么

福州大学《机械原理及机械设计综合课程设计》课程设计：4 自由度机械臂设计与缩比样机制造（3 人一组，RRRR 为基础构型，选 SCARA 加分）。本仓库是其中一组的完整交付：设计计算、选型报告、图纸、采购清单、STM32 固件、上位机工具、调试日志。

实机是一台 **1/8 缩比 SCARA（RPRR，3 转动 + 1 移动）**，末端为舵机夹爪：

- 主控 STM32F103C8T6（Blue Pill），4×42BYGH40 步进电机 + 4×TMC2209
- J1 大臂 / J2 底座 / J3 Z 升降（T8×2 丝杆）/ J4 小臂 / J5 夹爪
- L1=150 mm，L2=100 mm，工作半径 50–250 mm，Z 有效行程 184 mm（软限位 0–174）
- 24 V 电机电源与 5 V/3.3 V 逻辑电源分开，单点共地；EN 硬件接地、串急停
- 操控：PC 串口面板（PowerShell GUI）与 ESP32-C3 无线网页（演示用，延迟约 260 ms）

当前阶段（2026-11-25 日志）：四轴 + 夹爪全部可独立驱动并通过带载测试，轨迹演示只做到双轴 8 字；机械结构件尚未全部加工装配。

## 真值优先级（先看这个，文档之间互相矛盾）

1. `firmware/Axis3Test/User/main.c` 与 `firmware/tools/robot_panel.ps1` 中的实机标定值（最新）
2. `docs/工作日志_20261125.docx`（提取版 `gemini_handoff/05_文档摘录/工作日志_20261125.md`）的标定总表
3. `README.md`
4. `docs/1_6缩比SCARA样机_电机与电控选型.docx`——这是 **1/6 阶段**的历史报告，尺寸/减速比不适用于 1/8 实机

## 实机硬件事实（as-built）

| 轴 | 关节 | STEP | DIR | 换算 | 软限位 |
|---|---|---|---|---|---|
| J1 | θ2 大臂 | PA0 | PB0 | 2.222 步/°（800 步/圈，1/4 细分） | ±265 步（±119°） |
| J2 | θ1 底座 | PA1 | PB1 | 26.667 步/°（9600 步/圈，3:1 同步带 × 1/16；★2026-12-01 按实物结构改，待 M2 2400 复核） | ±2300 步（±86.25°） |
| J3 | z 升降 | PA2 | PB10 | 800 步/mm（1/8；固件/面板/README 当前统一值） | 0–174 mm |
| J4 | θ3 小臂 | PA3 | PB11 | 2.222 步/°（800 步/圈，1/4 细分） | ±265 步（±119°） |
| J5 | 夹爪 | PA8（TIM1_CH1） | — | 1650/1500/1350 µs，连续旋转模式，1500=停 | — |

公共：EN=PB13（经急停常闭接地，MCU 不驱动）、MS1=PB6、MS2=PB7、UART1 PA9/PA10 @115200。

**实测基线：加速度默认已分轴设置（J1/J2/J4=2000、J3=4000 步/s²，Z 4000 为 2026-12-01 调高待验证）；A=5000 曾致 MCU 掉电复位（历史教训）；Z 限速 ≤7 mm/s（10 mm/s 会失步）。**
**固件协议（2026-12-01 起）：`K` 输出 9 字段 `K p1 p2 p3 p4 t1 t2 t3 t4 en`；`A1..A4` 分轴加速度；运动中 `M` 回 `ERR BUSY`；`TMC*` 为 TMC2209 软串口命令（PB12，试验性）。所有解析 K 的脚本必须按 9 字段处理。**

## 硬约束（不要违反）

- **课程约束**：预算 ≤500 元（1/6 版实算 452 元）；需覆盖点动、寸动、轨迹三种运动模式；3 人小组分工。
- **安全**：烧录、复位、插拔信号线/电机线前必须断 24 V；禁止带电插拔电机线；禁止万用表探针碰通电的 STEP/DIR 线；逻辑电源与电机电源只在电源出口共地；全系统只留一个 3.3 V 源。
- **构建**：STM32 用 Keil MDK 5 + ARMCC 5.06；`main.c` 必须保存为 **UTF-8 with BOM**，否则中文注释报错。不要执行烧录/复位类命令。
- **联动修改**：改引脚、步距换算、细分或限位时，必须同步更新 `firmware/Axis3Test/User/main.c`、`firmware/tools/robot_panel.ps1`、`firmware/tools/fig8*.ps1`、`firmware/tools/test_panel.ps1`、README 及交接文档，否则上位机与固件会失配（历史上多次踩坑）。
- **不要动**二进制交付物（`docs/*.docx|pdf|dxf|xlsx`、`figures/*.png`、`out/*.npz`）；文档改动应改生成脚本后重新生成。
- 未经用户确认，不要改硬件选型（已采购件）、不要大重构、不要改串口协议语义。

## 常用命令（Windows）

- 固件编译：`"C:\Keil_v5\UV4\UV4.exe" -b firmware\Axis3Test\Project.uvprojx -j0 -o build.log`（查看 build.log；不要烧录；本机 UV4 实际在 `D:\keil5\UV4\UV4.exe`）
- 自动夹取仿真自检：`py -3 firmware\tools\scara_pickplace.py --sim --once`
- 控制端回归测试：`py -3 firmware\tools\test_scara_pickplace.py -v`
- 运动学自检：`py -3.13 code\selftest.py`；数值验证：`py -3.13 code\verify.py`（需 numpy，输出 `out/verify.json`；若本机只有 3.12，把 `3.13` 换成 `3.12`）
- 反解验证：`py -3.13 code\ik_scara.py`
- 依赖：numpy、matplotlib、python-docx、openpyxl、ezdxf（生成文档/图纸才需要）

## 文件地图

- `firmware/Axis3Test/User/main.c` —— 最终固件（约 1090 行，四轴 + 夹爪，TIM3 100 kHz 软件 DDS 发脉冲，1 ms 规划，分轴加速度）
- `firmware/_archive/` —— 已归档历史工程（Axis1Test、ArmCtl、esp32_bridge），不参与构建
- `firmware/tools/scara_pickplace.py` —— Python 自动夹取控制端（GUI/CLI、示教 JSON、到位握手、仿真模式）
- `firmware/tools/test_scara_pickplace.py` —— 控制端离线回归测试（9 项）
- `firmware/tools/` —— robot_panel（四轴 GUI）、test_panel、serial_console、fig8/fig8_rz 轨迹、stm32_uart_flash（AN3155 串口烧录）
- `code/robotmath.py` —— RRRR/SCARA/Delta 统一运动学与动力学
- `code/study.py`、`verify.py`、`design.py`、`figs.py` —— 12 组任务参数综合、验证、绘图、报告生成
- `code/proto16.py`、`scale18.py`、`build_proto_doc.py` —— 1/6 与 1/8 缩比选型计算与报告
- `code/make_*` —— CAD 图纸、采购清单、工作日志生成
- `docs/`、`figures/`、`out/` —— 文档、图件、计算结果

## 已知不一致（审计起点，详见 gemini_handoff/00_项目上下文.md §10）

1. J3 步距：README/日志/test_panel/fig8_rz 用 1600 步/mm（1/16）vs 固件/robot_panel 800 步/mm（1/8 实测）
2. J2 减速比：11-24 日志 3:1、11-25 日志 9:1；**2026-12-01 按物理结构重新采用 3:1（26.667 步/°、±2300 步），待上机发 M2 2400 复核（应转约 90°）**
3. 演示脚本标定过期：`fig8.ps1` 仍用 26.667 步/°（底座）+8.889 步/°（大臂），`fig8_rz.ps1` 用 26.667 步/°+1600 步/mm——均为 11-24 修正前的值；在现机上直接运行会超行程（实测应为 80 / 2.222 步/°、800 步/mm），属 S1 级风险。
4. 夹爪：选型报告要求 180° 位置舵机，固件按连续旋转舵机（1500=停）设计
5. `布线风险清单.md` 引脚表是早期三轴映射（J1=Y 丝杆），与最终四轴不同
6. `ArmCtl` 预留限位引脚，最终 `Axis3Test` 只用软限位，无限位输入代码
7. README 称 1/8，但 docs 含 1/6 报告（两个阶段）；main.c 帮助字符串仍写 "3-axis"

## 工作规则

- 先审计、后改码：第一轮只输出带 `文件:行号` 证据的发现清单，不要直接改文件。
- 任何结论标注依据的文件与行；不确定的写"待确认"，不要脑补实机行为。
- 改动前给出：改什么、为什么、影响哪些联动文件、如何验证、如何回滚。
- 涉及运动学/动力学代码时，改完必须跑 `py -3.13 code\selftest.py` 与 `py -3.13 code\verify.py`。
- 涉及固件时，必须能通过 Keil 编译（不能烧录）；保持 UTF-8 BOM 与 ARMCC 5.06 兼容。
- 遵循 `gemini_handoff/02_约束与验收清单.md` 中的验收基线，优化不得回退已达标指标。

## 优化入口

用户本轮希望优化：**固件与运动控制、电气与选型、安全与可靠性**。
按 `gemini_handoff/03_优化任务简报.md` 分三条线进行；提示词模板见 `gemini_handoff/04_提示词.md`。