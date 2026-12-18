#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
import operator_call_support  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t90-covered-names")

GONE = ("content_digest", "motion_set_camera_key", "camera_gizmo", "viewport_picture_shot", "time_display", "play",
        "view_mouse", "gizmo_mouse", "refresh_widgets", "window_key", "window_pointer", "console",
        #   The window's own calls: they answer on its Qt face now, and the table has no window in it.
        "window", "widgets", "window_focus", "capability_table", "screenshot", "structure_view",
        "structure_display", "structure_key", "structure_menu", "time_view", "time_gesture", "viewport_ledger",
        "divider", "set_language", "help_about", "help_usage", "keymap")
NEVER = "a_name_no_build_ever_had"

PROBE = operator_call_support.prelude() + """import json
import sys

report = {}
for name in json.loads(sys.argv[1]):
    answer = call(name)
    report[name] = {"raised": answer.get("raised") or ""}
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

    def test_a_gone_name_is_indistinguishable_from_a_name_that_never_existed(self):
        never = self.report[NEVER]
        self.assertEqual(never["raised"], "AttributeError",
                         "a name that never existed was not refused as an attribute: %r" % (never,))
        for name in GONE:
            self.assertEqual(self.report[name], never, "%s answers like a name this build still has" % name)


if __name__ == "__main__":
    unittest.main()
