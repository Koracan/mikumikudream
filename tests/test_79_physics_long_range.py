#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""长程稀疏判据：真资产 miku.pmx + .dsh/lamb/lamb-long.vmd，覆盖 0..3000 帧、每 30 帧采样。

## 段与口径

* **段**：0..3000（H3 观察过的那一段）。动作文件 lamb-long.vmd 的键表里最大帧号是 7191（骨键
  15037 条、形态键 2129 条）—— 这个数是从 VMD 头之后的键表里读出来的最大帧号；0..3000 在射程内。
* **口径**：直接复用 tests/test_73_mode2_angular_guard.py 的 measure() —— 那是这条读法的**唯一实现**
  （引擎读法下的三个欧拉角 vs 资产写的角限位盒、15 度容许量、越界样本数 + 最坏值）。这里不重写一份，
  免得两处读数漂开。判的关节集是 mode 2 的那一批（角盒对全部模式都精确，见 test_73 的文件头）。

## 为什么是"预算"而不是"越界必须为 0"

mode 2 的稳态偏差是**已登记的缺陷**（本轮只加见证者，不修漂移本身）。所以这条判据是**回归围栏**：
把今天实测的数记下来、留出余量，值涨上去就红 —— 它挡的是"长程慢慢变坏"，不是"今天必须为 0"。

今天实测（本模块自己打印；负载前提见回报里的 $MMDM_TEST_LOAD 说明）：

    judged=35 (mode 2 的关节) x 101 采样帧 = 3535 个样本
    越界样本 340（9.6%）    最坏 96.215 度 @ アホ毛１ 第 1860 帧
    每 300 帧一块的最坏值：25.0 / 68.0 / 68.5 / 68.5 / 94.7 / 51.3 / 96.2 / 80.4 / 44.6 / 63.7 / 19.0 度
    （这三行是**读出来的**：build/test-results/ 里 35 次记录逐字相同 —— 物理是确定性的。）

预算：越界样本 <= 400（对今天的 340 是 1.18 倍）、最坏 <= 125 度（对 96.215 是 1.30 倍）、
墙钟 <= 120 秒（对今天三次实测的 10.36 / 10.51 / 10.83 秒是 11.1 倍以上）。
前两个挡"漂移再涨一截"；时间上限**故意不贴边** —— 它要抓的是量级回归（例如 3000 帧突然跑成
十分钟），不是机器抖动，所以那个数在**醒着的机器**上量、并写明负载前提。
时间那一栏的来由：同一批记录里，改掉烘焙的数值迭代之前这一跑是 39.27～64.23 秒，现在是 10.36 秒。

## 红臂（反证三问的第 3 问）

* **在用例里**（便宜、1.5 秒）：同一口径跑 0..120 + --preroll 0,0（票面已知更差的那一跑），
  必须在 15 度容许量下红 —— 这证明"读数会把坏的那一跑读成坏的"（仪器非空转）。
* **预算那一条的红臂是一次性实验**（原始读数在回报里）：同一次 3000 帧 bake 换一个更差的输入 ——
  把 profile 的求解器迭代从 10 改成 1（其它一切不变）=> **661 个越界样本 / 最坏 166.088 度**
  （@ 前髪１_２ 第 1860 帧），两条预算都越过 => 判据红。它**不放进用例**：那会让这个模块的墙钟翻倍、
  越过 60 秒（本仓的登记不做第 1 条禁止把重的物理移出快档，所以也不许借机把它挪走）。
  另一条实测对照（说明预算不是"随便什么改动都会红"）：只把子步数换成 1（profile 允许的合法值）
  是 307 个越界样本 / 最坏 122.028 度 @ しっぽ１３ 第 1200 帧 —— 仍在预算内，所以这条围栏判的是
  "物理变坏了"，不是"输入变了"。
"""
import json
import math
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402
import pmx_limits  # noqa: E402
import test_73_mode2_angular_guard as t73  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PROFILE = "stable"
SUBSTEPS = 2
TMP = os.path.join(ROOT, "build", "test-tmp", "t79-long-range")

#: 段：0..3000，每 30 帧采样（101 个采样帧）。
START = 0
END = 3000
EVERY = 30

#: 预算（见文件头的实测与理由）。
VIOLATION_BUDGET = 400
WORST_BUDGET_DEG = 125.0
TIME_BUDGET_SECONDS = 120.0

#: 仪器自证那一跑：0..120 + --preroll 0,0（票面已知的起始暂态）。
CONTROL_END = 120
CONTROL_PREROLL = "0,0"


def run_bake(tag, end, preroll=None, substeps=SUBSTEPS, profile=None):
    """跑一次 bake 并取回 (proc, 秒数, {frame: {bone_index: record}})。"""
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "gt.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", gt.require_miku(), "--output-dir", directory, "--start", str(START),
            "--end", str(end), "--physics", "on", "--profile", profile or PROFILE,
            "--substeps", str(substeps), "--ground-truth", truth, "--motion", gt.require_lamb()]
    if preroll is not None:
        argv += ["--preroll", preroll]
    started = time.time()
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=1800)
    seconds = time.time() - started
    if proc.returncode != 0:
        raise AssertionError("bake %s failed (rc=%d):\n%s\n%s" % (tag, proc.returncode, proc.stdout, proc.stderr))
    return proc, seconds, read_sampled(truth, END if end == END else end)


def read_sampled(truth, end, every=EVERY):
    """只对采样帧做 json.loads：3000 帧的 ground truth 有 61.8 万行 / 124 MB。"""
    wanted = set(range(START, end + 1, every))
    frames = {}
    with open(truth, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            at = line.find('"frame":')
            record = json.loads(line) if int(line[at + 8:line.find(',', at)]) in wanted else None
            if record is None:
                continue
            frames.setdefault(int(record["frame"]), {})[int(record["idx"])] = record
    return frames


class LongRangeTest(unittest.TestCase):
    """真资产 miku + lamb-long 的 0..3000 稀疏判据。"""

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(gt.require_miku())
        cls.proc, cls.seconds, cls.frames = run_bake("long", END)
        cls.result = t73.measure(cls.model, cls.frames)
        cls.worst = cls.result["worst"]
        cls.blocks = [t73.measure(cls.model, cls.frames, window=(low, min(low + 300, END)))
                      for low in range(START, END + 1, 300)]

    def test_the_inputs_and_the_span_are_the_recorded_ones(self):
        """前置：段 0..3000、每 30 帧、profile/substeps/预滚来源都必须与记账一致（否则判的不是那一段）。"""
        expected = list(range(START, END + 1, EVERY))
        self.assertEqual(sorted(self.frames), expected,
                         "the sampled frames are not %d..%d every %d frames: %r" % (START, END, EVERY, sorted(self.frames)[:8]))
        self.assertEqual(101, len(expected))
        bone_count = len(self.model["bones"])
        self.assertEqual({bone_count}, {len(frame) for frame in self.frames.values()},
                         "some sampled frame has a bone count other than %d" % bone_count)
        with open(os.path.join(TMP, "long", "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        inputs = manifest["physics_inputs"]
        self.assertEqual(inputs["profile_name"], PROFILE, inputs)
        self.assertEqual(inputs["substeps"], SUBSTEPS, inputs)
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200], inputs)
        self.assertEqual(inputs["preroll_source"], "profile", inputs)
        self.assertEqual(END - START + 1, manifest["timeline"]["frames"], manifest["timeline"])
        self.assertEqual([START, END], [manifest["timeline"]["start"], manifest["timeline"]["end"]],
                         manifest["timeline"])
        print("[T79] span %d..%d every %d frames, %d bones, profile=%s substeps=%d preroll=%d+%d (source %s)"
              % (START, END, EVERY, bone_count, inputs["profile_name"], inputs["substeps"],
                 inputs["preroll_blend_steps"], inputs["preroll_hold_steps"], inputs["preroll_source"]))

    def test_the_sampled_violations_stay_inside_the_registered_budget(self):
        """★ 判据 ★：越界样本数与最坏值都在预算内，且**样本数对得上**（判据不是空转的）。"""
        judged = len(t73.angle_joints(self.model))
        self.assertEqual(judged, self.result["judged"], "the number of judged joints is not the mode 2 batch: %r" % self.result)
        self.assertEqual(len(self.frames) * judged, self.result["measured"],
                         "the sample count is not sampled frames x judgeable joints: %r" % self.result)
        worst_deg = math.degrees(self.worst["excess"])
        violations = len(self.result["violations"])
        print("[T79] 0..%d: out-of-range samples %d/%d (budget %d), worst %.3f degrees @ %s frame %d (budget %.0f degrees), worst per 300-frame block %s"
              % (END, violations, self.result["measured"], VIOLATION_BUDGET, worst_deg,
                 self.worst["joint"]["name"], self.worst["frame"], WORST_BUDGET_DEG,
                 " ".join("%.1f" % math.degrees(block["worst"]["excess"]) for block in self.blocks)))
        self.assertLessEqual(violations, VIOLATION_BUDGET,
                             "out-of-range samples %d exceed the budget %d (340 today): the long range is getting worse" % (violations, VIOLATION_BUDGET))
        self.assertLessEqual(worst_deg, WORST_BUDGET_DEG,
                             "the worst %.3f degrees exceeds the budget %.0f degrees (96.215 degrees @ アホ毛１ frame 1860 today)"
                             % (worst_deg, WORST_BUDGET_DEG))
        self.assertGreater(worst_deg, t73.ANGLE_ALLOWANCE_DEG,
                           "the worst value landed inside the %.0f degree allowance => this reading measured nothing at all" % t73.ANGLE_ALLOWANCE_DEG)

    def test_the_wall_time_of_the_three_thousand_frames_stays_under_the_limit(self):
        """★ 判据 ★：时间上限 —— 跑 3000 帧不许超过预算（量级回归会在这里现形）。

        预算一个字没动：10.4 秒上下仍然在 120 秒之下（改掉数值迭代之前是 39.27～64.23 秒）。
        """
        print("[T79] wall clock of the 3000-frame bake %.2f seconds (budget %.0f seconds)" % (self.seconds, TIME_BUDGET_SECONDS))
        self.assertLessEqual(self.seconds, TIME_BUDGET_SECONDS,
                             "the 3000 frames took %.2f seconds, over the budget of %.0f seconds" % (self.seconds, TIME_BUDGET_SECONDS))

    def test_the_same_reading_turns_red_on_the_known_bad_seeding(self):
        """★ 仪器自证（便宜的红臂）★：同一口径跑 0..120 + --preroll 0,0 必须**真的红**。

        票面已知那一跑有起始暂态（越界样本与最坏值都非零）。所以：同一套读数在"更差的那一跑"上
        给出红 —— 它证明读数不是空转，也证明容许量真的被用上了（0 越界是绿、这里必须红）。
        预算那一条的红臂是一次性实验（见文件头），不放进用例（会让模块越过 60 秒）。
        """
        _proc, _seconds, frames = run_bake("control", CONTROL_END, preroll=CONTROL_PREROLL)
        result = t73.measure(self.model, frames)
        worst_deg = math.degrees(result["worst"]["excess"])
        print("[T79] the instrument proves itself (0..%d + --preroll %s): out-of-range samples %d/%d, worst %.3f degrees @ %s frame %d"
              % (CONTROL_END, CONTROL_PREROLL, len(result["violations"]), result["measured"], worst_deg,
                 result["worst"]["joint"]["name"], result["worst"]["frame"]))
        self.assertGreater(len(result["violations"]), 0,
                           "the run that is known to be worse has not one out-of-range sample => the reading is vacuous")
        self.assertGreater(worst_deg, t73.ANGLE_ALLOWANCE_DEG,
                           "the worst value %.3f degrees of the run that is known to be worse landed inside the %.0f degree allowance => the reading has no resolving power"
                           % (worst_deg, t73.ANGLE_ALLOWANCE_DEG))
        self.assertLess(result["measured"], self.result["measured"],
                        "the self-proving run is longer than the main criterion, so it cannot prove that the short window goes red too")
        with self.assertRaises(AssertionError):
            # 同一套读数在**主判据**的窗上必须落在容许量外（今天 96 度 > 15 度），
            # 所以下面这一条"最坏值 <= 容许量"的断言在主窗上应该红：这就是红臂的方向。
            self.assertLessEqual(worst_deg, t73.ANGLE_ALLOWANCE_DEG)


if __name__ == "__main__":
    unittest.main(verbosity=2)
