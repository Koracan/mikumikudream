#!/usr/bin/env python3
"""窗口接线。

原来 test_187_the_window_dialect_is_gone 判六件事：两个方言文件不在、扫描器自报扫描面、
四种坏法各带 file:line、空豁免变红；那是只对源码文本成立的一次性验收，随扫描工具退场。
今天「旧拼法被按名拒绝」由本模块的 retired 那一条与 test_186 判；
要重新立源码级扫描，先让产品自报扫描结论（换形次序第 1/2 步），且工具要有第二个读者。

票 05 削过：原来这里钉的是 5 条英文句子断言（例如「must not be silently clamped」），1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
票 09 削过：原来 42 条判十一件事，重复的形状是同一份读数被几条用例各判一遍（动作表四条、
菜单表五条、每次触发五条），以及「今天已经没有未实现项」「入口只声明这十三个参数」这类一次性验收
（ticket 编号全为 0、参数清单冻结：加一个合法的参数就红，而"声明与渲染两向一致"由 test_87 判）。
今天留十六件事各一条：动作表（含 key widgets=N/N：每一个键控件都被找到了，全仓只此一处）、菜单表的行与计数、勾选状态跟着
会话那一格、每次触发恰好一行账、undo/redo 真的走游标、无会话时的具名拒绝、会话那几格、擦洗换字节、
真模型真动作换字节、三条失败路径、文件对话框注入、脚本是有序可重复的、旧拼写与别族参数的拒绝。
行数与键集合这一族（票 05 补判）：行数与计数留在原样 —— 它们判的是「读数少了一条」这件坏法，不是措辞；这一族只有一条退役拼法的出现次数删了（那是措辞）。
"""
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
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

from test_13_gui_shell import gui_environment, launch_key, produces_product, SAME_COMMAND  # noqa: E402
from account_declaration_support import declared_a_reading, the_operator_face  # noqa: E402
import hashing  # noqa: E402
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
    "mmdm_action_view_gizmo": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_grid": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_axes": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_bones": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_preview_export": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_preview_real_time": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_reset_physics": ("mmdm_menu_view", "reset_physics", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
    "mmdm_action_build_ik_graph": ("mmdm_menu_edit", "build_ik_graph", 0),
    "mmdm_action_play_pause": ("mmdm_menu_view", "play_pause", 0),
    "mmdm_action_step_back_one": ("mmdm_menu_view", "step_frame", 0),
    "mmdm_action_step_forward_one": ("mmdm_menu_view", "step_frame", 0),
    "mmdm_action_step_back_ten": ("mmdm_menu_view", "step_frame", 0),
    "mmdm_action_step_forward_ten": ("mmdm_menu_view", "step_frame", 0),
}
NOT_IMPLEMENTED = [name for name, spec in ACTIONS.items() if spec[2] != 0]

#   这几行在这个夹具上必定具名拒绝：单关节振子这个模型一根带 IK 的骨都没有，而"从模型生成 IK 约束"
#   在模型没有 IK 时点名拒绝（与 ik_graph_from_model 同一句判词、同一处判定）。它们仍然走到产品那一处
#   调用点，[STEP] 那一行照旧打出来；只是"这一跑必须绿"这条前提对它们不成立，下面按名字逐个判。
REFUSED_ON_THIS_FIXTURE = {"mmdm_action_build_ik_graph"}

#   同一个动作的两份写法：脚本里那一行，与探针为它印的 [STEP] 标签那一格（标签是"算子名 + 参数"）。
#   两列说的是同一件事，换的只是这一次输入怎么写的。
TRIGGER_LABEL = "trigger_action action="


def trigger_call(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


def trigger_label(action):
    return TRIGGER_LABEL + action


def the_operator_of(step):
    """标签的第一个词就是这次调用问的那条算子。"""
    return step["op"].split(" ", 1)[0]


def the_action_of(step):
    """按一条菜单项那一步的标签是 trigger_action action=<稳定名字>；别的调用返回 None。"""
    if not step["op"].startswith(TRIGGER_LABEL):
        return None
    return step["op"][len(TRIGGER_LABEL):]


def account_line_of(step):
    """这一次调用该落几行会话账：读产品自己的声明（读一次一行都不写，做一次恰好一行）。

    按菜单项那一步读这张文件的账目表：它说的是那一行落在会话账还是前台记录（"怎么看的"不写会话账）。
    """
    if step["ok"] != "1":
        return 0
    action = the_action_of(step)
    if action is not None:
        return ACCOUNT_LINE[action][0]
    reading = declared_a_reading(the_operator_of(step))
    if reading is None or reading:
        return 0
    return 1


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
    "mmdm_action_view_gizmo": (1, "显示开关（render_display）：改的是画出来的东西，不是编辑数据"),
    "mmdm_action_view_grid": (1, "显示开关（render_display）：改的是画出来的东西，不是编辑数据"),
    "mmdm_action_view_axes": (1, "显示开关（render_display）：改的是画出来的东西，不是编辑数据"),
    "mmdm_action_view_bones": (1, "显示开关（render_display）：改的是画出来的东西，不是编辑数据"),
    "mmdm_action_help_usage": (0, "帮助是窗口的事"),
    "mmdm_action_help_about": (0, "帮助是窗口的事"),
    "mmdm_action_build_ik_graph": (1, "从模型派生一张约束图装进会话：它既是会话状态的一格，也是一条撤销项"),
    "mmdm_action_play_pause": (0, "播放 / 暂停开合的是窗口那一拍（前台账那一行），会话状态里没有这一格"),
    "mmdm_action_step_back_one": (1, "步进挪的是会话的游标（会话状态那一格）"),
    "mmdm_action_step_forward_one": (1, "步进挪的是会话的游标（会话状态那一格）"),
    "mmdm_action_step_back_ten": (1, "步进挪的是会话的游标（会话状态那一格）"),
    "mmdm_action_step_forward_ten": (1, "步进挪的是会话的游标（会话状态那一格）"),
}

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS")

TMP = tmp_root.tmp_dir("t59-window-wiring")

SHA256 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+/vertices:\d+/indices:\d+$")
HEX64 = r"[0-9a-f]{64}"

#   标签那一格（op 与 ok 之间）在脚本那条输入下是"算子名 + 参数"，可以带空格，所以读到 " ok=" 为止
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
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


#   探针只有一条输入：一份脚本文件（--script）。一次冷启一次。
SCRIPT_IMPORT = "import mmdm"


def script_source(lines):
    return "".join(line + "\n" for line in (SCRIPT_IMPORT,) + tuple(lines))


def script_file(lines):
    """同一串脚本行落成同一个文件：重跑一次的命令行逐字相同，并行的那几个块也各自读到整份文件"""
    os.makedirs(TMP, exist_ok=True)
    digest = hashing.sha256_bytes(script_source(lines).encode("utf-8"))[:16]
    path = os.path.join(TMP, "probe-%s.py" % digest)
    if not os.path.isfile(path):
        #   两个块并行跑同一串行时，读的人不能看到半个文件：先写临时名，再换名（同一串行 = 同一个文件）
        scratch = path + ".%d.part" % os.getpid()
        with open(scratch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(script_source(lines))
        os.replace(scratch, path)
    return path


def run_script_probe(*lines, **kwargs):
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_script_probe got unexpected keyword arguments: %r" % (kwargs,))
    argv = ["python"]
    if profile is not None:
        argv += ["--profile", profile]
    argv += ["--script", script_file(lines)]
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
    """动作表：窗口里有的动作 == 这份清单（两向），每个动作的 objectName 就是那个稳定名字、
    挂在清单说的那个菜单上、连的是清单说的那条命令。同一份探针读数里键控件 N/N（读数报出的每一个都
    被找到了；N 本身是窗口有几种键控件，合法的增删不该把这一条判红）、四个菜单都在（这一格全仓只判
    这一处）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = run_script_probe("mmdm.invoke_operator('trigger_action', action='mmdm_action_new_project')")
        cls.blob = text_of(cls.proc)

    def test_the_action_list_and_the_window_hold_the_same_rows_under_the_same_names(self):
        self.assertEqual(self.proc.returncode, 0, "a single trigger must be green (rc=0):\n%s" % self.blob)
        self.assertNotIn("[FAIL]", self.blob)
        found = action_lines(self.proc)
        self.assertEqual(sorted(set(ACTIONS) - set(found)), [],
                         "these actions **do not exist** in the window (the action list and the window have drifted): %s\n%s"
                         % (sorted(set(ACTIONS) - set(found)), self.blob))
        self.assertEqual(sorted(set(found) - set(ACTIONS)), [],
                         "the window has these extra actions (the list in this file has to keep up, and every extra one needs a written reason): %s\n%s"
                         % (sorted(set(found) - set(ACTIONS)), self.blob))
        for name, fields in found.items():
            menu, command, _ticket = ACTIONS[name]
            self.assertEqual(fields["objectName"], name,
                             "%s: its objectName differs from the stable name (display text must not be used as a key): %s" % (name, fields))
            self.assertEqual(fields["menu"], menu, "%s is attached to the wrong menu: %s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s is wired to the wrong command: %s" % (name, fields))
        counted = re.search(r"key widgets=(?P<found>\d+)/(?P<total>\d+)", self.proc.stdout)
        self.assertIsNotNone(counted, "the smoke reading carries no key-widget count at all: %s" % self.blob)
        self.assertEqual(counted.group("found"), counted.group("total"),
                         "the smoke reading found %s of %s key widgets: one of them is gone from the window"
                         " skeleton (the count itself is not pinned: adding a key widget is not a drift)"
                         % (counted.group("found"), counted.group("total")))
        self.assertGreater(int(counted.group("total")), 0, self.blob)
        self.assertTrue(all(n in self.proc.stdout for n in
                            ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), self.blob)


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
                   for landing in sorted({row["landing"] for row in self.before.values()})}
        self.assertEqual({key: int(value) for key, value in counted.items()},
                         {key: int(summary[key]) for key in counted},
                         "the summary counts and the rows do not agree: %s" % summary)
        #   撤销 / 重做那两行的可按状态读的是会话的撤销栈（这一跑还没有会话，栈是空的）：
        #   "每一行都按得动"这一条在它们身上问的是另一件事，那一格由 test_195 从三个栈状态上判。
        from_the_stack = ("mmdm_action_undo", "mmdm_action_redo")
        for name, row in sorted(self.before.items()):
            if name in from_the_stack:
                continue
            self.assertEqual(row["enabled"], "1", "this row is disabled: %s" % row["raw"])
        #   这张表是那一扇窗口的菜单：它落的算子要是**这个程序**（有界面层的那一份）里有的名字，
        #   不是命令行那一份的表（界面层的算子只住在窗口这个程序里，这是链接期的事实）。
        listed = set(the_operator_face())
        for name, row in sorted(self.before.items()):
            if row["landing"] != "operator":
                continue
            self.assertIn(row["target"], listed,
                          "%s says it lands on the operator %s and the registry does not have that name: %s"
                          % (name, row["target"], row["raw"]))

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
                  if the_action_of(step) == "mmdm_action_view_preview_real_time"]
        self.assertTrue(switch, "the trigger-all string does not switch the preview: %s" % self.blob)
        self.assertEqual(switch[-1]["state_fields"]["preview"], "real-time", switch[-1]["raw"])
        last = steps(self.proc)[-1]
        #   这一串把每个显示开关各点一次：手柄 / 网格 / 坐标轴开在缺省上，点完是关；骨骼叠加层缺省关，
        #   点完是开 —— 于是最后一次点击之后勾着的除了实时预览，还有它。
        want = {"mmdm_action_view_preview_real_time", "mmdm_action_view_bones"}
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
    calls = ["mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
             "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION]
    for trigger in triggers:
        if trigger == "keypose":
            calls.append("mmdm.invoke_operator('select_bone', index=0)")
        if "mmdm_action_" + trigger in REFUSED_ON_THIS_FIXTURE:
            calls.append("try:\n    %s\nexcept mmdm.ContextRefusedError:\n    pass"
                         % trigger_call("mmdm_action_" + trigger))
            continue
        calls.append(trigger_call("mmdm_action_" + trigger))
    os.makedirs(TMP, exist_ok=True)
    project = os.path.join(TMP, "trigger-all.project.json")
    seed = run_cli("timeline_dump", "--output", os.path.join(TMP, "trigger-all-seed.json"),
                   "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION, "--profile", "none",
                   "--scrub", "0", "--project-save", project)
    if seed.returncode != 0:
        raise AssertionError("could not build the project file that the open-project action needs:\n%s" % text_of(seed))
    answers = ";".join([FIXTURE_MODEL, FIXTURE_MOTION, project,
                        os.path.join(TMP, "trigger-all-baked.vmd")])
    proc = run_script_probe(*calls,
                            env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1",
                                 "MMDM_FILE_DIALOG_ANSWERS": answers})
    _TRIGGER_ALL_RUN.update({"proc": proc, "blob": text_of(proc), "calls": calls, "triggers": triggers,
                             "project": project,
                             "saved": os.path.join(TMP, "trigger-all-saved.project.json"),
                             "baked": os.path.join(TMP, "trigger-all-baked.vmd")})
    return _TRIGGER_ALL_RUN


class EveryTriggerProducesExactlyOneLogLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = the_trigger_all_run()
        cls.calls = run["calls"]
        cls.triggers = run["triggers"]
        cls.project = run["project"]
        cls.saved = run["saved"]
        cls.baked = run["baked"]
        cls.proc = run["proc"]
        cls.blob = run["blob"]

    def test_every_menu_item_is_green_and_each_writes_exactly_one_line_where_it_belongs(self):
        self.assertEqual(self.proc.returncode, 0,
                         "triggering all menu items must be green (rc=0):\n%s" % self.blob)
        listed = steps(self.proc)
        triggered = [step for step in listed if the_action_of(step) is not None]
        self.assertEqual(len(triggered), len(ACTIONS),
                         "the number of triggered menu items is wrong: %d (expected %d)\n%s"
                         % (len(triggered), len(ACTIONS), self.blob))
        refused = sorted(the_action_of(step) for step in triggered if step["ok"] != "1")
        self.assertEqual(refused, sorted(REFUSED_ON_THIS_FIXTURE),
                         "the menu items that did not conclude green on this session are %r, and only %r may"
                         " (a model with no IK has nothing to derive a constraint from):\n%s"
                         % (refused, sorted(REFUSED_ON_THIS_FIXTURE), self.blob))
        for step in triggered:
            name = the_action_of(step)
            self.assertEqual(step["action"], name,
                             "after the trigger the reported conclusion belongs to a different action"
                             " (this QAction is not wired up): %s" % step)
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
        match = ACTION_COUNT.search(self.proc.stdout)
        self.assertIsNotNone(match, self.blob)
        self.assertEqual(int(match.group("actions")), len(ACTIONS), self.blob)
        self.assertEqual(int(match.group("ops")), len(self.calls), self.blob)
        self.assertEqual(int(match.group("account_lines")) + int(match.group("record_lines")),
                         len(self.calls), self.blob)
        expected_account = sum(account_line_of(step) for step in steps(self.proc))
        self.assertEqual(int(match.group("account_lines")), expected_account, self.blob)

    def test_undo_and_redo_really_walk_the_cursor_over_the_load_time_edit(self):
        opened = one_step(self.proc, 1)
        self.assertEqual(opened["state_fields"]["undo_depth"], "1", opened["raw"])
        self.assertEqual(opened["state_fields"]["undo_cursor"], "1", opened["raw"])
        undone = one_step(self.proc, 2)
        self.assertEqual((undone["ok"], undone["status"]), ("1", "ok"), undone["raw"])
        self.assertEqual(undone["state_fields"]["undo_cursor"], "0", undone["raw"])
        self.assertEqual(undone["state_fields"]["undo_depth"], "1", undone["raw"])
        redone = one_step(self.proc, 3)
        self.assertEqual((redone["ok"], redone["status"]), ("1", "ok"), redone["raw"])
        self.assertEqual(redone["state_fields"]["undo_cursor"], "1", redone["raw"])


class TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_script_probe(trigger_call("mmdm_action_view_preview_real_time"))
        cls.blob = text_of(cls.proc)

    def test_the_verdict_is_the_operators_own_refusal(self):
        step = one_step(self.proc, 0)
        self.assertEqual(step["op"], trigger_label("mmdm_action_view_preview_real_time"), step["raw"])
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"),
                         "with no session this row has to end as a NAMED refusal (that is what the operator's"
                         " own context rule says): %s" % step["raw"])
        self.assertEqual(step["command"], "set_preview", step["raw"])
        self.assertEqual(step["state_fields"]["preview"], "export",
                         "the preview cell moved on a refusal (nothing may be done): %s" % step["raw"])
        assert_one_accounting_line(self, step, account=0,
                                   why="a refusal did nothing to the session, so the one line of this op sits"
                                       " in the front-end record: %s" % step["raw"])


class SessionStateAndUploadBytesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                             "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION,
                             "mmdm.invoke_operator('set_frame', frame=0)",
                             "mmdm.invoke_operator('set_frame', frame=5)",
                             "mmdm.invoke_operator('select_bone', index=3)")
        cls.blob = text_of(cls.proc)

    def test_the_session_cells_are_reported_as_they_are(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)
        opened = one_step(self.proc, 0)
        state = opened["state_fields"]
        self.assertEqual((opened["ok"], opened["status"]), ("1", "ok"), opened["raw"])
        self.assertEqual(state["has_session"], "1", opened["raw"])
        self.assertEqual(state["has_model"], "1", opened["raw"])
        self.assertEqual(state["has_motion"], "0", opened["raw"])
        self.assertEqual(state["model"], FIXTURE_MODEL_NAME, opened["raw"])
        self.assertEqual(state["bones"], str(FIXTURE_BONES), opened["raw"])
        self.assertEqual(state["frame"], "0", opened["raw"])
        self.assertIn(FIXTURE_MODEL, opened["message"], opened["raw"])
        motion = one_step(self.proc, 1)
        state = motion["state_fields"]
        self.assertEqual((motion["ok"], motion["status"]), ("1", "ok"), motion["raw"])
        self.assertEqual(state["has_motion"], "1", motion["raw"])
        self.assertEqual(state["end"], str(FIXTURE_END), motion["raw"])
        self.assertEqual(state["load_end"], str(FIXTURE_END), motion["raw"])
        bone = one_step(self.proc, 4)
        state = bone["state_fields"]
        self.assertEqual((bone["ok"], bone["status"]), ("1", "ok"), bone["raw"])
        self.assertEqual(state["selected_bone"], "3", bone["raw"])
        self.assertNotEqual(state["selected_name"], "", bone["raw"])
        self.assertIn(state["selected_name"], bone["message"], bone["raw"])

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
        checked = 0
        for step in steps(self.proc):
            if step["upload"] == "-":
                continue
            checked += 1
            self.assertEqual(step["viewport"], step["upload"],
                             "the bytes the widget wants to upload and the bytes in the conclusion are not the same batch: %s" % step["raw"])
        self.assertGreaterEqual(checked, 4, "not one op reported the bytes to upload:\n%s" % self.blob)

    def test_the_real_character_and_the_real_motion_move_the_picture(self):
        model = repo_relative(gt.require_miku())
        motion = repo_relative(gt.require_lamb())
        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % model,
                         "mmdm.invoke_operator('open_motion', path=%r)" % motion,
                         "mmdm.invoke_operator('set_frame', frame=0)",
                         "mmdm.invoke_operator('set_frame', frame=10)")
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
    def test_a_model_or_a_motion_that_does_not_exist_is_named_and_leaves_the_previous_session_alone(self):
        missing_model = "assets/fixtures/no-such-model-anywhere.pmx"
        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                         "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION,
                         "mmdm.invoke_operator('select_bone', index=3)",
                         "mmdm.invoke_operator('open_model', path=%r)" % missing_model)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "a model that cannot be opened must give a non-zero rc:\n%s" % blob)
        self.assertIn(missing_model, blob, "the error must name that path:\n%s" % blob)
        last = steps(proc)[-1]
        self.assertEqual(last["ok"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["has_model"], "1", last["raw"])
        self.assertEqual(last["state_fields"]["model"], FIXTURE_MODEL_NAME, last["raw"])
        self.assertEqual(last["state_fields"]["selected_bone"], "3", last["raw"])

        missing_motion = "assets/fixtures/no-such-motion-anywhere.vmd"
        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                         "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION,
                         "mmdm.invoke_operator('open_motion', path=%r)" % missing_motion)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn(missing_motion, blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["state_fields"]["has_motion"], "1",
                         "the previous session (the one carrying the motion) must be left exactly as it was: %s" % last["raw"])
        self.assertEqual(last["state_fields"]["end"], str(FIXTURE_END), last["raw"])

    def test_a_request_that_cannot_run_is_refused_by_name_and_moves_nothing(self):
        proc = run_script_probe("mmdm.invoke_operator('set_frame', frame=10)")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "without a model, frame:10 must give a non-zero rc:\n%s" % blob)
        self.assertIn("frame=10", blob, blob)
        step = steps(proc)[-1]
        self.assertEqual(step["command"], "set_frame", step["raw"])
        self.assertEqual(step["state_fields"]["has_session"], "0", blob)

        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                         "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION,
                         "mmdm.invoke_operator('set_frame', frame=%d)" % (FIXTURE_END + 1))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["ok"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["frame"], "0", "an out-of-range scrub moved the cursor: %s" % last["raw"])

        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                         "mmdm.invoke_operator('select_bone', index=%d)" % (FIXTURE_BONES + 5))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["selected_bone"], "-1", blob)

        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                         "mmdm.invoke_operator('undo')")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["state_fields"]["undo_depth"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["undo_cursor"], "0", last["raw"])


class FileDialogInjectionTest(unittest.TestCase):
    #   一个空路径就是"打开那个对话框"（就是 open_model 收到一个空 path 这件事）
    def test_the_dialog_only_ever_runs_off_an_injected_answer(self):
        proc = run_script_probe("mmdm.invoke_operator('open_model', path='')",
                         "mmdm.invoke_operator('open_motion', path='')",
                         "mmdm.invoke_operator('set_frame', frame=0)",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(one_step(proc, 0)["state_fields"]["model"], FIXTURE_MODEL_NAME, blob)
        self.assertEqual(one_step(proc, 1)["state_fields"]["has_motion"], "1", blob)
        for step in steps(proc):
            self.assertEqual(step["account_delta"], "1", step["raw"])
            self.assertEqual(step["record_delta"], "0", step["raw"])

        proc = run_script_probe("mmdm.invoke_operator('open_model', path='')",
                         env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "an empty queue must be a **refusal** (non-zero rc):\n%s" % blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0", blob)

        proc = run_script_probe("mmdm.invoke_operator('open_model', path='')")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", blob,
                      "without an injection it must **name** that injection channel (headless, QFileDialog would wait forever):\n%s" % blob)


class TheScriptIsOneRepeatableParameterTest(unittest.TestCase):

    def test_the_ops_run_in_the_order_they_were_given_and_a_repeated_op_runs_again(self):
        ops = ("mmdm_action_new_project", "mmdm_action_view_viewport",
               "mmdm_action_view_timeline", "mmdm_action_view_panels")
        proc = run_script_probe(*[trigger_call(name) for name in ops])
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertNotIn("[FAIL]", blob)
        lines = steps(proc)
        self.assertEqual([step["op"] for step in lines], [trigger_label(name) for name in ops],
                         "the order/content of the [STEP] lines differs from the ops the script gave: %s" % blob)
        self.assertEqual([int(step["index"]) for step in lines], list(range(len(ops))),
                         "the op numbers are not consecutive starting at 0: %s" % blob)
        ops = ("mmdm_action_view_viewport", "mmdm_action_view_timeline",
               "mmdm_action_view_viewport")
        proc = run_script_probe(*[trigger_call(name) for name in ops])
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        lines = steps(proc)
        self.assertEqual([step["op"] for step in lines], [trigger_label(name) for name in ops], blob)
        self.assertEqual(len(lines), 3, blob)

    def test_a_parameter_that_is_not_declared_repeatable_is_refused_when_given_twice(self):
        proc = run_raw("python", "--script", script_file(["mmdm.invoke_operator('undo')"]),
                       "--profile", "none", "--profile", "stable")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--profile", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)


class TheRetiredSpellingsAndTheOtherFamiliesParametersTest(unittest.TestCase):
    #   这一族判什么：参数面那一层只收它自己的名字——退役的旧拼写、别的族的参数、以及"多给一个"都要
    #   以拒绝收尾（rc=2、点名那个名字、stdout 一个字都没有），而这一条入口唯一那条输入要被点名。
    #   它判不了的：旧的那个 argv 解析器与它的请求结构是否还留在源码里（见本模块末尾的迁移说明）。

    PROBE_ENTRY = "python"
    RETIRED = ("--window-probe", "--window-op", "--window-shot")

    def test_every_name_this_family_does_not_declare_is_refused_by_name(self):
        for spelling in self.RETIRED:
            with self.subTest(refused=spelling):
                proc = run_raw(spelling, "trigger:mmdm_action_new_project")
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2,
                                 "the old spelling %r is still accepted: %s" % (spelling, blob))
                self.assertIn(spelling, blob, blob)
        refused = run_raw(self.PROBE_ENTRY, "--op", "trigger:mmdm_action_new_project")
        blob = (refused.stdout or "") + (refused.stderr or "")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        self.assertIn("--op", blob, "the refusal does not name the input it was given: %s" % blob)
        self.assertIn("--script", blob, "the refusal does not name the input this entry takes: %s" % blob)
        self.assertEqual(refused.stdout, "", refused.stdout)
        proc = run_raw(self.PROBE_ENTRY, "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--smoke-test", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)
        self.assertNotIn("[STEP]", blob, "a refusal means nothing at all happened:\n%s" % blob)
        needy = run_raw(self.PROBE_ENTRY)
        blob = text_of(needy)
        self.assertEqual(needy.returncode, 2, blob)
        self.assertIn("--script", blob, "the entry has to name the one input it needs: %s" % blob)
        self.assertEqual(needy.stdout, "", needy.stdout)


#   原来这里住着四件只对源码文本成立的形状判据：窗口那一处会话交接的"只有一处"（HAND_OVER_CRITERION /
#   HAND_OVER_FUNCTION / one_place_problems）、它的调用者名单、控制端口那一处转发，以及把 src/gui 与
#   src/control 全树读进来做的那张对账。它们判的是源码逐字的写法（函数名、几处调用、某一句条件长什么样）。
#   判不了：今天没有判据读得了"这个窗口只有一处把会话交给视口"——产品的自报里没有这一格。
#   现在由谁拦：窗口到视口的那一次交接的行为面在 test_56 / test_110 / test_117（产品的读数与像素）；
#   "只有一处"这一形状的链接期形式（哪一份符号被谁链）属票 10 那一族，它要单独立一条带理由的决定
#   （ADR-0045 的替代次序：产品读数 > 器械/编译期/链接期 > 产品新开关 > 删掉）。


if __name__ == "__main__":
    unittest.main(verbosity=2)
