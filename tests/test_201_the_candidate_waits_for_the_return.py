#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次 python 脚本跑完整串），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""候选姿态等的是回车：松手不落笔、清空口是切帧 / 切模型 / 撤销 / Esc，切换选择不清空。

判的都是产品自报的读数：会话状态那份机读答案（undo_depth / undo_cursor / dirty / gesture_bones /
selected_bone）、行模型里的键帧、pixel_of 读的世界位置，以及探针那一行状态栏读数（[STATUS] 的 statusbar）。
一次窗口进程走完整串，每一条都是同一个会话内的前后差，不与任何存盘基线比。

一、拖一根骨、松手：零条键、零条撤销项、工程不变脏；候选姿态在机读状态那一格里看得见（身份 = 骨的名字），
   而那一格里没有帧。
二、状态行说此刻有几根骨握着候选姿态（candidate_poses=1）；候选那句散文与这一次拖拽动了几根骨那一句都不在
   状态行里；切模型清空候选之后那一格回到 0。
三、切换选择不清空：点另一根骨、点空白取消选择之后，候选姿态仍在，之前挪好的值也没丢。
四、同一根骨再拖一次是接着候选继续挪，不是回到上一次松手前的值。
五、回车：恰好一条撤销项，画面停在用户摆出来的姿态上，候选姿态清空。
六、Esc：候选丢弃，画面回到键上的姿态，撤销栈深度不动。
七、切帧清空候选；撤销清空候选；切模型清空候选。
八、一条握着的手势不许开播：具名拒绝（判词点名握着的那根骨），手势与撤销栈都不动；丢掉手势之后 Esc 走
   它自己那一条路。（播放中回车被具名拒绝，判在 test_276。）

判不了的：候选姿态进不进工程文件、导出里看不看得见（那是导出那几条判据的射程；这里判的是"它不是一次
编辑"那三格：不脏、不涨撤销栈、清空口正确）。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from door_support import door  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t201-candidate-waits-for-the-return")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#   切模型那一条要另一份模型：另一棵骨架，所以另一份会话。
OTHER_MODEL = os.path.join(FIXTURES, "append-chain.pmx")

BONE = 1
CHILD = 2
DRAG_PIXELS = 40.0
NEXT_PIXELS = 20.0
EMPTY_PIXEL = (10.0, 10.0)
FRAME = 0
OTHER_FRAME = 3
MARK = "T201 "
STATUS = re.compile(r"^\[STATUS\] window op \d+ .*?statusbar=(?P<bar>.*)$")

SCRIPT = r'''
import json
import mmdm
MODEL = @MODEL@
MOTION = @MOTION@
OTHER_MODEL = @OTHER@


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get('data')
    return data if isinstance(data, dict) else {}


def emit(tag, **cells):
    print("T201 " + tag + " " + json.dumps(cells, sort_keys=True))


def st():
    cells = named('state')
    return {"undo_depth": cells.get('undo_depth'),
            "undo_cursor": cells.get('undo_cursor'),
            "dirty": cells.get('dirty'),
            "frame": cells.get('frame'),
            "selected_bone": cells.get('selected_bone'),
            "gesture_bones": cells.get('gesture_bones')}


def world(bone):
    read = named('pixel_of', bone=bone)
    return [read.get('world_x'), read.get('world_y'), read.get('world_z')]


def pixel(bone):
    read = named('pixel_of', bone=bone)
    return float(read.get('pixel_x')), float(read.get('pixel_y'))


def keys(bone):
    model = named('row_model')
    wanted = "bone:%d" % bone
    for row in model.get('rows') or []:
        if row.get('identity') == wanted:
            return row.get('key_frames')
    return None


def drag(dx):
    x, y = pixel(@BONE@)
    named('gizmo_mouse', phase='press', x=x, y=y)
    named('gizmo_mouse', phase='move', x=x + dx, y=y)
    named('gizmo_mouse', phase='release', x=x + dx, y=y)


for _name, _params in DOOR:
    named(_name, **_params)
named('set_preview', name='export')
named('set_frame', frame=@FRAME@)
named('select_bone', index=@BONE@)
emit("opened", keys=keys(@BONE@), **st())

drag(@DRAG@)
emit("held", child=world(@CHILD@), keys=keys(@BONE@), **st())

named('select_bone', index=@CHILD@)
emit("reselect", child=world(@CHILD@), **st())

named('gizmo_mouse', phase='press', x=@EMPTY_X@, y=@EMPTY_Y@)
emit("clicked-empty", child=world(@CHILD@), **st())

named('select_bone', index=@BONE@)
before = world(@CHILD@)
drag(@NEXT@)
emit("continued", before=before, after=world(@CHILD@), **st())

before = world(@CHILD@)
named('viewport_key', key='return')
emit("written", same_pose=(world(@CHILD@) == before), child=world(@CHILD@), keys=keys(@BONE@), **st())

drag(@NEXT@)
held = world(@CHILD@)
named('viewport_key', key='escape')
emit("dropped", held=held, child=world(@CHILD@), **st())

drag(@NEXT@)
named('set_frame', frame=@OTHER_FRAME@)
emit("frame-changed", **st())

named('set_frame', frame=@FRAME@)
drag(@NEXT@)
held = st()
named('undo')
emit("undone", held=held, **st())

drag(@NEXT@)
held_before_play = st()
try:
    answer = mmdm.invoke_operator('play_pause')
    emit("play-held", ok=True, said="", **held_before_play)
except BaseException as exc:
    emit("play-held", ok=False, said=str(exc).replace(chr(10), " "), **held_before_play)
emit("playing-after", **st())
named('viewport_key', key='escape')
emit("playing-stopped", **st())

drag(@NEXT@)
held = st()
named('add_model', path=OTHER_MODEL)
emit("other-model", held=held, **st())
'''

SCRIPT_VALUES = (
    ("DOOR", repr(tuple(door(MODEL, MOTION)))),
    ("@MODEL@", repr(MODEL)),
    ("@MOTION@", repr(MOTION)),
    ("@OTHER@", repr(OTHER_MODEL)),
    ("@BONE@", str(BONE)),
    ("@CHILD@", str(CHILD)),
    ("@FRAME@", str(FRAME)),
    ("@OTHER_FRAME@", str(OTHER_FRAME)),
    ("@DRAG@", repr(DRAG_PIXELS)),
    ("@NEXT@", repr(NEXT_PIXELS)),
    ("@EMPTY_X@", repr(EMPTY_PIXEL[0])),
    ("@EMPTY_Y@", repr(EMPTY_PIXEL[1])),
)


def script_text():
    text = SCRIPT
    for name, value in SCRIPT_VALUES:
        text = text.replace(name, value)
    return text


def run_the_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "candidate-waits.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    argv = [environment.exe, "python", "--profile", "none", "--script", path]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def same(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return all(abs(float(a) - float(b)) <= tolerance for a, b in zip(before, after))


def moved(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return any(abs(float(a) - float(b)) > tolerance for a, b in zip(before, after))


def lines_of(blob):
    out = {}
    for raw in (blob or "").splitlines():
        if not raw.startswith(MARK):
            continue
        tag, _, payload = raw[len(MARK):].partition(" ")
        try:
            out[tag] = json.loads(payload)
        except ValueError:
            raise AssertionError("the script's own line for %r does not parse: %r" % (tag, raw))
    return out


def status_lines(blob):
    bars = []
    for raw in (blob or "").splitlines():
        match = STATUS.match(raw)
        if match is not None:
            bars.append(match.group("bar"))
    return bars


def number(cells, cell):
    value = cells.get(cell)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("the reading %r carries no integer in %r: %r" % (cell, sorted(cells), cells))
    return value


def holding(cells):
    value = cells.get("gesture_bones")
    if not isinstance(value, list):
        raise AssertionError("the reading 'gesture_bones' is not a list in %r: %r" % (sorted(cells), cells))
    return value


class TheCandidatePoseWaitsForTheReturn(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window()
        cls.blob = text_of(cls.proc)
        cls.cells = lines_of(cls.blob)
        cls.status = status_lines(cls.blob)
        wanted = ("opened", "held", "reselect", "clicked-empty", "continued", "written", "dropped",
                  "frame-changed", "undone", "play-held", "playing-after", "playing-stopped", "other-model")
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-4000:]))
        if not cls.status:
            raise AssertionError("the probe printed no [STATUS] line at all:\n%s" % cls.blob[-4000:])

    # 一、松手不落笔
    def test_A_a_release_writes_nothing_and_the_candidate_is_visible_in_the_state_cell(self):
        self.assertEqual(self.proc.returncode, 0, self.blob[-4000:])
        opened = self.cells["opened"]
        held = self.cells["held"]
        self.assertEqual(holding(opened), [], "the session already held a candidate pose before anything was dragged")
        self.assertEqual(holding(held), ["支点"],
                         "the release left no candidate pose in the state cell (gesture_bones %r)"
                         % (held.get("gesture_bones"),))
        self.assertEqual(number(held, "undo_depth"), number(opened, "undo_depth"),
                         "the release put something on the undo stack (%r -> %r)"
                         % (opened.get("undo_depth"), held.get("undo_depth")))
        self.assertEqual(number(held, "undo_cursor"), number(opened, "undo_cursor"),
                         "the release moved the undo cursor")
        self.assertEqual(held.get("dirty"), opened.get("dirty"),
                         "the candidate pose moved the dirtiness of the session (%r -> %r): it is not an edit"
                         % (opened.get("dirty"), held.get("dirty")))
        self.assertIsInstance(held.get("keys"), list, held)
        self.assertEqual(held["keys"], opened["keys"],
                         "the release wrote a key: the row's key frames went %r -> %r"
                         % (opened.get("keys"), held.get("keys")))
        print("[t201] A: gesture_bones %r after the release, undo %r, dirty %r, keys %r"
              % (held.get("gesture_bones"), held.get("undo_depth"), held.get("dirty"), held.get("keys")))

    # 二、状态行那一格说握着候选的骨数，不说散文
    #   拒绝那一条带的是判词（"failed: …"，它要点名挡在路上的东西，票 06 开播那一条就是如此），不是状态格；
    #   这一臂判的是状态格那一半：它只说数，不复述散文。
    def test_B_the_status_line_says_how_many_candidates_are_held_and_never_the_prose(self):
        with_candidate = [bar for bar in self.status if "candidate_poses=1" in bar]
        self.assertTrue(with_candidate,
                        "not one status line says candidate_poses=1 while the session holds a candidate pose:"
                        " %r" % (self.status[-3:],))
        cells = [bar for bar in self.status if not bar.startswith("failed:")]
        prose = [bar for bar in cells
                 if any(sentence in bar for sentence in
                        ("candidate pose", "Return writes it", "waits to be keyed", "this drag moved",
                         "this drag moves"))]
        self.assertEqual(prose, [],
                         "a status line still carries the candidate or the drag prose: %r" % (prose[:2],))
        self.assertIn("candidate_poses=0", self.status[-1],
                      "the last thing the window did (opening another model) does not say the candidate is gone:"
                      " %r" % (self.status[-1],))
        print("[t201] B: the status line with a candidate ends with %r" % (with_candidate[0][-110:],))

    # 三、切换选择不清空
    def test_C_changing_the_selection_keeps_the_candidate_and_the_values(self):
        held = self.cells["held"]
        reselect = self.cells["reselect"]
        self.assertEqual(number(reselect, "selected_bone"), CHILD,
                         "the structure view selection did not move to the other bone (%r)"
                         % (reselect.get("selected_bone"),))
        self.assertEqual(holding(reselect), ["支点"],
                         "pointing at another bone dropped the candidate pose (%r)"
                         % (reselect.get("gesture_bones"),))
        self.assertTrue(same(held["child"], reselect["child"]),
                        "the candidate's value was lost when the selection changed (child %r -> %r)"
                        % (held["child"], reselect["child"]))
        clicked = self.cells["clicked-empty"]
        self.assertEqual(number(clicked, "selected_bone"), -1,
                         "a press on empty pixels left a bone selected (%r)" % (clicked.get("selected_bone"),))
        self.assertEqual(holding(clicked), ["支点"],
                         "clicking empty space dropped the candidate pose (%r)" % (clicked.get("gesture_bones"),))
        self.assertTrue(same(held["child"], clicked["child"]),
                        "the candidate's value was lost when the selection was cleared (child %r -> %r)"
                        % (held["child"], clicked["child"]))
        print("[t201] C: after reselect and after clicking empty space gesture_bones stayed %r (child %r)"
              % (clicked.get("gesture_bones"), clicked["child"]))

    # 四、同一根骨再拖一次是接着候选继续挪
    def test_D_dragging_the_same_bone_again_continues_the_candidate(self):
        clicked = self.cells["clicked-empty"]
        continued = self.cells["continued"]
        self.assertEqual(holding(continued), ["支点"], continued)
        self.assertTrue(moved(clicked["child"], continued["after"]),
                        "the second drag of the same bone did not move it at all (child %r -> %r)"
                        % (clicked["child"], continued["after"]))
        self.assertFalse(same(continued["before"], continued["after"]),
                         "the second drag snapped back to the pose before the first release (child %r -> %r)"
                         % (continued["before"], continued["after"]))
        self.assertEqual(number(continued, "undo_depth"), number(clicked, "undo_depth"),
                         "the second drag put something on the undo stack")
        print("[t201] D: the second drag moved the child %r -> %r" % (continued["before"], continued["after"]))

    # 五、回车落笔
    def test_E_the_return_writes_exactly_one_entry_and_the_picture_stays(self):
        continued = self.cells["continued"]
        written = self.cells["written"]
        self.assertEqual(number(written, "undo_cursor"), number(continued, "undo_cursor") + 1,
                         "the Return did not land exactly one undo entry (cursor %r -> %r)"
                         % (continued.get("undo_cursor"), written.get("undo_cursor")))
        self.assertIs(written.get("same_pose"), True,
                      "the picture moved under the Return: the key written is not the pose you were looking at"
                      " (%r)" % (written,))
        self.assertEqual(holding(written), [],
                         "the Return left the candidate pose in the session (%r): what was written is gone"
                         % (written.get("gesture_bones"),))
        self.assertEqual(written.get("dirty"), True,
                         "the Return wrote a key and the project is still clean")
        self.assertIsInstance(written.get("keys"), list, written)
        self.assertIn(FRAME, written["keys"],
                      "the key did not land on the frame the session stood on: the row's key frames are %r"
                      % (written.get("keys"),))
        print("[t201] E: the Return left undo cursor %r and the row's keys %r"
              % (written.get("undo_cursor"), written.get("keys")))

    # 六、Esc 丢弃
    def test_F_escape_drops_the_candidate_and_puts_the_pose_back(self):
        dropped = self.cells["dropped"]
        written = self.cells["written"]
        self.assertTrue(moved(written["child"], dropped["held"]),
                        "the drag before the Esc did not move the child bone at all (%r -> %r): this arm judges"
                        " nothing" % (written["child"], dropped["held"]))
        self.assertTrue(same(written["child"], dropped["child"]),
                        "after the Esc the picture is not back on the pose the keys put there (%r -> %r)"
                        % (written["child"], dropped["child"]))
        self.assertEqual(holding(dropped), [],
                         "Esc left the candidate pose in the session (%r)" % (dropped.get("gesture_bones"),))
        self.assertEqual(number(dropped, "undo_depth"), number(written, "undo_depth"),
                         "Esc moved the undo stack (%r -> %r)"
                         % (written.get("undo_depth"), dropped.get("undo_depth")))
        self.assertEqual(number(dropped, "undo_cursor"), number(written, "undo_cursor"),
                         "Esc moved the undo cursor (%r -> %r)"
                         % (written.get("undo_cursor"), dropped.get("undo_cursor")))
        print("[t201] F: Esc left the child at %r, gesture_bones %r"
              % (dropped.get("child"), dropped.get("gesture_bones")))

    # 七、切帧 / 撤销 / 切模型清空
    def test_G_the_frame_the_undo_and_the_model_each_take_the_candidate_away(self):
        frame = self.cells["frame-changed"]
        self.assertEqual(holding(frame), [],
                         "a frame change kept the candidate pose (gesture_bones %r): a candidate belongs to the"
                         " frame it was made on" % (frame.get("gesture_bones"),))
        undone = self.cells["undone"]
        self.assertEqual(holding(undone.get("held") or {}), ["支点"],
                         "this arm did not hold a candidate pose before the undo (%r)" % (undone.get("held"),))
        self.assertEqual(holding(undone), [],
                         "an undo kept the candidate pose (gesture_bones %r)" % (undone.get("gesture_bones"),))
        other = self.cells["other-model"]
        self.assertEqual(holding(other.get("held") or {}), ["支点"],
                         "this arm did not hold a candidate pose before the model change (%r)"
                         % (other.get("held"),))
        self.assertEqual(holding(other), [],
                         "opening another model kept the candidate pose (gesture_bones %r)"
                         % (other.get("gesture_bones"),))
        print("[t201] G: a frame change, an undo and another model all took the candidate away")

    # 八、握着的手势不许开播
    def test_H_a_held_gesture_refuses_the_playback_by_name(self):
        play = self.cells["play-held"]
        after = self.cells["playing-after"]
        stopped = self.cells["playing-stopped"]
        self.assertEqual(holding(play), ["支点"], "the drag before the playback held no candidate pose")
        self.assertIs(play.get("ok"), False, "the playback STARTED on top of a held gesture: %r" % (play,))
        said = str(play.get("said") or "")
        self.assertIn("the playback cannot start", said, "the refusal does not name what it refused: %r" % (said,))
        self.assertIn("支点", said, "the refusal does not name the bone the gesture holds: %r" % (said,))
        self.assertEqual(holding(after), ["支点"],
                         "the refused playback took the candidate pose away (%r)" % (after.get("gesture_bones"),))
        self.assertEqual(number(after, "undo_depth"), number(play, "undo_depth"),
                         "the refused playback moved the undo stack (%r -> %r)"
                         % (play.get("undo_depth"), after.get("undo_depth")))
        self.assertEqual(number(after, "undo_cursor"), number(play, "undo_cursor"),
                         "the refused playback moved the undo cursor")
        self.assertEqual(holding(stopped), [],
                         "the Esc after the refused playback left the candidate pose in the session")
        print("[t201] H: the playback on a held gesture said %r" % (said[:160],))


if __name__ == "__main__":
    unittest.main()
