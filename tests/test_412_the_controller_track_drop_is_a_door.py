#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条控制器轨让位给骨键是十六道写门里的第十六道：它自己是一支函数，不是别人身上的一个布尔。

What this judges
----------------
一，同一份旧值上跑同一笔掉落两遍，交出来的新值身份相同；旧值的身份在两次调用之后与调用之前相同。
二，掉的是同名的那一条：与骨同名的那条控制器轨消失，别的控制器轨一条不动，骨轨一条不动。
三，交出的 delta 说清两头：轨道原来在（had_track=1）、之后不在（has_track=0）、它带走了几条键（keys_before）。
四，落不下去的那一笔不写：点名一条不存在的控制器轨、点名一份不存在的模型，交出的值身份不变，理由逐字
   是今天那一句（含空格，读数里写成 ~，这里换回来比）。
五，没有键的轨道也能掉：它是一条轨道，它带走了 0 条键。

为什么编译器保证不了
--------------------
写门的签名说的是"旧值进、新值出"，说不出来的是"走掉的是同名那一条而不是别的""delta 的两头与那几条键
对得上"。这些都是读出来的事实，不是类型。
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
UNIT = os.path.join(BUILD, "controller_track_drop_door_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is controller_track_drop_door_test, declared in"
             " src/core/CMakeLists.txt")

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


class TheControllerTrackDropIsADoor(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {row["case"]: row for row in cls.reading.ctrldrops()}

    def row(self, name):
        if name not in self.rows:
            self.fail("case %r is not in the reading (the instrument printed %s)" % (name, sorted(self.rows)))
        return self.rows[name]

    def test_the_instrument_reports_every_case(self):
        self.assertEqual(len(self.rows), 5, "the instrument printed %d case(s)" % len(self.rows))

    def test_the_same_drop_twice_is_the_same_value(self):
        for name, row in sorted(self.rows.items()):
            self.assertEqual(row["again_identity"], row["identity"],
                             "case %r: the same drop on the same old value came out as two different values" % name)

    def test_a_drop_leaves_the_old_value_alone(self):
        for name, row in sorted(self.rows.items()):
            self.assertTrue(row["unchanged"],
                            "case %r: the value the door was handed does not have the identity it had before" % name)

    def test_the_track_under_that_name_is_the_one_that_leaves(self):
        row = self.row("drop-a-track-a-bone-also-names")
        self.assertEqual(row["names"], "arm,leg",
                         "the controller tracks left are %r: the drop did not take the one under the bone's name, or"
                         " took a neighbour with it" % row["names"])
        self.assertEqual(row["tracks"], 2)
        self.assertNotEqual(row["identity"], row["old_identity"])

    def test_the_bone_tracks_stay(self):
        row = self.row("drop-a-track-a-bone-also-names")
        self.assertEqual(row["bone_tracks"], 2, "the drop changed the bone tracks: %d left" % row["bone_tracks"])

    def test_the_delta_says_both_ends_and_the_keys(self):
        row = self.row("drop-a-track-a-bone-also-names")
        self.assertEqual(row["had_track"], 1, "the delta does not say the track was there")
        self.assertEqual(row["has_track"], 0, "the delta does not say the track is gone")
        self.assertEqual(row["keys_before"], 2, "the track carried 2 key(s) and the delta says %d" % row["keys_before"])
        arm = self.row("drop-a-track-no-bone-names")
        self.assertEqual(arm["keys_before"], 1, "the track carried 1 key and the delta says %d" % arm["keys_before"])
        empty = self.row("drop-a-track-with-no-key")
        self.assertEqual(empty["keys_before"], 0, "the track carried no key and the delta says %d" % empty["keys_before"])
        self.assertNotEqual(empty["identity"], empty["old_identity"],
                            "dropping a track with no key produced the value it was handed")

    def test_a_drop_that_names_no_track_is_not_a_write(self):
        row = self.row("drop-a-track-that-is-not-there")
        self.assertEqual(row["identity"], row["old_identity"],
                         "dropping a track that is not there produced another value")
        self.assertEqual(row["names"], "hip,arm,leg")
        self.assertEqual(text_of(row["problem"]),
                         "controller 'tail' is not in this model's action, so there is no track to drop")

    def test_a_model_that_is_not_there_is_refused_in_the_same_words(self):
        row = self.row("no-such-model")
        self.assertEqual(row["identity"], row["old_identity"])
        self.assertEqual(text_of(row["problem"]), "there is no model 9: this value holds 1 model(s)")


if __name__ == "__main__":
    unittest.main()
