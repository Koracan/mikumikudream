#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：物理侧先长出自己的账（世界失效那一半）。

这一条判什么：

一、dump 的读数里多出两格：这一跑走过的每一帧被判定成"触到物理"或"没触到物理"各几次。今天背后还没有
   那句闭包，所以每一帧都落在"触到"那一格里，另一格是 0。这两格的和必须等于同一份读数里自报的求值次数
   —— 每一帧被求值之前都被问过一次世界，所以两格加起来就是"这一跑问了几次"。
二、两格真的会动：同一份判据喂一份弄坏的读数（把"没触到"那一格改成 3）必红并点名那个和；干净读数上它是
   绿的（改答案里的值，不动产品）。

不判什么：不判"没触到"那一格在 08 之后怎么动（今天它恒 0，那是这条票的起点，不是结论）；不判两格背后的
判定对不对 —— 今天它背后没有闭包，它们的和等于编辑次数，其它什么也不说明；不判没有步进器的那一趟
（--profile none：没有世界可问，两格都是 0 而求值照常进行，这一条只判有世界的那两趟）；不读源码文本，
不取钟。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

from physics_invariants_support import run_cli  # noqa: E402

TMP = tmp_root.tmp_dir("t316-world-invalidation-cells")

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
TOUCHED = "world_edits_touched"
UNTOUCHED = "world_edits_untouched"


def dump(name, *argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--output", path, *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s failed (rc=%d):\n%s\n%s" % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s wrote no --output document:\n%s" % (where, proc.stdout))


def cells_of(data, where):
    """两格 + 同一份读数里的求值次数（三格都要是整数，缺一格就是结论）。"""
    values = []
    for name in (TOUCHED, UNTOUCHED, "evaluations"):
        value = (data or {}).get(name)
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: the reading carries no whole number in %r (it reads %r): this cell is what"
                                 " the criterion is about" % (where, name, value))
        values.append(value)
    return values


def invalidation_problems(data, where):
    problems = []
    try:
        touched, untouched, evaluations = cells_of(data, where)
    except AssertionError as problem:
        return [str(problem)]
    if touched + untouched != evaluations:
        problems.append("%s: the two cells read touched=%d and untouched=%d, and they have to sum to the %d"
                        " frame(s) this run evaluated (every frame is asked about the world once before it is"
                        " evaluated): they sum to %d" % (where, touched, untouched, evaluations, touched + untouched))
    if touched <= 0:
        problems.append("%s: the cell for 'this frame touched the world' reads %d although the run evaluated %d"
                        " frame(s): a cell that never moves is not a reading"
                        % (where, touched, evaluations))
    if untouched != 0:
        problems.append("%s: the cell for 'this frame touched no physics' reads %d, expected 0: nothing decides yet"
                        " whether an edit reaches the world's inputs, so every frame falls in the other cell -- this"
                        " is the starting point, not the conclusion" % (where, untouched))
    return problems


class TheWorldInvalidationIsCounted(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.scrub_proc, cls.scrub = dump("scrub", "--scrub", "0,1,2")
        cls.play_proc, cls.play = dump("play", "--play", "0-3")
        for tag, proc, data in (("the scrub run", cls.scrub_proc, cls.scrub),
                                ("the play run", cls.play_proc, cls.play)):
            premise(proc, data, tag)

    def test_every_evaluated_frame_lands_in_one_of_the_two_cells(self):
        problems = invalidation_problems(self.scrub, "the scrub run")
        problems += invalidation_problems(self.play, "the play run")
        if cells_of(self.scrub, "the scrub run")[2] == cells_of(self.play, "the play run")[2]:
            problems.append("the scrub run and the play run evaluated the same number of frames (%d): the two arms"
                            " of this criterion would be the same arm twice"
                            % cells_of(self.scrub, "the scrub run")[2])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T316] A: scrub -> %r; play -> %r (touched, untouched, evaluations)"
              % (cells_of(self.scrub, "the scrub run"), cells_of(self.play, "the play run")))

    def test_a_reading_that_breaks_the_sum_is_red(self):
        doctored = json.loads(json.dumps(self.scrub))
        doctored[UNTOUCHED] = 3
        problems = invalidation_problems(doctored, "the doctored reading")
        self.assertTrue(problems, "a reading whose two cells do not sum to its evaluations is still judged as fine")
        joined = " ".join(problems)
        self.assertIn("touched=", joined, "the red does not name the cell it is about: %r" % (problems,))
        self.assertIn("untouched=", joined, "the red does not name the second cell it is about: %r" % (problems,))
        self.assertIn("doctored", " ".join(problems))
        print("[T316] B: %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
