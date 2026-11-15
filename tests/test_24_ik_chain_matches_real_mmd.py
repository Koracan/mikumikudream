#!/usr/bin/env python3
"""票 14：删了「空采集」「断行采集」两条——四条 loader 反证是同一件坏事（坏采集要被具名拒绝），留了缺采集与短矩阵两条。重新立的条件：loader 多出一种只有旧的一条能点名的坏法。
票 15b 削过：缺采集那条里「is not there」这句判词（抛出 AssertionError 那一半留着）。重新立的条件：loader 的拒绝带一格机读的 code。"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import oracle_common as oc  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
SAMPLE = os.path.join(oc.oracle_dir(), "single-leg-ik")
ORACLE_JSONL = os.path.join(SAMPLE, "oracle.jsonl")
PROVENANCE = os.path.join(SAMPLE, "provenance.json")
TMP = tmp_root.tmp_dir("t42-ik-oracle-guard")

LAST_FRAME = 30
IK_WINDOW = tuple(range(15, 30))
POLLUTED_WINDOW = tuple(range(0, 15)) + (30,)

IK_BONE = u"左足ＩＫ"
HIP, KNEE, ANKLE = u"左足", u"左ひざ", u"左足首"
ANCHOR_BONES = (u"全ての親", u"左足")
CHAIN_BONES = (u"左足", u"左ひざ", u"左足首", u"左つま先")
ALL_BONES = (u"全ての親", u"左足", u"左ひざ", u"左足首", u"左つま先", u"左足ＩＫ")

KNEE_ANGLE_BOUND_DEG = 0.05
REACH_BOUND = 2.0e-04
REACH_AGREEMENT_BOUND = 1.5e-04
ANCHOR_BOUND = 1.0e-06
CHAIN_POS_BOUND = 6.0e-03
TEETH_BOUND = 0.1


def load_rows(path, label):
    if not os.path.isfile(path):
        raise AssertionError(
            "%s is not there: %s (the committed oracle capture; missing it means the repository is"
            " broken, **not** 'this machine has no ground truth'. Restore it with:"
            " git checkout -- %s)" % (label, path, os.path.relpath(SAMPLE, ROOT)))
    rows = {}
    samples = 0
    with open(path, "r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError as exc:
                raise AssertionError("line %d of %s is not valid JSON: %s" % (number, path, exc))
            matrix = record.get("m")
            if not isinstance(matrix, list) or len(matrix) != 16:
                raise AssertionError("the m of line %d of %s is not 16 numbers: %r" % (number, path, matrix))
            rows.setdefault(record["frame"], {})[record["bone"]] = matrix
            samples += 1
    if samples == 0:
        raise AssertionError("%s has not a single sample line -- the criterion would **spin empty**"
                             " (an empty file is not 'no ground truth', it is broken)" % path)
    return rows


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def delta(a, b):
    return tuple(x - y for x, y in zip(a, b))


def norm(vector):
    return math.sqrt(sum(x * x for x in vector))


def distance(a, b):
    return norm(delta(a, b))


def knee_angle_deg(pose):
    thigh = delta(position(pose[KNEE]), position(pose[HIP]))
    shin = delta(position(pose[ANKLE]), position(pose[KNEE]))
    cosine = sum(x * y for x, y in zip(thigh, shin)) / (norm(thigh) * norm(shin))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def reach(pose):
    return distance(position(pose[ANKLE]), position(pose[IK_BONE]))


class CaptureIntegrityTest(unittest.TestCase):
    def test_the_capture_pins_the_very_bytes_we_feed_the_evaluator(self):
        for path in (PROVENANCE, ORACLE_JSONL):
            if not os.path.isfile(path):
                raise AssertionError("the committed oracle bookkeeping/sample is not there: %s"
                                 " (missing it = red, not a skip)" % path)
        provenance = oc.load_json(PROVENANCE)
        problems = oc.check_provenance_pins(provenance, fixtures_root=FIXTURES,
                                            source=os.path.relpath(PROVENANCE, ROOT))
        self.assertEqual(problems, [], "the input bookkeeping of the provenance does not match: %s" % problems)
        problems = oc.check_provenance_schema(provenance, source=os.path.relpath(PROVENANCE, ROOT))
        self.assertEqual(problems, [], "the shape of the provenance is not recognised: %s" % problems)
        pinned = {os.path.basename(str(path).replace("\\", "/"))
                  for _k, path, _s in oc.provenance_pins(provenance)}
        self.assertEqual(pinned, {"single-leg-ik.pmx", "single-leg-ik.vmd"},
                         "this capture does not pin those two bytes of the leg-chain sample: %s" % sorted(pinned))

    def test_the_ik_switch_is_recorded_as_unknown_not_as_on(self):
        provenance = oc.load_json(PROVENANCE)
        self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V1,
                         "this one is the historical bookkeeping of /1; if it is ever promoted, this criterion and the UNKNOWN assertion below have to be looked at again")
        switches = oc.provenance_switches(provenance)
        self.assertIs(switches["ik_tracks"], oc.UNKNOWN,
                      "ik_tracks must be UNKNOWN (it was not recorded); getting %r means the reader treated the"
                      " absence as a value"
                      % (switches["ik_tracks"],))


if __name__ == "__main__":
    unittest.main()
