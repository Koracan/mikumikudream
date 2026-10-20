#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: gpu 只在链了界面层的那个程序里（mmdm.exe 没有它，那是链接期事实），而它的真出图只有
#   一台真窗口宿主才画得出来；这一条判的就是 gpu 画出来的像素。
"""gpu 按材质段逐段画，颜色来自段的 diffuse（票 02）。

判的是外部行为：控制端口那几格答案、盘上那四张 PNG 的像素。期望值全部来自资产字节（PMX 的材质表），
不抄产品的中间量，不与存盘基线比。

一个窗口、一个会话：同一个样机分别以 device=gpu 与 device=cpu 各画一张，两个样机共四张。
- gpu 臂、two-material-faces：两块各自占优（簇够满），两块亮度相等（沿用 test_149 test_04 那条
  "两簇之和相差不到 10%" 的先例容差）。
- gpu 臂、two-material-shared-vertex：没有一个像素的颜色既不属于这一块也不属于那一块（按通道占优
  1.5 倍分类，与 test_149 test_04 挑两簇用的同一个比例；亮度差不算数），交界处没有第三种颜色。
- cpu 臂：同一台样机上仍然是顶点色——two-material-faces 上仍是资产 diffuse 的那两族色相、亮度相等，
  而 shared-vertex 上共享顶点那一块出现第三种颜色（顶点色的插值）。这一对同时说明"gpu 的颜色来自
  材质段"与"cpu 那一份仍是顶点色"，也把"cpu 与上一版逐字节相同"换算成同一次跑内说得出的形状：
  cpu 的四张图里有两族色相、共享顶点处有第三种颜色，正是它按顶点色画的样子。

射程：它判的是"每一段的颜色落到了画面上、而且只落在那一块里"。它不判逐点像素、不判光照公式、
不判贴图与半透明、也不判窗口里那块控件自己画的边框。

成对交付：每一条判据旁边都有一条把坏读数喂进同一个判定函数的反证（两块同色、交界处造一片第三种
颜色、一张没有第三种颜色的图作为第三种颜色计数的对照臂），外加一次产品侧真注入：把段的 diffuse
换成一个固定值之后第一条判据当场红（而 cpu 臂那几条仍然绿——注入只动了段的颜色）。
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
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_162_the_material_segments_of_an_instance import read_pmx_material_facts  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CLEAN = "two-material-faces"
SHARED = "two-material-shared-vertex"
#: 有长度的一支动作（样机自带的 vmd 只有第 0 帧，set_frame 落不到上面去）。
MOTION = "single-joint-pendulum"
FRAME = 5
TMP = tmp_root.tmp_dir("t163-gpu-material-colour")

GPU = "gpu"
CPU = "cpu"

CHANNEL_NAMES = ("red", "green", "blue")

#: 一块材质在这个视口里是上万个像素，这条判的是"这一块的簇在不在"。
MIN_GROUP_PIXELS = 500
#: 两簇亮度之和允许相差的比例：test_149 test_04 的 10%。
BRIGHTNESS_SHARE = 0.10
#: 一个像素属于哪一块：那个通道要压过另外两个这么多倍（test_149 test_04 挑两簇用的是同一个比例）。
DOMINANCE = 1.5

QUOTED_FIELD = re.compile(r'([a-z_]+)="([^"]*)"')


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def asset_materials(name):
    return read_pmx_material_facts(fixture(name))["materials"]


def dominant_channels(materials):
    """每块材质的通道占优：它自己 diffuse.rgb 里最大的那一格（0=red / 1=green / 2=blue）。"""
    channels = []
    for material in materials:
        rgb = material["diffuse"][:3]
        channels.append(max(range(3), key=lambda at: rgb[at]))
    return channels


def commonest_colour(picture):
    """画面里最多的那一种颜色：这一张图的背景（模型只占中间那一块）。"""
    width, height, channels, data = picture
    counts = {}
    for at in range(0, width * height * channels, channels):
        key = data[at:at + 3]
        counts[key] = counts.get(key, 0) + 1
    return max(sorted(counts), key=lambda key: counts[key])


def family_of(pixel, channels):
    """这个像素属于哪一块，或 None（哪一块都不属于）。"""
    for slot, channel in enumerate(channels):
        value = pixel[channel]
        if value <= 0:
            continue
        if all(value > DOMINANCE * other for at, other in enumerate(pixel) if at != channel):
            return slot
    return None


def partition(picture, materials):
    """这一张图分给每一块材质的像素 + 哪一块都不属于的那些像素（背景不算画出来的）。"""
    channels = dominant_channels(materials)
    background = commonest_colour(picture)
    width, height, pixel_channels, data = picture
    families = [[] for _ in materials]
    strangers = []
    for y in range(height):
        row = y * width * pixel_channels
        for x in range(width):
            at = row + x * pixel_channels
            drawn = data[at:at + 3]
            if drawn == background:
                continue
            pixel = tuple(drawn)
            slot = family_of(pixel, channels)
            if slot is None:
                strangers.append((x, y, pixel))
            else:
                families[slot].append((x, y, pixel))
    return families, strangers, background


def mean_colour(pixels):
    """每个 (x, y, 颜色) 三元组那条通道的均值。"""
    return [sum(pixel[2][channel] for pixel in pixels) / float(len(pixels)) for channel in range(3)]


def two_material_label(label, materials):
    return "%s (%s)" % (label, ", ".join(repr(material["name"]) for material in materials))


def cluster_problems(label, picture, materials):
    """两块各自占优、色相各按资产的 diffuse 那一格、亮度相等 -> [问题]。"""
    label = two_material_label(label, materials)
    if len(materials) != 2:
        return ["%s: this judgement is written for two materials, and the asset has %d"
                % (label, len(materials))]
    channels = dominant_channels(materials)
    if channels[0] == channels[1]:
        return ["%s: both materials are %s-dominant in the asset's own diffuse, so the picture cannot tell"
                " them apart by channel" % (label, CHANNEL_NAMES[channels[0]])]
    families, _strangers, _background = partition(picture, materials)
    problems = []
    for slot, pixels in enumerate(families):
        if len(pixels) < MIN_GROUP_PIXELS:
            problems.append("%s: %d pixel(s) of this picture are %s-dominant and at least %d are needed: the"
                            " colour of the material %r (%s over the other two channels by %.1fx) did not"
                            " reach the picture"
                            % (label, len(pixels), CHANNEL_NAMES[channels[slot]], MIN_GROUP_PIXELS,
                               materials[slot]["name"], CHANNEL_NAMES[channels[slot]], DOMINANCE))
    if problems:
        return problems
    means = [mean_colour(pixels) for pixels in families]
    sums = [sum(mean) for mean in means]
    if not abs(sums[0] - sums[1]) < BRIGHTNESS_SHARE * max(sums):
        problems.append("%s: the two blocks are %s and %s in brightness (sum over the three channels %.1f and"
                        " %.1f, allowed apart %.0f%%): the asset's two materials differ in hue, not in how much"
                        " light they get" % (label, means[0], means[1], sums[0], sums[1], 100 * BRIGHTNESS_SHARE))
    return problems


def junction_problems(label, picture, materials):
    """没有一个画出来的像素的颜色既不属于这一块也不属于那一块 -> [问题]。"""
    label = two_material_label(label, materials)
    channels = dominant_channels(materials)
    families, strangers, _background = partition(picture, materials)
    problems = []
    for slot, pixels in enumerate(families):
        if len(pixels) < MIN_GROUP_PIXELS:
            problems.append("%s: %d pixel(s) of this picture are %s-dominant and at least %d are needed: the"
                            " colour of the material %r never reached the picture"
                            % (label, len(pixels), CHANNEL_NAMES[channels[slot]], MIN_GROUP_PIXELS,
                               materials[slot]["name"]))
    if strangers:
        x, y, pixel = strangers[0]
        problems.append("%s: %d pixel(s) of this picture belong to neither material (%s-dominant or %s-dominant"
                        " by %.1fx); the first is at (%d, %d) with the colour %s: a colour between the two"
                        " blocks is a colour that came from somewhere else"
                        % (label, len(strangers), CHANNEL_NAMES[channels[0]], CHANNEL_NAMES[channels[1]],
                           DOMINANCE, x, y, pixel))
    return problems


def stranger_pixels(picture, materials):
    _families, strangers, _background = partition(picture, materials)
    return strangers


def renderer_of(answer):
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return dict(QUOTED_FIELD.findall(body)).get("renderer")
    return None


class TheGpuDrawsOncePerMaterialTest(unittest.TestCase):
    """一个窗口、一个会话：两个样机 x 两个臂，四张图。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.materials = {name: asset_materials(name) for name in (CLEAN, SHARED)}
        cls.port = Port(label="t163-material-colour", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.answers = {}
        cls.paths = {}
        for name in (CLEAN, SHARED):
            cls.load(name)
            #   三个叠加层开关关掉：四张图里除了模型就只剩背景，色相与第三种颜色才说得清。
            turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
            if (turned or {}).get("exit_code") != 0:
                raise AssertionError("the three overlay switches could not be turned off, so every picture below"
                                     " would carry the grid and the axes: %s" % fold(json.dumps(turned), 700))
            for device in (GPU, CPU):
                path = out_path("%s-%s.png" % (name, device))
                if os.path.isfile(path):
                    os.remove(path)
                cls.paths[(name, device)] = path
                cls.answers[(name, device)] = cls.op("render_frame", {"output": path, "device": device})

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
    def load(cls, name):
        answer = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                            "mmdm.invoke_operator('open_motion', path=%r)\n"
                            "mmdm.invoke_operator('set_frame', frame=%d)\n"
                            % (fixture(name), fixture(MOTION, ".vmd"), FRAME))
        if not (answer or {}).get("ok"):
            raise AssertionError("the fixture %s never got loaded, so every arm spins on nothing: %s"
                                 % (name, fold(json.dumps(answer))))

    def picture(self, name, device):
        answer = self.answers[(name, device)]
        path = self.paths[(name, device)]
        self.assertEqual((answer or {}).get("exit_code"), 0,
                         "the %s arm on %s did not draw at all: %s"
                         % (device, name, fold(json.dumps(answer), 700)))
        self.assertTrue(os.path.isfile(path), "the %s arm on %s left no picture at %s: %s"
                        % (device, name, path, fold(json.dumps(answer), 700)))
        return png_pixels(path)

    def test_01_the_gpu_arm_paints_each_block_in_its_own_materials_colour(self):
        picture = self.picture(CLEAN, GPU)
        self.assertEqual(renderer_of(self.answers[(CLEAN, GPU)]), GPU,
                         "the arm meant to be the gpu did not report gpu as the renderer that drew it, so the"
                         " colours below would be the cpu arm's: %s"
                         % fold(json.dumps(self.answers[(CLEAN, GPU)]), 700))
        families, _strangers, background = partition(picture, self.materials[CLEAN])
        print("[T163-clusters] gpu %s %dx%d background=%s %s"
              % (CLEAN, picture[0], picture[1], tuple(background),
                 " | ".join("%s: %d pixel(s), mean %s"
                            % (material["name"], len(pixels), mean_colour(pixels) if pixels else None)
                            for material, pixels in zip(self.materials[CLEAN], families))))
        problems = cluster_problems("the gpu arm on " + CLEAN, picture, self.materials[CLEAN])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_the_gpu_arm_leaves_no_third_colour_between_the_two_materials(self):
        picture = self.picture(SHARED, GPU)
        self.assertEqual(renderer_of(self.answers[(SHARED, GPU)]), GPU,
                         "the arm meant to be the gpu did not report gpu as the renderer that drew it: %s"
                         % fold(json.dumps(self.answers[(SHARED, GPU)]), 700))
        families, strangers, background = partition(picture, self.materials[SHARED])
        print("[T163-junction] gpu %s %dx%d background=%s %s outsiders=%d"
              % (SHARED, picture[0], picture[1], tuple(background),
                 " | ".join("%s: %d pixel(s)" % (material["name"], len(pixels))
                            for material, pixels in zip(self.materials[SHARED], families)), len(strangers)))
        problems = junction_problems("the gpu arm on " + SHARED, picture, self.materials[SHARED])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_cpu_arm_paints_the_same_two_material_colours_of_the_asset(self):
        picture = self.picture(CLEAN, CPU)
        families, _strangers, _background = partition(picture, self.materials[CLEAN])
        print("[T163-cpu-clusters] cpu %s %s"
              % (CLEAN,
                 " | ".join("%s: %d pixel(s), mean %s"
                            % (material["name"], len(pixels), mean_colour(pixels) if pixels else None)
                            for material, pixels in zip(self.materials[CLEAN], families))))
        problems = cluster_problems("the cpu arm on " + CLEAN, picture, self.materials[CLEAN])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_the_cpu_arm_still_paints_the_shared_vertex_in_its_first_colour(self):
        picture = self.picture(SHARED, CPU)
        strangers = stranger_pixels(picture, self.materials[SHARED])
        print("[T163-cpu-junction] cpu %s: %d pixel(s) belong to neither material (first: %s)"
              % (SHARED, len(strangers), strangers[0][2] if strangers else None))
        self.assertGreaterEqual(len(strangers), MIN_GROUP_PIXELS,
                                "the cpu arm of %s has %d pixel(s) of a colour that belongs to neither material"
                                " and at least %d are needed: the cpu arm has to keep painting the colour of the"
                                " first material that references a shared vertex, and a vertex-coloured shared"
                                " edge lands as a third colour between the two blocks"
                                % (SHARED, len(strangers), MIN_GROUP_PIXELS))
        problems = junction_problems("the gpu arm on " + SHARED, self.picture(SHARED, GPU),
                                     self.materials[SHARED])
        self.assertEqual(problems, [],
                         "the same picture the cpu arm fails is the one the gpu arm has to pass:\n%s"
                         % "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证：把坏读数喂进同一个判定函数，它们必须红并点名是哪个材质。"""

    @classmethod
    def setUpClass(cls):
        cls.materials = asset_materials(CLEAN)

    def colour_of(self, slot, level=200):
        rgb = self.materials[slot]["diffuse"][:3]
        return tuple(int(round(value * level)) for value in rgb)

    def picture(self, bands, width=300, height=80, background=(63, 63, 63)):
        """中间一半是几条竖条，其余是背景（None = 那一条也是背景）。"""
        step = width // len(bands)
        data = bytearray()
        for y in range(height):
            for x in range(width):
                inside = height // 4 <= y < height - height // 4
                colour = background
                if inside:
                    colour = bands[min(x // step, len(bands) - 1)] or background
                data += bytes(colour) + b"\x00"
        return (width, height, 4, bytes(data))

    def test_two_blocks_of_one_colour_turn_the_cluster_criterion_red_and_name_the_material(self):
        red = self.colour_of(0)
        blue = self.colour_of(1)
        self.assertEqual(cluster_problems("the control arm", self.picture((red, blue)), self.materials), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        problems = cluster_problems("a doctored arm", self.picture((red, red)), self.materials)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a picture whose two blocks are one and the same colour went green: the"
                                  " cluster criterion spins on nothing")
        self.assertIn(self.materials[1]["name"], joined,
                      "the red does not name the material whose colour is missing:\n%s" % joined)
        print("[T163-reverse-clusters] %s" % problems[0].replace("\n", " "))

    def test_a_third_colour_between_the_blocks_turns_the_junction_criterion_red_and_names_both_materials(self):
        red = self.colour_of(0)
        blue = self.colour_of(1)
        self.assertEqual(junction_problems("the control arm", self.picture((red, blue)), self.materials), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        problems = junction_problems("a doctored arm", self.picture((red, (120, 40, 120), blue)),
                                     self.materials)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a picture with a band of a third colour between the two blocks went green")
        for material in self.materials:
            self.assertIn(material["name"], joined,
                          "the red does not name %r among the two materials the junction is about:\n%s"
                          % (material["name"], joined))
        self.assertIn("(120, 40, 120)", joined,
                      "the red does not say which colour it found between the blocks:\n%s" % joined)
        print("[T163-reverse-junction] %s" % problems[0].replace("\n", " "))

    def test_a_picture_without_a_gradient_has_no_third_colour_at_all(self):
        red = self.colour_of(0)
        blue = self.colour_of(1)
        self.assertEqual(len(stranger_pixels(self.picture((red, blue)), self.materials)), 0,
                         "a picture of exactly the two material colours reports pixels of a third colour, so"
                         " the counter the cpu arm is judged on counts everything")
        self.assertEqual(len(stranger_pixels(self.picture((red, None, blue)), self.materials)), 0,
                         "a gap of background between the two blocks was counted as a third colour: the"
                         " background is not something the model paints")


if __name__ == "__main__":
    unittest.main(verbosity=2)
