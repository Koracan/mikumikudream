#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是真窗口里那条按键路（按 r 起手势、按换轴键换轴）盖在骨自己写下的固定轴上，
#   一步都离不开窗口：所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""固定轴的骨只绕它自己写下的那一根轴转（票 15）。

判的是编辑面那一条判定：PMX 给一根骨写下了"轴固定"与那一根轴时，旋转手势只许绕它转。按 r 那一下起手势，
没点名轴的那一档由这根骨自己写下的轴说；换轴键点名了另一根时按具名理由拒绝、候选 0，不静默改写。
求值与交付一个字节都不读它。判定与 02 的"这一门手势对这一根骨成不成立"是同一处（session/selection.h 那一族），
这里判的只是它读到了哪一格子。

样机用 tests/bone_overlay_models.py 的 fixture DSL 写字节，三份骨架逐字段相同，只有"轴固定"那几位不同：
一份写下 (0, 0, 1)（视线那一根：正对相机拖得动，Z 键点得中的正是它），一份写下 (0.6, 0, 0.8)（不是世界上的
任何一根：拖得动，但没有哪一个换轴键点得中它），一份一个字节都没写（求值与交付那一半拿它当"改之前"）。
两根骨都在根上：twist 写下固定轴，plain 什么都没写。

一、写下 (0, 0, 1) 的那根上按 r 并拖：候选恰一根，姿态转了，转的轴与资产写下的那一根是同一条线
   （属性面板那三个旋转数与拖拽答案里那份候选四元数各自读一遍），撤销栈与键一个都没动。
二、同一根骨上换到另一根轴（按 x）：具名拒绝，候选 0、候选名单空，撤销栈两格不动；接下去那一下指针移动也
   被拒且一格候选都不留。
三、换到它自己那一根轴（按 z）：成立，而且与第一条那一拖是同一份候选四元数（同一串像素、同一根轴）。
四、写下 (0.6, 0, 0.8) 的那根上按 r 并拖：转的轴就是那一根（面板上 rx:rz = 0.6:0.8、ry 为零），
   而按 z 被具名拒绝——产品不会把"最接近的那一根世界轴"当成它的轴。
五、一组里夹着固定轴骨与普通骨（主选中是普通骨）：普通骨照旧取这条手势，固定轴骨被跳过并点名；
   把面板切到那根固定轴骨上，它这一帧的旋转一格没动。
六、同一个组、主选中换成那根固定轴骨：整组绕它那一根轴转，两根骨都进候选，普通骨那一份候选与它同轴同角。
七、求值与交付不读这一位：同一条动作、两份只差"轴固定"那几位的骨架，求出的姿态摘要逐位相同、导出的 VMD
   逐字节相同；被拒的那条手势一个键都没写（行模型那一格前后相同）。
八、反证：把上面那几台判据逐格喂坏读数（候选多一根 / 转的轴换成另一根 / 拒绝却说成了 / 面板那一格抹成零 /
   两份骨架的导出字节换成不同的），每一条都必须红；正控那一次必须绿。

期望值来自样机的字节（那两根轴是我们自己写进 PMX 的）、产品自己投出来的像素（pixel_of）与它自报的那几格
（state / widgets / row_model / gizmo_dump 的 group 与 skipped）；不读 src/ 下的任何文本，不取钟，不看机器忙闲。

判不了什么：
- "标记朝向的既有兜底"今天没有自己的判据（此前没有一份样机写下固定轴）：本模块只判它没红——既有那几条
  （test_189 的锥线、test_220/221 的标记、test_231 的颜色、test_116 / test_16 / test_17 / test_19 里的拖拽）
  在同一棵树上全绿；本模块的样机确实走到那条兜底（twist 没有尾骨、没有父骨、没有偏移），但这里没有读像素。
- 轴向键"必须与骨自己写下的那一根同一条线"这件事有一个容差（两根轴夹角约 0.8 度以内算同一根）：样机写下的
  两根轴相差 37 度以上，所以这一条判据不依赖那个容差取多大；容差本身没有判据。
- 属性面板的旋转数值格不在这一票里：它写的是四元数的某一个分量（不是"绕某一根轴的旋转"），本模块不判它。
- 一组里两根固定轴骨写下不同的轴：整条手势只有一根轴（主选中那根说的），另一根会被跳过并点名；这一格没有判据
  （样机里只有一根固定轴骨）。
- "指针正好落在支点上"时产品拒的是几何（no angle can be determined），不是这一票的判定：本模块的起手点一律
  取骨自己投出来的像素再偏几个像素。
"""
import json
import math
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import bone_overlay_models as models  # noqa: E402
from door_support import door_script  # noqa: E402
import fixture_bytes  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t262-the-fixed-axis-bone-only-turns-around-its-axis")

CLI = os.path.join(ROOT, "build", "mmdm.exe")
VIEWPORT = "1280x800"
FRAME = 0

TWIST, PLAIN = 0, 1
TWIST_AT = (0.0, 10.0, 0.0)
PLAIN_AT = (4.0, 10.0, 0.0)
#   视线那一根：相机正对着它，于是拖拽的旋转平面横得穿得过射线；Z 键点得中的正是它。
VIEW_AXIS = (0.0, 0.0, 1.0)
#   不是世界上的任何一根，也不是视线（与视线的夹角约 37 度）：拖得动，但没有哪一个换轴键点得中它。
SLANT_AXIS = (0.6, 0.0, 0.8)

#   起手点与落点都相对骨自己投出来的像素（标记圆心，也就是旋转的支点）：起手点偏 5 像素（标记外半径 7.5，
#   于是它仍在标记里、拾取点得中，却又离支点足够远——指针正落在支点上时产品拒的是几何），落点在它下面 30 像素，
#   与起手方向差得开，角度才不是 0。
GRIP = (5.0, 0.0)
STEP = (5.0, 30.0)
#   同一根骨上第二次拖（换轴之后再挪一下）：从换轴那一刻的指针位置起手，所以落点要再往下一点。
STEP_AGAIN = (5.0, 60.0)

#   那份动作：两根骨都在第 0 帧一条键，旋转绕 X——与两份样机写下的固定轴都不是同一条线，于是"求值照做、
#   导出照写"与"求值被这一位限制住"在这条键上分得开。
MOTION_POSITION = (1.5, 2.0, -0.5)
MOTION_ROTATION = (0.3826834, 0.0, 0.0, 0.9238795)
FRAME_KEYS = (("twist", FRAME), ("plain", FRAME))

#   "是同一条线"的容差：面板那几格印到小数点后第六位，而坏读数那几台差的是几十度。
ZERO = 1.0e-3
ALONG = 2.0e-3
RATIO = 2.0e-2
INJECTIONS = ("MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_EDIT_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE",
              "MMDM_OPERATOR_SILENT_ANSWER", "MMDM_OPERATOR_ANSWER_FAULT")


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def write_model(name, fixed_axis):
    bones = [{"name": "twist", "flags": models.PLAIN, "pos": TWIST_AT, "parent": -1},
             {"name": "plain", "flags": models.PLAIN, "pos": PLAIN_AT, "parent": -1}]
    if fixed_axis is not None:
        bones[0]["flags"] = models.PLAIN | models.FIXED_AXIS
        bones[0]["fixed_axis"] = fixed_axis
    return models.write(model_path(name), bones)


def write_motion(path):
    """一条只有两条骨键的动作：名字、帧、位置、四元数，插值块是 VMD 的标准那一份。"""
    keys = [("twist", FRAME, MOTION_POSITION, MOTION_ROTATION), ("plain", FRAME, MOTION_POSITION, MOTION_ROTATION)]
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += "overlay-model".encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(keys))
    for name, frame, position, rotation in keys:
        out += name.encode("cp932")[:15].ljust(15, b"\x00")
        out += struct.pack("<I", frame) + struct.pack("<3f", *position) + struct.pack("<4f", *rotation)
        out += fixture_bytes.golden_default_block()
    out += struct.pack("<I", 0) * 4
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def motion_path():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return write_motion(os.path.join(TMP, "fixed-axis-motion.vmd"))


def picture_environment():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return environment, env


def run_window(script_path):
    environment, env = picture_environment()
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", script_path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_cli(argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing: the drag entry is that program's operator (add it with:"
                                " mise run build)" % CLI)
    _environment, env = picture_environment()
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)


def fold(text, limit=2500):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def dump(name, model, ops, motion=None):
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    argv = ["gizmo_dump", "--output", path, "--model", model, "--viewport-size", VIEWPORT]
    if motion is not None:
        argv += ["--motion", motion]
    for op in ops:
        argv += ["--op", op]
    proc = run_cli(argv)
    if not os.path.isfile(path):
        raise AssertionError("the gizmo reading %r wrote no dump (rc=%d): %s"
                             % (name, proc.returncode, fold(text_of(proc))))
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def op_result(data, index):
    results = data.get("results") or []
    if index >= len(results):
        raise AssertionError("the dump holds %d op result(s) and this criterion asks for #%d (%r)"
                             % (len(results), index, [one.get("kind") for one in results]))
    return results[index]


def markers_of(data):
    """拾取读数里每根骨自己的标记圆心（产品自己投出来的像素）。"""
    out = {}
    for candidate in op_result(data, 0).get("candidates") or ():
        out[int(candidate.get("bone"))] = (float(candidate["marker"][0]), float(candidate["marker"][1]))
    return out


def pixel_text(point):
    return "%.3f,%.3f" % (float(point[0]), float(point[1]))


def drag_op(handle, constraint, grip, step):
    return "drag:%s:world:%s:0:%s:%s" % (handle, constraint, pixel_text(grip), pixel_text(step))


def shifted(point, offset):
    return (float(point[0]) + offset[0], float(point[1]) + offset[1])


CONTROL = write_model("fixed-view-axis", VIEW_AXIS)
SLANT = write_model("fixed-slant-axis", SLANT_AXIS)
OPEN_MODEL = write_model("no-fixed-axis", None)
MOTION_FILE = motion_path()


def open_and_save(name, model, motion=None):
    return door_script(model, motion) + 'named("save_project", path=os.path.join(BASE, %r))\n' % (name + ".json",)


SCRIPT = r"""
import json
import os
import mmdm

BASE = @BASE@
TWIST, PLAIN = @TWIST@, @PLAIN@
VIEW_AXIS, SLANT_AXIS = (@VIEW_AXIS@), (@SLANT_AXIS@)
GRIP, STEP, STEP_AGAIN = (@GRIP@), (@STEP@), (@STEP_AGAIN@)


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    data = answer.get("data")
    return {"ok": bool(answer.get("ok")), "refused": not answer.get("ok"),
            "data": data if isinstance(data, dict) else {},
            "said": " ".join(str(line) for line in (answer.get("log") or []))}


def say(tag, payload):
    print("T262 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def cells():
    state = named("state")
    return dict((name, state.get(name)) for name in
                ("frame", "candidate_poses", "gesture_bones", "selected_bone", "selected_bones",
                 "undo_depth", "undo_cursor", "dirty"))


def keys():
    rows = named("row_model").get("rows") or []
    return dict((row.get("identity"), list(row.get("key_frames") or ())) for row in rows if row.get("kind") == "bone")


def panel():
    properties = named("widgets").get("properties") or {}
    return {"bone": properties.get("bone"), "bone_name": properties.get("bone_name"),
            "values": dict((one.get("component"), one.get("value")) for one in properties.get("values") or ())}


def world(bone):
    read = named("pixel_of", bone=bone)
    return [read.get("world_x"), read.get("world_y"), read.get("world_z")]


def pixel(bone):
    read = named("pixel_of", bone=bone)
    return (read.get("pixel_x"), read.get("pixel_y"))


def select(bone, mode="replace"):
    return trying("select_row", row="bone:%d" % bone, mode=mode)


def place(point):
    return trying("gizmo_mouse", phase="move", x=point[0], y=point[1])


def press(key):
    return trying("viewport_key", key=key)


def window_key(key):
    return trying("window_key", key=key)


def export(tag):
    return trying("export_baked_vmd", path=os.path.join(BASE, tag + ".vmd"))


def shifted(point, offset):
    return (float(point[0]) + offset[0], float(point[1]) + offset[1])


def drag_open(bone, tag, step=None):
    #  在这根骨上按 r 起一条旋转手势并挪一下：支点就是它自己投出来的那个像素，起手点偏开几个像素。
    grip = shifted(pixel(bone), GRIP)
    to = shifted(pixel(bone), STEP if step is None else step)
    say("SAID place_" + tag, place(grip))
    say("SAID r_" + tag, press("r"))
    say("SAID move_" + tag, place(to))
    return grip, to


def arm(bone, tag, step=None):
    drag_open(bone, tag, step)
    say("CELL move_" + tag, cells())
    say("PANEL move_" + tag, panel())


# 一、写下 (0, 0, 1) 的那根上按 r 并拖：姿态转了、转的轴是它自己写下的那一根
@DOOR_CONTROL@
say("SAID select_twist", select(TWIST))
say("CELL control_before", cells())
arm(TWIST, "control")
say("SAID escape_control", window_key("escape"))
say("CELL control_dropped", cells())

# 二、同一根骨上换到另一根轴：具名拒绝，候选 0
drag_open(TWIST, "other_axis")
say("CELL before_other_axis", cells())
say("SAID x_control", window_key("x"))
say("CELL x_control", cells())
say("SAID move_after_x", place(shifted(pixel(TWIST), STEP_AGAIN)))
say("CELL after_x", cells())

# 三、换到它自己那一根轴：成立，而且与第一条那一拖是同一份候选
drag_open(TWIST, "own_axis")
say("CELL before_own_axis", cells())
say("SAID z_control", window_key("z"))
say("SAID move_z", place(shifted(pixel(TWIST), STEP_AGAIN)))
say("CELL z_control", cells())
say("PANEL z_control", panel())
say("SAID escape_z", window_key("escape"))
say("CELL z_dropped", cells())

# 四、写下 (0.6, 0, 0.8) 的那根：转的轴就是那一根，而换轴键一根都点不中它
@DOOR_SLANT@
say("SAID select_slant", select(TWIST))
say("CELL slant_before", cells())
arm(TWIST, "slant")
say("CELL before_z_slant", cells())
say("SAID z_slant", window_key("z"))
say("CELL z_slant", cells())

# 五、一组里夹着固定轴骨与普通骨（主选中是普通骨）
@DOOR_SLANT@
say("SAID select_slant_group", select(TWIST))
say("SAID select_plain_group", select(PLAIN, "add"))
say("CELL group_selected", cells())
arm(PLAIN, "group_plain")
say("SAID back_to_twist", select(TWIST))
say("PANEL twist_in_group", panel())
say("SAID escape_group", window_key("escape"))
say("CELL group_dropped", cells())

# 六、同一个组、主选中换成那根固定轴骨
@DOOR_SLANT@
say("SAID select_plain_main", select(PLAIN))
say("SAID select_twist_main", select(TWIST, "add"))
say("CELL group2_selected", cells())
arm(TWIST, "group_twist")
say("SAID back_to_plain", select(PLAIN))
say("PANEL plain_in_group", panel())
say("SAID escape_group2", window_key("escape"))
say("CELL group2_dropped", cells())

# 七、求值与交付：同一条动作、两份只差"轴固定"那几位的骨架
@DOOR_CONTROL_MOTION@
say("KEYS control_motion", keys())
say("SAID export_control", export("control"))
say("SAID select_twist_motion", select(TWIST))
say("CELL motion_before", cells())
drag_open(TWIST, "motion_refusal")
say("KEYS motion_before_refusal", keys())
say("SAID x_motion", window_key("x"))
say("CELL motion_refused", cells())
say("KEYS motion_after_refusal", keys())
@DOOR_OPEN_MOTION@
say("KEYS open_skeleton", keys())
say("SAID export_open", export("open"))
say("SAID select_twist_open", select(TWIST))
say("WORLD open_world", {"twist": world(TWIST), "plain": world(PLAIN)})
"""

SCRIPT_VALUES = (
    ("@BASE@", repr(TMP)),
    ("@TWIST@", str(TWIST)),
    ("@PLAIN@", str(PLAIN)),
    ("@VIEW_AXIS@", "%r, %r, %r" % VIEW_AXIS),
    ("@SLANT_AXIS@", "%r, %r, %r" % SLANT_AXIS),
    ("@GRIP@", "%r, %r" % GRIP),
    ("@STEP@", "%r, %r" % STEP),
    ("@STEP_AGAIN@", "%r, %r" % STEP_AGAIN),
    ("@DOOR_CONTROL@", open_and_save("control-session", CONTROL)),
    ("@DOOR_SLANT@", open_and_save("slant-session", SLANT)),
    ("@DOOR_CONTROL_MOTION@", open_and_save("control-motion-session", CONTROL, MOTION_FILE)),
    ("@DOOR_OPEN_MOTION@", open_and_save("open-motion-session", OPEN_MODEL, MOTION_FILE)),
)

PRINTED = re.compile(r"^T262 (?P<tag>.*?) (?P<json>\{.*\})$")


def filled(text):
    for name, value in SCRIPT_VALUES:
        text = text.replace(name, value)
    return text


def script_file(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def readings(blob):
    out = {}
    for raw in (blob or "").splitlines():
        found = PRINTED.match(raw.strip())
        if found is None:
            continue
        try:
            out[found.group("tag")] = json.loads(found.group("json"))
        except ValueError:
            raise AssertionError("the script's own line for %r does not parse: %r" % (found.group("tag"), raw))
    return out


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def close(one, other, epsilon=ZERO):
    return abs(float(one) - float(other)) <= epsilon


def unit(axis):
    scale = math.sqrt(sum(float(value) * float(value) for value in axis))
    if scale <= 0.0:
        raise AssertionError("a zero axis was handed to this criterion (%r)" % (axis,))
    return tuple(float(value) / scale for value in axis)


def turn_axis_of(rotation):
    """这一份候选四元数转的那一根轴（单位向量），以及它转了多少（sin(半角) 那一格）。"""
    x, y, z, w = [float(value) for value in rotation]
    amount = math.sqrt(x * x + y * y + z * z)
    if amount <= 0.0:
        return (0.0, 0.0, 0.0), 0.0
    return (x / amount, y / amount, z / amount), amount


def along_problems(rotation, wanted, what):
    """这一份候选是不是绕 wanted 那一根轴转的，且真的转了。"""
    problems = []
    axis, amount = turn_axis_of(rotation)
    if amount <= ZERO:
        problems.append("%s: the candidate rotation %r turns nothing" % (what, list(rotation)))
        return problems
    if abs(sum(one * other for one, other in zip(axis, unit(wanted)))) < 1.0 - ALONG:
        problems.append("%s: the candidate rotation %r turns around %r and the asset's fixed axis is %r"
                        % (what, list(rotation), axis, unit(wanted)))
    return problems


def turned_problems(op, wanted, what):
    """一次成立了的旋转拖拽：候选恰一根、转的轴是 wanted、答案同轴、画面变了。"""
    problems = []
    if op.get("ok") is not True:
        problems.append("%s: the drag was refused (%r)" % (what, str(op.get("error"))[:240]))
        return problems
    group = op.get("group") or []
    if [one.get("bone_name") for one in group] != ["twist"]:
        problems.append("%s: the drag moved %r where only 'twist' is selected"
                        % (what, [one.get("bone_name") for one in group]))
        return problems
    problems += along_problems((group[0].get("transform") or {}).get("rotate") or (), wanted,
                               what + " (the candidate the drag reports)")
    reported = op.get("drag") or {}
    vector = reported.get("axis_vector") or ()
    if abs(sum(one * other for one, other in zip(unit(vector), unit(wanted)))) < 1.0 - ALONG:
        problems.append("%s: the drag says it turned around %r where the asset's fixed axis is %r"
                        % (what, list(vector), unit(wanted)))
    if not op.get("upload_changed"):
        problems.append("%s: the bytes to upload did not change: the picture the gesture holds is the one the keys"
                        " put there (%r)" % (what, op.get("error")))
    if list(op.get("skipped") or ()):
        problems.append("%s: the drag says it skipped %r where the gesture applies to that bone"
                        % (what, op.get("skipped")))
    return problems


def refusal_problems(op, name, what):
    """一次被拒的换轴：不成立、动的那一组空、跳过的名字就是它、理由里点它的名。"""
    problems = []
    if op.get("ok") is not False:
        problems.append("%s: the axis key was not refused (ok=%r)" % (what, op.get("ok")))
    if list(op.get("group") or ()):
        problems.append("%s: the refused gesture still holds %r"
                        % (what, [(one.get("bone_name"), one.get("transform")) for one in op.get("group") or ()]))
    if list(op.get("skipped") or ()) != [name]:
        problems.append("%s: the drag says it skipped %r where the bone that turns around another axis is [%r]"
                        % (what, op.get("skipped"), name))
    if name not in str(op.get("error") or ""):
        problems.append("%s: the refusal does not name %r (%r)" % (what, name, str(op.get("error"))[:240]))
    return problems


def held_problems(cell, names, what):
    """这一条手势落在哪几根骨上：候选数就是那份名单，一格不多一格不少。"""
    problems = []
    if cell.get("candidate_poses") != len(names):
        problems.append("%s: the session reports %r candidate pose(s) where the bones this gesture applies to are %r"
                        % (what, cell.get("candidate_poses"), list(names)))
    if sorted(cell.get("gesture_bones") or ()) != sorted(names):
        problems.append("%s: the candidate pose covers %r where the bones this gesture applies to are %r"
                        % (what, cell.get("gesture_bones"), sorted(names)))
    return problems


def untouched_problems(before, after, what):
    """一条手势没写东西：撤销栈两格不动、也没变脏。"""
    problems = []
    for cell in ("undo_depth", "undo_cursor"):
        if after.get(cell) != before.get(cell):
            problems.append("%s: it moved the undo stack's %s (%r -> %r)"
                            % (what, cell, before.get(cell), after.get(cell)))
    if after.get("dirty") is not False:
        problems.append("%s: the session counts itself dirty (%r): something was written" % (what, after.get("dirty")))
    return problems


def rotation_values_of(panel):
    values = panel.get("values") or {}
    return tuple(values.get(name) for name in ("rx", "ry", "rz", "rw"))


def panel_axis_problems(panel, wanted, what):
    """属性面板那四个数：转的轴是 wanted（两个方向都算），且真的转了。"""
    problems = []
    rotation = rotation_values_of(panel)
    if any(value is None for value in rotation):
        problems.append("%s: the panel reports no rotation at all (%r)" % (what, panel))
        return problems
    problems += along_problems(rotation, wanted, what + " (the numbers the panel shows)")
    return problems


def identity_problems(panel, what):
    """属性面板那四个数是不是"这一帧没转"。"""
    problems = []
    rotation = rotation_values_of(panel)
    if any(value is None for value in rotation):
        problems.append("%s: the panel reports no rotation at all (%r)" % (what, panel))
        return problems
    if not all(close(value, 0.0) for value in rotation[:3]) or not close(rotation[3], 1.0):
        problems.append("%s: the panel reads %r where a bone that did not turn reads (0, 0, 0, 1)"
                        % (what, rotation))
    return problems


class TheFixedAxisBoneOnlyTurnsAroundItsAxisTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.control = write_model("fixed-view-axis", VIEW_AXIS)
        cls.slant = write_model("fixed-slant-axis", SLANT_AXIS)
        cls.open = write_model("no-fixed-axis", None)
        cls.motion = motion_path()
        cls.proc = run_window(script_file("the-whole-string.py", filled(SCRIPT)))
        cls.blob = text_of(cls.proc)
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s" % (cls.proc.returncode,
                                                                                     fold(cls.blob)))
        cls.cells = readings(cls.blob)
        wanted = ["SAID select_twist", "CELL control_before", "SAID place_control", "SAID r_control",
                  "SAID move_control", "CELL move_control", "PANEL move_control", "SAID escape_control",
                  "CELL control_dropped", "SAID place_other_axis", "SAID r_other_axis", "SAID move_other_axis",
                  "CELL before_other_axis", "SAID x_control", "CELL x_control", "SAID move_after_x",
                  "CELL after_x", "SAID place_own_axis", "SAID r_own_axis", "SAID move_own_axis",
                  "CELL before_own_axis", "SAID z_control", "SAID move_z", "CELL z_control", "PANEL z_control",
                  "SAID escape_z", "CELL z_dropped", "SAID select_slant", "CELL slant_before",
                  "SAID r_slant", "SAID move_slant",
                  "CELL move_slant", "PANEL move_slant", "CELL before_z_slant", "SAID z_slant", "CELL z_slant",
                  "SAID select_slant_group", "SAID select_plain_group", "CELL group_selected", "SAID r_group_plain",
                  "SAID move_group_plain", "CELL move_group_plain", "PANEL move_group_plain",
                  "SAID back_to_twist", "PANEL twist_in_group", "SAID escape_group", "CELL group_dropped",
                  "SAID select_plain_main", "SAID select_twist_main", "CELL group2_selected", "SAID r_group_twist",
                  "SAID move_group_twist", "CELL move_group_twist", "SAID back_to_plain", "PANEL plain_in_group",
                  "SAID escape_group2", "CELL group2_dropped", "KEYS control_motion", "SAID export_control",
                  "SAID select_twist_motion", "CELL motion_before", "SAID r_motion_refusal",
                  "KEYS motion_before_refusal", "SAID x_motion", "CELL motion_refused",
                  "KEYS motion_after_refusal", "KEYS open_skeleton", "SAID export_open", "WORLD open_world"]
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s): %s" % (missing, fold(cls.blob)))
        cls.markers = cls.the_markers("pick-control", cls.control)
        cls.drags = cls.the_drags()
        cls.poses = {"control": cls.pose_digest(cls.control), "open": cls.pose_digest(cls.open)}

    @classmethod
    def the_markers(cls, name, model):
        return markers_of(dump(name, model, ["pick:1,1"]))

    @classmethod
    def the_drags(cls):
        """同一串拖拽（中间丢掉候选）喂给两份样机：按 r 那一拖、它自己那一根轴键、另一根轴键。"""
        out = {}
        for label, model, markers in (("control", cls.control, cls.markers),
                                      ("slant", cls.slant, cls.the_markers("pick-slant", cls.slant))):
            grip = shifted(markers[TWIST], GRIP)
            step = shifted(markers[TWIST], STEP)
            ops = [drag_op("rotate_view", "view", grip, step), "cancel",
                   drag_op("rotate_z", "axis", grip, step), "cancel",
                   drag_op("rotate_x", "axis", grip, step)]
            data = dump("drags-" + label, model, ops)
            out[label] = {"plain_r": op_result(data, 0), "z_key": op_result(data, 2),
                          "x_key": op_result(data, 4)}
        return out

    @classmethod
    def pose_digest(cls, model):
        data = dump("pose-" + os.path.basename(model), model, ["scrub:%d" % FRAME], cls.motion)
        return op_result(data, 0).get("pose_after_sha256")

    def reading(self, tag):
        self.assertIn(tag, self.cells, "the script printed no %r line" % tag)
        return self.cells[tag]

    def said(self, name):
        return self.reading("SAID " + name)

    # 一、写下 (0.6, 0, 0.8) 的那根上按 r 并拖：姿态转了，转的轴是它自己写下的那一根
    def test_the_fixed_axis_bone_turns_around_its_own_axis(self):
        held = self.reading("CELL move_slant")
        problems = held_problems(held, ("twist",), "the r gesture on the fixed-axis bone")
        problems += untouched_problems(self.reading("CELL slant_before"), self.reading("CELL before_z_slant"),
                                       "the r gesture on the fixed-axis bone (a candidate is not a write)")
        problems += panel_axis_problems(self.reading("PANEL move_slant"), SLANT_AXIS,
                                        "the r gesture on the bone whose fixed axis is (0.6, 0, 0.8)")
        values = dict(self.reading("PANEL move_slant").get("values") or {})
        if close(values.get("rx"), 0.0) or close(values.get("rz"), 0.0):
            problems.append("the panel reads rx=%r rz=%r on a bone whose axis is (0.6, 0, 0.8): a turn around that"
                            " axis is not zero on either of those two" % (values.get("rx"), values.get("rz")))
        if not close(values.get("ry"), 0.0):
            problems.append("the panel reads ry=%r on a bone whose axis has no y at all" % (values.get("ry"),))
        self.assertIs(self.said("r_slant").get("ok"), True, self.said("r_slant").get("said"))
        problems += turned_problems(self.drags["slant"]["plain_r"], SLANT_AXIS,
                                    "the r drag on the bone whose fixed axis is (0.6, 0, 0.8)")
        self.assertFalse(problems, "\n".join(problems))
        print("[T262] slant panel: %r" % (values,))

    # 二、换到另一根轴：具名拒绝，候选 0（写下 (0.6, 0, 0.8) 的那根与写下 (0, 0, 1) 的那根各一次）
    def test_another_axis_is_refused_by_name_and_leaves_no_candidate(self):
        problems = []
        for label, said_tag, before_tag, after_tag, model, what in (
                ("slant", "z_slant", "CELL before_z_slant", "CELL z_slant", self.drags["slant"]["z_key"],
                 "the z key on a bone whose fixed axis is (0.6, 0, 0.8)"),
                ("control", "x_control", "CELL before_other_axis", "CELL x_control", self.drags["control"]["x_key"],
                 "the x key on a bone whose fixed axis is (0, 0, 1)")):
            refused = self.said(said_tag)
            before = self.reading(before_tag)
            after = self.reading(after_tag)
            if refused.get("ok") is not False:
                problems.append("%s: it was not refused (ok=%r, %r)"
                                % (what, refused.get("ok"), str(refused.get("said"))[:240]))
            if "twist" not in str(refused.get("said") or ""):
                problems.append("%s: the refusal does not name the bone it refuses (%r)"
                                % (what, str(refused.get("said"))[:240]))
            problems += untouched_problems(before, after, what)
            problems += held_problems(after, (), what)
            problems += refusal_problems(model, "twist", what)
        problems += held_problems(self.reading("CELL after_x"), (), "the pointer move after that refusal")
        self.assertFalse(problems, "\n".join(problems))
        print("[T262] slant z refused: %r" % (str(self.said("z_slant").get("said"))[:220],))
        print("[T262] control x refused: %r" % (str(self.said("x_control").get("said"))[:220],))

    # 三、换到它自己那一根轴：成立，且与第一条那一拖是同一份候选
    def test_the_key_that_names_its_own_axis_is_the_same_turn(self):
        pressed = self.said("z_control")
        problems = []
        if pressed.get("ok") is not True:
            problems.append("the z key on a bone whose fixed axis is (0, 0, 1) was refused (%r)"
                            % (str(pressed.get("said"))[:240],))
        problems += held_problems(self.reading("CELL z_control"), ("twist",), "the z key on 'twist'")
        problems += untouched_problems(self.reading("CELL before_own_axis"), self.reading("CELL z_control"),
                                       "the z key on 'twist'")
        problems += panel_axis_problems(self.reading("PANEL z_control"), VIEW_AXIS, "the z key on 'twist'")
        reference = self.drags["control"]["plain_r"]
        named = self.drags["control"]["z_key"]
        problems += turned_problems(named, VIEW_AXIS, "the rotate_z drag on 'twist'")
        if named.get("group") and reference.get("group"):
            one = (reference["group"][0].get("transform") or {}).get("rotate")
            other = (named["group"][0].get("transform") or {}).get("rotate")
            if any(not close(a, b, ALONG) for a, b in zip(one or (), other or ())):
                problems.append("the same string of pixels turned 'twist' into %r along its own axis and into %r"
                                " when the axis key named that same axis: one axis, one turn" % (one, other))
        self.assertFalse(problems, "\n".join(problems))
        print("[T262] z control: %r" % (rotation_values_of(self.reading("PANEL z_control")),))

    # 五、一组里夹着固定轴骨与普通骨（主选中是普通骨）
    def test_a_group_keeps_the_bones_the_gesture_applies_to(self):
        selected = self.reading("CELL group_selected")
        if sorted(selected.get("selected_bones") or ()) != ["plain", "twist"]:
            self.fail("this arm did not select both bones: %r" % (selected.get("selected_bones"),))
        held = self.reading("CELL move_group_plain")
        problems = held_problems(held, ("plain",), "the r gesture on a group with the fixed-axis bone in it")
        answer = str(self.said("r_group_plain").get("said") or "")
        if "twist" not in answer:
            problems.append("the answer to the group gesture does not name 'twist' among the bones it skips (%r)"
                            % (answer[:300],))
        problems += panel_axis_problems(self.reading("PANEL move_group_plain"), VIEW_AXIS,
                                        "the plain bone of that group")
        problems += identity_problems(self.reading("PANEL twist_in_group"),
                                      "the fixed-axis bone of that group, read back after re-selecting it")
        self.assertIs(self.said("escape_group").get("ok"), True, self.said("escape_group").get("said"))
        self.assertFalse(problems, "\n".join(problems))
        print("[T262] group skipped: %r" % (answer[:300],))

    # 六、同一个组、主选中换成那根固定轴骨：整组绕它那一根轴
    def test_a_group_whose_main_bone_is_the_fixed_axis_bone_takes_both(self):
        selected = self.reading("CELL group2_selected")
        if sorted(selected.get("selected_bones") or ()) != ["plain", "twist"]:
            self.fail("this arm did not select both bones: %r" % (selected.get("selected_bones"),))
        held = self.reading("CELL move_group_twist")
        problems = held_problems(held, ("twist", "plain"),
                                 "the r gesture on the group whose main bone is the fixed-axis bone")
        problems += panel_axis_problems(self.reading("PANEL plain_in_group"), SLANT_AXIS,
                                        "the plain bone of that group")
        if not all(close(one, other) for one, other in
                   zip(rotation_values_of(self.reading("PANEL plain_in_group")) or (),
                       rotation_values_of(self.reading("PANEL move_group_twist")) or ())):
            problems.append("the two bones of that group read %r and %r: one rigid gesture turns both the same way"
                            % (rotation_values_of(self.reading("PANEL move_group_twist")),
                               rotation_values_of(self.reading("PANEL plain_in_group"))))
        self.assertIs(self.said("escape_group2").get("ok"), True, self.said("escape_group2").get("said"))
        self.assertFalse(problems, "\n".join(problems))

    # 七、求值与交付不读这一位
    def test_evaluation_and_delivery_do_not_read_the_fixed_axis(self):
        problems = []
        if not self.poses.get("control") or self.poses.get("control") != self.poses.get("open"):
            problems.append("the same motion evaluated from a skeleton with the fixed axis and from the same skeleton"
                            " without it answers %r and %r: the fixed axis reached the evaluation"
                            % (self.poses.get("control"), self.poses.get("open")))
        control_vmd = os.path.join(TMP, "control.vmd")
        open_vmd = os.path.join(TMP, "open.vmd")
        for path in (control_vmd, open_vmd):
            if not os.path.isfile(path):
                problems.append("the export wrote no %r" % (path,))
        if not problems:
            if read_bytes(control_vmd) != read_bytes(open_vmd):
                problems.append("the two exports of one motion differ (%d vs %d bytes): the fixed axis reached the"
                                " delivery" % (len(read_bytes(control_vmd)), len(read_bytes(open_vmd))))
        written = self.reading("KEYS control_motion")
        if sorted(written) != sorted("bone:%d" % bone for bone in (TWIST, PLAIN)):
            problems.append("this arm did not open the motion: the rows read %r" % (written,))
        for name in ("twist", "plain"):
            if written.get("bone:%d" % (TWIST if name == "twist" else PLAIN)) != [FRAME]:
                problems.append("the row of %r reads %r where the motion has one key on frame %d"
                                % (name, written.get("bone:%d" % (TWIST if name == "twist" else PLAIN)), FRAME))
        before = self.reading("KEYS motion_before_refusal")
        after = self.reading("KEYS motion_after_refusal")
        if before != after:
            problems.append("the refused axis key wrote a key: the rows went %r -> %r" % (before, after))
        problems += untouched_problems(self.reading("CELL motion_before"), self.reading("CELL motion_refused"),
                                       "the refused axis key while the motion is open")
        self.assertIs(self.said("x_motion").get("ok"), False, "the axis key was not refused with a motion open")
        rows = self.reading("KEYS open_skeleton")
        if rows != written:
            problems.append("the skeleton without the fixed axis reads the rows %r where the one with it reads %r"
                            % (rows, written))
        self.assertFalse(problems, "\n".join(problems))
        print("[T262] pose %r / %r" % (self.poses.get("control"), self.poses.get("open")))

    # 八、反证：坏读数必须红
    def test_the_judgements_turn_red_on_bad_readings(self):
        control = self.drags["control"]
        good = turned_problems(control["plain_r"], VIEW_AXIS, "good")
        self.assertEqual(good, [], "the control reading is judged red: %r" % (good,))
        wrong_axis = dict(control["plain_r"])
        wrong_axis["group"] = [dict(control["plain_r"]["group"][0],
                                    transform=dict(control["plain_r"]["group"][0]["transform"],
                                                   rotate=[0.0, 0.5, 0.0, 0.8660254]))]
        self.assertTrue(turned_problems(wrong_axis, VIEW_AXIS, "a turn around another axis"),
                        "a candidate that turned around another axis was accepted")
        silent = dict(control["plain_r"], upload_changed=False)
        self.assertTrue(turned_problems(silent, VIEW_AXIS, "a drag that changed no picture"),
                        "a drag whose bytes to upload did not change was accepted")
        two = dict(control["plain_r"], group=control["plain_r"]["group"] * 2)
        self.assertTrue(turned_problems(two, VIEW_AXIS, "a drag that moved two bones"),
                        "a drag that moved two bones where one is selected was accepted")
        accepted = dict(control["x_key"], ok=True)
        self.assertTrue(refusal_problems(accepted, "twist", "a refusal that was accepted"),
                        "an accepted axis key was taken for a refusal")
        nameless = dict(control["x_key"], error="nothing was written")
        self.assertTrue(refusal_problems(nameless, "twist", "a refusal that names no bone"),
                        "a refusal that names no bone was accepted")
        held = dict(control["x_key"], skipped=[])
        self.assertTrue(refusal_problems(held, "twist", "a refusal that skipped nothing"),
                        "a refusal whose skipped list is empty was accepted")
        self.assertTrue(held_problems(dict(self.reading("CELL move_control"), candidate_poses=2),
                                      ("twist",), "two candidates where one applies"),
                        "a candidate set of two was accepted where one bone applies")
        self.assertTrue(panel_axis_problems({"values": {"rx": 0.0, "ry": 0.5, "rz": 0.0, "rw": 0.8660254}},
                                            VIEW_AXIS, "a panel that reads another axis"),
                        "a panel whose rotation is around another axis was accepted")
        self.assertTrue(panel_axis_problems({"values": {"rx": 0.0, "ry": 0.0, "rz": 0.0, "rw": 1.0}},
                                            VIEW_AXIS, "a panel that reads no turn"),
                        "a panel that reads no turn at all was accepted")
        self.assertTrue(untouched_problems(self.reading("CELL control_before"),
                                           dict(self.reading("CELL move_control"), undo_depth=3),
                                           "a drag that moved the undo stack"),
                        "a drag that moved the undo stack was accepted")
        self.assertTrue(untouched_problems(self.reading("CELL control_before"),
                                           dict(self.reading("CELL move_control"), dirty=True),
                                           "a drag that made the session dirty"),
                        "a drag that made the session dirty was accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
