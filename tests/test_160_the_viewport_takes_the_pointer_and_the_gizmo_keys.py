#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（三次：一次只读那颗骨头的像素，一次点手柄拖拽 + 空处按下，一次
#   G / R / Esc 三条键），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""视口自己拿指针与按键：点手柄能拖，G / R 能起一条模态拖拽，Esc 一个字节都不写。

判的是真窗口（window_probe）里控件自己那条鼠标 / 键盘路：探针把一次按下 / 移动 / 松开真的交给
mmdm_viewport 控件，把一次按键真的发给它。[GIZMO] 行报的是那一次跑里编辑数据的内容摘要，[STEP] 行报
的是那一次的命令、状态与记账。每一条都是同一次跑内两臂之差，不与任何存盘基线比。

一、点在手柄上按下、拖 20 像素、松开：松开那一臂的编辑数据摘要与按下之前不同，且 edit_wrote=1、
   edit_translation=1（写进去的是这颗骨头在这个帧上的一个平移键）。
二、反证：同一份样机、同一次跑，点在没有手柄也没有骨头的地方：摘要一个字节都不动，edit_attempted=0
   - 这条把"手柄没点中却写了东西"与"点哪儿都写"两种坏读数都点名。
三、G：按 G 起一条平移模态拖拽（起点是按下那一刻指针所在的像素），指针移动 20 像素，回车确认：
   摘要变了、edit_translation=1。
四、R：同一份会话里按 R 起一条旋转模态，回车确认：摘要变了、edit_rotation=1。
五、Esc：按 G、移动指针，再按 Esc：摘要停在 Esc 之前那一份（取消就是什么都不写）。

射程：这条绿说的是"窗口里那条指针路与键盘路接上了会话，点手柄 / G / R / Esc 都真的走状态机，写进去
的是编辑数据"。它不判拖拽过程里画面逐帧跟随（编辑只在松开 / 确认时落笔，所以拖动过程本来就不该有
新键），不判空格与局部坐标那类开关，也不判手柄画在哪（那是 test_156 的射程）。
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


def pixel(value):
    """像素取到十分之一：这一族量的是"按在哪一个像素"，而那一格一直是一位小数（它落在一个几何判定的边界上）。"""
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
    argv = [environment.exe, "window_probe", "--script", script_file(ops)]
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
    run = run_probe("pivot", [call("open_model", path=MODEL), call("select_bone", index=BONE),
                              call("pixel_of", bone=BONE)])
    assert run["proc"].returncode == 0, run["blob"][-4000:]
    reading = run["pixels"].get(2)
    if reading is None:
        raise AssertionError("the 2nd op (pixel-of) has no [PIXEL-OF] line:\n%s" % run["blob"][-4000:])
    if reading["ok"] != "1":
        raise AssertionError("the pivot pixel of bone %d was refused:\n%s" % (BONE, run["blob"][-4000:]))
    return float(reading["px"]), float(reading["py"])


def pointer_run():
    px, py = pivot_pixel()
    px, py = pixel(px), pixel(py)
    empty = call("gizmo_mouse", phase="press", x=pixel(EMPTY_PIXEL[0]), y=pixel(EMPTY_PIXEL[1]))
    ops = [call("open_model", path=MODEL), call("select_bone", index=BONE), call("pixel_of", bone=BONE),
           call("gizmo_mouse", phase="press", x=px, y=py),
           call("gizmo_mouse", phase="move", x=pixel(px + DRAG_PIXELS), y=py),
           call("gizmo_mouse", phase="release", x=pixel(px + DRAG_PIXELS), y=py),
           empty]
    return run_probe("pointer", ops)


def key_run():
    px, py = pivot_pixel()
    px, py = pixel(px), pixel(py)
    ops = [call("open_model", path=MODEL), call("select_bone", index=BONE), call("pixel_of", bone=BONE),
           call("gizmo_mouse", phase="press", x=px, y=py),
           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px + DRAG_PIXELS), y=py),
           call("viewport_key", key="return"),
           call("viewport_key", key="r"),
           call("gizmo_mouse", phase="move", x=pixel(px + 10.0), y=pixel(py + 10.0)),
           call("viewport_key", key="return"),
           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px - DRAG_PIXELS), y=py),
           call("viewport_key", key="escape")]
    return run_probe("keys", ops)


class TheViewportTakesThePointerAndTheKeys(unittest.TestCase):
    def test_A_a_drag_on_a_handle_writes_one_translation_key(self):
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        before = run["gizmos"][2]["digest"]
        grabbed = run["gizmos"][3]
        self.assertEqual(grabbed["attempted"], "0", "pressing a handle must not write anything yet")
        self.assertEqual(grabbed["digest"], before, "the press alone changed the edit data")
        released = run["gizmos"][5]
        self.assertEqual(released["attempted"], "1", "the release of a handle drag never reached the write-back")
        self.assertEqual(released["wrote"], "1", "the release of a handle drag wrote no key")
        self.assertEqual(released["translation"], "1", "the handle drag wrote something that is not a translation")
        self.assertNotEqual(released["digest"], before,
                            "the edit data digest did not move: the drag was delivered but nothing was written")
        print("[t160] A: handle drag %s -> %s (edit %s)" % (before[:12], released["digest"][:12],
                                                             released["operator"]))

    def test_B_a_press_away_from_the_handles_writes_nothing(self):
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        dragged = run["gizmos"][5]
        empty = run["gizmos"][6]
        self.assertEqual(empty["attempted"], "0", "a press on empty pixels reached the write-back")
        self.assertEqual(empty["wrote"], "0", "a press on empty pixels wrote a key")
        self.assertEqual(empty["digest"], dragged["digest"],
                         "the edit data moved when nothing was grabbed - the digest does not tell the two apart")
        print("[t160] B: press on empty pixels left the digest at %s" % empty["digest"][:12])

    def test_C_g_and_r_start_a_modal_drag_that_writes_on_confirm(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        start = run["gizmos"][3]["digest"]
        pressed = run["gizmos"][4]
        self.assertEqual(pressed["attempted"], "0", "pressing G is not a write: it only starts the drag")
        translated = run["gizmos"][6]
        self.assertEqual(translated["attempted"], "1", "confirming the G drag never reached the write-back")
        self.assertEqual(translated["translation"], "1", "G wrote something that is not a translation")
        self.assertNotEqual(translated["digest"], start, "G + move + Return wrote nothing")
        rotated = run["gizmos"][9]
        self.assertEqual(rotated["attempted"], "1", "confirming the R drag never reached the write-back")
        self.assertEqual(rotated["rotation"], "1", "R wrote something that is not a rotation")
        self.assertNotEqual(rotated["digest"], translated["digest"], "R + move + Return wrote nothing")
        print("[t160] C: G %s -> %s, R -> %s" % (start[:12], translated["digest"][:12], rotated["digest"][:12]))

    def test_D_escape_cancels_the_modal_drag(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        confirmed = run["gizmos"][9]["digest"]
        cancelled = run["gizmos"][12]
        self.assertEqual(cancelled["attempted"], "0", "Esc reached the write-back - a cancel writes nothing")
        self.assertEqual(cancelled["digest"], confirmed,
                         "Esc moved the edit data: cancelling the modal drag wrote something")
        self.assertEqual(run["steps"][12]["command"], "pointer_cancel",
                         "the last key did not run the cancel path of the pointer state machine")
        print("[t160] D: Esc left the digest at %s" % cancelled["digest"][:12])


if __name__ == "__main__":
    unittest.main()
