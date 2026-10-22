#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: toon ramp 与高光只有 gpu 采、只有 gpu 算（这一版有没有 gpu 是链接期事实），而它的结局只在
#   一台真窗口画出来的像素上：离屏窗口建不出图形后端，一个像素都没有。一个窗口、一个会话，两份拷贝各画一张。
"""gpu 按每材质一张 toon ramp 把明暗分成层次，共享 ramp 缺资产时用程序生成的渐变并留一条带条数的日志，高光在世界空间的方向光下可见。

判的是外部行为：控制端口那两条答案（退出码、答案里那行日志）与盘上那两张 PNG 的像素。期望值来自判据
自己造的 ramp 字节与 PMX 字节：材质色、环境色、高光与幂、法线与方块的位置都从那份 PMX 读，ramp 的每一档
是判据自己写进贴图的，相机 eye 是产品自报的那一台（命令行程序的视口读数，与画这张图的相机逐字同一个
camera_matrix_sha256）。不与存盘基线比。

样机：七块互不重叠的 3x3 方块，一份材质覆盖其中两块（一支法线朝相机、一支偏开 80 度），一份材质覆盖
另一对（一支法线就是默认相机与那盏灯的半程向量、另一支与它同一个 N·L 但离它 64 度），两块法线相同而各挂
一张对比度明显不同的 ramp，一块内建 toon 编号。两份拷贝：一份照资产里写的画；另一份把其中一份材质的
toon 换成内建编号，于是这一帧用到替代的材质从一块变两块。

射程：
ramp 的取样坐标是 0.5 - 0.5·N·L（正对灯的表面取到 v = 0，ramp 的亮端在那里）。

一、明暗分层那一条判的是"同一个材质的两块各自取到它那张 ramp 在它自己的取样坐标上该取的值，而且两个值不
    同"：不是"两块看起来不一样"（偏开 80 度那支法线本来就会被光照压暗，所以那一条只认 ramp 的刻度）。
二、每材质那一条判的是"两块法线相同、只有 ramp 不同，各自的亮度等于各自那张 ramp 在那个坐标上的值"：
    它判的是 ramp 逐材质，不是"两个材质颜色不同"（两块材质的 diffuse 在资产里是同一个数）。
三、共享 ramp 那一条判的是"没挂文件的那一格仍然画成它自己的材质色乘一条渐变"（不是黑的、不是标记色、
    而且等于材质色乘某个标量），以及这一帧恰好一条日志、日志里的条数等于资产里内建 toon 的材质个数
    （两份拷贝各判一次：1 与 2）。
四、高光那一条判的是"法线与半程向量对齐的那一块比同一个 N·L、离半程向量 64 度的那一块亮"：单次曝光、
    同一个材质，两块之间唯一的差别就是高光那一项的幂，门槛写在这里（两边亮度之和至少差 60）。
它不判：幂次的取值是否正确（"高光在 authored 那个法线上可见"≠"幂次对了"）、ramp 上那一格与 MMD 的成图
差多少（判的是落进哪一档）、共享 ramp 那条渐变的形状、球面与轮廓、cpu 那一份（它不看材质段）。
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
    scaled_fit,
)

import toon_lighting_support as lighting  # noqa: E402
import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "toon-ramps"
MOTION = "toon-ramps"
TMP = tmp_root.tmp_dir("t168-toon-and-specular")
CLI_ENV = "MMDM_CLI_EXE"

GPU = "gpu"

#: 样机里那几份材质（资产里写的名字）。
SHARED = "toon-ramp-c"
STEEP = "toon-ramp-a"
FLAT = "toon-ramp-b"
SPECULAR = "specular-lit"
COMMON = "common-toon"
#: 那份把 toon 槽位换成内建编号的拷贝动的是这一份材质。
FLIPPED = STEEP
FLIPPED_COMMON_TOON = 3

#: PMX 里写的三条相对路径：判据把 ramp 的字节写到拷贝旁边的这几格。
RAMP_C = "tex/toon-ramps/ramp-c.tga"
RAMP_A = "tex/toon-ramps/ramp-a.tga"
RAMP_B = "tex/toon-ramps/ramp-b.tga"
#: 每一张 ramp 的三档（自上而下 = v 从 0 到 1），每档 RAMP_BAND_ROWS 行。三档是因为取样的那几个
#: v 落在 0.27 与 0.46 附近：档数再多或再少，两块就落进同一档或者落在档的边界上。
RAMP_C_BANDS = (60, 220, 240)
RAMP_A_BANDS = (240, 60, 40)
RAMP_B_BANDS = (170, 120, 40)
RAMP_BAND_ROWS = 16
RAMP_WIDTH = 8
#: 取样点离档位边界至少要留这么多行：判据读的是线性过滤之后那一格，落在边界上就不再是某一档。
RAMP_EDGE_MARGIN = 2.0

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一格读数取的是这一块正中那一小片的中位色。
PATCH_HALF = 3
#: 一个通道的期望值：8 位量化与浮点之间的余量。
TOLERANCE = 5
#: 同一个材质的两块取到的 ramp 值至少要差这么多（8 位，任一通道）。
LAYER_GAP = 20
#: 高光那一对：两块亮度之和（三通道相加）至少差这么多。
SPECULAR_GAP = 60
#: 一块的像素至少这么多才判"画得出来"。
MIN_DRAWN_PIXELS = 400
#: "画得出来"的那个方块：每个通道都得高过它才不算黑。
MIN_LIVE_LEVEL = 8

QUOTED_FIELD = re.compile(r'([a-z_]+)="([^"]*)"')
CAMERA_SHA = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")
#: 替代那条日志里的条数。
SUBSTITUTE_COUNT = re.compile(r"(\d+)\s+material")
#: 替代那条日志要说清的两件事：它是内建编号（盘上没有文件）、这一帧用的是生成的渐变。
SUBSTITUTE_NEEDLES = ("built-in", "not a file")
GENERATED_NEEDLES = ("generated ramp",)


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------- 样机的字节

def read_the_sample(path):
    """PMX 的字节：每一块材质的字段与它的索引区间、每支顶点、每一块材质占的那几张面。

    "面"是按索引连起来的那些三角形（索引区间内共享顶点者算同一张），于是一份材质覆盖两块方块时它是两张面。
    """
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
        _diffuse_texture, off = read_nullable_index(data, off, texture_index_size)
        _sphere_texture, off = read_nullable_index(data, off, texture_index_size)
        off += 1
        common_toon_offset = off
        common_toon = data[off]
        off += 1
        toon_offset = off
        if common_toon:
            toon_texture = data[off]
            off += 1
        else:
            toon_texture, off = read_nullable_index(data, off, texture_index_size)
        _memo, off = read_text(data, off, encoding)
        count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        faces = faces_of(indices[at:at + count])
        materials.append({
            "name": name,
            "index_count": count,
            "diffuse": [float(value) for value in diffuse],
            "ambient": [float(value) for value in ambient],
            "specular": [float(value) for value in specular],
            "specular_power": float(specular_power),
            "toon_texture": toon_texture,
            "toon_is_shared": bool(common_toon),
            "common_toon_offset": common_toon_offset,
            "toon_offset": toon_offset,
            "faces": [{"vertices": [vertices[slot] for slot in face]} for face in faces],
        })
        at += count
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


def copy_the_sample_with_two_shared_toons(case, sample):
    """拷一份 PMX，把某一份材质的 toon 槽位换成内建编号（那一格是 0..9 的数，盘上没有文件）。"""
    material = material_named(sample, FLIPPED)
    with open(fixture(FIXTURE), "rb") as handle:
        data = bytearray(handle.read())
    data[material["common_toon_offset"]] = 1
    data[material["toon_offset"]] = FLIPPED_COMMON_TOON
    path = os.path.join(case_dir(case), FIXTURE + ".pmx")
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def ramp_rows(bands):
    """一张 ramp 的自上而下各行：每一档 RAMP_BAND_ROWS 行同一个灰，宽度是 RAMP_WIDTH。"""
    rows = []
    for band in range(len(bands)):
        colour = (bands[band], bands[band], bands[band])
        for _row in range(RAMP_BAND_ROWS):
            rows.append([colour] * RAMP_WIDTH)
    return rows


def tga_bytes(rows):
    """24 位未压缩 tga：文件里第一行是最下面那一行（TGA 的缺省原点），解码时翻回自上而下。"""
    height = len(rows)
    width = len(rows[0])
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, width, height, 24, 0)
    body = bytearray()
    for index in reversed(range(height)):
        for red, green, blue in rows[index]:
            body += bytes((blue, green, red))
    return header + bytes(body)


def write_the_ramps(case):
    for relative, bands in ((RAMP_A, RAMP_A_BANDS), (RAMP_B, RAMP_B_BANDS), (RAMP_C, RAMP_C_BANDS)):
        path = os.path.join(case_dir(case), *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(tga_bytes(ramp_rows(bands)))


def material_named(sample, name):
    for material in sample["materials"]:
        if material["name"] == name:
            return material
    raise AssertionError("the sample has no material named %r (it carries %s)"
                         % (name, [material["name"] for material in sample["materials"]]))


# ---------------------------------------------------------------- 相机与画面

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


def patch_at(picture, rect, fraction_x=0.5, fraction_y=0.5):
    return patch_colour(picture, rect, fraction_x, fraction_y, half=PATCH_HALF)


def drawn_pixels(picture, rect, inset=0.1):
    width, height, channels, data = picture
    left = max(0, int(rect[0] + (rect[2] - rect[0]) * inset))
    right = min(width - 1, int(rect[2] - (rect[2] - rect[0]) * inset))
    top = max(0, int(rect[1] + (rect[3] - rect[1]) * inset))
    bottom = min(height - 1, int(rect[3] - (rect[3] - rect[1]) * inset))
    drawn = 0
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            at = (y * width + x) * channels
            if (data[at], data[at + 1], data[at + 2]) != BACKGROUND:
                drawn += 1
    return drawn


def normal_of(face):
    normals = {tuple(round(value, 6) for value in vertex["normal"]) for vertex in face["vertices"]}
    if len(normals) != 1:
        raise AssertionError("the four corners of this face do not agree on one normal (%s)" % sorted(normals))
    return lighting.normalized(normals.pop())


def centre_of(face):
    positions = [vertex["position"] for vertex in face["vertices"]]
    return tuple(sum(position[axis] for position in positions) / float(len(positions)) for axis in range(3))


def expected_pixel(material, face, camera, ramp_rows, fraction_x=0.5, fraction_y=0.5):
    """这一块按公式该画成什么（ramp 由判据自己读字节、取样坐标由几何与那盏灯算）。"""
    normal = normal_of(face)
    coordinate = lighting.ramp_coordinate(normal)
    ramp = [value / 255.0 for value in lighting.ramp_value_at(ramp_rows, coordinate)]
    world = lighting.world_point(face, fraction_x, fraction_y)
    lit = dict(material)
    lit["ramp"] = ramp
    base = [material["diffuse"][channel] for channel in range(3)]
    return {"v": coordinate, "ndl": lighting.saturate(lighting.dot(normal, lighting.LIGHT_UNIT)), "ramp": ramp,
            "world": world, "pixel": lighting.shade(lit, normal, world, camera["eye"], base)}


# ---------------------------------------------------------------- 判定函数

def brightness(pixel):
    return sum(pixel)


def expected_problems(label, seen, wanted, tolerance=TOLERANCE):
    """画面上量到的颜色是不是公式给的这一格 -> [问题]。"""
    worst = max(abs(seen[channel] - wanted[channel]) for channel in range(3))
    if worst <= tolerance:
        return []
    return ["%s: the block is %s and the toon ramp at its own N.L asks for %s (the worst channel is %d away,"
            " allowed %d)" % (label, tuple(seen), tuple(wanted), worst, tolerance)]


def layer_problems(label, toward, tilted, gap=LAYER_GAP, tolerance=TOLERANCE):
    """同一个材质的两块各自取到它那张 ramp 在两个 N·L 上的值，而且两个值不同 -> [问题]。"""
    problems = []
    difference = max(abs(toward["seen"][channel] - tilted["seen"][channel]) for channel in range(3))
    if difference < gap:
        problems.append("%s: the two blocks of the one material are %s and %s (they differ by %d, and at least"
                        " %d is needed): one material took the same ramp value for two different normals, so the"
                        " shading is not sampled from the ramp at all"
                        % (label, tuple(toward["seen"]), tuple(tilted["seen"]), difference, gap))
    problems += expected_problems("%s, the block whose normal faces the camera (N.L %.3f)" % (label, toward["ndl"]),
                                  toward["seen"], toward["wanted"], tolerance)
    problems += expected_problems("%s, the block whose normal is off by 80 degrees (N.L %.3f)"
                                  % (label, tilted["ndl"]), tilted["seen"], tilted["wanted"], tolerance)
    return problems


def per_material_problems(label, steep, flat, gap=LAYER_GAP, tolerance=TOLERANCE):
    """两块法线相同、各挂一张 ramp：各自的亮度等于各自那张 ramp 的值，而且两者不同 -> [问题]。"""
    problems = []
    problems += expected_problems("%s, the material with the steep ramp" % label, steep["seen"], steep["wanted"],
                                  tolerance)
    problems += expected_problems("%s, the material with the descending ramp" % label, flat["seen"], flat["wanted"],
                                  tolerance)
    difference = abs(brightness(steep["seen"]) - brightness(flat["seen"]))
    if difference < 3 * gap:
        problems.append("%s: the two ramps give %s and %s (brightness %d and %d, allowed apart %d): with the same"
                        " normal and the same material colour the picture cannot tell the two ramps apart"
                        % (label, tuple(steep["seen"]), tuple(flat["seen"]), brightness(steep["seen"]),
                           brightness(flat["seen"]), 3 * gap))
    return problems


def scalar_colour_problems(label, pixel, diffuse, tolerance=0.12):
    """pixel 是不是一个标量乘材质色（于是它不是那个 1x1 标记色、也不是黑）-> [问题]。"""
    problems = []
    if tuple(pixel) == BACKGROUND:
        problems.append("%s: the block is the background %s: nothing of that material reached the picture"
                        % (label, BACKGROUND))
        return problems
    if min(pixel) <= MIN_LIVE_LEVEL:
        problems.append("%s: the block is %s and one of its channels is at or below %d: a material drawn with the"
                        " generated ramp keeps its own colour, it does not come out black"
                        % (label, tuple(pixel), MIN_LIVE_LEVEL))
    fit = scaled_fit(pixel, list(diffuse))
    if fit is None:
        problems.append("%s: the block is %s and the material's colour is %s: too few channels to compare (a"
                        " magenta marker is what a block whose *texture* cannot be decoded looks like)"
                        % (label, tuple(pixel), tuple(diffuse)))
        return problems
    _scale, worst, _used = fit
    if worst > tolerance:
        problems.append("%s: the block is %s and the material's colour is %s (the per-channel scalars differ by"
                        " %.0f%%, allowed %.0f%%): the generated ramp multiplies the material's own colour"
                        % (label, tuple(pixel), tuple(round(value, 3) for value in diffuse), 100.0 * worst,
                           100.0 * tolerance))
    return problems


def substitute_log_problems(label, text, expected_count, want=1):
    """恰好一条带条数的替代说明，条数等于这一帧用到内建 toon 的材质个数 -> [问题]。"""
    lines = [line.strip() for line in str(text or "").splitlines()
             if line.strip().startswith("[WARN]") and "toon" in line.strip().lower()]
    if len(lines) != want:
        return ["%s: the answer carries %d [WARN] line(s) about a toon ramp where this frame has to carry %d"
                " (they are %s)" % (label, len(lines), want, fold(" / ".join(lines), 500) or "none at all")]
    line = lines[0]
    problems = []
    found = SUBSTITUTE_COUNT.search(line)
    if not found:
        problems.append("%s: the line %r carries no count at all: a reader cannot tell how many materials of this"
                        " frame fell back" % (label, line))
    elif int(found.group(1)) != expected_count:
        problems.append("%s: the line %r says %s material(s) and this frame has %d whose toon slot names a"
                        " built-in ramp" % (label, line, found.group(1), expected_count))
    lowered = line.lower()
    if not any(needle in lowered for needle in SUBSTITUTE_NEEDLES):
        problems.append("%s: the line %r does not say the slot names a built-in number that is not a file"
                        % (label, line))
    if not any(needle in lowered for needle in GENERATED_NEEDLES):
        problems.append("%s: the line %r does not say what this frame draws those materials with" % (label, line))
    return problems


def specular_problems(label, aligned, off, gap=SPECULAR_GAP):
    """半程向量上那一块比同一个 N·L、离半程向量 64 度的那一块亮 -> [问题]。"""
    problems = []
    got = brightness(aligned["seen"]) - brightness(off["seen"])
    if got < gap:
        problems.append("%s: the block whose normal is the half vector is %s and the one 64 degrees off it is %s"
                        " (brightness %d and %d, the difference %d is below the %d this judgement needs): the"
                        " highlight either is not there or is not the term that decides this pair"
                        % (label, tuple(aligned["seen"]), tuple(off["seen"]), brightness(aligned["seen"]),
                           brightness(off["seen"]), got, gap))
    return problems


def angle_between(left, right):
    return math.acos(lighting.saturate(lighting.dot(left, right)))


# ---------------------------------------------------------------- 判据

class TheToonRampAndTheSpecularTest(unittest.TestCase):
    """一个窗口、一个会话：两份拷贝各画一张 gpu。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.authored = read_the_sample(fixture(FIXTURE))
        cls.port = Port(label="t168-toon", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.running = {}
        cls.render("as-authored", copy_the_sample("as-authored"))
        cls.render("two-shared", copy_the_sample_with_two_shared_toons("two-shared", cls.authored))
        size = picture_size_of(cls.running["as-authored"]["answer"])
        if size is None:
            raise AssertionError("the answer names no picture size, so the camera cannot be taken at the same"
                                 " aspect: %s" % fold(json.dumps(cls.running["as-authored"]["answer"]), 700))
        cls.size = size
        cls.camera_reading = read_the_camera(size)
        cls.camera = {"eye": cls.camera_reading["eye"],
                      "matrix": mat_mul(cls.camera_reading["projection"], cls.camera_reading["view"])}
        cls.picture = cls.the_picture("as-authored")
        cls.second = cls.the_picture("two-shared")
        cls.second_sample = read_the_sample(os.path.join(case_dir("two-shared"), FIXTURE + ".pmx"))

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
    def render(cls, case, model):
        write_the_ramps(case)
        loaded = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                            "mmdm.invoke_operator('open_motion', path=%r)\n"
                            % (model, fixture(MOTION, ".vmd")))
        if not (loaded or {}).get("ok"):
            raise AssertionError("the sample %r never got loaded, so its arm spins on nothing: %s"
                                 % (case, fold(json.dumps(loaded))))
        if not cls.running:
            #   三个叠加层开关关掉：画面里除了模型就只剩背景，每一块的读数才说得清。
            turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
            if (turned or {}).get("exit_code") != 0:
                raise AssertionError("the three overlay switches could not be turned off, so every picture below"
                                     " would carry the grid and the axes: %s" % fold(json.dumps(turned), 700))
        path = os.path.join(case_dir(case), "the-frame.png")
        if os.path.isfile(path):
            os.remove(path)
        cls.running[case] = {"answer": cls.op("render_frame", {"output": path, "device": GPU}), "path": path}

    @classmethod
    def the_picture(cls, case):
        answer = cls.running[case]["answer"]
        if (answer or {}).get("exit_code") != 0:
            raise AssertionError("the %s arm did not draw at all: %s" % (case, fold(json.dumps(answer), 700)))
        if renderer_of(answer) != GPU:
            raise AssertionError("the %s arm did not report gpu as the renderer that drew it, so what it wrote is"
                                 " the cpu arm's grey model: %s" % (case, fold(json.dumps(answer), 700)))
        path = cls.running[case]["path"]
        if not os.path.isfile(path):
            raise AssertionError("%s is not on disk: the %s arm wrote no picture" % (path, case))
        return png_pixels(path)

    def face_of(self, sample, material, index):
        faces = material_named(sample, material)["faces"]
        if index >= len(faces):
            self.fail("the material %r carries %d face(s) and this judgement needs at least %d"
                      % (material, len(faces), index + 1))
        return faces[index]

    def ramp_rows(self, path):
        return lighting.read_tga_rgb(os.path.join(case_dir("as-authored"), *path.split("/")))

    # ------------------------------------------------------------ 前提

    def test_00_the_sample_puts_two_normals_on_one_material_and_the_camera_is_the_one_that_drew(self):
        problems = []
        drawn = camera_of(self.running["as-authored"]["answer"])
        print("[T168-camera] picture=%dx%d camera_matrix_sha256=%s (the reading's %s) eye=%s"
              % (self.size[0], self.size[1], drawn, self.camera_reading["sha"],
                 tuple(round(value, 3) for value in self.camera["eye"])))
        if not drawn:
            problems.append("the answer of the frame that was drawn names no camera at all, so where each block"
                            " lands cannot be read")
        elif drawn != self.camera_reading["sha"]:
            problems.append("the camera that drew the frame is %s and the one whose eye was read is %s: two"
                            " different cameras, so every reading below would land somewhere else"
                            % (drawn, self.camera_reading["sha"]))
        for name in (SHARED, STEEP, FLAT, SPECULAR, COMMON):
            material = material_named(self.authored, name)
            for index in range(len(material["faces"])):
                face = material["faces"][index]
                rect = block_rect(self.camera["matrix"], face, self.size)
                print("[T168-face] %s[%d] centre=%s normal=%s N.L=%.3f columns %.1f..%.1f rows %.1f..%.1f"
                      % (name, index, tuple(round(value, 2) for value in centre_of(face)),
                         tuple(round(value, 3) for value in normal_of(face)),
                         lighting.saturate(lighting.dot(normal_of(face), lighting.LIGHT_UNIT)),
                         rect[0], rect[2], rect[1], rect[3]))
                if rect[0] < 8.0 or rect[1] < 8.0 or rect[2] > self.size[0] - 8.0 or rect[3] > self.size[1] - 8.0:
                    problems.append("the face %d of %r lands at columns %.1f..%.1f rows %.1f..%.1f, which does not"
                                    " fit inside the %dx%d picture: this sample does not show that block whole"
                                    % (index, name, rect[0], rect[2], rect[1], rect[3], self.size[0], self.size[1]))
        problems += self.premise_of_the_shared_material()
        problems += self.premise_of_the_two_ramps()
        problems += self.premise_of_the_specular_pair()
        self.assertEqual(problems, [], "\n".join(problems))

    def premise_of_the_shared_material(self):
        """一份材质覆盖两块朝向不同的方块，两块都挂同一张 ramp，取样点各自落在不同的档上。"""
        material = material_named(self.authored, SHARED)
        problems = []
        if len(material["faces"]) != 2:
            return ["the material %r covers %d face(s) and this judgement needs exactly two"
                    % (SHARED, len(material["faces"]))]
        toward = material["faces"][0]
        tilted = material["faces"][1]
        angle = angle_between(normal_of(toward), normal_of(tilted))
        toward_v = lighting.ramp_coordinate(normal_of(toward))
        tilted_v = lighting.ramp_coordinate(normal_of(tilted))
        print("[T168-premise-shared] normal angle %.1f degrees, ramp v %.3f and %.3f"
              % (180.0 * angle / 3.141592653589793, toward_v, tilted_v))
        if angle < 60.0 * 3.141592653589793 / 180.0:
            problems.append("the two faces of %r are %.1f degrees apart and at least 60 are needed: the same"
                            " material has to be shown at two clearly different normals"
                            % (SHARED, 180.0 * angle / 3.141592653589793))
        problems += self.band_edge_problems(RAMP_C_BANDS, "the shared ramp", toward_v, tilted_v)
        if material["toon_is_shared"]:
            problems.append("the material %r names a built-in toon ramp; this judgement needs its own ramp file"
                            % SHARED)
        return problems

    def premise_of_the_two_ramps(self):
        """两块法线相同、材质不同、各挂一张对比度明显且不同的 ramp。"""
        steep = material_named(self.authored, STEEP)
        flat = material_named(self.authored, FLAT)
        problems = []
        if len(steep["faces"]) != 1 or len(flat["faces"]) != 1:
            return ["%r and %r have to be one face each (they cover %d and %d)"
                    % (STEEP, FLAT, len(steep["faces"]), len(flat["faces"]))]
        if max(abs(a - b) for a, b in zip(normal_of(steep["faces"][0]), normal_of(flat["faces"][0]))) > 1e-6:
            problems.append("%r and %r do not carry the same normal (%s and %s): the two ramps could not be"
                            " compared at one N.L" % (STEEP, FLAT, normal_of(steep["faces"][0]),
                                                      normal_of(flat["faces"][0])))
        coordinate = lighting.ramp_coordinate(normal_of(steep["faces"][0]))
        if steep["diffuse"][:3] != flat["diffuse"][:3]:
            problems.append("%r and %r have different material colours (%s and %s): what the picture shows could"
                            " be the colour instead of the ramp"
                            % (STEEP, FLAT, steep["diffuse"][:3], flat["diffuse"][:3]))
        print("[T168-premise-ramps] the two materials share the normal %s and the colour %s; ramp v %.3f; the"
              " ramps give %s and %s" % (tuple(round(value, 3) for value in normal_of(steep["faces"][0])),
                                        tuple(round(value, 3) for value in steep["diffuse"][:3]), coordinate,
                                        lighting.ramp_value_at(self.ramp_rows(RAMP_A), coordinate),
                                        lighting.ramp_value_at(self.ramp_rows(RAMP_B), coordinate)))
        problems += self.band_edge_problems(RAMP_A_BANDS, "the steep ramp", coordinate)
        problems += self.band_edge_problems(RAMP_B_BANDS, "the descending ramp", coordinate)
        return problems

    def premise_of_the_specular_pair(self):
        """一支法线就是半程向量，另一支与它同一个 N·L、离它 64 度。"""
        material = material_named(self.authored, SPECULAR)
        problems = []
        if len(material["faces"]) != 2:
            return ["the material %r covers %d face(s) and this judgement needs exactly two"
                    % (SPECULAR, len(material["faces"]))]
        if not (material["specular_power"] > 0.0) or max(material["specular"]) <= 0.0:
            problems.append("%r carries no highlight at all (specular %s, power %.1f): this pair judges the"
                            " highlight" % (SPECULAR, material["specular"], material["specular_power"]))
        aligned = None
        for face in material["faces"]:
            angle = angle_between(normal_of(face), lighting.half_vector(centre_of(face), self.camera["eye"]))
            if aligned is None or angle < aligned[0]:
                aligned = (angle, face)
        others = [face for face in material["faces"] if face is not aligned[1]]
        off = others[0]
        toward_ndl = lighting.dot(normal_of(aligned[1]), lighting.LIGHT_UNIT)
        off_ndl = lighting.dot(normal_of(off), lighting.LIGHT_UNIT)
        off_angle = angle_between(normal_of(off), lighting.half_vector(centre_of(off), self.camera["eye"]))
        print("[T168-premise-specular] specular=%s power=%.1f; the aligned face is %.2f degrees off its own half"
              " vector (N.L %.4f), the control face is %.1f degrees off (N.L %.4f)"
              % (material["specular"], material["specular_power"],
                 180.0 * aligned[0] / 3.141592653589793, toward_ndl,
                 180.0 * off_angle / 3.141592653589793, off_ndl))
        if 180.0 * aligned[0] / 3.141592653589793 > 2.0:
            problems.append("the face meant to sit on the half vector is %.2f degrees off it: the sample does not"
                            " put one of the two blocks on the highlight" % (180.0 * aligned[0] / 3.141592653589793))
        if abs(toward_ndl - off_ndl) > 0.01:
            problems.append("the two faces are lit at N.L %.4f and %.4f: this pair needs them at the same N.L, so"
                            " that the ramp gives them the same value and the difference is the highlight alone"
                            % (toward_ndl, off_ndl))
        if 180.0 * off_angle / 3.141592653589793 < 20.0:
            problems.append("the control face is only %.1f degrees off its own half vector (at least 20 are"
                            " needed): the two blocks would be equally highlighted"
                            % (180.0 * off_angle / 3.141592653589793))
        return problems

    def band_edge_problems(self, bands, what, *values):
        """取样点离档位边界至少留 RAMP_EDGE_MARGIN 行：线性过滤才不会把两档混在一起。"""
        problems = []
        for coordinate in values:
            position = coordinate * len(bands) * RAMP_BAND_ROWS
            edge = min(abs(position - edge * RAMP_BAND_ROWS) for edge in range(1, len(bands)))
            if edge < RAMP_EDGE_MARGIN:
                problems.append("the sample point of %s sits %.1f row(s) from a band edge (at least %d are"
                                " needed): the linear filter would mix two bands there and no value could be"
                                " compared" % (what, edge, int(RAMP_EDGE_MARGIN)))
        return problems

    # ------------------------------------------------------------ 一、明暗分层

    def test_01_one_material_gives_two_different_ramp_values_at_two_normals(self):
        material = material_named(self.authored, SHARED)
        rows = self.ramp_rows(RAMP_C)
        toward = material["faces"][0]
        tilted = material["faces"][1]
        if lighting.dot(normal_of(toward), lighting.LIGHT_UNIT) < lighting.dot(normal_of(tilted),
                                                                              lighting.LIGHT_UNIT):
            toward, tilted = tilted, toward
        readings = {}
        for name, face in (("toward", toward), ("tilted", tilted)):
            expected = expected_pixel(material, face, self.camera, rows)
            rect = block_rect(self.camera["matrix"], face, self.size)
            readings[name] = {"seen": tuple(patch_at(self.picture, rect)), "wanted": tuple(expected["pixel"]),
                              "ndl": expected["ndl"], "ramp": expected["ramp"]}
        print("[T168-layers] %r: the camera-facing block (N.L %.3f, ramp %s) is %s and the block 80 degrees off"
              " (N.L %.3f, ramp %s) is %s; the ramps asks for %s and %s"
              % (SHARED, readings["toward"]["ndl"],
                 tuple(int(round(value * 255)) for value in readings["toward"]["ramp"]),
                 readings["toward"]["seen"], readings["tilted"]["ndl"],
                 tuple(int(round(value * 255)) for value in readings["tilted"]["ramp"]),
                 readings["tilted"]["seen"], readings["toward"]["wanted"], readings["tilted"]["wanted"]))
        problems = layer_problems("the two blocks of %r" % SHARED, readings["toward"], readings["tilted"])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 二、ramp 逐材质

    def test_02_two_materials_with_one_normal_take_their_own_ramp(self):
        steep = material_named(self.authored, STEEP)
        flat = material_named(self.authored, FLAT)
        readings = {}
        for name, material, path in (("steep", steep, RAMP_A), ("flat", flat, RAMP_B)):
            face = material["faces"][0]
            expected = expected_pixel(material, face, self.camera, self.ramp_rows(path))
            rect = block_rect(self.camera["matrix"], face, self.size)
            readings[name] = {"seen": tuple(patch_at(self.picture, rect)), "wanted": tuple(expected["pixel"]),
                              "ndl": expected["ndl"], "ramp": expected["ramp"]}
        print("[T168-per-material] N.L %.3f on both: %r (ramp %s) is %s, its ramp asks for %s; %r (ramp %s) is"
              " %s, its ramp asks for %s"
              % (readings["steep"]["ndl"], STEEP,
                 tuple(int(round(value * 255)) for value in readings["steep"]["ramp"]), readings["steep"]["seen"],
                 readings["steep"]["wanted"], FLAT,
                 tuple(int(round(value * 255)) for value in readings["flat"]["ramp"]), readings["flat"]["seen"],
                 readings["flat"]["wanted"]))
        problems = per_material_problems("the two materials with the same normal", readings["steep"],
                                         readings["flat"])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 三、共享 ramp 缺资产

    def test_03_the_builtin_toon_slot_is_drawn_with_the_generated_ramp_and_counted_once(self):
        material = material_named(self.authored, COMMON)
        face = material["faces"][0]
        rect = block_rect(self.camera["matrix"], face, self.size)
        colour = tuple(patch_at(self.picture, rect))
        drawn = drawn_pixels(self.picture, rect)
        text = str(self.running["as-authored"]["answer"].get("text") or "")
        print("[T168-substitute] %r centre=%s drawn pixels=%d (material colour %s); the answer's line: %s"
              % (COMMON, colour, drawn, tuple(round(value, 3) for value in material["diffuse"][:3]),
                 fold(" / ".join(line for line in text.splitlines() if "toon" in line.lower()), 400)))
        problems = scalar_colour_problems("the block whose toon slot names a built-in ramp", colour,
                                          material["diffuse"][:3])
        if drawn < MIN_DRAWN_PIXELS:
            problems.append("only %d pixel(s) of the block whose toon slot names a built-in ramp are not the"
                            " background (at least %d are expected): it was dropped instead of drawn with the"
                            " generated ramp" % (drawn, MIN_DRAWN_PIXELS))
        problems += substitute_log_problems("the frame drawn from the sample as authored", text,
                                            shared_toon_count(self.authored))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_the_count_in_the_substitute_line_follows_the_materials_of_that_frame(self):
        material = material_named(self.second_sample, COMMON)
        face = material["faces"][0]
        rect = block_rect(self.camera["matrix"], face, self.size)
        colour = tuple(patch_at(self.second, rect))
        text = str(self.running["two-shared"]["answer"].get("text") or "")
        expected = shared_toon_count(self.second_sample)
        print("[T168-substitute-count] the second copy has %d material(s) whose toon slot names a built-in ramp,"
              " the first has %d; the second frame's line: %s"
              % (expected, shared_toon_count(self.authored),
                 fold(" / ".join(line for line in text.splitlines() if "toon" in line.lower()), 400)))
        problems = substitute_log_problems("the frame drawn from the copy with two built-in toon slots", text,
                                           expected)
        if expected < 2:
            problems.append("the copy this arm draws from carries %d built-in toon slot(s) and this judgement"
                            " needs at least two: the count would be the same number either way" % expected)
        problems += scalar_colour_problems("the flipped material's block", colour,
                                           material_named(self.second_sample, FLIPPED)["diffuse"][:3])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 四、高光

    def test_05_the_block_on_the_half_vector_is_brighter_than_the_one_20_degrees_off(self):
        material = material_named(self.authored, SPECULAR)
        readings = {}
        for face in material["faces"]:
            angle = angle_between(normal_of(face), lighting.half_vector(centre_of(face), self.camera["eye"]))
            rect = block_rect(self.camera["matrix"], face, self.size)
            key = "aligned" if angle < 0.5 else "off"
            if key in readings:
                self.fail("%r carries two faces that are equally close to the half vector" % SPECULAR)
            readings[key] = {"seen": tuple(patch_at(self.picture, rect)), "ndl": lighting.dot(
                normal_of(face), lighting.LIGHT_UNIT), "angle": angle}
        print("[T168-specular] specular=%s power=%.1f: the block on the half vector is %s (N.L %.3f, %.2f degrees"
              " off) and the control block is %s (N.L %.3f, %.1f degrees off); brightness %d vs %d"
              % (material["specular"], material["specular_power"], readings["aligned"]["seen"],
                 readings["aligned"]["ndl"], 180.0 * readings["aligned"]["angle"] / 3.141592653589793,
                 readings["off"]["seen"], readings["off"]["ndl"],
                 180.0 * readings["off"]["angle"] / 3.141592653589793,
                 brightness(readings["aligned"]["seen"]), brightness(readings["off"]["seen"])))
        problems = specular_problems("the two blocks of %r" % SPECULAR, readings["aligned"], readings["off"])
        self.assertEqual(problems, [], "\n".join(problems))


def shared_toon_count(sample):
    return len([material for material in sample["materials"] if material["toon_is_shared"]])


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证（不需要窗口）：把坏读数喂进上面那同一个判定函数，它们必须红并点名。"""

    STEEP = {"seen": (120, 160, 200), "wanted": (120, 160, 200), "ndl": 0.46}
    FLAT = {"seen": (60, 80, 100), "wanted": (60, 80, 100), "ndl": 0.46}
    TOWARD = {"seen": (110, 130, 150), "wanted": (110, 130, 150), "ndl": 0.458}
    TILTED = {"seen": (18, 22, 26), "wanted": (18, 22, 26), "ndl": 0.073}
    ALIGNED = {"seen": (241, 241, 241)}
    OFF = {"seen": (101, 101, 101)}
    LINE = ("[WARN] render: 2 material(s) name a built-in toon ramp (a number, not a file in the asset);"
            " this frame draws them with the generated ramp")

    def test_two_blocks_that_take_one_ramp_value_turn_the_layers_criterion_red(self):
        self.assertEqual(layer_problems("the control arm", self.TOWARD, self.TILTED), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        same = dict(self.TILTED)
        same["seen"] = self.TOWARD["seen"]
        same["wanted"] = self.TOWARD["wanted"]
        problems = layer_problems("a doctored frame", self.TOWARD, same)
        self.assertTrue(problems, "two blocks of one material that took the same ramp value went green: the"
                                  " criterion would then only judge 'the ramp was read at all'")
        self.assertIn("same ramp value", "\n".join(problems))
        print("[T168-reverse-layers] %s" % problems[0])

    def test_two_ramps_that_give_one_brightness_turn_the_per_material_criterion_red(self):
        self.assertEqual(per_material_problems("the control arm", self.STEEP, self.FLAT), [],
                         "the control arm is red to begin with")
        same = dict(self.FLAT)
        same["seen"] = self.STEEP["seen"]
        same["wanted"] = self.STEEP["wanted"]
        problems = per_material_problems("a doctored frame", self.STEEP, same)
        self.assertTrue(problems, "two materials with different ramps that came out the same colour went green")
        self.assertIn("cannot tell the two ramps apart", "\n".join(problems))
        print("[T168-reverse-per-material] %s" % problems[0])

    def test_a_ramp_value_that_is_not_the_expected_one_turns_it_red(self):
        wrong = dict(self.STEEP)
        wrong["seen"] = (10, 12, 14)
        problems = per_material_problems("a doctored frame", wrong, self.FLAT)
        self.assertTrue(problems, "a block that is not its own ramp's value went green")
        print("[T168-reverse-value] %s" % problems[0])

    def test_a_missing_or_a_repeated_substitute_line_turns_the_log_criterion_red(self):
        self.assertEqual(substitute_log_problems("the control arm", self.LINE, 2), [],
                         "the control arm is red to begin with")
        problems = substitute_log_problems("a frame with no line at all", "[INFO] nothing about ramps", 2)
        self.assertTrue(problems, "a frame with no substitute line went green")
        self.assertIn("0 [WARN] line(s)", "\n".join(problems))
        print("[T168-reverse-line-missing] %s" % problems[0])
        problems = substitute_log_problems("a frame that says it twice", self.LINE + "\n" + self.LINE, 2)
        self.assertTrue(problems, "a frame that carries the same substitute line twice went green")
        self.assertIn("2 [WARN] line(s)", "\n".join(problems))
        print("[T168-reverse-line-twice] %s" % problems[0])
        problems = substitute_log_problems("a frame whose count is wrong", self.LINE, 3)
        self.assertTrue(problems, "a line whose count is not this frame's went green: the number is the reading")
        self.assertIn("says 2 material(s)", "\n".join(problems))
        print("[T168-reverse-line-count] %s" % problems[0])

    def test_a_block_that_is_the_marker_turns_the_generated_ramp_criterion_red(self):
        self.assertEqual(scalar_colour_problems("the control arm", (72, 87, 101), [0.50, 0.60, 0.70]), [],
                         "the control arm is red to begin with")
        problems = scalar_colour_problems("a doctored frame", (200, 20, 200), [0.30, 0.70, 0.50])
        self.assertTrue(problems, "a block in the marker's shape went green: the criterion would not tell a"
                                  " generated ramp from a texture that cannot be decoded")
        print("[T168-reverse-marker] %s" % problems[0])
        problems = scalar_colour_problems("a doctored frame", BACKGROUND, [0.50, 0.60, 0.70])
        self.assertTrue(problems, "a block that never reached the picture went green")
        print("[T168-reverse-blank] %s" % problems[0])

    def test_two_highlights_swapped_turn_the_specular_criterion_red(self):
        self.assertEqual(specular_problems("the control arm", self.ALIGNED, self.OFF), [],
                         "the control arm is red to begin with")
        problems = specular_problems("a doctored frame", self.OFF, self.ALIGNED)
        self.assertTrue(problems, "two blocks whose brightness was swapped went green: the criterion would then"
                                  " only judge 'one block is brighter than the other' by luck")
        self.assertIn("below the", "\n".join(problems))
        print("[T168-reverse-specular] %s" % problems[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
