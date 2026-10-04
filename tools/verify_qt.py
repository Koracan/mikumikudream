#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钉死的 Qt 安装校验（票 12：Qt 获取与构建集成）。

**这份脚本里的 pin 是「第二份独立来源」，故意不与 mise run fetch_qt 共享**：

  * `mise run fetch_qt` 决定「装什么」（6.11.2 / win64_msvc2022_64 / --archives qtbase /
    aqtinstall git+7e5a5c3d95cf）；
  * 本脚本决定「接受什么」。

两边不一致 = 构建红。于是「把安装目录里的版本号、或 --archives 集合改小」不会静默退化成「没装 GUI」，
而是**当场红**：顶层 `CMakeLists.txt` 里 `mmdm_setup_qt()` 把本脚本的 rc 当唯一判据，rc != 0 就
`message(FATAL_ERROR)`。

五组断言，每组都有能失败的路（`--self-test` 会把正控与每一条反证都跑一遍）：

  1. 安装根目录存在、且含 `mmdm_qt_stamp.json`（`mise run fetch_qt` 装的当时写下的安装记录）；
  2. stamp 的 `qt_version` / `qt_arch` / `archives` / `aqtinstall_commit` /
     `aqtinstall_version` / `schema` 与 pin **精确相等** —— `archives` 逐元素比，多一个少一个都红；
  3. 安装目录**自己**报的版本（`lib/cmake/Qt6*/Qt6*ConfigVersion.cmake` 里的
     `set(PACKAGE_VERSION ...)`）与 pin 相等。**这一条不读 stamp**，所以只改 stamp 逃不掉；
  4. pin 列的每个文件都在盘上、sha256 与 stamp 记录的一致，且 **stamp 的键集合与 pin 精确相等**
     —— 删掉盘上的一个必需模块（Qt6Widgets 的 CMake 包 / DLL / 导入库）或改它一个字节，都红；
  5. 仓库里那两份许可正文（`licenses/Qt-LGPL-3.0.txt`、`licenses/Qt-GPL-3.0.txt`）在、而且 sha256 与 pin 相等
     —— 发布包必须附的两份全文，改一个字就红。

**为什么要有 stamp 这一层（而不是只看盘上的文件在不在）**：`--archives` 集合是「意图」，它只存在于
安装当时的那条命令行里。不把它写下来，「装了一个残缺的 Qt」与「装了一个完整的 Qt」在盘上可能长得一样。
stamp 把**安装当时的事实**（版本、arch、archives、aqtinstall 的 commit 与版本、每个必需文件的 sha256）
钉在安装目录里，本脚本再用 pin 去否它。

## Qt 在哪（`<...>/.dsh/qt/6.11.2/msvc2022_64`）：寻址的唯一实现在 `tools/dsh_root.py`

候选顺序（与其余三个定位器**同一份**）：① `$MMDM_QT_ROOT`（显式覆盖，**最高**）
② ★ `<main>/.dsh/qt/<版本>/<arch>`（`<git-common-dir>/..`；**第一自动候选** —— 工作树可能在仓库外）★
③ `<anchor>/.dsh/qt/<版本>/<arch>` ④ 祖先链。`qt_candidates()` / `qt_root_auto()` 给出它们，
但 **本脚本自己只吃显式指定**（`--root` / `$MMDM_QT_ROOT`）：路径写错必须当场看得见，
不许静默换一个 Qt（没给就 rc=3，并把全部候选打出来）。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器；构建时由 CMake 自动调用）：

  <python> tools/verify_qt.py --root <Qt 安装根>              # 校验；rc=0 通过 / rc=2 红
  <python> tools/verify_qt.py --root <Qt 安装根> --write-stamp --archives qtbase \
      --aqt-commit 7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4
  <python> tools/verify_qt.py --self-test                     # 正控 + 每条反证
  <python> tools/verify_qt.py --print-auto-root               # 自动候选里第一个存在的 Qt（只打一行路径）

退出码：0 = 通过；2 = 校验未通过（打印每一条 [FAIL]）；3 = 用法/参数错 / 自动候选里没有 Qt。

`--print-auto-root` 是上面那条「只吃显式指定」的**唯一例外**：它把**自动**候选里第一个存在的 Qt 打一行给
调用方 —— 给「声明了自己找」的构建入口用（`mise run build` 的 `MMDM_QT_AUTO=1`，新工作树里没有
`.dsh` 时省掉每次 export）。它**不读** `$MMDM_QT_ROOT`（显式指定由调用方自己优先），也不改变校验那条：
打出来的根照样要过 `verify()`，所以拿错了是红，不是静默换一个 Qt。
"""
import argparse
import json
import os
import re
import shutil
import sys

# `.dsh/` 下“哪一份资源在哪”的规矩**只有一份**：`tools/dsh_root.py`（与其余三个定位器同一份）。
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import dsh_root  # noqa: E402 —— `.dsh/` 寻址的唯一实现

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

# ============================ 钉死值（改这里就是改「接受什么」） ============================

#: Qt 版本。安装目录里 lib/cmake/Qt6*/Qt6*ConfigVersion.cmake 必须也这么写，否则红。
QT_VERSION = "6.11.2"
#: aqtinstall 的 arch 名字（命令行用这个）。
QT_ARCH = "win64_msvc2022_64"
#: aqtinstall 落盘的目录名（<outdir>/<version>/<这个>）。
QT_DIR_NAME = "msvc2022_64"
#: 钉死的 archives 集合。GUI 只用 qtbase（Core/Gui/Widgets 都在里面）；**不用 QML**。
QT_ARCHIVES = ["qtbase"]

#: aqtinstall 的 pin 是一个 **git commit**，不是 PyPI 版本号。理由（2026-09 在本仓库实测）：
#: PyPI 上最新的 3.3.0 **装不了 Qt 6.11.2** —— 它只按版本名拼仓库目录，于是去找
#: .../windows_x86/desktop/qt6_6112/qt6_6112/Updates.xml（HTTP 404：Qt 6.11+ 只发布按 arch 分的
#: qt6_6112_msvc2022_64/ 这类目录），报 "Failed to locate XML data for Qt version '6.11.2'."。
#: commit 7e5a5c3d95cf「Support Qt 6.11+ for Windows x64」（2026-03-01）是第一个会为 win64_* 在
#: Qt >= 6.11 上加 arch 后缀的提交；它的 dry run 解析出
#: .../qt6_6112/qt6_6112_msvc2022_64/qt.qt6.6112.win64_msvc2022_64/6.11.2-0-202608131017qtbase-...7z。
#: 取回任务（mise run fetch_qt）从 GitHub 的归档 tarball 装这个 commit，并把 tarball 的 sha256 也钉死。
#: 为什么是 commit 而不是 "aqtinstall==3.3.0"：那个版本在 Windows 上装不了 Qt 6.11（它按版本号拼仓库目录，
#: Qt 6.11+ 只有带 arch 后缀的目录名 ⇒ HTTP 404）；commit 7e5a5c3d95cf 是第一个在 Qt >= 6.11 的 win64 上
#: 加 arch 后缀的。commit + tarball sha256 本来就比一个 PyPI 版本号更硬的 pin。
AQTINSTALL_COMMIT = "7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4"
AQTINSTALL_TARBALL = "https://github.com/miurahr/aqtinstall/archive/%s.tar.gz" % AQTINSTALL_COMMIT
AQTINSTALL_TARBALL_SHA256 = "aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57"
#: 那个 commit 对应的版本号 = v3.3.0 之后第 79 个提交。归档 tarball 没有 .git，setuptools_scm
#: 推不出版本，取回任务显式喂 SETUPTOOLS_SCM_PRETEND_VERSION=这个值；这里做展示与交叉核对。
AQTINSTALL_VERSION = "3.3.1.dev79"

STAMP_NAME = "mmdm_qt_stamp.json"
STAMP_SCHEMA = "mmdm.qt_stamp/1"

#: 必须存在、且 sha256 与 stamp 一致的文件（相对 Qt 安装根，正斜杠）。这份清单是**手写**的：
#: 它既是「qtbase 这一份 Qt 到底给了我们什么」的书面记录，也是「缺了就红」的最小充分集
#: （CMake 包 + 3 个 DLL + 3 个导入库 + 版本文件 + 离屏平台插件）。
REQUIRED_FILES = [
    "bin/Qt6Core.dll",
    "bin/Qt6Gui.dll",
    "bin/Qt6Widgets.dll",
    "lib/Qt6Core.lib",
    "lib/Qt6Gui.lib",
    "lib/Qt6Widgets.lib",
    "lib/cmake/Qt6/Qt6Config.cmake",
    "lib/cmake/Qt6/Qt6ConfigVersion.cmake",
    "lib/cmake/Qt6Core/Qt6CoreConfig.cmake",
    "lib/cmake/Qt6Core/Qt6CoreConfigVersion.cmake",
    "lib/cmake/Qt6Gui/Qt6GuiConfig.cmake",
    "lib/cmake/Qt6Widgets/Qt6WidgetsConfig.cmake",
    "plugins/platforms/qoffscreen.dll",
]

#: 发布包必须附的许可正文（仓库内路径 -> sha256）。校验它们是为了让「附全文」这件事有守卫：
#: 改动或删掉这两份文件，构建当场红。sha256 的算法与 THIRD_PARTY_NOTICES 记的一致 —— 对**提交里的
#: blob 字节**取 sha256（licenses/.gitattributes 里是 * -text，所以检出字节 == blob 字节）。
#: 复算：sha256sum licenses/Qt-LGPL-3.0.txt
REPO_LICENSE_FILES = {
    "licenses/Qt-LGPL-3.0.txt": "da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768",
    "licenses/Qt-GPL-3.0.txt": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
}

MAX_SHA_ECHO = 12  # 打印 sha256 时留前 12 位，够人对账又不刷屏

_PACKAGE_VERSION_RE = re.compile(r'set\(\s*PACKAGE_VERSION\s+"([^"]+)"\s*\)')


# ============================ `.dsh/qt/...` 的寻址（唯一实现：`tools/dsh_root.py`） ============================

#: 钉死的 Qt 在 `.dsh/` 下的子路径：`<...>/.dsh/qt/6.11.2/msvc2022_64`。
QT_SUB = ("qt", QT_VERSION, QT_DIR_NAME)
#: 本仓库的根（与其余定位器同一个 anchor）：不认实机绝对路径。
REPO_ROOT = os.path.dirname(_HERE)


def qt_candidates(anchor=None):
    """钉死的 Qt 安装根的候选（按查找顺序）。**唯一实现**：`tools/dsh_root.py`：

      ① `$MMDM_QT_ROOT`（显式覆盖，**最高**；指定了就是**权威**，不回落到自动候选）
      ② ★ `<main>/.dsh/qt/<版本>/<arch>`（`<git-common-dir>/..`；**第一自动候选**）★
      ③ `<anchor>/.dsh/qt/<版本>/<arch>`（anchor 默认 = 本文件所在仓库的根）
      ④ 祖先链上的 `<p>/.dsh/qt/<版本>/<arch>`（最多 `dsh_root.ANCESTOR_LOOKUPS` 级）

    ★ **为什么主检出的排在 anchor 前面** ★：工作树可能在**仓库外**
    （`git worktree add --detach ../verify-t05`），那时 anchor 与祖先链都碰不到主检出 ⇒
    “寻址不到”会伪装成“Qt 没装”。Qt 全机只有主检出那一份。
    """
    return dsh_root.candidates(QT_SUB, anchor=anchor or REPO_ROOT)


def qt_root_auto(anchor=None):
    """自动候选里第一个存在的 Qt 安装根：`(路径 或 None, 为什么的一句话)`。

    **不读** `$MMDM_QT_ROOT`：本函数只回答“**自动**候选里有没有”。
    构建那条路**只吃显式指定**（`--root` / `$MMDM_QT_ROOT`）——
    不许静默换一个 Qt，路径写错必须当场看得见。所以本函数只服务两件事：
    诊断消息（“其实就在这里”）与 GUI 那边的候选表。
    存在性口径与 GUI 一致：`<根>/bin` 是目录。
    """
    anchor = os.path.abspath(anchor or REPO_ROOT)
    def has_bin(path):
        return os.path.isdir(os.path.join(path, "bin"))
    for label, path in qt_candidates(anchor):
        if has_bin(path):
            return path, label
    return None, ""


def print_auto_root(anchor=None):
    """自动候选里第一个存在的 Qt 安装根打到 **stdout**（就一行路径）；没有就 rc=3 + 候选表到 stderr。

    给「**自己声明**要自动找」的构建入口用（`mise run build` 的 `MMDM_QT_AUTO=1`）：新工作树里
    `.dsh` 不存在（它被 gitignore），Qt 全机只有主检出那一份，于是每个工作树都 export 一遍是最容易漏的
    一步。这里必须**只打一行**（构建入口把 stdout 整段读成那一行，多一行就当路径用了），
    诊断消息一律走 stderr。

    **不读** `$MMDM_QT_ROOT`：显式指定由调用方自己优先（那是权威，不回落）。打出来的根也不是「免检」——
    接上构建照样要过 `verify()`，所以它是「帮忙找」，不是「换一个」。
    """
    auto, _label = qt_root_auto(anchor)
    if auto:
        print(_norm(auto))
        return 0
    # 措辞故意不是 [FAIL]：这一步只回答「自动候选里有没有」，没有 = 「没装 Qt」，而**没有 GUI 的构建是
    # 合法的**（rc=3 只表示「没找到」，由调用方决定那是红还是跳过）。
    print("[INFO] 自动候选里没有 Qt 安装根（本步不读 $MMDM_QT_ROOT：显式指定由调用方自己优先）",
          file=sys.stderr)
    print("[INFO] 找过的候选（按查找顺序）：%s%s"
          % (dsh_root.render(qt_candidates(anchor)),
             dsh_root.main_note(dsh_root.main_checkout()[1])), file=sys.stderr)
    print("[INFO] 怎么装：mise run fetch_qt；装好后这条命令自己就能找到它。",
          file=sys.stderr)
    return 3


# ==================================== 工具 ====================================

def _norm(path):
    return path.replace("\\", "/")


sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def read_install_versions(root):
    """只从安装目录自己的 *ConfigVersion.cmake 读版本。

    刻意**不读 stamp**：stamp 是我们自己写的记录，而这一条要回答的是「盘上这份 Qt 到底是哪个版本」。
    两个来源不一致就红。返回 {相对路径: 版本}；一个都没找到就是空 dict（= 红）。
    """
    found = {}
    cmake_dir = os.path.join(root, "lib", "cmake")
    for dirpath, _dirnames, filenames in os.walk(cmake_dir):
        for name in filenames:
            if not name.endswith("ConfigVersion.cmake"):
                continue
            path = os.path.join(dirpath, name)
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            match = _PACKAGE_VERSION_RE.search(text)
            if match:
                found[_norm(os.path.relpath(path, root))] = match.group(1)
    return found


class StampError(Exception):
    pass


def build_stamp(root, archives, aqt_commit, aqt_version=AQTINSTALL_VERSION, pin_version=QT_VERSION):
    """把「安装当时的事实」写成 stamp；缺文件或版本不符就抛 StampError（绝不写半份记录）。"""
    missing = [rel for rel in REQUIRED_FILES
               if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep)))]
    if missing:
        raise StampError("装出来的 Qt 缺这些文件，不能写 stamp：%s" % ", ".join(missing))
    versions = read_install_versions(root)
    distinct = sorted(set(versions.values()))
    if distinct != [pin_version]:
        raise StampError("安装目录自己报的版本是 %s，钉死值是 %s（%s）"
                         % (distinct, pin_version, ", ".join(sorted(versions)[:4])))
    stamp = {
        "schema": STAMP_SCHEMA,
        "qt_version": pin_version,
        "qt_arch": QT_ARCH,
        "qt_dir_name": QT_DIR_NAME,
        "archives": list(archives),
        "aqtinstall_commit": aqt_commit,
        "aqtinstall_version": aqt_version,
        "install_root": _norm(os.path.abspath(root)),
        "files": {rel: sha256_file(os.path.join(root, rel.replace("/", os.sep)))
                  for rel in REQUIRED_FILES},
    }
    out = os.path.join(root, STAMP_NAME)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(stamp, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    return out


# ==================================== 校验 ====================================

def verify(root, pin_version=QT_VERSION, pin_archives=None, pin_arch=QT_ARCH,
           pin_aqt_commit=AQTINSTALL_COMMIT, pin_aqt_version=AQTINSTALL_VERSION,
           required=None, repo_root=None, license_hashes=None):
    """校验一个 Qt 安装。返回 failures（[FAIL] ... 字符串列表；空 = 通过）。

    所有参数都能被 --self-test 覆盖，用来**证明每条断言真的会红**（不是「看起来会红」）。
    """
    pin_archives = list(QT_ARCHIVES if pin_archives is None else pin_archives)
    required = list(REQUIRED_FILES if required is None else required)
    license_hashes = dict(REPO_LICENSE_FILES if license_hashes is None else license_hashes)
    if repo_root is None:
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if not root:
        return ["[FAIL] 没给 Qt 安装根目录（--root / MMDM_QT_ROOT 都是空的）"]
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return ["[FAIL] Qt 安装根目录不存在：%s" % _norm(root)]

    # --- 1. stamp 在不在 ---
    stamp_path = os.path.join(root, STAMP_NAME)
    if not os.path.isfile(stamp_path):
        return ["[FAIL] 缺少安装记录 %s\n        这个 Qt 不是用 mise run fetch_qt 按钉死配方装的"
                "（没有记录就证明不了 --archives 集合与版本），拒绝把它接到构建上。" % _norm(stamp_path)]
    try:
        stamp = json.load(open(stamp_path, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ["[FAIL] 安装记录读不动（%s）：%s" % (_norm(stamp_path), exc)]
    if not isinstance(stamp, dict):
        return ["[FAIL] 安装记录不是一个 JSON 对象：%s" % _norm(stamp_path)]

    failures = []

    # --- 2. stamp 的声明 vs pin ---
    if stamp.get("schema") != STAMP_SCHEMA:
        failures.append("[FAIL] stamp 的 schema=%r 与钉死值 %r 不符（这份记录不是本版脚本写的）"
                        % (stamp.get("schema"), STAMP_SCHEMA))
    if stamp.get("qt_version") != pin_version:
        failures.append("[FAIL] stamp 的 qt_version=%r 与钉死值 %r 不符"
                        % (stamp.get("qt_version"), pin_version))
    if stamp.get("qt_arch") != pin_arch:
        failures.append("[FAIL] stamp 的 qt_arch=%r 与钉死值 %r 不符" % (stamp.get("qt_arch"), pin_arch))
    got_archives = stamp.get("archives")
    if (not isinstance(got_archives, list) or sorted(got_archives) != sorted(pin_archives)
            or len(got_archives) != len(pin_archives)):
        failures.append("[FAIL] stamp 的 archives=%r 与钉死值 %r 不符（多装或少装都不是这个配方）"
                        % (got_archives, pin_archives))
    if stamp.get("aqtinstall_commit") != pin_aqt_commit:
        failures.append("[FAIL] stamp 的 aqtinstall_commit=%r 与钉死值 %r 不符"
                        % (stamp.get("aqtinstall_commit"), pin_aqt_commit))
    if stamp.get("aqtinstall_version") != pin_aqt_version:
        failures.append("[FAIL] stamp 的 aqtinstall_version=%r 与钉死值 %r 不符"
                        % (stamp.get("aqtinstall_version"), pin_aqt_version))

    # --- 3. 安装目录自己报的版本（不读 stamp） ---
    versions = read_install_versions(root)
    if not versions:
        failures.append("[FAIL] 安装目录里一份 *ConfigVersion.cmake 都没有（lib/cmake/Qt6*）："
                        "无法独立确认盘上这份 Qt 的版本")
    else:
        distinct = sorted(set(versions.values()))
        if distinct != [pin_version]:
            failures.append("[FAIL] 安装目录自己报的 Qt 版本是 %s，钉死值是 %s（来源：%s）"
                            % (distinct, pin_version,
                               "、".join("%s 里的 set(PACKAGE_VERSION)" % p for p in sorted(versions)[:4])))

    # --- 4. 必需文件：pin 与 stamp 的键集合必须精确相等，内容 sha256 必须与 stamp 一致 ---
    stamp_files = stamp.get("files")
    if not isinstance(stamp_files, dict):
        failures.append("[FAIL] stamp 里没有 files 映射：无法逐字节比对 Qt 的文件")
        stamp_files = {}
    else:
        for rel in sorted(set(stamp_files) - set(required)):
            failures.append("[FAIL] stamp 多出必需模块之外的文件：%s" % rel)
    for rel in required:
        disk = os.path.join(root, rel.replace("/", os.sep))
        if rel not in stamp_files:
            failures.append("[FAIL] stamp 缺少必需模块：%s（盘上%s）"
                            % (rel, "有" if os.path.isfile(disk) else "也没有"))
            continue
        if not os.path.isfile(disk):
            failures.append("[FAIL] 必需文件缺失：%s（stamp 里有它的 sha256）" % rel)
            continue
        disk_sha = sha256_file(disk)
        if disk_sha != stamp_files[rel]:
            failures.append("[FAIL] 必需文件与 stamp 不符（sha256 变了，Qt 被改动过？）：%s\n"
                            "        stamp=%s disk=%s"
                            % (rel, str(stamp_files[rel])[:MAX_SHA_ECHO], disk_sha[:MAX_SHA_ECHO]))

    # --- 5. 仓库里的两份许可正文 ---
    for rel, want in sorted(license_hashes.items()):
        path = os.path.join(repo_root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            failures.append("[FAIL] 许可正文缺失：%s（发布包必须附全文，见 THIRD_PARTY_NOTICES §10）" % rel)
            continue
        got = sha256_file(path)
        if got != want:
            failures.append("[FAIL] 许可正文 sha256 不符：%s\n        钉死=%s 盘上=%s"
                            % (rel, want[:MAX_SHA_ECHO], got[:MAX_SHA_ECHO]))
    return failures


def ok_line(root, pin_version=QT_VERSION, pin_archives=None, pin_arch=QT_ARCH,
            pin_aqt_commit=AQTINSTALL_COMMIT, pin_aqt_version=AQTINSTALL_VERSION,
            required=None, license_hashes=None):
    pin_archives = list(QT_ARCHIVES if pin_archives is None else pin_archives)
    required = list(REQUIRED_FILES if required is None else required)
    license_hashes = dict(REPO_LICENSE_FILES if license_hashes is None else license_hashes)
    return ("[OK] Qt 校验通过：%s（Qt %s / %s / archives=%s / aqtinstall git+%s (=%s) / "
            "%d 个文件逐字节一致 / 许可正文 %d 份 sha256 一致）"
            % (_norm(os.path.abspath(root)), pin_version, pin_arch, pin_archives,
               pin_aqt_commit[:12], pin_aqt_version, len(required), len(license_hashes)))


# ==================================== 自检 ====================================

def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, bytes):
        with open(path, "wb") as fh:
            fh.write(data)
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(data)


def _make_fake_root(base, version=QT_VERSION, name="fake-qt"):
    """造一个「完整」的假安装：pin 里的每个文件都在，版本文件写 version。"""
    root = os.path.join(base, name)
    shutil.rmtree(root, ignore_errors=True)
    for rel in REQUIRED_FILES:
        path = os.path.join(root, rel.replace("/", os.sep))
        if rel.endswith("ConfigVersion.cmake"):
            _write(path, 'set(PACKAGE_VERSION "%s")\n' % version)
        elif rel.endswith(".cmake"):
            _write(path, "# fake cmake package\n")
        else:
            _write(path, ("fake qt binary " + rel + "\n").encode("utf-8"))
    return root


def _fake_repo(base, lgpl=None, gpl=None):
    repo = os.path.join(base, "fake-repo")
    shutil.rmtree(repo, ignore_errors=True)
    _write(os.path.join(repo, "licenses", "Qt-LGPL-3.0.txt"), lgpl or ("LGPL text\n" * 3))
    _write(os.path.join(repo, "licenses", "Qt-GPL-3.0.txt"), gpl or ("GPL text\n" * 3))
    return repo


def self_test(base):
    """正控 + 每条反证。返回 rc（0 = 全部符合预期）。"""
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    repo = _fake_repo(base)
    fake_licenses = {rel: sha256_file(os.path.join(repo, rel.replace("/", os.sep)))
                     for rel in REPO_LICENSE_FILES}

    ok_root = _make_fake_root(base, name="ok")
    build_stamp(ok_root, list(QT_ARCHIVES), AQTINSTALL_COMMIT)
    missing_root = os.path.join(base, "does-not-exist")
    no_stamp_root = _make_fake_root(base, name="no-stamp")
    dropped = "lib/cmake/Qt6Widgets/Qt6WidgetsConfig.cmake"

    def clone(name):
        dst = os.path.join(base, name)
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(ok_root, dst)
        stamp_path = os.path.join(dst, STAMP_NAME)
        return dst, json.load(open(stamp_path, encoding="utf-8")), stamp_path

    def dump(stamp, path):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(stamp, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")

    ver_root, ver_stamp, ver_path = clone("tamper-version")
    ver_stamp["qt_version"] = "6.11.1"
    dump(ver_stamp, ver_path)

    arch_root, arch_stamp, arch_path = clone("tamper-archives")
    arch_stamp["archives"] = []
    dump(arch_stamp, arch_path)

    aqt_root, aqt_stamp, aqt_path = clone("tamper-aqtinstall")
    aqt_stamp["aqtinstall_commit"] = "0" * 40
    dump(aqt_stamp, aqt_path)

    mod_root, mod_stamp, mod_path = clone("tamper-module")
    del mod_stamp["files"][dropped]
    dump(mod_stamp, mod_path)

    del_root, _d, _dp = clone("tamper-deleted-file")
    os.remove(os.path.join(del_root, dropped.replace("/", os.sep)))

    byte_root, _b, _bp = clone("tamper-byte")
    with open(os.path.join(byte_root, "bin", "Qt6Core.dll"), "ab") as fh:
        fh.write(b"X")

    inst_root, inst_stamp, inst_path = clone("tamper-install-version")
    rel = "lib/cmake/Qt6/Qt6ConfigVersion.cmake"
    _write(os.path.join(inst_root, rel.replace("/", os.sep)), 'set(PACKAGE_VERSION "6.11.1")\n')
    inst_stamp["files"][rel] = sha256_file(os.path.join(inst_root, rel.replace("/", os.sep)))
    dump(inst_stamp, inst_path)

    cases = [
        # (说明, root, verify 的参数覆盖, 失败信息里必须出现的子串；None = 期望无失败)
        ("正控：完整的假安装 + 真许可正文", ok_root, {"license_hashes": fake_licenses}, None),
        ("根目录不存在", missing_root, {"license_hashes": fake_licenses}, "不存在"),
        ("没有 stamp（不是 mise run fetch_qt 装的）", no_stamp_root, {"license_hashes": fake_licenses}, "stamp"),
        ("stamp 的 qt_version 被改成 6.11.1", ver_root, {"license_hashes": fake_licenses}, "qt_version"),
        ("stamp 的 archives 被改成 []", arch_root, {"license_hashes": fake_licenses}, "archives"),
        ("stamp 的 aqtinstall_commit 被改掉", aqt_root, {"license_hashes": fake_licenses},
         "aqtinstall_commit"),
        ("stamp 里删掉一个必需模块", mod_root, {"license_hashes": fake_licenses}, "缺少必需模块"),
        ("盘上删掉一个必需文件", del_root, {"license_hashes": fake_licenses}, "缺失"),
        ("盘上一个文件被改了一个字节", byte_root, {"license_hashes": fake_licenses}, "sha256"),
        ("pin 的版本被改成 6.11.1", ok_root,
         {"license_hashes": fake_licenses, "pin_version": "6.11.1"}, "6.11.1"),
        ("pin 的 archives 多要一个 qtdeclarative", ok_root,
         {"license_hashes": fake_licenses, "pin_archives": ["qtbase", "qtdeclarative"]}, "archives"),
        ("安装自己的版本文件被改成 6.11.1（stamp 哈希同步更新过）", inst_root,
         {"license_hashes": fake_licenses}, "PACKAGE_VERSION"),
        ("许可正文被改过一个字节", ok_root,
         {"license_hashes": dict(fake_licenses, **{"licenses/Qt-GPL-3.0.txt": "0" * 64})}, "许可正文"),
        ("许可正文所在目录整个不在", ok_root,
         {"license_hashes": fake_licenses, "repo_root": os.path.join(base, "no-repo")}, "许可正文"),
    ]
    bad = 0
    for i, (name, root, overrides, expect) in enumerate(cases, 1):
        kwargs = dict(overrides)
        kwargs.setdefault("repo_root", repo)
        failures = verify(root, **kwargs)
        if expect is None:
            if failures:
                bad += 1
                print("[FAIL] self-test %d/%d %s：本该通过，却报了 %d 条" % (i, len(cases), name, len(failures)))
                for line in failures[:4]:
                    print("       " + line.replace("\n", "\n       "))
            else:
                print("[OK]   self-test %d/%d %s" % (i, len(cases), name))
        elif not failures:
            bad += 1
            print("[FAIL] self-test %d/%d %s：本该红，却通过了（这条断言没有失败路径）"
                  % (i, len(cases), name))
        else:
            hit = [line for line in failures if expect in line]
            if not hit:
                bad += 1
                print("[FAIL] self-test %d/%d %s：红了，但没命中关键词 %r" % (i, len(cases), name, expect))
                for line in failures[:4]:
                    print("       " + line.replace("\n", "\n       "))
            else:
                print("[OK]   self-test %d/%d %s -> %s" % (i, len(cases), name, hit[0].splitlines()[0]))
    print("[%s] self-test：%d/%d 条符合预期" % ("OK" if not bad else "FAIL", len(cases) - bad, len(cases)))
    return 0 if not bad else 2


# ==================================== CLI ====================================

def main(argv):
    parser = argparse.ArgumentParser(description="钉死的 Qt 安装校验（票 12）")
    parser.add_argument("--root", default=os.environ.get("MMDM_QT_ROOT", ""),
                        help="Qt 安装根目录（默认取 MMDM_QT_ROOT 环境变量）")
    parser.add_argument("--repo-root", default=None, help="仓库根（默认由本脚本位置推出来）")
    parser.add_argument("--write-stamp", action="store_true",
                        help="校验通过后写 <root>/mmdm_qt_stamp.json（mise run fetch_qt 用）")
    parser.add_argument("--archives", default=None,
                        help="安装时用的 --archives 集合（逗号分隔；--write-stamp 用，必须等于 pin）")
    parser.add_argument("--aqt-commit", default=AQTINSTALL_COMMIT,
                        help="安装时用的 aqtinstall commit（--write-stamp 用，必须等于 pin）")
    parser.add_argument("--aqt-version", default=AQTINSTALL_VERSION,
                        help="那个 commit 的版本号（--write-stamp 用，必须等于 pin）")
    parser.add_argument("--self-test", action="store_true", help="跑正控 + 每条反证的自我验证")
    parser.add_argument("--print-auto-root", action="store_true", dest="print_auto_root",
                        help="把自动候选里第一个存在的 Qt 安装根打到 stdout（给声明了自找的构建入口用；"
                             "不读 $MMDM_QT_ROOT、不做校验）")
    args = parser.parse_args(argv[1:])

    if args.self_test:
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "build", "test-tmp", "qt-verify-selftest")
        return self_test(base)

    if args.print_auto_root:
        return print_auto_root()

    if not args.root:
        # 没给就是 rc=3（**不**自动采用自动候选：路径写错必须当场看得见），
        # 但把全部候选打出来 —— 人看一眼就知道该 --root 指哪一个。
        print("[FAIL] 没给 Qt 安装根目录：--root 或 MMDM_QT_ROOT 二选一"
              "（本脚本**不**自动采用下面那些候选：构建只吃显式指定，"
              "路径写错必须当场看得见）", file=sys.stderr)
        auto, label = qt_root_auto()
        if auto:
            print("[INFO] 自动候选里找到了一个：%s（%s）—— 请 --root 指它"
                  % (_norm(auto), label), file=sys.stderr)
        print("[INFO] Qt 的候选（按查找顺序）：%s%s"
              % (dsh_root.render(qt_candidates()), dsh_root.main_note(dsh_root.main_checkout()[1])),
              file=sys.stderr)
        print("[INFO] 怎么装：mise run fetch_qt，然后把 MMDM_QT_ROOT 指到那个根。",
              file=sys.stderr)
        return 3

    if args.write_stamp:
        archives = [a for a in (args.archives or "").split(",") if a]
        try:
            build_stamp(args.root, archives, args.aqt_commit, args.aqt_version)
        except (StampError, OSError) as exc:
            print("[FAIL] 写安装记录失败：%s" % exc, file=sys.stderr)
            return 2

    failures = verify(args.root, repo_root=args.repo_root)
    for line in failures:
        print(line, file=sys.stderr)
    if failures:
        print("[FAIL] Qt 安装校验未通过：%s（%d 条；钉死值 Qt %s / %s / archives=%s / "
              "aqtinstall git+%s）"
              % (_norm(os.path.abspath(args.root)), len(failures), QT_VERSION, QT_ARCH,
                 QT_ARCHIVES, AQTINSTALL_COMMIT[:12]), file=sys.stderr)
        return 2
    print(ok_line(args.root))
    if args.write_stamp:
        print("[INFO] 安装记录已写：%s" % _norm(os.path.join(os.path.abspath(args.root), STAMP_NAME)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
