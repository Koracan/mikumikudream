#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一扇离屏窗口（一条控制端口）与一台无窗口宿主，所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 09: 渲染帧只给可复现的图，诊断读数成形。

射程：产品自报的读数（render_frame 的答案与其 log 里那一行、world_diagnostics 的世界账、
beat_viewport 自己那一格 walked、无窗口宿主上那两条具名拒绝）与它写下的 PNG 的 sha256。

三件事：
一、实时预览下渲染帧与导出预览下同一帧逐字节相同：同一扇窗口、同一对控件像素、同一帧，参照那一张先算
   （导出那一套，世界还是新的），然后切到实时预览、让世界在游标这一帧上真的被推几拍（beat_viewport 的
   walked 一格一格为真），再渲染同一帧——两张 PNG 的 sha256 必须相同。世界被这一条读数拉走：世界账
   rebuilds 涨、hit 为假、stepper_steps 按重放的帧往前走，之后一拍照样把世界往前带（这就是那条被接受的
   代价，不是缺陷）。
二、答案本体里没有键、没有耗时、没有"算没算过"：那几格只在 world_diagnostics 里，render_frame 的答案
   一格都不带。
三、屏幕上那张图的唯一来源仍是截图、且只在界面层：无窗口那一跑里 screenshot 那个名字根本不在（具名拒绝），
   那里要一张可复现的图只有渲染帧；渲染帧缺 --output 时也按名拒绝。

判不了什么：不判耗时上限（elapsed_ms 只报出来，不设界：机器不同）；不判世界内部（接触缓存、睡眠是它的
内部账）；不判"实时预览的拍恰好几拍"（那是票 08 的 test_420，本模块只借它当世界被推过的前提）。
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

import tmp_root                                              # noqa: E402

_TOOLS = os.path.join(ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import hashing  # noqa: E402

from control_port_support import Port, run_code               # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow    # noqa: E402

TMP = tmp_root.tmp_dir("t422-a-render-frame-is-the-reproducible-picture")

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

#: 两个臂画的是同一帧：会话站的那一帧，世界在它上面被推了几拍。
FRAME = 30
#: 实时预览在游标这一帧上真的推几拍：少于这些，"世界被推过"这个前提就不成立。
BEATS = 6

#: 世界账那几格（诊断读数自己的格子）：答案本体一格都不许带。
ACCOUNT_CELLS = ("rebuilds", "snapshot_restores", "replayed_frames", "hit", "stepper_steps", "elapsed_ms")
#: substeps 这个名字在答案本体里是"一帧走几个子步"（会话状态那一格），在诊断读数里是"这一次读走了几步"。两者同名，
#: 于是它按意义判：答案里那一格必须等于状态格自己的那一个数，而且不许等于这一次读的那一个数。
COLLIDING_CELL = "substeps"

RENDER_LINE = re.compile(r"^\[OK\] render_frame: .*sha256=(?P<sha256>[0-9a-f]{64})\b")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer.get("result")


def rendering(path):
    """一次渲染：一条请求只画一张（一次调用恰好一幅），答案、状态格自己那一个 substeps 与那之后的世界账一起交回来。"""
    return ('''
import mmdm

answer = mmdm.invoke_operator("render_frame", output=__PATH__)
result = {"ok": bool(answer.get("ok")), "log": answer.get("log") or [], "data": answer.get("data") or {},
          "state_substeps": mmdm.invoke_operator("state")["data"].get("substeps"),
          "world": mmdm.invoke_operator("world_diagnostics")["data"]}
'''.replace("__PATH__", repr(path)))


def picture_of(arm):
    for line in arm.get("log") or []:
        found = RENDER_LINE.match(line)
        if found is not None:
            return found.group("sha256")
    return ""


def sha256_of_disk(path):
    return hashing.sha256_file(path)


SETUP = '''
import mmdm

def call(operator, **params):
    return mmdm.invoke_operator(operator, **params)

call("new_project")
call("add_model", path=__MODEL__)
call("open_motion", path=__MOTION__)
call("switch_physics", on=True)
call("set_preview", name="export")
call("set_frame", frame=__FRAME__)
result = {"preview": call("state")["data"].get("preview"), "frame": call("state")["data"].get("frame")}
'''.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION)).replace("__FRAME__", str(FRAME))

SET_PREVIEW = '''
import mmdm

result = mmdm.invoke_operator("set_preview", name=__NAME__)["data"]
'''

ONE_BEAT = '''
import mmdm

answer = mmdm.invoke_operator("beat_viewport")
result = {"walked": bool((answer.get("data") or {}).get("walked")),
          "world": mmdm.invoke_operator("world_diagnostics")["data"]}
'''

WORLD = '''
import mmdm

result = mmdm.invoke_operator("world_diagnostics")["data"]
'''

_WALK = {}


def the_walk():
    if "walk" in _WALK:
        return _WALK["walk"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t422-the-picture", env={"QT_QPA_PLATFORM": "offscreen"})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    seen = {}

    def request(code, what):
        return ran(run_code(window.port, "import mmdm\n" + code), what)

    try:
        seen["setup"] = request(SETUP, "the session")
        #   参照那一张：导出那一套，世界还是新的（这一条读数先付它的钱，后面才好比）。
        reference = request(rendering(os.path.join(TMP, "the-export-picture.png")), "the export picture")
        seen["reference_sha256"] = picture_of(reference)
        request(SET_PREVIEW.replace("__NAME__", repr("real-time")), "the live preview")
        seen["walked"] = []
        for _ in range(BEATS):
            beat = request(ONE_BEAT, "one beat of the live preview")
            seen["walked"].append(bool(beat.get("walked")))
        seen["before"] = request(WORLD, "the world before the live picture")
        live = request(rendering(os.path.join(TMP, "the-live-picture.png")), "the live picture")
        seen["live_sha256"] = picture_of(live)
        seen["live_ok"] = bool(live.get("ok"))
        seen["live_body"] = live.get("data") or {}
        seen["state_substeps"] = live.get("state_substeps")
        seen["after"] = live.get("world") or {}
        after_the_beat = request(ONE_BEAT, "one beat after the live picture")
        seen["one_more_walked"] = bool(after_the_beat.get("walked"))
        seen["after_the_beat"] = after_the_beat.get("world") or {}
        print("[T422] the same frame two ways: export %s / live %s (the live preview walked %d beat(s))"
              % (seen["reference_sha256"][:16], seen["live_sha256"][:16], sum(1 for one in seen["walked"] if one)))
        print("[T422] the world account: before the live picture %s; after it %s; after one more beat %s"
              % (json.dumps(seen["before"]), json.dumps(seen["after"]), json.dumps(seen["after_the_beat"])))
    finally:
        window.close()
    _WALK["walk"] = seen
    return seen


WINDOWLESS = '''
import mmdm

def call(operator, **params):
    return mmdm.invoke_operator(operator, **params)

def attempt(operator, **params):
    try:
        answer = call(operator, **params)
        return {"status": "ran", "ok": bool(answer.get("ok")), "log": answer.get("log") or []}
    except Exception as exc:
        return {"status": type(exc).__name__, "log": str(exc)}

result = {
    "model": bool(call("add_model", path=__MODEL__).get("ok")),
    "motion": bool(call("open_motion", path=__MOTION__).get("ok")),
    "physics": bool(call("switch_physics", on=True).get("ok")),
    "preview": bool(call("set_preview", name="export").get("ok")),
    "frame": bool(call("set_frame", frame=__FRAME__).get("ok")),
    "screenshot": attempt("screenshot", path=__SHOT__),
    "screenshot_without_a_path": attempt("screenshot"),
    "render_without_output": attempt("render_frame"),
    "render": attempt("render_frame", output=__PICTURE__),
}
'''.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION)).replace("__FRAME__", str(FRAME)) \
   .replace("__SHOT__", repr(os.path.join(TMP, "the-window.png"))) \
   .replace("__PICTURE__", repr(os.path.join(TMP, "the-picture-with-no-window.png")))

_WINDOWLESS = {}


def the_windowless_run():
    if "run" in _WINDOWLESS:
        return _WINDOWLESS["run"]
    os.makedirs(TMP, exist_ok=True)
    host = PortOnAHostWithNoWindow(label="t422-no-window")
    try:
        block = ran(run_code(host.port, WINDOWLESS), "the windowless run")
    finally:
        host.close()
    _WINDOWLESS["run"] = block or {}
    return _WINDOWLESS["run"]


def is_a_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def number_of(block, name):
    value = (block or {}).get(name) if isinstance(block, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def the_same_picture_problems(label, arm):
    """一（上半）：实时预览下渲染帧与导出预览下同一帧逐字节相同。"""
    reference = arm.get("reference_sha256") or ""
    live = arm.get("live_sha256") or ""
    problems = []
    if not reference or not live:
        return ["%s: one of the two pictures wrote no sha256 at all (export %r / live %r)"
                % (label, reference[:16], live[:16])]
    if live != reference:
        problems.append("%s: the same frame rendered in the live preview (%s) and in the export preview (%s) is not"
                        " the same bytes: a render frame is the reproducible picture and it is computed by the"
                        " export rule even while the live preview is the one this session is in"
                        % (label, live[:16], reference[:16]))
    if not arm.get("live_ok"):
        problems.append("%s: the live preview's render_frame did not answer an ok picture: %s"
                        % (label, fold(json.dumps(arm.get("live_body")))))
    return problems


def the_drag_problems(label, arm):
    """一（下半）：那条读数把世界拉走了，实时预览随后从新位置继续。

    世界账三格：重建一次（从起始帧带预滚重跑）、这一次不是命中、世界一生走的步数按重放的帧往前走；
    之后一拍照样把世界往前带，于是那条实时预览真的接着新位置走。
    """
    problems = []
    before = arm.get("before") or {}
    after = arm.get("after") or {}
    walked = arm.get("walked") or []
    if not walked or not all(walked):
        problems.append("%s: the live preview did not walk the world on %d of %d beat(s) (%r): the premise of this"
                        " criterion is a world the live preview really pushed"
                        % (label, len([one for one in walked if not one]), len(walked), walked))
        return problems
    if number_of(after, "rebuilds") is None or number_of(before, "rebuilds") is None:
        return ["%s: the world diagnostics reading carries no rebuilds cell (%r -> %r)"
                % (label, before, after)]
    rebuilt = number_of(after, "rebuilds") - number_of(before, "rebuilds")
    if rebuilt < 1:
        problems.append("%s: rendering the frame rebuilt the world %d time(s) (%d -> %d): a picture the export rule"
                        " computes and a world the live preview walked are two runs, so the world has to be rebuilt"
                        " from the start frame and replayed to the frame the session stands on"
                        % (label, rebuilt, number_of(before, "rebuilds"), number_of(after, "rebuilds")))
    if after.get("hit") is not False:
        problems.append("%s: the world answered the render as a hit (%r): a world the live preview pushed is not the"
                        " run the export rule asks for" % (label, after.get("hit")))
    #   这一条读数走了几步：重建一次之后的那一趟重放到游标，子步一格是它的钱（steps 那一格是这一份世界自己一生走
    #   的步数，世界被丢掉重建之后它从零算起 —— 它前后两份的差值说的正是"手里这一份换了一份世界"）。
    substeps = number_of(after, "substeps")
    if substeps is None or substeps <= 0:
        problems.append("%s: the render took %r substep(s) (%r): the replay from the start frame to the frame the"
                        " session stands on is what that cell counts" % (label, substeps, after))
    steps = number_of(after, "stepper_steps")
    steps_before = number_of(before, "stepper_steps")
    if steps is None or steps_before is None:
        problems.append("%s: the world diagnostics reading carries no stepper_steps cell (%r -> %r)"
                        % (label, before, after))
    if not arm.get("one_more_walked"):
        problems.append("%s: the beat after the render walked nothing: the live preview does not continue from the"
                        " position the render left the world on" % (label,))
    else:
        after_the_beat = arm.get("after_the_beat") or {}
        moved = number_of(after_the_beat, "stepper_steps")
        if moved is None or steps is None or moved <= steps:
            problems.append("%s: the beat after the render left the world's own step ledger at %r (%r -> %r): it was"
                            " supposed to walk on from the position the render left it on"
                            % (label, moved, steps, moved))
    return problems


def the_answer_problems(label, body, state_substeps, read_substeps):
    """二：答案本体里没有键、没有耗时、没有"算没算过"——这几格只在诊断读数里。"""
    problems = []
    if not isinstance(body, dict) or not body:
        return ["%s: the render_frame answer carried no data block at all: %r" % (label, body)]
    carried = [name for name in ACCOUNT_CELLS if name in body]
    if carried:
        problems.append("%s: the answer body carries %s: the world's account is not part of the answer, it lives in"
                        " the diagnostics reading" % (label, carried))
    if COLLIDING_CELL in body:
        if state_substeps is None or body[COLLIDING_CELL] != state_substeps:
            problems.append("%s: the answer body's %s is %r while the session state's own cell says %r: that name in"
                            " the answer belongs to the state (how many substeps one frame takes), not to this read"
                            % (label, COLLIDING_CELL, body.get(COLLIDING_CELL), state_substeps))
        if read_substeps is not None and body[COLLIDING_CELL] == read_substeps:
            problems.append("%s: the answer body's %s is %r, which is how many steps THIS read took: that is the"
                            " world's account and it belongs to the diagnostics reading"
                            % (label, COLLIDING_CELL, read_substeps))
    return problems


def the_diagnostics_problems(label, arm):
    """二（另一半）：那几格确实在诊断读数里，一格不少。"""
    problems = []
    after = arm.get("after") or {}
    for cell in ACCOUNT_CELLS:
        if cell == "hit":
            if not isinstance(after.get(cell), bool):
                problems.append("%s: the diagnostics reading carries no %s cell (%r)" % (label, cell, after))
        elif not is_a_number(after.get(cell)):
            problems.append("%s: the diagnostics reading carries no %s cell (%r)" % (label, cell, after))
    return problems


def the_windowless_problems(label, block):
    """三：无窗口那一跑里截图不可用（具名拒绝），可复现的那张图只有渲染帧。"""
    problems = []
    for name in ("model", "motion", "physics", "preview", "frame"):
        if block.get(name) is not True:
            raise AssertionError("the windowless host could not even open its session: %s reports %r"
                                 % (name, block.get(name)))
    shot = block.get("screenshot") or {}
    if shot.get("status") == "ran":
        problems.append("%s: screenshot ran on a host with no window (%r): the only source of the picture on the"
                        " screen is the interface layer's own capture, and that host does not link it"
                        % (label, shot))
    elif "screenshot" not in str(shot.get("log") or ""):
        problems.append("%s: the refusal does not name the operator that is not there: %r" % (label, shot))
    nameless = block.get("screenshot_without_a_path") or {}
    if nameless.get("status") != shot.get("status"):
        problems.append("%s: screenshot without a path answered %r while the same name answered %r: an entry that is"
                        " not there cannot answer about its parameters" % (label, nameless.get("status"),
                                                                           shot.get("status")))
    no_output = block.get("render_without_output") or {}
    if no_output.get("status") == "ran":
        problems.append("%s: render_frame without --output answered (%r): a frame that is written nowhere is not a"
                        " frame" % (label, no_output))
    elif "render_frame" not in str(no_output.get("log") or ""):
        problems.append("%s: the refusal of a render with no output does not name it: %r" % (label, no_output))
    render = block.get("render") or {}
    if render.get("status") != "ran" or not render.get("ok"):
        problems.append("%s: the render_frame that is the one picture such a host can get did not answer: %r"
                        % (label, render))
        return problems
    sha = ""
    for line in render.get("log") or []:
        found = RENDER_LINE.match(line)
        if found is not None:
            sha = found.group("sha256")
    path = os.path.join(TMP, "the-picture-with-no-window.png")
    if not sha or not os.path.isfile(path):
        problems.append("%s: the render answered no picture at all (sha256 %r, file there: %r)"
                        % (label, sha or "(none)", os.path.isfile(path)))
    elif sha256_of_disk(path) != sha:
        problems.append("%s: the bytes on disk (%s) are not the ones the answer named (%s)"
                        % (label, sha256_of_disk(path)[:16], sha[:16]))
    return problems


class ARenderFrameIsTheReproduciblePictureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.walk = the_walk()

    def test_the_same_frame_is_the_same_bytes_in_both_previews(self):
        problems = the_same_picture_problems("the same frame", self.walk)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_render_pulls_the_world_away_and_the_preview_carries_on_from_there(self):
        problems = the_drag_problems("the live preview", self.walk)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_answer_carries_no_account_and_the_diagnostics_carry_all_of_it(self):
        problems = the_answer_problems("the render frame", self.walk.get("live_body"),
                                       self.walk.get("state_substeps"),
                                       number_of(self.walk.get("after"), "substeps"))
        self.assertEqual(problems, [], "\n".join(problems))
        problems = the_diagnostics_problems("the diagnostics reading", self.walk)
        self.assertEqual(problems, [], "\n".join(problems))


class AHostWithNoWindowHasNoScreenshotTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.block = the_windowless_run()

    def test_the_screenshot_is_refused_by_name_and_the_render_still_answers(self):
        problems = the_windowless_problems("the host with no window", self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T422] the host with no window: screenshot -> %r; render_frame without --output -> %r;"
              " the render_frame that answered -> %s"
              % (str((self.block.get("screenshot") or {}).get("log"))[:120],
                 str((self.block.get("render_without_output") or {}).get("log"))[:120],
                 str([line[:110] for line in ((self.block.get("render") or {}).get("log") or [])
                      if line.startswith("[OK] render_frame")])[:160]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，每一条都必须红并点名。"""

    def setUp(self):
        self.assertFalse(the_same_picture_problems("the same frame", the_walk())
                         or the_drag_problems("the live preview", the_walk()),
                         "the control arm is not green: %r"
                         % (the_same_picture_problems("the same frame", the_walk())
                            + the_drag_problems("the live preview", the_walk()),))

    def test_a_live_picture_that_is_another_picture_is_red(self):
        arm = dict(the_walk())
        arm["live_sha256"] = "0" * 64
        red = the_same_picture_problems("the same frame", arm)
        self.assertTrue(red, "a live preview picture that is not the export one was accepted as the same bytes")
        self.assertIn("export rule", " | ".join(red))
        print("[T422] counter-proof arm (a live picture that is some other picture): red as it must be -- %s"
              % red[0][:400])

    def test_a_render_that_left_the_world_alone_is_red(self):
        arm = dict(the_walk())
        arm["after"] = dict(arm["after"])
        arm["after"]["rebuilds"] = (arm["before"] or {}).get("rebuilds")
        red = the_drag_problems("the live preview", arm)
        self.assertTrue(red, "a render that did not rebuild the world was accepted as one that pulled it away")
        self.assertIn("rebuilt the world", " | ".join(red))
        arm = dict(the_walk())
        arm["one_more_walked"] = False
        red = the_drag_problems("the live preview", arm)
        self.assertTrue(red, "a preview that walked nothing after the render was accepted as carrying on")
        self.assertIn("does not continue", " | ".join(red))
        print("[T422] counter-proof arms (a render that left the world alone / a preview that stopped): red as it"
              " must be -- %s" % red[0][:400])

    def test_an_answer_that_carries_the_account_is_red(self):
        body = dict(the_walk().get("live_body") or {})
        body["hit"] = True
        body["elapsed_ms"] = 1.5
        red = the_answer_problems("the render frame", body, the_walk().get("state_substeps"),
                                  number_of(the_walk().get("after"), "substeps"))
        self.assertTrue(red, "an answer body that carries the world's account was accepted as an answer")
        self.assertIn("hit", " | ".join(red))
        print("[T422] counter-proof arm (an answer that carries the account): red as it must be -- %s" % red[0][:400])


if __name__ == "__main__":
    unittest.main(verbosity=2)
