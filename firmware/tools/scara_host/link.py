# -*- coding: utf-8 -*-
"""串口链路：后台读线程 + 回复匹配 + 到位握手 + 急停。

协议要点（固件 main.c）：
  - 每条指令以 \\r\\n 结尾；M/G/V/A/E/S 等返回 "OK ..." 或 "ERR ..."；
  - P 指令返回 "STAT P1=.. T1=.. EN=.. V=.."，不做 OK 回复（轮询式）；
  - K 指令返回 "K p1 p2 p3 p4 en"（约 20 字符，供 10Hz 显示）；
  - 到位判据：发 M/G 后先确认 OK，再轮询 P 直到 T1..T4 全零，才放行下一步。

安全约束：急停只发 "S" 停轴，绝不再向固件补发 GO 松爪逻辑。
"""

import re
import threading
import time

import serial  # pyserial

_RE_K = re.compile(r"^K\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(\d)")
_RE_STAT = re.compile(
    r"^STAT\s+P1=(-?\d+)\s+P2=(-?\d+)\s+P3=(-?\d+)\s+P4=(-?\d+)\s+"
    r"T1=(-?\d+)\s+T2=(-?\d+)\s+T3=(-?\d+)\s+T4=(-?\d+)\s+EN=(\d)"
)


class ScaraError(Exception):
    """上位机链路/协议错误基类。"""


class LinkTimeout(ScaraError):
    """等待回复或到位超时。"""


class ReplyError(ScaraError):
    """固件返回 ERR ...。"""

    def __init__(self, line):
        super().__init__(line)
        self.line = line


class Snapshot:
    """固件状态快照（K / P 帧解析结果）。"""

    __slots__ = ("pos", "todo", "en", "t", "updated", "ver")

    def __init__(self):
        self.pos = [0, 0, 0, 0]        # 脉冲（带步）：p1=J1 p2=J2 p3=Z p4=J4
        self.todo = [0, 0, 0, 0]       # 剩余步数 T1..T4
        self.en = 1
        self.t = 0.0                   # 最近一次更新时刻（time.time()）
        self.updated = False
        self.ver = 0                   # 更新计数（握手判新鲜用）

    def copy(self):
        s = Snapshot()
        s.pos = list(self.pos)
        s.todo = list(self.todo)
        s.en = self.en
        s.t = self.t
        s.updated = self.updated
        s.ver = self.ver
        return s

    def idle(self, axes=None):
        if axes is None:
            return all(t == 0 for t in self.todo)
        return all(self.todo[a] == 0 for a in axes)


class SerialLink:
    """串口链路对象。

    stream 可注入（测试用假串口）；为 None 时 connect(port) 打开真实串口。
    """

    def __init__(self, port=None, baud=115200, poll_ms=90, stream=None):
        self.baud = baud
        self.poll_ms = poll_ms
        self._stream = stream
        self._owns_stream = stream is None
        self._rx_thread = None
        self._running = False
        self._lock = threading.Lock()            # 串行化事务（send + 等 OK）
        self._cv = threading.Condition()         # 回复/状态到达通知
        self._replies = []                       # 尚未消费的 OK/ERR 行
        self._lines = []                         # 其他横幅/未知行（调试）
        self._snap = Snapshot()
        self._abort = threading.Event()
        self._last_err = None

    # ------------------------------------------------------------------ 连接
    def connect(self, port):
        if self._stream is None:
            self._stream = serial.Serial(port, self.baud, timeout=0.1)
            self._owns_stream = True
        self._running = True
        self._rx_thread = threading.Thread(target=self._rx_loop, name="scara-rx", daemon=True)
        self._rx_thread.start()
        return self

    @property
    def connected(self):
        return self._running and self._stream is not None

    def close(self):
        self._running = False
        try:
            if self._rx_thread is not None:
                self._rx_thread.join(timeout=1.5)
        except RuntimeError:
            pass
        try:
            if self._stream is not None and self._owns_stream:
                self._stream.close()
        except Exception:
            pass
        self._stream = None
        with self._cv:
            self._cv.notify_all()

    # ------------------------------------------------------------------ 收发
    def _write(self, text):
        if self._stream is None:
            raise ScaraError("串口未连接")
        data = (text + "\r\n").encode("ascii", "ignore")
        with self._lock:
            self._stream.write(data)

    def _rx_loop(self):
        buf = b""
        while self._running and self._stream is not None:
            try:
                chunk = self._stream.readline()
            except Exception as e:      # 串口拔出等
                self._last_err = e
                break
            if not chunk:
                continue
            buf += chunk
            if not buf.endswith(b"\n") and len(buf) < 256:
                continue
            line = buf.decode("ascii", "ignore").strip()
            buf = b""
            if line:
                self._dispatch(line)
        with self._cv:
            self._cv.notify_all()

    def _dispatch(self, line):
        m = _RE_K.match(line)
        if m:
            p = [int(m.group(i)) for i in range(1, 5)]
            with self._cv:
                self._snap.pos = p
                self._snap.en = int(m.group(5))
                self._snap.t = time.time()
                self._snap.updated = True
                self._snap.ver += 1
                self._cv.notify_all()
            return
        m = _RE_STAT.match(line)
        if m:
            g = [int(m.group(i)) for i in range(1, 9)]
            with self._cv:
                self._snap.pos = g[0:4]
                self._snap.todo = g[4:8]
                self._snap.en = int(m.group(9))
                self._snap.t = time.time()
                self._snap.updated = True
                self._snap.ver += 1
                self._cv.notify_all()
            return
        if line.startswith("OK") or line.startswith("ERR"):
            with self._cv:
                self._replies.append(line)
                self._cv.notify_all()
            return
        with self._cv:
            self._lines.append(line)
            self._cv.notify_all()

    def pop_banner_lines(self):
        with self._cv:
            out = list(self._lines)
            self._lines.clear()
            return out

    # ------------------------------------------------------------------ 事务
    def send_ok(self, cmd, timeout=2.0):
        """发送指令并等待 OK/ERR 回复（串行化，避免多线程交错事务）。

        P / K 为轮询指令，不产生 OK，请走 poll_*()。
        """
        deadline = time.time() + timeout
        with self._lock:                       # 同一时刻只允许一个事务
            with self._cv:
                self._replies.clear()          # 丢弃历史未消费回复
            data = (cmd + "\r\n").encode("ascii", "ignore")
            if self._stream is None:
                raise ScaraError("串口未连接")
            self._stream.write(data)
            with self._cv:
                while True:
                    while self._replies:
                        line = self._replies.pop(0)
                        if line.startswith("OK"):
                            return line
                        raise ReplyError(line)
                    remain = deadline - time.time()
                    if remain <= 0:
                        raise LinkTimeout(f"等待回复超时: {cmd}")
                    self._cv.wait(remain)

    def poll_k(self):
        """发 K（不等待回复）；结果由读线程写入快照。"""
        self._write("K")

    def poll_p(self):
        """发 P（不等待回复）；STAT 帧由读线程解析。"""
        self._write("P")

    def get_snapshot(self):
        with self._cv:
            return self._snap.copy()

    def wait_idle(self, timeout=30.0, axes=None, abort_event=None):
        """到位握手：发 P 轮询，直到「新鲜」STAT 帧的 T1..T4 全零。

        - 每 poll_ms 发一次 P（默认 90ms，符合 80~100ms 规格）；
        - 只认本轮 P 之后到达的 STAT（快照版本号变化），避免把发 M 前的
          旧 T=0 当成已到位（提前放行下一个动作）；
        - abort_event / 内部急停标志置位立刻返回 False；
        - 超时抛 LinkTimeout，不死等。
        """
        deadline = time.time() + timeout
        interval = max(0.02, self.poll_ms / 1000.0)
        while True:
            if abort_event is not None and abort_event.is_set():
                return False
            if self._abort.is_set():
                return False
            with self._cv:
                ver0 = self._snap.ver
            self.poll_p()
            end_wait = time.time() + interval
            with self._cv:
                while self._snap.ver == ver0 and time.time() < end_wait:
                    self._cv.wait(min(0.02, max(0.0, end_wait - time.time())))
                fresh = self._snap.ver != ver0
                idle = fresh and self._snap.idle(axes)
            if idle:
                return True
            if time.time() > deadline:
                raise LinkTimeout("到位握手超时（T 未归零）")

    def wait_ok_replies_drain(self, timeout=0.3):
        """吞掉残留回复（一次性用，如连接后横幅）。"""
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(0.02)
        with self._cv:
            self._replies.clear()

    # ------------------------------------------------------------------ 安全
    def estop(self):
        """急停：只发 S 停轴。绝不在此后自动补发 GO（防止半空掉落物料）。

        直接写串口、不排队等事务锁，保证急停指令最先到达 1ms 节拍。
        """
        self._abort.set()
        try:
            if self._stream is not None:
                self._stream.write(b"S\r\n")
        except Exception:
            pass

    def clear_abort(self):
        self._abort.clear()

    @property
    def abort_event(self):
        return self._abort


def list_ports():
    """枚举串口（只列 USB 串口设备，CH340 的 VID:PID 优先排序）。"""
    out = []
    try:
        from serial.tools import list_ports as lp
        for p in lp.comports():
            desc = p.description or ""
            hwid = p.hwid or ""
            is_usb = ("USB" in hwid.upper()) or ("CH340" in desc.upper())
            if is_usb:
                out.append((p.device, desc or p.device, hwid))
    except Exception:
        pass
    return out