#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import hashing  # noqa: E402

if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t149-material-colours")

CLEAN = "two-material-faces"
SHARED = "two-material-shared-vertex"

CLI_ENV = "MMDM_CLI_EXE"

SHARED_MARK = "material-shared-vertex"

# 顶点流每格是 position.xyz normal.xyz color.rgb
VERTEX_FLOATS = 9
VERTEX_STRIDE = VERTEX_FLOATS * 4

# 像素簇的下界 500：一块 4x4 方块在这个尺寸的视口里是上万个像素，它判的是有没有
MIN_GROUP_PIXELS = 500


def cli_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if not os.path.isfile(explicit):
            raise AssertionError("$%s was given explicitly but it is not a file: %s" % (CLI_ENV, explicit))
        return explicit
    path = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(path):
        raise unittest.SkipTest("missing %s (the assembly's own reading runs on the command line "
                                "program, which needs the product of mise run build)" % path)
    return path


def run_cli(*argv):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "windows")
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                 "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX"):
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = platform
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def dump(name):
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    proc = run_cli("viewport_dump", "--output", path, "--model", fixture(name),
                   "--motion", fixture(name, ".vmd"), "--print-vertices", "0")
    data = None
    blob = text_of(proc)
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, blob


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


class PmxMaterialRanges(object):

    __slots__ = ("materials", "indices", "vertex_count")

    def __init__(self, materials, indices, vertex_count):
        self.materials = materials
        self.indices = indices
        self.vertex_count = vertex_count

    def expected_colours(self):
        owners = [None] * self.vertex_count
        colours = [None] * self.vertex_count
        at = 0
        for slot, material in enumerate(self.materials):
            for _ in range(material["index_count"]):
                if at >= len(self.indices):
                    break
                vertex = self.indices[at]
                at += 1
                if vertex >= self.vertex_count:
                    continue
                if owners[vertex] is None:
                    owners[vertex] = slot
                    colours[vertex] = material["rgb"]
        shared = set()
        at = 0
        for slot, material in enumerate(self.materials):
            for _ in range(material["index_count"]):
                if at >= len(self.indices):
                    break
                vertex = self.indices[at]
                at += 1
                if vertex >= self.vertex_count:
                    continue
                if owners[vertex] != slot:
                    shared.add(vertex)
        return colours, shared


def read_pmx_materials(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    off = 9 + setting_count

    def read_text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        body = data[at + 4:at + 4 + length]
        at += 4 + length
        return (body.decode("utf-16-le", "replace") if encoding == 0
                else body.decode("utf-8", "replace")), at

    for _ in range(4):
        _value, off = read_text(off)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += vertex_index_size
        elif skin_type == 1:
            off += vertex_index_size * 2 + 4
        elif skin_type == 2:
            off += vertex_index_size * 4 + 16
        elif skin_type == 3:
            off += vertex_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += vertex_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    indices = [int.from_bytes(data[off + k * vertex_index_size:off + (k + 1) * vertex_index_size], "little")
               for k in range(index_count)]
    off += index_count * vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = read_text(off)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    materials = []
    for _ in range(material_count):
        name, off = read_text(off)
        _name_en, off = read_text(off)
        diffuse = struct.unpack_from("<4f", data, off)
        off += 16 + 12 + 4 + 12
        off += 1
        off += 16 + 4
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _memo, off = read_text(off)
        polygon_count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        materials.append({"name": name,
                          "rgb": [f32(diffuse[0]), f32(diffuse[1]), f32(diffuse[2])],
                          "index_count": polygon_count})
    return PmxMaterialRanges(materials, indices, vertex_count)


def vertex_bytes(vertices):
    packed = bytearray()
    for vertex in vertices:
        if len(vertex) != VERTEX_FLOATS:
            raise AssertionError("a vertex has %d cells, not %d: %r"
                                 % (len(vertex), VERTEX_FLOATS, vertex))
        packed += struct.pack("<%df" % len(vertex), *vertex)
    return bytes(packed)


def shared_marked_lines(text):
    found = []
    pattern = re.compile(r"^\[WARN\].*" + re.escape(SHARED_MARK) + r".*?(\d+)")
    for line in text.splitlines():
        match = pattern.match(line)
        if match:
            found.append((line, int(match.group(1))))
    return found


class MaterialColoursInTheVertexStreamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dumps = {name: dump(name) for name in (CLEAN, SHARED)}

    def test_01_each_vertex_carries_the_diffuse_of_the_material_that_covers_it(self):
        for name in (CLEAN, SHARED):
            proc, data, blob = self.dumps[name]
            self.assertEqual(proc.returncode, 0,
                             "the assembly's own reading has to be green:\n%s" % blob)
            self.assertIsNotNone(data, "no JSON was parsed for %s:\n%s" % (name, blob))
            asset = read_pmx_materials(fixture(name))
            expected, _shared = asset.expected_colours()
            self.assertTrue([colour for colour in expected if colour is not None],
                            "%s: this criterion expects at least one vertex a material covers" % name)
            for instance in data["instances"]:
                self.assertEqual(len(instance["vertices"]), asset.vertex_count,
                                 "%s: the reading carries %d vertices, the asset has %d"
                                 % (name, len(instance["vertices"]), asset.vertex_count))
                for vertex, colour in enumerate(expected):
                    if colour is None:
                        continue
                    got = [f32(value) for value in instance["vertices"][vertex][6:9]]
                    self.assertEqual(got, colour,
                                     "%s (instance %d): vertex %d does not carry the diffuse.rgb of the "
                                     "material whose index range covers it (the asset says %s, the reading "
                                     "says %s); the asset's materials are %s"
                                     % (name, instance["index"], vertex, colour, got,
                                        [(m["name"], m["rgb"]) for m in asset.materials]))

    def test_02_the_reading_reports_nine_cells_and_the_digest_of_those_bytes(self):
        for name in (CLEAN, SHARED):
            proc, data, blob = self.dumps[name]
            self.assertEqual(proc.returncode, 0, blob)
            self.assertIn("x9", data["vertex_format"],
                          "%s: the format text the reading reports does not say nine floats: %r"
                          % (name, data["vertex_format"]))
            self.assertEqual(data["vertex_stride_bytes"], VERTEX_STRIDE,
                             "%s: stride %r is not %d bytes"
                             % (name, data["vertex_stride_bytes"], VERTEX_STRIDE))
            for instance in data["instances"]:
                for vertex in instance["vertices"]:
                    self.assertEqual(len(vertex), VERTEX_FLOATS,
                                     "%s: a vertex has %d cells: %r" % (name, len(vertex), vertex))
                self.assertEqual(instance["vertex_bytes_sha256"],
                                 hashing.sha256_bytes(vertex_bytes(instance["vertices"])),
                                 "%s: the per-instance vertex digest is not the sha256 of the bytes it "
                                 "dumped (instance %d)" % (name, instance["index"]))
            every_vertex = [vertex for instance in data["instances"] for vertex in instance["vertices"]]
            self.assertEqual(data["vertex_bytes"], len(every_vertex) * VERTEX_STRIDE,
                             "%s: the reported vertex byte count is not %d per vertex over %d vertices"
                             % (name, VERTEX_STRIDE, len(every_vertex)))
            self.assertEqual(data["vertex_bytes_sha256"],
                             hashing.sha256_bytes(vertex_bytes(every_vertex)),
                             "%s: the batch's vertex digest is not the sha256 of the vertex bytes it "
                             "dumped" % name)

    def test_03_the_shared_vertex_warning_appears_once_and_only_when_it_exists(self):
        for name in (CLEAN, SHARED):
            proc, _data, blob = self.dumps[name]
            self.assertEqual(proc.returncode, 0, blob)
            asset = read_pmx_materials(fixture(name))
            _colours, shared = asset.expected_colours()
            lines = shared_marked_lines(blob)
            if not shared:
                self.assertEqual(lines, [],
                                 "%s has not a single vertex that two materials both reference, yet the run "
                                 "reported one:\n%s" % (name, blob))
                continue
            self.assertEqual(len(lines), 1,
                             "%s has %d vertices that two materials both reference, so exactly one counted "
                             "warning is expected (found %d):\n%s"
                             % (name, len(shared), len(lines), blob))
            self.assertEqual(lines[0][1], len(shared),
                             "%s: the count in the warning is %d, the asset says %d\n%s"
                             % (name, lines[0][1], len(shared), lines[0][0]))

    def test_04_two_materials_of_one_model_differ_in_the_pixels_of_the_window_run(self):
        shot = os.path.join(TMP, CLEAN + "-window.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("window_probe", "--op", "open-model:" + fixture(CLEAN),
                       "--op", "open-motion:" + fixture(CLEAN, ".vmd"), "--shot", shot)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "the real-window run has to be green:\n%s" % blob)
        self.assertIn("[OK] gui screenshot:", blob,
                      "the window did not write its picture at all:\n%s" % blob)
        self.assertTrue(os.path.isfile(shot), "the PNG did not land on disk:\n%s" % blob)
        width, height, channels, data = png_pixels(shot)
        groups = {"warm": [], "cool": []}
        for y in range(height):
            row = data[y * width * channels:(y + 1) * width * channels]
            for x in range(width):
                at = x * channels
                red, green, blue = row[at], row[at + 1], row[at + 2]
                if red > 1.5 * blue and red > 60 and red > 1.5 * green:
                    groups["warm"].append((red, green, blue))
                elif blue > 1.5 * red and blue > 60 and blue > 1.5 * green:
                    groups["cool"].append((red, green, blue))
        for label, pixels in groups.items():
            self.assertGreaterEqual(len(pixels), MIN_GROUP_PIXELS,
                                    "the picture %s (%dx%d) has %d %s pixels: the two material colours of "
                                    "one model did not reach the picture at all (the fixture's two blocks "
                                    "are red-dominant and blue-dominant)"
                                    % (shot, width, height, len(pixels), label))
        warm = [sum(pixel[channel] for pixel in groups["warm"]) / len(groups["warm"])
                for channel in range(3)]
        cool = [sum(pixel[channel] for pixel in groups["cool"]) / len(groups["cool"])
                for channel in range(3)]
        self.assertGreater(warm[0], 2.0 * cool[0],
                           "the warm cluster is not warm: means warm=%r cool=%r" % (warm, cool))
        self.assertGreater(cool[2], 2.0 * warm[2],
                           "the cool cluster is not cool: means warm=%r cool=%r" % (warm, cool))
        warm_sum = sum(warm)
        cool_sum = sum(cool)
        self.assertLess(abs(warm_sum - cool_sum), 0.10 * max(warm_sum, cool_sum),
                        "the two clusters differ in brightness, not only in colour (warm=%r cool=%r): the "
                        "fixture's two materials have the same normal, so their shading factor is identical"
                        % (warm, cool))


if __name__ == "__main__":
    unittest.main(verbosity=2)
