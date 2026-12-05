# -*- coding: utf-8 -*-
"""黑匣子 CSV：连接串口后 ~10 Hz 记录 时间戳 / 四轴脉冲与角度 / 末端 / 夹爪。

列：time, t_s, p1..p4, th1..th3, z_mm, x_mm, y_mm, grip
（th1=底座 J2=p2 换算；th2=大臂 J1=p1 换算；th3=腕部 J4=p4；z=J3=p3）
"""

import csv
import datetime
import os
import threading
import time


class PoseRecorder:
    """同步记录器（单线程写一行，供 GUI 定时器或后台线程调用）。"""

    def __init__(self, cfg, fk_fn):
        self.cal = cfg["cal"]
        self.fk = fk_fn
        self._fh = None
        self._w = None
        self.path = None
        self._lock = threading.Lock()

    def start(self, log_dir, reason="run"):
        os.makedirs(log_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = os.path.join(log_dir, f"scara_{stamp}_{reason}.csv")
        self._fh = open(self.path, "w", newline="", encoding="utf-8")
        self._w = csv.writer(self._fh)
        self._w.writerow(["time", "t_s", "p1", "p2", "p3", "p4",
                          "th1_deg", "th2_deg", "th3_deg", "z_mm", "x_mm", "y_mm", "grip"])
        return self.path

    def log(self, snap, grip="?"):
        if self._w is None:
            return
        c = self.cal
        t1 = snap.pos[0] / c["spd_th2"]   # J1 肘部 -> θ2
        t2 = snap.pos[1] / c["spd_th1"]   # J2 底座 -> θ1
        z = snap.pos[2] / c["spmm_z"]
        t3 = snap.pos[3] / c["spd_th3"]
        try:
            x, y, _phi = self.fk(t2, t1, t3)   # fk_planar(th1=底座, th2=肘部, th3)
        except Exception:
            x = y = float("nan")
        now = time.time()
        with self._lock:
            if self._w is None:
                return
            self._w.writerow([
                datetime.datetime.now().isoformat(timespec="milliseconds"),
                f"{now:.3f}",
                snap.pos[0], snap.pos[1], snap.pos[2], snap.pos[3],
                f"{t1:.2f}", f"{t2:.2f}", f"{t3:.2f}", f"{z:.2f}",
                f"{x:.2f}", f"{y:.2f}", grip,
            ])

    def stop(self):
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.close()
                finally:
                    self._fh = None
                    self._w = None

    @property
    def active(self):
        return self._w is not None


class BlackBoxRecorder(threading.Thread):
    """后台 10 Hz 采样线程。provider() 返回 (snapshot, grip)。"""

    def __init__(self, recorder, provider, rate_hz=10.0):
        super().__init__(name="scara-csv", daemon=True)
        self.recorder = recorder
        self.provider = provider
        self.period = 1.0 / max(1.0, rate_hz)
        self._stop = threading.Event()

    def run(self):
        while not self._stop.is_set():
            try:
                snap, grip = self.provider()
                if snap is not None:
                    self.recorder.log(snap, grip)
            except Exception:
                pass
            self._stop.wait(self.period)

    def stop(self):
        self._stop.set()
        self.join(timeout=1.5)