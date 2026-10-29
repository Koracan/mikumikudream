#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：世界只在必须换的时候才重建，而且那一次重建在读数里看得见。

快照让"往回退"不再重建世界，所以重建这一半只剩两条真路：世界输入变了（profile / 起始帧 / 模型或刚体都算它），
以及这张后退够不着任何快照（最早那份快照之前没有世界，所以退到起始帧永远属于这一条）。两条都判三件事：读数
点名了哪一条、它只发生一次、这一趟的字节仍然等于"从起始帧连续跑"。反证把这一条判断削弱（
$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT），世界不重建，同一帧的字节当场不同。

判不了什么：不判换 profile / 换模型那两条会话命令本身（它们起窗口进程，判在 test_115 与 test_111 上），
这里判的是它们共用的那一条规则：世界输入的水位变了就必须重建。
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

TMP = tmp_root.tmp_dir("t292-the-world-is-rebuilt-only-when-it-must-be")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

TAIL_FROM = 30
SEED_FRAME = 0
PLAY = "0-20"
INJECT_FRAME = 8

WEAKEN_ENV = "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT"
INJECT_ENV = "MMDM_TIMELINE_INJECT_WORLD_INPUT"
INJECT_FRAME_ENV = "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME"
INJECTIONS = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", WEAKEN_ENV, INJECT_ENV, INJECT_FRAME_ENV,
              "MMDM_PHYSICS_NO_INERTIA_UPDATE", "MMDM_PHYSICS_SNAPSHOT_NUDGE")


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


def timeline_dump(name, *argv, **kwargs):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    for injection in INJECTIONS:
        env.pop(injection, None)
    for key, value in (kwargs.pop("env", None) or {}).items():
        env[key] = value
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    proc = subprocess.run([cli_exe(), "timeline_dump", "--output", path, "--model", MODEL,
                           "--motion", MOTION, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=env)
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


def poses(data):
    return [sample.get("pose_sha256") for sample in data.get("requests") or []]


class TheWorldIsRebuiltOnlyWhenItMustBeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc_seed, cls.seed = timeline_dump("rewind-to-the-start-frame", "--no-frame-cache",
                                                "--scrub", "%d,%d" % (TAIL_FROM, SEED_FRAME),
                                                "--digest", str(SEED_FRAME))
        cls.proc_direct, cls.direct = timeline_dump("the-start-frame-alone", "--scrub", str(SEED_FRAME),
                                                    "--digest", str(SEED_FRAME))
        cls.proc_weak, cls.weak = timeline_dump("rewind-to-the-start-frame-weakened", "--no-frame-cache",
                                                "--scrub", "%d,%d" % (TAIL_FROM, SEED_FRAME),
                                                "--digest", str(SEED_FRAME),
                                                env={WEAKEN_ENV: "no-snapshot"})
        inject = {INJECT_ENV: "profile-identity", INJECT_FRAME_ENV: str(INJECT_FRAME)}
        cls.proc_control, cls.control = timeline_dump("inputs-control", "--play", PLAY)
        cls.proc_injected, cls.injected = timeline_dump("inputs-changed", "--play", PLAY, env=inject)
        cls.proc_injected_weak, cls.injected_weak = timeline_dump(
            "inputs-changed-weakened", "--play", PLAY,
            env=dict(inject, **{WEAKEN_ENV: "world-inputs-changed"}))
        for label, proc, data in (("the rewind to the start frame", cls.proc_seed, cls.seed),
                                  ("the start frame alone", cls.proc_direct, cls.direct),
                                  ("the weakened rewind", cls.proc_weak, cls.weak),
                                  ("the control run", cls.proc_control, cls.control),
                                  ("the changed-world-inputs run", cls.proc_injected, cls.injected),
                                  ("the weakened world-inputs run", cls.proc_injected_weak,
                                   cls.injected_weak)):
            if proc.returncode != 0 or data is None or not data.get("ok"):
                raise AssertionError("%s did not conclude: rc=%r\n%s\n%s"
                                     % (label, proc.returncode, proc.stdout, proc.stderr))
        print("[T292] rewind to the start frame: reasons=%s rewinds=%d evaluations=%d digest %s vs %s"
              % ([s.get("world_rebuild_reason") for s in cls.seed["requests"]], cls.seed["rewinds"],
                 cls.seed["evaluations"], str(digest_of(cls.seed, SEED_FRAME))[:16],
                 str(digest_of(cls.direct, SEED_FRAME))[:16]))
        print("[T292] changed world inputs: reasons=%s rewinds=%d | weakened reasons=%s rewinds=%d"
              % ([s.get("world_rebuild_reason") for s in cls.injected["requests"]], cls.injected["rewinds"],
                 [s.get("world_rebuild_reason") for s in cls.injected_weak["requests"]],
                 cls.injected_weak["rewinds"]))

    def test_a_rewind_that_reaches_no_snapshot_rebuilds_the_world_once_and_says_so(self):
        last = self.seed["requests"][-1]
        self.assertEqual(last["frame"], SEED_FRAME, last)
        self.assertEqual(last["world_rebuild_reason"], "no-snapshot", last)
        self.assertTrue(last["rewound"], "the request does not report the rebuild: %r" % (last,))
        self.assertEqual(last["world_restored_frame"], -1, last)
        self.assertEqual(self.seed["rewinds"], 1,
                         "the world was not rebuilt exactly once (%d): %r"
                         % (self.seed["rewinds"], self.seed.get("log")))
        self.assertEqual(digest_of(self.seed, SEED_FRAME), digest_of(self.direct, SEED_FRAME),
                         "the rebuilt world did not reproduce the start frame bit for bit")
        landed, alone = sample_at(self.seed, SEED_FRAME), sample_at(self.direct, SEED_FRAME)
        for cell in ("world_inputs_digest", "world_steps", "world_steps_at_frame_begin", "world_substeps",
                     "physics_advanced"):
            self.assertEqual(landed.get(cell), alone.get(cell),
                             "%s reads %r after the rebuild while the start frame alone reads %r"
                             % (cell, landed.get(cell), alone.get(cell)))

    def test_weakening_that_judgment_leaves_the_world_on_its_old_history_and_goes_red(self):
        last = self.weak["requests"][-1]
        self.assertEqual(last["world_rebuild_reason"], "none",
                         "weakening the no-snapshot judgment still rebuilt the world: %r" % (last,))
        self.assertEqual(self.weak["rewinds"], 0, self.weak.get("log"))
        self.assertNotEqual(digest_of(self.weak, SEED_FRAME), digest_of(self.direct, SEED_FRAME),
                            "weakening the no-snapshot judgment still reproduced the start frame: the world was"
                            " rebuilt after all, so the criterion cannot see the weakening")

    def test_a_changed_world_input_rebuilds_the_world_once_and_the_readings_name_it(self):
        reasons = [sample.get("world_rebuild_reason") for sample in self.injected["requests"]]
        self.assertEqual(reasons[INJECT_FRAME], "world-inputs-changed", reasons)
        self.assertEqual(reasons[:INJECT_FRAME], ["none"] * INJECT_FRAME,
                         "the world was rebuilt before the frame the changed input lands on: %r" % (reasons,))
        self.assertEqual(self.injected["rewinds"], 1,
                         "the world was rebuilt %d time(s) for one changed world input: %r"
                         % (self.injected["rewinds"], self.injected.get("log")))
        self.assertEqual(poses(self.injected)[:INJECT_FRAME], poses(self.control)[:INJECT_FRAME],
                         "the frames before the changed input already differ: the injection is not the only thing"
                         " that moved")

    def test_weakening_the_world_inputs_judgment_is_red(self):
        reasons = [sample.get("world_rebuild_reason") for sample in self.injected_weak["requests"]]
        self.assertEqual(reasons, ["none"] * len(reasons),
                         "weakening the world-input judgment still rebuilt the world: %r" % (reasons,))
        self.assertEqual(self.injected_weak["rewinds"], 0, self.injected_weak.get("log"))
        self.assertEqual(poses(self.injected_weak), poses(self.control),
                         "weakening the world-input judgment changed the bytes: the world was rebuilt after all, so"
                         " the criterion cannot see the weakening")

    def test_no_restore_happens_without_a_rewind(self):
        for label, data in (("the control run", self.control), ("the start frame alone", self.direct),
                            ("the changed-world-inputs run", self.injected)):
            self.assertEqual(data["world_restores"], 0,
                             "%s restored a snapshot although it never went backwards: %r" % (label, data))
            self.assertEqual(data["world_replayed_frames"], 0, label)
            self.assertGreater(data["world_snapshots"], 0,
                               "%s kept no snapshot at all: the world stopped remembering where it was (%r)"
                               % (label, data["world_snapshots"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
