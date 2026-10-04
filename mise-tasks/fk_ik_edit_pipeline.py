#!/usr/bin/env python
#MISE description="票 11 的可跑样例：convert / retarget / bake / export —— 走 CLI 与 Python API 两头"
"""把示例脚本接到 CLI 的 -b --python 那一头（同一份产物，不是另一条实现）。用法见
docs/build/fk-ik-edit-pipeline.md，参数原样转给它，例如

    mise run fk_ik_edit_pipeline -- --out-dir build/fk-ik-edit-pipeline --model assets/fixtures/single-leg-ik.pmx

退出码就是**步号**：1..4 是第 N 步失败，5 是这里没找到 build/mmdm.exe，2 是 argparse 拒了参数。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "tools", "fk_ik_edit_pipeline.py")

EXIT_NO_EXE = 5


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main(argv):
    exe = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(exe):
        fail("build/mmdm.exe is missing; run mise run build first")
        return EXIT_NO_EXE
    rc = subprocess.run([exe, "-b", "--python", SCRIPT, "--", *argv]).returncode
    if rc != 0:
        fail("fk_ik_edit_pipeline: the example exited %d, and 1..4 is the step that failed" % rc)
        return rc
    print("[OK] fk_ik_edit_pipeline")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

