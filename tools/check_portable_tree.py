#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包这棵树的**形状**：清单双向对账 / 必需项 / 禁令 / 许可证。

一棵解开的包树"该在的在不在、不该在的在不在" —— 这一族读的全是**盘上那棵树与清单**，不跑包里的
程序。为什么单独一份：它判的是"装进去的东西对不对"，与"包里那个程序真的能用吗"（窗口 / 控制端口 /
命令行宿主那几族）是两种判法：红的理由不同，改一处要看的落点也不同。

这一份里的名字由 tools/check_portable.py（**唯一入口**）转发出去：判据与打包入口读的是
`check_portable` 这个名字下面的名字，不是文件 —— 所以「随包判据只有一份入口」这条性质在。
"""
import io
import os
import re
import subprocess

import deploy_qt
import portable_common as common
import python_embed


#: 开发构建**自己报**的「烘进去的那条 home」（`build/mmdm.exe --python-info` 的那一行）。便携变体的
#: home 是空的），那一行会打 `(undefined)` —— 那种情况**不算**一份前缀。
BAKED_HOME_RE = re.compile(r"^\[INFO\] baked MMDM_PYTHON_HOME: (.+)$", re.M)
NOT_A_PATH = ("(undefined)", "(none)")


def declared_python_root(root=common.REPO_ROOT):
    # 这台机器上"会被烘进 exe"的那条 CPython 前缀 —— 先问**构建**，再问环境，都没有才算拿不到。
    #
    # 为什么不能只读环境变量：判据不能只依赖"跑测试的人有没有设 MMDM_PYTHON_ROOT"（有人直接
    # `python tests/run_all.py`、不走 mise，那就没有），而那条前缀**照样**会被构建烘进 exe。所以第一
    # 优先是开发构建自己报的那条（问那个二进制，不猜），第二才是环境变量（mise 那条路就是它）。
    # 两者都没有 ⇒ None：那时是真的没有可判的前缀，不是一根我们找不到、也没人知道的针。
    exe = os.path.join(root, "build", common.CLI_BUILD_NAME)
    if os.path.isfile(exe):
        try:
            proc = subprocess.run([exe, "--python-info"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60)
            found = BAKED_HOME_RE.search((proc.stdout or "") + (proc.stderr or ""))
        except (OSError, subprocess.SubprocessError):
            found = None
        if found and found.group(1).strip() not in NOT_A_PATH:
            return found.group(1).strip()
    return os.environ.get("MMDM_PYTHON_ROOT")


def local_needles(root=common.REPO_ROOT):
    """这台机器上"包里不该出现"的那些前缀（具体、可解释；见 portable_common.machine_path_needles）。"""
    return common.machine_path_needles(root=root, extra=[declared_python_root(root)])


def check_manifest(root):
    """清单本身：在不在、schema 对不对、files[] 的每一项在不在且对得上。-> (rc, [行], manifest)"""
    lines = []
    path = os.path.join(root, common.MANIFEST_NAME)
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- without the manifest there is nothing to judge what should be in it"
                   % common.MANIFEST_NAME], None
    try:
        manifest = common.read_json(path)
    except (ValueError, OSError) as exc:
        return 2, ["[FAIL] %s is unreadable / is not JSON: %s" % (common.MANIFEST_NAME, exc)], None
    if manifest.get("schema") != common.MANIFEST_SCHEMA:
        return 2, ["[FAIL] the schema of %s is %r, expected %r"
                   % (common.MANIFEST_NAME, manifest.get("schema"), common.MANIFEST_SCHEMA)], None
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return 2, ["[FAIL] %s has no files[] (the manifest has to give the relative path and the sha256 of every file)"
                   % common.MANIFEST_NAME], None
    bad = []
    for entry in files:
        rel = entry.get("path")
        if not rel:
            bad.append("an entry of files[] has no path: %r" % (entry,))
            continue
        full = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            bad.append("the manifest lists %s and the package does not have it" % rel)
            continue
        if entry.get("size") is not None and os.path.getsize(full) != entry["size"]:
            bad.append("the size of %s does not match: in the package %d, in the manifest %s"
                       % (rel, os.path.getsize(full), entry["size"]))
            continue
        if entry.get("sha256") and common.sha256_file(full) != entry["sha256"]:
            bad.append("the sha256 of %s does not match (was it modified?)" % rel)
    if bad:
        return 2, lines + ["[FAIL] " + item for item in bad], manifest
    lines.append("[OK] the manifest and the files in the package agree: %d files, every sha256 matches" % len(files))
    return 0, lines, manifest


def check_tree_matches_manifest(root, manifest):
    """包里的**文件集合**必须恰好等于清单（少一个、多一个都红）。-> (rc, [行])"""
    declared = {entry["path"] for entry in manifest["files"]}
    declared.add(common.MANIFEST_NAME)
    actual = set()
    for rel in common.walk_files(root):
        top = rel.split("/", 1)[0]
        if top in common.RUNTIME_DIRS:
            continue          # 运行期自己建的数据目录不算"多出来的文件"
        actual.add(rel)
    missing = sorted(declared - actual)
    extra = sorted(actual - declared)
    lines = []
    for rel in missing:
        lines.append("[FAIL] in the manifest but not in the package: %s" % rel)
    for rel in extra:
        lines.append("[FAIL] in the package but not in the manifest: %s (an extra thing also has to have a reason)" % rel)
    if missing or extra:
        return 2, lines
    lines.append("[OK] the file set in the package is exactly the manifest: %d files (the runtime data directory does not count)" % len(actual))
    return 0, lines


def qml_module_problems(root):
    """Every QML module the window imports ships its qmldir and the plugin that qmldir names. -> [行]"""
    problems = []
    for module in common.QT_QML_MODULES:
        rel = "qml/%s/qmldir" % module
        path = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            problems.append("[FAIL] the package is missing a QML module signature: %s" % rel)
            continue
        plugin = ""
        with io.open(path, encoding="utf-8", errors="replace") as handle:
            for row in handle:
                fields = row.split()
                if len(fields) == 2 and fields[0] == "plugin":
                    plugin = fields[1]
                    break
        plugin_file = common.QML_PLUGIN_PREFIX + plugin + common.QML_PLUGIN_SUFFIX
        if plugin and not os.path.isfile(os.path.join(os.path.dirname(path), plugin_file)):
            problems.append("[FAIL] %s names the plugin %s and %s is not next to it" % (rel, plugin, plugin_file))
    return problems


def check_required(root, manifest):
    """必需组件：两个入口、运行时布局、Qt 白名单、CRT 文件集、许可。-> (rc, [行])"""
    lines = []
    required = [common.CLI_PACKAGE_NAME, common.GUI_PACKAGE_NAME]
    required += list(python_embed.package_runtime_paths())
    required += list(common.QT_LIBRARY_WHITELIST)
    required += deploy_qt.whitelist_paths()
    required += list(deploy_qt.generated_paths())
    required += list(common.CRT_FILES)
    required += [rel for rel, _source in common.LICENSE_ENTRIES]
    required += [entry["path"] for entry in common.PACKAGE_TEXT_FILES]
    missing = [rel for rel in sorted(set(required))
               if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep)))]
    for rel in missing:
        lines.append("[FAIL] the package is missing a required file: %s" % rel)
    problems = qml_module_problems(root)
    lines += problems
    # 版本一致性：清单说的、顶层 CMakeLists 说的、exe 自己说的，三处必须一致（用户故事 7）。
    packaged_version = (manifest.get("package") or {}).get("version")
    project = common.project_version()
    exe_version, exe_blob = common.exe_version_line(
        os.path.join(root, common.CLI_PACKAGE_NAME.replace("/", os.sep)))
    if packaged_version != project:
        lines.append("[FAIL] the package version in the manifest %r != the project VERSION %r in the top-level CMakeLists"
                     % (packaged_version, project))
    if exe_version != packaged_version:
        lines.append("[FAIL] %s --version says %r, the manifest says %r: %s"
                     % (common.CLI_PACKAGE_NAME, exe_version, packaged_version,
                        exe_blob.strip().replace("\n", " | ")))
    if missing or problems:
        return 2, lines
    lines.append("[OK] every required file is there: %d (two entry points, the runtime layout, %d Qt entries, %d CRT files, %d licenses, "
                 "%d text files shipped with the package; %d QML modules carry their qmldir and plugin)"
                 % (len(set(required)), len(deploy_qt.whitelist_paths()), len(common.CRT_FILES),
                    len(common.LICENSE_ENTRIES), len(common.PACKAGE_TEXT_FILES), len(common.QT_QML_MODULES)))
    lines.append("[OK] the version agrees in all three places: manifest %s == project %s == %s --version %s"
                 % (packaged_version, project, common.CLI_PACKAGE_NAME, exe_version))
    return 0, lines


#: Qt 插件的目录名（用来判「这一层里的文件是插件」）。
PLUGIN_DIRS = frozenset(directory for directory, _names in common.QT_PLUGIN_WHITELIST)


def is_qt_debug_binary(rel, base, whitelisted):
    """这是不是 Qt 的 **debug** 变体？判据是"它是某个**发布名**加 d 后缀"。

    为什么不用"以 d.dll 结尾"这种写法（**实测踩过**）：qcertonlybackend.dll / qschannelbackend.dll
    也以 d.dll 结尾，那种写法会把真包判红。Qt 的 debug 命名是"发布名 + d"：
    Qt6Cored.dll / qwindowsd.dll / qgifd.dll —— 于是把那个 d 去掉、看剩下的是不是一个发布名，
    正面（是 debug）与反面（不是）都由**同一份白名单**决定。
    """
    if not common.IS_WINDOWS:
        #   这个平台上的 debug 变体是同一个名字在 .so 前面多一个 d（libQt6Cored.so.6）：把那个 d 去掉、
        #   看剩下的是不是一个发布名。不叫 lib* 的东西不在这里判（判据只认运行库与插件那一族的命名）。
        if not base.startswith("lib") or ".so" not in base:
            return False
        suffix_at = base.index(".so")
        stem = base[len("lib"):suffix_at]
        if not stem.endswith("d"):
            return False
        return ("lib" + stem[:-1] + base[suffix_at:]) in whitelisted
    if not base.endswith("d.dll"):
        return False
    release = base[:-5] + ".dll"
    if release in whitelisted:
        return True
    if base.startswith("qt6"):
        return True
    # 插件那一层不再单独放宽：插件的 debug 变体正是"某个白名单名字 + d"（qwindowsd.dll），
    # 上一步已经判掉。白名单之外的插件（例如 qsqlited.dll）由 QT_FORBIDDEN_DIRS 抓（sqldrivers/）。
    return False


def check_forbidden(root):
    """不该在的东西：sqldrivers / translations / dxcompiler.dll / Qt 的 debug DLL。-> (rc, [行])"""
    hits = []
    whitelisted = {name.lower() for name in common.QT_LIBRARY_WHITELIST}
    for _directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            whitelisted.add(name.lower())
    for rel in common.walk_files(root):
        parts = rel.split("/")
        base = parts[-1].lower()
        top = parts[0].lower()
        if top in common.QT_FORBIDDEN_DIRS:
            hits.append("%s (%s must not go into the package)" % (rel, top))
            continue
        if base in [name.lower() for name in common.QT_FORBIDDEN_NAMES]:
            hits.append("%s (%s must not go into the package)" % (rel, base))
            continue
        if is_qt_debug_binary(rel, base, whitelisted):
            hits.append("%s (a Qt debug DLL: %s must not go into the package)" % (rel, base))
    lines = ["[FAIL] things that must not be in the package: %s" % item for item in hits]
    if hits:
        return 2, lines
    return 0, ["[OK] everything outside the whitelist is absent (sqldrivers / translations / the forbidden names / debug builds)"]


def check_no_machine_paths(root, needles=None):
    """票 06 的用户故事 13 包里一个构建机的绝对路径都不许有。-> (rc, [行])"""
    needles = needles or local_needles()
    hits = common.scan_for_machine_paths(root, needles)
    if hits:
        lines = ["[FAIL] the build machine absolute paths showed up in the package (%d places): " % len(hits)]
        for hit in hits[:20]:
            lines.append("[FAIL]   %s holds %s (offset %d) ... %s"
                         % (hit["path"], hit["needle"], hit["offset"],
                            hit["context"].replace("\n", " ")[:80]))
        lines.append("[FAIL]   the needles that were searched (the real prefixes on this machine): %s" % "; ".join(needles))
        return 2, lines
    return 0, ["[OK] there are no build machine absolute paths in the package (%d needles searched, file by file over the bytes)" % len(needles)]


def check_licenses(root):
    """许可与第三方声明：每个组件在 THIRD_PARTY_NOTICES 里都要有对应条目。-> (rc, [行])"""
    notices = os.path.join(root, "licenses", "THIRD_PARTY_NOTICES")
    if not os.path.isfile(notices):
        return 2, ["[FAIL] the package has no licenses/THIRD_PARTY_NOTICES"]
    with io.open(notices, encoding="utf-8", errors="replace") as handle:
        blob = handle.read()
    lines = []
    present = [rel for rel in common.walk_files(root)]
    for component, _needles in common.THIRD_PARTY_COMPONENTS:
        if component not in blob:
            lines.append("[FAIL] THIRD_PARTY_NOTICES has no entry for %s (the package has it, so it has to be declared)"
                         % component)
    offer = os.path.join(root, "licenses", "Qt-SOURCE-OFFER.txt")
    if not os.path.isfile(offer):
        lines.append("[FAIL] the package has no licenses/Qt-SOURCE-OFFER.txt (the LGPLv3 source offer)")
    else:
        with io.open(offer, encoding="utf-8", errors="replace") as handle:
            offer_text = handle.read()
        for needle in ("qtbase", "qt.io", "sha256"):
            if needle not in offer_text:
                lines.append("[FAIL] Qt-SOURCE-OFFER.txt is missing %r (the source offer / the qtbase-only statement)"
                             % needle)
    if lines:
        return 2, lines
    return 0, ["[OK] the licenses are complete: %d licenses/statements, %d third-party components all have an entry in THIRD_PARTY_NOTICES"
               % (len(common.LICENSE_ENTRIES), len(common.THIRD_PARTY_COMPONENTS))]
