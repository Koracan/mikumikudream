#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The ring a kept world holds: how many bytes one snapshot of the real asset costs, and what an interval of 10
over 900 slots covers.

miku 配 lamb 的长动作是唯一有真实规模的资产（90 刚体 / 69 关节 / 206 骨 / 几百条接触对），所以"一份快照多少字节"
与"整环多少字节"只能在这里量。判的是产品自己报的那几格：一份快照的字节数、它的七个分项（刚体 / 约束 / 流形点 /
接触对 / broadphase 代理 / 两棵树 / 姿态）、整环留着的字节数、以及捕获与恢复的耗时（只判"记下来了"，不判数值）。

整环的格数也在这里判，用两件事：默认那一臂自报的间隔是 10；把间隔调到 1 跑过 900 帧之后，环里正好停着 900 份
（那就是格数 —— 再装不进去了）。两个数乘起来是 9000 帧的覆盖，乘上一份的字节就是整环的占用：都对着 128 MiB
这一票自己的预算判。

开关关掉那一臂判"读数就是今天的那一份"：没有字节格、间隔 10、环最多 64 份。

判不了什么：不判进程的堆占用（产品报的是快照自己的存储，不是 heap）；不判读数的绝对值有意义到什么程度（128 MiB
是这一票自己的预算，不是机器事实）；不判捕获与恢复的墙钟（那两格只记不判，本模块只判它们存在且非负）；不判另外
两份资产之外的世界。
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

import ground_truth  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t304-a-snapshot-set-that-covers-the-film")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")

LIFECYCLE = "MMDM_PHYSICS_SNAPSHOT_LIFECYCLE"
INTERVAL = "MMDM_PHYSICS_SNAPSHOT_INTERVAL"
CAPACITY = "MMDM_PHYSICS_SNAPSHOT_CAPACITY"
SKIP = "MMDM_PHYSICS_SNAPSHOT_SKIP"

INJECT_ENV = (LIFECYCLE, INTERVAL, CAPACITY, SKIP, "MMDM_PHYSICS_SNAPSHOT_NUDGE",
              "MMDM_PHYSICS_NO_INERTIA_UPDATE", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT")

PARTS = ("world_snapshot_bytes_bodies", "world_snapshot_bytes_constraints", "world_snapshot_bytes_manifolds",
         "world_snapshot_bytes_pairs", "world_snapshot_bytes_proxies", "world_snapshot_bytes_trees",
         "world_snapshot_bytes_pose")

MIB = 1024 * 1024
BUDGET = 128 * MIB
COVERAGE = 9000
SLOTS = 900
LONG_RUN = 1000


def cli_exe():
    explicit = os.environ.get("MMDM_EXE")
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$MMDM_EXE points at something that is not a file: %s (an explicit value that points"
                             " at nothing is a red)" % explicit)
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
    for inject in INJECT_ENV:
        env.pop(inject, None)
    for key, value in (kwargs.pop("env", None) or {}).items():
        env[key] = value
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(PROFILE):
        raise AssertionError("the physics profile this criterion runs with is missing: %s" % PROFILE)
    proc = subprocess.run([cli_exe(), "timeline_dump", "--output", path,
                           "--model", ground_truth.require_miku(ROOT),
                           "--motion", ground_truth.require_lamb(ROOT),
                           "--profile", PROFILE, "--no-frame-cache", *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


class ASnapshotSetThatCoversTheFilmTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        arms = (("default", ("--scrub", "400"), {}),
                ("saturated", ("--scrub", str(LONG_RUN)), {INTERVAL: "1"}),
                ("off", ("--scrub", str(LONG_RUN)), {LIFECYCLE: "0"}))
        for name, argv, env in arms:
            proc, data = timeline_dump(name, *argv, env=env)
            if proc.returncode != 0 or data is None:
                raise AssertionError("the %s arm did not conclude: rc=%r\n%s\n%s"
                                     % (name, proc.returncode, proc.stdout[-3000:], proc.stderr[-3000:]))
            if not data.get("ok"):
                raise AssertionError("the %s arm did not hold up: %s" % (name, data.get("error")))
            cls.runs[name] = data
            print("[T304] %-10s every=%-3s snapshots=%-4s one=%s retained=%s capture_ms=%r restore_ms=%r"
                  % (name, data.get("world_snapshot_interval"), data.get("world_snapshots"),
                     data.get("world_snapshot_bytes"), data.get("world_snapshot_retained"),
                     data.get("world_snapshot_capture_ms"), data.get("world_snapshot_restore_ms")))

    def test_one_snapshot_says_what_it_holds_and_its_parts_add_up(self):
        problems = []
        for name in ("default", "saturated"):
            data = self.runs[name]
            missing = [cell for cell in ("world_snapshot_bytes", "world_snapshot_retained") + PARTS
                       if cell not in data]
            if missing:
                problems.append("%s: the readings are missing %s" % (name, missing))
                continue
            total = data["world_snapshot_bytes"]
            parts = sum(data[cell] for cell in PARTS)
            if total <= 0:
                problems.append("%s: one snapshot of this world is reported as %d bytes" % (name, total))
            if parts != total:
                problems.append("%s: the parts add up to %d bytes while the total says %d" % (name, parts, total))
            for cell in PARTS:
                if data[cell] <= 0:
                    problems.append("%s: %s is %d, so that part of the world is not in the snapshot either"
                                    % (name, cell, data[cell]))
            print("[T304] %s parts: %s" % (name, {cell: data[cell] for cell in PARTS}))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_ring_covers_the_film_and_fits_the_budget(self):
        default, saturated = self.runs["default"], self.runs["saturated"]
        one = default["world_snapshot_bytes"]
        problems = []
        if default["world_snapshot_interval"] != 10:
            problems.append("the interval a kept world keeps is %r, not 10" % (default["world_snapshot_interval"],))
        slots = saturated["world_snapshots"]
        if slots != SLOTS:
            problems.append("with an interval of one frame over %d frames the ring holds %r snapshot(s), not %d:"
                            " either the ring's capacity is not what it says or it did not fill up"
                            % (LONG_RUN, slots, SLOTS))
        kept = saturated["world_snapshots"]
        retained = saturated["world_snapshot_retained"]
        if retained <= 0:
            problems.append("the saturated ring reports %d bytes retained" % retained)
        if retained > kept * one + one:
            problems.append("%d snapshots hold %d bytes while one snapshot is %d bytes: the ring keeps more than"
                            " the snapshots it names" % (kept, retained, one))
        coverage = default["world_snapshot_interval"] * slots
        if coverage < COVERAGE:
            problems.append("an interval of %d over %d slots covers %d frames, less than %d"
                            % (default["world_snapshot_interval"], slots, coverage, COVERAGE))
        ring = slots * one
        if ring > BUDGET:
            problems.append("a full ring is %d bytes (%d slots of %d), over the %d byte budget"
                            % (ring, slots, one, BUDGET))
        print("[T304] one snapshot = %d bytes; interval %d x %d slots = %d frames; a full ring = %d bytes (%.1f MiB)"
              " of a %d byte budget; the saturated ring really held %d bytes"
              % (one, default["world_snapshot_interval"], slots, coverage, ring, ring / float(MIB), BUDGET,
                 retained))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_wall_clock_is_recorded_and_not_judged(self):
        problems = []
        for name in ("default", "saturated"):
            for cell in ("world_snapshot_capture_ms", "world_snapshot_restore_ms"):
                value = self.runs[name].get(cell)
                if value is None or not isinstance(value, (int, float)) or value < 0:
                    problems.append("%s: %s is %r" % (name, cell, value))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_switch_off_reads_like_the_world_of_before_this_state_set(self):
        data = self.runs["off"]
        problems = []
        for cell in ("world_snapshot_bytes", "world_snapshot_retained") + PARTS + \
                ("world_snapshot_capture_ms", "world_snapshot_restore_ms"):
            if cell in data:
                problems.append("with the switch off the run still reports %s, so its readings are not the ones of"
                                " the world before this state set" % cell)
        if data.get("world_snapshot_interval") != 10:
            problems.append("with the switch off the interval is %r, it is 10" % (data.get("world_snapshot_interval"),))
        if data.get("world_snapshots") != 64:
            problems.append("with the switch off the ring holds %r snapshot(s) over %d frames, today's ring holds 64"
                            % (data.get("world_snapshots"), LONG_RUN))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
