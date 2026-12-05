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
        self.stack_roles = None        # Auto-Stack 角色标注（1-抓取 / 2-底座）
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
        self.cb_mode = ttk.Combobox(bar, values=["hsv_red", "bgdiff", "adaptive", "hsv"],
                                    width=10, state="readonly", font=FONT)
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

        self._build_stack_panel(f)
        self._build_jog_bar(f)

    # ---------------------------- 叠放参数面板 ----------------------------
    def _build_stack_panel(self, f):
        st = tk.LabelFrame(f, text="双物块自动叠放 (Auto-Stack)", font=FONT)
        st.pack(fill=tk.X, padx=6, pady=3)
        sc = self.cfg.get("stack", {})
        row = tk.Frame(st)
        row.pack(fill=tk.X, pady=1)
        fields = (("H(mm)", "block_h", 30.0, 5),
                  ("抓取z", "z_pick", 20.0, 5),
                  ("余量", "margin", 1.5, 4),
                  ("安全z", "z_safe", 120.0, 5))
        self._stack_entries = {}
        for txt, key, dflt, w in fields:
            tk.Label(row, text=txt, font=FONT).pack(side=tk.LEFT)
            e = tk.Entry(row, width=w, font=FONT)
            e.insert(0, str(sc.get(key, dflt)))
            e.pack(side=tk.LEFT, padx=(0, 4))
            self._stack_entries[key] = e
        tk.Button(row, text="▶ 一键叠放", font=FONT, bg="#8f8",
                  command=self._auto_stack).pack(side=tk.LEFT, padx=6)
        tk.Label(st, text="流程：前往扫描位拍照 → 双目标(1-抓取/2-底座) → 门字形抓取 → J4 对齐 → 叠放 → 回扫描位",
                 font=FONT, fg="#888", anchor="w").pack(fill=tk.X)

    # ---------------------------- 手动微调栏 ----------------------------
    def _build_jog_bar(self, f):
        bar = tk.LabelFrame(f, text="手动微调 / 标定辅助", font=FONT)
        bar.pack(fill=tk.X, padx=6, pady=3)

        r1 = tk.Frame(bar)
        r1.pack(fill=tk.X, pady=1)
        tk.Button(r1, text="H 回零", font=FONT, bg="#fc6",
                  command=self._send_home).pack(side=tk.LEFT, padx=2)
        tk.Button(r1, text="LS 读限位", font=FONT,
                  command=self._send_ls).pack(side=tk.LEFT, padx=2)
        tk.Button(r1, text="前往扫描位", font=FONT, bg="#8cf",
                  command=self._go_scan_pose).pack(side=tk.LEFT, padx=2)
        tk.Button(r1, text="GO 张开", font=FONT,
                  command=lambda: self._cmd_grip("GO")).pack(side=tk.LEFT, padx=2)
        tk.Button(r1, text="GC 合拢", font=FONT,
                  command=lambda: self._cmd_grip("GC")).pack(side=tk.LEFT, padx=2)

        r2 = tk.Frame(bar)
        r2.pack(fill=tk.X, pady=1)
        tk.Label(r2, text="步长", font=FONT).pack(side=tk.LEFT)
        self.cb_step_ang = ttk.Combobox(r2, values=["1", "5", "15"], width=3,
                                        state="readonly", font=FONT)
        self.cb_step_ang.set("5")
        self.cb_step_ang.pack(side=tk.LEFT)
        tk.Label(r2, text="°", font=FONT).pack(side=tk.LEFT)
        self.cb_step_z = ttk.Combobox(r2, values=["1", "5", "10"], width=3,
                                      state="readonly", font=FONT)
        self.cb_step_z.set("5")
        self.cb_step_z.pack(side=tk.LEFT)
        tk.Label(r2, text="mm ", font=FONT).pack(side=tk.LEFT, padx=(0, 6))
        for key, txt in (("th1", "θ1"), ("th2", "θ2"), ("th3", "θ3")):
            tk.Button(r2, text=txt + "−", font=FONT, width=4,
                      command=lambda k=key: self._jog(k, -1)).pack(side=tk.LEFT, padx=1)
            tk.Button(r2, text=txt + "+", font=FONT, width=4,
                      command=lambda k=key: self._jog(k, +1)).pack(side=tk.LEFT, padx=1)
        tk.Button(r2, text="Z−", font=FONT, width=4,
                  command=lambda: self._jog("z", -1)).pack(side=tk.LEFT, padx=(8, 1))
        tk.Button(r2, text="Z+", font=FONT, width=4,
                  command=lambda: self._jog("z", +1)).pack(side=tk.LEFT, padx=1)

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
                    show = vision.draw_targets(frame, self.targets, self.H, self.stack_roles)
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
        self.stack_roles = None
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
        _th1, _th2, th3, ok = pb.align_th3(t, self.cfg, cur_th3=wrist)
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
        _th1, _th2, th3, _ok = pb.align_th3(t, self.cfg, cur_th3=wrist)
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
        self._play_dry(self.compiled)
        self.log("[Dry-Run] 结束")

    def _play_dry(self, plan):
        try:
            for seg in plan:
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
        except Exception as e:
            self.log(f"[Dry-Run] 异常：{e}")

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
            self.log("H 已启动（Z 找零抬升 → J2/J1 找极限位回 0°；完成后回 OK HOME；S 可急停）")
        except ScaraError as e:
            self.log(f"H 失败：{e}")

    # ============================ 手动微调 / 扫描位 ============================
    def _bg(self, fn):
        """把一次性串口事务丢到后台线程，避免卡 UI。"""
        def wrap():
            try:
                fn()
            except Exception as e:
                self.post(lambda: self.log(f"[后台] {e}"))
        threading.Thread(target=wrap, daemon=True).start()

    def _current_q(self):
        """当前关节角 (th1, th2, th3, z)；未连接时用折臂扫描位代替。"""
        base, elbow, wrist, z, _g, snap = self._snapshot_angles()
        if snap is None:
            return pb.scan_pose(self.cfg)
        return (base, elbow, wrist, z)

    def _exec_items_blocking(self, items, label, z_safe):
        """编译并同步执行一组队列项（供后台线程调用）。失败抛 RuntimeError。"""
        from .executor import execute_plan
        plan = pb.compile_plan(items, self._current_q(), z_safe)
        if not plan:
            self.post(lambda: self.log(f"{label}：已在目标位，无需运动"))
            return
        self.post(lambda: self.log(f"▶ {label}：{len(plan)} 段"))

        def on_grip(g):
            self.grip_state = g

        ok, detail = execute_plan(self.link, plan,
                                  lambda m: self.post(lambda m=m: self.log(m)), on_grip)
        if not ok:
            raise RuntimeError(f"{label} 中止：{detail}")

    def _go_scan_pose(self):
        """折臂扫描位：Z 抬到安全高度 → 水平折臂（底座 θ1=0、肘部外折）→ 降到拍照高度。"""
        if not (self.link and self.link.connected):
            messagebox.showwarning("提示", "未连接串口")
            return
        if self.exec_thread and self.exec_thread.is_alive():
            messagebox.showinfo("提示", "正在运行中")
            return
        self.link.clear_abort()

        def worker():
            try:
                self._exec_items_blocking(pb.move_to_scan_items(self.cfg),
                                          "前往折臂扫描位", float(self.cfg["z_safe"]))
                self.post(lambda: self.log("已到折臂扫描位（底座 θ1=0，肘部外折）"))
            except Exception as e:
                msg = str(e)
                self.post(lambda: self.log(f"前往扫描位失败：{msg}"))

        self.exec_thread = threading.Thread(target=worker, daemon=True)
        self.exec_thread.start()

    def _cmd_grip(self, cmd):
        if not (self.link and self.link.connected):
            self.log("未连接串口，无法控制夹爪")
            return

        def run():
            self.link.send_ok(cmd, timeout=2.0)
            self.grip_state = "OPEN" if cmd == "GO" else "CLOSE"
            self.post(lambda: self.log("夹爪展开 GO" if cmd == "GO" else "夹爪收起 GC"))

        self._bg(run)

    def _jog(self, key, sign):
        """单轴点动：J1↔M1、J2↔M2、Z↔M3、J4↔M4；先做软限位预检再下发。"""
        if not (self.link and self.link.connected):
            self.log("未连接串口，无法点动")
            return
        if self.exec_thread and self.exec_thread.is_alive():
            self.log("正在执行计划，暂停点动")
            return
        cal = self.cfg["cal"]
        spec = {
            "th1": (1, "M2", cal["spd_th1"], -cal["lim_th1"] * cal["spd_th1"],
                    cal["lim_th1"] * cal["spd_th1"], 3.0),
            "th2": (0, "M1", cal["spd_th2"], -cal["lim_th2"] * cal["spd_th2"],
                    cal["lim_th2"] * cal["spd_th2"], 15.0),
            "th3": (3, "M4", cal["spd_th3"], -cal["lim_th3"] * cal["spd_th3"],
                    cal["lim_th3"] * cal["spd_th3"], 15.0),
            "z": (2, "M3", cal["spmm_z"], cal["z_min"] * cal["spmm_z"],
                  cal["z_max"] * cal["spmm_z"], 5.0),
        }[key]
        idx, mcmd, spd, lo, hi, dps = spec
        step = float(self.cb_step_z.get()) if key == "z" else float(self.cb_step_ang.get())
        steps = int(round(sign * step * spd))
        if steps == 0:
            self.log("步长换算为 0 步，忽略")
            return
        snap = self.link.get_snapshot()
        target = snap.pos[idx] + snap.todo[idx] + steps
        if target < int(round(lo)) or target > int(round(hi)):
            self.log(f"点动 {key} 超出软限位（目标 {target} 步，允许 "
                     f"{int(round(lo))}..{int(round(hi))}）")
            return
        vspeed = max(10, min(int(round(dps * spd)), 15000))

        def run():
            self.link.send_ok(f"V{mcmd[1]} {vspeed}", timeout=1.5)
            self.link.send_ok(f"{mcmd} {steps}", timeout=1.5)
            unit = "mm" if key == "z" else "°"
            self.post(lambda: self.log(f"点动 {key} {steps:+d} 步（≈{sign * step:+.0f}{unit}）"))

        self._bg(run)

    # ============================ 双物块自动叠放 ============================
    def _stack_params_from_ui(self):
        """读取并校核叠放参数（写回配置）。返回 (stack dict, geometry dict)。"""
        try:
            vals = {k: float(e.get()) for k, e in self._stack_entries.items()}
        except ValueError:
            raise ValueError("叠放参数 H / 抓取z / 余量 / 安全z 都必须是数字")
        geom = pb.stack_geometry(vals["z_pick"], vals["block_h"], vals["margin"], vals["z_safe"])
        self.cfg.setdefault("stack", {}).update(vals)
        cfgmod.save_config(self.cfg)
        return self.cfg["stack"], geom

    def _auto_stack(self):
        try:
            p, geom = self._stack_params_from_ui()
        except Exception as e:
            messagebox.showerror("叠放参数", str(e))
            return
        if self.camera is None or self.last_frame is None:
            messagebox.showwarning("提示", "先打开相机（叠放流程需要识别两个红色物块）")
            return
        dry = bool(self.var_dry.get())
        if not dry and not (self.link and self.link.connected):
            messagebox.showwarning("提示", "未连接串口（可勾选 Dry-Run 纯仿真）")
            return
        if self.exec_thread and self.exec_thread.is_alive():
            messagebox.showinfo("提示", "正在运行中")
            return
        self.cfg["vision"]["detect_mode"] = self.cb_mode.get()
        self.log(f"Auto-Stack 启动：H={p['block_h']}mm z_pick={p['z_pick']}mm "
                 f"margin={p['margin']}mm z_safe={p['z_safe']}mm → "
                 f"z_place={geom['z_place']:.1f}mm（安全下限 {geom['z_safe_min']:.1f}）")
        self.exec_thread = threading.Thread(target=self._auto_stack_worker,
                                            args=(p, geom, dry), daemon=True)
        self.exec_thread.start()

    def _auto_stack_worker(self, p, geom, dry):
        from .executor import execute_plan
        try:
            # 1) 折臂扫描位拍照（实机）；Dry-Run 直接识别当前画面
            if not dry:
                self.link.clear_abort()
                self._exec_items_blocking(pb.move_to_scan_items(self.cfg),
                                          "前往扫描位拍照", float(self.cfg["z_safe"]))
                time.sleep(0.35)           # 等相机画面/机械臂稳定
            frame = self.last_frame
            if frame is None:
                raise RuntimeError("相机无画面")
            # 2) 双目标识别 + 选源块/底座块 + J4 对齐 + 生成叠放队列
            targets = vision.detect_targets(frame, self.cfg["vision"], self.H, self.background)
            info = pb.stack_plan(targets, self.cfg)
            self.post(lambda: self._show_stack_targets(info, targets))
            # 3) 门字形编译并执行
            init_q = self._current_q()
            plan = pb.compile_plan(info["items"], init_q, float(p["z_safe"]))
            if not plan:
                raise RuntimeError("叠放队列编译为空")
            self.post(lambda: self._twin_show_plan(plan))
            total = sum(s.duration_s for s in plan)
            self.post(lambda: self.log(
                f"叠放计划编译 OK：{len(plan)} 段，预计 {total:.1f}s（Z/XY 严格分时）"))
            if dry:
                self.dry_abort.clear()
                self._play_dry(plan)
                self.post(lambda: self.log("[Dry-Run] 叠放演练结束"))
                return

            def on_grip(g):
                self.grip_state = g

            ok, detail = execute_plan(self.link, plan,
                                      lambda m: self.post(lambda m=m: self.log(m)), on_grip)
            if ok:
                self.post(lambda: self.log("✅ 叠放完成（已回扫描位）"))
            else:
                self.post(lambda: self.log(f"叠放中止：{detail}"))
        except Exception as e:
            msg = str(e)
            self.post(lambda: self.log(f"叠放失败：{msg}"))

    def _show_stack_targets(self, info, targets):
        self.targets = targets
        self.stack_roles = [None] * len(targets)
        for i, t in enumerate(targets):
            if t is info["pick"]:
                self.stack_roles[i] = "抓取"
            elif t is info["base"]:
                self.stack_roles[i] = "底座"
        self.show_overlay = True
        self.lb_targets.delete(0, tk.END)
        for i, t in enumerate(targets, 1):
            role = self.stack_roles[i - 1]
            self.lb_targets.insert(tk.END, (f"{i}-{role} " if role else f"#{i} ") + str(t))
        pick, base = info["pick"], info["base"]
        self.log(f"双目标：1-抓取 ({pick.x:.1f},{pick.y:.1f}) θ3={info['th3_pick']:.1f}°；"
                 f"2-底座 ({base.x:.1f},{base.y:.1f}) θ3={info['th3_base']:.1f}°；"
                 f"z_place={info['z_place']:.1f} mm")
        if not info["angles_ok"]:
            self.log("警告：θ3 对齐候选超出腕部软限位，上机前请人工核对/调整扫描位")

    def _twin_show_plan(self, plan):
        self.twin.set_plan(plan)
        self.twin.clear_actual()
        self.twin.redraw()


class CalibDialog:
    """四点单应性标定向导：表格给已知机械臂坐标，画面上按顺序点击对应像素。"""

    def __init__(self, app: ScaraApp):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("四点手眼标定（像素 → 机械臂 mm）")
        self.win.geometry("900x680")
        self.clicks = []

        tip = tk.Label(self.win, font=FONT, anchor="w", justify="left",
                       text="① 用下方『点动 / 前往扫描位』把机械臂移到抓取区一个角，降 Z 让夹爪正对红块顶面中心；\n"
                            "② 点『记录当前』把当前末端 (X,Y) 填入该点（人手把红块对准夹爪正下方即可）；\n"
                            "③ 换 4 个位置重复；④ 点『前往扫描位』（固定底座 θ1=0 拍照），\n"
                            "⑤ 在画面按与表格相同的顺序点击各红块顶面中心。")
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

        rec = tk.Frame(self.win)
        rec.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(rec, text="记录当前末端(X,Y)到：", font=FONT).pack(side=tk.LEFT)
        for i in range(4):
            tk.Button(rec, text=f"点{i + 1}", font=FONT, width=4,
                      command=lambda i=i: self._record_current(i)).pack(side=tk.LEFT, padx=2)
        tk.Button(rec, text="前往扫描位", font=FONT, bg="#8cf",
                  command=self.app._go_scan_pose).pack(side=tk.LEFT, padx=10)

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

    def _record_current(self, i):
        """把当前位姿的正解末端 (X,Y) 填入第 i 个标定点。"""
        base, elbow, wrist, _z, _g, snap = self.app._snapshot_angles()
        if snap is None:
            messagebox.showwarning("提示", "未连接串口，读不到当前位姿", parent=self.win)
            return
        x, y, _phi = pb.gp.fk_planar(base, elbow, wrist)
        e_x, e_y = self.rows[i]
        e_x.delete(0, tk.END)
        e_x.insert(0, f"{x:.1f}")
        e_y.delete(0, tk.END)
        e_y.insert(0, f"{y:.1f}")
        self.app.log(f"标定点{i + 1}：记录当前末端 ({x:.1f}, {y:.1f}) mm")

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