#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root that holds the shipped plugin and judges its row.
"""The shipped plugin's row: it sits in the File menu right below Import VMD Motion with a separator of its own, its
text is the plugin's own catalog line in the window's language, and clicking it imports the project the dialog names."""
import json
import os
import shutil
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pmm_bytes  # noqa: E402
import pmm_import_support as support  # noqa: E402
import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t124-pmm-row")
PLUGIN = os.path.join(ROOT, "plugins", "mmd_pmm")
CATALOG = os.path.join(PLUGIN, "catalog.tsv")
ROW = "mmdm_plugin_row_mmd_pmm_import_pmm"
LABEL = "plugin.mmd_pmm.import"

DRIVER = face_prelude() + operator_call_support.prelude() + r'''
import json
import os

import mmdm
from mmdm import window
from mmdm import window
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlContext, QQmlEngine, QQmlExpression
from PySide6.QtQuick import QQuickWindow

PMM = __PMM__
ROW = __ROW__
LABEL = __LABEL__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
menu = scene.findChild(QObject, "mmdm_menu_file")
frame = QQmlContext(QQmlEngine.contextForObject(scene))
frame.setContextProperty("m", menu)
row = scene.findChild(QObject, ROW)


def name_at(index):
    expression = QQmlExpression(
        frame, menu, "m.itemAt(%d).action ? m.itemAt(%d).action.objectName : m.itemAt(%d).objectName"
        % (index, index, index))
    value, failed = expression.evaluate()
    return "" if failed or value is None else str(value)


def say(**cells):
    print("[ROW] " + json.dumps(cells, sort_keys=True, ensure_ascii=False))
'''

ORDER = r'''
say(found=row is not None, order=[name_at(index) for index in range(menu.property("count"))],
    start="" if row is None else row.property("text"))
'''

SPEAK = r'''
face.data("set_language", language=__LANGUAGE__)
'''

SAY_TEXT = r'''
say(text=row.property("text"))
'''

CLICK = r'''
asked = []


def answered(caption, filters):
    asked.append([caption, filters])
    return PMM


original = window.open_path
window.open_path = answered
status_before = backend.property("statusText")
row.click()
status_after = backend.property("statusText")
failed_after = [one["text"] for one in window.toasts() if one["kind"] == "failure"]
window.open_path = original
state = call("state")["data"]
say(ask=asked, status_before=status_before, status_after=status_after, failed_after=failed_after,
    state={key: state[key] for key in ("instances", "dirty", "project_path", "physics", "frame",
                                       "max_key_frame")})
'''

_CACHE = {}


def catalog_lines():
    lines = {}
    with open(CATALOG, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            key, language, text = line.rstrip("\n").split("\t")
            lines.setdefault(key, {})[language] = text
    return lines


def _the_project():
    first = pmm_bytes.Model(support.PENDULUM, name="first", bone_names=["全ての親"])
    second = pmm_bytes.Model(os.path.join(ROOT, "assets", "fixtures", "two-material-faces.pmx"), name="second",
                             bone_names=["全ての親"])
    project = pmm_bytes.Project()
    project.model(first)
    project.model(second)
    return support.pmm_file("row-two-models.pmm", project)


def _ask(port, source):
    answer = run_code(port.port, source)
    if answer.get("status") != "ok":
        raise AssertionError("the driver did not run: %s" % json.dumps(answer)[-1400:])
    blocks = [json.loads(line[len("[ROW] "):]) for line in (answer.get("stdout") or "").splitlines()
              if line.startswith("[ROW] ")]
    if not blocks:
        raise AssertionError("the driver printed no reading: %s" % json.dumps(answer)[-1400:])
    return blocks[-1]


def _run(port, source):
    answer = run_code(port.port, source)
    if answer.get("status") != "ok":
        raise AssertionError("the driver did not run: %s" % json.dumps(answer)[-1400:])


def the_window():
    if "port" in _CACHE:
        return _CACHE
    data = support.data_root_beside("t124-data")
    pmm = _the_project()
    port = Port(env={"MMDM_DATA_DIR": data}, label="pmm-row")
    try:
        source = (DRIVER.replace("__PMM__", repr(pmm)).replace("__ROW__", repr(ROW))
                  .replace("__LABEL__", repr(LABEL)))
        opening = _ask(port, source + ORDER)
        reading = {"found": opening["found"], "order": opening["order"],
                   "texts": {"start": opening["start"]}}
        for label, language in (("en", "en"), ("zh", "zh"), ("back", "en")):
            _run(port, source + SPEAK.replace("__LANGUAGE__", repr(language)))
            reading["texts"][label] = _ask(port, source + SAY_TEXT)["text"]
        reading.update(_ask(port, source + CLICK))
        _CACHE.update({"port": port, "reading": reading, "pmm": pmm, "lines": list(port.lines)})
    except BaseException:
        port.close()
        raise
    return _CACHE


def row_problems(cache):
    problems = []
    reading = cache["reading"]
    if reading is None:
        return ["the driver printed no reading: %s" % (support.fold("\n".join(cache["lines"])),)]
    if not reading["found"]:
        return ["the window carries no row named %r (it has %r)" % (ROW, reading["order"])]
    order = reading["order"]
    index = order.index(ROW)
    if index < 2 or order[index - 2] != "mmdm_action_import_vmd":
        problems.append("the row does not sit two items below mmdm_action_import_vmd: %r" % (order,))
    if index < 1 or order[index - 1] != "":
        problems.append("there is no separator of the plugin's own between Import VMD Motion and the row: %r"
                        % (order,))
    catalog = catalog_lines()
    if LABEL not in catalog:
        problems.append("the plugin's catalog carries no %r line" % (LABEL,))
    else:
        if reading["texts"]["start"] not in (catalog[LABEL].get("en"), catalog[LABEL].get("zh")):
            problems.append("the row starts as %r, which is neither of the plugin's own lines"
                            % (reading["texts"]["start"],))
        if reading["texts"]["en"] != catalog[LABEL].get("en"):
            problems.append("the row reads %r in English while its catalog says %r"
                            % (reading["texts"]["en"], catalog[LABEL].get("en")))
        if reading["texts"]["zh"] != catalog[LABEL].get("zh"):
            problems.append("the row reads %r in Chinese while its catalog says %r"
                            % (reading["texts"]["zh"], catalog[LABEL].get("zh")))
        if reading["texts"]["back"] != catalog[LABEL].get("en"):
            problems.append("the row does not go back to its English line: %r" % (reading["texts"]["back"],))
    if not reading["ask"]:
        problems.append("clicking the row asked nobody for a project file")
    elif reading["ask"][0][0] != "plugin.mmd_pmm.open.caption":
        problems.append("the row asked with %r, not the plugin's own caption key" % (reading["ask"][0][0],))
    state = reading["state"]
    if state["instances"] != 2:
        problems.append("the project holds two models and the clicked row landed %d" % (state["instances"],))
    if state["project_path"]:
        problems.append("the row left the project path %r" % (state["project_path"],))
    if not state["dirty"]:
        problems.append("the row left the session clean")
    if reading["failed_after"]:
        problems.append("a failure row says the row failed: %r" % (reading["failed_after"],))
    if "failed" in (reading["status_after"] or ""):
        problems.append("the status line says the row failed: %r" % (reading["status_after"],))
    return problems


class TheShippedRowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cache = the_window()

    @classmethod
    def tearDownClass(cls):
        port = cls.cache.get("port")
        if port is not None:
            port.close()

    def test_the_row_is_a_plugin_row_below_import_vmd(self):
        problems = row_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.cache["reading"]
        print("[PMM] order: %r" % (reading["order"][:6],))
        print("[PMM] texts: %r" % (reading["texts"],))

    def test_the_clicked_row_imports_the_chosen_project(self):
        problems = row_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] state: %r" % (self.cache["reading"]["state"],))
        print("[PMM] asked: %r" % (self.cache["reading"]["ask"],))


if __name__ == "__main__":
    unittest.main(verbosity=2)
