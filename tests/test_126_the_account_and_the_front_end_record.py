#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""账分成两样：**会话账**（会话记下自己发生过什么）与**前端记录**（这一跑里这个前端做了什么）。

判的四件事，全都按**计数差**读（不读行文本：判据不判措辞）：

* 一次会话语义的触发让**会话账**恰好长一行；窗口自己的事（帮助 / 面板开关 / 视角 / 退出）与
  **被拒的那一次**都不进它（拒绝 = 什么都没做）—— 它们那一行账落在**前端记录**里。
* 脚本读得到状态文档里那一格计数（account_lines），而**这一族里没有"整本账的读者"这一条面**：
  计数那一行在声明表里没有算子面（为什么没有写在 face_note 那一格），注册表里也没有那一条算子；
  "账上真的有行"的正控就是那一格计数自己（拿它与这一段执行**新增**的那几行对账 —— 那几行在控制
  端口 run 答案里，整本账在新面上没有一个读者）。
* 控制端口 run 答案里那一格是**这一次执行新增的会话账行**（不是整份账，也不是上一次的）。
* 状态栏读得到最近那一条：会话语义的动作之后它是那一条命令现读出来的会话状态（含那一格计数），
  被拒之后是那句失败。

harness 不新造：起窗口 / 发请求是 tests/test_92_control_port.py 的 Port，探针那一族是
tests/test_59_window_wiring.py 的 run_probe。反证都喂**同一组判据函数**（改的是读数，不是产品）。
"""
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

from test_59_window_wiring import (  # noqa: E402 —— 窗口探针那一族的唯一一份 harness
    assert_one_accounting_line, run_probe, steps, text_of,
)
from test_92_control_port import Port  # noqa: E402 —— 控制端口那条缝的客户端只有这一份
#   声明表内那几列只有一处读法（tests/test_124 的 parse_rows），算子面那几列只问产品（机读出口的取数口
#   也只有一处：tests/api_json_support）—— 反证要弄坏一格时，拿的是这两处交回来的读数。
from test_124_session_actions_are_operators import declaration_text, parse_rows  # noqa: E402
from api_json_support import operator_face  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 那份有类型的来源（状态文档那 25 格）。声明表那几列（这一行属于哪一类 / 有没有算子面 / 造不造会话）
#: 不在这里读：唯一读法是 tests/test_124 的 parse_rows，算子面那几列问产品（tests/api_json_support）。
STATE_TABLE = os.path.join(ROOT, "src", "session", "session_state.cpp")
#: 那一格计数的名字（状态文档里那一格）。
COUNT_CELL = "account_lines"
#: 会话那一族里"那一格计数"那一行的名字（新面没有读整份账的那条入口，所以这一行没有算子面）。
COUNT_ROW = "log"

#: 会话语义的触发（菜单项）：每一条都真的动了会话 ⇒ 会话账恰好长一行。
#: 顺序也是跑的顺序：先打一个键（这一步同时把撤销栈喂上），撤销 / 重做才有东西可走。
SESSION_TRIGGERS = ("trigger:mmdm_action_keypose", "trigger:mmdm_action_undo",
                    "trigger:mmdm_action_redo", "trigger:mmdm_action_view_preview_real_time")
#: 那一条**清空**会话的触发：它自己是一行（会话账），所以放在最后跑 —— 它之后就没有会话了。
NEW_PROJECT = "trigger:mmdm_action_new_project"
#: 窗口自己的那几条触发：会话账一行都不长（那一行账落在前端记录里）。
WINDOW_TRIGGERS = ("trigger:mmdm_action_help_usage", "trigger:mmdm_action_help_about",
                   "trigger:mmdm_action_view_viewport", "trigger:mmdm_action_view_timeline",
                   "trigger:mmdm_action_view_panels", "trigger:mmdm_action_view_align_camera")
#: 那串 op：先装上会话，再逐条触发（会话语义的那些、窗口自己的那些、最后那一条清空会话的）。
OPS = ("open-model:" + MODEL, "open-motion:" + MOTION, "select:0") + SESSION_TRIGGERS \
    + WINDOW_TRIGGERS + (NEW_PROJECT,)

def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


# ---- 声明表那一侧：**只有一处读法**（tests/test_124 的 parse_rows） ----
#   这一族要的那几格（名字 / 那一类 / 上下文 / 要求那一列 / 造不造会话 / 没有算子面那一格写的话）不在这里
#   解析：那份源码文本的读法只有 test_124 那一处（那份表的形状按位置读，跳一行会红）。反证要弄坏一格时
#   拿的是它交回来的**同一份文本**（declaration_text），所以这里一个字节都不自己解析。


def rows_with_the_reader(rows):
    """把"计数那一行有算子面"挑出来（没有就是空表）。反证喂的就是同一件事。"""
    return [row["name"] for row in rows if row["kind"] == "Count" and row["face"]]


CELL_ROW = re.compile(r'\{SessionCell::(?P<cell>\w+),\s*"(?P<name>\w+)",\s*SessionCellWhen::\w+\}')


def state_cells(text=None, path=STATE_TABLE):
    """状态文档那些格子的名字（**唯一**那一处序列化点照它走）。"""
    body = read(path) if text is None else text
    return [match.group("name") for match in CELL_ROW.finditer(body)]


def operators_from_the_exit():
    """注册表里那些算子的名字（机上那一份读数：取数口只有 tests/api_json_support 那一处）。"""
    return sorted(operator_face())


# ---- 两份读数的判据函数（正控与反证喂的是同一份） ----

def trigger_column_problems(rows, expected):
    """每一行触发的那一行账落在哪一列：expected 是 {op: (会话账行数, 为什么)}。

    判两件事：这一条 op 恰好写**一行**账，而且那一行落在**这一列**（被拒的那一次一律 0）。
    两个数都从读数里取（计数差），不读行文本。
    """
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


#: 前端那几个自称（"谁在问"那一格）与旧那一族的前缀：账行说的是**会话**上发生了什么，不是哪条
#: 前端在问 —— "谁在问"只有一个家（会话状态那份文档的 surface 那一格），账行正文里没有它。
FRONT_LABELS = ("app-session", "console", "window_probe", "script_entry", "control_port")


def front_label_problems(lines):
    """账行正文里有没有谁在问？空 = 一处都没有（那是会话的事，不是前端的事）。"""
    problems = []
    for line in lines:
        for label in FRONT_LABELS:
            if label in line:
                problems.append("the account line names the front end that asked (%r): the account says"
                                " what happened to the session, and who is asking lives in the state"
                                " document own cell - %r" % (label, fold(line, 200)))
    return problems


def slice_problems(answer, before_count, after_count, command):
    """端口 run 答案里那一格 == 这一次执行新增的**会话账行**（不是整份账）。"""
    problems = []
    lines = answer.get("log")
    if not isinstance(lines, list):
        problems.append("the answer carries no list in its log cell: %r" % (lines,))
        return problems
    grew = int(after_count) - int(before_count)
    if len(lines) != grew:
        problems.append("the answer carries %d line(s) while the session account grew by %d: the cell is"
                        " not this run's slice of the account" % (len(lines), grew))
    #   那一格交的是**这一次运行留下的那几行**（不是整份账、也不是上一次的旧值）：行数对得上就成立。
    #   正文里不判"做了什么"（那是人读的一句话）；判的是一件结构事实：哪条前端在问**不写在账行里**
    #   （它有一个自己的家：会话状态那份文档的 surface 那一格）。
    problems.extend(front_label_problems(lines))
    return problems


class TheTwoAccountsTest(unittest.TestCase):
    """一次窗口调用跑一串 op：会话账收"真的动了会话"的那些，其余进前端记录。"""

    #: 这一串 op 每一条都**跑成了**（探针自己那条"命令点了拒绝"的判词要求这一点），
    #: 所以"每一条 op 恰好一行账"这条判据在这里读得到**汇总行**（最后一行的两列计数就是总数）。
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
        #   会话语义的动作**真的动了会话** ⇒ 它那一行在会话账上，恰好一行。
        for op in SESSION_TRIGGERS:
            with self.subTest(op=op):
                assert_one_accounting_line(self, self.rows[op], account=1,
                                           why="it really acted on the session: %s" % self.rows[op]["raw"])

    def test_the_windows_own_business_grows_the_account_by_zero(self):
        #   窗口自己的事（帮助 / 面板开关 / 视角）一行都不进会话账 —— 那一行账落在前端记录里。
        for op in WINDOW_TRIGGERS:
            with self.subTest(op=op):
                assert_one_accounting_line(self, self.rows[op], account=0,
                                           why="the window's own business does not touch the session: %s"
                                               % self.rows[op]["raw"])

    def test_the_trigger_that_empties_the_session_still_grows_it_by_exactly_one(self):
        #   清空会话也是一次真的动作（会话账不清空：它只追加，探针读的是计数差）。
        row = self.rows[NEW_PROJECT]
        assert_one_accounting_line(self, row, account=1,
                                   why="emptying the session is an action that really acted: %s" % row["raw"])
        self.assertEqual(row["state_fields"].get("has_session"), "0", row["raw"])

    def test_the_column_check_goes_red_when_a_window_action_grows_the_account(self):
        #   同一条判据函数、喂一份"会话账长在窗口自己那一项上"的读数 ⇒ 必须红并点名那一项。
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
        #   探针的汇总行：两列加起来的行数 == op 的条数（一条 op 一行账，不会多也不会少）。
        match = re.search(r"^\[OK\] gui window probe: actions=\d+ ops=(?P<ops>\d+) "
                          r"account_lines=(?P<account>\d+) record_lines=(?P<record>\d+)", self.blob, re.M)
        self.assertIsNotNone(match, fold(self.blob))
        self.assertEqual(int(match.group("ops")), len(self.OPS), fold(self.blob))
        self.assertEqual(int(match.group("account")) + int(match.group("record")), len(self.OPS),
                         fold(self.blob))
        #   会话账那一列 = 这一串里除了窗口自己的那几条之外每一条（这一串里没有拒绝，全跑成了）。
        expected = len(self.OPS) - len(WINDOW_TRIGGERS)
        self.assertEqual(int(match.group("account")), expected, fold(self.blob))

    def test_the_status_bar_can_be_read_for_the_most_recent_thing(self):
        #   状态栏那一格（探针的 [STATUS] 行）：会话语义的动作之后就是那一条命令**现读**出来的会话
        #   状态（含那一格计数），被拒之后是那句失败。判的是格与数，不是措辞。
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
    """**一个**离屏控制端口读两件事：脚本侧那一格计数（整份账在新面上没有读者），与 run 答案里那一段切片。"""

    #: 脚本侧读得到的那两样（同一个脚本里各读一次）：状态文档里那一格计数（正控："账上有行"），
    #: 以及这一段执行自己新增的那一行会话账（它在 run 答案里 —— 整本账在新面上没有读者）。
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
        #   那一段切片：跑一条真的动了会话的动作（前后各读一次那一格计数），再跑一段什么都不动的代码，
        #   最后跑一条**被拒**的动作（越界的帧号）= 什么都没做。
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
        """此刻那一格计数（走 run_operator 的 state 答案里那份数据 —— 新面读到的同一份文档）。"""
        answer = cls.ask({"op": "run_operator", "operator": "state", "context": "invoke"})
        data = answer.get("data")
        if not isinstance(data, dict):
            raise AssertionError("the state operator answered no data: %s" % fold(json.dumps(answer)))
        return data[COUNT_CELL]

    def test_this_front_end_had_a_session_to_read(self):
        self.assertEqual(self.open_report.get("exit_code"), 0,
                         fold(json.dumps(self.open_report))[:600])

    def test_a_script_reads_that_one_count_cell_and_this_runs_own_line(self):
        #   正控：那一格计数在**脚本侧**读得到、而且不为零（"账上有行"不是空话），一条真的动了会话的
        #   动作让它**恰好**长一；这一跑新增的那一行也从同一个答案里读得到（行的正文不在别处）。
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
        #   它是一格**计数**：状态文档里关于账的格子只有这一个（名字里带 account 的只有它）。
        about_the_account = [name for name in self.cells if "account" in name]
        self.assertEqual(about_the_account, [COUNT_CELL],
                         "the state document has %r cells about the session's account (expected exactly one,"
                         " the count)" % (about_the_account,))

    def test_the_new_face_has_no_reader_for_the_whole_account(self):
        #   ① 会话那一族的"计数"那一行**没有算子面**；② 注册表里也没有那一条算子（名字就是那一行的名字）。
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
        #   反证：同一份判据函数、喂一份"那一行填上了算子面"的表 ⇒ 必须红并点名。那份文本来自
        #   **唯一那一处读法**（它交回来的正文），这里不再自己打开那份源码。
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


    # ---- run 答案里那一段切片（同一个窗口、同一串读数）----

    def test_the_account_grew_by_exactly_one_line(self):
        self.assertEqual(self.open_report.get("exit_code"), 0, fold(json.dumps(self.open_report))[:600])
        grew = int(self.after) - int(self.before)
        self.assertEqual(grew, 1, "one session action grew the account by %s lines" % grew)

    def test_the_answer_carries_that_one_line_and_not_the_whole_account(self):
        #   那一次执行只多了一行 ⇒ 答案里就只有那一行（不是整份账：账上远不止一行）。
        self.assertTrue(int(self.before) > 1, "the account held %s lines before this run" % self.before)
        problems = slice_problems(self.acting, self.before, self.after, "set_frame")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(len(self.acting.get("log") or []), 1, fold(json.dumps(self.acting))[:600])

    def test_a_refusal_grows_the_account_by_zero_and_carries_no_line(self):
        #   拒绝 = 什么都没做：越界那一帧一格里都没有动 —— 会话账不长，答案里那一段也是空的。
        #   （拒绝那条自己的账落在前端记录里：那一条由探针那一族判 —— 见 test_60 / test_65。）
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
        #   什么都没动的代码：那一格是**空的**（不是整份账，也不是上一次那一条）。
        self.assertEqual(int(self.after_idle), int(self.after), fold(json.dumps(self.idle))[:600])
        self.assertEqual(self.idle.get("log"), [],
                         "a run that ran no session action still carries %r" % (self.idle.get("log"),))

    def test_the_slice_check_goes_red_when_the_cell_holds_the_whole_account(self):
        #   反证：同一条判据函数、喂"那一格装的是整份账"的读数 ⇒ 必须红并点名。
        doctored = dict(self.acting)
        doctored["log"] = ["[OK] open_model: ..."] * int(self.before)
        problems = slice_problems(doctored, self.before, self.after, "set_frame")
        self.assertTrue(problems, "fed a cell holding the whole account, the criterion stayed green")
        self.assertIn("slice", " ".join(problems))
        self.assertEqual(slice_problems(self.acting, self.before, self.after, "set_frame"), [],
                         "the control arm (this run's own answer) is not green")

    def test_the_front_label_check_goes_red_when_the_line_names_the_front(self):
        #   反证：同一条判定函数、喂一行"带着谁在问"的账行 ⇒ 必须红并点名那个自称。正控是这一次
        #   执行自己交回来的那一行（它不带任何自称：谁在问只在状态文档那一格里）。
        doctored = ["[OK] app-session set_frame: the session was scrubbed | frame=5"]
        problems = front_label_problems(doctored)
        self.assertTrue(problems, "an account line that names the front end went green")
        self.assertIn("app-session", " ".join(problems))
        self.assertEqual(front_label_problems(self.acting.get("log") or []), [],
                         "this run's own account line already names the front end")
        self.assertTrue(self.acting.get("log"),
                        "this run added no account line at all => the control arm spins on nothing")


if __name__ == "__main__":
    unittest.main()

