#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import tmp_root                                           # noqa: E402
from control_port_support import run_code                 # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t431-the-checkpoint-writes-the-history")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = 1
FRAME = 3
OPEN = (operator_call_support.prelude() +
    "call('new_project')\n"
    "call('add_model', path=%r)\n"
    "call('select_row', row='model:0')\n"
    "call('open_motion', path=%r)\n"
    "call('_select_bone', index=%d)\n"
    "call('set_frame', frame=%d)\n" % (MODEL, MOTION, BONE, FRAME)
)
MARK = "T431 "
WRITES = 3
READING = (
    "def reading():\n"
    "    history = call('history')['data']\n"
    "    state = call('state')['data']\n"
    "    return {'depth': int(history['depth']), 'cursor': int(history['cursor']),\n"
    "            'edit': call('digest', scope='edit_data')['data'], 'frame': state['frame']}\n"
)
READING_STATEMENT = (
    "history = call('history')['data']\n"
    "state = call('state')['data']\n"
    "result = {'depth': int(history['depth']), 'cursor': int(history['cursor']),\n"
    "          'edit': call('digest', scope='edit_data')['data'], 'frame': state['frame']}\n"
)
WRITES_SCRIPT = operator_call_support.prelude() + READING + '''
import json

import mmdm

seen = []
for value in (2.25, 2.5, 2.75):
    #   举候选不写编辑数据：落键的那一次 keypose 才是这一笔。
    call('_edit_pose', component='py', value=value)
    call('keypose', bone=None, frame=-1)
    seen.append(reading())
#   这一层还没收尾，就没有可退的一格：撤销按名拒绝，而不是自己先把这一笔压成一格再退。
refused = ""
try:
    mmdm.ops.undo()
except BaseException as exc:
    refused = str(exc)
print(%r + json.dumps({"seen": seen, "refused": refused}))
'''
#: 净变化为零：写出去再写回进来时那一份。
NET_ZERO_SCRIPT = operator_call_support.prelude() + '''
for value in (2.5, 2.25):
    call('_edit_pose', component='py', value=value)
    call('keypose', bone=None, frame=-1)
call('push_checkpoint')
'''


UNDO_REDO_SCRIPT = operator_call_support.prelude() + READING + '''
import json

import mmdm


before = reading()
call("undo")
undone = reading()
call("redo")
redone = reading()
refused = ""
try:
    mmdm.ops.redo()
except BaseException as exc:
    refused = str(exc)
print(%r + json.dumps({"before": before, "undone": undone, "redone": redone, "refused": refused}))
'''


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, operator_call_support.prelude() + code)


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer.get("result")


def reading(port):
    return ran(run(port, READING_STATEMENT), "reading")


def printed(answer, mark=MARK):
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(mark):
            return json.loads(line[len(mark):])
    raise AssertionError("the script printed no %s line: %s" % (mark, fold(json.dumps(answer))))


def opened(label):
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all")
    answer = run_code(port.port, OPEN)
    if answer.get("status") != "ok":
        port.close()
        raise AssertionError("the door did not open: " + fold(json.dumps(answer)))
    return port


_ARMS = {}


def the_scoped_arm():
    if "scoped" in _ARMS:
        return _ARMS["scoped"]
    port = opened("t431-one-script-one-checkpoint")
    try:
        arm = {"before": reading(port)}
        arm["witness"] = printed(run(port, WRITES_SCRIPT % MARK))
        arm["after"] = reading(port)
        arm["undone"] = ran(run(port, "call('undo')\n" + READING_STATEMENT), "undo the closed scope")
    finally:
        port.close()
    _ARMS["scoped"] = arm
    return arm


def the_net_zero_arm():
    if "zero" in _ARMS:
        return _ARMS["zero"]
    port = opened("t431-a-value-that-did-not-move")
    try:
        # 净变化为零指开头与结尾是同一份值，不是从没有键到有键。
        #   先写一遍这两笔：脚本要回到的值，是"同一个键被替换过两次"之后的那一份。
        ran(run(port, "call('_edit_pose', component='py', value=2.5)\n"
                      "call('keypose', bone=None, frame=-1)\n"
                      "call('_edit_pose', component='py', value=2.25)\n"
                      "call('keypose', bone=None, frame=-1)"), "the value the net-zero scope returns to")
        arm = {"before": reading(port)}
        ran(run(port, NET_ZERO_SCRIPT), "a scope whose value did not move")
        arm["after"] = reading(port)
    finally:
        port.close()
    _ARMS["zero"] = arm
    return arm


def the_undo_redo_arm():
    if "redo" in _ARMS:
        return _ARMS["redo"]
    port = opened("t431-undo-and-redo")
    try:
        ran(run(port, "call('_edit_pose', component='py', value=2.25)\n"
                      "call('keypose', bone=None, frame=-1)\n"
                      "call('_edit_pose', component='py', value=2.5)\n"
                      "call('keypose', bone=None, frame=-1)"), "two writes in one scope")
        arm = {"before": reading(port)}
        arm["witness"] = printed(run(port, UNDO_REDO_SCRIPT % MARK))
        arm["after"] = reading(port)
    finally:
        port.close()
    _ARMS["redo"] = arm
    return arm


def redo_problems(arm):
    """撤销与重做只移动游标：深度一格不动，值跟着游标走，帧不动。"""
    problems = []
    witness = arm["witness"]
    before, undone, redone = witness.get("before") or {}, witness.get("undone") or {}, witness.get("redone") or {}
    for label, one in (("before", before), ("undone", undone), ("redone", redone)):
        if not isinstance(one.get("depth"), int) or not isinstance(one.get("cursor"), int):
            problems.append("the %s reading of the history answered no depth/cursor: %r" % (label, one))
    if problems:
        return problems
    if int(arm["after"]["depth"]) != int(arm["before"]["depth"]):
        problems.append("the scope that closed moved the depth from %r to %r: push_checkpoint is the history's only"
                        " writer" % (arm["before"]["depth"], arm["after"]["depth"]))
    if int(undone["cursor"]) != int(before["cursor"]) - 1:
        problems.append("an undo moved the cursor from %r to %r where one step back is one cell"
                        % (before["cursor"], undone["cursor"]))
    if undone["edit"] == before["edit"]:
        problems.append("an undo left the edit data at the value it started from (%r)" % (str(before["edit"])[:16],))
    if int(redone["cursor"]) != int(before["cursor"]):
        problems.append("a redo moved the cursor to %r where the cell the undo left stood at %r"
                        % (redone["cursor"], before["cursor"]))
    if redone["edit"] != before["edit"]:
        problems.append("a redo answered %r where the undo took away %r"
                        % (str(redone["edit"])[:16], str(before["edit"])[:16]))
    if redone["frame"] != before["frame"]:
        problems.append("an undo and a redo moved the frame from %r to %r: a way of reading the value is not a step"
                        % (before["frame"], redone["frame"]))
    return problems


def scope_problems(arm):
    problems = []
    before, after, witness = arm["before"], arm["after"], arm["witness"]
    entered = int(before["depth"])
    if int(after["depth"]) != entered + 1:
        problems.append("three writes in one script moved the depth from %d to %d where one scope is one"
                        " checkpoint (%d expected)" % (entered, int(after["depth"]), entered + 1))
    seen = witness.get("seen") or []
    if len(seen) != WRITES:
        problems.append("the script reported %d read(s) where it wrote %d times: this arm judges nothing"
                        % (len(seen), WRITES))
    for index, step in enumerate(seen):
        if int(step["depth"]) != entered:
            problems.append("after write %d the depth reads %r where the write pushed no checkpoint by itself"
                            " (%d is the depth this scope entered with)" % (index + 1, step["depth"], entered))
        if step["edit"] == before["edit"]:
            problems.append("after write %d the value is still %r where the scope started: this arm has no"
                            " premise to judge the checkpoint on" % (index + 1, str(step["edit"])[:16]))
    undone = arm.get("undone") or {}
    if int(undone.get("depth", -1)) != entered + 1:
        problems.append("undoing the closed scope moved the depth to %r where the scope left %d"
                        % (undone.get("depth"), entered + 1))
    if int(undone.get("cursor", -1)) != int(before["cursor"]):
        problems.append("undoing the closed scope left the cursor at %r where the scope started at %r"
                        % (undone.get("cursor"), before["cursor"]))
    if undone.get("edit") != before["edit"]:
        problems.append("undoing the closed scope answered edit %r where the scope started at %r"
                        % (str(undone.get("edit"))[:16], str(before["edit"])[:16]))
    return problems


def unchanged_problems(arm):
    problems = []
    before, after = arm["before"], arm["after"]
    if int(after["depth"]) != int(before["depth"]):
        problems.append("a scope whose value came back to the one it started from moved the depth from %r to %r: a"
                        " step that lands the value the cursor already names is not a step"
                        % (before["depth"], after["depth"]))
    if int(after["cursor"]) != int(before["cursor"]):
        problems.append("that scope moved the cursor from %r to %r" % (before["cursor"], after["cursor"]))
    if after["edit"] != before["edit"]:
        problems.append("that scope ended at %r where it started at %r"
                        % (str(after["edit"])[:16], str(before["edit"])[:16]))
    return problems


class TheCheckpointWritesTheHistoryTest(unittest.TestCase):

    def test_the_checkpoint_is_the_only_writer_of_a_cell(self):
        scoped = the_scoped_arm()
        problems = scope_problems(scoped)
        print("[T431] A: entered depth %r -> %r; the script read %r after each of its %d writes"
              % (scoped["before"]["depth"], scoped["after"]["depth"],
                 [step["depth"] for step in scoped["witness"].get("seen") or []], WRITES))
        self.assertEqual(problems, [], "\n".join(problems))

        unchanged = the_net_zero_arm()
        problems = unchanged_problems(unchanged)
        print("[T431] B: depth %r -> %r over a scope whose value did not move"
              % (unchanged["before"]["depth"], unchanged["after"]["depth"]))
        self.assertEqual(problems, [], "\n".join(problems))

        redo = the_undo_redo_arm()
        problems = redo_problems(redo)
        print("[T431] F: undo/redo over depths %r/%r/%r" % (redo["witness"]["before"]["depth"],
                                                            redo["witness"]["undone"]["depth"],
                                                            redo["witness"]["redone"]["depth"]))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
