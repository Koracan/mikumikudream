#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: mise run bench -- the read-only bench item records its slopes and judges none
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BENCH = os.path.join(ROOT, "benchmarks")
for _path in (HERE, os.path.join(ROOT, "tools"), BENCH):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import cost_vs_project_size                            # noqa: E402 —— 被测的那一条待测项只有这一份
import tmp_root                                       # noqa: E402 —— 临时根只有那一份
import test_58_run_all_bench_machine_face as bench_face  # noqa: E402 —— 假 bench 树与 runner 的跑法只有那一份

TMP = tmp_root.tmp_dir("t267-read-only-bench-item")
# 假树必须落在本族自己的临时根下：helper 的默认根属于另一族。
bench_face.TMP = TMP

#: 三档的点：(档名, 键数, duration_ms)。毫秒是登记读数，不由本次量出来。
BEFORE_SHAPE_POINTS = (("1x", 15038, 127.6), ("2x", 30076, 168.8), ("4x", 60152, 226.4))
#: 反证那组：规模翻倍、时长翻十倍。
TENFOLD_POINTS = (("1x", 15038, 127.6), ("2x", 30076, 1276.0), ("4x", 60152, 12760.0))
OLD_CEILING_US_PER_KEY = 0.5
#: 轨道数与帧域两格只判照抄，不判其值。
TRACKS = 206
SPAN = 7191

FAKE_ITEM_NAME = "read_only_tenfold"

#: 假待测项重放这条待测项的读数拼法，喂的是点而不是一次量；由真 runner 回答整趟是否算量不出来。
FAKE_ITEM_MODULE = '''import sys

sys.path.append(%(bench_dir)r)

import cost_vs_project_size as item_under_test

from registry import bench_item

POINTS = %(points)r


def read_only_tenfold():
    """This fixture measures nothing: it replays the item's own reading path on a set of points."""
    readings = item_under_test.read_only_readings(POINTS, item_under_test.READ_REPEATS,
                                                  %(tracks)d, %(span)d)
    return {"command": "the read-only script replayed from a reading (this fixture measures nothing)",
            "preview": "export",
            "world_frame": 0,
            "start_frame": 0,
            "readings": readings}


# BENCH-ITEM: read_only_tenfold -- the read-only item's own reading path replayed on a set of points
BENCH_ITEMS = (
    bench_item("read_only_tenfold", "the read-only item's own reading path, replayed on points",
               "the read-only script replayed from a reading (this fixture measures nothing)",
               read_only_tenfold),
)
'''


def slope_between(earlier, later):
    """两点 (键数, 毫秒) 间的斜率，单位微秒/键；判据自己算，不取被测那一侧的值。"""
    return (later[1] - earlier[1]) * 1000.0 / float(later[0] - earlier[0])


def slope_cell(earlier_label, later_label):
    return "slope_us_per_key_%s_to_%s" % (earlier_label, later_label)


def adjacent_pairs(points):
    return list(zip(points, points[1:]))


def readings_for(points):
    """喂的是点，不起进程。"""
    return cost_vs_project_size.read_only_readings(points, cost_vs_project_size.READ_REPEATS,
                                                   TRACKS, SPAN)


def fake_tree(name):
    repo = bench_face.make_fake_bench(name)
    os.remove(os.path.join(repo, "benchmarks", "probe_items.py"))
    bench_face.write(os.path.join(repo, "benchmarks", "record_only_items.py"),
                     FAKE_ITEM_MODULE % {"bench_dir": BENCH, "points": TENFOLD_POINTS,
                                         "tracks": TRACKS, "span": SPAN})
    return repo


class TheScalesAreStillTranscribedTest(unittest.TestCase):
    def test_each_scale_keeps_its_keys_and_its_milliseconds(self):
        readings = readings_for(BEFORE_SHAPE_POINTS)
        for label, keys, milliseconds in BEFORE_SHAPE_POINTS:
            self.assertEqual(readings.get("keys_scale_%s" % label), keys,
                             "the reading lost the key count of scale %s: %s"
                             % (label, sorted(readings)))
            self.assertEqual(readings.get("duration_ms_scale_%s" % label), milliseconds,
                             "the reading lost the milliseconds of scale %s: %s"
                             % (label, sorted(readings)))
        self.assertEqual(readings.get("duration_ms"), BEFORE_SHAPE_POINTS[-1][2],
                         "the headline reading has to be the biggest scale's own milliseconds: %s"
                         % readings)
        self.assertEqual(readings.get("reads_per_scale"), 4,
                         "every scale is measured 4 times and the reading says how many: %s" % readings)
        self.assertEqual(readings.get("tracks"), TRACKS, readings)
        self.assertEqual(readings.get("span"), SPAN, readings)

    def test_the_two_adjacent_slopes_are_still_written_down(self):
        readings = readings_for(BEFORE_SHAPE_POINTS)
        for earlier, later in adjacent_pairs(BEFORE_SHAPE_POINTS):
            cell = slope_cell(earlier[0], later[0])
            self.assertIn(cell, readings, "the reading lost the slope %s: %s"
                          % (cell, sorted(readings)))
            self.assertAlmostEqual(
                float(readings[cell]),
                slope_between((earlier[1], earlier[2]), (later[1], later[2])), places=5,
                msg="the transcribed slope %s is not the line through its own two points" % cell)


class TheSameNumbersAreRecordedAndNotJudgedTest(unittest.TestCase):
    def test_a_duration_that_grows_tenfold_is_recorded_without_a_verdict(self):
        try:
            readings = readings_for(TENFOLD_POINTS)
        except Exception as exc:  # noqa: BLE001 —— 抛了就是这一条的红：斜率不再是一条判据
            self.fail("this item's reading path judged a slope: it raised %s: %s -- a slope is"
                      " recorded now, never a verdict" % (type(exc).__name__, exc))
        for earlier, later in adjacent_pairs(TENFOLD_POINTS):
            cell = slope_cell(earlier[0], later[0])
            recorded = float(readings[cell])
            self.assertAlmostEqual(recorded,
                                   slope_between((earlier[1], earlier[2]), (later[1], later[2])),
                                   places=5,
                                   msg="the reading does not transcribe %s" % cell)
            self.assertGreater(recorded, OLD_CEILING_US_PER_KEY,
                               "this arm only says something if the numbers are over the old"
                               " ceiling (%r us/key), and %s recorded %r"
                               % (OLD_CEILING_US_PER_KEY, cell, recorded))
        for label, _keys, milliseconds in TENFOLD_POINTS:
            self.assertEqual(readings.get("duration_ms_scale_%s" % label), milliseconds,
                             "the transcribed milliseconds of scale %s are gone: %s"
                             % (label, sorted(readings)))


class TheRunNoLongerRecordsThisItemAsUnmeasuredTest(unittest.TestCase):
    def test_a_run_of_the_tenfold_reading_is_measured_and_exits_zero(self):
        repo = fake_tree("read-only-record-only")
        rc, out = bench_face.run_runner(repo)
        self.assertEqual(rc, 0, "a run whose only item records its slopes has to be green (exit 0):"
                                " %s" % out)
        text_path, _twin = bench_face.result_paths(out)
        body = bench_face.read(text_path)
        rows = bench_face.item_rows(body)
        self.assertEqual([row["item"] for row in rows], [FAKE_ITEM_NAME], body)
        self.assertEqual((rows[0]["status"], rows[0]["invalid"]), ("measured", "-"),
                         "the item that records a tenfold slope is still un-measured: %s" % rows[0])
        run = bench_face.RUN_ROW.search(body)
        self.assertIsNotNone(run, "the result file has no [RUN] line: %s" % body)
        self.assertEqual((run.group("items"), run.group("measured"), run.group("void")),
                         ("1", "1", "0"), run.group(0))
        cells = dict((match[1], match[2])
                     for match in bench_face.READING_ROW.findall(bench_face.result_body(body)))
        for label, keys, milliseconds in TENFOLD_POINTS:
            self.assertEqual(float(cells.get("duration_ms_scale_%s" % label, "nan")), milliseconds,
                             "the result file lost the milliseconds of scale %s: %s"
                             % (label, sorted(cells)))
            self.assertEqual(int(cells.get("keys_scale_%s" % label, "nan")), keys,
                             "the result file lost the key count of scale %s: %s"
                             % (label, sorted(cells)))
        for earlier, later in adjacent_pairs(TENFOLD_POINTS):
            cell = slope_cell(earlier[0], later[0])
            self.assertIn(cell, cells, "the transcription line %s is not in the result file: %s"
                          % (cell, sorted(cells)))
            self.assertAlmostEqual(float(cells[cell]),
                                   slope_between((earlier[1], earlier[2]), (later[1], later[2])),
                                   places=5, msg="the result file transcribes %s wrong" % cell)
        self.assertIn(cost_vs_project_size.RESTAND_CELL, cells,
                      "the result file carries no re-stand cell: %s" % sorted(cells))


class TheReadingSaysWhenToReStandTest(unittest.TestCase):
    def test_the_reading_names_the_reading_it_would_be_re_stood_on(self):
        readings = readings_for(BEFORE_SHAPE_POINTS)
        cell = cost_vs_project_size.RESTAND_CELL
        self.assertIn(cell, readings, "the reading carries no re-stand cell (%r): %s"
                      % (cell, sorted(readings)))
        marker = readings[cell]
        self.assertIsInstance(marker, str, "the re-stand cell is not a name: %r" % (marker,))
        self.assertRegex(marker, r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$",
                         "the re-stand cell has to be one reading name a judge can read, not a"
                         " sentence: %r" % (marker,))
        self.assertIn("keys", marker,
                      "the judgement has to be re-stood on a count of keys, and %r names no count"
                      % (marker,))
        self.assertNotIn("duration", marker, "%r names a duration, not a count" % (marker,))
        self.assertNotIn("_ms", marker, "%r names milliseconds, which stay record-only" % (marker,))
        self.assertEqual(marker, cost_vs_project_size.restand_declaration()[cell],
                         "the item and its declaration disagree about the re-stand cell: %r vs %r"
                         % (marker, cost_vs_project_size.restand_declaration()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
