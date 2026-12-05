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