#!/usr/bin/env python3
"""实时预览下改起始帧**照旧成功**，并给一句具名提示（它此刻不改变你看见的那一份）。

拆自 tests/test_115_switching_and_resetting.py（1501 行）：共用的起跑口与臂在
tests/switch_reset_support.py。

三条臂各自点名：全程导出预览（「从会话一开始就在导出」那一份，也是切换那族的参照）、实时预览
+ `--start N`（既是起始帧那条具名提示的一臂，也是「一个在那一帧被种下的实时世界」那份孪生
参照）、导出预览 + `--start N`（提示的反向那一臂）。判的是那三个脚本入口自己写下来的读数。
"""
# WINDOW-MODULE: 本模块起窗口进程（三条脚本入口（全程导出 / 实时 + --start N / 导出 + --start N）），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。
import json
import os
import re
import subprocess
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402 —— 既有那个起窗口的 harness

import tmp_root                                 # noqa: E402

from switch_reset_support import (CURRENT_STATE,
                               EXPORT,
                               HINT,
                               NAMED_START,
                               REAL_TIME,
                               START_FRAME_CELL,
                               WORLD_START,
                               cell_line_fields,
                               entry_arm,
                               fields,
                               fold,
                               problems_named,
                               the_from_the_start_arm,
                               the_real_time_world_seeded_at_start_arm)

def start_frame_hint_problems(label, blob, cell, named_start):
    """实时下改起始帧照旧成功，且给一句**具名**提示（它此刻不改变你看见的那一份）。空 = 一致。"""
    problems = []
    lines = [line for line in (blob or "").splitlines() if HINT in line]
    if cell == REAL_TIME:
        if not lines:
            problems.append("%s: the load answers with no %s line at all, so the start frame %d was taken silently"
                            " (in this preview it does not decide the copy you are looking at)"
                            % (label, HINT, named_start))
            return problems
        got = fields("\n".join(lines))
        if got.get(START_FRAME_CELL) != str(named_start):
            problems.append("%s: the %s line names %s=%r while the session was opened with %d"
                            % (label, HINT, START_FRAME_CELL, got.get(START_FRAME_CELL), named_start))
        if got.get(WORLD_START) != CURRENT_STATE:
            problems.append("%s: the %s line says %s=%r while this preview answers %r"
                            % (label, HINT, WORLD_START, got.get(WORLD_START), CURRENT_STATE))
    else:
        if lines:
            problems.append("%s: the export preview answered with a %s line (%s): in that preview the start frame IS"
                            " what decides the copy you look at, so saying otherwise would be a lie"
                            % (label, HINT, fold(" ".join(lines), 200)))
    if ("%s %d" % (START_FRAME_CELL, named_start)) not in (blob or "") and \
       ("frames %d.." % named_start) not in (blob or ""):
        problems.append("%s: the run does not name the start frame %d anywhere (the load did not land it)"
                        % (label, named_start))
    return problems



class TheStartFrameInTheRealTimePreviewTest(unittest.TestCase):
    """实时预览下改起始帧**照旧成功**，并给一句具名提示：它此刻不改变你看见的那一份。

    三条臂：全程导出预览（"从会话一开始就在导出"那一份，也是判据 2 的参照）；实时预览 + --start N
    （提示的那一臂）；导出预览 + --start N（反向那一臂：同一条声明，那条提示**不出现**）。
    """

    @classmethod
    def setUpClass(cls):
        cls.from_the_start = the_from_the_start_arm()
        cls.real_time_named = the_real_time_world_seeded_at_start_arm()
        cls.export_named = entry_arm("export-start-%d" % NAMED_START, EXPORT, NAMED_START, False)
        for name, arm in (("export-from-the-start", cls.from_the_start),
                          ("real-time with a named start frame", cls.real_time_named),
                          ("export with a named start frame", cls.export_named)):
            if arm["proc"].returncode != 0:
                raise AssertionError("the %s arm did not run (rc=%d): %s"
                                     % (name, arm["proc"].returncode, fold(arm["blob"])))
        print("[T115] the export-from-the-start arm: sha=%s" % cls.from_the_start["sha256"][:16])
        print("[T115] the real-time arm named start frame %d: %s"
              % (NAMED_START, fold("\n".join([line for line in cls.real_time_named["blob"].splitlines()
                                               if HINT in line]) or "(no hint line)", 900)))

    def test_the_named_start_frame_still_lands_and_gets_a_named_hint_in_the_real_time_preview(self):
        problems = start_frame_hint_problems("the real-time arm with a named start frame",
                                             self.real_time_named["blob"], REAL_TIME, NAMED_START)
        self.assertEqual(problems, [], "\n".join(problems))
        cell = cell_line_fields(self.real_time_named["blob"])
        self.assertEqual(cell.get("preview"), REAL_TIME, self.real_time_named["blob"])
        self.assertEqual(cell.get("start"), str(NAMED_START), self.real_time_named["blob"])
        self.assertEqual(cell.get("frame"), str(NAMED_START), self.real_time_named["blob"])

    def test_the_same_declaration_in_the_export_preview_has_no_such_hint(self):
        problems = start_frame_hint_problems("the export arm with a named start frame",
                                             self.export_named["blob"], EXPORT, NAMED_START)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_hint_arms_turn_that_criterion_red_when_they_are_swapped(self):
        control = start_frame_hint_problems("the real-time arm with a named start frame",
                                            self.real_time_named["blob"], REAL_TIME, NAMED_START)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        swapped = start_frame_hint_problems("the real-time arm with a named start frame",
                                            self.export_named["blob"], REAL_TIME, NAMED_START)
        self.assertTrue(problems_named(swapped, HINT),
                        "a run that never printed the hint passes as the real-time arm: %r" % (swapped,))
        other = start_frame_hint_problems("the export arm with a named start frame",
                                          self.real_time_named["blob"], EXPORT, NAMED_START)
        self.assertTrue(problems_named(other, HINT),
                        "a run whose answer carries the hint passes as the export arm: %r" % (other,))
        wrong_start = start_frame_hint_problems("the real-time arm with a named start frame",
                                                self.real_time_named["blob"], REAL_TIME, NAMED_START + 1)
        self.assertTrue(problems_named(wrong_start, START_FRAME_CELL),
                        "a hint that names another start frame is still judged as fine: %r" % (wrong_start,))



if __name__ == "__main__":
    unittest.main(verbosity=2)
