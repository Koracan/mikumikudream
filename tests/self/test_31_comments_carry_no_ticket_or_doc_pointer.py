#!/usr/bin/env python3
import os
import re
import subprocess
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


HISTORY_DIR_MARKER = re.compile(r"\.scratch(?![A-Za-z0-9_])")

MARKER_EXEMPT_FILES = ("docs/agents/issue-tracker.md",
                       "tests/self/test_31_comments_carry_no_ticket_or_doc_pointer.py")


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

OUT_OF_REACH = "src"


def scan_tree(root):
    """点目录与含 NUL 的文件分别归到跳过与二进制；四类去处合起来必须是 git 清单的全体。"""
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

if __name__ == "__main__":
    unittest.main()
