#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 15：开关能不能关（a_switch_can_be_off）那一族没有被这一次改动动到。

这一族只在"链末端本来就是一根 IK 骨"时才走到：那一半为它把整份动作采一次样，再看动作自己那条 IK 开关。
这一票把那份采样改成借求值器的、把约束先数一遍再动手，判据要证明这条族的语义与读数逐字没变。

判什么（读数全部来自产品：gizmo_dump 的答案里 ik 那一段，以及 timeline dump 的报告）：

一、同一份图（一条 controller 约束，末端是 single-leg-ik 的左足ＩＫ 那根 IK 骨，链是根骨）配两个动作：
   开关说 ON 的那一帧，约束走到解算器——solved=1、switched_off=0、链 applied、outcome=converged、
   residual=0（目标就是那根骨自己的世界位置：资产自己回答这个 0 是对的）；开关说 OFF 的那一帧，它被那一条开关
   拦下——switched_off=1、solved=0、链没 applied、没有 outcome。
二、两臂的姿态字节与不带图时逐位相同：这条约束在两臂上一个字节都没写进这一帧（模型自己的 IK 与 FK 就是它）。
三、同一份图，ON 那一趟内部解算器建 1 次层级，OFF 那一趟 0 次：两臂的差别就是那一条开关。
四、反证（改答案里的值）：把 OFF 那一臂的 switched_off 改成 0、solved 改成 1，判据必红并点名判什么 / 期望什么 /
   实际拿到什么。

期望值从哪来：根骨的名字、IK 骨的名字与索引、末端就是目标这件事来自资产自己的 inspect 答案；ON/OFF 来自两个
动作文件名所声明的那条开关（ik-toggle-on-nocam / ik-toggle-off-nocam），不是被测实现当天的中间量。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"这一帧解没解、被谁拦下、写了没有"这几个事实与那一帧的
姿态字节，不判它用哪一份采样器读的开关、也不判采样发生在判开关之前还是之后。

判不了什么：

- 判不了真实 MikuMikuDance 的 IK 开关语义：那是 oracle 那一族的事，这里只判我们自己的答案。
- 判不了目标与末端分开时的解算质量：这份样机上唯一带键的控制器就是那根 IK 骨自己，目标与末端重合，所以
  residual 恰好是 0；这一票没有为它造别的样机。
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

from test_237_constraint_shape import IK_BONE, controller_goal_constraint, graph_text  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t348-ik-switch-decides")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
ON_MOTION = "ik-toggle-on-nocam.vmd"
OFF_MOTION = "ik-toggle-off-nocam.vmd"
IK_BONE_INDEX = 5
KEYED_FRAME = 0

INJECTIONS = ("MMDM_IK_HALF_ALWAYS_COPIES", "MMDM_MODEL_FK_FROZEN", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_AFTER_PHYSICS_WHOLE_TREE")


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


def root_bone_name():
    """链的根骨叫什么：产品自己的 inspect 答案（第 0 根骨），不写死在判据里。"""
    proc = run_cli("inspect", "--model", MODEL, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspect refused %s (rc=%d): %s" % (MODEL, proc.returncode, proc.stderr))
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            model = json.loads(line)["models"][0]
            return model["bones"][0]["name"]
    raise AssertionError("inspect printed no json answer for %s: %s" % (MODEL, proc.stdout[-1200:]))


def a_switch_graph():
    """末端是一根 IK 骨的 controller 约束：链就是根骨那一段（末端是它的后代，解得到）。"""
    root = root_bone_name()
    text = graph_text([controller_goal_constraint(
        name="arm.ik.switch", end_bone=IK_BONE_INDEX, end_name=IK_BONE, goal_controller=IK_BONE, pole_controller="",
        links=[{"bone": 0, "name": root, "limit": "off", "lower": "0,0,0", "upper": "0,0,0"}])])
    path = work("switch.ikgraph")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def a_gizmo_run(tag, motion, graph=True):
    report = work(tag + ".gizmo.json")
    argv = ["gizmo_dump", "--model", MODEL, "--motion", os.path.join(FIXTURES, motion),
            "--frame", str(KEYED_FRAME), "--profile", "none", "--viewport-size", "320x200"]
    if graph:
        argv += ["--ik-graph", a_switch_graph()]
    proc = run_cli(*argv, "--op", "select:%d" % IK_BONE_INDEX, "--output", report)
    if proc.returncode != 0:
        raise AssertionError("gizmo_dump %r ended rc=%d, so the answer this module judges was never written:\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    results = document.get("results") or []
    if not results:
        raise AssertionError("%r: the answer carries no result at all" % tag)
    return results[0]


def a_dump(tag, motion):
    report = work(tag + ".timeline.json")
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", os.path.join(FIXTURES, motion), "--profile", "none",
                   "--no-frame-cache", "--ik-graph", a_switch_graph(), "--scrub", str(KEYED_FRAME), "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the dump %r ended rc=%d:\n%s\n%s" % (tag, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        return json.load(handle)


def chain_of(answer, where):
    chains = (answer.get("ik") or {}).get("chains")
    if not isinstance(chains, list) or len(chains) != 1:
        raise AssertionError("%s: the answer carries %r chain(s), and this arm is one constraint" % (where, chains))
    return chains[0]


def on_problems(answer, where):
    """一（ON 那一臂）：约束走到解算器，并报出 outcome 与 residual。"""
    problems = []
    ik = answer.get("ik") or {}
    if ik.get("ran") is not True:
        problems.append("%s: the half reports ran=%r although the session holds a constraint graph" % (where, ik.get("ran")))
    if ik.get("controller_sourced") != 1:
        problems.append("%s: the half reports controller_sourced=%r, expected 1: this graph has one constraint and it"
                        " comes from a controller" % (where, ik.get("controller_sourced")))
    if ik.get("solved") != 1:
        problems.append("%s: the frame whose own IK switch is on reports solved=%r, expected 1: the motion's IK"
                        " record does not stop this constraint" % (where, ik.get("solved")))
    if ik.get("switched_off") != 0:
        problems.append("%s: the frame whose own IK switch is on reports switched_off=%r, expected 0"
                        % (where, ik.get("switched_off")))
    chain = chain_of(answer, where)
    if chain.get("applied") is not True:
        problems.append("%s: the chain was not applied on the frame whose own IK switch is on: %r" % (where, chain))
    if chain.get("outcome") != "converged":
        problems.append("%s: the chain reports outcome=%r, expected 'converged': the goal is the end bone's own"
                        " world position" % (where, chain.get("outcome")))
    if chain.get("residual") != 0:
        problems.append("%s: the chain reports residual=%r, expected 0: the goal is the end bone's own world position"
                        % (where, chain.get("residual")))
    return problems


def off_problems(answer, where):
    """一（OFF 那一臂）：约束被动作自己那条开关拦下，一个字节也没写。"""
    problems = []
    ik = answer.get("ik") or {}
    if ik.get("switched_off") != 1:
        problems.append("%s: the frame whose own IK switch is off reports switched_off=%r, expected 1: the switch is"
                        " what decides whether this constraint runs" % (where, ik.get("switched_off")))
    if ik.get("solved") != 0:
        problems.append("%s: the frame whose own IK switch is off reports solved=%r, expected 0" % (where, ik.get("solved")))
    chain = chain_of(answer, where)
    if chain.get("applied") is not False:
        problems.append("%s: the chain was applied although the motion's own IK switch is off: %r" % (where, chain))
    if chain.get("outcome"):
        problems.append("%s: the chain carries outcome=%r on a switched-off frame, expected none"
                        % (where, chain.get("outcome")))
    return problems


def pose_of(answer):
    return (answer.get("ik") or {}).get("pose_sha256")


_RUNS = {}


def a_run(tag):
    if tag not in _RUNS:
        motion = OFF_MOTION if tag.startswith("off") else ON_MOTION
        if tag.endswith("plain"):
            _RUNS[tag] = {"answer": a_gizmo_run(tag, motion, graph=False)}
        elif tag.endswith("dump"):
            _RUNS[tag] = {"document": a_dump(tag, motion)}
        else:
            _RUNS[tag] = {"answer": a_gizmo_run(tag, motion)}
    return _RUNS[tag]


class TheSwitchStillDecidesTest(unittest.TestCase):

    def test_the_switch_on_frame_reaches_the_solver(self):
        problems = on_problems(a_run("on")["answer"], "the switch-on arm")
        self.assertEqual(problems, [], "\n".join(problems))
        answer = a_run("on")["answer"]
        print("[T348] A: switch on: solved=%r switched_off=%r outcome=%r residual=%r"
              % (answer["ik"].get("solved"), answer["ik"].get("switched_off"),
                 chain_of(answer, "A").get("outcome"), chain_of(answer, "A").get("residual")))

    def test_the_switch_off_frame_never_runs(self):
        problems = off_problems(a_run("off")["answer"], "the switch-off arm")
        self.assertEqual(problems, [], "\n".join(problems))
        answer = a_run("off")["answer"]
        print("[T348] B: switch off: solved=%r switched_off=%r applied=%r"
              % (answer["ik"].get("solved"), answer["ik"].get("switched_off"),
                 chain_of(answer, "B").get("applied")))

    def test_neither_arm_writes_a_byte_into_the_frame(self):
        problems = []
        for tag in ("on", "off"):
            with_graph = pose_of(a_run(tag)["answer"])
            without = pose_of(a_run(tag + "-plain")["answer"])
            if not with_graph or not without:
                problems.append("%s: the answer carries no pose digest (%r vs %r), so 'the constraint wrote nothing'"
                                " is judged over nothing" % (tag, with_graph, without))
            elif with_graph != without:
                problems.append("%s: the frame's pose under this graph is %s and without the graph it is %s: this"
                                " constraint wrote a byte into the frame on an arm where it either converged on the"
                                " end bone's own position or was switched off" % (tag, with_graph[:16], without[:16]))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T348] C: pose=%s (on, with and without the graph), %s (off)"
              % ((pose_of(a_run("on")["answer"]) or "")[:16], (pose_of(a_run("off")["answer"]) or "")[:16]))

    def test_only_the_switched_on_frame_builds_a_hierarchy(self):
        problems = []
        on = a_run("on-dump")["document"]
        off = a_run("off-dump")["document"]
        if on.get("internal_ik_hierarchy_builds") != 1:
            problems.append("the switch-on dump reports internal_ik_hierarchy_builds=%r, expected 1: the constraint"
                            " reached the solver exactly once" % (on.get("internal_ik_hierarchy_builds"),))
        if off.get("internal_ik_hierarchy_builds") != 0:
            problems.append("the switch-off dump reports internal_ik_hierarchy_builds=%r, expected 0: the switch"
                            " stopped the constraint before the solver" % (off.get("internal_ik_hierarchy_builds"),))
        for tag, document in (("on", on), ("off", off)):
            if document.get("ik_graph_constraints") != 1:
                problems.append("the %s dump reports ik_graph_constraints=%r, expected 1: the two arms are the same"
                                " graph" % (tag, document.get("ik_graph_constraints")))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T348] D: hierarchies on=%r off=%r"
              % (on.get("internal_ik_hierarchy_builds"), off.get("internal_ik_hierarchy_builds")))

    def test_a_reading_that_switches_the_switch_off_is_red(self):
        answer = json.loads(json.dumps(a_run("off")["answer"]))
        answer["ik"]["switched_off"] = 0
        answer["ik"]["solved"] = 1
        answer["ik"]["chains"][0]["applied"] = True
        red = off_problems(answer, "a doctored reading")
        self.assertTrue(red, "a reading that says the switched-off frame ran the constraint is still judged as fine")
        self.assertIn("switched_off", " ".join(red))
        self.assertIn("expected 1", " ".join(red))
        print("[T348] E: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
