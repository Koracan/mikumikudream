#!/usr/bin/env python3
# SELF-TEST-MODULE: assets/fixtures -- the channel discipline of the committed VMDs
import glob
import os
import struct
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)

COMMITTED = os.path.join(ROOT, "assets", "fixtures")

KNOWN_VIOLATIONS = (
    "single-body-drop.vmd",
    "single-joint-pendulum.vmd",
    "chain-hang.vmd",
    "single-leg-ik.vmd",
    "append-chain.vmd",
    "collision-pair.vmd",
    "pmx21-soft-body.vmd",
    "ik-toggle-on.vmd",
    "ik-toggle-off.vmd",
)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def vmd_model_key_counts(path):
    data = read_bytes(path)
    bone_count = int.from_bytes(data[50:54], "little")
    morph_count = int.from_bytes(data[54 + bone_count * 111:58 + bone_count * 111], "little")
    return bone_count, morph_count


def read_vmd_tracks(path):
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", path
    off = 50
    for size in (111, 23):
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4 + count * size
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append({
            "frame": int.from_bytes(data[off:off + 4], "little"),
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "position": struct.unpack_from("<3f", data, off + 8),
            "rotation": struct.unpack_from("<3f", data, off + 20),
            "interp": bytes(data[off + 32:off + 56]),
            "fov": int.from_bytes(data[off + 56:off + 60], "little", signed=True),
        })
        off += 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    off += 4
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = int.from_bytes(data[off:off + 4], "little")
        visible = data[off + 4] != 0
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += 9
        enables = []
        for _ in range(entries):
            name = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, data[off + 20] != 0))
            off += 21
        ik_keys.append({"frame": frame, "visible": visible, "enables": enables})
    return cameras, ik_keys, off, len(data)


class FixtureChannelDisciplineTest(unittest.TestCase):
    """只读已提交的字节：不跑 exe、不重造样机、不读源码。"""

    def test_no_vmd_mixes_bone_keys_with_camera_keys(self):
        paths = sorted(glob.glob(os.path.join(COMMITTED, "*.vmd")))
        self.assertGreaterEqual(len(paths), 17)
        for path in paths:
            name = os.path.basename(path)
            cameras, ik_keys, consumed, total = read_vmd_tracks(path)
            self.assertEqual(consumed, total, name + " was not read to the end")
            bone_keys, morph_keys = vmd_model_key_counts(path)
            has_model = bone_keys > 0 or morph_keys > 0
            if not cameras:
                continue
            if has_model:
                self.assertIn(name, KNOWN_VIOLATIONS,
                              "%s is a **new** mix: a model motion (with bone keys / morph keys) carries camera frames. The MMD "
                              "convention is that a camera motion is a file of its own; the spec side refuses to "
                              "write such a motion (see test_42 / test_43)." % name)
            else:
                self.assertNotIn(name, KNOWN_VIOLATIONS, name + " no longer mixes anything, please delete it from the list")
                self.assertEqual(0, bone_keys, name)
                self.assertEqual(0, morph_keys, name)
                self.assertEqual([], ik_keys, name + " is a camera motion and must not carry an IK segment")

    def test_camera_only_fixture_carries_the_real_camera_keys(self):
        path = os.path.join(COMMITTED, "camera-only.vmd")
        cameras, ik_keys, consumed, total = read_vmd_tracks(path)
        self.assertEqual(consumed, total, "the bytes after the camera section do not line up (the VMD was not read to the end)")
        self.assertEqual([], ik_keys, "a camera motion should hold no IK section")
        self.assertEqual([0, 15, 30], [camera["frame"] for camera in cameras], "the camera frame numbers are not a sparse distribution")
        self.assertTrue(any(abs(camera["distance"] + 40.0) < 1e-5 for camera in cameras),
                        "there is no non-default distance -40")
        self.assertTrue(any(camera["fov"] == 45 for camera in cameras), "there is no non-default field of view 45")
        self.assertGreater(len({camera["position"] for camera in cameras}), 1, "the camera position did not change")
        self.assertGreater(len({camera["rotation"] for camera in cameras}), 1, "the camera rotation did not change")
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(camera["interp"] != default_block for camera in cameras),
                        "the camera interpolation block is all default values")


if __name__ == "__main__":
    unittest.main(verbosity=2)

