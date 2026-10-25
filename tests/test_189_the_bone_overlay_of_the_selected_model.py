#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（两次：叠加层开着的一次、关着的一次），所以它在 tests/window_ledger.py
#   的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""骨骼叠加层：关节十字、父子连线、IK 目标与选中骨高亮，只画选中的那一个模型；开关跟着显示声明走，
离屏渲染帧也含它；它有自己的一格上传账读数；两百根骨在预算内，超预算时点名而不是静默丢弃。

射程：真窗口那一份读整窗图里视口那一片的像素（四族颜色各一簇、位置落在产品自报的 [PIXEL-OF] 上），
加上窗口自己的上传账那三格；离屏那一份读一条命令写出的 PNG 与它自己那句话（bones / line vertices /
budget）。每一条都是同一次跑内两臂之差，不与存盘基线比；不判墙钟、不看这台机器当时多忙、不读源码。

四族颜色（关节青、连线绿、IK 目标橙、选中品红）读的是显示声明里那四格；这里按"哪一族占优"读，不钉
逐字节的 RGB——与既有那几条读坐标轴红绿蓝的判据同一个形状。样机是白材质的那几份，于是带彩的像素只
可能来自叠加层。
"""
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

from control_port_support import window_environment  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402
from test_152_one_command_one_png import fixture, gui_environment, png_pixels, run_cli  # noqa: E402
from test_62_viewport_timeline_binding import ledger_cells_of, steps, viewports  # noqa: E402
from test_70_atomic_bake_products import one_call, script_path, script_source  # noqa: E402

import fixture_bytes  # noqa: E402
import ground_truth  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t189-bone-overlay")

# 一份 16 根骨、一根 IK 骨（目标 = 3 号骨）的样机，材质是白的：带彩的像素只可能来自叠加层。
MODEL = "content-rich"
# 选中的那一根、那根 IK 骨的目标、以及一根普通的骨：三处各自落在自己的像素上。
SELECTED_BONE = 2
IK_TARGET_BONE = 3
PLAIN_BONE = 1
# 两百根骨那一份：真资产（缺则红，不跳过）。
TWO_HUNDRED_BONES_MODEL = "miku"
TWO_HUNDRED_BONES_MIN = 200
# 一份自造的、远超预算的骨架：预算之外的那一件输入由判据自己造（它就是那一份资产）。
OVER_BUDGET_BONES = 900
# 一份自造的、三条过滤规则各滤掉一根的骨架：骨名就是判据自己写进资产的那几个。
THREE_RULES = (("plain0", 0x0002 | 0x0004 | 0x0008 | 0x0010),
               ("invisible1", 0x0002 | 0x0004 | 0x0010),
               ("nohandle2", 0x0002 | 0x0004 | 0x0008),
               ("physics3", 0x0002 | 0x0004 | 0x0008 | 0x0010),
               ("plain4", 0x0002 | 0x0004 | 0x0008 | 0x0010),
               ("plain5", 0x0002 | 0x0004 | 0x0008 | 0x0010))
# 刚体模式：1 = 物理演算、2 = 物理演算 + 骨位置合わせ。两种都由物理驱动宿主骨。
PHYSICS_BODIES = ({"name": "driven", "bone": 3, "mode": 2},)

BACKGROUND = (63, 63, 63)
# 每一族在视口里是几十个像素；一个偶然的像素不是十字/一条连线。
MIN_FAMILY_PIXELS = 12
# 叠加层落在它自己那根骨的像素上：十字就画在那个点上，容差是"附近"这一句的界线（今天量到 0.4~0.7）。
PLACED_TOLERANCE = 8.0

# 产品自己那句话里的那五个数：一句说画了几根 / 滤掉了几根 / 多少顶点 / 按哪个上限量（画了与整层拒绝都读它）。
REPORT_NAMES = re.compile(r"bone overlay[^\n]*?bones (\d+), drawn (\d+), filtered (\d+), line vertices (\d+), "
                          r"budget (\d+)")
# 被滤掉的那几根怎么被点名：一句"left out N of M bone(s) (...): 名字, 名字, ...(+K more)"。
LEFT_OUT = re.compile(r"the bone overlay left out (\d+) of (\d+) bone\(s\)[^:]*: (.*)$", re.MULTILINE)


def shot_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def picture_path(name):
    return os.path.join(TMP, name)


def open_the_sample(tail):
    """打开样机、站到第 0 帧，后面接这一臂自己的那几条调用。"""
    calls = [one_call("open_model", path=fixture(MODEL)),
             one_call("open_motion", path=fixture(MODEL, ".vmd")),
             one_call("set_frame", frame=0)]
    return tuple(calls) + tuple(tail)


def run_the_window(name, calls):
    """一次真窗口的那一跑：一条脚本跑完写一张整窗 PNG，返回 (那一跑, 图路径)。"""
    environment = gui_environment()
    env = window_environment()
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for variable in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                     "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX"):
        env.pop(variable, None)
    env["QT_QPA_PLATFORM"] = "windows"
    target = shot_path(name + ".png")
    if os.path.isfile(target):
        os.remove(target)
    argv = [environment.exe, "python", "--script", script_path(script_source(calls)), "--shot", target]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    return proc, target


def viewport_of(text):
    """探针 [VIEWPORT] 那一行：视口在整窗图里的那一块 (宽, 高, 左, 上)。"""
    for line in reversed((text or "").splitlines()):
        if not line.startswith("[VIEWPORT]"):
            continue
        size = re.search(r"viewport=(\d+)x(\d+)", line)
        at = re.search(r"viewport_at=(-?\d+),(-?\d+)", line)
        if size is None or at is None:
            continue
        return (int(size.group(1)), int(size.group(2)), int(at.group(1)), int(at.group(2)))
    raise AssertionError("the window run reported no viewport rectangle (viewport=WxH viewport_at=x,y on"
                         " its [VIEWPORT] line), so the picture cannot be read where the viewport is:\n%s"
                         % (text or ""))


def bone_pixels_of(text):
    """探针 [PIXEL-OF] 那些行：{骨号: (x, y)}，视口自己那套坐标。"""
    out = {}
    for line in (text or "").splitlines():
        if not line.startswith("[PIXEL-OF]") or " ok=1 " not in line:
            continue
        bone = re.search(r" bone=(\d+) ", line)
        pixel = re.search(r"pixel=\(([-0-9.eE+]+),([-0-9.eE+]+)\)", line)
        if bone is not None and pixel is not None:
            out[int(bone.group(1))] = (float(pixel.group(1)), float(pixel.group(2)))
    return out


def pixels_in(picture, viewport):
    """视口那一片的像素，坐标是视口自己的 (x, y)。"""
    width, height, channels, data = picture
    span_w, span_h, left, top = viewport
    for y in range(top, top + span_h):
        if y < 0 or y >= height:
            continue
        row = y * width * channels
        for x in range(left, left + span_w):
            if x < 0 or x >= width:
                continue
            at = row + x * channels
            yield x - left, y - top, (data[at], data[at + 1], data[at + 2])


def family_of(colour):
    """这一像素属于叠加层的哪一族（都不属于 = None）。"""
    red, green, blue = colour[0], colour[1], colour[2]
    if red < 80 and green > 180 and blue > 180:
        return "joint"
    if green > 150 and red < 120 and blue < 120:
        return "link"
    if red > 150 and 80 < green < 180 and blue < 80:
        return "ik"
    if red > 150 and green < 80 and blue > 120:
        return "selected"
    return None


def overlay_pixels(picture, viewport):
    """视口那一片里叠加层各族的像素位置。"""
    found = {"joint": [], "link": [], "ik": [], "selected": []}
    for x, y, colour in pixels_in(picture, viewport):
        if colour == BACKGROUND:
            continue
        family = family_of(colour)
        if family is not None:
            found[family].append((x, y))
    return found


def drawn_problems(label, found, floors=None):
    """这一臂里四族都在：关节、连线、IK 目标、选中的那一根各是一簇像素。"""
    floors = floors or {"joint": MIN_FAMILY_PIXELS, "link": MIN_FAMILY_PIXELS, "ik": MIN_FAMILY_PIXELS,
                        "selected": MIN_FAMILY_PIXELS}
    problems = []
    for family in sorted(floors):
        if len(found[family]) < floors[family]:
            problems.append("%s: the %s family holds %d pixel(s) in the viewport and a segment of it is at"
                            " least %d (the four families are the ones the overlay is made of)"
                            % (label, family, len(found[family]), floors[family]))
    return problems


def taken_out_problems(label, found):
    """这一臂里叠加层归零：关掉之后那四族一个像素都不剩。"""
    problems = []
    for family in sorted(found):
        if found[family]:
            problems.append("%s: the %s family still holds %d pixel(s) with the overlay switched off"
                            " (turning it off has to take every one of them out)"
                            % (label, family, len(found[family])))
    return problems


def nearest_problems(label, found, family, bone, pixel, tolerance=PLACED_TOLERANCE):
    """那一族画在自己那根骨的像素上（最近的那一个像素在容差之内）。"""
    if not found[family]:
        return ["%s: the %s family has no pixel at all, so where it was drawn cannot be read" % (label, family)]
    nearest = min(((x - pixel[0]) ** 2 + (y - pixel[1]) ** 2) ** 0.5 for x, y in found[family])
    if nearest > tolerance:
        return ["%s: the nearest %s pixel is %.1f pixels away from bone %d's own pixel (%.1f, %.1f) and that"
                " layer is drawn on it (allowed: within %.0f pixels)"
                % (label, family, nearest, bone, pixel[0], pixel[1], tolerance)]
    return []


def report_of(text):
    """产品自己那句话里的五个数 -> (bones, drawn, filtered, line vertices, budget)，没有那一句时是 None。"""
    match = REPORT_NAMES.search(text or "")
    if match is None:
        return None
    return tuple(int(value) for value in match.groups())


def left_out_of(text):
    """产品点名"被滤掉的那几根"那一句 -> (点名了几根, 骨架骨数, 名字列表, 没点名的还剩几根)。"""
    match = LEFT_OUT.search(text or "")
    if match is None:
        return None
    spoken = [piece.strip() for piece in match.group(3).split(",") if piece.strip()]
    more = 0
    if spoken and spoken[-1].startswith("...(+"):
        more = int(spoken[-1].split("+", 1)[1].split(" ", 1)[0])
        spoken = spoken[:-1]
    return (int(match.group(1)), int(match.group(2)), spoken, more)


def split_of(pmx):
    """这份资产自己的分法：(画得出来的骨名, 被三条滤掉的骨名)，按骨架顺序。

    三条规则来自词汇表：可见、可操作、不是物理骨骼（与刚体关联且被动态刚体驱动的宿主骨）。
    """
    physics = {body["bone"] for body in pmx["rigid_bodies"] if body["mode"] in (1, 2)}
    drawn, left_out = [], []
    for bone in pmx["bones"]:
        flags = bone["flags"]
        if not (flags & fixture_bytes.PMX_BONE_FLAG_VISIBLE) or not (flags & fixture_bytes.PMX_BONE_FLAG_OPERABLE) \
                or bone["index"] in physics:
            left_out.append(bone["name"])
        else:
            drawn.append(bone["name"])
    return drawn, left_out


def the_bones_of(path):
    with open(path, "rb") as handle:
        return fixture_bytes.pmx(handle.read())


def the_picture(name):
    return png_pixels(picture_path(name + ".png"))


def run_the_command(model, motion, name, *argv):
    target = picture_path(name)
    if os.path.isfile(target):
        os.remove(target)
    proc = run_cli("render_frame", "--model", model, "--motion", motion, "--frame", "0",
                   "--output", target, *argv)
    return proc, target


def a_model_with(bone_count, path):
    """一条 bone_count 根骨、一根刚体也没有的链子（每根都可见、可操作、能平移）。"""
    return a_model_out_of([("bone%d" % index, 0x0002 | 0x0004 | 0x0008 | 0x0010) for index in range(bone_count)], [],
                          path)


def a_model_out_of(bones, bodies, path):
    """一份自造的 PMX：一个三角形、一份白材质、bones 这一串 (名字, flags) 的链子，外加 bodies 这几个刚体。"""
    import struct

    def text(value):
        raw = value.encode("utf-8")
        return struct.pack("<i", len(raw)) + raw

    out = bytearray(b"PMX ")
    out += struct.pack("<f", 2.0) + bytes([8, 1, 0]) + bytes([4, 1, 1, 2, 1, 1])
    for value in ("many-bones", "", "", ""):
        out += text(value)
    out += struct.pack("<i", 1)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<3f", 0.0, 0.0, 1.0) + struct.pack("<2f", 0.0, 0.0)
    out += struct.pack("<B", 0) + struct.pack("<h", 0) + struct.pack("<f", 1.0)
    out += struct.pack("<i", 3) + struct.pack("<3i", 0, 0, 0) + struct.pack("<i", 0)
    out += struct.pack("<i", 1) + text("material") + text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<f", 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<B", 0) + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + struct.pack("<f", 0.0)
    out += struct.pack("<b", -1) + struct.pack("<b", -1) + struct.pack("<B", 0) + struct.pack("<B", 0)
    out += struct.pack("<b", -1) + text("") + struct.pack("<i", 3)
    out += struct.pack("<i", len(bones))
    for index, (name, flags) in enumerate(bones):
        out += text(name) + text("")
        out += struct.pack("<3f", 0.0, 0.05 * index, 0.0)
        out += struct.pack("<H", 0xFFFF if index == 0 else index - 1)
        out += struct.pack("<i", 0) + struct.pack("<H", flags)
        out += struct.pack("<3f", 0.0, 1.0, 0.0)
    out += struct.pack("<i", 0)  # morphs
    out += struct.pack("<i", 0)  # display frames
    out += struct.pack("<i", len(bodies))
    for body in bodies:
        out += text(body["name"]) + text("")
        out += struct.pack("<h", body["bone"])
        out += struct.pack("<B", 0) + struct.pack("<H", 0) + struct.pack("<B", 0)
        out += struct.pack("<3f", 0.5, 0.5, 0.5)
        out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
        out += struct.pack("<f", 1.0) + struct.pack("<f", 0.5) + struct.pack("<f", 0.5)
        out += struct.pack("<f", 0.0) + struct.pack("<f", 0.5)
        out += struct.pack("<B", body["mode"])
    out += struct.pack("<i", 0)  # joints
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


class TheWindowShowsTheOverlayOfTheSelectedModelTest(unittest.TestCase):
    """一、二：同一串调用的两臂，只有 bones 那个开关一开一关。"""

    ARMS = ("bone-overlay-on", "bone-overlay-off")

    @classmethod
    def setUpClass(cls):
        tail_on = [one_call("select_bone", index=SELECTED_BONE),
                   one_call("render_display", grid="off", axes="off", gizmo="off", bones="on"),
                   one_call("pixel_of", bone=SELECTED_BONE),
                   one_call("pixel_of", bone=IK_TARGET_BONE),
                   one_call("pixel_of", bone=PLAIN_BONE),
                   one_call("viewport_ledger")]
        tail_off = [one_call("select_bone", index=SELECTED_BONE),
                    one_call("render_display", grid="off", axes="off", gizmo="off", bones="off"),
                    one_call("pixel_of", bone=SELECTED_BONE),
                    one_call("pixel_of", bone=IK_TARGET_BONE),
                    one_call("pixel_of", bone=PLAIN_BONE),
                    one_call("viewport_ledger")]
        cls.arms = {}
        for name, tail in (("bone-overlay-on", tail_on), ("bone-overlay-off", tail_off)):
            calls = open_the_sample(tail)
            proc, target = run_the_window(name, calls)
            arm = {"proc": proc, "target": target, "found": None, "pixels": {}, "cells": None,
                   "viewport": None}
            if proc.returncode == 0 and os.path.isfile(target):
                viewport = viewport_of(text_of(proc))
                arm["viewport"] = viewport
                arm["found"] = overlay_pixels(the_picture(name), viewport)
                arm["pixels"] = bone_pixels_of(text_of(proc))
                ledger = steps(proc).get(len(calls) - 1)
                arm["cells"] = ledger_cells_of((ledger or {}).get("message"))
            cls.arms[name] = arm

    def arm(self, name):
        arm = self.arms[name]
        self.assertEqual(arm["proc"].returncode, 0,
                         "the %s arm of the window run has to be green before its picture is read:\n%s"
                         % (name, text_of(arm["proc"])))
        self.assertIsNotNone(arm["found"], "the %s arm wrote no readable picture:\n%s"
                             % (name, text_of(arm["proc"])))
        return arm

    def test_the_joints_the_links_the_ik_target_and_the_selected_bone_are_drawn(self):
        arm = self.arm("bone-overlay-on")
        print("[T189-drawn] pixels per family: %s"
              % {family: len(arm["found"][family]) for family in sorted(arm["found"])})
        problems = drawn_problems("the overlay switched on", arm["found"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_switch_takes_the_whole_layer_out(self):
        on = self.arm("bone-overlay-on")["found"]
        off = self.arm("bone-overlay-off")["found"]
        print("[T189-off] pixels per family with the overlay off: %s"
              % {family: len(off[family]) for family in sorted(off)})
        problems = taken_out_problems("the overlay switched off", off)
        problems += drawn_problems("the overlay switched on", on)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_family_is_drawn_on_its_own_bones_pixel(self):
        arm = self.arm("bone-overlay-on")
        pixels = arm["pixels"]
        for bone in (SELECTED_BONE, IK_TARGET_BONE, PLAIN_BONE):
            self.assertIn(bone, pixels, "the probe printed no [PIXEL-OF] line for bone %d:\n%s"
                          % (bone, text_of(arm["proc"])))
        print("[T189-placed] bone pixels: %s" % {bone: pixels[bone] for bone in sorted(pixels)})
        problems = nearest_problems("the selected bone", arm["found"], "selected", SELECTED_BONE,
                                    pixels[SELECTED_BONE])
        problems += nearest_problems("the IK target", arm["found"], "ik", IK_TARGET_BONE,
                                     pixels[IK_TARGET_BONE])
        problems += nearest_problems("a plain joint", arm["found"], "joint", PLAIN_BONE, pixels[PLAIN_BONE])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_overlay_has_its_own_cell_in_the_upload_ledger(self):
        on = self.arm("bone-overlay-on")
        off = self.arm("bone-overlay-off")
        for name, arm in (("bone-overlay-on", on), ("bone-overlay-off", off)):
            self.assertIsNotNone(arm["cells"],
                                 "the %s arm's upload ledger carries none of the cells that say what this"
                                 " beat rebuilt:\n%s" % (name, text_of(arm["proc"])[-1500:]))
        print("[T189-ledger] on: rebuilds=%s vertices=%s budget=%s; off: rebuilds=%s vertices=%s budget=%s"
              % (on["cells"]["bone_overlay_rebuilds"], on["cells"]["bone_overlay_vertices"],
                 on["cells"]["bone_overlay_budget"], off["cells"]["bone_overlay_rebuilds"],
                 off["cells"]["bone_overlay_vertices"], off["cells"]["bone_overlay_budget"]))
        problems = []
        rebuilds = int(on["cells"]["bone_overlay_rebuilds"])
        vertices = int(on["cells"]["bone_overlay_vertices"])
        budget = int(on["cells"]["bone_overlay_budget"])
        #   这一层自己的两格账：画了几根、滤掉了几根，两者之和是这副骨架的骨数（这份样机一根刚体也没有，
        #   每根骨都可见可操作，所以被滤掉的必须是 0）。
        drawn = int(on["cells"]["bone_overlay_drawn_bones"])
        filtered = int(on["cells"]["bone_overlay_filtered_bones"])
        sample_bones = len(fixture_bytes.pmx(open(fixture(MODEL), "rb").read())["bones"])
        if drawn + filtered != sample_bones:
            problems.append("the ledger says %d bone(s) drawn and %d filtered, and the sample's skeleton"
                            " carries %d: the two cells have to add up to the skeleton"
                            % (drawn, filtered, sample_bones))
        if drawn != sample_bones or filtered != 0:
            problems.append("the ledger says %d drawn / %d filtered for a sample whose bones are all visible,"
                            " operable and driven by no rigid body (%d bones): every one of them belongs in"
                            " this layer" % (drawn, filtered, sample_bones))
        if rebuilds < 1:
            problems.append("the overlay was on and the pose really moved, yet its own cell says it was"
                            " rebuilt %d time(s) this beat: a layer nobody can see being rebuilt cannot be"
                            " told apart from one that was left out" % rebuilds)
        if vertices < 1:
            problems.append("the overlay's vertex cell reads %d while the switch is on and the layer is in"
                            " the picture" % vertices)
        elif budget < 1 or vertices > budget:
            problems.append("the overlay carries %d line vertices against a budget of %d: the cell says it"
                            " was measured against a budget it does not fit" % (vertices, budget))
        for cell in ("bone_overlay_rebuilds", "bone_overlay_vertices", "bone_overlay_drawn_bones",
                     "bone_overlay_filtered_bones"):
            if int(off["cells"][cell]) != 0:
                problems.append("with the overlay switched off the %s cell reads %s: nothing of that layer"
                                " was built, so that cell has to drop to 0"
                                % (cell, off["cells"][cell]))
        self.assertEqual(problems, [], "\n".join(problems))


class TheOffscreenFrameFollowsTheSwitchTest(unittest.TestCase):
    """三：一条命令写出的那一帧同样跟着开关走（同一次跑内两臂之差）。"""

    @classmethod
    def setUpClass(cls):
        cls.pictures = {}
        cls.procs = {}
        for name, argv in (("offscreen-on", ("--grid", "off", "--axes", "off", "--bones", "on")),
                           ("offscreen-off", ("--grid", "off", "--axes", "off"))):
            proc, target = run_the_command(fixture(MODEL), fixture(MODEL, ".vmd"), name + ".png", *argv)
            cls.procs[name] = proc
            if proc.returncode == 0 and os.path.isfile(target):
                picture = png_pixels(picture_path(name + ".png"))
                cls.pictures[name] = overlay_pixels(picture, (picture[0], picture[1], 0, 0))

    def test_the_one_command_draws_the_overlay_and_the_switch_takes_it_out(self):
        for name in ("offscreen-on", "offscreen-off"):
            self.assertEqual(self.procs[name].returncode, 0,
                             "the %s arm of the one command has to be green before its picture is read:\n%s%s"
                             % (name, self.procs[name].stdout or "", self.procs[name].stderr or ""))
        self.assertIn("offscreen-on", self.pictures, "the arm with --bones on wrote no readable picture")
        self.assertIn("offscreen-off", self.pictures, "the arm without it wrote no readable picture")
        print("[T189-offscreen] on: %s; off: %s"
              % ({family: len(self.pictures["offscreen-on"][family]) for family in sorted(self.pictures["offscreen-on"])},
                 {family: len(self.pictures["offscreen-off"][family]) for family in sorted(self.pictures["offscreen-off"])}))
        problems = drawn_problems("the one command with --bones on", self.pictures["offscreen-on"],
                                  {"joint": MIN_FAMILY_PIXELS, "link": MIN_FAMILY_PIXELS, "ik": MIN_FAMILY_PIXELS})
        problems += taken_out_problems("the one command without it", self.pictures["offscreen-off"])
        self.assertEqual(problems, [], "\n".join(problems))


class TheBudgetOfTheOverlayTest(unittest.TestCase):
    """四：两百根骨在预算内；超预算时点名，而画面里一个叠加层像素都没有。"""

    @classmethod
    def setUpClass(cls):
        cls.report = {}
        cls.pictures = {}
        cls.procs = {}
        miku = ground_truth.require_miku(ROOT)
        #   网格与坐标轴关掉：那两族里有一根绿轴，它与连线的绿是同一族，留着就分不清是谁画的。
        overlays_off = ("--grid", "off", "--axes", "off")
        arms = (("two-hundred-bones", miku, fixture("single-joint-pendulum", ".vmd"),
                 overlays_off + ("--bones", "on")),
                ("over-budget", cls.over_budget_model(), fixture("single-joint-pendulum", ".vmd"),
                 overlays_off + ("--bones", "on")))
        for name, model, motion, argv in arms:
            proc, target = run_the_command(model, motion, name + ".png", *argv)
            cls.procs[name] = proc
            cls.report[name] = report_of((proc.stdout or "") + (proc.stderr or ""))
            if proc.returncode == 0 and os.path.isfile(target):
                picture = png_pixels(picture_path(name + ".png"))
                cls.pictures[name] = overlay_pixels(picture, (picture[0], picture[1], 0, 0))

    @classmethod
    def over_budget_model(cls):
        os.makedirs(TMP, exist_ok=True)
        return a_model_with(OVER_BUDGET_BONES, picture_path("over-budget.pmx"))

    def arm(self, name):
        self.assertEqual(self.procs[name].returncode, 0,
                         "the %s arm has to be green before its numbers are read:\n%s%s"
                         % (name, self.procs[name].stdout or "", self.procs[name].stderr or ""))
        self.assertIsNotNone(self.report[name],
                             "the %s arm printed no line naming its bones / line vertices / budget:\n%s"
                             % (name, (self.procs[name].stdout or "")[-2000:]))
        return self.report[name]

    def test_two_hundred_bones_of_one_model_fit_the_budget(self):
        miku = ground_truth.require_miku(ROOT)
        asset_bones = len(fixture_bytes.pmx(open(miku, "rb").read())["bones"])
        bones, drawn, filtered, vertices, budget = self.arm("two-hundred-bones")
        print("[T189-budget] %d bones (%d drawn, %d filtered) -> %d line vertices against a budget of %d"
              % (bones, drawn, filtered, vertices, budget))
        problems = []
        if bones != asset_bones:
            problems.append("the arm's own line says %d bones and the asset carries %d"
                            % (bones, asset_bones))
        if bones < TWO_HUNDRED_BONES_MIN:
            problems.append("this arm was meant to judge a model of at least %d bones and it has %d"
                            % (TWO_HUNDRED_BONES_MIN, bones))
        if drawn + filtered != bones:
            problems.append("the line says %d drawn and %d filtered, and %d bones: the two cells have to add"
                            " up to the skeleton" % (drawn, filtered, bones))
        expected_drawn, expected_left = split_of(the_bones_of(miku))
        if (drawn, filtered) != (len(expected_drawn), len(expected_left)):
            problems.append("the line says %d drawn / %d filtered and this asset's own three rules leave %d"
                            " drawn / %d filtered" % (drawn, filtered, len(expected_drawn), len(expected_left)))
        if not 0 < vertices <= budget:
            problems.append("%d line vertices against a budget of %d: a model of %d bones has to fit"
                            % (vertices, budget, bones))
        self.assertIn("two-hundred-bones", self.pictures, "the 200-bone arm wrote no readable picture")
        problems += drawn_problems("the 200-bone model", self.pictures["two-hundred-bones"],
                                  {"joint": MIN_FAMILY_PIXELS})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_model_over_the_budget_is_named_and_not_one_pixel_is_drawn(self):
        bones, drawn, filtered, vertices, budget = self.arm("over-budget")
        print("[T189-budget] the over-budget arm: %d bones (%d drawn, %d filtered) -> %d line vertices"
              " against a budget of %d" % (bones, drawn, filtered, vertices, budget))
        problems = []
        if bones != OVER_BUDGET_BONES:
            problems.append("the line names %d bones and this input carries %d" % (bones, OVER_BUDGET_BONES))
        if drawn != OVER_BUDGET_BONES or filtered != 0:
            problems.append("the over-budget input draws %d bone(s) and filters %d out, and every one of its"
                            " %d bones is visible, operable and driven by no rigid body"
                            % (drawn, filtered, OVER_BUDGET_BONES))
        if not vertices > budget:
            problems.append("this input needs %d line vertices against a budget of %d: it is not over the"
                            " budget, so nothing was named" % (vertices, budget))
        self.assertIn("over-budget", self.pictures, "the over-budget arm wrote no readable picture")
        problems += taken_out_problems("the over-budget model", self.pictures["over-budget"])
        self.assertEqual(problems, [], "\n".join(problems))


def split_problems(label, blob, pmx, must_filter_something=False):
    """这一层的两格账与点名那一句的判据：放进来的是哪一份读数，红绿就跟着它走。"""
    report = report_of(blob)
    left_out = left_out_of(blob)
    if report is None:
        return ["%s: the run printed no line naming its bones / drawn / filtered / line vertices / budget" % label]
    bones, drawn, filtered, _vertices, _budget = report
    expected_drawn, expected_left = split_of(pmx)
    problems = []
    if (drawn, filtered) != (len(expected_drawn), len(expected_left)):
        problems.append("%s: the line says %d drawn / %d filtered and this asset's own three rules leave %d"
                        " drawn / %d filtered" % (label, drawn, filtered, len(expected_drawn), len(expected_left)))
    if drawn + filtered != bones:
        problems.append("%s: the line says %d drawn and %d filtered, and its skeleton carries %d bones"
                        % (label, drawn, filtered, bones))
    if must_filter_something and filtered < 1:
        problems.append("%s: this asset carries physics bones and the layer filtered none of them out" % label)
    if left_out is None:
        problems.append("%s: the line does not name the bones it left out at all" % label)
        return problems
    named, of_bones, spoken, more = left_out
    if (named, of_bones) != (len(expected_left), bones):
        problems.append("%s: the left-out line says %d of %d bone(s) and this asset filters %d of %d"
                        % (label, named, of_bones, len(expected_left), bones))
    if spoken != expected_left[:len(spoken)]:
        problems.append("%s: the names it lists are not the first ones the three rules leave out: it says %r"
                        " and the rules leave out %r in this order" % (label, spoken, expected_left))
    if len(spoken) + more != len(expected_left):
        problems.append("%s: it names %d bone(s) and says %d more, and the three rules leave out %d"
                        % (label, len(spoken), more, len(expected_left)))
    return problems


class TheBonesThisLayerLeavesOutTest(unittest.TestCase):
    """五：这一层只画操作得动的骨——两格账加起来是骨架骨数，被滤掉的那几根按名点出来。

    两条臂的期望值都来自资产自己的字节（tests/fixture_bytes.py 解析出的骨骼 flags 与刚体模式）：
    一份是判据自己造的三条规则各一根的骨架（名字因此是判据写下去的那几个），一份是真资产 miku
    （它的物理骨骼多到点名会被截断，于是读的是"点名的是期望清单的前几个"与"还剩几根"）。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.procs = {}
        cls.reports = {}
        cls.left_out = {}
        cls.models = {"three-rules": a_model_out_of(list(THREE_RULES), list(PHYSICS_BODIES),
                                                    picture_path("three-rules.pmx")),
                      "miku": ground_truth.require_miku(ROOT)}
        for name, model in cls.models.items():
            proc, _target = run_the_command(model, fixture("single-joint-pendulum", ".vmd"), name + ".png",
                                            "--grid", "off", "--axes", "off", "--bones", "on")
            blob = (proc.stdout or "") + (proc.stderr or "")
            cls.procs[name] = proc
            cls.reports[name] = report_of(blob)
            cls.left_out[name] = left_out_of(blob)

    def blob(self, name):
        self.assertEqual(self.procs[name].returncode, 0,
                         "the %s arm has to be green before its numbers are read:\n%s"
                         % (name, (self.procs[name].stdout or "") + (self.procs[name].stderr or "")))
        self.assertIsNotNone(self.reports[name],
                             "the %s arm printed no line naming its bones / drawn / filtered / line vertices /"
                             " budget:\n%s" % (name, (self.procs[name].stdout or "")[-2000:]))
        return (self.procs[name].stdout or "") + (self.procs[name].stderr or "")

    def test_each_of_the_three_rules_takes_its_own_bone_out_and_names_it(self):
        blob = self.blob("three-rules")
        expected_drawn, expected_left = split_of(the_bones_of(self.models["three-rules"]))
        print("[T189-left-out] three-rules: %s; the line names %s"
              % (report_of(blob), left_out_of(blob)))
        self.assertEqual(expected_left, ["invisible1", "nohandle2", "physics3"],
                         "the criterion's own three-rule split of the sample it wrote is wrong: %r"
                         % (expected_left,))
        problems = split_problems("the three-rule sample", blob, the_bones_of(self.models["three-rules"]),
                                  must_filter_something=True)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_real_asset_is_split_the_way_its_own_bytes_say(self):
        blob = self.blob("miku")
        print("[T189-left-out] miku: %s; the line names %r"
              % (report_of(blob), (left_out_of(blob) or (0, 0, [], 0))[2]))
        problems = split_problems("the real asset", blob, the_bones_of(self.models["miku"]),
                                  must_filter_something=True)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_line_with_one_number_changed_is_caught(self):
        """反证：把产品那句话里的一个数或一个名字改掉，同一份判据必须红。"""
        blob = self.blob("miku")
        report = report_of(blob)
        left_out = left_out_of(blob)
        self.assertIsNotNone(report)
        self.assertIsNotNone(left_out)
        bones, drawn, filtered, _vertices, _budget = report
        named, _of_bones, spoken, more = left_out
        doctored = (("a drawn bone more", blob.replace("drawn %d," % drawn, "drawn %d," % (drawn + 1), 1)),
                    ("a filtered bone fewer", blob.replace("filtered %d," % filtered, "filtered %d,"
                                                           % (filtered - 1), 1)),
                    ("one name dropped", blob.replace(", %s" % spoken[-1], "", 1)),
                    ("one more bone claimed unspoken", blob.replace("(+%d more)" % more, "(+%d more)" % (more + 1))))
        for label, broken in doctored:
            with self.subTest(doctored=label):
                self.assertNotEqual(broken, blob, "the criterion could not even build the counter-proof (%s)" % label)
                self.assertTrue(split_problems("the doctored line (%s)" % label, broken, the_bones_of(self.models["miku"])),
                                "the criterion stayed green on a line whose %s was changed: it is not judging that"
                                " number" % label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
