#!/usr/bin/env python3
import os
import shutil
import struct
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)
import operator_script_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

MMDM = product_exe.cli()
WORK = tmp_root.tmp_dir("t232-spec")
SPECS = os.path.join(ROOT, "assets", "specs")
SAMPLE = "one-bone-block"

# 期望值来自那份资产，不由被测实现现造。
MODEL_NAME = "\u69cb\u9020\u30b0\u30eb\u30fc\u30d7"
BONE_NAME = "\u30d6\u30ed\u30c3\u30af"
MATERIAL_NAME = "\u6750\u8cea"


def run_specs(spec_dir, out_dir):
    proc = operator_script_support.run(MMDM, "_generate_fixtures",
                                       {"spec-dir": spec_dir, "output-dir": out_dir})
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def f32(*values):
    return tuple(struct.unpack("<f", struct.pack("<f", value))[0] for value in values)


def read_pmx_model(path):
    """独立字节读者：只读要点名的那几格，不 import 产品代码。"""
    data = read_bytes(path)
    assert data[:4] == b"PMX ", "the magic number of %s is not PMX" % path
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + data[8]

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        if encoding == 0:
            return raw.decode("utf-16-le", "replace"), at
        return raw.decode("utf-8", "replace"), at

    header = []
    for _ in range(4):
        value, off = text(off)
        header.append(value)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    positions = []
    skinned_to = set()
    for _ in range(vertex_count):
        positions.append(struct.unpack_from("<3f", data, off))
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            skinned_to.add(int.from_bytes(data[off:off + bone_index_size], "little", signed=True))
            off += bone_index_size
        elif skin_type == 1:
            for k in range(2):
                skinned_to.add(int.from_bytes(data[off + k * bone_index_size:off + (k + 1) * bone_index_size],
                                             "little", signed=True))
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
    off += 4
    indices = []
    for _ in range(index_count):
        indices.append(int.from_bytes(data[off:off + vertex_index_size], "little"))
        off += vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = text(off)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    materials = []
    for _ in range(material_count):
        name, off = text(off)
        name_en, off = text(off)
        diffuse = struct.unpack_from("<4f", data, off)
        off += 16
        off += 12 + 4 + 12
        off += 1
        off += 16 + 4
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _memo, off = text(off)
        index_count_of_material = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        materials.append({"name": name, "name_en": name_en, "diffuse": diffuse,
                          "index_count": index_count_of_material})
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bone_names = []
    for _ in range(bone_count):
        name, off = text(off)
        _name_en, off = text(off)
        off += 12
        parent = int.from_bytes(data[off:off + bone_index_size], "little", signed=True)
        off += bone_index_size + 4
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        if flags & (0x0100 | 0x0200):
            off += bone_index_size + 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        if flags & 0x0020:
            off += bone_index_size + 8
            link_count = int.from_bytes(data[off:off + 4], "little")
            off += 4
            for _link in range(link_count):
                off += bone_index_size
                has_limit = data[off]
                off += 1
                if has_limit:
                    off += 24
        bone_names.append({"name": name, "parent": parent})
    return {
        "model_name": header[0],
        "model_name_en": header[1],
        "vertices": vertex_count,
        "positions": positions,
        "skinned_to": sorted(skinned_to),
        "indices": indices,
        "materials": materials,
        "bones": bone_names,
    }


def read_vmd_motion(path):
    """独立字节读者：骨骼段在 30 字节签名与 20 字节模型名之后。"""
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", "the signature of %s is not a VMD" % path
    model_name = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    off = 50
    bone_key_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    keys = []
    for _ in range(bone_key_count):
        keys.append({
            "bone_name": data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace"),
            "frame": int.from_bytes(data[off + 15:off + 19], "little"),
        })
        off += 111
    return {"model_name": model_name, "bone_keys": keys}


class TheFirstSampleLandsOnDiskTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("first")
        cls.rc, cls.log = run_specs(SPECS, cls.out)

    def test_the_command_ends_green_and_names_each_file(self):
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        self.assertIn("one-bone-block.pmx", self.log, "the answer does not name the model:\n%s" % self.log)
        self.assertIn("one-bone-block.vmd", self.log, "the answer does not name the motion:\n%s" % self.log)
        for name in ("one-bone-block.pmx", "one-bone-block.vmd"):
            path = os.path.join(self.out, name)
            self.assertTrue(os.path.isfile(path), "the artifact is missing: " + name)
            self.assertGreater(os.path.getsize(path), 0, "the artifact is empty: " + name)

    def test_the_independent_reader_finds_the_counts_the_colour_and_the_winding(self):
        model = read_pmx_model(os.path.join(self.out, "one-bone-block.pmx"))
        self.assertEqual([MODEL_NAME, "one-bone-block"], [model["model_name"], model["model_name_en"]],
                         "the model header of the pmx is not what the spec names")
        self.assertEqual(4, model["vertices"], "the quad is not four vertices")
        self.assertEqual(6, len(model["indices"]), "the quad is not two triangles")
        self.assertEqual([2, 1, 0, 3, 2, 0], model["indices"],
                         "the index order is not the reversed winding the spec declares")
        self.assertEqual([f32(-1.0, 0.0, 0.0), f32(1.0, 0.0, 0.0), f32(1.0, 2.0, 0.0), f32(-1.0, 2.0, 0.0)],
                         model["positions"], "the quad corners are not where the spec puts them")
        self.assertEqual([0], model["skinned_to"], "the quad is not skinned to the one bone")
        self.assertEqual(1, len(model["materials"]), "the model does not hold exactly one material")
        material = model["materials"][0]
        self.assertEqual(MATERIAL_NAME, material["name"], "the material name is not the symbol's name")
        self.assertEqual(f32(0.8, 0.4, 0.2, 1.0), material["diffuse"],
                         "the diffuse colour on disk is not the one the spec declares")
        self.assertEqual(6, material["index_count"], "the material does not cover the quad's indices")
        self.assertEqual([BONE_NAME], [bone["name"] for bone in model["bones"]],
                         "the model does not hold exactly the one bone the spec names")

        motion = read_vmd_motion(os.path.join(self.out, "one-bone-block.vmd"))
        self.assertEqual(MODEL_NAME, motion["model_name"], "the vmd names another model")
        self.assertEqual(1, len(motion["bone_keys"]), "the still motion does not hold exactly one key")
        self.assertEqual({"bone_name": BONE_NAME, "frame": 0}, motion["bone_keys"][0],
                         "the key's frame or bone name is not what the spec declares")
        self.assertEqual(model["bones"][0]["name"], motion["bone_keys"][0]["bone_name"],
                         "the vmd drives a bone the model does not have")

    def test_a_second_run_is_the_same_bytes_and_says_so(self):
        first = {name: read_bytes(os.path.join(self.out, name))
                 for name in ("one-bone-block.pmx", "one-bone-block.vmd")}
        rc, log = run_specs(SPECS, self.out)
        self.assertEqual(0, rc, "a run over its own bytes is not green:\n%s" % log)
        for name, before in first.items():
            self.assertEqual(before, read_bytes(os.path.join(self.out, name)), name + " changed on the second run")


class AFileOnDiskIsNotOverwrittenTest(unittest.TestCase):

    def test_a_motion_this_spec_does_not_write_is_named_and_left_alone(self):
        out = scratch("tamper")
        rc, log = run_specs(SPECS, out)
        self.assertEqual(0, rc, "the first run did not generate:\n%s" % log)
        planted = b"Vocaloid Motion Data 0002" + bytes(80)
        target = os.path.join(out, "one-bone-block.vmd")
        with open(target, "wb") as handle:
            handle.write(planted)
        model_before = read_bytes(os.path.join(out, "one-bone-block.pmx"))

        rc, log = run_specs(SPECS, out)
        self.assertEqual(1, rc, "a run that would overwrite another file's bytes came back green:\n%s" % log)
        self.assertEqual(planted, read_bytes(target), "the file on disk was overwritten anyway")
        self.assertEqual(model_before, read_bytes(os.path.join(out, "one-bone-block.pmx")),
                         "the model was rewritten while its motion was refused")


class ASpecThatIsWrongFailsLoudlyTest(unittest.TestCase):

    def test_a_misspelled_field_names_the_file_and_the_line(self):
        scene = scratch("typo")
        specs = os.path.join(scene, "specs")
        shutil.copytree(SPECS, specs)
        path = os.path.join(specs, SAMPLE + ".spec")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        expected_line = 0
        lines = text.splitlines()
        for number, line in enumerate(lines, start=1):
            if "diffuse=(" in line:
                expected_line = number
                lines[number - 1] = line.replace("diffuse=(", "difuse=(", 1)
                break
        self.assertNotEqual(0, expected_line, "the sample spec no longer declares a diffuse colour")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec with a misspelled field came back green:\n%s" % log)
        self.assertIn("%s.spec:%d: material: unknown field \"difuse\"" % (SAMPLE, expected_line), log,
                      "the failure does not name the file, the line and the field:\n%s" % log)
        self.assertIn("diffuse", log, "the failure does not say which fields the record takes:\n%s" % log)
        self.assertFalse(os.path.isfile(os.path.join(out, SAMPLE + ".pmx")),
                         "a spec that failed to parse still left a model on disk")

    def test_a_spec_dir_that_does_not_exist_names_the_one_it_was_given(self):
        here = scratch("missing")
        asked = os.path.join(here, "specs")
        rc, log = run_specs(asked, os.path.join(here, "out"))
        self.assertNotEqual(0, rc, "a missing spec dir came back green:\n%s" % log)
        self.assertIn(asked.replace(os.sep, "/"), log.replace(os.sep, "/"),
                      "the failure does not name the spec dir this call named (%s):\n%s" % (asked, log))

    def test_a_name_the_language_owns_cannot_be_declared_again(self):
        scene = scratch("standard-name")
        specs = os.path.join(scene, "specs")
        shutil.copytree(SPECS, specs)
        path = os.path.join(specs, SAMPLE + ".spec")
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        declared = [number for number, line in enumerate(lines, start=1) if line.startswith("symbol ")]
        self.assertTrue(declared, "the sample declares no name of its own")
        lines.insert(declared[0] - 1, 'symbol "bone.center" = "center"')
        seat = declared[0]
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec declaring a standard name came back green:\n%s" % log)
        self.assertIn('%s.spec:%d: the symbol "bone.center" is one of the language' % (SAMPLE, seat), log,
                      "the failure does not name the line and the name the language already owns:\n%s" % log)
        self.assertFalse(os.path.isfile(os.path.join(out, SAMPLE + ".pmx")),
                         "a spec that failed to parse still left a model on disk")


if __name__ == "__main__":
    unittest.main(verbosity=2)
