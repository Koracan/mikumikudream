#!/usr/bin/env python
#MISE description="GUI 窗口截图（只供人眼，不是验收）：离屏默认，产物默认 build/screenshots/mmdm_gui.png"
"""为什么它不是验收（见 src/gui/screenshot.h 与 docs/build/qt-gui.md 第 12 节）：像素字节跟着 Qt 版本 /
字体 / DPI / 平台插件走，golden PNG 的比对会跨机器假红，而一个会假红的检查只会教人忽略红。
验收那条路是 --smoke-test。

一份实现、两个平台 —— 没有分叉：exe 自己从 QT_QPA_PLATFORM 挑插件（空 = offscreen）
  * 默认离屏：可复现，无人值守友好（Qt 把控件树渲染进 pixmap，没有合成器/遮挡/缩放的噪声）；
  * 真窗口：调用前设 QT_QPA_PLATFORM=windows；有桌面会话的机器上会闪一下。抓图代码路径完全相同。

产物：MMDM_SCREENSHOT_OUT（默认 <repo>/build/screenshots/mmdm_gui.png）。build/ 被 gitignore 是故意的：
不许把 PNG 丢进仓库根。

退出码：0 绿 / 1 mmdm_gui.exe 不在 / 2 建不了输出目录 / 3 Qt 不在（候选全部列出）/
        4 设了 MMDM_QT_ROOT 而那里没有 bin/ / 别的 = exe 自己的码，原样透出（1 = 截图失败，2 = 参数错）。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import dsh_root  # noqa: E402 —— .dsh 寻址的唯一实现
import verify_qt  # noqa: E402 —— 钉死的版本 / 目录名与候选顺序都在那里

ENV_GUI_EXE = "MMDM_GUI_EXE"
ENV_OUT = "MMDM_SCREENSHOT_OUT"
ENV_QT_ROOT = "MMDM_QT_ROOT"

EXIT_OK = 0
EXIT_NO_EXE = 1
EXIT_NO_DIR = 2
EXIT_NO_QT = 3
EXIT_QT_BROKEN = 4


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def qt_root():
    """>= Qt 根；找不到时按各自的码退出。显式给的根是权威，错了要响亮（不许悄悄换一份）。"""
    explicit = os.environ.get(ENV_QT_ROOT, "")
    if explicit:
        if not os.path.isfile(os.path.join(explicit, "bin", "Qt6Core.dll")):
            fail('%s is set but "%s" has no bin/Qt6Core.dll' % (ENV_QT_ROOT, explicit))
            fail("an explicitly given path that is wrong must be loud, never a silent fallback")
            return None, EXIT_QT_BROKEN
        return explicit, EXIT_OK
    for _label, path in verify_qt.qt_candidates(ROOT):
        if os.path.isfile(os.path.join(path, "bin", "Qt6Core.dll")):
            return path, EXIT_OK
    fail("Qt %s / win64_%s not found. Candidates tried, in this order:"
         % (verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME))
    fail("  1) $%s -- not set here" % ENV_QT_ROOT)
    fail("  %s" % dsh_root.render(verify_qt.qt_candidates(ROOT)))
    fail("  fetch it with: mise run fetch_qt, then point %s at that prefix" % ENV_QT_ROOT)
    return None, EXIT_NO_QT


def main(argv):
    root, rc = qt_root()
    if root is None:
        return rc
    os.environ["PATH"] = os.path.join(root, "bin") + os.pathsep + os.environ.get("PATH", "")
    platform = os.environ.get("QT_QPA_PLATFORM", "offscreen")
    # 离屏插件自己没有字体库（Qt 6.11 不带字体），不给提示每个 label 都画成豆腐块 —— 本机实测过：
    # 102 色 / 4 KiB 带方块，282 色 / 27 KiB 带真字形。只对离屏补，windows 插件用真字体库。
    if platform.lower() == "offscreen" and not os.environ.get("QT_QPA_FONTDIR"):
        system_fonts = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")
        if os.path.isdir(system_fonts):
            os.environ["QT_QPA_FONTDIR"] = system_fonts

    exe = os.environ.get(ENV_GUI_EXE, "") or os.path.join(ROOT, "build", "mmdm_gui.exe")
    if not os.path.isfile(exe):
        fail("mmdm_gui.exe not found: %s" % exe)
        fail("  build it with: mise run build -- %s must point at a verified Qt" % ENV_QT_ROOT)
        fail("  or set %s to the exe you want to screenshot" % ENV_GUI_EXE)
        return EXIT_NO_EXE

    out = os.path.abspath(os.environ.get(ENV_OUT) or
                          os.path.join(ROOT, "build", "screenshots", "mmdm_gui.png"))
    out_dir = os.path.dirname(out)
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        pass
    if not os.path.isdir(out_dir):
        fail("cannot create the output directory: %s" % out_dir)
        return EXIT_NO_DIR

    print('[INFO] mmdm_gui --screenshot "%s" %s   platform=%s'
          % (out, " ".join(argv), platform))
    if os.environ.get("QT_QPA_FONTDIR"):
        print("[INFO] QT_QPA_FONTDIR=%s" % os.environ["QT_QPA_FONTDIR"])
    rc = subprocess.run([exe, "--screenshot", out, *argv]).returncode
    if rc != 0:
        fail("mmdm_gui --screenshot exited with rc=%d -- the [FAIL] lines above name the kind" % rc)
        return rc
    print("[OK] %s" % out)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

