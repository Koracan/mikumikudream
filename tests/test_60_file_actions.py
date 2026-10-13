#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
import window_batch  # noqa: E402 —— 那批字节的两格（身份 / 内容摘要）只有一份解析实现
from test_59_window_wiring import (  # noqa: E402
    assert_one_accounting_line, run_probe, run_raw, text_of, steps, one_step,
)
import ground_truth as gt  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_BONES = 4
FIXTURE_END = 40
NOT_A_MODEL = "docs/build/qt-gui.md"

TMP = tmp_root.tmp_dir("t60-file-actions")

ACTIONS = {
    "mmdm_action_new_project": ("mmdm_menu_file", "new_project", 0),
    "mmdm_action_import_pmx": ("mmdm_menu_file", "open_model", 0),
    "mmdm_action_import_vmd": ("mmdm_menu_file", "open_motion", 0),
    "mmdm_action_open_project": ("mmdm_menu_file", "open_project", 0),
    "mmdm_action_save_project": ("mmdm_menu_file", "save_project", 0),
    "mmdm_action_export_baked_vmd": ("mmdm_menu_file", "export_baked_vmd", 0),
    "mmdm_action_quit": ("mmdm_menu_file", "quit", 0),
    "mmdm_action_undo": ("mmdm_menu_edit", "undo", 0),
    "mmdm_action_redo": ("mmdm_menu_edit", "redo", 0),
    "mmdm_action_keypose": ("mmdm_menu_edit", "keypose", 0),
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_viewport", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_timeline", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panels", 0),
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "align_camera", 0),
    #   票 02 加的两条预览格子动作 + 票 05 加的重置物理（票 02 漏更了这一份账，票 05 顺手改齐）。
    "mmdm_action_view_preview_export": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_preview_real_time": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_reset_physics": ("mmdm_menu_view", "reset_physics", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}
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


def work(name, text=None):
    os.makedirs(TMP, exist_ok=True)
    absolute_path = os.path.join(TMP, name)
    if os.path.isfile(absolute_path):
        os.remove(absolute_path)
    if text is not None:
        with open(absolute_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return TMP + "/" + name


def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(relative):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(absolute(relative))


def dialog_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = DIALOG_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["path"] = fields["path"].strip("'")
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


def batch_digest(proc, index):
    """那一条 op 的**内容摘要**（探针自己点名算出来的那 64 位），按 op 序号取。


    为什么不是 [STEP] 行的 upload=（或同一行上的 viewport=）：那几格是这一批字节的**身份**
    （帧号 / 起始帧 / 预览态 / 会话侧序号 / 编辑版本号 / 条数）—— 两个只增的序号在里面，每个会话还不一样，
    拿它判"字节是不是同一批"会恒真或恒假。读不到那一格就是一个失败：缺格不许读成"通过"。
    """
    row = window_batch.parse_batches(text_of(proc)).get(index) or {}
    value = row.get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def assert_named_refusal(test, proc, words=(), path=None, state=None):
    blob = text_of(proc)
    step = last_step(proc)
    test.assertEqual(step["ok"], "0", "a failed action must report ok=0 (no silent success): %s" % step["raw"])
    test.assertEqual(step["status"], "refused", "a failed action must be refused by name: %s" % step["raw"])
    test.assertNotEqual(proc.returncode, 0, "it was refused by name, yet rc=0 (a failure must not look green):\n%s" % blob)
    for word in words:
        test.assertIn(word, step["message"],
                      "the refusal text does not contain %r (it has to name the file + the reason + what to do): %s" % (word, step["raw"]))
    if path is not None:
        test.assertIn(path, step["message"], "the refusal text does not contain that path %r: %s" % (path, step["raw"]))
    if state is not None:
        for key, value in state.items():
            test.assertEqual(step["state_fields"][key], value,
                             "%s=%s (expected %s) -- the failed action changed something it must not change: %s"
                             % (key, step["state_fields"][key], value, step["raw"]))
    return step


def make_project(name, frame=5):
    path = work(name)
    proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                     "frame:%d" % frame, "save-project:" + path)
    if proc.returncode != 0:
        raise AssertionError("cannot write the project file (%s):\n%s" % (path, text_of(proc)))
    return path, proc


class ImportTest(unittest.TestCase):
    """导入是**两项**（PMX 一项、VMD 一项）：每一项的落点就是那条算子 —— 按扩展名分流没有了，
    所以**点的是哪一项**决定跑哪条算子，对话框返回的那个路径决定不了。"""

    def test_the_pmx_entry_opens_a_new_session_with_the_model(self):
        proc = run_probe("trigger:mmdm_action_import_pmx",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(step["action"], "mmdm_action_import_pmx", step["raw"])
        self.assertEqual(step["command"], "open_model", step["raw"])
        assert_one_accounting_line(self, step, account=1,
                                   why="importing a PMX opens a session, so this entry **is** a session action: %s" % step["raw"])
        state = step["state_fields"]
        self.assertEqual(state["has_model"], "1", step["raw"])
        self.assertEqual(state["has_motion"], "0", step["raw"])
        self.assertEqual(state["model"], FIXTURE_MODEL_NAME, step["raw"])
        self.assertEqual(state["bones"], str(FIXTURE_BONES), step["raw"])
        self.assertIn(FIXTURE_MODEL, step["message"], step["raw"])

    def test_each_entry_asks_for_one_file_and_the_entry_decides_what_runs(self):
        """两项各点一次：两个对话框各只要**一种**扩展名；而"跑的是哪条算子"由点的那一项决定 ——
        同一串答案换个扩展名也换不掉它（这正是"取消按扩展名分流"那条要求）。"""
        proc = run_probe("trigger:mmdm_action_import_pmx", "trigger:mmdm_action_import_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 2, "two triggers must open **two** dialogs (one each):\n%s" % blob)
        self.assertEqual([entry["kind"] for entry in dialogs], ["open-model", "open-motion"], dialogs)
        self.assertEqual([entry["source"] for entry in dialogs], ["queue", "queue"], dialogs)
        self.assertEqual([entry["path"] for entry in dialogs], [FIXTURE_MODEL, FIXTURE_MOTION], dialogs)
        #   每一项只要**一种**文件：PMX 那一项的过滤器里没有 *.vmd，VMD 那一项里没有 *.pmx。
        self.assertIn("*.pmx", dialogs[0]["filter"], dialogs[0])
        self.assertNotIn("*.vmd", dialogs[0]["filter"], dialogs[0])
        self.assertIn("*.vmd", dialogs[1]["filter"], dialogs[1])
        self.assertNotIn("*.pmx", dialogs[1]["filter"], dialogs[1])
        model_step = one_step(proc, 0)
        motion_step = one_step(proc, 1)
        self.assertEqual(model_step["command"], "open_model", model_step["raw"])
        self.assertEqual(model_step["state_fields"]["has_model"], "1", model_step["raw"])
        self.assertEqual(model_step["state_fields"]["has_motion"], "0", model_step["raw"])
        self.assertEqual(motion_step["command"], "open_motion", motion_step["raw"])
        self.assertEqual(motion_step["state_fields"]["has_motion"], "1", motion_step["raw"])
        self.assertEqual(motion_step["state_fields"]["end"], str(FIXTURE_END), motion_step["raw"])
        assert_one_accounting_line(self, motion_step, account=1, why=motion_step["raw"])

    def test_a_vmd_fed_to_the_pmx_entry_does_not_load_a_motion(self):
        """反证那一半：把一份 .vmd 喂给"导入 PMX 模型"那一项，跑的**不是** open_motion ——
        它由模型那条装载实现具名拒绝，会话一个字节都不动（按扩展名分流回来就会红：那时它会装上动作）。"""
        proc = run_probe("trigger:mmdm_action_import_pmx",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MOTION})
        step = assert_named_refusal(self, proc, words=("not a PMX",), path=FIXTURE_MOTION,
                                    state={"has_session": "0", "has_model": "0", "has_motion": "0"})
        self.assertEqual(step["action"], "mmdm_action_import_pmx", step["raw"])
        self.assertEqual(step["command"], "open_model", step["raw"])
        assert_one_accounting_line(self, step, account=0,
                                   why="a refused import did nothing to the session: %s" % step["raw"])

    def test_a_pmx_fed_to_the_vmd_entry_does_not_open_a_model(self):
        """另一半：把一份 .pmx 喂给"导入 VMD 动作"那一项，跑的**不是** open_model ——
        没有会话时它按缺模型具名拒绝（那一条路一眼就能与"装上模型"分开）。"""
        proc = run_probe("trigger:mmdm_action_import_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL})
        step = assert_named_refusal(self, proc, words=("no model yet",), path=FIXTURE_MODEL,
                                    state={"has_session": "0", "has_model": "0", "has_motion": "0"})
        self.assertEqual(step["action"], "mmdm_action_import_vmd", step["raw"])
        self.assertEqual(step["command"], "open_motion", step["raw"])

    def test_a_non_pmx_fed_to_the_pmx_entry_is_refused_by_name_and_leaves_the_session_alone(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_import_pmx",
                         env={"MMDM_FILE_DIALOG_ANSWERS": NOT_A_MODEL})
        step = assert_named_refusal(self, proc, words=("not a PMX",), path=NOT_A_MODEL,
                                    state={"has_model": "1", "model": FIXTURE_MODEL_NAME})
        self.assertEqual(step["action"], "mmdm_action_import_pmx", step["raw"])

    def test_a_vmd_without_a_model_is_refused_by_name(self):
        proc = run_probe("trigger:mmdm_action_import_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MOTION})
        step = assert_named_refusal(self, proc, words=("no model yet",), path=FIXTURE_MOTION,
                                    state={"has_session": "0", "has_model": "0", "has_motion": "0"})
        self.assertEqual(step["action"], "mmdm_action_import_vmd", step["raw"])
        assert_one_accounting_line(self, step, account=0, why=step["raw"])

    def test_the_menu_item_and_the_probe_op_go_through_the_same_wrapper(self):
        proc = run_probe("open-model:", "open-motion:", "trigger:mmdm_action_import_pmx",
                         "trigger:mmdm_action_import_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION
                              + ";" + FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        dialogs = dialog_lines(proc)
        self.assertEqual([entry["kind"] for entry in dialogs],
                         ["open-model", "open-motion", "open-model", "open-motion"], dialogs)
        self.assertIn("answer 1/4 of", blob, blob)
        self.assertIn("answer 4/4 of", blob, blob)
        for step in steps(proc):
            assert_one_accounting_line(self, step, account=1, why=step["raw"])


class ProjectCommandsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project, cls.save_proc = make_project("round-trip.project.json", frame=5)

    def test_open_project_matches_the_cli_project_load_field_by_field(self):
        proc = run_probe("open-project:" + self.project)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        assert_one_accounting_line(self, step, account=1, why=step["raw"])
        state = step["state_fields"]
        dump_rel = work("project-load.json")
        dump_proc = run_raw("timeline_dump", "--output", dump_rel, "--project-load", self.project,
                            "--scrub", state["frame"])
        self.assertEqual(dump_proc.returncode, 0, text_of(dump_proc))
        with open(absolute(dump_rel), encoding="utf-8") as handle:
            dump = json.load(handle)
        request = dump["requests"][0]
        pairs = [
            ("start_frame", state["start"], dump["start_frame"]),
            ("live_end_frame", state["end"], dump["live_end_frame"]),
            ("end_frame (load record)", state["load_end"], dump["end_frame"]),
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
                             "the %s of the GUI open_project and of --project-load on the same project file disagree:"
                             "%r vs %r\n%s" % (name, mine, theirs, step["raw"]))
        self.assertEqual(state["frame"], "5", "the cursor frame recorded in the project file was not restored: %s" % step["raw"])
        self.assertEqual(state["has_motion"], "1", step["raw"])
        self.assertIn("mmdm.project/1", step["message"], step["raw"])

    def test_save_then_open_then_save_is_byte_identical(self):
        again = work("round-trip-again.project.json")
        proc = run_probe("open-project:" + self.project, "save-project:" + again)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        first, second = sha256_of(self.project), sha256_of(again)
        self.assertEqual(first, second,
                         "save -> load -> save is not byte-for-byte identical:\n  first %s\n  second %s\n%s"
                         % (first, second, blob))
        step = one_step(proc, 1)
        match = SAVE_HASH.search(step["message"])
        self.assertIsNotNone(match, "the save step did not report a sha256: %s" % step["raw"])
        self.assertEqual(match.group("sha"), second, "the sha256 the implementation reports differs from the one on disk: %s" % step["raw"])
        self.assertEqual("5", step["state_fields"]["frame"],
                         "writing to disk must not move the cursor (it records the frame of that very moment): %s" % step["raw"])

    def test_the_project_session_uploads_the_same_bytes_as_the_model_and_motion_session(self):
        direct = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, "frame:5")
        self.assertEqual(direct.returncode, 0, text_of(direct))
        from_project = run_probe("open-project:" + self.project)
        self.assertEqual(from_project.returncode, 0, text_of(from_project))
        #   两个**会话**（一条是 model+motion，一条是从工程文件读回来的）交出去的字节是不是同一批：
        #   读探针自己点名算出来的那 64 位。身份那一格只判形状 —— 它回答"是不是刚交过来的那一批"。
        for proc in (direct, from_project):
            step = last_step(proc)
            self.assertRegex(step["upload"], window_batch.IDENTITY_RE,
                             "the batch cell is not an identity: %s" % step["raw"])
        self.assertEqual(batch_digest(direct, int(last_step(direct)["index"])),
                         batch_digest(from_project, int(last_step(from_project)["index"])),
                         "the session opened from the project file has different bytes from the model+motion"
                         " path (did the loading implementation drift?):\n%s\n%s"
                         % (last_step(direct)["raw"], last_step(from_project)["raw"]))

    def test_a_vmd_can_still_be_imported_onto_a_project_session(self):
        proc = run_probe("open-project:" + self.project, "trigger:mmdm_action_import_vmd",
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
                         "save -> load -> save of a real-asset project file is not byte-for-byte identical:\n%s" % blob2)


class DialogPathTest(unittest.TestCase):
    def test_an_empty_answer_queue_is_a_named_refusal(self):
        proc = run_probe("trigger:mmdm_action_import_pmx", env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        step = assert_named_refusal(self, proc, words=("is EMPTY", "silently taken for the user cancelling"),
                                    state={"has_session": "0"})
        assert_one_accounting_line(self, step, account=1, why=step["raw"])

    def test_a_headless_menu_click_without_an_injection_refuses_all_three_by_name(self):
        proc = run_probe("trigger:mmdm_action_import_pmx", "trigger:mmdm_action_open_project",
                         "trigger:mmdm_action_save_project")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "clicking a menu headless without an injection must give a non-zero rc:\n%s" % blob)
        import_step = one_step(proc, 0)
        self.assertIn("platform=offscreen", import_step["message"], import_step["raw"])
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", import_step["message"], import_step["raw"])
        self.assertIn("NEVER", import_step["message"], import_step["raw"])
        project_step = one_step(proc, 1)
        self.assertIn("Open Project", project_step["message"], project_step["raw"])
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", project_step["message"], project_step["raw"])
        save_step = one_step(proc, 2)
        #   保存工程是一条**内置脚本**入口（它要串几步）：没有会话时那条算子按具名拒绝结束，
        #   而且**没有**去问对话框 —— 那两个事实在这里各判一次（"no session yet" 换成那句
        #   全仓唯一一份的"缺会话"拒绝：同一个不变量在四个前端是同一句话）。
        self.assertIn("no session", save_step["message"], save_step["raw"])
        self.assertIn("save_project", save_step["message"], save_step["raw"])
        self.assertNotIn("file dialog", save_step["message"],
                         "saving with no session must not ask for a path first: %s" % save_step["raw"])
        for step in steps(proc):
            self.assertEqual(step["ok"], "0", step["raw"])
            self.assertEqual(step["status"], "refused", step["raw"])
            #   三个都是具名拒绝（什么都没做）⇒ 会话账一行都不长，那一行账在前端记录里。
            assert_one_accounting_line(self, step, account=0, why=step["raw"])
        self.assertTrue(status_lines(proc)[2]["statusbar"].startswith("failed:"),
                        "the failure must be written into the status bar: %s" % (status_lines(proc)[2],))
        for entry in dialog_lines(proc):
            self.assertIn(entry["source"], ("offscreen", "dialog"), entry)

    def test_the_same_answer_queue_drives_the_built_in_script_and_the_op(self):
        """同一条注入队列驱动**菜单那一项**与**旁路 op**：两样读数都要对得上。

        ① 那一行 [DIALOG] 读数（哪一个对话框、路径从哪来、过滤器是什么）：保存工程那条内置脚本
           要一个路径那一步走的就是**界面层那条能力**（脚本里的 `mmdm_gui.ask_path('save-project')`），
           它取答复的地方与窗口自己点菜单时是**同一条队列** —— 所以那一行读数留在脚本自己的输出里。
        ② 产物：两个入口各写一份，字节逐位相同 + 脚本报的 sha256 与盘上的一致。"""
        target = work("queue-driven.project.json")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_save_project",
                         env={"MMDM_FILE_DIALOG_ANSWERS": target})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(absolute(target)), "the answer from the queue was not really written out:\n%s" % blob)
        step = one_step(proc, 1)
        self.assertEqual(step["state_fields"]["project"], target,
                         "the session did not take the path the queue handed over: %s" % step["raw"])
        match = SAVE_HASH.search(step["message"])
        self.assertIsNotNone(match, "the save step did not report the product's sha256: %s" % step["raw"])
        self.assertEqual(match.group("sha"), sha256_of(target),
                         "the sha256 the script reported differs from the one on disk: %s" % step["raw"])
        #   ① 那一行 [DIALOG] 读数：脚本要路径那一步走的是界面层那条能力，它自己把这一行报出来
        #   （路径来自注入队列、要的是 save-project 那一种）——"脚本问的东西与窗口问的东西是同一件"
        #   在这里读得到，不用去猜。
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1,
                         "the script's 'ask for a path' step left no [DIALOG] reading (that step has to go"
                         " through the interface layer, which is the one that reports it):\n%s" % blob)
        self.assertEqual(dialogs[0]["kind"], "save-project", dialogs[0])
        self.assertEqual(dialogs[0]["source"], "queue",
                         "the path the script took did not come out of the injected queue: %s" % dialogs[0])
        self.assertEqual(dialogs[0]["path"], target, dialogs[0])
        #   ② 旁路 op 用同一个答案写同一个产物：两条入口的产物逐字节相同。
        direct = work("queue-driven-direct.project.json")
        proc2 = run_probe("open-model:" + FIXTURE_MODEL, "save-project:" + direct)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(sha256_of(target), sha256_of(direct),
                         "the product the menu item wrote and the one the op wrote are not byte-for-byte"
                         " the same:\n%s\n%s" % (blob, text_of(proc2)))


class ErrorSurfaceTest(unittest.TestCase):
    def test_a_refused_file_action_is_written_into_the_status_bar_and_on_stderr(self):
        missing = TMP + "/no-such-model-anywhere.pmx"
        proc = run_probe("open-model:", env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertIn(missing, step["message"], step["raw"])
        status = status_lines(proc)[0]
        self.assertTrue(status["statusbar"].startswith("failed:"),
                        "the failure must be written into the status bar (the live widget): %s" % (status,))
        self.assertIn(missing, status["statusbar"], status)
        self.assertIn("does not exist", status["statusbar"], status)
        self.assertIn("[FAIL] " + step["message"], proc.stderr,
                      "the very same refusal must land **verbatim** on one stderr line:\n%s" % blob)

    def test_a_successful_command_puts_the_session_state_back_into_the_status_bar(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        status = status_lines(proc)[0]
        self.assertTrue(status["statusbar"].startswith("session:"), status)
        self.assertIn("has_model=1", status["statusbar"], status)
        self.assertEqual(status["path"], FIXTURE_MODEL,
                         "the path= of a file action has to say where the path came from: %s" % (status,))


class FailurePathsTest(unittest.TestCase):
    def test_a_non_existent_model_from_the_dialog_is_refused_by_the_wrapper(self):
        missing = TMP + "/no-such-model-anywhere.pmx"
        proc = run_probe("open-model:", env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        assert_named_refusal(self, proc, words=("file dialog", "does not exist"), path=missing,
                             state={"has_session": "0"})
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertEqual(dialogs[0]["source"], "queue-rejected",
                         "the wrapper did not refuse that path before handing it over: %s" % (dialogs[0],))
        self.assertFalse(os.path.exists(absolute(missing)), "a file that does not exist must not be created: %s" % missing)

    def test_a_non_existent_project_from_the_dialog_is_refused_by_the_wrapper(self):
        missing = TMP + "/no-such-project-anywhere.json"
        proc = run_probe("open-project:", env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        assert_named_refusal(self, proc, words=("file dialog", "does not exist"), path=missing,
                             state={"has_session": "0"})
        self.assertFalse(os.path.exists(absolute(missing)))

    def test_a_non_existent_motion_from_the_dialog_is_refused_by_the_wrapper(self):
        missing = TMP + "/no-such-motion-anywhere.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_import_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": missing})
        assert_named_refusal(self, proc, words=("file dialog", "does not exist"), path=missing,
                             state={"has_model": "1", "has_motion": "0"})
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertEqual(dialogs[0]["source"], "queue-rejected", dialogs[0])

    def test_a_project_that_is_not_json_is_refused_by_name_and_leaves_the_session_alone(self):
        bad = work("bad.project.json", text="{ 这不是 JSON，是一份坏掉的工程文件\n")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-project:" + bad)
        step = assert_named_refusal(self, proc, words=("cannot be used",), path=bad,
                                    state={"has_model": "1", "model": FIXTURE_MODEL_NAME})
        self.assertEqual(step["command"], "open_project", step["raw"])

    def test_a_save_into_a_directory_that_does_not_exist_is_refused_by_the_wrapper(self):
        missing_dir = TMP + "/no-such-dir-anywhere"
        target = missing_dir + "/half.project.json"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "save-project:",
                         env={"MMDM_FILE_DIALOG_ANSWERS": target})
        assert_named_refusal(self, proc, words=("file dialog", "DIRECTORY", "does not exist", "NO half file"), path=target,
                             state={"has_model": "1"})
        dialogs = dialog_lines(proc)
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertEqual(dialogs[0]["source"], "queue-rejected",
                         "the wrapper did not refuse that save target before handing it over: %s" % (dialogs[0],))
        self.assertFalse(os.path.exists(absolute(target)), "the failed save left a half file behind: %s" % target)
        self.assertFalse(os.path.isdir(absolute(missing_dir)), "the wrapper must not create directories on the user's behalf: %s" % missing_dir)

    def test_a_save_into_a_missing_directory_is_also_refused_when_the_path_is_explicit(self):
        missing_dir = TMP + "/also-no-such-dir"
        target = missing_dir + "/half.project.json"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "save-project:" + target)
        assert_named_refusal(self, proc, path=target, state={"has_model": "1"})
        self.assertFalse(os.path.exists(absolute(target)))
        self.assertFalse(os.path.isdir(absolute(missing_dir)))

    def test_saving_without_a_session_is_refused_by_name(self):
        target = work("no-session.project.json")
        proc = run_probe("save-project:" + target)
        assert_named_refusal(self, proc, words=("no session yet",), state={"has_session": "0"})
        self.assertFalse(os.path.exists(absolute(target)), "it wrote out a file although there is no session: %s" % target)

    def test_an_open_of_a_directory_is_refused_by_name(self):
        proc = run_probe("open-project:", env={"MMDM_FILE_DIALOG_ANSWERS": "assets/fixtures"})
        assert_named_refusal(self, proc, words=("is not a regular file", "directory"), path="assets/fixtures",
                             state={"has_session": "0"})


class ContractTest(unittest.TestCase):
    def test_the_action_ledger_only_changed_the_three_ticket_numbers(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = action_lines(proc)
        expected = set(ACTIONS)
        self.assertEqual(expected - set(found), set(),
                         "these actions are missing from the window: %s\n%s" % (sorted(expected - set(found)), blob))
        self.assertEqual(set(found) - expected, set(),
                         "the window has these extra actions: %s\n%s" % (sorted(set(found) - expected), blob))
        for name, fields in found.items():
            menu, command, ticket = ACTIONS[name]
            self.assertEqual(fields["menu"], menu, "%s is wired to the wrong menu: %s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s is wired to the wrong command: %s" % (name, fields))
            self.assertEqual(int(fields["ticket"]), ticket, "the ticket ledger of %s is wrong: %s" % (name, fields))
            self.assertNotIn("（票", fields["label"], "the display text of %s still carries a fossilised suffix: %s" % (name, fields))
        #   20 = the 19 that were ticket=0 before ticket 06 + the one the split added ("导入"从一项变成
        #   两项：导入 PMX 模型 / 导入 VMD 动作）。The list is the same shape as the other five ledgers
        #   (test_59/61/62/64/66/82).
        self.assertEqual(len([n for n, s in ACTIONS.items() if s[2] == 0]), 20,
                         "every entry of the action ledger must be ticket=0 by now (the old 16 plus "
                         "align-session-camera, the two preview cells, reset physics and the two import entries)")

    def test_the_ticket_05_action_is_now_real_and_has_its_own_judgement(self):
        self.assertEqual(STILL_NOT_IMPLEMENTED, {},
                         "after ticket 05 there must be no entry left saying this ticket is not done yet")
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
        self.assertIn("key widgets=15/15", blob)
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menus are there by objectName (the interface wording goes through the language"
                          " catalogue, the criterion does not judge phrasing): %s" % blob)

    def test_the_new_ops_are_named_in_the_help_and_the_grammar(self):
        proc = run_raw("window_probe", "--op", "bogus-op:text")
        blob = text_of(proc)
        self.assertIn("open-project:<path>", blob, blob)
        self.assertIn("save-project:<path>", blob, blob)
        self.assertIn("trigger:<action stable name>", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
