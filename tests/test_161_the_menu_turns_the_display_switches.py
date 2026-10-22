#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""视图菜单里那三行（手柄 / 网格 / 坐标轴）把会话那三个显示开关翻个面，勾选态跟着会话走。

判的是窗口自己报出来的读数：探针的 [MENU] 行（每一行的落点、可勾选、勾选态）与 [STEP] 行
（算子自己那句话：display: gizmo=on grid=off axes=on）。判据不读源码（ADR-0045）。

一、三行都在 View 菜单里，落点都是 render_display 那条算子，且都可勾选。
二、点一行只翻它自己那一个开关，另外两个一动不动（算子自己那句话说了算）。
三、菜单上的勾选态跟着会话走：最后一次点击之后，菜单表与算子那句话说的是同一件事。
四、反证：把坏读数（没翻、翻了别的、勾选态与会话说的不是一回事）喂进同一个判定函数，
    它们必须红并点名。

射程：这一族判的是菜单这一层（点得动、翻得对、勾选态对得上）。三个开关画出来什么样由
test_156 那一族判（像素），这一族不判像素，也不判渲染设备那一格。
"""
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

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")

SWITCHES = ("gizmo", "grid", "axes")
ACTION_OF = {"gizmo": "mmdm_action_view_gizmo",
             "grid": "mmdm_action_view_grid",
             "axes": "mmdm_action_view_axes"}
VIEW_MENU = "mmdm_menu_view"
DISPLAY_COMMAND = "render_display"

#   点的那几行：网格、坐标轴、手柄，再点一次网格（翻回来 —— 勾选态不是单向的 latch）。
CLICKS = ("grid", "axes", "gizmo", "grid")

MENU_ROW = re.compile(
    r"^\[MENU\] window menu (?:(?P<tag>after-ops) )?row (?P<name>\S+) "
    r"landing=(?P<landing>\S+) target=(?P<target>\S+) args=(?P<args>\S+) "
    r"checkable=(?P<checkable>[01]) checked=(?P<checked>[01]) enabled=(?P<enabled>[01])$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
STEP_LINE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


TMP = tmp_root.tmp_dir("t161-display-switches")


def write_script(lines):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "display-switches.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(line + "\n" for line in lines))
    return path


def trigger(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


def run_window_probe(script):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    argv = ["window_probe", "--profile", "none", "--script", script]
    return subprocess.run([environment.exe] + argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def menu_rows(blob, after=False):
    out = {}
    for line in (blob or "").splitlines():
        match = MENU_ROW.match(line.strip())
        if match is None:
            continue
        fields = match.groupdict()
        if bool(fields["tag"]) != after:
            continue
        fields["checked"] = fields["checked"] == "1"
        fields["checkable"] = fields["checkable"] == "1"
        fields["enabled"] = fields["enabled"] == "1"
        out[fields["name"]] = fields
    return out


def action_lines(blob):
    out = {}
    for line in (blob or "").splitlines():
        match = ACTION_LINE.match(line.strip())
        if match is not None:
            out[match.group("name")] = match.groupdict()
    return out


def step_at(blob, index):
    """探针按 op 序号报读数；同一行被点两次时（网格点两次），按序号取才不会取到第一次那一条。"""
    for line in (blob or "").splitlines():
        match = STEP_LINE.match(line.strip())
        if match is not None and int(match.group("index")) == index:
            return match.groupdict()
    return None


def display_state_of(sentence):
    """算子自己那句话（display: gizmo=on grid=off axes=on）-> {开关: "on" / "off"}。"""
    out = {}
    for piece in (sentence or "").split():
        if "=" not in piece:
            continue
        name, value = piece.split("=", 1)
        if name in SWITCHES and value in ("on", "off"):
            out[name] = value
    return out


def menu_state_of(rows):
    """菜单表里那三行 -> {开关: 勾选 / 没勾}。"""
    out = {}
    for switch in SWITCHES:
        row = rows.get(ACTION_OF[switch])
        if row is not None:
            out[switch] = row["checked"]
    return out


def turn_problems(label, clicked, before, after, menu_after=None):
    """点一行该翻的那一个开关：before / after 是 {开关: "on" / "off"}，menu_after 是菜单的勾选态。"""
    problems = []
    if sorted(after) != sorted(SWITCHES):
        problems.append("%s: the answer does not name all three switches: %s" % (label, sorted(after)))
        return problems
    if before.get(clicked) not in ("on", "off"):
        problems.append("%s: there is no reading of the switch %s before the click: %s"
                        % (label, clicked, sorted(before.items())))
    elif after[clicked] == before[clicked]:
        problems.append("%s: the clicked switch %s did not turn around (it was %s and it stayed %s)"
                        % (label, clicked, before[clicked], after[clicked]))
    for name in SWITCHES:
        if name == clicked:
            continue
        if name in before and after.get(name) != before.get(name):
            problems.append("%s: the switch %s moved although only %s was clicked (%s -> %s)"
                            % (label, name, clicked, before.get(name), after.get(name)))
    if menu_after is not None:
        for name in SWITCHES:
            wanted = after.get(name) == "on"
            if name not in menu_after:
                problems.append("%s: the menu table has no row for the switch %s" % (label, name))
            elif menu_after[name] != wanted:
                problems.append("%s: the menu's check mark for %s is %s while the session says %s"
                                % (label, name, "on" if menu_after[name] else "off", after.get(name)))
    return problems


class TheMenuTurnsTheDisplaySwitchesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        lines = ["mmdm.invoke_operator('open_model', path=%r)" % MODEL]
        lines += [trigger(ACTION_OF[switch]) for switch in CLICKS]
        cls.proc = run_window_probe(write_script(lines))
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.before_rows = menu_rows(cls.blob)
        cls.after_rows = menu_rows(cls.blob, after=True)
        cls.actions = action_lines(cls.blob)
        cls.steps = [step_at(cls.blob, 1 + index) for index in range(len(CLICKS))]
        cls.before_state = {switch: ("on" if cls.before_rows.get(ACTION_OF[switch], {}).get("checked") else "off")
                            for switch in SWITCHES}
        #   每点一次之后的那一份：states[0] 是点之前（菜单表读的那一份），states[i+1] 是第 i 次点之后。
        cls.states = [dict(cls.before_state)]
        for step in cls.steps:
            cls.states.append(display_state_of((step or {}).get("message")))
        print("[T160] the menu rows before the clicks: %s" % sorted(cls.before_state.items()))
        for switch, step in zip(CLICKS, cls.steps):
            print("[T160] clicking %s: %s" % (switch, fold((step or {}).get("message"), 200)))

    def test_the_three_rows_are_there_and_they_land_on_the_display_operator(self):
        problems = []
        for switch in SWITCHES:
            name = ACTION_OF[switch]
            row = self.before_rows.get(name)
            if row is None:
                problems.append("%s: the menu table has no row for it" % name)
                continue
            if row["landing"] != "operator":
                problems.append("%s: it does not land on an operator (landing=%s)" % (name, row["landing"]))
            if row["target"] != DISPLAY_COMMAND:
                problems.append("%s: it lands on %s instead of %s" % (name, row["target"], DISPLAY_COMMAND))
            if row["args"] != switch:
                problems.append("%s: it names the argument %s instead of %s" % (name, row["args"], switch))
            if not row["checkable"]:
                problems.append("%s: it is not checkable, so the menu cannot show which way the switch stands" % name)
            if not row["enabled"]:
                problems.append("%s: it is disabled" % name)
            action = self.actions.get(name)
            if action is None:
                problems.append("%s: the window reports no such action" % name)
                continue
            if action["menu"] != VIEW_MENU:
                problems.append("%s: it sits in the menu %s instead of %s" % (name, action["menu"], VIEW_MENU))
            if action["command"] != DISPLAY_COMMAND:
                problems.append("%s: it runs %s instead of %s" % (name, action["command"], DISPLAY_COMMAND))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_click_turns_around_its_own_switch_and_leaves_the_others_alone(self):
        problems = []
        for index, switch in enumerate(CLICKS):
            step = self.steps[index]
            if step is None:
                problems.append("the click on %s left no reading behind" % switch)
                break
            if step["ok"] != "1" or step["status"] != "ok":
                problems.append("the click on %s was refused: %s" % (switch, fold(step["message"], 200)))
                break
            if step["command"] != DISPLAY_COMMAND:
                problems.append("the click on %s ran %s instead of %s" % (switch, step["command"], DISPLAY_COMMAND))
            problems.extend(turn_problems("the click on %s" % switch, switch,
                                          self.states[index], self.states[index + 1]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_check_marks_follow_the_session(self):
        problems = turn_problems("the menu table after the clicks", CLICKS[-1],
                                 self.states[-2], self.states[-1], menu_state_of(self.after_rows))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_row_that_never_turns_around_turns_it_red(self):
        before = {"gizmo": "on", "grid": "on", "axes": "on"}
        problems = turn_problems("the control arm", "grid", before, dict(before))
        self.assertTrue(problems, "a click that changed nothing went green")
        self.assertIn("did not turn around", "\n".join(problems))

    def test_a_click_that_moved_another_switch_turns_it_red(self):
        before = {"gizmo": "on", "grid": "on", "axes": "on"}
        after = {"gizmo": "on", "grid": "off", "axes": "off"}
        problems = turn_problems("a click that moved the axes too", "grid", before, after)
        self.assertTrue(problems, "a click that moved a second switch went green")
        self.assertIn("axes", "\n".join(problems))

    def test_a_check_mark_that_does_not_follow_the_session_turns_it_red(self):
        before = {"gizmo": "on", "grid": "on", "axes": "on"}
        after = {"gizmo": "on", "grid": "off", "axes": "on"}
        menu_after = {"gizmo": True, "grid": True, "axes": True}
        problems = turn_problems("a check mark that stayed behind", "grid", before, after, menu_after)
        self.assertTrue(problems, "a check mark that does not follow the session went green")
        self.assertIn("check mark", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
