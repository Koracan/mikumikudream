#!/usr/bin/env python3
"""第二轮（误咬表）：又删了 ingest 记录的行/帧/骨计数那条。记录的身份仍由 census、pin 与归因那条判。重新立的条件：记录的形状多出一格机器消费的事实。"""
import json
import math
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import oracle_common as oc  # noqa: E402
import test_22_clean_ik_truth_ingest as t28  # noqa: E402

import tmp_root

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t58")

SAMPLE = "t11-two-key-attribution"
DIR = os.path.join(ORACLE, SAMPLE)
ORACLE_JSONL_SHA256 = "2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2"
PROVENANCE_SHA256 = "1b28bc9bcded62c38355b9736917155280eab0d696f2fa0786a4bbd589560ed6"
COLLECTOR_SHA256 = "674749c841f1984a56523fce5d5b165e98a02557da6acdab4a9199dbc317aafb"
PMX_FIXTURE = "single-leg-ik.pmx"
VMD_FIXTURE = "two-key-attribution.vmd"
BONE = u"全ての親"
BONES_ALL = [0, 1, 2, 3, 4, 5]
FRAMES = (0, 30)
ROWS = 186

MAX_MID_ANGLE_DEG = 0.1
MAX_ROT_COMPONENT_DIFF = 1e-3
FLIPPED_MIN_ANGLE_DEG = 10.0

VMD_HEADER = 30 + 20
BONE_STRIDE = 111
BLOCK_OFFSET_IN_RECORD = 47
BLOCK_BYTES = 64
KEY_FRAMES = (0, 30)


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class IngestCensusTest(unittest.TestCase):
    def test_the_census_and_the_reader_gate_agree(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = t28.census_problems(ORACLE, status)
        self.assertEqual(problems, [], "the census disagrees:\n  " + "\n  ".join(problems))
        gate, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(gate, [], "the reader-side gate reported problems:\n  " + "\n  ".join(gate))
        self.assertGreater(checked, 0)
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        self.assertIn(SAMPLE, recorded, "this one of ticket 58 did not make it into collected_samples of status.json")
        self.assertEqual(recorded[SAMPLE]["samples"], ROWS)
        self.assertEqual(recorded[SAMPLE]["frames"], "0..30")
        self.assertEqual(recorded[SAMPLE]["sha256"], ORACLE_JSONL_SHA256)
        self.assertEqual(recorded[SAMPLE]["provenance_sha256"], PROVENANCE_SHA256)
        print("[CENSUS] bone level: %d files / %d samples; vertex level: %d times"
              % (len(status["collected_samples"]),
                 sum(entry["samples"] for entry in status["collected_samples"]),
                 len(status["collected_vertex_samples"])))

    def test_the_ingested_provenance_carries_no_ingest_block(self):
        provenance = oc.load_json(os.path.join(DIR, "provenance.json"))
        self.assertNotIn("ingest", provenance, "the ingest changed nothing => there must be no ingest block")
        print("[t58] %s: the ingested provenance carries no ingest block (the zero-edit ingest)" % SAMPLE)
