#!/usr/bin/env python
#MISE description="一台新机器上的自动那一步：接上提交钩子，装好 mise 钉的工具，再取回 Qt、vendor 参考源、embeddable CPython、saba harness 与钉死的 PySide6"
"""按顺序跑完可自动安装的那几步；每一步的判据与退出码留在它自己的脚本里，这里只排队与转发。

不能自动装的不在射程内：mise 本体、Windows 的 Visual Studio、Linux 的 build-essential / ICU / Qt 运行库
要人先装（说明在 docs/readme/setup.md）。重跑是安全的：各步自己判「已经在了」。

提交钩子是仓库自带的那一份（pre-commit 管格式化与注释卫生）：接不上只打警告，它不是依赖。

--plan 只打印要跑什么，什么都不跑。

退出码：0 绿 / 1 pinned CPython 不在或 pin 不符 / 2 mise 的工具 / 3 vendor 参考源 /
        4 embeddable CPython / 5 saba harness / 6 Qt / 7 PySide6。
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_TOOLS = 2
EXIT_VENDOR = 3
EXIT_EMBED = 4
EXIT_SABA = 5
EXIT_QT = 6
EXIT_PYSIDE6 = 7

#: 仓库自带的钩子；没有它，提交前的格式化与注释卫生都得人自己记得跑。
HOOKS_PATH = "scripts/githooks"

#: 顺序即执行顺序：编译器缺席时先在便宜的那几步里点名，不让 Qt 的十几分钟白跑。
STEPS = (
    {"label": "the toolchain tools mise.toml pins", "mise": ["install"], "exit": EXIT_TOOLS},
    {"label": "the vendor reference sources (nanoem, bullet-2.76, Vulkan-Headers)", "script": "fetch_vendor_refs.py",
     "exit": EXIT_VENDOR},
    {"label": "the embeddable CPython archive", "script": "fetch_python_embed.py", "exit": EXIT_EMBED},
    {"label": "the saba oracle harness", "script": "fetch_saba_harness.py", "exit": EXIT_SABA},
    {"label": "the pinned PySide6 wheels", "script": "fetch_pyside6.py", "exit": EXIT_PYSIDE6},
    {"label": "Qt", "script": "fetch_qt.py", "exit": EXIT_QT},
)


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def command(step, python, mise):
    if "mise" in step:
        return [mise] + step["mise"]
    return [python, os.path.join(HERE, step["script"])]


def render(argv):
    return " ".join('"%s"' % part if " " in part else part for part in argv)


def wire_hooks(git, plan):
    """把提交钩子接到仓库自带的那一份；接不上只说一声，退回靠人记得跑 lint。"""
    argv = [git, "config", "core.hooksPath", HOOKS_PATH]
    print("[INFO] (0/%d) the commit hook" % len(STEPS))
    print("[INFO]        %s" % render(argv))
    if plan:
        return
    try:
        rc = subprocess.run(argv, cwd=ROOT).returncode
    except OSError as exc:
        print("[WARN] git could not be started, so the commit hook stays unwired: %s" % exc,
              file=sys.stderr)
        return
    if rc != 0:
        print("[WARN] the commit hook could not be wired (rc=%d): this clone keeps its own"
              " core.hooksPath, and the steps below do not depend on it" % rc, file=sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    plan = "--plan" in argv
    if argv and not plan:
        fail("usage: setup.py [--plan]")
        return EXIT_PYTHON

    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_PYTHON,
                                     exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        fail("the pinned CPython is not usable; it comes from mise (mise install), so this machine is"
             " not set up far enough to start")
        return rc
    mise = shutil.which("mise") or "mise"
    git = shutil.which("git") or "git"

    print("[INFO] platform: %s; %d steps, the last one (Qt) is the long one: about 200 MB and a"
          " quarter of an hour on a fast link" % ("windows" if os.name == "nt" else "linux",
                                                 len(STEPS)))
    print("[INFO] not this task's business (install them by hand first): mise itself, Visual Studio"
          " or build-essential, and on Linux the ICU and Qt runtime packages")

    wire_hooks(git, plan)

    for index, step in enumerate(STEPS, start=1):
        argv_for_step = command(step, python, mise)
        print("[INFO] (%d/%d) %s" % (index, len(STEPS), step["label"]))
        print("[INFO]        %s" % render(argv_for_step))
        if plan:
            continue
        rc = subprocess.run(argv_for_step, cwd=ROOT).returncode
        if rc != EXIT_OK:
            fail("%s failed (rc=%d); the pin was NOT waived and the later steps were not run"
                 % (step["label"], rc))
            if "script" in step and step["script"] == "fetch_qt.py":
                fail("a Qt install that is already on disk and verified is skipped;"
                     " set MMDM_QT_FORCE=1 to reinstall it")
            return step["exit"]

    if plan:
        print("[INFO] --plan: nothing was run")
        return EXIT_OK
    print("[OK] every automatically installable dependency is in place; build with: mise run build")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
