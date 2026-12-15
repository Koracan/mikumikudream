#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run setup -- the dry-run names the embeddable CPython, the PySide6 wheels and Qt in that order and no vendor or Saba, and the fetch entry skips loudly with no wheel record
import contextlib
import importlib.util
import io
import os
import re
import shutil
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

MISE = shutil.which("mise")
FETCH = os.path.join(MISE_TASKS, "fetch_pyside6.py")
STEP_LINE = re.compile(r"^\[([^\]]+)\] \$ (.*)$")
SETUP_STEPS = ("fetch_python_embed", "fetch_pyside6", "fetch_qt")


def load_fetch_entry():
    spec = importlib.util.spec_from_file_location("mmdm_fetch_pyside6_entry", FETCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def dry_run_steps():
    if MISE is None:
        raise unittest.SkipTest("mise is not on PATH; this repository is driven through it")
    proc = subprocess.run([MISE, "run", "--dry-run", "setup"], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = proc.stdout.decode("utf-8", "replace")
    steps = []
    for line in out.splitlines():
        found = STEP_LINE.match(line)
        if found:
            steps.append((found.group(1), found.group(2)))
    return proc.returncode, steps, out


class TheSetupTaskPrefetchesTheOfflineAssetsTest(unittest.TestCase):
    def test_the_three_fetches_run_in_order_and_no_vendor_or_saba_is_named(self):
        rc, steps, out = dry_run_steps()
        self.assertEqual(rc, 0, out)
        self.assertEqual([label for label, _ in steps], list(SETUP_STEPS), out)
        self.assertTrue(all(command for _, command in steps), out)
        lowered = out.lower()
        self.assertNotIn("vendor", lowered, out)
        self.assertNotIn("saba", lowered, out)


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
