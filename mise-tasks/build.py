#!/usr/bin/env python
#MISE description="Dev build -> build/mmdm(.exe)"
"""唯一的构建入口；便携构建与测试都走这里，不做第二个构建实现。

退出码：0 绿 / 1 工具链不在 / 2 configure 失败 / 3 build 失败 / 4 产物不在 /
        5 前置工具不在 / 6 pin 不符 / 7 构建目录里 GUI 开着但这次没有 Qt /
        8 守卫自己失败 / 9 自动 Qt 定位器坏了 / 10 点了编译缓存却用不上 /
        11 构建目录里是便携配置而这次要 dev。
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.toolchain import cmake_driver  # noqa: E402
from tools.toolchain import compiler_cache  # noqa: E402
from tools.toolchain import module_scan  # noqa: E402
from tools.runtime import pinned_python  # noqa: E402

GUI_GUARD = os.path.join(ROOT, "tools", "toolchain", "gui_cache_guard.py")
QT_RESOLVER = os.path.join(ROOT, "tools", "runtime", "verify_qt.py")
HOLDER_TOOL = os.path.join(ROOT, "tools", "toolchain", "build_dir_holders.py")

ENV_PYTHON_ROOT = "MMDM_PYTHON_ROOT"
ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PORTABLE = "MMDM_PORTABLE_BUILD"
ENV_GUI_OFF = "MMDM_GUI_OFF"
ENV_QT_ROOT = "MMDM_QT_ROOT"
ENV_MINIMAL_PACK = "MMDM_MINIMAL_PACK"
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
EXIT_PORTABLE_CACHE = 11

#: 它变了就说明这一次真的跑过边。

#: CMake 会把这两个 -D 的程序名换成绝对路径再写进缓存。
COMPILER_DEFINES = ("CMAKE_C_COMPILER", "CMAKE_CXX_COMPILER")

MINIMAL_TARGETS = ("mmdm", "mmdm_mcp")

PORTABLE_ON_VALUES = ("ON", "TRUE", "1", "YES")

#: ninja 载入日志时自报坏记录的那句话；它后面跟着 recovering。
LOG_RECOVERY = "premature end of file"

#: 丢了它 obj 才会反复重建（deps mtime 停在旧值），所以在不在盘上也决定要不要去探。
NINJA_DEPS = ".ninja_deps"


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def product_exe(build_dir):

    return os.path.join(build_dir, "mmdm.exe" if os.name == "nt" else "mmdm")


def env(name, default=""):
    return os.environ.get(name, default)


def run_tool(argv):
    """工具起不来也算非零。"""
    try:
        return subprocess.run(list(argv)).returncode
    except OSError as exc:
        fail("%s could not be started: %s" % (argv[0], exc))
        return 1


def cmake_cache_values(path):
    """CMakeCache.txt 的 NAME:TYPE=VALUE 行 -> {NAME: VALUE}；读不成就给空。"""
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
    """比较前抹平路径写法与大小写：cmake 缓存里同一个路径可能有多种写法。"""
    return os.path.normcase(value.strip().strip('"').replace("/", "\\"))


def cached_equals(name, stored, requested):
    """缓存值是不是这次请求的那一个；编译器按「名字此刻指向哪个文件」比。

    先试 .exe：PATH 上 mise 的 shim 排在真的 clang.exe / clang++.exe 前面，按默认顺序会把同一个编译器认成两个。
    """
    if normalise_value(stored) == normalise_value(requested):
        return True
    if name in COMPILER_DEFINES and requested and "\\" not in requested and "/" not in requested:
        found = shutil.which(requested + ".exe") or shutil.which(requested)
        return bool(found) and normalise_value(found) == normalise_value(stored)
    return False


#: CMake 的编译器探测产物：它 set() 下来的值用普通变量压过缓存里的同名 -D，链接规则照它写。
DETECTION_GLOB = os.path.join("CMakeFiles", "*", "CMake*Compiler*.cmake")

DETECTION_LINE = re.compile(r'^set\(\s*([A-Za-z0-9_]+)\s+"?([^"()]*)"?\s*\)$')


def detected_values(build_dir):
    """探测产物里的 NAME -> 值；读不成、没有探测产物都给空。"""
    values = {}
    for path in glob.glob(os.path.join(build_dir, DETECTION_GLOB)):
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    match = DETECTION_LINE.match(line.strip())
                    if match:
                        values.setdefault(match.group(1), match.group(2))
        except OSError:
            continue
    return values


def drop_detection(build_dir):
    """删掉探测产物，下一次 configure 才会按这一份工具链重新探测；只删这些 .cmake。"""
    for path in glob.glob(os.path.join(build_dir, DETECTION_GLOB)):
        try:
            os.remove(path)
        except OSError as exc:
            fail("the stale compiler detection file could not be removed: %s (%s)" % (path, exc))
            return False
    return True


def detection_moved(build_dir, argv):
    """-> [NAME]：探测产物记的工具不是这一份；CMake 一直照它写链接规则，所以它必须先消失。"""
    detected = detected_values(build_dir)
    return [name for name, value in requested_defines(argv)
            if name in detected and not cached_equals(name, detected[name], value)]


def old_compilers(build_dir, argv):
    """-> [NAME]：盘上旧的 C/CXX 编译器与这次不同；CMake 换编译器会清掉整份缓存和 -D。"""
    detected = detected_values(build_dir)
    stored = cmake_cache_values(os.path.join(build_dir, "CMakeCache.txt"))
    changed = []
    for name, value in requested_defines(argv):
        if name not in COMPILER_DEFINES:
            continue
        if any(not cached_equals(name, recorded, value)
               for recorded in (detected.get(name), stored.get(name))
               if recorded is not None):
            changed.append(name)
    return changed


def portable_cache_conflict(build_dir, portable):
    if portable == "ON":
        return ""
    path = os.path.join(build_dir, "CMakeCache.txt")
    if not os.path.isfile(path):
        return ""
    stored = cmake_cache_values(path).get("MMDM_PORTABLE_BUILD", "")
    return path if stored.strip().upper() in PORTABLE_ON_VALUES else ""


def minimal_qt_root(build_dir):
    path = os.path.join(build_dir, "CMakeCache.txt")
    if os.path.isfile(path):
        return cmake_cache_values(path).get("MMDM_QT_ROOT", "")
    return ""


def unquoted(item):
    """抹掉 define() 与 _wrap_arg() 包在含空格的值外面的那层引号；引号不是值的一部分。"""
    return item.strip().strip('"')


def requested_defines(argv):
    """argv 里的 -DNAME=VALUE -> [(NAME, VALUE)]；-DNAME 意为置 ON。"""
    wanted = []
    for item in argv:
        item = unquoted(item)
        if not item.startswith("-D"):
            continue
        name, separator, value = item[2:].partition("=")
        wanted.append((name.strip(), value if separator else "ON"))
    return wanted


def configure_reasons(build_dir, argv, extra):
    """-> None 表示不用 configure，否则给一句话原因；看不懂的 extra 一律回去 configure。"""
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
    detected = detected_values(build_dir)
    for name, value in requested_defines(argv):
        recorded = detected.get(name, stored.get(name))
        if recorded is None:
            return "%s is not in the cache yet" % name
        if not cached_equals(name, recorded, value):
            return "%s differs (CMake holds %r, this run %r)" % (name, recorded, value)
    return None


def resolve_auto_qt_root(python):
    """-> (根 or None, 退出码)。解析器 rc=3 = 自动位置没有 Qt（GUI 合法缺席）；其余异常一律拒绝，不许猜。"""
    if not os.path.isfile(QT_RESOLVER):
        fail('the automatic Qt resolver is missing: "%s"' % QT_RESOLVER)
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
        print("[INFO] no Qt install at the automatic location, so this build has no GUI")
        return None, EXIT_OK
    if proc.returncode != 0:
        fail('the automatic Qt resolver failed (rc=%d): "%s"'
             % (proc.returncode, QT_RESOLVER))
        return None, EXIT_QT_REFUSED
    root = proc.stdout.strip()
    if not root:
        fail('the automatic Qt resolver exited 0 and printed no path: "%s"'
             % QT_RESOLVER)
        return None, EXIT_QT_REFUSED
    print("[INFO] Qt found automatically = %s" % root)
    return root, EXIT_OK


def declared_clang_version(root):
    """读不到就给空串（那时没有可比的一边）。"""
    try:
        with open(os.path.join(root, "mise.toml"), "rb") as handle:
            tools = tomllib.load(handle).get("tools") or {}
    except (OSError, tomllib.TOMLDecodeError):
        return ""
    declared = tools.get("github:llvm/llvm-project", "")
    return declared if isinstance(declared, str) else ""


def maj_min(text):
    match = re.search(r"(\d+)\.(\d+)", (text or "").strip())
    return "%s.%s" % match.groups() if match else ""


def compiler_version_note(compiler, declared):
    """-> 一行 [WARN] 或 None；版本只是读数，不改退出码。"""
    wanted = maj_min(declared)
    if not wanted:
        return None
    # 先看 MZ 两个字节再决定起不起：非 PE 的 .exe 会让 Windows 加载器弹模态框，卡住无人值守整跑（POSIX 不查）。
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
            return ("%s reports clang %s but mise.toml [tools] declares LLVM = %r; this run goes on"
                    % (compiler, match.group(1), declared))
    return None


def who_is_holding_the_products(build_dir, python):
    """-> [行]；只读不收进程，看不见就如实说，不静默。"""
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
    """这一条参数同时是「要不要 configure」判据的那一份。"""
    return [toolchain.cmake, "-S", root, "-B", build_dir, "-G", "Ninja",
            cmake_driver.define("CMAKE_MAKE_PROGRAM", toolchain.ninja),
            "-DCMAKE_BUILD_TYPE=Release",
            cmake_driver.define("Python3_ROOT_DIR", python_root),
            cmake_driver.define("MMDM_PYTHON_ROOT", python_root),
            cmake_driver.define("MMDM_QT_ROOT", qt_root),
            cmake_driver.define("MMDM_PORTABLE_BUILD", portable)] + toolchain.compiler_args() \
        + cache.cmake_flags() + list(extra)


def log_recovery_lines(toolchain, build_dir):
    """-> ninja 读不回它自己的日志时自报的行；没有 deps log、探不了都给空。"""
    if not os.path.isfile(os.path.join(build_dir, NINJA_DEPS)):
        return []
    # 只问 all 的依赖：整份日志照样加载校验，但不会把上千万字节倒进内存。
    proc = toolchain.run([toolchain.ninja, "-C", build_dir, "-t", "deps", "all"], capture=True)
    if proc.returncode != 0 and "unknown target" in (proc.stderr or ""):
        proc = toolchain.run([toolchain.ninja, "-C", build_dir, "-t", "deps"], capture=True)
    return [line.strip() for line in (proc.stderr or "").splitlines() if LOG_RECOVERY in line]


def repair_logs(toolchain, build_dir):
    """让 ninja 重写两份日志，把读不回的那半截扔掉。

    ninja 自己恢复时只截到坏记录为止，而坏记录留在文件里；之后每次载入都在同一点停下，把那次构建写
    进去的 deps 记录一并丢掉，于是那些 obj 的 deps mtime 永远停在旧值、每次重编。
    """
    reported = log_recovery_lines(toolchain, build_dir)
    if not reported:
        return
    for line in reported:
        print("[WARN] " + line)
    print("[WARN] ninja cannot read back one of its own logs in %s: every load drops the records "
          "behind the bad one, so the same objects rebuild on every run -- recompacting both logs now"
          % build_dir)
    repaired = toolchain.run([toolchain.ninja, "-C", build_dir, "-t", "recompact"], capture=True)
    if repaired.returncode == 0:
        return
    for line in (repaired.stderr or "").splitlines():
        print("[WARN] " + line)
    print("[WARN] ninja could not recompact its logs in %s; deleting both of them there is the "
          "repair that always works" % build_dir)


def build_and_report(toolchain, cache, build_dir, root, python, targets=()):
    repair_logs(toolchain, build_dir)
    scan_root = os.path.join(build_dir, module_scan.STATE_DIR)
    os.makedirs(scan_root, exist_ok=True)

    def generate_gui_autogen():
        proc = toolchain.run(
            [toolchain.cmake, "--build", build_dir, "--target", "mmdm_gui_autogen"],
            cwd=root, extra_env=cache.variables, capture=True)
        if proc.returncode == 0:
            return True
        print("[WARN] mmdm_gui_autogen pre-generation failed (rc=%d)" % proc.returncode)
        for stream in (proc.stdout, proc.stderr):
            if stream:
                sys.stderr.write(stream)
        return False

    with tempfile.TemporaryDirectory(prefix="scan-", dir=scan_root) as stage_dir:
        scan_started = time.perf_counter()
        try:
            rescanned = module_scan.prepare(
                build_dir, stage_dir, env=toolchain.environment(),
                gui_autogen=None if targets else generate_gui_autogen)
        except (module_scan.ScanError, OSError, ValueError) as exc:
            fail("module scan failed: %s" % exc)
            return EXIT_BUILD
        if rescanned:
            print("[INFO] module scan: %d translation units in %.3fs"
                  % (rescanned, time.perf_counter() - scan_started))
        print("[INFO] build")
        readings = cache.read_stats()
        argv = [toolchain.cmake, "--build", build_dir]
        if targets:
            argv += ["--target"] + list(targets)
        build_env = dict(cache.variables)
        build_env[module_scan.STAGE_ENV] = stage_dir
        built = toolchain.run(argv, cwd=root, extra_env=build_env)
        if cache.enabled:
            counts = compiler_cache.delta(readings, cache.read_stats())
            print("[INFO] compiler cache: %s" % compiler_cache.format_delta(counts))
        if built.returncode != 0:
            fail("build failed (cmake --build rc=%d); %s was NOT rebuilt, do not trust a stale exe"
                 % (built.returncode, product_exe(build_dir)))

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
    minimal = env(ENV_MINIMAL_PACK) == "1"
    targets = MINIMAL_TARGETS if minimal else ()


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
    if minimal:
        qt_root = minimal_qt_root(build_dir)
    elif not qt_root and gui_off != "1":
        found, rc = resolve_auto_qt_root(python)
        if rc != EXIT_OK:
            fail("refusing to guess: give MMDM_QT_ROOT (the Qt install root), or declare a GUI-less "
                 "build on purpose: set MMDM_GUI_OFF=1")
            return rc
        qt_root = found or ""
    configure = configure_argv(root, build_dir, toolchain, python_root, qt_root, portable, cache,
                               argv)
    stale = configure_reasons(build_dir, configure, argv)
    conflict = portable_cache_conflict(build_dir, portable) if minimal else ""
    if conflict:
        fail('the build directory holds a portable cache (%s: MMDM_PORTABLE_BUILD=ON), and this run'
             ' asks for the dev configuration (MMDM_PORTABLE_BUILD=OFF): refusing to reconfigure it,'
             ' not a single byte was changed there; point MMDM_BUILD_DIR at a dev build directory' % conflict)
        return EXIT_PORTABLE_CACHE
    if not stale:
        print("[INFO] configure skipped: %s already holds every -D of this run, and build.ninja is"
              " there (cmake --build re-runs it by itself when a CMakeLists changes)"
              % os.path.join(build_dir, "CMakeCache.txt"))
        return build_and_report(toolchain, cache, build_dir, root, python, targets=targets)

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

    moved = detection_moved(build_dir, configure)
    changed_compilers = old_compilers(build_dir, configure)
    if changed_compilers:
        print("[INFO] CMake holds another C/C++ compiler (%s): configuring from a fresh cache, so "
              "every -D of this run is applied" % ", ".join(changed_compilers))
        configure = [configure[0], "--fresh"] + configure[1:]
    elif moved:
        print("[INFO] CMake's compiler detection holds other tools (%s): dropping it, so this "
              "configure detects them again" % ", ".join(moved))
        if not drop_detection(build_dir):
            return EXIT_CONFIGURE

    print("[INFO] configure %s -> %s (%s)" % (root, build_dir, stale))
    configured = toolchain.run(configure, cwd=root, extra_env=cache.variables)
    if configured.returncode != 0:
        fail("cmake configure failed (rc=%d); no build was attempted" % configured.returncode)
        return EXIT_CONFIGURE
    return build_and_report(toolchain, cache, build_dir, root, python, targets=targets)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
