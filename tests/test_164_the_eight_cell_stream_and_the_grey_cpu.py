#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""八格顶点流与灰模：格式自报、逐顶点 uv、成图没有色相、共享顶点那条警告退场。

判的是外部行为：视口 dump 写下的那几格与它的顶点数组、render_frame 写出的 PNG 的像素、以及
viewport_dump 的输出行。期望值从资产的 PMX 字节读出来，不抄产品的中间量，不读源码文本，不与
存盘基线比。

一、格式：格式文本自报 x8 并说清 position / normal / uv 三组，步长 32 字节，每个顶点正好八个
    浮点，vertex_bytes 等于顶点总数乘 32。
二、uv：每个顶点的第 6、7 格等于判据自己从 PMX 字节读出的该顶点 uv（two-material-faces 与
    two-material-shared-vertex 逐顶点）；求值器不参与：single-joint-pendulum 的同一顶点在另一帧
    上 uv 与静置位置都不变，而骨矩阵流换了（票 10 改的口径，理由见 evaluator_free_problems）。
三、灰模：同一份样机以 --grid off --axes off 画一帧，画面里每一个像素的 R、G、B 三格相等（背景
    也是灰的），而且不是背景的像素够多（模型真的画进去了）。
四、退场：two-material-shared-vertex 的装配读数里一条 material-shared-vertex 都没有，而同一次
    读数带着别的 [INFO] 行（这条判据不是读了个空文件）。

射程：它判的是"顶点流是哪几格、uv 从资产来、cpu 那一份画出来的东西没有色相、那条警告不再出现"。
它不判 gpu 的像素（那要一台有图形设备的窗口）、不判 uv 变形（这一版不应用 uv 变形）、不判光照
公式，也不判贴图（灰模不采样任何贴图）。

成对交付：每个判定函数旁边都有一条把坏读数喂进同一个函数的反证（九格的格式、差一格的 uv、一帧
带色相的像素、一行还在的警告、一份没有 [INFO] 的读数），外加一次产品侧真注入：把 uv 两格写死
0.5 之后第二条判据当场红并点名实例与顶点。
票 10 削过：删了5 条只做反证（整个 TheCriteriaCanGoRedTest 一族）；留下的五条判的是八格流与灰色 CPU 臂。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
"""
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_28_gui_screenshot import png_pixels  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t164-eight-cell-stream")
CLI_ENV = "MMDM_CLI_EXE"

FACES = "two-material-faces"
SHARED = "two-material-shared-vertex"
PENDULUM = "single-joint-pendulum"
SHARED_MARK = "material-shared-vertex"

#: 顶点流每格是 position.xyz normal.xyz uv.xy
VERTEX_FLOATS = 8
VERTEX_STRIDE = VERTEX_FLOATS * 4
#: 第 6、7 格是 uv（从 0 数起的两格）。
UV_CELLS = (6, 7)
#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一块材质在这个尺寸的画面里是上万个像素：这道门槛判的是"模型真的画进去了"。
MIN_MODEL_PIXELS = 500
#: 那两帧的位置真的动了：动作把支点从第 0 帧转到第 40 帧，第 20 帧落在中间。
MOVED_FRAMES = (0, 20)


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


def output_text(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def dump(name, frame=0):
    path = os.path.join(TMP, "%s-%d.json" % (name, frame))
    if os.path.exists(path):
        os.remove(path)
    proc = run_cli("viewport_dump", "--output", path, "--model", fixture(name),
                   "--motion", fixture(name, ".vmd"), "--frame", str(frame), "--print-vertices", "0")
    data = None
    blob = output_text(proc)
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, blob


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def read_pmx_uvs(path):
    """The uv of every vertex, read straight out of the asset's bytes."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    additional_uv = data[10]
    bone_index_size = data[14]
    off = 9 + setting_count
    for _ in range(4):
        length = int.from_bytes(data[off:off + 4], "little")
        off += 4 + length
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    uvs = []
    for _ in range(vertex_count):
        uvs.append(struct.unpack_from("<2f", data, off + 12 + 12))
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type == 2:
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4
    return uvs


def stream_shape_problems(label, data):
    """格式文本、步长、每顶点格数与顶点字节账 -> [问题]。"""
    problems = []
    text = data.get("vertex_format") or ""
    for part in ("x8", "position", "normal", "uv"):
        if part not in text:
            problems.append("%s: the format text is %r and it has to say %r (three groups: position.xyz"
                            " normal.xyz uv.xy)" % (label, text, part))
    if data.get("vertex_stride_bytes") != VERTEX_STRIDE:
        problems.append("%s: vertex_stride_bytes is %r, eight floats are %d bytes"
                        % (label, data.get("vertex_stride_bytes"), VERTEX_STRIDE))
    total = 0
    for instance in data.get("instances") or []:
        vertices = instance.get("vertices") or []
        for at, vertex in enumerate(vertices):
            if len(vertex) != VERTEX_FLOATS:
                problems.append("%s: instance %d vertex %d has %d cell(s) and the stream is %d floats"
                                % (label, instance.get("index"), at, len(vertex), VERTEX_FLOATS))
        total += len(vertices)
    if data.get("vertex_bytes") != total * VERTEX_STRIDE:
        problems.append("%s: vertex_bytes is %r, %d vertex/vertices of %d bytes are %d"
                        % (label, data.get("vertex_bytes"), total, VERTEX_STRIDE, total * VERTEX_STRIDE))
    return problems


def uv_problems(label, instances, asset_uvs):
    """每个顶点的第 6、7 格等于资产字节里那个顶点的 uv -> [问题]。"""
    problems = []
    for instance in instances or []:
        vertices = instance.get("vertices") or []
        if len(vertices) != len(asset_uvs):
            problems.append("%s: instance %d carries %d vertex/vertices, the asset has %d"
                            % (label, instance.get("index"), len(vertices), len(asset_uvs)))
            continue
        for at, vertex in enumerate(vertices):
            if len(vertex) < VERTEX_FLOATS:
                problems.append("%s: instance %d vertex %d has %d cell(s), the stream is %d floats"
                                % (label, instance.get("index"), at, len(vertex), VERTEX_FLOATS))
                continue
            got = [f32(vertex[cell]) for cell in UV_CELLS]
            expected = list(asset_uvs[at])
            if got != expected:
                problems.append("%s: instance %d vertex %d carries the uv %r; the asset's own bytes say %r"
                                % (label, instance.get("index"), at, got, expected))
    return problems


def evaluator_free_problems(label, before, after):
    """同一个顶点在两帧上 uv 与位置都一样，而骨矩阵流真的换了 -> [问题]。

    改形的理由（本票）：原来这里判"同一个顶点两帧位置动了、uv 没动" —— 位置由求值器蒙出来，所以它
    动了就证明 uv 不是求值器给的。装配不再交出蒙好的顶点流之后，静置网格的位置本来就不该随帧变，
    于是同一条事实换到两处：静置网格那八格（位置与 uv）两帧逐格相同，而骨矩阵流至少有一行不同。
    这不是弱化：原来判的是"uv 不跟着求值器走"，现在判的是同一句话加上"位置也不跟着它走"，
    并且另有一条（静置那一半逐字节相同、每拍真的换了）说明这一臂没变成两帧都一样。
    """
    problems = []
    first = before.get("instances") or []
    later = after.get("instances") or []
    if len(first) != len(later):
        return ["%s: the two frames report %d and %d instance(s), so the same vertex cannot be followed"
                % (label, len(first), len(later))]
    for one, two in zip(first, later):
        vertices_a = one.get("vertices") or []
        vertices_b = two.get("vertices") or []
        if len(vertices_a) != len(vertices_b):
            problems.append("%s: instance %d reports %d vertices on one frame and %d on the other"
                            % (label, one.get("index"), len(vertices_a), len(vertices_b)))
            continue
        for at, (a, b) in enumerate(zip(vertices_a, vertices_b)):
            uv_a = [f32(a[cell]) for cell in UV_CELLS]
            uv_b = [f32(b[cell]) for cell in UV_CELLS]
            if uv_a != uv_b:
                problems.append("%s: instance %d vertex %d carries the uv %r on one frame and %r on the"
                                " other: the uv followed the evaluator to another frame"
                                % (label, one.get("index"), at, uv_a, uv_b))
            if list(a[:3]) != list(b[:3]):
                problems.append("%s: instance %d vertex %d rests at %r on one frame and %r on the other: the"
                                " still mesh is the asset's own geometry, so it does not follow the frame"
                                % (label, one.get("index"), at, list(a[:3]), list(b[:3])))
    moved = 0
    for one, two in zip(first, later):
        for left, right in zip(one.get("bone_matrices") or [], two.get("bone_matrices") or []):
            if [f32(value) for value in left] != [f32(value) for value in right]:
                moved += 1
    if moved == 0:
        problems.append("%s: not one bone matrix row differs between those two frames, so 'the stream did not"
                        " follow the frame' says nothing about a pose that changed" % label)
    return problems


def grey_problems(label, picture, floor=MIN_MODEL_PIXELS, background=BACKGROUND):
    """每一个像素 R == G == B，且不是背景的像素够多 -> [问题]。"""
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


def absence_problems(label, blob, mark=SHARED_MARK, required="[INFO]"):
    """那条警告一条都没有，而这份读数不是空的 -> [问题]。"""
    problems = []
    lines = [line for line in blob.splitlines() if line.startswith("[WARN]") and mark in line]
    if lines:
        problems.append("%s: the reading still carries the line %r: that warning described the per-vertex"
                        " material colour, and the stream carries no colour any more" % (label, lines[0]))
    if required not in blob:
        problems.append("%s: the same reading carries no %r line at all, so 'not one such warning' would"
                        " be read off an empty output" % (label, required))
    return problems


class TheVertexStreamTest(unittest.TestCase):
    """一、二：格式与字节账，以及逐顶点的 uv（含那个不跟着求值器走的读数）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dumps = {name: dump(name) for name in (FACES, SHARED)}
        cls.uvs = {name: read_pmx_uvs(fixture(name)) for name in (FACES, SHARED)}
        cls.frames = {frame: dump(PENDULUM, frame) for frame in MOVED_FRAMES}
        cls.pendulum_uvs = read_pmx_uvs(fixture(PENDULUM))

    def reading(self, name):
        proc, data, blob = self.dumps[name]
        self.assertEqual(proc.returncode, 0, "the assembly's own reading has to be green:\n%s" % blob)
        self.assertIsNotNone(data, "no JSON was parsed for %s:\n%s" % (name, blob))
        return data

    def frame(self, frame):
        proc, data, blob = self.frames[frame]
        self.assertEqual(proc.returncode, 0, "the reading of frame %d has to be green:\n%s" % (frame, blob))
        self.assertIsNotNone(data, "no JSON was parsed for frame %d:\n%s" % (frame, blob))
        return data

    def test_01_the_stream_reports_eight_cells_and_the_bytes_add_up(self):
        for name in (FACES, SHARED):
            data = self.reading(name)
            print("[T164-stream] %s: vertex_format=%r stride=%r vertex_bytes=%r"
                  % (name, data.get("vertex_format"), data.get("vertex_stride_bytes"),
                     data.get("vertex_bytes")))
            problems = stream_shape_problems(name, data)
            self.assertEqual(problems, [], "\n".join(problems))

    def test_02_every_vertex_carries_the_uv_of_the_asset_bytes(self):
        for name in (FACES, SHARED):
            data = self.reading(name)
            problems = uv_problems(name, data["instances"], self.uvs[name])
            print("[T164-uv] %s: %d vertex/vertices x %d instance(s): %s"
                  % (name, len(self.uvs[name]), len(data["instances"]),
                     "no problem" if not problems else "%d problem(s)" % len(problems)))
            self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_uv_does_not_follow_the_evaluator_to_another_frame(self):
        before = self.frame(MOVED_FRAMES[0])
        after = self.frame(MOVED_FRAMES[1])
        problems = uv_problems("%s frame %d" % (PENDULUM, MOVED_FRAMES[0]), before["instances"],
                               self.pendulum_uvs)
        problems += evaluator_free_problems("%s frames %d and %d" % ((PENDULUM,) + MOVED_FRAMES),
                                            before, after)
        print("[T164-uv-frames] %s frames %d and %d, %d vertex/vertices: %s"
              % ((PENDULUM,) + MOVED_FRAMES + (len(self.pendulum_uvs),
                                               "no problem" if not problems else "%d problem(s)" % len(problems))))
        self.assertEqual(problems, [], "\n".join(problems))


class TheGreyCpuTest(unittest.TestCase):
    """三：cpu 成图没有色相，而模型真的画进去了。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.target = os.path.join(TMP, "grey.png")
        if os.path.exists(cls.target):
            os.remove(cls.target)
        cls.proc = run_cli("render_frame", "--model", fixture(FACES), "--motion", fixture(FACES, ".vmd"),
                           "--frame", "0", "--grid", "off", "--axes", "off", "--output", cls.target)

    def test_04_the_cpu_frame_has_no_hue_at_all(self):
        blob = output_text(self.proc)
        self.assertEqual(self.proc.returncode, 0, "the frame has to be drawn at all:\n%s" % blob)
        self.assertTrue(os.path.isfile(self.target), "the PNG did not land on disk:\n%s" % blob)
        picture = png_pixels(self.target)
        width, height, channels, data = picture
        drawn = sum(1 for at in range(0, width * height * channels, channels)
                    if tuple(data[at:at + 3]) != BACKGROUND)
        hues = sum(1 for at in range(0, width * height * channels, channels)
                   if not (data[at] == data[at + 1] == data[at + 2]))
        print("[T164-grey] %dx%d: %d pixel(s) not background, %d pixel(s) with a hue, background=%r"
              % (width, height, drawn, hues, BACKGROUND))
        problems = grey_problems("the cpu frame of %s with the overlays off" % FACES, picture)
        self.assertEqual(problems, [], "\n".join(problems))


class TheSharedVertexWarningIsGoneTest(unittest.TestCase):
    """四：那条警告退场，而读数本身不是空的。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.data, cls.blob = dump(SHARED)

    def test_05_the_shared_vertex_warning_left_with_the_vertex_colours(self):
        self.assertEqual(self.proc.returncode, 0, "the assembly's own reading has to be green:\n%s"
                         % self.blob)
        info = [line for line in self.blob.splitlines() if line.startswith("[INFO]")]
        warned = [line for line in self.blob.splitlines()
                  if line.startswith("[WARN]") and SHARED_MARK in line]
        print("[T164-warning] %d [INFO] line(s), %d [WARN] line(s) naming %r"
              % (len(info), len(warned), SHARED_MARK))
        problems = absence_problems(SHARED, self.blob)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
