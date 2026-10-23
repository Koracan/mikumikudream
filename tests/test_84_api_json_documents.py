#!/usr/bin/env python3
"""这里只剩界面文案目录（i18n）自己的判据：语言集与目录声明一致、每行三格、注释与文本列不被当语言。

原来这里还判两份渲染出来的文档：版本字面量恰好出现一次、没有日期与机器路径、只许 LF、
参数表那六格与闭集取值逐格对账、控制端口那份的十节按固定次序、数字全部来自出口。
那些判的是"这份副本怎么写"（多一段、换个说法、章节换序都是合法改动，全会红），而且同一句事实
在包内那一份副本上又被判了一遍。现在那三份文档只用三件事实判，且只判一处：
tests/test_84b_packaged_api_doc.py（被打包这一趟渲染出来、进了包内清单、清单里的摘要等于盘上字节）。
重新立的条件：有人发现渲染器不再被那三件事实覆盖到（例如渲染器悄悄少一节而字节仍与出口一致），
或者文档开始从打包器之外的地方进包。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_common as common   # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t84-api-json")


class TheCatalogIsTheOnlyLanguageListTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.catalog = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))

    def fake_catalog(self, name, body):
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def test_the_language_set_is_exactly_what_the_catalog_declares(self):
        self.assertTrue(os.path.isfile(self.catalog), "the language catalog is not there: %s" % self.catalog)
        languages = common.catalog_languages()
        self.assertEqual(languages, common.package_languages(),
                         "the language list the packer uses is not the one the catalog declares itself")
        self.assertGreaterEqual(len(languages), 2,
                                "only one language was read: that catalog carries every language (the user picks their own "
                                "region): %r" % (languages,))

    def test_every_data_row_of_the_real_catalog_has_the_three_declared_fields(self):
        with open(self.catalog, encoding="utf-8") as handle:
            rows = handle.read().split("\n")
        data = [(number, row) for number, row in enumerate(rows, 1)
                if row.strip() and not row.startswith("#")]
        self.assertGreaterEqual(len(data), 4, "only %d data rows were read: this criterion is scanning an empty file" % len(data))
        for number, row in data:
            self.assertEqual(len(row.split("\t")), 3,
                             "line %d is not three TAB separated fields: %r" % (number, row[:60]))

    def test_a_comment_line_is_not_mistaken_for_a_language(self):
        with open(self.catalog, encoding="utf-8") as handle:
            body = handle.read()
        noisy = "# 这一行是注释，不是一种语言\n" + body + "\n# 收尾也是一行注释\n"
        path = self.fake_catalog("with-comment.tsv", noisy)
        self.assertEqual(common.catalog_languages(path), common.catalog_languages(),
                         "after adding comment lines the language set that is read changed: the comments were taken for languages")
        real = set(common.catalog_languages())
        self.assertNotIn("这一行是注释", real, "a comment line was read as a language")

    def test_a_row_that_is_not_three_fields_is_red_and_names_the_line(self):
        path = self.fake_catalog("short-row.tsv", "action.quit\ten\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        joined = str(caught.exception)
        self.assertIn("line 1", joined, joined)
        self.assertIn("2 TAB separated fields", joined, joined)

    def test_a_row_with_an_empty_language_is_red(self):
        path = self.fake_catalog("empty-lang.tsv", "action.quit\t\tQuit\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        self.assertIn("line 1", str(caught.exception))

    def test_the_text_column_is_not_mistaken_for_a_language(self):
        real = set(common.catalog_languages())
        texts = set()
        with open(self.catalog, encoding="utf-8") as handle:
            for row in handle.read().split("\n"):
                if row.strip() and not row.startswith("#"):
                    texts.add(row.split("\t")[2])
        self.assertFalse(real & texts,
                         "the language set collides with the interface-text set: the wrong column was read (%r)" % sorted(real & texts)[:3])

    def test_a_missing_catalog_is_red_and_names_the_path(self):
        missing = os.path.join(TMP, "no-such-catalog.tsv")
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(missing)
        joined = str(caught.exception)
        self.assertIn(missing, joined, "when it goes red it has to name which one is missing: %s" % joined)
        self.assertIn(common.I18N_CATALOG_REL, joined,
                      "when it goes red it also has to say where in the repository that catalog lives: %s" % joined)

    def test_there_is_no_second_language_list_left_in_tools(self):
        self.assertFalse(hasattr(common, "PRODUCT_UI_LANGUAGE"),
                         "portable_common still keeps the fallback to a single interface language: the catalog is the only source")
        hits = []
        for name in sorted(os.listdir(TOOLS)):
            if name.endswith(".py"):
                with open(os.path.join(TOOLS, name), encoding="utf-8", errors="replace") as handle:
                    if "PRODUCT_UI_LANGUAGE" in handle.read():
                        hits.append(name)
        self.assertEqual(hits, [], "there are still files reading that fallback constant: %s" % hits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
