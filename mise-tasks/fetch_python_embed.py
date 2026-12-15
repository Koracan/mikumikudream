#!/usr/bin/env python
#MISE description="Fetch embeddable CPython"
"""取回并校验钉住的 embeddable CPython；设了 $MMDM_PYTHON_EMBED_ZIP 就只校验那一份（离线机器）。
已有且校验通过的归档直接复用，不联网；显式 ZIP 只校验、不复制。

退出码：0 绿 / 1 pinned CPython 不在 / 5 校验器或工具不在 / 6 pin 不符 / 7 打不出 pin /
        8 下载或校验没过。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.runtime import pinned_python  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "runtime", "python_embed.py")
ENV_ZIP = "MMDM_PYTHON_EMBED_ZIP"

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_MISSING = 5
EXIT_PIN = 6
EXIT_INFO = 7
EXIT_FAILED = 8


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main():
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_MISSING,
                                    exit_pin=EXIT_PIN)
    if rc != EXIT_OK:
        return rc
    if not os.path.isfile(TOOL):
        fail('the embeddable-package tool is missing: "%s"' % TOOL)
        return EXIT_MISSING

    print("[INFO] embeddable package: version and sha256 source")
    if subprocess.run([python, TOOL, "--print-info"]).returncode != EXIT_OK:
        fail("could not print the embeddable package pin")
        return EXIT_INFO

    local = os.environ.get(ENV_ZIP, "")
    if local:
        print("[INFO] verify the archive given by %s: %s" % (ENV_ZIP, local))
        if subprocess.run([python, TOOL, "--archive", local]).returncode != EXIT_OK:
            fail("the embeddable CPython package is NOT pinned/verified; nothing usable was placed")
            return EXIT_FAILED
        print("[OK] verified; the archive is used in place")
        return EXIT_OK

    print("[INFO] reuse or download + verify into .local/embed")
    if subprocess.run([python, TOOL, "--fetch"]).returncode != EXIT_OK:
        fail("the embeddable CPython package is NOT pinned/verified; nothing usable was placed")
        return EXIT_FAILED
    print("[OK] embeddable CPython is pinned and verified")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
