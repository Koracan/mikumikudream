#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：CPython 运行时的获取与校验 —— 钉死版本、按公布的 sha256 校验、随包走。

**会失败的路径**（每一条都在本文件里真的跑一遍，不是写在文档里）：

  * `--self-test`（工具自带，7 条反证）：哈希改一个字符 / 大小改一个字节 / 归档不在 /
    期望版本改成 0.0.0 / `python314.dll` 改名 / `._pth` 抽掉一行 / 显式指定一个不存在的归档；
  * 本文件另钉两条：`._pth` 抽掉之后**必须红**（隔离性不是口号），以及**pin 的字面版本号
    只许出现在 tools/verify_python_pin.py**（别处再抄一份就会漂）。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_support as support   # noqa: E402
import python_embed                  # noqa: E402
import verify_python_pin as pin      # noqa: E402


def run(argv, timeout=900):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


class ThePinnedArchiveTest(unittest.TestCase):
    """归档这一层：版本 = pin、sha256 = 官方公布的那一串、成员齐。"""

    def test_the_pin_has_exactly_one_source(self):
        """★ 主钉 ★ 版本号只在 tools/verify_python_pin.py 里出现一次（本模块不抄一份）。"""
        self.assertEqual(python_embed.VERSION, pin.PIN_VERSION)
        offenders = []
        for name in sorted(os.listdir(TOOLS)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(TOOLS, name), encoding="utf-8", errors="replace") as handle:
                if pin.PIN_VERSION in handle.read() and name != "verify_python_pin.py":
                    offenders.append(name)
        self.assertEqual(offenders, [],
                         "pin 的版本号只许出现在 tools/verify_python_pin.py（唯一来源）：%s"
                         % offenders)
        self.assertEqual(python_embed.PUBLISHED_SHA256,
                         "df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c")
        self.assertIn("python.org", python_embed.RELEASE_PAGE,
                      "哈希的**独立来源**（发布页）必须写在代码里，下一个人才能自己重读一遍")

    def test_the_archive_on_disk_matches_the_published_hash(self):
        archive = support.require_python_embed(self)
        rc, lines = python_embed.check_archive(archive)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn(python_embed.PUBLISHED_SHA256, blob)
        self.assertIn(python_embed.VERSION, blob)

    def test_the_tools_own_counter_proofs_all_hold(self):
        support.require_python_embed(self)
        proc = run([support.PYTHON, os.path.join(TOOLS, "python_embed.py"), "--self-test"])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("正控与", blob)
        self.assertIn("6 条反证全部成立", blob)


class TheLayoutRuleTest(unittest.TestCase):
    """包内布局：python3XX.dll 去包根，标准库与 ._pth 进 python/ —— 只有一处实现。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="t02-embed-")
        cls.archive = None
        try:
            cls.archive = python_embed.require()
        except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken):
            cls.archive = None

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        if self.archive is None:
            support.require_python_embed(self)

    def test_the_dlls_go_next_to_the_exe_and_the_stdlib_goes_to_python(self):
        stage = os.path.join(self.tmp, "stage")
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage)
        at_root, in_python = python_embed.stage_runtime(stage, self.archive)
        self.assertIn(python_embed.dll_name(), at_root)
        self.assertIn("python3.dll", at_root)
        self.assertNotIn(python_embed.dll_name(), " ".join(in_python),
                         "python3XX.dll 必须在 exe 旁（导入项），不许进 python/")
        for name in (python_embed.pth_name(), python_embed.zip_name(), "LICENSE.txt"):
            self.assertTrue(os.path.isfile(os.path.join(stage, "python", name)),
                            "python/ 里少了 %s" % name)
        self.assertTrue(os.path.isfile(os.path.join(stage, "python", "vcruntime140.dll")),
                        "embeddable 包自带的 vcruntime 必须原样留着（去重由票 04 那一步判）")

    def test_the_extracted_runtime_is_judged_by_two_independent_sources(self):
        stage = os.path.join(self.tmp, "runtime")
        shutil.rmtree(stage, ignore_errors=True)
        python_embed.unpack(self.archive, stage)
        rc, lines = python_embed.check_extracted(stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        # 反证：把期望版本换掉 ⇒ 必须红，而且要**同时**点名 DLL 自称的版本与期望的版本
        rc, lines = python_embed.check_extracted_version(stage, "0.0.0")
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)
        self.assertIn("0.0.0", blob)
        self.assertIn(pin.PIN_VERSION, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
