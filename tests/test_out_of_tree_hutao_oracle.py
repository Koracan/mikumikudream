#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**仓库外档**（out-of-tree tier）：需要第三方资产、干净克隆上必然 skip 的检查。

本模块只有一条用例，它依赖两样**进不了仓库**的东西：

  * `hutao.pmx` / `tok-baked-hutao.vmd` —— 第三方模型与动作（ADR-0005：第三方字节不进仓库），
    放在**真值现场** `.dsh/ground/` 下；
  * **saba oracle harness** —— 由 `tools/fetch_saba_harness.bat` 按 pin 重建（配方进 git，在 `tools/saba_harness/`）。

为什么单独一个模块（而不是留在 `tests/test_04_eval.py` 里）：**让「本机跑不了的检查」一眼可见**。
留在原地时它只贡献一个 `skipped=N` 的数字，谁也看不出来少的是哪一条、为什么少。

规矩 2（AGENTS.md）：本模块的 skip 必须点名缺的文件、列出找过的全部候选路径、给出取回命令 ——
这些都由 `tests/ground_truth.py`（真值现场）与 `tools/vendor_refs.py`（vendor 参考源）两份实现给出，
本模块**不自己拼路径**，也不复制 `test_04_eval.py` 里的 helper（那是一份活副本）。

判据与容差**一字未改**（超差比例 1% / 最大绝对 3e-3 / 最大相对 1e-2；见 plan §12 与票 04）。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现

# helper 复用「仓库内档」那一份（复制一份就是第二份活副本）：
from test_04_eval import (ORACLE_TOL, dump_bones, inspect_json,  # noqa: E402
                          oracle_compare, saba_dump, saba_oracle_paths)

DSH = gt.dsh_dir()
HUTAO = DSH + "/ground/hutao/hutao.pmx"
TOK_BAKED = DSH + "/ground/tok-baked-hutao.vmd"


class HutaoOutOfTreeOracleTest(unittest.TestCase):
    """真实规模的第三方资产 × saba：超差比例 / 最大绝对 / 最大相对有界。

    残差的来源是 saba 的贝塞尔二分（e=1e-5）在退化曲线上的残差，不是我们求值顺序的差异；
    实测超差样本 33/5250、最大绝对 2.07e-3（全在手指上）。上界钉在 1% / 3e-3 / 1e-2，超界打印明细。
    """

    def setUp(self):
        # 缺 harness ⇒ SkipTest（理由来自 vendor_refs：缺哪一份 + 全部候选 + 取回命令）；
        # 显式指定却缺 ⇒ AssertionError ⇒ 红。
        saba_oracle_paths()

    def test_hutao_baked_walk_is_within_bounded_residual(self):
        """与 saba 逐样本比 0..20 帧（250 骨 × 21 帧 = 5250 样本），三条界都要满足。"""
        # 规矩 2：真值现场在、而这条用例要的**具体文件**不在 ⇒ **红**（不是 skip）。
        missing = [path for path in (HUTAO, TOK_BAKED) if not os.path.isfile(path)]
        self.assertEqual([], missing,
                         "真值现场里缺这条用例要的第三方资产（现场在而具体文件不在 ⇒ 红）：%s"
                         % "; ".join(missing))
        # 这份 baked 动作把 4 条 IK 链在第 0 帧就关掉了 → 全骨骼的 FK 比对不需要 --exclude-bone
        hutao = inspect_json(HUTAO, TOK_BAKED)
        self.assertEqual(len(hutao["motion"]["ik_tracks"]), 4)
        for track in hutao["motion"]["ik_tracks"]:
            self.assertFalse(track["keyframes"][0]["enabled"], track["bone_name"])
        ours, proc = dump_bones(HUTAO, "t04_oracle_hutao.jsonl", TOK_BAKED, 0, 20)
        theirs = saba_dump("t04_oracle_hutao_saba.jsonl", HUTAO, TOK_BAKED, 0, 20)
        code, out, report = oracle_compare(ours, theirs, ORACLE_TOL, ["--key", "idx"])
        detail = json.dumps({k: report[k] for k in
                             ("paired_samples", "over_tolerance", "max_abs_err", "max_abs_err_at",
                              "max_rel_err", "max_rel_err_at")}, ensure_ascii=False)
        self.assertGreater(report["paired_samples"], 4000)
        self.assertLessEqual(report["over_tolerance"], max(1, report["paired_samples"] // 100), detail)
        self.assertLessEqual(report["max_abs_err"], 3e-3, detail)
        self.assertLessEqual(report["max_rel_err"], 1e-2, detail)


if __name__ == "__main__":
    unittest.main()
