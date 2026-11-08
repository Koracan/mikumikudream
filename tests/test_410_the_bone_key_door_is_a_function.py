#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条骨键写门是一支函数：同一份旧值与同一笔编辑，造出同一份新值，旧值一个字节不动。

What this judges
----------------
一，同一份旧值上跑同一笔编辑两遍，交出来的新值身份相同；旧值的身份在两次调用之后与调用之前相同（写门不
   碰它拿到的那一份）。
二，同帧多条记录时写一条：那一帧在文件里重复了三遍，写完之后那一帧只剩一条记录，别的帧一条不动，帧序仍是
   规范序（帧升序）。删那一帧时交出的 removed 说走了三条。
三，写下一条会新建一条轨（这份动作里没有那根骨）：轨数加一，新轨只有这一条键。
四，落不下去的那几笔不写：删一个不存在的帧、点名一份不存在的模型，交出的值身份不变、removed 为 0，理由
   逐字是今天那一句（含空格，读数里写成 ~，这里换回来比）。
五，写一笔"本来就在那里"的值不会挪身份：删不存在的帧那一笔的新旧身份相同。

为什么编译器保证不了
--------------------
写门的签名说的是"旧值进、新值出"，说不出来的是"造出来的新值是不是旧值加这一笔""同帧的记录组有没有被整组
换掉""removed 数的是不是走掉的那几条"。这些都是读出来的事实，不是类型。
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
UNIT = os.path.join(BUILD, "bone_key_door_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is bone_key_door_test, declared in"
             " src/session/CMakeLists.txt")

_READING = []


def the_reading():
    if not _READING:
        _READING.append(instrument.read(UNIT, hint=UNIT_HINT))
    return _READING[0]


def text_of(cell):
    """读数里的理由：空格写成了 ~，none 是空的。"""
    if cell == "none":
        return ""
    return cell.replace("~", " ")


class TheBoneKeyDoorIsAFunction(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {row["case"]: row for row in cls.reading.bonekeys()}

    def row(self, name):
        self.assertIn(name, self.rows, "the instrument printed no case named %r (it printed %s)"
                      % (name, sorted(self.rows)))
        return self.rows[name]

    def test_the_same_edit_twice_is_the_same_value(self):
        for name, row in sorted(self.rows.items()):
            self.assertEqual(row["again_identity"], row["identity"],
                             "case %r: the same edit on the same old value came out as two different values"
                             % name)

    def test_a_write_leaves_the_old_value_alone(self):
        for name, row in sorted(self.rows.items()):
            self.assertTrue(row["unchanged"],
                            "case %r: the value the door was handed does not have the identity it had before"
                            % name)

    def test_a_write_into_a_new_frame_keeps_every_other_key(self):
        row = self.row("write-a-new-key")
        self.assertEqual(row["tracks"], 2, "a write on an existing track changed the track count")
        self.assertEqual(row["keys"], 6, "a new key at a new frame left %d key(s) where there were 5" % row["keys"])
        self.assertEqual(row["at_records"], 1)
        self.assertEqual(row["key_frames"], "0,10,10,10,20,30",
                         "the track's frames are %r: a write at frame 30 moved the repeated frame's records"
                         % row["key_frames"])
        self.assertNotEqual(row["identity"], row["old_identity"])

    def test_one_write_at_a_repeated_frame_leaves_one_record(self):
        row = self.row("write-a-key-the-frame-already-had")
        self.assertEqual(row["keys"], 3, "writing one record at a three record frame left %d key(s)" % row["keys"])
        self.assertEqual(row["at_records"], 1, "the frame still carries %d record(s)" % row["at_records"])
        self.assertEqual(row["key_frames"], "0,10,20",
                         "the track's frames are %r: the repeated frame's group was not replaced as one" % row["key_frames"])

    def test_a_write_can_create_the_track(self):
        row = self.row("write-on-a-track-that-is-not-there")
        self.assertEqual(row["tracks"], 3, "a write naming a bone this motion does not carry left %d track(s)"
                         % row["tracks"])
        self.assertEqual(row["keys"], 1)
        self.assertEqual(row["key_frames"], "4")

    def test_a_delete_says_how_many_records_went(self):
        three = self.row("delete-a-frame-that-carries-three-records")
        self.assertEqual(three["removed"], 3, "deleting a three record frame said it took %d" % three["removed"])
        self.assertEqual(three["keys"], 2)
        self.assertEqual(three["key_frames"], "0,20")
        one = self.row("delete-a-frame-that-carries-one-record")
        self.assertEqual(one["removed"], 1)
        self.assertEqual(one["keys"], 0)
        self.assertEqual(one["key_frames"], "none")

    def test_a_delete_that_names_no_key_is_not_a_write(self):
        row = self.row("delete-a-frame-that-carries-nothing")
        self.assertEqual(row["identity"], row["old_identity"],
                         "deleting a frame that carries nothing produced another value")
        self.assertEqual(row["removed"], 0)
        self.assertEqual(text_of(row["problem"]),
                         "bone 'center' has no key at frame 33, so there is nothing to delete")

    def test_a_model_that_is_not_there_is_refused_in_the_same_words(self):
        row = self.row("no-such-model")
        self.assertEqual(row["identity"], row["old_identity"])
        self.assertEqual(text_of(row["problem"]), "there is no model 9: this value holds 1 model(s)")


if __name__ == "__main__":
    unittest.main()
