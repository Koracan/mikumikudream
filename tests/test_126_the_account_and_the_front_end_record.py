#!/usr/bin/env python3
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
    assert_one_accounting_line, run_probe, steps, text_of,
)
from test_82_i18n_catalog import strip_comments  # noqa: E402
from test_92_control_port import Port  # noqa: E402
from test_124_session_actions_are_operators import declaration_text, parse_rows  # noqa: E402
from api_json_support import operator_face  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

STATE_TABLE = os.path.join(ROOT, "src", "session", "session_state.cpp")
COUNT_CELL = "account_lines"
COUNT_ROW = "log"

SESSION_TRIGGERS = ("trigger:mmdm_action_keypose", "trigger:mmdm_action_undo",
                    "trigger:mmdm_action_redo", "trigger:mmdm_action_view_preview_real_time")
NEW_PROJECT = "trigger:mmdm_action_new_project"
WINDOW_TRIGGERS = ("trigger:mmdm_action_help_usage", "trigger:mmdm_action_help_about",
                   "trigger:mmdm_action_view_viewport", "trigger:mmdm_action_view_timeline",
                   "trigger:mmdm_action_view_panels", "trigger:mmdm_action_view_align_camera")
OPS = ("open-model:" + MODEL, "open-motion:" + MOTION, "select:0") + SESSION_TRIGGERS \
    + WINDOW_TRIGGERS + (NEW_PROJECT,)

def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()




def rows_with_the_reader(rows):
    return [row["name"] for row in rows if row["kind"] == "Count" and row["face"]]


CELL_ROW = re.compile(r'\{SessionCell::(?P<cell>\w+),\s*"(?P<name>\w+)",\s*SessionCellWhen::\w+\}')


def state_cells(text=None, path=STATE_TABLE):
    body = read(path) if text is None else text
    return [match.group("name") for match in CELL_ROW.finditer(body)]


def operators_from_the_exit():
    return sorted(operator_face())



def trigger_column_problems(rows, expected):
    problems = []
    for op, (account, why) in expected.items():
        row = rows.get(op)
        if row is None:
            problems.append("%s: the probe printed no [STEP] line for it" % op)
            continue
        total = int(row["account_delta"]) + int(row["record_delta"])
        if total != 1:
            problems.append("%s: wrote %s session-account line(s) and %s front-end-record line(s)"
                            " (expected exactly ONE accounting line altogether)"
                            % (op, row["account_delta"], row["record_delta"]))
            continue
        wanted = account if row["ok"] == "1" else 0
        if int(row["account_delta"]) != wanted:
            problems.append("%s: wrote %s session-account line(s), expected %s (%s)"
                            % (op, row["account_delta"], wanted, why))
    return problems


#: 前端那几个自称（"谁在问"那一格）与旧那一族的前缀：账行说的是会话上发生了什么，不是哪条
#: 前端在问 —— "谁在问"只有一个家（会话状态那份文档的 surface 那一格），账行正文里没有它。
FRONT_LABELS = ("app-session", "console", "window_probe", "script_entry", "control_port")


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
        cls.proc = run_probe(*cls.OPS, profile="none")
        cls.blob = text_of(cls.proc)
        cls.rows = dict((row["op"], row) for row in steps(cls.proc))

    def test_the_probe_is_green_and_every_op_has_a_reading(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.blob))
        self.assertEqual(sorted(self.rows), sorted(self.OPS), fold(self.blob))

    def test_a_session_semantic_trigger_grows_the_account_by_exactly_one(self):
        for op in SESSION_TRIGGERS:
            with self.subTest(op=op):
                assert_one_accounting_line(self, self.rows[op], account=1,
                                           why="it really acted on the session: %s" % self.rows[op]["raw"])

    def test_the_windows_own_business_grows_the_account_by_zero(self):
        for op in WINDOW_TRIGGERS:
            with self.subTest(op=op):
                assert_one_accounting_line(self, self.rows[op], account=0,
                                           why="the window's own business does not touch the session: %s"
                                               % self.rows[op]["raw"])

    def test_the_trigger_that_empties_the_session_still_grows_it_by_exactly_one(self):
        row = self.rows[NEW_PROJECT]
        assert_one_accounting_line(self, row, account=1,
                                   why="emptying the session is an action that really acted: %s" % row["raw"])
        self.assertEqual(row["state_fields"].get("has_session"), "0", row["raw"])

    def test_the_column_check_goes_red_when_a_window_action_grows_the_account(self):
        victim = WINDOW_TRIGGERS[0]
        doctored = dict(self.rows)
        fixed = dict(self.rows[victim])
        fixed["account_delta"] = "1"
        fixed["record_delta"] = "0"
        doctored[victim] = fixed
        expected = dict([(op, (1, "session")) for op in SESSION_TRIGGERS]
                        + [(op, (0, "window")) for op in WINDOW_TRIGGERS])
        problems = trigger_column_problems(doctored, expected)
        self.assertTrue(problems, "fed a reading where a window action grew the session account, the"
                                  " criterion stayed green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))
        control = trigger_column_problems(self.rows, expected)
        self.assertEqual(control, [], "the control arm (this run's own readings) is not green: %s" % control)

    def test_every_op_wrote_exactly_one_accounting_line(self):
        match = re.search(r"^\[OK\] gui window probe: actions=\d+ ops=(?P<ops>\d+) "
                          r"account_lines=(?P<account>\d+) record_lines=(?P<record>\d+)", self.blob, re.M)
        self.assertIsNotNone(match, fold(self.blob))
        self.assertEqual(int(match.group("ops")), len(self.OPS), fold(self.blob))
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
        cls.cells = state_cells()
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
        about_the_account = [name for name in self.cells if "account" in name]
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
        self.assertTrue(count_rows[0]["face_note"].strip(),
                        "the count row says nothing about why it has no operator face (that silence is what"
                        " this criterion is against)")
        self.assertNotIn(COUNT_ROW, self.operators,
                         "the registry has an operator named %r: the whole account has a reader on the new"
                         " face again" % COUNT_ROW)

    def test_the_reader_check_goes_red_when_the_count_row_grows_a_face(self):
        text = declaration_text()
        doctored = text.replace("false, kCountFaceNote", 'false, ""')
        self.assertNotEqual(doctored, text,
                            "the counter-evidence doctored nothing (the count row no longer ends in"
                            " 'no face + that note'): the arm would spin on nothing")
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


#: 看的方式那一族：两条动作（= 声明表的行 = 这一版的算子）、四个相机分支、一条输入路。
VIEW_STATE_ACTIONS = ("move_camera", "toggle_panel")
VIEW_STATE_BRANCHES = ("orbit_view", "pan_view", "zoom_view", "align_view")
VIEW_STATE_INPUT = ("navigate_view",)
VIEW_STATE_METHODS = VIEW_STATE_ACTIONS + VIEW_STATE_BRANCHES + VIEW_STATE_INPUT
BOOKKEEPING_METHODS = ("note_refusal", "note_console", "note_viewport_ledger", "note_viewport_assembly",
                       "note_bone_pixel", "note_help_usage", "note_help_about", "note_quit", "note_playback")

SESSION_LAYER = ("src/session/app_session.cpp", "src/session/app_session_view.cpp",
                 "src/session/app_session_edit.cpp", "src/session/app_session_load.cpp",
                 "src/session/app_session_readings.cpp")
METHOD_DEFINITION = re.compile(r"\bAppSession::(?P<name>[a-z_][a-z0-9_]*)\s*\(")

VIEW_STATE_OPS = (
    ("move_camera", "orbit:40,-20"),
    ("move_camera", "pan:10,5"),
    ("move_camera", "zoom:2"),
    ("move_camera", "align-camera"),
    ("navigate_view", "view-mouse:press:middle:100,100"),
    ("toggle_panel", "trigger:mmdm_action_view_panels"),
)
BOOKKEEPING_OPS = (
    ("note_refusal", "outline:9"),
    ("note_console", "console:print(1)"),
    ("note_viewport_ledger", "ledger"),
    ("note_viewport_assembly", "assemble"),
    ("note_bone_pixel", "pixel-of:0"),
    ("note_help_usage", "trigger:mmdm_action_help_usage"),
    ("note_help_about", "trigger:mmdm_action_help_about"),
    ("note_playback", "play:3"),
    ("note_quit", "trigger:mmdm_action_quit"),
)
LOADS = ("open-model:" + MODEL, "open-motion:" + MOTION)
HOST_FACE_OPS = LOADS + tuple(op for _name, op in VIEW_STATE_OPS) + tuple(op for _name, op in BOOKKEEPING_OPS)


def read_session_layer(root=ROOT):
    out = {}
    for rel in SESSION_LAYER:
        with open(os.path.join(root, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
            out[rel] = handle.read()
    return out


def session_methods(texts=None):
    texts = read_session_layer() if texts is None else texts
    names = set()
    for text in texts.values():
        for match in METHOD_DEFINITION.finditer(strip_comments(text)):
            names.add(match.group("name"))
    return names


def view_state_naming_problems(methods, decl_names, operators=()):
    """看的方式那一族：三条事实，两向对账。

    * 那两条动作的**实现**就在会话对象上，而且它们是**声明表的行**（票 08 起：看的方式有算子名，
      于是它们与别的动作同形；是不是会话语义的动作由那一行说，不由名字说）；
    * 鼠标那条**输入路**也在会话对象上，而它**不是**声明表的行（按下 / 拖动 / 滚轮是输入，不是能力）；
    * 名字带 view 的方法只有那四个相机分支与那条输入路（多一个就点名：这一族靠名字分得开）。
    """
    problems = []
    if not methods:
        return ["not one AppSession method was read out of src/session: this criterion judges nothing"
                " (the reader moved, or the session layer is gone)"]
    if not decl_names:
        problems.append("the declaration table has no name at all: 'the view state is a session action'"
                        " would then be judged against an empty table")
    named = set(name for name in methods if name.endswith("_view"))
    if not named:
        problems.append("not one method on the session object carries view in its name: the view-state family"
                        " has no shape left to judge")
    for name in sorted(named - set(VIEW_STATE_METHODS)):
        problems.append("the session has the method %r, whose name carries view, and it is not one of the"
                        " view-state methods this criterion knows: either it belongs to that family (name it"
                        " here) or its name must not carry view" % name)
    for name in VIEW_STATE_METHODS:
        if name not in methods:
            problems.append("%r is not a method on the session object any more: the view-state family lost one"
                            " of its methods (a rename has to be followed by this criterion)" % name)
    for name in VIEW_STATE_ACTIONS:
        if name not in decl_names:
            problems.append("%r is not a row of the session declaration table: a way of looking is an"
                            " operator (it is not an edit, so it is not on the session account either)" % name)
        if operators and name not in operators:
            problems.append("%r is not an operator of this version: the tool the window clicks and the tool a"
                            " script calls would be two different things" % name)
    for name in VIEW_STATE_INPUT:
        if name in decl_names:
            problems.append("%r is a row of the session declaration table: the mouse path is input, not a"
                            " capability (its produce is the camera step it computes, not a command a script"
                            " sends with a pixel delta it would have to invent)" % name)
    return problems


def bookkeeping_naming_problems(methods, decl_names, operators):
    problems = []
    if not methods:
        return ["not one AppSession method was read out of src/session: this criterion judges nothing"
                " (the reader moved, or the session layer is gone)"]
    if not decl_names:
        problems.append("the declaration table has no name at all: 'bookkeeping is not a session action' would"
                        " then be judged against an empty table")
    if not operators:
        problems.append("this version's operator face is empty: 'no operator calls itself the same as a"
                        " bookkeeping method' would then be judged against an empty list")
    named = set(name for name in methods if name.startswith("note_"))
    if not named:
        problems.append("not one method on the session object says bookkeeping in its name: that family has no"
                        " shape left to judge")
    for name in sorted(named - set(BOOKKEEPING_METHODS)):
        problems.append("the session has the method %r, whose name says bookkeeping, and it is not one of the"
                        " nine bookkeeping methods: either it belongs to that family (name it in this"
                        " criterion) or its name must not say bookkeeping" % name)
    for name in BOOKKEEPING_METHODS:
        if name not in methods:
            problems.append("%r is not a method on the session object any more: the bookkeeping family lost one"
                            " of its nine (a rename has to be followed by this criterion)" % name)
        elif not name.startswith("note_"):
            problems.append("%r is a bookkeeping method and its name does not say bookkeeping: this family is"
                            " told apart by its name" % name)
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


def host_face_column_problems(rows, pairs, family):
    problems = []
    for method, op in pairs:
        row = rows.get(op)
        if row is None:
            problems.append("%s (%s, %s): the probe printed no [STEP] line for it" % (op, method, family))
            continue
        account = int(row["account_delta"])
        record = int(row["record_delta"])
        if account + record != 1:
            problems.append("%s (%s, %s): wrote %d session-account line(s) and %d front-end-record line(s)"
                            " (expected exactly ONE accounting line altogether)"
                            % (op, method, family, account, record))
            continue
        if account != 0:
            problems.append("%s (%s, %s): wrote %d line(s) to the SESSION ACCOUNT and %d to the FRONT-END"
                            " RECORD (expected the front-end record: this one does not change the session)"
                            % (op, method, family, account, record))
    return problems


class TheHostFaceIsNamedAndStaysOffTheSessionAccountTest(unittest.TestCase):

    OPS = HOST_FACE_OPS

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(*cls.OPS, profile="none")
        cls.blob = text_of(cls.proc)
        cls.ordered = steps(cls.proc)
        cls.rows = dict((row["op"], row) for row in cls.ordered)
        cls.methods = session_methods()
        cls.decl_names = set(row["name"] for row in parse_rows())
        cls.operators = set(operator_face())
        cls.cells = state_cells()
        last = cls.ordered[-1] if cls.ordered else {}
        print("[T126] the host face: %d method(s) on the session object, %d carry view / %d say note_;"
              " this run's account/record lines=%r"
              % (len(cls.methods), len([n for n in cls.methods if n.endswith("_view")]),
                 len([n for n in cls.methods if n.startswith("note_")]),
                 (last.get("account_lines"), last.get("record_lines"))))

    def test_the_run_gave_a_reading_for_every_op(self):
        self.assertTrue(self.ordered, "the probe printed no [STEP] line at all:\n%s" % fold(self.blob))
        self.assertEqual(sorted(self.rows), sorted(self.OPS), fold(self.blob))

    def test_the_view_state_ops_land_in_the_front_end_record(self):
        problems = host_face_column_problems(self.rows, VIEW_STATE_OPS, "view state")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_nine_bookkeeping_ops_land_in_the_front_end_record(self):
        problems = host_face_column_problems(self.rows, BOOKKEEPING_OPS, "bookkeeping")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_session_account_only_grew_by_the_two_loads(self):
        last = self.ordered[-1]
        self.assertEqual(int(last["account_lines"]), len(LOADS),
                         "the session account holds %s line(s) after %d op(s) where only the %d load(s) act on"
                         " the session: %s" % (last["account_lines"], len(self.OPS), len(LOADS), last["raw"]))
        self.assertEqual(int(last["record_lines"]), len(self.OPS) - len(LOADS),
                         "the front-end record holds %s line(s) after %d op(s) (%d of them are host-face): %s"
                         % (last["record_lines"], len(self.OPS), len(self.OPS) - len(LOADS), last["raw"]))

    def test_the_playback_tick_lands_in_the_front_end_record(self):
        row = self.rows["play:3"]
        self.assertEqual((row["ok"], row["command"]), ("1", "playback_ticks"), row["raw"])
        self.assertEqual((int(row["account_delta"]), int(row["record_delta"])), (0, 1),
                         "the playback tick wrote %s session-account line(s) and %s front-end-record line(s):"
                         " %s" % (row["account_delta"], row["record_delta"], row["raw"]))

    def test_the_view_state_family_is_two_actions_and_one_input_path(self):
        problems = view_state_naming_problems(self.methods, self.decl_names, self.operators)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in VIEW_STATE_METHODS:
            self.assertIn(name, self.methods, "the control group is empty for %r" % name)

    def test_the_nine_bookkeeping_names_say_bookkeeping(self):
        problems = bookkeeping_naming_problems(self.methods, self.decl_names, self.operators)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in BOOKKEEPING_METHODS:
            self.assertIn(name, self.methods, "the control group is empty for %r" % name)

    def test_the_state_document_has_no_view_state_cell(self):
        self.assertEqual(view_cell_problems(self.cells), [], "%r" % (self.cells,))


    def test_a_host_face_op_put_on_the_session_account_is_red_and_names_that_column(self):
        victim = "pan:10,5"
        doctored = dict(self.rows)
        fixed = dict(self.rows[victim])
        fixed["account_delta"] = "1"
        fixed["record_delta"] = "0"
        doctored[victim] = fixed
        problems = host_face_column_problems(doctored, VIEW_STATE_OPS, "view state")
        self.assertTrue(problems, "a view-state op that grew the session account went green")
        named = "\n".join(problems)
        self.assertIn(victim, named, named)
        self.assertIn("SESSION ACCOUNT", named, named)
        self.assertIn("FRONT-END RECORD", named, named)

    def test_a_bookkeeping_op_put_on_the_session_account_is_red_and_names_that_column(self):
        victim = "assemble"
        doctored = dict(self.rows)
        fixed = dict(self.rows[victim])
        fixed["account_delta"] = "1"
        fixed["record_delta"] = "0"
        doctored[victim] = fixed
        problems = host_face_column_problems(doctored, BOOKKEEPING_OPS, "bookkeeping")
        self.assertTrue(problems, "a bookkeeping op that grew the session account went green")
        named = "\n".join(problems)
        self.assertIn(victim, named, named)
        self.assertIn("SESSION ACCOUNT", named, named)
        self.assertEqual(host_face_column_problems(self.rows, VIEW_STATE_OPS, "view state"), [])
        self.assertEqual(host_face_column_problems(self.rows, BOOKKEEPING_OPS, "bookkeeping"), [])

    def test_a_name_that_loses_its_shape_is_red_and_named(self):
        self.assertEqual(view_state_naming_problems(self.methods, self.decl_names, self.operators), [],
                         "the control group")
        self.assertEqual(bookkeeping_naming_problems(self.methods, self.decl_names, self.operators), [],
                         "the control group")
        #   反证一：相机那一条动作改个名字（move_camera -> move_the_camera）⇒ 红并点名原来那一个。
        renamed = (set(self.methods) - {"move_camera"}) | {"move_the_camera"}
        problems = view_state_naming_problems(renamed, self.decl_names, self.operators)
        self.assertTrue(problems, "a view-state action that left the session object went green")
        self.assertIn("move_camera", "\n".join(problems), "\n".join(problems))
        #   反证二（另一头）：面板那一条长回不带 view 的旧名字（toggle_panel -> toggle_view）⇒ 那个名字
        #   带 view 而不在这一族里，红并点名它。
        renamed = (set(self.methods) - {"toggle_panel"}) | {"toggle_view"}
        problems = view_state_naming_problems(renamed, self.decl_names, self.operators)
        self.assertTrue(problems, "a name that carries view outside the family went green")
        self.assertIn("toggle_view", "\n".join(problems), "\n".join(problems))
        #   反证三：鼠标那条输入路长进声明表（当作一条会话操作）⇒ 红并点名那张表。
        problems = view_state_naming_problems(self.methods, self.decl_names | {"navigate_view"}, self.operators)
        self.assertTrue(problems, "the input path that became a row of the declaration table went green")
        self.assertIn("session declaration table", "\n".join(problems), "\n".join(problems))
        #   反证四：面板那条动作在声明表里没有行（= 它不再是算子）⇒ 红并点名它。
        problems = view_state_naming_problems(self.methods, self.decl_names - {"toggle_panel"}, self.operators)
        self.assertTrue(problems, "a way of looking that is not a session action went green")
        self.assertIn("toggle_panel", "\n".join(problems), "\n".join(problems))
        #   反证五：记账那一条改回不带 note_ 的名字（note_viewport_assembly -> assemble_viewport_command）。
        renamed = (set(self.methods) - {"note_viewport_assembly"}) | {"assemble_viewport_command"}
        problems = bookkeeping_naming_problems(renamed, self.decl_names, self.operators)
        self.assertTrue(problems, "a bookkeeping method whose name lost note_ went green")
        self.assertIn("note_viewport_assembly", "\n".join(problems), "\n".join(problems))
        #   反证六：记账那一条长进声明表（当作一条会话操作）⇒ 红并点名那张表。
        problems = bookkeeping_naming_problems(self.methods, self.decl_names | {"note_playback"}, self.operators)
        self.assertTrue(problems, "a bookkeeping name that became a row of the declaration table went green")
        self.assertIn("session declaration table", "\n".join(problems), "\n".join(problems))
        #   反证五：记账那一条长出算子面（脚本叫得到它）⇒ 红并点名那条算子。
        problems = bookkeeping_naming_problems(self.methods, self.decl_names, self.operators | {"note_console"})
        self.assertTrue(problems, "a bookkeeping name that grew an operator face went green")
        self.assertIn("note_console", "\n".join(problems), "\n".join(problems))
        self.assertIn("operator", "\n".join(problems), "\n".join(problems))

    def test_an_empty_name_set_is_red(self):
        #   空集 = 那时这一条什么都没判（不是"没问题"）。
        self.assertTrue(view_state_naming_problems(set(), self.decl_names, self.operators))
        self.assertTrue(bookkeeping_naming_problems(set(), self.decl_names, self.operators))
        self.assertTrue(view_state_naming_problems(self.methods, set(), self.operators))
        self.assertTrue(bookkeeping_naming_problems(self.methods, set(), self.operators))
        self.assertTrue(bookkeeping_naming_problems(self.methods, self.decl_names, set()))
        self.assertTrue(view_cell_problems([]))
        self.assertTrue(view_cell_problems(self.cells + ["editor_camera"]),
                        "a state document carrying an editor-camera cell went green")


if __name__ == "__main__":
    unittest.main()

