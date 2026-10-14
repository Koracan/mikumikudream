#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_viewport", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_timeline", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panels", 0),
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "align_camera", 0),
    "mmdm_action_view_preview_export": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_preview_real_time": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_reset_physics": ("mmdm_menu_view", "reset_physics", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}
NOT_IMPLEMENTED = [name for name, spec in ACTIONS.items() if spec[2] != 0]

#: 每一条窗口 op 的那一行账落在哪一列（1 = 会话账，0 = 前端记录）。按 op 文本的前缀判，
#: 理由写在这张表里 —— 判据的期望值不许由被测实现自己造，所以这张表就是这一票的口径。
#:
#: 会话账那一列说的是**会话真的发生过什么**：装载 / 擦帧 / 选择 / 打键 / 编辑 / 导出（它们真的
#: 动了会话或会话手上的那份东西）。窗口自己的事（帮助 / 退出 / 面板开关 / 视角 / 时间轴控件自己
#: 跑的那一拍 / 上传账 / 点名才给的读数 / 控制台那一笔执行账）进**前端记录**。
ACCOUNT_LINE_BY_OP = (
    ("open-model:", 1), ("open-motion:", 1), ("open-project:", 1), ("save-project:", 1),
    ("export-baked-vmd:", 1), ("dump-bones:", 1),
    ("frame:", 1), ("select:", 1), ("pick:", 1), ("outline:", 1), ("pose:", 1), ("keypose:", 1),
    ("drag:", 1), ("grab:", 1), ("undo", 1), ("redo", 1),
    ("assemble", 0), ("ledger", 0),
    ("orbit:", 0), ("pan:", 0), ("zoom:", 0), ("align-camera", 0), ("pixel-of:", 0),
    ("view-mouse:", 0),
    # 时间轴控件自己跑的那几拍**真的把会话推到了另一帧上** ⇒ 它记在会话账上（与"擦帧"同一件事，
    # 只是驱动它的是控件）；而视角那几条只改窗口看见的东西（会话状态那一份里没有相机这一格）。
    ("play:", 1),
)


def account_line_of(op, ok=True):
    """这一条 op 该往**会话账**里加几行。被拒的那一次一律 0（拒绝 = 什么都没做）。

    `trigger:` 那一条按动作名问 ACCOUNT_LINE；`console:` 不在这张表里（那条 op 里跑了几条会话动作
    由那段代码自己决定），调用方对它另判。
    """
    if not ok:
        return 0
    if op.startswith("trigger:"):
        return ACCOUNT_LINE[op.split(":", 1)[1]][0]
    for prefix, value in ACCOUNT_LINE_BY_OP:
        if op.startswith(prefix):
            return value
    raise AssertionError("this op is not in the account/record table of this module: %r" % op)


def assert_one_accounting_line(case, step, *, account, why=""):
    """这一条 op 恰好写**一行**账，并且那一行落在**指定的那一列**（计数差，不读行文本）。

    `account` 是"这一条 op 真的动了会话"时该有的数（1 = 会话账 / 0 = 前端记录）；**被拒的那一次
    一律 0** —— 拒绝 = 什么都没做（这一半与"这一项接上了没有"同一条判词）。`why` 是把这个数写在
    这里的理由（期望值由判据给，不许由被测实现自己造）。
    """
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

#: 每一项触发**那一行账落在哪一列**（1 = 会话账，0 = 前端记录）。期望值在这里逐条钉死，
#: 不由被测实现自己造：会话账那一列说的是**会话真的发生过什么**，所以窗口自己的事
#: （帮助 / 退出 / 面板开关 / 视角）不进它，而真的动了会话的动作都进它。
#: 一行一件事的判据是 "account_delta == 这一格"（触发被拒时那一格是 0：拒绝 = 什么都没做）。
ACCOUNT_LINE = {
    # 会话语义的那些动作：它们真的动了会话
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
    # 窗口自己的事：会话账一行都不长
    "mmdm_action_quit": (0, "退出是窗口的事"),
    "mmdm_action_view_viewport": (0, "面板开关"),
    "mmdm_action_view_timeline": (0, "面板开关"),
    "mmdm_action_view_panels": (0, "面板开关"),
    "mmdm_action_view_align_camera": (0, "视角归窗口（会话状态那一份里没有相机这一格）"),
    "mmdm_action_help_usage": (0, "帮助是窗口的事"),
    "mmdm_action_help_about": (0, "帮助是窗口的事"),
}

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS")

TMP = tmp_root.tmp_dir("t59-window-wiring")

SHA256 = re.compile(r"^[0-9a-f]{64}$")
#: 要上传的那一批的**身份**（几格数出来的东西，一个字节都不喂给 sha256）。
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
    """一次窗口调用跑**一串** op（探针逐 op 打一行状态读数，断言读那一串的逐 op 读数）。"""
    timeout = kwargs.pop("timeout", 900)
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe got unexpected keyword arguments: %r" % (kwargs,))
    argv = ["window_probe"]
    if profile is not None:
        argv += ["--profile", profile]
    for op in ops:
        argv += ["--op", op]
    return run_raw(*argv, timeout=timeout, env=extra)


def run_raw(*argv, **kwargs):
    """起一次窗口进程。**只读**命令逐字一样就只起一次窗口（票 18 第 1 项）。

    记忆的那本账在 `test_13_gui_shell` 里（全仓唯一一份实现，`test_91` 等模块也走它）：
    读数只由被测二进制与那一行 argv 决定，同一个 argv 在一个模块里跑两次得到的是**同一份读数**，
    第二次那一次冷启（进程创建 + 映像加载 ≈ 0.1-1.2s，且是并行争用的来源）买不到新信息。
    **落产物 / 截图 / 写工程的那类不进记忆**：第二次调用要的是**新产物**（`PRODUCT_MODES`）。
    """
    timeout = kwargs.pop("timeout", 300)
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
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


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
    """那个 op 那一行里探针**自己点名算出来**的 64 位：要上传的那批字节的内容摘要。

    为什么不读 [STEP] 行的 upload=：那是那一批的**身份**（帧号 / 起始帧 / 预览态 / 会话侧序号 /
    编辑版本号 / 条数），里面两个序号只增不减 —— 同一帧读两次它也不一样，拿它判"字节变没变"永远为真。
    """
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


#: 探针那两行菜单读数（建好之后一次、那一串 op 跑完之后再一次）：这一张表读得出来的每一格。
MENU_ROW = re.compile(r"^\[MENU\] window menu (?:(?P<tag>after-ops) )?row (?P<name>\S+) "
                      r"landing=(?P<landing>\S+) target=(?P<target>\S+) args=(?P<args>\S+) "
                      r"checkable=(?P<checkable>[01]) checked=(?P<checked>[01]) enabled=(?P<enabled>[01])$")
MENU_SUMMARY = re.compile(r"^\[MENU\] window menu (?:(?P<tag>after-ops) )?rows=(?P<rows>\d+) "
                          r"operator=(?P<operator>\d+) script=(?P<script>\d+) window=(?P<window>\d+)$")


def menu_rows(proc, after=False):
    """菜单那一张表的逐行读数 -> {稳定名: 那一行的几格}。缺一行就是缺一行（由判据点名）。"""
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


#: 机读出口那份算子清单（**另一份读数**：菜单那一行说它落在一条算子上，那个名字就得真的在那份清单里）。
REGISTRY_EXE = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")


def registry_operators():
    proc = subprocess.run([REGISTRY_EXE, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300, cwd=ROOT)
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
    """菜单是界面层**一张表**（与"每一项触发恰好写一行账"同一跑数据）：

    * 每一行说得出它是**谁的事** —— 三类：指向算子 / 指向一条内置脚本入口 / 窗口自己的事；
    * 落点叫什么名字（target）、递给它哪几个参数（args）也读得到；
    * 一次触发报出来的 command **就是**那一行写的落点（"这一项真的落到那上面"不是靠读源码猜的）；
    * 勾选态与可用性从**下层**读：勾的是**会话自己那一格**（切预览之后勾就跟着走），
      可用性 = 落点在不在（指向不存在的东西的菜单项是灭的，点下去什么都不发生就是死项）。
    """

    @classmethod
    def setUpClass(cls):
        run = the_trigger_all_run()   # 与"每一项恰好一行账"那一条读的是**同一次**窗口调用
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
        #   三类都真的有用例：这一列读不出三类就等于菜单这一张表还不是"谁的事"那一张（不是空判）。
        self.assertEqual(sorted(counted), ["operator", "script", "window"], counted)
        self.assertGreaterEqual(counted["operator"], 1, counted)
        self.assertEqual(counted["script"], 1,
                         "exactly one row lands on a built-in script entry (保存工程 —— 它要串几步): %s" % counted)

    def test_every_landing_is_really_there_and_every_row_is_usable(self):
        #   可用性 = 落点在不在（这一个数是**下层**给的：算子在注册表里 / 脚本注册过 / 窗口认得那条命令）。
        #   一个指向不存在的东西的菜单项必须是灭的 —— 点下去什么都不发生就是"死项"。
        for name, row in sorted(self.before.items()):
            self.assertEqual(row["enabled"], "1", "this row is disabled: %s" % row["raw"])
        #   落点在不在这一格与机读出口那份算子清单对账（**另一份读数**，不是同一个函数再问一次）：
        #   每一行说它落在一条**算子**上，那个名字就必须真的在那份清单里。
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
        #   收参数的那几行把参数名写在表里（args 那一格）：文件那四条要一个路径、打关键帧要骨与帧、
        #   预览那两格要一个值。参数名与算子声明**一致**由行为判（多一个少一个都当场具名拒绝），
        #   这一条读的是"这一行收了哪几个"这件事在表里读不读得出来。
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
        #   预览那两格勾的是**会话自己那一格**（窗口、面板、脚本与端口读的是同一格）：
        #   这一个会话是从导出预览起步的（加载模型时定的），接着那一串 op 里切到了实时预览。
        self.assertEqual([self.before["mmdm_action_view_preview_export"]["checked"],
                          self.before["mmdm_action_view_preview_real_time"]["checked"]],
                         ["1", "0"], "the session starts in the export preview: %s"
                         % self.before["mmdm_action_view_preview_export"]["raw"])
        self.assertEqual([self.after["mmdm_action_view_preview_export"]["checked"],
                          self.after["mmdm_action_view_preview_real_time"]["checked"]],
                         ["0", "1"], "after switching to the real-time preview the check has to follow the"
                         " session's own cell (not the item's own bookkeeping): %s"
                         % self.after["mmdm_action_view_preview_real_time"]["raw"])
        #   会话那一格自己说的是同一件事（同一个会话、同一次运行里读的）。
        switch = [step for step in steps(self.proc)
                  if step["op"] == "trigger:mmdm_action_view_preview_real_time"]
        self.assertTrue(switch, "the trigger-all string does not switch the preview: %s" % self.blob)
        self.assertEqual(switch[-1]["state_fields"]["preview"], "real-time", switch[-1]["raw"])
        #   勾中的每一行都对得上**会话自己**报的那一格（不是"这一项被点过"）：预览那一格是
        #   real-time（上一次切换的结论），物理那一格看会话此刻报的是 on 还是 off。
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


#: 一次跑完**所有**菜单项的那一次窗口调用。它是**同一份**读数，两个类共用（"每一项恰好写一行账"
#: 与"菜单那一张表读得出来 / 那一次触发真的落在表里写的那条落点上"）；同一个 argv 起两次窗口
#: 买不到新信息（模块的冷启预算就是这么算的）。
_TRIGGER_ALL_RUN = {}


def the_trigger_all_run():
    """-> {proc, blob, ops, project, saved, baked}。只起一次窗口，其余调用复用那一份。"""
    if _TRIGGER_ALL_RUN:
        return _TRIGGER_ALL_RUN
    triggers = ["undo", "redo"] + [name.split("mmdm_action_")[1] for name in ACTIONS
                                   if name not in ("mmdm_action_undo", "mmdm_action_redo")]
    ops = [("trigger:mmdm_action_" + name) for name in triggers]
    ops.insert(ops.index("trigger:mmdm_action_keypose"), "select:0")
    os.makedirs(TMP, exist_ok=True)
    project = os.path.join(TMP, "trigger-all.project.json")
    seed = run_raw("timeline_dump", "--output", os.path.join(TMP, "trigger-all-seed.json"),
                   "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION, "--profile", "none",
                   "--scrub", "0", "--project-save", project)
    if seed.returncode != 0:
        raise AssertionError("could not build the project file that the open-project action needs:\n%s" % text_of(seed))
    #   四个答案，按那一串 op 的**消耗顺序**：导入 PMX（#1 模型）、导入 VMD（#2 动作）、
    #   打开工程（#3 工程文件）、导出烘焙 VMD（#4 产物）。
    #   保存工程**不在这一串里消耗答案**：它是那一条内置脚本，先问会话自己有没有落点 ——
    #   上一项"打开工程"刚给会话装上一个路径 ⇒ 它直接存回原处（这就是"只有第一次才问路径"）。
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
                # 拒绝 = 什么都没做 ⇒ 会话账一行都不长（那条账照样有：它落在前端记录里）。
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
        # 每一条 op 恰好写**一行**账 —— 两列合起来数（哪一列由上面那张表逐条钉）。
        self.assertEqual(int(match.group("account_lines")) + int(match.group("record_lines")),
                         len(self.ops) + 2, self.blob)
        # 会话账那一列 = 两个装载 + 每一条**真的动了会话**的 op（被拒的那些不进它）。
        expected_account = sum(account_line_of(step["op"], step["ok"] == "1")
                               for step in steps(self.proc))
        self.assertEqual(int(match.group("account_lines")), expected_account, self.blob)


class TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest(unittest.TestCase):
    """一行说它落在**算子**上，"这一项的结论是那条算子给的"要有**另一条**会红的路径。

    没有会话时（这个窗口还没装载过任何东西）：那条算子自己的 poll 按**缺会话**具名拒绝、
    一个字节都没做 —— 会话账一行都不长，这一下记在前端记录里。界面层若是自己调一遍会话实现
    （把接线摘回"菜单直调会话实现"），这一格会**静默落下去**（预览那一格本来就允许没有会话时
    先落下），账上还会多一行 —— 那两条都让这一条红。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_view_preview_real_time")
        cls.blob = text_of(cls.proc)

    def test_the_verdict_is_the_operators_own_refusal(self):
        step = one_step(self.proc, 0)
        self.assertEqual(step["op"], "trigger:mmdm_action_view_preview_real_time", step["raw"])
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"),
                         "with no session this row has to end as a NAMED refusal (that is what the operator's"
                         " own poll says): %s" % step["raw"])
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
            #   这一格从前是"那一批字节的 sha256"；现在它是那一批的**身份**（装配不再哈希）
            #   —— 判据改判它的形状：帧 / 起始帧 / 预览态 / 序号 / 编辑版本号 / 条数 一格不能少。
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
        self.assertIn("there is no session yet", blob, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0", blob)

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
        #   互斥不再由一份手抄的名单表达：入口表里没声明的参数一律**点名拒绝**（rc=2），
        #   拒绝 = 什么都没做（stdout 空、一个窗口都不建）。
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
        #   这一族的旧 flag 解析器连同它的互斥清单一起删掉了，所以旧拼写只能拿到一句点名拒绝。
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
            # 两条 op 都是会话语义的动作（装 PMX / 装动作）⇒ 会话账各长一行。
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




# ---- 这一族迁成入口之后的样子：op 脚本是**一个可重复的参数**，旧 flag 解析器连同它的互斥清单已删 ----

#   这一族的三个旧 flag 拼写：删掉解析器之后它们只能拿到一句点名拒绝（rc=2、什么都没做）。
RETIRED_FLAGS = ("--window-probe", "--window-op", "--window-shot")
#   旧解析器与它的互斥清单这两个符号：形状判据看的是它们**不再存在**（下面有反证）。
RETIRED_SYMBOLS = ("parse_window_args", "struct WindowArgs", "WindowArgs")


class TheScriptIsOneRepeatableParameterTest(unittest.TestCase):
    """op 脚本是一个**可重复**的参数：给几次就按顺序跑几次，每条恰好一行命令日志。"""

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
        #   可重复是**声明自己**的事实（入口表里 op 那一行 repeatable），不是解析器里另列的名单。
        ops = ("trigger:mmdm_action_view_viewport", "trigger:mmdm_action_view_timeline",
                "trigger:mmdm_action_view_viewport")
        proc = run_probe(*ops)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        lines = steps(proc)
        self.assertEqual([step["op"] for step in lines], list(ops), blob)
        self.assertEqual(len(lines), 3, blob)

    def test_one_trigger_is_exactly_one_accounting_line(self):
        #   一条触发恰好写**一行**账；那一行落在哪一列看它是不是会话语义的动作 —— 这里两条正好
        #   各占一列：新建工程真的清了会话（会话账），视口开关是窗口自己的事（前端记录）。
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
        #   与上一条成对：op 可重复，别的参数给两次仍然点名拒绝（同一份声明说了算）。
        proc = run_raw("window_probe", "--op", "undo", "--op", "redo",
                       "--profile", "none", "--profile", "stable")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--profile", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)


class TheOldFlagParserAndItsExclusionListAreGoneTest(unittest.TestCase):
    """旧 flag 解析器与它手抄的互斥清单都删掉了：旧拼写只剩一句点名拒绝，源码里一个名字都不剩。"""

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
        #   「没有第二份别的族的参数名名单」这一条在**窗口这一族**上的读数：这一族的参数只有入口表
        #   声明的那三条（--op / --profile / --shot），而 window_probe.cpp 里只剩"声明之后"的解析。
        #   声明有两种拼法，都算数：入口自己写的那一行，或者 member_param(...) 从共享参数组里取的
        #   那一项（--profile 走这一条：这一族实现了会话来源某一层里的 profile，没实现同一层的
        #   substeps / end / ik-graph，所以接不了整层，但那句话仍然读那份共享声明）。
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


# ============================ 「显示会话此刻的样子」在窗口上只有一处 ============================

#: 「与手上那份一样就不重传」那一串判据的每一格（逐字）。它只许有**一份**。
HAND_OVER_CRITERION = (
    "!viewport_->scene_dirty() &&",
    "viewport_->scene().frame == next.frame",
    "viewport_->scene().instances.size() == next.instances.size()",
    "viewport_->scene().identity == next.identity",
    "viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256",
)
#: 那一处收尾的本体（shell.cpp 里：一个定义 + **三个**调用点）。
HAND_OVER_FUNCTION = "hand_over_session_scene("
#: 那一处的**定义**（唯一一行；调用点不带 "void MainWindow::" 这个头）。
HAND_OVER_DEFINITION = "void MainWindow::hand_over_session_scene("
#: 三个调用点各自的**宿主函数**（哪一个函数体里各一处 —— 只数"一共有几处"会把"第四处"藏进任何地方）：
#:   · sync_viewport_to_session：擦洗那条路收场景。它**不**碰时间轴面板（面板可能挂在别处那个会话上）。
#:   · show_the_session_now：连时间轴面板一起收的那一处 —— 窗口自己的命令路与控制端口那条路都从这儿进。
#:   · resident_world_beat：实时预览那一拍的常驻推进按需把**这一拍**的世界交给窗口。它**不动**时间轴
#:     面板、也**不刷**那两个面板（游标没动，面板上没有东西要跟着动），而且只在一拍真的走过世界时才
#:     走到这一处（没走世界就直接返回）。
HAND_OVER_CALLERS = ("sync_viewport_to_session", "show_the_session_now", "resident_world_beat")
#: 控制端口那条路进那一处的唯一一个入口（**走进来的次数由点名决定**：一条请求里的算子
#: 有没有点名要外观 —— 那是 test_92 那条活读数判的事，这一格只判"入口只有一个"）。
PORT_ENTRY = "window->show_the_session_now()"


def every_gui_source():
    """src/ 下每一个 .cpp / .h 的源码（判"只有一份"时读的是全仓，不只是 src/gui 那一格）。"""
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
    """start 那一处到 end 之前的这一段（找不到头或尾就是 None）。"""
    begin = text.find(start)
    if begin < 0:
        return None
    finish = text.find(end, begin + len(start))
    if finish < 0:
        return None
    return text[begin:finish]


#: shell.cpp 里那一个类每一个成员定义的头（返回值、名字、参数都在这一行里）。
MEMBER_HEAD = re.compile(r"\n[^\n]*?\bMainWindow::(\w+)\s*\(")


def member_body(text, name, owner="MainWindow"):
    """那一个成员定义的函数体：从它的头起，到下一个成员定义之前。找不到 = None。"""
    head = "void %s::%s(" % (owner, name)
    start = text.find(head)
    if start < 0:
        return None
    finish = text.find("\nvoid %s::" % owner, start + len(head))
    return text[start:] if finish < 0 else text[start:finish]


def member_bodies(text, owner="MainWindow"):
    """每一个成员名字 -> 那一段（同一名字的多个定义拼在一起）。"""
    heads = [(match.start() + 1, match.group(1)) for match in MEMBER_HEAD.finditer(text)]
    out = {}
    for index, (start, name) in enumerate(heads):
        finish = heads[index + 1][0] if index + 1 < len(heads) else len(text)
        out[name] = out.get(name, "") + text[start:finish]
    return out


def one_place_problems(sources):
    """「显示会话此刻的样子」在窗口上只有一处、两条路都走它吗？（空 = 一致）

    sources = {相对路径: 源码}。判的是**结构**：这件事在读数上正好不可见 —— 抄第二份判据会交出
    同一批字节，所以「判据只有一份」只能从源码上判（「哪几条请求推它」那半由 test_92 那条读数判：
    那一处收尾跑了几次，写在它报出来的读数里）。
    """
    problems = []
    shell = sources.get("src/gui/shell.cpp", "")
    header = sources.get("src/gui/shell.h", "")
    port = sources.get("src/control/control_port_dispatch.cpp", "")
    for needle in HAND_OVER_CRITERION:
        hits = [name for name, body in sorted(sources.items()) if needle in body]
        if hits != ["src/gui/shell.cpp"]:
            problems.append("the 'same bytes, do not send them again' criterion %r lives in %s: only one copy "
                            "is allowed and it belongs in the window's one place" % (needle, hits))
    #   一处 = 一个定义 + **三个**调用点。三条一起判，缺一条都能藏住第四处：
    #     ① 总数恰好是 1 + 3（第四个调用点无处可藏）；
    #     ② 定义恰好一处；
    #     ③ 三个调用点各在**点名**的那个函数体里（哪三个宿主函数的理由见 HAND_OVER_CALLERS 那一段）；
    #     ④ 除了那三个宿主与那个定义，别处一个都不许有 —— 多出来的那一处**点名**它落在哪个函数体里。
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
            continue   # 定义本身那一行 / 那三个点名的调用点
        count = body.count(HAND_OVER_FUNCTION)
        if count:
            strays.append("%s (%d time(s))" % (host, count))
    if strays:
        problems.append("shell.cpp calls that one place from %s: the only callers allowed are %s"
                        % (", ".join(strays), ", ".join(HAND_OVER_CALLERS)))
    #   时间轴面板那一半也只有一处（擦洗那条路**不**碰面板：面板可能挂在别处那个会话上）。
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
        "run_script": slice_between(port, "PortOutcome ControlPort::Impl::run_script(const JsonValue& root)",
                                    "\n}  // namespace mmdm"),
        "run_request": slice_between(port, "PortOutcome ControlPort::Impl::run_request(const std::string& text)",
                                     "PortOutcome ControlPort::Impl::run_operator(const JsonValue& root)"),
    }
    missing = [name for name, body in sorted(bodies.items()) if body is None]
    if missing:
        problems.append("the body of %s cannot be located in control_port_dispatch.cpp (did a signature change?)"
                        % ", ".join(missing))
    else:
        #   入口只有**一个**：跑脚本那条路。它答的东西里有可能出现"要上传的那批字节"（哪条算子
        #   点了名），所以它能走到那一处；算子那条路答的是这次跑出来的产物，不是窗口里画的那一份，
        #   所以它一次都不许进（它进了，每一条 invoke 都会推一次控件）。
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


class TheWindowShowsTheSessionInOnePlaceTest(unittest.TestCase):
    """窗口上「显示会话此刻的样子」只有**一处**，而且窗口自己的命令路与控制端口那条路都走它。

    那一处 = 时间轴面板挂到活范围与当前帧 + 视口按「与手上那份一样就不重传」收下新场景 +
    两个面板刷新（MainWindow::hand_over_session_scene）。**三个调用点**都走它，各按自己那条路该做多少做多少：
    擦洗那条路（sync_viewport_to_session）只收场景、不碰面板；show_the_session_now 连面板一起收（窗口自己的
    命令路与控制端口那条路都从这儿进）；实时预览那一拍的常驻推进（resident_world_beat）按需把**这一拍**的
    世界交给窗口，而它**不动**时间轴面板、也**不刷**那两个面板 —— 游标没动。这一条判的是**结构**（读源码）：
    它监视的坏法是"再写一份判据"或"把收尾摘掉 / 挂错地方"，两者都能给出看起来正常的读数。
    这一格判的是"入口只有一个、它是哪一处"；**哪几条请求真的走进来**（点名的那些）是
    test_92 那条活读数判的（handover 计数），两份各判一半。
    """

    def test_the_criterion_lives_in_one_place_and_both_routes_reach_it(self):
        problems = one_place_problems(every_gui_source())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_fourth_call_site_in_the_window_is_red(self):
        #   反证：在窗口里再多加一处调用（"顺手也交一次"那一种坏法）⇒ 必须红，而且**点名**它落在哪个
        #   函数体里，同时说清只许那三处。
        sources = every_gui_source()
        shell = sources["src/gui/shell.cpp"]
        marker = "void MainWindow::apply_outcome(AppOutcome& outcome) {\n"
        self.assertIn(marker, shell, "the place this counter-evidence injects into moved (no material on this "
                                     "machine)")
        sources["src/gui/shell.cpp"] = shell.replace(
            marker, marker + "    hand_over_session_scene(ViewportScene{});\n", 1)
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a fourth call site in the window is still green")
        joined = " ".join(problems)
        self.assertIn("apply_outcome", joined)
        self.assertIn("resident_world_beat", joined)

    def test_a_caller_that_lost_its_call_is_red(self):
        #   反证：三个调用点里少一个（实时预览那一拍不再把世界交出去）⇒ 必须红，而且点名是哪一个宿主函数。
        sources = every_gui_source()
        shell = sources["src/gui/shell.cpp"]
        body = member_body(shell, "resident_world_beat")
        self.assertIsNotNone(body, "the resident beat is not in shell.cpp any more (no material on this machine)")
        self.assertEqual(body.count(HAND_OVER_FUNCTION), 1, body)
        sources["src/gui/shell.cpp"] = shell.replace(
            body, body.replace(HAND_OVER_FUNCTION, "/*gone*/(", 1), 1)
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a caller that lost its call is still green")
        self.assertIn("resident_world_beat", " ".join(problems))

    def test_a_second_copy_of_the_criterion_is_red(self):
        #   反证：把同一串判据再抄一份到控制端口那一侧 ⇒ 上面那一条必须红并点名那一格。
        sources = every_gui_source()
        sources["src/control/control_port_dispatch.cpp"] += "\n// a second copy of the criterion:\n" + \
            HAND_OVER_CRITERION[0] + "\n" + HAND_OVER_CRITERION[3] + "\n"
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a second copy of that criterion is still green => that criterion spins on "
                                  "nothing")
        self.assertIn("control_port_dispatch.cpp", " ".join(problems))

    def test_a_port_that_never_calls_the_one_place_is_red(self):
        #   反证：把那两处调用摘掉（今天的控制端口就是这个形状）⇒ 必须红并点名。
        sources = every_gui_source()
        sources["src/control/control_port_dispatch.cpp"] = sources["src/control/control_port_dispatch.cpp"].replace(PORT_ENTRY, "")
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a port that never hands the session over is still green")
        self.assertIn("never calls", " ".join(problems))

    def test_a_request_that_ran_nothing_moving_the_widgets_is_red(self):
        #   反证：把那一处搬进 run_request 的入口（"每条请求都推一次"那一种坏法）⇒ 必须红。
        sources = every_gui_source()
        body = sources["src/control/control_port_dispatch.cpp"]
        marker = "PortOutcome ControlPort::Impl::run_request(const std::string& text)\n    {\n"
        self.assertIn(marker, body, "the entry of the request dispatcher moved (this counter-evidence has no "
                                    "material on this machine)")
        sources["src/control/control_port_dispatch.cpp"] = body.replace(marker, marker + "        " + PORT_ENTRY + ";\n", 1)
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a request that ran nothing moving the widgets is still green")
        self.assertIn("run_request", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
