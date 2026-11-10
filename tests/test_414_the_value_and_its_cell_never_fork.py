#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02: 值变了就必须有格子——edit_ 永远等于 entries_[cursor_]。

What this judges
----------------
一条不变量，两格读数：会话手上的编辑数据那一份身份（state 的 edit_identity）与撤销史游标所站那一格值的
身份（state 的 history_cell_identity），逐字相同。判据在同一次跑的每一条会改值的路上都比一次：
  一 开场：装载一份模型与一份动作之后；
  二 写吧台：一次 edit_pose 之后；
  三 装载：open_motion 与 open_camera 之后；
  四 撤销与重做；
  五 换 profile：它替换文档里重力那一格；
  六 另一份文档：open_project 之后（历史从头开始，而值回到存盘那一份）；
  七 按需取派生图：文档里没有图的一份模型被读一次 ik_graph——取派生不产生分叉，值一个字节都不动。

除"两个身份逐字相同"之外还判两件事：值真的动过的那几步，格子跟着动（值变了就必须有格子）；一撤销，两个
身份一起回到上一步那一份（格子变了值就必须跟着变）。反证只改判据这一侧的读数：把某一步的格子身份换成邻格
的、把某一步那个值换成别处的、把"取派生"那一步的值换成它前一步的另一份，判定都必须红并点名那一步。

判不了什么
----------
- 不判一次写进几格、也不判第 0 格是谁（那是 test_413 的读数）。
- 不判派生出来的图长什么样（那是图自己的判据）：这里只判取派生图不动值。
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

import ground_truth                                        # noqa: E402
from control_port_support import run_code                  # noqa: E402
from door_support import door_script                       # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MOTION = os.path.join(ROOT, "assets", "fixtures", "append-keys.vmd")
CAMERA = os.path.join(ROOT, "assets", "fixtures", "camera-only.vmd")
HEX64 = 64
#   这几步之后值必须动过；派生的那一步之后值必须一个字节都没动。
MOVES = ("the write bar", "a motion load", "a camera load", "an undo", "a redo", "a profile switch", "an undo")
HOLDS = ("the derived graph",)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer["result"]


def state(port):
    return ran(run(port, "result = mmdm.invoke_operator('state')['data']"), "state")


def gravity_profile(port):
    """A copy of the repository's stable profile with its own name and gravity, in this run's directory."""
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["name"] = "t414-gravity-50"
    document["gravity"] = [0.0, -50.0, 0.0]
    path = os.path.join(port.data, "t414-gravity.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


def an_arm():
    port = PortOnAHostWithNoWindow(label="t414-the-value-and-its-cell")
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all")
    try:
        steps = []

        def note(label, path):
            cells = state(port)
            step = {"step": label, "path": path, "edit": cells.get("edit_identity"),
                    "cell": cells.get("history_cell_identity"),
                    "depth": cells.get("undo_depth"), "cursor": cells.get("undo_cursor")}
            steps.append(step)
            return step

        profile = gravity_profile(port)
        ran(run(port, "mmdm.invoke_operator('open_session', profile=%r)['data']" % profile), "open_session")
        for code in ("mmdm.invoke_operator('add_model', path=%r)['data']" % ground_truth.require_miku(),
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % ground_truth.require_lamb()):
            ran(run(port, code), code)
        note("the door", "loaded")
        for code in ("mmdm.invoke_operator('select_bone', index=1)['data']",
                     "mmdm.invoke_operator('set_frame', frame=9)['data']",
                     "mmdm.invoke_operator('edit_pose', component='py', value=2.25)['data']"):
            ran(run(port, code), code)
        note("an edit_pose", "the write bar")
        ran(run(port, "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION), "open_motion")
        note("open_motion", "a motion load")
        ran(run(port, "mmdm.invoke_operator('open_camera', path=%r)['data']" % CAMERA), "open_camera")
        note("open_camera", "a camera load")
        ran(run(port, "mmdm.invoke_operator('undo')['data']"), "undo")
        note("an undo", "an undo")
        ran(run(port, "mmdm.invoke_operator('redo')['data']"), "redo")
        note("a redo", "a redo")
        ran(run(port, "mmdm.invoke_operator('switch_physics', on='on')['data']"), "switch_physics")
        note("a profile switch", "a profile switch")
        ran(run(port, "mmdm.invoke_operator('undo')['data']"), "undo")
        note("an undo of the profile switch", "an undo")
        note("the document's graph read on demand", "the derived graph")
        ran(run(port, "mmdm.invoke_operator('ik_graph')['data']"), "ik_graph")
        note("ik_graph", "the derived graph")
        path = os.path.join(port.data, "t414-another-document.project.json")
        ran(run(port, "mmdm.invoke_operator('save_project', path=%r)['data']" % path), "save_project")
        ran(run(port, "mmdm.invoke_operator('open_project', path=%r)['data']" % path), "open_project")
        note("open_project", "another document")
        return {"steps": steps}
    finally:
        port.close()


_ARM = {}


def the_arm():
    if "arm" not in _ARM:
        _ARM["arm"] = an_arm()
    return _ARM["arm"]


def hex64(value):
    return isinstance(value, str) and len(value) == HEX64 and all(c in "0123456789abcdef" for c in value)


def fork_problems(arm):
    """每一条路上都问一次：手上的值就是游标站着的那一格吗。"""
    problems = []
    for step in arm["steps"]:
        if not hex64(step["edit"]) or not hex64(step["cell"]):
            problems.append("%r carries no identity on one side (edit=%r cell=%r)"
                            % (step["step"], step["edit"], step["cell"]))
            continue
        if step["edit"] != step["cell"]:
            problems.append("%r (%s) holds the value %r while its cursor stands on the cell %r: a value that moved"
                            " without a cell, or a cell without its value"
                            % (step["step"], step["path"], step["edit"][:16], step["cell"][:16]))
    return problems


def moves_problems(arm):
    """值变了就必须有格子：该动的那几步动了，不该动的（取派生图）一个字节都没动。"""
    problems = []
    steps = arm["steps"]
    for index, step in enumerate(steps):
        if index == 0 or step["path"] not in MOVES + HOLDS:
            continue
        moved = step["edit"] != steps[index - 1]["edit"]
        if step["path"] in MOVES and not moved:
            problems.append("%r (%s) left the value at %r: this arm has no premise there"
                            % (step["step"], step["path"], step["edit"][:16]))
        if step["path"] in HOLDS and moved:
            problems.append("%r (%s) moved the value from %r to %r: reading a derived graph must not write the"
                            " document" % (step["step"], step["path"], steps[index - 1]["edit"][:16],
                                           step["edit"][:16]))
    for index, step in enumerate(steps):
        if index < 2 or step["path"] != "an undo":
            continue
        if step["edit"] != steps[index - 2]["edit"]:
            problems.append("the undo at %r landed on %r while one step back is %r"
                            % (step["step"], step["edit"][:16], steps[index - 2]["edit"][:16]))
    if not any(step["path"] == "the derived graph" for step in steps):
        problems.append("this run never read a document's graph on demand: that arm judges nothing")
    #   一份工程存出去再打开，交回来的就是存盘那一份值（票 26），历史却从头开始：值不换，格子换了一套。
    for index, step in enumerate(steps):
        if step["path"] != "another document":
            continue
        if step["edit"] != steps[index - 1]["edit"]:
            problems.append("opening the file this arm had just saved answered %r where the value it was saved from"
                            " is %r: the same content came back as another value"
                            % (step["edit"][:16], steps[index - 1]["edit"][:16]))
        if step["depth"] != 0 or step["cursor"] != 0:
            problems.append("opening a project file left the history at depth %r cursor %r where a document opens"
                            " with an empty one" % (step["depth"], step["cursor"]))
    return problems


class TheValueAndItsCellNeverForkTest(unittest.TestCase):

    def test_every_path_keeps_the_value_on_the_cell_its_cursor_names(self):
        arm = the_arm()
        problems = fork_problems(arm) + moves_problems(arm)
        print("[T414] A: %s" % " | ".join("%s edit=%s cell=%s cursor=%r"
                                          % (step["step"], step["edit"][:12], step["cell"][:12], step["cursor"])
                                          for step in arm["steps"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_reading_a_derived_graph_leaves_the_value_where_it_was(self):
        steps = the_arm()["steps"]
        before = [step for step in steps if step["step"] == "the document's graph read on demand"][0]
        after = [step for step in steps if step["step"] == "ik_graph"][0]
        problems = []
        if before["edit"] != after["edit"]:
            problems.append("reading the graph of a model whose document carries none moved the value from %r to %r:"
                            " a derivation is not an edit" % (before["edit"][:16], after["edit"][:16]))
        if after["edit"] != after["cell"]:
            problems.append("after the derived graph read the value is %r and its cursor's cell is %r"
                            % (after["edit"][:16], after["cell"][:16]))
        if before["depth"] != after["depth"] or before["cursor"] != after["cursor"]:
            problems.append("the derived graph read moved the history (%r/%r -> %r/%r)"
                            % (before["depth"], before["cursor"], after["depth"], after["cursor"]))
        print("[T414] B: the derived graph read: value %s -> %s, history %r/%r -> %r/%r"
              % (before["edit"][:12], after["edit"][:12], before["depth"], before["cursor"],
                 after["depth"], after["cursor"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_reading_of_the_pair_is_red(self):
        arm = the_arm()
        self.assertEqual(fork_problems(arm), [], "the control arm is not green")
        steps = arm["steps"]
        swapped = dict(arm)
        swapped["steps"] = [dict(step) for step in steps]
        swapped["steps"][2]["cell"] = steps[3]["cell"]
        red = fork_problems(swapped)
        self.assertTrue(red, "a cell that hands over its neighbour's identity is still judged as this value")
        self.assertIn(steps[2]["step"], " | ".join(red))
        print("[T414] C: %s" % red[0][:240])

        held = dict(arm)
        held["steps"] = [dict(step) for step in steps]
        for step in held["steps"]:
            if step["path"] == "the derived graph":
                step["edit"] = steps[1]["edit"]
        red = moves_problems(held)
        self.assertTrue(red, "a derived graph read that moved the value is still judged as leaving it alone")
        self.assertIn("derived graph", " | ".join(red))
        print("[T414] D: %s" % red[0][:240])

        behind = dict(arm)
        behind["steps"] = [dict(step) for step in steps]
        for step in behind["steps"]:
            if step["step"] == "an undo":
                step["edit"] = steps[0]["edit"]
                step["cell"] = steps[0]["cell"]
        red = moves_problems(behind)
        self.assertTrue(red, "an undo that lands somewhere other than one step back is still judged as landing there")
        self.assertIn("one step back", " | ".join(red))
        print("[T414] E: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
