#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10: 检查点是编辑史的唯一写者。

What this judges
----------------
一条不变量，两个臂，都是产品自报的读数：

一、一段脚本（一层最外层作用域）不管写几次只有一个检查点。脚本里那几条写都是内层调用（深度 2 起），它们收尾
   时一格都不压；推的是这一段自己的收尾。脚本里"值已经动过、游标站着那一格还没动"是看得见的：编辑数据的身份
   与史游标那一格的身份在那一刻不同，收尾之后又相同 —— 写编辑数据的算子一个格子都不写史。
二、身份没动时不推。一条脚本把一份值写出去再写回进来时那一份（净变化为零），深度与游标一格不动；把推检查点
   那条算子按名喊一次，它自己的答案说 checkpoint=false。

反证只改判据这一侧的读数：把"写之后脚本里读到的深度"改成涨了的、把收尾之后的深度改成涨两格的、把净变化为零
那一条改成涨了一格 —— 判定都必须红并点名。

判不了什么
----------
- 不判"一段脚本里再开一段脚本"那种嵌套：第二层脚本作用域只有窗口的控制台算子开得起来，无窗口宿主上没有它。
  本模块判的是同一条脚本里那几层调用的收尾，而它们收尾时都不是最外层。
- 不判历史上的上限淘汰（要一千步以上）。
- 撤销之后三份值一起回来那一条不在本模块：test_428 那条判据本来就是"撤销之后姿态、画面与字节与写之前相同"，
  它在这一票里长出了第三份（史）那几格。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                           # noqa: E402
from control_port_support import run_code                 # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t431-the-checkpoint-writes-the-history")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = 1
FRAME = 3
OPEN = (
    "import mmdm\n"
    "mmdm.invoke_operator('new_project')\n"
    "mmdm.invoke_operator('add_model', path=%r)\n"
    "mmdm.invoke_operator('select_row', row='model:0')\n"
    "mmdm.invoke_operator('open_motion', path=%r)\n"
    "mmdm.invoke_operator('select_bone', index=%d)\n"
    "mmdm.invoke_operator('set_frame', frame=%d)\n" % (MODEL, MOTION, BONE, FRAME)
)
MARK = "T431 "
WRITES = 3
#: 这一段脚本写三次，每一次之后在脚本里读一次深度与那一对身份。
WRITES_SCRIPT = '''
import json
import mmdm

seen = []
for value in (2.25, 2.5, 2.75):
    mmdm.invoke_operator('edit_pose', component='py', value=value)
    cells = mmdm.invoke_operator('state')['data']
    seen.append({"depth": int(cells["undo_depth"]), "cursor": int(cells["undo_cursor"]),
                 "edit": cells["edit_identity"], "cell": cells["history_cell_identity"]})
#   这一层还没收尾，就没有可退的一格：撤销按名拒绝，而不是自己先把这一笔压成一格再退。
refused = ""
try:
    mmdm.invoke_operator('undo')
except BaseException as exc:
    refused = str(exc)
print(%r + json.dumps({"seen": seen, "refused": refused}))
'''
#: 净变化为零的一段：写出去再写回进来时那一份。
NET_ZERO_SCRIPT = '''
import json
import mmdm

for value in (2.5, 2.25):
    mmdm.invoke_operator('edit_pose', component='py', value=value)
print(%r + json.dumps({"state": mmdm.invoke_operator('state')['data'],
                       "checkpoint": mmdm.invoke_operator('push_checkpoint').get('data')}))
'''


#: 一层收尾之后，游标走一格回来、再走一格回去，第三次按名拒绝：三件事都是产品自报的那几格。
UNDO_REDO_SCRIPT = '''
import json
import mmdm


def read():
    cells = mmdm.invoke_operator("state")["data"]
    return {"depth": int(cells["undo_depth"]), "cursor": int(cells["undo_cursor"]),
            "edit": cells["edit_identity"], "cell": cells["history_cell_identity"],
            "frame": cells["frame"]}

before = read()
mmdm.invoke_operator("undo")
undone = read()
mmdm.invoke_operator("redo")
redone = read()
refused = ""
try:
    mmdm.invoke_operator("redo")
except BaseException as exc:
    refused = str(exc)
print(%r + json.dumps({"before": before, "undone": undone, "redone": redone, "refused": refused}))
'''


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer.get("result")


def state(port):
    return ran(run(port, "result = mmdm.invoke_operator('state')['data']"), "state")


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
    """一段脚本写三次：进来时那一格、脚本里读到的三次、收尾之后那一格。"""
    if "scoped" in _ARMS:
        return _ARMS["scoped"]
    port = opened("t431-one-script-one-checkpoint")
    try:
        arm = {"before": state(port)}
        arm["witness"] = printed(run(port, WRITES_SCRIPT % MARK))
        arm["after"] = state(port)
    finally:
        port.close()
    _ARMS["scoped"] = arm
    return arm


def the_net_zero_arm():
    """一段脚本净变化为零：它开头的值与它结尾的值是同一份。"""
    if "zero" in _ARMS:
        return _ARMS["zero"]
    port = opened("t431-a-value-that-did-not-move")
    try:
        #   先把这一份值写成它自己的一格：净变化为零说的是"这一段的开头与结尾是同一份值"，不是"从没有键到有键"。
        ran(run(port, "mmdm.invoke_operator('edit_pose', component='py', value=2.25)"), "edit_pose")
        arm = {"before": state(port)}
        arm["witness"] = printed(run(port, NET_ZERO_SCRIPT % MARK))
        arm["after"] = state(port)
    finally:
        port.close()
    _ARMS["zero"] = arm
    return arm


def the_undo_redo_arm():
    """一层收尾之后：撤销走一格、重做走回来、再重做按名拒绝。"""
    if "redo" in _ARMS:
        return _ARMS["redo"]
    port = opened("t431-undo-and-redo")
    try:
        ran(run(port, "mmdm.invoke_operator('edit_pose', component='py', value=2.25)\n"
                      "mmdm.invoke_operator('edit_pose', component='py', value=2.5)"), "two writes in one scope")
        arm = {"before": state(port)}
        arm["witness"] = printed(run(port, UNDO_REDO_SCRIPT % MARK))
        arm["after"] = state(port)
    finally:
        port.close()
    _ARMS["redo"] = arm
    return arm


def redo_problems(arm):
    """撤销与重做只移动游标：深度一格不动，值跟着游标走，帧不动，顶上那一格按名拒绝。"""
    problems = []
    witness = arm["witness"]
    before, undone, redone = witness.get("before") or {}, witness.get("undone") or {}, witness.get("redone") or {}
    for label, one in (("before", before), ("undone", undone), ("redone", redone)):
        if not isinstance(one.get("depth"), int) or not isinstance(one.get("cursor"), int):
            problems.append("the %s reading of the history answered no depth/cursor: %r" % (label, one))
    if problems:
        return problems
    if int(arm["after"]["undo_depth"]) != int(arm["before"]["undo_depth"]):
        problems.append("the scope that closed moved the depth from %r to %r: push_checkpoint is the history's only"
                        " writer" % (arm["before"]["undo_depth"], arm["after"]["undo_depth"]))
    if int(undone["cursor"]) != int(before["cursor"]) - 1:
        problems.append("an undo moved the cursor from %r to %r where one step back is one cell"
                        % (before["cursor"], undone["cursor"]))
    if undone["edit"] == before["edit"]:
        problems.append("an undo left the edit data at the value it started from (%r)" % (str(before["edit"])[:16],))
    if undone["cell"] != undone["edit"]:
        problems.append("after an undo the value is %r and the cell the cursor names is %r: they are one value"
                        % (str(undone["edit"])[:16], str(undone["cell"])[:16]))
    if int(redone["cursor"]) != int(before["cursor"]):
        problems.append("a redo moved the cursor to %r where the cell the undo left stood at %r"
                        % (redone["cursor"], before["cursor"]))
    if redone["edit"] != before["edit"]:
        problems.append("a redo answered %r where the undo took away %r"
                        % (str(redone["edit"])[:16], str(before["edit"])[:16]))
    if redone["frame"] != before["frame"]:
        problems.append("an undo and a redo moved the frame from %r to %r: a way of reading the value is not a step"
                        % (before["frame"], redone["frame"]))
    if "nothing to redo" not in (witness.get("refused") or ""):
        problems.append("a redo at the top of the history was not refused by name (%r)"
                        % ((witness.get("refused") or "")[:200],))
    return problems


def scope_problems(arm):
    """一：写三次只推一次，而每一次写之后脚本里读到的都是进来那一格。"""
    problems = []
    before, after, witness = arm["before"], arm["after"], arm["witness"]
    entered = int(before["undo_depth"])
    if int(after["undo_depth"]) != entered + 1:
        problems.append("three writes in one script moved the depth from %d to %d where one scope is one"
                        " checkpoint (%d expected)" % (entered, int(after["undo_depth"]), entered + 1))
    seen = witness.get("seen") or []
    if len(seen) != WRITES:
        problems.append("the script reported %d read(s) where it wrote %d times: this arm judges nothing"
                        % (len(seen), WRITES))
    for index, step in enumerate(seen):
        if int(step["depth"]) != entered:
            problems.append("after write %d the depth reads %r where the write pushed no checkpoint by itself"
                            " (%d is the depth this scope entered with)" % (index + 1, step["depth"], entered))
        if step["edit"] == step["cell"]:
            problems.append("after write %d the value is already the cell the cursor names (%r): this arm has no"
                            " premise to judge the checkpoint on" % (index + 1, str(step["edit"])[:16]))
    if after["edit_identity"] != after["history_cell_identity"]:
        problems.append("after the scope closed the value is %r and the cell its cursor names is %r: the checkpoint"
                        " did not make the cell"
                        % (str(after["edit_identity"])[:16], str(after["history_cell_identity"])[:16]))
    refused = witness.get("refused") or ""
    if "no step to undo yet" not in refused:
        problems.append("an undo inside the scope that wrote was not refused by name (%r): one step is one scope, and"
                        " this scope has not closed" % (refused[:200],))
    return problems


def unchanged_problems(arm):
    """二：净变化为零的一段不是一步，按名喊一次检查点也说它没压。"""
    problems = []
    before, after = arm["before"], arm["after"]
    if int(after["undo_depth"]) != int(before["undo_depth"]):
        problems.append("a scope whose value came back to the one it started from moved the depth from %r to %r: a"
                        " step that lands the value the cursor already names is not a step"
                        % (before["undo_depth"], after["undo_depth"]))
    if int(after["undo_cursor"]) != int(before["undo_cursor"]):
        problems.append("that scope moved the cursor from %r to %r" % (before["undo_cursor"], after["undo_cursor"]))
    checkpoint = (arm["witness"].get("checkpoint") or {})
    if checkpoint.get("checkpoint") is not False:
        problems.append("push_checkpoint answered checkpoint=%r where the value had not moved"
                        % (checkpoint.get("checkpoint"),))
    if "undo_depth" in checkpoint and int(checkpoint["undo_depth"]) != int(before["undo_depth"]):
        problems.append("push_checkpoint answered depth=%r where the history stands at %r"
                        % (checkpoint.get("undo_depth"), before["undo_depth"]))
    return problems


class TheCheckpointWritesTheHistoryTest(unittest.TestCase):

    def test_the_checkpoint_is_the_only_writer_of_a_cell(self):
        scoped = the_scoped_arm()
        problems = scope_problems(scoped)
        print("[T431] A: entered depth %r -> %r; the script read %r after each of its %d writes"
              % (scoped["before"]["undo_depth"], scoped["after"]["undo_depth"],
                 [step["depth"] for step in scoped["witness"].get("seen") or []], WRITES))
        self.assertEqual(problems, [], "\n".join(problems))

        unchanged = the_net_zero_arm()
        problems = unchanged_problems(unchanged)
        print("[T431] B: depth %r -> %r over a scope whose value did not move; push_checkpoint answered %r"
              % (unchanged["before"]["undo_depth"], unchanged["after"]["undo_depth"],
                 unchanged["witness"].get("checkpoint")))
        self.assertEqual(problems, [], "\n".join(problems))

        #   反证一：写编辑数据的那一条算子自己推了检查点（脚本里第二次写之后那一格涨了）-> 红。
        doctored = dict(scoped)
        doctored["witness"] = {"seen": [dict(step) for step in scoped["witness"]["seen"]]}
        doctored["witness"]["seen"][1]["depth"] = int(scoped["before"]["undo_depth"]) + 1
        red = scope_problems(doctored)
        self.assertTrue(red, "a write that pushed a checkpoint inside the script is still judged as pushing none")
        self.assertIn("after write 2", " | ".join(red))
        print("[T431] C: %s" % red[0][:240])

        #   反证二：一层作用域推了两格 -> 红。
        twice = dict(scoped)
        twice["after"] = dict(scoped["after"])
        twice["after"]["undo_depth"] = int(scoped["before"]["undo_depth"]) + 2
        red = scope_problems(twice)
        self.assertTrue(red, "a scope that pushed two checkpoints is still judged as pushing one")
        self.assertIn("one checkpoint", " | ".join(red))
        print("[T431] D: %s" % red[0][:240])

        redo = the_undo_redo_arm()
        problems = redo_problems(redo)
        print("[T431] F: undo/redo over depths %r/%r/%r" % (redo["witness"]["before"]["depth"],
                                                            redo["witness"]["undone"]["depth"],
                                                            redo["witness"]["redone"]["depth"]))
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = dict(redo)
        doctored["witness"] = dict(redo["witness"])
        doctored["witness"]["redone"] = dict(redo["witness"]["redone"])
        doctored["witness"]["redone"]["cursor"] = int(redo["witness"]["before"]["cursor"]) + 1
        red = redo_problems(doctored)
        self.assertTrue(red, "a redo that walked one cell too far was accepted")
        self.assertIn("cursor", " ".join(red))

        #   反证三：值没动也推了一格 -> 红。
        doctored = dict(unchanged)
        doctored["after"] = dict(unchanged["after"])
        doctored["after"]["undo_depth"] = int(unchanged["before"]["undo_depth"]) + 1
        red = unchanged_problems(doctored)
        self.assertTrue(red, "a scope that pushed a cell for an unmoved value is still judged as pushing none")
        self.assertIn("depth", " | ".join(red))
        print("[T431] E: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
