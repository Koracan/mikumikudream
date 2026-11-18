#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钉死的官方 Windows embeddable CPython 包（票 02）。

## 这是什么

便携包里那份 CPython 运行时**不是**本机安装的那一份（那是 402 MB 的前缀，而且装在开发机上），
而是**官方为嵌入而做**的 Windows embeddable package。本文件是它在**这一侧的唯一定位与校验实现**。
这里住着**两件必须分开的事**：

  * **兼容性 pin = 系列**（major.minor）。来源只有一处：`tools/verify_python_pin.py` 的
    `PIN_SERIES`（configure 阶段硬红）。本文件**不抄**那个字面量 —— 抄一份就会漂；文件名的
    ABI（`python3XX.*` 里那个 `XX`）也由它算出来。同一系列里换 patch **不改变判据**。
  * **我们随附的是哪一份 = 事实**：`SHIPPED_VERSION` + `PUBLISHED_SHA256`。那份归档的身份是
    它自己的哈希（版本号只是它的可读名字），所以这一条是事实、不是 pin。
  * 哈希从哪来：**python.org 官方发布页上公布的 sha256**（见 PUBLISHED_SHA256 的注释，带 URL 与
    日期）。这是**独立来源**：文件自己的哈希当然等于它自己，那种「对账」是自证不算证据。
  * 落在哪：`.dsh/embed/` —— 按 `docs/agents/dsh-layout.md` 属 **(b) 第三方、不能入库**
    （12 MB 的官方归档不该进 git），缺失时**响亮 skip**（原因 + 找过的全部候选 + 取回命令）。

## 包本身是权威（我们只搬运，不加工）

官方 embeddable 的隔离性来自它自己的布局，本文件保持它原样：

  * `python3XX.dll` / `python3.dll` 必须**改放到 exe 旁边**（包根）—— 这两个是 exe 的
    **导入项**，Windows 的加载器不会去子目录里找它们；而且 `/DELAYLOAD` 走不通（实测
    LNK1194：CPython 的 C-API 里有 `__imp_PyExc_*` 这类**数据**导入，延迟加载只覆盖函数）。
    理由写在 `src/cli/CMakeLists.txt`。
  * 其余一切（`python3XX.zip` 标准库、`python3XX._pth`、`*.pyd`、它自带的
    那几个 DLL、**`LICENSE.txt`**）留在 `python/` 里 —— `._pth` 的相对行按**它
    自己所在目录**解析，所以 `python3XX.zip` 与 `.` 两行指向的仍然是 `python/`。
  * `LICENSE.txt` 必须留 ：PSF-2.0 的条件就是保留许可与版权声明（票 02 的明确要求）。
  * 它自带的 `vcruntime140*.dll` **不删**：CRT 全包只能剩一份（同名不同副本不可能都加载），
    去重由 `tools/deploy_crt.py` 按「版本更新的那一份」判，判据只有那一处。

## 用法

    <python> tools/python_embed.py --print-pin                  # 只打印版本，不碰盘
    <python> tools/python_embed.py                             # 校验 .dsh/embed 里那份
    <python> tools/python_embed.py --archive <zip>             # 校验指定的一份
    <python> tools/python_embed.py --fetch                     # 下载（落 .dsh/embed）+ 校验
    <python> tools/python_embed.py --verify-extracted <dir>    # 盘上解出来的那份：版本对账
    <python> tools/python_embed.py --print-info                # 候选表与结论（不判红）
    <python> tools/python_embed.py --self-test                 # 正控 + 每条反证（不需要网络）

退出码：0 = 通过；1 = 校验未通过（打印每一条 [FAIL]）；3 = 用法/参数错；
        4 = 本机没有这份资源（**响亮 skip** 那条路：原因 + 全部候选 + 取回命令）。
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
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import dsh_root                  # noqa: E402 —— .dsh/ 寻址的**唯一**实现
import verify_python_pin as pin  # noqa: E402 —— pin 的**唯一**来源

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节）

# ============================ 这个平台上的运行时来源 ============================
#
# Windows 上有一份**官方为嵌入而做**的归档，它的身份是那个 sha256（上面那几格）。
# Linux 上没有这种东西：CPython 不发布 "embeddable" 包，发行版给的解释器又不是我们链接的那一份。
# 那个平台上**唯一**说得通的一份是：这份构建链自己用的那个前缀（$MMDM_PYTHON_ROOT，mise 钉住的那一份，
# 由 tools/verify_python_pin.py 判系列）。它的身份是它自己的 build-details.json 与那几枚文件的字节，
# 所以下面这一段是"同一个问题在这个平台上的答案"，不是另一套判据。

IS_WINDOWS = os.name == "nt"
#: 运行时的来源形态（写进清单，读的人不必猜这份包里的 python/ 是怎么来的）。
RUNTIME_SOURCE = "embeddable-archive" if IS_WINDOWS else "pinned-prefix"
PREFIX_ENV = "MMDM_PYTHON_ROOT"


def candidate_prefixes():
    """本机候选的 CPython 前缀（顺序 = 查找顺序）。

    第一优先是 $MMDM_PYTHON_ROOT（mise 给的那个，构建就是拿它链的）；没有它就用这个脚本自己的
    解释器所在的那个前缀（有人不走 mise、直接 `python tools/pack_portable.py` 时就是这条路）。
    """
    found = []
    declared = os.environ.get(PREFIX_ENV)
    if declared:
        found.append(("$%s (given explicitly)" % PREFIX_ENV, os.path.abspath(declared)))
    found.append(("the prefix of the interpreter this script runs on", os.path.abspath(sys.base_prefix)))
    return found


def details(prefix):
    """<prefix>/lib/pythonX.Y/build-details.json -> dict 或 None（这个平台上前缀自我声明的那一份事实）。"""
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
    """build-details.json 里那个完整版本（3.14.10）；读不出来就是 None。"""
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



# ============================ 钉死值（改这里就是改「接受什么」） ============================

#: 兼容性 pin = **系列**（major.minor）。**不写字面量**：tools/verify_python_pin.py 是唯一来源。
SERIES = pin.PIN_SERIES
#: 事实 我们**随附**的这一份官方 embeddable 归档是哪个版本。它不是 pin：那份归档的身份是下面
#: 的 PUBLISHED_SHA256（版本号只是它的可读名字），判据只比系列。
SHIPPED_VERSION = _shipped_version()
#: 包的形状：官方只出 amd64 / arm64 / win32 三种，我们只要 amd64（窗口与 exe 都是 x64）。
ARCHIVE_NAME = "python-%s-embed-amd64.zip" % SHIPPED_VERSION if IS_WINDOWS else ""
#: 取回地址（--fetch 用；也是 skip 理由里点名的那一条）。
URL = "https://www.python.org/ftp/python/%s/%s" % (SHIPPED_VERSION, ARCHIVE_NAME) if IS_WINDOWS else ""
#: 发布页 —— PUBLISHED_SHA256 就是从它的下载表里读到的（表里「Windows embeddable package (64-bit)」
#: 那一行的 checksum 列）。写上它，下一个人才能**自己重读一遍**，而不是信这个文件里的一句话。
RELEASE_PAGE = ("https://www.python.org/downloads/release/python-%s/" % SHIPPED_VERSION.replace(".", "")
                if IS_WINDOWS else "")

#: 独立来源的哈希 2026-09-30 从 RELEASE_PAGE 的下载表读到的 sha256（那页把它拆成四段、
#: 中间夹 <wbr> 显示，拼起来就是下面这一串）。同一串也在 2026-09-30 从 python.org 的 FTP 上重新
#: 下载后本地算过 sha256（两次独立取得、值相同），文件大小也与那一行公布的 12.0 MB 相符。
PUBLISHED_SHA256 = "df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c"
PUBLISHED_SIZE = 12570832
#: 归档成员数（实测 2026-09-30）：36 个。**只做提示**，判据用的是「必需成员在不在」——
#: 官方多放一个文件不该让我们的构建变红（那是官方的事，不是我们的）。
MEASURED_MEMBERS = 36

#: .dsh/ 下的子路径（与 dsh_root.SUB_EMBED 同一份）。
SUB = dsh_root.SUB_EMBED
#: 文件级显式覆盖（与 $MMDM_TDA_MIKU / $MMDM_LAMB_FILE 同一形状）。
FILE_ENV = "MMDM_PYTHON_EMBED_ZIP"

#: 系列判据的唯一实现（`3.14.6` -> `3.14`）：与 pin 用**同一份**，不许在这里再写一遍。
series_of = pin.series_of

def abi():
    """pin 的系列（major.minor），就是 python3XX.* 里那个 XX。

    刻意不在这里写出版本号：pin 的唯一来源是 tools/verify_python_pin.py，抄一份就多一个会漂的
    副本 —— tests/test_05_python_embed.py 有一条判据专门抓"别处也写了那个字面量"。
    """
    return SERIES


def abi_compact():
    """文件名里的写法：3.14 -> 314。"""
    return abi().replace(".", "")


def dll_name():
    return "python%s.dll" % abi_compact()


def pth_name():
    return "python%s._pth" % abi_compact()


def zip_name():
    return "python%s.zip" % abi_compact()


def exe_root_members():
    """必须放到**exe 旁边**的成员（exe 的导入项；加载器不去子目录里找）。"""
    return ("python3.dll", dll_name())


def pth_required_lines():
    """._pth 里必需有的行（官方包给的就是这两行；改它等于把标准库挪走）。"""
    return (zip_name(), ".")


def shared_library_name():
    """这个平台上那份共享库的文件名（CPython 3.12 起叫 libpythonX.Y.so.1.0）。

    名字是**约定**（构建出来的 exe 的导入项里就是它），版本由 pin 的系列算出来。
    """
    return "libpython%s.so.1.0" % SERIES


def package_runtime_paths():
    """包里**必需**的那几样运行时文件（包内相对路径）—— 打包（stage_runtime）与判据共用这一份。

    Windows：两个 DLL 在包根（导入项），标准库与 ._pth 在 python/ 里。
    这个平台：共享库与标准库都在 python/lib/ 下（python/ 就是那个前缀本身：产品在运行时把
    <exe 目录>/python 当 home，见 src/runtime/runtime_home.cpp 的 usable_home）。
    """
    if IS_WINDOWS:
        return tuple(exe_root_members()) + ("%s/%s" % (PYTHON_DIR_NAME, pth_name()),
                                            "%s/%s" % (PYTHON_DIR_NAME, zip_name()),
                                            "%s/LICENSE.txt" % PYTHON_DIR_NAME)
    return ("%s/lib/%s" % (PYTHON_DIR_NAME, shared_library_name()),
            "%s/lib/python%s/os.py" % (PYTHON_DIR_NAME, SERIES),
            "%s/LICENSE.txt" % PYTHON_DIR_NAME)


#: 标准库目录里**不进包**的那些（名字 -> 理由）。按名字整目录 / 整文件地跳过，不按内容猜。
#: __pycache__ 是硬理由：.pyc 里存着**绝对源路径**（编译时那条），而"包里不许有构建机路径"是判据。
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


def locate_prefix(anchor=dsh_root.REPO_ROOT):
    """（前缀 或 None, 为什么, 候选表）。**不抛**（与 locate 同一形状）。"""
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
    """<prefix>/lib 下那个标准库目录的名字（pythonX.Y），拿不到就是空串。

    它同时是"这是不是一个可以当 home 的前缀"的判据（产品那一条用的是 lib/pythonX.Y/os.py，
    见 src/runtime/runtime_home.cpp）—— 两处读的是同一个事实。
    """
    lib = os.path.join(prefix, "lib")
    if not os.path.isdir(lib):
        return ""
    for name in sorted(os.listdir(lib)):
        if name.startswith("python") and os.path.isfile(os.path.join(lib, name, "os.py")):
            if series_of(name[len("python"):]) == SERIES:
                return name
    return ""


def prefix_libpython(prefix):
    """<prefix>/lib 下那份共享库的**真实文件**（跳过 .so 那个链接），没有就是空串。"""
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
    """这份资源不在本机 / 没显式指定就找不到 ⇒ **响亮 skip**（原因 + 全部候选 + 取回命令）。

    为什么是 skip 不是红：按 docs/agents/dsh-layout.md 的 §0.1，它属 (b) 类里的**工具链 / 参照源**。
    干净克隆、没下过这份归档的机器**本来就该绿** —— 能判的都判了，剩下的是**响亮**的「这次没判」。
    """


class PythonEmbedBroken(AssertionError):
    """**显式指定**了却不在 / 坏了 ⇒ **红**（不是 skip）：指定了就是权威，不回落到任何自动候选。"""


# ============================ 定位（唯一实现：tools/dsh_root.py） ============================

def archive_candidates(anchor=dsh_root.REPO_ROOT):
    """找过的**全部**候选，每项是（标签, 绝对路径），顺序 = 查找顺序。

    ① $MMDM_PYTHON_EMBED_ZIP（文件级显式覆盖，**权威**）
    ② $MMDM_EMBED_DIR（目录级显式覆盖）下的 ARCHIVE_NAME
    ③/④/⑤ tools/dsh_root.py 给的（主检出 > anchor > 祖先链）/.dsh/embed/ARCHIVE_NAME
    """
    found = []
    explicit = os.environ.get(FILE_ENV)
    if explicit:
        found.append(("$%s (given explicitly)" % FILE_ENV, os.path.abspath(explicit)))
    for label, path in dsh_root.candidates(SUB, anchor=anchor):
        found.append((label + " (directory)", os.path.join(path, ARCHIVE_NAME)))
    return found


def render_candidates(cands):
    """候选表 -> 一行人话（逐条标存在 / 不存在）。"""
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if os.path.isfile(path) else "(missing)")
                     for label, path in cands)


def fetch_command():
    """取回命令（skip / 红的理由里必须带它）。"""
    return 'mise run fetch_python_embed'


def locate(anchor=dsh_root.REPO_ROOT):
    """（归档路径 或 None, 为什么, 候选表）。**不抛**。

    显式指定了文件却不在 ⇒ why 里带着「环境坏了」，由 require() 判红。
    """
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


def require(anchor=dsh_root.REPO_ROOT):
    """定位 + 判「在不在」：拿到就返回路径；不在就按类抛（**显式指定** ⇒ 红，否则 ⇒ 响亮 skip）。

    这个平台上"那一份"是**这个构建链自己的 CPython 前缀**（见文件头那一段），所以返回的是前缀路径；
    Windows 上返回的是那份归档。
    """
    if not IS_WINDOWS:
        prefix, why, cands = locate_prefix(anchor)
        if prefix is not None:
            return prefix
        message = ("[SKIP] packaging needs a CPython %s prefix to ship as the runtime of the package, and this machine has none.\n"
                   "  reason: %s\n  candidates searched: %s\n"
                   "  how to get one: mise install (the pinned series comes from tools/verify_python_pin.py), or point $%s at a prefix"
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


# ============================ 校验（归档这一层） ============================

sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节）


def archive_members(path):
    with zipfile.ZipFile(path) as archive:
        return sorted(archive.namelist())


def missing_members(members):
    """归档里该有的、却没有的成员（缺一个就是坏包）。"""
    have = set()
    for name in members:
        have.add(name.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1])
    wanted = [dll_name(), "python3.dll", pth_name(), zip_name(), "LICENSE.txt"]
    return [name for name in wanted if name not in have]


def check_prefix(prefix):
    """一份 CPython 前缀能不能当这个包的运行时。-> (rc, [行])。

    三条独立读数：标准库目录（lib/pythonX.Y/os.py 在不在）、那份共享库（libpythonX.Y.so.*）、
    以及**pin 的系列**（tools/verify_python_pin.py 的实现，起一次那个解释器问它自称什么）。
    """
    if not os.path.isdir(prefix):
        return 1, ["[FAIL] the CPython prefix to ship was not found: %s (a (b)-class toolchain item: mise install "
                   "brings it, tools/verify_python_pin.py pins the series)" % prefix]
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
    lines.append("[INFO]   %s (series %s, pinned by tools/verify_python_pin.py) stdlib=lib/%s libpython=%s"
                 % (version, SERIES, stdlib, os.path.basename(libpython)))
    return 0, lines


def check_archive(path, expect_sha256=PUBLISHED_SHA256, expect_size=PUBLISHED_SIZE):
    """->（rc, 要打印的行）。

    rc=0 只表示**归档本身**通过（盘上解出来的那一份另有 check_extracted —— 那是两条不同的判据：
    一条判「拿到的字节对不对」，一条判「解出来之后它自称是什么版本」）。

    **这个平台上没有归档可判**：那份"运行时来源"是一个前缀，判据是 check_prefix（同一个入口，不同形态）。
    """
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
    # 事实与 pin 的交点 我们随附的这一份必须**属于 pin 的那个系列**（3.14.6 属于 3.14）：
    #   这是两条不同的声明之间的唯一一条关系，也是"事实"与"判据"分开之后仍然要判的东西。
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
             "tools/verify_python_pin.py)" % (SHIPPED_VERSION, ARCHIVE_NAME, SERIES)]
    return 0, lines


# ============================ 校验（盘上解出来的那一层） ============================

def _ps_quote(path):
    """PowerShell 单引号字符串（里面的单引号写两遍）。"""
    return "'" + os.path.abspath(path).replace("'", "''") + "'"


def dll_file_version(path):
    """Windows 上读一个 DLL 的 VERSIONINFO FileVersion（**不看名字**，看二进制自己怎么自称）。

    为什么用 PowerShell 而不是自己解析 PE：解析 PE 资源要写一堆字节序代码，而这里是**判据**、不是
    产品代码；PowerShell 是每台 Windows 上都有的、能直接问到答案的东西。读不到返回 None（调用方点名）。
    """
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
    """dll_dir/python3XX.dll 自称的**完整版本** vs pin 的**系列**。->（rc, 行）。

    两条**独立**读数：
      ① **DLL 自己**的 VERSIONINFO（python3XX.dll 的 FileVersion）—— 二进制自称的**完整版本**（事实）；
      ② **pin 的系列**（tools/verify_python_pin.py 的 PIN_SERIES）—— 判据。
    **系列**不同就是红：这正是「换掉运行时版本」那条反证要打的靶子。同一系列里换 patch **放行** ——
    我们随附的是哪一份由归档自己的 sha256 定（check_archive），不由这条判据定。

    「文件叫什么」与「版本是多少」是**两件事**，不许混 
      * 文件名里的 ABI（python3XX.dll）由 **pin 的系列**决定 —— 那是「这一份运行时该长什么样」，
        是**约定**，不是观测结果；
      * 「DLL 自称多少」与「pin 期望哪个系列」才是两个读数。expect 只替换**期望**那一侧的值
        （**只给 --self-test 的反证用**；正常链路一律走 pin）。
      把期望也拿去算文件名的话，反证就退化成「找不到 python00.dll」—— 那是**另一条**判据
      （文件名对不上），「换版本」那条判据根本没被走到（本模块的自证里**实测**踩过这个空转）。
    """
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
                   "[FAIL]   the series the pin (tools/verify_python_pin.py) expects: %s (it is given %s)"
                   % (SERIES, expect),
                   "[FAIL]   the copy we ship: %s (%s; moving the patch inside one series is allowed, moving the series is not)"
                   % (SHIPPED_VERSION, ARCHIVE_NAME),
                   "[FAIL]   the ABI in the file name comes from the pinned series (%s), so python%s.dll is the one looked for" % (seq, compact),
                   "[FAIL]   file: %s" % dll]
    return 0, ["[OK] the runtime series reconciliation is OK: %s claims %s (series %s) == the pinned series %s (file %s)"
               % (os.path.basename(dll), reported, series_of(found), series_of(expect), dll)]


def check_stdlib_layout(python_dir):
    """python_dir 里的 python3XX._pth 与 python3XX.zip（隔离性与标准库）。->（rc, 行）。"""
    compact = abi_compact()
    pth = os.path.join(python_dir, "python%s._pth" % compact)
    if not os.path.isfile(pth):
        return 1, ["[FAIL] %s has no python%s._pth: the isolation is written into it, and without it there is no"
                   "independence from the registry" % (python_dir, compact)]
    with open(pth, "r", encoding="utf-8", errors="replace") as handle:
        body = [line.strip() for line in handle.read().splitlines()
                if line.strip() and not line.strip().startswith("#")]
    absent = [line for line in pth_required_lines() if line not in body]
    if absent:
        return 1, ["[FAIL] %s is missing these lines: %s (what it actually has is %r) -- the standard library search path is written on these lines"
                   % (pth, ", ".join(absent), body)]
    if not os.path.isfile(os.path.join(python_dir, zip_name())):
        return 1, ["[FAIL] %s has no %s (the standard library)" % (python_dir, zip_name())]
    return 0, ["[OK] every required line is in %s: %r (the standard library %s is there too)"
               % (os.path.basename(pth), body, zip_name())]


def check_extracted(root, expect=None):
    """**一份平铺的运行时**（dll 与 pth/zip 在同一个目录里）对账。->（rc, 行）。

    用途：从归档里解出来的那一份（解出来就是平的），以及一切「这一层里什么都有」的检查。
    **包内**不是这个形状（dll 在包根、stdlib 在 python/）⇒ 那一边用 check_package_runtime。
    """
    rc, lines = check_dll_version(root, expect)
    if rc != 0:
        return rc, lines
    rc, more = check_stdlib_layout(root)
    return rc, lines + more


def check_package_runtime(package_root, expect=None):
    """**包内布局**：python3XX.dll 在包根、标准库与 ._pth 在 python/ 里。->（rc, 行）。

    为什么单独一个入口（**实测**踩过）：一开始直接拿 check_extracted(包根) 去判，它报的是
    「python/ 里没有 python314.dll」—— 判据本身没错，是**位置**搞错了：票 01 定下的布局就是
    dll 必须在 exe 旁（导入项），而 ._pth 的相对行按它自己的目录解析。
    """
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
    rc, more = check_stdlib_layout(os.path.join(package_root, PYTHON_DIR_NAME))
    return rc, lines + more


def check_extracted_version(root, expect):
    """check_extracted 的**换期望值**入口（只给 --self-test 的反证用；正常链路一律走 pin）。

    它**不动**模块级的 SERIES（那会连带改掉文件名的 ABI —— 见 check_extracted 的注释里那条实测）。
    """
    return check_extracted(root, expect=expect)


# ============================ 解包 / 落盘（「哪个文件放哪一层」的唯一一处） ============================

def unpack(archive, dest):
    """把归档原样解到 dest（**不加工**：官方布局是权威）。返回成员名列表。"""
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        members = sorted(handle.namelist())
        for name in members:
            handle.extract(name, dest)
    return members


#: 包内运行时目录名（stage_runtime 的默认值与判据共用一处）。
PYTHON_DIR_NAME = "python"


def stdlib_dropped(name):
    """标准库目录里这个名字（目录 / 文件）进不进包 —— 唯一的判据在 STDLIB_DROPPED（按 shell 通配比）。"""
    return any(fnmatch.fnmatchcase(name, pattern) for pattern, _why in STDLIB_DROPPED)


def stage_prefix_runtime(package_root, prefix, python_dir_name=PYTHON_DIR_NAME):
    """把一个 CPython 前缀按包内布局收进 python/。-> (包根的相对路径, python/ 下的相对路径)（都已排序）。

    布局只有这一处实现：<包根>/python 就是那个前缀（lib/libpythonX.Y.so.1.0 与 lib/pythonX.Y/ 都在它里面），
    因为产品在运行期把 <exe 目录>/python 当 home，而 home 的判据是 lib/pythonX.Y/os.py。
    """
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
    """把运行时按**包内布局**放好：exe_root_members() 去包根，其余全部进 python/。

    这是「哪些文件放哪一层」的**唯一**一处实现（tools/pack_portable.py 与测试都调它）—— 两处各写
    一份的话，python3XX.dll 迟早在某一处被放进 python/，而那种包**看起来**没问题。
    返回两项：放到包根的相对路径列表、放到 python/ 的相对路径列表（都已排序）。
    """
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
    return sorted(at_root), sorted(in_python)


def license_member(source):
    """随包那份 CPython 许可文字在这个来源里的相对位置（没有就是 None）。

    Windows：归档里的成员名；这个平台：标准库目录里那一份（官方在 stdlib 里放的就是它）。
    """
    if IS_WINDOWS:
        members = archive_members(source)
        return "LICENSE.txt" if "LICENSE.txt" in members else None
    rel = "lib/python%s/LICENSE.txt" % SERIES
    return rel if os.path.isfile(os.path.join(source, rel.replace("/", os.sep))) else None


def fetch(archive, timeout=900):
    """下载到 .dsh/embed/（curl -L --fail）。返回（rc, 行）。

    这个平台上没有要下载的东西：运行时的来源是 mise 装的那份前缀（fetch 命令在那边是 mise install）。
    """
    if not IS_WINDOWS:
        return 0, ["[INFO] there is nothing to fetch on this platform: the runtime is the pinned CPython prefix that "
                   "the build already links against (tools/verify_python_pin.py names the series; mise install brings it)"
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
    # 校验通过才落成正式文件名：半个 / 坏的归档不许占着那个名字。
    rc, lines = check_archive(partial)
    if rc != 0:
        os.remove(partial)
        return rc, lines + ["[FAIL] the downloaded file did not pass the check and was discarded (%s)" % partial]
    if os.path.exists(archive):
        os.remove(archive)
    os.replace(partial, archive)
    return 0, ["[OK] the download finished: %s" % URL] + lines


def default_archive():
    """--fetch 的落点：.dsh/embed/ 的**第一自动候选**（主检出优先，所以工作树也拿到同一份）。"""
    explicit_dir = os.environ.get("MMDM_EMBED_DIR")
    if explicit_dir:
        return os.path.join(os.path.abspath(explicit_dir), ARCHIVE_NAME)
    for label, path in archive_candidates():
        if label.startswith("$"):
            continue
        return path
    return os.path.join(dsh_root.REPO_ROOT, ".dsh", SUB, ARCHIVE_NAME)


# ============================ 自证（正控 + 每条反证） ============================

def prefix_self_test(archive=None):
    """这份前缀那几条判据的正控与反证。返回 rc（0 = 全部成立）。"""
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
    """把上面每条判据的正控与反证都跑一遍。返回 rc（0 = 全部成立）。"""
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

    #: 反证用的「另一个系列」：本机 pin 是 3.14，3.13 是真实存在的邻居 ABI（python313.dll）。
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


# ============================ CLI ============================

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="locating and checking the official embeddable CPython package (the copy we ship is %s, the pinned series is %s)"
                    % (SHIPPED_VERSION, SERIES))
    parser.add_argument("--archive", default=None, help="the archive to check (default: found through the .dsh/embed candidates)")
    parser.add_argument("--fetch", action="store_true", help="download into .dsh/embed/ and check it")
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
        print("[INFO] the compatibility pin (the series, single source = tools/verify_python_pin.py): %s" % SERIES)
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
