#!/usr/bin/env python3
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
import test_28_clean_ik_truth_ingest as t28  # noqa: E402

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t58")

SAMPLE = "t11-two-key-attribution"
DIR = os.path.join(ORACLE, SAMPLE)
ORACLE_JSONL_SHA256 = "2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2"
PROVENANCE_SHA256 = "ac64f0a10691e68881532207c5532fc598a3f87ee3f22998151d7ed6719394ad"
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


def by_frame(rows, bone=BONE):
    return {row["frame"]: row["m"] for row in rows if row["bone"] == bone}


def require_mmdm():
    if os.path.isfile(MMDM):
        return MMDM
    candidates = [MMDM, os.path.join(ROOT, "build", "mmdm.exe")]
    raise unittest.SkipTest(
        "mmdm.exe is not on this machine (it is a **regenerable** build product, not a dependency of the "
        "library), so this case did not run this time. Candidates looked at: %s. How to get it back: "
        "set MMDM_QT_ROOT=%%CD%%\\.dsh\\qt\\6.11.2\\msvc2022_64 && mise run build"
        % "; ".join("%s(%s)" % (path, "present" if os.path.isfile(path) else "absent") for path in candidates))


def run_dump(motion, tag):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "t58-%s.jsonl" % tag)
    proc = subprocess.run([require_mmdm(), "dump_bones", "--model", os.path.join(FIXTURES, PMX_FIXTURE),
                           "--motion", motion, "--start", str(FRAMES[0]), "--end", str(FRAMES[1]),
                           "--output", out],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=300)
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed (%s):\n%s\n%s" % (tag, proc.stdout, proc.stderr))
    return by_frame(load_rows(out))


def interpolate_blocks(blob, first, second):
    out = bytearray(blob)
    offset = VMD_HEADER
    count = struct.unpack_from("<i", out, offset)[0]
    offset += 4
    assert count == 2, "the bone-key count of two-key-attribution.vmd = %d, the file declares 2" % count
    starts = []
    for index in range(count):
        starts.append(offset + BLOCK_OFFSET_IN_RECORD)
        offset += BONE_STRIDE
    a = bytes(out[starts[first]:starts[first] + BLOCK_BYTES])
    b = bytes(out[starts[second]:starts[second] + BLOCK_BYTES])
    out[starts[first]:starts[first] + BLOCK_BYTES] = b
    out[starts[second]:starts[second] + BLOCK_BYTES] = a
    return bytes(out), starts


def rotation_matrix(m):
    return [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]


def angle_from_identity_deg(m):
    r = rotation_matrix(m)
    trace = r[0][0] + r[1][1] + r[2][2]
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


def geodesic_deg(a, b):
    ra, rb = rotation_matrix(a), rotation_matrix(b)
    relative = [[sum(ra[k][i] * rb[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    trace = relative[0][0] + relative[1][1] + relative[2][2]
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


def rot_component_diff(a, b):
    return max(abs(a[i] - b[i]) for i in (0, 1, 2, 4, 5, 6, 8, 9, 10))


def mid_frame_agreement(ours, mmd):
    worst = {"angle": 0.0, "angle_frame": None, "component": 0.0, "component_frame": None}
    for frame in range(1, 30):
        angle = geodesic_deg(ours[frame], mmd[frame])
        if angle > worst["angle"]:
            worst["angle"], worst["angle_frame"] = angle, frame
        component = rot_component_diff(ours[frame], mmd[frame])
        if component > worst["component"]:
            worst["component"], worst["component_frame"] = component, frame
    return worst


def criterion_holds(stats):
    return (stats["angle"] <= MAX_MID_ANGLE_DEG and stats["component"] <= MAX_ROT_COMPONENT_DIFF)


def print_table(mmd, orig, swapped):
    print("[t58] %4s | %10s %10s %10s | %10s %10s" %
          ("f", "MMD deg", "our deg", "swap deg", "MMD-our", "MMD-swap"))
    for frame in range(FRAMES[0], FRAMES[1] + 1):
        print("[t58] %4d | %10.4f %10.4f %10.4f | %10.4f %10.4f" %
              (frame, angle_from_identity_deg(mmd[frame]),
               angle_from_identity_deg(orig[frame]),
               angle_from_identity_deg(swapped[frame]),
               geodesic_deg(mmd[frame], orig[frame]),
               geodesic_deg(mmd[frame], swapped[frame])))


class IngestCensusTest(unittest.TestCase):
    def test_the_census_and_the_reader_gate_agree(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = t28.census_problems(ORACLE, status)
        self.assertEqual(problems, [], "the census disagrees:\n  " + "\n  ".join(problems))
        gate, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(gate, [], "the read-side threshold reported problems:\n  " + "\n  ".join(gate))
        self.assertGreater(checked, 0)
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        self.assertIn(SAMPLE, recorded, "this one of ticket 58 did not make it into collected_samples of status.json")
        self.assertEqual(recorded[SAMPLE]["samples"], ROWS)
        self.assertEqual(recorded[SAMPLE]["frames"], "0..30")
        self.assertEqual(recorded[SAMPLE]["sha256"], ORACLE_JSONL_SHA256)
        self.assertEqual(recorded[SAMPLE]["provenance_sha256"], PROVENANCE_SHA256)
        print("[CENSUS] bone-level: %d files / %d samples; vertex-level: %d runs"
              % (len(status["collected_samples"]),
                 sum(entry["samples"] for entry in status["collected_samples"]),
                 len(status["collected_vertex_samples"])))

    def test_the_ingested_bytes_are_pinned_and_the_shape_is_v2(self):
        oracle_path = os.path.join(DIR, "oracle.jsonl")
        provenance_path = os.path.join(DIR, "provenance.json")
        self.assertEqual(sha256_of(oracle_path), ORACLE_JSONL_SHA256)
        self.assertEqual(sha256_of(provenance_path), PROVENANCE_SHA256)
        provenance = oc.load_json(provenance_path)
        rows = load_rows(oracle_path)

        self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V2,
                         "this one of ticket 58 is /2; demoting it to /1 is reading the switch value as unknown")
        self.assertEqual(oc.check_provenance_schema(provenance, source=SAMPLE), [])
        self.assertEqual(oc.check_provenance_inputs(provenance, source=SAMPLE), [])
        self.assertEqual(oc.provenance_switches(provenance),
                         {"physics_enabled": True, "morph_weights": 0, "ik_tracks": "untouched"})
        self.assertIs(oc.provenance_physics_reset(provenance), False,
                      "this one records physics_reset=false (a boolean) -- it must not be passed off as null")
        self.assertEqual(oc.provenance_collector(provenance)["sha256"], COLLECTOR_SHA256)
        collector = os.path.join(ROOT, "scripts", "mmd_oracle_collect.py")
        if os.path.isfile(collector):
            self.assertNotEqual(sha256_of(collector), COLLECTOR_SHA256,
                                "the recorded collector_sha256 is a historical value (the bytes of that copy back then); it equalling the copy in this repository means somebody synced the record over -- that would rewrite the history of the provenance")
        self.assertIsNone(oc.provenance_vertex_stream(provenance),
                          "the configuration says vertices=none => there is no vertex stream (a legitimate no-such-stream, not unknown)")

        self.assertEqual(oc.check_provenance_pins(provenance, FIXTURES, source=SAMPLE), [])
        names = {os.path.basename(str(path).replace("\\", "/"))
                 for _, path, _ in oc.provenance_pins(provenance)}
        self.assertEqual(names, {PMX_FIXTURE, VMD_FIXTURE})
        self.assertTrue(provenance["collected"])
        self.assertTrue(provenance["manual_step"])
        self.assertIn("MikuMikuDance", provenance["mmd_version"])
        self.assertEqual(provenance["sample"], SAMPLE)
        self.assertEqual(provenance["samples"], ROWS)
        self.assertEqual(provenance["frames"], {"start": FRAMES[0], "end": FRAMES[1]})
        self.assertEqual(provenance["bones"], {"0": BONES_ALL})
        self.assertIn("3/7/11", provenance["matrix_layout"])

        self.assertEqual(len(rows), ROWS)
        self.assertEqual(sorted({row["frame"] for row in rows}), list(range(FRAMES[0], FRAMES[1] + 1)))
        self.assertEqual(sorted({row["idx"] for row in rows}), BONES_ALL)
        self.assertEqual(sorted({row["bone"] for row in rows}),
                         sorted([u"全ての親", u"左つま先", u"左ひざ", u"左足", u"左足首", u"左足ＩＫ"]))
        per_frame = {}
        worst_ortho = 0.0
        for row in rows:
            self.assertEqual(set(row), {"frame", "bone", "idx", "m"})
            self.assertEqual(len(row["m"]), 16)
            per_frame.setdefault(row["frame"], []).append(row["idx"])
            block = [row["m"][0], row["m"][1], row["m"][2], row["m"][4], row["m"][5], row["m"][6],
                     row["m"][8], row["m"][9], row["m"][10]]
            for i in range(3):
                worst_ortho = max(worst_ortho, abs(sum(block[3 * i + k] ** 2 for k in range(3)) - 1.0))
                for j in range(i + 1, 3):
                    worst_ortho = max(worst_ortho, abs(sum(block[3 * i + k] * block[3 * j + k]
                                                         for k in range(3))))
        self.assertLess(worst_ortho, 1e-5)
        for frame, indices in per_frame.items():
            self.assertEqual(len(indices), len(set(indices)), "the bone indices of frame %d are duplicated" % frame)
            self.assertEqual(sorted(indices), BONES_ALL, "the bones of frame %d are not the full set" % frame)
        print("[t58] ingested: %d samples / %d bones / frames %d..%d; provenance schema=%s; pin=%s"
              % (len(rows), len(BONES_ALL), FRAMES[0], FRAMES[1], oc.provenance_schema(provenance),
                 ", ".join(sorted(names))))

    def test_zero_edit_against_the_collected_site_when_present(self):
        site = os.path.join(ROOT, ".dsh", "ground", "collect", SAMPLE, "out")
        if not os.path.isdir(site):
            print("[INFO] the capture site is not on this machine (%s) => only the chain inside the repository "
                  "is reconciled (that is exactly the dependency the ingest removes)" % site)
            return
        for name, digest in (("oracle.jsonl", ORACLE_JSONL_SHA256),
                             ("provenance.json", PROVENANCE_SHA256)):
            with open(os.path.join(site, name), "rb") as handle:
                raw = handle.read()
            with open(os.path.join(DIR, name), "rb") as handle:
                ingested = handle.read()
            self.assertEqual(raw, ingested, "%s: the ingested copy and the capture site are not byte for byte the same" % name)
            self.assertEqual(hashing.sha256_bytes(raw), digest, name)
        provenance = oc.load_json(os.path.join(DIR, "provenance.json"))
        self.assertNotIn("ingest", provenance, "the ingest changed nothing => there must be no ingest block")
        print("[INFO] the capture site is present: oracle.jsonl / provenance.json are byte for byte the same; "
              "the provenance has no ingest block")


class AttributionWitnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mmd = by_frame(load_rows(os.path.join(DIR, "oracle.jsonl")))
        cls.orig = run_dump(os.path.join(FIXTURES, VMD_FIXTURE), "orig")
        with open(os.path.join(FIXTURES, VMD_FIXTURE), "rb") as handle:
            blob = handle.read()
        cls.original_sha = hashing.sha256_bytes(blob)
        swapped, starts = interpolate_blocks(blob, 0, 1)
        cls.swapped_sha = hashing.sha256_bytes(swapped)
        cls.swapped_bytes_diff = sum(1 for i in range(len(blob)) if blob[i] != swapped[i])
        cls.swapped_range = (starts[0], starts[1] + BLOCK_BYTES)
        os.makedirs(TMP, exist_ok=True)
        cls.swapped_path = os.path.join(TMP, "two-key-attribution-swapped.vmd")
        with open(cls.swapped_path, "wb") as handle:
            handle.write(swapped)
        cls.swapped = run_dump(cls.swapped_path, "swapped")

    def test_the_motion_is_the_fixture_we_think_it_is(self):
        with open(os.path.join(FIXTURES, VMD_FIXTURE), "rb") as handle:
            blob = handle.read()
        self.assertEqual(len(blob), 296)
        self.assertEqual(self.original_sha, "ff9d72d4c91324790cf72afd3bf802079323f97ba15853e7b14aeca94eef0334")
        self.assertNotEqual(self.swapped_sha, self.original_sha)
        self.assertEqual(self.swapped_bytes_diff, 80, "swapping the two blocks must move only 80 bytes (40 differing pairs)")
        self.assertEqual(os.path.getsize(self.swapped_path), 296)

    def test_the_inputs_are_consistent_at_the_two_keys(self):
        for frame in KEY_FRAMES:
            self.assertEqual(geodesic_deg(self.orig[frame], self.mmd[frame]), 0.0,
                             "the inputs of frame %d disagree => comparing the answers is not allowed" % frame)
            for index in (3, 7, 11):
                self.assertEqual(self.orig[frame][index], self.mmd[frame][index],
                                 "frame %d: its translation component %d disagrees" % (frame, index))
        print("[t58] input agreement: the world matrices of frames 0/30 are bit for bit the same "
              "(geodesic angle 0.000000000 deg)")

    def test_our_evaluation_matches_the_ingested_real_mmd(self):
        print_table(self.mmd, self.orig, self.swapped)
        stats = mid_frame_agreement(self.orig, self.mmd)
        print("[t58] frames 1..29, ours vs MMD: largest geodesic angle %.6f deg (frame %s); largest rotation "
              "component difference %.3e (frame %s)"
              % (stats["angle"], stats["angle_frame"], stats["component"], stats["component_frame"]))
        self.assertTrue(criterion_holds(stats),
                        "our attribution disagrees with the real MMD: the largest geodesic angle %.6f deg > "
                        "%.6f deg (the threshold comes from the measured 0.033669 deg)"
                        % (stats["angle"], MAX_MID_ANGLE_DEG))

    def test_swapping_the_two_blocks_turns_the_criterion_red(self):
        stats = mid_frame_agreement(self.swapped, self.mmd)
        print("[t58] counter-evidence (the 64-byte blocks of key 0 / key 30 swapped, only %d bytes move; "
              "sha %s -> %s):"
              % (self.swapped_bytes_diff, self.original_sha[:16], self.swapped_sha[:16]))
        print("[t58]   after the swap (the left key is the attributed one) vs MMD: largest geodesic angle %.6f deg "
              "(frame %s); largest rotation component difference %.3e (frame %s); smallest geodesic angle "
              "%.6f deg"
              % (stats["angle"], stats["angle_frame"], stats["component"], stats["component_frame"],
                 min(geodesic_deg(self.swapped[frame], self.mmd[frame])
                     for frame in range(1, 30))))
        print("[t58]   does the criterion (threshold %.4f deg / %.0e) still hold after the swap? %s"
              % (MAX_MID_ANGLE_DEG, MAX_ROT_COMPONENT_DIFF, criterion_holds(stats)))
        self.assertFalse(criterion_holds(stats),
                         "the criterion still holds after swapping the two blocks => it has no teeth (it cannot tell the attribution)")
        self.assertGreater(stats["angle"], FLIPPED_MIN_ANGLE_DEG,
                           "the difference from MMD after the swap (%.6f deg) does not exceed the threshold by far "
                           "=> this condition cannot tell the two attributions apart"
                           % stats["angle"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
