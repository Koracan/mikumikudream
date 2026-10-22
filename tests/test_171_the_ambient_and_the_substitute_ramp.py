#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 环境色与替代 ramp 都只落在 gpu 画出来的像素上（这一版有没有 gpu 是链接期事实），而离屏窗口
#   建不出图形后端，一个像素都没有。一个窗口、一个会话，一张图判两块。
"""环境色那一项不加成白、替代 ramp 的暗端落在资产自己的 ramp 那一档带子里。

判的是外部行为：控制端口那两条答案（退出码、渲染器）与盘上那张 PNG 的两块像素。期望值来自资产字节与判据
自己写下去的两张贴图字节——漫反射色、环境色、toon 槽位、法线、方块位置都从 PMX 读，像素该是多少由"贴图
那一格乘 ramp 那一格"算，相机 eye 是产品自报的那一台。不与存盘基线比。

样机：两块 3x3 方块，圆片都一样。
一、`ambient-half`：漫反射白、环境色 0.5（PMX 里几乎每个材质都写这个数）、挂一张全白的 ramp、贴图是一张
    满值的灰（128）。于是 ramp 那一项恒为 1，像素只由两件事定：贴图那一格，以及环境色有没有加进来。
二、`no-toon-edge`：漫反射白、环境色 0、没有 toon 槽、法线与那盏灯正好相反（N·L 是 -1，ramp 的取样坐标
   落在 v = 1）。于是它取的是替代 ramp 最暗的那一端，像素就是材质色乘上那一端。

射程：
一、环境色那一条判的是"贴图的颜色原样到达像素"（每通道与 128 的差不超过 10%）：环境色整份加到每个通道上
    会把它推到 255，半份也会把它推到 190 上下。它判的是"这一项不把画面抬成白"，不判 MMD 里环境色的确切
    系数（那个数没有出处，见产品的具名常量与决定记录）。
二、替代 ramp 那一条判的是"没有 toon 槽的材质取到的是那条渐变的暗端"：标准资产带的三张 ramp 的暗端是
    194、202、225（0.76..0.88），替身的暗端落在这一档之下就不再是替身，而是自己发明的一条更黑的分层；
    读数落在那条渐变的亮端（1.00）上则是取样坐标走到了错的一头。它判的是这两个端，不判渐变的形状。
它不判：环境色在那盏灯正面那一侧的确切值、ramp 那两个端之间差多少、球面与轮廓、cpu 那一份（它不看材质段）。
"""
import json
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold, setUpModule  # noqa: E402,F401  那一份 tmp 根
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_166_the_textures_alpha_test_and_the_cannot_draw_gate import (  # noqa: E402
    block_rect,
    camera_of,
    mat_mul,
    patch_colour,
    picture_size_of,
    renderer_of,
)
from test_168_the_toon_ramp_and_the_specular import (  # noqa: E402
    drawn_pixels,
    material_named,
    read_the_camera,
    read_the_sample,
    tga_bytes,
)

import toon_lighting_support as lighting  # noqa: E402
import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "shading-facts"
MOTION = "shading-facts"
TMP = tmp_root.tmp_dir("t171-ambient-and-the-substitute-ramp")

GPU = "gpu"

#: 样机里那两份材质（资产里写的名字）。
DECLARED = "ambient-half"
EDGE = "no-toon-edge"

#: PMX 里写的两条相对路径：判据把这两张贴图的字节写到拷贝旁边。
TEX_GREY = "tex/shading-facts/grey.tga"
TEX_FLAT = "tex/shading-facts/flat.tga"
#: 判据自己写下去的那两格：漫反射贴图是一张满值的灰，ambient-half 的 ramp 是一张全白。
GREY_TEXEL = 128
FLAT_TEXEL = 255
TEX_SIDE = 16

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一格读数取的是这一块正中那一小片的中位色。
PATCH_HALF = 3
#: 环境色那一条：像素与贴图那一格的差（每通道，8 位）。8 位量化、取样、线性过滤都在这条带子里。
AMBIENT_TOLERANCE = 0.10
#: 替代 ramp 那一条的下沿：标准资产那三张 ramp 的暗端是 0.76 / 0.79 / 0.88，替身要落在它们那一边。
DARK_END_SHARE = 0.70
#: 上沿：替身那条渐变的暗端是 200（0.78）、亮端是 255（1.00），读数高过这条带子就说明取到的是亮的那
#: 一端——取样坐标落在了错的一头。
DARK_END_CEILING = 0.90
#: 一块的像素至少这么多才算画得出来。
MIN_DRAWN_PIXELS = 400


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def flat_rows(level):
    return [[(level, level, level)] * TEX_SIDE for _row in range(TEX_SIDE)]


def write_the_textures(case):
    for relative, level in ((TEX_GREY, GREY_TEXEL), (TEX_FLAT, FLAT_TEXEL)):
        path = os.path.join(case_dir(case), *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(tga_bytes(flat_rows(level)))


def copy_the_sample(case):
    with open(fixture(FIXTURE), "rb") as handle:
        data = handle.read()
    path = os.path.join(case_dir(case), FIXTURE + ".pmx")
    with open(path, "wb") as handle:
        handle.write(data)
    return path


# ---------------------------------------------------------------- 判定函数

def ambient_problems(label, seen, texel, tolerance=AMBIENT_TOLERANCE):
    """像素等于贴图那一格（不多也不少）：环境色那一项没有把白加进来。"""
    problems = []
    high = texel * (1.0 + tolerance)
    low = texel * (1.0 - tolerance)
    for channel, name in enumerate("red green blue".split()):
        if seen[channel] > high:
            problems.append("%s: its %s is %.1f where the texture's own byte is %d, so something is being added"
                            " on top of the texture (the material declares an ambient colour and that colour must"
                            " not arrive as white)" % (label, name, seen[channel], texel))
        elif seen[channel] < low:
            problems.append("%s: its %s is %.1f where the texture's own byte is %d, so the texture's colour is"
                            " not arriving at all" % (label, name, seen[channel], texel))
    return problems


def dark_end_problems(label, seen, texel, share=DARK_END_SHARE, ceiling=DARK_END_CEILING):
    """没有 toon 槽的材质在背光那一端：材质色的 DARK_END_SHARE 以上、DARK_END_CEILING 以下。"""
    problems = []
    for channel, name in enumerate("red green blue".split()):
        if seen[channel] < texel * share:
            problems.append("%s: its %s is %.1f where the texture's own byte is %d, so the substitute ramp's dark"
                            " end is %.2f of the material's own colour and the standard asset's own ramps end at"
                            " 0.76..0.88" % (label, name, seen[channel], texel, seen[channel] / float(texel)))
        elif seen[channel] > texel * ceiling:
            problems.append("%s: its %s is %.1f where the texture's own byte is %d (%.2f of it), so this block sits"
                            " at the substitute ramp's bright end, whose dark end is 0.78: the sampling coordinate"
                            " landed on the wrong end" % (label, name, seen[channel], texel,
                                                          seen[channel] / float(texel)))
    return problems


def colour_of(patch):
    return tuple(patch[index] for index in range(3))


def declared_ambient_problems(label, material, wanted=0.5):
    """前提：这一块材质在资产里声明的环境色就是判据要点名的那一个数。"""
    problems = []
    for channel, name in enumerate("red green blue".split()):
        if abs(material["ambient"][channel] - wanted) > 1e-6:
            problems.append("%s: the asset declares the %s of this material's ambient as %r and this judgement"
                            " needs %r" % (label, name, material["ambient"][channel], wanted))
    return problems


def toon_slot_problems(label, material):
    """前提：那一边的材质真的没有 toon 槽（否则它取的就不是替代 ramp）。"""
    problems = []
    if material.get("toon_is_shared"):
        problems.append("%s: this material declares a built-in toon number, so it does not take the substitute ramp"
                        % label)
    if material.get("toon_texture", -1) >= 0:
        problems.append("%s: this material declares the toon texture %r, so it does not take the substitute ramp"
                        % (label, material["toon_texture"]))
    return problems


class TheAmbientAndTheSubstituteRampTest(unittest.TestCase):
    """一个窗口、一个会话、一张 gpu 图，两块各判一件事。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.sample = read_the_sample(fixture(FIXTURE))
        cls.port = Port(label="t171-shading", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.model = copy_the_sample("as-authored")
        write_the_textures("as-authored")
        loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n"
                                    "mmdm.invoke_operator('open_model', path=%r)\n"
                                    "mmdm.invoke_operator('open_motion', path=%r)\n"
                                    % (cls.model, fixture(MOTION, ".vmd"))})
        if not (loaded or {}).get("ok"):
            raise AssertionError("the sample never got loaded, so this module spins on nothing: %s"
                                 % fold(json.dumps(loaded)))
        turned = cls.port.ask_json({"op": "run_operator", "operator": "render_display", "context": "invoke",
                                    "params": {"gizmo": "off", "grid": "off", "axes": "off"}})
        if (turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so the blocks below would"
                                 " carry the grid: %s" % fold(json.dumps(turned), 700))
        cls.path = os.path.join(case_dir("as-authored"), "the-frame.png")
        if os.path.isfile(cls.path):
            os.remove(cls.path)
        cls.answer = cls.port.ask_json({"op": "run_operator", "operator": "render_frame", "context": "invoke",
                                        "params": {"output": cls.path, "device": GPU}})
        cls.size = picture_size_of(cls.answer)
        if cls.size is None:
            raise AssertionError("the answer names no picture size: %s" % fold(json.dumps(cls.answer), 600))
        reading = read_the_camera(cls.size)
        cls.camera = {"eye": reading["eye"], "matrix": mat_mul(reading["projection"], reading["view"]),
                      "sha": reading["sha"]}
        cls.picture = cls.the_picture()

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def the_picture(cls):
        if (cls.answer or {}).get("exit_code") != 0:
            raise AssertionError("this arm did not draw at all: %s" % fold(json.dumps(cls.answer), 700))
        if renderer_of(cls.answer) != GPU:
            raise AssertionError("the arm did not report gpu as the renderer that drew it, so what it wrote is the"
                                 " cpu arm's grey model: %s" % fold(json.dumps(cls.answer), 700))
        if not os.path.isfile(cls.path):
            raise AssertionError("%s is not on disk: this arm wrote no picture" % cls.path)
        return png_pixels(cls.path)

    def face_of(self, name):
        faces = material_named(self.sample, name)["faces"]
        if not faces:
            self.fail("the material %r carries no face at all" % name)
        return faces[0]

    def reading_of(self, name):
        face = self.face_of(name)
        rect = block_rect(self.camera["matrix"], face, self.size)
        colour = colour_of(patch_colour(self.picture, rect, 0.5, 0.5, half=PATCH_HALF))
        drawn = drawn_pixels(self.picture, rect)
        normal = tuple(round(value, 6) for value in face["vertices"][0]["normal"])
        ndl = lighting.dot(lighting.normalized(normal), lighting.LIGHT_UNIT)
        return {"rect": rect, "seen": colour, "drawn": drawn, "ndl": ndl, "normal": normal, "face": face}

    # ------------------------------------------------------------ 前提

    def test_00_both_blocks_are_drawn_and_the_asset_declares_what_the_judgements_name(self):
        problems = []
        declared = material_named(self.sample, DECLARED)
        edge = material_named(self.sample, EDGE)
        declared_reading = self.reading_of(DECLARED)
        edge_reading = self.reading_of(EDGE)
        print("[T171-blocks] picture=%dx%d camera_matrix_sha256=%s (the product's own %s) eye=%s"
              % (self.size[0], self.size[1], camera_of(self.answer), self.camera["sha"],
                 tuple(round(value, 3) for value in self.camera["eye"])))
        print("[T171-asset] %r ambient=%s toon_texture=%r; %r ambient=%s toon_texture=%r"
              % (DECLARED, declared["ambient"], declared["toon_texture"], EDGE, edge["ambient"],
                 edge["toon_texture"]))
        for name, reading in ((DECLARED, declared_reading), (EDGE, edge_reading)):
            print("[T171-%s] rect=(%.1f,%.1f,%.1f,%.1f) drawn=%d N.L=%.4f normal=%s seen=%s"
                  % (name, reading["rect"][0], reading["rect"][2], reading["rect"][1], reading["rect"][3],
                     reading["drawn"], reading["ndl"],
                     tuple(round(value, 4) for value in lighting.normalized(reading["normal"])),
                     reading["seen"]))
            if reading["drawn"] < MIN_DRAWN_PIXELS:
                problems.append("%s: only %d pixel(s) of that block are not the background, so a patch of this"
                                " block cannot be read" % (name, reading["drawn"]))
        problems += declared_ambient_problems("%r" % DECLARED, declared)
        problems += toon_slot_problems("%r" % EDGE, edge)
        if abs(edge_reading["ndl"] + 1.0) > 1e-4:
            problems.append("%r: its normal makes N·L %.6f where this judgement needs a normal opposite to the light"
                            " (-1): that is the coordinate the ramp's dark end sits at" % (EDGE, edge_reading["ndl"]))
        for relative, level in ((TEX_GREY, GREY_TEXEL), (TEX_FLAT, FLAT_TEXEL)):
            path = os.path.join(case_dir("as-authored"), *relative.split("/"))
            if not os.path.isfile(path):
                problems.append("%s is not on disk: the criterion wrote no texture bytes" % relative)
                continue
            rows = lighting.read_tga_rgb(path)
            if rows[0][0] != (level, level, level):
                problems.append("%s carries %r where the criterion wrote %d"
                                % (relative, rows[0][0], level))
        self.assertEqual([], problems, "; ".join(problems))

    # ------------------------------------------------------------ 判定

    def test_01_the_declared_ambient_does_not_arrive_as_white_on_top_of_the_texture(self):
        """环境色 0.5 的那一块：像素就是它自己那张贴图的那一格。"""
        reading = self.reading_of(DECLARED)
        problems = ambient_problems("%r" % DECLARED, reading["seen"], GREY_TEXEL)
        print("[T171-ambient] %r declared_ambient=%s texture=%d seen=%s (allowed %.1f..%.1f, N.L=%.4f)"
              % (DECLARED, material_named(self.sample, DECLARED)["ambient"], GREY_TEXEL, reading["seen"],
                 GREY_TEXEL * (1.0 - AMBIENT_TOLERANCE), GREY_TEXEL * (1.0 + AMBIENT_TOLERANCE), reading["ndl"]))
        self.assertEqual([], problems, "; ".join(problems))

    def test_02_the_substitute_ramp_keeps_the_dark_end_in_the_assets_own_band(self):
        """没有 toon 槽、N·L = -1 的那一块：材质色的七成以上还在。"""
        reading = self.reading_of(EDGE)
        problems = dark_end_problems("%r" % EDGE, reading["seen"], GREY_TEXEL)
        print("[T171-dark-end] %r N.L=%.4f texture=%d seen=%s share=%.3f (at least %.2f, the asset's own ramps"
              " end at 0.76..0.88)"
              % (EDGE, reading["ndl"], GREY_TEXEL, reading["seen"],
                 reading["seen"][0] / float(GREY_TEXEL), DARK_END_SHARE))
        self.assertEqual([], problems, "; ".join(problems))

    def test_03_the_two_blocks_are_two_different_readings(self):
        """两块之间的差不是零：一条判"不加白"、一条判"暗端不塌"，同一条读数同时满足不了两边。"""
        declared = self.reading_of(DECLARED)["seen"]
        edge = self.reading_of(EDGE)["seen"]
        print("[T171-gap] %r=%s %r=%s gap=%d"
              % (DECLARED, declared, EDGE, edge, declared[0] - edge[0]))
        problems = []
        if declared[0] - edge[0] < 15:
            problems.append("the two blocks read %.1f and %.1f: the flat-ramp block is not brighter than the one at"
                            " the ramp's dark end, so at least one of the two judgements above is reading the same"
                            " number twice" % (declared[0], edge[0]))
        self.assertEqual([], problems, "; ".join(problems))


# ---------------------------------------------------------------- 反证

class TheCriteriaCanGoRedTest(unittest.TestCase):
    """同一批判定函数喂进错的读数：每一条都要红，而且点名的正是那一件事。"""

    def test_a_pixel_that_is_the_texture_plus_half_a_white_turns_the_ambient_criterion_red(self):
        seen = (GREY_TEXEL + 127, GREY_TEXEL + 127, GREY_TEXEL + 127)
        problems = ambient_problems("an ambient-added block", seen, GREY_TEXEL)
        print("[T171-reverse-ambient] %s: %s" % (seen, problems[0] if problems else "no problem (wanted one)"))
        self.assertTrue(problems, "a pixel that carries the texture plus half a white went through")
        self.assertIn("something is being added", " ".join(problems))

    def test_a_pixel_at_a_fifth_of_the_material_colour_turns_the_dark_end_criterion_red(self):
        seen = (26, 26, 26)
        problems = dark_end_problems("a too dark block", seen, GREY_TEXEL)
        print("[T171-reverse-dark-end] %s: %s" % (seen, problems[0] if problems else "no problem (wanted one)"))
        self.assertTrue(problems, "a pixel at a fifth of the material colour went through")
        self.assertIn("the standard asset's own ramps end at 0.76..0.88", " ".join(problems))

    def test_a_pixel_at_the_ramps_bright_end_turns_the_dark_end_criterion_red(self):
        seen = (GREY_TEXEL, GREY_TEXEL, GREY_TEXEL)
        problems = dark_end_problems("a block at the bright end", seen, GREY_TEXEL)
        print("[T171-reverse-bright-end] %s: %s" % (seen, problems[0] if problems else "no problem (wanted one)"))
        self.assertTrue(problems, "a block sitting at the substitute ramp's bright end went through: the criterion"
                                  " would then only judge 'the ramp was dark enough', not which end it took")
        self.assertIn("wrong end", " ".join(problems))

    def test_a_material_that_declares_no_ambient_turns_the_premise_red(self):
        material = {"ambient": [0.0, 0.0, 0.0]}
        problems = declared_ambient_problems("a material with no ambient", material)
        print("[T171-reverse-premise] %s: %s" % (material["ambient"], problems[0] if problems else "no problem"))
        self.assertTrue(problems, "a material that declares no ambient colour passed a premise that needs 0.5")

    def test_a_material_that_carries_a_toon_slot_turns_the_other_premise_red(self):
        problems = toon_slot_problems("a material with a toon", {"toon_texture": 2, "toon_is_shared": False})
        print("[T171-reverse-toon-slot] toon_texture=2: %s"
              % (problems[0] if problems else "no problem (wanted one)"))
        self.assertTrue(problems, "a material that carries a toon texture passed the \"no toon slot\" premise")

    def test_two_blocks_that_read_the_same_turn_the_gap_criterion_red(self):
        declared = (GREY_TEXEL, GREY_TEXEL, GREY_TEXEL)
        edge = (GREY_TEXEL, GREY_TEXEL, GREY_TEXEL)
        print("[T171-reverse-gap] both read %s: gap=%d" % (declared, declared[0] - edge[0]))
        self.assertLess(declared[0] - edge[0], 15, "the two blocks that read the same were not flagged")
