#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是真窗口里那条按键路与它落到的那一处手势入口，一步都离不开窗口。
"""焦点在哪儿，手势的键都到得了（票 03）。

键位表收下回车、Esc 与三个换轴键（x / y / z），落点仍是那一处手势入口；窗口在焦点控件之前把它们收下。
一次离屏窗口走完整串：键盘先交给结构视图（那条接缝由 window_focus 交出去），于是每一下都发生在
"焦点不在视口"这件事上。每条断言读的都是产品自报的那几格：键位表读数、每次按键的答案（走了没走表、
落到哪一行、那一下是哪一种手势、换成了哪一根轴、这一下有没有结束一条拖拽）、会话状态那几格、
行模型那一行这一帧有没有键。

一、键位表：回车 / Esc / x / y / z 各恰一行；三个换轴键指向同一个动作（按的是哪个键由按键自己说），
   而它与 g / r 的动作不是同一个。
二、焦点停在结构视图时按回车：这一帧的键写成了 —— 答案说走了表、落到表里回车那一行、这一下结束了
   一条拖拽、落的是写键那一条命令；行模型里那根骨这一帧有了键，撤销栈涨了一格。
三、同一个焦点下按 Esc：候选姿态丢掉、撤销栈两格不动、什么都没写。
四、同一个焦点下按 x / y / z：答案点名换成了哪一根，三次各不相同，而且这条手势还活着（再挪一下仍被接住）。
五、空格不在表里：在结构视图里按空格不写键（树自己的行为照旧）。
六、焦点在文本输入框时这几个键仍归输入框：什么都没起、什么都没写。

期望值来自资产与票面：样机 arms-without-ik.pmx 的骨 0 是 センター（资产事实）、这一帧是会话自己报的
frame 那一格，"回车 / Esc / 三个换轴键各占一行"与"换轴三行指向同一个动作"（票面第一段），
"先结束这一条拖拽、再落键"（票面最后一条）。不读 src/ 下的任何文本、不取时间、不看机器忙闲。

判不了什么：
- "回车那一下的两件事谁先谁后"：答案里那两格（这一下结束了一条拖拽 / 落的是哪一条命令）能分别读到，
  但两格的先后不由读数分别出来 —— 松手那一步不落自己的账（一次调用只落一行），所以倒过来写，答案里
  同样是这两格。判的是"同一份答案里两件事都发生过"。
- 空格那一下是不是真的被结构视图吃掉：按键交给焦点控件之后它怎么处置没有读数，判的是"表里没有这一行、
  按下去这一帧没有多出任何键"。
- 树的键盘搜索会不会挪当前行：那是树自己的行为，不在本票的判据里。
- 焦点在视口时逐格相同：由既有的那几个模块判（那里焦点一直在视口），本模块只判焦点不在视口这一半。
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

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t250-the-gesture-keeps-its-keys")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")

# 样机的骨 0（资产事实）：点这一行、手势的落点就是它。
BONE_ROW = "bone:0"
BONE_NAME = "センター"
TREE = "mmdm_structure_tree"
CONSOLE_INPUT = "mmdm_console_input"
DRAG_TO = (60.0, 40.0)
DRAG_ON = (80.0, 70.0)
AXIS_KEYS = ("x", "y", "z")

SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def said(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


def cells(tag):
    state = mmdm.invoke_operator("state")["data"]
    say(tag, {name: state.get(name) for name in ("frame", "candidate_poses", "gesture_bones", "selected_bone",
                                                 "selected_bones", "undo_depth", "undo_cursor")})


def keys_of(bone):
    rows = mmdm.invoke_operator("row_model")["data"].get("rows") or []
    for row in rows:
        if row.get("identity") == "bone:%d" % bone:
            return list(row.get("key_frames") or ())
    return []


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
say("KEYMAP", mmdm.invoke_operator("keymap")["data"])
say("SAID row", said("structure_row", row=@BONE_ROW@))
say("SAID focus_tree", said("window_focus", widget=@TREE@))
cells("CELL row")
say("KEYS before", {"bone0": keys_of(0)})

# 一、回车：拖着一条拖拽的时候按下去，先结束它、再把这一帧写成一个键
say("SAID g", said("window_key", key="g"))
say("SAID g_move", said("gizmo_mouse", phase="move", x=@DRAG_X@, y=@DRAG_Y@))
cells("CELL g_move")
say("SAID return", said("window_key", key="return"))
cells("CELL return")
say("KEYS after_return", {"bone0": keys_of(0)})

# 二、Esc：同一个焦点下丢掉候选，什么都不写
say("SAID g2", said("window_key", key="g"))
say("SAID g2_move", said("gizmo_mouse", phase="move", x=@ON_X@, y=@ON_Y@))
cells("CELL g2_move")
say("SAID escape", said("window_key", key="escape"))
cells("CELL escape")
say("KEYS after_escape", {"bone0": keys_of(0)})

# 三、三个换轴键：同一个焦点下换成哪一根由按键自己说，这条手势还活着
say("SAID g3", said("window_key", key="g"))
say("SAID g3_move", said("gizmo_mouse", phase="move", x=@DRAG_X@, y=@DRAG_Y@))
cells("CELL g3_move")
for axis in ("x", "y", "z"):
    say("SAID axis_" + axis, said("window_key", key=axis))
say("SAID axis_move", said("gizmo_mouse", phase="move", x=@ON_X@, y=@ON_Y@))
cells("CELL axis_move")
say("SAID axis_escape", said("window_key", key="escape"))
cells("CELL axis_escape")

# 四、空格：不在表里，按下去这一帧不多出任何键
say("SAID g4", said("window_key", key="g"))
say("SAID g4_move", said("gizmo_mouse", phase="move", x=@DRAG_X@, y=@DRAG_Y@))
cells("CELL g4_move")
say("SAID space", said("window_key", key="space"))
cells("CELL space")
say("KEYS after_space", {"bone0": keys_of(0)})
say("SAID g4_escape", said("window_key", key="escape"))
cells("CELL g4_escape")

# 五、焦点在文本输入框：这几个键仍归输入框
say("SAID console_on", said("toggle_panel", panel="console"))
say("SAID input_return", said("window_key", key="return"))
say("SAID input_escape", said("window_key", key="escape"))
say("SAID input_x", said("window_key", key="x"))
cells("CELL input")
say("KEYS after_input", {"bone0": keys_of(0)})
say("SAID console_off", said("toggle_panel", panel="console"))
cells("CELL after_console")
'''
SCRIPT = (SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
          .replace("@BONE_ROW@", repr(BONE_ROW)).replace("@TREE@", repr(TREE))
          .replace("@DRAG_X@", repr(DRAG_TO[0])).replace("@DRAG_Y@", repr(DRAG_TO[1]))
          .replace("@ON_X@", repr(DRAG_ON[0])).replace("@ON_Y@", repr(DRAG_ON[1])))

NAMED = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")
BARE = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def run_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "keys.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        named = NAMED.match(line.strip())
        if named is not None:
            out.append((named.group("tag") + " " + named.group("name"), json.loads(named.group("json"))))
            continue
        bare = BARE.match(line.strip())
        if bare is not None:
            out.append((bare.group("tag"), json.loads(bare.group("json"))))
    return out


def reading(proc, tag):
    for found, payload in readings(proc):
        if found == tag:
            return payload
    raise AssertionError("the script printed no %r reading: %s" % (tag, fold(text_of(proc))))


def said(proc, name):
    return reading(proc, "SAID " + name)


def keymap_rows(payload, key):
    """这个键在表里的那几行：说的是不带修饰键的那一种按法（ctrl+z 与 ctrl+shift+z 是另外两个键）。"""
    return [row for row in payload.get("table") or ()
            if row.get("key") == key and not row.get("ctrl") and not row.get("shift") and not row.get("alt")]


def the_row(payload, key):
    rows = keymap_rows(payload, key)
    if len(rows) != 1:
        raise AssertionError("the keymap holds %d row(s) for the key %r (%r): this criterion needs exactly one,"
                             " and a key is one thing declared once"
                             % (len(rows), key, [row.get("command") for row in rows]))
    return rows[0]


def table_problems(payload):
    """回车 / Esc / 三个换轴键各恰一行；三个换轴键指向同一个动作，而它与 g / r 的动作不是同一个。"""
    problems = []
    actions = {}
    for key in ("return", "escape") + AXIS_KEYS:
        rows = keymap_rows(payload, key)
        if len(rows) != 1:
            problems.append("the keymap holds %d row(s) for the key %r (%r): one key is one thing declared once"
                            % (len(rows), key, [row.get("command") for row in rows]))
            continue
        action = rows[0].get("action")
        if not action:
            problems.append("the key %r names no action: what it does would live somewhere else" % key)
            continue
        actions[key] = action
    axes = {actions[key] for key in AXIS_KEYS if key in actions}
    if len(axes) > 1:
        problems.append("the three axis keys land on %r: which axis was pressed is what the key itself says, so"
                        " they name one action, not three" % (sorted(axes),))
    gestures = {rows[0].get("action") for rows in (keymap_rows(payload, key) for key in ("g", "r"))
                if len(rows) == 1}
    if axes and axes & gestures:
        problems.append("the axis keys land on %r, and g / r already land on %r: switching the axis is not one of"
                        " the two gestures" % (sorted(axes), sorted(gestures)))
    if "escape" in actions and "return" in actions and actions["escape"] == actions["return"]:
        problems.append("Esc and Return land on the same action %r: dropping a candidate is not writing one"
                        % actions["escape"])
    return problems


def written_problems(pressed, before, after, keys_before, keys_after, row_action):
    """回车那一下：走了表、落到表里那一行、结束了一条拖拽、落的是写键那一条命令，这一帧真的有了键。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("the Return was refused: %r" % (pressed.get("said"),))
        return problems
    if data.get("keymap_consulted") is not True:
        problems.append("the Return reached the window and the keymap was not consulted (%r): the key still belongs"
                        " to a widget instead of to the table" % (data,))
    if data.get("action") != row_action:
        problems.append("the Return landed on %r and the table's row for it says %r"
                        % (data.get("action"), row_action))
    if data.get("gesture") != "confirm":
        problems.append("the answer names the gesture %r: the Return is the one that ends the drag (%r)"
                        % (data.get("gesture"), data))
    if data.get("gesture_drag_ended") is not True:
        problems.append("the answer says this Return did not end the drag it was in (%r): a drag only holds a"
                        " candidate pose, the Return is what ends it" % (data,))
    if data.get("landed") in (None, "", "pointer_release"):
        problems.append("the answer names %r as what landed: what wrote the key has to be readable here"
                        % (data.get("landed"),))
    wanted = (before.get("undo_depth", 0) + 1, before.get("undo_cursor", 0) + 1)
    if (after.get("undo_depth"), after.get("undo_cursor")) != wanted:
        problems.append("the undo stack stands at depth %r / cursor %r after the Return, and it stood at %r / %r"
                        " before the drag: writing one key is one editable step"
                        % (after.get("undo_depth"), after.get("undo_cursor"),
                           before.get("undo_depth"), before.get("undo_cursor")))
    if (after.get("candidate_poses") or 0) != 0:
        problems.append("the Return left %r candidate pose(s) behind: they were written, so they are done"
                        % (after.get("candidate_poses"),))
    frame = before.get("frame")
    if frame is None or frame not in keys_after:
        problems.append("the row of bone 0 holds the key frames %r after the Return (before it: %r), and the"
                        " session stands on frame %r" % (keys_after, keys_before, frame))
    return problems


def dropped_problems(pressed, before, after, row_action):
    """Esc 那一下：走了表、落到表里那一行、候选丢掉、撤销栈两格不动。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("Esc was refused: %r" % (pressed.get("said"),))
        return problems
    if data.get("keymap_consulted") is not True:
        problems.append("Esc reached the window and the keymap was not consulted (%r): the key still belongs to a"
                        " widget instead of to the table" % (data,))
    if data.get("action") != row_action:
        problems.append("Esc landed on %r and the table's row for it says %r" % (data.get("action"), row_action))
    if data.get("gesture") != "cancel":
        problems.append("the answer names the gesture %r: Esc is the one that drops the candidate (%r)"
                        % (data.get("gesture"), data))
    if (after.get("candidate_poses") or 0) != 0 or list(after.get("gesture_bones") or ()):
        problems.append("Esc left %r candidate pose(s) on %r"
                        % (after.get("candidate_poses"), after.get("gesture_bones")))
    if (after.get("undo_depth"), after.get("undo_cursor")) != (before.get("undo_depth"), before.get("undo_cursor")):
        problems.append("Esc moved the undo stack: %r / %r -> %r / %r"
                        % (before.get("undo_depth"), before.get("undo_cursor"),
                           after.get("undo_depth"), after.get("undo_cursor")))
    return problems


def axis_problems(pressed, row_action, wanted):
    """换轴那一下：走了表、落到表里那一行、答案是"换轴"、并且点名换成了哪一根。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("the %r key was refused: %r" % (wanted, pressed.get("said")))
        return problems
    if data.get("keymap_consulted") is not True:
        problems.append("the %r key reached the window and the keymap was not consulted (%r)" % (wanted, data))
    if data.get("action") != row_action:
        problems.append("the %r key landed on %r and the table's row for it says %r"
                        % (wanted, data.get("action"), row_action))
    if data.get("gesture") != "axis":
        problems.append("the answer names the gesture %r for the %r key (%r)" % (data.get("gesture"), wanted, data))
    if data.get("gesture_axis") != wanted:
        problems.append("the %r key left the gesture along %r: the key that was pressed says which axis"
                        % (wanted, data.get("gesture_axis")))
    return problems


def input_problems(pressed, after, keys_before, keys_after, key, typed):
    """焦点在文本输入框：这个键归输入框，键位表没被问过，没有手势起来，也没写键。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("the %r key was refused instead of going to the input: %r" % (key, pressed.get("said")))
        return problems
    if data.get("focus") != CONSOLE_INPUT or data.get("focus_is_a_text_input") is not True:
        problems.append("the %r key was pressed while the keyboard sat on %r (a text input: %r), and the console's"
                        " input line is %r"
                        % (key, data.get("focus"), data.get("focus_is_a_text_input"), CONSOLE_INPUT))
    if data.get("keymap_consulted") is not False:
        problems.append("the keymap was consulted for the %r key while a text input had the focus (%r)" % (key, data))
    if data.get("action") or data.get("landed") or data.get("gesture") or data.get("gesture_axis"):
        problems.append("the %r key still landed on %r / %r / %r while the input had the focus"
                        % (key, data.get("action"), data.get("landed"), data.get("gesture")))
    if key == "x" and data.get("focus_input_chars") != typed:
        problems.append("the input line holds %r character(s) after one letter that is its own, and a key it takes"
                        " types exactly one" % (data.get("focus_input_chars"),))
    if (after.get("candidate_poses") or 0) != 0 or list(after.get("gesture_bones") or ()):
        problems.append("the session holds %r candidate pose(s) on %r after the %r key that belongs to the input"
                        % (after.get("candidate_poses"), after.get("gesture_bones"), key))
    if list(keys_after) != list(keys_before):
        problems.append("the %r key aimed at the input wrote a key into the row: %r -> %r"
                        % (key, keys_before, keys_after))
    return problems


class TheGestureKeepsItsKeysTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))
        cls.table = reading(cls.proc, "KEYMAP")
        focused = reading(cls.proc, "SAID focus_tree")
        if (focused.get("data") or {}).get("focus") != TREE:
            raise AssertionError("the keyboard could not be handed to the structure view (%r): every criterion of"
                                 " this module is about that focus" % (focused,))
        for name in ("row", "g", "g_move"):
            if reading(cls.proc, "SAID " + name).get("ok") is not True:
                raise AssertionError("the %r step of this run was refused (%s): the string this module judges did"
                                     " not run" % (name, fold(text_of(cls.proc))))

    # 一、表里那五行
    def test_the_table_carries_the_return_the_escape_and_the_three_axis_keys(self):
        print("[T250] rows: %r" % ({key: [row.get("command") for row in keymap_rows(self.table, key)]
                                    for key in ("return", "escape") + AXIS_KEYS},))
        problems = table_problems(self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_keymap_reading_is_caught(self):
        """反证：把这几行复制一份 / 抽掉一行 / 让三个换轴键各指一处 / 让 Esc 落到写键那一行，判据必须红。"""
        rows = list(self.table.get("table") or ())
        the_x = [row for row in rows if row.get("key") == "x"][0]
        the_escape = [row for row in rows if row.get("key") == "escape"][0]
        the_return = [row for row in rows if row.get("key") == "return"][0]
        broken = (("the x row twice", rows + [dict(the_x)]),
                  ("no escape row at all", [row for row in rows if row.get("key") != "escape"]),
                  ("the three axis keys land on three actions",
                   [dict(row, action="mmdm_action_axis_" + str(row.get("key"))) if row.get("key") in AXIS_KEYS else row
                    for row in rows]),
                  ("Esc lands on the Return's row", [dict(row, action=the_return.get("action"))
                                                     if row is the_escape else row for row in rows]))
        for label, table in broken:
            with self.subTest(doctored=label):
                self.assertTrue(table_problems(dict(self.table, table=table)),
                                "the criterion stayed green on a keymap reading whose %s" % label)

    # 二、回车：这一帧的键写成了
    def test_the_return_writes_the_key_while_the_structure_view_holds_the_keyboard(self):
        pressed = said(self.proc, "return")
        data = pressed.get("data") or {}
        print("[T250] Return: %r" % (data,))
        problems = written_problems(pressed, reading(self.proc, "CELL row"), reading(self.proc, "CELL return"),
                                    (reading(self.proc, "KEYS before").get("bone0") or []),
                                    (reading(self.proc, "KEYS after_return").get("bone0") or []),
                                    the_row(self.table, "return").get("action"))
        if data.get("focus") != TREE:
            problems.append("this Return was made while the keyboard sat on %r, and the structure view is %r"
                            % (data.get("focus"), TREE))
        if data.get("taken_by_the_focus_widget") is not False:
            problems.append("the widget that has the focus says it took the Return itself (%r): that tree would have"
                            " swallowed it" % (data,))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_drag_held_a_candidate_and_the_return_did_not_leave_it_behind(self):
        held = reading(self.proc, "CELL g_move")
        before = reading(self.proc, "CELL row")
        after = reading(self.proc, "CELL return")
        problems = []
        if (held.get("candidate_poses") or 0) != 1 or list(held.get("gesture_bones") or ()) != [BONE_NAME]:
            problems.append("the drag held %r candidate pose(s) on %r before the Return, and the row that was"
                            " clicked stands for %r"
                            % (held.get("candidate_poses"), held.get("gesture_bones"), BONE_NAME))
        if (held.get("undo_depth"), held.get("undo_cursor")) != (before.get("undo_depth"), before.get("undo_cursor")):
            problems.append("a drag that only holds a candidate already moved the undo stack: %r -> %r"
                            % (before, held))
        if (after.get("candidate_poses") or 0) != 0:
            problems.append("the Return left %r candidate pose(s) behind" % (after.get("candidate_poses"),))
        self.assertEqual(problems, [], "\n".join(problems))

    # 三、Esc：候选丢掉、撤销栈不动
    def test_the_escape_drops_the_candidate_and_writes_nothing(self):
        pressed = said(self.proc, "escape")
        print("[T250] Esc: %r" % (pressed.get("data"),))
        problems = dropped_problems(pressed, reading(self.proc, "CELL g2_move"), reading(self.proc, "CELL escape"),
                                    the_row(self.table, "escape").get("action"))
        self.assertEqual(problems, [], "\n".join(problems))
        written = reading(self.proc, "KEYS after_return").get("bone0")
        dropped = reading(self.proc, "KEYS after_escape").get("bone0")
        self.assertEqual(dropped, written,
                         "Esc wrote a key: the row's key frames went %r -> %r" % (written, dropped))

    # 四、三个换轴键
    def test_the_three_axis_keys_name_the_axis_that_was_pressed(self):
        row_action = the_row(self.table, AXIS_KEYS[0]).get("action")
        problems = []
        named = []
        for axis in AXIS_KEYS:
            pressed = said(self.proc, "axis_" + axis)
            print("[T250] axis %r: %r" % (axis, (pressed.get("data") or {}).get("gesture_axis")))
            problems.extend(axis_problems(pressed, row_action, axis))
            named.append((pressed.get("data") or {}).get("gesture_axis"))
        if len(set(named)) != len(AXIS_KEYS):
            problems.append("the three axis keys left the answer saying %r: three keys, three axes" % (named,))
        if reading(self.proc, "SAID axis_move").get("ok") is not True:
            problems.append("the drag was over after the axis keys: the pointer move that follows them was refused"
                            " (%r)" % (reading(self.proc, "SAID axis_move").get("said"),))
        held = reading(self.proc, "CELL axis_move")
        if (held.get("candidate_poses") or 0) != 1 or list(held.get("gesture_bones") or ()) != [BONE_NAME]:
            problems.append("after the axis keys and one more move the session reports %r candidate pose(s) on %r"
                            % (held.get("candidate_poses"), held.get("gesture_bones")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual((reading(self.proc, "CELL axis_escape").get("candidate_poses") or 0), 0,
                         "Esc after the axis keys left a candidate pose behind")

    def test_a_doctored_axis_answer_is_caught(self):
        """反证：把换轴那一下的答案改一处，换轴那一条判据必须红。"""
        row_action = the_row(self.table, AXIS_KEYS[0]).get("action")
        pressed = said(self.proc, "axis_x")
        data = pressed.get("data") or {}
        broken = (("the answer names no axis", dict(data, gesture_axis="")),
                  ("the answer names another axis", dict(data, gesture_axis="y")),
                  ("the keymap was not consulted", dict(data, keymap_consulted=False)),
                  ("the gesture is not the axis one", dict(data, gesture="translate")))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertTrue(axis_problems(dict(pressed, data=doctored), row_action, "x"),
                                "the criterion stayed green on an axis answer whose %s" % label)

    # 五、空格不在表里
    def test_the_space_key_is_not_in_the_table_and_writes_nothing(self):
        self.assertEqual(keymap_rows(self.table, "space"), [],
                         "the table carries a row for the space bar: it stays the widget's own key")
        pressed = said(self.proc, "space")
        data = pressed.get("data") or {}
        print("[T250] space: %r" % (data,))
        problems = []
        if pressed.get("ok") is not True:
            problems.append("the space bar was refused at the window: %r" % (pressed.get("said"),))
        if data.get("keymap_consulted") is not False:
            problems.append("the window consulted the keymap for the space bar (%r): it is not in the table" % (data,))
        if data.get("action") or data.get("landed") or data.get("gesture"):
            problems.append("the space bar landed on %r / %r / %r"
                            % (data.get("action"), data.get("landed"), data.get("gesture")))
        held = reading(self.proc, "CELL g4_move")
        after = reading(self.proc, "CELL space")
        if (after.get("candidate_poses"), after.get("undo_depth"), after.get("undo_cursor")) != \
                (held.get("candidate_poses"), held.get("undo_depth"), held.get("undo_cursor")):
            problems.append("the space bar changed the session: %r -> %r" % (held, after))
        if reading(self.proc, "KEYS after_space").get("bone0") != reading(self.proc, "KEYS after_return").get("bone0"):
            problems.append("the space bar wrote a key into the row")
        self.assertEqual(problems, [], "\n".join(problems))

    # 六、焦点在文本输入框
    def test_a_text_input_keeps_these_keys_and_nothing_starts(self):
        problems = []
        keys_before = reading(self.proc, "KEYS after_space").get("bone0") or []
        keys_after = reading(self.proc, "KEYS after_input").get("bone0") or []
        for name, key in (("input_return", "return"), ("input_escape", "escape"), ("input_x", "x")):
            pressed = said(self.proc, name)
            print("[T250] %r at the input: %r" % (key, pressed.get("data")))
            problems.extend(input_problems(pressed, reading(self.proc, "CELL input"), keys_before, keys_after,
                                           key, 1))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_input_answer_is_caught(self):
        """反证：把"焦点在输入框时那一下"的答案改一处，同一份判据必须红。"""
        pressed = said(self.proc, "input_x")
        data = pressed.get("data") or {}
        after = reading(self.proc, "CELL input")
        keys = reading(self.proc, "KEYS after_input").get("bone0") or []
        broken = (("the keymap was consulted", dict(data, keymap_consulted=True)),
                  ("the key landed on an action", dict(data, action="mmdm_action_gizmo_axis", landed="pointer_move")),
                  ("the focus is not a text input", dict(data, focus=TREE, focus_is_a_text_input=False)),
                  ("the input typed nothing", dict(data, focus_input_chars=0)))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertTrue(input_problems(dict(pressed, data=doctored), after, keys, keys, "x", 1),
                                "the criterion stayed green on an input answer whose %s" % label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
