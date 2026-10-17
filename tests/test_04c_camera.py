#!/usr/bin/env python3
import json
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

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t04c-camera")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
CAM_AUTHORED_SHA = "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063"
CAM_AUTHORED_2_SHA = "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55"


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product in the repository is not there: %s -- it ships with the repo (assets/mmd-authored/, "
            "committed by ticket 48 and read from here by the consumers since ticket 52, no longer from "
            ".dsh/ground/collect2/). Missing = this tree is incomplete => **red** (not a skip: there is no "
            "machine-never-collected-it case)." % path)
    return path

CAMERA_STRIDE = 61
CAMERA_INTERP_OFFSET = 32
CAMERA_PROJECTION_OFFSET = 60

MMD_DEFAULT_GROUP = bytes((20, 107, 20, 107))

FOV_VERTICAL_30 = 1.0 / 0.2679491924311227
FOV_PROJECTION_30_ASPECT_16_9 = (
    FOV_VERTICAL_30 / (16.0 / 9.0), 0.0, 0.0, 0.0,
    0.0, FOV_VERTICAL_30, 0.0, 0.0,
    0.0, 0.0, 500.0 / (500.0 - 1.25), -(1.25 * 500.0) / (500.0 - 1.25),
    0.0, 0.0, 1.0, 0.0)


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def jvec(record, key):
    return record[key]


def parse_jsonl(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def vmd_layout(data):
    assert data[:25] == b"Vocaloid Motion Data 0002", "not a VMD v2"
    off = 30
    model_name = data[off:off + 20]
    off += 20
    bone_count = struct.unpack_from("<i", data, off)[0]
    off += 4
    bone_off = off
    off += bone_count * 111
    morph_count = struct.unpack_from("<i", data, off)[0]
    off += 4
    morph_off = off
    off += morph_count * 23
    camera_count = struct.unpack_from("<i", data, off)[0]
    off += 4
    camera_off = off
    off += camera_count * CAMERA_STRIDE
    tail = data[off:]
    return {"model_name": model_name, "bone_count": bone_count, "bone_off": bone_off,
            "morph_count": morph_count, "morph_off": morph_off,
            "camera_count": camera_count, "camera_off": camera_off, "tail": tail}


def camera_records(data):
    layout = vmd_layout(data)
    records = [data[layout["camera_off"] + i * CAMERA_STRIDE:
                    layout["camera_off"] + (i + 1) * CAMERA_STRIDE]
               for i in range(layout["camera_count"])]
    frames = [struct.unpack_from("<I", record, 0)[0] for record in records]
    return records, frames


def camera_interp_blocks(data):
    layout = vmd_layout(data)
    return [data[layout["camera_off"] + i * CAMERA_STRIDE + CAMERA_INTERP_OFFSET:
                 layout["camera_off"] + i * CAMERA_STRIDE + CAMERA_INTERP_OFFSET + 24]
            for i in range(layout["camera_count"])]


def require_mmdm():
    if not os.path.isfile(MMDM):
        raise unittest.SkipTest("there is no build/mmdm.exe (run mise run build first)")


def work_file(name):
    os.makedirs(WORK, exist_ok=True)
    return os.path.join(WORK, name)


def patch_projection_bytes(source, target, frames=None, value=1):
    data = bytearray(read_bytes(source))
    layout = vmd_layout(data)
    for i in range(layout["camera_count"]):
        offset = layout["camera_off"] + i * CAMERA_STRIDE
        frame = struct.unpack_from("<I", data, offset)[0]
        if frames is None or frame in frames:
            data[offset + CAMERA_PROJECTION_OFFSET] = value
    with open(target, "wb") as handle:
        handle.write(bytes(data))
    return target


def patch_first_camera_frame(source, target, frame):
    data = bytearray(read_bytes(source))
    layout = vmd_layout(data)
    struct.pack_into("<I", data, layout["camera_off"], frame)
    with open(target, "wb") as handle:
        handle.write(bytes(data))
    return target


class CameraDumpRoundTripTest(unittest.TestCase):
    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_our_camera_only_fixture_round_trips_the_whole_file_byte_for_byte(self):
        source = os.path.join(FIXTURES, "camera-only.vmd")
        out = work_file("camera-only.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("camera-only.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(read_bytes(out), read_bytes(source),
                         "read -> write has to be byte-for-byte identical (the camera section holds a 24-byte interpolation block; the other sections hold 0 entries anyway)")
        self.assertNotIn("rewrite_camera_section_not_identity", proc.stdout + proc.stderr,
                         "rewriting an identity file must not be refused\n" + proc.stdout + proc.stderr)

    def test_real_mmd_camera_section_round_trips_byte_for_byte(self):
        source = mmd_authored(*CAM_AUTHORED_2_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_2_SHA,
                         "the external product was modified: confirm first that it is still that MMD v9.32 product")
        out = work_file("cam-authored-2.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("cam2.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source_bytes, out_bytes = read_bytes(source), read_bytes(out)
        source_records, source_frames = camera_records(source_bytes)
        out_records, out_frames = camera_records(out_bytes)
        self.assertEqual(source_frames, out_frames)
        self.assertEqual(source_records, out_records, "every 61-byte record of the camera section has to be byte-for-byte identical")
        source_blocks, out_blocks = camera_interp_blocks(source_bytes), camera_interp_blocks(out_bytes)
        self.assertEqual(source_blocks, out_blocks, "the 24-byte interpolation block has to be byte-for-byte identical")
        for block in source_blocks:
            self.assertEqual(len(block), 24)
        source_layout, out_layout = vmd_layout(source_bytes), vmd_layout(out_bytes)
        self.assertEqual((source_layout["bone_count"], source_layout["morph_count"]),
                         (out_layout["bone_count"], out_layout["morph_count"]))
        self.assertEqual(source_layout["model_name"],
                         b"\x83J\x83\x81\x83\x89\x81E\x8f\xc6\x96\xbe" + b"\x00" + b"on Data")
        self.assertEqual(len(source_layout["tail"]), 49, "the real product is 1 light entry + 1 self-shadow entry + 0 IK entries")
        self.assertEqual(out_layout["model_name"], source_layout["model_name"],
                         "the model name field (with the trailing junk after the NUL) has to be carried over as it is")
        self.assertEqual(out_layout["tail"], source_layout["tail"],
                         "the light/self-shadow sections have to be carried over as they are (this used to lose 37 bytes = 32 + 13 - 8)")
        self.assertEqual(source_bytes, out_bytes,
                         "the whole file must be byte-for-byte identical (source %d bytes sha256=%s / written back %d bytes sha256=%s)"
                         % (len(source_bytes), sha256_of(source), len(out_bytes), sha256_of(out)))

    def test_real_mmd_unsorted_camera_keys_are_handed_back_in_file_order(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_SHA, "the external product was modified")
        source_bytes = read_bytes(source)
        source_layout = vmd_layout(source_bytes)
        source_records, source_frames = camera_records(source_bytes)
        self.assertNotEqual(source_frames, sorted(source_frames),
                            "this product is out of order in the file (0,15,7,26,30) -- if the premise changed this case has to be rewritten")
        self.assertEqual(source_layout["model_name"],
                         b"\x83J\x83\x81\x83\x89\x81E\x8f\xc6\x96\xbe" + b"\x00" + b"on Data",
                         "premise: the model name field holds trailing junk after the NUL (the first thing ticket 24 has to carry over)")
        self.assertEqual(len(source_layout["tail"]), 49,
                         "premise: the tail section = 1 light entry (4+28) + 1 self-shadow entry (4+9) + the IK count (4) -- the second thing of ticket 24")
        out = work_file("cam-authored.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("cam1.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out_bytes = read_bytes(out)
        out_records, out_frames = camera_records(out_bytes)
        self.assertEqual(out_frames, source_frames,
                         "the camera keys written back have to keep the same order as in the file (sorting them ascending = the defect ticket 23 fixed)")
        for index, (record, block) in enumerate(zip(out_records, camera_interp_blocks(out_bytes))):
            self.assertEqual(record, source_records[index], "the 61-byte record #%d must be byte-for-byte identical" % index)
            self.assertEqual(block, camera_interp_blocks(source_bytes)[index],
                             "the 24-byte interpolation block #%d must be byte-for-byte identical" % index)
        self.assertEqual(out_bytes, source_bytes,
                         "the whole file must be byte-for-byte identical (source %d bytes sha256=%s / written back %d bytes sha256=%s)"
                         % (len(source_bytes), CAM_AUTHORED_SHA, len(out_bytes), sha256_of(out)))

    def test_the_round_trip_check_catches_one_flipped_byte(self):
        source = os.path.join(FIXTURES, "camera-only.vmd")
        out = work_file("camera-only.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("camera-only.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        tampered = bytearray(read_bytes(out))
        layout = vmd_layout(tampered)
        position = layout["camera_off"] + CAMERA_INTERP_OFFSET + 1
        self.assertEqual(tampered[position], MMD_DEFAULT_GROUP[1],
                         "the 2nd interpolation byte of the first camera key: the default block (x1,x2,y1,y2) = (20,107,20,107)")
        tampered[position] ^= 0x01
        self.assertNotEqual(bytes(tampered), read_bytes(source), "changing one byte has to be caught")

    def test_the_rewrite_refuses_a_camera_byte_the_internal_motion_cannot_carry(self):
        source = os.path.join(FIXTURES, "camera-only.vmd")
        source_bytes = read_bytes(source)
        layout = vmd_layout(source_bytes)
        at = layout["camera_off"] + CAMERA_PROJECTION_OFFSET
        self.assertEqual(source_bytes[at], 0, "premise: the projection byte of the first camera key of the sample model is 0 (perspective present)")
        patched = patch_projection_bytes(source, work_file("camera-only-proj2.vmd"), frames=[0], value=2)
        self.assertEqual(read_bytes(patched)[at], 2, "premise: the patch really changed that projection byte to 2")
        out = work_file("camera-only-proj2.mdm.vmd")
        dump = work_file("proj2.jsonl")
        proc = run_mmdm("camera_dump", "--motion", patched, "--output", dump, "--rewrite", out)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("camera_dump.rewrite_camera_section_not_identity", blob,
                      "when the projection byte is not 0/1 the rewrite is not the identity -- it must refuse by name\n" + blob)
        self.assertIn("first difference is at byte %d" % at, blob,
                      "the name must be the **first difference offset** (byte %d)\n%s" % (at, blob))
        self.assertFalse(os.path.exists(out), "a refusal must not leave a half-written VMD")
        self.assertFalse(os.path.exists(dump), "a refusal must not leave a half-written dump (the criterion runs before the product is written)")


class CameraSamplingAnalyticTest(unittest.TestCase):
    ASPECT = 16.0 / 9.0
    FRAME0_EYE = (-25.444342, 15.222302, 50.862529)
    FRAME0_VIEW = (-0.942222165, -0.056674166, -0.330159705, -6.318754328,
                   0.0, 0.985584767, -0.169182351, -6.397826506,
                   0.334988644, -0.159407361, -0.928639813, 58.183082511,
                   0.0, 0.0, 0.0, 1.0)
    FRAME4_LOOK_AT = (-0.757129, 4.182709, 1.328994)
    FRAME4_EYE = (-17.84155, 12.312485, 48.689625)
    FRAME28_LOOK_AT = (-0.108077, 5.109363, 14.486641)
    FRAME28_DISTANCE = -57.0
    CAM2_FRAME5_LOOK_AT_X = 11.281783
    CAM2_FRAME5_LINEAR_LOOK_AT_X = 23.55 * 0.25


    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def dump(self, motion, *extra, name="dump"):
        out = work_file(name + ".jsonl")
        proc = run_mmdm("camera_dump", "--motion", motion, "--output", out, *extra)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return parse_jsonl(out)

    def assert_close(self, got, want, tolerance=1e-4, message=""):
        self.assertLessEqual(abs(got - want), tolerance,
                             "%s: got %r want %r (tolerance %r)" % (message, got, want, tolerance))

    def assert_vec_close(self, got, want, tolerance=1e-4, message=""):
        self.assertEqual(len(got), len(want), message)
        for index, (g, w) in enumerate(zip(got, want)):
            self.assert_close(g, w, tolerance, "%s[%d]" % (message, index))

    def test_sampling_analytic_solutions_on_and_between_keys(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_SHA, "the external product was modified")
        rows = {row["frame"]: row for row in
                self.dump(source, "--aspect", repr(self.ASPECT), name="cam1-aspect")}
        self.assertEqual(sorted(rows), list(range(0, 31)), "the default frame range = 0..the last key (30)")

        row0 = rows[0]
        self.assert_close(row0["distance"], -51.0, 1e-6, "frame 0 distance = the key value")
        self.assert_vec_close(row0["look_at"], (-8.35992, 7.09253, 3.5019), 1e-4, "frame 0 look_at = the key value")
        self.assert_vec_close(row0["angle"], (-0.17, 2.8, 0.0), 1e-6, "frame 0 euler angles = the key value")
        self.assert_close(row0["fov"], 30.0, 1e-6, "frame 0 field of view = the key value")
        self.assertTrue(row0["perspective"])
        self.assert_vec_close(row0["eye"], self.FRAME0_EYE, 1e-4, "frame 0 eye position")

        row4 = rows[4]
        self.assert_close(row4["distance"], -51.0, 1e-4, "frame 4 distance (both ends are -51)")
        self.assert_vec_close(row4["look_at"], self.FRAME4_LOOK_AT, 1e-4, "frame 4 look_at = lerp(k0,k7,4/7)")
        self.assert_vec_close(row4["eye"], self.FRAME4_EYE, 1e-4, "frame 4 eye position")
        row7 = rows[7]
        for axis in range(3):
            self.assert_close(
                row4["look_at"][axis],
                rows[0]["look_at"][axis] + (row7["look_at"][axis] - rows[0]["look_at"][axis]) * 4.0 / 7.0,
                1e-4, "all three components of frame 4 must be the 4/7 linear interpolation")
        self.assert_close(row4["look_at"][0], -8.35992 + (4.94498 - (-8.35992)) * 4.0 / 7.0, 1e-4,
                          "the x of frame 4 is exactly the 4/7 linear interpolation (hand-computed)")

        row28 = rows[28]
        self.assert_vec_close(row28["look_at"], self.FRAME28_LOOK_AT, 1e-4, "frame 28 look_at = the midpoint of frame 26 and frame 30")
        self.assert_close(row28["distance"], self.FRAME28_DISTANCE, 1e-4, "frame 28 distance")

    def test_view_and_projection_matrices_match_the_analytic_solutions(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        rows = {row["frame"]: row for row in
                self.dump(source, "--aspect", repr(self.ASPECT), name="cam1-matrices")}
        self.assert_vec_close(rows[0]["view"], self.FRAME0_VIEW, 1e-4, "frame 0 view matrix (analytic solution)")
        self.assert_vec_close(rows[0]["projection"], FOV_PROJECTION_30_ASPECT_16_9, 1e-4,
                              "frame 0 projection matrix (vertical FOV 30)")
        eye = rows[0]["eye"]
        view = rows[0]["view"]
        for row in range(3):
            expected = -(view[row * 4 + 0] * eye[0] + view[row * 4 + 1] * eye[1] + view[row * 4 + 2] * eye[2])
            self.assert_close(view[row * 4 + 3], expected, 1e-3, "view translation column[row %d] = -R^T*eye" % row)
        look = rows[0]["look_at"]
        camera_space = [(view[0] * look[0] + view[1] * look[1] + view[2] * look[2] + view[3]),
                        (view[4] * look[0] + view[5] * look[1] + view[6] * look[2] + view[7]),
                        (view[8] * look[0] + view[9] * look[1] + view[10] * look[2] + view[11])]
        self.assert_close(camera_space[0], 0.0, 1e-3, "look_at in camera space has x=0")
        self.assert_close(camera_space[1], 0.0, 1e-3, "look_at in camera space has y=0")
        self.assert_close(camera_space[2], abs(rows[0]["distance"]), 1e-3,
                          "look_at in camera space has z=|distance| (the camera looks toward +Z; a negative distance means the eye is on the -Z side)")

    def test_sampling_uses_the_right_endpoint_curve_and_y_is_not_inverted(self):
        source = mmd_authored(*CAM_AUTHORED_2_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_2_SHA, "the external product was modified")
        rows = {row["frame"]: row for row in self.dump(source, "--end", "25", name="cam2")}
        row5 = rows[5]
        self.assert_close(row5["look_at"][0], self.CAM2_FRAME5_LOOK_AT_X, 1e-4, "the X of frame 5 must follow the reversed S curve")
        self.assertNotAlmostEqual(row5["look_at"][0], self.CAM2_FRAME5_LINEAR_LOOK_AT_X, places=3,
                                  msg="the measured value equals the linear interpolation => the curve is not being used (the right-endpoint ownership is broken)")
        self.assert_close(row5["look_at"][1], 10.0 + (9.9 - 10.0) * 0.25, 1e-4, "the Y channel is linear")
        self.assert_close(row5["look_at"][2], 0.0, 1e-6, "both ends of the Z channel are 0")

    def test_outside_the_key_range_holds_the_nearest_key(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        rows = {row["frame"]: row for row in
                self.dump(source, "--start", "0", "--end", "35", name="cam1-tail")}
        last_key = rows[30]
        for frame in (31, 33, 35):
            self.assert_vec_close(rows[frame]["look_at"], last_key["look_at"], 1e-6,
                                  "frame %d is after the last key: it must equal the key value of frame 30" % frame)
            self.assert_close(rows[frame]["distance"], last_key["distance"], 1e-6, "frame %d distance is frozen" % frame)
            self.assert_vec_close(rows[frame]["angle"], last_key["angle"], 1e-6, "frame %d angle is frozen" % frame)

    def test_before_the_first_key_holds_the_first_key(self):
        self.assertTrue(os.path.isfile(os.path.join(FIXTURES, "camera-only.vmd")))
        shifted = patch_first_camera_frame(os.path.join(FIXTURES, "camera-only.vmd"),
                                           work_file("camera-only-shifted.vmd"), 40)
        rows = {row["frame"]: row for row in self.dump(shifted, "--start", "0", "--end", "40",
                                                      name="shifted")}
        first_key = rows[15]
        for frame in (0, 7, 14):
            self.assert_vec_close(rows[frame]["look_at"], first_key["look_at"], 1e-6,
                                  "frame %d is before the first key: frozen at frame 15" % frame)
            self.assert_close(rows[frame]["distance"], first_key["distance"], 1e-6, "frame %d distance is frozen" % frame)
        self.assertNotEqual(rows[0]["look_at"], rows[40]["look_at"], "premise: the two end key values differ (otherwise this case has no discriminating power)")

    def test_perspective_off_gives_an_orthographic_projection(self):
        source = os.path.join(FIXTURES, "camera-only.vmd")
        patched = patch_projection_bytes(source, work_file("camera-only-ortho.vmd"), frames=[0])
        rows = {row["frame"]: row for row in
                self.dump(patched, "--end", "15", "--aspect", repr(self.ASPECT), name="ortho")}
        self.assertFalse(rows[0]["perspective"], "the projection byte of frame 0 was changed to 1 => parallel projection")
        self.assertFalse(rows[7]["perspective"],
                         "frame 7 falls between frame 0 (off) and frame 15 (on): the switch does not interpolate, it takes the left endpoint => still off")
        self.assertTrue(rows[15]["perspective"], "the byte of frame 15 itself is unchanged => perspective on")
        distance = rows[7]["distance"]
        self.assertAlmostEqual(distance, -33.869853, places=3)
        self.assertNotAlmostEqual(distance, -25.0 + (-40.0 - (-25.0)) * 7.0 / 15.0, places=2,
                                  msg="the measured distance equals the linear interpolation => the S curve at the right endpoint is not being used")
        height = (25.0 / 45.0) * abs(distance)
        expected = (2.0 / (height * self.ASPECT), 0.0, 0.0, 0.0,
                    0.0, 2.0 / height, 0.0, 0.0,
                    0.0, 0.0, 1.0 / (500.0 - 1.25), -1.25 / (500.0 - 1.25),
                    0.0, 0.0, 0.0, 1.0)
        self.assert_vec_close(rows[7]["projection"], expected, 1e-4, "frame 7 orthographic projection (analytic solution)")
        height0 = (25.0 / 45.0) * 25.0
        self.assert_close(rows[0]["projection"][0], 2.0 / (height0 * self.ASPECT), 1e-4, "frame 0 orthographic width")
        self.assert_close(rows[0]["projection"][5], 2.0 / height0, 1e-4, "frame 0 orthographic height")
        self.assert_close(rows[0]["projection"][14], 0.0, 1e-9, "orthographic w' = 1")
        self.assert_close(rows[0]["projection"][15], 1.0, 1e-9)
        self.assert_vec_close(rows[0]["eye"], (0.0, 10.495835, -24.875104), 1e-4, "frame 0 eye position")


class CameraTwoFunctionIndependenceTest(unittest.TestCase):
    ASPECT = 16.0 / 9.0

    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_semantic_fields_are_byte_identical_with_and_without_aspect(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        plain = work_file("plain.jsonl")
        with_aspect = work_file("aspect.jsonl")
        for out, extra in ((plain, []), (with_aspect, ["--aspect", repr(self.ASPECT)])):
            proc = run_mmdm("camera_dump", "--motion", source, "--output", out, *extra)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        plain_lines = read_bytes(plain).decode("utf-8").splitlines()
        aspect_lines = read_bytes(with_aspect).decode("utf-8").splitlines()
        self.assertEqual(len(plain_lines), len(aspect_lines))
        for index, (a, b) in enumerate(zip(plain_lines, aspect_lines)):
            self.assertEqual(b.split(',"view":')[0], a.rstrip("}"),
                             "line %d: the semantic fields changed after --aspect (the matrix function leaked into the semantic layer)" % index)
            self.assertIn(',"view":[', b)
            self.assertIn(',"projection":[', b)
            self.assertNotIn("view", a, "no matrix may appear when --aspect is not given")
        self.assertGreater(len(plain_lines), 0)

    def test_the_projection_convention_check_has_discriminating_power(self):
        f = FOV_VERTICAL_30
        vertical = (f / self.ASPECT, f)
        horizontal = (f, f * self.ASPECT)
        self.assertGreater(abs(vertical[0] - horizontal[0]), 1.0)
        self.assertGreater(abs(vertical[1] - horizontal[1]), 1.0)
        self.assertAlmostEqual(vertical[0], 2.099278579, places=6)
        self.assertAlmostEqual(vertical[1], 3.732050808, places=6)
        self.assertAlmostEqual(horizontal[0], 3.732050808, places=6)
        self.assertAlmostEqual(horizontal[1], 6.6347569912335596, places=6)

    def test_dump_is_byte_reproducible(self):
        first = work_file("repro-1.jsonl")
        second = work_file("repro-2.jsonl")
        for out in (first, second):
            proc = run_mmdm("camera_dump", "--motion", os.path.join(FIXTURES, "camera-only.vmd"),
                            "--output", out)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(read_bytes(first), read_bytes(second))

    def test_csv_row_per_frame_and_the_same_semantic_prefix(self):
        source = os.path.join(FIXTURES, "camera-only.vmd")
        plain = work_file("plain.csv")
        with_aspect = work_file("aspect.csv")
        for out, extra in ((plain, []), (with_aspect, ["--aspect", "1.5"])):
            proc = run_mmdm("camera_dump", "--motion", source, "--output", out, "--format", "csv", *extra)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        plain_lines = read_bytes(plain).decode("utf-8").splitlines()
        aspect_lines = read_bytes(with_aspect).decode("utf-8").splitlines()
        self.assertEqual(len(plain_lines), 31 + 1, "the header + 31 frames (0..30)")
        self.assertTrue(plain_lines[0].startswith("frame,distance,look_at_x"))
        for index, (a, b) in enumerate(zip(plain_lines, aspect_lines)):
            self.assertEqual(",".join(b.split(",")[:13]), a, "the semantic columns of line %d changed" % index)
            self.assertEqual(len(b.split(",")), 13 + 32, "a CSV row with --aspect = 13 semantic columns + 32 matrix columns")


class CameraDumpFailurePathsTest(unittest.TestCase):
    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_a_motion_without_camera_keys_is_a_failure_not_an_empty_dump(self):
        source = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("none.jsonl"))
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        self.assertIn("0 camera keyframes", blob)
        self.assertFalse(os.path.exists(work_file("none.jsonl")), "a failure must not leave a half-written product")

    def test_missing_required_params_are_refused(self):
        no_motion = run_mmdm("camera_dump", "--output", work_file("x.jsonl"))
        self.assertNotEqual(no_motion.returncode, 0)
        self.assertIn("motion", no_motion.stderr)
        no_output = run_mmdm("camera_dump", "--motion", os.path.join(FIXTURES, "camera-only.vmd"))
        self.assertNotEqual(no_output.returncode, 0)
        self.assertIn("output", no_output.stderr)

    def test_bad_format_and_bad_frame_range_are_refused(self):
        source = os.path.join(FIXTURES, "camera-only.vmd")
        out = work_file("bad.jsonl")
        bad_format = run_mmdm("camera_dump", "--motion", source, "--output", out, "--format", "xml")
        self.assertEqual(bad_format.returncode, 1, bad_format.stdout + bad_format.stderr)
        self.assertIn("unknown --format", bad_format.stdout + bad_format.stderr)
        bad_range = run_mmdm("camera_dump", "--motion", source, "--output", out,
                             "--start", "10", "--end", "3")
        self.assertEqual(bad_range.returncode, 1, bad_range.stdout + bad_range.stderr)
        self.assertIn("is before --start", bad_range.stdout + bad_range.stderr)
        bad_aspect = run_mmdm("camera_dump", "--motion", source, "--output", out, "--aspect", "0")
        self.assertEqual(bad_aspect.returncode, 1, bad_aspect.stdout + bad_aspect.stderr)
        self.assertIn("--aspect must be a positive number", bad_aspect.stdout + bad_aspect.stderr)

    def test_rewrite_refuses_a_motion_that_also_carries_model_tracks(self):
        source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        layout = vmd_layout(read_bytes(source))
        self.assertTrue(layout["bone_count"] > 0 and layout["camera_count"] > 0,
                        "premise: this sample model carries both bone keys and camera keys (a historical negative case)")
        out = work_file("mixed.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("mixed.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("holds nothing but camera keys", proc.stdout + proc.stderr,
                      "the refusal has to say why the motion is out of scope (a camera action holds "
                      "nothing but camera keys)")
        self.assertFalse(os.path.exists(out), "a refusal must not leave a half-written VMD")


if __name__ == "__main__":
    unittest.main(verbosity=2)
