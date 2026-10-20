#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 贴图只有 gpu 采、alpha test 只有 gpu 做（这一版有没有 gpu 是链接期事实），而它的两种结局
#   （画对了 / 画成品红）都只在像素上，只有一台真窗口宿主画得出来：离屏窗口建不出图形后端，一个像素都没有。
"""gpu 采样每材质的漫反射贴图、alpha test 阈值 0.5、"解不开就画品红并留一行点名日志"。

判的是外部行为：控制端口那几条答案（退出码、答案里那几行日志）、盘上那几张 PNG 的像素、会话那一格
render_device。期望值来自判据自己造的贴图字节与 PMX 字节：材质色、贴图槽与每块顶点（位置与 uv）都从
那份 PMX 读，四象限 / 上下两半的颜色是判据写进贴图文件的，不与存盘基线比。

一样机、九份拷贝：PMX 拷到临时目录，在它旁边按 PMX 里写的相对路径写判据现造的贴图字节，模型路径指那份
拷贝。九份拷贝只有贴图字节不同（四象限 24 位 tga / 带 alpha 的 32 位 tga / 没有贴图 / 16 位 tga /
RLE 压缩的 bmp / RLE 压缩的 tga / 32 位 bmp / origin 位 0 的 tga / origin 位为 1 的 tga），于是同一次跑
里九张图互为对照。相机是产品自报的那一台（命令行程序的视口读数：view 与 projection，与画这几张图的那台
逐字同一个 camera_matrix_sha256），每块材质在画面上的矩形由 PMX 的顶点位置乘那两个矩阵算出来。

射程：
一、四象限那条判的是"贴图色与材质色相乘"，不是"贴图色出现了"：像素等于同一个标量乘 材质色 × 贴图色
    （那个标量是这一块的光照项，四个象限共用，因为这一块的顶点法线相同），四个象限各用一种贴图色且不重样。
二、alpha 那条判的是"该丢的那一半被丢了、该留的那一半是材质色"。
三、没挂贴图的材质画材质色、不品红、无日志；挂着但文件不在的画品红：基色直接取那个标记色（不乘材质色，
    否则一块深色材质会把标记乘成一团近黑），于是那一块绿通道为 0、红与蓝相等、而且够满；答案里有一行点名
    "材质名 + 路径 + 原因"的日志。
四、解不开的形状（16 位 tga、RLE 压缩的 bmp）画品红加点名日志，不崩、不猜、不拒绝整帧（画面里别的块照画）；
    正控是 RLE 压缩的 tga（type 10）与 32 位 bmp 解得开，且与 24 位那张逐像素相同。
五、上下方向：同一张图按 origin 位的两种取值各写一份，两张成图逐像素相同；而且成图上"贴图第一行落在
    哪一边"由 PMX 自己写的 uv 定（v=0 那一对顶点在画面上那一侧，贴图第一行就在那一侧），不靠事先知道。
六、门：一台离屏窗口上选 gpu 是具名拒绝、一个文件都不留，而且这台宿主启动时留一行点名日志（点名那个
    渲染器、理由与它留在 cpu 这件事），会话那一格仍是 cpu；真窗口那台同一处没有这一行（门在那儿兑现了）。
七、alpha test 比的是贴图自己的 alpha，不透明度只进最终 alpha：样机里不透明度 0.4 的那一块
    （translucent-edge）不会被丢弃。那个样机的八块横排比这台窗口的视口宽，第八块整个在画外（实测列
    724..804 对 702 宽的画面），所以这条判在一个只改了"某一块材质的漫反射 alpha"的拷贝上：同一份 PMX、
    同一块能看见的方块、不透明度写成 0.4、贴图不透明，它必须仍然有像素，而且像素是它自己的颜色按那个
    不透明度压到背景上的结果（反解回去是材质色乘同一个光照项，也即混合的权重就是材质不透明度）。
    射程：它判的是"没被 alpha test 丢掉、权重是材质不透明度"；半透明之间的排序不在这一条里。
它不判：光照公式、半透明与绘制顺序、球面 / toon / 轮廓、mipmap 与 sRGB（这两条是本仓明写的欠账）、
逐点像素、GPU 的过滤边界（采样点在每一块的中间，离边界远）、以及"整张画面没有上下颠倒"（这一条要另一处
约定，见下面第六段的 premise）。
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
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold, setUpModule  # noqa: E402,F401  那一份 tmp 根
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_162_the_material_segments_of_an_instance import (  # noqa: E402
    read_nullable_index,
    read_pmx_material_facts,
    read_text,
)

import toon_lighting_support as lighting  # noqa: E402
import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "material-facts"
MOTION = "material-facts"
TMP = tmp_root.tmp_dir("t166-textures")
CLI_ENV = "MMDM_CLI_EXE"

GPU = "gpu"
CPU = "cpu"

#: PMX 里写的那一条相对路径（判据把贴图字节写到拷贝旁边的这一格）。
TEXTURE = "tex/material-facts/diffuse.tga"
#: 挂着贴图的那一块材质（这个样机里只有它挂了漫反射贴图）。
MAPPED = "diffuse-map"
#: 这一票判的那几块：挂着漫反射贴图的那一块，加上不透明度是 1、又没挂贴图的那六块。样机的第八块
#: （不透明度 0.4）不判：它的最终 alpha 落在阈值下面，半透明是另一件事；而且这个视口不含它。
JUDGED = (MAPPED, "sphere-multiply", "sphere-add", "sphere-subtexture", "shared-toon", "material-toon",
          "culling-disabled")

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)

#: 像素 ≈ 标量 × 材质色 × 贴图色：标量被吸收进每一格，剩下的是这三个通道之间的比例。
TOLERANCE = 0.12
#: 一个通道的期望值低于这个数就不参与拟合（8 位量化在那个高度上误差太大）。
MIN_LEVEL = 6.0
#: 贴图色的某一格是 0（品红那一路的绿）时，画面那一格只许这么多。
ZERO_LEVEL = 2
#: 标记色那一块的形状：绿通道是 0，红与蓝相等（同一个标量乘同一个基色），而且它得够满。
MARKER_GREEN = 2
MARKER_BALANCE = 0.10
MIN_MARKER_PIXELS = 200
#: 不透明度低于阈值的那一块这一版仍是实心的：它得够满。
MIN_BLOCK_PIXELS = 200
#: 四个象限的光照项是同一个数：它们允许分开多少。
SHARE_TOLERANCE = 0.05

#: 判据自己造的四象限贴图（左上 / 右上 / 左下 / 右下，全部带一点蓝，好让蓝通道也参与拟合）。
QUADRANTS = ((230, 89, 242), (89, 230, 242), (89, 89, 242), (230, 230, 242))
#: 上下两半那张图：第一行在上（贴图的自上而下）。
TOP_HALF = (250, 250, 250)
BOTTOM_HALF = (80, 120, 250)
#: 带 alpha 的那张图：左两格 alpha=0（该被丢），右两格 alpha=255（该留下），留下的是白。
ALPHA_CLEAR = (255, 255, 255, 0)
ALPHA_SET = (255, 255, 255, 255)

#: 一行日志里那几格（与 render_frame 的答案行同形）。
QUOTED_FIELD = re.compile(r'([a-z_]+)="([^"]*)"')
CAMERA_SHA = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")
PICTURE_SIZE = re.compile(r"width=(\d+) height=(\d+)")

#: 每条"解不开"的理由要点出它的成因；这几组词是成因的名字，不是措辞的判据（任一条出现就算点到了）。
MISSING_NEEDLES = ("not there", "missing", "cannot be read", "no such file", "cannot open")
BITS_NEEDLES = ("16",)
RLE_NEEDLES = ("rle", "run-length", "compressed")


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def material_named(asset, name):
    for material in asset["materials"]:
        if material["name"] == name:
            return material
    raise AssertionError("the sample has no material named %r (it carries %s)"
                         % (name, [material["name"] for material in asset["materials"]]))


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def copy_the_model(case):
    """把 PMX 拷到这一份现场，模型路径指这份拷贝（贴图的解析根就是它的目录）。"""
    with open(fixture(FIXTURE), "rb") as handle:
        data = handle.read()
    path = os.path.join(case_dir(case), FIXTURE + ".pmx")
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def copy_the_model_with_alpha(case, diffuse_offset, alpha):
    """拷一份 PMX，只把某一块材质的漫反射 alpha 写成一个数（这一份样机字节是判据自己造的）。"""
    with open(fixture(FIXTURE), "rb") as handle:
        data = bytearray(handle.read())
    at = diffuse_offset + 12
    data[at:at + 4] = struct.pack("<f", alpha)
    path = os.path.join(case_dir(case), FIXTURE + ".pmx")
    with open(path, "wb") as handle:
        handle.write(data)
    return path, struct.unpack_from("<f", data, at)[0]


def write_the_texture(case, data):
    path = os.path.join(case_dir(case), *TEXTURE.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


# ---------------------------------------------------------------- 贴图字节

def rows_of(width, height, colour_of):
    return [[colour_of(x, y) for x in range(width)] for y in range(height)]


def _rle_packets(pixels):
    """TGA type 10 的包：两个以上相同的像素走一个 RLE 包，其余走原样包。"""
    out = bytearray()
    at = 0
    total = len(pixels)
    while at < total:
        run = 1
        while at + run < total and pixels[at + run] == pixels[at] and run < 128:
            run += 1
        if run >= 2:
            out.append(0x80 | (run - 1))
            out += bytes(pixels[at])
            at += run
            continue
        start = at
        while at < total and (at - start) < 128:
            if at + 1 < total and pixels[at + 1] == pixels[at]:
                break
            at += 1
        if at == start:
            at += 1
        out.append((at - start) - 1)
        for pixel in pixels[start:at]:
            out += bytes(pixel)
    return bytes(out)


def tga_bytes(rows, bits=24, origin_top=False, rle=False):
    """rows 自上而下；origin_top=False 时文件里第一行是最下面那一行（TGA 的缺省原点）。"""
    height = len(rows)
    width = len(rows[0])
    per_pixel = bits // 8
    pixels = [[(pixel[2], pixel[1], pixel[0], pixel[3] if len(pixel) > 3 else 255)[:per_pixel] for pixel in row]
              for row in rows]
    order = list(range(height)) if origin_top else list(reversed(range(height)))
    descriptor = 0x08 if bits == 32 else 0x00
    if origin_top:
        descriptor |= 0x20
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 10 if rle else 2, 0, 0, 0, 0, 0, width, height, bits, descriptor)
    flat = [pixel for index in order for pixel in pixels[index]]
    body = _rle_packets(flat) if rle else b"".join(bytes(pixel) for pixel in flat)
    return header + body


def tga16_bytes(width=8, height=8):
    """16 位（5-5-5-1）的真彩 tga：这一版按名字拒绝它。"""
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, width, height, 16, 0)
    return header + bytes(width * height * 2)


def bmp_bytes(rows, bits=24, top_down=False, compression=0):
    height = len(rows)
    width = len(rows[0])
    stride = ((width * bits + 31) // 32) * 4
    order = list(range(height)) if top_down else list(reversed(range(height)))
    data = bytearray()
    for index in order:
        line = bytearray()
        for pixel in rows[index]:
            if bits == 24:
                line += bytes((pixel[2], pixel[1], pixel[0]))
            else:
                line += bytes((pixel[2], pixel[1], pixel[0], pixel[3] if len(pixel) > 3 else 255))
        line += b"\x00" * (stride - len(line))
        data += line
    offset = 14 + 40
    info = struct.pack("<IiiHHIIiiII", 40, width, -height if top_down else height, 1, bits, compression,
                       len(data), 2835, 2835, 0, 0)
    return b"BM" + struct.pack("<IHHI", offset + len(data), 0, 0, offset) + info + bytes(data)


def bmp_rle8_bytes(width=8, height=8):
    """RLE 压缩的 bmp（BI_RLE8）：这一版按名字拒绝它，不猜。"""
    offset = 14 + 40
    body = bytes((0, 0))  # 行末那一对：图片本身不必对，因为这一版在第 30 字节就拒绝了
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 8, 1, len(body), 2835, 2835, 0, 0)
    return b"BM" + struct.pack("<IHHI", offset + len(body), 0, 0, offset) + info + body


# ---------------------------------------------------------------- 资产的字节

def read_pmx_geometry(path):
    """每一块材质那一圈顶点的位置、法线与 uv：全从资产字节读，不抄产品的中间量。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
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
        vertices.append({"position": position, "uv": uv, "normal": normal})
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
    blocks = []
    at = 0
    for _ in range(material_count):
        name, off = read_text(data, off, encoding)
        _name_en, off = read_text(data, off, encoding)
        diffuse_offset = off
        off += 16 + 12 + 4 + 12 + 1 + 16 + 4
        _diffuse_texture, off = read_nullable_index(data, off, data[12])
        _sphere_texture, off = read_nullable_index(data, off, data[12])
        off += 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else data[12]
        _memo, off = read_text(data, off, encoding)
        count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        slots = sorted(set(indices[at:at + count]))
        at += count
        blocks.append({"name": name,
                       "vertices": [vertices[slot] for slot in slots],
                       "index_count": count,
                       "diffuse_offset": diffuse_offset})
    return {"textures": textures, "materials": blocks}


# ---------------------------------------------------------------- 相机与画面

def mat_mul(a, b):
    return [sum(a[row * 4 + k] * b[k * 4 + column] for k in range(4)) for row in range(4) for column in range(4)]


def projected(viewport_projection, point):
    """世界坐标 -> 画面坐标（左上原点，像素），用产品自报的那两个矩阵。"""
    vector = [point[0], point[1], point[2], 1.0]
    out = [sum(viewport_projection[row * 4 + column] * vector[column] for column in range(4)) for row in range(4)]
    if out[3] == 0.0:
        raise AssertionError("a vertex of the sample projected to w=0: %r" % (point,))
    return (out[0] / out[3], out[1] / out[3], out[2] / out[3])


def picture_point(camera, point, size):
    """世界坐标 -> 画面像素：分屏之后 y 是反过来的（clip 空间的 +y 是画面顶上那一行）。"""
    ndc = projected(camera, point)
    return ((ndc[0] + 1.0) * 0.5 * size[0], (1.0 - ndc[1]) * 0.5 * size[1])


def block_rect(camera, block, size):
    corners = [picture_point(camera, vertex["position"], size) for vertex in block["vertices"]]
    return (min(point[0] for point in corners), min(point[1] for point in corners),
            max(point[0] for point in corners), max(point[1] for point in corners))


def patch_colour(picture, rect, fx, fy, half=4):
    """矩形里那一格的中位色（每通道取中位数：落在边界上的那几个像素因此不算数）。"""
    width, height, channels, data = picture
    x = min(max(int(round(rect[0] + (rect[2] - rect[0]) * fx)), 0), width - 1)
    y = min(max(int(round(rect[1] + (rect[3] - rect[1]) * fy)), 0), height - 1)
    picked = [[], [], []]
    for yy in range(max(0, y - half), min(height, y + half + 1)):
        for xx in range(max(0, x - half), min(width, x + half + 1)):
            at = (yy * width + xx) * channels
            for channel in range(3):
                picked[channel].append(data[at + channel])
    return tuple(sorted(values)[len(values) // 2] for values in picked)


def background_problems(label, colour):
    if tuple(colour) == BACKGROUND:
        return []
    return ["%s: the patch is %s and this sample's background is %s: something was drawn where the"
            " sample says nothing may be" % (label, tuple(colour), BACKGROUND)]


# ---------------------------------------------------------------- 光照的那两项

def block_normal(block):
    """这一块声明的法线（四个角必须一致，否则插值出来的法线就不是一个方向）。"""
    normals = {tuple(round(value, 6) for value in vertex["normal"]) for vertex in block["vertices"]}
    if len(normals) != 1:
        raise AssertionError("the corners of %r do not agree on one normal (%s)"
                             % (block.get("name"), sorted(normals)))
    return lighting.normalized(normals.pop())


def block_reading(picture, rect, material, block, eye, fx, fy, half=4):
    """一块上那一格的读数：量到的颜色，以及扣掉"不乘材质色的那两项"之后的残差。

    出射 = 环境色 + 基色 × toon 采样 + 高光色 × pow(N·H, 幂)。后两项之间只有高光那一项与材质色无关，
    所以先把它减掉，剩下的就是"某个标量 × 基色"，下面几条判据判的都是这个残差。
    """
    seen = patch_colour(picture, rect, fx, fy, half=half)
    additive = lighting.additive_term(material, block_normal(block), lighting.world_point(block, fx, fy), eye)
    offset = [255.0 * value for value in additive]
    return {"seen": tuple(seen),
            "offset": offset,
            "residual": tuple(seen[channel] - offset[channel] for channel in range(3))}


# ---------------------------------------------------------------- 判定函数

def scaled_fit(pixel, wanted):
    """pixel ≈ scale × wanted（scale > 0）：(scale, 最大相对偏差, 参与拟合的通道数)；拟合不了 = None。"""
    scales = [pixel[channel] / wanted[channel] for channel in range(3)
              if wanted[channel] > 0.0 and pixel[channel] >= MIN_LEVEL]
    if len(scales) < 2:
        return None
    mean = sum(scales) / len(scales)
    if mean <= 0.0:
        return None
    worst = max(abs(value - mean) / mean for value in scales)
    return mean, worst, len(scales)


def zero_channel_problems(label, pixel, wanted, level=ZERO_LEVEL):
    problems = []
    for channel in range(3):
        if wanted[channel] > 0.0:
            continue
        if pixel[channel] > level:
            problems.append("%s: the channel %d of the pixel %s is %d and the sample's colour has 0 there: the"
                            " picture is not that colour multiplied by the material"
                            % (label, channel, tuple(pixel), pixel[channel]))
    return problems


def material_times(label, reading, diffuse, texel):
    """残差是不是 标量 × 材质色 × 贴图色 -> [问题]（红里点名每一格）。"""
    pixel = reading["residual"]
    wanted = [diffuse[channel] * texel[channel] for channel in range(3)]
    problems = zero_channel_problems(label, pixel, wanted)
    fit = scaled_fit(pixel, wanted)
    if fit is None:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s, which carries too few"
                        " channels to compare with 材质色 %s × 贴图色 %s"
                        % (label, tuple(reading["seen"]), tuple(round(value, 1) for value in pixel),
                           tuple(diffuse[:3]), tuple(texel)))
        return problems, None
    scale, worst, used = fit
    if worst > TOLERANCE:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s, which is not one scalar"
                        " times 材质色 %s × 贴图色 %s (the per-channel scalars %s differ by %.0f%%, allowed"
                        " %.0f%%): the texture's colour and the material's colour do not multiply the way the"
                        " sample says"
                        % (label, tuple(reading["seen"]), tuple(round(value, 1) for value in pixel),
                           tuple(round(value, 4) for value in diffuse[:3]),
                           tuple(round(value, 4) for value in texel),
                           [round(pixel[channel] / wanted[channel], 3) if wanted[channel] > 0 else None
                            for channel in range(3)], 100.0 * worst, 100.0 * TOLERANCE))
    return problems, scale


def best_texel(label, reading, diffuse, texels):
    """这一格最像哪一张贴图色（唯一）-> (序号, 标量, [问题])。"""
    fits = []
    for slot, texel in enumerate(texels):
        _problems, scale = material_times(label, reading, diffuse, texel)
        wanted = [diffuse[channel] * texel[channel] for channel in range(3)]
        fit = scaled_fit(reading["residual"], wanted)
        if fit is not None and fit[1] <= TOLERANCE:
            fits.append((slot, scale))
    if len(fits) == 1:
        return fits[0][0], fits[0][1], []
    if not fits:
        problems, _scale = material_times(label, reading, diffuse, texels[0])
        return None, None, problems
    return None, None, ["%s: the pixel %s fits %d of the sample's texture colours at once (%s): the sample's"
                        " colours do not tell them apart" % (label, tuple(reading["seen"]), len(fits),
                                                             [slot for slot, _scale in fits])]


def drawn_pixels(picture, rect, inset=0.1):
    """矩形里画了东西的像素数（背景色不算）：这一块的"够满"就是它。"""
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


def marker_problems(label, picture, rect, reading, minimum=MIN_MARKER_PIXELS):
    """挂着但解不开的那一块：基色直接是那个标记色（绕开材质色），过同一份光照。

    扣掉环境色与高光之后，残差是"一个标量 × 标记色"：绿 0、红与蓝相等，而且这一块够满。判的是这个形状，
    不是某个 RGB 三元组；材质色乘上去之后红与蓝就不再相等（那一格的材质色两支不同）。
    """
    drawn = drawn_pixels(picture, rect)
    pixel = reading["residual"]
    problems = []
    if reading["seen"] == BACKGROUND:
        problems.append("%s: the patch is the background %s: nothing of the marker reached the picture"
                        % (label, BACKGROUND))
    elif pixel[1] > MARKER_GREEN:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s and its green is %.1f where"
                        " the marker's green is 0: this block is the material's own colour multiplied by"
                        " something, not the marker" % (label, tuple(reading["seen"]), tuple(pixel), pixel[1]))
    elif pixel[0] <= 20 or pixel[2] <= 20:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s and it is too dark to be the"
                        " marker: the marker must stand out on its own instead of being multiplied by a dark"
                        " material colour" % (label, tuple(reading["seen"]), tuple(pixel)))
    elif abs(pixel[0] - pixel[2]) > MARKER_BALANCE * max(pixel[0], pixel[2]):
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s: its red %.1f and blue %.1f"
                        " are apart by more than %.0f%%, and the marker's red and blue are the same number"
                        " multiplied by one scalar - the material's colour is multiplying the marker"
                        % (label, tuple(reading["seen"]), tuple(pixel), pixel[0], pixel[2],
                           100.0 * MARKER_BALANCE))
    if drawn < minimum:
        problems.append("%s: only %d pixel(s) of that block are not the background (at least %d are expected):"
                        " nothing of the marker reached the picture" % (label, drawn, minimum))
    return problems


def low_opacity_problems(label, picture, rect, diffuse, opacity, reading, background=BACKGROUND,
                         minimum=MIN_BLOCK_PIXELS):
    """不透明度小于 1 的那一块没被 alpha test 丢掉，而且权重是那个不透明度：
    像素 = opacity × (环境色 + 基色 × ramp + 高光) + 其余是背景，反解回去就是一个标量乘材质色。"""
    drawn = drawn_pixels(picture, rect)
    problems = []
    if drawn < minimum:
        problems.append("%s: only %d pixel(s) of that block are not the background (at least %d are expected):"
                        " the fragment was dropped even though the texture itself is opaque - the alpha test"
                        " read the material's opacity instead of the texture's alpha"
                        % (label, drawn, minimum))
    seen = patch_colour(picture, rect, 0.5, 0.5)
    own = [(seen[channel] - (1.0 - opacity) * background[channel]) / opacity for channel in range(3)]
    scaled = {"seen": tuple(seen),
              "offset": reading["offset"],
              "residual": tuple(own[channel] - reading["offset"][channel] for channel in range(3))}
    problems += material_colour_problems("%s, the middle patch scaled back by the opacity %.2f" % (label, opacity),
                                         scaled, diffuse)
    return problems


def material_colour_problems(label, reading, diffuse):
    """残差是不是 标量 × 材质色（没挂贴图，或者贴图的 alpha 高过阈值、贴图是白的）-> [问题]。"""
    problems = []
    pixel = reading["residual"]
    if tuple(reading["seen"]) == BACKGROUND:
        return ["%s: the patch is the background %s: the material's own colour never reached the picture"
                % (label, BACKGROUND)]
    if pixel[1] <= ZERO_LEVEL and pixel[0] > MIN_LEVEL and pixel[2] > MIN_LEVEL:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s, which has no green at all -"
                        " that is the 1×1 品红 marker's signature, so this material was drawn as a texture that"
                        " cannot be decoded" % (label, tuple(reading["seen"]), tuple(pixel)))
    fit = scaled_fit(pixel, [float(value) for value in diffuse[:3]])
    if fit is None:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s, which carries too few"
                        " channels to compare with the material's colour %s"
                        % (label, tuple(reading["seen"]), tuple(pixel), tuple(diffuse[:3])))
        return problems
    scale, worst, used = fit
    if worst > TOLERANCE:
        problems.append("%s: the pixel %s minus the ambient and the highlight is %s, which is not one scalar"
                        " times the material's colour %s (the per-channel scalars differ by %.0f%%, allowed"
                        " %.0f%%)" % (label, tuple(reading["seen"]), tuple(pixel),
                                      tuple(round(value, 4) for value in diffuse[:3]),
                                      100.0 * worst, 100.0 * TOLERANCE))
    return problems


def shared_scale_problems(label, scales):
    """几个象限共用同一个光照项 -> [问题]。"""
    values = [scale for scale in scales if scale is not None]
    if len(values) < 2:
        return []
    mean = sum(values) / len(values)
    worst = max(abs(value - mean) / mean for value in values)
    if worst <= SHARE_TOLERANCE:
        return []
    return ["%s: the patches are lit by %s (one scalar per patch) and this sample's four corners share one"
            " normal, so one light has to give one scalar (allowed apart %.0f%%)"
            % (label, [round(value, 3) for value in values], 100.0 * SHARE_TOLERANCE)]


def quadrant_problems(label, picture, rect, diffuse, reading_at, texels=QUADRANTS):
    """四象限：每一格都是 标量 × 材质色 × 某一格贴图色，四种贴图色各用到一次，四格的标量相同 -> [问题]。"""
    fractions = (("top-left", 0.35, 0.3), ("top-right", 0.72, 0.3),
                 ("bottom-left", 0.35, 0.7), ("bottom-right", 0.72, 0.7))
    as_text = [[channel / 255.0 for channel in texel] for texel in texels]
    problems = []
    seen = []
    scales = []
    print_lines = []
    for name, fx, fy in fractions:
        reading = reading_at(fx, fy)
        where = "%s (%s)" % (label, name)
        slot, scale, found = best_texel(where, reading, diffuse, as_text)
        problems += found
        print_lines.append("%s=%s (minus the ambient %s and the highlight) -> texel %s, scalar %s"
                           % (name, tuple(reading["seen"]), tuple(round(value, 1) for value in reading["offset"]),
                              slot, None if scale is None else round(scale, 3)))
        if found:
            continue
        seen.append(slot)
        scales.append(scale)
    if not problems:
        if sorted(seen) != list(range(len(texels))):
            problems.append("%s: the four quadrants used the sample's texture colours %s, and each of the %d"
                            " has to appear exactly once: the picture is not the texture's four colours"
                            % (label, sorted(seen), len(texels)))
        problems += shared_scale_problems(label, scales)
    print("[T166-quadrants] %s | %s" % (label, " | ".join(print_lines)))
    return problems


def alpha_problems(label, picture, rect, diffuse, reading_at):
    """左两格 alpha=0 该被丢（背景），右两格 alpha=255 该是材质色 -> [问题]。"""
    problems = []
    for name, fx, fy in (("left-top", 0.35, 0.25), ("left-middle", 0.42, 0.5), ("left-bottom", 0.35, 0.75)):
        colour = patch_colour(picture, rect, fx, fy)
        problems += background_problems("%s, the %s patch" % (label, name), colour)
    scales = []
    for name, fx, fy in (("right-top", 0.62, 0.25), ("right-middle", 0.68, 0.5), ("right-bottom", 0.62, 0.75)):
        reading = reading_at(fx, fy)
        found = material_colour_problems("%s, the %s patch" % (label, name), reading, diffuse)
        problems += found
        fit = scaled_fit(reading["residual"], [float(value) for value in diffuse[:3]])
        if not found and fit is not None:
            scales.append(fit[0])
        print("[T166-alpha] %s %s=%s (minus the ambient %s)"
              % (label, name, tuple(reading["seen"]), tuple(round(value, 1) for value in reading["offset"])))
    problems += shared_scale_problems(label, scales)
    return problems


def orientation_halves(camera, block, size):
    """uv 的 v=0 那一对顶点落在画面哪一侧 -> ("top"/"bottom", 那一侧的坐标, 问题)。"""
    low = [vertex for vertex in block["vertices"] if vertex["uv"][1] <= 0.5]
    high = [vertex for vertex in block["vertices"] if vertex["uv"][1] > 0.5]
    if len(low) != 2 or len(high) != 2:
        return None, [], ["%s: this sample's four corners do not split into two with uv.v=0 and two with uv.v=1"
                          " (%s), so where the texture's first row belongs cannot be read"
                          % (block["name"], [vertex["uv"] for vertex in block["vertices"]])]
    low_y = sum(picture_point(camera, vertex["position"], size)[1] for vertex in low) / 2.0
    high_y = sum(picture_point(camera, vertex["position"], size)[1] for vertex in high) / 2.0
    if abs(low_y - high_y) < 1.0:
        return None, [], ["%s: the uv.v=0 pair and the uv.v=1 pair land on the same rows of the picture"
                          " (%.1f / %.1f), so up and down cannot be told apart in this view"
                          % (block["name"], low_y, high_y)]
    return ("top" if low_y < high_y else "bottom"), (low_y, high_y), []


def orientation_problems(label, picture, rect, diffuse, first_side, top_half, bottom_half, reading_at):
    """贴图第一行该落在 v=0 那一侧；上下两半的颜色各是 材质色 × 那一半 -> [问题]。"""
    if first_side is None:
        return ["%s: where the texture's first row belongs could not be read from the sample" % label]
    upper = reading_at(0.5, 0.22)
    lower = reading_at(0.5, 0.78)
    #   贴图第一行落在 uv.v=0 那一侧，最后一行落在 v=1 那一侧；v=0 在画面哪一边由上面算出来的 first_side 说。
    at_the_first_edge = upper if first_side == "top" else lower
    at_the_last_edge = lower if first_side == "top" else upper
    print("[T166-orientation] %s: uv.v=0 is on the picture's %s, patches upper=%s lower=%s"
          % (label, first_side, tuple(upper["seen"]), tuple(lower["seen"])))
    problems = material_times("%s, the patch at the uv.v=0 side" % label, at_the_first_edge, diffuse,
                              [value / 255.0 for value in top_half])[0]
    problems += material_times("%s, the patch at the uv.v=1 side" % label, at_the_last_edge, diffuse,
                               [value / 255.0 for value in bottom_half])[0]
    return problems


def warnings_about(text, material):
    """答案里点名这块材质的那几行 [WARN] 日志。"""
    found = []
    for line in str(text or "").splitlines():
        body = line.strip()
        if body.startswith("[WARN]") and material in body:
            found.append(body)
    return found


def decode_warning_problems(label, text, material, texture, needles, want=1):
    """一行点名 材质名 + 路径 + 原因 的日志，而且这一帧里同一材质只有一行 -> [问题]。"""
    lines = warnings_about(text, material)
    problems = []
    if len(lines) != want:
        problems.append("%s: the answer carries %d [WARN] line(s) naming the material %r, and this frame has to"
                        " carry %d (they are %s)"
                        % (label, len(lines), material, want,
                           fold(" / ".join(lines), 500) or "none at all"))
        return problems
    line = lines[0]
    if texture not in line:
        problems.append("%s: the line %r does not name the texture path %r: a reader cannot tell which file to"
                        " fix" % (label, line, texture))
    lowered = line.lower()
    if not any(needle.lower() in lowered for needle in needles):
        problems.append("%s: the line %r names none of the causes %s: a line without a reason is not a named"
                        " reason" % (label, line, list(needles)))
    if len(line) - len(material) - len(texture) < 40:
        problems.append("%s: the line %r is too short after the material and the path to hold a reason"
                        % (label, line))
    return problems


def picture_of(path):
    if not os.path.isfile(path):
        raise AssertionError("%s is not on disk: no picture was written there" % path)
    return png_pixels(path)


def picture_difference(left, right):
    """两张图的像素差：(-1, ...) = 尺寸不同。"""
    if left[0] != right[0] or left[1] != right[1]:
        return -1, None
    worst = 0
    differing = 0
    for at in range(0, left[0] * left[1] * left[2], left[2]):
        apart = max(abs(left[3][at + channel] - right[3][at + channel]) for channel in range(3))
        if apart > 0:
            differing += 1
            worst = max(worst, apart)
    return worst, differing


def same_picture_problems(label, left, right, allowed=1):
    worst, differing = picture_difference(left, right)
    if worst < 0:
        return ["%s: the two pictures are %dx%d and %dx%d: they are not even the same size"
                % (label, left[0], left[1], right[0], right[1])]
    if worst > allowed:
        return ["%s: the two pictures differ in %d pixel(s) and one channel by up to %d (allowed %d): the same"
                " bytes were written at the same place and they have to decode to the same picture"
                % (label, differing, worst, allowed)]
    return []


def renderer_of(answer):
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return dict(QUOTED_FIELD.findall(body)).get("renderer")
    return None


def camera_of(answer):
    found = CAMERA_SHA.search(str((answer or {}).get("text") or ""))
    return found.group(1) if found else ""


def picture_size_of(answer):
    found = PICTURE_SIZE.search(str((answer or {}).get("text") or ""))
    return (int(found.group(1)), int(found.group(2))) if found else None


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


def read_the_camera(size):
    """产品自报的相机：命令行程序那一份视口读数（它不链 Qt，一个窗口都不起）。"""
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
        raise AssertionError("the camera reading names no eye at all, so the highlight cannot be computed: %s"
                             % fold(json.dumps(camera), 400))
    return {"view": document["view"], "projection": document["projection"], "eye": camera["eye"],
            "sha": document.get("camera_matrix_sha256") or "", "blob": blob}


class TheTexturesAndTheAlphaTestTest(unittest.TestCase):
    """一个窗口、一个会话：同一份样机的九份拷贝，九张贴图字节，九张图。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.asset = read_pmx_material_facts(fixture(FIXTURE))
        cls.geometry = read_pmx_geometry(fixture(FIXTURE))
        cls.blocks = {block["name"]: block for block in cls.geometry["materials"]}
        cls.diffuse = {material["name"]: material["diffuse"] for material in cls.asset["materials"]}
        cls.mapped = cls.blocks[MAPPED]
        cls.port = Port(label="t166-textures", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.cases = {}
        cls.render_every_case()
        size = picture_size_of(cls.cases["quadrants"]["answer"])
        if size is None:
            raise AssertionError("the answer names no picture size, so the camera cannot be taken at the same"
                                 " aspect: %s" % fold(json.dumps(cls.cases["quadrants"]["answer"]), 700))
        cls.size = size
        cls.camera_reading = read_the_camera(size)
        cls.camera = mat_mul(cls.camera_reading["projection"], cls.camera_reading["view"])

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
    def the_sample(cls):
        """九份拷贝各自的贴图字节：(名字, 写不写, 字节)。"""
        quadrants = rows_of(64, 64, lambda x, y: QUADRANTS[(1 if x >= 32 else 0) + (2 if y >= 32 else 0)])
        alpha = rows_of(64, 64, lambda x, y: ALPHA_SET if x >= 32 else ALPHA_CLEAR)
        halves = rows_of(64, 64, lambda x, y: TOP_HALF if y < 32 else BOTTOM_HALF)
        return (
            ("quadrants", tga_bytes(quadrants)),
            ("alpha", tga_bytes(alpha, bits=32)),
            ("missing", None),
            ("refused-16bit", tga16_bytes()),
            ("refused-rle-bmp", bmp_rle8_bytes()),
            ("rle-tga", tga_bytes(quadrants, rle=True)),
            ("bmp-32", bmp_bytes([[pixel + (255,) for pixel in row] for row in quadrants], bits=32)),
            ("origin-top", tga_bytes(halves, origin_top=True)),
            ("origin-bottom", tga_bytes(halves, origin_top=False)),
            ("opacity", tga_bytes(rows_of(32, 32, lambda x, y: (255, 255, 255)))),
        )

    @classmethod
    def render_every_case(cls):
        for name, data in cls.the_sample():
            #   那一份把漫反射 alpha 写成 0.4 的拷贝：同一个 PMX、只改一个浮点，方块在画里。
            if name == "opacity":
                model, written = copy_the_model_with_alpha(name, cls.blocks[MAPPED]["diffuse_offset"], 0.4)
                cls.opacity_written = written
            else:
                model = copy_the_model(name)
            if data is not None:
                write_the_texture(name, data)
            loaded = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                                "mmdm.invoke_operator('open_motion', path=%r)\n"
                                % (model, fixture(MOTION, ".vmd")))
            if not (loaded or {}).get("ok"):
                raise AssertionError("the sample %r never got loaded, so its arm spins on nothing: %s"
                                     % (name, fold(json.dumps(loaded))))
            if not cls.cases:
                #   三个叠加层开关关掉：画面里除了模型就只剩背景，采样点与"该丢的那一半"才说得清。
                turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
                if (turned or {}).get("exit_code") != 0:
                    raise AssertionError("the three overlay switches could not be turned off, so every picture"
                                         " below would carry the grid and the axes: %s"
                                         % fold(json.dumps(turned), 700))
            path = os.path.join(case_dir(name), "the-frame.png")
            if os.path.isfile(path):
                os.remove(path)
            answer = cls.op("render_frame", {"output": path, "device": GPU})
            cls.cases[name] = {"answer": answer, "path": path}

    def picture(self, name):
        case = self.cases[name]
        answer = case["answer"]
        self.assertEqual((answer or {}).get("exit_code"), 0,
                         "the arm %r did not draw at all: %s" % (name, fold(json.dumps(answer), 700)))
        self.assertEqual(renderer_of(answer), GPU,
                         "the arm %r did not report gpu as the renderer that drew it, so what it wrote is the"
                         " cpu arm's grey model: %s" % (name, fold(json.dumps(answer), 700)))
        return picture_of(case["path"])

    def rect(self, name=MAPPED):
        return block_rect(self.camera, self.blocks[name], self.size)

    def reading_at(self, name, case="quadrants"):
        """这一块上的一个读数函数：给画面里的两个分数，量那一格并扣掉环境色与高光。"""
        material = material_named(self.asset, name)
        picture = self.picture(case)
        rect = self.rect(name)
        return lambda fx, fy, half=4: block_reading(picture, rect, material, self.blocks[name],
                                                    self.camera_reading["eye"], fx, fy, half=half)

    # ------------------------------------------------------------ 前提

    def test_00_the_camera_the_product_reports_is_the_one_that_drew_these_pictures(self):
        problems = []
        drawn = camera_of(self.cases["quadrants"]["answer"])
        print("[T166-camera] picture=%dx%d camera_matrix_sha256=%s (the reading's %s), the sample's %d material(s)"
              % (self.size[0], self.size[1], drawn, self.camera_reading["sha"], len(self.blocks)))
        if not drawn:
            problems.append("the answer of the frame that was drawn names no camera at all, so the rectangles"
                            " below cannot be placed")
        elif drawn != self.camera_reading["sha"]:
            problems.append("the camera that drew the frame is %s and the camera whose matrices were read is %s:"
                            " two different cameras, so every rectangle below would land somewhere else"
                            % (drawn, self.camera_reading["sha"]))
        picture = self.picture("quadrants")
        for name in sorted(self.blocks):
            rect = self.rect(name)
            print("[T166-rect] %s: rows %.1f..%.1f, columns %.1f..%.1f"
                  % (name, rect[1], rect[3], rect[0], rect[2]))
            if name not in JUDGED:
                continue
            if rect[2] <= 8.0 or rect[0] >= self.size[0] - 8.0 or rect[3] <= 8.0 or rect[1] >= self.size[1] - 8.0:
                problems.append("the material %r lands at columns %.1f..%.1f rows %.1f..%.1f, which does not meet"
                                " the %dx%d picture: this sample's camera does not show that block, so nothing"
                                " below can be judged on it"
                                % (name, rect[0], rect[2], rect[1], rect[3], self.size[0], self.size[1]))
        for name in JUDGED:
            colour = patch_colour(picture, self.rect(name), 0.5, 0.5)
            if tuple(colour) == BACKGROUND and name != MAPPED:
                problems.append("the middle of the material %r is the background %s: nothing of that block reached"
                                " the picture, so this sample judges nothing" % (name, BACKGROUND))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 一、贴图色 × 材质色

    def test_01_the_four_quadrants_are_the_texture_colour_times_the_material_colour(self):
        picture = self.picture("quadrants")
        problems = quadrant_problems("the gpu arm on the four-quadrant texture", picture, self.rect(),
                                     self.diffuse[MAPPED], self.reading_at(MAPPED))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 二、alpha test

    def test_02_the_half_below_the_threshold_is_dropped_and_the_other_half_is_the_material(self):
        picture = self.picture("alpha")
        problems = alpha_problems("the gpu arm on the texture with an alpha=0 half", picture, self.rect(),
                                  self.diffuse[MAPPED], self.reading_at(MAPPED, "alpha"))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 三、没挂贴图 / 文件不在

    def test_03_a_material_without_a_texture_keeps_its_own_colour_and_says_nothing(self):
        picture = self.picture("missing")
        text = str(self.cases["missing"]["answer"].get("text") or "")
        problems = []
        scales = []
        for name in JUDGED:
            if name == MAPPED:
                continue
            reading = self.reading_at(name, "missing")(0.5, 0.5)
            found = material_colour_problems("the gpu arm, the material %r" % name, reading, self.diffuse[name])
            problems += found
            fit = scaled_fit(reading["residual"], [float(value) for value in self.diffuse[name][:3]])
            if not found and fit is not None:
                scales.append(fit[0])
            print("[T166-no-texture] %r: %s (minus the ambient %s)"
                  % (name, tuple(reading["seen"]), tuple(round(value, 1) for value in reading["offset"])))
        problems += shared_scale_problems("the materials without a texture", scales)
        #   这一条判的是"没有贴图就没有贴图那一条日志"：toon 那一族的行不是它，别把别的行算进来。
        stray = [line for name in JUDGED if name != MAPPED for line in warnings_about(text, name)
                 if " texture '" in line]
        if stray:
            problems.append("a material without a texture has to say nothing about a texture, and this answer"
                            " carries %d [WARN] line(s) naming a material: %s"
                            % (len(stray), fold(" / ".join(stray), 600)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_the_material_whose_texture_is_not_there_is_drawn_magenta_and_names_it(self):
        picture = self.picture("missing")
        text = str(self.cases["missing"]["answer"].get("text") or "")
        colour = patch_colour(picture, self.rect(), 0.5, 0.5)
        print("[T166-missing] %s centre=%s, drawn pixels=%d (the material's own colour is %s)"
              % (MAPPED, tuple(colour), drawn_pixels(picture, self.rect()),
                 tuple(round(value, 3) for value in self.diffuse[MAPPED][:3])))
        problems = marker_problems("the gpu arm on the material whose texture file is not there", picture,
                                   self.rect(), self.reading_at(MAPPED, "missing")(0.5, 0.5))
        problems += decode_warning_problems("the frame whose texture file is not there", text, MAPPED, TEXTURE,
                                            MISSING_NEEDLES)
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 四、解不开的形状

    def test_05_the_shapes_this_decoder_refuses_are_magenta_and_named(self):
        problems = []
        for case, needles in (("refused-16bit", BITS_NEEDLES), ("refused-rle-bmp", RLE_NEEDLES)):
            picture = self.picture(case)
            text = str(self.cases[case]["answer"].get("text") or "")
            print("[T166-refused] %s: %s centre=%s, drawn pixels=%d"
                  % (case, MAPPED, tuple(patch_colour(picture, self.rect(), 0.5, 0.5)),
                     drawn_pixels(picture, self.rect())))
            problems += marker_problems("the gpu arm on %r" % case, picture, self.rect(),
                                        self.reading_at(MAPPED, case)(0.5, 0.5))
            problems += decode_warning_problems("the frame of %r" % case, text, MAPPED, TEXTURE, needles)
            for name in ("sphere-multiply", "sphere-add"):
                other = self.reading_at(name, case)(0.5, 0.5)
                problems += material_colour_problems("the gpu arm on %r, the material %r" % (case, name), other,
                                                     self.diffuse[name])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_06_the_rle_tga_and_the_32_bit_bmp_decode_to_the_same_picture_as_the_24_bit_one(self):
        reference = self.picture("quadrants")
        problems = []
        for case in ("rle-tga", "bmp-32"):
            picture = self.picture(case)
            worst, differing = picture_difference(reference, picture)
            print("[T166-decodable] %s vs the 24-bit tga: %d pixel(s) apart, one channel by up to %d"
                  % (case, differing if differing is not None else -1, worst))
            problems += same_picture_problems("the gpu arm on %r" % case, reference, picture)
            text = str(self.cases[case]["answer"].get("text") or "")
            stray = warnings_about(text, MAPPED)
            if stray:
                problems.append("%r decoded, so its frame may not carry a [WARN] line about %r: %s"
                                % (case, MAPPED, fold(" / ".join(stray), 400)))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 五、上下方向

    def test_07_the_two_origin_bits_give_the_same_picture_and_the_first_row_lands_where_the_uv_says(self):
        top = self.picture("origin-top")
        bottom = self.picture("origin-bottom")
        worst, differing = picture_difference(top, bottom)
        print("[T166-origin] the origin bit's two values: %d pixel(s) apart, one channel by up to %d"
              % (differing if differing is not None else -1, worst))
        problems = same_picture_problems("the two values of the TGA origin bit", top, bottom)
        side, rows, found = orientation_halves(self.camera, self.mapped, self.size)
        problems += found
        print("[T166-origin-side] uv.v=0 lands at rows %s of the picture" % (rows,))
        problems += orientation_problems("the gpu arm on the texture with two halves", top, self.rect(),
                                         self.diffuse[MAPPED], side, TOP_HALF, BOTTOM_HALF,
                                         self.reading_at(MAPPED, "origin-top"))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 七、alpha test 比的是贴图 alpha

    def test_09_a_material_below_the_threshold_keeps_its_pixels(self):
        picture = self.picture("opacity")
        rect = self.rect()
        print("[T166-opacity] the copy's %s material carries opacity %.3f and an opaque texture; drawn pixels=%d,"
              " centre=%s" % (MAPPED, self.opacity_written, drawn_pixels(picture, rect),
                              tuple(patch_colour(picture, rect, 0.5, 0.5))))
        problems = low_opacity_problems("the gpu arm on the material whose opacity is 0.4", picture, rect,
                                        self.diffuse[MAPPED], self.opacity_written,
                                        self.reading_at(MAPPED, "opacity")(0.5, 0.5))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 六、门（真窗口这一侧）

    def test_08_the_real_window_host_did_not_warn_about_the_renderer_it_draws_with(self):
        lines = [line for line in self.port.lines if "[WARN]" in line and ("'%s'" % GPU) in line]
        print("[T166-gate-real] %d warning line(s) about %r on the real window: %s"
              % (len(lines), GPU, fold(" / ".join(lines), 300) or "none"))
        self.assertEqual(lines, [], "a host that honours the renderer %r may not warn about it, and this one"
                                   " printed %s" % (GPU, fold(" / ".join(lines), 600)))


class TheHostThatCannotDrawWithTheGpuTest(unittest.TestCase):
    """一台离屏窗口（门建不起设备）：选 gpu 是具名拒绝、不留文件，启动时留一行点名日志并留在 cpu。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t166-offscreen-window")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        model = copy_the_model("offscreen")
        path = os.path.join(case_dir("offscreen"), "the-frame.png")
        cls.loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n"
                                        "mmdm.invoke_operator('open_model', path=%r)\n"
                                        "mmdm.invoke_operator('open_motion', path=%r)\n"
                                        % (model, fixture(MOTION, ".vmd"))})
        cls.state = (cls.op("state", {}) or {}).get("state") or {}
        if os.path.isfile(path):
            os.remove(path)
        cls.target = path
        cls.refusal = cls.op("render_frame", {"output": path, "device": GPU})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def op(cls, name, params):
        return cls.port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                                  "params": dict(params)})

    def test_01_this_host_stayed_on_the_cpu(self):
        print("[T166-gate-offscreen] the cell render_device: %r" % (self.state.get("render_device"),))
        self.assertTrue(self.state, "this host reports no session state at all: %s"
                                    % fold(json.dumps(self.state), 400))
        self.assertNotEqual(self.state.get("render_device"), GPU,
                            "a host that cannot build the drawing pipeline reports %r as the renderer it draws"
                            " with" % (self.state.get("render_device"),))

    def test_02_choosing_the_gpu_is_refused_by_name_and_leaves_no_file(self):
        answer = self.refusal
        said = str((answer or {}).get("refusal") or "") + " " + str((answer or {}).get("text") or "")
        print("[T166-gate-refusal] rc=%r refused=%r: %s"
              % ((answer or {}).get("exit_code"), (answer or {}).get("refused"), fold(said, 400)))
        problems = []
        if (answer or {}).get("exit_code") != 2:
            problems.append("choosing gpu answered rc=%r: a renderer this host cannot honour is a refusal"
                            " (exit code 2), not a crash and not a run" % ((answer or {}).get("exit_code"),))
        if (answer or {}).get("refused") is not True:
            problems.append("the answer does not report itself as a refusal")
        if GPU not in said:
            problems.append("the refusal does not name the renderer it was given")
        if os.path.isfile(self.target):
            problems.append("a refused run left %s on disk: not even half a file is allowed" % self.target)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_host_that_cannot_honour_the_gpu_says_so_by_name_and_stays_on_the_cpu(self):
        lines = [line.strip() for line in self.port.lines if "[WARN]" in line]
        print("[T166-gate-warning] %d [WARN] line(s): %s" % (len(lines), fold(" / ".join(lines), 500)))
        problems = warning_line_problems(lines, GPU, "cpu")
        self.assertEqual(problems, [], "\n".join(problems))


def warning_line_problems(lines, renderer, fallback):
    """启动那一行日志点名了那个渲染器、给了一个理由、并说这一台留在哪一个上 -> [问题]。"""
    named = []
    for line in lines:
        body = line.strip()
        if not body.startswith("[WARN]"):
            continue
        if ("'%s'" % renderer) in body or (" %s " % renderer) in body or body.endswith(renderer):
            named.append(body)
    if not named:
        return ["no [WARN] line names the renderer %r: a host that cannot honour it has to say so by name, and"
                " this one stayed silent (%s)" % (renderer, fold(" / ".join(lines), 500) or "no [WARN] at all")]
    line = named[0]
    problems = []
    if fallback not in line:
        problems.append("the line %r does not name %r, the renderer this host stayed on: a silent fallback is"
                        " what this line exists to stop" % (line, fallback))
    rest = line.replace("[WARN]", "")
    for piece in ("'%s'" % renderer, "'%s'" % fallback):
        rest = rest.replace(piece, "")
    if len(rest.strip()) < 40:
        problems.append("the line %r is too short after the two renderer names to hold a reason: why this host"
                        " cannot honour it is what a reader needs" % line)
    return problems


class TheGateSaysNoWhenThePipelineCannotBeBuiltTest(unittest.TestCase):
    """反证（不需要窗口）：把坏读数喂进上面那同一个判定函数，它们必须红并点名。"""

    DIFFUSE = [0.9, 0.4, 0.2, 1.0]
    #: 这一块公式里不乘材质色的那两项：环境色 + 高光色 × pow(N·H, 幂)（判据自己搭图时用的三个数）。
    ADDITIVE = [12.8, 25.5, 38.3]
    #: toon 采样给的那个标量（同一块上处处一样，因为这一块的四个角共用一个法线）。
    RAMP = 0.5
    RECT = (0, 0, 64, 64)

    def test_a_warning_that_names_nothing_turns_the_gate_criterion_red(self):
        good = ("[WARN] the host asked for the renderer 'gpu' and cannot honour it: the platform plugin"
                " 'offscreen' reports no RHI-based rendering capability; the session keeps drawing with 'cpu'")
        self.assertEqual(warning_line_problems([good], GPU, "cpu"), [], "the control arm is red to begin with")
        problems = warning_line_problems(["[WARN] something went wrong somewhere"], GPU, "cpu")
        self.assertTrue(problems, "a host that said nothing about the renderer it was asked for went green")
        self.assertIn(GPU, "\n".join(problems))
        problems = warning_line_problems(["[WARN] the host asked for the renderer 'gpu' and cannot honour it:"
                                          " no graphics backend here"], GPU, "cpu")
        self.assertTrue(problems, "a line that names no fallback went green")
        self.assertIn(CPU, "\n".join(problems))
        print("[T166-reverse-gate] %s" % problems[0].replace("\n", " "))

    def test_a_missing_log_line_turns_the_named_reason_criterion_red(self):
        good = ("[INFO] a line that is not a warning at all\n"
                "[WARN] render: material 'diffuse-map' texture 'tex/material-facts/diffuse.tga' cannot be"
                " decoded: the TGA of that file is 16 bits per pixel and this decoder reads 24 and 32; this"
                " material is drawn magenta")
        self.assertEqual(decode_warning_problems("the control arm", good, MAPPED, TEXTURE, BITS_NEEDLES), [],
                         "the control arm is red to begin with")
        problems = decode_warning_problems("a frame with no log at all", "", MAPPED, TEXTURE, MISSING_NEEDLES)
        self.assertTrue(problems, "a frame with no log line went green")
        self.assertIn(MAPPED, "\n".join(problems))
        problems = decode_warning_problems("a frame whose line names no path", good, MAPPED, "tex/other.tga",
                                           BITS_NEEDLES)
        self.assertTrue(problems, "a line that names no path went green")
        self.assertIn("tex/other.tga", "\n".join(problems))
        problems = decode_warning_problems("a frame whose line gives the wrong cause", good, MAPPED, TEXTURE,
                                           RLE_NEEDLES)
        self.assertTrue(problems, "a line whose reason is not this file's cause went green")
        print("[T166-reverse-log] %s" % problems[0].replace("\n", " "))

    def test_a_quadrant_that_repeats_another_one_turns_the_multiply_criterion_red(self):
        picture, colours = self.four_quadrants(self.DIFFUSE)
        self.assertEqual(quadrant_problems("the control arm", picture, self.RECT, self.DIFFUSE,
                                           self.quadrant_reading(colours)), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        repeated, other = self.four_quadrants(self.DIFFUSE, texel_of={0: 1})
        problems = quadrant_problems("a doctored frame", repeated, self.RECT, self.DIFFUSE,
                                     self.quadrant_reading(other))
        self.assertTrue(problems, "a picture whose first quadrant repeats the second one's colour went green")
        print("[T166-reverse-quadrants] %s" % problems[0].replace("\n", " "))

    def test_a_colour_that_is_nothing_of_the_sample_turns_it_red(self):
        scarred, colours = self.four_quadrants(self.DIFFUSE, scar={2: (0, 255, 0)})
        problems = quadrant_problems("a doctored frame", scarred, self.RECT, self.DIFFUSE,
                                     self.quadrant_reading(colours))
        self.assertTrue(problems, "a quadrant of a colour that fits nothing the sample wrote went green")
        self.assertIn("bottom-left", "\n".join(problems))
        print("[T166-reverse-scar] %s" % problems[0].replace("\n", " "))

    def test_a_texture_that_is_not_multiplied_by_the_material_turns_it_red(self):
        picture, colours = self.four_quadrants(self.DIFFUSE)
        self.assertEqual(quadrant_problems("the control arm", picture, self.RECT, self.DIFFUSE,
                                           self.quadrant_reading(colours)), [],
                         "the control arm is red to begin with")
        only_texture, plain = self.four_quadrants([1.0, 1.0, 1.0, 1.0])
        problems = quadrant_problems("a frame that carries the texture colour alone", only_texture, self.RECT,
                                     self.DIFFUSE, self.quadrant_reading(plain))
        self.assertTrue(problems, "a frame whose colours are the texture's colour without the material's went"
                                  " green: the criterion would then only judge 'a texture colour appeared'")
        print("[T166-reverse-multiply] %s" % problems[0].replace("\n", " "))

    def test_an_alpha_half_that_was_not_dropped_turns_the_alpha_criterion_red(self):
        cleared = self.alpha_frame(dropped="left")
        self.assertEqual(alpha_problems("the control arm", cleared, self.RECT, self.DIFFUSE,
                                        self.one_colour_reading(self.lit((255, 255, 255)))), [],
                         "the control arm is red to begin with")
        both = self.alpha_frame(dropped=None)
        problems = alpha_problems("a frame whose transparent half was drawn anyway", both, self.RECT, self.DIFFUSE,
                                  self.one_colour_reading(self.lit((255, 255, 255))))
        self.assertTrue(problems, "a frame where the alpha=0 half is still drawn went green")
        self.assertIn("background", "\n".join(problems))
        print("[T166-reverse-alpha] %s" % problems[0].replace("\n", " "))

    def test_a_marker_that_the_material_colour_multiplies_turns_the_criterion_red(self):
        self.assertEqual(marker_problems("the control arm", self.block(self.marked()), self.RECT,
                                         self.reading(self.marked())), [],
                         "the control arm is red to begin with")
        problems = marker_problems("a frame whose marker went through the material's colour",
                                   self.block(self.multiplied()), self.RECT, self.reading(self.multiplied()))
        self.assertTrue(problems, "a marker that was multiplied by the material's colour (green 0 but red and"
                                  " blue no longer equal) went green")
        self.assertIn("multipl", "\n".join(problems))
        print("[T166-reverse-marker] %s" % problems[0].replace("\n", " "))
        own = self.lit((255, 255, 255))
        problems = marker_problems("a frame whose marker carries the material's own colour", self.block(own),
                                   self.RECT, self.reading(own))
        self.assertTrue(problems, "a block in the material's own colour went green as a marker")
        print("[T166-reverse-marker-own] %s" % problems[0].replace("\n", " "))

    def test_a_block_that_the_alpha_test_dropped_turns_the_low_opacity_criterion_red(self):
        kept = self.block(self.blended())
        self.assertEqual(low_opacity_problems("the control arm", kept, self.RECT, self.DIFFUSE, self.OPACITY,
                                              self.reading(self.blended())), [],
                         "the control arm is red to begin with")
        problems = low_opacity_problems("a frame whose low-opacity block was dropped",
                                        self.block(BACKGROUND, fill=BACKGROUND), self.RECT, self.DIFFUSE, self.OPACITY,
                                        self.reading(self.blended()))
        self.assertTrue(problems, "a block that the alpha test dropped went green")
        self.assertIn("0 pixel(s)", "\n".join(problems))
        print("[T166-reverse-opacity] %s" % problems[0].replace("\n", " "))
        solid = self.lit((255, 255, 255))
        problems = low_opacity_problems("a frame whose low-opacity block is solid", self.block(solid), self.RECT,
                                        self.DIFFUSE, self.OPACITY, self.reading(solid))
        self.assertTrue(problems, "a block painted solid went green: the criterion would not see a material that"
                                  " ignored its own opacity")
        print("[T166-reverse-opacity-solid] %s" % problems[0].replace("\n", " "))

    def test_two_origin_values_that_disagree_turn_the_orientation_criterion_red(self):
        one = self.halves("top")
        self.assertEqual(same_picture_problems("the control arm", one, one), [],
                         "the control arm is red to begin with")
        problems = same_picture_problems("two origin bits", one, self.halves("bottom"))
        self.assertTrue(problems, "two pictures that are up and down of one another went green")
        self.assertIn("pixel", "\n".join(problems))
        print("[T166-reverse-origin] %s" % problems[0].replace("\n", " "))

    def test_the_first_row_on_the_wrong_side_turns_the_orientation_criterion_red(self):
        self.assertEqual(orientation_problems("the control arm", self.halves("top"), self.RECT, self.DIFFUSE,
                                              "top", TOP_HALF, BOTTOM_HALF, self.halves_reading("top")), [],
                         "the control arm is red to begin with")
        problems = orientation_problems("a frame that is up and down of the sample", self.halves("bottom"),
                                        self.RECT, self.DIFFUSE, "top", TOP_HALF, BOTTOM_HALF,
                                        self.halves_reading("bottom"))
        self.assertTrue(problems, "a frame whose first row landed on the wrong side went green")
        self.assertIn("uv.v=0", "\n".join(problems))
        print("[T166-reverse-orientation] %s" % problems[0].replace("\n", " "))

    def block(self, colour, fill=None, size=64):
        """画面那一格整块涂成一种颜色（fill=None = 只有中间那一条，四周是背景）。"""
        data = bytearray()
        for y in range(size):
            for _x in range(size):
                inside = fill is None or (size // 4 <= y < 3 * size // 4)
                data += bytes(colour if inside else fill)
        return (size, size, 3, bytes(data))

    def reading(self, pixel):
        """自己搭的一格读数：量到的颜色，以及扣掉那两项之后的残差。"""
        return {"seen": tuple(pixel), "offset": list(self.ADDITIVE),
                "residual": tuple(pixel[channel] - self.ADDITIVE[channel] for channel in range(3))}

    def lit(self, texel, diffuse=None):
        """环境色与高光那一项，加上 材质色 × 贴图色 × ramp，落成 8 位。"""
        material = self.DIFFUSE if diffuse is None else diffuse
        return tuple(int(round(self.ADDITIVE[channel] + 255.0 * self.RAMP * material[channel] * texel[channel] / 255.0))
                     for channel in range(3))

    def marked(self):
        """标记色过同一份光照（基色直接是标记色、不乘材质色）：扣掉那两项之后绿 0、红蓝相等。"""
        return self.lit((255, 0, 255), diffuse=[1.0, 1.0, 1.0, 1.0])

    def multiplied(self):
        """同一档标记，但被材质色乘过（那样红与蓝不再相等）。"""
        return self.lit((255, 0, 255), diffuse=self.DIFFUSE)

    #: 那一份拷贝写进 PMX 的材质不透明度。
    OPACITY = 0.4

    def blended(self, texel=(255, 255, 255)):
        """那一格的颜色按不透明度压到背景上。"""
        lit = self.lit(texel)
        return tuple(int(round(self.OPACITY * lit[channel] + (1.0 - self.OPACITY) * BACKGROUND[channel]))
                     for channel in range(3))

    def one_colour_reading(self, colour):
        """整块都是同一种颜色的图上的读数。"""
        return lambda fx, fy, half=4: self.reading(colour)

    def quadrant_reading(self, colours, size=64):
        """四象限图上的读数：给两个分数，落在哪一格就是哪一种颜色。"""
        def at(fx, fy, half=4):
            x = min(max(int(round(size * fx)), 0), size - 1)
            y = min(max(int(round(size * fy)), 0), size - 1)
            return self.reading(colours[(1 if x >= size // 2 else 0) + (2 if y >= size // 2 else 0)])
        return at

    def halves_reading(self, first_row_side="top"):
        """上下两半那张图上的读数。"""
        upper = self.lit(TOP_HALF if first_row_side == "top" else BOTTOM_HALF)
        lower = self.lit(BOTTOM_HALF if first_row_side == "top" else TOP_HALF)
        return lambda fx, fy, half=4: self.reading(upper if fy < 0.5 else lower)

    def four_quadrants(self, diffuse, texel_of=None, scar=None, size=64):
        """自己搭的一张四象限图：每一格是 材质色 × 那一格的贴图色 × ramp 加那两项。"""
        texel_of = texel_of or {}
        scar = scar or {}
        colours = []
        for slot in range(4):
            if slot in scar:
                colours.append(tuple(scar[slot]))
            else:
                colours.append(self.lit(QUADRANTS[texel_of.get(slot, slot)], diffuse))
        picture = (size, size, 3, bytes(value for y in range(size) for x in range(size)
                                        for value in colours[(1 if x >= size // 2 else 0) +
                                                             (2 if y >= size // 2 else 0)]))
        return picture, colours

    def alpha_frame(self, dropped="left", size=64):
        """自己搭的一张"左半 alpha=0、右半 alpha=255"的图；dropped=None = 两半都画了。"""
        clear = self.lit((255, 255, 255))
        data = bytearray()
        for _y in range(size):
            for x in range(size):
                if dropped == "left" and x < size // 2:
                    data += bytes(BACKGROUND)
                    continue
                data += bytes(clear)
        return (size, size, 3, bytes(data))

    def halves(self, first_row_side="top", size=64):
        """自己搭的一张"上下两半"图：上半是贴图第一行那一半，下半是最后一行那一半。"""
        upper = self.lit(TOP_HALF if first_row_side == "top" else BOTTOM_HALF)
        lower = self.lit(BOTTOM_HALF if first_row_side == "top" else TOP_HALF)
        data = bytearray()
        for y in range(size):
            for _x in range(size):
                data += bytes(upper if y < size // 2 else lower)
        return (size, size, 3, bytes(data))


if __name__ == "__main__":
    unittest.main(verbosity=2)
