# -*- coding: utf-8 -*-
"""figs.py -- 报告图件 (matplotlib)"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pylibs"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Circle, Rectangle
from mpl_toolkits.mplot3d import Axes3D  # noqa

import design as D
from robotmath import wrap
import traj as T

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "figures")
OUT = os.path.join(HERE, "..", "out")
os.makedirs(FIG, exist_ok=True)

FS = 9.5
matplotlib.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DengXian"],
    "font.size": FS, "axes.titlesize": FS + 0.5, "axes.labelsize": FS,
    "legend.fontsize": FS - 1, "xtick.labelsize": FS - 1, "ytick.labelsize": FS - 1,
    "axes.unicode_minus": False, "figure.dpi": 200, "savefig.dpi": 200,
    "axes.linewidth": 0.8, "lines.linewidth": 1.4,
    "mathtext.fontset": "dejavusans",
})
CL = dict(link="#41576e", link2="#6b869f", joint="#16232f", dim="#8a8a8a",
          ws="#1f6fb2", env="#c0392b", acc="#e67e22")
RES = json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8"))


def save(fig, name, pad=0.06):
    fig.savefig(os.path.join(FIG, name), bbox_inches="tight", pad_inches=pad,
                facecolor="white")
    plt.close(fig)
    print("  ->", name)


def dim(ax, p0, p1, txt, off=(0, 0), fs=8.5, color=None, rot=0, ha="center",
        va="bottom"):
    color = color or CL["dim"]
    p0 = np.asarray(p0, float) + np.asarray(off, float)
    p1 = np.asarray(p1, float) + np.asarray(off, float)
    ax.annotate("", xy=p1, xytext=p0,
                arrowprops=dict(arrowstyle="<|-|>", lw=0.7, color=color,
                                shrinkA=0, shrinkB=0, mutation_scale=7))
    mid = 0.5 * (p0 + p1)
    ax.text(mid[0], mid[1], txt, color=color, fontsize=fs, ha=ha, va=va,
            rotation=rot, rotation_mode="anchor",
            bbox=dict(fc="white", ec="none", pad=0.8, alpha=0.9))


def ground(ax, x0, x1, y=0.0, h=45):
    ax.plot([x0, x1], [y, y], color=CL["joint"], lw=1.1)
    for x in np.arange(x0, x1, h * 2.2):
        ax.plot([x, x + h], [y, y - h], color=CL["joint"], lw=0.6)


def joint(ax, p, r=34, label=None, dx=0, dy=0, fs=9):
    ax.add_patch(Circle(p, r, fc="white", ec=CL["joint"], lw=1.1, zorder=6))
    ax.add_patch(Circle(p, r * 0.35, fc=CL["joint"], ec="none", zorder=7))
    if label:
        ax.text(p[0] + dx, p[1] + dy, label, fontsize=fs, color=CL["joint"],
                ha="center", va="center", zorder=8)


# ============================================================ 图 3-1
def fig_rrrr_scheme():
    arm = D.make_rrrr()
    q = D.q_rrrr_home()
    L1, L2, h1, dt = arm.L1 * 1e3, arm.L2 * 1e3, arm.h1 * 1e3, arm.dt * 1e3
    P2 = np.array([0, h1])
    u2 = np.array([np.cos(q[1]), np.sin(q[1])])
    P3 = P2 + L1 * u2
    u3 = np.array([np.cos(q[1] + q[2]), np.sin(q[1] + q[2])])
    P4 = P3 + L2 * u3
    P5 = P4 - np.array([0, dt])

    fig, ax = plt.subplots(figsize=(6.6, 4.9))
    ground(ax, -560, 2700)
    ax.add_patch(Rectangle([-130, 0], 260, h1 - 55, fc="#e9eef3", ec=CL["link"], lw=1.0))
    ax.add_patch(Rectangle([-240, 0], 480, 70, fc="#dde5ec", ec=CL["link"], lw=1.0))
    ax.plot([P2[0], P3[0]], [P2[1], P3[1]], color=CL["link"], lw=11,
            solid_capstyle="round", zorder=4)
    ax.plot([P3[0], P4[0]], [P3[1], P4[1]], color=CL["link2"], lw=8.5,
            solid_capstyle="round", zorder=4)
    # 平行四连杆(保持工具水平)
    n3 = np.array([u3[1], -u3[0]])
    A3 = P3 + 165 * n3
    B3 = P4 + 165 * n3
    ax.plot([A3[0], B3[0]], [A3[1], B3[1]], color=CL["link2"], lw=1.8,
            ls=(0, (7, 3)), zorder=3)
    ax.plot([A3[0], A3[0]], [A3[1], A3[1]], color=CL["link2"], lw=0.5)
    ax.plot([P4[0], P5[0]], [P4[1], P5[1]], color=CL["joint"], lw=4.2)
    for sx in (-95, 95):
        ax.plot([P5[0] + sx, P5[0] + sx], [P5[1], P5[1] - 60], color=CL["joint"], lw=2.4)
    ax.plot([P5[0] - 95, P5[0] + 95], [P5[1], P5[1]], color=CL["joint"], lw=2.6)
    ax.plot([P5[0] - 95, P5[0] + 95], [P5[1] - 60, P5[1] - 60], color=CL["joint"], lw=1.5)

    joint(ax, P2, 40, r"$J_2$", dy=100)
    joint(ax, P3, 34, r"$J_3$", dx=-10, dy=102)
    joint(ax, P4, 27, r"$J_4$", dx=110, dy=45)
    ax.annotate("", xy=(120, h1 * 0.55 + 130), xytext=(120, h1 * 0.55 - 60),
                arrowprops=dict(arrowstyle="-|>", lw=1.0, color=CL["joint"],
                                connectionstyle="arc3,rad=-0.55", mutation_scale=9))
    ax.text(-30, h1 * 0.55, r"$J_1$", fontsize=9.5, ha="right", va="center",
            color=CL["joint"])

    dim(ax, (0, 0), (0, h1), f"$h_1$={h1:.0f}", off=(-320, 0), rot=90)
    n1 = np.array([-u2[1], u2[0]])
    dim(ax, P2, P3, f"$L_1$={L1:.0f}", off=(160 * n1[0], 160 * n1[1]), rot=50)
    n2 = np.array([u3[1], -u3[0]])
    dim(ax, P3, P4, f"$L_2$={L2:.0f}", off=(165 * n2[0], 165 * n2[1]), rot=-30)
    dim(ax, P4, P5, f"$h_t$={dt:.0f}", off=(330, 0), rot=90)
    ax.plot([0, 0], [0, h1], color=CL["dim"], lw=0.6, ls=":")
    th = np.linspace(-0.35, 1.45, 120)
    ax.plot((L1 + L2) * np.cos(th), h1 + (L1 + L2) * np.sin(th), color=CL["ws"],
            lw=1.1, ls="-.", alpha=0.9)
    ax.text((L1 + L2) * np.cos(0.62) - 60, h1 + (L1 + L2) * np.sin(0.62) + 40,
            "$R_{max}=L_1+L_2$=2311", color=CL["ws"], fontsize=8, ha="left")
    ax.add_patch(Arc(P2, 700, 700, theta1=0, theta2=np.rad2deg(q[1]),
                     color=CL["acc"], lw=1.0, ls="--"))
    ax.text(P2[0] + 360 * np.cos(q[1] / 2), P2[1] + 360 * np.sin(q[1] / 2),
            r"$\theta_2$", color=CL["acc"], fontsize=10.5)
    ang2 = np.rad2deg(q[1])
    ax.add_patch(Arc(P3, 430, 430, theta1=ang2 - 80, theta2=ang2,
                     color=CL["acc"], lw=1.0, ls="--"))
    ax.plot([P3[0], P3[0] + 330 * u2[0]], [P3[1], P3[1] + 330 * u2[1]],
            color=CL["acc"], lw=0.7, ls=":")
    ax.text(P3[0] + 250 * np.cos(np.deg2rad(ang2 - 45)),
            P3[1] + 250 * np.sin(np.deg2rad(ang2 - 45)),
            r"$\theta_3$", color=CL["acc"], fontsize=10.5)
    ax.text(P5[0] + 30, P5[1] - 150, "TCP", fontsize=8.5, ha="left", va="top")
    ax.text(620, 430, "平行四连杆\n(工具水平保持)", fontsize=7.8,
            color=CL["link2"], ha="center")
    ax.set_xlim(-620, 2680)
    ax.set_ylim(-260, 2620)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("图 3-1  RRRR(4 轴码垛)机械臂机构简图与尺寸链", fontsize=FS + 1)
    save(fig, "fig_rrrr_scheme.png")


# ============================================================ 图 3-2
def fig_rrrr_ws():
    arm = D.make_rrrr()
    L1, L2, h1, dt = arm.L1, arm.L2, arm.h1, arm.dt
    rs = np.arange(0.02, L1 + L2 + 0.05, 0.01)
    zs = np.arange(-0.05, h1 + L1 + L2 + 0.05, 0.01)
    R_, Z_ = np.meshgrid(rs, zs, indexing="ij")
    zp = Z_ + dt - h1
    c3 = (R_ ** 2 + zp ** 2 - L1 ** 2 - L2 ** 2) / (2 * L1 * L2)
    ok = np.abs(c3) <= 1
    s3 = np.sqrt(np.clip(1 - c3 ** 2, 0, None))
    th3 = -np.arctan2(s3, c3)
    th2 = np.arctan2(zp, R_) - np.arctan2(L2 * np.sin(th3), L1 + L2 * np.cos(th3))
    ok &= (th2 >= arm.q_lim[1, 0]) & (th2 <= arm.q_lim[1, 1])
    ok &= (th3 >= arm.q_lim[2, 0]) & (th3 <= arm.q_lim[2, 1])
    rho = L1 * np.cos(th2) + L2 * np.cos(th2 + th3)
    ok &= rho > 0.15
    w = np.where(ok, L1 * L2 * np.abs(rho * np.sin(th3)), np.nan)

    fig, ax = plt.subplots(figsize=(6.2, 5.0))
    pc = ax.pcolormesh(rs, zs, w.T, cmap="viridis", shading="auto", vmin=0,
                       vmax=np.nanpercentile(w, 97))
    cb = fig.colorbar(pc, ax=ax, pad=0.02, fraction=0.045)
    cb.set_label("可操作度 $w=|\\det\\mathbf{J}_p|$ / (m$^3$/rad$^3$)")
    cs = ax.contour(rs, zs, np.where(ok, np.rad2deg(th3), np.nan).T,
                    levels=[-145, -120, -90, -60, -30], colors="w", linewidths=0.7,
                    linestyles="--")
    ax.clabel(cs, fmt=lambda v: f"{v:.0f}°", fontsize=7)
    ax.add_patch(Rectangle((D.RR["r_min"], D.RR["z_lo"]),
                           D.R_WORK - D.RR["r_min"], D.RR["z_hi"] - D.RR["z_lo"],
                           fc="none", ec=CL["env"], lw=1.5, ls="--", zorder=5))
    ax.annotate("任务包络\n$r\\in[0.63,1.8]$ m\n$z\\in[0.09,1.71]$ m",
                xy=(1.80, 1.71), xytext=(2.22, 2.45), fontsize=8, color=CL["env"],
                ha="center", va="center",
                arrowprops=dict(arrowstyle="-|>", lw=0.8, color=CL["env"],
                                shrinkA=2, shrinkB=2))
    ax.plot(0, h1, "o", color="w", ms=5, zorder=6)
    ax.annotate("肩关节 $J_2$", xy=(0.02, h1), xytext=(0.75, 1.42),
                color="w", fontsize=8,
                arrowprops=dict(arrowstyle="-|>", lw=0.7, color="w"))
    ax.text(0.06, 0.16, "$\\theta_1=0$ 截面", color="w", fontsize=7.5,
            rotation=90, va="bottom")
    ax.set_xlabel("水平半径 $r$ / m")
    ax.set_ylabel("高度 $z$ / m")
    ax.set_title("图 3-2  RRRR 构型工作空间截面与可操作度分布")
    ax.set_xlim(0, 2.55)
    ax.set_ylim(-0.05, 3.15)
    ax.set_aspect("equal")
    save(fig, "fig_rrrr_ws.png")


# ============================================================ 图 3-3
def fig_rrrr_branch():
    arm = D.make_rrrr()
    L1, L2, h1, dt = arm.L1 * 1e3, arm.L2 * 1e3, arm.h1 * 1e3, arm.dt * 1e3
    p = np.array([1.05, 0.0, 1.15])
    fig, ax = plt.subplots(figsize=(6.3, 4.2))
    ground(ax, -320, 2550)
    ax.add_patch(Rectangle([-110, 0], 220, h1, fc="#e9eef3", ec=CL["link"], lw=1.0))
    P2 = np.array([0, h1])
    for br, c, lab, dx, dy in ((0, "#1f6fb2", "肘上解(工作分支)", 90, 120),
                               (1, "#e67e22", "肘下解(超出 $\\theta_3$ 行程)", 130, -110)):
        q = arm.ik(p, 0.0, branch=br)
        u2 = np.array([np.cos(q[1]), np.sin(q[1])])
        P3 = P2 + L1 * u2
        u3 = np.array([np.cos(q[1] + q[2]), np.sin(q[1] + q[2])])
        P4 = P3 + L2 * u3
        ax.plot([P2[0], P3[0]], [P2[1], P3[1]], color=c, lw=7, solid_capstyle="round",
                alpha=0.95, zorder=4)
        ax.plot([P3[0], P4[0]], [P3[1], P4[1]], color=c, lw=5, solid_capstyle="round",
                alpha=0.6, zorder=4)
        ax.plot(P3[0], P3[1], "o", color=c, ms=7.5, mec="w", mew=1.0, zorder=7)
        ax.annotate(lab, xy=(P3[0], P3[1]), xytext=(P3[0] + dx, P3[1] + dy),
                    color=c, fontsize=8.2, ha="left" if dx > 0 else "right",
                    arrowprops=dict(arrowstyle="-", lw=0.6, color=c))
        if br == 0:
            ax.plot([P4[0], P4[0]], [P4[1], P4[1] - dt], color=c, lw=3, zorder=5)
            ax.plot([P4[0] - 80, P4[0] + 80], [P4[1] - dt, P4[1] - dt], color=c, lw=2)
    ax.plot(p[0] * 1e3, p[2] * 1e3, "s", color=CL["joint"], ms=7, zorder=8)
    ax.text(p[0] * 1e3 + 100, p[2] * 1e3 - 150, "给定 TCP 点 $P$", fontsize=8.5)
    ax.plot([0, p[0] * 1e3], [h1, p[2] * 1e3 + dt], color=CL["dim"], lw=0.7, ls=":")
    joint(ax, P2, 40, r"$J_2$", dx=-70, dy=-60)
    ax.set_aspect("equal")
    ax.set_xlim(-380, 2350)
    ax.set_ylim(-260, 2350)
    ax.axis("off")
    ax.set_title("图 3-3  RRRR 逆运动学的两组装配分支", fontsize=FS + 1)
    save(fig, "fig_rrrr_branch.png")


# ============================================================ 图 3-4
def fig_rrrr_dex():
    arm = D.make_rrrr()
    L1, L2, h1, dt = arm.L1, arm.L2, arm.h1, arm.dt
    rs = np.arange(0.05, 2.30, 0.012)
    zs = np.arange(0.0, 2.95, 0.012)
    R_, Z_ = np.meshgrid(rs, zs, indexing="ij")
    zp = Z_ + dt - h1
    c3 = (R_ ** 2 + zp ** 2 - L1 ** 2 - L2 ** 2) / (2 * L1 * L2)
    ok = np.abs(c3) <= 1
    s3 = np.sqrt(np.clip(1 - c3 ** 2, 0, None))
    th3 = -np.arctan2(s3, c3)
    th2 = np.arctan2(zp, R_) - np.arctan2(L2 * np.sin(th3), L1 + L2 * np.cos(th3))
    ok &= (th2 >= arm.q_lim[1, 0]) & (th2 <= arm.q_lim[1, 1])
    ok &= (th3 >= arm.q_lim[2, 0]) & (th3 <= arm.q_lim[2, 1])
    rho = (L1 * np.cos(th2) + L2 * np.cos(th2 + th3)).ravel()
    ok = ok.ravel() & (rho > 0.15)
    s2, c2 = np.sin(th2).ravel(), np.cos(th2).ravel()
    s23, c23 = np.sin(th2 + th3).ravel(), np.cos(th2 + th3).ravel()
    n = R_.size
    J = np.zeros((n, 3, 3))
    J[:, 0, 0] = -rho
    J[:, 0, 1] = -(L1 * s2 + L2 * s23)
    J[:, 0, 2] = -L2 * s23
    J[:, 1, 0] = rho
    J[:, 2, 1] = L1 * c2 + L2 * c23
    J[:, 2, 2] = L2 * c23
    S = np.linalg.svd(J, compute_uv=False)
    cond = np.where(ok, S[:, 0] / np.maximum(S[:, -1], 1e-9), np.nan).reshape(R_.shape)
    sgm = np.where(ok, S[:, 0], np.nan).reshape(R_.shape)

    fig, axs = plt.subplots(1, 2, figsize=(7.6, 3.8), sharey=True)
    for ax, dat, ttl, cm, vmax in (
            (axs[0], cond, "条件数 $\\kappa(\\mathbf{J}_p)$", "RdYlBu_r", 6.0),
            (axs[1], sgm, "误差放大系数 $\\sigma_{\\max}$ / (m/rad)", "viridis", 2.3)):
        d2 = np.clip(dat, 0, vmax)
        pc = ax.pcolormesh(rs, zs, d2.T, cmap=cm, shading="auto", vmin=0, vmax=vmax)
        ax.add_patch(Rectangle((D.RR["r_min"], D.RR["z_lo"]),
                               D.R_WORK - D.RR["r_min"], D.RR["z_hi"] - D.RR["z_lo"],
                               fc="none", ec=CL["env"], lw=1.2, ls="--"))
        ax.set_xlabel("$r$ / m")
        ax.set_title(ttl)
        ax.set_aspect("equal")
        fig.colorbar(pc, ax=ax, pad=0.02, fraction=0.05)
    axs[0].text(2.05, 0.22, "$\\kappa>6$\n(近奇异区)", fontsize=7.5, color="w", ha="center")
    axs[0].set_ylabel("$z$ / m")
    fig.suptitle("图 3-4  RRRR 构型速度传递能力与误差灵敏度分布", y=0.99)
    fig.tight_layout()
    save(fig, "fig_rrrr_dex.png")


# ============================================================ 图 3-5
def fig_rrrr_torque():
    arm = D.make_rrrr()
    qh = D.q_rrrr_home()
    way = [qh,
           arm.ik(np.array([1.10, 0.0, 0.20]), 0.0),
           arm.ik(np.array([1.10, 0.0, 0.95]), 0.0),
           arm.ik(np.array([-0.55, 1.20, 0.95]), np.pi / 2),
           arm.ik(np.array([-0.55, 1.20, 0.20]), np.pi / 2),
           qh]
    Ts = [T.seg_time(way[k], way[k + 1], arm.vel_lim,
                     np.deg2rad([130, 130, 130, 200])) for k in range(len(way) - 1)]
    t, q, qd, qdd = T.cycle(arm, way, Ts, fps=150)
    tau = np.array([arm.tau(q[k], qd[k], qdd[k]) for k in range(len(t))])
    fig, axs = plt.subplots(2, 2, figsize=(7.2, 4.6), sharex=True)
    names = [r"$J_1$ 腰转", r"$J_2$ 肩关节", r"$J_3$ 肘关节", r"$J_4$ 腕转"]
    for i, ax in enumerate(axs.ravel()):
        ax.plot(t, tau[:, i], color="#1f6fb2" if i else "#c0392b", lw=1.3)
        ax.axhline(0, color="#999", lw=0.6)
        ax.set_ylabel(r"$\tau_%d$ / (N$\cdot$m)" % (i + 1))
        ax.set_title(names[i], fontsize=FS - 0.5, pad=2)
        ax.grid(alpha=0.25, lw=0.5)
        ax.tick_params(labelsize=FS - 2)
    for ax in axs[1]:
        ax.set_xlabel("$t$ / s")
    fig.suptitle("图 3-5  RRRR 构型一次取放循环的关节力矩 ($T_{cyc}$=%.1f s)" % t[-1])
    fig.tight_layout()
    save(fig, "fig_rrrr_torque.png")
    return t[-1]


# ============================================================ 图 4-1 SCARA 简图
def fig_scara_scheme():
    arm = D.make_scara()
    a1, a2, h1, st = arm.a1 * 1e3, arm.a2 * 1e3, arm.h1 * 1e3, arm.d3max * 1e3
    t1, t2 = np.deg2rad(55), np.deg2rad(70)
    P1 = np.zeros(2)
    P2 = np.array([a1 * np.cos(t1), a1 * np.sin(t1)])
    P3 = P2 + a2 * np.array([np.cos(t1 + t2), np.sin(t1 + t2)])

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.6))
    # ---- (a) 俯视 ----
    tt = np.linspace(0, 2 * np.pi, 400)
    ax.fill(D.R_WORK * 1e3 * np.cos(tt), D.R_WORK * 1e3 * np.sin(tt),
            color="#e8eff6", zorder=1)
    for rad, ls, c in ((D.R_WORK * 1e3, "--", CL["env"]), (630.0, ":", CL["env"])):
        ax.plot(rad * np.cos(tt), rad * np.sin(tt), ls=ls, color=c, lw=1.0, zorder=2)
    ax.add_patch(Circle(P1, 90, fc="#e9eef3", ec=CL["link"], lw=1.0, zorder=2))
    ax.plot([P1[0], P2[0]], [P1[1], P2[1]], color=CL["link"], lw=9,
            solid_capstyle="round", zorder=4)
    ax.plot([P2[0], P3[0]], [P2[1], P3[1]], color=CL["link2"], lw=7,
            solid_capstyle="round", zorder=4)
    joint(ax, P2, 34, r"$J_2$", dx=-10, dy=-95, fs=8.5)
    joint(ax, P3, 46, r"$J_3,J_4$", dx=115, dy=0, fs=8.5)
    ax.add_patch(Arc(P1, 780, 780, theta1=0, theta2=np.rad2deg(t1),
                     color=CL["acc"], lw=0.9, ls="--"))
    ax.text(440 * np.cos(t1 / 2 + 0.10), 440 * np.sin(t1 / 2 + 0.10), r"$\theta_1$",
            color=CL["acc"], fontsize=10)
    ax.add_patch(Arc(P2, 660, 660, theta1=np.rad2deg(t1), theta2=np.rad2deg(t1 + t2),
                     color=CL["acc"], lw=0.9, ls="--"))
    ax.text(P2[0] + 380 * np.cos(t1 + t2 / 2), P2[1] + 380 * np.sin(t1 + t2 / 2),
            r"$\theta_2$", color=CL["acc"], fontsize=10)
    n1 = np.array([np.sin(t1), -np.cos(t1)])
    dim(ax, P1, P2, f"$a_1$={a1:.0f}", off=(230 * n1[0], 230 * n1[1]),
        rot=np.rad2deg(t1) - 90)
    n2 = np.array([np.sin(t1 + t2), -np.cos(t1 + t2)])
    dim(ax, P2, P3, f"$a_2$={a2:.0f}", off=(230 * n2[0], 230 * n2[1]),
        rot=np.rad2deg(t1 + t2) - 90)
    ax.text(260, -1900, "工作圆 $R$=1800 mm,  死区 $r$<630 mm", color=CL["env"],
            fontsize=7.8, ha="center", va="bottom")
    ax.set_xlim(-1950, 1950)
    ax.set_ylim(-1950, 2050)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("(a) 俯视 (水平面)", fontsize=FS)

    # ---- (b) 侧视 ----
    ground(ax2, -520, 1450)
    ax2.add_patch(Rectangle([-110, 0], 220, h1, fc="#e9eef3", ec=CL["link"], lw=1.0))
    rr = 900
    ax2.plot([0, rr], [h1, h1], color=CL["link"], lw=9, solid_capstyle="round")
    ax2.plot([rr, rr], [h1, h1 - st], color=CL["link2"], lw=6, solid_capstyle="butt")
    ax2.plot([rr - 110, rr + 110], [h1 - st, h1 - st], color=CL["joint"], lw=3)
    ax2.plot([-110, 110], [h1, h1], color=CL["link"], lw=0)
    dim(ax2, (0, 0), (0, h1), f"$h_1$={h1:.0f}", off=(-300, 0), rot=90)
    dim(ax2, (rr, h1), (rr, h1 - st), f"$s$={st:.0f}", off=(255, 0), rot=90)
    ax2.plot([0, 0], [0, h1], color=CL["dim"], lw=0.6, ls=":")
    ax2.annotate("水平臂平面", xy=(200, h1), xytext=(210, h1 + 250), fontsize=7.8,
                 color=CL["link"], arrowprops=dict(arrowstyle="-", lw=0.6,
                                                   color=CL["link"]))
    ax2.text(rr, h1 - st - 150, "Z 轴移动副 $J_3$\n(末端 $J_4$ 回转)", fontsize=7.8,
             ha="center", va="top")
    ax2.set_xlim(-600, 1350)
    ax2.set_ylim(-520, h1 + 420)
    ax2.set_aspect("equal")
    ax2.axis("off")
    ax2.set_title("(b) 侧视 (垂直行程)", fontsize=FS)
    fig.suptitle("图 4-1  SCARA 机械臂机构简图与尺寸链", fontsize=FS + 1, y=0.99)
    fig.tight_layout()
    save(fig, "fig_scara_scheme.png")


# ============================================================ 图 4-2 SCARA 工作空间
def fig_scara_ws():
    arm = D.make_scara()
    n = 260
    xs = np.linspace(-2.05, 2.05, n)
    X, Y = np.meshgrid(xs, xs, indexing="ij")
    r = np.hypot(X, Y)
    c2 = (r ** 2 - arm.a1 ** 2 - arm.a2 ** 2) / (2 * arm.a1 * arm.a2)
    ok = np.abs(c2) <= 1
    ok &= r <= D.R_WORK
    ok &= r >= 0.63 * 0.0
    th2 = np.arctan2(np.sqrt(np.clip(1 - c2 ** 2, 0, None)), c2)
    rho2 = np.sqrt((arm.a1 * np.cos(th2)) ** 2 + 0 + 0)
    J11 = -(arm.a1 * np.sin(np.arctan2(Y, X) + 0)) - 0
    w = np.where(ok, np.abs(arm.a1 * arm.a2 * np.sin(th2)), np.nan)

    fig = plt.figure(figsize=(7.4, 3.8))
    ax = fig.add_axes([0.07, 0.13, 0.40, 0.70])
    pc = ax.pcolormesh(xs, xs, w.T, cmap="viridis", shading="auto")
    cb = fig.colorbar(pc, ax=ax, pad=0.02, fraction=0.05, shrink=0.85)
    cb.set_label("可操作度 $w$ / m$^2$", fontsize=FS - 1)
    cb.ax.tick_params(labelsize=FS - 2)
    th = np.linspace(0, 2 * np.pi, 400)
    for rad, ls in ((D.R_WORK, "--"), (0.63, ":")):
        ax.plot(rad * np.cos(th), rad * np.sin(th), ls=ls, color=CL["env"], lw=1.1)
    ax.plot([0], [0], "o", color="w", ms=4)
    ax.set_aspect("equal")
    ax.set_xlabel("$x$ / m")
    ax.set_ylabel("$y$ / m")
    ax.set_title("(a) 水平可达域 ($z$ 向全行程)", fontsize=FS)
    ax.text(0.02, -1.95, "虚线: 任务包络 $R$=1.8 m", color=CL["env"], fontsize=7.2)

    ax2 = fig.add_axes([0.60, 0.17, 0.33, 0.62])
    ax2.bar([0], [D.SC["stroke"]], width=0.34, color="#1f6fb2", alpha=0.85)
    ax2.bar([1], [1.71 - 0.09], width=0.34, color="#c0392b", alpha=0.55)
    ax2.set_xticks([0, 1])
    ax.set_xticklabels(["SCARA\n$\\Delta z$", "RRRR\n$\\Delta z$"])
    ax.set_ylabel("$\\Delta z$ / m")
    ax.set_ylim(0, 1.95)
    ax.grid(axis="y", alpha=0.25, lw=0.5)
    for x, v in ((0, D.SC["stroke"]), (1, 1.71 - 0.09)):
        ax2.text(x, v + 0.05, f"{v:.2f} m", ha="center", fontsize=8.5)
    ax2.set_title("(b) 垂直工作空间对比", fontsize=FS)
    fig.suptitle("图 4-2  SCARA 构型工作空间", fontsize=FS + 1, y=0.99)
    save(fig, "fig_scara_ws.png")


# ============================================================ 图 4-3 SCARA 灵巧性
def fig_scara_dex():
    arm = D.make_scara()
    a1, a2 = arm.a1, arm.a2
    xs = np.linspace(-2.05, 2.05, 300)
    X, Y = np.meshgrid(xs, xs, indexing="ij")
    r = np.hypot(X, Y)
    c2 = (r ** 2 - a1 ** 2 - a2 ** 2) / (2 * a1 * a2)
    ok = (np.abs(c2) <= 1) & (r <= D.R_WORK)
    th2 = np.arctan2(np.sqrt(np.clip(1 - c2 ** 2, 0, None)), c2)
    th1 = np.arctan2(Y, X) - np.arctan2(a2 * np.sin(th2), a1 + a2 * np.cos(th2))
    s1, c1 = np.sin(th1), np.cos(th1)
    s12, c12 = np.sin(th1 + th2), np.cos(th1 + th2)
    sx, sy = s12.ravel(), c12.ravel()
    th2r = th2.ravel()
    n = X.size
    J = np.zeros((n, 3, 3))
    J[:, 0, 0] = -a1 * s1.ravel() - a2 * sx
    J[:, 0, 1] = -a2 * sx
    J[:, 1, 0] = a1 * c1.ravel() + a2 * sy
    J[:, 1, 1] = a2 * sy
    J[:, 2, 2] = -1.0
    S = np.linalg.svd(J, compute_uv=False)
    cond = np.where(ok.ravel(), S[:, 0] / np.maximum(S[:, -1], 1e-9), np.nan).reshape(X.shape)
    fig, ax = plt.subplots(figsize=(5.2, 4.4))
    pc = ax.pcolormesh(xs, xs, np.clip(cond, 0, 8).T, cmap="RdYlBu_r", shading="auto",
                       vmin=1, vmax=8)
    fig.colorbar(pc, ax=ax, pad=0.02, fraction=0.045).set_label(
        "条件数 $\\kappa(\\mathbf{J}_p)$", fontsize=FS - 1)
    th = np.linspace(0, 2 * np.pi, 400)
    ax.plot(D.R_WORK * np.cos(th), D.R_WORK * np.sin(th), "--", color=CL["env"], lw=1.1)
    ax.plot(0.63 * np.cos(th), 0.63 * np.sin(th), ":", color=CL["env"], lw=1.0)
    ax.set_aspect("equal")
    ax.set_xlabel("$x$ / m")
    ax.set_ylabel("$y$ / m")
    ax.set_title("图 4-3  SCARA 水平面条件数分布")
    save(fig, "fig_scara_dex.png")


# ============================================================ 图 4-4 SCARA 力矩
def fig_scara_torque():
    arm = D.make_scara()
    way = [D.q_scara_home(),
           arm.ik(np.array([1.10, 0.0, 0.55]), 0.0),
           arm.ik(np.array([1.10, 0.0, 1.02]), 0.0),
           arm.ik(np.array([-0.55, 1.20, 1.02]), np.pi / 2),
           arm.ik(np.array([-0.55, 1.20, 0.55]), np.pi / 2),
           D.q_scara_home()]
    al = np.deg2rad([130, 130, 100, 200])
    al[2] = 1.6
    Ts = [T.seg_time(way[k], way[k + 1], arm.vel_lim, al) for k in range(len(way) - 1)]
    t, q, qd, qdd = T.cycle(arm, way, Ts, fps=150)
    tau = np.array([arm.tau(q[k], qd[k], qdd[k]) for k in range(len(t))])
    fig, axs = plt.subplots(2, 2, figsize=(7.2, 4.6), sharex=True)
    names = [r"$J_1$ 肩回转", r"$J_2$ 肘回转", r"$J_3$ Z 轴移动", r"$J_4$ 末端回转"]
    for i, ax in enumerate(axs.ravel()):
        ax.plot(t, tau[:, i], color="#1f6fb2" if i else "#c0392b", lw=1.3)
        ax.axhline(0, color="#999", lw=0.6)
        ax.set_ylabel(r"$\tau_%d$ / (N$\cdot$m)" % (i + 1))
        ax.set_title(names[i], fontsize=FS - 0.5, pad=2)
        ax.grid(alpha=0.25, lw=0.5)
        ax.tick_params(labelsize=FS - 2)
    for ax in axs[1]:
        ax.set_xlabel("$t$ / s")
    fig.suptitle("图 4-4  SCARA 构型一次取放循环的关节力矩 ($T_{cyc}$=%.1f s)" % t[-1])
    fig.tight_layout()
    save(fig, "fig_scara_torque.png")
    return t[-1]


# ============================================================ 图 5-1 Delta 简图
def fig_delta_scheme():
    dl = D.make_delta()
    q = D.q_delta_home()
    P, _ = dl.fk(q)
    fig = plt.figure(figsize=(6.2, 5.0))
    ax = fig.add_subplot(111, projection="3d")
    # 静平台三角形
    base = np.array([dl.base_pt(i) for i in range(3)])
    ax.plot(*np.vstack([base, base[:1]]).T, color=CL["joint"], lw=1.6)
    for i in range(3):
        B = dl.base_pt(i)
        E = dl.elbow(i, q[i])
        Pi = P + dl.rp * np.array([np.cos(dl.phi[i]), np.sin(dl.phi[i]), 0])
        ax.plot([B[0], E[0]], [B[1], E[1]], [B[2], E[2]], color=CL["link"], lw=5,
                solid_capstyle="round")
        ax.scatter([B[0]], [B[1]], [B[2]], color=CL["acc"], s=22, zorder=5)
        # 平行四边形从动臂 (画两条平行杆)
        u = np.array([np.cos(dl.phi[i]), np.sin(dl.phi[i]), 0])
        v = np.array([-np.sin(dl.phi[i]), np.cos(dl.phi[i]), 0])
        for sgn in (-1, 1):
            off = 0.035 * (u * sgn * 0.6 + v * sgn * 0.8)
            ax.plot([E[0] + off[0], Pi[0] + off[0]],
                    [E[1] + off[1], Pi[1] + off[1]],
                    [E[2] + off[2], Pi[2] + off[2]], color=CL["link2"], lw=1.6)
        ax.scatter([E[0]], [E[1]], [E[2]], color=CL["joint"], s=16)
    plat = np.array([P + dl.rp * np.array([np.cos(dl.phi[i]), np.sin(dl.phi[i]), 0])
                     for i in range(3)])
    ax.plot(*np.vstack([plat, plat[:1]]).T, color="#8e44ad", lw=2.0)
    ax.plot([0, 0], [0, 0], [0, dl.h0], color=CL["dim"], lw=0.9, ls=":")
    ax.plot([0, 0.30], [0, 0], [0, 0], color=CL["dim"], lw=0.7)
    ax.text(0.34, 0, 0.02, "$R_b$=%.0f" % (dl.Rb * 1e3), fontsize=8, color=CL["dim"])
    ax.text(P[0] + 0.06, P[1], P[2], "$P(x,y,z)$", fontsize=8.5)
    ax.text(0.02, 0.02, dl.h0 * 0.55, "$h_0$", fontsize=9, color=CL["dim"])
    ax.text(dl.Rb * 0.55, dl.Rb * 0.30, 0.06, "静平台", fontsize=8)
    ax.text(P[0], P[1], P[2] - 0.09, "动平台", fontsize=8, color="#8e44ad")
    ax.text((dl.base_pt(0)[0] + dl.elbow(0, q[0])[0]) / 2,
            (dl.elbow(0, q[0])[1]) / 2, (dl.elbow(0, q[0])[2]) / 2 + 0.05,
            "$L$", fontsize=9.5)
    ax.text((dl.elbow(0, q[0])[0] + P[0]) / 2, (dl.elbow(0, q[0])[1] + P[1]) / 2 - 0.2,
            (dl.elbow(0, q[0])[2] + P[2]) / 2, "$l$", fontsize=9.5)
    ax.set_axis_off()
    ax.view_init(elev=24, azim=-62)
    try:
        ax.set_box_aspect((1, 1, 1.25))
    except Exception:
        pass
    ax.set_title("图 5-1  Delta(3T1R)机构结构示意图")
    save(fig, "fig_delta_scheme.png")


# ============================================================ 图 5-2 单支链几何
def fig_delta_chain():
    dl = D.make_delta()
    th = np.deg2rad(50)
    B = np.array([dl.Rb, 0.0])
    E = np.array([dl.Rb + dl.Lu * np.cos(th), -dl.Lu * np.sin(th)])
    z_p = dl.h0
    P1 = np.array([dl.rp, z_p])
    fig, ax = plt.subplots(figsize=(6.0, 3.9))
    ax.add_patch(Circle(E, dl.Ll, fc="none", ec=CL["link2"], lw=1.0, ls="--"))
    ax.plot([0, 0.55], [0, 0], color=CL["joint"], lw=3, solid_capstyle="butt")
    ax.plot([0, 0], [-0.42, 0], color=CL["dim"], lw=0.9, ls=":")
    ax.plot([B[0], E[0]], [B[1], E[1]], color=CL["link"], lw=7, solid_capstyle="round")
    ax.plot([E[0], P1[0]], [E[1], P1[1]], color="#8e44ad", lw=3.5, solid_capstyle="round")
    ax.plot([0, P1[0]], [z_p, z_p], color=CL["dim"], lw=0.9, ls=":")
    ax.plot([B[0]], [0], "o", color=CL["acc"], ms=7, zorder=6)
    ax.plot([E[0]], [E[1]], "o", color=CL["joint"], ms=6)
    ax.plot([P1[0]], [z_p], "o", color="#8e44ad", ms=7)
    ax.annotate("", xy=(B[0] + 0.16, -0.02), xytext=(B[0], 0.0),
                arrowprops=dict(arrowstyle="-|>", lw=0.8, color=CL["acc"],
                                connectionstyle="arc3,rad=-0.3"))
    ax.text(B[0] + 0.15, -0.115, r"$\theta_i$", color=CL["acc"], fontsize=11)
    ax.text((B[0] + E[0]) / 2, (E[1]) / 2 + 0.075, "$L$", fontsize=10.5)
    ax.text((E[0] + P1[0]) / 2 - 0.12, (E[1] + z_p) / 2 + 0.06, "$l$", fontsize=10.5,
            color="#8e44ad")
    ax.text(B[0] + 0.02, 0.045, "$B_i$", fontsize=9)
    ax.text(E[0] + 0.03, E[1] + 0.03, "$E_i$", fontsize=9)
    ax.text(P1[0] - 0.02, z_p - 0.10, "$P_i$", fontsize=9, color="#8e44ad")
    ax.annotate("动平台中心 $P$\n$(u_i,v_i,z)$", xy=(P1[0], z_p), xytext=(0.42, z_p - 0.30),
                fontsize=8.5, arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.annotate("约束: $|P_i-E_i|=l$", xy=(E[0] + 0.30, -0.42), xytext=(0.05, -0.62),
                fontsize=8.5, arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.text(0.02, 0.10, "$z$", fontsize=10)
    ax.text(0.56, -0.03, "$u_i$", fontsize=10)
    ax.set_xlim(-0.20, 1.15)
    ax.set_ylim(-0.95, 0.35)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("图 5-2  Delta 单支链逆解几何")
    save(fig, "fig_delta_chain.png")


# ============================================================ 图 5-3 Delta 工作空间
def fig_delta_ws():
    dl = D.make_delta()
    rhos = np.linspace(0, 0.85, 120)

    def rho_max_at(phi, z):
        best = 0.0
        for rr in rhos:
            P = np.array([rr * np.cos(phi), rr * np.sin(phi), z])
            q = dl.ik(P)
            if q is not None and dl.q_in_limits(q):
                best = rr
        return best

    fig, axs = plt.subplots(1, 2, figsize=(7.6, 3.6))
    ax = axs[0]
    zz = np.linspace(dl.h0 - 0.28, dl.h0 + 0.12, 80)
    rr_ax = np.linspace(0.0, 0.85, 100)
    M = np.full((len(rr_ax), len(zz)), np.nan)
    for iz, z in enumerate(zz):
        for ir, rr in enumerate(rr_ax):
            P = np.array([rr, 0.0, z])
            q = dl.ik(P)
            if q is not None and dl.q_in_limits(q):
                M[ir, iz] = rr
    ax.pcolormesh(zz, rr_ax, M, cmap="Blues_r", shading="auto", vmin=0, vmax=0.9,
                  alpha=0.55)
    ax.plot(zz, [0] * len(zz), color=CL["joint"], lw=0)
    rmax_curve = [np.nanmax(np.where(np.isnan(M[:, j]), np.nan, rr_ax)) if
                  not np.all(np.isnan(M[:, j])) else np.nan for j in range(len(zz))]
    ax.plot(zz, rmax_curve, color="#1f6fb2", lw=1.5, label="可达边界 ($\\varphi=0$)")
    ax.plot([dl.h0, dl.h0], [0, 0.85], color=CL["dim"], lw=0.7, ls=":")
    ax.annotate("$h_0$=%.0f mm" % (dl.h0 * 1e3), xy=(dl.h0, 0.80),
                xytext=(dl.h0 - 0.24, 0.80), fontsize=8.5, color=CL["dim"],
                arrowprops=dict(arrowstyle="-", lw=0.6, color=CL["dim"]))
    ax.plot([0, 0], [0, dl.h0], color=CL["joint"], lw=1.6)
    ax.set_xlabel("高度 $z$ / m")
    ax.set_ylabel("水平半径 $\\rho$ / m")
    ax.set_ylim(0, 0.75)
    ax.set_xlim(zz[0], zz[-1])
    ax.legend(loc="upper left", framealpha=0.92, fontsize=7.5)
    ax.set_title("(a) 工作空间子午截面 ($\\varphi=0$)", fontsize=FS)
    ax.grid(alpha=0.22, lw=0.5)

    ax2 = axs[1]
    ph = np.linspace(0, 2 * np.pi, 145)
    rr = np.array([rho_max_at(p, dl.h0 - 0.10) for p in ph])
    ax2.fill(rr * np.cos(ph), rr * np.sin(ph), color="#1f6fb2", alpha=0.30)
    ax2.plot(rr * np.cos(ph), rr * np.sin(ph), color="#1f6fb2", lw=1.4)
    tt2 = np.linspace(0, 2 * np.pi, 300)
    for rad in (0.2, 0.4, 0.6):
        ax2.plot(rad * np.cos(tt2), rad * np.sin(tt2), color="#bbbbbb", lw=0.6, ls=":")
        ax2.text(rad * 0.72, -rad * 0.72, f"{rad}", fontsize=7, color="#999999")
    for k in range(3):
        ax2.plot([0, 0.72 * np.cos(dl.phi[k])], [0, 0.72 * np.sin(dl.phi[k])],
                 color=CL["acc"], lw=0.9, ls="--")
    ax2.plot(0, 0, "+", color=CL["joint"], ms=8)
    ax2.set_aspect("equal")
    ax2.set_xlim(-0.80, 0.80)
    ax2.set_ylim(-0.80, 0.80)
    ax2.set_xlabel("$x$ / m")
    ax2.set_ylabel("$y$ / m")
    ax2.set_title("(b) 名义工作平面可达域 ($z=h_0-0.1$ m)", fontsize=FS)
    ax2.grid(alpha=0.18, lw=0.5)
    fig.suptitle("图 5-3  Delta 构型工作空间 ($R_b$=350, $L$=550, $l$=1100 mm)", y=1.03)
    fig.tight_layout()
    save(fig, "fig_delta_ws.png")


# ============================================================ 图 5-4 Delta 条件数
def fig_delta_dex():
    dl = D.make_delta()
    xs = np.linspace(-0.42, 0.42, 90)
    X, Y = np.meshgrid(xs, xs, indexing="ij")
    Z = np.full(X.shape, dl.h0 - 0.12)
    cond = np.full(X.shape, np.nan)
    for i in range(X.shape[0]):
        for j in range(X.shape[1]):
            q = dl.ik(np.array([X[i, j], Y[i, j], Z[i, j]]))
            if q is None:
                continue
            Jp = dl.jac(q)[:3, :3]
            S = np.linalg.svd(Jp, compute_uv=False)
            cond[i, j] = S[0] / S[-1] if S[-1] > 1e-9 else np.nan
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    pc = ax.pcolormesh(xs, xs, np.clip(cond, 0, 6).T, cmap="RdYlBu_r", shading="auto",
                       vmin=1, vmax=6)
    fig.colorbar(pc, ax=ax, pad=0.02, fraction=0.045).set_label(
        "条件数 $\\kappa(\\mathbf{J}_p)$", fontsize=FS - 1)
    ax.set_aspect("equal")
    ax.set_xlabel("$x$ / m")
    ax.set_ylabel("$y$ / m")
    ax.set_title("图 5-4  Delta 名义工作平面条件数分布")
    save(fig, "fig_delta_dex.png")


# ============================================================ 图 6-1 对比
def fig_compare():
    r, s, d = RES["rrrr"], RES["scara"], RES["delta_big"]
    names = ["RRRR", "SCARA", "Delta"]
    cols = ["#1f6fb2", "#e67e22", "#8e44ad"]
    dat = [
        ("工作空间体积 / m$^3$", [r["ws"]["volume"], s["ws"]["volume"], d["volume"]], False),
        ("本体质量 / kg", [r["mass"], s["mass"], d["mass"]], True),
        ("峰值关节力矩 / (N$\\cdot$m)", [max(r["torque"]["accel"]), max(s["torque"]["accel"]),
                                        max(d["torque"]["accel"])], True),
        ("条件数中值", [r["metrics"]["cond_med"], s["metrics"]["cond_med"],
                       d["metrics"]["cond_med"]], False),
        ("所需关节刚度 / (N$\\cdot$m/rad)", [r["metrics"]["kreq"], s["metrics"]["kreq"],
                                         d["metrics"]["kreq"]], True),
        ("单次搬移时间 / s", [r["time_ptp"], s["time_ptp"], d["time_ptp"]], False),
    ]
    fig, axs = plt.subplots(2, 3, figsize=(7.6, 4.3))
    for ax, (ttl, vals, logy) in zip(axs.ravel(), dat):
        ax.bar(names, vals, color=cols, width=0.6)
        if logy:
            ax.set_yscale("log")
        for k, v in enumerate(vals):
            ax.text(k, v, (f"{v:,.0f}" if v >= 100 else f"{v:.3g}"), ha="center",
                    va="bottom", fontsize=7.4)
        ax.set_title(ttl, fontsize=FS - 1.5, pad=3)
        ax.grid(axis="y", alpha=0.25, lw=0.5)
        ax.tick_params(labelsize=FS - 2)
        if logy:
            ax.set_ylim(min(vals) * 0.4, max(vals) * 3)
    fig.suptitle("图 6-1  三种构型在相同任务包络下的性能对比", fontsize=FS + 1)
    fig.tight_layout()
    save(fig, "fig_compare.png")


# ============================================================ 图 7-1 轨迹
def fig_traj():
    arm = D.make_rrrr()
    q0 = D.q_rrrr_home()
    q1 = arm.ik(np.array([-0.60, 1.25, 0.85]), np.pi / 2)
    Tt = T.seg_time(q0, q1, arm.vel_lim, np.deg2rad([130, 130, 130, 200]))
    t = np.linspace(0, Tt, 200)
    q, qd = T.quintic(q0, q1, Tt, t)
    s = t / Tt
    qdd_s = (60 * s - 180 * s ** 2 + 120 * s ** 3) / Tt ** 2

    fig, axs = plt.subplots(1, 3, figsize=(7.8, 2.9))
    axs[0].plot(t, np.rad2deg(q[0]), color="#1f6fb2", label="$\\theta_1$")
    axs[0].plot(t, np.rad2deg(q[1]), color="#c0392b", label="$\\theta_2$")
    axs[0].plot(t, np.rad2deg(q[2]), color="#27ae60", label="$\\theta_3$")
    axs[0].set_ylabel("$\\theta$ / (°)")
    axs[0].set_title("(a) 关节角", fontsize=FS)
    axs[0].legend(fontsize=6.5, loc="best")
    axs[1].plot(t, qd.T[:, 0], color="#1f6fb2")
    axs[1].plot(t, qd.T[:, 1], color="#c0392b")
    axs[1].plot(t, qd.T[:, 2], color="#27ae60")
    axs[1].set_ylabel("$\\dot{\\theta}$ / (rad/s)")
    axs[1].set_title("(b) 关节角速度", fontsize=FS)
    axs[2].plot(t, qdd_s * (q1 - q0)[2], color="#27ae60")
    axs[2].set_ylabel("$\\ddot{\\theta}_3$ / (rad/s$^2$)")
    axs[2].set_title("(c) 关节角加速度", fontsize=FS)
    for ax in axs:
        ax.set_xlabel("$t$ / s")
        ax.grid(alpha=0.25, lw=0.5)
    fig.suptitle("图 7-1  关节空间五次多项式插补 ($T$=%.2f s)" % Tt, fontsize=FS + 1)
    fig.tight_layout()
    save(fig, "fig_traj.png")
    return Tt


# ============================================================ 图 7-2 直线插补偏差
def fig_traj_line():
    arm = D.make_rrrr()
    p0 = np.array([1.35, 0.20, 0.45])
    p1 = np.array([0.30, 1.30, 0.95])
    psi0, psi1 = 0.0, np.pi / 2
    q0 = arm.ik(p0, psi0)
    q1 = arm.ik(p1, psi1)
    Tt = T.seg_time(q0, q1, arm.vel_lim, np.deg2rad([130, 130, 130, 200]))
    t = np.linspace(0, Tt, 300)
    q, qd = T.quintic(q0, q1, Tt, t)
    pts = np.array([arm.fk(q[:, k])[0] for k in range(q.shape[1])])
    d = p1 - p0
    dd = d / np.linalg.norm(d)
    proj = (pts - p0) @ dd
    perp = pts - p0 - np.outer(proj, dd)
    dev = np.linalg.norm(perp, axis=1)
    # 参考直线
    line = np.array([p0 + u * d for u in np.linspace(0, 1, 50)])
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.2))
    axs[0].plot(line[:, 0], line[:, 1], "k--", lw=1.0, label="期望直线")
    axs[0].plot(pts[:, 0], pts[:, 1], color="#1f6fb2", lw=1.4, label="关节插补路径")
    axs[0].plot(p0[0], p0[1], "o", color="#27ae60", ms=5)
    axs[0].plot(p1[0], p1[1], "s", color="#c0392b", ms=5)
    axs[0].set_xlabel("$x$ / m")
    axs[0].set_ylabel("$y$ / m")
    axs[0].set_aspect("equal")
    axs[0].legend(fontsize=7.5)
    axs[0].set_title("(a) 水平面内的路径偏差", fontsize=FS)
    axs[1].plot(t, dev * 1e3, color="#c0392b")
    axs[1].set_xlabel("$t$ / s")
    axs[1].set_ylabel("偏离直线的距离 / mm")
    axs[1].grid(alpha=0.25, lw=0.5)
    axs[1].set_title("(b) 最大偏差 %.1f mm" % (dev.max() * 1e3), fontsize=FS)
    fig.suptitle("图 7-2  关节空间插补与笛卡尔直线运动的路径偏差", fontsize=FS + 1)
    fig.tight_layout()
    save(fig, "fig_traj_line.png")
    return float(dev.max() * 1e3)


# ============================================================ 图 7-3 寸动
def fig_inching():
    arm = D.make_rrrr()
    q = D.q_rrrr_home()
    n = 60
    qs = T.inching(arm, q, 1, np.deg2rad(2.0), n)
    tau = np.array([arm.gravity(qq) for qq in qs])
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
    axs[0].plot(np.arange(n) / (n - 1) * 0.2, np.rad2deg(qs[:, 1] - q[1]),
                color="#1f6fb2")
    axs[0].set_xlabel("$t$ / s")
    axs[0].set_ylabel("$\\Delta\\theta_2$ / (°)")
    axs[0].set_title("(a) 单次寸动 2° 的关节增量", fontsize=FS)
    axs[1].plot(np.arange(n) / (n - 1) * 0.2, tau[:, 1], color="#c0392b")
    axs[1].set_xlabel("$t$ / s")
    axs[1].set_ylabel("$\\tau_2$ / (N$\\cdot$m)")
    axs[1].set_title("(b) 寸动过程中的肩关节力矩变化", fontsize=FS)
    for ax in axs:
        ax.grid(alpha=0.25, lw=0.5)
    fig.suptitle("图 7-3  寸动 (JOG) 运动模型", fontsize=FS + 1)
    fig.tight_layout()
    save(fig, "fig_inching.png")


if __name__ == "__main__":
    print("figures ->", FIG)
    fig_rrrr_scheme()
    fig_rrrr_ws()
    fig_rrrr_branch()
    fig_rrrr_dex()
    t1 = fig_rrrr_torque()
    fig_scara_scheme()
    fig_scara_ws()
    fig_scara_dex()
    t2 = fig_scara_torque()
    fig_delta_scheme()
    fig_delta_chain()
    fig_delta_ws()
    fig_delta_dex()
    fig_compare()
    t3 = fig_traj()
    dev = fig_traj_line()
    fig_inching()
    print("cycle times:", round(t1, 2), round(t2, 2), round(t3, 2), "dev=%.2f mm" % dev)
