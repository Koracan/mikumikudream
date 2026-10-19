#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, launch_key, produces_product, SAME_COMMAND  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_BONES = 4
FIXTURE_END = 40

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
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "move_camera", 0),
    "mmdm_action_view_preview_export": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_preview_real_time": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_reset_physics": ("mmdm_menu_view", "reset_physics", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}
NOT_IMPLEMENTED = [name for name, spec in ACTIONS.items() if spec[2] != 0]

ACCOUNT_LINE_BY_OP = (
    ("open-model:", 1), ("open-motion:", 1), ("open-project:", 1), ("save-project:", 1),
    ("export-baked-vmd:", 1), ("dump-bones:", 1),
    ("frame:", 1), ("select:", 1), ("pick:", 1), ("outline:", 1), ("pose:", 1), ("keypose:", 1),
    ("drag:", 1), ("grab:", 1), ("undo", 1), ("redo", 1),
    ("assemble", 0), ("ledger", 0),
    ("orbit:", 0), ("pan:", 0), ("zoom:", 0), ("align-camera", 0), ("pixel-of:", 0),
    ("view-mouse:", 0),
    ("play:", 0),
)


def account_line_of(op, ok=True):
    if not ok:
        return 0
    if op.startswith("trigger:"):
        return ACCOUNT_LINE[op.split(":", 1)[1]][0]
    for prefix, value in ACCOUNT_LINE_BY_OP:
        if op.startswith(prefix):
            return value
    raise AssertionError("this op is not in the account/record table of this module: %r" % op)


def assert_one_accounting_line(case, step, *, account, why=""):
    what = step["op"]
    case.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                     "op %s wrote %s session-account line(s) and %s front-end-record line(s) (expected exactly"
                     " ONE accounting line altogether) - is this one not wired to the session? %s"
                     % (what, step["account_delta"], step["record_delta"], why))
    wanted = account if step["ok"] == "1" else 0
    case.assertEqual(step["account_delta"], str(wanted),
                     "op %s wrote %s session-account line(s) (expected %s%s) - %s"
                     % (what, step["account_delta"], wanted,
                        "" if step["ok"] == "1" else ": this run was refused, and a refusal did nothing",
                        why or "the account is what the session records about itself"))

ACCOUNT_LINE = {
    "mmdm_action_new_project": (1, "把会话清回空"),
    "mmdm_action_import_pmx": (1, "装上模型（新会话）"),
    "mmdm_action_import_vmd": (1, "把动作装进当前会话"),
    "mmdm_action_open_project": (1, "用一个工程文件开一个会话"),
    "mmdm_action_save_project": (1, "把会话写进工程文件（会话从此有一个工程路径）"),
    "mmdm_action_export_baked_vmd": (1, "把会话的动作烘出来"),
    "mmdm_action_undo": (1, "走撤销栈"),
    "mmdm_action_redo": (1, "走重做栈"),
    "mmdm_action_keypose": (1, "往会话的动作里打一个键"),
    "mmdm_action_view_physics": (1, "切的是**会话的** profile"),
    "mmdm_action_view_preview_export": (1, "会话在看哪一份预览（会话状态的一格）"),
    "mmdm_action_view_preview_real_time": (1, "会话在看哪一份预览（会话状态的一格）"),
    "mmdm_action_view_reset_physics": (1, "实时预览下重新播种会话的世界（导出预览下它具名拒绝 ⇒ 那一格是 0）"),
    "mmdm_action_quit": (0, "退出是窗口的事"),
    "mmdm_action_view_viewport": (0, "面板开关（toggle_panel）：改的是看的方式，不是编辑数据"),
    "mmdm_action_view_timeline": (0, "面板开关（toggle_panel）：改的是看的方式，不是编辑数据"),
    "mmdm_action_view_panels": (0, "面板开关（toggle_panel）：改的是看的方式，不是编辑数据"),
    "mmdm_action_view_align_camera": (0, "视角（move_camera 的 align 手势）：会话状态那一份里没有相机这一格"),
    "mmdm_action_help_usage": (0, "帮助是窗口的事"),
    "mmdm_action_help_about": (0, "帮助是窗口的事"),
}

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS")

TMP = tmp_root.tmp_dir("t59-window-wiring")

SHA256 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+/vertices:\d+/indices:\d+$")
HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
PANEL_LINE = re.compile(r"^\[PANEL\] window properties objectName=(?P<name>\S+) found=(?P<found>[01]) "
                        r"text=(?P<text>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")
VIEWPORT = re.compile(
    r"^\[VIEWPORT\] window op (?P<index>\d+) .*?conclusion_frame=(?P<conclusion_frame>-?\d+) "
    r"conclusion_upload=(?P<conclusion_upload>\S+) conclusion_batch_sha256=(?P<conclusion_batch_sha256>\S+) ")
ACTION_COUNT = re.compile(r"^\[OK\] gui window probe: actions=(?P<actions>\d+) ops=(?P<ops>\d+) "
                          r"account_lines=(?P<account_lines>\d+) record_lines=(?P<record_lines>\d+)",
                          re.MULTILINE)


def run_probe(*ops, **kwargs):
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe got unexpected keyword arguments: %r" % (kwargs,))
    argv = ["window_probe"]
    if profile is not None:
        argv += ["--profile", profile]
    for op in ops:
        argv += ["--op", op]
    return run_raw(*argv, env=extra)


def run_raw(*argv, **kwargs):
    """只读命令逐字相同才只起一次窗口（第二次冷启约 0.1-1.2 秒买不到新信息）；落产物 / 截图 / 写工程的不进这本账"""
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_raw got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([os.path.join(ROOT, "build", "mmdm.exe"), *argv], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def steps(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = STEP.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["state_fields"] = parse_state(fields["state"])
            out.append(fields)
    return out


def parse_state(text):
    return {m.group("key"): m.group("value").strip("'") for m in STATE_FIELD.finditer(text)}


def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def panel_text(proc):
    for line in proc.stdout.splitlines():
        match = PANEL_LINE.match(line.strip())
        if match:
            return match.groupdict()
    return None


def batch_digests(proc, index):
    """这一批字节的内容摘要：身份那几格含只增不减的序号，判不了字节变没变"""
    for line in proc.stdout.splitlines():
        match = VIEWPORT.match(line.strip())
        if match and int(match.group("index")) == index:
            return match.group("conclusion_batch_sha256")
    raise AssertionError("the probe printed no [VIEWPORT] line for op #%d:\n%s" % (index, text_of(proc)))


def one_step(proc, index):
    for step in steps(proc):
        if int(step["index"]) == index:
            return step
    raise AssertionError("the probe printed no [STEP] line for op #%d:\n%s" % (index, text_of(proc)))


def repo_relative(path):
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


class ActionListContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_new_project")
        cls.blob = text_of(cls.proc)

    def test_probe_is_green_on_a_single_trigger(self):
        self.assertEqual(self.proc.returncode, 0, "a single trigger must be green (rc=0):\n%s" % self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_action_set_is_the_same_on_both_sides(self):
        found = set(action_lines(self.proc))
        expected = set(ACTIONS)
        self.assertEqual(expected - found, set(),
                         "these actions **do not exist** in the window (the action list and the window have drifted): %s\n%s"
                         % (sorted(expected - found), self.blob))
        self.assertEqual(found - expected, set(),
                         "the window has these extra actions (the list in this file has to keep up, and every extra one needs a written reason): %s\n%s"
                         % (sorted(found - expected), self.blob))

    def test_every_action_has_the_menu_command_and_ticket_from_the_list(self):
        for name, fields in action_lines(self.proc).items():
            menu, command, ticket = ACTIONS[name]
            self.assertEqual(fields["objectName"], name,
                             "%s: its objectName differs from the stable name (display text must not be used as a key): %s" % (name, fields))
            self.assertEqual(fields["menu"], menu, "%s is attached to the wrong menu: %s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s is wired to the wrong command: %s" % (name, fields))
            self.assertEqual(int(fields["ticket"]), ticket, "%s: the ledger of ticket numbers is wrong: %s" % (name, fields))

    def test_no_display_label_keeps_the_fossil_ticket_suffix(self):
        for name, fields in action_lines(self.proc).items():
            self.assertNotIn("（票", fields["label"],
                             "%s: its display text still carries the fossilised ticket suffix 「（票 N）」: %r" % (name, fields["label"]))
            self.assertTrue(fields["label"].strip(), "%s: its display text is empty" % name)

    def test_the_properties_panel_no_longer_says_it_is_a_placeholder(self):
        panel = panel_text(self.proc)
        self.assertIsNotNone(panel, "the probe printed no [PANEL] line (the properties panel cell):\n%s" % self.blob)
        self.assertEqual(panel["name"], "mmdm_properties_state")
        self.assertEqual(panel["found"], "1", "that cell is not in the properties panel:\n%s" % self.blob)
        self.assertNotIn("属性占位", panel["text"], "the properties panel is still placeholder text: %r" % panel["text"])
        self.assertNotIn("（票", panel["text"], "the properties panel still carries the fossilised ticket suffix 「（票 N）」: %r" % panel["text"])

    def test_the_menu_titles_and_the_key_widget_contract_are_untouched(self):
        self.assertIn("key widgets=15/15", self.proc.stdout, self.blob)
        self.assertTrue(all(n in self.proc.stdout for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), self.blob)


MENU_ROW = re.compile(r"^\[MENU\] window menu (?:(?P<tag>after-ops) )?row (?P<name>\S+) "
                      r"landing=(?P<landing>\S+) target=(?P<target>\S+) args=(?P<args>\S+) "
                      r"checkable=(?P<checkable>[01]) checked=(?P<checked>[01]) enabled=(?P<enabled>[01])$")
MENU_SUMMARY = re.compile(r"^\[MENU\] window menu (?:(?P<tag>after-ops) )?rows=(?P<rows>\d+) "
                          r"operator=(?P<operator>\d+) script=(?P<script>\d+) window=(?P<window>\d+)$")


def menu_rows(proc, after=False):
    out = {}
    for line in proc.stdout.splitlines():
        match = MENU_ROW.match(line.strip())
        if not match:
            continue
        fields = match.groupdict()
        if bool(fields["tag"]) != after:
            continue
        fields["raw"] = line.strip()
        out[fields["name"]] = fields
    return out


REGISTRY_EXE = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")


def registry_operators():
    proc = subprocess.run([REGISTRY_EXE, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("--api-json does not run (rc=%d): %s" % (proc.returncode, text_of(proc)))
    return {entry.get("name") for entry in json.loads(proc.stdout).get("operators", [])}


def menu_summary(proc, after=False):
    for line in proc.stdout.splitlines():
        match = MENU_SUMMARY.match(line.strip())
        if match and bool(match.group("tag")) == after:
            return match.groupdict()
    return None


class TheMenuIsOneReadableTableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        run = the_trigger_all_run()
        cls.proc = run["proc"]
        cls.blob = run["blob"]
        cls.before = menu_rows(cls.proc)
        cls.after = menu_rows(cls.proc, after=True)

    def test_every_row_of_the_ledger_is_reported_with_its_landing(self):
        self.assertEqual(sorted(self.before), sorted(ACTIONS),
                         "the menu table the probe reports and the action ledger do not hold the same rows"
                         " (both directions):\n%s" % self.blob)
        summary = menu_summary(self.proc)
        self.assertIsNotNone(summary, "the probe printed no menu summary line:\n%s" % self.blob)
        self.assertEqual(int(summary["rows"]), len(ACTIONS), summary)
        counted = {landing: sum(1 for row in self.before.values() if row["landing"] == landing)
                   for landing in ("operator", "script", "window")}
        self.assertEqual({key: int(value) for key, value in counted.items()},
                         {key: int(summary[key]) for key in counted},
                         "the summary counts and the rows do not agree: %s" % summary)
        self.assertEqual(sorted(counted), ["operator", "script", "window"], counted)
        self.assertGreaterEqual(counted["operator"], 1, counted)
        self.assertEqual(counted["script"], 1,
                         "exactly one row lands on a built-in script entry (保存工程 —— 它要串几步): %s" % counted)

    def test_every_landing_is_really_there_and_every_row_is_usable(self):
        for name, row in sorted(self.before.items()):
            self.assertEqual(row["enabled"], "1", "this row is disabled: %s" % row["raw"])
        listed = registry_operators()
        for name, row in sorted(self.before.items()):
            if row["landing"] != "operator":
                continue
            self.assertIn(row["target"], listed,
                          "%s says it lands on the operator %s and the registry does not have that name: %s"
                          % (name, row["target"], row["raw"]))

    def test_the_command_a_trigger_reports_is_the_landing_the_table_names(self):
        for step in steps(self.proc):
            if not step["op"].startswith("trigger:"):
                continue
            name = step["op"].split(":", 1)[1]
            self.assertIn(name, self.before, "this row is not in the table: %s" % step["raw"])
            self.assertEqual(step["command"], self.before[name]["target"],
                             "the verdict of %s speaks for the command %s and its row names the landing %s"
                             " -- the row and the wiring have drifted apart: %s"
                             % (name, step["command"], self.before[name]["target"], step["raw"]))

    def test_the_rows_that_take_a_parameter_say_which_ones(self):
        for name in ("mmdm_action_import_pmx", "mmdm_action_import_vmd",
                     "mmdm_action_open_project", "mmdm_action_export_baked_vmd"):
            self.assertEqual(self.before[name]["args"], "path", self.before[name]["raw"])
        self.assertEqual(self.before["mmdm_action_keypose"]["args"], "bone,frame",
                         self.before["mmdm_action_keypose"]["raw"])
        for name in ("mmdm_action_view_preview_export", "mmdm_action_view_preview_real_time"):
            self.assertEqual(self.before[name]["args"], "name", self.before[name]["raw"])
        self.assertEqual(self.before["mmdm_action_new_project"]["args"], "-",
                         self.before["mmdm_action_new_project"]["raw"])

    def test_the_checked_state_is_read_from_the_session(self):
        self.assertEqual([self.before["mmdm_action_view_preview_export"]["checked"],
                          self.before["mmdm_action_view_preview_real_time"]["checked"]],
                         ["1", "0"], "the session starts in the export preview: %s"
                         % self.before["mmdm_action_view_preview_export"]["raw"])
        self.assertEqual([self.after["mmdm_action_view_preview_export"]["checked"],
                          self.after["mmdm_action_view_preview_real_time"]["checked"]],
                         ["0", "1"], "after switching to the real-time preview the check has to follow the"
                         " session's own cell (not the item's own bookkeeping): %s"
                         % self.after["mmdm_action_view_preview_real_time"]["raw"])
        switch = [step for step in steps(self.proc)
                  if step["op"] == "trigger:mmdm_action_view_preview_real_time"]
        self.assertTrue(switch, "the trigger-all string does not switch the preview: %s" % self.blob)
        self.assertEqual(switch[-1]["state_fields"]["preview"], "real-time", switch[-1]["raw"])
        last = steps(self.proc)[-1]
        want = {"mmdm_action_view_preview_real_time"}
        if last["state_fields"]["physics"] == "on":
            want.add("mmdm_action_view_physics")
        checked = {name for name, row in self.after.items() if row["checked"] == "1"}
        self.assertEqual(checked, want,
                         "the ticked rows have to be exactly the ones the session's own cells name"
                         " (physics=%s): %s"
                         % (last["state_fields"]["physics"],
                            [self.after[name]["raw"] for name in sorted(self.after)]))


_TRIGGER_ALL_RUN = {}


def the_trigger_all_run():
    if _TRIGGER_ALL_RUN:
        return _TRIGGER_ALL_RUN
    triggers = ["undo", "redo"] + [name.split("mmdm_action_")[1] for name in ACTIONS
                                   if name not in ("mmdm_action_undo", "mmdm_action_redo")]
    ops = [("trigger:mmdm_action_" + name) for name in triggers]
    ops.insert(ops.index("trigger:mmdm_action_keypose"), "select:0")
    os.makedirs(TMP, exist_ok=True)
    project = os.path.join(TMP, "trigger-all.project.json")
    seed = run_cli("timeline_dump", "--output", os.path.join(TMP, "trigger-all-seed.json"),
                   "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION, "--profile", "none",
                   "--scrub", "0", "--project-save", project)
    if seed.returncode != 0:
        raise AssertionError("could not build the project file that the open-project action needs:\n%s" % text_of(seed))
    answers = ";".join([FIXTURE_MODEL, FIXTURE_MOTION, project,
                        os.path.join(TMP, "trigger-all-baked.vmd")])
    proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *ops,
                     env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1",
                          "MMDM_FILE_DIALOG_ANSWERS": answers})
    _TRIGGER_ALL_RUN.update({"proc": proc, "blob": text_of(proc), "ops": ops,
                             "project": project,
                             "saved": os.path.join(TMP, "trigger-all-saved.project.json"),
                             "baked": os.path.join(TMP, "trigger-all-baked.vmd")})
    return _TRIGGER_ALL_RUN


class EveryTriggerProducesExactlyOneLogLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = the_trigger_all_run()
        cls.ops = run["ops"]
        cls.project = run["project"]
        cls.saved = run["saved"]
        cls.baked = run["baked"]
        cls.proc = run["proc"]
        cls.blob = run["blob"]

    def test_every_menu_item_is_green_and_each_writes_exactly_one_line_where_it_belongs(self):
        self.assertEqual(self.proc.returncode, 0,
                         "triggering all 14 menu items must be green (rc=0):\n%s" % self.blob)
        listed = steps(self.proc)
        triggered = [step for step in listed if step["op"].startswith("trigger:")]
        self.assertEqual(len(triggered), len(ACTIONS),
                         "the number of triggered menu items is wrong: %d (expected %d)\n%s"
                         % (len(triggered), len(ACTIONS), self.blob))
        for step in triggered:
            name = step["op"].split(":", 1)[1]
            wanted, why = ACCOUNT_LINE[name]
            if step["ok"] != "1":
                wanted = 0
                why += "（这一次被拒：什么都没做）"
            account = int(step["account_delta"])
            record = int(step["record_delta"])
            self.assertEqual(account + record, 1,
                             "%s: this trigger wrote %d session-account line(s) and %d front-end-record line(s)"
                             " (expected exactly ONE line altogether) -- this item is not wired to the session"
                             " (the criterion and counter-evidence A/B share the same check_window_op()):\n%s"
                             % (step["op"], account, record, step))
            self.assertEqual(account, wanted,
                             "%s: this trigger added %d line(s) to the session account (expected %d: %s)"
                             " -- the account is what the session records about itself:\n%s"
                             % (step["op"], account, wanted, why, step))

    def test_every_triggered_action_reports_its_own_stable_name(self):
        for step in steps(self.proc):
            if not step["op"].startswith("trigger:"):
                continue
            self.assertEqual(step["action"], step["op"].split(":", 1)[1],
                             "after the trigger the reported conclusion belongs to a different action (this QAction is not wired up): %s" % step)

    def test_there_is_no_unimplemented_item_left(self):
        self.assertEqual(NOT_IMPLEMENTED, [],
                         "after ticket 05 there must be no entry left saying this ticket is not done yet (has the ledger of this file drifted from the implementation?)")
        for step in steps(self.proc):
            if not step["op"].startswith("trigger:"):
                continue
            self.assertNotEqual(step["status"], "not-implemented",
                                "%s still says 'this ticket is not implemented yet' (the rule of ticket 01 should be used up by now): %s"
                                % (step["op"], step["raw"]))

    def test_undo_and_redo_really_walk_the_cursor_over_the_load_time_edit(self):
        opened = one_step(self.proc, 1)
        self.assertEqual(opened["state_fields"]["undo_depth"], "1", opened["raw"])
        self.assertEqual(opened["state_fields"]["undo_cursor"], "1", opened["raw"])
        undone = one_step(self.proc, 2)
        self.assertEqual((undone["ok"], undone["status"]), ("1", "ok"), undone["raw"])
        self.assertEqual(undone["state_fields"]["undo_cursor"], "0", undone["raw"])
        self.assertEqual(undone["state_fields"]["undo_depth"], "1", undone["raw"])
        self.assertIn("shrink-last-frame-keys", undone["message"], undone["raw"])
        redone = one_step(self.proc, 3)
        self.assertEqual((redone["ok"], redone["status"]), ("1", "ok"), redone["raw"])
        self.assertEqual(redone["state_fields"]["undo_cursor"], "1", redone["raw"])

    def test_the_summary_counts_every_action_and_every_op(self):
        match = ACTION_COUNT.search(self.proc.stdout)
        self.assertIsNotNone(match, self.blob)
        self.assertEqual(int(match.group("actions")), len(ACTIONS), self.blob)
        self.assertEqual(int(match.group("ops")), len(self.ops) + 2, self.blob)
        self.assertEqual(int(match.group("account_lines")) + int(match.group("record_lines")),
                         len(self.ops) + 2, self.blob)
        expected_account = sum(account_line_of(step["op"], step["ok"] == "1")
                               for step in steps(self.proc))
        self.assertEqual(int(match.group("account_lines")), expected_account, self.blob)


class TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_view_preview_real_time")
        cls.blob = text_of(cls.proc)

    def test_the_verdict_is_the_operators_own_refusal(self):
        step = one_step(self.proc, 0)
        self.assertEqual(step["op"], "trigger:mmdm_action_view_preview_real_time", step["raw"])
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"),
                         "with no session this row has to end as a NAMED refusal (that is what the operator's"
                         " own context rule says): %s" % step["raw"])
        self.assertEqual(step["command"], "set_preview", step["raw"])
        self.assertIn("no session", step["message"], step["raw"])
        self.assertIn("set_preview", step["message"], step["raw"])
        self.assertEqual(step["state_fields"]["preview"], "export",
                         "the preview cell moved on a refusal (nothing may be done): %s" % step["raw"])
        assert_one_accounting_line(self, step, account=0,
                                   why="a refusal did nothing to the session, so the one line of this op sits"
                                       " in the front-end record: %s" % step["raw"])


class SessionStateAndUploadBytesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "frame:0", "frame:5", "select:3")
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_open_model_reports_the_session_without_a_motion(self):
        step = one_step(self.proc, 0)
        state = step["state_fields"]
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(state["has_session"], "1", step["raw"])
        self.assertEqual(state["has_model"], "1", step["raw"])
        self.assertEqual(state["has_motion"], "0", step["raw"])
        self.assertEqual(state["model"], FIXTURE_MODEL_NAME, step["raw"])
        self.assertEqual(state["bones"], str(FIXTURE_BONES), step["raw"])
        self.assertEqual(state["frame"], "0", step["raw"])
        self.assertIn(FIXTURE_MODEL, step["message"], step["raw"])

    def test_open_motion_sets_the_live_end_and_the_load_record(self):
        step = one_step(self.proc, 1)
        state = step["state_fields"]
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(state["has_motion"], "1", step["raw"])
        self.assertEqual(state["end"], str(FIXTURE_END), step["raw"])
        self.assertEqual(state["load_end"], str(FIXTURE_END), step["raw"])

    def test_scrubbing_moves_the_frame_and_the_bytes(self):
        first = one_step(self.proc, 2)
        second = one_step(self.proc, 3)
        self.assertEqual(first["state_fields"]["frame"], "0", first["raw"])
        self.assertEqual(second["state_fields"]["frame"], "5", second["raw"])
        for step in (first, second):
            self.assertRegex(step["upload"], BATCH_IDENTITY, "the identity of the batch to upload is malformed: %s" % step["raw"])
            self.assertEqual(int(step["upload_frame"]), int(step["state_fields"]["frame"]),
                             "the bytes to upload must belong to the frame the session is currently on: %s" % step["raw"])
        self.assertNotEqual(batch_digests(self.proc, 2), batch_digests(self.proc, 3),
                            "the bytes of frame 0 and frame 5 **must** differ (the picture follows the frame):\n%s\n%s"
                            % (first["raw"], second["raw"]))

    def test_the_viewport_holds_exactly_the_bytes_the_conclusion_reports(self):
        checked = 0
        for step in steps(self.proc):
            if step["upload"] == "-":
                continue
            checked += 1
            self.assertEqual(step["viewport"], step["upload"],
                             "the bytes the widget wants to upload and the bytes in the conclusion are not the same batch: %s" % step["raw"])
        self.assertGreaterEqual(checked, 4, "not one op reported the bytes to upload:\n%s" % self.blob)

    def test_select_bone_names_the_index_and_the_bone(self):
        step = one_step(self.proc, 4)
        state = step["state_fields"]
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(state["selected_bone"], "3", step["raw"])
        self.assertNotEqual(state["selected_name"], "", step["raw"])
        self.assertIn(state["selected_name"], step["message"], step["raw"])

    def test_the_real_character_and_the_real_motion_move_the_picture(self):
        model = repo_relative(gt.require_miku())
        motion = repo_relative(gt.require_lamb())
        proc = run_probe("open-model:" + model, "open-motion:" + motion, "frame:0", "frame:10")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        opened = one_step(proc, 1)
        state = opened["state_fields"]
        self.assertEqual(state["has_model"], "1", opened["raw"])
        self.assertEqual(state["has_motion"], "1", opened["raw"])
        self.assertEqual(state["bones"], "206", "the bone count of TDA ミク must be 206: %s" % opened["raw"])
        self.assertGreater(int(state["end"]), 0, opened["raw"])
        frame0 = one_step(proc, 2)
        frame10 = one_step(proc, 3)
        self.assertGreater(int(frame10["upload_vertices"]), 20000, frame10["raw"])
        self.assertEqual(frame10["viewport"], frame10["upload"], frame10["raw"])
        self.assertNotEqual(batch_digests(proc, 2), batch_digests(proc, 3),
                            "on the real model and the real motion, the bytes of frame 0 and frame 10 must differ:\n%s\n%s"
                            % (frame0["raw"], frame10["raw"]))


class FailurePathsTest(unittest.TestCase):
    def test_a_model_that_does_not_exist_is_named_and_leaves_the_previous_session_alone(self):
        missing = "assets/fixtures/no-such-model-anywhere.pmx"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "select:3", "open-model:" + missing)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "a model that cannot be opened must give a non-zero rc:\n%s" % blob)
        self.assertIn(missing, blob, "the error must name that path:\n%s" % blob)
        last = steps(proc)[-1]
        self.assertEqual(last["ok"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["has_model"], "1", last["raw"])
        self.assertEqual(last["state_fields"]["model"], FIXTURE_MODEL_NAME, last["raw"])
        self.assertEqual(last["state_fields"]["selected_bone"], "3", last["raw"])

    def test_a_motion_that_does_not_exist_is_named_and_leaves_the_previous_session_alone(self):
        missing = "assets/fixtures/no-such-motion-anywhere.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "open-motion:" + missing)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn(missing, blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["state_fields"]["has_motion"], "1",
                         "the previous session (the one carrying the motion) must be left exactly as it was: %s" % last["raw"])
        self.assertEqual(last["state_fields"]["end"], str(FIXTURE_END), last["raw"])

    def test_a_frame_without_a_model_is_refused_by_name(self):
        proc = run_probe("frame:10")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "without a model, frame:10 must give a non-zero rc:\n%s" % blob)
        self.assertIn("frame:10", blob, blob)
        step = steps(proc)[-1]
        self.assertEqual(step["command"], "set_frame", step["raw"])
        self.assertIn("carries no scene", step["message"], step["raw"])
        self.assertIn("no session to act on", step["message"], step["raw"])
        self.assertEqual(step["state_fields"]["has_session"], "0", blob)

    def test_an_out_of_range_frame_is_refused_and_the_cursor_does_not_move(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "frame:%d" % (FIXTURE_END + 1))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("frame %d is not in" % (FIXTURE_END + 1), blob, blob)
        self.assertIn("must not be silently clamped", blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["ok"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["frame"], "0", "an out-of-range scrub moved the cursor: %s" % last["raw"])

    def test_undo_on_an_empty_stack_is_refused_by_name(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "undo")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("there is nothing to ", blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["state_fields"]["undo_depth"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["undo_cursor"], "0", last["raw"])

    def test_selecting_a_bone_that_does_not_exist_is_refused_by_name(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "select:%d" % (FIXTURE_BONES + 5))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn(" has only %d bones" % FIXTURE_BONES, blob, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["selected_bone"], "-1", blob)

    def test_an_unknown_op_is_refused_by_name_at_parse_time(self):
        proc = run_raw("window_probe", "--op", "bogus-op:text")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "an unknown op text means a parse-time refusal (rc=2):\n%s" % blob)
        self.assertIn("bogus-op:text", blob, blob)
        self.assertIn("is not recognised", blob, blob)
        self.assertIn("trigger:<action stable name>", blob, "the error must give the syntax:\n%s" % blob)

    def test_an_unknown_action_name_is_refused_by_name(self):
        proc = run_raw("window_probe", "--op", "trigger:mmdm_action_no_such_action")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("mmdm_action_no_such_action", blob, blob)
        self.assertIn("mmdm_action_new_project", blob, "the error must list the catalogue:\n%s" % blob)

    def test_another_family_s_parameter_is_refused_by_name_and_nothing_happens(self):
        proc = run_raw("window_probe", "--op", "trigger:mmdm_action_new_project", "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("window_probe", blob, blob)
        self.assertIn("--smoke-test", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)
        self.assertNotIn("[STEP]", blob, "a refusal means nothing at all happened:\n%s" % blob)

    def test_the_window_probe_needs_at_least_one_op(self):
        proc = run_raw("window_probe")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("window_probe", blob, blob)
        self.assertIn("--op", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)

    def test_the_old_window_flags_are_gone_and_say_so_by_name(self):
        for spelling in ("--window-probe", "--window-op", "--window-shot"):
            with self.subTest(flag=spelling):
                proc = run_raw(spelling, "trigger:mmdm_action_new_project")
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertIn(spelling, blob, blob)


class FileDialogInjectionTest(unittest.TestCase):
    def test_an_injected_answer_drives_the_file_action_and_prints_one_info_line(self):
        proc = run_probe("open-model:", "open-motion:", "frame:0",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[INFO] file dialog injection:", blob, blob)
        self.assertIn("answer 1/2 of", blob, blob)
        self.assertIn("answer 2/2 of", blob, blob)
        self.assertEqual(one_step(proc, 0)["state_fields"]["model"], FIXTURE_MODEL_NAME, blob)
        self.assertEqual(one_step(proc, 1)["state_fields"]["has_motion"], "1", blob)
        for step in steps(proc):
            self.assertEqual(step["account_delta"], "1", step["raw"])
            self.assertEqual(step["record_delta"], "0", step["raw"])

    def test_an_empty_answer_queue_is_a_named_refusal(self):
        proc = run_probe("open-model:", env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "an empty queue must be a **refusal** (non-zero rc):\n%s" % blob)
        self.assertIn("is EMPTY", blob, blob)
        self.assertIn("silently taken for the user cancelling", blob, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0", blob)

    def test_without_an_injection_the_dialog_is_a_named_refusal(self):
        proc = run_probe("open-model:")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", blob,
                      "without an injection it must **name** that injection channel (headless, QFileDialog would wait forever):\n%s" % blob)
        self.assertIn("nobody can click it", blob, blob)





RETIRED_FLAGS = ("--window-probe", "--window-op", "--window-shot")
RETIRED_SYMBOLS = ("parse_window_args", "struct WindowArgs", "WindowArgs")


class TheScriptIsOneRepeatableParameterTest(unittest.TestCase):

    def test_the_ops_run_in_the_order_they_were_given(self):
        ops = ("trigger:mmdm_action_new_project", "trigger:mmdm_action_view_viewport",
               "trigger:mmdm_action_view_timeline", "trigger:mmdm_action_view_panels")
        proc = run_probe(*ops)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertNotIn("[FAIL]", blob)
        lines = steps(proc)
        self.assertEqual([step["op"] for step in lines], list(ops),
                         "the order/content of the [STEP] lines differs from the ops the script gave: %s" % blob)
        self.assertEqual([int(step["index"]) for step in lines], list(range(len(ops))),
                         "the op numbers are not consecutive starting at 0: %s" % blob)

    def test_the_same_op_given_twice_runs_twice(self):
        ops = ("trigger:mmdm_action_view_viewport", "trigger:mmdm_action_view_timeline",
                "trigger:mmdm_action_view_viewport")
        proc = run_probe(*ops)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        lines = steps(proc)
        self.assertEqual([step["op"] for step in lines], list(ops), blob)
        self.assertEqual(len(lines), 3, blob)

    def test_one_trigger_is_exactly_one_accounting_line(self):
        proc = run_probe("trigger:mmdm_action_new_project", "trigger:mmdm_action_view_viewport")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        lines = steps(proc)
        self.assertEqual(len(lines), 2, blob)
        for step in lines:
            self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                             "each trigger must add exactly one accounting line: %s" % step["raw"])
        self.assertEqual(lines[0]["account_delta"], "1", lines[0]["raw"])
        self.assertEqual(lines[1]["account_delta"], "0", lines[1]["raw"])
        self.assertEqual(lines[1]["record_delta"], "1", lines[1]["raw"])
        self.assertEqual(lines[-1]["account_lines"], "1", lines[-1]["raw"])
        self.assertEqual(lines[-1]["record_lines"], "1", lines[-1]["raw"])

    def test_a_parameter_that_is_not_declared_repeatable_is_refused_when_given_twice(self):
        proc = run_raw("window_probe", "--op", "undo", "--op", "redo",
                       "--profile", "none", "--profile", "stable")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--profile", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)


class TheOldFlagParserAndItsExclusionListAreGoneTest(unittest.TestCase):

    def gui_source(self, name):
        with open(os.path.join(ROOT, "src", "gui", name), encoding="utf-8") as handle:
            return handle.read()

    def every_gui_source(self):
        folder = os.path.join(ROOT, "src", "gui")
        return {name: self.gui_source(name) for name in sorted(os.listdir(folder))
                if name.endswith((".cpp", ".h"))}

    def test_every_retired_spelling_is_refused_by_name(self):
        for spelling in RETIRED_FLAGS:
            with self.subTest(flag=spelling):
                proc = run_raw(spelling, "trigger:mmdm_action_new_project")
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2,
                                 "the old spelling %r is still accepted: %s" % (spelling, blob))
                self.assertIn(spelling, blob, blob)

    def test_no_argv_source_still_names_a_retired_flag(self):
        hits = []
        for name, body in sorted(self.every_gui_source().items()):
            hits += ["%s: %s" % (name, flag) for flag in RETIRED_FLAGS if '"%s"' % flag in body]
        self.assertEqual(hits, [],
                         "these names are still written as argv names (the criterion reads the source itself): %s" % hits)

    def test_the_old_parser_and_its_request_structure_are_gone(self):
        hits = []
        for name, body in sorted(self.every_gui_source().items()):
            hits += ["%s: %s" % (name, symbol) for symbol in RETIRED_SYMBOLS if symbol in body]
        self.assertEqual(hits, [],
                         "the old parser of this family (or its exclusion list) is still there: %s" % hits)

    def test_the_entry_table_is_the_only_place_that_declares_this_family_s_parameters(self):
        with open(os.path.join(ROOT, "src", "gui", "entries.cpp"), encoding="utf-8") as handle:
            declaration = handle.read()
        from_a_group = re.findall(r"member_param\([^)]*\)", declaration)
        for param in ("op", "profile", "shot"):
            own_row = ('{"%s", ' % param) in declaration
            from_the_shared_group = any('"%s")' % param in call
                                     for call in from_a_group)
            self.assertTrue(own_row or from_the_shared_group,
                            "the entry table does not declare %r (its own row, or the one taken from the shared parameter group)" % param)
        body = self.gui_source("window_probe.cpp")
        self.assertIn("window_probe_request_from", body,
                      "the argument parsing of this family is supposed to go through the part after the entry declaration")



HAND_OVER_CRITERION = (
    "!viewport_->scene_dirty() &&",
    "viewport_->scene().frame == next.frame",
    "viewport_->scene().instances.size() == next.instances.size()",
    "viewport_->scene().identity == next.identity",
    "viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256",
)
HAND_OVER_FUNCTION = "hand_over_session_scene("
HAND_OVER_DEFINITION = "void MainWindow::hand_over_session_scene("
HAND_OVER_CALLERS = ("sync_viewport_to_session", "show_the_session_now", "resident_world_beat")
PORT_ENTRY = "window->show_the_session_now()"


def every_gui_source():
    out = {}
    for folder, _dirs, names in os.walk(os.path.join(ROOT, "src")):
        for name in sorted(names):
            if not name.endswith((".cpp", ".h")):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as handle:
                out[os.path.relpath(path, ROOT).replace("\\", "/")] = handle.read()
    return out


def slice_between(text, start, end):
    begin = text.find(start)
    if begin < 0:
        return None
    finish = text.find(end, begin + len(start))
    if finish < 0:
        return None
    return text[begin:finish]


MEMBER_HEAD = re.compile(r"\n[^\n]*?\bMainWindow::(\w+)\s*\(")


def member_body(text, name, owner="MainWindow"):
    head = "void %s::%s(" % (owner, name)
    start = text.find(head)
    if start < 0:
        return None
    finish = text.find("\nvoid %s::" % owner, start + len(head))
    return text[start:] if finish < 0 else text[start:finish]


def member_bodies(text, owner="MainWindow"):
    heads = [(match.start() + 1, match.group(1)) for match in MEMBER_HEAD.finditer(text)]
    out = {}
    for index, (start, name) in enumerate(heads):
        finish = heads[index + 1][0] if index + 1 < len(heads) else len(text)
        out[name] = out.get(name, "") + text[start:finish]
    return out


def one_place_problems(sources):
    problems = []
    shell = sources.get("src/gui/shell.cpp", "")
    header = sources.get("src/gui/shell.h", "")
    port = sources.get("src/control/control_port_dispatch.cpp", "")
    for needle in HAND_OVER_CRITERION:
        hits = [name for name, body in sorted(sources.items()) if needle in body]
        if hits != ["src/gui/shell.cpp"]:
            problems.append("the 'same bytes, do not send them again' criterion %r lives in %s: only one copy "
                            "is allowed and it belongs in the window's one place" % (needle, hits))
    mentions = shell.count(HAND_OVER_FUNCTION)
    expected = 1 + len(HAND_OVER_CALLERS)
    if mentions != expected:
        problems.append("shell.cpp names that one place %d time(s) (expected %d: one definition plus the %d "
                        "callers %s - the scrub path's scene hand-over, the one that also moves the timeline "
                        "panel which both routes go through, and the resident beat of the real-time preview)"
                        % (mentions, expected, len(HAND_OVER_CALLERS), ", ".join(HAND_OVER_CALLERS)))
    if shell.count(HAND_OVER_DEFINITION) != 1:
        problems.append("shell.cpp defines that one place %d time(s) (expected exactly one %r)"
                        % (shell.count(HAND_OVER_DEFINITION), HAND_OVER_DEFINITION))
    bodies = member_bodies(shell)
    for host in HAND_OVER_CALLERS:
        body = bodies.get(host)
        if body is None:
            problems.append("the caller %s of that one place cannot be located in shell.cpp (did that function "
                            "move or get renamed?)" % host)
            continue
        count = body.count(HAND_OVER_FUNCTION)
        if count != 1:
            problems.append("the caller %s names that one place %d time(s) (expected exactly one: the scrub "
                            "path's hand-over, the one both routes go through, and the resident beat of the "
                            "real-time preview)" % (host, count))
    strays = []
    for host, body in sorted(bodies.items()):
        if host == "hand_over_session_scene" or host in HAND_OVER_CALLERS:
            continue
        count = body.count(HAND_OVER_FUNCTION)
        if count:
            strays.append("%s (%d time(s))" % (host, count))
    if strays:
        problems.append("shell.cpp calls that one place from %s: the only callers allowed are %s"
                        % (", ".join(strays), ", ".join(HAND_OVER_CALLERS)))
    for needle in ("attach_session(", "detach_session()"):
        count = shell.count(needle)
        if count != 1:
            problems.append("shell.cpp attaches/detaches the timeline panel in %d place(s) (%r): hanging the "
                            "panel on the live range and the current frame is part of the one place"
                            % (count, needle))
    if header.count(HAND_OVER_FUNCTION) != 1:
        problems.append("shell.h declares that one place %d time(s) (expected exactly one declaration)"
                        % header.count(HAND_OVER_FUNCTION))
    bodies = {
        "run_operator": slice_between(port, "PortOutcome ControlPort::Impl::run_operator(const JsonValue& root)",
                                      "PortOutcome ControlPort::Impl::run_script(const JsonValue& root)"),
        #   run_script 是 namespace 里最后一条，收尾就锚在 namespace 那个顶格的右括号上
        #   （它原来的行尾注释已经不写了，字面量里不许再带着那条注释）。
        "run_script": slice_between(port, "PortOutcome ControlPort::Impl::run_script(const JsonValue& root)",
                                    "\n}"),
        "run_request": slice_between(port, "PortOutcome ControlPort::Impl::run_request(const std::string& text)",
                                     "PortOutcome ControlPort::Impl::run_operator(const JsonValue& root)"),
    }
    missing = [name for name, body in sorted(bodies.items()) if body is None]
    if missing:
        problems.append("the body of %s cannot be located in control_port_dispatch.cpp (did a signature change?)"
                        % ", ".join(missing))
    else:
        count = bodies["run_script"].count(PORT_ENTRY)
        if count != 1:
            problems.append("the body of run_script reaches the window's one place %d time(s) (expected "
                            "exactly one: it is the request that can carry a script naming the "
                            "appearance)" % count)
        count = bodies["run_operator"].count(PORT_ENTRY)
        if count != 0:
            problems.append("the body of run_operator reaches the window's one place %d time(s) (expected "
                            "none: an operator call answers with the product it produced, not with the one "
                            "the window draws)" % count)
        if PORT_ENTRY in bodies["run_request"]:
            problems.append("run_request itself hands the session over: then a status request - and every "
                            "refusal - would move the widgets too")
    if port.count(PORT_ENTRY) != 1:
        problems.append("control_port_dispatch.cpp reaches the window's one place %d time(s) (expected exactly one: "
                        "the request that ran a script naming the appearance; a status, a "
                        "wire-layer refusal, a kill and an operator call must not)"
                        % port.count(PORT_ENTRY))
    if PORT_ENTRY not in port:
        problems.append("the control port never calls the window's one place (%r): the window would not follow "
                        "the port at all" % PORT_ENTRY)
    return problems


if __name__ == "__main__":
    unittest.main(verbosity=2)
