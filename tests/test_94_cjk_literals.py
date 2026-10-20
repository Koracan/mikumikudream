#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据：构建期扫出的 CJK 字面量，与 tools/cjk_literal_allowlist.jsonl 单向对账。

事实从哪儿来
------------
器械 exe（tests/test_94_cjk_literals.cpp）自报的那张表：表由构建从 src/ 扫出来
（cmake/mmdm_cjk_literals.cmake 跑 tools/check_cjk_literals.py --emit）。本模块不打开 src/ 下的任何
文件 —— 这正是 ADR-0045 要的事：判据读产品自己报的事实，不读产品写自己的那份文本，所以一句措辞挪
了、src/ 全树格式化过，它都不会跟着红。

只判一个方向：白名单得盖住扫描
---------------
- 判的那一向：扫出来的每条带 CJK 的字面量都得有一条 allowlist 条目盖住它，否则红，红里点名文件、行与
  正文（扫出来的 ⊆ 白名单）。
- 不判的那一向：某条条目的字面量不在了 —— 译成英文、删掉，或者那条条目本身被删掉 —— 是绿的。
  用户的规矩：CJK 越少越好，条目以后还要删，陈旧的条目是一件杂事，不是缺陷。把「条目还在、字面量没
  了」判红，罚的恰好是我们要的那个方向。
- 所以本模块里没有任何一条判断会让「删一条 allowlist 条目」或者「把某条条目指的那个字面量译走 / 删
  掉」变成失败，条目的 count 也不再被读。

读数自己的形状（「这一趟读全了没有」，不是对账）
------------------------
器械报 CJK_SCAN files=… literals=…。本模块只数 src/ 下有几份 .cpp / .h，与那个 files= 比：files= 对
不上、literals=0、literals= 与它自己打的行数对不上，这一趟的读数就不可信，走具名红并在理由里写清它
没读全。这里只列文件名单，不打开任何一份 —— 文件清单不是读源码（docs/agents/test-disciplines.md §7）。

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

#: src/ 下被构建期扫描覆盖的那两种后缀（cmake/mmdm_cjk_literals.cmake 就 glob 这两个）。写在这里
#: 是故意的：读数形状那一半自己数树的文件名，借扫描器的 walk 就成了拿扫描器判扫描器自己。
SOURCE_SUFFIXES = (".cpp", ".h")
SRC = os.path.join(ROOT, "src")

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
        "language catalogue's turf, so these are the entries that should be translated away first (the "
        "14 dialog strings move into i18n/, the 35 dead columns are deleted or become the display "
        "source); while they are still here the registry names them instead of exempting them quietly.",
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


def source_file_count(root=SRC):
    """src/ 下有几份 .cpp / .h：只列名单，不打开任何一份（ADR-0045：文件清单不是读源码）。"""
    found = 0
    for base, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name not in (".git", "build", "__pycache__")]
        found += sum(1 for name in names if name.endswith(SOURCE_SUFFIXES))
    return found


def shape_problems(reading, tree_files):
    """这一趟读全了没有：扫描自报的规模 vs src/ 的名单 vs 它自己打的行数。只比数，不看源码文本。"""
    files, literals = scan_counts(reading)
    rows = reading.cjk_literals()
    problems = []
    if files != tree_files:
        problems.append(
            "[SHAPE] the CJK_SCAN row says files=%d and src/ holds %d source file(s) (%s): this reading did"
            " not read the whole tree, so whether the allowlist covers what the tree carries is not"
            " something this reading can answer"
            % (files, tree_files, "/".join(SOURCE_SUFFIXES)))
    if literals != len(rows):
        problems.append("the scan row says literals=%d and the instrument printed %d CJK_LITERAL row(s):"
                        " the same reading disagrees with itself" % (literals, len(rows)))
    if literals == 0:
        problems.append("the scan row says literals=0: a table with no row at all cannot be told apart"
                        " from a scan that read nothing, so this run has nothing to judge")
    return problems


def reconcile(hits, entries):
    """(problem list, hit table). Pure: no filesystem, no git, no environment.

    hits is what the build-time scan found (the instrument's rows) and entries is the registry to judge
    it against; both are arguments, which is what lets a case inject a broken reading without touching
    the repository (and without reading src/).

    One way only: a hit with no entry is red; an entry with no hit is not judged at all. Deleting a CJK
    literal -- or the entry that named it -- is the direction this table exists to reward, so nothing
    here may make that red. An entry that no longer matches anything is a chore to delete later, not a
    defect.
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
            bad.append("[DUPLICATE] two allowlist entries for the same literal: %s %r -- one literal is one"
                       " entry; two of them say the same thing twice and hide which one is meant"
                       % (entry["path"], entry["text"][:40]))
        registry[key] = entry

    for path, line, body in hits:
        table.setdefault((path, body), []).append(line)

    for key in sorted(table, key=lambda k: (k[0], table[k][0])):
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


def covered_hits(hits, entries):
    """被条目盖住、且正文短到 [CJK] 那句红会原样点名它的那几条 (文件, 行, 正文)。"""
    registry = {(entry["path"], entry["text"]) for entry in entries}
    return [hit for hit in hits if (hit[0], hit[2]) in registry and len(hit[2]) <= 60]


def doctored(reading, files=None, literals=None, drop=None):
    """同一份读数改一处、再让读者读一遍：drop 挑出要剪掉的行，files / literals 改它自称的规模。

    改文本而不是手写一份假的：器械那种行形（含转义）只有 tests/instrument_self_report.py 一份实现。
    """
    lines = [line for line in reading.text.splitlines() if not (drop and drop(line))]
    scanned_files, scanned_literals = scan_counts(reading)
    if files is None:
        files = scanned_files
    if literals is None:
        literals = scanned_literals - (len(reading.text.splitlines()) - len(lines))
    out = []
    for line in lines:
        if line.startswith(instrument.TAG_CJK_SCAN + " "):
            line = "CJK_SCAN files=%d literals=%d cells=2" % (files, literals)
        elif line.startswith(instrument.TAG_INSTRUMENT + " "):
            line = "INSTRUMENT version=%d lines=%d cells=2" % (instrument.LINE_VERSION, len(lines) - 1)
        out.append(line)
    return instrument.parse("\n".join(out))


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
        registry = [dict(path="x.cpp", kind="fixture-data-name", text="全ての親")]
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
    """器械报的那张表：先证明它读全了，再判白名单盖住了它（扫出来的 ⊆ 白名单那一向）。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.hits = hits_of(cls.reading)
        cls.files, cls.literals = scan_counts(cls.reading)
        cls.entries = load_allowlist()
        cls.tree_files = source_file_count()

    def test_the_instrument_ran_and_reported_its_table(self):
        self.assertEqual(self.reading.returncode, 0,
                         "the instrument did not finish (it only prints the table the build made):\n%s"
                         % "\n".join(self.reading.text.splitlines()[:4]))
        self.assertTrue(self.hits, "the table carries no CJK literal at all: this criterion would then spin"
                                   " on nothing (%s)" % UNIT_HINT)

    def test_the_reading_says_how_much_of_the_tree_it_read(self):
        problems = shape_problems(self.reading, self.tree_files)
        self.assertEqual([], problems, "\n".join(problems))

    def test_every_scanned_literal_is_covered_by_an_entry(self):
        bad, _table = reconcile(self.hits, self.entries)
        self.assertEqual([], bad, "on the real tree it has to be green:\n" + "\n".join(bad))
        print("[T94] %d CJK literal rows out of %d source files, all of them covered by %d allowlist"
              " entries" % (len(self.hits), self.files, len(self.entries)))


class TheAllowlistItselfTest(unittest.TestCase):
    """登记表自己的形状：每条都得说得清为什么那一条是数据而不是文本。这半边读的是 allowlist。"""

    def test_every_entry_has_a_kind_and_a_reason(self):
        for entry in load_allowlist():
            reason = reason_of(entry)
            self.assertTrue(reason.strip(),
                            "this entry carries no reason (why it is data and not text): %r" % (entry,))
            self.assertIn("data", reason.lower(),
                          "the reason has to say why it is data and not text: %r" % (entry,))

    def test_an_entry_without_a_reason_is_red(self):
        entry = dict(path="x.cpp", kind="a-kind-nobody-wrote-down", text="全ての親")
        bad, _table = reconcile([("x.cpp", 1, "全ての親")], [entry])
        joined = reds(self, bad, "[D]")
        self.assertIn("a-kind-nobody-wrote-down", joined)

    def test_a_duplicated_entry_is_red(self):
        entry = dict(path="x.cpp", kind="fixture-data-name", text="全ての親")
        bad, _table = reconcile([("x.cpp", 1, "全ての親")], [entry, dict(entry)])
        reds(self, bad, "[DUPLICATE]")

    def test_an_empty_registry_is_red(self):
        bad, _table = reconcile([("x.cpp", 1, "全ての親")], [])
        reds(self, bad, "the allowlist is empty")


class TheReconciliationJudgesOneWayTest(unittest.TestCase):
    """只判一个方向：红只从「扫出来的有一条没被盖住」那一向来。注入的是读数，不是源码。"""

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

    def test_a_covered_literal_that_is_gone_is_green_not_red(self):
        """用户那条决定：CJK 少了是我们要的方向，条目陈旧是杂事 —— 剪掉一条被盖住的字面量仍旧绿。"""
        hits = covered_hits(self.hits, self.entries)
        self.assertTrue(hits, "no covered literal to prune: this case would then judge nothing")
        path, _line, body = hits[0]
        pruned = [hit for hit in self.hits if (hit[0], hit[2]) != (path, body)]
        bad, _table = reconcile(pruned, self.entries)
        self.assertEqual([], bad,
                         "fewer CJK literals than entries must be green (%s %r is now a stale entry:"
                         " deleting it later is a chore, not a defect):\n%s"
                         % (path, body, "\n".join(bad)))

    def test_deleting_the_entry_while_its_literal_is_still_there_is_red(self):
        """白名单那一向仍然咬人：条目被删、字面量还在 -> [CJK] 点名文件与正文。"""
        hits = covered_hits(self.hits, self.entries)
        self.assertTrue(hits, "no covered literal to un-cover: this case would then judge nothing")
        path, _line, body = hits[0]
        kept = [entry for entry in self.entries if (entry["path"], entry["text"]) != (path, body)]
        self.assertEqual(len(self.entries) - 1, len(kept),
                         "one entry was meant to be dropped and the registry did not lose exactly one")
        bad, _table = reconcile(self.hits, kept)
        joined = reds(self, bad, "[CJK]")
        self.assertIn(path, joined, "the red has to name the file:\n" + joined)
        self.assertIn(body, joined, "the red has to name the literal:\n" + joined)

    def test_a_table_with_no_row_at_all_does_not_turn_the_entries_red(self):
        """空表不该靠条目来红：拿条目跟扫描对数是反方向，反方向不是缺陷。"""
        bad, _table = reconcile([], self.entries)
        self.assertEqual([], bad,
                         "an empty table made %d entries red: judging entries against the scan is the"
                         " reverse direction, and a stale entry is not a defect:\n%s"
                         % (len(self.entries), "\n".join(bad)))


class TheReadingShapeGoesRedTest(unittest.TestCase):
    """这一族不是对账：它判「这一趟读全了没有」，红走具名红（[SHAPE]）；NotJudged 不在这份判据里。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.files, cls.literals = scan_counts(cls.reading)
        cls.tree_files = source_file_count()

    def test_a_reading_that_read_fewer_files_than_src_holds_is_not_green(self):
        self.assertGreater(self.tree_files, 0, "src/ holds no .cpp/.h at all: %s" % SRC)
        short = doctored(self.reading, files=self.tree_files - 1)
        joined = reds(self, shape_problems(short, self.tree_files), "[SHAPE]")
        self.assertIn("says files=%d" % (self.tree_files - 1), joined,
                      "the red has to name what the reading claims (files=%d):\n%s"
                      % (self.tree_files - 1, joined))
        self.assertIn("src/ holds %d" % self.tree_files, joined,
                      "the red has to name what src/ holds:\n" + joined)

    def test_a_reading_with_no_literal_row_at_all_is_not_green(self):
        empty = doctored(self.reading, drop=lambda line: line.startswith(instrument.TAG_CJK_LITERAL + " "))
        joined = reds(self, shape_problems(empty, self.tree_files), "literals=0")
        self.assertIn("has nothing to judge", joined,
                      "the red has to say this run has nothing to judge:\n" + joined)

    def test_a_reading_that_disagrees_with_itself_is_not_green(self):
        inflated = doctored(self.reading, literals=self.literals + 1)
        reds(self, shape_problems(inflated, self.tree_files), "disagrees with itself")


if __name__ == "__main__":
    unittest.main(verbosity=2)
