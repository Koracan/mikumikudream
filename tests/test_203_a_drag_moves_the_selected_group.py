#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起三个窗口进程（一趟不跑物理的整串、一趟只读状态行的释放、一趟跑物理的那一棵骨），
#   所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""一次拖拽动全部选中的骨，回车把整组写成键。

判的都是产品自报的读数与盘上的产物字节：会话状态那份机读答案（selected_bones / gesture_bones /
undo_depth / undo_cursor / dirty）、行模型里的键帧、pixel_of 读的世界位置、状态栏那一行，以及
export_baked_vmd 写出来的 VMD 字节（每根骨在那一帧的键空间数从字节里读，期望值来自资产里作者的键与
以上一次手势自己写下的键）。

一、平移：选中三根骨拖一次，三根都进候选（gesture_bones 是整组）；回车之后三根都落键，每根键里的位移
   等于世界增量按它自己的父骨世界旋转共轭回来的那一份（三根各不相同）。
二、旋转：同一组再转一次，每根骨的平移键一个字节都不动（没有绕一个公共枢轴的那种"用位移换旋转"），
   三根的世界旋转增量是同一个（同一世界轴上的同一个角），而每根的局部四元数各按自己的父骨换算。
三、选中三根、只挪了其中一根再回车：三根都落键；挪过的那根用候选值，另两根等于这一帧求值出来的姿态
   （未动的那根没有键时就是 0 / 单位四元数，有键时等于原动作的键）。
四、那一次落笔恰好一条撤销项，一次撤销把整组撤干净（撤销之后导出的字节与落笔前逐位相同）。
五、一根骨都没选中时回车具名拒绝，撤销栈不动。
六、组里夹着一根物理骨骼时整条拒绝、点名是它、一条键都不写；把那一根从组里拿掉之后同一串写得下去。
七、IK 链头被旋转手势写键时整条拒绝、点名是它、一条键都不写；把链头从组里拿掉之后写得下去。
八、状态行只说机器可读的那几格，其中 candidate_poses 说此刻有几根骨握着候选姿态：没拖之前是 0，拖一根还
   没回车是 1，Esc 放下之后回到 0，拖三根是 3，回车把键写下去之后是 0。this drag moved N bones 与候选那一句
   散文都不许出现在任何一条状态行里。这一条单独起一个窗口并关掉 MMDM_WINDOW_SYNC_HALF：脚本入口在每一条
   "做一次"的调用之后会把状态行按会话状态重写一遍，真实鼠标那条路上没有这第二写。注入只关掉这第二个写者，
   判据读的仍是产品自己写出的那一行。

判不了的：模型实例被转过 180° 时的那一臂（这条路上没有产品面能摆出非恒等的实例变换，那条换算由
test_200 用父骨旋转判）；"每根绕自己的关节"在子骨上的世界轨迹（FK 下父骨一转，子骨当然绕着父骨走，
这里判的是它自己的平移键没变、世界旋转增量相同）；物理那一臂的键里数值（它被整条拒绝，没有键可读）。
"""
import json
import math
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

import fixture_bytes  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t203-a-drag-moves-the-selected-group")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "content-rich.vmd")
IK_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
IK_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#   内容豊富：0 全ての親 / 9 センター / 10 上半身 / 11 首 / 12 頭。10 -> 11 -> 12 是一条父子链，三根都没有
#   付与也没有 IK，刚体一个都没有。
CENTER = 9
UPPER = 10
NECK = 11
HEAD = 12
#   single-leg-ik：4 左つま先 / 5 左足ＩＫ（链头）。4 不是那条 IK 的链节，5 是链头；IK 在第 20 帧是开着的。
IK_NORMAL = 4
IK_BONE = 5
IK_FRAME = 20
#   single-joint-pendulum：1 支点 / 2 棒（带刚体，物理在第 5 帧驱动它）/ 3 先端。
PIVOT = 1
PHYSICS_BONE = 2
TIP = 3
PHYSICS_FRAME = 5
FRAME = 0

#   模态 G / R 从"指针最后停的地方"（这一段之前那次拖动挪到的像素）起手，所以这里只点名终点；
#   每一条终点都与上一条不同，于是每一下都真的转/挪了一个不是 0 的量。
STATUS_1_END = (300.0, 240.0)
STATUS_3_END = (340.0, 260.0)
PARTIAL_END = (300.0, 250.0)
ROTATE_UPPER_END = (600.0, 200.0)
ROTATE_NECK_END = (240.0, 200.0)
TRANSLATE_END = (320.0, 260.0)
ROTATE_GROUP_END = (360.0, 260.0)
IK_END = (340.0, 260.0)
IK_GOOD_END = (300.0, 240.0)

MARK = "T203 "
STATUS = re.compile(r"^\[STATUS\] window op (?P<index>\d+) .*?statusbar=(?P<bar>.*)$")
STATUS_CELL = re.compile(r"(?P<name>[a-z_]+)=(?P<value>\S*)")
#: 状态行里不许再出现的那两句散文（两个时态的拖拽计数，以及候选那一句的三个片段）。
STATUS_PROSE = ("this drag moves", "this drag moved", "holds a candidate pose", "hold candidate poses",
                "waits to be keyed")
#: 这一趟每一步落在哪一格上（STATUS_SCRIPT 的调用顺序）：那几步的 candidate_poses 是这条判据读的东西。
#   开场那三次调用（空工程 -> 追加一份模型 -> 装上动作）占前三个位置。
STATUS_ONE_GRAB = 4
STATUS_ONE_RELEASE = 6
STATUS_ESCAPE = 7
STATUS_THREE_RELEASE = 13
STATUS_AFTER_RETURN = 14
EPSILON = 2.0e-4
INJECTIONS = ("MMDM_WINDOW_SYNC_HALF", "MMDM_GIZMO_HIT_NEAREST", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE",
              "MMDM_EDIT_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND")


def script_text():
    return r"""
import json
import os
import mmdm

MODEL = @MODEL@
MOTION = @MOTION@
IK_MODEL = @IK_MODEL@
IK_MOTION = @IK_MOTION@
BASE = @BASE@
FRAME = @FRAME@
IK_FRAME = @IK_FRAME@
CENTER, UPPER, NECK, HEAD = @CENTER@, @UPPER@, @NECK@, @HEAD@
IK_NORMAL, IK_BONE = @IK_NORMAL@, @IK_BONE@
STATUS_1_END = (@STATUS_1_END@)
STATUS_3_END = (@STATUS_3_END@)
PARTIAL_END = (@PARTIAL_END@)
ROTATE_UPPER_END = (@ROTATE_UPPER_END@)
ROTATE_NECK_END = (@ROTATE_NECK_END@)
TRANSLATE_END = (@TRANSLATE_END@)
ROTATE_GROUP_END = (@ROTATE_GROUP_END@)
IK_END = (@IK_END@)
IK_GOOD_END = (@IK_GOOD_END@)


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
        data = answer.get("data")
        return {"ok": bool(answer.get("ok")),
                "data": data if isinstance(data, dict) else {},
                "said": " ".join(str(line) for line in (answer.get("log") or []))}
    except BaseException as exc:
        return {"ok": False, "data": {}, "said": str(exc).replace(chr(10), " ")}


def say(tag, **cells):
    print("T203 " + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


def st():
    cells = named("state")
    return {"depth": cells.get("undo_depth"), "cursor": cells.get("undo_cursor"),
            "dirty": cells.get("dirty"), "sel": cells.get("selected_bone"),
            "set": cells.get("selected_bones"), "held": cells.get("gesture_bones"),
            "candidate_poses": cells.get("candidate_poses")}


def world(bone):
    read = named("pixel_of", bone=bone)
    return [read.get("world_x"), read.get("world_y"), read.get("world_z")]


def keys(bone):
    model = named("row_model")
    wanted = "bone:%d" % bone
    for row in model.get("rows") or []:
        if row.get("identity") == wanted:
            return row.get("key_frames")
    return None


def select(bone, mode=None):
    params = {"row": "bone:%d" % bone}
    if mode is not None:
        params["mode"] = mode
    return trying("select_row", **params)


def clear_the_selection():
    return trying("select_row", row="model:0")


def export(tag):
    return trying("export_baked_vmd", path=os.path.join(BASE, tag + ".vmd"))


def returned():
    return trying("viewport_key", key="return")


def escape():
    return trying("viewport_key", key="escape")


def gesture(kind, end):
    # 一次模态拖拽：按键从指针最后停的地方起手，再挪到 end（不松手）。
    began = trying("viewport_key", key=kind)
    moved = trying("gizmo_mouse", phase="move", x=end[0], y=end[1])
    return {"began": began, "moved": moved}


def worlds():
    return {"upper": world(UPPER), "neck": world(NECK), "head": world(HEAD)}


def group_keys():
    return {"upper": keys(UPPER), "neck": keys(NECK), "head": keys(HEAD)}


for _name, _params in DOOR_ARGS:
    named(_name, **_params)
trying("set_preview", name="export")
trying("set_frame", frame=FRAME)
say("opened", **st())
say("export-original", ok=export("original")["ok"])

#   一、只挪了一根的那条手势：候选只在它身上，回车写的仍是选中的整组。
select(UPPER)
gesture("g", PARTIAL_END)
say("partial-held", **worlds(), keys=group_keys(), **st())
select(NECK, "add")
select(HEAD, "add")
say("partial-selected", before=worlds(), keys=group_keys(), **st())
answer = returned()
say("partial-written", ok=answer["ok"], said=answer["said"], after=worlds(), keys=group_keys(), **st())
say("export-partial", ok=export("partial-after")["ok"])
trying("undo")
say("partial-undone", **st())
say("export-partial-undone", ok=export("partial-undone")["ok"])

#   二、一根骨都没选中：具名拒绝，撤销栈不动。
clear_the_selection()
escape()
answer = returned()
say("empty-refusal", ok=answer["ok"], said=answer["said"], **st())

#   三、先给两层父骨各写一个旋转键（单骨手势），再让整组平移：三根键里的数各不相同。
select(UPPER)
gesture("r", ROTATE_UPPER_END)
answer = returned()
say("rotate-upper", ok=answer["ok"], said=answer["said"], **st())
select(NECK)
gesture("r", ROTATE_NECK_END)
answer = returned()
say("rotate-neck", ok=answer["ok"], said=answer["said"], **st())
say("export-rot-baseline", ok=export("rot-baseline")["ok"], **st())

select(UPPER)
select(NECK, "add")
select(HEAD, "add")
say("translate-before", before=worlds(), keys=group_keys(), **st())
gesture("g", TRANSLATE_END)
say("translate-held", during=worlds(), **st())
answer = returned()
say("translate-written", ok=answer["ok"], said=answer["said"], after=worlds(), keys=group_keys(), **st())
say("export-translate", ok=export("translate-after")["ok"])
trying("undo")
say("translate-undone", **st())
say("export-translate-undone", ok=export("translate-undone")["ok"])

#   四、整组旋转：平移键一个字节都不动，三根的世界旋转增量相同。
say("rotate-before", before=worlds(), keys=group_keys(), **st())
gesture("r", ROTATE_GROUP_END)
say("rotate-held", during=worlds(), **st())
answer = returned()
say("rotate-written", ok=answer["ok"], said=answer["said"], after=worlds(), keys=group_keys(), **st())
say("export-rotate", ok=export("rotate-after")["ok"])
trying("undo")
say("rotate-undone", **st())
say("export-rotate-undone", ok=export("rotate-undone")["ok"])

#   五、组里夹着 IK 链头，一圈旋转写键：整条拒绝并点名；把链头拿掉之后同一串写得下去。
for _name, _params in DOOR_ARGS_IK:
    named(_name, **_params)
trying("set_frame", frame=IK_FRAME)
say("ik-opened", **st(), normal_keys=keys(IK_NORMAL), ik_keys=keys(IK_BONE))
say("export-ik-before", ok=export("ik-before")["ok"])
select(IK_NORMAL)
select(IK_BONE, "add")
gesture("r", IK_END)
say("ik-held", **st())
answer = returned()
say("ik-refusal", ok=answer["ok"], said=answer["said"], **st(),
    normal_keys=keys(IK_NORMAL), ik_keys=keys(IK_BONE))
say("export-ik-after", ok=export("ik-after")["ok"])
select(IK_BONE, "remove")
gesture("r", IK_GOOD_END)
answer = returned()
say("ik-without-head", ok=answer["ok"], said=answer["said"], **st(), normal_keys=keys(IK_NORMAL))
"""


PENDULUM_SCRIPT = r"""
import json
import mmdm

MODEL = @MODEL@
MOTION = @MOTION@
PIVOT, PHYSICS_BONE, TIP = @PIVOT@, @PHYSICS_BONE@, @TIP@
FRAME = @PHYSICS_FRAME@


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
        data = answer.get("data")
        return {"ok": bool(answer.get("ok")),
                "data": data if isinstance(data, dict) else {},
                "said": " ".join(str(line) for line in (answer.get("log") or []))}
    except BaseException as exc:
        return {"ok": False, "data": {}, "said": str(exc).replace(chr(10), " ")}


def say(tag, **cells):
    print("T203 " + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


def st():
    cells = named("state")
    return {"depth": cells.get("undo_depth"), "cursor": cells.get("undo_cursor"),
            "set": cells.get("selected_bones"), "held": cells.get("gesture_bones"),
            "candidate_poses": cells.get("candidate_poses")}


def keys(bone):
    model = named("row_model")
    wanted = "bone:%d" % bone
    for row in model.get("rows") or []:
        if row.get("identity") == wanted:
            return row.get("key_frames")
    return None


def select(bone, mode=None):
    params = {"row": "bone:%d" % bone}
    if mode is not None:
        params["mode"] = mode
    return trying("select_row", **params)


def returned():
    return trying("viewport_key", key="return")


for _name, _params in DOOR_ARGS_PENDULUM:
    named(_name, **_params)
trying("set_preview", name="export")
trying("set_frame", frame=FRAME)
select(PIVOT)
select(PHYSICS_BONE, "add")
select(TIP, "add")
say("physics-before", keys=[keys(PIVOT), keys(PHYSICS_BONE), keys(TIP)], **st())
answer = returned()
say("physics-refusal", ok=answer["ok"], said=answer["said"],
    keys=[keys(PIVOT), keys(PHYSICS_BONE), keys(TIP)], **st())
select(PHYSICS_BONE, "remove")
answer = returned()
say("physics-without", ok=answer["ok"], said=answer["said"], keys=[keys(PIVOT), keys(TIP)], **st())
"""

STATUS_SCRIPT = r"""
import mmdm

MODEL = @MODEL@
MOTION = @MOTION@
UPPER, NECK, HEAD = @UPPER@, @NECK@, @HEAD@
STATUS_1_END = (@STATUS_1_END@)
STATUS_3_END = (@STATUS_3_END@)


def select(bone, mode=None):
    params = {"row": "bone:%d" % bone}
    if mode is not None:
        params["mode"] = mode
    mmdm.invoke_operator("select_row", **params)


def release(end):
    mmdm.invoke_operator("viewport_key", key="g")
    mmdm.invoke_operator("gizmo_mouse", phase="move", x=end[0], y=end[1])
    mmdm.invoke_operator("gizmo_mouse", phase="release", x=end[0], y=end[1])


def returned():
    mmdm.invoke_operator("viewport_key", key="return")


for _name, _params in DOOR_ARGS:
    mmdm.invoke_operator(_name, **_params)
select(UPPER)
release(STATUS_1_END)
mmdm.invoke_operator("viewport_key", key="escape")
select(UPPER)
select(NECK, "add")
select(HEAD, "add")
release(STATUS_3_END)
returned()
"""


SCRIPT_VALUES = (
    ("DOOR_ARGS_IK", repr(tuple(door(IK_MODEL, IK_MOTION)))),
    ("DOOR_ARGS_PENDULUM", repr(tuple(door(PENDULUM_MODEL, PENDULUM_MOTION)))),
    ("DOOR_ARGS", repr(tuple(door(MODEL, MOTION)))),
    ("@MODEL@", repr(MODEL)),
    ("@MOTION@", repr(MOTION)),
    ("@IK_MODEL@", repr(IK_MODEL)),
    ("@IK_MOTION@", repr(IK_MOTION)),
    ("@BASE@", repr(TMP)),
    ("@FRAME@", str(FRAME)),
    ("@IK_FRAME@", str(IK_FRAME)),
    ("@CENTER@", str(CENTER)),
    ("@UPPER@", str(UPPER)),
    ("@NECK@", str(NECK)),
    ("@HEAD@", str(HEAD)),
    ("@IK_NORMAL@", str(IK_NORMAL)),
    ("@IK_BONE@", str(IK_BONE)),
    ("@STATUS_1_END@", "%r, %r" % STATUS_1_END),
    ("@STATUS_3_END@", "%r, %r" % STATUS_3_END),
    ("@PARTIAL_END@", "%r, %r" % PARTIAL_END),
    ("@ROTATE_UPPER_END@", "%r, %r" % ROTATE_UPPER_END),
    ("@ROTATE_NECK_END@", "%r, %r" % ROTATE_NECK_END),
    ("@TRANSLATE_END@", "%r, %r" % TRANSLATE_END),
    ("@ROTATE_GROUP_END@", "%r, %r" % ROTATE_GROUP_END),
    ("@IK_END@", "%r, %r" % IK_END),
    ("@IK_GOOD_END@", "%r, %r" % IK_GOOD_END),
)

PENDULUM_VALUES = (
    ("DOOR_ARGS_PENDULUM", repr(tuple(door(PENDULUM_MODEL, PENDULUM_MOTION)))),
    ("@MODEL@", repr(PENDULUM_MODEL)),
    ("@MOTION@", repr(PENDULUM_MOTION)),
    ("@PIVOT@", str(PIVOT)),
    ("@PHYSICS_BONE@", str(PHYSICS_BONE)),
    ("@TIP@", str(TIP)),
    ("@PHYSICS_FRAME@", str(PHYSICS_FRAME)),
)


def filled(text, values):
    for name, value in values:
        text = text.replace(name, value)
    return text


def script_file(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def run_the_window(name, source, profile, extra_env=None):
    environment = gui_environment()
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.update(extra_env or {})
    argv = [environment.exe, "python", "--profile", profile, "--script", script_file(name, source)]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def readings(blob):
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
    bars = {}
    for raw in (blob or "").splitlines():
        match = STATUS.match(raw)
        if match is not None:
            bars[int(match.group("index"))] = match.group("bar")
    return bars


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def key_table(path):
    parsed = fixture_bytes.vmd(read_bytes(path))
    return {(key["name"], key["frame"]): key for key in parsed["bone_keys"]}


def key_at(table, name, frame=FRAME):
    return table.get((name, frame))


def position_of(table, name):
    key = key_at(table, name)
    return tuple(key["position"]) if key is not None else (0.0, 0.0, 0.0)


def rotation_of(table, name):
    key = key_at(table, name)
    return tuple(key["rotation"]) if key is not None else (0.0, 0.0, 0.0, 1.0)


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def rotate(q, v):
    point = (v[0], v[1], v[2], 0.0)
    out = qmul(qmul(q, point), qconj(q))
    return (out[0], out[1], out[2])


def close(a, b, what):
    scale = max(abs(a), abs(b), 1.0)
    if abs(a - b) > EPSILON * scale:
        raise AssertionError("%s: %r != %r" % (what, a, b))


def same_vector(got, wanted, what):
    if got is None or wanted is None or len(got) != len(wanted):
        raise AssertionError("%s: no pair to compare (%r vs %r)" % (what, got, wanted))
    for axis in range(len(got)):
        close(float(got[axis]), float(wanted[axis]), "%s (axis %d)" % (what, axis))


def same_rotation(got, wanted, what):
    if got is None or wanted is None:
        raise AssertionError("%s: no pair to compare (%r vs %r)" % (what, got, wanted))
    dot = sum(float(a) * float(b) for a, b in zip(got, wanted))
    if abs(abs(dot) - 1.0) > 1.0e-3:
        raise AssertionError("%s: %r is not the same rotation as %r (dot %r)" % (what, got, wanted, dot))


def vector_problems(got, wanted, what):
    problems = []
    try:
        same_vector(got, wanted, what)
    except AssertionError as exc:
        problems.append(str(exc))
    return problems


def group_key_problems(before, after, names, parents, world_delta):
    """每根骨的位移键 == 世界增量按它自己的父骨世界旋转共轭回来的那一份；三份互不相同。"""
    problems = []
    deltas = {}
    for name in names:
        expected = rotate(qconj(parents[name]), world_delta)
        got = tuple(a - b for a, b in zip(position_of(after, name), position_of(before, name)))
        deltas[name] = got
        problems += vector_problems(got, expected, "the key delta of %r is not the world step in its parent frame"
                                    % (name,))
    for left in range(len(names)):
        for right in range(left + 1, len(names)):
            a, b = names[left], names[right]
            if all(abs(x - y) <= EPSILON * max(abs(x), abs(y), 1.0) for x, y in zip(deltas[a], deltas[b])):
                problems.append("the keys of %r and %r carry the same numbers (%r): the parent conversions were"
                                " not each bone's own" % (a, b, deltas[a]))
    return problems


def world_rotation_problems(before, after, names, chain):
    """每根骨自己贡献的世界旋转增量是同一个（同一世界轴上的同一个角），而平移键一个都不动。

    键空间里装的是局部四元数：一根骨自己那一下 = 父骨世界旋转 * (写后局部 * 写前局部的共轭) * 父骨世界的共轭。
    父骨也在这一组里时，子骨的世界朝向当然还会再叠上父骨那一下 —— 那是 FK，不是"绕一个公共枢轴"。
    """
    problems = []
    deltas = []
    for name in names:
        parent_world = center_chain(before, chain, name)
        local_delta = qmul(rotation_of(after, name), qconj(rotation_of(before, name)))
        deltas.append(qmul(qmul(parent_world, local_delta), qconj(parent_world)))
        problems += vector_problems(position_of(after, name), position_of(before, name),
                                    "the translation key of %r moved although this was a rotation gesture" % (name,))
    for index in range(1, len(names)):
        try:
            same_rotation(deltas[index], deltas[0], "the world rotation contribution of %r is not the group's"
                          % (names[index],))
        except AssertionError as exc:
            problems.append(str(exc))
    if abs(deltas[0][3]) > 1.0 - 1.0e-4:
        problems.append("the group rotation wrote the identity: this arm judges nothing")
    return problems


def center_chain(table, chain, name):
    """这根骨的父链世界旋转：chain 从最上面那根父骨一直排到 name 的父骨。"""
    world = (0.0, 0.0, 0.0, 1.0)
    parents = chain[name]
    for parent in parents:
        world = qmul(world, rotation_of(table, parent))
    return world


def refusal_problems(cells, bone_name, depth_before):
    problems = []
    if cells.get("ok") is not False:
        problems.append("the Return was not refused: %r" % (cells.get("ok"),))
    said = str(cells.get("said") or "")
    if bone_name not in said:
        problems.append("the refusal does not name %r: %r" % (bone_name, said[:300]))
    if "NOTHING was written" not in said:
        problems.append("the refusal does not say nothing was written: %r" % (said[:300],))
    if cells.get("depth") != depth_before:
        problems.append("the refused Return moved the undo stack (%r -> %r)"
                        % (depth_before, cells.get("depth")))
    return problems


def candidates(cells):
    value = cells.get("candidate_poses")
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("the reading 'candidate_poses' is not an integer in %r" % (cells,))
    return value


def log_problems(blob):
    problems = []
    for line in (blob or "").splitlines():
        if not line.startswith("[STEP] "):
            continue
        for sentence in ("waits to be keyed", "holds a candidate pose", "hold candidate poses"):
            if sentence in line:
                problems.append("a log line still carries the candidate prose %r: %r"
                                % (sentence, line[:400]))
    return problems


def status_cells(bar):
    return {match.group("name"): match.group("value")
            for match in STATUS_CELL.finditer(str(bar).split("; ")[0])}


def status_problems(bars):
    problems = []
    for label, index, wanted in (("before the drag", STATUS_ONE_GRAB, 0),
                                 ("one dragged bone before the Return", STATUS_ONE_RELEASE, 1),
                                 ("after Esc dropped it", STATUS_ESCAPE, 0),
                                 ("three dragged bones before the Return", STATUS_THREE_RELEASE, 3),
                                 ("after the Return wrote the keys", STATUS_AFTER_RETURN, 0)):
        bar = bars.get(index)
        if bar is None:
            problems.append("%s left no status-bar line behind" % label)
            continue
        got = status_cells(bar).get("candidate_poses")
        if got != str(wanted):
            problems.append("%s: the status line reads candidate_poses=%r, expected %r: %r"
                            % (label, got, wanted, str(bar)[:300]))
    for index in sorted(bars):
        bar = str(bars[index])
        for sentence in STATUS_PROSE:
            if sentence in bar:
                problems.append("the status line of op #%d carries the prose %r: %r"
                                % (index, sentence, bar[:300]))
    return problems


class ADragMovesTheSelectedGroup(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window("the-selected-group.py", filled(script_text(), SCRIPT_VALUES), "none")
        cls.blob = text_of(cls.proc)
        cls.cells = readings(cls.blob)
        cls.status = status_lines(cls.blob)
        wanted = ("opened", "export-original",
                  "partial-held", "partial-selected", "partial-written", "export-partial",
                  "partial-undone", "export-partial-undone", "empty-refusal",
                  "rotate-upper", "rotate-neck", "export-rot-baseline",
                  "translate-before", "translate-held", "translate-written", "export-translate",
                  "translate-undone", "export-translate-undone",
                  "rotate-before", "rotate-held", "rotate-written", "export-rotate",
                  "rotate-undone", "export-rotate-undone",
                  "ik-opened", "export-ik-before", "ik-held", "ik-refusal", "export-ik-after",
                  "ik-without-head")
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-5000:]))
        cls.status_proc = run_the_window("the-status-line.py", filled(STATUS_SCRIPT, SCRIPT_VALUES), "none",
                                         {"MMDM_WINDOW_SYNC_HALF": "off"})
        cls.status_blob = text_of(cls.status_proc)
        cls.status = status_lines(cls.status_blob)
        if cls.status_proc.returncode != 0:
            raise AssertionError("the status-line window answered rc=%s: %s"
                                 % (cls.status_proc.returncode, cls.status_blob[-5000:]))
        cls.physics_proc = run_the_window("the-physics-group.py", filled(PENDULUM_SCRIPT, PENDULUM_VALUES),
                                          "stable")
        cls.physics_blob = text_of(cls.physics_proc)
        cls.physics = readings(cls.physics_blob)
        missing = [tag for tag in ("physics-before", "physics-refusal", "physics-without")
                   if tag not in cls.physics]
        if missing:
            raise AssertionError("the physics script printed no %r line(s):\n%s"
                                 % (missing, cls.physics_blob[-5000:]))

    def reading(self, tag):
        if self.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (self.proc.returncode, self.blob[-5000:]))
        return self.cells[tag]

    def physics_reading(self, tag):
        if self.physics_proc.returncode != 0:
            raise AssertionError("the physics window's own Python exit answered rc=%s: %s"
                                 % (self.physics_proc.returncode, self.physics_blob[-5000:]))
        return self.physics[tag]

    def export(self, name):
        path = os.path.join(TMP, name + ".vmd")
        if not os.path.isfile(path):
            raise AssertionError("the export %r is missing, so the written keys cannot be read" % (path,))
        return key_table(path)

    #   一、平移：三根骨各按自己的父骨换算
    def test_A_a_translate_drag_moves_the_whole_group_and_each_key_uses_its_own_parent(self):
        before = self.reading("translate-before")
        held = self.reading("translate-held")
        written = self.reading("translate-written")
        self.assertEqual(held.get("held"), ["上半身", "首", "頭"],
                         "the drag did not hold a candidate pose on the whole selected group: %r"
                         % (held.get("held"),))
        self.assertEqual(candidates(held), 3,
                         "the candidate_poses cell reads %r while three bones hold a candidate pose"
                         % (held.get("candidate_poses"),))
        for name in ("upper", "neck", "head"):
            start = before["before"][name]
            during = held["during"][name]
            self.assertTrue(any(abs(float(a) - float(b)) > 1.0e-5 for a, b in zip(start, during)),
                            "the drag moved %r nowhere: a gesture moves every selected bone (%r -> %r)"
                            % (name, start, during))
        self.assertIs(written.get("ok"), True, written.get("said"))
        self.assertEqual(candidates(written), 0,
                         "the Return wrote the keys but candidate_poses still reads %r"
                         % (written.get("candidate_poses"),))
        baseline = self.export("rot-baseline")
        after = self.export("translate-after")
        names = ["上半身", "首", "頭"]
        chain = {"上半身": ["センター"], "首": ["センター", "上半身"], "頭": ["センター", "上半身", "首"]}
        parents = {name: center_chain(baseline, chain, name) for name in names}
        delta = [float(a) - float(b) for a, b in zip(written["after"]["upper"], before["before"]["upper"])]
        self.assertGreater(max(abs(value) for value in delta), 1.0e-4,
                           "the group drag moved the upper bone nowhere: this arm judges nothing (%r)"
                           % (delta,))
        problems = group_key_problems(baseline, after, names, parents, delta)
        self.assertFalse(problems, "; ".join(problems))
        for key in ("upper", "neck", "head"):
            self.assertIn(FRAME, written["keys"][key], "the bone %r got no key at this frame: %r"
                          % (key, written["keys"][key]))
        print("[t203] A: world step %r; key deltas %r" % (delta, {name: tuple(
            a - b for a, b in zip(position_of(after, name), position_of(baseline, name))) for name in names}))

    #   二、旋转：每根绕自己的关节（平移键不动，世界旋转增量相同）
    def test_B_a_rotation_drag_turns_every_bone_about_its_own_joint(self):
        before = self.reading("rotate-before")
        held = self.reading("rotate-held")
        written = self.reading("rotate-written")
        self.assertEqual(held.get("held"), ["上半身", "首", "頭"], held.get("held"))
        self.assertEqual(candidates(held), 3, held.get("candidate_poses"))
        self.assertIs(written.get("ok"), True, written.get("said"))
        self.assertEqual(candidates(written), 0, written.get("candidate_poses"))
        baseline = self.export("rot-baseline")
        after = self.export("rotate-after")
        names = ["上半身", "首", "頭"]
        chain = {"上半身": ["センター"], "首": ["センター", "上半身"], "頭": ["センター", "上半身", "首"]}
        problems = world_rotation_problems(baseline, after, names, chain)
        self.assertFalse(problems, "; ".join(problems))
        for name in names:
            before_key = rotation_of(baseline, name)
            after_key = rotation_of(after, name)
            self.assertLess(abs(sum(float(a) * float(b) for a, b in zip(before_key, after_key))), 1.0 - 1.0e-7,
                            "the rotation key of %r did not change: this arm judges nothing" % (name,))
        same_vector(written["after"]["upper"], before["before"]["upper"],
                    "the upper bone's world position moved although the gesture was a rotation")
        print("[t203] B: rotations %r -> %r" % (rotation_of(baseline, "上半身"), rotation_of(after, "上半身")))

    #   三、选中三根、只挪了一根再回车：三根都落键，未动的等于这一帧求值出来的姿态
    def test_C_the_return_writes_the_whole_selection_and_the_unmoved_ones_are_this_frames_pose(self):
        selected = self.reading("partial-selected")
        written = self.reading("partial-written")
        self.assertEqual(selected.get("set"), ["上半身", "首", "頭"],
                         "this arm did not have the three bones selected before the Return: %r"
                         % (selected.get("set"),))
        self.assertEqual(self.reading("partial-held").get("held"), ["上半身"],
                         "the candidate was not held by the one bone that was dragged: %r"
                         % (self.reading("partial-held").get("held"),))
        self.assertEqual(candidates(self.reading("partial-held")), 1,
                         "the candidate_poses cell does not say one bone holds a candidate pose: %r"
                         % (self.reading("partial-held").get("candidate_poses"),))
        self.assertIs(written.get("ok"), True, written.get("said"))
        self.assertEqual(candidates(written), 0,
                         "the Return wrote the keys but candidate_poses still reads %r"
                         % (written.get("candidate_poses"),))
        for name in ("upper", "neck", "head"):
            self.assertIn(FRAME, written["keys"][name],
                          "the Return did not key %r at this frame: %r" % (name, written["keys"][name]))
            same_vector(written["after"][name], selected["before"][name],
                        "the picture moved under the Return for %r: the key written is not the pose you saw"
                        % (name,))
        original = self.export("original")
        after = self.export("partial-after")
        self.assertNotEqual(tuple(position_of(after, "上半身")), tuple(position_of(original, "上半身")),
                            "the dragged bone's key is the original key: the candidate value was not written")
        same_vector(position_of(after, "首"), (0.0, 0.0, 0.0),
                    "the untouched bone 首 did not get this frame's evaluated pose")
        same_rotation(rotation_of(after, "首"), (0.0, 0.0, 0.0, 1.0),
                      "the untouched bone 首 did not get this frame's evaluated rotation")
        same_vector(position_of(after, "頭"), position_of(original, "頭"),
                    "the untouched bone 頭 did not get this frame's evaluated pose")
        same_rotation(rotation_of(after, "頭"), rotation_of(original, "頭"),
                      "the untouched bone 頭 did not get this frame's evaluated rotation")
        print("[t203] C: written %r, untouched neck %r" % (written["keys"], position_of(after, "首")))

    #   四、一次回车一条撤销项、一次撤销整组撤干净
    def test_D_one_return_is_one_undo_entry_and_one_undo_takes_the_whole_group_back(self):
        partial_written = self.reading("partial-written")
        partial_before = self.reading("partial-selected")
        partial_undone = self.reading("partial-undone")
        self.assertEqual(partial_written["cursor"], partial_before["cursor"] + 1,
                         "the group Return did not land exactly one undo entry (cursor %r -> %r)"
                         % (partial_before.get("cursor"), partial_written.get("cursor")))
        self.assertEqual(partial_undone["cursor"], partial_before["cursor"],
                         "one undo did not take the group Return back (cursor %r -> %r)"
                         % (partial_written.get("cursor"), partial_undone.get("cursor")))
        self.assertEqual(read_bytes(os.path.join(TMP, "partial-undone.vmd")),
                         read_bytes(os.path.join(TMP, "original.vmd")),
                         "one undo did not put the whole group's edit data back byte for byte")
        translate_before = self.reading("translate-before")
        translate_written = self.reading("translate-written")
        self.assertEqual(translate_written["cursor"], translate_before["cursor"] + 1,
                         "the second group Return did not land exactly one undo entry (cursor %r -> %r)"
                         % (translate_before.get("cursor"), translate_written.get("cursor")))
        self.assertEqual(read_bytes(os.path.join(TMP, "translate-undone.vmd")),
                         read_bytes(os.path.join(TMP, "rot-baseline.vmd")),
                         "one undo did not put the translated group back byte for byte")
        self.assertEqual(read_bytes(os.path.join(TMP, "rotate-undone.vmd")),
                         read_bytes(os.path.join(TMP, "rot-baseline.vmd")),
                         "one undo did not put the rotated group back byte for byte")
        print("[t203] D: cursors %r -> %r -> %r" % (partial_before.get("cursor"), partial_written.get("cursor"),
                                                    partial_undone.get("cursor")))

    #   五、一根骨都没选中：具名拒绝，撤销栈不动
    def test_E_the_return_is_refused_by_name_when_no_bone_is_selected(self):
        cells = self.reading("empty-refusal")
        self.assertEqual(cells.get("set"), [], "this arm still had a selection: %r" % (cells.get("set"),))
        problems = refusal_problems(cells, "NO BONE IS SELECTED", self.reading("partial-undone").get("depth"))
        self.assertFalse(problems, "; ".join(problems))
        self.assertEqual(candidates(cells), 0,
                         "the refused Return left a candidate count behind: %r"
                         % (cells.get("candidate_poses"),))
        print("[t203] E: %r" % (cells.get("said")[:140],))

    #   六、组里夹着物理骨骼：整条拒绝并点名；拿掉之后写得下去
    def test_F_the_return_is_refused_by_name_when_the_group_holds_a_physics_bone(self):
        before = self.physics_reading("physics-before")
        refused = self.physics_reading("physics-refusal")
        without = self.physics_reading("physics-without")
        self.assertEqual(before.get("set"), ["支点", "棒", "先端"],
                         "this arm did not select the group with the physics bone in it: %r" % (before.get("set"),))
        for label, cells in (("before the Return", before), ("the physics refusal", refused),
                             ("after the physics bone was removed", without)):
            self.assertEqual(candidates(cells), 0,
                             "%s: candidate_poses reads %r although no drag was made"
                             % (label, cells.get("candidate_poses")))
        problems = refusal_problems(refused, "棒", before.get("depth"))
        self.assertFalse(problems, "; ".join(problems))
        self.assertEqual(refused["keys"], before["keys"],
                         "the refused Return wrote a key: %r -> %r" % (before.get("keys"), refused.get("keys")))
        self.assertIs(without.get("ok"), True, without.get("said"))
        self.assertEqual(without["depth"], before.get("depth") + 1,
                         "with the physics bone removed the group Return did not land one undo entry"
                         " (%r -> %r)" % (before.get("depth"), without.get("depth")))
        self.assertIn(PHYSICS_FRAME, without["keys"][0],
                      "the pivot bone got no key after the physics bone was taken out: %r" % (without["keys"],))
        self.assertIn(PHYSICS_FRAME, without["keys"][1],
                      "the tip bone got no key after the physics bone was taken out: %r" % (without["keys"],))
        print("[t203] F: refused %r; without the physics bone depth %r -> %r"
              % ((refused.get("said") or "")[:120], before.get("depth"), without.get("depth")))

    #   七、IK 链头被旋转手势写键：整条拒绝并点名；拿掉链头之后写得下去
    def test_G_the_return_is_refused_by_name_when_a_rotated_ik_head_is_in_the_group(self):
        before = self.reading("ik-opened")
        held = self.reading("ik-held")
        refused = self.reading("ik-refusal")
        self.assertEqual(held.get("held"), ["左つま先", "左足ＩＫ"],
                         "the rotation gesture did not hold a candidate on the IK head: %r"
                         % (held.get("held"),))
        self.assertEqual(candidates(held), 2,
                         "the candidate_poses cell reads %r while two bones hold a candidate pose"
                         % (held.get("candidate_poses"),))
        problems = refusal_problems(refused, "左足ＩＫ", before.get("depth"))
        self.assertFalse(problems, "; ".join(problems))
        self.assertEqual(candidates(refused), 2,
                         "the refused Return dropped the candidate count: %r"
                         % (refused.get("candidate_poses"),))
        self.assertIn("ROTATE handle", str(refused.get("said") or ""),
                      "the refusal is not the same sentence the rotate handle of an IK head gets today: %r"
                      % (refused.get("said"),))
        self.assertEqual(refused["normal_keys"], before["normal_keys"],
                         "the refused Return wrote the normal bone's key anyway: %r -> %r"
                         % (before.get("normal_keys"), refused.get("normal_keys")))
        self.assertEqual(read_bytes(os.path.join(TMP, "ik-after.vmd")),
                         read_bytes(os.path.join(TMP, "ik-before.vmd")),
                         "the refused Return changed the edit data")
        without = self.reading("ik-without-head")
        self.assertIs(without.get("ok"), True, without.get("said"))
        self.assertEqual(candidates(without), 0,
                         "with the IK head removed the Return did not clear the candidate count: %r"
                         % (without.get("candidate_poses"),))
        self.assertEqual(without["depth"], before.get("depth") + 1,
                         "with the IK head removed the rotation Return did not land one undo entry"
                         " (%r -> %r)" % (before.get("depth"), without.get("depth")))
        self.assertIn(IK_FRAME, without["normal_keys"],
                      "the normal bone got no key after the IK head was taken out: %r"
                      % (without.get("normal_keys"),))
        print("[t203] G: %r; without the head depth %r -> %r"
              % ((refused.get("said") or "")[:120], before.get("depth"), without.get("depth")))

    #   八、状态行说此刻有几根骨握着候选姿态，不说散文
    def test_H_the_status_line_says_how_many_candidate_poses_are_held(self):
        problems = status_problems(self.status) + log_problems(self.status_blob)
        self.assertFalse(problems, "; ".join(problems))
        print("[t203] H: %r" % ({index: self.status.get(index)
                                 for index in (STATUS_ONE_GRAB, STATUS_ONE_RELEASE, STATUS_ESCAPE,
                                               STATUS_THREE_RELEASE, STATUS_AFTER_RETURN)},))

    #   成对的反证：同一套判据喂给坏读数，各条都必须红
    def test_I_the_same_judgements_turn_red_on_bad_readings(self):
        baseline = self.export("rot-baseline")
        after = self.export("translate-after")
        names = ["上半身", "首", "頭"]
        chain = {"上半身": ["センター"], "首": ["センター", "上半身"], "頭": ["センター", "上半身", "首"]}
        parents = {name: center_chain(baseline, chain, name) for name in names}
        written = self.reading("translate-written")
        before = self.reading("translate-before")
        delta = [float(a) - float(b) for a, b in zip(written["after"]["upper"], before["before"]["upper"])]
        good = group_key_problems(baseline, after, names, parents, delta)
        self.assertFalse(good, "the control reading is judged red: %r" % (good,))
        swapped = key_table_from(after, "首", position_of(after, "上半身"))
        problems = group_key_problems(baseline, swapped, names, parents, delta)
        self.assertTrue(problems, "a key that carries another bone's numbers was accepted")
        refusal = {"ok": True, "said": "key pose", "depth": 0}
        self.assertTrue(refusal_problems(refusal, "棒", 0),
                        "an accepted Return was accepted by the refusal judgement")
        no_name = {"ok": False, "said": "NOTHING was written", "depth": 0}
        self.assertTrue(refusal_problems(no_name, "棒", 0),
                        "a refusal that names no bone was accepted")
        moved_stack = {"ok": False, "said": "棒 NOTHING was written", "depth": 1}
        self.assertTrue(refusal_problems(moved_stack, "棒", 0),
                        "a refusal that moved the undo stack was accepted")
        self.assertTrue(status_problems({}), "no status line was accepted as the candidate count")
        wrong = dict(self.status)
        wrong[STATUS_THREE_RELEASE] = "session:undo_depth=0 undo_cursor=0 physics=off preview=export" \
                                      " candidate_poses=1"
        self.assertTrue(status_problems(wrong),
                        "a 1-candidate count was accepted at the three-bone step")
        prose = dict(self.status)
        prose[STATUS_ONE_RELEASE] = str(prose.get(STATUS_ONE_RELEASE, "")) + "; this drag moved 1 bone"
        self.assertTrue(status_problems(prose), "a status line carrying the drag sentence was accepted")
        self.assertEqual(log_problems("[STEP] window op 0 import_model ok=1 message=nothing"), [],
                         "a clean log line was judged as carrying the candidate prose")
        self.assertTrue(log_problems("[STEP] window op 0 import_model ok=1 message=1 bone holds a candidate pose"
                                     " that waits to be keyed"),
                        "a log line carrying the candidate prose was accepted")


def key_table_from(table, name, position):
    cloned = dict(table)
    original = cloned[(name, FRAME)]
    copied = dict(original)
    copied["position"] = tuple(position)
    cloned[(name, FRAME)] = copied
    return cloned


if __name__ == "__main__":
    unittest.main()
