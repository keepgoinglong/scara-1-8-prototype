# -*- coding: utf-8 -*-
"""
proto16.py -- 1/6 缩比 SCARA 样机: 尺寸链、惯量、力矩计算与电机/电控选型
输出: ../out/proto16.json
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out")
os.makedirs(OUT, exist_ok=True)

G = 9.80665
# ------------------------------------------------------------------ 相似准则
K = 1.0 / 6.0                       # 缩比系数
R_FULL = 1.80                       # 原型工作半径 m
R = R_FULL * K                      # 样机工作半径 0.30 m
L1 = 0.330 * K * 5                  # 按指导书 1:10 版 L1=110 ×1.5
L2 = 0.270 * K * 5                  # L2=90 ×1.5
# 上式等价于 L1=165, L2=135 mm
L1, L2 = 0.165, 0.135
R = 0.300
Z_STROKE = 0.075
P_LEAD = 0.002                       # T8×2 导程 m
ETA_SCREW = 0.40                     # 梯形丝杆效率
ETA_BELT = 0.90
I_BELT = 3.0                         # 20T→60T

# ------------------------------------------------------------------ 质量模型
M_PARTS = dict(
    tower=0.15, arm1=0.085, arm2=0.060, lift_head=0.120,
    plate_lo=0.050, plate_up=0.050, hardware=0.200, pen_holder=0.030,
)
M_MOTOR17 = 0.250                    # 42BYGH40
M_MOTOR_SERVO = 0.055                # MG996R
M_PAYLOAD = 0.250                    # 演示负载(1/6 折算 38/216≈0.18, 取 0.25)
M_GRIP = 0.060

# ------------------------------------------------------------------ 转动惯量 (mm→m)
def point_inertia(m, r):
    return m * r ** 2


def rod_inertia(m, L, r_c=0.0, I_own=None):
    return m * L ** 2 / 12 + m * r_c ** 2


# 绕 J1 (最不利: 臂全展, 均布在 +x 方向)
comp_j1 = [
    ("塔座(回转体)", M_PARTS["tower"], 0.0, M_PARTS["tower"] * (0.09 ** 2 + 0.09 ** 2) / 12),
    ("臂1", M_PARTS["arm1"], L1 / 2, M_PARTS["arm1"] * L1 ** 2 / 12),
    ("M2 电机", M_MOTOR17, L1, 0.0),
    ("臂2", M_PARTS["arm2"], L1 + L2 / 2, M_PARTS["arm2"] * L2 ** 2 / 12),
    ("M4 电机", M_MOTOR17, L1 + L2, 0.0),
    ("腕部+笔夹", M_PARTS["pen_holder"], L1 + L2, 0.0),
    ("末端负载", M_PAYLOAD + M_GRIP, L1 + L2, 0.0),
]
I1 = sum(point_inertia(m, r) + Io for _, m, r, Io in comp_j1)

comp_j2 = [
    ("臂2", M_PARTS["arm2"], L2 / 2, M_PARTS["arm2"] * L2 ** 2 / 12),
    ("M4 电机", M_MOTOR17, L2, 0.0),
    ("腕部+笔夹", M_PARTS["pen_holder"], L2, 0.0),
    ("末端负载", M_PAYLOAD + M_GRIP, L2, 0.0),
]
I2 = sum(point_inertia(m, r) + Io for _, m, r, Io in comp_j2)

I4 = (M_PAYLOAD + M_GRIP) * 0.025 ** 2 + M_PARTS["pen_holder"] * 0.02 ** 2

m_lift = (M_PARTS["tower"] + M_PARTS["arm1"] + M_PARTS["arm2"] + M_PARTS["lift_head"]
          + 3 * M_MOTOR17 + M_PARTS["hardware"] + M_PARTS["pen_holder"]
          + M_PAYLOAD + M_GRIP)
m_rot = (M_PARTS["tower"] + M_PARTS["arm1"] + M_PARTS["arm2"] + 2 * M_MOTOR17
         + M_PARTS["pen_holder"] + M_PAYLOAD + M_GRIP + 0.5 * M_PARTS["hardware"])

# ------------------------------------------------------------------ 运动参数
A_J = np.deg2rad(300.0)      # 关节角加速度 rad/s^2
W_J = np.deg2rad(180.0)      # 关节角速度 rad/s
V_Z = 0.020                  # m/s
A_Z = 0.300                  # m/s^2
T_FRIC1 = 0.035              # 关节摩擦估算 N·m
T_FRIC2 = 0.020
K_SAFE = 1.5

T1_dyn = I1 * A_J
T2_dyn = I2 * A_J
T1_req = (T1_dyn + T_FRIC1) * K_SAFE
T2_req = (T2_dyn + T_FRIC2) * K_SAFE
# J1 需在负载惯性之外再叠加: 加速时臂系自身惯量, 已在 I1 内
F_z = m_lift * G
T3_req = (F_z * P_LEAD / (2 * np.pi * ETA_SCREW) + m_lift * A_Z * P_LEAD / (2 * np.pi * ETA_SCREW)
          ) * K_SAFE
T4_req = (I4 * np.deg2rad(600.0) + 0.010) * K_SAFE

# ------------------------------------------------------------------ 电机库
MOTORS = [
    dict(model="42BYGH40", kind="步进", T0=0.40, I_ph=1.7, m=0.250, price=22.0,
         n_max=900, note="NEMA17 40mm, 1.8°, 两相四线"),
    dict(model="42BYGH48", kind="步进", T0=0.55, I_ph=1.8, m=0.350, price=27.0,
         n_max=900, note="NEMA17 48mm 加强型"),
    dict(model="57BYGH56", kind="步进", T0=1.20, I_ph=2.8, m=0.700, price=38.0,
         n_max=800, note="NEMA23 56mm"),
    dict(model="35BYGH", kind="步进", T0=0.15, I_ph=0.75, m=0.120, price=18.0,
         n_max=900, note="NEMA14 35mm"),
]
# 步进电机矩频特性(24V 供电, 1/16 细分)经验衰减
SPEED_TAB = [(0, 1.00), (60, 0.95), (100, 0.90), (150, 0.82), (200, 0.75),
             (300, 0.60), (400, 0.48), (500, 0.38), (700, 0.24), (900, 0.12)]


def derate(n_rpm):
    xs = [a for a, _ in SPEED_TAB]
    ys = [b for _, b in SPEED_TAB]
    return float(np.interp(n_rpm, xs, ys))


def pick_motor(T_req_joint, i, n_joint_rpm, eta=ETA_BELT):
    T_need = T_req_joint / (i * eta)
    n_motor = n_joint_rpm * i
    rows = []
    for mm in MOTORS:
        T_avail = mm["T0"] * derate(n_motor)
        rows.append(dict(model=mm["model"], T0=mm["T0"], derate=float(derate(n_motor)),
                         T_avail=float(T_avail), margin=float(T_avail / T_need),
                         ok=bool(T_avail / T_need >= 1.5), price=mm["price"],
                         I_ph=mm["I_ph"], mass=mm["m"], note=mm["note"]))
    return dict(T_need=T_need, n_motor=n_motor, cand=rows)


n_joint_rpm = W_J / (2 * np.pi) * 60      # 17.2 rpm
sel1 = pick_motor(T1_req, I_BELT, n_joint_rpm)
sel2 = pick_motor(T2_req, I_BELT, n_joint_rpm)
n_z_motor = V_Z / P_LEAD * 60            # 600 rpm
sel3 = pick_motor(T3_req, 1.0, n_z_motor, eta=1.0)

# ------------------------------------------------------------------ 分辨率
STEPS_REV = 200               # 1.8°
MICRO = 16
res_j1 = 360.0 / (STEPS_REV * MICRO * I_BELT)      # deg/step
res_j2 = res_j1
res_z = P_LEAD * 1000.0 / (STEPS_REV * MICRO)      # mm/step
res_j4 = 360.0 / (STEPS_REV * MICRO)               # deg/step (直驱)
lin_j1 = np.deg2rad(res_j1) * R * 1000             # mm/step at R
lin_j2 = np.deg2rad(res_j2) * L2 * 1000

# ------------------------------------------------------------------ BOM
BOM = [
    # (名称, 型号/规格, 数量, 单价, 渠道, 备注)
    ("步进电机", "42BYGH40 1.7A 0.40N·m NEMA17", 3, 22.0, "嘉立创FA 电机驱动/步进电机", "J1/J2/Z"),
    ("步进电机", "42BYGH40 1.7A 0.40N·m NEMA17", 1, 22.0, "嘉立创FA 电机驱动/步进电机", "J4 腕转(附件)"),
    ("步进驱动模块", "TMC2209 V3.0 (带散热片)", 4, 9.0, "立创商城/嘉立创FA 电机驱动芯片", "1/16 细分, 静音"),
    ("主控板", "STM32F103C8T6 最小系统板", 1, 12.0, "立创商城", "72MHz, TIM2 四通道"),
    ("下载调试器", "ST-Link V2 (SWD)", 1, 9.0, "立创商城", "SWD 四线"),
    ("电源适配器", "24V 5A 120W  DC5.5×2.1", 1, 32.0, "嘉立创FA 伺服步进专用电源", "四轴并联供电"),
    ("降压模块", "LM2596 可调 24V→5V 3A", 1, 3.0, "立创商城", "主控+舵机供电"),
    ("舵机", "MG996R 金属齿 10kg·cm", 1, 32.0, "嘉立创FA 机器人相关", "夹爪开合"),
    ("舵机", "SG90 9g 1.6kg·cm", 1, 8.0, "嘉立创FA 机器人相关", "备件/轻型夹爪"),
    ("限位开关", "KW11 微动开关 3 脚", 4, 1.0, "嘉立创FA 传感器", "J1 原点、Z 上下、J2 限位"),
    ("联轴器", "5×8 弹性联轴器 D19L25", 1, 5.0, "嘉立创FA 联轴器", "M3-丝杆"),
    ("同步带轮", "GT2 20T 5mm 孔", 4, 3.0, "嘉立创FA 同步轮", "M1/M2 主动轮"),
    ("同步带轮", "GT2 60T 8mm 孔 (金属)", 2, 8.0, "嘉立创FA 同步轮", "J1/J2 从动轮"),
    ("同步带", "GT2 环形带 200mm×6mm", 2, 4.0, "嘉立创FA 传动", "1:3 减速"),
    ("深沟球轴承", "608ZZ 8×22×7", 10, 1.2, "嘉立创FA 轴承", "J1×2/J2×2/丝杆×2+备"),
    ("直线轴承", "LM8UU 8×15×24", 4, 2.0, "嘉立创FA 直线运动", "升降头×2+备"),
    ("导向轴", "Ø8 硬轴 240mm / 80 / 70", 4, 5.0, "嘉立创FA 导向轴", "双导轴+J1+J2"),
    ("丝杆组件", "T8 导程2 梯形丝杆 L250 + 防回差铜螺母", 1, 18.0, "嘉立创FA 传动", "Z 轴"),
    ("紧固件", "M3×8/12/16/20 螺栓螺母垫片套装", 1, 15.0, "嘉立创FA 紧固零件", "含 M4"),
    ("热熔铜螺母", "M3×5×6 (50 粒)", 1, 8.0, "嘉立创FA 紧固零件", "PLA 预埋"),
    ("轴用挡圈", "Ø8 紧定式轴环", 4, 1.5, "嘉立创FA 定位零件", "J1/J2 轴向定位"),
    ("线材端子", "杜邦线/XH2.54/洞洞板/热缩管", 1, 15.0, "立创商城", "接线"),
    ("急停按钮", "22mm 蘑菇头自锁 常闭", 1, 5.0, "嘉立创FA 低压电气", "安全回路"),
    ("电源开关", "船型开关 KCD1 15A", 1, 3.0, "嘉立创FA 低压电气", "总电源"),
    ("保险管座", "5×20 保险座 + 3A 保险管", 1, 3.0, "嘉立创FA 低压电气", "过流保护"),
    ("电解电容", "1000μF/16V", 2, 1.0, "立创商城", "舵机供电缓冲"),
    ("底板", "亚克力 300×240×5", 1, 12.0, "嘉立创FA/亚克力", "或直接打印"),
    ("PLA 耗材", "超韧 PLA 1.2 kg", 1, 55.0, "嘉立创3D打印/自备", "全部打印件"),
]

if __name__ == "__main__":
    tot = sum(q * p for _, _, q, p, _, _ in BOM)
    res = dict(
        K=K, R=R, L1=L1, L2=L2, z_stroke=Z_STROKE, lead=P_LEAD,
        payload=M_PAYLOAD, m_lift=m_lift, m_rot=m_rot,
        comp_j1=comp_j1, comp_j2=comp_j2,
        I1=I1, I2=I2, I4=I4,
        T1_dyn=T1_dyn, T2_dyn=T2_dyn, T1_req=T1_req, T2_req=T2_req,
        T3_req=T3_req, T4_req=T4_req, F_z=F_z,
        sel1=sel1, sel2=sel2, sel3=sel3,
        res=dict(j1_deg=res_j1, j2_deg=res_j2, z_mm=res_z, j4_deg=res_j4,
                 j1_lin=lin_j1, j2_lin=lin_j2),
        bom=[dict(name=a, spec=b, qty=c, price=d, ch=e, note=f_) for a, b, c, d, e, f_ in BOM],
        total=tot,
    )
    with open(os.path.join(OUT, "proto16.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("L1=%.0f L2=%.0f R=%.0f mm" % (L1 * 1e3, L2 * 1e3, R * 1e3))
    print("I1=%.4f I2=%.4f I4=%.6f kg·m^2" % (I1, I2, I4))
    print("T1_req=%.3f T2_req=%.3f T3=%.3f T4=%.3f N·m" % (T1_req, T2_req, T3_req, T4_req))
    print("J1 need at motor=%.3f N·m @ %.0f rpm" % (sel1["T_need"], sel1["n_motor"]))
    for r in sel1["cand"]:
        print("   %-9s T0=%.2f derate=%.2f avail=%.3f margin=%.2f %s"
              % (r["model"], r["T0"], r["derate"], r["T_avail"], r["margin"],
                 "OK" if r["ok"] else "-"))
    print("J2 need=%.3f" % sel2["T_need"])
    for r in sel2["cand"]:
        print("   %-9s margin=%.2f %s" % (r["model"], r["margin"], "OK" if r["ok"] else "-"))
    print("Z need=%.3f @ %.0f rpm" % (sel3["T_need"], sel3["n_motor"]))
    print("m_lift=%.2f kg  m_rot=%.2f kg" % (m_lift, m_rot))
    print("resolution: J1 %.4f°/step (%.3f mm), J3 %.4f mm/step, J4 %.4f°/step"
          % (res_j1, lin_j1, res_z, res_j4))
    print("BOM total = %.0f 元" % tot)
