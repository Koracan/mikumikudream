#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行方式三格由宿主形状推导。

一台没有窗口的宿主上判三件事：新建项目之后物理关、预览是导出预览、渲染设备是 cpu；新建之前打开
的那个档位名一格都不剩；视图附着（一种"看的方式"）不随新建项目变。

判的是产品自报的读数：会话状态那一份机读状态。不读源码文本、不判措辞、不判像素。

判不了什么：窗口那一半（预览是实时预览、渲染设备是 gpu）只有真窗口会答，它由 test_112 与 test_155
在真窗口上判。面板、叠加层与三个显示开关是会话自己的格子，新建项目那条路一格都不写它们，所以它们
由结构保证 —— 伪造不出反证的那一条不留判据。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code  # noqa: E402
from door_support import door_script  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#: 这一台宿主（没有真窗口）的形状推出来的那几格。
OFFSCREEN = {"profile": "none", "physics": False, "preview": "export", "render_device": "cpu"}
#: 新建之前打开的那个档位名：物理开关把档位开起来就是它。
OPENED_PROFILE = "stable"


def run_mode_problems(label, reading, expected):
    """这一份读数里的那几格是不是这一台宿主形状推出来的 -> [问题]（每一格单独点名）。"""
    problems = []
    for cell in sorted(expected):
        got = reading.get(cell, "<absent>")
        if got != expected[cell]:
            problems.append("%s: the %s cell reads %r and this host's shape derives %r"
                            % (label, cell, got, expected[cell]))
    return problems


def strings_in(reading, where=""):
    """读数里的每一个字符串与它住的那一格 -> [(格名, 字符串)]。"""
    out = []
    if isinstance(reading, dict):
        for key in sorted(reading):
            out.extend(strings_in(reading[key], (where + "." + key) if where else key))
    elif isinstance(reading, list):
        for item in reading:
            out.extend(strings_in(item, where))
    elif isinstance(reading, str):
        out.append((where, reading))
    return out


def profile_trace_problems(label, reading, name):
    """新建之后这一份读数里不许再出现那个档位名 -> [问题]（点名是哪一格还带着它）。"""
    found = [(cell, value) for cell, value in strings_in(reading) if name in value]
    if not found:
        return []
    return ["%s: the profile %r that was open before the new project is still carried by %r: a new project"
            " derives its run mode from the host's shape, so nothing of the previous one survives it"
            % (label, name, found)]


def attachment_problems(label, before, after, expected=True):
    """一种"看的方式"（视图附着）不随新建项目变 -> [问题]。"""
    problems = []
    for when, reading in (("before the new project", before), ("after the new project", after)):
        got = reading.get("view_attached", "<absent>")
        if got != expected:
            problems.append("%s: view_attached reads %r %s and this arm attached the view before the new"
                            " project: a way of looking does not move across a new project"
                            % (label, got, when))
    return problems


def state_of(host):
    answer = (run_code(host.port, "import mmdm\nresult['state'] = mmdm.invoke_operator('state')['data']\n")
              or {}).get("result") or {}
    reading = answer.get("state")
    if not isinstance(reading, dict):
        raise AssertionError("this host answered no machine-readable session state at all: %r" % (answer,))
    return reading


def call(host, the_operator, **params):
    named = "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
    code = ("import mmdm\n"
            "try:\n"
            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
            "except Exception as exc:\n"
            "    result['error'] = str(exc)\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n" % (the_operator, named))
    answer = (run_code(host.port, code) or {}).get("result") or {}
    if "answer" not in answer:
        raise AssertionError("%s was refused on this host, so the arms below spin on nothing: %r"
                             % (the_operator, answer))
    return answer["answer"]


class TheOffscreenRunModeTest(unittest.TestCase):
    """一台没有真窗口的宿主：把三格挪开、附着视图，然后新建项目 —— 三格回到推导值，档位名与附着都不动。"""

    @classmethod
    def setUpClass(cls):
        cls.host = PortOnAHostWithNoWindow(label="t403-offscreen")
        if cls.host.port is None:
            raise AssertionError("the background host opened no control port at all")
        try:
            loaded = run_code(cls.host.port, "import mmdm\n" + door_script(MODEL, MOTION)) or {}
            if loaded.get("status") != "ok":
                raise AssertionError("the door never ran on this host, so every arm below spins on nothing: %r"
                                     % (loaded,))
            cls.birth = state_of(cls.host)
            #   这一臂要的是"新建之前有一个档位开着"：开关说目标是开（出生值由宿主形状推导，这一臂不判它）。
            cls.opened = call(cls.host, "switch_physics", on="on")
            cls.switched = call(cls.host, "set_preview", name="real-time")
            cls.attached = call(cls.host, "attach_view")
            cls.before = state_of(cls.host)
            cls.rebuilt = call(cls.host, "new_project")
            cls.after = state_of(cls.host)
        finally:
            cls.host.close()
        print("[T403] at birth: %r" % ({cell: cls.birth.get(cell) for cell in sorted(OFFSCREEN)},))
        print("[T403] before the new project: %r"
              % ({cell: cls.before.get(cell) for cell in sorted(OFFSCREEN) + ["view_attached"]},))
        print("[T403] after the new project: %r"
              % ({cell: cls.after.get(cell) for cell in sorted(OFFSCREEN) + ["view_attached"]},))

    def test_1_the_three_cells_were_moved_away_before_the_new_project(self):
        moved = {"profile": OPENED_PROFILE, "physics": True, "preview": "real-time"}
        problems = run_mode_problems("before the new project", self.before, moved)
        if self.before.get("view_attached") is not True:
            problems.append("before the new project: view_attached reads %r and this arm attached the view first"
                            % (self.before.get("view_attached"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_2_the_new_project_lands_on_the_offscreen_shape(self):
        problems = run_mode_problems("the new project", self.after, OFFSCREEN)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_the_profile_that_was_open_before_the_new_project_is_in_no_cell(self):
        problems = profile_trace_problems("the new project", self.after, OPENED_PROFILE)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_4_the_view_attachment_did_not_move(self):
        problems = attachment_problems("the new project", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_5_each_judging_function_goes_red_on_a_reading_that_moved(self):
        kept = dict(self.after)
        kept.update({"profile": OPENED_PROFILE, "physics": True, "preview": "real-time", "render_device": "gpu"})
        problems = run_mode_problems("the new project", kept, OFFSCREEN)
        print("[T403] a reading that kept the previous run mode: %s" % " | ".join(problems))
        self.assertTrue(problems, "a reading that still carries the previous run mode is judged as fine")
        for cell in sorted(OFFSCREEN):
            self.assertIn(cell, "\n".join(problems),
                          "the run-mode criterion went red without naming the %r cell: %r" % (cell, problems))
        problems = profile_trace_problems("the new project", kept, OPENED_PROFILE)
        self.assertTrue(problems, "a reading whose profile cell still names the profile opened before the new"
                                  " project is judged as fine")
        self.assertIn("profile", "\n".join(problems), problems)
        moved = dict(self.after)
        moved["view_attached"] = False
        problems = attachment_problems("the new project", self.before, moved)
        self.assertTrue(problems, "a new project that dropped the view attachment is judged as fine")
        self.assertIn("after the new project", "\n".join(problems), problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
