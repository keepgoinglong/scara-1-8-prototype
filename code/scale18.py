# -*- coding: utf-8 -*-
"""scale18.py -- 1/6 与 1/8 缩比样机的尺寸/惯量/力矩对比"""
import math

ETA_BELT = 0.90
I_BELT = 3.0
M_MOTOR17 = 0.250
M_GRIP = 0.060
BASE_K = 1.0 / 6.0
A_J = 5.236                      # 关节角加速度 rad/s^2（与 1/6 版一致）
T_MOTOR = 0.365                  # 电机侧可用力矩 N·m
SAFETY = 1.5

M6 = dict(tower=0.15, arm1=0.085, arm2=0.060, lift_head=0.120,
          pen_holder=0.030, payload=0.250)


def calc(K):
    lam = K * 6.0                       # 相对 1/6 的线性比例
    L1 = 0.165 * lam
    L2 = 0.135 * lam
    R = 0.300 * lam
    Z = 0.075 * lam
    m3 = lam ** 3
    parts = {k: v * m3 for k, v in M6.items()}
    payload = parts["payload"]
    pen = parts["pen_holder"]

    # J1 惯量（臂全展）
    I1 = (parts["tower"] * (0.09 * lam) ** 2 / 6
          + parts["arm1"] * L1 ** 2 / 3
          + M_MOTOR17 * L1 ** 2
          + parts["arm2"] * (L2 ** 2 / 12 + (L1 + L2 / 2) ** 2)
          + M_MOTOR17 * (L1 + L2) ** 2
          + (pen + payload + M_GRIP) * (L1 + L2) ** 2)
    # J2 惯量
    I2 = (parts["arm2"] * L2 ** 2 / 3
          + M_MOTOR17 * L2 ** 2
          + (pen + payload + M_GRIP) * L2 ** 2)

    T1 = I1 * A_J + 0.035 * lam ** 4        # 动载 + 摩擦（摩擦按 λ^4 缩放）
    T2 = I2 * A_J + 0.015 * lam ** 4
    T1_req = T1 * SAFETY
    T2_req = T2 * SAFETY
    m1 = T1_req / (I_BELT * ETA_BELT)       # 电机侧需求
    m2 = T2_req / (I_BELT * ETA_BELT)
    return dict(K=K, L1=L1 * 1000, L2=L2 * 1000, R=R * 1000, Z=Z * 1000,
                I1=I1, I2=I2, T1=T1, T2=T2, m1=m1, m2=m2,
                mg1=m1 and T_MOTOR / m1, mg2=T_MOTOR / m2,
                payload=payload * 1000)


for K in (1 / 6, 1 / 8):
    d = calc(K)
    tag = "1/6" if abs(K - 1 / 6) < 1e-9 else "1/8"
    print("=" * 62)
    print("缩比 1/%d" % round(1 / K))
    print("  尺寸  L1=%.1f  L2=%.1f  R=%.1f  Z=%.1f mm" %
          (d["L1"], d["L2"], d["R"], d["Z"]))
    print("  演示负载 %.0f g" % d["payload"])
    print("  惯量  I1=%.5f  I2=%.5f kg·m²" % (d["I1"], d["I2"]))
    print("  关节力矩 T1=%.3f  T2=%.3f N·m（含 1.5 安全系数后 %.3f / %.3f）" %
          (d["T1"], d["T2"], d["T1"] * 1.5, d["T2"] * 1.5))
    print("  电机侧需求 %.3f / %.3f N·m   可用 %.3f → 裕度 %.2f / %.2f" %
          (d["m1"], d["m2"], T_MOTOR, d["mg1"], d["mg2"]))
    print("  每度步数(J1/J2, 3200步/圈, 1:3): %.2f 步/°" % (3200 * 3 / 360))
