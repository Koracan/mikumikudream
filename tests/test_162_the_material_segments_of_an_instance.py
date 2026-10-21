#!/usr/bin/env python3
import copy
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

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "material-facts"
TMP = tmp_root.tmp_dir("t162-material-segments")

CLI_ENV = "MMDM_CLI_EXE"

DUMP_SCHEMA = "mmdm_gui.viewport.dump/2"
VERTEX_FLOATS = 8
VERTEX_STRIDE = VERTEX_FLOATS * 4


def cli_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if not os.path.isfile(explicit):
            raise AssertionError("$%s was given explicitly but it is not a file: %s" % (CLI_ENV, explicit))
        return explicit
    path = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(path):
        raise unittest.SkipTest("missing %s (the material segments are reported by the command line "
                                "program's viewport_dump, which needs the product of mise run build)" % path)
    return path


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def output_text(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def dump_material_facts():
    path = os.path.join(TMP, "material-facts.json")
    if os.path.exists(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "viewport_dump", "--output", path,
                           "--model", fixture(FIXTURE), "--motion", fixture(FIXTURE, ".vmd"),
                           "--print-vertices", "0"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    data = None
    blob = output_text(proc)
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, blob


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def read_text(data, at, encoding):
    length = int.from_bytes(data[at:at + 4], "little")
    body = data[at + 4:at + 4 + length]
    at += 4 + length
    if encoding == 0:
        return body.decode("utf-16-le", "replace"), at
    return body.decode("utf-8", "replace"), at


def read_nullable_index(data, at, size):
    raw = int.from_bytes(data[at:at + size], "little")
    if size == 1 and raw == 0xff:
        return -1, at + size
    if size == 2 and raw == 0xffff:
        return -1, at + size
    if size == 4:
        return int.from_bytes(data[at:at + 4], "little", signed=True), at + size
    return raw, at + size


def read_pmx_material_facts(path):
    """The materials and the texture table, read straight out of the asset's bytes."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count

    for _ in range(4):
        _value, off = read_text(data, off, encoding)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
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
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    textures = []
    for _ in range(texture_count):
        value, off = read_text(data, off, encoding)
        textures.append(value)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    materials = []
    for _ in range(material_count):
        name, off = read_text(data, off, encoding)
        _name_en, off = read_text(data, off, encoding)
        diffuse = struct.unpack_from("<4f", data, off)
        off += 16
        specular = struct.unpack_from("<3f", data, off)
        off += 12
        specular_power = struct.unpack_from("<f", data, off)[0]
        off += 4
        ambient = struct.unpack_from("<3f", data, off)
        off += 12
        draw_flag = data[off]
        off += 1
        edge_colour = struct.unpack_from("<4f", data, off)
        off += 16
        edge_size = struct.unpack_from("<f", data, off)[0]
        off += 4
        diffuse_texture, off = read_nullable_index(data, off, texture_index_size)
        sphere_texture, off = read_nullable_index(data, off, texture_index_size)
        sphere_mode = data[off]
        off += 1
        common_toon = data[off]
        off += 1
        if common_toon:
            toon_texture = data[off]
            off += 1
        else:
            toon_texture, off = read_nullable_index(data, off, texture_index_size)
        _memo, off = read_text(data, off, encoding)
        material_index_count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        materials.append({
            "name": name,
            "index_count": material_index_count,
            "diffuse": [f32(value) for value in diffuse],
            "ambient": [f32(value) for value in ambient],
            "specular": [f32(value) for value in specular],
            "specular_power": f32(specular_power),
            "diffuse_texture": diffuse_texture,
            "sphere_texture": sphere_texture,
            "sphere_mode": sphere_mode,
            "toon_texture": toon_texture,
            "toon_is_shared": bool(common_toon),
            "culling_disabled": bool(draw_flag & 0x01),
            "edge_enabled": bool(draw_flag & 0x10),
            "edge_colour": [f32(value) for value in edge_colour[:3]],
            "edge_size": f32(edge_size),
        })
    return {"textures": textures, "materials": materials, "index_count": index_count}


def material_label(instance, slot, expected):
    return "instance %d material %d %r" % (instance.get("index"), slot, expected["name"])


def segment_range_problems(instance, asset):
    """Every index is covered exactly once, by one segment per material of the asset."""
    label = "instance %d" % instance.get("index")
    segments = instance.get("materials")
    if not isinstance(segments, list):
        return ["%s: the reading carries no materials array (%r), so the asset's %d materials are nowhere"
                % (label, segments, len(asset["materials"]))]
    expected_materials = asset["materials"]
    problems = []
    if len(segments) != len(expected_materials):
        problems.append("%s: the reading carries %d material segments, the asset has %d materials (%s)"
                        % (label, len(segments), len(expected_materials),
                           ", ".join(material["name"] for material in expected_materials)))
    at = 0
    for slot in range(min(len(segments), len(expected_materials))):
        segment = segments[slot]
        expected = expected_materials[slot]
        where = material_label(instance, slot, expected)
        offset = segment.get("index_offset")
        count = segment.get("index_count")
        if offset != at:
            problems.append("%s: index_offset is %r, but the previous segment ends at %d (the ranges start "
                            "at 0 and abut)" % (where, offset, at))
        if count != expected["index_count"]:
            problems.append("%s: index_count is %r, the asset says %d"
                            % (where, count, expected["index_count"]))
        if isinstance(offset, int) and isinstance(count, int):
            at = offset + count
    covered = instance.get("index_count")
    if at != covered:
        last = expected_materials[-1]["name"] if expected_materials else "(none)"
        problems.append("%s: the segments end at index %d, the instance reports %r indices (the last segment "
                        "is %r)" % (label, at, covered, last))
    if at != asset["index_count"]:
        problems.append("%s: the segments cover %d indices, the asset's index buffer has %d"
                        % (label, at, asset["index_count"]))
    return problems


def vector_problems(where, field, reading, expected):
    if not isinstance(reading, list) or len(reading) != len(expected):
        return ["%s: %s is %r, expected %r" % (where, field, reading, expected)]
    got = [f32(value) for value in reading]
    if got != expected:
        return ["%s: %s is %r, the asset says %r" % (where, field, got, expected)]
    return []


def scalar_problems(where, field, reading, expected):
    if reading != expected:
        return ["%s: %s is %r, the asset says %r" % (where, field, reading, expected)]
    return []


def instance_texture_problems(instance, asset, model_path):
    label = "instance %d" % instance.get("index")
    problems = []
    if instance.get("model") != model_path:
        problems.append("%s: model is %r, the instance was assembled from %r"
                        % (label, instance.get("model"), model_path))
    if instance.get("textures") != asset["textures"]:
        problems.append("%s: textures are %r, the asset's texture table is %r"
                        % (label, instance.get("textures"), asset["textures"]))
    return problems


def segment_fact_problems(instance, asset):
    """Every segment carries the colours, the slots and the switches the asset writes on that material."""
    segments = instance.get("materials")
    if not isinstance(segments, list):
        return []
    problems = []
    for slot in range(min(len(segments), len(asset["materials"]))):
        segment = segments[slot]
        expected = asset["materials"][slot]
        where = material_label(instance, slot, expected)
        if segment.get("name") != expected["name"]:
            problems.append("%s: the reading names it %r" % (where, segment.get("name")))
        problems += vector_problems(where, "diffuse", segment.get("diffuse"), expected["diffuse"])
        problems += vector_problems(where, "ambient", segment.get("ambient"), expected["ambient"])
        problems += vector_problems(where, "specular", segment.get("specular"), expected["specular"])
        problems += scalar_problems(where, "specular_power", segment.get("specular_power"),
                                    expected["specular_power"])
        for field in ("diffuse_texture", "sphere_texture", "toon_texture", "sphere_mode"):
            problems += scalar_problems(where, field, segment.get(field), expected[field])
        for field in ("toon_is_shared", "culling_disabled"):
            if segment.get(field) is not expected[field]:
                problems.append("%s: %s is %r, the asset says %r"
                                % (where, field, segment.get(field), expected[field]))
        edge = segment.get("edge")
        if not isinstance(edge, dict):
            problems.append("%s: edge is %r, expected an object with enabled/size/colour" % (where, edge))
            continue
        if edge.get("enabled") is not expected["edge_enabled"]:
            problems.append("%s: edge.enabled is %r, the asset says %r"
                            % (where, edge.get("enabled"), expected["edge_enabled"]))
        problems += scalar_problems(where, "edge.size", edge.get("size"), expected["edge_size"])
        problems += vector_problems(where, "edge.colour", edge.get("colour"), expected["edge_colour"])
    return problems


class MaterialSegmentsOfAnInstanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.asset = read_pmx_material_facts(fixture(FIXTURE))
        cls.proc, cls.data, cls.blob = dump_material_facts()

    def instances(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the assembly's own reading has to be green:\n%s" % self.blob)
        self.assertIsNotNone(self.data, "no JSON was parsed:\n%s" % self.blob)
        return self.data["instances"]

    def test_01_the_segments_are_one_per_material_and_cover_every_index(self):
        problems = []
        for instance in self.instances():
            problems += segment_range_problems(instance, self.asset)
        print("[T162-ranges] %d instances x %d materials, %d indices: %s"
              % (len(self.instances()), len(self.asset["materials"]), self.asset["index_count"],
                 "no problem" if not problems else "%d problem(s)" % len(problems)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_every_segment_carries_the_facts_the_asset_writes(self):
        problems = []
        for instance in self.instances():
            problems += instance_texture_problems(instance, self.asset, fixture(FIXTURE))
            problems += segment_fact_problems(instance, self.asset)
        print("[T162-facts] %d instances: %s"
              % (len(self.instances()), "no problem" if not problems else "%d problem(s)" % len(problems)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_reading_names_the_new_schema_and_the_eight_cell_stream(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.data["schema"], DUMP_SCHEMA,
                         "the dump's schema is %r, this version is %r"
                         % (self.data.get("schema"), DUMP_SCHEMA))
        self.assertIn("x8", self.data["vertex_format"],
                      "the format text the reading reports does not say eight floats: %r"
                      % self.data["vertex_format"])
        self.assertEqual(self.data["vertex_stride_bytes"], VERTEX_STRIDE,
                         "stride %r is not %d bytes" % (self.data["vertex_stride_bytes"], VERTEX_STRIDE))
        for instance in self.data["instances"]:
            self.assertEqual(instance["index_count"],
                             sum(segment["index_count"] for segment in instance["materials"]),
                             "instance %d: its segments do not add up to the index count it reports"
                             % instance["index"])
            for vertex in instance["vertices"]:
                self.assertEqual(len(vertex), VERTEX_FLOATS,
                                 "instance %d: a vertex has %d cells: %r"
                                 % (instance["index"], len(vertex), vertex))
        print("[T162-schema] schema=%s vertex_format=%s stride=%d"
              % (self.data["schema"], self.data["vertex_format"], self.data["vertex_stride_bytes"]))

    def test_04_one_segment_count_off_by_one_turns_the_range_criterion_red_and_names_the_material(self):
        doctored = copy.deepcopy(self.data["instances"][0])
        self.assertEqual(segment_range_problems(doctored, self.asset), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        victim = doctored["materials"][2]
        expected_name = self.asset["materials"][2]["name"]
        self.assertEqual(victim["name"], expected_name, "the third segment is not the asset's third material")
        victim["index_count"] = victim["index_count"] - 1
        problems = segment_range_problems(doctored, self.asset)
        self.assertTrue(problems, "a segment count one short stayed green: the range criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn(expected_name, joined,
                      "the red does not name the material whose count was broken:\n%s" % joined)
        print("[T162-reverse] material %r: index_count %d -> %d => %s"
              % (expected_name, victim["index_count"] + 1, victim["index_count"],
                 problems[0].replace("\n", " ")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
