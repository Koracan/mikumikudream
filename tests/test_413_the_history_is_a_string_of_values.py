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
六，装载是一步：装一份动作之后 depth 与 cursor 各长一格，撤销一次回到装载之前那份值（同一格两次取回同一个
   身份）；装之后再编辑再撤销，顺序正确（装载那一步不被吞掉）。读一份工程文件是另一份文档：换掉值之后
   历史从头开始（undo_depth=0），撤销按名拒绝且拒词逐字相同。
七，导入即脏：存过盘之后再导入一份动作，会话读未存盘；撤销一次回到存盘点那一份，会话读已存盘——装载是
   一步，星跟着值走。
八，换 profile 落的是文档里的重力那一格：换到一个自带重力的档位之后，存出来的工程写的是那个重力；撤销
   一次，同一份工程写回旧的重力。

反证（只改判据这一侧的读数）：把某一格的身份换成别处的、把脏位换成反的、把 cursor 差一，第二条必红并点名
判什么 / 期望什么 / 实际拿到什么；把"撤销装载"那一格的身份换成装载之后那一份，第六条必红。

判不了什么
----------
- 不判存盘点在窗口标题上的样子（那是窗口侧的判据）。
- 不判历史上限的淘汰（那要一千步以上，快档不跑；读数在票的报告里）。
"""
import json
import os
import struct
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
OTHER_MOTION = os.path.join(ROOT, "assets", "fixtures", "append-keys.vmd")
NO_UNDO_TEXT = ("[FAIL] undo did not happen:undo stack: there is nothing to undo (depth=0, cursor=0). Note: what is"
                " undone is an EDIT (one scope = one step: a call, or a whole script), and scrubbing does not go on"
                " the stack - so after a scrub the stack is of course unchanged")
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
    # The save point: dirty on an edit, clean on the value it was made of, dirty again on redo. The door this arm
    # opens through imports a motion, and an import changes the value: the session reads unsaved from that moment.
    if arm["opened"]["dirty"] is not True:
        problems.append("the value the door left reads dirty=%r where the door imported a motion, and an import is a"
                        " step that changes the value" % (arm["opened"]["dirty"],))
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


def load_motion(port, path):
    answer = run(port, "mmdm.invoke_operator('open_motion', path=%r)['data']" % path)
    if not ran(answer):
        raise AssertionError("open_motion(%r) did not run: %s" % (path, fold(json.dumps(answer))))
    return answer["result"]


def save_project(port, path):
    answer = run(port, "mmdm.invoke_operator('save_project', path=%r)['data']" % path)
    if not ran(answer):
        raise AssertionError("save_project did not run: " + fold(json.dumps(answer)))
    return answer["result"]


def open_project(port, path):
    answer = run(port, "mmdm.invoke_operator('open_project', path=%r)['data']" % path)
    if not ran(answer):
        raise AssertionError("open_project did not run: " + fold(json.dumps(answer)))
    return answer["result"]


def write_one_bone_key(path, bone_name, frame, position):
    """One VMD carrying a single bone key: the bone name comes from the product's own reading, not from here."""
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += b"t413".ljust(20, b"\x00")
    out += struct.pack("<I", 1)
    out += bone_name.encode("cp932")[:15].ljust(15, b"\x00")
    out += struct.pack("<I", frame)
    out += struct.pack("<3f", *position)
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
    out += bytes(64)
    out += struct.pack("<I", 0)
    for _ in range(3):
        out += struct.pack("<I", 0)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def refused_undo(port):
    answer = run(port, "try:\n"
                       "    mmdm.invoke_operator('undo')\n"
                       "    result = {'refused': False, 'text': ''}\n"
                       "except mmdm.ContextRefusedError as exc:\n"
                       "    result = {'refused': True, 'text': str(exc)}\n")
    if not ran(answer):
        raise AssertionError("the refused-undo arm could not run: " + fold(json.dumps(answer)))
    return answer["result"]


def a_load_arm():
    port = opened_port("t413-the-load-is-a-step")
    try:
        arm = {"before": {"state": state(port), "digest": edit_digest(port)}}
        load_motion(port, OTHER_MOTION)
        arm["loaded"] = {"state": state(port), "digest": edit_digest(port)}
        undo(port)
        arm["undo_load"] = {"state": state(port), "digest": edit_digest(port)}
        arm["undo_load_read_again"] = edit_digest(port)
        redo(port)
        arm["redo_load"] = {"state": state(port), "digest": edit_digest(port)}
        edit(port, VALUES[0])
        arm["edited"] = {"state": state(port), "digest": edit_digest(port)}
        undo(port)
        arm["undo_the_edit"] = {"state": state(port), "digest": edit_digest(port)}
        undo(port)
        arm["undo_the_load_after_the_edit"] = {"state": state(port), "digest": edit_digest(port)}
        return arm
    finally:
        port.close()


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


def written_gravity(port, name):
    """The gravity the product wrote into a project file: the document's own cell, read off disk."""
    path = os.path.join(port.data, name)
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    return [float(value) for value in document["scene"]["physics"]["gravity"]]


def an_import_arm():
    port = opened_port("t413-an-import-is-dirty")
    try:
        arm = {}
        save_project(port, os.path.join(port.data, "t413-import.project.json"))
        arm["saved"] = state(port)
        load_motion(port, OTHER_MOTION)
        arm["imported"] = state(port)
        undo(port)
        arm["undone"] = state(port)
        return arm
    finally:
        port.close()


def a_profile_arm():
    """Opened on a profile that carries its own gravity, then the physics profile goes back to this run's one."""
    port = PortOnAHostWithNoWindow(label="t413-the-gravity-of-a-profile")
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all")
    try:
        profile = gravity_profile(port, "t413-gravity-50", (0.0, -50.0, 0.0))
        opened = run(port, "mmdm.invoke_operator('open_session', profile=%r)['data']" % profile)
        if not ran(opened):
            raise AssertionError("open_session did not run: " + fold(json.dumps(opened)))
        for code in ("mmdm.invoke_operator('add_model', path=%r)['data']" % ground_truth.require_miku(),
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % ground_truth.require_lamb()):
            answer = run(port, code)
            if not ran(answer):
                raise AssertionError("the door did not run: " + fold(json.dumps(answer)))
        save_project(port, os.path.join(port.data, "t413-gravity-before.project.json"))
        before_state = state(port)
        arm = {"written_before": written_gravity(port, "t413-gravity-before.project.json"),
               "profile_before": before_state["profile"],
               "written_before_depth": before_state["undo_depth"]}
        answer = run(port, "mmdm.invoke_operator('switch_physics', on='on')['data']")
        if not ran(answer):
            raise AssertionError("switch_physics did not run: " + fold(json.dumps(answer)))
        arm["switched"] = state(port)
        save_project(port, os.path.join(port.data, "t413-gravity-new.project.json"))
        arm["written_after_the_switch"] = written_gravity(port, "t413-gravity-new.project.json")
        undo(port)
        arm["undone"] = state(port)
        save_project(port, os.path.join(port.data, "t413-gravity-undone.project.json"))
        arm["written_after_the_undo"] = written_gravity(port, "t413-gravity-undone.project.json")
        return arm
    finally:
        port.close()


def a_project_arm():
    port = opened_port("t413-the-project-is-another-document")
    try:
        path = os.path.join(port.data, "t413-history.mmmproject")
        save_project(port, path)
        edit(port, VALUES[0])
        arm = {"edited": state(port)}
        open_project(port, path)
        arm["opened"] = state(port)
        arm["refused"] = refused_undo(port)
        return arm
    finally:
        port.close()


_LOAD_ARMS = {}


def the_load_arm():
    if "load" not in _LOAD_ARMS:
        _LOAD_ARMS["load"] = a_load_arm()
    return _LOAD_ARMS["load"]


def the_project_arm():
    if "project" not in _LOAD_ARMS:
        _LOAD_ARMS["project"] = a_project_arm()
    return _LOAD_ARMS["project"]


def the_import_arm():
    if "import" not in _LOAD_ARMS:
        _LOAD_ARMS["import"] = an_import_arm()
    return _LOAD_ARMS["import"]


def the_profile_arm():
    if "profile" not in _LOAD_ARMS:
        _LOAD_ARMS["profile"] = a_profile_arm()
    return _LOAD_ARMS["profile"]


def load_problems(arm):
    problems = []
    before, loaded = arm["before"], arm["loaded"]
    if loaded["digest"] == before["digest"]:
        problems.append("loading a motion left the value identical (%r): this arm has no premise"
                        % (str(before["digest"])[:16],))
    if int(loaded["state"]["undo_depth"]) != int(before["state"]["undo_depth"]) + 1:
        problems.append("the load moved the depth from %d to %d where a load is one step (%d expected)"
                        % (int(before["state"]["undo_depth"]), int(loaded["state"]["undo_depth"]),
                           int(before["state"]["undo_depth"]) + 1))
    if int(loaded["state"]["undo_cursor"]) != int(before["state"]["undo_cursor"]) + 1:
        problems.append("the load left the cursor at %d where its own cell is %d"
                        % (int(loaded["state"]["undo_cursor"]), int(before["state"]["undo_cursor"]) + 1))
    undone = arm["undo_load"]
    if int(undone["state"]["undo_cursor"]) != int(before["state"]["undo_cursor"]):
        problems.append("undoing the load left the cursor at %d where the value it lands on is %d"
                        % (int(undone["state"]["undo_cursor"]), int(before["state"]["undo_cursor"])))
    if undone["digest"] != before["digest"]:
        problems.append("undoing the load handed over %r where the value the model carried before it is %r"
                        % (str(undone["digest"])[:16], str(before["digest"])[:16]))
    if arm["undo_load_read_again"] != undone["digest"]:
        problems.append("the same cell read twice handed over %r and then %r"
                        % (str(undone["digest"])[:16], str(arm["undo_load_read_again"])[:16]))
    if arm["redo_load"]["digest"] != loaded["digest"]:
        problems.append("redoing the load handed over %r where the loaded value is %r"
                        % (str(arm["redo_load"]["digest"])[:16], str(loaded["digest"])[:16]))
    return problems


def load_order_problems(arm):
    problems = []
    loaded = arm["loaded"]["digest"]
    if arm["edited"]["digest"] == loaded:
        problems.append("the edit after the load moved nothing (%r): this arm has no premise" % (str(loaded)[:16],))
    undo_edit = arm["undo_the_edit"]
    if undo_edit["digest"] != loaded:
        problems.append("undoing the edit after the load handed over %r where the loaded value is %r (the load step"
                        " was swallowed or the edit was merged into it)"
                        % (str(undo_edit["digest"])[:16], str(loaded)[:16]))
    if int(undo_edit["state"]["undo_cursor"]) != int(arm["loaded"]["state"]["undo_cursor"]):
        problems.append("undoing the edit left the cursor at %d where the loaded value stands at %d"
                        % (int(undo_edit["state"]["undo_cursor"]), int(arm["loaded"]["state"]["undo_cursor"])))
    deeper = arm["undo_the_load_after_the_edit"]
    if deeper["digest"] != arm["before"]["digest"]:
        problems.append("the second undo handed over %r where the value before the load is %r"
                        % (str(deeper["digest"])[:16], str(arm["before"]["digest"])[:16]))
    return problems


def import_problems(arm):
    problems = []
    if arm["saved"]["dirty"] is not False:
        problems.append("the value this arm saved reads dirty=%r, so there is no save point to come back to"
                        % (arm["saved"]["dirty"],))
    if arm["imported"]["dirty"] is not True:
        problems.append("after importing a motion the session reads dirty=%r where the import changed the value"
                        % (arm["imported"]["dirty"],))
    if int(arm["imported"]["undo_depth"]) != int(arm["saved"]["undo_depth"]) + 1:
        problems.append("the import moved the depth from %d to %d where a load is one step (%d expected)"
                        % (int(arm["saved"]["undo_depth"]), int(arm["imported"]["undo_depth"]),
                           int(arm["saved"]["undo_depth"]) + 1))
    if arm["imported"]["edit_identity"] == arm["saved"]["edit_identity"]:
        problems.append("the import left the value identical (%r): this arm has no premise"
                        % (str(arm["saved"]["edit_identity"])[:16],))
    if arm["undone"]["dirty"] is not False:
        problems.append("one undo after the import reads dirty=%r where it lands on the value the save point names"
                        % (arm["undone"]["dirty"],))
    if arm["undone"]["edit_identity"] != arm["saved"]["edit_identity"]:
        problems.append("one undo after the import handed over %r where the saved value is %r"
                        % (str(arm["undone"]["edit_identity"])[:16], str(arm["saved"]["edit_identity"])[:16]))
    return problems


def profile_problems(arm):
    problems = []
    before = [round(value, 3) for value in arm["written_before"]]
    switched = [round(value, 3) for value in arm["written_after_the_switch"]]
    undone = [round(value, 3) for value in arm["written_after_the_undo"]]
    if switched == before:
        problems.append("the profile switch wrote the gravity %r the document already carried: this arm has no"
                        " premise" % (switched,))
    if switched != [round(value, 3) for value in the_profile_gravity("stable")]:
        problems.append("after switching to the profile of this run the project the session writes reads gravity %r"
                        " where that profile declares %r" % (switched, the_profile_gravity("stable")))
    if int(arm["switched"]["undo_depth"]) != int(arm["written_before_depth"]) + 1:
        problems.append("the profile switch moved the depth from %d to %d where the gravity cell it replaced is one"
                        " step (%d expected)"
                        % (int(arm["written_before_depth"]), int(arm["switched"]["undo_depth"]),
                           int(arm["written_before_depth"]) + 1))
    if undone != before:
        problems.append("one undo after the profile switch writes gravity %r where the document carried %r"
                        % (undone, before))
    if arm["undone"]["edit_identity"] == arm["switched"]["edit_identity"]:
        problems.append("one undo after the profile switch left the value identical (%r)"
                        % (str(arm["switched"]["edit_identity"])[:16],))
    return problems


def project_problems(arm):
    problems = []
    if int(arm["edited"]["undo_depth"]) < 1:
        problems.append("this arm had no history to lose (depth %r after an edit)"
                        % (int(arm["edited"]["undo_depth"]),))
    if int(arm["opened"]["undo_depth"]) != 0:
        problems.append("opening a project left the history at depth %d where a document opens with an empty one (0)"
                        % (int(arm["opened"]["undo_depth"]),))
    if int(arm["opened"]["undo_cursor"]) != 0:
        problems.append("opening a project left the cursor at %d where an empty history stands at 0"
                        % (int(arm["opened"]["undo_cursor"]),))
    refused = arm["refused"]
    if not refused["refused"]:
        problems.append("undo after opening a project was accepted where there is nothing to undo")
    elif refused["text"] != NO_UNDO_TEXT:
        problems.append("the refusal after opening a project reads %r where it must read %r word for word"
                        % (refused["text"], NO_UNDO_TEXT))
    return problems


class TheFrameOfALoadThatWasUndoneTest(unittest.TestCase):
    """跨进程：装一份动作再撤销的进程，与从未装载的那条路，在同一帧上交出同一个 content digest。"""

    def test_a_load_that_was_undone_is_the_frame_of_the_untouched_process(self):
        loaded = opened_port("t413-load-frame")
        try:
            untouched_here = frame_digest(loaded, FRAME)
            bone_name = state(loaded)["selected_bone_name"]
            path = write_one_bone_key(os.path.join(loaded.data, "t413-one-key.vmd"), bone_name, FRAME,
                                      (0.6, 0.0, 0.0))
            load_motion(loaded, path)
            after_load = frame_digest(loaded, FRAME)
            undo(loaded)
            after_undo = frame_digest(loaded, FRAME)
            after_undo_again = frame_digest(loaded, FRAME)
        finally:
            loaded.close()
        untouched = opened_port("t413-load-frame-untouched")
        try:
            same = frame_digest(untouched, FRAME)
        finally:
            untouched.close()
        problems = []
        if after_load == untouched_here:
            problems.append("loading the motion moved nothing in this frame (%r): this arm has no premise"
                            % (str(untouched_here)[:16],))
        if after_undo != untouched_here:
            problems.append("the load-then-undo process reads %r where its own value before the load is %r"
                            % (str(after_undo)[:16], str(untouched_here)[:16]))
        if after_undo_again != after_undo:
            problems.append("the same frame asked twice handed over %r and then %r"
                            % (str(after_undo)[:16], str(after_undo_again)[:16]))
        if same != after_undo:
            problems.append("the untouched process reads %r where the load-then-undo process reads %r"
                            % (str(same)[:16], str(after_undo)[:16]))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] M: untouched=%s after the load=%s after the undo=%s"
              % (str(same)[:16], str(after_load)[:16], str(after_undo)[:16]))


class TheLoadIsOneStepTest(unittest.TestCase):

    def test_loading_a_motion_is_one_step_and_undo_takes_it_back(self):
        arm = the_load_arm()
        problems = load_problems(arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] H: load moved depth %r -> %r, cursor %r -> %r -> %r"
              % (arm["before"]["state"]["undo_depth"], arm["loaded"]["state"]["undo_depth"],
                 arm["before"]["state"]["undo_cursor"], arm["loaded"]["state"]["undo_cursor"],
                 arm["undo_load"]["state"]["undo_cursor"]))

    def test_an_undo_after_a_load_then_an_edit_lands_in_order(self):
        arm = the_load_arm()
        problems = load_order_problems(arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] I: loaded=%s edited=%s undo-edit=%s undo-load=%s"
              % (str(arm["loaded"]["digest"])[:12], str(arm["edited"]["digest"])[:12],
                 str(arm["undo_the_edit"]["digest"])[:12], str(arm["undo_the_load_after_the_edit"]["digest"])[:12]))

    def test_opening_a_project_starts_the_history_over(self):
        arm = the_project_arm()
        problems = project_problems(arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T413] J: depth before the load=%r after=%r; refusal=%r"
              % (arm["edited"]["undo_depth"], arm["opened"]["undo_depth"], arm["refused"]["text"][:160]))

    def test_a_doctored_reading_of_a_load_is_red(self):
        arm = the_load_arm()
        self.assertEqual(load_problems(arm), [], "the control arm is not green")
        doctored = dict(arm)
        doctored["undo_load"] = dict(arm["undo_load"])
        doctored["undo_load"]["digest"] = arm["loaded"]["digest"]
        red = load_problems(doctored)
        self.assertTrue(red, "an undo of the load that hands over the loaded value is still judged as the value"
                             " before it")
        self.assertIn("undoing the load", " | ".join(red))
        print("[T413] K: %s" % red[0][:240])

        order = dict(arm)
        order["undo_the_edit"] = dict(arm["undo_the_edit"])
        order["undo_the_edit"]["digest"] = arm["before"]["digest"]
        red = load_order_problems(order)
        self.assertTrue(red, "an undo of the edit that jumps over the load step is still judged as landing on it")
        self.assertIn("swallowed", " | ".join(red))
        print("[T413] L: %s" % red[0][:240])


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


class TheImportIsDirtyTest(unittest.TestCase):
    """七：导入即脏——存过盘之后再导入一份动作，会话读未存盘；撤销一次回到存盘点那一份，会话读已存盘。"""

    def test_an_import_dirties_the_session_and_one_undo_clears_it(self):
        arm = the_import_arm()
        problems = import_problems(arm)
        print("[T413] N: dirty saved=%r imported=%r undone=%r; value %s -> %s -> %s"
              % (arm["saved"]["dirty"], arm["imported"]["dirty"], arm["undone"]["dirty"],
                 str(arm["saved"]["edit_identity"])[:12], str(arm["imported"]["edit_identity"])[:12],
                 str(arm["undone"]["edit_identity"])[:12]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_reading_of_the_import_is_red(self):
        arm = the_import_arm()
        self.assertEqual(import_problems(arm), [], "the control arm is not green")
        doctored = dict(arm)
        doctored["imported"] = dict(arm["imported"])
        doctored["imported"]["dirty"] = False
        red = import_problems(doctored)
        self.assertTrue(red, "an import that reads clean is still judged as an unsaved session")
        self.assertIn("dirty", " | ".join(red))
        print("[T413] O: %s" % red[0][:240])

        doctored = dict(arm)
        doctored["undone"] = dict(arm["undone"])
        doctored["undone"]["dirty"] = True
        red = import_problems(doctored)
        self.assertTrue(red, "an undo that comes back to the save point while reading dirty is still judged clean")
        self.assertIn("dirty", " | ".join(red))
        print("[T413] P: %s" % red[0][:240])


class TheProfileSwitchWritesTheGravityCellTest(unittest.TestCase):
    """八：换 profile 落的是文档里的重力那一格，撤销一次把它换回旧的重力。"""

    def test_the_switch_writes_the_gravity_and_one_undo_takes_it_back(self):
        arm = the_profile_arm()
        problems = profile_problems(arm)
        print("[T413] Q: gravity before=%r after the switch=%r after the undo=%r; depth %r -> %r"
              % (arm["written_before"], arm["written_after_the_switch"], arm["written_after_the_undo"],
                 arm["written_before_depth"], arm["switched"]["undo_depth"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_reading_of_the_gravity_is_red(self):
        arm = the_profile_arm()
        self.assertEqual(profile_problems(arm), [], "the control arm is not green")
        doctored = dict(arm)
        doctored["written_after_the_undo"] = arm["written_after_the_switch"]
        red = profile_problems(doctored)
        self.assertTrue(red, "an undo that leaves the gravity of the new profile in the document is still judged as"
                             " the old gravity")
        self.assertIn("gravity", " | ".join(red))
        print("[T413] R: %s" % red[0][:240])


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
