#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一帧从一条轨里读的那三条记录：键图的回答等于一次线性扫描。

What this judges
----------------
一，每一个探点上键图给出的三样东西（这一帧之前最近的一帧、之后最近的一帧、这条轨的第一帧）与"照着同一份
   键做一次线性扫描"逐条相同：帧号相同，取的是同一条记录。
二，同一帧上有好几条记录时，取的是规范序里那一条（file_record 小的在前，没有 record 的排后）：这件事
   在读数里有一个值，不是一个下标。
三，两头：问在第一帧之前，之前那一侧是 none；问在最后一帧之后，之后那一侧是 none；空的轨三样都是 none。
四，探点落在 32 叉的分支边界上（31/32/33 这一类）时，回答仍与扫描相同：分支之间那一格"往左找最近的
   祖先、往右找最早的后代"的算术错了，读回来的仍是三个合法的帧号，类型系统看不见。
五，读键有两道路：把一条轨整条走一遍（`for_each`），与按帧问 `neighbourhood_of`。走一遍得到的那一串
   与这份键的规范序逐条相同（帧号相同、同帧的记录在同一条位置上），而拿那一串做线性扫描再答同一个问题，
   与 `neighbourhood_of` 的答案逐条相同。两道路说的是同一件事，这是这一票之后每个读键的人的前提。

为什么编译器与结构保证不了这一条
--------------------------------
这一格是拿帧号的五个比特走七层：在下标错误的层级上取位，得到的仍是这条轨上真实存在的一帧，只是不是最近的
那一帧。所以判据不能读"取到了没有"，只能读"取到的是不是扫描给出的那一条"。扫描是定义，键图是读数。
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
UNIT = os.path.join(BUILD, "persistent_vector_paths_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is persistent_vector_paths_test, declared in"
             " src/session/CMakeLists.txt")

NONE = "none"

#: 每一个案子的探点，与器械里的 the_neighbourhood 是同一张表：少一个探点要在这里红。
PROBES = {
    "empty": (0, 5),
    "one-key": (0, 4, 5, 6, -1),
    "zero-to-31": (0, 15, 31, 32, -1),
    "around-a-branch": (29, 30, 31, 32, 33, 34),
    "far-apart": (0, 1, 999999, 1000000, 1000001),
    "repeated-frame": (4, 5, 9, 10, 11, 19, 20, 21),
    "100000-keys": (0, 1, 49999, 50000, 99999, 100000),
}


_READING = []


def the_reading():
    if not _READING:
        _READING.append(instrument.read(UNIT, hint=UNIT_HINT))
    return _READING[0]


def frame_of(text):
    """一格帧号：none 是 None，其余是一个整数（探点可以是负的）。"""
    if text == NONE:
        return None
    return int(text)


class TheNeighbourhoodIsTheScan(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {}
        for row in cls.reading.keynears():
            cls.rows[(row["case"], row["frame"])] = row

    def row(self, case, frame):
        key = (case, str(frame))
        self.assertIn(key, self.rows, "the instrument printed no neighbourhood case %r at frame %r (it printed %s)"
                      % (case, frame, sorted(self.rows)))
        return self.rows[key]

    def sides(self, case, frame):
        row = self.row(case, frame)
        return (frame_of(row["before"]), frame_of(row["after"]), frame_of(row["first"]))

    def test_every_probe_matches_the_scan(self):
        for case, probes in sorted(PROBES.items()):
            for frame in probes:
                row = self.row(case, frame)
                self.assertEqual(row["mismatches"], 0,
                                 "case %r at frame %d read %d of the three records that are not the ones a scan"
                                 " gives" % (case, frame, row["mismatches"]))

    def test_every_probe_is_asked(self):
        asked = set(self.rows)
        wanted = set()
        for case, probes in PROBES.items():
            for frame in probes:
                wanted.add((case, str(frame)))
        self.assertEqual(asked, wanted,
                         "the instrument asked %d of the %d probes this judge asks for: %s"
                         % (len(asked), len(wanted), sorted(wanted - asked)))

    def test_the_sides_are_the_nearest_frames(self):
        self.assertEqual(self.sides("empty", 0), (None, None, None))
        self.assertEqual(self.sides("empty", 5), (None, None, None))
        # 第一帧之前：之前那一侧没有，之后那一侧是第一帧；问在第一帧上：之前是它自己，之后没有。
        self.assertEqual(self.sides("one-key", 4), (None, 5, 5))
        self.assertEqual(self.sides("one-key", 5), (5, None, 5))
        self.assertEqual(self.sides("one-key", -1), (None, 5, 5))
        self.assertEqual(self.sides("zero-to-31", 32), (31, None, 0))
        self.assertEqual(self.sides("zero-to-31", 31), (31, None, 0))
        self.assertEqual(self.sides("around-a-branch", 31), (31, 32, 30))
        self.assertEqual(self.sides("far-apart", 999999), (0, 1000000, 0))
        self.assertEqual(self.sides("100000-keys", 100000), (99999, None, 0))

    def test_a_repeated_frame_reads_its_first_record(self):
        row = self.row("repeated-frame", 10)
        self.assertEqual((row["before"], row["after"], row["first"]), ("10", "20", "5"))
        # 同一帧上三条记录（file_record 1 / 3 / 9）：取的是规范序里最小的那一条。
        self.assertEqual(row["before_value"], "101",
                         "the record a repeated frame hands out is %s: the canonical order says the one with the"
                         " smallest file_record" % row["before_value"])

    def test_the_walk_and_the_query_say_the_same_thing(self):
        walks = {row["case"]: row for row in self.reading.keywalks()}
        cases = set(PROBES)
        self.assertEqual(set(walks), cases,
                         "the instrument walked %d of the %d tracks this judge walks: %s"
                         % (len(walks), len(cases), sorted(cases - set(walks))))
        for name, row in sorted(walks.items()):
            self.assertEqual(row["keys"], self.keys_in(name),
                             "case %r walked %d key(s) where the track carries %d"
                             % (name, row["keys"], self.keys_in(name)))
            self.assertEqual(row["order_mismatches"], 0,
                             "case %r walked its keys in an order that is not the canonical one (%d of them differ)"
                             % (name, row["order_mismatches"]))
            self.assertEqual(row["probes"], len(PROBES[name]))
            self.assertEqual(row["near_mismatches"], 0,
                             "case %r: a scan over what the walk collected answers %d of the three records"
                             " differently from neighbourhood_of" % (name, row["near_mismatches"]))

    @staticmethod
    def keys_in(name):
        counted = {
            "empty": 0,
            "one-key": 1,
            "zero-to-31": 32,
            "around-a-branch": 4,
            "far-apart": 2,
            "repeated-frame": 5,
            "100000-keys": 100000,
        }
        if name not in counted:
            raise AssertionError("the judge has no key count for case %r: add it with the case" % name)
        return counted[name]

    def test_the_edges_are_the_first_and_last_frame(self):
        edges = {row["case"]: row for row in self.reading.keyedges()}
        self.assertEqual(set(edges), set(PROBES),
                         "the instrument printed edges for %d of the %d tracks" % (len(edges), len(PROBES)))
        for name, row in sorted(edges.items()):
            self.assertEqual(row["mismatches"], 0,
                             "case %r: the first/last frame the map reports is not the one a linear scan finds"
                             % name)
        self.assertEqual((edges["empty"]["first"], edges["empty"]["last"]), ("none", "none"),
                         "an empty track reports a frame it does not carry")
        self.assertEqual((edges["one-key"]["first"], edges["one-key"]["last"]), ("5", "5"))
        self.assertEqual((edges["repeated-frame"]["first"], edges["repeated-frame"]["last"]), ("5", "20"))
        self.assertEqual((edges["far-apart"]["first"], edges["far-apart"]["last"]), ("0", "1000000"))
        self.assertEqual((edges["100000-keys"]["first"], edges["100000-keys"]["last"]), ("0", "99999"))

    def test_the_first_side_is_the_tracks_first_record(self):
        self.assertEqual(frame_of(self.row("zero-to-31", 0)["first"]), 0)
        self.assertEqual(frame_of(self.row("around-a-branch", 29)["first"]), 30)
        self.assertEqual(frame_of(self.row("repeated-frame", 4)["first"]), 5)
        self.assertEqual(frame_of(self.row("100000-keys", 0)["first"]), 0)


if __name__ == "__main__":
    unittest.main()
