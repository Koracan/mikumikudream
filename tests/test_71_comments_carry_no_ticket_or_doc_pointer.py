#!/usr/bin/env python3
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

MARKER = re.compile(r"票\s*[0-9A-Za-z/]*|ADR[-\s]*[0-9]*|docs/|\.scratch|§\s*[0-9]+|GLOSSARY(?:-MAP)?\.md"
                   r"|本轮|上一轮|当年|当时|那一轮")
SOURCE_SUFFIXES = (".cpp", ".h")

#: src/ 的注释在清理之后只剩保留集：在册 71 条（52 个文件 70 条 + src/io/vmd_file.h 那条 VMD
#: 曲线读法）。下界取 60 是给保留条的措辞改动留余量 —— 它不是"注释很多"的凭证，而是
#: "保留集还在册"的凭证：掉到 0 或者扫描器哪天不认注释了，这条就红。
MIN_KEPT_COMMENTS = 60


def comment_spans(text):
    spans = []
    i, n = 0, len(text)
    line = 1
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "\n":
            line += 1
            i += 1
            continue
        if c == "/" and nxt == "/":
            start = i
            end = text.find("\n", i)
            end = n if end < 0 else end
            spans.append((line, text[start:end]))
            i = end
            continue
        if c == "/" and nxt == "*":
            start = i
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            spans.append((line, text[start:end]))
            line += text.count("\n", start, end)
            i = end
            continue
        if c == "\"" or c == "'":
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == c:
                    i += 1
                    break
                if text[i] == "\n":
                    line += 1
                i += 1
            continue
        if c == "R" and nxt == "\"":
            # 原始字符串里有 HLSL：必须按定界符逐字符走，跳过去就会把着色器文本当注释读。
            open_at = text.find("(", i + 2)
            delim = text[i + 2:open_at] if open_at >= 0 else ""
            end = text.find(")" + delim + "\"", open_at + 1) if open_at >= 0 else -1
            end = n if end < 0 else end + len(delim) + 2
            line += text.count("\n", i, end)
            i = end
            continue
        i += 1
    return spans


def source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith(SOURCE_SUFFIXES):
                found.append(os.path.join(base, name))
    return sorted(found)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def comment_markers(text):
    return [(line, match.group(0)) for line, body in comment_spans(text)
            for match in MARKER.finditer(body)]


def marker_offenders(root):
    offenders = []
    for path in source_files(root):
        for line, word in comment_markers(read(path)):
            offenders.append("%s:%d hit %r" % (os.path.relpath(path, root).replace("\\", "/"),
                                                line, word))
    return offenders


class TheScannerTellsCommentsFromLiteralsTest(unittest.TestCase):

    def test_a_marker_in_a_string_or_a_raw_string_is_not_a_comment(self):
        sample = (
            "#include <string>\n"
            "// 票 99：整行注释里的命中\n"
            "const char *help = \"见 docs/build/qt-gui.md 与票 98\";\n"
            "const char *shader = R\"hlsl(\n"
            "  // 票 97：这是着色器文本，不是 C++ 注释\n"
            "  float4 tint = float4(1, 1, 1, 1);\n"
            ")hlsl\";\n"
            "const char comma = '\\'';\n"
            "int x = 1;   /* 票 96：块注释里的命中 */\n"
        )
        self.assertEqual(comment_markers(sample), [(2, "票 99"), (9, "票 96")],
                         "the lexer scanner read characters inside a string or a raw string as a comment: %s"
                         % comment_markers(sample))
        self.assertEqual(len(comment_spans(sample)), 2,
                         "the comment span count is wrong (the extras are the literals misjudged as comments): %s" % comment_spans(sample))


class NoCommentInTheSourceNamesATicketADocOrAnAdrTest(unittest.TestCase):

    def test_no_comment_carries_a_ticket_number_or_a_document_pointer(self):
        offenders = marker_offenders(ROOT)
        self.assertEqual(offenders, [],
                         "the comments in src/ still carry history or a pointer (comments only explain what you cannot see by reading the code):\n"
                         + "\n".join(offenders))

    def test_the_criterion_names_a_marker_put_back_into_a_real_source_file(self):
        path = os.path.join(ROOT, "src", "gui", "shell.cpp")
        text = read(path)
        anchor = "void MainWindow::run_named_action(const QString& name) {"
        self.assertIn(anchor, text, "the counter-proof anchor is not in %s" % path)
        self.assertEqual(comment_markers(text), [],
                         "the control group (the untouched file) is red to begin with: this criterion has no resolving power")
        patched = text.replace(anchor, anchor + "   // 票 99", 1)
        expected_line = text.count("\n", 0, text.find(anchor)) + 1
        self.assertEqual(comment_markers(patched), [(expected_line, "票 99")],
                         "after putting a ticket number back into the end-of-line comment of a real file the criterion named nothing")

    def test_the_scan_covered_every_source_file(self):
        files = source_files(ROOT)
        self.assertGreaterEqual(len(files), 150,
                                "only %d src/**/*.{cpp,h} were scanned: the scanner missed whole directories" % len(files))
        for rel in ("src/gui/shell.cpp", "src/gui/viewport.cpp", "src/eval/vmd_draft.h",
                    "src/bake/bake_operator.cpp"):
            self.assertIn(os.path.join(ROOT, rel.replace("/", os.sep)), files,
                          "%s is not in the scanned list: the scanner missed the directory it lives in" % rel)
        spans = sum(len(comment_spans(read(path))) for path in files)
        self.assertGreaterEqual(spans, MIN_KEPT_COMMENTS,
                                "only %d comment spans were read across the whole tree (lower bound %d, the kept set "
                                "on record): somebody deleted the kept comments, or the scanner cannot see a "
                                "comment any more" % (spans, MIN_KEPT_COMMENTS))
        #   正控：扫描器读一份真源码时，多一条注释就多一条 span —— 保留下界说不了"扫描器还认得注释"，
        #   这一条说得了（注释几乎删干净的今天，上面那个计数离 0 不远，必须另有一条能判读法本身的）。
        sample = read(os.path.join(ROOT, "src", "gui", "shell.cpp"))
        self.assertEqual(len(comment_spans(sample + "// 注入的一条注释\n")), len(comment_spans(sample)) + 1,
                         "a comment appended to a real source file did not become one more span: the scanner no "
                         "longer reads comments")


# ---- 另一半：那条路径本身，任何被 git 跟踪的文本文件都不许写出来 ----
#
# 注释那一半上面已经判了（只扫 src/ 的 .cpp/.h 注释）。这一半判的是**路径本身**，面是整棵树：
# .md、cmake、.py 的 docstring、以及**产品字符串字面量**都算 —— 指针住在哪儿都还是指针。

#: 一条**路径**：`.scratch/...`（带斜杠）或裸的 `.scratch`；`self.scratch_root` 那种标识符不算。
HISTORY_DIR_MARKER = re.compile(r"\.scratch(?![A-Za-z0-9_])")

#: 豁免只有两份，短到一眼看得穿：
#:   ① 那份**定义**这件事住在哪儿的文档：去掉它，整套约定就没法被发现；
#:   ② 判据自己：上面那个模式串必须写着这个名字，否则它找不到它要找的东西。
#: 别的文件一律不豁免，理由与 ADR-0019 同源：换个文件、换个写法，指路都还是指路。
MARKER_EXEMPT_FILES = ("docs/agents/issue-tracker.md",
                       "tests/test_71_comments_carry_no_ticket_or_doc_pointer.py")


def tracked_files(root):
    """**被跟踪**的文件（git ls-files），不是手写名单：名单会漏掉后来新增的那棵树。"""
    try:
        proc = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    except OSError as exc:
        raise AssertionError("git ls-files could not run (%s); this criterion cannot prove anything blind" % exc)
    if proc.returncode != 0:
        raise AssertionError("git ls-files failed (rc=%d): %s"
                             % (proc.returncode, proc.stderr.decode("utf-8", "replace")))
    return [chunk.decode("utf-8", "surrogateescape") for chunk in proc.stdout.split(b"\0") if chunk]


_SCANS = {}


def scan_tree(root):
    """(真的读过正文的 [(rel, 正文)], 因为住在仓库根下的点目录里而整棵跳过的 [rel])。

    根下的点目录是过程与工作笔记住的地方（见 `docs/agents/issue-tracker.md`）：它们**记录**「当时那台
    机器上是什么」正是本意，改写它们等于改历史，所以判据跳过这些**目录**（不是文件名单，里面任何
    文件都不扫）。含 NUL 的是二进制，不是文本。
    """
    if root not in _SCANS:
        read_files, skipped = [], []
        for rel in tracked_files(root):
            head, _sep, rest = rel.partition("/")
            if rest and head.startswith("."):
                skipped.append(rel)
                continue
            with open(os.path.join(root, rel), "rb") as handle:
                blob = handle.read()
            if b"\0" in blob:
                continue
            read_files.append((rel, blob.decode("utf-8", "replace")))
        _SCANS[root] = (read_files, skipped)
    return _SCANS[root]


def history_marker_hits(text):
    """[(行号, 命中词)]：那条路径在这段正文里出现的每一处，逐处点名。"""
    return [(number, match.group(0))
            for number, line in enumerate(text.split("\n"), 1)
            for match in HISTORY_DIR_MARKER.finditer(line)]


def history_pointer_offenders(files=None, root=ROOT):
    """没豁免的文件里出现的每一处，一条一行（文件:行 + 命中词）。"""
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
            ("src/eval/some_operator.cpp", '    return fail("split the file first: .scratch/feature/issues/01.md");\n'),
            ("assets/oracle/.gitattributes", "# 机制表见 .scratch/feature/spec.md\n"),
        )
        for rel, sample in samples:
            self.assertEqual(len(history_pointer_offenders(files=[(rel, sample)])), 1,
                             "%s: the path in %r was not named -- a carrier that gets a pass is a hole"
                             % (rel, sample))
        # 标识符不算命中：临时目录的名字里也有这串字母，但它不是那条路径。
        self.assertEqual(history_marker_hits("        self.scratch_root = scratch_root\n"), [],
                         "an identifier holding the same letters was read as a path")

    def test_the_exemption_list_is_two_files_and_both_earn_their_place(self):
        self.assertEqual(len(MARKER_EXEMPT_FILES), 2,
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
        for rel in ("AGENTS.md", "CMakeLists.txt", "src/eval/camera_dump_operator.cpp",
                    "docs/adr/summary.md", "tests/test_71_comments_carry_no_ticket_or_doc_pointer.py",
                    "tools/mmd_harness/README.md", "assets/oracle/.gitattributes"):
            self.assertIn(rel, scanned, "%s is not in the scanned list: the scanner missed its directory" % rel)


if __name__ == "__main__":
    unittest.main()
