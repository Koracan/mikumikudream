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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pmm_bytes  # noqa: E402
import pmm_import_support as support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t124-pmm-row")
DATA = os.path.join(TMP, "data")
PLUGIN = os.path.join(ROOT, "plugins", "mmd_pmm")
CATALOG = os.path.join(PLUGIN, "catalog.tsv")
ROW = "mmdm_plugin_row_mmd_pmm_import_pmm"
LABEL = "plugin.mmd_pmm.import"

DRIVER = r'''
import json
import os

import mmdm
import mmdm_dialogs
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


def name_at(index):
    expression = QQmlExpression(
        frame, menu, "m.itemAt(%d).action ? m.itemAt(%d).action.objectName : m.itemAt(%d).objectName"
        % (index, index, index))
    value, failed = expression.evaluate()
    return "" if failed or value is None else str(value)


reading = {
    "order": [name_at(index) for index in range(menu.property("count"))],
    "texts": {},
    "ask": [],
}
row = scene.findChild(QObject, ROW)
reading["found"] = row is not None
if row is None:
    print("[ROW] " + json.dumps(reading, sort_keys=True))
    raise SystemExit(0)

reading["texts"]["start"] = row.property("text")
mmdm.invoke_operator("set_language", language="en")
reading["texts"]["en"] = row.property("text")
mmdm.invoke_operator("set_language", language="zh")
reading["texts"]["zh"] = row.property("text")
mmdm.invoke_operator("set_language", language="en")
reading["texts"]["back"] = row.property("text")

original = mmdm_dialogs.open_path


def answered(caption, kind, patterns):
    reading["ask"].append([caption, kind, patterns])
    return PMM


mmdm_dialogs.open_path = answered
reading["status_before"] = backend.property("statusText")
row.click()
reading["status_after"] = backend.property("statusText")
mmdm_dialogs.open_path = original
state = mmdm.invoke_operator("state")["data"]
reading["state"] = {key: state[key] for key in ("instances", "dirty", "project_path", "physics", "frame",
                                               "max_key_frame")}
print("[ROW] " + json.dumps(reading, sort_keys=True, ensure_ascii=False))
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


def _copy_scripts(destination):
    scripts = os.path.join(os.path.dirname(os.path.abspath(gui_environment().exe)), "python_scripts")
    shutil.copytree(scripts, os.path.join(destination, "python_scripts"))
    exe_dir = os.path.dirname(os.path.abspath(gui_environment().exe))
    if os.path.isdir(os.path.join(exe_dir, "i18n")):
        shutil.copytree(os.path.join(exe_dir, "i18n"), os.path.join(destination, "i18n"))


def the_window():
    if "port" in _CACHE:
        return _CACHE
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA)
    _copy_scripts(DATA)
    shutil.copytree(PLUGIN, os.path.join(DATA, "plugins", "mmd_pmm"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    pmm = _the_project()
    port = Port(env={"MMDM_DATA_DIR": DATA}, label="pmm-row")
    try:
        source = (DRIVER.replace("__PMM__", repr(pmm)).replace("__ROW__", repr(ROW))
                  .replace("__LABEL__", repr(LABEL)))
        answer = run_code(port.port, source)
        reading = None
        for line in port.lines:
            if line.startswith("[ROW] "):
                reading = json.loads(line[len("[ROW] "):])
        _CACHE.update({"port": port, "reading": reading, "answer": answer, "pmm": pmm,
                       "lines": list(port.lines)})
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
