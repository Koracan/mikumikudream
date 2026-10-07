#!/usr/bin/env python3
import json
import math
import os
import shutil
import tempfile
import unittest

import ground_truth as gt  # noqa: E402
import oracle_common as oc
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

TOOLS = os.path.join(os.path.dirname(HERE), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()

CLEAN_IK = {
    "ikon-nocam": {
        "what": "0 相机键 + IK 段**全 on**",
        "motion_fixture": "ik-toggle-on-nocam.vmd",
        "motion_sha256": "996e163ece356f12e553fe6303ce300c3ac7fd267ae63328a1dda7c3270b3a5c",
        "provenance_sha256": "4add9d93eddb08f6d43b7bbf00db9ca6ab28724cfbd50d837b73dfdeec1c07af",
        "source_provenance_sha256": "8a3a724d706eecce2b56ec2f6b54293e4bf2224cbd14c7a3a5edddcff30cf2f8",
        "source_motion_basename": "ikon-nocam.vmd",
        "collected_at": "2026-09-28T03:40:00Z",
    },
    "ikoff-nocam": {
        "what": "0 相机键 + IK 段**全 off**（与上一份只差 3 个 IK 位）",
        "motion_fixture": "ik-toggle-off-nocam.vmd",
        "motion_sha256": "aabae791aaf44fdc0e8ef2e80a8670988ac76c6f7ac801a3872ecda81707d4ea",
        "provenance_sha256": "9af0c333a5763348a1d4c3882be52f042a382a63070200f1c6b202c0df2e1168",
        "source_provenance_sha256": "ef1339979b7e6e668a6dc17e301c25247715b8e33714a8c0e8b781ae382eb6ed",
        "source_motion_basename": "ikoff-nocam.vmd",
        "collected_at": "2026-09-28T03:35:26Z",
    },
}

BONE_SAMPLES_AFTER_T58 = 8
BONE_SAMPLE_ROWS_AFTER_T58 = 1583
FRAMES = "0..30"
BONES_DECLARED = [0, 1, 2, 3, 4, 5]
BONE_NAMES = ("全ての親", "左つま先", "左ひざ", "左足", "左足首", "左足ＩＫ")
IKON_KNEE_MAX_DISPLACEMENT = 0.611087566
LEG_CHAIN_BONES = ("左ひざ", "左足首", "左つま先")


def sha256_of_bytes(blob):
    return hashing.sha256_bytes(blob)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def positions_by_bone(rows):
    out = {}
    for row in rows:
        out.setdefault(row["bone"], {})[row["frame"]] = (row["m"][3], row["m"][7], row["m"][11])
    return out


def max_displacement(points):
    base = points[min(points)]
    return max(math.dist(points[frame], base) for frame in points)


def reconstruct_source_provenance(provenance):
    ingest = provenance.get("ingest") or {}
    restored = json.loads(json.dumps(provenance, ensure_ascii=False))
    restored.pop("ingest", None)
    restored["motion"]["path"] = ingest.get("motion_path_as_collected")
    return (json.dumps(restored, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def census_problems(oracle_root, status):
    problems = []
    bone = status.get("collected_samples") or []
    vertex = status.get("collected_vertex_samples") or []
    recorded = {entry.get("sample") for entry in bone} | {entry.get("run") for entry in vertex}
    recorded.add("synthetic")
    on_disk = {os.path.basename(os.path.dirname(path)) for path in oc.iter_provenance_files(oracle_root)}
    for name in sorted(on_disk - recorded):
        problems.append("the directory holds a provenance.json for %s but status.json does not record it" % name)
    for name in sorted(recorded - on_disk):
        problems.append("status.json records %s but there is no %s/provenance.json in the directory" % (name, name))

    for entry in bone:
        name = entry.get("sample")
        directory = os.path.join(oracle_root, str(name))
        jsonl = os.path.join(directory, "oracle.jsonl")
        if not os.path.isfile(jsonl):
            problems.append("%s: status.json records oracle.jsonl but the file is not there (%s)" % (name, jsonl))
            continue
        if oc.sha256_of(jsonl) != entry.get("sha256"):
            problems.append("%s: the actual sha256 of oracle.jsonl disagrees with the bookkeeping" % name)
        rows = load_rows(jsonl)
        if len(rows) != entry.get("samples"):
            problems.append("%s: the bookkeeping says samples=%r but %d rows were actually parsed" % (name, entry.get("samples"), len(rows)))
        frames = sorted({row["frame"] for row in rows})
        actual = "%d..%d" % (frames[0], frames[-1]) if frames else "<空>"
        if actual != entry.get("frames"):
            problems.append("%s: the bookkeeping says frames=%r but the actual frame numbers are %s" % (name, entry.get("frames"), actual))
        provenance_sha = entry.get("provenance_sha256")
        if provenance_sha:
            path = os.path.join(directory, "provenance.json")
            if not os.path.isfile(path) or oc.sha256_of(path) != provenance_sha:
                problems.append("%s: the sha256 of provenance.json disagrees with the bookkeeping (did someone edit this historical bookkeeping?)" % name)

    for entry in vertex:
        run = entry.get("run")
        for key, filename in (("vertices_sha256", "oracle.vertices.jsonl"),
                              ("oracle_sha256", "oracle.jsonl"),
                              ("provenance_sha256", "provenance.json")):
            expected = entry.get(key)
            if not expected:
                continue
            path = os.path.join(oracle_root, str(run), filename)
            if not os.path.isfile(path) or oc.sha256_of(path) != expected:
                problems.append("%s: the %s of %s disagrees with the bookkeeping" % (run, filename, key))
    return problems


def ground_out_dir(run):
    try:
        return os.path.dirname(gt.require("collect2", run, "out", "oracle.jsonl"))
    except gt.GroundTruthUnavailable:
        return None


class CleanIkTruthCensusTest(unittest.TestCase):
    def test_the_two_new_samples_are_recorded_and_pass_the_reader_gate(self):
        problems, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(problems, [], "the read-side gate reported problems:\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "not one provenance record was examined => this assertion is vacuous")
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        checked_dirs = {os.path.basename(os.path.dirname(path)) for path in oc.iter_provenance_files(ORACLE)}
        self.assertTrue(set(CLEAN_IK) <= checked_dirs, "the two of ticket 28 must be among the provenance records examined")

    def test_the_census_matches_the_directory_and_the_bytes(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = census_problems(ORACLE, status)
        self.assertEqual(problems, [], "the census disagrees:\n  " + "\n  ".join(problems))
        bone = status["collected_samples"]
        print("[CENSUS] bone-level: %d files, %d samples in total; vertex-level: %d times; actual bookkeeping directories: %d"
              % (len(bone), sum(entry["samples"] for entry in bone),
                 len(status["collected_vertex_samples"]), len(oc.iter_provenance_files(ORACLE))))
        self.assertEqual(len(bone), BONE_SAMPLES_AFTER_T58, "the bone-level count changed: say why first, then change this")
        self.assertEqual(sum(entry["samples"] for entry in bone), BONE_SAMPLE_ROWS_AFTER_T58)
        for run in CLEAN_IK:
            self.assertIn(run, {entry["sample"] for entry in bone}, "ticket 28's %s did not make it into status.json" % run)

    def test_a_wrong_census_is_caught(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        self.assertEqual(census_problems(ORACLE, status), [], "the positive control: the real file must be clean")

        def with_ikoff_entry_changed(**changes):
            copy = json.loads(json.dumps(status))
            for entry in copy["collected_samples"]:
                if entry["sample"] == "ikoff-nocam":
                    entry.update(changes)
            return copy

        def without_ikoff():
            copy = json.loads(json.dumps(status))
            copy["collected_samples"] = [entry for entry in copy["collected_samples"]
                                         if entry["sample"] != "ikoff-nocam"]
            return copy

        info = CLEAN_IK["ikoff-nocam"]
        cases = [
            ("样本数 +1", with_ikoff_entry_changed(samples=187), ORACLE),
            ("frames 改掉", with_ikoff_entry_changed(frames="0..31"), ORACLE),
            ("oracle sha256 翻一位", with_ikoff_entry_changed(sha256="0" + info["motion_sha256"][1:]), ORACLE),
            ("provenance sha256 翻一位",
             with_ikoff_entry_changed(provenance_sha256="0" + info["provenance_sha256"][1:]), ORACLE),
            ("少记一条", without_ikoff(), ORACLE),
        ]
        for label, broken, root in cases:
            problems = census_problems(root, broken)
            self.assertTrue(problems, "%s changed yet reported no problem => this counter-proof is worthless" % label)

        with tempfile.TemporaryDirectory() as tmp:
            extra = os.path.join(tmp, "figment-nocam")
            os.makedirs(extra)
            for name in ("oracle.jsonl", "provenance.json"):
                shutil.copyfile(os.path.join(ORACLE, "ikon-nocam", name), os.path.join(extra, name))
            problems = census_problems(tmp, status)
            self.assertTrue(any("figment-nocam" in problem for problem in problems),
                            "an extra unaccounted directory appeared yet no problem was reported: %s" % problems)

    def test_the_sample_count_is_the_line_count_and_the_frames_are_self_consistent(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        for run in CLEAN_IK:
            directory = os.path.join(ORACLE, run)
            rows = load_rows(os.path.join(directory, "oracle.jsonl"))
            provenance = oc.load_json(os.path.join(directory, "provenance.json"))
            self.assertEqual(len(rows), 186, "the row count of %s" % run)
            self.assertEqual(len(rows), provenance["samples"], "the samples of %s claim a count that disagrees with the rows" % run)
            self.assertEqual(len(rows), recorded[run]["samples"], "the status bookkeeping of %s disagrees with the rows" % run)
            self.assertEqual(provenance["frames"], {"start": 0, "end": 30}, run)
            self.assertEqual(recorded[run]["frames"], FRAMES, run)
            self.assertEqual(provenance["bones"], {"0": BONES_DECLARED}, run)
            self.assertEqual(sorted({row["bone"] for row in rows}), sorted(BONE_NAMES), run)
            self.assertEqual(sorted({row["idx"] for row in rows}), BONES_DECLARED, run)
            per_frame = {}
            for row in rows:
                self.assertEqual(set(row), {"frame", "bone", "idx", "m"}, run)
                self.assertEqual(len(row["m"]), 16, run)
                per_frame.setdefault(row["frame"], []).append(row["idx"])
            self.assertEqual(sorted(per_frame), list(range(31)), "the frame numbers of %s must be the continuous range 0..30" % run)
            for frame, indices in per_frame.items():
                self.assertEqual(sorted(indices), BONES_DECLARED,
                                 "the bone indices of frame %d in %s are not exactly one per bone" % (frame, run))
            worst = 0.0
            for row in rows:
                block = [row["m"][0], row["m"][1], row["m"][2],
                         row["m"][4], row["m"][5], row["m"][6],
                         row["m"][8], row["m"][9], row["m"][10]]
                for i in range(3):
                    worst = max(worst, abs(sum(block[3 * i + k] ** 2 for k in range(3)) - 1.0))
                    for j in range(i + 1, 3):
                        worst = max(worst, abs(sum(block[3 * i + k] * block[3 * j + k] for k in range(3))))
            self.assertLess(worst, 1e-5, "the rotation block of %s is not orthonormal: %.2e" % (run, worst))


class CleanIkTruthShapeTest(unittest.TestCase):
    def test_both_are_v1_without_switches_or_vertex_stream(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        for run, info in CLEAN_IK.items():
            provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
            self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V1,
                             "%s is historical bookkeeping: it must not be silently bumped to a new version" % run)
            self.assertNotIn("switches", provenance, run)
            self.assertNotIn("vertex_stream", provenance, run)
            for key, value in oc.provenance_switches(provenance).items():
                self.assertIs(value, oc.UNKNOWN, "the %s of %s must be judged as **unknown**, None must not impersonate it" % (run, key))
                self.assertIsNot(value, None, run)
            self.assertIs(oc.provenance_vertex_stream(provenance), oc.UNKNOWN,
                          "%s is a bone-level collection: the vertex stream fact is **unknown** (that file never recorded it), not 'there is no vertex stream'" % run)
            self.assertEqual(oc.check_provenance_schema(provenance, source=run), [])
            self.assertEqual(oc.check_provenance_inputs(provenance, source=run), [])
            self.assertEqual(oc.sha256_of(os.path.join(ORACLE, run, "provenance.json")),
                             info["provenance_sha256"], run)
            self.assertEqual(recorded[run]["provenance_sha256"], info["provenance_sha256"], run)

    def test_a_v2_upgrade_of_a_v1_file_is_caught(self):
        provenance = oc.load_json(os.path.join(ORACLE, "ikon-nocam", "provenance.json"))
        self.assertEqual(oc.check_provenance_schema(provenance, source="ikon-nocam"), [], "the positive control must be clean")
        upgraded = json.loads(json.dumps(provenance))
        upgraded["schema"] = oc.PROVENANCE_SCHEMA_V2
        problems = oc.check_provenance_schema(upgraded, source="ikon-nocam(升版)")
        self.assertTrue(problems, "promoting /1 to /2 reported no problem => nobody keeps this discipline")
        self.assertIn("switches", " ".join(problems))


class CleanIkTruthPinTest(unittest.TestCase):
    def test_the_recorded_motion_is_the_fixture_byte_for_byte(self):
        for run, info in CLEAN_IK.items():
            provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
            basename = os.path.basename(str(provenance["motion"]["path"]).replace("\\", "/"))
            self.assertEqual(basename, info["motion_fixture"],
                             "the motion.path of %s must point at the basename of the sample model in the repo" % run)
            fixture = os.path.join(FIXTURES, basename)
            self.assertTrue(os.path.isfile(fixture), fixture)
            self.assertEqual(oc.sha256_of(fixture), info["motion_sha256"], run)
            self.assertEqual(provenance["motion"]["sha256"], info["motion_sha256"],
                             "the motion.sha256 of %s must be bit-identical to the repo sample model (same bytes in both places => the same value)" % run)
            self.assertEqual(oc.check_provenance_pins(provenance, FIXTURES, source=run), [], run)
            collected = provenance["ingest"]["motion_path_as_collected"]
            self.assertEqual(os.path.basename(str(collected).replace("\\", "/")),
                             info["source_motion_basename"], run)

    def test_one_flipped_fixture_byte_makes_the_pin_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            grown = os.path.join(tmp, "fixtures")
            os.makedirs(grown)
            for name in os.listdir(FIXTURES):
                source = os.path.join(FIXTURES, name)
                if os.path.isfile(source):
                    shutil.copyfile(source, os.path.join(grown, name))
            for run, info in CLEAN_IK.items():
                provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
                self.assertEqual(oc.check_provenance_pins(provenance, grown, source=run), [],
                                 "precondition: the sample root copied byte for byte must be clean")
                target = os.path.join(grown, info["motion_fixture"])
                with open(target, "rb") as handle:
                    blob = bytearray(handle.read())
                blob[20] ^= 0x01
                with open(target, "wb") as handle:
                    handle.write(blob)
                problems = oc.check_provenance_pins(provenance, grown, source=run)
                self.assertTrue(problems, "%s: the sample model had a bit flipped yet it did not turn red => this pin is worthless" % run)
                self.assertIn("does not match", " ".join(problems), run)


class CleanIkTruthIngestEditTest(unittest.TestCase):
    def test_the_ingested_provenance_is_the_source_with_one_field_changed(self):
        for run, info in CLEAN_IK.items():
            path = os.path.join(ORACLE, run, "provenance.json")
            provenance = oc.load_json(path)
            ingest = provenance["ingest"]
            self.assertEqual(ingest["source_provenance_sha256"], info["source_provenance_sha256"], run)
            reconstructed = reconstruct_source_provenance(provenance)
            self.assertEqual(sha256_of_bytes(reconstructed), info["source_provenance_sha256"],
                             "%s: after putting motion.path back and dropping the ingest block it must be byte-for-byte equal to the one captured back then" % run)
            with open(path, "rb") as handle:
                self.assertNotEqual(handle.read(), reconstructed,
                                    "the committed copy has the same shape as the source => the only-one-thing-was-changed line is worthless (was nothing changed at all?)")
            self.assertIn("collect2/%s" % run, ingest["ingested_from"], run)
            self.assertIn("ik-toggle-", ingest["motion_path_rewritten_to_basename"], run)
            self.assertEqual(ingest["ticket"], "28", run)

    def test_a_silent_edit_anywhere_else_breaks_the_reconstruction(self):
        provenance = oc.load_json(os.path.join(ORACLE, "ikoff-nocam", "provenance.json"))
        source_sha = CLEAN_IK["ikoff-nocam"]["source_provenance_sha256"]
        self.assertEqual(sha256_of_bytes(reconstruct_source_provenance(provenance)), source_sha,
                         "the positive control has to add up")
        tampered = json.loads(json.dumps(provenance))
        tampered["samples"] = 187
        self.assertNotEqual(sha256_of_bytes(reconstruct_source_provenance(tampered)), source_sha,
                            "samples was quietly changed and it still reduces back to the source bytes => this check is worthless")

    def test_when_the_ground_site_is_here_the_ingested_bytes_equal_it(self):
        for run, info in CLEAN_IK.items():
            source = ground_out_dir(run)
            if source is None:
                print("[INFO] .dsh/ground/collect2/%s/out is not on this machine => only the in-repo chain is cross-checked"
                      "(this is exactly the dependency the archiving removes)" % run)
                continue
            with open(os.path.join(source, "oracle.jsonl"), "rb") as handle:
                source_jsonl = handle.read()
            with open(os.path.join(ORACLE, run, "oracle.jsonl"), "rb") as handle:
                ingested_jsonl = handle.read()
            self.assertEqual(source_jsonl, ingested_jsonl,
                             "%s: the archived oracle.jsonl is not byte-for-byte identical to the capture site" % run)
            with open(os.path.join(source, "provenance.json"), "rb") as handle:
                source_provenance = handle.read()
            self.assertEqual(sha256_of_bytes(source_provenance), info["source_provenance_sha256"], run)
            provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
            self.assertEqual(reconstruct_source_provenance(provenance), source_provenance,
                             "%s: the restored bytes must be byte-for-byte identical to the one at the capture site" % run)
            collected_motion = provenance["ingest"]["motion_path_as_collected"]
            with open(collected_motion, "rb") as handle:
                ground_motion = handle.read()
            with open(os.path.join(FIXTURES, info["motion_fixture"]), "rb") as handle:
                self.assertEqual(handle.read(), ground_motion,
                                 "%s: the repo sample model is not byte-for-byte identical to the one fed to MMD at capture time" % run)
            print("[INFO] %s: the capture site is present; oracle.jsonl / source provenance / motion bytes are all cross-checked byte-for-byte" % run)


class CleanIkTruthSemanticsTest(unittest.TestCase):
    def test_ik_off_leaves_the_leg_positions_bit_identical(self):
        rows = load_rows(os.path.join(ORACLE, "ikoff-nocam", "oracle.jsonl"))
        points = positions_by_bone(rows)
        for bone in LEG_CHAIN_BONES:
            self.assertEqual(len(set(points[bone].values())), 1,
                             "%s of ikoff-nocam moved => did MMD not read the IK-off track?" % bone)
            self.assertEqual(max_displacement(points[bone]), 0.0, bone)
        mutated = positions_by_bone(json.loads(json.dumps(rows)))
        x, y, z = mutated["左ひざ"][15]
        mutated["左ひざ"][15] = (x, y + 0.001, z)
        self.assertEqual(len(set(mutated["左ひざ"].values())), 2,
                         "one frame was changed and the identity did not break => this assertion is worthless")

    def test_ik_on_moves_the_knee(self):
        rows = load_rows(os.path.join(ORACLE, "ikon-nocam", "oracle.jsonl"))
        points = positions_by_bone(rows)
        self.assertEqual(len(set(points["左ひざ"].values())), 31, "the 31 frames must have a different position on every frame")
        self.assertAlmostEqual(max_displacement(points["左ひざ"]), IKON_KNEE_MAX_DISPLACEMENT, places=6)
        self.assertEqual(len(set(points["左足"].values())), 1)
        self.assertEqual(max_displacement(points["左足"]), 0.0)
        self.assertEqual(len(set(points["左足ＩＫ"].values())), 31)
        off_rows = load_rows(os.path.join(ORACLE, "ikoff-nocam", "oracle.jsonl"))
        self.assertEqual(len(set(positions_by_bone(off_rows)["左足ＩＫ"].values())), 31)
        base = points["左ひざ"][min(points["左ひざ"])]
        argmax = max(points["左ひざ"], key=lambda frame: math.dist(points["左ひざ"][frame], base))
        mutated = positions_by_bone(json.loads(json.dumps(rows)))
        x, y, z = mutated["左ひざ"][argmax]
        mutated["左ひざ"][argmax] = (x, y + 0.01, z)
        self.assertNotAlmostEqual(max_displacement(mutated["左ひざ"]), IKON_KNEE_MAX_DISPLACEMENT, places=6,
                                  msg="moving the peak frame by 0.01 still gives the same maximum displacement => this assertion is worthless")


if __name__ == "__main__":
    unittest.main(verbosity=2)
