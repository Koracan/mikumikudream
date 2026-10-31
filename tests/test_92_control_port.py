#!/usr/bin/env python3
"""The port instrument every module shares, and the one criterion that is not the wire's shape.

This module hands out Port (start a window at --port 0, read its [PORT] line, exchange one frame) and
re-exports the constants a module needs to drive it. It is imported by the criteria of the whole tree,
so what it holds here is the instrument, not a judgement about the wire: the wire's own criteria are
tests/test_381_the_wire_runs_one_request.py (the shape of the two requests and their answer) and
tests/test_383_the_kill_reaches_a_stuck_host.py (kill). What is left here is the environment every
window of this layer is started with: a criterion of its own, because a window that inherits the
caller's locale judges a different window than the one that was asked for.
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    NOTICE_IDS,                # noqa: F401  (re-exported: the packaged README carries these ids)
    PROTOCOL,                  # noqa: F401  (re-exported)
    PUBLISHED_FILE,            # noqa: F401  (re-exported)
    WINDOW_ENVIRONMENT,
    Port,                      # noqa: F401  (re-exported: 39 modules start a window through it)
    exchange,                  # noqa: F401  (re-exported)
    fold,                      # noqa: F401
    run_cli,                   # noqa: F401
    set_problems,              # noqa: F401  (re-exported)
    setUpModule,               # noqa: F401
    sha256_file,               # noqa: F401
    window_environment,
)

# 同一棵树：一行 LANG=en_US.UTF-8 把 1280x800 绿与 1345x800 红互换，所以窗口几何是判据的前提

TEXT_AND_GEOMETRY_NAMES = ("MMDM_UI_LANG", "LANG", "LC_ALL", "MMDM_UI_LANG_CLICKS", "QT_QPA_PLATFORM")

STATED_CELLS = ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM")

CALLER_SHELLS = (
    ("an English shell", {"MMDM_UI_LANG": "en", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8",
                          "MMDM_UI_LANG_CLICKS": "3", "QT_QPA_PLATFORM": "windows"}),
    ("a Chinese shell", {"MMDM_UI_LANG": "zh", "LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8",
                         "MMDM_UI_LANG_CLICKS": "0", "QT_QPA_PLATFORM": "offscreen"}),
)


def environment_cells(environment, names=TEXT_AND_GEOMETRY_NAMES):
    return {name: environment.get(name) for name in names}


def stated_environment_problems(environment, names=STATED_CELLS):
    problems = []
    cells = environment_cells(environment)
    for name in names:
        value = environment.get(name)
        if value is None or str(value) == "":
            problems.append("%s is not stated in the environment this window is started with (absent means"
                            " the product falls back to this machine's own locale, which is the inheritance"
                            " this criterion is about): %s" % (name, json.dumps(cells, sort_keys=True)))
    return problems


def inherited_environment_problems(environments, names=TEXT_AND_GEOMETRY_NAMES):
    problems = []
    readings = [(label, environment_cells(environment, names)) for label, environment in environments]
    for name in names:
        seen = {}
        for label, cells in readings:
            seen.setdefault(json.dumps(cells[name], sort_keys=True), []).append(label)
        if len(seen) > 1:
            problems.append("%s follows the caller's shell: %s" % (
                name, " vs ".join("%s (%s)" % (cell, ", ".join(labels)) for cell, labels in seen.items())))
    return problems


class TheWindowsEnvironmentIsWrittenDownTest(unittest.TestCase):

    def test_the_two_shells_and_this_one_hand_the_window_one_and_the_same_environment(self):
        handed = [(label, window_environment(caller)) for label, caller in CALLER_SHELLS]
        handed.append(("this shell", window_environment()))
        print("[T92] the environment this layer hands the window, read once per shell: %s"
              % " | ".join("%s -> %s" % (label, json.dumps(environment_cells(environment), sort_keys=True))
                           for label, environment in handed))
        problems = inherited_environment_problems(handed)
        for _label, environment in handed:
            problems += stated_environment_problems(environment)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
