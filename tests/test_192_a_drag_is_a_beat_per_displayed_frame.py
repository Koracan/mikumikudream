#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一次真窗口的脚本跑一个 profile，一次控制端口的窗口），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""拖动 = 一拍：一个显示帧就是一次求值、一次蒙皮、一次交接；松手只结束这次拖拽，回车才落笔。

判的都是产品自报的读数，同一次跑内两臂之差，不与任何存盘基线比：

一、画面跟着拖动走：真窗口那一跑里，每个拖动帧之后上传账多一条记录（uploads 涨 1），被拖骨的子骨世界位置
   在拖动中变了（pixel_of 读的那三格）；松手之后子骨位置就是最后一个拖动帧的样子（候选姿态留在会话里），
   回车那一下写下去的键复现的也是它，而一次撤销把画面放回拖动之前的那一份。
二、覆盖只喂给求值：拖动中读子骨的世界位置会变，而编辑数据（撤销栈深度、脏那一格）一动不动。
三、撤销栈：拖动中不变，松手也不变，回车恰一条，取消零条；写回缝在一次手势里只被调用一次。
四、松手不落笔、回车才落笔：拖动帧与松手那一拍的重放是 0，回车那一拍涨（整模型摘要就在那一格里算）。
五、一次编辑不再新建第二份装配：每一拍的上传账读数里 skin_count 至多是 1，不是 2；回车那一拍是 0（它复现的
   就是已经画过的那一份姿态）。
六、物理驱动的骨：同一个脚本、两份 profile，物理下的那根骨按回车被点名拒绝（什么都没写、撤销栈不动），
   关掉物理之后同一条手势写得下去 —— 拒绝来自物理，不是来自那根骨。
七、两臂对照：导出预览下拖动帧不推世界、不重放（world_frame 停在那一帧、evaluation_replay 是 0）；实时预览
   下拖动开着的时候常驻拍照走（那一格在拖动期间还在涨），而拖动帧自己不推世界。这是两份预览各自的定义。
八、一边播放一边拖（票 04 报上来的那一格，票 03 改过口径）：实时预览下拖动还握在手里时走过三拍 —— 每
   一拍推一格游标，而游标一动就丢掉候选姿态（移动帧只有这一种），于是这一拍之后指针那几帧被点名拒绝
   （没有候选姿态握着），撤销栈不涨；回车恰一条撤销项，键落在回车时站的那一帧上（不是按下那一帧）。

判不了的：拖动跟随的帧率与落后（那些只进 mise run bench，绝对读数只记不判）；覆盖进不进工程文件、导出里看不
看得见（那是导出那几条判据的射程）；候选姿态的清空口（切帧 / 切模型 / 撤销 / Esc）与状态行那一句话是
test_201 的射程。

跑过的注入（各改一处、重编、跑本模块，跑完改回去）：

* 取消那一下不再把这一帧照着编辑数据再算一遍 ⇒ "取消把姿态放回去"那一条红（子骨停在候选姿态上：
  [0.3, 0.7, 0] -> [3.29856133, -7.39829159, -0.812540054]）。
* 拖动帧绕开"世界就站在这一帧"的近路、每帧都去读 ⇒ "画面跟着拖动走"那一条红（子骨一动不动：候选姿态
  没进这一帧的求值）。
* 把 stand_on 那一句"游标动了就丢掉覆盖"去掉 ⇒ 第八条红：第一拍之后 gesture_bones 里还握着那根骨，而
  产品这时该说的是它已经被收走了。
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
from control_port_support import run_code  # noqa: E402
from door_support import door, door_script  # noqa: E402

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
#   一遍播放一遍拖：从第 0 帧起拖着不动，播放开着推三拍（第 1 / 2 / 3 帧），回车落在第 3 帧上。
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
HAND_OVER_PHASE = "viewport_beat_hand_over"
SKIPPED_PHASE = "viewport_beat_skipped"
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
            "uploaded_vertex_bytes": cells.get('uploaded_vertex_bytes'),
            "uploaded_bone_matrix_rows": cells.get('uploaded_bone_matrix_rows')}

def state():
    cells = named('state')
    return {"undo_depth": cells.get('undo_depth'),
            "undo_cursor": cells.get('undo_cursor'),
            "frame": cells.get('frame'),
            "world_frame": cells.get('world_frame'),
            "preview": cells.get('preview'),
            "profile": cells.get('profile'),
            "dirty": cells.get('dirty'),
            "gesture_bones": cells.get('gesture_bones')}

def keys(bone):
    """那一根骨在行模型里的键帧（行身份 bone:<index>）；行不在就是 None。"""
    model = named('row_model')
    wanted = "bone:%d" % bone
    for row in model.get('rows') or []:
        if row.get('identity') == wanted:
            return row.get('key_frames')
    return None

def drag_frame(x, y, phase='move'):
    """拖动的一个显示帧（松手用 phase='release'）：True = 产品收下了这一格。"""
    try:
        return bool(mmdm.invoke_operator('gizmo_mouse', phase=phase, x=x, y=y).get('ok'))
    except Exception:
        return False

def phases():
    block = named('phases')
    out = {}
    for name, reading in (block or {}).items():
        if isinstance(reading, dict) and isinstance(reading.get('calls'), int):
            out[name] = reading['calls']
    return out

def delta(before, after):
    return {name: after.get(name, 0) - before.get(name, 0) for name in set(before) | set(after)}

def picture():
    cells = named('appearance')
    return {"identity": cells.get('identity'), "batch_sha256": cells.get('batch_sha256'),
            "frame": cells.get('frame')}

def walk_the_beat():
    cells = named('flush')
    return {"uploads": cells.get('uploads'), "identity": cells.get('identity'),
            "frame": cells.get('frame'), "dirty": cells.get('dirty'),
            "pixels_matched": cells.get('pixels_matched')}

def the_step(tag, the_call, keyed=BONE_INDEX):
    """一条写调用，与它之后点名的那一张画面。

    脚本不泵事件循环，探针也不踢拍：这一次调用自己一格画面都不交（交接那一格不涨、手里那一张还是调用
    之前那一张），画面要由这一条 flush 点名，带走一拍之后它才是这一步的结果。"""
    before_phases = phases()
    before_picture = picture()
    before_uploads = ledger().get('uploads')
    answer = the_call()
    cells = {"answer": answer}
    cells["call_phases"] = delta(before_phases, phases())
    cells["call_picture_before"] = before_picture
    cells["call_picture_after"] = picture()
    cells["call_uploads"] = {"before": before_uploads, "after": ledger().get('uploads')}
    before_flush = phases()
    cells["flush"] = walk_the_beat()
    cells["flush_phases"] = delta(before_flush, phases())
    line(tag, child=world(CHILD), keys=keys(keyed), **state(), **ledger(), **cells)
    return answer

def returned():
    """回车那一下（把候选姿态写成键）：True = 产品收下了这一下。"""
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

#   开场那几条写调用也要点名（探针不踢拍）：只给后面那几条补 flush 会让"第一次拿到几何那一拍"落错位，
#   上传账那几族随后错一格。
for _name, _params in DOOR:
    named(_name, **_params)
    named('flush')
named('set_preview', name='export')
named('flush')
named('set_frame', frame=DRAG_NUMBER)
named('flush')
named('select_bone', index=BONE_INDEX)
named('flush')
line("opened", **state())
line("opened-ledger", **ledger())

line("cancel-before", child=world(CHILD), **state())
named('viewport_key', key='g')
named('gizmo_mouse', phase='move', x=MODAL_X, y=MODAL_Y)
line("cancel-during", child=world(CHILD), **state())
named('viewport_key', key='escape')
line("cancel-after", child=world(CHILD), **state(), **ledger())

px, py = pixel(BONE_INDEX)
line("drag-before", child=world(CHILD), keys=keys(BONE_INDEX), **state(), **ledger())
named('gizmo_mouse', phase='press', x=px, y=py)
the_step("drag-frame-1", lambda: drag_frame(px + FIRST_PIXELS, py))
the_step("drag-frame-2", lambda: drag_frame(px + SECOND_PIXELS, py))
the_step("drag-after-release", lambda: drag_frame(px + SECOND_PIXELS, py, phase='release'))
the_step("drag-after-return", returned)
line("drag-after", child=world(CHILD), keys=keys(BONE_INDEX), **state(), **ledger())
named('undo')
line("drag-undone", child=world(CHILD), keys=keys(BONE_INDEX), **state())

named('set_frame', frame=PHYSICS_NUMBER)
named('select_bone', index=PHYSICS_INDEX)
line("physics-before", keys=keys(PHYSICS_INDEX), **state(), **ledger())
named('viewport_key', key='g')
named('gizmo_mouse', phase='move', x=MODAL_X + FIRST_PIXELS, y=MODAL_Y)
line("physics-during", **state())
line("physics-after", refused=not returned(), keys=keys(PHYSICS_INDEX), **state(), **ledger())

#   一遍播放一遍拖（票 04 报上来的那一格，票 03 改过口径）：播放的每一拍把游标推一格，推一格就丢掉
#   候选姿态，于是这一拍之后那一条拖拽没有姿态可喂；回车只写一次键、写在你回车时站的那一帧上。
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
    #   一拍只推一格游标，而这一拍里没有任何指针事件：覆盖走了只能是游标动了。
    answer = played(1)
    walked = state()
    line("ride-beat-%d" % beat, walked=walked, playing=answer, keys=keys(BONE_INDEX), **state())
line("ride-after", return_ok=returned(), keys=keys(BONE_INDEX), **state())
'''

WORLD_VALUES = (
    ("DOOR", repr(tuple(door(MODEL, MOTION)))),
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


#   物理关的那一臂把开关插在开场那一条之前：锚点就是开场的第一条写调用。
SWITCH_ANCHOR = "named('set_preview', name='export')"


def world_script(profile):
    text = WORLD_SCRIPT
    for name, value in WORLD_VALUES:
        text = text.replace(name, value)
    if profile == "none":
        #   新建项目把档位换回这一台宿主形状推出来的那一档：物理关的那一臂自己把它关掉。
        switch = """named('switch_physics', on='off')
named('flush')
"""
        text = text.replace(SWITCH_ANCHOR, switch + SWITCH_ANCHOR, 1)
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
    argv = [program, "python", "--script", script_file("drag-is-a-beat.py", world_script(profile)),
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


def holding(cells):
    """机读状态那一格里候选姿态握着的那几根骨（身份 = 名字）。"""
    value = cells.get("gesture_bones")
    if not isinstance(value, list):
        raise AssertionError("the reading 'gesture_bones' is not a list in %r: %r" % (sorted(cells), cells))
    return value


class TheDragFollowsEveryDisplayedFrameTest(unittest.TestCase):
    """真窗口那一跑：画面跟着每个拖动帧走、覆盖只喂求值、撤销栈、上传账的蒙皮次数、物理那根骨。"""

    @classmethod
    def setUpClass(cls):
        cls.with_physics, cls.physics_blob = run_the_window("stable")
        cls.without_physics, cls.none_blob = run_the_window("none")
        cls.cells = cells_of(cls.none_blob)
        ride = ["ride-before", "ride-held"] + ["ride-beat-%d" % index for index in range(1, RIDE_BEATS + 1)] + \
            ["ride-after"]
        missing = [tag for tag in ("opened", "cancel-before", "cancel-during", "cancel-after", "drag-before",
                                   "drag-frame-1", "drag-frame-2", "drag-after-release", "drag-after-return",
                                   "drag-after", "drag-undone", "physics-before", "physics-during",
                                   "physics-after") + tuple(ride) if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.none_blob[-4000:]))

    def test_the_picture_follows_every_dragged_frame_and_the_return_writes_what_you_saw(self):
        """一 + 三（第二类：判的是"这一次调用把画面带出来了"那一面，它被推翻了）。

        今天画面只有两处来源：常驻拍那口钟与具名的 flush；这段脚本不泵事件循环，于是拖动与松手那几下调用
        自己一格画面都不交（交接那一格不涨、上传账不涨、手里那一张还是调用之前那一张），画面由紧随其后的
        那一条 flush 带走一拍才成为这一步的结果：一个显示帧恰好一批，松手那一拍整拍跳过，回车那一下再带
        出一批。拦的仍是同一件事：画面跟着拖动走、松手不改画面、回车复现你看过的那一份、一次撤销回到拖动
        之前。"""
        cells = self.cells
        for tag in ("drag-frame-1", "drag-frame-2", "drag-after-release", "drag-after-return"):
            call = cells[tag]
            self.assertEqual(call["call_phases"].get(HAND_OVER_PHASE, 0), 0,
                             "%s handed the picture over inside the call itself (%s=%r): a picture has two sources"
                             " and neither of them is a pointer event"
                             % (tag, HAND_OVER_PHASE, call["call_phases"]))
            self.assertEqual(call["call_uploads"]["after"], call["call_uploads"]["before"],
                             "%s put a batch on the device inside the call itself (uploads %r -> %r)"
                             % (tag, call["call_uploads"]["before"], call["call_uploads"]["after"]))
            self.assertEqual(call["call_picture_after"], call["call_picture_before"],
                             "%s changed the picture in hand (%r -> %r): only the resident beat and flush may"
                             % (tag, call["call_picture_before"], call["call_picture_after"]))
        uploaded = [number(cells[tag], "uploads")
                    for tag in ("drag-before", "drag-frame-1", "drag-frame-2", "drag-after-release", "drag-after")]
        self.assertGreaterEqual(uploaded[0], 1, cells["drag-before"])
        self.assertEqual(uploaded[1], uploaded[0] + 1,
                         "the flush named after the first dragged frame did not hand over exactly one batch"
                         " (uploads %r): the picture does not follow the drag" % (uploaded,))
        self.assertEqual(uploaded[2], uploaded[1] + 1,
                         "the flush named after the second dragged frame did not hand over exactly one batch"
                         " (uploads %r)" % (uploaded,))
        self.assertEqual(uploaded[3], uploaded[2],
                         "the flush named after the release handed over a batch of its own (uploads %r): a release"
                         " changes nothing on the picture - the candidate pose is already the one that was drawn"
                         % (uploaded,))
        self.assertEqual(uploaded[4], uploaded[3] + 1,
                         "the flush named after the Return did not hand over exactly one batch (uploads %r): the"
                         " written pose never reached the picture" % (uploaded,))
        rest = cells["drag-before"]["child"]
        first = cells["drag-frame-1"]["child"]
        second = cells["drag-frame-2"]["child"]
        self.assertTrue(moved(rest, first),
                        "the child bone of the dragged bone did not move on the first dragged frame: the candidate"
                        " pose never reached the evaluation (child %r -> %r)" % (rest, first))
        self.assertTrue(moved(first, second),
                        "the child bone did not move on the second dragged frame (child %r -> %r)" % (first, second))
        self.assertTrue(same(second, cells["drag-after-release"]["child"]),
                        "the pose after the release is not the pose the last dragged frame showed (child %r -> %r):"
                        " the candidate pose did not outlive the release"
                        % (second, cells["drag-after-release"]["child"]))
        self.assertTrue(same(second, cells["drag-after"]["child"]),
                        "the pose after the Return is not the pose the last dragged frame showed (child %r -> %r):"
                        " the key written by the Return does not reproduce what you saw"
                        % (second, cells["drag-after"]["child"]))
        self.assertTrue(same(rest, cells["drag-undone"]["child"]),
                        "one undo did not put the picture back on the pose from before the drag (child %r -> %r)"
                        % (rest, cells["drag-undone"]["child"]))
        for tag in ("drag-frame-1", "drag-frame-2", "drag-after-release", "drag-after"):
            self.assertEqual(number(cells[tag], "frame"), DRAG_FRAME, cells[tag])
            self.assertEqual(number(cells[tag], "world_frame"), DRAG_FRAME,
                             "the world moved off the frame the drag runs on (%r): a dragged frame must not step or"
                             " replay the world in the export preview" % (cells[tag],))
            self.assertEqual(cells[tag]["preview"], "export", cells[tag])
        print("[t192] A: uploads %r, child %r -> %r -> %r -> %r -> %r -> undo %r"
              % (uploaded, rest, first, second, cells["drag-after-release"]["child"], cells["drag-after"]["child"],
                 cells["drag-undone"]["child"]))

    def test_one_full_mesh_skin_per_beat_and_never_two(self):
        """五：上传账读数里一拍至多蒙一次皮：一次编辑不再新建第二份装配。

        票 05 改过口径：一次调用里有两处装配（拖动那一拍的常驻拍，以及这次调用收尾的跟上），蒙皮是按姿态
        算的，第二处装的又是同一份姿态，所以它一格都没蒙。原来这里判"每个拖动帧恰好蒙一次"，那其实是"一拍
        只装配一次"的另一种说法，而那句话今天不再真。改判同一件事留下的两格：至多一次（从来没有两次），
        以及每个拖动帧在账本上恰好加一条上传记录、松手一条都不加 —— 画面在那一拍上确实换了。

        第二类（这一条的另一半）：账本上那一条记录是紧随其后点名的那一条 flush 拍出来的，不是拖动调用
        自己拍出来的；调用自己交接涨 0、手里那一张不变（那两格由第一条臂判），而松手那一条 flush 走的
        是一拍整拍跳过 —— 它没有第二份画面可装。
        """
        cells = self.cells
        counts = [number(cells[tag], "skin_count")
                  for tag in ("drag-frame-1", "drag-frame-2", "drag-after-release", "drag-after")]
        self.assertEqual([count for count in counts if count > 1], [],
                         "a displayed frame skinned more than once (skin_count=%r): one beat assembles once"
                         % (counts,))
        premove = number(cells["drag-before"], "uploads")
        for tag in ("drag-frame-1", "drag-frame-2"):
            self.assertEqual(number(cells[tag], "uploads"), premove + 1,
                             "the flush named after the dragged frame %r added %r upload record(s) (%r -> %r): the"
                             " picture of a displayed frame is handed over once"
                             % (tag, number(cells[tag], "uploads") - premove, premove,
                                number(cells[tag], "uploads")))
            premove = number(cells[tag], "uploads")
        self.assertEqual(number(cells["drag-after-release"], "uploads"), premove,
                         "the flush named after the release added an upload record of its own (%r -> %r): the beat"
                         " it walks finds the picture in hand already the session's own (the release only ends the"
                         " drag, and the pose it leaves is the one the last displayed frame handed over)"
                         % (premove, number(cells["drag-after-release"], "uploads")))
        self.assertEqual(cells["drag-after-release"]["flush_phases"].get(SKIPPED_PHASE, 0), 1,
                         "the beat the release's flush walked was not skipped (%r): that beat has nothing to"
                         " assemble, so it has to record itself as skipped"
                         % (cells["drag-after-release"]["flush_phases"],))
        self.assertEqual(counts[3], 0,
                         "the Return re-skinned the picture it had already drawn (skin_count=%r): the key it"
                         " writes reproduces the pose that was on the screen" % (counts,))
        #   改形（本票）：原来这里判"那一拍真的传了顶点字节" —— 那时整条顶点流都是每拍那一半。
        #   顶点流进了资产那一半之后，同一条前提落在每拍那一半上（骨矩阵流的行与字节），而且加了一条
        #   原来没有的：那几拍一个顶点字节也没传（静置网格已经在设备上）。不是弱化：原来判"这一拍的记录
        #   确实属于一次姿态变化"，现在同一句话由骨矩阵那一半答，并且多判了资产那一半没被动过。
        for tag in ("drag-frame-1", "drag-frame-2", "drag-after-release"):
            self.assertGreater(number(cells[tag], "uploaded_bone_matrix_rows"), 0,
                               "the beat of %r transferred no bone matrix row: the ledger record does not belong"
                               " to a pose that changed" % tag)
            self.assertEqual(number(cells[tag], "uploaded_vertex_bytes"), 0,
                             "the beat of %r transferred vertex bytes: the still mesh belongs to the asset"
                             % tag)
        print("[t192] E: skin_count per dragged frame, at the release and at the Return = %r" % (counts,))

    def test_the_undo_stack_grows_once_at_the_return_and_never_on_a_frame(self):
        """三：拖动中不涨、松手也不涨，回车恰一条，取消零条；写回缝一次手势只调一次。"""
        cells = self.cells
        #   开场那几步留下的条数由产品自己报（CELL "opened" 就是它）：这里判的是之后每一步涨了几条。
        base = number(cells["opened"], "undo_depth")
        self.assertEqual(number(cells["cancel-before"], "undo_depth"), base, cells["cancel-before"])
        self.assertEqual(number(cells["cancel-during"], "undo_depth"), base,
                         "the dragged frame of the cancelled gesture put something on the undo stack")
        self.assertEqual(number(cells["cancel-after"], "undo_depth"), base,
                         "dropping the candidate left an undo entry: a drop writes nothing")
        self.assertEqual(number(cells["drag-before"], "undo_depth"), base)
        self.assertEqual(number(cells["drag-frame-1"], "undo_depth"), base,
                         "a dragged frame put something on the undo stack: the candidate pose is not edit data")
        self.assertEqual(number(cells["drag-frame-2"], "undo_depth"), base)
        self.assertEqual(number(cells["drag-after-release"], "undo_depth"), base,
                         "the release put something on the undo stack (depth %r, it was %r): a release only ends"
                         " the drag" % (cells["drag-after-release"]["undo_depth"], base))
        self.assertEqual(number(cells["drag-after"], "undo_depth"), base + 1,
                         "the Return did not land exactly one undo entry (depth %r, it was %r)"
                         % (cells["drag-after"]["undo_depth"], base))
        self.assertEqual(number(cells["drag-undone"], "undo_depth"), base + 1)
        self.assertEqual(holding(cells["drag-after-release"]), ["支点"],
                         "the release left no candidate pose in the session (%r): the drag arm this criterion reads"
                         " was never open" % (cells["drag-after-release"].get("gesture_bones"),))
        self.assertEqual(holding(cells["drag-after"]), [],
                         "the Return left the candidate pose in the session (%r): a candidate that was written is"
                         " gone" % (cells["drag-after"].get("gesture_bones"),))
        self.assertEqual(cells["drag-after-release"]["dirty"], cells["drag-before"]["dirty"],
                         "the candidate pose moved the dirtiness of the session (%r -> %r): it is not an edit"
                         % (cells["drag-before"]["dirty"], cells["drag-after-release"]["dirty"]))
        self.assertEqual(cells["drag-after"]["dirty"], True,
                         "the Return wrote a key and the project is still clean: the key is an edit")
        edits = gizmo_edits(self.none_blob)
        printed = steps_of(self.none_blob)
        moves = [index for index, step in printed.items() if step["command"] == "pointer_move"]
        releases = sorted(index for index, step in printed.items() if step["command"] == "pointer_release")
        returns = sorted(index for index, step in printed.items() if step["command"] == "keypose")
        self.assertGreaterEqual(len(moves), 2, "the script drove no pointer moves at all")
        self.assertTrue(releases, "the script never released the drag")
        self.assertTrue(returns, "the script never pressed Return")
        for index in moves:
            self.assertEqual(edits.get(index, {}).get("wrote", 0), 0,
                             "a dragged frame went through the write-back seam (op %d): a candidate pose is not edit"
                             " data" % index)
        for index in releases:
            self.assertEqual(edits.get(index, {}).get("wrote", 0), 0,
                             "the release went through the write-back seam (op %d): a release only ends the drag"
                             % index)
        self.assertEqual(edits.get(returns[0], {}).get("wrote"), 1,
                         "the Return did not go through the write-back seam exactly once (op %d): %r"
                         % (returns[0], edits.get(returns[0])))
        print("[t192] C: undo depth 0 on both dragged frames and at the release, %r after the Return, 0 kept by the"
              " cancel; the seam wrote at op %r and no dragged frame wrote"
              % (cells["drag-after"]["undo_depth"], returns[0]))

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
        self.assertEqual(holding(cells["cancel-after"]), [], cells["cancel-after"])
        cancels = [index for index, step in steps_of(self.none_blob).items()
                   if step["command"] == "pointer_cancel"]
        self.assertTrue(cancels, "the script never cancelled the modal drag")
        self.assertEqual(gizmo_edits(self.none_blob).get(max(cancels), {}).get("attempted", 0), 0,
                         "cancelling reached the write-back seam")
        print("[t192] A/C: cancel child %r -> %r -> %r" % (rest, dragged, after))

    def test_a_physics_driven_bone_is_refused_by_name_and_nothing_is_written(self):
        """六：同一个脚本、两份 profile：物理下回车被拒绝，关掉物理同一条手势写得下去。"""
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
        self.assertEqual((number(physics["physics-after"], "undo_cursor"),
                          number(physics["physics-before"], "undo_cursor")),
                         (number(physics["physics-before"], "undo_cursor"),
                          number(physics["physics-before"], "undo_cursor")),
                         "keying a physics-driven bone moved the undo cursor")
        self.assertIsInstance(physics["physics-before"].get("keys"), list, physics["physics-before"])
        self.assertEqual(sorted(set(physics["physics-after"]["keys"]) - set(physics["physics-before"]["keys"])), [],
                         "the refused Return wrote a key anyway: the keys went %r -> %r"
                         % (physics["physics-before"].get("keys"), physics["physics-after"].get("keys")))
        refused = [step for step in steps_of(self.physics_blob).values() if step["status"] == "refused"]
        self.assertTrue(refused, "the physics arm refused nothing at all:\n%s" % self.physics_blob[-4000:])
        self.assertTrue(physics["physics-after"].get("refused") is True,
                        "the Return on the physics-driven bone reported no refusal: %r"
                        % (physics["physics-after"],))
        plain_before = number(plain["physics-before"], "undo_cursor")
        self.assertEqual(number(plain["physics-after"], "undo_cursor"), plain_before + 1,
                         "the same gesture on the same bone with physics off wrote no key (undo cursor %r -> %r):"
                         " the refusal is not about physics, it is about the bone"
                         % (plain_before, plain["physics-after"]["undo_cursor"]))
        self.assertIsInstance(plain["physics-before"].get("keys"), list, plain["physics-before"])
        self.assertEqual(sorted(set(plain["physics-after"]["keys"]) - set(plain["physics-before"]["keys"])),
                         [PHYSICS_FRAME],
                         "the same gesture on the same bone with physics off wrote no key at frame %d: the keys"
                         " went %r -> %r" % (PHYSICS_FRAME, plain["physics-before"].get("keys"),
                                             plain["physics-after"].get("keys")))
        print("[t192] F: refused with physics on (undo %r -> %r), written with physics off (undo %r -> %r)"
              % (rest_before, physics["physics-after"]["undo_depth"],
                 plain_before, plain["physics-after"]["undo_depth"]))

    def test_the_beat_walks_the_cursor_and_takes_the_candidate_pose_with_it(self):
        """八（票 04 报上来的那一格，票 03 改过口径）：按住拖过三拍 —— 每拍走一格游标，走一格就丢掉候选姿态，
        指针那几帧于是被点名拒绝、撤销栈不涨；回车恰一条撤销项，键落在回车时站的那一帧上。"""
        cells = self.cells
        before = cells["ride-before"]
        held = cells["ride-held"]
        beats = [cells["ride-beat-%d" % index] for index in range(1, RIDE_BEATS + 1)]
        after = cells["ride-after"]

        self.assertEqual(number(held, "frame"), RIDE_FRAME, held)
        self.assertIs(held.get("dragged"), True,
                      "the grab plus one move did not hold a drag (the move was refused): %r" % (held,))
        self.assertEqual(holding(held), ["支点"],
                         "the grab plus one move did not hold a candidate pose (gesture_bones %r): the drag arm"
                         " this criterion reads was never open" % (held.get("gesture_bones"),))
        self.assertEqual(number(held, "undo_depth"), number(before, "undo_depth"),
                         "a dragged frame put something on the undo stack (%r -> %r)"
                         % (before.get("undo_depth"), held.get("undo_depth")))

        #   一、播放的每一拍推一格游标；推一格就是移动帧，而移动帧丢掉候选姿态（移动帧只有这一种）。
        for index, beat in enumerate(beats, 1):
            frame = RIDE_FRAME + index
            self.assertEqual(number(beat["walked"], "frame"), frame,
                             "beat %d did not walk the cursor one frame (%r)" % (index, beat["walked"]))
            self.assertEqual(holding(beat["walked"]), [],
                             "beat %d kept the candidate pose (gesture_bones %r): a beat walks the cursor, and a"
                             " cursor move drops the candidate pose" % (index, beat["walked"].get("gesture_bones")))
            self.assertEqual(number(beat, "frame"), frame,
                             "beat %d left the cursor on frame %r instead of frame %d (%r): the read of that"
                             " beat's picture did not keep the cursor on the frame the beat walked to"
                             % (index, beat.get("frame"), frame, beat))
            self.assertEqual(holding(beat), [],
                             "beat %d left a candidate pose held (gesture_bones %r)"
                             % (index, beat.get("gesture_bones")))
            self.assertEqual(number(beat, "undo_depth"), number(held, "undo_depth"),
                             "beat %d put the candidate pose on the undo stack (%r -> %r)"
                             % (index, held.get("undo_depth"), beat.get("undo_depth")))
            self.assertTrue(beat["playing"]["ok"], "the play of beat %d did not run: %r" % (index, beat["playing"]))
            self.assertEqual(beat["playing"]["widget_frame"], frame,
                             "the widget's cursor is not on the frame the beat walked to (%r)" % (beat["playing"],))
            self.assertEqual(beat["playing"]["session_frame"], frame,
                             "the widget's cursor and the session's frame parted during beat %d (%r)"
                             % (index, beat["playing"]))

        #   二、回车：恰一条撤销项，写在回车时站的那一帧上。
        release_frame = number(after, "frame")
        self.assertEqual(release_frame, RIDE_FRAME + RIDE_BEATS,
                         "the Return happened on frame %r instead of the frame the drag had been walked to (%d)"
                         % (release_frame, RIDE_FRAME + RIDE_BEATS))
        self.assertEqual(number(after, "undo_depth"), number(held, "undo_depth") + 1,
                         "the Return did not land exactly one undo entry (depth %r -> %r)"
                         % (held.get("undo_depth"), after.get("undo_depth")))
        self.assertIs(after.get("return_ok"), True,
                      "the Return of the modal drag was refused, so it wrote nothing: %r" % (after,))
        self.assertEqual(holding(after), [],
                         "after the Return a candidate pose is still held (gesture_bones %r): the gesture outlived"
                         " the write" % (after.get("gesture_bones"),))
        self.assertIsInstance(after.get("keys"), list, after)
        self.assertIsInstance(held.get("keys"), list, held)
        gained = sorted(set(after["keys"]) - set(held["keys"]))
        self.assertEqual(gained, [release_frame],
                         "the key did not land on the frame the drag stood on at the Return: the rows' key frames"
                         " went %r -> %r (gained %r, the standing frame is %d)"
                         % (held.get("keys"), after.get("keys"), gained, release_frame))
        print("[t192] B: %d beat(s) while the drag was held: frames %r, gesture %r, undo %r;"
              " the Return wrote frame %d and the row's keys went %r -> %r"
              % (RIDE_BEATS, [beat.get("frame") for beat in beats],
                 [beat.get("gesture_bones") for beat in beats], [beat.get("undo_depth") for beat in beats],
                 release_frame, held.get("keys"), after.get("keys")))


READ_PHASES = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']\n"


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
    """相位表那条读数：一次手势里重放只在回车那一下涨，拖动帧与松手一格都不涨；装配一帧一次。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t192-beats", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all:\n%s" % "\n".join(cls.port.lines)[-4000:])
        cls.script(door_script(MODEL, MOTION) +
                   "mmdm.invoke_operator('set_preview', name='export')['data']\n"
                   "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                   "mmdm.invoke_operator('select_bone', index=%d)['data']\n"
                   "print('OPEN', mmdm.invoke_operator('state')['data'])" % (DRAG_FRAME, BONE))
        cls.pivot = cls.bracket("pivot", "mmdm.invoke_operator('pixel_of', bone=%d)['data']" % BONE)
        cls.press = cls.bracket(
            "press",
            "p = mmdm.invoke_operator('pixel_of', bone=%d)['data']\n"
            "mmdm.invoke_operator('gizmo_mouse', phase='press', x=p['pixel_x'], y=p['pixel_y'])['ok']" % BONE)
        cls.frame_one = cls.bracket("frame-1", cls.dragged(0))
        cls.frame_two = cls.bracket("frame-2", cls.dragged(1))
        cls.release = cls.bracket("release", "mmdm.invoke_operator('gizmo_mouse', phase='release', x=%r, y=%r)['ok']"
                                  % (MODAL_PIXEL[0] + SECOND_PIXELS, MODAL_PIXEL[1]))
        cls.returned = cls.bracket("return", "mmdm.invoke_operator('viewport_key', key='return')['ok']")

    @classmethod
    def dragged(cls, step):
        pixels = (MODAL_PIXEL[0] + FIRST_PIXELS if step == 0 else MODAL_PIXEL[0] + SECOND_PIXELS, MODAL_PIXEL[1])
        return "mmdm.invoke_operator('gizmo_mouse', phase='move', x=%r, y=%r)['ok']" % pixels

    @classmethod
    def script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def phases(cls):
        answer = run_code(cls.port.port, READ_PHASES)
        if answer.get("status") != "ok":
            raise AssertionError("the phase table did not run: %s" % answer.get("message"))
        return phase_calls(answer.get("result"))

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.script(code)
        after = cls.phases()
        record = {"label": label, "answer": answer, "delta": phase_delta(before, after)}
        print("[t192] bracket %-8s status=%r replay=%r assembly=%r resident=%r"
              % (label, answer.get("status"), record["delta"].get(REPLAY_PHASE),
                 record["delta"].get(ASSEMBLY_PHASE), record["delta"].get(RESIDENT_PHASE)))
        return record

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_replay_happens_once_at_the_return_and_never_on_a_frame(self):
        """四：拖动帧与松手那一拍的 phases 里重放是 0；回车那一拍涨（整模型摘要就在那一格里算）。"""
        for label in ("press", "frame-1", "frame-2", "release"):
            record = self.brackets()[label]
            self.assertEqual(record["answer"].get("status"), "ok", "the %s bracket did not run: %r"
                             % (label, str(record["answer"].get("message"))[:400]))
            self.assertEqual(record["delta"].get(REPLAY_PHASE, 0), 0,
                             "the %s bracket replayed the world (evaluation_replay=%r): a dragged frame and a release"
                             " must not replay anything" % (label, record["delta"].get(REPLAY_PHASE)))
        written = self.brackets()["return"]
        self.assertGreaterEqual(written["delta"].get(REPLAY_PHASE, 0), 1,
                                "the Return replayed nothing at all (evaluation_replay=%r): the edit never reached"
                                " the world" % written["delta"].get(REPLAY_PHASE))
        print("[t192] D: replay per bracket %r"
              % ({label: record["delta"].get(REPLAY_PHASE) for label, record in self.brackets().items()},))

    def brackets(self):
        return {"press": self.press, "frame-1": self.frame_one, "frame-2": self.frame_two,
                "release": self.release, "return": self.returned, "pivot": self.pivot}

    def test_the_world_keeps_running_while_a_drag_is_open_in_the_real_time_preview(self):
        """七：实时预览下拖动开着的时候常驻拍照走，而拖动帧自己不推世界、不重放。"""
        self.script("mmdm.invoke_operator('set_preview', name='real-time')['data']\n"
                    "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                    "mmdm.invoke_operator('select_bone', index=%d)['data']" % (DRAG_FRAME, BONE))
        started = self.script("mmdm.invoke_operator('viewport_key', key='g')['ok']")
        self.assertEqual(started.get("status"), "ok", str(started.get("message"))[:400])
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
