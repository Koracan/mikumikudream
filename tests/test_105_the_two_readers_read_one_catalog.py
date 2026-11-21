#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 只判一件事：同一份 catalog 下，C++ 与 Python 两份读取器对同一个 key 给出同一句文本，且切换语言后下一次请求用新语言。
"""The two readers answer the same key with the same text, and a switch is what the next request speaks.

The window's own reader is asked through the answers the window already publishes: every menu row's label
(capability_table) and the menu titles (set_language). The Python reader is imported beside it, in the same process,
so one request compares both against the one catalog the window resolved.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port  # noqa: E402

TMP = tmp_root.tmp_dir("t105-the-two-readers")
MARK = "[T105] "
SAMPLED_KEYS = ("action.quit", "dialog.quit.title", "dialog.edit-start-frame.title")

PRELUDE = """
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

MARK = %r
SAMPLED = %r
MENU_KEYS = ["menu.file", "menu.edit", "menu.view", "menu.help"]


def say(**cells):
    print(MARK + json.dumps(cells))


def the_listing_and_the_scene():
    \"\"\"The rows the window publishes, and the words the scene's own Actions carry right now.\"\"\"
    listing = dict((row["name"], row["label"]) for row in mmdm.invoke_operator("capability_table")["data"]["menu"]
                   if row["name"].startswith("mmdm_action_"))
    scene = {}
    root = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
    for item in root.findChildren(QObject):
        name = item.objectName()
        if name.startswith("mmdm_action_"):
            scene[name] = item.property("text")
    return listing, scene


def disagreements():
    trouble = []
    listing, scene = the_listing_and_the_scene()
    for name in sorted(scene):
        if listing.get(name) != scene[name]:
            trouble.append({"name": name, "listing": listing.get(name), "scene": scene[name]})
    for name in sorted(listing):
        key = "action." + name[len("mmdm_action_"):]
        if mmdm_i18n.tr(key) != listing[name]:
            trouble.append({"key": key, "python": mmdm_i18n.tr(key), "cpp": listing[name]})
    return len(listing), len(scene), trouble
""" % (MARK, SAMPLED_KEYS)

SWITCH = """
own = mmdm.invoke_operator("set_language", language=%r)["data"]
os.reload_environ()
sampled, from_the_scene, trouble = disagreements()
titles = own["menus"].split(",")
for key, title in zip(MENU_KEYS, titles):
    if mmdm_i18n.tr(key) != title:
        trouble.append({"key": key, "python": mmdm_i18n.tr(key), "cpp": title})
say(language=own["language"], env=os.environ.get("MMDM_UI_LANG", ""), menus=titles, sampled=sampled,
    from_the_scene=from_the_scene, trouble=trouble,
    texts={key: mmdm_i18n.tr(key) for key in SAMPLED})
"""

READ_AGAIN = """
os.reload_environ()
say(env=os.environ.get("MMDM_UI_LANG", ""), texts={key: mmdm_i18n.tr(key) for key in SAMPLED})
"""


class TheTwoReadersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = {}
        with Port(label="t105-the-two-readers", argv=["--port", "0"]) as port:
            for language in ("zh", "en"):
                cls.readings[language] = reading_of(port, SWITCH % language, language)
                cls.readings[language + "-next"] = reading_of(port, READ_AGAIN, language + "-next")

    def test_a_switch_moves_the_environment_cell_the_python_reader_reads(self):
        for language in ("zh", "en"):
            switched = self.readings[language]
            self.assertEqual(switched["language"], language,
                             "set_language answered %r for %r" % (switched["language"], language))
            self.assertEqual(switched["env"], language,
                             "the switch did not reach MMDM_UI_LANG: it carries %r" % switched["env"])
            self.assertEqual(self.readings[language + "-next"]["env"], language,
                             "the next request saw MMDM_UI_LANG as %r"
                             % self.readings[language + "-next"]["env"])
            self.assertEqual(self.readings[language + "-next"]["texts"], switched["texts"],
                             "the next request answered other text than the switch did")

    def test_the_two_readers_answer_the_same_text(self):
        for language in ("zh", "en"):
            switched = self.readings[language]
            self.assertGreaterEqual(switched["sampled"], 30,
                                    "only %d key(s) were sampled in %s" % (switched["sampled"], language))
            self.assertGreaterEqual(switched["from_the_scene"], 7,
                                    "the scene answered only %r of its own rows, so the listing cannot be compared"
                                    " with it" % (switched["from_the_scene"],))
            self.assertEqual(switched["trouble"], [],
                             "the two readers disagree in %s: %s" % (language, json.dumps(switched["trouble"],
                                                                                          ensure_ascii=False)))
            for key, text in switched["texts"].items():
                self.assertNotEqual(text, key, "%s came back as itself in %s: no catalog was read" % (key, language))
        print("%s sampled %d key(s) per language (%d of them the scene's own rows); zh %r / en %r"
              % (MARK, self.readings["zh"]["sampled"], self.readings["zh"]["from_the_scene"],
                 self.readings["zh"]["texts"], self.readings["en"]["texts"]))

    def test_one_language_is_not_the_other(self):
        self.assertNotEqual(self.readings["zh"]["texts"], self.readings["en"]["texts"],
                            "both languages answered the same text, so this sample cannot tell them apart")


def reading_of(port, code, label):
    answer = port.ask_json({"type": "run_script", "code": PRELUDE + code})
    if answer.get("status") != "ok":
        raise AssertionError("%s: the request did not run: %s" % (label, json.dumps(answer)[-1200:]))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s: no reading line: %s" % (label, json.dumps(answer)[-1200:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
