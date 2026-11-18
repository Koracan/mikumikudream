#!/usr/bin/env python
#MISE description="重建 saba oracle harness（部署副本 -> saba_dump.exe，tests 认的就是那个位置）"
"""单独重建 harness：recipe 与取回分开，便于改了 tools/saba_harness/** 之后只重编一次。

构建配方住在 tools/verify_saba_harness.py 的 build()（mise run fetch_saba_harness 走的是同一个函数）
——不许在任务脚本里再写一份 cmake 命令行。

退出码：0 绿 / 1 pinned CPython 不在或 pin 不符 / 5 校验器不在 / 2 构建或部署没就绪。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402
import verify_saba_harness  # noqa: E402 —— 构建配方只住在那里

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_BUILD = 2
EXIT_MISSING = 5


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main():
    _python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_MISSING,
                                     exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    try:
        verify_saba_harness.build()
    except Exception as exc:  # noqa: BLE001 —— 配方那一族异常就是这一条入口的失败
        fail("saba harness build failed: %s；pin was NOT waived" % exc)
        return EXIT_BUILD
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

