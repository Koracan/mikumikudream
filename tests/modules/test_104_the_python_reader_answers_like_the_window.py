#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Python reader answers one key the way the window's reader does: fall back, merge a plugin, follow a switch."""
import contextlib
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools"), os.path.join(ROOT, "src", "python_scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

#   The module imported here lives in the source tree, so this process leaves no __pycache__ beside it.
sys.dont_write_bytecode = True
from mmdm import i18n  # noqa: E402

TMP = tmp_root.tmp_dir("t104-the-python-reader")
MAIN = os.path.join(TMP, "catalog.tsv")
PLUGIN = os.path.join(TMP, "plugin.tsv")

LANGUAGE_ENV = "MMDM_UI_LANG"
CATALOG_ENV = "MMDM_I18N_CATALOG"

#: Read under zh: three fields, an en-only key, an unusable line (two fields) and a key that is nowhere.
MAIN_ROWS = (
    "# the catalog this case reads\n"
    "probe.both\ten\tMain\n"
    "probe.both\tzh\t\u4e3b\u76ee\u5f55\n"
    "probe.english_only\ten\tMain only\n"
    "probe.two_fields\ten\n"
)

#: A plugin catalog: its own key and a row that names a key the main catalog already carries.
PLUGIN_ROWS = (
    "# a plugin catalog, appended behind the main one\n"
    "plugin.greeting\ten\tPlugin greeting\n"
    "plugin.greeting\tzh\t\u63d2\u4ef6\u95ee\u5019\n"
    "probe.both\ten\tPlugin main\n"
    "probe.both\tzh\t\u63d2\u4ef6\u8986\u76d6\n"
)

READY = []


def catalogs_are_written_and_the_plugin_is_appended():
    if READY:
        return
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    with open(MAIN, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(MAIN_ROWS)
    with open(PLUGIN, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(PLUGIN_ROWS)
    i18n._add_catalog(PLUGIN)
    READY.append(True)


@contextlib.contextmanager
def a_reader(language, catalog=MAIN):
    saved = {name: os.environ.get(name) for name in (CATALOG_ENV, LANGUAGE_ENV)}
    os.environ[CATALOG_ENV] = catalog
    os.environ[LANGUAGE_ENV] = language
    try:
        yield i18n
    finally:
        for name, value in saved.items():
            if value is None:
                del os.environ[name]
            else:
                os.environ[name] = value


class ThePythonReaderTest(unittest.TestCase):

    def test_a_key_the_language_lacks_falls_back_to_english_and_then_to_itself(self):
        catalogs_are_written_and_the_plugin_is_appended()
        with a_reader("zh") as reader:
            self.assertEqual(reader.tr("probe.both"), "\u4e3b\u76ee\u5f55")
            self.assertEqual(reader.tr("probe.english_only"), "Main only",
                             "a key the current language does not carry did not fall back to English")
            self.assertEqual(reader.tr("probe.two_fields"), "probe.two_fields",
                             "a line that is not three fields was taken, where the window's reader skips it")
            self.assertEqual(reader.tr("probe.nowhere"), "probe.nowhere",
                             "a key no catalog carries did not come back as itself")

    def test_a_plugin_catalog_lands_behind_the_main_one(self):
        catalogs_are_written_and_the_plugin_is_appended()
        with a_reader("zh") as reader:
            self.assertEqual(reader.tr("plugin.greeting"), "\u63d2\u4ef6\u95ee\u5019",
                             "a plugin key did not resolve although the plugin catalog was appended")
            self.assertEqual(reader.tr("probe.both"), "\u4e3b\u76ee\u5f55",
                             "a plugin row won over the main catalog's row for the same key")

    def test_a_switch_reaches_the_next_read(self):
        catalogs_are_written_and_the_plugin_is_appended()
        with a_reader("zh") as reader:
            before = reader.tr("probe.both")
            os.environ[LANGUAGE_ENV] = "en"
            after = reader.tr("probe.both")
        self.assertEqual((before, after), ("\u4e3b\u76ee\u5f55", "Main"),
                         "the language a read answers in did not follow the environment")


if __name__ == "__main__":
    unittest.main(verbosity=2)
