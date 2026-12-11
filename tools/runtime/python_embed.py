#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""定位并校验便携包随附的 CPython 运行时。

用法：
    <python> tools/runtime/python_embed.py --print-pin
    <python> tools/runtime/python_embed.py
    <python> tools/runtime/python_embed.py --archive ARCHIVE
    <python> tools/runtime/python_embed.py --fetch
    <python> tools/runtime/python_embed.py --verify-extracted DIR
    <python> tools/runtime/python_embed.py --print-info
    <python> tools/runtime/python_embed.py --self-test

兼容性 pin 是 verify_python_pin 里的系列（major.minor）；随附那份的版本与哈希是事实，不是判据。
Windows 上运行时来自官方 embeddable 归档，本平台来自这条构建链自己用的 CPython 前缀。
缺失的资源是响亮跳过；显式指定了却不在就是红。
归档按官方布局原样解包，加工只发生在打包那一步。
包内 DLL 放包根、标准库放 python/，与解包出来的平铺布局不同。

退出码：0 = 通过；1 = 校验未通过；3 = 用法错误；4 = 本机没有这份资源（响亮跳过）。
"""
import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
import unittest
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.common import local_root
from tools.runtime import verify_python_pin as pin

from tools.common import hashing

# Windows 上运行时来自官方 embeddable 归档，本平台来自这条构建链用的 CPython 前缀。

IS_WINDOWS = os.name == "nt"
#: 运行时的来源形态，写进清单供读的人判断。
RUNTIME_SOURCE = "embeddable-archive" if IS_WINDOWS else "pinned-prefix"
PREFIX_ENV = "MMDM_PYTHON_ROOT"

#: 包内运行时目录名，打包与判据共用。
PYTHON_DIR_NAME = "python"
#: 包内内建脚本的目录（相对包根）：mmdm 与 mmdm_<家族> 这些模块就从这里 import。
SCRIPTS_DIR_NAME = "python_scripts"


def candidate_prefixes():
    """本机 CPython 前缀候选按查找顺序；显式环境变量优先，其次本脚本自己的前缀。"""
    found = []
    declared = os.environ.get(PREFIX_ENV)
    if declared:
        found.append(("$%s (given explicitly)" % PREFIX_ENV, os.path.abspath(declared)))
    found.append(("the prefix of the interpreter this script runs on", os.path.abspath(sys.base_prefix)))
    return found


def details(prefix):
    """<prefix>/lib/pythonX.Y/build-details.json -> dict 或 None。"""
    for version in os.listdir(os.path.join(prefix, "lib")) if os.path.isdir(os.path.join(prefix, "lib")) else ():
        path = os.path.join(prefix, "lib", version, "build-details.json")
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                return json.load(handle)
        except (OSError, ValueError):
            return None
    return None


def version_from_details(found):
    info = ((found or {}).get("language") or {}).get("version_info") or {}
    if info.get("major") and info.get("minor"):
        return "%s.%s.%s" % (info["major"], info["minor"], info.get("micro", 0))
    return None


def _shipped_version():
    if IS_WINDOWS:
        return "3.14.6"
    for _label, candidate in candidate_prefixes():
        version = version_from_details(details(candidate))
        if version and pin.series_of(version) == pin.PIN_SERIES:
            return version
    return pin.PIN_SERIES


#: 兼容性 pin 来自 verify_python_pin，不许复制字面量。
SERIES = pin.PIN_SERIES
#: 包内 site-packages（相对 python/）：绑定住在这里，._pth 的那一行也读它。Windows 的前缀把 Lib/ 放在根上，
#: POSIX 的前缀把它放在 lib/pythonX.Y/ 下：包里的运行时是那份前缀的样子，所以这条路径也跟着平台走。
SITE_PACKAGES_REL = "Lib/site-packages" if IS_WINDOWS else "lib/python%s/site-packages" % SERIES
#: 随附的版本是事实不是 pin；身份由下面的哈希给出。
SHIPPED_VERSION = _shipped_version()
ARCHIVE_NAME = "python-%s-embed-amd64.zip" % SHIPPED_VERSION if IS_WINDOWS else ""
URL = "https://www.python.org/ftp/python/%s/%s" % (SHIPPED_VERSION, ARCHIVE_NAME) if IS_WINDOWS else ""
RELEASE_PAGE = ("https://www.python.org/downloads/release/python-%s/" % SHIPPED_VERSION.replace(".", "")
                if IS_WINDOWS else "")

PUBLISHED_SHA256 = "df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c"
PUBLISHED_SIZE = 12570832
#: 成员数只做提示，判据是必需成员在不在。
MEASURED_MEMBERS = 36

SUB = local_root.SUB_EMBED
FILE_ENV = "MMDM_PYTHON_EMBED_ZIP"

series_of = pin.series_of

def abi():
    """pin 的系列，也就是 python3XX.* 里的那个 XX。"""
    return SERIES


def abi_compact():
    return abi().replace(".", "")


def dll_name():
    return "python%s.dll" % abi_compact()


def pth_name():
    return "python%s._pth" % abi_compact()


def zip_name():
    return "python%s.zip" % abi_compact()


def exe_root_members():
    """必须放到 exe 旁边的成员（exe 的导入项，加载器不找子目录）。"""
    return ("python3.dll", dll_name())


def pth_required_lines():
    """._pth 里必需的行；改它等于把标准库挪走。"""
    return (zip_name(), ".")


def pth_path(package_root, base=""):
    """包内 ._pth 的位置：base 是相对包根的目录（"" = 包根，python3XX.dll 旁边那份）。"""
    return os.path.join(package_root, base, pth_name()) if base else os.path.join(package_root, pth_name())


#: 两份 ._pth：CPython 的路径配置读的是它加载到的 python3XX.dll 旁边那份，而包里那两个 DLL 在包根，
#: 所以 python/ 里那个 python.exe 读的是包根那份；python/ 那份是解包出来的原样文件。
PTH_BASES = ("", PYTHON_DIR_NAME)


def package_search_path():
    """包里解释器的模块搜索路径，包内相对路径，按顺序；两份 ._pth 都从这一串渲染。"""
    return (PYTHON_DIR_NAME + "/" + zip_name(), PYTHON_DIR_NAME,
            PYTHON_DIR_NAME + "/" + SITE_PACKAGES_REL, SCRIPTS_DIR_NAME)


#: 两份 ._pth 的读者不是同一个程序：包根那份由 python3XX.dll 自带的 CPython 读（外面的 stub
#: python.exe），python/ 那份由产品自己读（它把每一行抄进 module_search_paths，遇到 import 行就拒）。
#: 所以 import site 只进包根那份：库自己认这个指令，而也只有 stub 需要它 —— 包根的 DLL 只有靠
#: site 阶段那段代码才进得了 python.exe 的加载器（它的 app 目录是 python/，包根在上一级）。
PTH_DIRECTIVES = {"": ("import site",)}

#: 那段代码。它坐在 python/ 下，所以包根是它的上两级；stub 的 ._pth 已经把 python/ 放进 sys.path，
#: site 就从那里 import 它。
SITECUSTOMIZE_NAME = "sitecustomize.py"
#: 包的运行库目录（与 portable_common 的 QT_LIBRARY_DIR 同一个名字；两边是否一致，由打包时"stub 能 import 绑定"
#: 那条判据盯着：名字对不上，绑定就 import 不起来）。
DLL_DIR_NAME = "lib"
SITECUSTOMIZE_TEXT = ("import os\n"
                      "import site\n"
                      "import sys\n"
                      "\n"
                      "# The package keeps its shared libraries in lib/, one level above this interpreter.\n"
                      "PACKAGE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
                      "LIBRARY_DIR = os.path.join(PACKAGE_ROOT, " + repr(DLL_DIR_NAME) + ")\n"
                      "\n"
                      "if os.path.isdir(LIBRARY_DIR):\n"
                      "    os.add_dll_directory(LIBRARY_DIR)\n"
                      "\n"
                      "\n"
                      "def in_the_package(entry):\n"
                      "    here = os.path.normcase(os.path.abspath(entry or '.'))\n"
                      "    root = os.path.normcase(os.path.abspath(PACKAGE_ROOT))\n"
                      "    return here == root or here.startswith(root.rstrip(os.sep) + os.sep)\n"
                      "\n"
                      "\n"
                      "# The package ships every module it imports: whatever the user's own site-packages (and its .pth\n"
                      "# files) put on the search path is not part of it, and usercustomize must not run either.\n"
                      "site.ENABLE_USER_SITE = False\n"
                      "sys.path[:] = [entry for entry in sys.path if in_the_package(entry)]\n")


def pth_lines(package_root, base=""):
    """把那一串路径（与那份文件认的指令）渲染成 base 那份 ._pth 的行：相对那份文件自己的目录。"""
    directory = os.path.dirname(pth_path(package_root, base))
    paths = tuple(os.path.relpath(os.path.join(package_root, *rel.split("/")), directory).replace(os.sep, "/")
                  for rel in package_search_path())
    return paths + PTH_DIRECTIVES.get(base, ())


def shared_library_name():
    """本平台那份共享库的文件名。"""
    return "libpython%s.so.1.0" % SERIES


def package_runtime_paths():
    """包里必需的运行时文件（包内相对路径），打包与判据共用。"""
    if IS_WINDOWS:
        return tuple(exe_root_members()) + ("%s/%s" % (PYTHON_DIR_NAME, pth_name()),
                                            "%s/%s" % (PYTHON_DIR_NAME, zip_name()),
                                            "%s/LICENSE.txt" % PYTHON_DIR_NAME,
                                            pth_name(),
                                            "%s/python.exe" % PYTHON_DIR_NAME,
                                            "%s/%s" % (PYTHON_DIR_NAME, SITECUSTOMIZE_NAME))
    return ("%s/lib/%s" % (PYTHON_DIR_NAME, shared_library_name()),
            "%s/lib/python%s/os.py" % (PYTHON_DIR_NAME, SERIES),
            "%s/LICENSE.txt" % PYTHON_DIR_NAME)


#: 解释器第一次 import 时自己写的目录名：包里不留它，跑起来之后它自己会长出来。
CACHE_DIR_NAME = "__pycache__"

#: 标准库里不进包的那些；__pycache__ 含绝对源路径，会污染包。
STDLIB_DROPPED = (
    ("__pycache__", "compiled bytecode keeps the absolute source path of the machine that compiled it, and a package may not hold build machine paths (the interpreter writes its own on first run)"),
    ("site-packages", "nothing is installed into this prefix for the package: the released runtime carries the standard library, not pip or whatever the build machine happened to have"),
    ("ensurepip", "it exists to bootstrap pip into a prefix, and the package ships no pip"),
    ("idlelib", "the IDE"),
    ("tkinter", "the Tk binding: the Tcl/Tk libraries are not shipped either"),
    ("turtledemo", "the demo, and it imports tkinter"),
    ("lib-dynload", "the two extension modules the build machine happens to have are Tk and gdbm, and neither is used by this product"),
    ("venv", "creating a virtual environment needs ensurepip, which is not shipped"),
    ("test", "the CPython test suite"),
    ("config-*", "headers and the static library: they are for building extensions, and nothing builds extensions inside the package"),
    ("_sysconfigdata*", "a generated description of the build machine's install tree: its BINDIR/LIBDIR are that machine's absolute prefix, and sysconfig describes a build tree this package does not ship"),
)


def locate_prefix(anchor=local_root.REPO_ROOT):
    """（前缀 或 None, 为什么, 候选表）；不抛。"""
    cands = candidate_prefixes()
    explicit = os.environ.get(PREFIX_ENV)
    for label, path in cands:
        if not os.path.isdir(path):
            continue
        if stdlib_dir_name(path):
            return path, None, cands
    if explicit:
        return None, ("$%s points at a directory that does not hold a CPython %s prefix: %s"
                      % (PREFIX_ENV, SERIES, os.path.abspath(explicit))), cands
    return None, "this machine has no CPython %s prefix to ship" % SERIES, cands


def stdlib_dir_name(prefix):
    """标准库目录名，同时也是这个前缀能不能当 home 的判据。"""
    lib = os.path.join(prefix, "lib")
    if not os.path.isdir(lib):
        return ""
    for name in sorted(os.listdir(lib)):
        if name.startswith("python") and os.path.isfile(os.path.join(lib, name, "os.py")):
            if series_of(name[len("python"):]) == SERIES:
                return name
    return ""


def prefix_libpython(prefix):
    """<prefix>/lib 下那份真实的共享库文件（跳过 .so 链接），没有就空串。"""
    lib = os.path.join(prefix, "lib")
    wanted = "libpython%s.so." % SERIES
    if not os.path.isdir(lib):
        return ""
    for name in sorted(os.listdir(lib)):
        path = os.path.join(lib, name)
        if name.startswith(wanted) and os.path.isfile(path) and not os.path.islink(path):
            return path
    return ""


class PythonEmbedUnavailable(unittest.SkipTest):
    """这份资源不在本机且没显式指定就响亮跳过。"""


class PythonEmbedBroken(AssertionError):
    """显式指定了却不在或坏了就红，不回落到候选。"""


def archive_candidates(anchor=local_root.REPO_ROOT):
    """归档候选按查找顺序；文件级显式覆盖是权威。"""
    found = []
    explicit = os.environ.get(FILE_ENV)
    if explicit:
        found.append(("$%s (given explicitly)" % FILE_ENV, os.path.abspath(explicit)))
    for label, path in local_root.candidates(SUB, repo=anchor):
        found.append((label + " (directory)", os.path.join(path, ARCHIVE_NAME)))
    return found


def render_candidates(cands):
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if os.path.isfile(path) else "(missing)")
                     for label, path in cands)


def fetch_command():
    """取回命令，跳过与报错理由里都要带。"""
    return 'mise run fetch_python_embed'


def locate(anchor=local_root.REPO_ROOT):
    """（归档路径 或 None, 为什么, 候选表）；不抛。"""
    cands = archive_candidates(anchor)
    explicit = os.environ.get(FILE_ENV)
    if explicit:
        path = os.path.abspath(explicit)
        if os.path.isfile(path):
            return path, None, cands
        return None, ("$%s points at a file that does not exist: %s (an explicit value is authoritative and never falls back to any automatic candidate)"
                      % (FILE_ENV, path)), cands
    for _label, path in cands:
        if os.path.isfile(path):
            return path, None, cands
    return None, "this machine does not have the archive", cands


def require(anchor=local_root.REPO_ROOT):
    """定位并判在不在；本平台返回前缀，Windows 返回归档。"""
    if not IS_WINDOWS:
        prefix, why, cands = locate_prefix(anchor)
        if prefix is not None:
            return prefix
        message = ("[SKIP] packaging needs a CPython %s prefix to ship as the runtime of the package, and this machine has none.\n"
                   "  reason: %s\n  candidates searched: %s\n"
                   "  how to get one: mise install (the pinned series comes from tools/runtime/verify_python_pin.py), or point $%s at a prefix"
                   % (SERIES, why, "; ".join("%s -> %s" % (label, path) for label, path in cands), PREFIX_ENV))
        if os.environ.get(PREFIX_ENV):
            raise PythonEmbedBroken(message)
        raise PythonEmbedUnavailable(message)
    path, why, cands = locate(anchor)
    if path is not None:
        return path
    detail = ("%s\n  candidates searched (in lookup order): %s\n  fetch back with: %s\n  official address: %s"
              % (why, render_candidates(cands), fetch_command(), URL))
    if os.environ.get(FILE_ENV):
        raise PythonEmbedBroken("CPython embeddable archive: %s" % detail)
    raise PythonEmbedUnavailable(
        "[SKIP] the CPython embeddable archive (pin %s) is not on this machine -- it is a (b)-class toolchain item, "
        "a clean clone is supposed to be green.\n  %s" % (SHIPPED_VERSION, detail))


sha256_file = hashing.sha256_file


def archive_members(path):
    with zipfile.ZipFile(path) as archive:
        return sorted(archive.namelist())


def missing_members(members):
    have = set()
    for name in members:
        have.add(name.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1])
    wanted = [dll_name(), "python3.dll", pth_name(), zip_name(), "LICENSE.txt"]
    return [name for name in wanted if name not in have]


def check_prefix(prefix):
    """这份前缀能不能当包的运行时；-> (rc, 行)。"""
    if not os.path.isdir(prefix):
        return 1, ["[FAIL] the CPython prefix to ship was not found: %s (a (b)-class toolchain item: mise install "
                   "brings it, tools/runtime/verify_python_pin.py pins the series)" % prefix]
    stdlib = stdlib_dir_name(prefix)
    if not stdlib:
        return 1, ["[FAIL] %s holds no lib/pythonX.Y/os.py for the pinned series %s, so it cannot be the home of the "
                   "package's runtime (that is exactly what the product looks for, see src/runtime/runtime_home.cpp)"
                   % (prefix, SERIES)]
    libpython = prefix_libpython(prefix)
    if not libpython:
        return 1, ["[FAIL] %s has no libpython%s.so.* in lib/ -- the exe imports it, so a package made from this prefix "
                   "would not start" % (prefix, SERIES)]
    rc, lines = pin.check(root=prefix, quiet=True)
    if rc != 0:
        return 1, lines
    version = version_from_details(details(prefix)) or stdlib
    lines.append("[OK] the CPython prefix to ship is sound: %s" % prefix)
    lines.append("[INFO]   %s (series %s, pinned by tools/runtime/verify_python_pin.py) stdlib=lib/%s libpython=%s"
                 % (version, SERIES, stdlib, os.path.basename(libpython)))
    return 0, lines


def check_archive(path, expect_sha256=PUBLISHED_SHA256, expect_size=PUBLISHED_SIZE):
    """-> (rc, 行)，只判归档本身；本平台改走 check_prefix。"""
    if not IS_WINDOWS:
        return check_prefix(path)
    if not os.path.isfile(path):
        return 1, ["[FAIL] the CPython embeddable archive was not found: %s (the copy we ship is %s; fetch back with: %s)"
                   % (path, SHIPPED_VERSION, fetch_command())]
    size = os.path.getsize(path)
    digest = sha256_file(path)
    if size != expect_size or digest != expect_sha256:
        return 1, [
            "[FAIL] the CPython embeddable archive is not the copy we ship (the hash / size does not match): %s" % path,
            "[FAIL]   found: %d bytes sha256=%s" % (size, digest),
            "[FAIL]   expected: %d bytes sha256=%s (from %s; the copy we ship is %s)"
            % (expect_size, expect_sha256, RELEASE_PAGE, SHIPPED_VERSION),
            "[FAIL]   different bytes mean it is **another** package and the build must not continue (this is not a version-number-looks-the-same issue)"]
    if series_of(SHIPPED_VERSION) != SERIES:
        return 1, ["[FAIL] the copy we ship (%s) is not in the pinned series (%s): %s"
                   % (SHIPPED_VERSION, SERIES, path)]
    try:
        members = archive_members(path)
    except (zipfile.BadZipFile, OSError) as exc:
        return 1, ["[FAIL] this is not a readable zip (%s): %s" % (exc, path)]
    absent = missing_members(members)
    if absent:
        return 1, ["[FAIL] the archive is missing a required member: %s (%s; %d members)"
                   % (", ".join(absent), path, len(members))]
    lines = ["[OK] CPython embeddable archive pin OK: %s" % path,
             "[INFO]   %d bytes (published %d) sha256=%s" % (size, PUBLISHED_SIZE, digest),
             "[INFO]   published source: %s" % RELEASE_PAGE,
             "[INFO]   %d members (the baseline measured on this machine is %d)" % (len(members), MEASURED_MEMBERS),
             "[INFO]   the copy we ship: %s (archive name %s); the compatibility pin series %s (from "
             "tools/runtime/verify_python_pin.py)" % (SHIPPED_VERSION, ARCHIVE_NAME, SERIES)]
    return 0, lines


def _ps_quote(path):
    """把路径写成 PowerShell 单引号字符串（里面的单引号写两遍）。"""
    return "'" + os.path.abspath(path).replace("'", "''") + "'"


def dll_file_version(path):
    """用 PowerShell 读 DLL 的 VERSIONINFO FileVersion，不自己解析 PE；读不到返回 None。"""
    if not os.path.isfile(path):
        return None
    script = "(Get-Item -LiteralPath %s).VersionInfo.FileVersion" % _ps_quote(path)
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=180)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip() or None


def check_dll_version(dll_dir, expect=None):
    """DLL 自称的完整版本与 pin 的系列对账；-> (rc, 行)。文件名由 pin 算，不由期望值算。"""
    seq = SERIES
    expect = expect if expect is not None else SERIES
    compact = abi_compact()
    dll = os.path.join(dll_dir, "python%s.dll" % compact)
    if not os.path.isfile(dll):
        return 1, ["[FAIL] %s has no python%s.dll (the pinned ABI is %s)" % (dll_dir, compact, abi())]
    reported = dll_file_version(dll)
    if reported is None:
        return 1, ["[FAIL] cannot read the VERSIONINFO FileVersion of %s (the independent reading that says which version it claims to be"
                   "is not available)" % dll]
    fields = reported.split(".")
    found = ".".join(fields[:3]) if len(fields) >= 3 else reported
    if series_of(found) != series_of(expect):
        return 1, ["[FAIL] the runtime series does not match the pin (reconciled across **two independent sources**):",
                   "[FAIL]   %s claims to be: %s (the first three fields = %s, series %s)"
                   % (dll_name(), reported, found, series_of(found)),
                   "[FAIL]   the series the pin (tools/runtime/verify_python_pin.py) expects: %s (it is given %s)"
                   % (SERIES, expect),
                   "[FAIL]   the copy we ship: %s (%s; moving the patch inside one series is allowed, moving the series is not)"
                   % (SHIPPED_VERSION, ARCHIVE_NAME),
                   "[FAIL]   the ABI in the file name comes from the pinned series (%s), so python%s.dll is the one looked for" % (seq, compact),
                   "[FAIL]   file: %s" % dll]
    return 0, ["[OK] the runtime series reconciliation is OK: %s claims %s (series %s) == the pinned series %s (file %s)"
               % (os.path.basename(dll), reported, series_of(found), series_of(expect), dll)]


def check_stdlib_layout(python_dir, lines=None):
    """检查 ._pth 的行与标准库 zip；lines 缺省是解包那一份的行，包里多一行 site-packages。"""
    required = pth_required_lines() if lines is None else tuple(lines)
    compact = abi_compact()
    pth = os.path.join(python_dir, "python%s._pth" % compact)
    if not os.path.isfile(pth):
        return 1, ["[FAIL] %s has no python%s._pth: the isolation is written into it, and without it there is no"
                   "independence from the registry" % (python_dir, compact)]
    with open(pth, "r", encoding="utf-8", errors="replace") as handle:
        body = [line.strip() for line in handle.read().splitlines()
                if line.strip() and not line.strip().startswith("#")]
    absent = [line for line in required if line not in body]
    if absent:
        return 1, ["[FAIL] %s is missing these lines: %s (what it actually has is %r) -- the standard library search path is written on these lines"
                   % (pth, ", ".join(absent), body)]
    if not os.path.isfile(os.path.join(python_dir, zip_name())):
        return 1, ["[FAIL] %s has no %s (the standard library)" % (python_dir, zip_name())]
    return 0, ["[OK] every required line is in %s: %r (the standard library %s is there too)"
               % (os.path.basename(pth), body, zip_name())]


def check_extracted(root, expect=None):
    """对平铺的那份运行时对账；包内布局另用 check_package_runtime。"""
    rc, lines = check_dll_version(root, expect)
    if rc != 0:
        return rc, lines
    rc, more = check_stdlib_layout(root)
    return rc, lines + more


def check_pth(package_root, base="", lines=None):
    """某一份 ._pth：它的行必须是同一串搜索路径渲染出来的那份，标准库 zip 也要在。

    lines 只给反证用；正常链路从 package_search_path() 渲染，手写第二份就是第二个来源。
    """
    path = pth_path(package_root, base)
    if not os.path.isfile(path):
        return 1, ["[FAIL] the package has no %s: CPython reads the ._pth beside the python3XX.dll it loaded, and the "
                   "package's two runtime DLLs sit at the package root -- without that file the search path is guessed "
                   "from landmarks, a Lib/ next to the exe wins over the zip, and then not even encodings imports"
                   % os.path.relpath(path, package_root).replace(os.sep, "/")]
    required = pth_lines(package_root, base) if lines is None else tuple(lines)
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        body = [line.strip() for line in handle.read().splitlines() if line.strip()]
    absent = [line for line in required if line not in body]
    if absent:
        return 1, ["[FAIL] %s is missing these lines: %s (what is there now is %r) -- both ._pth files are rendered "
                   "from python_embed.package_search_path(), and the interpreter finds its standard library and its "
                   "modules only through these lines" % (path, ", ".join(absent), body)]
    stdlib = os.path.join(package_root, PYTHON_DIR_NAME, zip_name())
    if not os.path.isfile(stdlib):
        return 1, ["[FAIL] %s has no %s/%s (the standard library)" % (package_root, PYTHON_DIR_NAME, zip_name())]
    return 0, ["[OK] %s carries the one search path: %r (the standard library %s is there too)"
               % (os.path.relpath(path, package_root).replace(os.sep, "/"), body, zip_name())]


def check_package_runtime(package_root, expect=None):
    """检查包内布局：DLL 在包根，标准库与 ._pth 在 python/。"""
    if not IS_WINDOWS:
        lines = []
        for rel in package_runtime_paths():
            if not os.path.isfile(os.path.join(package_root, rel.replace("/", os.sep))):
                lines.append("[FAIL] the package is missing a piece of its runtime: %s (the layout rule lives in "
                             "package_runtime_paths)" % rel)
        if lines:
            return 1, lines
        return 0, ["[OK] the runtime is laid out the one way there is: %s under %s/ (the product finds it because "
                   "the home is <exe dir>/python)"
                   % (", ".join(package_runtime_paths()), PYTHON_DIR_NAME)]
    rc, lines = check_dll_version(package_root, expect)
    if rc != 0:
        return rc, lines
    for base in PTH_BASES:
        rc, more = check_pth(package_root, base)
        lines += more
        if rc != 0:
            return rc, lines
    return 0, lines


def check_extracted_version(root, expect):
    """换期望值的入口，只给反证用；不动模块级 pin。"""
    return check_extracted(root, expect=expect)


def unpack(archive, dest):
    """把归档原样解到 dest；返回成员名列表。"""
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        members = sorted(handle.namelist())
        for name in members:
            handle.extract(name, dest)
    return members


def stdlib_dropped(name):
    """标准库里这个名字（目录/文件）是否不进包；按 STDLIB_DROPPED 通配匹配。"""
    return any(fnmatch.fnmatchcase(name, pattern) for pattern, _why in STDLIB_DROPPED)


def stage_prefix_runtime(package_root, prefix, python_dir_name=PYTHON_DIR_NAME):
    """把一个 CPython 前缀按包内布局收进 python/；-> (包根相对路径, python/ 相对路径)。"""
    stdlib_name = stdlib_dir_name(prefix)
    libpython = prefix_libpython(prefix)
    if not stdlib_name or not libpython:
        raise PythonEmbedBroken("this is not a CPython %s prefix: %s (no lib/pythonX.Y/os.py or no libpython)"
                                % (SERIES, prefix))
    python_dir = os.path.join(package_root, python_dir_name)
    lib_dir = os.path.join(python_dir, "lib")
    os.makedirs(lib_dir, exist_ok=True)
    shutil.copyfile(libpython, os.path.join(lib_dir, os.path.basename(libpython)))
    in_python = [os.path.join(python_dir_name, "lib", os.path.basename(libpython)).replace(os.sep, "/")]
    source_stdlib = os.path.join(prefix, "lib", stdlib_name)
    target_stdlib = os.path.join(lib_dir, stdlib_name)
    for dirpath, dirnames, filenames in os.walk(source_stdlib):
        dirnames[:] = sorted(name for name in dirnames if not stdlib_dropped(name))
        rel_dir = os.path.relpath(dirpath, source_stdlib)
        target_dir = target_stdlib if rel_dir == "." else os.path.join(target_stdlib, rel_dir)
        os.makedirs(target_dir, exist_ok=True)
        for name in sorted(filenames):
            source = os.path.join(dirpath, name)
            if stdlib_dropped(name) or not os.path.isfile(source) or os.path.islink(source):
                continue
            shutil.copyfile(source, os.path.join(target_dir, name))
            rel = os.path.join(python_dir_name, "lib", stdlib_name, rel_dir if rel_dir != "." else "", name)
            in_python.append(rel.replace(os.sep, "/"))
    license_source = os.path.join(source_stdlib, "LICENSE.txt")
    if not os.path.isfile(license_source):
        raise PythonEmbedBroken("%s has no LICENSE.txt -- keeping it is a condition of PSF-2.0" % source_stdlib)
    shutil.copyfile(license_source, os.path.join(python_dir, "LICENSE.txt"))
    in_python.append(os.path.join(python_dir_name, "LICENSE.txt").replace(os.sep, "/"))
    return [], sorted(in_python)


def stage_runtime(package_root, archive, python_dir_name=PYTHON_DIR_NAME):
    """把运行时按包内布局放好；-> (包根相对路径, python/ 相对路径)。"""
    if not IS_WINDOWS:
        return stage_prefix_runtime(package_root, archive, python_dir_name)
    tmp = package_root + ".unpack"
    shutil.rmtree(tmp, ignore_errors=True)
    members = unpack(archive, tmp)
    python_dir = os.path.join(package_root, python_dir_name)
    os.makedirs(python_dir, exist_ok=True)
    at_root, in_python = [], []
    for name in members:
        flat = name.replace("\\", "/")
        if "/" in flat.strip("/"):
            shutil.rmtree(tmp, ignore_errors=True)
            raise PythonEmbedBroken("the archive has a directory member (%s) -- the official embeddable package is flat, "
                                    "and this implementation has written no rule for that" % name)
        source = os.path.join(tmp, name)
        if not os.path.isfile(source):
            continue
        if flat in exe_root_members():
            target = os.path.join(package_root, flat)
            at_root.append(flat)
        else:
            target = os.path.join(python_dir, flat)
            in_python.append(os.path.join(python_dir_name, flat))
        shutil.copyfile(source, target)
    shutil.rmtree(tmp, ignore_errors=True)
    at_root.append(pth_name())
    write_pth_files(package_root)
    in_python.append(write_sitecustomize(package_root))
    return sorted(at_root), sorted(in_python)


def write_sitecustomize(package_root):
    """写 site 阶段那一段：包根的 DLL 只在这之后才进得了 stub 的加载器。"""
    path = os.path.join(package_root, PYTHON_DIR_NAME, SITECUSTOMIZE_NAME)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SITECUSTOMIZE_TEXT)
    return os.path.relpath(path, package_root).replace(os.sep, "/")


def write_pth_files(package_root):
    """两份 ._pth 都从同一串搜索路径写出来（不手抄第二份），并把 site-packages 目录建出来。"""
    written = []
    for base in PTH_BASES:
        path = pth_path(package_root, base)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(pth_lines(package_root, base)) + "\n")
        written.append(os.path.relpath(path, package_root).replace(os.sep, "/"))
    os.makedirs(os.path.join(package_root, PYTHON_DIR_NAME, *SITE_PACKAGES_REL.split("/")), exist_ok=True)
    return written


def license_member(source):
    """随包 CPython 许可文字在来源里的相对位置，没有就 None。"""
    if IS_WINDOWS:
        members = archive_members(source)
        return "LICENSE.txt" if "LICENSE.txt" in members else None
    rel = "lib/python%s/LICENSE.txt" % SERIES
    return rel if os.path.isfile(os.path.join(source, rel.replace("/", os.sep))) else None


def fetch(archive, timeout=900):
    """下载归档并校验；本平台没有要下载的东西。"""
    if not IS_WINDOWS:
        return 0, ["[INFO] there is nothing to fetch on this platform: the runtime is the pinned CPython prefix that "
                   "the build already links against (tools/runtime/verify_python_pin.py names the series; mise install brings it)"
                   " -- the archive this command fetches only exists for Windows"]
    os.makedirs(os.path.dirname(archive), exist_ok=True)
    partial = archive + ".part"
    if os.path.exists(partial):
        os.remove(partial)
    proc = subprocess.run(["curl", "-L", "--fail", "--silent", "--show-error",
                           "-o", partial, URL],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout)
    if proc.returncode != 0:
        if os.path.exists(partial):
            os.remove(partial)
        return 1, ["[FAIL] the download failed (curl rc=%d): %s" % (proc.returncode, URL),
                   "[FAIL]   %s" % ((proc.stderr or "").strip() or "(no output)")]
    # 校验通过才落成正式文件名，半个或坏的归档不许占名字。
    rc, lines = check_archive(partial)
    if rc != 0:
        os.remove(partial)
        return rc, lines + ["[FAIL] the downloaded file did not pass the check and was discarded (%s)" % partial]
    if os.path.exists(archive):
        os.remove(archive)
    os.replace(partial, archive)
    return 0, ["[OK] the download finished: %s" % URL] + lines


def default_archive():
    """--fetch 的落点：目录级显式覆盖优先，否则仓库根目录的 .local/embed。"""
    resolved = local_root.site(SUB)
    directory = resolved.root or resolved.override or local_root.default_path(SUB)
    return os.path.join(directory, ARCHIVE_NAME)


def prefix_self_test(archive=None):
    import tempfile
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag + ("; " + extra if extra else ""))

    if archive is None:
        try:
            archive = require()
        except (PythonEmbedUnavailable, PythonEmbedBroken) as exc:
            print(str(exc))
            return 4
    print("=== positive control: the prefix this build uses has to be green ===")
    rc, lines = check_prefix(archive)
    note(rc == 0, "the prefix to ship (rc=%d)" % rc, " | ".join(lines))
    print("=== counter-evidence 1: a directory that is not a prefix => red, naming what is missing ===")
    with tempfile.TemporaryDirectory(prefix="mmdm-prefix-selftest-") as tmp:
        os.makedirs(os.path.join(tmp, "lib", "python%s" % SERIES))
        rc, lines = check_prefix(tmp)
        note(rc == 1 and "os.py" in " ".join(lines),
             "a directory with an empty lib/pythonX.Y => red and named (rc=%d)" % rc, " | ".join(lines))
        print("=== counter-evidence 2: a prefix with the stdlib but no libpython => red ===")
        open(os.path.join(tmp, "lib", "python%s" % SERIES, "os.py"), "w").close()
        rc, lines = check_prefix(tmp)
        note(rc == 1 and "libpython" in " ".join(lines),
             "no libpython => red and named (rc=%d)" % rc, " | ".join(lines))
    if failures:
        print("[FAIL] %d self-proofs do not hold:" % len(failures))
        for item in failures:
            print("[FAIL]   " + item)
        return 1
    print("[OK] self-proof: the positive control and both counter-evidence cases hold")
    return 0


def self_test(archive=None):
    import tempfile
    if not IS_WINDOWS:
        return prefix_self_test(archive)
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag + ("; " + extra if extra else ""))

    if archive is None:
        try:
            archive = require()
        except (PythonEmbedUnavailable, PythonEmbedBroken) as exc:
            print(str(exc))
            return 4

    def expect(tag, want_rc, path, **kwargs):
        rc, lines = check_archive(path, **kwargs)
        note(rc == want_rc, "%s (rc=%d, expected %d)" % (tag, rc, want_rc),
             " | ".join(lines) if rc != want_rc else lines[0])

    print("=== positive control: the real archive has to be green ===")
    expect("the real archive", 0, archive)
    print("=== counter-evidence 1: change one character of the expected hash => red, naming both hashes ===")
    expect("wrong hash", 1, archive, expect_sha256="0" * 64)
    print("=== counter-evidence 2: change the expected size by one byte => red ===")
    expect("wrong size", 1, archive, expect_size=PUBLISHED_SIZE + 1)
    print("=== counter-evidence 3: the archive is absent => red, naming the paths and the fetch-back command ===")
    rc_missing, lines_missing = check_archive(archive + ".no-such-file")
    note(rc_missing == 1 and "mise run fetch_python_embed" in "\n".join(lines_missing),
         "the archive does not exist (rc=%d, and the reason carries the fetch-back command)" % rc_missing, lines_missing[0])

    #: 反证用的另一个系列，选真实存在的邻居 ABI。
    wrong_series = "3.13" if SERIES != "3.13" else "3.12"
    with tempfile.TemporaryDirectory(prefix="mmdm-embed-selftest-") as tmp:
        unpack(archive, tmp)
        print("=== counter-evidence 4: swap the runtime series => the reconciliation against the pinned series goes red ===")
        rc_real, lines_real = check_extracted(tmp)
        note(rc_real == 0, "positive control of counter-evidence 4: the unpacked one has to be green (rc=%d)" % rc_real,
             lines_real[0] if lines_real else "")
        rc_bad, lines_bad = check_extracted_version(tmp, wrong_series)
        blob_bad = "\n".join(lines_bad)
        note(rc_bad == 1 and wrong_series in blob_bad and SERIES in blob_bad
             and SHIPPED_VERSION in blob_bad,
             "counter-evidence of counter-evidence 4: the expected series becomes %s => red, naming at once the full version the DLL claims, the expected series, "
             "the pinned series and the copy we ship" % wrong_series, blob_bad)
        print("=== counter-evidence 4c: another patch inside the same series => **let through** (the patch is a fact, not a criterion) ===")
        rc_patch, lines_patch = check_extracted_version(tmp, SERIES + ".5")
        note(rc_patch == 0, "counter-evidence 4c: expect %s.5 (another patch in the same series) => it has to be green (rc=%d)"
             % (SERIES, rc_patch), (lines_patch[0] if lines_patch else ""))
        print("=== counter-evidence 4b: rename python%s.dll => red, naming which one is missing ===" % abi_compact())
        dll_path = os.path.join(tmp, dll_name())
        renamed = os.path.join(tmp, "python313.dll")
        os.replace(dll_path, renamed)
        rc_ren, lines_ren = check_extracted(tmp)
        note(rc_ren == 1 and dll_name() in "\n".join(lines_ren),
             "counter-evidence 4b: %s -> python313.dll => red and named (rc=%d)" % (dll_name(), rc_ren),
             lines_ren[0] if lines_ren else "")
        os.replace(renamed, dll_path)
        rc_ren_back, _lines = check_extracted(tmp)
        note(rc_ren_back == 0, "counter-evidence 4b has to turn green once restored (rc=%d)" % rc_ren_back)
        print("=== counter-evidence 5: pull a line out of ._pth => red (the standard library search path is written on it) ===")
        pth = os.path.join(tmp, pth_name())
        with open(pth, "r", encoding="utf-8", errors="replace") as handle:
            saved = handle.read()
        with open(pth, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# nothing\n")
        rc_pth, lines_pth = check_extracted(tmp)
        note(rc_pth == 1, "counter-evidence 5: pull a line out of ._pth => red (rc=%d)" % rc_pth,
             lines_pth[0] if lines_pth else "")
        with open(pth, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(saved)
        rc_back, _lines_back = check_extracted(tmp)
        note(rc_back == 0, "counter-evidence 5 has to turn green once restored (rc=%d)" % rc_back)

    print("=== counter-evidence 6: explicitly point at an archive that does not exist => **red** (not a skip) ===")
    saved_env = os.environ.get(FILE_ENV)
    os.environ[FILE_ENV] = os.path.join(_HERE, "no-such-embed.zip")
    try:
        try:
            require()
            note(False, "counter-evidence 6: no exception was raised when an explicit missing file was given")
        except PythonEmbedBroken as exc:
            note(True, "counter-evidence 6: it raised PythonEmbedBroken (red)", str(exc).splitlines()[0])
        except PythonEmbedUnavailable as exc:
            note(False, "counter-evidence 6: it degraded into a skip (it should be red)", str(exc).splitlines()[0])
    finally:
        if saved_env is None:
            os.environ.pop(FILE_ENV, None)
        else:
            os.environ[FILE_ENV] = saved_env

    if failures:
        print("[FAIL] %d self-proofs do not hold:" % len(failures))
        for item in failures:
            print("[FAIL]   " + item)
        return 1
    print("[OK] self-proof: the positive control and all 7 counter-evidence cases hold")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="locating and checking the official embeddable CPython package (the copy we ship is %s, the pinned series is %s)"
                    % (SHIPPED_VERSION, SERIES))
    parser.add_argument("--archive", default=None, help="the archive to check (default: found through the .local/embed candidates)")
    parser.add_argument("--fetch", action="store_true", help="download into .local/embed/ and check it")
    parser.add_argument("--print-pin", action="store_true",
                        help="only print the version of the copy we ship (a fact) and exit")
    parser.add_argument("--print-info", action="store_true", help="print the candidate table and the verdict (never goes red)")
    parser.add_argument("--verify-extracted", default=None, metavar="DIR",
                        help="check the runtime unpacked on disk (reconciled across two independent readings)")
    parser.add_argument("--expect-sha256", default=PUBLISHED_SHA256, help="only for counter-evidence")
    parser.add_argument("--expect-size", type=int, default=PUBLISHED_SIZE, help="only for counter-evidence")
    parser.add_argument("--self-test", action="store_true", help="positive control plus every counter-evidence case")
    args = parser.parse_args(argv)

    if args.print_pin:
        print(SHIPPED_VERSION)
        return 0
    if args.self_test:
        return self_test(args.archive)
    if args.print_info:
        print("[INFO] the copy we ship (a fact): %s" % SHIPPED_VERSION)
        print("[INFO] the compatibility pin (the series, single source = tools/runtime/verify_python_pin.py): %s" % SERIES)
        print("[INFO] where the runtime comes from on this platform: %s" % RUNTIME_SOURCE)
        if IS_WINDOWS:
            print("[INFO] archive name: %s (its identity = the sha256 below)" % ARCHIVE_NAME)
            print("[INFO] official address: %s" % URL)
            print("[INFO] the release page the hash comes from: %s" % RELEASE_PAGE)
        print("[INFO] fetch command: %s" % fetch_command())
        path, why, cands = locate() if IS_WINDOWS else locate_prefix()
        for label, candidate in cands:
            print("[%s] %s -> %s" % ("OK" if os.path.isfile(candidate) else "  ", label, candidate))
        print("[INFO] verdict: %s" % (path or why))
        return 0
    if args.fetch:
        archive = args.archive or default_archive()
        rc, lines = fetch(archive)
        for line in lines:
            print(line)
        return rc
    if args.verify_extracted:
        rc, lines = check_extracted(args.verify_extracted)
        for line in lines:
            print(line)
        return rc
    archive = os.path.abspath(args.archive) if args.archive else None
    if archive is None:
        try:
            archive = require()
        except (PythonEmbedUnavailable, PythonEmbedBroken) as exc:
            print(str(exc))
            return 4
    rc, lines = check_archive(archive, expect_sha256=args.expect_sha256, expect_size=args.expect_size)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
