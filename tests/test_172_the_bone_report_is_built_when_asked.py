#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骨头报告改成被问时才建：一拍里构建次数是 0，读者读到的字节与逐拍重建的那一臂逐字相同。

本模块只判产品自报的读数：physics_probe 的 --output JSON 里 report_builds.bones 那一格（改形前它叫
bone_report.builds：骨那一族现在与刚体、关节两族挤在同一处报出，同一个数只有一个名字）与 frames 那一段，
以及它自己打出来的那一行读数。它不读 src/ 下的文本，也不读墙钟。

三件事，三条会失败的路径：

一，physics_probe 推进五帧而帧里不带骨行时，读数里骨头报告的构建次数恰好是 1（推进的五帧里一次也没有人
   要，最后那一次是探针自己收尾读报告时问的，它要的是刚体与关节）。正控是产品自己的那一臂：
   $MMDM_PHYSICS_EAGER_BONE_REPORT=1 让它回到逐拍重建（今天这一票之前的样子），那一臂的次数必须大于 1，
   所以这个 1 不是一枚天生的 1；把产品的默认改成那一臂，同一条判据必须红并点名读到的数。

二，被问时才建的那一臂与逐拍重建的那一臂，物理探针读到的骨头行逐字相同：条数一样，每一格也一样。两臂
   在同一次跑里各走一遍，比的是同一趟跑出来的两份字节，不是两趟恰好一样的跑。

三，物理的推进没变：世界帧号是 0 到 4，步数是五帧乘二，写回标记落在那两个绑在物理刚体上的骨头上
   （three-modes 这个场景里五根骨头，bone_mode1 与 bone_mode2 是那两根），两臂逐项相同。
票 19：删了 1 条重复断言（两臂 write-back 相等：骨头逐字节相等那一条已判同一件事）。重新立的条件：两臂的物理推进出现第二条独立来源。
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

TMP = tmp_root.tmp_dir("t172-bone-report")

FRAMES = 5
SUBSTEPS = 2
SCENE = "three-modes"
EAGER_ENV = "MMDM_PHYSICS_EAGER_BONE_REPORT"
WRITE_BACK_CELL = 7
WORLD_FRAMES = [0, 1, 2, 3, 4]
WRITTEN_BACK_BONES = [False, False, False, True, True]


def probe(name, *extra, eager=False):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = ["physics_probe", "--synthetic", SCENE, "--frames", str(FRAMES),
            "--substeps", str(SUBSTEPS), "--preroll", "0,0", "--output", path]
    argv.extend(extra)
    env = {EAGER_ENV: None}
    if eager:
        env[EAGER_ENV] = "1"
    proc = run_cli(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def bone_rows(data):
    return [list(frame["bones"]) for frame in data["frames"]]


def write_back_flags(data):
    return [row[WRITE_BACK_CELL] for frame in data["frames"] for row in frame["bones"]]


class TheBoneReportIsBuiltWhenSomebodyAsksForIt(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.eager_proc, cls.eager = probe("eager", eager=True)
        cls.on_demand_proc, cls.on_demand = probe("on-demand")
        cls.quiet_proc, cls.quiet = probe("quiet", "--bones", "off")
        for tag, proc in (("eager", cls.eager_proc), ("on-demand", cls.on_demand_proc),
                          ("quiet", cls.quiet_proc)):
            if proc.returncode != 0:
                raise AssertionError("physics_probe %s failed (rc=%d):\n%s\n%s"
                                     % (tag, proc.returncode, proc.stdout, proc.stderr))
            if "[FAIL]" in proc.stdout:
                raise AssertionError("physics_probe %s reported a failure:\n%s" % (tag, proc.stdout))

    def test_the_report_is_not_built_while_nobody_asks_for_it(self):
        self.assertEqual(self.quiet["run"]["steps"], FRAMES * SUBSTEPS,
                         "the quiet run did not drive the physics world (%r steps), so the count below would be "
                         "vacuous:\n%s" % (self.quiet["run"]["steps"], self.quiet_proc.stdout))
        self.assertGreater(self.eager["report_builds"]["bones"], 1,
                           "the arm that rebuilds the report at the end of every frame built it %r time(s), so the "
                           "one below is not a counter that never moves:\n%s"
                           % (self.eager["report_builds"]["bones"], self.eager_proc.stdout))
        self.assertEqual(self.quiet["report_builds"]["bones"], 1,
                         "the per-bone report was built %r time(s) in the run that asks for no bone row (expected"
                         " exactly 1: none while the frames were driven, the one the probe's own closing report"
                         " reading asks for):\n%s"
                         % (self.quiet["report_builds"]["bones"], self.quiet_proc.stdout))

    def test_the_two_arms_read_the_same_bone_bytes(self):
        eager = bone_rows(self.eager)
        on_demand = bone_rows(self.on_demand)
        self.assertEqual(len(on_demand), len(eager),
                         "the two arms sampled a different number of frames (%d vs %d)"
                         % (len(on_demand), len(eager)))
        for index, (left, right) in enumerate(zip(on_demand, eager)):
            self.assertEqual(len(left), len(right),
                             "frame %d: the two arms carry a different number of bone rows (%d vs %d)"
                             % (index, len(left), len(right)))
            for bone, (a, b) in enumerate(zip(left, right)):
                self.assertEqual(a, b,
                                 "frame %d, bone %d: the on-demand arm read %r and the eager arm read %r"
                                 % (index, bone, a, b))

    def test_the_physics_advance_is_the_same_in_both_arms(self):
        for name, data in (("on-demand", self.on_demand), ("eager", self.eager)):
            self.assertEqual([frame["frame"] for frame in data["frames"]], WORLD_FRAMES,
                             "the %s arm did not walk the world frames %r" % (name, WORLD_FRAMES))
            self.assertEqual(data["run"]["steps"], FRAMES * SUBSTEPS,
                             "the %s arm planned %r physics steps (expected %d)"
                             % (name, data["run"]["steps"], FRAMES * SUBSTEPS))
            self.assertEqual(data["run"]["stepper_steps"], FRAMES * SUBSTEPS,
                             "the %s arm took %r physics steps (expected %d)"
                             % (name, data["run"]["stepper_steps"], FRAMES * SUBSTEPS))
            for index, frame in enumerate(data["frames"]):
                flags = [row[WRITE_BACK_CELL] for row in frame["bones"]]
                self.assertEqual(flags, WRITTEN_BACK_BONES,
                                 "the %s arm wrote back %r on frame %d (expected %r)"
                                 % (name, flags, index, WRITTEN_BACK_BONES))
        self.assertEqual(write_back_flags(self.on_demand), write_back_flags(self.eager),
                         "the write-back flags differ between the two arms")


if __name__ == "__main__":
    unittest.main(verbosity=2)
