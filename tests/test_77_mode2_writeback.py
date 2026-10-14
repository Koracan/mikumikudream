#!/usr/bin/env python3
"""mode-2 写回的位置偏差**围栏**（T77 拆出的一族）。

真资产那一对上逐帧对账：mode 2（写位置 + 旋转）的偏差不许比锚定的读数更坏；已知更差的
输入（求解器迭代 10 -> 1）必须越预算 —— 预算判的是「物理变坏了」，不是「输入变了」。
"""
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

# ------------------------------------------------------------------ 判据：mode-2 写回的位置偏差不许变坏

#: 读数走的是**今天已有的那条路**：eval_probe（它接受 --motion）在真资产上那条 check 的 detail
#: 与 --output 的 JSON（src/eval/eval_probe_operator.cpp 的 writeback 段）。不动 src/、
#: 不给 physics_probe 加 --motion、不加 --output 的字段。
WRITEBACK_FRAMES = 121                 # 0..120（票面那一段）
WRITEBACK_MODE1 = "physics"
WRITEBACK_MODE2 = "physics-and-bone"
#: 预算：今天实测 2.90830526 的 1.72 倍（理由写在下面那个类的文件头里）。
#: 重锚（隐式地面）：世界现在有一个 y=0 的静态平面，模型的尾巴（しっぽ１１/１２/１３）被它托住，
#: 于是这一跑的读数从 3.66832726 掉到 2.90830526（最坏那条骨从 しっぽ１３ 换成 左髪８）。
#: 预算必须跟着重锚，否则「已知更差的那一跑必须越预算」那半条失去分辨力：求解器迭代 1 那一跑
#: 从 12.0899952 掉到 6.32947324（< 7.0）⇒ 预算线今天越不过去。5.0 取在两个**实测**之间：
#: 换输入但不换物理的那一跑（--substeps 1）是 3.06729289（仍在预算内），已知更差的那一跑是
#: 6.32947324（越预算）—— 预算判的是「物理变坏了」，不是「输入变了」。
MODE2_BUDGET = 5.0
MODE1_BUDGET = 1.0e-4                  # 与 eval_probe 那条 check 自己的容许量同一个数
#: 正控的下界：读数必须真的是量级单位（不是噪声、也不是 0）。
MODE2_FLOOR = 1.0

DETAIL_MODE2 = re.compile(r"differs from the FK position in the report by up to ([0-9.eE+-]+)")




def writeback_probe(tag, profile, substeps, model, motion):
    """跑一次 eval_probe（0..120），把 (proc, 文本, --output 的 JSON) 交回。"""
    directory = os.path.join(TMP, "writeback-" + tag)
    os.makedirs(directory, exist_ok=True)
    out = os.path.join(directory, "eval_probe.json")
    if os.path.isfile(out):
        os.remove(out)
    argv = [cli_exe(), "eval_probe", "--model", model, "--motion", motion, "--start", "0",
            "--frames", str(WRITEBACK_FRAMES), "--profile", profile, "--substeps", str(substeps),
            "--output", out]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT)
    text = (proc.stdout or "") + (proc.stderr or "")
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, text, data


def worst_writeback_row(data, mode):
    """writeback 里那一模式最坏的一条（今天每条 bone 一行：mode / max_distance / max_rotation_delta）。"""
    rows = [row for row in data["writeback"] if row["mode"] == mode]
    if not rows:
        return None
    return max(rows, key=lambda row: row["max_distance"])


def printed_mode2(text):
    """detail 里那一串「... by up to X」的 X（打印的那一份）。"""
    hit = DETAIL_MODE2.search(text)
    return float(hit.group(1)) if hit else None


def weak_solver_profile(tag="iterations-1"):
    """stable 的副本，只把求解器迭代 10 -> 1（profile 校验允许的最小合法值）：已知更差的输入。"""
    os.makedirs(TMP, exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["solver"]["iterations"] = 1
    path = os.path.join(TMP, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class Mode2WritebackPositionFenceTest(unittest.TestCase):
    """判据 ：mode-2（physics-and-bone）写回的位置偏差 —— 可测、可读、**不许变坏**。

    这是原 T01 不变量表里「mode-2 偏差可测且不许变坏」还缺的那半条：角度那一半由
    tests/test_79_physics_long_range.py 的长程围栏看着，位置这一半今天只有「可读」、没有围栏
    （eval_probe 的 writeback 段对 mode-2 的位置只报不判 —— 拿 0 去判它等于把两种模式的语义混为一谈）。

    为什么它**必然**不是 0：mode 2 按 saba 的 DynamicAndBoneMergeMotionState::ReflectGlobalTransform
    只把**旋转**写进骨骼，位置由求值从「物理旋转后的父链」求（父骨世界 × 自己的局部平移），而报告里那份
    是这一帧发布的 FK 位置 —— 两者分开是语义，不是误差。所以这条判据是**回归围栏**：把今天实测的数
    记下来、留出余量，涨上去就红；它挡的是「漂移变坏」，不是「今天必须为 0」。

    今天实测（本模块自己打印；命令 = eval_probe --model <miku> --motion <bow.vmd> --start 0
    --frames 121 --profile stable --substeps 2 --output <json>，一跑约 0.5 秒）：

        mode-2 最坏 2.90830526 单位 @左髪８（34 条 physics-and-bone 里）
        mode-1 最坏 0（判据那一半，仍 <= 1e-4）
        同一口径 --substeps 1               -> 3.06729289（更大，仍在预算内）
        同一口径 求解器迭代 10 -> 1         -> 6.32947324（越预算）
        两者叠加（迭代 1 + --substeps 1）   -> 6.79194673 @右髪６（一次性实验，读数与命令在回报里）

    重锚（隐式地面）：世界现在有一个 y=0 的静态平面（不在任何 PMX 里，见
    physics/bullet_physics_stepper_assembly.cpp 的 build_ground），这个模型的尾巴在静置/摆动姿态下会垂到 y<0，
    地面把它托住 —— 于是这条读数整体变小、最坏那条骨从 しっぽ１３ 换成 左髪８。上面那四个数就是
    重锚后的实测（重锚前的同一组：3.66832726 @しっぽ１３ / 5.88735123 / 12.0899952 / 112.377685）。

    预算 5.0 单位的理由：它是**两个实测之间**的那条线 —— 换输入但不换物理的那一跑（--substeps 1）
    是 3.06729289（必须留在预算内），已知更差的那一跑（求解器迭代 1）是 6.32947324（必须越过去）；
    5.0 同时是基线 2.90830526 的 1.72 倍。这条围栏抓的是量级回归（弱求解器那种 6 上下），
    不是几十个百分点的正常摆动（位置差跟着物理整体量级一起摆）。

    红臂（反证三问）：
      * 用例内（三跑约 1.5 秒）：求解器迭代 1 那一跑必须**越过预算**（仪器真的把更差的输入读成红的 ⇒
        这条围栏不空转），--substeps 1 那一跑必须**严格大于**基线（方向也对，而它仍在预算内 ⇒
        这条围栏判的是「物理变坏了」，不是「输入变了」）；
      * 一次性实验：迭代 1 再叠 --substeps 1 = 6.79194673（继续涨，见回报）。
    """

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
        """正控 ：正常那一跑真跑出那个数 —— 而且它不是 0（否则这条围栏是空的）。"""
        self.assertIsNotNone(self.base_mode2, self.base_text[-800:])
        value = self.base_mode2["max_distance"]
        self.assertGreater(value, MODE2_FLOOR,
                           "the mode-2 position difference reads %.9g (<= lower bound %.1f) => this reading did not measure that chain: %r"
                           % (value, MODE2_FLOOR, self.base_mode2))
        # 两条来源互相追认：打印的那一串（check 的 detail）与 JSON 里最坏的那一条必须是同一个数。
        printed = printed_mode2(self.base_text)
        self.assertIsNotNone(printed, "the detail does not carry that run of mode-2 numbers:\n%s" % self.base_text[-800:])
        self.assertAlmostEqual(printed, value, delta=1e-9 * max(1.0, value),
                               msg="the mode-2 number in the detail and in the JSON differ: %r vs %r" % (printed, value))
        # 判据那一半（mode-1）仍然是干净的：这条围栏不许把两种模式混起来。
        self.assertLessEqual(self.base_mode1["max_distance"], MODE1_BUDGET, self.base_mode1)
        rows = [row for row in self.base["writeback"] if row["mode"] == WRITEBACK_MODE2]
        print("[T77] mode-2 位置差 %.9g @%s (%d physics-and-bone rows; worst mode-1 %.3g)"
              % (value, self.base_mode2["bone"], len(rows), self.base_mode1["max_distance"]))

    def test_the_mode2_position_deviation_stays_within_the_budget(self):
        """判据 ：今天的那个数留在预算内（涨上去就红 —— 理由是文件头里的 1.72 倍）。"""
        value = self.base_mode2["max_distance"]
        print("[T77] 预算 %.1f 单位，今天 %.9g (%.2f times the margin)"
              % (MODE2_BUDGET, value, MODE2_BUDGET / value))
        self.assertLessEqual(value, MODE2_BUDGET,
                             "mode-2 的位置差涨到 %.9g，越过预算 %.1f（今天基线那一跑是 2.90830526）："
                             "真资产上 mode-2 的漂移变坏了；下面那条仪器自证里的越界读数就是它变坏的样子"
                             % (value, MODE2_BUDGET))

    def test_a_known_worse_input_reads_worse_and_goes_over_the_budget(self):
        """仪器自证（便宜的红臂）：同一口径换已知更差的输入，读数必须跟着坏。

        * --substeps 1（profile 允许的合法值）：必须**严格大于**基线 —— 证明这条读数会动、
          而且动在正确的方向上（它仍在预算内：这条围栏判的是物理变坏，不是输入变了）；
        * 求解器迭代 10 -> 1：必须**越过预算** —— 证明 5.0 那条线真的能被越过去（围栏不空转）。
        """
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
    """真资产那一对（policy 模型 .dsh/tda/miku.pmx + 一次性现场动作 .dsh/tmp/bow.vmd）。

    定位 / 身份 / skip 口径的**唯一实现**是 tests/test_76_physics_hang.py 的 require_scene()
    （policy 资产缺 = 红 + 取回途径；一次性现场文件缺 = 响亮 skip）—— 这里不重抄候选表。
    只补一句：**在本模块里**这条 skip 为什么不会把判据变静音。
    """
    try:
        return real_asset_scene()
    except unittest.SkipTest as skip:
        raise unittest.SkipTest(
            "本模块的判据就是这一对资产上的读数：缺那份一次性现场动作时它**响亮地**跳过（点名文件 + 全部候选 + 「没有下载源」+ 可复跑配方四样齐），这一跳是登记在案的（test_80 的 ONE_OFF_SCENE_CONSUMERS），不是本模块的形状缺陷。"
            "\n%s" % skip)

if __name__ == "__main__":
    unittest.main(verbosity=2)
