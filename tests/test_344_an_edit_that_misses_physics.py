#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：没碰到物理的编辑留住世界。

一次编辑碰没碰物理由世界自己的闭包判定（宿主骨及其祖先、被驱动形态、键与当前世界的关系），实时与导出
两条预览共用这一份判定。这一条判世界那一侧的代价与那一帧的字节：

一、编辑非宿主骨（先端：刚体挂在它的上游，它自己身上一份也没有）：世界重建次数不涨（rewinds 是 0）、
   世界只建起来一次（report_builds 的刚体条数等于世界自己那一条刚体条数）、预滚不重跑（编辑那一帧到
   下一帧的步数只长一拍，等于世界自报的每帧子步数），而那之后每一帧的姿态水印与那一帧的整帧内容摘要，
   与"把这同一个键从一开始就写进动作、从起始帧连续跑到那一帧"逐位相同。
二、编辑宿主骨（支点：刚体挂在它身上）：世界仍完整重建（rewinds 是 1、刚体建了两遍、步数在那一拍跳掉
   一整段预滚），而画面与摘要与它的连续臂逐位相同。
不判什么（反证那一半）：把闭包退成"永远触到"曾经有一条产品级开关撑着的红臂（判什么/期望什么/实际拿到
什么，并要求那一臂的字节与第一条逐位相同）。那条开关是产品里的一条错误判定，已经删掉；从外面伪造不出
"永远触到"这一跑，所以那两臂连正控一起删了 —— 原来它拦的是"编辑闭包被换成永远触到"，现在由
the_edit_at_hand_reaches_the_world 只有 stepper 那条答案这一处保证。

期望值从哪来：世界有几条刚体由产品自己那一条读数（physics_bodies）回答，"世界建起来几次"是刚体构建
条数与它的比，"一拍"是产品自报的 world_substeps，字节那一半的对照臂是产品自己的 motion_set_key 写出来
的那份动作（同一个键、同一条动作）。

判不了什么：
- 被驱动形态那一支没有判据：一份动作里的形态键从导出那条路上没有入口（--edit-key 只写骨键），
  所以"形态驱动宿主骨就重建、驱动别的骨就不重建"这一条本模块判不了（product 里有那一支）。
- 两个模型的刚体互相碰撞导致的一侧改动影响另一侧：不在闭包里，也没有判据（见票面"判不了什么"）。
- 不判时长：这一条一格墙钟也没有，判的是次数与字节。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t344-an-edit-that-misses-physics")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#  骨表 0 全ての親 / 1 支点（follow-bone 刚体挂在它身上）/ 2 棒（physics 刚体挂在它身上）/ 3 先端。
NON_HOST_BONE = "先端"
HOST_BONE = "支点"
EDIT_AT = 3
KEY_FRAME = 3
NON_HOST_SHIFT = (0.1, 0.2, 0.3)
HOST_SHIFT = (0.0, 0.0, 0.2)
FRAMES = "0,1,2,3,4,5"
READ_FRAME = 5
SUBSTEPS_CELL = "world_substeps"
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_INJECT_WORLD_INPUT",
              "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME", "MMDM_PHYSICS_ALL_BONES")


def work(name, suffix):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + suffix)
    if os.path.isfile(path):
        os.remove(path)
    return path


def environment(**extra):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return env


def cli_exe():
    if os.path.isfile(CLI):
        return CLI
    raise unittest.SkipTest(
        "%s is missing (this criterion runs the command line timeline_dump).\n"
        "     candidates searched (in order):\n"
        "       1) $MMDM_EXE -> %s\n"
        "       2) %s -> missing\n"
        "     how to complete it: mise run build" % (CLI, os.environ.get("MMDM_EXE") or "<not set>", CLI))


def shift_text(shift):
    return ",".join(repr(value) for value in shift)


def motion_with_the_key(name, bone, shift):
    """同一个键，从一开始就写进动作的那一份：产品自己的 motion_set_key 写出来的字节。"""
    out = work(name, ".vmd")
    proc = subprocess.run([cli_exe(), "motion_set_key", "--model", MODEL, "--motion", MOTION, "--bone", bone,
                           "--frame", str(KEY_FRAME), "--translation", shift_text(shift), "--output", out],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=environment())
    if proc.returncode != 0 or not os.path.isfile(out):
        raise AssertionError("the continuous arm's motion could not be written (rc=%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    return out


def dump(name, motion, *argv, **kwargs):
    env = environment(**(kwargs.pop("env", None) or {}))
    if kwargs:
        raise TypeError("dump got surplus keyword arguments: %r" % (kwargs,))
    path = work(name, ".json")
    proc = subprocess.run([cli_exe(), "timeline_dump", "--model", MODEL, "--motion", motion,
                           "--scrub", FRAMES, "--digest", str(READ_FRAME), "--output", path, *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    if proc.returncode != 0 or data is None or not data.get("ok"):
        raise AssertionError("%s did not conclude: rc=%r\n%s\n%s" % (name, proc.returncode, proc.stdout,
                                                                      proc.stderr))
    return data


def cell(data, name):
    value = data.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("this reading carries no whole number in %r (it reads %r)" % (name, value))
    return value


def world_builds(data):
    """这个世界建起来几次：产品自己那一格（首发一次，之后每次重建都算一次）。"""
    return cell(data, "world_builds")



def step_jump(data, after_frame):
    steps = {}
    for sample in data.get("requests") or []:
        if sample.get("frame") == after_frame or sample.get("frame") == after_frame - 1:
            steps[sample["frame"]] = sample.get("world_steps")
    if len(steps) != 2:
        raise AssertionError("this reading does not stand on frames %d and %d (it reads %r)"
                             % (after_frame - 1, after_frame, sorted(steps)))
    return steps[after_frame] - steps[after_frame - 1]


def poses(data, frames):
    out = []
    for sample in data.get("requests") or []:
        if sample.get("frame") in frames:
            out.append((sample["frame"], sample.get("pose_sha256")))
    return out


def digest(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


class TheKeptWorld(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.non_host_continuous_motion = motion_with_the_key("non-host-continuous", NON_HOST_BONE, NON_HOST_SHIFT)
        cls.host_continuous_motion = motion_with_the_key("host-continuous", HOST_BONE, HOST_SHIFT)
        cls.non_host = dump("non-host-edit", MOTION, "--edit-key",
                            "%d:%d:%s:%s" % (EDIT_AT, KEY_FRAME, NON_HOST_BONE, shift_text(NON_HOST_SHIFT)))
        cls.non_host_continuous = dump("non-host-continuous", cls.non_host_continuous_motion)
        cls.host = dump("host-edit", MOTION, "--edit-key",
                        "%d:%d:%s:%s" % (EDIT_AT, KEY_FRAME, HOST_BONE, shift_text(HOST_SHIFT)))
        cls.host_continuous = dump("host-continuous", cls.host_continuous_motion)
        print("[T344] A: non-host edit -> rewinds=%d world_builds=%d step_jump=%d | continuous -> rewinds=%d "
              "world_builds=%d"
              % (cell(cls.non_host, "rewinds"), world_builds(cls.non_host), step_jump(cls.non_host, EDIT_AT + 1),
                 cell(cls.non_host_continuous, "rewinds"), world_builds(cls.non_host_continuous)))
        print("[T344] B: host edit -> rewinds=%d world_builds=%d step_jump=%d"
              % (cell(cls.host, "rewinds"), world_builds(cls.host), step_jump(cls.host, EDIT_AT + 1)))

    def test_an_edit_that_misses_physics_keeps_the_world_and_the_bytes(self):
        problems = []
        data = self.non_host
        beat = cell(data, SUBSTEPS_CELL)
        if cell(data, "rewinds") != 0:
            problems.append("the non-host edit: rewinds reads %d, expected 0 (this edit reaches no physics, so the"
                            " world is kept and must not be rebuilt)" % cell(data, "rewinds"))
        if world_builds(data) != 1:
            problems.append("the non-host edit: the world was built %d time(s), expected 1 (a rebuild would run the"
                            " pre-roll again)" % world_builds(data))
        if cell(data, "world_edits_untouched") != 1 or cell(data, "world_edits_touched") != 0:
            problems.append("the non-host edit: the two edit cells read touched=%d untouched=%d, expected 0 and 1"
                            " (this run was asked for exactly one edit and it names a bone no rigid body hangs on)"
                            % (cell(data, "world_edits_touched"), cell(data, "world_edits_untouched")))
        jump = step_jump(data, EDIT_AT + 1)
        if jump != beat:
            problems.append("the non-host edit: the world's step count grows by %d between frame %d and frame %d,"
                            " expected %d (one beat, the substeps the world reports per frame): a pre-roll would"
                            " grow it by a whole pre-roll" % (jump, EDIT_AT, EDIT_AT + 1, beat))
        landed = poses(data, (EDIT_AT + 1, READ_FRAME))
        continuous = poses(self.non_host_continuous, (EDIT_AT + 1, READ_FRAME))
        if landed != continuous:
            problems.append("the non-host edit: the pose watermarks after the edit read %r while running the same key"
                            " continuously from the start frame reads %r (the frames after the edit are not the"
                            " frames of a continuous run)" % (landed, continuous))
        if digest(data, READ_FRAME) != digest(self.non_host_continuous, READ_FRAME):
            problems.append("the non-host edit: frame %d's content digest reads %r while the continuous run reads %r"
                            % (READ_FRAME, digest(data, READ_FRAME), digest(self.non_host_continuous, READ_FRAME)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T344] C: the kept world reads rewinds=0 world_builds=1 step_jump=%d and frames %d..%d are byte for"
              " byte the continuous run (%s)" % (jump, EDIT_AT + 1, READ_FRAME, str(digest(data, READ_FRAME))[:16]))

    def test_an_edit_that_hits_physics_still_rebuilds_and_the_bytes_are_the_same(self):
        problems = []
        data = self.host
        if cell(data, "rewinds") < 1:
            problems.append("the host edit: rewinds reads %d, expected at least 1 (a bone a rigid body hangs on is"
                            " exactly what the world cannot keep)" % cell(data, "rewinds"))
        if world_builds(data) < 2:
            problems.append("the host edit: the world was built %d time(s), expected at least 2 (the pre-roll runs"
                            " again)" % world_builds(data))
        if cell(data, "world_edits_touched") != 1 or cell(data, "world_edits_untouched") != 0:
            problems.append("the host edit: the two edit cells read touched=%d untouched=%d, expected 1 and 0"
                            % (cell(data, "world_edits_touched"), cell(data, "world_edits_untouched")))
        if digest(data, READ_FRAME) != digest(self.host_continuous, READ_FRAME):
            problems.append("the host edit: frame %d's content digest reads %r while the continuous run reads %r"
                            " (the rebuilt world did not reproduce the continuous run)"
                            % (READ_FRAME, digest(data, READ_FRAME), digest(self.host_continuous, READ_FRAME)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T344] D: the rebuilt arm reads rewinds=%d world_builds=%d and frame %d is byte for byte the"
              " continuous run (%s)" % (cell(data, "rewinds"), world_builds(data), READ_FRAME,
                                        str(digest(data, READ_FRAME))[:16]))


if __name__ == "__main__":
    unittest.main(verbosity=2)


