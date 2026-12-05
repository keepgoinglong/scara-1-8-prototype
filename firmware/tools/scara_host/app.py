# -*- coding: utf-8 -*-
"""SCARA 1/8 统一 Python 上位机（tkinter）。

界面：
  ┌ 顶部：串口连接 | 急停 | 状态 ─────────────────────────────┐
  │ 左 Notebook：① 视觉   ② 动作队列   ③ 日志               │ 右侧：3D 数字孪生
  └ 底部状态栏 ───────────────────────────────────────────────┘

安全约定：
  - 所有运动指令先等 OK，再轮询 P 至 T1..T4 全零才放行下一步；
  - 急停按钮只发 S 停轴，绝不自动补发 GO（防半空掉落）；
  - 断 24V 时可用『限位检测』发 LS 验证微动开关通断。
"""

import os
import queue as queue_mod
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageTk

from . import config as cfgmod
from . import vision
from . import planner_bridge as pb
from .link import SerialLink, ScaraError, LinkTimeout, ReplyError, list_ports
from .recorder import PoseRecorder, BlackBoxRecorder
from .twin import Twin3D

FONT = ("Microsoft YaHei UI", 9)


class ScaraApp:
    def __init__(self, root: tk.Tk, cfg):
        self.root = root
        self.cfg = cfg
        pb.apply_cal(cfg)
        self.cal = cfg["cal"]

        self.link = None
        self.grip_state = "MID"
        self.camera = None
        self.H, self.H_err = vision.load_homography(cfg)
        self.background = vision.load_background(cfg)
        self.targets = []
        self.last_frame = None
        self.show_overlay = False

        self.queue_items = []          # dict 列表（planner_bridge 约定）
        self.compiled = []             # AtomicSegment 列表
        self.exec_thread = None
        self.dry_thread = None
        self.dry_abort = threading.Event()
        self.recorder = None
        self.csv_thread = None

        self._ui_queue = queue_mod.Queue()
        self._photo = None
        self._last_trail_t = 0.0

        self._build_ui()
        self._pump_ui()
        self._tick_k()
        self._tick_video()
        self._tick_twin()

        self.log("上位机就绪。安全提醒：急停只停轴不解锁；上电前断 24V 接线。")
        if self.H is None:
            self.log("提示：尚未完成视觉标定（四点单应性），识别只能给像素坐标。")

    # ================================================================= UI
    def _build_ui(self):
        self.root.title("SCARA 1/8 上位机 — 视觉 + 门字形 + 数字孪生")
        self.root.geometry("1500x900")

        top = tk.Frame(self.root, bg="#1b1d22")
        top.pack(side=tk.TOP, fill=tk.X)

        tk.Label(top, text="串口", fg="#ddd", bg="#1b1d22", font=FONT).pack(side=tk.LEFT, padx=(10, 2), pady=6)
        self.cb_port = ttk.Combobox(top, width=34, font=FONT, state="readonly")
        self.cb_port.pack(side=tk.LEFT, padx=2)
        self.btn_refresh = tk.Button(top, text="刷新", font=FONT, command=self._refresh_ports)
        self.btn_refresh.pack(side=tk.LEFT, padx=2)
        self.btn_conn = tk.Button(top, text="连接", font=FONT, bg="#2f7", command=self._toggle_connect)
        self.btn_conn.pack(side=tk.LEFT, padx=4)

        self.btn_estop = tk.Button(top, text="急  停\n(只停轴)", font=("Microsoft YaHei UI", 12, "bold"),
                                   bg="#e33", fg="white", activebackground="#a00",
                                   command=self._on_estop, width=10)
        self.btn_estop.pack(side=tk.LEFT, padx=10, pady=3)

        self.lbl_link = tk.Label(top, text="未连接", fg="#f88", bg="#1b1d22", font=FONT)
        self.lbl_link.pack(side=tk.LEFT, padx=6)

        self.lbl_pose = tk.Label(top, text="θ1=-- θ2=-- θ3=-- z=--", fg="#9df", bg="#1b1d22", font=FONT)
        self.lbl_pose.pack(side=tk.RIGHT, padx=12)

        body = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, sashwidth=5)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        left = tk.Frame(body, width=620)
        body.add(left, stretch="never")

        self.nb = ttk.Notebook(left)
        self.nb.pack(fill=tk.BOTH, expand=True)
        self._build_tab_vision()
        self._build_tab_queue()
        self._build_tab_log()

        right = tk.Frame(body, bg="#101216")
        body.add(right, stretch="always")
        self.fig = Figure(figsize=(6.2, 5.6), dpi=100)
        self.twin = Twin3D(self.fig, self.cal)
        self.canvas3d = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas3d.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        self.status = tk.StringVar(value="就绪")
        tk.Label(self.root, textvariable=self.status, anchor="w", font=FONT,
                 bg="#e8e8e8").pack(side=tk.BOTTOM, fill=tk.X)

        self._refresh_ports()
        self._refresh_queue_view()

    # ---------------------------- 视觉 Tab ----------------------------
    def _build_tab_vision(self):
        f = tk.Frame(self.nb)
        self.nb.add(f, text=" ① 视觉 ")

        bar = tk.Frame(f)
        bar.pack(fill=tk.X, padx=6, pady=4)
        tk.Label(bar, text="相机", font=FONT).pack(side=tk.LEFT)
        self.cb_cam = ttk.Combobox(bar, width=13, state="readonly", font=FONT)
        cur_idx = str(int(self.cfg["vision"].get("camera_index", 0)))
        self.cb_cam["values"] = [cur_idx]
        self.cb_cam.set(cur_idx)
        self.cb_cam.pack(side=tk.LEFT)
        tk.Button(bar, text="扫描", font=FONT,
                  command=self._scan_cameras).pack(side=tk.LEFT, padx=2)
        self.btn_cam = tk.Button(bar, text="打开相机", font=FONT, command=self._toggle_camera)
        self.btn_cam.pack(side=tk.LEFT)
        tk.Label(bar, text="模式", font=FONT).pack(side=tk.LEFT, padx=(10, 2))
        self.cb_mode = ttk.Combobox(bar, values=["bgdiff", "adaptive", "hsv"], width=10,
                                    state="readonly", font=FONT)
        self.cb_mode.set(self.cfg["vision"]["detect_mode"])
        self.cb_mode.pack(side=tk.LEFT)
        self.btn_bg = tk.Button(bar, text="捕获背景", font=FONT, command=self._capture_bg)
        self.btn_bg.pack(side=tk.LEFT, padx=4)
        self.btn_cal = tk.Button(bar, text="四点标定向导", font=FONT, command=self._open_calib)
        self.btn_cal.pack(side=tk.LEFT, padx=4)
        self.btn_detect = tk.Button(bar, text="识别目标", font=FONT, bg="#8cf",
                                    command=self._detect)
        self.btn_detect.pack(side=tk.LEFT, padx=4)

        self.lbl_cam = tk.Label(f, text="相机未打开", bg="#000", fg="#8f8")
        self.lbl_cam.pack(fill=tk.BOTH, expand=True, padx=6, pady=2)

        info = tk.Frame(f)
        info.pack(fill=tk.X, padx=6)
        self.lbl_h = tk.Label(info, text=self._h_text(), font=FONT, anchor="w")
        self.lbl_h.pack(side=tk.LEFT)

        lb = tk.Frame(f)
        lb.pack(fill=tk.BOTH, expand=False, padx=6, pady=4)
        self.lb_targets = tk.Listbox(lb, height=7, font=FONT)
        self.lb_targets.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        btns = tk.Frame(lb)
        btns.pack(side=tk.LEFT, padx=4, fill=tk.Y)
        tk.Button(btns, text="采用该目标\n加入抓取点", font=FONT, bg="#8f8",
                  command=self._adopt_target).pack(fill=tk.X, pady=2)
        tk.Button(btns, text="一键生成\n抓放流程", font=FONT,
                  command=self._one_click_pickplace).pack(fill=tk.X, pady=2)

        row = tk.Frame(f)
        row.pack(fill=tk.X, padx=6, pady=4)
        tk.Label(row, text="分拣放置点:", font=FONT).pack(side=tk.LEFT)
        self.cb_place = ttk.Combobox(row, values=["B1", "B2", "自动"], width=5,
                                     state="readonly", font=FONT)
        self.cb_place.set("B1")
        self.cb_place.pack(side=tk.LEFT)
        tk.Label(row, text="  B1=" + str(self.cfg["dual_place"]["b1"]) +
                 "  B2=" + str(self.cfg["dual_place"]["b2"]), font=FONT, fg="#666").pack(side=tk.LEFT)

    def _h_text(self):
        if self.H is None:
            return "单应矩阵：未标定（识别仅给像素）"
        return f"单应矩阵：已加载（重投影误差 {self.H_err:.2f} mm）"

    # ---------------------------- 队列 Tab ----------------------------
    def _build_tab_queue(self):
        f = tk.Frame(self.nb)
        self.nb.add(f, text=" ② 动作队列 ")

        self.tv = ttk.Treeview(f, columns=("no", "kind", "label", "target", "wait"),
                               show="headings", height=12)
        for key, txt, w in (("no", "#", 40), ("kind", "类型", 90), ("label", "标签", 160),
                            ("target", "目标", 250), ("wait", "停留ms", 70)):
            self.tv.heading(key, text=txt)
            self.tv.column(key, width=w, anchor="center")
        self.tv.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        e = tk.Frame(f)
        e.pack(fill=tk.X, padx=6)
        tk.Label(e, text="X", font=FONT).pack(side=tk.LEFT)
        self.ent_x = tk.Entry(e, width=6, font=FONT)
        self.ent_x.pack(side=tk.LEFT)
        tk.Label(e, text="Y", font=FONT).pack(side=tk.LEFT)
        self.ent_y = tk.Entry(e, width=6, font=FONT)
        self.ent_y.pack(side=tk.LEFT)
        tk.Label(e, text="Z", font=FONT).pack(side=tk.LEFT)
        self.ent_z = tk.Entry(e, width=6, font=FONT)
        self.ent_z.pack(side=tk.LEFT)
        tk.Label(e, text="θ3", font=FONT).pack(side=tk.LEFT)
        self.ent_th3 = tk.Entry(e, width=6, font=FONT)
        self.ent_th3.pack(side=tk.LEFT)
        tk.Label(e, text="标签", font=FONT).pack(side=tk.LEFT)
        self.ent_label = tk.Entry(e, width=12, font=FONT)
        self.ent_label.pack(side=tk.LEFT)
        tk.Button(e, text="添加移动", font=FONT, command=self._add_move_item).pack(side=tk.LEFT, padx=4)
        tk.Button(e, text="取当前点位", font=FONT, command=self._add_current_pose).pack(side=tk.LEFT)

        e2 = tk.Frame(f)
        e2.pack(fill=tk.X, padx=6, pady=4)
        for txt, cmd in (("夹爪展开", lambda: self._add_grip("GRIP_OPEN")),
                         ("夹爪收起", lambda: self._add_grip("GRIP_CLOSE")),
                         ("等待", self._add_wait),
                         ("上移", lambda: self._move_item(-1)),
                         ("下移", lambda: self._move_item(1)),
                         ("删除", self._del_item),
                         ("清空", self._clear_items),
                         ("存盘", self._save_queue),
                         ("读盘", self._load_queue)):
            tk.Button(e2, text=txt, font=FONT, command=cmd).pack(side=tk.LEFT, padx=2)

        e3 = tk.Frame(f)
        e3.pack(fill=tk.X, padx=6, pady=2)
        tk.Label(e3, text="安全高度 Z", font=FONT).pack(side=tk.LEFT)
        self.ent_zsafe = tk.Entry(e3, width=6, font=FONT)
        self.ent_zsafe.insert(0, str(self.cfg["z_safe"]))
        self.ent_zsafe.pack(side=tk.LEFT)
        self.var_dry = tk.BooleanVar(value=False)
        tk.Checkbutton(e3, text="Dry-Run 纯仿真", variable=self.var_dry,
                       font=FONT).pack(side=tk.LEFT, padx=8)
        tk.Button(e3, text="编译预览", font=FONT, bg="#8cf",
                  command=self._compile_preview).pack(side=tk.LEFT)
        tk.Button(e3, text="▶ 运行", font=FONT, bg="#6f6",
                  command=self._run_plan).pack(side=tk.LEFT, padx=3)
        tk.Button(e3, text="■ 停止", font=FONT, bg="#f96",
                  command=self._stop_plan).pack(side=tk.LEFT)

        e4 = tk.Frame(f)
        e4.pack(fill=tk.X, padx=6, pady=2)
        tk.Label(e4, text="限位/回零：", font=FONT).pack(side=tk.LEFT)
        tk.Button(e4, text="LS 读限位", font=FONT, command=self._send_ls).pack(side=tk.LEFT, padx=2)
        tk.Button(e4, text="H 自动回零", font=FONT, bg="#fc6", command=self._send_home).pack(side=tk.LEFT, padx=2)
        tk.Label(e4, text="（先断 24V 发 LS 验证开关，再上电 H）", font=FONT, fg="#888").pack(side=tk.LEFT, padx=6)

    # ---------------------------- 日志 Tab ----------------------------
    def _build_tab_log(self):
        f = tk.Frame(self.nb)
        self.nb.add(f, text=" ③ 日志 ")
        self.txt_log = tk.Text(f, font=("Consolas", 9), bg="#111", fg="#9fe", wrap="none")
        self.txt_log.pack(fill=tk.BOTH, expand=True)

    # ================================================================= 工具
    def post(self, fn):
        """把回调排到 UI 线程执行（工作线程安全）。"""
        self._ui_queue.put(fn)

    def _pump_ui(self):
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue_mod.Empty:
                break
            try:
                fn()
            except Exception as e:
                self.log(f"UI 回调异常: {e}")
        self.root.after(60, self._pump_ui)

    def log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.txt_log.insert(tk.END, f"{ts}  {msg}\n")
        self.txt_log.see(tk.END)
        self.status.set(msg[:120])

    def _snapshot_angles(self):
        """返回 (base_deg, elbow_deg, wrist_deg, z_mm, grip, snapshot)。"""
        snap = self.link.get_snapshot() if self.link else None
        if snap is None:
            return 0.0, 0.0, 0.0, 0.0, self.grip_state, None
        c = self.cal
        base = snap.pos[1] / c["spd_th1"]
        elbow = snap.pos[0] / c["spd_th2"]
        z = snap.pos[2] / c["spmm_z"]
        wrist = snap.pos[3] / c["spd_th3"]
        return base, elbow, wrist, z, self.grip_state, snap

    # ================================================================= 串口
    def _refresh_ports(self):
        ports = list_ports()
        items = [f"{p[0]} — {p[1]}" for p in ports] or ["(无 USB 串口)"]
        self.cb_port["values"] = items
        if items:
            self.cb_port.current(0)

    def _toggle_connect(self):
        if self.link and self.link.connected:
            self._disconnect()
            return
        if not self.cb_port.get() or self.cb_port.get().startswith("("):
            messagebox.showwarning("提示", "未发现串口，请插好 CH340 数据线后点『刷新』")
            return
        port = self.cb_port.get().split(" — ")[0]
        try:
            self.link = SerialLink(port, self.cfg["serial"]["baud"],
                                   poll_ms=self.cfg["serial"]["poll_ms"])
            self.link.connect(port)
        except Exception as e:
            messagebox.showerror("连接失败", str(e))
            self.link = None
            return
        self.btn_conn.config(text="断开", bg="#fc6")
        self.lbl_link.config(text=f"已连接 {port}", fg="#6f6")
        self.log(f"已连接 {port} @115200")
        time.sleep(0.2)
        for line in self.link.pop_banner_lines():
            self.log(f"[固件] {line}")
        self.link.wait_ok_replies_drain(0.2)

        # 黑匣子 CSV（连接即自动记录）
        self.recorder = PoseRecorder(self.cfg, lambda a, b, c3: pb.gp.fk_planar(a, b, c3))
        path = self.recorder.start(cfgmod.host_path(self.cfg["csv_dir"]), "conn")

        def provider():
            snap = self.link.get_snapshot() if self.link else None
            return snap, self.grip_state

        self.csv_thread = BlackBoxRecorder(self.recorder, provider, rate_hz=10.0)
        self.csv_thread.start()
        self.log(f"黑匣子 CSV：{path}")

    def _disconnect(self):
        try:
            if self.csv_thread is not None:
                self.csv_thread.stop()
                self.csv_thread = None
            if self.recorder is not None:
                self.recorder.stop()
                self.recorder = None
            if self.link is not None:
                self.link.close()
        finally:
            self.link = None
            self.btn_conn.config(text="连接", bg="#2f7")
            self.lbl_link.config(text="未连接", fg="#f88")
            self.log("串口已断开")

    def _on_estop(self):
        if self.link and self.link.connected:
            self.link.estop()     # 只发 S，绝不再补发 GO
        self.dry_abort.set()
        self.log("*** 急停：已发 S 停轴（不解锁、不松爪）***")

    # ================================================================= 周期任务
    def _tick_k(self):
        if self.link and self.link.connected:
            try:
                self.link.poll_k()
            except ScaraError:
                pass
            base, elbow, wrist, z, grip, _snap = self._snapshot_angles()
            self.lbl_pose.config(
                text=f"θ1={base:6.1f}° θ2={elbow:6.1f}° θ3={wrist:6.1f}° z={z:6.1f}mm")
            # 实走轨迹采样（10Hz）
            now = time.time()
            if now - self._last_trail_t > 0.1 and self.link.get_snapshot().updated:
                try:
                    x, y, _ = pb.gp.fk_planar(base, elbow, wrist)
                    self.twin.append_actual_sample(x, y, z)
                except Exception:
                    pass
                self._last_trail_t = now
        self.root.after(self.cfg["serial"]["k_poll_ms"], self._tick_k)

    def _tick_twin(self):
        base, elbow, wrist, z, grip, _snap = self._snapshot_angles()
        try:
            self.twin.update_pose(base, elbow, wrist, z, grip)
            self.twin.redraw()
        except Exception:
            pass
        self.root.after(200, self._tick_twin)

    def _tick_video(self):
        if self.camera is not None and self.camera.cap is not None:
            frame = self.camera.read()
            if frame is not None:
                self.last_frame = frame
                show = frame
                if self.show_overlay and self.targets:
                    show = vision.draw_targets(frame, self.targets, self.H)
                rgb = show[:, :, ::-1]
                img = Image.fromarray(rgb)
                img.thumbnail((640, 360))
                self._photo = ImageTk.PhotoImage(img)
                self.lbl_cam.config(image=self._photo, text="")
                self.lbl_cam.image = self._photo
        self.root.after(33, self._tick_video)

    # ================================================================= 视觉
    def _scan_cameras(self):
        """后台探测可用摄像头（逐个打开读一帧），结果回填下拉框。"""
        if self.camera is not None:
            messagebox.showinfo("提示", "请先关闭相机再扫描")
            return
        self.log("正在扫描摄像头，请稍候（逐个打开探测）...")

        def worker():
            found = []
            try:
                found = vision.probe_cameras(6)
            except Exception as e:
                self.post(lambda m=f"扫描异常：{e}": self.log(m))
            self.post(lambda: self._scan_done(found))

        threading.Thread(target=worker, daemon=True).start()

    def _scan_done(self, found):
        if not found:
            self.log("未探测到可用摄像头：检查 USB 连接、是否被其它程序占用，再点『扫描』")
            return
        labels = [f"{i}: {w}×{h}" for (i, w, h) in found]
        self.cb_cam["values"] = labels
        cur = int(self.cfg["vision"].get("camera_index", 0))
        chosen = next((l for (i, _w, _h), l in zip(found, labels) if i == cur), labels[0])
        self.cb_cam.set(chosen)
        self.log("可用摄像头：" + "；".join(labels))

    def _selected_camera_index(self):
        txt = self.cb_cam.get().strip()
        try:
            return int(txt.split(":")[0])
        except Exception:
            try:
                return int(self.cfg["vision"].get("camera_index", 0))
            except Exception:
                return 0

    def _toggle_camera(self):
        if self.camera is not None:
            self.camera.close()
            self.camera = None
            self.btn_cam.config(text="打开相机")
            self.lbl_cam.config(image="", text="相机未打开", bg="#000", fg="#8f8")
            self.log("相机已关闭")
            return
        idx = self._selected_camera_index()
        self.cfg["vision"]["camera_index"] = idx
        try:
            cfgmod.save_config(self.cfg)      # 记住选择，下次启动直接用
            self.camera = vision.Camera(self.cfg["vision"]).open()
            self.btn_cam.config(text="关闭相机")
            self.log(f"相机已打开 index={idx} {self.camera.size}")
        except Exception as e:
            self.camera = None
            messagebox.showerror("相机", f"{e}\n\n如果是笔记本电脑自带的摄像头，"
                                        f"点『扫描』找到 DS-E12 对应的序号再打开。")

    def _capture_bg(self):
        if self.camera is None:
            messagebox.showwarning("提示", "先打开相机")
            return
        try:
            self.background = vision.capture_background(self.camera, self.cfg)
            self.log("背景已捕获（background.png）")
        except Exception as e:
            messagebox.showerror("背景", str(e))

    def _detect(self):
        if self.last_frame is None:
            messagebox.showwarning("提示", "没有画面（先打开相机）")
            return
        self.cfg["vision"]["detect_mode"] = self.cb_mode.get()
        try:
            self.targets = vision.detect_targets(
                self.last_frame, self.cfg["vision"], self.H, self.background)
        except Exception as e:
            messagebox.showerror("识别失败", str(e))
            return
        self.show_overlay = True
        self.lb_targets.delete(0, tk.END)
        for i, t in enumerate(self.targets, 1):
            self.lb_targets.insert(tk.END, f"#{i} {t}")
        self.log(f"识别到 {len(self.targets)} 个目标")

    def _adopt_target(self):
        sel = self.lb_targets.curselection()
        if not sel:
            messagebox.showwarning("提示", "先在列表选一个目标")
            return
        t = self.targets[sel[0]]
        if t.x is None:
            messagebox.showwarning("提示", "未标定：目标没有机械臂坐标，先做四点标定")
            return
        base, elbow, wrist, _z, _g, _snap = self._snapshot_angles()
        th3, ok = vision.suggested_th3(t.angle_deg, base, elbow, self.cfg, wrist)
        if not ok:
            self.log(f"注意：θ3={th3:.1f}° 超出腕部软限位，上机前请核对")
        z = float(self.cfg["grab_z"])
        self.queue_items.append(pb.make_move(
            label=f"抓取 ({t.x:.0f},{t.y:.0f})",
            x=round(t.x, 1), y=round(t.y, 1), z=z, th3=round(th3, 1)))
        if not t.width_ok:
            self.log(f"警告：短边 {t.short_mm:.1f}mm 超过夹爪开口 "
                     f"{self.cfg['vision']['gripper_max_mm']}mm")
        self._refresh_queue_view()
        self.log(f"已加入队列：目标 #{sel[0] + 1} → "
                 f"({t.x:.1f}, {t.y:.1f}, z={z}, θ3={th3:.1f}°)")

    def _one_click_pickplace(self):
        """选中目标 → 一键生成：展开 → 抓取 A → 收起 → 抬升 → 放置 B → 展开 → 回起点。"""
        sel = self.lb_targets.curselection()
        if not sel:
            messagebox.showwarning("提示", "先在列表选一个目标")
            return
        t = self.targets[sel[0]]
        if t.x is None:
            messagebox.showwarning("提示", "未标定，无法生成抓放流程")
            return
        base, elbow, wrist, z_now, _g, _snap = self._snapshot_angles()
        th3, _ok = vision.suggested_th3(t.angle_deg, base, elbow, self.cfg, wrist)
        choice = self.cb_place.get()
        if choice == "自动":   # 按面积分拣：小件 B1，大件 B2
            thr = float(self.cfg["dual_place"].get("auto_area_px", 20000))
            place_key = "b1" if t.area_px <= thr else "b2"
            place_name = place_key.upper()
        else:
            place_key = choice.lower()
            place_name = choice
        place = self.cfg["dual_place"][place_key]
        z_safe = float(self.ent_zsafe.get() or self.cfg["z_safe"])
        grab_z = float(self.cfg["grab_z"])
        place_z = float(self.cfg["place_z"])
        start = (round(base, 1), round(elbow, 1), round(wrist, 1))
        seq = [
            pb.make_grip("GRIP_OPEN", wait_ms=600),
            pb.make_move(label="抓取点 A", x=round(t.x, 1), y=round(t.y, 1),
                         z=grab_z, th3=round(th3, 1)),
            pb.make_grip("GRIP_CLOSE", wait_ms=900),
            pb.make_move(label="抬升到安全高度", x=round(t.x, 1), y=round(t.y, 1),
                         z=z_safe, th3=round(th3, 1)),
            pb.make_move(label=f"放置点 {place_name}",
                         x=place[0], y=place[1], z=z_safe, th3=round(th3, 1)),
            pb.make_move(label="下降到放置面", x=place[0], y=place[1],
                         z=place_z, th3=round(th3, 1)),
            pb.make_grip("GRIP_OPEN", label="松开物料", wait_ms=600),
            pb.make_move(label="回起点上方", x=place[0], y=place[1],
                         z=z_safe, th3=round(th3, 1)),
            pb.make_move(label="回起点 S", th1=start[0], th2=start[1],
                         th3=start[2], z=z_safe),
        ]
        self.queue_items.extend(seq)
        self._refresh_queue_view()
        self.log("已一键生成抓放流程（A → B），请先『编译预览』检查路径")

    def _open_calib(self):
        if self.camera is None:
            messagebox.showwarning("提示", "先打开相机")
            return
        CalibDialog(self)

    # ================================================================= 队列
    def _refresh_queue_view(self):
        self.tv.delete(*self.tv.get_children())
        for i, d in enumerate(self.queue_items, 1):
            if d["kind"] == "MOVE":
                if d.get("th1") is not None:
                    tgt = f"θ1={d['th1']} θ2={d['th2']} θ3={d.get('th3')}"
                else:
                    tgt = f"({d.get('x')}, {d.get('y')}, z={d.get('z')}) θ3={d.get('th3')}"
            else:
                tgt = ""
            self.tv.insert("", tk.END, values=(i, d["kind"], d.get("label", ""),
                                               tgt, d.get("wait_ms", "")))

    def _sel_index(self):
        sel = self.tv.selection()
        if not sel:
            return None
        return self.tv.index(sel[0])

    def _add_move_item(self):
        try:
            x = float(self.ent_x.get()) if self.ent_x.get().strip() else None
            y = float(self.ent_y.get()) if self.ent_y.get().strip() else None
            z = float(self.ent_z.get()) if self.ent_z.get().strip() else None
            th3 = float(self.ent_th3.get()) if self.ent_th3.get().strip() else None
        except ValueError:
            messagebox.showerror("输入错误", "X/Y/Z/θ3 必须是数字")
            return
        if x is None or y is None:
            messagebox.showerror("输入错误", "X、Y 必须填写（或使用『取当前点位』）")
            return
        self.queue_items.append(pb.make_move(label=self.ent_label.get() or "移动",
                                             x=x, y=y, z=z, th3=th3))
        self._refresh_queue_view()

    def _add_current_pose(self):
        base, elbow, wrist, z, _g, _snap = self._snapshot_angles()
        self.queue_items.append(pb.make_move(
            label="示教点", th1=round(base, 1), th2=round(elbow, 1),
            th3=round(wrist, 1), z=round(z, 1)))
        self._refresh_queue_view()

    def _add_grip(self, kind):
        self.queue_items.append(pb.make_grip(kind))
        self._refresh_queue_view()

    def _add_wait(self):
        self.queue_items.append(pb.make_wait())
        self._refresh_queue_view()

    def _move_item(self, d):
        i = self._sel_index()
        if i is None:
            return
        j = i + d
        if 0 <= j < len(self.queue_items):
            self.queue_items[i], self.queue_items[j] = self.queue_items[j], self.queue_items[i]
            self._refresh_queue_view()
            self.tv.selection_set(self.tv.get_children()[j])

    def _del_item(self):
        i = self._sel_index()
        if i is not None:
            del self.queue_items[i]
            self._refresh_queue_view()

    def _clear_items(self):
        self.queue_items.clear()
        self._refresh_queue_view()

    def _save_queue(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("队列 JSON", "*.json")])
        if not path:
            return
        base, elbow, wrist, z, _g, _snap = self._snapshot_angles()
        pb.save_queue(path, self.queue_items, (base, elbow, wrist, z),
                      float(self.ent_zsafe.get() or self.cfg["z_safe"]))
        self.log(f"队列已存盘：{path}")

    def _load_queue(self):
        path = filedialog.askopenfilename(filetypes=[("队列 JSON", "*.json")])
        if not path:
            return
        items, init_q, z_safe = pb.load_queue(path)
        self.queue_items = items
        self.ent_zsafe.delete(0, tk.END)
        self.ent_zsafe.insert(0, str(z_safe))
        self._refresh_queue_view()
        self.log(f"队列已读取：{path}（起点 {tuple(round(v, 1) for v in init_q)}）")

    def _compile_preview(self, silent=False):
        base, elbow, wrist, z, _g, _snap = self._snapshot_angles()
        try:
            self.compiled = pb.compile_plan(
                self.queue_items, (base, elbow, wrist, z),
                float(self.ent_zsafe.get() or self.cfg["z_safe"]))
        except Exception as e:
            if not silent:
                messagebox.showerror("编译失败", str(e))
            return False
        self.twin.set_plan(self.compiled)
        self.twin.clear_actual()
        self.twin.redraw()
        if not silent:
            total = sum(s.duration_s for s in self.compiled)
            self.log(f"编译 OK：{len(self.compiled)} 段，预计 {total:.1f}s（Z/XY 严格分时）")
            for s in self.compiled:
                self.log(f"  [{s.seg_type}] {s.note}  {s.duration_s:.2f}s  {' ; '.join(s.serial_cmds)}")
        return True

    # ================================================================= 执行
    def _run_plan(self):
        if self.exec_thread and self.exec_thread.is_alive():
            messagebox.showinfo("提示", "正在运行中")
            return
        if not self._compile_preview():
            return
        if not self.compiled:
            return
        if self.var_dry.get():
            self._run_dry()
            return
        if not (self.link and self.link.connected):
            messagebox.showwarning("提示", "未连接串口（可勾选 Dry-Run 纯仿真）")
            return
        self.link.clear_abort()
        self.exec_thread = threading.Thread(target=self._exec_worker, daemon=True)
        self.exec_thread.start()

    def _exec_worker(self):
        """真实执行：交给 executor 模块（OK 确认 + P 轮询 T 全零握手）。"""
        from .executor import execute_plan

        def on_event(msg):
            self.post(lambda m=msg: self.log(m))

        def on_grip(g):
            self.grip_state = g

        ok, detail = execute_plan(self.link, self.compiled, on_event, on_grip)
        self.post(lambda: self.log("执行结束" if ok else f"执行中止：{detail}"))

    def _run_dry(self):
        self.dry_abort.clear()
        self.dry_thread = threading.Thread(target=self._dry_worker, daemon=True)
        self.dry_thread.start()

    def _dry_worker(self):
        """纯仿真：按 preview_samples 播放门字形动画，不连真机。"""
        try:
            for seg in self.compiled:
                if self.dry_abort.is_set():
                    break
                self.post(lambda s=seg: self.log(f"[Dry-Run] {s.note}"))
                if seg.seg_type in ("GRIP_OPEN", "GRIP_CLOSE"):
                    self.grip_state = "OPEN" if seg.seg_type == "GRIP_OPEN" else "CLOSE"
                    self._dry_sleep(seg.duration_s)
                    continue
                if seg.seg_type == "WAIT" or not seg.preview_samples:
                    self._dry_sleep(seg.duration_s)
                    continue
                n = len(seg.preview_samples)
                dt = max(0.02, seg.duration_s / n)
                for p in seg.preview_samples:
                    if self.dry_abort.is_set():
                        break
                    self.post(lambda p=p: self.twin.update_pose(
                        p["th1"], p["th2"], p["th3"], p["z"], self.grip_state))
                    self._dry_sleep(dt)
        finally:
            self.log("[Dry-Run] 结束")

    def _dry_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self.dry_abort.is_set():
                return
            time.sleep(0.02)

    def _stop_plan(self):
        self.dry_abort.set()
        if self.link and self.link.connected:
            self.link.estop()
        self.log("*** 已停止（S 停轴）***")

    # ================================================================= 回零
    def _send_ls(self):
        if not (self.link and self.link.connected):
            self.log("未连接串口，无法发 LS")
            return
        try:
            self.link.send_ok("LS", timeout=1.5)
            self.log("已发 LS，请查看固件返回行（串口直连或面板日志）")
        except ScaraError as e:
            self.log(f"LS 失败：{e}")

    def _send_home(self):
        if not (self.link and self.link.connected):
            self.log("未连接串口，无法发 H")
            return
        if not messagebox.askokcancel("自动回零",
                                      "将执行两段式回零：先 Z 找限位并抬升，再 J2 找限位。\n"
                                      "请确认限位开关已接好且机械空间足够。继续？"):
            return
        try:
            self.link.send_ok("H", timeout=2.0)
            self.log("H 已启动（固件完成后回 OK HOME；S 可急停）")
        except ScaraError as e:
            self.log(f"H 失败：{e}")


class CalibDialog:
    """四点单应性标定向导：表格给已知机械臂坐标，画面上按顺序点击对应像素。"""

    def __init__(self, app: ScaraApp):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("四点手眼标定（像素 → 机械臂 mm）")
        self.win.geometry("900x680")
        self.clicks = []

        tip = tk.Label(self.win, font=FONT, anchor="w", justify="left",
                       text="① 在工作台垫放与物料同高的标记点，并测得机械臂坐标 (X,Y)；\n"
                            "② 在下方表格填好坐标；③ 先在画面点击『开始取点』，再按相同顺序点击画面上对应标记。")
        tip.pack(fill=tk.X, padx=8, pady=6)

        grid = tk.Frame(self.win)
        grid.pack(fill=tk.X, padx=8)
        self.rows = []
        defaults = [(0.0, 0.0), (150.0, 0.0), (0.0, 150.0), (150.0, 150.0)]
        for r, (dx, dy) in enumerate(defaults):
            tk.Label(grid, text=f"点{r + 1}  X", font=FONT).grid(row=0, column=r * 3)
            e_x = tk.Entry(grid, width=7, font=FONT)
            e_x.insert(0, str(dx))
            e_x.grid(row=1, column=r * 3)
            tk.Label(grid, text="Y", font=FONT).grid(row=0, column=r * 3 + 1)
            e_y = tk.Entry(grid, width=7, font=FONT)
            e_y.insert(0, str(dy))
            e_y.grid(row=1, column=r * 3 + 1)
            self.rows.append((e_x, e_y))

        self.lbl = tk.Label(self.win, text="点击次数：0/4", font=FONT, fg="#06c")
        self.lbl.pack(pady=2)

        self.canvas = tk.Label(self.win, bg="#000", anchor="nw")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=8)
        self.canvas.bind("<Button-1>", self._on_click)

        bar = tk.Frame(self.win)
        bar.pack(fill=tk.X, padx=8, pady=6)
        tk.Button(bar, text="重来", font=FONT, command=self._reset).pack(side=tk.LEFT)
        tk.Button(bar, text="计算并保存 homography.json", font=FONT, bg="#8f8",
                  command=self._finish).pack(side=tk.LEFT, padx=8)

        self._photo = None
        self._tick()

    def _tick(self):
        if self.app.camera is None:
            return
        frame = self.app.camera.read()
        if frame is not None:
            self.frame = frame
            rgb = frame[:, :, ::-1]
            img = Image.fromarray(rgb)
            img.thumbnail((880, 480))
            self._photo = ImageTk.PhotoImage(img)
            self.canvas.config(image=self._photo)
        self.win.after(60, self._tick)

    def _on_click(self, ev):
        if len(self.clicks) >= len(self.rows):
            return
        # 画面缩略后的坐标 → 原图坐标
        w = max(1, self.canvas.winfo_width())
        img_w = self._photo.width() if self._photo else w
        scale = (self.frame.shape[1] / img_w) if self._photo else 1.0
        self.clicks.append((ev.x * scale, ev.y * scale))
        self.lbl.config(text=f"点击次数：{len(self.clicks)}/{len(self.rows)}")

    def _reset(self):
        self.clicks.clear()
        self.lbl.config(text="点击次数：0/4")

    def _finish(self):
        if len(self.clicks) < 4:
            messagebox.showwarning("提示", "至少点击 4 个点", parent=self.win)
            return
        try:
            robot = [(float(x.get()), float(y.get())) for x, y in self.rows]
        except ValueError:
            messagebox.showerror("错误", "坐标必须是数字", parent=self.win)
            return
        try:
            H, err = vision.calibrate_homography(self.clicks, robot)
        except Exception as e:
            messagebox.showerror("标定失败", str(e), parent=self.win)
            return
        path = vision.save_homography(H, self.clicks, robot, err, self.app.cfg)
        self.app.H, self.app.H_err = H, err
        self.app.lbl_h.config(text=self.app._h_text())
        self.app.log(f"标定完成：重投影误差 {err:.2f} mm → {path}")
        self.win.destroy()


def run(auto_close_ms=None):
    import tkinter as tk
    cfg = cfgmod.load_config()
    root = tk.Tk()
    app = ScaraApp(root, cfg)
    if auto_close_ms:
        root.after(auto_close_ms, root.destroy)
    root.mainloop()
    return app