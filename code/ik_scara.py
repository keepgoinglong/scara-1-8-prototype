# -*- coding: utf-8 -*-
"""ik_scara.py -- 2R + Z（SCARA 3T）反解与工作空间

机构：第一臂 L1=150mm（靠丝杆侧）、第二臂 L2=100mm、Z 升降 0~210mm、T8×2 丝杆
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "figures")

L1, L2 = 150.0, 100.0
Z_MAX = 210.0
LEAD = 2.0                 # T8 导程 mm
STEPS_REV = 3200           # 1/16 细分
STEPS_MM = STEPS_REV / LEAD      # 1600 步/mm


def ik(x, y):
    """输入末端坐标(mm)，返回 (θ1, θ2) 弯肘解；不可达抛异常"""
    r2 = x * x + y * y
    r = math.sqrt(r2)
    if r > L1 + L2 + 1e-9 or r < abs(L1 - L2) - 1e-9:
        raise ValueError("超出工作空间 r=%.1f" % r)
    c2 = (r2 - L1 * L1 - L2 * L2) / (2 * L1 * L2)
    c2 = max(-1.0, min(1.0, c2))
    th2 = -math.acos(c2)                        # 弯肘（-）更符合 SCARA 姿态
    th1 = math.atan2(y, x) - math.atan2(L2 * math.sin(th2),
                                        L1 + L2 * math.cos(th2))
    return math.degrees(th1), math.degrees(th2)


def fk(t1, t2):
    a1, a2 = math.radians(t1), math.radians(t2)
    x = L1 * math.cos(a1) + L2 * math.cos(a1 + a2)
    y = L1 * math.sin(a1) + L2 * math.sin(a1 + a2)
    return x, y


if __name__ == "__main__":
    print("=" * 60)
    print("机构参数：L1=%.0f  L2=%.0f  Z=0~%.0f mm  T8×2导程%.0fmm" %
          (L1, L2, Z_MAX, LEAD))
    print("           Z 轴 %.0f 步/mm（%d 步/圈，1/16 细分）" % (STEPS_MM, STEPS_REV))
    print("工作空间：半径 %.0f ~ %.0f mm，Z 0~%.0f mm" %
          (abs(L1 - L2), L1 + L2, Z_MAX))
    print("=" * 60)

    print("\n【反解校验】目标点 -> 关节角 -> 正解回代")
    pts = [(200, 0), (150, 100), (0, 200), (-120, 80), (60, -180),
           (250, 0), (100, 100), (-50, -50)]
    for x, y in pts:
        try:
            t1, t2 = ik(x, y)
            xr, yr = fk(t1, t2)
            print("  (%6.1f,%6.1f) -> θ1=%7.2f°  θ2=%7.2f°   回代(%7.2f,%7.2f)  误差%.2e"
                  % (x, y, t1, t2, xr, yr,
                     math.hypot(x - xr, y - yr)))
        except ValueError as e:
            print("  (%6.1f,%6.1f) -> %s" % (x, y, e))

    print("\n【直角坐标点动步长换算】")
    print("  Z 轴：1 mm = %.0f 步    0.1 mm = %.0f 步" % (STEPS_MM, STEPS_MM * 0.1))
    print("  XY  ：1 mm 位移 ≈ %.1f 步/度 取决于当前姿态" % (STEPS_REV / 360))

    print("\n【轨迹示例】正方形 40×40 mm，Z 固定 100 mm")
    path = [(200, 0), (200, 40), (160, 40), (160, 0), (200, 0)]
    for i, (x, y) in enumerate(path):
        t1, t2 = ik(x, y)
        print("  P%d (%6.1f,%6.1f) θ1=%7.2f° θ2=%7.2f°  J1步=%6d J2步=%6d"
              % (i, x, y, t1, t2, round(t1 * STEPS_REV / 360),
                 round(t2 * STEPS_REV / 360)))

    # 工作空间图
    try:
        sys.path.insert(0, os.path.join(HERE, "..", "pylibs"))
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        matplotlib.rcParams.update({
            "font.sans-serif": ["Microsoft YaHei", "SimHei"],
            "axes.unicode_minus": False,
        })
        fig, ax = plt.subplots(figsize=(5.6, 5.6), dpi=200)
        th = [i * 2 * math.pi / 360 for i in range(361)]
        for R, ls, lab in ((L1 + L2, "-", "外边界 R=250"),
                           (abs(L1 - L2), "--", "内边界 R=50")):
            ax.plot([R * math.cos(t) for t in th], [R * math.sin(t) for t in th],
                    ls, lw=1.4, label=lab)
        ax.plot([0, L1], [0, 0], lw=3, color="#b45309", label="第一臂 150")
        ax.plot([0, -L2], [0, 0], lw=3, color="#0e7490", label="第二臂 100")
        ax.plot(0, 0, "o", ms=6, color="k")
        for x, y in pts:
            try:
                t1, t2 = ik(x, y)
                ax.plot(x, y, "o", ms=4, color="#c0392b")
            except ValueError:
                pass
        ax.set_aspect("equal")
        ax.grid(alpha=0.3)
        ax.set_xlabel("X / mm")
        ax.set_ylabel("Y / mm")
        ax.set_title("SCARA 工作空间（L1=150, L2=100）")
        ax.legend(fontsize=7)
        out = os.path.join(FIG, "scara_workspace.png")
        fig.savefig(out, bbox_inches="tight", facecolor="white")
        print("\n  ->", out)
    except Exception as e:
        print("  绘图跳过:", e)
