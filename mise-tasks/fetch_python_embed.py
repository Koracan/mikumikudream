#!/usr/bin/env python
#MISE description="取回并校验钉住的官方 embeddable CPython（版本 + sha256 来自 python.org 的发布页）"
"""取回并校验钉住的 embeddable CPython；设了 $MMDM_PYTHON_EMBED_ZIP 就只校验那一份（离线机器）。

退出码：0 绿 / 1 pinned CPython 不在 / 5 校验器或工具不在 / 6 pin 不符 / 7 打不出 pin /
        8 下载或校验没过 / 10 建不了落点 / 11 拷不过去。
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import local_root  # noqa: E402
import pinned_python  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "python_embed.py")
ENV_ZIP = "MMDM_PYTHON_EMBED_ZIP"
ENV_EMBED_DIR = "MMDM_EMBED_DIR"

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_MISSING = 5
EXIT_PIN = 6
EXIT_INFO = 7
EXIT_FAILED = 8
EXIT_MKDIR = 10
EXIT_COPY = 11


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
        dest = os.path.abspath(os.environ.get(ENV_EMBED_DIR) or local_root.default_path(("embed",), repo=ROOT))
        try:
            os.makedirs(dest, exist_ok=True)
        except OSError:
            fail("cannot create %s" % dest)
            return EXIT_MKDIR
        try:
            shutil.copyfile(local, os.path.join(dest, os.path.basename(local)))
        except OSError as exc:
            fail("cannot copy the verified archive into %s: %s" % (dest, exc))
            return EXIT_COPY
        print("[OK] verified and placed into %s" % dest)
        return EXIT_OK

    print("[INFO] download + verify into .local\\embed")
    if subprocess.run([python, TOOL, "--fetch"]).returncode != EXIT_OK:
        fail("the embeddable CPython package is NOT pinned/verified; nothing usable was placed")
        return EXIT_FAILED
    print("[OK] embeddable CPython is pinned and verified")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

