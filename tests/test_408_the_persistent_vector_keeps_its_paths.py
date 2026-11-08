#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The 32-way vector the two inputs are built out of keeps its shape at every branch boundary.

What this judges
----------------
一，每一个边界尺寸（0 / 1 / 2 / 31 / 32 / 33 / 63 / 64 / 65 / 1023 / 1024 / 1025 / 32768 / 32769）上，逐个
   追加出来的那一份与一次建出来的那一份是同一份内容，也是同一个身份：分裂与长高这两处算错了，读回来的
   元素会错位。
二，一次 set 只写一个叶：十万个元素里改中间那一个，重新算过的元素字节是 32 个（一个叶），不是十万个。
三，写下去的值与原来逐字节相同，身份就不动（身份是内容，不是第几次写）。
四，写完之后旧值一个字节没变：旧身份仍在，旧内容仍与它的镜像逐格相同。
五，同一份内容走两条路（逐个追加 / 建好再改回来）得到同一个身份；顺序不同则是另一个身份。
六，删除之后剩下的那一份，其身份等于同一份内容一次建出来的身份（边界上的合并与降高没有留下别的形状）。

为什么编译器与结构保证不了这一条
--------------------------------
索引到叶的算式是移位与掩码：掩码写错一位，读回来的仍是那个类型的值，类型系统看不见；"一个节点满没满"
是按元素容量判的（三十二个元素、每个子节点也满），把它写成"子节点数等于三十二"在 1023 → 1024 这一步
会静默错位；删除之后的合并与降高同样只是算术。这些都是算出来的形状，不是类型能说的。而"一次写只重算
一个叶"是算法的事，不是签名的事：器械用元素的字节写入次数把它读出来（那是容器的扩展点，不是为判据开的口）。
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

#: 一个叶装得下几个元素：一次 set 至多重算这么多个元素的字节。
LEAF = 32

BOUNDARIES = (0, 1, 2, 31, 32, 33, 63, 64, 65, 1023, 1024, 1025, 32768, 32769)


_READING = []


def the_reading():
    if not _READING:
        _READING.append(instrument.read(UNIT, hint=UNIT_HINT))
    return _READING[0]


class TheVectorKeepsItsPaths(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {row["case"]: row for row in cls.reading.vectors()}

    def row(self, name):
        self.assertIn(name, self.rows, "the instrument printed no case named %r (it printed %s)"
                      % (name, sorted(self.rows)))
        return self.rows[name]

    def test_every_case_matches_its_mirror(self):
        for name, row in sorted(self.rows.items()):
            self.assertEqual(row["mismatches"], 0,
                             "case %r read back %d element(s) that are not what was written" % (name, row["mismatches"]))
            self.assertEqual(row["old_mismatches"], 0,
                             "case %r moved the value it was written from: %d element(s) changed"
                             % (name, row["old_mismatches"]))

    def test_the_boundaries_build_one_value(self):
        for size in BOUNDARIES:
            pushed = self.row("boundary-%d-push" % size)
            bulk = self.row("boundary-%d-bulk" % size)
            self.assertEqual(pushed["size"], size)
            self.assertEqual(bulk["size"], size)
            self.assertEqual(pushed["identity"], bulk["identity"],
                             "a sequence of %d built one element at a time and built at once are two"
                             " different values (%s vs %s)" % (size, pushed["identity"], bulk["identity"]))

    def test_one_write_rebuilds_one_leaf(self):
        row = self.row("set-100000-middle")
        self.assertLessEqual(row["rehashed"], LEAF,
                             "one write into a 100000 element sequence hashed %d element(s) again: a leaf holds %d"
                             % (row["rehashed"], LEAF))
        self.assertNotEqual(row["identity"], row["old_identity"],
                            "the write left the identity where it was, so the content did not reach the root")
        pushed = self.row("push-100001")
        self.assertLessEqual(pushed["rehashed"], LEAF,
                             "one append hashed %d element(s) again" % pushed["rehashed"])
        self.assertNotEqual(pushed["identity"], pushed["old_identity"])
        for at in (0, 31, 32, 33):
            one = self.row("set-small-%d" % at)
            self.assertLessEqual(one["rehashed"], LEAF,
                                 "one write at %d hashed %d element(s) again" % (at, one["rehashed"]))

    def test_the_same_content_is_the_same_value(self):
        row = self.row("set-the-same-value")
        self.assertEqual(row["identity"], row["other_identity"],
                         "writing the value that was already there moved the identity")
        two_roads = self.row("same-content-two-roads")
        self.assertEqual(two_roads["identity"], two_roads["other_identity"],
                         "the same forty elements reached by two roads are two different values")
        empty = self.row("empty-is-one-value")
        self.assertEqual(empty["identity"], empty["other_identity"],
                         "the empty sequence reached by a deletion is not the empty sequence")
        order = self.row("order-is-content")
        self.assertNotEqual(order["identity"], order["other_identity"],
                            "two elements in the other order came out as the same value")

    def test_a_write_leaves_the_old_value_alone(self):
        for name in ("set-100000-middle", "push-100001", "erase-100001-middle"):
            row = self.row(name)
            self.assertNotEqual(row["old_identity"], "-", "case %r reports no identity for the value it came from" % name)
            self.assertEqual(row["old_mismatches"], 0,
                             "case %r wrote into the value it was given: %d element(s) of the old value moved"
                             % (name, row["old_mismatches"]))

    def test_a_deletion_lands_on_the_shape_of_a_fresh_build(self):
        for at in (0, 31, 32, 33):
            erased = self.row("erase-small-%d" % at)
            fresh = self.row("boundary-%d-bulk" % at)
            self.assertEqual(erased["size"], at)
            self.assertEqual(erased["identity"], fresh["identity"],
                             "deleting the element at %d left a value that is not the sequence of %d elements"
                             % (at, at))

    def test_a_deletion_costs_the_leaves_to_its_right(self):
        # 这一条把删除的代价写在读数里：它不是一次写一个叶，而是把右边每一个元素挪一格。数字变了就要重说。
        row = self.row("erase-100001-middle")
        self.assertGreater(row["rehashed"], LEAF,
                           "a deletion in the middle of a 100001 element sequence hashed only %d element(s):"
                           " either the vector grew a hole-per-node shape (then this reading and its comment"
                           " must be rewritten) or it deleted the wrong element" % row["rehashed"])
        self.assertEqual(row["size"], 100000)


class TheKeyMapKeepsItsCost(unittest.TestCase):
    """The frame-keyed map the key lists are made of: one key costs one path, whatever the track holds."""

    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()
        cls.rows = {row["case"]: row for row in cls.reading.keymaps()}

    def row(self, name):
        self.assertIn(name, self.rows, "the instrument printed no key map case named %r (it printed %s)"
                      % (name, sorted(self.rows)))
        return self.rows[name]

    def test_every_case_matches_its_mirror(self):
        for name, row in sorted(self.rows.items()):
            self.assertEqual(row["mismatches"], 0,
                             "key map case %r read back %d key(s) that are not what was written"
                             % (name, row["mismatches"]))

    def test_a_write_costs_one_path(self):
        row = self.row("set-100000")
        self.assertEqual(row["keys"], 100000)
        # 一个叶最多三十二个键：一次写重算的是那一个叶的元素字节，不是十万个。
        self.assertLessEqual(row["hashed"], LEAF,
                             "one write into a 100000 key track hashed %d element(s) again" % row["hashed"])
        # 一个叶的 32 格加上这一次写带进来的那一条。
        self.assertLessEqual(row["copied"], LEAF + 1,
                             "one write into a 100000 key track copied %d element(s)" % row["copied"])
        self.assertNotEqual(row["identity"], row["other_identity"],
                            "the write left the identity where it was, so the content did not reach the root")

    def test_a_delete_costs_the_same_at_every_length(self):
        big = self.row("erase-100000")
        small = self.row("erase-32")
        for cell in ("hashed", "copied", "made"):
            self.assertEqual(big[cell], small[cell],
                             "one delete out of 100000 keys costs %s=%d and one out of 32 costs %d: the cost still"
                             " grows with the track" % (cell, big[cell], small[cell]))
        self.assertLessEqual(big["hashed"], LEAF, "one delete hashed %d element(s) again" % big["hashed"])
        self.assertLessEqual(big["copied"], LEAF,
                             "one delete copied %d element(s): a delete still moves elements" % big["copied"])

    def test_the_sweep_costs_one_leaf_per_delete(self):
        row = self.row("erase-20000-across-200-tracks")
        self.assertEqual(row["keys"], 0, "the sweep left %d key(s) behind" % row["keys"])
        deletes = 20000
        self.assertLessEqual(row["copied"], deletes * LEAF,
                             "twenty thousand deletes copied %d element(s): more than one leaf each"
                             % row["copied"])
        self.assertLessEqual(row["hashed"], deletes * LEAF,
                             "twenty thousand deletes hashed %d element(s): more than one leaf each" % row["hashed"])
        self.assertGreater(row["copied"], 0)

    def test_a_delete_that_names_no_key_is_not_a_write(self):
        row = self.row("erase-absent")
        self.assertEqual(row["identity"], row["other_identity"],
                         "deleting a frame that carries no key moved the value")
        self.assertEqual((row["hashed"], row["copied"], row["made"]), (0, 0, 0),
                         "deleting a frame that carries no key touched %d/%d/%d element(s)"
                         % (row["hashed"], row["copied"], row["made"]))

    def test_a_repeated_frame_keeps_every_record(self):
        row = self.row("repeated-frame")
        self.assertEqual(row["keys"], 5, "a frame a file repeated three times gave %d key(s) in all" % row["keys"])
        self.assertEqual(row["mismatches"], 0,
                         "the records of the repeated frame are not the ones the file carried, in canonical order")
        written = self.row("repeated-frame-after-a-write")
        self.assertEqual(written["keys"], 3,
                         "one write at a frame that carried three records left %d key(s)" % written["keys"])
        self.assertNotEqual(written["identity"], written["other_identity"],
                            "the write left the identity where it was")
        erased = self.row("repeated-frame-erased")
        self.assertEqual(erased["removed"], 3,
                         "one delete at a frame that carried three records said it took %d" % erased["removed"])
        self.assertEqual(erased["keys"], 2)

    def test_the_sweep_says_how_many_records_went(self):
        row = self.row("erase-20000-across-200-tracks")
        self.assertEqual(row["removed"], 20000,
                         "twenty thousand deletes said they took %d record(s)" % row["removed"])

    def test_the_same_keys_are_one_value(self):
        row = self.row("two-roads")
        self.assertEqual(row["identity"], row["other_identity"],
                         "the same hundred thousand keys written in the other order are two different values")
        empty = self.row("empty")
        erased = self.row("empty-reached-by-a-delete")
        self.assertEqual(empty["identity"], erased["identity"],
                         "the empty map reached by deleting the last key is not the empty map")
        far = self.row("far-apart")
        self.assertEqual(far["keys"], 2, "two keys a million frames apart are %d keys" % far["keys"])



if __name__ == "__main__":
    unittest.main()

