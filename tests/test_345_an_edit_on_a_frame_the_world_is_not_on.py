#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：编辑落在世界不在的那一帧，世界只把那一帧重算一遍。

闭包认的第三种牵连是"键与当前世界的关系"：一个键落在世界已经走过的那一帧之后，世界还没有走到它，
于是它还不必把世界丢掉；世界走到那一帧之后才照着它续走。这一条判两件事与一条分账：

一、键落在世界前面（站在第 3 帧写第 7 帧的键，而那根骨在第 3 帧自己有一个键，所以第 3 帧以前的一
   个采样点都没有被这个键动过）：世界不重建（rewinds 是 0、世界只建起来一次）、不重跑预滚（下一拍
   只长一拍），世界照常一拍一拍往前走。
二、编辑落在会话站着的那一帧上（键就写在第 3 帧）：世界留住，世界一步都没有多走，而那一帧被重算并
   重新发布——那一帧的五格画面字节（骨、世界、局部、顶点、法线）是"把这个键从一开始就写进动作"那一份。
三、"触到/没触到"两格是编辑的分账：一趟只被点名要一个键，两格之和就是 1；两个格子在这一条里都非 0
   （票 01 的起点是另一格恒 0）。

期望值从哪来：世界建起来几次由产品自己那一条读数（physics_bodies 与 report_builds.bodies）回答，
"一拍"由 world_substeps 回答，字节那一半的对照臂由产品自己的 motion_set_key 写出来的那份动作回答。

判不了什么：
- 不判"键落在世界后面就安全"这一条的边界：采样是插值，一个键会改动它前后两段之内的帧；闭包只认
  "这根骨在这个键之前还有一个键、而那个键不早于世界走过的那一帧"，本模块判的就是这一支。
- 不判两个模型的刚体互相碰撞的那一条牵连（不在闭包里）。
- 编辑落在世界站着的那一帧上时，那一帧姿态通道（内容摘要的第六格）不在比较里：通道是物理写回的
  输入，重新发布这一帧的那条路不重写它（手势覆盖那条路同一个形状），所以它读的仍是这一帧第一次算出来
  的那一份。能读的是另外五格与它之后每一帧的摘要。
- 不判时长：这一条一格墙钟也没有。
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

TMP = tmp_root.tmp_dir("t345-an-edit-on-a-frame-the-world-is-not-on")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#  骨表 0 全ての親 / 1 支点（follow-bone 刚体挂在它身上）/ 2 棒（physics 刚体挂在它身上）/ 3 先端。
HOST_BONE = "支点"
NON_HOST_BONE = "先端"
EDIT_AT = 3
AHEAD_KEY_FRAME = 7
NON_HOST_SHIFT = (0.1, 0.2, 0.3)
HOST_SHIFT = (0.0, 0.0, 0.2)
STEPS_UP_TO = "0,1,2,3,4,5"
STAND_ON_IT = "0,1,2,3"
READ_FRAME = 3
INJECTIONS = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT",
              "MMDM_TIMELINE_INJECT_WORLD_INPUT", "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME",
              "MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD", "MMDM_PHYSICS_ALL_BONES")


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
    out = work(name, ".vmd")
    proc = subprocess.run([cli_exe(), "motion_set_key", "--model", MODEL, "--motion", MOTION, "--bone", bone,
                           "--frame", str(EDIT_AT), "--translation", shift_text(shift), "--output", out],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=environment())
    if proc.returncode != 0 or not os.path.isfile(out):
        raise AssertionError("the continuous arm's motion could not be written (rc=%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    return out


def dump(name, motion, frames, *argv, **kwargs):
    env = environment(**(kwargs.pop("env", None) or {}))
    if kwargs:
        raise TypeError("dump got surplus keyword arguments: %r" % (kwargs,))
    path = work(name, ".json")
    proc = subprocess.run([cli_exe(), "timeline_dump", "--model", MODEL, "--motion", motion, "--scrub", frames,
                           "--digest", str(READ_FRAME), "--output", path, *argv],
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
    bodies = cell(data, "physics_bodies")
    built = (data.get("report_builds") or {}).get("bodies")
    if not isinstance(built, int) or isinstance(built, bool) or bodies <= 0:
        raise AssertionError("this reading cannot answer how many times the world was built "
                             "(report_builds.bodies=%r, physics_bodies=%r)" % (built, data.get("physics_bodies")))
    return built // bodies


def at(data, frame):
    """站在那一帧上的那几条请求，按它们出现的次序。"""
    return [sample for sample in data.get("requests") or [] if sample.get("frame") == frame]


def digest(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


def picture_cells(data, frame):
    """这一帧那六格里的五格：骨、世界、局部、顶点、法线（姿态通道那一格不在里面，见"判不了什么"）。"""
    for sample in data.get("requests") or []:
        if sample.get("frame") == frame and sample.get("frames"):
            return sample["frames"]
    raise AssertionError("frame %d of this reading carries no content digest (it reads %r)"
                         % (frame, [sample.get("frame") for sample in data.get("requests") or []]))


class TheEditAheadOfTheWorld(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.keyed_motion = motion_with_the_key("host-keyed-at-three", HOST_BONE, (0.0, 0.0, 0.05))
        cls.ahead = dump("key-ahead", cls.keyed_motion, STEPS_UP_TO, "--edit-key",
                         "%d:%d:%s:%s" % (EDIT_AT, AHEAD_KEY_FRAME, HOST_BONE, shift_text(HOST_SHIFT)))
        cls.without = dump("key-ahead-without-the-edit", cls.keyed_motion, STEPS_UP_TO)
        print("[T345] A: key at frame %d while standing on frame %d -> touched=%d untouched=%d rewinds=%d"
              " world_builds=%d steps=%r"
              % (AHEAD_KEY_FRAME, EDIT_AT, cell(cls.ahead, "world_edits_touched"),
                 cell(cls.ahead, "world_edits_untouched"), cell(cls.ahead, "rewinds"), world_builds(cls.ahead),
                 [(sample["frame"], sample["world_steps"]) for sample in cls.ahead["requests"]]))

    def test_a_key_the_world_has_not_reached_keeps_the_world(self):
        problems = []
        data = self.ahead
        if cell(data, "world_edits_untouched") != 1 or cell(data, "world_edits_touched") != 0:
            problems.append("the key ahead of the world: the two edit cells read touched=%d untouched=%d, expected 0"
                            " and 1 (the world has not walked that frame yet, so the key is still to come)"
                            % (cell(data, "world_edits_touched"), cell(data, "world_edits_untouched")))
        if cell(data, "rewinds") != 0:
            problems.append("the key ahead of the world: rewinds reads %d, expected 0" % cell(data, "rewinds"))
        if world_builds(data) != 1:
            problems.append("the key ahead of the world: the world was built %d time(s), expected 1" % world_builds(data))
        steps = [(sample["frame"], sample["world_steps"]) for sample in data["requests"]]
        beats = cell(data, "world_substeps")
        for index in range(1, len(steps)):
            if steps[index][1] - steps[index - 1][1] != beats:
                problems.append("the key ahead of the world: the step count reads %r, expected every frame to add"
                                " exactly one beat (%d): the world did not carry on from where it stood"
                                % (steps, beats))
                break
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T345] B: rewinds=0 world_builds=1 and every frame added one beat (%d), so the world carried on from"
              " where it stood" % beats)

    def test_a_key_the_world_has_not_reached_moves_no_frame_the_world_has_walked(self):
        walked = range(0, EDIT_AT + 1)
        here = [(sample["frame"], sample.get("pose_sha256")) for sample in self.ahead["requests"]
                if sample["frame"] in walked]
        there = [(sample["frame"], sample.get("pose_sha256")) for sample in self.without["requests"]
                 if sample["frame"] in walked]
        self.assertEqual(here, there,
                         "the run whose key lands ahead of the world does not hand out the same pose watermarks for"
                         " the frames the world had already walked as the same run without that edit: a key the world"
                         " has not reached changed a frame it has")
        print("[T345] C: frames %d..%d are byte for byte the same as the run without that edit"
              % (0, EDIT_AT))


class TheFrameTheEditLandsOnIsPublishedAgain(unittest.TestCase):
    """编辑落在会话站着的那一帧上：世界留住，那一帧重算并重新发布。"""

    @classmethod
    def setUpClass(cls):
        cls.continuous_motion = motion_with_the_key("non-host-continuous", NON_HOST_BONE, NON_HOST_SHIFT)
        cls.edited = dump("standing-on-the-edit", MOTION, STAND_ON_IT, "--edit-key",
                          "%d:%d:%s:%s" % (EDIT_AT, EDIT_AT, NON_HOST_BONE, shift_text(NON_HOST_SHIFT)))
        cls.without = dump("standing-on-the-edit-without-the-edit", MOTION, STAND_ON_IT)
        cls.continuous = dump("standing-on-the-edit-continuous", cls.continuous_motion, STAND_ON_IT)
        print("[T345] D: the frame the edit lands on: rewinds=%d world_builds=%d steps=%r digest=%s (continuous %s)"
              % (cell(cls.edited, "rewinds"), world_builds(cls.edited),
                 [(sample["frame"], sample["world_steps"]) for sample in cls.edited["requests"]],
                 str(digest(cls.edited, READ_FRAME))[:16], str(digest(cls.continuous, READ_FRAME))[:16]))

    def test_the_edited_frame_is_published_again_without_the_world_taking_a_step(self):
        stood = at(self.edited, READ_FRAME)
        plain = at(self.without, READ_FRAME)
        if not stood or not plain:
            raise AssertionError("this run does not stand on frame %d (it reads %r)"
                                 % (READ_FRAME, [sample["frame"] for sample in self.edited["requests"]]))
        self.assertEqual(cell(self.edited, "rewinds"), 0,
                         "rewinds reads %d after an edit that reaches no physics"
                         % cell(self.edited, "rewinds"))
        self.assertEqual(world_builds(self.edited), world_builds(self.without),
                         "the world was built %d time(s) after the edit while the same run without the edit builds"
                         " it %d time(s)" % (world_builds(self.edited), world_builds(self.without)))
        self.assertEqual(stood[-1].get("world_steps"), plain[-1].get("world_steps"),
                         "frame %d reads %r world step(s) while the same run without that edit reads %r: publishing"
                         " the frame again took the world a step it did not need"
                         % (READ_FRAME, [sample.get("world_steps") for sample in stood],
                            [sample.get("world_steps") for sample in plain]))
        pictures = ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256", "normal_sha256")
        here = picture_cells(self.edited, READ_FRAME)
        there = picture_cells(self.continuous, READ_FRAME)
        for name in pictures:
            if here.get(name) != there.get(name):
                raise AssertionError("the frame the edit lands on reads %s=%r while the same key written into the"
                                     " motion from the start reads %r: the frame was not published again from the kept"
                                     " world" % (name, here.get(name), there.get(name)))
        print("[T345] E: frame %d was published again from the kept world (same step count, no rebuild) and its five"
              " picture cells are the continuous run's" % READ_FRAME)


class TheTwoCellsPartitionTheEdits(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.non_host = dump("partition-non-host", MOTION, STEPS_UP_TO, "--edit-key",
                            "%d:%d:%s:%s" % (EDIT_AT, EDIT_AT, NON_HOST_BONE, shift_text(NON_HOST_SHIFT)))
        cls.host = dump("partition-host", MOTION, STEPS_UP_TO, "--edit-key",
                        "%d:%d:%s:%s" % (EDIT_AT, EDIT_AT, HOST_BONE, shift_text(HOST_SHIFT)))
        cls.no_edit = dump("partition-no-edit", MOTION, STEPS_UP_TO)
        cls.cells = {
            "the non-host edit": (cell(cls.non_host, "world_edits_touched"),
                                  cell(cls.non_host, "world_edits_untouched")),
            "the host edit": (cell(cls.host, "world_edits_touched"), cell(cls.host, "world_edits_untouched")),
            "the run that was asked for no edit": (cell(cls.no_edit, "world_edits_touched"),
                                                   cell(cls.no_edit, "world_edits_untouched")),
        }
        print("[T345] F: the two cells per arm: %r" % (cls.cells,))

    def test_the_two_cells_partition_the_edits(self):
        problems = []
        for name, (touched, untouched) in self.cells.items():
            expected = 0 if name.endswith("no edit") else 1
            if touched + untouched != expected:
                problems.append("%s: the two cells read touched=%d untouched=%d and sum to %d, expected %d (this run"
                                " was asked for %d edit(s))"
                                % (name, touched, untouched, touched + untouched, expected, expected))
        seen = {cell for pair in self.cells.values() for cell in pair}
        if len(seen) != 2 or 0 not in seen:
            problems.append("the arms of this criterion do not show both cells moving and both staying still"
                            " (they read %r): one cell that never moves is the starting point, not a reading"
                            % (sorted(seen),))
        if sum(pair[0] for pair in self.cells.values()) != 1 or sum(pair[1] for pair in self.cells.values()) != 1:
            problems.append("over the three arms the cells read %r: expected exactly one edit on each side (both"
                            " cells have to be non-zero)" % (self.cells,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T345] G: each arm's two cells sum to its edit count, and both cells move (one edit each way)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
