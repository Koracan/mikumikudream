#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骨头报告改成被问时才建：一拍里构建次数是 0，收尾问一次才建。

本模块只判产品自报的读数：physics_probe 的 --output JSON 里 report_builds.bones 那一格（改形前它叫
bone_report.builds：骨那一族现在与刚体、关节两族挤在同一处报出，同一个数只有一个名字）。它不读 src/ 下的
文本，也不读墙钟。

两件事，两条会失败的路径：

一，physics_probe 推进五帧而帧里不带骨行时，读数里骨头报告的构建次数恰好是 1（推进的五帧里一次也没有人
   要，最后那一次是探针自己收尾读报告时问的）。前提是那一趟真的推进了五帧乘二步，否则这个 1 说的是
   一件没发生的事。

二，反证（判据这一侧把读数改坏，产品里没有为它留开关）：把同一份读数里那一格在内存里改成"每拍都建"
   （五帧 = 5），第一条那同一句判词必红，红里点名期望 1、实际 5。

判不了什么：没有第二条够格的产品臂能让骨报告回到逐拍重建（票 01 删掉了那条注入），所以这一条判不了"按需
建出来的骨行与逐拍重建的骨行逐字相同"，也判不了"两臂的物理推进相同"——那两句话需要两趟各跑一遍，现在只剩
一趟。不取钟、不 sleep、不读源码文本。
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


def probe(name, *extra):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = ["physics_probe", "--synthetic", SCENE, "--frames", str(FRAMES),
            "--substeps", str(SUBSTEPS), "--preroll", "0,0", "--output", path]
    argv.extend(extra)
    proc = run_cli(*argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def the_count_of_bone_reports(data):
    """第一条那同一句判词：没人问的时候，骨报告只建了探针自己收尾要的那一次。"""
    if data is None:
        raise AssertionError("the run wrote no --output document, so the count could not be read")
    value = (data.get("report_builds") or {}).get("bones")
    if value != 1:
        raise AssertionError("the per-bone report was built %r time(s) in the run that asks for no bone row (expected"
                             " exactly 1: none while the frames were driven, the one the probe's own closing report"
                             " reading asks for)" % (value,))
    return value


class TheBoneReportIsBuiltWhenSomebodyAsksForIt(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.quiet_proc, cls.quiet = probe("quiet", "--bones", "off")
        if cls.quiet_proc.returncode != 0:
            raise AssertionError("physics_probe quiet failed (rc=%d):\n%s\n%s"
                                 % (cls.quiet_proc.returncode, cls.quiet_proc.stdout, cls.quiet_proc.stderr))
        if "[FAIL]" in cls.quiet_proc.stdout:
            raise AssertionError("physics_probe quiet reported a failure:\n%s" % cls.quiet_proc.stdout)

    def test_the_report_is_not_built_while_nobody_asks_for_it(self):
        self.assertEqual(self.quiet["run"]["steps"], FRAMES * SUBSTEPS,
                         "the quiet run did not drive the physics world (%r steps), so the count below would be "
                         "vacuous:\n%s" % (self.quiet["run"]["steps"], self.quiet_proc.stdout))
        self.assertEqual(the_count_of_bone_reports(self.quiet), 1,
                         "the per-bone report was built %r time(s):\n%s"
                         % ((self.quiet.get("report_builds") or {}).get("bones"), self.quiet_proc.stdout))
        print("[T172] A: %d frame(s) x %d substep(s) driven, report_builds=%r"
              % (FRAMES, SUBSTEPS, self.quiet.get("report_builds")))

    def test_a_count_that_moves_turns_the_first_item_red(self):
        doctored = json.loads(json.dumps(self.quiet))
        doctored["report_builds"]["bones"] = FRAMES
        with self.assertRaises(AssertionError) as red:
            the_count_of_bone_reports(doctored)
        text = str(red.exception)
        self.assertIn("expected exactly 1", text, "the red does not name what was expected:\n%s" % text)
        self.assertIn("%d time(s)" % FRAMES, text, "the red does not name what the doctored reading carries:\n%s"
                      % text)
        print("[T172] B: doctored report_builds=%r -> %s" % (doctored.get("report_builds"), text[:200]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
