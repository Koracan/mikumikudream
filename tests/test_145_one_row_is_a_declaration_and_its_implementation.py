#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "session_state_shape_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is session_state_shape_test,"
             " declared in the test tier of src/operators/CMakeLists.txt")
NO_IMPLEMENTATION = 0
LEAST_ROWS = 20


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def read_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    return instrument.read(UNIT, cwd=ROOT)


def row_problems(rows):
    problems = []
    if not rows:
        problems.append("the instrument reported not one declaration row: this criterion would judge an empty"
                        " set, and 'one row is one declaration and its implementation' would be true of nothing")
        return problems
    seen = {}
    for row in rows:
        impl = row["impl"]
        if impl == NO_IMPLEMENTATION:
            problems.append("the row %r carries no implementation (impl=%d): a row can be added without anything"
                            " saying what it does" % (row["name"], impl))
            continue
        if impl in seen:
            problems.append("the rows %r and %r are one implementation (impl=%d): one row is one declaration"
                            " and its own implementation, not a second name over the first" %
                            (seen[impl], row["name"], impl))
            continue
        seen[impl] = row["name"]
    return problems


class OneRowIsADeclarationAndItsImplementationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.rows = cls.reading.session_decls()
        print("[T145] declaration rows the instrument reported: %d" % len(cls.rows))

    def test_the_instrument_ran_and_reported_the_table(self):
        self.assertEqual(self.reading.returncode, 0,
                         "the instrument did not finish (it only reads the session library's table; a row naming"
                         " an implementation the library does not define would not link at all):\n%s"
                         % fold(self.reading.all_text))
        self.assertGreaterEqual(len(self.rows), LEAST_ROWS,
                                "only %d declaration row(s) came out of the reading: this criterion would judge"
                                " nearly nothing\n%s" % (len(self.rows), fold(self.reading.all_text)))
        for name in ("set_frame", "select_bone", "save_project"):
            self.assertIn(name, [row["name"] for row in self.rows],
                          "%r is not in the rows the instrument reported" % name)

    def test_every_row_carries_its_own_implementation(self):
        problems = row_problems(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_implementation_cell_is_readable_and_not_one_row_shares_it(self):
        cells = dict((row["name"], row["impl"]) for row in self.rows)
        self.assertTrue(cells, "not one implementation cell was read: this pair of readings judges nothing")
        self.assertNotIn(NO_IMPLEMENTATION, cells.values(),
                         "these rows carry no implementation at all: %r"
                         % sorted(name for name, impl in cells.items() if impl == NO_IMPLEMENTATION))
        self.assertEqual(len(set(cells.values())), len(cells),
                         "%d rows and %d distinct implementation(s): two rows over one implementation is"
                         " exactly the shape this criterion forbids"
                         % (len(cells), len(set(cells.values()))))


class TheAgreementCanGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rows = read_unit().session_decls()

    def test_the_control_arm_is_silent(self):
        self.assertEqual(row_problems(self.rows), [])

    def test_two_rows_over_one_implementation_are_red_and_named(self):
        victim = self.rows[-1]["name"]
        donor = self.rows[0]["impl"]
        doctored = [dict(row, impl=donor) if row["name"] == victim else row for row in self.rows]
        problems = row_problems(doctored)
        self.assertTrue(problems, "two rows sharing one implementation stayed green => it spins on nothing")
        self.assertIn(victim, "\n".join(problems))
        self.assertIn(self.rows[0]["name"], "\n".join(problems))

    def test_a_row_whose_implementation_cell_is_gone_is_red_and_named(self):
        victim = self.rows[0]["name"]
        doctored = [dict(row, impl=NO_IMPLEMENTATION) if row["name"] == victim else row for row in self.rows]
        problems = row_problems(doctored)
        self.assertTrue(problems, "a row with no implementation stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_an_empty_table_turns_it_red(self):
        self.assertTrue(row_problems([]),
                        "an empty declaration table went green: then this criterion judged nothing")


#  这一族判不了的事（2026-10，判据不读源码之后）：下面几条原来逐字读源码文本，被读的那件事实
#  （某个记号在哪个文件里出现过几次）没有任何读数能替它说话，所以随源码扫描一起删掉：
#  - 「实现符号在 src/session/session_rows.h 里有声明、在 .cpp 里有定义，且没有定义两份」：
#    现在只剩链接期那一半 —— 一行名字指到一个不存在的实现时，这支器械根本链不出来（上面
#    test_the_instrument_ran_and_reported_the_table 会红）。反过来那一半判不了：一份实现被定义着、
#    却没有一行用它，运行期读数看不见它（要判它得开链接期符号表，那是另一条带理由的决定）。
#  - 「不解析参数的第二份实现」（own_parsing_problems）与「那套字符串门的符号一个都不剩」
#    （gate_problems）：都是「某个记号在源码里没出现」的形状，删掉。
#  - 「窗口那几件杂事只有一处」（chores）与「只有一处 invoke 路」：同上一类，删掉。


if __name__ == "__main__":
    unittest.main(verbosity=2)
