# -*- coding: utf-8 -*-
"""matplotlib 3D 数字孪生：规划双轨（XY 青 / Z 黄） vs 实走轨迹（绿）。

- 姿态来自串口 K/P 帧的正解（th1 底座、th2 肘部、th3 腕部）；
- 夹爪开合用末端标记颜色区分（绿=展开 / 红=收起 / 灰=中位）；
- 规划路径取自 scara_gate_planner 的 preview_samples（含 x,y,z）。
"""

import math
from collections import deque

import matplotlib

# 中文字体：避免标题/坐标轴出现方块（Windows 自带雅黑）
matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

from matplotlib.figure import Figure  # noqa: E402


class Twin3D:
    PAL_NOTE = "#6fa8ff"

    def __init__(self, fig: Figure, cal):
        self.fig = fig
        self.cal = cal
        self.ax = fig.add_subplot(111, projection="3d")
        self.ax.set_xlim(-260, 260)
        self.ax.set_ylim(-260, 260)
        self.ax.set_zlim(0, 190)
        self.ax.set_xlabel("X mm")
        self.ax.set_ylabel("Y mm")
        self.ax.set_zlabel("Z mm")
        self.ax.set_title("数字孪生：规划(青/黄) vs 实走(绿)")
        self.ax.view_init(elev=32, azim=45)
        fig.tight_layout()

        self.plan_lines = []
        self.actual = deque(maxlen=3000)
        # 机械臂实体
        self.arm1, = self.ax.plot([], [], [], color="#e8e8e8", lw=4)
        self.arm2, = self.ax.plot([], [], [], color="#c8c8c8", lw=3)
        self.wrist, = self.ax.plot([], [], [], color="#9ad0ff", lw=2)
        self.actual_line, = self.ax.plot([], [], [], color="#34d058", lw=1.6)
        self.tool, = self.ax.plot([0], [0], [0], marker="o", markersize=9,
                                  linestyle="none", color="#34d058")
        self._drawn = False

    # ---------------- 规划路径 ----------------
    def set_plan(self, segments):
        for ln in self.plan_lines:
            try:
                ln.remove()
            except Exception:
                pass
        self.plan_lines = []
        for seg in segments or []:
            pts = seg.preview_samples or []
            if len(pts) < 2:
                continue
            xs = [p["x"] for p in pts]
            ys = [p["y"] for p in pts]
            zs = [p["z"] for p in pts]
            if seg.seg_type == "Z_ONLY":
                color, label = "#ffcc44", "Z 段"
            elif seg.seg_type == "XY_ONLY":
                color, label = "#35c9d0", "XY 段"
            elif seg.seg_type in ("GRIP_OPEN", "GRIP_CLOSE"):
                color, label = "#8a8a8a", "夹爪"
            else:
                color, label = "#666666", "等待"
            if seg.seg_type in ("GRIP_OPEN", "GRIP_CLOSE", "WAIT"):
                continue
            ln, = self.ax.plot(xs, ys, zs, color=color, lw=1.4, alpha=0.85)
            self.plan_lines.append(ln)
        self._drawn = True

    def clear_plan(self):
        self.set_plan([])

    # ---------------- 实走轨迹 ----------------
    def clear_actual(self):
        self.actual.clear()
        self.actual_line.set_data([], [])
        self.actual_line.set_3d_properties([])

    def append_actual_sample(self, x, y, z):
        if x is None:
            return
        self.actual.append((float(x), float(y), float(z)))
        xs = [p[0] for p in self.actual]
        ys = [p[1] for p in self.actual]
        zs = [p[2] for p in self.actual]
        self.actual_line.set_data(xs, ys)
        self.actual_line.set_3d_properties(zs)

    # ---------------- 姿态 ----------------
    def update_pose(self, th1, th2, th3, z, grip="?"):
        c = self.cal
        L1, L2 = c["L1"], c["L2"]
        a1 = math.radians(th1)
        a12 = math.radians(th1 + th2)
        x1, y1 = L1 * math.cos(a1), L1 * math.sin(a1)
        x2, y2 = x1 + L2 * math.cos(a12), y1 + L2 * math.sin(a12)
        zc = max(0.0, min(180.0, z))

        self.arm1.set_data([0, x1], [0, y1])
        self.arm1.set_3d_properties([zc, zc])
        self.arm2.set_data([x1, x2], [y1, y2])
        self.arm2.set_3d_properties([zc, zc])
        a123 = math.radians(th1 + th2 + th3)
        xw, yw = x2 + 22 * math.cos(a123), y2 + 22 * math.sin(a123)
        self.wrist.set_data([x2, xw], [y2, yw])
        self.wrist.set_3d_properties([zc, zc])

        grip_color = {"OPEN": "#34d058", "CLOSE": "#ff5555", "MID": "#aaaaaa"}.get(
            str(grip).upper(), "#aaaaaa")
        self.tool.set_data([xw], [yw])
        self.tool.set_3d_properties([zc])
        self.tool.set_color(grip_color)

    def redraw(self):
        try:
            self.fig.canvas.draw_idle()
        except Exception:
            pass