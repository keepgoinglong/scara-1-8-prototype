# -*- coding: utf-8 -*-
"""fig_motor.py -- STM32F103C8T6 + 外接 CH340 + TMC2209 + 42BYGH1653 接线图"""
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
    "legend.fontsize": FS - 1.2, "xtick.labelsize": FS - 1.2,
    "ytick.labelsize": FS - 1.2, "axes.unicode_minus": False,
    "figure.dpi": 200, "savefig.dpi": 200, "axes.linewidth": 0.8,
})
CL = dict(line="#26313d", sub="#7f8c9b", acc="#b45309", blue="#1d4ed8",
          teal="#0e7490", grey="#94a3b8", red="#c0392b", green="#1e8449",
          purple="#6c3483")


def box(ax, x, y, w, h, fc="#fffef9", ec=CL["line"], lw=1.5, r=0.5, ls="-", z=3):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0,rounding_size=%.2f" % r,
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=z))


def wire(ax, p0, p1, color=CL["line"], lw=1.5, ls="-", z=4):
    ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=color, lw=lw, ls=ls,
            solid_capstyle="butt", zorder=z)


def arrow(ax, p0, p1, color=CL["line"], lw=1.4, ls="-"):
    ax.annotate("", xy=p1, xytext=p0,
                arrowprops=dict(arrowstyle="-|>", lw=lw, color=color, ls=ls,
                                mutation_scale=8, shrinkA=0, shrinkB=0))


def fig_motor_wiring():
    fig = plt.figure(figsize=(7.9, 6.4))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 0.5], hspace=0.14)

    # ================= (a) =================
    ax = fig.add_subplot(gs[0])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 46)
    ax.axis("off")
    ax.set_title("(a) STM32F103C8T6 + 外接 CH340 + TMC2209 + 42BYGH1653 接线",
                 fontsize=FS + 0.3, pad=4)

    # 调试口
    box(ax, 1, 31, 17, 10, fc="#f5f5f5", ec=CL["grey"], lw=1.2)
    ax.text(8.5, 39.4, "CH340（USB-TTL）", ha="center", fontsize=7.2,
            fontweight="bold")
    for k, s in enumerate(["TXD → PA10（RX）",
                           "RXD ← PA9（TX）",
                           "GND 共地，不接 VCC"]):
        ax.text(1.9, 37.0 - k * 2.2, s, fontsize=5.9, va="center")
    arrow(ax, (18, 36), (20, 36), CL["green"], 1.4)

    box(ax, 1, 17, 17, 10, fc="#f5f5f5", ec=CL["grey"], lw=1.2)
    ax.text(8.5, 25.4, "ST-Link V2（SWD）", ha="center", fontsize=7.2,
            fontweight="bold")
    for k, s in enumerate(["SWDIO → PA13",
                           "SWCLK → PA14",
                           "3.3V / GND 接板上"]):
        ax.text(1.9, 23.0 - k * 2.2, s, fontsize=5.9, va="center")
    arrow(ax, (18, 22), (20, 22), CL["line"], 1.4)

    # 主控
    box(ax, 20, 11, 36, 31, fc="#eef4fa", ec=CL["blue"], lw=1.7)
    ax.text(38, 40.2, "STM32F103C8T6", ha="center", fontsize=8.8,
            fontweight="bold")
    ax.text(38, 37.4, "72 MHz · TIM2 四通道 · TIM3 PWM", ha="center",
            fontsize=6.2, color=CL["sub"])
    pins = ["STEP   PA0～PA3（J1～J4）",
            "DIR    PB0 / PB1 / PB10 / PB11",
            "EN     PB12（低有效，四轴共用）",
            "LIMIT  PB13～PB15 / PA8",
            "UART1  PA9 / PA10     SWD  PA13 / PA14"]
    for k, s in enumerate(pins):
        ax.text(21.4, 32.6 - k * 3.0, s, fontsize=6.2, color=CL["blue"],
                va="center")

    # 驱动器
    box(ax, 64, 17, 16, 17, fc="#eaf6f0", ec=CL["teal"], lw=1.6)
    ax.text(72, 31.6, "TMC2209", ha="center", fontsize=8.4, fontweight="bold")
    ax.text(72, 28.9, "1/16 细分 · 1.1 A RMS", ha="center", fontsize=6.0,
            color=CL["sub"])
    ax.text(72, 20.6, "MS1 = MS2 = 高", ha="center", fontsize=6.0,
            color=CL["teal"])
    ax.text(72, 18.8, "Vref ≈ 0.95～1.05 V", ha="center", fontsize=6.0,
            color=CL["teal"])
    for y, lab, col in ((30.0, "PA0→STEP", CL["line"]),
                        (27.0, "PB0→DIR", CL["line"]),
                        (24.0, "PB12→EN", CL["line"]),
                        (21.0, "3.3V→VIO", CL["green"])):
        arrow(ax, (56.2, y), (64, y), col, 1.2)
        ax.text(60.1, y + 0.8, lab, fontsize=5.5, color=col, ha="center")

    # 电机
    box(ax, 85, 19, 14, 13, fc="#eef4fa", ec=CL["blue"], lw=1.4)
    ax.text(92, 29.2, "42BYGH1653", ha="center", fontsize=7.2, fontweight="bold")
    ax.text(92, 26.6, "四线双极", ha="center", fontsize=5.9, color=CL["sub"])
    ax.text(92, 23.8, "1.8°/步", ha="center", fontsize=5.9, color=CL["sub"])
    for k, lab in enumerate(("1A", "1B", "2A", "2B")):
        y = 28.6 - k * 2.2
        wire(ax, (80, y), (85, y), CL["line"], 1.2)
        ax.text(82.5, y + 0.55, lab, fontsize=5.4, color=CL["teal"], ha="center")

    # 功率：VM 与 GND 必须成对接到驱动器
    box(ax, 63.5, 3, 17, 8, fc="#fdf6e3", ec=CL["acc"], lw=1.3)
    ax.text(72, 8.6, "24 V 电源模块", ha="center", fontsize=7.2,
            fontweight="bold")
    ax.text(72, 5.6, "≥3 A，带过流保护", ha="center", fontsize=5.9,
            color=CL["sub"])
    arrow(ax, (70.5, 11), (70.5, 17), CL["red"], 1.9)
    ax.text(69.4, 15.4, "VM (+24V)", fontsize=6.0, color=CL["red"],
            va="center", ha="right")
    arrow(ax, (77.5, 11), (77.5, 17), CL["line"], 1.9)
    ax.text(78.4, 15.4, "GND (V−)", fontsize=6.0, color=CL["line"], va="center")

    # 电容：横跨 VM–GND
    ax.plot([70.5, 72.5], [12.9, 12.9], color=CL["purple"], lw=1.0)
    ax.plot([72.5, 72.5], [12.1, 13.7], color=CL["purple"], lw=1.5)
    ax.plot([73.3, 73.3], [12.1, 13.7], color=CL["purple"], lw=1.5)
    ax.plot([73.3, 77.5], [12.9, 12.9], color=CL["purple"], lw=1.0)
    ax.text(69.4, 12.9, "1000 µF", fontsize=5.4, color=CL["purple"],
            ha="right", va="center")

    # 系统地符号（V− = 系统 GND）
    ax.plot([77.5, 77.5], [3.0, 1.9], color=CL["line"], lw=1.2)
    for w, yy in ((4.2, 1.9), (2.6, 1.2), (1.2, 0.5)):
        ax.plot([77.5 - w / 2, 77.5 + w / 2], [yy, yy], color=CL["line"], lw=1.2)
    ax.text(80.2, 1.2, "系统 GND", fontsize=5.6, color=CL["line"], va="center")

    # 注意
    box(ax, 1, 0.5, 56, 9.0, fc="#fdf2f2", ec=CL["red"], lw=1.2)
    ax.text(29, 8.3, "接线要点（务必核对）", ha="center", fontsize=7.2,
            fontweight="bold", color=CL["red"])
    tips = ["① V−（24 V 负极）接 TMC2209 的 GND，并与 STM32 的 GND 单点共地；",
            "② VM–GND 并 1000 µF 电解电容（正极接 VM），吸收换向浪涌；",
            "③ VIO 接板载 3.3 V，逻辑电平与 MCU 一致；24 V 只进 VM；",
            "④ 板载 CH340 已焊 PA9/PA10，外接模块会顶牛；电机线必须断电插拔。"]
    for k, s in enumerate(tips):
        ax.text(1.9, 6.4 - k * 1.75, s, fontsize=5.5, va="center")

    # ================= (b) =================
    ax = fig.add_subplot(gs[1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 28)
    ax.axis("off")
    ax.set_title("(b) 扩到四轴时的引脚对应（先用 PA0/PB0 跑通一路，再逐路复制）",
                 fontsize=FS + 0.3, pad=4)

    xs = [2, 14, 30, 44, 62, 98]
    hdr = ["轴", "STEP", "DIR", "传动", "备注"]
    rows = [["J1 腰转", "PA0", "PB0", "GT2 1:3（20T→60T）", "电机侧额定 90 r/min"],
            ["J2 肘转", "PA1", "PB1", "GT2 1:3（20T→60T）", "同上"],
            ["J3 升降", "PA2", "PB10", "T8×2 丝杆（导程 2）", "1600 步/mm"],
            ["J4 腕转", "PA3", "PB11", "直驱", "8.89 步/°"]]
    y0 = 22.0
    for j, h in enumerate(hdr):
        ax.text((xs[j] + xs[j + 1]) / 2, y0, h, ha="center", fontsize=6.8,
                fontweight="bold")
    ax.plot([xs[0], xs[-1]], [y0 - 1.4, y0 - 1.4], color=CL["line"], lw=1.0)
    for i, row in enumerate(rows):
        y = y0 - 3.4 * (i + 1)
        for j, cell in enumerate(row):
            ax.text((xs[j] + xs[j + 1]) / 2, y, cell, ha="center", va="center",
                    fontsize=6.4)
    ax.plot([xs[0], xs[-1]], [y0 - 3.4 * 4 - 1.4, y0 - 3.4 * 4 - 1.4],
            color=CL["line"], lw=0.9)
    ax.text(50, 1.6, "EN 四轴共用 PB12（低有效）；限位接 PA8 / PB13 / PB14 / PB15；"
                     "四路 STEP 共用 TIM2 四个通道，频率可各自独立。",
            ha="center", fontsize=6.3, color=CL["sub"])

    fig.suptitle("图 4  STM32F103C8T6 主控 + TMC2209 驱动 42BYGH1653 的接线方案",
                 fontsize=FS + 1, y=0.995)
    out = os.path.join(FIG, "motor_wiring.png")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print("  ->", out)


if __name__ == "__main__":
    fig_motor_wiring()
