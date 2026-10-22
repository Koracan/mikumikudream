#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一盏世界空间的方向光与一张 toon ramp：判据算期望值时要用的那几件事。

产品那一侧只有一盏方向光（spec 写着它，方向就是那组数），toon ramp 沿 v 变化、另一个坐标钉在 0.5。
这里把"照上去之后这一格该是什么颜色"写成纯函数：半程向量、高光的幂、加算的那两项（环境色与高光），
以及 ramp 按 v 取样。判据从资产的字节里读材质与几何、从产品自报的读数里读相机 eye，再把它们喂进来。

ramp 的取样坐标是 0.5 - 0.5·N·L（ramp_coordinate 那一支），于是正对灯的表面取到 v = 0。这一条是资产的
事实、不是本仓的选择：MMD 自带的那十张 ramp 与标准资产自带的那三张，亮端都在 v = 0 这一侧。

这里不放产品自己的常量（生成那张渐变的两端、取样轴的那个方向）：需要它们的地方，判据都比的是同一次
跑内的关系，或者比"材质色乘某个标量"这种不带绝对值的形状。
"""
import math
import struct

#: spec 的那一盏世界空间的方向光：方向按它写下的那一组数归一化。
LIGHT = (0.35, 0.80, -0.45)
LIGHT_UNIT = None


def normalized(vector):
    length = math.sqrt(sum(value * value for value in vector))
    if length <= 0.0:
        raise AssertionError("a zero vector cannot have a direction")
    return tuple(value / length for value in vector)


LIGHT_UNIT = normalized(LIGHT)


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def subtract(left, right):
    return tuple(a - b for a, b in zip(left, right))


def add(left, right):
    return tuple(a + b for a, b in zip(left, right))


def scaled(vector, factor):
    return tuple(value * factor for value in vector)


def saturate(value):
    return 0.0 if value < 0.0 else (1.0 if value > 1.0 else value)


def ramp_coordinate(normal):
    """toon ramp 取样轴上那一个坐标：0.5 - 0.5·N·L（正对灯的表面取到 v = 0，亮端在那里）。"""
    return 0.5 - 0.5 * dot(normalized(normal), LIGHT_UNIT)


def half_vector(world, eye):
    """表面指向相机的那一支与灯那一支的中间方向：H = normalize(L + V)，V = normalize(eye - p)。"""
    to_camera = normalized(subtract(tuple(eye), tuple(world)))
    return normalized(add(LIGHT_UNIT, to_camera))


def highlight_strength(normal, world, eye, power):
    """Blinn-Phong 的那一项：pow(max(dot(N, H), 0), power)；幂不大于 0 时没有高光。"""
    if not (power > 0.0):
        return 0.0
    strength = saturate(dot(normalized(tuple(normal)), half_vector(world, eye)))
    return strength ** power


def additive_term(material, normal, world, eye):
    """公式里不乘基色的那一项：高光色乘它自己的幂。

    环境色不在这一支里：产品不把它加成一份白（PMX 里几乎每个材质都写 0.5，整份加到每个通道上会把整张
    画面冲成白——那一条读数在 test_171 里，素材是标准资产的 0.5 与一张满值灰）。这里的样机都把环境色
    写成 0，所以这一支对它们的期望值没有影响。
    """
    strength = highlight_strength(normal, world, eye, material["specular_power"])
    return [material["specular"][channel] * strength for channel in range(3)]


def shade(material, normal, world, eye, base):
    """出射 = 基色 × ramp + 高光色 × pow(N·H, 幂)，落成 8 位。

    base 是这一格乘在 ramp 上的那一支（材质色 × 贴图色，或者解不开时那个标记色）。
    """
    additive = additive_term(material, normal, world, eye)
    return [int(round(255.0 * saturate(additive[channel] + base[channel] * material["ramp"][channel])))
            for channel in range(3)]


def world_point(block, fraction_x, fraction_y):
    """画面矩形上的一格对应的世界坐标：这一块是常 z 的轴对齐方块，两个方向都是线性的。

    画面 y 向下、世界 y 向上，所以 fraction_y = 0 是这一块的顶边。
    """
    positions = [vertex["position"] for vertex in block["vertices"]]
    zs = {round(position[2], 6) for position in positions}
    if len(zs) != 1:
        raise AssertionError("this block is not a flat quad at one depth (%s), so a picture patch cannot be"
                             " turned back into a world point" % sorted(zs))
    xs = [position[0] for position in positions]
    ys = [position[1] for position in positions]
    return (min(xs) + (max(xs) - min(xs)) * fraction_x,
            min(ys) + (max(ys) - min(ys)) * (1.0 - fraction_y),
            positions[0][2])


def ramp_value_at(rows, v):
    """ramp 在 u = 0.5、v 处取到的那一格：沿 v 线性过滤，行按自上而下排。"""
    height = len(rows)
    if height == 0:
        raise AssertionError("this ramp has no rows at all")
    position = v * height - 0.5
    low = int(math.floor(position))
    fraction = position - low
    first = rows[min(max(low, 0), height - 1)]
    second = rows[min(max(low + 1, 0), height - 1)]
    column = len(first) // 2
    return tuple(first[column][channel] * (1.0 - fraction) + second[column][channel] * fraction
                 for channel in range(3))


def read_tga_rgb(path):
    """判据自己写下去的那张 24/32 位未压缩 tga，读回自上而下的 RGB 行。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if len(data) < 18:
        raise AssertionError("%s is too short to be a TGA" % path)
    identifier_size = data[0]
    image_type = data[2]
    width = struct.unpack_from("<H", data, 12)[0]
    height = struct.unpack_from("<H", data, 14)[0]
    bits = data[16]
    descriptor = data[17]
    if image_type != 2 or bits not in (24, 32):
        raise AssertionError("%s is not a 24/32 bit uncompressed TGA (type %d, %d bits)"
                             % (path, image_type, bits))
    per_pixel = bits // 8
    at = 18 + identifier_size
    rows = []
    for _row in range(height):
        line = []
        for _column in range(width):
            blue, green, red = data[at], data[at + 1], data[at + 2]
            line.append((red, green, blue))
            at += per_pixel
        rows.append(line)
    if not (descriptor & 0x20):
        rows.reverse()
    return rows
