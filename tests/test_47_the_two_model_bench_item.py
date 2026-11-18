#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools"), os.path.join(ROOT, "benchmarks")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import registry                                          # noqa: E402 —— 待测项的收集：只有一份实现
import run_bench                                         # noqa: E402 —— runner 的那一行与那一条命令：只有一份实现
import two_models_one_move as item                       # noqa: E402 —— 这一条待测项自己的名字与格名
import tmp_root                                          # noqa: E402 —— 临时文件的唯一落点

#: 两臂的读数前缀，跟着待测项自己的臂名走。
ARMS = (item.ONE_MODEL, item.TWO_MODELS)
#: 每一臂必须有的读数格（名字 + 含义）；相位与逐模型那一段另判。
ARM_CELLS = (
    ("instances", "how many instances the scene really holds"),
    ("edits", "how many edits this arm's beat made"),
    ("bone", "the bone this arm wrote its key on"),
    ("frame", "the frame this arm wrote its key at"),
    ("model_usage_before", "the per-model rows before this arm's beat"),
    ("model_usage", "the per-model rows after this arm's beat"),
    ("columns", "the sentence the product prints beside those rows (the batch totals live in it)"),
    ("beat_duration_ms", "this arm's own beat, in the product's own milliseconds"),
    ("assembly_duration_ms", "what assembling this arm's batch of bytes cost"),
    ("viewport_assembly.calls", "how many times the assembly phase ran to hand that batch over"),
    ("viewport_assembly.ms", "how long that assembly phase took"),
)
#: 身份四格：缺了就不许当回归读数用。
IDENTITY_CELLS = ("command", "preview", "start_frame")
#: 两个合计 = 逐模型那几行之和；蒙皮那格属于 appearance，不在此列。
TOTALS = ("runtime_builds", "sampler_builds")
ROW_CELLS = ("index",) + TOTALS


def collected():
    """登记表里这一条 -> (条目或 None, 问题列表)。"""
    items, problems = registry.collect(ROOT)
    found = None
    for entry in items.get(item.MODULE, []):
        if entry["name"] == item.ITEM:
            found = entry
            break
    return found, problems


_RUN = []


def the_run():
    """按 runner 的命令真跑一次 -> 它交回的读数。"""
    if _RUN:
        return _RUN[0]
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "benchmarks", "run_bench.py"),
                           "--_item", "%s:%s" % (item.MODULE, item.ITEM)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT)
    payload = run_bench.item_line(proc.stdout or "")
    if payload is None or payload.get("error"):
        raise AssertionError("this item handed back no reading (rc=%d): %s"
                             % (proc.returncode, (payload or {}).get("error") or fold(proc.stderr, 1600)))
    _RUN.append(payload)
    return _RUN[0]


def fold(text, limit=800):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def cell_problems(label, readings, cells):
    problems = []
    for cell, what in cells:
        key = label + "." + cell
        if readings.get(key) in (None, ""):
            problems.append("%s: the reading carries no %r cell (%s): it reads %r"
                            % (label, key, what, readings.get(key)))
    for name in item.PHASE_NAMES:
        for suffix in ("calls", "ms"):
            key = "%s.beat_phase.%s.%s" % (label, name, suffix)
            if readings.get(key) is None:
                problems.append("%s: the reading carries no %r cell: this arm's beat has nine phase readings, one"
                                " per named phase" % (label, key))
    return problems


def rows_of(label, readings, problems):
    """读不出来就是结论，不往下猜。"""
    raw = readings.get(label + ".model_usage")
    try:
        rows = json.loads(raw or "null")
    except ValueError:
        rows = None
    if not isinstance(rows, list) or not rows:
        problems.append("%s: %r is not a list of per-model rows (%r): this arm's per-model counts cannot be read"
                        % (label, label + ".model_usage", raw))
        return []
    return rows


def row_problems(label, readings, instances):
    problems = []
    rows = rows_of(label, readings, problems)
    if not rows:
        return problems
    if len(rows) != instances:
        problems.append("%s: the reading carries %d per-model row(s) and the same reading says the scene holds %r"
                        " instance(s): one row per model" % (label, len(rows), instances))
    for at, row in enumerate(rows):
        missing = [cell for cell in ROW_CELLS if not isinstance(row.get(cell), int) or isinstance(row.get(cell), bool)]
        if missing:
            problems.append("%s: row %d carries no whole number in %r (it reads %r)"
                            % (label, at, missing, row))
    cells = cells_of(readings.get(label + ".columns") or "")
    for total in TOTALS:
        summed = sum(row[total] for row in rows
                     if isinstance(row.get(total), int) and not isinstance(row.get(total), bool))
        declared = cells.get(total)
        if declared is None:
            problems.append("%s: the sentence the product printed carries no %r total (it reads %r)"
                            % (label, total, readings.get(label + ".columns")))
        elif declared != str(summed):
            problems.append("%s: the %s total the product printed is %r and the per-model rows sum to %d: the batch"
                            " number is the sum of the rows, not a second count beside them"
                            % (label, total, declared, summed))
    return problems


def cells_of(text):
    """产品自报的那几格是 名字=数字 / 名字=1,2 的形状。"""
    return dict(item.CELL.findall(text or ""))


class TheTwoModelBenchItemTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.entry, cls.declaration_problems = collected()
        cls.payload = the_run()
        cls.readings = cls.payload.get("readings") or {}

    def test_the_item_is_collected(self):
        problems = list(self.declaration_problems)
        if self.entry is None:
            problems.append("the bench registry collects no item named %r in %r (it collects: %s)"
                            % (item.ITEM, item.MODULE, sorted(k for k in
                                                              registry.collect(ROOT)[0].keys())))
        else:
            if self.entry["command"].strip() != item.command_line():
                problems.append("the declaration of %r spells another command line than the one this item builds"
                                " (%r vs %r)" % (item.ITEM, self.entry["command"], item.command_line()))
            if not self.entry["where"].strip():
                problems.append("the declaration of %r points at no line of its module source" % item.ITEM)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T296] A: %r is collected (%s) with no declaration problem"
              % (item.ITEM, self.entry["where"]))

    def test_both_arms_carry_their_reading_cells(self):
        problems = []
        for arm in ARMS:
            problems += cell_problems(arm, self.readings, ARM_CELLS)
        for cell in IDENTITY_CELLS:
            value = self.payload.get(cell)
            #   0 是一个合法的帧号（世界就站在起始帧上），所以"缺"只有 None 与空串两种。
            if value is None or (isinstance(value, str) and not value.strip()):
                problems.append("this reading declares no %r: an item's identity is those four cells, each present"
                                " and non-empty" % cell)
        if self.entry is not None and self.payload.get("command") != self.entry["command"]:
            problems.append("the reading says it ran %r while its declaration spells %r"
                            % (self.payload.get("command"), self.entry["command"]))
        if not isinstance(self.readings.get("duration_ms"), int):
            problems.append("this item carries no duration_ms of its own (%r): a benchmark reading is at least one"
                            " real wall clock" % (self.readings.get("duration_ms"),))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T296] B: %r -> %s" % (ARMS, {arm: [cell for cell, _what in ARM_CELLS][:4] for arm in ARMS}))

    def test_the_per_model_rows_are_the_instances_and_the_totals_are_their_sum(self):
        problems = []
        for arm in ARMS:
            instances = self.readings.get(arm + ".instances")
            problems += row_problems(arm, self.readings, instances)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T296] C: %s"
              % " | ".join("%s: %d row(s) for %r instance(s), totals=%r"
                           % (arm, len(json.loads(self.readings[arm + ".model_usage"])),
                              self.readings.get(arm + ".instances"),
                              {total: cells_of(self.readings[arm + ".columns"]).get(total) for total in TOTALS})
                           for arm in ARMS))


class TheReadingCellsCanGoRedTest(unittest.TestCase):
    """反证只动读数副本，不注入产品。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = the_run()
        cls.readings = cls.payload.get("readings") or {}

    def doctored(self):
        return json.loads(json.dumps(self.readings))

    def test_a_missing_cell_is_red(self):
        readings = self.doctored()
        readings.pop(ARMS[0] + ".model_usage", None)
        problems = cell_problems(ARMS[0], readings, ARM_CELLS)
        self.assertTrue(problems, "a reading that lost its per-model rows is still judged as fine")
        self.assertIn(ARMS[0] + ".model_usage", " ".join(problems))
        print("[T296] D: %s" % problems[0][:160])

    def test_a_dropped_row_is_red(self):
        readings = self.doctored()
        rows = json.loads(readings[ARMS[1] + ".model_usage"])
        readings[ARMS[1] + ".model_usage"] = json.dumps(rows[:-1])
        problems = row_problems(ARMS[1], readings, readings.get(ARMS[1] + ".instances"))
        self.assertTrue(problems, "a reading that lost one model's row is still judged as fine")
        self.assertIn("one row per model", " ".join(problems))
        print("[T296] E: %s" % problems[0][:160])

    def test_a_total_that_is_not_the_sum_is_red(self):
        readings = self.doctored()
        readings[ARMS[0] + ".columns"] = (readings[ARMS[0] + ".columns"] or "").replace(
            "runtime_builds=", "runtime_builds=9", 1)
        problems = row_problems(ARMS[0], readings, readings.get(ARMS[0] + ".instances"))
        self.assertTrue(problems, "a total that is not the sum of the rows is still judged as fine")
        self.assertIn("runtime_builds", " ".join(problems))
        print("[T296] F: %s" % problems[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
