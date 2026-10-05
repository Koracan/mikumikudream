#!/usr/bin/env python3
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

MARKER = re.compile(r"票\s*[0-9A-Za-z/]*|ADR[-\s]*[0-9]*|docs/|\.scratch|§\s*[0-9]+|CONTEXT\.md"
                   r"|本轮|上一轮|当年|当时|那一轮")
SOURCE_SUFFIXES = (".cpp", ".h")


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
        self.assertGreater(spans, 2000, "only %d comment spans were read across the whole tree: the scanner has stopped working" % spans)


if __name__ == "__main__":
    unittest.main()
