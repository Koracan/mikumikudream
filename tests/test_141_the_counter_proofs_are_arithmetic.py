#!/usr/bin/env python3
"""纯算术反证那一族：把喂进来的读数（或那份声明的副本）动一手脚，再喂给同一组判函数 —— 一个进程都不起。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_102_command_phases.py: ThePresentHalfComesOutOfTheUnnamedBand
  * tests/test_131_the_old_face_is_deleted.py: TheCounterProofs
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
    PRESENT_PHASE,
    fold,
    the_present_half_names_money_problems,
    unnamed_ms_per_beat,
)
from test_131_the_old_face_is_deleted import (
    mcp_verb_problems,
    module_problems,
    naming_problems,
    payload_problems,
)


class ThePresentHalfComesOutOfTheUnnamedBandTest(unittest.TestCase):
    """每拍**无名**那一段 = 每拍进程 CPU − 有名各相之和：新那一相必须真的把那一半从无名里挪走。

    这里喂进来的是**读数**：进程外那台量尺（GetProcessTimes 差 ÷ 拍数）与相位块都是喂进来的数，
    所以这条判的是**读数的形状**（那一相真的在有名的那一半里，不是加了一格空读数），不是机器上那段
    有多大 —— 那一段的大小是墙钟结论，住 bench 与真资产括号（ADR-0037 / ADR-0040 决定 5）。
    """

    #: 喂进来的形状：票 01「收尾后重量」那一节的量级（每拍工作 ≈4.2 ms、每拍进程 CPU ≈7.3 ms）。
    #: 它们是这一条判据的**输入**，不是本模块在机器上量到的东西。
    BEATS = 180
    CPU_MS_PER_BEAT = 7.3
    NAMED_MS_PER_BEAT = {"real_time_world_advance": 3.9, "viewport_assembly": 0.3, PRESENT_PHASE: 1.6}

    @classmethod
    def fed(cls, present_ms_per_beat):
        """一份喂进来的读数：那三相按每拍的大小摊到这一段上，别的相一格不占。"""
        delta = {}
        for name in PHASE_NAMES:
            per_beat = cls.NAMED_MS_PER_BEAT.get(name, 0.0)
            if name == PRESENT_PHASE:
                per_beat = present_ms_per_beat
            delta[name] = {CALLS_KEY: cls.BEATS, MS_KEY: round(per_beat * cls.BEATS, 6)}
        return delta

    def test_the_present_half_comes_out_of_the_unnamed_band(self):
        #   控制臂：这一相记着自己那一段 ⇒ 无名那一段比"它记成 0"的那一份小，而且小的正好是它。
        delta = self.fed(self.NAMED_MS_PER_BEAT[PRESENT_PHASE])
        problems = the_present_half_names_money_problems("a fed reading", self.CPU_MS_PER_BEAT * self.BEATS,
                                                         self.BEATS, delta)
        self.assertEqual(problems, [], "\n".join(problems))
        with_it = unnamed_ms_per_beat(self.CPU_MS_PER_BEAT * self.BEATS, delta, self.BEATS)
        without = unnamed_ms_per_beat(self.CPU_MS_PER_BEAT * self.BEATS,
                                      dict(delta, **{PRESENT_PHASE: {CALLS_KEY: 0, MS_KEY: 0.0}}),
                                      self.BEATS)
        print("[T102] the unnamed band of the fed reading: %.3f ms/beat with %s named, %.3f ms/beat with"
              " it recorded as 0 (fed readings, not this machine)" % (with_it, PRESENT_PHASE, without))

    def test_a_present_half_recorded_as_zero_puts_that_money_back_into_the_unnamed_band(self):
        #   反证臂：同一份读数，只有这一相记成 0（别的一格都不动）⇒ 这一条必须红并点名它。
        delta = self.fed(0.0)
        problems = the_present_half_names_money_problems("a fed reading whose present half is 0",
                                                         self.CPU_MS_PER_BEAT * self.BEATS, self.BEATS, delta)
        self.assertTrue(problems, "a phase recorded as 0 ms is judged as naming the money: %s"
                        % json.dumps(delta))
        self.assertIn(PRESENT_PHASE, "\n".join(problems),
                      "when it goes red it has to name the phase it judged: %s" % problems)
        print("[T102] counter-proof arm: red as it must be -- %s" % fold("\n".join(problems)))

    def test_a_reading_without_that_phase_at_all_is_red_too(self):
        #   第二张坏读数：那一格整个缺席（相位账里没有这个名字）。同一件事的另一面。
        delta = {name: reading for name, reading in self.fed(1.6).items() if name != PRESENT_PHASE}
        problems = the_present_half_names_money_problems("a fed reading that has no such phase",
                                                         self.CPU_MS_PER_BEAT * self.BEATS, self.BEATS, delta)
        self.assertTrue(problems, "a reading that carries no %s at all is judged as fine" % PRESENT_PHASE)
        self.assertIn(PRESENT_PHASE, "\n".join(problems),
                      "when it goes red it has to name the phase that is missing: %s" % problems)


class TheCounterProofsTest(unittest.TestCase):
    """反证：喂一份**假的**取数给同一组判据函数 ⇒ 必须红并点名。"""

    def test_a_payload_that_still_carries_the_block_is_red_and_names_it(self):
        payload = {"operators": [], "python_module": {}, "session": []}
        problems = payload_problems(payload, '"session": [],', [])
        self.assertTrue(problems, "a payload that still has that block is reported as clean => it spins on nothing")
        self.assertIn("'session' block", " ".join(problems))
        # 正控：同一份判据喂**这一版**的取数必须绿。
        good = payload_problems({"operators": [], "python_module": {}}, "{\n}", [])
        self.assertEqual(good, [])

    def test_a_module_that_still_has_the_namespace_is_red_and_names_it(self):
        problems = module_problems(True, ["state", "open_model"], [])
        self.assertTrue(problems, "a module that still has that namespace is reported as clean")
        self.assertIn("session", " ".join(problems))
        self.assertEqual(module_problems(False, [], []), [])

    def test_a_refusal_that_still_uses_the_old_name_is_red_and_names_it(self):
        problems = naming_problems({"state": "[FAIL] session.state: refusing: nothing was done"}, ["state"])
        self.assertTrue(problems, "a refusal that still calls it session.state is reported as clean")
        self.assertIn("session.state", " ".join(problems))
        self.assertEqual(naming_problems({"state": "[FAIL] state: refusing: nothing was done"}, ["state"]), [])
        # 少一条读数也不许静默过去（那份取数没到齐时判据得红）。
        self.assertTrue(naming_problems({}, ["state"]), "a missing reading passes => it spins on nothing")

    def test_mcp_verbs_are_read_off_the_usage_text(self):
        problems = mcp_verb_problems(["op", "py", "session"], "  mmdm-mcp session <name> [value ...]")
        self.assertTrue(problems)
        self.assertIn("session", " ".join(problems))
        self.assertEqual(mcp_verb_problems(["op", "py", "status"], "  mmdm-mcp op <operator>"), [])
