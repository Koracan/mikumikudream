#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17：写点进了键 —— 改了会话，下一次状态就是新值。

会话状态那一份快照按版本命中。这一条判的是"哪些写点在版本里"：改会话的那几条命令，以及存盘点。
改过之后那一份状态比手里那一份新，由改动计数那一格说；两次读之间什么都不动，那一格就不动。
反证在判据这一侧：把一份好读数里那一格写坏（一条读说它动了会话 / 存盘之后那一格写成脏的），同一条判据必红并点名
判什么 / 期望什么 / 实际拿到什么。

一、写点在键里：选中、写一笔编辑、存盘各让它自己那一份答案里的改动计数比上一份多 1；两次读之间什么都不动，
   改动计数不动，读之后的那一份停在它前面那条命令交出来的值上。
二、保存点进键：写下一笔编辑之后脏位是 1，存盘之后是 0；再写一笔、再存到同一个路径（路径那一格不动），
   脏位还是 0。第二次存盘这一枪是这一条的要点：除存盘点之外没有任何一格移动。
三、反证（改答案里的值）：把一次读的那一格改动计数写大 1，第一条必红；把第一个存盘交出来的那一格写成"还脏"，
   第二条必红。

判不了什么

- 只判命令路径上的这几个写点：窗口里"面板各要一次"有没有消失要 GUI 侧计数，这一条判不了。
- 不判别的写点（帧、撤销、预览档）进没进键：那是每一条命令自己的答案与它后面的读数判的。
- 不判墙钟。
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
from control_port_support import Port, run_code            # noqa: E402
from door_support import door_script                      # noqa: E402

TMP = tmp_root.tmp_dir("t331-the-writes-are-in-the-key")
PROJECT = os.path.join(TMP, "session.mmdmproject")
BONE = 1
EDITS = (("py", 1.25), ("py", 1.5))
STEPS = ("read0", "select", "read1", "edit1", "save1", "save2", "read2", "edit2", "save3", "read3")



#  "这一份快照是第几份"住在那条诊断读数里（它说的是派生存储算了几次，不是会话的那一格）：这一条把它并进
#  它读的那一份状态，格名与判法都不变。
STATE_READ = ("\nresult = mmdm.invoke_operator('state')['data']\n"
              "result['changes'] = mmdm.invoke_operator('derived_store')['data']['states_computed']\n")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def state_of(answer, label):
    state = answer.get("result")
    if not isinstance(state, dict):
        raise AssertionError("%s: the answer carries no session state at all (%r)" % (label, state))
    return state


def changes_problems(before, written, label, a_checkpoint_in_between=0):
    """一：这一条命令改的那一格进了它自己的答案（改动计数长一格；上一条命令写编辑数据时它收尾还压一格）。"""
    problems = []
    was = before.get("changes")
    now = written.get("changes")
    for cell in (was, now):
        if isinstance(cell, bool) or not isinstance(cell, int):
            return ["%s: changes is not a whole number (%r -> %r): the change counter is what this criterion is"
                    " about" % (label, was, now)]
    wanted = was + 1 + a_checkpoint_in_between
    if now != wanted:
        problems.append("%s: one command that moved the session moved changes %r -> %r; the state it hands to its"
                        " own answer is the one made after it, one per snapshot (expected %r, got %r)"
                        % (label, was, now, wanted, now))
    return problems


def a_read_moves_nothing_problems(before, read, label):
    """一次读不推进改动计数：它之前与之后那一格是同一个数。"""
    problems = []
    for cell in (before.get("changes"), read.get("changes")):
        if isinstance(cell, bool) or not isinstance(cell, int):
            return ["%s: changes is not a whole number (%r -> %r): the change counter is what this criterion is"
                    " about" % (label, before.get("changes"), read.get("changes"))]
    if read["changes"] != before["changes"]:
        problems.append("%s: a read moved changes %r -> %r; a read changes nothing in the session, so the state it"
                        " hands back is the one the command before it made"
                        % (label, before["changes"], read["changes"]))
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


def an_arm(label):
    """一份工程、一串命令：每一格读数都是这条会话自己报的。"""
    port = Port(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(port.lines)))

    def run(code, what):
        answer = run_code(port.port, "import mmdm\n" + code + STATE_READ)
        if answer.get("status") != "ok":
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
        _ARMS["control"] = an_arm("t331-the-writes-plain")
    return _ARMS["control"]


class TheWritesAreInTheKeyTest(unittest.TestCase):
    """一、二：控制臂上这两件事都成立。"""

    def test_a_write_moves_the_next_state(self):
        arm = the_control_arm()
        problems = changes_problems(arm["read0"], arm["select"], "the select")
        problems += changes_problems(arm["read1"], arm["edit1"], "the first edit")
        #   上一条命令写了编辑数据：它那一层作用域收尾时推的那一次检查点也换一份快照，于是这里长两格。
        problems += changes_problems(arm["edit1"], arm["save1"], "the first save", a_checkpoint_in_between=1)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = a_read_moves_nothing_problems(arm["select"], arm["read1"], "the read after the select")
        problems += a_read_moves_nothing_problems(arm["save2"], arm["read2"], "the read after the second save")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T331] A: changes read %r / select %r / read %r / edit %r / save %r / save again %r"
              % (arm["read0"].get("changes"), arm["select"].get("changes"), arm["read1"].get("changes"),
                 arm["edit1"].get("changes"), arm["save1"].get("changes"), arm["save2"].get("changes")))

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


class TheDoctoredStateGoesRedTest(unittest.TestCase):
    """三：反证（改答案里的值）—— 一条读说它动了会话、存盘点没进版本，同一条判据必红。"""

    def test_a_reading_that_moved_the_change_counter_is_red(self):
        arm = the_control_arm()
        self.assertEqual(a_read_moves_nothing_problems(arm["select"], arm["read1"], "the read after the select"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        doctored = dict(arm["read1"])
        doctored["changes"] = arm["read1"]["changes"] + 1
        red = a_read_moves_nothing_problems(arm["select"], doctored, "a doctored reading")
        self.assertTrue(red, "a read whose answer reports one more change than there was is still judged as the"
                             " new state")
        self.assertIn("changes", " ".join(red))
        print("[T331] C: %s" % red[0][:200])

    def test_a_save_that_left_the_state_dirty_is_red(self):
        arm = the_control_arm()
        self.assertEqual(save_point_problems(arm["edit1"], arm["save1"], "the first save"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        doctored = dict(arm["save1"])
        doctored["dirty"] = True
        red = save_point_problems(arm["edit1"], doctored, "a doctored reading")
        self.assertTrue(red, "a save whose answer still says the session is unsaved is still judged as the new"
                             " state")
        self.assertIn("dirty", " ".join(red))
        print("[T331] D: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)


