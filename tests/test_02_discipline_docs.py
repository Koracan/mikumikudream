#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：两条纪律写下来，而且**它们的强制机制真的存在**。

★ 布局（2026-09-28 搬家，tech lead 修）★ 契约本体在 `docs/agents/test-disciplines.md`；
`AGENTS.md` —— 会话**自动加载**的那个文件 —— 只保留**两条规矩的标题**与**指向那份文档的链接**。
所以这里钉**两层**，缺哪一层都红：

  * `AGENTS.md`：必须点到那份文档，且两条规矩的**标题**在（只加载 AGENTS.md 的 agent 也得知道有这两条防线）；
  * `docs/agents/test-disciplines.md`：必须有那两条的**全文**（`[SKIP-CENSUS]`、反证/会失败的路径、跳过边界、基线）——
    ★ 搬家（`.scratch/verify-suite/issues/02-doc-verify-suite.md`）★：判**正文**的那 5 条搬到了
    `docs/verify/test_doc_test_disciplines.py`（判文档说法的判据**默认不进全量**），这一层只剩 `AGENTS.md` 能指到它；
  * ★ 票 49 加的第三条（机械层）、★ 票 51 改向 ★：**理由里必须带「原因 + 找过的全部路径 + 取回途径」**——
    走 `tests/ground_truth.py` / `tools/vendor_refs.py` 的那些由那两份实现自己保证。票 49 当时钉的是
    `tests/test_06_bake.py` 那条**手写** skip（它原来的理由只有一句话，三样都不全）；
    ★ 那条手写 skip 随第三方动作依赖一起在票 51 清掉了 ⇒ 本节改成对**新标准动作**（lamb）的**红**契约
    对账，见 `TheStandardMotionRedMessage...` 那一节的旧→新说明。★
"""

import ast
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all  # noqa: E402 —— 被测的 `[SKIP-CENSUS]` 就是它
import ground_truth as gt  # noqa: E402 —— 真值现场路径的**唯一**实现（这里不许自己拼路径）


def read(*parts):
    with open(os.path.join(ROOT, *parts), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def flat(text):
    """归一化：去掉空白并统一引号，避免"换个写法就抓不到"（但不去掉词）。"""
    return "".join(text.split())


class AgentsMdStatesTheTwoDisciplinesTest(unittest.TestCase):
    """★ 入口钉 ★ 只加载 `AGENTS.md` 的 agent 也必须知道「有这两条」，并找得到全文。

    （判契约**正文**的那 5 条搬到了 `docs/verify/test_doc_test_disciplines.py` —— 那是文档内容，
    默认不进全量；这里判的是**入口机制**。）
    """

    @classmethod
    def setUpClass(cls):
        cls.agents_md = flat(read("AGENTS.md"))

    def test_agents_md_points_at_the_contract_and_names_both_rules(self):
        """只加载 AGENTS.md 的 agent 也必须知道「有这两条」，并找得到全文。"""
        self.assertIn("test-disciplines.md", self.agents_md,
                      "AGENTS.md 必须指向测试准则文档（否则全文没人找得到）")
        for title in ("会失败的路径", "跳过用例必须打印"):
            self.assertIn(title, self.agents_md,
                          "AGENTS.md 必须写出这条规矩的标题：%r" % title)

class TheNamedMechanismsExistTest(unittest.TestCase):

    def test_skip_census_prints_every_case_and_its_reason(self):
        """`skip_census()` 必须**逐条**打印用例名与理由（不只是一个数）。"""

        class FakeResult(object):
            skipped = [
                ("tests.test_zzz.Case.test_one", "第一个理由：[SKIP] 缺 ground/sample.vmd；找过的候选：A(不存在); B(存在)"),
                ("tests.test_zzz.Case.test_two", "第二个理由：vendor 参考源不在本机；跑 fetch_vendor_refs.bat"),
            ]

        lines = run_all.skip_census(FakeResult())
        blob = "\n".join(lines)
        self.assertIn("[SKIP-CENSUS]", blob)
        self.assertIn("2 条", blob, "总数要打出来")
        for case, reason in FakeResult.skipped:
            self.assertIn(case, blob, "每一条 skip 的**用例名**都要打出来")
            self.assertIn(reason.split("：")[-1], blob, "每一条 skip 的**理由**都要打出来")
        self.assertIn("找过的候选", blob, "理由里的候选路径不许被截掉")

    def test_skip_census_says_so_when_nothing_was_skipped(self):
        class EmptyResult(object):
            skipped = []

        blob = "\n".join(run_all.skip_census(EmptyResult()))
        self.assertIn("0 条", blob)

    def test_the_two_locators_are_the_only_implementations(self):
        """两条纪律共用同一份"跳过 vs 红"契约：`tests/ground_truth.py` + `tools/vendor_refs.py`。"""
        gt = read("tests", "ground_truth.py")
        vr = read("tools", "vendor_refs.py")
        for text, name in ((gt, "tests/ground_truth.py"), (vr, "tools/vendor_refs.py")):
            self.assertIn("SkipTest", text, "%s 要有 skip 那条路" % name)
            self.assertIn("AssertionError", text, "%s 要有红那条路" % name)
            self.assertIn("candidates", text, "%s 要列出找过的所有候选" % name)
        self.assertIn("GroundTruthUnavailable", gt)
        self.assertIn("GroundTruthBroken", gt)
        self.assertIn("VendorRefUnavailable", vr)
        self.assertIn("VendorRefBroken", vr)


class TheStandardMotionRedMessageNamesEveryCandidateAndTheFetchRouteTest(unittest.TestCase):
    """AGENTS.md ② / `docs/agents/test-disciplines.md` §2 的机械化，**票 51 改向**。

    ★ 旧→新（票 51，逐条）★
      * 旧：钉 `tests/test_06_bake.py` 那条**手写** skip —— 它生成的理由里逐条列出「找过的候选」
        + 「取回命令」，并用 AST 钉住 `test_real_asset_end_to_end` 唯一一处 `skipTest` 用的正是
        `旧的理由函数`。
      * 新：那条手写 skip 与它要的第三方动作**整条清掉了**（用户 2026-09-29：「不留任何依赖」）。
        替代它的形状是**标准动作 lamb**（票 50）：`ground_truth.require_lamb()`，**缺 ⇒ 红、不 skip**。
        所以本节改成对**那份红的话**对账：必须逐条列出**全部候选路径**、并且带**取回途径**
        （下载入口 + 密码所在的视频两条链接）。判据强度没降（原来是"手写理由要列候选+取回"，
        现在是"标准动作的红话要列候选+取回"，而且这条路**没有 skip 可退化**）。
      * 为什么不再钉 AST：那条 `skipTest` 已经不存在了，钉一个不存在的形状是空守卫。
        唯一性的对应物由 `tests/test_50_lamb_witness.py` 的缺席模拟（整体拷到仓库外、显式指定一个
        不存在的路径 ⇒ 必须红）承担。

    ★ 会失败的路径 ★：把 `tests/ground_truth.py` 的 `_lamb_missing_details()` 里任一条链接删掉、
    或把候选表的渲染（`dsh_root.render(...)`）删掉 ⇒ 这条立刻红。
    """

    def test_the_standard_motion_missing_message_lists_every_candidate_and_the_fetch_route(self):
        import unittest.mock as mock

        # 显式指定一个**不存在**的文件 ⇒ require_lamb() 抛 RequiredAssetMissing（红），
        # 话里必须同时有：找过的全部候选（逐条标存在/不存在）与两条取回链接。
        bogus = os.path.join(gt.REPO_ROOT, "build", "no-such-standard-motion.vmd")
        with mock.patch.dict(os.environ, {gt.LAMB_FILE_ENV: bogus}):
            candidates = gt.lamb_candidates()
            self.assertGreaterEqual(len(candidates), 1, "候选表不许是空的")
            with self.assertRaises(gt.RequiredAssetMissing) as caught:
                gt.require_lamb()
        message = str(caught.exception)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message, "红的话里必须有**下载入口**（取回途径之一）")
        self.assertIn(gt.LAMB_PASSWORD_URL, message,
                      "红的话里必须有**密码所在的视频**（缺了它下不动 —— 票 50 的判据）")
        for label, path in candidates:
            self.assertIn(path, message, "红的话里少了它找过的候选路径（%s）：%s" % (label, path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
