# -*- coding: utf-8 -*-
"""动作段执行器（可离线测试）。

对每个 AtomicSegment：
  - Z_ONLY / XY_ONLY：逐条下发 serial_cmds（V/A/M），每条等 OK，
    然后等待 P 轮询 T1..T4 全零，才放行下一段（替代固定 Sleep）；
  - GRIP_OPEN / GRIP_CLOSE：发 GO/GC 并等 OK，再按停留时间等待；
  - WAIT：纯延时（可被急停打断）。

急停：link.abort_event 置位后立刻返回 (False, "aborted")，不补发任何指令。
"""

import time

from .link import ScaraError, LinkTimeout, ReplyError


def _sleep_unless_abort(link, seconds, abort_event=None):
    end = time.time() + max(0.0, float(seconds))
    while time.time() < end:
        if link.abort_event.is_set() or (abort_event is not None and abort_event.is_set()):
            return False
        time.sleep(0.03)
    return True


def execute_plan(link, segments, on_event=None, on_grip=None, abort_event=None):
    """同步执行编译后的门字形段列表。

    返回 (ok: bool, detail: str)。
    """
    on_event = on_event or (lambda msg: None)
    on_grip = on_grip or (lambda g: None)

    def aborted():
        return link.abort_event.is_set() or (abort_event is not None and abort_event.is_set())

    try:
        for seg in segments:
            if aborted():
                return False, "aborted"
            on_event(f"▶ {seg.note}")

            if seg.seg_type in ("GRIP_OPEN", "GRIP_CLOSE"):
                cmd = "GO" if seg.seg_type == "GRIP_OPEN" else "GC"
                link.send_ok(cmd, timeout=2.0)
                on_grip("OPEN" if cmd == "GO" else "CLOSE")
                if not _sleep_unless_abort(link, seg.duration_s, abort_event):
                    return False, "aborted"
                continue

            if seg.seg_type == "WAIT":
                if not _sleep_unless_abort(link, seg.duration_s, abort_event):
                    return False, "aborted"
                continue

            # Z_ONLY / XY_ONLY：先全部下发并确认 OK，再统一等到位
            for cmd in seg.serial_cmds:
                link.send_ok(cmd, timeout=3.0)
            timeout = max(10.0, float(seg.duration_s) * 2.5 + 10.0)
            if not link.wait_idle(timeout=timeout, abort_event=link.abort_event):
                return False, "aborted"

        return True, "done"
    except ReplyError as e:
        return False, f"固件拒绝：{e.line}"
    except LinkTimeout as e:
        return False, f"超时：{e}"
    except ScaraError as e:
        return False, f"链路错误：{e}"