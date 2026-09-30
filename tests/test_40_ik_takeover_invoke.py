#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 40：ik_takeover 的**交互入口**（invoke）与它的无头兄弟（execute）的判据驱动。

CLI 缝测不出这条判据：CLI 只走 execute，Python 的 invoke_operator 是 NotImplementedError
（src/cli/embedded_python.cpp），GUI 的会话是票 17 的地盘。载体是 `src/eval/ik_takeover_probe_operator.cpp`
（自检算子 `ik_takeover_probe`，与 eval_probe / physics_selftest 同一个形状）：**它自己搭起会话
（栈上的 Scene + 一份派生出来的图），再走真的 run_operator_invoke("ik_takeover", ...)** ——
即 GUI 将来调的那个入口，而不是它的复制品。

★ 这是**强判据**而不是自证：本文件（Python，独立的一遍）自己用 **CLI** 把同一件事做两遍 ——
`ik_graph_from_model` 建图、`ik_takeover --frame N` 接管 —— 再把自检算子从**会话**那条路写出来的
三份证据文本与 CLI 那两份**按字节 + sha256** 比：
    pre_graph（派生） == CLI 建出来的图           （派生一份实现、两条前端）
    invoke_graph       == CLI 接管后的图           （交互入口一份核心）
    并且 invoke_graph  == execute_graph            （两条入口同一份核心，算子在内部已经断言）

跑两份资产：仓库内的单腿 IK 样机，与那份**必需但不可提交**的完整人物模型（miku：10 条自带 IK /
47 个链节 —— 交互入口在 N 条约束的图上也要成立）。miku 缺了按 tests/ground_truth.py 的纪律**报红**。

跑法：<python> tests/run_all.py（或 cmd //c tools\\test.bat）
"""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt  # noqa: E402  —— 不可提交资产定位的**唯一**实现

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t40_invoke")

#: 自检算子的检查数（删掉一条检查必须让这一条红，而不是「看起来还是绿的」）。
EXPECTED_CHECKS = 45

#: 单腿 IK 样机的动作：左足ＩＫ 在帧 0..14 关、15..29 开、30 起关（tests/test_02_fixtures.py:451-454
#: 与 tests/test_08b_fk_to_ik_snapshot.py:73 都钉着 0/15/30 三个记录帧）。所以「IK 开着的那一帧」用 20、
#: 「这一帧这条 IK 关着」用 12 —— 后者正是票 19 实测过的那个静默 no-op 帧。
ON_FRAME = 20
OFF_FRAME = 12
IK_BONE = "左足ＩＫ"


def sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


class IkTakeoverInvokeTest(unittest.TestCase):

    def assert_both_entries_agree(self, label, model, motion):
        out_dir = os.path.join(WORK, label)
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        cli_pre = os.path.join(out_dir, "cli-pre.ikgraph")
        cli_marked = os.path.join(out_dir, "cli-marked.ikgraph")
        pre = os.path.join(out_dir, "probe-pre.ikgraph")
        invoke = os.path.join(out_dir, "probe-invoke.ikgraph")
        execute = os.path.join(out_dir, "probe-execute.ikgraph")

        # ---- 独立的一遍 ①：CLI 建图（N 条约束）----
        derive = run_mmdm("ik_graph_from_model", "--model", model, "--bindings", cli_pre)
        self.assertEqual(derive.returncode, 0, "%s：ik_graph_from_model 失败：%s%s" % (label, derive.stdout, derive.stderr))
        self.assertIn("takeover.count=0", open(cli_pre, encoding="utf-8").read(),
                      "%s：刚派生出来的图不该有任何接管帧" % label)

        # ---- 独立的一遍 ②：CLI 接管同一帧（execute 那条路）----
        shutil.copyfile(cli_pre, cli_marked)
        mark = run_mmdm("ik_takeover", "--model", model, "--bindings", cli_marked, "--frame", str(ON_FRAME))
        self.assertEqual(mark.returncode, 0, "%s：CLI ik_takeover 失败：%s%s" % (label, mark.stdout, mark.stderr))
        cli_text = open(cli_marked, encoding="utf-8").read()
        self.assertIn("takeover.count=1", cli_text, "%s：CLI 那份图里没有接管帧" % label)
        self.assertIn("takeover.0.frame=%d" % ON_FRAME, cli_text, "%s：CLI 标的不是帧 %d" % (label, ON_FRAME))

        # ---- 自检算子：会话那条路（真的 invoke 入口）----
        proc = run_mmdm("ik_takeover_probe", "--model", model, "--motion", motion, "--chain", IK_BONE,
                        "--frame", str(ON_FRAME), "--off_frame", str(OFF_FRAME),
                        "--pre_graph", pre, "--invoke_graph", invoke, "--execute_graph", execute)
        text = proc.stdout + proc.stderr
        print(text, end="")
        self.assertEqual(proc.returncode, 0, "%s：自检算子红了：%s" % (label, text))
        self.assertIn("%d/%d checks passed" % (EXPECTED_CHECKS, EXPECTED_CHECKS), text,
                      "%s：检查数不是 %d 条全过（删检查也要红）" % (label, EXPECTED_CHECKS))

        # ---- ★ 三份证据文本按字节 + sha256 对账（两条前端、两条入口）★ ----
        for name, left, right in (("派生图（probe vs CLI）", pre, cli_pre),
                                  ("接管后的图（invoke vs CLI）", invoke, cli_marked),
                                  ("两条入口的图（invoke vs execute）", invoke, execute)):
            left_bytes, right_bytes = read_bytes(left), read_bytes(right)
            self.assertTrue(left_bytes, "%s：%s 是空的" % (label, left))
            self.assertEqual(len(left_bytes), len(right_bytes),
                             "%s：%s 的字节数不同（%d vs %d）" % (label, name, len(left_bytes), len(right_bytes)))
            self.assertEqual(hashing.sha256_bytes(left_bytes), hashing.sha256_bytes(right_bytes),
                             "%s：%s 的 sha256 不同" % (label, name))
            self.assertEqual(left_bytes, right_bytes, "%s：%s 不是逐字节相同" % (label, name))

    def test_fixture_single_leg_ik(self):
        self.assert_both_entries_agree("single-leg-ik", os.path.join(FIXTURES, "single-leg-ik.pmx"),
                                       os.path.join(FIXTURES, "single-leg-ik.vmd"))

    def test_full_character_model_miku_ten_chains(self):
        miku = gt.require_miku()
        # 同一份仓库内的动作驱动她：左足ＩＫ 与 左ひざ 这些骨名两份资产都有（跨 fixture，票 29 的同一口径）。
        self.assert_both_entries_agree("miku", miku, os.path.join(FIXTURES, "single-leg-ik.vmd"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
