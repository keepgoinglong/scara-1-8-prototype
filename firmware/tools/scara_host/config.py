# -*- coding: utf-8 -*-
"""配置加载与保存。

scara_config.json 与 scara_gate_planner.CAL 一一对应；上位机启动时把
cal 段灌入规划器 CAL 字典，实现「一次对齐、三端同口径」。
"""

import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "scara_config.json")

DEFAULT_CONFIG = {
    # ---- 标定（与固件 main.c 标定宏保持一致，实测后只改这里）----
    "cal": {
        "L1": 150.0,
        "L2": 100.0,
        "spd_th1": 40.0,      # J2 底座 步/°（2026-12-05 实测 14400 步/圈）
        "spd_th2": 1.1111,    # J1 肘部 步/°（400 步/圈，1/2）
        "spd_th3": 1.1111,    # J4 腕部 步/°（400 步/圈，1/2）
        "spmm_z": 3200.0,     # J3 升降 步/mm（1/32，T8×2）
        "lim_th1": 119.0,     # 底座 ±°
        "lim_th2": 119.0,     # 肘部 ±°
        "lim_th3": 119.0,     # 腕部 ±°
        "z_min": 0.0,
        "z_max": 170.0,
        "w_max_th1": 25.0,    # 底座最大角速度 °/s
        "w_max_th2": 25.0,
        "w_max_th3": 30.0,
        "v_max_z": 6.5,       # Z 升降 ≤7 mm/s
        "a_xy_safe": 1200,
        "a_z_safe": 2000,
        "t_min_seg": 0.4,
    },
    # ---- 串口 ----
    "serial": {
        "baud": 115200,
        "poll_ms": 90,        # 到位握手时 P 轮询周期（80~100ms）
        "k_poll_ms": 100,     # 显示刷新 K 轮询周期
    },
    # ---- 视觉 ----
    "vision": {
        "camera_index": 0,
        "width": 1280,
        "height": 720,
        "detect_mode": "hsv_red",    # bgdiff | adaptive | hsv | hsv_red（红色双区间预设）
        "bg_thresh": 30,             # 背景差分阈值（0~255）
        "adaptive_block": 31,        # 自适应阈值窗口（奇数）
        "adaptive_c": 5,
        "hsv_lo": [0, 0, 0],         # 通用 HSV 颜色分割下限
        "hsv_hi": [255, 255, 255],
        "red_s_min": 90,             # 红色预设：饱和度下限（黑布垫上亮红块通常 >120）
        "red_v_min": 50,             # 红色预设：明度下限（滤掉暗红噪点/反光）
        "min_area_px": 300,          # 面积噪点过滤（像素²）
        "max_area_px": 400000,
        "morph_kernel": 5,           # 形态学核尺寸（0=不做）
        "gripper_max_mm": 30.0,      # 夹爪最大张开（短边校验）
        "angle_offset_deg": 0.0,     # 腕部对齐角安装偏置
        "homography_file": "homography.json",
        "background_file": "background.png",
    },
    # ---- 折臂扫描位（固定底座 θ1=0 拍照，肘部向外折开让出黑垫子视野）----
    "scan_pose": {
        "th1": 0.0,
        "th2": -105.0,    # 肘部外折角（按不拉扯舵机线的一侧配置）
        "th3": 0.0,
        "z": 100.0,
    },
    # ---- 抓取 / 放置 ----
    "z_safe": 120.0,
    "grab_z": 20.0,
    "place_z": 25.0,
    # ---- 双物块自动叠放（Auto-Stack）----
    "stack": {
        "block_h": 30.0,     # 六棱柱高度 H (mm)
        "z_pick": 20.0,      # 抓取高度 z_pick (mm)
        "margin": 1.5,       # 叠放缓冲余量 (mm)
        "z_safe": 120.0,     # 叠放安全高度，须 ≥ z_pick + 2H + 20
    },
    "dual_place": {
        "enabled": False,
        "b1": [60.0, 140.0],     # 分拣放置点 B1
        "b2": [140.0, 140.0],    # 分拣放置点 B2
        "auto_area_px": 20000,   # 『自动』分拣：面积 ≤ 阈值放 B1，否则 B2
    },
    "csv_dir": "logs",
}


def _deep_merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path=CONFIG_PATH):
    """读取配置；文件不存在时返回默认并落盘，避免首次启动无配置。"""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = _deep_merge(DEFAULT_CONFIG, json.load(f))
        except Exception as e:  # 配置坏了不能让程序起不来
            print(f"[config] 读取 {path} 失败，使用默认配置: {e}")
    else:
        save_config(cfg, path)
    return cfg


def save_config(cfg, path=CONFIG_PATH):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def host_path(name):
    """scara_host 目录下的文件绝对路径（homography.json / logs/ 等）。"""
    return os.path.join(HERE, name)