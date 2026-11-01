#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 18 削过：两条把摘掉 / 改类型的参数表喂回判定函数的反证、一条把读数改坏的臂、面板三次读数（与「每个开关读回来」同一事实）、两份工程逐字节相同（与「撤销栈与存盘点没动」同一件坏事，且 test_150 已判同一件事）、像素那两条反证臂。重新立的条件：开关的像素差成为一个独立读数，或工程文件那一格换成机读的「这一格没进工程」。
票 09 退场一条：「四次按压之后撤销栈是空的（0 条）」。它原来判的是"四次按压一条也没往栈里加"，但用的是绝对数，而绝对数建立在"开场不往撤销栈里记东西"上；今天开场自己就落一条（装模型是一次可撤销的追加）。同一件事实由同一条用例里 before / after 两格必须相同判。重新立的条件：开场那几次调用重新变成不留撤销项的装载，或产品自报"这一次调用有没有动撤销栈"。"""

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

import tmp_root                                   # noqa: E402
from api_json_support import operator_face        # noqa: E402 —— 机读出口那个取数口只有那一处
from door_support import door                     # noqa: E402 —— 开场那几次调用的顺序只有那一处
from png_reading_support import MODEL, fixture     # noqa: E402
import hashing                                    # noqa: E402 —— sha256 那一份实现（全仓只有这一份）
import test_135_the_windowless_host_edits as windowless   # noqa: E402 —— 那台没有界面层的宿主只有一个客户端

TMP = tmp_root.tmp_dir("t154-display-switches")

SWITCHES = ("gizmo", "grid", "axes")

ON_THE_SESSION_WAY = ["invoke"]


def fold(text, limit=600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def fresh_dir(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        for leftover in os.listdir(path):
            os.remove(os.path.join(path, leftover))
    os.makedirs(path, exist_ok=True)
    return path


def sha256_of(path):
    return hashing.sha256_file(path)


SWITCH_READING = re.compile(r"(?:^|[\s(|])(gizmo|grid|axes)=(on|off)(?=$|[\s|,)])")


EXPECTED_FACES = {
    "render_display": {
        "ways": ["invoke"],
        "context": ["window", "session"],
        "exact_params": True,
        "params": (("gizmo", "switch", False, ON_THE_SESSION_WAY),
                   ("grid", "switch", False, ON_THE_SESSION_WAY),
                   ("axes", "switch", False, ON_THE_SESSION_WAY),
                   ("bones", "switch", False, ON_THE_SESSION_WAY)),
    },
}


def params_by_name(entry):
    return dict((str(param.get("name")), param) for param in (entry.get("params") or []))


def face_problems(faces, family, expected=None):
    expected = EXPECTED_FACES if expected is None else expected
    if not isinstance(faces, dict) or not faces:
        return ["the operator face is EMPTY: %s would be judged against nothing" % family]
    if family not in expected:
        return ["%s: this criterion carries no expectation for that operator, so nothing was judged"
                % family]
    want = expected[family]
    row = faces.get(family)
    if row is None:
        return ["%s: the machine-readable exit does not report that operator at all" % family]
    problems = []
    if list(row.get("ways") or []) != list(want["ways"]):
        problems.append("%s: it reports the ways %r (expected %r)"
                        % (family, row.get("ways"), want["ways"]))
    if "context" in want and list(row.get("context_requirements") or []) != list(want["context"]):
        problems.append("%s: it reports the context requirements %r (expected %r)"
                        % (family, row.get("context_requirements"), want["context"]))
    if row.get("writes_edit_data") is not False:
        problems.append("%s: it reports writes_edit_data=%r - a display switch is not an edit"
                        % (family, row.get("writes_edit_data")))
    got = params_by_name(row)
    wanted = [item[0] for item in want["params"]]
    if want.get("exact_params", True) and sorted(got) != sorted(wanted):
        problems.append("%s: it reports the parameters %r (expected exactly %r)"
                        % (family, sorted(got), sorted(wanted)))
    for name in wanted:
        if name not in got:
            problems.append("%s: it reports no %s parameter at all (expected the three switches %r)"
                            % (family, name, wanted))
    for name, kind, required, ways in want["params"]:
        param = got.get(name)
        if param is None:
            continue
        if str(param.get("type")) != kind:
            problems.append("%s.%s: it reports the type %r (expected %r)"
                            % (family, name, param.get("type"), kind))
        if bool(param.get("required")) != required:
            problems.append("%s.%s: it reports required=%r (expected %r)"
                            % (family, name, param.get("required"), required))
        if list(param.get("ways") or []) != list(ways):
            problems.append("%s.%s: it reports the ways %r (expected %r)"
                            % (family, name, param.get("ways"), ways))
        if list(param.get("values") or []) != []:
            problems.append("%s.%s: it reports the closed set %r - a switch carries the type's"
                            " own spellings, not a closed set of names"
                            % (family, name, param.get("values")))
    return problems


def switch_reading(answer):
    text = answer.get("text") or answer.get("refusal") or ""
    found = {}
    for name, value in SWITCH_READING.findall(text):
        found[name] = value
    return found


def reading_problems(answer, arm, expected):
    if answer.get("exit_code") != 0:
        return ["%s: it was refused (rc=%r): %s" % (arm, answer.get("exit_code"),
                                                    fold(answer.get("refusal") or ""))]
    found = switch_reading(answer)
    problems = []
    missing = [name for name in SWITCHES if name not in found]
    if missing:
        problems.append("%s: the answer reports no %s cell - a switch that was set has to be readable"
                        " back" % (arm, " / ".join(missing)))
    for name in SWITCHES:
        if name in found and found[name] != expected[name]:
            problems.append("%s: the %s switch reads back %r and this arm put it at %r"
                            % (arm, name, found[name], expected[name]))
    return problems


def refusal_problems(answer, arm, wanted_names):
    if not isinstance(answer, dict):
        return ["%s: the path answered nothing at all" % arm]
    problems = []
    if answer.get("exit_code") != 2:
        problems.append("%s: it answered rc=%r (a refusal is exit code 2): %s"
                        % (arm, answer.get("exit_code"), fold(answer.get("text") or "")))
    if answer.get("refused") is not True:
        problems.append("%s: it is not marked as a refusal: %s" % (arm, fold(json.dumps(answer))))
    sentence = (answer.get("refusal") or "") + " " + (answer.get("text") or "")
    for name in wanted_names:
        if name not in sentence:
            problems.append("%s: the refusal does not name %r: %s" % (arm, name, fold(sentence)))
    return problems


def state_of(answer):
    return answer.get("state") or {}


# 起 / 问 / 收只有那一份客户端，这里只把 scratch 换到本模块自己的根上。
class Host(windowless.WindowlessHost):

    def __init__(self, label):
        windowless.WindowlessHost.__init__(self, label)
        self.data = os.path.join(TMP, label)
        os.makedirs(self.data, exist_ok=True)


class TheTwoParameterTablesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.faces = operator_face()
        print("[T154-face] the exit reports %d operator(s)" % len(cls.faces))

    def test_the_exit_reports_the_session_name(self):
        self.assertIn("render_display", self.faces,
                      "the machine-readable exit does not report render_display at all")

    def test_the_display_table_is_the_one_this_ticket_promises(self):
        problems = face_problems(self.faces, "render_display")
        self.assertEqual(problems, [], "\n".join(problems))


class TheSwitchesOnTheSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.before_file = os.path.join(fresh_dir("project"), "before.project.json")
        cls.after_file = os.path.join(fresh_dir("project-after"), "after.project.json")
        cls.host = Host("host").start()
        for name, params in door(cls.model_path()):
            cls.loaded = cls.host.action(name, params)
        cls.saved = cls.host.action("save_project", {"path": cls.before_file})
        cls.state_before = state_of(cls.host.action("state"))
        cls.presses = {}
        for arm, params, expected in (
                ("gizmo off", {"gizmo": "off"}, {"gizmo": "off", "grid": "on", "axes": "on"}),
                ("grid off", {"grid": "off"}, {"gizmo": "off", "grid": "off", "axes": "on"}),
                ("axes off", {"axes": "off"}, {"gizmo": "off", "grid": "off", "axes": "off"}),
                ("all on", {"gizmo": "on", "grid": "on", "axes": "on"},
                 {"gizmo": "on", "grid": "on", "axes": "on"}),
        ):
            cls.presses[arm] = (cls.host.action("render_display", params), expected)
        cls.refusals = {
            "nothing named": (cls.host.action("render_display", {}),
                              ("--gizmo", "--grid", "--axes")),
            "not a switch": (cls.host.action("render_display", {"grid": "maybe"}), ("grid",)),
        }
        cls.state_after = state_of(cls.host.action("state"))
        cls.saved_again = cls.host.action("save_project", {"path": cls.after_file})
        cls.host.stop()
        for arm, (answer, _expected) in sorted(cls.presses.items()):
            print("[T154-session] %s -> rc=%r %s"
                  % (arm, answer.get("exit_code"), fold(answer.get("text") or "", 160)))
        for arm, (answer, _names) in sorted(cls.refusals.items()):
            print("[T154-session] %s -> rc=%r %s"
                  % (arm, answer.get("exit_code"), fold(answer.get("refusal") or "", 200)))

    @classmethod
    def model_path(cls):
        return fixture(MODEL)

    def test_the_session_was_really_there(self):
        self.assertIs(self.state_before.get("has_model"), True,
                      "the fixture model never got loaded, so every press below spins on nothing: %s"
                      % fold(json.dumps(self.state_before)))
        self.assertFalse(self.state_before.get("dirty"),
                         "the session is dirty right after a save: %s" % fold(json.dumps(self.state_before)))

    def test_each_switch_moves_and_is_read_back(self):
        for arm, (answer, expected) in sorted(self.presses.items()):
            with self.subTest(arm=arm):
                problems = reading_problems(answer, arm, expected)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_refusals_are_named(self):
        for arm, (answer, names) in sorted(self.refusals.items()):
            with self.subTest(arm=arm):
                problems = refusal_problems(answer, arm, names)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_neither_the_undo_stack_nor_the_save_point_nor_the_frame_moved(self):
        for cell in ("undo_depth", "undo_cursor", "dirty", "frame", "has_model", "project_path"):
            with self.subTest(cell=cell):
                self.assertEqual(self.state_after.get(cell), self.state_before.get(cell),
                                 "the cell %s moved from %r to %r: a display switch is not an edit"
                                 % (cell, self.state_before.get(cell), self.state_after.get(cell)))
        #   票 09 退场一条：原来这里还判"四次按压之后撤销栈是空的（0 条）"。那个绝对数建立在"开场不往
        #   撤销栈里记东西"上；今天开场自己就落一条（装模型是一次可撤销的追加）。它判的事实——四次按压
        #   一条也没往栈里加——由上面那一条格子对格子地判（before / after 两格必须相同）。重新立的条件：
        #   开场那几次调用重新变成不留撤销项的装载，或产品自报"这一次调用有没有动撤销栈"。

    def test_the_session_account_gained_one_line_per_press(self):
        presses = [answer for answer, _expected in self.presses.values() if answer.get("exit_code") == 0]
        before = self.state_before.get("account_lines")
        after = self.state_after.get("account_lines")
        self.assertIsInstance(before, int, fold(json.dumps(self.state_before)))
        self.assertIsInstance(after, int, fold(json.dumps(self.state_after)))
        self.assertEqual(after - before, len(presses),
                         "the session account went from %r to %r over %d press(es): every press writes"
                         " exactly one line, and the two refusals write none"
                         % (before, after, len(presses)))


