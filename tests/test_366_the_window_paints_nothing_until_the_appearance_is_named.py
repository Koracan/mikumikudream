#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""打开夹具不是点名外观：这一扇窗口在有人点名外观之前，一批都不装配、一批都不交。

两条臂，各是自己的一条窗口进程（同一份夹具、同一个导出预览）：

  * 分开的两步：打开夹具（一次脚本请求）→ 读控件（"还什么都没有"在这里判）→ 点名外观（另一次请求）→
    读控件（那一批的字节在这里读）。
  * 同一步：打开夹具与点名外观写在同一次脚本请求里 → 读控件。

两条臂各自点名之后，窗口手里那批的 identity 与 batch_sha256 必须相同：这说明"先空着"这一步没有换掉被
点名时画出来的那批字节，只把"什么时候画"从一场与机器忙不忙有关的竞速改成了产品保证（人不点名，它不画）。

判的都不是钟：没有 sleep、没有轮询，也没有把时长交给任何超时参数 —— 读的是两次请求之间那几个格的变化。
  一、分开的两步那条臂上，点名之前 viewport.identity 是空串、instances 是 0，而且交画面那一格（handovers）
     没动过。尺寸同步那一格（geometry_handovers）可以动：控件改尺寸时要重交的是手里那一批，不是新装配。
  二、点名那一次请求把它交了一次（handovers 恰好 +1），于是那批的 identity 是这一份会话的身份、
     instances 至少一份。
  三、两条臂点名之后 identity 与 batch_sha256 逐位相同 —— 被点名时画出来的那批字节不因"先空着"而变。
反证（算术那一半）：把第一条的读数换成"已经拿着一批"的那一份，它必须红并点名那个 identity；
产品级反证（注入把那条旧路放回来）在 test_367。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port                  # noqa: E402
from door_support import door_script                   # noqa: E402

import tmp_root                                        # noqa: E402

TMP = tmp_root.tmp_dir("t366-nothing-before-the-naming")

#   与 test_110 同一个平台：真显示上这扇窗口真的画，手里那一批才有它自己的那一对像素，
#   交画面那一格的读数才是真窗口的事实（离屏那一壳读的是另一件事）。
DISPLAY_PLATFORM = "windows"
WIDGETS_OP = "widgets"
VIEWPORT_CELL = "viewport"
HANDOVERS_CELL = "handovers"
GEOMETRY_CELL = "geometry_handovers"
EXPORT = "export"
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#   这一格是"谁要了画面"那一条路的答案：装配只剩它一个名字（assemble 不再是算子）。
NAME_THE_APPEARANCE = "mmdm.invoke_operator('appearance')['data']"
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_int(value, fallback):
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else fallback


def opening_the_fixture_in_the_export_preview():
    #   这一声明必须跟在最后一次装载后面：每次装载都把这一格翻回缺省，而真窗口上缺省是实时预览。
    return door_script(MODEL, MOTION) + "mmdm.invoke_operator('set_preview', name=%r)['data']\n" % EXPORT


def window_holds_nothing_problems(label, widgets):
    """点名外观之前那一份读数：还想不出"这一扇窗口手里有什么"的时候它是空的。"""
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    identity = str(viewport.get("identity") or "")
    if identity != "":
        problems.append("%s: the viewport already holds a batch of bytes before any request named the"
                        " appearance (identity=%r): opening the fixture painted a frame" % (label, identity))
    instances = as_int(viewport.get("instances"), -1)
    if instances != 0:
        problems.append("%s: the viewport holds %d instance(s) before any request named the appearance:"
                        " opening the fixture assembled a batch" % (label, instances))
    handovers = as_int(widgets.get(HANDOVERS_CELL), -1)
    if handovers != 0:
        problems.append("%s: the window was handed the session %s time(s) before any request named the"
                        " appearance (only the size-sync cell %r may move, it reads %s): opening the fixture"
                        " handed a batch over"
                        % (label, widgets.get(HANDOVERS_CELL), GEOMETRY_CELL, widgets.get(GEOMETRY_CELL)))
    return problems


def named_batch_problems(label, widgets):
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    identity = str(viewport.get("identity") or "")
    if not BATCH_IDENTITY.match(identity):
        problems.append("%s: the viewport holds no batch of its own after the appearance was named"
                        " (identity=%r)" % (label, identity))
    if not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("%s: the viewport reading carries no content digest for the batch it holds (%r)"
                        % (label, viewport.get("batch_sha256")))
    if as_int(viewport.get("instances"), 0) < 1:
        problems.append("%s: the batch the appearance was named for carries no instance: %s"
                        % (label, json.dumps(viewport, sort_keys=True)))
    return problems


def same_batch_problems(label, first, second):
    problems = []
    left = (first.get(VIEWPORT_CELL) or {}) if isinstance(first, dict) else {}
    right = (second.get(VIEWPORT_CELL) or {}) if isinstance(second, dict) else {}
    if not isinstance(left, dict) or not isinstance(right, dict):
        return ["%s: one of the two arms carries no viewport reading at all: %r vs %r" % (label, first, second)]
    if str(left.get("identity") or "") != str(right.get("identity") or ""):
        problems.append("%s: the two arms hold two different batches after naming the appearance"
                        " (%r vs %r): the batch that gets drawn depends on whether the window sat empty first"
                        % (label, left.get("identity"), right.get("identity")))
    if str(left.get("batch_sha256") or "") != str(right.get("batch_sha256") or ""):
        problems.append("%s: the two arms hold the same identity but not the same bytes (%r vs %r): naming the"
                        " appearance has to hand over the same batch either way"
                        % (label, left.get("batch_sha256"), right.get("batch_sha256")))
    return problems


class TheWindowPaintsNothingBeforeTheNamingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.split_arm = Port(label="t366-split", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        cls.one_step_arm = Port(label="t366-one-step", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        for port, name in ((cls.split_arm, "the arm that opens the fixture first"),
                           (cls.one_step_arm, "the arm that names the appearance in the same request")):
            if port.port is None:
                raise AssertionError("%s opened no control port at all: %s" % (name, fold("\n".join(port.lines))))
        cls.script(cls.split_arm, opening_the_fixture_in_the_export_preview())
        cls.before_anything = cls.widgets(cls.split_arm)
        cls.script(cls.split_arm, NAME_THE_APPEARANCE + "\n")
        cls.after_the_naming = cls.widgets(cls.split_arm)
        cls.script(cls.one_step_arm, opening_the_fixture_in_the_export_preview() + NAME_THE_APPEARANCE + "\n")
        cls.one_step_after = cls.widgets(cls.one_step_arm)
        for label, widgets in (("the split arm, before the naming", cls.before_anything),
                               ("the split arm, after the naming", cls.after_the_naming),
                               ("the one-request arm", cls.one_step_after)):
            print("[T366] %s: viewport=%s handovers=%s geometry_handovers=%s"
                  % (label, json.dumps(widgets.get(VIEWPORT_CELL) or {}, sort_keys=True),
                     widgets.get(HANDOVERS_CELL), widgets.get(GEOMETRY_CELL)))

    @classmethod
    def tearDownClass(cls):
        for port in (getattr(cls, "split_arm", None), getattr(cls, "one_step_arm", None)):
            if port is not None:
                port.close()

    @classmethod
    def script(cls, port, code):
        answer = port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})
        if not answer.get("ok"):
            raise AssertionError("a script did not run on this window: %s" % fold(json.dumps(answer)))
        return answer

    @classmethod
    def widgets(cls, port):
        block = port.ask_json({"op": WIDGETS_OP}).get(WIDGETS_OP)
        return block if isinstance(block, dict) else {}

    def test_the_window_holds_nothing_until_a_request_names_the_appearance(self):
        print("[T366] the window before any request named the appearance: %s"
              % json.dumps(self.before_anything.get(VIEWPORT_CELL) or {}, sort_keys=True))
        problems = window_holds_nothing_problems("the window the fixture was opened on", self.before_anything)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：同一份读数被换成"已经拿着一批"的那一份，这条判定必须红并点名那个身份。
        control = window_holds_nothing_problems("the control arm", self.before_anything)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        painted = dict(self.before_anything)
        painted[VIEWPORT_CELL] = dict(self.after_the_naming.get(VIEWPORT_CELL) or {})
        problems = window_holds_nothing_problems("a window nobody had named the appearance to", painted)
        self.assertTrue(problems, "a window that already holds a batch before the appearance was named is"
                                  " still judged as fine => this criterion spins on nothing")
        self.assertIn(str((self.after_the_naming.get(VIEWPORT_CELL) or {}).get("identity")), "\n".join(problems))

    def test_the_naming_hands_the_sessions_own_batch_over_once(self):
        before = as_int(self.before_anything.get(HANDOVERS_CELL), -1)
        after = as_int(self.after_the_naming.get(HANDOVERS_CELL), -1)
        self.assertEqual(after - before, 1,
                         "the request that named the appearance moved the hand-over count by %d (it was %s, it"
                         " is %s): one naming request is one hand-over, and the window keeps the batch of the"
                         " session it was named: %s"
                         % (after - before, before, after,
                            json.dumps(self.after_the_naming.get(VIEWPORT_CELL) or {}, sort_keys=True)))
        problems = named_batch_problems("the window after the appearance was named", self.after_the_naming)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_batch_is_the_same_bytes_whether_the_window_sat_empty_or_not(self):
        problems = same_batch_problems("the two arms", self.after_the_naming, self.one_step_after)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = named_batch_problems("the arm that named the appearance in the same request",
                                        self.one_step_after)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：把一条臂换成另一份会话的那一批，这条判定必须红并点名两份摘要。
        other = dict(self.one_step_after)
        other[VIEWPORT_CELL] = dict(self.one_step_after.get(VIEWPORT_CELL) or {})
        other[VIEWPORT_CELL]["batch_sha256"] = "0" * 64
        problems = same_batch_problems("the control arm", self.after_the_naming, other)
        self.assertTrue(problems, "two arms holding different bytes are still judged as fine => this criterion"
                                  " spins on nothing")
        self.assertIn("0" * 64, "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
