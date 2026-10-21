#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: gpu 只在链了界面层的那个程序里（mmdm.exe 没有它，那是链接期事实），而它的真出图只有一台真窗口
#   宿主画得出来：离屏窗口建不出图形后端，一个像素都没有。这一条判的是 gpu 与 cpu 两台渲染器画出来的像素，以及
#   同一份标准模型少一个字节之后画出来的像素。
"""标准模型（miku）与标准动作（lamb）过两台渲染器：gpu 把颜色带进画面、cpu 一个色相都没有、两臂的几何仍在同一
处、声明禁用剔除的那块材质因那一位而多画出来；标准资产缺失时红并给下载入口，不 skip。

判的是外部行为：控制端口那几条答案（退出码、答案里自报的相机摘要、渲染器、预览模式、答案里那几行）、盘上那几
张 PNG 的像素、以及判据自己造的那份 PMX 副本的字节。期望值没有一处抄自产品：色相门槛、像素占比、质心容差与
像素数门槛都是判据这一边的具名常量，读数每次跑都打印出来。

一、前提：同一配置在同一次跑里画两次，两张图逐像素相同（gpu 与 cpu 各一对）。导出预览里世界是帧的函数，实时
    预览有常驻物理拍，同一配置两次启动差 2.24% 的像素（那是既有读数）——所以这一条先把"同一次跑内两次相同"
    自己判出来，不成立时下面两处跨图比较记未判定，不许悄悄放过。
二、gpu 臂那两张里有色相：通道最大与最小之差超过 HUE_FLOOR 的像素占"不是背景"的像素的份额过了
    MIN_HUE_SHARE（miku 的 17 块材质挂着 4 张带 alpha 的贴图与 11 张球面，颜色来自贴图与材质色）。
三、cpu 臂那两张里一个带色相的像素都没有（R、G、B 三格处处相等）：灰模就是灰模。
四、两臂"不是背景"的像素的质心之差，以视口高度为单位 <= CENTROID_TOLERANCE（照 test_152 的 3%：材质没有把
    几何挪走）。
五、PMX 字节里自己找出 draw_flag & 0x01 的那块材质（miku 里是 wing），把整份资产（PMX 与它自己写的 13 张贴图）
    拷到临时目录、只把那一位清掉，得到对照副本；判据自己核对两份 PMX 的字节差只有那一位。相机拉近之后分别画
    一张：原资产上多出来的那一片像素就是"那一位被履行"的证据（像素数门槛 MIN_CLAIM_PIXELS）。同一对副本再绕
    到另一边画两张：那一边材质被身体挡住，同一位只剩不到十分之一——这是同一次跑内的相对事实，也是这一条把
    读数取在会话起始那台相机上的理由（实测：起始相机在角色背后，dx=314 绕过去是角色的正面，那块材质被身体
    遮住，实测差 0~2 个像素；"绕到背后"这一步因此成了对照臂而不是主读数）。
六、标准资产缺失是红不是 skip：把同一个通道指向一个不存在的路径，它必须抛 RequiredAssetMissing（AssertionError
    的一种）、那句话里带下载入口与全部候选路径，而且 unittest.SkipTest 不许算通过。

射程：第二条判的是"贴图与材质把颜色带进了画面"，不是"贴图像不像 MMD"；第三条判的是"cpu 那一份不按材质上色"；
第四条判的是"同一台相机把同一帧的同一份几何放在同一处"；第五条判的是"那一位声明被履行"，不是"这块翅膀的形状
对不对"。这些都不判逐点像素、不判光照公式、不判球面与 toon 的算式、不判"像不像 MMD"。

标准资产上没有一块半透明的材质（17 块的不透明度全是 1），所以混合与绘制顺序这一条只能由判据自己造的样机练，
在这里一个像素都判不到。

成对交付：每条判据旁边都有一条把坏读数喂进同一个判定函数的反证（cpu 那张有一个带色相的像素、gpu 那张一个
色相都没有、质心差过了容差、对照副本与原资产像素数一样、两份 PMX 差两位、缺资产抛的是 SkipTest），外加一次
产品侧真注入：把 gpu 的漫反射贴图槽绑成 1x1 白之后第二条判据当场红（miku 的材质色本身接近白），第三条仍绿。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold  # noqa: E402
from not_judged import NotJudged  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_162_the_material_segments_of_an_instance import read_nullable_index, read_text  # noqa: E402

import ground_truth as gt  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t170-standard-asset")

GPU = "gpu"
CPU = "cpu"

#: 动作有 7191 帧；选一个非 0 的帧，动作就是标准动作本身。
FRAME = 30

#: 显示声明那一份背景色（以画面上量得到的为准：四角都读它）。
BACKGROUND = (63, 63, 63)

#: 带色相的像素：通道最大与最小之差要超过这个数（8 位量化下肉眼可见的染色）。
HUE_FLOOR = 8
#: gpu 那张里带色相的像素占"不是背景"的像素的份额（实测 0.33，门槛取三分之一）。
MIN_HUE_SHARE = 0.10
#: 两臂质心之差，以视口高度为单位（照 test_152 的 3%：实测 0.23%）。
CENTROID_TOLERANCE = 0.03

#: 蓝色家族：蓝是最大的那一档，且与红拉开这个差。头发那张贴图自己就是蓝紫渐变（满幅均值 (138,155,210)），
#: 于是"头发还是蓝的"在画面上有一个不依赖我们那条公式的读法。
BLUE_SEPARATION = 25
#: 头发那几块材质在索引里占 0.264（资产自己写的 index_count）。索引份额不是面积份额（头发细长、还被身体挡掉
#: 一部分），画面里蓝色家族的份额只要到它的一半就算"头发把它的颜色带到了画面上"：实测 0.224。
HAIR_SHARE_OF_THE_SHARE = 0.5

#: 把相机拉近八格（每格 1.2 倍）：那一片像素随面积一起变大，门槛才有余量。
DOLLY_STEPS = 8
#: 那一位声明让这个材质多画出来的像素数（实测 1342，门槛取四分之一）。
MIN_CLAIM_PIXELS = 300
#: 绕到另一边之后同一位的差至多是这一边的十分之一（实测 1 对 1342）。
HIDDEN_SHRINK = 10
#: 绕到另一边：轨道是每一像素 0.01 弧度，314 像素是半圈。
ORBIT_TO_THE_OTHER_SIDE = "314"

#: 答案里自报的那几格。
CAMERA_SHA = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")
QUOTED_FIELD = re.compile(r'([a-z_]+)="([^"]*)"')
DOLLY = re.compile(r"distance (-?[0-9.]+) -> (-?[0-9.]+)")

#: 一段"缺资产"的话里必须有的三样：下载入口（判据从通道里读，不另抄）、全部候选、为什么不 skip。
CANDIDATES_NEEDLE = "candidates searched (in lookup order)"
SKIP_NEEDLE = "why it does not skip like the other assets"
OVERRIDE_NEEDLE = "explicitly given but not there"


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def picture_of(path):
    return png_pixels(path)


# ---------------------------------------------------------------- 像素

def hue_facts(picture, floor=HUE_FLOOR, background=BACKGROUND):
    """这张图里带色相的像素、画出来的像素、以及前者占后者的份额。"""
    width, height, channels, data = picture
    hued = 0
    drawn = 0
    first = None
    for at in range(0, width * height * channels, channels):
        pixel = (data[at], data[at + 1], data[at + 2])
        if max(pixel) - min(pixel) > floor:
            hued += 1
            if first is None:
                first = (pixel, at // channels % width, at // channels // width)
        if pixel != background:
            drawn += 1
    return {"hued": hued, "drawn": drawn, "pixels": width * height, "first": first,
            "share_of_drawn": (hued / float(drawn)) if drawn else 0.0,
            "share_of_picture": hued / float(width * height)}


def hued_share_problems(label, picture, minimum=MIN_HUE_SHARE, floor=HUE_FLOOR, background=BACKGROUND):
    """这张图里带色相的像素够多 -> [问题]。"""
    facts = hue_facts(picture, floor, background)
    if facts["drawn"] == 0:
        return ["%s: not one pixel of this %dx%d picture is anything but the background %s, so whether the"
                " renderer carries a colour into it cannot be read at all"
                % (label, picture[0], picture[1], background)]
    if facts["share_of_drawn"] >= minimum:
        return []
    return ["%s: %d of the %d pixel(s) that are not the background carry a hue (a channel spread above %d),"
            " which is %.4f of them, and at least %.4f are needed: the colour of the textures and of the"
            " materials does not reach this picture"
            % (label, facts["hued"], facts["drawn"], floor, facts["share_of_drawn"], minimum)]


def no_hue_problems(label, picture, background=BACKGROUND):
    """这张图里一个带色相的像素都没有（R、G、B 处处相等）-> [问题]。"""
    facts = hue_facts(picture, floor=0, background=background)
    if facts["hued"] == 0:
        return []
    pixel, x, y = facts["first"]
    return ["%s: %d pixel(s) of this %dx%d picture do not have R == G == B (the first one is %s at %d,%d), and a"
            " grey model has not one pixel with a hue: that renderer is reading colour from somewhere"
            % (label, facts["hued"], picture[0], picture[1], pixel, x, y)]


def blue_family_facts(picture, background=BACKGROUND, separation=BLUE_SEPARATION):
    """画面里"蓝是最大的那一档"的那些像素：条数、占画出来的像素的份额、均值。"""
    width, height, channels, data = picture
    count = 0
    drawn = 0
    sums = [0, 0, 0]
    for at in range(0, width * height * channels, channels):
        pixel = (data[at], data[at + 1], data[at + 2])
        if pixel != background:
            drawn += 1
        if pixel[2] >= pixel[1] >= pixel[0] and pixel[2] - pixel[0] >= separation:
            count += 1
            for channel in range(3):
                sums[channel] += pixel[channel]
    mean = tuple(sum_value / float(count) for sum_value in sums) if count else (0.0, 0.0, 0.0)
    return {"count": count, "drawn": drawn, "mean": mean,
            "share_of_drawn": (count / float(drawn)) if drawn else 0.0}


def blue_hair_problems(label, picture, asset, share_of_the_share=HAIR_SHARE_OF_THE_SHARE,
                       background=BACKGROUND):
    """头发那几块材质（漫反射贴图的名字以 hair 起头）的颜色到达了画面 -> [问题]。

    门槛不是判据挑的一个数：资产自己写着那几块材质占多少条索引，画面里蓝色家族的份额要到它的一半。
    """
    facts = blue_family_facts(picture, background)
    if facts["drawn"] == 0:
        return ["%s: not one pixel of this %dx%d picture is anything but the background %s"
                % (label, picture[0], picture[1], background)]
    hair = hair_materials(asset)
    share = hair["index_share"]
    wanted = share * share_of_the_share
    problems = []
    if facts["share_of_drawn"] < wanted:
        problems.append("%s: %d of the %d pixel(s) that are not the background are blue (blue is the largest"
                        " channel and it is above red by at least %d), which is %.4f of them; the materials whose"
                        " diffuse texture is %s carry %.4f of this asset's indices, so at least %.4f of the picture"
                        " should be blue: those textures' colour does not reach this picture"
                        % (label, facts["count"], facts["drawn"], BLUE_SEPARATION, facts["share_of_drawn"],
                           hair["textures"], share, wanted))
    if not (facts["mean"][2] > facts["mean"][1] >= facts["mean"][0]):
        problems.append("%s: the blue pixels' mean is %s, which is not blue-dominant (blue >= green >= red)"
                        % (label, tuple(round(value, 1) for value in facts["mean"])))
    return problems


def hair_materials(asset):
    """漫反射贴图名字以 hair 起头的那几块材质：它们的名字、一共多少条索引、占总数的多少。"""
    names = []
    indices = 0
    total = 0
    textures = set()
    for material in asset["materials"]:
        total += max(0, material["index_count"])
        slot = material["diffuse_texture"]
        name = asset["textures"][slot] if 0 <= slot < len(asset["textures"]) else ""
        if os.path.basename(name.replace("\\", "/")).startswith("hair"):
            names.append(material["name"])
            indices += max(0, material["index_count"])
            textures.add(name)
    if not names:
        raise AssertionError("this asset declares no material whose diffuse texture is a hair texture (its"
                             " textures are %s)" % sorted(asset["textures"]))
    return {"names": names, "textures": sorted(textures), "indices": indices, "total": total,
            "index_share": (indices / float(total)) if total else 0.0}


def mass_of(picture, background=BACKGROUND):
    """不是背景的那些像素的条数与质心 -> (count, x, y)。"""
    width, height, channels, data = picture
    count = 0
    sum_x = 0.0
    sum_y = 0.0
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) != background:
                count += 1
                sum_x += x
                sum_y += y
    if count == 0:
        return 0, 0.0, 0.0
    return count, sum_x / count, sum_y / count


def centroid_problems(label, first, second, tolerance=CENTROID_TOLERANCE, background=BACKGROUND):
    """两张图上"不是背景"的像素的质心之差，以视口高度为单位 -> [问题]。"""
    first_count, first_x, first_y = mass_of(first, background)
    second_count, second_x, second_y = mass_of(second, background)
    if first_count == 0 or second_count == 0:
        return ["%s: one of the two arms draws nothing but the background (%d / %d pixel(s)), so where they put"
                " the geometry cannot be compared" % (label, first_count, second_count)]
    height = float(first[1])
    apart_x = abs(first_x - second_x) / height
    apart_y = abs(first_y - second_y) / height
    if apart_x <= tolerance and apart_y <= tolerance:
        return []
    return ["%s: the two arms put the model in different places: the centroid of one is (%.1f,%.1f) and of the"
            " other (%.1f,%.1f) in a %dx%d frame, which is (%.4f, %.4f) of the viewport height apart (allowed"
            " %.4f): the material did not move the geometry, so one of the two arms is drawing another frame,"
            " another camera or another instance"
            % (label, first_x, first_y, second_x, second_y, first[0], first[1], apart_x, apart_y, tolerance)]


def same_picture_problems(label, first, second):
    """两张图逐像素相同 -> [问题]。"""
    if first[0] != second[0] or first[1] != second[1]:
        return ["%s: the two draws are %dx%d and %dx%d, so they are not even the same picture"
                % (label, first[0], first[1], second[0], second[1])]
    width, height, channels, data = first
    other = second[3]
    differing = 0
    first_at = None
    for at in range(0, width * height * channels, channels):
        if data[at:at + 3] != other[at:at + 3]:
            differing += 1
            if first_at is None:
                first_at = at // channels
    if differing == 0:
        return []
    return ["%s: the two draws of one and the same configuration differ on %d of %d pixel(s) (%.4f; the first"
            " one is %s at %d,%d against %s): this preview is not a function of its inputs, so every"
            " cross-picture comparison below would be reading the world instead of the material"
            % (label, differing, width * height, differing / float(width * height),
               tuple(data[first_at * channels:first_at * channels + 3]),
               first_at % width, first_at // width, tuple(other[first_at * channels:first_at * channels + 3]))]


def claim_pixels(original, control, background=BACKGROUND):
    """原资产上有、而对照副本上没有的那一片像素，以及两个方向上的分账。"""
    width, height, channels, data = original
    other = control[3]
    facts = {"differing": 0, "original_drawn": 0, "original_background": 0, "control_drawn": 0,
             "control_only": 0}
    for at in range(0, width * height * channels, channels):
        here = tuple(data[at:at + 3])
        there = tuple(other[at:at + 3])
        if here == there:
            continue
        facts["differing"] += 1
        if here != background:
            facts["original_drawn"] += 1
        else:
            facts["original_background"] += 1
        if there != background:
            facts["control_drawn"] += 1
            if here == background:
                facts["control_only"] += 1
    return facts


def claim_problems(label, original, control, floor=MIN_CLAIM_PIXELS, background=BACKGROUND):
    """原资产上多出来的那一片像素够多、而且只往一个方向多 -> [问题]。"""
    if original[0] != control[0] or original[1] != control[1]:
        return ["%s: the two pictures are %dx%d and %dx%d, so what the one byte changes cannot be read"
                % (label, original[0], original[1], control[0], control[1])]
    facts = claim_pixels(original, control, background)
    problems = []
    if facts["differing"] < floor:
        problems.append("%s: clearing the one bit that declares this material unculled changes %d pixel(s)"
                        " (of which %d are drawn in the original asset), and at least %d have to change: either"
                        " that declaration is not honoured at all, or this camera does not see that material"
                        % (label, facts["differing"], facts["original_drawn"], floor))
    if facts["original_background"]:
        problems.append("%s: %d pixel(s) are the background in the original asset and nothing in the copy,"
                        " which cannot be the work of one material's culling flag added to the same scene"
                        % (label, facts["original_background"]))
    if facts["control_only"]:
        problems.append("%s: %d pixel(s) are drawn in the copy and are the background in the original asset:"
                        " adding a surface can never bring the background back, so the two pictures are not one"
                        " scene with one byte between them" % (label, facts["control_only"]))
    return problems


# ---------------------------------------------------------------- 资产字节

def draw_flags(path):
    """PMX 里每块材质的名字、draw_flag 那一格在字节里的偏移、以及它自己的值。"""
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
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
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
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    textures = []
    for _ in range(texture_count):
        value, off = read_text(data, off, encoding)
        textures.append(value)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    materials = []
    for _ in range(material_count):
        name, off = read_text(data, off, encoding)
        _name_en, off = read_text(data, off, encoding)
        off += 16 + 12 + 4 + 12
        at = off
        off += 1
        off += 16 + 4
        diffuse, off = read_nullable_index(data, off, texture_index_size)
        _sphere, off = read_nullable_index(data, off, texture_index_size)
        off += 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _memo, off = read_text(data, off, encoding)
        index_count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        materials.append({"name": name, "offset": at, "draw_flag": data[at], "diffuse_texture": diffuse,
                          "index_count": index_count})
    return {"data": data, "textures": textures, "materials": materials}


def write_control_copy(source, directory):
    """同一份资产、只把"声明禁用剔除"的那几位清掉；贴图按资产自己写的相对路径摆在旁边。"""
    asset = draw_flags(source)
    data = asset["data"]
    cleared = [material for material in asset["materials"] if material["draw_flag"] & 0x01]
    if not cleared:
        raise AssertionError("%s declares not one material with the culling-disabled bit set, so there is no"
                             " declaration to hold this criterion against" % source)
    control = bytearray(data)
    for material in cleared:
        control[material["offset"]] = control[material["offset"]] & ~0x01
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, os.path.basename(source))
    with open(path, "wb") as handle:
        handle.write(bytes(control))
    copied = 0
    for relative in asset["textures"]:
        origin = os.path.join(os.path.dirname(source), *relative.replace("\\", "/").split("/"))
        if not os.path.isfile(origin):
            raise AssertionError("the asset names the texture %r and it is not there (%s), so the copy would be"
                                 " drawn with a marker colour instead of that texture" % (relative, origin))
        target = os.path.join(directory, *relative.replace("\\", "/").split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(origin, "rb") as handle:
            blob = handle.read()
        with open(target, "wb") as handle:
            handle.write(blob)
        copied += 1
    return {"path": path, "names": [material["name"] for material in cleared],
            "offsets": sorted(material["offset"] for material in cleared),
            "original": data, "control": bytes(control), "textures": copied}


def byte_diff_problems(label, original, control, offsets):
    """两份 PMX 的字节差只有被清掉的那几位 -> [问题]。"""
    problems = []
    if len(original) != len(control):
        return ["%s: the two assets are %d and %d byte(s) long, so they are not one asset with one bit between"
                " them" % (label, len(original), len(control))]
    differing = [at for at in range(len(original)) if original[at] != control[at]]
    expected = sorted(offsets)
    if differing != expected:
        problems.append("%s: the bytes that differ are at %s and the bits this copy was meant to clear sit at"
                        " %s: the two pictures below would differ by more than that one declaration"
                        % (label, _first_few(differing), _first_few(expected)))
    for at in expected:
        if at < len(original) and original[at] ^ control[at] != 0x01:
            problems.append("%s: the byte at %d differs by 0x%02x and only the one bit 0x01 is allowed to"
                            " differ" % (label, at, original[at] ^ control[at]))
    return problems


def _first_few(values, count=8):
    return "[%s]" % ", ".join(str(value) for value in values[:count]) + (" ..." if len(values) > count else "")


# ---------------------------------------------------------------- 答案

def camera_of(answer):
    found = CAMERA_SHA.search(str((answer or {}).get("text") or ""))
    return found.group(1) if found else ""


def fields_of(answer):
    """那一条 [OK] render_frame 行里带引号或裸写的几格。"""
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return dict(QUOTED_FIELD.findall(body))
    return {}


def preview_of(answer):
    return ((answer or {}).get("state") or {}).get("preview")


def renderer_problems(label, answer, expected):
    """画这张图的是哪一个渲染器，这一帧是在哪一个预览里画的 -> [问题]。"""
    if (answer or {}).get("exit_code") != 0:
        return ["%s: the request did not draw at all (rc=%r): %s"
                % (label, (answer or {}).get("exit_code"), fold(json.dumps(answer), 700))]
    problems = []
    got = fields_of(answer).get("renderer")
    if got != expected:
        problems.append("%s: the answer names the renderer %r and this arm asks for %r: %s"
                        % (label, got, expected, fold(str((answer or {}).get("text")), 600)))
    preview = preview_of(answer)
    if preview != "export":
        problems.append("%s: this frame was drawn in the preview %r and the export preview is the one whose"
                        " world is a function of the frame (the real-time one carries a resident physics beat)"
                        % (label, preview))
    return problems


def camera_identity_problems(label, drawn_sha, reading_sha):
    """两张图是不是同一台相机画的 -> [问题]。"""
    if not drawn_sha:
        return ["%s: the answer names no camera at all, so the two pictures cannot be tied to one camera"
                % label]
    if drawn_sha != reading_sha:
        return ["%s: one picture was drawn by the camera %s and the other by %s: the one bit below would be"
                " read across two different cameras" % (label, drawn_sha, reading_sha)]
    return []


def dolly_of(answer):
    found = DOLLY.search(str((answer or {}).get("text") or ""))
    if not found:
        return None, None
    return float(found.group(1)), float(found.group(2))


def dolly_problems(label, answer):
    """相机真的拉近了 -> [问题]。"""
    before, after = dolly_of(answer)
    if after is None:
        return ["%s: the zoom answered no distance at all, so 'the camera really came closer' cannot be read: %s"
                % (label, fold(json.dumps(answer), 600))]
    if after < before:
        return []
    return ["%s: the zoom left the camera at a distance of %s (from %s), so it did not come closer and the"
            " material below is the same size it was" % (label, after, before)]


# ---------------------------------------------------------------- 缺资产那一条通道

def asset_channel_problems(label, fetch, wanted, url, needles=(CANDIDATES_NEEDLE, SKIP_NEEDLE,
                                                                  OVERRIDE_NEEDLE)):
    """把这条通道指到一个不存在的路径上：它必须红、并说出从哪里取回来 -> [问题]。"""
    try:
        found = fetch()
    except unittest.SkipTest as skipped:
        return ["%s: the channel skipped instead of going red (%s): a standard asset that skips turns this"
                " whole class of coverage into zero while the skip census looks like one case fewer" % (label, skipped)]
    except gt.RequiredAssetMissing as missing:
        text = str(missing)
        problems = []
        if wanted not in text:
            problems.append("%s: the sentence never names the path it was given (%s): %s"
                            % (label, wanted, fold(text, 900)))
        if url not in text:
            problems.append("%s: the sentence carries no way to fetch the asset (no %s): %s"
                            % (label, url, fold(text, 900)))
        for needle in needles:
            if needle not in text:
                problems.append("%s: the sentence is missing %r, so it is not the refusal this channel is"
                                " supposed to give: %s" % (label, needle, fold(text, 900)))
        return problems
    except AssertionError as other:
        return ["%s: the channel went red, but with something that is not a RequiredAssetMissing (%r): a"
                " reader cannot tell a broken environment from a missing model" % (label, other)]
    return ["%s: the channel answered %r for a path that is not there: it has to go red"
            % (label, found)]


def missing_asset_over_env(variable, fetch, path):
    """把那一格环境变量指到 path 上再走这条通道，走完原样放回去。"""
    saved = os.environ.get(variable)
    os.environ[variable] = path
    try:
        return fetch()
    finally:
        if saved is None:
            os.environ.pop(variable, None)
        else:
            os.environ[variable] = saved


class TheStandardAssetThroughBothRenderersTest(unittest.TestCase):
    """一个窗口、一个会话：同一帧两次同配置、两臂各一张、拉近之后的原资产 / 对照副本 / 再一份原资产、另一边一对。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.model = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.copy = write_control_copy(cls.model, os.path.join(TMP, "control"))
        cls.port = Port(label="t170-standard-asset", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.pictures = {}
        cls.answers = {}
        cls.arm_answers = []
        cls.load(cls.model)
        cls.first = {device: cls.render("first-%s.png" % device, device) for device in (GPU, CPU)}
        cls.second = {device: cls.render("second-%s.png" % device, device) for device in (GPU, CPU)}
        cls.dolly = cls.op("move_camera", {"gesture": "zoom", "steps": DOLLY_STEPS})
        cls.claim = {"original": cls.render("claim-original.png", GPU)}
        cls.load(cls.copy["path"])
        cls.dolly_of_the_copy = cls.op("move_camera", {"gesture": "zoom", "steps": DOLLY_STEPS})
        cls.claim["control"] = cls.render("claim-control.png", GPU)
        cls.load(cls.model)
        cls.dolly_again = cls.op("move_camera", {"gesture": "zoom", "steps": DOLLY_STEPS})
        cls.claim["original again"] = cls.render("claim-original-again.png", GPU)
        cls.load(cls.model)
        cls.orbit = cls.op("move_camera", {"gesture": "orbit", "dx": ORBIT_TO_THE_OTHER_SIDE, "dy": "0"})
        cls.other_side = {"original": cls.render("other-original.png", GPU)}
        cls.load(cls.copy["path"])
        cls.orbit_of_the_copy = cls.op("move_camera", {"gesture": "orbit", "dx": ORBIT_TO_THE_OTHER_SIDE,
                                                      "dy": "0"})
        cls.other_side["control"] = cls.render("other-control.png", GPU)
        cls.pictures = {
            "first": {device: cls.picture_of_arm(cls.first[device]) for device in (GPU, CPU)},
            "second": {device: cls.picture_of_arm(cls.second[device]) for device in (GPU, CPU)},
            "claim": {name: cls.picture_of_arm(arm) for name, arm in cls.claim.items()},
            "other side": {name: cls.picture_of_arm(arm) for name, arm in cls.other_side.items()},
        }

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
    def load(cls, model):
        answer = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                            "mmdm.invoke_operator('open_motion', path=%r)\n"
                            "mmdm.invoke_operator('set_preview', name='export')\n"
                            "mmdm.invoke_operator('set_frame', frame=%d)\n"
                            % (model, cls.motion, FRAME))
        if not (answer or {}).get("ok"):
            raise AssertionError("the standard asset never got loaded, so every arm below draws nothing: %s"
                                 % fold(json.dumps(answer), 900))
        #   三个叠加层开关关掉：画面里除了模型就只剩背景，色相与"不是背景"的像素才说得清。
        turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so every picture below"
                                 " would carry the grid and the axes: %s" % fold(json.dumps(turned), 700))

    @classmethod
    def render(cls, name, device):
        path = out_path(name)
        if os.path.isfile(path):
            os.remove(path)
        return {"answer": cls.op("render_frame", {"output": path, "device": device}), "path": path}

    @classmethod
    def picture_of_arm(cls, arm):
        answer = arm["answer"]
        if (answer or {}).get("exit_code") != 0:
            raise AssertionError("an arm of the standard asset did not draw at all: %s"
                                 % fold(json.dumps(answer), 900))
        if not os.path.isfile(arm["path"]):
            raise AssertionError("an arm of the standard asset left no picture at %s: %s"
                                 % (arm["path"], fold(json.dumps(answer), 700)))
        return picture_of(arm["path"])

    # ------------------------------------------------------------ 前提

    def premise_problems(self):
        problems = []
        for device in (GPU, CPU):
            problems += same_picture_problems("the %s arm, one configuration drawn twice" % device,
                                              self.pictures["first"][device],
                                              self.pictures["second"][device])
        return problems

    def require_premise(self):
        problems = self.premise_problems()
        if problems:
            raise NotJudged("two draws of one configuration are not the same picture in this run, so every"
                            " cross-picture comparison of this module would be reading the world instead of"
                            " the material: " + " | ".join(problems))

    def test_01_one_configuration_drawn_twice_is_the_same_picture(self):
        problems = self.premise_problems()
        for device in (GPU, CPU):
            facts = hue_facts(self.pictures["first"][device])
            count, x, y = mass_of(self.pictures["first"][device])
            print("[T170-premise-%s] %dx%d drawn=%d hued=%d centroid=(%.1f,%.1f); one configuration drawn"
                  " twice: %d differing pixel(s)"
                  % (device, self.pictures["first"][device][0], self.pictures["first"][device][1],
                     count, facts["hued"], x, y,
                     _differing(self.pictures["first"][device], self.pictures["second"][device])))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 第一条

    def test_02_the_gpu_arm_carries_a_hue_into_the_picture(self):
        arm = self.first[GPU]
        problems = renderer_problems("the gpu arm", arm["answer"], GPU)
        facts = hue_facts(self.pictures["first"][GPU])
        print("[T170-hue-gpu] %dx%d drawn=%d hued=%d share_of_drawn=%.4f share_of_picture=%.4f (floor %d,"
              " at least %.4f of the drawn pixels)"
              % (self.pictures["first"][GPU][0], self.pictures["first"][GPU][1], facts["drawn"], facts["hued"],
                 facts["share_of_drawn"], facts["share_of_picture"], HUE_FLOOR, MIN_HUE_SHARE))
        problems += hued_share_problems("the gpu arm", self.pictures["first"][GPU])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_cpu_arm_has_no_hue_at_all(self):
        arm = self.first[CPU]
        problems = renderer_problems("the cpu arm", arm["answer"], CPU)
        facts = hue_facts(self.pictures["first"][CPU], floor=0)
        gpu = hue_facts(self.pictures["first"][GPU])
        print("[T170-hue-cpu] %dx%d drawn=%d pixel(s) with R != G or G != B = %d; share_of_drawn=%.4f"
              " (the same frame drawn by the gpu arm: %d pixel(s), %.4f)"
              % (self.pictures["first"][CPU][0], self.pictures["first"][CPU][1], facts["drawn"], facts["hued"],
                 facts["share_of_drawn"], gpu["hued"], gpu["share_of_drawn"]))
        problems += no_hue_problems("the cpu arm", self.pictures["first"][CPU])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 第二条

    def test_04_the_two_arms_keep_the_geometry_in_the_same_place(self):
        self.require_premise()
        problems = []
        gpu_camera = camera_of(self.first[GPU]["answer"])
        cpu_camera = camera_of(self.first[CPU]["answer"])
        problems += camera_identity_problems("the two arms of one frame", gpu_camera, cpu_camera)
        problems += centroid_problems("the two arms of one frame", self.pictures["first"][GPU],
                                      self.pictures["first"][CPU])
        gpu_count, gpu_x, gpu_y = mass_of(self.pictures["first"][GPU])
        cpu_count, cpu_x, cpu_y = mass_of(self.pictures["first"][CPU])
        height = float(self.pictures["first"][GPU][1])
        print("[T170-centroid] gpu (%d pixel(s)) centroid=(%.2f,%.2f); cpu (%d pixel(s)) centroid=(%.2f,%.2f);"
              " apart (%.4f, %.4f) of the viewport height (allowed %.4f); camera %s / %s"
              % (gpu_count, gpu_x, gpu_y, cpu_count, cpu_x, cpu_y, abs(gpu_x - cpu_x) / height,
                 abs(gpu_y - cpu_y) / height, CENTROID_TOLERANCE, gpu_camera[:12], cpu_camera[:12]))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 第三条

    def test_05_the_material_that_disables_culling_keeps_its_far_side(self):
        self.require_premise()
        problems = byte_diff_problems("the control copy", self.copy["original"], self.copy["control"],
                                      self.copy["offsets"])
        for label, arm in (("the claim, the original asset", self.claim["original"]),
                           ("the claim, the copy", self.claim["control"]),
                           ("the claim, the original asset again", self.claim["original again"]),
                           ("the other side, the original asset", self.other_side["original"]),
                           ("the other side, the copy", self.other_side["control"])):
            problems += renderer_problems(label, arm["answer"], GPU)
        problems += dolly_problems("the camera in front of the material", self.dolly)
        problems += dolly_problems("the camera in front of the material in the copy", self.dolly_of_the_copy)
        problems += dolly_problems("the camera in front of the material again", self.dolly_again)
        problems += same_picture_problems("the original asset, drawn twice through two loads",
                                          self.pictures["claim"]["original"],
                                          self.pictures["claim"]["original again"])
        problems += camera_identity_problems(
            "the original asset and the copy",
            camera_of(self.claim["original"]["answer"]),
            camera_of(self.claim["control"]["answer"]))
        problems += camera_identity_problems(
            "the original asset drawn twice",
            camera_of(self.claim["original"]["answer"]),
            camera_of(self.claim["original again"]["answer"]))
        facts = claim_pixels(self.pictures["claim"]["original"], self.pictures["claim"]["control"])
        other_way = claim_pixels(self.pictures["other side"]["original"], self.pictures["other side"]["control"])
        print("[T170-claim] %dx%d: clearing the culling bit of %s (byte offset %s) leaves %d differing pixel(s);"
              " the original asset draws %d of them, the copy is the background on %d, and the copy draws %d"
              " pixel(s) where the original is the background"
              % (self.pictures["claim"]["original"][0], self.pictures["claim"]["original"][1],
                 ", ".join(self.copy["names"]), self.copy["offsets"], facts["differing"],
                 facts["original_drawn"], facts["differing"] - facts["control_drawn"], facts["control_only"]))
        print("[T170-claim-other-side] the same pair of assets from the other side of that material: %d"
              " differing pixel(s) (%.4f of the ones this side shows; the material is hidden behind the body"
              " there)"
              % (other_way["differing"], other_way["differing"] / float(max(facts["differing"], 1))))
        problems += claim_problems("the material that declares culling disabled",
                                   self.pictures["claim"]["original"], self.pictures["claim"]["control"])
        if other_way["differing"] * HIDDEN_SHRINK > facts["differing"]:
            problems.append("the same one bit changes %d pixel(s) with the material towards the camera and %d"
                            " with the body in front of it (only a factor of %.1f, and at least a factor of %d"
                            " is needed): the difference is not tied to that material's far side, so what it"
                            " measures is something else"
                            % (facts["differing"], other_way["differing"],
                               facts["differing"] / float(max(other_way["differing"], 1)), HIDDEN_SHRINK))
        if other_way["control_only"]:
            problems.append("%d pixel(s) are drawn in the copy and are the background in the original asset on"
                            " the other side as well: the two pictures are not one scene with one byte between"
                            " them" % other_way["control_only"])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 第四条

    # ------------------------------------------------------------ 第六条（贴图那一半）

    def test_07_the_blue_hair_reaches_the_picture(self):
        """头发那几块材质的漫反射贴图是蓝紫渐变（资产自己的字节），画面上它们必须还是蓝的。"""
        asset = draw_flags(self.model)
        hair = hair_materials(asset)
        facts = blue_family_facts(self.pictures["first"][GPU])
        print("[T170-blue-hair] %s textures=%s indices=%d of %d (%.4f); the picture: %d blue pixel(s) of %d"
              " (%.4f, at least %.4f) mean=%s"
              % (hair["names"], hair["textures"], hair["indices"], hair["total"], hair["index_share"],
                 facts["count"], facts["drawn"], facts["share_of_drawn"],
                 hair["index_share"] * HAIR_SHARE_OF_THE_SHARE,
                 tuple(round(value, 1) for value in facts["mean"])))
        problems = blue_hair_problems("the gpu arm", self.pictures["first"][GPU], asset)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_06_a_missing_standard_asset_goes_red_and_says_where_to_get_it(self):
        cases = (("the model", "MMDM_TDA_MIKU", gt.require_miku, gt.MIKU_DOWNLOAD_URL),
                 ("the motion", "MMDM_LAMB_FILE", gt.require_lamb, gt.LAMB_DOWNLOAD_URL))
        problems = []
        for label, variable, fetch, url in cases:
            absent = os.path.join(TMP, "not-there", "no-such-asset-" + label.replace(" ", "-"))
            if os.path.exists(absent):
                os.remove(absent)
            raised = {}
            guarded = _capture(fetch, variable, absent, raised)
            problems += asset_channel_problems(label, guarded, absent, url)
            print("[T170-missing-%s] %s=%s -> %s: %s"
                  % (label.replace(" ", "-"), variable, absent, raised.get("type", "nothing"),
                     fold(raised.get("text", ""), 1200)))
        self.assertEqual(problems, [], "\n".join(problems))


def _differing(first, second):
    width, height, channels, data = first
    other = second[3]
    return sum(1 for at in range(0, width * height * channels, channels)
               if data[at:at + 3] != other[at:at + 3])


def _capture(fetch, variable, absent, raised):
    """走一次那条通道，把它抛出来的东西原文记下来（判词与原文一起打印）。"""

    def guarded():
        try:
            return missing_asset_over_env(variable, fetch, absent)
        except BaseException as error:  # noqa: BLE001  原文要一字不差地留下来
            raised["type"] = type(error).__name__
            raised["text"] = str(error)
            raise
    return guarded


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证：把坏读数喂进同一个判定函数，它们必须红并点名读到的是什么。"""

    #: 一小块画在背景上的图（中间一条竖条），用来造坏读数。
    def picture_of(self, bands, width=120, height=60, background=BACKGROUND):
        step = width // len(bands)
        data = bytearray()
        for y in range(height):
            for x in range(width):
                inside = height // 4 <= y < height - height // 4
                colour = bands[min(x // step, len(bands) - 1)] if inside else None
                data += bytes(colour or background) + b"\xff"
        return (width, height, 4, bytes(data))

    def test_a_hued_pixel_in_the_cpu_arm_turns_the_grey_criterion_red_and_names_it(self):
        grey = self.picture_of([(85, 85, 85), (85, 85, 85), (85, 85, 85)])
        self.assertEqual(no_hue_problems("the control arm", grey), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        doctored = self.picture_of([(85, 85, 85), (200, 40, 40), (85, 85, 85)])
        problems = no_hue_problems("the cpu arm, a doctored frame", doctored)
        self.assertTrue(problems, "a cpu frame with one coloured pixel went green")
        self.assertIn("(200, 40, 40)", "\n".join(problems))
        print("[T170-reverse-cpu-hue] %s" % problems[0])

    def test_a_gpu_arm_without_a_hue_turns_the_colour_criterion_red(self):
        hued = self.picture_of([(200, 120, 40), (40, 160, 220), (200, 120, 40)])
        self.assertEqual(hued_share_problems("the control arm", hued), [],
                         "the control arm is red to begin with")
        flat = self.picture_of([(120, 120, 120), (200, 200, 200), (90, 90, 90)])
        problems = hued_share_problems("the gpu arm, a doctored frame", flat, minimum=0.10)
        self.assertTrue(problems, "a gpu frame without a single hued pixel went green")
        self.assertIn("at least 0.1000", "\n".join(problems))
        print("[T170-reverse-gpu-hue] %s" % problems[0])

    def test_a_centroid_that_moved_turns_the_place_criterion_red(self):
        here = self.picture_of([(200, 200, 200), None, (200, 200, 200)])
        self.assertEqual(centroid_problems("the control arm", here, here), [], "the control arm is red to begin"
                         " with")
        moved = self.picture_of([None, (200, 200, 200), (200, 200, 200)])
        problems = centroid_problems("the two arms", here, moved)
        self.assertTrue(problems, "two pictures whose mass sits in different places went green")
        self.assertIn("apart", "\n".join(problems))
        print("[T170-reverse-centroid] %s" % problems[0])

    def test_a_copy_that_draws_the_same_pixels_turns_the_claim_criterion_red(self):
        original = self.picture_of([(200, 200, 200), (60, 60, 60), (90, 90, 90)])
        copy = self.picture_of([(200, 200, 200), None, (90, 90, 90)])
        self.assertEqual(claim_problems("the control arm", original, copy, floor=16), [],
                         "the control arm is red to begin with")
        problems = claim_problems("the material that declares culling disabled", original, original)
        self.assertTrue(problems, "a copy that draws exactly the same picture as the original went green")
        self.assertIn("at least %d have to change" % MIN_CLAIM_PIXELS, "\n".join(problems))
        print("[T170-reverse-claim] %s" % problems[0])

    def test_a_copy_that_differs_by_more_than_one_bit_turns_the_byte_criterion_red(self):
        original = bytes(range(32))
        control = bytearray(original)
        control[7] = control[7] ^ 0x01
        self.assertEqual(byte_diff_problems("the control arm", original, bytes(control), [7]), [],
                         "the control arm is red to begin with")
        control[9] = control[9] ^ 0x04
        problems = byte_diff_problems("the copy", original, bytes(control), [7])
        self.assertTrue(problems, "two assets that differ at two bytes went green")
        self.assertIn("9", "\n".join(problems))
        print("[T170-reverse-bytes] %s" % problems[0].replace("\n", " "))

    def test_a_channel_that_skips_turns_the_missing_asset_criterion_red(self):
        def skips():
            raise unittest.SkipTest("the standard asset is not on this machine")

        problems = asset_channel_problems("the model", skips, "/nowhere/miku.pmx", gt.MIKU_DOWNLOAD_URL)
        self.assertTrue(problems, "a channel that skipped instead of going red went green")
        self.assertIn("skipped instead of going red", "\n".join(problems))
        print("[T170-reverse-skip] %s" % problems[0])

    def test_a_picture_that_is_white_where_the_hair_is_turns_the_blue_criterion_red(self):
        asset = {"materials": [{"name": "hair00", "diffuse_texture": 0, "index_count": 60},
                               {"name": "skin", "diffuse_texture": 1, "index_count": 40}],
                 "textures": ["hair_MikuAp.tga", "body00_MikuAp.tga"]}
        picture = (4, 4, 4, bytes([255, 255, 255, 255] * 16))
        problems = blue_hair_problems("a picture that is white all over", picture, asset)
        print("[T170-reverse-blue-hair] %s: %s"
              % (tuple(round(value, 1) for value in blue_family_facts(picture)["mean"]),
                 problems[0] if problems else "no problem (wanted one)"))
        self.assertTrue(problems, "a picture that carries no blue at all went through the blue-hair criterion")
        self.assertIn("those textures' colour does not reach this picture", " ".join(problems))

    def test_the_same_picture_criterion_catches_one_changed_pixel(self):
        picture = self.picture_of([(85, 85, 85), (85, 85, 85), (85, 85, 85)])
        self.assertEqual(same_picture_problems("the control arm", picture, picture), [],
                         "the control arm is red to begin with")
        changed = bytearray(picture[3])
        changed[(picture[1] // 2 * picture[0] + picture[0] // 2) * 4 + 1] = 90
        problems = same_picture_problems("the premise", picture, (picture[0], picture[1], 4, bytes(changed)))
        self.assertTrue(problems, "two draws that differ on one pixel went green")
        self.assertIn("1 of", "\n".join(problems))
        print("[T170-reverse-premise] %s" % problems[0].replace("\n", " "))


if __name__ == "__main__":
    unittest.main(verbosity=2)
