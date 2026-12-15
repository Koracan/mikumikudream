#!/usr/bin/env python
#MISE description="Fetch pinned pip wheel"
"""Fetch and verify the pinned pip wheel into the shared .local/pip cache.

Exit codes: 0 ok, 1 pinned CPython missing or wrong series, 5 tool missing,
7 info failed, 8 fetch or verification failed.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.runtime import pinned_python  # noqa: E402
from tools.runtime import pip_wheels  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "runtime", "pip_wheels.py")

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_MISSING = 5
EXIT_INFO = 7
EXIT_FAILED = 8


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main():
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_MISSING,
                                     exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    if not os.path.isfile(TOOL):
        fail('the pip wheel tool is missing: "%s"' % TOOL)
        return EXIT_MISSING
    if subprocess.run([python, TOOL, "--print-info"]).returncode != EXIT_OK:
        fail("could not print the pip wheel record")
        return EXIT_INFO
    rc = subprocess.run([python, TOOL, "--fetch"]).returncode
    if rc != EXIT_OK:
        fail("the pinned pip wheel is NOT cached or verified (rc=%d)" % rc)
        return EXIT_FAILED
    print("[OK] pip %s is pinned and verified" % pip_wheels.PIN)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
