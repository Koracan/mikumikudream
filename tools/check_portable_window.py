#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那台**窗口**：净化环境里真的跑一遍探针，再判它跑出来的读数。

三件事住在这里：① 探针怎么发令、它的 stdout 那几行 schema 怎么读（parse_steps / parse_actions /
probe_summary …）；② 那一跑的整条链（check_window_path：导入 -> 擦除 -> 存/读工程 -> 新建）；
③ 跑完之后的两族读数 —— 目录渲染（界面文案来自包内那份目录还是 key）与按 op 逐条的会话读数。

为什么单独一份：这三件事共用同一批"期望值来自资产清单"的读法（fixture_facts / model_facts），而它们
与"包这棵树"（check_portable_tree）和"随包文本"（check_portable_docs）的红理由不同。

这一份里的名字由 tools/check_portable.py（**唯一入口**）转发出去：判据与打包入口读的是
`check_portable` 这个名字下面的名字，不是文件 —— 所以「随包判据只有一份入口」这条性质在。
"""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile

import portable_common as common
import window_batch           # 那批字节的两格（身份 / 内容摘要）的解析（唯一一份实现，导入时不读仓库）


# ============================ 窗口路径（票 06 的判据 ） ============================
#
# 为什么打包的判据里要有"真的跑一遍窗口"这一条：
#   上一轮的包验收判了三件事 —— 控件树建得起来、真的渲染出图、CLI 能烘焙 —— 三条都真，可是**没有一条
#   看着"点得动"**，于是"菜单是死项"（用户最初的抱怨）从包验收底下走了过去。这一条补的就是它：
#   在**净化环境**里跑包里那个 exe 的 `python` 入口，用 QAction::trigger() **真的**点那几个菜单项，
#   然后判会话状态与"要上传的那批字节"的 sha256。
#
# 三条纪律（与票 09 同源）：
#   ① cwd 在**仓库外**、也在**包外**（判据自己造一个工作目录）；
#   ② 输入（模型 / 动作 / 工程文件）从**包外**带进去：产品那一步只看得见工作目录里的路径；
#   ③ 跑不起来 / 某一步点名拒绝 / 造不出包外的工作目录 ⇒ **红**（不是 skip —— skip 会让它变空洞）。

#: 窗口路径走的是**新入口名**（argv[1]），不是旧的 flag 形态（--window-probe）。
#: 名字只在**判据**这一侧写一份；产品那一份是 src/gui/entries.cpp 的入口表。
WINDOW_PATH_ENTRY = "python"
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
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S*) "
    r"action=(?P<action>\S*) command=(?P<command>\S*) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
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
    """探针的汇总行 -> {字段: 值}（actions / ops / viewport / uploads / ledger）。"""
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
        #   是当时真正喂给 MMD 的冻结字节（pollution.frozen_sha256）；sha256 那一格记的是已退场的
        #   写手为它那条配方产出的值 —— 两者对那 9 份**刻意不同**（assets/fixtures/manifest.json 有账）。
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


def window_path_entry(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


def window_path_scrub(frame):
    return "mmdm.invoke_operator('set_frame', frame=%d)" % frame


def window_path_flush():
    """要画面的那一条调用：探针自己不踢拍，谁要画面谁在脚本里写这一条。"""
    return "mmdm.invoke_operator('flush')"


def window_path_is_flush(line):
    return line == window_path_flush()


def window_path_ops(inbox, project, scrub):
    """这条判据的脚本（**唯一一份**：文档、票面、判据都引它）。

    走的是**菜单项**（trigger_action 点那四个稳定名）而不是绕开菜单的旁路 —— 判的就是"点得动"。
    **顺序必须与 window_path_answers() 的消耗顺序一致**：4 个菜单项依次吃掉队列里的 4 个路径。
    每一条写调用之后紧跟一条 flush（flush 不消耗答案队列）：写调用只改会话，画面是那一次 flush 装的，
    所以画面那几格（身份 / 内容摘要 / 它站在哪一帧）读的都是 flush 那一步，而不是写调用那一步。
    """
    return [
        window_path_entry("mmdm_action_import_pmx"),      # ① 菜单：导入 PMX 模型（答案队列 #1 = 模型）
        window_path_flush(),                              #    这一条之后才有画面可读
        window_path_entry("mmdm_action_import_vmd"),      # ① 菜单：导入 VMD 动作（队列 #2 = 动作）
        window_path_flush(),
        window_path_scrub(scrub),                         # ② 擦洗（不是 0、也不是末帧）
        window_path_flush(),
        window_path_entry("mmdm_action_save_project"),    # ③ 菜单：保存工程（队列 #3 = 工程文件）
        window_path_flush(),
        window_path_scrub(0),                             #    回到第 0 帧（第 1 步的内容摘要应当逐字回来）
        window_path_flush(),
        window_path_entry("mmdm_action_open_project"),    # ③ 菜单：打开工程（队列 #4 = 同一个文件）
        window_path_flush(),
        window_path_scrub(scrub),                         # ③ 同一帧、同一批字节，必须逐字相同
        window_path_flush(),
        window_path_entry("mmdm_action_new_project"),     # ④ 菜单：新建工程（会话真的回到空）
        window_path_flush(),
    ]


def window_path_pictures(ops):
    """{写调用的下标: 紧跟它的那条 flush 的下标}（按脚本自己的构造取，不手算序号）。"""
    return {index: index + 1 for index in range(len(ops) - 1)
            if not window_path_is_flush(ops[index]) and window_path_is_flush(ops[index + 1])}


def window_path_picture(ops, index):
    """那一条写调用之后取画面的那一步；None 表示它之后没有 flush（这一次调用没有画面可读）。"""
    return window_path_pictures(ops).get(index)


def window_path_index(ops, line, after=-1):
    """脚本里 after 那一步之后第一次出现 line 的那一步；None 表示脚本里没有这一条调用。"""
    for index in range(after + 1, len(ops)):
        if ops[index] == line:
            return index
    return None


def window_path_answers(inbox, project):
    """对话框答案队列（**与 window_path_ops 的 4 个 trigger 一一对应**）。"""
    return [os.path.join(inbox, WINDOW_PATH_MODEL),
            os.path.join(inbox, WINDOW_PATH_MOTION),
            project,
            project]


def write_window_path_script(script):
    """这一跑的脚本落成盘上一份**文件**（探针只收文件，不收内联源码）。-> (目录, 路径)。

    目录造在系统临时目录里：这条判据的 cwd 与输入都在**包外**，脚本也一样。
    """
    directory = tempfile.mkdtemp(prefix="mmdm-window-path-")
    path = os.path.join(directory, "window-path.py")
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(line + "\n" for line in script))
    return directory, path


def run_window_script(root, script, answers=(), cwd=None, timeout=WINDOW_PATH_TIMEOUT, env=None,
                      entry=WINDOW_PATH_ENTRY):
    """跑一次**包里那个** GUI 的 python 入口（净化环境 + cwd 在包外）。-> (rc, 原始输出)。

    script 是这一跑的脚本行；它们先落成盘上一份文件，再作为 --script 交进去。
    env 给「那次读额外要的东西」用 —— 语言由调用方**点名**之后传进来（见 packaged_actions 与
    common.render_env），这里不替谁猜一种。
    """
    exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)
    #   新入口名形态：argv[1] 是**入口名**（python），不是旧的 flag 形态（--window-probe）。
    #   票 15 第一项判的就是这件事，所以 argv 的第一格由常量给，不在这里手写字符串。
    argv = [exe, entry]
    directory, path = write_window_path_script(script)
    argv += ["--script", path]
    extra = {DIALOG_ANSWERS_ENV: ";".join(answers)} if answers else None
    env = env if env is not None else common.purified_env(extra)
    workdir = cwd or os.path.dirname(exe)
    try:
        proc = subprocess.run(argv, cwd=workdir, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run %r: %s" % (argv, exc)
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def packaged_actions(root, language, timeout=WINDOW_PATH_TIMEOUT):
    """跑一次包里那个 GUI（**一条无害的调用**），把 app_actions() 那张表**用点名的那种语言**读回来。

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
        rc, blob = run_window_script(root, [window_path_entry("mmdm_action_help_about")], cwd=work,
                                    timeout=timeout, env=common.render_env(language))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if rc != 0:
        return [], ["[FAIL] %s window path entry will not run (rc=%d): %s"
                    % (common.GUI_PACKAGE_NAME, rc, blob.strip().replace("\n", " | ")[:400])]
    actions = parse_actions(blob)
    if not actions:
        return [], ["[FAIL] the probe report of %s has not a single menu action (that listing is the only exit of app_actions()): %s"
                    % (common.GUI_PACKAGE_NAME, blob.strip().replace("\n", " | ")[:400])]
    return actions, []


def check_window_path_entry_name(root, work_root=None, timeout=WINDOW_PATH_TIMEOUT):
    """票 15 第一项 窗口路径走**新入口名**：包里那个 GUI 的 argv[1] 是入口名，不是旧的 flag 形态。

    判两件事（各有一个会失败的路径）：
      ① 正控：新入口名那条路**真的**跑得起来（一条无害的调用，净化环境 + cwd 在包外），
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
        #   一条无害的调用（点"关于"那个菜单项）：它不碰会话也不碰视口，于是这一臂只判"入口跑不跑得起来
        #   + 判据读的那几格还在不在"，不重复 check_window_path 的那 8 条调用。
        probe_op = window_path_entry("mmdm_action_help_about")
        rc_new, blob = run_window_script(root, [probe_op], cwd=work_root, timeout=timeout)
        note(rc_new == 0,
             "the new entry name %s works (rc=0; the packaged binary accepts this argv[1])" % WINDOW_PATH_ENTRY,
             "the new entry name %s does not work (rc=%s): %s" % (WINDOW_PATH_ENTRY, rc_new, blob.strip()[-300:]))
        summary = probe_summary(blob)
        note(summary is not None and summary.get("ops") == "1",
             "the probe reported that verdict line (%s)" % json.dumps(summary, ensure_ascii=False)[:180],
             "the new entry name ran but did not report that verdict line (the shape of the criterion changed:"
             " one help trigger is one call): %r" % summary)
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
        rc_old, blob_old = run_window_script(root, [probe_op], cwd=work_root, timeout=timeout,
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
                      ("docks", ("dock.structure", "dock.properties", "dock.help")))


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
        rc, blob = run_window_script(root, [window_path_entry("mmdm_action_help_about")], cwd=work_root,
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
    """读探针的原始输出，判那三件事（+ 新建 + 写调用自己不取画面）。-> [行]（有 [FAIL] ⇒ 红）。"""
    lines = []
    steps = parse_steps(blob)

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    if len(steps) != len(ops):
        note(False, "", "window path: the probe reported only %d ops while the script has %d (did it crash? was it refused?) -- the raw output is above"
             % (len(steps), len(ops)))
        return lines

    #   ---- 画面那几格读的是**紧跟写调用的那条 flush** 那一步：取画面只有常驻拍时钟与 flush 两处，探针自己
    #   不踢拍，于是写调用那一步手里还是上一步那一批字节。身份那一格（[STEP] 行的 upload=）只判形状：它回答
    #   "是不是刚交过来的那一批"，里面有只增的序号 ⇒ 同一帧两次读会不同，拿它比"字节变没变"既会永远红、
    #   又会永远绿；内容摘要（[VIEWPORT] 行的 conclusion_batch_sha256）才答"是哪一份字节"。
    batches = parse_batches(blob)

    def step_at(index):
        return steps[index] if index is not None else {}

    def batch_digest(index):
        if index is None:
            return "-"
        return (batches.get(index) or {}).get("conclusion_batch_sha256") or "-"

    def batch_frame(index):
        if index is None:
            return "-"
        return (batches.get(index) or {}).get("conclusion_frame", "-")

    #   每一步由**构造它的那条调用**点名，序号从脚本里找（脚本一改这里跟着改，没有手算的数字）。
    named = (("import_pmx", window_path_entry("mmdm_action_import_pmx")),
             ("import_vmd", window_path_entry("mmdm_action_import_vmd")),
             ("scrub", window_path_scrub(scrub)),
             ("save", window_path_entry("mmdm_action_save_project")),
             ("rewind", window_path_scrub(0)),
             ("open", window_path_entry("mmdm_action_open_project")),
             ("new", window_path_entry("mmdm_action_new_project")))
    at = {}
    missing = []
    for role, call in named:
        index = window_path_index(ops, call)
        if index is None:
            missing.append(role)
        else:
            at[role] = index
    if "open" in at:
        again = window_path_index(ops, window_path_scrub(scrub), after=at["open"])
        if again is None:
            missing.append("scrub_again")
        else:
            at["scrub_again"] = again
    if missing:
        note(False, "", "window path: this script has no step for %s -- the judge names every step by the call that"
             " builds it, so the two disagree about what this run contains (the script is above)"
             % ", ".join(missing))
        return lines

    def picture(role):
        return window_path_picture(ops, at[role])

    def picture_digest(role):
        return batch_digest(picture(role))

    def picture_frame(role):
        return batch_frame(picture(role))

    def picture_step(role):
        return step_at(picture(role))

    #   ---- 每一条写调用与它后面那条 flush：删掉一条 flush，那一次写调用就没有画面可读（这里点名，不静默）。
    write_calls = [index for index, line in enumerate(ops) if not window_path_is_flush(line)]
    unpictured = [index for index in write_calls if window_path_picture(ops, index) is None]
    note(not unpictured,
         "(0) every writing call of this script is followed by a flush (%d writing call(s), %d flush(es)), so every"
         " one of them has a picture of its own to read" % (len(write_calls), len(ops) - len(write_calls)),
         "(0) op(s) %s: this writing call is not followed by a flush, so not one cell of this run says whether the"
         " picture followed it -- a script that writes and never asks for a picture judges nothing"
         % ", ".join(str(item) for item in unpictured))
    refused = [index for index in range(len(steps))
               if window_path_is_flush(ops[index]) and steps[index]["ok"] != "1"]
    note(not refused,
         "(0) every flush of this script ran (ok=1): the picture cells of every writing call are readings of this run",
         "(0) op(s) %s: this flush did not run (ok=%s message=%s) -- the picture cells of the writing call before it"
         " are not a reading of this run"
         % (", ".join(str(item) for item in refused),
            ", ".join(steps[item]["ok"] for item in refused),
            "; ".join(steps[item]["message"] for item in refused)))

    #   ---- 那三条判据读的四个画面：导入之后的第一帧、擦洗到的那一帧、回到第 0 帧、存读之后再擦洗到同一帧。
    #   别的画面（例如新建工程之后）本来就没有东西可画。
    read_roles = ("import_pmx", "scrub", "rewind", "scrub_again")
    unreadable = [role for role in read_roles if picture(role) is None or picture_digest(role) == "-"]
    note(not unreadable,
         "(0) every flush these checks read reports the content digest of the batch it hands over: %s"
         % ", ".join("%s=op %s:%s" % (role, picture(role), picture_digest(role)) for role in read_roles),
         "(0) the probe printed no content digest for %s: the three checks below read conclusion_batch_sha256 on the"
         " [VIEWPORT] row of the flush that follows each of these writing calls and cannot say anything without it"
         " (a cell that cannot be read is red here, never a silent pass)" % ", ".join(unreadable))
    off_frame = [index for index in range(len(steps))
                 if (batches.get(index) or {}).get("conclusion_frame") not in (None, steps[index]["upload_frame"])]
    note(not off_frame,
         "(0) on every op the batch a content digest belongs to is the batch the [STEP] row talks about"
         " (conclusion_frame == upload_frame)",
         "(0) op(s) %s: the [VIEWPORT] row's conclusion_frame disagrees with the [STEP] row's upload_frame -- the"
         " digest read below would belong to another op's batch" % ", ".join(str(item) for item in off_frame))
    not_an_identity = [role for role in read_roles
                       if BATCH_IDENTITY_RE.match(str(picture_step(role).get("upload", "-"))) is None]
    note(not not_an_identity,
         "(0) the batch cell of every flush these checks read is an identity (frame / start frame / preview / pose"
         " / edit version / counts / per-instance pose numbers, no digest in it)",
         "(0) %s: the batch cell of the flush that follows this writing call is not an identity: %s -- that cell"
         " answers 'is this the batch that was just handed over', never 'which bytes are these'"
         % (", ".join(not_an_identity),
            "; ".join("%s: op %d held upload=%r and its flush is %s with upload=%r"
                      % (role, at[role], steps[at[role]]["upload"],
                         "missing" if picture(role) is None else "op %d" % picture(role),
                         picture_step(role).get("upload", "-"))
                      for role in not_an_identity)))

    #   那三条判据要比的四个读数（按 flush 那一步点名取，读不到就是 "-"）。
    frame_zero_bytes, frame_zero_frame = picture_digest("import_pmx"), picture_frame("import_pmx")
    scrub_bytes, scrub_frame = picture_digest("scrub"), picture_frame("scrub")
    back_zero_bytes = picture_digest("rewind")
    scrub_back_bytes = picture_digest("scrub_again")

    def fields(index):
        step = steps[index]
        return step, {key: value for key, value in step["state_fields"].items()}

    def integer(text):
        try:
            return int(text)
        except (TypeError, ValueError):
            return None

    # ---- ① 导入：菜单里那两项真的做事（不是死项）----
    step, state = fields(at["import_pmx"])
    note(step["ok"] == "1" and step["action"] == "mmdm_action_import_pmx"
         and step["command"] == "add_model",
         "(1) import the PMX (%s): ok=1 command=add_model" % step["op"],
         "(1) importing the PMX: the verdict of %s is ok=%s action=%s command=%s -- "
         "clicking it and nothing happening is exactly what this one has to condemn (the entry is not wired to the session)"
         % (step["op"], step["ok"], step["action"] or "-", step["command"] or "-"))
    note(state.get("has_session") == "1" and state.get("has_model") == "1"
         and state.get("has_motion") == "0" and (integer(state.get("bones")) or 0) > 0,
         "(1) the session has the model now: has_session=1 has_model=1 has_motion=0 bones=%s model=%s"
         % (state.get("bones"), state.get("model")),
         "(1) the session state after importing the PMX is wrong: has_session=%s has_model=%s has_motion=%s bones=%s"
         % (state.get("has_session"), state.get("has_model"), state.get("has_motion"),
            state.get("bones")))

    step, state = fields(at["import_vmd"])
    note(step["ok"] == "1" and step["action"] == "mmdm_action_import_vmd"
         and step["command"] == "open_motion",
         "① 导入 VMD（%s）：ok=1 command=open_motion" % step["op"],
         "① 导入 VMD：%s 的结论是 ok=%s command=%s"
         % (step["op"], step["ok"], step["command"] or "-"))
    note(state.get("has_model") == "1" and state.get("has_motion") == "1",
         "① 会话里有了模型与动作：has_model=1 has_motion=1",
         "① 导入 VMD 之后会话状态不对：has_model=%s has_motion=%s"
         % (state.get("has_model"), state.get("has_motion")))
    note(integer(state.get("end")) == expect_end,
         "① 活末帧 == 动作末帧：end=%s（清单说这份动作的末帧是 %d）" % (state.get("end"), expect_end),
         "① 活末帧 != 动作末帧：end=%s，期望 %d（会话的活末帧是从键重算出来的那个数；"
         "装载记录 load_end=%s 只作诊断）" % (state.get("end"), expect_end, state.get("load_end")))
    drawn = picture_step("import_pmx")
    note(frame_zero_bytes != "-" and BATCH_IDENTITY_RE.match(str(drawn.get("upload", "-"))) is not None,
         "(1) after the import there is a batch to draw: identity %s (%s vertices / %s indices), and the probe"
         " computed the content digest of that batch itself: %s (both cells are read on the flush that follows the"
         " import, which is where the picture is taken)"
         % (drawn.get("upload"), drawn.get("upload_vertices"), drawn.get("upload_indices"), frame_zero_bytes),
         "(1) after the import there is **no** batch of bytes to draw (the flush that follows the import reports"
         " upload=%r, conclusion_batch_sha256=%s): the viewport is empty"
         % (drawn.get("upload", "-"), frame_zero_bytes))

    # ---- ② 擦洗 ⇒ 要上传的那批字节的 sha256 变 ----
    step, state = fields(at["scrub"])
    note(step["ok"] == "1" and step["command"] == "set_frame"
         and integer(state.get("frame")) == scrub,
         "(2) scrub to frame %d: ok=1 frame=%s" % (scrub, state.get("frame")),
         "(2) scrubbing to frame %d did not work: ok=%s frame=%s" % (scrub, step["ok"], state.get("frame")))
    note(scrub_bytes not in ("-", frame_zero_bytes),
         "(2) the bytes to upload changed after the scrub: %s (frame %s) -> %s (frame %s) -- the flush that follows"
         " the scrub takes a new picture, and the picture moves with the frame"
         % (frame_zero_bytes, frame_zero_frame, scrub_bytes, scrub_frame),
         "(2) the bytes to upload did **not** change after the scrub (the flush that follows it reports"
         " conclusion_batch_sha256 still %s, frame %s): the frame changed but the picture did not follow"
         % (scrub_bytes, scrub_frame))

    # ---- ③ 工程文件 存 → 读 ----
    step, _state = fields(at["save"])
    note(step["ok"] == "1" and step["action"] == "mmdm_action_save_project"
         and step["command"] == "python_scripts/save_project.py",
         "(3) save the project (%s): ok=1 command=python_scripts/save_project.py" % step["op"],
         "(3) saving the project: ok=%s action=%s command=%s message=%s"
         % (step["ok"], step["action"] or "-", step["command"] or "-", step["message"]))

    step, state = fields(at["rewind"])
    note(step["ok"] == "1" and integer(state.get("frame")) == 0 and back_zero_bytes == frame_zero_bytes
         and back_zero_bytes != "-",
         "(3) back at frame 0 the same frame is the same bytes: conclusion_batch_sha256 %s == %s (frame %s)"
         % (back_zero_bytes, frame_zero_bytes, picture_frame("rewind")),
         "(3) after going back to frame 0 the batch of bytes for that frame changed: conclusion_batch_sha256=%s"
         " (frame %s) while the frame 0 batch at the start was %s (frame %s) -- the same frame has to be the same"
         " bytes (the rewind computes them again from the same data)"
         % (back_zero_bytes, picture_frame("rewind"), frame_zero_bytes, frame_zero_frame))

    step, state = fields(at["open"])
    note(step["ok"] == "1" and step["action"] == "mmdm_action_open_project"
         and step["command"] == "open_project" and state.get("from_project") == "1",
         "(3) open the project (%s): ok=1 command=open_project from_project=1 project=%s"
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

    step, state = fields(at["scrub_again"])
    note(step["ok"] == "1" and integer(state.get("frame")) == scrub,
         "(3) after save -> load, scrub to frame %d again: ok=1 frame=%s" % (scrub, state.get("frame")),
         "(3) after save -> load, scrubbing to frame %d did not work: ok=%s frame=%s" % (scrub, step["ok"], state.get("frame")))
    note(scrub_back_bytes == scrub_bytes and scrub_back_bytes != "-",
         "(3) after save -> load the same frame is the same bytes: conclusion_batch_sha256 %s == %s (frame %s)"
         % (scrub_bytes, scrub_back_bytes, scrub_frame),
         "(3) after save -> load the batch of bytes for the same frame differs: conclusion_batch_sha256=%s before the"
         " save, %s after the project was read back (frame %s) -- did the project round trip lose the edit data?"
         % (scrub_bytes, scrub_back_bytes, scrub_frame))

    # ---- ④ 新建工程 ⇒ 会话真的回到空 ----
    step, state = fields(at["new"])
    note(step["ok"] == "1" and step["command"] == "new_project"
         and state.get("has_session") == "1" and state.get("has_model") == "0"
         and state.get("has_motion") == "0",
         "(4) new project (%s): ok=1 an empty project is open (has_session=1 has_model=0 has_motion=0: the"
         " session stands, the model is gone)" % step["op"],
         "(4) new project: ok=%s command=%s has_session=%s has_model=%s has_motion=%s message=%s"
         % (step["ok"], step["command"] or "-", state.get("has_session"), state.get("has_model"),
            state.get("has_motion"), step["message"]))

    # ---- ⑤ 这一串 op 真的都跑了，而且每一次调用都报出它自己那一句 ----
    summary = probe_summary(blob)
    note(summary is not None and summary.get("ops") == str(len(ops)),
         "(5) every op of this script ran: ops=%s (%d ops)"
         % (summary.get("ops") if summary else "-", len(ops)),
         "(5) this run ran the wrong number of ops: the summary line is %r (this script has %d ops)"
         % (summary, len(ops)))

    # ---- ⑥ "没有从仓库里读"的字据：产品那一步只看得见工作目录里的路径 ----
    if fixtures_source:
        note(os.path.normcase(fixtures_source) not in os.path.normcase(blob.replace("/", os.sep)),
             "(6) this run read the inputs from the working directory **outside** the package (the repository %s never showed up in the output)"
             % fixtures_source,
             "(6) the repository input directory %s showed up in the output => that step of the product read from the repository" % fixtures_source)

    # ---- ⑦ 写调用自己那一步没有取画面（"取画面只有常驻拍时钟与 flush"这条法则的另一面）----
    #   写调用那一步手里还是它前面那一步那一批字节（身份与内容摘要逐字相同），画面是紧跟它的那条 flush 装的。
    #   第一条写调用之前没有前一步可对：那一条只要不是把它自己那条 flush 交出来的那份字节读了回来，就是没取画面。
    took_a_picture = []
    for index in write_calls:
        flushed = window_path_picture(ops, index)
        if flushed is None:
            continue                                    # 上面已经点过名了
        held = (steps[index]["upload"], batch_digest(index))
        if index == 0:
            if batch_digest(0) == batch_digest(flushed):
                took_a_picture.append("op 0 (%s) already held the bytes its own flush hands over"
                                      " (conclusion_batch_sha256 %s)" % (steps[0]["op"], batch_digest(0)))
            continue
        before = (steps[index - 1]["upload"], batch_digest(index - 1))
        #   换掉一份工程的那两条写调用手里那一批属于被换掉的那一份：它们只许把它放掉（两格都成 none），
        #   不许换成另一批 —— 画面仍然只由紧跟的那条 flush 装。
        let_go_of_the_project = steps[index]["command"] in ("open_project", "new_project")
        if held != before and not (let_go_of_the_project and held == ("-", "-")):
            took_a_picture.append("op %d (%s) reports upload=%r conclusion_batch_sha256=%s while the step before it"
                                  " held upload=%r conclusion_batch_sha256=%s"
                                  % (index, steps[index]["op"], held[0], held[1], before[0], before[1]))
    note(not took_a_picture,
         "(7) not one writing call took a picture of its own: on each of the %d writing calls this script makes, the"
         " batch cell and the content digest are verbatim what the step before it already held (the two calls that"
         " swap the project may instead let go of it: both cells read none), and the flush right after it is the step"
         " whose cells the checks above read" % len(write_calls),
         "(7) a writing call took a picture of its own (only the beat clock and the flush may hand over a batch): %s"
         % "; ".join(took_a_picture))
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
        lines.append("[INFO] the script of the window path (the single copy: check_portable.window_path_ops): %s"
                     % " | ".join(ops))
        rc, blob = run_window_script(root, ops, answers=answers, cwd=work_root, timeout=timeout)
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
