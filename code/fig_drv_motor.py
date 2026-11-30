# -*- coding: utf-8 -*-
"""fig_drv_motor.py -- 电机四线到 DRV8825 的接线（正确 / 错误对照）"""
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


def box(ax, x, y, w, h, fc="#fffef9", ec=CL["line"], lw=1.5, r=0.5, z=3, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0,rounding_size=%.2f" % r,
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=z))


def fig_drv_motor():
    fig = plt.figure(figsize=(7.9, 5.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 0.55], hspace=0.16)

    # ============ (a) ============
    ax = fig.add_subplot(gs[0])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 44)
    ax.axis("off")
    ax.set_title("(a) 正确接法：同相两根接同一组输出（1A/1B 或 2A/2B）",
                 fontsize=FS + 0.3, pad=4)

    # 电机
    box(ax, 3, 10, 24, 26, fc="#eef4fa", ec=CL["blue"], lw=1.6)
    ax.text(15, 33.0, "42BYGH1653", ha="center", fontsize=8.0, fontweight="bold")
    ax.text(15, 30.2, "四线双极", ha="center", fontsize=6.2, color=CL["sub"])
    ax.text(15, 27.0, "A 相：约 1～2.5 Ω", ha="center", fontsize=6.0, color=CL["red"])
    ax.text(15, 24.4, "B 相：约 1～2.5 Ω", ha="center", fontsize=6.0, color=CL["purple"])
    ax.text(15, 21.4, "两相之间：开路", ha="center", fontsize=6.0, color=CL["sub"])
    ax.text(15, 18.0, "组内顺序无所谓", ha="center", fontsize=5.8, color=CL["sub"])
    ax.text(15, 15.0, "换组 = 转向相反", ha="center", fontsize=5.8, color=CL["sub"])

    # 四根线
    ys = [30.0, 26.0, 18.0, 14.0]
    names = ["线① (A相)", "线② (A相)", "线③ (B相)", "线④ (B相)"]
    cols = [CL["red"], CL["red"], CL["purple"], CL["purple"]]
    for y, n, c in zip(ys, names, cols):
        ax.plot(27.2, y, "o", color=c, ms=4, zorder=6)
        ax.text(27.8, y + 1.0, n, fontsize=6.0, color=c, va="bottom")

    # DRV
    box(ax, 56, 8, 26, 30, fc="#eaf6f0", ec=CL["teal"], lw=1.7)
    ax.text(69, 34.6, "DRV8825", ha="center", fontsize=8.6, fontweight="bold")
    ax.text(69, 31.8, "（同 TMC2209 的 StepStick 引脚）", ha="center",
            fontsize=5.8, color=CL["sub"])
    for y, t, c in zip(ys, ("1A", "1B", "2A", "2B"), cols):
        ax.text(57.4, y, t, fontsize=7.2, color=c, va="center", fontweight="bold")
        ax.plot([28.0, 56], [y, y], color=c, lw=1.6)
        ax.plot(55.6, y, ">", color=c, ms=4, zorder=6)

    # 标注
    ax.annotate("", xy=(44, 29.0), xytext=(44, 27.0),
                arrowprops=dict(arrowstyle="-", lw=0.8, color=CL["red"], ls=":"))
    ax.text(45, 29.6, "同一线圈", fontsize=5.8, color=CL["red"])
    ax.text(45, 16.4, "同一线圈", fontsize=5.8, color=CL["purple"])

    # ============ (b) ============
    ax = fig.add_subplot(gs[1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 26)
    ax.axis("off")
    ax.set_title("(b) 测量与错误示例", fontsize=FS + 0.3, pad=3)

    box(ax, 1, 4, 46, 19, fc="#f5f5f5", ec=CL["grey"], lw=1.2)
    ax.text(24, 20.4, "接线前必须做的测量（万用表蜂鸣/电阻档）", ha="center",
            fontsize=6.8, fontweight="bold")
    steps = ["① 电机四根线，两两对测，记录哪些两两导通",
             "② 导通的两根 = 同一线圈，共得两组",
             "③ 两组之间应完全开路，否则电机异常",
             "④ 第一组接 1A + 1B，第二组接 2A + 2B"]
    for k, s in enumerate(steps):
        ax.text(2.4, 17.2 - k * 3.4, s, fontsize=6.0, va="center")

    # 错误示例
    box(ax, 50, 4, 48, 19, fc="#fdf2f2", ec=CL["red"], lw=1.2)
    ax.text(74, 20.4, "错误示例（会震颤 + 丢步）", ha="center", fontsize=6.8,
            fontweight="bold", color=CL["red"])
    ax.text(52, 16.6, "线①(A相) → 1A", fontsize=6.2, color=CL["line"])
    ax.text(52, 13.6, "线③(B相) → 1B", fontsize=6.2, color=CL["red"])
    ax.text(52, 10.6, "线②(A相) → 2A", fontsize=6.2, color=CL["line"])
    ax.text(52, 7.6, "线④(B相) → 2B", fontsize=6.2, color=CL["red"])
    ax.plot([56, 78], [15.1, 15.1], color=CL["red"], lw=1.2, ls="--")
    ax.plot([56, 78], [9.1, 9.1], color=CL["red"], lw=1.2, ls="--")
    ax.text(88, 12.1, "× 一相被拆开\n   转子无法锁定", fontsize=6.0,
            color=CL["red"], ha="center", va="center")

    fig.suptitle("图 6  电机四线到 DRV8825 的接线规则", fontsize=FS + 1, y=0.995)
    out = os.path.join(FIG, "wiring_drv_motor.png")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print("  ->", out)


if __name__ == "__main__":
    fig_drv_motor()
