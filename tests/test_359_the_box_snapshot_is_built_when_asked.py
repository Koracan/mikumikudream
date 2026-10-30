#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：盒快照被点名才建，值一个字都不许变。

判什么（三件，外加一条反证的对照臂）：

一、实时预览那一趟不付盒快照。timeline dump 的 --play 与"退到起始帧"（世界因此重建一次）两趟里，
   产品的世界确实建起来了（physics_bodies 与 evaluations 都大于 0，重建那趟 rewinds=1），而
   box_snapshots / joint_geometry_builds / joint_geometry_reuses 三格都是 0。

二、被点名的那两趟把快照建出来，而且建的是同一份字节。physics_probe 收尾打印两行命名读数、bake 把起始
   姿态可行性写进 manifest：这两条出口各自在两臂之间（默认 / $MMDM_PHYSICS_EAGER_BOX_SNAPSHOT=1，即
   改前"每到一个点就建"的行为）逐字相同，探针那两行是产品的原始字节，bake 的 manifest 段按规范化渲染比。

三、同一次跑里关节静态几何只算一次：一次世界重建之后（注入臂让两个世界都被点名），快照建了四份而几何
   只算了一次、命中三次；干净臂建两份、算一次、命中一次。两臂都满足 geometry_builds=1 且
   reuses=snapshots-1。

期望值从哪来：0 与"点名之后不是 0"两边都不是随手写的常量——帧里的 0 由"探针在帧内没有点名、收尾才点名"
这一条产品自报的顺序给出，非 0 由同一趟的最终计数给出，几何那一格由"快照份数减一"给出。改前那一版
（票 10 开工前 HEAD 的构建）在同一 argv 上 frames[].box_snapshots=[2, 2, 2]，它的两行命名读数与本票之后
逐字相同（原始数据在票的 Report 里）——本文件的"逐字相同"那一半用两臂自己比，不用那个二进制。

判不了什么：不判关节几何缓存省了多少时间（本文件一格墙钟也没有）；不判"预览里没有别的地方偷偷点名"，
只判这三格；也不判快照在别的资产上取什么值——值不变只在 chain-hang 与 single-joint-pendulum 上比过。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

from physics_invariants_support import run_cli  # noqa: E402

TMP = tmp_root.tmp_dir("t359-box-snapshot-on-demand")

MODEL = os.path.join(ROOT, "assets", "fixtures", "chain-hang.pmx")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

FRAMES = 3
SUBSTEPS = 2
PREROLL = "2,3"
REBUILD_FRAMES = 4
REBUILD_AT = 1
PLAY = "0-6"
TAIL_FROM = 30

EAGER_ENV = "MMDM_PHYSICS_EAGER_BOX_SNAPSHOT"
CELLS = ("box_snapshots", "joint_geometry_builds", "joint_geometry_reuses")


def fresh(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def whole(data, key, label):
    value = (data or {}).get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: the product reports no whole number in %r (it reads %r); that cell is what this"
                             " criterion is about" % (label, key, value))
    return value


def arm_env(eager):
    return {EAGER_ENV: "1" if eager else None}


def probe(name, frames, *extra, eager=False):
    path = fresh(name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", "--model", MODEL, "--frames", str(frames), "--substeps", str(SUBSTEPS),
                   "--preroll", PREROLL, "--output", path, *extra, env=arm_env(eager))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def bake(name, eager=False):
    directory = fresh(name)
    manifest_path = os.path.join(directory, "manifest.json")
    if os.path.isfile(manifest_path):
        os.remove(manifest_path)
    proc = run_cli("bake", "--model", MODEL, "--output-dir", directory, "--start", "0", "--end", str(REBUILD_FRAMES),
                   "--physics", "on", "--profile", PROFILE, "--substeps", str(SUBSTEPS), "--preroll", PREROLL,
                   env=arm_env(eager))
    data = None
    with open(manifest_path, "rb") as handle:
        raw = handle.read()
    if raw:
        data = json.loads(raw.decode("utf-8"))
    return proc, data, raw


def dump(name, *extra, eager=False):
    path = fresh(name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, "--model", PENDULUM, "--motion", PENDULUM_MOTION, *extra,
                   env=arm_env(eager))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def named_lines(text):
    return [line.rstrip() for line in (text or "").splitlines() if "start pose feasibility" in line]


def frame_bytes(data):
    return [[frame.get("bodies"), frame.get("bones")] for frame in (data or {}).get("frames") or []]


def houses(proc, label):
    if proc.returncode != 0:
        raise AssertionError("%s failed (rc=%d):\n%s\n%s" % (label, proc.returncode, proc.stdout, proc.stderr))
    if "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s reported a failure:\n%s" % (label, proc.stdout))


def preview_problems(data, label):
    """The preview's own reading: a world stands there and nobody named a box reading, so nothing was built."""
    problems = []
    if data is None:
        return ["%s: the dump wrote no reading at all, so the three box cells could not be read" % label]
    if not whole(data, "physics_bodies", label):
        problems.append("%s: reads physics_bodies=%r, expected more than 0: this scene declares rigid bodies, so a"
                        " preview of it does build a physics world"
                        % (label, data.get("physics_bodies")))
    if not whole(data, "evaluations", label):
        problems.append("%s: reads evaluations=%r, expected more than 0: no frame was evaluated, so nothing about a"
                        " world's cost could have been read" % (label, data.get("evaluations")))
    for key in CELLS:
        value = whole(data, key, label)
        if value != 0:
            problems.append("%s: reads %s=%r, expected 0: a preview names no feasibility reading, so its world builds"
                            " no joint box snapshot and computes no joint geometry for one"
                            % (label, key, value))
    return problems


class TheBoxSnapshotIsBuiltOnlyWhenSomebodyAsks(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.play_proc, cls.play = dump("preview-play", "--play", PLAY)
        cls.rewind_proc, cls.rewind = dump("preview-rewind", "--scrub", "%d,0" % TAIL_FROM)
        cls.probe_proc, cls.probe = probe("asked", FRAMES)
        cls.bake_proc, cls.bake, cls.bake_bytes = bake("asked")
        rebuild = ("--inject_input_change", "profile-identity", "--inject_input_frame", str(REBUILD_AT))
        cls.rebuild_proc, cls.rebuild = probe("rebuild-clean", REBUILD_FRAMES, *rebuild)
        cls.eager_rebuild_proc, cls.eager_rebuild = probe("rebuild-eager", REBUILD_FRAMES, *rebuild, eager=True)
        cls.eager_probe_proc, cls.eager_probe = probe("asked-eager", FRAMES, eager=True)
        cls.eager_bake_proc, cls.eager_bake, cls.eager_bake_bytes = bake("asked-eager", eager=True)
        for label, proc in (("the preview of a play", cls.play_proc),
                            ("the preview of a rewind to the start frame", cls.rewind_proc),
                            ("the probe that is asked", cls.probe_proc), ("the bake that is asked", cls.bake_proc),
                            ("the probe rebuilt on new world inputs", cls.rebuild_proc),
                            ("the same rebuild with the snapshot built unconditionally", cls.eager_rebuild_proc),
                            ("the asked probe in the eager arm", cls.eager_probe_proc),
                            ("the asked bake in the eager arm", cls.eager_bake_proc)):
            houses(proc, label)

    def test_the_preview_builds_no_snapshot_at_all(self):
        self.assertGreater(whole(self.rewind, "rewinds", "the preview of a rewind"), 0,
                           "the preview that scrubs from frame %d back to frame 0 reports no rewind, so its world was"
                           " not rebuilt and the zero below would be about a preview that never paid the rebuild:\n%s"
                           % (TAIL_FROM, self.rewind_proc.stdout))
        problems = preview_problems(self.play, "the preview of a play")
        problems += preview_problems(self.rewind, "the preview of a rewind to the start frame")
        self.assertEqual(problems, [], "\n".join(problems))
        line = [row for row in (self.play_proc.stdout or "").splitlines() if "box_snapshots=" in row]
        self.assertEqual(len(line), 1, "the dump printed %d line(s) naming box_snapshots, expected 1:\n%s"
                                       % (len(line), self.play_proc.stdout))
        for key in CELLS:
            self.assertIn("%s=0" % key, line[0],
                          "the dump's own line reads %r and does not carry '%s=0' while its JSON says %r: the two"
                          " exits of one run must agree" % (line[0], key, self.play.get(key)))
        print("[T359] A: preview box cells %r (play) and %r (a rebuild, rewinds=%r) with physics_bodies=%r"
              % ([self.play.get(key) for key in CELLS], [self.rewind.get(key) for key in CELLS],
                 self.rewind.get("rewinds"), self.rewind.get("physics_bodies")))

    def test_the_asked_reading_is_built_and_the_frames_pay_nothing(self):
        frames = self.probe.get("frames") or []
        self.assertEqual(len(frames), FRAMES, "the asked probe sampled %d frame(s), expected %d" % (len(frames), FRAMES))
        cells = [frame.get("box_snapshots") for frame in frames]
        self.assertEqual(cells, [0] * FRAMES,
                         "the asked probe reads box_snapshots=%r on its frames, expected 0 on every one of them: the"
                         " probe names the reading once, when it writes its report, so no frame end has asked for it"
                         % (cells,))
        builds = self.probe.get("box_builds")
        self.assertIsInstance(builds, dict, "the asked probe carries no box_builds section (it reads %r): the build"
                                            " counts after the run are what this item is about, and %r would hide"
                                            " them" % (builds, builds))
        self.assertEqual([builds.get("snapshots"), builds.get("joint_geometry"), builds.get("joint_geometry_reuses")],
                         [2, 1, 1],
                         "the asked probe reads box_builds=%r, expected 2 snapshots (the pre-roll end and the visible"
                         " start frame), 1 joint geometry computed and 1 snapshot that reused it" % (builds,))
        self.assertEqual(len(named_lines(self.probe_proc.stdout)), 2,
                         "the asked probe printed %d named feasibility line(s), expected 2:\n%s"
                         % (len(named_lines(self.probe_proc.stdout)), self.probe_proc.stdout))
        line = [row for row in self.probe_proc.stdout.splitlines() if "box snapshots: built=" in row]
        self.assertEqual(len(line), 1, "the asked probe printed %d 'box snapshots: built=' line(s), expected 1:\n%s"
                                       % (len(line), self.probe_proc.stdout))
        self.assertIn("built=2", line[0], "the product's own line reads %r, and the JSON says 2 snapshots: the two"
                                          " exits of one run must agree" % (line[0],))
        self.assertIn("built=1 reused=1", line[0], "the product's own line reads %r, expected 'built=1 reused=1' for"
                                                   " the joint geometry" % (line[0],))
        feasibility = self.bake.get("start_pose_feasibility") or {}
        self.assertGreater((feasibility.get("preroll_end") or {}).get("translation", {}).get("judged", 0), 0,
                           "the manifest's start_pose_feasibility.preroll_end carries no judged joint (it reads %r):"
                           " the bake never asked for the reading" % (feasibility,))
        print("[T359] B: frames read box_snapshots=%r, then the report asks: box_builds=%r | %s"
              % (cells, builds, line[0].strip()))

    def test_one_geometry_per_assets_however_many_worlds_ask(self):
        clean = self.rebuild.get("box_builds") or {}
        eager = self.eager_rebuild.get("box_builds") or {}
        self.assertEqual([clean.get(key) for key in ("snapshots", "joint_geometry", "joint_geometry_reuses")],
                         [2, 1, 1],
                         "the probe rebuilt on new world inputs reads box_builds=%r, expected 2 snapshots, 1 geometry"
                         " and 1 reuse: only the world standing at the end is asked" % (clean,))
        self.assertEqual([eager.get(key) for key in ("snapshots", "joint_geometry", "joint_geometry_reuses")],
                         [4, 1, 3],
                         "the same run with the snapshot built unconditionally reads box_builds=%r, expected 4"
                         " snapshots (two worlds x two points), 1 geometry and 3 reuses: the rebuild must not compute"
                         " the joint geometry a second time" % (eager,))
        self.assertEqual(eager.get("snapshots", 0) - 1, eager.get("joint_geometry_reuses"),
                         "the eager arm reads box_builds=%r: every snapshot after the first must be a reuse" % (eager,))
        print("[T359] C: box_builds clean=%r eager(one rebuild)=%r" % (clean, eager))

    def test_the_two_arms_read_the_same_named_reading(self):
        self.assertEqual(named_lines(self.probe_proc.stdout), named_lines(self.eager_probe_proc.stdout),
                         "the named feasibility lines differ between the arm that builds the snapshot on demand and"
                         " the arm that builds it unconditionally:\n%s\n---\n%s"
                         % (self.probe_proc.stdout, self.eager_probe_proc.stdout))
        self.assertEqual(self.bake.get("start_pose_feasibility"), self.eager_bake.get("start_pose_feasibility"),
                         "the manifest's start_pose_feasibility differs between the two arms:\n%r\n---\n%r"
                         % (self.bake.get("start_pose_feasibility"), self.eager_bake.get("start_pose_feasibility")))
        self.assertEqual(self.bake_bytes, self.eager_bake_bytes,
                         "the two arms wrote a different manifest (%d vs %d byte(s)): the named reading is a contract"
                         " and the lazy build may only delay it, never change it"
                         % (len(self.bake_bytes or b""), len(self.eager_bake_bytes or b"")))
        self.assertEqual(frame_bytes(self.probe), frame_bytes(self.eager_probe),
                         "the two arms read different frame bytes (rigid bodies or bone rows): the injection is about"
                         " when the snapshot is built, not about what the world did")
        probe_builds = self.probe.get("box_builds") or {}
        self.assertEqual(probe_builds, self.eager_probe.get("box_builds"),
                         "the two arms read different box_builds (%r vs %r): both were asked, so both build two"
                         " snapshots out of one geometry" % (probe_builds, self.eager_probe.get("box_builds")))
        print("[T359] D: the two arms' named lines are the same %d line(s), the baked manifests are the same %d byte(s)"
              " and the frame bytes are the same" % (len(named_lines(self.probe_proc.stdout)), len(self.bake_bytes)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
