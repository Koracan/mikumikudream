#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17：保存点与账行数进了键 —— 改了它们，下一次状态就是新值。

会话状态那一份快照按版本命中。这一条判的是"哪些写点在版本里"：一条命令写下的那一行账、以及存盘点。
两臂：控制臂（不注入）绿；产品级注入 $MMDM_STATE_VERSION_STUCK_ON_WRITES=1（把这两件事从版本里拿掉，
也就是把这一票的改动退回去）之后，同一条判据必红并点名判什么 / 期望什么 / 实际拿到什么。

一、账行数进键：连着两次存到同一个路径 —— 第二次除了那一行账之外没有任何一格移动，它自己那一份答案里的
   account_lines 仍要比第一次多 1；紧随其后的那一次读停在这个新值上（读一行都不写，account_lines 不动）。
二、保存点进键：写下一笔编辑之后脏位是 1，存盘之后是 0；再写一笔、再存到同一个路径（路径那一格不动），
   脏位还是 0。第二次存盘这一枪是这一条的要点：除存盘点之外没有任何一格移动。
三、反证两臂：注入时第一条与第二条的第二个存盘各必红；控制臂同一份判据是绿的（否则这一枪空转）。
   注入只冻这两件事：两臂的其余每一格逐字相同。
四、注入的那一行在产品自报里：注入时 stderr 有一行 [WARN] ... TEST INJECTION ...，控制臂没有。

判不了什么

- 只判命令路径上的这两个写点：窗口里"面板各要一次"有没有消失要 GUI 侧计数，这一条判不了。
- 不判别的写点（帧、选择、撤销、预览档）进没进键：那是每一条命令自己的答案与它后面的读数判的。
- 不判墙钟；注入那一臂只证明"这两件事不在版本里时这一条会红"，不证明别的事实。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                       # noqa: E402
import tmp_root                                           # noqa: E402
from control_port_support import Port                     # noqa: E402
from door_support import door_script                      # noqa: E402

TMP = tmp_root.tmp_dir("t331-the-writes-are-in-the-key")
PROJECT = os.path.join(TMP, "session.mmdmproject")
#: 反证：账行数与保存点不再动版本号（把这一票的改动退回去）。
INJECTION = "MMDM_STATE_VERSION_STUCK_ON_WRITES"
BONE = 1
EDITS = (("py", 1.25), ("py", 1.5))
STEPS = ("read0", "select", "read1", "edit1", "save1", "save2", "read2", "edit2", "save3", "read3")
#: 注入只许留下这两格的痕迹；其余每一格两臂逐字相同。
FROZEN = ("account_lines", "dirty")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def state_of(answer, label):
    state = answer.get("state")
    if not isinstance(state, dict):
        raise AssertionError("%s: the answer carries no session state at all (%r)" % (label, state))
    return state


def account_problems(before, written, label):
    """一：这一条命令写下的那一行进了它自己的答案。"""
    problems = []
    was = before.get("account_lines")
    now = written.get("account_lines")
    for cell in (was, now):
        if isinstance(cell, bool) or not isinstance(cell, int):
            return ["%s: account_lines is not a whole number (%r -> %r): the accounting line a command writes is"
                    " what this criterion is about" % (label, was, now)]
    if now != was + 1:
        problems.append("%s: one doing command moved account_lines %r -> %r; it writes exactly one accounting line,"
                        " and the state it hands to its own answer is the one that has it (expected %r, got %r)"
                        % (label, was, now, was + 1, now))
    return problems


def save_point_problems(before, saved, label):
    """二：存盘之后脏位是 0（存盘点进了版本）。"""
    problems = []
    was = before.get("dirty")
    now = saved.get("dirty")
    if was is not True:
        problems.append("%s: the edit before the save did not leave the dirty cell at true (it reads %r): this arm"
                        " would judge a session that has nothing unsaved" % (label, was))
    if now is not False:
        problems.append("%s: after saving, the state's dirty cell reads %r where this reading expects false: the"
                        " save point is part of what the state is made from, so the next state is the new one"
                        " (expected false, got %r)" % (label, now, now))
    return problems


def the_same_cells_problems(one, other, label):
    problems = []
    for cell in sorted(set(one) | set(other)):
        if cell in FROZEN:
            continue
        if one.get(cell) != other.get(cell):
            problems.append("%s: the %r cell reads %r in one arm and %r in the other: the injection is only allowed"
                            " to leave the two writes out of the version" % (label, cell, one.get(cell), other.get(cell)))
    return problems


def an_arm(label, injected):
    """同一份工程、同一串命令；两臂只差那一个环境变量。"""
    port = Port(label=label, env={INJECTION: "1"} if injected else None)
    if port.port is None:
        port.close()
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(port.lines)))

    def run(code, what):
        answer = port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})
        if not answer.get("ok"):
            port.close()
            raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
        return state_of(answer, what)

    try:
        os.makedirs(TMP, exist_ok=True)
        run(door_script(ground_truth.require_miku(), ground_truth.require_lamb()), "the door")
        arm = {}
        arm["read0"] = run("mmdm.invoke_operator('state')['data']", "the first read")
        arm["select"] = run("mmdm.invoke_operator('select_bone', index=%d)['data']" % BONE, "the select")
        arm["read1"] = run("mmdm.invoke_operator('state')['data']", "the read after the select")
        arm["edit1"] = run("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % EDITS[0],
                           "the first edit")
        arm["save1"] = run("mmdm.invoke_operator('save_project', path=%r)['data']" % PROJECT, "the first save")
        arm["save2"] = run("mmdm.invoke_operator('save_project', path=%r)['data']" % PROJECT, "the second save")
        arm["read2"] = run("mmdm.invoke_operator('state')['data']", "the read after the second save")
        arm["edit2"] = run("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % EDITS[1],
                           "the second edit")
        arm["save3"] = run("mmdm.invoke_operator('save_project', path=%r)['data']" % PROJECT, "the third save")
        arm["read3"] = run("mmdm.invoke_operator('state')['data']", "the read after the third save")
        arm["lines"] = list(port.lines)
    finally:
        port.close()
    return arm


_ARMS = {}


def the_control_arm():
    if "control" not in _ARMS:
        _ARMS["control"] = an_arm("t331-the-writes-plain", False)
    return _ARMS["control"]


def the_injected_arm():
    if "injected" not in _ARMS:
        _ARMS["injected"] = an_arm("t331-the-writes-stuck", True)
    return _ARMS["injected"]


class TheWritesAreInTheKeyTest(unittest.TestCase):
    """一、二：控制臂上这两件事都成立。"""

    def test_the_accounting_line_moves_the_next_state(self):
        arm = the_control_arm()
        problems = account_problems(arm["save1"], arm["save2"], "the second save (nothing else moved)")
        problems += account_problems(arm["read1"], arm["edit1"], "the first edit")
        problems += account_problems(arm["edit1"], arm["save1"], "the first save")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(arm["read1"].get("account_lines"), arm["select"].get("account_lines"),
                         "a reading command moved account_lines: it writes no line at all")
        self.assertEqual(arm["read2"].get("account_lines"), arm["save2"].get("account_lines"),
                         "the read after the save did not stop on the value the save's answer carried")
        print("[T331] A: account_lines read %r / select %r / read %r / edit %r / save %r / save again %r"
              % (arm["read0"].get("account_lines"), arm["select"].get("account_lines"), arm["read1"].get("account_lines"),
                 arm["edit1"].get("account_lines"), arm["save1"].get("account_lines"), arm["save2"].get("account_lines")))

    def test_the_save_point_moves_the_next_state(self):
        arm = the_control_arm()
        problems = save_point_problems(arm["edit1"], arm["save1"], "the first save")
        problems += save_point_problems(arm["edit2"], arm["save3"], "the third save (nothing else moved)")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(arm["read2"].get("dirty"), False, "the read after a save says the session is unsaved")
        self.assertEqual(arm["read3"].get("dirty"), False, "the read after the second edit and save says unsaved")
        paths = [arm[key].get("project_path") for key in ("save1", "save2", "save3")]
        self.assertEqual(len(set(paths)), 1, "the saves did not all land on the same path (%r), so the later ones"
                                             " moved the path cell too and it is not the save point on its own that"
                                             " this arm judges" % (paths,))
        print("[T331] B: dirty edit %r -> save %r -> read %r / edit %r -> save %r -> read %r (%s)"
              % (arm["edit1"].get("dirty"), arm["save1"].get("dirty"), arm["read2"].get("dirty"),
                 arm["edit2"].get("dirty"), arm["save3"].get("dirty"), arm["read3"].get("dirty"), PROJECT))


class TheStuckVersionIsRedTest(unittest.TestCase):
    """三、四：注入之后同一条判据必红，而其余每一格逐字相同。"""

    def test_the_injection_leaves_the_two_writes_out_of_the_version(self):
        control = the_control_arm()
        injected = the_injected_arm()
        self.assertEqual(account_problems(control["save1"], control["save2"], "the control arm"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        self.assertEqual(save_point_problems(control["edit2"], control["save3"], "the control arm"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        account_red = account_problems(injected["save1"], injected["save2"], "the injected run")
        save_red = save_point_problems(injected["edit2"], injected["save3"], "the injected run")
        self.assertTrue(account_red, "an accounting line that does not move the version is still judged as one more"
                                     " accounting line")
        self.assertTrue(save_red, "a save point that does not move the version is still judged as a saved session")
        self.assertIn("account_lines", " ".join(account_red))
        self.assertIn("dirty", " ".join(save_red))
        print("[T331] C: injected account_lines %r -> %r -> %s"
              % (injected["save1"].get("account_lines"), injected["save2"].get("account_lines"), account_red[0][:200]))
        print("[T331] D: injected dirty edit %r -> save %r -> %s"
              % (injected["edit2"].get("dirty"), injected["save3"].get("dirty"), save_red[0][:200]))

    def test_the_injection_changes_nothing_but_those_two_cells(self):
        control = the_control_arm()
        injected = the_injected_arm()
        problems = []
        for key in STEPS:
            problems += the_same_cells_problems(control[key], injected[key], key)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T331] E: %d point(s) identical in both arms once %s are left out"
              % (len(STEPS), " and ".join(FROZEN)))

    def test_the_product_says_the_injection_is_on(self):
        injected = the_injected_arm()
        control = the_control_arm()
        text = "\n".join(injected["lines"])
        self.assertIn(INJECTION, text, "the injected arm's own report names %s nowhere: %r"
                      % (INJECTION, fold(text[-800:])))
        self.assertIn("[WARN]", text)
        self.assertIn("TEST INJECTION", text)
        self.assertNotIn(INJECTION, "\n".join(control["lines"]),
                         "the control arm names the injection too, so the two arms are not one difference")
        print("[T331] F: %s" % [line for line in injected["lines"] if "TEST INJECTION" in line][0][:260])


if __name__ == "__main__":
    unittest.main(verbosity=2)
