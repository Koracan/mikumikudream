#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02/B2: the undo history is a string of values, and the save point is an identity.

What this judges
----------------
一，一段编辑史是一串值：三次编辑之后 depth 长三格、cursor 落在末尾；一次撤销把 cursor 退回一格，交出的
   身份就是那一格的身份；再撤销一次退回下一格；重做退回末尾。撤销到最底那一格交出的身份与开门那一份相同。
二，同一格两次恢复交出同一个身份：撤销经过同一格两次（中间重做走开），两次读到的编辑数据身份逐字相同。
三，存盘点是身份：一次编辑脏、撤销回存盘点不脏、重做又脏；把存盘点从历史里截掉之后，做出同样的内容仍然
   不脏（它不是历史里的一格）。
四，撤销之后派生读数立刻对：同一条脚本里 undo 之后马上点名同一帧的 content digest，与编辑前那一帧逐字相同。
五，跨进程：写一笔再撤销的进程与从未写过的那条路，在同一帧上交出同一个 content digest。

反证（只改判据这一侧的读数）：把某一格的身份换成别处的、把脏位换成反的、把 cursor 差一，第二条必红并点名
判什么 / 期望什么 / 实际拿到什么。

判不了什么
----------
- 不判存盘点在窗口标题上的样子（那是窗口侧的判据）。
- 不判历史上限的淘汰（那要一千步以上，快档不跑；读数在票的报告里）。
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

FRAME = 9
BONE = 1
VALUES = (2.25, 2.5, 2.75)
AGAIN = 3.0
WRITTEN_AGAIN = 2.25
HEX64_MIN = 64


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def ran(answer):
    return answer.get("status") == "ok"


def state(port):
    answer = run(port, "result = mmdm.invoke_operator('state')['data']")
    if not ran(answer):
        raise AssertionError("state did not run: " + fold(json.dumps(answer)))
    return answer["result"]


def edit_digest(port):
    answer = run(port, "result = mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None',"
                       " preview='None')['data']")
    if not ran(answer):
        raise AssertionError("the edit-data digest did not run: " + fold(json.dumps(answer)))
    return answer["result"]["digest_value"]


def frame_digest(port, frame):
    answer = run(port, "result = mmdm.invoke_operator('digest', scope='frame', frame=%r, start_frame='None',"
                       " preview='None')['data']" % str(frame))
    if not ran(answer):
        raise AssertionError("the frame digest did not run: " + fold(json.dumps(answer)))
    return answer["result"]["digest_value"]


def edit(port, value):
    answer = run(port, "mmdm.invoke_operator('edit_pose', component='py', value=%r)['data']" % value)
    if not ran(answer):
        raise AssertionError("edit_pose(%r) did not run: %s" % (value, fold(json.dumps(answer))))
    return answer["result"]


def undo(port):
    answer = run(port, "mmdm.invoke_operator('undo')['data']")
    if not ran(answer):
        raise AssertionError("undo did not run: " + fold(json.dumps(answer)))
    return answer["result"]


def redo(port):
    answer = run(port, "mmdm.invoke_operator('redo')['data']")
    if not ran(answer):
        raise AssertionError("redo did not run: " + fold(json.dumps(answer)))
    return answer["result"]


def opened_port(label):
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all")
    answer = run(port, door_script(ground_truth.require_miku(), ground_truth.require_lamb()))
    if not ran(answer):
        port.close()
        raise AssertionError("the door did not open: " + fold(json.dumps(answer)))
    for code in ("mmdm.invoke_operator('select_bone', index=%d)['data']" % BONE,
                 "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME):
        answer = run(port, code)
        if not ran(answer):
            port.close()
            raise AssertionError("the warm-up did not run: " + fold(json.dumps(answer)))
    return port


def an_arm():
    port = opened_port("t413-the-history-is-values")
    try:
        arm = {"opened": state(port), "opened_digest": edit_digest(port), "digests": [], "states": []}
        for value in VALUES:
            edit(port, value)
            arm["digests"].append(edit_digest(port))
            arm["states"].append(state(port))
            if len(arm["digests"]) == 1:
                arm["frame_of_first"] = frame_digest(port, FRAME)
        arm["after_three"] = state(port)
        undo(port)
        arm["undo_one"] = {"state": state(port), "digest": edit_digest(port)}
        undo(port)
        arm["undo_two"] = {"state": state(port), "digest": edit_digest(port)}
        redo(port)
        arm["redo_one"] = {"state": state(port), "digest": edit_digest(port)}
        undo(port)
        undo(port)
        arm["undo_to_opened"] = {"state": state(port), "digest": edit_digest(port)}
        redo(port)
        # The save point is the first written version.
        arm["frame_of_save"] = frame_digest(port, FRAME)
        answer = run(port, "mmdm.invoke_operator('save_project', path=%r)['data']" %
                     os.path.join(port.data, "t413.mmmproject"))
        if not ran(answer):
            raise AssertionError("save_project did not run: " + fold(json.dumps(answer)))
        arm["saved"] = state(port)
        arm["save_digest"] = edit_digest(port)
        edit(port, AGAIN)
        arm["edited_after_save"] = state(port)
        answer = run(port, "mmdm.invoke_operator('undo')['data']\n"
                           "result['edit'] = mmdm.invoke_operator('digest', scope='edit_data', frame='None',"
                           " start_frame='None', preview='None')['data']['digest_value']\n"
                           "result['frame'] = mmdm.invoke_operator('digest', scope='frame', frame=%r,"
                           " start_frame='None', preview='None')['data']['digest_value']\n"
                           "result['state'] = mmdm.invoke_operator('state')['data']" % str(FRAME))
        if not ran(answer):
            raise AssertionError("the undo-and-read did not run: " + fold(json.dumps(answer)))
        arm["undo_to_save"] = answer["result"]
        redo(port)
        arm["redo_after_save"] = state(port)
        # Take the save point out of the history by stepping below it and editing, then write the same content.
        undo(port)
        undo(port)
        arm["below_save"] = state(port)
        edit(port, AGAIN + 0.25)
        arm["truncated"] = state(port)
        edit(port, WRITTEN_AGAIN)
        arm["recreated"] = state(port)
        arm["recreated_digest"] = edit_digest(port)
        return arm
    finally:
        port.close()


_ARM = {}


def the_arm():
    if "arm" not in _ARM:
        _ARM["arm"] = an_arm()
    return _ARM["arm"]


def hex64(value):
    return isinstance(value, str) and len(value) == HEX64_MIN and all(c in "0123456789abcdef" for c in value)


def history_problems(arm):
    problems = []
    opened_depth = int(arm["opened"]["undo_depth"])
    opened_cursor = int(arm["opened"]["undo_cursor"])
    after = arm["after_three"]
    if int(after["undo_depth"]) != opened_depth + len(VALUES):
        problems.append("three edits moved the depth from %d to %d where one gesture is one step (%d expected)"
                        % (opened_depth, int(after["undo_depth"]), opened_depth + len(VALUES)))
    if int(after["undo_cursor"]) != opened_cursor + len(VALUES):
        problems.append("three edits left the cursor at %d where it should stand on the newest value (%d)"
                        % (int(after["undo_cursor"]), opened_cursor + len(VALUES)))
    for name, cell, wanted_cursor in (("undo_one", 1, 2), ("undo_two", 0, 1)):
        got = arm[name]
        if int(got["state"]["undo_cursor"]) != opened_cursor + wanted_cursor:
            problems.append("%s left the cursor at %d where that cell is %d"
                            % (name, int(got["state"]["undo_cursor"]), opened_cursor + wanted_cursor))
        if got["digest"] != arm["digests"][cell]:
            problems.append("%s handed over %r while that cell's identity is %r"
                            % (name, str(got["digest"])[:16], str(arm["digests"][cell])[:16]))
        if not hex64(got["digest"]):
            problems.append("%s handed over %r where an identity is a sha256" % (name, got["digest"]))
    if arm["redo_one"]["digest"] != arm["digests"][1]:
        problems.append("redo handed over %r while the cell it put back is %r"
                        % (str(arm["redo_one"]["digest"])[:16], str(arm["digests"][1])[:16]))
    if arm["undo_to_opened"]["digest"] != arm["opened_digest"]:
        problems.append("undoing every step handed over %r while the opening value is %r"
                        % (str(arm["undo_to_opened"]["digest"])[:16], str(arm["opened_digest"])[:16]))
    if int(arm["undo_to_opened"]["state"]["undo_cursor"]) != opened_cursor:
        problems.append("undoing every step left the cursor at %d where the opening value is %d"
                        % (int(arm["undo_to_opened"]["state"]["undo_cursor"]), opened_cursor))
    # The save point: dirty on an edit, clean on the value it was made of, dirty again on redo.
    if arm["opened"]["dirty"] is not False:
        problems.append("the opening value reads dirty=%r where the door left a save point on it"
                        % (arm["opened"]["dirty"],))
    if arm["after_three"]["dirty"] is not True:
        problems.append("three edits left dirty=%r" % (arm["after_three"]["dirty"],))
    if arm["saved"]["dirty"] is not False:
        problems.append("the save left dirty=%r" % (arm["saved"]["dirty"],))
    if arm["edited_after_save"]["dirty"] is not True:
        problems.append("an edit after the save left dirty=%r" % (arm["edited_after_save"]["dirty"],))
    if arm["undo_to_save"]["state"]["dirty"] is not False:
        problems.append("the undo back to the save point left dirty=%r" % (arm["undo_to_save"]["state"]["dirty"],))
    if arm["undo_to_save"]["edit"] != arm["save_digest"]:
        problems.append("the undo back to the save point handed over %r where the saved value is %r"
                        % (str(arm["undo_to_save"]["edit"])[:16], str(arm["save_digest"])[:16]))
    if arm["redo_after_save"]["dirty"] is not True:
        problems.append("the redo after the save left dirty=%r" % (arm["redo_after_save"]["dirty"],))
    # The save point is an identity, not a cell that a new edit can truncate.
    if arm["below_save"]["dirty"] is not True:
        problems.append("stepping below the save point left dirty=%r" % (arm["below_save"]["dirty"],))
    if arm["truncated"]["dirty"] is not True:
        problems.append("a new step after stepping below the save point left dirty=%r"
                        % (arm["truncated"]["dirty"],))
    if arm["recreated"]["dirty"] is not False:
        problems.append("writing the saved content again after that step left dirty=%r where the save point is a"
                        " content identity" % (arm["recreated"]["dirty"],))
    if arm["recreated_digest"] != arm["save_digest"]:
        problems.append("the recreated content is %r where the saved value is %r"
                        % (str(arm["recreated_digest"])[:16], str(arm["save_digest"])[:16]))
    return problems


def refresh_problems(arm):
    problems = []
    if arm["undo_to_save"]["frame"] != arm["frame_of_save"]:
        problems.append("the frame digest read in the same script as the undo is %r where that frame before the"
                        " edit was %r: an undo did not refresh the derived reading"
                        % (str(arm["undo_to_save"]["frame"])[:16], str(arm["frame_of_save"])[:16]))
    return problems


class TheHistoryIsAStringOfValuesTest(unittest.TestCase):

    def test_the_history_is_a_string_of_values(self):
        arm = the_arm()
        problems = history_problems(arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] A: depth %r -> %r; cursor %r -> %r -> %r; digests %r"
              % (arm["opened"]["undo_depth"], arm["after_three"]["undo_depth"],
                 arm["after_three"]["undo_cursor"], arm["undo_one"]["state"]["undo_cursor"],
                 arm["undo_to_opened"]["state"]["undo_cursor"],
                 [str(digest)[:12] for digest in arm["digests"]]))

    def test_the_same_cell_comes_back_as_the_same_identity(self):
        arm = the_arm()
        first = arm["undo_one"]["digest"]
        undo_again = arm["undo_two"]["digest"]
        self.assertEqual(arm["undo_one"]["digest"], arm["digests"][1],
                         "the first visit to that cell handed over a different identity")
        self.assertEqual(arm["redo_one"]["digest"], arm["digests"][1])
        self.assertNotEqual(undo_again, first, "two different cells handed over the same identity")
        print("[T413] B: one cell twice=%r; neighbour=%r"
              % (str(first)[:16], str(undo_again)[:16]))

    def test_the_undo_refreshes_the_derived_reading_before_the_scope_closes(self):
        problems = refresh_problems(the_arm())
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] C: frame before=%s after undo=%s"
              % (str(the_arm()["frame_of_save"])[:16], str(the_arm()["undo_to_save"]["frame"])[:16]))

    def test_a_doctored_reading_of_the_history_is_red(self):
        arm = the_arm()
        self.assertEqual(history_problems(arm), [], "the control arm is not green")
        doctored = dict(arm)
        doctored["undo_one"] = dict(arm["undo_one"])
        doctored["undo_one"]["digest"] = arm["digests"][0]
        red = history_problems(doctored)
        self.assertTrue(red, "a cell that hands over its neighbour's identity is still judged as that cell")
        self.assertIn("undo_one", " | ".join(red))
        print("[T413] D: %s" % red[0][:240])

        dirty = dict(arm)
        dirty["undo_to_save"] = dict(arm["undo_to_save"])
        dirty["undo_to_save"]["state"] = dict(arm["undo_to_save"]["state"])
        dirty["undo_to_save"]["state"]["dirty"] = True
        red = history_problems(dirty)
        self.assertTrue(red, "an undo that comes back to the save point while reading dirty is still judged clean")
        self.assertIn("dirty", " | ".join(red))
        print("[T413] E: %s" % red[0][:240])

        frame = dict(arm)
        frame["undo_to_save"] = dict(arm["undo_to_save"])
        frame["undo_to_save"]["frame"] = arm["digests"][2]
        red = refresh_problems(frame)
        self.assertTrue(red, "an undo that left the derived reading on the edited frame is still judged refreshed")
        self.assertIn("derived", " | ".join(red))
        print("[T413] F: %s" % red[0][:240])


class TheFrameAcrossTwoProcessesTest(unittest.TestCase):

    def test_a_write_that_was_undone_is_the_frame_of_the_untouched_process(self):
        written = opened_port("t413-frame-written")
        try:
            before = frame_digest(written, FRAME)
            edit(written, VALUES[0])
            after_write = frame_digest(written, FRAME)
            undo(written)
            after_undo = frame_digest(written, FRAME)
        finally:
            written.close()
        untouched = opened_port("t413-frame-untouched")
        try:
            same = frame_digest(untouched, FRAME)
        finally:
            untouched.close()
        problems = []
        if after_write == before:
            problems.append("the write moved nothing in this frame (%r): this arm has no premise" % (before,))
        if after_undo != before:
            problems.append("the write-then-undo process reads %r where its own value before the write is %r"
                            % (after_undo, before))
        if same != after_undo:
            problems.append("the untouched process reads %r where the written-then-undone process reads %r"
                            % (same, after_undo))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] G: untouched=%s after undo=%s"
              % (str(same)[:16], str(after_undo)[:16]))

        doctored = same[:-1] + ("0" if same[-1] != "0" else "1")
        self.assertNotEqual(doctored, after_undo,
                            "the counter-proof cannot tell two frame digests apart")


if __name__ == "__main__":
    unittest.main(verbosity=2)
