# scara_host · 1/8 SCARA 统一上位机

视觉定位 + 门字形规划 + 3D 数字孪生 + 黑匣子 CSV 一体的 tkinter 桌面端。
设计与验收细节见 `docs/开发日志_2026-12-05_限位回零与上位机.md`。

## 快速开始

```bat
cd firmware\tools
py -3 -m scara_host        :: 或双击 启动上位机.bat
```

依赖：`opencv-python`（其余 numpy / pyserial / matplotlib / Pillow 一般已装）。

首次使用：
1. 顶部选串口 → 连接（连接后自动开始记录 `logs/*.csv`）；
2. 队列页可先发 `LS` 验证限位（断 24 V 手动按压），再发 `H` 自动回零；
3. 视觉页打开相机 → 捕获背景（哑光垫板）→ 四点标定向导 → 识别目标；
4. 选中目标 →「一键生成抓放流程」→ 先勾选 Dry-Run 播放检查 → 实机运行；
5. 参数集中在 `scara_config.json`（标定口径、视觉阈值、夹爪开口、放置点）。

## 测试

```bat
py -3 firmware\tools\test_scara_host.py -v
```

18 项离线测试：单应性映射、旋转矩形识别、J4 对齐角、Z/XY 严格互斥编译、
串口 OK/新鲜 STAT 握手、超时无死锁、急停只发 S、执行器整段跑通/急停中止、CSV 列校验。

## 安全

- 急停按钮只发 `S` 停轴，绝不自动补发 `GO`（防半空掉落）；
- 运动全程 `OK` 确认 + `P` 轮询 `T1..T4=0` 握手，不用固定 Sleep；
- 烧录/插拔前断 24 V；回零方向与限位极性先在断电机状态下用 `LS` 验证。