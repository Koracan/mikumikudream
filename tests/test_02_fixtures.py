#!/usr/bin/env python3
"""票 14：删了「生成器退出码与 ≥15 条 [OK]」「两次生成逐字节相同」「manifest 列出关键帧」三条：第一条的计数是布局假设、且生成失败会让同模块其余用例一起红；第二次生成与「提交的资产等于当前代码生成的字节」是同一件坏事；manifest 的帧数由相机段与 IK 段两条判。重新立的条件：生成器可以在不写盘的情况下失败。

第二轮（误咬表）：又删了相机键与 IK 键的帧号那两条（钉 [0,15,30]）。重新立的条件：相机/IK 段多出一件不靠帧号判的事实。

票 01（fixture-dsl）：删了 test_committed_assets_match_the_current_code 整条——「提交的字节 == 生成器此刻输出」的主语是「有人会重造这 41 份」，而样机从此只登记不重造。它守的两件事各自站起来：CommittedFixtureBytesTest 只读 assets/fixtures 下已提交的字节（登记册与文件两向、逐条 sha256、pollution 的历史负例对其 frozen_sha256、独立严格解析器读到文件尾），GeneratorOutputTest 只读 generate_fixtures 这一次写出的东西（文件集合、非空、magic、它自己那份 manifest 与自己的产物一致）。重新立的条件：已提交的字节重新成为生成器的产物（例如样机改由便携包里的拷贝供给）。
同一刀删了 FIXTURES / NEW_PMX_VMD / NEW_VMD_ONLY / MALFORMED 四张名单：它们是「这批文件有哪些」的第二处来源，登记册（manifest）才是那一处，名单只判得出「生成器少写了一份」而判不出它写没写自己登记的东西。pmx 的清单、vmd 的清单、骨骼名那条的 pmx+vmd 配对现在都从登记册来。重新立的条件：被测文件集不再由登记册描述。

同一刀删了 test_generator_malformed_width_samples_are_rejected 里的 skipTest（「先跑 generate_fixtures」）：畸变样本本来就在仓里，缺一份是检出坏了，不是「这台机器没有真值」；它现在只读已提交的字节，并带一条反证（隔壁那份没被扭曲的 2.1 软体样机必须照常解析）。重新立的条件：畸变样本不再是提交物。

票 06（fixture-dsl）：GeneratorOutputTest 整条随「重造那 41 份」一起退场——它的主语是 generate_fixtures 这一次写出的产物，而配方、冻结锚、畸变样本的字节手术与 README 模板都删掉了，算子只剩「按规格写」一条路（那一半的判据是 test_232 与 test_233）。它守的六条里五条随产物形状消失（文件集合与它自己那份 manifest 两向、manifest 与产物一致、手写文件不由生成器产出、非空、magic），唯一也判得动已提交字节的那条（vmd 的骨名来自它的 pmx 或它的 CP932 前缀）改读 assets/fixtures，落进 CommittedFixtureBytesTest。重新立的条件：已提交的字节重新成为某个生成器的产物。
同一刀里 run_generate 失去「不给 --spec-dir」那一形（那条路不存在了）；read_pmx_bones / read_vmd_names 跟挪走的那条判据一起留下。
HAND_MAINTAINED 少了 README.template.md：模板与它那条拷贝命令随生成器退场，assets/fixtures 下人工维护的只剩 disciplines.md。
同一刀新增两条判据，判的是算子入口的新事实（不是已提交的字节）：TheOperatorWritesOnlyWhatTheSpecsNameTest（一次跑只写规格里点名的样机，不写登记册、不写 README、不写畸变样本）与 TheDefaultSpecDirTest（不给 --spec-dir 时读的是 <exe dir>/fixtures/specs，缺这个目录时点名它并退出 1）。重新立的条件：算子重新有第二条「不按规格写」的路。

票 14（文本 / i18n）：删了缺省 spec 目录那句 needle（when --spec-dir is absent）；退出 1、不留产物与「读数点名那条路径」留下。重新立的条件：读数把「这是缺省目录」报成一格。"""
# SELF-TEST-MODULE: assets/fixtures -- the committed samples and the bytes the spec writer produces
import json
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t02-fixtures")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")

HAND_MAINTAINED = ("disciplines.md",)
SPECS = os.path.join(ROOT, "fixtures", "specs")
MALFORMED_WIDTH_SAMPLES = ("malformed/width-mismatch.pmx", "malformed/old-soft-body-width-bug.pmx")

# 票 02c 在真实 MMD 上量到：没有形态、或没有那一个 表情 显示枠的模型，载入后会卡在模型信息对话框上
# 然后退出。渲染事实那 9 份 pmx（材质、绕序、toon、球面、着色）从来不带形态，所以不在这张名单里。
MMD_LOADS_PMX = (
    "single-body-drop.pmx",
    "single-joint-pendulum.pmx",
    "chain-hang.pmx",
    "single-leg-ik.pmx",
    "append-chain.pmx",
    "collision-pair.pmx",
    "collision-pair.b.pmx",
    "pmx21-soft-body.pmx",
    "content-rich.pmx",
    "degenerate-clamp.pmx",
    "chain-pinned.pmx",
    "chain-mode2-hang.pmx",
    "chain-mode1-hang.pmx",
    "structure-groups.pmx",
)


def run_generate(out_dir, spec_dir=None):
    argv = [MMDM, "generate_fixtures"]
    if spec_dir is not None:
        argv += ["--spec-dir", spec_dir]
    argv += ["--output-dir", out_dir]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def spec_ids(spec_dir):
    """规格里点名的 id（`fixture <id>` 那一行）：期望的文件集合由规格文本说，不由被测实现说。"""
    ids = []
    for name in sorted(os.listdir(spec_dir)):
        if not name.endswith(".spec"):
            continue
        with open(os.path.join(spec_dir, name), encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("fixture "):
                    ids.append(line.split()[1])
                    break
            else:
                raise AssertionError("%s carries no 'fixture <id>' line" % name)
    return ids


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def load_manifest(fixtures_dir):
    return json.loads(read_bytes(os.path.join(fixtures_dir, "manifest.json")).decode("utf-8"))


def registry(fixtures_dir):
    """登记册 -> (manifest, {相对 assets/fixtures 的路径: 条目})；fixtures 与 malformed 两段合在一起。"""
    manifest = load_manifest(fixtures_dir)
    entries = {}
    for entry in manifest["fixtures"] + manifest["malformed"]:
        entries[entry["path"].split("assets/fixtures/", 1)[1]] = entry
    return manifest, entries


def tree(root):
    found = []
    for base, _dirs, files in os.walk(root):
        for name in files:
            found.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    return sorted(found)


def sample_files(root):
    return sorted(rel for rel in tree(root) if rel.endswith(".pmx") or rel.endswith(".vmd"))


def pmx_in_registry(fixtures_dir):
    _manifest, entries = registry(fixtures_dir)
    return sorted(rel for rel, entry in entries.items() if entry.get("kind") == "pmx")


def pmx_vmd_pairs(fixtures_dir):
    _manifest, entries = registry(fixtures_dir)
    return sorted(rel[:-4] for rel in entries if rel.endswith(".pmx") and rel[:-4] + ".vmd" in entries)


def read_pmx_bones(path):
    data = read_bytes(path)
    assert data[:4] == b"PMX ", path
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        if encoding == 0:
            return raw.decode("utf-16-le", "replace"), at
        return raw.decode("utf-8", "replace"), at

    for _ in range(4):
        _value, off = text(off)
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
    for _ in range(texture_count):
        _value, off = text(off)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(material_count):
        _value, off = text(off)
        _value, off = text(off)
        off += 16 + 12 + 4 + 12
        off += 1
        off += 16 + 4
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _value, off = text(off)
        off += 4
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for _ in range(bone_count):
        name, off = text(off)
        name_en, off = text(off)
        off += 12
        parent = int.from_bytes(data[off:off + bone_index_size], "little")
        off += bone_index_size
        off += 4
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        append_parent = -1
        if flags & (0x0100 | 0x0200):
            append_parent = int.from_bytes(data[off:off + bone_index_size], "little")
            off += bone_index_size + 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        if flags & 0x0020:
            off += bone_index_size + 4 + 4
            link_count = int.from_bytes(data[off:off + 4], "little")
            off += 4
            for _ in range(link_count):
                off += bone_index_size
                has_limit = data[off]
                off += 1
                if has_limit:
                    off += 24
        bones.append({"name": name, "name_en": name_en, "parent": parent, "append_parent": append_parent})
    return bones


def read_vmd_names(path):
    data = read_bytes(path)
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for _ in range(bone_count):
        bones.append(data[off:off + 15].split(b"\x00")[0].decode("cp932"))
        off += 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    morphs = []
    for _ in range(morph_count):
        morphs.append(data[off:off + 15].split(b"\x00")[0].decode("cp932"))
        off += 23
    return {"bones": bones, "morphs": morphs}


def read_vmd_tracks(path):
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", path
    off = 50
    for size in (111, 23):
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4 + count * size
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append({
            "frame": int.from_bytes(data[off:off + 4], "little"),
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "position": struct.unpack_from("<3f", data, off + 8),
            "rotation": struct.unpack_from("<3f", data, off + 20),
            "interp": bytes(data[off + 32:off + 56]),
            "fov": int.from_bytes(data[off + 56:off + 60], "little", signed=True),
        })
        off += 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    off += 4
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = int.from_bytes(data[off:off + 4], "little")
        visible = data[off + 4] != 0
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += 9
        enables = []
        for _ in range(entries):
            name = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, data[off + 20] != 0))
            off += 21
        ik_keys.append({"frame": frame, "visible": visible, "enables": enables})
    return cameras, ik_keys, off, len(data)
STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")
WIDTH_SLOTS = (
    "vertex_index_size",
    "texture_index_size",
    "material_index_size",
    "bone_index_size",
    "morph_index_size",
    "rigidbody_index_size",
)


def load_strict_parser():
    import importlib.util

    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx"] = module
    spec.loader.exec_module(module)
    return module


class CommittedFixtureBytesTest(unittest.TestCase):
    """射程：assets/fixtures 下已提交的那一批字节（登记册 fixtures 段 71 条 + malformed 段 5 条，
    以及一份手写文件）—— 登记册与文件两向对账、逐条 sha256、pollution 的历史负例对其
    frozen_sha256，外加每一对 pmx/vmd 的骨名（vmd 驱动的骨名必须是那份 pmx 的原名或它的 CP932
    前缀，且不许用英文名）。它不跑生成器、不碰 exe、不读 src/：把 MMDM_EXE 指向一个不存在的路径，
    这一组照样全绿。重新立的条件：已提交的字节不再是这批判据的主语（样机改由别处的拷贝供给）。"""

    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.entries = registry(COMMITTED)

    def test_the_registry_and_the_tree_describe_the_same_files(self):
        on_disk = set(sample_files(COMMITTED))
        registered = set(self.entries)
        extra = sorted(on_disk - registered)
        missing = sorted(registered - on_disk)
        self.assertEqual([], extra,
                         "assets/fixtures holds files the registry does not describe: " + ", ".join(extra))
        self.assertEqual([], missing,
                         "the registry describes files that are not in assets/fixtures: " + ", ".join(missing))
        everything = set(tree(COMMITTED))
        for name in HAND_MAINTAINED:
            self.assertIn(name, everything, "the hand-maintained %s is missing from assets/fixtures" % name)
        self.assertGreater(len(registered), 0, "the registry describes not one file")
        print("[INFO] committed bytes: %d registered entries on disk (%d fixtures, %d malformed), %d hand-maintained"
              % (len(registered), len(self.manifest["fixtures"]), len(self.manifest["malformed"]),
                 len(HAND_MAINTAINED)))

    def test_every_registered_file_exists_and_is_not_empty(self):
        for rel in sorted(self.entries):
            path = os.path.join(COMMITTED, rel)
            self.assertTrue(os.path.isfile(path), "the registered fixture is missing from the repository: " + rel)
            self.assertGreater(os.path.getsize(path), 0, "the registered fixture is empty: " + rel)

    def test_every_entry_reconciles_with_the_committed_bytes(self):
        judged, registration_only = 0, 0
        for rel, entry in sorted(self.entries.items()):
            if "sha256" not in entry:
                continue
            delivered = hashing.sha256_file(os.path.join(COMMITTED, rel))
            pollution = entry.get("pollution")
            if pollution:
                value = pollution.get("frozen_sha256") if isinstance(pollution, dict) else ""
                self.assertTrue(value, rel + " registers a pollution but carries no pollution.frozen_sha256")
                self.assertTrue(pollution.get("note"), rel + ": its pollution does not state a reason (note is empty)")
                self.assertEqual(value, delivered,
                                 rel + ": the committed bytes drifted away from the frozen value — this file is a "
                                       "registered historical negative case (never regenerated, byte for byte what "
                                       "was committed); the entry's own sha256 is what the retired writer produced "
                                       "for its recipe, which is by construction a different file")
                registration_only += 1
            else:
                self.assertEqual(entry["sha256"], delivered,
                                 rel + ": the committed bytes are not the bytes the registry records")
            self.assertIn("counts", entry, rel + " has no counts in the registry")
            judged += 1
        self.assertGreater(judged, 0, "the registry carries not one sha256 => this reconciliation judges nothing")
        self.assertTrue(registration_only,
                        "not one registration-only historical negative case in the registry: the pollution half of "
                        "this reconciliation would idle from now on")
        print("[INFO] registry reconciled with the committed bytes: %d entries with a sha256, %d of them judged on "
              "pollution.frozen_sha256 (registration-only), %d on the entry's own sha256"
              % (judged, registration_only, judged - registration_only))

    def test_committed_vmd_bone_names_are_the_pmx_original_names(self):
        stems = pmx_vmd_pairs(COMMITTED)
        self.assertTrue(stems, "the registry describes not one pmx/vmd pair: this reading would judge nothing")
        for stem in stems:
            bones = read_pmx_bones(os.path.join(COMMITTED, stem + ".pmx"))
            original = [bone["name"] for bone in bones]
            long_names = [name for name in original if len(name.encode("cp932")) > 15]
            vmd_names = read_vmd_names(os.path.join(COMMITTED, stem + ".vmd"))["bones"]
            self.assertTrue(vmd_names, stem + ".vmd has no bone keys")
            for vmd_name in vmd_names:
                if vmd_name in original:
                    continue
                self.assertTrue(long_names,
                                "the bone name %r of %s.vmd is not among the model's original names"
                                % (vmd_name, stem))
                self.assertTrue(
                    any(name.encode("cp932").startswith(vmd_name.encode("cp932")) for name in long_names),
                    "the bone name %r of %s.vmd is not a CP932 prefix of any original name" % (vmd_name, stem))
            for bone in bones:
                if bone["name_en"] and bone["name_en"] != bone["name"]:
                    self.assertNotIn(bone["name_en"], vmd_names,
                                     "%s.vmd uses the English name %r (MMD matches on the original names, so it "
                                     "would drive not one bone)" % (stem, bone["name_en"]))
        print("[INFO] committed bone names: %d pmx/vmd pairs, every vmd bone name is an original name of its model "
              "or its CP932 prefix" % len(stems))


class TestStrictPmxSelfConsistency(unittest.TestCase):
    """射程：登记册里 kind=pmx 的那 30 份已提交字节（不是生成器这一次的输出）—— 独立严格解析器
    （tools/pmx_strict_parser.py，不引用产品代码）读到文件尾、头部声明的六个索引宽度真的被用着、
    真实 MMD 载入前要求的那两件事实。重新立的条件：已提交的 pmx 不再是这批判据的主语。"""

    @classmethod
    def setUpClass(cls):
        cls.strict = load_strict_parser()
        cls.pmx = pmx_in_registry(COMMITTED)
        if not cls.pmx:
            raise AssertionError("the registry describes not one pmx in assets/fixtures")

    def parse_committed(self, rel):
        path = os.path.join(COMMITTED, rel)
        with open(path, "rb") as handle:
            data = handle.read()
        return data, self.strict.parse(data, rel)

    def test_every_committed_fixture_parses_strictly_to_eof(self):
        self.assertTrue(os.path.isfile(STRICT_PARSER), "the strict parser tools/pmx_strict_parser.py is missing")
        for rel in self.pmx:
            data, parsed = self.parse_committed(rel)
            self.assertEqual([], parsed.errors, "the strict parse of %s failed: %s" % (rel, parsed.errors[:2]))
            self.assertEqual(len(data), parsed.end,
                             "%s did not read exactly to the end of the file (read %d of %d)" % (rel, parsed.end, len(data)))
            self.assertTrue(parsed.ok, rel)
        print("[INFO] strict parse: %d committed pmx read to the last byte" % len(self.pmx))

    def test_declared_width_is_the_width_every_field_is_written_with(self):
        for rel in self.pmx:
            data, parsed = self.parse_committed(rel)
            for slot in WIDTH_SLOTS:
                used = self.strict.width_dependent_fields(data, slot, rel)
                if not used:
                    continue
                declared = parsed.widths[slot]
                for other in (1, 2, 4):
                    if other == declared:
                        continue
                    broken = bytearray(data)
                    broken[11 + WIDTH_SLOTS.index(slot)] = other
                    probe = self.strict.parse(bytes(broken), rel)
                    self.assertFalse(
                        probe.ok,
                        "%s declares the %s slot as %d (it is actually written as %d, in %d places), yet it still reads through — "
                        "the strict parser does not really check the width of this slot"
                        % (rel, slot, other, declared, len(used)))

    def test_every_fixture_has_a_morph_and_an_expression_frame(self):
        for rel in MMD_LOADS_PMX:
            _data, parsed = self.parse_committed(rel)
            n_morphs = parsed.counts.get("morphs", 0)
            self.assertGreaterEqual(
                n_morphs, 1,
                "%s has no morph at all — a real MMD would hang after the model information dialog and exit (measured on ticket 02c)" % rel)

            frames = parsed.extra.get("frames", [])
            expression = [f for f in frames if f["name"] == "表情"]
            self.assertEqual(
                1, len(expression),
                "%s must hold exactly one \u8868\u60c5 display slot (every real model has one), actual frames=%s" % (rel, frames))
            self.assertEqual(
                n_morphs, expression[0]["count"],
                "the \u8868\u60c5 slot element count of %s is %d != the morph count %d (they are equal in every real model)"
                % (rel, expression[0]["count"], n_morphs))

    def test_the_committed_malformed_width_samples_are_rejected(self):
        for rel in MALFORMED_WIDTH_SAMPLES:
            path = os.path.join(COMMITTED, rel)
            self.assertTrue(os.path.isfile(path),
                            rel + " ships with the repository (assets/fixtures/malformed/): a missing copy means the "
                                  "checkout is broken, not that this machine has no sample")
            parsed = self.strict.parse(read_bytes(path), rel)
            self.assertFalse(parsed.ok,
                             rel + " has to be rejected by the strict parser: it is the distorted bytes the read side "
                                   "refuses, and it is never regenerated")
        pristine = os.path.join(COMMITTED, "pmx21-soft-body.pmx")
        self.assertTrue(os.path.isfile(pristine), pristine)
        parsed = self.strict.parse(read_bytes(pristine), "pmx21-soft-body.pmx")
        self.assertTrue(parsed.ok,
                        "the undistorted 2.1 soft-body sample that sits next to the two distorted ones has to parse — "
                        "otherwise this criterion has only shown that the strict parser rejects everything")


class TheOperatorWritesOnlyWhatTheSpecsNameTest(unittest.TestCase):
    """射程：generate_fixtures --spec-dir fixtures/specs 这一次写出的文件集合 —— 它就是规格里
    "fixture <id>" 点名的那几对 <id>.pmx / <id>.vmd，一样不多：登记册（manifest.json）、README.md、
    malformed/ 与任何一份退场的配方都不在集合里。它判不到字节内容（那一半由 test_232 / test_233 的独立
    字节读者判），也判不到写后复核的自报读数。重新立的条件：算子重新有一条「不按规格写」的路，那条路的
    产物形状要另立一条判据。"""

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("specs-only")
        cls.rc, cls.log = run_generate(cls.out, SPECS)

    def test_the_run_writes_exactly_the_samples_the_specs_name(self):
        wanted = set()
        for ident in spec_ids(SPECS):
            wanted.add(ident + ".pmx")
            wanted.add(ident + ".vmd")
        self.assertTrue(wanted, "fixtures/specs holds not one .spec file: this reading would judge nothing")
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        written = set(tree(self.out))
        self.assertEqual(sorted(wanted - written), [],
                         "the run did not write the samples the specs name:\n%s" % self.log[-2000:])
        self.assertEqual(sorted(written - wanted), [],
                         "the run wrote files no spec names (a second way to make samples is back): "
                         + ", ".join(sorted(written - wanted)))
        self.assertNotIn("manifest.json", written,
                         "the run wrote a registry of its own: the registry records the committed bytes, "
                         "nothing writes it any more")
        for name in ("README.md", "README.template.md"):
            self.assertNotIn(name, written,
                             "the run wrote " + name + ": it was a copy of the registry and it is gone")
        print("[INFO] specs only: %d .spec file(s) -> %d sample file(s) written, no manifest, no README, no malformed"
              % (len(spec_ids(SPECS)), len(written)))


class TheDefaultSpecDirTest(unittest.TestCase):
    """射程：不给 --spec-dir 时算子读的目录就是 <exe dir>/fixtures/specs（与界面文案目录同一套「相对
    可执行文件」的定位习惯）。两种现场都要说得出话：那个目录不在时退出 1、读数点名那条路径并说明它就是
    不给 --spec-dir 时的缺省、输出目录里一份文件都不留；它在时这一次读的就是它（读数里
    "[INFO] spec dir: <那条路径>"）且产物非空。那个目录在、但它里面有一份坏规格时，读数由规格解析器给
    （文件:行: 记录: 问题，由 test_232 的拼错字段那条判），不在本组。本组不判规格写出的字节。重新立的
    条件：缺省目录的定位方式换了（比如改由环境变量或安装目录决定）。"""

    @classmethod
    def setUpClass(cls):
        cls.default = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "fixtures", "specs")
        cls.out = scratch("default-dir")
        cls.rc, cls.log = run_generate(cls.out)

    def test_the_run_never_invents_a_spec_dir_of_its_own(self):
        printed = self.log.replace(os.sep, "/")
        self.assertIn(self.default.replace(os.sep, "/"), printed,
                      "the reading does not name <exe dir>/fixtures/specs (%s):\n%s" % (self.default, self.log))

    def test_a_missing_default_spec_dir_is_named_and_leaves_nothing_behind(self):
        written = tree(self.out)
        if os.path.isdir(self.default):
            self.assertEqual(0, self.rc, "the default spec dir %s exists, yet the run came back red:\n%s"
                             % (self.default, self.log))
            self.assertIn("[INFO] spec dir: " + self.default.replace(os.sep, "/"), self.log.replace(os.sep, "/"),
                          "the run read another directory than the one beside the executable:\n%s" % self.log)
            self.assertTrue(written, "the run wrote not one file into " + self.out)
            print("[INFO] default spec dir present: %s -> rc=%d, %d file(s) written"
                  % (self.default, self.rc, len(written)))
            return
        self.assertEqual(1, self.rc, "the default spec dir is absent and the run came back green:\n%s" % self.log)
        self.assertEqual([], written,
                         "a run that could not find its spec dir still wrote files: " + ", ".join(written))
        print("[INFO] default spec dir absent: %s -> rc=%d, nothing written, the reading names it"
              % (self.default, self.rc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
