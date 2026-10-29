#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01 的第一件账：运行态与采样器的重建次数按模型各一格。

一份两模型的工程（产品自己存下来的那一份，只多复制一段并把身份改成 #2）走一趟产品自己的 timeline_dump：
报告 JSON 里有逐模型那一段，摘要行在既有的列后面多了那几列。判的只有产品自报的读数与它写下的字节。

五条判据：

一、逐模型各一行：工程里有几份模型，model_usage 就有几行，行号就是场景里的下标；每一行都有运行态重建次数、
   采样器重建次数与蒙皮次数三格。
二、关掉帧缓存与物理（工程文件自己写着 frame_cache=false、profile=none）、姿态一路换帧：每一份模型的运行态各建
   1 次、采样器各绑 1 次（一次开会话就是每份模型各一次，见 test_265 那一臂），蒙皮 0 次（这一趟一个字节也不蒙）。
   两模型那一趟的逐模型合计是 2 —— 这个数就是今天的整批数（SkeletonEvaluator 的整批访问器）。
三、合计等于逐模型之和：model_usage_totals 的三格各自等于 rows 的和；摘要行里的合计格与逐模型格同数。
四、摘要行加列不改形状：既有那几列（model=/motion=/frames/fps=/requests=/evaluations=/cache_hits=/
   cache_misses=/rewinds=/frame_cache=/edit_unchanged=/edit_records=）一字不动、次序不变，新列只加在末尾；
   每一帧的 frame_identity 仍是那七格（frame/start/preview/open/edit/bones/vertices），一格不多。
五、反证两臂：
   a) 产品级注入 $MMDM_MODEL_COUNTS_FROM_THE_BATCH=1：每一行改报整批的数（模型 0 那一格从 1 涨成 2），
      第二条与第三条必红并点名模型 0；同一份判据在不注入时是绿的，所以红的不是判据本身。
   b) 把一份好读数里的模型 0 那一格改大（改答案里的值）：第二条必红，红里点名模型 0。

期望值从哪来：模型有几份由工程文件自己那几段回答（test_248 的 model_segments 读的就是产品写下的字节），
"一次开会话每份模型各建一次"由产品自报的整批数回答，不是本模块自己算的。

判不了什么

- 不判这些重建是不是必须的：这一票先有账，缓存与失效一个字节都没改（改一份模型的键会不会连坐另一份，
  是 03/04 那两张票的读数）。
- 不判墙钟：这一族只数次数。
- 逐模型那一段不含顶点数/容器数：那两格仍是整批的（skinned_vertices / skin_containers），这一票没有把它们
  拆到模型上。
- 采样器指纹的比较本身没有一格读数：判的是"绑了几次"，不判那次比较花了多少。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t287-per-model-rebuild-counts")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
SECOND_IDENTITY = 2
SHIFT = "2.5"
#   注入：每一行改报整批的数（反证那一臂用它把"逐模型"换回"整批一个号"）。
BATCH_INJECTION = "MMDM_MODEL_COUNTS_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", BATCH_INJECTION)

#   摘要行里既有那几列，一字不改、次序不变（票面：加列不改形状）。
EXISTING_COLUMNS = ("model=", "motion=", "frames ", "fps=", "requests=", "evaluations=", "cache_hits=",
                    "cache_misses=", "rewinds=", "frame_cache=", "edit_unchanged=", "edit_records=")
#   每一帧身份的那七格，次序固定（它不许多格）。
IDENTITY_CELLS = ("frame:", "start:", "preview:", "open:", "edit:", "bones:", "vertices:")
FRAME_IDENTITY = re.compile(r"identity=(?P<identity>frame:\S+)")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, env_extra=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(env_extra or {})
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def one_model_project():
    """产品自己存一份一模型工程（帧缓存与物理都关着），两模型那一份从它的字节里长出来。"""
    project = work("one-model.project.json")
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--profile", "none",
                   "--no-frame-cache", "--scrub", "0", "--output", work("one-model.timeline.json"),
                   "--project-save", project)
    if proc.returncode != 0 or not os.path.isfile(project):
        raise AssertionError("the two-model setup needs a project and the product would not write one:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    return project


def two_model_project():
    """同一份工程里放两份同样的模型：reference 一个字不改，只把它们沿 x 挪开、给第二份一个自己的身份。"""
    one = one_model_project()
    with open(one, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(one)
    if len(segments) != 1:
        raise AssertionError("the setup project holds %d model object(s), not 1" % len(segments))
    segment = segments[0]
    shifted = segment.replace('"translation": [0, 0, 0]', '"translation": [%s, 0, 0]' % SHIFT, 1)
    if shifted == segment:
        raise AssertionError("the copied model segment did not move: the two instances would sit on top of each"
                             " other and the arm could not tell them apart")
    renamed = with_another_identity(shifted, SECOND_IDENTITY)
    if renamed == shifted:
        raise AssertionError("the copied model segment carries no identity to change: two instances sharing one"
                             " number are not two instances (the load refuses them by name)")
    target = work("two-models.project.json")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + renamed + text[end:])
    return target


_RUNS = {}


def a_run(injection=False, frames=("0", "1", "0")):
    """两模型那一趟：同一份工程、同一条 scrub 串，读的是产品自己写下的报告与它印的摘要行。"""
    key = (injection, frames)
    if key in _RUNS:
        return _RUNS[key]
    project = two_model_project()
    report = work("two-models%s.timeline.json" % ("-injected" if injection else ""))
    env = {BATCH_INJECTION: "1"} if injection else {}
    proc = run_cli("timeline_dump", "--project-load", project, "--scrub", ",".join(frames),
                   "--output", report, env_extra=env)
    if proc.returncode != 0:
        raise AssertionError("the dump of the two-model project ended rc=%d, so the counts this module judges were"
                             " never written:\n%s\n%s" % (proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        reading = json.load(handle)
    _RUNS[key] = {"document": reading, "stdout": proc.stdout, "project": project,
                  "instances": len(model_segments(project))}
    return _RUNS[key]


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def rows_of(document, where):
    rows = document.get("model_usage")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no model_usage rows (it reads %r): the per-model counts this"
                             " ticket is about cannot be read at all" % (where, rows))
    return rows


def cells_of(row, where):
    wanted = ("index", "runtime_builds", "sampler_builds", "skins")
    missing = [name for name in wanted if not isinstance(row.get(name), int) or isinstance(row.get(name), bool)]
    if missing:
        raise AssertionError("%s: a model_usage row carries no whole number in %r (it reads %r)"
                             % (where, missing, row))
    return row


def per_model_problems(document, instances, where):
    """一、二：每份模型各一行、各一格；关掉帧缓存与物理时每份各建 1 次、绑 1 次、蒙 0 次。"""
    problems = []
    rows = rows_of(document, where)
    if len(rows) != instances:
        problems.append("%s: the report carries %d model_usage row(s) and the project holds %d model(s): every"
                        " model answers with its own row, and a row is not a shared cell" % (where, len(rows),
                                                                                              instances))
    for index, row in enumerate(rows):
        cells = cells_of(row, where)
        if cells["index"] != index:
            problems.append("%s: model_usage[%d] says index=%d: the rows are the scene's own order"
                            % (where, index, cells["index"]))
        if cells["runtime_builds"] != 1:
            problems.append("%s: model %d reports runtime_builds=%d, expected 1: one session opened once builds"
                            " each model's state once, and a re-evaluation that keeps it builds none"
                            % (where, index, cells["runtime_builds"]))
        if cells["sampler_builds"] != 1:
            problems.append("%s: model %d reports sampler_builds=%d, expected 1: the sampler of each model is"
                            " bound once per session, not once per frame" % (where, index, cells["sampler_builds"]))
        if cells["skins"] != 0:
            problems.append("%s: model %d reports skins=%d, expected 0: this run assembles nothing, so the skin"
                            " path never runs" % (where, index, cells["skins"]))
    return problems


def total_problems(document, where):
    """三：合计等于逐模型之和（整批那两格就是这几行加起来的那一个数）。"""
    problems = []
    rows = rows_of(document, where)
    totals = document.get("model_usage_totals")
    if not isinstance(totals, dict):
        problems.append("%s: the report carries no model_usage_totals (it reads %r): the batch count has to be"
                        " read beside the per-model rows" % (where, totals))
        return problems
    for cell in ("runtime_builds", "sampler_builds", "skins"):
        summed = sum(cells_of(row, where)[cell] for row in rows)
        got = totals.get(cell)
        if got != summed:
            problems.append("%s: the batch %s=%r and the per-model rows sum to %d: the batch number is the sum of"
                            " the rows, not a second count that can disagree with them"
                            % (where, cell, got, summed))
    return problems


def summary_problems(stdout, document, where):
    """四：摘要行加列不改形状；每一帧身份不多格；新列的数与报告里的数同数。"""
    problems = []
    line = summary_line(stdout)
    if not line:
        return ["%s: the run printed no 'timeline dump: wrote' summary line at all:\n%s" % (where, stdout[-1200:])]
    positions = []
    for column in EXISTING_COLUMNS:
        at = line.find(column)
        if at < 0:
            problems.append("%s: the summary line lost the column %r (adding columns must not change the shape)"
                            % (where, column))
        positions.append(at)
    ordered = [at for at in positions if at >= 0]
    if ordered != sorted(ordered):
        problems.append("%s: the existing columns moved: their positions on the line are %r, expected the"
                        " order %r" % (where, ordered, sorted(ordered)))
    rows = rows_of(document, where)
    wanted = ("models=%d" % len(rows),
              "runtime_builds=%d" % document.get("model_usage_totals", {}).get("runtime_builds", -1),
              "runtime_builds_per_model=" + ",".join(str(row["runtime_builds"]) for row in rows))
    for cell in wanted:
        if cell not in line:
            problems.append("%s: the summary line carries no %r cell (it reads %r)" % (where, cell, line[-400:]))
    if "skins=" not in line or "skins_per_model=" not in line:
        problems.append("%s: the summary line carries no per-model skins cell (it reads %r)" % (where, line[-400:]))
    for identity in FRAME_IDENTITY.findall(summary_line(stdout)):
        names = tuple(cell.split(":")[0] + ":" for cell in identity.split("/"))
        if names != IDENTITY_CELLS:
            problems.append("%s: a frame identity carries the cells %r, expected %r: the identity string is not"
                            " allowed to grow a cell" % (where, names, IDENTITY_CELLS))
    return problems


class ThePerModelRebuildCountsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = a_run()
        cls.instances = cls.reading["instances"]

    def test_every_model_answers_with_its_own_row(self):
        """一、二：关掉帧缓存与物理时每份模型各建一次运行态、各绑一次采样器、蒙 0 次。"""
        problems = per_model_problems(self.reading["document"], self.instances, "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(self.reading["stdout"]))
        print("[T287] A: %d model(s) -> %r"
              % (self.instances, [(row["index"], row["runtime_builds"], row["sampler_builds"], row["skins"])
                                  for row in self.reading["document"]["model_usage"]]))

    def test_the_batch_number_is_the_sum_of_the_rows(self):
        """三：合计等于逐模型之和，而合计就是今天的整批数（每份模型各一次）。"""
        problems = total_problems(self.reading["document"], "the two-model run")
        totals = self.reading["document"]["model_usage_totals"]
        if totals.get("runtime_builds") != self.instances:
            problems.append("the two-model run reports runtime_builds=%r for %d model(s): one session builds"
                            " each model's state once, so the batch number is the number of models"
                            % (totals.get("runtime_builds"), self.instances))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(self.reading["stdout"]))
        print("[T287] B: totals=%r for %d model(s)" % (totals, self.instances))

    def test_the_summary_line_gains_columns_and_keeps_its_shape(self):
        """四：既有列不动、次序不变；新列在末尾；每一帧身份仍是那七格。"""
        problems = summary_problems(self.reading["stdout"], self.reading["document"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T287] C: %s" % summary_line(self.reading["stdout"])[-260:])


class TheCountsCanGoRedTest(unittest.TestCase):
    """五：反证两臂 —— 整批一个号那种写法（产品级注入）与改过一份读数。"""

    @classmethod
    def setUpClass(cls):
        cls.good = a_run()
        cls.injected = a_run(injection=True)
        cls.instances = cls.good["instances"]

    def test_the_injection_that_reports_the_batch_count_is_red(self):
        problems = []
        injected = self.injected["document"]
        rows = rows_of(injected, "the injected run")
        if len(rows) != self.instances:
            problems.append("the injected run does not even keep one row per model (%d rows, %d models)"
                            % (len(rows), self.instances))
        total = injected.get("model_usage_totals", {}).get("runtime_builds")
        first = rows[0]["runtime_builds"] if rows else None
        if first != total:
            problems.append("the injection is on ($%s=1) and model 0 still reports its own count (%r, the batch"
                            " total is %r): this arm would pass while the injection is not actually in effect"
                            % (BATCH_INJECTION, first, total))
        self.assertEqual(problems, [], "\n".join(problems))

        #   同一份判据：不注入时它是绿的，注入了必须红并点名模型 0。
        self.assertEqual(per_model_problems(self.good["document"], self.instances, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = per_model_problems(injected, self.instances, "the injected run")
        self.assertTrue(red, "one count for the whole batch still passes as one per model: the per-model ledger"
                             " is judged by nothing")
        self.assertIn("model 0", " ".join(red))
        self.assertEqual(total_problems(injected, "the injected run") != [], True,
                         "the batch number and the sum of the rows disagree under the injection and no judgement"
                         " says so")
        print("[T287] D: injected rows %r vs the batch %r -> %s"
              % ([row["runtime_builds"] for row in rows], total, red[0][:160]))

    def test_a_doctored_reading_of_one_model_is_red(self):
        document = json.loads(json.dumps(self.good["document"]))
        document["model_usage"][0]["runtime_builds"] = 2
        red = per_model_problems(document, self.instances, "a doctored reading")
        self.assertTrue(red, "a reading that says model 0 was rebuilt twice is still judged as fine")
        self.assertIn("model 0", " ".join(red))
        print("[T287] E: %s" % red[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
