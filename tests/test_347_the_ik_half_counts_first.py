#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 15：IK 半边先数约束再动手。

这一票只读产品自报的读数（timeline dump 的报告 JSON 与它印的摘要行）与盘上产物（产品自己派生出来的那张图）。
不读 src/ 下的文本，不取钟，不睡，不把时长交给超时参数。

判什么：

一、只带 model 约束的图（产品自己从 single-leg-ik 派生出来的那一张）：这一半复制整份姿态 0 次（改前是每次
   求值一份，也就是 2 次），新建采样器 0 次（改前就已经是 0：这条路不为控制器读一次值——这一格是起点，不是
   本票的成果），采样控制器 0 次。前提：这份图确实装着约束（> 0），且每一行 source 都是 model。
二、带 controller 约束的图（一条约束，目标与极向量点的是同一个骨型控制器）：这一半采到的控制器值不超过这一趟
   求值的帧数，也就是"每个控制器每帧至多采一次"（改前是每帧三次：目标读两遍、极向量再一遍），并且确实采到了
   （> 0）；新建采样器 0 次（这一半借求值器自己那一份，改前每帧三次），整份姿态仍复制了（解算器要它，> 0）。
三、摘要行把那几格印出来，数与报告里的同数（一格读数两张脸不许互相矛盾）。
四、反证一（产品级注入 $MMDM_IK_HALF_ALWAYS_COPIES=1：把早退去掉）：第一条必红，点名判什么 / 期望什么 /
   实际拿到什么；同一条注入臂的每一帧 pose_sha256、每一格 model_usage、其余 IK 格与不注入那一臂逐位相同——
   注入只多付一次整份姿态的复制，不改任何一个字节的答案。
五、反证二（改答案里的值）：把采样次数改成两倍求值次数，第二条必红。

期望值从哪来：帧数来自产品自己的 evaluations（这一趟站过几帧），采样次数来自这一半自己的读数，图里有多少条
约束、每条来自哪里来自产品自己写下的那份图文本。期望值没有一处来自被测实现当天的中间量。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"零"与"至多一次"这两条上界，加"确实采到了"的存在性；
不判这一半用哪种容器缓存、按什么次序读、也不判它在没有键的帧上采不采（一份同样正确的实现可以在那些帧上
不采样，那只会让第二条更松）。

判不了什么：

- 判不了"这一半在只带 model 约束的图上被调用过"：那一臂的 0 也可以来自"会话根本没调它"。两种写法在这一半的
  账上都是 0，而这一票要的就是这个 0。
- 判不了跨模型共享采样器：这一半借的是求值器按模型各留一份的那一个（采样器按模型绑定骨架与动作），本模块
  只判一份模型的图。
- 判不了求解迭代的代价，也不判整个求值的耗时。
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

from test_237_constraint_shape import IK_BONE, controller_goal_constraint, graph_text  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t347-ik-half-counts-first")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

STILL = "single-leg-ik"
STILL_MOTION = "ik-toggle-on-nocam.vmd"
LAST_CONTROLLER_FRAME = 15

INJECTIONS = ("MMDM_IK_HALF_ALWAYS_COPIES", "MMDM_MODEL_FK_FROZEN", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_AFTER_PHYSICS_WHOLE_TREE")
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


def run_cli(*argv, env=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env or clean_environment())


def a_dump(tag, argv, env=None):
    report = work(tag + ".timeline.json")
    proc = run_cli("timeline_dump", *argv, "--output", report, env=env)
    if proc.returncode != 0:
        raise AssertionError("the dump %r ended rc=%d, so the readings this module judges were never written:\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "stderr": proc.stderr, "report": report}


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def cells_of(line):
    return dict((match.group("name"), int(match.group("value"))) for match in WHOLE_NUMBER.finditer(line))


def graph_sources(path, where):
    """产品自己写下的那份图里每一条约束的来源（图是产物，判据读它的字节）。"""
    sources = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if re.search(r"\.source=", line):
                sources.append(line.rstrip("\n").split("=", 1)[1])
    if not sources:
        raise AssertionError("%s: the graph at %s carries no source line at all, so 'all of them come from the"
                             " model' is judged over nothing" % (where, path))
    return sources


def a_model_only_graph():
    """只带 model 约束的图：产品自己从这份模型派生出来的那一张。"""
    path = work("model.ikgraph")
    proc = run_cli("ik_graph_from_model", "--model", os.path.join(FIXTURES, STILL + ".pmx"), "--bindings", path)
    if proc.returncode != 0:
        raise AssertionError("the graph this arm needs cannot be derived:\n%s\n%s" % (proc.stdout, proc.stderr))
    return path


def a_controller_graph():
    """带 controller 约束的图：一条约束，目标与极向量点同一个骨型控制器（判据按图文本的键表写出来）。"""
    text = graph_text([controller_goal_constraint(pole_controller=IK_BONE)])
    path = work("controller.ikgraph")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def whole_number(document, name, where, problems):
    """一格整数：读不到就把这一格记成一条判词（红里点名判哪一格），不把整条判据掀掉。"""
    value = document.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        problems.append("%s: the report carries %r where this reading wants a whole number in %r" % (where, value, name))
        return None
    return value


def zero_arm_problems(document, where, graph_path):
    """一：只带 model 约束的图，这一半一分钱都不付。"""
    problems = []
    constraints = document.get("ik_graph_constraints")
    if not isinstance(constraints, int) or constraints <= 0:
        problems.append("%s: the report says this session holds %r constraint(s): the arm this criterion judges is"
                        " a graph with constraints that all come from the model, so an empty graph would make every"
                        " zero below say nothing" % (where, constraints))
    sources = graph_sources(graph_path, where)
    foreign = sorted(set(source for source in sources if source != "model"))
    if foreign:
        problems.append("%s: the graph carries constraint(s) whose source is %r, expected only 'model': this arm"
                        " judges a graph whose constraints all come from the model" % (where, foreign))
    pose_copies = whole_number(document, "ik_half_pose_copies", where, problems)
    if pose_copies is not None and pose_copies != 0:
        problems.append("%s: the IK half copied the whole pose %d time(s) on a graph whose constraints all come from"
                        " the model, expected 0: it copies before it has counted a single controller-sourced"
                        " constraint" % (where, pose_copies))
    samplers = whole_number(document, "ik_half_sampler_builds", where, problems)
    if samplers is not None and samplers != 0:
        problems.append("%s: the IK half built %d sampler(s) on a graph whose constraints all come from the model,"
                        " expected 0 (this cell was already 0 before the early return: no controller is read on this"
                        " path)" % (where, samplers))
    samples = whole_number(document, "ik_half_controller_samples", where, problems)
    if samples is not None and samples != 0:
        problems.append("%s: the IK half sampled %d controller value(s) on a graph whose constraints all come from"
                        " the model, expected 0: no controller is named on this path" % (where, samples))
    return problems


def controller_arm_problems(document, where):
    """二：带 controller 约束的图，每个控制器每帧至多采一次（目标与极向量共用那一份），且不为它建采样器。"""
    problems = []
    evaluations = whole_number(document, "evaluations", where, problems)
    if evaluations is not None and evaluations < 1:
        problems.append("%s: this run evaluated %d frame(s): 'at most one sample per controller per frame' is"
                        " judged over nothing" % (where, evaluations))
    samples = whole_number(document, "ik_half_controller_samples", where, problems)
    if samples is not None and evaluations is not None and samples > evaluations:
        problems.append("%s: the IK half sampled controller values %d time(s) over %d evaluated frame(s), expected at"
                        " most one per frame: the goal and the pole of a constraint share the one sample the frame"
                        " took" % (where, samples, evaluations))
    if samples is not None and samples <= 0:
        problems.append("%s: the IK half sampled controller values 0 time(s) on a graph with a controller-sourced"
                        " constraint, expected more than 0: the constraint's value is read from the motion" % where)
    samplers = whole_number(document, "ik_half_sampler_builds", where, problems)
    if samplers is not None and samplers != 0:
        problems.append("%s: the IK half built %d sampler(s) to read a controller, expected 0: it samples this model"
                        " through the sampler the evaluator already samples it with" % (where, samplers))
    copies = whole_number(document, "ik_half_pose_copies", where, problems)
    if copies is not None and copies <= 0:
        problems.append("%s: the IK half copied the whole pose 0 time(s) although a controller-sourced constraint"
                        " reached it: the solver is handed that pose" % where)
    return problems


def summary_problems(stdout, document, where):
    """三：摘要行与报告同数。"""
    line = summary_line(stdout)
    if not line:
        return ["%s: the run printed no 'timeline dump: wrote' summary line at all" % where]
    cells = cells_of(line)
    problems = []
    for name in ("ik_half_pose_copies", "ik_half_sampler_builds", "ik_half_controller_samples"):
        if name not in cells:
            problems.append("%s: the summary line carries no %r cell (it reads %r)" % (where, name, line[-400:]))
        elif cells[name] != document.get(name):
            problems.append("%s: the summary line says %s=%d and the report says %r: the two faces of one reading"
                            " disagree" % (where, name, cells[name], document.get(name)))
    return problems


def reading_face(document):
    """报告里"读数"那一面：把那一次复制抹掉、把带耗时的日志行留下不比——注入只许改那一格。"""
    copy = json.loads(json.dumps(document))
    copy.pop("ik_half_pose_copies", None)
    #   日志里有一行"这份模型解析用了多少毫秒"：那是墙钟，不是读数，两趟之间本来就不同。
    copy.pop("log", None)
    return copy


_RUNS = {}


def a_run(tag):
    if tag in _RUNS:
        return _RUNS[tag]
    graph = a_model_only_graph() if tag in ("model-only", "model-only-injected") else a_controller_graph()
    argv = ("--model", os.path.join(FIXTURES, STILL + ".pmx"), "--motion", os.path.join(FIXTURES, STILL_MOTION),
            "--profile", "none", "--no-frame-cache", "--ik-graph", graph,
            "--scrub", "0,%d" % LAST_CONTROLLER_FRAME)
    if tag == "model-only":
        run = a_dump("model-only", ("--model", os.path.join(FIXTURES, STILL + ".pmx"), "--motion",
                                    os.path.join(FIXTURES, STILL + ".vmd"), "--profile", "none", "--no-frame-cache",
                                    "--ik-graph", graph, "--scrub", "0,1"))
    elif tag == "model-only-injected":
        run = a_dump("model-only-injected", ("--model", os.path.join(FIXTURES, STILL + ".pmx"), "--motion",
                                             os.path.join(FIXTURES, STILL + ".vmd"), "--profile", "none",
                                             "--no-frame-cache", "--ik-graph", graph, "--scrub", "0,1"),
                     env=clean_environment(MMDM_IK_HALF_ALWAYS_COPIES="1"))
    elif tag in ("controller", "controller-injected"):
        env = clean_environment(MMDM_IK_HALF_ALWAYS_COPIES="1") if tag.endswith("injected") else clean_environment()
        run = a_dump(tag, argv, env=env)
    else:
        raise AssertionError("no such arm: %r" % (tag,))
    run["graph"] = graph
    _RUNS[tag] = run
    return run


class TheIkHalfCountsFirstTest(unittest.TestCase):

    def test_a_graph_of_model_constraints_copies_nothing(self):
        run = a_run("model-only")
        problems = zero_arm_problems(run["document"], "the model-only graph", run["graph"])
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T347] A: model-only graph: pose_copies=%r samplers=%r samples=%r evaluations=%r constraints=%r"
              % (run["document"].get("ik_half_pose_copies"), run["document"].get("ik_half_sampler_builds"),
                 run["document"].get("ik_half_controller_samples"), run["document"].get("evaluations"),
                 run["document"].get("ik_graph_constraints")))

    def test_one_sample_per_controller_per_frame(self):
        run = a_run("controller")
        problems = controller_arm_problems(run["document"], "the controller graph")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T347] B: controller graph (goal and pole on one controller): samples=%r evaluations=%r samplers=%r"
              " copies=%r"
              % (run["document"].get("ik_half_controller_samples"), run["document"].get("evaluations"),
                 run["document"].get("ik_half_sampler_builds"), run["document"].get("ik_half_pose_copies")))

    def test_the_summary_line_carries_the_same_cells(self):
        for tag in ("model-only", "controller"):
            with self.subTest(arm=tag):
                run = a_run(tag)
                self.assertEqual(summary_problems(run["stdout"], run["document"], "the arm %r" % tag), [])
        print("[T347] C: %r" % dict((name, cells_of(summary_line(a_run("controller")["stdout"])).get(name))
                                    for name in ("ik_half_pose_copies", "ik_half_sampler_builds",
                                                 "ik_half_controller_samples")))


class TheEarlyReturnCanGoRedTest(unittest.TestCase):
    """四：把早退去掉（产品级注入），第一条必红；其余每一格与每一帧的字节逐位相同。"""

    @classmethod
    def setUpClass(cls):
        cls.plain = a_run("model-only")
        cls.injected = a_run("model-only-injected")

    def test_the_injection_says_what_it_is(self):
        self.assertIn("TEST INJECTION", self.injected["stderr"],
                      "the injected run printed no '[WARN] ... TEST INJECTION ...' line, so a run with the early"
                      " return removed cannot be told from a normal one:\n%s" % self.injected["stderr"])
        self.assertIn("MMDM_IK_HALF_ALWAYS_COPIES", self.injected["stderr"])

    def test_the_zero_arm_is_red_under_the_injection(self):
        red = zero_arm_problems(self.injected["document"], "the injected run", self.injected["graph"])
        self.assertTrue(red, "a run whose IK half copies the whole pose before it counts the constraints is still"
                             " judged as paying nothing")
        joined = " ".join(red)
        self.assertIn("whole pose", joined)
        self.assertIn("expected 0", joined)
        print("[T347] D: %s" % red[0][:200])

    def test_the_injection_changes_nothing_but_the_copy(self):
        plain = reading_face(self.plain["document"])
        injected = reading_face(self.injected["document"])
        self.assertEqual(plain, injected,
                         "the two arms of the injection differ in a cell other than ik_half_pose_copies: the early"
                         " return is supposed to save that copy and nothing else")
        plain_poses = [sample.get("pose_sha256") for sample in self.plain["document"].get("requests") or []]
        injected_poses = [sample.get("pose_sha256") for sample in self.injected["document"].get("requests") or []]
        self.assertTrue(plain_poses, "this arm stood on no frame, so there is no frame to compare byte for byte")
        self.assertEqual(plain_poses, injected_poses,
                         "the frames of the two arms are not the same bytes: the early return changed the pose")
        print("[T347] E: %d frame(s) byte-identical; %d cell(s) identical but ik_half_pose_copies (%r vs %r)"
              % (len(plain_poses), len(plain), self.plain["document"].get("ik_half_pose_copies"),
                 self.injected["document"].get("ik_half_pose_copies")))

    def test_the_solving_half_is_untouched_by_the_injection(self):
        """两臂的 outcome 与 residual：同一条约束在注入臂上解出同一份答案。"""
        answers = {}
        for tag, env in (("plain", None), ("injected", clean_environment(MMDM_IK_HALF_ALWAYS_COPIES="1"))):
            report = work("controller-%s.gizmo.json" % tag)
            proc = run_cli("gizmo_dump", "--model", os.path.join(FIXTURES, STILL + ".pmx"), "--motion",
                           os.path.join(FIXTURES, STILL_MOTION), "--frame", "0", "--profile", "none",
                           "--ik-graph", a_controller_graph(), "--viewport-size", "320x200", "--op", "select:3",
                           "--output", report, env=env)
            if proc.returncode != 0:
                raise AssertionError("gizmo_dump %r ended rc=%d: %s\n%s" % (tag, proc.returncode, proc.stdout,
                                                                             proc.stderr))
            with open(report, encoding="utf-8") as handle:
                document = json.load(handle)
            results = document.get("results") or []
            if not results:
                raise AssertionError("%s: the answer carries no result, so there is no outcome to compare" % tag)
            answers[tag] = results[0].get("ik")
        self.assertEqual(answers["plain"].get("chains"), answers["injected"].get("chains"),
                         "the two arms report different chains (outcome / residual / end / goal): the early return"
                         " changed the answer")
        self.assertEqual(answers["plain"].get("residual"), answers["injected"].get("residual"))
        self.assertEqual(answers["plain"].get("pose_sha256"), answers["injected"].get("pose_sha256"))
        self.assertEqual(answers["plain"].get("solved"), answers["injected"].get("solved"))
        print("[T347] F: outcome=%r residual=%r solved=%r pose=%s on both arms"
              % (answers["plain"].get("chains")[0].get("outcome"), answers["plain"].get("residual"),
                 answers["plain"].get("solved"), (answers["plain"].get("pose_sha256") or "")[:16]))

    def test_a_reading_that_samples_twice_a_frame_is_red(self):
        document = json.loads(json.dumps(a_run("controller")["document"]))
        document["ik_half_controller_samples"] = 2 * document["evaluations"]
        red = controller_arm_problems(document, "a doctored reading")
        self.assertTrue(red, "a reading that says every controller was sampled twice per frame is still judged as"
                             " fine")
        self.assertIn("at most one per frame", " ".join(red))
        print("[T347] G: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
