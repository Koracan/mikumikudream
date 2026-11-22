#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root whose plugins carry their own catalogs, and judges the
# rows those plugins add in it.
"""A plugin's rows read its own catalog: the text follows the language the window speaks, a language without an entry
falls back to English, a label the app catalog also carries is rewritten by the shared reader and not by the window's
own pass, and a plugin whose catalog cannot be read keeps its rows on their labels."""
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t121-plugin-words")
DATA = os.path.join(TMP, "data")
MARK = "[T121] "

EN_ROW = "Plugin Row"
ZH_ROW = "\u63d2\u4ef6\u884c"
EN_ONLY = "English Only Row"
MISSING_LABEL = "plugin.missing.row"
GARBLED_LABEL = "plugin.garbled.row"
APP_KEY = "action.import_pmx"

WORDS_CATALOG = ("plugin.words.row\ten\t%s\n"
                 "plugin.words.row\tzh\t%s\n"
                 "plugin.words.english_only\ten\t%s\n" % (EN_ROW, ZH_ROW, EN_ONLY))

WORDS = '''import os

HERE = os.path.dirname(os.path.abspath(__file__))


def register(host):
    host.add_catalog(os.path.join(HERE, "words.tsv"))
    host.add_menu_row(menu="file", after="import_pmx", name="words", label="plugin.words.row",
                      run=lambda: None)
    host.add_menu_row(menu="file", after="import_pmx", name="english_only", label="plugin.words.english_only",
                      run=lambda: None)
'''

SHARED = '''def register(host):
    host.add_menu_row(menu="file", after="import_pmx", name="shared", label=%r, run=lambda: None)
''' % APP_KEY

MISSING = '''import os

HERE = os.path.dirname(os.path.abspath(__file__))


def register(host):
    host.add_catalog(os.path.join(HERE, "absent.tsv"))
    host.add_menu_row(menu="file", after="import_pmx", name="missing", label=%r, run=lambda: None)
''' % MISSING_LABEL

GARBLED = '''import os

HERE = os.path.dirname(os.path.abspath(__file__))


def register(host):
    host.add_catalog(os.path.join(HERE, "garbled.tsv"))
    host.add_menu_row(menu="file", after="import_pmx", name="garbled", label=%r, run=lambda: None)
''' % GARBLED_LABEL

PRELUDE = r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
import mmdm_i18n
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
ROW_LABELS = {
    "words/words": "plugin.words.row",
    "words/english_only": "plugin.words.english_only",
    "shared/shared": __APP_KEY__,
    "missing_catalog/missing": __MISSING_LABEL__,
    "garbled_catalog/garbled": __GARBLED_LABEL__,
}

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]


def row(plugin, name):
    return scene.findChild(QObject, "mmdm_plugin_row_" + plugin + "_" + name)


def texts():
    cells = {}
    for key in ROW_LABELS:
        found = row(*key.split("/"))
        cells[key] = None if found is None else found.property("text")
    return cells


def resolved():
    return {key: mmdm_i18n.tr(label) for key, label in ROW_LABELS.items()}


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))
'''

START = PRELUDE + r'''
say(phase="start", env=os.environ.get("MMDM_UI_LANG", ""), texts=texts(), resolved=resolved(),
    is_an_action={key: (None if row(*key.split("/")) is None
                        else row(*key.split("/")).inherits("QQuickAction")) for key in ROW_LABELS})
'''

SWITCH = PRELUDE + r'''
answer = mmdm.invoke_operator("set_language", language=__LANGUAGE__)
say(phase=__LANGUAGE__, language=answer["data"]["language"], texts=texts(), resolved=resolved())
'''

FALLBACK = PRELUDE + r'''
before = os.environ.get("MMDM_UI_LANG", "")
os.environ["MMDM_UI_LANG"] = "fr"
say(phase="fallback", plugin=mmdm_i18n.tr("plugin.words.row"),
    english_only=mmdm_i18n.tr("plugin.words.english_only"), app=mmdm_i18n.tr(__APP_KEY__))
os.environ["MMDM_UI_LANG"] = before
'''

READINGS = {}


def _write_plugin(root, name, source, catalog_name=None, catalog_text=None, catalog_bytes=None):
    directory = os.path.join(root, "plugins", name)
    os.makedirs(directory)
    with open(os.path.join(directory, "plugin.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    if catalog_name is not None:
        mode = "wb" if catalog_bytes is not None else "w"
        with open(os.path.join(directory, catalog_name), mode, **({"encoding": "utf-8", "newline": "\n"}
                                                                  if catalog_bytes is None else {})) as handle:
            handle.write(catalog_bytes if catalog_bytes is not None else catalog_text)
    return directory


def _prepare_data_root():
    shutil.rmtree(DATA, ignore_errors=True)
    shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(gui_environment().exe)), "python_scripts"),
                    os.path.join(DATA, "python_scripts"))
    shutil.rmtree(os.path.join(DATA, "python_scripts", "__pycache__"), ignore_errors=True)
    _write_plugin(DATA, "words", WORDS, "words.tsv", catalog_text=WORDS_CATALOG)
    _write_plugin(DATA, "shared", SHARED)
    _write_plugin(DATA, "missing_catalog", MISSING)
    _write_plugin(DATA, "garbled_catalog", GARBLED, "garbled.tsv",
                  catalog_bytes=b"\xff\xfep\x00l\x00u\x00g\x00\r\x00\n\x00")


def _source(template):
    return (template.replace("__MARK__", repr(MARK))
            .replace("__APP_KEY__", repr(APP_KEY))
            .replace("__MISSING_LABEL__", repr(MISSING_LABEL))
            .replace("__GARBLED_LABEL__", repr(GARBLED_LABEL)))


def _reading(port, source):
    answer = port.ask_json({"type": "run_script", "code": source})
    if answer.get("status") != "ok":
        raise AssertionError("a reading of the plugin window did not run: %s" % (json.dumps(answer)[-1600:],))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("a reading of the plugin window printed nothing: %s" % (json.dumps(answer)[-1600:],))


def _arm():
    if READINGS:
        return READINGS
    _prepare_data_root()
    with Port(argv=["--port", "0"], label="t121-plugin-words", env={"MMDM_DATA_DIR": DATA}) as port:
        READINGS["start"] = _reading(port, _source(START))
        READINGS["en"] = _reading(port, _source(SWITCH).replace("__LANGUAGE__", repr("en")))
        READINGS["zh"] = _reading(port, _source(SWITCH).replace("__LANGUAGE__", repr("zh")))
        READINGS["fallback"] = _reading(port, _source(FALLBACK))
        READINGS["stderr"] = "\n".join(port.lines)
    return READINGS


class PluginWordsTest(unittest.TestCase):

    def test_a_rows_text_follows_the_language_the_window_speaks(self):
        arm = _arm()
        self.assertEqual(arm["start"]["env"], "zh", "the window did not start in the language this arm asked for")
        self.assertEqual(arm["start"]["texts"]["words/words"], ZH_ROW,
                         "the plugin row did not read its own catalog at startup: %r"
                         % (arm["start"]["texts"],))
        self.assertEqual(arm["en"]["texts"]["words/words"], EN_ROW,
                         "the plugin row did not take the English text: %r" % (arm["en"]["texts"],))
        self.assertEqual(arm["zh"]["texts"]["words/words"], ZH_ROW,
                         "the plugin row did not take the Chinese text again: %r" % (arm["zh"]["texts"],))
        print("%s words %r / %r / %r" % (MARK, arm["start"]["texts"]["words/words"],
                                        arm["en"]["texts"]["words/words"],
                                        arm["zh"]["texts"]["words/words"]))

    def test_set_language_rewrites_a_plugin_row_without_a_restart(self):
        arm = _arm()
        self.assertEqual(arm["en"]["language"], "en", "set_language answered %r" % (arm["en"]["language"],))
        self.assertEqual(arm["zh"]["language"], "zh", "set_language answered %r" % (arm["zh"]["language"],))
        for phase in ("start", "en", "zh"):
            for key, text in arm[phase]["texts"].items():
                self.assertEqual(text, arm[phase]["resolved"][key],
                                 "the row %s does not show what the shared reader answers in %s: %r"
                                 % (key, phase, arm[phase]))

    def test_the_app_catalog_does_not_write_a_plugin_row(self):
        arm = _arm()
        shared = "shared/shared"
        self.assertIn(shared, arm["start"]["texts"], "the plugin row whose label the app catalog carries is missing")
        self.assertFalse(arm["start"]["is_an_action"][shared],
                         "the plugin row is an Action, which the window's translation pass rewrites")
        for phase in ("start", "en", "zh"):
            self.assertEqual(arm[phase]["texts"][shared], arm[phase]["resolved"][shared],
                             "the row labelled %r is not what the shared reader answers in %s: %r"
                             % (APP_KEY, phase, arm[phase]["texts"]))
        self.assertNotEqual(arm["start"]["texts"][shared], arm["en"]["texts"][shared],
                            "the app's own key did not move the plugin row with the language")
        print("%s shared %r -> %r" % (MARK, arm["start"]["texts"][shared], arm["en"]["texts"][shared]))

    def test_a_language_without_an_entry_falls_back_to_english(self):
        arm = _arm()
        self.assertEqual(arm["start"]["texts"]["words/english_only"], EN_ONLY,
                         "a label without a Chinese entry did not fall back to English: %r"
                         % (arm["start"]["texts"],))
        self.assertEqual(arm["en"]["texts"]["words/english_only"], EN_ONLY)
        fallback = arm["fallback"]
        self.assertEqual(fallback["plugin"], EN_ROW,
                         "an unknown language did not fall back to the plugin's English text: %r" % (fallback,))
        self.assertEqual(fallback["english_only"], EN_ONLY)
        self.assertNotEqual(fallback["app"], APP_KEY,
                            "the app's own reader did not fall back to English either: %r" % (fallback,))

    def test_a_missing_or_malformed_catalog_leaves_the_plugin_on_its_label(self):
        arm = _arm()
        self.assertEqual(arm["start"]["texts"]["missing_catalog/missing"], MISSING_LABEL,
                         "the plugin whose catalog is missing did not keep its label: %r" % (arm["start"]["texts"],))
        self.assertEqual(arm["start"]["texts"]["garbled_catalog/garbled"], GARBLED_LABEL,
                         "the plugin whose catalog is malformed did not keep its label: %r" % (arm["start"]["texts"],))
        self.assertEqual(arm["start"]["resolved"]["missing_catalog/missing"], MISSING_LABEL)
        self.assertEqual(arm["start"]["resolved"]["garbled_catalog/garbled"], GARBLED_LABEL)
        normalized = arm["stderr"].replace("\\", "/")
        self.assertIn("missing_catalog", normalized, "stderr does not name the plugin whose catalog is missing")
        self.assertIn("absent.tsv", normalized, "stderr does not name the catalog that could not be read")
        self.assertIn("garbled_catalog", normalized, "stderr does not name the plugin whose catalog is malformed")
        self.assertIn("garbled.tsv", normalized, "stderr does not name the malformed catalog")
        said = [line.strip() for line in arm["stderr"].splitlines() if "was not read" in line]
        print("%s labels %r / %r; said %r" % (MARK, MISSING_LABEL, GARBLED_LABEL, said))


if __name__ == "__main__":
    unittest.main(verbosity=2)
