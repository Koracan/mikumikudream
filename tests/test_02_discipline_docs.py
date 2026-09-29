#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：两条纪律写下来，而且**它们的强制机制真的存在**。

★ 布局（2026-09-28 搬家，tech lead 修）★ 契约本体在 `docs/agents/test-disciplines.md`；
`AGENTS.md` —— 会话**自动加载**的那个文件 —— 只保留**两条规矩的标题**与**指向那份文档的链接**。
所以这里钉**两层**，缺哪一层都红：

  * `AGENTS.md`：必须点到那份文档，且两条规矩的**标题**在（只加载 AGENTS.md 的 agent 也得知道有这两条防线）；
  * `docs/agents/test-disciplines.md`：必须有那两条的**全文**（`[SKIP-CENSUS]`、反证/会失败的路径、跳过边界、基线）；
  * ★ 票 49 加的第三条（机械层）★：**手写的 skip 理由**也得带「原因 + 找过的全部路径 + 取回命令」——
    走 `tests/ground_truth.py` / `tools/vendor_refs.py` 的那些由那两份实现自己保证；**手写**的那条
    （`tests/test_06_bake.py::test_real_asset_end_to_end`）原先只有一句 "no tok.vmd … near hutao.pmx"，
    所以这里给它一条逐条对账的守卫。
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
    """★ 主钉 ★ 契约在文档里，**入口必须点到它** —— 两层都要在。"""

    @classmethod
    def setUpClass(cls):
        # 入口：会话自动加载的那个文件。它不必装全文，但必须点到契约、且让人看得见有哪两条规矩。
        cls.agents_md = flat(read("AGENTS.md"))
        # 契约本体。
        cls.doc = flat(read("docs", "agents", "test-disciplines.md"))

    def test_agents_md_points_at_the_contract_and_names_both_rules(self):
        """只加载 AGENTS.md 的 agent 也必须知道「有这两条」，并找得到全文。"""
        self.assertIn("test-disciplines.md", self.agents_md,
                      "AGENTS.md 必须指向测试准则文档（否则全文没人找得到）")
        for title in ("会失败的路径", "跳过用例必须打印"):
            self.assertIn(title, self.agents_md,
                          "AGENTS.md 必须写出这条规矩的标题：%r" % title)

    def test_rule_one_is_a_failing_path_for_every_guard(self):
        for needle in ("会失败的路径", "反证", "正控", "先红", "转绿", "自证不算证据"):
            self.assertIn(needle, self.doc, "测试准则第 1 条缺 %r" % needle)

    def test_rule_two_is_the_skip_contract_with_reason_and_every_path(self):
        for needle in ("跳过用例必须打印", "找过的所有路径", "找过的全部候选路径", "取回命令"):
            self.assertIn(needle, self.doc, "测试准则第 2 条缺 %r" % needle)

    def test_both_rules_name_their_enforcement_mechanism(self):
        """纪律要能被人拿去当验收依据 —— 所以必须点名机制，而不是"应当注意"。"""
        self.assertIn("[SKIP-CENSUS]", self.doc, "第 2 条要点名 run_all.py 的 [SKIP-CENSUS]")
        self.assertIn("tests/run_all.py", self.doc)
        self.assertIn("tests/ground_truth.py", self.doc, "第 2 条要点名真值定位的唯一实现")
        self.assertIn("tools/vendor_refs.py", self.doc, "第 2 条要点名 vendor 参考源定位的唯一实现")

    def test_the_skip_boundary_is_written_down(self):
        """跳过与红的分界必须写清楚（否则"跳过"迟早变成"看起来绿"）。"""
        # flat() 把空白全去掉，所以判据里也不许带空格。
        for needle in ("显式指定了却不在", "整体不在本机"):
            self.assertIn(needle, self.doc, "测试准则缺 %r" % needle)

    def test_the_skip_budget_is_written_down_and_is_zero(self):
        """基线 0 条：skip 不许悄悄长回来（想加一条就得改这一行 —— 那是一次有意识的决定）。"""
        self.assertIn("skip数当前基线0条", self.doc,
                      "测试准则必须把 skip 基线写成「0 条」（当前契约）")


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


class HandWrittenSkipReasonsAlsoNameTheirCandidatesAndFetchCommandTest(unittest.TestCase):
    """AGENTS.md ② / `docs/agents/test-disciplines.md` §2 的机械化：**手写**的 skip 理由也要带三样。

    ★ 会失败的路径 ★（票 49 的判据）：把 `tests/test_06_bake.py` 的 `tok_motion_missing_reason()`
    里那段候选文本删掉（或把取回命令删掉）⇒ 这条立刻红。

    为什么只钉这一条（范围写明，不是"全仓扫描"）：票 49 点名的是它 —— 手写的 skip 里，这一条是
    「**自己列上几个路径去找一份可选输入**、找不到就跳过」那个形状。其他手写 skip 各有各的形状：
    `tests/test_03_motion.py` 那两条问的是**入库的** fixtures 在不在（不是外部资产）；
    `tests/test_25_interleaved_tracks.py` / `tests/test_31_fold_boundary.py` 那两条自己就带了
    「找过 + 取回命令」；`tests/test_io_docs_pins.py` 那条说的是"这个分支没有这东西"。
    """

    def test_the_bake_token_motion_skip_names_every_candidate_and_the_fetch_command(self):
        import test_06_bake as bake           # 被测的那条 skip 就在它里面

        model = gt.expected_path("hutao", "hutao.pmx")   # 只借一条「现场里会是这个名字」的路径
        candidates = bake.tok_motion_candidates(model)
        self.assertEqual(len(candidates), 3 * len(bake.TOK_MOTION_NAMES),
                         "候选表是「三个目录 × 每份源动作」，实测：%r" % (candidates,))
        self.assertGreaterEqual(len(candidates), 6)
        reason = bake.tok_motion_missing_reason(model, candidates)
        for label, path in candidates:
            self.assertIn(path, reason, "skip 理由里少了它找过的路径（%s）：%s" % (label, path))
        self.assertIn("取回命令", reason, "AGENTS.md ②：理由里要**明写**取回命令这三个字")
        self.assertIn(bake.TOK_MOTION_FETCH, reason, "skip 理由里的取回命令与唯一那份取回说明不一致")

    def test_the_case_actually_calls_that_reason(self):
        """光有那份理由还不够：那条 `skipTest` 必须**真的**用它（否则守卫是空的 —— 票 33 的教训）。"""
        tree = ast.parse(read("tests", "test_06_bake.py"))
        calls = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "test_real_asset_end_to_end":
                calls.extend(inner for inner in ast.walk(node)
                             if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                             and inner.func.attr == "skipTest")
        self.assertEqual(len(calls), 1, "这条用例应当只有一处 skipTest，实测 %d 处" % len(calls))
        argument = calls[0].args[0]
        self.assertIsInstance(argument, ast.Call, "skip 的理由必须由函数生成，不许是一句手写短话")
        called = argument.func
        self.assertEqual(called.id if isinstance(called, ast.Name) else getattr(called, "attr", None),
                         "tok_motion_missing_reason",
                         "skip 的理由必须走 tok_motion_missing_reason()（原因 + 全部候选 + 取回命令）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
