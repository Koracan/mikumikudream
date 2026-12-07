#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it opens a native modal dialog on the window program and judges the request the control port serves beside it.
"""A dialog standing on the window belongs to the person in front of it, not to the port: a request that arrives while
a native modal is up is taken and answered, and the queue never waits for the dialog to close."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code  # noqa: E402

# 两次请求是两个新模块，盒子只能借 builtins 活过第一个
BOX = "mmdm_the_box_a_request_was_served_beside"
MARK = "[BESIDE] "


def _reading(answer):
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("the answer carried no %r reading: %r" % (MARK.strip(), answer))


# 盒子用 show() 立起来：exec() 要有人答完才返回，无头平台上就只剩计时器能关它，而判据不读时钟。
def _raise_the_box():
    return "\n".join([
        "import builtins, json",
        "from PySide6.QtWidgets import QApplication, QMessageBox",
        "box = QMessageBox()",
        "box.setText('the port must keep serving beside this box')",
        "box.setModal(True)",
        "box.show()",
        "builtins.__dict__[%r] = box" % BOX,
        "active = QApplication.instance().activeModalWidget()",
        "reading = {'box_is_up': active is not None and active.isVisible() and box.isVisible()}",
        "print(%r + json.dumps(reading))" % MARK,
    ])


def _answer_beside_the_box():
    return "\n".join([
        "import builtins, json",
        "from PySide6.QtWidgets import QApplication",
        "box = builtins.__dict__[%r]" % BOX,
        "active = QApplication.instance().activeModalWidget()",
        "reading = {'box_was_up': active is not None and active.isVisible() and box.isVisible()}",
        "box.close()",
        "reading['box_is_up'] = box.isVisible()",
        "print(%r + json.dumps(reading))" % MARK,
    ])


class ThePortServesBesideADialogTest(unittest.TestCase):

    def test_a_request_that_arrives_while_a_native_modal_is_up_runs_and_answers(self):
        port = Port(label="t138-beside-a-dialog")
        try:
            raised = run_code(port.port, _raise_the_box())
            self.assertEqual(raised.get("status"), "ok", raised)
            self.assertTrue(_reading(raised)["box_is_up"],
                            "this arm needs a native modal standing on the window, and none was: %r" % raised)
            answered = run_code(port.port, _answer_beside_the_box())
            self.assertEqual(answered.get("status"), "ok", answered)
            second = _reading(answered)
            self.assertTrue(second["box_was_up"],
                            "the request was served only after the dialog was gone: the port is still waiting on the"
                            " window's own state: %r" % answered)
            self.assertFalse(second["box_is_up"], "the request did not close the box it was served beside: %r" % answered)
        finally:
            port.close()


if __name__ == "__main__":
    unittest.main()
