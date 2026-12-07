#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run setup -- the plan prints the PySide6 step before Qt (Qt last) and the fetch entry skips loudly with no wheel record
import contextlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
MISE_TASKS = os.path.join(ROOT, "mise-tasks")
TOOLS = os.path.join(ROOT, "tools")
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.runtime import pyside6_wheels  # noqa: E402

SETUP = os.path.join(MISE_TASKS, "setup.py")
FETCH = os.path.join(MISE_TASKS, "fetch_pyside6.py")
STEP_LINE = re.compile(r"^\[INFO\] \(([1-9]\d*)/(\d+)\) (.*)$")
COMMAND_LINE = re.compile(r"^\[INFO\]        (.*)$")


def load_fetch_entry():
    spec = importlib.util.spec_from_file_location("mmdm_fetch_pyside6_entry", FETCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def plan_steps():
    proc = subprocess.run([sys.executable, SETUP, "--plan"], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = proc.stdout.decode("utf-8", "replace")
    steps = []
    for line in out.splitlines():
        found = STEP_LINE.match(line)
        if found:
            steps.append({"index": int(found.group(1)), "count": int(found.group(2)),
                          "label": found.group(3), "command": None})
            continue
        command = COMMAND_LINE.match(line)
        if command and steps:
            steps[-1]["command"] = command.group(1)
    return proc.returncode, steps, out


class ThePlanSetsTheBindingsBeforeQtTest(unittest.TestCase):
    def test_the_pyside6_step_sits_before_qt_and_qt_stays_last(self):
        rc, steps, out = plan_steps()
        self.assertEqual(rc, 0, out)
        self.assertTrue(steps, "the plan printed no numbered step:\n" + out)
        self.assertEqual([step["index"] for step in steps], list(range(1, len(steps) + 1)), out)
        for step in steps:
            self.assertEqual(step["count"], len(steps),
                             "the plan counts %d steps but prints %d:\n%s" % (step["count"], len(steps), out))

        def position_of(script):
            hits = [position for position, step in enumerate(steps)
                    if step["command"] and script in step["command"]]
            self.assertEqual(len(hits), 1,
                             "the plan names %d %s steps, not one:\n%s" % (len(hits), script, out))
            return hits[0]

        pyside6 = position_of("fetch_pyside6.py")
        qt = position_of("fetch_qt.py")
        self.assertLess(pyside6, qt, "the PySide6 step has to run before Qt:\n" + out)
        self.assertEqual(qt, len(steps) - 1, "Qt has to stay the last step:\n" + out)


class NoWheelRecordIsALoudSkipTest(unittest.TestCase):
    def test_the_fetch_entry_skips_with_rc_zero_without_a_record(self):
        entry = load_fetch_entry()
        saved = pyside6_wheels.PLATFORM
        captured = io.StringIO()
        try:
            pyside6_wheels.PLATFORM = ""
            with contextlib.redirect_stdout(captured):
                rc = entry.main()
        finally:
            pyside6_wheels.PLATFORM = saved
        out = captured.getvalue()
        self.assertEqual(rc, 0, "a platform without a wheel record has to be green:\n" + out)
        skips = [line for line in out.splitlines() if line.startswith("[SKIP] ")]
        self.assertEqual(len(skips), 1, "expected exactly one [SKIP] line with its reason:\n" + out)
        self.assertNotIn("[FAIL]", out, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
