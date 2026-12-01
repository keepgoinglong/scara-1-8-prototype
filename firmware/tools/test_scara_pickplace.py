# -*- coding: utf-8 -*-
"""test_scara_pickplace.py — 自动夹取控制端的离线仿真测试（无需硬件/串口）

运行：py -3 firmware/tools/test_scara_pickplace.py -v
"""
import json
import math
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scara_pickplace as sp  # noqa: E402


class TestKinematics(unittest.TestCase):
    def test_fk_ik_roundtrip(self):
        for (x, y) in [(200, 0), (150, 100), (60, 200), (100, 150),
                       (60, -180), (250, 0), (140, -60), (200, 120)]:
            sol = sp.ik_cart(x, y, ref=(0, 0, 0))
            self.assertIsNotNone(sol, "无解: (%s,%s)" % (x, y))
            xr, yr, _ = sp.fk(*sol)
            self.assertLess(math.hypot(x - xr, y - yr), 0.5,
                            "回代误差过大 (%s,%s) -> (%s,%s)" % (x, y, xr, yr))

    def test_joint_limits_respected(self):
        for (x, y) in [(245, 0), (0, 245), (-245, 0), (0, -245)]:
            sol = sp.ik_cart(x, y, ref=(0, 0, 0))
            if sol is None:
                continue
            t1, t2, t3 = sol
            self.assertLessEqual(abs(t1), sp.CAL["lim_th1"] + 1e-6)
            self.assertLessEqual(abs(t2), sp.CAL["lim_th2"] + 1e-6)
            self.assertLessEqual(abs(t3), sp.CAL["lim_th3"] + 1e-6)


class TestValidation(unittest.TestCase):
    def test_point_bounds(self):
        self.assertFalse(sp.validate_point(30, 0, 50)[0], "内禁区应拒绝")
        self.assertFalse(sp.validate_point(260, 0, 50)[0], "超外边界应拒绝")
        self.assertFalse(sp.validate_point(200, 0, 200)[0], "z 超程应拒绝")
        self.assertFalse(sp.validate_point(200, 0, -1)[0], "z 负值应拒绝")
        ok, msg = sp.validate_point(200, 0, 50)
        self.assertTrue(ok, msg)

    def test_sequence_safe_height(self):
        cfg = sp.load_config(None)
        cfg["grab"] = {"x": 200.0, "y": 0.0}
        cfg["place"] = {"x": 120.0, "y": 120.0}
        cfg["z_pick"] = 0.0
        cfg["z_place"] = 40.0
        cfg["z_safe"] = 20.0        # 低于放置高度，扫撞风险
        ok, msg = sp.validate_sequence(cfg)
        self.assertFalse(ok)
        self.assertIn("扫撞", msg)

    def test_sequence_missing_teach(self):
        cfg = sp.load_config(None)
        cfg["grab"] = None
        ok, msg = sp.validate_sequence(cfg)
        self.assertFalse(ok)

    def test_json_roundtrip(self):
        cfg = sp.load_config(None)
        cfg["grab"] = {"x": 199.5, "y": -3.2}
        cfg["place"] = {"x": 100.0, "y": 130.0}
        cfg["z_safe"] = 55.5
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w",
                                         encoding="utf-8") as f:
            path = f.name
        try:
            sp.save_config(cfg, path)
            cfg2 = sp.load_config(path)
            self.assertEqual(cfg2["grab"], cfg["grab"])
            self.assertEqual(cfg2["place"], cfg["place"])
            self.assertAlmostEqual(cfg2["z_safe"], 55.5)
        finally:
            os.unlink(path)


class TestPickPlaceSim(unittest.TestCase):
    def _make_fw(self):
        fw = sp.ScaraFirmware(sim=True)
        self.assertTrue(fw.open())
        fw.set_accel()
        return fw

    def _wrap_send(self, fw):
        """记录每条命令的发送时刻，以及 M 指令发出时该轴的剩余步数"""
        sent = []
        orig = fw.send

        def wrap(cmd, quiet=False):
            snap = None
            parts = cmd.split()
            if len(parts) >= 2 and parts[0].startswith("M") and parts[0][1:].isdigit():
                ax = int(parts[0][1:])
                with fw.state_lock:
                    snap = fw.state["t"][ax - 1]
            sent.append((time.time(), cmd, snap))
            return orig(cmd, quiet)

        fw.send = wrap
        return sent

    def test_full_cycle(self):
        fw = self._make_fw()
        sent = self._wrap_send(fw)
        cfg = dict(sp.DEFAULT_CFG)
        cfg["grab"] = {"x": 200.0, "y": 0.0}
        cfg["place"] = {"x": 120.0, "y": 120.0}
        cfg["z_safe"] = 60.0
        cfg["z_pick"] = 0.0
        cfg["z_place"] = 40.0
        logs = []
        ok = sp.run_pick_place(fw, cfg, log=logs.append, loops=1, zero_confirmed=True)
        fw.close()
        self.assertTrue(ok, "\n".join(logs))

        cmds = [c for _, c, _ in sent]
        self.assertIn("GO", cmds)
        self.assertIn("GC", cmds)
        # 9 步顺序：GO 在 GC 之前，GC 之后还有 GO
        i_gc = cmds.index("GC")
        self.assertGreater(i_gc, cmds.index("GO"))
        self.assertIn("GO", cmds[i_gc + 1:])

        # 同轴不覆盖：每条 M 发出时该轴 t 必须为 0（固件 ERR BUSY 的前置条件）
        for t_send, c, snap in sent:
            if snap is not None:
                self.assertEqual(snap, 0, "M 指令在轴忙时发出: %s" % c)

        # 夹紧延时：GC 之后 ≥0.85 s 才发下一条 M（GC→抬升）
        t_gc = [t for t, c, _ in sent if c == "GC"][0]
        t_next_m = min(t for t, c, _ in sent if t > t_gc and c.startswith("M"))
        self.assertGreaterEqual(t_next_m - t_gc, 0.85)

        # 每个关节最终回到预期位置附近
        ps = fw.pose()
        self.assertAlmostEqual(ps["z"], 60.0, delta=1.0)

    def test_loop_two_cycles(self):
        fw = self._make_fw()
        sent = self._wrap_send(fw)
        cfg = dict(sp.DEFAULT_CFG)
        cfg["grab"] = {"x": 180.0, "y": 40.0}
        cfg["place"] = {"x": 100.0, "y": 140.0}
        cfg["z_safe"] = 50.0
        cfg["z_pick"] = 5.0
        cfg["z_place"] = 30.0
        cfg["loop_pause_ms"] = 100
        ok = sp.run_pick_place(fw, cfg, log=lambda s: None, loops=2, zero_confirmed=True)
        fw.close()
        self.assertTrue(ok)
        cmds = [c for _, c, _ in sent]
        self.assertEqual(cmds.count("GC"), 2)
        self.assertGreaterEqual(cmds.count("GO"), 3)   # 每轮开头 + 每轮释放

    def test_stop_event(self):
        fw = self._make_fw()
        stop = __import__("threading").Event()
        cfg = dict(sp.DEFAULT_CFG)
        cfg["grab"] = {"x": 200.0, "y": 0.0}
        cfg["place"] = {"x": 120.0, "y": 120.0}
        cfg["z_safe"] = 60.0
        cfg["z_pick"] = 0.0
        cfg["z_place"] = 40.0
        result = {}

        def work():
            result["ok"] = sp.run_pick_place(fw, cfg, log=lambda s: None,
                                             loops=0, zero_confirmed=True, stop_event=stop)

        th = __import__("threading").Thread(target=work, daemon=True)
        th.start()
        time.sleep(0.8)
        stop.set()
        th.join(10.0)
        fw.close()
        self.assertFalse(th.is_alive(), "停止后线程未退出")
        self.assertFalse(result.get("ok"), "停止后应返回 False")


if __name__ == "__main__":
    unittest.main(verbosity=2)