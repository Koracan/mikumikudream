#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据：构建期扫出的 CJK 字面量，与 tools/cjk_literal_allowlist.jsonl 两向对账。

事实从哪儿来
------------
器械 exe（tests/test_94_cjk_literals.cpp）自报的那张表：表由构建从 src/ 扫出来
（cmake/mmdm_cjk_literals.cmake 跑 tools/check_cjk_literals.py --emit）。本模块不打开 src/ 下的任何
文件 —— 这正是 ADR-0045 要的事：判据读产品自己报的事实，不读产品写自己的那份文本，所以一句措辞挪
了、src/ 全树格式化过，它都不会跟着红。

两向对账（docs/agents/test-disciplines.md 第 3.2 条）
--------------------------------------------------
- 正向：扫出来的每条带 CJK 的字面量都得有一条 allowlist 条目盖住它，否则红，红里点名文件、行与正文；
- 反向：每条 allowlist 条目都得仍然被扫到（条目的 count 逐条对数），否则红，红里点名那条条目 ——
  把一条这样的字面量译成英文或删掉，是决定，不是漂移。

扫描器那套启发式的边界（字符字面量、raw string、缺引号停在行尾）仍有用例盯着，但那些用例只喂样本
字符串：启发式是这份判据自己的那一半，喂真源码就又变成读 src/ 了。
"""
import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "cjk_literals_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is cjk_literals_test, declared in"
             " cmake/mmdm_cjk_literals.cmake")
ALLOWLIST = os.path.join(ROOT, "tools", "cjk_literal_allowlist.jsonl")
SCANNER = os.path.join(ROOT, "tools", "check_cjk_literals.py")

#: 这三条地板回答的是「这一次扫描真的读到了整棵树」：一份只读了半个 src/ 的读数也比 0 大。
FLOOR_LITERALS = 260
FLOOR_DISTINCT = 185
FLOOR_FILES = 150

#: Why each kind of entry is allowed to stay Chinese. Every entry names one of these; an entry whose
#: kind is missing here, or whose why is empty, is red -- a whitelist entry without a reason is a hole.
KINDS = {
    "fixture-data-name":
        "ticket 22 D1-D11: a name that is written into the bytes of assets/fixtures/** -- bone names, "
        "PMX name fields (model / display slot / grant / joint type), material names, rigid-body and "
        "joint names, VMD track names, morph names, the malformed samples' names, plus the README's own "
        "section and column headings. MMD matches bones and materials by their original names, and "
        "manifest.json records a sha256 per product, so one character translated = different product "
        "bytes and a re-anchor of every recorded hash. Data, not text. (The descriptive prose that used "
        "to be registered here -- a fixture's purpose / notes, the malformed samples' purposes -- no "
        "longer exists: nothing of that kind is written into a product or into the table.)",
    "product-byte-name":
        "ticket 21 A: a name written into the product bytes of the PMX / VMD write-side selftest "
        "(model_name, model_comment, material, bone, morph, rigid-body and joint names). Same "
        "reasoning as the fixtures: it is the name the reader side has to recognise. Data, not text.",
    "mmd-fallback-name":
        "ticket 21 B: not written into a product byte, but translating it replaces the thing it names "
        "-- an MMD save-dialog menu label, a PMX 2.0 external-parent field name, the fixture bone name "
        "--chain takes, the bone a WARN names, the flagship model's bone / rigid-body pair that goes "
        "into the H1 report. The CJK part is data (a name), not text: the English sentence around it "
        "is interface text and has already been translated by ticket 21.",
    "gui-widget-copy":
        "ticket 13: window widget copy -- the QFileDialog titles / filters / default file names, and the "
        "label + what columns of app_actions() (those 35 are dead data: the display text already comes "
        "from i18n::action_label() / action_tip()). Neither data nor interface text: this is the "
        "language catalogue's turf. This kind has to end up empty once ticket 13 closes -- the 14 "
        "dialog strings move into i18n/, and the 35 dead columns are deleted or become the display "
        "source. Until then they are registered here rather than quietly exempted.",
}


def load_scanner():
    spec = importlib.util.spec_from_file_location("cjk_literal_scanner_under_test", SCANNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scanner = load_scanner()


def load_allowlist(path=ALLOWLIST):
    """登记表，一行一个 JSON 对象。文件不在就红：空表会让下面每一条都空转。"""
    if not os.path.isfile(path):
        raise AssertionError("the allowlist file is missing: %s -- an empty registry would make every"
                             " criterion below it vacuous" % path)
    entries = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            try:
                entries.append(json.loads(line))
            except ValueError as exc:
                raise AssertionError("%s:%d is not one JSON object: %s" % (path, number, exc))
    return entries


def reason_of(entry):
    return KINDS.get(entry.get("kind"), "")


def read_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    return instrument.read(UNIT, cwd=ROOT)


def hits_of(reading):
    """器械报的那张表：[(文件, 行, 正文)]，正文是源码里写的那一份。"""
    return [(row["path"], row["line"], row["body"]) for row in reading.cjk_literals()]


def scan_counts(reading):
    rows = reading.cjk_scan()
    if len(rows) != 1:
        raise AssertionError("this reading carries %d CJK_SCAN row(s) and this criterion reads exactly one:"
                             " the scan row says how many source files the table came out of (%d literal"
                             " row(s) came with it)" % (len(rows), len(reading.cjk_literals())))
    return rows[0]["files"], rows[0]["literals"]


def count_problems(reading):
    """这份读数自己跟自己：扫了几个文件、表里有几条、实际来了几行。"""
    files, literals = scan_counts(reading)
    rows = reading.cjk_literals()
    problems = []
    if literals != len(rows):
        problems.append("the scan row says literals=%d and the instrument printed %d CJK_LITERAL row(s):"
                        " the same reading disagrees with itself" % (literals, len(rows)))
    if files == 0:
        problems.append("the scan row says files=0: not one source file was read, so this table cannot"
                        " say anything about the tree it was supposed to cover")
    return problems


def reconcile(hits, entries):
    """(problem list, hit table). Pure: no filesystem, no git, no environment.

    hits is what the build-time scan found (the instrument's rows) and entries is the registry to judge
    it against; both are arguments, which is what lets a case inject a broken reading without touching
    the repository (and without reading src/).
    """
    bad, table = [], {}
    if not entries:
        return ["[D] the allowlist is empty: this criterion would then spin on nothing (the registry has "
                "to spell out, entry by entry, which CJK literal is data)"], table

    registry = {}
    for entry in entries:
        key = (entry.get("path"), entry.get("text"))
        if not entry.get("path") or not entry.get("text"):
            bad.append("[D] an allowlist entry names no path or no text: %r" % (entry,))
            continue
        if not reason_of(entry):
            bad.append("[D] an allowlist entry has no reason: %s kind=%s %r -- every entry has to say "
                       "why it is data and not text (is its kind in KINDS?)"
                       % (entry["path"], entry.get("kind"), entry["text"][:40]))
        if key in registry:
            bad.append("[DUPLICATE] two allowlist entries for the same literal: %s %r -- the second one "
                       "books the same name twice and the count comparison stops meaning anything"
                       % (entry["path"], entry["text"][:40]))
        registry[key] = entry

    seen = {}
    for path, line, body in hits:
        key = (path, body)
        seen[key] = seen.get(key, 0) + 1
        table.setdefault(key, []).append(line)

    for key, entry in sorted(registry.items(), key=lambda kv: kv[0][0]):
        want = entry.get("count", 1)
        got = seen.get(key, 0)
        if got < want:
            bad.append("[EMPTY] an allowlist entry matches nothing the build-time scan found: %s kind=%s %r"
                       " expected %d, found %d -- somebody translated that literal into English or deleted"
                       " it; for the data kinds the CJK literal is the name in the product, so it has to be"
                       " a deliberate decision (change the registry in the same commit), not a drift"
                       % (key[0], entry.get("kind"), key[1][:40], want, got))
        elif got > want:
            bad.append("[DRIFT] an allowlist entry does not match the tree: %s kind=%s %r declared %d, found"
                       " %d at %s -- whoever added the literal has to add the entry at the same time"
                       % (key[0], entry.get("kind"), key[1][:40], want, got, table[key]))

    for key in sorted(seen, key=lambda k: (k[0], table[k][0])):
        if key not in registry:
            for line in table[key]:
                bad.append("[CJK] %s:%d: a string literal carries CJK (%s) and the allowlist does not cover"
                           " it: %r" % (key[0], line, " ".join(scanner.cjk_chars(key[1])), key[1][:60]))
    return bad, table


def reds(case, bad, needle):
    case.assertTrue(bad, "this one did not go red: the criterion no longer judges this")
    joined = "\n".join(bad)
    case.assertIn(needle, joined, "the red has to name %r:\n%s" % (needle, joined))
    return joined


class TheScanBoundariesTest(unittest.TestCase):
    """扫描器那套启发式的边界。样本字符串进来，源码的文本不出现在这些用例里。"""

    SAMPLE = (
        "#include <string>\n"
        "// 中文注释：这里有一个引号 \"，后面跟着一句中文\n"
        "/* 块注释里的中文 \" 不算字面量 */\n"
        "const char *label = \"全ての親\";\n"
        "const char *ascii  = \"all-parent\";\n"
        "const char quote   = '\"';\n"
        "const char *after_quote = \"bone\";\n"
    )

    def test_a_cjk_literal_is_named_with_its_line(self):
        self.assertEqual([("x.cpp", 4, "全ての親")], scanner.scan_text("x.cpp", self.SAMPLE),
                         "the scan did not pick up that one literal (or read the characters inside a"
                         " comment as a literal): %s" % (scanner.scan_text("x.cpp", self.SAMPLE),))

    def test_a_chinese_comment_is_not_a_literal(self):
        without = self.SAMPLE.replace("// 中文注释：这里有一个引号 \"，后面跟着一句中文\n", "")
        without = without.replace("/* 块注释里的中文 \" 不算字面量 */\n", "")
        self.assertEqual([body for _path, _line, body in scanner.scan_text("x.cpp", self.SAMPLE)],
                         [body for _path, _line, body in scanner.scan_text("x.cpp", without)],
                         "the Chinese inside a comment was taken for a literal")

    def test_full_width_forms_and_cjk_punctuation_are_caught(self):
        for body in ("、", "。", "「", "」", "Ａ", "１", "　", "ー", "〜"):
            sample = "const char *a = \"%s\";\n" % body
            self.assertEqual([("x.cpp", 1, body)], scanner.scan_text("x.cpp", sample),
                             "the full-width form / CJK punctuation %r was not caught (a scan that only"
                             " knows hanzi is too narrow)" % body)

    def test_a_character_literal_does_not_open_a_string(self):
        sample = ("const char quote = '\\\"';\n"
                  "const char *a = \"ascii one\";\n"
                  "const char *b = \"ascii two\";\n")
        literals = [(lit.line, lit.body) for lit in scanner.literals_of(sample)]
        self.assertEqual([(2, "ascii one"), (3, "ascii two")], literals,
                         "the quote inside a character literal was taken for the string delimiter (the"
                         " literals it read: %s)" % (literals,))

    def test_a_raw_string_is_skipped(self):
        sample = ("const char *shader = R\"hlsl(\n"
                  "  // 着色器文本里也有引号 \" 和中文注释\n"
                  "  float4 tint = float4(1, 1, 1, 1);\n"
                  ")hlsl\";\n"
                  "const char *ascii = \"tint\";\n")
        self.assertEqual([], scanner.scan_text("x.cpp", sample),
                         "the Chinese inside a raw string was taken for an ordinary literal: %s"
                         % (scanner.scan_text("x.cpp", sample),))
        self.assertEqual([("x.cpp", 1, "中文")], scanner.scan_text("x.cpp", "const char *a = \"中文\";\n"),
                         "the control group does not hold: the same Chinese inside an ordinary literal was"
                         " not caught")
        self.assertEqual([(5, "tint")], [(lit.line, lit.body) for lit in scanner.literals_of(sample)],
                         "what was skipped is that raw-string section, not everything after it")

    def test_a_missing_closing_quote_stops_at_the_end_of_the_line(self):
        sample = ("const char *a = \"unterminated 中文\n"
                  "const char *b = \"after\";\n")
        self.assertEqual([("x.cpp", 1, "unterminated 中文")], scanner.scan_text("x.cpp", sample),
                         "a literal whose closing quote is missing did not stop at the end of that line"
                         " (a scan that loses its place there reads the rest of the file wrong)")
        self.assertEqual([(1, "unterminated 中文"), (2, "after")],
                         [(lit.line, lit.body) for lit in scanner.literals_of(sample)],
                         "the scan lost its place at the missing quote: it has to carry on from the next"
                         " line")

    def test_stripping_comments_is_what_keeps_a_quote_inside_one_out(self):
        sample = ("// 说明里带一个引号 \"，后面跟着一句中文\n"
                  "const char *label = \"全ての親\";\n")
        registry = [dict(path="x.cpp", kind="fixture-data-name", text="全ての親", count=1)]
        bad, _table = reconcile(scanner.scan_text("x.cpp", sample), registry)
        self.assertEqual([], bad, "the control group does not hold (it went red although the comments were"
                                  " stripped):\n" + "\n".join(bad))

        bad, _table = reconcile(scanner.scan_text("x.cpp", sample, strip=False), registry)
        joined = reds(self, bad, "[CJK]")
        self.assertIn("x.cpp", joined, "the red has to name the file:\n" + joined)
        self.assertIn("后面跟着一句中文", joined,
                      "the red has to name the literal that was read out of the comment:\n" + joined)

    def test_the_facts_do_not_depend_on_line_endings(self):
        for text in (self.SAMPLE, "const char *a = \"中文\";\nconst char *b = \"ascii\";\n"):
            self.assertEqual(scanner.scan_text("x.cpp", text),
                             scanner.scan_text("x.cpp", text.replace("\n", "\r\n")),
                             "the same sample with different line endings gives different facts: %r"
                             % (text,))


class TheReadingTest(unittest.TestCase):
    """器械报的那张表：先证明它读全了，再与 allowlist 两向对账。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.hits = hits_of(cls.reading)
        cls.files, cls.literals = scan_counts(cls.reading)
        cls.entries = load_allowlist()

    def test_the_instrument_ran_and_reported_its_table(self):
        self.assertEqual(self.reading.returncode, 0,
                         "the instrument did not finish (it only prints the table the build made):\n%s"
                         % "\n".join(self.reading.text.splitlines()[:4]))
        self.assertTrue(self.hits, "the table carries no CJK literal at all: this criterion would then spin"
                                   " on nothing (%s)" % UNIT_HINT)

    def test_the_reading_agrees_with_itself_about_how_much_it_read(self):
        self.assertEqual([], count_problems(self.reading), "\n".join(count_problems(self.reading)))

    def test_the_two_sides_cover_the_same_literals(self):
        bad, _table = reconcile(self.hits, self.entries)
        self.assertEqual([], bad, "on the real tree it has to be green:\n" + "\n".join(bad))
        print("[T94] %d CJK literal rows out of %d source files, all of them covered by %d allowlist"
              " entries" % (len(self.hits), self.files, len(self.entries)))

    def test_the_scan_reached_the_whole_tree(self):
        self.assertGreaterEqual(self.files, FLOOR_FILES,
                                "the scan read only %d source files under src/: the table is missing some"
                                " (the build step's glob is narrower than the tree)" % self.files)
        self.assertGreaterEqual(len(self.hits), FLOOR_LITERALS,
                                "the table carries only %d CJK literals: the scan is missing some"
                                % len(self.hits))
        distinct = {(path, body) for path, _line, body in self.hits}
        self.assertGreaterEqual(len(distinct), FLOOR_DISTINCT,
                                "only %d distinct CJK literals were read: the scan is missing some"
                                % len(distinct))

    def test_the_files_carrying_a_cjk_literal_are_the_files_in_the_allowlist(self):
        self.assertEqual(sorted({path for path, _line, _body in self.hits}),
                         sorted({entry["path"] for entry in self.entries}),
                         "the set of files carrying CJK literals differs from the set of paths in the"
                         " allowlist (one side of this pair moved)")


class TheAllowlistItselfTest(unittest.TestCase):
    """登记表自己的形状：每条都得说得清为什么那一条是数据而不是文本。这半边读的是 allowlist。"""

    def test_every_entry_has_a_kind_and_a_reason(self):
        entries = load_allowlist()
        self.assertGreaterEqual(len(entries), 185,
                                "the registry holds only %d entries: who emptied it?" % len(entries))
        for entry in entries:
            reason = reason_of(entry)
            self.assertTrue(reason.strip(),
                            "this entry carries no reason (why it is data and not text): %r" % (entry,))
            self.assertIn("data", reason.lower(),
                          "the reason has to say why it is data and not text: %r" % (entry,))

    def test_an_entry_without_a_reason_is_red(self):
        entry = dict(path="x.cpp", kind="a-kind-nobody-wrote-down", text="全ての親", count=1)
        bad, _table = reconcile([("x.cpp", 1, "全ての親")], [entry])
        joined = reds(self, bad, "[D]")
        self.assertIn("a-kind-nobody-wrote-down", joined)

    def test_a_duplicated_entry_is_red(self):
        entry = dict(path="x.cpp", kind="fixture-data-name", text="全ての親", count=1)
        bad, _table = reconcile([("x.cpp", 1, "全ての親")], [entry, dict(entry)])
        reds(self, bad, "[DUPLICATE]")

    def test_an_empty_registry_is_red(self):
        bad, _table = reconcile([("x.cpp", 1, "全ての親")], [])
        reds(self, bad, "the allowlist is empty")

    def test_the_window_widget_copy_is_its_own_kind_and_goes_empty_with_ticket_13(self):
        entries = [entry for entry in load_allowlist() if entry["kind"] == "gui-widget-copy"]
        self.assertEqual({"src/session/app_session.cpp", "src/session/app_session_load.cpp",
                          "src/session/file_dialogs.cpp"},
                         {entry["path"] for entry in entries},
                         "where this category lands has changed: either it became empty (ticket 13 closed"
                         " it) or the registry has to follow")
        occurrences = sum(entry.get("count", 1) for entry in entries)
        self.assertEqual(48, occurrences,
                         "ticket 20 registered 49 interface texts (ticket 06 removed 5 of them and added"
                         " 4): the measurement is %d (after ticket 13 closes this number has to get"
                         " smaller, and what changes then is this one assertion, not hiding the"
                         " difference)" % occurrences)
        why = KINDS["gui-widget-copy"]
        self.assertIn("13", why, "the reason of this category has to name ticket 13: %s" % why)
        self.assertIn("empty", why, "the reason of this category has to state that it becomes empty once"
                                    " ticket 13 closes: %s" % why)


class TheReconciliationGoesRedTest(unittest.TestCase):
    """两向都要能红：注入的是读数（器械会报什么），不是源码。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.hits = hits_of(cls.reading)
        cls.entries = load_allowlist()

    def test_the_control_arm_is_silent(self):
        self.assertEqual([], reconcile(self.hits, self.entries)[0])

    def test_a_literal_no_entry_covers_is_red_and_names_file_line_and_text(self):
        body = "这个字面量不该在源码里"
        bad, _table = reconcile(self.hits + [("src/core/flag_scope.cpp", 361, body)], self.entries)
        joined = reds(self, bad, "[CJK]")
        self.assertIn("src/core/flag_scope.cpp:361", joined, "the red has to name which line:\n" + joined)
        self.assertIn(body, joined, "the red has to name the literal:\n" + joined)

    def test_a_literal_the_scan_stopped_finding_is_red_and_names_the_entry(self):
        path, body = next((entry["path"], entry["text"]) for entry in self.entries
                          if entry.get("count", 1) == 1
                          and sum(1 for hit in self.hits
                                  if (hit[0], hit[2]) == (entry["path"], entry["text"])) == 1)
        pruned = [hit for hit in self.hits if (hit[0], hit[2]) != (path, body)]
        bad, _table = reconcile(pruned, self.entries)
        joined = reds(self, bad, "[EMPTY]")
        self.assertIn(path, joined, "the red has to name the file the entry points at:\n" + joined)
        self.assertIn(body, joined, "the red has to name which literal was translated away:\n" + joined)

    def test_one_copy_too_many_of_a_covered_literal_is_red_as_drift(self):
        path, body = next((entry["path"], entry["text"]) for entry in self.entries
                          if entry.get("count", 1) == 1)
        bad, _table = reconcile(self.hits + [(path, 1, body)], self.entries)
        joined = reds(self, bad, "[DRIFT]")
        self.assertIn(path, joined, "the red has to name the file:\n" + joined)
        self.assertIn(body, joined, "the red has to name the literal:\n" + joined)

    def test_a_table_that_came_out_empty_is_red_not_green(self):
        bad, _table = reconcile([], self.entries)
        joined = reds(self, bad, "[EMPTY]")
        self.assertEqual(len(self.entries),
                         sum(1 for line in joined.splitlines() if line.startswith("[EMPTY]")),
                         "an empty table has to make every entry red (a table that came out empty cannot"
                         " be read as the tree carrying nothing):\n" + joined)

    def test_an_entry_asking_for_more_copies_than_the_scan_found_is_red(self):
        doctored = [dict(entry) for entry in self.entries]
        doctored[0]["count"] = doctored[0].get("count", 1) + 3
        bad, _table = reconcile(self.hits, doctored)
        reds(self, bad, "[EMPTY]")


if __name__ == "__main__":
    unittest.main(verbosity=2)
