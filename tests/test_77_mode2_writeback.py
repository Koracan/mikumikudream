#!/usr/bin/env python3
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

from physics_invariants_support import (TMP,
                                        cli_exe,
                                        real_asset_scene)

# 真资产是 policy 模型 miku.pmx + 一次性现场动作 bow.vmd：定位与缺件时的 skip 口径落在 test_76_physics_hang.py 的 require_scene()


# 读数走已有的 eval_probe（它接受 --motion）那条 check 的 detail 与 --output 的 JSON，不动 src/、不给 physics_probe 加旗标。
WRITEBACK_FRAMES = 121
WRITEBACK_MODE1 = "physics"
WRITEBACK_MODE2 = "physics-and-bone"
# 预算 5.0 取在两个实测之间（换输入不换物理 3.06729289 / 已知更差 6.32947324）：它判物理变坏，不判输入变。
MODE2_BUDGET = 5.0
MODE1_BUDGET = 1.0e-4                  # 与 eval_probe 那条 check 自己的容许量同一个数。
MODE2_FLOOR = 1.0

DETAIL_MODE2 = re.compile(r"differs from the FK position in the report by up to ([0-9.eE+-]+)")




def writeback_probe(tag, profile, substeps, model, motion):
    directory = os.path.join(TMP, "writeback-" + tag)
    os.makedirs(directory, exist_ok=True)
    out = os.path.join(directory, "eval_probe.json")
    if os.path.isfile(out):
        os.remove(out)
    argv = [cli_exe(), "eval_probe", "--model", model, "--motion", motion, "--start", "0",
            "--frames", str(WRITEBACK_FRAMES), "--profile", profile, "--substeps", str(substeps),
            "--output", out]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    text = (proc.stdout or "") + (proc.stderr or "")
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, text, data


def worst_writeback_row(data, mode):
    rows = [row for row in data["writeback"] if row["mode"] == mode]
    if not rows:
        return None
    return max(rows, key=lambda row: row["max_distance"])


def printed_mode2(text):
    hit = DETAIL_MODE2.search(text)
    return float(hit.group(1)) if hit else None


def weak_solver_profile(tag="iterations-1"):
    os.makedirs(TMP, exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["solver"]["iterations"] = 1
    path = os.path.join(TMP, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class Mode2WritebackPositionFenceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model, cls.motion = require_real_scene()
        cls.base_proc, cls.base_text, cls.base = writeback_probe("base", "stable", 2, cls.model, cls.motion)
        if cls.base_proc.returncode != 0 or cls.base is None:
            raise AssertionError("eval_probe (the baseline run) is not green on the real asset:\n%s" % cls.base_text)
        cls.base_mode2 = worst_writeback_row(cls.base, WRITEBACK_MODE2)
        cls.base_mode1 = worst_writeback_row(cls.base, WRITEBACK_MODE1)
        cls.coarse_proc, cls.coarse_text, cls.coarse = writeback_probe(
            "substeps-1", "stable", 1, cls.model, cls.motion)
        cls.coarse_mode2 = worst_writeback_row(cls.coarse, WRITEBACK_MODE2)
        weak = weak_solver_profile()
        cls.weak_proc, cls.weak_text, cls.weak = writeback_probe("weak", weak, 2, cls.model, cls.motion)
        cls.weak_mode2 = worst_writeback_row(cls.weak, WRITEBACK_MODE2)

    def test_the_reading_is_produced_twice_and_is_not_zero(self):
        self.assertIsNotNone(self.base_mode2, self.base_text[-800:])
        value = self.base_mode2["max_distance"]
        self.assertGreater(value, MODE2_FLOOR,
                           "the mode-2 position difference reads %.9g (<= lower bound %.1f) => this reading did not measure that chain: %r"
                           % (value, MODE2_FLOOR, self.base_mode2))
        printed = printed_mode2(self.base_text)
        self.assertIsNotNone(printed, "the detail does not carry that run of mode-2 numbers:\n%s" % self.base_text[-800:])
        self.assertAlmostEqual(printed, value, delta=1e-9 * max(1.0, value),
                               msg="the mode-2 number in the detail and in the JSON differ: %r vs %r" % (printed, value))
        self.assertLessEqual(self.base_mode1["max_distance"], MODE1_BUDGET, self.base_mode1)
        rows = [row for row in self.base["writeback"] if row["mode"] == WRITEBACK_MODE2]
        print("[T77] mode-2 位置差 %.9g @%s (%d physics-and-bone rows; worst mode-1 %.3g)"
              % (value, self.base_mode2["bone"], len(rows), self.base_mode1["max_distance"]))

    def test_the_mode2_position_deviation_stays_within_the_budget(self):
        value = self.base_mode2["max_distance"]
        print("[T77] 预算 %.1f 单位，今天 %.9g (%.2f times the margin)"
              % (MODE2_BUDGET, value, MODE2_BUDGET / value))
        self.assertLessEqual(value, MODE2_BUDGET,
                             "mode-2 的位置差涨到 %.9g，越过预算 %.1f（今天基线那一跑是 2.90830526）："
                             "真资产上 mode-2 的漂移变坏了；下面那条仪器自证里的越界读数就是它变坏的样子"
                             % (value, MODE2_BUDGET))

    def test_a_known_worse_input_reads_worse_and_goes_over_the_budget(self):
        base = self.base_mode2["max_distance"]
        coarse = self.coarse_mode2["max_distance"]
        weak = self.weak_mode2["max_distance"]
        print("[T77] mode-2 位置差：基线 %.9g | --substeps 1 %.9g | iteration 1 %.9g (budget %.1f)"
              % (base, coarse, weak, MODE2_BUDGET))
        self.assertEqual(0, self.coarse_proc.returncode, self.coarse_text[-800:])
        self.assertGreater(coarse, base,
                           "the --substeps 1 run (known worse) did not read a larger mode-2 position difference: %.9g vs %.9g"
                           % (coarse, base))
        self.assertEqual(0, self.weak_proc.returncode, self.weak_text[-800:])
        self.assertGreater(weak, MODE2_BUDGET,
                           "求解器迭代 1 那一跑只有 %.9g（预算 %.1f）⇒ 这条预算线今天越不过去"
                           "（要么预算松得没边，要么读数没跟上）" % (weak, MODE2_BUDGET))
        self.assertAlmostEqual(printed_mode2(self.weak_text), weak, delta=1e-9 * max(1.0, weak),
                               msg="the detail and the JSON disagree again in those two runs")



def require_real_scene():
    try:
        return real_asset_scene()
    except unittest.SkipTest as skip:
        raise unittest.SkipTest(
            "本模块的判据就是这一对资产上的读数：缺那份一次性现场动作时它**响亮地**跳过（点名文件 + 全部候选 + 「没有下载源」+ 可复跑配方四样齐），这一跳是登记在案的（test_80 的 ONE_OFF_SCENE_CONSUMERS），不是本模块的形状缺陷。"
            "\n%s" % skip)

if __name__ == "__main__":
    unittest.main(verbosity=2)
