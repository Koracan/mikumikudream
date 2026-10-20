#!/usr/bin/env python3
"""i18n 目录那一份（以及它的行尾规则）的判据。

这个模块原来叫 the sources say it：它读 src/ 下的文本，判「公共机器里不出现 mode 字样」「产品路径读不到
mode 那一格」「某件事只有一处实现」这几族。判据不读源码之后，那几族各自换形或删掉，每条都留了话（见
下面）；留在这里的是读 i18n 数据的那两族 —— 那不是源码文本，是产品要照着说的那一份数据。
"""
import os
import sys
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_common as common

from test_82_i18n_catalog import (
    CATALOG,
    CATALOG_REL,
    CATALOG_RULES,
    CODE_LANGUAGES,
    KEY_CHARSET,
    catalog_keys,
    catalog_line_ending_problems,
    gui_environment,
    keys_without_english,
    read_catalog,
)

#   TheCommonStructureNamesNoModeTest 已删（票 12）：它读 src/core/physics_stepper.h 与 src/physics 下每一份
#   文件，判那台公共机器里不出现任何一个预览 mode 的字样。判不了：那是源码里的拼法，它本来也只判得出「这个
#   词没写在那里」，判不出「两条预览真的走同一台机器」。现在由谁拦：test_111 按产品读数判（两条预览下同一
#   帧的 digest、rewind 与 evaluations 各自是什么），test_113 判 --preview 那一格流到世界里去的起点。

#   TheRebuildRuleIsWrittenOnTheWorldInputsTest 已删（票 12）：它读 src/session/timeline_world.cpp 的文本，
#   判重建规则写在「世界输入」上而不是帧号上。判不了：源码文本的形状。现在由谁拦：test_111 的 timeline_dump
#   读数 —— 三条重建理由（frame-rewound / world-inputs-changed / same-frame-rerun）各由一条用例按行为判，
#   并且带 MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT 那条注入缝做反证。

#   TheEditReadsOnePosePassTest 已删（票 12）：它读 src/session/gizmo_session*.cpp 与 src/eval 的两份文本，
#   数那一处编辑读数出现在几个函数里。判不了：源码文本。现在由谁拦：test_116 按产品读数判（两个预览下的
#   edit_digest / product_bytes / 画出来的字节摘要各自是什么，以及改的是同一个骨、同一帧）。

#   TheProductPathCannotReadTheModeCellTest 已删（票 12）：它读产品路径那几份文件的文本，判那条路不出现
#   mode 那一格。判不了：产品自报里没有「这条路读不到那一格」这一格，读文本又正是被禁的那件事。现在由谁拦：
#   「实时预览不污染产品」由 test_116 与 test_115 的行为读数判（两个预览下的产物字节、世界起点）。

#   TheModalQuestionIsOnlyReachableWithARealWindowTest 已删（票 12）：它读 src/gui 的文本，判那个模态问题
#   被 has_a_real_window() 那道守卫挡住。判不了：离屏下那条路走不到，产品也没有读数说出「谁挡住了它」——
#   这一族从此没人守（test_130 里那一句注释写着同一件事）。

#   ThePreviewDefaultTest 已删（票 12）：它读 src/ 全树，判里面不再出现 default_preview_name /
#   host_.real_window 这两个拼法。判不了：源码文本。现在由谁拦：会话自己的初值（导出预览）由 test_138 的
#   empty read 判；窗口那一台说自己跑实时预览的那一句在离屏上读不出来，今天没有判据盯着它。

#   TheDeclarationSourceHasOneReaderTest 已删（票 12）：它读 tests/ 自己的模块，判会话声明表那份源码文本
#   只有一个读者。现在不需要了：那份文本一条判据都不读（会话声明改由 session_state_shape_test 的 SESSIONDECL
#   行自报），所以「有几个读者」这件事没有对象了。

#   TheGroupLivesInExactlyOnePlaceTest 已删（票 12）：它读 src/gui/param_groups.cpp 与 src/gui/entries.cpp
#   的文本，判每个声明过的参数要么来自一个参数组、要么是入口自己写的那一行。判不了：源码文本的拼法。现在由
#   谁拦：入口表本身由 window_entries_report 的 ENTRY / ENTRY_PARAM 行自报，test_87 / test_88 / test_89 拿它
#   与产品自己的 --help 两向对账（一个入口声明了哪个参数，帮助页上就渲染得出哪一个，反之亦然）。

#   ThePortUsesTheOneExecutorTest 已删（票 12）：它读 src/ 全树，判那个执行器只有一份实现、控制端口只经它
#   跑。判不了：源码文本。现在由谁拦：链接集合那一族（test_143 / test_144）判哪一份被链进哪个目标，产品那
#   一侧由 test_92 与控制端口的答案读数判（port 那条路上的答案与命令行的答案逐字相同）。
#   同一条承诺的另一半（tests/test_141_the_executor_and_the_stepper_are_named_once.py 的
#   ThereIsExactlyOneExecutorTest 与 TheCounterProofTest：一份实现、每个调用点都经它、绑定只有一个入口）随
#   之整份模块删掉，理由同上 —— 它读的是 src/ 的文本，而「哪一份被链进来」由链接集合说，「这条路上的答案
#   与那条路上的答案是否逐字相同」由产品读数说。


class CatalogFileTest(unittest.TestCase):

    def setUp(self):
        self.table, self.rows, self.raw = read_catalog()

    def test_it_is_utf8_text_with_one_row_per_key_and_language(self):
        self.assertNotIn(b"\xef\xbb\xbf", self.raw, "the catalog must not carry a BOM (that would give the key on the first line three extra bytes)")
        self.assertEqual([], catalog_line_ending_problems(self.raw),
                         "the line endings are wrong (what is judged is the checked-out bytes: after parsing one compares the structure; to judge the bytes you need deterministic line endings first)")
        with tempfile.TemporaryDirectory() as tmp:
            crlf = os.path.join(tmp, "catalog.tsv")
            with open(crlf, "wb") as handle:
                handle.write(self.raw.replace(b"\n", b"\r\n"))
            with open(crlf, "rb") as handle:
                problems = catalog_line_ending_problems(handle.read())
            self.assertEqual(1, len(problems),
                             "counter-evidence: the line-ending check has to go red once the same content is written as CRLF: %s" % problems)
        problems = []
        for number, key, lang, value, count in self.rows:
            if count != 3:
                problems.append("line %d has %d fields (it has to have 3: key<TAB>lang<TAB>text)" % (number, count))
            if not KEY_CHARSET.match(key):
                problems.append("line %d: the key %r does not have the right shape (only A-Za-z0-9_.- is allowed)" % (number, key))
            if not lang or not lang.isascii() or not lang.islower():
                problems.append("line %d: the language code %r does not look like a language code (lowercase ASCII)" % (number, lang))
            if not value.strip():
                problems.append("the text on line %d is empty (empty text makes tr() fall back, and falling back is another thing)" % number)
            for char, why in (("\t", "TAB"), ("\n", "newline"), ('"', "double quote")):
                if char in value:
                    problems.append("the text on line %d holds a %s: the catalog is line by line and the probe readings are line by line"
                                    " (the double quote is the quote of that line)" % (number, why))
        self.assertEqual([], problems, "the catalog has bad lines:\n" + "\n".join(problems))
        order = [(key, lang) for _n, key, lang, _v, _c in self.rows]
        self.assertEqual(sorted(order), order,
                         "the lines of the catalog are not ordered by (key, language): the same content would lay itself out as two different byte sequences")
        self.assertEqual(len(order), len(set(order)), "the same (key, language) appears twice: tr() only takes the first one")
        self.assertEqual([], sorted(keys_without_english(self.table)),
                         "these keys have no English default line: the second leg of the fallback chain (this language is not translated -> English) is gone")

    def test_the_languages_are_exactly_the_ones_the_code_knows(self):
        in_catalog = {lang for _key, lang in self.table}
        without_rows = sorted(set(CODE_LANGUAGES) - in_catalog)
        unknown = sorted(in_catalog - set(CODE_LANGUAGES))
        self.assertEqual([], without_rows,
                         "a language the code knows but the catalog has no row for: under that language tr() only falls back to "
                         "English, while the packager would think it exists (it would ship a README that falls "
                         "back to English): %s" % without_rows)
        self.assertEqual([], unknown,
                         "a language the catalog has but the code does not know: nobody can read that column (yet the packager "
                          "would ship a README for it): %s"
                         % unknown)
        for code in CODE_LANGUAGES:
            self.assertTrue(any(key == "language." + code for key, _lang in self.table),
                            "the language.%s entry is not in the catalog: then the status bar cell cannot report which language it is using" % code)

    def test_every_readme_sentence_has_a_row_for_every_language(self):
        keys = sorted(key for key in catalog_keys(self.table) if key.startswith(common.README_KEY_PREFIX))
        self.assertGreaterEqual(len(keys), 30,
                                "only %d readme.* keys were read: this criterion would judge an empty thing" % len(keys))
        missing = [(key, code) for key in keys for code in CODE_LANGUAGES
                   if (key, code) not in self.table]
        self.assertEqual([], missing,
                         "these README sentences have no row in that language (that copy of the README would fall back "
                         "to English, while one README per language is the whole point): %s" % missing)

    def test_dropping_one_key_names_it_and_a_dropped_english_row_names_it(self):
        for victim in sorted(catalog_keys(self.table)):
            trimmed = {(key, lang): value for (key, lang), value in self.table.items()
                       if key != victim}
            self.assertEqual([], sorted(keys_without_english(trimmed)),
                             "after deleting the two rows of %s, every remaining entry still carries its English default row: %s"
                             % (victim, sorted(keys_without_english(trimmed))))
        zh_only = {(key, lang): value for (key, lang), value in self.table.items()
                   if not (key == "dock.help" and lang == "en")}
        self.assertEqual(["dock.help"], sorted(keys_without_english(zh_only)),
                         "when only the English default row of dock.help is deleted, the one named must be exactly it: %s"
                         % sorted(keys_without_english(zh_only)))

    def test_the_catalog_path_carries_its_own_line_ending_rule(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, CATALOG_RULES)),
                        "the catalog has no .gitattributes of its own next to it (ADR-0016: the rule lives next to that tree, no root-wide wildcard)")

        def attrs(rel):
            proc = subprocess.run(["git", "check-attr", "text", "eol", "--", rel],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", cwd=ROOT)
            got = {}
            for line in proc.stdout.splitlines():
                _path, name, value = line.split(":")
                got[name.strip()] = value.strip()
            return got

        here = attrs(CATALOG_REL)
        self.assertEqual("set", here.get("text"),
                         "the text attribute of the catalog is not set: it has no deterministic-line-endings guarantee: %s" % here)
        self.assertEqual("lf", here.get("eol"), "the line-ending rule of the catalog is not eol=lf: %s" % here)
        self.assertFalse(os.path.isfile(os.path.join(ROOT, ".gitattributes")),
                         "there is an extra .gitattributes at the repository root: it would move the checked-out bytes of hundreds of files at once and make 'there is a rule' meaningless (ADR-0016)")
        probe = tempfile.mkdtemp(prefix="t82-attr-control-")
        try:
            with open(os.path.join(probe, ".gitattributes"), "w", encoding="utf-8") as handle:
                handle.write("catalog/* text eol=lf" + chr(10))
            os.makedirs(os.path.join(probe, "catalog"))
            subprocess.run(["git", "init", "-q"], cwd=probe, check=True)
            inside = subprocess.run(["git", "check-attr", "text", "eol", "--", "catalog/x.tsv"],
                                    cwd=probe, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace").stdout
            sibling = subprocess.run(["git", "check-attr", "text", "eol", "--", "elsewhere/x.tsv"],
                                     cwd=probe, capture_output=True, text=True, encoding="utf-8",
                                     errors="replace").stdout
        finally:
            shutil.rmtree(probe, ignore_errors=True)
        self.assertIn("set", inside, "the side of the control tree that does have the rule has to report set: %s" % inside)
        self.assertIn("lf", inside, inside)
        self.assertIn("unspecified", sibling,
                      "the side of the control tree that has no rule has to report unspecified: %s" % sibling)


# 删掉的一族判据（LiteralScanTest）：它读 src/gui 下那几份文件的文本，在界面文本的调用点上找中日韩字面
# 量、并数剥注释剥掉的字符。它判不了什么：某个字面量出现在哪个调用点、目录里有哪几行没人用，是源码文本的
# 形状，判据不许读源码（ADR-0045），它读的那几张扫描面（SCAN_FILES / EXEMPT_UI_TEXT / comment_spans）也
# 随之从 tests/test_82_i18n_catalog.py 删掉。它原来拦的两件事现在各有接班人：窗口真的把某个键渲染成点路径
# 时，tests/test_82_i18n_catalog.py 那条 raw-key 判据在读数上点名它；字面量清点由构建期的 CJK 表与
# tools/cjk_literal_allowlist.jsonl 的单向对账判（票 04）：扫出来的字面量没被 allowlist 盖住就红，反过来
# 「条目变空」不是缺陷 —— CJK 越少越好，条目以后还要删。


class CatalogReachabilityTest(unittest.TestCase):

    def test_the_catalog_next_to_the_exe_is_the_tracked_one(self):
        environment = gui_environment()
        deployed = os.path.join(os.path.dirname(environment.exe), "i18n", "catalog.tsv")
        self.assertTrue(os.path.isfile(deployed),
                        "there is no i18n/catalog.tsv next to the exe: tr() looks for it by applicationDirPath() at run time, so the build has to deploy the catalog there (src/gui/CMakeLists.txt)")
        with open(deployed, "rb") as handle:
            got = handle.read()
        with open(CATALOG, "rb") as handle:
            want = handle.read()
        self.assertEqual(want, got,
                         "the deployed copy and the committed copy are not the same bytes: a copy change will show no effect (or the old effect)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
