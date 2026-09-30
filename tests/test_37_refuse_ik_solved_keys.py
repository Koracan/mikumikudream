#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 37：模型自带 IK 解出来的链节骨 ⇒ 算子核心**点名拒绝**写键/删键（GUI 与 Python 拿到同一条判据）。

## 被测的形状

判据是**结构性**的（票 19 的裁决）：对每条 enabled 的模型自带 IK b，
**骨在该帧的局部旋转由 b 产生**（骨 属于 joints(b) 且 b 在该帧开着；或者骨的**付与量**里混进了链节的
ik_rotate —— skeleton_evaluator.cpp:310），⇒ motion_set_key / motion_delete_key **点名拒绝**，
并说清「怎么办」。**不许**退化成任何浮点比较（pose.rotate != pose.anim_rotate 会过拒，见票 19）。

## 判据（票面那三条）—— 都不是「键里写的几个数」

**(a) 产物字节里那条 IK 的开关状态**：本文件自带一个**独立的 VMD 解析器**（下面 parse_vmd()，
用「解析到文件末尾恰好结束」自校验；不含仓库任何一行代码，也不读实现自己印的数）。
**(b) 键的稠密程度**：同一根链节骨在一个覆盖区间里是每帧一条键，还是只有一条（外插 ⇒ 采样值不是原值）。
**(c) 重放**：dump_bones 逐帧逐骨世界矩阵与源比（容差 1e-5，见 REPLAY_TOL 处的实测注释）。

★ 为什么必须用这三条：票 19 §3 实测过 —— 候选 A（写解算结果）与候选 B（写等价 FK）写进键里的数
**只差浮点末位**，一个「比键值」的判据**两种都会过**。本文件用 CandidateDistinguishingTest 把这件事
**实测出来**：A 与 B 在同一根骨上写的 16 个字节**逐位相同**，而三条判据给出**相反的判决**。

## 三个独立生产者（期望值都不来自被测实现）

1. 本文件自己的 VMD 解析器（parse_vmd）：IK 段开关状态、键的稠密程度、记录槽位；
2. CLI 的 dump_bones：重放（逐帧世界矩阵）；
3. 既有的 collapse / fk_to_ik / ik_takeover 算子：候选 B / C 的产物由它们生产，本票的代码一行都不生产。

跑法：<python> tests/run_all.py（或 cmd //c tools\\test.bat；GUI 那几批要 MMDM_QT_ROOT）
"""
import json
import os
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

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（票 01）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t37_ik_solved_keys")

MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")          # joints(左足ＩＫ) = [左ひざ, 左足]
SOURCE = os.path.join(FIXTURES, "single-leg-ik.vmd")         # 表示枠：0 off / 15 on / 30 off（见下面的自校验）
IK_BONE = "左ひざ"        # 链节（中节）
IK_ROOT = "左足"          # 链节（根节）
IK_HANDLE = "左足ＩＫ"    # IK 骨自己（目标点的载体）
NON_LINK = "左つま先"     # 链节的子孙：它自己的局部里**没有** IK 贡献（世界动了，键承载得住）
# ★ 票 55b ★：主采样器那几条原来读 .dsh/ground/ 下的第三方动作 —— 改读**入库样机** content-rich.vmd
# （票 55a 生成、随仓库走；缺了是**红**，不是 skip）。它为什么够用：IK 开关键 0 关 / 300 开 / 620 关
# ⇒ 帧 518 上 IK 是**开**的（付与子那一条判据的前提），而 センター 在 480..540 上逐 2 帧一条（含 518）。
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")

ON_FRAME = 20        # 这份动作的帧 20：IK **开**
MAX_FRAME = 30
# 重放判据的容差：本机实测（下面 CandidateDistinguishingTest 会打印）候选 B 最差 7.75e-07（折叠的浮点残差），
# 候选 A / C 最差 1.71845198 / 1.28069738（相差 5 个数量级）。取 1e-5：比 B 的残差宽 13 倍、比 A/C 严 5 个数量级。
REPLAY_TOL = 1.0e-5

# VMD 的字节布局（src/io/vmd_file.cpp：签名 30 + 模型名 20 + 骨段计数 4 + 111/条；IK 段 9 + 21*N）
SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5
HEADER = 30 + 20
BONE_STRIDE = 111
IK_HEADER_STRIDE = 9          # 4 帧 + 1 visible + 4 enables 计数
IK_ENABLE_STRIDE = 21         # 20 名字（15 + 5 个 0）+ 1 开/关
MORPH_STRIDE = 23
CAMERA_STRIDE = 61
LIGHT_STRIDE = 28
SELF_SHADOW_STRIDE = 9
# MMD 新建关键帧的**线性**默认曲线（与 tests/test_32_motion_edit.py 的 DEFAULT_CURVES 同一份黄金字节）
DEFAULT_CURVES = ((20, 20, 107, 107),) * 4


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256(path):
    return hashing.sha256_bytes(read_bytes(path))


def run_mmdm(*args):
    return subprocess.run([MMDM] + [str(a) for a in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def output_text(proc):
    return proc.stdout + proc.stderr


def assert_no_product(test, path):
    test.assertFalse(os.path.exists(path), "被拒绝的运行留下了产物：%s" % path)


# ---------------------------------------------------------------------------------------------
# 独立 VMD 解析器（**本文件自己的**一份；自校验：解析到文件末尾恰好结束）
# ---------------------------------------------------------------------------------------------
def canonical_block(curves=DEFAULT_CURVES):
    """规范插值块（layouts: src/io/vmd_file.cpp canonical_bone_interpolation_block，本文件重写一遍）。"""
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = bytearray()
    for row in rows:
        out += bytes(row)
    return bytes(out)


class Vmd(object):
    """独立解析的产物：骨记录（含原始 111 字节与偏移）、IK 段、段边界、文件长度。

    ★ 自校验有两半，缺一不可：读到文件末尾**之外** ⇒ 红（_take），解析完不等于文件长度 ⇒ 红。
    """

    def __init__(self, blob, path="<bytes>"):
        self.path = path
        self.size = len(blob)
        self.blob = blob

        def take(offset, size, what):
            if offset < 0 or offset + size > self.size:
                raise AssertionError(
                    "independent VMD parser reads past the end of %s while reading %s "
                    "(offset %d, size %d, file is %d bytes)" % (self.path, what, offset, size, self.size))
            return offset + size

        offset = take(HEADER, 4, "the bone section count")
        count = struct.unpack_from("<i", blob, HEADER)[0]
        self.bone_records = []          # [(名字, 帧, 原始 111 字节, 记录起点)]
        for index in range(count):
            offset = take(offset, BONE_STRIDE, "bone record %d" % index)
            start = offset - BONE_STRIDE
            raw = blob[start:start + BONE_STRIDE]
            self.bone_records.append((raw[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                                      struct.unpack_from("<I", raw, 15)[0], raw, start))
        self.bone_end = offset

        def section(offset, stride, what):
            offset = take(offset, 4, "the %s count" % what)
            length = struct.unpack_from("<i", blob, offset - 4)[0]
            if length < 0:
                raise AssertionError("independent VMD parser: negative %s count %d in %s"
                                     % (what, length, self.path))
            return take(offset, stride * length, "the %s section" % what)

        offset = section(offset, MORPH_STRIDE, "morph")
        offset = section(offset, CAMERA_STRIDE, "camera")
        offset = section(offset, LIGHT_STRIDE, "light")
        offset = section(offset, SELF_SHADOW_STRIDE, "self shadow")

        offset = take(offset, 4, "the ik section count")
        ik_count = struct.unpack_from("<i", blob, offset - 4)[0]
        if ik_count < 0:
            raise AssertionError("independent VMD parser: negative ik count %d in %s" % (ik_count, self.path))
        self.ik_records = []            # [(IK 骨名, 帧, visible, enabled)]
        self.ik_tracks = {}             # 骨名 -> [(帧, enabled)]
        for index in range(ik_count):
            start = offset
            offset = take(offset, IK_HEADER_STRIDE, "ik record %d" % index)
            frame = struct.unpack_from("<I", blob, start)[0]
            visible = blob[start + 4]
            enables = struct.unpack_from("<i", blob, start + 5)[0]
            if enables < 0:
                raise AssertionError("independent VMD parser: negative ik enable count %d in %s"
                                     % (enables, self.path))
            for k in range(enables):
                entry = offset + IK_ENABLE_STRIDE * k
                take(entry, IK_ENABLE_STRIDE, "ik enable %d of record %d" % (k, index))
                name = blob[entry:entry + 20].split(b"\x00", 1)[0].decode("cp932", "replace")
                enabled = blob[entry + 20]
                self.ik_records.append((name, frame, visible, enabled))
                self.ik_tracks.setdefault(name, []).append((frame, enabled))
            offset += IK_ENABLE_STRIDE * enables
        self.ik_end = offset
        # ★ 自校验的另一半：解析必须**恰好**落在文件末尾（多一个字节都红）
        assert offset == len(blob), (
            "independent VMD parser did not end exactly at EOF for %s: parsed %d bytes, file is %d bytes"
            % (path, offset, len(blob)))

    def keys_of(self, bone):
        return sorted(frame for name, frame, _raw, _off in self.bone_records if name == bone)

    def record_of(self, bone, frame):
        for name, rec_frame, raw, offset in self.bone_records:
            if name == bone and rec_frame == frame:
                return raw, offset
        return None, None


def parse_vmd(path):
    return Vmd(read_bytes(path), path)


def with_bone_count(blob, count):
    return blob[:HEADER] + struct.pack("<i", count) + blob[HEADER + 4:]


def make_record(name, frame, position, rotation, block):
    def fixed(text, size):
        raw = text.encode("cp932")
        assert len(raw) <= size, text
        return raw + b"\x00" * (size - len(raw))
    return (fixed(name, 15) + struct.pack("<I", frame) + struct.pack("<3f", *position)
            + struct.pack("<4f", *rotation) + block)


def splice_records(blob, records):
    """把 records 追加在骨段末尾（= 同轨没有源键时的槽位：整段之后，见票 32 的记录脚本）。"""
    parsed = Vmd(blob)
    return Vmd(with_bone_count(blob[:parsed.bone_end] + b"".join(records) + blob[parsed.bone_end:],
                               len(parsed.bone_records) + len(records)))


# ---------------------------------------------------------------------------------------------
# 重放（judge (c)）：dump_bones 逐帧逐骨世界矩阵
# ---------------------------------------------------------------------------------------------
def dump_world(tag, model, motion):
    out = os.path.join(ensure_work(), tag + ".jsonl")
    if os.path.exists(out):
        os.remove(out)
    proc = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", "0", "--end", str(MAX_FRAME),
                    "--output", out)
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed for %s:\n%s" % (motion, output_text(proc)))
    table = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            table[(row["frame"], row["bone"])] = [float(v) for v in row["m"]]
    return table


def replay_verdict(reference, product):
    """(变了多少帧, 最差 |Δ世界矩阵|, 最差的位置)；一帧只要**任一骨**超过 REPLAY_TOL 就算变了。"""
    worst = 0.0
    worst_at = None
    changed = []
    frames = sorted({frame for frame, _bone in reference})
    for frame in frames:
        frame_worst = 0.0
        for key, ref in reference.items():
            if key[0] != frame or key not in product:
                continue
            value = max(abs(a - b) for a, b in zip(ref, product[key]))
            if value > worst:
                worst = value
                worst_at = key
            frame_worst = max(frame_worst, value)
        if frame_worst > REPLAY_TOL:
            changed.append(frame)
    return changed, worst, worst_at


# ---------------------------------------------------------------------------------------------
# 4x4（行主序，平移在 3/7/11）—— 只用来从两份 dump 里把「骨**自己的局部**变换」解出来
# ---------------------------------------------------------------------------------------------
def mat_mul(a, b):
    out = [0.0] * 16
    for row in range(4):
        for col in range(4):
            out[row * 4 + col] = sum(a[row * 4 + k] * b[k * 4 + col] for k in range(4))
    return out


def mat_inverse_rigid(m):
    """刚体变换的逆：R^T | -R^T t（dump 出来的世界矩阵的旋转部分是正交的）。"""
    out = [0.0] * 16
    for row in range(3):
        for col in range(3):
            out[row * 4 + col] = m[col * 4 + row]
    for row in range(3):
        out[row * 4 + 3] = -(out[row * 4 + 0] * m[3] + out[row * 4 + 1] * m[7] + out[row * 4 + 2] * m[11])
    out[15] = 1.0
    return out


def local_from_world(parent_world, child_world):
    return mat_mul(mat_inverse_rigid(parent_world), child_world)


# ---------------------------------------------------------------------------------------------
class IndependentParserTest(unittest.TestCase):
    """判据的判据之一：我的解析器自己先被钉住（含「解析到文件末尾恰好结束」这条自校验的**会红的路径**）。"""

    def test_it_ends_exactly_at_eof_on_the_fixture_and_on_the_library_prototype(self):
        for path, size in ((SOURCE, 569), (CONTENT_MOTION, 13373)):
            with self.subTest(path=os.path.basename(path)):
                parsed = parse_vmd(path)
                self.assertEqual(parsed.ik_end, size, "%s 的解析没有落在已知长度上" % path)
                self.assertEqual(parsed.size, size)

    def test_the_eof_self_check_has_teeth(self):
        """反证：解析器自校验的两半各有一条会红的路径（读越界 / 解析完不等于文件长度）。"""
        blob = read_bytes(SOURCE)
        for label, mutated, needle in (
                ("truncated by one byte", blob[:-1], "reads past the end of"),
                ("one byte past the end", blob + b"\x00", "did not end exactly at EOF")):
            with self.subTest(mutation=label):
                with self.assertRaises(AssertionError) as caught:
                    Vmd(mutated, "<mutated>")
                self.assertIn(needle, str(caught.exception), "%s：红的理由不对" % label)

    def test_the_fixture_ik_track_is_independently_0_off_15_on_30_off(self):
        """期望值来自**文件字节**（我的解析器），并与 loader 自己的计数（mmdm inspect）对得上。"""
        parsed = parse_vmd(SOURCE)
        self.assertEqual(parsed.ik_tracks.get("左足ＩＫ"), [(0, 0), (15, 1), (30, 0)],
                         "样机的表示枠不再是 0=off / 15=on / 30=off ⇒ 本票的前提变了")
        proc = run_mmdm("inspect", "--model", MODEL, "--motion", SOURCE)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertIn("ik_track '左足ＩＫ' keyframes=3", output_text(proc), "loader 与我的解析器对条数不一致")
        self.assertIn("links=2", output_text(proc), "这条 IK 的链节数不再是 2")


class RefusalTest(unittest.TestCase):
    """拒绝一侧：rc（execute 的算子级拒绝 = 1）、**点名文本**、**不留产物**，三件一起判。"""

    @classmethod
    def setUpClass(cls):
        cls.blob = read_bytes(SOURCE)
        cls.sha_before = hashing.sha256_bytes(cls.blob)

    def _refuse(self, name, args, needles):
        work = ensure_work()
        out = os.path.join(work, name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm(*args, "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, "%s：rc 不是算子级拒绝的 1：\n%s" % (name, text))
        for needle in needles:
            self.assertIn(needle, text, "%s：没有点名 %r：\n%s" % (name, needle, text))
        assert_no_product(self, out)
        self.assertEqual(sha256(SOURCE), self.sha_before, "%s：源文件被动过" % name)
        return text

    def test_a_rotation_on_a_link_at_an_on_frame_is_refused_by_name(self):
        text = self._refuse("set-knee-on", [
            "motion_set_key", "--model", MODEL, "--motion", SOURCE,
            "--bone", IK_BONE, "--frame", str(ON_FRAME), "--rotation", "0,0,0.5,0.8660254"],
            ["motion_set_key", "'左ひざ'", "index 2", "frame 20", "'左足ＩＫ'", "model's own IK",
             "SWITCHED ON", "joints:", "'左足'", "'左足首'",
             "WHAT TO DO", "translate handle", "fk_to_ik", "ik_takeover", "collapse", "Nothing was written"])
        # 「怎么办」那两条必须**同时**在：抓 IK 骨自己的手柄 + 整段折叠
        self.assertIn("fold this segment into PURE FK", text)

    def test_the_same_bone_at_an_off_frame_is_allowed_and_the_key_lands(self):
        """正控：唯一变量是**这一帧的 IK 开关**（帧 0 / 12 / 30 都关着）。"""
        for frame in (0, 12, 30):
            with self.subTest(frame=frame):
                out = os.path.join(ensure_work(), "set-knee-off-%d.vmd" % frame)
                if os.path.exists(out):
                    os.remove(out)
                proc = run_mmdm("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", IK_BONE,
                                "--frame", str(frame), "--rotation", "0,0,0.5,0.8660254", "--output", out)
                self.assertEqual(proc.returncode, 0, output_text(proc))
                self.assertTrue(os.path.exists(out), "允许了却没写产物")
                product = parse_vmd(out)
                self.assertEqual(product.keys_of(IK_BONE), [frame], "帧 %d 的键没有落在那根骨上" % frame)
                self.assertEqual(product.ik_tracks, parse_vmd(SOURCE).ik_tracks,
                                 "允许的那条路不该动 IK 段（帧 %d）" % frame)

    def test_a_translation_only_on_a_link_at_an_on_frame_is_allowed_and_says_why(self):
        """位置/旋转**分开判**：MMD 的 IK 只给链节贡献**局部旋转** ⇒ 平移键承载得住。"""
        out = os.path.join(ensure_work(), "set-knee-on-translate.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", IK_BONE,
                        "--frame", str(ON_FRAME), "--translation", "0.125,-0.25,0.5", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("ik_link_translation_only", text, "允许的那条路没有把理由说出来：\n%s" % text)
        self.assertIn("'左足ＩＫ'", text)
        product = parse_vmd(out)
        raw, _offset = product.record_of(IK_BONE, ON_FRAME)
        self.assertIsNotNone(raw, "平移键没有落在那根骨上")
        self.assertEqual(struct.unpack_from("<3f", raw, 19), (0.125, -0.25, 0.5))
        # 没给 --rotation ⇒ 插入的键取该帧的采样值（这份动作里 左ひざ 一条键都没有 ⇒ 单位四元数）
        self.assertEqual(struct.unpack_from("<4f", raw, 31), (0.0, 0.0, 0.0, 1.0))
        self.assertEqual(product.ik_tracks, parse_vmd(SOURCE).ik_tracks, "允许的那条路不该动 IK 段")

    def test_a_delete_on_a_link_at_an_on_frame_is_refused_even_though_a_key_is_there(self):
        """删键没有分量可拆（一条记录同时带平移与旋转）⇒ 拒；而 IK **关着**的那一帧同样的删除允许。"""
        work = ensure_work()
        # 手工样机：源字节 + 左ひざ 的两条记录（帧 12 = IK 关、帧 20 = IK 开）
        records = [make_record(IK_BONE, 12, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), canonical_block()),
                   make_record(IK_BONE, 20, (0.0, 0.0, 0.0), (0.0, 0.0, 0.5, 0.8660254), canonical_block())]
        hand_blob = splice_records(self.blob, records).blob
        hand = os.path.join(work, "knee-keys.vmd")
        with open(hand, "wb") as handle:
            handle.write(hand_blob)
        self.assertEqual(parse_vmd(hand).keys_of(IK_BONE), [12, 20], "手工样机没造出两根键")
        refused = os.path.join(work, "delete-knee-on.vmd")
        if os.path.exists(refused):
            os.remove(refused)
        proc = run_mmdm("motion_delete_key", "--model", MODEL, "--motion", hand, "--bone", IK_BONE,
                        "--frame", str(ON_FRAME), "--output", refused)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        for needle in ("motion_delete_key", "refusing to delete", "'左ひざ'", "frame 20", "'左足ＩＫ'",
                       "carries BOTH the translation and the rotation", "WHAT TO DO", "Nothing was written"):
            self.assertIn(needle, text, "没有点名 %r：\n%s" % (needle, text))
        assert_no_product(self, refused)
        # 正控：同一份手工样机、同一根骨，IK 关着的那一帧删得掉
        allowed = os.path.join(work, "delete-knee-off.vmd")
        if os.path.exists(allowed):
            os.remove(allowed)
        proc = run_mmdm("motion_delete_key", "--model", MODEL, "--motion", hand, "--bone", IK_BONE,
                        "--frame", "12", "--output", allowed)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertEqual(parse_vmd(allowed).keys_of(IK_BONE), [20], "帧 12 的删除没有生效（正控）")
        self.assertEqual(len(parse_vmd(allowed).bone_records), len(Vmd(hand_blob).bone_records) - 1)

    def test_a_bone_that_is_not_a_link_is_allowed(self):
        """不是链节 ⇒ 允许（左つま先 是链节的**子孙**：世界跟着动，但它自己的局部里没有 IK 贡献）。"""
        out = os.path.join(ensure_work(), "set-toe.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", NON_LINK,
                        "--frame", str(ON_FRAME), "--rotation", "0,0,0.5,0.8660254", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertEqual(parse_vmd(out).keys_of(NON_LINK), [ON_FRAME])
        self.assertNotIn("ik_link_translation_only", output_text(proc), "非链节骨不该打那条链节的说明")


class MainSamplerTest(unittest.TestCase):
    """主样机（.dsh/tda/miku.pmx + 入库样机 content-rich.vmd）：付与子必须也在拒绝集里，非链节骨不受影响。

    模型 = require_miku()（第三类资产：**缺 ⇒ 红**，不是 skip）；动作 = 入库样机（随仓库走 ⇒ 缺了也是红）。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.motion = CONTENT_MOTION
        cls.frame = 518

    def _product(self, name):
        out = os.path.join(ensure_work(), name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        return out

    def test_an_append_child_of_a_link_is_refused_and_the_message_names_the_append_chain(self):
        """★ tech lead 的补充（票 19 的 R2）：付与親是链节的付与子也必须拒（它的付与量里混着 ik_rotate）。"""
        out = self._product("miku-append-child")
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.motion, "--bone", "左ひざD",
                        "--frame", str(self.frame), "--rotation", "0,0,0.5,0.8660254", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        for needle in ("'左ひざD'", "through append", "'左ひざ'", "'左足ＩＫ'", "SWITCHED ON", "WHAT TO DO",
                       "Nothing was written"):
            self.assertIn(needle, text, "没有点名 %r：\n%s" % (needle, text))
        assert_no_product(self, out)

    def test_the_same_append_child_accepts_a_translation_only_key(self):
        out = self._product("miku-append-child-translate")
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.motion, "--bone", "左ひざD",
                        "--frame", str(self.frame), "--translation", "0.5,-0.25,0.125", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("ik_link_translation_only", text, text)
        self.assertTrue(os.path.exists(out), "允许了却没写产物")

    def test_a_bone_that_is_not_a_link_is_allowed_on_the_main_sampler(self):
        """センター / 頭：既不是链节也不是付与子 ⇒ 现状不变（允许）。"""
        for bone, tag in (("センター", "center"), ("頭", "head")):
            with self.subTest(bone=bone):
                out = self._product("miku-non-link-" + tag)
                proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.motion, "--bone", bone,
                                "--frame", str(self.frame), "--rotation", "0,0,0.5,0.8660254", "--output", out)
                self.assertEqual(proc.returncode, 0, output_text(proc))
                self.assertTrue(os.path.exists(out), "允许了却没写产物（%s）" % bone)


class CandidateDistinguishingTest(unittest.TestCase):
    """★ 判据必须能把两个候选区分开（票 19 §3 的教训，票 37 的票面）★

    三个产物，同一根链节骨 左ひざ 在帧 20 上：
      * **A**（本文件手工造）：把 B 写下的那 16 个字节**原样**当作一条**稀疏**键写进去，而产物里那条 IK
        **还开着** ⇒ 消费者重放时再解一遍，算出别的姿势；
      * **B**（既有算子造，collapse --pmx_ik_fold on）：同一批数写成**整段稠密**键 + 那条 IK **整段关掉**；
      * **C**（既有算子造，collapse --pmx_ik_fold off）：稀疏键 + 只在编辑帧让位。

    判据 (a)(b)(c) 对 A/C 红、对 B 绿；而「比键值」这条判据对三者**都过**（A 与 B 在帧 20 的 16 个字节
    **逐位相同**）—— 这就是「拿键值当判据两种候选都会过」的可执行版本。
    """

    @classmethod
    def setUpClass(cls):
        work = ensure_work()
        cls.source_world = dump_world("t37-source", MODEL, SOURCE)
        cls.fold_on = os.path.join(work, "fold-on.vmd")
        cls.fold_off = os.path.join(work, "fold-off.vmd")
        # 既有算子：fk_to_ik + ik_takeover + collapse（本票的代码一行都不参与）
        for suffix, takeover_args, fold, output in (
                ("", ["--frames", "all"], "on", cls.fold_on),
                (".sparse", ["--frame", str(ON_FRAME)], "off", cls.fold_off)):
            graph = os.path.join(work, "chain" + suffix + ".graph")
            for path in (graph, output):
                if os.path.exists(path):
                    os.remove(path)
            converted = run_mmdm("fk_to_ik", "--model", MODEL, "--chain", "左足,左ひざ", "--end", "左足首",
                                 "--bindings", graph)
            assert converted.returncode == 0, output_text(converted)
            marked = run_mmdm("ik_takeover", "--model", MODEL, "--motion", SOURCE, "--bindings", graph,
                              *takeover_args)
            assert marked.returncode == 0, output_text(marked)
            collapsed = run_mmdm("collapse", "--model", MODEL, "--motion", SOURCE, "--bindings", graph,
                                 "--pmx_ik_fold", fold, "--output", output)
            assert collapsed.returncode == 0, output_text(collapsed)
        cls.fold_on_vmd = parse_vmd(cls.fold_on)
        cls.fold_off_vmd = parse_vmd(cls.fold_off)
        # A：把 B 在帧 20 写下的那 16 个字节**原样**搬进一条稀疏键（IK 段一个字都不动 ⇒ 那条 IK 还开着）
        b_raw, _offset = cls.fold_on_vmd.record_of(IK_BONE, ON_FRAME)
        assert b_raw is not None, "折叠产物里没有 左ひざ@20"
        cls.b_rotation_bytes = b_raw[31:47]
        cls.product_a = os.path.join(work, "candidate-a.vmd")
        with open(cls.product_a, "wb") as handle:
            handle.write(splice_records(read_bytes(SOURCE), [b_raw]).blob)
        cls.a_vmd = parse_vmd(cls.product_a)

    # ---- 判据 (a)：产物字节里那条 IK 的开关状态（独立解析器读）----
    def judge_ik_switch(self, parsed):
        """返回「那条 IK 仍然**开着**」的帧号清单（空 = 这个判据过）。"""
        return [frame for frame, enabled in parsed.ik_tracks.get(IK_HANDLE, []) if enabled]

    # ---- 判据 (b)：键的稠密程度 ----
    def judge_density(self, parsed):
        """返回「没有做到整段稠密」的链节骨清单（空 = 这个判据过）。"""
        missing = []
        for bone in (IK_ROOT, IK_BONE):
            if parsed.keys_of(bone) != list(range(0, MAX_FRAME + 1)):
                missing.append(bone)
        return missing

    # ---- 判据 (c)：重放 ----
    def judge_replay(self, tag, product):
        return replay_verdict(self.source_world, dump_world(tag, MODEL, product))

    def test_the_three_judges_pass_the_folded_product_and_fail_the_other_two(self):
        verdicts = {}
        for name, parsed, product in (("A", self.a_vmd, self.product_a),
                                      ("B", self.fold_on_vmd, self.fold_on),
                                      ("C", self.fold_off_vmd, self.fold_off)):
            changed, worst, worst_at = self.judge_replay("t37-replay-" + name, product)
            verdicts[name] = (self.judge_ik_switch(parsed), self.judge_density(parsed), changed, worst, worst_at)
            print("T37 CANDIDATE %s: ik_still_on=%s links_not_dense=%s frames_over_tol=%d/%d worst=%.9g at %s"
                  % (name, verdicts[name][0], verdicts[name][1], len(changed), MAX_FRAME + 1, worst, worst_at))
        # B：三条判据全过
        self.assertEqual(verdicts["B"][0], [], "B 的产物里那条 IK 还开着（整段让位没发生）")
        self.assertEqual(verdicts["B"][1], [], "B 的产物里链节轨不是整段稠密")
        self.assertEqual(verdicts["B"][2], [], "B 的产物重放对不上源（> %g）" % REPLAY_TOL)
        self.assertLessEqual(verdicts["B"][3], REPLAY_TOL)
        # A：有一条 IK 还开着 + 链节轨不稠密 + 重放漂了 31/31（0.7 量级）
        self.assertEqual(verdicts["A"][0], [15], "A 的产物里那条 IK 的开关状态不是「原样不动」")
        self.assertEqual(verdicts["A"][1], [IK_ROOT, IK_BONE], "A 的链节轨居然稠密了")
        self.assertEqual(len(verdicts["A"][2]), MAX_FRAME + 1, "A 的重放没有全帧漂")
        self.assertGreater(verdicts["A"][3], 0.1, "A 的最差漂移量级不对")
        # C：只在编辑帧让位 ⇒ (a)/(b) 也红
        self.assertNotEqual(verdicts["C"][0], [], "C 的产物里那条 IK 在别的帧还开着（只在帧 20 让位）")
        self.assertEqual(verdicts["C"][1], [IK_ROOT, IK_BONE], "C 的链节轨居然稠密了")
        self.assertGreater(len(verdicts["C"][2]), 0, "C 的重放没有漂")

    def test_a_key_value_judge_cannot_tell_a_from_b(self):
        """★ 票 19 §3 ★：A 与 B 在同一根骨、同一帧上写下的 16 个字节**逐位相同** ⇒ 比键值的判据两者都过。"""
        a_raw, _offset = self.a_vmd.record_of(IK_BONE, ON_FRAME)
        self.assertIsNotNone(a_raw)
        self.assertEqual(a_raw[31:47], self.b_rotation_bytes,
                         "候选 A 与 B 在 左ひざ@20 上写的数不再是同一批 ⇒ 这条演示的前提变了")
        # 而两条判据（IK 开关状态 / 稠密程度）对它们给出**相反**的判决
        self.assertNotEqual(self.judge_ik_switch(self.a_vmd), self.judge_ik_switch(self.fold_on_vmd))
        self.assertNotEqual(self.judge_density(self.a_vmd), self.judge_density(self.fold_on_vmd))

    def test_the_density_and_switch_judges_have_a_third_opinion(self):
        """判据 (b) 的牙口：C 的「只在编辑帧让位」形状必须与 B 的「整段让位」分开（票 19 的假绿）。"""
        self.assertEqual(self.judge_density(self.fold_off_vmd), [IK_ROOT, IK_BONE])
        self.assertEqual(self.fold_off_vmd.keys_of(IK_BONE), [ON_FRAME],
                         "fold-off 形状变了（票 19 记的是各 1 键 @20）")
        self.assertEqual(self.fold_on_vmd.keys_of(IK_BONE), list(range(0, MAX_FRAME + 1)),
                         "fold-on 形状变了（票 19 记的是 0..30 稠密）")


class CarrierPremiseTest(unittest.TestCase):
    """票 37 换了 tests/test_32_motion_edit.py 那一条的被编辑骨（左足 -> 左つま先）：**前提**必须逐条保住。

    (a) 这份动作里没有 左つま先 的轨；(b) 它**自己的局部**变换里没有模型自带 IK 的贡献 —— 证据是
    「IK 全开 / 全关两份动作里，它与父骨的**相对**变换逐位相同」（父的世界^-1 × 子的世界 = 子自己的局部），
    并且对照 左ひざ 必须**不同**（否则这条检查是空的）；(c) 它不是付与子（loader 的 inspect 说这份模型
    一根付与骨都没有）；(d) 帧 15 上一条键都没有。
    """

    PARENTS = ((NON_LINK, "左足首"), (IK_BONE, "左足"))   # inspect: 左つま先 parent=3 / 左ひざ parent=1

    def test_the_new_carrier_keeps_the_premise(self):
        parsed = parse_vmd(SOURCE)
        self.assertEqual(parsed.keys_of(NON_LINK), [], "(a) 源动作里 左つま先 居然有轨")
        self.assertIsNone(parsed.record_of(NON_LINK, 15)[0], "(d) 帧 15 上居然有 左つま先 的键")
        proc = run_mmdm("inspect", "--model", MODEL, "--motion", SOURCE)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertNotRegex(text, r"append_parent=[0-9]",
                            "(c) 这份模型里出现付与骨了 ⇒ 「不是付与子」这条前提要重判")
        # (b) 相对变换 = 子骨自己的局部变换
        on = dump_world("t37-premise-on", MODEL, os.path.join(FIXTURES, "ik-toggle-on-nocam.vmd"))
        off = dump_world("t37-premise-off", MODEL, os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd"))
        diffs = {}
        for bone, parent in self.PARENTS:
            worst = 0.0
            for frame in range(0, MAX_FRAME + 1):
                a = local_from_world(on[(frame, parent)], on[(frame, bone)])
                b = local_from_world(off[(frame, parent)], off[(frame, bone)])
                worst = max(worst, max(abs(x - y) for x, y in zip(a, b)))
            diffs[bone] = worst
        print("T37 CARRIER premise: max |delta local| over the IK on/off pair = " + json.dumps(diffs))
        self.assertLess(diffs[NON_LINK], 1.0e-5, "(b) 左つま先 的局部里居然有 IK 贡献 ⇒ 它不是干净载体")
        self.assertGreater(diffs[IK_BONE], 1.0e-2, "(b) 的对照失效：左ひざ 的局部里居然没有 IK 贡献")


if __name__ == "__main__":
    unittest.main()
