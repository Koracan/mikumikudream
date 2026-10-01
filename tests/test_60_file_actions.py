#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02（.scratch/gui-wiring/issues/02-file-actions-and-dialogs.md）：
**文件动作的真对话框与错误面**（新建 / 导入 PMX · VMD / 打开工程 / 保存工程）。

用户拿到便携包后点「导入 PMX · VMD」什么反应都没有 —— 票 01 把「菜单 → 命令 → 会话」接上，并让本票
这三项暂时**点名拒绝**（「这一票还没做（票 02）」）。本票把它们变成真的：人点弹真 QFileDialog、
无头走 $MMDM_FILE_DIALOG_ANSWERS 注入队列、**两条路走同一条命令**，失败点名且不留半成品。

本文件钉六件事：
  ① 「导入 PMX · VMD」= **一个**对话框（过滤器同时收 *.pmx 与 *.vmd）+ 按扩展名分支：
     .pmx ⇒ 新会话 + 模型；.vmd ⇒ 装进**当前**会话的动作（没有模型 ⇒ 点名拒绝）；别的扩展名 ⇒ 点名拒绝；
  ② 打开 / 保存工程走**既有**工程文件实现，两条判据：与「--timeline-dump --project-load」在**同一个
     文件**上的会话状态**逐字段对账**；存 → 读 → 再存**逐字节相同**（sha256 由 Python 自己算）；
  ③ 对话框的**二分**：注入时 = 队列（唯一入口是 FileDialogAnswers，本文件不另读环境变量）；
     没注入 + offscreen ⇒ **点名拒绝**（无头下绝不弹模态框 —— 弹了会挂住无人可点的探针）；
  ④ 错误面：失败写进**状态栏**（活控件，带文件名与原因）+ stderr 一行 + 结论 message 点名；
  ⑤ 失败路径（每条一个用例）：不存在的 PMX / 不存在的 VMD（没有模型）/ 不存在的工程文件 / 坏 JSON 的
     工程文件 / 保存到不存在的目录 / 注入队列空 / 没注入却在无头下点菜单 ⇒ 全部**点名 + rc 非零 +
     不留下半个产物**；
  ⑥ 契约不动：只有那三项的 ticket 从 2 变 0（其余 11 项一字不改）；--smoke-test 仍 key widgets=13/13；
     （★ 票 03 ★：「打关键帧」的 ticket 3 -> 0 也改了本文件的两处台账断言 —— 见下方各自的注释）
     （★ 票 05 ★：「导出烘焙 VMD」的 ticket 5 -> 0 同理改了本文件的两处台账断言；它现在是**真的**了，
       自己的判据在 tests/test_63_export_baked_vmd.py —— 本文件不再声称它"继续点名拒绝"。）

反证（**手工**做一次、原始输出记在票面 Comments；本文件不藏临时开关 —— 开关会让正控失去意义）：
  A 让对话框包装器（src/gui/file_dialogs.cpp）**不做存在性检查**就交出去 ⇒ 「不存在的文件必须点名」
    那条红（红在"**文件对话框**点了名"这一条上）；
  B 让「没有模型就导入 VMD」**静默当成成功** ⇒ 那条红（红在 ok=0 这一条上）。
  A 与 B 走**同一个**判据函数：assert_named_refusal()（下面那一个）。

跳过与红的分界（与票 13/59 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由与候选路径由 test_13_gui_shell 给）；
  * 显式指定了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 需要完整人物模型的用例走 require_miku() / require_lamb()：**缺了 ⇒ 红**（不 skip）。
"""
import hashlib
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 探针的跑法与解析**只有一份**（票 59 的实现）：本文件借它，不抄第二份。
from test_59_window_wiring import (  # noqa: E402
    run_probe, run_raw, text_of, steps, one_step,
)
import ground_truth as gt  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_BONES = 4
FIXTURE_END = 40
# 一个**存在**的、既不是 .pmx 也不是 .vmd 的文件（"认不出扩展名 ⇒ 点名拒绝"那条用例用它）。
NOT_A_MODEL = "docs/build/qt-gui.md"

TMP = "build/test-tmp/t60-file-actions"          # 交给 exe 的路径一律**仓库相对**（日志纪律）
TMP_ABS = os.path.join(ROOT, TMP)

# ---- 动作清单（**本文件自己写的那一份**；与票 59 那份只差这三个 ticket 2 -> 0，其余 11 项一字不改）----
# 稳定名 -> (挂哪个菜单, 接到哪条命令, 那一票还没做是几号；0 = 已经实现)
ACTIONS = {
    "mmdm_action_new_project": ("mmdm_menu_file", "new_project", 0),
    "mmdm_action_import_pmx_vmd": ("mmdm_menu_file", "open_model", 0),
    "mmdm_action_open_project": ("mmdm_menu_file", "open_project", 0),
    "mmdm_action_save_project": ("mmdm_menu_file", "save_project", 0),
    # ★ 票 05 ★：「导出烘焙 VMD」也从"点名拒绝（票 05）"变成真的 ⇒ ticket 5 -> 0
    #（这一格是本文件从票 03 交出来之后**唯一**被改的地方；它的判据在 tests/test_63_export_baked_vmd.py）。
    "mmdm_action_export_baked_vmd": ("mmdm_menu_file", "export_baked_vmd", 0),
    "mmdm_action_quit": ("mmdm_menu_file", "quit", 0),
    "mmdm_action_undo": ("mmdm_menu_edit", "undo", 0),
    "mmdm_action_redo": ("mmdm_menu_edit", "redo", 0),
    # ★ 票 03 ★：「打关键帧」从"点名拒绝（票 03）"变成真的 ⇒ ticket 3 -> 0
    #（这一格是本文件从票 02 交出来之后**唯一**被改的地方；它的判据在 tests/test_61_*.py）。
    "mmdm_action_keypose": ("mmdm_menu_edit", "keypose", 0),
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_viewport", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_timeline", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panels", 0),
    # ★ 票 09 ★：**新增**的一项（动作清单只增不减）：View → 物理预览（切会话的 profile）。
    #   本文件从票 05 交出来之后只动了这一格与下面那个计数（14 -> 15）。
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    # ★ 票 10 ★：**新增**的一项（动作清单只增 —— 旧 15 项一字未动）：View → 对齐会话相机
    #   （把视口的相机从**编辑器相机**回到**会话相机**；判据在 tests/test_66_viewport_navigation.py）。
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "align_camera", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}
# 还没实现的项：★ 票 05 之后**一项都没有**（票 01 立的"未实现项不是死项"这条规矩这一轮用完了）★。
# 它仍然会被判：下面 test_the_ticket_05_action_is_now_real_and_has_its_own_judgement 要求它是空的，
# 而且探针报出来的台账里不许再出现 ticket != 0（有人把某一项退回去 ⇒ 当场红）。
STILL_NOT_IMPLEMENTED = {name: spec[2] for name, spec in ACTIONS.items() if spec[2] != 0}

DIALOG_LINE = re.compile(
    r"^\[DIALOG\] kind=(?P<kind>\S+) what='(?P<what>.*?)' filter='(?P<filter>.*?)' "
    r"source=(?P<source>\S+) path=(?P<path>.*)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
SAVE_HASH = re.compile(r"sha256=(?P<sha>[0-9a-f]{64})")


# ---------------------------------------------------------------- 小工具
def work(name, text=None):
    """TMP 里的一个产物路径（**仓库相对**：交给 exe 的路径不许是绝对盘符）。"""
    os.makedirs(TMP_ABS, exist_ok=True)
    absolute_path = os.path.join(TMP_ABS, name)
    if os.path.isfile(absolute_path):
        os.remove(absolute_path)
    if text is not None:
        with open(absolute_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return TMP + "/" + name


def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(relative):
    with open(absolute(relative), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def dialog_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = DIALOG_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["path"] = fields["path"].strip("'")   # 报告里路径是 '...' 引起来的
            out.append(fields)
    return out


def status_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = STATUS_LINE.match(line.strip())
        if match:
            out[int(match.group("index"))] = match.groupdict()
    return out


def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def last_step(proc):
    return steps(proc)[-1]


def assert_named_refusal(test, proc, words=(), path=None, state=None):
    """★ **两条反证共用**的那一个判据函数（票面要求）★

    一次失败的文件动作必须同时做到四件事（每一条都是一个独立的断言，红在哪一条一眼看得见）：
      ① 结论是 ok=0 + status=refused —— **不静默成功**（反证 B 就红在这一条：让"没有模型就导入 VMD"
         静默成功 ⇒ ok=1）；
      ② 点名文本里含约定的词（文件名 / 原因 / 怎么办）—— **对话框包装器点了名**（反证 A 就红在这一条：
         摘掉包装器的存在性检查 ⇒ 换成了下面读盘 / 写盘那一层的报错，那一句不在这里的点名词表里）；
      ③ rc **非零**（点名拒绝了就不许以 0 退出）；
      ④ 不留下半个产物：调用方用 state= 说清"上一条会话 / 状态必须原样还在"。

    "失败"这件事的形状只有一个；两条反证各红在它的一面 —— 这是票 02 与票 01 相同的做法
    （票 01 的 A/B 共用 check_window_op() 的"恰好一行"规则）。
    """
    blob = text_of(proc)
    step = last_step(proc)
    test.assertEqual(step["ok"], "0", "失败的动作必须 ok=0（不许静默成功）：%s" % step["raw"])
    test.assertEqual(step["status"], "refused", "失败的动作必须点名拒绝：%s" % step["raw"])
    test.assertNotEqual(proc.returncode, 0, "点名拒绝了，可是 rc=0（失败不许看起来像绿）：\n%s" % blob)
    for word in words:
        test.assertIn(word, step["message"],
                      "点名文本里没有 %r（要求：文件名 + 原因 + 怎么办）：%s" % (word, step["raw"]))
    if path is not None:
        test.assertIn(path, step["message"], "点名文本里没有那个路径 %r：%s" % (path, step["raw"]))
    if state is not None:
        for key, value in state.items():
            test.assertEqual(step["state_fields"][key], value,
                             "%s=%s（期望 %s）—— 失败的动作动了它不该动的东西：%s"
                             % (key, step["state_fields"][key], value, step["raw"]))
    return step


def make_project(name, frame=5):
    """用 GUI 自己存一份工程文件（夹具模型 + 夹具动作；profile=none ⇒ 与窗口里的会话同一形状）。"""
    path = work(name)
    proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                     "frame:%d" % frame, "save-project:" + path)
    if proc.returncode != 0:
        raise AssertionError("存不出工程文件（%s）：\n%s" % (path, text_of(proc)))
    return path, proc


# ---------------------------------------------------------------- ① 导入 PMX · VMD
class ImportPmxVmdTest(unittest.TestCase):
    """「导入 PMX · VMD」= **一个**对话框（收 *.pmx 与 *.vmd）+ 按扩展名分支（设计写在票面 Comments）。"""

    def test_a_pmx_answer_opens_a_new_session_with_the_model(self):
        proc = run_probe("trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(step["action"], "mmdm_action_import_pmx_vmd", step["raw"])
        self.assertEqual(step["command"], "open_model", step["raw"])
        self.assertEqual(step["log_delta"], "1", "这一项必须让命令日志长**恰好一行**：%s" % step["raw"])
        state = step["state_fields"]
        self.assertEqual(state["has_model"], "1", step["raw"])
        self.assertEqual(state["has_motion"], "0", step["raw"])
        self.assertEqual(state["model"], FIXTURE_MODEL_NAME, step["raw"])
        self.assertEqual(state["bones"], str(FIXTURE_BONES), step["raw"])
        self.assertIn(FIXTURE_MODEL, step["message"], step["raw"])

    def test_the_one_dialog_accepts_both_extensions_and_branches_by_extension(self):
        """**一个**对话框：DIALOG 行的过滤器同时收 *.pmx 与 *.vmd；PMX ⇒ 模型、VMD ⇒ 当前会话的动作。"""
        proc = run_probe("trigger:mmdm_action_import_pmx_vmd", "trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 2, "两次触发应当只开**两个**对话框（各一个）：\n%s" % blob)
        for entry in dialogs:
            self.assertEqual(entry["kind"], "import-pmx-vmd", entry)
            self.assertIn("*.pmx", entry["filter"], entry)
            self.assertIn("*.vmd", entry["filter"], entry)
            self.assertEqual(entry["source"], "queue", entry)
        self.assertEqual([entry["path"] for entry in dialogs], [FIXTURE_MODEL, FIXTURE_MOTION], dialogs)
        model_step = one_step(proc, 0)
        motion_step = one_step(proc, 1)
        self.assertEqual(model_step["state_fields"]["has_model"], "1", model_step["raw"])
        self.assertEqual(model_step["state_fields"]["has_motion"], "0", model_step["raw"])
        self.assertEqual(motion_step["command"], "open_motion",
                         "同一个对话框的 .vmd 答案必须走『装进当前会话』那条命令：%s" % motion_step["raw"])
        self.assertEqual(motion_step["state_fields"]["has_motion"], "1", motion_step["raw"])
        self.assertEqual(motion_step["state_fields"]["end"], str(FIXTURE_END), motion_step["raw"])
        self.assertEqual(motion_step["log_delta"], "1", motion_step["raw"])

    def test_an_unknown_extension_is_refused_by_name_and_leaves_the_session_alone(self):
        """别的扩展名 ⇒ **点名拒绝**（不猜"大概是想导入模型"），上一条会话原样留着。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": NOT_A_MODEL})
        step = assert_named_refusal(self, proc, words=("认不出来", "只认 .pmx"), path=NOT_A_MODEL,
                                    state={"has_model": "1", "model": FIXTURE_MODEL_NAME})
        self.assertEqual(step["action"], "mmdm_action_import_pmx_vmd", step["raw"])

    def test_a_vmd_without_a_model_is_refused_by_name(self):
        """★ 票面的失败路径 + 反证 B 的落点 ★：没有模型就导入 VMD ⇒ 点名拒绝，不许静默成功。"""
        proc = run_probe("trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MOTION})
        step = assert_named_refusal(self, proc, words=("还没有模型",), path=FIXTURE_MOTION,
                                    state={"has_session": "0", "has_model": "0", "has_motion": "0"})
        self.assertEqual(step["action"], "mmdm_action_import_pmx_vmd", step["raw"])
        self.assertEqual(step["log_delta"], "1", step["raw"])

    def test_the_menu_item_and_the_probe_op_go_through_the_same_wrapper(self):
        """两条路走**同一条命令 / 同一个薄壳**：trigger: 与 open-model:（留空）都交出 DIALOG 行。"""
        proc = run_probe("open-model:", "trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 2, blob)
        self.assertEqual(dialogs[0]["kind"], "open-model", dialogs[0])
        self.assertEqual(dialogs[1]["kind"], "import-pmx-vmd", dialogs[1])
        self.assertIn("*.pmx", dialogs[0]["filter"], dialogs[0])
        self.assertNotIn("*.vmd", dialogs[0]["filter"],
                         "open-model 的过滤器不该收 *.vmd（那是导入那一项的一个对话框）：%s" % (dialogs[0],))
        # 注入队列是**唯一**一条通道：两次问路各自取走一个答案（第 1/2、第 2/2 个）
        self.assertIn("第 1/2 个答案", blob, blob)
        self.assertIn("第 2/2 个答案", blob, blob)
        for step in steps(proc):
            self.assertEqual(step["log_delta"], "1", step["raw"])


# ---------------------------------------------------------------- ② 打开 / 保存工程（走既有实现）
class ProjectCommandsTest(unittest.TestCase):
    """打开 / 保存工程：走**既有**工程文件实现（不另写一份读写）—— 两条判据 + 一条字节等价。"""

    @classmethod
    def setUpClass(cls):
        cls.project, cls.save_proc = make_project("round-trip.project.json", frame=5)

    def test_open_project_matches_the_cli_project_load_field_by_field(self):
        """判据 ①：与「--timeline-dump --project-load」在**同一个文件**上的会话状态**逐字段对账**。

        （--project-load 是同一个 exe 的无头时间轴模式；两边读的是**同一份**工程文件，所以
        "GUI 的新命令没有另写一份装载实现"这件事有一个可比的现场。）
        """
        proc = run_probe("open-project:" + self.project)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(step["log_delta"], "1", step["raw"])
        state = step["state_fields"]
        dump_rel = work("project-load.json")
        dump_proc = run_raw("--timeline-dump", dump_rel, "--project-load", self.project,
                            "--timeline-scrub", state["frame"])
        self.assertEqual(dump_proc.returncode, 0, text_of(dump_proc))
        with open(absolute(dump_rel), encoding="utf-8") as handle:
            dump = json.load(handle)
        request = dump["requests"][0]
        pairs = [
            ("start_frame", state["start"], dump["start_frame"]),
            ("live_end_frame", state["end"], dump["live_end_frame"]),
            ("end_frame（装载记录）", state["load_end"], dump["end_frame"]),
            ("model_name", state["model"], dump["model_name"]),
            ("requests[0].frame", state["frame"], request["frame"]),
            ("requests[0].frames.bone_count", state["bones"], request["frames"]["bone_count"]),
            ("undo_depth", state["undo_depth"], dump["undo_depth"]),
            ("undo_cursor", state["undo_cursor"], dump["undo_cursor"]),
            ("project.loaded", state["from_project"], "1" if dump["project"]["loaded"] else "0"),
            ("project.load_path", state["project"], dump["project"]["load_path"]),
            ("project.record_end", state["load_end"], dump["project"]["record_end"]),
            ("project.live_end", state["end"], dump["project"]["live_end"]),
        ]
        for name, mine, theirs in pairs:
            self.assertEqual(str(mine), str(theirs),
                             "GUI 的 open_project 与 --project-load 在同一份工程文件上的 %s 不一致："
                             "%r vs %r\n%s" % (name, mine, theirs, step["raw"]))
        self.assertEqual(state["frame"], "5", "工程文件里记的游标帧没有被恢复：%s" % step["raw"])
        self.assertEqual(state["has_motion"], "1", step["raw"])
        self.assertIn("mmdm.project/1", step["message"], step["raw"])

    def test_save_then_open_then_save_is_byte_identical(self):
        """判据 ②：存 → 读 → 再存**逐字节相同**（sha256 由 Python 自己算；复用票 20 的既有判据）。"""
        again = work("round-trip-again.project.json")
        proc = run_probe("open-project:" + self.project, "save-project:" + again)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        first, second = sha256_of(self.project), sha256_of(again)
        self.assertEqual(first, second,
                         "存 -> 读 -> 再存 不是逐字节相同：\n  第一份 %s\n  第二份 %s\n%s"
                         % (first, second, blob))
        step = one_step(proc, 1)
        match = SAVE_HASH.search(step["message"])
        self.assertIsNotNone(match, "保存那一步没有报出 sha256：%s" % step["raw"])
        self.assertEqual(match.group("sha"), second, "实现自报的 sha256 与盘上那份不同：%s" % step["raw"])
        self.assertEqual("5", step["state_fields"]["frame"],
                         "存盘不该动游标（它记的就是那一刻的帧）：%s" % step["raw"])

    def test_the_project_session_uploads_the_same_bytes_as_the_model_and_motion_session(self):
        """工程文件那条路 == 模型 + 动作那条路：要上传的那批字节**逐字相同**（同一个模型 / 动作 / 帧）。"""
        direct = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, "frame:5")
        self.assertEqual(direct.returncode, 0, text_of(direct))
        from_project = run_probe("open-project:" + self.project)
        self.assertEqual(from_project.returncode, 0, text_of(from_project))
        self.assertNotEqual(last_step(direct)["upload"], "-", last_step(direct)["raw"])
        self.assertEqual(last_step(direct)["upload"], last_step(from_project)["upload"],
                         "从工程文件打开的会话与模型+动作那条路的字节不同（装载实现漂了？）：\n%s\n%s"
                         % (last_step(direct)["raw"], last_step(from_project)["raw"]))

    def test_a_vmd_can_still_be_imported_onto_a_project_session(self):
        """工程文件打开之后会话是**活的**：模型引用被解析成路径 ⇒ 再导入一个 VMD 能装上去。"""
        proc = run_probe("open-project:" + self.project, "trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        opened = one_step(proc, 0)
        imported = one_step(proc, 1)
        self.assertEqual(imported["command"], "open_motion", imported["raw"])
        self.assertEqual(imported["state_fields"]["has_motion"], "1", imported["raw"])
        self.assertEqual(imported["state_fields"]["model"], FIXTURE_MODEL_NAME, imported["raw"])
        self.assertEqual(imported["state_fields"]["bones"], opened["state_fields"]["bones"],
                         imported["raw"])

    def test_a_real_miku_and_lamb_project_round_trips(self):
        """真资产（require_miku / require_lamb：**缺了红**，不 skip）：存 → 读 → 再存逐字节相同。

        206 根骨 / 活末帧 7191 的动作**内嵌**在工程文件里 —— 这条判据过不去就说明工程文件那条路
        装不下真动作（票 20 的"编辑数据逐位回到过去"在 GUI 这条命令上不成立）。
        """
        model = os.path.relpath(gt.require_miku(), ROOT).replace("\\", "/")
        motion = os.path.relpath(gt.require_lamb(), ROOT).replace("\\", "/")
        first = work("real.project.json")
        proc = run_probe("open-model:" + model, "open-motion:" + motion, "frame:10",
                         "save-project:" + first)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        saved = one_step(proc, 3)
        self.assertEqual(saved["state_fields"]["bones"], "206", saved["raw"])
        self.assertGreater(int(saved["state_fields"]["end"]), 0, saved["raw"])
        second = work("real-again.project.json")
        proc2 = run_probe("open-project:" + first, "save-project:" + second)
        blob2 = text_of(proc2)
        self.assertEqual(proc2.returncode, 0, blob2)
        opened = one_step(proc2, 0)
        self.assertEqual(opened["state_fields"]["bones"], "206", opened["raw"])
        self.assertEqual(opened["state_fields"]["end"], saved["state_fields"]["end"], opened["raw"])
        self.assertEqual(opened["state_fields"]["load_end"], saved["state_fields"]["load_end"],
                         opened["raw"])
        self.assertEqual(opened["state_fields"]["frame"], "10", opened["raw"])
        self.assertEqual(sha256_of(first), sha256_of(second),
                         "真资产的工程文件存 -> 读 -> 再存不是逐字节相同：\n%s" % blob2)


# ---------------------------------------------------------------- ③ 对话框的二分 / 注入
class DialogPathTest(unittest.TestCase):
    """两条路（真对话框 / 注入队列）走**同一个**薄壳；无头 + 没注入 ⇒ 点名拒绝（绝不弹模态框）。"""

    def test_an_empty_answer_queue_is_a_named_refusal(self):
        proc = run_probe("trigger:mmdm_action_import_pmx_vmd", env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        step = assert_named_refusal(self, proc, words=("答案队列**空了**", "不许静默当成「用户取消了」"),
                                    state={"has_session": "0"})
        self.assertEqual(step["log_delta"], "1", step["raw"])

    def test_a_headless_menu_click_without_an_injection_refuses_all_three_by_name(self):
        """没注入 + offscreen：三项**各自点名拒绝**（无头下绝不弹模态框），rc 非零。"""
        proc = run_probe("trigger:mmdm_action_import_pmx_vmd", "trigger:mmdm_action_open_project",
                         "trigger:mmdm_action_save_project")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "没注入却在无头下点菜单必须 rc 非零：\n%s" % blob)
        import_step = one_step(proc, 0)
        self.assertIn("platform=offscreen", import_step["message"], import_step["raw"])
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", import_step["message"], import_step["raw"])
        self.assertIn("绝不", import_step["message"], import_step["raw"])
        project_step = one_step(proc, 1)
        self.assertIn("打开工程", project_step["message"], project_step["raw"])
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", project_step["message"], project_step["raw"])
        save_step = one_step(proc, 2)
        self.assertIn("还没有会话", save_step["message"],
                      "保存工程在没有会话时先点名『没有会话』（比『没有对话框』更贴近事实）：%s"
                      % save_step["raw"])
        for step in steps(proc):
            self.assertEqual(step["ok"], "0", step["raw"])
            self.assertEqual(step["status"], "refused", step["raw"])
            self.assertEqual(step["log_delta"], "1", step["raw"])
        self.assertTrue(status_lines(proc)[2]["statusbar"].startswith("失败："),
                        "失败必须写进状态栏：%s" % (status_lines(proc)[2],))
        for entry in dialog_lines(proc):
            self.assertIn(entry["source"], ("offscreen", "dialog"), entry)

    def test_the_same_answer_queue_drives_the_menu_item_and_the_op(self):
        """队列唯一入口：save-project:（留空）与 trigger: 都从同一个队列按顺序取答案。"""
        target = work("queue-driven.project.json")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_save_project",
                         env={"MMDM_FILE_DIALOG_ANSWERS": target})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(absolute(target)), "队列里的答案没有被真的写出去：\n%s" % blob)
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, blob)
        self.assertEqual(dialogs[0]["kind"], "save-project", dialogs[0])
        self.assertEqual(dialogs[0]["path"], target, dialogs[0])


# ---------------------------------------------------------------- ④ 错误面（状态栏 + stderr + message）
class ErrorSurfaceTest(unittest.TestCase):
    """失败面：**状态栏**（活控件，带文件名与原因）+ stderr 一行 + 结论 message 点名。**不弹**模态消息框。"""

    def test_a_refused_file_action_is_written_into_the_status_bar_and_on_stderr(self):
        missing = TMP + "/no-such-model-anywhere.pmx"
        proc = run_probe("open-model:", env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertIn(missing, step["message"], step["raw"])
        status = status_lines(proc)[0]
        self.assertTrue(status["statusbar"].startswith("失败："),
                        "失败必须写进状态栏（活控件）：%s" % (status,))
        self.assertIn(missing, status["statusbar"], status)
        self.assertIn("不存在", status["statusbar"], status)
        self.assertIn("[FAIL] " + step["message"], proc.stderr,
                      "同一句点名必须**原样**落在 stderr 一行上：\n%s" % blob)

    def test_a_successful_command_puts_the_session_state_back_into_the_status_bar(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        status = status_lines(proc)[0]
        self.assertTrue(status["statusbar"].startswith("会话："), status)
        self.assertIn("has_model=1", status["statusbar"], status)
        self.assertEqual(status["path"], FIXTURE_MODEL,
                         "文件动作的 path= 要报出路径从哪来：%s" % (status,))


# ---------------------------------------------------------------- ⑤ 失败路径（每条一个用例）
class FailurePathsTest(unittest.TestCase):
    """不存在的 PMX / 不存在的工程文件 / 坏 JSON / 保存到不存在的目录 ⇒ 点名 + rc 非零 + 不留半成品。"""

    def test_a_non_existent_model_from_the_dialog_is_refused_by_the_wrapper(self):
        """★ 反证 A 的落点 ★：包装器（文件对话框那一层）在把路径交出去**之前**点名拒绝。"""
        missing = TMP + "/no-such-model-anywhere.pmx"
        proc = run_probe("open-model:", env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        assert_named_refusal(self, proc, words=("文件对话框", "不存在"), path=missing,
                             state={"has_session": "0"})
        # 包装器自己的记录：**它**在把路径交出去之前拒了（反证 A 摘掉检查之后这里是 queue 而不是
        # queue-rejected —— 于是"这一层点了名"这件事有一个结构化的判据，不只看那句人话）
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertEqual(dialogs[0]["source"], "queue-rejected",
                         "包装器没有在交出去之前拒绝这个路径：%s" % (dialogs[0],))
        self.assertFalse(os.path.exists(absolute(missing)), "不存在的文件不该被创建：%s" % missing)

    def test_a_non_existent_project_from_the_dialog_is_refused_by_the_wrapper(self):
        missing = TMP + "/no-such-project-anywhere.json"
        proc = run_probe("open-project:", env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        assert_named_refusal(self, proc, words=("文件对话框", "不存在"), path=missing,
                             state={"has_session": "0"})
        self.assertFalse(os.path.exists(absolute(missing)))

    def test_a_non_existent_motion_from_the_dialog_is_refused_by_the_wrapper(self):
        """不存在的 VMD（走"导入"那一项的对话框；包装器在按扩展名分支**之前**就拒绝了）。"""
        missing = TMP + "/no-such-motion-anywhere.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_import_pmx_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        assert_named_refusal(self, proc, words=("文件对话框", "不存在"), path=missing,
                             state={"has_model": "1", "has_motion": "0"})
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertEqual(dialogs[0]["source"], "queue-rejected", dialogs[0])

    def test_a_project_that_is_not_json_is_refused_by_name_and_leaves_the_session_alone(self):
        bad = work("bad.project.json", text="{ 这不是 JSON，是一份坏掉的工程文件\n")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-project:" + bad)
        step = assert_named_refusal(self, proc, words=("用不了",), path=bad,
                                    state={"has_model": "1", "model": FIXTURE_MODEL_NAME})
        self.assertEqual(step["command"], "open_project", step["raw"])

    def test_a_save_into_a_directory_that_does_not_exist_is_refused_by_the_wrapper(self):
        """★ 票面失败路径 + 反证 A 的另一侧 ★：目标目录不在 ⇒ 点名拒绝，**不留半个文件**。"""
        missing_dir = TMP + "/no-such-dir-anywhere"
        target = missing_dir + "/half.project.json"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "save-project:",
                         env={"MMDM_FILE_DIALOG_ANSWERS": target})
        assert_named_refusal(self, proc, words=("文件对话框", "目录", "不存在", "不留"), path=target,
                             state={"has_model": "1"})
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertEqual(dialogs[0]["source"], "queue-rejected",
                         "包装器没有在交出去之前拒绝这个保存目标：%s" % (dialogs[0],))
        self.assertFalse(os.path.exists(absolute(target)), "保存失败留下了半个文件：%s" % target)
        self.assertFalse(os.path.isdir(absolute(missing_dir)), "包装器不该替人建目录：%s" % missing_dir)

    def test_a_save_into_a_missing_directory_is_also_refused_when_the_path_is_explicit(self):
        """路径是**显式**给的（不经对话框）时由命令那一层兜底：同样点名、同样不留半成品。

        （这条是如实登记：包装器那一层的检查是"更早、更贴切地点名"；命令这层的兜底不能让坏路径
        写盘成功 —— 两层都判，于是"摘下包装器检查"不会静默变成坏数据。）
        """
        missing_dir = TMP + "/also-no-such-dir"
        target = missing_dir + "/half.project.json"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "save-project:" + target)
        assert_named_refusal(self, proc, path=target, state={"has_model": "1"})
        self.assertFalse(os.path.exists(absolute(target)))
        self.assertFalse(os.path.isdir(absolute(missing_dir)))

    def test_saving_without_a_session_is_refused_by_name(self):
        target = work("no-session.project.json")
        proc = run_probe("save-project:" + target)
        assert_named_refusal(self, proc, words=("还没有会话",), state={"has_session": "0"})
        self.assertFalse(os.path.exists(absolute(target)), "没有会话却写出了一个文件：%s" % target)

    def test_an_open_of_a_directory_is_refused_by_name(self):
        proc = run_probe("open-project:", env={"MMDM_FILE_DIALOG_ANSWERS": "assets/fixtures"})
        assert_named_refusal(self, proc, words=("不是普通文件", "目录"), path="assets/fixtures",
                             state={"has_session": "0"})


# ---------------------------------------------------------------- ⑥ 契约不动 / 上限
class ContractTest(unittest.TestCase):
    """票 13/01 的契约一个字都不动；本票的**上限**（票 05 / 03 不许顺手实现）也钉在这里。"""

    def test_the_action_ledger_only_changed_the_three_ticket_numbers(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = action_lines(proc)
        expected = set(ACTIONS)
        self.assertEqual(expected - set(found), set(),
                         "窗口里少了这些动作：%s\n%s" % (sorted(expected - set(found)), blob))
        self.assertEqual(set(found) - expected, set(),
                         "窗口里多出这些动作：%s\n%s" % (sorted(set(found) - expected), blob))
        for name, fields in found.items():
            menu, command, ticket = ACTIONS[name]
            self.assertEqual(fields["menu"], menu, "%s 挂错菜单：%s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s 接错命令：%s" % (name, fields))
            self.assertEqual(int(fields["ticket"]), ticket, "%s 的票号台账不对：%s" % (name, fields))
            self.assertNotIn("（票", fields["label"], "%s 的显示文本里有化石后缀：%s" % (name, fields))
        # ★ 票 05 ★：14 项（全都实现）——票 02 交出来时是 12 项（那时 03/05 还没做），票 03 之后 13 项。
        # ★ 票 10 ★：16 项（票 10 **新加**了「对齐会话相机」那一项；旧 15 项一项都没动）。
        # ★ 票 09 ★：15 项（票 09 **新加**了「物理预览」那一项；旧 14 项一项都没动）。
        self.assertEqual(len([n for n, s in ACTIONS.items() if s[2] == 0]), 16,
                         "票 10 之后 16 项应当全都是 ticket=0（旧 15 项 + 新的对齐会话相机）")

    def test_the_ticket_05_action_is_now_real_and_has_its_own_judgement(self):
        """★ 票 05 ★：原来这里钉的是"票 05 还要点名拒绝"（那是票 03 留下的**上限**：不是本票的活，
        谁顺手做了谁红）。现在票 05 到了 —— 这一条翻过来：**不许**再点名拒绝，台账里也不许再有
        ticket != 0（有人把它退回去 ⇒ 当场红）。它自己的判据在 tests/test_63_export_baked_vmd.py。"""
        self.assertEqual(STILL_NOT_IMPLEMENTED, {},
                         "票 05 之后不该还有「这一票还没做」的项")
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        fields = action_lines(proc)["mmdm_action_export_baked_vmd"]
        self.assertEqual(int(fields["ticket"]), 0, fields)
        self.assertNotIn("（票", fields["label"], fields)

    def test_the_smoke_test_contract_is_untouched(self):
        proc = run_raw("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)

    def test_the_new_ops_are_named_in_the_help_and_the_grammar(self):
        proc = run_raw("--window-probe", "--window-op", "bogus-op:text")
        blob = text_of(proc)
        # 未知 op 的报错里要给出**完整**语法（否则新 op "没被登记"这件事看不见）
        self.assertIn("open-project:<path>", blob, blob)
        self.assertIn("save-project:<path>", blob, blob)
        self.assertIn("trigger:<动作稳定名>", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
