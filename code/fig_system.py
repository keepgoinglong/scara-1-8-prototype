# -*- coding: utf-8 -*-
"""fig_system.py -- 总控制 / 供电接线图（四轴，过程性材料用）"""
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


def box(ax, x, y, w, h, fc="#fffef9", ec=CL["line"], lw=1.4, r=0.5, z=3, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0,rounding_size=%.2f" % r,
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=z))


def arrow(ax, p0, p1, color=CL["line"], lw=1.4, ls="-"):
    ax.annotate("", xy=p1, xytext=p0,
                arrowprops=dict(arrowstyle="-|>", lw=lw, color=color, ls=ls,
                                mutation_scale=8, shrinkA=0, shrinkB=0))


def fig_system():
    fig = plt.figure(figsize=(9.6, 7.6))

    # ==================== (a) 供电 ====================
    ax = fig.add_axes([0.02, 0.70, 0.96, 0.27])
    ax.set_xlim(0, 110)
    ax.set_ylim(0, 26)
    ax.axis("off")
    ax.set_title("(a) 供电链与配电（24 V，星形单点接地）", fontsize=FS + 1,
                 pad=3, loc="left")

    box(ax, 1, 9, 11, 10, fc="#f5f5f5", ec=CL["grey"])
    ax.text(6.5, 16.6, "220 V", ha="center", fontsize=7.0, fontweight="bold")
    ax.text(6.5, 13.6, "市电输入", ha="center", fontsize=5.8, color=CL["sub"])
    ax.text(6.5, 11.2, "带接地", ha="center", fontsize=5.6, color=CL["sub"])

    box(ax, 15, 9, 17, 10, fc="#fdf6e3", ec=CL["acc"], lw=1.5)
    ax.text(23.5, 16.6, "24 V 电源模块", ha="center", fontsize=7.0, fontweight="bold")
    ax.text(23.5, 13.6, "≥ 5 A（四轴）", ha="center", fontsize=5.8, color=CL["sub"])
    ax.text(23.5, 11.2, "过流保护 / 输出可调", ha="center", fontsize=5.5, color=CL["sub"])

    box(ax, 35, 10, 8, 8, fc="#eef4fa", ec=CL["blue"])
    ax.text(39, 15.4, "总开关", ha="center", fontsize=6.2, fontweight="bold")
    ax.text(39, 12.8, "KCD1", ha="center", fontsize=5.6, color=CL["sub"])

    box(ax, 46, 10, 9, 8, fc="#fdf2f2", ec=CL["red"])
    ax.text(50.5, 15.4, "保险", ha="center", fontsize=6.2, fontweight="bold")
    ax.text(50.5, 12.8, "T4A 慢熔", ha="center", fontsize=5.6, color=CL["sub"])

    # 22V 链
    ax.plot([12, 15], [14, 14], color=CL["line"], lw=1.6)
    ax.plot([32, 35], [14, 14], color=CL["red"], lw=2.0)
    ax.plot([43, 46], [14, 14], color=CL["red"], lw=2.0)
    ax.plot([55, 62], [14, 14], color=CL["red"], lw=2.0)
    ax.plot([12, 32], [10.6, 10.6], color=CL["line"], lw=2.0)
    ax.plot([12, 58], [10.6, 10.6], color=CL["line"], lw=2.0)

    # 母线
    ax.plot([62, 62], [4, 19], color=CL["red"], lw=2.6)
    ax.plot([66, 66], [4, 19], color=CL["line"], lw=2.6)
    ax.text(61.4, 21.2, "+24 V", fontsize=6.6, color=CL["red"], ha="right",
            fontweight="bold")
    ax.text(66.6, 21.2, "GND", fontsize=6.6, ha="left", fontweight="bold")

    # 主电容
    ax.plot([59.2, 59.2], [14, 13.0], color=CL["purple"], lw=1.0)
    ax.plot([58.4, 60.0], [13.0, 13.0], color=CL["purple"], lw=1.5)
    ax.plot([58.4, 60.0], [12.2, 12.2], color=CL["purple"], lw=1.5)
    ax.plot([59.2, 59.2], [12.2, 10.6], color=CL["purple"], lw=1.0)
    ax.text(59.2, 6.4, "1000 µF", fontsize=5.4, color=CL["purple"], ha="center")

    # 四路分支
    names = ["J1", "J2", "J3", "J4"]
    for k, nm in enumerate(names):
        y = 17.0 - k * 3.6
        ax.plot([62, 72], [y, y], color=CL["red"], lw=1.5)
        ax.plot([66, 72], [y - 0.9, y - 0.9], color=CL["line"], lw=1.5)
        box(ax, 72, y - 2.2, 15, 3.6, fc="#eaf6f0", ec=CL["teal"], lw=1.1, r=0.35)
        ax.text(79.5, y - 0.4, "VMOT/GND  " + nm, ha="center", fontsize=5.6,
                color=CL["teal"])

    # 星点
    ax.plot([66, 66], [4, 1.6], color=CL["line"], lw=1.6)
    for w, yy in ((5.4, 1.6), (3.4, 0.9), (1.6, 0.2)):
        ax.plot([66 - w / 2, 66 + w / 2], [yy, yy], color=CL["line"], lw=1.3)
    ax.text(69, 1.0, "星形单点（与 STM32 GND 相连）", fontsize=5.8, va="center")

    ax.text(93, 15.5, "每条分支独立引线\n不可串接", fontsize=5.8, color=CL["sub"],
            ha="center", va="center")
    ax.text(93, 7.0, "功率线 18/20 AWG\n信号线 26 AWG", fontsize=5.8,
            color=CL["sub"], ha="center", va="center")

    # ==================== (b) 控制与信号 ====================
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.65])
    ax.set_xlim(0, 110)
    ax.set_ylim(0, 58)
    ax.axis("off")
    ax.set_title("(b) 控制与信号（STM32 → 信号端子排 → 4×TMC2209 → 4×42BYGH1653）",
                 fontsize=FS + 1, pad=3, loc="left")

    # STM32
    box(ax, 1, 14, 27, 38, fc="#eef4fa", ec=CL["blue"], lw=1.7)
    ax.text(14.5, 48.4, "STM32F103C8T6", ha="center", fontsize=8.2,
            fontweight="bold")
    ax.text(14.5, 45.6, "72 MHz · TIM3 100 kHz 时基", ha="center", fontsize=5.8,
            color=CL["sub"])
    pins = [("PA0", "STEP J1", 42.0), ("PA1", "STEP J2", 39.0),
            ("PA2", "STEP J3", 36.0), ("PA3", "STEP J4", 33.0)]
    for p, n, y in pins:
        ax.text(2.4, y, p, fontsize=6.2, color=CL["blue"], va="center",
                fontweight="bold")
        ax.text(9.5, y, n, fontsize=6.0, va="center")
    pins2 = [("PB0/1/10/11", "DIR 四轴", 30.0),
             ("PB12", "EN（四轴共用）", 27.0),
             ("3.3V", "VIO（四轴共用）", 24.0),
             ("PA9/PA10", "UART1 → CH340", 20.5),
             ("PA13/PA14", "SWD → ST-Link", 17.5)]
    for p, n, y in pins2:
        ax.text(2.4, y, p, fontsize=5.8, color=CL["blue"], va="center",
                fontweight="bold")
        ax.text(13.0, y, n, fontsize=5.8, va="center", color=CL["line"])

    # 端子排
    box(ax, 34, 12, 16, 40, fc="#f5f5f5", ec=CL["grey"], lw=1.3, ls="--")
    ax.text(42, 49.6, "信号端子排", ha="center", fontsize=6.6, fontweight="bold")
    ax.text(42, 47.2, "XH2.54-4P ×4", ha="center", fontsize=5.4, color=CL["sub"])
    for k, nm in enumerate(["J1 组", "J2 组", "J3 组", "J4 组"]):
        y = 42.5 - k * 9.5
        box(ax, 36, y - 3.4, 12, 7, fc="#fffef9", ec=CL["grey"], lw=1.0, r=0.35)
        ax.text(42, y - 0.4, nm, ha="center", fontsize=5.8)
        ax.text(42, y - 2.2, "STEP DIR EN VIO", ha="center", fontsize=4.6,
                color=CL["sub"])

    # STM32 -> 端子排
    arrow(ax, (28.4, 36.0), (34, 36.0), CL["line"], 1.8)
    ax.text(31.2, 37.2, "总线", fontsize=5.4, color=CL["sub"], ha="center")

    # 驱动器 + 电机
    dnames = ["TMC2209 #1", "TMC2209 #2", "TMC2209 #3", "TMC2209 #4"]
    jnames = ["J1 腰转", "J2 肘转", "J3 升降", "J4 腕转"]
    for k, (dn, jn) in enumerate(zip(dnames, jnames)):
        y = 42.5 - k * 9.5
        # 驱动器
        box(ax, 56, y - 4.6, 22, 9.2, fc="#eaf6f0", ec=CL["teal"], lw=1.3)
        ax.text(67, y + 2.2, dn, ha="center", fontsize=6.4, fontweight="bold")
        ax.text(67, y - 0.6, jn, ha="center", fontsize=5.6, color=CL["sub"])
        ax.text(67, y - 3.2, "1/16 · Vref 1.0 V", ha="center", fontsize=5.0,
                color=CL["teal"])
        arrow(ax, (50.2, y + 1.0), (56, y + 1.0), CL["line"], 1.2)
        ax.text(53.0, y + 1.9, "J%d" % (k + 1), fontsize=5.2, color=CL["sub"],
                ha="center")

        # 电机
        box(ax, 84, y - 4.2, 22, 8.4, fc="#eef4fa", ec=CL["blue"], lw=1.2)
        ax.text(95, y + 1.6, "42BYGH1653", ha="center", fontsize=6.2,
                fontweight="bold")
        ax.text(95, y - 1.4, "四线双极 1.8°", ha="center", fontsize=5.4,
                color=CL["sub"])
        for m in range(4):
            yy = y + 2.4 - m * 1.3
            ax.plot([78.2, 84], [yy, yy], color=CL["line"], lw=1.0)
        ax.text(81.1, y + 4.0, "1A 1B 2A 2B", fontsize=4.6, color=CL["sub"],
                ha="center")

    # 调试接口
    box(ax, 1, 2, 15, 9, fc="#f5f5f5", ec=CL["grey"], lw=1.1)
    ax.text(8.5, 8.6, "CH340", ha="center", fontsize=6.2, fontweight="bold")
    ax.text(8.5, 5.6, "USB-TTL\nCOM @115200", ha="center", fontsize=5.0,
            color=CL["sub"], va="center")
    arrow(ax, (16, 22.0), (16, 11.2), CL["green"], 1.2, ls=":")
    ax.text(17.2, 15.0, "UART1", fontsize=5.2, color=CL["green"], rotation=90,
            va="center")

    box(ax, 19, 2, 15, 9, fc="#f5f5f5", ec=CL["grey"], lw=1.1)
    ax.text(26.5, 8.6, "ST-Link V2", ha="center", fontsize=6.2, fontweight="bold")
    ax.text(26.5, 5.6, "SWD 下载\n(不参与运行)", ha="center", fontsize=5.0,
            color=CL["sub"], va="center")
    arrow(ax, (20, 19.5), (20, 11.2), CL["line"], 1.2, ls=":")
    ax.text(21.2, 15.0, "SWD", fontsize=5.2, color=CL["sub"], rotation=90,
            va="center")

    # 说明
    ax.text(34, 7.0, "① STEP/DIR 每轴独立；EN、VIO 四轴并联共用", fontsize=5.8)
    ax.text(34, 4.4, "② MS1/MS2 直接接 3.3 V（硬件固定 1/16，3200 步/圈）",
            fontsize=5.8)
    ax.text(34, 1.8, "③ 电机线断电插拔；每轴就近并 100 µF", fontsize=5.8)

    out = os.path.join(FIG, "system_wiring.png")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)
    print("  ->", out)


if __name__ == "__main__":
    fig_system()
