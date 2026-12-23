#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染设备是会话的一格，不是 render_frame 的一个参数缺省。

真窗口那一臂：改成 gpu 之后 state 读回 gpu，而不点名 device 的 render_frame 画出的字节与点名 gpu 的那一次逐位相同、
与点名 cpu 的那一次不同（cpu 只画灰模，一个材质字段都不读）。改成一个表里没有的名字当场具名拒绝，那一格停在原处。
离屏那一臂：离屏窗口没有绘制设备，出生时那一格是 cpu —— 这一格只有这样的窗口说得出来。无窗口这一臂：出生时是 cpu，
点名 gpu 是"这一版没有那个渲染器"的具名拒绝，不点名的那一帧仍由 cpu 画。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                                # noqa: E402
import tmp_root                                             # noqa: E402
from control_port_support import Port, run_code             # noqa: E402
from gui_shell_support import DISPLAY_PLATFORM, machine_has_a_display  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t169-the-render-device-is-a-cell")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MARK = "[T169] "
FRAME = 10
CANVAS = (320, 240)

SCRIPT = operator_call_support.prelude() + """
import json
import os


MODEL, WORK, MARK, FRAME, WIDTH, HEIGHT = __MODEL__, __WORK__, __MARK__, __FRAME__, __WIDTH__, __HEIGHT__


def shot(tag, **params):
    path = os.path.join(WORK, tag + ".png")
    answer = call("render_frame", output=path, width=WIDTH, height=HEIGHT, **params)
    if not answer["ok"]:
        return answer
    return {"ok": True, "error": "", "path": path, "data": answer["data"]}


out = {}
call("new_project")
call("_switch_physics", on=False)
call("add_model", path=MODEL)
call("set_frame", frame=FRAME)
out["at_birth"] = call("config")["data"].get("render_device")
out["default"] = shot("default")
out["default_device"] = call("config")["data"].get("render_device")
out["writes_cpu"] = call("set_render_device", device="cpu")
out["writes"] = call("set_render_device", device="gpu")
out["writes_cell"] = call("config")["data"].get("render_device")
out["after_write"] = call("config")["data"].get("render_device")
out["default_after_write"] = shot("default-after-write")
out["default_after_write_cell"] = call("config")["data"].get("render_device")
out["named_gpu"] = shot("named-gpu", device="gpu")
out["named_cpu"] = shot("named-cpu", device="cpu")
out["unknown"] = call("set_render_device", device="vulkan")
out["after_unknown"] = call("config")["data"].get("render_device")
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""

FILLED = (SCRIPT
          .replace("__MODEL__", repr(MODEL))
          .replace("__WORK__", repr(TMP))
          .replace("__MARK__", repr(MARK))
          .replace("__FRAME__", repr(FRAME))
          .replace("__WIDTH__", repr(CANVAS[0]))
          .replace("__HEIGHT__", repr(CANVAS[1])))

_ARM = {}


def _read_the_mark(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, json.dumps(answer)[-1500:]))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, json.dumps(answer)[-1500:]))


def the_scratch():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)


def the_offscreen_window_arm():
    """离屏那一臂：没有绘制设备的窗口出生时画什么 —— 这一格只有这样的窗口说得出来。"""
    if "window" in _ARM:
        return _ARM["window"]
    the_scratch()
    window = Port(label="t169-the-render-device-is-a-cell")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % " / ".join(window.lines[-20:]))
    try:
        answer = run_code(window.port, FILLED)
    finally:
        window.close()
    _ARM["window"] = _read_the_mark(answer, "the window script")
    return _ARM["window"]


def the_real_window_arm():
    """真窗口那一臂：gpu 那一格要有绘制设备可问，离屏平台交不出 VkInstance（产品自己会这么说）。"""
    if "real" in _ARM:
        return _ARM["real"]
    if not machine_has_a_display():
        raise unittest.SkipTest("this machine names no display (neither $DISPLAY nor $WAYLAND_DISPLAY): a real"
                                " window cannot open, and offscreen hands out no VkInstance, so the gpu renderer"
                                " cannot be asked at all")
    the_scratch()
    window = Port(label="t169-the-render-device-is-a-cell-real",
                  env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % " / ".join(window.lines[-20:]))
    try:
        answer = run_code(window.port, FILLED)
    finally:
        window.close()
    _ARM["real"] = _read_the_mark(answer, "the real window script")
    return _ARM["real"]


def the_windowless_arm():
    if "host" in _ARM:
        return _ARM["host"]
    the_scratch()
    with PortOnAHostWithNoWindow(label="t169-a-host-with-no-window") as host:
        answer = run_code(host.port, FILLED)
    _ARM["host"] = _read_the_mark(answer, "the windowless script")
    return _ARM["host"]


def _picture_of(arm, tag):
    with open(arm[tag]["path"], "rb") as handle:
        return handle.read()


def the_gpu_drew_now(arm):
    """这一跑画得出 gpu 吗：产品自己的那一步说了算（表里没有那一格，或这一刻起不来，都是它的一句话）。"""
    for tag in ("default_after_write", "named_gpu"):
        if not arm[tag]["ok"]:
            raise unittest.SkipTest("this run cannot draw with the gpu renderer right now, said by the product"
                                    " itself: %s" % arm[tag]["error"])


def the_gpu_stands(arm):
    """这一跑选得动 gpu 吗：离屏平台交不出 VkInstance 时，产品自己那一句拒绝就是答案。"""
    if not arm["writes"]["ok"]:
        raise unittest.SkipTest("this run cannot choose the gpu renderer right now, said by the product itself: %s"
                                % arm["writes"]["error"])


class TheRenderDeviceIsACell(unittest.TestCase):

    def test_a_window_with_no_device_is_born_on_the_cpu_raster(self):
        arm = the_offscreen_window_arm()
        self.assertEqual(arm["at_birth"], "cpu",
                         "an offscreen window brings no graphics device up, so the run is born on the cpu raster: %s"
                         % arm["at_birth"])
        self.assertEqual(arm["default_device"], "cpu", arm["default"])
        self.assertTrue(arm["default"]["ok"], arm["default"].get("error"))

    def test_the_cell_keeps_what_the_script_chose(self):
        arm = the_real_window_arm()
        the_gpu_stands(arm)
        self.assertTrue(arm["writes"]["ok"], arm["writes"])
        self.assertEqual(arm["writes_cell"], "gpu", arm["writes"])
        self.assertEqual(arm["after_write"], "gpu",
                         "state answers the renderer this run draws with; choosing one must read back: %s"
                         % arm["after_write"])

    def test_the_call_that_names_no_device_draws_with_the_cell(self):
        arm = the_real_window_arm()
        the_gpu_drew_now(arm)
        self.assertTrue(arm["default_after_write"]["ok"], arm["default_after_write"].get("error"))
        self.assertEqual(arm["default_after_write_cell"], "gpu", arm["default_after_write"])

    def test_the_two_renderers_draw_two_pictures(self):
        arm = the_real_window_arm()
        the_gpu_drew_now(arm)
        drawn_by_the_cell = _picture_of(arm, "default_after_write")
        self.assertEqual(drawn_by_the_cell, _picture_of(arm, "named_gpu"), arm["named_gpu"])
        self.assertNotEqual(drawn_by_the_cell, _picture_of(arm, "named_cpu"),
                            "the cpu raster reads no material field and the gpu one draws the whole material, so the"
                            " two cannot be one picture")

    def test_a_name_the_build_does_not_carry_leaves_the_cell_alone(self):
        arm = the_real_window_arm()
        the_gpu_stands(arm)
        self.assertFalse(arm["unknown"]["ok"], arm["unknown"])
        self.assertIn("vulkan", arm["unknown"]["error"], arm["unknown"])
        self.assertEqual(arm["after_unknown"], "gpu", arm["after_unknown"])

    def test_a_host_with_no_window_is_born_on_the_cpu_raster(self):
        arm = the_windowless_arm()
        self.assertEqual(arm["at_birth"], "cpu", arm["at_birth"])
        self.assertTrue(arm["default"]["ok"], arm["default"])
        self.assertEqual(arm["default_device"], "cpu", arm["default"])

    def test_a_host_with_no_window_refuses_the_gpu_it_does_not_carry(self):
        arm = the_windowless_arm()
        self.assertFalse(arm["writes"]["ok"], arm["writes"])
        self.assertIn("gpu", arm["writes"]["error"], arm["writes"])
        self.assertEqual(arm["after_write"], "cpu", arm["after_write"])
        self.assertEqual(arm["after_unknown"], "cpu", arm["after_unknown"])


if __name__ == "__main__":
    unittest.main()
