#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01 的反证：把读数从判据这一侧改坏，368 的两条判据必红并点名。

368 判两件事：顶级行是镜头 + 每一份模型，以及每份模型自己那一棵逐格是它那份资产的行。这一支不碰产品，
只把 368 从产品那里拿到的干净读数复制一份、改掉其中一格，再喂回 368 自己的判定函数：

一、干净读数在两条判据上是绿的（正控：红的不是判据本身）。
二、roots 声称只有一棵树 / 少了最后一棵：顶级行那一条必红，并点名期望的与拿到的顶级行。
三、镜头那一行被改到一棵模型下面：顶级行那一条必红并点名 camera:0。
四、第三棵树的一行被换成第一棵树的身份（声称它属于另一棵）：逐棵那一条必红并点名那一行。
五、两棵树交换了位置：逐棵那一条必红并点名期望的顺序与拿到的顺序。

为什么这不是弱化：每一条伪造都只改读数里的一格，判定函数读的正是那一格；产品那边一格都没有为它开口子
（这一批不许再有 $MMDM_* 反证开关，产品里一条都没有）。

判不了什么：
- 判不了"伪造不出来的那一种"：这里每一条都能从读数上伪造，所以 368 连正控一起留着。
- 不判像素、不判折叠、不判拖拽（射程之外）。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_368_the_outline_holds_every_model import (  # noqa: E402
    WANT_ROOTS, the_expected_trees, the_readings, top_level_problems, tree_problems)


def a_copy(reading):
    return json.loads(json.dumps(reading))


def the_row(reading, identity):
    for row in reading.get("rows") or ():
        if row.get("identity") == identity:
            return row
    raise AssertionError("the clean reading holds no row %r: %r"
                         % (identity, [row.get("identity") for row in reading.get("rows") or ()]))


def with_the_trees_swapped(reading):
    """把第一棵树挪到最后一棵之后：顺序变了，身份一格没变。"""
    rows = reading["rows"]
    starts = [index for index, row in enumerate(rows) if row.get("kind") == "model"]
    if len(starts) != 3:
        raise AssertionError("the clean reading holds %d model row(s), not 3" % len(starts))
    first, second, third = starts
    reading["rows"] = [rows[0]] + rows[second:third] + rows[third:] + rows[first:second]
    reading["roots"] = ["camera:0", "model:1", "model:2", "model:0"]
    return reading


class TheForgedReadingsGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.empty, cls.clean, _state = the_readings("t369-forged")
        cls.expected = the_expected_trees()

    def test_1_the_clean_reading_is_green_on_both_judgements(self):
        self.assertEqual(top_level_problems(self.clean, WANT_ROOTS, "the control"), [],
                         "the control reading is judged red by the top-level criterion")
        self.assertEqual(tree_problems(self.clean, self.expected, "the control"), [],
                         "the control reading is judged red by the per-tree criterion")

    def test_2_a_reading_that_claims_one_tree_is_red_and_names_it(self):
        forged = a_copy(self.clean)
        forged["roots"] = ["camera:0", "model:0"]
        problems = top_level_problems(forged, WANT_ROOTS, "the forged reading")
        self.assertTrue(problems, "a reading that claims one tree beside the camera is judged green: this"
                                  " criterion cannot tell a forest from a single tree")
        joined = " ".join(problems)
        self.assertIn("model:2", joined, joined)
        self.assertIn("expected", joined, joined)
        print("[T369] A: %s" % problems[0][:240])

    def test_3_a_reading_that_drops_the_last_tree_is_red(self):
        forged = a_copy(self.clean)
        forged["roots"] = WANT_ROOTS[:-1]
        problems = top_level_problems(forged, WANT_ROOTS, "the forged reading")
        self.assertTrue(problems, "a reading with one top-level row fewer than the scene's models is judged green")
        self.assertIn("model:2", " ".join(problems))

    def test_4_a_camera_row_moved_under_a_model_is_red(self):
        forged = a_copy(self.clean)
        the_row(forged, "camera:0")["parent"] = "model:0"
        the_row(forged, "camera:0")["level"] = 1
        forged["roots"] = [identity for identity in forged["roots"] if identity != "camera:0"]
        problems = top_level_problems(forged, WANT_ROOTS, "the forged reading")
        self.assertTrue(problems, "a reading that hangs the camera row under a model is judged green")
        self.assertIn("camera:0", " ".join(problems))
        print("[T369] B: %s" % problems[0][:240])

    def test_5_a_row_that_claims_another_tree_is_red(self):
        forged = a_copy(self.clean)
        victim = None
        for row in forged.get("rows") or ():
            if row.get("kind") == "bone" and str(row.get("identity", "")).startswith("model:2/"):
                victim = row
                break
        self.assertIsNotNone(victim, "the clean reading holds no bone row of the third tree: %r"
                             % ([row.get("identity") for row in forged.get("rows") or ()],))
        victim["identity"] = "bone:0"
        problems = tree_problems(forged, self.expected, "the forged reading")
        self.assertTrue(problems, "a row of the third tree that claims to be the first tree's row is judged green")
        joined = " ".join(problems)
        self.assertIn("bone:0", joined, joined)
        self.assertIn("model 2", joined, joined)
        print("[T369] C: %s" % problems[0][:240])

    def test_6_two_trees_swapped_are_red_and_name_the_order(self):
        forged = with_the_trees_swapped(a_copy(self.clean))
        problems = tree_problems(forged, self.expected, "the forged reading")
        self.assertTrue(problems, "a reading that puts the first tree last is judged green")
        joined = " ".join(problems)
        self.assertIn("order", joined, joined)
        self.assertIn("[1, 2, 0]", joined, joined)
        print("[T369] D: %s" % problems[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
