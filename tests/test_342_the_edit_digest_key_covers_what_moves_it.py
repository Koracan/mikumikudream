#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19：键覆盖让它变化的那几样 —— 任何一条门动了编辑数据的字节，下一次点名就得重算、值就得变。

摘要的记忆化只有一个前提：键变了，值才可能变；值变了，键必须已经变了（不然交出去的是上一版本那一份）。
这一条判的就是后半句：三扇门各动编辑数据的一处，每一次都是"值变了、而且这一次点名算了一次"。

一条会话（无窗口宿主），一串括号，每一格读数都是产品自己报的：

零、开场：点名一次（这一版本第一次）—— edit_digest 涨 1；记下 state 的 end_frame / undo_depth 与
   model_usage 那几行里每一份模型自己的 edit_version。
一、逐模型编辑版本：edit_pose 写一格姿态 —— 前置：那一条命令之后 undo_depth 涨了、model 0 的
   edit_version 涨了；判据：值变了，这一次点名涨 1。
二、相机（场景的镜头轨）：open_camera 装上 camera-only.vmd —— 前置：**时间轴没动**（end_frame 一字不差，
   所以这一次不是末尾把它挪的）；判据：值变了，这一次点名涨 1。摘要里与相机有关的字节只有
   scene.camera_keyframes 那一份，末尾不动而值动了，说明镜头轨进了键。
三、时间轴（跨度）：open_motion 换成 shrinkable-tail.vmd —— 前置：end_frame 从上一格那个数变成另一个数；
   判据：值变了，这一次点名涨 1。这一扇门同时换了那一份模型的动作（两半都在摘要的字节里，一条摘要只有
   一个值，分不开是哪一半挪的）：它判的是"它们都进了键"，不是哪一半。
四、一句话都不动再点名一次：涨 0，值逐位还是第三条那一份（记忆还在，没被上面三条撑掉）。

反证（都不碰产品）：同一条判据换上一份被改过的读数 —— 把"值变了"那一格写成上一版本的值、把"涨 1"那一格
写成 0 —— 必红，并点名判什么 / 期望什么 / 实际拿到什么。产品级注入那一臂在 tests/test_343。

判不了什么

- 场景对象（scene.objects）今天没有一条门能写它：它只由工程文件带进来，产品里没有任何一条命令创建一个
  对象。所以"对象进键"这条路这一条判不了（票面也这么写着）。它读的是同一个号（见 Report），但没证据。
- 分不开一条摘要里是哪一半字节把它挪了（摘要只有一个值）；每一条括号只判"前置条件说的那一半动了 + 值动了"。
- 不判哪一份字节进了键要多细（那是 test_121 的字节判据与各面自己的判据）。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                        # noqa: E402
from door_support import door_script                       # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
SHORTER_MOTION = os.path.join(FIXTURES, "shrinkable-tail.vmd")

PHASES_OP = "phases"
DIGEST_PHASE = "edit_digest"
CALLS_KEY = "calls"
EDIT_SCOPE = "edit_data"
VALUE_MARK = "T342-VALUE "
HEX64 = re.compile(r"^[0-9a-f]{64}$")

WARM_FRAME = 5
WARMED_BONE = 0
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789

DIGEST_CALL = ("mmdm.invoke_operator('digest', scope=%r, frame='None', start_frame='None', preview='None')['data']"
               % EDIT_SCOPE)
EDIT_CALL = "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE)
CAMERA_CALL = "mmdm.invoke_operator('open_camera', path=%r)['data']" % CAMERA
MOTION_CALL = "mmdm.invoke_operator('open_motion', path=%r)['data']" % SHORTER_MOTION

#: 这一族里能被另一条判据带进来的注入：这一条从干净的环境起步。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED",
              "MMDM_EDIT_DIGEST_FORGOTTEN")


def fold(text, limit=1000):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return port.ask_json({"op": "run_script", "script": code})


def phases(port):
    block = port.ask_json({"op": PHASES_OP}).get(PHASES_OP)
    return block if isinstance(block, dict) else {}


def calls_of(block):
    reading = (block or {}).get(DIGEST_PHASE)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    return calls


def cells(port, where):
    """产品自己那几格前置：时间轴的末尾、undo 深度、逐模型那一格编辑版本。"""
    state = run(port, "import mmdm\nimport json\nprint('STATE ' + json.dumps("
                      "mmdm.invoke_operator('state')['data']))")
    if not state.get("ok"):
        raise AssertionError("%s: the state reading did not run: %s" % (where, fold(json.dumps(state))))
    usage = run(port, "import mmdm\nimport json\nprint('ROWS ' + json.dumps("
                       "mmdm.invoke_operator('model_usage')['data']))")
    if not usage.get("ok"):
        raise AssertionError("%s: the model_usage reading did not run: %s" % (where, fold(json.dumps(usage))))
    rows = json.loads(printed(usage, "ROWS ")["model_usage_rows"])
    session = printed(state, "STATE ")
    return {"end_frame": session["end_frame"],
            "undo_depth": session["undo_depth"],
            "edit_versions": [row.get("edit_version") for row in rows]}


def printed(answer, mark):
    for line in (answer.get("text") or "").splitlines():
        if line.startswith(mark):
            return json.loads(line[len(mark):])
    raise AssertionError("the script printed no %s line: %s" % (mark, fold(json.dumps(answer))))


def naming_code(prefix):
    script = "import mmdm\nimport json\n"
    if prefix:
        script += prefix + "\n"
    return script + "print(%r + json.dumps(%s['digest_value']))" % (VALUE_MARK, DIGEST_CALL)


def bracket(port, label, prefix):
    before = phases(port)
    answer = run(port, naming_code(prefix))
    after = phases(port)
    if not answer.get("ok"):
        raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
    was, now = calls_of(before), calls_of(after)
    delta = None if was is None or now is None else now - was
    record = {"label": label, "calls": delta, "value": printed(answer, VALUE_MARK)}
    print("[T342] %s: edit_digest +%r value=%s" % (label, delta, str(record["value"])[:16]))
    return record


def the_change_problems(record, before, moved_calls, where):
    """一次改动之后的下一次点名：算一次，值变了。"""
    problems = []
    if record["calls"] is None:
        problems.append("%s: this bracket carries no %r call count at all" % (where, DIGEST_PHASE))
    elif record["calls"] != moved_calls:
        problems.append("%s: the version moved and the first naming after it computed the edit-data digest %d"
                        " time(s) (expected %d): a naming of a version this session has not answered yet is"
                        " exactly what has to compute it" % (where, record["calls"], moved_calls))
    value = record["value"]
    if not isinstance(value, str) or not HEX64.match(value):
        problems.append("%s: this bracket handed over %r where the digest of the edit data is a sha256"
                        % (where, value))
    elif value == before["value"]:
        problems.append("%s: the change moved bytes the digest covers and the digest did not move (%s): a stale"
                        " value is exactly what a key that missed this change would hand over" % (where, value))
    return problems


def unchanged_problems(record, before, where):
    problems = []
    if record["calls"] is None:
        problems.append("%s: this bracket carries no %r call count at all" % (where, DIGEST_PHASE))
    elif record["calls"] != 0:
        problems.append("%s: nothing moved and the naming computed the edit-data digest %d time(s) (expected 0):"
                        " the version this session already answered is handed over without computing"
                        % (where, record["calls"]))
    if record["value"] != before["value"]:
        problems.append("%s: nothing moved and the value changed (%r -> %r)"
                        % (where, before["value"], record["value"]))
    return problems


def key_coverage_problems(run_records):
    """一、二、三、四：三扇门各动一处、各让值变一次；一版本只算一次。"""
    problems = []
    opening, edit, camera, span, quiet = run_records["opening"], run_records["edit"], run_records["camera"], \
        run_records["span"], run_records["quiet"]
    problems += the_change_problems(edit, opening, 1, "the per-model edit")
    problems += the_change_problems(camera, edit, 1, "the camera track")
    problems += the_change_problems(span, camera, 1, "the timeline span")
    problems += unchanged_problems(quiet, span, "the same version named again")
    problems += moved_cells(run_records, [
        ("the edit", "after_opening", "after_edit", ("undo_depth",), "grew"),
        ("the edit", "after_opening", "after_edit", ("edit_versions",), "grew"),
        ("the camera track", "after_edit", "after_camera", ("end_frame",), "held"),
        ("the timeline span", "after_camera", "after_span", ("end_frame",), "moved")])
    return problems


def moved_cells(run_records, wanted):
    problems = []
    for what, before_key, after_key, cell_names, shape in wanted:
        was, now = run_records.get(before_key), run_records.get(after_key)
        if not isinstance(was, dict) or not isinstance(now, dict):
            problems.append("%s: this run carries no %r / %r reading of the session's own cells"
                            % (what, before_key, after_key))
            continue
        for cell in cell_names:
            old, new = was.get(cell), now.get(cell)
            if cell == "edit_versions":
                old = (old or [None])[0]
                new = (new or [None])[0]
            if shape == "held" and old != new:
                problems.append("%s: this bracket was meant to leave %s where it was and it moved it (%r -> %r)"
                                " - the change this arm judges is not the one it says it is"
                                % (what, cell, old, new))
            if shape == "moved" and old == new:
                problems.append("%s: the premise of this arm is that %s moves and it reads %r before and after"
                                % (what, cell, old))
            if shape == "grew" and not (isinstance(old, int) and isinstance(new, int) and new > old):
                problems.append("%s: the premise of this arm is that %s grows and it reads %r -> %r"
                                % (what, cell, old, new))
    return problems


def an_arm():
    """一条会话：开场点名、三扇门各一次、最后一次什么都不动。"""
    for name in INJECTIONS:
        os.environ.pop(name, None)
    port = PortOnAHostWithNoWindow("t342-key-coverage")
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all: %s" % fold(" | ".join(port.lines)))
    try:
        opened = run(port, "import mmdm\n" + door_script(ground_truth.require_miku(), ground_truth.require_lamb()))
        if not opened.get("ok"):
            raise AssertionError("the door did not open: %s" % fold(json.dumps(opened)))
        for what, code in (("the warm-up selection", "mmdm.invoke_operator('select_bone', index=%d)['data']"
                            % WARMED_BONE),
                           ("the warm-up scrub", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)):
            answer = run(port, "import mmdm\n" + code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
        records = {}
        records["opening"] = bracket(port, "the first naming of the opening version", "")
        records["after_opening"] = cells(port, "after the opening naming")
        records["edit"] = bracket(port, "an edit and the naming after it", EDIT_CALL)
        records["after_edit"] = cells(port, "after the edit")
        records["camera"] = bracket(port, "a camera track and the naming after it", CAMERA_CALL)
        records["after_camera"] = cells(port, "after the camera track")
        records["span"] = bracket(port, "another span and the naming after it", MOTION_CALL)
        records["after_span"] = cells(port, "after the span moved")
        records["quiet"] = bracket(port, "the same version named again", "")
        return records
    finally:
        port.close()


_ARM = {}


def the_arm():
    if "records" not in _ARM:
        _ARM["records"] = an_arm()
    return _ARM["records"]


class TheKeyCoversWhatMovesTheValueTest(unittest.TestCase):
    """一到四：三扇门各让值变一次、各算一次；一版本只算一次。"""

    def test_every_door_that_moves_the_bytes_moves_the_value_and_costs_one_computation(self):
        records = the_arm()
        problems = key_coverage_problems(records)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T342] A: calls %r; end_frame %r -> %r -> %r; model 0's edit version %r -> %r -> %r"
              % ([records[key]["calls"] for key in ("opening", "edit", "camera", "span", "quiet")],
                 records["after_opening"]["end_frame"], records["after_edit"]["end_frame"],
                 records["after_camera"]["end_frame"],
                 (records["after_opening"]["edit_versions"] or [None])[0],
                 (records["after_edit"]["edit_versions"] or [None])[0],
                 (records["after_camera"]["edit_versions"] or [None])[0]))

    def test_a_doctored_reading_of_those_brackets_is_red(self):
        records = the_arm()
        self.assertEqual(key_coverage_problems(records), [],
                         "the control arm is not green: the counter-proof would spin on nothing")

        stale = dict(records)
        stale["camera"] = dict(records["camera"])
        stale["camera"]["value"] = records["edit"]["value"]
        red = key_coverage_problems(stale)
        self.assertTrue(red, "a camera track that left the digest where it was is still judged as a change the"
                            " digest covers")
        self.assertIn("the camera track", " | ".join(red))
        print("[T342] B: %s" % red[0][:260])

        remembered = dict(records)
        remembered["span"] = dict(records["span"])
        remembered["span"]["calls"] = 0
        red = key_coverage_problems(remembered)
        self.assertTrue(red, "a version the session never answered, answered without computing, is still judged"
                            " as a new version")
        self.assertIn("expected 1", " | ".join(red))
        print("[T342] C: %s" % red[0][:260])


if __name__ == "__main__":
    unittest.main(verbosity=2)
