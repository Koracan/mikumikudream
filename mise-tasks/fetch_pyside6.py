#!/usr/bin/env python
#MISE description="取回钉死的 PySide6-Essentials 与 shiboken6 wheel（版本 = Qt 的 pin，abi3，sha256 记下）并装进嵌入 CPython 前缀"
"""取回并安装钉死的 PySide6：装什么在 tools/pyside6_wheels.py，接受什么在 tools/verify_pyside6.py。

两份 wheel 解进 $MMDM_PYTHON_ROOT 的 site-packages，装完当场过校验器；版本与 Qt 的 pin 不一致就红。
离线机器预先把 wheel 放进 $MMDM_PYSIDE6_WHEEL_DIR（缺省就是 <repo>/.local/pyside6，寻址同其他 .local 资源），任务只校验与解包。
本平台没有 wheel 记录时打印 [SKIP] 并退 0：不带绑定是那个平台上的正常状态，不是安装失败。

退出码：0 绿 / 1 pinned CPython 不在或不符 / 3 前缀不对 /
        4 记录里的版本不是 pin / 8 下载失败 / 9 字节不符 / 10 建不了目录 / 11 解不开 / 12 装完没过校验。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402
import pyside6_wheels  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "pyside6_wheels.py")

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_MISSING = 5
EXIT_INFO = 7


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main():
    _found, why = pyside6_wheels.records()
    if why:
        print("[SKIP] " + why)
        return EXIT_OK
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_MISSING,
                                     exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    if not os.path.isfile(TOOL):
        fail('the wheel tool is missing: "%s"' % TOOL)
        return EXIT_MISSING
    if subprocess.run([python, TOOL, "--print-info"]).returncode != EXIT_OK:
        fail("could not print the wheel record")
        return EXIT_INFO
    rc = subprocess.run([python, TOOL, "--fetch", "--root", os.environ.get("MMDM_PYTHON_ROOT", "")]).returncode
    if rc != EXIT_OK:
        fail("the pinned PySide6 wheels were NOT installed (rc=%d); the [FAIL] lines above name the wheel, the "
             "bytes that were found and the ones that are recorded" % rc)
        return rc
    print("[OK] PySide6 and shiboken6 are pinned to the Qt pin and installed in the embedded CPython prefix")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
