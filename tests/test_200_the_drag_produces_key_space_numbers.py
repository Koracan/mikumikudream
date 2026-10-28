#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一次窗口进程（探针把一次按下、一次移动、一次松开真的交给 mmdm_viewport 控件，
#   并在移动之后与松开之后各读一次那颗骨的世界位置），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""拖动产出的是键空间的数：骨永远朝你看见的方向走。

一、父骨被转过 180°：拖世界 +X 的手柄，骨的世界位置沿 +X 走，而写进键里的那一格是 -X。
二、父骨被转过 90°：同上，键里的数是 +Z（父骨自己的那一根轴），不是世界那一格。
三、同一串像素拖两种手柄（world / local）：骨的世界位移与键里的数逐位相同——换算只做了一次。
四、G / R 那条模态路（grab）与指针拖拽交给写回的是同一份数——两条路比的是同一根骨上的同一份数
    （指针那条路的按下先拾取，拾到哪一根读它自己的读数，模态那条就从那一根起手）。
五、根骨（没有父骨）走同一条换算，父链取模型实例的变换：实例是恒等时键里的数就等于世界位移。
六、绕世界 X 拖旋转手柄：骨绕的确实是世界那根轴（世界位置不动），键里的四元数是父骨世界旋转共轭过的。
七、拖动期间的画面跟的就是换算之后的姿态：移动之后与落笔之后那颗骨的世界位置相同（松手前后画面不跳）。

射程：这条绿说的是"世界空间的那一个增量在交给写回之前被换算成键空间的数，且只换算一次"。它不判手柄
画在哪三根轴上（那是显示声明的射程），不判父骨旋转从哪来（一、二、六里它就是我在同一份会话里写下的
一个键），也不判模型实例真的被转过：这条路上没有任何产品面能摆出非恒等的实例变换，所以第五条的父链
是恒等的那一份，判的是"根骨不被当成特例"。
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from door_support import door  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t200-key-space-drag")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")

FRAME = 0
ROOT_BONE = 0
PIVOT_BONE_NAME = "支点"
WINDOW_BONE = 1
#   棒（2 号）是物理骨骼：视口不画它也点不中它，于是"按在标记上"的那几臂落在它的子骨 3 号（先端）上；
#   先端自己的标记就是产品报出来的那颗枢轴像素。指针那条路也按在这一根上，两条路于是仍是同一根骨。
CHILD_BONE = 3
POINTER_BONE = 3

HALF_TURN = "0,1,0,0"                       # 180 degrees about Y
QUARTER_TURN = "0,0.70710678,0,0.70710678"  # 90 degrees about Y
DRAG_PIXELS = 100.0
EPSILON = 1e-4

INJECTIONS = ("MMDM_GIZMO_HIT_NEAREST", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS", "MMDM_TAKEOVER_BYPASS")


def run_cli(*argv, env_overrides=None):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    env = dict(os.environ)
    for injection in INJECTIONS:
        env.pop(injection, None)
    env.update(env_overrides or {})
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                          cwd=ROOT)


def gizmo_dump(name, ops, env_overrides=None):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--frame", str(FRAME)]
    for op in ops:
        argv += ["--op", op]
    proc = run_cli(*argv, env_overrides=env_overrides)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def with_parent(quat, ops):
    """同一份会话里先给支点写一个键（父骨被转过 quat），再跑 ops。"""
    return ["setkey:%s:%d:0,0,0:%s" % (PIVOT_BONE_NAME, FRAME, quat), "scrub:%d" % FRAME] + ops


def matrix_of(text):
    if not text:
        raise AssertionError("the reading carries no world matrix")
    return [float(value) for value in text.split(",")]


def world_of(text):
    m = matrix_of(text)
    return (m[3], m[7], m[11])


def pixel_of_a_pose(dump, index):
    reading = dump["results"][index]["handle_hit"]["pivot_screen"]
    return float(reading[0]), float(reading[1])


def pivot_pixels(quat, bone=CHILD_BONE):
    proc, dump = gizmo_dump("pivot-%d-%s.json" % (bone, quat.replace(",", "_")),
                            with_parent(quat, ["select:%d" % bone, "hit:translate:640,400"]))
    text = text_of(proc)
    if dump is None or not dump["results"][-1]["ok"]:
        raise AssertionError("the pivot probe was refused:\n%s" % text)
    return pixel_of_a_pose(dump, -1)


#   写键那一下才有的那几格：手势的两头（before/after）、交给写回的那份键与它的形状。
WRITE_ONLY_FIELDS = ("transform", "transform_sha256", "bone_world_before", "bone_world_after",
                     "pose_before_sha256", "pose_after_sha256", "pose_changed", "edit", "edit_transform_given",
                     "edit_transform", "edit_has_translation", "edit_has_rotation", "range_recomputed",
                     "stale_max_frame_after")


def one_gesture(text, dump):
    """一次手势 = 拖 + 回车：松手那一格报它摆到的那一份数，回车那一格报写下去的那一份键。"""
    released = dump["results"][-2]
    written = dump["results"][-1]
    if written.get("kind") != "keypose":
        raise AssertionError("the ops this run was given do not end on the Return: %s" % text)
    merged = dict(released)
    for field in WRITE_ONLY_FIELDS:
        if field in written:
            merged[field] = written[field]
    merged["ok"] = bool(released.get("ok") and written.get("ok"))
    merged["released"] = released
    merged["written"] = written
    return merged


def gesture(name, ops, env_overrides=None):
    """一次手势 = 拖 + 回车：先跑一遍拿到那串像素拾到的骨头，再把 keypose:<骨>:<帧> 接在它后面。"""
    first, first_dump = gizmo_dump(name + ".picked", ops, env_overrides=env_overrides)
    if first_dump is None:
        raise AssertionError("no report was written: %s" % text_of(first))
    bone = (first_dump["results"][-1].get("bone_name") or "") if first_dump["results"] else ""
    if not bone:
        raise AssertionError("the gesture picked no bone at all: %s" % text_of(first))
    proc, dump = gizmo_dump(name, list(ops) + ["keypose:%s:%d" % (bone, FRAME)],
                            env_overrides=env_overrides)
    if dump is None:
        raise AssertionError("no report was written: %s" % text_of(proc))
    return text_of(proc), one_gesture(text_of(proc), dump)


def drag(ops_name, quat, op_text, env_overrides=None, bone=CHILD_BONE, pixels=None):
    px, py = pixels if pixels is not None else pivot_pixels(quat, bone=bone)
    ops = with_parent(quat, ["select:%d" % bone,
                             op_text % (px, py, px + DRAG_PIXELS, py)])
    return gesture(ops_name, ops, env_overrides=env_overrides)


def close(a, b, what):
    scale = max(abs(a), abs(b), 1.0)
    if abs(a - b) > EPSILON * scale:
        raise AssertionError("%s: %r != %r" % (what, a, b))


class TheDragProducesKeySpaceNumbers(unittest.TestCase):
    def test_A_a_parent_turned_half_turns_what_the_key_says_around(self):
        text, result = drag("drag-half-world.json", HALF_TURN,
                            "drag:translate_x:world:axis:0:%r,%r:%r,%r")
        self.assertTrue(result["ok"], text)
        before = world_of(result["bone_world_before"])
        after = world_of(result["bone_world_after"])
        moved = after[0] - before[0]
        self.assertGreater(moved, DRAG_PIXELS * 1e-3,
                           "the bone did not move along the handle: world x %r -> %r | %s" % (before[0], after[0], text))
        close(after[1], before[1], "the world y moved although the handle is world x")
        close(after[2], before[2], "the world z moved although the handle is world x")
        start = result["drag"]["start"]["translate"]
        key = result["transform"]["translate"]
        self.assertLess(key[0] - start[0], 0.0,
                        "the key's x is not the negative of the world step: key %r -> %r, world x +%r | %s"
                        % (start, key, moved, text))
        close(key[0] - start[0], -moved, "the key's x is not the world step taken back into the parent's frame")
        close(key[1] - start[1], 0.0, "the key's y moved although the handle is world x")
        close(key[2] - start[2], 0.0, "the key's z moved although the handle is world x")
        print("[t200] A: parent turned half -> world x +%r, key x %r" % (moved, key[0] - start[0]))

    def test_B_a_parent_turned_a_quarter_puts_the_step_on_the_parents_axis(self):
        text, result = drag("drag-quarter-world.json", QUARTER_TURN,
                            "drag:translate_x:world:axis:0:%r,%r:%r,%r")
        self.assertTrue(result["ok"], text)
        before = world_of(result["bone_world_before"])
        after = world_of(result["bone_world_after"])
        moved = after[0] - before[0]
        self.assertGreater(moved, 0.0, "the bone did not move along the handle | %s" % text)
        start = result["drag"]["start"]["translate"]
        key = result["transform"]["translate"]
        close(key[0] - start[0], 0.0, "the key's x moved although the parent is turned a quarter")
        self.assertGreater(key[2] - start[2], 0.0,
                           "the key's z is not the parent's axis: key %r -> %r, world x +%r | %s"
                           % (start, key, moved, text))
        close(key[2] - start[2], moved, "the key's z is not the world step taken back into the parent's frame")
        print("[t200] B: parent turned a quarter -> world x +%r, key z +%r" % (moved, key[2] - start[2]))

    def test_C_the_two_handles_put_the_same_numbers_on_the_same_pixels(self):
        world_text, world = drag("drag-half-world-again.json", HALF_TURN,
                                 "drag:translate_x:world:axis:0:%r,%r:%r,%r")
        local_text, local = drag("drag-half-local.json", HALF_TURN,
                                 "drag:translate_x:local:axis:0:%r,%r:%r,%r")
        self.assertTrue(world["ok"], world_text)
        self.assertTrue(local["ok"], local_text)
        world_before = world_of(world["bone_world_before"])
        world_after = world_of(world["bone_world_after"])
        local_before = world_of(local["bone_world_before"])
        local_after = world_of(local["bone_world_after"])
        for axis in range(3):
            close(local_after[axis] - local_before[axis], world_after[axis] - world_before[axis],
                  "the local handle moved the bone somewhere else on the same pixels (axis %d)" % axis)
        close(local["transform"]["translate"][0], world["transform"]["translate"][0],
              "the two handles handed two different keys to the write-back (the conversion ran twice on one of them)")
        print("[t200] C: local %r / world %r on the same pixels"
              % (local["transform"]["translate"][0], world["transform"]["translate"][0]))

    def test_D_the_modal_path_hands_the_same_numbers_to_the_write_back(self):
        """两条路比的必须是同一根骨上的同一份数。

        两条路必须落在同一根骨、同一串像素上：指针那条路的按下先拾取，而视口拾取看不见的骨它拾不到，
        所以这一臂按在 POINTER_BONE 自己的像素上，并从指针那一臂自己的读数里读回它真的拾到了哪一根，
        再让模态那一臂从那一根骨、同一串像素起手。判的是"两条路交给写回的是不是同一份数"，与那根骨
        是谁无关。
        """
        pixels = pivot_pixels(HALF_TURN, bone=POINTER_BONE)
        drag_text, pointer = drag("drag-half-pointer.json", HALF_TURN,
                                  "drag:translate_x:world:axis:0:%r,%r:%r,%r",
                                  bone=POINTER_BONE, pixels=pixels)
        self.assertTrue(pointer["ok"], drag_text)
        self.assertTrue(pointer["picked"],
                        "the pointer path picked no bone at all, so the two paths cannot be compared | %s"
                        % drag_text)
        picked = int(pointer["bone"])
        grab_text, modal = drag("grab-half.json", HALF_TURN,
                                "grab:translate:world:axis:0:%r,%r:%r,%r", bone=picked, pixels=pixels)
        self.assertTrue(modal["ok"], grab_text)
        close(modal["transform"]["translate"][0], pointer["transform"]["translate"][0],
              "the G / R modal path and the pointer path answered two different key-space numbers"
              " (the pointer path picked bone #%d '%s' and the modal path was started on that same bone)"
              % (picked, pointer["bone_name"]))
        print("[t200] D: bone #%d '%s' -> grab %r / drag %r"
              % (picked, pointer["bone_name"], modal["transform"]["translate"][0],
                 pointer["transform"]["translate"][0]))

    def test_E_a_root_bone_goes_through_the_same_conversion(self):
        proc, probe = gizmo_dump("pivot-root.json", ["select:%d" % ROOT_BONE, "hit:translate:640,400"])
        text = text_of(proc)
        self.assertIsNotNone(probe, text)
        px, py = pixel_of_a_pose(probe, -1)
        text, result = gesture("drag-root.json",
                                 ["select:%d" % ROOT_BONE,
                                  "drag:translate_x:world:axis:0:%r,%r:%r,%r"
                                  % (px, py, px + DRAG_PIXELS, py)])
        self.assertTrue(result["ok"], text)
        before = world_of(result["bone_world_before"])
        after = world_of(result["bone_world_after"])
        moved = after[0] - before[0]
        start = result["drag"]["start"]["translate"]
        key = result["transform"]["translate"]
        close(key[0] - start[0], moved, "the root bone's key is not the world step (its parent chain is the model)")
        close(key[1] - start[1], 0.0, "the root bone's key moved on y")
        close(key[2] - start[2], 0.0, "the root bone's key moved on z")
        print("[t200] E: root bone world x +%r, key x +%r" % (moved, key[0] - start[0]))

    def test_F_a_world_axis_rotation_lands_conjugated_by_the_parents_world_rotation(self):
        px, py = pivot_pixels(HALF_TURN)
        text, result = gesture("rotate-half.json",
                                with_parent(HALF_TURN, ["select:%d" % CHILD_BONE,
                                                        "drag:rotate_x:world:axis:0:%r,%r:%r,%r"
                                                        % (px, py, px, py + DRAG_PIXELS)]))
        self.assertTrue(result["ok"], text)
        angle = float(result["amount"])
        self.assertNotEqual(angle, 0.0, "the rotation drag turned nothing | %s" % text)
        before = world_of(result["bone_world_before"])
        after = world_of(result["bone_world_after"])
        for axis in range(3):
            close(after[axis], before[axis], "the bone's world position moved: it turned about something else (axis %d)"
                  % axis)
        half = angle / 2.0
        expected = [-math.sin(half), 0.0, 0.0, math.cos(half)]
        got = [float(value) for value in result["transform"]["rotate"]]
        for axis in range(4):
            close(got[axis], expected[axis],
                  "the key's quaternion is not the world axis taken back into the parent's frame")
        print("[t200] F: world x at %r -> key %r (expected %r)" % (angle, got, expected))

    def test_G_the_arm_that_flips_the_axis_does_not_answer_like_the_correct_one(self):
        text, correct = drag("drag-half-control.json", HALF_TURN,
                             "drag:translate_x:world:axis:0:%r,%r:%r,%r")
        self.assertTrue(correct["ok"], text)
        start = correct["drag"]["start"]["translate"]
        self.assertLess(correct["transform"]["translate"][0] - start[0], 0.0, text)
        flipped_text, flipped = drag("drag-half-flipped.json", HALF_TURN,
                                    "drag:translate_x:world:axis:0:%r,%r:%r,%r",
                                    env_overrides={"MMDM_GIZMO_FLIP_AXIS": "x"})
        answered_the_same = flipped["ok"] and (flipped["transform"]["translate"][0] - start[0]) < 0.0
        self.assertFalse(answered_the_same,
                         "the arm whose handle axis was flipped answered the same numbers as the correct arm:"
                         " this criterion cannot tell the two apart | %s" % flipped_text)
        print("[t200] G: flipped arm ok=%r (the correct arm's key x is negative)" % flipped["ok"])


GAUGE = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) gizmo_digest=(?P<digest>\S+) ")
PIXEL_OF = re.compile(r"^\[PIXEL-OF\] window op (?P<index>\d+) ok=(?P<ok>[01]) bone=(?P<bone>-?\d+) .*?"
                      r"world=\((?P<x>[-0-9.eE+]+), (?P<y>[-0-9.eE+]+), (?P<z>[-0-9.eE+]+)\) .*?"
                      r"pixel=\((?P<px>[-0-9.]+),(?P<py>[-0-9.]+)\)")

LAUNCHES = {}


def call(the_operator, **params):
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def the_door(model):
    return [call(name, **params) for name, params in door(model)]


def script_file(name, ops):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "script-%d-%s.py" % (os.getpid(), name))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
    return path


def window_run(name, ops):
    if name in LAUNCHES:
        return LAUNCHES[name]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for injection in INJECTIONS:
        env.pop(injection, None)
    proc = subprocess.run([environment.exe, "python", "--script", script_file(name, ops)], capture_output=True,
                          text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    blob = text_of(proc)
    digests, worlds, pivots = {}, {}, {}
    for line in blob.splitlines():
        gauge = GAUGE.match(line)
        if gauge is not None:
            digests[int(gauge.group("index"))] = gauge.group("digest")
            continue
        reading = PIXEL_OF.match(line)
        if reading is not None:
            index = int(reading.group("index"))
            worlds[index] = (float(reading.group("x")), float(reading.group("y")), float(reading.group("z")))
            pivots[index] = (float(reading.group("px")), float(reading.group("py")))
    LAUNCHES[name] = {"proc": proc, "blob": blob, "digests": digests, "worlds": worlds, "pivots": pivots}
    return LAUNCHES[name]


class ThePictureFollowsTheConvertedPose(unittest.TestCase):
    def test_H_the_world_position_after_the_drag_frame_is_the_one_the_key_lands_on(self):
        run = window_run("pivot", the_door(os.path.relpath(MODEL, ROOT))
                            + [call("select_bone", index=WINDOW_BONE),
                               call("pixel_of", bone=WINDOW_BONE)])
        if run["proc"].returncode != 0:
            raise AssertionError(run["blob"][-6000:])
        begin = run["pivots"].get(3)
        if begin is None:
            raise AssertionError("the pivot probe printed no [PIXEL-OF] line:\n%s" % run["blob"][-6000:])
        px, py = begin
        run = window_run("drag", the_door(os.path.relpath(MODEL, ROOT))
                           + [call("select_bone", index=WINDOW_BONE),
                              call("pixel_of", bone=WINDOW_BONE),
                              call("gizmo_mouse", phase="press", x=px, y=py),
                              call("gizmo_mouse", phase="move", x=px + DRAG_PIXELS, y=py),
                              call("pixel_of", bone=WINDOW_BONE),
                              call("gizmo_mouse", phase="release", x=px + DRAG_PIXELS, y=py),
                              call("pixel_of", bone=WINDOW_BONE)])
        if run["proc"].returncode != 0:
            raise AssertionError(run["blob"][-6000:])
        held = run["worlds"].get(6)
        landed = run["worlds"].get(8)
        self.assertIsNotNone(held, "the drag frame printed no world reading:\n%s" % run["blob"][-6000:])
        self.assertIsNotNone(landed, "the release printed no world reading:\n%s" % run["blob"][-6000:])
        for axis in range(3):
            close(landed[axis], held[axis],
                  "the picture jumped on release (axis %d): the candidate pose was not the pose the key lands on"
                  % axis)
        moved = abs(landed[0] - begin[0])
        self.assertGreater(moved, DRAG_PIXELS * 1e-3,
                           "the drag frame moved the bone nowhere: the two readings are the same for another reason")
        print("[t200] H: held %r, landed %r" % (held, landed))


if __name__ == "__main__":
    unittest.main()
