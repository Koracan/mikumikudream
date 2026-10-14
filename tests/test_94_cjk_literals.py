#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ticket 23: no CJK in the string literals under src/, against a justified allowlist (both ways).

The criterion itself is tools/check_cjk_literals.py; this module is the pair, the way
tests/test_61_recorded_bytes_eol.py is the pair for tools/check_recorded_bytes_eol.py: first the
control group (the instrument is right on constructed input), then the criterion on the real tree,
then the counter-proofs. Every counter-proof here is a case, not a story: if somebody rewrites the
scanner, the stripper or the registry, the case that pinned it goes red instead of the criterion
quietly changing meaning.
"""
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

#: The shape that breaks a scanner: a character literal whose body is a double quote.
QUOTE_CHAR_LITERAL = re.compile(r"'(?:\\.|[^'\\])'")

#: The file used to inject "somebody put a Chinese literal back": today it has **no** CJK literal at
#: all (ticket 21 measured that file: 0), so every hit in it comes from the injection and nothing else.
CLEAN_FILE = "src/core/flag_scope.cpp"
CLEAN_ANCHOR = "std::string scope_refusal(const std::string& invocation, const std::vector<std::string>& ignored,"

#: An entry the registry really holds (ticket 21 A): the selftest writes this bone name into a PMX.
SAMPLE_ENTRY = ("src/io/selftest/pmx_selftest.cpp", "全ての親")


def hits_of(rel, text, strip=True):
    """The CJK literals of one text, the way the criterion sees them."""
    return guard.scan_text(rel, text, strip=strip)


def lits_of(text, strip=True):
    """Every double-quoted literal of one text (CJK or not) -- what tells a phantom literal apart."""
    return [(lit.line, lit.body) for lit in guard.literals_of(text, strip=strip)]


def tree_hits_with(rel, text, strip=True):
    """The whole tree's hits with one file's text replaced -- the injection seam."""
    kept = [hit for hit in guard.scan() if hit[0] != rel]
    return kept + hits_of(rel, text, strip=strip)


def reds(case, bad, needle, rel):
    """The red has to be there, and it has to name both the literal and the file."""
    case.assertTrue(bad, "this one did not go red: the criterion no longer judges this")
    joined = "\n".join(bad)
    case.assertIn(needle, joined, "the red has to name %r:\n%s" % (needle, joined))
    case.assertIn(rel, joined, "the red has to name the file %s:\n%s" % (rel, joined))


def _src_texts():
    return [(os.path.relpath(path, ROOT).replace("\\", "/"), guard.read_text(path))
            for path in guard.source_files()]


class TheScanTest(unittest.TestCase):
    """控制组：扫描器在一段构造出来的源码上给出**该给**的答案。"""

    SAMPLE = (
        "#include <string>\n"                                # 1
        "// 中文注释：这里有一个引号 \"，后面跟着一句中文\n"    # 2
        "/* 块注释里的中文 \" 不算字面量 */\n"                  # 3
        "const char *label = \"全ての親\";\n"                  # 4
        "const char *ascii  = \"all-parent\";\n"              # 5
        "const char quote   = '\"';\n"                         # 6
        "const char *after_quote = \"bone\";\n"               # 7
    )

    def test_a_cjk_literal_is_named_with_its_file_and_its_line(self):
        self.assertEqual([(CLEAN_FILE, 4, "全ての親")], hits_of(CLEAN_FILE, self.SAMPLE),
                         "the scanner did not pick up that one literal (or read the characters inside a comment as a literal): %s"
                         % (hits_of(CLEAN_FILE, self.SAMPLE),))

    def test_a_chinese_comment_is_not_a_literal(self):
        """本仓口径：注释可以中文（tests/test_71_comments_carry_no_ticket_or_doc_pointer.py 扫的就是
        它们）。这一条是「注释不算」的钉子：把两行中文注释拿掉，命中的**字面量集合**一模一样
        （行号当然会挪，所以只比字面量本身）。"""
        without = self.SAMPLE.replace("// 中文注释：这里有一个引号 \"，后面跟着一句中文\n", "")
        without = without.replace("/* 块注释里的中文 \" 不算字面量 */\n", "")
        self.assertEqual([body for _rel, _line, body in hits_of(CLEAN_FILE, self.SAMPLE)],
                         [body for _rel, _line, body in hits_of(CLEAN_FILE, without)],
                         "the Chinese inside a comment was taken for a literal")

    def test_full_width_forms_and_cjk_punctuation_are_caught(self):
        """票面点名的一条：中日韩标点与全角形式也要红，不只是汉字。"""
        for body in ("、", "。", "「", "」", "Ａ", "１", "　", "ー", "〜"):
            sample = "const char *a = \"%s\";\n" % body
            self.assertEqual([("x.cpp", 1, body)], hits_of("x.cpp", sample),
                             "the full-width form / CJK punctuation %r was not caught (a criterion that only knows hanzi is too narrow)" % body)

    def test_a_character_literal_does_not_open_a_string(self):
        """陷阱一：字符字面量里的双引号不是定界符。
        票 20 与票 22 的扫描器都栽在这一位上（前者多报 6 条、后者把两段注释读成了字面量）。"""
        sample = ('const char quote = \'\\"\';\n'
                  'const char *a = "ascii one";\n'
                  'const char *b = "ascii two";\n')
        self.assertEqual([(2, "ascii one"), (3, "ascii two")], lits_of(sample),
                         "the quote inside a character literal was taken for the string delimiter (the literals it read: %s)"
                         % (lits_of(sample),))
        # 控制组要贴住真实的数量：这个形状在 src/ 里真的存在，不是靠一段没人写的代码过的
        real = sum(len(QUOTE_CHAR_LITERAL.findall(text)) for _rel, text in _src_texts())
        self.assertGreaterEqual(real, 20,
                                "only %d double-quote character literals are left in src/: this case is either out of date, "
                                "or the handling of character literals in the scanner broke long ago" % real)

    def test_a_raw_string_is_skipped(self):
        """陷阱一的另一半：R"( ... )" 里的引号与 // 都不是本判据要看的东西。"""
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
        """跳过原始字符串是个已知边界，所以它自己被钉住：src/ 今天有几条原始字符串，它们里一条
        CJK 都没有 —— 哪天有人往 HLSL 里写中文，这条会红（而不是让「跳过」变成一个盲区）。"""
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
        """反证（票面点名的那一条构造）：注释里含引号、注释后面跟着中文字面量。

        控制组：剥了注释 ⇒ 判据绿（只认代码里那一条已登记的字面量）。
        注入：把「剥注释」换成「不剥」⇒ 注释里那个引号开出了一条字面量，它不在 allowlist 里 ⇒ 红。
        """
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
        """判的是内容、不是行尾（ADR-0016 那一步的前提）：同一份源码，LF 与 CRLF 两种检出必须给出
        同一份命中集合，否则这条判据就是一条依赖平台的判据。"""
        for rel in ("src/fixtures/fixture_specs.cpp", "src/session/app_session.cpp",
                    "src/io/selftest/pmx_selftest.cpp"):
            body = guard.read_text(os.path.join(ROOT, rel.replace("/", os.sep)))
            self.assertEqual(hits_of(rel, body), hits_of(rel, body.replace("\r\n", "\n")),
                             "%s: the same source with different line endings gives a different verdict" % rel)


class TheAllowlistTest(unittest.TestCase):
    """判据本体：真树绿 + 反证 + 清单自身的形状。"""

    def test_the_real_tree_is_green(self):
        bad, table = guard.problems()
        self.assertEqual([], bad, "on the real tree it has to be green:\n" + "\n".join(bad))
        self.assertGreaterEqual(len(table), 590, "only %d distinct CJK literals were read: the scanner is missing some" % len(table))
        self.assertGreaterEqual(len(guard.scan()), 700, "the whole tree reads fewer than 700 entries: the scanner is missing some")

    def test_a_chinese_literal_put_back_into_a_real_source_file_is_red_and_names_the_line(self):
        """反证一：往 src/ 里塞一个字面量中文 ⇒ 红，红里点名文件与**那一行**。"""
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
        """反证二：把 allowlist 里任意一条字面量翻成英文 ⇒ 那一条变成空条目 ⇒ 红。
        注入站在「已经翻好了、清单忘了改」那一侧：源码里那一条换成英文，清单原封不动。"""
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
        self.assertGreaterEqual(len(allowlist), 590, "the manifest holds only %d entries: who emptied it?" % len(allowlist))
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
        """票 20 剩下的 49 条界面文本：不许静默豁免。

        它们在清单里占**单独一类**，理由写明归票 13 的语言目录、并且收口后这一类应当变空；
        双向那一半对它们一样生效（拿走任何一条都红）。
        """
        allowlist = guard.load_allowlist()
        entries = [entry for entry in allowlist if entry["kind"] == "gui-widget-copy"]
        #   票 01 把会话本体那一份按族切开之后，这一类里有一条（"未命名.project.json"，它住在
        #   suggested_project_name 里）跟着落到了 src/session/app_session_load.cpp —— 这一类逐条
        #   双向对账，落在哪一份文件里是事实，所以这里按事实多一份。
        self.assertEqual({"src/session/app_session.cpp", "src/session/app_session_load.cpp",
                          "src/session/file_dialogs.cpp"},
                         {entry["path"] for entry in entries},
                         "where this category lands has changed: either it became empty (ticket 13 closed it) or the manifest has to follow")
        occurrences = sum(entry.get("count", 1) for entry in entries)
        #   49 -> 48：会话命令层那一族的票 06 把"导入"拆成两项，随之删掉了**合并**那一份界面文案
        #   （旧的标签 1 条 + 说明 2 段 + 文件对话框的标题 1 条 + 合并过滤器 1 条 = 5 条），换进来
        #   两项各自的标签 2 条 + 说明 2 段 = 4 条（另有一条说明里那句"票 03"一起删掉）。判的还是
        #   同一件事：这一类逐条双向对账，数目写在这里，改它必须说明为什么。
        self.assertEqual(48, occurrences,
                         "ticket 20 registered 49 interface texts (ticket 06 removed 5 of them and added 4): the measurement is %d (after ticket 13 closes this number has to get smaller, "
                         "and what changes then is this one assertion, not hiding the difference)" % occurrences)
        why = guard.KINDS["gui-widget-copy"]
        self.assertIn("13", why, "the reason of this category has to name ticket 13: %s" % why)
        self.assertIn("empty", why, "the reason of this category has to state that it becomes empty once ticket 13 closes: %s" % why)

        # 双向那一半对这一类一样生效：把其中一条翻成英文（清单不动）⇒ 它变成空条目 ⇒ 红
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
        self.assertGreaterEqual(len(hits), 700, "the whole tree reads only %d CJK literals" % len(hits))
        covered = {entry["path"] for entry in guard.load_allowlist()}
        self.assertEqual(sorted({hit[0] for hit in hits}), sorted(covered),
                         "the set of files carrying CJK literals differs from the set of paths in the manifest")


if __name__ == "__main__":
    unittest.main(verbosity=2)
