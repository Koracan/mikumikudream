#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13 的反证：把"节拍之后每一份模型都重跑 FK"退回去，第一条判据必红。

注入是产品级的：$MMDM_REPUBLISH_EVERY_MODEL=1 让写回之后那一趟对每一份模型都跑 FK 那一趟（就是这个改动之前
的样子），产品自己在打开时往 stderr 打一行 [WARN] ... TEST INJECTION ...。读数与第一条判据同一支器械、同一个
两模型工程、同一段"一次拖动配上播放"（见 test_335）。

判什么
------
一、产品自己说出这是注入：那一行点名 $MMDM_REPUBLISH_EVERY_MODEL=1，带 [WARN] 与 TEST INJECTION。
二、不注入的那一臂是绿的（第一条判据在这份读数上没有问题）：红的不是判据本身。
三、注入那一臂上第一条判据必红，且红里点名判什么（哪一份模型）/ 期望什么 / 实际拿到什么。
四、注入只改 fk 与 fk_per_model 两格：其余每一格逐位相同，包含每一批的字节摘要、姿态号、骨矩阵字节与形态权重
   字节——这是"省掉的那一趟不改一个字节"这一条。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一到三读的是产品自报的读数与它自己那一行警告，不读源码文本；四判的是两臂逐格相等，与"哪一份模型被跳过"
存在哪儿、用什么标记表示无关。换一种同样正确的注入写法（例如换掉判定的入口）只要读数差与警告名还在，它就绿。

判不了什么
----------
- 不判别的注入：这一支只退"要不要重跑 FK"这一件事，退不到写回之后那一趟本身（那是 12 的事）。
- 不判时长：两臂一格墙钟也没有。
"""
import sys
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402
import test_335_the_republish_asks_each_model as base  # noqa: E402

EVERY_MODEL = "MMDM_REPUBLISH_EVERY_MODEL"

#: 注入只许改这两格：fk 是逐模型那一列的和，所以它跟着走；其余每一格都必须逐位相同。
MOVED = ("fk", "fk_per_model")


def a_run(injected):
    project = base.two_model_project("t336-two-models")
    extra = {EVERY_MODEL: "1"} if injected else {}
    reading = instrument.read(base.UNIT, cwd=ROOT,
                              args=("--project", project, "--frame", "0", "--steps", str(base.STEPS)),
                              env=base.clean_environment(**extra), hint=base.UNIT_HINT)
    if reading.returncode != 0:
        raise AssertionError("the instrument ended rc=%d, so this run has no reading to judge:\n%s\n%s"
                             % (reading.returncode, reading.text[-3000:], reading.stderr[-3000:]))
    return {"rows": reading.keeps(), "models": base.models_of(project), "stderr": reading.stderr}


_RUNS = {}


def run(injected):
    if injected not in _RUNS:
        _RUNS[injected] = a_run(injected)
    return _RUNS[injected]


class TheEveryModelRepublishIsRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.good = run(False)
        cls.injected = run(True)

    def test_the_product_says_the_injection_is_on(self):
        text = self.injected["stderr"]
        self.assertIn(EVERY_MODEL, text, "the injected arm's stderr does not name %s at all: %r"
                      % (EVERY_MODEL, text[-800:]))
        self.assertIn("[WARN]", text)
        self.assertIn("TEST INJECTION", text)
        line = [row for row in text.splitlines() if "TEST INJECTION" in row][0]
        print("[T336] A: %s" % line[:200])

    def test_the_control_arm_passes_the_criterion(self):
        problems = base.still_model_problems(self.good["rows"], self.good["models"], "the control arm")
        self.assertEqual(problems, [], "the control arm is not green, so the counter-proof would spin on"
                                       " nothing:\n%s" % "\n".join(problems))
        print("[T336] B: the control arm holds: the model without rigid bodies does not pay the beat")

    def test_the_injected_arm_is_red_and_names_what_it_reads(self):
        red = base.still_model_problems(self.injected["rows"], self.injected["models"], "the injected arm")
        self.assertTrue(red, "an arm that runs the FK pass for every model still passes as \"the model nothing"
                             " touched does not pay the beat\": the criterion spins on nothing")
        joined = " ".join(red)
        self.assertIn("no write-back, no candidate pose and no IK touched it", joined,
                      "the red does not say what it judged: %s" % joined[:400])
        self.assertIn("scene index 1", joined, "the red does not name which model paid: %s" % joined[:400])
        self.assertIn("expected 1", joined, "the red does not say what it expected: %s" % joined[:400])
        opened = base.point(self.injected["rows"], "held/opened", "the injected arm")
        last = base.point(self.injected["rows"], "held/beat-%d" % base.STEPS, "the injected arm")
        print("[T336] C: injected opened %r -> held/beat-%d %r -> %s"
              % (base.column_of(opened, "the injected arm"), base.STEPS,
                 base.column_of(last, "the injected arm"), red[0][:220]))

    def test_the_injection_changes_nothing_but_the_fk_cells(self):
        good = dict((row["name"], row) for row in self.good["rows"])
        injected = dict((row["name"], row) for row in self.injected["rows"])
        self.assertEqual(sorted(good), sorted(injected), "the two arms do not even report the same points")
        cells = [name for name in base.point(self.good["rows"], "held/opened", "the control arm")
                 if name not in ("tag", "line", "name") and name not in MOVED]
        differences = 0
        for name in sorted(good):
            for cell in cells:
                self.assertEqual(good[name][cell], injected[name][cell],
                                 "the injection moved %r at %r (%r -> %r): what this beat dropped is the FK pass,"
                                 " not one byte of the picture"
                                 % (cell, name, good[name][cell], injected[name][cell]))
                if good[name][cell] != injected[name][cell]:
                    differences += 1
        self.assertEqual(differences, 0)
        self.assertNotEqual(good["held/beat-%d" % base.STEPS]["fk_per_model"],
                            injected["held/beat-%d" % base.STEPS]["fk_per_model"],
                            "the two arms report the same per-model column: this arm never took the FK pass away")
        print("[T336] D: %d point(s) x %d cell(s) identical, only fk/fk_per_model differ"
              % (len(good), len(cells)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
