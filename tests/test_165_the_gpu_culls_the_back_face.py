#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 背面剔除是 gpu 那一份的事实（这一版有没有 gpu 是链接期事实），而它只能由一台真窗口
#   画出来的像素回答：一个窗口、一个会话，两个视角各画一张 gpu 与一张 cpu。离屏窗口建不出图形后端，
#   也就没有像素可判。
"""gpu 默认剔除背面，声明禁用剔除的那一块两面都画，cpu 那一份仍然两面都画。

判的是外部行为：控制端口那几条答案与盘上四张 PNG 的像素。期望值来自样机自己写下的三块的位置、法线
与通道占优（判据自己从 PMX 字节里读材质表），不抄产品的中间量，不与存盘基线比。

样机 two-facing-quads 把三块并排、互不重叠、颜色各按一个通道占优的方块排在同一行：A 的法线朝 +z、
四角从 +z 看逆时针；B 的法线朝 -z、四角从 +z 看顺时针（A 的镜像写法）；C 与 B 同一种写法，但材质声明
了禁用剔除。相机是产品自己的默认相机（站在这一排的 -z 那一边往 +z 看），第二个视角是把相机绕到平面
的另一边。

一、前视角、gpu：A 在（够满），B 的像素数等于 0（B 与 A 是同一块方块的两种写法，两种写法只能活一种）。
二、后视角、gpu：B 在（够满），A 的像素数等于 0。
三、两个视角下 C 都在：材质声明禁用剔除时两块面都画。
四、cpu 臂：两个视角下三块都在（画面里三组分开的竖条），而且那两张图里没有一个像素带色相（灰模）。

射程：它判的是"哪一块的三角形活下来"与"声明禁用剔除之后两块面都画"。它不判哪一边算正面是怎么定的
（那是产品里一处具名常量的事，这一条只判那个常量的两边在像素上真的对调）、不判逐点像素、不判光照
公式，也不判贴图与半透明（这一份样机没有贴图、不透明度都是 1）。

成对交付：每条判据旁边都有一条把坏读数喂进同一个判定函数的反证（"B 也在"、期望的那块不在、一张只
有两个竖条的 cpu 图、一帧带色相），外加一次产品侧真注入：把绘制用的管线固定成不剔除之后第一条判据
当场红（B 应当消失却还在）。

# WINDOW-MODULE 的理由就在上面那三行：gpu 只在链了界面层的那个程序里，而它的真出图只有一台真窗口
#   画得出来。这一条起一个窗口、一个会话，四张图都是它自己的请求。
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
#   颜色分簇那一份口径只有一处：哪一块占了哪个通道，两个模块判的是同一件事。
from test_163_the_gpu_draws_once_per_material import partition  # noqa: E402
from test_162_the_material_segments_of_an_instance import read_pmx_material_facts  # noqa: E402
from test_164_the_eight_cell_stream_and_the_grey_cpu import grey_problems  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t165-back-face-culling")
MODEL = "two-facing-quads"
FRAME = 0

GPU = "gpu"
CPU = "cpu"

PLUS_Z = "facing-plus-z"
MINUS_Z = "facing-minus-z"
UNCULLED = "facing-minus-z-unculled"

#: 这一条是实验的读数：默认相机在那一排方块的 -z 那一边往 +z 看，这个视角里活下来的是法线朝 +z 的
#: 那一块；相机绕到另一边之后活下来的是法线朝 -z 的那一块。两边是同一块方块的两种写法，翻一处就整体对调。
FRONT_VIEW_DRAWN = PLUS_Z
BACK_VIEW_DRAWN = MINUS_Z

#: 相机绕到另一边的那个数：轨道是每一像素 0.01 弧度，绕到平面的另一边要 pi。
ORBIT_TO_THE_BACK = "314"
ORBIT_YAW = re.compile(r"yaw (-?[0-9.]+) -> (-?[0-9.]+)")

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一块方块在这个视口里是上万个像素：这道门槛判的是"这一块真的画出来了"。
MIN_GROUP_PIXELS = 500
#: 一块方块被剔除时一个像素都不许留下。
CULLED_PIXELS = 0
#: 一个像素属于哪一块：那个通道要压过另外两个这么多倍。
DOMINANCE = 1.5
#: 样机把三块并排、互不重叠地摆在同一行上。
BLOCKS = 3


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def asset_materials(path=fixture(MODEL)):
    return read_pmx_material_facts(path)["materials"]


def counts_by_material(picture, materials):
    """每一块材质在这个画面里占了多少像素（按通道占优分簇）+ 背景色。"""
    families, _strangers, background = partition(picture, materials)
    return {materials[slot]["name"]: len(pixels) for slot, pixels in enumerate(families)}, background


def visibility_problems(view, counts, expected, floor=MIN_GROUP_PIXELS):
    """每一块在这个视角下应该在 / 不应该在 -> [问题]；红里点名是哪一块、哪个视角。"""
    problems = []
    for name in sorted(expected):
        want = expected[name]
        if name not in counts:
            problems.append("%s: the asset has no material named %r, so this judgement cannot be read at all"
                            " (it carries %s)" % (view, name, ", ".join(repr(other) for other in sorted(counts))))
            continue
        got = counts[name]
        if want and got < floor:
            problems.append("%s: the block %r is drawn on %d pixel(s) and at least %d are needed: its normal"
                            " faces this camera, so its triangle is the one this view has to keep"
                            % (view, name, got, floor))
        if not want and got != CULLED_PIXELS:
            problems.append("%s: the block %r is drawn on %d pixel(s) and it has to be %d: its normal points"
                            " away from this camera, so back-face culling has to throw that triangle away"
                            % (view, name, got, CULLED_PIXELS))
    return problems


def drawn_columns(picture, background=BACKGROUND):
    """画出来的像素按列分组：每一组是 [第一列, 最后一列, 像素数]（背景不算画出来的）。"""
    width, height, channels, data = picture
    per_column = [0] * width
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if tuple(data[at:at + 3]) != background:
                per_column[x] += 1
    groups = []
    for x, count in enumerate(per_column):
        if count == 0:
            continue
        if groups and groups[-1][1] == x - 1:
            groups[-1][1] = x
            groups[-1][2] += count
        else:
            groups.append([x, x, count])
    return [tuple(group) for group in groups]


def block_count_problems(view, picture, blocks=BLOCKS, floor=MIN_GROUP_PIXELS, background=BACKGROUND):
    """这个视角下并排的那几块都在、各自分开、每一块都够满 -> [问题]。"""
    groups = drawn_columns(picture, background)
    problems = []
    if len(groups) != blocks:
        problems.append("%s: this %dx%d picture shows %d group(s) of drawn columns where this sample has %d"
                        " block(s) side by side (%s): the cpu arm draws both sides of every triangle, so not one"
                        " block may be missing from it"
                        % (view, picture[0], picture[1], len(groups), blocks,
                           ", ".join("columns %d..%d: %d pixel(s)" % group for group in groups)
                           or "nothing is drawn at all"))
    for group in groups:
        if group[2] < floor:
            problems.append("%s: the group of drawn columns %d..%d holds %d pixel(s) and at least %d are needed"
                            " for one block" % (view, group[0], group[1], group[2], floor))
    return problems, groups


def yaw_of(answer):
    """绕行那一条答案里报的 yaw（前, 后）；没有那一行就是 (None, None)。"""
    found = ORBIT_YAW.search(str((answer or {}).get("text") or ""))
    if not found:
        return None, None
    return float(found.group(1)), float(found.group(2))


def behind_problems(answer, quarter_turn=1.5707963267948966):
    """相机真的绕到了这一排方块的背后（|yaw| 过了四分之一圈）-> [问题]。"""
    before, after = yaw_of(answer)
    if after is None:
        return ["the orbit answered no yaw at all, so 'the camera stands on the other side of the blocks'"
                " cannot be read: %s" % fold(json.dumps(answer), 600)]
    if abs(after) <= quarter_turn:
        return ["the orbit left the camera at yaw %s (from %s) which is still on the same side of the blocks"
                " as the default camera (it has to pass a quarter turn, %s): the second view below would be the"
                " first view again" % (after, before, quarter_turn)]
    return []


class TheGpuCullsTheBackFaceTest(unittest.TestCase):
    """一个窗口、一个会话：两个视角各一张 gpu 与一张 cpu，四张图。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.materials = asset_materials()
        cls.port = Port(label="t165-back-face", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.loaded = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                                "mmdm.invoke_operator('open_motion', path=%r)\n"
                                "mmdm.invoke_operator('set_frame', frame=%d)\n"
                                % (fixture(MODEL), fixture(MODEL, ".vmd"), FRAME))
        if not (cls.loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(json.dumps(cls.loaded)))
        #   三个叠加层开关关掉：画面里除了模型就只剩背景，通道占优与三组竖条才说得清。
        cls.turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (cls.turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so every picture below"
                                 " would carry the grid and the axes: %s" % fold(json.dumps(cls.turned), 700))
        cls.front = {device: cls.render("front-%s.png" % device, device) for device in (GPU, CPU)}
        cls.orbit = cls.op("move_camera", {"gesture": "orbit", "dx": ORBIT_TO_THE_BACK, "dy": "0"})
        cls.back = {device: cls.render("back-%s.png" % device, device) for device in (GPU, CPU)}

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
    def render(cls, name, device):
        path = out_path(name)
        if os.path.isfile(path):
            os.remove(path)
        answer = cls.op("render_frame", {"output": path, "device": device})
        return {"answer": answer, "path": path}

    def picture(self, view, device):
        arm = (self.front if view == "front" else self.back)[device]
        answer, path = arm["answer"], arm["path"]
        self.assertEqual((answer or {}).get("exit_code"), 0,
                         "the %s arm of the %s view did not draw at all: %s"
                         % (device, view, fold(json.dumps(answer), 700)))
        self.assertTrue(os.path.isfile(path), "the %s arm of the %s view left no picture at %s: %s"
                        % (device, view, path, fold(json.dumps(answer), 700)))
        return png_pixels(path)

    def reading(self, view):
        picture = self.picture(view, GPU)
        counts, background = counts_by_material(picture, self.materials)
        print("[T165-%s] gpu %dx%d background=%s %s"
              % (view, picture[0], picture[1], tuple(background),
                 " | ".join("%s: %d pixel(s)" % (name, counts.get(name, 0)) for name in sorted(counts))))
        return counts

    def test_01_the_camera_really_orbited_to_the_other_side(self):
        before, after = yaw_of(self.orbit)
        print("[T165-orbit] yaw %s -> %s (gesture=orbit dx=%s dy=0)" % (before, after, ORBIT_TO_THE_BACK))
        problems = behind_problems(self.orbit)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_the_front_view_draws_the_block_whose_side_the_camera_sees(self):
        counts = self.reading("front")
        expected = {FRONT_VIEW_DRAWN: True, BACK_VIEW_DRAWN: False, UNCULLED: True}
        problems = visibility_problems("the front view (the default camera)", counts, expected)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_back_view_swaps_the_two_sides(self):
        counts = self.reading("back")
        expected = {BACK_VIEW_DRAWN: True, FRONT_VIEW_DRAWN: False, UNCULLED: True}
        problems = visibility_problems("the back view (the camera orbited to the other side)", counts, expected)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_the_block_that_disables_culling_is_drawn_in_both_views(self):
        problems = []
        for view in ("front", "back"):
            counts = self.reading(view)
            problems += visibility_problems("the %s view" % view, counts, {UNCULLED: True})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_05_the_cpu_arm_draws_all_three_blocks_in_both_views(self):
        problems = []
        for view in ("front", "back"):
            picture = self.picture(view, CPU)
            found, groups = block_count_problems("the cpu arm, the %s view" % view, picture)
            width, height, channels, data = picture
            hues = sum(1 for at in range(0, width * height * channels, channels)
                       if not (data[at] == data[at + 1] == data[at + 2]))
            print("[T165-cpu-%s] %dx%d %d group(s): %s; %d pixel(s) with a hue"
                  % (view, width, height, len(groups),
                     ", ".join("columns %d..%d: %d pixel(s)" % group for group in groups), hues))
            problems += found
            problems += grey_problems("the cpu arm, the %s view" % view, picture,
                                      floor=BLOCKS * MIN_GROUP_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证：把坏读数喂进同一个判定函数，它们必须红并点名是哪一块、哪个视角。"""

    def test_a_block_that_is_still_there_turns_the_front_view_red_and_names_it(self):
        control = {PLUS_Z: 11000, MINUS_Z: 0, UNCULLED: 10800}
        expected = {FRONT_VIEW_DRAWN: True, BACK_VIEW_DRAWN: False, UNCULLED: True}
        self.assertEqual(visibility_problems("the control arm", control, expected), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        doctored = dict(control)
        doctored[BACK_VIEW_DRAWN] = 11000
        problems = visibility_problems("the front view", doctored, expected)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a front view where the back-facing block survived went green: the culling"
                                  " criterion spins on nothing")
        self.assertIn(BACK_VIEW_DRAWN, joined)
        self.assertIn("the front view", joined)
        print("[T165-reverse-front] %s" % problems[0])

    def test_the_expected_block_missing_turns_the_back_view_red_and_names_it(self):
        control = {PLUS_Z: 0, MINUS_Z: 11000, UNCULLED: 10800}
        expected = {BACK_VIEW_DRAWN: True, FRONT_VIEW_DRAWN: False, UNCULLED: True}
        self.assertEqual(visibility_problems("the control arm", control, expected), [],
                         "the control arm is red to begin with")
        doctored = dict(control)
        doctored[BACK_VIEW_DRAWN] = 0
        problems = visibility_problems("the back view", doctored, expected)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a back view with nothing drawn at all went green")
        self.assertIn(BACK_VIEW_DRAWN, joined)
        self.assertIn("at least %d" % MIN_GROUP_PIXELS, joined)
        print("[T165-reverse-back] %s" % problems[0])

    def test_a_culling_disabled_block_that_vanished_turns_red_and_names_it(self):
        control = {PLUS_Z: 11000, MINUS_Z: 0, UNCULLED: 10800}
        self.assertEqual(visibility_problems("the control arm", control, {UNCULLED: True}), [],
                         "the control arm is red to begin with")
        doctored = dict(control)
        doctored[UNCULLED] = 0
        problems = visibility_problems("the back view", doctored, {UNCULLED: True})
        self.assertTrue(problems, "a block whose material disables culling disappeared from the back view and"
                                  " the criterion stayed green")
        self.assertIn(UNCULLED, "\n".join(problems))
        print("[T165-reverse-unculled] %s" % problems[0])

    def test_two_groups_of_columns_turn_the_cpu_block_count_red(self):
        grey = (85, 85, 85)
        picture = self.picture_of((grey, None, grey))
        problems, groups = block_count_problems("the cpu arm, the control arm", picture, blocks=2, floor=4)
        self.assertEqual(problems, [], "the control arm is red to begin with")
        problems, groups = block_count_problems("the cpu arm, a doctored frame", picture, blocks=BLOCKS, floor=4)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a cpu picture with two blocks where the sample has three went green")
        self.assertIn("3 block(s)", joined)
        print("[T165-reverse-cpu-count] %s" % problems[0].replace("\n", " "))

    def test_a_hued_cpu_picture_turns_the_grey_criterion_red(self):
        control = self.picture_of(((85, 85, 85), (85, 85, 85), (85, 85, 85)))
        self.assertEqual(grey_problems("the control arm", control, floor=4, background=BACKGROUND), [],
                         "the control arm is red to begin with")
        doctored = self.picture_of(((85, 85, 85), (200, 40, 40), (85, 85, 85)))
        problems = grey_problems("the cpu arm, a doctored frame", doctored, floor=4, background=BACKGROUND)
        self.assertTrue(problems, "a cpu frame with a coloured pixel went green")
        self.assertIn("(200, 40, 40)", "\n".join(problems))
        print("[T165-reverse-cpu-grey] %s" % problems[0])

    def test_a_camera_that_stayed_on_the_same_side_turns_red(self):
        answer = {"text": "view navigation (orbit, middle button): yaw 0.000000 -> 0.400000, pitch 0.000000"
                          " -> 0.000000"}
        problems = behind_problems(answer)
        self.assertTrue(problems, "an orbit that left the camera in front of the blocks went green")
        self.assertIn("0.4", "\n".join(problems))
        self.assertEqual(behind_problems({"text": "yaw 0.000000 -> 3.140000, pitch 0.000000 -> 0.000000"}), [],
                         "the orbit that really went to the other side is red to begin with")

    @staticmethod
    def picture_of(bands, width=300, height=60, background=BACKGROUND):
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
