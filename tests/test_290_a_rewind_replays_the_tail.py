#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：导出预览的后退不再逐帧重放，它把世界放回最近的一份快照、只重放尾段。

判的是三格产品自报读数与一条产物的字节：这一次后退恢复了哪一份快照、重放了几帧、世界自己那几格账，以及
同一帧的骨世界矩阵（点名摘要里的 world 那一份）与"从起始帧连续跑到那一帧"逐位相同。钟一个都不取。

票 11：两条反证开关（$MMDM_PHYSICS_NO_INERTIA_UPDATE / $MMDM_PHYSICS_SNAPSHOT_NUDGE）从产品里删了。它们原来是
"把放回去的世界故意写坏一格"，好让产品自己的兜底（发现尾段重现不出那一帧 → 丢掉世界、从起始帧重跑、点名
snapshot-mismatch）跑出来。从外面伪造不出"放回去的世界坏了一格"这件事（那一步是产品自己的），所以那两条臂连
正控一起删掉；今天没人拦的是"兜底真的会叫"—— 这一条写在票 11 的 Report 里。

判不了什么：不判内存常驻一份世界的代价（没有一格读数说它占多少），不判超过一条快照间隔之外的规模，也不判
"销毁重建再灌状态"那条路（0032 已给出归因），不判"一份放回去的快照坏了一格时兜底会不会叫"。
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

TMP = tmp_root.tmp_dir("t290-a-rewind-replays-the-tail")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

END_FRAME = 120
TAIL_FROM = 95
BACKWARDS_TO = 90
FORWARD_TO = 100

# 这两条调制是判据的自变量：这一趟必须从没有注入出发
INJECT_ENV = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT",
              "MMDM_TIMELINE_WORLD_INPUT_FROM_ENV", "MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME")

WORLD_ACCOUNT = ("world_inputs_digest", "world_steps", "world_steps_at_frame_begin", "world_substeps",
                 "physics_advanced")


def cli_exe():
    explicit = os.environ.get("MMDM_EXE")
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$MMDM_EXE was given explicitly but it is not a file: %s (an explicit value that"
                             " points at nothing is a red)" % explicit)
    if os.path.isfile(CLI):
        return CLI
    raise unittest.SkipTest(
        "%s is missing (this criterion runs the command line timeline_dump).\n"
        "     candidates searched (in order):\n"
        "       1) $MMDM_EXE -> %s\n"
        "       2) %s -> missing\n"
        "     how to complete it: mise run build" % (CLI, "<not set>", CLI))


def run_cli(*argv, **kwargs):
    env = dict(os.environ)
    for name in INJECT_ENV:
        env.pop(name, None)
    for name, value in (kwargs.pop("env", None) or {}).items():
        env[name] = value
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def timeline_dump(name, *argv, **kwargs):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
                   "--end", str(END_FRAME), *argv, env=kwargs.pop("env", None))
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def digest_of(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


def sample_at(data, frame):
    for sample in data.get("requests") or []:
        if sample.get("frame") == frame:
            return sample
    return {}


def named(label, value):
    return "%s: %r" % (label, value)


class ARewindReplaysTheTailTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc_straight, cls.straight = timeline_dump("straight", "--scrub", str(FORWARD_TO),
                                                        "--digest", str(FORWARD_TO))
        cls.proc_direct, cls.direct = timeline_dump("direct", "--scrub", str(BACKWARDS_TO),
                                                    "--digest", str(BACKWARDS_TO))
        cls.proc_rewind, cls.rewind = timeline_dump("rewind", "--no-frame-cache", "--scrub",
                                                    "%d,%d,%d" % (TAIL_FROM, BACKWARDS_TO, FORWARD_TO),
                                                    "--digest", "%d,%d" % (BACKWARDS_TO, FORWARD_TO))
        cls.proc_off, cls.off = timeline_dump("snapshots-off", "--no-frame-cache", "--world-snapshots=off",
                                              "--scrub", "%d,%d,%d" % (TAIL_FROM, BACKWARDS_TO, FORWARD_TO),
                                              "--digest", "%d,%d" % (BACKWARDS_TO, FORWARD_TO))
        for label, proc, data in (("the continuous run", cls.proc_straight, cls.straight),
                                  ("the direct scrub", cls.proc_direct, cls.direct),
                                  ("the rewind", cls.proc_rewind, cls.rewind),
                                  ("the rewind with the snapshots off", cls.proc_off, cls.off)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not conclude: rc=%r\n%s\n%s"
                                     % (label, proc.returncode, proc.stdout, proc.stderr))
            if not data.get("ok"):
                raise AssertionError("%s did not hold up: %s" % (label, data.get("error")))
        print("[T290] the rewind: restored=%s replayed=%s evaluations=%d rewinds=%d snapshots=%d every=%d"
              % ([s.get("world_restored_frame") for s in cls.rewind["requests"]],
                 [s.get("world_replayed") for s in cls.rewind["requests"]], cls.rewind["evaluations"],
                 cls.rewind["rewinds"], cls.rewind["world_snapshots"], cls.rewind["world_snapshot_interval"]))
        print("[T290] the same run with the snapshots off: evaluations=%d rewinds=%d"
              % (cls.off["evaluations"], cls.off["rewinds"]))

    def test_the_backwards_scrub_replays_the_tail_and_not_the_depth(self):
        last = sample_at(self.rewind, BACKWARDS_TO)
        self.assertEqual(self.rewind["rewinds"], 0,
                         "the backwards scrub discarded the world: %r" % (self.rewind.get("log"),))
        self.assertFalse(last.get("rewound"), last)
        self.assertEqual(last.get("world_rebuild_reason"), "none", last)
        self.assertGreaterEqual(last.get("world_restored_frame"), 0,
                                "the rewind named no snapshot: %r" % (last,))
        self.assertEqual(last["world_restored_frame"] + last["world_replayed"], BACKWARDS_TO,
                         "the replay did not start right after the snapshot: %r" % (last,))
        self.assertLessEqual(last["world_replayed"], self.rewind["world_snapshot_interval"],
                             "the replayed tail is longer than one snapshot interval: %r" % (last,))
        self.assertLess(last["world_replayed"], BACKWARDS_TO,
                        "the rewind replayed the whole depth again: %r" % (last,))
        tail = sample_at(self.rewind, TAIL_FROM)
        self.assertEqual(last["evaluations"] - tail["evaluations"], last["world_replayed"],
                         "the frames this rewind evaluated are not the tail it says it replayed: %r" % (last,))
        forward = sample_at(self.rewind, FORWARD_TO)
        self.assertEqual(forward["world_restored_frame"], -1,
                         "a forward step put the world back on a snapshot: %r" % (forward,))
        self.assertEqual(forward["world_replayed"], 0, forward)
        self.assertEqual(forward["evaluations"] - last["evaluations"], FORWARD_TO - BACKWARDS_TO,
                         "the way back to frame %d evaluated %d frame(s) instead of the %d frames between the two:"
                         " %r" % (FORWARD_TO, forward["evaluations"] - last["evaluations"],
                                  FORWARD_TO - BACKWARDS_TO, forward))
        self.assertLess(self.rewind["evaluations"], self.off["evaluations"],
                        "the snapshot run evaluated as many frames as the run with the snapshots off (%d vs %d):"
                        " the tail did not get shorter" % (self.rewind["evaluations"], self.off["evaluations"]))
        self.assertGreater(self.rewind["world_snapshots"], 0, self.rewind)

    def test_the_frame_it_lands_on_is_the_frame_of_the_continuous_run_bit_for_bit(self):
        self.assertEqual(digest_of(self.rewind, FORWARD_TO), digest_of(self.straight, FORWARD_TO),
                         "the frame the rewind landed on is not the frame the continuous run produces"
                         " (the whole-model digest covers the bone world matrices):\n rewind %s\n continuous %s"
                         % (digest_of(self.rewind, FORWARD_TO), digest_of(self.straight, FORWARD_TO)))
        self.assertEqual(sample_at(self.rewind, FORWARD_TO)["pose_sha256"],
                         sample_at(self.straight, FORWARD_TO)["pose_sha256"],
                         "the pose watermark of that frame differs from the continuous run's")
        self.assertEqual(digest_of(self.rewind, BACKWARDS_TO), digest_of(self.direct, BACKWARDS_TO),
                         "the frame the rewind put the world back on is not the frame of a direct scrub")
        self.assertFalse(sample_at(self.rewind, FORWARD_TO)["frame_mismatch"],
                         "the same frame came out with another watermark after the rewind")
        self.assertFalse(sample_at(self.rewind, BACKWARDS_TO)["frame_mismatch"],
                         "the same frame came out with another watermark after the rewind")

    def test_the_worlds_own_account_matches_cell_by_cell(self):
        landed = sample_at(self.rewind, FORWARD_TO)
        continuous = sample_at(self.straight, FORWARD_TO)
        problems = []
        for cell in WORLD_ACCOUNT:
            if landed.get(cell) != continuous.get(cell):
                problems.append("%s: the rewind's world reads %r while the continuous run's reads %r"
                                % (cell, landed.get(cell), continuous.get(cell)))
        if self.rewind["world_inputs_digest"] != self.straight["world_inputs_digest"]:
            problems.append("world_inputs_digest: the run-level cells differ (%r vs %r)"
                            % (self.rewind["world_inputs_digest"], self.straight["world_inputs_digest"]))
        if self.rewind["world_steps"] != self.straight["world_steps"]:
            problems.append("world_steps: the run-level cells differ (%r vs %r)"
                            % (self.rewind["world_steps"], self.straight["world_steps"]))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(landed.get("physics_advanced"),
                        "the frame the rewind landed on did not advance the world: %r" % (landed,))

    def test_turning_the_snapshots_off_changes_the_account_and_not_the_bytes(self):
        self.assertEqual(self.off["world_snapshots"], 0, self.off)
        self.assertEqual(self.off["world_snapshot_interval"], 0, self.off)
        self.assertEqual(digest_of(self.off, FORWARD_TO), digest_of(self.straight, FORWARD_TO),
                         "turning the snapshots off changed the bytes of the frame: the switch is not an account"
                         " switch any more")
        self.assertGreater(self.off["rewinds"], 0,
                           "the run with the snapshots off did not rebuild the world on the backwards scrub:"
                           " the two arms are not the two rewinds this criterion compares")


if __name__ == "__main__":
    unittest.main(verbosity=2)
