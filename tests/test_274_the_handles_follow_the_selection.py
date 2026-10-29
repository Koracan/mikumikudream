#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两个真窗口进程（每一臂一条脚本加一张整窗 PNG：手柄在像素上只能从窗口里读），
#   所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""轴手柄跟着选择里真正做得到的事收。

判的是那一处决定：视口只画选择里至少一根骨做得到的那一族（一根都不能就不画），读数报出"画了几族"
与"选择里能动、能转各几根"。两条缝：无窗口那一半是 gizmo_dump 报的 handles 那一段（命令行的算子，
不起窗口），窗口那一半是探针 [GIZMO] 行报的同一组格，同一跑里还留着一张整窗 PNG。

样机用 fixture DSL 写：四根骨除"能平移 / 能旋转"这两个位以外逐字段相同，位置各不相同，于是
"哪一根能动、哪一根能转"的差别只有 PMX 里那两个位；模型只画一个退化三角形（画面上一个像素都没有），
所以视口里带彩的像素只可能是手柄。

一、一根都不能：读数 0 族、两族都没画、每族 0 根；同一个选择在那个真窗口那一臂的画面上，骨骼像素周围
   一段手柄长度之内一个带彩像素、一个暖色像素都没有。
二、一根能动、两根不能（三根一组）：两族照画，读数报能动 1、不能 2（不能 = 选中的减去能动的）。
三、两样都行：两族都画（正控），每一族至少一根（这份样机上平移族三根、旋转族三到四根——正对镜头的
   那一根轴投不出线段，就不画）；真窗口那一臂的画面上三条轴的带彩像素与旋转族那只圆环都在。
四、读数与那一帧的像素一致：同一个真窗口那一臂里 [GIZMO] 的格与视口那一片的像素互相点名——0 族就没有
   手柄像素，有族就有，旋转族画了才有那只圆环。
五、手柄不画的时候，那一门手势仍能被键起手并给出"整条拒绝并点名"的答案：同一个 g 键，点在什么都做不到
   的那一根上被整条拒绝且名中有它，点在两样都行的那一根上起手成功；两条都不写盘、撤销栈一格不动。
六、反证：让两族永远都画（$MMDM_GIZMO_DRAW_ALL_HANDLES=1），第一条的判定函数拿同一组格喂进去必须红，
   并点名 families_drawn。

期望值来自样机的字节（那位是我们自己写进 PMX 的）、同一臂里产品另一条读数（[PIXEL-OF] 投出来的骨骼像素）
与手柄自己的定长；没有一条读 src/ 下的文本，不取钟。

判不了什么：
- 像素分不出"平移族没画、旋转族画了"：两族的三条轴是同样三个颜色，圆环（暖色）只证明旋转族在。一族与
  两族的分别只有读数说得清（第一条与第二条判的是格，第三条判的是两族都画时圆环也在）。
- 手柄该不该更小、谁挡谁、抗锯齿边缘那几个像素：本票只判画与不画。
- 控制器（不是骨的那一种）不带这两个位，选中它时两族都画，本模块不判它。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from door_support import door  # noqa: E402
from test_152_one_command_one_png import png_pixels  # noqa: E402
from test_156_the_window_shows_the_grid_the_axes_and_the_handles import (  # noqa: E402
    HANDLE_LENGTH, HANDLE_REACH, bone_pixel_of, handles_near, hues_of, pixels_in, viewport_of)

import bone_overlay_models as models  # noqa: E402
import control_port_support  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t274-the-handles-follow-the-selection")

CLI = os.path.join(ROOT, "build", "mmdm.exe")
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
VIEWPORT = "1280x800"

#   四根骨：除那两个位以外逐字段相同（同一高度、都没有父骨）；位置各不相同，于是拾取与像素能一根一根分开。
BONES = (("both", models.PLAIN),
         ("turns", models.STILL),
         ("moves", models.MOVE | models.VISIBLE | models.OPERABLE),
         ("still", models.VISIBLE | models.OPERABLE))
BONE_X = (-6.0, 0.0, 6.0, 12.0)
BONE_Y = 10.0
BOTH, TURNS, MOVES, STILL = 0, 1, 2, 3
#   三根一组：一根能动、两根不能（能动的只有 both；能转的是 both 与 turns）。
GROUP = (BOTH, TURNS, STILL)
#   手指停在视口里的一个像素上：模态手势从指针停的地方起手。
POINTER = (420.0, 300.0)

#   反证缝：让两族永远都画。
INJECTION = "MMDM_GIZMO_DRAW_ALL_HANDLES"

#   读数里那八格（dump 的 handles 那一段与探针 [GIZMO] 行上的同一组名字，探针那一侧带 handles_ 前缀）。
CELLS = ("selected", "can_translate", "can_rotate", "families_drawn", "translate_drawn", "rotate_drawn",
         "translate_count", "rotate_count")

#   画面上认手柄的三个数：旋转族那只圆环的半径就是手柄的定长（容差是环自己那一条线的宽度），
#   一族手柄至少铺出这么多像素，一个偶然的像素不是手柄。
RING_BAND = 8.0
MIN_RING_PIXELS = 100
MIN_HANDLE_PIXELS = 100
MAX_STRAY_PIXELS = 8

TAG = re.compile(r"^T274 (?P<tag>\S+) (?P<json>\{.*\})$")
GIZMO_LINE = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) ")
HANDLE_CELL = re.compile(r"(handles_[a-z_]+)=(\S+)")


def model_path():
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, "can-do.pmx")


def the_model():
    bones = []
    for slot, (name, flags) in enumerate(BONES):
        bones.append({"name": name, "flags": flags, "pos": (BONE_X[slot], BONE_Y, 0.0), "parent": -1})
    return models.write(model_path(), bones)


def flags_of(slots):
    return [BONES[slot][1] for slot in slots]


def expectation(slots):
    """由这份样机的骨头位算出的期望：能动几根、能转几根、因此画几族。"""
    flags = flags_of(slots)
    can_translate = sum(1 for one in flags if one & models.MOVE)
    can_rotate = sum(1 for one in flags if one & models.ROTATE)
    return {"selected": len(flags), "can_translate": can_translate, "can_rotate": can_rotate,
            "families_drawn": (1 if can_translate else 0) + (1 if can_rotate else 0),
            "translate_drawn": bool(can_translate), "rotate_drawn": bool(can_rotate)}


def environment():
    env = dict(os.environ)
    env["PATH"] = gui_environment().qt_bin + os.pathsep + env.get("PATH", "")
    env.pop(INJECTION, None)
    for name in ("MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_HIT_NEAREST",
                 "MMDM_EDIT_BYPASS", "MMDM_PICK_NEAREST_BONE"):
        env.pop(name, None)
    return env


# --- 无窗口那一半：gizmo_dump 的 handles 那一段 -----------------------------------------------------

def dump(name, slots, injected=False):
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    argv = [CLI, "gizmo_dump", "--output", path, "--model", model_path(), "--viewport-size", VIEWPORT]
    for slot in slots:
        argv += ["--op", "select:%d" % slot]
    env = environment()
    if injected:
        env[INJECTION] = "1"
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)
    if not os.path.isfile(path):
        raise AssertionError("the gizmo reading %r wrote no dump (rc=%d): %s"
                             % (name, proc.returncode, text_of(proc)[-2500:]))
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    block = data.get("handles")
    if not isinstance(block, dict):
        return proc, {}
    return proc, dict((cell, block.get(cell)) for cell in CELLS)


# --- 窗口那一半：探针 [GIZMO] 行上的同一组格，加一张整窗 PNG ---------------------------------------

#   开场那几下（空工程 -> 追加这份模型）占最前面 OPENED 个位置，探针自己那一步（拍 PNG 那一趟）紧跟
#   其后，脚本里自己写的那几下再从 OPENED + 1 起算。下面的 op 号都由 OPENED 加出来，不写死。
OPENED = len(tuple(door(model_path())))

SCRIPT_HEAD = """
import json
import mmdm

MODEL = %s
DOOR = %s

def trying(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as problem:
        return {"ok": False, "said": type(problem).__name__ + ": " + str(problem).replace(chr(10), " "),
                "data": {}}
    data = answer.get("data")
    return {"ok": bool(answer.get("ok")), "said": " ".join(str(line) for line in (answer.get("log") or [])),
            "data": data if isinstance(data, dict) else {}}

def say(tag, payload):
    print("T274 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)

def cells():
    state = trying("state")["data"] or {}
    return dict((name, state.get(name)) for name in
                ("candidate_poses", "gesture_bones", "selected_bones", "undo_depth", "undo_cursor", "frame"))
_opened = {}
for _name, _params in DOOR:
    _opened = trying(_name, **_params)
say("open", _opened)
say("opened", cells())
""" % (json.dumps(model_path()), repr(tuple(door(model_path()))))

#   两样都行的那一臂：先看只能转的那一根（平移族不画），再看两样都行的这一根（同一个 g 键起手成功），
#   再看三根一组（能动 1、不能 2），最后站回两样都行的这一根上留一张画面。
SCRIPT_BOTH = SCRIPT_HEAD + """
say("place", trying("gizmo_mouse", phase="move", x=%r, y=%r))
say("turns", trying("select_row", row="bone:%d", mode="replace"))
say("turns_g", trying("viewport_key", key="g"))
say("both", trying("select_row", row="bone:%d", mode="replace"))
say("both_g", trying("viewport_key", key="g"))
say("after_both_g", cells())
say("escape", trying("viewport_key", key="escape"))
say("after_escape", cells())
say("group_%d", trying("select_row", row="bone:%d", mode="add"))
say("group_%d", trying("select_row", row="bone:%d", mode="add"))
say("back", trying("select_row", row="bone:%d", mode="replace"))
say("display", trying("render_display", grid="off", axes="off"))
say("pixel", trying("pixel_of", bone=%d))
""" % (POINTER[0], POINTER[1], TURNS, BOTH, TURNS, TURNS, STILL, STILL, BOTH, BOTH)

#   一根都做不到的那一臂：同一串 g / r 两个键都被整条拒绝并点名，然后留一张画面。
SCRIPT_STILL = SCRIPT_HEAD + """

say("place", trying("gizmo_mouse", phase="move", x=%r, y=%r))
say("still", trying("select_row", row="bone:%d", mode="replace"))
say("still_g", trying("viewport_key", key="g"))
say("still_r", trying("viewport_key", key="r"))
say("after", cells())
say("display", trying("render_display", grid="off", axes="off"))
say("pixel", trying("pixel_of", bone=%d))
""" % (POINTER[0], POINTER[1], STILL, STILL)


def script_file(name, source):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def run_window(name, source):
    target = os.path.join(TMP, name + ".png")
    if os.path.isfile(target):
        os.remove(target)
    env = control_port_support.window_environment()
    env["PATH"] = gui_environment().qt_bin + os.pathsep + env.get("PATH", "")
    env.pop(INJECTION, None)
    env["QT_QPA_PLATFORM"] = "windows"
    argv = [GUI, "python", "--script", script_file(name, source), "--shot", target]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)
    return {"proc": proc, "text": text_of(proc), "shot": target}


def tags_of(text):
    out = {}
    for line in (text or "").splitlines():
        match = TAG.match(line)
        if match is not None:
            out[match.group("tag")] = json.loads(match.group("json"))
    return out


def gizmo_cells(text):
    """每一条 [GIZMO] 行上那八格，按 op 的序号。"""
    out = {}
    for line in (text or "").splitlines():
        head = GIZMO_LINE.match(line)
        if head is None:
            continue
        found = dict(HANDLE_CELL.findall(line))
        out[int(head.group("index"))] = dict((name[8:], found[name]) for name in found)
    return out


def as_numbers(cells):
    """探针那一侧印的是文本：能转成整数的转成整数，两个布尔位转成 True / False。"""
    out = {}
    for name, value in (cells or {}).items():
        if name in ("translate_drawn", "rotate_drawn"):
            out[name] = value == "1"
            continue
        try:
            out[name] = int(value)
        except (TypeError, ValueError):
            out[name] = None
    return out


# --- 判定函数（正控与反证喂的是同一份） -------------------------------------------------------------

def drawn_problems(label, cells, expected):
    """读数的八格里那六格：一族画不画由选择里能做到它的骨的根数决定。"""
    problems = []
    for name in ("selected", "can_translate", "can_rotate", "families_drawn", "translate_drawn", "rotate_drawn"):
        want = expected.get(name)
        got = (cells or {}).get(name)
        if got is None:
            problems.append("%s: the reading has no %s cell (it reports %s)"
                            % (label, name, sorted((cells or {}))))
            continue
        if got != want:
            problems.append("%s: %s reads %r while the bones' own bits (the asset's bytes) say %r"
                            % (label, name, got, want))
    return problems


def count_problems(label, cells):
    """画出来的那一族至少有一根手柄；没画的那一族一根都没有（同一条决定的另一面）。"""
    problems = []
    for family in ("translate", "rotate"):
        drawn = (cells or {}).get(family + "_drawn")
        count = (cells or {}).get(family + "_count")
        if count is None or drawn is None:
            problems.append("%s: the reading does not report the %s family's drawn flag and count (it reports %s)"
                            % (label, family, sorted(cells or {})))
            continue
        if drawn and count <= 0:
            problems.append("%s: the %s family is reported drawn and it holds %r handle(s): a drawn family has"
                            " at least one" % (label, family, count))
        if not drawn and count != 0:
            problems.append("%s: the %s family is reported NOT drawn and it still holds %r handle(s)"
                            % (label, family, count))
    return problems


def warm_ring(picture, viewport, pixel):
    """视口里"暖色"（红绿都明显多过蓝）的像素到骨骼像素的距离：旋转族那只圆环是画面上唯一这种颜色的东西。"""
    out = []
    for x, y, colour in pixels_in(picture, viewport):
        red, green, blue = colour
        if red > 120 and green > 100 and blue < 160 and red > 1.2 * blue and green > 1.2 * blue:
            out.append(((x - pixel[0]) ** 2 + (y - pixel[1]) ** 2) ** 0.5)
    return out


def picture_problems(label, cells, handle_near, ring):
    """读数与那一帧的像素：说没画就没有手柄像素，说画了就有；圆环只证明旋转族。"""
    problems = []
    families = (cells or {}).get("families_drawn")
    count = handle_near[2] if handle_near is not None else 0
    if families is None:
        return ["%s: this run's reading carries no families_drawn cell (it reports %s), so whether the picture"
                " agrees with it cannot be read; the frame holds %d coloured pixel(s) within %.0f pixels of the"
                " bone's pixel and %d ring pixel(s)" % (label, sorted(cells or {}), count, HANDLE_REACH, len(ring))]
    if families == 0:
        if count > MAX_STRAY_PIXELS:
            problems.append("%s: the reading says no handle family was drawn and the frame holds %d coloured"
                            " pixel(s) within %.0f pixels of the bone's pixel (a stray pixel is at most %d):"
                            " a handle is in the picture" % (label, count, HANDLE_REACH, MAX_STRAY_PIXELS))
        if len(ring) > MAX_STRAY_PIXELS:
            problems.append("%s: the reading says no handle family was drawn and the frame holds %d ring"
                            " pixel(s) (the rotate family's own circle)" % (label, len(ring)))
        return problems
    if count < MIN_HANDLE_PIXELS:
        problems.append("%s: the reading says %r family(ies) were drawn and the frame holds only %d coloured"
                        " pixel(s) within %.0f pixels of the bone's pixel (one family lays down at least %d)"
                        % (label, families, count, HANDLE_REACH, MIN_HANDLE_PIXELS))
    if (cells or {}).get("rotate_drawn"):
        if len(ring) < MIN_RING_PIXELS:
            problems.append("%s: the reading says the rotate family was drawn and the frame holds %d ring"
                            " pixel(s) (its circle is a whole turn, at least %d)" % (label, len(ring),
                                                                                    MIN_RING_PIXELS))
        else:
            close = min(ring)
            far = max(ring)
            if close < HANDLE_LENGTH - RING_BAND or far > HANDLE_LENGTH + RING_BAND:
                problems.append("%s: the rotate family's circle sits between %.1f and %.1f pixels from the"
                                " bone's pixel while one handle's own length is %.0f (allowed %.0f either side)"
                                % (label, close, far, HANDLE_LENGTH, RING_BAND))
    elif (cells or {}).get("families_drawn"):
        if len(ring) > MAX_STRAY_PIXELS:
            problems.append("%s: the reading says the rotate family was NOT drawn and the frame holds %d ring"
                            " pixel(s)" % (label, len(ring)))
    return problems


def refusal_problems(label, answer, after, bone_name, opened=None):
    """整条拒绝并点名：不是 ok、名中有这根骨、候选姿势与撤销栈一格没动（栈那两格与开场那一刻相同）。"""
    problems = []
    said = (answer or {}).get("said") or ""
    if (answer or {}).get("ok"):
        problems.append("%s: the %s gesture was taken (ok=true: %s) while the selection's own bits say the"
                        " gesture would move nothing" % (label, label, said[:300]))
    if bone_name not in said:
        problems.append("%s: the refusal does not name the bone %r (it says %r)" % (label, bone_name, said[:300]))
    if "refus" not in said and "do not say" not in said:
        problems.append("%s: the answer does not say the whole gesture was refused (it says %r)"
                        % (label, said[:300]))
    state = after or {}
    if state.get("candidate_poses") != 0:
        problems.append("%s: the refused gesture held %r candidate pose(s)" % (label, state.get("candidate_poses")))
    before = opened or {}
    if (state.get("undo_depth"), state.get("undo_cursor")) != (before.get("undo_depth"), before.get("undo_cursor")):
        problems.append("%s: the refused gesture moved the undo stack (%r / %r, it stood at %r / %r)"
                        % (label, state.get("undo_depth"), state.get("undo_cursor"),
                           before.get("undo_depth"), before.get("undo_cursor")))
    if state.get("gesture_bones"):
        problems.append("%s: the refused gesture names bones as being moved (%r)"
                        % (label, state.get("gesture_bones")))
    return problems


def taken_problems(label, answer):
    """正控：同一条键在能做到它的那一根上起手成功。"""
    said = (answer or {}).get("said") or ""
    if not (answer or {}).get("ok"):
        return ["%s: the same key was refused on a bone that can do the gesture (it says %r)" % (label, said[:300])]
    if "modal drag was started" not in said:
        return ["%s: the answer does not say a drag was started (it says %r)" % (label, said[:300])]
    return []


class TheHandleFamiliesComeFromTheSelectionTest(unittest.TestCase):
    """一、二、三、六：读数那八格（无窗口的 gizmo_dump 那一半，加反证那一臂）。"""

    @classmethod
    def setUpClass(cls):
        the_model()
        cls.arms = {}
        for name, slots, injected in (("both", (BOTH,), False),
                                      ("turns", (TURNS,), False),
                                      ("moves", (MOVES,), False),
                                      ("still", (STILL,), False),
                                      ("nothing", (STILL,), True)):
            proc, cells = dump(name, slots, injected)
            cls.arms[name] = {"proc": proc, "cells": cells, "slots": slots, "injected": injected}

    def cells(self, name):
        arm = self.arms[name]
        self.assertEqual(arm["proc"].returncode, 0,
                         "the gizmo reading %r has to be green before its cells are read: %s"
                         % (name, text_of(arm["proc"])[-2500:]))
        return arm["cells"]

    def test_a_selection_that_can_do_nothing_draws_no_family(self):
        cells = self.cells("still")
        print("[T274-nothing] %s" % (cells,))
        problems = drawn_problems("the 'still' bone (neither bit)", cells, expectation((STILL,)))
        problems += count_problems("the 'still' bone", cells)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_selection_that_can_do_both_draws_both_families(self):
        both = self.cells("both")
        turns = self.cells("turns")
        moves = self.cells("moves")
        print("[T274-both] %s" % (both,))
        print("[T274-turns] %s" % (turns,))
        print("[T274-moves] %s" % (moves,))
        problems = drawn_problems("the 'both' bone", both, expectation((BOTH,)))
        problems += count_problems("the 'both' bone", both)
        problems += drawn_problems("the 'turns' bone (rotate only)", turns, expectation((TURNS,)))
        problems += count_problems("the 'turns' bone", turns)
        problems += drawn_problems("the 'moves' bone (translate only)", moves, expectation((MOVES,)))
        problems += count_problems("the 'moves' bone", moves)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_arm_that_always_draws_both_turns_the_first_criterion_red(self):
        injected = self.cells("nothing")
        print("[T274-counter] %s" % (injected,))
        problems = drawn_problems("the injected arm ($%s=1)" % INJECTION, injected, expectation((STILL,)))
        self.assertNotEqual(problems, [],
                            "the injection that draws both families for a selection that can do nothing left the"
                            " first criterion green: $%s=1 is not judged" % INJECTION)
        self.assertTrue(any("families_drawn" in problem for problem in problems),
                        "the red does not name the cell it is about: %s" % problems)


class TheWindowArmsReadTheSameDecisionAndTheirPixelsTest(unittest.TestCase):
    """一、三、四、五的另一半：两个真窗口（同一个决定 + 那一帧的像素 + 键起手的那一条）。"""

    @classmethod
    def setUpClass(cls):
        the_model()
        cls.arms = {"both": run_window("both", SCRIPT_BOTH), "still": run_window("still", SCRIPT_STILL)}

    def green(self, name):
        arm = self.arms[name]
        self.assertEqual(arm["proc"].returncode, 0,
                         "the %r window arm has to be green before its readings are read: %s"
                         % (name, arm["text"][-3000:]))
        self.assertTrue(os.path.isfile(arm["shot"]), "the %r arm wrote no picture: %s"
                        % (name, arm["text"][-2000:]))
        return arm

    def read(self, name, op_index):
        arm = self.green(name)
        cells = gizmo_cells(arm["text"])
        self.assertIn(op_index, cells, "the window arm %r printed no [GIZMO] line for op %d (it printed %s): %s"
                      % (name, op_index, sorted(cells), arm["text"][-2500:]))
        return as_numbers(cells[op_index]), arm

    def test_the_cells_on_the_same_run_agree_about_what_is_drawn(self):
        both, _ = self.read("both", OPENED + 4)
        still, _ = self.read("still", OPENED + 2)
        print("[T274-window-both] %s" % (both,))
        print("[T274-window-still] %s" % (still,))
        problems = drawn_problems("the window arm, the 'both' bone", both, expectation((BOTH,)))
        problems += count_problems("the window arm, the 'both' bone", both)
        problems += drawn_problems("the window arm, the 'still' bone", still, expectation((STILL,)))
        problems += count_problems("the window arm, the 'still' bone", still)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_bone_can_translate_and_the_other_two_cannot(self):
        group, _ = self.read("both", OPENED + 10)
        print("[T274-window-group] %s" % (group,))
        want = expectation(GROUP)
        problems = drawn_problems("the three-bone group", group, want)
        problems += count_problems("the three-bone group", group)
        cannot_translate = want["selected"] - want["can_translate"]
        if group.get("can_translate") != 1 or cannot_translate != 2:
            problems.append("the three-bone group reads %r can translate out of %r selected and the bits say one of"
                            " three can (two cannot): the cells are %s"
                            % (group.get("can_translate"), group.get("selected"), group))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_picture_holds_exactly_the_families_the_reading_names(self):
        problems = []
        for name, op_index in (("both", OPENED + 4), ("still", OPENED + 2)):
            cells, arm = self.read(name, op_index)
            viewport = viewport_of(arm["text"])
            pixel = bone_pixel_of(arm["text"])
            picture = png_pixels(arm["shot"])
            near = handles_near(picture, viewport, pixel)
            ring = warm_ring(picture, viewport, pixel)
            print("[T274-pixels] %s: families %r, near/far/count %s, ring pixels %d at the bone's pixel %s"
                  % (name, cells.get("families_drawn"), near, len(ring), pixel))
            print("[T274-pixels] %s: red / green / blue in the viewport: %s"
                  % (name, hues_of(picture, viewport)))
            problems += picture_problems("the %r arm" % name, cells, near, ring)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_gesture_still_starts_and_is_refused_by_name_where_no_family_is_drawn(self):
        arm = self.green("still")
        tags = tags_of(arm["text"])
        for tag in ("still", "still_g", "still_r", "after", "pixel", "opened"):
            self.assertIn(tag, tags, "the 'still' window arm printed no %r reading: %s"
                          % (tag, arm["text"][-2500:]))
        print("[T274-gesture] g -> %s" % (tags["still_g"].get("said"),))
        print("[T274-gesture] r -> %s" % (tags["still_r"].get("said"),))
        problems = refusal_problems("the g gesture on 'still'", tags["still_g"], tags["after"], "still",
                                    tags.get("opened"))
        problems += refusal_problems("the r gesture on 'still'", tags["still_r"], tags["after"], "still",
                                     tags.get("opened"))
        both = tags_of(self.green("both")["text"])
        self.assertIn("both_g", both, "the 'both' window arm printed no g reading: %s"
                      % (self.arms["both"]["text"][-2500:]))
        print("[T274-gesture] g on 'both' -> %s" % (both["both_g"].get("said"),))
        problems += taken_problems("the g gesture on 'both'", both["both_g"])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
