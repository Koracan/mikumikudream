#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run fetch_pyside6 -- the fetch entry skips loudly with rc=0 on a platform with no wheel record
import contextlib
import importlib.util
import io
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
MISE_TASKS = os.path.join(ROOT, "mise-tasks")
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.runtime import pyside6_wheels  # noqa: E402

FETCH = os.path.join(MISE_TASKS, "fetch_pyside6.py")


def load_fetch_entry():
    spec = importlib.util.spec_from_file_location("mmdm_fetch_pyside6_entry", FETCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
