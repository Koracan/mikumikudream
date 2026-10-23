#!/usr/bin/env python3
"""整跑的算术反证。

原来这里还住着四条「旧面已删」的单元用例（payload/module/naming/mcp 四个 helper 各一条），
它们随 test_131 的整份删除一起消失：判的是上一版命名空间的缺席，旧名字没了就永远绿。
重新立的条件：产品自己把「这一版还有没有那个命名空间」作为一格读数报出来。
"""
import os
import sys
import json
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root

from test_102_command_phases import (
    CALLS_KEY,
    MS_KEY,
    PHASE_NAMES,
    WINDOW_HALF_PHASES,
    fold,
    the_window_half_names_money_problems,
    unnamed_ms_per_beat,
)
class TheWindowHalvesComeOutOfTheUnnamedBandTest(unittest.TestCase):

    # 每拍工作约 4.2 ms、每拍进程 CPU 约 7.3 ms 是喂进来的输入，不是本模块量到的
    BEATS = 180
    CPU_MS_PER_BEAT = 7.3
    NAMED_MS_PER_BEAT = {"real_time_world_advance": 3.9, "viewport_assembly": 0.3}
    #   一拍到窗口的钱分两格：交接 0.8 ms/拍、上传+画 0.8 ms/拍（喂进来的输入）
    HAND_OVER_MS_PER_BEAT = 0.8
    UPLOAD_AND_DRAW_MS_PER_BEAT = 0.8

    @classmethod
    def fed(cls, hand_over_ms_per_beat, upload_and_draw_ms_per_beat):
        halves = dict(zip(WINDOW_HALF_PHASES, (hand_over_ms_per_beat, upload_and_draw_ms_per_beat)))
        delta = {}
        for name in PHASE_NAMES:
            per_beat = cls.NAMED_MS_PER_BEAT.get(name, 0.0)
            if name in halves:
                per_beat = halves[name]
            delta[name] = {CALLS_KEY: cls.BEATS, MS_KEY: round(per_beat * cls.BEATS, 6)}
        return delta

    def test_the_two_halves_of_the_beat_come_out_of_the_unnamed_band(self):
        delta = self.fed(self.HAND_OVER_MS_PER_BEAT, self.UPLOAD_AND_DRAW_MS_PER_BEAT)
        problems = the_window_half_names_money_problems("a fed reading", self.CPU_MS_PER_BEAT * self.BEATS,
                                                        self.BEATS, delta)
        self.assertEqual(problems, [], "\n".join(problems))
        with_it = unnamed_ms_per_beat(self.CPU_MS_PER_BEAT * self.BEATS, delta, self.BEATS)
        blanked = dict(delta)
        for name in WINDOW_HALF_PHASES:
            blanked[name] = {CALLS_KEY: 0, MS_KEY: 0.0}
        without = unnamed_ms_per_beat(self.CPU_MS_PER_BEAT * self.BEATS, blanked, self.BEATS)
        print("[T102] the unnamed band of the fed reading: %.3f ms/beat with %s named, %.3f ms/beat with"
              " them recorded as 0 (fed readings, not this machine)"
              % (with_it, " and ".join(WINDOW_HALF_PHASES), without))

    def test_a_half_recorded_as_zero_puts_that_money_back_into_the_unnamed_band(self):
        delta = self.fed(self.HAND_OVER_MS_PER_BEAT, 0.0)
        problems = the_window_half_names_money_problems("a fed reading whose upload-and-draw half is 0",
                                                        self.CPU_MS_PER_BEAT * self.BEATS, self.BEATS, delta)
        self.assertTrue(problems, "a phase recorded as 0 ms is judged as naming the money: %s"
                        % json.dumps(delta))
        self.assertIn(WINDOW_HALF_PHASES[1], "\n".join(problems),
                      "when it goes red it has to name the phase it judged: %s" % problems)
        print("[T102] counter-proof arm: red as it must be -- %s" % fold("\n".join(problems)))

    def test_a_reading_without_that_phase_at_all_is_red_too(self):
        delta = {name: reading for name, reading in self.fed(self.HAND_OVER_MS_PER_BEAT,
                                                            self.UPLOAD_AND_DRAW_MS_PER_BEAT).items()
                 if name != WINDOW_HALF_PHASES[1]}
        problems = the_window_half_names_money_problems("a fed reading that has no such phase",
                                                        self.CPU_MS_PER_BEAT * self.BEATS, self.BEATS, delta)
        self.assertTrue(problems, "a reading that carries no %s at all is judged as fine"
                        % WINDOW_HALF_PHASES[1])
        self.assertIn(WINDOW_HALF_PHASES[1], "\n".join(problems),
                      "when it goes red it has to name the phase that is missing: %s" % problems)
