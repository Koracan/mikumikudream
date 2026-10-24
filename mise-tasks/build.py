#!/usr/bin/env python
#MISE description="配置 + 构建开发版 -> build/mmdm.exe（vcvars64 + VS 自带的 cmake/ninja；别的平台用 PATH 上的）"
"""唯一那个构建入口：pin 校验 -> 工具链 -> GUI 开关守卫 -> configure -> build -> 产物点名。

别的入口（便携构建、测试）都 mise run build 过来，这里不做第二个构建实现。

退出码是**接口**：调用方靠它决定能不能继续，所以每一路都有自己的码，不复用。
    0 绿 / 1 工具链不在 / 2 configure 失败 / 3 build 失败 / 4 构建成功但产物不在 /
    5 pin 校验器或 GUI 守卫不在 / 6 pin 不符（点名 found vs expected vs path）/
    7 构建目录里 GUI 是开的而这次没有 Qt（拒绝静默关掉）/ 8 守卫自己失败 /
    9 MMDM_QT_AUTO 的解析器坏了（不许猜，宁可拒绝）/
    10 点了名要用编译缓存却用不上（工具不在盘上，或这一次构建不许用共享缓存）

configure 与 build 为什么是两个码：曾经 cmd 在一次链接失败后把 %ERRORLEVEL% 报成 -1，
而 if errorlevel 1 的语义是「>= 1」⇒ -1 被当成成功 ⇒ 上一枚 exe 还在盘上、脚本还打了 [OK]。
这里拿的是归一化成有符号的 returncode，并且每一步都判「产物在不在」。

 knobs（默认值全在 mise.toml 的 [env]，那里还留着为什么）：
   MMDM_VCVARS / MMDM_CMAKE / MMDM_NINJA / MMDM_PYTHON_ROOT
   MMDM_BUILD_DIR       二进制去哪（便携构建有自己那份目录）
   MMDM_PORTABLE_BUILD  ON = 便携变体（编译期 home 烘成空串，见 ADR-0015）
   MMDM_GUI_OFF         1 = 声明这次要没有 GUI
   MMDM_QT_AUTO         1 = 没人给 MMDM_QT_ROOT 时按 .dsh 候选自找
   MMDM_COMPILER_CACHE  off / auto / ccache（默认 auto：盘上有就用，没有就一行跳过）
   MMDM_CCACHE_DIR      ccache 的缓存目录
   MMDM_CCACHE          ccache 可执行文件的路径（空 = 找 PATH）
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cmake_driver  # noqa: E402 —— 工具链解析与「跑在编译器环境里」只有一份实现
import compiler_cache  # noqa: E402 —— 编译缓存的开关、启动器与读数只有一份实现
import pinned_python  # noqa: E402 —— 「解释器在盘上且是 pin 认的系列」只有一份实现

GUI_GUARD = os.path.join(ROOT, "tools", "gui_cache_guard.py")
QT_RESOLVER = os.path.join(ROOT, "tools", "verify_qt.py")
HOLDER_TOOL = os.path.join(ROOT, "tools", "build_dir_holders.py")

ENV_PYTHON_ROOT = "MMDM_PYTHON_ROOT"
ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PORTABLE = "MMDM_PORTABLE_BUILD"
ENV_GUI_OFF = "MMDM_GUI_OFF"
ENV_QT_ROOT = "MMDM_QT_ROOT"
ENV_QT_AUTO = "MMDM_QT_AUTO"
ENV_CACHE = compiler_cache.MODE_ENV
ENV_CACHE_DIR = compiler_cache.DIR_ENV
ENV_CACHE_TOOL = compiler_cache.TOOL_ENV

EXIT_OK = 0
EXIT_TOOLCHAIN = 1
EXIT_CONFIGURE = 2
EXIT_BUILD = 3
EXIT_NO_EXE = 4
EXIT_PRECONDITION = 5
EXIT_PIN_FAILED = 6
EXIT_GUI_DROPPED = 7
EXIT_GUARD_FAILED = 8
EXIT_QT_REFUSED = 9
EXIT_CACHE_REFUSED = 10


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def env(name, default=""):
    return os.environ.get(name, default)


def run_tool(argv):
    """跑一个仓库里的工具并取它的退出码；**起不来**也算非零（判词要带真实那个码）。"""
    try:
        return subprocess.run(list(argv)).returncode
    except OSError as exc:
        fail("%s could not be started: %s" % (argv[0], exc))
        return 1


def resolve_auto_qt_root(python):
    """MMDM_QT_AUTO=1 而没人显式给了 Qt 根时的自找。-> (根 or None, 退出码)

    解析器的退出码是它自己的语义：0 = 打了那个根，3 = 一个候选都没有（干净克隆没装 Qt，
    那不是失败，GUI 合法地缺席）。除此之外的一切 —— 解析器不在、崩了、或者退出 0 却一个字符
    都没打 —— 都按「tools 树不自洽」拒绝（9）：悄悄产出一枚没有 GUI 的 exe 正是这个开关要防的事。
    """
    if not os.path.isfile(QT_RESOLVER):
        fail('MMDM_QT_AUTO=1 but the automatic Qt resolver is missing: "%s"' % QT_RESOLVER)
        return None, EXIT_QT_REFUSED
    try:
        proc = subprocess.run([python, QT_RESOLVER, "--print-auto-root"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        fail("%s could not be started: %s" % (python, exc))
        return None, EXIT_QT_REFUSED
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    if proc.returncode == 3:
        print("[INFO] MMDM_QT_AUTO=1: no automatic candidate holds a Qt install "
              "(the resolver listed them above), so this build has no GUI")
        return None, EXIT_OK
    if proc.returncode != 0:
        fail('MMDM_QT_AUTO=1 but the automatic Qt resolver failed (rc=%d): "%s"'
             % (proc.returncode, QT_RESOLVER))
        return None, EXIT_QT_REFUSED
    root = proc.stdout.strip()
    if not root:
        fail('MMDM_QT_AUTO=1 but the automatic Qt resolver exited 0 and printed no path: "%s"'
             % QT_RESOLVER)
        return None, EXIT_QT_REFUSED
    print("[INFO] MMDM_QT_AUTO=1: Qt found automatically = %s" % root)
    return root, EXIT_OK


def toolchain_hint(label):
    return env(cmake_driver.ENV_NAMES[label], cmake_driver.DEFAULTS.get(label, label))


def who_is_holding_the_products(build_dir, python):
    """构建失败时**点名**是谁按着这份产物（一个还在跑的窗口就按着 build/mmdm_gui.exe）。-> [行]

    链接器只会说「无法打开文件」—— 那句话不说**是谁**按着它，于是下一个人先怀疑源码坏了。
    这个工具**只看不动**：它一个进程都不收（收那件事是整跑自己的活），报告本身也是有界的。
    看不见就如实说看不见（它自己那句 could not look），不静默。
    """
    if not os.path.isfile(HOLDER_TOOL):
        return ["the holder tool is missing (%s), so nothing this host can see is named here"
                % HOLDER_TOOL]
    try:
        proc = subprocess.run([python, HOLDER_TOOL, "--build-dir", build_dir], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        return ["the holder tool could not be started: %s" % exc]
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    if lines:
        return lines
    return ["the holder tool said nothing (rc=%s)" % proc.returncode]


def main(argv):
    root = os.path.abspath(ROOT)
    build_dir = os.path.abspath(env(ENV_BUILD_DIR) or os.path.join(root, "build"))
    portable = env(ENV_PORTABLE, "OFF")
    gui_off = env(ENV_GUI_OFF, "0")
    python_root = env(ENV_PYTHON_ROOT)
    qt_root = env(ENV_QT_ROOT, "")

    # --- 工具链（判词点名 cmake/ninja 与 cl.exe 各自在哪一步不在）---
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        if exc.label == "vcvars":
            fail('vcvars64.bat was not found: "%s" (set %s at it)'
                 % (exc.path, cmake_driver.ENV_NAMES["vcvars"]))
        else:
            fail('the cmake/ninja shipped with VS were not found: "%s" / "%s"'
                 % (toolchain_hint("cmake"), toolchain_hint("ninja")))
        return EXIT_TOOLCHAIN
    ok, detail = toolchain.compiler_present()
    if not ok:
        fail('vcvars64.bat did not put cl.exe on PATH (%s): "%s"' % (detail, toolchain.vcvars))
        return EXIT_TOOLCHAIN

    python, rc = pinned_python.check(root=python_root, exit_missing=EXIT_PRECONDITION,
                                    exit_no_checker=EXIT_PRECONDITION,
                                    exit_pin=EXIT_PIN_FAILED)
    if rc != EXIT_OK:
        return rc
    if not os.path.isfile(GUI_GUARD):
        fail('the GUI switch guard is missing: "%s"; refusing to configure without comparing the '
             "build dir's cache" % GUI_GUARD)
        return EXIT_PRECONDITION

    if not qt_root and gui_off != "1" and env(ENV_QT_AUTO) == "1":
        found, rc = resolve_auto_qt_root(python)
        if rc != EXIT_OK:
            fail("refusing to guess: give MMDM_QT_ROOT (the Qt install root), or declare a GUI-less "
                 "build on purpose: set MMDM_GUI_OFF=1")
            return rc
        qt_root = found or ""

    guard_rc = run_tool([python, GUI_GUARD, "--build-dir", build_dir, "--qt-root", qt_root,
                         "--gui-off", gui_off])
    if guard_rc == 3:
        fail('this run has no MMDM_QT_ROOT, so configure would turn the GUI OFF, but "%s" says '
             "the GUI is ON -- the cache was NOT touched" % os.path.join(build_dir, "CMakeCache.txt"))
        fail("either give MMDM_QT_ROOT (the Qt install root), or declare a GUI-less build on "
             "purpose: set MMDM_GUI_OFF=1")
        return EXIT_GUI_DROPPED
    if guard_rc != 0:
        fail('the GUI switch guard failed (rc=%d): "%s"' % (guard_rc, GUI_GUARD))
        return EXIT_GUARD_FAILED

    try:
        cache = compiler_cache.resolve(mode=env(ENV_CACHE, compiler_cache.AUTO), root=root,
                                       cache_dir=env(ENV_CACHE_DIR), tool=env(ENV_CACHE_TOOL),
                                       portable=portable == "ON")
    except compiler_cache.CompilerCacheRefused as exc:
        fail(str(exc))
        return EXIT_CACHE_REFUSED
    print("[INFO] compiler cache: %s" % cache.describe())

    print("[INFO] configure %s -> %s" % (root, build_dir))
    configure = [toolchain.cmake, "-S", root, "-B", build_dir, "-G", "Ninja",
                 '-DCMAKE_MAKE_PROGRAM="%s"' % toolchain.ninja,
                 "-DCMAKE_BUILD_TYPE=Release",
                 '-DPython3_ROOT_DIR="%s"' % python_root,
                 '-DMMDM_PYTHON_ROOT="%s"' % python_root,
                 '-DMMDM_QT_ROOT="%s"' % qt_root,
                 '-DMMDM_PORTABLE_BUILD="%s"' % portable] + cache.cmake_flags() + list(argv)
    configured = toolchain.run(configure, cwd=root, env=cache.environ)
    if configured.returncode != 0:
        fail("cmake configure failed (rc=%d); no build was attempted" % configured.returncode)
        return EXIT_CONFIGURE

    print("[INFO] build")
    readings = cache.read_stats()
    built = toolchain.run([toolchain.cmake, "--build", build_dir], cwd=root, env=cache.environ)
    if cache.enabled:
        print("[INFO] compiler cache: %s" % compiler_cache.format_delta(
            compiler_cache.delta(readings, cache.read_stats())))
    if built.returncode != 0:
        fail("build failed (cmake --build rc=%d); %s was NOT rebuilt, do not trust a stale exe"
             % (built.returncode, os.path.join(build_dir, "mmdm.exe")))
        #   一句「打不开」不够：一个被中断过的整跑会把它起过的窗口留在机器上，而那些窗口按着的
        #   正是这棵树 build 目录里的产物。所以这里点名它看得见的那些（只读、有界）。
        for line in who_is_holding_the_products(build_dir, python):
            fail(line)
        return EXIT_BUILD

    exe = os.path.join(build_dir, "mmdm.exe" if os.name == "nt" else "mmdm")
    if not os.path.isfile(exe):
        fail("build finished but %s is missing" % exe)
        return EXIT_NO_EXE
    print("[OK] %s" % exe)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
