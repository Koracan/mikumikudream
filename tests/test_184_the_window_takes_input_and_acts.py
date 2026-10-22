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

#: 基线那一份二进制：票面点名的那个文件，路径靠候选表找（worktree 里它在 .dsh/tmp 下，主检出里也一样）。
BASELINE_ENV = "MMDM_GUI_BASELINE"
BASELINE_NAME = "baseline-01-02-mmdm_gui.exe"

STEP_LINE = re.compile(r"^\[STEP\] window op (?P<index>\d+) ")
CELL_TEXT = re.compile(r"(?P<key>\b[a-z_]+)=(?P<value>-?\d+(?:\.\d+)?)")
READ_TIME = re.compile(r"\(read [0-9.]+ ms\)")
PLAY_LINE = re.compile(r"^PLAY (?P<json>\{.*\})$")
CONSOLE_LINE = re.compile(r"^CONSOLE (?P<json>\{.*\})$")
SAID_LINE = re.compile(r"^SAID (?P<name>\S+) (?P<json>\{.*\})$")
CLOSE_LINE = re.compile(r"^CLOSE (?P<json>\{.*\})$")
VERSION_LINE = re.compile(r"^PYVERSION (?P<value>.*)$")
PREFIX_LINE = re.compile(r"^PYPREFIX (?P<value>.*)$")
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


def baseline_candidates():
    explicit = os.environ.get(BASELINE_ENV, "").strip()
    if explicit:
        return [explicit], True
    paths = []
    for up in range(0, 4):
        upper = os.path.abspath(os.path.join(ROOT, *([".."] * up))) if up else ROOT
        paths.append(os.path.join(upper, ".dsh", "tmp", BASELINE_NAME))
    for up in range(1, 4):
        upper = os.path.abspath(os.path.join(ROOT, *([".."] * up)))
        paths.append(os.path.join(upper, "tmp", BASELINE_NAME))
    return paths, False


def the_baseline_exe():
    paths, explicit = baseline_candidates()
    for path in paths:
        if os.path.isfile(path):
            return path
    if explicit:
        raise AssertionError(
            "$%s was given explicitly but it is not a file: %s"
            "\n  explicitly given yet pointing nowhere is red, not a skip: this module compares this tree's"
            " window against a build from before this change, and a silent skip there is a criterion that"
            " stopped judging." % (BASELINE_ENV, paths[0]))
    return None


def skip_without_baseline():
    paths, _explicit = baseline_candidates()
    return unittest.SkipTest(
        "this criterion compares two builds and the one from before tickets 03/04 is not here."
        "\n  what is missing: %s, a build from before this change (it does not declare the eight names)."
        "\n  where it was looked for: %s"
        "\n  how to get it: build 758209e8 in the main checkout and copy its build/mmdm_gui.exe to"
        " %s, or point $%s at that file."
        % (BASELINE_NAME, ", ".join(paths), os.path.join(".dsh", "tmp", BASELINE_NAME), BASELINE_ENV))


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


def before_arm_problems(document):
    """对照臂必须是"改之前"那一份：它要是已经有这八个名字，这一趟比对就是空转。"""
    problems = []
    for name, _params in THE_EIGHT:
        if entry_named(document, name) is not None:
            problems.append("the arm this module calls the baseline already ships %r: comparing the two would"
                            " prove nothing (point $%s at a build from before this change)" % (name, BASELINE_ENV))
    return problems


# ---------------------------------------------------------------------------------------------------------------
# 二、两个臂逐行比对
# ---------------------------------------------------------------------------------------------------------------

def version_reading(exe):
    """那个臂自己报的"我是哪个解释器"：版本串与前缀，只从它自己那条 Python 出口读。"""
    script = write_script("versions.py", 'import sys\nprint("PYVERSION " + sys.version)\n'
                                         'print("PYPREFIX " + sys.prefix)\n')
    proc = run_arm(exe, "python", "--script", script)
    version, prefix = "", ""
    for line in (proc.stdout or "").splitlines():
        match = VERSION_LINE.match(line.strip())
        if match:
            version = match.group("value").strip()
        match = PREFIX_LINE.match(line.strip())
        if match:
            prefix = match.group("value").strip()
    if not version or not prefix:
        raise AssertionError("the arm %s did not report its own interpreter (version=%r prefix=%r): that exit"
                             " printed %s" % (exe, version, prefix, fold(text_of(proc))))
    return {"version": version, "prefix": prefix}


def the_machine_cells(exe, reading):
    """这台机器那几格：可执行文件自己所在的目录、它装载的那个解释器（版本串与前缀）。都是产品自报的。"""
    cells = []
    directory = os.path.dirname(os.path.abspath(exe))
    for value in (directory, directory.replace("\\", "/"), directory.replace("/", "\\")):
        cells.append(value)
    for raw in (reading["version"], reading["prefix"]):
        for value in (raw, raw.replace("\\", "/"), raw.replace("/", "\\")):
            cells.append(value)
    return [value for value in cells if value]


#   这一步的标签说的是"这一次输入是怎么写的"：冻结的那一份交一个旧动词串，今天这一棵交算子名加参数。
#   归一化只到这一格为止：它后面每一格（ok / status / action / command / 账 / 上传 / 状态 / message）照旧比。
STEP_LABEL = re.compile(r"^(\[STEP\] window op \d+ ).*?( ok=.*)$")

#   探针自己那段"这一跑是怎么被驱动的"前言（两条输入各写一份）。它说的是输入形态，不是做了什么：
#   整段连同它的续行一起不算。每一行以标签开头的（也就是产品自报的每一条事实）照旧逐字节比。
THE_INPUT_FORM_PREAMBLE = re.compile(
    r"^\[INFO\] gui window probe: (?:below are the RAW verdicts|the input of this run is)")


def masked_lines(text, exe, reading):
    """事实行只掩产品自己声明为读数的时长格；说"这台机器"的那几行再掩掉它自报的那几格。"""
    cells = the_machine_cells(exe, reading)
    out = []
    skipping = False
    for line in (text or "").split("\n"):
        if THE_INPUT_FORM_PREAMBLE.match(line):
            skipping = True
            continue
        if skipping:
            if line.startswith("["):
                skipping = False
            else:
                continue
        line = STEP_LABEL.sub(lambda match: match.group(1) + "<how the input was written>" + match.group(2), line)
        line = CELL_TEXT.sub(
            lambda match: match.group("key") + "=<ms>" if match.group("key").endswith("_ms") else match.group(0),
            line)
        line = READ_TIME.sub("(read <ms> ms)", line)
        if line.startswith("[INFO]") or line.startswith("[WARN]"):
            for value in cells:
                line = line.replace(value, "<this-machine>")
        out.append(line)
    return out


def parity_problems(left_text, right_text, left_exe, left_reading, right_exe, right_reading, what):
    """两个臂的输出逐行对：空 = 它们说同一件事。"""
    left = masked_lines(left_text, left_exe, left_reading)
    right = masked_lines(right_text, right_exe, right_reading)
    problems = []
    for index in range(max(len(left), len(right))):
        one = left[index] if index < len(left) else "<no line>"
        other = right[index] if index < len(right) else "<no line>"
        if one == other:
            continue
        problems.append("%s: line %d is not the same on the two arms\n  this tree: %r\n  the baseline: %r"
                        % (what, index + 1, one[:400], other[:400]))
        if len(problems) >= 3:
            problems.append("%s: (the rest is not printed; the two outputs are %d and %d lines long)"
                            % (what, len(left), len(right)))
            break
    return problems


def step_rows(stdout):
    """探针那一串操作的事实行，按 op 文本找：{op 文本 -> 那一行的几格}。"""
    rows = {}
    for line in (stdout or "").splitlines():
        stripped = line.strip()
        if STEP_LINE.match(stripped) is None:
            continue
        body = stripped.split(" ok=", 1)[0][len("[STEP] window op "):]
        index, _, operation = body.partition(" ")
        row = {"index": int(index), "op": operation}
        for cell in CELL_TEXT.finditer(stripped):
            if "." not in cell.group("value"):
                row[cell.group("key")] = int(cell.group("value"))
        status = STEP_STATUS.search(stripped)
        if status is not None:
            row["ok"] = status.group("ok") == "1"
            row["status"] = status.group("status")
            row["command"] = status.group("command")
        rows[operation] = row
    return rows


def row_of(stdout, prefix):
    for operation, row in step_rows(stdout).items():
        if operation.startswith(prefix):
            return row
    return None


# ---------------------------------------------------------------------------------------------------------------
# 三、那条 Python 出口上的调用
# ---------------------------------------------------------------------------------------------------------------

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


#   冻结的旧二进制只认方言串（基线臂），今天这一棵收的是一份脚本。同一个操作的两份写法一一对上：
#   两列说的是同一件事，换的只是这一次输入怎么写的。不在表里的串会让这一臂当场红，而不是静默跑空。
SCRIPT_LINE = {
    "open-model:" + FIXTURE_MODEL: "mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
    "open-motion:" + FIXTURE_MOTION: "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION,
    "outline:3": "mmdm.invoke_operator('outline_row', row=3)",
    "outline:1": "mmdm.invoke_operator('outline_row', row=1)",
    "outline:0": "mmdm.invoke_operator('outline_row', row=0)",
    "outline:9": "mmdm.invoke_operator('outline_row', row=9)",
    "select:1": "mmdm.invoke_operator('select_bone', index=1)",
    "view-mouse:press:middle:300,250":
        "mmdm.invoke_operator('view_mouse', phase='press', button='middle', x=300, y=250)",
    "view-mouse:move:400,300": "mmdm.invoke_operator('view_mouse', phase='move', x=400, y=300)",
    "view-mouse:move:420,280": "mmdm.invoke_operator('view_mouse', phase='move', x=420, y=280)",
    "view-mouse:release:middle":
        "mmdm.invoke_operator('view_mouse', phase='release', button='middle')",
    "view-mouse:wheel:2:359,332":
        "mmdm.invoke_operator('view_mouse', phase='wheel', x=359, y=332, steps=2)",
    "view-mouse:press:middle:shift:300,250":
        "mmdm.invoke_operator('view_mouse', phase='press', button='middle', x=300, y=250, shift='on')",
    "view-mouse:press:left:300,250":
        "mmdm.invoke_operator('view_mouse', phase='press', button='left', x=300, y=250)",
    "key:g": "mmdm.invoke_operator('viewport_key', key='g')",
    "key:r": "mmdm.invoke_operator('viewport_key', key='r')",
    "key:z": "mmdm.invoke_operator('viewport_key', key='z')",
    "key:return": "mmdm.invoke_operator('viewport_key', key='return')",
    "key:escape": "mmdm.invoke_operator('viewport_key', key='escape')",
    "gizmo-mouse:move:400,320": "mmdm.invoke_operator('gizmo_mouse', phase='move', x=400, y=320)",
    "gizmo-mouse:move:410,330": "mmdm.invoke_operator('gizmo_mouse', phase='move', x=410, y=330)",
    "gizmo-mouse:move:400,330": "mmdm.invoke_operator('gizmo_mouse', phase='move', x=400, y=330)",
    "gizmo-mouse:press:20,20": "mmdm.invoke_operator('gizmo_mouse', phase='press', x=20, y=20)",
    "trigger:mmdm_action_view_viewport":
        "mmdm.invoke_operator('trigger_action', action='mmdm_action_view_viewport')",
    "trigger:mmdm_action_view_timeline":
        "mmdm.invoke_operator('trigger_action', action='mmdm_action_view_timeline')",
    "trigger:mmdm_action_view_panels":
        "mmdm.invoke_operator('trigger_action', action='mmdm_action_view_panels')",
    "trigger:mmdm_action_undo": "mmdm.invoke_operator('trigger_action', action='mmdm_action_undo')",
    "console:import mmdm; mmdm.invoke_operator('set_frame', frame=4);"
    " mmdm.invoke_operator('select_bone', index=1); mmdm.invoke_operator('undo')":
        "mmdm.invoke_operator('console', code=\"import mmdm; mmdm.invoke_operator('set_frame', frame=4);"
        " mmdm.invoke_operator('select_bone', index=1); mmdm.invoke_operator('undo')\")",
    "console:1+1": "mmdm.invoke_operator('console', code='1+1')",
    "console:a_name_that_was_never_defined":
        "mmdm.invoke_operator('console', code='a_name_that_was_never_defined')",
    "play:3": "mmdm.invoke_operator('play', ticks=3)",
    "close-window": "mmdm.invoke_operator('close_window')",
}


def script_line_of(op):
    line = SCRIPT_LINE.get(op)
    if line is None:
        raise AssertionError("this op has no script spelling in this file: %r (every op of the frozen arm has to"
                             " say the same thing on today's arm)" % (op,))
    return line


def probe_run(ops):
    key = ("probe",) + tuple(ops)
    if key not in _RUNS:
        lines = ["import mmdm"] + [script_line_of(op) for op in ops]
        path = write_script("probe-%d.py" % len(_RUNS), "\n".join(lines) + "\n")
        _RUNS[key] = run_gui("window_probe", "--profile", "none", "--script", path)
    return _RUNS[key]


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


class TheBeforeArmTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.path = the_baseline_exe()
        if cls.path is None:
            raise skip_without_baseline()
        cls.before = face_of(cls.path)

    def test_that_arm_really_is_the_one_from_before_this_change(self):
        problems = before_arm_problems(self.before)
        self.assertEqual(problems, [], "\n".join(problems))


class TheWindowDoesTheSameThingAsBeforeTest(unittest.TestCase):

    OPENS = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION]
    ACTS = OPENS + [
        "outline:3", "outline:1", "outline:0", "select:1",
        "view-mouse:press:middle:300,250", "view-mouse:move:400,300", "view-mouse:release:middle",
        "view-mouse:wheel:2:359,332",
        "view-mouse:press:middle:shift:300,250", "view-mouse:move:420,280", "view-mouse:release:middle",
        "view-mouse:press:left:300,250", "outline:3",
        "key:g", "gizmo-mouse:move:400,320", "key:return",
        "key:r", "gizmo-mouse:move:410,330", "key:return",
        "key:g", "gizmo-mouse:move:400,330", "key:escape",
        "gizmo-mouse:press:20,20",
        "trigger:mmdm_action_view_viewport", "trigger:mmdm_action_view_timeline",
        "trigger:mmdm_action_view_panels", "trigger:mmdm_action_undo",
        "console:import mmdm; mmdm.invoke_operator('set_frame', frame=4);"
        " mmdm.invoke_operator('select_bone', index=1); mmdm.invoke_operator('undo')",
        "play:3",
        "console:1+1",
    ]
    REFUSES = OPENS + ["outline:9", "key:z", "console:a_name_that_was_never_defined"]
    CLOSES = OPENS + ["close-window"]

    @classmethod
    def setUpClass(cls):
        cls.baseline = the_baseline_exe()
        if cls.baseline is None:
            raise skip_without_baseline()
        cls.here_reading = version_reading(the_exe())
        cls.there_reading = version_reading(cls.baseline)

    def arm_problems(self, name, ops):
        here = probe_run(ops)
        there = run_arm(self.baseline, "window_probe", "--profile", "none",
                        *[item for op in ops for item in ("--op", op)])
        problems = parity_problems(here.stdout, there.stdout, the_exe(), self.here_reading, self.baseline,
                                   self.there_reading, "%s: stdout" % name)
        problems += parity_problems(here.stderr, there.stderr, the_exe(), self.here_reading, self.baseline,
                                    self.there_reading, "%s: stderr" % name)
        if here.returncode != there.returncode:
            problems.append("%s: this tree answered rc=%d and the baseline rc=%d"
                            % (name, here.returncode, there.returncode))
        return problems

    def test_the_green_string_of_ops_holds_on_both_arms(self):
        problems = self.arm_problems("acts", self.ACTS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(probe_run(self.ACTS).returncode, 0,
                         "the string of ops this criterion calls green is not green here: %s"
                         % fold(probe_run(self.ACTS).stderr))

    def test_the_named_refusals_are_the_same_word_for_word(self):
        problems = self.arm_problems("refuses", self.REFUSES)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(probe_run(self.REFUSES).returncode, 1,
                         "the three refusals this criterion names did not refuse: %s"
                         % fold(probe_run(self.REFUSES).stderr))

    def test_closing_the_window_goes_the_same_way_and_the_window_is_gone(self):
        problems = self.arm_problems("closes", self.CLOSES)
        self.assertEqual(problems, [], "\n".join(problems))
        closed = [line for line in (probe_run(self.CLOSES).stdout or "").splitlines()
                  if line.startswith("[CLOSE]")]
        self.assertTrue(closed, "the probe printed no [CLOSE] line: the close did not go through the exit flow")
        self.assertIn("outcome_closes=1", closed[0], closed[0])
        self.assertIn("window_visible=0", closed[0], closed[0])

    def test_a_changed_duration_is_not_a_difference_and_a_changed_fact_is(self):
        here = probe_run(self.ACTS)
        reading = self.here_reading
        durations = parity_problems(here.stdout.replace("op_ms=", "op_ms=9"), here.stdout, the_exe(), reading,
                                    the_exe(), reading, "a duration cell")
        self.assertEqual(durations, [], "a difference in one duration cell went red: the mask is too wide: %s"
                         % durations)
        broken = parity_problems(here.stdout.replace("account_delta=3", "account_delta=2"), here.stdout,
                                 the_exe(), reading, the_exe(), reading, "a fact cell")
        self.assertTrue(broken, "a changed accounting count went green: this comparison has no teeth")
        self.assertIn("account_delta", "\n".join(broken), broken)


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
    CONSOLE_OP = "console code=import mmdm;"

    def test_the_console_says_how_much_code_it_ran_and_what_it_concluded(self):
        said = one_payload(calls_run(), CONSOLE_LINE)
        self.assertIsNotNone(said, "the script printed no CONSOLE line: %s" % fold(text_of(calls_run())))
        problems = console_answer_problems(said)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_its_own_ledger_is_one_line_and_the_code_it_ran_lands_its_own(self):
        row = row_of(probe_run(TheWindowDoesTheSameThingAsBeforeTest.ACTS).stdout, self.CONSOLE_OP)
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
