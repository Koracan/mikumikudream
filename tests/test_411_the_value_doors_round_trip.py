#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两条值门走一个来回：装载→写出逐字段相同，写出→装载身份相同。

What this judges
----------------
一，一份装载形态的动作经值再写出去，写回关心的每一格都相同：轨名、每帧的键值与 file_record、两个原始字段
   （raw_name_field / raw_interpolation）、控制器的 rest 与 parent_bone、模型名、fps、原始名字段。顺序按
   规范序：文件把同一帧写了三遍且顺序打乱，写出去的那一份按帧升序、同帧按 file_record。
二，值经写出再装载回来，身份相同。这一条钉的是"规范序只施加一次"：施加两次或漏一次，身份都会变。
三，同一份文件出来的两份值身份相同（文件自己的记录顺序不进值）。
四，同一个键集经两条不同的编辑史（先插帧 10 后插 15，与反过来）写出同一份记录流、落成同一个值：写出去的
   次序是内容的函数，编辑史不进身份。

为什么编译器保证不了
--------------------
两条门的签名说的是"交换格式进、值出"与"值进、交换格式出"，说不出来的是"每一格都原样过去了"与"排序只做了
一次"。这两件都是读出来的事实。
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
UNIT = os.path.join(BUILD, "value_doors_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is value_doors_test, declared in"
             " src/core/CMakeLists.txt")

_READING = []


def the_reading():
    if not _READING:
        _READING.append(instrument.read(UNIT, hint=UNIT_HINT))
    return _READING[0]


class TheValueDoorsRoundTrip(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {row["case"]: row for row in cls.reading.valuedoors()}

    def row(self, name):
        self.assertIn(name, self.rows, "the instrument printed no case named %r (it printed %s)"
                      % (name, sorted(self.rows)))
        return self.rows[name]

    def test_loading_then_writing_keeps_every_field(self):
        row = self.row("loaded-to-value-to-written")
        self.assertEqual(row["mismatches"], 0,
                         "loading a motion and writing it back changed %d field(s): the two roads are not"
                         " inverse" % row["mismatches"])

    def test_a_value_survives_the_two_roads(self):
        row = self.row("value-to-written-to-value")
        self.assertEqual(row["mismatches"], 0)
        self.assertEqual(row["again_identity"], row["identity"],
                         "a value written out and loaded back has another identity: the canonical order was"
                         " applied twice, or not at all")

    def test_the_two_edit_histories_write_one_record_stream(self):
        row = self.row("two-edit-histories-one-record-stream")
        self.assertEqual(row["mismatches"], 0,
                         "two edit histories of one key set wrote two different record streams: the order a writer"
                         " emits is not the content's")
        self.assertEqual(row["again_identity"], row["identity"],
                         "one key set reached two values: the order the keys were inserted in reached the value")

    def test_the_files_record_order_does_not_reach_the_value(self):
        row = self.row("the-order-a-file-wrote-does-not-reach-the-value")
        self.assertEqual(row["mismatches"], 0,
                         "two loads of the same file gave two values: the file's record order reached the"
                         " value")


if __name__ == "__main__":
    unittest.main()
