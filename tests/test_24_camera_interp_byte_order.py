#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 24：相机键 24 字节插值块的**组内字节序** = (x1, x2, y1, y2)。

写侧曾按直觉写成 (x1, y1, x2, y2)：于是默认（线性）曲线在文件里成了 `14 14 6b 6b`，
而真实 MMD 与 mmd_tools 写的是 `14 6b 14 6b`（组内第 2、3 字节被换位：y1 <-> x2）。

证据（两条独立代码路径 + 真实产物）：
  1. mmd_tools（社区标准实现，本机装在 Blender 5.2 的 extensions 里）：
     * 导出侧 `core/vmd/exporter.py::__exportCameraAnimation`：语义控制点是 ((x1,y1),(x2,y2))，
       逐组打成 `ix[0][0], ix[1][0], ix[0][1], ix[1][1]` ⇒ 文件里每组 4 字节 = **(x1, x2, y1, y2)**；
     * 导入侧 `core/vmd/importer.py:716`：`interp[idx:idx+4:2] + interp[idx+1:idx+4:2]` = 取字节 0,2,1,3
       ⇒ 还原成 (x1, y1, x2, y2)。两条路径互相独立，且互为逆。
  2. 「MMD 的相机默认插值 = 线性」这条事实 + 默认块的字节：线性在语义上是 (x1,y1,x2,y2)=(20,20,107,107)；
     文件里的 `14 6b 14 6b` = (20,107,20,107) **只有**按 (x1,x2,y1,y2) 读才能得到它。
     另一种读法会解出 P1=(20,107)、P2=(20,107) 的 S 形 —— 与「默认是线性」矛盾。
  3. 真实 MMD v9.32 的相机动作（用户导出，字节与 sha256 见下）。

真实产物（本文件把它们的字节写死成黄金值）★ 票 52：读**库内**副本（票 48 零改动入库）★：
  * `assets/mmd-authored/cam-authored.vmd`
    sha256 63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063
    5 个相机键，6 组插值**全部**是 `14 6b 14 6b` = (20,107,20,107) ⇒ 按 (x1,x2,y1,y2) 解出线性默认。
  * `assets/mmd-authored/cam-authored-2.vmd`
    sha256 f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55
    用户在 MMD 的相机插值面板把 X 拉成反 S 后导出：帧 20 那个键**只有第 0 组**（连续 4 字节）
    从 `14 6b 14 6b` 变成 `00 7f 7f 00`，其余 5 组不变 ⇒ 组序 = X, Y, Z, 旋转, 距离, FOV。
    ⚠️ `00 7f 7f 00` 交换中间两字节后是同一个串（回文）⇒ **它对组内字节序没有判别力**，只证明组序；
    组内字节序由上面第 1、2 条支撑。它同时也否掉了「按列/转置」的读法：单通道的改动落在**连续 4 字节**上，
    而不是转置读法会给出的字节 0/6/12/18。
    （那份文件与 cam-authored.vmd 不是同一套相机动作（2 键 vs 5 键、位置不同），所以两份之间不做任何对比。）

本文件的断言：
  A. 外部字节：上面两份真实产物（先核 sha256）的 24 字节块必须与 mmd_tools 的打包规则一致；
  B. 我们的写侧：`generate_fixtures` 这个 CLI 门产出的相机键，其 24 字节必须等于**把
     fixture 声明的语义元组按 mmd_tools 规则手算出来**的期望（期望是写死的常量，不是调用写侧算出来的）；
  C. 判别力自检（反证）：旧顺序会把默认块写成 `14 14 6b 6b` ≠ `14 6b 14 6b`
     ⇒ 把重排去掉时本文件必须红，且错误信息里能看到 `14 14 6b 6b`；
  D. 读写互为逆：由 `build/mmdm_io_selftest.exe` 钉（写 VMD -> load_motion_file 读回 -> 逐字段比对）。

相机插值曲线目前**没有 CLI 出口**（`inspect` 的 camera_keyframes 不打印插值），所以读写往返只在
io 自检里做；本文件的 D 段在自检二进制存在时把它一起跑掉。

不受本票影响：骨骼键的 64 字节滑窗块（那套布局已与 mmd_tools 的 __getVMDBoneInterpolation 和真实产物
那份第三方动作见证 逐字节对齐）；以及「模型动作该不该带相机帧」——那是约定问题（plan 21.5 已由用户裁决），
本文件只钉**格式**：既然写了相机键，24 字节块的组内字节序必须是 (x1, x2, y1, y2)。

跑法：<python> tests/run_all.py（或 cmd /c tools\\test.bat）
"""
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

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
WORK = os.path.join(ROOT, "build", "t24_camera_interp")
# ★ 票 52：改读**库内**（assets/mmd-authored/）★ —— 票 48 已把那两份零改动入库，本文件**不再**
# import ground_truth：那份采集现场从此不是本套件的依赖（换机器也跑得起来，0 skip）。
# 库内文件**必须真在**：缺了 = 这棵树不完整 ⇒ AssertionError ⇒ **红**（不是 skip）。
# 教训（票据里记的）：本文件曾自己写 `join(dirname(dirname(ROOT)), "ground", ...)`（第二份定位实现），
# 在仓库根上会解析到仓库的**父目录** ⇒ 这几条用例永远 skip —— 现在连那套定位都不需要了。
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
CAM_AUTHORED_SHA = "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063"
CAM_AUTHORED_2_SHA = "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55"
# 库内副本根（票 52）。判据没改：sha256 钉 + 24 字节块逐字节断言照旧。
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(*relparts):
    """要一份库内的真实 MMD 产物（路径相对 assets/mmd-authored/）：**缺了就是红**，不是 skip。

    库内字节随仓库走（票 48 零改动入库）⇒ 不依赖任何本机采集现场，"干净克隆 ⇒ 响亮 skip"
    那条针对 `.dsh/` 下第三方采集的纪律不适用：它不在 = 这棵树不完整。
    """
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
            % path)
    return path


# MMD 的相机默认（线性）曲线：语义 (x1,y1,x2,y2)=(20,20,107,107) 在文件里的每组 4 字节。
MMD_DEFAULT_GROUP = bytes((20, 107, 20, 107))        # "14 6b 14 6b"
# 修前那条顺序（(x1,y1,x2,y2) 直接排）写出的同一组。只用于判别力自检。
LEGACY_INTUITIVE_GROUP = bytes((20, 20, 107, 107))   # "14 14 6b 6b"
DEFAULT_CURVE = (20, 20, 107, 107)

# 样机里相机轨的 6 条曲线（语义元组 (x1,y1,x2,y2)），逐字抄自
# src/fixtures/fixture_specs.cpp::add_camera_track（第 315-367 行；本文件只读它，不改它）。
# 三个键的曲线与帧号无关（mid = last_frame/2），所以 7 份样机里的期望字节是同一套。
FIXTURE_CAMERA_CURVES = [
    [DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, (12, 44, 88, 100), DEFAULT_CURVE],
    [(8, 12, 96, 100), (30, 5, 118, 90), DEFAULT_CURVE, (64, 8, 95, 96), (12, 44, 88, 100), (100, 2, 8, 120)],
    [DEFAULT_CURVE, DEFAULT_CURVE, (40, 60, 60, 40), DEFAULT_CURVE, (126, 1, 1, 126), DEFAULT_CURVE],
]
FIXTURE_VMDS = [
    "single-body-drop.vmd",
    "single-joint-pendulum.vmd",
    "chain-hang.vmd",
    "single-leg-ik.vmd",
    "append-chain.vmd",
    "collision-pair.vmd",
    "pmx21-soft-body.vmd",
]


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def hexx(data):
    """`14 6b 14 6b` —— 失败信息里要能直接看见字节。"""
    return " ".join("%02x" % b for b in data)


def mmd_tools_pack(curves):
    """mmd_tools/exporter.py::__exportCameraAnimation 的打包：((x1,y1),(x2,y2)) -> 字节 (x1, x2, y1, y2)。"""
    out = bytearray()
    for (x1, y1, x2, y2) in curves:
        out += bytes((x1, x2, y1, y2))
    return bytes(out)


def legacy_intuitive_pack(curves):
    """我们修前那条顺序：直觉的 (x1, y1, x2, y2) 直接排（组内第 2、3 字节换位）。"""
    out = bytearray()
    for (x1, y1, x2, y2) in curves:
        out += bytes((x1, y1, x2, y2))
    return bytes(out)


def swap_in_group(block):
    """交换每组中间两字节 —— 旧读法/旧写法与正确布局的差别就是这个。"""
    out = bytearray(block)
    for group in range(0, len(out), 4):
        out[group + 1], out[group + 2] = out[group + 2], out[group + 1]
    return bytes(out)


def camera_keys(path):
    """独立的最小走字节（头部 -> 骨段 -> 形态段 -> 相机段），返回 [{"frame", "interp"}...]。

    相机键是定长 61 字节：帧(4) + 距离(4) + 位置(12) + 旋转(12) + 插值(24) + 视野角(4) + 投影(1)。
    """
    data = read_bytes(path)
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("不是 VMD: " + path)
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
    """按文件里的布局切成 6 组，每组连续 4 字节（X, Y, Z, 旋转, 距离, FOV）。"""
    return [interp[i:i + 4] for i in range(0, 24, 4)]


def semantic_groups_of(interp):
    """按 (x1, x2, y1, y2) 解回语义元组 (x1, y1, x2, y2)。"""
    return [(g[0], g[2], g[1], g[3]) for g in groups_of(interp)]


class CameraInterpByteOrderTest(unittest.TestCase):
    """A. 外部消费者（真实 MMD v9.32）的字节。"""

    def test_real_mmd_default_camera_block_is_14_6b_14_6b(self):
        # ★ 票 52：库内副本 ★ 缺了 ⇒ AssertionError ⇒ **红**（不是 skip：它随仓库走）。
        path = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(path), CAM_AUTHORED_SHA,
                         "外部产物被改动过：先确认这份文件还是那次的 MMD v9.32 产物")
        keys = camera_keys(path)
        self.assertEqual(len(keys), 5, "真实产物是 5 个相机键")
        for key in keys:
            self.assertEqual(hexx(key["interp"]), hexx(MMD_DEFAULT_GROUP * 6),
                             "帧 %d：真实 MMD 的默认块是 6 组 14 6b 14 6b" % key["frame"])
            self.assertEqual(semantic_groups_of(key["interp"]), [DEFAULT_CURVE] * 6,
                             "帧 %d：按 (x1,x2,y1,y2) 解出来必须是线性默认 (20,20,107,107)" % key["frame"])

    def test_real_mmd_x_tweak_changes_only_group_0_contiguously(self):
        path = mmd_authored(*CAM_AUTHORED_2_REL)
        self.assertEqual(sha256_of(path), CAM_AUTHORED_2_SHA,
                         "外部产物被改动过：先确认这份文件还是那次的 MMD v9.32 产物")
        keys = camera_keys(path)
        self.assertEqual(len(keys), 2, "这份真实产物是 2 个相机键（与 cam-authored.vmd 不是同一套动作，别做两文件对比）")
        self.assertEqual(hexx(keys[0]["interp"]), hexx(MMD_DEFAULT_GROUP * 6), "帧 0 那个键全默认")
        block = keys[1]["interp"]
        baseline = MMD_DEFAULT_GROUP * 6
        # 只有第 0 组（X）变了
        self.assertEqual(hexx(block[0:4]), "00 7f 7f 00", "被拉成反 S 的 X 组")
        self.assertEqual(hexx(block[4:24]), hexx(MMD_DEFAULT_GROUP * 5), "其余 5 组必须还是默认")
        # 改动落在连续 4 字节上 ⇒ 否掉「按列/转置」读法（那会是 0/6/12/18）
        changed = [i for i in range(24) if block[i] != baseline[i]]
        self.assertEqual(changed, [0, 1, 2, 3],
                         "X 的改动必须落在连续 4 字节上（变了 %s）；转置读法会给出 0/6/12/18" % changed)

    def test_the_x_golden_block_is_a_palindrome_so_it_cannot_prove_in_group_order(self):
        """如实登记限制：`00 7f 7f 00` 交换中间两字节后不变，所以它只证明组序，不证明组内字节序。"""
        self.assertEqual(swap_in_group(bytes((0, 127, 127, 0))), bytes((0, 127, 127, 0)))
        self.assertNotEqual(swap_in_group(MMD_DEFAULT_GROUP), MMD_DEFAULT_GROUP,
                            "默认块 14 6b 14 6b 有判别力：交换中间两字节会变成 14 14 6b 6b")

    def test_the_x_golden_block_matches_the_mmd_tools_semantics(self):
        """`00 7f 7f 00` 按 (x1,x2,y1,y2) 读 = (x1,y1,x2,y2) 的 (0,127,127,0)：强反 S。"""
        keys = camera_keys(mmd_authored(*CAM_AUTHORED_2_REL))
        self.assertEqual(semantic_groups_of(keys[1]["interp"])[0], (0, 127, 127, 0))

    """B. 我们的写侧（走 generate_fixtures 这个 CLI 门）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（先 cmd /c tools\\build.bat）")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        proc = subprocess.run([MMDM, "generate_fixtures", "--output-dir", WORK],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if proc.returncode != 0:
            raise AssertionError("generate_fixtures 失败：%s%s" % (proc.stdout, proc.stderr))

    def test_our_writer_default_camera_group_equals_the_mmd_golden_bytes(self):
        """黄金字节：语义 (20,20,107,107) 的组，在我们的文件里必须逐字节是 `14 6b 14 6b`。"""
        default_groups = 0
        for name in FIXTURE_VMDS:
            for index, key in enumerate(camera_keys(os.path.join(WORK, name))):
                for channel, curve in enumerate(FIXTURE_CAMERA_CURVES[index]):
                    if curve != DEFAULT_CURVE:
                        continue
                    default_groups += 1
                    got = key["interp"][channel * 4:channel * 4 + 4]
                    self.assertEqual(hexx(got), "14 6b 14 6b",
                                     "%s 相机键 %d 通道 %d（语义默认）的 4 字节 = %s；MMD/mmd_tools 是 14 6b 14 6b"
                                     "（写侧按直觉的 (x1,y1,x2,y2) 写会得到 14 14 6b 6b）" % (name, index, channel, hexx(got)))
                    self.assertNotEqual(hexx(got), "14 14 6b 6b")
        self.assertGreater(default_groups, 0, "样机里没有一条默认相机曲线？检查 fixture_specs.cpp::add_camera_track")

    def test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order(self):
        """整块 24 字节逐字节等于「fixture 声明的语义元组 + mmd_tools 的打包规则」手算出来的期望。"""
        checked = 0
        for name in FIXTURE_VMDS:
            keys = camera_keys(os.path.join(WORK, name))
            self.assertEqual(len(keys), len(FIXTURE_CAMERA_CURVES), name + " 的相机键数")
            for index, key in enumerate(keys):
                expected = mmd_tools_pack(FIXTURE_CAMERA_CURVES[index])
                self.assertEqual(hexx(key["interp"]), hexx(expected),
                                 "%s 相机键 %d（帧 %d）的 24 字节：期望 %s，实际 %s" %
                                 (name, index, key["frame"], hexx(expected), hexx(key["interp"])))
                checked += 1
        # 今天 7 份样机都带 3 个相机键。若 plan 21.5 的「样机不再往模型动作里写相机帧」落地，
        # 这里会红 —— 那时请把本段改成 camera-only 的样机，或交给 io 自检（D 段）继续钉写侧。
        self.assertGreater(checked, 0, "样机都不带相机键了？见本用例的注释（plan 21.5 行动 1）")

    """C. 判别力自检（反证）。"""

    def test_the_golden_bytes_have_discriminating_power_over_the_legacy_order(self):
        """把重排去掉（写回 (x1,y1,x2,y2)）时，上面的断言必须红，且错误信息里出现 `14 14 6b 6b`。"""
        self.assertEqual(hexx(LEGACY_INTUITIVE_GROUP), "14 14 6b 6b")
        self.assertEqual(hexx(MMD_DEFAULT_GROUP), "14 6b 14 6b")
        self.assertNotEqual(MMD_DEFAULT_GROUP, LEGACY_INTUITIVE_GROUP)
        # 非默认组同样有判别力：整块 24 字节在两种顺序下不同（默认块不是唯一证据）
        for curves in FIXTURE_CAMERA_CURVES:
            self.assertNotEqual(mmd_tools_pack(curves), legacy_intuitive_pack(curves),
                                "非回文的样机曲线在两种顺序下必须不同")
        # 有判别力的非回文黄金值：来自 mmd_tools 的打包规则（不是某份 MMD 文件）。
        # 语义元组 (x1,y1,x2,y2) = (10,30,120,100) 在文件里的 4 字节 = (x1,x2,y1,y2) = "0a 78 1e 64"。
        non_palindromic = [(10, 30, 120, 100)] * 6
        self.assertEqual(hexx(mmd_tools_pack(non_palindromic)[:4]), "0a 78 1e 64")
        self.assertEqual(hexx(legacy_intuitive_pack(non_palindromic)[:4]), "0a 1e 78 64")
        self.assertEqual(semantic_groups_of(mmd_tools_pack(non_palindromic))[0], (10, 30, 120, 100))

    """D. 读写互为逆（写 -> load_motion_file 读 -> 逐字段相同），由 io 自检钉。"""

    @unittest.skipUnless(os.path.isfile(IO_SELFTEST), "需要 build/mmdm_io_selftest.exe")
    def test_io_selftest_camera_write_read_round_trip_is_green(self):
        if not os.path.isdir(WORK):
            os.makedirs(WORK, exist_ok=True)
        out_dir = os.path.join(WORK, "io-selftest")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
        blob = (proc.stdout or "") + (proc.stderr or "")
        camera_lines = [line for line in blob.splitlines() if "camera" in line.lower()]
        self.assertEqual(proc.returncode, 0,
                         "mmdm_io_selftest 红了（相机段往返在内）：\n" +
                         "\n".join(blob.splitlines()[-30:]))
        self.assertNotIn("[FAIL]", blob, "\n".join(camera_lines[-20:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
