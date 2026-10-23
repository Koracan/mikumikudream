#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 球面贴图只有 gpu 采，而且只有 gpu 的片元着色器把它按视空间法线的 xy 映到 uv 上采（这一版有没有
#   gpu 是链接期事实），它的结局只在像素上：离屏窗口建不出图形后端，一个像素都没有。一个窗口、一个会话，三张图。
"""gpu 用视空间法线的 xy 映到 uv 取样球面贴图，乘算与加算只作用于 RGB，subtexture 按无球面画并留一条带条数的日志。

判的是外部行为：控制端口那几条答案（退出码、答案里那几行日志、绕行那一条自报的 yaw）、盘上那两张 PNG 的像素。
期望值来自判据自己造的球面图字节与 PMX 字节：材质色、法线、球面模式都从那份 PMX 读，view 矩阵与 eye 是产品
自报的那一台相机（命令行程序的视口读数，与画这张图的那台逐字同一个 camera_matrix_sha256），取样点由那支法线乘
那个矩阵算出来，于是"这一块该取到球面图的哪一格"是字面判据，不是"两块看起来不一样"。

样机 sphere-maps：六块互不重叠的方块，都在 702x643 的视口里。一块乘算的方块摆在相机的枢轴点上（绕行之后它在
画面上不动），一块法线差得开的乘算方块（两块取到球面图的两半），一块与第一块同几何同法线的加算方块，一块
subtexture，一块与它同法线同材质色、没有球面的对照，一块乘算、挂的球面图整张 alpha 为零。样本的环境色、高光与
幂都是零，toon 是一张纯白的 ramp：像素就是材质色乘基色，公式里没有第二项。第二份拷贝只改一个字节（把没有球面
那一块的模式字节改成 subtexture），于是那一帧声明它的材质从一个变成两个：日志里的条数跟着那一帧走。

射程：
一、乘算那一条判的是"两块法线不同的方块各自等于 视空间法线给出的那一格 texel × 材质色 × ramp，而且两块取到
    球面图的两半"：不是"两块看起来不一样"。
二、加算那一条判的是"同一个取样点上，加算的基色是乘算的基色加那一格 texel"：三通道各自分开，门槛写在常量里。
三、贴着屏幕那一条判的是"相机绕行约 90 度之后同一块的取样点换了半张图、颜色跟着换，而它在那份 PMX 里的法线
    一个字节都没动"——这就是"视空间"的证据。定位靠那块方块摆在相机的枢轴点上：两张图上它是同一个矩形。
四、subtexture 那一条判的是"它与同法线、同材质色、没有球面的对照块逐通道相同"，以及这一帧恰好一条带条数的
    日志、条数等于资产里声明 subtexture 的材质个数；第二份拷贝把那个数从 1 变成 2，于是"条数跟着这一帧走"是
    一条会红的判据（写死一个数就红），那一块只声明了模式、没有球面槽，它照旧画成没有球面的颜色。
五、球面的 alpha 那一条判的是"挂着整张 alpha=0 的球面图的那一块既没被 alpha test 丢掉（够满）、也没有改变
    不透明度（颜色等于 RGB 乘算的结果）"。
它不判：球面 uv 的 y 符号（这一份样机六支法线都在水平面里，uv.y 恒为 0.5，符号不可观：判据两种都算、都接受，
只要求两块用同一个符号）、球面图挂了解不开时的替代（那是产品的一行日志，判在别处）、过滤边界与 mipmap、
subtexture 的算式（各家实现互相矛盾，本仓明写不做）、cpu 那一份（它不看材质段）。

成对交付：每条判据旁边都有一条把坏读数喂进同一个判定函数的反证（两块取到同一区域、加算不比乘算亮、绕行之后
颜色没变、subtexture 那块与没有球面的对照块不同、日志缺行 / 重行 / 条数不对），外加两次产品侧真注入：把球面
uv 换成顶点自带的 uv（第三条判据红）、把 subtexture 当成乘算画（第四条判据红）。
削过（票 05）：原来这里钉的是1 条英文句子断言（例如「without a sphere map」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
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
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold, setUpModule  # noqa: E402,F401  那一份 tmp 根
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_162_the_material_segments_of_an_instance import read_nullable_index, read_text  # noqa: E402
from test_166_the_textures_alpha_test_and_the_cannot_draw_gate import (  # noqa: E402
    block_rect,
    camera_of,
    mat_mul,
    patch_colour,
    picture_size_of,
    renderer_of,
    rows_of,
    tga_bytes,
)
from test_168_the_toon_ramp_and_the_specular import drawn_pixels  # noqa: E402

import toon_lighting_support as lighting  # noqa: E402
import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "sphere-maps"
MOTION = "sphere-maps"
TMP = tmp_root.tmp_dir("t169-sphere-maps")
CLI_ENV = "MMDM_CLI_EXE"

GPU = "gpu"

#: 样机里那六份材质（资产里写的名字）。
MULTIPLY_A = "sphere-multiply-a"
MULTIPLY_B = "sphere-multiply-b"
ADD = "sphere-add"
SUBTEXTURE = "sphere-subtexture"
PLAIN = "no-sphere"
ALPHA = "sphere-alpha"
JUDGED = (MULTIPLY_A, MULTIPLY_B, ADD, SUBTEXTURE, PLAIN, ALPHA)
#: PMX 的球面模式原值：3 = subtexture（按无球面画）。
SUBTEXTURE_MODE = 3
NO_SPHERE_TEXTURE = -1

#: PMX 里写的那三条相对路径：判据把贴图的字节写到拷贝旁边的这几格。
SPHERE_MAP = "tex/sphere-maps/sphere-map.tga"
SPHERE_ALPHA_MAP = "tex/sphere-maps/sphere-alpha.tga"
FLAT_RAMP = "tex/sphere-maps/ramp-flat.tga"

#: 判据自己造的那张球面图：64x64，红从左边一路降到右边、蓝反着来，绿处处一样，于是左半红占优、右半蓝占优。
SPHERE_WIDTH = 64
SPHERE_HEIGHT = 64
MAP_RED_HEAD = 250.0
MAP_RED_SLOPE = 200.0
MAP_BLUE_FLOOR = 30.0
MAP_GREEN = 120
#: 那几块材质的 toon 是一张纯白的 ramp（取样轴上处处同一个值）。
RAMP_LEVEL = 255
RAMP_WIDTH = 8
RAMP_ROWS = 8

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一格读数取的是这一块正中那一小片的中位色。
PATCH_HALF = 3
#: 一个通道的期望值：8 位量化、线性过滤与浮点之间的余量。
TOLERANCE = 5
#: 两块乘算方块取到两个区域：颜色至少差这么多（8 位，任一通道）。
REGION_GAP = 20
#: 加算那块每个通道都要比乘算那块亮这么多。
BRIGHTER_FLOOR = 10
#: 相机绕行的那个数：轨道是每一像素 0.01 弧度，157 像素约等于四分之一圈。
ORBIT = "157"
#: 前提：绕行真的过了四分之一圈这么多弧度。
QUARTER_TURN = 1.4
#: 枢轴点上那块方块在画面上离正中不超过这么多像素（绕行之后读的是同一个矩形）。
CENTRE_SLACK = 6.0
#: 一块的像素至少这么多才判"画得出来"。
MIN_DRAWN_PIXELS = 400
#: 取样点离球面图的半界（u = 0.5）与两条 wrap 边界至少这么远：线性过滤才不会把两半混在一起。
UV_MARGIN = 0.02

QUOTED_FIELD = re.compile(r'([a-z_]+)="([^"]*)"')
CAMERA_SHA = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")
PICTURE_SIZE = re.compile(r"width=(\d+) height=(\d+)")
#: 绕行那一条答案里自报的 yaw（前, 后）。
ORBIT_YAW = re.compile(r"yaw (-?[0-9.]+) -> (-?[0-9.]+)")
#: 绕行那一条答案里自报的 pitch（前, 后）。
ORBIT_PITCH = re.compile(r"pitch (-?[0-9.]+) -> (-?[0-9.]+)")
#: subtexture 那条日志里的条数，与它必须点到的那件事。
SUBSTEXTURE_COUNT = re.compile(r"(\d+)\s+material")
SUBSTEXTURE_NEEDLE = "subtexture"


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def material_named(sample, name):
    for material in sample["materials"]:
        if material["name"] == name:
            return material
    raise AssertionError("the sample has no material named %r (it carries %s)"
                         % (name, [material["name"] for material in sample["materials"]]))


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------- 样机与贴图的字节

def read_the_sample(path):
    """PMX 的字节：贴图表、每块材质的那几格与它占的面（面上那几个顶点的位置、法线与 uv）。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count
    for _ in range(4):
        _value, off = read_text(data, off, encoding)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    vertices = []
    for _ in range(vertex_count):
        position = struct.unpack_from("<3f", data, off)
        off += 12
        normal = struct.unpack_from("<3f", data, off)
        off += 12
        uv = struct.unpack_from("<2f", data, off)
        off += 8
        off += additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type == 2:
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4
        vertices.append({"position": position, "normal": normal, "uv": uv})
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    indices = []
    for _ in range(index_count):
        raw = int.from_bytes(data[off:off + vertex_index_size], "little", signed=vertex_index_size == 4)
        if vertex_index_size == 2 and raw == 0xffff:
            raw = -1
        elif vertex_index_size == 1 and raw == 0xff:
            raw = -1
        indices.append(raw)
        off += vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    textures = []
    for _ in range(texture_count):
        value, off = read_text(data, off, encoding)
        textures.append(value)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    materials = []
    at = 0
    for _ in range(material_count):
        name, off = read_text(data, off, encoding)
        _name_en, off = read_text(data, off, encoding)
        diffuse = struct.unpack_from("<4f", data, off)
        off += 16
        specular = struct.unpack_from("<3f", data, off)
        off += 12
        specular_power = struct.unpack_from("<f", data, off)[0]
        off += 4
        ambient = struct.unpack_from("<3f", data, off)
        off += 12
        off += 1
        off += 16 + 4
        diffuse_texture, off = read_nullable_index(data, off, texture_index_size)
        sphere_texture, off = read_nullable_index(data, off, texture_index_size)
        sphere_mode_offset = off
        sphere_mode = data[off]
        off += 1
        common_toon = data[off]
        off += 1
        if common_toon:
            toon_texture = data[off]
            off += 1
        else:
            toon_texture, off = read_nullable_index(data, off, texture_index_size)
        _memo, off = read_text(data, off, encoding)
        count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        faces = faces_of(indices[at:at + count])
        at += count
        materials.append({
            "name": name,
            "diffuse": [float(value) for value in diffuse],
            "ambient": [float(value) for value in ambient],
            "specular": [float(value) for value in specular],
            "specular_power": float(specular_power),
            "diffuse_texture": diffuse_texture,
            "sphere_texture": sphere_texture,
            "sphere_mode": int(sphere_mode),
            "sphere_mode_offset": sphere_mode_offset,
            "toon_texture": toon_texture,
            "toon_is_shared": bool(common_toon),
            "faces": [{"vertices": [vertices[slot] for slot in face]} for face in faces],
        })
    return {"textures": textures, "materials": materials, "index_count": index_count}


def faces_of(indices):
    """一段索引里连起来的那些三角形 -> 每张面用到的那几个顶点（按号排序）。"""
    parent = {}

    def root(slot):
        while parent[slot] != slot:
            parent[slot] = parent[parent[slot]]
            slot = parent[slot]
        return slot

    for slot in set(indices):
        parent[slot] = slot
    for at in range(0, len(indices) - 2, 3):
        triangle = indices[at:at + 3]
        first = root(triangle[0])
        for slot in triangle[1:]:
            other = root(slot)
            if other != first:
                parent[other] = first
    groups = {}
    for slot in sorted(parent):
        groups.setdefault(root(slot), []).append(slot)
    return [groups[key] for key in sorted(groups)]


def copy_the_sample(case):
    with open(fixture(FIXTURE), "rb") as handle:
        data = handle.read()
    path = os.path.join(case_dir(case), FIXTURE + ".pmx")
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def copy_the_sample_with_a_second_subtexture(case, sample):
    """拷一份 PMX，把没有球面那一块的模式字节改成 subtexture：这一帧声明它的材质从一个变成两个。

    那一块没有球面槽，于是"声明了 subtexture"与"挂了球面图"在这一格上是两件事：日志里的条数说的是前者。
    """
    material = material_named(sample, PLAIN)
    with open(fixture(FIXTURE), "rb") as handle:
        data = bytearray(handle.read())
    data[material["sphere_mode_offset"]] = SUBTEXTURE_MODE
    path = os.path.join(case_dir(case), FIXTURE + ".pmx")
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def sphere_map_rows(alpha=None):
    """判据自己造的那张球面图：红从左边降、蓝从右边升；alpha=0 的那一份 RGB 与它逐格相同。"""
    rows = []
    for _y in range(SPHERE_HEIGHT):
        line = []
        for x in range(SPHERE_WIDTH):
            across = (x + 0.5) / float(SPHERE_WIDTH)
            colour = (int(round(MAP_RED_HEAD - MAP_RED_SLOPE * across)), MAP_GREEN,
                      int(round(MAP_BLUE_FLOOR + MAP_RED_SLOPE * across)))
            line.append(colour if alpha is None else colour + (alpha,))
        rows.append(line)
    return rows


def write_the_textures(case):
    """三张图按 PMX 里写的相对路径写进拷贝旁边。"""
    maps = ((SPHERE_MAP, sphere_map_rows(), 24), (SPHERE_ALPHA_MAP, sphere_map_rows(alpha=0), 32),
            (FLAT_RAMP, rows_of(RAMP_WIDTH, RAMP_ROWS,
                                lambda _x, _y: (RAMP_LEVEL, RAMP_LEVEL, RAMP_LEVEL)), 24))
    for relative, rows, bits in maps:
        path = os.path.join(case_dir(case), *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(tga_bytes(rows, bits=bits))


# ---------------------------------------------------------------- 相机与取样点

def normal_of(face):
    normals = {tuple(round(value, 6) for value in vertex["normal"]) for vertex in face["vertices"]}
    if len(normals) != 1:
        raise AssertionError("the corners of this face do not agree on one normal (%s)" % sorted(normals))
    return lighting.normalized(normals.pop())


def view_normal_of(normal, view):
    """世界空间的法线进视空间：矩阵的三行各点一支（平移那一列不参与，w = 0）。"""
    return lighting.normalized([sum(view[row * 4 + column] * normal[column] for column in range(3))
                                for row in range(3)])


def turned_about_y(normal, radians):
    """相机绕 +y 转过 radians 之后同一支世界法线的视空间方向（默认相机的旋转部分是恒等）。"""
    cosine = math.cos(radians)
    sine = math.sin(radians)
    return [cosine * normal[0] - sine * normal[2], normal[1], sine * normal[0] + cosine * normal[2]]


def identity_matrix():
    return [1.0 if row == column else 0.0 for row in range(4) for column in range(4)]


def sphere_uv(view_normal, y_sign):
    """视空间法线的 xy 映到 uv：x 与 y 各半格，y 的符号是产品里一处具名常量。"""
    return (0.5 + 0.5 * view_normal[0], 0.5 + 0.5 * y_sign * view_normal[1])


def texel_at(rows, u, v):
    """判据自己写下去的那张图在 (u, v) 上的双线性取样（wrap 寻址、线性过滤）。"""
    height = len(rows)
    width = len(rows[0])
    at_x = u * width - 0.5
    at_y = v * height - 0.5
    x0 = int(math.floor(at_x))
    y0 = int(math.floor(at_y))
    fx = at_x - x0
    fy = at_y - y0
    below = [rows[y0 % height][x0 % width][channel] * (1.0 - fx) +
             rows[y0 % height][(x0 + 1) % width][channel] * fx for channel in range(3)]
    above = [rows[(y0 + 1) % height][x0 % width][channel] * (1.0 - fx) +
             rows[(y0 + 1) % height][(x0 + 1) % width][channel] * fx for channel in range(3)]
    return [below[channel] * (1.0 - fy) + above[channel] * fy for channel in range(3)]


def base_colour(diffuse, texel, mode):
    """这一段材质的基色：1 乘算、2 加算、其余没有球面。球面只碰 RGB。"""
    if mode == 1:
        return [diffuse[channel] * texel[channel] for channel in range(3)]
    if mode == 2:
        return [diffuse[channel] + texel[channel] for channel in range(3)]
    return [diffuse[channel] for channel in range(3)]


def drawn_mode(material):
    """这一段在画面上用哪一种球面（subtexture 按无球面画，没有球面槽的也是无球面）。"""
    if material["sphere_texture"] == NO_SPHERE_TEXTURE:
        return 0
    if material["sphere_mode"] == SUBTEXTURE_MODE:
        return 0
    return material["sphere_mode"]


def pixel_of(material, base, ramp):
    """出射 = 环境色 + 基色 × ramp（这一份样机的高光三项都是零）：落成 8 位。"""
    return tuple(int(round(255.0 * lighting.saturate(material["ambient"][channel] + base[channel] * ramp[channel])))
                 for channel in range(3))


def reading_at_uv(material, uv, rows, ramp):
    """取样点已知时这一块该画成什么。"""
    texel = texel_at(rows, uv[0], uv[1])
    base = base_colour(material["diffuse"], [value / 255.0 for value in texel], drawn_mode(material))
    return {"uv": uv, "texel": tuple(texel), "wanted": pixel_of(material, base, ramp)}


def expected_reading(material, face, view, rows, ramp, y_sign):
    """这一块按公式该画成什么：取样点由 PMX 的法线乘产品自报的 view 算出来。"""
    normal = normal_of(face)
    in_view = view_normal_of(normal, view)
    reading = reading_at_uv(material, sphere_uv(in_view, y_sign), rows, ramp)
    return dict(reading, normal=normal, view_normal=in_view)


# ---------------------------------------------------------------- 判定函数

def colour_problems(label, reading, tolerance=TOLERANCE):
    """这一块量到的颜色是不是判据算出的那一格 -> [问题]。"""
    seen = reading["seen"]
    wanted = reading["wanted"]
    worst = max(abs(seen[channel] - wanted[channel]) for channel in range(3))
    if worst <= tolerance:
        return []
    return ["%s: the block is %s and its sphere sample is uv (%.3f, %.3f) = the texel %s, so the pixel has to be %s"
            " (the worst channel is %d away, allowed %d)"
            % (label, tuple(seen), reading["uv"][0], reading["uv"][1],
               tuple(round(value, 1) for value in reading["texel"]), tuple(wanted), worst, tolerance)]


def the_sign_that_explains(label, blocks, tolerance=TOLERANCE):
    """两块方块用同一个 y 符号：能同时解释它们的那一个（y 的符号没有出处，判据两种都收）。

    blocks: [(名字, {符号: 读数})]。返回 (符号, [问题])。
    """
    explained = [sign for sign in (1.0, -1.0)
                 if all(not colour_problems(name, readings[sign], tolerance) for name, readings in blocks)]
    if explained:
        return explained[0], []
    problems = ["%s: no y sign explains both blocks with the sphere map this sample carries:" % label]
    for name, readings in blocks:
        for sign in (1.0, -1.0):
            problems += ["  (y sign %+.0f) %s" % (sign, text)
                         for text in colour_problems(name, readings[sign], tolerance)]
    return None, problems


def multiply_problems(label, first, second, gap=REGION_GAP, tolerance=TOLERANCE):
    """两块乘算方块：各自等于判据算出的那一格，而且两块取到球面图的两半 -> [问题]。"""
    problems = colour_problems("%s, the block %r" % (label, first["name"]), first, tolerance)
    problems += colour_problems("%s, the block %r" % (label, second["name"]), second, tolerance)
    if (first["uv"][0] < 0.5) == (second["uv"][0] < 0.5):
        problems.append("%s: %r takes uv.x %.3f and %r takes uv.x %.3f, which are the same half of the sphere map:"
                        " this judgement needs two blocks that read two different regions"
                        % (label, first["name"], first["uv"][0], second["name"], second["uv"][0]))
    difference = max(abs(first["seen"][channel] - second["seen"][channel]) for channel in range(3))
    if difference < gap:
        problems.append("%s: %r is %s and %r is %s (at most %d apart, and at least %d is needed): the sphere map did"
                        " not tint the two blocks into two different colours"
                        % (label, first["name"], tuple(first["seen"]), second["name"], tuple(second["seen"]),
                           difference, gap))
    return problems


def brighter_problems(label, added, multiplied, floor=BRIGHTER_FLOOR, tolerance=TOLERANCE):
    """同一个取样点上，加算那块每个通道都比乘算那块亮 floor 以上 -> [问题]。"""
    problems = colour_problems("%s, the block whose sphere mode is add" % label, added, tolerance)
    problems += colour_problems("%s, the block whose sphere mode is multiply" % label, multiplied, tolerance)
    for channel in range(3):
        got = added["seen"][channel] - multiplied["seen"][channel]
        if got < floor:
            problems.append("%s: the channel %d of the added block is %d and the multiplied one is %d (the difference"
                            " is %d where at least %d is needed): the added mode did not put the sphere texel on top"
                            % (label, channel, added["seen"][channel], multiplied["seen"][channel], got, floor))
    return problems


def follows_the_camera_problems(label, before, after, floor=REGION_GAP, tolerance=TOLERANCE):
    """绕行之后同一块的取样点换了、颜色跟着换，而两边的读数各等于自己那一格 -> [问题]。"""
    problems = colour_problems("%s, before the camera orbited" % label, before, tolerance)
    problems += colour_problems("%s, after the camera orbited" % label, after, tolerance)
    moved = max(abs(after["seen"][channel] - before["seen"][channel]) for channel in range(3))
    if moved < floor:
        problems.append("%s: the block is %s before the orbit and %s after it (at most %d apart, at least %d is"
                        " needed): the sphere sample did not follow the camera, so the view-space normal is not what"
                        " decides where it samples" % (label, tuple(before["seen"]), tuple(after["seen"]), moved, floor))
    return problems


def no_sphere_problems(label, seen, control, tolerance=TOLERANCE):
    """subtexture 那块与没有球面的对照块逐通道相同 -> [问题]。"""
    worst = max(abs(seen[channel] - control[channel]) for channel in range(3))
    if worst <= tolerance:
        return []
    return ["%s: the block whose material declares the subtexture sphere mode is %s and the control block without a"
            " sphere map is %s (the worst channel is %d away, allowed %d): the subtexture mode is not drawn as"
            " 'no sphere map'" % (label, tuple(seen), tuple(control), worst, tolerance)]


def subtexture_log_problems(label, text, expected_count, want=1):
    """恰好一条带条数的 subtexture 说明，条数等于这一帧声明 subtexture 的材质个数 -> [问题]。"""
    lines = [line.strip() for line in str(text or "").splitlines()
             if line.strip().startswith("[WARN]") and SUBSTEXTURE_NEEDLE in line.strip().lower()]
    if len(lines) != want:
        return ["%s: the answer carries %d [WARN] line(s) about the subtexture sphere mode where this frame has to"
                " carry %d (they are %s)" % (label, len(lines), want, fold(" / ".join(lines), 500) or "none at all")]
    line = lines[0]
    problems = []
    found = SUBSTEXTURE_COUNT.search(line)
    if not found:
        problems.append("%s: the line %r carries no count at all: a reader cannot tell how many materials of this"
                        " frame declared it" % (label, line))
    elif int(found.group(1)) != expected_count:
        problems.append("%s: the line %r says %s material(s) and this frame has %d whose sphere slot names the"
                        " subtexture mode" % (label, line, found.group(1), expected_count))
    return problems


def alpha_sphere_problems(label, picture, rect, reading, minimum=MIN_DRAWN_PIXELS, tolerance=TOLERANCE):
    """球面图 alpha=0 的那一块既没被丢掉（够满）、颜色也等于 RGB 乘算的结果 -> [问题]。"""
    drawn = drawn_pixels(picture, rect)
    problems = colour_problems(label, reading, tolerance)
    if drawn < minimum:
        problems.append("%s: only %d pixel(s) of the block whose sphere map is transparent are not the background"
                        " (at least %d are expected): the sphere map's alpha went into a test it does not belong to"
                        % (label, drawn, minimum))
    return problems


def orbit_turn_problems(answer, quarter_turn=QUARTER_TURN):
    """绕行那一条答案说相机真的绕过了四分之一圈、pitch 没动 -> (转过多少, [问题])。"""
    found = ORBIT_YAW.search(str((answer or {}).get("text") or ""))
    if not found:
        return None, ["the orbit answered no yaw at all, so 'the camera went round about a quarter turn' cannot be"
                      " read: %s" % fold(json.dumps(answer), 600)]
    before, after = float(found.group(1)), float(found.group(2))
    problems = []
    if abs(after - before) < quarter_turn:
        problems.append("the orbit moved the yaw from %s to %s (less than the %s this judgement needs): the second"
                        " view would be the first one again" % (before, after, quarter_turn))
    pitch = ORBIT_PITCH.search(str((answer or {}).get("text") or ""))
    if pitch is None:
        problems.append("the orbit answered no pitch at all, so 'the camera only turned about y' cannot be read")
    elif abs(float(pitch.group(2)) - float(pitch.group(1))) > 1e-4:
        problems.append("the orbit moved the pitch from %s to %s: this judgement assumes the up axis stayed put"
                        % (pitch.group(1), pitch.group(2)))
    return after - before, problems


def translation_only(view):
    """产品自报的 view 是不是只有平移（三行三列是恒等）-> bool。"""
    for row in range(3):
        for column in range(3):
            if abs(view[row * 4 + column] - (1.0 if row == column else 0.0)) > 1e-6:
                return False
    return True


def read_the_camera(size):
    """产品自报的相机：命令行程序那一路的视口读数（它不链 Qt，一个窗口都不起）。"""
    path = os.path.join(case_dir("camera"), "the-camera.json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "viewport_dump", "--model", fixture(FIXTURE), "--motion",
                           fixture(MOTION, ".vmd"), "--frame", "0", "--start", "0",
                           "--viewport-size", "%dx%d" % size, "--print-vertices", "0", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    blob = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the camera reading did not come out: rc=%r, %s" % (proc.returncode, fold(blob, 900)))
    with open(path, "r", encoding="utf-8") as handle:
        document = json.load(handle)
    camera = document.get("camera") or {}
    if not camera.get("eye"):
        raise AssertionError("the camera reading names no eye at all: %s" % fold(json.dumps(camera), 400))
    return {"view": document["view"], "projection": document["projection"], "eye": camera["eye"],
            "sha": document.get("camera_matrix_sha256") or "", "blob": blob}


def cli_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if not os.path.isfile(explicit):
            raise AssertionError("$%s was given explicitly but it is not a file: %s" % (CLI_ENV, explicit))
        return explicit
    path = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(path):
        raise AssertionError("%s is not there: the program that reports this camera is the product of"
                             " mise run build (a missing criterion is red, not a skip)" % path)
    return path


# ---------------------------------------------------------------- 判据

class TheSphereMapsTest(unittest.TestCase):
    """一个窗口、一个会话：绕行之前一张 gpu 图，绕行之后一张。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.asset = read_the_sample(fixture(FIXTURE))
        cls.map_rows = sphere_map_rows()
        cls.ramp = [value / 255.0 for value in
                    lighting.ramp_value_at(rows_of(RAMP_WIDTH, RAMP_ROWS,
                                                   lambda _x, _y: (RAMP_LEVEL, RAMP_LEVEL, RAMP_LEVEL)), 0.5)]
        cls.port = Port(label="t169-sphere", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        model = copy_the_sample("the-sample")
        write_the_textures("the-sample")
        loaded = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                            "mmdm.invoke_operator('open_motion', path=%r)\n"
                            "mmdm.invoke_operator('set_frame', frame=0)\n"
                            % (model, fixture(MOTION, ".vmd")))
        if not (loaded or {}).get("ok"):
            raise AssertionError("the sample never got loaded, so every arm below spins on nothing: %s"
                                 % fold(json.dumps(loaded)))
        #   三个叠加层开关关掉：画面里除了模型就只剩背景，每一块的读数才说得清。
        turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so every picture below would"
                                 " carry the grid and the axes: %s" % fold(json.dumps(turned), 700))
        cls.before = cls.render("before-the-orbit.png")
        size = picture_size_of(cls.before["answer"])
        if size is None:
            raise AssertionError("the answer names no picture size, so the camera cannot be taken at the same"
                                 " aspect: %s" % fold(json.dumps(cls.before["answer"]), 700))
        cls.size = size
        cls.camera = read_the_camera(size)
        cls.matrix = mat_mul(cls.camera["projection"], cls.camera["view"])
        #   第二份拷贝多声明一个 subtexture：日志里的条数跟着这一帧的材质个数走，不是一个常数。
        cls.second_sample = read_the_sample(copy_the_sample_with_a_second_subtexture("two-subtexture", cls.asset))
        write_the_textures("two-subtexture")
        cls.reload(os.path.join(case_dir("two-subtexture"), FIXTURE + ".pmx"))
        cls.two_subtexture = cls.render("two-subtexture", "the-sample")
        cls.reload(model)
        cls.orbit = cls.op("move_camera", {"gesture": "orbit", "dx": ORBIT, "dy": "0"})
        cls.after = cls.render("after-the-orbit.png")

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def op(cls, name, params):
        return cls.port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                                  "params": dict(params)})

    @classmethod
    def render(cls, name, case="the-sample"):
        path = os.path.join(case_dir(case), name)
        if os.path.isfile(path):
            os.remove(path)
        return {"answer": cls.op("render_frame", {"output": path, "device": GPU}), "path": path}

    @classmethod
    def reload(cls, model):
        loaded = cls.script("mmdm.invoke_operator('open_model', path=%r)" % model)
        if not (loaded or {}).get("ok"):
            raise AssertionError("the sample %r never got loaded again: %s" % (model, fold(json.dumps(loaded))))

    def picture(self, arm):
        case = {"before": self.before, "after": self.after, "two-subtexture": self.two_subtexture}[arm]
        answer, path = case["answer"], case["path"]
        self.assertEqual((answer or {}).get("exit_code"), 0,
                         "the %s arm did not draw at all: %s" % (arm, fold(json.dumps(answer), 700)))
        self.assertEqual(renderer_of(answer), GPU,
                         "the %s arm did not report gpu as the renderer that drew it, so what it wrote is the cpu"
                         " arm's grey model: %s" % (arm, fold(json.dumps(answer), 700)))
        self.assertTrue(os.path.isfile(path), "%s is not on disk: the %s arm wrote no picture" % (path, arm))
        return png_pixels(path)

    def rect(self, name):
        return block_rect(self.matrix, material_named(self.asset, name)["faces"][0], self.size)

    def seen(self, arm, name, rect=None):
        rect = self.rect(name) if rect is None else rect
        return tuple(patch_colour(self.picture(arm), rect, 0.5, 0.5, half=PATCH_HALF))

    def readings(self, arm, name, view, y_signs=(1.0, -1.0), rect=None):
        """这一块的那几份读数（每个 y 符号一份）：量到的颜色与判据算出的那一格。"""
        material = material_named(self.asset, name)
        face = material["faces"][0]
        seen = self.seen(arm, name, rect)
        return {sign: dict(expected_reading(material, face, view, self.map_rows, self.ramp, sign), seen=seen, name=name)
                for sign in y_signs}

    def view_before(self):
        return self.camera["view"]

    def the_orbit_turn(self):
        """绕行那一条答案自报的 yaw 差；读不到就红（这一条判据没有它就没有期望值）。"""
        turn, problems = orbit_turn_problems(self.orbit)
        self.assertEqual(problems, [], "\n".join(problems))
        return turn

    # ------------------------------------------------------------ 前提

    def test_00_the_sample_the_camera_and_the_arithmetic_are_the_ones_this_judgement_assumes(self):
        problems = []
        drawn = camera_of(self.before["answer"])
        print("[T169-camera] picture=%dx%d camera_matrix_sha256=%s (the reading's %s) eye=%s"
              % (self.size[0], self.size[1], drawn, self.camera["sha"],
                 tuple(round(value, 3) for value in self.camera["eye"])))
        if not drawn:
            problems.append("the answer of the frame that was drawn names no camera at all, so where each block"
                            " lands cannot be read")
        elif drawn != self.camera["sha"]:
            problems.append("the camera that drew the frame is %s and the one whose matrices were read is %s: two"
                            " different cameras, so every reading below would land somewhere else"
                            % (drawn, self.camera["sha"]))
        if not translation_only(self.view_before()):
            problems.append("the camera's rotation part is not the identity (%s): the judge turns world normals into"
                            " view normals with that matrix, so this reading assumes it is one"
                            % (self.camera["view"],))
        for name in JUDGED:
            material = material_named(self.asset, name)
            rect = self.rect(name)
            print("[T169-face] %s: rect columns %.1f..%.1f rows %.1f..%.1f, normal %s, sphere slot %d mode %d"
                  % (name, rect[0], rect[2], rect[1], rect[3],
                     tuple(round(value, 3) for value in normal_of(material["faces"][0])),
                     material["sphere_texture"], material["sphere_mode"]))
            if rect[0] < 8.0 or rect[1] < 8.0 or rect[2] > self.size[0] - 8.0 or rect[3] > self.size[1] - 8.0:
                problems.append("the material %r lands at columns %.1f..%.1f rows %.1f..%.1f, which does not fit"
                                " inside the %dx%d picture: this sample does not show that block whole"
                                % (name, rect[0], rect[2], rect[1], rect[3], self.size[0], self.size[1]))
            if max(abs(value) for value in material["ambient"] + material["specular"]) > 0.0 or \
                    material["specular_power"] > 0.0:
                problems.append("the material %r carries an ambient colour, a highlight or a power (%s / %s / %s):"
                                " this judgement's formula has no second term"
                                % (name, material["ambient"], material["specular"], material["specular_power"]))
            if any(abs(value - 1.0) > 1e-6 for value in self.ramp):
                problems.append("the ramp this sample names is not flat white (%s): the judge's formula reads it as"
                                " one scalar" % (self.ramp,))
        problems += self.premise_of_the_two_halves()
        problems += self.premise_of_the_orbit()
        problems += self.premise_of_no_overlap()
        self.assertEqual(problems, [], "\n".join(problems))

    def premise_of_the_two_halves(self):
        """两块乘算方块的取样点一个在左半、一个在右半，而且都离边界够远。"""
        problems = []
        readings = {}
        for name in (MULTIPLY_B, MULTIPLY_A):
            readings[name] = self.readings("before", name, self.view_before())[1.0]
        left = readings[MULTIPLY_B]["uv"][0]
        right = readings[MULTIPLY_A]["uv"][0]
        print("[T169-premise-halves] %r samples uv.x %.3f (view normal %s), %r samples uv.x %.3f (view normal %s);"
              " the map at those two columns is %s and %s"
              % (MULTIPLY_B, left, tuple(round(value, 3) for value in readings[MULTIPLY_B]["view_normal"]),
                 MULTIPLY_A, right, tuple(round(value, 3) for value in readings[MULTIPLY_A]["view_normal"]),
                 tuple(round(value, 1) for value in readings[MULTIPLY_B]["texel"]),
                 tuple(round(value, 1) for value in readings[MULTIPLY_A]["texel"])))
        for name, uv in ((MULTIPLY_B, left), (MULTIPLY_A, right)):
            if not (UV_MARGIN <= uv <= 1.0 - UV_MARGIN):
                problems.append("%r samples uv.x %.3f, which sits on the wrap edge of the sphere map: the linear"
                                " filter would mix the two ends and no colour could be compared" % (name, uv))
            if abs(uv - 0.5) < UV_MARGIN:
                problems.append("%r samples uv.x %.3f, within %.2f of the half boundary of the sphere map: the"
                                " linear filter would mix the two halves there" % (name, uv, UV_MARGIN))
        if (left < 0.5) == (right < 0.5):
            problems.append("both multiply blocks sample the same half of the sphere map (%s / %s): the sample does"
                            " not carry two regions for this pair" % (left, right))
        texels = [readings[MULTIPLY_B]["texel"], readings[MULTIPLY_A]["texel"]]
        if not (texels[0][0] > 1.5 * texels[0][2] and texels[1][2] > 1.5 * texels[1][0]):
            problems.append("the two regions are not dominated by two different channels (%s / %s): the picture could"
                            " not tell them apart"
                            % (tuple(round(value, 1) for value in texels[0]),
                               tuple(round(value, 1) for value in texels[1])))
        return problems

    def premise_of_the_orbit(self):
        """绕行真的转过约 90 度、pitch 没动，而且枢轴上那块方块在画面上不动。"""
        turn, problems = orbit_turn_problems(self.orbit)
        rect = self.rect(MULTIPLY_A)
        centre = ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0)
        print("[T169-premise-orbit] the orbit turned the yaw by %s radians; the block %r sits at columns %.1f..%.1f"
              " rows %.1f..%.1f (centre %.1f, %.1f of a %dx%d picture), so the same rectangle is read before and"
              " after" % (turn if turn is not None else "no", MULTIPLY_A, rect[0], rect[2], rect[1], rect[3],
                          centre[0], centre[1], self.size[0], self.size[1]))
        if abs(centre[0] - self.size[0] / 2.0) > CENTRE_SLACK or abs(centre[1] - self.size[1] / 2.0) > CENTRE_SLACK:
            problems.append("the block %r is not on the camera's pivot (its centre is %.1f, %.1f of a %dx%d picture):"
                            " the same rectangle cannot be read in the orbited view"
                            % (MULTIPLY_A, centre[0], centre[1], self.size[0], self.size[1]))
        front_sha = camera_of(self.before["answer"])
        back_sha = camera_of(self.after["answer"])
        print("[T169-orbit] camera %s -> %s (gesture=orbit dx=%s dy=0)"
              % (front_sha[:12], back_sha[:12], ORBIT))
        if back_sha and front_sha and back_sha == front_sha:
            problems.append("the orbited frame was drawn by the same camera as the first one (%s): the two pictures"
                            " are one view, and the sphere sample could not have followed anything" % back_sha)
        return problems

    def premise_of_no_overlap(self):
        """判的那几块在画面上互不重叠：一个补丁的读数只属于一块。"""
        problems = []
        rects = [(name, self.rect(name)) for name in JUDGED]
        for first in range(len(rects)):
            for second in range(first + 1, len(rects)):
                left, right = rects[first], rects[second]
                if left[1][2] <= right[1][0] or right[1][2] <= left[1][0] or left[1][3] <= right[1][1] or \
                        right[1][3] <= left[1][1]:
                    continue
                problems.append("the blocks %r and %r overlap on the picture (columns %.1f..%.1f / %.1f..%.1f, rows"
                                " %.1f..%.1f / %.1f..%.1f): a patch of one would carry the other"
                                % (left[0], right[0], left[1][0], left[1][2], right[1][0], right[1][2], left[1][1],
                                   left[1][3], right[1][1], right[1][3]))
        return problems

    # ------------------------------------------------------------ 一、乘算

    def test_01_the_two_multiply_blocks_take_the_two_halves_of_the_sphere_map(self):
        blocks = [(name, self.readings("before", name, self.view_before())) for name in (MULTIPLY_B, MULTIPLY_A)]
        sign, problems = the_sign_that_explains("the two multiplied blocks", blocks)
        print("[T169-multiply] the y sign %s explains both blocks (this sample cannot tell the two signs apart: every"
              " normal lies in the horizontal plane, so uv.y is 0.5)"
              % ("%+.0f" % sign if sign is not None else "none"))
        if sign is not None:
            problems += multiply_problems("the two multiplied blocks", blocks[0][1][sign], blocks[1][1][sign])
            print("[T169-multiply-readings] %s uv=(%.3f, %.3f) texel=%s seen=%s wanted=%s | %s uv=(%.3f, %.3f)"
                  " texel=%s seen=%s wanted=%s"
                  % (MULTIPLY_B, blocks[0][1][sign]["uv"][0], blocks[0][1][sign]["uv"][1],
                     tuple(round(value, 1) for value in blocks[0][1][sign]["texel"]),
                     tuple(blocks[0][1][sign]["seen"]), tuple(blocks[0][1][sign]["wanted"]),
                     MULTIPLY_A, blocks[1][1][sign]["uv"][0], blocks[1][1][sign]["uv"][1],
                     tuple(round(value, 1) for value in blocks[1][1][sign]["texel"]),
                     tuple(blocks[1][1][sign]["seen"]), tuple(blocks[1][1][sign]["wanted"])))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 二、加算比乘算亮

    def test_02_the_added_block_is_brighter_than_the_multiplied_one_at_the_same_sample(self):
        added = self.readings("before", ADD, self.view_before())[1.0]
        multiplied = self.readings("before", MULTIPLY_A, self.view_before())[1.0]
        print("[T169-add] at uv (%.3f, %.3f) the added block is %s and the multiplied one is %s (both sample the same"
              " texel %s of the same map)"
              % (added["uv"][0], added["uv"][1], tuple(added["seen"]), tuple(multiplied["seen"]),
                 tuple(round(value, 1) for value in added["texel"])))
        problems = brighter_problems("the two blocks of the added and the multiplied mode", added, multiplied)
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 三、贴着屏幕

    def test_03_the_sample_follows_the_camera_and_not_the_model(self):
        turn = self.the_orbit_turn()
        rect = self.rect(MULTIPLY_A)
        material = material_named(self.asset, MULTIPLY_A)
        face = material["faces"][0]
        normal = normal_of(face)
        before = dict(self.readings("before", MULTIPLY_A, self.view_before())[1.0])
        turned = turned_about_y(normal, turn)
        expected = reading_at_uv(material, sphere_uv(turned, 1.0), self.map_rows, self.ramp)
        after = dict(expected, seen=self.seen("after", MULTIPLY_A, rect), view_normal=turned, name=MULTIPLY_A)
        print("[T169-follows-the-camera] the normal in the asset is %s both times (not one byte of the PMX moved);"
              " the view normal goes %s -> %s and uv.x %.3f -> %.3f: the block is %s before the orbit and %s after it"
              " (wanted %s / %s)"
              % (tuple(round(value, 3) for value in normal),
                 tuple(round(value, 3) for value in before["view_normal"]),
                 tuple(round(value, 3) for value in turned), before["uv"][0], after["uv"][0],
                 tuple(before["seen"]), tuple(after["seen"]), tuple(before["wanted"]), tuple(after["wanted"])))
        problems = follows_the_camera_problems("the block %r across a 90 degree orbit" % MULTIPLY_A, before, after)
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 四、subtexture 按无球面画

    def test_04_the_subtexture_block_is_drawn_without_a_sphere_map_and_counted_once(self):
        mapped = self.readings("before", SUBTEXTURE, self.view_before())[1.0]
        control = self.readings("before", PLAIN, self.view_before())[1.0]
        text = str(self.before["answer"].get("text") or "")
        expected_count = len([material for material in self.asset["materials"]
                              if material["sphere_mode"] == SUBTEXTURE_MODE])
        print("[T169-subtexture] %r (sphere mode %d) is %s and the control %r without a sphere map is %s; this asset"
              " declares the subtexture mode on %d material(s); the answer's lines: %s"
              % (SUBTEXTURE, material_named(self.asset, SUBTEXTURE)["sphere_mode"], tuple(mapped["seen"]), PLAIN,
                 tuple(control["seen"]), expected_count,
                 fold(" / ".join(line for line in text.splitlines() if "sphere" in line.lower()), 400)))
        problems = no_sphere_problems("the block whose material declares the subtexture sphere mode", mapped["seen"],
                                      control["seen"])
        problems += colour_problems("the control block without a sphere map", control)
        problems += subtexture_log_problems("the frame drawn from the sample", text, expected_count)
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 四之二、条数跟着这一帧

    def test_06_the_count_in_the_subtexture_line_follows_the_materials_of_that_frame(self):
        text = str(self.two_subtexture["answer"].get("text") or "")
        expected_count = len([material for material in self.second_sample["materials"]
                              if material["sphere_mode"] == SUBTEXTURE_MODE])
        authored_count = len([material for material in self.asset["materials"]
                              if material["sphere_mode"] == SUBTEXTURE_MODE])
        plain = self.readings("two-subtexture", PLAIN, self.view_before())[1.0]
        mapped = self.readings("two-subtexture", SUBTEXTURE, self.view_before())[1.0]
        print("[T169-subtexture-count] the authored sample declares the mode on %d material(s), the copy on %d; the"
              " copy's lines: %s; the block that carries only the declaration is %s (wanted %s)"
              % (authored_count, expected_count,
                 fold(" / ".join(line for line in text.splitlines() if "subtexture" in line.lower()), 400),
                 tuple(plain["seen"]), tuple(plain["wanted"])))
        problems = subtexture_log_problems("the frame drawn from the copy with a second declaration", text,
                                          expected_count)
        if expected_count <= authored_count:
            problems.append("the copy declares the mode on %d material(s) and the authored sample on %d: this"
                            " judgement needs a frame where the count could have been the other number"
                            % (expected_count, authored_count))
        problems += colour_problems("the block that carries only the declaration, without a sphere map", plain)
        problems += no_sphere_problems("the two blocks that declare the subtexture mode", mapped["seen"],
                                       plain["seen"])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 五、球面的 alpha 不参与

    def test_05_the_sphere_maps_alpha_neither_drops_the_block_nor_weights_it(self):
        reading = self.readings("before", ALPHA, self.view_before())[1.0]
        print("[T169-alpha] %r samples uv (%.3f, %.3f) of a map whose every pixel has alpha 0: it is %s, wanted %s"
              % (ALPHA, reading["uv"][0], reading["uv"][1], tuple(reading["seen"]), tuple(reading["wanted"])))
        problems = alpha_sphere_problems("the block whose sphere map is transparent", self.picture("before"),
                                         self.rect(ALPHA), reading)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证（不需要窗口）：把坏读数喂进上面那同一个判定函数，它们必须红并点名。"""

    MAP_PIXEL = {"seen": (40, 60, 100), "wanted": (40, 60, 100), "uv": (0.854, 0.5),
                 "texel": (79.0, 120.0, 200.0), "view_normal": (0.707, 0.0, 0.707), "name": MULTIPLY_A}
    OTHER_PIXEL = {"seen": (105, 60, 35), "wanted": (105, 60, 35), "uv": (0.2, 0.5),
                   "texel": (210.0, 120.0, 70.0), "view_normal": (-0.6, 0.0, -0.8), "name": MULTIPLY_B}
    LINE = ("[WARN] render: 1 material(s) declare the subtexture sphere mode, whose arithmetic differs between"
            " implementations; this frame draws them without a sphere map")

    def test_two_blocks_that_take_one_region_turn_the_multiply_criterion_red(self):
        self.assertEqual(multiply_problems("the control arm", self.MAP_PIXEL, self.OTHER_PIXEL), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        same = dict(self.OTHER_PIXEL)
        same["seen"] = self.MAP_PIXEL["seen"]
        same["wanted"] = self.MAP_PIXEL["wanted"]
        same["uv"] = self.MAP_PIXEL["uv"]
        problems = multiply_problems("a doctored frame", self.MAP_PIXEL, same)
        self.assertTrue(problems, "two blocks that took the same region of the sphere map went green: the criterion"
                                  " would then only judge 'a sphere colour appeared'")
        self.assertIn("same half", "\n".join(problems))
        print("[T169-reverse-region] %s" % problems[0].replace("\n", " "))

    def test_an_added_block_that_is_not_brighter_turns_the_add_criterion_red(self):
        added = dict(self.OTHER_PIXEL, seen=(60, 60, 60), wanted=(60, 60, 60))
        multiplied = dict(self.OTHER_PIXEL, seen=(40, 60, 100), wanted=(40, 60, 100))
        problems = brighter_problems("a doctored frame", added, multiplied)
        self.assertTrue(problems, "an added block that is not brighter than the multiplied one went green")
        self.assertIn("did not put the sphere texel on top", "\n".join(problems))
        print("[T169-reverse-add] %s" % problems[0].replace("\n", " "))

    def test_a_block_that_does_not_change_when_the_camera_orbits_turns_it_red(self):
        self.assertEqual(follows_the_camera_problems("the control arm", self.MAP_PIXEL, self.OTHER_PIXEL), [],
                         "the control arm is red to begin with")
        problems = follows_the_camera_problems("a doctored frame", self.MAP_PIXEL, dict(self.MAP_PIXEL))
        self.assertTrue(problems, "a block whose colour did not change when the camera orbited 90 degrees went"
                                  " green: the criterion would not tell a view-space sample from a model-space one")
        self.assertIn("did not follow the camera", "\n".join(problems))
        print("[T169-reverse-unchanged] %s" % problems[0].replace("\n", " "))

    def test_a_subtexture_block_that_differs_from_the_control_turns_it_red(self):
        self.assertEqual(no_sphere_problems("the control arm", (153, 128, 102), (153, 128, 102)), [],
                         "the control arm is red to begin with")
        problems = no_sphere_problems("a doctored frame", (40, 60, 100), (153, 128, 102))
        self.assertTrue(problems, "a block whose material declares the subtexture mode but was drawn with a sphere"
                                  " map went green")
        print("[T169-reverse-subtexture] %s" % problems[0].replace("\n", " "))

    def test_a_missing_a_repeated_or_a_miscounted_subtexture_line_turns_the_log_criterion_red(self):
        self.assertEqual(subtexture_log_problems("the control arm", self.LINE, 1), [],
                         "the control arm is red to begin with")
        problems = subtexture_log_problems("a frame with no line at all", "[INFO] nothing about spheres", 1)
        self.assertTrue(problems, "a frame with no subtexture line went green")
        self.assertIn("0 [WARN] line(s)", "\n".join(problems))
        print("[T169-reverse-line-missing] %s" % problems[0])
        problems = subtexture_log_problems("a frame that says it twice", self.LINE + "\n" + self.LINE, 1)
        self.assertTrue(problems, "a frame that carries the same subtexture line twice went green")
        self.assertIn("2 [WARN] line(s)", "\n".join(problems))
        print("[T169-reverse-line-twice] %s" % problems[0])
        problems = subtexture_log_problems("a frame whose count is wrong", self.LINE, 2)
        self.assertTrue(problems, "a line whose count is not this frame's went green: the number is the reading")
        self.assertIn("says 1 material(s)", "\n".join(problems))
        print("[T169-reverse-line-count] %s" % problems[0])

    def test_a_transparent_sphere_map_that_dropped_its_block_or_weighted_it_turns_the_alpha_criterion_red(self):
        blank = (64, 64, 4, bytes(BACKGROUND + (255,)) * (64 * 64))
        wanting = {"seen": (40, 60, 100), "wanted": (40, 60, 100), "uv": (0.854, 0.5),
                   "texel": (79.0, 120.0, 200.0), "view_normal": (0.707, 0.0, 0.707)}
        problems = alpha_sphere_problems("a frame whose transparent sphere map dropped the block", blank,
                                         (0, 0, 64, 64), wanting, minimum=200)
        self.assertTrue(problems, "a block that the sphere map's alpha dropped went green")
        self.assertIn("0 pixel(s)", "\n".join(problems))
        print("[T169-reverse-alpha-dropped] %s" % problems[0].replace("\n", " "))
        filled = (64, 64, 4, bytes((40, 60, 100, 255)) * (64 * 64))
        blended = dict(wanting, seen=(26, 32, 47))
        problems = alpha_sphere_problems("a frame whose transparent sphere map weighted the colour", filled,
                                         (0, 0, 64, 64), blended, minimum=200)
        self.assertTrue(problems, "a block whose colour was blended by the sphere map's alpha went green")
        self.assertIn("the worst channel", "\n".join(problems))
        print("[T169-reverse-alpha-weighted] %s" % problems[0].replace("\n", " "))


if __name__ == "__main__":
    unittest.main(verbosity=2)
