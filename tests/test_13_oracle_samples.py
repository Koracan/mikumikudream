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

    def test_a_tampered_provenance_sha256_is_caught(self):
        good, _, _ = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(good, [], "the positive control: the real file has to be clean")
        with tempfile.TemporaryDirectory() as tmp:
            for mode, hint in (("sha", "does not match"), ("missing", "has no"), ("truncated", "record incomplete")):
                root, _ = oc.make_tampered_oracle_root(os.path.join(tmp, mode), mode=mode)
                problems, _, _ = oc.check_all_provenances(root, FIXTURES)
                self.assertTrue(problems, "the %s mode was tampered with yet reported no problem => this counter-evidence is void" % mode)
                self.assertIn(hint, problems[0], "the problem message has to say what does not pass: %s" % problems[0])


if __name__ == "__main__":
    unittest.main()
