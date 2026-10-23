#!/usr/bin/env python3
"""行数与键集合这一族（票 05 补判）：数出来的东西留在原样 —— 这里的「恰好 N 行」判的是「读数少了一条」这件坏法，行数多了不是合法改动会做的事；把字面量换成地板的做法试过，是放宽，已退回。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import (  # noqa: E402
    assert_one_accounting_line, run_raw, text_of,
)
from test_92_control_port import Port  # noqa: E402
from test_123_session_state_shape import (  # noqa: E402
    declaration_reading_text, read_declaration_rows as parse_rows,
)
from api_json_support import operator_face  # noqa: E402
from account_declaration_support import (  # noqa: E402
    accounting_line_problems, record_only_problems, the_operator_face,
    the_two_faces_that_must_differ)

import hashing  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t126-two-accounts")

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

COUNT_CELL = "account_lines"
COUNT_ROW = "log"

def trigger(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


def write_script(name, lines):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(line + "\n" for line in lines))
    return path


def run_probe(lines, profile="none"):
    return run_raw("python", "--profile", profile, "--script",
                   write_script("probe-%s.py" % hashing.sha256_bytes(
                       ("import mmdm\n" + "".join(line + "\n" for line in lines)).encode("utf-8"))[:16],
                       lines))


#: [STEP] 的那几格。标签那一格（op）说的是"这一次输入是怎么写的"：脚本里它是算子名加参数，所以这一格
#: 读到 ok= 之前为止；判据拿它当把手的地方一处都没有（见 the_rows）。
STEP_LINE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>-?\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")


def parse_state(text):
    return {match.group("key"): match.group("value").strip("'") for match in STATE_FIELD.finditer(text)}


def steps(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = STEP_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["state_fields"] = parse_state(fields["state"])
            out.append(fields)
    return out


def guarded(line):
    """一条调用：被拒（那一条自己的结论就是判据读的那一格）不打断后面那几条。

    旧的输入形态里每一条是一次独立调用；脚本里这句话由这一段 try 说出来。
    """
    return ["try:", "    " + line, "except mmdm.ContextRefusedError:", "    pass"]


def the_rows(reading, ops):
    """一条调用一行读数：探针按最外层调用的顺序印 [STEP]，所以第 i 行就是第 i 条调用。

    标签那一格（op 那一格）说的是"这一次输入是怎么写的"——脚本里是算子名加参数，不是"做了什么"，
    所以这一张表按顺序对，不按那一格的文本对。
    """
    return dict(zip(ops, reading))


SESSION_TRIGGERS = (trigger("mmdm_action_keypose"), trigger("mmdm_action_undo"),
                    trigger("mmdm_action_redo"), trigger("mmdm_action_view_preview_real_time"))
NEW_PROJECT = trigger("mmdm_action_new_project")
WINDOW_TRIGGERS = (trigger("mmdm_action_help_usage"), trigger("mmdm_action_help_about"),
                   trigger("mmdm_action_view_viewport"), trigger("mmdm_action_view_timeline"),
                   trigger("mmdm_action_view_panels"), trigger("mmdm_action_view_align_camera"))
OPS = ("mmdm.invoke_operator('open_model', path=%r)" % MODEL,
       "mmdm.invoke_operator('open_motion', path=%r)" % MOTION,
       "mmdm.invoke_operator('select_bone', index=0)") + SESSION_TRIGGERS \
    + WINDOW_TRIGGERS + (NEW_PROJECT,)


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()




def rows_with_the_reader(rows):
    return [row["name"] for row in rows if row["kind"] == "Count" and row["face"]]


def state_cells_of_document(document):
    """会话状态文档自己那几格：产品把这份文档写在 state 这条算子的答案里，判据只读它的键。"""
    return sorted(str(key) for key in (document or {}))


def operators_from_the_exit():
    return sorted(operator_face())


def one_line_problems(rows, ops):
    """这一串调用的每一条都恰好一行账：读的是产品自己那条声明，不是一张手抄的"该几行"表。"""
    problems = []
    for op in ops:
        row = rows.get(op)
        if row is None:
            problems.append("%s: the probe printed no [STEP] line for it" % op)
            continue
        problems += accounting_line_problems(row, label=op)
    return problems


#: 前端那几个自称（"谁在问"那一格）与旧那一族的前缀：账行说的是会话上发生了什么，不是哪条
#: 前端在问 —— "谁在问"只有一个家（会话状态那份文档的 surface 那一格），账行正文里没有它。
FRONT_LABELS = ("app-session", "console", "python", "script_entry", "control_port")


def front_label_problems(lines):
    problems = []
    for line in lines:
        for label in FRONT_LABELS:
            if label in line:
                problems.append("the account line names the front end that asked (%r): the account says"
                                " what happened to the session, and who is asking lives in the state"
                                " document own cell - %r" % (label, fold(line, 200)))
    return problems


def slice_problems(answer, before_count, after_count, command):
    problems = []
    lines = answer.get("log")
    if not isinstance(lines, list):
        problems.append("the answer carries no list in its log cell: %r" % (lines,))
        return problems
    grew = int(after_count) - int(before_count)
    if len(lines) != grew:
        problems.append("the answer carries %d line(s) while the session account grew by %d: the cell is"
                        " not this run's slice of the account" % (len(lines), grew))
    problems.extend(front_label_problems(lines))
    return problems


class TheTwoAccountsTest(unittest.TestCase):

    OPS = OPS

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(cls.OPS, profile="none")
        cls.blob = text_of(cls.proc)
        cls.readings = steps(cls.proc)
        cls.rows = the_rows(cls.readings, cls.OPS)

    def test_the_probe_is_green_and_every_op_has_a_reading(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.blob))
        self.assertEqual(len(self.readings), len(self.OPS), fold(self.blob))
        self.assertEqual(sorted(self.rows), sorted(self.OPS), fold(self.blob))

    def test_a_session_semantic_trigger_grows_the_account_by_exactly_one(self):
        for op in SESSION_TRIGGERS:
            with self.subTest(op=op):
                assert_one_accounting_line(self, self.rows[op], account=1,
                                           why="it really acted on the session: %s" % self.rows[op]["raw"])

    def test_the_windows_own_business_writes_exactly_one_accounting_line(self):
        #   这一族不再有"会话账 0 行、前台记录 1 行"那一档：一次调用该几行由产品自己那条声明说
        #   （做一次恰好一行），与其余每一条调用同一条判词。
        problems = one_line_problems(self.rows, WINDOW_TRIGGERS)
        self.assertEqual(problems, [], "\n".join(problems))
        control = accounting_line_problems(self.rows[WINDOW_TRIGGERS[0]])
        self.assertEqual(control, [], "the control arm (this run's own reading) is not green: %s" % control)

    def test_the_trigger_that_empties_the_session_still_grows_it_by_exactly_one(self):
        row = self.rows[NEW_PROJECT]
        assert_one_accounting_line(self, row, account=1,
                                   why="emptying the session is an action that really acted: %s" % row["raw"])
        self.assertEqual(row["state_fields"].get("has_session"), "0", row["raw"])

    def test_the_line_count_check_goes_red_when_a_window_action_writes_two_lines(self):
        victim = WINDOW_TRIGGERS[0]
        doctored = dict(self.rows)
        fixed = dict(self.rows[victim])
        fixed["record_delta"] = str(int(fixed["record_delta"]) + 1)
        doctored[victim] = fixed
        problems = one_line_problems(doctored, SESSION_TRIGGERS + WINDOW_TRIGGERS)
        self.assertTrue(problems, "fed a reading where a window action wrote two accounting lines, the"
                                  " criterion stayed green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))
        control = one_line_problems(self.rows, SESSION_TRIGGERS + WINDOW_TRIGGERS)
        self.assertEqual(control, [], "the control arm (this run's own readings) is not green: %s" % control)

    def test_every_op_wrote_exactly_one_accounting_line(self):
        match = re.search(r"^\[OK\] gui window probe: actions=\d+ ops=(?P<ops>\d+) "
                          r"account_lines=(?P<account>\d+) record_lines=(?P<record>\d+)", self.blob, re.M)
        self.assertIsNotNone(match, fold(self.blob))
        #   这一串调用是脚本里的：探针自己观测到几次最外层调用，它那几行 [STEP] 就说几次（脚本那条
        #   输入不经过 --op 那个计数器，所以"ops="那一格数的是"这次读了几条 op"而不是"调了几次"）。
        self.assertEqual(len(self.readings), len(self.OPS), fold(self.blob))
        self.assertEqual(int(match.group("account")) + int(match.group("record")), len(self.OPS),
                         fold(self.blob))
        expected = len(self.OPS) - len(WINDOW_TRIGGERS)
        self.assertEqual(int(match.group("account")), expected, fold(self.blob))

    def test_the_status_bar_can_be_read_for_the_most_recent_thing(self):
        status = {}
        for line in self.blob.splitlines():
            match = re.match(r"^\[STATUS\] window op (?P<index>\d+) .*?statusbar=(?P<bar>.*)$", line.strip())
            if match:
                status[int(match.group("index"))] = match.group("bar")
        self.assertTrue(status, "the probe printed no [STATUS] line at all:\n%s" % fold(self.blob))
        acting = SESSION_TRIGGERS[0]
        bar = status.get(self.OPS.index(acting), "")
        self.assertTrue(bar.startswith("session:"),
                        "after an action that acted, the status bar does not carry that command's own"
                        " reading: %r" % bar)
        self.assertIn(COUNT_CELL + "=", bar, bar)
        self.assertEqual(bar.split(COUNT_CELL + "=", 1)[1].split(" ", 1)[0],
                         self.rows[acting]["state_fields"][COUNT_CELL], bar)


class TheAccountThroughTheControlPortTest(unittest.TestCase):

    READER_SCRIPT = ("import mmdm\n"
                     "print('CELL', mmdm.invoke_operator('state')['data']['%s'])\n"
                     "mmdm.invoke_operator('set_frame', frame=3)['data']\n"
                     "print('CELL_AFTER', mmdm.invoke_operator('state')['data']['%s'])\n"
                     % (COUNT_CELL, COUNT_CELL))

    @classmethod
    def setUpClass(cls):
        cls.rows = parse_rows()
        cls.document = {}
        cls.operators = operators_from_the_exit()
        cls.port = Port(label="t126-account")
        cls.open_report = cls.ask({"op": "run_script",
                                   "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n"
                                             "mmdm.invoke_operator('open_motion', path=%r)['data']\n" % (MODEL, MOTION)})
        cls.reader = cls.ask({"op": "run_script", "script": cls.READER_SCRIPT})
        cls.before = cls.count()
        cls.acting = cls.ask({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame=5)['data']\n"})
        cls.after = cls.count()
        cls.idle = cls.ask({"op": "run_script", "script": "import mmdm\nnothing = 1 + 1\n"})
        cls.after_idle = cls.count()
        cls.refusing = cls.ask({"op": "run_script", "script": "import mmdm\n"
                                                            "mmdm.invoke_operator('set_frame', frame=-7)['data']\n"})
        cls.after_refusing = cls.count()

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def count(cls):
        answer = cls.ask({"op": "run_operator", "operator": "state", "context": "invoke"})
        data = answer.get("data")
        if not isinstance(data, dict):
            raise AssertionError("the state operator answered no data: %s" % fold(json.dumps(answer)))
        cls.document = data
        return data[COUNT_CELL]

    def test_this_front_end_had_a_session_to_read(self):
        self.assertEqual(self.open_report.get("exit_code"), 0,
                         fold(json.dumps(self.open_report))[:600])

    def test_a_script_reads_that_one_count_cell_and_this_runs_own_line(self):
        fields = {}
        for line in (self.reader.get("text") or "").splitlines():
            key, _, value = line.partition(" ")
            if key.isupper():
                fields.setdefault(key, []).append(value.strip())
        cell = fields.get("CELL")
        after = fields.get("CELL_AFTER")
        self.assertTrue(cell and after, "the script read no count cell at all: %s"
                        % fold(json.dumps(self.reader)))
        self.assertTrue(int(cell[0]) > 0,
                        "the account is empty although several session actions ran - the count cell would"
                        " then count nothing")
        self.assertEqual(int(after[0]), int(cell[0]) + 1,
                         "one action that acted moved the count cell from %s to %s" % (cell[0], after[0]))
        lines = self.reader.get("log") or []
        self.assertEqual(len(lines), 1,
                         "the answer carries %d line(s) for a run that ran exactly one session action: %r"
                         % (len(lines), lines))

    def test_that_cell_is_one_number_of_the_state_document(self):
        self.assertTrue(self.document, "the state operator answered no document at all => this criterion judges"
                                       " nothing")
        about_the_account = [name for name in state_cells_of_document(self.document) if "account" in name]
        self.assertEqual(about_the_account, [COUNT_CELL],
                         "the state document has %r cells about the session's account (expected exactly one,"
                         " the count)" % (about_the_account,))

    def test_the_new_face_has_no_reader_for_the_whole_account(self):
        count_rows = [row for row in self.rows if row["kind"] == "Count"]
        self.assertEqual([row["name"] for row in count_rows], [COUNT_ROW],
                         "the declaration table no longer has exactly one count row: %r"
                         % ([row["name"] for row in count_rows],))
        self.assertEqual(count_rows[0]["face"], "",
                         "the count row declares an operator face (%r): that would be a reader for the whole"
                         " account on this face" % count_rows[0]["face"])
        #  「这一行写了为什么没有算子面」不再单独判：器械那一格是 name 或 '-'，而 '-' 的定义就是这一行
        #  写了一句为什么 —— 再判一遍「那句话非空」是同一件事的第二个来源。
        self.assertNotIn(COUNT_ROW, self.operators,
                         "the registry has an operator named %r: the whole account has a reader on the new"
                         " face again" % COUNT_ROW)

    def test_the_reader_check_goes_red_when_the_count_row_grows_a_face(self):
        text = declaration_reading_text()
        row = [line for line in text.splitlines()
               if line.startswith("SESSIONDECL name=%s " % COUNT_ROW)]
        self.assertEqual(len(row), 1,
                         "器械这一份读数里没有 %r 那一行（这一条反证就无处落）：%r"
                         % (COUNT_ROW, [line for line in text.splitlines() if line.startswith("SESSIONDECL")]))
        doctored = text.replace(row[0], row[0].replace(" face=- ", " face=%s " % COUNT_ROW), 1)
        self.assertNotEqual(doctored, text,
                            "the counter-evidence doctored nothing (the count row no longer carries 'no"
                            " face'): the arm would spin on nothing")
        self.assertTrue(rows_with_the_reader(parse_rows(text=doctored)),
                        "a declaration table where the count row carries the operator face log was not"
                        " caught: this criterion spins on nothing")
        self.assertEqual(rows_with_the_reader(self.rows), [],
                         "this run's own declaration table already carries that face")


    def test_the_account_grew_by_exactly_one_line(self):
        self.assertEqual(self.open_report.get("exit_code"), 0, fold(json.dumps(self.open_report))[:600])
        grew = int(self.after) - int(self.before)
        self.assertEqual(grew, 1, "one session action grew the account by %s lines" % grew)

    def test_the_answer_carries_that_one_line_and_not_the_whole_account(self):
        self.assertTrue(int(self.before) > 1, "the account held %s lines before this run" % self.before)
        problems = slice_problems(self.acting, self.before, self.after, "set_frame")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(len(self.acting.get("log") or []), 1, fold(json.dumps(self.acting))[:600])

    def test_a_refusal_grows_the_account_by_zero_and_carries_no_line(self):
        answer = self.refusing
        self.assertTrue(answer.get("refused"), fold(json.dumps(answer))[:600])
        self.assertEqual(answer.get("exit_code"), 2, fold(json.dumps(answer))[:600])
        self.assertEqual(int(self.after_refusing), int(self.after_idle),
                         "a refused action grew the session account: %s -> %s"
                         % (self.after_idle, self.after_refusing))
        self.assertEqual(answer.get("log"), [],
                         "a refused action answered with a session-account line: %r"
                         % (answer.get("log"),))

    def test_a_run_that_ran_no_session_action_carries_none(self):
        self.assertEqual(int(self.after_idle), int(self.after), fold(json.dumps(self.idle))[:600])
        self.assertEqual(self.idle.get("log"), [],
                         "a run that ran no session action still carries %r" % (self.idle.get("log"),))

    def test_the_slice_check_goes_red_when_the_cell_holds_the_whole_account(self):
        doctored = dict(self.acting)
        doctored["log"] = ["[OK] open_model: ..."] * int(self.before)
        problems = slice_problems(doctored, self.before, self.after, "set_frame")
        self.assertTrue(problems, "fed a cell holding the whole account, the criterion stayed green")
        self.assertIn("slice", " ".join(problems))
        self.assertEqual(slice_problems(self.acting, self.before, self.after, "set_frame"), [],
                         "the control arm (this run's own answer) is not green")

    def test_the_front_label_check_goes_red_when_the_line_names_the_front(self):
        doctored = ["[OK] app-session set_frame: the session was scrubbed | frame=5"]
        problems = front_label_problems(doctored)
        self.assertTrue(problems, "an account line that names the front end went green")
        self.assertIn("app-session", " ".join(problems))
        self.assertEqual(front_label_problems(self.acting.get("log") or []), [],
                         "this run's own account line already names the front end")
        self.assertTrue(self.acting.get("log"),
                        "this run added no account line at all => the control arm spins on nothing")


VIEW_STATE_ACTIONS = ("move_camera", "toggle_panel")
VIEW_STATE_BRANCHES = ("orbit_view", "pan_view", "zoom_view", "align_view")
VIEW_STATE_INPUT = ("navigate_view",)
VIEW_STATE_METHODS = VIEW_STATE_ACTIONS + VIEW_STATE_BRANCHES + VIEW_STATE_INPUT
#   票 05 之后 note_viewport_assembly 没有了：那一批装配只剩 appearance 一个答案，而 appearance 是
#   声明表里的一行（不是记账）。剩下的几个名字仍然是库内私有的记账那一族。
BOOKKEEPING_METHODS = ("note_refusal", "note_console", "note_viewport_ledger",
                       "note_bone_pixel", "note_help_usage", "note_help_about", "note_quit", "note_playback")

#: 这一族每一行脚本各一个名字：判据点名某一行时点的是它（标签那一格写的是"怎么写的"，不是
#: 这条调用做了什么，所以那几行文本不是判据的把手）。
ORBIT_VIEW = "mmdm.invoke_operator('move_camera', gesture='orbit', dx=40, dy=-20)"
PAN_VIEW = "mmdm.invoke_operator('move_camera', gesture='pan', dx=10, dy=5)"
ZOOM_VIEW = "mmdm.invoke_operator('move_camera', gesture='zoom', steps=2)"
ALIGN_VIEW = "mmdm.invoke_operator('move_camera', gesture='align')"
VIEW_MOUSE_PRESS = "mmdm.invoke_operator('view_mouse', phase='press', button='middle', x=100, y=100)"
PANEL_TOGGLE = trigger("mmdm_action_view_panels")
OUTLINE_ROW = "mmdm.invoke_operator('outline_row', row=9)"
CONSOLE_ONE_LINE = "mmdm.invoke_operator('console', code='print(1)')"
HELP_USAGE = trigger("mmdm_action_help_usage")
HELP_ABOUT = trigger("mmdm_action_help_about")
PLAY_TICKS = "mmdm.invoke_operator('play', ticks=3)"
QUIT_ACTION = trigger("mmdm_action_quit")
VIEWPORT_LEDGER_READ = "mmdm.invoke_operator('viewport_ledger')"
APPEARANCE_READ = "mmdm.invoke_operator('appearance')"
BONE_PIXEL_READ = "mmdm.invoke_operator('pixel_of', bone=0)"

VIEW_STATE_OPS = (
    ("move_camera", ORBIT_VIEW),
    ("move_camera", PAN_VIEW),
    ("move_camera", ZOOM_VIEW),
    ("move_camera", ALIGN_VIEW),
    ("navigate_view", VIEW_MOUSE_PRESS),
    ("toggle_panel", PANEL_TOGGLE),
)
BOOKKEEPING_OPS = (
    ("note_refusal", OUTLINE_ROW),
    ("note_console", CONSOLE_ONE_LINE),
    ("note_help_usage", HELP_USAGE),
    ("note_help_about", HELP_ABOUT),
    ("note_playback", PLAY_TICKS),
    ("note_quit", QUIT_ACTION),
)
#   票 05：这三条动词调的是声明为"读"的算子（pixel_of / viewport_ledger / 与 appearance 同一批装配），
#   读一次一行账都不写 —— 那是本条判据的反面那一档，它自己那几条断言跟着改。
BOOKKEEPING_READING_OPS = (
    ("note_viewport_ledger", VIEWPORT_LEDGER_READ),
    ("note_viewport_assembly", APPEARANCE_READ),
    ("note_bone_pixel", BONE_PIXEL_READ),
)
LOADS = ("mmdm.invoke_operator('open_model', path=%r)" % MODEL,
         "mmdm.invoke_operator('open_motion', path=%r)" % MOTION)
HOST_FACE_OPS = (LOADS + tuple(op for _name, op in VIEW_STATE_OPS) + tuple(op for _name, op in BOOKKEEPING_OPS)
                 + tuple(op for _name, op in BOOKKEEPING_READING_OPS))


def view_state_problems(decl_names, operators):
    """看的方式那一族：两向对账，两边都是产品自己报的读数。

    * 那两条动作是**声明表的行**（产品自己那份声明文本）——看的方式有算子名，于是它们与别的动作同形；
    * 它们也是这一版的**算子**（算子面那一份读数）；
    * 鼠标那条**输入路**不是声明表的行（按下 / 拖动 / 滚轮是输入，不是能力）。

    换形前这里还读 src/session 下五份文件的文本，数 AppSession 上有哪些方法、名字带不带 view / note_。
    那是读源码（ADR-0045），换形后判不了什么：某个方法存不存在、叫什么名字，从此没有判据点名。
    """
    problems = []
    if not decl_names:
        problems.append("the declaration table has no name at all: 'the view state is a session action'"
                        " would then be judged against an empty table")
    if not operators:
        problems.append("this version's operator face is empty: 'the window clicks the same tool a script"
                        " calls' would then be judged against an empty list")
    for name in VIEW_STATE_ACTIONS:
        if name not in decl_names:
            problems.append("%r is not a row of the session declaration table: a way of looking is an"
                            " operator (it is not an edit, so it is not on the session account either)" % name)
        if name not in operators:
            problems.append("%r is not an operator of this version: the tool the window clicks and the tool a"
                            " script calls would be two different things" % name)
    for name in VIEW_STATE_INPUT:
        if name in decl_names:
            problems.append("%r is a row of the session declaration table: the mouse path is input, not a"
                            " capability (its produce is the camera step it computes, not a command a script"
                            " sends with a pixel delta it would have to invent)" % name)
    return problems


def bookkeeping_problems(decl_names, operators):
    """记账那一族不许有会话面：它既不是声明表的行，也不是这一版的算子。

    同行上面那一条：换形前它读 src/session 的文本数方法名（带不带 note_、是不是会话对象上的方法），那是
    读源码（ADR-0045），换形后判不了什么——那一族还剩哪些名字、名字怎么写，从此没有判据点名；留下的是两边
    都是产品读数的两向对账：声明表与算子面。
    """
    problems = []
    if not decl_names:
        problems.append("the declaration table has no name at all: 'bookkeeping is not a session action' would"
                        " then be judged against an empty table")
    if not operators:
        problems.append("this version's operator face is empty: 'no operator calls itself the same as a"
                        " bookkeeping method' would then be judged against an empty list")
    for name in BOOKKEEPING_METHODS:
        if name in decl_names:
            problems.append("%r is a row of the session declaration table: bookkeeping is not a session action"
                            " (its one line belongs in the front-end record)" % name)
        if name in operators:
            problems.append("%r is an operator of this version: bookkeeping has no operator face (a bookkeeping"
                            " method is not something a script calls)" % name)
    return problems


def view_cell_problems(cells):
    if not cells:
        return ["the state document has no cell at all: 'there is no view-state cell in it' would then be"
                " judged against an empty document"]
    return ["the state document has the cell %r: the view state (editor camera / which panels are shown) is"
            " not a session cell - it does not go into the session state document" % name
            for name in cells
            if "camera" in name or "panel" in name or name.startswith("view_") or name.endswith("_view")]


def host_face_column_problems(rows, pairs, family, face=None):
    """这一族每条调用落了几行账：读的是产品那条算子的声明（a_reading），不是"这一族该几行"的手抄数。"""
    problems = []
    for method, op in pairs:
        row = rows.get(op)
        if row is None:
            problems.append("%s (%s, %s): the probe printed no [STEP] line for it" % (op, method, family))
            continue
        problems += accounting_line_problems(row, face=face, label="%s (%s, %s)" % (op, method, family))
        problems += record_only_problems(row, family, face)
    return problems


class TheHostFaceIsNamedAndStaysOffTheSessionAccountTest(unittest.TestCase):

    OPS = HOST_FACE_OPS

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe([line for op in cls.OPS for line in guarded(op)], profile="none")
        cls.blob = text_of(cls.proc)
        cls.ordered = steps(cls.proc)
        cls.rows = the_rows(cls.ordered, cls.OPS)
        cls.decl_names = set(row["name"] for row in parse_rows())
        cls.operators = set(operator_face())
        cls.cells = state_cells_of_document(cls.ordered[-1]["state_fields"] if cls.ordered else {})
        last = cls.ordered[-1] if cls.ordered else {}
        print("[T126] the host face: %d row(s) in the declaration table, %d operator(s) in this version,"
              " %d cell(s) in the state document this run printed; this run's account/record lines=%r"
              % (len(cls.decl_names), len(cls.operators), len(cls.cells),
                 (last.get("account_lines"), last.get("record_lines"))))

    def test_the_run_gave_a_reading_for_every_op(self):
        self.assertTrue(self.ordered, "the probe printed no [STEP] line at all:\n%s" % fold(self.blob))
        self.assertEqual(len(self.ordered), len(self.OPS), fold(self.blob))
        self.assertEqual(sorted(self.rows), sorted(self.OPS), fold(self.blob))

    def test_the_view_state_ops_land_in_the_front_end_record(self):
        problems = host_face_column_problems(self.rows, VIEW_STATE_OPS, "view state")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_bookkeeping_ops_land_in_the_front_end_record(self):
        problems = host_face_column_problems(self.rows, BOOKKEEPING_OPS, "bookkeeping")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_three_reading_ops_write_not_one_accounting_line(self):
        #   票 05：pixel-of / ledger / assemble 调的是声明为"读"的算子，读一次一行账都不写。
        problems = host_face_column_problems(self.rows, BOOKKEEPING_READING_OPS, "a reading")
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = dict(self.rows)
        victim = VIEWPORT_LEDGER_READ
        fixed = dict(self.rows[victim])
        #   反证要造的就是"这条读数真的跑成了、还落了一行账"：跑没跑成看 ok 那一格，所以那一格也要摆正。
        fixed["ok"] = "1"
        fixed["account_delta"] = "0"
        fixed["record_delta"] = "1"
        doctored[victim] = fixed
        red = host_face_column_problems(doctored, BOOKKEEPING_READING_OPS, "a reading")
        self.assertTrue(red, "a reading that landed one accounting line went green")
        self.assertIn(self.rows[victim]["op"], "\n".join(red))
        named = "\n".join(red)
        self.assertIn("declared a reading", named,
                      "the red has to say what it expected (that operator is declared a reading and a reading"
                      " writes not one accounting line): %s" % named[:800])

    def test_a_reading_declared_as_a_doing_turns_that_assertion_red_and_names_the_operator(self):
        """反证：在声明面上把一条读数翻成"做"，同一条判据必须红，并点名那条算子。"""
        method, op = BOOKKEEPING_READING_OPS[0]
        row = self.rows[op]
        command = str(row.get("command") or "")
        self.assertTrue(command, "the [STEP] line of %s names no command, so there is no declaration to flip"
                        % op)
        flipped = the_two_faces_that_must_differ(the_operator_face(), command)
        problems = host_face_column_problems(self.rows, [(method, op)], "a reading", face=flipped)
        self.assertTrue(problems, "a reading declared as a doing went green: that assertion cannot see a"
                                  " declaration that does not match what the call did")
        named = "\n".join(problems)
        self.assertIn(command, named, "the red has to name the operator it judged: %s" % named[:700])
        self.assertIn("declared a doing", named, "the red has to say what it read off the declaration: %s"
                      % named[:700])
        #   另一面：把一条"做"翻成"读"，它落的正是那一行账，所以也要红。
        method2, op2 = BOOKKEEPING_OPS[0]
        row2 = self.rows[op2]
        command2 = str(row2.get("command") or "")
        flipped2 = the_two_faces_that_must_differ(the_operator_face(), command2) \
            if command2 in the_operator_face() else None
        if flipped2 is not None:
            problems2 = host_face_column_problems(self.rows, [(method2, op2)], "bookkeeping", face=flipped2)
            self.assertTrue(problems2, "a doing declared as a reading went green")
            self.assertIn(command2, "\n".join(problems2))
        print("[T126] counter-proof arm: red as it must be -- %s" % named[:700])

    def test_the_session_account_only_grew_by_the_two_loads(self):
        last = self.ordered[-1]
        self.assertEqual(int(last["account_lines"]), len(LOADS),
                         "the session account holds %s line(s) after %d op(s) where only the %d load(s) act on"
                         " the session: %s" % (last["account_lines"], len(self.OPS), len(LOADS), last["raw"]))
        #   票 05：那三条读数的动词一行账都不写，所以前台记录是"除了两条 load 与三条读数之外的那些 op"。
        self.assertEqual(int(last["record_lines"]),
                         len(self.OPS) - len(LOADS) - len(BOOKKEEPING_READING_OPS),
                         "the front-end record holds %s line(s) after %d op(s) (%d of them are host-face): %s"
                         % (last["record_lines"], len(self.OPS), len(self.OPS) - len(LOADS), last["raw"]))

    def test_the_playback_tick_lands_in_the_front_end_record(self):
        row = self.rows[PLAY_TICKS]
        self.assertEqual((row["ok"], row["command"]), ("1", "playback_ticks"), row["raw"])
        self.assertEqual((int(row["account_delta"]), int(row["record_delta"])), (0, 1),
                         "the playback tick wrote %s session-account line(s) and %s front-end-record line(s):"
                         " %s" % (row["account_delta"], row["record_delta"], row["raw"]))

    def test_the_view_state_family_is_two_actions_and_one_input_path(self):
        problems = view_state_problems(self.decl_names, self.operators)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in VIEW_STATE_ACTIONS:
            self.assertIn(name, self.decl_names, "the control group is empty for %r" % name)

    def test_no_bookkeeping_name_is_a_session_action_or_an_operator(self):
        problems = bookkeeping_problems(self.decl_names, self.operators)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(self.decl_names,
                        "the control group (the declaration table this run printed) is empty")

    def test_the_state_document_has_no_view_state_cell(self):
        self.assertEqual(view_cell_problems(self.cells), [], "%r" % (self.cells,))


    def test_a_host_face_op_put_on_the_session_account_is_red_and_names_that_column(self):
        victim = PAN_VIEW
        doctored = dict(self.rows)
        fixed = dict(self.rows[victim])
        fixed["account_delta"] = "1"
        fixed["record_delta"] = "0"
        doctored[victim] = fixed
        problems = host_face_column_problems(doctored, VIEW_STATE_OPS, "view state")
        self.assertTrue(problems, "a view-state op that grew the session account went green")
        named = "\n".join(problems)
        self.assertIn(self.rows[victim]["op"], named, named)
        self.assertIn("SESSION ACCOUNT", named, named)
        self.assertIn("FRONT-END RECORD", named, named)

    def test_a_bookkeeping_op_put_on_the_session_account_is_red_and_names_that_column(self):
        victim = PLAY_TICKS
        doctored = dict(self.rows)
        fixed = dict(self.rows[victim])
        fixed["account_delta"] = "1"
        fixed["record_delta"] = "0"
        doctored[victim] = fixed
        problems = host_face_column_problems(doctored, BOOKKEEPING_OPS, "bookkeeping")
        self.assertTrue(problems, "a bookkeeping op that grew the session account went green")
        named = "\n".join(problems)
        self.assertIn(self.rows[victim]["op"], named, named)
        self.assertIn("SESSION ACCOUNT", named, named)
        self.assertEqual(host_face_column_problems(self.rows, VIEW_STATE_OPS, "view state"), [])
        self.assertEqual(host_face_column_problems(self.rows, BOOKKEEPING_OPS, "bookkeeping"), [])

    def test_a_row_that_leaves_the_table_is_red_and_named(self):
        self.assertEqual(view_state_problems(self.decl_names, self.operators), [], "the control group")
        self.assertEqual(bookkeeping_problems(self.decl_names, self.operators), [], "the control group")
        #   反证一：输入路长进声明表（当作一条会话操作）⇒ 红并点名那张表。
        problems = view_state_problems(self.decl_names | {"navigate_view"}, self.operators)
        self.assertTrue(problems, "the input path that became a row of the declaration table went green")
        self.assertIn("session declaration table", "\n".join(problems), "\n".join(problems))
        #   反证二：看的方式少了一行 ⇒ 红并点名那一个。
        problems = view_state_problems(self.decl_names - {"toggle_panel"}, self.operators)
        self.assertTrue(problems, "a way of looking that is not a session action went green")
        self.assertIn("toggle_panel", "\n".join(problems), "\n".join(problems))
        #   反证三：看的方式在算子面上不见了（脚本叫不到它）⇒ 红并点名那一个。
        problems = view_state_problems(self.decl_names, self.operators - {"move_camera"})
        self.assertTrue(problems, "a way of looking that is not an operator of this version went green")
        self.assertIn("move_camera", "\n".join(problems), "\n".join(problems))
        #   反证四：记账那一条长进声明表（当作一条会话操作）⇒ 红并点名那张表。
        problems = bookkeeping_problems(self.decl_names | {"note_playback"}, self.operators)
        self.assertTrue(problems, "a bookkeeping name that became a row of the declaration table went green")
        self.assertIn("session declaration table", "\n".join(problems), "\n".join(problems))
        #   反证五：记账那一条长出算子面（脚本叫得到它）⇒ 红并点名那条算子。
        problems = bookkeeping_problems(self.decl_names, self.operators | {"note_console"})
        self.assertTrue(problems, "a bookkeeping name that grew an operator face went green")
        self.assertIn("note_console", "\n".join(problems), "\n".join(problems))
        self.assertIn("operator", "\n".join(problems), "\n".join(problems))

    def test_an_empty_reading_is_red(self):
        #   空集 = 那时这一条什么都没判（不是"没问题"）。
        self.assertTrue(view_state_problems(set(), self.operators))
        self.assertTrue(bookkeeping_problems(set(), self.operators))
        self.assertTrue(view_state_problems(self.decl_names, set()))
        self.assertTrue(bookkeeping_problems(self.decl_names, set()))
        self.assertTrue(view_cell_problems([]))
        self.assertTrue(view_cell_problems(self.cells + ["editor_camera"]),
                        "a state document carrying an editor-camera cell went green")


if __name__ == "__main__":
    unittest.main()

