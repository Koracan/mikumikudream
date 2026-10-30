#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：世界快照仍覆盖全部骨（遍历收窄了，存储没有）。

这一条判什么：一份快照里的姿态那一段字节，与这个世界的**全部骨**成正比，而不是与宿主骨成正比。
三份资产各有不同的骨数、其中两份一根刚体都没有：

* 单关节振子：4 根骨，2 份刚体（宿主骨 2 根）
* 付与鍵：5 根骨，0 份刚体
* content-rich：16 根骨，0 份刚体

三趟各跑一次 dump（不带动作，所以姿态通道是空的，姿态字节只由快照自己那份骨表决定），读产品自报的
world_snapshot_bytes_pose；同一个资产再各跑一遍探针，读它的骨行数（骨数只有产品说得准）。判的是"每一根骨
那份字节在每一份资产上都是同一个数"：三组两两交叉相乘必须相等。物理跳过的那两份模型的骨也必须在里面。

三份资产的刚性不一致（有的有刚体、有的没有），所以如果快照跟着收窄成"只存宿主骨"，那条交叉相乘就不再成立
（有两趟会读成 0 或只读到宿主那一份）。

反证（改答案里的值，不动产品）：把其中一趟的姿态字节改成"只有宿主骨那一份"，同一份判据必红并点名是哪个资产。

不判什么：不判每一根骨那份字节的绝对值（它是那一份结构的形状，会随字段改动而变）；不判快照恢复之后的重放
（那是既有那几条世界自证与重放的判据：本票没动快照，它们在整档里一字不改地绿）；不判快照的其它六段。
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

TMP = tmp_root.tmp_dir("t318-the-snapshot-covers-every-bone")

#: 三份资产：(名字, 这份资产的形状说明)。骨数与刚体数都由产品自己报，这里只写它是哪一份。
ASSETS = (
    ("single-joint-pendulum", "two rigid bodies on two of its four bones"),
    ("append-keys", "no rigid body at all"),
    ("content-rich", "no rigid body at all"),
)
POSE_CELL = "world_snapshot_bytes_pose"


def dump(name, model):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--model", model, "--scrub", "0", "--output", path)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def probe(name, model):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + "-bones.json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", "--model", model, "--frames", "1", "--substeps", "2", "--preroll", "0,0",
                   "--output", path)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s failed (rc=%d):\n%s\n%s" % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s wrote no --output document:\n%s" % (where, proc.stdout))


def shape_of(probed):
    """这份资产几根骨、几份刚体（两条都是产品读数）。"""
    frames = (probed or {}).get("frames") or []
    if not frames or not isinstance(frames[0].get("bones"), list):
        raise AssertionError("the probe run read no bone rows (%r): the bone count this criterion divides by would be"
                             " a number this module made up" % (frames,))
    return len(frames[0]["bones"]), len((probed or {}).get("rigid_bodies") or [])


def snapshot_problems(arms, where):
    """三份资产的姿态字节与各自的骨数成同一个比。"""
    problems = []
    readings = []
    for name, probed, dumped in arms:
        bones, bodies = shape_of(probed)
        if POSE_CELL not in (dumped or {}):
            problems.append("%s: the dump of %s carries no %s (it reads %r): the snapshot's own account of its pose"
                            " bytes is what this criterion is about"
                            % (where, name, POSE_CELL, (dumped or {}).get(POSE_CELL)))
            continue
        pose = dumped[POSE_CELL]
        if not isinstance(pose, int) or isinstance(pose, bool) or pose <= 0:
            problems.append("%s: the dump of %s reads %s=%r, expected a positive whole number: a zero here would be"
                            " a snapshot that stores no bone at all" % (where, name, POSE_CELL, pose))
            continue
        if (dumped.get("world_snapshots") or 0) < 1:
            problems.append("%s: the dump of %s kept %r snapshot(s): the bytes above are about a snapshot that was"
                            " never taken" % (where, name, dumped.get("world_snapshots")))
        readings.append((name, bones, bodies, pose))
    for left in range(len(readings)):
        for right in range(left + 1, len(readings)):
            name_a, bones_a, _, pose_a = readings[left]
            name_b, bones_b, _, pose_b = readings[right]
            if pose_a * bones_b != pose_b * bones_a:
                problems.append("%s: %s (%d bone(s), %d rigid bod(y/ies)) reads %d pose byte(s) and %s (%d bone(s),"
                                " %d rigid bod(y/ies)) reads %d: one bone's worth of snapshot bytes is not the same"
                                " number in the two, so the snapshot does not hold every bone of every model"
                                % (where, name_a, bones_a, readings[left][2], pose_a, name_b, bones_b,
                                   readings[right][2], pose_b))
    return problems, readings


class TheSnapshotStillCoversEveryBone(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = []
        for name, _ in ASSETS:
            model = os.path.join(ROOT, "assets", "fixtures", name + ".pmx")
            probed_proc, probed = probe(name, model)
            dumped_proc, dumped = dump(name, model)
            premise(probed_proc, probed, "the probe run of %s" % name)
            premise(dumped_proc, dumped, "the dump of %s" % name)
            cls.arms.append((name, probed, dumped))

    def test_the_pose_bytes_are_one_bones_worth_times_every_bone(self):
        problems, readings = snapshot_problems(self.arms, "the three assets")
        bodies = dict((name, shape_of(probed)[1]) for name, probed, _ in self.arms)
        with_bodies = [name for name, count in bodies.items() if count > 0]
        without = [name for name, count in bodies.items() if count == 0]
        if not with_bodies or not without:
            problems.append("the three assets hold %r: this criterion needs both a model with rigid bodies and one"
                            " without to tell 'the world stores every bone' from 'it stores the bones it drives'"
                            % (bodies,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T318] A: %s (bones, bodies, pose bytes)"
              % ", ".join("%s=(%d, %d, %d)" % (name, bones, count, pose) for name, bones, count, pose in readings))

    def test_a_reading_that_dropped_the_bones_the_world_does_not_drive_is_red(self):
        doctored = json.loads(json.dumps([(name, probed, dumped) for name, probed, dumped in self.arms]))
        picked = None
        for name, probed, dumped in doctored:
            bones, _ = shape_of(probed)
            hosts = len({body["bone"] for body in (probed or {}).get("rigid_bodies") or []
                         if body.get("bone", -1) >= 0})
            if 0 < hosts < bones:
                picked = (name, dumped, bones, hosts)
                break
        if picked is None:
            self.skipTest("none of the three assets has a bone without a rigid body next to one with it: the doctored"
                          " arm has nothing to drop")
        name, dumped, bones, hosts = picked
        dumped[POSE_CELL] = dumped[POSE_CELL] * hosts // bones
        problems, _ = snapshot_problems(doctored, "the doctored reading")
        self.assertTrue(problems, "a reading whose pose bytes only cover the host bones is still judged as fine")
        self.assertIn(name, " ".join(problems), "the red does not name which asset's bytes it is about: %r"
                      % (problems,))
        print("[T318] B: %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
