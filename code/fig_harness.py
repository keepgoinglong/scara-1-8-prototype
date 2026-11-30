# -*- coding: utf-8 -*-
"""fig_harness.py -- 四轴样机功率配电拓扑（星形单点接地）"""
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


def box(ax, x, y, w, h, fc="#fffef9", ec=CL["line"], lw=1.4, r=0.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0,rounding_size=%.2f" % r,
                                fc=fc, ec=ec, lw=lw, zorder=3))


def fig_harness():
    fig = plt.figure(figsize=(7.9, 5.4))
    ax = fig.add_subplot(111)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 54)
    ax.axis("off")

    # 电源模块
    box(ax, 2, 34, 20, 12, fc="#fdf6e3", ec=CL["acc"], lw=1.6)
    ax.text(12, 43.4, "24 V 电源", ha="center", fontsize=8.0, fontweight="bold")
    ax.text(12, 40.6, "≥5 A（四轴）", ha="center", fontsize=6.2, color=CL["sub"])
    ax.text(12, 38.0, "带过流保护", ha="center", fontsize=6.0, color=CL["sub"])
    ax.text(12, 35.6, "+ 总开关 / 保险", ha="center", fontsize=6.0, color=CL["sub"])

    # 主干
    ax.plot([22, 29], [44.0, 44.0], color=CL["red"], lw=2.4)   # +24V
    ax.plot([22, 29], [37.0, 37.0], color=CL["line"], lw=2.4)  # GND

    # 母线
    ax.plot([29, 29], [6, 50], color=CL["red"], lw=2.6)
    ax.plot([34, 34], [6, 50], color=CL["line"], lw=2.6)
    ax.text(28.4, 51.8, "+24 V", fontsize=6.6, color=CL["red"], ha="right",
            fontweight="bold")
    ax.text(35.2, 51.8, "GND 母线", fontsize=6.6, ha="left", fontweight="bold")

    # 主电容
    ax.plot([26.2, 26.2], [44.0, 39.6], color=CL["purple"], lw=1.0)
    ax.plot([25.4, 27.0], [39.6, 39.6], color=CL["purple"], lw=1.6)
    ax.plot([25.4, 27.0], [38.6, 38.6], color=CL["purple"], lw=1.6)
    ax.plot([26.2, 26.2], [38.6, 37.0], color=CL["purple"], lw=1.0)
    ax.text(27.6, 41.2, "1000 µF", fontsize=5.6, color=CL["purple"], ha="left")

    # 四个驱动器
    names = ["TMC #1  (J1)", "TMC #2  (J2)", "TMC #3  (J3)", "TMC #4  (J4)"]
    ys = [40, 29, 18, 7]
    for nm, y in zip(names, ys):
        box(ax, 52, y, 26, 9, fc="#eaf6f0", ec=CL["teal"], lw=1.4)
        ax.text(65, y + 6.4, nm, ha="center", fontsize=6.8, fontweight="bold")
        ax.text(65, y + 3.4, "VMOT ─ GND ─ VIO", ha="center", fontsize=5.8,
                color=CL["teal"])
        ax.text(53.2, y + 1.4, "就近 100 µF", fontsize=5.4, color=CL["purple"],
                va="center")
        # 分支
        ax.plot([29, 52], [y + 6.0, y + 6.0], color=CL["red"], lw=1.5)
        ax.plot([34, 52], [y + 3.0, y + 3.0], color=CL["line"], lw=1.5)
        ax.plot(29, y + 6.0, "o", color=CL["red"], ms=3.4)
        ax.plot(34, y + 3.0, "o", color=CL["line"], ms=3.4)

    # STM32 参考地
    box(ax, 2, 8, 20, 12, fc="#eef4fa", ec=CL["blue"], lw=1.4)
    ax.text(12, 16.8, "STM32F103", ha="center", fontsize=7.2, fontweight="bold")
    ax.text(12, 14.0, "3.3 V → VIO", ha="center", fontsize=6.0, color=CL["green"])
    ax.text(12, 11.4, "GND → 星点", ha="center", fontsize=6.0, color=CL["line"])
    ax.plot([22, 34], [11.0, 11.0], color=CL["line"], lw=1.8)
    ax.plot(34, 11.0, "o", color=CL["line"], ms=3.6)

    # 3.3V 分配
    ax.plot([22, 24.5], [14.2, 14.2], color=CL["green"], lw=1.4)
    ax.plot([24.5, 24.5], [14.2, 47.0], color=CL["green"], lw=1.4)
    for y in ys:
        ax.plot([24.5, 52], [y + 1.2, y + 1.2], color=CL["green"], lw=1.1)
        ax.plot(24.5, y + 1.2, "o", color=CL["green"], ms=2.8)
    ax.text(23.2, 47.8, "3.3 V", fontsize=5.8, color=CL["green"], ha="center")

    # 星点标注
    ax.annotate("单点接地\n星形拓扑", xy=(34, 6.0), xytext=(44, 2.0),
                fontsize=6.2, color=CL["acc"], ha="center",
                arrowprops=dict(arrowstyle="->", lw=1.0, color=CL["acc"]))

    # 说明
    ax.text(89, 23.0, "每条分支独立引线", fontsize=5.8, color=CL["sub"],
            ha="center", rotation=90, va="center")

    ax.set_title("四轴样机功率配电拓扑（VMOT / GND 星形，VIO 独立分配）",
                 fontsize=FS + 0.6, pad=6)

    out = os.path.join(FIG, "harness_topology.png")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print("  ->", out)


if __name__ == "__main__":
    fig_harness()
