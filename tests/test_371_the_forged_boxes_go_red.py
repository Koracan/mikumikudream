#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支要拿 370 在真窗口里读到的那一份干净读数来伪造，所以它自己也起一扇窗口，
#   在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 02 的反证：把读数从判据这一侧改坏，370 的两条判定函数必红并点名。

这一支不碰产品，只把 370 从真窗口拿到的那一份干净读数复制一份、改掉其中一格，再喂回 370 自己的判定函数：

一、干净读数在两条判据上是绿的（正控：红的不是判据本身）。
二、选中那条线挪进展开符号那一格（旧版样式自己就画在那里：x=2、三像素宽）：矩形那一对必红，并点名线与符号。
三、文字那一格往左长到线上：必红并点名文字与线。
四、那条线一格都没有（width=0）：必红并点名它量不出东西。
五、indicator_toggles 写成 1：连点那一条必红并点名期望 3、实际 1。
六、indicator_presses 写成 1：同一条必红，并点名按下数没跟上。

为什么这不是弱化：每一条伪造都只改读数里的一格，判定函数读的正是那一格；产品那边一格都没有为它开口子
（这一批不许再有 $MMDM_* 反证开关，产品里一条都没有）。

判不了什么：
- 判不了"伪造不出来的那一种"：这里每一条都能从读数上伪造，所以 370 连正控一起留着。
- 不判像素颜色、不判字体：伪造只动这几格矩形与两个计数器。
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

from test_370_the_line_and_the_indicator import (  # noqa: E402
    PRESSED_ROW, PRESSES, apart_problems, press_problems, the_press_walk, the_root_reading)


def a_copy(reading):
    return json.loads(json.dumps(reading))


class TheForgedReadingGoesRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.clean = the_root_reading("forged")
        cls.walk = the_press_walk("forged")

    def test_1_the_clean_reading_is_green_on_both_judgements(self):
        self.assertEqual(apart_problems(self.clean, "the control"), [],
                         "the control reading is judged red by the three-boxes criterion")
        self.assertEqual(press_problems(self.walk, PRESSED_ROW, "the control"), [],
                         "the control reading is judged red by the presses criterion")

    def test_2_a_line_drawn_into_the_expanders_cell_is_red(self):
        forged = a_copy(self.clean)
        cell = forged["indicator_rect"]
        forged["selection_rect"] = {"x": cell["x"], "y": forged["selection_rect"]["y"],
                                   "width": forged["selection_rect"]["width"],
                                   "height": forged["selection_rect"]["height"]}
        problems = apart_problems(forged, "the forged reading")
        self.assertTrue(problems, "a drawing whose line stands in the expander's cell is judged green: this"
                                  " criterion cannot tell a line over the symbol from a line beside it")
        joined = " ".join(problems)
        self.assertIn("the selection's line", joined, joined)
        self.assertIn("the expander's cell", joined, joined)
        print("[T371] A: %s" % problems[0][:240])

    def test_3_a_name_that_grows_left_onto_the_line_is_red(self):
        forged = a_copy(self.clean)
        line = forged["selection_rect"]
        name = forged["text_rect"]
        forged["text_rect"] = {"x": line["x"], "y": name["y"],
                              "width": name["width"] + (name["x"] - line["x"]), "height": name["height"]}
        problems = apart_problems(forged, "the forged reading")
        self.assertTrue(problems, "a drawing whose name starts on the selection's line is judged green")
        joined = " ".join(problems)
        self.assertIn("the name", joined, joined)
        self.assertIn("the selection's line", joined, joined)
        print("[T371] B: %s" % problems[0][:240])

    def test_4_a_line_with_no_pixels_is_red(self):
        forged = a_copy(self.clean)
        forged["selection_rect"] = {"x": forged["selection_rect"]["x"], "y": forged["selection_rect"]["y"],
                                   "width": 0, "height": 0}
        problems = apart_problems(forged, "the forged reading")
        self.assertTrue(problems, "a reading that carries an empty line is judged green: then 'nothing overlaps'"
                                  " would be true of a drawing that has no line at all")
        self.assertIn("measures nothing", " ".join(problems), " ".join(problems))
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

    def test_6_a_press_count_of_one_is_red(self):
        forged = [a_copy(one) for one in self.walk]
        forged[-1]["indicator_presses"] = 1
        problems = press_problems(forged, PRESSED_ROW, "the forged reading")
        self.assertTrue(problems, "a reading whose press count stops at one after three presses is judged green")
        self.assertIn("indicator_presses", " ".join(problems), " ".join(problems))
        print("[T371] E: %s" % problems[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
