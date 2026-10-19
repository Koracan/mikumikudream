#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import importlib.util
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GUARD = os.path.join(ROOT, "tools", "check_cjk_literals.py")


def load_guard():
    spec = importlib.util.spec_from_file_location("cjk_literals_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()

QUOTE_CHAR_LITERAL = re.compile(r"'(?:\\.|[^'\\])'")

CLEAN_FILE = "src/core/flag_scope.cpp"
CLEAN_ANCHOR = "std::string scope_refusal(const std::string& invocation, const std::vector<std::string>& ignored,"

SAMPLE_ENTRY = ("src/io/selftest/pmx_selftest.cpp", "全ての親")


def hits_of(rel, text, strip=True):
    return guard.scan_text(rel, text, strip=strip)


def lits_of(text, strip=True):
    return [(lit.line, lit.body) for lit in guard.literals_of(text, strip=strip)]


def tree_hits_with(rel, text, strip=True):
    kept = [hit for hit in guard.scan() if hit[0] != rel]
    return kept + hits_of(rel, text, strip=strip)


def reds(case, bad, needle, rel):
    case.assertTrue(bad, "this one did not go red: the criterion no longer judges this")
    joined = "\n".join(bad)
    case.assertIn(needle, joined, "the red has to name %r:\n%s" % (needle, joined))
    case.assertIn(rel, joined, "the red has to name the file %s:\n%s" % (rel, joined))


def _src_texts():
    return [(os.path.relpath(path, ROOT).replace("\\", "/"), guard.read_text(path))
            for path in guard.source_files()]


class TheScanTest(unittest.TestCase):

    SAMPLE = (
        "#include <string>\n"
        "// 中文注释：这里有一个引号 \"，后面跟着一句中文\n"
        "/* 块注释里的中文 \" 不算字面量 */\n"
        "const char *label = \"全ての親\";\n"
        "const char *ascii  = \"all-parent\";\n"
        "const char quote   = '\"';\n"
        "const char *after_quote = \"bone\";\n"
    )

    def test_a_cjk_literal_is_named_with_its_file_and_its_line(self):
        self.assertEqual([(CLEAN_FILE, 4, "全ての親")], hits_of(CLEAN_FILE, self.SAMPLE),
                         "the scanner did not pick up that one literal (or read the characters inside a comment as a literal): %s"
                         % (hits_of(CLEAN_FILE, self.SAMPLE),))

    def test_a_chinese_comment_is_not_a_literal(self):
        without = self.SAMPLE.replace("// 中文注释：这里有一个引号 \"，后面跟着一句中文\n", "")
        without = without.replace("/* 块注释里的中文 \" 不算字面量 */\n", "")
        self.assertEqual([body for _rel, _line, body in hits_of(CLEAN_FILE, self.SAMPLE)],
                         [body for _rel, _line, body in hits_of(CLEAN_FILE, without)],
                         "the Chinese inside a comment was taken for a literal")

    def test_full_width_forms_and_cjk_punctuation_are_caught(self):
        for body in ("、", "。", "「", "」", "Ａ", "１", "　", "ー", "〜"):
            sample = "const char *a = \"%s\";\n" % body
            self.assertEqual([("x.cpp", 1, body)], hits_of("x.cpp", sample),
                             "the full-width form / CJK punctuation %r was not caught (a criterion that only knows hanzi is too narrow)" % body)

    def test_a_character_literal_does_not_open_a_string(self):
        sample = ('const char quote = \'\\"\';\n'
                  'const char *a = "ascii one";\n'
                  'const char *b = "ascii two";\n')
        self.assertEqual([(2, "ascii one"), (3, "ascii two")], lits_of(sample),
                         "the quote inside a character literal was taken for the string delimiter (the literals it read: %s)"
                         % (lits_of(sample),))
        real = sum(len(QUOTE_CHAR_LITERAL.findall(text)) for _rel, text in _src_texts())
        self.assertGreaterEqual(real, 20,
                                "only %d double-quote character literals are left in src/: this case is either out of date, "
                                "or the handling of character literals in the scanner broke long ago" % real)

    def test_a_raw_string_is_skipped(self):
        sample = ('const char *shader = R"hlsl(\n'
                  '  // 着色器文本里也有引号 " 和中文注释\n'
                  '  float4 tint = float4(1, 1, 1, 1);\n'
                  ')hlsl";\n'
                  'const char *ascii = "tint";\n')
        self.assertEqual([], hits_of("x.cpp", sample),
                         "the Chinese inside a raw string was taken for an ordinary literal: %s" % (hits_of("x.cpp", sample),))
        self.assertEqual([("x.cpp", 1, "中文")], hits_of("x.cpp", 'const char *a = "中文";\n'),
                         "the control group does not hold: the same Chinese inside an ordinary literal was not caught")
        self.assertEqual([(5, "tint")], lits_of(sample),
                         "what was skipped is that raw-string section, not everything after it")

    def test_no_raw_string_in_src_carries_cjk(self):
        found, with_cjk = 0, []
        for rel, text in _src_texts():
            index = 0
            while True:
                start = text.find('R"', index)
                if start < 0:
                    break
                end = guard._raw_end(text, start)
                if end is None:
                    index = start + 2
                    continue
                found += 1
                if guard.CJK.search(text[start:end]):
                    with_cjk.append("%s:%d" % (rel, text[:start].count("\n") + 1))
                index = end
        self.assertGreaterEqual(found, 1, "there is not one raw string left in src/: this boundary is out of date")
        self.assertEqual([], with_cjk, "CJK shows up in a raw string: the criterion skips it by design, so this has to be judged here")

    def test_stripping_comments_is_what_keeps_a_quote_inside_one_out(self):
        sample = ('// 说明里带一个引号 \"，后面跟着一句中文\n'
                  'const char *label = "全ての親";\n')
        registry = [dict(path="x.cpp", kind="fixture-data-name", text="全ての親", count=1)]
        bad, _table = guard.judge(hits_of("x.cpp", sample), registry)
        self.assertEqual([], bad, "the control group does not hold (it went red although the comments were stripped):\n" + "\n".join(bad))

        bad, _table = guard.judge(hits_of("x.cpp", sample, strip=False), registry)
        reds(self, bad, "[CJK]", "x.cpp")
        joined = "\n".join(bad)
        self.assertIn("后面跟着一句中文", joined,
                      "the red one has to name the literal that was read out of the comment:\n" + joined)

    def test_the_verdict_does_not_depend_on_line_endings(self):
        for rel in ("src/fixtures/fixture_specs.cpp", "src/session/app_session.cpp",
                    "src/io/selftest/pmx_selftest.cpp"):
            body = guard.read_text(os.path.join(ROOT, rel.replace("/", os.sep)))
            self.assertEqual(hits_of(rel, body), hits_of(rel, body.replace("\r\n", "\n")),
                             "%s: the same source with different line endings gives a different verdict" % rel)


class TheAllowlistTest(unittest.TestCase):

    def test_the_real_tree_is_green(self):
        bad, table = guard.problems()
        self.assertEqual([], bad, "on the real tree it has to be green:\n" + "\n".join(bad))
        self.assertGreaterEqual(len(table), 185, "only %d distinct CJK literals were read: the scanner is missing some" % len(table))
        self.assertGreaterEqual(len(guard.scan()), 260, "the whole tree reads fewer than 260 entries: the scanner is missing some")

    def test_a_chinese_literal_put_back_into_a_real_source_file_is_red_and_names_the_line(self):
        rel = CLEAN_FILE
        before = guard.read_text(os.path.join(ROOT, rel.replace("/", os.sep)))
        self.assertEqual([], hits_of(rel, before),
                         "the control group does not hold: %s carries CJK literals today, inject into another file instead" % rel)
        self.assertIn(CLEAN_ANCHOR, before, "the counter-evidence anchor is not in %s" % rel)
        line = before.count("\n", 0, before.find(CLEAN_ANCHOR)) + 1
        patched = before.replace(
            CLEAN_ANCHOR,
            CLEAN_ANCHOR + '\n    message += "这个字面量不该在源码里";', 1)
        bad, _table = guard.judge(tree_hits_with(rel, patched), guard.load_allowlist())
        reds(self, bad, "这个字面量不该在源码里", rel)
        joined = "\n".join(bad)
        self.assertIn("%s:%d" % (rel, line + 1), joined, "the red has to name **which line**:\n" + joined)

    def test_translating_an_allowlisted_literal_is_red_as_an_empty_entry(self):
        allowlist = guard.load_allowlist()
        victim = next(entry for entry in allowlist
                      if (entry["path"], entry["text"]) == SAMPLE_ENTRY)
        rel, body = victim["path"], victim["text"]
        source = guard.read_text(os.path.join(ROOT, rel.replace("/", os.sep)))
        self.assertIn('"' + body + '"', source, "the literal to be translated is not found in %s: %r" % (rel, body))
        translated = source.replace('"' + body + '"', '"all-parent"')
        bad, _table = guard.judge(tree_hits_with(rel, translated), allowlist)
        reds(self, bad, "[EMPTY]", rel)
        joined = "\n".join(bad)
        self.assertIn(body, joined, "the red has to name which literal was translated away:\n" + joined)

    def test_every_entry_has_a_kind_and_a_reason(self):
        allowlist = guard.load_allowlist()
        self.assertGreaterEqual(len(allowlist), 185, "the manifest holds only %d entries: who emptied it?" % len(allowlist))
        for entry in allowlist:
            reason = guard.reason_of(entry)
            self.assertTrue(reason.strip(), "this entry carries no reason (why it is data and not text): %r" % (entry,))
            self.assertIn("data", reason.lower(),
                          "the reason has to say why it is data and not text: %r" % (entry,))

    def test_an_entry_without_a_reason_is_red(self):
        entry = dict(path="x.cpp", kind="a-kind-nobody-wrote-down", text="全ての親", count=1)
        bad, _table = guard.judge(hits_of("x.cpp", 'const char *a = "全ての親";'), [entry])
        reds(self, bad, "[D]", "a-kind-nobody-wrote-down")

    def test_a_duplicated_entry_is_red(self):
        entry = dict(path="x.cpp", kind="fixture-data-name", text="全ての親", count=1)
        bad, _table = guard.judge(hits_of("x.cpp", 'const char *a = "全ての親";'), [entry, dict(entry)])
        reds(self, bad, "[DUPLICATE]", "x.cpp")

    def test_an_empty_registry_is_red(self):
        bad, _table = guard.judge(hits_of("x.cpp", 'const char *a = "全ての親";'), [])
        reds(self, bad, "empty", "empty")

    def test_the_window_widget_copy_is_its_own_kind_and_goes_empty_with_ticket_13(self):
        allowlist = guard.load_allowlist()
        entries = [entry for entry in allowlist if entry["kind"] == "gui-widget-copy"]
        self.assertEqual({"src/session/app_session.cpp", "src/session/app_session_load.cpp",
                          "src/session/file_dialogs.cpp"},
                         {entry["path"] for entry in entries},
                         "where this category lands has changed: either it became empty (ticket 13 closed it) or the manifest has to follow")
        occurrences = sum(entry.get("count", 1) for entry in entries)
        self.assertEqual(48, occurrences,
                         "ticket 20 registered 49 interface texts (ticket 06 removed 5 of them and added 4): the measurement is %d (after ticket 13 closes this number has to get smaller, "
                         "and what changes then is this one assertion, not hiding the difference)" % occurrences)
        why = guard.KINDS["gui-widget-copy"]
        self.assertIn("13", why, "the reason of this category has to name ticket 13: %s" % why)
        self.assertIn("empty", why, "the reason of this category has to state that it becomes empty once ticket 13 closes: %s" % why)

        victim = entries[0]
        rel, body = victim["path"], victim["text"]
        source = guard.read_text(os.path.join(ROOT, rel.replace("/", os.sep)))
        self.assertIn('"' + body + '"', source, "the literal to be translated is not found in %s: %r" % (rel, body))
        translated = source.replace('"' + body + '"', '"translated"')
        bad, _table = guard.judge(tree_hits_with(rel, translated), allowlist)
        reds(self, bad, "[EMPTY]", rel)
        self.assertIn(body, "\n".join(bad), "the red has to name which one:\n" + "\n".join(bad))

    def test_the_scan_reached_every_source_file(self):
        files = guard.source_files()
        self.assertGreaterEqual(len(files), 150, "only %d src/** files were scanned" % len(files))
        for rel in ("src/fixtures/fixture_specs.cpp", "src/session/app_session.cpp",
                    "src/io/selftest/pmx_selftest.cpp", "src/report/h1.cpp",
                    "src/bake/bake_operator.cpp", "src/eval/vmd_draft.h"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel.replace("/", os.sep))),
                            "%s does not exist: the sample path of the scanner is out of date" % rel)
        hits = guard.scan()
        self.assertGreaterEqual(len(hits), 260, "the whole tree reads only %d CJK literals" % len(hits))
        covered = {entry["path"] for entry in guard.load_allowlist()}
        self.assertEqual(sorted({hit[0] for hit in hits}), sorted(covered),
                         "the set of files carrying CJK literals differs from the set of paths in the manifest")


if __name__ == "__main__":
    unittest.main(verbosity=2)
