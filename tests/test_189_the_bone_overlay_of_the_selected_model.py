#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（两次：叠加层开着的一次、关着的一次），所以它在 tests/window_ledger.py
#   的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""骨骼叠加层：一根骨一个标记（不可平移的是一圈 + 中间一块圆盘，能平移的是方框 + 中间一块方块），
带 IK 的那一根把描边与实心之间那条空隙填黄，在选中组里的那一根换成红，只画选中的那一个模型；开关跟着
显示声明走，离屏渲染帧也含它；它有自己的一格上传账读数；两百多根骨在预算内，超预算时点名而不是静默丢弃。

射程：真窗口那一份读整窗图里视口那一片的像素（三族颜色各一簇、位置落在产品自报的 [PIXEL-OF] 上），
加上窗口自己的上传账那三格；离屏那一份读一条命令写出的 PNG 与它自己那句话（画了几根、圆圈与方框各几根、
line vertices / budget）。每一条都是同一次跑内两臂之差，不与存盘基线比；不判墙钟、不看这台机器当时多忙、
不读源码。

三族颜色（未选中蓝、选中红、IK 那条空隙黄）读的是显示声明里那三格；这里按"哪一族占优"读，不钉逐字节的
RGB——与既有那几条读坐标轴红绿蓝的判据同一个形状。样机是白材质的那几份，于是带彩的像素只可能来自叠加层。
颜色紧跟的是用户给的参考图：未选中 (100,100,230)、选中 (237,20,91)、IK 空隙 (255,155,0)；读数把那三组数
照原样报出来，这里判的就是画出来的像素与那三组数同一族。

圆与方的根数是产品自己报的两个数：它们等于这份资产自己的骨骼 flags 分出来的不可平移与可平移的骨。
形状本身（侧看、俯视都不退化成一根线）由 tests/test_220 判。
"""
import math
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
# 选中的那一根、那根 IK 骨、以及一根普通的骨：三处各自落在自己的像素上。IK 骨那一根由下面从资产字节里读。
SELECTED_BONE = 2
IK_TARGET_BONE = 3
PLAIN_BONE = 1
# 两百根骨那一份：真资产（缺则红，不跳过）。
TWO_HUNDRED_BONES_MODEL = "miku"
TWO_HUNDRED_BONES_MIN = 200
# 一份自造的、远超预算的骨架：预算之外的那一件输入由判据自己造（它就是那一份资产）。
#   它们都是不可平移的骨，于是每根是一个圆圈（圆圈比方框贵三倍的顶点）。
OVER_BUDGET_BONES = 900
# 一份两百多根骨、物理骨很少的骨架：几乎每根都进这一层，其中只有少数几根能平移。
MANY_BONES = 220
MANY_MOVABLE_BONES = 25
# PMX 骨骼 flags 的那一位：可平移、带 IK（fixture_bytes 只带了另外几位，读的是同一张表）。
PMX_BONE_FLAG_MOVABLE = 0x0004
PMX_BONE_FLAG_IK = 0x0020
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
# 每一族在视口里是几十个像素；一个偶然的像素不是一个标记。
MIN_FAMILY_PIXELS = 12
# 叠加层落在它自己那根骨的像素上：标记把那个点围在中间。看的是那颗骨骼像素四周一小段之内的像素，
# 那个点每一边都要被越过至少这么多像素（一个标记的半径是十几个像素）。
PLACED_REACH = 40.0
PLACED_MARGIN = 3.0

# 产品自己那句话里的那几个数：一句说画了几根 / 滤掉了几根 / 圆圈与方框各几根 / 多少顶点 / 按哪个上限量
# （画了与整层拒绝都读它）。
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
    """这一像素属于叠加层的哪一族（都不属于 = None）。

    三族各是一个色相：蓝（没选中的标记）、红（在选中组里的标记）、黄（IK 那条空隙）。读的是三格彼此的
    比例，不钉绝对值——同一个颜色在真窗口那张整窗图里与离屏那条命令写出的图里亮度并不一样。
    """
    red, green, blue = colour[0], colour[1], colour[2]
    top = max(colour)
    if top < 60:
        return None
    if blue >= 1.3 * red and blue >= 1.3 * green and abs(red - green) <= 0.25 * top:
        return "joint"
    if red >= 1.6 * blue and blue >= 1.6 * green:
        return "selected"
    if red >= 0.8 * green and green >= 1.6 * blue and red >= 1.8 * blue:
        return "ik"
    return None


def overlay_pixels(picture, viewport):
    """视口那一片里叠加层各族的像素位置。"""
    found = {"joint": [], "ik": [], "selected": []}
    for x, y, colour in pixels_in(picture, viewport):
        if colour == BACKGROUND:
            continue
        family = family_of(colour)
        if family is not None:
            found[family].append((x, y))
    return found


def drawn_problems(label, found, floors=None):
    """这一臂里三族都在：关节、IK 目标、选中的那一根各是一簇像素。"""
    floors = floors or {"joint": MIN_FAMILY_PIXELS, "ik": MIN_FAMILY_PIXELS, "selected": MIN_FAMILY_PIXELS}
    problems = []
    for family in sorted(floors):
        if len(found[family]) < floors[family]:
            problems.append("%s: the %s family holds %d pixel(s) in the viewport and a marker of it is at"
                            " least %d (the three families are the ones the overlay is made of)"
                            % (label, family, len(found[family]), floors[family]))
    return problems


def taken_out_problems(label, found):
    """这一臂里叠加层归零：关掉之后那三族一个像素都不剩。"""
    problems = []
    for family in sorted(found):
        if found[family]:
            problems.append("%s: the %s family still holds %d pixel(s) with the overlay switched off"
                            " (turning it off has to take every one of them out)"
                            % (label, family, len(found[family])))
    return problems


def around_problems(label, found, family, bone, pixel, reach=PLACED_REACH):
    """那一族把那根骨的像素围在中间：它在这一段之内的像素四面都越过了那个点。

    一个标记是围在关节外的一圈线，"最近的那个像素"离关节有多远并不说明它画在哪；四面上都有它，才是
    "这个标记画在这个关节上"（换个形状、换个粗细都还是这个事实）。
    """
    near = [(x, y) for x, y in found[family]
            if abs(x - pixel[0]) <= reach and abs(y - pixel[1]) <= reach]
    if not near:
        return ["%s: the %s family holds not one pixel within %.0f pixels of bone %d's own pixel (%.1f, %.1f),"
                " so that marker is not drawn on it" % (label, family, reach, bone, pixel[0], pixel[1])]
    left = min(x for x, _y in near)
    right = max(x for x, _y in near)
    top = min(y for _x, y in near)
    bottom = max(y for _x, y in near)
    sides = {"left": left < pixel[0] - PLACED_MARGIN, "right": right > pixel[0] + PLACED_MARGIN,
             "above": top < pixel[1] - PLACED_MARGIN, "below": bottom > pixel[1] + PLACED_MARGIN}
    if not all(sides.values()):
        return ["%s: the %s marker's pixels near bone %d span x %d..%d and y %d..%d while the bone stands on"
                " (%.1f, %.1f): it does not reach %s of it, so that marker is not drawn around the joint"
                % (label, family, bone, left, right, top, bottom, pixel[0], pixel[1],
                   " or ".join(side for side in ("left", "right", "above", "below") if not sides[side]))]
    return []


def report_of(text):
    """产品自己那句话里的那几个数 ->
    (bones, drawn, filtered, circles, squares, line vertices, budget)，没有那一句时是 None。"""
    cells = account_of(text)
    if cells is None:
        return None
    return tuple(cells[name] for name in ("bones", "drawn", "filtered", "circles", "squares", "vertices", "budget"))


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


def kinds_of(pmx):
    """这份资产自己的两种关节标记：(画成圆圈的骨名, 画成方框的骨名)，只数画得出来的那些。

    不可平移的骨画圆圈，能平移的画方框；"能平移"读的是 PMX 骨骼 flags 的那一位。
    """
    flags_of = {bone["name"]: bone["flags"] for bone in pmx["bones"]}
    drawn, _left_out = split_of(pmx)
    return ([name for name in drawn if not flags_of[name] & PMX_BONE_FLAG_MOVABLE],
            [name for name in drawn if flags_of[name] & PMX_BONE_FLAG_MOVABLE])


def the_ik_bone():
    """这份资产自己说的那根 IK 骨：flags 里带 IK 位的第一根画得出来的骨（号是骨架里的号）。"""
    pmx = fixture_bytes.pmx(open(fixture(MODEL), "rb").read())
    drawn, _left_out = split_of(pmx)
    for bone in pmx["bones"]:
        if bone["ik"] is not None and bone["name"] in drawn:
            return bone["index"]
    raise AssertionError("the sample %r carries no IK bone among the bones this layer draws, so the arm that"
                         " judges the yellow gap has nothing to look at" % MODEL)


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
    """一条 bone_count 根骨、一根刚体也没有的链子（每根都可见、可操作、只能旋转，于是画成圆圈）。"""
    return a_model_out_of([("bone%d" % index, 0x0002 | 0x0008 | 0x0010) for index in range(bone_count)], [], path)


def a_model_with_a_few_movable_bones(bone_count, movable_count, path):
    """一条 bone_count 根骨、一根刚体也没有的链子：前 movable_count 根能平移，其余只能旋转。

    真的骨架就长这样：能平移的只是少数几根，绝大多数关节画成圆圈。
    """
    bones = []
    for index in range(bone_count):
        flags = 0x0002 | 0x0008 | 0x0010
        if index < movable_count:
            flags |= PMX_BONE_FLAG_MOVABLE
        bones.append(("bone%d" % index, flags))
    return a_model_out_of(bones, [], path)


def a_model_out_of(bones, bodies, path, joints=None, ik=None):
    """一份自造的 PMX：一个三角形、一份白材质、bones 这一串 (名字, flags) 的链子，外加 bodies 这几个刚体。

    joints 不给时是一条沿 Y 的链子；给了就是那几根关节各在哪。ik 是 {骨号: {"target", "loop", "links"}}：
    带 IK 位的那几根骨必须在这里点名，于是"带 IK"这件事由资产自己的字节说，不是由画的人猜。
    """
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
        joint = joints[index] if joints is not None else (0.0, 0.05 * index, 0.0)
        out += text(name) + text("")
        out += struct.pack("<3f", joint[0], joint[1], joint[2])
        out += struct.pack("<H", 0xFFFF if index == 0 else index - 1)
        out += struct.pack("<i", 0) + struct.pack("<H", flags)
        out += struct.pack("<3f", 0.0, 1.0, 0.0)
        if flags & PMX_BONE_FLAG_IK:
            one = (ik or {}).get(index)
            if one is None:
                raise AssertionError("bone %d carries the IK flag and the caller named no IK block for it: the"
                                     " asset would not parse" % index)
            links = one.get("links") or [one["target"]]
            out += struct.pack("<H", one["target"]) + struct.pack("<i", one.get("loop", 1))
            out += struct.pack("<f", one.get("angle_limit", 0.0)) + struct.pack("<i", len(links))
            for link in links:
                out += struct.pack("<H", link) + struct.pack("<B", 0)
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


#   产品自己那一句账里的每一格：名字到值。尺寸那三格是逻辑像素（设备像素 ÷ dpr），颜色那三格是 0-255。
ACCOUNT = re.compile(
    r"bone overlay[^\n]*?bones (?P<bones>\d+), drawn (?P<drawn>\d+), filtered (?P<filtered>\d+), "
    r"circles (?P<circles>\d+), squares (?P<squares>\d+), line vertices (?P<vertices>\d+), "
    r"budget (?P<budget>\d+), selected (?P<selected>\d+), main bone (?P<main>-?\d+), "
    r"marker radius (?P<radius>[0-9.]+) logical px \((?P<device_radius>[0-9.]+) device px at device pixel "
    r"ratio (?P<dpr>[0-9.]+)\), stroke (?P<stroke>[0-9.]+) logical px, inner radius (?P<inner>[0-9.]+) "
    r"logical px, marker colour \((?P<marker_colour>[0-9, ]+)\), selected colour "
    r"\((?P<selected_colour>[0-9, ]+)\), ik colour \((?P<ik_colour>[0-9, ]+)\), centre solids "
    r"(?P<solids>\d+), direction lines (?P<directions>\d+), ik fills (?P<ik_fills>\d+), "
    r"circle chord (?P<chord>[0-9.eE+-]+) of the radius")

COUNTED = ("bones", "drawn", "filtered", "circles", "squares", "vertices", "budget", "selected", "main",
           "solids", "directions", "ik_fills")
SIZED = ("radius", "device_radius", "dpr", "stroke", "inner", "chord")
COLOURED = ("marker_colour", "selected_colour", "ik_colour")


def rgb_of(text):
    """读数里那一组颜色 -> (r, g, b)，0-255。"""
    return tuple(int(piece) for piece in text.replace(" ", "").split(","))


def account_of(text):
    """产品那句账 -> 每一格的字典（没有那一句时是 None）。"""
    match = ACCOUNT.search(text or "")
    if match is None:
        return None
    cells = {}
    for name, value in match.groupdict().items():
        if name in COUNTED:
            cells[name] = int(value)
        elif name in SIZED:
            cells[name] = float(value)
        else:
            cells[name] = rgb_of(value)
    return cells


#   量一个标记：从它那根骨的像素往外走，看这一族的像素落在哪些距离上。容差按逻辑像素给（参考图的量法
#   是 ±1 逻辑像素），于是换一台机器、换一次缩放这条判据仍然说得清它判的是什么。
MEASURED_TOLERANCE = 1.0
AXES = ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0))
DIAGONALS = ((0.70710678, 0.70710678), (-0.70710678, 0.70710678), (0.70710678, -0.70710678),
             (-0.70710678, -0.70710678))


def distances_along(pixels, centre, direction, limit):
    """沿一个方向往外走：每一步落在那族像素上就记下这个距离（像素）。"""
    found = []
    for step in range(1, limit + 1):
        x = int(round(centre[0] + direction[0] * step))
        y = int(round(centre[1] + direction[1] * step))
        if (x, y) in pixels:
            found.append(step)
    return found


def layer_problems(label, pixels, centre, radius, stroke, inner, directions=AXES):
    """一个标记的三层都在它们该在的距离上：中间那块实心的边、描边的两条边，以及外面没有多余的东西。

    期望值全来自产品自己那句账（外半径、描边宽、实心半径）。空隙那两像素在 dpr=1 的那张图上正好落在相邻的
    两格里（那条空隙的几何宽度由读数判：半径 − 描边 − 实心），所以这里量的是"实心在里面、描边在外面、
    实心的边与描边的内边只隔一格"——一个涂满整个标记的假实心会把距离一路铺到描边上，那一条就红了。
    """
    problems = []
    limit = int(radius + 3)
    for direction in directions:
        steps = distances_along(pixels, centre, direction, limit)
        where = "%s (direction %r)" % (label, direction)
        if not steps:
            problems.append("%s: that family holds not one pixel on this ray, so this marker is not drawn around"
                            " (%.1f, %.1f) at all" % (where, centre[0], centre[1]))
            continue
        solid = [step for step in steps if step <= inner + MEASURED_TOLERANCE + 0.5]
        frame = [step for step in steps if radius - stroke - MEASURED_TOLERANCE + 0.5 <= step <= radius + 1]
        if not solid:
            problems.append("%s: the solid in the middle reaches no pixel within %.1f px of the centre (the reading"
                            " says its radius is %.1f): the pixels are at distances %r"
                            % (where, inner + MEASURED_TOLERANCE + 0.5, inner, steps))
        if not frame:
            problems.append("%s: nothing of this family is out at the frame (the reading says the outer radius is"
                            " %.1f and the stroke %.1f): the pixels are at distances %r"
                            % (where, radius, stroke, steps))
        if solid and frame:
            if min(frame) - max(solid) > 4:
                problems.append("%s: the solid (out to %d px) and the frame (from %d px) are %d pixel(s) apart and"
                                " this layer leaves a gap of %.1f: there is something else missing between them"
                                % (where, max(solid), min(frame), min(frame) - max(solid), radius - stroke - inner))
            width = max(frame) - min(frame) + 1
            if width < 1 or width > 4:
                problems.append("%s: the frame is %d pixel(s) thick and the reading says the stroke is %.1f"
                                % (where, width, stroke))
    return problems


def family_box(picture, family, centre=None, radius=None):
    """那一族像素的外框：(宽, 高)；一个像素都没有时是 None。给了 centre/radius 就只要那个标记自己那一片。"""
    found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))[family]
    if centre is not None and radius is not None:
        found = [(x, y) for x, y in found if math.hypot(x - centre[0], y - centre[1]) <= radius]
    if not found:
        return None
    xs = [x for x, _y in found]
    ys = [y for _x, y in found]
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def repainted(picture, points, colour):
    """把这一批像素里那几个点改写成另一个颜色（反证：改盘上那一张图的字节，不改产品）。"""
    width, height, channels, data = picture
    out = bytearray(data)
    for x, y in points:
        if not (0 <= x < width and 0 <= y < height):
            continue
        at = (y * width + x) * channels
        out[at], out[at + 1], out[at + 2] = colour
    return (width, height, channels, out)


def family_at(picture, point):
    """这一个像素属于哪一族（按同一族规则读）。"""
    width, _height, channels, data = picture
    at = (int(point[1]) * width + int(point[0])) * channels
    return family_of((data[at], data[at + 1], data[at + 2]))


class TheWindowShowsTheOverlayOfTheSelectedModelTest(unittest.TestCase):
    """一、二：同一串调用的两臂，只有 bones 那个开关一开一关。"""

    ARMS = ("bone-overlay-on", "bone-overlay-off")

    @classmethod
    def setUpClass(cls):
        cls.ik_bone = the_ik_bone()
        tail_on = [one_call("select_bone", index=SELECTED_BONE),
                   one_call("render_display", grid="off", axes="off", gizmo="off", bones="on"),
                   one_call("pixel_of", bone=SELECTED_BONE),
                   one_call("pixel_of", bone=cls.ik_bone),
                   one_call("pixel_of", bone=PLAIN_BONE),
                   one_call("viewport_ledger")]
        tail_off = [one_call("select_bone", index=SELECTED_BONE),
                    one_call("render_display", grid="off", axes="off", gizmo="off", bones="off"),
                    one_call("pixel_of", bone=SELECTED_BONE),
                    one_call("pixel_of", bone=cls.ik_bone),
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

    def test_the_joints_the_ik_target_and_the_selected_bone_are_drawn(self):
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

    def test_the_markers_are_drawn_on_their_own_bones_pixel(self):
        arm = self.arm("bone-overlay-on")
        pixels = arm["pixels"]
        for bone in (SELECTED_BONE, self.ik_bone, PLAIN_BONE):
            self.assertIn(bone, pixels, "the probe printed no [PIXEL-OF] line for bone %d:\n%s"
                          % (bone, text_of(arm["proc"])))
        print("[T189-placed] bone pixels: %s" % {bone: pixels[bone] for bone in sorted(pixels)})
        problems = around_problems("the selected bone", arm["found"], "selected", SELECTED_BONE,
                                   pixels[SELECTED_BONE])
        #   IK 那条空隙只画在带 IK 的那一根骨身上：它围着那一根骨的像素。
        problems += around_problems("the IK bone's gap", arm["found"], "ik", self.ik_bone, pixels[self.ik_bone])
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
        #   这条臂只选中了一根：那一根既是"选中"那一档的唯一一根，又是主选中。
        selected = int(on["cells"]["bone_overlay_selected_bones"])
        main_bone = int(on["cells"]["bone_overlay_selected_bone"])
        if (selected, main_bone) != (1, SELECTED_BONE):
            problems.append("the ledger says %d bone(s) are marked as selected and the main one is %d, and this"
                            " arm clicked exactly one bone (#%d): one bone selected is both the group and the"
                            " main selection" % (selected, main_bone, SELECTED_BONE))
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
                     "bone_overlay_filtered_bones", "bone_overlay_selected_bones"):
            if int(off["cells"][cell]) != 0:
                problems.append("with the overlay switched off the %s cell reads %s: nothing of that layer"
                                " was built, so that cell has to drop to 0"
                                % (cell, off["cells"][cell]))
        if int(off["cells"]["bone_overlay_selected_bone"]) != -1:
            problems.append("with the overlay switched off the main selection's cell reads %s: a layer nobody"
                            " built has none (-1, which is not a bone's index)"
                            % off["cells"]["bone_overlay_selected_bone"])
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
                                  {"joint": MIN_FAMILY_PIXELS, "ik": MIN_FAMILY_PIXELS})
        problems += taken_out_problems("the one command without it", self.pictures["offscreen-off"])
        self.assertEqual(problems, [], "\n".join(problems))


class TheBudgetOfTheOverlayTest(unittest.TestCase):
    """四：两百多根骨在预算内（真的资产与一份几乎每根都画的骨架各一臂）；超预算时点名，而画面里一个
    叠加层像素都没有。"""

    @classmethod
    def setUpClass(cls):
        cls.report = {}
        cls.pictures = {}
        cls.procs = {}
        miku = ground_truth.require_miku(ROOT)
        #   网格与坐标轴关掉：坐标轴是红绿蓝三根线，留着就分不清是谁画的。
        overlays_off = ("--grid", "off", "--axes", "off")
        arms = (("two-hundred-bones", miku, fixture("single-joint-pendulum", ".vmd"),
                 overlays_off + ("--bones", "on")),
                ("nearly-all-drawn", cls.almost_every_bone_model(), fixture("single-joint-pendulum", ".vmd"),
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

    @classmethod
    def almost_every_bone_model(cls):
        os.makedirs(TMP, exist_ok=True)
        return a_model_with_a_few_movable_bones(MANY_BONES, MANY_MOVABLE_BONES,
                                                picture_path("nearly-all-drawn.pmx"))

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
        bones, drawn, filtered, _circles, _squares, vertices, budget = self.arm("two-hundred-bones")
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

    def test_a_skeleton_of_two_hundred_odd_bones_with_few_physics_bones_is_not_refused(self):
        model = self.almost_every_bone_model()
        bones, drawn, filtered, circles, squares, vertices, budget = self.arm("nearly-all-drawn")
        circles_expected, squares_expected = kinds_of(the_bones_of(model))
        print("[T189-budget] the almost-fully-drawn arm: %d bones (%d drawn, %d filtered, %d circles,"
              " %d squares) -> %d line vertices against a budget of %d"
              % (bones, drawn, filtered, circles, squares, vertices, budget))
        problems = []
        if bones != MANY_BONES:
            problems.append("the line names %d bones and this input carries %d" % (bones, MANY_BONES))
        if bones < TWO_HUNDRED_BONES_MIN:
            problems.append("this arm was meant to judge a skeleton of at least %d bones and it has %d"
                            % (TWO_HUNDRED_BONES_MIN, bones))
        if (drawn, filtered) != (MANY_BONES, 0):
            problems.append("the line says %d drawn / %d filtered, and every one of this skeleton's %d bones is"
                            " visible, operable and driven by no rigid body" % (drawn, filtered, MANY_BONES))
        if (circles, squares) != (len(circles_expected), len(squares_expected)):
            problems.append("the line says %d circles / %d squares and this skeleton's own flags leave %d"
                            " circle(s) / %d square(s)" % (circles, squares, len(circles_expected),
                                                          len(squares_expected)))
        if vertices > budget:
            problems.append("this skeleton needs %d line vertices against a budget of %d, so the whole layer was"
                            " refused: a skeleton of %d bones that almost every one of them belongs in has to fit"
                            % (vertices, budget, bones))
        self.assertIn("nearly-all-drawn", self.pictures, "the almost-fully-drawn arm wrote no readable picture")
        problems += drawn_problems("the almost-fully-drawn model", self.pictures["nearly-all-drawn"],
                                   {"joint": MIN_FAMILY_PIXELS})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_model_over_the_budget_is_named_and_not_one_pixel_is_drawn(self):
        bones, drawn, filtered, _circles, _squares, vertices, budget = self.arm("over-budget")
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
    """这一层的三笔账（放进来几根、圆圈与方框各几根）与点名那一句的判据：放进来的是哪一份读数，红绿就跟着它走。"""
    report = report_of(blob)
    left_out = left_out_of(blob)
    if report is None:
        return ["%s: the run printed no line naming its bones / drawn / filtered / circles / squares / line"
                " vertices / budget" % label]
    bones, drawn, filtered, circles, squares, _vertices, _budget = report
    expected_drawn, expected_left = split_of(pmx)
    circles_expected, squares_expected = kinds_of(pmx)
    problems = []
    if (circles, squares) != (len(circles_expected), len(squares_expected)):
        problems.append("%s: the line says %d circles / %d squares and this asset's own flags leave %d"
                        " circle(s) / %d square(s) among the bones this layer draws"
                        % (label, circles, squares, len(circles_expected), len(squares_expected)))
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
                             "the %s arm printed no line naming its bones / drawn / filtered / circles /"
                             " squares / line vertices / budget:\n%s"
                             % (name, (self.procs[name].stdout or "")[-2000:]))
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
        bones, drawn, filtered, circles, squares, _vertices, _budget = report
        named, _of_bones, spoken, more = left_out
        doctored = (("a drawn bone more", blob.replace("drawn %d," % drawn, "drawn %d," % (drawn + 1), 1)),
                    ("a filtered bone fewer", blob.replace("filtered %d," % filtered, "filtered %d,"
                                                           % (filtered - 1), 1)),
                    ("a circle claimed as a square", blob.replace("circles %d," % circles,
                                                                  "circles %d," % (circles - 1), 1).replace(
                                                      "squares %d," % squares, "squares %d," % (squares + 1), 1)),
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
