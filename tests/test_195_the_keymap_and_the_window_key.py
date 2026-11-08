#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口那条按键入口（带修饰键）与它读的那份键位表，一步都离不开真窗口。
"""票 05：一份键位表，两个读者；Ctrl+Z / Ctrl+Shift+Z；栈空时那句点名的话；菜单项的可按状态；
焦点在文本输入框时按键归输入框；既有视口那条按键入口照旧。

一次窗口进程走完整串（窗口那条路），另起一台没有窗口的宿主读同一批会话算子（无窗口那条路）。
期望值全部来自产品自报的格子：键位表那条读数（表里每一行，与菜单项此刻真的带着的组合并排放着）、
每次按键的答案、会话状态文档的 undo_depth / undo_cursor、探针的 [MENU] 行，以及那句点名的拒绝。
不读 src/ 下的任何文本、不取时间、不看这台机器当时多忙。
票 21c：删了「with_a_menu_shortcut / the_two_readers_agree 这两个计数器都等于 count」——同义反复：count 就是表长，
那两个计数器由同一份表算出，产品换一种同样正确的实现两侧仍是一份读数。逐行的 menu_shortcut 与 same_combination 留下。
重新立的条件：那两个计数器不再由同一份表算出（各自独立来源）。
票 09：g / r 从视口的按键处理搬进键位表，所以第六条跟着改判——原来它判的是「窗口那条入口不去问表，g 归视口控件」，
那正是那张票要反过来的一件事；当时它判的是同一件事的正面：焦点在视口时 g 仍旧起得来，而这一下是窗口按表里那一行派发的
（keymap_consulted、action 与表里那一行一致）；Esc 不在表里，仍旧由视口控件自己收下。
票 03：Esc 也搬进了键位表（换轴那三个键一起），所以第六条第二次改判，仍然是同一件事的正面、而且更严：
g 与 Esc 各判一次「走了表、落到表里那一行、答案是哪一种手势（translate / cancel）、焦点控件没有把键收走」。
原来那一半判的是「keymap_consulted 是 False 且焦点控件收下了 Esc」——那是这张票要反过来的一件事，留着它就会挡住
产品该走的方向。判的形状没有变松：两条路各判一次，每一条都多了一格 gesture 与一格「焦点控件没收走」。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from door_support import door  # noqa: E402

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t195-keymap")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

UNDO = "mmdm_action_undo"
REDO = "mmdm_action_redo"
PLAY_PAUSE = "mmdm_action_play_pause"
BONES = "mmdm_action_view_bones"
THE_THREE = {UNDO, REDO, PLAY_PAUSE}
# 票面明写的那三条：Ctrl+Z 撤销、Ctrl+Shift+Z 重做、C 开关骨骼叠加层。Qt 给它们的拼法就是这个。
PROMISED = {UNDO: ("ctrl+z", "Ctrl+Z"), REDO: ("ctrl+shift+z", "Ctrl+Shift+Z"), BONES: ("c", "C")}
CONSOLE_INPUT = "mmdm_console_input"

SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def cell():
    return mmdm.invoke_operator("state")["data"]


def cells():
    state = cell()
    return {"depth": state.get("undo_depth"), "cursor": state.get("undo_cursor"), "dirty": state.get("dirty")}


def keymap():
    return mmdm.invoke_operator("keymap")["data"]


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}

    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


#   栈空那两条（以及键位表里那两个"按不动"的行）读的是还没装模型的那份会话：开场那几次调用
#   （DOOR）会往撤销栈里记两条（装模型一次、装动作一次），所以它们排在它前面。
say("KEYMAP empty", keymap())
say("CELLS empty", cells())
say("SAID empty_undo", said("window_key", key="z", ctrl=True))
say("SAID empty_redo", said("window_key", key="z", ctrl=True, shift=True))
say("CELLS afterempty", cells())
for _name, _params in DOOR:
    mmdm.invoke_operator(_name, **_params)
say("CELLS opened", cells())
say("SAID select", said("select_bone", index=0))
say("SAID keypose", said("keypose", bone="None", frame=0))
say("CELLS edited", cells())
say("KEYMAP edited", keymap())
say("SAID undo_key", said("window_key", key="z", ctrl=True))
say("CELLS undone", cells())
say("SAID redo_key", said("window_key", key="z", ctrl=True, shift=True))
say("CELLS redone", cells())
say("SAID viewport_g", said("viewport_key", key="g"))
say("SAID viewport_escape", said("viewport_key", key="escape"))
say("SAID window_g", said("window_key", key="g"))
say("SAID window_escape", said("window_key", key="escape"))
say("CELLS afterviewport", cells())
say("SAID console_on", said("switch_panel", panel="console", on="on"))
say("SAID typing", said("window_key", key="z"))
say("SAID typing_again", said("window_key", key="q"))
say("SAID input_undo", said("window_key", key="z", ctrl=True))
say("CELLS in_input", cells())
say("SAID console_off", said("switch_panel", panel="console", on="off"))
say("SAID undo_after_console", said("window_key", key="z", ctrl=True))
say("CELLS after_console", cells())
say("SAID play_pause_on", said("window_key", key="p", ctrl=True))
say("SAID play_pause_off", said("window_key", key="p", ctrl=True))
say("CELLS beforec", cells())
say("SAID window_c_on", said("window_key", key="c"))
say("SAID console_on_c", said("switch_panel", panel="console", on="on"))
say("SAID typing_c", said("window_key", key="c"))
say("SAID console_off_c", said("switch_panel", panel="console", on="off"))
say("SAID window_c_off", said("window_key", key="c"))
say("CELLS afterc_off", cells())
#   把游标退到底：这时"没有可撤销的、有一条可重做的"才是真的。开场那几次调用往撤销栈里记了两条
#   （装模型一次、装动作一次），所以退到底要按几下由栈自己说，不写成一个数。
_undo_last = None
for _step in range(64):
    if cells()["cursor"] == 0:
        break
    _undo_last = said("window_key", key="z", ctrl=True)
say("SAID undo_before_last", _undo_last if _undo_last is not None else {"ok": True, "data": {"landed": "empty"}})
say("KEYMAP last", keymap())
say("CELLS last", cells())
'''

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")
MENU_ROW = re.compile(
    r"^\[MENU\] window menu (?:(?P<tag>after-ops) )?row (?P<name>\S+) "
    r"landing=(?P<landing>\S+) target=(?P<target>\S+) args=(?P<args>\S+) "
    r"checkable=(?P<checkable>[01]) checked=(?P<checked>[01]) enabled=(?P<enabled>[01])$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_script(body):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "keymap.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    script = write_script(SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
                          .replace("DOOR", repr(tuple(door(MODEL, MOTION)))))
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is not None:
            out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def reading(proc, tag, name):
    for found_tag, found_name, payload in readings(proc):
        if found_tag == tag and found_name == name:
            return payload
    raise AssertionError("the script printed no %r reading for %r: %s" % (tag, name, fold(text_of(proc))))


def cells(proc, name):
    return reading(proc, "CELLS", name)


def said(proc, name):
    return reading(proc, "SAID", name)


def keymap(proc, name):
    return reading(proc, "KEYMAP", name)


#  一次 window_key 的 [STEP] 行：产品那句话里的那一格（显示声明的第四个开关的两态）。
STEP_ROW = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
                      r".*message=(?P<message>.*)$")
BONES_SWITCH = re.compile(r"\boverlay=(on|off)\b")


def switch_after_each_press(blob, key):
    """每一次 window_key key=<key> 之后那句话里的开关：'on' / 'off'，那句话没报这一格时是 None。"""
    found = []
    for line in (blob or "").splitlines():
        match = STEP_ROW.match(line.strip())
        if match is None or match.group("op").strip() != "window_key key=%s" % key:
            continue
        switch = BONES_SWITCH.search(match.group("message") or "")
        found.append(switch.group(1) if switch else None)
    return found


def press_problems(blob, key, wanted=("on", None, "off")):
    """这一串按键之后那句话里的开关对不对：喂哪一份读数进来，红绿就跟着它走。"""
    presses = switch_after_each_press(blob, key)
    if len(presses) != len(wanted):
        return ["this run pressed %s %d time(s) and %d step reading(s) report the switch: %r"
                % (key, len(wanted), len(presses), presses)]
    if list(presses) != list(wanted):
        return ["the presses report the switch as %r and it has to read %r (the first press flips it, the one"
                " that goes to a text input changes nothing, the next flips it back)" % (presses, list(wanted))]
    return []


def row_of(payload, action):
    for row in payload.get("table") or ():
        if row.get("action") == action:
            return row
    raise AssertionError("the keymap reading holds no row for %r: %r" % (action, payload))


def menu_rows(proc, after=False):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = MENU_ROW.match(line.strip())
        if match is None:
            continue
        fields = match.groupdict()
        if bool(fields["tag"]) != after:
            continue
        fields["enabled"] = fields["enabled"] == "1"
        out[fields["name"]] = fields
    return out


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



class TheKeymapAndTheWindowKeyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    # 一、一份键位表，两个读者
    def test_the_table_carries_the_three_rows_and_the_menu_carries_the_same_combination(self):
        empty = keymap(self.proc, "empty")
        actions = {row.get("action") for row in empty.get("table") or ()}
        self.assertEqual(sorted(THE_THREE - actions), [],
                         "the keymap's rows name %r, so one of undo / redo / play-pause has no key"
                         % (sorted(actions),))
        problems = []
        for action in sorted(THE_THREE):
            row = row_of(empty, action)
            if not row.get("menu"):
                problems.append("%s: the table names no menu row, so that row has only one reader" % action)
            if not row.get("menu_target"):
                problems.append("%s: the menu row it names lands on nothing" % action)
            if not row.get("menu_shortcut"):
                problems.append("%s: the menu item carries no shortcut at all" % action)
            if row.get("same_combination") is not True:
                problems.append("%s: the menu item carries %r while the table names %r"
                                % (action, row.get("menu_shortcut"), row.get("command")))
            if action in PROMISED:
                command, shortcut = PROMISED[action]
                if row.get("command") != command:
                    problems.append("%s: the table gives it %r, and this ticket promises %r"
                                    % (action, row.get("command"), command))
                if row.get("menu_shortcut") != shortcut:
                    problems.append("%s: the menu shows %r, and this ticket promises %r"
                                    % (action, row.get("menu_shortcut"), shortcut))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_key_lands_on_the_menu_row_the_table_names(self):
        """表里那一行的两个读者说的是同一件事：菜单项带着那个组合，按那个键落的就是那一行的事。"""
        problems = []
        for action, reading_name in ((UNDO, "undo_key"), (REDO, "redo_key"), (PLAY_PAUSE, "play_pause_on")):
            row = row_of(keymap(self.proc, "edited"), action)
            pressed = said(self.proc, reading_name)
            data = pressed.get("data") or {}
            if pressed.get("ok") is not True:
                problems.append("%s: pressing %r was refused: %r"
                                % (action, row.get("command"), pressed.get("said")))
                continue
            if data.get("action") != action:
                problems.append("%s: the key %r landed on %r instead"
                                % (action, data.get("command"), data.get("action")))
            if data.get("landed") != row.get("menu_target"):
                problems.append("%s: the key %r landed %r while the menu row runs %r"
                                % (action, data.get("command"), data.get("landed"), row.get("menu_target")))
            if data.get("keymap_consulted") is not True:
                problems.append("%s: the key %r reached the window but the keymap was not consulted"
                                % (action, data.get("command")))
        self.assertEqual(problems, [], "\n".join(problems))

    # 二、Ctrl+Z / Ctrl+Shift+Z 各走一步（窗口那条路）
    def test_ctrl_z_undoes_exactly_one_step_in_the_window(self):
        #   开场那几步留下的条数由产品自己报（CELLS opened 就是它）：这里判的是这一次编辑涨了几格。
        empty = cells(self.proc, "opened")
        edited = cells(self.proc, "edited")
        undone = cells(self.proc, "undone")
        pressed = said(self.proc, "undo_key")
        self.assertIs(pressed.get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual((pressed.get("data") or {}).get("landed"), "undo")
        self.assertEqual((edited.get("depth"), edited.get("cursor")),
                         (empty.get("depth") + 1, empty.get("cursor") + 1),
                         "the edit did not leave exactly one undo entry: %r / %r -> %r / %r"
                         % (empty.get("depth"), empty.get("cursor"),
                            edited.get("depth"), edited.get("cursor")))
        self.assertEqual((undone.get("depth"), undone.get("cursor")), (edited.get("depth"), edited.get("cursor") - 1),
                         "Ctrl+Z did not step the undo cursor back by one: depth/cursor %r -> %r"
                         % ((edited.get("depth"), edited.get("cursor")),
                            (undone.get("depth"), undone.get("cursor"))))

    def test_ctrl_shift_z_puts_that_step_back_in_the_window(self):
        undone = cells(self.proc, "undone")
        redone = cells(self.proc, "redone")
        pressed = said(self.proc, "redo_key")
        self.assertIs(pressed.get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual((pressed.get("data") or {}).get("landed"), "redo")
        self.assertEqual((redone.get("depth"), redone.get("cursor")), (undone.get("depth"), undone.get("cursor") + 1),
                         "Ctrl+Shift+Z did not put the undone step back: depth/cursor %r -> %r"
                         % ((undone.get("depth"), undone.get("cursor")),
                            (redone.get("depth"), redone.get("cursor"))))

    # 二、同两件事在没有窗口的那条路上也成立
    def test_the_same_two_steps_run_on_a_host_with_no_window(self):
        port = PortOnAHostWithNoWindow(label="t195-no-window")
        try:
            if port.port is None:
                raise AssertionError("the host with no window opened no control port at all")

            def run(name, **params):
                return entry_answer(port, name, params)

            def cell():
                return run("state").get("data") or {}

            for name, params in door(MODEL, MOTION):
                answer = run(name, **params)
                self.assertEqual(answer.get("exit_code"), 0,
                                 "%s did not run on the host with no window: %r" % (name, answer))
            empty = cell()
            for name, params in (("select_bone", {"index": 0}), ("keypose", {"bone": "None", "frame": 0})):
                answer = run(name, **params)
                self.assertEqual(answer.get("exit_code"), 0,
                                 "%s did not run on the host with no window: %r" % (name, answer))
            edited = cell()
            self.assertEqual((edited.get("undo_depth"), edited.get("undo_cursor")),
                             (empty.get("undo_depth") + 1, empty.get("undo_cursor") + 1),
                             "the edit left the undo stack at depth %r / cursor %r on the host that has no"
                             " window (it was %r / %r): %r"
                             % (edited.get("undo_depth"), edited.get("undo_cursor"),
                                empty.get("undo_depth"), empty.get("undo_cursor"), edited))
            self.assertEqual(run("undo").get("exit_code"), 0, "the same step (undo) is refused without a window")
            undone = cell()
            self.assertEqual((undone.get("undo_depth"), undone.get("undo_cursor")),
                             (edited.get("undo_depth"), edited.get("undo_cursor") - 1),
                             "undo is not the step Ctrl+Z lands on: depth/cursor %r -> %r"
                             % ((edited.get("undo_depth"), edited.get("undo_cursor")),
                                (undone.get("undo_depth"), undone.get("undo_cursor"))))
            self.assertEqual(run("redo").get("exit_code"), 0, "the same step (redo) is refused without a window")
            redone = cell()
            self.assertEqual((redone.get("undo_depth"), redone.get("undo_cursor")),
                             (undone.get("undo_depth"), undone.get("undo_cursor") + 1),
                             "redo is not the step Ctrl+Shift+Z lands on: depth/cursor %r -> %r"
                             % ((undone.get("undo_depth"), undone.get("undo_cursor")),
                                (redone.get("undo_depth"), redone.get("undo_cursor"))))
        finally:
            port.close()

    # 三、栈空时按键得到点名的一句话
    def test_an_empty_stack_answers_by_name_instead_of_doing_nothing(self):
        empty = cells(self.proc, "empty")
        after = cells(self.proc, "afterempty")
        self.assertEqual((empty.get("depth"), empty.get("cursor")), (0, 0),
                         "this session did not start on an empty undo stack: %r" % (empty,))
        problems = []
        for name, combination, thing in (("empty_undo", "ctrl+z", "undo"),
                                         ("empty_redo", "ctrl+shift+z", "redo")):
            answer = said(self.proc, name)
            sentence = str(answer.get("said") or "")
            if answer.get("refused") is not True:
                problems.append("%s: pressing %r on an empty stack was not answered as a refusal: %r"
                                % (name, combination, answer))
                continue
            if combination not in sentence:
                problems.append("%s: the sentence does not name the key that was pressed (%r): %r"
                                % (name, combination, sentence))
            if thing not in sentence:
                problems.append("%s: the sentence does not name what could not happen (%r): %r"
                                % (name, thing, sentence))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual((after.get("depth"), after.get("cursor")), (0, 0),
                         "a key pressed on an empty stack moved the undo stack: %r" % (after,))

    # 四、撤销 / 重做菜单项的可按状态读撤销栈深度
    def test_the_undo_and_redo_rows_are_unusable_exactly_while_there_is_nothing_to_do(self):
        """那两个行能不能按，说的是栈自己那两格：游标下面没有一条时撤销按不动，游标顶上没有一条时重做按不动。

        三条读数各站一种栈（空的 / 满满的 / 退到底的），期望是"行与它那一步同真同假"，不是某两个绝对数。
        """
        problems = []
        for name in ("empty", "edited", "last"):
            payload = keymap(self.proc, name)
            stack = cells(self.proc, name)
            depth, cursor = stack.get("depth"), stack.get("cursor")
            if not isinstance(depth, int) or not isinstance(cursor, int):
                problems.append("the %s session reports no undo stack at all: %r" % (name, stack))
                continue
            enabled = {UNDO: cursor > 0, REDO: depth > cursor}
            observed = {action: row_of(payload, action).get("menu_row_enabled") for action in (UNDO, REDO)}
            if observed != enabled:
                problems.append("the %s session (depth %r / cursor %r) reports its undo / redo rows as %r, and"
                                " there are %d step(s) below the cursor and %d above it: %r"
                                % (name, depth, cursor, observed, cursor, depth - cursor, payload))
        empty, last = cells(self.proc, "empty"), cells(self.proc, "last")
        if (empty.get("depth"), empty.get("cursor")) != (0, 0):
            problems.append("the first of the three sessions is not the empty stack this arm needs: %r" % (empty,))
        if last.get("cursor") != 0:
            problems.append("the last of the three sessions did not step all the way back: %r" % (last,))
        after = menu_rows(self.proc, after=True)
        live = {action: (after.get(action) or {}).get("enabled") for action in (UNDO, REDO)}
        if live != {UNDO: False, REDO: True}:
            problems.append("the menu table at the end of the run reports %r, and the undo stack stands at"
                            " depth %r / cursor %r (nothing below the cursor, steps above it): %r"
                            % (live, last.get("depth"), last.get("cursor"), after))
        self.assertEqual(problems, [], "\n".join(problems))

    # 五、焦点在文本输入框时按键归输入框
    def test_a_text_input_keeps_its_keys(self):
        typed = said(self.proc, "typing")
        again = said(self.proc, "typing_again")
        input_undo = said(self.proc, "input_undo")
        in_input = cells(self.proc, "in_input")
        redone = cells(self.proc, "redone")
        problems = []
        data = typed.get("data") or {}
        if data.get("focus") != CONSOLE_INPUT:
            problems.append("opening the console did not put the keyboard in its input line (%r)"
                            % (data.get("focus"),))
        if data.get("keymap_consulted") is not False:
            problems.append("typing 'z' into the input consulted the keymap: %r" % (data,))
        if (typed.get("data") or {}).get("focus_input_chars") != 1:
            problems.append("typing 'z' into the input put %r character(s) there"
                            % ((typed.get("data") or {}).get("focus_input_chars"),))
        if (again.get("data") or {}).get("focus_input_chars") != 2:
            problems.append("typing a second character put %r character(s) there"
                            % ((again.get("data") or {}).get("focus_input_chars"),))
        undo_data = input_undo.get("data") or {}
        if undo_data.get("keymap_consulted") is not False:
            problems.append("Ctrl+Z reached the keymap while the input had the focus: %r" % (undo_data,))
        if undo_data.get("focus_is_a_text_input") is not True:
            problems.append("the answer does not say the focus was a text input: %r" % (undo_data,))
        if undo_data.get("focus_input_chars") != 0:
            problems.append("the input's own undo did not take Ctrl+Z (it still holds %r characters)"
                            % (undo_data.get("focus_input_chars"),))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual((in_input.get("depth"), in_input.get("cursor")),
                         (redone.get("depth"), redone.get("cursor")),
                         "a key aimed at the input moved the session's undo stack: %r -> %r"
                         % (redone, in_input))

    def test_the_window_takes_the_key_back_once_the_input_is_gone(self):
        """同一把钥匙、同一份会话：输入框收起来之后，那个键又归窗口。"""
        pressed = said(self.proc, "undo_after_console")
        data = pressed.get("data") or {}
        self.assertIs(pressed.get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual(data.get("focus"), "mmdm_viewport",
                         "closing the console did not give the keyboard back to the viewport: %r"
                         % (data.get("focus"),))
        self.assertIs(data.get("keymap_consulted"), True)
        self.assertEqual(data.get("landed"), "undo")

    # 五之二、C 键开 / 关骨骼叠加层：它改的是画面，不是编辑数据
    def test_the_c_key_carries_the_bone_overlay_row_of_the_table(self):
        """表里那一行说的是 c，菜单项带着 C，这个键落的正是那一行的事。"""
        command, shortcut = PROMISED[BONES]
        row = row_of(keymap(self.proc, "edited"), BONES)
        print("[T195-bones-key] %r" % (row,))
        problems = []
        if row.get("key") != command or row.get("command") != command:
            problems.append("%s: the table gives it the key %r (%r) and this batch promises %r"
                            % (BONES, row.get("key"), row.get("command"), command))
        if row.get("menu_shortcut") != shortcut:
            problems.append("%s: the menu item shows %r instead of %s"
                            % (BONES, row.get("menu_shortcut"), shortcut))
        if row.get("same_combination") is not True:
            problems.append("%s: the menu item and the table carry different combinations (%r / %r)"
                            % (BONES, row.get("menu_shortcut"), row.get("command")))
        if row.get("menu") != "mmdm_menu_view" or row.get("menu_target") != "render_display":
            problems.append("%s: it names the menu row %r / %r instead of the View menu's render_display row"
                            % (BONES, row.get("menu"), row.get("menu_target")))
        if row.get("menu_row_enabled") is not True:
            problems.append("%s: the menu row is grey right now" % BONES)
        for name in ("window_c_on", "window_c_off"):
            pressed = said(self.proc, name).get("data") or {}
            if pressed.get("action") != BONES:
                problems.append("%s: pressing c landed on %r instead of %s" % (name, pressed.get("action"), BONES))
            if pressed.get("landed") != "render_display":
                problems.append("%s: pressing c landed %r while the menu row runs render_display"
                                % (name, pressed.get("landed")))
            if pressed.get("keymap_consulted") is not True:
                problems.append("%s: the key reached the window but the keymap was not consulted" % name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_c_key_flips_the_switch_and_leaves_the_edit_data_alone(self):
        """按一次开、再按一次关，中间隔着一次"c 归输入框"：三次按键之后那句话里的开关是 on / 无 / off。"""
        before = cells(self.proc, "beforec")
        after = cells(self.proc, "afterc_off")
        presses = switch_after_each_press(text_of(self.proc), "c")
        print("[T195-bones-cells] before=%r after=%r presses=%r" % (before, after, presses))
        problems = press_problems(text_of(self.proc), "c", ["on", None, "off"])
        if (after.get("depth"), after.get("cursor")) != (before.get("depth"), before.get("cursor")):
            problems.append("the two presses moved the undo stack: depth/cursor %r -> %r"
                            % ((before.get("depth"), before.get("cursor")),
                               (after.get("depth"), after.get("cursor"))))
        if after.get("dirty") != before.get("dirty"):
            problems.append("the two presses changed the unsaved-changes cell: %r -> %r"
                            % (before.get("dirty"), after.get("dirty")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_changed_switch_reading_is_caught(self):
        """反证：把三次按键里那句话的开关改一处，同一份判据必须红。"""
        blob = text_of(self.proc)
        broken = (("the first press reported as off", blob.replace("overlay=on", "overlay=off", 1)),
                  ("the last press reported as on", blob.replace("overlay=off\n", "overlay=on\n", 1)),
                  ("one press dropped", "\n".join(line for line in blob.splitlines()
                                                   if "window_key key=c" not in line)))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertNotEqual(doctored, blob, "the criterion could not even build the counter-proof (%s)"
                                    % label)
                self.assertTrue(press_problems(doctored, "c", ["on", None, "off"]),
                                "the criterion stayed green on a reading whose %s was changed" % label)

    def test_a_text_input_keeps_the_c_key_too(self):
        """焦点在文本输入框里时 c 归输入框：它打出一个字，开关不动。"""
        opened = said(self.proc, "console_on_c").get("data") or {}
        typed = said(self.proc, "typing_c")
        print("[T195-bones-typing] %r / %r" % (opened, typed.get("data")))
        problems = []
        data = typed.get("data") or {}
        if data.get("focus") != CONSOLE_INPUT:
            problems.append("opening the console did not put the keyboard in its input line (%r)"
                            % (data.get("focus"),))
        if data.get("focus_is_a_text_input") is not True:
            problems.append("the answer does not say the focus was a text input: %r" % (data,))
        if data.get("keymap_consulted") is not False:
            problems.append("typing c into the input consulted the keymap: %r" % (data,))
        if data.get("action") or data.get("landed"):
            problems.append("typing c into the input still landed on %r / %r"
                            % (data.get("action"), data.get("landed")))
        if data.get("focus_input_chars") != 1:
            problems.append("typing c into the input put %r character(s) there"
                            % (data.get("focus_input_chars"),))
        self.assertEqual(problems, [], "\n".join(problems))

    # 六、视口那条按键路：g 与 Esc 各落在表里那一行上，落点是同一处手势入口
    def test_the_gesture_keys_come_from_the_table_and_land_on_the_one_gesture_entry(self):
        problems = []
        for name, key in (("viewport_g", "g"), ("viewport_escape", "escape")):
            answer = said(self.proc, name)
            if answer.get("ok") is not True:
                problems.append("the viewport no longer takes the key %r: %r" % (key, answer.get("said")))
        for key, wanted_gesture, reading_name in (("g", "translate", "window_g"),
                                                  ("escape", "cancel", "window_escape")):
            rows = [row for row in keymap(self.proc, "edited").get("table") or ()
                    if row.get("key") == key and not row.get("ctrl") and not row.get("shift")]
            if len(rows) != 1:
                problems.append("the keymap holds %d row(s) for the key %r: that key has no single declaration"
                                % (len(rows), key))
                continue
            pressed = said(self.proc, reading_name)
            data = pressed.get("data") or {}
            if pressed.get("ok") is not True:
                problems.append("the key %r with the keyboard on the viewport was refused: %r"
                                % (key, pressed.get("said")))
                continue
            if data.get("focus") != "mmdm_viewport":
                problems.append("this press of %r was not made while the viewport held the keyboard (%r)"
                                % (key, data.get("focus")))
            if data.get("keymap_consulted") is not True:
                problems.append("the key %r reached the window and the keymap was not consulted: %r" % (key, data))
            if data.get("action") != rows[0].get("action"):
                problems.append("the key %r landed on %r while the table's row for it says %r"
                                % (key, data.get("action"), rows[0].get("action")))
            if data.get("gesture") != wanted_gesture:
                problems.append("the answer says the key %r named the gesture %r, and on the viewport it is %r"
                                % (key, data.get("gesture"), wanted_gesture))
            if data.get("taken_by_the_focus_widget") is not False:
                problems.append("the viewport took the key %r itself instead of the window handing it to the one"
                                " gesture entry" % key)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(cells(self.proc, "afterviewport"), cells(self.proc, "redone"),
                         "the viewport's own gesture keys (g then escape) left an edit behind")


if __name__ == "__main__":
    unittest.main(verbosity=2)
