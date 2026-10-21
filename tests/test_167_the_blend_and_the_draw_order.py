#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 混合与绘制顺序是 gpu 那一份的事实（这一版有没有 gpu 是链接期事实），而它的结局只在一台
#   真窗口画出来的像素上：离屏窗口建不出图形后端，一个像素都没有。一个窗口、一个会话，两份样机各画一张
#   gpu 与一张 cpu，重叠区的那几个像素是同一次跑内这几张图之间的差。
"""gpu 让不透明度小于 1 的材质走混合、深度写关，不透明度等于 1 的材质照旧不透明，绘制顺序等于资产里的材质顺序。

判的是外部行为：控制端口那几条答案与盘上四张 PNG 的像素。期望值来自判据自己从 PMX 字节读出的事实
（两块材质的 diffuse 与不透明度、两块方块的位置、材质在资产里的先后），以及画面上量到的两块各自的颜色；
不与存盘基线比，不抄产品的中间量。

样机：两份几何相同的样机各两块 5x4 的方块，在画面上互相重叠、深度上一前一后——近的那块不透明度 0.5、
红占优，远的那块不透明度 1、绿占优。两份只有材质在资产里的先后相反（blend-back-to-front 先远后近，
blend-front-to-back 先近后远）。同一台窗口、同一个会话、同一台相机，四张图。

一、back-to-front：先画远的不透明，再画近的半透明；重叠区的像素逐通道严格介于两块的各自颜色之间，并且
    近似 0.5 × 近 + 0.5 × 远。两块的各自颜色是画面上量到的：远的那块在它不被近块盖住的那一条上是它
    自己的颜色；近的那块在不透明度 0.5 下压到背景上的那一格，按材质不透明度反解出它自己的颜色。
二、front-to-back：先画近的半透明（它不写深度），再画远的不透明；重叠区的像素等于后面那块不透明的
    颜色，而不是近块压在背景上的颜色。
三、顺序 = 材质顺序：两份样机在同一次跑内的重叠区颜色不同，而且各自等于"按资产顺序该得到的那个结果"。
四、cpu 那一份不受影响：两张 cpu 图（两种材质顺序）逐像素相同、没有色相、模型真的画进去了。

射程：
一、它判的是"混合的权重是材质不透明度、混合式是 src-alpha / one-minus-src-alpha"：期望值是
    0.5 × 近 + 0.5 × 远，不是"近块的颜色出现了"。
二、它判的是"半透明那块没有写深度"：后面那块不透明的颜色在重叠区原样留着；它不判两个半透明之间的
    排序（本仓没有那件事）。
三、它判的是"绘制顺序跟着资产里的材质顺序走"：两份样机只有材质顺序相反，同一次跑内重叠区的颜色因此
    不同，而且不是随便不同——各自都得是那一份该有的结果。
四、cpu 那一份没有颜色可混，这一条判的是"它没有色相、而且不随材质顺序变"；它不判 cpu 的 alpha。
它不判：光照公式、贴图与 alpha test、球面 / toon / 轮廓、逐点像素、两个半透明之间的正确排序。

成对交付：每个判定函数旁边都有一条把坏读数喂进同一个函数的反证（顺序对调的两张读数被判成同一张、
把"介于之间"判成"等于前面那块"、把被抹掉的重叠区当成后面那块），外加两次产品侧真注入：半透明那一档
也写深度 -> 第二条红；半透明那一档关混合 -> 第一条红。
"""
import json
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

from control_port_support import Port, fold, setUpModule  # noqa: E402,F401  那一份 tmp 根
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_164_the_eight_cell_stream_and_the_grey_cpu import grey_problems  # noqa: E402
from test_162_the_material_segments_of_an_instance import read_pmx_material_facts  # noqa: E402
from test_166_the_textures_alpha_test_and_the_cannot_draw_gate import (  # noqa: E402
    block_rect,
    camera_of,
    mat_mul,
    patch_colour,
    picture_difference,
    picture_size_of,
    read_pmx_geometry,
    renderer_of,
)

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t167-blend-and-order")
CLI_ENV = "MMDM_CLI_EXE"

#: 先远（不透明）后近（半透明）：这是"从后往前画"的那一份。
BACK_TO_FRONT = "blend-back-to-front"
#: 先近（半透明）后远（不透明）：材质顺序反过来。
FRONT_TO_BACK = "blend-front-to-back"
OPAQUE = "opaque-block"
TRANSLUCENT = "translucent-block"
FRAME = 0

GPU = "gpu"
CPU = "cpu"

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一格读数取的是这一块正中那一小片的中位色：落在边界上的那几个像素因此不算数。
PATCH_HALF = 4
#: 期望值是 0.5 × 近 + 0.5 × 远：8 位量化之下每通道允许差这么多。
MIX_TOLERANCE = 6
#: "严格介于两块之间"要离两头都这么远：贴着一头就是"只画出了那一块"。
STRICT_MARGIN = 4
#: 两种材质顺序给出的重叠区颜色至少要差这么多：一样了就是顺序没进画面。
ORDER_DIFFERENCE = 20
#: 两块方块在这个视口里各是上万个像素：这道门槛判的是"真的画出来了"。
MIN_DRAWN_PIXELS = 500
#: 重叠区至少要有这么宽、这么高，两块的专有那一条也各要有这么宽（否则那几格读数落在交界上）。
MIN_OVERLAP_PIXELS = 24
MIN_BAND_PIXELS = 16

CAMERA_SHA = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")
PICTURE_SIZE = re.compile(r"width=(\d+) height=(\d+)")


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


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


def read_the_camera(model, size):
    """产品自报的相机：命令行程序那一路的视口读数（它不链 Qt，一个窗口都不起）。"""
    path = out_path("the-camera.json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "viewport_dump", "--model", fixture(model), "--motion",
                           fixture(model, ".vmd"), "--frame", str(FRAME), "--start", str(FRAME),
                           "--viewport-size", "%dx%d" % size, "--print-vertices", "0", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    blob = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the camera reading did not come out: rc=%r, %s" % (proc.returncode, fold(blob, 900)))
    with open(path, "r", encoding="utf-8") as handle:
        document = json.load(handle)
    return {"view": document["view"], "projection": document["projection"],
            "camera": document.get("camera") or {}, "sha": document.get("camera_matrix_sha256") or ""}


def background_of(picture):
    """画面左上角那一格：模型只占中间那一块，四角是清屏色。"""
    _width, _height, channels, data = picture
    return tuple(data[0:3])


def patch_at(picture, point, half=PATCH_HALF):
    """以 point 为正中那一小片的中位色。"""
    x, y = point
    return patch_colour(picture, (x - 2.0, y - 2.0, x + 2.0, y + 2.0), 0.5, 0.5, half=half)


def own_colour(observed, background, opacity):
    """混合开着时压到背景上的那一格反解出这一块自己的颜色：observed = opacity × own + (1 - opacity) × background。"""
    return [int(round((observed[channel] - (1.0 - opacity) * background[channel]) / opacity)) for channel in range(3)]


# ---------------------------------------------------------------- 判定函数

def blend_problems(label, pixel, front, back, tolerance=MIX_TOLERANCE, margin=STRICT_MARGIN):
    """重叠区的像素是 0.5 × 前 + 0.5 × 后，并且逐通道严格介于两块之间 -> [问题]。"""
    problems = []
    expected = [0.5 * (front[channel] + back[channel]) for channel in range(3)]
    for channel in range(3):
        low, high = sorted((front[channel], back[channel]))
        if not (low + margin <= pixel[channel] <= high - margin):
            problems.append("%s: the channel %d of the overlap pixel %s is %d, and the two blocks are %d and %d"
                            " there: a blended pixel has to lie strictly between them (by at least %d), or one of"
                            " the two blocks was painted over the other without mixing"
                            % (label, channel, tuple(pixel), pixel[channel], low, high, margin))
    worst = max(abs(pixel[channel] - expected[channel]) for channel in range(3))
    if worst > tolerance:
        problems.append("%s: the overlap pixel %s is not half of each block (0.5 × %s + 0.5 × %s = %s; the worst"
                        " channel is %d away, allowed %d): the mixer's weight is not the material's opacity"
                        % (label, tuple(pixel), tuple(front), tuple(back),
                           tuple(int(round(value)) for value in expected), worst, tolerance))
    return problems


def equal_problems(label, pixel, wanted, tolerance=MIX_TOLERANCE):
    """pixel 就是 wanted（每通道差不超过 tolerance）-> [问题]。"""
    worst = max(abs(pixel[channel] - wanted[channel]) for channel in range(3))
    if worst <= tolerance:
        return []
    return ["%s: the pixel is %s and it has to be %s (the worst channel is %d away, allowed %d)"
            % (label, tuple(pixel), tuple(wanted), worst, tolerance)]


def kept_behind_problems(label, pixel, behind, wiped, tolerance=MIX_TOLERANCE):
    """重叠区还是后面那块不透明的颜色，不是近处的半透明压在背景上的颜色 -> [问题]。"""
    problems = equal_problems(label, pixel, behind, tolerance)
    if not problems:
        return problems
    near = max(abs(pixel[channel] - wiped[channel]) for channel in range(3))
    if near <= tolerance:
        problems.append("%s: the pixel %s is the nearer translucent block's own colour over the background: the"
                        " opaque block behind it is not there any more, so the translucent block wrote its depth"
                        % (label, tuple(pixel)))
    return problems


def order_problems(label, back_to_front, front_to_back, minimum=ORDER_DIFFERENCE):
    """两种材质顺序给出的重叠区颜色不同 -> [问题]。"""
    gap = max(abs(back_to_front[channel] - front_to_back[channel]) for channel in range(3))
    if gap >= minimum:
        return []
    return ["%s: the two material orders give the same overlap pixel %s (the largest channel difference is %d and"
            " at least %d is needed): the draw order does not follow the order the materials sit in the asset"
            % (label, tuple(back_to_front), gap, minimum)]


# ---------------------------------------------------------------- 画面上的那几格

def rects_of(camera, blocks, size):
    return {name: block_rect(camera, blocks[name], size) for name in (OPAQUE, TRANSLUCENT)}


def overlap_of(rects):
    near, far = rects[TRANSLUCENT], rects[OPAQUE]
    return (max(near[0], far[0]), max(near[1], far[1]), min(near[2], far[2]), min(near[3], far[3]))


def reading_points(rects):
    """三格读数：重叠区正中、近块专有的那一条、远块专有的那一条。"""
    near, far = rects[TRANSLUCENT], rects[OPAQUE]
    overlap = overlap_of(rects)
    return {
        "overlap": ((overlap[0] + overlap[2]) / 2.0, (overlap[1] + overlap[3]) / 2.0),
        "translucent_only": ((near[0] + far[0]) / 2.0, (near[1] + near[3]) / 2.0),
        "opaque_only": ((near[2] + far[2]) / 2.0, (far[1] + far[3]) / 2.0),
    }


def premise_problems(size, rects, points):
    """两块的画面矩形互相重叠、各自留出一条够宽的专有那一条、全在画面里 -> [问题]。"""
    problems = []
    for name, rect in sorted(rects.items()):
        if rect[0] < 8.0 or rect[1] < 8.0 or rect[2] > size[0] - 8.0 or rect[3] > size[1] - 8.0:
            problems.append("the block %r lands at columns %.1f..%.1f rows %.1f..%.1f, which does not fit inside"
                            " the %dx%d picture: this sample does not show both blocks whole"
                            % (name, rect[0], rect[2], rect[1], rect[3], size[0], size[1]))
    overlap = overlap_of(rects)
    if overlap[2] - overlap[0] < MIN_OVERLAP_PIXELS or overlap[3] - overlap[1] < MIN_OVERLAP_PIXELS:
        problems.append("the two blocks overlap in columns %.1f..%.1f rows %.1f..%.1f, which is %d x %d pixel(s)"
                        " (at least %d x %d are needed): the overlap is where the blend is read"
                        % (overlap[0], overlap[2], overlap[1], overlap[3], overlap[2] - overlap[0],
                           overlap[3] - overlap[1], MIN_OVERLAP_PIXELS, MIN_OVERLAP_PIXELS))
    near, far = rects[TRANSLUCENT], rects[OPAQUE]
    if far[0] - near[0] < MIN_BAND_PIXELS + 2 * PATCH_HALF:
        problems.append("the translucent block has only %.1f column(s) that the opaque block does not cover"
                        " (at least %d are needed): its own colour over the background cannot be read"
                        % (far[0] - near[0], MIN_BAND_PIXELS + 2 * PATCH_HALF))
    if far[2] - near[2] < MIN_BAND_PIXELS + 2 * PATCH_HALF:
        problems.append("the opaque block has only %.1f column(s) that the translucent block does not cover"
                        " (at least %d are needed): the colour that has to stay behind cannot be read"
                        % (far[2] - near[2], MIN_BAND_PIXELS + 2 * PATCH_HALF))
    for name, point in sorted(points.items()):
        if not (0 <= point[0] < size[0] and 0 <= point[1] < size[1]):
            problems.append("the reading point %r of %r is outside the %dx%d picture"
                            % (point, name, size[0], size[1]))
    return problems


def order_premise_problems(back_order, front_order, opacity, depth):
    """一份样机先远后近、另一份反过来；近的那块不透明度小于 1、远的那块等于 1 -> [问题]。"""
    problems = []
    if back_order != list(reversed(front_order)):
        problems.append("the two samples' material orders are %s and %s: this judgement needs them to be reverses"
                        " of one another, otherwise the difference between the two pictures is not the order"
                        % (back_order, front_order))
    if back_order[:1] != [OPAQUE] or front_order[:1] != [TRANSLUCENT]:
        problems.append("the sample whose name says back-to-front has to draw the opaque block first and the"
                        " sample whose name says front-to-back the translucent one (they draw %s and %s)"
                        % (back_order, front_order))
    for name in (OPAQUE, TRANSLUCENT):
        if name not in opacity:
            problems.append("the asset has no material named %r (it carries %s), so the blend cannot be read at all"
                            % (name, sorted(opacity)))
    if problems:
        return problems
    if abs(opacity[OPAQUE] - 1.0) > 1e-6:
        problems.append("the opaque block's opacity is %.3f and it has to be 1: this judgement needs one of the two"
                        " blocks to be opaque" % opacity[OPAQUE])
    if not (0.0 < opacity[TRANSLUCENT] < 1.0):
        problems.append("the translucent block's opacity is %.3f and it has to be between 0 and 1"
                        % opacity[TRANSLUCENT])
    if depth[TRANSLUCENT] >= depth[OPAQUE] - 1.0:
        problems.append("the translucent block is not clearly nearer the camera than the opaque one (their depths"
                        " are %.1f and %.1f): the depth test would not decide the same way in both orders"
                        % (depth[TRANSLUCENT], depth[OPAQUE]))
    return problems


def depth_of(block, eye):
    """这一块到相机有多远（按它四个顶点的中心与 eye）。"""
    vertices = block["vertices"]
    centre = [sum(vertex["position"][axis] for vertex in vertices) / float(len(vertices)) for axis in range(3)]
    return sum((eye[axis] - centre[axis]) ** 2 for axis in range(3)) ** 0.5


class TheBlendAndTheDrawOrderTest(unittest.TestCase):
    """一个窗口、一个会话：两份样机 x gpu / cpu，四张图。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.blocks = {}
        cls.order = {}
        cls.opacity = {}
        cls.diffuse = {}
        for name in (BACK_TO_FRONT, FRONT_TO_BACK):
            geometry = read_pmx_geometry(fixture(name))
            cls.blocks[name] = {block["name"]: block for block in geometry["materials"]}
            cls.order[name] = [block["name"] for block in geometry["materials"]]
            materials = read_pmx_material_facts(fixture(name))["materials"]
            cls.opacity[name] = {material["name"]: material["diffuse"][3] for material in materials}
            cls.diffuse[name] = {material["name"]: material["diffuse"] for material in materials}
        cls.port = Port(label="t167-blend", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.cases = {}
        for name in (BACK_TO_FRONT, FRONT_TO_BACK):
            cls.load(name)
            if name == BACK_TO_FRONT:
                #   三个叠加层开关关掉：画面里除了模型就只剩背景，重叠区与两块的专有那一条才说得清。
                turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
                if (turned or {}).get("exit_code") != 0:
                    raise AssertionError("the three overlay switches could not be turned off, so every picture"
                                         " below would carry the grid and the axes: %s"
                                         % fold(json.dumps(turned), 700))
            for device in (GPU, CPU):
                path = out_path("%s-%s.png" % (name, device))
                if os.path.isfile(path):
                    os.remove(path)
                cls.cases[(name, device)] = {
                    "answer": cls.op("render_frame", {"output": path, "device": device}),
                    "path": path,
                }
        size = picture_size_of(cls.cases[(BACK_TO_FRONT, GPU)]["answer"])
        if size is None:
            raise AssertionError("the gpu arm names no picture size, so the camera cannot be taken at the same"
                                 " aspect: %s" % fold(json.dumps(cls.cases[(BACK_TO_FRONT, GPU)]["answer"]), 700))
        cls.size = size
        cls.camera_reading = read_the_camera(BACK_TO_FRONT, size)
        cls.camera = mat_mul(cls.camera_reading["projection"], cls.camera_reading["view"])
        cls.eye = cls.camera_reading["camera"].get("eye") or [0.0, 0.0, 0.0]
        cls.rects = rects_of(cls.camera, cls.blocks[BACK_TO_FRONT], cls.size)
        cls.points = reading_points(cls.rects)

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
                            % (fixture(name), fixture(name, ".vmd"), FRAME))
        if not (answer or {}).get("ok"):
            raise AssertionError("the sample %r never got loaded, so its arms spin on nothing: %s"
                                 % (name, fold(json.dumps(answer))))

    def picture(self, name, device):
        case = self.cases[(name, device)]
        answer = case["answer"]
        self.assertEqual((answer or {}).get("exit_code"), 0,
                         "the %s arm on %s did not draw at all: %s"
                         % (device, name, fold(json.dumps(answer), 700)))
        self.assertEqual(renderer_of(answer), device,
                         "the arm meant to be the %s did not report %s as the renderer that drew it: %s"
                         % (device, device, fold(json.dumps(answer), 700)))
        self.assertTrue(os.path.isfile(case["path"]), "the %s arm on %s left no picture at %s: %s"
                        % (device, name, case["path"], fold(json.dumps(answer), 700)))
        return png_pixels(case["path"])

    def readings(self, name):
        """这一份样机的三格读数：重叠区、近块压在背景上、远块自己的颜色，以及背景色。"""
        picture = self.picture(name, GPU)
        background = background_of(picture)
        got = {
            "background": background,
            "overlap": patch_at(picture, self.points["overlap"]),
            "translucent_over_background": patch_at(picture, self.points["translucent_only"]),
            "opaque": patch_at(picture, self.points["opaque_only"]),
        }
        opacity = self.opacity[name][TRANSLUCENT]
        got["translucent"] = tuple(own_colour(got["translucent_over_background"], background, opacity))
        print("[T167-reading] %s %dx%d background=%s material order=%s | overlap=%s | translucent over the"
              " background=%s -> own colour=%s (opacity %.2f) | opaque=%s"
              % (name, picture[0], picture[1], tuple(background), self.order[name], tuple(got["overlap"]),
                 tuple(got["translucent_over_background"]), got["translucent"], opacity,
                 tuple(got["opaque"])))
        return got

    # ------------------------------------------------------------ 前提

    def test_00_the_sample_puts_one_opaque_block_behind_one_translucent_one(self):
        problems = premise_problems(self.size, self.rects, self.points)
        problems += order_premise_problems(self.order[BACK_TO_FRONT], self.order[FRONT_TO_BACK],
                                           self.opacity[BACK_TO_FRONT],
                                           {OPAQUE: depth_of(self.blocks[BACK_TO_FRONT][OPAQUE], self.eye),
                                            TRANSLUCENT: depth_of(self.blocks[BACK_TO_FRONT][TRANSLUCENT],
                                                                  self.eye)})
        drawn = 0
        opaque = self.picture(BACK_TO_FRONT, GPU)
        width, height, channels, data = opaque
        for at in range(0, width * height * channels, channels):
            if tuple(data[at:at + 3]) != background_of(opaque):
                drawn += 1
        problems += [] if drawn >= 2 * MIN_DRAWN_PIXELS else [
            "%s: only %d pixel(s) of this picture are not the background (at least %d are needed for two blocks):"
            " the two blocks are not both in the picture, so nothing below can be judged"
            % (BACK_TO_FRONT, drawn, 2 * MIN_DRAWN_PIXELS)]
        for name, rect in sorted(self.rects.items()):
            print("[T167-rect] %s: rows %.1f..%.1f, columns %.1f..%.1f" % (name, rect[1], rect[3], rect[0], rect[2]))
        print("[T167-points] overlap=%s translucent only=%s opaque only=%s"
              % (self.points["overlap"], self.points["translucent_only"], self.points["opaque_only"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_00b_the_camera_the_product_reports_is_the_one_that_drew_these_pictures(self):
        drawn = camera_of(self.cases[(BACK_TO_FRONT, GPU)]["answer"])
        print("[T167-camera] camera_matrix_sha256=%s (the reading's %s)" % (drawn, self.camera_reading["sha"]))
        problems = []
        if not drawn:
            problems.append("the answer of the frame that was drawn names no camera at all, so the rectangles"
                            " above cannot be placed")
        elif drawn != self.camera_reading["sha"]:
            problems.append("the camera that drew the frame is %s and the camera whose matrices were read is %s:"
                            " two different cameras, so every reading below would land somewhere else"
                            % (drawn, self.camera_reading["sha"]))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 一、从后往前画：混合

    def test_01_back_to_front_blends_the_nearer_block_over_the_far_one(self):
        got = self.readings(BACK_TO_FRONT)
        problems = blend_problems("the back-to-front picture, where the two blocks overlap", got["overlap"],
                                  got["translucent"], got["opaque"])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 二、从前往后画：不写深度

    def test_02_front_to_back_keeps_the_opaque_block_behind_the_translucent_one(self):
        got = self.readings(FRONT_TO_BACK)
        problems = kept_behind_problems("the front-to-back picture, where the two blocks overlap",
                                        got["overlap"], got["opaque"], got["translucent_over_background"])
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 三、顺序 = 材质顺序

    def test_03_the_two_material_orders_give_the_two_pictures_their_own_results(self):
        back = self.readings(BACK_TO_FRONT)
        front = self.readings(FRONT_TO_BACK)
        problems = order_problems("the two samples drawn in one session", back["overlap"], front["overlap"])
        problems += blend_problems("the back-to-front picture, where the two blocks overlap", back["overlap"],
                                   back["translucent"], back["opaque"])
        problems += kept_behind_problems("the front-to-back picture, where the two blocks overlap",
                                         front["overlap"], front["opaque"], front["translucent_over_background"])
        print("[T167-order] back-to-front overlap=%s front-to-back overlap=%s"
              % (tuple(back["overlap"]), tuple(front["overlap"])))
        self.assertEqual(problems, [], "\n".join(problems))

    # ------------------------------------------------------------ 四、cpu 那一份不受影响

    def test_04_the_cpu_arm_draws_the_same_grey_model_for_both_orders(self):
        back = self.picture(BACK_TO_FRONT, CPU)
        front = self.picture(FRONT_TO_BACK, CPU)
        worst, differing = picture_difference(back, front)
        print("[T167-cpu] %dx%d, the two orders are %d pixel(s) apart, one channel by up to %d"
              % (back[0], back[1], differing if differing is not None else -1, worst))
        problems = []
        if worst < 0:
            problems.append("the two cpu pictures are %dx%d and %dx%d: they are not even the same size"
                            % (back[0], back[1], front[0], front[1]))
        elif worst > 0:
            problems.append("the two cpu pictures differ in %d pixel(s) and one channel by up to %d: the cpu arm"
                            " reads no material field, so the order the materials sit in the asset may not reach"
                            " its picture" % (differing, worst))
        for name, picture in ((BACK_TO_FRONT, back), (FRONT_TO_BACK, front)):
            problems += grey_problems("the cpu arm on %s" % name, picture, floor=2 * MIN_DRAWN_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证（不需要窗口）：把坏读数喂进上面那同一个判定函数，它们必须红并点名。"""

    #: 样机自己写下的两位颜色：远的不透明那块、近的半透明那块（判据把 diffuse 落成 8 位）。
    OPAQUE = tuple(int(round(255.0 * value)) for value in (0.20, 0.80, 0.50))
    TRANSLUCENT = tuple(int(round(255.0 * value)) for value in (0.85, 0.20, 0.35))
    BACKGROUND = BACKGROUND
    OPACITY = 0.5

    def blended(self):
        return tuple(int(round(0.5 * (near + far))) for near, far in zip(self.TRANSLUCENT, self.OPAQUE))

    def over_background(self):
        return tuple(int(round(self.OPACITY * near + (1.0 - self.OPACITY) * self.BACKGROUND[channel]))
                     for channel, near in enumerate(self.TRANSLUCENT))

    def test_an_overlap_that_is_the_nearer_block_turns_the_blend_criterion_red(self):
        good = self.blended()
        self.assertEqual(blend_problems("the control arm", good, self.TRANSLUCENT, self.OPAQUE), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        problems = blend_problems("a doctored frame", self.TRANSLUCENT, self.TRANSLUCENT, self.OPAQUE)
        joined = "\n".join(problems)
        self.assertTrue(problems, "an overlap pixel that is the nearer block's own colour (the blend switched off)"
                                  " went green: the criterion would then only judge 'the near block was painted'")
        self.assertIn("strictly between", joined)
        print("[T167-reverse-blend] %s" % problems[0])

    def test_an_overlap_that_is_the_background_turns_the_blend_criterion_red(self):
        problems = blend_problems("a doctored frame", self.BACKGROUND, self.TRANSLUCENT, self.OPAQUE)
        self.assertTrue(problems, "a frame where the overlap is the background went green")
        print("[T167-reverse-blend-background] %s" % problems[0])

    def test_an_overlap_that_lost_the_block_behind_turns_the_kept_behind_criterion_red(self):
        good = self.OPAQUE
        self.assertEqual(kept_behind_problems("the control arm", good, self.OPAQUE, self.over_background()), [],
                         "the control arm is red to begin with")
        problems = kept_behind_problems("a doctored frame", self.over_background(), self.OPAQUE,
                                        self.over_background())
        joined = "\n".join(problems)
        self.assertTrue(problems, "an overlap that is only the nearer block over the background went green: the"
                                  " criterion would not see a translucent block that wrote its depth")
        self.assertIn("wrote its depth", joined)
        print("[T167-reverse-kept] %s" % problems[0])

    def test_two_orders_that_give_one_picture_turn_the_order_criterion_red(self):
        self.assertEqual(order_problems("the control arm", self.blended(), self.OPAQUE), [],
                         "the control arm is red to begin with")
        problems = order_problems("a doctored frame", self.OPAQUE, self.OPAQUE)
        joined = "\n".join(problems)
        self.assertTrue(problems, "two readings that are the same picture went green: the order criterion would"
                                  " then only judge 'something was drawn'")
        self.assertIn("draw order", joined)
        print("[T167-reverse-order] %s" % problems[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
