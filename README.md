# 1/8 缩比 SCARA 样机 · 电控与运动控制

福州大学 机械设计制造及其自动化 · 课程设计
指导教师：郑荣业

## 项目简介

1/8 缩比 SCARA 样机（RPRR 四自由度 + 舵机夹爪），采用 4×42 步进电机 + 4×TMC2209，
由 STM32F103C8T6 控制，提供 PC 串口面板与 ESP32-C3 无线网页两种操控方式。

## 机构与标定

| 轴 | 关节 | STEP | DIR | 换算 | 软限位 |
|---|---|---|---|---|---|
| J1 | θ₂ 大臂 | PA0 | PB0 | 2.222 步/° (800 步/圈, 1/4) | ±265 步（±119°） |
| J2 | θ₁ 底座 | PA1 | PB1 | 26.667 步/° (9600 步/圈, 3:1×1/16 同步带；★待 M2 2400 复核) | ±2300 步（±86.25°） |
| J3 | z 升降 | PA2 | PB10 | 800 步/mm (T8×2, 1/8) | 0~174 mm |
| J4 | θ₃ 小臂 | PA3 | PB11 | 2.222 步/° (800 步/圈, 1/4) | ±265 步（±119°） |
| J5 | 夹爪 | PA8 (TIM1_CH1) | — | 1650/1350/1500 µs | — |

公共信号：EN = PB13（硬件经急停常闭接地）、MS1 = PB6、MS2 = PB7、串口 PA9/PA10 @115200。
TMC2209 单线 UART（试验性）：4 片 PDN_UART 经 1kΩ 汇总至 PB12（软串口，见固件 `TMC_UART_PIN` 宏）。

臂长：L1 = 150 mm，L2 = 100 mm；工作半径 50~250 mm（底座 ±86.25° 扇形内）。

## 目录结构

```

├── code/        Python 脚本（选型计算、运动学、图纸生成、文档生成）
├── docs/        报告、图纸、工作日志
├── figures/     图表输出
├── firmware/
│   ├── Axis3Test/     STM32F103 主控固件（四轴 + 夹爪）
│   ├── _archive/      历史工程（Axis1Test / ArmCtl / esp32_bridge）
│   └── tools/         PC 控制面板（robot_panel.ps1）、自动夹取（scara_pickplace.py）、串口工具
└── out/         其他输出
```

## 固件编译

STM32F103：Keil MDK 5 + ARMCC 5.06，打开 `firmware/Axis3Test/Project.uvprojx` 编译烧录。
注意：`main.c` 必须保存为 **UTF-8 with BOM**，否则 ARMCC 报中文注释错误。

ESP32-C3：Arduino IDE，板子选 `ESP32C3 Dev Module`，`USB CDC On Boot = Enabled`。

## 串口指令

```
E <0|1>       使能标志（硬件 EN 恒接地，仅作状态）
V <hz>        全局速度上限（步/s）
V1..V4 <hz>   各轴单独速度
A <hz2>       全局加速度；A1..A4 <hz2> 分轴加速度
M1..M4 <步>   各轴相对定位（运动中拒绝，回 ERR BUSY）
S             全部停止（瞬时）
P             完整状态（STAT P1=.. T1=.. EN=..）
K             紧凑状态（K p1 p2 p3 p4 t1 t2 t3 t4 en，t=剩余步数）
Z             四轴位置清零（仅静止时）
X<轴> <步>    直接设定位置计数（仅静止时）
MS 6          1/16 细分
SQ<轴> <hz>   脉冲自检（万用表可测 1.65V）
GO / GC / GH  夹爪 展开/收起/中位（约 1 s 平滑渐变）
W <us>        直接输出舵机脉宽
Q / QR / QF   舵机状态 / 估计角度清零 / 关闭 PWM
TMC           TMC2209 UART 扫描（地址 0..3 读 IFCNT）
TMCR/TMCW <a> <reg> [值]   读/写寄存器
TMCPDN <a>    GCONF.pdn_disable=1（读-改-写）
TMCIHOLD <a> <ihold> <irun> <delay>   IHOLD_IRUN
```

## 自动夹取（Pick & Place）

`firmware/tools/scara_pickplace.py`（依赖 `pyserial`）：

```bat
py -3 -m pip install pyserial
py -3 firmware/tools/scara_pickplace.py --list       :: 查看串口
py -3 firmware/tools/scara_pickplace.py              :: 打开 GUI（示教 → 记录抓取位/放置位 → 单次/循环）
py -3 firmware/tools/scara_pickplace.py --port COM5 --once --zero-confirmed
py -3 firmware/tools/scara_pickplace.py --sim --once :: 离线仿真自检（无需硬件）
py -3 firmware/tools/test_scara_pickplace.py -v      :: 回归测试（9 项，全部离线）
```

安全逻辑：下发前校验 半径 50~250 mm、关节软限位、z 0~174 mm、`z_safe ≥ max(z_pick,z_place)+5`；
每一步用 `K` 的 `t1..t4` 做非阻塞到位握手；夹紧等待 900 ms、松开等待 700 ms。

## 安全要求

1. **烧录、复位、插拔信号线或电机线前必须断开 24 V**
2. 逻辑电源与电机电源分开供电，只在电源出口共地
3. 急停按钮串在 EN 与 GND 之间，是唯一的可靠停机手段
4. XY 加速度 ≤ 2000 步/s²；Z 分轴加速度默认 4000（如出现掉电复位立即降回 2000）；升降限速 ≤ 7 mm/s（10 mm/s 曾失步）
5. 禁止用万用表探针接触通电的 STEP/DIR 线

## 已知限制

- Z 轴为开环控制，丢步无报警
- 小臂 J4 与夹爪为开环估计，无位置反馈
- **J2 底座按实物 3:1 同步带改为 26.667 步/°（±2300 步），尚未上机复核**：上电发 `M2 2400`，应转约 90°；若只转 30° 说明实为 9:1，需改回 80 步/°、±7000
- TMC2209 UART 为试验功能：先发 `TMC` 扫描确认地址/接线，再使用寄存器命令；四片共用 MS1/MS2，地址可能相同
- 无回零开关：每次上电/复位后必须人工对齐零点（见说明书第 10.6 节）
- ESP32 无线链路延迟约 260 ms，仅用于演示，不用于实时控制（其桥接固件已归档至 `firmware/_archive/`）
- `fig8*.ps1`、`test_panel.ps1` 为历史工具，已加运行确认提示，标定/协议与现固件不完全一致
