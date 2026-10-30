#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 12：写回之后那一趟只走脏子树，交出的字节与走整棵树的写法逐位相同。

判什么
------
一、两条臂（不注入 = 走脏子树；$MMDM_AFTER_PHYSICS_WHOLE_TREE=1 = 把整棵树那一趟退回来）在六份样机上，
   每一帧、每份模型的世界矩阵与蒙皮顶点与姿态水印逐位相同（产品自己算的那几格 sha256 逐格相同），
   盘上那一份骨矩阵产物逐字节相同。
二、两条臂真的不是同一段路：注入那一臂的 after_physics_world_matrix_updates 更大（那一趟又走整棵树了），
   而它写出的字节一格没变。

反证：把一条臂的骨矩阵产物里某一个分量挪半格，两份产物的比较必须点名第几帧、哪根骨、哪个分量，以及两边
的值（否则"逐位相同"可能只是在比两份一样的东西）。

期望值从哪来：逐位相同由两条臂互相比出，不是本模块自己写下的字节；分量那一格由本模块挪动它自己读到的
那一份产物。判据不读 src/，不取任何钟，不睡。

为什么它仍然绿（产品换一种同样正确的写法）：它只说"两条臂交出的东西一样"，不说那几根骨是怎么挑出来的；
换一份同样正确的脏根写法，只要写出的世界矩阵不变，它就绿。

判不了什么
----------
- 不判那一趟写的次数对不对（test_321 判那一格）。
- 不判墙钟：省下的时间不在这一条里（时长只进 bench）。
- 不判 GUI 那条路，也不判窗口里的上传（这里走的是 timeline_dump 与 dump_bones 两个无窗口入口）。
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

TMP = tmp_root.tmp_dir("t322-write-back-bytes")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

#   把整棵树那一趟退回来的注入：产品自己在打开时打一行 [WARN] ... TEST INJECTION。
WHOLE_TREE = "MMDM_AFTER_PHYSICS_WHOLE_TREE"
INJECTIONS = (WHOLE_TREE, "MMDM_MODEL_FK_FROZEN", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_TIME_BASE")

#   六份样机：没有刚体的那一头（那一趟一根骨也不该再写）、写回只碰一部分、付与链挂在写回宿主上，
#   以及写回碰整条链的那一份。
MODELS = ("single-leg-ik", "single-joint-pendulum", "collision-pair", "deform-after-physics",
          "append-physics-host", "chain-mode2-hang")
FRAMES = (0, 1, 2, 3)
ARMS = (("subtree", {}), ("whole-tree", {WHOLE_TREE: "1"}))


def work(*parts):
    path = os.path.join(TMP, *parts)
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


def run_cli(argv, env):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def a_dump(injected, arm, fixture):
    """这一臂这一份样机的读数：产品自己算的逐帧摘要（世界矩阵 / 顶点 / 法线 / 姿态水印）与物理那几格。"""
    report = work("dump-%s-%s.json" % (arm, fixture))
    proc = run_cli(["timeline_dump",
                    "--model", os.path.join(FIXTURES, fixture + ".pmx"),
                    "--motion", os.path.join(FIXTURES, fixture + ".vmd"),
                    "--profile", "stable",
                    "--no-frame-cache",
                    "--scrub", ",".join(str(frame) for frame in FRAMES),
                    "--digest", "%d,%d" % (FRAMES[0], FRAMES[-1]),
                    "--output", report],
                   clean_environment(**injected))
    if proc.returncode != 0:
        raise AssertionError("the dump of %r on the %r arm ended rc=%d:\n%s\n%s"
                             % (fixture, arm, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    frames = []
    for request in document.get("requests") or []:
        frames.append((request.get("frame"), request.get("pose_sha256"), request.get("frames")))
    rows = document.get("model_usage") or []
    return {"document": document, "frames": frames, "stderr": proc.stderr,
            "cells": [row.get("after_physics_world_matrix_updates") for row in rows],
            "bones": bones_of(document, fixture)}


def bones_of(document, where):
    """这一跑走到的那一帧有几根骨：产品自己印在身份行里。"""
    for request in document.get("requests") or []:
        match = re.search(r"bones:(?P<bones>\d+)", request.get("frame_identity") or "")
        if match:
            return int(match.group("bones"))
    raise AssertionError("%s: no request carries a frame identity with a bone count (it reads %r)"
                         % (where, document.get("requests")))


def a_bones_file(injected, arm, fixture):
    """这一臂的骨矩阵产物：每帧、每根骨的世界矩阵，写成盘上的 JSONL。"""
    path = work("bones-%s-%s.jsonl" % (arm, fixture))
    proc = run_cli(["dump_bones",
                    "--model", os.path.join(FIXTURES, fixture + ".pmx"),
                    "--motion", os.path.join(FIXTURES, fixture + ".vmd"),
                    "--start", str(FRAMES[0]),
                    "--end", str(FRAMES[-1]),
                    "--profile", "stable",
                    "--format", "json",
                    "--output", path],
                   clean_environment(**injected))
    if proc.returncode != 0:
        raise AssertionError("dump_bones of %r on the %r arm ended rc=%d:\n%s\n%s"
                             % (fixture, arm, proc.returncode, proc.stdout, proc.stderr))
    return path


def rows_of(path):
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def first_difference(left_path, right_path):
    """两份骨矩阵产物的第一处不同：第几帧、哪根骨、哪个分量，以及两边的值。"""
    with open(left_path, "rb") as handle:
        left_raw = handle.read()
    with open(right_path, "rb") as handle:
        right_raw = handle.read()
    if left_raw == right_raw:
        return None
    left = rows_of(left_path)
    right = rows_of(right_path)
    if len(left) != len(right):
        return {"kind": "the two files do not even hold the same number of rows",
                "left_rows": len(left), "right_rows": len(right)}
    for left_row, right_row in zip(left, right):
        if left_row == right_row:
            continue
        if left_row.get("frame") != right_row.get("frame") or left_row.get("idx") != right_row.get("idx"):
            return {"kind": "the two rows are about different bones",
                    "left": (left_row.get("frame"), left_row.get("idx")),
                    "right": (right_row.get("frame"), right_row.get("idx"))}
        for component, (a, b) in enumerate(zip(left_row.get("m") or [], right_row.get("m") or [])):
            if a != b:
                return {"frame": left_row.get("frame"), "idx": left_row.get("idx"), "bone": left_row.get("bone"),
                        "component": component, "left": a, "right": b}
        return {"kind": "the two rows carry different fields", "frame": left_row.get("frame"),
                "idx": left_row.get("idx"), "bone": left_row.get("bone")}
    return {"kind": "the files differ in bytes but not in a row this reader parsed"}


def difference_text(found):
    if found is None:
        return "the two arms handed over the same bytes"
    if "kind" in found:
        return found["kind"] + " (%r)" % (dict((key, value) for key, value in found.items() if key != "kind"),)
    return ("frame %s, bone #%s ('%s'), component m[%d]: %r vs %r"
            % (found["frame"], found["idx"], found["bone"], found["component"], found["left"], found["right"]))


_RUNS = {}


def a_reading(arm, injected):
    key = (arm, "dump")
    if key not in _RUNS:
        _RUNS[key] = {}
        for fixture in MODELS:
            _RUNS[key][fixture] = a_dump(injected, arm, fixture)
    return _RUNS[key]


def the_bones(arm, injected):
    key = (arm, "bones")
    if key not in _RUNS:
        _RUNS[key] = {}
        for fixture in MODELS:
            _RUNS[key][fixture] = a_bones_file(injected, arm, fixture)
    return _RUNS[key]


class TheTwoArmsHandOverTheSameBytesTest(unittest.TestCase):

    def test_the_dirty_subtrees_hand_over_the_bytes_the_whole_tree_hands_over(self):
        problems = []
        seen = []
        for arm, injected in ARMS:
            a_reading(arm, injected)
            the_bones(arm, injected)
        for fixture in MODELS:
            subtree = _RUNS[("subtree", "dump")][fixture]
            whole = _RUNS[("whole-tree", "dump")][fixture]
            if not subtree["frames"]:
                problems.append("%s: neither arm carries a request at all (%r): 'the same bytes' would be a"
                                " comparison of nothing" % (fixture, subtree["frames"]))
            if subtree["frames"] != whole["frames"]:
                problems.append("%s: the two arms' per-frame digests differ (the trip after the write-back is one of"
                                " the passes those matrices come out of): %r vs %r"
                                % (fixture, subtree["frames"], whole["frames"]))
            found = first_difference(_RUNS[("subtree", "bones")][fixture],
                                     _RUNS[("whole-tree", "bones")][fixture])
            if found is not None:
                problems.append("%s: the two arms' bone matrices are not the same bytes: %s"
                                % (fixture, difference_text(found)))
            if subtree["cells"] == whole["cells"]:
                problems.append("%s: both arms report the trip after the write-back as %r: the arm that walks the"
                                " whole tree has to pay more, otherwise these two arms are the same run and the"
                                " comparison above proves nothing" % (fixture, subtree["cells"]))
            seen.append((fixture, subtree["bones"], subtree["cells"], whole["cells"]))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T322] A: %r" % (seen,))

    def test_a_moved_component_is_named(self):
        for arm, injected in ARMS:
            the_bones(arm, injected)
        fixture = "single-joint-pendulum"
        doctored = work("bones-doctored-%s.jsonl" % fixture)
        rows = rows_of(_RUNS[("subtree", "bones")][fixture])
        if not rows:
            raise AssertionError("the arm's bone file holds no row at all, so this criterion cannot move a"
                                 " component in it")
        target = None
        for row in rows:
            if row.get("frame") == FRAMES[-1]:
                target = row
                break
        if target is None:
            raise AssertionError("the bone file holds no row for frame %d (the frames it holds: %r)"
                                 % (FRAMES[-1], sorted(set(row.get("frame") for row in rows))))
        moved = (target.get("frame"), target.get("idx"), target.get("bone"), 3)
        target["m"][3] = target["m"][3] + 0.5
        with open(doctored, "w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, separators=(",", ":")) + "\n")
        found = first_difference(_RUNS[("subtree", "bones")][fixture], doctored)
        self.assertIsNotNone(found, "a component of the bone matrices was moved by half a step and the comparison"
                                    " still called the two files the same bytes: this criterion cannot see a moved"
                                    " bone matrix at all")
        self.assertNotIn("kind", found, "the doctored file does not even line up: %s" % difference_text(found))
        self.assertEqual((found["frame"], found["idx"], found["bone"], found["component"]), moved,
                         "the moved component sits at %s, while this criterion moved m[3] of frame %r bone #%r ('%s')"
                         % (difference_text(found), moved[0], moved[1], moved[2]))
        self.assertEqual(found["right"] - found["left"], 0.5,
                         "the doctored value reads %r against %r: the difference this criterion found is not the one"
                         " this criterion moved" % (found["right"], found["left"]))
        print("[T322] B: %s" % difference_text(found))


if __name__ == "__main__":
    unittest.main(verbosity=2)
