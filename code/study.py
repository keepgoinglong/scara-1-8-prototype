# -*- coding: utf-8 -*-
"""
study.py  --  三构型尺寸综合、工作空间、性能指标计算
输出:
  ../out/results.json   报告用全部数值
  ../out/ws_*.npz       绘图用工作空间数据
"""
import json
import os
import numpy as np

from robotmath import (RRRR, SCARA, DELTA, G, link_mass)

np.random.seed(20241109)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out")
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- 任务输入
GROUPS = [
    dict(g=1, payload=30, R=2.00), dict(g=2, payload=32, R=1.95),
    dict(g=3, payload=34, R=1.90), dict(g=4, payload=36, R=1.85),
    dict(g=5, payload=38, R=1.80), dict(g=6, payload=40, R=1.75),
    dict(g=7, payload=42, R=1.70), dict(g=8, payload=44, R=1.60),
    dict(g=9, payload=46, R=1.50), dict(g=10, payload=48, R=1.40),
    dict(g=11, payload=50, R=1.30), dict(g=12, payload=52, R=1.20),
]
BASE = dict(GROUPS[4])
ACC = 0.3
ALPHA = np.deg2rad(130.0)

# 设计包络 (以工作半径 R 归一)
E_RMIN, E_ZLO, E_ZHI = 0.35, 0.05, 0.95
E_H1, E_DT, E_CLEAR, E_LAM = 0.50, 0.11, 1.12, 0.50


# ================================================================= RRRR
def size_rrrr(Rw, payload):
    h1, dt = E_H1 * Rw, E_DT * Rw
    z_lo, z_hi = E_ZLO * Rw, E_ZHI * Rw
    rmin = E_RMIN * Rw
    d_max = np.hypot(Rw, h1 - z_hi - dt)
    Lsum = E_CLEAR * d_max
    L1 = E_LAM * Lsum
    L2 = (1 - E_LAM) * Lsum
    # 包络上所需关节角 -> 设计行程
    rs = np.linspace(rmin, Rw, 40)
    zs = np.linspace(z_lo, z_hi, 40)
    R_, Z_ = np.meshgrid(rs, zs, indexing="ij")
    zp = Z_ + dt - h1
    c3 = (R_ ** 2 + zp ** 2 - L1 ** 2 - L2 ** 2) / (2 * L1 * L2)
    s3 = np.sqrt(np.clip(1 - c3 ** 2, 0, None))
    th3 = -np.arctan2(s3, c3)
    th2 = np.arctan2(zp, R_) - np.arctan2(L2 * np.sin(th3), L1 + L2 * np.cos(th3))
    d_min = np.hypot(R_, Z_ + dt - h1).min()
    c3min = (d_min ** 2 - L1 ** 2 - L2 ** 2) / (2 * L1 * L2)
    return dict(h1=h1, L1=L1, L2=L2, dt=dt, d_max=d_max, d_min=float(d_min),
                reach=Lsum, r_min=rmin, z_lo=z_lo, z_hi=z_hi, Rw=Rw, payload=payload,
                th2_req=(np.rad2deg(th2.min()), np.rad2deg(th2.max())),
                th3_req=(np.rad2deg(th3.min()), np.rad2deg(th3.max())),
                th3_fold_lim=float(np.rad2deg(-np.arccos(np.clip(c3min, -1, 1)))),
                util=d_max / Lsum)


def make_rrrr(d):
    m_tool = 0.10 * d["payload"] + 4.0
    arm = RRRR(d["h1"], d["L1"], d["L2"], d["dt"],
               masses=(180.0, link_mass(d["L1"], 0.24, 0.20, 0.008)[0] + 14.0,
                       link_mass(d["L2"], 0.20, 0.17, 0.007)[0] + 22.0,
                       d["payload"] + m_tool))
    th2lo = np.floor(d["th2_req"][0] / 5.0) * 5.0 - 5.0
    th2hi = np.ceil(d["th2_req"][1] / 5.0) * 5.0 + 5.0
    th3lo = np.floor(d["th3_req"][0] / 5.0) * 5.0 - 5.0
    th3hi = 0.0
    arm.q_lim = np.deg2rad([[-170, 170], [th2lo, th2hi], [th3lo, th3hi], [-180, 180]])
    arm.J2 = (th2lo, th2hi)
    arm.J3 = (th3lo, th3hi)
    return arm


def ws_rrrr(arm, dr=0.01, dz=0.01):
    rmax = arm.L1 + arm.L2 + 0.05
    zmax = arm.h1 + arm.L1 + arm.L2 + 0.05
    rs = np.arange(0.02, rmax, dr)
    zs = np.arange(0.02, zmax, dz)
    R_, Z_ = np.meshgrid(rs, zs, indexing="ij")
    zp = Z_ + arm.dt - arm.h1
    c3 = (R_ ** 2 + zp ** 2 - arm.L1 ** 2 - arm.L2 ** 2) / (2 * arm.L1 * arm.L2)
    ok = np.abs(c3) <= 1.0
    s3 = np.sqrt(np.clip(1 - c3 ** 2, 0, None))
    th3 = -np.arctan2(s3, c3)
    th2 = np.arctan2(zp, R_) - np.arctan2(arm.L2 * np.sin(th3), arm.L1 + arm.L2 * np.cos(th3))
    ok &= (th2 >= arm.q_lim[1, 0]) & (th2 <= arm.q_lim[1, 1])
    ok &= (th3 >= arm.q_lim[2, 0]) & (th3 <= arm.q_lim[2, 1])
    rho = arm.L1 * np.cos(th2) + arm.L2 * np.cos(th2 + th3)
    ok &= rho > 0.15
    vol = float(np.sum(2 * np.pi * R_[ok] * dr * dz))
    return ok, rs, zs, vol


# ================================================================= SCARA
def size_scara(Rw, payload, reach_fac=1.12, stroke_fac=0.33, h1_fac=0.61):
    a_sum = reach_fac * Rw
    return dict(a1=0.5 * a_sum, a2=0.5 * a_sum, h1=h1_fac * Rw,
                d3max=stroke_fac * Rw, Rw=Rw, payload=payload, reach=a_sum,
                r_min=0.35 * Rw, util=Rw / a_sum)


def make_scara(d):
    m_tool = 0.10 * d["payload"] + 4.0
    return SCARA(d["a1"], d["a2"], d["h1"], d["d3max"],
                 masses=(link_mass(d["a1"], 0.20, 0.18, 0.008)[0] + 150.0,
                         link_mass(d["a2"], 0.16, 0.15, 0.006)[0] + 60.0,
                         55.0, d["payload"] + m_tool))


def ws_scara(arm, dxy=0.01):
    xs = np.arange(-(arm.a1 + arm.a2) * 1.02, (arm.a1 + arm.a2) * 1.02, dxy)
    X, Y = np.meshgrid(xs, xs, indexing="ij")
    r = np.hypot(X, Y)
    c2 = (r ** 2 - arm.a1 ** 2 - arm.a2 ** 2) / (2 * arm.a1 * arm.a2)
    ok = np.abs(c2) <= 1.0
    s2 = np.sqrt(np.clip(1 - c2 ** 2, 0, None))
    th2 = np.arctan2(s2, c2)
    ok &= (th2 >= arm.q_lim[1, 0]) & (th2 <= arm.q_lim[1, 1])
    area = float(ok.sum() * dxy * dxy)
    return ok, xs, area


# ================================================================= Delta
def delta_polar_ws(dl, nz=60, nphi=48, nrho=60, zspan=(-0.45, 0.10)):
    """极坐标工作空间: mask[iz, iphi, irho]"""
    zs = np.linspace(dl.h0 + zspan[0], dl.h0 + zspan[1], nz)
    phs = np.linspace(0, 2 * np.pi / 3, nphi)
    rhos = np.linspace(0.0, dl.Rb + dl.Lu + dl.Ll, nrho)
    mask = np.zeros((nz, nphi, nrho), bool)
    for iz, z in enumerate(zs):
        for ip, ph in enumerate(phs):
            X = rhos * np.cos(ph)
            Y = rhos * np.sin(ph)
            ok = np.ones(rhos.shape, bool)
            for i in range(3):
                ur = np.array([np.cos(dl.phi[i]), np.sin(dl.phi[i])])
                vt = np.array([-np.sin(dl.phi[i]), np.cos(dl.phi[i])])
                a = X * ur[0] + Y * ur[1] + dl.rp - dl.Rb
                vv = X * vt[0] + Y * vt[1]
                A = z
                B = -a
                C = -(a ** 2 + vv ** 2 + z ** 2 + dl.Lu ** 2 - dl.Ll ** 2) / (2 * dl.Lu)
                rho = np.hypot(A, B)
                valid = (rho > 1e-12) & (np.abs(C) <= rho)
                s1 = np.arcsin(np.clip(np.where(rho > 1e-12, C / np.maximum(rho, 1e-12), 2), -1, 1))
                th = np.pi - s1 - np.arctan2(B, A)
                th = (th + np.pi) % (2 * np.pi) - np.pi      # 关节角归一化
                ok &= valid & (th >= 0) & (th <= np.pi / 2)
            mask[iz, ip, ok] = True
            # 只保留从轴向外的连续可达区
            idx = np.where(ok)[0]
            if len(idx) and idx[0] > 0:
                ok[:idx[0]] = False
            mask[iz, ip, :] = ok
    return mask, rhos, phs, zs


def delta_polar_volume(mask, rhos, phs, zs):
    dphi = phs[1] - phs[0]
    drho = rhos[1] - rhos[0]
    dz = zs[1] - zs[0]
    vol = 0.0
    for iz in range(mask.shape[0]):
        for ip in range(mask.shape[1]):
            m = mask[iz, ip]
            vol += m.sum() * drho * (3 * dphi) * dz * rhos[m].sum() / max(m.sum(), 1)
    return vol


def make_delta(Rb, rp, Lu, Ll, scale_mass=1.0, payload=0.0):
    ref = DELTA(0.35, 0.12, 0.55, 1.10)
    mu, mf, mpl, mload = ref.mu, ref.mf, ref.mpl, ref.mload
    dl = DELTA(Rb, rp, Lu, Ll,
               masses=(mu * scale_mass, mf * scale_mass, mpl * scale_mass,
                       payload if payload > 0 else mload * scale_mass))
    return dl


# ================================================================= 指标
def sample_poses(arm, n=400, rng=None, rmin=None, rmax=None, zlo=None, zhi=None):
    rng = rng or np.random.default_rng(1)
    qs = []
    guard = 0
    while len(qs) < n and guard < 200 * n:
        guard += 1
        if arm.name == "Delta":
            P = np.array([rng.uniform(-rmax, rmax), rng.uniform(-rmax, rmax),
                          rng.uniform(zlo, zhi)])
            if np.hypot(P[0], P[1]) > rmax:
                continue
            q = arm.ik(P)
            if q is None or not arm.q_in_limits(q):
                continue
        else:
            q = np.array([rng.uniform(-np.pi, np.pi),
                          rng.uniform(*arm.q_lim[1]),
                          rng.uniform(*arm.q_lim[2]),
                          rng.uniform(-np.pi, np.pi)])
            if arm.name == "SCARA":
                q[2] = rng.uniform(*arm.q_lim[2])
            p, _ = arm.fk(q)
            r = np.hypot(p[0], p[1])
            if rmin is not None and not (rmin <= r <= rmax):
                continue
            if zlo is not None and not (zlo <= p[2] <= zhi):
                continue
        qs.append(q)
    return np.array(qs)


def metrics(arm, qs, F_load, acc=0.3e-3):
    w, cond, smax, smin, stat, kreq = [], [], [], [], [], []
    for q in qs:
        Jp = arm.jac(q)[:3, :3]
        w.append(np.sqrt(max(np.linalg.det(Jp @ Jp.T), 0)))
        s = np.linalg.svd(Jp, compute_uv=False)
        smax.append(s[0]); smin.append(s[-1])
        cond.append(s[0] / max(s[-1], 1e-12))
        stat.append(np.linalg.norm(Jp.T @ F_load))
        kreq.append(np.linalg.norm(Jp @ Jp.T @ F_load) / acc)
    w, cond = np.array(w), np.array(cond)
    return dict(w_min=float(w.min()), w_med=float(np.median(w)), w_max=float(w.max()),
                cond_min=float(cond.min()), cond_med=float(np.median(cond)),
                cond_max=float(cond.max()), smax=float(np.max(smax)),
                smin=float(np.min(smin)), stat_max=float(np.max(stat)),
                kreq=float(np.max(kreq)))


def torque_cases(arm, qs):
    """三种工况: 静态保持 / 启动加速 / 高速运行"""
    qdd = np.array([ALPHA, ALPHA, ALPHA, ALPHA * 0.6])
    qdl = arm.vel_lim * 0.75
    tp_static, tp_acc, tp_vel = None, None, None
    for q in qs:
        g = arm.gravity(q)
        a = arm.mass_matrix(q) @ qdd + g
        c = arm.coriolis(q, qdl) + g
        tp_static = np.abs(g) if tp_static is None else np.maximum(tp_static, np.abs(g))
        tp_acc = np.abs(a) if tp_acc is None else np.maximum(tp_acc, np.abs(a))
        tp_vel = np.abs(c) if tp_vel is None else np.maximum(tp_vel, np.abs(c))
    return (list(map(float, tp_static)), list(map(float, tp_acc)),
            list(map(float, tp_vel)))


def ptp_time(arm, q0, q1):
    """五次多项式同步 PTP: 峰值速度 1.875Δq/T, 峰值加速度 5.7735Δq/T^2"""
    dq = np.abs(np.asarray(q1, float) - np.asarray(q0, float))
    vmax = arm.vel_lim
    amax = np.array([ALPHA] * 4)
    Tv = 1.875 * dq / vmax
    Ta = np.sqrt(5.7735 * dq / amax)
    return float(max(np.max(Tv), np.max(Ta)))


# ================================================================= main
def main():
    Rw, mp = BASE["R"], BASE["payload"]
    m_tool = 0.10 * mp + 4.0
    F_load = np.array([0, 0, -G * (mp + m_tool)])
    res = dict(groups=GROUPS, base=BASE, acc=ACC, alpha_max_deg=130.0,
               payload_total=mp + m_tool, F_load=float(np.linalg.norm(F_load)))

    # ---------------- RRRR ----------------
    d = size_rrrr(Rw, mp)
    arm = make_rrrr(d)
    mask, rs, zs, vol = ws_rrrr(arm)
    R_, Z_ = np.meshgrid(rs, zs, indexing="ij")
    in_env = (R_ >= d["r_min"]) & (R_ <= Rw) & (Z_ >= d["z_lo"]) & (Z_ <= d["z_hi"])
    cov = float(np.sum(mask & in_env)) / max(np.sum(in_env), 1)
    qs = sample_poses(arm, 400, np.random.default_rng(3), d["r_min"], Rw, d["z_lo"], d["z_hi"])
    met = metrics(arm, qs, F_load, ACC * 1e-3)
    t_st, t_ac, t_vl = torque_cases(arm, qs)
    q_home = np.array([0.0, np.deg2rad(50), np.deg2rad(-80), 0.0])
    q_pick = arm.ik(np.array([Rw * 0.62, 0.0, 0.15]), 0.0)
    q_put = arm.ik(np.array([-Rw * 0.50, Rw * 0.62, 0.90]), np.pi / 2)
    T_ptp = ptp_time(arm, q_pick, q_put)
    res["rrrr"] = dict(
        dims=dict(h1=d["h1"], L1=d["L1"], L2=d["L2"], dt=d["dt"], reach=d["reach"],
                  d_max=d["d_max"], d_min=d["d_min"], util=d["util"],
                  r_min=d["r_min"], z_lo=d["z_lo"], z_hi=d["z_hi"], Rw=Rw,
                  th2_req=d["th2_req"], th3_req=d["th3_req"],
                  th3_fold_lim=d["th3_fold_lim"],
                  J1=170.0, J2=[arm.J2[0], arm.J2[1]], J3=[arm.J3[0], arm.J3[1]], J4=180.0),
        ws=dict(volume=vol, volume_env=float(app_env_vol(d)), coverage=cov,
                r_max=float((rs[:, None] * mask).max()),
                z_max=float((zs[None, :] * mask).max())),
        metrics=met,
        torque=dict(static=t_st, accel=t_ac, vel=t_vl),
        mass=float(arm.m1 + arm.m2 + arm.m3 + arm.m4),
        time_ptp=T_ptp,
        home=list(map(float, arm.fk(q_home)[0])),
        q_home=list(map(float, q_home)),
        q_pick=list(map(float, q_pick)), q_put=list(map(float, q_put)))
    np.savez(os.path.join(OUT, "ws_rrrr.npz"), mask=mask, rs=rs, zs=zs,
             L1=arm.L1, L2=arm.L2, h1=arm.h1, dt=arm.dt)
    print("RRRR:", round(vol, 2), "cov", round(cov, 3), met["cond_max"], t_ac)

    # ---------------- SCARA ----------------
    dsc = size_scara(Rw, mp)
    sc = make_scara(dsc)
    ok2, xs2, area = ws_scara(sc)
    qs = sample_poses(sc, 400, np.random.default_rng(5), dsc["r_min"], Rw,
                      dsc["h1"] - dsc["d3max"], dsc["h1"])
    met = metrics(sc, qs, F_load, ACC * 1e-3)
    t_st, t_ac, t_vl = torque_cases(sc, qs)
    q_home = np.array([0.0, np.deg2rad(60), 0.30, 0.0])
    q_pick = sc.ik(np.array([Rw * 0.62, 0.0, 0.50]), 0.0)
    q_put = sc.ik(np.array([-Rw * 0.50, Rw * 0.62, 1.05]), np.pi / 2)
    T_ptp = ptp_time(sc, q_pick, q_put)
    res["scara"] = dict(
        dims=dict(a1=dsc["a1"], a2=dsc["a2"], h1=dsc["h1"], stroke=dsc["d3max"],
                  reach=dsc["reach"], Rw=Rw, util=dsc["util"], r_min=dsc["r_min"],
                  z_lo=dsc["h1"] - dsc["d3max"], z_hi=dsc["h1"],
                  J1=170.0, J2=[0.0, 145.0], J3=[0.0, dsc["d3max"]], J4=180.0),
        ws=dict(volume=area * dsc["d3max"], area=area,
                volume_env=float(app_env_vol(dsc)), coverage=1.0),
        metrics=met, torque=dict(static=t_st, accel=t_ac, vel=t_vl),
        mass=float(sc.m1 + sc.m2 + sc.m3 + sc.m4), time_ptp=T_ptp,
        home=list(map(float, sc.fk(q_home)[0])),
        q_home=list(map(float, q_home)),
        q_pick=list(map(float, q_pick)), q_put=list(map(float, q_put)))
    np.savez(os.path.join(OUT, "ws_scara.npz"), ok=ok2, xs=xs2,
             a1=sc.a1, a2=sc.a2)
    print("SCARA:", round(area * dsc["d3max"], 2), met["cond_max"], t_ac)

    # ---------------- Delta: 参考算例 (小包络) ----------------
    dl_ref = make_delta(0.35, 0.12, 0.55, 1.10, 1.0, 5.0)
    mask3, rhos, phs, zs3 = delta_polar_ws(dl_ref, nz=60, nphi=25, nrho=60,
                                           zspan=(-0.40, 0.06))
    vol_ref = delta_polar_volume(mask3, rhos, phs, zs3)
    rho_ref = float(np.max(rhos[np.where(mask3.any(axis=0).any(axis=0))[0]]))
    qs = sample_poses(dl_ref, 300, np.random.default_rng(7), None, 0.42,
                      dl_ref.h0 - 0.30, dl_ref.h0 + 0.04)
    met_ref = metrics(dl_ref, qs, np.array([0, 0, -G * 10.0]), ACC * 1e-3)
    t_st, t_ac, t_vl = torque_cases(dl_ref, qs)
    t_ac_ref = [float(v) for v in t_ac]
    res["delta_ref"] = dict(
        dims=dict(Rb=0.35, rp=0.12, Lu=0.55, Ll=1.10, s=1.0),
        rho_max=rho_ref, volume=vol_ref, h0=dl_ref.h0,
        metrics=met_ref, torque=dict(static=t_st, accel=t_ac, vel=t_vl),
        mass=float(dl_ref.mu * 3 + dl_ref.mf * 6 + dl_ref.mpl + dl_ref.mload),
        z_range=[float(zs3[0]), float(zs3[-1])],
        payload=5.0)
    np.savez(os.path.join(OUT, "ws_delta.npz"), mask=mask3, rhos=rhos,
             phs=phs, zs=zs3)
    print("Delta ref: rho", rho_ref, "vol", round(vol_ref, 4), t_ac)

    # ---------------- Delta: 同包络 (Rw) ----------------
    s = Rw / rho_ref
    dl_big = make_delta(0.35 * s, 0.12 * s, 0.55 * s, 1.10 * s, s ** 3, mp + m_tool)
    qs = sample_poses(dl_big, 300, np.random.default_rng(9), None, Rw,
                      dl_big.h0 - 0.30 * s, dl_big.h0 + 0.04 * s)
    met_big = metrics(dl_big, qs, F_load, ACC * 1e-3)
    t_st, t_ac, t_vl = torque_cases(dl_big, qs)
    maskb, rhosb, phsb, zsb = delta_polar_ws(dl_big, nz=40, nphi=25, nrho=40,
                                             zspan=(-0.40 * s, 0.06 * s))
    vol_big = delta_polar_volume(maskb, rhosb, phsb, zsb)
    p_pick = np.array([Rw * 0.62, 0.0, dl_big.h0 - 0.10 * s])
    p_put = np.array([-Rw * 0.50, Rw * 0.62, dl_big.h0 + 0.04 * s])
    q_pk, q_pt = dl_big.ik(p_pick), dl_big.ik(p_put)
    T_big = ptp_time(dl_big, q_pk, q_pt) if (q_pk is not None and q_pt is not None) else 0.0
    res["delta_big"] = dict(
        dims=dict(Rb=0.35 * s, rp=0.12 * s, Lu=0.55 * s, Ll=1.10 * s, s=s),
        rho_max=float(rho_ref * s), volume=vol_big, h0=dl_big.h0,
        metrics=met_big, torque=dict(static=t_st, accel=t_ac, vel=t_vl),
        mass=float(dl_big.mu * 3 + dl_big.mf * 6 + dl_big.mpl + dl_big.mload),
        time_ptp=T_big,
        z_range=[float(zsb[0]), float(zsb[-1])])
    # 相似律表 (以参考算例为基准, 质量 ∝ s^3, 关节力矩 ∝ s^4)
    tac_ref = max(t_ac_ref)
    ss = [1.0, 1.5, 2.0, s]
    res["delta_scale"] = [dict(
        s=si, Rb=0.35 * si, Lu=0.55 * si, Ll=1.10 * si, rho=rho_ref * si,
        mass=float(dl_ref.mu * 3 + dl_ref.mf * 6 + dl_ref.mpl + dl_ref.mload) * si ** 3,
        torque=tac_ref * si ** 4) for si in ss]
    print("Delta big: s", round(s, 3), "vol", round(vol_big, 2), "mass",
          round(res["delta_big"]["mass"], 1), "tau", max(t_ac))

    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("saved", os.path.join(OUT, "results.json"))


def app_env_vol(d):
    """任务包络体积"""
    R, rmin = d["Rw"], d["r_min"]
    if d.get("d3max"):
        h = d["d3max"]
    else:
        h = d["z_hi"] - d["z_lo"]
    return float(np.pi * (R ** 2 - rmin ** 2) * h)


if __name__ == "__main__":
    main()
