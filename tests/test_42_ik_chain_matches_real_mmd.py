#!/usr/bin/env python3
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

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
SAMPLE = os.path.join(oc.oracle_dir(), "single-leg-ik")
ORACLE_JSONL = os.path.join(SAMPLE, "oracle.jsonl")
PROVENANCE = os.path.join(SAMPLE, "provenance.json")
TMP = os.path.join(ROOT, "build", "test-tmp", "t42-ik-oracle-guard")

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


class MmdmTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest(
                "mmdm.exe is not there: %s (build it with: mise run build)" % MMDM)
        for path in (MODEL, MOTION):
            if not os.path.isfile(path):
                raise AssertionError(
                    "the committed sample is not there: %s -- it is not a 'local asset', it is a"
                    " fixture in the repository; missing it is **red**, not a skip (restore it with:"
                    " git checkout -- assets/fixtures)" % path)
        cls.oracle = load_rows(ORACLE_JSONL, u"the real MMD capture")
        cls.ours = cls.dump_ours()

    @classmethod
    def dump_ours(cls):
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        output = os.path.join(TMP, "ours.json")
        args = [MMDM, "dump_bones", "--model", MODEL, "--motion", MOTION,
                "--start", "0", "--end", str(LAST_FRAME), "--output", output, "--format", "json"]
        env = dict(os.environ)
        qt_bin = os.path.join(ROOT, ".dsh", "qt", "6.11.2", "msvc2022_64", "bin")
        if os.path.isdir(qt_bin):
            env["PATH"] = qt_bin + os.pathsep + env.get("PATH", "")
        proc = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
        with open(os.path.join(TMP, "dump_bones.log"), "w", encoding="utf-8", newline="") as handle:
            handle.write(" ".join(args) + "\n" + proc.stdout + proc.stderr)
        if proc.returncode != 0:
            raise AssertionError("dump_bones exited with %d (raw output: %s/dump_bones.log)"
                                 % (proc.returncode, TMP))
        return load_rows(output, u"our evaluation")

    def both(self, frame):
        for side, rows in ((u"the real MMD capture", self.oracle), (u"our evaluation", self.ours)):
            if frame not in rows:
                raise AssertionError("%s has no frame %d (this criterion needs that frame; a missing frame is"
                                 " not 'skip this frame')"
                                     % (side, frame))
            missing = [bone for bone in ALL_BONES if bone not in rows[frame]]
            if missing:
                raise AssertionError("frame %d of %s is missing bone %s (bone names are matched against the"
                                 " original PMX names; a missing one means the capture is not of this asset)"
                                     % (frame, side, missing))
        return self.oracle[frame], self.ours[frame]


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


class IkWindowTest(MmdmTestCase):
    def test_mmd_itself_reaches_in_the_window(self):
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            oracle, _ours = self.both(frame)
            value = reach(oracle)
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(
            worst, REACH_BOUND,
            u"real MMD does not reach the goal inside the window (worst %.9g @f%s > %.3g) -- so this is not"
            u" a stretch in which the goal really was solved, and the premise of every alignment"
            u" assertion below is gone" % (worst, worst_frame, REACH_BOUND))
        print("T42 oracle reach: MMD worst |left ankle - left foot IK| = %.9g @f%s" % (worst, worst_frame))

    def test_our_evaluator_reaches_in_the_window(self):
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            _oracle, ours = self.both(frame)
            value = reach(ours)
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(worst, REACH_BOUND,
                             u"we do not reach the goal inside the window (worst %.9g @f%s > %.3g)"
                             % (worst, worst_frame, REACH_BOUND))
        print("T42 ours reach: ours worst |left ankle - left foot IK| = %.9g @f%s" % (worst, worst_frame))

    def test_reaching_agrees_with_the_capture(self):
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            value = abs(reach(oracle) - reach(ours))
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(worst, REACH_AGREEMENT_BOUND,
                             u"the goal reach disagrees between the two sides (worst %.9g @f%s > %.3g)"
                             % (worst, worst_frame, REACH_AGREEMENT_BOUND))
        print("T42 reach agreement: worst |MMD - ours| = %.9g @f%s" % (worst, worst_frame))

    def test_knee_angle_matches_the_capture(self):
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            value = abs(knee_angle_deg(oracle) - knee_angle_deg(ours))
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(worst, KNEE_ANGLE_BOUND_DEG,
                             u"the knee interior angle does not match real MMD (worst %.6f deg @f%s > %.3g deg)"
                             % (worst, worst_frame, KNEE_ANGLE_BOUND_DEG))
        print("T42 knee: worst |dangle| = %.6f deg @f%s (MMD %.4f -> %.4f)"
              % (worst, worst_frame, knee_angle_deg(self.oracle[IK_WINDOW[0]]),
                 knee_angle_deg(self.oracle[IK_WINDOW[-1]])))

    def test_anchor_bones_are_identical(self):
        worst = 0.0
        worst_at = None
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            for bone in ANCHOR_BONES:
                value = distance(position(oracle[bone]), position(ours[bone]))
                if value > worst:
                    worst, worst_at = value, (frame, bone)
        self.assertLessEqual(worst, ANCHOR_BOUND,
                             u"the anchor bones do not match real MMD (worst %.9g @%s > %.3g): a difference in the anchor"
                             u" bones means it is **not** an IK problem, but that what went in (interpolation"
                             u" sampling / rest data) already differed"
                             % (worst, worst_at, ANCHOR_BOUND))
        print("T42 anchors: worst |dpos| = %.9g @%s (0 = bit-identical)" % (worst, worst_at))

    def test_chain_poses_are_within_the_measured_bound(self):
        worst = 0.0
        worst_at = None
        per_bone = {}
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            for bone in CHAIN_BONES:
                value = distance(position(oracle[bone]), position(ours[bone]))
                per_bone[bone] = max(per_bone.get(bone, 0.0), value)
                if value > worst:
                    worst, worst_at = value, (frame, bone)
        print("T42 chain: worst |dpos| = %.9g @%s | per bone %s"
              % (worst, worst_at, ", ".join("%s %.9g" % (b, per_bone[b]) for b in CHAIN_BONES)))
        self.assertLessEqual(worst, CHAIN_POS_BOUND,
                             u"the world positions of the chain links differ too much from real MMD (worst %.9g @%s > %.3g)"
                             % (worst, worst_at, CHAIN_POS_BOUND))


class KnownPollutedWindowTest(MmdmTestCase):
    def test_the_polluted_window_is_visibly_different(self):
        worst = 0.0
        worst_at = None
        for frame in POLLUTED_WINDOW:
            oracle, ours = self.both(frame)
            for bone in CHAIN_BONES:
                value = distance(position(oracle[bone]), position(ours[bone]))
                if value > worst:
                    worst, worst_at = value, (frame, bone)
        self.assertGreater(
            worst, TEETH_BOUND,
            u"on the polluted window the two sides **should** differ a lot (this measure has to be able to"
            u" see a difference), but measured only %.9g @%s <= %.3g -- then the 'alignment' in the IK"
            u" window could be empty (the measure itself has no teeth)"
            % (worst, worst_at, TEETH_BOUND))
        oracle, ours = self.both(0)
        self.assertGreater(abs(knee_angle_deg(oracle) - knee_angle_deg(ours)), 90.0,
                           u"frame 0: real MMD folds the leg onto the goal (interior angle %.3f deg) while we read"
                           u" frame 0 with IK off (interior angle %.3f deg) -- that difference is exactly"
                           u" the 'non-empty camera stretch => MMD cannot read the IK stretch after it' accounting"
                           % (knee_angle_deg(oracle), knee_angle_deg(ours)))
        print("T42 teeth: polluted window worst |dpos| = %.9g @%s (IK window bound is %.3g)"
              % (worst, worst_at, CHAIN_POS_BOUND))


class OracleLoaderIsNotVacuousTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="t42-oracle-")

    def tearDown(self):
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def write(self, text):
        path = os.path.join(self.tmp, "oracle.jsonl")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        return path

    def test_a_missing_capture_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(os.path.join(self.tmp, "nope.jsonl"), u"the real MMD capture")
        self.assertIn(u"is not there", str(caught.exception))

    def test_an_empty_capture_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(self.write(""), u"the real MMD capture")
        self.assertIn(u"spin empty", str(caught.exception))

    def test_a_short_matrix_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(self.write('{"frame":0,"bone":"x","idx":0,"m":[1,2,3]}\n'), u"the real MMD capture")
        self.assertIn(u"is not 16 numbers", str(caught.exception))

    def test_a_broken_line_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(self.write("not json\n"), u"the real MMD capture")
        self.assertIn(u"is not valid JSON", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
