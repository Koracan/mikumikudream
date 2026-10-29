#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08 的反证与门：把"每张图都新建设备"注进去，293 与 294 那两条判据必红；门外面一个设备都不建。

三臂，每一臂判的是产品自己的行为与自报读数：

一、注入 $MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME=1（默认关，开时产品自打一行 [WARN]）：同一个尺寸下的
   五张图，设备数每一张多一个；把这一跑的读数喂给 293 与 294 那两条判定函数，两条都红并点名是哪一格、
   期望多少、实际拿到多少。同一条函数在 293 / 294 的正控上是绿的 —— 那两条绿就是这一条的对照。
二、门：一台拿不到图形后端的宿主（离屏平台）上，选 gpu 是具名拒绝（退出码 2、一个文件都不留），
   而它退出时那一行说这一台建过的设备是 0 —— 拒绝发生在建任何东西之前，"先创建后拒绝"是缺陷。
三、只有 cpu 的那一版程序（mmdm.exe，链接期就没有 gpu 那一格）：同一条要图请求在它的控制端口上是具名
   拒绝，退出码 2、不留文件。test_153 判的是那一版的**命令行**那一路，这一臂是端口那一路。

判不了什么

- 判不了"真机上没有这一行 [WARN] 就算对"：注入是一个进程级开关，它只证明这一条判据判得动。
- 判不了同进程两套设备并存的真实代价（第一臂量的是计数，不是秒）。
- 判不了"门之外没有人偷偷建设备"这件事的全部：第二臂只看得见这一台宿主自己报出来的那四个数。
"""
# WINDOW-MODULE: 两臂要真窗口程序（一个真显示窗口画 gpu，一个离屏窗口读门那一行），
#   所以本模块在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold  # noqa: E402
from door_support import door_script  # noqa: E402
from test_293_the_offscreen_pictures_keep_their_device import (  # noqa: E402
    ONE_EACH,
    count_problems,
    counts_of,
    size_of,
)
from test_294_a_new_size_rebuilds_the_target_and_keeps_the_geometry import (  # noqa: E402
    RELEASE_MARK,
    one_more_of,
    release_counts_of,
    size_premise_problems,
)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t295-the-device-is-built-inside-the-gate")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
FRAME = 5
GPU = "gpu"
#: 反证注入：默认关，开时每一张图都新建设备（产品自己打一行 [WARN] 点名它）。
INJECTION = "MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME"
#: 同一个尺寸下要几张图：与 293 同一个数。
PICTURES = 5
#: 把时间视图撑到这么多像素（与 294 同一个数）：视口让出来的那些像素就是"尺寸变了"。
TIMELINE_PIXELS = 240


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_operator(port, name, params):
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params)})


def injection_warnings(lines):
    return [line for line in lines if "[WARN]" in line and INJECTION in line]


def growth_problems(label, readings):
    """注入之后该长什么样：每多一张图就多一个设备（"复用"被拿走了）。"""
    problems = []
    first = int(readings[0]["devices"])
    if first < 2:
        problems.append("%s: the injected run's first picture reports devices=%d; with the injection on the"
                        " gate's device and this picture's device are two" % (label, first))
    for index, counts in enumerate(readings):
        wanted = first + index
        if int(counts["devices"]) != wanted:
            problems.append("%s: picture #%d reports devices=%d, expected %d (one more device per picture is"
                            " what 'a new device for every picture' means)"
                            % (label, index, int(counts["devices"]), wanted))
    return problems


class TheInjectedRunIsRedUnderTheSameJudgesTest(unittest.TestCase):
    """同一串请求、同一个尺寸：注入开着时，293 与 294 那两条判定函数都红，且点名是哪一格。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t295-injected", env={INJECTION: "1", "QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + door_script(MODEL, MOTION)
                                    + "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME})
        if not (loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(str(loaded), 700))
        turned = run_operator(cls.port, "render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off: %s" % fold(str(turned), 700))
        cls.same_size = [cls.picture("same-size-%d.png" % index) for index in range(PICTURES)]
        cls.moved = run_operator(cls.port, "divider", {"panel": "timeline", "pixels": TIMELINE_PIXELS})
        cls.resized = [cls.picture("resized-%d.png" % index) for index in range(2)]
        cls.closed = run_operator(cls.port, "close_window", {})
        cls.port.wait_for_lines(lambda lines: any(RELEASE_MARK in line for line in lines))
        cls.exit_code = cls.port.proc.wait()

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def picture(cls, name):
        path = out_path(name)
        if os.path.isfile(path):
            os.remove(path)
        answer = run_operator(cls.port, "render_frame", {"output": path, "device": GPU})
        if answer.get("exit_code") != 0:
            raise AssertionError("the injected run could not draw a picture at all: %s" % fold(str(answer), 700))
        return answer

    def counts(self, answers, label):
        return [counts_of(answer, "%s #%d" % (label, index)) for index, answer in enumerate(answers)]

    def test_the_product_says_it_is_injected(self):
        warns = injection_warnings(self.port.lines)
        self.assertEqual(len(warns), 1,
                         "the injected run printed %d [WARN] line(s) naming $%s, expected exactly 1: %s"
                         % (len(warns), INJECTION, fold("\n".join(warns) or "none at all", 500)))

    def test_a_new_device_for_every_picture_is_what_the_injected_run_reports(self):
        readings = self.counts(self.same_size, "picture")
        problems = growth_problems("the injected run", readings)
        print("[T295] the injected run: %r" % (readings,))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_one_device_judge_of_293_goes_red_and_names_the_cell(self):
        readings = self.counts(self.same_size, "picture")
        red = []
        for index, counts in enumerate(readings):
            red += count_problems("picture #%d" % index, counts, ONE_EACH)
        self.assertTrue(red, "a run that builds a new device for every picture went green against 'one device,"
                             " one target, one pipeline, one upload': %r" % (readings,))
        self.assertIn("devices", " ".join(red),
                      "the red does not name the devices cell: %s" % " / ".join(red[:3]))
        print("[T295] 293's judge, red: %s" % red[0])

    def test_the_new_size_judge_of_294_goes_red_and_names_the_cells(self):
        before = counts_of(self.same_size[-1], "the last picture before the resize")
        after = counts_of(self.resized[0], "the first picture after the resize")
        red = count_problems("the picture after the resize", after, one_more_of(before))
        self.assertTrue(red, "a run that rebuilds the device for every picture went green against 'a new size"
                             " rebuilds the target and the pipelines only': before=%r after=%r"
                             % (before, after))
        for name in ("devices", "static_geometry_uploads"):
            self.assertIn(name, " ".join(red),
                          "the red does not name the %s cell: %s" % (name, " / ".join(red)))
        print("[T295] 294's judge, red: %s (before=%r after=%r)" % (red[0], before, after))

    def test_that_run_still_changed_the_size_so_the_premise_held(self):
        before = size_of(self.same_size[-1], "the last picture before the resize")
        after = size_of(self.resized[0], "the first picture after the resize")
        self.assertEqual(size_premise_problems(before, after), [],
                         "\n".join(size_premise_problems(before, after)))


class TheGateRefusesBeforeAnythingIsBuiltTest(unittest.TestCase):
    """一台拿不到图形后端的宿主：gpu 是具名拒绝，而它报出来的设备数是 0（门外一个都没建）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t295-gate", env={"QT_QPA_PLATFORM": "offscreen"})
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + door_script(MODEL, MOTION)})
        if not (loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded: %s" % fold(str(loaded), 700))
        cls.target = out_path("must-not-be-written-gpu.png")
        if os.path.isfile(cls.target):
            os.remove(cls.target)
        cls.answer = run_operator(cls.port, "render_frame", {"output": cls.target, "device": GPU})
        cls.closed = run_operator(cls.port, "close_window", {})
        cls.port.wait_for_lines(lambda lines: any(RELEASE_MARK in line for line in lines))
        cls.exit_code = cls.port.proc.wait()

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_gpu_is_refused_by_name_and_writes_nothing(self):
        text = str((self.answer or {}).get("text") or "")
        self.assertEqual(self.answer.get("exit_code"), 2,
                         "this host has no graphics backend, so asking for gpu is a refusal (exit code 2): %s"
                         % fold(str(self.answer), 700))
        self.assertIn(GPU, text + str(self.answer.get("refusal") or ""),
                      "the refusal does not name the renderer it was given: %s" % fold(text, 500))
        self.assertFalse(os.path.isfile(self.target),
                         "a refused request wrote %s: not even half a file is allowed" % self.target)

    def test_the_refusal_came_before_any_device_was_built(self):
        released = release_counts_of(self.port.lines)
        problems = count_problems("the release line of a host whose gate refused gpu", released,
                                  {"devices": 0, "targets": 0, "pipelines": 0, "static_geometry_uploads": 0})
        if int(self.exit_code) != 0:
            problems.append("that host ended rc=%r: refusing is not a failure" % (self.exit_code,))
        print("[T295] the gate's host released: %r, exit code %r" % (released, self.exit_code))
        self.assertEqual(problems, [], "\n".join(problems))


class TheCpuOnlyBuildStillRefusesThatPathTest(unittest.TestCase):
    """只有 cpu 的那一版程序（mmdm.exe）：端口上的同一条请求是具名拒绝，退出码 2、不留文件。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow(label="t295-cpu-only")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + door_script(MODEL, MOTION)})
        if not (loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded: %s" % fold(str(loaded), 700))
        cls.target = out_path("must-not-be-written-cpu-only.png")
        if os.path.isfile(cls.target):
            os.remove(cls.target)
        cls.answer = run_operator(cls.port, "render_frame", {"output": cls.target, "device": GPU})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_the_renderer_is_not_in_this_build_and_the_request_is_refused_by_name(self):
        text = str((self.answer or {}).get("text") or "")
        self.assertEqual(self.answer.get("exit_code"), 2,
                         "this build carries cpu and no gpu, so choosing gpu is a refusal (exit code 2): %s"
                         % fold(str(self.answer), 700))
        self.assertIn(GPU, text + str(self.answer.get("refusal") or ""),
                      "the refusal does not name the renderer it was given: %s" % fold(text, 500))
        self.assertFalse(os.path.isfile(self.target),
                         "a refused request wrote %s: not even half a file is allowed" % self.target)


if __name__ == "__main__":
    unittest.main(verbosity=2)
