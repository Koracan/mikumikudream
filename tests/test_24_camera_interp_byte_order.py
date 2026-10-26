#!/usr/bin/env python3
"""票 18 削过：真 MMD 默认块那一条（默认块是回文的，判不出顺序，且它钉的是那两个文件的 sha256 —— 冻结的旧录制 pin）、两条只判这份文件里两个 Python 打包函数判别力的自检、写侧「默认组等于金标」那一条（与「六组都按 mmd_tools 顺序」同一事实）；两个真文件的 sha256 断言也从留下的那一条里去掉了。

票 03 换了 B 段的输入，射程跟着换：那 24 字节不再由生成器的 7 份老样机供给（它们的相机键是配方写出来的，配方与整套重造机制一起退场），改由 fixtures/specs/camera-track.spec 写出来的一份相机 vmd 供给 —— 相机段从这一票起有规格可写，六个组在规格里逐键显式写出。所以本文件的射程是：这份规格写出的三个相机键、每键 24 字节里六组各四字节，是否就是 mmd_tools 的打包次序（x1,x2,y1,y2）。削掉的是「那一批老样机的相机键」：它们不再有写侧，判据对着它们点头等于对着历史点头。

期望值仍是本文件里手抄的那张曲线表（语义次序 x1,y1,x2,y2，与 io 的 VmdBezier 同序），不是从规格里读出来的：读出来就判不出写侧把数挪了格子。反证打在规格上 —— 改掉 camera-track.spec 里某组曲线的一个数，写出来的那四字节就不再等于这张表，读数点名第几个键、哪一组、组内第几字节。规格写出的另外 37 字节（距离、位置、旋转、视角、投影）与键的次序不在这里判，由 test_233_the_camera_section_enters_the_spec.py 判。

重新立的条件：有一批新的相机段字节需要一个写侧判据，或 mmd_tools 的次序变了。"""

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
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
WORK = tmp_root.tmp_dir("t24-camera-interp")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product in the repository is not there: %s -- it ships with the repository"
            " (assets/mmd-authored/, landed in by ticket 48; since ticket 52 the consumers read it from"
            " here instead of .dsh/ground/collect2/). Missing it = this checkout is incomplete => **red**"
            " (not a skip)."
            % path)
    return path


MMD_DEFAULT_GROUP = bytes((20, 107, 20, 107))
LEGACY_INTUITIVE_GROUP = bytes((20, 20, 107, 107))
DEFAULT_CURVE = (20, 20, 107, 107)

SPECS = os.path.join(ROOT, "fixtures", "specs")
CAMERA_SPEC = "camera-track"

# 这张表手抄自 fixtures/specs/camera-track.spec 的三个相机键、每键六组，次序是 VmdBezier 自己的
# (x1, y1, x2, y2)（规格与 io 的格子同序）；转置成文件里的 (x1, x2, y1, y2) 正是下面 mmd_tools_pack 与这条
# 判据要判的事。不从规格里读：读出来就判不出写侧把数挪了格子。
CAMERA_TRACK_CURVES = [
    [DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, (12, 44, 88, 100), DEFAULT_CURVE],
    [(8, 12, 96, 100), (30, 5, 118, 90), DEFAULT_CURVE, (64, 8, 95, 96), (12, 44, 88, 100), (100, 2, 8, 120)],
    [DEFAULT_CURVE, DEFAULT_CURVE, (40, 60, 60, 40), DEFAULT_CURVE, (126, 1, 1, 126), DEFAULT_CURVE],
]

# io 的 VmdCameraChannel 那六格：读数的组名就是它们。
GROUP_NAMES = ("x", "y", "z", "rotation", "distance", "fov")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def hexx(data):
    return " ".join("%02x" % b for b in data)


# 相机插值的打包规则：mmd_tools exporter 的 (x1,y1),(x2,y2) 打成 x1,x2,y1,y2
def mmd_tools_pack(curves):
    out = bytearray()
    for (x1, y1, x2, y2) in curves:
        out += bytes((x1, x2, y1, y2))
    return bytes(out)


def camera_keys(path):
    data = read_bytes(path)
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("not a VMD: " + path)
    off = 30 + 20
    bone_count = struct.unpack_from("<i", data, off)[0]
    off += 4 + bone_count * 111
    morph_count = struct.unpack_from("<i", data, off)[0]
    off += 4 + morph_count * 23
    camera_count = struct.unpack_from("<i", data, off)[0]
    off += 4
    keys = []
    for _ in range(camera_count):
        keys.append({"frame": struct.unpack_from("<I", data, off)[0], "interp": data[off + 32:off + 56]})
        off += 61
    return keys


def groups_of(interp):
    return [interp[i:i + 4] for i in range(0, 24, 4)]


def semantic_groups_of(interp):
    return [(g[0], g[2], g[1], g[3]) for g in groups_of(interp)]


def interp_problems(keys, curves):
    """逐键逐组把 24 字节与 mmd_tools 的次序对一遍：空 = 一致；否则每条点名键、帧号、组与组内第几字节。"""
    problems = []
    for index, key in enumerate(keys):
        if index >= len(curves):
            problems.append("camera key %d (frame %d) has no declared curve group in the table of this test" %
                            (index, key["frame"]))
            continue
        interp = key["interp"]
        for group, name in enumerate(GROUP_NAMES):
            expected = mmd_tools_pack([curves[index][group]])
            at = group * 4
            got = interp[at:at + 4]
            if got == expected:
                continue
            differ = ",".join(str(at + i) for i in range(4) if got[i:i + 1] != expected[i:i + 1])
            problems.append(
                "camera key %d (frame %d): group %s, bytes %d..%d of the 24: expected %s, got %s"
                " (the bytes that differ: %s)" % (index, key["frame"], name, at, at + 3, hexx(expected), hexx(got),
                                                  differ))
    return problems


class CameraInterpByteOrderTest(unittest.TestCase):
    def test_real_mmd_x_tweak_changes_only_group_0_contiguously(self):
        path = mmd_authored(*CAM_AUTHORED_2_REL)
        keys = camera_keys(path)
        self.assertEqual(len(keys), 2, "this real product has 2 camera keys (it is not the same motion as cam-authored.vmd, do not compare the two files)")
        self.assertEqual(hexx(keys[0]["interp"]), hexx(MMD_DEFAULT_GROUP * 6), "the key at frame 0 is all default")
        block = keys[1]["interp"]
        baseline = MMD_DEFAULT_GROUP * 6
        self.assertEqual(hexx(block[0:4]), "00 7f 7f 00", "the X group was stretched into a reversed S")
        self.assertEqual(hexx(block[4:24]), hexx(MMD_DEFAULT_GROUP * 5), "the other 5 groups must still be default")
        changed = [i for i in range(24) if block[i] != baseline[i]]
        self.assertEqual(changed, [0, 1, 2, 3],
                         "the X change has to land on 4 contiguous bytes (changed %s); the transposed reading gives 0/6/12/18" % changed)

    def test_the_x_golden_block_matches_the_mmd_tools_semantics(self):
        keys = camera_keys(mmd_authored(*CAM_AUTHORED_2_REL))
        self.assertEqual(semantic_groups_of(keys[1]["interp"])[0], (0, 127, 127, 0))

class OurCameraWriterTest(unittest.TestCase):
    """B. 我们的写侧（走 generate_fixtures 这个 CLI 门，输入是 fixtures/specs 的那一份相机规格）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (run mise run build first)")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        proc = subprocess.run([MMDM, "generate_fixtures", "--spec-dir", SPECS, "--output-dir", WORK],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise AssertionError("generate_fixtures --spec-dir failed: %s%s" % (proc.stdout, proc.stderr))

    def test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order(self):
        keys = camera_keys(os.path.join(WORK, CAMERA_SPEC + ".vmd"))
        self.assertEqual(len(CAMERA_TRACK_CURVES), len(keys),
                         "the camera motion this spec writes does not carry the three keys it declares")
        problems = interp_problems(keys, CAMERA_TRACK_CURVES)
        self.assertEqual([], problems, "our writer did not pack the six camera groups in the mmd_tools order:\n" +
                         "\n".join(problems))


class TheIoRoundTripTest(unittest.TestCase):
    """D. 读写互为逆（写 -> load_motion_file 读 -> 逐字段相同），由 io 自检钉。"""

    @unittest.skipUnless(os.path.isfile(IO_SELFTEST), "it needs build/mmdm_io_selftest.exe")
    def test_io_selftest_camera_write_read_round_trip_is_green(self):
        if not os.path.isdir(WORK):
            os.makedirs(WORK, exist_ok=True)
        out_dir = os.path.join(WORK, "io-selftest")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        blob = (proc.stdout or "") + (proc.stderr or "")
        camera_lines = [line for line in blob.splitlines() if "camera" in line.lower()]
        self.assertEqual(proc.returncode, 0,
                         "mmdm_io_selftest went red (the camera-section round trip is in it):\n" +
                         "\n".join(blob.splitlines()[-30:]))
        self.assertNotIn("[FAIL]", blob, "\n".join(camera_lines[-20:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
