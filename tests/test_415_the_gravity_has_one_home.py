#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03: 重力只有一处——文档（工程文件）里那一格。

What this judges
----------------
一，换档之后撤销：文档那一格的重力与世界下一次读到的重力相同（state 的 gravity），并且这一帧的
   content_digest(scope=frame) 与"从未换档"那条进程逐字相同（跨进程取）。
二，档位文件里带重力时那是导入：换到它之后会话读未存盘（dirty），撤销一次回到旧重力——state 与产品
   写出的工程文件两处都读。
三，重力是文档里的一格、一步：档位带来的重力与文档已有那一格相同时一步都不落（翻物理开关也不多一格），
   带来另一份重力时恰好一步（不是两步）。

反证（只改判据这一侧的读数）：把撤销之后那一帧的读数换成换档之后那一份、把换档之后的脏位换成不脏、
把"同一份重力"那一步的深度加一，三条判定都必须红并点名判什么。

判不了什么
----------
- 不判窗口菜单里重力那一格长什么样（这里只走算子口）。
- 不判浮点的最后几位：重力按 3 位小数比（档位文件里写的就是这个精度）。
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
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FRAME = 9
PLACES = 3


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


def frame_digest(port, frame):
    return ran(run(port, "result = mmdm.invoke_operator('digest', scope='frame', frame=%r, start_frame='None',"
                         " preview='None')['data']" % str(frame)), "the frame digest")["digest_value"]


def undo(port):
    return ran(run(port, "mmdm.invoke_operator('undo')['data']"), "undo")


def switch_physics(port, on):
    return ran(run(port, "mmdm.invoke_operator('switch_physics', on=%r)['data']" % on), "switch_physics")


def save_project(port, name):
    path = os.path.join(port.data, name)
    ran(run(port, "mmdm.invoke_operator('save_project', path=%r)['data']" % path), "save_project")
    return path


def gravity_profile(port, name, gravity):
    """A copy of the repository's stable profile with its own name and gravity, in this run's own directory."""
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["name"] = name
    document["gravity"] = [float(value) for value in gravity]
    path = os.path.join(port.data, name + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


def the_profile_gravity(name):
    """The gravity a profile file of this repository declares: the expectation comes from that asset, not here."""
    with open(os.path.join(ROOT, "profiles", name + ".json"), encoding="utf-8") as handle:
        return [float(value) for value in json.load(handle)["gravity"]]


def written_gravity(path):
    """The gravity the product wrote into a project file: the document's own cell, read off disk."""
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    return [float(value) for value in document["scene"]["physics"]["gravity"]]


def rounded(values):
    return [round(float(value), PLACES) for value in values]


def a_session(label, profile_name, profile_gravity):
    """A session on a profile this module writes into the port's own directory, one model and one motion, on FRAME."""
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all")
    try:
        path = gravity_profile(port, profile_name, profile_gravity)
        ran(run(port, "mmdm.invoke_operator('open_session', profile=%r)['data']" % path), "open_session")
        for code in ("mmdm.invoke_operator('add_model', path=%r)['data']" % ground_truth.require_miku(),
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % ground_truth.require_lamb(),
                     "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME):
            ran(run(port, code), code)
        return port
    except Exception:
        port.close()
        raise


def a_switch_arm():
    """Saved on a profile that declares -50, then switched to the profile of this run (-98), then one undo."""
    port = a_session("t415-the-gravity-of-a-switch", "t415-gravity-50", (0.0, -50.0, 0.0))
    try:
        arm = {"saved": save_project(port, "t415-before.project.json")}
        arm["before"] = {"state": state(port), "frame": frame_digest(port, FRAME)}
        switch_physics(port, "on")
        arm["switched"] = {"state": state(port), "frame": frame_digest(port, FRAME)}
        arm["written_after_the_switch"] = written_gravity(save_project(port, "t415-switched.project.json"))
        undo(port)
        arm["undone"] = {"state": state(port), "frame": frame_digest(port, FRAME)}
        arm["written_after_the_undo"] = written_gravity(save_project(port, "t415-undone.project.json"))
        return arm
    finally:
        port.close()


def an_untouched_arm():
    """The same door, never switched: the process the switched one has to come back to."""
    port = a_session("t415-the-gravity-of-no-switch", "t415-gravity-50", (0.0, -50.0, 0.0))
    try:
        return {"state": state(port), "frame": frame_digest(port, FRAME)}
    finally:
        port.close()


def a_same_gravity_arm():
    """Opened on a profile that declares the gravity the profile of this run carries (-98)."""
    port = a_session("t415-a-gravity-that-does-not-move", "t415-gravity-98", (0.0, -98.0, 0.0))
    try:
        save_project(port, "t415-same-before.project.json")
        arm = {"before": state(port)}
        switch_physics(port, "on")
        arm["same"] = {"state": state(port)}
        arm["same"]["written"] = written_gravity(save_project(port, "t415-same-after.project.json"))
        switch_physics(port, "off")
        switch_physics(port, "on")
        arm["toggled"] = state(port)
        return arm
    finally:
        port.close()


_ARMS = {}


def the_switch_arm():
    if "switch" not in _ARMS:
        _ARMS["switch"] = a_switch_arm()
    return _ARMS["switch"]


def the_untouched_arm():
    if "untouched" not in _ARMS:
        _ARMS["untouched"] = an_untouched_arm()
    return _ARMS["untouched"]


def the_same_gravity_arm():
    if "same" not in _ARMS:
        _ARMS["same"] = a_same_gravity_arm()
    return _ARMS["same"]


def switch_problems(arm, untouched):
    """一：换档之后撤销，文档那一格与世界下一次读到的那一份与"从未换档"的进程相同。"""
    problems = []
    before, switched, undone = arm["before"], arm["switched"], arm["undone"]
    stable = rounded(the_profile_gravity("stable"))
    if rounded(before["state"]["gravity"]) == stable:
        problems.append("this arm opened on the gravity %r the profile of this run declares: the switch has nothing"
                        " to import, so this arm has no premise" % (stable,))
    if switched["frame"] == before["frame"]:
        problems.append("the switch moved nothing in frame %d (%r): this arm has no premise"
                        % (FRAME, str(before["frame"])[:16]))
    if rounded(switched["state"]["gravity"]) != stable:
        problems.append("after switching to the profile of this run the session reads gravity %r where that profile"
                        " declares %r" % (rounded(switched["state"]["gravity"]), stable))
    if rounded(undone["state"]["gravity"]) != rounded(before["state"]["gravity"]):
        problems.append("one undo after the switch reads gravity %r where the document carried %r"
                        % (rounded(undone["state"]["gravity"]), rounded(before["state"]["gravity"])))
    if rounded(untouched["state"]["gravity"]) != rounded(undone["state"]["gravity"]):
        problems.append("the process that never switched reads gravity %r where the switched-then-undone process"
                        " reads %r" % (rounded(untouched["state"]["gravity"]), rounded(undone["state"]["gravity"])))
    if undone["frame"] != untouched["frame"]:
        problems.append("frame %d of a switch that was undone reads %r where the process that never switched reads"
                        " %r: the world did not come back to the gravity the document carries"
                        % (FRAME, str(undone["frame"])[:16], str(untouched["frame"])[:16]))
    return problems


def import_problems(arm):
    """二：档位文件里带重力是导入——一步、脏、撤销一次回到旧重力。"""
    problems = []
    before, switched, undone = arm["before"]["state"], arm["switched"]["state"], arm["undone"]["state"]
    stable = rounded(the_profile_gravity("stable"))
    was = written_gravity(arm["saved"])
    if before["dirty"] is not False:
        problems.append("the value this arm saved reads dirty=%r, so there is no save point to come back to"
                        % (before["dirty"],))
    if switched["dirty"] is not True:
        problems.append("after the profile imported its gravity the session reads dirty=%r where the import moved"
                        " the document's gravity cell" % (switched["dirty"],))
    if int(switched["undo_depth"]) != int(before["undo_depth"]) + 1:
        problems.append("the gravity import moved the depth from %d to %d where one cell is one step (%d expected)"
                        % (int(before["undo_depth"]), int(switched["undo_depth"]), int(before["undo_depth"]) + 1))
    if rounded(arm["written_after_the_switch"]) != stable:
        problems.append("the project the session writes after the switch reads gravity %r where that profile"
                        " declares %r" % (rounded(arm["written_after_the_switch"]), stable))
    if rounded(arm["written_after_the_undo"]) != rounded(was):
        problems.append("the project one undo after the switch writes reads gravity %r where the document carried"
                        " %r" % (rounded(arm["written_after_the_undo"]), rounded(was)))
    if int(undone["undo_cursor"]) != int(before["undo_cursor"]):
        problems.append("one undo after the import left the cursor at %d where the cell the document carried stands"
                        " at %d" % (int(undone["undo_cursor"]), int(before["undo_cursor"])))
    if int(undone["undo_depth"]) != int(switched["undo_depth"]):
        problems.append("one undo after the import moved the depth from %d to %d: an undo moves the cursor, it does"
                        " not cut the history" % (int(switched["undo_depth"]), int(undone["undo_depth"])))
    if rounded(undone["gravity"]) != rounded(before["gravity"]):
        problems.append("one undo after the import reads gravity %r where the document carried %r"
                        % (rounded(undone["gravity"]), rounded(before["gravity"])))
    return problems


def one_step_problems(arm):
    """三：重力只有一格——同一份重力一步都不落，另一份恰好一步。"""
    problems = []
    before, same, toggled = arm["before"], arm["same"]["state"], arm["toggled"]
    stable = rounded(the_profile_gravity("stable"))
    if rounded(before["gravity"]) != stable:
        problems.append("this arm opened on gravity %r where the profile of this run declares %r: the switch below"
                        " has nothing to bring" % (rounded(before["gravity"]), stable))
    if before["dirty"] is not False:
        problems.append("the value this arm saved reads dirty=%r, so the depth below judges nothing"
                        % (before["dirty"],))
    if int(same["undo_depth"]) != int(before["undo_depth"]):
        problems.append("a switch that brought the gravity the document already carried moved the depth from %d to"
                        " %d: one gravity is one cell and no step"
                        % (int(before["undo_depth"]), int(same["undo_depth"])))
    if same["dirty"] is not False:
        problems.append("a switch that brought the gravity the document already carried reads dirty=%r where the"
                        " document's value did not move" % (same["dirty"],))
    if rounded(arm["same"]["written"]) != stable:
        problems.append("the project that switch wrote reads gravity %r where the document carried %r"
                        % (rounded(arm["same"]["written"]), stable))
    if int(toggled["undo_depth"]) != int(before["undo_depth"]):
        problems.append("switching physics off and on again moved the depth from %d to %d where the gravity never"
                        " changed" % (int(before["undo_depth"]), int(toggled["undo_depth"])))
    return problems


class TheGravityHasOneHomeTest(unittest.TestCase):
    """一、二、三：重力住在文档那一格，世界读它，档位只是把它导进来。"""

    def test_a_switch_that_was_undone_runs_on_the_gravity_of_the_document(self):
        arm, untouched = the_switch_arm(), the_untouched_arm()
        problems = switch_problems(arm, untouched)
        print("[T415] A: gravity before=%r after the switch=%r after the undo=%r, the process that never switched=%r;"
              " frame after the undo=%s, never switched=%s"
              % (rounded(arm["before"]["state"]["gravity"]), rounded(arm["switched"]["state"]["gravity"]),
                 rounded(arm["undone"]["state"]["gravity"]), rounded(untouched["state"]["gravity"]),
                 str(arm["undone"]["frame"])[:16], str(untouched["frame"])[:16]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_gravity_of_a_profile_is_imported_and_one_undo_takes_it_back(self):
        arm = the_switch_arm()
        problems = import_problems(arm)
        print("[T415] B: dirty before=%r after the switch=%r; depth %r -> %r; cursor %r -> %r -> %r; written"
              " %r -> %r -> %r"
              % (arm["before"]["state"]["dirty"], arm["switched"]["state"]["dirty"],
                 arm["before"]["state"]["undo_depth"], arm["switched"]["state"]["undo_depth"],
                 arm["before"]["state"]["undo_cursor"], arm["switched"]["state"]["undo_cursor"],
                 arm["undone"]["state"]["undo_cursor"], rounded(written_gravity(arm["saved"])),
                 rounded(arm["written_after_the_switch"]), rounded(arm["written_after_the_undo"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_gravity_that_did_not_move_lands_no_step(self):
        arm = the_same_gravity_arm()
        problems = one_step_problems(arm)
        print("[T415] C: depth %r -> %r -> %r (switch to the same gravity, then physics off and on)"
              % (arm["before"]["undo_depth"], arm["same"]["state"]["undo_depth"], arm["toggled"]["undo_depth"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_reading_of_the_gravity_is_red(self):
        arm, untouched = the_switch_arm(), the_untouched_arm()
        self.assertEqual(switch_problems(arm, untouched), [], "the control arm is not green")
        doctored = dict(arm)
        doctored["undone"] = dict(arm["undone"])
        doctored["undone"]["frame"] = arm["switched"]["frame"]
        red = switch_problems(doctored, untouched)
        self.assertTrue(red, "a switch that was undone while the world kept the imported gravity is still judged as"
                             " the gravity of the document")
        self.assertIn("frame", " | ".join(red))
        print("[T415] D: %s" % red[0][:240])

        doctored = dict(arm)
        doctored["switched"] = dict(arm["switched"])
        doctored["switched"]["state"] = dict(arm["switched"]["state"])
        doctored["switched"]["state"]["dirty"] = False
        red = import_problems(doctored)
        self.assertTrue(red, "an import that reads clean is still judged as an unsaved session")
        self.assertIn("dirty", " | ".join(red))
        print("[T415] E: %s" % red[0][:240])

        doctored = dict(arm)
        doctored["written_after_the_undo"] = arm["written_after_the_switch"]
        red = import_problems(doctored)
        self.assertTrue(red, "an undo that leaves the gravity of the new profile in the document is still judged as"
                             " the old gravity")
        self.assertIn("gravity", " | ".join(red))
        print("[T415] F: %s" % red[0][:240])

        same = the_same_gravity_arm()
        self.assertEqual(one_step_problems(same), [], "the control arm is not green")
        doctored = dict(same)
        doctored["same"] = dict(same["same"])
        doctored["same"]["state"] = dict(same["same"]["state"])
        doctored["same"]["state"]["undo_depth"] = int(same["before"]["undo_depth"]) + 1
        red = one_step_problems(doctored)
        self.assertTrue(red, "a switch that brought the gravity the document already carried and still pressed a"
                             " step is judged as pressing none")
        self.assertIn("depth", " | ".join(red))
        print("[T415] G: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
