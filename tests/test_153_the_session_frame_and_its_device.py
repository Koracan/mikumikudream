#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_frame 的会话那一路与 render_device 那一格（票 03）。

判的是外部行为：控制端口那条既有客户端 + 后台宿主（mmdm --session start 起的 mmdm.exe）那一路的
退出码与答案里的结构化读数、盘上那张 PNG 的像素、以及那份工程文件的键集。不判措辞（只判"那句拒绝
点名了谁"），不读源码文本，不与存盘基线比。

* 一条请求出一张图：答案按算子的输出登记（路径 / 字节数 / sha256），盘上那张图与它逐项对得上，
  尺寸是这台宿主的画布那一对，四个角是背景色；
* 它画的是此刻：换一帧再画 ⇒ 另一张图；换一支带相机动作用的动作 ⇒ 相机那一格变了、图也变了；
  编辑器相机转过之后 ⇒ 相机那一格变了、图也跟着变（会话的视图相机就是这一台：没导航过是动作里
  那台，导航过是编辑器那台，见 timeline.cpp 的 view_camera_at）；同一条请求问两遍 ⇒ 逐字节同一张；
* 读一次不推世界：这条请求前后，会话状态那几格与那一批字节的身份逐格相同，世界停在会话站着的那一帧上；
* 改一格：后台宿主报 cpu；set_render_device 选 cpu 跑得过、读回来还是它；选 gpu 是具名拒绝（这一版
  没有那个渲染器）、那一格留在原处；未知名字同样是拒绝；
* 工程文件不带它：存下来的那份 JSON 里没有这一格，重开之后读回来的仍是宿主的缺省；
* 命令行那一版：机读出口报得出完整的并集表与两条路（九个参数各写自己的适用域）；--device gpu 是具名
  拒绝且不留文件；三个显示开关在无头那一路收得下；会话那一路按名字拒绝只属于无头那一跑的那七个参数。

像素只判同一次跑内两臂之差与背景色（ADR-0044）：没有一处与存盘基线比。

本模块只起 mmdm.exe（后台宿主与命令行那两条路），一个 mmdm_gui.exe 都不起 —— 所以它不占
tests/window_ledger.py 那一张窗口冷启预算表。
"""
import hashlib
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

from api_json_support import WAYS_KEY, operator_face  # noqa: E402
from test_28_gui_screenshot import png_ihdr, png_pixels  # noqa: E402
#   那批灰格与它那条门槛只有一处口径（tests/test_152 的 [T152-overlays] 那一族），这里借它。
from test_152_one_command_one_png import FLOOR_BAND, MIN_GRID_PIXELS, floor_grey  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t153-session-frame")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
CLI_HINT = "build first (or set MMDM_EXE): the target is mmdm.exe"

MODEL = "two-material-faces"
MOTION = "single-joint-pendulum"
#: 另一支动作：它带另一台相机动作用（同一帧、同一个模型，所以"相机那一格变了"是这两臂说得出的事）。
OTHER_MOTION = "camera-only"
FRAME = 5
OTHER_FRAME = 11
#: 那台后台宿主的画布那一对（src/cli/session_host.cpp 的 kCanvasWidth / kCanvasHeight）。
CANVAS = (1280, 800)
#: 显示声明那一份背景色（cpu_render/display_options.h；以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 这一条请求**不许动**的会话状态那几格（"会话自己"那一半的其余全部）。
#: world_frame 不在这张表里，它有自己的那一条：装配会把世界带到**会话站着的那一帧**上（每一次要世界的
#: 读都会发生这件事），所以它判的是"它停在会话站着的那一帧上，不是别的帧"。
UNCHANGED_CELLS = (
    "has_model", "has_motion", "model_path", "motion_path", "model_name", "frame",
    "start_frame", "end_frame", "undo_depth", "undo_cursor", "selected_bone", "selected_bone_name",
    "bones", "account_lines", "from_project", "project_path", "profile", "substeps", "step_seconds",
    "physics", "preview", "dirty", "render_device",
)
#: 「那一批要上传的字节」的身份那几格（点名要 appearance 才给）。它变了 = 装配出来了另一批。
IDENTITY_CELLS = ("upload_identity", "upload_batch_sha256", "upload_frame", "upload_vertices",
                  "upload_indices")
#: 答案里那一行 INFO 报出来的相机矩阵摘要（viewport_scene.cpp 那一段装配读数）。
CAMERA_TOKEN = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")


def fold(text, limit=1400):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_operator(port, name, params):
    """控制端口那条路（run_operator, context=invoke）。"""
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params)})


def run_script(port, code):
    return port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})


def state_of(answer):
    return answer.get("state") or {}


def answer_text(answer):
    return str(answer.get("text") or "")


def camera_of(answer):
    """那一条答案报出来的相机矩阵摘要（"" = 这一条答案没报它）。"""
    found = CAMERA_TOKEN.search(answer_text(answer))
    return found.group(1) if found else ""


def corners_of(path):
    width, height, channels, data = png_pixels(path)
    corners = []
    for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        at = (y * width + x) * channels
        corners.append(tuple(data[at:at + 3]))
    return corners


def unchanged_problems(label, before, after, cells=UNCHANGED_CELLS):
    """这一条请求前后那几格逐格相同 -> [问题]（每一格单独点名）。"""
    problems = []
    for cell in cells:
        left = before.get(cell, "<absent>")
        right = after.get(cell, "<absent>")
        if left != right:
            problems.append("%s: the cell %s moved (%r -> %r)" % (label, cell, left, right))
    return problems


def world_problems(label, after):
    """「不推世界」那一格：世界停在**会话站着的那一帧**上（不是别的帧）-> [问题]。"""
    frame = after.get("frame")
    world = after.get("world_frame")
    if world == frame:
        return []
    return ["%s: the world stands on frame %r and the session stands on frame %r (a read must not"
            " leave the world on another frame)" % (label, world, frame)]


def product_problems(label, answer, path):
    """答案按算子的输出登记了那个文件，而且那几格与盘上那份逐项对得上 -> [问题]。"""
    problems = []
    outputs = answer.get("outputs")
    if not isinstance(outputs, list) or len(outputs) != 1:
        return ["%s: the answer registers %r product(s) (this request writes exactly one PNG)"
                % (label, outputs if not isinstance(outputs, list) else len(outputs))]
    entry = outputs[0] or {}
    if entry.get("path") != path:
        problems.append("%s: the answer names %r and this run asked for %r"
                        % (label, entry.get("path"), path))
    if not os.path.isfile(path):
        return problems + ["%s: %s is not on disk at all" % (label, path)]
    if int(entry.get("bytes") or -1) != os.path.getsize(path):
        problems.append("%s: the answer says %r bytes and the file is %d"
                        % (label, entry.get("bytes"), os.path.getsize(path)))
    if str(entry.get("sha256") or "").lower() != sha256_of(path):
        problems.append("%s: the answer's sha256 is not the digest of the file it wrote" % label)
    return problems


def different_pictures_problems(label, left, right):
    """两臂必须是两张不同的图（同一次跑内两臂之差）-> [问题]。"""
    if left != right:
        return []
    return ["%s: the two arms drew the same pixels, so this difference is not in the picture at all"
            % label]


def same_picture_problems(label, left, right):
    """两臂必须是同一张图（字节与像素）-> [问题]。"""
    problems = []
    if left[0] != right[0]:
        problems.append("%s: the two arms decode to different pixels" % label)
    if left[1] != right[1]:
        problems.append("%s: the two arms wrote different bytes" % label)
    return problems


# ============================ 一、那一条请求：结果、像素、不动任何一格 ============================


class TheSessionWayWritesOneFrameTest(unittest.TestCase):
    """一台后台宿主上：装好模型与动作、擦到某一帧，一条请求出这一帧的一张 PNG。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow(label="t153-frame")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        loaded = run_script(cls.port, (
            "mmdm.invoke_operator('open_model', path=%r)\n"
            "mmdm.invoke_operator('open_motion', path=%r)\n"
            "mmdm.invoke_operator('set_frame', frame=%d)\n"
            % (os.path.join(FIXTURES, MODEL + ".pmx"),
               os.path.join(FIXTURES, MOTION + ".vmd"), FRAME)))
        if not loaded.get("ok"):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(json.dumps(loaded)))

        #   这一条请求**前后**各读一次（夹得越紧，"它没动谁"这话越说得清）：状态那个括号与身份
        #   那个括号各是一个，中间不许有别的事。
        cls.state_before = state_of(run_operator(cls.port, "state", {}))
        cls.first_path = out_path("the-current-frame.png")
        cls.first = run_operator(cls.port, "render_frame", {"output": cls.first_path})
        cls.state_after = state_of(run_operator(cls.port, "state", {}))
        cls.appearance_before = state_of(run_operator(cls.port, "appearance", {}))
        cls.repeated_path = out_path("the-same-request-again.png")
        cls.repeated = run_operator(cls.port, "render_frame", {"output": cls.repeated_path})
        cls.appearance_after = state_of(run_operator(cls.port, "appearance", {}))

        #   两臂之差：另一帧、另一支带相机的动作、以及**编辑器相机**转过之后的那一臂（它排在最后：
        #   导航过之后会话的视图相机就是编辑器那一台，动作里那台不再赢）。
        run_operator(cls.port, "set_frame", {"frame": OTHER_FRAME})
        cls.other_frame_path = out_path("the-other-frame.png")
        cls.other_frame = run_operator(cls.port, "render_frame", {"output": cls.other_frame_path})
        run_operator(cls.port, "set_frame", {"frame": FRAME})
        run_operator(cls.port, "open_motion", {"path": os.path.join(FIXTURES, OTHER_MOTION + ".vmd")})
        run_operator(cls.port, "set_frame", {"frame": FRAME})
        cls.other_camera_path = out_path("another-camera.png")
        cls.other_camera = run_operator(cls.port, "render_frame", {"output": cls.other_camera_path})
        run_operator(cls.port, "open_motion", {"path": os.path.join(FIXTURES, MOTION + ".vmd")})
        run_operator(cls.port, "set_frame", {"frame": FRAME})
        cls.before_the_navigation_path = out_path("before-the-navigation.png")
        cls.before_the_navigation = run_operator(cls.port, "render_frame",
                                                 {"output": cls.before_the_navigation_path})
        run_operator(cls.port, "move_camera", {"gesture": "orbit", "dx": "40", "dy": "-20"})
        cls.editor_camera_path = out_path("editor-camera-moved.png")
        cls.editor_camera = run_operator(cls.port, "render_frame", {"output": cls.editor_camera_path})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def answer(self, label, answer):
        self.assertEqual(answer.get("exit_code"), 0,
                         "%s was refused through the control port: %s"
                         % (label, fold(json.dumps(answer))))
        return answer

    def test_the_request_wrote_the_file_the_answer_registers(self):
        print("[T153] the answer: %s" % fold(answer_text(self.first), 500))
        self.answer("the session way", self.first)
        problems = product_problems("the session way", self.first, self.first_path)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_picture_is_the_hosts_canvas_with_the_background_around_it(self):
        self.answer("the session way", self.first)
        width, height, _depth, _colour_type = png_ihdr(self.first_path)
        self.assertEqual((width, height), CANVAS,
                         "the frame is %dx%d and this host's canvas pair is %dx%d"
                         % (width, height, CANVAS[0], CANVAS[1]))
        self.assertEqual(corners_of(self.first_path), [BACKGROUND] * 4,
                         "the four corners of %s are not the background %s"
                         % (self.first_path, BACKGROUND))
        width, height, channels, data = png_pixels(self.first_path)
        drawn = 0
        for at in range(0, len(data), channels):
            if tuple(data[at:at + 3]) != BACKGROUND:
                drawn += 1
        print("[T153] %dx%d, %d pixel(s) not background" % (width, height, drawn))
        self.assertGreater(drawn, 0, "%s is nothing but background" % self.first_path)

    def test_the_picture_follows_the_frame_the_session_stands_on(self):
        self.answer("the other frame", self.other_frame)
        self.answer("the same request again", self.repeated)
        problems = different_pictures_problems("the frame arm", png_pixels(self.first_path),
                                              png_pixels(self.other_frame_path))
        self.assertEqual(problems, [], "\n".join(problems))
        problems = same_picture_problems(
            "the same request twice", (png_pixels(self.first_path), sha256_of(self.first_path)),
            (png_pixels(self.repeated_path), sha256_of(self.repeated_path)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_another_motion_puts_its_camera_into_the_picture(self):
        self.answer("the other motion", self.other_camera)
        cameras = (camera_of(self.first), camera_of(self.other_camera))
        self.assertTrue(all(cameras), "one of the two answers reports no camera at all: %r"
                        % (cameras,))
        self.assertNotEqual(cameras[0], cameras[1],
                            "the two motions give the same session camera, so this arm judges nothing")
        problems = different_pictures_problems("the camera arm", png_pixels(self.first_path),
                                              png_pixels(self.other_camera_path))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_editor_camera_moves_the_picture_because_it_is_the_sessions_view_camera(self):
        self.answer("the navigation", self.editor_camera)
        self.answer("before the navigation", self.before_the_navigation)
        cameras = (camera_of(self.before_the_navigation), camera_of(self.editor_camera))
        self.assertTrue(all(cameras), "one of the two answers reports no camera at all: %r"
                        % (cameras,))
        self.assertNotEqual(cameras[0], cameras[1],
                            "the navigation did not move the session's view camera, so this arm judges"
                            " nothing")
        problems = different_pictures_problems("the navigation arm",
                                              png_pixels(self.before_the_navigation_path),
                                              png_pixels(self.editor_camera_path))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_request_moved_no_cell_of_the_session(self):
        self.assertTrue(self.state_before.get("has_model"),
                        "the session carries no model, so the arms above spin on nothing: %s"
                        % fold(json.dumps(self.state_before)))
        problems = unchanged_problems("render_frame", self.state_before, self.state_after)
        problems += world_problems("render_frame", self.state_after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_request_moved_no_byte_of_that_batch(self):
        problems = unchanged_problems("render_frame", self.appearance_before, self.appearance_after,
                                      IDENTITY_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))


# ============================ 一之二、会话那三个显示开关就是这一路画出来的样子 ============================


class TheSessionsDisplaySwitchesReachThePictureTest(unittest.TestCase):
    """同一次跑里：先出一张网格开着的图，用 render_display 关掉网格，再出一张 —— 那一批灰格掉到 0。

    这一臂判的是会话那一路读的是**会话那一格**（票 04 的只读面），不是显示声明那一份缺省：
    缺省三项全 on，所以"关掉网格之后还在画网格"就是这一路没读会话。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow(label="t153-display")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        loaded = run_script(cls.port, (
            "mmdm.invoke_operator('open_model', path=%r)\n"
            "mmdm.invoke_operator('open_motion', path=%r)\n"
            "mmdm.invoke_operator('set_frame', frame=%d)\n"
            % (os.path.join(FIXTURES, MODEL + ".pmx"),
               os.path.join(FIXTURES, MOTION + ".vmd"), FRAME)))
        if not loaded.get("ok"):
            raise AssertionError("the fixture never got loaded, so this arm spins on nothing: %s"
                                 % fold(json.dumps(loaded)))
        cls.grid_on_path = out_path("display-grid-on.png")
        cls.grid_on = run_operator(cls.port, "render_frame", {"output": cls.grid_on_path})
        cls.switched = run_operator(cls.port, "render_display", {"grid": "off"})
        cls.grid_off_path = out_path("display-grid-off.png")
        cls.grid_off = run_operator(cls.port, "render_frame", {"output": cls.grid_off_path})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def answered(self, label, answer):
        self.assertEqual(answer.get("exit_code"), 0,
                         "%s was refused through the control port: %s"
                         % (label, fold(json.dumps(answer))))
        return answer

    def test_the_first_picture_carries_the_grid_and_the_second_one_does_not(self):
        self.answered("the picture before the switch", self.grid_on)
        self.answered("render_display(grid=off)", self.switched)
        self.answered("the picture after the switch", self.grid_off)
        self.assertTrue(os.path.isfile(self.grid_on_path) and os.path.isfile(self.grid_off_path),
                        "one of the two pictures never landed on disk: %r / %r"
                        % (self.grid_on_path, self.grid_off_path))
        before = png_pixels(self.grid_on_path)
        after = png_pixels(self.grid_off_path)
        grey_before = floor_grey(before)
        grey_after = floor_grey(after)
        print("[T153-display] grey pixel(s) in the bottom %d rows: grid on=%d grid off=%d"
              % (FLOOR_BAND, grey_before, grey_after))
        self.assertGreaterEqual(grey_before, MIN_GRID_PIXELS,
                                "the picture before the switch holds %d grey pixel(s) in the bottom %d"
                                " rows: the grid is on in the session and nothing else paints grey there"
                                % (grey_before, FLOOR_BAND))
        self.assertEqual(grey_after, 0,
                         "the session switched the grid off, and the second picture still holds %d grey"
                         " pixel(s) in the bottom %d rows: the session way draws the display declaration's"
                         " default instead of reading the session's own display cell"
                         % (grey_after, FLOOR_BAND))
        problems = different_pictures_problems("the display switch arm", before, after)
        self.assertEqual(problems, [], "\n".join(problems))


# ============================ 二、render_device 那一格与它的那两条拒绝 ============================


class TheRenderDeviceCellTest(unittest.TestCase):
    """那一格在会话状态里、报的是宿主的缺省，而兑现不了的值当场具名拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t153-device")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)\n"
                             % os.path.join(FIXTURES, MODEL + ".pmx"))
        cls.before = state_of(run_operator(cls.port, "state", {}))
        cls.on_the_cpu = run_operator(cls.port, "set_render_device", {"device": "cpu"})
        cls.after_cpu = state_of(run_operator(cls.port, "state", {}))
        cls.the_gpu = run_operator(cls.port, "set_render_device", {"device": "gpu"})
        cls.after_gpu = state_of(run_operator(cls.port, "state", {}))
        cls.a_name_nobody_knows = run_operator(cls.port, "set_render_device", {"device": "metal"})
        cls.after_unknown = state_of(run_operator(cls.port, "state", {}))

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_the_command_line_host_reports_cpu(self):
        print("[T153] the device cell: %r" % (self.before.get("render_device"),))
        self.assertEqual(self.before.get("render_device"), "cpu",
                         "this host is the command line one, whose default is cpu: %s"
                         % fold(json.dumps(self.before)))

    def test_choosing_what_this_build_carries_runs_and_reads_back_that_value(self):
        self.assertEqual(self.on_the_cpu.get("exit_code"), 0,
                         "choosing cpu was refused: %s" % fold(json.dumps(self.on_the_cpu)))
        self.assertEqual(self.after_cpu.get("render_device"), "cpu",
                         "the cell does not read back what this request chose: %s"
                         % fold(json.dumps(self.after_cpu)))

    def test_choosing_gpu_is_refused_and_the_cell_stays_where_it_was(self):
        answer = self.the_gpu
        self.assertEqual(answer.get("exit_code"), 2,
                         "gpu is not in this build's renderer table, so choosing it is a refusal"
                         " (exit code 2): %s" % fold(json.dumps(answer)))
        self.assertIn("gpu", answer_text(answer), "the refusal names no renderer at all")
        self.assertIn("renderer", answer_text(answer),
                      "the refusal does not say that what is missing is the renderer: %s"
                      % fold(answer_text(answer)))
        self.assertEqual(self.after_gpu.get("render_device"), "cpu",
                         "a refused choice moved the cell: %s" % fold(json.dumps(self.after_gpu)))

    def test_a_name_nobody_knows_is_refused_too(self):
        answer = self.a_name_nobody_knows
        self.assertEqual(answer.get("exit_code"), 2,
                         "a renderer name outside the closed set is a refusal (exit code 2): %s"
                         % fold(json.dumps(answer)))
        self.assertIn("metal", answer_text(answer),
                      "the refusal does not name the value it was given: %s"
                      % fold(answer_text(answer)))
        self.assertEqual(self.after_unknown.get("render_device"), "cpu",
                         "a refused name moved the cell: %s" % fold(json.dumps(self.after_unknown)))


# ============================ 三、工程文件往返不带这一格 ============================


class TheProjectFileDoesNotCarryTheCellTest(unittest.TestCase):
    """存了再开：那份 JSON 里没有这一格，读回来的仍是宿主的缺省。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t153-project")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        cls.project = out_path("the-session.project.json")
        if os.path.isfile(cls.project):
            os.remove(cls.project)
        cls.saved = run_script(cls.port, (
            "mmdm.invoke_operator('open_model', path=%r)\n"
            "mmdm.invoke_operator('save_project', path=%r)\n"
            % (os.path.join(FIXTURES, MODEL + ".pmx"), cls.project)))
        cls.reopened = run_script(cls.port, "mmdm.invoke_operator('open_project', path=%r)\n"
                                            % cls.project)
        cls.after = state_of(run_operator(cls.port, "state", {}))

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_the_saved_project_carries_no_render_device_cell(self):
        self.assertTrue(self.saved.get("ok"), "the project was never saved: %s"
                        % fold(json.dumps(self.saved)))
        self.assertTrue(os.path.isfile(self.project), "%s was not written" % self.project)
        with open(self.project, encoding="utf-8") as handle:
            document = json.load(handle)
        self.assertNotIn("render_device", json.dumps(document),
                         "the project file carries the renderer cell, and that is a fact of this host"
                         " (which renderers it can honour), not of the project: %s"
                         % fold(json.dumps(document), 400))

    def test_reopening_it_leaves_the_hosts_default_in_the_cell(self):
        self.assertTrue(self.reopened.get("ok"), "the project was never reopened: %s"
                        % fold(json.dumps(self.reopened)))
        self.assertEqual(self.after.get("render_device"), "cpu",
                         "after a round trip the cell is not this host's default any more: %s"
                         % fold(json.dumps(self.after)))


# ============================ 四、命令行那一版：并集表与那些拒绝 ============================


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s is not there: %s" % (CLI, CLI_HINT))
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


#: 那九个参数各自的适用域（票面那一张并集表：前七个只属于无头那一跑，output 与 device 两条路都用）。
PARAM_WAYS = {
    "model": ["execute"], "motion": ["execute"], "start": ["execute"], "frame": ["execute"],
    "gizmo": ["execute"], "grid": ["execute"], "axes": ["execute"],
    "output": ["execute", "invoke"], "device": ["execute", "invoke"],
}


def union_table_problems(face, expected=PARAM_WAYS):
    """机读出口那条 render_frame：两条路 + 那张并集表逐参数对得上 -> [问题]。"""
    entry = (face or {}).get("render_frame")
    if entry is None:
        return ["the machine-readable exit reports no render_frame at all (%d operator(s))"
                % len(face or {})]
    problems = []
    if list(entry.get(WAYS_KEY) or []) != ["execute", "invoke"]:
        problems.append("render_frame reports the ways %r (a session frame and a headless file are two"
                        " ways of one name)" % (entry.get(WAYS_KEY),))
    got = dict((str(param.get("name")), list(param.get(WAYS_KEY) or []))
               for param in entry.get("params") or [])
    if sorted(got) != sorted(expected):
        problems.append("render_frame's parameter table is %r and this criterion knows %r"
                        % (sorted(got), sorted(expected)))
    for name in sorted(expected):
        if name in got and got[name] != expected[name]:
            problems.append("the parameter --%s reports the ways %r and it is honoured on %r"
                            % (name, got[name], expected[name]))
    return problems


class TheMachineReadableExitReportsTheUnionTableTest(unittest.TestCase):
    def test_the_headless_program_reports_one_name_with_nine_parameters_and_two_ways(self):
        face = operator_face()
        problems = union_table_problems(face)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反面：少了开关、或者把 device 写成只属于无头那一跑，判定必须红并点名。
        trimmed = dict(face)
        entry = dict(trimmed["render_frame"])
        entry["params"] = [param for param in entry["params"] if param.get("name") != "grid"]
        trimmed["render_frame"] = entry
        self.assertTrue(union_table_problems(trimmed), "a parameter table without grid went green")
        wrong = dict(face)
        entry = dict(wrong["render_frame"])
        entry["params"] = [dict(param, **{WAYS_KEY: ["execute"]}) if param.get("name") == "device"
                           else param for param in entry["params"]]
        wrong["render_frame"] = entry
        problems = union_table_problems(wrong)
        self.assertTrue(problems, "a device parameter that belongs to the headless way only went green")
        self.assertIn("device", "\n".join(problems))


class TheSessionWayRefusesTheHeadlessParametersTest(unittest.TestCase):
    """只属于无头那一跑的那七个参数在会话那一路按名字拒绝（框架那一档），且一个文件都不留。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t153-params")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)\n"
                             % os.path.join(FIXTURES, MODEL + ".pmx"))
        cls.arms = {}
        for name, value in (("model", os.path.join(FIXTURES, MODEL + ".pmx")), ("motion", "x.vmd"),
                            ("start", "0"), ("frame", str(FRAME)), ("gizmo", "off"), ("grid", "off"),
                            ("axes", "off")):
            target = out_path("must-not-be-written-%s.png" % name)
            if os.path.isfile(target):
                os.remove(target)
            cls.arms[name] = (run_operator(cls.port, "render_frame",
                                           {"output": target, name: value}), target)

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_each_of_them_is_refused_by_name_and_writes_nothing(self):
        for name in sorted(self.arms):
            answer, target = self.arms[name]
            with self.subTest(parameter=name):
                self.assertEqual(answer.get("exit_code"), 2,
                                 "--%s belongs to the headless way, so the session way refuses it by"
                                 " name (exit code 2): %s" % (name, fold(json.dumps(answer))))
                self.assertIn("--" + name, answer_text(answer) + str(answer.get("refusal") or ""),
                              "the refusal does not name --%s: %s"
                              % (name, fold(answer_text(answer))))
                self.assertFalse(os.path.isfile(target),
                                 "a refused request wrote %s: not even half a file is allowed" % target)


class TheHeadlessWayOnTheCommandLineTest(unittest.TestCase):
    """命令行那一版：cpu 在、gpu 不在；三个显示开关在无头那一路上收得下。"""

    def test_gpu_is_a_named_refusal_and_leaves_no_file(self):
        target = out_path("must-not-be-written-gpu.png")
        if os.path.isfile(target):
            os.remove(target)
        proc = run_cli("render_frame", "--model", os.path.join(FIXTURES, MODEL + ".pmx"),
                       "--motion", os.path.join(FIXTURES, MOTION + ".vmd"), "--frame", str(FRAME),
                       "--device", "gpu", "--output", target)
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2,
                         "this build carries cpu and no gpu, so choosing gpu is a refusal:\n%s" % text)
        self.assertIn("gpu", text, "the refusal does not name the renderer it was given:\n%s" % text)
        self.assertIn("renderer", text, "the refusal does not say what is missing:\n%s" % text)
        self.assertFalse(os.path.isfile(target), "a refused run left %s behind" % target)

    def test_a_renderer_name_outside_the_closed_set_is_refused_too(self):
        target = out_path("must-not-be-written-unknown.png")
        if os.path.isfile(target):
            os.remove(target)
        proc = run_cli("render_frame", "--model", os.path.join(FIXTURES, MODEL + ".pmx"),
                       "--frame", str(FRAME), "--device", "metal", "--output", target)
        self.assertEqual(proc.returncode, 2,
                         "a renderer name outside the closed set is a refusal:\n%s"
                         % ((proc.stdout or "") + (proc.stderr or "")))
        self.assertFalse(os.path.isfile(target), "a refused run left %s behind" % target)

    def test_the_headless_way_takes_the_three_display_switches(self):
        target = out_path("the-headless-way-with-switches.png")
        if os.path.isfile(target):
            os.remove(target)
        proc = run_cli("render_frame", "--model", os.path.join(FIXTURES, MODEL + ".pmx"),
                       "--motion", os.path.join(FIXTURES, MOTION + ".vmd"), "--frame", str(FRAME),
                       "--gizmo", "off", "--grid", "off", "--axes", "off", "--output", target)
        self.assertEqual(proc.returncode, 0,
                         "the headless way has to honour the three display switches (ticket 04 judges"
                         " the two-arm difference they make):\n%s"
                         % ((proc.stdout or "") + (proc.stderr or "")))
        self.assertTrue(os.path.isfile(target), "%s was not written" % target)


# ============================ 五、反证：那些判定函数真的判得动 ============================


class TheCriterionCanGoRedTest(unittest.TestCase):
    """把"那一格动了 / 那批字节变了 / 账没登记好"喂给同一个判定函数，必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t153-counter-proof")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)\n"
                             % os.path.join(FIXTURES, MODEL + ".pmx"))
        run_script(cls.port, "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME)
        cls.state = state_of(run_operator(cls.port, "state", {}))
        cls.appearance = state_of(run_operator(cls.port, "appearance", {}))
        cls.target = out_path("the-counter-proof-frame.png")
        cls.answer = run_operator(cls.port, "render_frame", {"output": cls.target})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_the_control_arm_is_silent(self):
        self.assertEqual(unchanged_problems("the control arm", self.state, self.state), [])
        self.assertEqual(product_problems("the control arm", self.answer, self.target), [])
        self.assertTrue(self.state, "this counter-proof would spin on an empty reading")

    def test_a_frame_that_moved_turns_it_red_and_names_the_cell(self):
        #   票面那一条反证：让装配顺手把世界推到别的帧 —— 那几格必须变，这条判定必须红。
        moved = dict(self.state)
        moved["frame"] = int(self.state.get("frame") or 0) + 1
        problems = unchanged_problems("a world pushed to another frame", self.state, moved)
        self.assertTrue(problems, "a session state whose frame moved went green")
        self.assertIn("frame", "\n".join(problems))
        pushed = dict(self.state)
        pushed["world_frame"] = moved["frame"]
        problems = world_problems("a world pushed to another frame", pushed)
        self.assertTrue(problems, "a world left on a frame the session does not stand on went green")
        self.assertIn("world", "\n".join(problems))

    def test_a_batch_that_changed_turns_it_red_and_names_the_cell(self):
        changed = dict(self.appearance)
        changed["upload_identity"] = str(self.appearance.get("upload_identity") or "") + " (another batch)"
        problems = unchanged_problems("another batch", self.appearance, changed, IDENTITY_CELLS)
        self.assertTrue(problems, "a batch identity that changed went green")
        self.assertIn("upload_identity", "\n".join(problems))

    def test_a_product_that_is_not_the_file_turns_it_red_and_names_it(self):
        doctored = dict(self.answer)
        doctored["outputs"] = [dict(self.answer["outputs"][0], sha256="0" * 64)]
        problems = product_problems("a wrong digest", doctored, self.target)
        self.assertTrue(problems, "an answer whose sha256 is not the file's went green")
        self.assertIn("sha256", "\n".join(problems))
        missing = dict(self.answer)
        missing["outputs"] = []
        problems = product_problems("no product at all", missing, self.target)
        self.assertTrue(problems, "an answer that registers no product went green")
        self.assertIn("product", "\n".join(problems))

    def test_two_identical_pictures_are_not_a_difference(self):
        same = png_pixels(self.target)
        problems = different_pictures_problems("the same picture twice", same, same)
        self.assertTrue(problems, "two identical arms went green as a difference")
        self.assertIn("the same pixels", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
