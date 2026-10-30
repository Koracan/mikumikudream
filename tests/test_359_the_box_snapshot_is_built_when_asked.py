#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：盒快照被点名才建，值一个字都不许变。

判什么（两件，外加一条判据这一侧的反证）：

一、实时预览那一趟不付盒快照。timeline dump 的 --play 与"退到起始帧"（世界因此重建一次）两趟里，
   产品的世界确实建起来了（physics_bodies 与 evaluations 都大于 0，重建那趟 rewinds=1），而
   box_snapshots / joint_geometry_builds / joint_geometry_reuses 三格都是 0。

二、被点名的那两趟把快照建出来：physics_probe 收尾打印两行命名读数、bake 把起始姿态可行性写进 manifest。
   探针那一趟读 box_builds = 2 份快照、1 次静态几何、1 次复用，而且每一帧里的 box_snapshots 都是 0
   —— 帧内没有人点名，收尾才点名；产品自己打的那一行与 JSON 说同一个数。

反证在 test_360：把预览那一格在内存里改坏，第一条必红。第二条的反证是本文件的
test_a_build_count_that_moves_is_red：把探针读数里的那几个构建数改坏，第二条的同一句判词必红。

期望值从哪来：0 与"点名之后不是 0"两边都不是随手写的常量——帧里的 0 由"探针在帧内没有点名、收尾才点名"
这一条产品自报的顺序给出，非 0 由同一趟的最终计数给出，几何那一格由"快照份数减一"给出。

判不了什么：不判关节几何缓存省了多少时间（本文件一格墙钟也没有）；不判快照在别的资产上取什么值——值不变
只在 chain-hang 与 single-joint-pendulum 上比过；票 01 删掉了"每到一个点就建"那条注入之后，"按需建出来的
命名读数与逐点建出来的一模一样"和"两个世界共用一次静态几何"这两句话没有第二臂可跑，它们不再由本文件判。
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
PLAY = "0-6"
TAIL_FROM = 30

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


def probe(name, frames, *extra):
    path = fresh(name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", "--model", MODEL, "--frames", str(frames), "--substeps", str(SUBSTEPS),
                   "--preroll", PREROLL, "--output", path, *extra)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def bake(name):
    directory = fresh(name)
    manifest_path = os.path.join(directory, "manifest.json")
    if os.path.isfile(manifest_path):
        os.remove(manifest_path)
    proc = run_cli("bake", "--model", MODEL, "--output-dir", directory, "--start", "0", "--end", str(REBUILD_FRAMES),
                   "--physics", "on", "--profile", PROFILE, "--substeps", str(SUBSTEPS), "--preroll", PREROLL)
    data = None
    with open(manifest_path, "rb") as handle:
        raw = handle.read()
    if raw:
        data = json.loads(raw.decode("utf-8"))
    return proc, data, raw


def dump(name, *extra):
    path = fresh(name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, "--model", PENDULUM, "--motion", PENDULUM_MOTION, *extra)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def named_lines(text):
    return [line.rstrip() for line in (text or "").splitlines() if "start pose feasibility" in line]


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


def asked_problems(proc, data, label="the asked probe"):
    """The second item's reading: 0 on every driven frame, then 2 snapshots out of one geometry when asked."""
    problems = []
    frames = (data or {}).get("frames") or []
    if len(frames) != FRAMES:
        problems.append("%s: sampled %d frame(s), expected %d" % (label, len(frames), FRAMES))
    cells = [frame.get("box_snapshots") for frame in frames]
    if cells != [0] * FRAMES:
        problems.append("%s: reads box_snapshots=%r on its frames, expected 0 on every one of them: the probe names"
                        " the reading once, when it writes its report, so no frame end has asked for it"
                        % (label, cells))
    builds = (data or {}).get("box_builds")
    if not isinstance(builds, dict):
        problems.append("%s: carries no box_builds section (it reads %r): the build counts after the run are what"
                        " this item is about" % (label, builds))
        return problems
    got = [builds.get("snapshots"), builds.get("joint_geometry"), builds.get("joint_geometry_reuses")]
    if got != [2, 1, 1]:
        problems.append("%s: reads box_builds=%r, expected 2 snapshots (the pre-roll end and the visible start"
                        " frame), 1 joint geometry computed and 1 snapshot that reused it: got %r"
                        % (label, builds, got))
    lines = named_lines((proc.stdout if proc is not None else ""))
    if len(lines) != 2:
        problems.append("%s: printed %d named feasibility line(s), expected 2" % (label, len(lines)))
    out = [row for row in (proc.stdout if proc is not None else "").splitlines() if "box snapshots: built=" in row]
    if len(out) != 1:
        problems.append("%s: printed %d 'box snapshots: built=' line(s), expected 1" % (label, len(out)))
    else:
        if "built=2" not in out[0]:
            problems.append("%s: the product's own line reads %r, and the JSON says %r snapshots: the two exits of"
                            " one run must agree" % (label, out[0], builds.get("snapshots")))
        if "built=1 reused=1" not in out[0]:
            problems.append("%s: the product's own line reads %r, expected 'built=1 reused=1' for the joint geometry"
                            % (label, out[0]))
    return problems


class TheBoxSnapshotIsBuiltOnlyWhenSomebodyAsks(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.play_proc, cls.play = dump("preview-play", "--play", PLAY)
        cls.rewind_proc, cls.rewind = dump("preview-rewind", "--scrub", "%d,0" % TAIL_FROM)
        cls.probe_proc, cls.probe = probe("asked", FRAMES)
        cls.bake_proc, cls.bake, cls.bake_bytes = bake("asked")
        for label, proc in (("the preview of a play", cls.play_proc),
                            ("the preview of a rewind to the start frame", cls.rewind_proc),
                            ("the probe that is asked", cls.probe_proc), ("the bake that is asked", cls.bake_proc)):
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
        problems = asked_problems(self.probe_proc, self.probe)
        self.assertEqual(problems, [], "\n".join(problems))
        cells = [frame.get("box_snapshots") for frame in self.probe.get("frames") or []]
        feasibility = self.bake.get("start_pose_feasibility") or {}
        self.assertGreater((feasibility.get("preroll_end") or {}).get("translation", {}).get("judged", 0), 0,
                           "the manifest's start_pose_feasibility.preroll_end carries no judged joint (it reads %r):"
                           " the bake never asked for the reading" % (feasibility,))
        print("[T359] B: frames read box_snapshots=%r, then the report asks: box_builds=%r | %s"
              % (cells, self.probe.get("box_builds"),
                 [row for row in self.probe_proc.stdout.splitlines() if "box snapshots: built=" in row][0].strip()))

    def test_a_build_count_that_moves_turns_the_second_item_red(self):
        """反证（判据这一侧把读数改坏）：构建数改回"每到一个点就建"，第二条的同一句判词必红。"""
        every_point = {"snapshots": 2 * 2, "joint_geometry": 2, "joint_geometry_reuses": 2}
        doctored = json.loads(json.dumps(self.probe))
        doctored["box_builds"] = every_point
        for frame in doctored["frames"]:
            frame["box_snapshots"] = 2
        problems = asked_problems(self.probe_proc, doctored, "a doctored reading")
        self.assertTrue(problems, "the box build counts were doctored to %r and the second item stayed green"
                        % (every_point,))
        joined = "\n".join(problems)
        self.assertIn("box_snapshots", joined, "the red does not name the frame cell it is about:\n%s" % joined)
        self.assertIn("box_builds", joined, "the red does not name the count it is about:\n%s" % joined)
        self.assertIn("expected 2 snapshots", joined, "the red does not name what was expected:\n%s" % joined)
        self.assertIn("got %r" % ([every_point["snapshots"], every_point["joint_geometry"],
                                   every_point["joint_geometry_reuses"]],), joined,
                      "the red does not name what the doctored reading carries:\n%s" % joined)
        self.assertEqual(asked_problems(self.probe_proc, self.probe), [],
                         "the clean reading is red on the same predicate, so the doctored red above says nothing")
        print("[T359] C: doctored box_builds=%r -> %s" % (every_point, problems[0][:240]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
