#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
from test_92_control_port import Port           # noqa: E402

import tmp_root                                 # noqa: E402

from switch_reset_support import (CURRENT_STATE,
                               EXPORT,
                               HINT,
                               NAMED_START,
                               REAL_TIME,
                               START_FRAME_CELL,
                               WALK,
                               WORLD_START,
                               cell_line_fields,
                               entry_arm,
                               fields,
                               fold,
                               problems_named,
                               the_from_the_start_arm,
                               the_real_time_world_seeded_at_start_arm)

WALK_PREFIX = "WALK "


def the_walked_frames(blob):
    """这一跑走过的帧号（每一帧一条 WALK 行）：走没走过由它自己说的那一行答，不由时长或运气答。"""
    return [fields(line[len(WALK_PREFIX):]).get("frame") for line in (blob or "").splitlines()
            if line.startswith(WALK_PREFIX)]

def start_frame_hint_problems(label, blob, cell, named_start):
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
        #   走路的那一臂是导出预览这一臂（实时预览那一臂开在命名帧上、不走路）：走过没走过由它自己印的
        #   那几行说，于是"从起点帧开始的那份世界"这句话下面真的有三帧画面，不是开场那一拍。
        walked = the_walked_frames(self.from_the_start["blob"])
        self.assertEqual(walked, [str(frame) for frame in WALK],
                         "the arm did not walk the frames it says it walks (%r): its readings would be those of"
                         " the opening alone" % (walked,))
        previews = [fields(line[len(WALK_PREFIX):]).get("preview") for line in self.from_the_start["blob"].splitlines()
                    if line.startswith(WALK_PREFIX)]
        self.assertEqual(set(previews), {EXPORT},
                         "the walk ran in %r, not in the export preview: the frames it walked are not the ones this"
                         " arm reads" % (previews,))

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
