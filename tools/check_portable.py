#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包**判据**（票 06/09/10 共用的一份）：一棵解开的包树到底是不是"解压即用"的那个包。

## 为什么判据要独立成一份

打包脚本自己说"我打好了"是自证。真正要回答的是三个问题，而且都要在**解开的树上**回答：

  1. 包里的东西与清单说的是同一件事吗（少了 / 多了 / 被改了）？
  2. 包里有没有**构建机的绝对路径**（票 06 的用户故事 13）？
  3. 该在的组件都在吗（Qt 白名单、CRT 文件集、运行时、许可），而且**没有**不该在的（sqldrivers、
     translations、dxcompiler.dll、debug DLL）？
  4. 票 06 这棵树**点得动**吗（窗口路径：净化环境里真的 trigger 那几个菜单项），
     而且包内 README 的那一节与**这个二进制自己**报的菜单清单逐字一致？
  5. 票 07 这棵树里的**命令行程序自己**能当宿主吗（净化环境里起会话 -> 经端口读一次会话、
     含装载一个测试样机 -> 把它收掉）？

于是本文件只做一件事：给定一棵树，逐条判，**每一条都会红**。打包脚本在打 zip 之前调用它
（"暂存目录缺一个必需文件 ⇒ 打包失败"就是这条），验收与环境净化后的反证也调用它。

第 4 条与前三条的形状不同：它要**真的跑那棵树里的 exe**（净化环境、cwd 在包外、输入从包外带进去，
见 check_window_path）。于是"包打得出来"这件事本身就意味着"窗口点得动"—— 缺了它，
"解压即用"只覆盖到"起得来、画得出图"，覆盖不到用户拿到包后的第一件事（点菜单）。

## 用法

    <python> tools/check_portable.py --root <解开的包树>
    <python> tools/check_portable.py --root <树> --no-dumpbin      # 跳过导入表闭包（快一点）
    <python> tools/check_portable.py --root <树> --self-test       # 在**副本**上做每条反证
"""
import argparse
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import control_port_doc    # noqa: E402
import deploy_crt          # noqa: E402
import deploy_qt           # noqa: E402
import portable_common as common
import window_batch           # 那批字节的两格（身份 / 内容摘要）的解析（唯一一份实现，导入时不读仓库）   # noqa: E402
import python_embed        # noqa: E402
import skill_doc           # noqa: E402
import verify_qt           # noqa: E402

#: 开发构建**自己报**的「烘进去的那条 home」（`build/mmdm.exe --python-info` 的那一行）。便携变体的
#: home 是空的（ADR-0015），那一行会打 `(undefined)` —— 那种情况**不算**一份前缀。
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


def check_required(root, manifest):
    """必需组件：两个入口、运行时布局、Qt 白名单、CRT 文件集、许可。-> (rc, [行])"""
    lines = []
    required = [common.CLI_PACKAGE_NAME, common.GUI_PACKAGE_NAME]
    for name in python_embed.exe_root_members():
        required.append(name)
    required += ["%s/%s" % (common.PYTHON_DIR, python_embed.pth_name()),
                 "%s/%s" % (common.PYTHON_DIR, python_embed.zip_name()),
                 "%s/LICENSE.txt" % common.PYTHON_DIR]
    required += list(common.QT_DLL_WHITELIST)
    required += deploy_qt.whitelist_paths()
    required += list(common.CRT_FILES)
    required += [rel for rel, _source in common.LICENSE_ENTRIES]
    required += [entry["path"] for entry in common.PACKAGE_TEXT_FILES]
    missing = [rel for rel in sorted(set(required))
               if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep)))]
    for rel in missing:
        lines.append("[FAIL] the package is missing a required file: %s" % rel)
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
    if missing:
        return 2, lines
    lines.append("[OK] every required file is there: %d (two entry points, the runtime layout, %d Qt entries, %d CRT files, %d licenses, "
                 "%d text files shipped with the package)"
                 % (len(set(required)), len(deploy_qt.whitelist_paths()), len(common.CRT_FILES),
                    len(common.LICENSE_ENTRIES), len(common.PACKAGE_TEXT_FILES)))
    lines.append("[OK] the version agrees in all three places: manifest %s == project %s == %s --version %s"
                 % (packaged_version, project, common.CLI_PACKAGE_NAME, exe_version))
    return 0, lines


#: Qt 插件的目录名（用来判「这一层里的文件是插件」）。
PLUGIN_DIRS = frozenset(directory for directory, _names in common.QT_PLUGIN_WHITELIST)


def is_qt_debug_dll(rel, base, whitelisted):
    """这是不是 Qt 的 **debug** 变体？判据是"它是某个**发布名**加 d 后缀"。

    为什么不用"以 d.dll 结尾"这种写法（**实测踩过**）：qcertonlybackend.dll / qschannelbackend.dll
    也以 d.dll 结尾，那种写法会把真包判红。Qt 的 debug 命名是"发布名 + d"：
    Qt6Cored.dll / qwindowsd.dll / qgifd.dll —— 于是把那个 d 去掉、看剩下的是不是一个发布名，
    正面（是 debug）与反面（不是）都由**同一份白名单**决定。
    """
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
    whitelisted = {name.lower() for name in common.QT_DLL_WHITELIST}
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
        if is_qt_debug_dll(rel, base, whitelisted):
            hits.append("%s (a Qt debug DLL: %s must not go into the package)" % (rel, base))
    lines = ["[FAIL] things that must not be in the package: %s" % item for item in hits]
    if hits:
        return 2, lines
    return 0, ["[OK] everything outside the whitelist is absent (sqldrivers / translations / dxcompiler / debug DLL)"]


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


# ============================ 窗口路径（票 06 的判据 ） ============================
#
# 为什么打包的判据里要有"真的跑一遍窗口"这一条：
#   上一轮的包验收判了三件事 —— 控件树建得起来、真的渲染出图、CLI 能烘焙 —— 三条都真，可是**没有一条
#   看着"点得动"**，于是"菜单是死项"（用户最初的抱怨）从包验收底下走了过去。这一条补的就是它：
#   在**净化环境**里跑包里那个 exe 的 `window_probe` 入口，用 QAction::trigger() **真的**点那几个菜单项，
#   然后判会话状态与"要上传的那批字节"的 sha256。
#
# 三条纪律（与票 09 同源）：
#   ① cwd 在**仓库外**、也在**包外**（判据自己造一个工作目录）；
#   ② 输入（模型 / 动作 / 工程文件）从**包外**带进去：产品那一步只看得见工作目录里的路径；
#   ③ 跑不起来 / 某一步点名拒绝 / 造不出包外的工作目录 ⇒ **红**（不是 skip —— skip 会让它变空洞）。

#: 窗口路径走的是**新入口名**（argv[1]），不是旧的 flag 形态（--window-probe）。
#: 名字只在**判据**这一侧写一份；产品那一份是 src/gui/entries.cpp 的入口表。
WINDOW_PATH_ENTRY = "window_probe"
#: 旧的 flag 形态（判据**不许**用它跑窗口路径 —— 这一族判的就是"走新入口名"）。
WINDOW_PATH_LEGACY_FLAG = "--window-probe"
#: 这条判据带进包外去的两份输入与一个产物。
WINDOW_PATH_MODEL = "single-body-drop.pmx"
WINDOW_PATH_MOTION = "single-body-drop.vmd"
WINDOW_PATH_PROJECT = "window-path.project.json"
WINDOW_PATH_TIMEOUT = 900
FIXTURES_DIR = os.path.join(common.REPO_ROOT, "assets", "fixtures")
#: 票 01 立的**测试注入**（读它的只有一处：src/session/app_session.cpp 的 FileDialogAnswers）：
#: 无头下真对话框没人可点，注入队列就是那条路（与真对话框走的是**同一个**命令）。
DIALOG_ANSWERS_ENV = "MMDM_FILE_DIALOG_ANSWERS"

#: 探针的三行 schema（票 01 固定下来的；谁改了字段名，这条判据先红）。
STEP_RE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S*) "
    r"action=(?P<action>\S*) command=(?P<command>\S*) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>-?\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
ACTION_LINE_RE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
SUMMARY_RE = re.compile(r"^\[OK\]\s+gui window probe: (?P<tail>.*)$")
STATE_FIELD_RE = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S*)")
#: 那一批要上传的字节的两格（身份 / 内容摘要）的解析只有一份实现（tools/window_batch.py）：
#: 谁改了 [VIEWPORT] 那一行的字段名或身份的形状，下面那三条判据先红。
BATCH_IDENTITY_RE = window_batch.IDENTITY_RE
parse_batches = window_batch.parse_batches


def parse_state_text(text):
    """会话状态那一行 -> {字段: 值}（引号去掉）。一处拼写：src/session/app_session.cpp 的 describe_state()。"""
    return {match.group("key"): match.group("value").strip("'")
            for match in STATE_FIELD_RE.finditer(text)}


def parse_steps(blob):
    """探针的 [STEP] 行 -> [字段字典]（顺序就是 op 的顺序）。"""
    records = []
    for line in blob.splitlines():
        match = STEP_RE.match(line.strip())
        if not match:
            continue
        fields = match.groupdict()
        fields["state_fields"] = parse_state_text(fields["state"])
        records.append(fields)
    return records


def parse_actions(blob):
    """探针的 `[OK] window action …` 行 -> [{name, menu, command, label, ticket}]。

    这是 app_actions() 的**唯一出口**（那个二进制自己报的清单）—— README 的那一节就是拿它生成的、
    也是拿它对账的；不许在这里再手抄一份中文（抄了就会漂，而这份文档正是"用户看到的名字"）。
    """
    actions = []
    for line in blob.splitlines():
        match = ACTION_LINE_RE.match(line.strip())
        if match:
            actions.append(match.groupdict())
    return actions


def probe_summary(blob):
    """探针的汇总行 -> {字段: 值}（actions / ops / account_lines / record_lines / viewport / uploads / ledger）。"""
    for line in blob.splitlines():
        match = SUMMARY_RE.match(line.strip())
        if match:
            return parse_state_text(match.group("tail"))
    return None


def fixture_facts(fixtures=None):
    """从**资产自己的清单**取这条判据的期望值。-> ({名字: {path, sha256, end_frame}}, [失败行])

    末帧 = 那份 VMD 的 key_frames 里**所有**帧号的最大值（会话的"活末帧"就是从键重算出来的那个数：
    骨 / 形态 / IK / 相机键都算 —— 见 src/session/timeline_edit.cpp 的 true_max_key_frame()）。
    """
    fixtures = fixtures or FIXTURES_DIR
    lines = []
    manifest_path = os.path.join(fixtures, "manifest.json")
    if not os.path.isfile(manifest_path):
        return None, ["[FAIL] the source of the expected values is not there: %s (the asset manifest: both the last frame and the sha256 come from it)" % manifest_path]
    try:
        manifest = common.read_json(manifest_path)
    except (ValueError, OSError) as exc:
        return None, ["[FAIL] %s is unreadable: %s" % (manifest_path, exc)]
    entries = {}
    for entry in manifest.get("fixtures", []):
        entries[os.path.basename(entry.get("path", ""))] = entry
    facts = {}
    for name in (WINDOW_PATH_MODEL, WINDOW_PATH_MOTION):
        path = os.path.join(fixtures, name)
        entry = entries.get(name)
        if entry is None:
            lines.append("[FAIL] the manifest has no entry for %s (an expected value with no source)" % name)
            continue
        if not os.path.isfile(path):
            lines.append("[FAIL] the input is not there: %s?" % path)
            continue
        digest = common.sha256_file(path)
        # 提交字节的锚有两个来源，按清单自己的规矩取 ：登记了 pollution 的样机，**提交的那份字节**
        #   是当时真正喂给 MMD 的冻结字节（pollution.frozen_sha256），sha256 是现在这个写手会产出的
        #   那一份 —— 两者对那 9 份**刻意不同**（assets/fixtures/README.md 有账）。
        committed = (entry.get("pollution") or {}).get("frozen_sha256") or entry.get("sha256")
        if committed != digest:
            lines.append("[FAIL] the bytes of %s are not the ones the manifest says (the anchor of the committed bytes %s, on disk %s)"
                         % (path, committed, digest))
            continue
        frames = []
        for value in (entry.get("key_frames") or {}).values():
            frames += [int(frame) for frame in value]
        facts[name] = {"path": path, "sha256": digest,
                       "end_frame": max(frames) if frames else 0}
    if lines:
        return None, lines
    return facts, lines


def model_facts(name=WINDOW_PATH_MODEL, fixtures=None):
    """票 07 那条路关于**测试样机**的期望值，从**资产自己的清单**取。-> ({path, sha256, bones}, [失败行])

    为什么读清单而不是在这里写一个数：装载那条读数要判的是"这棵树真的把这个样机装进会话了"，
    而这个样机有几个骨是**资产的事实**（assets/fixtures/manifest.json 的 counts.bones）——
    判据手抄一个 3，资产一改就漂成一句谎话。
    """
    fixtures = fixtures or FIXTURES_DIR
    path = os.path.join(fixtures, name)
    manifest_path = os.path.join(fixtures, "manifest.json")
    if not os.path.isfile(manifest_path):
        return None, ["[FAIL] the source of the expected values is not there: %s (the asset manifest: the bone count and the sha256 both come from it)" % manifest_path]
    try:
        manifest = common.read_json(manifest_path)
    except (ValueError, OSError) as exc:
        return None, ["[FAIL] %s is unreadable: %s" % (manifest_path, exc)]
    entry = None
    for candidate in manifest.get("fixtures", []):
        if os.path.basename(candidate.get("path", "")) == name:
            entry = candidate
            break
    if entry is None:
        return None, ["[FAIL] the manifest has no entry for %s (an expected value with no source)" % name]
    if not os.path.isfile(path):
        return None, ["[FAIL] the input is not there: %s" % path]
    digest = common.sha256_file(path)
    committed = (entry.get("pollution") or {}).get("frozen_sha256") or entry.get("sha256")
    if committed != digest:
        return None, ["[FAIL] the bytes of %s are not the ones the manifest says (the anchor of the committed bytes %s, on disk %s)"
                      % (path, committed, digest)]
    bones = (entry.get("counts") or {}).get("bones")
    if not isinstance(bones, int) or isinstance(bones, bool):
        return None, ["[FAIL] the manifest does not say how many bones %s holds (counts.bones): the loading reading would have no source" % name]
    return {"path": path, "sha256": digest, "bones": bones}, []


def window_path_ops(inbox, project, scrub):
    """这条判据的 op 脚本（**唯一一份**：文档、票面、判据都引它）。

    走的是**菜单项**（`trigger:mmdm_action_*`）而不是绕开菜单的旁路 —— 判的就是"点得动"。
    **顺序必须与 window_path_answers() 的消耗顺序一致**：4 个 trigger 依次吃掉队列里的 4 个路径。
    """
    model = os.path.join(inbox, WINDOW_PATH_MODEL)
    motion = os.path.join(inbox, WINDOW_PATH_MOTION)
    return [
        "trigger:mmdm_action_import_pmx",           # ① 菜单：导入 PMX 模型（答案队列 #1 = 模型）
        "trigger:mmdm_action_import_vmd",           # ① 菜单：导入 VMD 动作（队列 #2 = 动作）
        "frame:%d" % scrub,                         # ② 擦洗（不是 0、也不是末帧）
        "trigger:mmdm_action_save_project",         # ③ 菜单：保存工程（队列 #3 = 工程文件）
        "frame:0",                                  #    回到第 0 帧（第 1 步的内容摘要应当逐字回来）
        "trigger:mmdm_action_open_project",         # ③ 菜单：打开工程（队列 #4 = 同一个文件）
        "frame:%d" % scrub,                         # ③ 同一帧、同一批字节，必须逐字相同
        "trigger:mmdm_action_new_project",          # ④ 菜单：新建工程（会话真的回到空）
    ]


def window_path_answers(inbox, project):
    """对话框答案队列（**与 window_path_ops 的 4 个 trigger 一一对应**）。"""
    return [os.path.join(inbox, WINDOW_PATH_MODEL),
            os.path.join(inbox, WINDOW_PATH_MOTION),
            project,
            project]


def run_window_probe(root, ops, answers=(), cwd=None, timeout=WINDOW_PATH_TIMEOUT, env=None,
                       entry=WINDOW_PATH_ENTRY):
    """跑一次**包里那个** GUI 的 window_probe 入口（净化环境 + cwd 在包外）。-> (rc, 原始输出)。

    env 给「那次读额外要的东西」用 —— 语言由调用方**点名**之后传进来（见 packaged_actions 与
    common.render_env），这里不替谁猜一种。
    """
    exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)
    #   新入口名形态：argv[1] 是**入口名**（window_probe），不是旧的 flag 形态（--window-probe）。
    #   票 15 第一项判的就是这件事，所以 argv 的第一格由常量给，不在这里手写字符串。
    argv = [exe, entry]
    for op in ops:
        argv += ["--op", op]
    extra = {DIALOG_ANSWERS_ENV: ";".join(answers)} if answers else None
    env = env if env is not None else common.purified_env(extra)
    workdir = cwd or os.path.dirname(exe)
    try:
        proc = subprocess.run(argv, cwd=workdir, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run %r: %s" % (argv, exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def packaged_actions(root, language, timeout=WINDOW_PATH_TIMEOUT):
    """跑一次包里那个 GUI（**一个无害的 op**），把 app_actions() 那张表**用点名的那种语言**读回来。

    语言是**必填参数**：包要装每一种语言，而那次读的每个字节都会进包 —— 不点名就让它跟着构建机的
    区域走，正是要消灭的那件事（所以这里不给默认值）。

    -> (actions, [失败行])。**它不判别的任何事**：读的是那个二进制自己报的菜单清单（README 与判据
    都靠它 —— 一处来源）。跑不起来 ⇒ 空表 + 点名的失败行（调用方红，不许当成"没有这一条"）。
    """
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return [], ["[FAIL] cannot create a working directory outside the package and outside the repository (reading the menu listing means running that exe there): %s"
                    % "; ".join(tried)]
    try:
        rc, blob = run_window_probe(root, ["trigger:mmdm_action_help_about"], cwd=work,
                                    timeout=timeout, env=common.render_env(language))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if rc != 0:
        return [], ["[FAIL] %s window_probe will not run (rc=%d): %s"
                    % (common.GUI_PACKAGE_NAME, rc, blob.strip().replace("\n", " | ")[:400])]
    actions = parse_actions(blob)
    if not actions:
        return [], ["[FAIL] the probe report of %s has not a single menu action (that listing is the only exit of app_actions()): %s"
                    % (common.GUI_PACKAGE_NAME, blob.strip().replace("\n", " | ")[:400])]
    return actions, []


# ============================ 包内那个 GUI 的控制端口（票 15 的第三/第四项） ============================
#
# 这一族与 check_window_path 同形，但驱动的是**另一条缝**：包里的 GUI 起来就监听一个本机端口，
# 一个只用标准库 socket 的客户端发一条 JSON 请求（收一条 JSON 响应）。为什么它属于「包验收」：
# 窗口路径判的是"净化环境里点得动菜单"，端口判的是"净化环境里**外部工具真的驱得动**"——
# 用户拿到包之后第二个会做的事就是拿脚本连它。
#
# 三条纪律（与窗口路径同源，理由见上面那段）：
#   ① 净化环境：**剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_\* 变量**，cwd 在仓库外。
#      净化环境里没有 $MMDM_DATA_DIR，于是产品按「便携」那条路把数据根放在 **exe 旁边** ——
#      那是**包里**。所以判据跑的是**包的一份副本**（复制到仓库外的工作区），绝不改包本身：
#      偏好开关、端口文件与运行期目录全部落在那份副本里，判完删掉。
#   ② 端口号永远是**产品报的那个**：默认那一档**不带 flag**（新装 = 没有偏好文件 + 系统挑一个
#      空闲端口），判据从不假定某个固定端口是空的。注意那一行的 source 判的是「是谁决定的」：
#      带上 --port 0 时它变成 command-line，而「新装默认开」那一档要判的是 default。
#   ③ 跑不起来 / 连不上 / 请求被拒 ⇒ **红**（不是 skip）：这一族的整个意义就是"它真的能用"。

#: stdout 那一行 [PORT] 的形状（产品自己印的 key=value，判据按它读）。
PORT_LINE_RE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
#: 偏好开关那份文件 / 端口号那份文件（相对便携数据根；名字只在**判据**这一侧写一份，
#: 产品那一份是 src/gui/control_port.cpp 的 control_port_preference_file_name()）。
PORT_PREFERENCE_FILE = "control-port"
PORT_PUBLISHED_FILE = "control-port.json"
PORT_TIMEOUT = 180


def port_line_fields(line):
    """stdout 那一行 [PORT] -> {key: value}（双引号那一格原样留着，判据只比内容）。"""
    match = PORT_LINE_RE.match(str(line).strip())
    if match is None:
        return None
    fields = {}
    for piece in match.group("fields").split(" "):
        if "=" not in piece:
            continue
        key, _, value = piece.partition("=")
        fields[key] = value
    return fields


def copy_package_outside(root, work_root):
    """把一棵包树**复制**到仓库外的工作区里，返回那份副本的路径。

    为什么必须复制而不是就地跑：净化环境里没有 $MMDM_DATA_DIR，于是产品按「便携」那条路把
    数据根放在 exe 旁边 —— 也就是**包里**。就地跑会在包里写下 config/control-port.json 与
    config/control-port（偏好开关），那是判据**改了被它判的东西**（还顺手破坏逐字节可复现：
    多出来的运行期文件会进下一次 zip）。所以判据跑副本，判完删掉。
    """
    os.makedirs(work_root, exist_ok=True)
    copy = os.path.join(work_root, os.path.basename(os.path.abspath(root)))
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(os.path.abspath(root), copy)
    return copy


def ask_json_at(port, request, read_timeout=PORT_TIMEOUT):
    """一条请求一封答案：连上、发"紧凑 JSON + NUL"、**不半关**、读到 EOF（票 01 / ADR-0034）。

    半关只是端口接受的**另一种**结束方式：它会把这**条等待答案的连接送进"半关 + 空闲"那个
    会被环境按 120.0 s 拆掉的状态**，答案于是丢在传输里。请求的结束就是那个 NUL 字节。

    两份前端（界面层那台宿主 / 命令行那台宿主）走的是**同一个**线形状，所以这一个函数是判据这一侧
    的那一份实现（PackagedPort 与宿主那一族都引它）。
    """
    payload = json.dumps(request).encode("utf-8")
    sock = socket.create_connection(("127.0.0.1", port), timeout=read_timeout)
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return json.loads(b"".join(chunks).rstrip(b"\x00").decode("utf-8"))


class PackagedPort(object):
    """包内那个 GUI 在**净化环境**里跑起来的那一面：它的端口就是被驱动的那一面。

    它跑的是**包的一份副本**（见 copy_package_outside）：净化环境里数据根跟着 exe 走，
    判据必须能写偏好开关 / 端口文件而不碰包本身。cwd 在仓库外，也不在这棵副本里。
    """

    def __init__(self, copy_root, work_root, argv=None, preference=None, env=None,
                 timeout=PORT_TIMEOUT):
        self.root = os.path.abspath(copy_root)
        self.work = os.path.abspath(work_root)
        os.makedirs(self.work, exist_ok=True)
        #   便携数据根 = exe 旁边（净化环境里没有 $MMDM_DATA_DIR，产品走的就是这一条）。
        self.data = self.root
        if preference is not None:
            self.write_preference(preference)
        self.env = env if env is not None else common.purified_env()
        self.argv = list(argv if argv is not None else [])
        self.proc = subprocess.Popen(
            [os.path.join(self.root, common.GUI_PACKAGE_NAME)] + self.argv,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.work, env=self.env,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        self.lines = []
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.port = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            fields = self._find_port_line()
            if fields is not None:
                if fields.get("listening") == "1":
                    self.port = int(fields.get("port", "0"))
                return
            if self.proc.poll() is not None:
                return
            time.sleep(0.05)

    # ---- 偏好开关与端口文件（都在那份副本的便携数据根里）----
    @property
    def preference_path(self):
        return os.path.join(self.data, "config", PORT_PREFERENCE_FILE)

    def write_preference(self, value):
        os.makedirs(os.path.dirname(self.preference_path), exist_ok=True)
        with open(self.preference_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(value + "\n")

    @property
    def port_file(self):
        path = os.path.join(self.data, "config", PORT_PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, ValueError):
            return None

    # ---- 报出的那一行 ----
    @property
    def stdout_line(self):
        found = self._find_port_line()
        return found

    def blob(self):
        return "\n".join(self.lines)

    def _pump(self):
        try:
            for line in self.proc.stdout:
                self.lines.append(line.rstrip("\n"))
        except Exception:      # noqa: BLE001 —— 管道关了就是读完了
            pass

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                return fields
        return None

    # ---- 一次请求 ----
    def ask_json(self, request, read_timeout=PORT_TIMEOUT):
        """这个端口上的一条请求：线形状只有一份实现（见 ask_json_at）。"""
        return ask_json_at(self.port, request, read_timeout)

    @staticmethod
    def connect_refused(port, timeout=5):
        """连那个端口 ⇒ 必须是**看得见的**失败（抛 OSError），不是静默地把请求丢掉。"""
        probe = socket.socket()
        probe.settimeout(timeout)
        try:
            probe.connect(("127.0.0.1", port))
        except OSError:
            return True, "refused the connection"
        finally:
            probe.close()
        return False, "it connected: somebody is listening on that port"

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=30)
        except Exception:      # noqa: BLE001 —— 关掉自己起的进程，失败就硬杀
            try:
                self.proc.kill()
            except Exception:
                pass
        self._reader.join(timeout=10)
        if self.proc.stdout is not None:
            #   关掉它自己起的那个管道（不关的话 unittest 会报 ResourceWarning，而那会让整跑的输出
            #   变脏 —— 判据自己的噪声不许盖住产品的结论）。
            try:
                self.proc.stdout.close()
            except Exception:  # noqa: BLE001
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False


def check_window_path_entry_name(root, work_root=None, timeout=WINDOW_PATH_TIMEOUT):
    """票 15 第一项 窗口路径走**新入口名**：包里那个 GUI 的 argv[1] 是入口名，不是旧的 flag 形态。

    判两件事（各有一个会失败的路径）：
      ① 正控：新入口名那条路**真的**跑得起来（一条无害的 op，净化环境 + cwd 在包外），
         而它报出的东西与 check_window_path 判的是同一批读数（会话状态 + 要上传那批字节的
         sha256）—— 判据的形状不变。
      ② 反向：旧的 flag 形态**不再**被接受（rc=2 且点名是哪个 flag 不认识）。这一条是"判据不许
         靠旧拼写蒙对"的保证：如果哪天 flag 形态又被接上去了，这条红。
    -> (rc, [行], 探针原始输出)
    """
    root = os.path.abspath(root)
    lines = []
    exe = os.path.join(root, common.GUI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return 2, ["[FAIL] window path entry name: the package has no %s" % common.GUI_PACKAGE_NAME], ""

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] window path entry name: cannot create a working directory outside the package and outside the repository: %s"
                               % "; ".join(tried)], ""
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] window path entry name: the working directory %s is inside %s" % (work_root, inside[0])], ""
    try:
        #   一条无害的 op（点"关于"那个菜单项）：它不碰会话也不碰视口，于是这一臂只判"入口跑不跑得起来
        #   + 判据读的那几格还在不在"，不重复 check_window_path 的那 8 条 op。
        probe_op = "trigger:mmdm_action_help_about"
        rc_new, blob = run_window_probe(root, [probe_op], cwd=work_root, timeout=timeout)
        note(rc_new == 0,
             "the new entry name %s works (rc=0; the packaged binary accepts this argv[1])" % WINDOW_PATH_ENTRY,
             "the new entry name %s does not work (rc=%s): %s" % (WINDOW_PATH_ENTRY, rc_new, blob.strip()[-300:]))
        summary = probe_summary(blob)
        #   帮助是**窗口自己的事**：它恰好写一行账，而那一行进前端记录、不进会话账 ——
        #   所以这一格现在同时报两列的行数，判据按两列判。
        note(summary is not None and summary.get("account_lines") == "0"
             and summary.get("record_lines") == "1",
             "the probe reported that verdict line (%s)" % json.dumps(summary, ensure_ascii=False)[:180],
             "the new entry name ran but did not report that verdict line (the shape of the criterion changed:"
             " a help trigger writes exactly one line, and it belongs to the front-end record): %r" % summary)
        #   判据的形状不变：check_window_path 判的是**会话状态**与**要上传那批字节的 sha256**，
        #   所以这一格探针输出里必须有那两样东西（字段名由同一个正则解析，判据不许换读法）。
        steps = parse_steps(blob)
        shape = steps[0] if steps else {}
        note(shape.get("state_fields", {}).get("has_session") in ("0", "1"),
             "the session-state field is still there (has_session=%r): the half the criterion reads has not changed"
             % shape.get("state_fields", {}).get("has_session"),
             "the session state cannot be read in the probe output (the has_session field is missing): %r" % sorted(shape))
        note("upload" in shape,
             "the sha256-of-the-bytes-to-upload field is still there (upload=%r): the other half the criterion reads has not changed" % shape.get("upload"),
             "upload=%r cannot be read in the probe output => the half judge_window_path judges is gone" % shape.get("upload"))
        rc_old, blob_old = run_window_probe(root, [probe_op], cwd=work_root, timeout=timeout,
                                            entry=WINDOW_PATH_LEGACY_FLAG)
        note(rc_old == 2 and WINDOW_PATH_LEGACY_FLAG in blob_old,
             "the old flag shape %s is no longer accepted (rc=2, naming which flag it does not know)" % WINDOW_PATH_LEGACY_FLAG,
             "the old flag shape %s still works (rc=%s): %s"
             % (WINDOW_PATH_LEGACY_FLAG, rc_old, blob_old.strip()[-300:]))
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines, blob if "blob" in dir() else ""
    lines.append("[OK] the window path goes through the new entry name %s (the old %s shape is refused by name by that binary)"
                 % (WINDOW_PATH_ENTRY, WINDOW_PATH_LEGACY_FLAG))
    return 0, lines, blob if "blob" in dir() else ""


def check_control_port_in_purified_env(root, work_root=None, timeout=PORT_TIMEOUT):
    """票 15 净化环境里：包里那个 GUI 的控制端口**默认开**、连得上、跑得通一条请求。

    净化环境由 common.purified_env() 给（剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_* 变量），
    cwd 在仓库外，跑的是**包的一份副本**（净化环境里数据根跟着 exe 走，就地跑会改包）。
    **不带任何 flag**：那是"新装"那一档（没有偏好文件 ⇒ 默认开），端口号由系统挑一个空闲的。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = ["[INFO] control port: sanitized environment (PATH=%s; no MMDM_* at all); it runs a copy of the package and the criterion does not modify the package"
             % common.purified_env()["PATH"]]
    if not os.path.isfile(os.path.join(root, common.GUI_PACKAGE_NAME)):
        return 2, lines + ["[FAIL] control port: the package has no %s" % common.GUI_PACKAGE_NAME]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] control port: cannot create a working directory outside the package and outside the repository -- the premise of this criterion"
                               "is that both the cwd and the data root are outside the repository. Candidates tried: %s" % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] control port: the working directory %s is inside %s" % (work_root, inside[0])]
    port = None
    try:
        copy = copy_package_outside(root, work_root)
        with PackagedPort(copy, work_root, timeout=timeout) as session:
            reported = session.stdout_line or {}
            lines.append("[INFO] the control port line: %s" % (session.blob().splitlines()[:1] or ["(none)"])[0])
            ok = note(reported.get("listening") == "1",
                      "the port is on by default in the sanitized environment: %s" % json.dumps(reported, ensure_ascii=False)[:220],
                      "the port is not on in the sanitized environment (the preference switch has to default to on): %s"
                      % json.dumps(reported, ensure_ascii=False)[:220])
            ok &= note(reported.get("source") == "default",
                       "with no preference file source=default (a fresh install defaults to on): %r" % reported.get("source"),
                       "no preference file yet source=%r (it should be default)" % reported.get("source"))
            ok &= note(reported.get("address") == common.LOOPBACK_ADDRESS,
                       "it binds the loopback address: %r" % reported.get("address"),
                       "the bound address is not loopback: %r" % reported.get("address"))
            port = session.port
            ok &= note(isinstance(port, int) and port > 1,
                       "the port number is the one the product reported: %s" % port,
                       "that line did not report a connectable port number: %r" % reported.get("port"))
            published = session.port_file
            ok &= note(published is not None and int(published.get("port", 0)) == port,
                       "the %s in the portable data directory reports the same number: %s" % (PORT_PUBLISHED_FILE, port),
                       "the portable data directory has no %s (or the number does not match): %r" % (PORT_PUBLISHED_FILE, published))
            if isinstance(port, int) and port > 1:
                response = session.ask_json({"op": "status"})
                ok &= note(response.get("ok") is True and response.get("protocol") == common.PORT_PROTOCOL,
                           "one status request went through: protocol=%s ok=%s exit_code=%s"
                           % (response.get("protocol"), response.get("ok"), response.get("exit_code")),
                           "one status request did not go through: %s"
                           % json.dumps(response, ensure_ascii=False)[:220])
                ok &= note(int(response.get("port", 0)) == port,
                           "the port number in the response is the same as that line: %s" % port,
                           "the port number %r in the response and the %s on that line are not the same"
                           % (response.get("port"), port))
                refused = session.ask_json({"op": "run_operator",
                                            "operator": "no_such_operator_in_the_package_acceptance"})
                ok &= note(refused.get("refused") is True and refused.get("exit_code") == 2,
                           "an unknown operator is refused by name and the exit code is 2: %s"
                           % str(refused.get("refusal"))[:140],
                           "the unknown operator was not refused: %s" % json.dumps(refused, ensure_ascii=False)[:220])
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the control port is usable in the sanitized environment: on by default => connectable => one request goes through => the refusal carries an exit code")
    return 0, lines


def check_control_port_preference_off(root, work_root=None, timeout=PORT_TIMEOUT):
    """票 15 偏好开关写成 off 之后，净化环境里**连不上**，而那是**看得见**的失败（点名原因）。

    "看得见"判两样：① 那一行明说 listening=0 并点名是那份偏好文件；② 连那个端口真的被拒绝
    （抛 OSError，而不是静默把请求丢掉）。控制组：1 号端口本来就通，那一臂不许靠它成立。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = []
    if not os.path.isfile(os.path.join(root, common.GUI_PACKAGE_NAME)):
        return 2, ["[FAIL] control port: the package has no %s" % common.GUI_PACKAGE_NAME]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    control_refused, control_why = PackagedPort.connect_refused(1)
    note(control_refused, "control group: port 1 is unreachable to begin with (that arm does not rest on it)",
         "the control group broke down: port 1 actually connected (%s)" % control_why)

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] control port: cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    try:
        copy = copy_package_outside(root, work_root)
        #   先原样开一次（拿到产品挑的那个号，并证明那个号上**有人**在听），再在**同一棵副本**里
        #   把偏好开关写成 off 重开一次，断言那个号上**没有人在听** —— 于是"连不上"判的是产品，
        #   不是碰巧，也不是"那个号本来就不通"。
        with PackagedPort(copy, work_root, timeout=timeout) as on_session:
            taken = on_session.port
            ok = note(isinstance(taken, int) and taken > 1,
                      "positive control: opened as it is, the product reported a port number: %s" % taken,
                      "positive control: opening it as it is yields no connectable port number: %r" % (on_session.stdout_line or {}))
            listening_before, _why = (PackagedPort.connect_refused(taken)
                                      if isinstance(taken, int) and taken > 1 else (None, "no number"))
            ok &= note(listening_before is False,
                       "positive control: somebody really is listening on that port (so the failed connection below is the product behaviour): %s" % taken,
                       "the positive control broke down: nobody was listening on %s to begin with, so that arm judges nothing" % taken)
            on_session.close()
            #   正控那一次是我们**硬结束**的（terminate），产品没走到"窗口正常关掉时删掉它"那一步，
            #   于是它那份端口文件留在副本里。它是上一场的残留，不是这一场写的 ——
            #   "关着就不写端口文件"这一条要判的是**这一场**，所以先把这块残留删掉。
            stale = os.path.join(copy, "config", PORT_PUBLISHED_FILE)
            if os.path.isfile(stale):
                os.remove(stale)
        off_session = PackagedPort(copy, work_root, preference="off", timeout=timeout)
        try:
            reported = off_session.stdout_line or {}
            note(reported.get("listening") == "0",
                 "after the preference switch is written as off that line says outright listening=0: %r" % reported.get("listening"),
                 "the preference switch says off while that line says the port is listening: %r" % json.dumps(reported, ensure_ascii=False)[:200])
            note(reported.get("source") == "preference",
                 "source=preference (it names that the preference file decided it): %r" % reported.get("source"),
                 "source=%r (it should be preference)" % reported.get("source"))
            reason = str(reported.get("reason", ""))
            note(PORT_PREFERENCE_FILE in reason,
                 "that line names the reason (%s): %s" % (PORT_PREFERENCE_FILE, reason[:140]),
                 "that line does not name which file decided it: reason=%r" % reason[:160])
            note(off_session.port_file is None,
                 "with the port off it wrote no %s (that would send a reader to connect to a port that does not exist)" % PORT_PUBLISHED_FILE,
                 "with the port off it still wrote %s: %r" % (PORT_PUBLISHED_FILE, off_session.port_file))
            if ok and isinstance(taken, int) and taken > 1:
                refused, why = PackagedPort.connect_refused(taken)
                note(refused,
                     "after the preference switch is off the connection to %s is refused (a visible failure, not a silent one): %s" % (taken, why),
                     "after the preference switch is off %s actually connected (%s)" % (taken, why))
        finally:
            off_session.close()
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the preference switch off is a **visible** failure: that line names the reason and nobody is listening on that port")
    return 0, lines


# ============================ 包内那个命令行程序当宿主（票 07） ============================
#
# 上面那一族驱动的是**窗口那一台**（GUI 起来自带端口）；这一族驱动的是**另一个入口**：解压出来的
# 那个命令行程序自己那条起会话的手势（`--session start` / `--session stop`）。为什么它也属于
# 「包验收」：用户拿到包之后常常**没有窗口也要一个会话**（脚本、外部 agent、自动化），而这条路要
# 成立得同时满足两件只有在这一层才判得了的事：
#
#   ① 那个 exe 在净化环境里自己就是一台宿主 —— 不依赖本机装的 Qt / Python（PATH 上什么都没有）；
#   ② 它的数据根是**包自己**那一份 —— 解压即用，不往 %LOCALAPPDATA% 里写（净化环境里没有
#      $MMDM_DATA_DIR，产品按「便携」那条路把数据放在 exe 旁边）。
#
# 三条纪律与上面两族同源：
#   * 净化环境（剥掉 PATH 上的 Qt 与 Python、清空全部 MMDM_*）、cwd 在包外、跑的是**包的一份副本**
#     （数据根跟着 exe 走 ⇒ 就地跑会在包里写下 config/control-port.json，那是判据改了它判的东西）；
#   * 期望值来自资产清单（assets/fixtures/manifest.json 的 counts.bones 与 sha256），不在这里手抄；
#   * 起不来 / 连不上 / 装载不了 / 收不掉 ⇒ **红**（不是 skip）：这条判据的整个意义就是"它真的能用"。
#
# 判的是**会话读数与端口状态**（不看像素、不截图，一个 mmdm_gui.exe 都不起）。

#: stdout 那一行 [SESSION] 的形状（产品自己印的 key=value；start / host / stop 三行同一个形状）。
SESSION_LINE_RE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
#: `--data-dir` 报出来的那个根（产品自己说的；判据拿它与那棵副本逐字比）。
DATA_ROOT_LINE_RE = re.compile(r"^\[INFO\] data root: (.+)$", re.M)
#: 这一族要起两个进程（start 一个、stop 一个，而宿主自己是第一个的子进程），界比上面两族宽一点。
HOST_PATH_TIMEOUT = 600
#: 判"那个端口还有人答应吗"的那一次连接：这台机器上连一个没人听的回环端口要 ~2 s 才回拒绝
#: （不是立刻 RST），所以界给宽一点 —— 那不是放宽判据，是"等一个看得见的拒绝"。
PORT_PROBE_TIMEOUT = 10


def one_line(text, limit=400):
    """一行摘要：判词里贴多行输出会把别的读数挤掉，判据判了什么就看不见了。"""
    return " | ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def session_lines(blob):
    """那几行 [SESSION] ... -> [{"verb": ..., "fields": {...}, "raw": ...}]。

    fields 只按 "key=value" 切：reason 那一格带引号与空格，于是它会被切成几段 —— 判据一个字节都
    不读它（措辞只用来报，不用来判）。
    """
    found = []
    for line in (blob or "").splitlines():
        match = SESSION_LINE_RE.match(line.strip())
        if match is None:
            continue
        fields = {}
        for piece in match.group("fields").split(" "):
            if "=" not in piece:
                continue
            key, _, value = piece.partition("=")
            fields[key] = value
        found.append({"verb": match.group("verb"), "fields": fields, "raw": line.strip()})
    return found


def as_count(value):
    """那一格当一个计数读（JSON 里的数、那一行里那个数字串都收）；不是数就给 None ——
    "缺了这一格"与"它是 0"不是同一件事，而这个函数就是那个区别的那一处实现。
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def reported_data_root(blob):
    """`--data-dir` 报出来的那个根；找不到给 None（调用方按"它没说出来"处理，不猜）。"""
    match = DATA_ROOT_LINE_RE.search(blob or "")
    return match.group(1).strip() if match else None


def run_the_packaged_cli(exe, argv, cwd, env=None, timeout=HOST_PATH_TIMEOUT):
    """跑一次包里那个命令行程序（净化环境 + cwd 在包外）。-> (rc, stdout, stderr)"""
    try:
        proc = subprocess.run([exe] + list(argv), cwd=cwd,
                              env=env if env is not None else common.purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", "cannot run %r: %s" % ([exe] + list(argv), exc)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def process_is_there(pid):
    """那个 pid 还在不在进程表里（收掉判据自己起的那台宿主时用；读不到进程表就答"不在"）。"""
    try:
        proc = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300)
    except (OSError, subprocess.SubprocessError):
        return False
    for line in (proc.stdout or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) >= 2 and cells[1] == str(pid):
            return True
    return False


def collect_the_host(cli, work_root, pid, timeout=PORT_TIMEOUT):
    """一条判据红了也不许在机器上留一台没人要的宿主：先礼（那条手势）后兵（taskkill）。"""
    if not pid or not process_is_there(pid):
        return
    run_the_packaged_cli(cli, ["--session", "stop"], work_root, timeout=timeout)
    if process_is_there(pid):
        try:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, text=True,
                           timeout=300)
        except (OSError, subprocess.SubprocessError):
            pass


def check_the_windowless_host_in_a_purified_env(root, work_root=None, fixtures=None,
                                                timeout=HOST_PATH_TIMEOUT):
    """票 07 净化环境里：解压出来的那个命令行程序**真的能当宿主**。

    整条路：`--session start`（后台宿主，终端立刻返回、印出端口与 pid）=> 经控制端口读一次**会话**
    （装载包外带进来的那个测试样机：装载前后那一块会话读数的差）=> `--session stop`（**不带端口号**：
    哪一台由数据根里那份端口文件说）=> 那个端口不再答应、那份文件不在了。

    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = ["[INFO] the windowless host: sanitized environment (PATH=%s; no MMDM_* at all); cwd outside the package and outside the repository; it runs a copy of the package and the criterion does not modify the package"
             % common.purified_env()["PATH"]]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    exe = os.path.join(root, common.CLI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return 2, lines + ["[FAIL] the windowless host: the package has no %s (that is the program this criterion drives)"
                           % common.CLI_PACKAGE_NAME]

    model, more = model_facts(fixtures=fixtures)
    lines += more
    if model is None:
        return 2, lines

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] the windowless host: cannot create a working directory outside the package and outside the repository -- the premise of this criterion is that the cwd and the data root are outside the repository. Candidates tried: %s"
                               % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] the windowless host: the working directory %s is inside %s" % (work_root, inside[0])]

    copy = None
    cli = None
    host_port = None
    host_pid = None
    raw = []
    try:
        copy = copy_package_outside(root, work_root)
        cli = os.path.join(copy, common.CLI_PACKAGE_NAME)
        inbox = os.path.join(work_root, "in")
        os.makedirs(inbox, exist_ok=True)
        brought = os.path.join(inbox, os.path.basename(model["path"]))
        shutil.copyfile(model["path"], brought)
        port_file = os.path.join(copy, "config", PORT_PUBLISHED_FILE)
        lines.append("[INFO] the windowless host: working directory %s; the data root is the package's own copy (%s); the test model is carried in from outside the package (%d bones, sha256 %s)"
                     % (work_root, copy, model["bones"], model["sha256"][:12]))

        #  ① 数据根是**包自己**那一份 —— "解压即用"那句话在判据这一侧就是这个读数。
        rc, blob, err = run_the_packaged_cli(cli, ["--data-dir"], work_root, timeout=timeout)
        raw += [blob, err]
        reported = reported_data_root(blob)
        note(rc == 0 and reported is not None and os.path.normcase(reported) == os.path.normcase(copy),
             "the data root is the package's own (the program reports %s)" % reported,
             "the program (rc=%d) reports the data root %r while the copy of the package is %s -- a package whose data root is not its own is not 'unpack and use': %s"
             % (rc, reported, copy, one_line(err or blob)))

        #  ② `--session start`：后台宿主，终端立刻返回，印出端口与 pid。
        start_rc, start_out, start_err = run_the_packaged_cli(cli, ["--session", "start"], work_root,
                                                             timeout=timeout)
        raw += [start_out, start_err]
        starts = [entry for entry in session_lines(start_out) if entry["verb"] == "start"]
        start = starts[-1] if starts else None
        start_fields = (start or {}).get("fields") or {}
        host_port = as_count(start_fields.get("port"))
        host_pid = as_count(start_fields.get("pid"))
        missing = [name for name in ("address", "port", "protocol", "pid", "authentication")
                   if name not in start_fields]
        started_ok = note(start_rc == 0 and start is not None and not missing,
                          "--session start started a host and printed its port and pid: %s"
                          % ((start or {}).get("raw", "")),
                          "--session start printed no usable start line (rc=%d, stdout=%r, stderr=%r, missing fields=%r):"
                          " the unpacked command line program cannot hold a session"
                          % (start_rc, one_line(start_out, 200), one_line(start_err, 300), missing))
        if start is not None:
            #   那一行在（哪怕它不完整）才逐格判它 —— 一行都没有的时候上面那一句已经点名了原因，
            #   再补两句"这一格是 None"只会把真正的读数挤掉。
            started_ok &= note(isinstance(host_port, int) and 1 <= host_port <= 65535
                               and isinstance(host_pid, int) and host_pid > 0
                               and start_fields.get("authentication") == "none",
                               "the printed port %s and pid %s are numbers, and the line says authentication=%s"
                               % (start_fields.get("port"), start_fields.get("pid"),
                                  start_fields.get("authentication")),
                               "the line does not carry a usable port/pid/authentication: %s"
                               % one_line(start.get("raw", "")))
            started_ok &= note(start_fields.get("protocol") == common.PORT_PROTOCOL
                               and start_fields.get("address") == common.LOOPBACK_ADDRESS,
                               "the line reports the protocol this port speaks (%s) on the loopback address"
                               % common.PORT_PROTOCOL,
                               "the line says protocol=%r address=%r while the wire speaks %s on %s"
                               % (start_fields.get("protocol"), start_fields.get("address"),
                                  common.PORT_PROTOCOL, common.LOOPBACK_ADDRESS))

        #  ③ 端口状态：那份文件与那一行说的是同一件事（"这个数据根上有没有宿主"读的就是它）。
        published = None
        if os.path.isfile(port_file):
            try:
                published = common.read_json(port_file)
            except (ValueError, OSError):
                published = None
        agrees = (isinstance(published, dict)
                  and str(published.get("port", "")) == str(host_port or "")
                  and str(published.get("pid", "")) == str(host_pid or "")
                  and published.get("protocol") == start_fields.get("protocol")
                  and published.get("address") == common.LOOPBACK_ADDRESS
                  and published.get("authentication") == "none")
        note(started_ok and agrees,
             "the data root publishes the host in %s and that file agrees with the printed line field by field"
             % PORT_PUBLISHED_FILE,
             "the data root does not publish the host in %s, or what it says is not what the line said: %r (line %s)"
             % (port_file, published, one_line((start or {}).get("raw", ""), 160)))

        if not started_ok or not host_port:
            lines.append("[FAIL] the windowless host: no host came up, so no reading could be taken over its port"
                         " (the raw run: %s)" % one_line(" / ".join(raw), 500))
        else:
            #  ④ 端口状态那条请求：**控制类**回答 —— 它自己那本账在 control 那一块，答案里没有会话读数。
            status = ask_json_at(host_port, {"op": "status"}, read_timeout=timeout)
            raw.append(json.dumps(status, ensure_ascii=False))
            note(status.get("ok") is True and status.get("protocol") == common.PORT_PROTOCOL,
                 "one status request went through: protocol=%s ok=%s exit_code=%s"
                 % (status.get("protocol"), status.get("ok"), status.get("exit_code")),
                 "one status request did not go through: %s"
                 % one_line(json.dumps(status, ensure_ascii=False), 220))
            note(as_count(status.get("port")) == host_port and as_count(status.get("pid")) == host_pid,
                 "the port status reports the same port %s and pid %s the start line printed" % (host_port, host_pid),
                 "the port status reports port=%r pid=%r while the start line printed %s / %s"
                 % (status.get("port"), status.get("pid"), host_port, host_pid))
            note("state" not in status and isinstance(status.get("control"), dict),
                 "the status answer is a control-class answer: it carries the port's own account and no session readings",
                 "the status answer carries something else (%s): a control-class answer reads no session"
                 % one_line(json.dumps(sorted(status), ensure_ascii=False), 200))

            #  ⑤ 会话读数：装载那个测试样机**之前**这一格是空的，装载**之后**它按资产清单说的那个数
            #     非空 —— 差分就是"真的把它装进会话了"，不是"那条请求答应了"。
            before = ask_json_at(host_port, {"op": "run_operator", "operator": "state",
                                             "context": "invoke"}, read_timeout=timeout)
            raw.append(json.dumps(before, ensure_ascii=False))
            before_state = before.get("state") if isinstance(before.get("state"), dict) else {}
            note(before.get("ok") is True and bool(before_state),
                 "the session can be read over the port before anything is loaded: has_session=%s has_model=%s bones=%s"
                 % (before_state.get("has_session"), before_state.get("has_model"), before_state.get("bones")),
                 "the session readings cannot be read over the port (ok=%r state=%r): %s"
                 % (before.get("ok"), before.get("state"), one_line(json.dumps(before, ensure_ascii=False), 220)))
            note(before_state.get("has_model") is False and as_count(before_state.get("bones")) == 0,
                 "nothing is loaded in that reading yet (has_model=false, bones=0): the loading reading below has a baseline",
                 "the reading taken **before** the model was carried in already says has_model=%r bones=%r: the loading reading below would judge nothing"
                 % (before_state.get("has_model"), before_state.get("bones")))

            opened = ask_json_at(host_port, {"op": "run_operator", "operator": "open_model",
                                             "params": {"path": brought}, "context": "invoke"},
                                 read_timeout=timeout)
            raw.append(json.dumps(opened, ensure_ascii=False))
            note(opened.get("ok") is True and opened.get("exit_code") == 0,
                 "the test model carried in from outside the package was loaded: %s"
                 % one_line(opened.get("text", ""), 200),
                 "loading the test model was not green (ok=%r exit_code=%r refused=%r): %s"
                 % (opened.get("ok"), opened.get("exit_code"), opened.get("refused"),
                    one_line(json.dumps(opened, ensure_ascii=False), 300)))

            after = ask_json_at(host_port, {"op": "run_operator", "operator": "state",
                                            "context": "invoke"}, read_timeout=timeout)
            raw.append(json.dumps(after, ensure_ascii=False))
            after_state = after.get("state") if isinstance(after.get("state"), dict) else {}
            note(after_state.get("has_model") is True and as_count(after_state.get("bones")) == model["bones"],
                 "reading the session over the port now says the model is in it: has_model=true, bones=%s"
                 " (the count the asset manifest gives)" % model["bones"],
                 "the session reading after the load says has_model=%r bones=%r while the manifest says %s bones:"
                 " that model is not really in that session"
                 % (after_state.get("has_model"), after_state.get("bones"), model["bones"]))
            note(os.path.normcase(str(after_state.get("model_path", ""))) == os.path.normcase(brought),
                 "the session names the very file that was carried in from outside the package (%s)" % brought,
                 "the session names %r as its model while the criterion carried %s in: that is not the file this run fed it"
                 % (after_state.get("model_path"), brought))

        #  ⑥ 把它收掉：那条手势**不带端口号**（哪一台由数据根里那份端口文件说）。
        stop_rc, stop_out, stop_err = run_the_packaged_cli(cli, ["--session", "stop"], work_root,
                                                          timeout=timeout)
        raw += [stop_out, stop_err]
        stops = [entry for entry in session_lines(stop_out) if entry["verb"] == "stop"]
        stop = stops[-1] if stops else None
        stop_fields = (stop or {}).get("fields") or {}
        note(stop_rc == 0 and stop is not None and stop_fields.get("exit_code") == "0",
             "--session stop took that host down without being told a port number (it names port=%s)"
             % stop_fields.get("port"),
             "--session stop is not green (rc=%d, stdout=%r, stderr=%r): the host this data root published was not taken down"
             % (stop_rc, one_line(stop_out, 200), one_line(stop_err, 300)))
        note(isinstance(host_port, int) and str(stop_fields.get("port", "")) == str(host_port),
             "the stop line names the port the start line printed (%s): both read the same file" % host_port,
             "the stop line names port=%r while the start line printed %r" % (stop_fields.get("port"), host_port))
        #   它真的走了：那个端口不再答应（这一次连接必须**看得见地失败**），那份文件也不在了。
        #   控制组：上面那几条请求都连在**同一个**端口上 —— 所以"连不上"这次是一个变化，不是碰巧，
        #   也不是"那个端口本来就不通"。
        if host_port:
            refused, why = PackagedPort.connect_refused(host_port, timeout=PORT_PROBE_TIMEOUT)
            note(refused, "after that gesture nobody is listening on 127.0.0.1:%s any more (%s)" % (host_port, why),
                 "127.0.0.1:%s still answers after --session stop (%s): the host did not go down" % (host_port, why))
            note(not os.path.isfile(port_file),
                 "the host left no %s behind on its way out" % PORT_PUBLISHED_FILE,
                 "the host is gone and %s is still there: a stale file sends the next reader to a port that no longer exists"
                 % port_file)

        #  ⑦ 这一跑一个字节都没从仓库里读（cwd 在包外，输入是从包外带进去的那一份）。
        joined = "\n".join(raw).replace("\\", "/")
        note(common.REPO_ROOT.replace("\\", "/") not in joined,
             "nothing in this run names the repository: the host, the inputs and the data root are all outside it",
             "a repository path shows up in what this run said => it read something out of the repository")
    finally:
        if cli is not None:
            collect_the_host(cli, work_root, host_pid, timeout=timeout)
        if made:
            shutil.rmtree(work_root, ignore_errors=True)

    rc = 2 if any(line.startswith("[FAIL]") for line in lines) else 0
    if rc == 0:
        lines.append("[OK] the unpacked command line program is a host in the sanitized environment: --session start"
                     " => the port file and the wire agree => the session readings (a model carried in from outside"
                     " is really in it) => --session stop takes it down and leaves nothing behind")
    return rc, lines


#: 探针打出的那一行界面读数（[I18N] … titles: …）的形状。与 tests/test_82_i18n_catalog.py
#: 的 I18N_TITLES 同形；这里只取判"渲染的是目录里的文本还是 key"要用的那三格。
I18N_TITLES_RE = re.compile(
    r'^\[I18N\] (?P<tag>.+?) titles: window_title="(?P<window_title>[^"]*)" '
    r'menu_titles="(?P<menu_titles>[^"]*)" docks="(?P<docks>[^"]*)"')
#: 那三格分别对应目录里的哪几条 key（窗口标题 / 四个菜单标题 / 三个 dock 标题）。
#: 键与顺序**由目录与产品各给一半**：顺序取的是窗口自己摆的顺序（src/gui/shell.cpp 的
#: add_menu 顺序与三个 dock 的顺序），key 那一列由这份表点���。
CATALOG_TITLE_KEYS = (("window_title", ("window.title",)),
                      ("menu_titles", ("menu.file", "menu.edit", "menu.view", "menu.help")),
                      ("docks", ("dock.outliner", "dock.properties", "dock.help")))


def catalog_rows(path):
    """包内那份目录 -> {key: {lang: text}}（形状与 common.catalog_languages 判的是同一份：
    三个 TAB 分隔的字段、# 开头是注释、空行忽略）。这里读的是**包里那一份**，不是仓库那份。"""
    table = {}
    with io.open(path, encoding="utf-8", errors="strict") as handle:
        for line in handle:
            row = line.rstrip("\n")
            if not row.strip() or row.startswith("#"):
                continue
            fields = row.split("\t")
            if len(fields) != 3:
                raise ValueError("a line of %s does not have three TAB separated fields: %r" % (path, row[:60]))
            table.setdefault(fields[0], {})[fields[1].strip()] = fields[2]
    return table


def i18n_titles(blob):
    """探针输出里那一行界面读数 -> {字段: 文本}（取**最后**一行 after-ops 的：那是 op 跑完之后的状态）。"""
    found = {}
    for line in str(blob).splitlines():
        match = I18N_TITLES_RE.match(line.strip())
        if match:
            found = match.groupdict()
    return found or None


def check_catalog_rendering(root, language=None, work_root=None, timeout=WINDOW_PATH_TIMEOUT):
    """票 15（票 13 的登记项）解压出来的 GUI 在**净化环境**里渲染的是目录里的文本，不是 key。

    三处读数（窗口标题 / 菜单标题 / 面板标题）逐个与**包内那份目录**里同一种语言的文本比。
    期望值来自**包里的资产**（不是仓库那份，也不是手抄的字符串）—— 判据要判的是"包里那份目录
    真的被读到了"，所以两边必须读同一个包。

    红的三条路：① 目录不在包里（点那份文件）；② 渲染出来的是 key 而不是文本（点哪一格）；
    ③ 探针没打出那一行读数。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = []
    catalog_rel = common.I18N_CATALOG_REL.replace("/", os.sep)
    catalog_path = os.path.join(root, catalog_rel)
    language = language or (common.package_languages() or ("en",))[0]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    if not os.path.isfile(catalog_path):
        return 2, ["[FAIL] the interface text catalog is not in the package: %s -- tr() looks for it at <exe dir>/%s, "
                   "without it every menu item in the window renders as a key" % (catalog_rel, common.I18N_CATALOG_REL)]
    try:
        table = catalog_rows(catalog_path)
    except (OSError, ValueError) as exc:
        return 2, ["[FAIL] the interface text catalog inside the package is unreadable (%s): %s" % (catalog_rel, exc)]

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] interface text: cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] interface text: the working directory %s is inside %s" % (work_root, inside[0])]
    try:
        #   语言是**点名**的（不点名就让它跟着构建机的区域走，那正是要消灭的那件事）；
        #   环境是净化环境 + 那一格 —— 除此之外与窗口路径那条判据用同一个构造。
        rc, blob = run_window_probe(root, ["trigger:mmdm_action_help_about"], cwd=work_root,
                                    timeout=timeout, env=common.render_env(language))
        if rc != 0:
            return 2, lines + ["[FAIL] the %s entry point of the packaged GUI will not run (rc=%d): %s"
                               % (WINDOW_PATH_ENTRY, rc, blob.strip()[-300:])]
        titles = i18n_titles(blob)
        if titles is None:
            return 2, lines + ["[FAIL] the probe did not print that interface reading line ([I18N] ... titles: ...): %s"
                               % blob.strip()[-300:]]
        for field, keys in CATALOG_TITLE_KEYS:
            want = [str(table.get(key, {}).get(language, "")) for key in keys]
            got = [piece for piece in titles.get(field, "").split("\n") if piece != ""]
            if field == "menu_titles":
                got = got[0].split(",") if got else []
            elif field == "docks":
                got = got[0].split("|") if got else []
            elif field == "window_title":
                got = [got[0]] if got else []
            as_keys = [piece for piece in got if piece in keys]
            note(not as_keys,
                 "%s renders the text from the catalog (%s): %s" % (field, "、".join(keys), " / ".join(got)),
                 "%s rendered a key instead of text: %r (in the packaged %s the %s text for %s is %r)"
                 % (field, got, catalog_rel, "、".join(keys), language, want))
            note(got == want,
                 "%s is verbatim identical to the packaged catalog (%d entries)" % (field, len(want)),
                 "%s disagrees with the packaged catalog: reading=%r expected=%r" % (field, got, want))
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the interface text catalog really was read: the window title, the menu and the panel title all render text (language %s)"
                 % language)
    return 0, lines


def judge_window_path(blob, ops, expect_end, scrub, project_path, fixtures_source=None):
    """读探针的原始输出，判那三件事（+ 新建）。-> [行]（有 [FAIL] ⇒ 红）。"""
    lines = []
    steps = parse_steps(blob)

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    if len(steps) != len(ops):
        note(False, "", "window path: the probe reported only %d ops while the script has %d (did it crash? was it refused?) -- the raw output is above"
             % (len(steps), len(ops)))
        return lines

    #   ---- 下面三条判据读的就是这里那两格：那一批批字节的**内容摘要**（探针自己点名算的那 64 位）与
    #   它属于哪一帧。身份那一格（[STEP] 行的 upload=）只判形状：它回答"是不是刚交过来的那一批"，
    #   里面有只增的序号 ⇒ 同一帧两次读必然不同，拿它比"字节变没变"既会永远红、又会永远绿。
    batches = parse_batches(blob)

    def batch_digest(index):
        return (batches.get(index) or {}).get("conclusion_batch_sha256") or "-"

    #   ---- 那三条判据读的四个 op（按 window_path_ops 的顺序点名）：导入之后的第一帧、擦洗到的那一帧、
    #   回到第 0 帧、存读之后再擦洗到同一帧。别的 op（例如新建工程之后）本来就没有东西可画。
    READ_OPS = (0, 2, 4, 6)
    unreadable = [index for index in READ_OPS if batch_digest(index) == "-"]
    note(not unreadable,
         "(0) every op reports the content digest of the batch it would upload: %s"
         % ", ".join("op %d=%s" % (index, batch_digest(index)) for index in range(len(steps))),
         "(0) the probe printed no content digest for op(s) %s: the three checks below read conclusion_batch_sha256"
         " on the [VIEWPORT] row of every op these checks read and cannot say anything without it (a cell that"
         " cannot be read is red here, never a silent pass)" % ", ".join(str(item) for item in unreadable))
    off_frame = [index for index in range(len(steps))
                 if (batches.get(index) or {}).get("conclusion_frame") not in (None, steps[index]["upload_frame"])]
    note(not off_frame,
         "(0) on every op the batch a content digest belongs to is the batch the [STEP] row talks about"
         " (conclusion_frame == upload_frame)",
         "(0) op(s) %s: the [VIEWPORT] row's conclusion_frame disagrees with the [STEP] row's upload_frame -- the"
         " digest read below would belong to another op's batch" % ", ".join(str(item) for item in off_frame))
    not_an_identity = [index for index in READ_OPS if BATCH_IDENTITY_RE.match(steps[index]["upload"]) is None]
    note(not not_an_identity,
         "(0) the batch cell of every op these checks read is an identity (frame / start frame / preview / session"
         " sequence / edit version / counts, no digest in it)",
         "(0) op(s) %s: the batch cell is not an identity: %s -- that cell answers 'is this the batch that was just"
         " handed over', never 'which bytes are these'"
         % (", ".join(str(item) for item in not_an_identity),
            "; ".join("op %d upload=%r" % (item, steps[item]["upload"]) for item in not_an_identity)))

    #   那三条判据要比的四个读数（按 op 序号点名取，读不到就是 "-"）。
    frame_zero_bytes, frame_zero_frame = batch_digest(0), steps[0]["upload_frame"]
    scrub_bytes = batch_digest(2)
    back_zero_bytes = batch_digest(4)
    scrub_back_bytes = batch_digest(6)

    def fields(index):
        step = steps[index]
        return step, {key: value for key, value in step["state_fields"].items()}

    def integer(text):
        try:
            return int(text)
        except (TypeError, ValueError):
            return None

    # ---- ① 导入：菜单里那两项真的做事（不是死项）----
    step, state = fields(0)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_import_pmx"
         and step["command"] == "open_model" and step["account_delta"] == "1",
         "(1) import the PMX (trigger:%s): ok=1 command=open_model account_delta=1" % step["op"],
         "(1) importing the PMX: the verdict of trigger:%s is ok=%s action=%s command=%s account_delta=%s -- "
         "clicking it and nothing happening is exactly what this one has to condemn (the session's own account does not grow by a single line => that entry is not wired to the session)"
         % (step["op"], step["ok"], step["action"] or "-", step["command"] or "-", step["account_delta"]))
    note(state.get("has_session") == "1" and state.get("has_model") == "1"
         and state.get("has_motion") == "0" and (integer(state.get("bones")) or 0) > 0,
         "(1) the session has the model now: has_session=1 has_model=1 has_motion=0 bones=%s model=%s"
         % (state.get("bones"), state.get("model")),
         "(1) the session state after importing the PMX is wrong: has_session=%s has_model=%s has_motion=%s bones=%s"
         % (state.get("has_session"), state.get("has_model"), state.get("has_motion"),
            state.get("bones")))

    step, state = fields(1)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_import_vmd"
         and step["command"] == "open_motion" and step["account_delta"] == "1",
         "① 导入 VMD（trigger:%s）：ok=1 command=open_motion account_delta=1" % step["op"],
         "① 导入 VMD：trigger:%s 的结论是 ok=%s command=%s account_delta=%s"
         % (step["op"], step["ok"], step["command"] or "-", step["account_delta"]))
    note(state.get("has_model") == "1" and state.get("has_motion") == "1",
         "① 会话里有了模型与动作：has_model=1 has_motion=1",
         "① 导入 VMD 之后会话状态不对：has_model=%s has_motion=%s"
         % (state.get("has_model"), state.get("has_motion")))
    note(integer(state.get("end")) == expect_end,
         "① 活末帧 == 动作末帧：end=%s（清单说这份动作的末帧是 %d）" % (state.get("end"), expect_end),
         "① 活末帧 != 动作末帧：end=%s，期望 %d（会话的活末帧是从键重算出来的那个数；"
         "装载记录 load_end=%s 只作诊断）" % (state.get("end"), expect_end, state.get("load_end")))
    note(frame_zero_bytes != "-" and BATCH_IDENTITY_RE.match(step["upload"]) is not None,
         "(1) after the import there is a batch to draw: identity %s (%s vertices / %s indices), and the probe"
         " computed the content digest of that batch itself: %s"
         % (step["upload"], step["upload_vertices"], step["upload_indices"], frame_zero_bytes),
         "(1) after the import there is **no** batch of bytes to draw (upload=%r, conclusion_batch_sha256=%s): the"
         " viewport is empty" % (step["upload"], frame_zero_bytes))

    # ---- ② 擦洗 ⇒ 要上传的那批字节的 sha256 变 ----
    step, state = fields(2)
    note(step["ok"] == "1" and step["command"] == "set_frame"
         and integer(state.get("frame")) == scrub,
         "(2) scrub to frame %d: ok=1 frame=%s" % (scrub, state.get("frame")),
         "(2) scrubbing to frame %d did not work: ok=%s frame=%s" % (scrub, step["ok"], state.get("frame")))
    note(scrub_bytes not in ("-", frame_zero_bytes),
         "(2) the bytes to upload changed after the scrub: %s (frame %s) -> %s (frame %s) -- the picture moves with"
         " the frame" % (frame_zero_bytes, frame_zero_frame, scrub_bytes, step["upload_frame"]),
         "(2) the bytes to upload did **not** change after the scrub (conclusion_batch_sha256 still %s, frame %s):"
         " the frame changed but the picture did not follow" % (scrub_bytes, step["upload_frame"]))

    # ---- ③ 工程文件 存 → 读 ----
    step, _state = fields(3)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_save_project"
         and step["command"] == "save_project",
         "(3) save the project (trigger:%s): ok=1 command=save_project" % step["op"],
         "(3) saving the project: ok=%s action=%s command=%s message=%s"
         % (step["ok"], step["action"] or "-", step["command"] or "-", step["message"]))

    step, state = fields(4)
    note(step["ok"] == "1" and integer(state.get("frame")) == 0 and back_zero_bytes == frame_zero_bytes
         and back_zero_bytes != "-",
         "(3) back at frame 0 the same frame is the same bytes: conclusion_batch_sha256 %s == %s (frame %s)"
         % (back_zero_bytes, frame_zero_bytes, step["upload_frame"]),
         "(3) after going back to frame 0 the batch of bytes for that frame changed: conclusion_batch_sha256=%s"
         " (frame %s) while the frame 0 batch at the start was %s (frame %s) -- the same frame has to be the same"
         " bytes (the rewind computes them again from the same data)"
         % (back_zero_bytes, step["upload_frame"], frame_zero_bytes, frame_zero_frame))

    step, state = fields(5)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_open_project"
         and step["command"] == "open_project" and state.get("from_project") == "1",
         "(3) open the project (trigger:%s): ok=1 command=open_project from_project=1 project=%s"
         % (step["op"], state.get("project")),
         "(3) opening the project: ok=%s action=%s command=%s from_project=%s message=%s"
         % (step["ok"], step["action"] or "-", step["command"] or "-",
            state.get("from_project"), step["message"]))
    note(state.get("has_model") == "1" and state.get("has_motion") == "1"
         and integer(state.get("end")) == expect_end,
         "(3) the project file brought the session back: has_model=1 has_motion=1 end=%s (the same live last frame as before the save)"
         % state.get("end"),
         "(3) the session the project file brought back is wrong: has_model=%s has_motion=%s end=%s (expected %d)"
         % (state.get("has_model"), state.get("has_motion"), state.get("end"), expect_end))

    step, state = fields(6)
    note(step["ok"] == "1" and integer(state.get("frame")) == scrub,
         "(3) after save -> load, scrub to frame %d again: ok=1 frame=%s" % (scrub, state.get("frame")),
         "(3) after save -> load, scrubbing to frame %d did not work: ok=%s frame=%s" % (scrub, step["ok"], state.get("frame")))
    note(scrub_back_bytes == scrub_bytes and scrub_back_bytes != "-",
         "(3) after save -> load the same frame is the same bytes: conclusion_batch_sha256 %s == %s (frame %s)"
         % (scrub_bytes, scrub_back_bytes, step["upload_frame"]),
         "(3) after save -> load the batch of bytes for the same frame differs: conclusion_batch_sha256=%s before the"
         " save, %s after the project was read back (frame %s) -- did the project round trip lose the edit data?"
         % (scrub_bytes, scrub_back_bytes, step["upload_frame"]))

    # ---- ④ 新建工程 ⇒ 会话真的回到空 ----
    step, state = fields(7)
    note(step["ok"] == "1" and step["command"] == "new_project"
         and state.get("has_session") == "0" and state.get("has_model") == "0"
         and state.get("has_motion") == "0",
         "(4) new project (trigger:%s): ok=1 the session is empty again (has_session=0 has_model=0 has_motion=0)"
         % step["op"],
         "(4) new project: ok=%s command=%s has_session=%s has_model=%s has_motion=%s message=%s"
         % (step["ok"], step["command"] or "-", state.get("has_session"), state.get("has_model"),
            state.get("has_motion"), step["message"]))

    # ---- ⑤ 每条 op 恰好一行账，而且这一串 op 每一条都是会话语义的动作（那一行都在会话账里）----
    summary = probe_summary(blob)
    account_lines = int(summary.get("account_lines") or -1) if summary else -1
    record_lines = int(summary.get("record_lines") or -1) if summary else -1
    note(summary is not None and account_lines + record_lines == len(ops),
         "(5) exactly one accounting line per op: account_lines=%s + record_lines=%s (%d ops)"
         % (summary.get("account_lines") if summary else "-",
            summary.get("record_lines") if summary else "-", len(ops)),
         "(5) this run wrote the wrong number of accounting lines: the summary line is %r (exactly one line per"
         " op means %d lines over the two columns together)" % (summary, len(ops)))
    #   这一串 op（导入两次 / 擦洗两次 / 存工程 / 开工程 / 新建工程）每一条都**真的动了会话** ⇒
    #   每一行都在**会话账**里；前端记录那一列一行都没有。
    note(summary is not None and account_lines == len(ops) and record_lines == 0,
         "(5b) every op of this script acted on the session: account_lines=%s, record_lines=%s"
         % (account_lines, record_lines),
         "(5b) some op of this script (every one of them is a session action) did not write its line into the"
         " session's own account: account_lines=%s record_lines=%s (expected %d and 0)"
         % (account_lines, record_lines, len(ops)))

    # ---- ⑥ "没有从仓库里读"的字据：产品那一步只看得见工作目录里的路径 ----
    if fixtures_source:
        note(os.path.normcase(fixtures_source) not in os.path.normcase(blob.replace("/", os.sep)),
             "(6) this run read the inputs from the working directory **outside** the package (the repository %s never showed up in the output)"
             % fixtures_source,
             "(6) the repository input directory %s showed up in the output => that step of the product read from the repository" % fixtures_source)
    return lines


def check_window_path(root, work_root=None, fixtures=None, timeout=WINDOW_PATH_TIMEOUT):
    """票 06 净化环境里真的走一遍**窗口路径**（导入 → 擦洗 → 存/读工程 → 新建）。

    判的是三件事（票面第 1/2/3 条）+ 新建工程，全部由 judge_window_path() 说出来（先红后绿的那条
    判据与正控共用的就是它）。输入从**包外**带进去（从资产清单核对 sha256 之后拷进工作目录），
    cwd 在**包外**（判据自己造），跑不起来就**红**。

    -> (rc, [行], 探针原始输出)
    """
    root = os.path.abspath(root)
    lines = []
    exe = os.path.join(root, common.GUI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return 2, ["[FAIL] window path: the package has no %s (that is what the user double-clicks)" % common.GUI_PACKAGE_NAME], ""

    facts, more = fixture_facts(fixtures)
    lines += more
    if facts is None:
        return 2, lines, ""

    made_work = work_root is None
    if made_work:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] window path: cannot create a working directory outside the package and outside the repository -- the premise of this criterion"
                               "is that the cwd is outside the repository and the inputs are outside the package. Candidates tried: %s" % "; ".join(tried)], ""
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] window path: the working directory %s is inside %s -- the inputs were read from the package or the repository"
                           % (work_root, inside[0])], ""

    inbox = os.path.join(work_root, "in")
    outbox = os.path.join(work_root, "out")
    project = os.path.join(outbox, WINDOW_PATH_PROJECT)
    try:
        for directory in (inbox, outbox):
            os.makedirs(directory, exist_ok=True)
        for name, fact in facts.items():
            shutil.copyfile(fact["path"], os.path.join(inbox, name))
        expect_end = facts[WINDOW_PATH_MOTION]["end_frame"]
        scrub = max(1, expect_end // 2)
        if scrub >= expect_end:
            scrub = max(1, expect_end - 1)
        ops = window_path_ops(inbox, project, scrub)
        answers = window_path_answers(inbox, project)
        lines.append("[INFO] window path: working directory %s (outside the package and outside the repository); the inputs were copied in from %s (model + motion), "
                     "the products land in %s" % (work_root, fixtures or FIXTURES_DIR, outbox))
        lines.append("[INFO] the op script of the window path (the single copy: check_portable.window_path_ops): %s"
                     % " | ".join(ops))
        rc, blob = run_window_probe(root, ops, answers=answers, cwd=work_root, timeout=timeout)
        lines += judge_window_path(blob, ops, expect_end, scrub, project,
                                   fixtures_source=fixtures or FIXTURES_DIR)
        if rc != 0:
            failures = [line for line in blob.splitlines() if line.strip().startswith("[FAIL]")]
            if not failures:
                failures = [blob.strip().replace("\n", " | ")[-300:]]
            lines.append("[FAIL] window path: the probe rc=%d (the entries it named itself are below)" % rc)
            lines += ["[FAIL]   probe: %s" % item for item in failures[:6]]
        if not os.path.isfile(project):
            lines.append("[FAIL] window path: the project file did not land on disk (%s) -- the save-project entry did not really do anything"
                         % project)
        else:
            lines.append("[OK] window path: the project file landed outside the package (%s, %d bytes)"
                         % (project, os.path.getsize(project)))
    finally:
        if made_work:
            shutil.rmtree(work_root, ignore_errors=True)

    rc = 2 if any(line.startswith("[FAIL]") for line in lines) else 0
    if rc == 0:
        lines.append("[OK] the window path works (sanitized environment, cwd outside the package, inputs carried in from outside):"
                     "import -> scrub -> save/load project -> new, the session state and the upload identity both line up")
    return rc, lines, blob


def package_catalog(root):
    """包内那份界面文案目录的路径：README 的标题与每一句都从**包里这一份**取（窗口读的是同一个文件）。"""
    return os.path.join(os.path.abspath(root), common.I18N_CATALOG_REL.replace("/", os.sep))


def catalog_row(root, key, language):
    """包内那份目录里的一句。-> (那一句 或 None, [失败行])

    目录不在 / 读不成形 ⇒ 红并点名（默认参数 path=None 指的是仓库那一份，包内这一份必须显式点名）。
    """
    try:
        return common.catalog_text(key, language, package_catalog(root)), []
    except ValueError as exc:
        return None, ["[FAIL] %s" % exc]


def check_readme_walkthrough(root, language, actions=None, timeout=WINDOW_PATH_TIMEOUT):
    """包内 README 的"怎么用"那一节 vs 菜单（**同一份来源**），**逐一种语言**判。

    那一节的**显示文本**是打包时从**包内那个二进制自己**用**点名的那种语言**报的 app_actions()
    渲染出来的（见 tools/pack_portable.py 的 assemble），这里再把它与**同一个**报告**双向**对账：
    少一条、多一条、顺序不对、哪一条没人话，都红并点名是哪一项（手抄两份的话，第一条和第二条永远
    对不上而没人发现）。

    票 02 起那一节的标题是按语言从目录取的一句，所以判据也从**包内那份目录**取同一个标题来定位
    （那一节本身没有变：判的还是"文档里印的名字 == 菜单里印的名字"）。

    actions=None ⇒ 自己用这一种语言跑一次探针把那张表拿回来（**反证**与独立调用走这条路）。
    -> (rc, [行])
    """
    lines = []
    readme_name = common.readme_name(language)
    readme = os.path.join(os.path.abspath(root), readme_name)
    if not os.path.isfile(readme):
        return 2, ["[FAIL] the package has no %s (the one for language %s) -- it is the copy **aimed at users**"
                   "(how to install a model and a motion after a double click)" % (readme_name, language)]
    try:
        with io.open(readme, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as exc:
        return 2, ["[FAIL] %s is unreadable: %s" % (readme, exc)]
    heading, problems = catalog_row(root, common.WALKTHROUGH_HEADING_KEY, language)
    lines += problems
    if problems:
        return 2, lines
    if heading is None:
        return 2, lines + ["[FAIL] the catalog inside the package has no %s row for %s: that copy of the README was rendered "
                           "from a catalog that cannot say what that section is called"
                           % (common.WALKTHROUGH_HEADING_KEY, language)]
    if actions is None:
        actions, more = packaged_actions(root, language, timeout=timeout)
        lines += more
        if not actions:
            return 2, lines
    bullets = common.readme_walkthrough(text, heading)
    if bullets is None:
        return 2, lines + ["[FAIL] %s has no such section (heading: %s) -- how to install a model and a motion after a double click "
                           "lives in it, and without it the user can only guess"
                           % (readme_name, heading)]
    got = [label for label, _note in bullets]
    want = [action["label"] for action in actions]
    for label in want:
        if label not in got:
            lines.append("[FAIL] that README section does not have this entry: %s (the menu has it -- the user can click it, the document does not say it)"
                         % label)
    for label in got:
        if label not in want:
            lines.append("[FAIL] that README section lists this entry: %s, yet the menu does **not** have it (the document says it, "
                         "the user cannot click it)" % label)
    for index, (left, right) in enumerate(zip(want, got)):
        if left != right:
            lines.append("[FAIL] the order of that README section disagrees with the menu: README entry %d is %r, "
                         "in the menu it is %r" % (index + 1, right, left))
            break
    for label, note in bullets:
        if not note:
            lines.append("[FAIL] the entry %r in that README section has not a single line of explanation (only a name, no how to use it)"
                         % label)
    if lines:
        return 2, lines
    lines.append("[OK] the section of %s (language %s) is **verbatim identical** to the menu: %d entries (the order matches too; both sides come from the"
                 "binary app_actions() reported by the binary itself in that language)" % (readme_name, language, len(want)))
    return 0, lines


#: 包根上那些「README 的语言版本」长什么样（判语言集合两向时按它认）。
README_PREFIX = "README"
README_SUFFIX = ".txt"

def check_readmes(root, languages=None, timeout=WINDOW_PATH_TIMEOUT):
    """包里**每一种语言**的 README：语言集合两向 + 每一份与菜单逐字一致。-> (rc, [行])

    语言那份名单的唯一来源是包内那份语言目录（common.package_languages()）：包里多一种语言而没渲染，
    或者渲染了一种语言而目录里没有，两边都红并点名是哪一种。
    """
    languages = tuple(languages or common.package_languages())
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable, and every byte of it read has to go into the package)"]
    wanted = dict(zip(languages, common.readme_versions(languages)))
    found = set(name for name in common.walk_files(root)
                   if name.startswith(README_PREFIX)
                   and name.endswith(README_SUFFIX))
    lines = []
    for language in languages:
        name = wanted[language]
        if name not in found:
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
    for name in sorted(found - set(wanted.values())):
        lines.append("[FAIL] the package has %s but it corresponds to no language (the language catalog does not list it)" % name)
    if lines:
        return 2, lines
    for language in languages:
        rc, more = check_readme_walkthrough(root, language, timeout=timeout)
        lines += more
        if rc != 0:
            return rc, lines
    lines.append("[OK] one README per language in the package: %s"
                 % ", ".join("%s -> %s" % (language, wanted[language])
                           for language in languages))
    return 0, lines

def check_readme_language_scope(root, languages=None, timeout=WINDOW_PATH_TIMEOUT):
    """README 的**按语言范围**：整份都按语言（票 02 把票 15 那条二选一从 (b) 改成了 (a)）。

    票 15 那一条钉的是 (b) —— "只有菜单那一节按语言，散文逐字节相同"。票 02 把散文也翻了
    （README 的每一句都从包内那份界面文案目录的**这一种语言**那一列取，见 tools/pack_portable.py 的
    readme_text），所以那一条必须连同文档一起改成 (a) —— 它的注释里当时就写着这句话。判的**还是同一件事**：
    每一种语言的那一份，读起来就是那一种语言；换的是锚（从"只有菜单那一节不同"改成"每一句都是那一列的话"）。

    判两向：
      ① 这一份 README 里，目录中每一条 readme.* 的话都要在**这一种语言**下出现 —— 少一节、少一句 ⇒ 红；
      ② 反过来，这一份里**不许**出现另一种语言的那一句（那一列与这一列文本不同时才算：品牌名这类两列
         相同的句子不算）—— 「两份 README 长得一样」正是这一条要挡住的病，而它现在是**机器读数**。
    菜单那一节仍然由 check_readmes / check_readme_walkthrough 与**那个二进制自己**报的菜单逐字对账
    （那里的牙齿一个字都没松）。判据读的是**包里那份目录**，不是仓库里那份。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    languages = tuple(languages or common.package_languages())
    lines = []
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable)"]
    if not os.path.isfile(package_catalog(root)):
        return 2, ["[FAIL] the package has no %s: the prose of the README is rendered out of it, so without it nobody can "
                   "say which language a copy is in" % common.I18N_CATALOG_REL]
    try:
        table = common.catalog_rows(package_catalog(root))
    except ValueError as exc:
        return 2, ["[FAIL] %s" % exc]
    keys = sorted(key for key, _language in table if key.startswith(common.README_KEY_PREFIX))
    if not keys:
        return 2, ["[FAIL] the catalog inside the package declares not a single %s key: this criterion would then judge an "
                   "empty thing" % common.README_KEY_PREFIX]
    texts = {}
    for key in keys:
        for language in languages:
            row = common.catalog_text(key, language, package_catalog(root))
            if row is None:
                lines.append("[FAIL] the catalog inside the package has no %s row for %s: that copy of the README cannot be in "
                             "that language" % (language, key))
                continue
            texts[(key, language)] = row
    if lines:
        return 2, lines
    for language in languages:
        name = common.readme_name(language, languages)
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
            continue
        with io.open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        for key in keys:
            want = texts[(key, language)]
            if want not in text:
                lines.append("[FAIL] %s does not carry this sentence of the catalog (%s, language %s): the prose of that copy is "
                             "not the one that language reads: %r" % (name, key, language, want[:60]))
                continue
            for other in languages:
                if other == language:
                    continue
                other_text = texts[(key, other)]
                if other_text != want and other_text in text:
                    lines.append("[FAIL] %s still carries the sentence of language %s (%s, language %s): %r -- the prose is one "
                                 "shared copy under two names" % (name, other, key, other, other_text[:60]))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the per-language scope of the README is pinned: every sentence of the prose comes from the column of "
                 "**that** language in the catalog inside the package, and no copy carries another language's sentence "
                 "(conclusion (a) of ticket 15, decided by ticket 02: the prose is translated too, not only the menu section)")
    return 0, lines


# ============================ 随包文本文件（部署白名单的双向核对 + 文档 == 那个出口） ============================


def packaged_api_exit(root, timeout=300):
    """跑包里那个**窗口程序**的 --api-json（**它自己**的注册表，不是仓库那份）。-> (payload 或 None, [行])

    为什么问的是窗口那一个：它是包内那两份模块块的**超集**（算子层与界面层），所以"这三份文档说的是
    包里真有的东西"这句话只对着它才判得全 —— 命令行那一份里界面层那一块整个缺席。三份文档正是打包
    那一趟从窗口那一份渲染出来的（tools/pack_portable.py 的 api_exit 读的也是它），这里判的就是
    同一次渲染的产物：包里那个程序的出口 + 同一份渲染器。
    """
    exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    try:
        try:
            proc = subprocess.run([exe, "--api-json"], cwd=work, env=common.purified_env(),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --api-json: %s" % (common.GUI_PACKAGE_NAME, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --api-json will not run (rc=%d): %s"
                         % (common.GUI_PACKAGE_NAME, proc.returncode,
                            blob.strip().replace("\n", " | ")[:400])]
        try:
            return json.loads(proc.stdout), []
        except ValueError as exc:
            return None, ["[FAIL] the output of %s --api-json is not JSON: %s" % (common.GUI_PACKAGE_NAME, exc)]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_text_files(root):
    """部署白名单与包内那几份文本**双向**核对。-> (rc, [行])

    两个方向都判：白名单里有而包里没有（红）、包里有而白名单里没有（红），以及每一条都要有理由。
    """
    listed = {entry["path"] for entry in common.PACKAGE_TEXT_FILES}
    present = set()
    for rel in common.walk_files(root):
        if common.text_file_top(rel) in common.TEXT_FILE_TOPS:
            present.add(rel)
    lines = []
    for entry in common.PACKAGE_TEXT_FILES:
        full = os.path.join(root, entry["path"].replace("/", os.sep))
        if not os.path.isfile(full):
            lines.append("[FAIL] the deployment whitelist lists %s and the package does not have it" % entry["path"])
        elif not str(entry.get("why") or "").strip():
            lines.append("[FAIL] the deployment whitelist entry %s has no reason (every entry has to say why it earns a place in the package)" % entry["path"])
        else:
            lines.append("[OK] %s is in the package (%d bytes): %s"
                         % (entry["path"], os.path.getsize(full), entry["why"][:60]))
    for rel in sorted(present - listed):
        lines.append("[FAIL] the package has %s and the deployment whitelist does not list it (an extra thing also has to have a reason: "
                     "tools/portable_common.py PACKAGE_TEXT_FILES has to follow)" % rel)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    in_dirs = sorted({common.text_file_top(rel) for rel in listed if common.text_file_top(rel)})
    lines.append("[OK] the text shipped with the package and the deployment whitelist agree **both ways**: %d entries -- %d named one by one at the "
                 "package root, %d under %s; not one of those directories holds a file the whitelist does not name"
                 % (len(listed), len([p for p in listed if "/" not in p]),
                    len([p for p in listed if "/" in p]),
                    ", ".join("%s/" % name for name in in_dirs)))
    return 0, lines


def check_api_doc(root, payload=None):
    """包里那份 Python API 文档 == **包里那个窗口程序**的 --api-json。-> (rc, [行])

    判的是**集合与逐参数**（双向，两块模块各与它自己那一节对账：算子层与界面层），外加逐字节：
    渲染的那一份不许被人手改过。
    票 08 删掉的那一组（出口顶层那把键 / 文档里那一节）另有一条**消极**判词，它住在
    api_doc.api_doc_problems 里（那把键不参与渲染，逐字节比对看不见它）。
    """
    lines = []
    path = os.path.join(os.path.abspath(root), common.api_doc.API_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the Python API document **aimed at users**"
                   % common.api_doc.API_DOC_PATH]
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = common.api_doc.api_doc_problems(payload, text)
    for problem in problems:
        lines.append("[FAIL] %s" % problem)
    if problems:
        return 2, lines
    expected = common.api_doc.api_doc_text(payload)
    if text != expected:
        got = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                               expected.splitlines()), 1)
               if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are **not the same bytes**: they differ from line %s on"
                     % (common.api_doc.API_DOC_PATH, got or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must not vary with the platform)"
                     % common.api_doc.API_DOC_PATH)
        return 2, lines
    lines.append("[OK] %s == that exit (byte for byte + both-way set check: %d visible operators, %d parameters,"
                 " %d module block(s) and not the deleted %r block)"
                 % (common.api_doc.API_DOC_PATH, len(common.api_doc.visible_operators(payload)),
                    sum(len(entry.get("params") or [])
                        for entry in common.api_doc.visible_operators(payload)),
                    len([key for key in ("python_module", "python_module_gui") if key in payload]),
                    common.api_doc.DELETED_EXIT_KEY))
    return 0, lines


def check_skill_doc(root, payload=None, doc_text=None):
    """包里那份 SKILL == **包里那个窗口程序**的 --api-json（逐字节 + 指针双向）。-> (rc, [行])

    与 check_api_doc 同一条形状（读的是**包里那个**程序自己的出口，不是仓库那一份），但内容不同：
    它不逐条对账接口，因为接口只写在那份文档里 —— 它判的是**指针**：SKILL 里出现的名字集合与出口渲染
    出来的那一节的集合**双向**相等、每条指针的区间首行就是那一节的标题、区间数 == 节数，外加逐字节
    （包内那一份 == 这次渲染出来的那一份）与行尾恒 LF。

    刻意**没有**"两份文档互相对账"那样的东西 ：两份是同一次渲染的两个产物；能漂的只有指针，而
    指针正是这里判的。doc_text 默认读**包里**那一份（于是 SKILL 里数出来的行号对的是真正发出去的那份
    文档），要拿仓库那一份来判就显式传进来。
    """
    lines = []
    root = os.path.abspath(root)
    path = os.path.join(root, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the document an agent reads first (it is generated "
                   "in the same pass as %s)" % (skill_doc.SKILL_DOC_PATH, common.api_doc.API_DOC_PATH)]
    if doc_text is None:
        doc_path = os.path.join(root, common.api_doc.API_DOC_PATH.replace("/", os.sep))
        if not os.path.isfile(doc_path):
            return 2, ["[FAIL] the package has no %s -- %s points into it"
                       % (common.api_doc.API_DOC_PATH, skill_doc.SKILL_DOC_PATH)]
        with io.open(doc_path, encoding="utf-8", newline="") as handle:
            doc_text = handle.read()
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = skill_doc.skill_doc_problems(payload, doc_text, text)
    if problems:
        return 2, lines + ["[FAIL] %s" % problem for problem in problems]
    expected = skill_doc.skill_doc_text(payload, common.api_doc.api_doc_text(payload))
    if text != expected:
        differs = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                                    expected.splitlines()), 1)
                   if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are **not the same bytes**: they differ from line %s on"
                     % (skill_doc.SKILL_DOC_PATH, differs or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must not vary with the platform)"
                     % skill_doc.SKILL_DOC_PATH)
        return 2, lines
    lines.append("[OK] %s == that exit (byte for byte + the pointers both ways: %d lines, one per section of %s, "
                 "every range starting on that section's own heading)"
                 % (skill_doc.SKILL_DOC_PATH, len(skill_doc.skill_pointers(text)),
                    common.api_doc.API_DOC_PATH))
    return 0, lines


def check_control_port_doc(root, payload=None):
    """包里那份控制端口文档 == **包里那个窗口程序**的 --api-json（逐字节 + 集合双向）。-> (rc, [行])

    与 check_api_doc / check_skill_doc 同一条形状：读的是**包里那个**窗口程序自己的出口（不是仓库那一份），
    判的是把那份文档解析回结构之后与出口**双向**对账（每一条请求各一节、每一张字段表、那几条数、控制类那
    一张表、退出码那一张表、协议号恰好一处 —— 逐条点名），外加逐字节（包内那一份 == 这次渲染出来的那一
    份）与行尾恒 LF。渲染与判据共用 tools/control_port_doc.py 的一份形状，所以"文档漏了一条 op / 一个
    字段"只可能以另一种方式发生：判据读的是另一套解析 —— 那正是这一条要挡住的事。
    """
    lines = []
    root = os.path.abspath(root)
    path = os.path.join(root, control_port_doc.CONTROL_PORT_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the document a reader writes a client for the control "
                   "port from" % control_port_doc.CONTROL_PORT_DOC_PATH]
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = control_port_doc.control_port_doc_problems(payload, text)
    if problems:
        return 2, lines + ["[FAIL] %s" % problem for problem in problems]
    expected = control_port_doc.control_port_doc_text(payload)
    if text != expected:
        differs = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                                   expected.splitlines()), 1)
                   if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are **not the same bytes**: they differ from line %s on"
                     % (control_port_doc.CONTROL_PORT_DOC_PATH, differs or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must not vary with the platform)"
                     % control_port_doc.CONTROL_PORT_DOC_PATH)
        return 2, lines
    block = control_port_doc.control_port_block(payload)
    ops = control_port_doc.control_port_ops(payload)
    lines.append("[OK] %s == that exit (byte for byte + both-way set check: %d requests, %d of them control-class, "
                 "%d field tables, protocol %s)"
                 % (control_port_doc.CONTROL_PORT_DOC_PATH, len(ops),
                    len([row for row in ops if row.get("control")]),
                    len([key for key in control_port_doc.FIELD_TABLE_KEYS if block.get(key)]),
                    block.get("protocol")))
    return 0, lines


def check_tree(root, dumpbin=True, needles=None):
    """全部判据。-> (rc, [行], manifest 或 None)。**每一行都以 [OK]/[FAIL] 开头**。"""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return 2, ["[FAIL] this is not an unpacked package tree: %s" % root], None
    lines = ["[INFO] the criteria: %s (Qt pin %s, shipped CPython %s / pinned series %s)"
             % (root, verify_qt.QT_VERSION, python_embed.SHIPPED_VERSION,
                python_embed.SERIES)]
    rc, more, manifest = check_manifest(root)
    lines += more
    if rc != 0:
        return rc, lines, None
    for check in (lambda: check_tree_matches_manifest(root, manifest),
                  lambda: check_required(root, manifest),
                  lambda: check_text_files(root),
                  lambda: check_api_doc(root),
                  lambda: check_skill_doc(root),
                  lambda: check_control_port_doc(root),
                  lambda: check_forbidden(root),
                  lambda: check_no_machine_paths(root, needles),
                  lambda: check_licenses(root),
                  lambda: python_embed.check_package_runtime(root),
                  lambda: deploy_crt.check_single_vcruntime(root)):
        rc, more = check()
        lines += more
        if rc != 0:
            return rc, lines, manifest
    if dumpbin:
        tool, tried = common.find_dumpbin()
        if tool is None:
            lines.append("[FAIL] dumpbin not found (the import table closure needs it): %s" % "; ".join(tried))
            return 2, lines, manifest
        rc, more = deploy_qt.dependency_closure(root, tool)
        lines += more
        if rc != 0:
            return rc, lines, manifest
    # 票 06：最后几条 —— "点得动"与"文档说的是菜单里的那些项" 
    #   为什么放在最后：前面几条是"包里有没有正确的文件"，这几条是"这些文件合起来是不是一个能用的窗口"
    #   （要真的跑它）。判据自己会造一个**包外**的工作目录、把输入从包外带进去（见 check_window_path）。
    rc, more, blob = check_window_path(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_readmes(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    # 票 15：spec 的「既有的包缝」点名的那三件新增的事 ——
    #   窗口路径走**新入口名**、界面文案目录真的被读到了、控制端口在净化环境里真的连得上。
    #   同样放在最后：它们都要**真的起包里那个 exe**（前一条已经把包的可运行性前提立住了）。
    rc, more, _entry_blob = check_window_path_entry_name(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    for language in common.package_languages():
        rc, more = check_catalog_rendering(root, language=language)
        lines += more
        if rc != 0:
            return rc, lines, manifest
    rc, more = check_readme_language_scope(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_control_port_in_purified_env(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_control_port_preference_off(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    # 票 07：解压出来的那个命令行程序**自己**也要能当宿主（起会话 -> 经端口读一次会话 -> 收掉）。
    #   与上面两族同一个理由放在最后：它要**真的跑**那棵树里的 exe，而且跑的是命令行那一半
    #   （窗户那一半在上面几条里已经点过了）。
    rc, more = check_the_windowless_host_in_a_purified_env(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    return 0, lines, manifest


# ============================ 自证要用的那个小动作（票 06） ============================


def strip_walkthrough_bullet(tree, label):
    """把包内 README 那一节里以 <label> 开头的那一条**整行**删掉（票 06 的反证⑩用它）。"""
    path = os.path.join(tree, common.README_NAME)
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    kept = [line for line in lines
            if not line.startswith(common.README_WALKTHROUGH_PREFIX + label)]
    if len(kept) == len(lines):
        raise AssertionError("README has no entry %r (the counter-evidence did not delete anything)" % label)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(kept) + "\n")


# ============================ 自证（在副本上做每条反证） ============================

def self_test(root, needles=None):
    """在一份**副本**上逐条做反证；每条都要红，复原之后要绿。返回 rc。"""
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    base = tempfile.mkdtemp(prefix="mmdm-check-selftest-")
    try:
        rc, lines, _manifest = check_tree(root, dumpbin=False, needles=needles)
        note(rc == 0, "positive control: the real package must be green (rc=%d)" % rc,
             " | ".join(line for line in lines if line.startswith("[FAIL]")))
        if rc != 0:
            for line in lines:
                print("        " + line)
            return 1

        def fresh(name):
            target = os.path.join(base, name)
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(root, target)
            return target

        def probe(name, mutate, expect_needle, tag):
            tree = fresh(name)
            mutate(tree)
            rc, lines, _manifest = check_tree(tree, dumpbin=False, needles=needles)
            blob = "\n".join(lines)
            note(rc == 2 and expect_needle in blob,
                 "%s => red and names %r (rc=%d)" % (tag, expect_needle, rc),
                 " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])

        # 反证①：删掉一个必需 DLL（Qt 的平台插件 —— 少了它 GUI 起不来）
        probe("missing-dll", lambda tree: os.remove(
            os.path.join(tree, "platforms", "qwindows.dll")), "platforms/qwindows.dll",
            "counter-evidence 1: delete platforms/qwindows.dll")
        # 反证①b：删掉一个核心 DLL
        probe("missing-core", lambda tree: os.remove(os.path.join(tree, "Qt6Gui.dll")),
              "Qt6Gui.dll", "counter-evidence 1b: delete Qt6Gui.dll")
        # 反证②：把构建机的绝对路径塞回包里（就是"MMDM_PYTHON_HOME 又变成绝对路径"那件事）
        needle = (needles or local_needles())[0]

        def inject(tree):
            """把一个**真的**构建机绝对路径写进 mmdm.exe，并同步清单里它的大小与 sha256。

            为什么必须同步（实测踩过）：不同步的话判据先卡在"mmdm.exe 的大小对不上"—— 那是**另一条**
            判据，"包里有没有构建机绝对路径"这条根本没被走到，于是这条反证红得不是地方
            （test_06 的 proof 2 是同一件事，那里的注释也写着）。
            """
            target = os.path.join(tree, common.CLI_PACKAGE_NAME)
            with open(target, "ab") as handle:
                handle.write(("\n" + needle + "\n").encode("utf-8"))
            manifest_file = os.path.join(tree, common.MANIFEST_NAME)
            manifest = common.read_json(manifest_file)
            for entry in manifest["files"]:
                if entry["path"] == common.CLI_PACKAGE_NAME:
                    entry["size"] = os.path.getsize(target)
                    entry["sha256"] = common.sha256_file(target)
            common.write_json(manifest_file, manifest)
        probe("machine-path", inject, "the build machine absolute path", "counter-evidence 2: write a build machine absolute path into mmdm.exe")
        # 反证③：把包里的 python314.dll 改名（依赖的到底是不是包内那一份）
        def rename_dll(tree):
            os.replace(os.path.join(tree, python_embed.dll_name()),
                       os.path.join(tree, "python313.dll"))
        probe("renamed-dll", rename_dll, "python314.dll", "counter-evidence 3: rename python314.dll")
        # 反证④：改一个字节（清单的 sha256 立刻对不上）
        def flip(tree):
            path = os.path.join(tree, "Qt6Core.dll")
            with open(path, "r+b") as handle:
                handle.seek(1024)
                byte = handle.read(1)
                handle.seek(1024)
                handle.write(bytes([byte[0] ^ 0xFF]))
        probe("flipped-byte", flip, "sha256", "counter-evidence 4: change one byte")
        # 反证⑤：从 notices 里删掉 Qt 那一条
        def drop_notices(tree):
            path = os.path.join(tree, "licenses", "THIRD_PARTY_NOTICES")
            with io.open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace("Qt", "Qx"))
        probe("drop-notices", drop_notices, "THIRD_PARTY_NOTICES", "counter-evidence 5: change the Qt entry in the notices")
        # 反证⑥：多放一个白名单之外的 DLL（sqldrivers 那类）
        def add_extra(tree):
            os.makedirs(os.path.join(tree, "sqldrivers"), exist_ok=True)
            shutil.copyfile(os.path.join(tree, "Qt6Core.dll"),
                            os.path.join(tree, "sqldrivers", "qsqlite.dll"))
        probe("extra-file", add_extra, "qsqlite.dll", "counter-evidence 6: drop an extra sqldrivers/qsqlite.dll in")
        # 反证⑦：删掉运行时的标准库（版本身份与隔离性都在 pth/zip 上）
        probe("version-swap", lambda tree: os.remove(
            os.path.join(tree, common.PYTHON_DIR, python_embed.zip_name())),
            python_embed.zip_name(), "counter-evidence 7: delete the runtime standard library python314.zip")
        # 票 06 反证⑨：窗口路径判据在"那个 exe 跑不起来"时必须红（踩掉无头平台插件）
        tree = fresh("window-path-no-plugin")
        os.remove(os.path.join(tree, "platforms", "qoffscreen.dll"))
        rc, more, _blob = check_window_path(tree)
        blob = "\n".join(more)
        note(rc == 2 and "offscreen" in blob,
             "counter-evidence 9: break platforms/qoffscreen.dll => the window path criterion goes red and names offscreen (rc=%d)" % rc,
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
        # 票 06 反证⑩：README 的那一节少一条 ⇒ 红并点名那一项。
        #   那一节的来源是**这个二进制自己**报的菜单清单，所以这里删的正是判据要读的那一行。
        tree = fresh("readme-walkthrough")
        language = common.package_languages()[0]
        actions, more = packaged_actions(tree, language)
        if not actions:
            note(False, "counter-evidence 10: cannot read the menu listing reported by %s" % common.GUI_PACKAGE_NAME,
                 " | ".join(more)[:240])
        else:
            strip_walkthrough_bullet(tree, actions[-1]["label"])
            rc, more = check_readme_walkthrough(tree, language, actions=actions)
            blob = "\n".join(more)
            note(rc == 2 and actions[-1]["label"] in blob,
                 "counter-evidence 10: delete the entry %r from that README section => red and names it (rc=%d)"
                 % (actions[-1]["label"], rc),
                 " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
            rc, more = check_readme_walkthrough(root, language, actions=actions)
            note(rc == 0, "positive control of counter-evidence 10: the untouched section is verbatim identical to the menu (rc=%d)" % rc,
                 " | ".join(more)[:240])
        # 票 07 反证⑪：把数据根里 `config` 那一格堵住（放一个同名文件）⇒ 宿主写不了它那份端口
        #   文件、起不来 ⇒ 那条判据必须红。
        #   为什么这一处只由那条判据看得见：`config` 是运行期目录，它**不进**文件集合那一张表
        #   （见 check_tree_matches_manifest 的 RUNTIME_DIRS），所以这条读数是"宿主能不能在**这份**
        #   数据根上活下来"，不是"包里多了一个文件"。
        #   （注意"把 config/ 目录整个去掉"**不是**反证：产品自己会建它 —— 实测过，它照旧绿。）
        tree = fresh("host-without-a-writable-data-root")
        with io.open(os.path.join(tree, "config"), "w", encoding="utf-8", newline="\n") as h:
            h.write("not a directory\n")
        rc, more = check_the_windowless_host_in_a_purified_env(tree)
        blob = "\n".join(more)
        note(rc == 2 and PORT_PUBLISHED_FILE in blob,
             "counter-evidence 11: block the config slot of the data root => the windowless host criterion goes red and names %s (rc=%d)"
             % (PORT_PUBLISHED_FILE, rc),
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:300])
        # 反证⑧：改一个**不影响判据**的东西 ⇒ 必须仍然绿（否则判据在乱红）
        def harmless(tree):
            with io.open(os.path.join(tree, "README.txt"), "a", encoding="utf-8", newline="\n") as h:
                h.write("\n(an irrelevant comment: this line takes no part in any criterion)\n")
        tree = fresh("harmless")
        harmless(tree)
        rc, lines, _manifest = check_tree(tree, dumpbin=False, needles=needles)
        blob = "\n".join(lines)
        note(rc == 2 and "README.txt" in blob,
             "counter-evidence 8: change a **content** (README) without touching the manifest => the sha256 of the manifest has to catch it (rc=%d)" % rc,
             " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if failures:
        print("[FAIL] %d self-proofs do not hold: %s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] self-proof: the positive control and all 11 counter-evidence cases hold (plus two controls: an edited README has to be caught / the deleted entry has to turn green once restored)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="the portable package criteria (tickets 06/09/10)")
    parser.add_argument("--root", required=True, help="an unpacked package tree")
    parser.add_argument("--no-dumpbin", action="store_true", help="skip the import table closure")
    parser.add_argument("--self-test", action="store_true", help="run every counter-evidence case on a copy")
    parser.add_argument("--quiet", action="store_true", help="only speak up on [FAIL]")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test(args.root)
    rc, lines, _manifest = check_tree(args.root, dumpbin=not args.no_dumpbin)
    for line in lines:
        if args.quiet and line.startswith("[INFO]"):
            continue
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())