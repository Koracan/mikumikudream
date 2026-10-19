#!/usr/bin/env python3
# 这条模块只剩一件事：任何被跟踪的文本文件都不许写出过程记录的路径。src/ 下的文件整棵不在射程里，两个
# 理由各自的归属写清楚：注释的卫生（票号、文档指针）跟着被改的文件走，住在 pre-commit 钩子里，不进任何档
# 位；而那底下字符串字面量里写这条路径的那一半，换形之后不再由任何判据点名（判据不许读源码，ADR-0045）。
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

#: 三份都得写出这条路径才说得清自己：那份讲过程记录住哪的文档、那份讲这条规则本身的文档、以及本模块。
MARKER_EXEMPT_FILES = ("docs/agents/issue-tracker.md",
                       "docs/agents/comment-hygiene.md",
                       "tests/test_71_comments_carry_no_ticket_or_doc_pointer.py")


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

#: 判据不打开 src/ 下的文本（ADR-0045）；注释那一半由 pre-commit 钩子按本次提交的文件判。
OUT_OF_REACH = "src"


def scan_tree(root):
    """根下的点目录记的是过程记录，整棵跳过不扫；含 NUL 的是二进制，不是文本"""
    if root not in _SCANS:
        read_files, skipped = [], []
        for rel in tracked_files(root):
            head, _sep, rest = rel.partition("/")
            if rest and head.startswith("."):
                skipped.append(rel)
                continue
            if rel.startswith(OUT_OF_REACH + "/"):
                continue
            with open(os.path.join(root, rel), "rb") as handle:
                blob = handle.read()
            if b"\0" in blob:
                continue
            read_files.append((rel, blob.decode("utf-8", "replace")))
        _SCANS[root] = (read_files, skipped)
    return _SCANS[root]


def history_marker_hits(text):
    return [(number, match.group(0))
            for number, line in enumerate(text.split("\n"), 1)
            for match in HISTORY_DIR_MARKER.finditer(line)]


def history_pointer_offenders(files=None, root=ROOT):
    if files is None:
        files, _skipped = scan_tree(root)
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

    def test_the_criterion_names_a_marker_put_back_into_a_real_tracked_file(self):
        rel = "AGENTS.md"
        text = read(os.path.join(ROOT, rel))
        self.assertEqual(history_marker_hits(text), [],
                         "the control group (the untouched file) is red to begin with: this criterion has no resolving power")
        marker = "`.scratch/<feature>/`"
        patched = text.replace("## Agent skills", "## Agent skills\n\n过程记录住 " + marker, 1)
        expected_line = patched.count("\n", 0, patched.find(marker)) + 1
        self.assertEqual(history_marker_hits(patched), [(expected_line, ".scratch")],
                         "after putting the path back into a real tracked document the criterion named nothing, "
                         "or named the wrong line: %s" % history_marker_hits(patched))
        self.assertEqual(history_pointer_offenders(files=[(rel, patched)]),
                         ["%s:%d hit '.scratch'" % (rel, expected_line)],
                         "the whole-tree pass did not name the file it was handed")

    def test_every_kind_of_carrier_is_named(self):
        samples = (
            ("docs/build/some-guide.md", "过程与历史在 `.scratch/`。\n"),
            ("CMakeLists.txt", "# 约定见 .scratch/feature/plan.md\n"),
            ("tools/some_tool.py", chr(34) * 3 + "背景：观测报告 `.scratch/feature/research.md`。" + chr(34) * 3 + "\n"),
            ("assets/oracle/.gitattributes", "# 机制表见 .scratch/feature/spec.md\n"),
        )
        for rel, sample in samples:
            self.assertEqual(len(history_pointer_offenders(files=[(rel, sample)])), 1,
                             "%s: the path in %r was not named -- a carrier that gets a pass is a hole"
                             % (rel, sample))
        self.assertEqual(history_marker_hits("        self.scratch_root = scratch_root\n"), [],
                         "an identifier holding the same letters was read as a path")

    def test_the_exemption_list_is_short_and_every_entry_earns_its_place(self):
        self.assertEqual(len(MARKER_EXEMPT_FILES), 3,
                         "the exemption list grew to %d entries: it is supposed to stay short enough "
                         "to read at a glance" % len(MARKER_EXEMPT_FILES))
        for rel in MARKER_EXEMPT_FILES:
            text = read(os.path.join(ROOT, rel.replace("/", os.sep)))
            self.assertTrue(history_marker_hits(text),
                            "%s is exempt but no longer names the path: the exemption is stale and has to go" % rel)

    def test_the_scan_covered_the_whole_tree(self):
        files, skipped = scan_tree(ROOT)
        self.assertGreater(len(files), 1000,
                           "only %d tracked text files were read: the scanner missed whole directories" % len(files))
        self.assertGreater(len(skipped), 0,
                           "nothing under a root dot directory was skipped: the notes there record the machine "
                           "they ran on and are not product text")
        self.assertTrue(all(rel.split("/", 1)[0].startswith(".") for rel in skipped),
                        "the skip rule reached outside the root dot directories: %s"
                        % [rel for rel in skipped if not rel.split("/", 1)[0].startswith(".")])
        scanned = set(rel for rel, _text in files)
        for rel in ("AGENTS.md", "CMakeLists.txt",
                    "docs/adr/summary.md", "tests/test_71_comments_carry_no_ticket_or_doc_pointer.py",
                    "tools/mmd_harness/README.md", "assets/oracle/.gitattributes"):
            self.assertIn(rel, scanned, "%s is not in the scanned list: the scanner missed its directory" % rel)
        inside = sorted(rel for rel in scanned if rel.startswith(OUT_OF_REACH + "/"))
        self.assertEqual(inside, [],
                         "these files under %r were read: a judgement does not open the source (ADR-0045)"
                         % OUT_OF_REACH)


if __name__ == "__main__":
    unittest.main()
