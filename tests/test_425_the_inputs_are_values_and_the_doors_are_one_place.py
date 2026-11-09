#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02: 会话的输入由值回答，写门是唯一落点。

What this judges
----------------
一、输入的几格不再住在会话上，而由值回答：
    - 开场时点名的起始帧、宽高比、帧缓存开关与物理档落在存盘写出的文档自己的段里（timeline.start /
      viewport.camera_aspect / session.frame_cache / session.profile）；
    - 重新打开那份文档，状态读的起始帧还是它，"是不是工程"也由那份文档回答；
    - 帧缓存关着的那一份不向缓存问帧（derived_store 的 frames_asked 不长），开着的那一份问。
二、一张图写进文档走的是那一道写门的一次落步：build_ik_graph 之后手上的值与游标那一格同身份、深度长一格；
    一次撤销退回上一步的同一份值，深度不变、游标退一格。
三、镜头轨的末尾仍是那一格：装一条更长的镜头轨之后，时间轴的末尾是镜头轨的最后一个键（这一条由
    test_283 的 range 断言钉着，本判据只钉前面两条）。

判不了什么
----------
- 选中的键搬进视图那一格：控制口上没有它的读者（只有窗口的 live_reading 读它），所以这里不判它。
- 元数据那两格不再另记一份：状态那两格本来就读实例自己的来源，删掉副本前后读数相同，没有可判的行为。
- 一份模型自己的末尾（motion 的最后一帧）不是任何控制口读数：状态只答时间轴的 live end，而 range 那一对
  数只出现在会话自己的日志行里，没有算子读它。于是"镜头轨的末尾不混进一份模型的末尾"这一处修不立判据。
- 不判文件里那几段的字节形状，只读产品自己写出的那份文档里的几个数。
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
import tmp_root                                            # noqa: E402
from control_port_support import run_code                  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MOTION = os.path.join(ROOT, "assets", "fixtures", "append-keys.vmd")
CAMERA = os.path.join(ROOT, "assets", "fixtures", "camera-only.vmd")
TMP = tmp_root.tmp_dir("t425-the-inputs-are-values")
START = 7
ASPECT = 2.0
FRAME = 9
HEX64 = 64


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


def frames_asked(port):
    return int(ran(run(port, "result = mmdm.invoke_operator('derived_store')['data']"),
                   "derived_store")["frames_asked"])


def a_port(label):
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all")
    return port


def an_inputs_arm():
    """A session shaped by the call, the document it writes, and the same document opened again."""
    port = a_port("t425-the-inputs-are-values")
    try:
        arm = {}
        os.makedirs(TMP, exist_ok=True)
        ran(run(port, "mmdm.invoke_operator('open_session', profile='none', preview='export', start=%d,"
                      " camera_aspect=%r, frame_cache='off')['data']" % (START, ASPECT)), "open_session")
        for code in ("mmdm.invoke_operator('add_model', path=%r)['data']" % ground_truth.require_miku(),
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION):
            ran(run(port, code), code)
        arm["opened"] = state(port)
        arm["before_frames"] = frames_asked(port)
        for _ in range(2):
            ran(run(port, "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME), "set_frame")
        arm["after_frames"] = frames_asked(port)
        path = os.path.join(TMP, "t425-shaped-by-the-call.project.json")
        ran(run(port, "mmdm.invoke_operator('save_project', path=%r)['data']" % path), "save_project")
        with open(path, encoding="utf-8") as handle:
            arm["document"] = json.load(handle)
        ran(run(port, "mmdm.invoke_operator('open_project', path=%r)['data']" % path), "open_project")
        arm["reopened"] = state(port)
        arm["reopened_frames_before"] = frames_asked(port)
        ran(run(port, "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME), "set_frame")
        arm["reopened_frames_after"] = frames_asked(port)
        ran(run(port, "mmdm.invoke_operator('open_session', profile='none', preview='export', start=0,"
                      " frame_cache='on')['data']"), "open_session")
        for code in ("mmdm.invoke_operator('add_model', path=%r)['data']" % ground_truth.require_miku(),
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION):
            ran(run(port, code), code)
        arm["cache_on_before"] = frames_asked(port)
        ran(run(port, "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME), "set_frame")
        arm["cache_on_after"] = frames_asked(port)
        return arm
    finally:
        port.close()


def a_doors_arm():
    """One graph written into the document: one step of the one write door."""
    port = a_port("t425-the-doors-are-one-place")
    try:
        arm = {}
        ran(run(port, "mmdm.invoke_operator('open_session', profile='none', preview='export')['data']"),
            "open_session")
        for code in ("mmdm.invoke_operator('add_model', path=%r)['data']" % ground_truth.require_miku(),
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION,
                     "mmdm.invoke_operator('select_bone', index=1)['data']",
                     "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME):
            ran(run(port, code), code)
        arm["before"] = state(port)
        ran(run(port, "mmdm.invoke_operator('build_ik_graph', force='on', model='#1')['data']"),
            "build_ik_graph")
        arm["after"] = state(port)
        ran(run(port, "mmdm.invoke_operator('undo')['data']"), "undo")
        arm["undone"] = state(port)
        return arm
    finally:
        port.close()


_ARMS = {}


def the_arm(name, maker):
    if name not in _ARMS:
        _ARMS[name] = maker()
    return _ARMS[name]


def inputs_problems(arm):
    """一：点名的几格在值里，会话上没有那一格。"""
    problems = []
    opened = arm["opened"]
    document = arm["document"]
    if int(opened["start_frame"]) != START:
        problems.append("the call asked for start=%d and the session reads start_frame=%r"
                        % (START, opened["start_frame"]))
    if opened["from_project"] is not False:
        problems.append("an empty project reads from_project=%r" % (opened["from_project"],))
    timeline = document["scene"]["timeline"]
    if int(timeline["start"]) != START:
        problems.append("the document the session wrote reads timeline.start=%r where the call named %d"
                        % (timeline["start"], START))
    if int(timeline["fps"]) != 30:
        problems.append("the document reads timeline.fps=%r where 30 frames per second is the only time base"
                        % (timeline["fps"],))
    if abs(float(document["viewport"]["camera_aspect"]) - ASPECT) > 1e-6:
        problems.append("the document reads viewport.camera_aspect=%r where the call named %r"
                        % (document["viewport"]["camera_aspect"], ASPECT))
    if document["session"]["frame_cache"] is not False:
        problems.append("the document reads session.frame_cache=%r where the call asked for off"
                        % (document["session"]["frame_cache"],))
    if document["session"]["profile"] != "none":
        problems.append("the document reads session.profile=%r where the call named none"
                        % (document["session"]["profile"],))
    if arm["after_frames"] != arm["before_frames"]:
        problems.append("a session whose frame cache is off asked the cache for a frame (%r -> %r)"
                        % (arm["before_frames"], arm["after_frames"]))
    reopened = arm["reopened"]
    if reopened["from_project"] is not True:
        problems.append("the document opened again reads from_project=%r" % (reopened["from_project"],))
    if int(reopened["start_frame"]) != START:
        problems.append("the document opened again reads start_frame=%r where its own timeline.start is %d"
                        % (reopened["start_frame"], START))
    if arm["reopened_frames_after"] != arm["reopened_frames_before"]:
        problems.append("the document that carries frame_cache=false asked the cache for a frame (%r -> %r)"
                        % (arm["reopened_frames_before"], arm["reopened_frames_after"]))
    if arm["cache_on_after"] <= arm["cache_on_before"]:
        problems.append("a session whose frame cache is on asked the cache for a frame and the count stayed %r:"
                        " this arm cannot tell the two switches apart" % (arm["cache_on_before"],))
    return problems


def hex64(value):
    return isinstance(value, str) and len(value) == HEX64 and all(c in "0123456789abcdef" for c in value)


def doors_problems(arm):
    """二：写一张图是一次落步，撤销退回上一步那一份。"""
    problems = []
    before, after, undone = arm["before"], arm["after"], arm["undone"]
    for step in (before, after, undone):
        if not hex64(step["edit_identity"]) or not hex64(step["history_cell_identity"]):
            problems.append("a step of this arm carries no identity on one side (edit=%r cell=%r)"
                            % (step["edit_identity"], step["history_cell_identity"]))
            return problems
        if step["edit_identity"] != step["history_cell_identity"]:
            problems.append("the value %r stands away from the cell its cursor names %r"
                            % (step["edit_identity"][:16], step["history_cell_identity"][:16]))
    if after["edit_identity"] == before["edit_identity"]:
        problems.append("build_ik_graph left the value at %r: this arm has no premise"
                        % (before["edit_identity"][:16],))
    if int(after["undo_depth"]) != int(before["undo_depth"]) + 1:
        problems.append("build_ik_graph moved the depth from %r to %r where one write door call is one step"
                        % (before["undo_depth"], after["undo_depth"]))
    if int(undone["undo_depth"]) != int(after["undo_depth"]):
        problems.append("one undo moved the depth from %r to %r: an undo moves the cursor, it does not cut the"
                        " history" % (after["undo_depth"], undone["undo_depth"]))
    if int(undone["undo_cursor"]) != int(after["undo_cursor"]) - 1:
        problems.append("one undo moved the cursor from %r to %r instead of one step back"
                        % (after["undo_cursor"], undone["undo_cursor"]))
    if undone["edit_identity"] != before["edit_identity"]:
        problems.append("one undo landed on %r where the value before the write was %r"
                        % (undone["edit_identity"][:16], before["edit_identity"][:16]))
    return problems


class TheInputsAreValuesAndTheDoorsAreOnePlaceTest(unittest.TestCase):

    def test_the_named_inputs_are_answered_by_the_values(self):
        arm = the_arm("inputs", an_inputs_arm)
        problems = inputs_problems(arm)
        print("[T425] A: start=%r from_project=%r document.start=%r document.aspect=%r document.cache=%r;"
              " frames asked off=%r->%r, reopened=%r->%r, on=%r->%r"
              % (arm["opened"]["start_frame"], arm["opened"]["from_project"],
                 arm["document"]["scene"]["timeline"]["start"],
                 arm["document"]["viewport"]["camera_aspect"],
                 arm["document"]["session"]["frame_cache"], arm["before_frames"], arm["after_frames"],
                 arm["reopened_frames_before"], arm["reopened_frames_after"], arm["cache_on_before"],
                 arm["cache_on_after"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_graph_write_is_one_step_of_the_one_door(self):
        arm = the_arm("doors", a_doors_arm)
        problems = doors_problems(arm)
        print("[T425] B: depth %r -> %r -> %r; value %s -> %s -> %s; cell %s -> %s -> %s"
              % (arm["before"]["undo_depth"], arm["after"]["undo_depth"], arm["undone"]["undo_depth"],
                 arm["before"]["edit_identity"][:12], arm["after"]["edit_identity"][:12],
                 arm["undone"]["edit_identity"][:12], arm["before"]["history_cell_identity"][:12],
                 arm["after"]["history_cell_identity"][:12], arm["undone"]["history_cell_identity"][:12]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_reading_is_red(self):
        inputs = the_arm("inputs", an_inputs_arm)
        self.assertEqual(inputs_problems(inputs), [], "the inputs arm is not green")
        doctored = dict(inputs)
        doctored["document"] = json.loads(json.dumps(inputs["document"]))
        doctored["document"]["session"]["frame_cache"] = True
        red = inputs_problems(doctored)
        self.assertTrue(red, "a document whose frame cache switch reads on where the call asked for off is still"
                             " judged as off")
        self.assertIn("frame_cache", " | ".join(red))
        print("[T425] D: %s" % red[0][:240])

        doors = the_arm("doors", a_doors_arm)
        self.assertEqual(doors_problems(doors), [], "the doors arm is not green")
        doctored = dict(doors)
        doctored["after"] = dict(doors["after"])
        doctored["after"]["history_cell_identity"] = doors["before"]["history_cell_identity"]
        red = doors_problems(doctored)
        self.assertTrue(red, "a write whose cell stayed on the value before it is still judged as landing there")
        self.assertIn("stands away", " | ".join(red))
        print("[T425] E: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
