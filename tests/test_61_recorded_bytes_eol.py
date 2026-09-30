#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03 的守卫轮：**被记账的文本对象必须有确定的行尾** —— 判据本体在
tools/check_recorded_bytes_eol.py，本文件钉它的正控与四条**会失败的路**。

  (i)   真树正控：判据在**本仓**绿，而且真的判到了东西（命中表里必须有那几个被钉的对象）；
  (ii)  反证 A：把清单里那条规则的载体抽掉（assets/oracle/.gitattributes 里的 eol 规则）⇒ 红并**点名具体路径**；
  (iii) 反证 B：清单里加一条**匹配不到任何文件**的条目 ⇒ 红（陈旧）；
  (iv)  反证 C：把一条的期望值改掉 ⇒ 红（"规则被人改了"也要抓得住）；
  (v)   反证 D：清单**空** ⇒ 红（这条判据不许在空转中变绿）。

为什么非要这四条：本仓的经典失败形态是"守卫看着在守、其实判据是空的"
（docs/agents/test-disciplines.md 的「守卫会随系统演化而变空洞」）。
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GUARD = os.path.join(ROOT, "tools", "check_recorded_bytes_eol.py")


def load_guard():
    spec = importlib.util.spec_from_file_location("recorded_bytes_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: 小树里的文件（路径 -> 内容）。逐条对应真清单里的一个面。
TREE = {
    "assets/oracle/.gitattributes": "* text eol=lf\n",
    "assets/oracle/sample/oracle.jsonl": "{}\n",
    "assets/oracle/sample/provenance.json": "{}\n",
    "licenses/.gitattributes": "* text eol=lf\n",
    "licenses/Qt-GPL-3.0.txt": "GPL\n",
    "profiles/.gitattributes": "stable.json text eol=crlf\n",
    "profiles/stable.json": "{}\n",
    "scripts/.gitattributes": "mmd_oracle_collect.py text eol=crlf\n",
    "scripts/mmd_oracle_collect.py": "# collector\n",
    "tools/.gitattributes": "*.bat text eol=crlf\nsaba_harness/** text eol=crlf\n",
    "tools/counter.bat": "@echo off\n",
    "tools/saba_harness/saba_dump.cpp": "int main() {}\n",
    "assets/fixtures/.gitattributes": "*.pmx binary\nmanifest.json text eol=lf\n",
    "assets/fixtures/manifest.json": "{}\n",
    "assets/fixtures/sample.pmx": "\x00binary",
    "third_party/x/.gitattributes": "* -text\n",
    "third_party/x/LICENSE.txt": "license\n",
}


class RecordedBytesEolTest(unittest.TestCase):

    def setUp(self):
        self.guard = load_guard()
        self._saved_recorded = list(self.guard.RECORDED)
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "tree")
        os.makedirs(self.root)
        for rel, text in TREE.items():
            path = os.path.join(self.root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(text.encode("utf-8"))
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.root, "-c", "core.autocrlf=false", "add", "-A"], check=True)
        # 只留"在这棵小树里真能匹配到东西"的那些条目（真清单里还有别的面）
        tracked = self.guard.tracked_files(self.root)
        self.guard.RECORDED = [entry for entry in self._saved_recorded
                               if any(self.guard.matches(entry["pattern"], path) for path in tracked)]

    def tearDown(self):
        self.guard.RECORDED = self._saved_recorded
        self._tmp.cleanup()

    def _write(self, rel, text):
        path = os.path.join(self.root, rel.replace("/", os.sep))
        with open(path, "wb") as handle:
            handle.write(text.encode("utf-8"))
        subprocess.run(["git", "-C", self.root, "-c", "core.autocrlf=false", "add", "-A"], check=True)

    def _entry(self, pattern):
        return next(entry for entry in self.guard.RECORDED if entry["pattern"] == pattern)

    def test_i_the_real_tree_is_green_and_the_table_is_not_empty(self):
        """(i) 真树正控：绿，而且**真的判到了**那几个被钉的对象。"""
        bad, table = self.guard.problems(ROOT)
        self.assertEqual([], bad, "真树上就该绿：\n" + "\n".join(bad))
        for needle in ("scripts/mmd_oracle_collect.py", "profiles/stable.json",
                       "tools/saba_harness/saba_dump.cpp", "tools/test.bat"):
            self.assertIn(needle, table, "命中表里少了被钉的对象：%s" % needle)
        self.assertTrue(any(path.startswith("assets/oracle/") and path.endswith("oracle.jsonl")
                            for path in table), "命中表里少了 oracle 资产")

    def test_the_small_tree_is_green_before_injection(self):
        """小树正控（后面几条反证都在它身上做）。"""
        bad, _table = self.guard.problems(self.root)
        self.assertEqual([], bad, "小树正控不成立：\n" + "\n".join(bad))

    def test_ii_dropping_the_rule_reds_and_names_the_paths(self):
        """(ii) 抽掉规则 ⇒ 红，并**点名具体路径**（不是只说"清单有条目不合格"）。"""
        self._write("assets/oracle/.gitattributes", "# 规则被抽掉了\n")
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "规则抽掉了却没红")
        joined = "\n".join(bad)
        self.assertIn("assets/oracle/sample/oracle.jsonl", joined, "红的话必须点名具体路径：\n" + joined)
        self.assertIn("assets/oracle/sample/provenance.json", joined, joined)
        self.assertIn("没有确定行尾", joined, joined)
        self.assertIn("text eol=lf", joined, "红的话要告诉它该加哪种规则：\n" + joined)

    def test_ii_b_text_without_eol_is_red_too(self):
        """(ii-b) 只写 text（没有 eol）仍算平台相关 ⇒ 红。"""
        self._write("assets/oracle/.gitattributes", "* text\n")
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("规则不完整", joined, "只写 text 应该判红：\n" + joined)
        self.assertIn("text eol=lf", joined, joined)

    def test_iii_a_stale_entry_reds(self):
        """(iii) 清单里加一条匹配不到任何文件的条目 ⇒ 红。"""
        self.guard.RECORDED = list(self.guard.RECORDED) + [
            dict(pattern="assets/nowhere/**", expect="lf", why="注入的陈旧条目")]
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("[STALE]", joined, "陈旧条目应该判红：\n" + joined)
        self.assertIn("assets/nowhere/**", joined, joined)

    def test_iv_a_changed_expectation_reds(self):
        """(iv) 期望值被改掉（规则没坏，但不再是清单说的那条）⇒ 红。"""
        self._entry("profiles/stable.json")["expect"] = "lf"
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("profiles/stable.json", joined, joined)
        self.assertIn("规则与清单不符", joined, joined)

    def test_v_an_empty_list_reds(self):
        """(v) 清单空 ⇒ 红（判据不许在空转中变绿）。"""
        self.guard.RECORDED = []
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "空清单居然绿了")
        self.assertIn("清单是空的", "\n".join(bad))


if __name__ == "__main__":
    unittest.main(verbosity=2)
