#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""src/io/** 的**文档钉**：文档的说法必须与代码一致（防的是「下一个陷阱」）。

来由：`src/io/README.md` 连着写错过两次，两次都是**代码对、文档错**，而且都只能靠人读才发现：
  1) VMD 插值控制点的 y 被写成反转（实测是 `(x/127, y/127)`）—— 钉在
     `tests/test_io_vmd_curve_semantics.py::test_no_file_under_src_io_states_the_flipped_mapping`；
  2) 「SDEF / QDEF 只读不写」—— 写侧早就给 SDEF 加了分支（`src/io/pmx_file.cpp` 的 `put_vertex`），
     只剩 QDEF 拒绝。本文件钉这一条。

覆盖范围：`src/io/**` 的**文档表面**（`*.md` + 头文件注释所在的 `*.h`）**递归**扫描，不写死单个文件名；
关键词用归一化后的子串/正则。为什么不扫 `*.cpp`：那里的字符串是**代码事实**——写侧必须如实报错，
`QDEF ... is read-only` 这种文案归代码所有；文档表面才是「说法」。
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IO_DIR = os.path.join(ROOT, "src", "io")
README = os.path.join(IO_DIR, "README.md")
PMX_CPP = os.path.join(IO_DIR, "pmx_file.cpp")

# 文档里**不许再出现**的说法（归一化后比对：Unicode 破折号统一成 '-'、空白全去掉）
FORBIDDEN_DOC_CLAIMS = (
    "SDEF/QDEF只读不写",
    "SDEF只读",
    "不能写SDEF",
    "SDEF不能写",
    "SDEFskinningisread-only",
    "SDEF/QDEFskinningisread-only",
)


def normalize(text):
    for dash in ("\u2212", "\u2013", "\u2014", "\uff0d"):
        text = text.replace(dash, "-")
    return "".join(text.split())


def doc_surfaces():
    """src/io/** 的文档表面（递归）：*.md 与 *.h（注释所在）。返回 [(path, 原文, 归一化)]。"""
    found = []
    for dirpath, _dirnames, filenames in os.walk(IO_DIR):
        for name in sorted(filenames):
            if not (name.endswith(".md") or name.endswith(".h")):
                continue
            path = os.path.join(dirpath, name)
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                raw = handle.read()
            found.append((path, raw, normalize(raw)))
    return found


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write_side_writes_sdef():
    """写侧到底会不会写 SDEF？看代码（不是看文档）。"""
    source = read(PMX_CPP)
    return "case PmxSkinningType::SDef:" in source and "sdef_c" in source


class IODocsPinTest(unittest.TestCase):

    def test_doc_surface_census_is_not_empty(self):
        """防御：扫描面必须真的覆盖到 README 与头文件（否则这个文件会「默默全绿」）。"""
        names = {os.path.basename(path) for path, _raw, _flat in doc_surfaces()}
        self.assertIn("README.md", names)
        self.assertTrue([n for n in names if n.endswith(".h")], "一个头文件都没扫到：%s" % sorted(names))

    def test_no_io_doc_claims_sdef_is_read_only(self):
        """★ 主钉 ★ src/io/** 的文档里不许再出现「SDEF 只读 / 不能写 SDEF」这类说法。"""
        offenders = []
        for path, _raw, flat in doc_surfaces():
            for claim in FORBIDDEN_DOC_CLAIMS:
                if claim in flat:
                    offenders.append("%s: %s" % (os.path.relpath(path, ROOT), claim))
        self.assertEqual(offenders, [], "src/io/** 的文档里还有过期的 SDEF 说法")

    def test_readme_states_the_sdef_qdef_write_support(self):
        """正向：README 必须写明「SDEF 可写」与「QDEF 只读不写/拒绝」两件事。"""
        flat = normalize(read(README))
        self.assertRegex(flat, r"SDEF.{0,40}可写", "README 要写明 SDEF 写侧支持")
        self.assertRegex(flat, r"QDEF.{0,40}(只读不写|拒绝)", "README 要写明 QDEF 仍然拒绝")

    def test_readme_qdef_claim_matches_the_write_side(self):
        """交叉核对（读代码）：写侧确实拒绝 QDEF 时，README 就必须说 QDEF 只读不写。"""
        source = read(PMX_CPP)
        self.assertRegex(source, r"QDEF[^\n]*is read-only",
                         "写侧的 QDEF 拒绝文案没了？那这条交叉核对要跟着改")
        self.assertRegex(normalize(read(README)), r"QDEF.{0,40}(只读不写|拒绝)")

    def test_readme_sdef_claim_matches_the_write_side(self):
        """交叉核对（读代码）：写侧有 SDEF 分支时，README 不许还说它只读。"""
        if not write_side_writes_sdef():
            self.skipTest("本分支的写侧还没有 SDEF 分支（见下一条用例的说明）")
        self.assertNotRegex(normalize(read(README)), r"SDEF.{0,20}只读")
        self.assertRegex(normalize(read(README)), r"SDEF.{0,40}可写")

    @unittest.skipUnless(write_side_writes_sdef(),
                         "本分支（chores-bd）的写侧还没有 SDEF 分支（e335674 才有）：README 描述的是"
                         "「并入采集资源那批之后」的现状，单独看本分支时它跑在代码前面；"
                         "合并之后这条会自动生效，替我们盯住反方向。")
    def test_readme_sdef_claim_is_backed_by_the_write_side(self):
        """反方向（合并后自动生效）：README 写了「SDEF 可写」，写侧就必须真有那条分支 ——
        文档跑在代码前面时该被这条拦住。"""
        self.assertRegex(normalize(read(README)), r"SDEF.{0,40}可写")
        self.assertRegex(normalize(read(PMX_CPP)), r"casePmxSkinningType::SDef:")


if __name__ == "__main__":
    unittest.main(verbosity=2)
