#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次 python 入口跑完整串：按 g、拖、回车、属性面板那一格、两次导出），
#   所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""骨自己回答这一门手势对成不成立。

判的是编辑面的那一条判定：平移读"能平移"、旋转读"能旋转"，按 g 那一门手势、指针拖那一门手势与属性面板的
数值格三条输入路径读同一处。样机用 fixture DSL 造：一对骨除这两个位以外逐字段相同（同一位置、同一父骨），
另一组五根里有三根不能平移、两根能。

一、不能平移的那根上按 g：答案拒绝并点名它，候选姿势数为 0、候选名单为空，撤销栈的深度与游标一格不动，
   键帧与盘上导出的字节也一格不动。
二、能平移的那根上按同样一串：候选姿势只有它，世界位置动了，回车把面板读到的那几个数写成键，撤销游标 +1。
三、属性面板的数值格：平移那一格对不能平移的那根不成立、对能平移的那根成立；旋转那一格对只能转的那根成立、
   对两个位都为假的那根也不成立；同一条骨上"按 g 成不成"与"平移那一格成不成"是同一个答案。
四、求值与交付不读这两位：同一份动作里那两根骨求出的世界位置逐位相同，导出的 VMD 里两条键记录除名字外逐字节相同。
五、一组里三根不能平移、两根能：候选只落在能的那两根，世界位置也只有那两根动，答案点名跳过的那三根。
六、一组里全都不能平移：整条拒绝并点名，候选 0，键帧、撤销栈与盘上的字节都不动。
七、画出来的形状与这条判定同源：拾取读数里"方"的那几根正是按 g 会动的那几根。
八、反证：同一份骨架里只把"可被移动"这一个位逐根翻过来再问一遍，平移的答案逐根相反，旋转的答案一根都不变。

期望值来自样机的字节（这位是我们自己写进 PMX 的）、同一对里另一根骨的读数、以及 PMX/VMD 这两份产物本身；
没有一条读 src/ 下的文本，不取钟，不看这台机器当时多忙。

判不了什么：
- 窗口那一路的"跳过哪几根"只有一句人话（答案的 message），没有逐骨的格子：候选名单与选中名单已经是同一件事的
  两个现有读数（选中减去候选就是跳过的那几根），所以这里判的是那两个名单，外加逐个名字出现在答案里。
- 真资产上这两个位的分布（绝大多数骨不能平移）是资产事实，不是判据；本模块只用自己写的样机。
- "真实 MMD 拖动这种骨会怎样"本仓没有证据，这里只判我们自己的编辑面。
"""
import json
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
import fixture_bytes  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door_script  # noqa: E402

TMP = tmp_root.tmp_dir("t249-the-bone-decides-whether-the-gesture-applies")

CLI = os.path.join(ROOT, "build", "mmdm.exe")
VIEWPORT = "1280x800"
MARK = "T249 "
FRAME = 0

#   一对骨：除那两位以外逐字段相同（同一位置、同一父骨、没有尾骨也没有 IK），于是"这一根能动、那一根不能"的
#   差别只有 PMX 写下的那一个位。
PAIR = (("square", models.PLAIN), ("circle", models.STILL))
PAIR_AT = (-2.0, 10.0, 0.0)
SQUARE, CIRCLE = 0, 1

#   五根一组：两根能平移、三根不能（两根只能转、一根两个位都为假）。位置各不相同，于是拾取能一根一根点到。
GROUP = (("moves", models.PLAIN), ("moves2", models.PLAIN), ("turns", models.STILL),
         ("turns2", models.STILL), ("neither", models.VISIBLE | models.OPERABLE))
GROUP_AT = (-12.0, 12.0, -6.0, 0.0, 6.0)
MOVES, MOVES2, TURNS, TURNS2, NEITHER = 0, 1, 2, 3, 4

#   反证那一份：同一位置、同一名字，只把"可被移动"这一个位逐根翻过来（旋转那一位一根都不动）。
FLIPPED_FLAGS = {"moves": models.STILL, "moves2": models.STILL, "turns": models.PLAIN,
                 "turns2": models.PLAIN, "neither": models.VISIBLE | models.OPERABLE | models.MOVE}

#   模态手势从指针最后停的地方起手：每一步先把指针放到 START 一侧，再挪到 STEP（两个像素不同，delta 才不是 0）。
PAIR_START = (600.0, 300.0)
PAIR_STEP = (660.0, 360.0)
START = (700.0, 340.0)
STEP = (640.0, 400.0)
AWAY = (560.0, 300.0)
#   拖动那一门手势按标记中心起手再挪这么多像素：方向各选一个不落在骨轴上的。
DRAG_STEP = {"translate": (40.0, 0.0), "rotate": (60.0, -70.0)}
TRANSLATE_HANDLE = "translate_x"
ROTATE_HANDLE = "rotate_view"

EPSILON = 1.0e-4
INJECTIONS = ("MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_EDIT_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE",
              "MMDM_OPERATOR_SILENT_ANSWER", "MMDM_OPERATOR_ANSWER_FAULT")


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def pair_model():
    bones = [{"name": name, "flags": flags, "pos": PAIR_AT, "parent": -1} for name, flags in PAIR]
    return models.write(model_path("pair"), bones)


def group_model(name="group", flags_of=None):
    bones = []
    for slot, (bone_name, flags) in enumerate(GROUP):
        if flags_of is not None:
            flags = flags_of[bone_name]
        bones.append({"name": bone_name, "flags": flags, "pos": (GROUP_AT[slot], 10.0, 0.0), "parent": -1})
    return models.write(model_path(name), bones)


def write_motion(path, keys):
    """一条只有骨键的动作：名字、帧、位置、四元数，插值块是 VMD 的标准那一份。"""
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += "overlay-model".encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(keys))
    for name, frame, position, rotation in keys:
        out += name.encode("cp932")[:15].ljust(15, b"\x00")
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *position) + struct.pack("<4f", *rotation)
        out += fixture_bytes.golden_default_block()
    out += struct.pack("<I", 0) * 4
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


MOTION_POSITION = (1.5, 2.0, -0.5)
MOTION_ROTATION = (0.0, 0.0, 0.3826834, 0.9238795)


def motion_fixture():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return write_motion(os.path.join(TMP, "pair-motion.vmd"),
                        [("square", FRAME, MOTION_POSITION, MOTION_ROTATION),
                         ("circle", FRAME, MOTION_POSITION, MOTION_ROTATION)])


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


def dump(name, model, ops):
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    argv = ["gizmo_dump", "--output", path, "--model", model, "--viewport-size", VIEWPORT]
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
    """拾取读数里每根骨自己的形状与它标记落的那一个像素（产品自己投出来的）。"""
    out = {}
    for candidate in op_result(data, 0).get("candidates") or ():
        out[int(candidate.get("bone"))] = {"name": candidate.get("name"), "shape": candidate.get("shape"),
                                           "marker": candidate.get("marker")}
    return out


def pixel_text(x, y):
    return "%.3f,%.3f" % (float(x), float(y))


def drag_op(handle, marker, step):
    return "drag:%s:world:axis:0:%s:%s" % (handle, pixel_text(marker[0], marker[1]),
                                           pixel_text(float(marker[0]) + step[0], float(marker[1]) + step[1]))

SCRIPT = r"""
import json
import os
import mmdm

PAIR = @PAIR@
GROUP = @GROUP@
BASE = @BASE@
FRAME = @FRAME@
SQUARE, CIRCLE = @SQUARE@, @CIRCLE@
MOVES, MOVES2, TURNS, TURNS2, NEITHER = @MOVES@, @MOVES2@, @TURNS@, @TURNS2@, @NEITHER@
GROUP_NAMES = @GROUP_NAMES@
PAIR_START, PAIR_STEP = (@PAIR_START@), (@PAIR_STEP@)
START, STEP, AWAY = (@START@), (@STEP@), (@AWAY@)


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True, "data": {},
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    data = answer.get("data")
    return {"ok": bool(answer.get("ok")), "refused": not answer.get("ok"),
            "data": data if isinstance(data, dict) else {},
            "said": " ".join(str(line) for line in (answer.get("log") or []))}


def say(tag, payload):
    print("T249 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def cells():
    state = named("state")
    return dict((name, state.get(name)) for name in
                ("frame", "candidate_poses", "gesture_bones", "selected_bone", "selected_bones",
                 "undo_depth", "undo_cursor", "dirty"))


def keys():
    rows = named("row_model").get("rows") or []
    return dict((row.get("identity"), row.get("key_frames")) for row in rows if row.get("kind") == "bone")


def panel():
    properties = named("widgets").get("properties") or {}
    return {"bone": properties.get("bone"), "bone_name": properties.get("bone_name"),
            "values": dict((one.get("component"), one.get("value")) for one in properties.get("values") or ())}


def world(bone):
    read = named("pixel_of", bone=bone)
    return [read.get("world_x"), read.get("world_y"), read.get("world_z")]


def every_world():
    return dict((name, world(slot)) for slot, name in enumerate(GROUP_NAMES))


def export(tag):
    return trying("export_baked_vmd", path=os.path.join(BASE, tag + ".vmd"))


def select(bone, mode="replace"):
    return trying("select_row", row="bone:%d" % bone, mode=mode)


def press(key):
    return trying("viewport_key", key=key)


def move(pixel):
    return trying("gizmo_mouse", phase="move", x=pixel[0], y=pixel[1])


def place(pixel):
    return move(pixel)


def field(component, phase, text="2.5"):
    return trying("properties_field", component=component, phase=phase, text=text)


@DOOR@trying("set_frame", frame=FRAME)

# 四、求值与交付不读这两位：先读改之前的那一份
say("PAIR_WORLD", {"square": world(SQUARE), "circle": world(CIRCLE)})
say("SAID export_before", export("pair-before"))

# 一、不能平移的那一根上按 g
say("SAID select_circle", select(CIRCLE))
say("CELL circle_selected", cells())
say("KEYS circle_before", keys())
say("SAID circle_g", press("g"))
say("CELL circle_g", cells())
say("SAID circle_move", move(AWAY))
say("CELL circle_move", cells())
say("SAID circle_escape", press("escape"))
say("CELL circle_escape", cells())
say("KEYS circle_after", keys())
say("SAID export_after_circle", export("pair-after-circle"))

# 二、能平移的那一根上按同样一串
say("SAID place_square", place(PAIR_START))
say("SAID select_square", select(SQUARE))
say("SAID square_g", press("g"))
say("CELL square_g", cells())
say("SAID square_move", move(PAIR_STEP))
say("CELL square_move", cells())
say("PANEL square_during", panel())
say("PAIR_WORLD_DURING", {"square": world(SQUARE), "circle": world(CIRCLE)})
say("SAID square_return", press("return"))
say("CELL square_return", cells())
say("PANEL square_written", panel())
say("KEYS square_written", keys())
say("SAID export_after_square", export("pair-after-square"))
say("SAID undo_square", trying("undo"))
say("CELL square_undone", cells())
say("SAID export_undone", export("pair-undone"))

# 三、属性面板的数值格：两根骨各两格
for slot, component in ((CIRCLE, "px"), (SQUARE, "px"), (CIRCLE, "rx"), (SQUARE, "rx")):
    tag = "%d_%s" % (slot, component)
    say("SAID select_" + tag, select(slot))
    say("SAID type_" + tag, field(component, "typing"))
    say("CELL type_" + tag, cells())
    commit = field(component, "commit")
    say("SAID commit_" + tag, commit)
    say("CELL commit_" + tag, cells())
    say("KEYS commit_" + tag, keys())
    if commit["ok"]:
        say("SAID undo_" + tag, trying("undo"))
        say("CELL undo_" + tag, cells())

# 五、一组里三根不能平移、两根能
@GROUP_DOOR@
#  按 g 那几臂的键盘在视口上：上面那几格面板数值留过焦点，这里把它交回去（一次接手，读回来那一格就是它）。
say("SAID keyboard_on_the_viewport", trying("window_focus", widget="mmdm_viewport"))
say("CELL group_open", cells())
say("KEYS group_open", keys())
for position, slot in enumerate((TURNS, TURNS2, NEITHER, MOVES, MOVES2)):
    select(slot, "replace" if position == 0 else "add")
say("CELL group_selected", cells())
say("GROUP_WORLD_BEFORE", every_world())
say("SAID place_group", place(START))
say("SAID group_g", press("g"))
say("CELL group_g", cells())
say("SAID group_move", move(STEP))
say("CELL group_move", cells())
say("GROUP_WORLD_AFTER", every_world())
say("SAID group_escape", press("escape"))
say("CELL group_escape", cells())
say("KEYS group_partial", keys())

# 六、全都不能平移
select(TURNS)
select(TURNS2, "add")
select(NEITHER, "add")
say("CELL still_selected", cells())
say("KEYS still_before", keys())
say("SAID place_still", place(AWAY))
say("SAID still_g", press("g"))
say("CELL still_g", cells())
say("SAID still_move", move(STEP))
say("CELL still_move", cells())
say("KEYS still_after", keys())
say("CELL still_after", cells())

# 三（续）、面板那两格在两个位都为假的那一根上
say("SAID select_neither", select(NEITHER))
say("SAID type_neither_px", field("px", "typing"))
say("SAID type_neither_rx", field("rx", "typing"))
say("CELL after_neither_fields", cells())
"""

SCRIPT_VALUES = (
    ("@DOOR@", door_script(pair_model(), motion_fixture())),
    ("@GROUP_DOOR@", door_script(group_model(), motion_fixture())),
    ("@PAIR@", repr(pair_model())),
    ("@GROUP@", repr(group_model())),
    ("@BASE@", repr(TMP)),
    ("@FRAME@", str(FRAME)),
    ("@SQUARE@", str(SQUARE)),
    ("@CIRCLE@", str(CIRCLE)),
    ("@MOVES@", str(MOVES)),
    ("@MOVES2@", str(MOVES2)),
    ("@TURNS@", str(TURNS)),
    ("@TURNS2@", str(TURNS2)),
    ("@NEITHER@", str(NEITHER)),
    ("@GROUP_NAMES@", repr([name for name, _flags in GROUP])),
    ("@PAIR_START@", "%r, %r" % PAIR_START),
    ("@PAIR_STEP@", "%r, %r" % PAIR_STEP),
    ("@START@", "%r, %r" % START),
    ("@STEP@", "%r, %r" % STEP),
    ("@AWAY@", "%r, %r" % AWAY),
)

PRINTED = re.compile(r"^T249 (?P<tag>.*?) (?P<json>\{.*\})$")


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


def key_records(path):
    parsed = fixture_bytes.vmd(read_bytes(path))
    return dict(((key["name"], key["frame"]), key) for key in parsed["bone_keys"])

def close(one, other, epsilon=EPSILON):
    return abs(float(one) - float(other)) <= epsilon


def same_point(one, other, epsilon=EPSILON):
    return all(close(a, b, epsilon) for a, b in zip(one or (), other or ()))


def refusal_problems(answer, names, before, after, what):
    """一条被拒的手势：答案说不成立、点名那几根骨、候选姿势一格不留、撤销栈的两格一格不动。"""
    problems = []
    if answer.get("ok") is not False:
        problems.append("%s: the gesture was not refused (the answer says ok=%r, %r)"
                        % (what, answer.get("ok"), str(answer.get("said"))[:200]))
    for name in names:
        if name not in str(answer.get("said") or ""):
            problems.append("%s: the answer does not name the bone %r that the gesture does not apply to (%r)"
                            % (what, name, str(answer.get("said"))[:200]))
    for cell in ("undo_depth", "undo_cursor"):
        if after.get(cell) != before.get(cell):
            problems.append("%s: the refused gesture moved the undo stack's %s (%r -> %r)"
                            % (what, cell, before.get(cell), after.get(cell)))
    if after.get("candidate_poses") != 0 or list(after.get("gesture_bones") or ()):
        problems.append("%s: the refused gesture left %r candidate pose(s) on %r"
                        % (what, after.get("candidate_poses"), after.get("gesture_bones")))
    return problems


def still_refused_problems(answer, before, after, what):
    """一条被拒的手势之后那一下移动：也不成立、候选一格不留、撤销栈不动（它不点名：手势根本没起来）。"""
    problems = []
    if answer.get("ok") is not False:
        problems.append("%s: this move was not refused (ok=%r)" % (what, answer.get("ok")))
    for cell in ("undo_depth", "undo_cursor"):
        if after.get(cell) != before.get(cell):
            problems.append("%s: the refused move changed the undo stack's %s (%r -> %r)"
                            % (what, cell, before.get(cell), after.get(cell)))
    if after.get("candidate_poses"):
        problems.append("%s: the refused move left %r candidate pose(s)" % (what, after.get("candidate_poses")))
    return problems


def held_problems(cells, names, what):
    """这一条手势落在哪几根骨上：候选名单就是那份名单，一格不多一格不少。"""
    problems = []
    if cells.get("candidate_poses") != len(names):
        problems.append("%s: the session reports %r candidate pose(s) where %d bone(s) can be moved"
                        % (what, cells.get("candidate_poses"), len(names)))
    if sorted(cells.get("gesture_bones") or ()) != sorted(names):
        problems.append("%s: the candidate pose covers %r where the bones this gesture applies to are %r"
                        % (what, cells.get("gesture_bones"), sorted(names)))
    return problems


def moved_problems(before, after, moved, still, what, epsilon=EPSILON):
    """世界位置：该动的那几根动了，不该动的一根都没动。"""
    problems = []
    for name in moved:
        if same_point(before.get(name), after.get(name), epsilon):
            problems.append("%s: %r did not move (%r -> %r): the gesture applies to it"
                            % (what, name, before.get(name), after.get(name)))
    for name in still:
        if not same_point(before.get(name), after.get(name), epsilon):
            problems.append("%s: %r moved (%r -> %r) although this gesture does not apply to it"
                            % (what, name, before.get(name), after.get(name)))
    return problems


def verdict_of(op):
    """一次拖动那一门的答案：成不成立、落在哪几根上、跳过了哪几根。"""
    return {"ok": op.get("ok"), "group": [one.get("bone_name") for one in op.get("group") or ()],
            "skipped": list(op.get("skipped") or ())}


def drag_problems(op, applies, skipped, what):
    """一次拖动的答案：成不成立、动的那一组是哪几根、跳过的是哪几根（applies 空 = 对谁都不成立）。"""
    problems = []
    wanted = list(applies)
    group = [one.get("bone_name") for one in op.get("group") or ()]
    if op.get("ok") is not bool(wanted):
        problems.append("%s: the drag's own answer says ok=%r where this gesture %s (%r)"
                        % (what, op.get("ok"),
                           ("applies to %r" % (wanted,)) if wanted else "applies to no bone",
                           str(op.get("error"))[:220]))
    if group != wanted:
        problems.append("%s: the group the drag moved is %r where the bones this gesture applies to are %r"
                        % (what, group, wanted))
    if list(op.get("skipped") or ()) != list(skipped):
        problems.append("%s: the drag says it skipped %r where the bones this gesture does not apply to are %r"
                        % (what, op.get("skipped"), list(skipped)))
    return problems


class TheBoneDecidesWhetherTheGestureAppliesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.pair = pair_model()
        cls.motion = motion_fixture()
        cls.group = group_model()
        cls.flipped = group_model("group-flipped", FLIPPED_FLAGS)
        cls.proc = run_window(script_file("the-whole-string.py", filled(SCRIPT)))
        cls.blob = text_of(cls.proc)
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(cls.blob)))
        cls.cells = readings(cls.blob)
        wanted = ["PAIR_WORLD", "SAID export_before", "SAID select_circle", "CELL circle_selected",
                  "KEYS circle_before", "SAID circle_g", "CELL circle_g", "SAID circle_move",
                  "CELL circle_move", "SAID circle_escape", "CELL circle_escape", "KEYS circle_after",
                  "SAID export_after_circle", "SAID square_g", "CELL square_g", "SAID square_move",
                  "CELL square_move", "PANEL square_during", "PAIR_WORLD_DURING", "SAID square_return",
                  "CELL square_return", "PANEL square_written", "KEYS square_written",
                  "SAID export_after_square", "CELL square_undone", "SAID export_undone",
                  "SAID keyboard_on_the_viewport", "CELL group_selected", "GROUP_WORLD_BEFORE",
                  "SAID group_g", "CELL group_g",
                  "SAID group_move", "CELL group_move", "GROUP_WORLD_AFTER", "SAID group_escape",
                  "CELL group_escape", "KEYS group_open", "KEYS group_partial", "CELL still_selected",
                  "KEYS still_before", "SAID still_g", "CELL still_g", "SAID still_move",
                  "CELL still_move", "KEYS still_after", "CELL still_after", "CELL group_open",
                  "SAID type_neither_px", "SAID type_neither_rx"]
        for slot in (SQUARE, CIRCLE):
            for component in ("px", "rx"):
                wanted += ["SAID type_%d_%s" % (slot, component), "CELL type_%d_%s" % (slot, component),
                           "SAID commit_%d_%s" % (slot, component), "CELL commit_%d_%s" % (slot, component),
                           "KEYS commit_%d_%s" % (slot, component)]
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s): %s" % (missing, fold(cls.blob)))
        cls.markers = markers_of(dump("pick-control", cls.group, ["pick:1,1"]))
        cls.flipped_markers = markers_of(dump("pick-flipped", cls.flipped, ["pick:1,1"]))
        cls.control = cls.the_verdicts("control", cls.group, cls.markers)
        cls.turned = cls.the_verdicts("flipped", cls.flipped, cls.flipped_markers)

    @classmethod
    def the_verdicts(cls, name, model, markers):
        """同一串手势：每根骨上按一次平移那一门，再在两根骨上按一次旋转那一门（中间丢掉候选）。"""
        ops = []
        slots = []
        for bone in range(len(GROUP)):
            ops += [drag_op(TRANSLATE_HANDLE, markers[bone]["marker"], DRAG_STEP["translate"]), "cancel"]
            slots.append(bone)
        rotate_wanted = (TURNS, NEITHER)
        rotate_at = {}
        for bone in rotate_wanted:
            rotate_at[bone] = len(ops)
            ops += [drag_op(ROTATE_HANDLE, markers[bone]["marker"], DRAG_STEP["rotate"]), "cancel"]
        data = dump("verdicts-" + name, model, ops)
        out = {"translate": {}, "rotate": {}}
        for position, bone in enumerate(slots):
            out["translate"][bone] = op_result(data, position * 2)
        for bone in rotate_wanted:
            out["rotate"][bone] = op_result(data, rotate_at[bone])
        return out

    def reading(self, tag):
        self.assertIn(tag, self.cells, "the script printed no %r line" % tag)
        return self.cells[tag]

    def export_records(self, name):
        path = os.path.join(TMP, name + ".vmd")
        self.assertTrue(os.path.isfile(path), "the export %r wrote no file" % path)
        return key_records(path)

    # 一、不能平移的那一根上按 g
    def test_a_bone_that_cannot_be_moved_refuses_the_g_gesture(self):
        before = self.reading("CELL circle_selected")
        refused = self.reading("SAID circle_g")
        held = self.reading("CELL circle_g")
        moved = self.reading("CELL circle_move")
        dropped = self.reading("CELL circle_escape")
        problems = refusal_problems(refused, ("circle",), before, held, "the g gesture on 'circle'")
        problems += still_refused_problems(self.reading("SAID circle_move"), before, moved,
                                           "the pointer move after that refusal")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(dropped.get("candidate_poses"), 0, "the dropped gesture left %r candidate pose(s)"
                         % (dropped.get("candidate_poses"),))
        self.assertEqual(self.reading("KEYS circle_after"), self.reading("KEYS circle_before"),
                         "the refused gesture wrote a key: %r -> %r"
                         % (self.reading("KEYS circle_before"), self.reading("KEYS circle_after")))
        self.assertEqual(read_bytes(os.path.join(TMP, "pair-after-circle.vmd")),
                         read_bytes(os.path.join(TMP, "pair-before.vmd")),
                         "the refused gesture changed the bytes the session exports")
        print("[T249] circle refused: %r" % (str(refused.get("said"))[:200],))

    # 二、能平移的那一根上按同样一串
    def test_a_bone_that_can_be_moved_takes_the_gesture_and_the_return_writes_what_the_panel_says(self):
        held = self.reading("CELL square_move")
        problems = held_problems(held, ("square",), "the g gesture on 'square'")
        self.assertEqual(problems, [], "\n".join(problems))
        problems = moved_problems(self.reading("PAIR_WORLD"), self.reading("PAIR_WORLD_DURING"),
                                  ("square",), ("circle",), "the g gesture on 'square'")
        self.assertEqual(problems, [], "\n".join(problems))
        written = self.reading("CELL square_return")
        self.assertEqual(written.get("candidate_poses"), 0,
                         "the Return wrote the key but %r candidate pose(s) are still held"
                         % (written.get("candidate_poses"),))
        self.assertEqual(written.get("undo_cursor"), (held.get("undo_cursor") or 0) + 1,
                         "the Return did not land exactly one undo entry (%r -> %r)"
                         % (held.get("undo_cursor"), written.get("undo_cursor")))
        keys = self.reading("KEYS square_written")
        self.assertIn(FRAME, keys.get("bone:%d" % SQUARE) or (),
                      "the Return wrote no key on the bone it moved: %r" % (keys,))
        self.assertEqual(keys.get("bone:%d" % CIRCLE), self.reading("KEYS circle_before").get("bone:%d" % CIRCLE),
                         "the Return wrote a key on the bone the gesture never applied to: %r" % (keys,))
        panel = self.reading("PANEL square_written")["values"]
        record = self.export_records("pair-after-square")[("square", FRAME)]
        for component, wanted in (("px", record["position"][0]), ("py", record["position"][1]),
                                  ("pz", record["position"][2]), ("rx", record["rotation"][0]),
                                  ("ry", record["rotation"][1]), ("rz", record["rotation"][2]),
                                  ("rw", record["rotation"][3])):
            self.assertAlmostEqual(float(panel.get(component)), float(wanted), delta=2.0e-3,
                                   msg="the panel reads %s=%r and the key the Return wrote carries %r: the number"
                                       " the panel shows and the number that landed are one thing"
                                       % (component, panel.get(component), wanted))
        self.assertNotEqual(tuple(record["position"]), MOTION_POSITION,
                            "the drag wrote the motion's own key back (%r): the candidate value is not what landed"
                            % (record["position"],))
        print("[T249] square: panel %r key %r" % (panel, (record["position"], record["rotation"])))

    # 三、属性面板的数值格读的是同一处判定
    def test_the_panels_numbers_read_the_same_bit_as_the_gesture(self):
        problems = []
        cases = ((CIRCLE, "px", False), (SQUARE, "px", True), (CIRCLE, "rx", True), (SQUARE, "rx", True))
        for slot, component, applies in cases:
            tag = "%d_%s" % (slot, component)
            typed = self.reading("SAID type_" + tag)
            typing = self.reading("CELL type_" + tag)
            committed = self.reading("SAID commit_" + tag)
            after = self.reading("CELL commit_" + tag)
            if typed.get("ok") is not applies:
                problems.append("the panel's %s field of bone #%d: typing says ok=%r where this number %s on it"
                                " (%r)" % (component, slot, typed.get("ok"),
                                           "applies" if applies else "does not apply",
                                           str(typed.get("said"))[:200]))
            if committed.get("ok") is not applies:
                problems.append("the panel's %s field of bone #%d: the commit says ok=%r where this number %s on it"
                                " (%r)" % (component, slot, committed.get("ok"),
                                           "applies" if applies else "does not apply",
                                           str(committed.get("said"))[:200]))
            if not applies:
                for cell in ("undo_depth", "undo_cursor"):
                    if after.get(cell) != typing.get(cell):
                        problems.append("the refused %s field of bone #%d moved the undo stack's %s (%r -> %r)"
                                        % (component, slot, cell, typing.get(cell), after.get(cell)))
                if typing.get("candidate_poses"):
                    problems.append("the refused %s field of bone #%d left %r candidate pose(s) behind"
                                    % (component, slot, typing.get("candidate_poses")))
                self.assertEqual(self.reading("KEYS commit_" + tag), self.reading("KEYS circle_before"),
                                 "the refused %s field of bone #%d wrote a key: %r"
                                 % (component, slot, self.reading("KEYS commit_" + tag)))
            else:
                self.assertEqual(after.get("undo_cursor"), (typing.get("undo_cursor") or 0) + 1,
                                 "the accepted %s field of bone #%d did not land exactly one undo entry"
                                 " (%r -> %r)" % (component, slot, typing.get("undo_cursor"),
                                                  after.get("undo_cursor")))
        for component in ("px", "rx"):
            answer = self.reading("SAID type_neither_" + component)
            if answer.get("ok") is not False or "neither" not in str(answer.get("said") or ""):
                problems.append("the panel's %s field of the bone with both bits false: the answer is ok=%r and"
                                " names it %r" % (component, answer.get("ok"), str(answer.get("said"))[:200]))
        # 同一条骨上两个位各管各的：只能转的那一根，g 不成立而旋转那一格成立
        self.assertIs(self.reading("SAID circle_g").get("ok"), False, self.reading("SAID circle_g").get("said"))
        self.assertIs(self.reading("SAID commit_%d_rx" % CIRCLE).get("ok"), True,
                      "the bone can be rotated and its rotation field was refused: %r"
                      % (str(self.reading("SAID commit_%d_rx" % CIRCLE).get("said"))[:200],))
        self.assertFalse(problems, "\n".join(problems))

    # 四、求值与交付不读这两位
    def test_evaluation_and_delivery_do_not_read_the_two_bits(self):
        world = self.reading("PAIR_WORLD")
        self.assertTrue(same_point(world.get("square"), world.get("circle")),
                        "the two bones carry the same rest pose and the same key, and the frame evaluates them to"
                        " %r and %r: the two bits reached the evaluation" % (world.get("square"),
                                                                             world.get("circle")))
        rest_plus_key = tuple(PAIR_AT[axis] + MOTION_POSITION[axis] for axis in range(3))
        self.assertTrue(same_point(world.get("square"), rest_plus_key, 1.0e-5),
                        "the evaluated world position of the bone is %r where the asset's rest position %r plus the"
                        " motion's own key %r says %r" % (world.get("square"), PAIR_AT, MOTION_POSITION,
                                                          rest_plus_key))
        records = self.export_records("pair-before")
        one = records.get(("square", FRAME))
        other = records.get(("circle", FRAME))
        self.assertIsNotNone(one, "the exported motion holds no key for 'square': %r" % (sorted(records),))
        self.assertIsNotNone(other, "the exported motion holds no key for 'circle': %r" % (sorted(records),))
        self.assertEqual(one["record"][15:], other["record"][15:],
                         "the exported keys of the two bones differ outside their names (%r vs %r): the two bits"
                         " reached the delivery" % (one["record"][15:], other["record"][15:]))
        self.assertTrue(same_point(one["position"], MOTION_POSITION, 1.0e-5),
                        "the exported key of 'square' says %r and the motion's key is %r"
                        % (one["position"], MOTION_POSITION))
        print("[T249] pair world %r record %r" % (world, (one["position"], one["rotation"])))

    # 五、一组里三根不能平移、两根能
    def test_a_group_of_five_keeps_only_the_two_that_can_be_moved(self):
        selected = self.reading("CELL group_selected")
        self.assertEqual(sorted(selected.get("selected_bones") or ()), sorted([name for name, _f in GROUP]),
                         "this arm did not select the whole group of five: %r" % (selected.get("selected_bones"),))
        pressed = self.reading("SAID group_g")
        self.assertIs(pressed.get("ok"), True, "the gesture on a group with two bones that can be moved was"
                                              " refused: %r" % (str(pressed.get("said"))[:300],))
        held = self.reading("CELL group_move")
        problems = held_problems(held, ("moves", "moves2"), "the g gesture on the group of five")
        for name in ("turns", "turns2", "neither"):
            if name not in str(pressed.get("said") or ""):
                problems.append("the answer to the gesture does not name %r among the bones it skipped (%r)"
                                % (name, str(pressed.get("said"))[:300]))
        problems += moved_problems(self.reading("GROUP_WORLD_BEFORE"), self.reading("GROUP_WORLD_AFTER"),
                                   ("moves", "moves2"), ("turns", "turns2", "neither"),
                                   "the g gesture on the group of five")
        self.assertEqual(problems, [], "\n".join(problems))
        dropped = self.reading("CELL group_escape")
        self.assertEqual(dropped.get("candidate_poses"), 0, "the dropped gesture left %r candidate pose(s)"
                         % (dropped.get("candidate_poses"),))
        self.assertEqual(self.reading("KEYS group_partial"), self.reading("KEYS group_open"),
                         "a drag (no Return) wrote a key: %r -> %r"
                         % (self.reading("KEYS group_open"), self.reading("KEYS group_partial")))
        for tag in ("CELL group_open", "CELL group_escape"):
            self.assertIs(self.reading(tag).get("dirty"), False,
                          "%s: the session counts itself dirty although nothing was written" % (tag,))
        print("[T249] group: %r" % (str(pressed.get("said"))[:300],))

    # 六、一组里全都不能平移
    def test_a_group_where_none_can_be_moved_is_refused_whole(self):
        before = self.reading("CELL still_selected")
        self.assertEqual(sorted(before.get("selected_bones") or ()), sorted(["turns", "turns2", "neither"]),
                         "this arm did not select the three bones that cannot be moved: %r"
                         % (before.get("selected_bones"),))
        refused = self.reading("SAID still_g")
        after = self.reading("CELL still_g")
        problems = refusal_problems(refused, ("turns", "turns2", "neither"), before, after,
                                    "the g gesture on three bones that cannot be moved")
        moved = self.reading("CELL still_move")
        problems += still_refused_problems(self.reading("SAID still_move"), before, moved,
                                           "the pointer move after that refusal")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.reading("KEYS still_after"), self.reading("KEYS still_before"),
                         "the refused gesture wrote a key: %r -> %r"
                         % (self.reading("KEYS still_before"), self.reading("KEYS still_after")))
        self.assertIs(self.reading("CELL still_after").get("dirty"), False,
                      "the refused gesture made the session dirty: something was written")
        print("[T249] still refused: %r" % (str(refused.get("said"))[:260],))

    # 七、画出来的形状与这条判定同源
    def test_the_marker_shape_and_the_verdict_are_one_reading(self):
        problems = []
        for name, markers, verdicts in (("control", self.markers, self.control["translate"]),
                                        ("flipped", self.flipped_markers, self.turned["translate"])):
            for bone in range(len(GROUP)):
                mark = markers.get(bone)
                if mark is None:
                    problems.append("%s: the pick reading holds no candidate for bone #%d" % (name, bone))
                    continue
                applies = bool(verdicts[bone].get("ok"))
                square = mark.get("shape") == "square"
                if square is not applies:
                    problems.append("%s bone #%d %r: the marker is drawn as %r and the translate gesture says"
                                    " ok=%r: the shape and the verdict are the same reading"
                                    % (name, bone, mark.get("name"), mark.get("shape"), verdicts[bone].get("ok")))
        for bone in range(len(GROUP)):
            one = self.markers.get(bone)
            other = self.flipped_markers.get(bone)
            if one is None or other is None or not same_point(one.get("marker"), other.get("marker"), 0.01):
                problems.append("bone #%d: the two copies project it to %r and %r, so the two pictures are not of"
                                " the same skeleton in the same place"
                                % (bone, one and one.get("marker"), other and other.get("marker")))
        first = [self.markers[bone]["shape"] for bone in range(len(GROUP))]
        second = [self.flipped_markers[bone]["shape"] for bone in range(len(GROUP))]
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(first, ["square", "square", "circle", "circle", "circle"],
                         "the shapes of the five bones are %r where their movable bits say %r"
                         % (first, ["square", "square", "circle", "circle", "circle"]))
        self.assertEqual(second, ["circle", "circle", "square", "square", "square"],
                         "the shapes of the five flipped bones are %r where their movable bits say %r"
                         % (second, ["circle", "circle", "square", "square", "square"]))
        print("[T249] shapes %r -> %r" % (first, second))

    # 八、只翻一个位，平移的答案逐根相反、旋转的答案一根都不变
    def test_the_same_gestures_turn_around_when_one_bit_is_flipped(self):
        problems = []
        for bone in range(len(GROUP)):
            name = GROUP[bone][0]
            was = [name] if GROUP[bone][1] & models.MOVE else []
            now = [name] if FLIPPED_FLAGS[name] & models.MOVE else []
            problems += drag_problems(self.control["translate"][bone], was,
                                      [] if was else [name],
                                      "the translate drag on %r of the copy the bits were written into" % name)
            problems += drag_problems(self.turned["translate"][bone], now,
                                      [] if now else [name],
                                      "the translate drag on %r of the copy with that one bit flipped" % name)
            if was == now:
                problems.append("bone #%d %r: flipping the movable bit changed nothing (both copies say %r)"
                                % (bone, name, "applies" if was else "does not apply"))
        for bone in (TURNS, NEITHER):
            name = GROUP[bone][0]
            control = verdict_of(self.control["rotate"][bone])
            turned = verdict_of(self.turned["rotate"][bone])
            if control != turned:
                problems.append("the rotate drag on %r answers %r in the first copy and %r in the copy whose movable"
                                " bit alone moved: the two bits are two things"
                                % (name, control, turned))
        problems += drag_problems(self.turned["rotate"][NEITHER], [], ["neither"],
                                  "the rotate drag on 'neither' of the flipped copy")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T249] translate ok control %r flipped %r"
              % ([verdict_of(self.control["translate"][b])["ok"] for b in range(len(GROUP))],
                 [verdict_of(self.turned["translate"][b])["ok"] for b in range(len(GROUP))]))

    # 成对的反证：同一套判据喂给坏读数，各条都必须红
    def test_the_judgements_turn_red_on_bad_readings(self):
        before = self.reading("CELL still_selected")
        after = self.reading("CELL still_g")
        good = refusal_problems(self.reading("SAID still_g"), ("turns", "turns2", "neither"), before, after, "good")
        self.assertEqual(good, [], "the control reading is judged red: %r" % (good,))
        accepted = dict(self.reading("SAID still_g"), ok=True)
        self.assertTrue(refusal_problems(accepted, ("turns",), before, after, "an accepted gesture"),
                        "a gesture that was not refused was accepted by the judgement")
        nameless = dict(self.reading("SAID still_g"), said="NOTHING was written")
        self.assertTrue(refusal_problems(nameless, ("turns",), before, after, "a nameless refusal"),
                        "a refusal that names no bone was accepted")
        moved_stack = dict(self.reading("CELL still_g"), undo_depth=(before.get("undo_depth") or 0) + 1)
        self.assertTrue(refusal_problems(self.reading("SAID still_g"), ("turns",), before, moved_stack,
                                         "a refusal that moved the stack"),
                        "a refusal that moved the undo stack was accepted")
        held = dict(self.reading("SAID still_g"), ok=True)
        self.assertTrue(refusal_problems(held, ("turns",), before,
                                         dict(after, candidate_poses=1, gesture_bones=["turns"]),
                                         "a refusal that kept a candidate"),
                        "a refusal that left a candidate pose behind was accepted")
        self.assertTrue(held_problems(dict(after, candidate_poses=1, gesture_bones=["turns"]), ("moves", "moves2"),
                                      "one bone held"), "a one-bone candidate set was accepted where two apply")
        self.assertTrue(moved_problems({"a": [0.0, 0.0, 0.0]}, {"a": [0.0, 0.0, 0.0]}, ("a",), (),
                                       "a bone that did not move"),
                        "a bone the gesture applies to that did not move was accepted")
        self.assertTrue(moved_problems({"a": [0.0, 0.0, 0.0]}, {"a": [1.0, 0.0, 0.0]}, (), ("a",),
                                       "a bone that moved although the gesture does not apply to it"),
                        "a bone that moved although the gesture does not apply to it was accepted")
        control = self.control["translate"][TURNS]
        self.assertFalse(drag_problems(control, [], ["turns"], "the control refusal"), "the control is judged red")
        self.assertTrue(drag_problems(control, ["turns"], [], "a drag that skipped nothing"),
                        "a drag whose skipped list is empty was accepted")
        self.assertTrue(drag_problems(dict(control, ok=True, group=[]), [], ["turns"], "a drag that moved nothing"),
                        "a drag that says it moved nothing while it skipped the bone was accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
