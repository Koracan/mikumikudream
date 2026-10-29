#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：两条路蒙同一帧，逐像素相同。

判的是产品自己报出来的读数与它写下的两张 PNG：skin_arms 这条入口在同一块设备、同一台相机、同一份
材质与同一个片元着色器下把同一帧画两遍——一遍把蒙皮交给顶点着色器（静置网格 + 这一拍的骨矩阵流），
一遍把 CPU 蒙好的顶点当作静置网格交上去（骨权重全零，顶点着色器原样放过）。两臂只差顶点阶段，所以
"差异像素 0"这句话只可能由蒙皮不一样来解释。

四条判据：

一、BDEF 样机（pendulum-free：BDEF1/2/4 各八格）上差异像素 0，两张 PNG 逐字节相同。
二、SDEF 样机（sdef-skin：一根 SDEF 顶点）上差异像素 0，两张 PNG 逐字节相同。这一条是"SDEF 在着色器里
    真做"的证据：按 BDEF2 近似会把这一个顶点挪开，画面于是不同。
三、那两臂真的蒙了东西：读数里顶点数、每拍骨矩阵字节都在，且第一张图不是一张背景（画进去的像素够多）。
四、反证（产品级，成对的）：同一条入口带上它自己的注入 $MMDM_SKIN_ARMS_CORRUPT 把一个对照顶点挪
    0.05 格，同一批判定必须红，而且那两句判词各点各的（差异像素数与两张 PNG 的字节）。

射程：它判的是"顶点着色器里的蒙皮与 CPU 蒙皮在这一帧上逐像素相同"，不是"两臂的浮点逐位相同"（着色不
共用、也不该共用；判的是像素），不是"miku 上全帧为零"（标准资产上的读数进报告，不进判据），也不是
"非 D3D11 后端上也一样"（那一条这一票不判）。

判不了什么

- 判不了 CPU 与 GPU 的蒙皮浮点逐位相同：两个渲染器的着色本来就不共用，这一条不成立也不该成立。
- 判不了"着色器里没有第二条路"：这一条判的是同一帧两臂的像素；采样一个顶点之外的东西也照样绿。
- 判不了非 D3D11 后端上的顶点缓冲策略（离屏路径按后端挑可覆写与否，这一条只跑 D3D11）。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t300-the-two-arms-skin-the-same-pixels")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
#: 两台样机：一台只有 BDEF1/2/4，一台带一根 SDEF 顶点。
BDEF = "pendulum-free"
SDEF = "sdef-skin"
FRAME = 10
SIZE = "640x400"
#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一台样机在 640x400 里占这么多像素才算"画进去了"（24 个顶点的样机是大半个视口）。
MIN_DRAWN = 5000
CORRUPT_ENV = "MMDM_SKIN_ARMS_CORRUPT"
#: 反证挪的那一格：半个世界单位足够让一圈像素换边，又不会把形状整个换掉。
CORRUPT_SPEC = "0:0.5,0,0"
LINE = re.compile(r"^\[OK\] skin arms: (?P<cells>.*)$")
CELL = re.compile(r"(?P<name>[a-z_]+)=(?P<value>\S+)")


def cells_of(text):
    """那条机读行里的每一格（没有那一行 = 这条入口没跑完）。"""
    rows = [match.group("cells") for match in (LINE.match(line) for line in text.splitlines()) if match is not None]
    if len(rows) != 1:
        return None
    return {match.group("name"): match.group("value") for match in CELL.finditer(rows[0])}


def run_arms(name, frame=FRAME, size=SIZE, env=None, tag=""):
    os.makedirs(TMP, exist_ok=True)
    shader_path = os.path.join(TMP, "%s-%d%s-shader.png" % (name, frame, tag))
    cpu_path = os.path.join(TMP, "%s-%d%s-cpu.png" % (name, frame, tag))
    for path in (shader_path, cpu_path):
        if os.path.exists(path):
            os.remove(path)
    environment = dict(os.environ)
    environment["PATH"] = gui_environment().qt_bin + os.pathsep + environment.get("PATH", "")
    environment["QT_QPA_PLATFORM"] = "windows"
    environment.pop(CORRUPT_ENV, None)
    environment.update(env or {})
    proc = subprocess.run([GUI, "skin_arms", "--model", os.path.join(FIXTURES, name + ".pmx"),
                           "--motion", os.path.join(FIXTURES, name + ".vmd"), "--frame", str(frame),
                           "--size", size, "--shader-output", shader_path, "--cpu-output", cpu_path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=environment)
    blob = (proc.stdout or "") + (proc.stderr or "")
    return {"code": proc.returncode, "cells": cells_of(blob), "shader": shader_path, "cpu": cpu_path, "blob": blob}


def identical_problems(label, run):
    """两臂逐像素相同 -> [问题]。"""
    problems = []
    if run["code"] != 0:
        problems.append("%s: the two arms did not end green (rc=%r): %s"
                        % (label, run["code"], run["blob"][-600:]))
        return problems
    cells = run["cells"]
    if cells is None:
        return ["%s: the run printed no machine readable line, so the reading cannot be judged:\n%s"
                % (label, run["blob"][-600:])]
    if cells.get("differing") != "0":
        problems.append("%s: %s pixel(s) of %s differ between the vertex-shader arm and the cpu arm (worst channel"
                        " difference %s): the two arms did not skin the same thing"
                        % (label, cells.get("differing"), cells.get("pixels"), cells.get("max_channel")))
    if cells.get("max_channel") != "0":
        problems.append("%s: the worst channel difference is %s, expected 0" % (label, cells.get("max_channel")))
    for path in (run["shader"], run["cpu"]):
        if not os.path.isfile(path):
            problems.append("%s: the arm wrote no picture at %r" % (label, path))
    if os.path.isfile(run["shader"]) and os.path.isfile(run["cpu"]):
        with open(run["shader"], "rb") as handle:
            one = handle.read()
        with open(run["cpu"], "rb") as handle:
            other = handle.read()
        if one != other:
            problems.append("%s: the two PNGs are not byte for byte identical (%d and %d bytes)"
                            % (label, len(one), len(other)))
    return problems


def drew_problems(label, run, drawn):
    """两臂真的蒙了东西（读数与画面都不是空的）-> [问题]。"""
    cells = run["cells"] or {}
    problems = []
    if int(cells.get("vertices") or 0) < 8:
        problems.append("%s: the reading says %r vertex/vertices went through the arms, which is not a mesh"
                        % (label, cells.get("vertices")))
    if int(cells.get("bone_matrix_bytes") or 0) < 64:
        problems.append("%s: the per-beat bone matrix bytes read %r; a bone matrix stream that skinned anything is"
                        " at least the identity row" % (label, cells.get("bone_matrix_bytes")))
    if drawn < MIN_DRAWN:
        problems.append("%s: the vertex-shader arm's picture has %d pixel(s) that are not the background, below the"
                        " %d it takes to call the model drawn" % (label, drawn, MIN_DRAWN))
    return problems


def drawn_pixels(path):
    width, height, channels, data = png_pixels(path)
    return sum(1 for at in range(0, width * height * channels, channels)
               if tuple(data[at:at + 3]) != BACKGROUND)


class TheTwoArmsSkinTheSamePixelsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.bdef = run_arms(BDEF)
        cls.sdef = run_arms(SDEF)

    def test_the_bdef_sample_comes_out_identical(self):
        problems = identical_problems(BDEF, self.bdef)
        print("[T300-bdef] %s: %r" % (BDEF, self.bdef["cells"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_sdef_sample_comes_out_identical(self):
        problems = identical_problems(SDEF, self.sdef)
        print("[T300-sdef] %s: %r" % (SDEF, self.sdef["cells"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_arms_really_skinned_a_mesh(self):
        problems = []
        for label, run in ((BDEF, self.bdef), (SDEF, self.sdef)):
            drawn = drawn_pixels(run["shader"]) if os.path.isfile(run["shader"]) else 0
            print("[T300-drawn] %s: %d pixel(s) that are not the background" % (label, drawn))
            problems += drew_problems(label, run, drawn)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_moved_vertex_makes_the_reading_red(self):
        #   反证：同一条入口把它自己的注入打开，两臂必须不同 —— 否则"差异像素 0"这句话判不出任何东西。
        run = run_arms(BDEF, env={CORRUPT_ENV: CORRUPT_SPEC}, tag="-injected")
        cells = run["cells"] or {}
        print("[T300-injected] rc=%r differing=%r max_channel=%r" % (run["code"], cells.get("differing"),
                                                                    cells.get("max_channel")))
        self.assertNotEqual(run["code"], 0,
                            "a vertex moved by hand is still judged as the same two arms (rc=0): this criterion"
                            " cannot see a moved vertex, so its green means nothing\n%s" % run["blob"][-600:])
        self.assertNotEqual(int(cells.get("differing") or 0), 0,
                            "the injected run says %r pixel(s) differ: the reading has to carry the difference it"
                            " ended red on" % cells.get("differing"))
        self.assertNotEqual(int(cells.get("max_channel") or 0), 0,
                            "the injected run reports a worst channel difference of 0 while ending red")
        with open(run["shader"], "rb") as handle:
            one = handle.read()
        with open(run["cpu"], "rb") as handle:
            other = handle.read()
        self.assertNotEqual(one, other, "the injection moved a vertex and the two PNGs are still byte for byte"
                                        " identical: the pictures do not carry the moved vertex")
        self.assertIn(CORRUPT_ENV, run["blob"], "the run did not say out loud that an injection was in place")


if __name__ == "__main__":
    unittest.main(verbosity=2)
