# -*- coding: utf-8 -*-
"""traj.py -- 轨迹规划模型: 关节空间五次多项式 / 笛卡尔直线插补 / 寸动"""
import numpy as np


def seg_time(q0, q1, vmax, amax):
    """五次多项式分段时长: 峰值速度 1.875*Δq/T, 峰值加速度 5.7735*Δq/T^2"""
    dq = np.abs(np.asarray(q1, float) - np.asarray(q0, float))
    Tv = 1.875 * dq / np.asarray(vmax, float)
    Ta = np.sqrt(5.7735 * dq / np.asarray(amax, float))
    return float(max(np.max(Tv), np.max(Ta), 0.05))


def quintic(q0, q1, T, t):
    """五次多项式 (位置/速度/加速度连续, 首末端加速度为零)"""
    q0 = np.atleast_1d(np.asarray(q0, dtype=float))
    q1 = np.atleast_1d(np.asarray(q1, dtype=float))
    s = np.clip(np.asarray(t, dtype=float) / T, 0.0, 1.0)
    s3 = 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5
    ds = (30 * s ** 2 - 60 * s ** 3 + 30 * s ** 4) / T
    q = q0[:, None] + (q1 - q0)[:, None] * s3
    qd = (q1 - q0)[:, None] * ds
    return q, qd


def trapezoid(dq, T, vmax, amax):
    """梯形/三角形速度规划, 返回时间标定系数"""
    dq = np.abs(dq)
    tc = vmax / amax
    if dq >= vmax ** 2 / amax:          # 可达匀速段
        return dq / vmax + vmax / amax
    return 2 * np.sqrt(dq / amax)


def path_line(arm, p0, p1, psi0, psi1, n=60):
    """笛卡尔直线插补 -> 关节空间序列 (逆解逐点)"""
    qs = []
    for k in range(n + 1):
        s = k / n
        p = (1 - s) * np.asarray(p0, float) + s * np.asarray(p1, float)
        psi = (1 - s) * psi0 + s * psi1
        q = arm.ik(p, psi)
        if q is None:
            return None
        qs.append(q)
    return np.array(qs)


def path_arc(arm, c, r, z, ang0, ang1, psi, n=60):
    qs = []
    for k in range(n + 1):
        a = ang0 + (ang1 - ang0) * k / n
        p = np.array([c[0] + r * np.cos(a), c[1] + r * np.sin(a), z])
        q = arm.ik(p, psi)
        if q is None:
            return None
        qs.append(q)
    return np.array(qs)


def inching(arm, q, axis, step, n=20):
    """寸动: 沿指定关节轴(0..3)以给定步长增量移动, 返回插补序列"""
    dq = np.zeros(4)
    dq[axis] = step
    q1 = q + dq
    q1 = np.clip(q1, arm.q_lim[:, 0], arm.q_lim[:, 1])
    return quintic(q, q1, 0.2, np.linspace(0, 0.2, n))[0].T


def cycle(arm, waypoints, T_seg, fps=120, qdd_lim=None):
    """多段 PTP 循环: 返回 (t, q, qd, qdd)"""
    ts, qs, qds, qdds = [], [], [], []
    t0 = 0.0
    for k in range(len(waypoints) - 1):
        q0, q1 = np.asarray(waypoints[k], float), np.asarray(waypoints[k + 1], float)
        T = T_seg[k]
        n = max(int(T * fps), 8)
        tt = np.linspace(0, T, n, endpoint=False)
        for t in tt:
            s = t / T
            s3 = 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5
            ds = (30 * s ** 2 - 60 * s ** 3 + 30 * s ** 4) / T
            dds = (60 * s - 180 * s ** 2 + 120 * s ** 3) / T ** 2
            qs.append(q0 + (q1 - q0) * s3)
            qds.append((q1 - q0) * ds)
            qdds.append((q1 - q0) * dds)
            ts.append(t0 + t)
        t0 += T
    return (np.array(ts), np.array(qs), np.array(qds), np.array(qdds))
