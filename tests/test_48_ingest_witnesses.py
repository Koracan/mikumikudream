#!/usr/bin/env python3
"""票 19：删了 7 条（自造 census 字典的反证、行数与帧号的深挖、/1 schema 与升版那对、零改动的 ingest 块、README 的措辞与字节表、内存里改一个字节的反证）：字节已由 sha256 与 census 两向钉住，深挖与措辞是副本；红路径改记在票 19 的注入表（翻转一份真 provenance 的那个字节）。重新立的条件：oracle 语料开始从打包之外的另一条路进树。"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import oracle_common as oc
import test_28_clean_ik_truth_ingest as t28  # noqa: E402

import tmp_root

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t48-ingest-witnesses")

INGESTED = {
    "append-translate": {
        "what": "移動付与（平移付与）的真值：付与親 的动画平移 × 付与率（子1 +9.0 / 子2 +4.5 / 対照 0）",
        "files": {
            "oracle.jsonl": "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792",
            "provenance.json": "4facb4f7494fcdd9d569449d715e0b8eab449b9a35b987173bd1941fb2cd7343",
        },
        "rows_file": "oracle.jsonl", "rows": 155, "frames": (0, 30),
        "bones": ("全ての親", "付与親", "移動付与子1", "移動付与子2", "対照"),
    },
    "sdef-skin": {
        "what": "SDEF 与 BDEF2 的逐帧差（顶点级）：|v21-v22| 的 41 帧真值",
        "files": {
            "oracle.jsonl": "67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0",
            "oracle.vertices.jsonl": "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa",
            "provenance.json": "d7fd708509b5bb2130026e22830b6b11c3ea92edd4b7a3fedc22f76b9e30ea8f",
        },
        "rows_file": "oracle.vertices.jsonl", "rows": 984, "frames": (0, 40),
        "bones": ("全ての親", "腕元", "肘"),
    },
}

BONE_SAMPLES_NOW = 8
BONE_SAMPLE_ROWS_NOW = 1583
VERTEX_RUNS_NOW = 8

AUTHORED_CAMERA = {
    "cam-authored.vmd": {
        "bytes": 416, "sha256": "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063",
        "camera_keys": (0, 15, 7, 26, 30),
        "all_groups_default": True,
    },
    "cam-authored-2.vmd": {
        "bytes": 233, "sha256": "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55",
        "camera_keys": (0, 20),
        "all_groups_default": False,
    },
}
AUTHORED_AUTHOR = "Koracan"
AUTHORED_DATE = "2026-09-28"
AUTHORED_TOOL = "MikuMikuDance v9.32 x64"
MODEL_NAME_FIELD = "カメラ・照明".encode("cp932") + b"\x00" + b"on Data"

VMD_HEADER = 30 + 20
BONE_STRIDE, MORPH_STRIDE, CAMERA_STRIDE = 111, 23, 61
LIGHT_STRIDE, SELF_SHADOW_STRIDE, IK_STRIDE, IK_ENABLE_STRIDE = 28, 9, 9, 21
DEFAULT_CAMERA_GROUP = bytes([0x14, 0x6B, 0x14, 0x6B])


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def require_mmdm():
    if os.path.isfile(MMDM):
        return MMDM
    candidates = [MMDM, os.path.join(ROOT, "build", "mmdm.exe")]
    raise unittest.SkipTest(
        "mmdm.exe is not on this machine (it is a **regenerable** build artifact, not a library dependency) "
        "=> this case did not run this time. Candidates looked for: %s. Fetch-back command: "
        "set MMDM_QT_ROOT=%%CD%%\\.dsh\\qt\\6.11.2\\msvc2022_64 && mise run build"
        % "; ".join("%s(%s)" % (path, "present" if os.path.isfile(path) else "absent") for path in candidates))


def run_mmdm(*args):
    process = subprocess.run([require_mmdm()] + [str(a) for a in args],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
    return process


def vmd_sections(blob):
    offset = VMD_HEADER

    def u32():
        nonlocal offset
        value = struct.unpack_from("<i", blob, offset)[0]
        offset += 4
        return value

    bones = u32()
    offset += bones * BONE_STRIDE
    morphs = u32()
    offset += morphs * MORPH_STRIDE
    camera_count = u32()
    cameras = []
    for _ in range(camera_count):
        cameras.append(blob[offset:offset + CAMERA_STRIDE])
        offset += CAMERA_STRIDE
    lights = u32()
    offset += lights * LIGHT_STRIDE
    self_shadows = u32()
    offset += self_shadows * SELF_SHADOW_STRIDE
    ik_count = u32()
    ik_entries = 0
    for _ in range(ik_count):
        entries = struct.unpack_from("<i", blob, offset + 5)[0]
        offset += IK_STRIDE + entries * IK_ENABLE_STRIDE
        ik_entries += entries
    return {"bones": bones, "morphs": morphs, "cameras": camera_count, "camera_records": cameras,
            "lights": lights, "self_shadows": self_shadows, "ik": ik_count,
            "ik_entries": ik_entries, "end": offset}

class IngestCensusTest(unittest.TestCase):
    def test_the_census_matches_the_directory_and_the_bytes(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = t28.census_problems(ORACLE, status)
        self.assertEqual(problems, [], "the census does not match:\n  " + "\n  ".join(problems))
        bone = status["collected_samples"]
        vertex = status["collected_vertex_samples"]
        print("[CENSUS] bone-level %d files / %d samples; vertex-level %d runs; %d directories actually on the books"
              % (len(bone), sum(entry["samples"] for entry in bone), len(vertex),
                 len(oc.iter_provenance_files(ORACLE))))
        self.assertEqual(len(bone), BONE_SAMPLES_NOW, "the bone-level count changed: say why first, then change this")
        self.assertEqual(sum(entry["samples"] for entry in bone), BONE_SAMPLE_ROWS_NOW)
        self.assertEqual(len(vertex), VERTEX_RUNS_NOW, "the vertex-level count changed: say why first, then change this")
        self.assertIn("append-translate", {entry["sample"] for entry in bone})
        self.assertIn("sdef-skin", {entry["run"] for entry in vertex})
        for name in INGESTED:
            self.assertTrue(os.path.isfile(os.path.join(ORACLE, name, "provenance.json")), name)


class IngestZeroEditTest(unittest.TestCase):
    def test_a_flipped_provenance_byte_makes_the_census_red(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "oracle")
            shutil.copytree(ORACLE, root)
            self.assertEqual(t28.census_problems(root, status), [], "precondition: the root copied byte for byte must be clean")
            for name in INGESTED:
                target = os.path.join(root, name, "provenance.json")
                with open(target, "rb") as handle:
                    blob = bytearray(handle.read())
                blob[len(blob) // 2] ^= 0x01
                with open(target, "wb") as handle:
                    handle.write(blob)
                problems = t28.census_problems(root, status)
                self.assertTrue(problems, "%s: one digit was flipped yet it did not go red => this pin is void" % name)
                self.assertIn("disagrees with the bookkeeping", " ".join(problems), name)
                with open(target, "rb") as handle:
                    blob = bytearray(handle.read())
                blob[len(blob) // 2] ^= 0x01
                with open(target, "wb") as handle:
                    handle.write(blob)
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = oc.make_tampered_oracle_root(
                tmp, source=os.path.join(ORACLE, "append-translate", "provenance.json"))
            problems, _, _ = oc.check_all_provenances(root, FIXTURES)
            self.assertTrue(problems, "the read-side threshold did not catch the modified pin")
            self.assertIn("does not match", " ".join(problems))


class AuthoredCameraWitnessTest(unittest.TestCase):
    def test_every_byte_is_accounted_for_by_an_independent_section_walk(self):
        for name, want in AUTHORED_CAMERA.items():
            path = os.path.join(AUTHORED, name)
            self.assertTrue(os.path.isfile(path), path)
            with open(path, "rb") as handle:
                blob = handle.read()
            self.assertEqual(len(blob), want["bytes"], "the byte count of %s" % name)
            self.assertEqual(hashing.sha256_bytes(blob), want["sha256"], "the sha256 of %s" % name)
            self.assertEqual(blob[:30], b"Vocaloid Motion Data 0002" + b"\x00" * 5, name)
            self.assertEqual(blob[30:50], MODEL_NAME_FIELD, "the model name field of %s" % name)
            walked = vmd_sections(blob)
            self.assertEqual(walked["end"], len(blob),
                             "%s: the section walk did not land exactly on EOF (some section's count/width does not add up)" % name)
            self.assertEqual(walked["bones"], 0, "%s grew a bone section => it is no longer camera-only" % name)
            self.assertEqual(walked["morphs"], 0, name)
            self.assertEqual(walked["ik"], 0, name)
            self.assertEqual(walked["ik_entries"], 0, name)
            self.assertEqual(walked["lights"], 1, name)
            self.assertEqual(walked["self_shadows"], 1, name)
            frames = tuple(struct.unpack_from("<I", raw, 0)[0] for raw in walked["camera_records"])
            self.assertEqual(frames, want["camera_keys"], "the camera key frame numbers of %s (**the order in the file**)" % name)
            groups = [raw[32:56][4 * i:4 * i + 4] for raw in walked["camera_records"] for i in range(6)]
            if want["all_groups_default"]:
                self.assertEqual(set(groups), {DEFAULT_CAMERA_GROUP},
                                 "the 6 interpolation groups of %s must all be MMD's default 14 6b 14 6b" % name)
            else:
                self.assertEqual(walked["camera_records"][1][32:36], bytes([0x00, 0x7F, 0x7F, 0x00]), name)
                self.assertEqual(groups[6], bytes([0x00, 0x7F, 0x7F, 0x00]), name)
                self.assertEqual(set(groups[7:]), {DEFAULT_CAMERA_GROUP}, "apart from the X at frame 20 everything must be default")
            print("[WALK] %s: all %d bytes accounted for; 0 bone / 0 morph / 0 IK / %d camera / %d light / %d self-shadow"
                  % (name, len(blob), walked["cameras"], walked["lights"], walked["self_shadows"]))

    def test_our_reader_calls_them_camera_only_and_rewrites_them_byte_for_byte(self):
        work = os.path.join(WORK, "authored")
        os.makedirs(work, exist_ok=True)
        for name in AUTHORED_CAMERA:
            path = os.path.join(AUTHORED, name)
            rewrite = os.path.join(work, name + ".rewrite.vmd")
            process = run_mmdm("camera_dump", "--motion", path, "--output", os.path.join(work, name + ".jsonl"),
                               "--format", "json", "--rewrite", rewrite)
            text = (process.stdout or "") + (process.stderr or "")
            self.assertEqual(process.returncode, 0, "our own reader cannot read this witness:\n" + text)
            for needle in ("1 light", "1 self shadow", "0 IK", "0 bone", "0 morph"):
                self.assertIn(needle, text, "%s: the reader's section-by-section self-report is missing %r\n%s" % (name, needle, text))
            self.assertTrue(os.path.isfile(rewrite), rewrite)
            with open(path, "rb") as handle:
                original = handle.read()
            with open(rewrite, "rb") as handle:
                again = handle.read()
            self.assertEqual(again, original, "%s: read->write has to be byte for byte identical (carried through as is)" % name)
            print("[READER] %s: rc=0; self-report 1 light / 1 self shadow / 0 IK / 0 bone / 0 morph; "
                  "read->write of %d bytes is byte for byte identical" % (name, len(original)))

    def test_our_reader_refuses_a_motion_that_carries_bone_keys(self):
        victim = os.path.join(FIXTURES, "single-leg-ik.vmd")
        work = os.path.join(WORK, "refusal")
        os.makedirs(work, exist_ok=True)
        rewrite = os.path.join(work, "refused.rewrite.vmd")
        process = run_mmdm("camera_dump", "--motion", victim, "--output", os.path.join(work, "refused.jsonl"),
                           "--format", "json", "--rewrite", rewrite)
        text = (process.stdout or "") + (process.stderr or "")
        self.assertNotEqual(process.returncode, 0, "a motion carrying bone keys was let through => the 'camera-only' criterion is empty:\n" + text)
        self.assertIn("holds nothing but camera keys", text,
                      "the refusal has to say why the motion is out of scope (a camera action holds "
                      "nothing but camera keys)")
        self.assertFalse(os.path.exists(rewrite), "a refusal must leave no artifact: %s" % rewrite)
        print("[REFUSE] %s: rc=%d and it names the reason (no artifact)" % (os.path.basename(victim), process.returncode))

if __name__ == "__main__":
    unittest.main(verbosity=2)
