#!/usr/bin/env python3
# 这条模块只剩一件事：任何被跟踪的文本文件都不许写出过程记录的路径。src/ 下的文件整棵不在射程里，两个
# 理由各自的归属写清楚：注释的卫生（票号、文档指针）跟着被改的文件走，住在 pre-commit 钩子里，不进任何档
# 位；而那底下字符串字面量里写这条路径的那一半，换形之后不再由任何判据点名（判据不许读源码）。
"""票 15：删了「每一种载体都被点名」——它与「把路径放回一个真实被跟踪文件后判据点名」是同一个判定函数的第二个样本。重新立的条件：出现一种载体（新的文件类型或写法）只有旧的一条能看见。

第二轮（误咬表）：又删了豁免表 == 2 那条计数。重新立的条件：豁免表多出一件不靠计数判的事实。"""
# SELF-TEST-MODULE: the tracked text tree -- no comment writes out a ticket number or a document pointer
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


HISTORY_DIR_MARKER = re.compile(r"\.scratch(?![A-Za-z0-9_])")

#: 两份都得写出这条路径才说得清自己：那份讲过程记录住哪的文档，以及本模块。
MARKER_EXEMPT_FILES = ("docs/agents/issue-tracker.md",
                       "tests/test_31_comments_carry_no_ticket_or_doc_pointer.py")


def tracked_files(root):
    try:
        proc = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    except OSError as exc:
        raise AssertionError("git ls-files could not run (%s); this criterion cannot prove anything blind" % exc)
    if proc.returncode != 0:
        raise AssertionError("git ls-files failed (rc=%d): %s"
                             % (proc.returncode, proc.stderr.decode("utf-8", "replace")))
    return [chunk.decode("utf-8", "surrogateescape") for chunk in proc.stdout.split(b"\0") if chunk]


_SCANS = {}

#: 判据不打开 src/ 下的文本）；注释那一半由 pre-commit 钩子按本次提交的文件判。
OUT_OF_REACH = "src"


def scan_tree(root):
    """根下的点目录记的是过程记录，整棵跳过不扫；含 NUL 的是二进制，不是文本。

    -> (读过的, 跳过的, 不在射程的, 二进制的)：四份去处合起来必须是 git 里那一整份清单，
    于是"悄悄漏掉一份文件"没有第五种下落可藏。
    """
    if root not in _SCANS:
        read_files, skipped, out_of_reach, binary = [], [], [], []
        for rel in tracked_files(root):
            head, _sep, rest = rel.partition("/")
            if rest and head.startswith("."):
                skipped.append(rel)
                continue
            if rel.startswith(OUT_OF_REACH + "/"):
                out_of_reach.append(rel)
                continue
            with open(os.path.join(root, rel), "rb") as handle:
                blob = handle.read()
            if b"\0" in blob:
                binary.append(rel)
                continue
            read_files.append((rel, blob.decode("utf-8", "replace")))
        _SCANS[root] = (read_files, skipped, out_of_reach, binary)
    return _SCANS[root]


def history_marker_hits(text):
    return [(number, match.group(0))
            for number, line in enumerate(text.split("\n"), 1)
            for match in HISTORY_DIR_MARKER.finditer(line)]


def history_pointer_offenders(files=None, root=ROOT):
    if files is None:
        files, _skipped, _out_of_reach, _binary = scan_tree(root)
    offenders = []
    for rel, text in files:
        if rel.replace(os.sep, "/") in MARKER_EXEMPT_FILES:
            continue
        for line, word in history_marker_hits(text):
            offenders.append("%s:%d hit %r" % (rel, line, word))
    return offenders


class NoTrackedTextFileNamesWhereTheHistoryLivesTest(unittest.TestCase):

    def test_no_tracked_text_file_carries_that_path_not_even_a_string_literal(self):
        offenders = history_pointer_offenders()
        self.assertEqual(offenders, [],
                         "a tracked text file (comments, docs, cmake, docstrings and product strings alike) "
                         "still points at the history directory:\n" + "\n".join(offenders))

    def test_the_scan_covered_the_whole_tree(self):
        files, skipped, out_of_reach, binary = scan_tree(ROOT)
        tracked = set(tracked_files(ROOT))
        self.assertGreater(len(skipped), 0,
                           "nothing under a root dot directory was skipped: the notes there record the machine "
                           "they ran on and are not product text")
        self.assertTrue(all(rel.split("/", 1)[0].startswith(".") for rel in skipped),
                        "the skip rule reached outside the root dot directories: %s"
                        % [rel for rel in skipped if not rel.split("/", 1)[0].startswith(".")])
        scanned = set(rel for rel, _text in files)
        for rel in ("AGENTS.md", "CMakeLists.txt",
                    "docs/adr/summary.md", "tests/test_31_comments_carry_no_ticket_or_doc_pointer.py",
                    "tools/mmd_harness/README.md", "assets/fixtures/.gitattributes"):
            self.assertIn(rel, scanned, "%s is not in the scanned list: the scanner missed its directory" % rel)
        inside = sorted(rel for rel in scanned if rel.startswith(OUT_OF_REACH + "/"))
        self.assertEqual(inside, [],
                         "these files under %r were read: a judgement does not open the source)"
                         % OUT_OF_REACH)
        # 每一份被跟踪的文件只有四种去处：读过的、跳过的、不在射程的、二进制的。没有第五种，于是"悄悄漏掉一份"
        # 也红；"整个目录没走到"由上面逐目录那一段点名。用文件数下界判它，是拿一个会随树生长的数说同一件事。
        opened = set(rel.split("/", 1)[0] for rel in scanned | set(binary))
        tops = sorted(set(rel.split("/", 1)[0] for rel in tracked if "/" in rel))
        for top in tops:
            if top.startswith(".") or top == OUT_OF_REACH:
                continue
            self.assertIn(top, opened,
                          "nothing under %s/ was opened: the scanner missed a whole directory (skipped means"
                          " only the root dot directories)" % top)
        landed = scanned | set(skipped) | set(out_of_reach) | set(binary)
        dropped = sorted(tracked - landed)
        self.assertEqual(dropped, [],
                         "these tracked files landed in none of the four places the scanner knows -- it dropped"
                         " them silently: %s" % dropped)


if __name__ == "__main__":
    unittest.main()
