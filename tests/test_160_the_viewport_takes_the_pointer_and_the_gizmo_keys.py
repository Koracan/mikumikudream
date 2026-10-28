#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（三次：一次只读那颗骨头的像素，一次点手柄拖拽 + 回车落笔 + 空处按下，
#   一次 G / R / 回车 / Esc / 模态里的一次左键），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""视口自己拿指针与按键：点手柄能拖，松手不落笔，回车才写键；G / R 起一条模态拖拽，Esc 一个字节都不写。

判的是真窗口（python）里控件自己那条鼠标 / 键盘路：探针把一次按下 / 移动 / 松开真的交给
mmdm_viewport 控件，把一次按键真的发给它。[GIZMO] 行报的是那一次跑里编辑数据的内容摘要，[STEP] 行报
的是那一次的命令、状态与记账。每一条都是同一次跑内两臂之差，不与任何存盘基线比。

一、点在手柄上按下、拖 20 像素、松开：这三步编辑数据摘要一个字节都不动，edit_attempted=0；紧跟着
   按回车那一臂才写：edit_wrote=1、摘要变了，写的是一整份姿态（平移与旋转两格都是 1）。
二、反证：同一份样机、同一次跑，点在没有手柄也没有骨头的地方：摘要一个字节都不动，edit_attempted=0
   - 这条把"手柄没点中却写了东西"与"点哪儿都写"两种坏读数都点名。
三、G：按 G 起一条平移模态拖拽，指针移动 20 像素，回车确认：摘要变了、edit_wrote=1。
四、R：同一份会话里按 R 起一条旋转模态，回车确认：摘要又变一次。
五、Esc：按 G、移动指针，再按 Esc：摘要停在 Esc 之前那一份（丢弃就是什么都不写）。
六、模态拖拽里的一次左键不再是确认：按 G、移动指针、在视口里左键按一下 —— 摘要不动、edit_attempted=0
   （候选姿态还在会话里：写它的是回车，不是这一下）。

射程：这条绿说的是"窗口里那条指针路与键盘路接上了会话，点手柄 / 回车 / G / R / Esc 都真的走状态机，
写进去的是编辑数据"。它不判拖拽过程里画面逐帧跟随（那是 test_192 的射程），不判空格那类开关，也不判
候选姿态的清空口（test_201 的射程）。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

from door_support import door  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t160-viewport-pointer-and-keys")

MODEL = "assets/fixtures/single-joint-pendulum.pmx"
BONE = 1
EMPTY_PIXEL = (20.0, 20.0)
DRAG_PIXELS = 20.0

INJECTIONS = ("MMDM_GIZMO_HIT_NEAREST", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS", "MMDM_TAKEOVER_BYPASS",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_RHI_BACKEND")

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
                  r"action=(?P<action>\S+) command=(?P<command>\S+)")
GIZMO = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) gizmo_digest=(?P<digest>\S+) .*?"
                   r"edit_attempted=(?P<attempted>[01]) edit_wrote=(?P<wrote>[01]) edit_bypassed=(?P<bypassed>[01]) "
                   r"edit_operator=(?P<operator>\S+) edit_translation=(?P<translation>[01]) "
                   r"edit_rotation=(?P<rotation>[01])")
PIXEL_OF = re.compile(r"^\[PIXEL-OF\] window op (?P<index>\d+) ok=(?P<ok>[01]) bone=(?P<bone>-?\d+) "
                      r".*?pixel=\((?P<px>[-0-9.]+),(?P<py>[-0-9.]+)\)")

LAUNCHES = {}
SCRIPTS = {}


def call(the_operator, **params):
    """脚本里一条算子调用的实参：算子名加参数，参数照声明点名。"""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def opened(model):
    """The door as this module's script lines: an empty project, then the model appended to the pool."""
    return [call(name, **params) for name, params in door(model)]


def pixel(value):
    """像素取到十分之一：这是输入侧的取整，不参与任何判定 —— 探针印的是 9 位有效数字（pixel=(349,474.15036)），
    取整只把按下的点挪不到 0.05 px，而按下的点就是 pivot 自己（手柄线段的起点）。"""
    return float("%.1f" % value)


def script_file(ops):
    """同一串调用落同一份脚本：同一条命令行因此还能共用一个窗口（预算那头也不动）。"""
    key = tuple(ops)
    path = SCRIPTS.get(key)
    if path is None:
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        path = os.path.join(TMP, "script-%d-%02d.py" % (os.getpid(), len(SCRIPTS)))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
        SCRIPTS[key] = path
    return path


def run_probe(name, ops):
    if name in LAUNCHES:
        return LAUNCHES[name]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for injection in INJECTIONS:
        env.pop(injection, None)
    argv = [environment.exe, "python", "--script", script_file(ops)]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    blob = text_of(proc)
    steps, gizmos, pixels = {}, {}, {}
    for line in blob.splitlines():
        step = STEP.match(line)
        if step is not None:
            steps[int(step.group("index"))] = step.groupdict()
            continue
        gizmo = GIZMO.match(line)
        if gizmo is not None:
            gizmos[int(gizmo.group("index"))] = gizmo.groupdict()
            continue
        pixel = PIXEL_OF.match(line)
        if pixel is not None:
            pixels[int(pixel.group("index"))] = pixel.groupdict()
    LAUNCHES[name] = {"proc": proc, "blob": blob, "steps": steps, "gizmos": gizmos, "pixels": pixels}
    return LAUNCHES[name]


def pivot_pixel():
    run = run_probe("pivot", opened(MODEL) + [call("select_bone", index=BONE),
                                              call("pixel_of", bone=BONE)])
    assert run["proc"].returncode == 0, run["blob"][-4000:]
    reading = run["pixels"].get(3)
    if reading is None:
        raise AssertionError("the 4th op (pixel-of) has no [PIXEL-OF] line:\n%s" % run["blob"][-4000:])
    if reading["ok"] != "1":
        raise AssertionError("the pivot pixel of bone %d was refused:\n%s" % (BONE, run["blob"][-4000:]))
    return float(reading["px"]), float(reading["py"])


#   指针那一臂那几步的序号（按下 / 移动 / 松开 / 回车 / 空处按下）：判据读的就是这几个号上的 [GIZMO] 行。
POINTER_PRESS = 4
POINTER_MOVE = 5
POINTER_RELEASE = 6
POINTER_RETURN = 7
POINTER_EMPTY = 8


def pointer_run():
    px, py = pivot_pixel()
    px, py = pixel(px), pixel(py)
    empty = call("gizmo_mouse", phase="press", x=pixel(EMPTY_PIXEL[0]), y=pixel(EMPTY_PIXEL[1]))
    ops = opened(MODEL) + [call("select_bone", index=BONE), call("pixel_of", bone=BONE),
                           call("gizmo_mouse", phase="press", x=px, y=py),
                           call("gizmo_mouse", phase="move", x=pixel(px + DRAG_PIXELS), y=py),
                           call("gizmo_mouse", phase="release", x=pixel(px + DRAG_PIXELS), y=py),
           call("viewport_key", key="return"),
           empty]
    return run_probe("pointer", ops)


#   键盘那一臂那几步的序号：G / 移动 / 回车 / R / 移动 / 回车 / G / 移动 / Esc / G / 移动 / 左键按下。
MODAL_G = 5
MODAL_MOVE = 6
MODAL_RETURN = 7
MODAL_R = 8
MODAL_R_MOVE = 9
MODAL_R_RETURN = 10
MODAL_ESCAPE_G = 11
MODAL_ESCAPE_MOVE = 12
MODAL_ESCAPE = 13
MODAL_CLICK_G = 14
MODAL_CLICK_MOVE = 15
MODAL_CLICK = 16


def key_run():
    px, py = pivot_pixel()
    px, py = pixel(px), pixel(py)
    ops = opened(MODEL) + [call("select_bone", index=BONE), call("pixel_of", bone=BONE),
                           call("gizmo_mouse", phase="press", x=px, y=py),
                           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px + DRAG_PIXELS), y=py),
           call("viewport_key", key="return"),
           call("viewport_key", key="r"),
           call("gizmo_mouse", phase="move", x=pixel(px + 10.0), y=pixel(py + 10.0)),
           call("viewport_key", key="return"),
           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px - DRAG_PIXELS), y=py),
           call("viewport_key", key="escape"),
           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px - DRAG_PIXELS), y=pixel(py - DRAG_PIXELS)),
           call("gizmo_mouse", phase="press", x=px, y=py)]
    return run_probe("keys", ops)


class TheViewportTakesThePointerAndTheKeys(unittest.TestCase):
    def test_A_a_drag_on_a_handle_holds_a_candidate_and_the_return_writes_it(self):
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        before = run["gizmos"][3]["digest"]
        grabbed = run["gizmos"][POINTER_PRESS]
        self.assertEqual(grabbed["attempted"], "0", "pressing a handle must not write anything yet")
        self.assertEqual(grabbed["digest"], before, "the press alone changed the edit data")
        moved = run["gizmos"][POINTER_MOVE]
        self.assertEqual(moved["attempted"], "0", "a dragged frame reached the write-back")
        released = run["gizmos"][POINTER_RELEASE]
        self.assertEqual(released["attempted"], "0",
                         "the release of a handle drag reached the write-back: a release only ends the drag, the"
                         " candidate pose stays in the session")
        self.assertEqual(released["digest"], before,
                         "the release of a handle drag changed the edit data: %s -> %s"
                         % (before[:12], released["digest"][:12]))
        written = run["gizmos"][POINTER_RETURN]
        self.assertEqual(written["attempted"], "1", "the Return after the drag never reached the write-back")
        self.assertEqual(written["wrote"], "1", "the Return after the drag wrote no key")
        self.assertEqual(written["translation"], "1", "Return wrote something without a translation")
        self.assertEqual(written["rotation"], "1", "Return wrote something without a rotation")
        self.assertNotEqual(written["digest"], before,
                            "the edit data digest did not move: the candidate pose was never written")
        print("[t160] A: press/move/release left the digest at %s; Return wrote %s (edit %s)"
              % (before[:12], written["digest"][:12], written["operator"]))

    def test_B_a_press_away_from_the_handles_writes_nothing(self):
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        written = run["gizmos"][POINTER_RETURN]
        empty = run["gizmos"][POINTER_EMPTY]
        self.assertEqual(empty["attempted"], "0", "a press on empty pixels reached the write-back")
        self.assertEqual(empty["wrote"], "0", "a press on empty pixels wrote a key")
        self.assertEqual(empty["digest"], written["digest"],
                         "the edit data moved when nothing was grabbed - the digest does not tell the two apart")
        print("[t160] B: press on empty pixels left the digest at %s" % empty["digest"][:12])

    def test_C_g_and_r_start_a_modal_drag_that_writes_on_the_return(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        start = run["gizmos"][MODAL_G]["digest"]
        pressed = run["gizmos"][MODAL_G]
        self.assertEqual(pressed["attempted"], "0", "pressing G is not a write: it only starts the drag")
        self.assertEqual(run["gizmos"][MODAL_MOVE]["attempted"], "0", "a modal drag frame reached the write-back")
        translated = run["gizmos"][MODAL_RETURN]
        self.assertEqual(translated["attempted"], "1", "Return after the G drag never reached the write-back")
        self.assertEqual(translated["wrote"], "1", "Return after the G drag wrote no key")
        self.assertNotEqual(translated["digest"], start, "G + move + Return wrote nothing")
        rotated = run["gizmos"][MODAL_R_RETURN]
        self.assertEqual(rotated["attempted"], "1", "Return after the R drag never reached the write-back")
        self.assertEqual(rotated["wrote"], "1", "Return after the R drag wrote no key")
        self.assertNotEqual(rotated["digest"], translated["digest"], "R + move + Return wrote nothing")
        print("[t160] C: G %s -> %s, R -> %s" % (start[:12], translated["digest"][:12], rotated["digest"][:12]))

    def test_D_escape_drops_the_candidate_and_writes_nothing(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        confirmed = run["gizmos"][MODAL_R_RETURN]["digest"]
        dropped = run["gizmos"][MODAL_ESCAPE]
        self.assertEqual(dropped["attempted"], "0", "Esc reached the write-back - a drop writes nothing")
        self.assertEqual(dropped["digest"], confirmed,
                         "Esc moved the edit data: dropping the candidate wrote something")
        print("[t160] D: Esc left the digest at %s" % dropped["digest"][:12])

    def test_E_a_left_click_inside_a_modal_drag_no_longer_confirms(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        confirmed = run["gizmos"][MODAL_R_RETURN]["digest"]
        self.assertEqual(run["gizmos"][MODAL_CLICK_G]["attempted"], "0", "pressing G wrote something")
        self.assertEqual(run["gizmos"][MODAL_CLICK_MOVE]["attempted"], "0", "a modal drag frame wrote something")
        clicked = run["gizmos"][MODAL_CLICK]
        self.assertEqual(clicked["attempted"], "0",
                         "a left click inside a modal drag reached the write-back: the left button is no longer"
                         " the modal drag's confirmation")
        self.assertEqual(clicked["digest"], confirmed,
                         "a left click inside a modal drag changed the edit data (%s -> %s)"
                         % (confirmed[:12], clicked["digest"][:12]))
        print("[t160] E: the left click inside the modal drag left the digest at %s" % clicked["digest"][:12])


if __name__ == "__main__":
    unittest.main()
