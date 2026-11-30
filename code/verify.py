# -*- coding: utf-8 -*-
"""
verify.py -- 数值验证: 正逆解互逆性、雅可比、动力学一致性、能量守恒
输出 ../out/verify.json
"""
import json
import os
import numpy as np

from robotmath import RRRR, SCARA, DELTA, G, link_mass

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out")
os.makedirs(OUT, exist_ok=True)

# 与 study.py 相同的基准尺寸
H1, L1, L2, DT = 0.90, 1.1552928937719649, 1.1552928937719649, 0.198
A1 = A2 = 1.008
SC_H1, SC_STROKE = 1.098, 0.594
RB, RP, LU, LL = 0.35, 0.12, 0.55, 1.10


def make_rrrr():
    arm = RRRR(H1, L1, L2, DT,
               masses=(180.0, link_mass(L1, 0.24, 0.20, 0.008)[0] + 14.0,
                       link_mass(L2, 0.20, 0.17, 0.007)[0] + 22.0, 45.8))
    arm.q_lim = np.deg2rad([[-170, 170], [10, 125], [-155, 0], [-180, 180]])
    return arm


def make_scara():
    return SCARA(A1, A2, SC_H1, SC_STROKE,
                 masses=(link_mass(A1, 0.20, 0.18, 0.008)[0] + 150.0,
                         link_mass(A2, 0.16, 0.15, 0.006)[0] + 60.0, 55.0, 45.8))


def make_delta():
    return DELTA(RB, RP, LU, LL)


def test_roundtrip(arm, n=3000, seed=1):
    rng = np.random.default_rng(seed)
    err_p, err_q, cnt = 0.0, 0.0, 0
    for _ in range(n * 3):
        if cnt >= n:
            break
        if arm.name == "Delta":
            P = np.array([rng.uniform(-0.42, 0.42), rng.uniform(-0.42, 0.42),
                          arm.h0 + rng.uniform(-0.30, 0.02)])
            if np.hypot(P[0], P[1]) > 0.42:
                continue
            q = arm.ik(P, rng.uniform(-np.pi, np.pi))
            if q is None or not arm.q_in_limits(q):
                continue
            P2, psi2 = arm.fk(q)
            err_p = max(err_p, np.linalg.norm(P2 - P))
        else:
            q = np.array([rng.uniform(-np.pi, np.pi),
                          rng.uniform(*arm.q_lim[1]),
                          rng.uniform(*arm.q_lim[2]),
                          rng.uniform(-np.pi, np.pi)])
            if arm.name == "SCARA":
                q[2] = rng.uniform(0, SC_STROKE)
                q[1] = rng.uniform(0.0, arm.q_lim[1, 1])
            p, psi = arm.fk(q)
            if arm.name == "RRRR":
                rho = L1 * np.cos(q[1]) + L2 * np.cos(q[1] + q[2])
                if rho < 0.3:
                    continue
            q2 = arm.ik(p, psi, 0)
            if q2 is None or not arm.q_in_limits(q2):
                continue
            p2, psi2 = arm.fk(q2)
            err_p = max(err_p, np.linalg.norm(p2 - p))
            err_q = max(err_q, float(np.max(np.abs((q2 - q + np.pi) % (2 * np.pi) - np.pi))))
        cnt += 1
    return dict(n=cnt, err_pos=err_p, err_q=err_q)


def test_jac(arm, n=500, seed=2):
    rng = np.random.default_rng(seed)
    e = 0.0
    cnt = 0
    for _ in range(n * 3):
        if cnt >= n:
            break
        if arm.name == "Delta":
            P = np.array([rng.uniform(-0.40, 0.40), rng.uniform(-0.40, 0.40),
                          arm.h0 + rng.uniform(-0.28, 0.0)])
            if np.hypot(P[0], P[1]) > 0.40:
                continue
            q = arm.ik(P)
            if q is None:
                continue
        else:
            q = np.array([rng.uniform(-np.pi, np.pi),
                          rng.uniform(*arm.q_lim[1]),
                          rng.uniform(*arm.q_lim[2]),
                          rng.uniform(-np.pi, np.pi)])
            if arm.name == "SCARA":
                q[2] = rng.uniform(0, SC_STROKE)
        Ja = arm.jac(q)
        Jn = arm.jac_num(q)
        e = max(e, float(np.max(np.abs(Ja - Jn)) / max(np.max(np.abs(Jn)), 1e-9)))
        cnt += 1
    return dict(n=cnt, err_rel=e)


def test_det(arm, n=400, seed=3):
    """解析行列式 vs 数值行列式"""
    rng = np.random.default_rng(seed)
    e = 0.0
    cnt = 0
    for _ in range(n * 3):
        if cnt >= n:
            break
        if arm.name == "Delta":
            continue
        q = np.array([rng.uniform(-np.pi, np.pi),
                      rng.uniform(*arm.q_lim[1]),
                      rng.uniform(*arm.q_lim[2]),
                      rng.uniform(-np.pi, np.pi)])
        if arm.name == "SCARA":
            q[2] = rng.uniform(0, SC_STROKE)
        d1 = arm.det_jac(q)
        d2 = np.linalg.det(arm.jac(q))
        e = max(e, abs(d1 - d2) / max(abs(d2), 1e-9))
        cnt += 1
    return dict(n=cnt, err_rel=e)


def test_statics(factory, m=20.0, n=60):
    """末端点质量: 重力矩 vs J_c^T F (静力对偶校核)"""
    arm = factory()
    arm.set_masses(0.0, 0.0, 0.0, m)
    rng = np.random.default_rng(4)
    e = 0.0
    cnt = 0
    for _ in range(n * 3):
        if cnt >= n:
            break
        if arm.name == "Delta":
            P = np.array([rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35),
                          arm.h0 + rng.uniform(-0.25, -0.02)])
            if np.hypot(P[0], P[1]) > 0.35:
                continue
            q = arm.ik(P)
            if q is None:
                continue
        else:
            q = np.array([rng.uniform(-np.pi, np.pi),
                          rng.uniform(*arm.q_lim[1]),
                          rng.uniform(*arm.q_lim[2]),
                          rng.uniform(-np.pi, np.pi)])
            if arm.name == "SCARA":
                q[2] = rng.uniform(0, SC_STROKE)
        pc = arm.link_states(q)[-1]["pc"]
        Jc = np.zeros((3, 4))
        h = 1e-6
        for k in range(4):
            dq = np.zeros(4)
            dq[k] = h
            Jc[:, k] = (arm.link_states(q + dq)[-1]["pc"]
                        - arm.link_states(q - dq)[-1]["pc"]) / (2 * h)
        t1 = arm.gravity(q)
        t2 = -Jc.T @ np.array([0, 0, -m * G])   # 保持重力所需的关节力矩
        e = max(e, float(np.max(np.abs(t1 - t2))) / (m * G * 0.5))
        cnt += 1
    return dict(n=cnt, err_rel=e)


def test_skew(arm, n=8, seed=5):
    """N = dM/dt - 2C 的反对称性"""
    rng = np.random.default_rng(seed)
    e = 0.0
    for _ in range(n):
        if arm.name == "Delta":
            P = np.array([rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3),
                          arm.h0 + rng.uniform(-0.2, -0.05)])
            q = arm.ik(P)
            if q is None:
                continue
        else:
            q = np.array([rng.uniform(-np.pi, np.pi),
                          rng.uniform(*arm.q_lim[1]),
                          rng.uniform(*arm.q_lim[2]),
                          rng.uniform(-np.pi, np.pi)])
            if arm.name == "SCARA":
                q[2] = rng.uniform(0, SC_STROKE)
        qd = rng.uniform(-1, 1, 4)
        dM = arm.dM(q)
        Mdot = sum(dM[:, :, k] * qd[k] for k in range(4))
        Cm = np.zeros((4, 4))
        for j in range(4):
            for k in range(4):
                for i2 in range(4):
                    gamma = 0.5 * (dM[i2, j, k] + dM[i2, k, j] - dM[j, k, i2])
                    Cm[i2, j] += gamma * qd[k]
        N = Mdot - 2 * Cm
        e = max(e, float(np.max(np.abs(N + N.T))) / max(np.max(np.abs(Mdot)), 1e-9))
    return dict(err_rel=e)


def energy_test(arm, T=0.6, dt=1e-3, seed=6):
    """无外力矩条件下的能量守恒 (RK4)"""
    rng = np.random.default_rng(seed)
    if arm.name == "Delta":
        P = np.array([0.10, -0.05, arm.h0 - 0.10])
        q = arm.ik(P)
        if q is None:
            q = np.array([np.deg2rad(55)] * 3 + [0.0])
        qd = 0.02 * rng.uniform(-1, 1, 4)
    else:
        q = np.array([0.3, np.deg2rad(60), np.deg2rad(-70), 0.2])
        qd = 0.15 * rng.uniform(-1, 1, 4)

    def f(qv, qdv):
        M = arm.mass_matrix(qv)
        rhs = -arm.coriolis(qv, qdv) - arm.gravity(qv)
        return np.linalg.solve(M, rhs)

    def energy(qv, qdv):
        return 0.5 * qdv @ arm.mass_matrix(qv) @ qdv + arm.potential(qv)

    E0 = energy(q, qd)
    n = int(T / dt)
    for _ in range(n):
        k1q, k1v = qd, f(q, qd)
        k2q, k2v = qd + 0.5 * dt * k1v, f(q + 0.5 * dt * k1q, qd + 0.5 * dt * k1v)
        k3q, k3v = qd + 0.5 * dt * k2v, f(q + 0.5 * dt * k2q, qd + 0.5 * dt * k2v)
        k4q, k4v = qd + dt * k3v, f(q + dt * k3q, qd + dt * k3v)
        q = q + dt / 6 * (k1q + 2 * k2q + 2 * k3q + k4q)
        qd = qd + dt / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
    E1 = energy(q, qd)
    return dict(T=T, dt=dt, steps=n, drift_rel=float(abs(E1 - E0) / abs(E0)))


def main():
    out = {}
    for name, factory in (("RRRR", make_rrrr), ("SCARA", make_scara),
                          ("Delta", make_delta)):
        arm = factory()
        r = dict(roundtrip=test_roundtrip(arm), jac=test_jac(arm))
        if name != "Delta":
            r["det"] = test_det(arm)
        r["statics"] = test_statics(factory)
        r["skew"] = test_skew(arm)
        if name == "Delta":
            r["energy"] = energy_test(arm, T=0.10, dt=1e-4)
        else:
            r["energy"] = energy_test(arm, T=0.6, dt=1e-3)
        # 质量矩阵正定性
        M = arm.mass_matrix(np.array([0.3, np.deg2rad(60), np.deg2rad(-70), 0.2])
                            if name != "Delta" else np.array([np.deg2rad(55)] * 3 + [0.0]))
        r["M_eig"] = list(map(float, np.linalg.eigvalsh(M)))
        out[name] = r
        print(name, {k: {kk: (round(vv, 12) if isinstance(vv, float) else vv)
                         for kk, vv in v.items()} for k, v in r.items()
                     if k in ("roundtrip", "jac", "det", "energy")})
    with open(os.path.join(OUT, "verify.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved verify.json")


if __name__ == "__main__":
    main()
