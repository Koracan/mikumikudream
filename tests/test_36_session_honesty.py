#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)
from ground_truth import require_miku  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t36-session-honesty")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
TAIL_MOTION = os.path.join(FIXTURES, "shrinkable-tail.vmd")
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_REL = ("cam-authored.vmd",)


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
            % path)
    return path


CAM_REENCODED_BYTES = 379
CAM_SOURCE_BYTES = 416
CAM_FIRST_DIFFERENCE = 367
PANEL_LINE = re.compile(
    r"^\[OK\] gui timeline panel: slider=(?P<slider>\d+) value=(?P<value>-?\d+) frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) interval_ms=(?P<interval_ms>\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) bone=(?P<bone>\S*) vertex=(?P<vertex>\S*) "
    r"fingerprint=(?P<fingerprint>\S*) error=(?P<error>.*?) load_end=(?P<load_end>-?\d+) ?$")
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_PICK_IGNORE_BOUNDS",
              "MMDM_PICK_NEAREST_BONE")
CAM_BONE = "センター"
CAM_EDIT = "setkey:%s:0:1,2,3:0,0,0,1" % CAM_BONE
SHRINK = "MMDM_TIMELINE_SHRINK_LAST_FRAME"


def run_gui(*argv, **kwargs):
    """起一次窗口进程。**只读**命令逐字一样就只起一次窗口（记忆是全仓唯一一份，在
    `test_13_gui_shell` 里；票 18 第 1 项）：读数只由被测二进制与那一行 argv 决定。"""
    timeout = kwargs.pop("timeout", 900)
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        env[name] = value
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def work_path(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def timeline_dump(name, model, motion, *argv, **kwargs):
    path = work_path(name + ".json")
    full = ["timeline_dump", "--output", path, "--model", model, "--motion", motion]
    full.extend(argv)
    proc = run_gui(*full, env=kwargs.pop("env", None), timeout=kwargs.pop("timeout", 900))
    if kwargs:
        raise TypeError("timeline_dump 收到多余的关键字参数：%r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def gizmo_dump(name, model, motion, *ops, **kwargs):
    path = work_path(name + ".json")
    full = ["gizmo_dump", "--output", path, "--model", model, "--motion", motion,
            "--frame", "0"]
    env = kwargs.pop("env", None)
    for op in ops:
        full.extend(["--op", op])
    proc = run_gui(*full, env=env, timeout=kwargs.pop("timeout", 900))
    if kwargs:
        raise TypeError("gizmo_dump 收到多余的关键字参数：%r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def panel_states(text):
    states = []
    for line in text.splitlines():
        match = PANEL_LINE.match(line)
        if match:
            states.append(match.groupdict())
    return states


def log_lines(data):
    return data.get("log", []) if data else []


class CarrierSelfCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.source = CONTENT_MOTION
        cls.cam = mmd_authored(*CAM_REL)
        cls.bone = CAM_BONE

    def test_reproducible_source_says_identical(self):
        proc, data = timeline_dump("carrier-prototype", self.model, self.source, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        carrier = data["carrier"]
        size = os.path.getsize(self.source)
        self.assertTrue(carrier["checked"], "装载时没有跑载体自检：%r" % (carrier,))
        self.assertTrue(carrier["ok"], "重编码失败：%r" % (carrier,))
        self.assertTrue(carrier["matches_source"], "content-rich.vmd 应当逐字节可复现：%r" % (carrier,))
        self.assertFalse(carrier["not_reproducible"], "自相矛盾：%r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], size,
                         "源文件长度不是盘上那份文件的实际长度（判据被带偏了）：%r" % (carrier,))
        self.assertEqual(carrier["reencoded_bytes"], size, "可复现就该长度相同：%r" % (carrier,))
        self.assertIn("motion_edit.carrier", text_of(proc), "even when it is reproducible that INFO line has to be there (the other half of the criterion)")
        self.assertNotIn("source_not_reproducible", text_of(proc),
                         "可复现的文件被点名成不可复现（过度判红）：%s" % text_of(proc))

    def test_not_reproducible_source_is_named_with_offset_and_both_lengths(self):
        proc, data = timeline_dump("carrier-cam", self.model, self.cam, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        carrier = data["carrier"]
        text = text_of(proc)
        self.assertTrue(carrier["checked"], "装载时没有跑载体自检：%r" % (carrier,))
        self.assertTrue(carrier["ok"], "重编码本身应当是成功的（编码失败是另一条路）：%r" % (carrier,))
        self.assertFalse(carrier["matches_source"], "这份文件不可能逐字节复现：%r" % (carrier,))
        self.assertTrue(carrier["not_reproducible"], "会话没有把结论记成不可复现：%r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], os.path.getsize(self.cam),
                         "源文件长度不是盘上那份文件的实际长度：%r" % (carrier,))
        self.assertEqual(carrier["first_difference"], CAM_FIRST_DIFFERENCE,
                         "首差偏移与票 32 的实测表不一致：%r" % (carrier,))
        self.assertEqual(carrier["reencoded_bytes"], CAM_REENCODED_BYTES,
                         "重编码字节数与票 32 的实测表不一致：%r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], CAM_SOURCE_BYTES,
                         "源文件字节数与票 32 的实测表不一致：%r" % (carrier,))
        self.assertIn("motion_edit.source_not_reproducible", text, "装载时没有响亮地点名：%s" % text)
        for number in (str(CAM_REENCODED_BYTES), str(CAM_SOURCE_BYTES), str(CAM_FIRST_DIFFERENCE)):
            self.assertIn(number, carrier["problem"], "点名里缺数字 %s：%r" % (number, carrier["problem"]))
        self.assertIn("first difference is at byte", carrier["problem"],
                      "点名不是 CLI 那句话的形状：%r" % (carrier["problem"],))
        self.assertTrue(any(line.startswith("[WARN] motion_edit.source_not_reproducible")
                            for line in log_lines(data)),
                        "装载日志里没有那条 WARN（结论没留在会话里）：%r" % (log_lines(data),))

    def test_write_back_names_it_loudly_and_still_saves(self):
        proc, data = gizmo_dump("carrier-write", self.model, self.cam, CAM_EDIT)
        self.assertEqual(proc.returncode, 0,
                         "GUI **不**拒绝保存（与 CLI 的 execute 有意不同）：rc 必须是 0，拿到 %d\n%s"
                         % (proc.returncode, text_of(proc)))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        edits = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")]
        self.assertEqual(len(edits), 1, "这一次运行应当只有一条编辑请求：%r" % (data["results"],))
        edit = edits[0]
        self.assertEqual(edit["status"], "ok", "写回被拒绝了？%r" % (edit,))
        self.assertTrue(edit["ok"], "%r" % (edit,))
        self.assertTrue(edit["wrote_edit"], "编辑数据一个字节都没变：%r" % (edit,))
        self.assertGreater(edit["product_bytes"], 0, "产品字节没编出来：%r" % (edit,))
        self.assertTrue(edit["carrier_checked"], "缝没拿到会话那份自检结论：%r" % (edit,))
        self.assertTrue(edit["carrier_not_reproducible"], "不可复现却没被点名：%r" % (edit,))
        problem = edit["carrier_problem"]
        self.assertIn("motion_edit.source_not_reproducible", problem, "%r" % (problem,))
        for number in (str(CAM_REENCODED_BYTES), str(CAM_SOURCE_BYTES), str(CAM_FIRST_DIFFERENCE)):
            self.assertIn(number, problem, "点名里缺数字 %s：%r" % (number, problem))
        self.assertIn("does NOT refuse", problem,
                      "没有写明「GUI 不拒绝保存」这条有意差别：%r" % (problem,))
        self.assertIn("motion_edit.source_not_reproducible", text_of(proc),
                      "控制台上没有那条点名（静默写回）：%s" % text_of(proc))

    def test_reproducible_write_back_is_not_noisy(self):
        proc, data = gizmo_dump("carrier-write-prototype", self.model, self.source,
                                "setkey:%s:0:1,2,3:0,0,0,1" % self.bone)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")][0]
        self.assertEqual(edit["status"], "ok", "%r" % (edit,))
        self.assertTrue(edit["carrier_checked"], "缝没拿到会话那份自检结论：%r" % (edit,))
        self.assertFalse(edit["carrier_not_reproducible"], "可复现的文件被点名成不可复现：%r" % (edit,))
        self.assertIn("motion_edit.carrier", edit["carrier_problem"], "%r" % (edit,))


class LiveEndBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.tail = TAIL_MOTION

    def test_play_refused_only_outside_the_live_end(self):
        proc_clean, data_clean = timeline_dump("live-clean-play", self.model, self.tail,
                                               "--play", "614-616")
        self.assertEqual(proc_clean.returncode, 0,
                         "没有编辑时活范围 == 装载记录，这段播放本来就该是绿的：%s" % text_of(proc_clean))
        self.assertEqual(data_clean["end_frame"], data_clean["live_end_frame"],
                         "没有编辑时两个末帧必须相同：end=%r live=%r"
                         % (data_clean["end_frame"], data_clean["live_end_frame"]))
        proc, data = timeline_dump("live-shrunk-play", self.model, self.tail,
                                   "--play", "614-616", env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 1,
                         "注入让活范围缩到 615，播放还必须点名拒绝第 616 帧：%s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("play went past the last frame", text, text)
        self.assertIn("end=615", text, "点名里没有**活**末帧：%s" % text)
        self.assertIn("the load record is 620", text, "点名里没有装载记录（诊断那一份）：%s" % text)
        self.assertIsNotNone(data, "on red the JSON has to stay (it is the written evidence of where the red is)")
        self.assertEqual(data["end_frame"], 620, "装载记录不许被注入改掉：%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "活范围应当是 615：%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2,
                         "注入必须走**唯一的写回缝**（会话的编辑记录 +2），不是直接改数据：%r"
                         % (data["edit_records_after"],))
        self.assertTrue(any("MMDM_TIMELINE_SHRINK_LAST_FRAME" in line and "TEST INJECTION" in line
                            for line in log_lines(data)),
                        "注入生效时没有一行点名「这是测试注入」（必须响亮）：%r" % (log_lines(data),))
        self.assertTrue(any("timeline_end 620 -> 615" in line for line in log_lines(data)),
                        "日志里没有活范围的重算记录：%r" % (log_lines(data),))

    def test_scrub_refused_only_outside_the_live_end(self):
        proc_clean, data_clean = timeline_dump("live-clean-scrub", self.model, self.tail,
                                               "--scrub", "616")
        self.assertEqual(proc_clean.returncode, 0,
                         "没有编辑时活范围 == 装载记录，616 在范围里：%s" % text_of(proc_clean))
        self.assertEqual(data_clean["live_end_frame"], 620, "%r" % (data_clean["live_end_frame"],))
        proc, data = timeline_dump("live-shrunk-scrub", self.model, self.tail,
                                   "--scrub", "616", env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 1,
                         "注入让活范围缩到 615，擦洗到 616 必须点名（不许静默夹取）：%s"
                         % text_of(proc))
        text = text_of(proc)
        self.assertIn("is not in [start, end]", text, text)
        self.assertIn("[start, end] = [0, 615]", text, "点名里的 end 不是**活**范围：%s" % text)
        self.assertIn("the load record is 620", text, "点名里没有装载记录（诊断那一份）：%s" % text)
        self.assertIsNotNone(data, "on red the JSON has to stay (it is the written evidence of where the red is)")
        self.assertEqual(data["end_frame"], 620, "装载记录不许被注入改掉：%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "活范围应当是 615：%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2, "注入必须走唯一的写回缝：%r"
                         % (data["edit_records_after"],))

    def test_probe_play_stops_at_the_live_end(self):
        proc, data = timeline_dump("live-dump", self.model, self.tail, "--scrub", "0",
                                   env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["live_end_frame"], 615, "%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2, "注入必须走唯一的写回缝：%r"
                         % (data["edit_records_after"],))
        probe = run_gui("timeline_probe", "--model", self.model, "--motion", self.tail,
                        "--scrub", "614", env={SHRINK: "1"})
        self.assertEqual(probe.returncode, 0, text_of(probe))
        states = panel_states(text_of(probe))
        self.assertGreaterEqual(len(states), 6, "探针的每一步都要有一行 report：%r" % (text_of(probe),))
        for state in states:
            self.assertEqual(state["end"], "615",
                             "面板的末帧不是**活**范围（还是装载记录？）：%r" % (state,))
            self.assertEqual(state["load_end"], "620",
                             "装载记录必须仍然看得见（诊断）：%r" % (state,))
            self.assertLessEqual(int(state["frame"]), 615,
                                 "播放越过了活范围（跑到没有键的帧上）：%r" % (state,))
        frames = [int(state["frame"]) for state in states]
        playing = [state["playing"] for state in states]
        self.assertIn(615, frames, "播放根本没走到活范围的末帧：%r" % (frames,))
        self.assertEqual(max(frames), 615, "播放越过了活范围：%r" % (frames,))
        arrived = frames.index(615)
        self.assertEqual(playing[arrived], "1",
                         "到达末帧之前应当还在播：%r / %r" % (frames, playing))
        self.assertEqual(playing[arrived + 1], "0",
                         "播放到活范围的末帧必须暂停：%r / %r" % (frames, playing))
        self.assertTrue(all(state == "0" for state in playing[arrived + 1:]),
                        "暂停之后不许再推进（也不许回绕）：%r / %r" % (frames, playing))
        self.assertTrue(any("timeline_end 620 -> 615" in line for line in log_lines(data)),
                        "日志里没有活范围的重算记录：%r" % (log_lines(data),))

    def test_probe_without_the_injection_keeps_the_record_end(self):
        probe = run_gui("timeline_probe", "--model", self.model, "--motion", self.tail,
                        "--scrub", "614")
        self.assertEqual(probe.returncode, 0, text_of(probe))
        states = panel_states(text_of(probe))
        self.assertGreaterEqual(len(states), 6, "%r" % (text_of(probe),))
        for state in states:
            self.assertEqual(state["end"], "620", "%r" % (state,))
            self.assertEqual(state["load_end"], "620", "%r" % (state,))
        frames = [int(state["frame"]) for state in states]
        self.assertIn(616, frames, "没有注入时播放不该被 615 挡住（活范围 == 装载记录 620）：%r" % (frames,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
