#!/usr/bin/env python
#MISE description="取回三份 vendor 参考源（nanoem / bullet-2.76 / alembic+imath），取回时逐份核 pin"
"""参考源不进版本库（.dsh 被 gitignore），而一次清理把它们删掉过，于是三个校验脚本变成永远红的死脚本。

落点由 tools/vendor_refs.py 解析（唯一实现）：
    $MMDM_VENDOR_DIR  >  <本仓>/.dsh/vendor  >  祖先们的 <p>/.dsh/vendor

pin 住在各自的 tools/verify_*_vendor.py（nanoem 的 commit 要在 clone 里、bullet 的 tarball sha256 要相等、
alembic 1.8.12 与 imath v3.2.1 要解析到钉住的 commit）。**取回的时候核**，不符是硬失败。

退出码：0 绿 / 1 pinned CPython 不在或 pin 不符 / 5 校验器不在 / 2 nanoem / 3 bullet / 4 alembic+imath。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_NANOEM = 2
EXIT_BULLET = 3
EXIT_ALEMBIC = 4
EXIT_NO_CHECKER = 5

#: (取回脚本, 判词里的名字, 退出码)。顺序就是 print 的顺序。
STEPS = (
    ("verify_nanoem_vendor.py", "nanoem", EXIT_NANOEM),
    ("verify_bullet_vendor.py", "bullet-2.76", EXIT_BULLET),
    ("verify_alembic_vendor.py", "alembic + imath", EXIT_ALEMBIC),
)


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main():
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_NO_CHECKER,
                                    exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    for script, label, failure in STEPS:
        path = os.path.join(ROOT, "tools", script)
        print("[INFO] fetch + verify: %s" % label)
        code = subprocess.run([python, path, "--fetch"]).returncode
        if code != EXIT_OK:
            fail("%s reference source fetch/verify failed (rc=%d); the pin was NOT waived"
                 % (label, code))
            return failure
    print("[OK] vendor reference sources fetched and verified (all three pins checked while fetching)")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

