#!/usr/bin/env python3
"""票 03（B 段：VMD 读 + 动作进场景 + 畸变输入）的 CLI 缝测试（plan §7：只经 subprocess 跑 mmdm）。

两份**标准件**（都是 tests/ground_truth.py 定位的不可提交资产，**缺 ⇒ 红**、不走 skip）：
  .dsh/tda/miku.pmx        —— 完整人物模型（require_miku()），用来做「轨道是否作用于本实例」的判定
  .dsh/lamb/lamb-long.vmd  —— **真实 MMD 写出的**动作文件（require_lamb()）：219 骨轨 / 15037 骨键 /
                              0 相机 / 0 IK / 末帧 7191；每一条骨键的 64 字节插值块都与规范形状不同，
                              非法名字字段 0 条。它的目标骨架不是 miku（命中 83/219 轨）——
                              读侧会如实发 vmd.bone_tracks_not_in_model / target_model_name_mismatch。
★ lamb 是"动作文件级"标准件，**不是**"能驱动 miku 的动作"（docs/agents/dsh-layout.md §0.1）：
  本文件只判**读侧**（读进来对不对、字节交还对不对），不判求值。

畸变输入一律写到 build/ 下（不进仓库）。VMD 的定长布局（用于造畸变样本）：
  头 30 字节签名 + 20 字节 CP932 模型名；骨键数 int32 在偏移 50；骨键 111 字节（名字 15 字节在前）。

畸变策略（票 03 的实现决定，写在这里免得读代码才明白）：
  文件级损坏（截断、段计数放不下、签名错、整段名字全坏）→ 非零退出 + [FAIL]；
  个别坏记录（真实文件里就有）→ [WARN] + 保留轨道，因为 MMD 自己也读这种文件，拒绝它就等于读不了真实资产。

★ 票 51 ★：本文件原来有三块依赖**第三方**派生的采集现场（第三方模型 + 第三方动作 + 它的烘焙产物）的用例
（`BakedWitnessModelMotionTest`、`WitnessMotionTest` 与「稠密烘焙产物逐键对账」）—— 那是第三方资产（ADR-0005
不可入库）。它们判的性质（逐帧稠密读取、IK 开关轨归属、4 组贝塞尔曲线原样保留、物理标志位警告、
名字命中/不命中）今天**部分**由 lamb 这条读侧用例（`test_real_mmd_asset_matches_the_true_layout`）
与 `tests/test_50_lamb_witness.py` 顶上；**"第三方作者的稀疏动作 + 它只命中某模型的一部分骨"那组
具体事实没有了**（登记见票 51 的登记表）。
"""
import json
import os
import struct
import subprocess
import glob
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD_DIR = os.path.join(ROOT, "build")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402  —— 不可提交资产定位的**唯一**实现（tests/ground_truth.py）

DEFAULT_CURVE = [20, 20, 107, 107]
VMD_HEADER = 50
BONE_KEYFRAME_STRIDE = 111


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)))


def inspect_json(model, motion):
    process = run_mmdm("inspect", "--model", model, "--motion", motion, "--format", "json")
    if process.returncode != 0:
        raise AssertionError("inspect 失败 (%s): %s" % (motion, process.stderr))
    return json.loads(process.stdout)


def write_temp(name, data):
    os.makedirs(BUILD_DIR, exist_ok=True)
    path = os.path.join(BUILD_DIR, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


class MalformedMotionTest(unittest.TestCase):
    """畸变 VMD（截断 / 键数与字节数不符 / 骨名非法字节）→ 非零退出码、不崩溃、[FAIL] 说明原因。

    畸变是在一份**真实 MMD 写出的**动作（lamb，只读）上就地改字节造出来的 —— 与文件来源无关。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.source = gt.require_lamb()
        with open(cls.source, "rb") as handle:
            cls.raw = handle.read()
        # 未变形的基线（用来算"改坏一个名字字段之后轨道数多了几条"，不写死数字）
        cls.baseline = inspect_json(cls.model, cls.source)
        cls.baseline_tracks = cls.baseline["models"][0]["motion"]["bone_track_count"]

    def assert_rejected(self, path, expect_text=None):
        process = run_mmdm("inspect", "--model", self.model, "--motion", path, "--format", "json")
        self.assertNotEqual(process.returncode, 0, "畸变输入必须非零退出: %s" % path)
        self.assertTrue(0 < process.returncode < 0xC0000000, "非正常退出码 %d（崩溃？）" % process.returncode)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)
        if expect_text is not None:
            self.assertIn(expect_text, process.stderr + process.stdout)
        return process

    def test_truncated_to_the_first_half_is_rejected(self):
        self.assert_rejected(write_temp("t03-trunc-half.vmd", self.raw[: len(self.raw) // 2]))

    def test_header_only_is_rejected(self):
        self.assert_rejected(write_temp("t03-vmd-header-only.vmd", self.raw[:VMD_HEADER]))

    def test_empty_is_rejected(self):
        self.assert_rejected(write_temp("t03-vmd-empty.vmd", b""))

    def test_bone_keyframe_count_larger_than_the_file_is_rejected(self):
        # 「键数与字节数不符」：把骨键数改大 10，文件里没有那么多字节。
        broken = bytearray(self.raw)
        struct.pack_into("<i", broken, VMD_HEADER, struct.unpack_from("<i", self.raw, VMD_HEADER)[0] + 10)
        self.assert_rejected(write_temp("t03-vmd-count-plus.vmd", bytes(broken)), expect_text="keyframe")

    def test_bone_keyframe_count_smaller_than_the_file_is_rejected(self):
        broken = bytearray(self.raw)
        struct.pack_into("<i", broken, VMD_HEADER, 3)
        self.assert_rejected(write_temp("t03-vmd-count-minus.vmd", bytes(broken)))

    def test_illegal_cp932_bytes_in_every_bone_name_are_rejected(self):
        # 名字字段全是非法 CP932（0x81 后面跟不能作尾字节的 0x20）→ 文件级损坏，必须拒绝。
        broken = bytearray(self.raw)
        count = struct.unpack_from("<i", self.raw, VMD_HEADER)[0]
        for i in range(count):
            at = VMD_HEADER + 4 + i * BONE_KEYFRAME_STRIDE
            broken[at] = 0x81
            broken[at + 1] = 0x20
        self.assert_rejected(write_temp("t03-vmd-all-bad-names.vmd", bytes(broken)), expect_text="CP932")

    def test_a_few_illegal_cp932_bone_names_warn_but_do_not_reject_the_file(self):
        # 真实资产里就有这种记录（MMD 自己也读它）：所以「个别坏记录」必须是警告而不是整文件失败，
        # 否则我们的读取器读不了真实资产。
        # 注意：不能靠「解码后含 U+FFFD」判断 —— nanoem 的 MultiByteToWideChar 会把它悄悄变成 '・' 或私用区字符。
        broken = bytearray(self.raw)
        broken[VMD_HEADER + 4] = 0x81
        broken[VMD_HEADER + 5] = 0x20
        path = write_temp("t03-vmd-one-bad-name.vmd", bytes(broken))
        process = run_mmdm("inspect", "--model", self.model, "--motion", path, "--format", "json")
        self.assertEqual(process.returncode, 0, process.stderr)
        document = json.loads(process.stdout)
        codes = [warning["code"] for warning in document["warnings"]]
        self.assertIn("vmd.bone_name_not_cp932", codes)
        # 坏记录的那条轨道仍然在（不丢数据），只是匹配不到任何骨：被改坏名字的那个键另起一条新轨道，
        # 所以轨道数 = 基线 + 1（原先那条轨道少一个键）。
        self.assertEqual(document["models"][0]["motion"]["bone_track_count"],
                         self.baseline_tracks + 1)

    def test_bad_signature_is_rejected(self):
        broken = bytearray(self.raw)
        broken[2] = ord("X")
        self.assert_rejected(write_temp("t03-vmd-bad-signature.vmd", bytes(broken)),
                             expect_text="Vocaloid Motion Data")

    def test_model_without_motion_still_works(self):
        # 反过来：不给 --motion 时不能受这些检查影响。
        process = run_mmdm("inspect", "--model", self.model)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("motion: none", process.stdout)


# ---------------------------------------------------------------- 票 10：64 字节插值块的真实布局

# 真实 MMD 布局（与 src/io/vmd_file.cpp 的 put_bone_interpolation、mmd_tools 的 exporter 同一公式）：
# 整块是「21 字节序列的 4 个滑动副本」，通道 ch 的 (x1,y1,x2,y2) 落在 16*ch + {0,4,8,12}。
def interpolation_block_of(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def true_curves_of_block(block):
    """真实布局：通道 ch 的 (x1,y1,x2,y2) 在 16*ch + {0,4,8,12}。"""
    return [tuple(block[16 * ch + stride] for stride in (0, 4, 8, 12)) for ch in range(4)]


def old_curves_of_block(block):
    """票 10 之前 reader 的读法（nanoem 只给前 16 字节、按 stride 1 取列），留作对照。"""
    return [tuple(block[ch + 4 * index] for index in range(4)) for ch in range(4)]


class InterpolationBlockTest(unittest.TestCase):
    """票 10：reader 必须按真实布局给出四条曲线（X/Y 逐位不变，Z/R 不再读到填充字节 0）。"""

    FIXTURES = os.path.join(ROOT, "assets", "fixtures")
    CHANNELS = ("x", "y", "z", "rotation")

    def check_motion(self, model, motion):
        """独立走一遍骨键段（定长 111 字节），与 inspect 的 JSON 逐键对账。"""
        document = inspect_json(model, motion)
        keys = {}
        for track in document["models"][0]["motion"]["bone_tracks"]:
            for key in track["keyframes"]:
                keys[(track["bone_name"], key["frame"])] = key
        with open(motion, "rb") as handle:
            raw = handle.read()
        count = struct.unpack_from("<i", raw, VMD_HEADER)[0]
        checked = 0
        skipped = 0
        non_default = 0
        for index in range(count):
            at = VMD_HEADER + 4 + index * BONE_KEYFRAME_STRIDE
            try:
                name = raw[at:at + 15].split(b"\x00")[0].decode("cp932")
            except UnicodeDecodeError:
                skipped += 1   # 非法 CP932 的名字字段
                continue
            frame = struct.unpack_from("<I", raw, at + 15)[0]
            key = keys.get((name, frame))
            if key is None:
                skipped += 1
                continue
            block = raw[at + 47:at + 111]
            self.assertEqual(len(block), 64)
            got = [tuple(key["interpolation"][channel]) for channel in self.CHANNELS]
            self.assertEqual(got, true_curves_of_block(block), "%s@%d 的曲线不是真实布局" % (name, frame))
            # 回归底线：平移 X / 平移 Y 与票 10 之前的读法逐位相同（滑动副本恰好把它们摆对了）
            old = old_curves_of_block(block)
            self.assertEqual(got[0], old[0], "平移 X 变了（%s@%d）" % (name, frame))
            self.assertEqual(got[1], old[1], "平移 Y 变了（%s@%d）" % (name, frame))
            non_default += 1 if got != [(20, 20, 107, 107)] * 4 else 0
            checked += 1
        return checked, skipped, non_default

    def test_real_mmd_asset_matches_the_true_layout(self):
        """★ 真 MMD 写出的字节 ★ lamb-long.vmd（15037 条骨键）逐键对账。

        ★ 会失败的路径：把读侧的块解码换回票 10 之前的读法（old_curves_of_block）⇒ 立刻红。
        """
        model = gt.require_miku()
        motion = gt.require_lamb()
        checked, skipped, non_default = self.check_motion(model, motion)
        self.assertEqual(checked, 15037, "lamb-long.vmd 的骨键数变了（换了一份文件？）")
        self.assertEqual(skipped, 0, "lamb-long.vmd 的骨名应全部能解码、全部能对上轨道")
        # 按**四条曲线的取值**比：13075/15037 条与默认曲线 (20,20,107,107) 不同。
        # （票 50 记的 15037/15037 是比**整个 64 字节块** —— 剩下那 1962 条的曲线值恰好等于默认，
        # 但块里那 48 个"非参数"位置仍与规范形状不同，读侧照样得原样交还。两个数别混。）
        self.assertEqual(non_default, 13075,
                         "这份真实动作里与默认曲线不同的骨键数变了（换了一份文件？）")

    @staticmethod
    def vmd_segment_counts(path):
        """**从字节自己推**每一段的键数（骨 / 形态 / 相机 / 光照 / 自阴影 / IK）。

        为什么不能用 manifest 的 vmd_kind 当唯一判据：manifest 是**生成器的输出**。若生成器把某份
        模型动作贴错标签，拿声明当判据的测试就会被它骗过去（校验者与被校验者共用同一个假设）——
        所以这里只按 VMD 的分段结构数键，声明只用来**交叉核对**（不一致就红）。
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        counts = {}
        at = VMD_HEADER
        for name, stride in (("bone", BONE_KEYFRAME_STRIDE), ("morph", 23), ("camera", 61), ("light", 28)):
            if at + 4 > len(raw):
                raise AssertionError("%s: 读到 %s 段之前文件就结束了（截断？）" % (path, name))
            counts[name] = struct.unpack_from("<i", raw, at)[0]
            at += 4 + counts[name] * stride
        counts["shadow"] = struct.unpack_from("<i", raw, at)[0]
        if counts["shadow"] != 0:
            raise AssertionError("%s: 自阴影段有 %d 条键 —— 本工具不产出它，本用例的字节步长里也没有它"
                                 % (path, counts["shadow"]))
        at += 4
        counts["ik"] = struct.unpack_from("<i", raw, at)[0]
        return counts

    def test_fixture_motions_match_the_true_layout(self):
        """对样机逐键对账；样机的**类**决定对账什么。

        这条断言原来的前提是「**每份** VMD 都有骨键」，那是**错的前提**（plan 21.4 的更正）：合法的
        VMD 可以只有相机段 —— 在 MMD 里相机动作与模型动作本来就是两个文件（见
        assets/fixtures/README.md 的纪律）。所以这里按类分开：
          * 模型动作（骨键段非空）：逐键对账插值块的真实布局（原来的断言，强度不变）；
          * 相机动作（骨键段为空、相机段非空）：改判「相机段有键 + 骨/形态/IK 段全空」。
        类的判据**从字节推**，再与 manifest 的 vmd_kind 交叉断言；走相机分支的集合必须**恰好**等于
        声明为相机动作的集合（某份模型动作丢了骨键也走不到这条路上）。这属于「旧前提被新事实修掉」，
        不是「数字过期」。
        """
        if not os.path.isdir(self.FIXTURES):
            self.skipTest("fixtures not present (%s)" % self.FIXTURES)
        motions = sorted(glob.glob(os.path.join(self.FIXTURES, "*.vmd")))
        if not motions:
            self.skipTest("fixtures not present (no .vmd in %s)" % self.FIXTURES)

        with open(os.path.join(self.FIXTURES, "manifest.json"), "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        declared_camera = {entry["path"].rsplit("/", 1)[1] for entry in manifest["fixtures"]
                           if entry.get("kind") == "vmd" and entry.get("vmd_kind") == "camera_motion"}

        # 需要一个模型实例才能跑 inspect；样机的骨名大多不在 miku 上 ⇒ 走的是"轨道照名字交还"那条路。
        model = gt.require_miku()
        total = 0
        non_default = 0
        camera_checked = []
        for motion in motions:
            name = os.path.basename(motion)
            counts = self.vmd_segment_counts(motion)
            measured_camera = counts["bone"] == 0 and counts["camera"] > 0
            self.assertEqual(
                "camera_motion" if measured_camera else "model_motion",
                "camera_motion" if name in declared_camera else "model_motion",
                "%s 的类：字节读出来是 %s 动作，manifest 声明的是 %s 动作（生成器贴错标签？）"
                % (name, "相机" if measured_camera else "模型",
                   "相机" if name in declared_camera else "模型"))
            if measured_camera:
                # 相机动作**不是跳过不检查**，而是换一条断言：相机段必须有键、模型通道必须全空。
                self.assertGreater(counts["camera"], 0, motion)
                self.assertEqual(0, counts["bone"], "%s 是相机动作，不许有骨键" % name)
                self.assertEqual(0, counts["morph"], "%s 是相机动作，不许有形态键" % name)
                self.assertEqual(0, counts["ik"], "%s 是相机动作，不许有 IK 段" % name)
                camera_checked.append(name)
                continue
            checked, _skipped, keys_non_default = self.check_motion(model, motion)
            self.assertGreater(checked, 0, motion)
            total += checked
            non_default += keys_non_default

        # 走相机分支的集合必须**恰好**等于声明为相机动作的集合（多一个少一个都红）
        self.assertEqual(sorted(declared_camera), sorted(camera_checked))
        self.assertGreater(total, 0)
        self.assertGreater(non_default, 0, "样机里应当有非默认曲线（否则这条修正没有被覆盖）")

    def test_the_block_formula_round_trips(self):
        # 两条独立实现必须互相印证：按公式写出的块，用真实布局读回来 == 原曲线
        for curves in ([(20, 20, 107, 107)] * 4,
                       [(0, 0, 127, 127), (45, 21, 100, 100), (66, 0, 63, 127), (20, 20, 107, 107)],
                       [(127, 127, 0, 0)] * 4):
            block = interpolation_block_of(curves)
            self.assertEqual(true_curves_of_block(block), [tuple(c) for c in curves])
            # 而且旧读法在这些非默认曲线上确实是错的（Z/R 的 x1 读到 0）
            if curves[2][0] != 0:
                self.assertEqual(old_curves_of_block(block)[2][0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
