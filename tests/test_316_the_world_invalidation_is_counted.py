#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：物理侧先长出自己的账（世界失效那一半）。这一条被票 08 改形。

改形（票 08）：
- 原来判什么：一趟里"这一帧的编辑触到物理"与"没触到"两格之和等于同一份读数里的 evaluations，而"没触到"
  那一格恒 0 —— 那时没有闭包，每一帧被问过一次世界，两格因此只是帧数的两半（票 01 的起点）。
- 改成判什么：两格数的是**编辑**，不是帧。于是：一趟没有被点名要编辑的 run 两格都是 0（它求值了那么多帧，
  两格一格都不动 —— 这就把它与"evaluations 的副本"分开了）；一趟在没有世界的时候被点名要一个键也是 0
  （没有世界可碰，那一笔不判）；把一份读数里"没触到"那一格改大，判定必红并点名那一格。
- 为什么不是弱化：旧口径钉的是"今天每一帧都落在第一格"这个起点，而票 08 之后它按定义不再成立（有编辑才
  有账）。新口径钉的是这一格回答的那件事（编辑），并且它有一条自己的反证（改一格必红）。"两格之和等于
  编辑次数、且两格都非 0"由票 08 在真编辑上判：tests/test_344 / test_345 一趟正好被点名要一个键。

判不了什么：不判这一格背后的闭包对不对（那是 test_344/345/346）；不判没有编辑的一趟里世界重建了几次
（那是 rewinds 与 report_builds 那一族，test_292 与 test_344 判）；不读源码文本，不取钟。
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
BONE = "先端"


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
    if proc.returncode != 0 or data is None or not data.get("ok"):
        raise AssertionError("%s failed (rc=%d):\n%s\n%s" % (where, proc.returncode, proc.stdout, proc.stderr))


def cells_of(data, where):
    """两格 + 这一趟求值了几帧（四格都要是整数，缺一格就是结论）。"""
    values = []
    for name in (TOUCHED, UNTOUCHED, "evaluations"):
        value = (data or {}).get(name)
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: the reading carries no whole number in %r (it reads %r): this cell is what"
                                 " the criterion is about" % (where, name, value))
        values.append(value)
    return values


def silence_problems(data, where, edits):
    """一趟只被点名要了 edits 次编辑：两格都必须是 0（没有编辑可判）或者恰好分掉那几次。"""
    problems = []
    try:
        touched, untouched, evaluations = cells_of(data, where)
    except AssertionError as problem:
        return [str(problem)]
    if touched + untouched != edits:
        problems.append("%s: the two cells read touched=%d and untouched=%d and sum to %d, expected %d (this run was"
                        " asked for %d edit(s)): these two cells count edits, not frames (%d frame(s) were"
                        " evaluated here)"
                        % (where, touched, untouched, touched + untouched, edits, edits, evaluations))
    if edits == 0 and evaluations <= 0:
        problems.append("%s: the run evaluated no frame at all, so 'the cells stay still although frames were"
                        " walked' is not answered by it" % where)
    return problems


class TheWorldInvalidationIsCounted(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.scrub_proc, cls.scrub = dump("scrub", "--scrub", "0,1,2")
        cls.play_proc, cls.play = dump("play", "--play", "0-3")
        cls.blind_proc, cls.blind = dump("no-world", "--profile", "none", "--scrub", "0,1,2",
                                         "--edit-key", "1:1:%s:0,0,0.1" % BONE)
        for tag, proc, data in (("the scrub run", cls.scrub_proc, cls.scrub),
                                ("the play run", cls.play_proc, cls.play),
                                ("the run without a world", cls.blind_proc, cls.blind)):
            premise(proc, data, tag)
        print("[T316] A: scrub -> %r; play -> %r; a run without a world that was asked for one key -> %r"
              " (touched, untouched, evaluations)"
              % (cells_of(cls.scrub, "the scrub run"), cells_of(cls.play, "the play run"),
                 cells_of(cls.blind, "the run without a world")))

    def test_a_run_that_was_asked_for_no_edit_moves_neither_cell(self):
        problems = silence_problems(self.scrub, "the scrub run", 0)
        problems += silence_problems(self.play, "the play run", 0)
        if cells_of(self.scrub, "the scrub run")[2] == cells_of(self.play, "the play run")[2]:
            problems.append("the scrub run and the play run evaluated the same number of frames (%d): the two arms"
                            " of this criterion would be the same arm twice"
                            % cells_of(self.scrub, "the scrub run")[2])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T316] B: %d and %d frame(s) evaluated and the two cells did not move in either arm"
              % (cells_of(self.scrub, "the scrub run")[2], cells_of(self.play, "the play run")[2]))

    def test_an_edit_without_a_world_judges_nothing(self):
        problems = silence_problems(self.blind, "the run without a world", 0)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T316] C: with --profile none there is no world to reach, so the edit this run was asked for moves"
              " neither cell")

    def test_a_reading_that_moves_a_cell_is_red(self):
        doctored = json.loads(json.dumps(self.scrub))
        doctored[UNTOUCHED] = 3
        problems = silence_problems(doctored, "the doctored reading", 0)
        self.assertTrue(problems, "a reading whose cells move although the run was asked for no edit is still judged"
                                  " as fine")
        joined = " ".join(problems)
        self.assertIn("touched=", joined, "the red does not name the first cell it is about: %r" % (problems,))
        self.assertIn("untouched=", joined, "the red does not name the second cell it is about: %r" % (problems,))
        self.assertIn("doctored", joined)
        print("[T316] D: %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
