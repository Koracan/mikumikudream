#!/usr/bin/env python
#MISE description="Fetch vendor reference(nanoem / bullet-2.76 / Vulkan-Headers)"
"""取回三份 vendor 参考源，取回时逐份核 pin，不符是硬失败。

退出码：0 绿 / 1 pinned CPython 不在或 pin 不符 / 2 nanoem / 3 bullet / 4 Vulkan-Headers / 5 校验器不在。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.runtime import pinned_python  # noqa: E402

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_NANOEM = 2
EXIT_BULLET = 3
EXIT_VULKAN = 4
EXIT_NO_CHECKER = 5

#: (取回脚本, 判词里的名字, 退出码)；顺序就是 print 的顺序。
STEPS = (
    ("vendor/verify_nanoem_vendor.py", "nanoem", EXIT_NANOEM),
    ("vendor/verify_bullet_vendor.py", "bullet-2.76", EXIT_BULLET),
    ("vendor/verify_vulkan_headers_vendor.py", "Vulkan-Headers", EXIT_VULKAN),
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
    print("[OK] vendor reference sources fetched and verified (every pin checked while fetching)")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
