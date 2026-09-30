#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档契约套件（`docs/verify/`）的**存在性**安全网。

为什么要有这一条：判**文档说法**的判据**默认不进全量**（用户 2026-09-30 的裁决，见
`.scratch/verify-suite/issues/02-doc-verify-suite.md`）⇒「没人跑」与「文件被悄悄删掉」看起来一模一样。
这一条留在全量里，只判**入口在、判据面没缩、README 写着规矩**；它**不判任何文档内容**（那些在那边判）。

★ 会失败的路径 ★

  * 删掉 `docs/verify/run_all.py` ⇒ 红；
  * 删掉 `docs/verify/` 里任一模块（模块数/用例数掉到下限以下）⇒ 红并点名入口报的那张表；
  * 删掉 `docs/verify/README.md` 的入口 / 0-skip 基线 / 「只搬文档判据」规矩 ⇒ 红。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNNER = os.path.join(ROOT, "docs", "verify", "run_all.py")
README = os.path.join(ROOT, "docs", "verify", "README.md")
PY = sys.executable

#: 下限（不是精确值）：`docs/verify/` 只会往里加判据，不会悄悄变少；要减就得同时改这一行。
MIN_MODULES = 5
MIN_TESTS = 16


def run_list():
    proc = subprocess.run([PY, RUNNER, "--list"], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


class TheDocVerifySuiteIsStillThereTest(unittest.TestCase):

    def test_the_runner_exists_and_lists_its_modules(self):
        self.assertTrue(os.path.isfile(RUNNER), "文档契约判据的入口不在：%s" % RUNNER)
        rc, out = run_list()
        self.assertEqual(0, rc, "`docs/verify/run_all.py --list` 不是绿的：\n" + out)
        census = re.search(r"\[DOC-VERIFY\] 模块 (\d+) 个 / 用例 (\d+) 条", out)
        self.assertIsNotNone(census, "入口必须报出模块数与用例数：\n" + out)
        modules, tests = int(census.group(1)), int(census.group(2))
        self.assertGreaterEqual(modules, MIN_MODULES, "文档判据的模块数掉到下限以下了：\n" + out)
        self.assertGreaterEqual(tests, MIN_TESTS, "文档判据的用例数掉到下限以下了：\n" + out)
        listed = re.findall(r"^\s*\d+\s+(docs/verify/\S+[.]py)\s*$", out, re.M)
        self.assertEqual(len(listed), modules, "逐模块那张表必须把每个模块都列出来：\n" + out)
        for path in listed:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path.replace("/", os.sep))),
                            "报告里的模块不在盘上：%s" % path)

    def test_the_readme_says_how_to_run_it_and_keeps_the_zero_skip_baseline(self):
        self.assertTrue(os.path.isfile(README), "文档契约判据的 README 不在：%s" % README)
        with open(README, "r", encoding="utf-8", errors="replace") as handle:
            readme = handle.read()
        for needle in ("docs/verify/run_all.py", "跳过 0 条", "只搬",
                       "tests/test_doc_verify_manifest.py"):
            self.assertIn(needle, readme, "README 缺 %r" % needle)


if __name__ == "__main__":
    unittest.main(verbosity=2)
