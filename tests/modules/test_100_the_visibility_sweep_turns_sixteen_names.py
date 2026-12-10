#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 它要窗口程序自己的那一份 --api-json，包内文档正是从那一份渲染的。
"""可见性一次翻完：一批转 visible、一批转 internal，其余一个字不动。"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t100-visibility-sweep")
MMDM = product_exe.cli()
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")

#: 表里报 visible 的这些条。
TURNED_VISIBLE = ("beat_viewport", "properties", "playback", "timeline",
                  "discard_candidate_pose", "keymap", "dump_bones")
#: 窗口自己拿着、不再进表的这几个名字。
NO_LONGER_IN_THE_TABLE = ("refresh_widgets", "window_key", "window_pointer", "console")
#: 表里报 internal 的这些条。
TURNED_INTERNAL = ("select_bone", "select_model", "switch_physics", "model_usage", "appearance",
                   "pixel_of", "edit_pose", "edit_camera", "edit_morph")
#: 这几条各自的答复字段，按表读到的那一份钉住。
DECLARED = {
    "select_bone": ["row", "kind", "mode", "bone", "bone_index", "morph", "model", "bones", "bone_count",
                    "main_bone", "main_bone_name", "morphs", "morph_count", "main_morph", "controller", "camera",
                    "keys", "written"],
    "select_model": ["model", "bones", "bone_count", "main_bone", "main_bone_name", "morphs", "morph_count",
                     "main_morph", "controller", "camera", "keys", "written", "no_op"],
    "switch_physics": ["on", "profile", "substeps", "written", "no_op"],
    "model_usage": ["model_usage_rows", "columns", "runtime_builds", "sampler_builds", "skins",
                    "world_matrix_updates", "after_physics_world_matrix_updates", "notes"],
    "appearance": ["frame", "edit_identity", "view_key", "pose_sha256", "physics_advanced"],
    "dump_bones": ["outputs", "frame", "bones", "path"],
}
MARK = "[T4100] "

CALLS = """
import json
import os

import mmdm

MODEL = %r
WHERE = %r


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "keys": sorted((answer.get("data") or {}).keys()), "error": ""}
    except BaseException as exc:
        return {"ok": False, "keys": [], "error": str(exc)[:300]}


mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=MODEL)
mmdm.invoke_operator("select_row", row="model:0")
out = {}
out["select_bone"] = call("select_bone", index=0)
out["select_model"] = call("select_model")
out["switch_physics"] = call("switch_physics", on=True)
out["model_usage"] = call("model_usage")
out["appearance"] = call("appearance")
out["dump_bones"] = call("dump_bones", output=os.path.join(WHERE, "bones.json"))
print(%r + json.dumps(out, sort_keys=True))
""" % (MODEL, TMP, MARK)

_ARM = {}


def payload_of_the_window():
    environment = gui_environment()
    environ = dict(os.environ)
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    done = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=environ)
    return json.loads(done.stdout)


def the_calls_arm():
    if "run" in _ARM:
        return _ARM["run"]
    os.makedirs(TMP, exist_ok=True)
    with PortOnAHostWithNoWindow(label="t4100-calls") as port:
        answer = run_code(port.port, CALLS)
        if answer.get("status") != "ok":
            raise AssertionError("the calls arm did not run: %s" % json.dumps(answer)[-1200:])
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the calls arm printed no reading line: %s" % json.dumps(answer)[-1200:])
    _ARM["run"] = block
    return block


class TheVisibilitySweepTurnsSixteenNames(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = payload_of_the_window()
        cls.visibility = {one["name"]: one["visible"] for one in cls.payload["operators"]}

    def test_the_visible_ones_are_visible_and_the_internal_ones_are_not(self):
        for name in TURNED_VISIBLE:
            self.assertIn(name, self.visibility)
            self.assertTrue(self.visibility[name], name)
        for name in TURNED_INTERNAL:
            self.assertIn(name, self.visibility)
            self.assertFalse(self.visibility[name], name)

    def test_the_window_facilities_are_no_longer_in_the_table(self):
        self.assertEqual([name for name in NO_LONGER_IN_THE_TABLE if name in self.visibility], [],
                         "these names are still operators, so a script would reach them through the table again")

    def test_the_seven_still_answer_the_cells_the_table_declares(self):
        calls = the_calls_arm()
        for name, declared in DECLARED.items():
            arm = calls[name]
            self.assertTrue(arm["ok"], "%s stopped answering: %r" % (name, arm["error"]))
            self.assertEqual([one for one in arm["keys"] if one not in declared], [],
                             "%s answered a cell the table does not declare" % name)
            self.assertTrue(arm["keys"], "%s answered no cell at all" % name)

    def test_the_package_document_holds_the_visible_ones_and_none_of_the_internal(self):
        from tools.package_docs import api_doc
        from tools.package_docs import api_doc_internal
        visible = api_doc.api_doc_text(self.payload)
        internal = api_doc_internal.api_doc_internal_text(self.payload)
        self.assertEqual(api_doc.api_doc_problems(self.payload, visible), [])
        self.assertEqual(api_doc_internal.api_doc_internal_problems(self.payload, internal), [])
        for name in TURNED_VISIBLE:
            self.assertIn("### " + name + "\n", visible, "%s has no section of its own" % name)
        for name in TURNED_INTERNAL:
            self.assertNotIn("### " + name + "\n", visible, "%s is still in the package document" % name)
            self.assertIn("### " + name + "\n", internal, "%s is not in the internal document" % name)

    def test_the_package_document_promises_nothing_about_its_own_internal_half(self):
        from tools.package_docs import api_doc
        visible = api_doc.api_doc_text(self.payload)
        self.assertNotIn("acceptance instrument", visible)
        quote = chr(96)
        for name in TURNED_INTERNAL:
            self.assertNotIn(quote + name + quote, visible,
                             "%s is cited where only visible names belong" % name)


if __name__ == "__main__":
    unittest.main()
