#!/usr/bin/env python
#MISE description="取回 + 部署 + 重建 + 校验 saba oracle harness（5 条 saba 交叉验证用例的独立 oracle）"
"""按 pin 取回上游 saba、部署配方、重建 harness，并逐项校验（pin / 产物 / 部署与配方一致）。

退出码：0 绿 / 1 pinned CPython 不在或 pin 不符 / 2 取回、部署、构建或校验没过 / 5 校验器不在。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402
import verify_saba_harness  # noqa: E402

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_FETCH = 2
EXIT_MISSING = 5


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main():
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_MISSING,
                                    exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    print("[INFO] fetch + deploy + build + verify: saba harness")
    try:
        verify_saba_harness.fetch()
    except Exception as exc:  # noqa: BLE001
        fail("saba harness fetch/build/verify failed: %s；pin was NOT waived" % exc)
        return EXIT_FETCH
    print("[OK] saba oracle harness 已就位并通过校验")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

