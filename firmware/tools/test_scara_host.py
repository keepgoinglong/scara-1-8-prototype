# -*- coding: utf-8 -*-
"""scara_host 离线单元测试（不连真机、不连相机）。

覆盖交付要求：
  1) 单应性映射（四点标定精度）；
  2) 动作队列 Z/XY 严格互斥（门字形编译）；
  3) 串口状态机：OK 确认 / 新鲜 STAT 到位握手 / 超时无死锁 / 急停只发 S。

运行：py -3 firmware\\tools\\test_scara_host.py -v
"""

import copy
import csv
import os
import queue
import sys
import tempfile
import threading
import time
import unittest

import numpy as np

_TOOLS = os.path.dirname(os.path.abspath(__file__))
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

from scara_host import config as cfgmod          # noqa: E402
from scara_host import vision                    # noqa: E402
from scara_host import planner_bridge as pb      # noqa: E402
from scara_host.link import SerialLink, LinkTimeout, ReplyError, Snapshot  # noqa: E402
from scara_host.recorder import PoseRecorder     # noqa: E402
from scara_host.executor import execute_plan     # noqa: E402


# ====================================================================
# 假固件：完整模拟 main.c 的 M / P / K / S / GO / GC / LS / H 协议
# ====================================================================
class FakeFirmware:
    def __init__(self, stuck=False, polls_to_finish=2):
        self.lock = threading.Lock()
        self.out = queue.Queue()
        self.cmds = []
        self.todo = [0, 0, 0, 0]
        self.pos = [0, 0, 0, 0]
        self.stuck = stuck                  # True = 永远走不完（模拟卡死/丢步）
        self.polls_to_finish = polls_to_finish
        self._ticks = 0

    # -- 串口接口 --
    def write(self, data):
        text = data.decode("ascii", "ignore")
        for raw in text.replace("\r", "").split("\n"):
            if raw.strip():
                with self.lock:
                    self.cmds.append(raw.strip())
                self._exec(raw.strip())

    def readline(self):
        try:
            return self.out.get(timeout=0.01)
        except queue.Empty:
            return b""

    def close(self):
        pass

    # -- 固件行为 --
    def _emit(self, s):
        self.out.put((s + "\r\n").encode("ascii"))

    def _exec(self, cmd):
        if cmd.startswith("M") and len(cmd) > 1 and cmd[1].isdigit():
            ax = int(cmd[1]) - 1
            val = int(cmd.split()[1])
            with self.lock:
                self.todo[ax] += val
                self._ticks = 0
            self._emit(f"OK {cmd}")
        elif cmd == "P":
            with self.lock:
                if not self.stuck and any(self.todo):
                    self._ticks += 1
                    if self._ticks >= self.polls_to_finish:
                        for i, t in enumerate(self.todo):
                            if t:
                                self.pos[i] += t
                                self.todo[i] = 0
                p = list(self.pos)
                t = list(self.todo)
            self._emit("STAT P1={} P2={} P3={} P4={} T1={} T2={} T3={} T4={} EN=1 V=2000"
                       .format(*p, *t))
        elif cmd == "K":
            with self.lock:
                p = list(self.pos)
            self._emit("K {} {} {} {} 1".format(*p))
        elif cmd in ("S", "s"):
            with self.lock:
                self.todo = [0, 0, 0, 0]
            self._emit("OK stop")
        elif cmd.split()[0] in ("GO", "GC", "GH"):
            self._emit("OK " + cmd)
        elif cmd == "LS":
            self._emit("LS Z=0 J2=0 J1=0")
        elif cmd == "H":
            self._emit("OK HOME START (Z coarse -> fine -> lift, then J2)")
        elif cmd.startswith("V") or cmd.startswith("A") or cmd.startswith("E"):
            self._emit("OK " + cmd)
        else:
            self._emit("ERR cmd")


def make_link(fw):
    link = SerialLink(port="FAKE", stream=fw, poll_ms=40)
    link.connect("FAKE")
    time.sleep(0.05)          # 等读线程起来
    return link


# ====================================================================
# 1) 串口状态机
# ====================================================================
class TestLink(unittest.TestCase):
    def setUp(self):
        self.fw = FakeFirmware()
        self.link = make_link(self.fw)

    def tearDown(self):
        self.link.close()

    def test_send_ok(self):
        self.assertEqual(self.link.send_ok("A 1200"), "OK A 1200")
        self.assertEqual(self.link.send_ok("M2 400"), "OK M2 400")

    def test_err_reply_raises(self):
        with self.assertRaises(ReplyError) as ctx:
            self.link.send_ok("BADCMD")
        self.assertIn("ERR", ctx.exception.line)

    def test_wait_idle_ok(self):
        self.link.send_ok("M2 400")
        self.assertTrue(self.link.wait_idle(timeout=3.0))
        # 等到的必须是「走完」的新鲜状态：位置已累计 400 步、T 归零
        snap = self.link.get_snapshot()
        self.assertEqual(snap.pos[1], 400)
        self.assertEqual(snap.todo, [0, 0, 0, 0])

    def test_wait_idle_stale_snapshot_no_false_positive(self):
        """旧快照 T=0 不能提前放行：先造一个全零快照，再发永不走完的 M。"""
        self.fw.stuck = True
        self.link.poll_k()
        time.sleep(0.1)
        self.link.send_ok("M2 500")
        t0 = time.time()
        with self.assertRaises(LinkTimeout):
            self.link.wait_idle(timeout=0.6)
        self.assertLess(time.time() - t0, 2.0)   # 有界，不死锁

    def test_wait_idle_abort_returns_false(self):
        self.fw.stuck = True
        self.link.send_ok("M2 500")
        threading.Timer(0.1, self.link.abort_event.set).start()
        t0 = time.time()
        self.assertFalse(self.link.wait_idle(timeout=5.0))
        self.assertLess(time.time() - t0, 2.0)

    def test_estop_sends_S_only(self):
        self.link.estop()
        time.sleep(0.1)
        self.assertIn("S", self.fw.cmds)
        # 急停后绝不允许自动补发 GO
        self.assertFalse(any(c.startswith("GO") for c in self.fw.cmds))


# ====================================================================
# 2) 视觉：单应性 / 识别 / J4 对齐
# ====================================================================
class TestVision(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(cfgmod.DEFAULT_CONFIG)
        self.vcfg = self.cfg["vision"]

    def test_homography_exact_four_points(self):
        img = [(100, 100), (700, 100), (100, 500), (700, 500)]
        robot = [(x * 0.25 + 10.0, y * 0.25 + 20.0) for x, y in img]
        H, err = vision.calibrate_homography(img, robot)
        self.assertLess(err, 1e-6)
        x, y = vision.transform_point(H, 400, 300)
        self.assertAlmostEqual(x, 0.25 * 400 + 10.0, places=6)
        self.assertAlmostEqual(y, 0.25 * 300 + 20.0, places=6)

    def test_homography_too_few_points(self):
        with self.assertRaises(ValueError):
            vision.calibrate_homography([(0, 0), (1, 1), (2, 2)],
                                        [(0, 0), (1, 1), (2, 2)])

    def _synthetic_rect_frame(self):
        img = np.zeros((600, 800, 3), dtype=np.uint8)
        rect = ((400.0, 300.0), (160.0, 90.0), 25.0)
        box = vision.cv2.boxPoints(rect).astype(np.int32)
        vision.cv2.fillPoly(img, [box], (255, 255, 255))
        return img

    def test_detect_rotated_rect(self):
        img = self._synthetic_rect_frame()
        bg = np.zeros_like(img)
        H = np.array([[0.25, 0, 10], [0, 0.25, 20], [0, 0, 1]], dtype=np.float64)
        vcfg = self.vcfg
        vcfg["detect_mode"] = "bgdiff"
        vcfg["bg_thresh"] = 30
        targets = vision.detect_targets(img, vcfg, H=H, background=bg)
        self.assertEqual(len(targets), 1)
        t = targets[0]
        # 中心：400,300 px → (110, 95) mm
        self.assertAlmostEqual(t.x, 110.0, delta=2.0)
        self.assertAlmostEqual(t.y, 95.0, delta=2.0)
        # 尺寸：160×90 px × 0.25 → 40×22.5 mm
        self.assertAlmostEqual(t.long_mm, 40.0, delta=1.5)
        self.assertAlmostEqual(t.short_mm, 22.5, delta=1.5)
        # 短边方向 ≈ 25°+90° = 115° → 归一化 -65°
        self.assertAlmostEqual(t.angle_deg, -65.0, delta=3.0)
        # 夹爪开口校验（22.5 <= 30）
        self.assertTrue(t.width_ok)

    def test_detect_area_filter(self):
        img = self._synthetic_rect_frame()
        img[500:505, 50:55] = 255          # 5×5 噪点，应被面积过滤
        vcfg = dict(self.vcfg)
        vcfg["detect_mode"] = "bgdiff"
        targets = vision.detect_targets(img, vcfg, H=None,
                                        background=np.zeros_like(img))
        self.assertEqual(len(targets), 1)

    def test_suggested_th3_alignment(self):
        th3, ok = vision.suggested_th3(30.0, 0.0, 10.0, self.cfg, cur_th3=0.0)
        self.assertTrue(ok)
        self.assertAlmostEqual(th3, 20.0, places=6)

    def test_suggested_th3_symmetric_candidate(self):
        # 目标朝向 170°：候选 +170°（超 ±119° 限位）与 -10°（合法且对称）
        th3, ok = vision.suggested_th3(170.0, 0.0, 0.0, self.cfg, cur_th3=-5.0)
        self.assertTrue(ok)
        self.assertAlmostEqual(th3, -10.0, places=6)

    def test_hsv_red_preset_dual_interval(self):
        """红色双区间预设：亮红检出，灰白干扰（低饱和）不误检。"""
        img = np.zeros((480, 640, 3), dtype=np.uint8)
        img[140:340, 240:400] = (0, 0, 220)        # 亮红块（BGR）
        img[50:90, 50:130] = (200, 200, 200)       # 灰白干扰块
        vcfg = copy.deepcopy(self.cfg["vision"])
        vcfg["detect_mode"] = "hsv_red"
        targets = vision.detect_targets(img, vcfg, H=None)
        self.assertEqual(len(targets), 1)
        self.assertAlmostEqual(targets[0].u, 320.0, delta=3.0)
        self.assertAlmostEqual(targets[0].v, 240.0, delta=3.0)


# ====================================================================
# 3) 门字形编译：Z / XY 严格互斥
# ====================================================================
class TestPlannerBridge(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(cfgmod.DEFAULT_CONFIG)
        pb.apply_cal(self.cfg)

    def _build_demo_queue(self):
        return [
            pb.make_move(label="回起点上方", x=180.0, y=-70.0, z=90.0),
            pb.make_grip("GRIP_OPEN", wait_ms=600),
            pb.make_move(label="抓取点 A", x=170.0, y=80.0, z=25.0),
            pb.make_grip("GRIP_CLOSE", wait_ms=900),
            pb.make_move(label="放置点 B", x=90.0, y=150.0, z=30.0),
            pb.make_grip("GRIP_OPEN", wait_ms=600),
            pb.make_move(label="回到起点 S", x=180.0, y=-70.0, z=90.0),
        ]

    def test_z_xy_strict_exclusion(self):
        plan = pb.compile_plan(self._build_demo_queue(),
                               init_q=(0.0, -30.0, 0.0, 60.0), z_safe=120.0)
        self.assertGreater(len(plan), 3)
        has_xy = has_z = False
        for seg in plan:
            if seg.seg_type == "Z_ONLY":
                has_z = True
                self.assertFalse([c for c in seg.serial_cmds
                                  if c.startswith(("M1", "M2", "M4"))],
                                 f"Z 段混入水平指令: {seg.note}")
                self.assertTrue(any(c.startswith("M3") for c in seg.serial_cmds))
                self.assertGreater(len(seg.preview_samples), 1)
            elif seg.seg_type == "XY_ONLY":
                has_xy = True
                self.assertFalse([c for c in seg.serial_cmds
                                  if c.startswith("M3")],
                                 f"XY 段混入 Z 指令: {seg.note}")
                self.assertTrue(any(c.startswith(("M1", "M2", "M4"))
                                    for c in seg.serial_cmds))
                self.assertGreater(len(seg.preview_samples), 1)
        self.assertTrue(has_z and has_xy, "示例队列应同时包含 Z 段与 XY 段")

    def test_gate_shape_raises_above_safe(self):
        # 目标低于安全高度时必须先有抬升段，再水平段，再下降段
        plan = pb.compile_plan([pb.make_move(label="低点", x=150.0, y=0.0, z=20.0)],
                               init_q=(0.0, 0.0, 0.0, 10.0), z_safe=120.0)
        types = [s.seg_type for s in plan]
        self.assertEqual(types[:3], ["Z_ONLY", "XY_ONLY", "Z_ONLY"])

    def test_queue_roundtrip(self):
        items = self._build_demo_queue()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "q.json")
            pb.save_queue(path, items, (1.0, 2.0, 3.0, 4.0), 120.0)
            items2, init_q, z_safe = pb.load_queue(path)
        self.assertEqual(len(items), len(items2))
        self.assertEqual(items2[0]["x"], 180.0)
        self.assertEqual(items2[1]["kind"], "GRIP_OPEN")
        self.assertAlmostEqual(z_safe, 120.0)
        self.assertEqual(init_q, (1.0, 2.0, 3.0, 4.0))


# ====================================================================
# 4) 执行器：整段门字形跑通 + 急停中止（无死锁）
# ====================================================================
class TestExecutor(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(cfgmod.DEFAULT_CONFIG)
        pb.apply_cal(self.cfg)
        self.fw = FakeFirmware()
        self.link = make_link(self.fw)

    def tearDown(self):
        self.link.close()

    def _plan(self):
        q = [
            pb.make_move(label="起点上方", x=180.0, y=-70.0, z=90.0),
            pb.make_grip("GRIP_OPEN", wait_ms=100),
            pb.make_move(label="抓取点", x=170.0, y=80.0, z=25.0),
            pb.make_grip("GRIP_CLOSE", wait_ms=100),
            pb.make_move(label="放置点", x=90.0, y=150.0, z=30.0),
            pb.make_grip("GRIP_OPEN", wait_ms=100),
        ]
        return pb.compile_plan(q, init_q=(0.0, -30.0, 0.0, 60.0), z_safe=120.0)

    def test_full_plan_handshake(self):
        events = []
        grips = []
        ok, detail = execute_plan(self.link, self._plan(),
                                  on_event=events.append, on_grip=grips.append)
        self.assertTrue(ok, detail)
        self.assertEqual(detail, "done")
        self.assertGreater(len(events), 4)
        self.assertIn("OPEN", grips)
        self.assertIn("CLOSE", grips)
        # 全部段跑完后轴线必须已停稳
        self.assertEqual(self.link.get_snapshot().todo, [0, 0, 0, 0])
        # 指令确实已下发
        self.assertTrue(any(c.startswith("M3") for c in self.fw.cmds))
        self.assertTrue(any(c.startswith("GO") for c in self.fw.cmds))

    def test_estop_aborts_without_deadlock(self):
        plan = self._plan() + self._plan() + self._plan()
        threading.Timer(0.15, self.link.estop).start()
        t0 = time.time()
        ok, detail = execute_plan(self.link, plan)
        self.assertFalse(ok)
        self.assertEqual(detail, "aborted")
        self.assertLess(time.time() - t0, 5.0)


# ====================================================================
# 5) 黑匣子 CSV
# ====================================================================
class TestRecorder(unittest.TestCase):
    def test_csv_columns_and_values(self):
        cfg = copy.deepcopy(cfgmod.DEFAULT_CONFIG)
        rec = PoseRecorder(cfg, fk_fn=lambda th1, th2, th3: (th1 * 2.0, th2 * 3.0, 0.0))
        with tempfile.TemporaryDirectory() as d:
            path = rec.start(d, "test")
            snap = Snapshot()
            snap.pos = [11, 133, 32000, 22]
            rec.log(snap, "OPEN")
            rec.stop()
            with open(path, "r", encoding="utf-8") as f:
                rows = list(csv.reader(f))
        self.assertEqual(rows[0][0], "time")
        self.assertEqual(rows[0][-1], "grip")
        row = rows[1]
        c = cfg["cal"]
        th2 = 11 / c["spd_th2"]
        th1 = 133 / c["spd_th1"]
        self.assertAlmostEqual(float(row[6]), round(th2, 2), delta=0.02)
        self.assertAlmostEqual(float(row[7]), round(th1, 2), delta=0.02)
        self.assertAlmostEqual(float(row[9]), 10.0, delta=0.01)   # z=32000/3200
        self.assertAlmostEqual(float(row[10]), th1 * 2.0, delta=0.02)
        self.assertEqual(row[-1], "OPEN")


# ====================================================================
# 6) Auto-Stack：叠放几何 / 双目标选择 / J4 对齐 / 门字形互斥
# ====================================================================
class TestAutoStack(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(cfgmod.DEFAULT_CONFIG)
        pb.apply_cal(self.cfg)

    @staticmethod
    def _t(x, y, angle=30.0, area=20000.0):
        return vision.Target(u=100.0, v=100.0, x=x, y=y, short_mm=20.0, long_mm=25.0,
                             angle_deg=angle, area_px=area, box_robot=None, width_ok=True)

    def test_z_place_formula(self):
        g = pb.stack_geometry(20.0, 30.0, 1.5, 120.0)
        self.assertAlmostEqual(g["z_place"], 51.5)          # z_pick + H + margin
        self.assertAlmostEqual(g["z_safe_min"], 100.0)      # z_pick + 2H + 20

    def test_z_safe_insufficient_rejected(self):
        with self.assertRaises(ValueError):
            pb.stack_geometry(20.0, 30.0, 1.5, 99.0)
        g = pb.stack_geometry(20.0, 30.0, 1.5, 100.0)       # 恰等于下限允许
        self.assertAlmostEqual(g["z_safe_min"], 100.0)

    def test_select_pair_filters_unreachable_and_sorts_by_x(self):
        # (10,10) 半径 14 mm < |L1-L2|=50 → 不可达，应被过滤
        targets = [self._t(180.0, 40.0), self._t(10.0, 10.0), self._t(140.0, 80.0)]
        pick, base = pb.select_stack_pair(targets, self.cfg)
        self.assertAlmostEqual(pick.x, 140.0)               # X 小者为被抓源块
        self.assertAlmostEqual(base.x, 180.0)
        with self.assertRaises(ValueError):                 # 可用目标不足 2 个
            pb.select_stack_pair([self._t(180.0, 40.0), self._t(10.0, 10.0)], self.cfg)

    def test_j4_alignment_at_pick_pose(self):
        t = self._t(160.0, 60.0, angle=30.0)
        th1, th2, th3, ok = pb.align_th3(t, self.cfg)
        expect, _ok2 = vision.suggested_th3(30.0, th1, th2, self.cfg, cur_th3=0.0)
        self.assertTrue(ok)
        self.assertAlmostEqual(th3, expect, places=6)
        # 反解出的抓取位姿应能正解回目标 XY
        x, y, _phi = pb.gp.fk_planar(th1, th2, th3)
        self.assertAlmostEqual(x, 160.0, delta=0.5)
        self.assertAlmostEqual(y, 60.0, delta=0.5)

    def test_stack_plan_sequence_and_z_xy_exclusion(self):
        targets = [self._t(150.0, 90.0, angle=25.0), self._t(180.0, -20.0, angle=-10.0)]
        info = pb.stack_plan(targets, self.cfg)
        self.assertAlmostEqual(info["z_place"], 20.0 + 30.0 + 1.5)
        kinds = [it["kind"] for it in info["items"]]
        self.assertEqual(kinds, ["GRIP_OPEN", "MOVE", "MOVE", "GRIP_CLOSE", "MOVE",
                                 "MOVE", "MOVE", "GRIP_OPEN", "MOVE", "MOVE"])
        self.assertAlmostEqual(info["items"][6]["z"], info["z_place"])
        plan = pb.compile_plan(info["items"], pb.scan_pose(self.cfg),
                               self.cfg["stack"]["z_safe"])
        self.assertGreater(len(plan), 6)
        for seg in plan:
            if seg.seg_type == "Z_ONLY":
                self.assertFalse([c for c in seg.serial_cmds
                                  if c.startswith(("M1", "M2", "M4"))], seg.note)
                self.assertTrue(any(c.startswith("M3") for c in seg.serial_cmds))
            elif seg.seg_type == "XY_ONLY":
                self.assertFalse([c for c in seg.serial_cmds if c.startswith("M3")], seg.note)
        # 必须出现「从 z_safe 降至 z_pick」的纯 Z 段
        z_steps = [int(c.split()[1]) for seg in plan if seg.seg_type == "Z_ONLY"
                   for c in seg.serial_cmds if c.startswith("M3")]
        z_pick_steps = int(round((self.cfg["stack"]["z_pick"] - self.cfg["stack"]["z_safe"])
                                 * self.cfg["cal"]["spmm_z"]))
        self.assertIn(z_pick_steps, z_steps)

    def test_xy_move_uses_explicit_th3(self):
        # 队列项显式 θ3 必须在 XY 段生效（J4 对齐六棱柱平行侧面）
        item = pb.make_move(label="对齐", x=160.0, y=60.0, z=120.0, th3=40.0)
        plan = pb.compile_plan([item], init_q=pb.scan_pose(self.cfg), z_safe=120.0)
        xy = [s for s in plan if s.seg_type == "XY_ONLY"]
        self.assertEqual(len(xy), 1)
        want = int(round((40.0 - pb.scan_pose(self.cfg)[2]) * self.cfg["cal"]["spd_th3"]))
        self.assertTrue(any(c.startswith("M4") and int(c.split()[1]) == want
                            for c in xy[0].serial_cmds), xy[0].serial_cmds)

    def test_scan_pose_items(self):
        items = pb.move_to_scan_items(self.cfg)
        self.assertEqual(len(items), 1)
        self.assertAlmostEqual(items[0]["th1"], 0.0)
        self.assertAlmostEqual(items[0]["th2"], -105.0)
        self.assertAlmostEqual(items[0]["z"], 100.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)