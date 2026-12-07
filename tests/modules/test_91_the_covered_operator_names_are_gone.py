#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 它问的是窗口程序自己的算子表与它自己的 Python 入口，两次各起一次窗口。
"""被完全覆盖的算子从表里消失：同一个名字在这里与一个从不存在的名字分不开，留下的几条声明不动。"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import control_port_support  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t90-covered-names")

GONE = ("content_digest", "motion_set_camera_key", "camera_gizmo", "viewport_picture_shot", "time_display", "play",
        "view_mouse", "gizmo_mouse")
NEVER = "a_name_no_build_ever_had"

KEPT = {
    "digest": {
        "params": ["scope:text:1","frame:integer:0","start_frame:integer:0","preview:text:0"],
        "data": ["scope","value","frame"],
    },
    "camera_set_key": {
        "params": ["frame:integer:1","look_at:numbers:0","rotation:numbers:0","distance:number:0","fov:number:0","perspective:switch:0","interpolation:curves:0"],
        "data": ["frame","look_at","rotation","distance","fov","perspective","interpolation","action","no_op"],
    },
    "handles": {
        "params": ["width:integer:0","height:integer:0"],
        "data": ["selected","can_translate","can_rotate","families_drawn","translate_drawn","rotate_drawn","translate","rotate","editor_camera","view_attached","view_frame","camera_source","scene_camera_source","pivot","yaw","pitch","distance","assembly_camera_sha256","picking_camera_sha256","view_scene_camera_sha256","cameras_matched","camera_gizmo_selected","camera_gizmo_drawn","camera_gizmo_frame","camera_gizmo_ok","camera_gizmo_problem","dragging","camera_gizmo_pixel","camera_gizmo_radius","edit_digest"],
    },
    "screenshot": {
        "params": ["path:text:1"],
        "data": ["width","height","outputs"],
    },
    "time_view": {
        "params": [],
        "data": ["zoom","scroll","scroll_row","filter","rows","start","end","frame","playing","line_x","band_active","band_x","band_y","band_width","band_height","drawn","selected_key_present","selected_key_row","selected_key_frame","selected_keys","selected_keys_shown","selected_key_anchor_row","selected_key_anchor_frame"],
    },
    "step_frame": {
        "params": ["frames:integer:1"],
        "data": ["from_frame","asked_frame","clamped","frame","start_frame","max_key_frame","written","hit","substeps","world_builds","came_from_frame","walked_frames","no_op"],
    },
    "viewport_pointer": {
        "params": ["phase:text:1","x:number:1","y:number:1","button:text:0","held:switch:0","ctrl:switch:0","shift:switch:0","alt:switch:0"],
        "data": ["phase","button","pointer_x","pointer_y","pointer_events"],
    },
    "window_key": {
        "params": ["key:text:1","ctrl:switch:0","shift:switch:0","alt:switch:0"],
        "data": ["key","focus_before","focus_after","bound","lands_on","landed","accepted"],
    },
}

PROBE = """import json
import sys

import mmdm

report = {}
for name in json.loads(sys.argv[1]):
    try:
        mmdm.invoke_operator(name)
        report[name] = {"raised": "", "exit_code": None, "status": ""}
    except BaseException as exc:
        report[name] = {"raised": type(exc).__name__, "exit_code": getattr(exc, "exit_code", None),
                        "status": getattr(exc, "status", None)}
print(json.dumps(report, sort_keys=True))
"""


def run(exe, argv, env):
    return subprocess.run([exe] + argv, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


class TheCoveredNamesAreGone(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        cls.exe = environment.exe
        cls.env = control_port_support.window_environment()
        cls.env["PATH"] = environment.qt_bin + os.pathsep + cls.env.get("PATH", "")
        cls.env["MMDM_DATA_DIR"] = os.path.join(TMP, "data")
        os.makedirs(cls.env["MMDM_DATA_DIR"], exist_ok=True)
        table = run(cls.exe, ["--api-json"], cls.env)
        if table.returncode != 0:
            raise AssertionError("%s --api-json did not run (rc=%d): %s"
                                 % (cls.exe, table.returncode, (table.stderr or table.stdout)[-1200:]))
        cls.table = json.loads(table.stdout)
        probe = os.path.join(TMP, "probe.py")
        os.makedirs(TMP, exist_ok=True)
        with open(probe, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(PROBE)
        names = list(GONE) + [NEVER]
        reported = run(cls.exe, ["python", probe, "--", json.dumps(names)], cls.env)
        if reported.returncode != 0:
            raise AssertionError("the probe did not run (rc=%d): %s"
                                 % (reported.returncode, (reported.stderr or reported.stdout)[-1200:]))
        cls.report = None
        for line in (reported.stdout or "").splitlines():
            if line.startswith("{"):
                cls.report = json.loads(line)
        if cls.report is None:
            raise AssertionError("the probe printed no report: %s"
                                 % ((reported.stderr or reported.stdout)[-1200:]))

    def declared(self, name):
        found = [one for one in self.table["operators"] if one["name"] == name]
        self.assertEqual(len(found), 1, "%s is not exactly once in the table" % name)
        return found[0]

    def test_no_gone_name_is_in_the_table(self):
        present = [one["name"] for one in self.table["operators"]]
        still_there = [name for name in GONE if name in present]
        self.assertEqual(still_there, [], "these names are still in the table: %s" % still_there)

    def test_a_gone_name_is_indistinguishable_from_a_name_that_never_existed(self):
        never = self.report[NEVER]
        self.assertNotEqual(never["raised"], "", "the probe did not raise for a name that never existed")
        for name in GONE:
            self.assertEqual(self.report[name], never, "%s answers like a name this build still has" % name)

    def test_the_unknown_name_refusal_is_the_one_the_table_declares(self):
        unknown = [one for one in self.table["python_module"]["refusals"] if one["status"] == "UnknownOperator"][0]
        for name in GONE:
            self.assertEqual(self.report[name]["raised"], unknown["exception"], name)
            self.assertEqual(self.report[name]["exit_code"], unknown["exit_code"], name)

    def test_the_kept_names_are_still_there_with_their_declaration(self):
        for name, wanted in KEPT.items():
            one = self.declared(name)
            params = ["%s:%s:%d" % (param["name"], param["type"], 1 if param["required"] else 0)
                      for param in one["params"]]
            self.assertEqual(params, wanted["params"], "%s declares other parameters than it did" % name)
            data = [field["name"] for field in one["data"]["fields"]]
            self.assertEqual(data, wanted["data"], "%s declares another answer than it did" % name)


if __name__ == "__main__":
    unittest.main()
