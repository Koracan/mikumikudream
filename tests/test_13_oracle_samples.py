#!/usr/bin/env python3
import json
import math
import os
import tempfile
import unittest

import oracle_common as oc

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()

SAMPLES = {
    "single-body-drop": ("92538a98353bcc119bb79ac42b73c4f164dcf7e5bda511f203cdaa66cb3ee8ed", 30, 3, 93),
    "single-joint-pendulum": ("d74b78d5af28d20b026c47171ae4842eda2fcdc396f84f12a75353587ade4455", 40, 4, 164),
    "single-leg-ik": ("885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2", 30, 6, 186),
    "chain-hang": ("3f348c18492fb9e67e3565c602ff24ac3d3cc39e2c81da8a29c7e6e57782487b", 60, 7, 427),
}

NOCAM_SAMPLES = {
    "ikon-nocam": "885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2",
    "ikoff-nocam": "c5fdeb2e5b4388f1cae48fa82782e168ef54f3c1d01ade8951625bb8498a490d",
}

APPEND_TRANSLATE_SAMPLES = {
    "append-translate": "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792",
}

T11_ATTRIBUTION_SAMPLES = {
    "t11-two-key-attribution": "2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2",
}


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class OracleSampleFilesTest(unittest.TestCase):
    def test_oracle_bytes_are_the_recorded_ones(self):
        for sample, (sha, end, bones, count) in SAMPLES.items():
            path = os.path.join(ORACLE, sample, "oracle.jsonl")
            self.assertTrue(os.path.exists(path), "the oracle file is missing: %s" % path)
            self.assertEqual(sha256_of(path), sha, "the bytes of %s do not match the record" % sample)
            rows = load_rows(path)
            self.assertEqual(len(rows), count, "the sample count of %s" % sample)
            frames = sorted({row["frame"] for row in rows})
            self.assertEqual(frames, list(range(end + 1)), "the frame numbers of %s must be 0..%d with no gaps" % (sample, end))
            self.assertEqual(len({row["bone"] for row in rows}), bones, "the bone count of %s" % sample)

    def test_every_provenance_pin_points_at_a_real_fixture_file(self):
        problems, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(problems, [], "no provenance pins a sample file that is in the repository:\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "not one provenance record was examined => this assertion is vacuous")
        paths = oc.iter_provenance_files(ORACLE)
        self.assertEqual(files, len(paths))
        counts = [(os.path.basename(os.path.dirname(p)), len(oc.provenance_pins(json.load(open(p, encoding="utf-8")))))
                  for p in paths]
        self.assertEqual(checked, sum(count for _, count in counts), "the number of examined records has to add up")
        thin = [name for name, count in counts if count < 2 and name != "synthetic"]
        self.assertEqual(thin, [], "these provenance records pin no model/motion at all (the oracle accounting missed them): %s" % thin)
        gate_problems = []
        for path in paths:
            provenance = oc.load_json(path)
            source = os.path.basename(os.path.dirname(path))
            for line in oc.diagnostics_for_provenance_gate(provenance, FIXTURES, source=source):
                print("[GATE] " + line)
            gate_problems += oc.check_provenance_inputs(provenance, source=source)
        self.assertEqual(gate_problems, [], "the input-accounting gate reported problems:\n  " + "\n  ".join(gate_problems))

    def test_a_tampered_provenance_sha256_is_caught(self):
        good, _, _ = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(good, [], "the positive control: the real file has to be clean")
        with tempfile.TemporaryDirectory() as tmp:
            for mode, hint in (("sha", "does not match"), ("missing", "has no"), ("truncated", "record incomplete")):
                root, _ = oc.make_tampered_oracle_root(os.path.join(tmp, mode), mode=mode)
                problems, _, _ = oc.check_all_provenances(root, FIXTURES)
                self.assertTrue(problems, "the %s mode was tampered with yet reported no problem => this counter-evidence is void" % mode)
                self.assertIn(hint, problems[0], "the problem message has to say what does not pass: %s" % problems[0])

    def test_a_grown_fixture_set_does_not_fail_this_check(self):
        baseline = oc.fixture_census(ORACLE, FIXTURES)
        base_checked = oc.check_all_provenances(ORACLE, FIXTURES)[1]
        print(oc.census_message(baseline))
        with tempfile.TemporaryDirectory() as tmp:
            grown = oc.make_grown_fixtures(os.path.join(tmp, "fixtures"), extra=12)
            census = oc.fixture_census(ORACLE, grown)
            problems, checked, _ = oc.check_all_provenances(ORACLE, grown)
            self.assertEqual(problems, [], "a grown sample set must not make the item-by-item assertions red: %s" % problems)
            self.assertEqual(census["samples_on_disk"], baseline["samples_on_disk"] + 24,
                             "the temporary sample root must have gained 12 samples (each a .pmx + .vmd)")
            self.assertGreaterEqual(len(census["without_provenance"]), 12,
                                    "the 12 new samples must not show up in any provenance")
            self.assertEqual(checked, base_checked, "the number of provenance records examined must be independent of the size of the sample set")

    def test_manifest_census_is_diagnostic_only(self):
        manifest_path = os.path.join(FIXTURES, "manifest.json")
        self.assertTrue(os.path.exists(manifest_path), "the sample manifest has to exist: %s" % manifest_path)
        manifest = json.load(open(manifest_path, encoding="utf-8"))
        self.assertIsInstance(manifest.get("fixtures"), list)
        self.assertGreater(len(manifest["fixtures"]), 0)
        census = oc.fixture_census(ORACLE, FIXTURES)
        print("manifest sha256 = %s (%d records)" % (census.get("manifest_sha256"), census.get("manifest_fixtures")))
        print("* This summary is **not** a judgement: it moves when the sample set grows, and that is "
              "**not** a failure (the oracle exists only for the samples already collected). *")
        for line in oc.diagnostics_for_other_provenances(ORACLE, FIXTURES):
            print("diagnostic (takes part in no assertion): " + line)

    def test_provenance_structure_of_the_four_skeleton_samples(self):
        for sample, (_, end, _, count) in SAMPLES.items():
            provenance = json.load(open(os.path.join(ORACLE, sample, "provenance.json"), encoding="utf-8"))
            self.assertIs(provenance["collected"], True)
            self.assertEqual(provenance["frames"], {"start": 0, "end": end})
            self.assertEqual(provenance["samples"], count)
            self.assertEqual(provenance["sample"], sample)
            self.assertIn("3/7/11", provenance["matrix_layout"])
            names = {os.path.basename(str(path).replace("\\", "/"))
                     for _, path, _ in oc.provenance_pins(provenance)}
            self.assertEqual(names, {sample + ".pmx", sample + ".vmd"}, "the provenance of %s pins the wrong files" % sample)

    def test_collected_flag_does_not_imply_a_default_oracle(self):
        status = json.load(open(os.path.join(ORACLE, "status.json"), encoding="utf-8"))
        self.assertIs(status["collected"], True)
        self.assertIs(status.get("default_oracle_missing"), True)
        self.assertFalse(os.path.exists(os.path.join(ORACLE, "oracle.jsonl")),
                         "assets/oracle/oracle.jsonl was created: third-party model assets must not enter the repository (ADR-0005)")
        recorded = {entry["sample"]: entry["sha256"] for entry in status["collected_samples"]}
        expected = {sample: item[0] for sample, item in SAMPLES.items()}
        expected.update(NOCAM_SAMPLES)
        expected.update(APPEND_TRANSLATE_SAMPLES)
        expected.update(T11_ATTRIBUTION_SAMPLES)
        self.assertEqual(recorded, expected)

    def test_matrices_are_well_formed_and_translation_is_at_3_7_11(self):
        for sample in SAMPLES:
            rows = load_rows(os.path.join(ORACLE, sample, "oracle.jsonl"))
            worst = 0.0
            for row in rows:
                self.assertEqual(len(row["m"]), 16)
                block = [row["m"][0], row["m"][1], row["m"][2],
                         row["m"][4], row["m"][5], row["m"][6],
                         row["m"][8], row["m"][9], row["m"][10]]
                for i in range(3):
                    worst = max(worst, abs(sum(block[3*i+k] ** 2 for k in range(3)) - 1.0))
                    for j in range(i + 1, 3):
                        worst = max(worst, abs(sum(block[3*i+k] * block[3*j+k] for k in range(3))))
            self.assertLess(worst, 1e-5, "the rotation block of %s is not orthogonal and normalised: %.2e" % (sample, worst))
        rows = load_rows(os.path.join(ORACLE, "single-leg-ik", "oracle.jsonl"))
        by = {(row["frame"], row["bone"]): row["m"] for row in rows}
        for child, parent, rest in (("左ひざ", "左足", 0.33), ("左足首", "左ひざ", 0.34),
                                    ("左つま先", "左足首", 0.1616)):
            worst = 0.0
            for frame in range(31):
                a, b = by[(frame, parent)], by[(frame, child)]
                worst = max(worst, abs(math.dist([a[3], a[7], a[11]], [b[3], b[7], b[11]]) - rest))
            self.assertLess(worst, 1e-3, "the cross-frame bone length of %s<-%s is not constant (the translation may not sit on 3/7/11)" % (child, parent))


if __name__ == "__main__":
    unittest.main()
