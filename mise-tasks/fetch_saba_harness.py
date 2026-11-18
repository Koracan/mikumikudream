#!/usr/bin/env python
#MISE description="取回 + 部署 + 重建 + 校验 saba oracle harness（5 条 saba 交叉验证用例的独立 oracle）"
"""重建 saba oracle harness：那套 harness 的源码与构建配方进版本库（tools/saba_harness/），
这里按 pin 取回上游 saba、部署配方、重建，并逐项校验（pin / 产物 / 「部署 == 配方」）。

pin（唯一一份）在 tools/verify_saba_harness.py 的 SABA_URL / SABA_REV；部署位置沿用 vendor 根解析
（唯一实现 tools/vendor_refs.py）。构建配方不再随部署分发：mise run saba_harness-build 就是它。

退出码：0 绿 / 1 pinned CPython 不在或 pin 不符 / 5 校验器不在 / 2 取回+部署+构建+校验没过。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402
import verify_saba_harness  # noqa: E402 —— pin、部署、构建与校验都只住在那里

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
    except Exception as exc:  # noqa: BLE001 —— 校验器自己抛的那一族就是这一条入口的失败
        fail("saba harness fetch/build/verify failed: %s；pin was NOT waived" % exc)
        return EXIT_FETCH
    print("[OK] saba oracle harness 已就位并通过校验")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

