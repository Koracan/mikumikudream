#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on an empty session and judges the first step of its history.
"""The document a window is born with is a cell of its history: the first scope that writes lands a step above it, so
undo comes back to that document and redo to what the scope wrote, in one step each."""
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
from control_port_support import Port, run_code  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t132-first-scope")
MARK = "[FIRST] "


def _data_root():
    data = os.path.join(TMP, "data")
    shutil.rmtree(data, ignore_errors=True)
    os.makedirs(data)
    scripts = os.path.join(os.path.dirname(os.path.abspath(gui_environment().exe)), "python_scripts")
    shutil.copytree(scripts, os.path.join(data, "python_scripts"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    return data


def _script(body):
    return ("import json\nimport mmdm\n"
            "from PySide6.QtGui import QGuiApplication\n"
            "from PySide6.QtQml import QQmlEngine\n"
            "from PySide6.QtQuick import QQuickWindow\n"
            "scene = [w for w in QGuiApplication.topLevelWindows() if isinstance(w, QQuickWindow)][0]\n"
            "def physics():\n"
            "    return mmdm.invoke_operator('state')['data']['physics']\n"
            + body + "\nprint(%r + json.dumps(reading, sort_keys=True))\n" % MARK)


class FirstScopeTest(unittest.TestCase):

    def test_the_document_a_window_is_born_with_is_the_cell_undo_lands_on(self):
        port = Port(env={"MMDM_DATA_DIR": _data_root()}, label="first-scope")
        try:
            born = run_code(port.port, _script("reading = {'born': physics()}"))
            wrote = run_code(port.port, _script(
                "mmdm.invoke_operator('switch_physics', on=False)\n"
                "reading = {'wrote': physics()}"))
            back = run_code(port.port, _script(
                "reading = {'undo': mmdm.invoke_operator('undo')['data']}\n"
                "reading['after_undo'] = physics()\n"
                "reading['redo'] = mmdm.invoke_operator('redo')['data']\n"
                "reading['after_redo'] = physics()"))
            readings = []
            for line in port.lines:
                if line.startswith(MARK):
                    readings.append(json.loads(line[len(MARK):]))
            self.assertEqual([r.get("status") for r in (born, wrote, back)], ["ok", "ok", "ok"], port.lines[-20:])
            self.assertEqual(len(readings), 3, port.lines[-20:])
            first, second, third = readings
            self.assertTrue(first["born"])
            self.assertFalse(second["wrote"])
            self.assertEqual(third["undo"]["action"], "undo")
            self.assertTrue(third["after_undo"])
            self.assertEqual(third["redo"]["action"], "redo")
            self.assertFalse(third["after_redo"])
        finally:
            port.close()


if __name__ == "__main__":
    unittest.main()
