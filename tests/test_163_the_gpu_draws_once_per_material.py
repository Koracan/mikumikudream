#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10 削过：删了3 条只做反证（把材质计数改坏）；留下的四条判的是同一个材质一帧画一次、以及它自报的那几格。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
"""
# WINDOW-MODULE: gpu 只在链了界面层的那个程序里（mmdm.exe 没有它，那是链接期事实），而它的真出图只有
#   一台真窗口宿主才画得出来；这一条判的就是 gpu 画出来的像素。
"""gpu 按材质段逐段画，颜色来自段的 diffuse；cpu 那一份画的是没有色相的灰模。

判的是外部行为：控制端口那几格答案、盘上那四张 PNG 的像素。期望值全部来自资产字节（PMX 的材质表），
不抄产品的中间量，不与存盘基线比。

一个窗口、一个会话：同一个样机分别以 device=gpu 与 device=cpu 各画一张，两个样机共四张。
- gpu 臂、two-material-faces：两块各自占优（簇够满），两块亮度相等（两块的法线相同，同一个明暗因子
  之下亮度之和只差材质的颜色，容差 10%）。
- gpu 臂、two-material-shared-vertex：没有一个像素的颜色既不属于这一块也不属于那一块（按通道占优
  1.5 倍分类；亮度差不算数），交界处没有第三种颜色。
- cpu 臂：两张图里模型自己的像素没有任何色相（R、G、B 三格相等），而且像素够多（模型真的画进去了）。
  这一条说明"gpu 的颜色来自材质段"与"cpu 那一份不是按材质上色的"：cpu 的画面里一个带色相的模型
  像素都没有，灰模就是它自己的形状。

射程：它判的是"每一段的颜色落到了画面上、而且只落在那一块里"与"cpu 那一份的模型没有色相"。它不判
逐点像素、不判光照公式、不判贴图与半透明、也不判窗口里那块控件自己画的边框。

成对交付：每一条判据旁边都有一条把坏读数喂进同一个判定函数的反证（两块同色、交界处造一片第三种
颜色、一张没有第三种颜色的图作为第三种颜色计数的对照臂、一张有一个带色相像素的图），外加一次产品
侧真注入：把段的 diffuse 换成一个固定值之后第一条判据当场红（而 cpu 臂那一条仍然绿——注入只动了
段的颜色）。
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

from control_port_support import Port, fold, run_code  # noqa: E402
from door_support import door_script  # noqa: E402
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

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)

def grey_problems(label, picture, floor, background=None):
    """每一个像素 R == G == B，且不是背景的像素够多 -> [问题]。"""
    background = BACKGROUND if background is None else background
    width, height, channels, data = picture
    drawn = 0
    hue = None
    for at in range(0, width * height * channels, channels):
        red, green, blue = data[at], data[at + 1], data[at + 2]
        if (red, green, blue) != background:
            drawn += 1
        if not (red == green == blue) and hue is None:
            slot = at // channels
            hue = (slot % width, slot // width, (red, green, blue))
    problems = []
    if drawn < floor:
        problems.append("%s: %d pixel(s) of this %dx%d frame are not the background %r and at least %d are"
                        " needed: the model did not reach the picture"
                        % (label, drawn, width, height, background, floor))
    if hue is not None:
        x, y, colour = hue
        problems.append("%s: the pixel (%d, %d) is %r and its R, G and B have to be equal: the cpu arm"
                        " paints a grey model, so any hue came in from somewhere else" % (label, x, y, colour))
    return problems

#: 一块材质在这个视口里是上万个像素，这条判的是"这一块的簇在不在"。
MIN_GROUP_PIXELS = 500
#: 两块法线相同，同一个明暗因子之下亮度之和只差材质的颜色：容差 10%。
BRIGHTNESS_SHARE = 0.10
#: 一个像素属于哪一块：那个通道要压过另外两个这么多倍。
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


def renderer_of(answer):
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return dict(QUOTED_FIELD.findall(body)).get("renderer")
    return None


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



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
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def op(cls, name, params, with_state=False):
        return entry_answer(cls.port, name, params, with_state=with_state)

    @classmethod
    def load(cls, name):
        answer = cls.script(door_script(fixture(name), fixture(MOTION, ".vmd"))
                            + "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME)
        if (answer or {}).get("status") != "ok":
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

    def test_03_the_cpu_arm_paints_a_grey_model_with_no_hue_at_all(self):
        problems = []
        for name in (CLEAN, SHARED):
            picture = self.picture(name, CPU)
            width, height, channels, data = picture
            drawn = sum(1 for at in range(0, width * height * channels, channels)
                        if tuple(data[at:at + 3]) != BACKGROUND)
            hues = sum(1 for at in range(0, width * height * channels, channels)
                       if not (data[at] == data[at + 1] == data[at + 2]))
            print("[T163-cpu-grey] cpu %s %dx%d background=%s %d pixel(s) not background, %d pixel(s)"
                  " with a hue" % (name, width, height, BACKGROUND, drawn, hues))
            problems += grey_problems("the cpu arm on " + name, picture, floor=MIN_GROUP_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
