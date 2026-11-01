#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读一张 PNG 的那几件共用尺子：像素的众数色、色相计数、地上那片灰的像素数。

窗口与帧的判据都拿它量同一张图，所以它只有一份；这里不判任何事。
"""
import collections
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CLI_ENV = "MMDM_CLI_EXE"

# 显示声明那一份背景色（cpu_render/display_options.h；以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)

# 两条臂共用的那份样机与帧：模型自带的那条动作没有相机关键帧，于是两个臂用的是同一台缺省相机。
MODEL = "two-material-faces"
MOTION = "single-joint-pendulum"
FRAME = 5

# 一根轴在这个尺寸的画面里是几十个像素；一个偶然的像素不是一条线。
MIN_AXIS_PIXELS = 16
# 网格铺在画面下方那片地上（那一带没有模型），那里的灰色像素是网格真的画了的读数。
FLOOR_BAND = 200
MIN_GRID_PIXELS = 1000


def cli_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if not os.path.isfile(explicit):
            raise AssertionError("$%s was given explicitly but it is not a file: %s" % (CLI_ENV, explicit))
        return explicit
    path = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(path):
        raise AssertionError("%s is not there: the program under test is the product of mise run build"
                             " (a missing criterion is red, not a skip)" % path)
    return path


def run_cli(*argv):
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def colours_of(picture):
    width, height, channels, data = picture
    return collections.Counter(zip(data[0::channels], data[1::channels], data[2::channels]))


def hue_counts(colours):
    red = green = blue = 0
    for (r, g, b), count in colours.items():
        if r > 1.5 * b and r > 1.5 * g and r > 60:
            red += count
        elif g > 1.5 * r and g > 1.5 * b and g > 60:
            green += count
        elif b > 1.5 * r and b > 1.5 * g and b > 60:
            blue += count
    return red, green, blue


def floor_grey(picture):
    width, height, channels, data = picture
    count = 0
    for y in range(height - FLOOR_BAND, height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            r, g, b = data[at], data[at + 1], data[at + 2]
            if (r, g, b) != BACKGROUND and r == g == b:
                count += 1
    return count
