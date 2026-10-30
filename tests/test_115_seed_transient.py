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

from switch_reset_support import (EXPORT,
                               REAL_TIME,
                               SEED_BLEND,
                               SEED_HOLD,
                               WORLD_STEPS,
                               fold,
                               number_of,
                               problems_named,
                               reset_at_the_cursor_arm,
                               reset_lands_on_that_frame_problems,
                               the_reset_from_the_open_arm,
                               timeline_dump_arm)


class TheSeedTransientTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rt_dump = timeline_dump_arm(REAL_TIME)
        cls.ex_dump = timeline_dump_arm(EXPORT)
        cls.lag = reset_at_the_cursor_arm()
        cls.from_the_open = the_reset_from_the_open_arm()
        print("[T115] the seed transient: real-time steps=%s preroll=(%s,%s) evaluations=%s substeps=%s |"
              " export steps=%s preroll=(%s,%s) evaluations=%s substeps=%s"
              % (cls.rt_dump.get(WORLD_STEPS), cls.rt_dump.get(SEED_BLEND), cls.rt_dump.get(SEED_HOLD),
                 cls.rt_dump.get("evaluations"), cls.rt_dump.get("substeps"),
                 cls.ex_dump.get(WORLD_STEPS), cls.ex_dump.get(SEED_BLEND), cls.ex_dump.get(SEED_HOLD),
                 cls.ex_dump.get("evaluations"), cls.ex_dump.get("substeps")))
        print("[T115] the reset at the cursor frame: %s" % fold(cls.lag["log"], 700))
        #   改形（票 21）：这里的见证人原来是一个"以该帧为起点开会话"的实时世界（seeded_at_start）。那一份字节
        #   今天由开场那一次同帧重跑生产出来，而这一票把实时预览的同帧重跑拿掉了：它不再是一份刚播种的世界，
        #   于是不再能见证 reset。换成同一件事的第二段历史：开在该帧上的会话，在那一帧上 reset。
        #   原来判什么：reset 的字节 == 一个从该帧起跑的实时世界；改成判什么：reset 的字节 == 另一段历史
        #   （世界带着开场那一份、会话就开在该帧上）里同一个 reset 落下的字节。为什么不是弱化：两段历史差得更远
        #   （一段从起点帧走过来、一段开在该帧上），判的仍是"reset 落在那一帧上"这件字节事实。
        print("[T115] the reset frame's bytes: reset-at-the-cursor %s | a session opened on that frame,"
              " reset there %s | the world's own frame %s"
              % (cls.lag["reset_sha256"][:16], cls.from_the_open["reset_sha256"][:16],
                 cls.lag["world_sha256"][:16]))

    def test_the_reset_lands_on_that_frame_bit_for_bit(self):
        problems = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                      self.lag["reset_sha256"], self.from_the_open["reset_sha256"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_reset_that_landed_on_another_frame_turns_that_criterion_red(self):
        control = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                     self.lag["reset_sha256"], self.from_the_open["reset_sha256"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                      self.lag["world_sha256"], self.from_the_open["reset_sha256"])
        self.assertTrue(problems, "the world's own frame bytes pass as the reset's frame bytes")
        joined = "\n".join(problems)
        self.assertIn(self.lag["world_sha256"][:12], joined)
        self.assertIn(self.from_the_open["reset_sha256"][:12], joined)




if __name__ == "__main__":
    unittest.main(verbosity=2)

if __name__ == "__main__":
    unittest.main(verbosity=2)
