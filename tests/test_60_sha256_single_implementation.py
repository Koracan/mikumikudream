#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02 的守卫轮：**sha256 只有一份实现**（tools/hashing.py）—— 判据本体在
tools/check_sha256_implementations.py，本文件钉它的正控与**会失败的路**。

四条路（每条都实测红/绿，见 .scratch/eol-policy/issues/02-*.md 的实现轮回报）：
  (i)   干净副本 ⇒ **绿**（正控；而且必须**真的扫到了**那些文件，不许空转）；
  (ii)  往 tools/ 里**新写**一处裸实现（BARE，见下）⇒ **红**并点名 文件:行；
        ★ 用"新写的、还没进 git"的文件来撞 ★：扫描面是**盘**不是索引，否则这条反证会假绿；
  (iii) 把一条豁免所指向的实现**抽掉**（那一处不再有裸调用）⇒ **红**（登记表陈旧，反方向也判）；
  (iv)  ★ 不许假红 ★：同一处换成 hashing.sha256_file(...) ⇒ **绿**（不是"tools/ 下多一个文件就红"）。

为什么这四条值得写下来：本仓反复栽在同一形状上 —— "守卫看起来在守，其实早就空转"
（docs/agents/test-disciplines.md 的「守卫会随系统演化而变空洞」与「判据从一开始就没长牙」）。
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
GUARD = os.path.join(ROOT, "tools", "check_sha256_implementations.py")
PY = sys.executable

#: ★ 判据的靶子 ★ 本文件**故意**不写出"裸实现"的那个字面量（否则它自己也要进豁免表）——
#: 靶子是用这一份**拼出来**的；tools/new_helper.py 里那一行由它生成。
BARE = "hashlib." + "sha256("


def load_guard():
    """加载判据本体（拿它的登记表；ROOT 不动 —— 这里只读表）。"""
    spec = importlib.util.spec_from_file_location("sha256_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_guard(root):
    proc = subprocess.run([PY, GUARD, "--root", root], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


class Sha256SingleImplementationTest(unittest.TestCase):
    """(i) 正控：干净副本要绿，而且扫描面**非空**。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        guard = load_guard()
        self.exemptions = [dict(entry) for entry in guard.EXEMPTIONS]
        self.allowed = sorted(guard.ALWAYS_ALLOWED)
        os.makedirs(self.root, exist_ok=True)
        for rel in self.allowed + [entry["path"] for entry in self.exemptions]:
            self._copy(rel)

    def tearDown(self):
        self._tmp.cleanup()

    def _copy(self, rel):
        dst = os.path.join(self.root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    def _path(self, rel):
        return os.path.join(self.root, rel.replace("/", os.sep))

    def _write(self, rel, text):
        dst = self._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as handle:
            handle.write(text.encode("utf-8"))
        return dst

    def test_the_clean_copy_is_green_and_the_surface_is_not_empty(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "干净副本就应该绿（前提不成立）：\n" + out)
        self.assertIn("[OK]", out)
        # ★ 反空转 ★：命中的文件数必须等于"必留 + 每一条豁免"的条数（少一个都说明扫描面漏了）
        self.assertIn("命中 %d 个文件" % (len(self.allowed) + len(self.exemptions)), out)

    def test_a_new_bare_implementation_in_tools_is_red_and_names_the_line(self):
        """(ii) 新写一处（还没进 git）⇒ 红并点名 文件:行。"""
        self._write("tools/new_helper.py",
                    "import hashlib" + chr(10) + chr(10) +
                    "def fingerprint(blob):" + chr(10) +
                    "    return " + BARE + "blob).hexdigest()" + chr(10))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "新长出一处裸实现却没红：\n" + out)
        self.assertIn("[A] 未登记的裸实现：tools/new_helper.py:4:", out,
                      "红的话必须点名 文件:行：\n" + out)

    def test_replacing_the_bare_call_with_the_shared_helper_stays_green(self):
        """(iv) 不算假红：同一处改用 tools/hashing.py ⇒ 绿。"""
        self._write("tools/new_helper.py",
                    "import hashing" + chr(10) + chr(10) +
                    "def fingerprint(blob):" + chr(10) +
                    "    return hashing.sha256_bytes(blob)" + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "用了唯一实现却被判红（假红）：\n" + out)
        self.assertNotIn("[A]", out)

    def test_an_exemption_whose_implementation_is_gone_is_red(self):
        """(iii) 抽掉豁免所指向的实现 ⇒ 红（那条登记在说谎）。"""
        victim = self.exemptions[0]["path"]
        with open(self._path(victim), "rb") as handle:
            original = handle.read().decode("utf-8", "replace")
        self._write(victim, original.replace(BARE, "hashing." + "sha256_bytes("))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "豁免的实现在文件里没了却没红：\n" + out)
        self.assertIn("[B] 豁免登记与实际不符：%s" % victim, out,
                      "红的话必须点名那条登记：\n" + out)

    def test_an_exemption_pointing_at_a_deleted_file_is_red(self):
        """(iii-b) 豁免指向的文件整个不见了 ⇒ 红（陈旧条目）。"""
        victim = self.exemptions[-1]["path"]
        os.remove(self._path(victim))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "豁免指向的文件不见了却没红：\n" + out)
        self.assertIn("[C] 豁免登记指向的文件不在扫描面上：%s" % victim, out, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
