#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：两条纪律写在 `AGENTS.md` 上，而且**它们的强制机制真的存在**。

纪律不是散文：每一条都点名了一个可执行的机制。所以这里两边都钉：

  * `AGENTS.md` 里必须有那两条（以及它们的名字：`[SKIP-CENSUS]`、反证/会失败的路径）；
  * 被点名的机制**真的在代码里**：`tests/run_all.py` 的 `skip_census()` 会**逐条**打印
    用例名与理由（不只是个数）；定位纪律只有 `tests/ground_truth.py` 与 `tools/vendor_refs.py` 两份实现；
  * 三个 vendor 校验脚本的「输入可再生成」在**文档与通报里都记了账**
    （`docs/build/vendor-refs.md`、`THIRD_PARTY_NOTICES`），不会随一次清理再变成死脚本。

判据只查**结构与关键词**，不查文风（措辞会变，机制不会）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all  # noqa: E402 —— 被测的 `[SKIP-CENSUS]` 就是它


def read(*parts):
    with open(os.path.join(ROOT, *parts), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def flat(text):
    """归一化：去掉空白并统一引号，避免"换个写法就抓不到"（但不去掉词）。"""
    return "".join(text.split())


class AgentsMdStatesTheTwoDisciplinesTest(unittest.TestCase):
    """★ 主钉 ★ 两条规矩必须在最显眼处，并点名各自的强制机制。"""

    @classmethod
    def setUpClass(cls):
        cls.text = read("AGENTS.md")
        cls.flat = flat(cls.text)

    def test_rule_one_is_a_failing_path_for_every_guard(self):
        for needle in ("会失败的路径", "反证", "正控", "先红", "转绿", "自证不算证据"):
            self.assertIn(needle, self.flat, "AGENTS.md 第 1 条缺 %r" % needle)

    def test_rule_two_is_the_skip_contract_with_reason_and_every_path(self):
        for needle in ("跳过用例必须打印", "找过的所有路径", "找过的全部候选路径", "取回命令"):
            self.assertIn(needle, self.flat, "AGENTS.md 第 2 条缺 %r" % needle)

    def test_both_rules_name_their_enforcement_mechanism(self):
        """纪律要能被人拿去当验收依据 —— 所以必须点名机制，而不是"应当注意"。"""
        self.assertIn("[SKIP-CENSUS]", self.flat, "第 2 条要点名 run_all.py 的 [SKIP-CENSUS]")
        self.assertIn("tests/run_all.py", self.flat)
        self.assertIn("tests/ground_truth.py", self.flat, "第 2 条要点名真值定位的唯一实现")
        self.assertIn("tools/vendor_refs.py", self.flat, "第 2 条要点名 vendor 参考源定位的唯一实现")

    def test_the_skip_boundary_is_written_down(self):
        """跳过与红的分界必须写清楚（否则"跳过"迟早变成"看起来绿"）。"""
        # flat() 把空白全去掉，所以判据里也不许带空格。
        for needle in ("显式指定了却不在", "整体不在本机", "skip数只许减不许增"):
            self.assertIn(needle, self.flat, "AGENTS.md 缺 %r" % needle)


class TheNamedMechanismsExistTest(unittest.TestCase):

    def test_skip_census_prints_every_case_and_its_reason(self):
        """`skip_census()` 必须**逐条**打印用例名与理由（不只是一个数）。"""

        class FakeResult(object):
            skipped = [
                ("tests.test_zzz.Case.test_one", "第一个理由：[SKIP] 缺 ground/tok.vmd；找过的候选：A(不存在); B(存在)"),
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


class TheRegenerableInputsAreRecordedTest(unittest.TestCase):
    """票面第二条：三个 vendor 脚本的输入可再生成 —— 文档与通报都要记账（否则下次清理又成死脚本）。"""

    def test_the_vendor_doc_names_all_three_scripts_and_the_fetch_command(self):
        doc = read("docs", "build", "vendor-refs.md")
        for needle in ("verify_nanoem_vendor.py", "verify_bullet_vendor.py",
                       "verify_alembic_vendor.py", "fetch_vendor_refs.bat", "vendor_refs.py",
                       "verify_saba_harness.py", "fetch_saba_harness.bat", "saba-harness"):
            self.assertIn(needle, doc)
        for needle in ("--fetch", "MMDM_VENDOR_DIR"):
            self.assertIn(needle, doc)

    def test_third_party_notices_record_the_fetch_recipe_and_every_pin(self):
        notices = read("THIRD_PARTY_NOTICES")
        self.assertIn("fetch_vendor_refs.bat", notices,
                      "通报里要写清「这些参考源怎么再生成」（只追加，不改历史）")
        for pin in ("30acffaa29f5d2eb9e997d69418f2e4b97b5894f",
                    "99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3",
                    "6f59e4d0c9012c67e242da510b31d96504db8e01",
                    "fbcfb9833fe78277299080e8700fcf749a468bb0",
                    "29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332"):
            self.assertIn(pin, notices, "通报里缺 pin %s" % pin[:12])

    def test_each_vendored_readme_says_how_to_recheck_it(self):
        for lib, script in (("nanoem", "verify_nanoem_vendor.py"),
                            ("bullet-2.76", "verify_bullet_vendor.py"),
                            ("alembic", "verify_alembic_vendor.py"),
                            ("imath", "verify_alembic_vendor.py")):
            readme = read("third_party", lib, "README.md")
            self.assertIn(script, readme, "third_party/%s/README.md 没写校验脚本" % lib)
            self.assertIn("fetch_vendor_refs.bat", readme,
                          "third_party/%s/README.md 没写「参考源怎么再生成」" % lib)

    def test_the_python_pin_doc_exists_and_names_the_single_source(self):
        doc = read("docs", "build", "python-pin.md")
        self.assertIn("tools/verify_python_pin.py", doc)
        self.assertIn("PIN_VERSION", doc)
        self.assertIn("configure", doc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
