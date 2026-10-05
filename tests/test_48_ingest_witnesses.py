#!/usr/bin/env python3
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

import ground_truth as gt  # noqa: E402
import oracle_common as oc
import test_28_clean_ik_truth_ingest as t28  # noqa: E402

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t48_ingest_witnesses")

INGESTED = {
    "append-translate": {
        "what": "移動付与（平移付与）的真值：付与親 的动画平移 × 付与率（子1 +9.0 / 子2 +4.5 / 対照 0）",
        "files": {
            "oracle.jsonl": "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792",
            "provenance.json": "5a48108224bb0e49cfceaec52ea0c6b5a75b002b86885d089850d969ed0e4fc0",
        },
        "rows_file": "oracle.jsonl", "rows": 155, "frames": (0, 30),
        "bones": ("全ての親", "付与親", "移動付与子1", "移動付与子2", "対照"),
        "source": ("collect", "append-translate", "out"),
    },
    "sdef-skin": {
        "what": "SDEF 与 BDEF2 的逐帧差（顶点级）：|v21-v22| 的 41 帧真值",
        "files": {
            "oracle.jsonl": "67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0",
            "oracle.vertices.jsonl": "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa",
            "provenance.json": "8d801e7b005fab0cdee39fce589a580c8597d135708f2417b8857293877fbdf7",
        },
        "rows_file": "oracle.vertices.jsonl", "rows": 984, "frames": (0, 40),
        "bones": ("全ての親", "腕元", "肘"),
        "source": ("collect", "sdef-skin", "out"),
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


def collected_dir(*relparts):
    return gt.expected_path(*relparts)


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

    def test_a_wrong_census_is_caught(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        self.assertEqual(t28.census_problems(ORACLE, status), [], "the positive control: the real file must be clean")

        def with_new_sample_changed(**changes):
            copy = json.loads(json.dumps(status))
            for entry in copy["collected_samples"]:
                if entry["sample"] == "append-translate":
                    entry.update(changes)
            return copy

        info = INGESTED["append-translate"]
        cases = [
            ("sample count +1", with_new_sample_changed(samples=156)),
            ("frames changed", with_new_sample_changed(frames="0..31")),
            ("one digit of the oracle sha256 flipped", with_new_sample_changed(sha256="0" + info["files"]["oracle.jsonl"][1:])),
            ("one digit of the provenance sha256 flipped",
             with_new_sample_changed(provenance_sha256="0" + info["files"]["provenance.json"][1:])),
            ("one record missing (bone level)", {**status, "collected_samples": [entry for entry in status["collected_samples"]
                                                              if entry["sample"] != "append-translate"]}),
            ("one record missing (vertex level)", {**status, "collected_vertex_samples": [
                entry for entry in status["collected_vertex_samples"] if entry["run"] != "sdef-skin"]}),
        ]
        for label, broken in cases:
            self.assertTrue(t28.census_problems(ORACLE, broken),
                            "%s was changed yet reported no problem => this counter-evidence is void" % label)

        with tempfile.TemporaryDirectory() as tmp:
            extra = os.path.join(tmp, "figment-sample")
            os.makedirs(extra)
            for name in ("oracle.jsonl", "provenance.json"):
                shutil.copyfile(os.path.join(ORACLE, "append-translate", name), os.path.join(extra, name))
            self.assertTrue(any("figment-sample" in problem for problem in t28.census_problems(tmp, status)),
                            "an extra directory that is not on the books reported no problem")

    def test_the_sample_count_is_the_line_count_and_the_frames_are_self_consistent(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        vertex = {entry["run"]: entry for entry in status["collected_vertex_samples"]}
        for name, info in INGESTED.items():
            directory = os.path.join(ORACLE, name)
            provenance = oc.load_json(os.path.join(directory, "provenance.json"))
            oracle_rows = load_rows(os.path.join(directory, "oracle.jsonl"))
            self.assertEqual(provenance["sample"], name, name)
            self.assertEqual(len(oracle_rows), provenance["samples"], "the samples of %s disagrees with the line count" % name)
            self.assertEqual(len(oracle_rows), 123 if name == "sdef-skin" else 155, name)
            self.assertEqual(sorted({row["bone"] for row in oracle_rows}), sorted(info["bones"]), name)
            self.assertEqual(sorted({row["frame"] for row in oracle_rows}),
                             list(range(info["frames"][0], info["frames"][1] + 1)), "the frame numbers of %s must be contiguous" % name)
            per_frame = {}
            for row in oracle_rows:
                self.assertEqual(set(row), {"frame", "bone", "idx", "m"}, name)
                self.assertEqual(len(row["m"]), 16, name)
                per_frame.setdefault(row["frame"], []).append(row["idx"])
            for frame, indices in per_frame.items():
                self.assertEqual(len(indices), len(set(indices)), "bone index repeated on frame %d of %s" % (frame, name))
            worst = 0.0
            for row in oracle_rows:
                block = [row["m"][0], row["m"][1], row["m"][2], row["m"][4], row["m"][5], row["m"][6],
                         row["m"][8], row["m"][9], row["m"][10]]
                for i in range(3):
                    worst = max(worst, abs(sum(block[3 * i + k] ** 2 for k in range(3)) - 1.0))
                    for j in range(i + 1, 3):
                        worst = max(worst, abs(sum(block[3 * i + k] * block[3 * j + k] for k in range(3))))
            self.assertLess(worst, 1e-5, "the rotation block of %s is not orthogonal and normalised: %.2e" % (name, worst))
            if name == "append-translate":
                self.assertEqual(recorded[name]["samples"], len(oracle_rows))
                self.assertEqual(recorded[name]["frames"], "0..30")
                self.assertEqual(provenance["frames"], {"start": 0, "end": 30})
                self.assertEqual(provenance["bones"], {"0": [0, 1, 2, 3, 4]})
            else:
                vertices = load_rows(os.path.join(directory, "oracle.vertices.jsonl"))
                self.assertEqual(len(vertices), info["rows"], "the vertex sample count of sdef-skin")
                self.assertEqual(len(vertices), provenance["vertices"]["samples"])
                self.assertEqual(len(vertices), vertex[name]["samples"])
                self.assertEqual(sorted({row["frame"] for row in vertices}), list(range(41)))
                self.assertEqual(sorted({row["vertex"] for row in vertices}), list(range(24)))
                self.assertEqual({row["buffer"] for row in vertices}, {0})
                for row in vertices:
                    self.assertEqual(set(row), {"frame", "buffer", "vertex", "p"})
                    self.assertEqual(len(row["p"]), 3)
                grouped = {}
                for row in vertices:
                    grouped.setdefault(row["frame"], []).append(row["vertex"])
                for frame, indices in grouped.items():
                    self.assertEqual(sorted(indices), list(range(24)), "the vertices of frame %d are not complete" % frame)


class IngestShapeTest(unittest.TestCase):
    def test_both_are_v1_without_switches_or_vertex_stream(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry.get("provenance_sha256") for entry in status["collected_samples"]}
        recorded.update({entry["run"]: entry.get("provenance_sha256")
                         for entry in status["collected_vertex_samples"]})
        for name in INGESTED:
            provenance = oc.load_json(os.path.join(ORACLE, name, "provenance.json"))
            self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V1,
                             "%s is the oracle record: it must not be silently bumped to a newer version" % name)
            self.assertNotIn("switches", provenance, name)
            self.assertNotIn("vertex_stream", provenance, name)
            for key, value in oc.provenance_switches(provenance).items():
                self.assertIs(value, oc.UNKNOWN, "the %s of %s has to be judged **unknown**; None must not stand in for it" % (name, key))
                self.assertIsNot(value, None, name)
            self.assertIs(oc.provenance_vertex_stream(provenance), oc.UNKNOWN,
                          "%s is /1: the vertex-stream fact is **unknown** (that file never recorded it), not 'there is no vertex stream'" % name)
            self.assertEqual(oc.check_provenance_schema(provenance, source=name), [])
            self.assertEqual(oc.check_provenance_inputs(provenance, source=name), [])
            self.assertEqual(sha256_of(os.path.join(ORACLE, name, "provenance.json")),
                             INGESTED[name]["files"]["provenance.json"], name)
            self.assertEqual(recorded[name], INGESTED[name]["files"]["provenance.json"], name)
            self.assertEqual(oc.check_provenance_pins(provenance, FIXTURES, source=name), [], name)
            names = {os.path.basename(str(path).replace("\\", "/")) for _, path, _ in oc.provenance_pins(provenance)}
            self.assertEqual(names, {name + ".pmx", name + ".vmd"}, "the pin of %s points at the wrong sample" % name)

    def test_a_v2_upgrade_of_a_v1_file_is_caught(self):
        for name in INGESTED:
            provenance = oc.load_json(os.path.join(ORACLE, name, "provenance.json"))
            self.assertEqual(oc.check_provenance_schema(provenance, source=name), [], "the positive control must be clean")
            upgraded = json.loads(json.dumps(provenance))
            upgraded["schema"] = oc.PROVENANCE_SCHEMA_V2
            problems = oc.check_provenance_schema(upgraded, source=name + "(升版)")
            self.assertTrue(problems, "promoting /1 to /2 reported no problem => nobody keeps this discipline")
            self.assertIn("switches", " ".join(problems))


class IngestZeroEditTest(unittest.TestCase):
    def test_the_ingested_files_are_byte_for_byte_the_collected_ones(self):
        for name, info in INGESTED.items():
            source = collected_dir(*info["source"])
            if not os.path.isdir(source):
                print("[INFO] the collection site of %s is not on this machine (%s) => only the chain inside "
                      "the repository is reconciled (that is exactly the dependency the ingest removes)"
                      % (name, source))
                continue
            for file, digest in sorted(info["files"].items()):
                ingested = os.path.join(ORACLE, name, file)
                raw_source = os.path.join(source, file)
                self.assertTrue(os.path.isfile(raw_source), raw_source)
                with open(raw_source, "rb") as handle:
                    source_bytes = handle.read()
                with open(ingested, "rb") as handle:
                    ingested_bytes = handle.read()
                self.assertEqual(source_bytes, ingested_bytes,
                                 "%s: the ingested %s is not byte for byte the collection-site one" % (name, file))
                self.assertEqual(hashing.sha256_bytes(source_bytes), digest, "the record of %s/%s" % (name, file))
            self.assertEqual(sha256_of(os.path.join(source, "provenance.json")),
                             info["files"]["provenance.json"],
                             "%s: the reconcilable form of **zero change** = the two provenance sha256 are equal" % name)
            print("[INFO] %s: the collection site is present, %d files are byte for byte identical "
                  "(the provenance sha256 match too => zero change)"
                  % (name, len(info["files"])))

    def test_the_ingested_provenance_has_no_ingest_block(self):
        for name in INGESTED:
            provenance = oc.load_json(os.path.join(ORACLE, name, "provenance.json"))
            self.assertNotIn("ingest", provenance,
                             "%s: the ingest is a **zero change** (the paths and sha256 matched to begin with) => there must be no ingest block" % name)
            self.assertFalse(any(key.startswith("ingest") for key in provenance), name)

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
        self.assertIn("camera-only", text)
        self.assertFalse(os.path.exists(rewrite), "a refusal must leave no artifact: %s" % rewrite)
        print("[REFUSE] %s: rc=%d and it names camera-only (no artifact)" % (os.path.basename(victim), process.returncode))

    def test_the_readme_records_author_date_tool_size_and_sha256(self):
        readme_path = os.path.join(AUTHORED, "README.md")
        self.assertTrue(os.path.isfile(readme_path), readme_path)
        with open(readme_path, "r", encoding="utf-8") as handle:
            readme = handle.read()
        for needle in (AUTHORED_AUTHOR, AUTHORED_DATE, AUTHORED_TOOL):
            self.assertIn(needle, readme, "the README is missing %r" % needle)
        for name, want in AUTHORED_CAMERA.items():
            with open(os.path.join(AUTHORED, name), "rb") as handle:
                blob = handle.read()
            self.assertEqual(len(blob), want["bytes"], name)
            self.assertEqual(hashing.sha256_bytes(blob), want["sha256"], name)
            self.assertIn(want["sha256"], readme, "the sha256 of %s is not written into the README" % name)
            self.assertIn("| **%d** |" % want["bytes"], readme, "the byte count of %s is not written into the README" % name)
        self.assertIn("assets/fixtures", readme)
        self.assertIn("test_02_fixtures", readme)

    def test_a_flipped_authored_byte_makes_the_pin_red(self):
        for name, want in AUTHORED_CAMERA.items():
            with open(os.path.join(AUTHORED, name), "rb") as handle:
                blob = bytearray(handle.read())
            self.assertEqual(hashing.sha256_bytes(bytes(blob)), want["sha256"], "the positive control")
            content_byte = VMD_HEADER + 12 + 8
            self.assertLess(content_byte, len(blob), name)
            blob[content_byte] ^= 0x01
            self.assertNotEqual(hashing.sha256_bytes(bytes(blob)), want["sha256"],
                                "%s: one digit of the sha256 was flipped yet it did not change => this pin is void" % name)
            grafted = bytearray(blob)
            struct.pack_into("<i", grafted, VMD_HEADER, 1)
            grafted[VMD_HEADER + 4:VMD_HEADER + 4] = b"\x00" * BONE_STRIDE
            walked = vmd_sections(bytes(grafted))
            self.assertEqual(walked["end"], len(grafted), "after grafting on, the walk must still land exactly on EOF (this graft is well-formed)")
            self.assertEqual(walked["bones"], 1, "the grafted bone section was not recognised => the section walk is empty")
            self.assertEqual(walked["cameras"], len(want["camera_keys"]),
                             "%s: the camera section must still be recognised after the graft" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
