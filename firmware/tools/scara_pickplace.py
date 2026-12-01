# -*- coding: utf-8 -*-
"""
scara_pickplace.py — 1/8 缩比 SCARA 自动夹取（Pick & Place）控制端

功能（对应《软件升级与自动夹取改造清单》P2）：
  · 串口控制固件（与 Axis3Test 固件协议 v2 配套，K 指令含 t1..t4 到位握手）
  · Pick & Place 状态机：安全高度 → 抓取 → 夹紧 → 抬升 → 放置 → 松开 → 回安全高度
  · 点位示教：点动对准后一键记录抓取位/放置位，自动保存本地 JSON
  · 运动前校验：工作半径 50~250 mm、关节软限位、z 0~174 mm、安全高度防扫撞
  · GUI（默认）与 CLI（--once / --loop N）两种模式；--sim 离线仿真

用法：
  py -3 firmware/tools/scara_pickplace.py                  # 打开 GUI
  py -3 firmware/tools/scara_pickplace.py --list           # 列出串口
  py -3 firmware/tools/scara_pickplace.py --port COM5 --once
  py -3 firmware/tools/scara_pickplace.py --sim --once     # 仿真自检

运动学约定（与 robot_panel.ps1 一致）：
  底座 θ1 = atan2(Y,X)；大臂 θ2 相对半径方向；r = L1·cosθ2 + L2·cos(θ2+θ3)
  X = r·cosθ1，Y = r·sinθ1。注意 code/ik_scara.py 是绝对杆角约定，不可直接混用。

！上机前必读：
  · J2 底座换算按 3:1 同步带理论值 26.667 步/°，尚未实机复核（M2 2400 应转 90°）。
  · 加速度默认 J1/J2/J4=2000，J3=4000 步/s²；若出现复位，先降回 2000 并检查 5V/24V。
  · 每次上电/复位后位置计数归零，务必先目视对齐零点再勾选"已确认零点"运行。
"""
import argparse
import json
import math
import os
import queue
import sys
import threading
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:          # 允许 --sim 无 pyserial 环境运行部分功能
    serial = None
    list_ports = None

# ================= 标定常量（与 firmware/Axis3Test/User/main.c 单一事实源） =================
CAL = {
    "L1": 150.0, "L2": 100.0,
    # 步/度
    "spd_th1": 9600.0 / 360.0,       # J2 底座：3:1 × 1/16（理论，待 M2 2400 复核）
    "spd_th2": 800.0 / 360.0,        # J1 大臂
    "spd_th3": 800.0 / 360.0,        # J4 小臂
    "spmm_z": 800.0,                 # J3 升降（T8×2，1/8）
    # 软限位（与固件一致）
    "lim_th1": 2300.0 / (9600.0 / 360.0),   # ±86.25°
    "lim_th2": 265.0 / (800.0 / 360.0),     # ±119.25°
    "lim_th3": 265.0 / (800.0 / 360.0),
    "z_min": 0.0, "z_max": 174.0,
    # 关节 → 固件电机轴号（M<n>/V<n>）
    "motor_of": {"th1": 2, "th2": 1, "th3": 4, "z": 3},
    # 每轴物理速度上限（可被 cfg speed_pct 缩放）
    "vmax_th1": 30.0,   # °/s
    "vmax_th2": 31.5,
    "vmax_th3": 31.5,
    "vmax_z": 7.0,      # mm/s（README 实测安全值；面板 10 可试）
    # 默认加速度（步/s²）
    "accel": {1: 2000, 2: 2000, 3: 4000, 4: 2000},
    "r_min": 50.0, "r_max": 250.0,
}

DEFAULT_CFG = {
    "_说明": "抓取/放置点位（mm）与夹取参数；用 GUI『记录』按钮或手工编辑",
    "port": "",
    "speed_pct": 80,
    "z_safe": 60.0,
    "z_pick": 0.0,
    "z_place": 40.0,
    "grab": {"x": 200.0, "y": 0.0},
    "place": {"x": 120.0, "y": 120.0},
    "standby": None,
    "gc_settle_ms": 900,
    "go_settle_ms": 700,
    "loop_pause_ms": 500,
}


def rad(d):
    return d * math.pi / 180.0


def deg(r):
    return r * 180.0 / math.pi


# ================= 运动学（robot_panel 约定） =================
def fk(t1, t2, t3):
    """关节 → 直角：返回 (x, y, r)"""
    r = CAL["L1"] * math.cos(rad(t2)) + CAL["L2"] * math.cos(rad(t2 + t3))
    return r * math.cos(rad(t1)), r * math.sin(rad(t1)), r


def ik_solutions(r):
    """半径 → [(θ2, θ3), ...]（过滤关节软限位）"""
    if r <= 1e-6:
        return []
    c3 = (r * r - CAL["L1"] ** 2 - CAL["L2"] ** 2) / (2.0 * CAL["L1"] * CAL["L2"])
    if c3 > 1.0 or c3 < -1.0:
        return []
    out = []
    for t3 in (-deg(math.acos(c3)), deg(math.acos(c3))):
        if abs(t3) > CAL["lim_th3"]:
            continue
        t2 = -deg(math.atan2(CAL["L2"] * math.sin(rad(t3)),
                             CAL["L1"] + CAL["L2"] * math.cos(rad(t3))))
        if abs(t2) > CAL["lim_th2"]:
            continue
        out.append((t2, t3))
    return out


def ik_cart(x, y, ref=None):
    """直角 → 关节 (θ1, θ2, θ3)，选离 ref 最近的弯肘解；无解返回 None"""
    r = math.hypot(x, y)
    t1 = deg(math.atan2(y, x))
    if abs(t1) > CAL["lim_th1"]:
        return None
    sols = ik_solutions(r)
    if not sols:
        return None
    if ref is None:
        return (t1,) + sols[0]
    r2, r3 = ref[1], ref[2]
    best = min(sols, key=lambda s: abs(s[0] - r2) + abs(s[1] - r3))
    return (t1, best[0], best[1])


def validate_point(x, y, z, ref=None):
    """运动前安全校验：返回 (ok, msg)"""
    r = math.hypot(x, y)
    if r < CAL["r_min"] - 0.5:
        return False, "半径 %.1f mm 小于内边界 %.0f mm" % (r, CAL["r_min"])
    if r > CAL["r_max"] + 0.5:
        return False, "半径 %.1f mm 超过外边界 %.0f mm" % (r, CAL["r_max"])
    if ik_cart(x, y, ref) is None:
        return False, "关节软限位内无解（θ1/θ2/θ3 超限）"
    if not (CAL["z_min"] - 0.01 <= z <= CAL["z_max"] + 0.01):
        return False, "z=%.1f 超出 %.0f~%.0f mm" % (z, CAL["z_min"], CAL["z_max"])
    return True, ""


def validate_sequence(cfg):
    """整段 Pick & Place 配置校验"""
    grab = cfg.get("grab") or cfg.get("_grab")
    if not grab or "x" not in grab:
        return False, "未记录抓取位（请先示教并『记录抓取位』）"
    place = cfg.get("place")
    if not place or "x" not in place:
        return False, "未记录放置位（请先示教并『记录放置位』）"
    z_safe = float(cfg["z_safe"]); z_pick = float(cfg["z_pick"]); z_place = float(cfg["z_place"])
    ok, msg = validate_point(grab["x"], grab["y"], z_pick)
    if not ok:
        return False, "抓取位无效：" + msg
    ok, msg = validate_point(place["x"], place["y"], z_place)
    if not ok:
        return False, "放置位无效：" + msg
    if z_safe > CAL["z_max"]:
        return False, "z_safe=%.1f 超过 z_max=%.0f" % (z_safe, CAL["z_max"])
    low = max(z_pick, z_place)
    if z_safe < low + 5.0:
        return False, "z_safe=%.1f 距最低点仅 %.1f mm，XY 平移会扫撞物料（要求 ≥ 最低点 +5）" % (z_safe, z_safe - low)
    pct = int(cfg.get("speed_pct", 100))
    if pct < 10 or pct > 100:
        return False, "speed_pct 应在 10~100"
    return True, ""


def load_config(path):
    cfg = dict(DEFAULT_CFG)
    cfg["grab"] = dict(DEFAULT_CFG["grab"])
    cfg["place"] = dict(DEFAULT_CFG["place"])
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            cfg.update(data)
        except Exception as e:
            print("[cfg] 读取失败 %s: %s（使用默认模板）" % (path, e))
    return cfg


def save_config(cfg, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# ================= 固件串口客户端 =================
K_RE = None


def _compile_k_re():
    global K_RE
    import re
    K_RE = re.compile(r"^K (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (\d)\s*$")


_compile_k_re()


class ScaraFirmware(object):
    """串口客户端；sim=True 时使用内部仿真固件（不依赖硬件）。"""

    def __init__(self, log=print, sim=False):
        self.log = log
        self.sim = sim
        self.ser = None
        self.connected = False
        self.state_lock = threading.Lock()
        self.cmd_lock = threading.Lock()
        self.state = {"p": [0, 0, 0, 0], "t": [0, 0, 0, 0], "en": 1, "seq": 0}
        self.err_count = 0
        self.last_err = ""
        self.command_log = []
        self._rx_stop = False
        self._rx_thread = None
        self._sim_thread = None
        self._sim_rate = 40000.0     # 仿真：步/s
        self._last_k_req = 0.0

    # ---------- 连接 ----------
    @staticmethod
    def find_ch340():
        if list_ports is None:
            return None
        for p in list_ports.comports():
            if getattr(p, "vid", None) == 0x1A86 and getattr(p, "pid", None) == 0x7523:
                return p.device
        return None

    @staticmethod
    def list_serial_ports():
        if list_ports is None:
            return []
        return [p.device for p in list_ports.comports()]

    def open(self, port=None):
        if self.sim:
            self.connected = True
            self._rx_stop = False
            self._sim_thread = threading.Thread(target=self._sim_ticker, daemon=True)
            self._sim_thread.start()
            self.log("[SIM] 已连接仿真固件")
            return True
        if serial is None:
            self.log("未安装 pyserial：py -3 -m pip install pyserial")
            return False
        if not port:
            port = self.find_ch340()
        if not port:
            self.log("未找到 CH340 串口，请用 --port 指定")
            return False
        try:
            self.ser = serial.Serial(port, 115200, timeout=0.2, write_timeout=1.0)
        except Exception as e:
            self.log("打开 %s 失败: %s" % (port, e))
            return False
        self.connected = True
        self._rx_stop = False
        try:
            self.ser.reset_input_buffer()
            self.ser.write(b"\r\n")
            time.sleep(0.15)
            self.ser.reset_input_buffer()
        except Exception:
            pass
        self._rx_thread = threading.Thread(target=self._reader, daemon=True)
        self._rx_thread.start()
        self.log("已连接 %s @115200" % port)
        self.send("K")
        return True

    def close(self):
        self._rx_stop = True
        self.connected = False
        if self.sim:
            return
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None

    # ---------- 收发 ----------
    def send(self, cmd, quiet=False):
        if not self.connected:
            return False
        if not quiet:
            self.command_log.append(cmd)
        if self.sim:
            self._sim_exec(cmd)
            return True
        try:
            with self.cmd_lock:
                self.ser.write((cmd + "\r\n").encode("ascii", "replace"))
            return True
        except Exception as e:
            self.log("发送失败 %r: %s" % (cmd, e))
            return False

    def _reader(self):
        buf = b""
        while not self._rx_stop and self.ser is not None:
            try:
                buf += self.ser.read(max(1, self.ser.in_waiting))
            except Exception as e:
                if not self._rx_stop:
                    self.log("串口读取异常: %s" % e)
                break
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._handle_line(line.decode("ascii", "replace").strip())
            now = time.time()
            if now - self._last_k_req > 0.08:
                self._last_k_req = now
                try:
                    with self.cmd_lock:
                        self.ser.write(b"K\r\n")
                except Exception:
                    break

    def _handle_line(self, line):
        if not line:
            return
        m = K_RE.match(line)
        if m:
            with self.state_lock:
                self.state["p"] = [int(m.group(i)) for i in range(1, 5)]
                self.state["t"] = [int(m.group(i)) for i in range(5, 9)]
                self.state["en"] = int(m.group(9))
                self.state["seq"] += 1
            return
        if line.startswith("ERR"):
            self.err_count += 1
            self.last_err = line
            self.log("[固件] " + line)
        elif line.startswith("STAT"):
            self.log("[状态] " + line)
        elif line.startswith(("OK ", "TMC", "[RST]", "SCARA", "SVO", "===")):
            self.log("[固件] " + line)

    # ---------- 位姿 ----------
    def pose(self):
        with self.state_lock:
            p = list(self.state["p"])
        return {
            "th1": p[1] / CAL["spd_th1"],
            "th2": p[0] / CAL["spd_th2"],
            "th3": p[3] / CAL["spd_th3"],
            "z": p[2] / CAL["spmm_z"],
        }

    def cartesian(self):
        ps = self.pose()
        x, y, r = fk(ps["th1"], ps["th2"], ps["th3"])
        return x, y, r, ps["z"]

    def busy(self):
        with self.state_lock:
            return any(self.state["t"])

    def wait_idle(self, timeout=30.0):
        """到位握手：等到 T1..T4 全零（K 行确认，允许短行程已完成）"""
        t0 = time.time()
        with self.state_lock:
            seq0 = self.state["seq"]
        seen_busy = False
        while time.time() - t0 < timeout:
            time.sleep(0.05)
            with self.state_lock:
                t = list(self.state["t"])
                seq = self.state["seq"]
            if any(t):
                seen_busy = True
            elif seq >= seq0 + 2 and (seen_busy or time.time() - t0 > 0.4):
                return True
        return False

    # ---------- 运动 ----------
    def set_accel(self, a_xy=None, a_z=None):
        a_xy = CAL["accel"][1] if a_xy is None else int(a_xy)
        a_z = CAL["accel"][3] if a_z is None else int(a_z)
        self.send("A1 %d" % a_xy)
        self.send("A2 %d" % a_xy)
        self.send("A4 %d" % a_xy)
        self.send("A3 %d" % a_z)

    def _caps(self, pct):
        k = max(10, min(100, int(pct))) / 100.0
        return {
            "th1": CAL["vmax_th1"] * CAL["spd_th1"] * k,
            "th2": CAL["vmax_th2"] * CAL["spd_th2"] * k,
            "th3": CAL["vmax_th3"] * CAL["spd_th3"] * k,
            "z": CAL["vmax_z"] * CAL["spmm_z"] * k,
        }

    def move_joint(self, th1, th2, th3, z, pct=80, wait=True, timeout=None):
        """关节空间多点时间协调移动；返回是否成功到位"""
        lim = {
            "th1": CAL["lim_th1"], "th2": CAL["lim_th2"],
            "th3": CAL["lim_th3"],
        }
        th1 = max(-lim["th1"], min(lim["th1"], th1))
        th2 = max(-lim["th2"], min(lim["th2"], th2))
        th3 = max(-lim["th3"], min(lim["th3"], th3))
        z = max(CAL["z_min"], min(CAL["z_max"], z))

        with self.state_lock:
            p = list(self.state["p"])
        cur = {"th1": p[1] / CAL["spd_th1"], "th2": p[0] / CAL["spd_th2"],
               "th3": p[3] / CAL["spd_th3"], "z": p[2] / CAL["spmm_z"]}
        tgt = {"th1": th1, "th2": th2, "th3": th3, "z": z}
        spd = {"th1": CAL["spd_th1"], "th2": CAL["spd_th2"],
               "th3": CAL["spd_th3"], "z": CAL["spmm_z"]}
        delta = {k: int(round((tgt[k] - cur[k]) * spd[k])) for k in spd}
        if not any(delta.values()):
            return True

        caps = self._caps(pct)
        times = {k: (abs(delta[k]) / caps[k] if delta[k] else 0.0) for k in delta}
        T = max(0.05, max(times.values()))

        err0 = self.err_count
        for k in delta:
            if not delta[k]:
                continue
            v = int(round(abs(delta[k]) / T))
            v = max(20, min(v, int(caps[k]), 15900))
            self.send("V%d %d" % (CAL["motor_of"][k], v))
        for k in delta:
            if delta[k]:
                self.send("M%d %d" % (CAL["motor_of"][k], delta[k]))

        if not wait:
            return True
        if timeout is None:
            timeout = T * 3.0 + 2.0
        ok = self.wait_idle(timeout)
        if not ok:
            self.log("运动超时（%.1fs）" % timeout)
            return False
        if self.err_count > err0:
            self.log("固件拒绝指令: %s" % self.last_err)
            return False
        return True

    def move_cart(self, x, y, z, pct=80, wait=True, timeout=None):
        ps = self.pose()
        ok, msg = validate_point(x, y, z, ref=(ps["th1"], ps["th2"], ps["th3"]))
        if not ok:
            self.log("目标(%s,%s,%s)无效：%s" % (x, y, z, msg))
            return False
        sol = ik_cart(x, y, ref=(ps["th1"], ps["th2"], ps["th3"]))
        if sol is None:
            return False
        return self.move_joint(sol[0], sol[1], sol[2], z, pct=pct, wait=wait, timeout=timeout)

    def gripper_open(self):
        self.send("GO")

    def gripper_close(self):
        self.send("GC")

    def stop(self):
        self.send("S")

    # ---------- 仿真固件 ----------
    def _sim_exec(self, cmd):
        parts = cmd.strip().split()
        if not parts:
            return
        c = parts[0]
        if c.startswith("M") and len(parts) >= 2 and c[1:].isdigit():
            ax = int(c[1:])
            n = int(parts[1])
            if 1 <= ax <= 4:
                with self.state_lock:
                    self.state["t"][ax - 1] = n
        elif c in ("S", "s"):
            with self.state_lock:
                self.state["t"] = [0, 0, 0, 0]
        # V/A/MS/E/W/J/GO/GC/GH/Q 等仅记录，不影响仿真运动

    def _sim_ticker(self):
        dt = 0.02
        while self.connected:
            time.sleep(dt)
            step = self._sim_rate * dt
            with self.state_lock:
                for i in range(4):
                    t = self.state["t"][i]
                    if t == 0:
                        continue
                    move = min(abs(t), int(step))
                    if t > 0:
                        self.state["t"][i] -= move
                        self.state["p"][i] += move
                    else:
                        self.state["t"][i] += move
                        self.state["p"][i] -= move
                self.state["seq"] += 1


# ================= Pick & Place 状态机 =================
def _stop_req(stop_event):
    return stop_event is not None and stop_event.is_set()


def run_pick_place(fw, cfg, log=print, loops=1, zero_confirmed=False, stop_event=None):
    """标准 9 步自动夹取；loops=0 无限循环。返回 True=正常完成，False=中止/失败。"""
    ok, msg = validate_sequence(cfg)
    if not ok:
        log("配置校验失败：" + msg)
        return False
    if not zero_confirmed:
        log("警告：未确认零点。固件位置计数在上电/复位后归零，")
        log("      必须保证当前关节点位与机械零点一致，否则抓取点会整体漂移。")

    grab = cfg["grab"]
    place = cfg["place"]
    z_safe = float(cfg["z_safe"])
    z_pick = float(cfg["z_pick"])
    z_place = float(cfg["z_place"])
    pct = int(cfg.get("speed_pct", 80))
    gc_ms = int(cfg.get("gc_settle_ms", 900))
    go_ms = int(cfg.get("go_settle_ms", 700))
    pause_ms = int(cfg.get("loop_pause_ms", 500))
    standby = cfg.get("standby")

    def abort_if_stopped():
        if _stop_req(stop_event):
            log("已停止（急停/停止按钮）")
            fw.stop()
            return True
        return False

    def move(tag, x, y, z):
        if abort_if_stopped():
            return False
        log("%s → X%.1f Y%.1f Z%.1f" % (tag, x, y, z))
        if not fw.move_cart(x, y, z, pct=pct):
            log("中止：%s 失败" % tag)
            return False
        return True

    def raise_to_safe():
        ps = fw.pose()
        if ps["z"] < z_safe - 0.5:
            if abort_if_stopped():
                return False
            log("抬升至安全高度 Z%.1f" % z_safe)
            if not fw.move_joint(ps["th1"], ps["th2"], ps["th3"], z_safe, pct=pct):
                log("中止：抬升失败")
                return False
        return True

    i = 0
    while loops == 0 or i < loops:
        i += 1
        log("──── 第 %d 轮 ────" % i)
        # Step 1 夹爪展开（回零确认由 zero_confirmed 前置负责）
        if abort_if_stopped():
            return False
        log("[1/9] 夹爪展开 GO")
        fw.gripper_open()
        time.sleep(go_ms / 1000.0)
        # Step 2 抬到安全高度，再平移到抓取点上方
        if not raise_to_safe():
            return False
        if not move("[2/9] 平移至抓取点上方", grab["x"], grab["y"], z_safe):
            return False
        # Step 3 下降至抓取高度
        if not move("[3/9] 下降至抓取高度", grab["x"], grab["y"], z_pick):
            return False
        # Step 4 夹紧并等待
        if abort_if_stopped():
            return False
        log("[4/9] 夹爪闭合 GC，等待 %d ms" % gc_ms)
        fw.gripper_close()
        time.sleep(gc_ms / 1000.0)
        # Step 5 抬升
        if not raise_to_safe():
            return False
        # Step 6 平移至放置点上方
        if not move("[6/9] 平移至放置点上方", place["x"], place["y"], z_safe):
            return False
        # Step 7 下降至放置高度
        if not move("[7/9] 下降至放置高度", place["x"], place["y"], z_place):
            return False
        # Step 8 松开并等待
        if abort_if_stopped():
            return False
        log("[8/9] 夹爪展开 GO，等待 %d ms" % go_ms)
        fw.gripper_open()
        time.sleep(go_ms / 1000.0)
        # Step 9 抬升回安全高度；可选回待机点
        if not raise_to_safe():
            return False
        if standby:
            if not move("[9/9] 返回待机点", standby["x"], standby["y"], standby.get("z", z_safe)):
                return False
        log("第 %d 轮完成" % i)
        if loops == 0 or i < loops:
            t_end = time.time() + pause_ms / 1000.0
            while time.time() < t_end:
                if abort_if_stopped():
                    return False
                time.sleep(0.05)
    log("Pick & Place 结束（共 %d 轮）" % i)
    return True


# ================= GUI =================
def run_gui(cfg, cfg_path, port=None, sim=False, auto_close_ms=None):
    import tkinter as tk
    from tkinter import ttk, messagebox

    logq = queue.Queue()

    def log(msg):
        logq.put("%s  %s" % (time.strftime("%H:%M:%S"), msg))

    fw = ScaraFirmware(log=log, sim=sim)
    stop_event = threading.Event()
    runner = {"thread": None}

    root = tk.Tk()
    root.title("SCARA 自动夹取控制端（Grab/Place）")
    root.geometry("780x720")
    try:
        root.option_add("*Font", ("Microsoft YaHei", 9))
    except Exception:
        pass

    # --- 连接行 ---
    frm = ttk.Frame(root, padding=6)
    frm.pack(fill="x")
    ttk.Label(frm, text="串口").pack(side="left")
    cb_port = ttk.Combobox(frm, width=10, values=ScaraFirmware.list_serial_ports())
    cb_port.pack(side="left", padx=4)
    if port:
        cb_port.set(port)
    elif cfg.get("port"):
        cb_port.set(cfg["port"])
    btn_refresh = ttk.Button(frm, text="刷新", command=lambda: cb_port.configure(values=ScaraFirmware.list_serial_ports()))
    btn_refresh.pack(side="left")
    btn_conn = ttk.Button(frm, text="连接")
    btn_conn.pack(side="left", padx=6)
    lbl_conn = ttk.Label(frm, text="未连接" + ("（仿真）" if sim else ""), foreground="goldenrod")
    lbl_conn.pack(side="left", padx=8)

    # --- 位姿 ---
    frm_pose = ttk.LabelFrame(root, text="当前位置", padding=6)
    frm_pose.pack(fill="x", padx=6, pady=2)
    lbl_pose = ttk.Label(frm_pose, text="θ1  0.0°   θ2  0.0°   θ3  0.0°   z 0.0 mm\nX 0.0  Y 0.0  R 0.0", font=("Consolas", 11))
    lbl_pose.pack(anchor="w")

    # --- 点动 ---
    frm_jog = ttk.LabelFrame(root, text="点动 / 示教（先点动对准，再『记录』）", padding=6)
    frm_jog.pack(fill="x", padx=6, pady=2)
    row1 = ttk.Frame(frm_jog)
    row1.pack(fill="x")
    ttk.Label(row1, text="步长").pack(side="left")
    cb_step = ttk.Combobox(row1, width=8, values=["0.5", "1", "2", "5", "10"], state="readonly")
    cb_step.current(2)
    cb_step.pack(side="left", padx=4)
    ttk.Label(row1, text="°(关节) / mm(z)").pack(side="left")

    def jog(delta, axis):
        if not fw.connected:
            log("未连接")
            return
        if fw.busy():
            log("运动中，请等到位再点动")
            return
        s = float(cb_step.get())
        ps = fw.pose()
        if axis == "th1":
            fw.move_joint(ps["th1"] + delta * s, ps["th2"], ps["th3"], ps["z"], wait=False)
        elif axis == "th2":
            fw.move_joint(ps["th1"], ps["th2"] + delta * s, ps["th3"], ps["z"], wait=False)
        elif axis == "th3":
            fw.move_joint(ps["th1"], ps["th2"], ps["th3"] + delta * s, ps["z"], wait=False)
        else:
            fw.move_joint(ps["th1"], ps["th2"], ps["th3"], ps["z"] + delta * s, wait=False)

    grid = ttk.Frame(frm_jog)
    grid.pack(fill="x", pady=4)
    for name, axis in (("θ1 −", ("th1", -1)), ("θ1 +", ("th1", 1)),
                       ("θ2 −", ("th2", -1)), ("θ2 +", ("th2", 1)),
                       ("θ3 −", ("th3", -1)), ("θ3 +", ("th3", 1)),
                       ("z −", ("z", -1)), ("z +", ("z", 1))):
        ttk.Button(grid, text=name, width=7,
                   command=(lambda a=axis[0], d=axis[1]: jog(d, a))).pack(side="left", padx=2)
    ttk.Button(grid, text="夹爪开 GO", command=lambda: fw.gripper_open()).pack(side="left", padx=(16, 2))
    ttk.Button(grid, text="夹爪合 GC", command=lambda: fw.gripper_close()).pack(side="left", padx=2)

    row2 = ttk.Frame(frm_jog)
    row2.pack(fill="x", pady=2)
    ttk.Label(row2, text="直角目标 X").pack(side="left")
    en_x = ttk.Entry(row2, width=7); en_x.insert(0, "200"); en_x.pack(side="left", padx=2)
    ttk.Label(row2, text="Y").pack(side="left")
    en_y = ttk.Entry(row2, width=7); en_y.insert(0, "0"); en_y.pack(side="left", padx=2)
    ttk.Label(row2, text="Z").pack(side="left")
    en_z = ttk.Entry(row2, width=7); en_z.insert(0, str(cfg["z_safe"])); en_z.pack(side="left", padx=2)

    def goto_xyz():
        if not fw.connected:
            log("未连接")
            return
        if fw.busy():
            log("运动中，请等到位")
            return
        try:
            x, y, z = float(en_x.get()), float(en_y.get()), float(en_z.get())
        except ValueError:
            log("目标输入无效")
            return
        threading.Thread(target=lambda: fw.move_cart(x, y, z, pct=int(cfg.get("speed_pct", 80))), daemon=True).start()

    ttk.Button(row2, text="移动", command=goto_xyz).pack(side="left", padx=8)
    ttk.Button(row2, text="抬到安全高度", command=lambda: threading.Thread(
        target=lambda: fw.move_joint(fw.pose()["th1"], fw.pose()["th2"], fw.pose()["th3"],
                                     float(en_safe.get()), pct=int(cfg.get("speed_pct", 80))),
        daemon=True).start()).pack(side="left")

    # --- 点位与参数 ---
    frm_cfg = ttk.LabelFrame(root, text="点位 / 参数（记录时自动保存 JSON）", padding=6)
    frm_cfg.pack(fill="x", padx=6, pady=2)
    row3 = ttk.Frame(frm_cfg)
    row3.pack(fill="x", pady=2)
    ttk.Label(row3, text="抓取位").pack(side="left")
    lbl_grab = ttk.Label(row3, text="X%.1f Y%.1f" % (cfg["grab"]["x"], cfg["grab"]["y"]) if cfg.get("grab") else "未记录", width=16)
    lbl_grab.pack(side="left")
    ttk.Label(row3, text="放置位").pack(side="left", padx=(12, 0))
    lbl_place = ttk.Label(row3, text="X%.1f Y%.1f" % (cfg["place"]["x"], cfg["place"]["y"]) if cfg.get("place") else "未记录", width=16)
    lbl_place.pack(side="left")

    row4 = ttk.Frame(frm_cfg)
    row4.pack(fill="x", pady=2)
    ttk.Label(row4, text="Z 安全").pack(side="left")
    en_safe = ttk.Entry(row4, width=6); en_safe.insert(0, str(cfg["z_safe"])); en_safe.pack(side="left", padx=2)
    ttk.Label(row4, text="Z 抓取").pack(side="left")
    en_pick = ttk.Entry(row4, width=6); en_pick.insert(0, str(cfg["z_pick"])); en_pick.pack(side="left", padx=2)
    ttk.Label(row4, text="Z 放置").pack(side="left")
    en_place_z = ttk.Entry(row4, width=6); en_place_z.insert(0, str(cfg["z_place"])); en_place_z.pack(side="left", padx=2)
    ttk.Label(row4, text="速度%").pack(side="left")
    en_speed = ttk.Entry(row4, width=5); en_speed.insert(0, str(cfg["speed_pct"])); en_speed.pack(side="left", padx=2)
    var_zero = tk.BooleanVar(value=False)
    ttk.Checkbutton(row4, text="已确认零点", variable=var_zero).pack(side="left", padx=10)

    def current_pose_or_none():
        if not fw.connected:
            log("未连接，无法记录")
            return None
        x, y, r, z = fw.cartesian()
        return x, y, z

    def record(which):
        cur = current_pose_or_none()
        if cur is None:
            return
        x, y, z = cur
        if which == "grab":
            cfg["grab"] = {"x": round(x, 1), "y": round(y, 1)}
            cfg["z_pick"] = round(z, 1)
            en_pick.delete(0, "end"); en_pick.insert(0, str(round(z, 1)))
            lbl_grab.configure(text="X%.1f Y%.1f" % (x, y))
            log("已记录抓取位 X%.1f Y%.1f Z%.1f" % (x, y, z))
        else:
            cfg["place"] = {"x": round(x, 1), "y": round(y, 1)}
            cfg["z_place"] = round(z, 1)
            en_place_z.delete(0, "end"); en_place_z.insert(0, str(round(z, 1)))
            lbl_place.configure(text="X%.1f Y%.1f" % (x, y))
            log("已记录放置位 X%.1f Y%.1f Z%.1f" % (x, y, z))
        sync_cfg_from_ui()
        save_config(cfg, cfg_path)
        log("已保存 %s" % cfg_path)

    row5 = ttk.Frame(frm_cfg)
    row5.pack(fill="x", pady=2)
    ttk.Button(row5, text="记录抓取位", command=lambda: record("grab")).pack(side="left")
    ttk.Button(row5, text="记录放置位", command=lambda: record("place")).pack(side="left", padx=6)

    # --- 运行 ---
    frm_run = ttk.LabelFrame(root, text="自动夹取（Pick & Place）", padding=6)
    frm_run.pack(fill="x", padx=6, pady=2)
    row6 = ttk.Frame(frm_run)
    row6.pack(fill="x", pady=2)

    def sync_cfg_from_ui():
        try:
            cfg["z_safe"] = float(en_safe.get())
            cfg["z_pick"] = float(en_pick.get())
            cfg["z_place"] = float(en_place_z.get())
            cfg["speed_pct"] = int(en_speed.get())
        except ValueError:
            pass

    def start_run(loops):
        if not fw.connected:
            log("未连接")
            return
        if runner["thread"] and runner["thread"].is_alive():
            log("序列运行中")
            return
        sync_cfg_from_ui()
        if not var_zero.get():
            if not messagebox.askyesno("零点未确认",
                                       "固件重启后位置计数已归零，当前姿态是否已与机械零点对齐？\n继续将按『已对齐』处理。"):
                return
        ok, msg = validate_sequence(cfg)
        if not ok:
            messagebox.showerror("配置错误", msg)
            return
        save_config(cfg, cfg_path)
        stop_event.clear()
        fw.set_accel()

        def work():
            run_pick_place(fw, cfg, log=log, loops=loops, zero_confirmed=True, stop_event=stop_event)

        runner["thread"] = threading.Thread(target=work, daemon=True)
        runner["thread"].start()

    ttk.Button(row6, text="▶ 单次", width=10, command=lambda: start_run(1)).pack(side="left")
    ttk.Button(row6, text="▶ 循环", width=10, command=lambda: start_run(0)).pack(side="left", padx=6)
    ttk.Button(row6, text="■ 停止", width=10,
               command=lambda: (stop_event.set(), fw.stop(), log("停止请求"))).pack(side="left")

    # --- 日志 ---
    txt = tk.Text(root, height=14, font=("Consolas", 9))
    txt.pack(fill="both", expand=True, padx=6, pady=4)

    # --- 连接按钮 ---
    def on_connect():
        if fw.connected:
            fw.close()
            btn_conn.configure(text="连接")
            lbl_conn.configure(text="未连接")
            return
        p = cb_port.get().strip() or None
        if fw.open(p):
            btn_conn.configure(text="断开")
            lbl_conn.configure(text="已连接 %s" % (p or "自动发现" + ("（仿真）" if sim else "")))
            cfg["port"] = p or ""
            fw.set_accel()

    btn_conn.configure(command=on_connect)

    def poll():
        while True:
            try:
                line = logq.get_nowait()
            except queue.Empty:
                break
            txt.insert("end", line + "\n")
            txt.see("end")
        if fw.connected:
            x, y, r, z = fw.cartesian()
            ps = fw.pose()
            lbl_pose.configure(text="θ1 %6.1f°   θ2 %6.1f°   θ3 %6.1f°   z %6.1f mm\nX %6.1f   Y %6.1f   R %6.1f"
                               % (ps["th1"], ps["th2"], ps["th3"], z, x, y, r))
        root.after(120, poll)

    root.after(120, poll)
    if sim:
        root.after(200, on_connect)
    if auto_close_ms:
        root.after(int(auto_close_ms), root.destroy)   # 冒烟测试用
    try:
        root.mainloop()
    finally:
        fw.close()


# ================= CLI =================
def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="SCARA 自动夹取控制端（Pick & Place）")
    ap.add_argument("--port", help="串口，如 COM5；缺省自动找 CH340")
    ap.add_argument("--config", default=os.path.join(here, "pick_place_points.json"),
                    help="点位配置文件（默认同目录 pick_place_points.json）")
    ap.add_argument("--list", action="store_true", help="列出串口后退出")
    ap.add_argument("--once", action="store_true", help="CLI：执行单次夹取")
    ap.add_argument("--loop", type=int, default=None, metavar="N", help="CLI：循环 N 次（0=无限）")
    ap.add_argument("--sim", action="store_true", help="离线仿真（不连硬件）")
    ap.add_argument("--speed", type=int, help="覆盖速度百分比 10~100")
    ap.add_argument("--zero-confirmed", action="store_true", help="确认当前已对齐零点")
    ap.add_argument("--gui", action="store_true", help="强制打开 GUI（默认无动作参数时）")
    args = ap.parse_args(argv)

    if serial is None and not args.sim and not args.list:
        print("提示：未安装 pyserial。GUI/串口功能需要：py -3 -m pip install pyserial")

    if args.list:
        ports = ScaraFirmware.list_serial_ports()
        print("串口: " + (", ".join(ports) if ports else "（无）"))
        print("CH340: %s" % (ScaraFirmware.find_ch340() or "未找到"))
        return 0

    cfg = load_config(args.config)
    if args.speed:
        cfg["speed_pct"] = max(10, min(100, args.speed))

    cli = args.once or (args.loop is not None)
    if not cli:
        run_gui(cfg, args.config, port=args.port, sim=args.sim)
        return 0

    fw = ScaraFirmware(log=print, sim=args.sim)
    if not fw.open(args.port):
        return 2
    try:
        fw.set_accel()
        time.sleep(0.3)
        if not args.sim and not fw.wait_idle(2.0):
            print("等待固件状态超时：检查接线/波特率/固件版本（K 指令应回 9 个数字）")
            return 3
        loops = 1 if args.once else args.loop
        ok = run_pick_place(fw, cfg, log=print, loops=loops,
                            zero_confirmed=args.zero_confirmed)
        return 0 if ok else 1
    except KeyboardInterrupt:
        print("\n中断，发送停止")
        fw.stop()
        return 130
    finally:
        fw.close()


if __name__ == "__main__":
    sys.exit(main())