# -*- coding: utf-8 -*-
"""proto_fig.py -- 1/6 样机图件: 布置图 / 矩频校核 / 电控接线图（功率+信号）"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pylibs"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "figures")
OUT = os.path.join(HERE, "..", "out")
P = json.load(open(os.path.join(OUT, "proto16.json"), encoding="utf-8"))

FS = 9.5
matplotlib.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DengXian"],
    "font.size": FS, "axes.titlesize": FS + 1, "axes.labelsize": FS,
    "legend.fontsize": FS - 1.2, "xtick.labelsize": FS - 1.2,
    "ytick.labelsize": FS - 1.2, "axes.unicode_minus": False,
    "figure.dpi": 200, "savefig.dpi": 200, "axes.linewidth": 0.8,
    "mathtext.fontset": "dejavusans",
})
CL = dict(line="#26313d", sub="#7f8c9b", acc="#b45309", blue="#1d4ed8",
          teal="#0e7490", grey="#94a3b8", red="#c0392b", green="#1e8449",
          p24="#c0392b", p5="#1e8449")


def save(fig, name, pad=0.05):
    fig.savefig(os.path.join(FIG, name), bbox_inches="tight", pad_inches=pad,
                facecolor="white")
    plt.close(fig)
    print("  ->", name)


def box(ax, x, y, w, h, fc="#fffef9", ec=CL["line"], lw=1.6, r=0.0, ls="-", z=3):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=%.2f" % r,
                       fc=fc, ec=ec, lw=lw, ls=ls, zorder=z)
    ax.add_patch(p)
    return p


def dimv(ax, x, y0, y1, txt, off=0, fs=8.5):
    ax.annotate("", xy=(x + off, y1), xytext=(x + off, y0),
                arrowprops=dict(arrowstyle="<|-|>", lw=0.7, color=CL["blue"],
                                shrinkA=0, shrinkB=0, mutation_scale=7))
    ax.text(x + off - 5, (y0 + y1) / 2, txt, color=CL["blue"], fontsize=fs,
            rotation=90, ha="right", va="center")


def dimh(ax, x0, x1, y, txt, off=0, fs=8.5):
    ax.annotate("", xy=(x1, y + off), xytext=(x0, y + off),
                arrowprops=dict(arrowstyle="<|-|>", lw=0.7, color=CL["blue"],
                                shrinkA=0, shrinkB=0, mutation_scale=7))
    ax.text((x0 + x1) / 2, y + off + 5, txt, color=CL["blue"], fontsize=fs,
            ha="center", va="bottom")


# ============================================================ 图 1 布置图
def fig_layout():
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.6, 4.2))
    ax.plot([-70, 470], [0, 0], color=CL["line"], lw=1.6)
    for x in np.arange(-65, 465, 14):
        ax.plot([x, x - 7], [0, -7], color=CL["line"], lw=0.7)
    box(ax, 95, 0, 70, 10)
    ax.plot([100, 100], [10, 250], color=CL["line"], lw=4.5)
    ax.plot([160, 160], [10, 250], color=CL["line"], lw=4.5)
    ax.plot([130, 130], [10, 250], color=CL["teal"], lw=2.2)
    box(ax, 95, 250, 70, 10)
    box(ax, 118, 262, 24, 10, fc="#f3e8d8")
    box(ax, 110, 274, 40, 42)
    ax.text(130, 295, "M3", ha="center", va="center", fontsize=8, fontweight="bold")
    box(ax, 92, 96, 76, 26, fc="#fef3c7", ec=CL["acc"], lw=1.8)
    for cx in (100, 160):
        ax.add_patch(Circle((cx, 109), 8, fc="none", ec=CL["acc"], lw=1.4, zorder=5))
    ax.text(178, 109, "LM8UU×2", fontsize=7.5, color=CL["acc"], va="center")
    box(ax, 100, 122, 60, 52)
    ax.plot([130, 130], [122, 174], color=CL["sub"], lw=0.9, ls=(0, (5, 3)))
    ax.text(96, 165, "J1 塔座", fontsize=7.5, ha="right", va="center", color=CL["sub"])
    box(ax, 168, 128, 34, 40)
    ax.text(185, 148, "M1", ha="center", va="center", fontsize=8, fontweight="bold")
    box(ax, 130, 174, 165, 20)
    ax.text(212, 184, "臂 1  $L_1$=165", fontsize=8.5, va="center", ha="center")
    box(ax, 262, 198, 36, 36)
    ax.text(280, 216, "M2", ha="center", va="center", fontsize=8, fontweight="bold")
    box(ax, 295, 144, 135, 16)
    ax.text(362, 152, "臂 2  $L_2$=135", fontsize=8.5, va="center", ha="center")
    box(ax, 402, 166, 34, 34)
    ax.text(419, 183, "M4", ha="center", va="center", fontsize=8, fontweight="bold")
    ax.plot([430, 430], [166, 40], color=CL["line"], lw=2.2)
    ax.plot([427, 430, 433], [40, 28, 40], color=CL["line"], lw=1.4)
    ax.text(440, 52, "笔夹/夹爪", fontsize=7.5, va="center")
    ax.text(88, 140, "J1", fontsize=9, fontweight="bold", color=CL["acc"], ha="right")
    ax.text(303, 132, "J2", fontsize=9, fontweight="bold", color=CL["acc"])
    ax.text(76, 55, "J3", fontsize=9, fontweight="bold", color=CL["acc"], ha="right")
    dimv(ax, 55, 10, 96, "行程 75")
    dimh(ax, 130, 430, 4, "R = 300", off=-52)
    ax.set_xlim(-70, 500)
    ax.set_ylim(-75, 330)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("(a) 侧视布置（立柱升降式）", fontsize=FS)

    ax2.add_patch(Circle((0, 0), 300, fc="#eef4fa", ec=CL["acc"], lw=1.1, ls="--"))
    ax2.add_patch(Circle((0, 0), 60, fc="#f2f2f2", ec=CL["line"], lw=1.0))
    t1, t2 = np.deg2rad(58), np.deg2rad(64)
    P2_ = np.array([165 * np.cos(t1), 165 * np.sin(t1)])
    P3_ = P2_ + 135 * np.array([np.cos(t1 + t2), np.sin(t1 + t2)])
    ax2.plot([0, P2_[0]], [0, P2_[1]], color=CL["line"], lw=7, solid_capstyle="round")
    ax2.plot([P2_[0], P3_[0]], [P2_[1], P3_[1]], color=CL["sub"], lw=5,
             solid_capstyle="round")
    ax2.add_patch(Circle(P2_, 12, fc="white", ec=CL["line"], lw=1.0, zorder=5))
    ax2.add_patch(Circle(P3_, 22, fc="white", ec=CL["acc"], lw=1.0, zorder=5))
    ax2.plot(0, 0, "o", color=CL["line"], ms=8)
    ax2.text(0, -40, "J1", fontsize=8.5, ha="center", fontweight="bold", color=CL["acc"])
    ax2.text(P2_[0] - 20, P2_[1] + 22, "J2", fontsize=8.5, fontweight="bold",
             color=CL["acc"], ha="right")
    ax2.text(P3_[0] + 30, P3_[1] + 8, "J4/夹爪", fontsize=8, color=CL["acc"])
    ax2.text(0.50 * P2_[0] - 26, 0.50 * P2_[1] - 8, "$L_1$=165", fontsize=8,
             rotation=58, ha="center", va="center", color=CL["blue"])
    ax2.text(P2_[0] + 0.48 * (P3_[0] - P2_[0]) + 30,
             P2_[1] + 0.48 * (P3_[1] - P2_[1]) + 6, "$L_2$=135", fontsize=8,
             rotation=122, ha="center", va="center", color=CL["blue"])
    ax2.annotate("$R$=300", xy=(300 * np.cos(np.deg2rad(-28)),
                                300 * np.sin(np.deg2rad(-28))),
                 xytext=(120, -265), fontsize=8.5, color=CL["acc"],
                 arrowprops=dict(arrowstyle="-|>", lw=0.8, color=CL["acc"]))
    ax2.set_xlim(-330, 400)
    ax2.set_ylim(-340, 330)
    ax2.set_aspect("equal")
    ax2.axis("off")
    ax2.set_title("(b) 俯视与工作半径", fontsize=FS)
    fig.suptitle("图 1  1/6 SCARA 样机（$L_1$=165, $L_2$=135, $R$=300, $Z$ 行程 75 mm）",
                 fontsize=FS + 1)
    fig.tight_layout()
    save(fig, "proto_layout.png")


# ============================================================ 图 2 矩频校核
def fig_torque():
    sel = P["sel1"]
    xs = np.linspace(0, 900, 400)
    tab = [(0, 1.00), (60, 0.95), (100, 0.90), (150, 0.82), (200, 0.75),
           (300, 0.60), (400, 0.48), (500, 0.38), (700, 0.24), (900, 0.12)]
    f = np.interp(xs, [a for a, _ in tab], [b for _, b in tab])
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.1),
                                  gridspec_kw=dict(width_ratios=[1.25, 1]))
    ax.plot(xs, 0.40 * f, color=CL["blue"], lw=1.8, label="42BYGH40 可用转矩")
    ax.plot(xs, 0.55 * f, color=CL["green"], lw=1.3, ls="--", label="42BYGH48 可用转矩")
    ax.axhline(sel["T_need"], color=CL["red"], lw=1.2, ls=":")
    ax.text(660, sel["T_need"] + 0.015, "需求 %.3f N·m" % sel["T_need"],
            color=CL["red"], fontsize=8)
    pts = [(sel["n_motor"], "工作点", 130, 0.13),
           (sel["n_motor"] * 2, "2 倍速", 150, -0.16)]
    for n, lab, dx, dy in pts:
        T = 0.40 * np.interp(n, xs, f)
        ax.plot(n, T, "o", color=CL["blue"], ms=6, zorder=6)
        ax.annotate("%s %.0f r/min, %.3f N·m" % (lab, n, T), xy=(n, T),
                    xytext=(n + dx, T + dy), fontsize=7.6,
                    arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.set_xlabel("电机转速 $n$ / (r/min)")
    ax.set_ylabel("转矩 / (N·m)")
    ax.set_xlim(0, 900)
    ax.set_ylim(0, 0.72)
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(loc="upper right")
    ax.set_title("(a) 矩频特性与 $J_1$ 需求校核", fontsize=FS)

    names = ["J1", "J2", "J3", "J4"]
    margins = [P["sel1"]["cand"][0]["margin"], P["sel2"]["cand"][0]["margin"],
               P["sel3"]["cand"][0]["margin"], 20.0]
    cols = [CL["blue"], CL["blue"], CL["blue"], CL["grey"]]
    bars = ax2.bar(names, margins, color=cols, width=0.6)
    ax2.set_yscale("log")
    ax2.axhline(1.5, color=CL["red"], lw=1.2, ls="--")
    ax2.text(-0.45, 1.62, "安全裕度 1.5", color=CL["red"], fontsize=7.4)
    for b, v in zip(bars, margins):
        ax2.text(b.get_x() + b.get_width() / 2, v * 1.12,
                 (">20" if v > 19 else "%.2f" % v), ha="center", fontsize=8)
    ax2.set_ylabel("转矩裕度 $M=T_a/T_r$")
    ax2.set_ylim(0.8, 60)
    ax2.grid(axis="y", alpha=0.25, lw=0.5, which="both")
    ax2.set_title("(b) 各轴转矩裕度（42BYGH40）", fontsize=FS)
    fig.suptitle("图 2  电机选型校核", fontsize=FS + 1)
    fig.tight_layout()
    save(fig, "proto_torque.png")


# ============================================================ 图 3 接线图
def fig_wiring():
    fig = plt.figure(figsize=(7.9, 6.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 1.45], hspace=0.14)

    # ---------------- (a) 功率回路 ----------------
    ax = fig.add_subplot(gs[0])
    ax.set_xlim(0, 100)
    ax.set_ylim(-4, 36)
    ax.axis("off")
    ax.set_title("(a) 功率回路（红 = 24 V，绿 = 5 V）", fontsize=FS + 0.3, pad=4)

    def blk(a, x, y, w, h, title, sub="", fc="#fffef9", ec=CL["line"], fs=7.8):
        box(a, x, y, w, h, fc=fc, ec=ec, lw=1.5, r=0.6)
        a.text(x + w / 2, y + h / 2 + (1.6 if sub else 0), title, ha="center",
               va="center", fontsize=fs, fontweight="bold")
        if sub:
            a.text(x + w / 2, y + h / 2 - 2.3, sub, ha="center", va="center",
                   fontsize=6.5, color=CL["sub"])

    def wire(a, p0, p1, color, lw=1.6):
        a.plot([p0[0], p1[0]], [p0[1], p1[1]], color=color, lw=lw,
               solid_capstyle="butt", zorder=4)

    def arr(a, p0, p1, color, lw=1.6):
        a.annotate("", xy=p1, xytext=p0,
                   arrowprops=dict(arrowstyle="-|>", lw=lw, color=color,
                                   mutation_scale=9, shrinkA=0, shrinkB=0))

    yb = 26                                     # 主链基线
    blk(ax, 1, yb - 4, 14, 8, "24V 5A 适配器", "120 W  DC5.5×2.1", fc="#fdf6e3")
    blk(ax, 17, yb - 4, 12, 8, "急停按钮", "LAY37 常闭", fc="#fdf2f2", ec=CL["red"])
    blk(ax, 31, yb - 4, 11, 8, "电源开关", "KCD1 10A", fc="#f5f5f5")
    blk(ax, 44, yb - 4, 12, 8, "保险 T4A", "5×20 慢熔", fc="#f5f5f5", ec=CL["acc"])
    for x0, x1 in ((15, 17), (29, 31), (42, 44)):
        arr(ax, (x0, yb), (x1, yb), CL["p24"])
    wire(ax, (56, yb), (63, yb), CL["p24"])
    ax.plot(63, yb, "o", color=CL["p24"], ms=5, zorder=6)
    ax.text(63, yb + 1.6, "24 V 端子排", fontsize=6.6, ha="center", color=CL["p24"])

    # 24V → 驱动器组
    wire(ax, (63, yb), (70, yb), CL["p24"])
    arr(ax, (70, yb), (73, yb), CL["p24"])
    blk(ax, 73, yb - 5, 26, 10, "4× TMC2209  VMOT", "每片就近并 100 μF/35 V",
        fc="#eaf6f0", ec=CL["teal"])
    ax.text(86, yb - 7.4, "电机相线 0.3 mm²（22AWG）", fontsize=6.4,
            color=CL["sub"], ha="center")

    # 24V → 降压
    wire(ax, (63, yb), (63, 16), CL["p24"])
    ax.plot(63, 16, "o", color=CL["p24"], ms=5, zorder=6)
    wire(ax, (63, 16), (58, 16), CL["p24"])
    arr(ax, (58, 16), (55, 16), CL["p24"])
    blk(ax, 42, 12, 13, 8, "LM2596", "调至 5.0 V / 3 A", fc="#fdf6e3")

    # 5V 母线
    wire(ax, (42, 16), (38, 16), CL["p5"])
    wire(ax, (38, 16), (38, 7), CL["p5"])
    wire(ax, (38, 7), (97, 7), CL["p5"])
    for x, t in ((44, "STM32"), (56, "VIO×4"), (68, "舵机")):
        ax.plot(x, 7, "o", color=CL["p5"], ms=5, zorder=6)
        wire(ax, (x, 7), (x, 4.6), CL["p5"], lw=1.2)
        ax.text(x, 3.2, t, fontsize=6.6, ha="center", color=CL["p5"])
    ax.text(83, 5.9, "", fontsize=6.3, color=CL["p5"], va="center")
    ax.text(24, 20.4, "24 V 峰值 ≈ 3.4 A，电源余量 47%",
            fontsize=6.4, color=CL["p24"], ha="center")
    ax.text(84, 12.5, "5 V 峰值 2.7 A（含舵机堵转），并 1000 μF",
            fontsize=6.4, color=CL["p5"], ha="center")

    # GND
    wire(ax, (8, yb - 4), (8, 1.4), CL["line"], lw=1.2)
    wire(ax, (8, 1.4), (96, 1.4), CL["line"], lw=2.2)
    for x in (8, 38, 63, 86, 96):
        ax.plot(x, 1.4, "o", color=CL["line"], ms=4, zorder=6)
    ax.text(52, -1.8, "GND 单点汇流条：电机地 / 逻辑地 / 舵机地均回电源负极（交叉无点 = 不连接）",
            fontsize=6.2, color=CL["line"], va="center", ha="center")

    # ---------------- (b) 信号回路 ----------------
    ax = fig.add_subplot(gs[1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 50)
    ax.axis("off")
    ax.set_title("(b) 控制信号回路：脉冲、方向、限位与调试", fontsize=FS + 0.3, pad=4)

    def blk2(x, y, w, h, title, sub="", fc="#fffef9", ec=CL["line"], fs=7.8):
        box(ax, x, y, w, h, fc=fc, ec=ec, lw=1.5, r=0.6)
        ax.text(x + w / 2, y + h / 2 + (1.6 if sub else 0), title, ha="center",
                va="center", fontsize=fs, fontweight="bold")
        if sub:
            ax.text(x + w / 2, y + h / 2 - 2.3, sub, ha="center", va="center",
                    fontsize=6.5, color=CL["sub"])

    box(ax, 26, 18, 34, 24, fc="#eef4fa", ec=CL["blue"], lw=1.7, r=0.7)
    ax.text(43, 38.2, "STM32F103C8T6", ha="center", fontsize=8.6, fontweight="bold")
    ax.text(43, 35.2, "72 MHz · TIM2 四通道", ha="center", fontsize=6.5,
            color=CL["sub"])
    for k, t in enumerate(["STEP  PA0–PA3   DIR  PB0/PB1/PB10/PB11",
                           "EN  PB12（低有效，默认上拉）",
                           "LIMIT  PB13/PB14/PB15/PA8",
                           "PWM  PA6    UART  PA9/PA10"]):
        ax.text(43, 31.0 - k * 3.1, t, ha="center", fontsize=6.4, color=CL["blue"])

    ys = [40, 32, 24, 16]
    labels = ["J1 腰转", "J2 肘转", "J3 升降", "J4 腕转"]
    for k, (y, lab) in enumerate(zip(ys, labels)):
        blk2(66, y - 3.2, 15, 6.4, "TMC2209", "1/16 · 1.1 A", fc="#eaf6f0",
             ec=CL["teal"], fs=7.1)
        blk2(85, y - 3.2, 14, 6.4, "M%d %s" % (k + 1, lab), "42BYGH40", fc="#f6f6f6",
             fs=7.0)
        ax.annotate("", xy=(85, y), xytext=(81, y),
                    arrowprops=dict(arrowstyle="-|>", lw=1.5, color=CL["grey"],
                                    mutation_scale=8, shrinkA=0, shrinkB=0))
    ax.plot([61, 61], [13.5, 43], color=CL["line"], lw=1.3, zorder=3)
    ax.plot([61, 66], [43, 43], color=CL["line"], lw=1.3, zorder=3)
    for y in ys:
        ax.annotate("", xy=(66, y), xytext=(61, y),
                    arrowprops=dict(arrowstyle="-|>", lw=1.1, color=CL["teal"],
                                    mutation_scale=7, shrinkA=0, shrinkB=0))
    ax.text(63.5, 44.4, "STEP/DIR/EN", fontsize=6.4, ha="center")

    blk2(66, 4, 15, 6.5, "PWM 50 Hz", "PA6 → 夹爪", fc="#f0fdf4", ec=CL["green"],
         fs=6.9)
    blk2(85, 4, 14, 6.5, "MG996R", "+5V/GND 见 (a)", fc="#f6f6f6", fs=6.6)
    ax.annotate("", xy=(85, 7.2), xytext=(81, 7.2),
                arrowprops=dict(arrowstyle="-|>", lw=1.5, color=CL["grey"],
                                mutation_scale=8, shrinkA=0, shrinkB=0))
    ax.plot([43, 43], [18, 7.2], color=CL["green"], lw=1.2, zorder=2)
    ax.annotate("", xy=(66, 7.2), xytext=(43, 7.2),
                arrowprops=dict(arrowstyle="-|>", lw=1.2, color=CL["green"],
                                mutation_scale=7, shrinkA=0, shrinkB=0))

    blk2(26, 4, 26, 7, "限位开关 ×4", "J1 原点 / Z 上 / Z 下 / J2", fc="#fdf2f2",
         ec=CL["red"], fs=7.1)
    ax.annotate("", xy=(39, 18), xytext=(39, 11),
                arrowprops=dict(arrowstyle="-|>", lw=1.2, color=CL["red"],
                                mutation_scale=7, shrinkA=0, shrinkB=0))
    blk2(26, 43.5, 20, 5.5, "ST-Link V2", "SWD 四线", fc="#f5f5f5", fs=6.9)
    ax.plot([36, 36], [43.5, 42], color=CL["grey"], lw=1.0)
    ax.text(49, 47.2, "UART1 115200 → PC", fontsize=6.4,
            color=CL["sub"], va="center")

    fig.suptitle("图 3  1/6 SCARA 样机电控接线图（功率回路 + 信号回路）",
                 fontsize=FS + 0.5, y=0.995)
    save(fig, "proto_wiring.png")


if __name__ == "__main__":
    fig_layout()
    fig_torque()
    fig_wiring()
