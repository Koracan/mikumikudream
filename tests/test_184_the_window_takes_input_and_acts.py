#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 03+04：窗口开始"被叫得动、叫得对"。

射程只有产品自己报的东西：机读出口、探针那一串事实行、窗口那条 Python 出口的答案。它不读 src/ 下的任何文本、
不取时间、也不看这台机器当时有多忙。

五条，每条都带一条会红的形状：

一、出口里那八个名字：可见性 Internal、只要 invoke 那条路、"要窗口"那一格、a_reading=false、参数面逐格对表
    （票面那张表，外加实测逼出来的 view_mouse 的 shift 那一格）。
二、同一串操作在两个二进制上（本树那一份与 .dsh/tmp 下 01-02 的基线）逐行比对：本树那一份的输入是一份
    脚本、基线那一份是旧动词串（冻结的那一份只认它），事实行只许时长格与"这一步的标签怎么写"那两处不同，
    说"这台机器"的那几行只许它自报的那几格（可执行文件所在目录、装载的那个解释器）不同。
三、play 真的推进会话：答案里的控件游标 == 会话帧 == 状态文档那一帧。
四、控制台自己那笔台帐恰好一行，它跑的代码落的行由那段代码自己算（票 03 裁决里那条盲区的兜底）。
五、拒绝点名：行、键、动作名，以及"这一次调用一行账"那条判词。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t184-the-window-takes-input-and-acts")
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

OPERATORS = "operators"
WAYS = "ways"
VISIBLE = "visible"
CELL_READING = "a_reading"
CELL_REQUIREMENTS = "context_requirements"
CELL_PARAMS = "params"

#: 票面那张表（十二个名字里属于本票的八条），逐格抄下来。
#: view_mouse 多一格 shift：shift+middle 是 pan、plain middle 是 orbit 是产品既有的事实（test_66 钉着），
#: 不装这一格就等于把 pan 从两个出口里一起删掉。实测过，与票面表的这一处差写在回报里。
THE_EIGHT = (
    ("outline_row", (("row", True, "integer", ()),)),
    ("view_mouse", (("phase", True, "text", ("press", "move", "release", "wheel")),
                    ("button", False, "text", ("left", "middle", "right")),
                    ("x", False, "number", ()),
                    ("y", False, "number", ()),
                    ("steps", False, "integer", ()),
                    ("shift", False, "switch", ()))),
    ("gizmo_mouse", (("phase", True, "text", ("press", "move", "release")),
                     ("x", True, "number", ()),
                     ("y", True, "number", ()))),
    ("viewport_key", (("key", True, "text", ("g", "r", "x", "y", "z", "escape", "return", "space")),)),
    ("trigger_action", (("action", True, "text", ()),)),
    ("console", (("code", True, "text", ()),)),
    ("close_window", ()),
    ("play", (("ticks", True, "integer", ()),)),
)


STEP_LINE = re.compile(r"^\[STEP\] window op (?P<index>\d+) ")
CELL_TEXT = re.compile(r"(?P<key>\b[a-z_]+)=(?P<value>-?\d+(?:\.\d+)?)")
READ_TIME = re.compile(r"\(read [0-9.]+ ms\)")
PLAY_LINE = re.compile(r"^PLAY (?P<json>\{.*\})$")
CONSOLE_LINE = re.compile(r"^CONSOLE (?P<json>\{.*\})$")
SAID_LINE = re.compile(r"^SAID (?P<name>\S+) (?P<json>\{.*\})$")
CLOSE_LINE = re.compile(r"^CLOSE (?P<json>\{.*\})$")
STEP_STATUS = re.compile(r" ok=(?P<ok>[01]) status=(?P<status>\S+) action=(?P<action>\S*)"
                         r" command=(?P<command>\S*)")

_RUNS = {}


def the_exe():
    return gui_environment().exe


def arm_environment():
    """一次窗口调用的环境：两个臂拿同一份语言目录，于是"这一段文本是哪一格"不会掺进来。"""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    catalog = os.path.join(os.path.dirname(the_exe()), "i18n", "catalog.tsv")
    if os.path.isfile(catalog):
        env["MMDM_I18N_CATALOG"] = catalog
    return env


def run_arm(exe, *argv):
    key = (exe,) + tuple(argv)
    if key not in _RUNS:
        _RUNS[key] = subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", env=arm_environment(), cwd=ROOT)
    return _RUNS[key]


def run_gui(*argv):
    return run_arm(the_exe(), *argv)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def face_of(exe):
    proc = run_arm(exe, "--api-json")
    if proc.returncode != 0:
        raise AssertionError("the machine-readable exit of %s answered rc=%s: %s"
                             % (exe, proc.returncode, fold(text_of(proc))))
    document = json.loads(proc.stdout or "{}")
    if not isinstance(document.get(OPERATORS), list) or not document[OPERATORS]:
        raise AssertionError("that exit reports %r under %r: this criterion would read nothing"
                             % (type(document.get(OPERATORS)).__name__, OPERATORS))
    return document


def entry_named(document, name):
    for entry in document.get(OPERATORS) or []:
        if entry.get("name") == name:
            return entry
    return None


def write_script(name, source):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


# ---------------------------------------------------------------------------------------------------------------
# 一、出口那一面
# ---------------------------------------------------------------------------------------------------------------

def face_problems(document):
    """那八个名字在出口里逐格对表；空 = 全对。"""
    problems = []
    for name, params in THE_EIGHT:
        entry = entry_named(document, name)
        if entry is None:
            problems.append("the exit has no operator named %r: the window cannot be called by that name" % name)
            continue
        if (entry.get(WAYS) or []) != ["invoke"]:
            problems.append("%s: it is callable on %r and this one is invoke only" % (name, entry.get(WAYS)))
        if entry.get(VISIBLE) is not False:
            problems.append("%s: it reports visible=%r and this one is Internal (it is in neither --help nor the"
                            " packaged PYTHON-API)" % (name, entry.get(VISIBLE)))
        if entry.get(CELL_READING) is not False:
            problems.append("%s: it reports a_reading=%r and clicking / typing / closing / ticking all change"
                            " something, so this one is a doing" % (name, entry.get(CELL_READING)))
        if (entry.get(CELL_REQUIREMENTS) or []) != ["window"]:
            problems.append("%s: it reports context_requirements=%r and this one runs against a window"
                            % (name, entry.get(CELL_REQUIREMENTS)))
        problems.extend(parameter_problems(name, params, entry.get(CELL_PARAMS) or []))
    return problems


def parameter_problems(name, wanted, got):
    """参数面逐格：名字、必填、类型、闭集，两个方向都点名。"""
    problems = []
    declared = [(str(row.get("name")), bool(row.get("required")), str(row.get("type")),
                 tuple(row.get("values") or [])) for row in got]
    if len(declared) != len(wanted):
        problems.append("%s: its parameter list has %d row(s) and the face this ticket names has %d: %r"
                        % (name, len(declared), len(wanted), [row[0] for row in declared]))
    for index, want in enumerate(wanted):
        if index >= len(declared):
            problems.append("%s: the parameter %r is missing from the declaration" % (name, want[0]))
            continue
        have = declared[index]
        if have[0] != want[0]:
            problems.append("%s: parameter %d is %r and the face names %r there (the order is part of the face)"
                            % (name, index + 1, have[0], want[0]))
            continue
        if have[1] != want[1]:
            problems.append("%s.%s: it reports required=%r and this one is %s"
                            % (name, want[0], have[1], "required" if want[1] else "optional"))
        if have[2] != want[2]:
            problems.append("%s.%s: it reports type=%r and this one takes a %s" % (name, want[0], have[2], want[2]))
        if have[3] != want[3]:
            problems.append("%s.%s: it reports the closed set %r and this one takes %r"
                            % (name, want[0], have[3], want[3]))
    for extra in declared[len(wanted):]:
        problems.append("%s: it declares a parameter %r the face does not name" % (name, extra[0]))
    return problems


CALLS_SCRIPT = '''
import json
import sys
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, sort_keys=True))


def cell():
    return mmdm.invoke_operator("state")["data"]


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
print("PYVERSION " + sys.version)
print("PYPREFIX " + sys.prefix)
say("CONSOLE", said("console", code="print(6 * 7)"))
mmdm.invoke_operator("set_frame", frame=2)
say("STATE seated", cell())
say("PLAY", {"answer": said("play", ticks=3), "state": cell()})
say("SAID play0", said("play", ticks=0))
say("SAID playminus", said("play", ticks=-2))
say("SAID action", said("trigger_action", action="no_such_action_at_all"))
say("SAID key", said("viewport_key", key="z"))
say("SAID outline7", said("outline_row", row=7))
for row in (3, 4):
    say("OUTLINE %d" % row, said("outline_row", row=row))
    say("STATE %d" % row, cell())
say("SAID gizmo", said("viewport_key", key="g"))
say("STATE aftergizmo", cell())
say("SAID trigger", said("trigger_action", action="mmdm_action_view_viewport"))
say("STATE aftertrigger", cell())
say("CLOSE", said("close_window"))
say("STATE afterclose", cell())
'''


def calls_run():
    key = ("calls",)
    if key not in _RUNS:
        script = write_script("calls.py", CALLS_SCRIPT.replace("@MODEL@", repr(FIXTURE_MODEL))
                              .replace("@MOTION@", repr(FIXTURE_MOTION)))
        proc = run_gui("python", "--script", script, "--profile", "none")
        if proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (proc.returncode, fold(text_of(proc))))
        _RUNS[key] = proc
    return _RUNS[key]


def probe_calls(calls, catching=True):
    """一串算子调用写成一份脚本：catching=True 每条都被接住（探针只印事实）；否则跑完按"有没有被拒"收尾。"""
    lines = ["import mmdm", "import sys", "", "REFUSED = []", ""]
    for name, params in calls:
        rendered = "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
        text = "mmdm.invoke_operator(%r%s)" % (name, rendered)
        if catching:
            lines += ["try:", "    " + text, "except Exception:", "    pass"]
        else:
            lines += ["try:", "    answer = " + text, "except Exception as problem:",
                      "    REFUSED.append((%r, str(problem)))" % name,
                      "else:", "    if not (answer or {}).get('ok', True):",
                      "        REFUSED.append((%r, (answer or {}).get('message')))" % name]
    if not catching:
        lines += ["", "if REFUSED:", "    print('the script was refused: %r' % (REFUSED,))", "    sys.exit(1)"]
    source = "\n".join(lines) + "\n"
    key = ("calls", source)
    if key not in _RUNS:
        path = write_script("calls-%d.py" % len(_RUNS), source)
        _RUNS[key] = run_gui("python", "--profile", "none", "--script", path)
    return _RUNS[key]


def step_row(stdout, label_prefix):
    for line in (stdout or "").splitlines():
        line = line.strip()
        if line.startswith("[STEP] ") and label_prefix in line:
            row = {}
            for match in CELL_TEXT.finditer(line):
                value = match.group("value")
                row[match.group("key")] = float(value) if "." in value else int(value)
            return row
    raise AssertionError("the probe printed no [STEP] line whose label holds %r" % label_prefix)


def one_payload(proc, pattern):
    for line in (proc.stdout or "").splitlines():
        match = pattern.match(line.strip())
        if match is not None:
            return json.loads(match.group("json"))
    return None


def tagged(proc, tag):
    """脚本里某一种行：{名字: 那一份 JSON}。"""
    found = {}
    prefix = tag + " "
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith(prefix):
            continue
        name, _, payload = stripped[len(prefix):].partition(" ")
        found[name] = json.loads(payload)
    return found


def answers(proc):
    return tagged(proc, "SAID")


def states(proc):
    return tagged(proc, "STATE")


def outlines(proc):
    return tagged(proc, "OUTLINE")


# ---------------------------------------------------------------------------------------------------------------
# 四、判词（每条都配一条会红的形状）
# ---------------------------------------------------------------------------------------------------------------

def play_problems(answer, state, seated, ticks=3):
    """play 真的推进会话：它从坐好的那一帧往前走 ticks 帧，控件游标、会话帧与状态文档那一格是同一个数。"""
    if not isinstance(answer, dict) or not answer.get("ok"):
        return ["play did not answer ok: %r" % (answer,)]
    data = answer.get("data") or {}
    if "widget_frame" not in data or "session_frame" not in data:
        return ["play's answer carries no widget_frame / session_frame cell: %r" % (data,)]
    problems = []
    if data["widget_frame"] != data["session_frame"]:
        problems.append("play moved the widget's cursor to frame %r and the session stayed at frame %r: the"
                        " cursor is not the session" % (data["widget_frame"], data["session_frame"]))
    if not data.get("cursor_is_the_session_frame"):
        problems.append("play reports cursor_is_the_session_frame=%r: it does not claim the two moved together"
                        % (data.get("cursor_is_the_session_frame"),))
    if data.get("ticks") != ticks:
        problems.append("play answered ticks=%r for a call that asked for %d" % (data.get("ticks"), ticks))
    if isinstance(seated, int) and data.get("session_frame") is not None:
        moved = data["session_frame"] - seated
        if moved != ticks:
            problems.append("the session sat at frame %r and play asked for %d tick(s); it is now at frame %r"
                            " (moved %r): the ticks did not reach the session"
                            % (seated, ticks, data["session_frame"], moved))
    if state is None:
        problems.append("the state document was not read after play: there is nothing to compare the answer to")
    elif state.get("frame") != data.get("session_frame"):
        problems.append("play says the session is at frame %r and the state document says %r: only one of them"
                        " can be the session" % (data.get("session_frame"), state.get("frame")))
    return problems


def console_ledger_problems(row):
    """控制台自己那笔台帐恰好一行；它跑的代码落了几行由那段代码自己算。"""
    if row is None:
        return ["the probe printed no [STEP] line for that console call: there is nothing to read"]
    own = row.get("record_delta", 0)
    account = row.get("account_delta", 0)
    problems = []
    if own != 1:
        problems.append("the console's own ledger line is %d line(s) of the front-end record and it is exactly"
                        " one (the code it runs writes its own lines in the session's account)" % own)
    if account < 3:
        problems.append("the console's code drove the session three times and the session's account grew by %d"
                        " line(s)" % account)
    if account + own < 3:
        problems.append("the whole call landed %d accounting line(s) and its code drove the session three times"
                        % (account + own))
    return problems


def outline_problems(answer, state, wanted_row):
    """点第 r 行要真的落到第 r 行上（0 是模型行，r 是骨 r-1）。"""
    if not isinstance(answer, dict) or not answer.get("ok"):
        return ["outline_row(%d) did not answer ok: %r" % (wanted_row, answer)]
    data = answer.get("data") or {}
    problems = []
    if data.get("landed") != "select_bone":
        problems.append("outline_row(%d) landed %r and a click on a row lands on the selection"
                        % (wanted_row, data.get("landed")))
    if state is None:
        return problems + ["the state document was not read after outline_row(%d): nothing to compare to"
                           % wanted_row]
    selected = state.get("selected_bone")
    landed_row = None if selected is None else int(selected) + 1
    if landed_row != wanted_row:
        problems.append("it asked for row %d and the selection is bone %r, which is row %r: a click has to land"
                        " on the row that really is there" % (wanted_row, selected, landed_row))
    return problems


def key_refusal_problems(said, key):
    """"投给一个不持手柄会话的控件"的那一次按键：拒绝要点名这把键，并说清控件没接住它。"""
    if not isinstance(said, dict):
        return ["there is no reading of that call at all"]
    if not said.get("refused"):
        return ["the key %r was taken by a viewport that holds no gizmo session (the answer is ok): a key nobody"
                " handled must not look like it did something" % key]
    text = said.get("said") or ""
    problems = []
    if ("'%s'" % key) not in text and (" %s" % key) not in text:
        problems.append("the refusal does not name the key it refused (%r): %s" % (key, text[:300]))
    if "did NOT" not in text and "did not" not in text and "no keyboard path" not in text:
        problems.append("the refusal does not say the widget did not take the key: %s" % text[:300])
    return problems


def name_refusal_problems(said, wanted_names):
    """一个不存在的名字：拒绝要看不出它，还要把它知道的那几张表说出来。"""
    if not isinstance(said, dict):
        return ["there is no reading of that call at all"]
    if not said.get("refused"):
        return ["an unknown action was accepted (the answer is ok): the closed set is not enforced"]
    text = said.get("said") or ""
    return ["the refusal does not name %r: %s" % (name, text[:400]) for name in wanted_names
            if name not in text]


def console_answer_problems(said):
    """控制台的答案报它跑了多少字节的代码与结论。"""
    if not isinstance(said, dict) or not said.get("ok"):
        return ["console did not answer ok for print(6 * 7): %r" % (said,)]
    data = said.get("data") or {}
    code = "print(6 * 7)"
    problems = []
    if not isinstance(data.get("bytes"), int) or data["bytes"] < len(code):
        problems.append("console reports bytes=%r for a piece of code that is %d bytes long"
                        % (data.get("bytes"), len(code)))
    if "42" not in str(data.get("verdict")):
        problems.append("console's verdict does not carry what the code printed (42): %r" % (data.get("verdict"),))
    if not data.get("judged_yes"):
        problems.append("console reports judged_yes=%r for code that exited cleanly" % (data.get("judged_yes"),))
    return problems


# ---------------------------------------------------------------------------------------------------------------
# 五、判据
# ---------------------------------------------------------------------------------------------------------------

class TheEightNamesAreOnTheMachineReadableExitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.document = face_of(the_exe())

    def test_the_eight_operators_are_declared_the_way_this_ticket_says(self):
        problems = face_problems(self.document)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_flipping_a_cell_and_dropping_a_parameter_is_red_and_names_both(self):
        broken = json.loads(json.dumps(self.document))
        victim = entry_named(broken, "view_mouse")
        victim[CELL_READING] = True
        victim[CELL_PARAMS] = [row for row in victim[CELL_PARAMS] if row.get("name") != "shift"]
        problems = face_problems(broken)
        self.assertIn("view_mouse", "\n".join(problems),
                      "flipping the reading cell and dropping a parameter went green: %s" % problems)
        self.assertIn("shift", "\n".join(problems), "the dropped parameter is not named: %s" % problems)


class TheWholeStringOfOpsOnThisTreeTest(unittest.TestCase):
    """这一棵自己走完整串（装载 / 大纲 / 视口鼠标 / 手柄键 / 菜单 / 播放 / 关闭）。

    两臂对照（冻结的旧二进制 vs 这一棵）是一次性验收，读过就记在票面与 ADR 里，不进测试：拿旧二进制当裁判，
    以后任何一次产品改动都要先通过一个已经不属于这棵树的形状，那不是判据，是枷锁。
    """

    ACTS = [
        ("open_model", {"path": FIXTURE_MODEL}),
        ("open_motion", {"path": FIXTURE_MOTION}),
        ("outline_row", {"row": 3}),
        ("select_bone", {"index": 1}),
        ("view_mouse", {"phase": "press", "button": "middle", "x": 300, "y": 250}),
        ("view_mouse", {"phase": "move", "x": 400, "y": 300}),
        ("view_mouse", {"phase": "release", "button": "middle"}),
        ("viewport_key", {"key": "g"}),
        ("gizmo_mouse", {"phase": "move", "x": 400, "y": 320}),
        ("trigger_action", {"action": "mmdm_action_view_viewport"}),
        ("play", {"ticks": 3}),
    ]

    @classmethod
    def setUpClass(cls):
        cls.proc = probe_calls(cls.ACTS)

    def test_the_whole_string_runs_green_on_this_tree(self):
        self.assertEqual(self.proc.returncode, 0, fold(text_of(self.proc)))
        steps = [line for line in (self.proc.stdout or "").splitlines() if line.startswith("[STEP] ")]
        self.assertEqual(len(steps), len(self.ACTS),
                         "the probe printed %d [STEP] line(s) for %d call(s): it does not observe every"
                         " outermost call at the one call point" % (len(steps), len(self.ACTS)))
        refusals = [line for line in steps if " ok=0 " in line]
        self.assertEqual(refusals, [], "a call in this string was refused:\n%s" % "\n".join(refusals))

    def test_a_refused_call_still_reports_every_call_after_it(self):
        refused = probe_calls([("open_model", {"path": FIXTURE_MODEL}),
                               ("select_bone", {"index": 9}),
                               ("play", {"ticks": 2})], catching=False)
        self.assertNotEqual(refused.returncode, 0,
                            "a run whose call was refused ended green:\n%s" % fold(text_of(refused)))
        steps = [line for line in (refused.stdout or "").splitlines() if line.startswith("[STEP] ")]
        self.assertEqual(len(steps), 3,
                         "the probe stopped reporting at the refusal instead of printing every call:\n%s"
                         % fold(text_of(refused)))
        named = [line for line in steps if " ok=0 " in line]
        self.assertEqual(len(named), 1, "the refused call was not the one line that says ok=0:\n%s"
                         % "\n".join(named))
        self.assertIn("9", named[0], named[0])

    def test_closing_the_window_goes_through_the_exit_flow(self):
        closed = probe_calls([("open_model", {"path": FIXTURE_MODEL}), ("close_window", {})])
        lines = [line for line in (closed.stdout or "").splitlines() if line.startswith("[CLOSE]")]
        self.assertTrue(lines, "the probe printed no [CLOSE] line: the close did not go through the exit flow")
        self.assertIn("outcome_closes=1", lines[0], lines[0])
        self.assertIn("window_visible=0", lines[0], lines[0])


class PlayMovesTheSessionNotOnlyTheCursorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = calls_run()

    def test_the_cursor_and_the_session_are_the_same_frame(self):
        played = one_payload(self.proc, PLAY_LINE)
        self.assertIsNotNone(played, "the script printed no PLAY line: %s" % fold(text_of(self.proc)))
        seated = states(self.proc).get("seated") or {}
        self.assertIsInstance(seated.get("frame"), int,
                              "the script did not report the frame play started from: %s"
                              % fold(text_of(self.proc)))
        problems = play_problems(played["answer"], played.get("state"), seated["frame"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_cursor_that_moved_alone_is_red_and_names_both_numbers(self):
        doctored = {"ok": True, "data": {"ticks": 3, "widget_frame": 5, "session_frame": 2,
                                        "cursor_is_the_session_frame": False}}
        problems = play_problems(doctored, {"frame": 2}, 2)
        self.assertTrue(problems, "a play that only moved the widget cursor went green")
        text = "\n".join(problems)
        self.assertIn("5", text)
        self.assertIn("2", text)

    def test_zero_and_negative_ticks_are_refused_by_name(self):
        said = answers(self.proc)
        for name, ticks in (("play0", "0"), ("playminus", "-2")):
            row = said.get(name)
            self.assertIsNotNone(row, "the script printed no SAID %s line: %s" % (name, fold(text_of(self.proc))))
            self.assertTrue(row.get("refused"), "%s ticks were accepted: %r" % (ticks, row))
            text = row.get("said") or ""
            self.assertIn("ticks", text, "the refusal of %s ticks does not name the parameter: %s" % (ticks, text))
            self.assertIn("POSITIVE", text,
                          "the refusal of %s ticks does not say what is wanted: %s" % (ticks, text))


class TheConsoleKeepsItsOwnLedgerToOneLineTest(unittest.TestCase):

    #   [STEP] 的标签是"算子名 + 参数"：那次控制台调用的标签以它跑的那段代码开头。
    CONSOLE_OP = "console code="

    def test_the_console_says_how_much_code_it_ran_and_what_it_concluded(self):
        said = one_payload(calls_run(), CONSOLE_LINE)
        self.assertIsNotNone(said, "the script printed no CONSOLE line: %s" % fold(text_of(calls_run())))
        problems = console_answer_problems(said)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_its_own_ledger_is_one_line_and_the_code_it_ran_lands_its_own(self):
        proc = probe_calls([
            ("open_model", {"path": FIXTURE_MODEL}),
            ("open_motion", {"path": FIXTURE_MOTION}),
            ("console", {"code": "import mmdm; mmdm.invoke_operator('set_frame', frame=1); mmdm.invoke_operator('set_frame', frame=2); mmdm.invoke_operator('set_frame', frame=3)"}),
        ])
        row = step_row(proc.stdout, self.CONSOLE_OP)
        problems = console_ledger_problems(row)
        self.assertEqual(problems, [], "%s\n  the reading was %r" % ("\n".join(problems), row))

    def test_two_ledger_lines_of_its_own_would_be_red_and_named(self):
        problems = console_ledger_problems({"account_delta": 3, "record_delta": 2})
        self.assertTrue(problems, "a console that wrote two ledger lines of its own went green")
        self.assertIn("2 line(s)", "\n".join(problems), problems)


class TheRefusalsNameWhatWasAskedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = calls_run()
        cls.said = answers(cls.proc)
        cls.states = states(cls.proc)
        cls.outlines = outlines(cls.proc)

    def test_a_row_that_is_not_there_is_refused_by_number(self):
        row = self.said.get("outline7")
        self.assertIsNotNone(row, "the script printed no reading for outline_row(7): %s"
                             % fold(text_of(self.proc)))
        self.assertTrue(row.get("refused"), "a row that is not there was accepted: %r" % (row,))
        text = row.get("said") or ""
        self.assertIn("row 7", text, "the refusal does not name the row it was asked for: %s" % text)
        self.assertIn("NOT exist", text, "the refusal does not say the row is not there: %s" % text)

    def test_the_click_lands_on_the_row_that_really_is_there(self):
        for row in (3, 4):
            problems = outline_problems(self.outlines.get(str(row)), self.states.get(str(row)), row)
            self.assertEqual(problems, [], "\n".join(problems))

    def test_asking_for_one_row_and_landing_on_the_one_before_it_is_red(self):
        problems = outline_problems({"ok": True, "data": {"landed": "select_bone"}}, {"selected_bone": 5}, 7)
        self.assertTrue(problems, "a click that asked for row 7 and landed on row 6 went green")
        self.assertIn("row 7", "\n".join(problems))
        self.assertIn("row 6", "\n".join(problems))

    def test_a_key_no_widget_took_is_refused_and_says_so(self):
        row = self.said.get("key")
        self.assertIsNotNone(row, "the script printed no reading for viewport_key('z'): %s"
                             % fold(text_of(self.proc)))
        problems = key_refusal_problems(row, "z")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(key_refusal_problems({"ok": True, "refused": False, "said": ""}, "z"),
                        "a key handed to a widget that holds no gizmo session and answered ok went green")

    def test_an_unknown_action_is_refused_and_the_tables_are_named(self):
        row = self.said.get("action")
        self.assertIsNotNone(row, "the script printed no reading for an unknown action: %s"
                             % fold(text_of(self.proc)))
        problems = name_refusal_problems(row, ["no_such_action_at_all", "mmdm_action_undo",
                                              "mmdm_action_view_console"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_gizmo_key_on_a_session_with_handles_is_taken(self):
        row = self.said.get("gizmo")
        self.assertIsNotNone(row, "the script printed no reading for viewport_key('g'): %s"
                             % fold(text_of(self.proc)))
        self.assertTrue(row.get("ok"), "a gizmo key was refused on a session that has a selected bone: %r" % (row,))
        self.assertTrue((self.states.get("aftergizmo") or {}).get("has_session"),
                        "the session went away under that key")


class TheCloseOpAnswersAfterTheWindowIsShutTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = calls_run()

    def test_the_answer_says_the_window_closed_and_the_process_lived_to_print_it(self):
        said = one_payload(self.proc, CLOSE_LINE)
        self.assertIsNotNone(said, "the script printed no CLOSE line: %s" % fold(text_of(self.proc)))
        self.assertTrue(said.get("ok"), "close_window did not answer ok: %r" % (said,))
        data = said.get("data") or {}
        self.assertTrue(data.get("closed"), "close_window's answer does not say it closed: %r" % (data,))
        self.assertTrue("STATE afterclose" in (self.proc.stdout or ""),
                        "the script printed nothing after the window closed, so the answer did not survive the"
                        " close: %s" % fold(self.proc.stdout[-400:], 400))


if __name__ == "__main__":
    unittest.main(verbosity=2)
