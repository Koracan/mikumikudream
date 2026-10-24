#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一次真窗口的脚本跑一个 profile，一次控制端口的窗口），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""拖动 = 一拍：一个显示帧就是一次求值、一次蒙皮、一次交接，落笔只在松手那一下。

判的都是产品自报的读数，同一次跑内两臂之差，不与任何存盘基线比：

一、画面跟着拖动走：真窗口那一跑里，每个拖动帧之后上传账多一条记录（uploads 涨 1），被拖骨的子骨世界位置
   在拖动中变了（pixel_of 读的那三格），而松手之后读到的子骨位置就是最后一个拖动帧的样子（写下去的那个键
   复现了你看见的）。
二、覆盖只喂给求值：拖动中读子骨的世界位置会变，而编辑数据（撤销栈深度）一动不动。
三、撤销栈：拖动中不变，松手恰一条，取消零条；写回缝在一次手势里只被调用一次。
四、松手才落笔：那一次手势里重放与整模型摘要各恰好一次（phases 的 evaluation_replay 那一格在拖动帧是 0、
   在松手那一拍涨；整模型摘要就在那一格里算）。
五、一次编辑不再新建第二份装配：每一拍的上传账读数里 skin_count 是 1，不是 2（控制端口那一侧装配那一格
   的调用次数不在这里判：同一段脚本两次跑出 1 与 4，那是控制端口的异步，不是产品的那一拍）。
六、物理驱动的骨：同一个脚本、两份 profile，物理下的那根骨松手被点名拒绝（什么都没写），关掉物理之后同一条
   手势写得下去 —— 拒绝来自物理，不是来自那根骨。
七、两臂对照：导出预览下拖动帧不推世界、不重放（world_frame 停在那一帧、evaluation_replay 是 0）；实时预览
   下拖动开着的时候常驻拍照走（那一格在拖动期间还在涨），而拖动帧自己不推世界。这是两份预览各自的定义。
八、一边播放一边拖（票 04 报上来的那一格）：实时预览下播放开着、拖动还握着走过三拍 —— 每一拍只推一格游标，
   那一格推完、指针事件还没到时覆盖还握着（gesture_bone 仍是那根骨）、撤销栈不涨、子骨的世界位置逐拍跟着
   拖动走；松手恰一条撤销项，键落在松手时站的那一帧上（不是按下那一帧），松手后子骨的位置就是最后一拍
   看见的那一份。

判不了的：拖动跟随的帧率与落后（那些只进 mise run bench，绝对读数只记不判）；覆盖进不进工程文件、导出里看不
看得见（那是导出那几条判据的射程）；属性面板数值输入那条路不在这一票里。

跑过的注入（各改一处、重编、跑本模块，跑完改回去）：

* 取消那一下不再把这一帧照着编辑数据再算一遍 ⇒ "取消把姿态放回去"那一条红（子骨停在候选姿态上：
  [0.3, 0.7, 0] -> [3.29856133, -7.39829159, -0.812540054]）。
* 拖动帧绕开"世界就站在这一帧"的近路、每帧都去读 ⇒ "画面跟着拖动走"那一条红（子骨一动不动：候选姿态
  没进这一帧的求值）。
* 把"这一格是节拍走的、不是用户点的另一帧"那一条判断去掉（换帧一律清空覆盖）⇒ 第八条红：第一拍之后
  gesture_bone 变成 -1（覆盖被节拍收走），指针那一格被当作换了帧而作废。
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
from test_92_control_port import Port  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t192-drag-is-a-beat")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#   这台样机：0 全ての親 / 1 支点 / 2 棒 / 3 先端。1 是被拖的那根，2 是它的子骨，而 2 带刚体（物理驱动的骨）。
BONE = 1
CHILD = 2
PHYSICS_BONE = 2
#   拖拽那一臂要一个手柄像素，而 pixel_of 读的是"请求里那一帧"：判据先把游标停在起始帧上，于是那一格
#   与游标指的是同一帧（指针按下之后，指针入口自己把帧落到游标上）。
DRAG_FRAME = 0
#   物理那根骨只在世界走到第 5 帧才由物理写回姿态，所以拒绝那一条判据把游标停在那里。
PHYSICS_FRAME = 5
#   一遍播放一遍拖：从第 0 帧起拖着不动，播放开着推三拍（第 1 / 2 / 3 帧），松手落在第 3 帧上。
RIDE_FRAME = 0
RIDE_BEATS = 3
FIRST_PIXELS = 20.0
SECOND_PIXELS = 40.0
#   G 起的那条模态拖拽从最近一次指针所在的像素（0,0，从没被移动过）起算，所以这两个像素给出一条真的位移。
MODAL_PIXEL = (140.0, 380.0)

MARK = "T192 "
REPLAY_PHASE = "evaluation_replay"
ASSEMBLY_PHASE = "viewport_assembly"
RESIDENT_PHASE = "real_time_world_advance"
CALLS = "calls"

#   脚本里的一次读法一行 JSON：判据读的是算子的 data（产品自报的那几格），不是任何一句话。
WORLD_SCRIPT = r'''
import json
import mmdm

def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get('data')
    return data if isinstance(data, dict) else {}

def line(tag, **cells):
    print("T192 " + tag + " " + json.dumps(cells, sort_keys=True))

def world(bone):
    read = named('pixel_of', bone=bone)
    return [read.get('world_x'), read.get('world_y'), read.get('world_z')]

def pixel(bone):
    read = named('pixel_of', bone=bone)
    return read.get('pixel_x'), read.get('pixel_y')

def ledger():
    cells = named('viewport_ledger')
    return {"uploads": cells.get('uploads'),
            "skin_count": cells.get('skin_count'),
            "uploaded_vertex_bytes": cells.get('uploaded_vertex_bytes')}

def state():
    cells = named('state')
    return {"undo_depth": cells.get('undo_depth'),
            "frame": cells.get('frame'),
            "world_frame": cells.get('world_frame'),
            "preview": cells.get('preview'),
            "profile": cells.get('profile'),
            "gesture_bone": cells.get('gesture_bone')}

def keys(bone):
    """那一根骨在行模型里的键帧（行身份 bone:<index>）；行不在就是 None。"""
    model = named('row_model')
    wanted = "bone:%d" % bone
    for row in model.get('rows') or []:
        if row.get('identity') == wanted:
            return row.get('key_frames')
    return None

def drag_frame(x, y):
    """拖动的一个显示帧：True = 产品收下了这一格（被拒绝也是读数，不是这一跑的意外）。"""
    try:
        return bool(mmdm.invoke_operator('gizmo_mouse', phase='move', x=x, y=y).get('ok'))
    except Exception:
        return False

def returned():
    """模态拖拽的松手（回车那一下）：True = 产品收下了这一下。"""
    try:
        return bool(mmdm.invoke_operator('viewport_key', key='return').get('ok'))
    except Exception:
        return False

def played(ticks):
    """一次播放：widget 走 ticks 拍，答案自己报它站在哪一帧、会话站在哪一帧。"""
    answer = mmdm.invoke_operator('play', ticks=ticks)
    data = answer.get('data')
    cells = data if isinstance(data, dict) else {}
    return {"ok": answer.get('ok'), "ticks": cells.get('ticks'),
            "widget_frame": cells.get('widget_frame'), "session_frame": cells.get('session_frame')}

named('open_model', path=MODEL_PATH)
named('open_motion', path=MOTION_PATH)
named('set_preview', name='export')
named('set_frame', frame=DRAG_NUMBER)
named('select_bone', index=BONE_INDEX)
line("opened", **state())
line("opened-ledger", **ledger())

line("cancel-before", child=world(CHILD), **state())
named('viewport_key', key='g')
named('gizmo_mouse', phase='move', x=MODAL_X, y=MODAL_Y)
line("cancel-during", child=world(CHILD), **state())
named('viewport_key', key='escape')
line("cancel-after", child=world(CHILD), **state(), **ledger())

px, py = pixel(BONE_INDEX)
line("drag-before", child=world(CHILD), **state(), **ledger())
named('gizmo_mouse', phase='press', x=px, y=py)
named('gizmo_mouse', phase='move', x=px + FIRST_PIXELS, y=py)
line("drag-frame-1", child=world(CHILD), **state(), **ledger())
named('gizmo_mouse', phase='move', x=px + SECOND_PIXELS, y=py)
line("drag-frame-2", child=world(CHILD), **state(), **ledger())
named('gizmo_mouse', phase='release', x=px + SECOND_PIXELS, y=py)
line("drag-after", child=world(CHILD), **state(), **ledger())

named('set_frame', frame=PHYSICS_NUMBER)
named('select_bone', index=PHYSICS_INDEX)
line("physics-before", **state(), **ledger())
named('viewport_key', key='g')
named('gizmo_mouse', phase='move', x=MODAL_X + FIRST_PIXELS, y=MODAL_Y)
line("physics-during", **state())
try:
    refused = not mmdm.invoke_operator('viewport_key', key='return').get('ok')
except Exception:
    refused = True
line("physics-after", refused=refused, **state(), **ledger())

#   一遍播放一遍拖（票 04 报上来的那一格）：播放开着的时候覆盖不被丢掉，画面每拍跟着拖动走，
#   松手只写一次键、写在你松手时站的那一帧上。
#   这里用模态拖拽（G / 回车）：它按在游标那一帧上，于是这一格的读数不必先读像素（读像素会把会话落到
#   gizmo 上一处按过的帧上，那是 test_144 自己的口径）；拖动本身是同一处 move / release / 覆盖。
named('set_preview', name='real-time')
named('set_frame', frame=RIDE_NUMBER)
named('select_bone', index=BONE_INDEX)
line("ride-before", keys=keys(BONE_INDEX), **state())
named('viewport_key', key='g')
dragged = drag_frame(RIDE_X, RIDE_Y)
line("ride-held", dragged=dragged, child=world(CHILD), keys=keys(BONE_INDEX), **state())
for beat in RIDE_FRAMES:
    #   一拍只推一格游标：这一拍里没有任何指针事件，所以"覆盖还在"只能是节拍没把它收走。
    answer = played(1)
    walked = state()
    #   拖动还握着：这一格上的一条拖动帧（同一个像素，所以子骨的变化只能来自帧）。
    dragged = drag_frame(RIDE_X, RIDE_Y)
    line("ride-beat-%d" % beat, walked=walked, playing=answer, dragged=dragged, child=world(CHILD),
         keys=keys(BONE_INDEX), **state())
line("ride-after", return_ok=returned(), keys=keys(BONE_INDEX), **state())
line("ride-after-child", child=world(CHILD), **state())
'''

WORLD_VALUES = (
    ("MODEL_PATH", repr(MODEL)),
    ("MOTION_PATH", repr(MOTION)),
    ("DRAG_NUMBER", str(DRAG_FRAME)),
    ("RIDE_NUMBER", str(RIDE_FRAME)),
    ("RIDE_FRAMES", repr(tuple(range(1, RIDE_BEATS + 1)))),
    ("RIDE_X", repr(MODAL_PIXEL[0] + SECOND_PIXELS)),
    ("RIDE_Y", repr(MODAL_PIXEL[1])),
    ("PHYSICS_NUMBER", str(PHYSICS_FRAME)),
    ("BONE_INDEX", str(BONE)),
    ("PHYSICS_INDEX", str(PHYSICS_BONE)),
    ("CHILD", str(CHILD)),
    ("MODAL_X", repr(MODAL_PIXEL[0])),
    ("MODAL_Y", repr(MODAL_PIXEL[1])),
    ("FIRST_PIXELS", repr(FIRST_PIXELS)),
    ("SECOND_PIXELS", repr(SECOND_PIXELS)),
)


def world_script():
    text = WORLD_SCRIPT
    for name, value in WORLD_VALUES:
        text = text.replace(name, value)
    return text


def script_file(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def probe_environment():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_UI_LANG"] = "zh"
    return environment.exe, env


def run_the_window(profile):
    """一次真窗口的脚本跑：同一个脚本，两份 profile（物理那条判据的两臂）。"""
    program, env = probe_environment()
    argv = [program, "python", "--script", script_file("drag-is-a-beat.py", world_script()),
            "--profile", profile, "--model", MODEL, "--motion", MOTION, "--frame", str(DRAG_FRAME)]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    return proc, text_of(proc)


def cells_of(blob):
    out = {}
    for raw in blob.splitlines():
        if not raw.startswith(MARK):
            continue
        tag, _, payload = raw[len(MARK):].partition(" ")
        try:
            out[tag] = json.loads(payload)
        except ValueError:
            raise AssertionError("the script's own line for %r does not parse: %r" % (tag, raw))
    return out


GIZMO = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) .*?edit_attempted=(?P<attempted>[01]) "
                   r"edit_wrote=(?P<wrote>[01])")
STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<label>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
                  r"action=(?P<action>\S+) command=(?P<command>\S+)")


def gizmo_edits(blob):
    out = {}
    for raw in blob.splitlines():
        match = GIZMO.match(raw)
        if match is not None:
            out[int(match.group("index"))] = {"attempted": int(match.group("attempted")),
                                             "wrote": int(match.group("wrote"))}
    return out


def steps_of(blob):
    out = {}
    for raw in blob.splitlines():
        match = STEP.match(raw)
        if match is not None:
            out[int(match.group("index"))] = {"ok": int(match.group("ok")), "status": match.group("status"),
                                             "label": match.group("label"),
                                             "command": match.group("command")}
    return out


def moved(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return any(abs(float(a) - float(b)) > tolerance for a, b in zip(before, after))


def same(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return all(abs(float(a) - float(b)) <= tolerance for a, b in zip(before, after))


def number(cells, cell):
    value = cells.get(cell)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("the reading %r carries no integer in %r: %r" % (cell, sorted(cells), cells))
    return value


class TheDragFollowsEveryDisplayedFrameTest(unittest.TestCase):
    """真窗口那一跑：画面跟着每个拖动帧走、覆盖只喂求值、撤销栈、上传账的蒙皮次数、物理那根骨。"""

    @classmethod
    def setUpClass(cls):
        cls.with_physics, cls.physics_blob = run_the_window("stable")
        cls.without_physics, cls.none_blob = run_the_window("none")
        cls.cells = cells_of(cls.none_blob)
        ride = ["ride-before", "ride-held"] + ["ride-beat-%d" % index for index in range(1, RIDE_BEATS + 1)] + \
            ["ride-after", "ride-after-child"]
        missing = [tag for tag in ("opened", "cancel-before", "cancel-during", "cancel-after", "drag-before",
                                   "drag-frame-1", "drag-frame-2", "drag-after", "physics-before", "physics-during",
                                   "physics-after") + tuple(ride) if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.none_blob[-4000:]))

    def test_the_picture_follows_every_dragged_frame(self):
        """一：每个拖动帧之后上传账多一条记录，子骨的世界位置真的跟着变。"""
        cells = self.cells
        uploaded = [number(cells[tag], "uploads")
                    for tag in ("drag-before", "drag-frame-1", "drag-frame-2", "drag-after")]
        self.assertGreaterEqual(uploaded[0], 1, cells["drag-before"])
        self.assertEqual(uploaded[1], uploaded[0] + 1,
                         "the first dragged frame did not hand over exactly one batch (uploads %r): the picture does"
                         " not follow the drag" % (uploaded,))
        self.assertEqual(uploaded[2], uploaded[1] + 1,
                         "the second dragged frame did not hand over exactly one batch (uploads %r)" % (uploaded,))
        self.assertEqual(uploaded[3], uploaded[2] + 1,
                         "the release did not hand over exactly one batch (uploads %r): the written pose never"
                         " reached the picture" % (uploaded,))
        rest = cells["drag-before"]["child"]
        first = cells["drag-frame-1"]["child"]
        second = cells["drag-frame-2"]["child"]
        self.assertTrue(moved(rest, first),
                        "the child bone of the dragged bone did not move on the first dragged frame: the candidate"
                        " pose never reached the evaluation (child %r -> %r)" % (rest, first))
        self.assertTrue(moved(first, second),
                        "the child bone did not move on the second dragged frame (child %r -> %r)" % (first, second))
        self.assertTrue(same(second, cells["drag-after"]["child"]),
                        "the pose after the release is not the pose the last dragged frame showed (child %r -> %r):"
                        " the key written at the release does not reproduce what you saw"
                        % (second, cells["drag-after"]["child"]))
        for tag in ("drag-frame-1", "drag-frame-2", "drag-after"):
            self.assertEqual(number(cells[tag], "frame"), DRAG_FRAME, cells[tag])
            self.assertEqual(number(cells[tag], "world_frame"), DRAG_FRAME,
                             "the world moved off the frame the drag runs on (%r): a dragged frame must not step or"
                             " replay the world in the export preview" % (cells[tag],))
            self.assertEqual(cells[tag]["preview"], "export", cells[tag])
        print("[t192] A: uploads %r, child %r -> %r -> %r -> %r"
              % (uploaded, rest, first, second, cells["drag-after"]["child"]))

    def test_one_full_mesh_skin_per_beat_and_never_two(self):
        """五：上传账读数里每一拍只蒙一次皮：一次编辑不再新建第二份装配。"""
        cells = self.cells
        counts = [number(cells[tag], "skin_count") for tag in ("drag-frame-1", "drag-frame-2", "drag-after")]
        self.assertEqual(counts, [1, 1, 1],
                         "the upload ledger reports skin_count=%r for the two dragged frames and the release,"
                         " expected 1 each: one displayed frame is one beat, and one beat assembles once" % (counts,))
        for tag in ("drag-frame-1", "drag-frame-2", "drag-after"):
            self.assertGreater(number(cells[tag], "uploaded_vertex_bytes"), 0,
                               "the beat of %r transferred no vertex bytes: the ledger record does not belong to a"
                               " pose that changed" % tag)
        print("[t192] E: skin_count per dragged frame and at the release = %r" % (counts,))

    def test_the_undo_stack_grows_once_at_the_release_and_never_on_a_frame(self):
        """三：拖动中不涨，松手恰一条，取消零条；写回缝一次手势只调一次。"""
        cells = self.cells
        self.assertEqual(number(cells["cancel-before"], "undo_depth"), 0, cells["cancel-before"])
        self.assertEqual(number(cells["cancel-during"], "undo_depth"), 0,
                         "the dragged frame of the cancelled gesture put something on the undo stack")
        self.assertEqual(number(cells["cancel-after"], "undo_depth"), 0,
                         "cancelling a drag left an undo entry: a cancel writes nothing")
        self.assertEqual(number(cells["drag-before"], "undo_depth"), 0)
        self.assertEqual(number(cells["drag-frame-1"], "undo_depth"), 0,
                         "a dragged frame put something on the undo stack: the candidate pose is not edit data")
        self.assertEqual(number(cells["drag-frame-2"], "undo_depth"), 0)
        self.assertEqual(number(cells["drag-after"], "undo_depth"), 1,
                         "the release did not land exactly one undo entry (depth %r)"
                         % cells["drag-after"]["undo_depth"])
        edits = gizmo_edits(self.none_blob)
        printed = steps_of(self.none_blob)
        moves = [index for index, step in printed.items() if step["command"] == "pointer_move"]
        releases = sorted(index for index, step in printed.items() if step["command"] == "pointer_release")
        self.assertGreaterEqual(len(moves), 2, "the script drove no pointer moves at all")
        self.assertTrue(releases, "the script never released the drag")
        for index in moves:
            self.assertEqual(edits.get(index, {}).get("wrote", 0), 0,
                             "a dragged frame went through the write-back seam (op %d): a candidate pose is not edit"
                             " data" % index)
        self.assertEqual(edits.get(releases[0], {}).get("wrote"), 1,
                         "the release did not go through the write-back seam exactly once (op %d): %r"
                         % (releases[0], edits.get(releases[0])))
        print("[t192] C: undo depth 0 on both dragged frames, %r after the release, 0 kept by the cancel;"
              " the seam wrote at op %r and no dragged frame wrote"
              % (cells["drag-after"]["undo_depth"], releases[0]))

    def test_the_cancel_puts_the_pose_back_and_writes_nothing(self):
        """一 + 三：取消把画面放回编辑数据的那一份，且一个字节都没写。"""
        cells = self.cells
        rest = cells["cancel-before"]["child"]
        dragged = cells["cancel-during"]["child"]
        after = cells["cancel-after"]["child"]
        self.assertTrue(moved(rest, dragged),
                        "the modal drag did not move the child bone at all (child %r -> %r): this arm judges nothing"
                        % (rest, dragged))
        self.assertTrue(same(rest, after),
                        "after the cancel the child bone is not back where the edit data puts it (%r -> %r): the"
                        " candidate pose outlived the gesture it belonged to" % (rest, after))
        cancels = [index for index, step in steps_of(self.none_blob).items()
                   if step["command"] == "pointer_cancel"]
        self.assertTrue(cancels, "the script never cancelled the modal drag")
        self.assertEqual(gizmo_edits(self.none_blob).get(max(cancels), {}).get("attempted", 0), 0,
                         "cancelling reached the write-back seam")
        print("[t192] A/C: cancel child %r -> %r -> %r" % (rest, dragged, after))

    def test_a_physics_driven_bone_is_refused_by_name_and_nothing_is_written(self):
        """六：同一个脚本、两份 profile：物理下松手被拒绝，关掉物理同一条手势写得下去。"""
        physics = cells_of(self.physics_blob)
        plain = self.cells
        for cells, label, blob in ((physics, "physics on", self.physics_blob),
                                   (plain, "physics off", self.none_blob)):
            for tag in ("physics-before", "physics-during", "physics-after"):
                self.assertIn(tag, cells, "the %s arm printed no %r line:\n%s" % (label, tag, blob[-4000:]))
        self.assertEqual(physics["physics-before"]["profile"], "stable",
                         "the physics arm is not the profile it claims to be: %r" % physics["physics-before"])
        self.assertEqual(plain["physics-before"]["profile"], "none",
                         "the control arm is not the profile it claims to be: %r" % plain["physics-before"])
        rest_before = number(physics["physics-before"], "undo_depth")
        self.assertEqual(number(physics["physics-after"], "undo_depth"), rest_before,
                         "keying a physics-driven bone changed the undo stack (%r -> %r): the refusal must write"
                         " nothing" % (rest_before, physics["physics-after"]["undo_depth"]))
        refused = [step for step in steps_of(self.physics_blob).values() if step["status"] == "refused"]
        self.assertTrue(refused, "the physics arm refused nothing at all:\n%s" % self.physics_blob[-4000:])
        self.assertTrue(physics["physics-after"].get("refused") is True,
                        "the release of the physics-driven bone reported no refusal: %r"
                        % (physics["physics-after"],))
        plain_before = number(plain["physics-before"], "undo_depth")
        self.assertEqual(number(plain["physics-after"], "undo_depth"), plain_before + 1,
                         "the same gesture on the same bone with physics off wrote no key (%r -> %r): the refusal is"
                         " not about physics, it is about the bone"
                         % (plain_before, plain["physics-after"]["undo_depth"]))
        print("[t192] F: refused with physics on (undo %r -> %r), written with physics off (undo %r -> %r)"
              % (rest_before, physics["physics-after"]["undo_depth"],
                 plain_before, plain["physics-after"]["undo_depth"]))

    def test_the_drag_rides_the_beat_and_the_key_lands_on_the_frame_it_stands_on(self):
        """八（票 04 报上来的那一格）：播放开着时按住拖过三拍 —— 覆盖不被丢掉、画面每拍跟着拖动走、撤销栈不涨；
        松手恰一条撤销项，键落在松手时站的那一帧上（不是按下那一帧）。"""
        cells = self.cells
        before = cells["ride-before"]
        held = cells["ride-held"]
        beats = [cells["ride-beat-%d" % index] for index in range(1, RIDE_BEATS + 1)]
        after = cells["ride-after"]
        last_child = cells["ride-after-child"]["child"]

        self.assertEqual(number(held, "frame"), RIDE_FRAME, held)
        self.assertIs(held.get("dragged"), True,
                      "the grab plus one move did not hold a drag (the move was refused): %r" % (held,))
        self.assertEqual(number(held, "gesture_bone"), BONE,
                         "the grab plus one move did not hold a candidate pose (gesture_bone %r): the drag arm"
                         " this criterion reads was never open" % (held.get("gesture_bone"),))
        self.assertEqual(number(held, "undo_depth"), number(before, "undo_depth"),
                         "a dragged frame put something on the undo stack (%r -> %r)"
                         % (before.get("undo_depth"), held.get("undo_depth")))

        #   一、播放的每一拍推一格游标，而这一拍里没有任何指针事件：覆盖还活着只能说明节拍没把它收走。
        for index, beat in enumerate(beats, 1):
            frame = RIDE_FRAME + index
            self.assertEqual(number(beat["walked"], "frame"), frame,
                             "beat %d did not walk the cursor one frame (%r)" % (index, beat["walked"]))
            self.assertEqual(number(beat["walked"], "gesture_bone"), BONE,
                             "beat %d dropped the gesture override before any pointer event reached the drag"
                             " (gesture_bone %r): the drag would vanish silently while the beat plays"
                             % (index, beat["walked"].get("gesture_bone")))
            self.assertIs(beat.get("dragged"), True,
                          "beat %d did not accept the pointer's own frame: the pointer is still down, so a"
                          " dragged frame on the frame the beat walked to must be accepted (it was refused,"
                          " which is the drag being cancelled under the pointer): %r" % (index, beat))
            self.assertEqual(number(beat, "frame"), frame,
                             "beat %d left the cursor on frame %r instead of frame %d (%r): the read of that"
                             " beat's picture did not keep the cursor on the frame the beat walked to"
                             % (index, beat.get("frame"), frame, beat))
            self.assertEqual(number(beat, "gesture_bone"), BONE,
                             "beat %d left no candidate pose held (gesture_bone %r)"
                             % (index, beat.get("gesture_bone")))
            self.assertEqual(number(beat, "undo_depth"), number(held, "undo_depth"),
                             "beat %d put the candidate pose on the undo stack (%r -> %r)"
                             % (index, held.get("undo_depth"), beat.get("undo_depth")))
            self.assertTrue(beat["playing"]["ok"], "the play of beat %d did not run: %r" % (index, beat["playing"]))
            self.assertEqual(beat["playing"]["widget_frame"], frame,
                             "the widget's cursor is not on the frame the beat walked to (%r)" % (beat["playing"],))
            self.assertEqual(beat["playing"]["session_frame"], frame,
                             "the widget's cursor and the session's frame parted during beat %d (%r)"
                             % (index, beat["playing"]))

        #   一、画面每拍跟着拖动走：同一条手势、同一个像素，子骨的世界位置逐拍变化。
        children = [held["child"]] + [beat["child"] for beat in beats]
        for index in range(len(children) - 1):
            self.assertTrue(moved(children[index], children[index + 1]),
                            "the child bone did not move between the displayed frame %d and the next one"
                            " (child %r -> %r): the picture stopped following the drag while the beat played"
                            % (RIDE_FRAME + index, children[index], children[index + 1]))

        #   二、松手：恰一条撤销项，写在你松手时站的那一帧上。
        release_frame = number(after, "frame")
        self.assertEqual(release_frame, RIDE_FRAME + RIDE_BEATS,
                         "the release happened on frame %r instead of the frame the drag had been walked to (%d)"
                         % (release_frame, RIDE_FRAME + RIDE_BEATS))
        self.assertEqual(number(after, "undo_depth"), number(held, "undo_depth") + 1,
                         "the release did not land exactly one undo entry (depth %r -> %r)"
                         % (held.get("undo_depth"), after.get("undo_depth")))
        self.assertIs(after.get("return_ok"), True,
                      "the release (the modal drag's return) was refused, so it wrote nothing: %r" % (after,))
        self.assertEqual(number(after, "gesture_bone"), -1,
                         "after the release a candidate pose is still held (gesture_bone %r): the gesture outlived"
                         " the write" % (after.get("gesture_bone"),))
        self.assertIsInstance(after.get("keys"), list, after)
        self.assertIsInstance(held.get("keys"), list, held)
        gained = sorted(set(after["keys"]) - set(held["keys"]))
        self.assertEqual(gained, [release_frame],
                         "the key did not land on the frame the drag stood on at the release: the rows' key frames"
                         " went %r -> %r (gained %r, the standing frame is %d)"
                         % (held.get("keys"), after.get("keys"), gained, release_frame))
        self.assertEqual(cells["ride-after-child"]["frame"], release_frame,
                         "after the release the child bone was read on frame %r while the drag stood on frame %r"
                         " (%r)" % (cells["ride-after-child"].get("frame"), release_frame,
                                    cells["ride-after-child"]))
        self.assertTrue(same(beats[-1]["child"], last_child),
                         "the pose after the release is not the pose the last played beat showed (child %r -> %r):"
                         " what was keyed is not what you saw on that frame"
                         % (beats[-1]["child"], last_child))
        print("[t192] B: %d beat(s) while the drag was held: frames %r, child %r, gesture %r, undo %r;"
              " the release wrote frame %d and the row's keys went %r -> %r"
              % (RIDE_BEATS, [beat.get("frame") for beat in beats], [beat.get("child") for beat in beats],
                 [beat.get("gesture_bone") for beat in beats], [beat.get("undo_depth") for beat in beats],
                 release_frame, held.get("keys"), after.get("keys")))


def phase_calls(block):
    calls = {}
    for name, reading in (block or {}).items():
        if not isinstance(reading, dict):
            continue
        value = reading.get(CALLS)
        if isinstance(value, int) and not isinstance(value, bool):
            calls[name] = value
    return calls


def phase_delta(before, after):
    return {name: after.get(name, 0) - before.get(name, 0) for name in set(before) | set(after)}


class TheCloseOutCostsHappenOnceTest(unittest.TestCase):
    """控制端口那条 phases 读数：一次手势里重放只在松手那一下涨，拖动帧一格都不涨；装配一帧一次。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t192-beats", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all:\n%s" % "\n".join(cls.port.lines)[-4000:])
        cls.script("mmdm.invoke_operator('open_model', path=%r)['data']\n"
                   "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
                   "mmdm.invoke_operator('set_preview', name='export')['data']\n"
                   "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                   "mmdm.invoke_operator('select_bone', index=%d)['data']\n"
                   "print('OPEN', mmdm.invoke_operator('state')['data'])" % (MODEL, MOTION, DRAG_FRAME, BONE))
        cls.pivot = cls.bracket("pivot", "mmdm.invoke_operator('pixel_of', bone=%d)['data']" % BONE)
        cls.press = cls.bracket(
            "press",
            "p = mmdm.invoke_operator('pixel_of', bone=%d)['data']\n"
            "mmdm.invoke_operator('gizmo_mouse', phase='press', x=p['pixel_x'], y=p['pixel_y'])['ok']" % BONE)
        cls.frame_one = cls.bracket("frame-1", cls.dragged(0))
        cls.frame_two = cls.bracket("frame-2", cls.dragged(1))
        cls.release = cls.bracket("release", "mmdm.invoke_operator('gizmo_mouse', phase='release', x=%r, y=%r)['ok']"
                                  % (MODAL_PIXEL[0] + SECOND_PIXELS, MODAL_PIXEL[1]))

    @classmethod
    def dragged(cls, step):
        pixels = (MODAL_PIXEL[0] + FIRST_PIXELS if step == 0 else MODAL_PIXEL[0] + SECOND_PIXELS, MODAL_PIXEL[1])
        return "mmdm.invoke_operator('gizmo_mouse', phase='move', x=%r, y=%r)['ok']" % pixels

    @classmethod
    def script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        return phase_calls(cls.port.ask_json({"op": "phases"}).get("phases"))

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.script(code + "\nprint('bracket done')")
        after = cls.phases()
        record = {"label": label, "answer": answer, "delta": phase_delta(before, after)}
        print("[t192] bracket %-8s ok=%r replay=%r assembly=%r resident=%r"
              % (label, answer.get("ok"), record["delta"].get(REPLAY_PHASE),
                 record["delta"].get(ASSEMBLY_PHASE), record["delta"].get(RESIDENT_PHASE)))
        return record

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_replay_happens_once_at_the_release_and_never_on_a_frame(self):
        """四：拖动帧的 phases 里重放是 0；松手那一拍涨（整模型摘要就在那一格里算）。"""
        for label in ("press", "frame-1", "frame-2"):
            record = self.brackets()[label]
            self.assertTrue(record["answer"].get("ok"), "the %s bracket did not run: %r"
                            % (label, record["answer"].get("text")))
            self.assertEqual(record["delta"].get(REPLAY_PHASE, 0), 0,
                             "the %s bracket replayed the world (evaluation_replay=%r): a dragged frame must not"
                             " replay anything" % (label, record["delta"].get(REPLAY_PHASE)))
        release = self.brackets()["release"]
        self.assertGreaterEqual(release["delta"].get(REPLAY_PHASE, 0), 1,
                                "the release replayed nothing at all (evaluation_replay=%r): the edit never reached"
                                " the world" % release["delta"].get(REPLAY_PHASE))
        print("[t192] D: replay per bracket %r"
              % ({label: record["delta"].get(REPLAY_PHASE) for label, record in self.brackets().items()},))

    def brackets(self):
        return {"press": self.press, "frame-1": self.frame_one, "frame-2": self.frame_two,
                "release": self.release, "pivot": self.pivot}

    def test_the_world_keeps_running_while_a_drag_is_open_in_the_real_time_preview(self):
        """七：实时预览下拖动开着的时候常驻拍照走，而拖动帧自己不推世界、不重放。"""
        self.script("mmdm.invoke_operator('set_preview', name='real-time')['data']\n"
                    "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                    "mmdm.invoke_operator('select_bone', index=%d)['data']" % (DRAG_FRAME, BONE))
        started = self.script("mmdm.invoke_operator('viewport_key', key='g')['ok']")
        self.assertTrue(started.get("ok"), started.get("text"))
        standing = self.phases()
        beats = 0
        #   等一个可判事件：常驻拍那一格涨了（没有秒数，没有 sleep）。
        while beats < 1:
            beats = phase_delta(standing, self.phases()).get(RESIDENT_PHASE, 0)
        living = self.bracket("real-time-frame",
                             "mmdm.invoke_operator('gizmo_mouse', phase='move', x=%r, y=%r)['ok']"
                             % (MODAL_PIXEL[0] + FIRST_PIXELS, MODAL_PIXEL[1]))
        self.assertEqual(living["delta"].get(REPLAY_PHASE, 0), 0,
                         "a dragged frame replayed the world in the real-time preview (%r)"
                         % living["delta"].get(REPLAY_PHASE))
        after = phase_delta(standing, self.phases()).get(RESIDENT_PHASE, 0)
        self.assertGreaterEqual(after, beats, "the resident beat stopped while the drag was open")
        self.script("mmdm.invoke_operator('viewport_key', key='escape')['ok']")
        print("[t192] G: resident beats while the drag was open = %r, the dragged frame replayed %r"
              % (after, living["delta"].get(REPLAY_PHASE)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
