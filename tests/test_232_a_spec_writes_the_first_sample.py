#!/usr/bin/env python3
"""新的判据模块，还没有删过东西。射程：一份 .spec 文本从零到落盘（generate_fixtures --spec-dir ... --output-dir ...
的退出码与它自报的读数），以及盘上那两份字节 —— 一个不 import 产品代码的字节读者从 pmx 里读顶点数、索引数、
材质数、一处材质色、顶点位置与索引绕序，从 vmd 里读骨键数、帧号与骨名。它不判规格文本的措辞。

两件它判不到的事先说清楚。算子的写后复核（parse_* 读回 + compare_* 与规格逐字段比）与写入同源：同一个规格 POD
既写又比，所以它判不出「写侧把规格读错了」——那一半由本模块的独立字节读者判。算子的「不覆盖」闸门读的是盘上
上一次留下的字节，它判的是「这份规格不再等于盘上的事实」，不是写后复核。

反证打在哪两条上：改掉规格里的一个材质色（写进新目录 → 字节读者的期望与实际对不上；写进旧目录 → 不覆盖闸门
点名那份文件并退出非零），以及规格里拼错一个字段名（生成失败，读数点名文件与行）。源码文本那条禁 CJK 的规则
不在这里判：它不进任何档位，由钩子、mise run lint 与自检档那次一次性假仓库判。

重新立的条件：写后复核有了「写侧读错了规格」的独立来源（比如判据自己拿第二份实现读规格）时，上面那段射程
说明可以删。
"""
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t232-spec")
SPECS = os.path.join(ROOT, "fixtures", "specs")
SAMPLE = "one-bone-block"

# 这三格是规格里那三个符号名指向的名字（映射的唯一一张表在 src/mmd/names.h）：期望值来自那份资产，
# 不由被测实现现造。
MODEL_NAME = "\u69cb\u9020\u30b0\u30eb\u30fc\u30d7"
BONE_NAME = "\u30d6\u30ed\u30c3\u30af"
MATERIAL_NAME = "\u6750\u8cea"


def run_specs(spec_dir, out_dir):
    proc = subprocess.run(
        [MMDM, "generate_fixtures", "--spec-dir", spec_dir, "--output-dir", out_dir],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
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
    """独立字节读者：只读这条判据要点名的那几格，不 import 产品代码。"""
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
    """独立字节读者：骨骼段（30 字节签名 + 20 字节模型名之后）。"""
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
        self.assertIn("[OK] one-bone-block.pmx", self.log, "the reading does not name the model:\n%s" % self.log)
        self.assertIn("[OK] one-bone-block.vmd", self.log, "the reading does not name the motion:\n%s" % self.log)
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
        self.assertIn("already on disk with the bytes this spec writes", log,
                      "the reading does not say the file it found is the same one:\n%s" % log)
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
        self.assertIn("one-bone-block.vmd: refusing to overwrite", log,
                      "the reading does not name the file it refused to overwrite:\n%s" % log)
        self.assertIn("the file on disk is not what this spec writes", log,
                      "the refusal does not say why it stopped:\n%s" % log)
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

    def test_a_spec_dir_that_does_not_exist_names_the_default_one(self):
        here = scratch("missing")
        rc, log = run_specs(os.path.join(here, "specs"), os.path.join(here, "out"))
        self.assertEqual(1, rc, "a missing spec dir came back green:\n%s" % log)
        self.assertIn("no such spec dir", log, "the failure does not say what is missing:\n%s" % log)
        default = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "fixtures", "specs")
        self.assertIn(default.replace(os.sep, "/"), log.replace(os.sep, "/"),
                      "the failure does not name the default spec dir (%s):\n%s" % (default, log))


if __name__ == "__main__":
    unittest.main(verbosity=2)
