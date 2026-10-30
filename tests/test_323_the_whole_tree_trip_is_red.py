#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 12 的反证：把"整棵树更新"退回来，第一条验收必红，而帧的字节一格不动。

判什么
------
一、产品自己说出这是注入：打开时 stderr 上有一行 [WARN] 点名 $MMDM_AFTER_PHYSICS_WHOLE_TREE=1 与
   TEST INJECTION。
二、不注入的那一臂上，"没有刚体的模型在写回之后那一趟写 0 个世界矩阵"这一条是绿的（红的不是判据本身）。
三、注入那一臂上同一条判据红，红里点名判什么（after_physics_world_matrix_updates）、期望什么（0）、
   实际拿到什么（每帧每根骨各一次），而那一臂的读数正好是"每帧每根骨都写"。
四、同一份样机上，两臂的逐帧摘要（世界矩阵 / 顶点 / 法线 / 姿态水印）逐位相同：注入只改那一格计数，
   不改这一帧的任何一个字节。

期望值从哪来：绿的那一臂与红的那一臂是同一条判据（test_319 里那一条，本模块直接调它）；"每帧每根骨"那个量
由产品自己在身份行里印出的骨数乘这一跑的求值次数得到。判据不读 src/，不取任何钟，不睡。

为什么它仍然绿（产品换一种同样正确的写法）：它判的是"注入把整棵树那一趟退回来了"这一件事：只要注入那一臂
写的是每帧每根骨、而不注入那一臂写的是脏子树，换一份同样正确的脏根写法它就还是绿。

判不了什么
----------
- 不判没有注入时的次数对不对（test_321 判那一格）。
- 不判时长：注入那一臂慢多少不在这一条里。
- 不判别的模型族在注入下的读数（这一票只有这一条注入，只用它退回来这一条验收）。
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

import tmp_root  # noqa: E402
from test_319_the_evaluation_readings_land import a_model_without_rigid_bodies_problems  # noqa: E402

TMP = tmp_root.tmp_dir("t323-whole-tree-red")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

WHOLE_TREE = "MMDM_AFTER_PHYSICS_WHOLE_TREE"
INJECTIONS = (WHOLE_TREE, "MMDM_MODEL_FK_FROZEN", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_TIME_BASE")

#   这一条验收的样机：物理世界每拍往前走，而没有一根骨由物理写回（刚体数为 0）。
STILL = "single-leg-ik"
FRAMES = (0, 1)


def work(name):
    path = os.path.join(TMP, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    return path


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(overrides)
    return env


def run_cli(*argv, **overrides):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=clean_environment(**overrides))


def an_arm(arm, **overrides):
    report = work("dump-%s.json" % arm)
    proc = run_cli("timeline_dump",
                   "--model", os.path.join(FIXTURES, STILL + ".pmx"),
                   "--motion", os.path.join(FIXTURES, STILL + ".vmd"),
                   "--profile", "stable",
                   "--no-frame-cache",
                   "--scrub", ",".join(str(frame) for frame in FRAMES),
                   "--digest", "%d,%d" % (FRAMES[0], FRAMES[-1]),
                   "--output", report, **overrides)
    if proc.returncode != 0:
        raise AssertionError("the %r arm ended rc=%d, so the readings this criterion judges were never written:\n%s\n%s"
                             % (arm, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    frames = [(request.get("frame"), request.get("pose_sha256"), request.get("frames"))
              for request in document.get("requests") or []]
    rows = document.get("model_usage") or []
    return {"document": document, "frames": frames, "stderr": proc.stderr,
            "after": [row.get("after_physics_world_matrix_updates") for row in rows]}


def bones_of(document, where):
    for request in document.get("requests") or []:
        match = re.search(r"bones:(?P<bones>\d+)", request.get("frame_identity") or "")
        if match:
            return int(match.group("bones"))
    raise AssertionError("%s: no request carries a frame identity with a bone count (it reads %r)"
                         % (where, document.get("requests")))


_ARMS = {}


def the_arm(arm, **overrides):
    if arm not in _ARMS:
        _ARMS[arm] = an_arm(arm, **overrides)
    return _ARMS[arm]


class TheWholeTreeArmIsRedTest(unittest.TestCase):

    def test_the_product_says_the_whole_tree_trip_is_an_injection(self):
        stderr = the_arm("whole-tree", **{WHOLE_TREE: "1"})["stderr"] or ""
        lines = [line.strip() for line in stderr.splitlines() if "TEST INJECTION" in line]
        self.assertTrue(lines, "the injected arm printed nothing that names itself a TEST INJECTION (stderr reads"
                               " %r): a criterion cannot tell a red the injection caused from a red the product"
                               " caused" % (stderr[-1200:],))
        named = [line for line in lines if "$MMDM_AFTER_PHYSICS_WHOLE_TREE=1" in line]
        self.assertTrue(named, "the injection line does not name $MMDM_AFTER_PHYSICS_WHOLE_TREE=1 (it reads %r)"
                               % (lines[0],))
        print("[T323] A: %s" % named[0])

    def test_the_first_acceptance_is_red_under_the_injection(self):
        clean = the_arm("clean")
        injected = the_arm("whole-tree", **{WHOLE_TREE: "1"})
        where = "the model without rigid bodies"
        self.assertEqual(a_model_without_rigid_bodies_problems(clean["document"], where), [],
                         "this criterion is not green on the arm without the injection, so the red below would not be"
                         " the injection's")
        red = a_model_without_rigid_bodies_problems(injected["document"], where)
        self.assertTrue(red, "the whole-tree trip came back and the reading still says the trip after the physics"
                             " write-back wrote no world matrix for a model no bone of which was written back: this"
                             " criterion cannot see the whole tree at all (%r)" % (injected["after"],))
        text = " ".join(red)
        for wanted in ("after_physics_world_matrix_updates", "expected 0", "bone(s)"):
            self.assertIn(wanted, text, "the red does not say %r, so it does not name what it judges (it reads %r)"
                                        % (wanted, red[0]))
        bones = bones_of(injected["document"], where)
        self.assertIn("after_physics_world_matrix_updates=%d" % (bones * len(FRAMES)), text,
                      "the red does not name the count the injected arm paid (the whole tree over %d evaluation(s) is"
                      " %d): it reads %r" % (len(FRAMES), bones * len(FRAMES), red[0]))
        self.assertEqual(injected["after"], [bones * len(FRAMES)],
                         "the injected arm reports %r for a model of %d bone(s) over %d evaluation(s), and walking the"
                         " whole tree every time is %d: this injection is meant to be the old shape, not a third one"
                         % (injected["after"], bones, len(FRAMES), bones * len(FRAMES)))
        print("[T323] B: %s" % red[0])

    def test_the_frame_bytes_do_not_move_under_the_injection(self):
        clean = the_arm("clean")
        injected = the_arm("whole-tree", **{WHOLE_TREE: "1"})
        self.assertTrue(clean["frames"] and all(frame[2] for frame in clean["frames"]),
                        "the clean arm carries no named frame digest (%r): 'the bytes did not move' would be a"
                        " comparison of nothing" % (clean["frames"],))
        self.assertEqual(clean["frames"], injected["frames"],
                         "the two arms' per-frame digests differ, and this injection may only change how many world"
                         " matrices that trip writes, not one byte of the frame: %r vs %r"
                         % (clean["frames"], injected["frames"]))
        self.assertNotEqual(clean["after"], injected["after"],
                            "the two arms report the same count (%r), so the injection changed nothing and the"
                            " comparison above proves nothing" % (clean["after"],))
        print("[T323] C: clean=%r injected=%r, the frame digests are the same" % (clean["after"], injected["after"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
