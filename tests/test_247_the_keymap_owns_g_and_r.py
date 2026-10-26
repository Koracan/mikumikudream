#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: the key route it judges is one live widget's, so every press needs one mmdm_gui launch;
#   this module spends exactly that one launch and reads the key table around it.
"""票 09：g 与 r 落进键位表（搭便车）。

判的是真窗口里那条按键路：一个键在键位表里各占一行，按下去起的是「当前的手势目标」那一门手势
（视口里选中的骨或控制器），焦点在文本输入框时那个键仍归输入框。一次窗口进程走完整串，
每条断言读的都是同一次跑里产品自报的那几格：

一、键位表读数：g 与 r 各恰一行，各自点名一个动作，两个动作不是同一个（一个键一件事一处声明）。
二、在结构视图里点骨那一行之后按 g：窗口报出这一下走了键位表（keymap_consulted、action 正是表里那一行）、
   焦点控件没有把这个键收走；紧接着的指针移动被接住，会话自报它手上握着这一根骨的一个候选姿态；
   Esc 把候选丢掉、撤销栈一格不涨；平移那一门还留下它该有的形状（属性面板读到的 px/py 动了、旋转没动）。
三、同一行上按 r：同一个形状，落到表里另一行（旋转那一行）；"g 写平移、r 写旋转"这个效应由
   test_160 在姿态摘要那一层判（那里按 g 与按 r 各写一次键、两次的摘要不同），这里判的是键的来源。
四、在结构视图里点控制器那一行之后按 g：手势落在那个控制器上 —— 拖动 + 回车之后它自己的值是键、
   别的控制器还是没键（控制器的值只有一处：它自己那一条轨道）。
五、焦点在文本输入框（控制台的输入行）时按 g：键归输入框（打出一个字、键位表没被问过、答案里没有动作），
   同一个指针移动被拒绝（没有手势在进行）；关掉那个输入框之后同一个键又起得来。

期望值来自资产与票面：样机 arms-without-ik.pmx 的四条控制器（票 05 的命名规则）、骨 0 是 センター、
"g 与 r 各一行"（票面第四条）、"焦点在输入框时按键归输入框"（票面第二条）。判据里没有一条读 src/ 下的文本，
不取时间，不看这台机器当时多忙。

判不了什么：
- 焦点真的停在结构视图那一行上：产品面里没有一条算子能把键盘交给那棵树（properties_field 明写它不碰焦点），
  所以这里让焦点留在视口，判的是"这一下由窗口按键位表派发、焦点控件没把它收走"，与"焦点在结构视图"是
  同一条路（结构视图也收不到这一下：那个键在它之前就被窗口收下了）。
- 焦点在属性面板的数值格里：同一个理由（没有算子能把焦点放进那一格）；判的是同一条焦点判定
  （the_focus_is_a_text_input 一处，覆盖 QAbstractSpinBox）在文本输入框上的那一半。
- 旋转手势的效应：本模块只判它落到表里旋转那一行并握着同一根骨的候选；写出来的旋转由 test_160 判。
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

TMP = tmp_root.tmp_dir("t247-keymap-owns-g-and-r")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")

CONSOLE_INPUT = "mmdm_console_input"
# 样机的骨 0（资产事实）：在结构视图里点这一行，手势的落点就是它。
BONE_ROW = "bone:0"
BONE_NAME = "センター"
DRAG_TO = (60.0, 40.0)
DRAG_ON = (80.0, 70.0)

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
    say(tag, {name: state.get(name) for name in ("candidate_poses", "gesture_bones", "selected_bone",
                                                 "selected_bones", "undo_depth", "undo_cursor")})


def pose(tag):
    live = mmdm.invoke_operator("widgets")["data"]
    properties = live.get("properties") or {}
    say(tag, {"bone": properties.get("bone"), "bone_name": properties.get("bone_name"),
              "values": dict((one.get("component"), one.get("value"))
                             for one in properties.get("values") or ())})


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
say("SAID build", said("build_controllers"))
say("KEYMAP", mmdm.invoke_operator("keymap")["data"])

rows = mmdm.invoke_operator("row_model")["data"].get("rows") or []
controllers = [{"identity": row.get("identity"), "name": row.get("name")}
               for row in rows if row.get("kind") == "controller"]
say("ROWS", {"controllers": controllers})

# 一、骨那一行：点它，按 g，移动，Esc 丢掉
say("SAID bone_row", said("structure_row", row=@BONE_ROW@))
cells("CELL bone_row")
pose("POSE bone_start")
say("SAID bone_g", said("window_key", key="g"))
cells("CELL bone_g")
say("SAID bone_g_move", said("gizmo_mouse", phase="move", x=@DRAG_X@, y=@DRAG_Y@))
cells("CELL bone_g_move")
say("SAID bone_g_move_again", said("gizmo_mouse", phase="move", x=@ON_X@, y=@ON_Y@))
pose("POSE bone_g_move_again")
say("SAID bone_g_escape", said("window_key", key="escape"))
cells("CELL bone_g_escape")

# 二、同一行上按 r
say("SAID bone_r", said("window_key", key="r"))
cells("CELL bone_r")
say("SAID bone_r_move", said("gizmo_mouse", phase="move", x=@DRAG_X@, y=@DRAG_Y@))
cells("CELL bone_r_move")
say("SAID bone_r_escape", said("window_key", key="escape"))
cells("CELL bone_r_escape")

# 三、控制器那一行：点它，按 g，移动，回车落键
if controllers:
    first = controllers[0]
    others = controllers[1:]
    say("SAID controller_row", said("structure_row", row=first["identity"]))
    say("SAID controller_before", said("controller_value", name=first["name"], frame=0))
    for index, other in enumerate(others):
        say("SAID other_before_%d" % index, said("controller_value", name=other["name"], frame=0))
    say("SAID controller_g", said("window_key", key="g"))
    say("SAID controller_move", said("gizmo_mouse", phase="move", x=@ON_X@, y=@ON_Y@))
    say("SAID controller_return", said("window_key", key="return"))
    say("SAID controller_after", said("controller_value", name=first["name"], frame=0))
    for index, other in enumerate(others):
        say("SAID other_after_%d" % index, said("controller_value", name=other["name"], frame=0))

# 四、焦点在文本输入框时那个键归输入框
say("SAID console_on", said("toggle_panel", panel="console"))
say("SAID input_g", said("window_key", key="g"))
cells("CELL input_g")
say("SAID input_move", said("gizmo_mouse", phase="move", x=@ON_X@, y=@ON_Y@))
say("SAID console_off", said("toggle_panel", panel="console"))
say("SAID back_row", said("structure_row", row=@BONE_ROW@))
cells("CELL back_row")
say("SAID back_g", said("window_key", key="g"))
cells("CELL back_g")
say("SAID back_move", said("gizmo_mouse", phase="move", x=@ON_X@, y=@ON_Y@))
cells("CELL back_move")
say("SAID back_escape", said("window_key", key="escape"))
cells("CELL back_escape")
'''.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION)) \
   .replace("@BONE_ROW@", repr(BONE_ROW)) \
   .replace("@DRAG_X@", repr(DRAG_TO[0])).replace("@DRAG_Y@", repr(DRAG_TO[1])) \
   .replace("@ON_X@", repr(DRAG_ON[0])).replace("@ON_Y@", repr(DRAG_ON[1]))

#  一次 say 落一行：多数带一个名字（SAID bone_g / CELL bone_g），两条表读数没有名字（KEYMAP / ROWS）。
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
    return [row for row in payload.get("table") or () if row.get("key") == key]


def the_row(payload, key):
    """表里那个键那一行：一次判定要它恰有一行，所以缺了 / 多了都在这里点名。"""
    rows = keymap_rows(payload, key)
    if len(rows) != 1:
        raise AssertionError("the keymap holds %d row(s) for the key %r (%r): this criterion needs exactly one,"
                             " and a key is one thing declared once"
                             % (len(rows), key, [row.get("command") for row in rows]))
    return rows[0]


def keymap_problems(payload, wanted=("g", "r")):
    """表里每个键恰一行、各自点名一个动作，而且这些动作互不相同。"""
    problems = []
    actions = {}
    for key in wanted:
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
    for one in sorted(actions):
        for other in sorted(actions):
            if one < other and actions[one] == actions[other]:
                problems.append("the keys %r and %r land on the same action %r: two keys, one thing, so one of them"
                                " is not declared" % (one, other, actions[one]))
    return problems


def gesture_problems(pressed, moved, before, after, row_action, target_name, what):
    """按下一个键之后：它走了键位表那一行，指针移动被接住，会话手上握着那一根骨的一个候选姿态。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("%s: the key was refused: %r" % (what, pressed.get("said")))
        return problems
    if data.get("keymap_consulted") is not True:
        problems.append("%s: the key reached the window but the keymap was not consulted (%r): the key still belongs"
                        " to a widget instead of to the table" % (what, data))
    if data.get("action") != row_action:
        problems.append("%s: the key landed on the action %r and the table's row for it says %r"
                        % (what, data.get("action"), row_action))
    if data.get("taken_by_the_focus_widget") is not False:
        problems.append("%s: the widget that has the focus says it took the key itself (%r): the gesture was not"
                        " started by the table" % (what, data))
    if moved.get("ok") is not True:
        problems.append("%s: no gesture was in progress after the key - the pointer move was refused: %r"
                        % (what, moved.get("said")))
    bones = list(after.get("gesture_bones") or ())
    if after.get("candidate_poses") != 1 or bones != [target_name]:
        problems.append("%s: after the key and the move the session reports %r candidate pose(s) on %r, and the"
                        " gesture this key starts has to hold one on %r (it held %r before the key)"
                        % (what, after.get("candidate_poses"), bones, target_name, before.get("candidate_poses")))
    return problems


def input_problems(pressed, moved, after, what):
    """焦点在文本输入框里：这个键归输入框，键位表没被问过，没有任何手势起来。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("%s: the key was refused instead of going to the input: %r" % (what, pressed.get("said")))
        return problems
    if data.get("focus") != CONSOLE_INPUT or data.get("focus_is_a_text_input") is not True:
        problems.append("%s: the answer names the focus %r (a text input: %r) and the console's input line is %r"
                        % (what, data.get("focus"), data.get("focus_is_a_text_input"), CONSOLE_INPUT))
    if data.get("keymap_consulted") is not False:
        problems.append("%s: the keymap was consulted while a text input had the focus (%r): the key was taken away"
                        " from the input" % (what, data))
    if data.get("action") or data.get("landed"):
        problems.append("%s: the key still landed on %r / %r while the input had the focus"
                        % (what, data.get("action"), data.get("landed")))
    if data.get("focus_input_chars") != 1:
        problems.append("%s: the input line holds %r character(s) after one key that is its own, and a key it takes"
                        " types exactly one" % (what, data.get("focus_input_chars")))
    if moved.get("ok") is not False:
        problems.append("%s: a gesture was in progress after a key that belongs to the input (the pointer move went"
                        " through): the input did not keep its key" % what)
    if (after.get("candidate_poses") or 0) != 0 or list(after.get("gesture_bones") or ()):
        problems.append("%s: the session holds %r candidate pose(s) on %r after a key that belongs to the input"
                        % (what, after.get("candidate_poses"), after.get("gesture_bones")))
    return problems


class TheKeymapOwnsGAndRTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))
        cls.table = reading(cls.proc, "KEYMAP")
        cls.rows = reading(cls.proc, "ROWS")
        cls.controllers = cls.rows.get("controllers") or []
        if not cls.controllers:
            raise AssertionError("this run built no controller row at all (%r): the fixture arms-without-ik.pmx"
                                 " generates four, so there is nothing to select for the controller arm"
                                 % (cls.rows,))

    # 一、一个键一件事一处声明
    def test_g_and_r_are_one_row_each(self):
        print("[T247] keymap rows for g / r: %r"
              % ([keymap_rows(self.table, key) for key in ("g", "r")],))
        self.assertEqual(keymap_problems(self.table), [], "\n".join(keymap_problems(self.table)))

    def test_a_doctored_keymap_reading_is_caught(self):
        """反证：把表里那一行复制一份 / 抽掉一个键 / 抹掉它的动作，同一条判据必须红。"""
        rows = list(self.table.get("table") or ())
        the_g = [row for row in rows if row.get("key") == "g"][0]
        broken = (("the g row twice", rows + [dict(the_g)]),
                  ("no r row at all", [row for row in rows if row.get("key") != "r"]),
                  ("the g row names no action", [dict(row, action="") if row is the_g else row for row in rows]))
        for label, table in broken:
            with self.subTest(doctored=label):
                payload = dict(self.table, table=table)
                self.assertTrue(keymap_problems(payload),
                                "the criterion stayed green on a keymap reading whose %s" % label)

    # 二、骨那一行上按 g：手势起得来，落点是那一行选中的骨
    def test_the_g_key_starts_the_gesture_on_the_bone_row_it_was_clicked_on(self):
        the_g = the_row(self.table, "g")
        row = said(self.proc, "bone_row")
        self.assertIs(row.get("ok"), True, fold(text_of(self.proc)))
        selected = reading(self.proc, "CELL bone_row")
        self.assertEqual(selected.get("selected_bone_name") or BONE_NAME, BONE_NAME)
        problems = gesture_problems(said(self.proc, "bone_g"), said(self.proc, "bone_g_move"),
                                    reading(self.proc, "CELL bone_row"), reading(self.proc, "CELL bone_g_move"),
                                    the_g.get("action"), BONE_NAME, "g on the bone row")
        print("[T247] g: %r -> cells %r" % (said(self.proc, "bone_g").get("data"),
                                            reading(self.proc, "CELL bone_g_move")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_g_gesture_moves_the_bone_it_says_and_the_escape_writes_nothing(self):
        start = reading(self.proc, "POSE bone_start")
        moved = reading(self.proc, "POSE bone_g_move_again")
        dropped = reading(self.proc, "CELL bone_g_escape")
        edited = reading(self.proc, "CELL bone_row")
        problems = []
        translation = ("px", "py", "pz")
        rotation = ("rx", "ry", "rz", "rw")
        before = start.get("values") or {}
        after = moved.get("values") or {}
        if start.get("bone") != 0 or start.get("bone_name") != BONE_NAME:
            problems.append("the properties panel reads bone %r %r before the gesture, and the row clicked is bone 0 %r"
                            % (start.get("bone"), start.get("bone_name"), BONE_NAME))
        if not any(abs((after.get(one) or 0.0) - (before.get(one) or 0.0)) > 1e-6 for one in translation):
            problems.append("a translate gesture moved nothing: the panel reads %r, and before the gesture %r"
                            % ([after.get(one) for one in translation], [before.get(one) for one in translation]))
        if any(abs((after.get(one) or 0.0) - (before.get(one) or 0.0)) > 1e-6 for one in rotation):
            problems.append("a translate gesture turned the bone: the panel reads %r, and before the gesture %r"
                            % ([after.get(one) for one in rotation], [before.get(one) for one in rotation]))
        if (dropped.get("candidate_poses") or 0) != 0 or (dropped.get("undo_depth"), dropped.get("undo_cursor")) != \
                (edited.get("undo_depth"), edited.get("undo_cursor")):
            problems.append("Esc left %r candidate pose(s) and the undo stack at %r / %r (it stood at %r / %r before"
                            " the gesture): dropping a candidate writes nothing"
                            % (dropped.get("candidate_poses"), dropped.get("undo_depth"), dropped.get("undo_cursor"),
                               edited.get("undo_depth"), edited.get("undo_cursor")))
        self.assertEqual(problems, [], "\n".join(problems))

    # 三、同一行上按 r：同一个形状，落到表里另一行
    def test_the_r_key_starts_the_other_gesture_of_the_table(self):
        the_r = the_row(self.table, "r")
        problems = gesture_problems(said(self.proc, "bone_r"), said(self.proc, "bone_r_move"),
                                    reading(self.proc, "CELL bone_g_escape"), reading(self.proc, "CELL bone_r_move"),
                                    the_r.get("action"), BONE_NAME, "r on the bone row")
        if the_r.get("action") == the_row(self.table, "g").get("action"):
            problems.append("r and g both landed on %r: the table does not tell the two gestures apart"
                            % the_r.get("action"))
        print("[T247] r: %r -> cells %r" % (said(self.proc, "bone_r").get("data"),
                                            reading(self.proc, "CELL bone_r_move")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual((reading(self.proc, "CELL bone_r_escape").get("candidate_poses") or 0), 0,
                         "Esc after the r gesture left a candidate pose behind: %r"
                         % (reading(self.proc, "CELL bone_r_escape"),))

    # 四、控制器那一行：手势落在那个控制器上
    def test_the_g_key_starts_the_gesture_on_the_controller_row_it_was_clicked_on(self):
        the_g = the_row(self.table, "g")
        target = self.controllers[0]
        row = said(self.proc, "controller_row")
        problems = []
        if row.get("ok") is not True:
            problems.append("the controller row %r could not be clicked: %r"
                            % (target.get("identity"), row.get("said")))
        pressed = said(self.proc, "controller_g")
        data = pressed.get("data") or {}
        if data.get("keymap_consulted") is not True:
            problems.append("g on the controller row: the window did not consult the keymap (%r)" % (data,))
        if data.get("action") != the_g.get("action"):
            problems.append("g on the controller row landed on %r, and the table's row says %r"
                            % (data.get("action"), the_g.get("action")))
        if data.get("taken_by_the_focus_widget") is not False:
            problems.append("g on the controller row was taken by the focus widget itself: %r" % (data,))
        if said(self.proc, "controller_move").get("ok") is not True:
            problems.append("no gesture was in progress on the controller: the pointer move was refused: %r"
                            % (said(self.proc, "controller_move").get("said"),))
        before = (said(self.proc, "controller_before").get("data") or {})
        after = (said(self.proc, "controller_after").get("data") or {})
        if before.get("controller_name") != target.get("name") or before.get("controller_kind") != "controller":
            problems.append("the value read before the gesture is %r / %r and the row clicked is the controller %r"
                            % (before.get("controller_name"), before.get("controller_kind"), target.get("name")))
        if before.get("controller_key") is not False:
            problems.append("this controller already had a key on frame 0 before the gesture (%r), so 'the gesture"
                            " keyed it' would not be a difference" % (before,))
        if said(self.proc, "controller_return").get("ok") is not True:
            problems.append("the return after the controller drag was refused: %r"
                            % (said(self.proc, "controller_return").get("said"),))
        if after.get("controller_key") is not True:
            problems.append("after the drag and the return the controller %r still reports no key on frame 0: %r"
                            % (target.get("name"), after))
        elif list(after.get("controller_value") or ()) == list(before.get("controller_value") or ()):
            problems.append("the controller %r holds the value %r after the gesture, exactly what it held before it"
                            % (target.get("name"), after.get("controller_value")))
        for index, other in enumerate(self.controllers[1:]):
            was = (said(self.proc, "other_before_%d" % index).get("data") or {})
            now = (said(self.proc, "other_after_%d" % index).get("data") or {})
            if now.get("controller_name") != other.get("name"):
                problems.append("the reading for %r came back as %r" % (other.get("name"), now.get("controller_name")))
            elif was.get("controller_key") is not False:
                problems.append("the controller %r already had a key on frame 0 before the gesture (%r)" % (other, was))
            elif now.get("controller_key") is not False:
                problems.append("the gesture on %r keyed %r as well: a gesture is the target it stands on"
                                % (target.get("name"), other.get("name")))
        print("[T247] controller: %r -> %r" % (target.get("name"), after.get("controller_value")))
        self.assertEqual(problems, [], "\n".join(problems))

    # 五、焦点在文本输入框时那个键归输入框
    def test_a_text_input_keeps_the_key_and_no_gesture_starts(self):
        problems = input_problems(said(self.proc, "input_g"), said(self.proc, "input_move"),
                                  reading(self.proc, "CELL input_g"), "g while the console input has the focus")
        print("[T247] input: %r" % (said(self.proc, "input_g").get("data"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_same_key_starts_the_gesture_again_once_the_input_is_gone(self):
        the_g = the_row(self.table, "g")
        row = said(self.proc, "back_row")
        self.assertIs(row.get("ok"), True, fold(text_of(self.proc)))
        problems = gesture_problems(said(self.proc, "back_g"), said(self.proc, "back_move"),
                                    reading(self.proc, "CELL back_row"), reading(self.proc, "CELL back_move"),
                                    the_g.get("action"), BONE_NAME, "g with the keyboard back on the viewport")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual((reading(self.proc, "CELL back_escape").get("candidate_poses") or 0), 0,
                         "Esc after that gesture left a candidate pose behind: %r"
                         % (reading(self.proc, "CELL back_escape"),))

    def test_a_doctored_gesture_answer_is_caught(self):
        """反证：把"这一下走了键位表"那几格改一处，手势那一条判据必须红。"""
        the_g = the_row(self.table, "g")
        pressed = said(self.proc, "bone_g")
        moved = said(self.proc, "bone_g_move")
        before = reading(self.proc, "CELL bone_row")
        after = reading(self.proc, "CELL bone_g_move")
        data = pressed.get("data") or {}
        broken = (("the keymap was not consulted", dict(data, keymap_consulted=False)),
                  ("the key landed on another action", dict(data, action="mmdm_action_keypose")),
                  ("the focus widget took the key", dict(data, taken_by_the_focus_widget=True)))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertTrue(gesture_problems(dict(pressed, data=doctored), moved, before, after,
                                                 the_g.get("action"), BONE_NAME, "the doctored answer"),
                                "the criterion stayed green on a gesture answer whose %s" % label)
        refused = dict(moved, ok=False, said="[FAIL] no drag")
        self.assertTrue(gesture_problems(pressed, refused, before, after, the_g.get("action"), BONE_NAME, "broken"),
                        "the criterion stayed green on a pointer move that was refused (no gesture in progress)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
