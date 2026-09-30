#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/agents/test-disciplines.md` 的**契约词句**，以及它自己写着「文档契约判据住哪」的那一节。

来源：`tests/test_02_discipline_docs.py::AgentsMdStatesTheTwoDisciplinesTest` 里判**契约正文**的那 5 条
（票 02 的契约钉）。★ 切分：判「`AGENTS.md` 指得到契约」那一条**留在主套件**（那是 agent 入口机制，
不是文档内容），其余 5 条搬到这里。

★ 会失败的路径（逐条）★

* 第 1 条的 6 个词里删掉任一个（例如 `自证不算证据`）⇒ 红；
* 第 2 条的 4 个词里删掉任一个（例如 `取回命令`）⇒ 红；
* `[SKIP-CENSUS]` / `tests/run_all.py` / `tests/ground_truth.py` / `tools/vendor_refs.py` 任一个不再被契约点名 ⇒ 红；
* 跳过边界那两句或 `skip数当前基线0条` 被删 ⇒ 红；
* 契约里不再写文档契约判据的住处 / 入口 / 纪律 ⇒ `TheDocVerifyEntryPointIsWrittenIntoTheContractTest` 红。
"""
import unittest

import doc_support


class TheContractStatesTheTwoDisciplinesTest(unittest.TestCase):
    """★ 主钉 ★ 契约正文：两条规矩的全文（16 个词）都要在。"""

    @classmethod
    def setUpClass(cls):
        cls.doc = doc_support.flat(doc_support.read("docs", "agents", "test-disciplines.md"))

    def test_rule_one_is_a_failing_path_for_every_guard(self):
        for needle in ("会失败的路径", "反证", "正控", "先红", "转绿", "自证不算证据"):
            self.assertIn(needle, self.doc, "测试准则第 1 条缺 %r" % needle)

    def test_rule_two_is_the_skip_contract_with_reason_and_every_path(self):
        for needle in ("跳过用例必须打印", "找过的所有路径", "找过的全部候选路径", "取回命令"):
            self.assertIn(needle, self.doc, "测试准则第 2 条缺 %r" % needle)

    def test_both_rules_name_their_enforcement_mechanism(self):
        """纪律要能被人拿去当验收依据 —— 所以必须点名机制，而不是「应当注意」。"""
        self.assertIn("[SKIP-CENSUS]", self.doc, "第 2 条要点名 run_all.py 的 [SKIP-CENSUS]")
        self.assertIn("tests/run_all.py", self.doc)
        self.assertIn("tests/ground_truth.py", self.doc, "第 2 条要点名真值定位的唯一实现")
        self.assertIn("tools/vendor_refs.py", self.doc, "第 2 条要点名 vendor 参考源定位的唯一实现")

    def test_the_skip_boundary_is_written_down(self):
        """跳过与红的分界必须写清楚（否则「跳过」迟早变成「看起来绿」）。"""
        # flat() 把空白全去掉，所以判据里也不许带空格。
        for needle in ("显式指定了却不在", "整体不在本机"):
            self.assertIn(needle, self.doc, "测试准则缺 %r" % needle)

    def test_the_skip_budget_is_written_down_and_is_zero(self):
        """基线 0 条：skip 不许悄悄长回来（想加一条就得改这一行 —— 那是一次有意识的决定）。"""
        self.assertIn("skip数当前基线0条", self.doc,
                      "测试准则必须把 skip 基线写成「0 条」（当前契约）")


class TheDocVerifyEntryPointIsWrittenIntoTheContractTest(unittest.TestCase):
    """契约必须写下**文档契约判据住哪、默认不跑、以及它们照样要有会失败的路径**。"""

    def test_the_contract_names_the_doc_verify_suite_and_its_entry_point(self):
        doc = doc_support.flat(doc_support.read("docs", "agents", "test-disciplines.md"))
        for needle in ("docs/verify/", "docs/verify/run_all.py", "默认不进全量", "0-skip基线",
                       "会失败的路径"):
            self.assertIn(needle, doc, "契约里没有写文档契约判据的住处/入口/纪律：缺 %r" % needle)
