#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判包树的形状：清单双向对账、必需项、禁令、许可证。只读盘上那棵树与清单，不跑包内程序。"""
import io
import os
import sys
import re
import subprocess

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.runtime import deploy_pyside6
from tools.runtime import deploy_qt
from tools.portable import portable_common as common
from tools.runtime import python_embed


#: 开发构建自报的烘进去的 home；空 home 打成 (undefined)，不算一份前缀。
BAKED_HOME_RE = re.compile(r"^\[INFO\] baked MMDM_PYTHON_HOME: (.+)$", re.M)
NOT_A_PATH = ("(undefined)", "(none)")


def declared_python_root(root=common.REPO_ROOT):
    # 先问构建自己报的前缀，再问环境变量：测试可能不走 mise，那条前缀照样会被烘进 exe。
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
    return common.machine_path_needles(root=root, extra=[declared_python_root(root)])


def check_manifest(root):
    """清单本身 -> (rc, [行], manifest 或 None)。"""
    lines = []
    path = os.path.join(root, common.MANIFEST_NAME)
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- without the manifest there is nothing to judge what should be in it"
                   % common.MANIFEST_NAME], None
    try:
        manifest = common.read_json(path)
    except (ValueError, OSError) as exc:
        return 2, ["[FAIL] %s is unreadable / is not JSON: %s" % (common.MANIFEST_NAME, exc)], None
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
    declared = {entry["path"] for entry in manifest["files"]}
    declared.add(common.MANIFEST_NAME)
    actual = set()
    for rel in common.walk_files(root):
        top = rel.split("/", 1)[0]
        if top in common.RUNTIME_DIRS:
            continue  # 运行期自己建的数据目录不算多出来的文件
        if python_embed.CACHE_DIR_NAME in rel.split("/"):
            continue  # 解释器第一次 import 时自己写的字节码，与数据目录同理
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
    lines = []
    required = [common.CLI_PACKAGE_NAME, common.GUI_PACKAGE_NAME]
    if common.LAUNCHER_PACKAGE_NAME:
        required.append(common.LAUNCHER_PACKAGE_NAME)
    required += list(python_embed.package_runtime_paths())
    required += list(common.QT_LIBRARY_WHITELIST)
    required += deploy_qt.whitelist_paths()
    required += list(deploy_qt.generated_paths())
    required += list(common.assembly_manifest_paths())
    required += list(deploy_pyside6.required_paths())
    required += list(common.CRT_FILES)
    required += [rel for rel, _source in common.LICENSE_ENTRIES]
    required += [entry["path"] for entry in common.PACKAGE_TEXT_FILES]
    missing = [rel for rel in sorted(set(required))
               if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep)))]
    for rel in missing:
        lines.append("[FAIL] the package is missing a required file: %s" % rel)
    problems = qml_module_problems(root)
    lines += problems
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
    lines.append("[OK] every required file is there: %d (the programs this platform ships, the runtime layout, %d Qt entries, %d CRT files, %d licenses, "
                 "%d text files shipped with the package; %d QML modules carry their qmldir and plugin)"
                 % (len(set(required)), len(deploy_qt.whitelist_paths()), len(common.CRT_FILES),
                    len(common.LICENSE_ENTRIES), len(common.PACKAGE_TEXT_FILES), len(common.QT_QML_MODULES)))
    lines.append("[OK] the version agrees in all three places: manifest %s == project %s == %s --version %s"
                 % (packaged_version, project, common.CLI_PACKAGE_NAME, exe_version))
    return 0, lines


PLUGIN_DIRS = frozenset(directory for directory, _names in common.QT_PLUGIN_WHITELIST)


def is_qt_debug_binary(rel, base, whitelisted):
    """按"发布名 + d"判 Qt debug 变体；以 d.dll 结尾会误判 qcertonlybackend.dll 这类发布名。"""
    if not common.IS_WINDOWS:
        # Linux 的 debug 变体是 .so 前多一个 d；只认 lib* 这一族。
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
    # 白名单之外的插件由 QT_FORBIDDEN_DIRS 抓。
    return False


def check_forbidden(root):
    hits = []
    whitelisted = {os.path.basename(name).lower() for name in common.QT_LIBRARY_WHITELIST}
    for _directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            whitelisted.add(name.lower())
    for rel in common.walk_files(root):
        parts = rel.split("/")
        base = parts[-1].lower()
        forbidden = next((part.lower() for part in parts[:-1] if part.lower() in common.QT_FORBIDDEN_DIRS), None)
        if forbidden is not None:
            hits.append("%s (%s must not go into the package)" % (rel, forbidden))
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
    needles = needles or local_needles()
    skipped = [rel for rel in common.walk_files(root)
               if python_embed.CACHE_DIR_NAME in rel.split("/")]
    hits = common.scan_for_machine_paths(root, needles, skip_dirs=(python_embed.CACHE_DIR_NAME,))
    if hits:
        lines = ["[FAIL] the build machine absolute paths showed up in the package (%d places): " % len(hits)]
        for hit in hits[:20]:
            lines.append("[FAIL]   %s holds %s (offset %d) ... %s"
                         % (hit["path"], hit["needle"], hit["offset"],
                            hit["context"].replace("\n", " ")[:80]))
        lines.append("[FAIL]   the needles that were searched (the real prefixes on this machine): %s" % "; ".join(needles))
        return 2, lines
    return 0, ["[OK] there are no build machine absolute paths in the package (%d needles searched, file by file over "
               "the bytes; %d interpreter-written files were not read: %s)"
               % (len(needles), len(skipped), python_embed.CACHE_DIR_NAME)]


def check_licenses(root):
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
        for needle in ("qtbase", "qt.io", "sha256", "pyside"):
            if needle not in offer_text:
                lines.append("[FAIL] Qt-SOURCE-OFFER.txt is missing %r (the source offer / the qtbase-only statement)"
                             % needle)
    if lines:
        return 2, lines
    return 0, ["[OK] the licenses are complete: %d licenses/statements, %d third-party components all have an entry in THIRD_PARTY_NOTICES"
               % (len(common.LICENSE_ENTRIES), len(common.THIRD_PARTY_COMPONENTS))]
