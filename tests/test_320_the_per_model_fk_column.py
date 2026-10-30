#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：逐模型 FK 那一列（库层逐拍器械那一行多出来的一格）。

读数来自既有那支库层器械 build/beat_keeps_its_state_test.exe（行形在 docs/agents/instrument-self-report.md）：
它驱动产品自己的会话，同一份会话走三种"这一拍"，每个测点自报一行。这一票给那一行加了一列 fk_per_model：
逐模型的 FK 次数，逗号分隔，一份模型一个数。判据只读这一列与它旁边那一格，不打开 src/，不取钟，不睡。

两模型工程（产品自己两次 add_model 之后自己存盘）上判四件事：

一、列的形状：每一行都带着它，项数等于工程里的模型数，每一项都是整数。
二、每一行的逐模型之和逐位等于同一行的 fk 那一格（不是近似、不是"约等于"）：整批那一格就是这几行的和，
   没有第二份计数可以跟它漂开。
三、换帧那一趟每一份模型各涨一次、同帧连推那一拍一份都不涨（与 fk 那一格同形）。
四、反证：$MMDM_MODEL_FK_FROZEN=1 把这一列冻成 0（产品自己在打开时打一行 [WARN] ... TEST INJECTION ...）。
   这时第二条必红并点名判什么 / 期望什么 / 实际拿到什么；同时 fk 那一格一个数都没变，所以这一列不再等于它。
   两臂的其它格（含每一批的字节摘要 batch）逐位相同：注入只改这一列，不改产品的任何一个字节。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"逐模型的和等于整批那一格"这条关系与"这一拍谁跑了
FK 那一趟"，不判求值器把那一列存在哪、用什么容器、以什么顺序收；换一份并行调度、把计数收进另一个结构，
只要每个模型各涨一次、和等于整批，它就绿。

判不了什么

- 不判"逐模型"在多线程下的收集顺序：并行时谁先跑完不进判据（那一族由 test_313 与器械的轮流开关看着）。
- 不判这一列背后省了多少时间：这里一格时长也没有。
- 不判静态模型该不该跑 FK：这一票只让它读得出来（票 13 才让静态那一份不涨）。
- 工程里两份模型是同一份资产的两次实例：两份的骨数一样，所以"和等于整批"抓得住"整批被抄了两遍"，
  抓不住"其中一份替另一份背了账"——后者要两份不同资产，留给 06/12 的现场。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import instrument_self_report as instrument  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t320-per-model-fk")
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "beat_keeps_its_state_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is beat_keeps_its_state_test, declared in"
             " src/session/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
STEPS = 3

#   反证缝：把逐模型 FK 那一列冻成 0（产品级注入，产品自己打 [WARN] 那一行）。
FK_FROZEN = "MMDM_MODEL_FK_FROZEN"
INJECTIONS = (FK_FROZEN, "MMDM_REPUBLISH_EVERY_MODEL", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH",
              "MMDM_MODEL_SLOTS_FROM_THE_BATCH", "MMDM_MODEL_THREADS", "MMDM_MODEL_THREADS_SHIFT",
              "MMDM_MODEL_THREADS_SKIN_ROUND", "MMDM_MODEL_THREADS_WARNINGS_BY_FINISH",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS")

#   fk 那一列的邻居：改这一列不许动它们中的任何一个（注入只改一格读数，不改产品的字节）。
UNTOUCHED = ("fk", "write_backs", "after_physics", "pose_serial", "skin_count", "skinned_vertices",
             "skin_containers", "bone_matrix_rows", "bone_matrix_bytes", "morph_weight_bytes", "streams", "batch",
             "frames", "beats", "runtime_builds", "sampler_builds")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(overrides)
    return env


def two_model_project():
    """两模型工程：同一份资产的两次实例，产品自己 add_model 两次之后自己存盘。"""
    port = PortOnAHostWithNoWindow("t320-two-models")
    saved = work("two-models.project.json")

    def ask(operator, **params):
        answer = port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                                "params": dict((name, str(value)) for name, value in params.items())})
        if not answer.get("ok"):
            raise AssertionError("the windowless session refused %s %r: %r"
                                 % (operator, params, answer.get("text")))
        return answer

    try:
        for name, params in door(MODEL, MOTION):
            ask(name, **params)
        ask("add_model", path=MODEL)
        ask("open_motion", path=MOTION)
        ask("save_project", path=saved)
    finally:
        port.close()
    return saved


def model_count(path):
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    return len((document.get("scene") or {}).get("models") or [])


_RUNS = {}


def a_run(name, injected=False):
    """一趟器械：两份模型的工程，三种"这一拍"各走一遍。"""
    key = (name, injected)
    if key in _RUNS:
        return _RUNS[key]
    project = two_model_project()
    extra = {FK_FROZEN: "1"} if injected else {}
    reading = instrument.read(UNIT, cwd=ROOT, args=("--project", project, "--frame", "0", "--steps", str(STEPS)),
                             env=clean_environment(**extra), hint=UNIT_HINT)
    if reading.returncode != 0:
        raise AssertionError("the instrument ended rc=%d, so this run has no reading to judge:\n%s\n%s"
                             % (reading.returncode, reading.text[-3000:], reading.stderr[-3000:]))
    run = {"rows": reading.keeps(), "stderr": reading.stderr, "models": model_count(project)}
    _RUNS[key] = run
    return run


def rows_by_name(rows):
    return dict((row["name"], row) for row in rows)


def column_of(row, where):
    text = row.get("fk_per_model")
    if not isinstance(text, str) or not text.strip():
        raise AssertionError("%s: the point %r carries no fk_per_model column (it reads %r): the per-model FK"
                             " count this ticket is about cannot be read at all" % (where, row.get("name"), text))
    pieces = text.split(",")
    values = []
    for piece in pieces:
        if not piece.strip().lstrip("-").isdigit():
            raise AssertionError("%s: the point %r carries %r in its fk_per_model column, which is not a list of"
                                 " whole numbers" % (where, row.get("name"), piece))
        values.append(int(piece))
    return values


def column_problems(rows, models, where):
    """一 + 二：列的形状与"逐模型之和逐位等于整批那一格"。"""
    problems = []
    for row in rows:
        values = column_of(row, where)
        if len(values) != models:
            problems.append("%s: at %r the per-model FK column %r carries %d number(s) and the project holds %d"
                            " model(s): one column entry per model, in scene order"
                            % (where, row.get("name"), values, len(values), models))
            continue
        if any(value < 0 for value in values):
            problems.append("%s: at %r the per-model FK column %r carries a negative count"
                            % (where, row.get("name"), values))
        summed = sum(values)
        if summed != row.get("fk"):
            problems.append("%s: at %r the per-model FK column %r sums to %d and the batch fk cell reads %r: the"
                            " batch cell is the sum of the models' own passes, not a second count that can disagree"
                            " with them" % (where, row.get("name"), values, summed, row.get("fk")))
    return problems


def the_walk_problems(rows, models, where):
    """三：换帧那一趟每一份模型各涨一次；同帧连推那一拍一份都不涨。"""
    problems = []
    by_name = rows_by_name(rows)
    opened = by_name.get("walk/opened")
    if opened is None:
        return ["%s: the reading carries no walk/opened point (it reads %r)" % (where, sorted(by_name))]
    base = column_of(opened, where)
    walked = 0
    for frame in range(1, STEPS + 1):
        row = by_name.get("walk/frame-%d" % frame)
        if row is None:
            continue
        walked += 1
        values = column_of(row, where)
        wanted = [value + frame for value in base]
        if values != wanted:
            problems.append("%s: after %d frame(s) the per-model FK column reads %r, expected %r: every model of the"
                            " scene runs the pass once per frame" % (where, frame, values, wanted))
    if walked < 2:
        problems.append("%s: only %d frame(s) were walked: \"a frame change runs each model's FK pass once\" is"
                        " judged over nothing" % (where, walked))
    beats_opened = by_name.get("beats/opened")
    if beats_opened is None:
        return problems + ["%s: the reading carries no beats/opened point (it reads %r)" % (where, sorted(by_name))]
    beat_base = column_of(beats_opened, where)
    for beat in range(1, STEPS + 1):
        row = by_name.get("beats/beat-%d" % beat)
        if row is None:
            continue
        values = column_of(row, where)
        if values != beat_base:
            problems.append("%s: the same-frame beat %d reads the per-model FK column %r and the opened point reads"
                            " %r: a beat that only advances the world runs no FK pass for any model"
                            % (where, beat, values, beat_base))
    if len(beat_base) != models:
        problems.append("%s: the beats arm reads %d column entries for %d model(s)" % (where, len(beat_base), models))
    return problems


class ThePerModelFkColumnTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.good = a_run("good")

    def test_every_point_carries_one_number_per_model(self):
        problems = column_problems(self.good["rows"], self.good["models"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T320] A: %d model(s) -> %r"
              % (self.good["models"],
                 [(row["name"], column_of(row, "the two-model run")) for row in self.good["rows"][:3]]))

    def test_the_column_sums_to_the_batch_cell_on_every_point(self):
        problems = column_problems(self.good["rows"], self.good["models"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        by_name = rows_by_name(self.good["rows"])
        point = by_name["walk/frame-%d" % STEPS]
        print("[T320] B: at %r the column %r sums to %d and fk reads %d"
              % (point["name"], column_of(point, "the two-model run"), sum(column_of(point, "the two-model run")),
                 point["fk"]))
        self.assertEqual(sum(column_of(point, "the two-model run")), point["fk"])

    def test_a_frame_change_runs_every_models_pass_once_and_a_beat_runs_none(self):
        problems = the_walk_problems(self.good["rows"], self.good["models"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        by_name = rows_by_name(self.good["rows"])
        print("[T320] C: opened %r -> walk/frame-%d %r; beats/beat-%d %r"
              % (column_of(by_name["walk/opened"], "the two-model run"), STEPS,
                 column_of(by_name["walk/frame-%d" % STEPS], "the two-model run") if "walk/frame-%d" % STEPS in by_name
                 else None, STEPS,
                 column_of(by_name["beats/beat-%d" % STEPS], "the two-model run")
                 if "beats/beat-%d" % STEPS in by_name else None))


class TheFreezeIsRedTest(unittest.TestCase):
    """四：把这一列冻成 0（产品级注入），第二类判据必红，而产品的其它格一个数都不变。"""

    @classmethod
    def setUpClass(cls):
        cls.good = a_run("good")
        cls.injected = a_run("injected", injected=True)

    def test_the_product_says_the_injection_is_on(self):
        text = self.injected["stderr"]
        self.assertIn(FK_FROZEN, text, "the injected arm's stderr does not name %s at all: %r"
                      % (FK_FROZEN, text[-800:]))
        self.assertIn("[WARN]", text)
        self.assertIn("TEST INJECTION", text)
        print("[T320] D: %s" % [line for line in text.splitlines() if "TEST INJECTION" in line][0][:200])

    def test_the_frozen_column_no_longer_sums_to_the_batch_cell(self):
        self.assertEqual(column_problems(self.good["rows"], self.good["models"], "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = column_problems(self.injected["rows"], self.injected["models"], "the injected run")
        self.assertTrue(red, "a column frozen to 0 while the batch cell keeps counting is still judged as fine")
        self.assertIn("sums to 0", " ".join(red))
        by_name = rows_by_name(self.injected["rows"])
        point = by_name["walk/frame-%d" % STEPS]
        self.assertEqual(sum(column_of(point, "the injected run")), 0)
        self.assertGreater(point["fk"], 0, "the batch fk cell reads 0 under the injection too: the freeze took the"
                                           " batch cell with it, so this arm proves nothing")
        print("[T320] E: injected column %r sums to 0 and fk reads %d -> %s"
              % (column_of(point, "the injected run"), point["fk"], red[0][:160]))

    def test_the_injection_changes_nothing_but_that_column(self):
        good = rows_by_name(self.good["rows"])
        injected = rows_by_name(self.injected["rows"])
        self.assertEqual(sorted(good), sorted(injected), "the two arms do not even report the same points")
        for name in sorted(good):
            for cell in UNTOUCHED:
                self.assertEqual(good[name][cell], injected[name][cell],
                                 "the injection moved %r at %r (%r -> %r): it is a reading seam, it must not change"
                                 " one byte of the product" % (cell, name, good[name][cell], injected[name][cell]))
        print("[T320] F: %d point(s) x %d cell(s) identical, only fk_per_model differs"
              % (len(good), len(UNTOUCHED)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
