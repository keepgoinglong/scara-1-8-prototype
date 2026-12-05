# -*- coding: utf-8 -*-
"""顶部单目视觉（海康 DS-E12，Eye-to-Hand 垂直俯拍）。

- 四点单应性标定：像素 (u,v) ↔ 机械臂 (X,Y)，保存 homography.json；
- 无标签识别：背景差分 / 自适应阈值 / HSV 颜色分割，minAreaRect 取
  几何中心、边宽度与主轴朝向；
- J4 对齐：平行夹爪沿短边方向闭合，th3 = 目标朝向 - (th1+th2)。

角度约定：与 scara_gate_planner.fk_planar 一致，俯视顺时针为正
（面板/规划器 Y 轴取反由上层统一处理，本模块输出机械臂坐标 Y）。
"""

import json
import math
import os

import cv2
import numpy as np

from .config import host_path


# ============================ 单应性标定 ============================
def calibrate_homography(image_points, robot_points):
    """已知 ≥4 组 (u,v) ↔ (X,Y)，求 3×3 单应矩阵。

    返回 (H, 平均重投影误差 mm)。
    """
    src = np.asarray(image_points, dtype=np.float64)
    dst = np.asarray(robot_points, dtype=np.float64)
    if src.shape[0] < 4 or src.shape != dst.shape:
        raise ValueError("标定至少需要 4 组一一对应的点")
    H, _ = cv2.findHomography(src, dst, 0)
    if H is None:
        raise ValueError("单应矩阵求解失败（点是否共线？）")
    proj = transform_points(H, src)
    err = float(np.sqrt(np.mean(np.sum((proj - dst) ** 2, axis=1))))
    return H, err


def transform_points(H, pts):
    """把 (N,2) 像素点映射到机械臂坐标。"""
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 1, 2)
    out = cv2.perspectiveTransform(pts, np.asarray(H, dtype=np.float64))
    return out.reshape(-1, 2)


def transform_point(H, u, v):
    p = transform_points(H, [(u, v)])[0]
    return float(p[0]), float(p[1])


def save_homography(H, image_points, robot_points, err, cfg):
    path = host_path(cfg["vision"]["homography_file"])
    data = {
        "H": np.asarray(H).tolist(),
        "image_points": [[float(a), float(b)] for a, b in image_points],
        "robot_points": [[float(a), float(b)] for a, b in robot_points],
        "reproj_err_mm": err,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def load_homography(cfg):
    """读取 homography.json；不存在返回 (None, None)。"""
    path = host_path(cfg["vision"]["homography_file"])
    if not os.path.exists(path):
        return None, None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return np.asarray(data["H"], dtype=np.float64), float(data.get("reproj_err_mm", 0.0))
    except Exception:
        return None, None


# ============================ 目标识别 ============================
class Target:
    """一个候选目标（矩形块）。坐标/尺寸在机械臂平面内（mm）。"""

    __slots__ = ("u", "v", "x", "y", "short_mm", "long_mm", "angle_deg",
                 "area_px", "box_robot", "width_ok")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    def __repr__(self):
        x = "?" if self.x is None else f"{self.x:.1f}"
        y = "?" if self.y is None else f"{self.y:.1f}"
        return (f"Target(uv=({self.u:.0f},{self.v:.0f}), XY=({x},{y}), "
                f"short={self.short_mm:.1f}mm, long={self.long_mm:.1f}mm, "
                f"angle={self.angle_deg:.1f}deg)")


def _build_mask(frame, vcfg, background):
    mode = vcfg.get("detect_mode", "bgdiff")
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    if mode == "bgdiff":
        if background is None:
            raise ValueError("背景差分模式需要先『捕获背景』")
        bg = cv2.cvtColor(background, cv2.COLOR_BGR2GRAY)
        bg = cv2.GaussianBlur(bg, (5, 5), 0)
        diff = cv2.absdiff(gray, bg)
        _, mask = cv2.threshold(diff, int(vcfg.get("bg_thresh", 30)), 255,
                                cv2.THRESH_BINARY)
    elif mode == "adaptive":
        block = int(vcfg.get("adaptive_block", 31))
        if block % 2 == 0:
            block += 1
        mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY_INV, block,
                                     int(vcfg.get("adaptive_c", 5)))
    elif mode in ("hsv", "hsv_red"):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        if mode == "hsv_red" or vcfg.get("hsv_preset") == "red":
            # 红色预设：HSV 色相在 0~10 与 170~180 两个区间（绕 0° 环回）
            s_min = int(vcfg.get("red_s_min", 90))
            v_min = int(vcfg.get("red_v_min", 50))
            m1 = cv2.inRange(hsv, np.array([0, s_min, v_min], np.uint8),
                             np.array([10, 255, 255], np.uint8))
            m2 = cv2.inRange(hsv, np.array([170, s_min, v_min], np.uint8),
                             np.array([180, 255, 255], np.uint8))
            mask = cv2.bitwise_or(m1, m2)
        else:
            lo = np.array(vcfg.get("hsv_lo", [0, 0, 0]), dtype=np.uint8)
            hi = np.array(vcfg.get("hsv_hi", [255, 255, 255]), dtype=np.uint8)
            mask = cv2.inRange(hsv, lo, hi)
    else:
        raise ValueError(f"未知识别模式: {mode}")

    k = int(vcfg.get("morph_kernel", 5))
    if k >= 3:
        ker = np.ones((k, k), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ker)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, ker)
    return mask


def _norm_half_angle(a):
    """把方向角归一化到 (-90, 90]，夹爪两端对称。"""
    while a > 90.0:
        a -= 180.0
    while a <= -90.0:
        a += 180.0
    return a


def detect_targets(frame, vcfg, H=None, background=None):
    """识别画面中所有满足面积条件的矩形目标，按 X 排序。

    H 为 None 时只给像素量；给定时输出机械臂坐标与真实尺寸（mm）。
    """
    if frame is None:
        raise ValueError("无图像")
    mask = _build_mask(frame, vcfg, background)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    min_area = float(vcfg.get("min_area_px", 300))
    max_area = float(vcfg.get("max_area_px", 400000))
    width_max = float(vcfg.get("gripper_max_mm", 30.0))
    scale_px = 1.0
    targets = []

    for c in cnts:
        area = cv2.contourArea(c)
        if area < min_area or area > max_area:
            continue
        (cx, cy), (w, h), _ang = cv2.minAreaRect(c)
        box = cv2.boxPoints(((cx, cy), (w, h), _ang))   # 4×2，像素

        if H is not None:
            box_r = transform_points(H, box)
            x, y = transform_point(H, cx, cy)
            # 四条边里短边/长边（transform 后仍近似矩形）
            edges = [np.linalg.norm(box_r[(i + 1) % 4] - box_r[i]) for i in range(4)]
            short_i = int(np.argmin(edges))
            short_mm = float(edges[short_i])
            long_mm = float(np.max(edges))
            v_short = box_r[(short_i + 1) % 4] - box_r[short_i]
            angle = math.degrees(math.atan2(v_short[1], v_short[0]))
            angle = _norm_half_angle(angle)
            width_ok = short_mm <= width_max
            box_r_list = box_r.tolist()
        else:
            x = y = None
            short_mm = float(min(w, h)) * scale_px
            long_mm = float(max(w, h)) * scale_px
            edges = [np.linalg.norm(box[(i + 1) % 4] - box[i]) for i in range(4)]
            short_i = int(np.argmin(edges))
            v_short = box[(short_i + 1) % 4] - box[short_i]
            angle = _norm_half_angle(math.degrees(math.atan2(v_short[1], v_short[0])))
            width_ok = True
            box_r_list = None

        targets.append(Target(u=float(cx), v=float(cy), x=x, y=y,
                              short_mm=short_mm, long_mm=long_mm,
                              angle_deg=angle, area_px=float(area),
                              box_robot=box_r_list, width_ok=width_ok))

    targets.sort(key=lambda t: (t.x if t.x is not None else t.u))
    return targets


def draw_targets(frame, targets, H=None, roles=None):
    """在预览帧上画识别结果（不改变原帧）。

    roles: 可选角色列表（如 ["抓取", "底座"]），按序号标为 "1-抓取" "2-底座"。
    """
    out = frame.copy()
    if H is not None:
        # 把机械臂坐标画回像素：用逆变换
        Hinv = np.linalg.inv(np.asarray(H, dtype=np.float64))

    for i, t in enumerate(targets, 1):
        if H is not None and t.box_robot is not None:
            pts = np.asarray(t.box_robot, dtype=np.float64)
            pts_px = transform_points(Hinv, pts).astype(np.int32)
            u, v = int(t.u), int(t.v)
        else:
            u, v = int(t.u), int(t.v)
            pts_px = None
        if pts_px is not None:
            cv2.polylines(out, [pts_px.reshape(-1, 1, 2)], True, (0, 255, 0), 2)
        cv2.drawMarker(out, (u, v), (0, 0, 255), cv2.MARKER_CROSS, 18, 2)
        role = roles[i - 1] if roles and i - 1 < len(roles) else None
        label = f"{i}-{role}" if role else f"#{i}"
        if t.x is not None:
            label += f" ({t.x:.0f},{t.y:.0f}) {t.short_mm:.0f}mm"
        cv2.putText(out, label, (u + 8, v - 8), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 255, 255), 1, cv2.LINE_AA)
    return out


# ============================ J4 对齐 ============================
def wrap180(deg):
    while deg > 180.0:
        deg -= 360.0
    while deg < -180.0:
        deg += 360.0
    return deg


def suggested_th3(target_angle_deg, th1_deg, th2_deg, cfg, cur_th3=0.0):
    """由目标短边朝向反算腕部角 θ3（平行夹爪沿短边闭合）。

    返回 (th3_deg, 是否超腕部软限位)。选与当前 θ3 更接近的等夹角解。
    """
    offset = float(cfg["vision"].get("angle_offset_deg", 0.0))
    base = target_angle_deg + offset - (th1_deg + th2_deg)
    cand1 = wrap180(base)
    cand2 = wrap180(base + 180.0)
    lim = float(cfg["cal"]["lim_th3"])
    best = None
    for cand in (cand1, cand2):
        if abs(cand) <= lim:
            if best is None or abs(cand - cur_th3) < abs(best - cur_th3):
                best = cand
    if best is None:
        return cand1, False
    return best, True


# ============================ 相机 ============================
class Camera:
    """海康 DS-E12（UVC 免驱）封装：MJPG + 关自动对焦。"""

    def __init__(self, vcfg):
        self.vcfg = vcfg
        self.cap = None

    def open(self):
        idx = int(self.vcfg.get("camera_index", 0))
        w = int(self.vcfg.get("width", 1280))
        h = int(self.vcfg.get("height", 720))

        cap = None
        # Windows 下 DSHOW 对 MJPG 支持最好；失败退回默认后端
        for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
            try:
                cap = cv2.VideoCapture(idx, backend)
            except Exception:
                cap = None
            if cap is not None and cap.isOpened():
                break
            if cap is not None:
                cap.release()
        if cap is None or not cap.isOpened():
            raise ScaraVisionError(f"无法打开相机 index={idx}")

        fourcc_fn = getattr(cv2, "VideoWriter_fourcc", None)
        if fourcc_fn is not None:
            cap.set(cv2.CAP_PROP_FOURCC, fourcc_fn(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)      # 显式关自动对焦，防止画面缩放
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cap = cap
        return self

    def read(self):
        if self.cap is None:
            return None
        ok, frame = self.cap.read()
        return frame if ok else None

    @property
    def size(self):
        if self.cap is None:
            return (0, 0)
        return (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def close(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None


class ScaraVisionError(Exception):
    pass


def probe_cameras(max_index=6):
    """探测可用摄像头：逐个尝试打开并读一帧，返回 [(index, w, h), ...]。

    每次探测会短暂打开设备（约 0.2~0.5s/个），须在相机关闭状态下调用。
    """
    found = []
    for idx in range(max_index):
        cap = None
        try:
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if not cap.isOpened():
                try:
                    cap.release()
                except Exception:
                    pass
                cap = cv2.VideoCapture(idx)
            if cap.isOpened():
                ok, frame = cap.read()
                if ok and frame is not None:
                    found.append((idx, int(frame.shape[1]), int(frame.shape[0])))
        except Exception:
            pass
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
    return found


def capture_background(camera, cfg):
    """抓一帧作为背景（哑光黑垫板），保存 PNG 并返回图像。"""
    frame = camera.read()
    if frame is None:
        raise ScaraVisionError("相机无画面")
    path = host_path(cfg["vision"]["background_file"])
    cv2.imwrite(path, frame)
    return frame


def load_background(cfg):
    path = host_path(cfg["vision"]["background_file"])
    if not os.path.exists(path):
        return None
    img = cv2.imread(path)
    return img