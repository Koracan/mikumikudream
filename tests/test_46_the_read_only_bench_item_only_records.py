#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: mise run bench -- the read-only bench item records its slopes and judges none
"""只读命令那条 bench 待测项（benchmarks/cost_vs_project_size.py 的 read_only_command_slope）从
"拿墙钟斜率判产品"改成"只记不判"：三档规模（1x / 2x / 4x）各自的键数与毫秒、相邻两档的斜率照旧逐格
转录，判词从这条读数里退场 —— 它不再抛、不再让那一条读数是 void、也不再让整趟跑退出码 11。

射程：这一族判的是**读数机器**的两半 —— 这条待测项拼读数的那一处（喂它几个点，它吐出哪几格）以及
bench 的 status 机器（交回读数 = measured / 退出码 0）。喂进去的是点（键数 / 毫秒），喂出来的是一条
读数与一次真跑的 runner 判词；它不起窗口、不量墙钟、不读产品源码、也不看这台机器当时忙不忙。

四条，各带一条会失败的路径（反证 = 同一条命令在注入那次跑里的红，记在票 01 的 Comments 里）：

一，转录照旧：三档各自的键数与毫秒、相邻两档的斜率都在读数里，每档重复次数还是 4（读数自己说）。
   把斜率那一格拆掉，这一条就红。
二，只记不判：一组「规模翻倍、时长翻十倍」的读数（15038 键 127.6 ms -> 30076 键 1276 ms）喂进去，
   读数照出、一个判词都不长，而那几个斜率逐格写在读数里。把老那条闸（0.5 微秒/键）塞回这把拼法里，
   这一条就红 —— 那组数是上限的百倍往上，所以它绿不是因为数温和。
三，整趟跑不再被判成"量不出来"：同一条读数交给真的 runner，它写 status=measured、退出码 0，结果
   文件里那几行转录（每档的键数 / 毫秒、每一对相邻档的斜率）逐格在。
四，什么时候该重新立：读数里那一格是一个**读数名**（只读遍历这一趟访问了几个键），不是一句散文；
   绝对毫秒只记不判。把那格换成一句话、或者删掉，这一条就红。

重新立的条件：产品能为一条只读遍历自报「这一趟访问了几个键」时，判据按那个计数重立（读数里的
restand_on_reading 那一格就是它的名字），绝对毫秒继续只记录。
"""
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
#   假树落在**这一族自己**的临时根下（那个 helper 住在另一个模块里，它自己的临时根换成这一族的）。
bench_face.TMP = TMP

#: 三档规模上的那三个点：(档名, 键数, duration_ms)。键数是样本自己的（73 键/轨 × 206 轨，1x / 2x / 4x
#: 三档共享帧域 0..7191），毫秒是上一版那个形状的登记读数（notes-scale §6 那次真跑）。
BEFORE_SHAPE_POINTS = (("1x", 15038, 127.6), ("2x", 30076, 168.8), ("4x", 60152, 226.4))
#: 反证那组：规模翻倍、时长翻十倍。它今天会把老那条闸判红（斜率是上限的百倍往上）。
TENFOLD_POINTS = (("1x", 15038, 127.6), ("2x", 30076, 1276.0), ("4x", 60152, 12760.0))
#: 本票删掉的那条闸的上限（微秒 / 键）。它只住在这一份反证里：给读的人看这组数有多红。
OLD_CEILING_US_PER_KEY = 0.5
#: 读数里那两格元数据（轨道数与帧域）：它们从样本记录里来，判据只判它们照抄过来了。
TRACKS = 206
SPAN = 7191

FAKE_ITEM_NAME = "read_only_tenfold"

#: 假树里那一条待测项：它把**这条待测项自己的**读数拼法重放一遍（喂的是点，不是一次量）。
#: 它存在只为一件事：让"这组读数会不会让整趟跑变成量不出来"由真的 runner 回答，而不是由读代码的人回答。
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
    """两点 (键数, 毫秒) 之间的斜率（微秒 / 键）：判据自己算一遍，期望值不来自被测那一侧。"""
    return (later[1] - earlier[1]) * 1000.0 / float(later[0] - earlier[0])


def slope_cell(earlier_label, later_label):
    """读数里相邻两档斜率那一格的名字。"""
    return "slope_us_per_key_%s_to_%s" % (earlier_label, later_label)


def adjacent_pairs(points):
    return list(zip(points, points[1:]))


def readings_for(points):
    """把一组点喂给这条待测项拼读数的那一处（一个括号都不起：喂的是点，不是那次量）。"""
    return cost_vs_project_size.read_only_readings(points, cost_vs_project_size.READ_REPEATS,
                                                   TRACKS, SPAN)


def fake_tree(name):
    """一棵假 bench 树：runner 那几份零件 + 一条重放这条待测项读数拼法的假待测项。"""
    repo = bench_face.make_fake_bench(name)
    os.remove(os.path.join(repo, "benchmarks", "probe_items.py"))
    bench_face.write(os.path.join(repo, "benchmarks", "record_only_items.py"),
                     FAKE_ITEM_MODULE % {"bench_dir": BENCH, "points": TENFOLD_POINTS,
                                         "tracks": TRACKS, "span": SPAN})
    return repo


class TheScalesAreStillTranscribedTest(unittest.TestCase):
    """三档各自量、各自转录：键数、毫秒、相邻两档的斜率。"""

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
    """规模翻倍、时长翻十倍：读数照出，一个判词都不长。"""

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
    """同一条读数交给真的 runner：status=measured、退出码 0、结果文件里转录逐格在。"""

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
    """重新立的条件是一格机读的名字，不是一句散文。"""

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
