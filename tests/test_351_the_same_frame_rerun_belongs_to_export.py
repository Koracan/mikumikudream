#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同帧重跑只属于导出预览：实时预览在同一帧上编辑一根宿主骨之后不再重建世界。

这一条只读产品自报的读数：一支器械 exe（tests/test_351_the_same_frame_rerun_belongs_to_export.cpp）以两条
预览各开一次会话、各走一拍让世界站在游标上、在同一帧上编辑一根宿主骨，然后报出这一次世界重建的理由、
rewinds 涨了几格、世界站在哪一帧、以及被编辑的那根骨上载着几个刚体。它不读源码文本，不取任何钟，不睡，
不给任何时长型读数设上界。

读数从哪儿来
------------
同一支器械在两条预览上跑同一份脚本，外加一份去掉那一笔编辑的对照（世界站在游标上、同一帧再读一次）。
每一段一行（行形见 docs/agents/instrument-self-report.md 与 tests/instrument_self_report.py 的 RERUN 行）。

判什么
------
一，实时预览的同帧编辑不再让世界重建：理由是 none，rewinds 涨 0 格（改前是 same-frame-rerun / 1）。
二，导出预览与改前逐位相同：理由是 no-snapshot、rewinds 涨 1 格（世界被丢掉、从起始帧重来一次）。
三，两条对照臂（同一份脚本去掉那一笔编辑）都是 none / 0：让世界变陈旧的是那一笔编辑，不是那一拍、
   也不是读这一帧本身。
四，每一段都真的做了它说的事：那一拍真的把世界推进了一格（beats=1）、读完之后世界站在被编辑的那一帧
   （world_frame 等于这一趟的帧号）、编辑的那根骨上至少载着一个刚体（host_bodies>=1，宿主骨这个说法自报）。
五，两条预览在同一个脚本上答出不同的数（一条 none、一条 no-snapshot）：这一条判据不是空转。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一到三判的是会话自报的两格（理由文本与 rewinds 计数）与它们在不同段上的关系，不判"这一次重建是怎么省下来
的"：在 seek 里跳过、在会话里换一条路、或者在策略里按预览分开判，读数一样。四判的是同一份读数里的另外三格
事实，与实现无关。五只要求两条预览在场且可分。

判不了什么
----------
- 不判字节：同帧编辑对世界（与画面）的字节影响不在这支器械的测点上。窗口那条路上的字节由 test_111 的
  TheSameFrameRerunJudgmentTest 判（它判"实时那一帧不是从该帧起跑的那一份"）。
- 不判别的帧、别的样机：这一支只跑 deform-after-physics 的第 20 帧（宿主骨真的被写回的那一份）。
- 不判时长：一格墙钟也没有。
- 不判"某条更早的入口还叫不叫 same-frame-rerun"：这条理由今天在两条预览上都不由任何判据驱动
  （导出那条同帧入口是 follow_the_current_model 里 range.changed 那一支，没有判据走它）。
"""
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
UNIT = os.path.join(BUILD, "same_frame_rerun_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is same_frame_rerun_test, declared in"
             " src/session/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

#   一份真的被物理写回宿主的样机，一个中间帧：世界每拍都在推骨，同帧编辑于是有东西可重跑。
STATE = "deform-after-physics"
FRAME = 20

REALTIME_NO_EDIT = "real-time/no-edit"
REALTIME_EDIT = "real-time/same-frame-edit"
EXPORT_NO_EDIT = "export/no-edit"
EXPORT_EDIT = "export/same-frame-edit"
NAMES = (REALTIME_NO_EDIT, REALTIME_EDIT, EXPORT_NO_EDIT, EXPORT_EDIT)

#: 改前同一支器械在同一份样机上的读数（票面第 2 条要它"与今天逐位相同"的那一条）。
TODAY = {REALTIME_EDIT: ("same-frame-rerun", 1), EXPORT_EDIT: ("no-snapshot", 1)}
#: 改后：实时那一臂不再重建世界；导出那一臂一格也不动。
NOW = {REALTIME_EDIT: ("none", 0), EXPORT_EDIT: ("no-snapshot", 1)}
#: 编辑真的发生了的段：那一根骨上载着至少一个刚体。
EDITED = (REALTIME_EDIT, EXPORT_EDIT)
#: 对照段：没有那一笔编辑。
CONTROLS = (REALTIME_NO_EDIT, EXPORT_NO_EDIT)


def clean_environment(extra=None):
    """器械跑的那一份环境：这一族注入一个也不在（要注入的那一臂自己加）。"""
    env = dict(os.environ)
    for name in ("MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE", "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT"):
        env.pop(name, None)
    env.update(extra or {})
    return env


def read_the_arms(extra=None):
    """两条预览、两种脚本的四段读数（产品自己跑出来的，不读 src/，不读墙钟）。"""
    model = os.path.join(FIXTURES, "%s.pmx" % STATE)
    motion = os.path.join(FIXTURES, "%s.vmd" % STATE)
    reading = instrument.read(UNIT, cwd=ROOT,
                              args=("--model", model, "--motion", motion, "--frame", str(FRAME)),
                              env=clean_environment(extra), hint=UNIT_HINT)
    if reading.returncode != 0:
        raise AssertionError("the instrument ended rc=%d, so this run has no reading to judge:\n%s\n%s"
                             % (reading.returncode, reading.text[-3000:], reading.stderr[-3000:]))
    return reading, reading.reruns()


def by_name(rows):
    return dict((row["name"], row) for row in rows)


def judge(rows):
    """这一条判据的判决：它判的是"这一次读这一帧让世界重建了没有"，以及两条预览的答案分不分得开。

    每一句理由都写清它判了什么、期望什么、实际读到了什么。
    """
    problems = []
    table = by_name(rows)
    missing = [name for name in NAMES if name not in table]
    if missing:
        return ["the reading names no %s row (the rows it has: %s)" % (", ".join(missing), sorted(table))]
    for name in NAMES:
        row = table[name]
        if row["beats"] != 1:
            problems.append("%s: the world advanced %d time(s) on the one beat that has to put it on the cursor"
                            " (expected 1): without that beat the same-frame read has nothing to rerun"
                            % (name, row["beats"]))
        if row["world_frame"] != FRAME:
            problems.append("%s: after the read the world stands on frame %d (expected %d, the frame this arm"
                            " edited and read): another frame is another world" % (name, row["world_frame"], FRAME))
    for name in EDITED:
        if table[name]["host_bodies"] < 1:
            problems.append("%s: the bone this arm edited carries %d rigid bod(ies) (expected at least 1): the"
                            " reading does not stand for an edit of a host bone"
                            % (name, table[name]["host_bodies"]))
    for name, (reason, rewinds) in sorted(NOW.items()):
        row = table[name]
        if row["reason"] != reason:
            problems.append("%s: the world rebuild reason is %r, and this arm owes %r (rewinds=%d, expected %d):"
                            " the same-frame rerun is the export preview's judgment"
                            % (name, row["reason"], reason, row["rewinds"], rewinds))
        if row["rewinds"] != rewinds:
            problems.append("%s: this read of the frame the world stands on rewound the world %d time(s), expected"
                            " %d" % (name, row["rewinds"], rewinds))
    for name in CONTROLS:
        row = table[name]
        if row["reason"] != "none" or row["rewinds"] != 0:
            problems.append("%s: the arm that edits nothing rebuilt the world anyway (%r, rewinds=%d): the rerun"
                            " has to be the edit's doing, not the beat's or the read's"
                            % (name, row["reason"], row["rewinds"]))
    if table[REALTIME_EDIT]["reason"] == table[EXPORT_EDIT]["reason"]:
        problems.append("the two previews answer the same thing on the same script (%r): one of them is not doing"
                        " what it says, so this criterion cannot tell them apart"
                        % table[REALTIME_EDIT]["reason"])
    return problems


def doctor(rows, name, reason, rewinds):
    """把读数里的一格改掉：改了那一格，判决必须红（这一条判据不是空的）。"""
    out = []
    for row in rows:
        copy = dict(row)
        if copy["name"] == name:
            copy["reason"] = reason
            copy["rewinds"] = rewinds
        out.append(copy)
    return out


class TheSameFrameRerunBelongsToTheExportPreviewTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading, cls.rows = read_the_arms()

    def test_the_instrument_answers_for_every_arm(self):
        self.assertEqual([row["name"] for row in self.rows], list(NAMES),
                         "the instrument did not report the arms it owes:\n%s"
                         % "\n".join(row["line"] for row in self.rows))

    def test_the_realtime_edit_keeps_the_world_and_the_export_edit_rebuilds_it(self):
        problems = judge(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))
        table = by_name(self.rows)
        print("[T351] A: real-time same-frame edit %r rewinds=%d host_bodies=%d | export %r rewinds=%d"
              % (table[REALTIME_EDIT]["reason"], table[REALTIME_EDIT]["rewinds"],
                 table[REALTIME_EDIT]["host_bodies"], table[EXPORT_EDIT]["reason"], table[EXPORT_EDIT]["rewinds"]))

    def test_a_reading_where_the_realtime_edit_reruns_the_world_is_red(self):
        reason, rewinds = TODAY[REALTIME_EDIT]
        broken = doctor(self.rows, REALTIME_EDIT, reason, rewinds)
        problems = judge(broken)
        self.assertTrue(problems, "a reading where the real-time edit reruns the world is still judged as fine =>"
                                  " this criterion spins on nothing")
        joined = " ".join(problems)
        self.assertIn(REALTIME_EDIT, joined, "the red does not name the arm it judged: %s" % joined[:400])
        self.assertIn("same-frame-rerun", joined, "the red does not say what it read: %s" % joined[:400])
        print("[T351] B: the rerun put back on the real-time arm -> %s" % problems[0][:220])

    def test_a_reading_where_the_export_edit_moved_is_red(self):
        reason, rewinds = NOW[REALTIME_EDIT]
        broken = doctor(self.rows, EXPORT_EDIT, reason, rewinds)
        problems = judge(broken)
        self.assertTrue(problems, "a reading where the export preview stopped rebuilding the world on a"
                                  " same-frame rerun is still judged as fine")
        joined = " ".join(problems)
        self.assertIn(EXPORT_EDIT, joined, "the red does not name the arm it judged: %s" % joined[:400])
        self.assertIn("no-snapshot", joined, "the red does not say what it expected: %s" % joined[:400])
        print("[T351] C: today's export reading (%r, %d) moved -> %s" % (TODAY[EXPORT_EDIT][0],
                                                                        TODAY[EXPORT_EDIT][1], problems[0][:220]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
