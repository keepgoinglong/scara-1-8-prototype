# -*- coding: utf-8 -*-
"""快速自检: 三种构型正逆解互逆性 / 雅可比 / 动力学一致性"""
import numpy as np
from robotmath import RRRR, SCARA, DELTA, wrap

np.random.seed(0)

def check(name, arm, qs):
    e_fk_ik, e_jac, e_cons = [], [], []
    for q in qs:
        if not arm.q_in_limits(q):
            continue
        p, psi = arm.fk(q)
        q2 = arm.ik(p, psi, branch=0)
        if q2 is None:
            continue
        p2, psi2 = arm.fk(q2)
        e_fk_ik.append(np.linalg.norm(p2 - p) + abs(wrap(psi2 - psi)))
        Ja = arm.jac(q)
        Jn = arm.jac_num(q)
        e_jac.append(np.max(np.abs(Ja - Jn)) / max(1.0, np.max(np.abs(Jn))))
        e_cons.append(np.linalg.norm(q2 - q) if name != "Delta" else 0.0)
    print(f"{name:6s} poses={len(e_fk_ik):4d}  |FK(IK)-FK|max={max(e_fk_ik) if e_fk_ik else -1:.3e}"
          f"  jacErr={max(e_jac) if e_jac else -1:.3e}"
          f"  |dq|max={max(e_cons) if e_cons else 0:.3e}")

# ---------------- RRRR ----------------
arm = RRRR(h1=0.90, L1=1.13, L2=1.18, dt=0.20)
qs = []
for _ in range(400):
    q = np.array([np.random.uniform(-np.pi, np.pi),
                  np.random.uniform(*arm.q_lim[1]),
                  np.random.uniform(*arm.q_lim[2]),
                  np.random.uniform(-np.pi, np.pi)])
    qs.append(q)
check("RRRR", arm, qs)
print("RRRR q_lim:", np.round(np.rad2deg(arm.q_lim), 1).tolist())
q0 = np.array([0.0, np.deg2rad(50), np.deg2rad(-80), 0.0])
print("RRRR home p=", np.round(arm.fk(q0)[0], 4), "psi=", arm.fk(q0)[1])
M = arm.mass_matrix(q0)
print("M sym err", np.max(np.abs(M - M.T)), " eig", np.round(np.linalg.eigvalsh(M), 3))
print("tau(grav)=", np.round(arm.gravity(q0), 1))

# ---------------- SCARA ----------------
sc = SCARA(a1=0.99, a2=0.99, h1=1.10, d3max=0.60)
qs = []
for _ in range(400):
    q = np.array([np.random.uniform(*sc.q_lim[0]), np.random.uniform(*sc.q_lim[1]),
                  np.random.uniform(0, 0.6), np.random.uniform(-np.pi, np.pi)])
    qs.append(q)
check("SCARA", sc, qs)
q0 = np.array([0.0, np.deg2rad(60), 0.30, 0.0])
print("SCARA home p=", np.round(sc.fk(q0)[0], 4))
M = sc.mass_matrix(q0)
print("M sym err", np.max(np.abs(M - M.T)), " eig", np.round(np.linalg.eigvalsh(M), 3))
print("tau(grav)=", np.round(sc.gravity(q0), 1))

# ---------------- Delta ----------------
dl = DELTA(Rb=0.35, rp=0.12, Lu=0.55, Ll=1.10)
print("Delta home_z=", round(dl.h0, 4))
qs = []
for _ in range(400):
    q = np.array([np.random.uniform(0.1, 1.4), np.random.uniform(0.1, 1.4),
                  np.random.uniform(0.1, 1.4), np.random.uniform(-np.pi, np.pi)])
    try:
        P, _ = dl.fk(q)
    except Exception:
        continue
    if P[2] > -0.6:
        continue
    qs.append(q)
ok = 0
e_list = []
for _ in range(2000):
    P = np.array([np.random.uniform(-0.45, 0.45), np.random.uniform(-0.45, 0.45),
                  np.random.uniform(-1.7, -1.0)])
    q = dl.ik(P, 0.0)
    if q is None or not dl.q_in_limits(q):
        continue
    P2, _ = dl.fk(q)
    e_list.append(np.linalg.norm(P2 - P))
    ok += 1
print(f"Delta IK/FK ok={ok} maxPosErr={max(e_list):.3e}")
q0 = np.array([np.deg2rad(50)] * 3 + [0.0])
print("Delta fk(home)=", np.round(dl.fk(q0)[0], 4), "constr err", dl.constr_ok(q0))
Jn = dl.jac_num(q0)
Ja = dl.jac(q0)
print("Delta jac err", np.max(np.abs(Ja - Jn)))
M = dl.mass_matrix(q0)
print("M sym", np.max(np.abs(M - M.T)), "eig", np.round(np.linalg.eigvalsh(M), 4))
print("tau(grav)=", np.round(dl.gravity(q0), 2))
