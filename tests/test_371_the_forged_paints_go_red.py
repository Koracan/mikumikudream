#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支要拿 370 在真窗口里读到的那一份干净读数来伪造，所以它自己也起一扇窗口，
#   在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""反证：把读数从判据这一侧改坏，370 的几条判定函数必红并点名。

这一支不碰产品，只把 370 从真窗口拿到的那一份干净读数复制一份、改掉其中一格，再喂回 370 自己的判定函数：

一、干净读数在这几条判据上都是绿的（正控：红的不是判据本身）。
二、两行同时写成 main（把一行 none 写成 main）：底色那一条必红，并点名两行与"只有一行"。
三、成员写成 main：必红并点名那一行是集合里的一员、被画成了当家那一档。
四、main 写成不加粗：字重那一条必红并点名当家的那一行。
五、indicator_toggles 写成 1：连点那一条必红并点名期望 3、实际 1。
六、文字那一格往左长到符号那一格上：矩形那一条必红并点名文字与符号。

为什么这不是弱化：每一条伪造都只改读数里的一格，判定函数读的正是那一格；产品那边一格都没有为它开口子
（这一批不许再有反证开关，产品里一条都没有）。

判不了什么：
- 判不了"伪造不出来的那一种"：这里每一条都能从读数上伪造，所以 370 连正控一起留着。
- 不判像素颜色、不判字形：row_paints 的 bold 与画家是同一句判定给的，这里能证明"加的粗与报的粗对不上"，
  证明不了真的画成了粗体。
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

from test_370_the_two_blues_and_the_indicator import (  # noqa: E402
    BONES, MAIN_ROW, PRESSED_ROW, PRESSES, apart_problems, paint_problems, press_problems, the_painted_reading,
    the_press_walk, the_root_reading, weight_problems)


def a_copy(reading):
    return json.loads(json.dumps(reading))


def the_row(reading, painted):
    """读数里被画成 painted 的第一行（伪造臂从这一行下手）。"""
    for entry in reading.get("row_paints") or []:
        if entry.get("paint") == painted:
            return entry
    raise AssertionError("the clean reading paints no row %r: %r" % (painted, reading.get("row_paints")))


class TheForgedReadingGoesRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.clean = the_root_reading("forged")
        cls.painted = the_painted_reading("forged")["view"]
        cls.walk = the_press_walk("forged")

    def test_1_the_clean_reading_is_green_on_every_judgement(self):
        self.assertEqual(apart_problems(self.clean, "the control"), [],
                         "the control reading is judged red by the two-boxes criterion")
        self.assertEqual(paint_problems(self.painted, BONES, MAIN_ROW, "the control"), [],
                         "the control reading is judged red by the paint criterion")
        self.assertEqual(weight_problems(self.painted, BONES, MAIN_ROW, "the control"), [],
                         "the control reading is judged red by the weight criterion")
        self.assertEqual(press_problems(self.walk, PRESSED_ROW, "the control"), [],
                         "the control reading is judged red by the presses criterion")

    def test_2_two_rows_painted_as_main_are_red_and_both_are_named(self):
        forged = a_copy(self.painted)
        other = the_row(forged, "none")
        other["paint"] = "main"
        problems = paint_problems(forged, BONES, MAIN_ROW, "the forged reading")
        self.assertTrue(problems, "a drawing with two rows painted as the main selection is judged green: this"
                                  " criterion cannot tell the one main row from two")
        joined = " ".join(problems)
        self.assertIn("got 2", joined, joined)
        self.assertIn(other["identity"], joined, joined)
        self.assertIn(MAIN_ROW, joined, joined)
        print("[T371] A: %s" % problems[0][:240])

    def test_3_a_member_painted_as_main_is_red_and_named(self):
        forged = a_copy(self.painted)
        member = the_row(forged, "member")
        member["paint"] = "main"
        problems = paint_problems(forged, BONES, MAIN_ROW, "the forged reading")
        self.assertTrue(problems, "a member row painted as the main selection is judged green: then the two blues"
                                  " are one")
        joined = " ".join(problems)
        self.assertIn(member["identity"], joined, joined)
        self.assertIn("expected 'member'", joined, joined)
        print("[T371] B: %s" % problems[0][:240])

    def test_4_a_main_row_that_is_not_bold_is_red_and_named(self):
        forged = a_copy(self.painted)
        the_row(forged, "main")["bold"] = False
        problems = weight_problems(forged, BONES, MAIN_ROW, "the forged reading")
        self.assertTrue(problems, "a reading whose main row is not bold is judged green: this criterion cannot tell"
                                  " the bold row from the plain one")
        joined = " ".join(problems)
        self.assertIn(MAIN_ROW, joined, joined)
        self.assertIn("bold=False", joined, joined)
        print("[T371] C: %s" % problems[0][:240])

    def test_5_a_toggle_count_of_one_is_red_and_names_the_expectation(self):
        forged = [a_copy(one) for one in self.walk]
        forged[-1]["indicator_toggles"] = 1
        problems = press_problems(forged, PRESSED_ROW, "the forged reading")
        self.assertTrue(problems, "a reading that says one of three presses flipped the expansion is judged green:"
                                  " this criterion cannot tell the click that lands from the click that does not")
        joined = " ".join(problems)
        self.assertIn("expected %d, got 1" % (PRESSES,), joined, joined)
        print("[T371] D: %s" % problems[0][:240])

    def test_6_a_name_that_grows_left_onto_the_expander_is_red(self):
        forged = a_copy(self.clean)
        cell = forged["indicator_rect"]
        name = forged["text_rect"]
        forged["text_rect"] = {"x": cell["x"], "y": name["y"],
                              "width": name["width"] + (name["x"] - cell["x"]), "height": name["height"]}
        problems = apart_problems(forged, "the forged reading")
        self.assertTrue(problems, "a drawing whose name starts on the expander's cell is judged green")
        joined = " ".join(problems)
        self.assertIn("the name", joined, joined)
        self.assertIn("the expander's cell", joined, joined)
        print("[T371] E: %s" % problems[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
