#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：求值一侧先长出自己那本账。

这一票只加读数：产品自报的那几格在哪里、值是什么，由它自己的 timeline_dump 报告（JSON）与它印的摘要行回答。
判据只读这两处，不打开 src/，不取钟，不把时长交给超时参数。

四族读数、各自的读者：

一、世界矩阵更新：每条 model_usage 行有这一跑它自己写的世界矩阵数，另一格是"物理写回之后那一趟"写的份额；
   两个合计格各自等于逐模型之和；两模型那一趟里不可能每一行都等于合计（那是把整批抄了 N 遍的写法）。一个没有
   刚体的模型（physics_bodies=0，物理世界在走）在一次 after-physics 趟里写 0 个世界矩阵：那一趟没有一根骨是
   脏的（它写的是脏子树；一份说那一趟每帧每根骨都写的读数会让这一条红，见 test_323）。
二、IK 半边：复制整份姿态的次数、新建采样器的次数。只带 model 约束的图：两格都是 0（先数 controller 来源的
   约束，一条都没有就直接返回；采样器那一格改前就已经是 0：这条路不为控制器读一次值）；带 controller 约束的图：
   整份姿态每求值一次复制一份（解算器要它），采样器一格是 0（这一半借求值器自己那一份，不为同一帧建第二份）。
三、内部 IK：构建层级次数、复制姿态次数。只带 model 约束的图上两格都是 0（这一半跳过它），带 controller
   约束的图上有解：层级按骨表建（这一条臂上只解一次，所以是 1），整份复制姿态 0 次（求解在一份草稿姿态上原位
   做，只为链上那几棵子树留一份初值与一份最好值）。这一族的读者是 test_353 与 test_354。
四、摘要行：这六格在 timeline dump 那一行里各印一次，数与报告里的数同数。

每一族都配一条"改答案里的值"的反证：把那一格改成另一个数，判词必须红并点名判什么 / 期望什么 / 实际拿到什么。

为什么它仍然绿（产品换一种同样正确的写法）：判的只有次数与它们之间的关系（逐模型之和等于合计、带 controller
约束的图上整份姿态复制数等于求值次数、整份复制一次都不发生），不判这些次数用什么结构得到；换一份缓存、换一份
容器，只要次数与关系还是这些，它就绿。

判不了什么

- 只到"次数"：不区分骨数规模，也不回答这些次数该不该有（那是 12/15/16 各自的判据）。
- "世界矩阵更新次数"只判次数：它读不出那几根骨是哪几根（脏子树的大小由 test_321 判）。
- 采样器那一格是"这一半自己新建了几个"，不是"采了几次样"：同一个采样器采样两次只算一格。采了几次样是另一格
  （ik_half_controller_samples，读者是 test_347）。
- 进程级的计数（内部 IK 那两格）在一趟 dump 里只属于这一趟；同一个进程里跑第二个入口时它们会接着涨，
  这一票没有把"逐趟归零"做出来。
- 图文本由判据按那份键表写出来（与 test_237 同一份），不由产品派生：这一票不判"派生出来的图长什么样"。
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

from door_support import door  # noqa: E402
from test_237_constraint_shape import controller_goal_constraint, graph_text  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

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


TMP = tmp_root.tmp_dir("t319-evaluation-readings")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

#   刚体为 0 的那一份（世界每拍往前走，而一根骨也不由物理写回）与物理真的写回骨的那一份。
STILL = "single-leg-ik"
PENDULUM = "single-joint-pendulum"
#   这个动作带着左足ＩＫ这个控制器的键（帧 15），于是"这一帧控制器有值"那一支真的走到解算。
STILL_MOTION = "ik-toggle-on-nocam.vmd"
CONTROLLER_FRAME = 15

#   $MMDM_* 注入：这一票只有一条（逐模型 FK 那一列冻成 0，由 test_320 判），这里把它们都清掉。
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE")

#   这一票新增的六格：报告 JSON 里的名字与摘要行里的名字是同一个。
WORLD_CELLS = ("world_matrix_updates", "after_physics_world_matrix_updates")
IK_CELLS = ("ik_half_pose_copies", "ik_half_sampler_builds", "internal_ik_hierarchy_builds",
            "internal_ik_pose_copies")
WHOLE_NUMBER = re.compile(r"(?P<name>[a-z_]+)=(?P<value>-?\d+)")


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


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=clean_environment())


def a_dump(tag, argv):
    report = work(tag + ".timeline.json")
    proc = run_cli("timeline_dump", *argv, "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the dump %r ended rc=%d, so the readings this module judges were never written:\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "report": report}


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def cells_of(line):
    return dict((match.group("name"), int(match.group("value"))) for match in WHOLE_NUMBER.finditer(line))


def rows_of(document, where):
    rows = document.get("model_usage")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no model_usage rows (it reads %r): the per-model cells this"
                             " ticket is about cannot be read at all" % (where, rows))
    return rows


def totals_of(document, where):
    totals = document.get("model_usage_totals")
    if not isinstance(totals, dict):
        raise AssertionError("%s: the report carries no model_usage_totals (it reads %r)" % (where, totals))
    return totals


def number(document, name, where):
    value = document.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: the report carries %r where this reading wants a whole number in %r"
                             % (where, value, name))
    return value


def row_number(row, name, where):
    value = row.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: a model_usage row carries %r where this reading wants a whole number in %r"
                             % (where, value, name))
    return value


def bones_of(document, where):
    """这一趟站过的那一帧的骨数：期望值来自产品自己的每一帧身份那一格（bones:）。"""
    for request in document.get("requests") or []:
        match = re.search(r"bones:(?P<bones>\d+)", request.get("frame_identity") or "")
        if match:
            return int(match.group("bones"))
    raise AssertionError("%s: no request carries a frame identity with a bone count (it reads %r)"
                         % (where, document.get("requests")))


def world_problems(document, where):
    """一：逐模型的世界矩阵格与两个合计格对得上；两模型那一趟里一行不会等于合计。"""
    problems = []
    rows = rows_of(document, where)
    totals = totals_of(document, where)
    for cell in WORLD_CELLS:
        summed = sum(row_number(row, cell, where) for row in rows)
        got = totals.get(cell)
        if got != summed:
            problems.append("%s: the batch %s=%r and the per-model rows sum to %d: the batch cell is the sum of the"
                            " rows, not a second count of the same thing" % (where, cell, got, summed))
    if len(rows) > 1:
        for cell in WORLD_CELLS:
            total = totals.get(cell)
            if total != 0 and all(row_number(row, cell, where) == total for row in rows):
                problems.append("%s: every model_usage row reports %s=%r, the batch total itself: rows that repeat"
                                " the batch cannot say which model wrote those world matrices"
                                % (where, cell, total))
    for index, row in enumerate(rows):
        whole = row_number(row, "world_matrix_updates", where)
        after_physics = row_number(row, "after_physics_world_matrix_updates", where)
        if after_physics > whole:
            problems.append("%s: model %d reports more world matrices in the trip after the physics write-back (%d)"
                            " than in the whole beat (%d): that half cannot be bigger than the whole"
                            % (where, index, after_physics, whole))
    return problems


def a_model_without_rigid_bodies_problems(document, where):
    """一：没有刚体的模型在一次 after-physics 趟里写 0 个世界矩阵 —— 那一趟没有一根骨是脏的。"""
    problems = []
    bodies = number(document, "physics_bodies", where)
    if bodies != 0:
        problems.append("%s: this reading says the world holds %d rigid body/bodies, and the arm this criterion"
                        " judges is a model with none: the world has to be there, and to hold nothing"
                        % (where, bodies))
    rows = rows_of(document, where)
    if len(rows) != 1:
        problems.append("%s: this arm is one model and the report carries %d row(s)" % (where, len(rows)))
    totals = totals_of(document, where)
    whole = totals.get("world_matrix_updates")
    after_physics = totals.get("after_physics_world_matrix_updates")
    if isinstance(whole, int) and whole <= 0:
        problems.append("%s: the whole beat wrote %r world matrix/matrices: this arm judges a beat that ran, and"
                        " the FK pass of this model writes its bones" % (where, whole))
    if isinstance(whole, int) and isinstance(after_physics, int) and after_physics > whole:
        problems.append("%s: the batch after_physics_world_matrix_updates=%d and the whole beat=%d: that half cannot"
                        " be bigger than the whole" % (where, after_physics, whole))
    bones = bones_of(document, where)
    for index, row in enumerate(rows):
        own_after = row_number(row, "after_physics_world_matrix_updates", where)
        if own_after != 0:
            problems.append("%s: model %d reports after_physics_world_matrix_updates=%d for a model of %d bone(s),"
                            " expected 0: no bone of this model was written back, so that trip has no dirty subtree"
                            " to walk" % (where, index, own_after, bones))
    return problems


def ik_problems(document, where, expect_controllers):
    """二、三：IK 半边的两格与内部 IK 的两格。"""
    problems = []
    pose_copies = number(document, "ik_half_pose_copies", where)
    samplers = number(document, "ik_half_sampler_builds", where)
    hierarchies = number(document, "internal_ik_hierarchy_builds", where)
    internal_copies = number(document, "internal_ik_pose_copies", where)
    evaluations = number(document, "evaluations", where)
    if evaluations < 1:
        problems.append("%s: this run evaluated %d frame(s): \"the IK half copied the whole pose once per"
                        " evaluation\" is judged over nothing" % (where, evaluations))
    if expect_controllers:
        if pose_copies != evaluations:
            problems.append("%s: the IK half copied the whole pose %d time(s) and this run evaluated %d frame(s),"
                            " expected one copy per evaluation: a graph with a controller-sourced constraint hands"
                            " that pose to the solver" % (where, pose_copies, evaluations))
        if samplers != 0:
            problems.append("%s: a graph with a controller-sourced constraint reports ik_half_sampler_builds=%d,"
                            " expected 0: this half samples the model through the sampler the evaluator already"
                            " samples it with" % (where, samplers))
        if hierarchies <= 0:
            problems.append("%s: a graph with a controller-sourced constraint reports"
                            " internal_ik_hierarchy_builds=0, expected more than 0: this frame's controller had a"
                            " value, so the solver ran" % where)
        if internal_copies != 0:
            problems.append("%s: the solver built %d hierarchy/hierarchies and copied the whole pose %d time(s),"
                            " expected 0: it solves on the draft pose it is handed and keeps only the chain's own"
                            " bones" % (where, hierarchies, internal_copies))
    else:
        if pose_copies != 0:
            problems.append("%s: the IK half copied the whole pose %d time(s) on a graph whose constraints all come"
                            " from the model, expected 0: it counts the controller-sourced constraints before it"
                            " copies anything" % (where, pose_copies))
        if samplers != 0:
            problems.append("%s: a graph whose constraints all come from the model reports"
                            " ik_half_sampler_builds=%d, expected 0: no controller is read on this path, so no"
                            " sampler is built" % (where, samplers))
        if hierarchies != 0 or internal_copies != 0:
            problems.append("%s: a graph whose constraints all come from the model reports"
                            " internal_ik_hierarchy_builds=%d and internal_ik_pose_copies=%d, expected 0 and 0:"
                            " this half solves controller-sourced constraints only, and none is here"
                            % (where, hierarchies, internal_copies))
    return problems


def summary_problems(stdout, document, where):
    """四：这六格在摘要行里各印一次，数与报告里的数同数。"""
    problems = []
    line = summary_line(stdout)
    if not line:
        return ["%s: the run printed no 'timeline dump: wrote' summary line at all:\n%s" % (where, stdout[-1200:])]
    cells = cells_of(line)
    wanted = {}
    totals = document.get("model_usage_totals") or {}
    for name in WORLD_CELLS:
        wanted[name] = totals.get(name)
    for name in IK_CELLS:
        wanted[name] = document.get(name)
    for name, value in sorted(wanted.items()):
        if name not in cells:
            problems.append("%s: the summary line carries no %r cell (it reads %r)" % (where, name, line[-500:]))
        elif cells[name] != value:
            problems.append("%s: the summary line says %s=%d and the report says %r: the two faces of one reading"
                            " disagree" % (where, name, cells[name], value))
    return problems


def a_controller_graph():
    """带 controller 约束的图：由判据按图文本的键表写出来（期望值来自那张表，不来自被测实现）。"""
    text = graph_text([controller_goal_constraint()])
    path = work("controller.ikgraph")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def a_model_graph():
    """只带 model 约束的图：产品自己从这份模型派生出来的那一张。"""
    path = work("model.ikgraph")
    proc = run_cli("ik_graph_from_model", "--model", os.path.join(FIXTURES, STILL + ".pmx"), "--bindings", path)
    if proc.returncode != 0:
        raise AssertionError("the graph this arm needs cannot be derived:\n%s\n%s" % (proc.stdout, proc.stderr))
    return path


def two_model_project():
    """两模型工程：一份没有刚体、一份物理真的写回骨。两次 add_model 之后由产品自己存盘。"""
    port = PortOnAHostWithNoWindow("t319-two-models")
    saved = work("two-models.project.json")

    def ask(operator, **params):
        answer = run_operator(port, operator, params)
        if not answer.get("ok"):
            raise AssertionError("the windowless session refused %s %r: %r"
                                 % (operator, params, answer.get("text")))
        return answer

    try:
        for name, params in door(os.path.join(FIXTURES, STILL + ".pmx"),
                                 os.path.join(FIXTURES, STILL + ".vmd")):
            ask(name, **params)
        ask("add_model", path=os.path.join(FIXTURES, PENDULUM + ".pmx"))
        ask("open_motion", path=os.path.join(FIXTURES, PENDULUM + ".vmd"))
        ask("save_project", path=saved)
    finally:
        port.close()
    return saved


def model_count(path):
    """这份工程里有几段模型：产品自己写下的字节回答。"""
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    models = (document.get("scene") or {}).get("models") or []
    return len(models)


_RUNS = {}


def a_run(tag):
    if tag in _RUNS:
        return _RUNS[tag]
    if tag == "still":
        run = a_dump("still", ("--model", os.path.join(FIXTURES, STILL + ".pmx"),
                               "--motion", os.path.join(FIXTURES, STILL + ".vmd"),
                               "--profile", "stable", "--no-frame-cache", "--scrub", "0"))
    elif tag == "model-graph":
        run = a_dump("model-graph", ("--model", os.path.join(FIXTURES, STILL + ".pmx"),
                                     "--motion", os.path.join(FIXTURES, STILL + ".vmd"),
                                     "--profile", "none", "--no-frame-cache", "--ik-graph", a_model_graph(),
                                     "--scrub", "0,1"))
    elif tag == "controller-graph":
        run = a_dump("controller-graph", ("--model", os.path.join(FIXTURES, STILL + ".pmx"),
                                          "--motion", os.path.join(FIXTURES, STILL_MOTION),
                                          "--profile", "none", "--no-frame-cache",
                                          "--ik-graph", a_controller_graph(),
                                          "--scrub", "0,%d" % CONTROLLER_FRAME))
    elif tag == "two-models":
        project = two_model_project()
        run = a_dump("two-models", ("--project-load", project, "--scrub", "0"))
        run["models"] = model_count(project)
    else:
        raise AssertionError("no such arm: %r" % (tag,))
    _RUNS[tag] = run
    return run


class TheEvaluationReadingsLandTest(unittest.TestCase):

    def test_a_model_without_rigid_bodies_still_writes_world_matrices_in_that_trip(self):
        run = a_run("still")
        problems = a_model_without_rigid_bodies_problems(run["document"], "the model without rigid bodies")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        totals = run["document"].get("model_usage_totals", {})
        print("[T319] A: bodies=%r world=%r after_physics=%r for one model (%d bone(s))"
              % (run["document"].get("physics_bodies"), totals.get("world_matrix_updates"),
                 totals.get("after_physics_world_matrix_updates"),
                 bones_of(run["document"], "the model without rigid bodies")))

    def test_the_per_model_world_cells_are_the_models_own_share(self):
        run = a_run("two-models")
        problems = world_problems(run["document"], "the two-model run")
        rows = rows_of(run["document"], "the two-model run")
        if len(rows) != run["models"]:
            problems.append("the two-model run carries %d model_usage row(s) and the project holds %d model(s)"
                            % (len(rows), run["models"]))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T319] B: %d model(s) -> %r"
              % (len(rows), [(row.get("world_matrix_updates"), row.get("after_physics_world_matrix_updates"))
                             for row in rows]))

    def test_the_ik_half_reads_its_pose_copies_and_its_samplers(self):
        run = a_run("model-graph")
        problems = ik_problems(run["document"], "the model-only graph", expect_controllers=False)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T319] C: model-only graph: pose_copies=%r evaluations=%r samplers=%r hierarchies=%r internal=%r"
              % (run["document"].get("ik_half_pose_copies"), run["document"].get("evaluations"),
                 run["document"].get("ik_half_sampler_builds"),
                 run["document"].get("internal_ik_hierarchy_builds"),
                 run["document"].get("internal_ik_pose_copies")))

    def test_the_internal_solver_reads_its_hierarchies_and_its_pose_copies(self):
        run = a_run("controller-graph")
        problems = ik_problems(run["document"], "the controller graph", expect_controllers=True)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T319] D: controller graph: pose_copies=%r samplers=%r hierarchies=%r internal=%r"
              % (run["document"].get("ik_half_pose_copies"),
                 run["document"].get("ik_half_sampler_builds"),
                 run["document"].get("internal_ik_hierarchy_builds"),
                 run["document"].get("internal_ik_pose_copies")))

    def test_the_summary_line_carries_the_same_cells(self):
        for tag in ("still", "model-graph", "controller-graph", "two-models"):
            with self.subTest(arm=tag):
                run = a_run(tag)
                problems = summary_problems(run["stdout"], run["document"], "the arm %r" % tag)
                self.assertEqual(problems, [], "\n".join(problems))
        cells = cells_of(summary_line(a_run("controller-graph")["stdout"]))
        print("[T319] E: %r" % dict((name, cells.get(name)) for name in WORLD_CELLS + IK_CELLS))


class TheReadingsCanGoRedTest(unittest.TestCase):
    """反证：把答案里的那一格改成另一个数，判词必须红并点名判什么 / 期望什么 / 实际拿到什么。"""

    def test_a_reading_whose_after_physics_cell_is_not_zero_is_red(self):
        document = json.loads(json.dumps(a_run("still")["document"]))
        bones = bones_of(document, "a doctored reading")
        document["model_usage_totals"]["after_physics_world_matrix_updates"] = bones
        document["model_usage"][0]["after_physics_world_matrix_updates"] = bones
        red = a_model_without_rigid_bodies_problems(document, "a doctored reading")
        self.assertTrue(red, "a reading that says the trip after the physics write-back wrote one world matrix per"
                             " bone of a model nothing was written back on is still judged as fine")
        self.assertIn("after_physics_world_matrix_updates=%d" % bones, " ".join(red))
        self.assertIn("expected 0", " ".join(red))
        print("[T319] F: %s" % red[0][:180])

    def test_a_reading_that_repeats_the_batch_in_every_row_is_red(self):
        document = json.loads(json.dumps(a_run("two-models")["document"]))
        totals = document["model_usage_totals"]
        for row in document["model_usage"]:
            row["world_matrix_updates"] = totals["world_matrix_updates"]
        red = world_problems(document, "a doctored reading")
        self.assertTrue(red, "a reading whose rows repeat the batch total is still judged as fine")
        self.assertIn("cannot say which model wrote those world matrices", " ".join(red))
        print("[T319] G: %s" % red[0][:180])

    def test_a_reading_whose_ik_cells_do_not_agree_are_red(self):
        document = json.loads(json.dumps(a_run("controller-graph")["document"]))
        document["internal_ik_pose_copies"] = 2 * document["internal_ik_hierarchy_builds"]
        red = ik_problems(document, "a doctored reading", expect_controllers=True)
        self.assertTrue(red, "a reading whose solver copies the whole pose twice per solve is still judged as fine")
        self.assertIn("expected 0", " ".join(red))
        print("[T319] H: %s" % red[0][:180])

    def test_a_summary_line_that_disagrees_with_the_report_is_red(self):
        run = a_run("still")
        line = re.sub(r"ik_half_pose_copies=-?\d+", "ik_half_pose_copies=999", summary_line(run["stdout"]), count=1)
        red = summary_problems(line, run["document"], "a doctored summary")
        self.assertTrue(red, "a summary line that disagrees with the report is still judged as fine")
        self.assertIn("ik_half_pose_copies", " ".join(red))
        print("[T319] I: %s" % red[0][:180])


if __name__ == "__main__":
    unittest.main(verbosity=2)
