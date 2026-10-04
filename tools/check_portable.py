#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包**判据**（票 06/09/10 共用的一份）：一棵解开的包树到底是不是"解压即用"的那个包。

## 为什么判据要独立成一份

打包脚本自己说"我打好了"是自证。真正要回答的是三个问题，而且都要在**解开的树上**回答：

  1. 包里的东西与清单说的是同一件事吗（少了 / 多了 / 被改了）？
  2. 包里有没有**构建机的绝对路径**（票 06 的用户故事 13）？
  3. 该在的组件都在吗（Qt 白名单、CRT 文件集、运行时、许可），而且**没有**不该在的（sqldrivers、
     translations、dxcompiler.dll、debug DLL）？
  4. ★ 票 06 ★ 这棵树**点得动**吗（窗口路径：净化环境里真的 trigger 那几个菜单项），
     而且包内 README 的那一节与**这个二进制自己**报的菜单清单逐字一致？

于是本文件只做一件事：给定一棵树，逐条判，**每一条都会红**。打包脚本在打 zip 之前调用它
（"暂存目录缺一个必需文件 ⇒ 打包失败"就是这条），验收与环境净化后的反证也调用它。

★ 第 4 条与前三条的形状不同：它要**真的跑那棵树里的 exe**（净化环境、cwd 在包外、输入从包外带进去，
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
import subprocess
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import deploy_crt          # noqa: E402
import deploy_qt           # noqa: E402
import portable_common as common   # noqa: E402
import python_embed        # noqa: E402
import verify_qt           # noqa: E402


def bat_default_python_root(root=common.REPO_ROOT):
    """tools/build.bat 里 MMDM_PYTHON_ROOT 的默认值（这台机器上"会被烘进去"的那条路径）。

    判据不能只依赖环境变量：跑测试的人可能没设 MMDM_PYTHON_ROOT，而**默认值**照样会被
    build.bat 烘进 exe。所以把它也当针之一（读它，不抄一份 —— 抄了就会漂）。
    """
    path = os.path.join(root, "tools", "build.bat")
    if not os.path.isfile(path):
        return None
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            text = line.strip()
            if text.startswith("if not defined MMDM_PYTHON_ROOT set ") and '"' in text:
                # 那一行的形状：if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=<值>"
                # 取引号里那一段，再去掉「名字=」前缀 —— 少去这一步就会把 MMDM_PYTHON_ROOT=
                # 当成路径的一部分（本文件第一版就是这么错的：打印出来的针长成
                # "MMDM_PYTHON_ROOT=C:/Users/..."）。
                value = text.split('"', 1)[1].rsplit('"', 1)[0]
                return value.split("=", 1)[1] if "=" in value else None
    return None


def local_needles(root=common.REPO_ROOT):
    """这台机器上"包里不该出现"的那些前缀（具体、可解释；见 portable_common.machine_path_needles）。"""
    return common.machine_path_needles(root=root, extra=[bat_default_python_root(root)])


def check_manifest(root):
    """清单本身：在不在、schema 对不对、files[] 的每一项在不在且对得上。-> (rc, [行], manifest)"""
    lines = []
    path = os.path.join(root, common.MANIFEST_NAME)
    if not os.path.isfile(path):
        return 2, ["[FAIL] 包里没有 %s —— 没有清单就无法判「东西该有哪些」"
                   % common.MANIFEST_NAME], None
    try:
        manifest = common.read_json(path)
    except (ValueError, OSError) as exc:
        return 2, ["[FAIL] %s 读不了 / 不是 JSON：%s" % (common.MANIFEST_NAME, exc)], None
    if manifest.get("schema") != common.MANIFEST_SCHEMA:
        return 2, ["[FAIL] %s 的 schema 是 %r，期望 %r"
                   % (common.MANIFEST_NAME, manifest.get("schema"), common.MANIFEST_SCHEMA)], None
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return 2, ["[FAIL] %s 里没有 files[]（清单要逐个文件给相对路径与 sha256）"
                   % common.MANIFEST_NAME], None
    bad = []
    for entry in files:
        rel = entry.get("path")
        if not rel:
            bad.append("files[] 里有一条没有 path：%r" % (entry,))
            continue
        full = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            bad.append("清单里有 %s，包里没有它" % rel)
            continue
        if entry.get("size") is not None and os.path.getsize(full) != entry["size"]:
            bad.append("%s 的大小对不上：包里 %d，清单 %s"
                       % (rel, os.path.getsize(full), entry["size"]))
            continue
        if entry.get("sha256") and common.sha256_file(full) != entry["sha256"]:
            bad.append("%s 的 sha256 对不上（被改过？）" % rel)
    if bad:
        return 2, lines + ["[FAIL] " + item for item in bad], manifest
    lines.append("[OK] 清单与包内文件一致：%d 个文件，逐条 sha256 都对得上" % len(files))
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
        lines.append("[FAIL] 清单里有、包里没有：%s" % rel)
    for rel in extra:
        lines.append("[FAIL] 包里有、清单里没有：%s（多出来的东西也要说得出理由）" % rel)
    if missing or extra:
        return 2, lines
    lines.append("[OK] 包内文件集合恰好等于清单：%d 个文件（运行期数据目录不算）" % len(actual))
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
        lines.append("[FAIL] 包里缺必需文件：%s" % rel)
    # 版本一致性：清单说的、顶层 CMakeLists 说的、exe 自己说的，三处必须一致（用户故事 7）。
    packaged_version = (manifest.get("package") or {}).get("version")
    project = common.project_version()
    exe_version, exe_blob = common.exe_version_line(
        os.path.join(root, common.CLI_PACKAGE_NAME.replace("/", os.sep)))
    if packaged_version != project:
        lines.append("[FAIL] 清单里的包版本 %r != 顶层 CMakeLists 的 project VERSION %r"
                     % (packaged_version, project))
    if exe_version != packaged_version:
        lines.append("[FAIL] %s --version 说的是 %r，清单说的是 %r：%s"
                     % (common.CLI_PACKAGE_NAME, exe_version, packaged_version,
                        exe_blob.strip().replace("\n", " | ")))
    if missing:
        return 2, lines
    lines.append("[OK] 必需文件都在：%d 个（两个入口、运行时布局、Qt %d 条、CRT %d 个、许可 %d 份、"
                 "随包文本 %d 份）"
                 % (len(set(required)), len(deploy_qt.whitelist_paths()), len(common.CRT_FILES),
                    len(common.LICENSE_ENTRIES), len(common.PACKAGE_TEXT_FILES)))
    lines.append("[OK] 版本三处一致：清单 %s == project %s == %s --version %s"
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
            hits.append("%s（%s 不许进包）" % (rel, top))
            continue
        if base in [name.lower() for name in common.QT_FORBIDDEN_NAMES]:
            hits.append("%s（%s 不许进包）" % (rel, base))
            continue
        if is_qt_debug_dll(rel, base, whitelisted):
            hits.append("%s（Qt 的 debug DLL：%s 不许进包）" % (rel, base))
    lines = ["[FAIL] 包里不该有的东西：%s" % item for item in hits]
    if hits:
        return 2, lines
    return 0, ["[OK] 白名单之外的东西都不在（sqldrivers / translations / dxcompiler / debug DLL）"]


def check_no_machine_paths(root, needles=None):
    """★ 票 06 的用户故事 13 ★ 包里一个构建机的绝对路径都不许有。-> (rc, [行])"""
    needles = needles or local_needles()
    hits = common.scan_for_machine_paths(root, needles)
    if hits:
        lines = ["[FAIL] 包里出现了构建机的绝对路径（%d 处）：" % len(hits)]
        for hit in hits[:20]:
            lines.append("[FAIL]   %s 含 %s（偏移 %d）… %s"
                         % (hit["path"], hit["needle"], hit["offset"],
                            hit["context"].replace("\n", " ")[:80]))
        lines.append("[FAIL]   搜过的针（这台机器上真实的那些前缀）：%s" % "; ".join(needles))
        return 2, lines
    return 0, ["[OK] 包里没有构建机的绝对路径（搜了 %d 条针，逐文件读字节）" % len(needles)]


def check_licenses(root):
    """许可与第三方声明：每个组件在 THIRD_PARTY_NOTICES 里都要有对应条目。-> (rc, [行])"""
    notices = os.path.join(root, "licenses", "THIRD_PARTY_NOTICES")
    if not os.path.isfile(notices):
        return 2, ["[FAIL] 包里没有 licenses/THIRD_PARTY_NOTICES"]
    with io.open(notices, encoding="utf-8", errors="replace") as handle:
        blob = handle.read()
    lines = []
    present = [rel for rel in common.walk_files(root)]
    for component, _needles in common.THIRD_PARTY_COMPONENTS:
        if component not in blob:
            lines.append("[FAIL] THIRD_PARTY_NOTICES 里没有 %s 这一条（包里有它，就必须声明它）"
                         % component)
    offer = os.path.join(root, "licenses", "Qt-SOURCE-OFFER.txt")
    if not os.path.isfile(offer):
        lines.append("[FAIL] 包里没有 licenses/Qt-SOURCE-OFFER.txt（LGPLv3 的源码获取途径）")
    else:
        with io.open(offer, encoding="utf-8", errors="replace") as handle:
            offer_text = handle.read()
        for needle in ("qtbase", "qt.io", "sha256"):
            if needle not in offer_text:
                lines.append("[FAIL] Qt-SOURCE-OFFER.txt 里缺 %r（源码获取途径 / 只用 qtbase 的声明）"
                             % needle)
    if lines:
        return 2, lines
    return 0, ["[OK] 许可齐：%d 份许可/声明，%d 个第三方组件都在 THIRD_PARTY_NOTICES 里有条目"
               % (len(common.LICENSE_ENTRIES), len(common.THIRD_PARTY_COMPONENTS))]


# ============================ 窗口路径（★ 票 06 的判据 ★） ============================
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

#: 这条判据带进包外去的两份输入与一个产物。
WINDOW_PATH_MODEL = "single-body-drop.pmx"
WINDOW_PATH_MOTION = "single-body-drop.vmd"
WINDOW_PATH_PROJECT = "window-path.project.json"
WINDOW_PATH_TIMEOUT = 900
FIXTURES_DIR = os.path.join(common.REPO_ROOT, "assets", "fixtures")
#: 票 01 立的**测试注入**（读它的只有一处：src/gui/app_session.cpp 的 FileDialogAnswers）：
#: 无头下真对话框没人可点，注入队列就是那条路（与真对话框走的是**同一个**命令）。
DIALOG_ANSWERS_ENV = "MMDM_FILE_DIALOG_ANSWERS"

#: 探针的三行 schema（票 01 固定下来的；谁改了字段名，这条判据先红）。
STEP_RE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S*) "
    r"action=(?P<action>\S*) command=(?P<command>\S*) log_delta=(?P<log_delta>-?\d+) "
    r"log_lines=(?P<log_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>-?\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
ACTION_LINE_RE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
SUMMARY_RE = re.compile(r"^\[OK\]\s+gui window probe: (?P<tail>.*)$")
STATE_FIELD_RE = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S*)")


def parse_state_text(text):
    """会话状态那一行 -> {字段: 值}（引号去掉）。一处拼写：src/gui/app_session.cpp 的 describe_state()。"""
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

    ★ 这是 app_actions() 的**唯一出口**（那个二进制自己报的清单）★ —— README 的那一节就是拿它生成的、
    也是拿它对账的；不许在这里再手抄一份中文（抄了就会漂，而这份文档正是"用户看到的名字"）。
    """
    actions = []
    for line in blob.splitlines():
        match = ACTION_LINE_RE.match(line.strip())
        if match:
            actions.append(match.groupdict())
    return actions


def probe_summary(blob):
    """探针的汇总行 -> {字段: 值}（actions / ops / log_lines / viewport / uploads / ledger）。"""
    for line in blob.splitlines():
        match = SUMMARY_RE.match(line.strip())
        if match:
            return parse_state_text(match.group("tail"))
    return None


def fixture_facts(fixtures=None):
    """从**资产自己的清单**取这条判据的期望值。-> ({名字: {path, sha256, end_frame}}, [失败行])

    末帧 = 那份 VMD 的 key_frames 里**所有**帧号的最大值（会话的"活末帧"就是从键重算出来的那个数：
    骨 / 形态 / IK / 相机键都算 —— 见 src/gui/timeline.cpp 的 true_max_key_frame()）。
    """
    fixtures = fixtures or FIXTURES_DIR
    lines = []
    manifest_path = os.path.join(fixtures, "manifest.json")
    if not os.path.isfile(manifest_path):
        return None, ["[FAIL] 期望值的来源不在：%s（资产的清单：末帧与 sha256 都从它来）" % manifest_path]
    try:
        manifest = common.read_json(manifest_path)
    except (ValueError, OSError) as exc:
        return None, ["[FAIL] %s 读不了：%s" % (manifest_path, exc)]
    entries = {}
    for entry in manifest.get("fixtures", []):
        entries[os.path.basename(entry.get("path", ""))] = entry
    facts = {}
    for name in (WINDOW_PATH_MODEL, WINDOW_PATH_MOTION):
        path = os.path.join(fixtures, name)
        entry = entries.get(name)
        if entry is None:
            lines.append("[FAIL] 清单里没有 %s 这一条（期望值没有来源）" % name)
            continue
        if not os.path.isfile(path):
            lines.append("[FAIL] 输入不在：%s？" % path)
            continue
        digest = common.sha256_file(path)
        # ★ 提交字节的锚有两个来源，按清单自己的规矩取 ★：登记了 pollution 的样机，**提交的那份字节**
        #   是当时真正喂给 MMD 的冻结字节（pollution.frozen_sha256），sha256 是现在这个写手会产出的
        #   那一份 —— 两者对那 9 份**刻意不同**（assets/fixtures/README.md 有账）。
        committed = (entry.get("pollution") or {}).get("frozen_sha256") or entry.get("sha256")
        if committed != digest:
            lines.append("[FAIL] %s 的字节与清单说的不是同一份（提交字节的锚 %s，盘上 %s）"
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


def window_path_ops(inbox, project, scrub):
    """这条判据的 op 脚本（**唯一一份**：文档、票面、判据都引它）。

    走的是**菜单项**（`trigger:mmdm_action_*`）而不是绕开菜单的旁路 —— 判的就是"点得动"。
    **顺序必须与 window_path_answers() 的消耗顺序一致**：4 个 trigger 依次吃掉队列里的 4 个路径。
    """
    model = os.path.join(inbox, WINDOW_PATH_MODEL)
    motion = os.path.join(inbox, WINDOW_PATH_MOTION)
    return [
        "trigger:mmdm_action_import_pmx_vmd",       # ① 菜单：导入 PMX（答案队列 #1 = 模型）
        "trigger:mmdm_action_import_pmx_vmd",       # ① 菜单：导入 VMD（队列 #2 = 动作）
        "frame:%d" % scrub,                         # ② 擦洗（不是 0、也不是末帧）
        "trigger:mmdm_action_save_project",         # ③ 菜单：保存工程（队列 #3 = 工程文件）
        "frame:0",                                  #    回到第 0 帧（第 1 步的指纹应当逐字回来）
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


def run_window_probe(root, ops, answers=(), cwd=None, timeout=WINDOW_PATH_TIMEOUT, env=None):
    """跑一次**包里那个** GUI 的 window_probe 入口（净化环境 + cwd 在包外）。-> (rc, 原始输出)。

    env 给「那次读额外要的东西」用 —— 语言由调用方**点名**之后传进来（见 packaged_actions 与
    common.render_env），这里不替谁猜一种。
    """
    exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)
    argv = [exe, "window_probe"]
    for op in ops:
        argv += ["--op", op]
    extra = {DIALOG_ANSWERS_ENV: ";".join(answers)} if answers else None
    env = env if env is not None else common.purified_env(extra)
    workdir = cwd or os.path.dirname(exe)
    try:
        proc = subprocess.run(argv, cwd=workdir, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "跑不动 %r：%s" % (argv, exc)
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
        return [], ["[FAIL] 造不出一个「包外/仓库外」的工作目录（读菜单清单要在那里跑那个 exe）：%s"
                    % "; ".join(tried)]
    try:
        rc, blob = run_window_probe(root, ["trigger:mmdm_action_help_about"], cwd=work,
                                    timeout=timeout, env=common.render_env(language))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if rc != 0:
        return [], ["[FAIL] %s window_probe 跑不起来（rc=%d）：%s"
                    % (common.GUI_PACKAGE_NAME, rc, blob.strip().replace("\n", " | ")[:400])]
    actions = parse_actions(blob)
    if not actions:
        return [], ["[FAIL] %s 的探针报告里一条菜单动作都没有（那份清单是 app_actions() 的唯一出口）：%s"
                    % (common.GUI_PACKAGE_NAME, blob.strip().replace("\n", " | ")[:400])]
    return actions, []


def packaged_help(root, language, timeout=WINDOW_PATH_TIMEOUT):
    """包里那个 GUI 二进制自己的 --help 文本。-> (文本, [失败行])。

    读不回�� ⇒ 空串 + 点名的失败行（调用方红，不许当成"帮助里没有这一段"）。
    """
    exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return "", ["[FAIL] 读帮助：包里没有 %s" % common.GUI_PACKAGE_NAME]
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return "", ["[FAIL] 读帮助：造不出一个「包外/仓库外」的工作目录（找过：%s）" % "; ".join(tried)]
    try:
        proc = subprocess.run([exe, "--help"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=work, timeout=timeout,
                              env=common.render_env(language))
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            return "", ["[FAIL] %s --help 跑不起来（rc=%d）：%s"
                       % (common.GUI_PACKAGE_NAME, proc.returncode,
                          blob.strip().replace("\n", " | ")[:400])]
    except (OSError, subprocess.SubprocessError) as exc:
        return "", ["[FAIL] %s --help 跑不动：%s" % (common.GUI_PACKAGE_NAME, exc)]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not blob.strip():
        return "", ["[FAIL] %s --help 一个字都没印出来" % common.GUI_PACKAGE_NAME]
    return blob, []


def control_port_notice_ids(help_text):
    """帮助里那一段 notices -> [id]（那一段不在 ⇒ []，调用方据此判红）。

    ★ 这是那些 notice id 的**唯一出口**（那个二进制自己报的）★ —— 与菜单那一节同一条纪律。
    """
    ids = []
    inside = False
    for line in help_text.splitlines():
        if line.strip() == common.CONTROL_PORT_HELP_HEADING:
            inside = True
            continue
        if not inside:
            continue
        if not line.startswith(common.CONTROL_PORT_HELP_PREFIX):
            break
        name, separator, text = line.strip().partition(": ")
        if not separator or not text.strip():
            break
        ids.append(name)
    return ids


def judge_window_path(blob, ops, expect_end, scrub, project_path, fixtures_source=None):
    """读探针的原始输出，判那三件事（+ 新建）。-> [行]（有 [FAIL] ⇒ 红）。"""
    lines = []
    steps = parse_steps(blob)

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    if len(steps) != len(ops):
        note(False, "", "窗口路径：探针只报了 %d 条 op，脚本里有 %d 条（跑挂了？被拒了？）—— 原始输出见上"
             % (len(steps), len(ops)))
        return lines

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
    note(step["ok"] == "1" and step["action"] == "mmdm_action_import_pmx_vmd"
         and step["command"] == "open_model" and step["log_delta"] == "1",
         "① 导入 PMX（trigger:%s）：ok=1 command=open_model log_delta=1" % step["op"],
         "① 导入 PMX：trigger:%s 的结论是 ok=%s action=%s command=%s log_delta=%s —— "
         "「点下去什么都不发生」正是这一条要判死的那件事（命令日志一行都不长 ⇒ 这一项没接到会话上）"
         % (step["op"], step["ok"], step["action"] or "-", step["command"] or "-", step["log_delta"]))
    note(state.get("has_session") == "1" and state.get("has_model") == "1"
         and state.get("has_motion") == "0" and (integer(state.get("bones")) or 0) > 0,
         "① 会话里有了模型：has_session=1 has_model=1 has_motion=0 bones=%s model=%s"
         % (state.get("bones"), state.get("model")),
         "① 导入 PMX 之后会话状态不对：has_session=%s has_model=%s has_motion=%s bones=%s"
         % (state.get("has_session"), state.get("has_model"), state.get("has_motion"),
            state.get("bones")))

    step, state = fields(1)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_import_pmx_vmd"
         and step["command"] == "open_motion" and step["log_delta"] == "1",
         "① 导入 VMD（trigger:%s）：ok=1 command=open_motion log_delta=1" % step["op"],
         "① 导入 VMD：trigger:%s 的结论是 ok=%s command=%s log_delta=%s"
         % (step["op"], step["ok"], step["command"] or "-", step["log_delta"]))
    note(state.get("has_model") == "1" and state.get("has_motion") == "1",
         "① 会话里有了模型与动作：has_model=1 has_motion=1",
         "① 导入 VMD 之后会话状态不对：has_model=%s has_motion=%s"
         % (state.get("has_model"), state.get("has_motion")))
    note(integer(state.get("end")) == expect_end,
         "① 活末帧 == 动作末帧：end=%s（清单说这份动作的末帧是 %d）" % (state.get("end"), expect_end),
         "① 活末帧 != 动作末帧：end=%s，期望 %d（会话的活末帧是从键重算出来的那个数；"
         "装载记录 load_end=%s 只作诊断）" % (state.get("end"), expect_end, state.get("load_end")))
    note(step["upload"] != "-",
         "① 导入之后有东西可画：要上传的那批字节 upload=%s（%s 顶点 / %s 索引）"
         % (step["upload"], step["upload_vertices"], step["upload_indices"]),
         "① 导入之后**没有**要上传的字节（upload=-）：视口是空的")
    frame_zero_upload = step["upload"]

    # ---- ② 擦洗 ⇒ 要上传的那批字节的 sha256 变 ----
    step, state = fields(2)
    note(step["ok"] == "1" and step["command"] == "set_frame"
         and integer(state.get("frame")) == scrub,
         "② 擦洗到第 %d 帧：ok=1 frame=%s" % (scrub, state.get("frame")),
         "② 擦洗到第 %d 帧没成：ok=%s frame=%s" % (scrub, step["ok"], state.get("frame")))
    note(step["upload"] not in ("-", frame_zero_upload),
         "② 擦洗之后要上传的那批字节变了：%s -> %s（画面跟着帧动）"
         % (frame_zero_upload, step["upload"]),
         "② 擦洗之后要上传的那批字节**没变**（还是 %s）：帧变了、画面没跟着动" % step["upload"])
    scrub_upload = step["upload"]

    # ---- ③ 工程文件 存 → 读 ----
    step, _state = fields(3)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_save_project"
         and step["command"] == "save_project",
         "③ 保存工程（trigger:%s）：ok=1 command=save_project" % step["op"],
         "③ 保存工程：ok=%s action=%s command=%s message=%s"
         % (step["ok"], step["action"] or "-", step["command"] or "-", step["message"]))

    step, state = fields(4)
    note(step["ok"] == "1" and integer(state.get("frame")) == 0 and step["upload"] == frame_zero_upload,
         "③ 回到第 0 帧：upload 与刚才第 0 帧那一份**逐字相同**（%s）——指纹是帧的函数，不是随手变的"
         % step["upload"],
         "③ 回到第 0 帧之后 upload=%s，与刚才第 0 帧那一份 %s 不同（指纹不是帧的函数？）"
         % (step["upload"], frame_zero_upload))

    step, state = fields(5)
    note(step["ok"] == "1" and step["action"] == "mmdm_action_open_project"
         and step["command"] == "open_project" and state.get("from_project") == "1",
         "③ 打开工程（trigger:%s）：ok=1 command=open_project from_project=1 project=%s"
         % (step["op"], state.get("project")),
         "③ 打开工程：ok=%s action=%s command=%s from_project=%s message=%s"
         % (step["ok"], step["action"] or "-", step["command"] or "-",
            state.get("from_project"), step["message"]))
    note(state.get("has_model") == "1" and state.get("has_motion") == "1"
         and integer(state.get("end")) == expect_end,
         "③ 工程文件把会话装了回来：has_model=1 has_motion=1 end=%s（与存盘前同一个活末帧）"
         % state.get("end"),
         "③ 工程文件装回来的会话不对：has_model=%s has_motion=%s end=%s（期望 %d）"
         % (state.get("has_model"), state.get("has_motion"), state.get("end"), expect_end))

    step, state = fields(6)
    note(step["ok"] == "1" and integer(state.get("frame")) == scrub,
         "③ 存 → 读之后再擦到第 %d 帧：ok=1 frame=%s" % (scrub, state.get("frame")),
         "③ 存 → 读之后擦到第 %d 帧没成：ok=%s frame=%s" % (scrub, step["ok"], state.get("frame")))
    note(step["upload"] == scrub_upload and step["upload"] != "-",
         "③ 存 → 读之后**同一帧的上传字节逐字相同**：%s == %s" % (scrub_upload, step["upload"]),
         "③ 存 → 读之后同一帧的上传字节不同：存盘前 %s，读回来 %s（工程往返丢了编辑数据？）"
         % (scrub_upload, step["upload"]))

    # ---- ④ 新建工程 ⇒ 会话真的回到空 ----
    step, state = fields(7)
    note(step["ok"] == "1" and step["command"] == "new_project"
         and state.get("has_session") == "0" and state.get("has_model") == "0"
         and state.get("has_motion") == "0",
         "④ 新建工程（trigger:%s）：ok=1 会话回到空（has_session=0 has_model=0 has_motion=0）"
         % step["op"],
         "④ 新建工程：ok=%s command=%s has_session=%s has_model=%s has_motion=%s message=%s"
         % (step["ok"], step["command"] or "-", state.get("has_session"), state.get("has_model"),
            state.get("has_motion"), step["message"]))

    # ---- ⑤ 每条 op 恰好一行命令日志（票 01 的那条接线上判据，在这里**也**成立）----
    summary = probe_summary(blob)
    note(summary is not None and summary.get("log_lines") == str(len(ops)),
         "⑤ 每条 op 恰好一行命令日志：log_lines=%s（%d 条 op）"
         % (summary.get("log_lines") if summary else "-", len(ops)),
         "⑤ 命令日志的行数不对：汇总行 %r（期望每条 op 恰好一行 ⇒ %d 行）"
         % (summary, len(ops)))

    # ---- ⑥ "没有从仓库里读"的字据：产品那一步只看得见工作目录里的路径 ----
    if fixtures_source:
        note(os.path.normcase(fixtures_source) not in os.path.normcase(blob.replace("/", os.sep)),
             "⑥ 这次跑读的是**包外**工作目录里的那几份输入（仓库里的 %s 一次都没出现在输出里）"
             % fixtures_source,
             "⑥ 输出里出现了仓库里的输入目录 %s ⇒ 产品那一步从仓库里读了东西" % fixtures_source)
    return lines


def check_window_path(root, work_root=None, fixtures=None, timeout=WINDOW_PATH_TIMEOUT):
    """★ 票 06 ★ 净化环境里真的走一遍**窗口路径**（导入 → 擦洗 → 存/读工程 → 新建）。

    判的是三件事（票面第 1/2/3 条）+ 新建工程，全部由 judge_window_path() 说出来（先红后绿的那条
    判据与正控共用的就是它）。输入从**包外**带进去（从资产清单核对 sha256 之后拷进工作目录），
    cwd 在**包外**（判据自己造），跑不起来就**红**。

    -> (rc, [行], 探针原始输出)
    """
    root = os.path.abspath(root)
    lines = []
    exe = os.path.join(root, common.GUI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return 2, ["[FAIL] 窗口路径：包里没有 %s（用户双击的就是它）" % common.GUI_PACKAGE_NAME], ""

    facts, more = fixture_facts(fixtures)
    lines += more
    if facts is None:
        return 2, lines, ""

    made_work = work_root is None
    if made_work:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] 窗口路径：造不出一个「包外/仓库外」的工作目录 —— 这条判据的"
                               "前提就是 cwd 不在仓库里、输入不在包里。试过的候选：%s" % "; ".join(tried)], ""
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] 窗口路径：工作目录 %s 在 %s 里面 —— 输入就从包里/仓库里读了"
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
        lines.append("[INFO] 窗口路径：工作目录 %s（包外、仓库外）；输入从 %s 拷进来（模型 + 动作），"
                     "产物落 %s" % (work_root, fixtures or FIXTURES_DIR, outbox))
        lines.append("[INFO] 窗口路径的 op 脚本（唯一一份：check_portable.window_path_ops）：%s"
                     % " | ".join(ops))
        rc, blob = run_window_probe(root, ops, answers=answers, cwd=work_root, timeout=timeout)
        lines += judge_window_path(blob, ops, expect_end, scrub, project,
                                   fixtures_source=fixtures or FIXTURES_DIR)
        if rc != 0:
            failures = [line for line in blob.splitlines() if line.strip().startswith("[FAIL]")]
            if not failures:
                failures = [blob.strip().replace("\n", " | ")[-300:]]
            lines.append("[FAIL] 窗口路径：探针 rc=%d（它自己点名的那几条见下）" % rc)
            lines += ["[FAIL]   探针：%s" % item for item in failures[:6]]
        if not os.path.isfile(project):
            lines.append("[FAIL] 窗口路径：工程文件没落到盘上（%s）——「保存工程」这一项没真的做事"
                         % project)
        else:
            lines.append("[OK] 窗口路径：工程文件落到了包外（%s，%d 字节）"
                         % (project, os.path.getsize(project)))
    finally:
        if made_work:
            shutil.rmtree(work_root, ignore_errors=True)

    rc = 2 if any(line.startswith("[FAIL]") for line in lines) else 0
    if rc == 0:
        lines.append("[OK] 窗口路径走通了（净化环境、cwd 在包外、输入从包外带进去）："
                     "导入 → 擦洗 → 存/读工程 → 新建，会话状态与上传指纹都对上了")
    return rc, lines, blob


def check_readme_walkthrough(root, language, actions=None, timeout=WINDOW_PATH_TIMEOUT):
    """★ 包内 README 的"怎么用"那一节 vs 菜单（**同一份来源**），**逐一种语言**判。

    那一节是打包时从**包内那个二进制自己**用**点名的那种语言**报的 app_actions() 渲染出来的（见
    tools/pack_portable.py 的 assemble），这里再把它与**同一个**报告**双向**对账：少一条、多一条、
    顺序不对、哪一条没人话，都红并点名是哪一项（手抄两份的话，第一条和第二条永远对不上而没人发现）。

    actions=None ⇒ 自己用这一种语言跑一次探针把那张表拿回来（**反证**与独立调用走这条路）。
    -> (rc, [行])
    """
    lines = []
    readme_name = common.readme_name(language)
    readme = os.path.join(os.path.abspath(root), readme_name)
    if not os.path.isfile(readme):
        return 2, ["[FAIL] 包里没有 %s（语言 %s 的那一份）—— 它是**面向用户**的那一份"
                   "（双击之后怎么装上模型与动作）" % (readme_name, language)]
    try:
        with io.open(readme, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as exc:
        return 2, ["[FAIL] %s 读不了：%s" % (readme, exc)]
    if actions is None:
        actions, more = packaged_actions(root, language, timeout=timeout)
        lines += more
        if not actions:
            return 2, lines
    bullets = common.readme_walkthrough(text)
    if bullets is None:
        return 2, lines + ["[FAIL] %s 里没有那一节（标题：%s）—— 「双击之后怎么把一个模型和一段"
                           "动作装上」就在它里面，缺了它用户只能猜"
                           % (readme_name, common.README_WALKTHROUGH_HEADING)]
    got = [label for label, _note in bullets]
    want = [action["label"] for action in actions]
    for label in want:
        if label not in got:
            lines.append("[FAIL] README 的那一节里没有这一项：%s（菜单里有它 —— 用户点得到、文档没说）"
                         % label)
    for label in got:
        if label not in want:
            lines.append("[FAIL] README 的那一节里写了这一项：%s，可是菜单里**没有**它（文档说了、"
                         "用户点不到）" % label)
    for index, (left, right) in enumerate(zip(want, got)):
        if left != right:
            lines.append("[FAIL] README 的那一节与菜单的顺序不一致：第 %d 条 README 是 %r，"
                         "菜单里是 %r" % (index + 1, right, left))
            break
    for label, note in bullets:
        if not note:
            lines.append("[FAIL] README 的那一节里 %r 这一条没有一句说明（只有名字，没有怎么用）"
                         % label)
    if lines:
        return 2, lines
    lines.append("[OK] %s（语言 %s）的那一节与菜单**逐字一致**：%d 项（顺序也一致；两边都来自那个"
                 "二进制用这一种语言自己报的 app_actions()）" % (readme_name, language, len(want)))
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
        return 2, ["[FAIL] 不知道包里有哪几种语言（语言目录读不到，而那次读的每个字节都要进包）"]
    wanted = dict(zip(languages, common.readme_versions(languages)))
    found = set(name for name in common.walk_files(root)
                   if name.startswith(README_PREFIX)
                   and name.endswith(README_SUFFIX))
    lines = []
    for language in languages:
        name = wanted[language]
        if name not in found:
            lines.append("[FAIL] 语言 %s 的那一份 README 不在包里（应有 %s）" % (language, name))
    for name in sorted(found - set(wanted.values())):
        lines.append("[FAIL] 包里有 %s，可它不对应任何一种语言（语言目录里没有它）" % name)
    if lines:
        return 2, lines
    for language in languages:
        rc, more = check_readme_walkthrough(root, language, timeout=timeout)
        lines += more
        if rc != 0:
            return rc, lines
    lines.append("[OK] 包里每一种语言各一份 README：%s"
                 % "、".join("%s -> %s" % (language, wanted[language])
                           for language in languages))
    return 0, lines

# ============================ 随包文本文件（部署白名单的双向核对 + 文档 == 那个出口） ============================


def packaged_api_exit(root, timeout=300):
    """跑包里那个 CLI 的 --api-json（**它自己**的注册表，不是仓库那份）。-> (payload 或 None, [行])"""
    exe = os.path.join(os.path.abspath(root), common.CLI_PACKAGE_NAME)
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return None, ["[FAIL] 造不出一个「包外/仓库外」的工作目录：%s" % "; ".join(tried)]
    try:
        try:
            proc = subprocess.run([exe, "--api-json"], cwd=work, env=common.purified_env(),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] 跑不动 %s --api-json：%s" % (common.CLI_PACKAGE_NAME, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --api-json 跑不起来（rc=%d）：%s"
                         % (common.CLI_PACKAGE_NAME, proc.returncode,
                            blob.strip().replace("\n", " | ")[:400])]
        try:
            return json.loads(proc.stdout), []
        except ValueError as exc:
            return None, ["[FAIL] %s --api-json 的输出不是 JSON：%s" % (common.CLI_PACKAGE_NAME, exc)]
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
            lines.append("[FAIL] 部署白名单里有 %s，包里却没有它" % entry["path"])
        elif not str(entry.get("why") or "").strip():
            lines.append("[FAIL] 部署白名单里的 %s 没有理由（每一条都要说清它凭什么进包）" % entry["path"])
        else:
            lines.append("[OK] %s 在包里（%d 字节）：%s"
                         % (entry["path"], os.path.getsize(full), entry["why"][:60]))
    for rel in sorted(present - listed):
        lines.append("[FAIL] 包里有 %s，部署白名单里没有它（多出来的东西也要说得出理由："
                     "tools/portable_common.py 的 PACKAGE_TEXT_FILES 要跟上）" % rel)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] 随包文本与部署白名单**双向**一致：%d 条（其中 %d 条在 %s/ 下，"
                 "其余在包根上、逐条点名）；包里的 %s/ 目录没有多出来的文件"
                 % (len(listed), len([p for p in listed if "/" in p]),
                    "、".join(common.TEXT_FILE_TOPS), "/".join(common.TEXT_FILE_TOPS)))
    return 0, lines


def check_api_doc(root, payload=None):
    """包里那份 Python API 文档 == **包里那个二进制**的 --api-json。-> (rc, [行])

    判的是**集合与逐参数**（双向），外加逐字节：渲染的那一份不许被人手改过。
    """
    lines = []
    path = os.path.join(os.path.abspath(root), common.api_doc.API_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] 包里没有 %s —— 它是**面向用户**的那一份 Python API 说明"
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
        lines.append("[FAIL] %s 与那个出口渲染出来的那一份**不是同一份字节**：第 %s 行起不同"
                     % (common.api_doc.API_DOC_PATH, got or ["末尾"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s 里有 CR：行尾必须恒为 LF（被记进 manifest 的字节不许随平台变）"
                     % common.api_doc.API_DOC_PATH)
        return 2, lines
    lines.append("[OK] %s == 那个出口（逐字节 + 集合双向：%d 个可见算子、%d 个参数）"
                 % (common.api_doc.API_DOC_PATH, len(common.api_doc.visible_operators(payload)),
                    sum(len(entry.get("params") or [])
                        for entry in common.api_doc.visible_operators(payload))))
    return 0, lines


def check_tree(root, dumpbin=True, needles=None):
    """全部判据。-> (rc, [行], manifest 或 None)。**每一行都以 [OK]/[FAIL] 开头**。"""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return 2, ["[FAIL] 这不是一棵解开的包树：%s" % root], None
    lines = ["[INFO] 判据：%s（Qt pin %s，CPython 随附 %s / pin 系列 %s）"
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
            lines.append("[FAIL] 找不到 dumpbin（导入表闭包要它）：%s" % "; ".join(tried))
            return 2, lines, manifest
        rc, more = deploy_qt.dependency_closure(root, tool)
        lines += more
        if rc != 0:
            return rc, lines, manifest
    # ★ 票 06：最后两条 —— "点得动"与"文档说的是菜单里的那些项" ★
    #   为什么放在最后：前面几条是"包里有没有正确的文件"，这两条是"这些文件合起来是不是一个能用的窗口"
    #   （要真的跑它）。判据自己会造一个**包外**的工作目录、把输入从包外带进去（见 check_window_path）。
    rc, more, blob = check_window_path(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_readmes(root)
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
        raise AssertionError("README 里没有 %r 这一条（反证没删到东西）" % label)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(kept) + "\n")


# ============================ 自证（在副本上做每条反证） ============================

def self_test(root, needles=None):
    """在一份**副本**上逐条做反证；每条都要红，复原之后要绿。返回 rc。"""
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, ("：" + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    base = tempfile.mkdtemp(prefix="mmdm-check-selftest-")
    try:
        rc, lines, _manifest = check_tree(root, dumpbin=False, needles=needles)
        note(rc == 0, "正控：真包必须绿（rc=%d）" % rc,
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
                 "%s ⇒ 红且点名 %r（rc=%d）" % (tag, expect_needle, rc),
                 " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])

        # 反证①：删掉一个必需 DLL（Qt 的平台插件 —— 少了它 GUI 起不来）
        probe("missing-dll", lambda tree: os.remove(
            os.path.join(tree, "platforms", "qwindows.dll")), "platforms/qwindows.dll",
            "反证①：删掉 platforms/qwindows.dll")
        # 反证①b：删掉一个核心 DLL
        probe("missing-core", lambda tree: os.remove(os.path.join(tree, "Qt6Gui.dll")),
              "Qt6Gui.dll", "反证①b：删掉 Qt6Gui.dll")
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
        probe("machine-path", inject, "构建机的绝对路径", "反证②：把一个构建机绝对路径写进 mmdm.exe")
        # 反证③：把包里的 python314.dll 改名（依赖的到底是不是包内那一份）
        def rename_dll(tree):
            os.replace(os.path.join(tree, python_embed.dll_name()),
                       os.path.join(tree, "python313.dll"))
        probe("renamed-dll", rename_dll, "python314.dll", "反证③：把 python314.dll 改名")
        # 反证④：改一个字节（清单的 sha256 立刻对不上）
        def flip(tree):
            path = os.path.join(tree, "Qt6Core.dll")
            with open(path, "r+b") as handle:
                handle.seek(1024)
                byte = handle.read(1)
                handle.seek(1024)
                handle.write(bytes([byte[0] ^ 0xFF]))
        probe("flipped-byte", flip, "sha256", "反证④：改一个字节")
        # 反证⑤：从 notices 里删掉 Qt 那一条
        def drop_notices(tree):
            path = os.path.join(tree, "licenses", "THIRD_PARTY_NOTICES")
            with io.open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace("Qt", "Qx"))
        probe("drop-notices", drop_notices, "THIRD_PARTY_NOTICES", "反证⑤：把 notices 里的 Qt 改掉")
        # 反证⑥：多放一个白名单之外的 DLL（sqldrivers 那类）
        def add_extra(tree):
            os.makedirs(os.path.join(tree, "sqldrivers"), exist_ok=True)
            shutil.copyfile(os.path.join(tree, "Qt6Core.dll"),
                            os.path.join(tree, "sqldrivers", "qsqlite.dll"))
        probe("extra-file", add_extra, "qsqlite.dll", "反证⑥：多放一个 sqldrivers/qsqlite.dll")
        # 反证⑦：删掉运行时的标准库（版本身份与隔离性都在 pth/zip 上）
        probe("version-swap", lambda tree: os.remove(
            os.path.join(tree, common.PYTHON_DIR, python_embed.zip_name())),
            python_embed.zip_name(), "反证⑦：删掉运行时的标准库 python314.zip")
        # ★ 票 06 ★ 反证⑨：窗口路径判据在"那个 exe 跑不起来"时必须红（踩掉无头平台插件）
        tree = fresh("window-path-no-plugin")
        os.remove(os.path.join(tree, "platforms", "qoffscreen.dll"))
        rc, more, _blob = check_window_path(tree)
        blob = "\n".join(more)
        note(rc == 2 and "offscreen" in blob,
             "反证⑨：踩掉 platforms/qoffscreen.dll ⇒ 窗口路径判据红且点名 offscreen（rc=%d）" % rc,
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
        # ★ 票 06 ★ 反证⑩：README 的那一节少一条 ⇒ 红并点名那一项。
        #   那一节的来源是**这个二进制自己**报的菜单清单，所以这里删的正是判据要读的那一行。
        tree = fresh("readme-walkthrough")
        language = common.package_languages()[0]
        actions, more = packaged_actions(tree, language)
        if not actions:
            note(False, "反证⑩：读不到 %s 报的菜单清单" % common.GUI_PACKAGE_NAME,
                 " | ".join(more)[:240])
        else:
            strip_walkthrough_bullet(tree, actions[-1]["label"])
            rc, more = check_readme_walkthrough(tree, language, actions=actions)
            blob = "\n".join(more)
            note(rc == 2 and actions[-1]["label"] in blob,
                 "反证⑩：从 README 的那一节里删掉 %r 这一条 ⇒ 红且点名它（rc=%d）"
                 % (actions[-1]["label"], rc),
                 " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
            rc, more = check_readme_walkthrough(root, language, actions=actions)
            note(rc == 0, "反证⑩的正控：没动过的那一节与菜单逐字一致（rc=%d）" % rc,
                 " | ".join(more)[:240])
        # 反证⑧：改一个**不影响判据**的东西 ⇒ 必须仍然绿（否则判据在乱红）
        def harmless(tree):
            with io.open(os.path.join(tree, "README.txt"), "a", encoding="utf-8", newline="\n") as h:
                h.write("\n（无关注释：这一行不参与任何判据）\n")
        tree = fresh("harmless")
        harmless(tree)
        rc, lines, _manifest = check_tree(tree, dumpbin=False, needles=needles)
        blob = "\n".join(lines)
        note(rc == 2 and "README.txt" in blob,
             "反证⑧：改一个**内容**（README）而不动清单 ⇒ 清单的 sha256 必须抓住它（rc=%d）" % rc,
             " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if failures:
        print("[FAIL] 自证有 %d 条不成立：%s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] 自证：正控与 10 条反证全部成立（外加两条对照：README 被改必须被抓住 / 删掉的那一条复原之后转绿）")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="便携包判据（票 06/09/10）")
    parser.add_argument("--root", required=True, help="一棵解开的包树")
    parser.add_argument("--no-dumpbin", action="store_true", help="跳过导入表闭包")
    parser.add_argument("--self-test", action="store_true", help="在副本上做每条反证")
    parser.add_argument("--quiet", action="store_true", help="只在 [FAIL] 时说话")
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