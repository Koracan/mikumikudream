#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同帧续走那一拍只走物理写回之后那一趟；条件不成立时明确不走快路。

这一条判的东西只有一件：**实时预览的同一帧续走（那一拍）到底跑了什么**。它读的是产品自报的读数：
求值器自己数着的三样（整趟求值的 FK 那一趟、物理写回、物理写回之后那一趟各跑了几次）、会话自己答的
三条快路条件、以及那一拍之后画面那一批姿态的摘要。那三格计数是产品自报的读数，不是时长：这一条判据
不读钟、不睡、不给任何时长型读数设上界。

读数从哪儿来
------------
一支器械 exe（tests/test_176_the_same_frame_beat.cpp）驱动产品自己的会话（窗口驱动的那一个
class），把实时预览的每一拍走一遍，每一段自报一行（行形：docs/agents/instrument-self-report.md）。
判据只读那些行，不打开 src/ 下的任何文件（ADR-0045）。

判什么
------
一，同帧续走那一拍：FK 那一趟跑 0 次（整趟求值没有重跑），物理写回 1 次，物理写回之后那一趟 1 次
   （快路跑的就是它），三条条件全成立。
二，编辑版本变了之后那一拍：FK 那一趟跑 1 次（整趟求值重跑了），条件里的「编辑版本未变」不成立。
三，两条路给出同一幅画面：快路那一拍与整趟那一拍的姿态摘要逐字相同（同一个状态，两条路）。
四，世界不站在游标上时那一拍根本没有发生：没有推进，什么也没有重发，画面还是原来那一幅。
五，快路只对世界所在的那一帧合法：产品自己对另一帧的回答是「不成立」。

反证
----
把读数改坏（整趟求值在同帧那一拍重跑了 / 物理写回之后那一趟没有跑 / 两条路的画面不同 / 那一拍在
世界不站在游标上时推进了），本模块的判决必须红并点名它读到的那几个数。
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
UNIT = os.path.join(BUILD, "same_frame_beat_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is same_frame_beat_test, declared in"
             " src/session/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

#: 两个状态：一个掉下去的刚体（那一拍真的把骨头挪了），一个只转不走的刚体。
STATES = (("deform-after-physics", "30"), ("chain-mode2-hang", "20"))

#: 每一段的名字：器械自报的那四行。
SAME_FRAME = "same-frame"
EDITED = "edit-version-changed"
CURSOR_MOVED = "cursor-moved"
ANOTHER_FRAME = "another-frame"
THREE_FAST = "three-beats-same-frame"
THREE_WHOLE = "three-beats-whole-trip"
NAMES = (SAME_FRAME, EDITED, CURSOR_MOVED, ANOTHER_FRAME, THREE_FAST, THREE_WHOLE)

#: 那一拍跑了几次：整趟求值的 FK 那一趟、物理写回、物理写回之后那一趟。
COUNTERS = ("fk", "write_backs", "after_physics")
#: 快路的三条条件。
CONDITIONS = ("same_frame", "edit_unchanged", "on_cursor")


def read_the_beat(state, frame):
    """那一段的读数：产品自己跑出来的每一拍跑了什么（不读 src/，不读墙钟）。"""
    model = os.path.join(FIXTURES, "%s.pmx" % state)
    motion = os.path.join(FIXTURES, "%s.vmd" % state)
    reading = instrument.read(UNIT, cwd=ROOT, args=("--model", model, "--motion", motion, "--frame", frame),
                              hint=UNIT_HINT)
    return reading, reading.beats()


def judge(rows):
    """这一条判据的判决：它判的是「每一拍跑了什么」与「画面是不是同一幅」。

    每一句理由都写清它判了什么、期望什么、实际读到了什么。
    """
    problems = []
    by_name = {}
    for row in rows:
        by_name[row["name"]] = row
    missing = [name for name in NAMES if name not in by_name]
    if missing:
        return ["the reading names no %s row (the rows it has: %s)" % (", ".join(missing), sorted(by_name))]
    fast = by_name[SAME_FRAME]
    edited = by_name[EDITED]
    moved = by_name[CURSOR_MOVED]
    other = by_name[ANOTHER_FRAME]
    three_fast = by_name[THREE_FAST]
    three_whole = by_name[THREE_WHOLE]

    if not fast["advanced"]:
        problems.append("the same-frame beat did not advance the world (advanced=0): that beat is the one this"
                        " criterion is about, and a world that does not move has nothing to republish")
    if fast["fk"] != 0:
        problems.append("the same-frame beat ran the whole evaluation's FK pass %d time(s) (expected 0): the"
                        " fast path is legal only when the whole evaluation is not redone" % fast["fk"])
    if fast["write_backs"] != 1:
        problems.append("the same-frame beat applied the physics write-back %d time(s) (expected 1)" %
                        fast["write_backs"])
    if fast["after_physics"] != 1:
        problems.append("the same-frame beat ran the pass after the physics write-back %d time(s) (expected 1):"
                        " that pass is the whole of the fast path" % fast["after_physics"])
    for condition in CONDITIONS:
        if not fast[condition]:
            problems.append("the product says the condition '%s' does not hold on the same-frame beat, so the"
                            " fast path was not legal there" % condition)

    if not edited["advanced"]:
        problems.append("the beat after the edit version changed did not advance the world (advanced=0)")
    if edited["fk"] != 1:
        problems.append("the beat after the edit version changed ran the whole evaluation's FK pass %d time(s)"
                        " (expected 1: the whole trip has to be redone there)" % edited["fk"])
    if edited["edit_unchanged"]:
        problems.append("the product still answers that the edit version is unchanged after the edit data may"
                        " have changed: the fast path would be legal with a state that is not the current one")

    if fast["pose"] != edited["pose"]:
        problems.append("the two paths do not give the same picture: the fast path's pose digest is %s and the"
                        " whole trip's is %s (the same state, two paths, one picture)" % (fast["pose"],
                                                                                        edited["pose"]))

    if moved["advanced"]:
        problems.append("the beat advanced the world although the world does not stand on the cursor"
                        " (advanced=1): a beat is a same-frame continuation, so it must not happen there")
    for counter in COUNTERS:
        if moved[counter] != 0:
            problems.append("the refused beat ran %s %d time(s) (expected 0): the world does not stand on the"
                            " cursor, so nothing may be republished" % (counter, moved[counter]))
    if moved["on_cursor"]:
        problems.append("the product answers that the world stands on the cursor although the cursor was moved"
                        " off that frame")
    if moved["pose"] != other["pose"]:
        problems.append("the refused beat published another picture (the pose digest is %s, the untouched one is"
                        " %s): a beat that does not happen must leave the picture alone" % (moved["pose"],
                                                                                           other["pose"]))

    if other["same_frame"]:
        problems.append("the product answers that the fast path is legal for a frame the world is not on: the"
                        " state it would run on belongs to another frame")

    if three_fast["fk"] != 0:
        problems.append("the three same-frame beats ran the whole evaluation's FK pass %d time(s) (expected 0):"
                        " the fast path has to stay the fast path over the beats, not only on the first one"
                        % three_fast["fk"])
    if three_fast["write_backs"] < 1:
        problems.append("the three same-frame beats advanced the world %d time(s): the numbers below would be"
                        " vacuous" % three_fast["write_backs"])
    if three_fast["write_backs"] != three_fast["after_physics"]:
        problems.append("over the three same-frame beats the physics write-back ran %d time(s) and the pass after"
                        " it ran %d time(s) (they are one and the same trip)"
                        % (three_fast["write_backs"], three_fast["after_physics"]))
    if three_whole["fk"] != three_fast["write_backs"]:
        problems.append("the three whole-trip beats ran the whole evaluation's FK pass %d time(s) while the three"
                        " same-frame beats advanced the world %d time(s): the whole trip runs once per beat that"
                        " advances" % (three_whole["fk"], three_fast["write_backs"]))
    if three_whole["write_backs"] != three_fast["write_backs"]:
        problems.append("the two arms of the three beats advanced the world a different number of times (%d vs"
                        " %d): they are not the same state" % (three_whole["write_backs"],
                                                             three_fast["write_backs"]))
    if three_fast["pose"] != three_whole["pose"]:
        problems.append("the fast path drifts over the beats: after three same-frame beats the pose digest is %s"
                        " and after three whole-trip beats it is %s (the same state, two paths, one picture)"
                        % (three_fast["pose"], three_whole["pose"]))
    return problems


def doctor(rows, name, cell, value):
    """把读数里的一格改掉：改了那一格，判决必须红（这一条判据不是空的）。"""
    out = []
    for row in rows:
        copy = dict(row)
        if copy["name"] == name:
            copy[cell] = value
        out.append(copy)
    return out


class TheSameFrameBeatRunsOnlyTheTripAfterTheWriteBack(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = {}
        for state, frame in STATES:
            cls.readings[state] = read_the_beat(state, frame)

    def test_the_reading_answers_for_every_state(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                self.assertEqual([row["name"] for row in rows], list(NAMES),
                                 "the instrument did not report the segments it owes:\n%s"
                                 % "\n".join(row["line"] for row in rows))

    def test_the_same_frame_beat_runs_only_the_trip_after_the_write_back(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                problems = judge(rows)
                self.assertEqual(problems, [], " | ".join(problems))

    def test_a_reading_where_the_whole_trip_ran_on_the_same_frame_is_red(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                broken = doctor(rows, SAME_FRAME, "fk", 1)
                problems = judge(broken)
                self.assertTrue(problems, "a reading where the whole evaluation was redone on the same-frame"
                                          " beat is still judged as fine => this criterion spins on nothing")
                self.assertIn("FK pass", " ".join(problems))

    def test_a_reading_where_the_pass_after_the_write_back_did_not_run_is_red(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                broken = doctor(rows, SAME_FRAME, "after_physics", 0)
                problems = judge(broken)
                self.assertTrue(problems, "a reading where the trip after the physics write-back did not run is"
                                          " still judged as fine => this criterion spins on nothing")
                self.assertIn("pass after the physics write-back", " ".join(problems))

    def test_a_reading_where_the_two_paths_give_different_pictures_is_red(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                broken = doctor(rows, EDITED, "pose", "0" * 64)
                problems = judge(broken)
                self.assertTrue(problems, "a reading where the two paths give different pictures is still"
                                          " judged as fine => this criterion spins on nothing")
                self.assertIn("same picture", " ".join(problems))

    def test_a_reading_where_the_beat_ran_without_the_world_on_the_cursor_is_red(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                broken = doctor(rows, CURSOR_MOVED, "advanced", 1)
                problems = judge(broken)
                self.assertTrue(problems, "a reading where the beat advanced the world without the world on the"
                                          " cursor is still judged as fine => this criterion spins on nothing")
                self.assertIn("cursor", " ".join(problems))

    def test_a_reading_where_the_fast_path_drifts_over_the_beats_is_red(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                broken = doctor(rows, THREE_FAST, "pose", "0" * 64)
                problems = judge(broken)
                self.assertTrue(problems, "a reading where the fast path drifts over the beats is still judged as"
                                          " fine => this criterion spins on nothing")
                self.assertIn("drifts", " ".join(problems))

    def test_a_reading_where_the_fast_path_is_legal_for_another_frame_is_red(self):
        for state, (_reading, rows) in self.readings.items():
            with self.subTest(state=state):
                broken = doctor(rows, ANOTHER_FRAME, "same_frame", 1)
                problems = judge(broken)
                self.assertTrue(problems, "a reading where the fast path is legal for another frame is still"
                                          " judged as fine => this criterion spins on nothing")
                self.assertIn("another frame", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
