#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包的**共享事实**：包内布局、Qt 白名单、CRT 文件集、许可清单、可复现 zip 的写法。

为什么单独一个文件：这些常量会被**不止一处**用到（打包脚本 pack_portable.py 与判据脚本
check_portable.py，还有测试）。两处各写一份的话，「包里少了什么」与「打包时放了什么」迟早
说的是两件事 —— 于是「缺一个必需文件」这种毛病永远判不出来。

**这个文件里没有可以自己漂的数字**：版本号来自 `tools/verify_python_pin.py` / 顶层 CMakeLists /
`tools/verify_qt.py`，Qt 白名单来自 `windeployqt --list relative` 的**实测**（交叉核对写在
`tools/deploy_qt.py` 里），CRT 文件集来自发布包自己的文档（`docs/build/portable.md` 有出处）。
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import dsh_root  # noqa: E402 —— 仓库根（.dsh/ 寻址的唯一实现也认这个）

REPO_ROOT = dsh_root.REPO_ROOT

# ============================ 包内布局（判据的锚） ============================

#: manifest 的 schema（改结构就改它；判据按 schema 拒绝别的形状）。
MANIFEST_SCHEMA = "mmdm.portable_package/1"
#: 与 zip 同级、**不进包**的构建信息（生成时间这类不参与可复现性的字段只住在这里）。
BUILD_INFO_SCHEMA = "mmdm.portable_build_info/1"

CLI_BUILD_NAME = "mmdm.exe"
GUI_BUILD_NAME = "mmdm_gui.exe"
#: 包内的名字：CLI 保持 mmdm.exe；GUI 改成**一个显而易见的入口** MikuMikuDream.exe（用户故事 2）。
CLI_PACKAGE_NAME = "mmdm.exe"
GUI_PACKAGE_NAME = "MikuMikuDream.exe"
#: (构建目录里的名字, 包里的名字)，顺序 = 复制顺序。
EXE_MAP = ((CLI_BUILD_NAME, CLI_PACKAGE_NAME), (GUI_BUILD_NAME, GUI_PACKAGE_NAME))

PYTHON_DIR = "python"
LICENSES_DIR = "licenses"
MANIFEST_NAME = "manifest.json"
README_NAME = "README.txt"
#: 运行期自己会建的数据目录（解压之后的副本里出现它们是**对的**，不算多出来的文件）。
RUNTIME_DIRS = ("config", "projects", "cache")

# ============================ Qt 白名单（票 03） ============================

#: 收哪些 Qt 运行库（只 qtbase 的 Core/Gui/Widgets/Network；QML / SQL / 测试库都不收）。
QT_DLL_WHITELIST = ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll")

#: 收哪些插件（目录 -> 文件名）。**逐条**列，不用通配：多收一个就等于没按白名单收。
QT_PLUGIN_WHITELIST = (
    # ★ 两个平台插件，不是一个 ★
    #   qwindows.dll   —— 真窗口（用户双击起来的那条路）；
    #   qoffscreen.dll —— **无头**那条路：本仓的 GUI 在 QT_QPA_PLATFORM 为空时**自己**设 offscreen
    #                     （src/gui/main.cpp：票 12 的决定），而票 09 的验收正要在净化环境里无头出图。
    # 实测（净化环境里跑解压副本）：只收 qwindows.dll 时装出来的包**起不来** ——
    #   qt.qpa.plugin: Could not find the Qt platform plugin "offscreen" in ""
    #   Available platform plugins are: windows.
    # 而 windeployqt --list relative **不会列 qoffscreen.dll**（它只列默认平台那一个）
    # ⇒ 这一条就是 QT_EXTRA 里那条"白名单比 windeployqt 多，但写清了理由"的条目。
    ("platforms", ("qwindows.dll", "qoffscreen.dll")),
    ("styles", ("qmodernwindowsstyle.dll",)),
    ("imageformats", ("qgif.dll", "qico.dll", "qjpeg.dll")),
    ("generic", ("qtuiotouchplugin.dll",)),
    ("tls", ("qcertonlybackend.dll", "qschannelbackend.dll")),
    ("networkinformation", ("qnetworklistmanager.dll",)),
)

#: 白名单里**windeployqt 不会列**的那些（它只列默认平台/默认插件集）。
#: 交叉核对允许白名单比它多，但多出来的每一条都要在这里有理由 —— 否则红。
QT_EXTRA = {
    "platforms/qoffscreen.dll":
        "无头那条路要它：本仓 GUI 在 QT_QPA_PLATFORM 为空时自己设 offscreen（src/gui/main.cpp，"
        "票 12 的决定），而票 09 的净化环境验收正是无头出图。windeployqt 只列默认平台的 qwindows.dll。"
        "实测：不收它时这个包装出来**起不来**（Could not find the Qt platform plugin \"offscreen\"）。",
}

#: windeployqt 会列出来、我们**明确不收**的东西 —— 每一条都要写清理由（否则下一个读的人只能猜）。
QT_DROPPED = {
    "dxcompiler.dll":
        "Qt 安装里没有它（windeployqt 列了但取不到）；实测 Qt6Gui 只从系统导入 d3d11/dxgi/d3d12，"
        "没有独立的 RHI 插件。缺它到底行不行由净化环境里的**出图**来判（票 03 / 09），不靠推理。",
    "sqldrivers/":
        "我们用不到 Qt SQL：白名单之外，整目录不收（体积与攻击面都省了）。",
    "translations/":
        "不收（白名单之外）：Qt 安装里连 catalogs.json 都没有，windeployqt 自己也在 WARN。",
}

#: 包里**绝不许**出现的 Qt 文件/目录（白名单之外 + debug 构建的产物）。
QT_FORBIDDEN_DIRS = ("sqldrivers", "translations", "qml", "scenegraph", "assetimporters")
QT_FORBIDDEN_NAMES = ("dxcompiler.dll", "d3dcompiler_47.dll")
#: Qt 的 debug DLL 一律不收：名字以 d.dll 结尾（Qt6Cored.dll / qwindowsd.dll …）。
QT_DEBUG_SUFFIX = "d.dll"

# ============================ VC++ 运行库（票 04） ============================

#: app-local 的文件集（按实测依赖集合；出处见 docs/build/portable.md）。
CRT_FILES = ("MSVCP140.dll", "MSVCP140_1.dll", "MSVCP140_2.dll",
             "VCRUNTIME140.dll", "VCRUNTIME140_1.dll")
#: 全包只许有一份的族（同名不同副本不可能都加载 —— 票 04 的坑）。
CRT_SINGLETON_PATTERNS = ("vcruntime*.dll",)

#: Microsoft 的可分发条件（文档里必须带出处）。
REDIST_DOC_URL = "https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files"

# ============================ 许可（票 07） ============================

#: 包内路径 -> 来源。来源写法：repo:<相对路径> / python:<归档里的成员名> / generated:<键>。
LICENSE_ENTRIES = (
    ("licenses/Qt-LGPL-3.0.txt", "repo:licenses/Qt-LGPL-3.0.txt"),
    ("licenses/Qt-GPL-3.0.txt", "repo:licenses/Qt-GPL-3.0.txt"),
    ("licenses/LICENSE", "repo:LICENSE"),
    ("licenses/THIRD_PARTY_NOTICES", "repo:THIRD_PARTY_NOTICES"),
    ("licenses/Python-PSF-LICENSE.txt", "python:LICENSE.txt"),
    ("licenses/Qt-SOURCE-OFFER.txt", "generated:qt-source-offer"),
)

#: 包里出现的**第三方组件**（THIRD_PARTY_NOTICES 里必须逐条有对应条目 —— 票 07 的判据）。
#: 值是「怎么认出它」：包内路径前缀 / 文件名里的片段。
THIRD_PARTY_COMPONENTS = (
    ("Qt", ("Qt6", "platforms/", "styles/", "imageformats/", "generic/", "tls/",
            "networkinformation/")),
    ("CPython", ("python/", "python3", "python314")),
    ("Microsoft Visual C++ runtime", ("MSVCP140", "VCRUNTIME140", "vcruntime140")),
)

# ============================ 可复现 zip（票 08） ============================

#: 钉死的 mtime。zip 格式能表示的最小时间是 1980-01-01 00:00:00 —— 用常量而不是源码提交时间：
#: 后者在**没有 git** 的机器上取不到，于是同一份源码会打出两个不同字节的包（「逐字节可复现」
#: 要的是「任何人重跑都一样」，不是「这台机器上一样」）。
ZIP_MTIME = (1980, 1, 1, 0, 0, 0)
ZIP_COMPRESSION = zipfile.ZIP_DEFLATED
ZIP_COMPRESS_LEVEL = 9
#: 固定压缩级别之后，deflate 的输出只由输入字节决定（无时间戳、无内存地址、无字典外状态）。
ZIP_CREATE_SYSTEM = 0   # MS-DOS：跨平台可复现的那一个取值


# ============================ 小工具 ============================

def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path):
    with io.open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


def walk_files(root):
    """树里所有**文件**的相对路径（正斜杠，排序）。空目录不算。"""
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            found.append(os.path.relpath(full, root).replace("\\", "/"))
    return sorted(found)


def write_zip(root, out_path, names):
    """把 root 下的 names（相对路径，正斜杠）按**逐字节可复现**的方式打成 zip。

    四件事全钉死（缺一件就不是可复现的）：文件顺序（排序）、mtime（常量）、压缩级别、zip 元数据
    （create_system / external_attr / 不加 extra field）。**不写目录条目**：目录在解压时会自己出现，
    多写一条就多一个可以漂的字段。
    """
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", ZIP_COMPRESSION, allowZip64=False) as archive:
        for rel in sorted(names):
            full = os.path.join(root, rel.replace("/", os.sep))
            with open(full, "rb") as handle:
                data = handle.read()
            info = zipfile.ZipInfo(rel, date_time=ZIP_MTIME)
            info.compress_type = ZIP_COMPRESSION
            info.create_system = ZIP_CREATE_SYSTEM
            info.external_attr = 0
            info.internal_attr = 0
            archive.writestr(info, data, compress_type=ZIP_COMPRESSION,
                             compresslevel=ZIP_COMPRESS_LEVEL)
    return sha256_file(out_path)


def extract_zip(archive, dest):
    """解压（本仓库的 zip 里没有目录条目）。返回文件相对路径列表。"""
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        names = sorted(handle.namelist())
        for name in names:
            handle.extract(name, dest)
    return names


# ============================ 版本（两处独立读数） ============================

PROJECT_VERSION_RE = re.compile(
    r"^\s*project\s*\(\s*MikuMikuDream\s+VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)", re.M)


def project_version(root=REPO_ROOT):
    """顶层 CMakeLists 的 project(... VERSION x.y.z) —— 构建期烘进 -DMMDM_VERSION 的那一个。"""
    with io.open(os.path.join(root, "CMakeLists.txt"), encoding="utf-8", errors="replace") as handle:
        found = PROJECT_VERSION_RE.search(handle.read())
    return found.group(1) if found else None


EXE_VERSION_RE = re.compile(r"MikuMikuDream\s+([0-9]+\.[0-9]+\.[0-9]+)\s+\(tool version\)")


def exe_version_line(exe, timeout=120):
    """跑一次 CLI 的 --version，返回 (版本 或 None, 原始输出)。"""
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "跑不动 %s：%s" % (exe, exc)
    blob = (proc.stdout or "") + (proc.stderr or "")
    found = EXE_VERSION_RE.search(blob)
    return (found.group(1) if found else None), blob


# ============================ 构建机的绝对路径（票 06 的判据） ============================

def machine_path_needles(root=REPO_ROOT, extra=()):
    """「包里不许有构建机绝对路径」要搜的针。

    宁可**具体**也不要宽：只搜这台机器上真实存在的那些前缀（仓库根、它的父目录、CPython 前缀、
    Qt 根、VC 可分发目录、用户目录），正反斜杠两种写法都搜。刻意**不**用「任何盘符路径」这种宽
    口径：那会把 Qt 官方二进制里可能带的构建路径也算成我们的错，判据就没人信了。
    """
    needles = set()

    def add(value):
        if not value:
            return
        value = os.path.normpath(value)
        if len(value) < 6:          # 太短的前缀（例如盘根）会到处命中
            return
        needles.add(value)
        needles.add(value.replace("\\", "/"))

    add(root)
    add(os.path.dirname(root))
    add(os.path.dirname(os.path.dirname(root)))
    add(os.environ.get("MMDM_PYTHON_ROOT"))
    add(os.environ.get("MMDM_QT_ROOT"))
    add(os.environ.get("VCToolsRedistDir"))
    add(os.environ.get("LOCALAPPDATA"))
    # ★ 只到**这台机器**的用户目录，不收到它的父目录（父目录 = 「C 盘的用户根」）★
    # 实测：Qt 官方二进制里带的是 Qt 自己构建机的 PDB 路径（RSDS 记录里那条
    # C:/Users/qt/work/qt/...），收父目录会把它们全判成「我们的构建机路径」—— 库自己的
    # 调试路径不是我们的错，那种判据只会训练人忽略红。收到本机用户目录这一级就够：
    # 我们烘进去的那条 home 一定在它下面。
    add(os.environ.get("USERPROFILE"))
    for value in extra:
        add(value)
    return sorted(needles)


def scan_for_machine_paths(tree, needles):
    """扫一棵树里的每个文件，找出含 needles 的那些。-> [{path, needle, offset, context}]

    读**字节**：exe / DLL 不是文本，判据不能只对文本文件生效（那个绝对路径就是烘在 exe 里的）。
    """
    hits = []
    encoded = [(needle, needle.encode("utf-8")) for needle in needles]
    for rel in walk_files(tree):
        full = os.path.join(tree, rel.replace("/", os.sep))
        try:
            with open(full, "rb") as handle:
                data = handle.read()
        except OSError as exc:
            hits.append({"path": rel, "needle": "（读不了：%s）" % exc, "offset": -1, "context": ""})
            continue
        for needle, pattern in encoded:
            offset = data.find(pattern)
            if offset < 0:
                continue
            start = max(0, offset - 40)
            context = data[start:offset + len(pattern) + 40]
            hits.append({"path": rel, "needle": needle, "offset": offset,
                         "context": context.decode("utf-8", "replace")})
            break
    return hits


# ============================ dumpbin（传递闭包的判据） ============================

DUMPBIN_ENV = "MMDM_DUMPBIN"
#: 系统 DLL / UCRT 那一批：**不**由我们携带，缺了也不是问题（Windows 10+ 自带）。
SYSTEM_PREFIXES = ("api-ms-win-", "ext-ms-")
SYSTEM_DLLS = frozenset(name.lower() for name in (
    "kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "shell32.dll", "ole32.dll",
    "oleaut32.dll", "shlwapi.dll", "ws2_32.dll", "crypt32.dll", "bcrypt.dll", "ncrypt.dll",
    "dwmapi.dll", "uxtheme.dll", "comdlg32.dll", "comctl32.dll", "winmm.dll", "version.dll",
    "imm32.dll", "wtsapi32.dll", "netapi32.dll", "userenv.dll", "dnsapi.dll", "secur32.dll",
    "iphlpapi.dll", "mpr.dll", "authz.dll", "setupapi.dll", "d3d11.dll", "dxgi.dll", "d3d12.dll",
    "d2d1.dll", "dwrite.dll", "dcomp.dll", "opengl32.dll", "glu32.dll", "msvcrt.dll",
    "ucrtbase.dll", "kernelbase.dll", "ntdll.dll", "powrprof.dll", "propsys.dll", "d3d9.dll",
    "winspool.drv", "mswsock.dll", "windows.storage.dll", "twinapi.dll", "twinapi.appcore.dll",
    "d3dcompiler_47.dll", "dbghelp.dll", "cfgmgr32.dll", "gdiplus.dll", "msimg32.dll",
))


def dumpbin_candidates(root=REPO_ROOT):
    """dumpbin.exe 的候选（按查找顺序）：$MMDM_DUMPBIN > 构建用的 MSVC 工具链 > 装了的 VS。"""
    found = []
    declared = os.environ.get(DUMPBIN_ENV)
    if declared:
        found.append(("$%s（显式指定）" % DUMPBIN_ENV, declared))
    cache = os.path.join(root, "build", "CMakeCache.txt")
    compiler = None
    if os.path.isfile(cache):
        with io.open(cache, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith("CMAKE_CXX_COMPILER:FILEPATH="):
                    compiler = line.split("=", 1)[1].strip()
                    break
    if compiler:
        found.append(("build/CMakeCache.txt 的 CMAKE_CXX_COMPILER 同目录",
                      os.path.join(os.path.dirname(compiler), "dumpbin.exe")))
    base = r"C:\Program Files\Microsoft Visual Studio"
    for edition in ("18", "17", "2022", "Community", "Professional", "Enterprise", "BuildTools"):
        tools = os.path.join(base, edition, "VC", "Tools", "MSVC")
        if not os.path.isdir(tools):
            continue
        for version in sorted(os.listdir(tools), reverse=True):
            for host in ("Hostx64/x64", "Hostx64/x86", "Hostx86/x64"):
                candidate = os.path.join(tools, version, "bin", *host.split("/"), "dumpbin.exe")
                found.append(("VS %s %s" % (edition, version), candidate))
    return found


def find_dumpbin(root=REPO_ROOT):
    """(dumpbin 路径 或 None, 试过的候选)。"""
    tried = []
    for label, path in dumpbin_candidates(root):
        tried.append("%s -> %s" % (label, path))
        if path and os.path.isfile(path):
            return path, tried
    return None, tried


DEPENDENTS_RE = re.compile(r"^\s{4}([^\s]+\.(?:dll|exe|drv|ocx))\s*$", re.M | re.I)


def dumpbin_dependents(dumpbin, path, timeout=180):
    """dumpbin /dependents -> (导入的模块名列表, 原始输出)。跑不动就 ([], blob)。"""
    try:
        proc = subprocess.run([dumpbin, "/nologo", "/dependents", path],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "跑不动 dumpbin：%s" % exc
    blob = (proc.stdout or "") + (proc.stderr or "")
    modules = [match.group(1) for match in DEPENDENTS_RE.finditer(blob)]
    return modules, blob
