#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""窗口探针那套动词方言整条退场（票 12）：剩下的形状由机器判。

判三件事。三件都不读 src/ 下的文本：扫描装在一个工具里（tools/check_window_dialect.py），判据读的是那个工具的
结论与它自己报的扫描面 —— 判据不许打开 src/ 下的文件（test-disciplines §7），而"那套符号一个不剩"正是源码
逐字的事实，所以它只能以工具结论的形状出现在这里（先例：tools/check_cjk_literals.py 与它那条判据）。

一、那两个方言文件不在；工具的扫描面自己报出来（它扫了哪些根、禁了哪些名字），这一跑真的扫了东西。
二、反证：一份拷贝上四种坏法各来一次 —— 一个函数里把 --op 交给 python、一个函数里把退役的入口名
    window_probe 交出去、src 下留一个方言符号、一条什么都不覆盖的豁免 —— 工具各红一次，并点名文件与行。
三、这一棵树本身干净：工具 rc=0，命中全部有具名豁免。

它判不了的：别人手里那份旧二进制怎么想（那是基线臂的事，test_184 / test_186 判）；产品自己接不接受 --op
（那是产品读数，test_59 / test_87 / test_186 各判一次）。
"""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import tmp_root  # noqa: E402

TOOL = os.path.join(TOOLS, "check_window_dialect.py")
TMP = tmp_root.tmp_dir("t187-window-dialect")

#: 那两个文件与那几个名字：工具判的就是这一份，判据不从别处再抄一份。
DIALECT_FILES = (
    "src/gui/window_op_dialect.h",
    "src/gui/window_op_dialect.cpp",
)


def run_tool(tool, root):
    return subprocess.run([sys.executable, tool, "--root", root], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT)


def blob_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fake_tree(name, files):
    """一份只装着这几份文件的小树：工具的扫描面按根找文件，找不到的根就不扫。"""
    root = os.path.join(TMP, name)
    shutil.rmtree(root, ignore_errors=True)
    for relative, text in files.items():
        path = os.path.join(root, relative.replace("/", os.sep))
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return root


def tool_text():
    with open(TOOL, "r", encoding="utf-8") as handle:
        return handle.read()


def without_exemptions(text):
    """拷贝里的那份工具不带豁免：反证判的是规则本身，不是这一棵树的那张清单。"""
    start = text.index("EXEMPTIONS = {")
    end = text.index("\n}\n", start)
    return text[:start] + "EXEMPTIONS = {}\n" + text[end + 3:]


def fake_tool(root, text):
    path = os.path.join(root, "tools", "check_window_dialect.py")
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


class TheDialectFilesAreGoneTest(unittest.TestCase):

    def test_the_two_files_are_not_there(self):
        for relative in DIALECT_FILES:
            with self.subTest(path=relative):
                self.assertFalse(os.path.isfile(os.path.join(ROOT, relative.replace("/", os.sep))),
                                 "%s is still in the tree: the dialect was not deleted, it was moved" % relative)

    def test_the_scan_says_what_it_saw(self):
        proc = subprocess.run([sys.executable, TOOL, "--surface"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=ROOT)
        blob = blob_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for root in ("tests", "tools", "benchmarks", "scripts", "mise-tasks", "docs"):
            self.assertIn(root, blob, "the scan surface does not name the root %r:\n%s" % (root, blob))
        for symbol in ("WindowOpKind", "parse_window_op", "window_op_grammar", "run_window_op"):
            self.assertIn(symbol, blob, "the scan surface does not name the forbidden symbol %r:\n%s"
                          % (symbol, blob))
        self.assertIn("exemptions:", blob, blob)

    def test_this_tree_is_clean(self):
        proc = run_tool(TOOL, ROOT)
        blob = blob_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[SCAN]", blob, blob)
        self.assertIn("0 problem(s)", blob, blob)
        self.assertNotIn("[FAIL]", blob, blob)


class TheScanHasTeethTest(unittest.TestCase):
    """反证：三种坏法各来一次，工具必须红并点名文件与行。"""

    def test_a_call_that_hands_op_to_the_probe_is_named_with_its_file_and_line(self):
        source = ("def drive():\n"
                  "    argv = [\"python\", \"--profile\", \"none\"]\n"
                  "    argv += [\"--op\", \"trigger:mmdm_action_new_project\"]\n"
                  "    return argv\n")
        root = fake_tree("dirty-call-site", {"tools/example_probe.py": source})
        proc = run_tool(fake_tool(root, without_exemptions(tool_text())), root)
        blob = blob_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("tools/example_probe.py:3", blob, blob)
        self.assertIn("--op", blob, blob)
        self.assertIn("drive", blob, "the hit does not name the function it is in:\n%s" % blob)

    def test_a_call_that_hands_the_removed_entry_name_in_is_named_with_its_file_and_line(self):
        source = ("def drive():\n"
                  "    return run([\"window_probe\", \"--script\", \"one.py\"])\n")
        root = fake_tree("old-entry-name", {"tools/example_probe.py": source})
        proc = run_tool(fake_tool(root, without_exemptions(tool_text())), root)
        blob = blob_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("tools/example_probe.py:2", blob, blob)
        self.assertIn("window_probe", blob, blob)
        self.assertIn("drive", blob, "the hit does not name the function it is in:\n%s" % blob)

    def test_a_clean_copy_is_green_so_the_arm_above_is_not_red_by_construction(self):
        source = ("def drive():\n"
                  "    return [\"python\", \"--script\", \"one.py\"]\n")
        root = fake_tree("clean-copy", {"tools/example_probe.py": source})
        proc = run_tool(fake_tool(root, without_exemptions(tool_text())), root)
        self.assertEqual(proc.returncode, 0, blob_of(proc))

    def test_a_dialect_symbol_left_in_the_source_is_named_with_its_file_and_line(self):
        header = "#pragma once\n\nenum class WindowOpKind { Trigger };\n"
        root = fake_tree("dirty-source", {"src/gui/anything.h": header,
                                          "src/gui/window_op_dialect.h": "#pragma once\n"})
        proc = run_tool(fake_tool(root, without_exemptions(tool_text())), root)
        blob = blob_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("src/gui/anything.h:3", blob, blob)
        self.assertIn("WindowOpKind", blob, blob)
        self.assertIn("src/gui/window_op_dialect.h", blob, "the dialect file that is still there is not named:\n%s" % blob)

    def test_an_exemption_that_covers_nothing_is_red(self):
        text = tool_text()
        marker = "EXEMPTIONS = {"
        self.assertIn(marker, text)
        doctored = text.replace(marker,
                                marker + "\n    (\"tests/no_such_test.py\", \"no_such_test\"): \"nobody\",", 1)
        root = fake_tree("stale-exemption", {})
        proc = run_tool(fake_tool(root, doctored), root)
        blob = blob_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("tests/no_such_test.py", blob, blob)
        self.assertIn("covers nothing", blob, blob)

    def test_a_tree_that_is_not_there_is_refused(self):
        proc = run_tool(TOOL, os.path.join(TMP, "no-such-tree"))
        self.assertEqual(proc.returncode, 2, blob_of(proc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
