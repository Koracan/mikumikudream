#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一扇真显示窗口（一条连续走拍的控制端口）与一台无窗口宿主，所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 21：一条让实时范围缩小的编辑之后，谁把游标收进范围。

射程：产品自报的读数（窗口那一拍的答案与它自己的 log、appearance、state 的 frame / start_frame / end_frame、
set_frame 那一句拒绝）、盘上的字节（dump_bones 写下的姿态、render_frame 写下那张图）与窗口进程自己印在 stdout
上的行。判据不读 src/ 下的任何文本，也不取时间。

一条编辑：三帧键（0 / 10 / 20）写在一根骨上，游标站在最后一帧上；删掉最后一帧那条键，实时范围从 [0, 20] 缩到
[0, 10]。之后照样要成立的三件事：

一、窗口那一拍不打印"范围外"那一句：删完之后点一拍，拍子自己的答案与 appearance 都不带那一句，控件手里那一批
   是真的那一帧（实例数不是 0、身份不是空串），窗口进程的 stdout 上也没有那一句。范围那一边的拒绝面没有消失：
   一条点名范围外的 set_frame 仍旧按名拒绝，并且拒绝里写着同一刻 state 报的那两端。
二、state 与那一帧的姿态都答得出：state 的 frame 落在 [start_frame, end_frame] 里，dump_bones 与 render_frame
   都答得出来，而且姿态那几格字节就是 state 点的帧的那几格 —— 同一个问题在删之前问过两遍（0 与 10 各一份参照），
   删完交出来的字节必须与 state 点的那一份逐字节相同。
三、撤销之后与被删之前逐字节相同：姿态与那张图都回到删之前那两枚 sha256，state 的 frame 与编辑数据身份也回到删
   之前那一份。游标不因为这笔编辑而移动（那是这一条判据里唯一一件关于游标的事：撤销之后它还站在原处）。

判不了什么

- 不判"夹到哪一端"：夹到范围的哪一头不是这条判据的事实，它判的是"交出来的字节是它自己点的那一帧的字节"，于是
  换成另一头夹也照样绿（参照两份都取了）。
- 不判 answer 里写着"夹过"的那一格：那是读数，不进判据（票面写明）。
- 不判一拍走没走世界、交接了几次：那是票 08 的 test_420 的范围；这里只判那一拍交出去的那一批是真的。
- 不判窗口控件里的像素：那是截图与视口那一族判据的范围。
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

import tmp_root                                               # noqa: E402
from control_port_support import Port, run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

TMP = tmp_root.tmp_dir("t428-the-range-shrinks-and-the-cursor-stays")

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
#: 样机骨架里的"支点"：三帧键都写在它身上，最后一帧那条就是范围的上端。
BONE = "\u652f\u70b9"
KEYS = (0, 10, 20)
LAST = KEYS[-1]
#: 删掉最后一帧那条键之后范围的上端：这份判据的参照在它上面取一份。
KEPT = 10
#: 产品的出界那一句的样子（拒绝面与"不许打印"共用这一条）。
OUT_OF_RANGE = "is not in [start, end]"
#: 那一批字节的身份那一格的形状（写它的一处是 src/operators/viewport_scene.cpp 的 text()；
#: 读它的只有这一条判据：那一拍交的批是哪一帧、几个实例、几个顶点与索引）。
BATCH_IDENTITY = re.compile(r"^frame:(?P<frame>-?\d+)/start:(?P<start>-?\d+)/preview:(?P<preview>[a-z-]+)"
                            r"/edit:(?P<edit>[0-9a-f]{64})/instances:(?P<instances>\d+)"
                            r"/vertices:(?P<vertices>\d+)/indices:(?P<indices>\d+)$")
LIVE_RANGE = re.compile(r"\[start, end\] = \[(?P<low>-?\d+), (?P<high>-?\d+)\]")
#   画布是调用者的事：render_frame 画在调用者点名的那个像素对上（1280x800 正是票 02 之前无窗口那一跑站着的那一对）。

CALLS = """
import hashlib
import os
import mmdm


def call(operator, **params):
    try:
        answer = mmdm.invoke_operator(operator, **params)
        return {"ok": True, "data": answer.get("data"), "log": answer.get("log") or []}
    except Exception as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "text": str(exc)[:900],
                "log": (held or {}).get("log") if isinstance(held, dict) else None}


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def pose(tag):
    path = __OUT__ % (tag + ".jsonl")
    answer = call("dump_bones", output=path)
    return {"ok": answer["ok"], "text": answer.get("text", ""),
            "sha": sha(path) if answer["ok"] and os.path.isfile(path) else ""}


def picture(tag):
    path = __OUT__ % (tag + ".png")
    answer = call("render_frame", output=path, device="cpu", width=1280, height=800)
    return {"ok": answer["ok"], "text": answer.get("text", ""),
            "sha": sha(path) if answer["ok"] and os.path.isfile(path) else ""}


def cells():
    state = mmdm.invoke_operator("state")["data"]
    #   三份值都在这里：编辑数据那一份（身份）、视图那一份（帧与起止）、编辑史那一份（深、游标、游标站着那一格）。
    return {"frame": state.get("frame"), "start": state.get("start_frame"), "end": state.get("end_frame"),
            "edit": state.get("edit_identity"), "depth": state.get("undo_depth"),
            "cursor": state.get("undo_cursor"), "cell": state.get("history_cell_identity")}


def build(preview):
    call("new_project")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    for frame in __KEYS__:
        call("motion_set_key", bone=__BONE__, frame=frame, translation="0.1,0,0")
    call("set_preview", name=preview)
    call("set_frame", frame=__LAST__)
"""

BYTES_ARM = CALLS + """
build("export")
call("set_frame", frame=0)
zero = {"cells": cells(), "pose": pose("reference-zero")}
call("set_frame", frame=__KEPT__)
kept = {"cells": cells(), "pose": pose("reference-kept")}
call("set_frame", frame=__LAST__)
before = {"cells": cells(), "pose": pose("before"), "picture": picture("before")}
#   删之前先按名推一次检查点：一步就是一层作用域，而这一段要到跑完才收尾 —— 由此这一笔删除才是它自己的一步，
#   下面那一次撤销退的就是它。推完这一格之后重读一次 cells：撤销退回来的游标就是此刻的这一格。
call("push_checkpoint")
before["cells"] = cells()
call("select_key", row="bone:1", frame=__LAST__)
deleted = call("delete_key")
#   删掉末帧那个键之后，末帧已经在活范围之外：那条 set_frame 按名拒绝，游标落在钳到的那一帧上。
#   于是"同一帧还是同一批字节"要按**删之前与删之后都站得住的那一帧**（第 0 帧，这个编辑不碰它）来判；
#   撤销之后范围回来了，末帧又可以站，那一份与删之前的末帧逐字比。
scrub = call("set_frame", frame=__LAST__)
call("set_frame", frame=0)
after = {"cells": cells(), "pose": pose("after"), "picture": picture("after"), "scrub": scrub}
call("push_checkpoint")
call("undo")
call("set_frame", frame=__LAST__)
back = {"cells": cells(), "pose": pose("back"), "picture": picture("back")}
result = {"zero": zero, "kept": kept, "before": before, "deleted": deleted, "after": after, "back": back}
"""

WINDOW_ARM = CALLS + """
build("real-time")
call("switch_physics", on=True)
call("set_frame", frame=__LAST__)
warmed = call("beat_viewport")
warm = {"cells": cells()}
#   与上面那一臂同一个理由：删除与撤销各要一步，就各按名推一次检查点。
call("push_checkpoint")
call("select_key", row="bone:1", frame=__LAST__)
deleted = call("delete_key")
beat = call("beat_viewport")
after = {"beat": beat, "state": call("state"), "appearance": call("appearance"),
         "scrub": call("set_frame", frame=__LAST__)}
call("push_checkpoint")
call("undo")
back = {"cells": cells()}
result = {"warm": warm, "deleted": deleted, "after": after, "back": back}
"""


def script_of(text, prefix):
    body = text.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(BONE))
    body = body.replace("__KEYS__", repr(KEYS)).replace("__LAST__", str(LAST)).replace("__KEPT__", str(KEPT))
    return body.replace("__OUT__", repr(os.path.join(TMP, prefix + "%s")))


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(port, script, what):
    answer = run_code(port, "import mmdm\n" + script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    block = answer.get("result")
    if not isinstance(block, dict):
        raise AssertionError("%s answered no reading: %s" % (what, fold(json.dumps(answer))))
    return block


def short(answer):
    if not isinstance(answer, dict):
        return repr(answer)
    if answer.get("ok") is True:
        return "answered"
    return fold(str(answer.get("text") or ""))


def texts_of(block):
    """这一跑每一个答案自己带出来的字：答案本体、log 与服务印出来的行。"""
    out = []
    for name in ("beat", "state", "appearance"):
        answer = block.get(name)
        if isinstance(answer, dict):
            out.append(str(answer.get("text") or ""))
            out += [str(line) for line in (answer.get("log") or [])]
    out += [str(line) for line in (block.get("lines") or [])]
    return [line for line in out if line.strip()]


def line_problems(label, block):
    """删完之后那一拍与它的读者都不许说出界那一句：窗口那一拍不是"报一句拒绝"的地方。"""
    problems = []
    for text in texts_of(block):
        if OUT_OF_RANGE in text:
            problems.append("%s: an answer of this run carries the out-of-range sentence (%r): after an edit that"
                            " shrinks the live range the session answers at the frame it can stand on, and a"
                            " window's beat is not where a named refusal belongs" % (label, fold(text)[:300]))
    return problems


def batch_problems(label, block):
    """窗口那一拍交出去的那一批是真的那一帧：实例数与身份都在。

    只读那一拍自己的答案。appearance 答的是"版本"（frame / edit_identity / view_key / pose_sha256 /
    physics_advanced），那一批字节的账在 viewport_ledger —— 再拿它们判一遍同一批事实，是同一个事实的第二个
    来源，不是更严。
    """
    beat = block.get("beat") or {}
    state = (block.get("state") or {}).get("data") or {}
    problems = []
    if beat.get("ok") is not True:
        problems.append("%s: the beat after the edit did not answer: %s" % (label, short(beat)))
    data = beat.get("data") or {}
    frame = data.get("frame")
    if isinstance(frame, bool) or not isinstance(frame, int) or frame != state.get("frame"):
        problems.append("%s: the beat handed over the batch of frame %r while the state of that same instant says"
                        " the session stands on %r: the picture and the answer name one frame"
                        % (label, frame, state.get("frame")))
    #   那一批字节的身份是那一格（frame / start / preview / edit / 三个计数）：它是这一拍自己交的答案，
    #   所以"装了一批没有"读它，不读另一个读数里同一件事的第二份。
    identity = str(data.get("picture") or "")
    if not identity.strip():
        problems.append("%s: the batch that beat handed over carries no identity (%r): the frame it was assembled"
                        " for is part of that cell" % (label, data.get("picture")))
        return problems
    counted = BATCH_IDENTITY.search(identity)
    if counted is None:
        problems.append("%s: the batch identity of that beat is not the shape this criterion reads (%r)"
                        % (label, identity[:200]))
        return problems
    instances = int(counted.group("instances"))
    if instances < 1:
        problems.append("%s: the batch that beat handed over carries %r instance(s) and identity %r: a refused"
                        " assembly hands over an empty batch, so these two are how 'the picture is still there'"
                        " reads" % (label, instances, identity[:120]))
    return problems


def refusal_problems(label, block):
    """范围那一边的拒绝面还在：一条点名范围外的 set_frame 照样按名拒绝，拒绝里写着同一刻 state 摆的那两端。"""
    scrub = block.get("scrub") or {}
    state = (block.get("state") or {}).get("data") or {}
    problems = []
    if scrub.get("ok") is not False:
        problems.append("%s: a named set_frame outside the range the edit left behind was accepted: a scrub that"
                        " names a frame the live range does not hold is a named refusal" % (label,))
        return problems
    said = str(scrub.get("text") or "")
    if OUT_OF_RANGE not in said:
        problems.append("%s: the refusal does not carry the out-of-range sentence: %r" % (label, fold(said)[:300]))
    named = LIVE_RANGE.search(said)
    if named is None:
        problems.append("%s: the refusal does not name the two ends of the range it judged: %r"
                        % (label, fold(said)[:300]))
    else:
        low, high = int(named.group("low")), int(named.group("high"))
        if low != state.get("start_frame") or high != state.get("end_frame"):
            problems.append("%s: the refusal names [%d, %d] while the state of that same instant reports [%r, %r]:"
                            " the two are the same live range" % (label, low, high, state.get("start_frame"),
                                                                  state.get("end_frame")))
    return problems


def pose_problems(label, block):
    """state 与那一帧的姿态都答得出，而且是同一帧：交出来的字节就是 state 点的那一帧在删之前交的字节。"""
    after = block.get("after") or {}
    cells = after.get("cells") or {}
    frame, start, end = cells.get("frame"), cells.get("start"), cells.get("end")
    problems = []
    if isinstance(frame, bool) or not isinstance(frame, int):
        problems.append("%s: the state after the edit answers no frame (%r)" % (label, frame))
        return problems
    if not (isinstance(start, int) and isinstance(end, int) and start <= frame <= end):
        problems.append("%s: the state after the edit says the session stands on frame %r, outside the live range"
                        " it reports as [%r, %r]: a read that answers outside the range is the refusal one step"
                        " later" % (label, frame, start, end))
    pose = after.get("pose") or {}
    if pose.get("ok") is not True:
        problems.append("%s: the pose of the frame the session stands on did not answer: %s" % (label, short(pose)))
        return problems
    references = {}
    for name in ("zero", "kept"):
        held = block.get(name) or {}
        references[(held.get("cells") or {}).get("frame")] = held.get("pose") or {}
    if frame not in references:
        problems.append("%s: this run holds no reference dump for frame %r (it holds %s), so 'the bytes are that"
                        " frame's' has nothing to compare with" % (label, frame, sorted(references)))
        return problems
    reference = references[frame]
    if reference.get("ok") is not True or not reference.get("sha"):
        problems.append("%s: the reference dump of frame %r was not written to disk (%s)"
                        % (label, frame, short(reference)))
    elif pose.get("sha") != reference.get("sha"):
        problems.append("%s: the pose handed out at frame %r is not the bytes that same frame answered before the"
                        " edit (%s vs %s): the answer names one frame and hands the bytes of another"
                        % (label, frame, str(pose.get("sha"))[:16], str(reference.get("sha"))[:16]))
    picture = after.get("picture") or {}
    if picture.get("ok") is not True or not picture.get("sha"):
        problems.append("%s: the reproducible picture of that frame was not written: %s" % (label, short(picture)))
    return problems


def undo_problems(label, block):
    """撤销之后与被删之前相同：姿态、那张图与字节，以及三份值各自那一格（值是它、帧是它、史退了一格）。"""
    before = block.get("before") or {}
    back = block.get("back") or {}
    problems = []
    before_cells = before.get("cells") or {}
    back_cells = back.get("cells") or {}
    for name in ("frame", "start", "end", "edit"):
        if before_cells.get(name) != back_cells.get(name):
            problems.append("%s: after the undo the state answers %s=%r where it answered %r before the key was"
                            " deleted" % (label, name, back_cells.get(name), before_cells.get(name)))
    #   编辑史那一份也回到写之前：游标退一格，而它站着的那一格就是手上这一份值。
    if before_cells.get("cursor") is None or back_cells.get("cursor") is None:
        problems.append("%s: one of the two readings carries no undo cursor (%r -> %r): this arm judges the history"
                        " with it" % (label, before_cells.get("cursor"), back_cells.get("cursor")))
    elif int(back_cells["cursor"]) != int(before_cells["cursor"]):
        problems.append("%s: the undo left the history cursor at %r where it stood at %r before the key was deleted"
                        % (label, back_cells["cursor"], before_cells["cursor"]))
    if back_cells.get("edit") != back_cells.get("cell"):
        problems.append("%s: after the undo the value is %r and the cell its cursor names is %r: a value that is not"
                        " its own cell is the one thing this pair exists to name"
                        % (label, str(back_cells.get("edit"))[:16], str(back_cells.get("cell"))[:16]))
    for name in ("pose", "picture"):
        was = (before.get(name) or {}).get("sha")
        now = (back.get(name) or {}).get("sha")
        if not was:
            problems.append("%s: the %s of the frame before the edit was never written to disk (%s)"
                            % (label, name, short(before.get(name))))
        elif now != was:
            problems.append("%s: the undo handed back a %s of %s where the session answered %s before the key was"
                            " deleted: an edit that shrinks the range must not move where the session stands, or the"
                            " undo cannot put the bytes back" % (label, name, str(now)[:16], str(was)[:16]))
    return problems


_BYTES = {}
_WINDOW = {}


def the_bytes_run():
    if "run" in _BYTES:
        return _BYTES["run"]
    os.makedirs(TMP, exist_ok=True)
    host = PortOnAHostWithNoWindow(label="t428-bytes")
    try:
        block = ran(host.port, script_of(BYTES_ARM, "export-"), "the bytes arm")
    finally:
        host.close()
    _BYTES["run"] = block
    return block


def the_window_run():
    if "run" in _WINDOW:
        return _WINDOW["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t428-window", env={"QT_QPA_PLATFORM": "windows"})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        block = ran(window.port, script_of(WINDOW_ARM, "window-"), "the window arm")
        block["lines"] = list(window.lines)
    finally:
        window.close()
    _WINDOW["run"] = block
    return block


class TheWindowBeatAnswersAtTheFrameItCanStandOnTest(unittest.TestCase):
    """①：删掉最后一帧那条键之后，窗口那一拍不打印出界那一句，交出去的是真的那一帧。"""

    @classmethod
    def setUpClass(cls):
        cls.block = the_window_run()

    def test_the_beat_hands_over_the_frame_it_stands_on(self):
        problems = batch_problems("the window after the edit", self.block["after"])
        self.assertEqual(problems, [], "\n".join(problems))
        data = (self.block["after"].get("beat") or {}).get("data") or {}
        print("[T428] the beat after the edit: frame=%r instances=%r identity=%r"
              % (data.get("frame"), data.get("instances"), str(data.get("identity"))[:60]))

    def test_the_window_prints_no_out_of_range_sentence(self):
        problems = line_problems("the window after the edit", self.block["after"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T428] the answers of that beat carry %d line(s) and none of them names the range"
              % len(texts_of(self.block["after"])))

    def test_a_named_scrub_outside_the_range_is_still_refused_by_name(self):
        problems = refusal_problems("the window after the edit", self.block["after"])
        self.assertEqual(problems, [], "\n".join(problems))
        said = (self.block["after"].get("scrub") or {}).get("text")
        print("[T428] set_frame(%d) after the edit: %s" % (LAST, fold(str(said))[:220]))


class TheStateAndThePoseAnswerTogetherTest(unittest.TestCase):
    """②③：state 与那一帧的姿态都答得出、是同一帧，撤销之后与被删之前逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        cls.block = the_bytes_run()

    def test_the_state_and_the_pose_name_the_same_frame(self):
        problems = pose_problems("the session after the edit", self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        cells = (self.block.get("after") or {}).get("cells") or {}
        pose = (self.block.get("after") or {}).get("pose") or {}
        print("[T428] after the edit: frame=%r range=[%r, %r] pose=%s"
              % (cells.get("frame"), cells.get("start"), cells.get("end"), str(pose.get("sha"))[:16]))

    def test_the_undo_hands_back_the_bytes_of_before(self):
        problems = undo_problems("the session after the undo", self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        before = self.block.get("before") or {}
        back = self.block.get("back") or {}
        print("[T428] before the edit pose=%s picture=%s | after the undo pose=%s picture=%s"
              % (str((before.get("pose") or {}).get("sha"))[:16], str((before.get("picture") or {}).get("sha"))[:16],
                 str((back.get("pose") or {}).get("sha"))[:16], str((back.get("picture") or {}).get("sha"))[:16]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只在判据这一侧把读数改坏，每一条都必须红并点名。"""

    def test_a_beat_that_carries_the_range_sentence_is_red(self):
        block = json.loads(json.dumps(the_window_run()))["after"]
        block["appearance"]["log"] = ["[FAIL] appearance: [FAIL] timeline: frame %d %s = [0, %d]"
                                      % (LAST, OUT_OF_RANGE, KEPT)]
        problems = line_problems("a window that prints the sentence", block)
        self.assertTrue(problems, "a beat whose answer carries the out-of-range sentence went green")
        self.assertIn(OUT_OF_RANGE, "\n".join(problems))
        print("[T428] counter-proof (a window that prints the sentence): %s" % problems[0][:280])

    def test_a_batch_with_no_instance_is_red(self):
        block = json.loads(json.dumps(the_window_run()))["after"]
        #   那一批字节的身份是那一格串：把实例数改成 0，"装了一批没有"必须红并点名。
        block["beat"]["data"]["picture"] = re.sub(r"instances:\d+", "instances:0",
                                                  str(block["beat"]["data"].get("picture") or ""))
        problems = batch_problems("a window whose beat handed over an empty batch", block)
        self.assertTrue(problems, "a beat that handed over an empty batch went green")
        self.assertIn("instance", "\n".join(problems))
        print("[T428] counter-proof (an empty batch): %s" % problems[0][:280])

    def test_a_state_frame_outside_the_range_is_red(self):
        block = json.loads(json.dumps(the_bytes_run()))
        block["after"]["cells"]["frame"] = int(block["after"]["cells"]["end"]) + 10
        problems = pose_problems("a session that answers outside its range", block)
        self.assertTrue(problems, "a state that answers a frame outside the live range went green")
        self.assertIn("outside the live range", "\n".join(problems))
        print("[T428] counter-proof (a frame outside the range): %s" % problems[0][:280])

    def test_a_pose_of_another_frame_is_red(self):
        block = json.loads(json.dumps(the_bytes_run()))
        frame = block["after"]["cells"]["frame"]
        other = block["zero"] if (block["zero"].get("cells") or {}).get("frame") != frame else block["kept"]
        block["after"]["pose"]["sha"] = other["pose"]["sha"]
        problems = pose_problems("a session that hands the bytes of another frame", block)
        self.assertTrue(problems, "a pose of another frame went green")
        self.assertIn("not the bytes that same frame answered", "\n".join(problems))
        print("[T428] counter-proof (another frame's bytes): %s" % problems[0][:280])

    def test_an_undo_that_hands_back_other_bytes_is_red(self):
        block = json.loads(json.dumps(the_bytes_run()))
        block["back"]["picture"]["sha"] = "0" * 64
        problems = undo_problems("an undo that put other bytes back", block)
        self.assertTrue(problems, "an undo that handed back other bytes went green")
        self.assertIn("picture", "\n".join(problems))
        print("[T428] counter-proof (an undo with other bytes): %s" % problems[0][:280])


if __name__ == "__main__":
    unittest.main(verbosity=2)
