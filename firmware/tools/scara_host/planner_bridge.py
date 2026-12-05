# -*- coding: utf-8 -*-
"""接入 scara_gate_planner.py：门字形动作队列编译与 JSON 读写。

保持规划器的核心约束不动：Z 与 XY 严格分时、水平段单次同步下发。
上位机只做三件事：
  1) 把 config.json 的 cal 段灌进规划器 CAL（三端同口径）；
  2) 队列 dict ↔ QueueItem 转换与存盘；
  3) 把编译结果包装成可执行段列表（含显示标签与时长）。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.dirname(HERE)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import scara_gate_planner as gp  # noqa: E402  (位于 firmware/tools/)


def apply_cal(cfg):
    """把配置里的标定口径灌入规划器（原地更新 CAL 字典）。"""
    for k, v in cfg["cal"].items():
        gp.CAL[k] = v


def cal():
    return dict(gp.CAL)


# ---------------- 队列项 dict 约定 ----------------
ITEM_TEMPLATE = {
    "kind": "MOVE",       # MOVE | GRIP_OPEN | GRIP_CLOSE | WAIT
    "label": "",
    "x": None, "y": None, "z": None,
    "th1": None, "th2": None, "th3": None,
    "wait_ms": 800,
}


def make_move(label="", x=None, y=None, z=None, th1=None, th2=None, th3=None):
    d = dict(ITEM_TEMPLATE)
    d.update(kind="MOVE", label=label, x=x, y=y, z=z, th1=th1, th2=th2, th3=th3)
    return d


def make_grip(kind="GRIP_OPEN", label=None, wait_ms=800):
    return {"kind": kind, "label": label or ("夹爪展开" if kind == "GRIP_OPEN" else "夹爪收起"),
            "x": None, "y": None, "z": None, "th1": None, "th2": None, "th3": None,
            "wait_ms": int(wait_ms)}


def make_wait(label="延时", wait_ms=1000):
    return {"kind": "WAIT", "label": label, "x": None, "y": None, "z": None,
            "th1": None, "th2": None, "th3": None, "wait_ms": int(wait_ms)}


def item_to_queueitem(d):
    return gp.QueueItem(
        kind=d["kind"], label=d.get("label", ""),
        x=d.get("x"), y=d.get("y"), z=d.get("z"),
        th1=d.get("th1"), th2=d.get("th2"), th3=d.get("th3"),
        wait_ms=int(d.get("wait_ms", 800)),
    )


def compile_plan(items, init_q, z_safe):
    """items: dict 列表 -> [(QueueItem)] -> 门字形 AtomicSegment 列表。"""
    queue = [item_to_queueitem(d) for d in items]
    return gp.compile_gate_plan(queue, tuple(init_q), z_safe=float(z_safe))


# ---------------- 存盘 / 读盘 ----------------
def save_queue(path, items, init_q, z_safe):
    data = {"init_q": list(init_q), "z_safe": float(z_safe), "items": items}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_queue(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    items = [dict(ITEM_TEMPLATE, **{k: v for k, v in d.items() if k in ITEM_TEMPLATE})
             for d in data.get("items", [])]
    init_q = tuple(data.get("init_q", (0.0, 0.0, 0.0, 0.0)))
    z_safe = float(data.get("z_safe", 120.0))
    return items, init_q, z_safe


# ---------------- 执行器辅助 ----------------
def segment_axes(seg):
    """该段涉及的运动轴集合：'Z' / 'XY' / 'GRIP' / 'WAIT'。"""
    return {
        "Z_ONLY": "Z", "XY_ONLY": "XY",
        "GRIP_OPEN": "GRIP", "GRIP_CLOSE": "GRIP", "WAIT": "WAIT",
    }[seg.seg_type]


def plan_timeline(segments):
    """把编译结果展开成 (t_abs, seg_index) 序列，供 Dry-Run 播放。"""
    out = []
    t = 0.0
    for idx, seg in enumerate(segments):
        out.append((t, idx))
        t += max(0.05, float(seg.duration_s))
    return out, t


# ---------------- 折臂扫描位（固定底座 θ1=0 拍照）----------------
def scan_pose(cfg):
    """返回 (th1, th2, th3, z) 扫描位关节角。"""
    sp = cfg.get("scan_pose", {})
    return (float(sp.get("th1", 0.0)), float(sp.get("th2", -105.0)),
            float(sp.get("th3", 0.0)), float(sp.get("z", 100.0)))


def move_to_scan_items(cfg, label="前往折臂扫描位"):
    """生成「前往扫描位」队列项（门字形编译时会先抬 Z 再水平折臂）。"""
    th1, th2, th3, z = scan_pose(cfg)
    return [make_move(label=label, th1=round(th1, 1), th2=round(th2, 1),
                      th3=round(th3, 1), z=round(z, 1))]


# ---------------- 双物块自动叠放（Auto-Stack）----------------
def stack_geometry(z_pick, block_h, margin=1.5, z_safe=None):
    """叠放几何校核：z_place = z_pick + H + margin；z_safe ≥ z_pick + 2H + 20。

    返回 {"z_place": ..., "z_safe_min": ...}；z_safe 不足时抛 ValueError。
    """
    z_pick = float(z_pick)
    block_h = float(block_h)
    margin = float(margin)
    if block_h <= 0:
        raise ValueError("物块高度 H 必须 > 0")
    if margin < 0:
        raise ValueError("叠放余量 margin 不能为负")
    z_place = z_pick + block_h + margin
    z_safe_min = z_pick + 2.0 * block_h + 20.0
    if z_safe is not None and float(z_safe) < z_safe_min - 1e-9:
        raise ValueError(
            f"安全高度 z_safe={float(z_safe):.1f} mm 不足：须 ≥ z_pick + 2H + 20 "
            f"= {z_safe_min:.1f} mm（防止抬升/撤离时撞倒双层叠块）")
    return {"z_place": z_place, "z_safe_min": z_safe_min}


def select_stack_pair(targets, cfg):
    """从当前帧目标中选出 (源块, 底座块)：过滤工作空间不可达，按 X 再 Y 排序取前两个。"""
    th1, th2, th3, _z = scan_pose(cfg)
    usable = []
    for t in targets or []:
        if getattr(t, "x", None) is None or getattr(t, "y", None) is None:
            continue
        try:
            gp.ik_planar_continuous(t.x, t.y, th1, th2, th3)
        except ValueError:
            continue
        usable.append(t)
    if len(usable) < 2:
        raise ValueError(f"需要 2 个可抓取的红色目标，当前可用 {len(usable)} 个"
                         f"（检查 HSV 预设/光照/面积阈值，或标定）")
    usable.sort(key=lambda t: (t.x, t.y))
    return usable[0], usable[1]


def align_th3(target, cfg, cur_th3=0.0):
    """计算目标处的腕部对齐角：先反解抓取位姿 (θ1,θ2)，再按短边朝向定 θ3。

    返回 (th1, th2, th3, 是否在 ±lim_th3 内)。
    """
    from . import vision  # 延迟导入：纯规划/单测环境无 cv2 时也能用其它函数
    th1, th2, th3, _z = scan_pose(cfg)
    q1, q2, _q3 = gp.ik_planar_continuous(target.x, target.y, th1, th2, th3)
    t3, ok = vision.suggested_th3(target.angle_deg, q1, q2, cfg, cur_th3=cur_th3)
    return q1, q2, t3, ok


def build_stack_items(pick, base, cfg, th3_pick, th3_base):
    """按标准门字形叠放序列生成队列项：抓源块 → 叠到底座块正上方 → 回扫描位。"""
    p = cfg.get("stack", {})
    z_pick = float(p.get("z_pick", 20.0))
    z_safe = float(p.get("z_safe", 120.0))
    geom = stack_geometry(z_pick, p.get("block_h", 30.0), p.get("margin", 1.5), z_safe)
    z_place = geom["z_place"]
    sp1, sp2, sp3, spz = scan_pose(cfg)
    px, py = round(pick.x, 1), round(pick.y, 1)
    bx, by = round(base.x, 1), round(base.y, 1)
    return [
        make_grip("GRIP_OPEN", label="叠放：预张开夹爪", wait_ms=600),
        make_move(label="1-抓取块 上方", x=px, y=py, z=z_safe, th3=round(th3_pick, 1)),
        make_move(label="1-抓取块 降至 z_pick", x=px, y=py, z=z_pick, th3=round(th3_pick, 1)),
        make_grip("GRIP_CLOSE", label="夹紧 1-抓取块", wait_ms=900),
        make_move(label="抬升到安全高度", x=px, y=py, z=z_safe, th3=round(th3_pick, 1)),
        make_move(label="2-底座块 上方", x=bx, y=by, z=z_safe, th3=round(th3_base, 1)),
        make_move(label=f"降至叠放高度 z_place={z_place:.1f}", x=bx, y=by,
                  z=round(z_place, 2), th3=round(th3_base, 1)),
        make_grip("GRIP_OPEN", label="松开叠放块", wait_ms=700),
        make_move(label="抬升到安全高度", x=bx, y=by, z=z_safe, th3=round(th3_base, 1)),
        make_move(label="返回折臂扫描位", th1=round(sp1, 1), th2=round(sp2, 1),
                  th3=round(sp3, 1), z=round(spz, 1)),
    ]


def stack_plan(targets, cfg):
    """Auto-Stack 总装：参数校核 + 双目标选择 + J4 对齐 + 叠放队列项。

    返回 dict：items / pick / base / th3_pick / th3_base / z_place / z_safe_min / angles_ok。
    """
    p = cfg.get("stack", {})
    geom = stack_geometry(p.get("z_pick", 20.0), p.get("block_h", 30.0),
                          p.get("margin", 1.5), p.get("z_safe", 120.0))
    pick, base = select_stack_pair(targets, cfg)
    _th1, _th2, th3_pick, ok_pick = align_th3(pick, cfg)
    _b1, _b2, th3_base, ok_base = align_th3(base, cfg)
    items = build_stack_items(pick, base, cfg, th3_pick, th3_base)
    return {
        "items": items,
        "pick": pick,
        "base": base,
        "th3_pick": th3_pick,
        "th3_base": th3_base,
        "z_place": geom["z_place"],
        "z_safe_min": geom["z_safe_min"],
        "angles_ok": bool(ok_pick and ok_base),
    }