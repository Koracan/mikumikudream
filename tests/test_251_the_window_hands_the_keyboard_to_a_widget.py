#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口自己那一格焦点，两次跑各是一扇新窗口，没有窗口就没有焦点可交。
"""窗口能把键盘交给某个控件（票 04）。

一条窗口侧的接缝：window_focus 把键盘交给点名的那个控件，接完读一次自己的答案（答案里 focus 那一格
就是从控件树上读回来的那一个名字）。它归窗口私有那一档：不进会话状态、不进工程、不进撤销栈。
两次离屏窗口：第一扇把键盘交出去，并把"交不出去的两种"各试一次；第二扇是"关窗重开"，只读它的默认焦点。

一、交给结构视图之后，答案读回的焦点正是它。
二、交给视口之后，答案读回的焦点正是它（与上一条同一份读数上的两个不同名字）。
三、不认识的名字：具名拒绝，焦点一个字节没动 —— 拒绝前后往同一个输入框里各打一个字，它还接得住。
四、接不住的控件（默认藏着的控制台输出）也被具名拒绝：读回的那一格不是把请求原样抄回来。
五、它不进会话状态：交过之后读会话状态，整份文档一格不变（键与值都比）。
六、关窗重开一场新窗口，焦点回默认：第二扇窗口第一次读到的焦点是第一扇窗口那个默认焦点（结构视图不是）。

期望值来自票面与产品另一条读数："交给谁读回谁"（票面第一、二条；第二个读者是紧接那一下按键答案里的 focus
那一格 —— 接缝自己报的那一格抄请求也能编出来，而按键那一格读的是按键那一刻真的握着键盘的控件）、
"不认识就具名拒绝"（第三条）、"不进会话状态"（第四条）、"关窗重开回到默认"（第五条）；那两扇窗口的默认
焦点由产品自己的答案说。
不读 src/ 下的任何文本、不取时间、不看这台机器当时多忙。

判不了什么：
- 一个能接焦点的控件被交给之后，用户接下来按的键是不是真落在它身上：那是 03 那一支的事
  （焦点在结构视图时按键到不到得了手势入口），本模块判的是"交得过去、读得回来"。
- "焦点回默认"里的那个默认是谁定的：判的是第二扇窗口与第一扇窗口的各一次读数相同、且不是被交出去的那一个。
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

TMP = tmp_root.tmp_dir("t251-the-window-hands-the-keyboard")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")

TREE = "mmdm_structure_tree"
VIEWPORT = "mmdm_viewport"
CONSOLE_INPUT = "mmdm_console_input"
HIDDEN = "mmdm_console_output"
UNKNOWN = "mmdm_no_such_widget"
BONE_ROW = "bone:0"

BODY = '''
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


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
say("SAID row", said("structure_row", row=@BONE_ROW@))

# 这一扇窗口的默认焦点：手势那一行由窗口自己派发，答案点名这一下键盘在谁手上（没有交过任何东西）。
say("SAID default_g", said("window_key", key="g"))
say("SAID default_escape", said("window_key", key="escape"))

say("SAID tree", said("window_focus", widget=@TREE@))
# 同一个事实的第二个读者：手势那一行由窗口自己派发，它的答案点名这一下键盘在谁手上。
say("SAID tree_press", said("window_key", key="g"))
say("SAID tree_press_escape", said("window_key", key="escape"))

say("STATE before", mmdm.invoke_operator("state")["data"])
say("SAID viewport", said("window_focus", widget=@VIEWPORT@))
say("SAID hidden", said("window_focus", widget=@HIDDEN@))
say("SAID unknown", said("window_focus", widget=@UNKNOWN@))
say("SAID tree_again", said("window_focus", widget=@TREE@))
say("STATE after", mmdm.invoke_operator("state")["data"])

# 焦点一个字节没动：同一个输入框在两次拒绝的前后各接住一个字。
say("SAID console_on", said("toggle_panel", panel="console"))
say("SAID typed_one", said("window_key", key="q"))
say("SAID unknown_at_the_input", said("window_focus", widget=@UNKNOWN@))
say("SAID typed_two", said("window_key", key="q"))
say("SAID console_off", said("toggle_panel", panel="console"))
'''
BODY = (BODY.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
        .replace("@BONE_ROW@", repr(BONE_ROW)).replace("@TREE@", repr(TREE))
        .replace("@VIEWPORT@", repr(VIEWPORT)).replace("@HIDDEN@", repr(HIDDEN))
        .replace("@UNKNOWN@", repr(UNKNOWN)))

FRESH = '''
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


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
say("SAID row", said("structure_row", row=@BONE_ROW@))
say("SAID fresh_g", said("window_key", key="g"))
'''
FRESH = (FRESH.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
         .replace("@BONE_ROW@", repr(BONE_ROW)))

NAMED = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def run_window(body, name):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        named = NAMED.match(line.strip())
        if named is not None:
            out.append((named.group("tag") + " " + named.group("name"), json.loads(named.group("json"))))
    return out


def reading(proc, tag):
    for found, payload in readings(proc):
        if found == tag:
            return payload
    raise AssertionError("the script printed no %r reading: %s" % (tag, fold(text_of(proc))))


def said(proc, name):
    return reading(proc, "SAID " + name)


def handed_problems(pressed, wanted):
    """交出去那一下：成了，而且答案读回的焦点就是点名的那个控件。"""
    problems = []
    data = pressed.get("data") or {}
    if pressed.get("ok") is not True:
        problems.append("handing the keyboard to %r was refused: %r" % (wanted, pressed.get("said")))
        return problems
    if data.get("widget") != wanted:
        problems.append("the answer names %r as the widget it was asked for" % (data.get("widget"),))
    if data.get("focus") != wanted:
        problems.append("the answer read the focus back on %r, and the keyboard was handed to %r"
                        % (data.get("focus"), wanted))
    return problems


def refusal_problems(pressed, wanted):
    """交不出去那一下：具名拒绝（那句话点名那个控件），不是"成了"。"""
    problems = []
    if pressed.get("refused") is not True:
        problems.append("handing the keyboard to %r was accepted (%r), and it cannot be handed there"
                        % (wanted, pressed))
        return problems
    if wanted not in str(pressed.get("said") or ""):
        problems.append("the refusal does not name the widget it was asked for (%r): %r"
                        % (wanted, pressed.get("said")))
    return problems


class TheWindowHandsTheKeyboardTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window(BODY, "body.py")
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))
        cls.fresh = run_window(FRESH, "fresh.py")
        if cls.fresh.returncode != 0:
            raise AssertionError("the second (fresh) window exited rc=%s: %s"
                                 % (cls.fresh.returncode, fold(text_of(cls.fresh))))

    # 一、交给结构视图（第二个读者是紧接那一下按键自己的 focus 那一格）
    def test_the_keyboard_lands_on_the_structure_view(self):
        pressed = said(self.proc, "tree")
        print("[T251] tree: %r / the press after it: %r"
              % (pressed.get("data"), (said(self.proc, "tree_press").get("data") or {}).get("focus")))
        problems = handed_problems(pressed, TREE)
        pressed_after = said(self.proc, "tree_press")
        seen = (pressed_after.get("data") or {}).get("focus")
        if pressed_after.get("ok") is not True or seen != TREE:
            problems.append("the key pressed right after the hand-over reads the keyboard on %r (%r), and it was"
                            " handed to %r: the answer of the hand-over alone can say anything"
                            % (seen, pressed_after.get("said"), TREE))
        self.assertEqual(problems, [], "\n".join(problems))

    # 二、交给视口
    def test_the_keyboard_lands_on_the_viewport_and_the_two_readings_differ(self):
        pressed = said(self.proc, "viewport")
        print("[T251] viewport: %r" % (pressed.get("data"),))
        problems = handed_problems(pressed, VIEWPORT)
        if (pressed.get("data") or {}).get("focus") == (said(self.proc, "tree").get("data") or {}).get("focus"):
            problems.append("both hand-overs read the focus back on the same name: the cell does not follow what"
                            " really holds the keyboard")
        self.assertEqual(problems, [], "\n".join(problems))

    # 三、不认识的名字：具名拒绝，焦点一个字节没动
    def test_an_unknown_name_is_refused_by_name_and_the_focus_does_not_move(self):
        pressed = said(self.proc, "unknown")
        print("[T251] unknown: %r" % (pressed,))
        problems = refusal_problems(pressed, UNKNOWN)
        one = (said(self.proc, "typed_one").get("data") or {})
        two = (said(self.proc, "typed_two").get("data") or {})
        refused_again = said(self.proc, "unknown_at_the_input")
        problems.extend(refusal_problems(refused_again, UNKNOWN))
        for name, data, wanted in (("before", one, 1), ("after", two, 2)):
            if data.get("focus") != CONSOLE_INPUT or data.get("focus_is_a_text_input") is not True:
                problems.append("the %s the refused hand-over the keyboard sat on %r (a text input: %r), and it"
                                " has to stay in the console's input line"
                                % (name, data.get("focus"), data.get("focus_is_a_text_input")))
            if data.get("focus_input_chars") != wanted:
                problems.append("the %s the refused hand-over the input line holds %r character(s), and one typed"
                                " key adds exactly one" % (name, data.get("focus_input_chars")))
        self.assertEqual(problems, [], "\n".join(problems))

    # 四、接不住的控件也被具名拒绝
    def test_a_widget_that_cannot_take_the_keyboard_is_refused_by_name(self):
        pressed = said(self.proc, "hidden")
        print("[T251] hidden: %r" % (pressed,))
        self.assertEqual(refusal_problems(pressed, HIDDEN), [], "\n".join(refusal_problems(pressed, HIDDEN)))

    def test_a_doctored_hand_over_answer_is_caught(self):
        """反证：把"交出去那一下"的答案改一处（读回另一个名字 / 名字空着 / 拒绝被写成成功），判据必须红。"""
        pressed = said(self.proc, "tree")
        data = pressed.get("data") or {}
        broken = (("the focus reads back on another widget", dict(pressed, data=dict(data, focus=VIEWPORT))),
                  ("the answer reads back nothing", dict(pressed, data=dict(data, focus=""))),
                  ("the widget it was asked for is another one", dict(pressed, data=dict(data, widget=VIEWPORT))),
                  ("a refusal was answered as a hand-over", dict(pressed, ok=False, refused=True,
                                                                 said="[FAIL] nowhere to put it")))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertTrue(handed_problems(doctored, TREE),
                                "the criterion stayed green on a hand-over answer whose %s" % label)
        refused = said(self.proc, "unknown")
        self.assertTrue(refusal_problems(dict(refused, refused=False, ok=True, said=""),
                                         UNKNOWN),
                        "the criterion stayed green on a refusal that was answered as a hand-over")

    # 五、它不进会话状态
    def test_the_hand_over_leaves_the_session_state_alone(self):
        before = reading(self.proc, "STATE before")
        after = reading(self.proc, "STATE after")
        self.assertTrue(before, "the state document is empty: this criterion would compare nothing")
        differing = sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name))
        print("[T251] state cells=%d differing=%r" % (len(before), differing))
        self.assertEqual(differing, [],
                         "handing the keyboard around changed the session state: %r"
                         % ({name: (before.get(name), after.get(name)) for name in differing},))

    # 六、关窗重开：焦点回默认
    def test_a_window_started_afterwards_is_back_on_its_default_focus(self):
        opened = said(self.proc, "default_g")
        fresh = said(self.fresh, "fresh_g")
        first = (opened.get("data") or {}).get("focus")
        again = (fresh.get("data") or {}).get("focus")
        print("[T251] default focus: first window %r, fresh window %r" % (first, again))
        problems = []
        for label, answer, focus in (("the first window", opened, first), ("the fresh window", fresh, again)):
            if answer.get("ok") is not True or not focus:
                problems.append("%s's own default focus is not readable (%r): the gesture key is what names the"
                                " widget that holds the keyboard there" % (label, answer))
        if first and again and first != again:
            problems.append("the fresh window reads its focus on %r while a window opened the same way reads it on"
                            " %r: the hand-over crossed the window" % (again, first))
        if again == TREE:
            problems.append("the fresh window's keyboard sits on the structure view: that is where the previous"
                            " window left it, not where a new window starts")
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
