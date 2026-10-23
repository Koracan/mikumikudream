#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""窗口那一跑多一格渲染器 gpu，背景改成中灰 63,63,63（票 06）。

判的是外部行为：控制端口的退出码与答案里那几格结构化读数、盘上那张 PNG 的像素、会话那几格状态。
不判措辞（只判"那句话点名了谁"）、不读源码文本、不与存盘基线比。

一、一台真窗口上（QT_QPA_PLATFORM=windows）：这一版程序有 gpu 那一格，而窗口宿主缺省就画在它上面。
    那条 [OK] render_frame 行报得出 renderer="gpu"、真实的 backend 与适配器（连带它是哪一种设备）；
    成图四角是显示声明那一份背景 (63,63,63)，而画面里不止背景（这一帧真的画进去了）；
    同一次跑里再让 cpu 画同一帧，两臂画出来的东西落在同一块地方（翻过来或错位的回读正是这条看不见
    的坏法：四角都是背景，另外两条判据也都不红）；--device 只影响这一次调用，会话那一格前后相同。

二、一台没有图形后端的窗口上（offscreen）：选 gpu 是具名拒绝、一个 PNG 都不留，会话那一格不动；
    而同一个请求去掉 --device 就画得出来（所以红的那一条确确实实是 gpu 那一格，不是请求本身坏了）。

三、命令行宿主仍然是 cpu：同一台机器上另一种宿主，读的是它自己的会话那一格。

射程：这条绿说的是"这一版二进制里有 gpu、窗口宿主缺省用它、它画出的那一帧的背景是显示声明那一份、
没有图形后端时选它是拒绝且不留文件"。它不判 gpu 与 cpu 的像素逐点相同（那是各机器驱动的多边形规则，
不是这一版的事实），也不判窗口里那块控件自己清屏成什么颜色（那一格在真窗口里的取值没有一条能稳定取到
的读数）。窗口里的网格 / 坐标轴 / 手柄是另一张票的事：这里把三个开关关掉之后再比两臂，比的才是同一帧。

成对交付：每一条正控旁边都有一条把坏读数喂进同一个判定函数的反证（画这一帧的不是 gpu、这一版没有那个
渲染器、背景换回旧的那个深色、两臂落在两头、那一格换掉、两臂里一臂是空的）。第一条判据的反证就是票面
那一句：把 gpu 从表里摘掉之后，那条行会变成"这一版没有那个渲染器"的拒绝，判定当场红并点名 gpu。

# WINDOW-MODULE: 这一版有没有 gpu 是链接期的事实，只能在链接了界面层的那个程序里问；而它缺省落在
#   窗口宿主上，那一格只有一台真窗口会填成 gpu（离屏窗口上它自己说兑现不了）。两次窗口冷启：一台
#   真窗口（它自己的控制端口串完第一条全部）、一台离屏窗口（第二条）。第三条读的是 mmdm.exe 那台
#   后台宿主，一个窗口都不起。
削过（票 11）：原来还有一整类反证（把坏读数喂进判定函数）与「不带 --device 也落到 gpu」那一条（默认值已由 render_device 那一格与 renderer 那一格两向判过）；反证由票面的注入表承担。重新立：哪一件事实答不出「什么改动是对的而它仍然绿」。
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

from control_port_support import Port, fold, setUpModule  # noqa: E402,F401  setUpModule: 那一份 tmp 根
from test_28_gui_screenshot import png_pixels  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "two-material-faces.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
FRAME = 5
TMP = tmp_root.tmp_dir("t155-window-gpu")

GPU = "gpu"
CPU = "cpu"
#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 那一条答案行里带引号的几格（renderer / backend / adapter / path）。
QUOTED_FIELD = re.compile(r'([a-z_]+)="([^"]*)"')
DEVICE_FACTS = "type="
#: 两臂画出来的东西允许错开多少（占那一对像素的比例）。
SAME_PLACE_SHARE = 0.25


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def state_of(answer):
    return (answer or {}).get("state") or {}


def answer_fields(answer):
    """那一条 [OK] render_frame 行里的几格（没有那一行 = 空表）。"""
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return dict(QUOTED_FIELD.findall(body))
    return {}


def corners_of(picture):
    width, height, channels, data = picture
    corners = []
    for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        at = (y * width + x) * channels
        corners.append(tuple(data[at:at + 3]))
    return corners


def mass_of(picture, background=BACKGROUND):
    """画出来的那一片的条数与重心（不是背景色的像素）。"""
    width, height, channels, data = picture
    count = 0
    sum_x = 0.0
    sum_y = 0.0
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if tuple(data[at:at + 3]) != background:
                count += 1
                sum_x += x
                sum_y += y
    if count == 0:
        return 0, 0.0, 0.0
    return count, sum_x / count, sum_y / count


def renderer_problems(label, answer, expected, device_facts=False):
    """那一条答案点的是哪一个渲染器、报的设备是不是真的 -> [问题]。"""
    problems = []
    if (answer or {}).get("exit_code") != 0:
        return ["%s: the request did not run (rc=%r), so which renderer drew the frame cannot be read: %s"
                % (label, (answer or {}).get("exit_code"),
                   fold(json.dumps({key: (answer or {}).get(key) for key in ("refusal", "text")})))]
    fields = answer_fields(answer)
    if not fields:
        return ["%s: the answer prints no [OK] render_frame line at all: %s"
                % (label, fold(str(answer.get("text"))))]
    if fields.get("renderer") != expected:
        problems.append("%s: the answer names the renderer %r and this run asked for %r: %s"
                        % (label, fields.get("renderer"), expected, fold(str(answer.get("text")), 600)))
    backend = fields.get("backend") or ""
    if backend in ("", "?", "null", "none"):
        problems.append("%s: the answer reports no graphics backend at all (backend=%r): a frame that says"
                        " which backend drew it is the whole point of that cell" % (label, backend))
    adapter = fields.get("adapter") or ""
    if not adapter or adapter in ("none", "?"):
        problems.append("%s: the answer reports no adapter at all (adapter=%r)" % (label, adapter))
    elif device_facts and DEVICE_FACTS not in adapter:
        problems.append("%s: the adapter cell %r does not say which kind of device that adapter is (no %r in"
                        " it): a software rasteriser and a real GPU would read the same"
                        % (label, adapter, DEVICE_FACTS))
    return problems


def device_cell(reading):
    """那一格 render_device：既收一段会话状态，也收带 state 那一格的答案。"""
    if not isinstance(reading, dict):
        return None
    if "render_device" in reading:
        return reading.get("render_device")
    return (reading.get("state") or {}).get("render_device")


def cell_problems(label, reading, expected):
    """会话那一格 render_device -> [问题]。"""
    got = device_cell(reading)
    if got == expected:
        return []
    return ["%s: the session reports the render device %r and this host's default is %r: %s"
            % (label, got, expected, fold(json.dumps(reading), 500))]


def corners_problems(label, picture, background=BACKGROUND):
    """四角必须都是显示声明那一份背景 -> [问题]。"""
    corners = corners_of(picture)
    if corners == [background] * 4:
        return []
    return ["%s: the four corners of this %dx%d frame are %s and the background this program declares is %s"
            % (label, picture[0], picture[1], corners, background)]


def drew_something_problems(label, picture, background=BACKGROUND):
    """画面里不止背景（这一帧真的画进去了）-> [问题]。"""
    count, _x, _y = mass_of(picture, background)
    if count > 0:
        return []
    return ["%s: every one of the %d pixel(s) is the background %s: the renderer cleared its target and drew"
            " nothing" % (label, picture[0] * picture[1], background)]


def same_place_problems(label, left, right, share=SAME_PLACE_SHARE):
    """两臂画出来的东西落在同一块地方（同一次跑内两臂之差）-> [问题]。

    一臂画在左上、另一臂画在右下，正是"回读翻过来 / 错位"的样子，而四角与"不止背景"这两条都不红。
    """
    left_count, left_x, left_y = mass_of(left)
    right_count, right_x, right_y = mass_of(right)
    if left_count == 0 or right_count == 0:
        return ["%s: one of the two arms drew nothing at all (%d / %d pixel(s)), so where they drew cannot be"
                " compared" % (label, left_count, right_count)]
    width, height = left[0], left[1]
    apart_x = abs(left_x - right_x)
    apart_y = abs(left_y - right_y)
    if apart_x <= share * width and apart_y <= share * height:
        return []
    return ["%s: the two arms put what they drew in different places: the centroid of one is (%.0f,%.0f) and"
            " of the other (%.0f,%.0f) in a %dx%d frame (allowed apart: %.0f, %.0f) - the offscreen way does"
            " not draw the frame the other renderer draws (a flipped or offset read-back looks exactly like"
            " this)" % (label, left_x, left_y, right_x, right_y, width, height,
                        share * width, share * height)]


def refusal_problems(label, answer, target):
    """选 gpu 在这一台宿主上是一次具名拒绝，而且一个文件都不留 -> [问题]。"""
    problems = []
    if (answer or {}).get("exit_code") != 2:
        problems.append("%s: choosing gpu answered rc=%r (a renderer this host cannot honour is a refusal:"
                        " exit code 2): %s" % (label, (answer or {}).get("exit_code"),
                                               fold(json.dumps(answer), 500)))
    if (answer or {}).get("refused") is not True:
        problems.append("%s: the answer does not report itself as a refusal: %s"
                        % (label, fold(json.dumps(answer), 500)))
    said = str((answer or {}).get("refusal") or "") + " " + str((answer or {}).get("text") or "")
    if GPU not in said:
        problems.append("%s: the refusal does not name the renderer it was given: %s" % (label, fold(said, 500)))
    if os.path.isfile(target):
        problems.append("%s: a refused run left %s on disk (%d byte(s)): not even half a file is allowed"
                        % (label, target, os.path.getsize(target)))
    return problems


def loaded_or_stop(answer):
    if not (answer or {}).get("ok"):
        raise AssertionError("the fixture never got loaded, so every arm of this case spins on nothing: %s"
                             % fold(json.dumps(answer)))


class TheWindowRunDrawsWithTheGpuTest(unittest.TestCase):
    """一、真窗口上：这一帧由 gpu 画，四角是背景，--device 只影响这一次调用。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t155-real-window", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        loaded_or_stop(cls.script(
            "mmdm.invoke_operator('open_model', path=%r)\n"
            "mmdm.invoke_operator('open_motion', path=%r)\n"
            "mmdm.invoke_operator('set_frame', frame=%d)\n" % (MODEL, MOTION, FRAME)))
        cls.before = state_of(cls.op("state", {}))
        #   缺省那一臂（不带 --device）与点名那一臂（--device gpu）都要落到 gpu 上。
        cls.default_path = out_path("the-frame-this-window-draws-by-default.png")
        cls.default_answer = cls.op("render_frame", {"output": cls.default_path})
        cls.gpu_path = out_path("the-frame-this-window-draws.png")
        cls.gpu_answer = cls.op("render_frame", {"output": cls.gpu_path, "device": GPU})
        #   三个显示开关关掉之后再比两臂：那时两张图画的是同一批几何，比"画在哪里"才说得清。
        cls.switched = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        cls.gpu_only_path = out_path("this-frame-on-the-gpu-alone.png")
        cls.gpu_only = cls.op("render_frame", {"output": cls.gpu_only_path})
        cls.cpu_only_path = out_path("the-same-frame-on-the-cpu.png")
        cls.cpu_only = cls.op("render_frame", {"output": cls.cpu_only_path, "device": CPU})
        cls.after = state_of(cls.op("state", {}))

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

    def picture(self, path):
        self.assertTrue(os.path.isfile(path), "%s is not on disk: %s"
                        % (path, fold(json.dumps(self.gpu_answer), 600)))
        return png_pixels(path)

    def test_the_window_host_defaults_to_the_gpu(self):
        print("[T155] the window host's render device: %r" % (self.before.get("render_device"),))
        problems = cell_problems("the window host", self.before, GPU)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_frame_names_the_gpu_and_the_device_that_drew_it(self):
        print("[T155] the window run's frame: %s" % fold(json.dumps(answer_fields(self.gpu_answer))))
        problems = renderer_problems("the window run", self.gpu_answer, GPU, device_facts=True)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_four_corners_are_the_background_this_program_declares(self):
        picture = self.picture(self.gpu_path)
        print("[T155] the window run's frame: %dx%d, corners %s, %d pixel(s) not background"
              % (picture[0], picture[1], corners_of(picture), mass_of(picture)[0]))
        problems = corners_problems("the window run", picture)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_gpu_arm_really_drew_the_frame(self):
        problems = drew_something_problems("the gpu arm", self.picture(self.gpu_only_path))
        self.assertEqual(problems, [], "\n".join(problems))
        problems = renderer_problems("the gpu arm", self.gpu_only, GPU, device_facts=True)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_renderers_put_the_frame_in_the_same_place(self):
        problems = same_place_problems("the same frame on cpu and gpu",
                                       self.picture(self.gpu_only_path), self.picture(self.cpu_only_path))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_device_parameter_changed_nothing_in_the_session(self):
        problems = cell_problems("the session after --device cpu", self.after, GPU)
        problems += cell_problems("the answer of the cpu arm", self.cpu_only, GPU)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.before.get("render_device"), self.after.get("render_device"),
                         "the one-run override moved the session's own cell (%r -> %r)"
                         % (self.before.get("render_device"), self.after.get("render_device")))


class TheHostWithoutAGraphicsBackendRefusesTheGpuTest(unittest.TestCase):
    """二、没有图形后端的窗口上：选 gpu 是具名拒绝、不留文件，同一请求去掉它照样出图。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t155-offscreen-window")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        loaded_or_stop(cls.port.ask_json({"op": "run_script", "script": "import mmdm\n"
                                          "mmdm.invoke_operator('open_model', path=%r)\n"
                                          "mmdm.invoke_operator('open_motion', path=%r)\n"
                                          "mmdm.invoke_operator('set_frame', frame=%d)\n"
                                          % (MODEL, MOTION, FRAME)}))
        cls.before = state_of(cls.op("state", {}))
        cls.target = out_path("must-not-be-written-gpu.png")
        if os.path.isfile(cls.target):
            os.remove(cls.target)
        cls.refusal = cls.op("render_frame", {"output": cls.target, "device": GPU})
        cls.after = state_of(cls.op("state", {}))
        cls.cpu_path = out_path("the-same-request-without-the-device.png")
        cls.cpu_answer = cls.op("render_frame", {"output": cls.cpu_path})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def op(cls, name, params):
        return cls.port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                                  "params": dict(params)})

    def test_this_arm_really_is_a_host_that_cannot_draw_with_the_gpu(self):
        print("[T155] the offscreen window's render device: %r" % (self.before.get("render_device"),))
        self.assertTrue(self.before, "this host reports no session state at all, so the arm below spins on"
                                     " nothing: %s" % fold(json.dumps(self.before)))
        self.assertNotEqual(self.before.get("render_device"), GPU,
                            "a host that cannot build a graphics backend reports %r as the render device it"
                            " draws with" % (self.before.get("render_device"),))

    def test_choosing_the_gpu_is_a_named_refusal_and_leaves_no_picture(self):
        print("[T155] the refusal: %s" % fold(json.dumps(self.refusal.get("refusal")), 500))
        problems = refusal_problems("the offscreen window", self.refusal, self.target)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refusal_moved_no_cell_at_all(self):
        moved = [cell for cell in sorted(self.before)
                 if cell != "world_frame" and self.before.get(cell) != self.after.get(cell)]
        self.assertEqual(moved, [], "a refused choice moved %r in the session: %s"
                         % (moved, fold(json.dumps(self.after), 500)))
        #   世界那一格另有一条口径：要一次世界的读会把它带到会话站着的那一帧上，那是装配的事，不是这一格。
        self.assertEqual(self.after.get("world_frame"), self.after.get("frame"),
                         "the world stands on frame %r while the session stands on %r"
                         % (self.after.get("world_frame"), self.after.get("frame")))

    def test_the_same_request_without_the_device_still_draws(self):
        self.assertEqual(self.cpu_answer.get("exit_code"), 0,
                         "the same request without --device was refused too, so the refusal above is not about"
                         " the gpu cell at all: %s" % fold(json.dumps(self.cpu_answer), 600))
        problems = renderer_problems("this host's own renderer", self.cpu_answer, CPU)
        self.assertEqual(problems, [], "\n".join(problems))
        picture = png_pixels(self.cpu_path)
        problems = corners_problems("the same request without the device", picture)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCommandLineHostStillDrawsWithTheCpuTest(unittest.TestCase):
    """三、命令行宿主仍然是 cpu（窗口宿主那一格是它的对照臂）。"""

    @classmethod
    def setUpClass(cls):
        cls.host = PortOnAHostWithNoWindow(label="t155-command-line")
        if cls.host.port is None:
            raise AssertionError("the background host opened no control port at all")
        cls.answer = cls.host.ask_json({"op": "run_operator", "operator": "state",
                                        "context": "invoke", "params": {}})

    @classmethod
    def tearDownClass(cls):
        host = getattr(cls, "host", None)
        if host is not None:
            host.close()

    def test_the_command_line_host_still_draws_with_the_cpu(self):
        print("[T155] the command line host's render device: %r"
              % (state_of(self.answer).get("render_device"),))
        problems = cell_problems("the command line host", self.answer, CPU)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """四、反证：把坏读数喂进同一个判定函数，它们必须红并点名。"""

    def picture_of(self, width=80, height=60, box=(10, 10, 30, 30)):
        """一对像素：背景色，box 里是另一种颜色（left / top / right / bottom；None = 整张只有背景）。"""
        data = bytearray()
        for y in range(height):
            for x in range(width):
                inside = box is not None and box[0] <= x < box[2] and box[1] <= y < box[3]
                data += bytes((200, 30, 30) if inside else BACKGROUND) + b"\x00"
        return (width, height, 4, bytes(data))

    def test_a_frame_that_names_another_renderer_turns_it_red_and_names_it(self):
        okay = {"exit_code": 0, "text": '[OK] render_frame: path="x.png" renderer="gpu" backend="D3D11"'
                                        ' adapter="A GPU (type=discrete)"'}
        self.assertEqual(renderer_problems("the control arm", okay, GPU, device_facts=True), [],
                         "the control arm is red to begin with")
        ruled = {"exit_code": 0, "text": '[OK] render_frame: path="x.png" renderer="cpu"'
                                         ' backend="cpu-raster" adapter="the host CPU"'}
        problems = renderer_problems("a frame drawn by the cpu", ruled, GPU, device_facts=True)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a frame that names the cpu renderer went green")
        self.assertIn(CPU, joined)
        self.assertIn(GPU, joined)

    def test_a_build_without_that_renderer_turns_it_red_and_names_the_gpu(self):
        refusal = {"exit_code": 2, "refused": True,
                   "refusal": "render_frame cannot draw with 'gpu': this build of the program has no renderer"
                              " named 'gpu' (it draws frames with cpu): which renderers a build carries is"
                              " decided when it is linked; nothing was done"}
        problems = renderer_problems("a build without the gpu", refusal, GPU, device_facts=True)
        self.assertTrue(problems, "a build with no gpu renderer went green: this is the counter-proof the"
                                  " ticket asks for")
        self.assertIn(GPU, "\n".join(problems))

    def test_a_device_that_reports_no_kind_turns_it_red(self):
        answer = {"exit_code": 0, "text": '[OK] render_frame: renderer="gpu" backend="D3D11"'
                                          ' adapter="Some Adapter"'}
        problems = renderer_problems("a device with no kind", answer, GPU, device_facts=True)
        self.assertTrue(problems, "an adapter cell that says nothing about the kind of device went green")
        self.assertIn(DEVICE_FACTS, "\n".join(problems))
        problems = renderer_problems("no backend at all", {"exit_code": 0, "text": '[OK] render_frame:'
                                                           ' renderer="gpu" backend="null" adapter="none"'},
                                     GPU, device_facts=True)
        self.assertIn("backend", "\n".join(problems))

    def test_the_old_dark_background_turns_it_red(self):
        picture = (2, 2, 4, bytes((23, 26, 31, 255) * 4))
        problems = corners_problems("the old background", picture)
        joined = "\n".join(problems)
        self.assertTrue(problems, "the dark background this ticket replaces went green")
        self.assertIn(str(BACKGROUND), joined)
        self.assertIn("(23, 26, 31)", joined)

    def test_two_arms_that_drew_in_different_places_turn_it_red(self):
        top = self.picture_of(box=(10, 5, 30, 20))
        bottom = self.picture_of(box=(10, 40, 30, 55))
        self.assertEqual(same_place_problems("the control arm", top, top), [],
                         "the control arm is red to begin with")
        problems = same_place_problems("a flipped arm", top, bottom)
        self.assertTrue(problems, "two arms drawn in opposite halves of the frame went green")
        self.assertIn("different places", "\n".join(problems))

    def test_an_arm_that_drew_nothing_turns_it_red(self):
        empty = self.picture_of(box=None)
        problems = drew_something_problems("an empty arm", empty)
        self.assertTrue(problems, "a picture that is nothing but background went green")
        self.assertIn(str(BACKGROUND), "\n".join(problems))
        problems = same_place_problems("one empty arm", empty, self.picture_of())
        self.assertTrue(problems, "one empty arm went green")

    def test_a_host_that_reports_the_wrong_cell_turns_it_red(self):
        problems = cell_problems("the window host", {"render_device": CPU}, GPU)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a window host that reports cpu went green")
        self.assertIn(CPU, joined)
        self.assertIn(GPU, joined)

    def test_a_refusal_that_names_nothing_and_leaves_a_file_turns_it_red(self):
        target = out_path("a-refusal-that-left-half-a-file.png")
        with open(target, "wb") as handle:
            handle.write(b"half")
        try:
            problems = refusal_problems("a silent refusal",
                                        {"exit_code": 0, "refused": False, "text": "ok"}, target)
        finally:
            os.remove(target)
        joined = "\n".join(problems)
        self.assertTrue(problems, "an answer that refused nothing and left a file went green")
        self.assertIn("exit code 2", joined)
        self.assertIn("half a file", joined)
        self.assertIn(GPU, joined)

    def test_two_arms_that_drew_in_different_places_turn_it_red(self):
        top = self.picture_of(box=(10, 5, 30, 20))
        bottom = self.picture_of(box=(10, 40, 30, 55))
        self.assertEqual(same_place_problems("the control arm", top, top), [],
                         "the control arm is red to begin with")
        problems = same_place_problems("a flipped arm", top, bottom)
        self.assertTrue(problems, "two arms drawn in opposite halves of the frame went green")
        self.assertIn("different places", "\n".join(problems))

    def test_a_refusal_that_names_nothing_and_leaves_a_file_turns_it_red(self):
        target = out_path("a-refusal-that-left-half-a-file.png")
        with open(target, "wb") as handle:
            handle.write(b"half")
        try:
            problems = refusal_problems("a silent refusal",
                                        {"exit_code": 0, "refused": False, "text": "ok"}, target)
        finally:
            os.remove(target)
        joined = "\n".join(problems)
        self.assertTrue(problems, "an answer that refused nothing and left a file went green")
        self.assertIn("exit code 2", joined)
        self.assertIn("half a file", joined)
        self.assertIn(GPU, joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
