#!/usr/bin/env python3
import json
import os
import tempfile
import unittest

import oracle_common as oc

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()

RUNS = {
    "chain-hang-vertex-0": ("chain-hang", "indices", 2,
                            "668081e8411c87b5da38bf5c4381e4cac76dba39a0c49e9a35407db06b3c41b4"),
    "chain-hang-vertex-0-another": ("chain-hang", "indices", 2,
                                    "668081e8411c87b5da38bf5c4381e4cac76dba39a0c49e9a35407db06b3c41b4"),
    "chain-hang-vertex-1": ("chain-hang", "indices", 2,
                            "7f8be905ae09eb03891f5fb8f5b662567d3dc669d79e18c0b3e95be56a8aa93f"),
    "single-leg-ik-vertex-0": ("single-leg-ik", "indices", 2,
                               "6bffbd714ba9269a648a931c9eed163e85dfd1e0db686cdd7f779642405ce7cd"),
    "single-leg-ik-vertex-1": ("single-leg-ik", "indices", 2,
                               "bbf049c5248a73cadcfdcbaec2ce84c15578a2d99de3c0bda38dec8227a90655"),
    "single-leg-ik-vertex-full-0": ("single-leg-ik", "all", 24,
                                    "62098fd527ab7bbaed0fa423ab379556f19778fda1f916c221d0ac4c78ada6fe"),
    "single-leg-ik-vertex-full-1": ("single-leg-ik", "all", 24,
                                    "a2cccf13427e62fa3a4a53b5a43c97c107f032279fe7a75ba01d1b18e4dd461c"),
}

EXTRA_VERTEX_RUNS = {
    "sdef-skin": {"sample": "sdef-skin", "samples": 984, "mode": "all", "frames": "0..40",
                  "vertices_sha256": "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa",
                  "oracle_sha256": "67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0",
                  "provenance_sha256": "d7fd708509b5bb2130026e22830b6b11c3ea92edd4b7a3fedc22f76b9e30ea8f"},
}


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class VertexOracleSampleTest(unittest.TestCase):
    def test_bytes_match_status_and_provenance_pins_the_fixtures(self):
        status = json.load(open(os.path.join(ORACLE, "status.json"), encoding="utf-8"))
        recorded = {entry["run"]: entry for entry in status["collected_vertex_samples"]}
        self.assertEqual(set(recorded), set(RUNS) | set(EXTRA_VERTEX_RUNS),
                         "the vertex bookkeeping in status.json does not match the case table")
        for run, (sample, mode, samples, vertices_sha) in RUNS.items():
            directory = os.path.join(ORACLE, run)
            self.assertEqual(sha256_of(os.path.join(directory, "oracle.vertices.jsonl")), vertices_sha, run)
            self.assertEqual(recorded[run]["vertices_sha256"], vertices_sha)
            for name, key in (("oracle.jsonl", "oracle_sha256"), ("provenance.json", "provenance_sha256")):
                self.assertEqual(sha256_of(os.path.join(directory, name)), recorded[run][key], "%s/%s" % (run, name))
            provenance = json.load(open(os.path.join(directory, "provenance.json"), encoding="utf-8"))
            self.assertIs(provenance["collected"], True)
            self.assertEqual(provenance["sample"], sample)
            self.assertEqual(provenance["frames"], {"start": 0, "end": 0})
            self.assertEqual(provenance["vertices"]["mode"], mode)
            self.assertEqual(provenance["vertices"]["samples"], samples)
            self.assertEqual(provenance["vertices"]["file"], "oracle.vertices.jsonl")
        for run, want in EXTRA_VERTEX_RUNS.items():
            directory = os.path.join(ORACLE, run)
            for key in ("sample", "samples", "mode", "frames"):
                self.assertEqual(recorded[run][key], want[key], "%s: the status.json bookkeeping of %s differs" % (run, key))
            for key, filename in (("vertices_sha256", "oracle.vertices.jsonl"),
                                  ("oracle_sha256", "oracle.jsonl"),
                                  ("provenance_sha256", "provenance.json")):
                self.assertEqual(sha256_of(os.path.join(directory, filename)), want[key], "%s/%s" % (run, filename))
                self.assertEqual(recorded[run][key], want[key], "%s: the %s bookkeeping differs" % (run, key))
            rows = load_rows(os.path.join(directory, "oracle.vertices.jsonl"))
            self.assertEqual(len(rows), want["samples"], "%s: the vertex sample count does not match the bookkeeping" % run)
            self.assertEqual(sorted({row["frame"] for row in rows}), list(range(41)), "%s: the frame numbers must be 0..40" % run)
        problems, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(problems, [], "the provenance records do not pin the sample files in the repository:\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "not one provenance record was examined => this assertion is vacuous")
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        checked_runs = {os.path.basename(os.path.dirname(p)) for p in oc.iter_provenance_files(ORACLE)}
        self.assertTrue(set(RUNS) <= checked_runs, "the 7 vertex-level collections must also be among the provenance records examined")

    def test_a_tampered_provenance_sha256_is_caught(self):
        self.assertEqual(oc.check_all_provenances(ORACLE, FIXTURES)[0], [], "the positive control: the real file must be clean")
        with tempfile.TemporaryDirectory() as tmp:
            root, target = oc.make_tampered_oracle_root(os.path.join(tmp, "tampered"), mode="sha")
            provenance = json.load(open(target, encoding="utf-8"))
            self.assertTrue(oc.provenance_pins(provenance), "the temporary copy must have model/motion records")
            problems, _, _ = oc.check_all_provenances(root, FIXTURES)
            self.assertEqual(len(problems), 1, "changing one hex character must report exactly one problem: %s" % problems)
            self.assertIn("does not match", problems[0])


if __name__ == "__main__":
    unittest.main()
