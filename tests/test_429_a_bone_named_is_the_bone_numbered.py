#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一根骨的名字与它的号必须互相找得到：建好的那一份与被走过的那一份，交回同一个号。

What this judges
----------------
一，仓库自带的那份模型上，每一根骨的名字找回来就是它自己的号；同一个名字走"从头扫一遍"那条路回答
   同一个号。
二，一个不在骨架里的名字两条路都说没有。
三，两根骨共用一个名字时两条路仍然交回同一个号：名字只点名先来那一根，两条路不许在这里分叉。
四，一份没有骨的骨架两条路都说没有。

为什么编译器保证不了
--------------------
"按名字找的骨"与"按号找的骨"是同一根，这是读出来的事实：表建错了（错一位、漏一根、同名取了后来
那一根）在类型上完全看不出来。这一条只判两条路是不是同一份答案，与快慢无关。

不判什么
--------
不判那张表有没有建起来：没建起来时两条路都是扫一遍，答案照样相同，这一条照样绿。用没用上那次建表
由 benchmarks/the_single_key_write_cost.py 的端到端读数回答。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "bone_names_test.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is bone_names_test, declared in"
             " src/io/CMakeLists.txt")

_READING = []


def the_reading():
    if not _READING:
        _READING.append(instrument.read(UNIT, args=(MODEL,), hint=UNIT_HINT))
    return _READING[0]


class ABoneNamedIsTheBoneNumbered(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {row["case"]: row for row in cls.reading.bonenames()}

    def row(self, name):
        self.assertIn(name, self.rows, "the instrument printed no case named %r (it printed %s)"
                      % (name, sorted(self.rows)))
        return self.rows[name]

    def test_the_instrument_ran(self):
        self.assertEqual(self.reading.returncode, 0,
                         "the instrument exited %d: %s" % (self.reading.returncode,
                                                            self.reading.all_text.strip()[:400]))

    def test_every_bone_of_the_model_is_found_by_its_own_name(self):
        row = self.row("the-model-this-repository-ships")
        self.assertGreater(row["bones"], 0, "the model this repository ships came back with no bone at all")
        self.assertEqual(row["wrong"], 0,
                         "%d bone(s) of the model do not answer to their own name: the table names another"
                         " bone (or nothing) for them" % row["wrong"])

    def test_the_two_roads_answer_the_same_bone(self):
        for name, row in sorted(self.rows.items()):
            self.assertEqual(row["walked_wrong"], 0,
                             "case %r: the built table and the walk over the bones answered %d name(s)"
                             " differently" % (name, row["walked_wrong"]))
            self.assertEqual(row["absent"], row["absent_walked"],
                             "case %r: the two roads disagree about a name no bone carries" % name)
            self.assertEqual(row["absent"], 1,
                             "case %r: a name no bone carries was answered with a bone" % name)

    def test_one_name_two_bones_names_the_first_on_both_roads(self):
        row = self.row("two-bones-one-name")
        self.assertEqual(row["bones"], 3)
        self.assertEqual(row["wrong"], 1,
                         "two bones share one name, so exactly one of them cannot answer to it: %d could not"
                         % row["wrong"])
        self.assertEqual(row["walked_wrong"], 0,
                         "the built table and the walk pick a different one of the two same-named bones")

    def test_a_skeleton_with_no_bone_answers_nothing(self):
        row = self.row("no-bones-at-all")
        self.assertEqual(row["bones"], 0)
        self.assertEqual(row["wrong"], 0)
        self.assertEqual(row["walked_wrong"], 0)
        self.assertEqual(row["absent"], 1)


if __name__ == "__main__":
    unittest.main()
