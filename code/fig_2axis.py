# -*- coding: utf-8 -*-
"""fig_2axis.py -- 双轴接线图：STM32 + 2×TMC2209 + 2×42BYGH1653"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pylibs"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "figures")

FS = 9.5
matplotlib.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DengXian"],
    "font.size": FS, "axes.titlesize": FS + 1, "axes.labelsize": FS,
    "figure.dpi": 200, "savefig.dpi": 200, "axes.linewidth": 0.8,
    "axes.unicode_minus": False,
})
CL = dict(line="#26313d", sub="#7f8c9b", acc="#b45309", blue="#1d4ed8",
          teal="#0e7490", grey="#94a3b8", red="#c0392b", green="#1e8449",
          purple="#6c3483")


def box(ax, x, y, w, h, fc="#fffef9", ec=CL["line"], lw=1.5, r=0.5, z=3):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0,rounding_size=%.2f" % r,
                                fc=fc, ec=ec, lw=lw, zorder=z))


def arrow(ax, p0, p1, color=CL["line"], lw=1.3, style="-|>"):
    ax.annotate("", xy=p1, xytext=p0,
                arrowprops=dict(arrowstyle=style, lw=lw, color=color,
                                mutation_scale=8, shrinkA=0, shrinkB=0))


def fig_2axis():
    fig = plt.figure(figsize=(7.9, 6.2))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 0.42], hspace=0.14)

    # ================= (a) 信号与电机 =================
    ax = fig.add_subplot(gs[0])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 48)
    ax.axis("off")
    ax.set_title("(a) 两路信号与电机接线（STEP/DIR 各自独立，EN/VIO 共用）",
                 fontsize=FS + 0.3, pad=4)

    # STM32
    box(ax, 2, 6, 26, 38, fc="#eef4fa", ec=CL["blue"], lw=1.7)
    ax.text(15, 41.5, "STM32F103C8T6", ha="center", fontsize=8.6,
            fontweight="bold")
    ax.text(15, 38.6, "72 MHz", ha="center", fontsize=6.2, color=CL["sub"])
    pins = [("PA0", "J1 STEP", 35.0, CL["line"]),
            ("PB0", "J1 DIR", 32.2, CL["line"]),
            ("PA1", "J2 STEP", 28.4, CL["line"]),
            ("PB1", "J2 DIR", 25.6, CL["line"]),
            ("PB12", "EN(共用)", 22.0, CL["acc"]),
            ("3.3V", "VIO(共用)", 18.4, CL["green"]),
            ("GND", "共地", 15.0, CL["line"])]
    for k, (p, n, y, c) in enumerate(pins):
        ax.text(3.4, y, p, fontsize=6.4, color=CL["blue"], va="center",
                fontweight="bold")
        ax.text(11.5, y, n, fontsize=6.2, color=c, va="center")

    # 驱动器
    def driver(y, tag, jname):
        box(ax, 36, y, 24, 16, fc="#eaf6f0", ec=CL["teal"], lw=1.6)
        ax.text(48, y + 13.6, "TMC2209  %s" % tag, ha="center", fontsize=7.8,
                fontweight="bold")
        ax.text(48, y + 11.2, jname, ha="center", fontsize=6.2, color=CL["sub"])
        for k, (t, ty) in enumerate((("STEP", y + 8.6), ("DIR", y + 6.4),
                                     ("EN", y + 4.2), ("VIO", y + 2.0))):
            ax.text(37.4, ty, t, fontsize=6.0, color=CL["teal"], va="center")
        for k, t in enumerate(("1A", "1B", "2A", "2B")):
            ax.text(58.6, y + 11.5 - k * 2.6, t, fontsize=6.0,
                    color=CL["teal"], va="center", ha="right")

    driver(28, "#1", "J1 腰转")
    driver(6, "#2", "J2 肘转")

    # 信号线
    sig = [("PA0", 35.0, 28, 36.6), ("PB0", 32.2, 28, 34.4),
           ("PA1", 28.4, 6, 14.6), ("PB1", 25.6, 6, 12.4)]
    for name, y, dbase, dy in sig:
        arrow(ax, (28.2, y), (36, dy), CL["line"], 1.2)
    # EN / VIO 共用（画成汇流）
    ax.plot([28.2, 32], [22.0, 22.0], color=CL["acc"], lw=1.2)
    ax.plot([32, 32], [36.2, 10.2], color=CL["acc"], lw=1.2)
    arrow(ax, (32, 36.2), (36, 36.2), CL["acc"], 1.2)
    arrow(ax, (32, 10.2), (36, 10.2), CL["acc"], 1.2)
    ax.text(29.2, 23.2, "EN 共用", fontsize=5.6, color=CL["acc"])

    ax.plot([28.2, 31], [18.4, 18.4], color=CL["green"], lw=1.2)
    ax.plot([31, 31], [33.8, 8.0], color=CL["green"], lw=1.2)
    arrow(ax, (31, 33.8), (36, 33.8), CL["green"], 1.2)
    arrow(ax, (31, 8.0), (36, 8.0), CL["green"], 1.2)
    ax.text(29.0, 19.6, "VIO 共用", fontsize=5.6, color=CL["green"])

    # 电机
    for y, tag, jn in ((30, "42BYGH1653", "J1 电机"), (8, "42BYGH1653", "J2 电机")):
        box(ax, 68, y, 22, 12, fc="#eef4fa", ec=CL["blue"], lw=1.4)
        ax.text(79, y + 8.2, tag, ha="center", fontsize=6.8, fontweight="bold")
        ax.text(79, y + 5.4, jn, ha="center", fontsize=6.0, color=CL["sub"])
        ax.text(79, y + 2.6, "四线双极", ha="center", fontsize=5.8, color=CL["sub"])
        for k in range(4):
            yy = y + 10.0 - k * 2.4
            ax.plot([60.4, 68], [yy, yy], color=CL["line"], lw=1.1)

    # 说明
    ax.text(50, 1.2, "两路 STEP 分别接 PA0 / PA1；DIR 接 PB0 / PB1；"
                     "EN 与 VIO 由两个驱动器并联共用",
            ha="center", fontsize=6.2, color=CL["sub"])

    # ================= (b) 电源分配 =================
    ax = fig.add_subplot(gs[1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 26)
    ax.axis("off")
    ax.set_title("(b) 24 V 电源分配（两个驱动器 VM/GND 并联，单点共地）",
                 fontsize=FS + 0.3, pad=4)

    box(ax, 4, 6, 20, 12, fc="#fdf6e3", ec=CL["acc"], lw=1.4)
    ax.text(14, 14.4, "24 V 电源", ha="center", fontsize=7.6, fontweight="bold")
    ax.text(14, 11.6, "≥3 A", ha="center", fontsize=6.2, color=CL["sub"])
    ax.text(14, 8.8, "带过流保护", ha="center", fontsize=6.0, color=CL["sub"])

    # 总线
    ax.plot([24, 34], [15.0, 15.0], color=CL["red"], lw=1.8)      # +24V
    ax.plot([34, 34], [6.5, 21.0], color=CL["red"], lw=1.8)
    ax.plot([24, 34], [7.0, 7.0], color=CL["line"], lw=1.8)       # GND
    ax.plot([34, 34], [7.0, 6.5], color=CL["line"], lw=1.8)

    for k, (yy, tag) in enumerate(((20.0, "#1 (J1)"), (10.5, "#2 (J2)"))):
        box(ax, 52, yy - 4.5, 26, 9, fc="#eaf6f0", ec=CL["teal"], lw=1.3)
        ax.text(65, yy + 1.2, "TMC2209 " + tag, ha="center", fontsize=6.8,
                fontweight="bold")
        ax.text(65, yy - 2.0, "VM  ← +24 V    GND ← 0 V", ha="center",
                fontsize=6.0, color=CL["teal"])
        arrow(ax, (34, yy + 1.8), (52, yy + 1.8), CL["red"], 1.5)
        arrow(ax, (43, 7.0), (43, yy - 2.6), CL["line"], 1.5)
        arrow(ax, (43, yy - 2.6), (52, yy - 2.6), CL["line"], 1.5)

    # 电容
    ax.plot([47, 47], [15.0, 19.0], color=CL["purple"], lw=1.1)
    ax.plot([46.0, 48.0], [19.0, 19.0], color=CL["purple"], lw=1.5)
    ax.plot([46.0, 48.0], [18.0, 18.0], color=CL["purple"], lw=1.5)
    ax.text(49.5, 18.5, "1000 µF", fontsize=5.6, color=CL["purple"], va="center")

    # 共地
    ax.plot([34, 34], [6.5, 2.4], color=CL["line"], lw=1.4)
    for w, yy in ((5.0, 2.4), (3.2, 1.5), (1.6, 0.6)):
        ax.plot([34 - w / 2, 34 + w / 2], [yy, yy], color=CL["line"], lw=1.3)
    ax.text(37.2, 1.4, "与 STM32 GND 单点相连", fontsize=6.0, va="center")

    ax.text(88, 12.5, "每个驱动器\n就近并 100 µF\n（图纸未画）", fontsize=5.8,
            color=CL["sub"], ha="center", va="center")

    fig.suptitle("图 5  双轴接线方案（J1 + J2，各一片 TMC2209）",
                 fontsize=FS + 1, y=0.995)
    out = os.path.join(FIG, "wiring_2axis.png")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print("  ->", out)


if __name__ == "__main__":
    fig_2axis()
