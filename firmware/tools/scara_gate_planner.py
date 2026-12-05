# -*- coding: utf-8 -*-
"""
scara_gate_planner.py
1/8 缩比 SCARA（基准 505a67b）动作队列 + 门字形(Z/XY严格分时) + 平缓水平曲线规划器

核心特性：
1. 严格门字形解耦：任意时刻只允许「纯竖直 Z」或「纯水平 XY」运动，绝不混发。
2. 水平平缓曲线（防急性扭转 + 角速度一致）：
   - 逆解自动选取与当前姿态最接近、不越限的连续分支（杜绝翻肘）；
   - 在关节空间按统一时间 T 同步缩放各轴角速度（梯形/五次多项式 S 曲线），
     彻底避开笛卡尔直线靠近内孔 R=50mm 时雅可比奇异引起的关节猛甩；
   - 生成两套输出：
     (a) 给 3D 数字孪生预演用的平滑采样曲线（含每时刻 X,Y,Z 及各轴角速度）；
     (b) 给 STM32 505a67b 固件执行的单段同步串口指令（V2/V1/V4 + M2/M1/M4，全程不停顿）。
"""

import json
import math
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple


# ================= 1. 标定与限制参数（按 505a67b，上机实测后只需改这里） =================
CAL = {
    "L1": 150.0,              # 第一臂长 mm
    "L2": 100.0,              # 第二臂长 mm
    # 换算（以 505a67b 为默认，Z 轴请以实测为准修改：800 / 1600 / 3200）
    "spd_th1": 40.0,          # J2 底座 步/° (2026-12-05 实测 14400 步/圈)
    "spd_th2": 1.1111,        # J1 肘部 步/° (400 步/圈, 1/2)
    "spd_th3": 1.1111,        # J4 腕部 步/° (400 步/圈, 1/2)
    "spmm_z":  800.0,         # J3 升降 步/mm（请按 M3 8000 实测确认）
    # 软限位（物理量）
    "lim_th1": 120.0,         # 底座 ±° (对应 ±4800 步 @40)
    "lim_th2": 119.0,         # 肘部 ±° (对应 ±133 步 @1.111)
    "lim_th3": 119.0,         # 腕部 ±° (对应 ±133 步 @1.111)
    "z_min":   0.0,
    "z_max":   170.0,
    # 平缓运动上限（确保角速度温和一致、不掉电）
    "w_max_th1": 25.0,        # 底座最大角速度 °/s
    "w_max_th2": 25.0,        # 肘部最大角速度 °/s
    "w_max_th3": 30.0,        # 腕部最大角速度 °/s
    "v_max_z":   6.5,         # Z 轴安全升降速度 mm/s（<=7 mm/s）
    "a_xy_safe": 1200,        # 水平段温和加速度 步/s^2
    "a_z_safe":  2000,        # 竖直段安全加速度 步/s^2
    "t_min_seg": 0.4,         # 单段水平移动最短时间 s（避免短距急性扭转）
}


# ================= 2. 505a67b 平面 SCARA 正逆运动学 =================
def fk_planar(th1_deg: float, th2_deg: float, th3_deg: float = 0.0) -> Tuple[float, float, float]:
    """正向运动学：θ1 带第一臂 L1，θ2 转第二臂 L2，θ3 转腕部（返回 x, y, 末端朝向 phi）"""
    a1 = math.radians(th1_deg)
    a12 = math.radians(th1_deg + th2_deg)
    x = CAL["L1"] * math.cos(a1) + CAL["L2"] * math.cos(a12)
    y = CAL["L1"] * math.sin(a1) + CAL["L2"] * math.sin(a12)
    phi = th1_deg + th2_deg + th3_deg
    return x, y, phi


def ik_planar_continuous(
    x: float,
    y: float,
    cur_th1: float,
    cur_th2: float,
    cur_th3: float = 0.0,
    keep_wrist_phi: Optional[float] = None,
) -> Tuple[float, float, float]:
    """
    逆运动学（防翻肘连续选解）：
    在弯肘/反肘双解中，筛选满足软限位且与当前关节角变化最小的解，防止急性扭转。
    """
    L1, L2 = CAL["L1"], CAL["L2"]
    r2 = x * x + y * y
    r = math.sqrt(r2)
    r_min, r_max = abs(L1 - L2) + 1e-6, L1 + L2 - 1e-6
    if r < r_min or r > r_max:
        raise ValueError(f"目标 ({x:.1f}, {y:.1f}) 超出工作半径 [{r_min:.0f}, {r_max:.0f}] mm (r={r:.1f})")

    c2 = max(-1.0, min(1.0, (r2 - L1 * L1 - L2 * L2) / (2.0 * L1 * L2)))
    base_ang = math.atan2(y, x)

    best = None
    best_cost = 1e18
    for sign in (-1.0, 1.0):
        th2_rad = sign * math.acos(c2)
        th1_rad = base_ang - math.atan2(L2 * math.sin(th2_rad), L1 + L2 * math.cos(th2_rad))
        t1 = math.degrees(th1_rad)
        t2 = math.degrees(th2_rad)
        if abs(t1) > CAL["lim_th1"] or abs(t2) > CAL["lim_th2"]:
            continue

        if keep_wrist_phi is not None:
            t3 = keep_wrist_phi - (t1 + t2)
            # 归一化到 [-180, 180]
            while t3 > 180.0:
                t3 -= 360.0
            while t3 < -180.0:
                t3 += 360.0
            if abs(t3) > CAL["lim_th3"]:
                continue
        else:
            t3 = cur_th3

        # 代价函数：优先总角位移最小，且重罚跨越 θ2=0 的翻肘行为
        flip_penalty = 500.0 if (cur_th2 * t2 < -100.0) else 0.0
        cost = abs(t1 - cur_th1) + 1.2 * abs(t2 - cur_th2) + 0.3 * abs(t3 - cur_th3) + flip_penalty
        if cost < best_cost:
            best_cost = cost
            best = (t1, t2, t3)

    if best is None:
        raise ValueError(f"目标 ({x:.1f}, {y:.1f}) 无满足软限位的逆解")
    return best


# ================= 3. 动作队列数据结构 =================
@dataclass
class QueueItem:
    """用户手动编排的高层动作节点"""
    kind: str                 # "MOVE" | "GRIP_OPEN" | "GRIP_CLOSE" | "WAIT"
    label: str = ""
    # MOVE 时填写目标（支持直接给关节角，或给 x,y,z 自动反解）
    x: Optional[float] = None
    y: Optional[float] = None
    z: Optional[float] = None
    th1: Optional[float] = None
    th2: Optional[float] = None
    th3: Optional[float] = None
    wait_ms: int = 800        # GRIP / WAIT 停留时长 ms


@dataclass
class AtomicSegment:
    """编译后的原子执行段（严格区分 Z_ONLY / XY_ONLY / GRIP / WAIT）"""
    seg_type: str             # "Z_ONLY" | "XY_ONLY" | "GRIP_OPEN" | "GRIP_CLOSE" | "WAIT"
    note: str
    duration_s: float
    start_q: Tuple[float, float, float, float]   # (th1, th2, th3, z)
    end_q: Tuple[float, float, float, float]     # (th1, th2, th3, z)
    serial_cmds: List[str]                        # 发给 STM32 的串口命令
    preview_samples: List[dict]                   # 给数字孪生画平滑曲线的采样点


# ================= 4. 平缓曲线采样与门字形编译器 =================
def quintic_s(tau: float) -> Tuple[float, float]:
    """五次多项式平滑轮廓：返回 (位置比例 s, 速度比例 ds/dtau)，起终点速度/加速度均为 0"""
    s = 10.0 * tau**3 - 15.0 * tau**4 + 6.0 * tau**5
    ds = 30.0 * tau**2 - 60.0 * tau**3 + 30.0 * tau**4
    return s, ds


def sample_smooth_segment(
    q0: Tuple[float, float, float, float],
    q1: Tuple[float, float, float, float],
    duration_s: float,
    gripper: str,
    n_pts: int = 24,
) -> List[dict]:
    """按五次多项式采样单段平滑曲线，输出给 3D 数字孪生预演与角速度校核"""
    samples = []
    for k in range(n_pts + 1):
        tau = k / n_pts
        s, ds = quintic_s(tau)
        t1 = q0[0] + (q1[0] - q0[0]) * s
        t2 = q0[1] + (q1[1] - q0[1]) * s
        t3 = q0[2] + (q1[2] - q0[2]) * s
        zz = q0[3] + (q1[3] - q0[3]) * s
        x, y, _ = fk_planar(t1, t2, t3)
        scale = ds / max(duration_s, 1e-6)
        samples.append({
            "t_rel": round(tau * duration_s, 3),
            "th1": round(t1, 2), "th2": round(t2, 2), "th3": round(t3, 2), "z": round(zz, 2),
            "x": round(x, 2), "y": round(y, 2),
            "w1_dps": round((q1[0] - q0[0]) * scale, 2),
            "w2_dps": round((q1[1] - q0[1]) * scale, 2),
            "w3_dps": round((q1[2] - q0[2]) * scale, 2),
            "vz_mms": round((q1[3] - q0[3]) * scale, 2),
            "gripper": gripper,
        })
    return samples


def build_z_segment(
    cur_q: Tuple[float, float, float, float],
    target_z: float,
    note: str,
    gripper: str,
) -> Optional[AtomicSegment]:
    dz = target_z - cur_q[3]
    steps = int(round(dz * CAL["spmm_z"]))
    if steps == 0:
        return None
    v_hz = max(50, min(int(round(CAL["v_max_z"] * CAL["spmm_z"])), 15000))
    dur = max(abs(dz) / CAL["v_max_z"], 0.15)
    end_q = (cur_q[0], cur_q[1], cur_q[2], target_z)
    cmds = [
        f"A {CAL['a_z_safe']}",
        f"V3 {v_hz}",
        f"M3 {steps}",
    ]
    return AtomicSegment(
        seg_type="Z_ONLY",
        note=note,
        duration_s=round(dur, 2),
        start_q=cur_q,
        end_q=end_q,
        serial_cmds=cmds,
        preview_samples=sample_smooth_segment(cur_q, end_q, dur, gripper, n_pts=12),
    )


def build_xy_smooth_segment(
    cur_q: Tuple[float, float, float, float],
    tgt_th1: float,
    tgt_th2: float,
    tgt_th3: float,
    note: str,
    gripper: str,
) -> Optional[AtomicSegment]:
    """
    水平段平缓同步规划：
    各水平轴按同一总时长 T 比例分配角速度，确保同起同停、角速度均匀无急性扭转。
    """
    d1 = tgt_th1 - cur_q[0]
    d2 = tgt_th2 - cur_q[1]
    d3 = tgt_th3 - cur_q[2]

    s_m2 = int(round(d1 * CAL["spd_th1"]))   # M2 = 底座 θ1
    s_m1 = int(round(d2 * CAL["spd_th2"]))   # M1 = 肘部 θ2
    s_m4 = int(round(d3 * CAL["spd_th3"]))   # M4 = 腕部 θ3
    if s_m1 == 0 and s_m2 == 0 and s_m4 == 0:
        return None

    # 计算同步总时长 T（五次多项式峰值速度系数为 1.875，保证各轴峰值角速度严格 <= w_max）
    t_req = max(
        1.875 * abs(d1) / CAL["w_max_th1"],
        1.875 * abs(d2) / CAL["w_max_th2"],
        1.875 * abs(d3) / CAL["w_max_th3"],
        CAL["t_min_seg"],
    )

    cmds = [f"A {CAL['a_xy_safe']}"]
    # 严格按电机轴号下发对应同步速度与相对步数
    if s_m2 != 0:
        v2 = max(10, min(int(round(abs(s_m2) / t_req)), 15000))
        cmds.append(f"V2 {v2}")
    if s_m1 != 0:
        v1 = max(10, min(int(round(abs(s_m1) / t_req)), 15000))
        cmds.append(f"V1 {v1}")
    if s_m4 != 0:
        v4 = max(10, min(int(round(abs(s_m4) / t_req)), 15000))
        cmds.append(f"V4 {v4}")

    if s_m2 != 0:
        cmds.append(f"M2 {s_m2}")
    if s_m1 != 0:
        cmds.append(f"M1 {s_m1}")
    if s_m4 != 0:
        cmds.append(f"M4 {s_m4}")

    end_q = (tgt_th1, tgt_th2, tgt_th3, cur_q[3])
    return AtomicSegment(
        seg_type="XY_ONLY",
        note=note,
        duration_s=round(t_req, 2),
        start_q=cur_q,
        end_q=end_q,
        serial_cmds=cmds,
        preview_samples=sample_smooth_segment(cur_q, end_q, t_req, gripper, n_pts=24),
    )


def compile_gate_plan(
    queue: List[QueueItem],
    init_q: Tuple[float, float, float, float],
    z_safe: float = 120.0,
) -> List[AtomicSegment]:
    """将用户动作队列编译为严格 Z/XY 分时的门字形原子执行段"""
    if z_safe < CAL["z_min"] or z_safe > CAL["z_max"]:
        raise ValueError(f"安全高度 z_safe={z_safe} 超出 Z 软限位")

    cur_q = init_q
    gripper = "OPEN"
    plan: List[AtomicSegment] = []

    for idx, item in enumerate(queue, 1):
        if item.kind == "GRIP_OPEN":
            gripper = "OPEN"
            plan.append(AtomicSegment("GRIP_OPEN", f"#{idx} {item.label or '夹爪松开'}",
                                      item.wait_ms / 1000.0, cur_q, cur_q, ["GO"], []))
        elif item.kind == "GRIP_CLOSE":
            gripper = "CLOSE"
            plan.append(AtomicSegment("GRIP_CLOSE", f"#{idx} {item.label or '夹爪夹紧'}",
                                      item.wait_ms / 1000.0, cur_q, cur_q, ["GC"], []))
        elif item.kind == "WAIT":
            plan.append(AtomicSegment("WAIT", f"#{idx} {item.label or '延时'}",
                                      item.wait_ms / 1000.0, cur_q, cur_q, [], []))
        elif item.kind == "MOVE":
            # 解析目标关节角（优先用直接采样的关节角，其次用 x,y 自动连续反解）
            tz = cur_q[3] if item.z is None else item.z
            if tz < CAL["z_min"] or tz > CAL["z_max"]:
                raise ValueError(f"#{idx} 目标 Z={tz} 超出范围")
            if item.th1 is not None and item.th2 is not None:
                t1, t2 = item.th1, item.th2
                t3 = cur_q[2] if item.th3 is None else item.th3
            elif item.x is not None and item.y is not None:
                t1, t2, t3 = ik_planar_continuous(item.x, item.y, cur_q[0], cur_q[1], cur_q[2])
                # 队列项显式给出的 θ3 优先（J4 腕部对齐六棱柱侧面），否则沿用连续解
                if item.th3 is not None:
                    t3 = float(item.th3)
                    if abs(t3) > CAL["lim_th3"]:
                        raise ValueError(f"#{idx} θ3={t3:.1f} 超出腕部软限位 ±{CAL['lim_th3']:.1f}")
            else:
                t1, t2, t3 = cur_q[0], cur_q[1], cur_q[2]

            xy_changed = (abs(t1 - cur_q[0]) > 0.05) or (abs(t2 - cur_q[1]) > 0.05) or (abs(t3 - cur_q[2]) > 0.05)

            if not xy_changed:
                seg_z = build_z_segment(cur_q, tz, f"#{idx} {item.label} [纯Z]", gripper)
                if seg_z:
                    plan.append(seg_z)
                    cur_q = seg_z.end_q
            else:
                # 门字形第 1 段：先纯 Z 抬升至安全高度（若当前低于 z_safe）
                z_transit = max(z_safe, cur_q[3], tz)
                if cur_q[3] < z_transit - 0.1:
                    seg_up = build_z_segment(cur_q, z_transit, f"#{idx} {item.label} [1/3 竖直抬升]", gripper)
                    if seg_up:
                        plan.append(seg_up)
                        cur_q = seg_up.end_q
                # 门字形第 2 段：纯水平平缓移动（Z 锁死不动）
                seg_xy = build_xy_smooth_segment(cur_q, t1, t2, t3, f"#{idx} {item.label} [2/3 水平平缓曲线]", gripper)
                if seg_xy:
                    plan.append(seg_xy)
                    cur_q = seg_xy.end_q
                # 门字形第 3 段：纯 Z 下降至目标高度
                if abs(tz - cur_q[3]) > 0.1:
                    seg_dn = build_z_segment(cur_q, tz, f"#{idx} {item.label} [3/3 竖直下降]", gripper)
                    if seg_dn:
                        plan.append(seg_dn)
                        cur_q = seg_dn.end_q
        else:
            raise ValueError(f"未知动作类型: {item.kind}")

    return plan


# ================= 5. 自检示例：任意起点 S -> 抓取点 A -> 放置点 B -> 回到 S =================
if __name__ == "__main__":
    init_pose = (0.0, -30.0, 0.0, 60.0)   # 上电初始位置
    demo_queue = [
        QueueItem("MOVE", label="独立起点 S", x=180.0, y=-70.0, z=90.0),
        QueueItem("GRIP_OPEN", label="预张开夹爪", wait_ms=600),
        QueueItem("MOVE", label="抓取点 A", x=170.0, y=80.0, z=25.0),
        QueueItem("GRIP_CLOSE", label="夹紧物料", wait_ms=900),
        QueueItem("MOVE", label="放置点 B", x=90.0, y=150.0, z=30.0),
        QueueItem("GRIP_OPEN", label="松开物料", wait_ms=600),
        QueueItem("MOVE", label="回到起点 S", x=180.0, y=-70.0, z=90.0),
    ]

    segments = compile_gate_plan(demo_queue, init_q=init_pose, z_safe=120.0)
    print(f"共编译出 {len(segments)} 个严格分时原子段（Z 与 XY 零重叠）：\n")
    for i, seg in enumerate(segments, 1):
        # 校核该段是否严格满足单一方向运动
        if seg.seg_type == "Z_ONLY":
            assert all(not c.startswith(("M1", "M2", "M4")) for c in seg.serial_cmds)
        elif seg.seg_type == "XY_ONLY":
            assert all(not c.startswith("M3") for c in seg.serial_cmds)
        max_w1 = max((abs(p["w1_dps"]) for p in seg.preview_samples), default=0.0)
        max_w2 = max((abs(p["w2_dps"]) for p in seg.preview_samples), default=0.0)
        print(f"[{i:02d}] {seg.seg_type:10s} | {seg.note:28s} | {seg.duration_s:4.2f}s | "
              f"峰值角速 θ1={max_w1:5.1f}°/s θ2={max_w2:5.1f}°/s | 指令: {' ; '.join(seg.serial_cmds)}")
