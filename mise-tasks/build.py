#!/usr/bin/env python
#MISE description="配置 + 构建开发版 -> build/mmdm(.exe)（Windows 是 clang-cl + MSVC/SDK 的五个值，Linux 是 g++；cmake/ninja 从 mise 来）"
"""唯一那个构建入口：pin 校验 -> 工具链 -> GUI 开关守卫 -> configure -> build -> 产物点名。

别的入口（便携构建、测试）都 mise run build 过来，这里不做第二个构建实现。

退出码是**接口**：调用方靠它决定能不能继续，所以每一路都有自己的码，不复用。
    0 绿 / 1 工具链不在 / 2 configure 失败 / 3 build 失败 / 4 构建成功但产物不在 /
    5 pin 校验器或 GUI 守卫不在 / 6 pin 不符（点名 found vs expected vs path）/
    7 构建目录里 GUI 是开的而这次没有 Qt（拒绝静默关掉）/ 8 守卫自己失败 /
    9 MMDM_QT_AUTO 的解析器坏了（不许猜，宁可拒绝）/
    10 点了名要用编译缓存却用不上（工具不在盘上，或这一次构建不许用共享缓存）

configure 可以被跳过：build 目录里已经有 CMakeCache.txt 与 build.ninja、且这次要传的每个 -D 都已经是
缓存里的那个值时，只跑 `cmake --build`（它自己会在 CMakeLists 变时重跑 configure）。跳掉的是每次约
3 s 的 configure；configure 失败这个码因此不会出现在这种构建里。

configure 与 build 为什么是两个码：曾经 cmd 在一次链接失败后把 %ERRORLEVEL% 报成 -1，
而 if errorlevel 1 的语义是「>= 1」⇒ -1 被当成成功 ⇒ 上一枚 exe 还在盘上、脚本还打了 [OK]。
这里拿的是归一化成有符号的 returncode，并且每一步都判「产物在不在」。

 knobs（默认值全在 mise.toml 的 [env]，那里还留着为什么）：
   MMDM_CMAKE / MMDM_NINJA / MMDM_MSVC_ROOT / MMDM_WINSDK_ROOT / MMDM_PYTHON_ROOT
   MMDM_BUILD_DIR       二进制去哪（便携构建有自己那份目录）
   MMDM_PORTABLE_BUILD  ON = 便携变体（编译期 home 烘成空串）
   MMDM_GUI_OFF         1 = 声明这次要没有 GUI
   MMDM_QT_AUTO         1 = 没人给 MMDM_QT_ROOT 时按 .dsh 候选自找
   MMDM_COMPILER_CACHE  off / auto / ccache（默认 auto：盘上有就用，没有就一行跳过）
   MMDM_CCACHE_DIR      ccache 的缓存目录
   MMDM_CCACHE          ccache 可执行文件的路径（空 = 找 PATH）
"""
import os
import re
import shutil
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cmake_driver  # noqa: E402 —— 工具链解析与子进程环境只有一份实现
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

#: ninja 自己的记账：它变了就说明这一次真的跑过边。
NINJA_LOG = ".ninja_log"

#: CMake 会把这两个 -D 的「程序名」换成绝对路径再写进缓存（见 cached_equals）。
COMPILER_DEFINES = ("CMAKE_C_COMPILER", "CMAKE_CXX_COMPILER")


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def product_exe(build_dir):
    """这个平台上的产品二进制：Windows 是 mmdm.exe，POSIX 是 mmdm。"""
    return os.path.join(build_dir, "mmdm.exe" if os.name == "nt" else "mmdm")


def env(name, default=""):
    return os.environ.get(name, default)


def run_tool(argv):
    """跑一个仓库里的工具并取它的退出码；**起不来**也算非零（判词要带真实那个码）。"""
    try:
        return subprocess.run(list(argv)).returncode
    except OSError as exc:
        fail("%s could not be started: %s" % (argv[0], exc))
        return 1


def file_stamp(path):
    """(mtime_ns, 大小)：没变就说明 ninja 这一次一条边都没跑。"""
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


def cmake_cache_values(path):
    """CMakeCache.txt 里那些 `NAME:TYPE=VALUE` 行 -> {NAME: VALUE}。读不成就给空（那就重新配置）。"""
    values = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith(("//", "#", "\n")):
                    continue
                name, separator, rest = line.partition(":")
                if not separator:
                    continue
                values[name.strip()] = rest.partition("=")[2].rstrip("\r\n")
    except OSError:
        return {}
    return values


def normalise_value(value):
    """路径的两种写法（/ 与 \\、大小写）在 cmake 缓存里各写一遍，比较之前先抹平。"""
    return os.path.normcase(value.strip().strip('"').replace("/", "\\"))


def cached_equals(name, stored, requested):
    """缓存里的那个值是不是这一次请求的那一个。

    CMake 把 -DCMAKE_C_COMPILER=clang-cl 代换成它在 PATH 上找到的那个文件的绝对路径再写进缓存，
    所以这两个 -D 按「这个名字此刻指向哪个文件」比；不这么做的话每一次构建都会重新 configure。
    找的时候先试 .exe：PATH 上 mise 的 .cmd shim 排在真的 clang-cl.exe 前面，而 CMake 认的是后者 ——
    照 shutil.which 的默认顺序会把同一份编译器认成两个。
    """
    if normalise_value(stored) == normalise_value(requested):
        return True
    if name in COMPILER_DEFINES and requested and "\\" not in requested and "/" not in requested:
        found = shutil.which(requested + ".exe") or shutil.which(requested)
        return bool(found) and normalise_value(found) == normalise_value(stored)
    return False


def requested_defines(argv):
    """argv 里的 `-DNAME=VALUE` -> [(NAME, VALUE)]（`-DNAME` 的意思是置 ON）。"""
    wanted = []
    for item in argv:
        if not item.startswith("-D"):
            continue
        name, separator, value = item[2:].partition("=")
        wanted.append((name.strip(), value if separator else "ON"))
    return wanted


def configure_reasons(build_dir, argv, extra):
    """-> None 表示这一次不用 configure；否则一句话说明为什么还要。

    两条就够：这棵树上有过一次 configure（CMakeCache.txt 与 build.ninja 都在），且这次要传的每个
    `-D` 都已经是缓存里的那个值。CMakeLists 或某个 .cmake 变了不用这里管 —— `cmake --build` 自己会
    重跑 configure（build.ninja 里就有那条规则），重跑时用的正是缓存里这些值。

    extra 是这个入口**不解释**的那些参数（`mise run build -- …` 原样转给 cmake 的）：它们不会被比较，
    所以只要出现一个，就老实回去 configure —— 一条捷径不该把看不懂的东西当作没看见。
    """
    for item in extra:
        if not item.startswith("-D"):
            return "this run passes %r, which this shortcut does not judge" % item
    cache_path = os.path.join(build_dir, "CMakeCache.txt")
    ninja_path = os.path.join(build_dir, "build.ninja")
    if not os.path.isfile(ninja_path):
        return "no build.ninja yet"
    if not os.path.isfile(cache_path):
        return "no CMakeCache.txt yet"
    stored = cmake_cache_values(cache_path)
    for name, value in requested_defines(argv):
        if name not in stored:
            return "%s is not in the cache yet" % name
        if not cached_equals(name, stored[name], value):
            return "%s differs (cache %r, this run %r)" % (name, stored[name], value)
    return None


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


def declared_clang_version(root):
    """mise.toml [tools] 里声明的 clang 版本；读不到就给空串（那时没有可比的那一边）。"""
    try:
        with open(os.path.join(root, "mise.toml"), "rb") as handle:
            declared = (tomllib.load(handle).get("tools") or {}).get("clang", "")
    except (OSError, tomllib.TOMLDecodeError):
        return ""
    return declared if isinstance(declared, str) else ""


def maj_min(text):
    match = re.match(r"(\d+)\.(\d+)", (text or "").strip())
    return "%s.%s" % match.groups() if match else ""


def compiler_version_note(compiler, declared):
    """-> 一行 [WARN] 或 None。版本只是读数，不改变退出码。"""
    wanted = maj_min(declared)
    if not wanted:
        return None
    #   判据里的假 clang-cl 是一份文本，而 Windows 的加载器对一个不是 PE 的 .exe 会弹模态框（无人值守
    #   整跑就挂在那里），所以先看那两个字节再决定要不要起它。.cmd / .bat 是 cmd 执行的，走得通。
    #   POSIX 上没有这一眼可看：那边的可执行文件不以 MZ 开头。
    if os.name == "nt":
        try:
            with open(compiler, "rb") as handle:
                is_a_program = handle.read(2) == b"MZ"
        except OSError:
            return None
        if not is_a_program and os.path.splitext(compiler)[1].lower() not in (".cmd", ".bat"):
            return None
    try:
        proc = subprocess.run([compiler, "--version"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in (proc.stdout or "").splitlines():
        match = re.search(r"clang version (\d+\.\d+\.\d+)", line)
        if match:
            found = maj_min(match.group(1))
            if found == wanted:
                return None
            return ("%s reports clang %s but mise.toml [tools] declares clang = %r; this run goes on"
                    % (compiler, match.group(1), declared))
    return None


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


def configure_argv(root, build_dir, toolchain, python_root, qt_root, portable, cache, extra):
    """这一次 configure 会用的那一整条参数（也是判断「要不要 configure」的那一份）。"""
    return [toolchain.cmake, "-S", root, "-B", build_dir, "-G", "Ninja",
            cmake_driver.define("CMAKE_MAKE_PROGRAM", toolchain.ninja),
            "-DCMAKE_BUILD_TYPE=Release",
            cmake_driver.define("Python3_ROOT_DIR", python_root),
            cmake_driver.define("MMDM_PYTHON_ROOT", python_root),
            cmake_driver.define("MMDM_QT_ROOT", qt_root),
            cmake_driver.define("MMDM_PORTABLE_BUILD", portable)] + toolchain.compiler_args() \
        + cache.cmake_flags() + list(extra)


def build_and_report(toolchain, cache, build_dir, root, python):
    print("[INFO] build")
    readings = compiler_cache.read_snapshot() if cache.enabled else None
    log_path = os.path.join(build_dir, NINJA_LOG)
    log_before = file_stamp(log_path)
    built = toolchain.run([toolchain.cmake, "--build", build_dir], cwd=root,
                          extra_env=cache.variables)
    if cache.enabled:
        if file_stamp(log_path) == log_before:
            print("[INFO] compiler cache: no compile request this run (nothing was rebuilt)")
        else:
            after = cache.read_stats()
            compiler_cache.write_snapshot(after)
            print("[INFO] compiler cache: %s" % compiler_cache.format_delta(
                compiler_cache.delta(readings, after)))
    if built.returncode != 0:
        fail("build failed (cmake --build rc=%d); %s was NOT rebuilt, do not trust a stale exe"
             % (built.returncode, product_exe(build_dir)))
        #   一句「打不开」不够：一个被中断过的整跑会把它起过的窗口留在机器上，而那些窗口按着的
        #   正是这棵树 build 目录里的产物。所以这里点名它看得见的那些（只读、有界）。
        for line in who_is_holding_the_products(build_dir, python):
            fail(line)
        return EXIT_BUILD

    exe = product_exe(build_dir)
    if not os.path.isfile(exe):
        fail("build finished but %s is missing" % exe)
        return EXIT_NO_EXE
    print("[OK] %s" % exe)
    return EXIT_OK


def main(argv):
    root = os.path.abspath(ROOT)
    build_dir = os.path.abspath(env(ENV_BUILD_DIR) or os.path.join(root, "build"))
    portable = env(ENV_PORTABLE, "OFF")
    gui_off = env(ENV_GUI_OFF, "0")
    python_root = env(ENV_PYTHON_ROOT)

    # --- 工具链（判词点名 cmake/ninja、编译器与 MSVC/SDK 的五个值各自在哪一步不在）---
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        fail(str(exc))
        return EXIT_TOOLCHAIN
    ok, detail = toolchain.compiler_present()
    if not ok:
        fail("the compiler is not on PATH: %s" % detail)
        return EXIT_TOOLCHAIN
    warning = compiler_version_note(toolchain.compiler, declared_clang_version(root))
    if warning:
        print("[WARN] " + warning)

    python, rc = pinned_python.check(root=python_root, exit_missing=EXIT_PRECONDITION,
                                     exit_no_checker=EXIT_PRECONDITION,
                                     exit_pin=EXIT_PIN_FAILED)
    if rc != EXIT_OK:
        return rc

    try:
        cache = compiler_cache.resolve(mode=env(ENV_CACHE, compiler_cache.AUTO), root=root,
                                       cache_dir=env(ENV_CACHE_DIR), tool=env(ENV_CACHE_TOOL),
                                       portable=portable == "ON")
    except compiler_cache.CompilerCacheRefused as exc:
        fail(str(exc))
        return EXIT_CACHE_REFUSED
    print("[INFO] compiler cache: %s" % cache.describe())

    qt_root = env(ENV_QT_ROOT, "")
    if not qt_root and gui_off != "1" and env(ENV_QT_AUTO) == "1":
        found, rc = resolve_auto_qt_root(python)
        if rc != EXIT_OK:
            fail("refusing to guess: give MMDM_QT_ROOT (the Qt install root), or declare a GUI-less "
                 "build on purpose: set MMDM_GUI_OFF=1")
            return rc
        qt_root = found or ""
    configure = configure_argv(root, build_dir, toolchain, python_root, qt_root, portable, cache,
                               argv)
    stale = configure_reasons(build_dir, configure, argv)
    if not stale:
        print("[INFO] configure skipped: %s already holds every -D of this run, and build.ninja is"
              " there (cmake --build re-runs it by itself when a CMakeLists changes)"
              % os.path.join(build_dir, "CMakeCache.txt"))
        return build_and_report(toolchain, cache, build_dir, root, python)

    if not os.path.isfile(GUI_GUARD):
        fail('the GUI switch guard is missing: "%s"; refusing to configure without comparing the '
             "build dir's cache" % GUI_GUARD)
        return EXIT_PRECONDITION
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

    print("[INFO] configure %s -> %s (%s)" % (root, build_dir, stale))
    configured = toolchain.run(configure, cwd=root, extra_env=cache.variables)
    if configured.returncode != 0:
        fail("cmake configure failed (rc=%d); no build was attempted" % configured.returncode)
        return EXIT_CONFIGURE
    return build_and_report(toolchain, cache, build_dir, root, python)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
