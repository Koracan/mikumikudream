#!/usr/bin/env python3
import importlib.util
import json
import math
import os
import struct
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MANIFEST = os.path.join(FIXTURES, "manifest.json")

MODEL_A = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION_A = os.path.join(FIXTURES, "single-leg-ik-near-reach.vmd")
MOTION_B = os.path.join(FIXTURES, "miku-leg-ik-near-reach.vmd")

LAST_FRAME = 120
COARSE_PER_FRAME = 0.005
FINE_PER_FRAME = 0.001
COARSE_END_FRAME = 60
START_RATIO = 0.60
END_RATIO = 0.96
TILT_DEGREES = 30.0

IK_BONE = "左足ＩＫ"

TOL_RATIO = 1e-5
TOL_DIR = 1e-6

MIKU_MODEL_SHA256 = "01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47"
MIKU_GEOMETRY = {
    "左足": (0.896440029, 11.3646402, -0.337760061),
    "左ひざ": (0.972199976, 6.34978008, -0.0174900591),
    "左足首": (1.01300001, 0.795060158, 0.680529952),
    "左足ＩＫ": (1.01300001, 0.795060039, 0.680530012),
}
MIKU_L1_EXPECTED = 5.025647666
MIKU_L2_EXPECTED = 5.598554277
LEG_BONES = ("左足", "左ひざ", "左足首", "左足ＩＫ")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(data):
    return hashing.sha256_bytes(data)


def parse_pmx_bones(data, wanted):
    assert data[:4] == b"PMX ", "not a PMX file"
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        if encoding == 0:
            return raw.decode("utf-16-le", "replace"), at
        return raw.decode("utf-8", "replace"), at

    def signed(at, width):
        return int.from_bytes(data[at:at + width], "little", signed=True), at + width

    for _ in range(4):
        _value, off = text(off)

    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type in (2, 4):
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        else:
            raise AssertionError("unknown skinning type %d" % skin_type)
        off += 4

    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size

    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = text(off)

    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(material_count):
        _value, off = text(off)
        _value, off = text(off)
        off += 16 + 12 + 4 + 12 + 1 + 16 + 4
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _value, off = text(off)
        off += 4

    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    found = {}
    names = []
    for _index in range(bone_count):
        name, off = text(off)
        _name_en, off = text(off)
        origin = struct.unpack_from("<3f", data, off)
        off += 12
        _parent, off = signed(off, bone_index_size)
        off += 4
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        if flags & (0x0100 | 0x0200):
            _append_parent, off = signed(off, bone_index_size)
            off += 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        if flags & 0x0020:
            _target, off = signed(off, bone_index_size)
            _iterations, _angle_limit, links = struct.unpack_from("<3i", data, off)
            off += 12
            for _ in range(links):
                _link, off = signed(off, bone_index_size)
                has_limit = data[off]
                off += 1
                if has_limit:
                    off += 24
        names.append(name)
        if name in wanted:
            found[name] = (float(origin[0]), float(origin[1]), float(origin[2]))
    missing = [name for name in wanted if name not in found]
    assert not missing, "this PMX does not have these bones: %r (%d bones in total)" % (missing, len(names))
    return found


def parse_vmd(data):
    assert data[:25].startswith(b"Vocaloid Motion Data"), "not a VMD file"
    model_name = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    keys = []
    for _ in range(bone_count):
        name = data[off:off + 15].split(b"\x00")[0].decode("cp932")
        frame = int.from_bytes(data[off + 15:off + 19], "little")
        position = struct.unpack_from("<3f", data, off + 19)
        rotation = struct.unpack_from("<4f", data, off + 31)
        keys.append({"name": name, "frame": frame, "position": position, "rotation": rotation,
                     "offset": off})
        off += 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + morph_count * 23
    camera_count_offset = off
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + camera_count * 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * 9
    ik_count_offset = off
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + ik_count * 9
    return {
        "model_name": model_name,
        "bone_keys": keys,
        "counts": {"bone": bone_count, "morph": morph_count, "camera": camera_count,
                   "light": light_count, "shadow": shadow_count, "ik": ik_count},
        "camera_count_offset": camera_count_offset,
        "ik_count_offset": ik_count_offset,
        "consumed": off,
        "total": len(data),
    }


def distance3(a, b):
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def expected_ratio(frame):
    coarse = COARSE_PER_FRAME * min(frame, COARSE_END_FRAME)
    fine = FINE_PER_FRAME * max(frame - COARSE_END_FRAME, 0)
    return START_RATIO + coarse + fine


def expected_direction():
    tilt = math.radians(TILT_DEGREES)
    return (0.0, -math.cos(tilt), math.sin(tilt))


def leg_geometry(origins):
    hip, knee, ankle, ik = (origins[name] for name in LEG_BONES)
    return hip, knee, ankle, ik, distance3(hip, knee), distance3(knee, ankle)


def motion_problems(vmd, hip, ik, l1, l2, ik_bone, last_frame=LAST_FRAME):
    problems = []
    counts = vmd["counts"]
    if counts["morph"] != 0:
        problems.append("the morph segment is not empty (%d keys): this one should only carry bone keys" % counts["morph"])
    if counts["camera"] != 0:
        problems.append("the camera segment is not empty (%d keys): a model motion must not carry camera frames -- "
                        "the real MMD will not read the segments behind it" % counts["camera"])
    if counts["light"] != 0:
        problems.append("the light segment is not empty (%d keys): this one should not carry lights" % counts["light"])
    if counts["shadow"] != 0:
        problems.append("the self-shadow segment is not empty (%d keys): this one should not carry self-shadows" % counts["shadow"])
    if counts["ik"] != 0:
        problems.append("the IK segment is not empty (%d keys): what this one judges is the **IK built into the "
                        "model**, so writing an IK segment mixes in the open question of whether MMD honours "
                        "the IK enable track" % counts["ik"])
    if vmd["consumed"] != vmd["total"]:
        problems.append("the bytes read by the segment structure %d != the file length %d (the segment counts do "
                        "not agree with the bytes)" % (vmd["consumed"], vmd["total"]))

    keys = vmd["bone_keys"]
    frames = [key["frame"] for key in keys]
    if len(keys) != last_frame + 1:
        problems.append("bone keys %d != %d (one per frame for frames 0..%d)"
                        % (len(keys), last_frame + 1, last_frame))
    if sorted(frames) != list(range(last_frame + 1)):
        problems.append("the frame numbers of the bone keys are not 0..%d once each" % last_frame)
    wrong_name = sorted({key["name"] for key in keys if key["name"] != ik_bone})
    if wrong_name:
        problems.append("some bone keys landed on another bone: %r (this one should only move %r)" % (wrong_name, ik_bone))

    length = l1 + l2
    if length <= 0.0:
        problems.append("the bone length works out to 0 (was the geometry read? L1=%.9f L2=%.9f)" % (l1, l2))
        return problems

    unit = expected_direction()
    by_frame = {}
    for key in keys:
        if key["frame"] in by_frame:
            problems.append("frame %d carries two keys" % key["frame"])
        by_frame[key["frame"]] = key

    deltas = set()
    previous = None
    for frame in range(last_frame + 1):
        key = by_frame.get(frame)
        if key is None:
            continue
        rotation = key["rotation"]
        if any(abs(a - b) > 1e-6 for a, b in zip(rotation, (0.0, 0.0, 0.0, 1.0))):
            problems.append("the rotation of frame %d is not the identity quaternion (we scan the target **position**, "
                            "not the pose): %r" % (frame, rotation))
        target = tuple(ik[i] + float(key["position"][i]) for i in range(3))
        delta = tuple(target[i] - hip[i] for i in range(3))
        d = math.sqrt(sum(component * component for component in delta))
        ratio = d / length
        want = expected_ratio(frame)
        if abs(ratio - want) > TOL_RATIO:
            problems.append("frame %d d/L = %.6f != the schedule %.6f (d=%.6f, L=%.6f)"
                            % (frame, ratio, want, d, length))
        if d > 1e-9:
            cos_angle = sum(component * unit[i] for i, component in enumerate(delta)) / d
            if abs(cos_angle - 1.0) > TOL_DIR:
                problems.append("the target direction of frame %d is not u (cos = %.9f) -- between the two files / frame "
                                "by frame only d/L is allowed to change, the direction has to agree" % (frame, cos_angle))
        if previous is not None and ratio + 1e-9 < previous:
            problems.append("the d/L of frame %d is smaller than the one of the previous frame (%.6f < %.6f): the "
                            "schedule is monotonically non-decreasing" % (frame, ratio, previous))
        previous = ratio
        deltas.add(round(ratio - want, 9))
    nonzero = sorted(step for step in deltas if abs(step) > 1e-7)
    if nonzero:
        problems.append("schedule self-consistency: the per-frame d/L deviation from the spec has a non-zero value %r" % nonzero)
    return problems


def _replace(data, at, raw):
    mutated = bytearray(data)
    mutated[at:at + len(raw)] = raw
    return bytes(mutated)


def offset_scaled(data, target_frame, factor):
    vmd = parse_vmd(data)
    for key in vmd["bone_keys"]:
        if key["frame"] != target_frame:
            continue
        scaled = struct.pack("<3f", *[factor * value for value in key["position"]])
        return _replace(data, key["offset"] + 19, scaled)
    raise AssertionError("the copy has no key for frame %d" % target_frame)


def rotation_non_identity(data, target_frame):
    vmd = parse_vmd(data)
    for key in vmd["bone_keys"]:
        if key["frame"] != target_frame:
            continue
        half = math.radians(30.0) / 2.0
        return _replace(data, key["offset"] + 31,
                        struct.pack("<4f", math.sin(half), 0.0, 0.0, math.cos(half)))
    raise AssertionError("the copy has no key for frame %d" % target_frame)


def add_ik_key(data, name):
    vmd = parse_vmd(data)
    assert vmd["counts"]["ik"] == 0, "precondition: the IK segment of the original must be empty"
    at = vmd["ik_count_offset"]
    mutated = _replace(data, at, struct.pack("<I", 1))
    record = struct.pack("<I", 0) + b"\x01" + struct.pack("<I", 1)
    record += name.encode("cp932").ljust(15, b"\x00") + b"\x00" * 5 + b"\x01"
    return mutated + record


def add_camera_key(data):
    vmd = parse_vmd(data)
    assert vmd["counts"]["camera"] == 0, "precondition: the camera segment of the original must be empty"
    at = vmd["camera_count_offset"]
    camera_key = struct.pack("<I", 0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    camera_key += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<I", 30)
    camera_key += bytes(range(24))
    return _replace(data, at, struct.pack("<I", 1) + camera_key)


def load_ground_truth():
    path = os.path.join(HERE, "ground_truth.py")
    spec = importlib.util.spec_from_file_location("_t43_ground_truth", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NearReachMotionTest(unittest.TestCase):
    def setUp(self):
        self.motion_a = read_bytes(MOTION_A)
        self.motion_b = read_bytes(MOTION_B)
        self.vmd_a = parse_vmd(self.motion_a)
        self.vmd_b = parse_vmd(self.motion_b)
        self.origins_a = parse_pmx_bones(read_bytes(MODEL_A), set(LEG_BONES))
        self.hip_a, _knee_a, _ankle_a, self.ik_a, self.l1_a, self.l2_a = \
            leg_geometry(self.origins_a)
        self.hip_b, _knee_b, _ankle_b, self.ik_b, self.l1_b, self.l2_b = \
            leg_geometry(MIKU_GEOMETRY)

    def _problems(self, data, side):
        if side == "a":
            return motion_problems(parse_vmd(data), self.hip_a, self.ik_a, self.l1_a, self.l2_a, IK_BONE)
        return motion_problems(parse_vmd(data), self.hip_b, self.ik_b, self.l1_b, self.l2_b, IK_BONE)

    def test_a_repo_asset_motion_sweeps_0_60_to_0_96(self):
        problems = self._problems(self.motion_a, "a")
        print("[t43] motion A %s" % MOTION_A)
        print("[t43] geometry A: L1=%.9f L2=%.9f L=%.9f chain root=%r target bone origin=%r"
              % (self.l1_a, self.l2_a, self.l1_a + self.l2_a, self.hip_a, self.ik_a))
        print("[t43] A segment counts = %r" % (self.vmd_a["counts"],))
        for frame in (0, 30, 60, 90, 120):
            key = next(key for key in self.vmd_a["bone_keys"] if key["frame"] == frame)
            target = tuple(self.ik_a[i] + float(key["position"][i]) for i in range(3))
            d = distance3(self.hip_a, target)
            print("[t43]   f=%3d target=%r d=%.7f d/L=%.6f (schedule %.6f)"
                  % (frame, tuple(round(v, 6) for v in target), d, d / (self.l1_a + self.l2_a),
                     expected_ratio(frame)))
        self.assertEqual([], problems)

    def test_b_miku_motion_uses_the_same_schedule_scaled_to_miku(self):
        problems = self._problems(self.motion_b, "b")
        self.assertAlmostEqual(MIKU_L1_EXPECTED, self.l1_b, places=6, msg="the frozen L1 has drifted")
        self.assertAlmostEqual(MIKU_L2_EXPECTED, self.l2_b, places=6, msg="the frozen L2 has drifted")
        scale = (self.l1_b + self.l2_b) / (self.l1_a + self.l2_a)
        by_frame_a = {key["frame"]: key["position"] for key in self.vmd_a["bone_keys"]}
        by_frame_b = {key["frame"]: key["position"] for key in self.vmd_b["bone_keys"]}
        anchor_a = tuple(self.hip_a[i] - self.ik_a[i] for i in range(3))
        anchor_b = tuple(self.hip_b[i] - self.ik_b[i] for i in range(3))
        for frame in (0, 60, 120):
            for i in range(3):
                want = anchor_b[i] + scale * (float(by_frame_a[frame][i]) - anchor_a[i])
                self.assertAlmostEqual(want, float(by_frame_b[frame][i]), places=5,
                                       msg="component %d of frame %d: the two files are not on the same d/L schedule"
                                           % (i, frame))
        for frame in (0, 60, 120):
            key = next(key for key in self.vmd_b["bone_keys"] if key["frame"] == frame)
            target = tuple(self.ik_b[i] + float(key["position"][i]) for i in range(3))
            d = distance3(self.hip_b, target)
            print("[t43] B f=%3d d=%.7f d/L=%.6f (schedule %.6f)"
                  % (frame, d, d / (self.l1_b + self.l2_b), expected_ratio(frame)))
        print("[t43] B segment counts = %r / scale L_B/L_A = %.6f" % (self.vmd_b["counts"], scale))
        self.assertEqual([], problems)

    def test_b_geometry_constants_match_the_model_when_it_is_on_this_machine(self):
        ground = load_ground_truth()
        path = ground.miku_path()
        if path is None:
            print("[t43][NOTE] the model is not on this machine => the frozen geometry constants are **not** cross-read (the main criterion is unaffected).")
            print("[t43][NOTE] the candidates that were looked at (in lookup order):")
            for label, candidate in ground.miku_candidates():
                print("[t43][NOTE]   %s -> %s%s"
                      % (label, candidate, "(exists)" if os.path.isfile(candidate) else "(missing)"))
            print("[t43][NOTE] how to get it: download from %s, unpack it into <repo>/.dsh/tda/ (the final path = "
                  "<repo>/.dsh/tda/miku.pmx)." % ground.MIKU_DOWNLOAD_URL)
            print("[t43][NOTE] the frozen constants still pin the bytes of motion B, they just cannot be cross-read against the model.")
            return
        self.assertEqual(MIKU_MODEL_SHA256, sha256_of(read_bytes(path)),
                         "the model on this machine is not the one ticket 42/43 recorded (the sha256 does not match)")
        origins = parse_pmx_bones(read_bytes(path), set(LEG_BONES))
        for name in sorted(MIKU_GEOMETRY):
            for i in range(3):
                self.assertAlmostEqual(MIKU_GEOMETRY[name][i], origins[name][i], places=6,
                                       msg="component %d of %s: the frozen constants do not agree with the model on this machine"
                                           % (i, name))
        print("[t43] the four rest origins of the local model agree with the frozen constants: %s" % path)

    def test_manifest_accounts_for_both_motions(self):
        manifest = json.loads(read_bytes(MANIFEST).decode("utf-8"))
        entries = {entry["path"].split("assets/fixtures/", 1)[1]: entry
                   for entry in manifest["fixtures"]}
        for name, data in (("single-leg-ik-near-reach.vmd", self.motion_a),
                           ("miku-leg-ik-near-reach.vmd", self.motion_b)):
            self.assertIn(name, entries, "the manifest has no " + name)
            entry = entries[name]
            self.assertEqual("vmd", entry["kind"], name)
            self.assertEqual("", entry["pollution"], name + " is a new fixture and must not carry pollution")
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertEqual(["bone"], entry["tracks"], name)
            self.assertEqual("none", entry["measures"], name)
            self.assertEqual({"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0},
                             entry["counts"], name)
            self.assertEqual(list(range(121)), entry["key_frames"]["bone"], name)
            self.assertEqual([], entry["key_frames"]["camera"], name)
            self.assertEqual([], entry["key_frames"]["ik"], name)
            self.assertEqual(sha256_of(data), entry["sha256"],
                             name + " manifest sha256 does not match the actual bytes")
            self.assertTrue(entry["purpose"], name + " has no purpose text")
            self.assertTrue(entry["notes"], name + " has no notes")
        for name in ("single-leg-ik-near-reach.pmx", "miku-leg-ik-near-reach.pmx"):
            self.assertNotIn(name, entries, name + " must not exist (both files reuse an existing / external model)")

    def test_red_when_one_frame_goes_out_of_reach(self):
        for side, data in (("a", self.motion_a), ("b", self.motion_b)):
            mutated = offset_scaled(data, 120, 1.2)
            self.assertNotEqual(data, mutated, "the copy was not modified -- this counter-evidence tested nothing")
            problems = self._problems(mutated, side)
            self.assertTrue(problems, "after going out of reach the criterion did not go red (the %s one)" % side)
            joined = " ".join(problems)
            self.assertIn("frame 120", joined)
            print("[t43] counter-evidence A (frame 120 out of reach on the %s side) red: %s" % (side, joined.split(";")[0]))

    def test_red_when_one_frame_is_zeroed(self):
        mutated = offset_scaled(self.motion_a, 60, 0.0)
        self.assertNotEqual(self.motion_a, mutated, "the copy was not modified")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "after zeroing it the criterion did not go red")
        joined = " ".join(problems)
        self.assertIn("frame 60", joined)
        print("[t43] counter-evidence B (frame 60 zeroed) red: %s" % joined.split(";")[0])

    def test_red_when_one_rotation_is_not_identity(self):
        mutated = rotation_non_identity(self.motion_a, 30)
        self.assertNotEqual(self.motion_a, mutated, "the copy was not modified")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "the non-identity rotation did not turn the criterion red")
        joined = " ".join(problems)
        self.assertIn("rotation", joined)
        print("[t43] counter-evidence C (the rotation of frame 30 is not the identity) red: %s" % joined.split(";")[0])

    def test_red_when_an_ik_key_is_added(self):
        mutated = add_ik_key(self.motion_a, IK_BONE)
        self.assertNotEqual(self.motion_a, mutated, "the copy was not modified")
        patched = parse_vmd(mutated)
        self.assertEqual(1, patched["counts"]["ik"], "precondition: the IK section of the copy has to be non-empty")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "adding the IK keys did not go red")
        joined = " ".join(problems)
        self.assertIn("the IK segment is not empty", joined)
        print("[t43] counter-evidence D (one IK key added) red: %s" % joined.split(";")[0])

    def test_red_when_a_camera_key_is_added(self):
        mutated = add_camera_key(self.motion_a)
        self.assertNotEqual(self.motion_a, mutated, "the copy was not modified")
        patched = parse_vmd(mutated)
        self.assertEqual(1, patched["counts"]["camera"], "precondition: the camera section of the copy has to be non-empty")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "adding the camera keys did not go red")
        joined = " ".join(problems)
        self.assertIn("the camera segment is not empty", joined)
        print("[t43] counter-evidence E (one camera key added) red: %s" % joined.split(";")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
