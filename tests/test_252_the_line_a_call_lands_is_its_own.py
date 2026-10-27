#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是真窗口里"一次调用落哪一行账"，一步都离不开窗口（账本与控件都是那一扇窗口的）。
"""一次调用落的那一行账是它自己的（票 04 之后的账本分界）。

产品自己声明：一次调用是"做"时恰好落一行账、是"读"时一行都不落（session_executor 的 one-line 判词），
违规是拒绝。一扇窗口里不止一个 WindowSessionAccess（窗口自己、控制台、控制端口、探针 / 脚本），而
"最外层是哪一个"按窗口算 —— 于是"内层那一次调用落了几行"也必须按窗口算：按实例算会把走着另一个账本的
那一行记到最外层头上，最外层那一次调用就被记成两行，产品当场把自己的答案换成一句违规判词（而它其实
做了它说的那件事）。

一、键盘停在属性面板那一格上、那一格握着一个没落笔的数，然后把键盘交走：这一步是"交接"（一行前台账）
   加那一格的落笔（一行会话账，它是内层那一次调用自己的）。答案必须是它自己的答案（交到了谁），
   而两行账都要真的在：那一格的数落进了运动，撤销栈随之涨一格。
二、同一个分界在窗口那条按键入口上也一样：回车落在那一格上，落笔那一行归那一格，窗口这一行归窗口。
三、反面的对照：没有待落笔的东西时，一次调用仍旧只落它自己那一行（读的那几条一行都不落）。

期望值来自票面与产品另一条读数：类型的那两个数（1.5 / 2.5）、"一次做一次恰好一行"（产品自己的声明）、
"一次编辑一格撤销"（撤销栈那两格）。不读 src/ 下的任何文本、不取时间、不看这台机器当时多忙。

判不了什么：
- 账本里那一行怎么分家只有"哪一册多了几行"这一面读得到（account_delta / record_delta），行文本身不判
  （它是措辞）。
- 内层那一次调用自己有几次内层（三层以上）时每层的归属：本模块只覆盖"最外层 + 它的直接内层"。
- 别的前台（控制台、控制端口）当最外层时的分界：判的是脚本这一条路，它们走的是同一个判定。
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

TMP = tmp_root.tmp_dir("t252-the-line-a-call-lands-is-its-own")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")

BONE_ROW = "bone:0"
VIEWPORT = "mmdm_viewport"
TREE = "mmdm_structure_tree"
GRID = "mmdm_time_view_grid"
PX_BOX = "mmdm_prop_px"
PY_BOX = "mmdm_prop_py"
PX = 1.5
PY = 2.5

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
    say(tag, {name: state.get(name) for name in ("undo_depth", "undo_cursor", "candidate_poses")})


def field(tag, wanted):
    live = mmdm.invoke_operator("widgets")["data"]
    properties = live.get("properties") or {}
    values = dict((one.get("component"), one.get("value")) for one in properties.get("values") or ())
    say(tag, {"bone": properties.get("bone"), "value": values.get(wanted)})


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
mmdm.invoke_operator("structure_row", row=@BONE_ROW@)

# 一、键盘停在那一格上，那一格握着一个没落笔的数；把键盘交走的那一刻它落笔
say("SAID hold_px", said("properties_field", component="px", phase="typing", text="@PX@"))
say("SAID on_px", said("window_focus", widget=@PX_BOX@))
cells("CELL a_before")
say("SAID away", said("window_focus", widget=@VIEWPORT@))
cells("CELL a_after")
field("FIELD a", "px")

# 二、同一个分界在按键那一条入口上：回车落在那一格上
say("SAID hold_py", said("properties_field", component="py", phase="typing", text="@PY@"))
say("SAID on_py", said("window_focus", widget=@PY_BOX@))
cells("CELL b_before")
say("SAID return", said("window_key", key="return"))
cells("CELL b_after")
field("FIELD b", "py")

# 三、没有待落笔的东西时：一次调用仍旧只落它自己那一行（先把键盘从那一格上收走，那一格已经没有东西了）
say("SAID off_field", said("window_focus", widget=@GRID@))
cells("CELL c_before")
say("SAID g", said("window_key", key="g"))
say("SAID escape", said("window_key", key="escape"))
say("SAID tree", said("window_focus", widget=@TREE@))
cells("CELL c_after")
'''
SCRIPT = (SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
          .replace("@BONE_ROW@", repr(BONE_ROW)).replace("@VIEWPORT@", repr(VIEWPORT))
          .replace("@TREE@", repr(TREE)).replace("@GRID@", repr(GRID))
          .replace("@PX_BOX@", repr(PX_BOX)).replace("@PY_BOX@", repr(PY_BOX))
          .replace("@PX@", str(PX)).replace("@PY@", str(PY)))

NAMED = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")
STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<label>.*) ok=(?P<ok>\d+) status=(?P<status>\S+) "
                  r"action=(?P<action>\S*) command=(?P<command>\S*) account_delta=(?P<account_delta>-?\d+) "
                  r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
                  r"record_lines=(?P<record_lines>\d+) ")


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
    path = os.path.join(TMP, "lines.py")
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
    return out


def reading(proc, tag):
    for found, payload in readings(proc):
        if found == tag:
            return payload
    raise AssertionError("the script printed no %r reading: %s" % (tag, fold(text_of(proc))))


def said(proc, name):
    return reading(proc, "SAID " + name)


def steps(proc):
    """产品自己印的每一步事实：这一步落了会话账几行、前台账几行、它自己认不认这一步。"""
    out = []
    for line in (proc.stdout or "").splitlines():
        found = STEP.match(line.strip())
        if found is None:
            continue
        row = dict(found.groupdict())
        for name in ("index", "ok", "account_delta", "account_lines", "record_delta", "record_lines"):
            row[name] = int(row[name])
        out.append(row)
    if not out:
        raise AssertionError("the window printed not one [STEP] row: %s" % fold(text_of(proc)))
    return out


def step(proc, label):
    found = [row for row in steps(proc) if row["label"] == label]
    if len(found) != 1:
        raise AssertionError("the window printed %d [STEP] row(s) for the step %r (%r)"
                             % (len(found), label, [row["label"] for row in steps(proc)]))
    return found[0]


def settled_problems(answer, row, before, after, read_back, wanted_value, wanted):
    """那一步：答案必须是它自己的那一份，而两行账都要真的在（内层那一行归内层）。"""
    problems = []
    data = answer.get("data") or {}
    if answer.get("ok") is not True:
        problems.append("the step was answered with a refusal (%r): what it did is reported as not done"
                        % (answer.get("said"),))
    if wanted == "focus":
        if data.get("focus") != VIEWPORT:
            problems.append("the answer reads the keyboard on %r, and it was handed to %r"
                            % (data.get("focus"), VIEWPORT))
    else:
        if data.get("focus_is_a_text_input") is not True:
            problems.append("this Return was pressed while the keyboard sat on %r (a text input: %r), and it was"
                            " on the properties field %r"
                            % (data.get("focus"), data.get("focus_is_a_text_input"), PY_BOX))
    if row["ok"] != 1 or row["status"] != "ok":
        problems.append("the window's own step row says ok=%d status=%r: this step is not reported as done"
                        % (row["ok"], row["status"]))
    if row["account_delta"] != 1:
        problems.append("the session's account grew by %d line(s) at this step, and the number that was held"
                        " lands into the motion exactly once" % row["account_delta"])
    if row["record_delta"] != 1:
        problems.append("the front-end record grew by %d line(s) at this step, and this step's own line is one"
                        % row["record_delta"])
    if (after.get("undo_depth"), after.get("undo_cursor")) != (before.get("undo_depth", 0) + 1,
                                                              before.get("undo_cursor", 0) + 1):
        problems.append("the undo stack stands at %r / %r after this step and at %r / %r before it: the number"
                        " that landed is one editable step"
                        % (after.get("undo_depth"), after.get("undo_cursor"),
                           before.get("undo_depth"), before.get("undo_cursor")))
    if read_back is None or abs(float(read_back) - float(wanted_value)) > 1e-9:
        problems.append("the properties panel reads %r for that component, and %r is what was typed into it and"
                        " what the commit writes into the motion" % (read_back, wanted_value))
    return problems


def plain_problems(answer, row):
    """没有待落笔的东西时：答案它自己那一份，并且这一步只落它自己那一行前台账。"""
    problems = []
    if answer.get("ok") is not True:
        problems.append("the step was answered with a refusal (%r)" % (answer.get("said"),))
    if row["ok"] != 1 or row["status"] != "ok":
        problems.append("the window's own step row says ok=%d status=%r" % (row["ok"], row["status"]))
    if row["account_delta"] != 0 or row["record_delta"] != 1:
        problems.append("this step moved %d session line(s) and %d front-end line(s), and with nothing held it is"
                        " one line of its own" % (row["account_delta"], row["record_delta"]))
    return problems


class TheLineACallLandsIsItsOwnTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))
        for name in ("hold_px", "on_px", "hold_py", "on_py"):
            if said(cls.proc, name).get("ok") is not True:
                raise AssertionError("the %r step of this run was refused (%r): the string this module judges"
                                     " did not run" % (name, said(cls.proc, name).get("said")))

    # 一、交接把那一格握着的数落了笔
    def test_a_hand_over_that_settles_a_pending_number_answers_as_itself(self):
        answer = said(self.proc, "away")
        row = step(self.proc, "window_focus widget=%s" % VIEWPORT)
        print("[T252] hand-over away: answer=%r row=%r" % (answer.get("data"), row))
        problems = settled_problems(answer, row, reading(self.proc, "CELL a_before"),
                                    reading(self.proc, "CELL a_after"),
                                    reading(self.proc, "FIELD a").get("value"), PX, "focus")
        self.assertEqual(problems, [], "\n".join(problems))

    # 二、同一个分界在窗口那条按键入口上
    def test_the_same_boundary_under_the_window_key(self):
        answer = said(self.proc, "return")
        row = step(self.proc, "window_key key=return")
        print("[T252] Return on the field: answer=%r row=%r" % (answer.get("data"), row))
        problems = settled_problems(answer, row, reading(self.proc, "CELL b_before"),
                                    reading(self.proc, "CELL b_after"),
                                    reading(self.proc, "FIELD b").get("value"), PY, "key")
        self.assertEqual(problems, [], "\n".join(problems))

    # 三、没有待落笔的东西时的一次调用
    def test_a_call_with_nothing_held_lands_its_own_line_only(self):
        problems = []
        for name, label in (("off_field", "window_focus widget=%s" % GRID), ("g", "window_key key=g"),
                            ("escape", "window_key key=escape"),
                            ("tree", "window_focus widget=%s" % TREE)):
            answer = said(self.proc, name)
            row = step(self.proc, label)
            print("[T252] plain %r: answer=%r row=%r" % (name, answer.get("data"), row))
            problems.extend(plain_problems(answer, row))
        self.assertEqual(problems, [], "\n".join(problems))
        after = reading(self.proc, "CELL c_after")
        self.assertEqual((after.get("candidate_poses") or 0), 0,
                         "the plain steps left %r candidate pose(s) behind: %r"
                         % (after.get("candidate_poses"), after))

    def test_a_doctored_step_is_caught(self):
        """反证：把交接那一步的读数改一处（两行都不算 / 只算自己 / 没做成 / 那个数没落 / 撤销栈没动），判据必须红。"""
        answer = said(self.proc, "away")
        row = step(self.proc, "window_focus widget=%s" % VIEWPORT)
        before = reading(self.proc, "CELL a_before")
        after = reading(self.proc, "CELL a_after")
        value = reading(self.proc, "FIELD a").get("value")
        rows = (("the session's line is not counted", dict(row, account_delta=0)),
                ("this step's own line is not counted", dict(row, record_delta=0)),
                ("this step is not reported as done", dict(row, ok=0, status="refused")),
                ("the session's line is counted twice", dict(row, account_delta=2)))
        for label, doctored in rows:
            with self.subTest(doctored=label):
                self.assertTrue(settled_problems(answer, doctored, before, after, value, PX, "focus"),
                                "the criterion stayed green on a step whose answer has %s" % label)
        cells = (("the undo stack did not move", before),
                 ("the undo stack moved twice", dict(after, undo_depth=after.get("undo_depth", 0) + 1)))
        for label, doctored in cells:
            with self.subTest(doctored=label):
                self.assertTrue(settled_problems(answer, row, before, doctored, value, PX, "focus"),
                                "the criterion stayed green on a step whose %s" % label)
        values = (("the number did not land in the panel", 0.0),
                  ("another number landed", PX + 1.0))
        for label, doctored in values:
            with self.subTest(doctored=label):
                self.assertTrue(settled_problems(answer, row, before, after, doctored, PX, "focus"),
                                "the criterion stayed green on a step where %s" % label)
        answers = (("the answer is a refusal", dict(answer, ok=False, refused=True,
                                                    said="[FAIL] it wrote two accounting lines")),
                   ("the answer read the keyboard back on another widget",
                    dict(answer, data=dict(answer.get("data") or {}, focus=TREE))))
        for label, doctored in answers:
            with self.subTest(doctored=label):
                self.assertTrue(settled_problems(doctored, row, before, after, value, PX, "focus"),
                                "the criterion stayed green on a step whose %s" % label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
