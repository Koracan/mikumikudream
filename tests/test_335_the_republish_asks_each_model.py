#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13：节拍之后那一趟 republish 逐个模型问"要不要重跑 FK"。

读数来自既有那支库层逐拍器械 build/beat_keeps_its_state_test.exe（行形在 docs/agents/instrument-self-report.md）：
它驱动产品自己的会话，同一份会话走四段"这一拍"，每个测点自报一行，行里带着 fk（整批那一格）与
fk_per_model（逐模型那一列，逗号分隔、一份模型一个数）。

工程是产品自己造出来的：single-joint-pendulum.pmx（4 根骨、2 个刚体）当作第 1 份，
append-keys.pmx（5 根骨、0 个刚体）当作第 2 份，两次 add_model 之后自己存盘。刚体只挂在第 1 份的骨上，
所以每一拍只有第 1 份被物理写回，第 2 份一根骨也不被写回——它就是这一票说的"静态那一份"。

判什么
------
一、静态那一份：一次拖动配上播放的每一拍之后，它的逐模型 FK 次数一格也不涨。
二、被碰到的那一份：同一段里每一拍涨一次（同一份读数里同一列，所以"不涨"不是"永远不涨"）。
三、同一列在换帧那一支上照样涨：一帧没算过的时候每一份模型都要跑这一趟，于是第 1 条不是因为这一列对第 2 份
   是死的。
四、每一行的逐模型列之和逐位等于同一行的 fk 那一格。
五、那一趟本身每一拍都照跑（写回与写回之后那一趟各涨一次）：省掉的是 FK 那一趟，不是整条节拍。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一、二、三只判"哪个模型跑了这一趟、跑了几次"，不判它存在哪儿、以什么次序问、用标记还是用身份答；
四判的是一条关系（整批那一格就是这几行的和），不是某一格的名字或位置。换一份并行调度、把这一列收进另一个
结构、或者换一种同样正确的"这一份要不要跑"的答法，它都绿。

判不了什么
----------
- 不判省下了多少时间：这一条一格墙钟也没有，省下的时间只进 bench。
- 不判"被碰到"的三种牵连各自的分量：这一段里第 1 份同时被物理与候选姿态碰到，读数分不开它们。
- 不判两份模型同骨数的场景：这里的第 2 份是另一份资产（5 根骨对 4 根骨），但"两份同名同骨数"仍由
  test_320 那一臂看着。
- 不判线程数：并行开关关掉与打开在这一条上是同一份读数。
"""
import json
import os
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
from control_port_support import run_code  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t335-republish-asks-each-model")
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "beat_keeps_its_state_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is beat_keeps_its_state_test, declared in"
             " src/session/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#   第 1 份带刚体（每一拍都被物理写回），第 2 份一个刚体也没有（静态那一份）。
TOUCHED = "single-joint-pendulum"
STILL = "append-keys"
STEPS = 3

#: 这一批的注入：它们不许替这一跑做决定。
INJECTIONS = ("MMDM_MODEL_THREADS",)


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


def two_model_project(root_name="t335-two-models"):
    """两模型工程：一份带刚体、一份没有，产品自己两次 add_model 之后自己存盘。"""
    port = PortOnAHostWithNoWindow(root_name)
    saved = work("two-models.project.json")
    model = os.path.join(FIXTURES, "%s.pmx" % TOUCHED)
    motion = os.path.join(FIXTURES, "%s.vmd" % TOUCHED)

    def ask(operator, **params):
        answer = run_operator(port, operator, params)
        if not answer.get("ok"):
            raise AssertionError("the windowless session refused %s %r: %r"
                                 % (operator, params, answer.get("text")))
        return answer

    try:
        for name, params in door(model, motion):
            ask(name, **params)
        ask("add_model", path=os.path.join(FIXTURES, "%s.pmx" % STILL))
        ask("open_motion", path=os.path.join(FIXTURES, "%s.vmd" % STILL))
        ask("save_project", path=saved)
    finally:
        port.close()
    return saved


def models_of(path):
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    return len((document.get("scene") or {}).get("models") or [])


def column_of(row, where):
    text = row.get("fk_per_model")
    if not isinstance(text, str) or not text.strip():
        raise AssertionError("%s: the point %r carries no fk_per_model column (it reads %r): the per-model FK"
                             " count this criterion is about cannot be read at all"
                             % (where, row.get("name"), text))
    values = []
    for piece in text.split(","):
        if not piece.strip().lstrip("-").isdigit():
            raise AssertionError("%s: the point %r carries %r in its fk_per_model column, which is not a list of"
                                 " whole numbers" % (where, row.get("name"), piece))
        values.append(int(piece))
    return values


def point(rows, name, where):
    for row in rows:
        if row["name"] == name:
            return row
    raise AssertionError("%s: the reading carries no %r point, so there is nothing to judge (it reads %r)"
                         % (where, name, [row["name"] for row in rows]))


def sum_problems(rows, models, where):
    """四：每一行的逐模型列之和逐位等于同一行的 fk 那一格。"""
    problems = []
    for row in rows:
        values = column_of(row, where)
        if len(values) != models:
            problems.append("%s: at %r the per-model FK column %r carries %d number(s) and the project holds %d"
                            " model(s): one column entry per model, in scene order"
                            % (where, row["name"], values, len(values), models))
            continue
        if sum(values) != row["fk"]:
            problems.append("%s: at %r the per-model FK column %r sums to %d and the batch fk cell reads %r: the"
                            " batch cell is the sum of the models' own passes, not a second count that can disagree"
                            " with them" % (where, row["name"], values, sum(values), row["fk"]))
    return problems


def still_model_problems(rows, models, where):
    """一 + 二 + 五：静态那一份不涨、被碰到的那一份每拍涨一次、那一趟每一拍照跑。"""
    problems = []
    if models != 2:
        return ["%s: the project holds %d model(s) and this criterion is about two" % (where, models)]
    opened = point(rows, "held/opened", where)
    base = column_of(opened, where)
    if base[1] <= 0:
        problems.append("%s: at held/opened the model without rigid bodies reads %d FK pass(es) and this criterion"
                        " asks whether that number grows: a column that is 0 everywhere cannot say" % (where, base[1]))
    beats = 0
    for beat in range(1, STEPS + 1):
        name = "held/beat-%d" % beat
        row = point(rows, name, where)
        beats += 1
        values = column_of(row, where)
        wanted = [base[0] + beat, base[1]]
        if values[1] != base[1]:
            problems.append("%s: after %d beat(s) the model without rigid bodies (scene index 1) reads %d FK"
                            " pass(es) and the opened point reads %d: no write-back, no candidate pose and no IK"
                            " touched it, so that trip has nothing to compute for it (expected %d)"
                            % (where, beat, values[1], base[1], base[1]))
        if values[0] != base[0] + beat:
            problems.append("%s: after %d beat(s) the model with the rigid bodies (scene index 0) reads %d FK"
                            " pass(es) and the opened point reads %d: the physics wrote it back on every one of"
                            " those beats, so that trip runs it once per beat (expected %d)"
                            % (where, beat, values[0], base[0], base[0] + beat))
        if row["after_physics"] != opened["after_physics"] + beat:
            problems.append("%s: after %d beat(s) the trip after the physics write-back ran %d time(s) and the"
                            " opened point reads %d: what this beat dropped is the FK pass, not the trip"
                            % (where, beat, row["after_physics"], opened["after_physics"]))
        if values != wanted:
            problems.append("%s: at %r the per-model FK column reads %r, expected %r"
                            % (where, name, values, wanted))
    if beats < 2:
        problems.append("%s: only %d beat(s) were walked: \"a static model does not pay a beat\" is judged over"
                        " nothing" % (where, beats))
    return problems


def the_column_is_alive_problems(rows, where):
    """三：换帧那一支上同一列照样涨（静态那一份的列不是死的）。"""
    problems = []
    opened = point(rows, "walk/opened", where)
    base = column_of(opened, where)
    walked = 0
    for frame in range(1, STEPS + 1):
        name = "walk/frame-%d" % frame
        row = point(rows, name, where)
        walked += 1
        values = column_of(row, where)
        if values[1] != base[1] + frame:
            problems.append("%s: after %d frame(s) the model without rigid bodies reads %d FK pass(es) and the"
                            " opened point reads %d: a frame nothing has computed yet is computed for every model,"
                            " so this column does move for it (expected %d)"
                            % (where, frame, values[1], base[1], base[1] + frame))
    if walked < 2:
        problems.append("%s: only %d frame(s) were walked: \"the column is alive for that model\" is judged over"
                        " nothing" % (where, walked))
    return problems


_RUNS = {}


def a_run(name):
    if name in _RUNS:
        return _RUNS[name]
    project = two_model_project()
    reading = instrument.read(UNIT, cwd=ROOT, args=("--project", project, "--frame", "0", "--steps", str(STEPS)),
                              env=clean_environment(), hint=UNIT_HINT)
    if reading.returncode != 0:
        raise AssertionError("the instrument ended rc=%d, so this run has no reading to judge:\n%s\n%s"
                             % (reading.returncode, reading.text[-3000:], reading.stderr[-3000:]))
    run = {"rows": reading.keeps(), "models": models_of(project), "stderr": reading.stderr}
    _RUNS[name] = run
    return run


class TheRepublishAsksEachModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.good = a_run("good")

    def test_the_model_nothing_touched_does_not_pay_the_beat(self):
        problems = still_model_problems(self.good["rows"], self.good["models"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        opened = point(self.good["rows"], "held/opened", "the two-model run")
        last = point(self.good["rows"], "held/beat-%d" % STEPS, "the two-model run")
        print("[T335] A: opened %r -> held/beat-%d %r (model 0 = %s with the rigid bodies, model 1 = %s without)"
              % (column_of(opened, "the two-model run"), STEPS, column_of(last, "the two-model run"), TOUCHED, STILL))

    def test_the_column_sums_to_the_batch_cell_on_every_point(self):
        problems = sum_problems(self.good["rows"], self.good["models"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T335] B: %d point(s), every per-model column sums to its own fk cell"
              % len(self.good["rows"]))

    def test_the_column_still_moves_when_the_frame_moves(self):
        problems = the_column_is_alive_problems(self.good["rows"], "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        opened = point(self.good["rows"], "walk/opened", "the two-model run")
        last = point(self.good["rows"], "walk/frame-%d" % STEPS, "the two-model run")
        print("[T335] C: walk/opened %r -> walk/frame-%d %r"
              % (column_of(opened, "the two-model run"), STEPS, column_of(last, "the two-model run")))

    def test_a_reading_where_the_static_model_paid_the_beat_is_red(self):
        broken = []
        for row in self.good["rows"]:
            copy = dict(row)
            if copy["name"] == "held/beat-%d" % STEPS:
                values = column_of(copy, "the doctored reading")
                values[1] += 1
                copy["fk_per_model"] = ",".join(str(value) for value in values)
                copy["fk"] = sum(values)
            broken.append(copy)
        problems = still_model_problems(broken, self.good["models"], "the doctored reading")
        self.assertTrue(problems, "a reading where the model nothing touched ran the FK pass on every beat is"
                                  " still judged as fine => this criterion spins on nothing")
        self.assertIn("no write-back, no candidate pose and no IK touched it", " ".join(problems))
        print("[T335] D: a doctored reading -> %s" % " ".join(problems)[:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
