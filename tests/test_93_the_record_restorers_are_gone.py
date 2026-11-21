#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两条"恢复历史记录"的算子消失：删一个键走删除门，退回上一次由 undo 负责。"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t93-record-restorers")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"
GONE = ("motion_restore_record", "motion_restore_morph_record")
NEVER = "a_name_no_build_ever_had"
MARK = "REPORT "

SET_KEY = 'mmdm.invoke_operator("motion_set_morph_key", morph=%r, frame=20, weight=0.5)' % MORPH
BUILD = """
mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=%r)
mmdm.invoke_operator("row_model")
""" % MODEL


def script(body):
    return "import json\nimport mmdm\n" + body + '\nprint("' + MARK + '" + json.dumps(report, sort_keys=True))\n'


def identity_line(tag):
    return 'report[%r] = mmdm.invoke_operator("state")["data"]["edit_identity"]\n' % tag


class TheRecordRestorersAreGone(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.table = json.loads(subprocess.run([MMDM, "--api-json"], capture_output=True, text=True,
                                             encoding="utf-8", errors="replace").stdout)
        cls.arm = {}
        with PortOnAHostWithNoWindow(label="t93-morph-delete-history") as port:
            cls.arm["before_any"] = cls.ask(port, "report = {}\n" + BUILD + identity_line("base"))
            cls.arm["with_the_key"] = cls.ask(port, "report = {}\n" + SET_KEY + "\n" + identity_line("key"))
            cls.arm["deleted"] = cls.ask(port, 'report = {}\nmmdm.invoke_operator("select_key", row="morph:0", '
                                               'frame=20)\nreport["rows"] = mmdm.invoke_operator("delete_key")'
                                               '["data"]["rows"]\n' + identity_line("after"))
            cls.arm["undone"] = cls.ask(port, 'report = {}\nreport["answer"] = mmdm.invoke_operator("undo")["data"]'
                                              '\n' + identity_line("after"))
            cls.arm["redone"] = cls.ask(port, 'report = {}\nreport["answer"] = mmdm.invoke_operator("redo")["data"]'
                                              '\n' + identity_line("after"))
        with PortOnAHostWithNoWindow(label="t93-two-paths") as port:
            cls.arm["paths"] = cls.ask(port, "report = {}\n" + BUILD + SET_KEY +
                                       '\nmmdm.invoke_operator("select_key", row="morph:0", frame=20)\n' +
                                       "mmdm.invoke_operator(%r)\n" % "delete_key" +
                                       identity_line("by_selection") + BUILD + SET_KEY +
                                       "\nmmdm.invoke_operator(\"motion_delete_morph_key\", morph=%r, frame=20)\n" % MORPH +
                                       identity_line("by_door"))
        with PortOnAHostWithNoWindow(label="t93-gone-names") as port:
            cls.arm["gone"] = cls.ask(port, "report = {}\n" + BUILD + """
for name in json.loads(%r):
    try:
        mmdm.invoke_operator(name, bone="bone", morph=%r, frame=20, weight=0.5)
        report[name] = {"raised": "", "exit_code": None}
    except BaseException as exc:
        report[name] = {"raised": type(exc).__name__, "exit_code": getattr(exc, "exit_code", None)}
""" % (json.dumps(list(GONE) + [NEVER]), MORPH))

    @classmethod
    def ask(cls, port, body):
        answer = run_code(port.port, script(body))
        if answer.get("status") != "ok":
            raise AssertionError("a request did not run: %s" % json.dumps(answer)[-1200:])
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                return json.loads(line[len(MARK):])
        raise AssertionError("a request printed no report: %s" % json.dumps(answer)[-1200:])

    def test_the_two_names_are_not_in_the_table(self):
        names = [one["name"] for one in self.table["operators"]]
        self.assertEqual([name for name in GONE if name in names], [])

    def test_calling_one_is_like_calling_a_name_that_never_existed(self):
        gone = self.arm["gone"]
        self.assertNotEqual(gone[NEVER]["raised"], "", "the probe did not raise for a name that never existed")
        for name in GONE:
            self.assertEqual(gone[name]["raised"], gone[NEVER]["raised"], name)
            self.assertEqual(gone[name]["exit_code"], gone[NEVER]["exit_code"], name)
            self.assertNotEqual(gone[name]["exit_code"], 0, "a deleted name was answered with a green exit code")

    def test_deleting_a_morph_key_is_one_step_and_undo_brings_it_back(self):
        before = self.arm["before_any"]["base"]
        with_key = self.arm["with_the_key"]["key"]
        self.assertNotEqual(before, with_key, "the key did not move the value")
        self.assertEqual([row["kind"] for row in self.arm["deleted"]["rows"]], ["morph"])
        self.assertEqual(self.arm["deleted"]["after"], before,
                         "deleting the key left a value the door does not leave")
        self.assertEqual(self.arm["undone"]["after"], with_key,
                         "undo did not land on the value the deletion took away")
        self.assertEqual(self.arm["redone"]["after"], before, "redo did not take the key away again")

    def test_undo_and_redo_still_answer_the_same_cells(self):
        expected = ["action", "label", "landed_identity", "undo_depth", "undo_cursor", "landed"]
        for name in ("undo", "redo"):
            found = [one for one in self.table["operators"] if one["name"] == name]
            self.assertEqual(len(found), 1, name)
            self.assertEqual([field["name"] for field in found[0]["data"]["fields"]], expected, name)
        self.assertEqual(self.arm["undone"]["answer"]["landed_identity"], self.arm["undone"]["after"],
                         "undo's answer names another value than the one it landed")
        self.assertEqual(self.arm["redone"]["answer"]["landed_identity"], self.arm["redone"]["after"],
                         "redo's answer names another value than the one it landed")

    def test_delete_key_and_the_door_land_the_same_value(self):
        paths = self.arm["paths"]
        self.assertTrue(paths["by_selection"], "the selection arm landed no value")
        self.assertEqual(paths["by_selection"], paths["by_door"],
                         "delete_key and motion_delete_morph_key left different values behind")


if __name__ == "__main__":
    unittest.main()
