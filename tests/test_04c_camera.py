#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：相机求值（语义参数 与 视图/投影矩阵 是两个互不依赖的函数）。

被测的东西（全部经 CLI 缝，plan 第 7 节）：
  * `camera_dump` 算子：逐帧的 **MMD 语义相机参数**（frame / distance / look_at / angle / eye / fov /
    perspective），`--format json|csv`；`--aspect` 只在行尾追加视图/投影矩阵；
  * `--rewrite <out.vmd>`：把相机**关键帧**写回一份 camera-only VMD（读 -> 写往返，含 24 字节插值块；
    票 24：从 io::read_vmd_file 起手，模型名残串 / 灯光段 / 自阴影段原样带过）。

语义（证据在 src/eval/camera.h 与 src/eval/motion_sampler.h 的文件头，别在这里复述）：
     eye = look_at + R(angle) * (0, 0, distance)，R = Rx(x)*Ry(y)*Rz(z)，distance 取 VMD 原值（负数）。

本文件的断言分四类：
  A. 往返：读 VMD -> 写回 VMD **整文件**逐字节（我们自己的 camera-only 样机 + 两份真实 MMD 产物；
     票 24 之前真实产物只能退到「相机段相同 + 把两条差别逐字节算清」，那条降级断言现在已撤销）；
     外加两条反证（改 1 字节必须被抓到；相机段里内部模型装不下的字节必须**点名拒绝**：rc=1、不留产物）。
  B. 采样解析解：4 组手算期望值（键上 / 线性段 / 非默认贝塞尔段 / 透视关掉），另加区间外常数外推两条。
  C. 两个函数的独立性：`--aspect` 前后的语义字段必须逐字节相同；投影约定的判别力自检。
  D. 失败路径：0 相机键、参数非法、混装文件不许 rewrite（每条都要有会红的路径）。

手算期望值的来历（写在断言旁边）：`build/` 不入库，所以下面的常量是**算好写死**的：
  * 键上的值就是键值本身（time = 0/1 时 vmd_bezier_eval 直接给端点）；
  * 线性段（默认曲线 (20,20,107,107)）是 k0 + (k1 - k0) * t，t = (frame - k0.frame) / (k1.frame - k0.frame)；
  * 反 S 曲线 (x1,y1,x2,y2) = (0,127,127,0)：x(t) = 3t^2 - 2t^3，二分反解 x = time 后取 y(t)；
  * 正交：垂直高度 = (25/45) * |distance|，水平 = 垂直 * aspect（mmd_tools core/camera.py 的 ortho_scale 驱动器）。
  浮点是 float（C++）对 double（手算）的比较，容差 1e-4（MMD 单位；相对误差约 1e-6）。

真实 MMD 产物**在仓库里**：assets/mmd-authored/cam-authored{, -2}.vmd（★ 票 52 起消费者读库内 ★；
票 48 把那两份采集现场**零改动**入库，台账见该目录 README 与 tests/test_48_ingest_witnesses.py）。
库内字节随仓库走 ⇒ **缺了是红**（不是 skip：没有"本机没采过"这回事）。本票只换读取路径：
sha256 钉与逐段/逐帧逐字节断言**一个字都没改**。其余用例只读仓库内的样机，与真值现场无关，不因它 skip。

跑法：<python> tests/run_all.py（或 cmd //c tools\test.bat）。
"""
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

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t04c_camera")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

# 真实 MMD v9.32 相机产物（**我们自己** 2026-09-28 在真实 MMD 9.32 里导出的；只读，不进版本库）。
# ★ 票 52：改读**库内** assets/mmd-authored/ ★ —— 票 48 已把那两份**零改动**入库
#   （416 B / 63d71f84… 与 233 B / f060b2e3…，台账见该目录 README 与 test_48_ingest_witnesses.py）。
#   消费者留在 `.dsh/ground/collect2/` 上，入库就只完成了一半：现场那两份到现在也删不掉。
#   所以本文件**不再 import ground_truth**（那份采集现场从此不是本套件的依赖）。
#
# 口径（与仓库内样机同一档，**没有 skip 这条路**）：
#   库内字节随仓库走 ⇒ 文件**必须真在**；缺了 = 这棵树不完整 ⇒ AssertionError ⇒ **红**。
#   「干净克隆没有真值现场 ⇒ 响亮 skip」那条纪律针对的是 `.dsh/` 下的第三方采集 —— 库内字节不属于它。
# 判据一个字都没改（票面硬要求）：sha256 钉 + 逐段/逐帧逐字节断言照旧，**没有**放宽成"存在即可"。
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
# 票 24 里冻结的 sha256（同一份产物；对不上说明文件被换过，先别下结论）。
CAM_AUTHORED_SHA = "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063"
CAM_AUTHORED_2_SHA = "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55"


def mmd_authored(*relparts):
    """要一份库内的真实 MMD 产物（路径相对 assets/mmd-authored/）。

    **库内文件缺了 ⇒ AssertionError（红），没有 skip 这条路**：它随仓库走，
    「本机没有真值现场」与它无关（那不是它不在的理由）。
    """
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**"
            "（不是 skip：没有「本机没采过」这回事）。" % path)
    return path

# VMD 的定长记录：相机键 61 字节（帧 4 + 距离 4 + 位置 12 + 旋转 12 + 插值 24 + 视野角 4 + 投影 1）。
CAMERA_STRIDE = 61
CAMERA_INTERP_OFFSET = 32
CAMERA_PROJECTION_OFFSET = 60

# 默认（线性）曲线的 24 字节块：每组 4 字节 = (x1, x2, y1, y2) = (20, 107, 20, 107)。
MMD_DEFAULT_GROUP = bytes((20, 107, 20, 107))

# 投影矩阵的手算常量（fov=30、aspect=16/9、near=1.25、far=500；与 camera.h 的 kCameraNearClip/
# kCameraFarClip 一致）。放在模块级是因为两个测试类都要用：解析解断言与判别力自检。
FOV_VERTICAL_30 = 1.0 / 0.2679491924311227          # 1/tan(15deg)
FOV_PROJECTION_30_ASPECT_16_9 = (
    FOV_VERTICAL_30 / (16.0 / 9.0), 0.0, 0.0, 0.0,
    0.0, FOV_VERTICAL_30, 0.0, 0.0,
    0.0, 0.0, 500.0 / (500.0 - 1.25), -(1.25 * 500.0) / (500.0 - 1.25),
    0.0, 0.0, 1.0, 0.0)


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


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
    """只按字节走一遍 VMD 的段头，返回各段的偏移与计数（独立实现，不信被测代码）。"""
    assert data[:25] == b"Vocaloid Motion Data 0002", "不是 VMD v2"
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
    """相机段的每条 61 字节记录（原样），以及每条记录的帧号。"""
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
        raise unittest.SkipTest("没有 build/mmdm.exe（先 cmd //c tools\\build.bat）")


def work_file(name):
    os.makedirs(WORK, exist_ok=True)
    return os.path.join(WORK, name)


def patch_projection_bytes(source, target, frames=None, value=1):
    """把相机键的投影字节改成 value（默认 1 = 平行投影）。frames=None 时改全部；给了帧号只改那些键。

    value 允许给 0/1 之外的字节（票 24 的反证用 2）：内部动作模型那边这个开关是 **bool**，
    所以非 0/1 的字节它装不下 —— 那是「改写不是恒等」的一条会红的路。
    """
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
    """A. 语义参数与 VMD 相机轨的往返（含 24 字节插值块）。"""

    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_our_camera_only_fixture_round_trips_the_whole_file_byte_for_byte(self):
        """整文件逐字节：样机 camera-only.vmd（0 骨 / 0 形态 / 0 灯光 / 0 自阴影）读进来再写出去。

        这份文件三个条件都满足（票 24 之后整文件复现不再**依赖**它们，但它们是这份样机「只考相机段」的理由）：
        ① 相机键在文件里按帧号升序；② 模型名字段里没有 NUL 之后的残串；③ 没有灯光/自阴影段。
        """
        source = os.path.join(FIXTURES, "camera-only.vmd")
        out = work_file("camera-only.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("camera-only.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(read_bytes(out), read_bytes(source),
                         "读 -> 写必须逐字节相同（相机段含 24 字节插值块；其余段本来就是 0 条）")
        # 正控（负例是下面那条投影字节 = 2 的用例）：这份样机的相机键**装得进**内部动作模型，
        # 所以「改写不是恒等」那条**拒绝**不许触发 —— 否则这条守卫会退化成"一律拒绝"。
        self.assertNotIn("rewrite_camera_section_not_identity", proc.stdout + proc.stderr,
                         "改写恒等的文件不该被拒\n" + proc.stdout + proc.stderr)

    def test_real_mmd_camera_section_round_trips_byte_for_byte(self):
        """真实 MMD 产物：相机段（2 键 x 61 字节，含插值块）逐字节相同。"""
        source = mmd_authored(*CAM_AUTHORED_2_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_2_SHA,
                         "外部产物被改动过：先确认还是那次 MMD v9.32 的产物")
        out = work_file("cam-authored-2.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("cam2.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source_bytes, out_bytes = read_bytes(source), read_bytes(out)
        source_records, source_frames = camera_records(source_bytes)
        out_records, out_frames = camera_records(out_bytes)
        self.assertEqual(source_frames, out_frames)
        self.assertEqual(source_records, out_records, "相机段的每条 61 字节记录必须逐字节相同")
        source_blocks, out_blocks = camera_interp_blocks(source_bytes), camera_interp_blocks(out_bytes)
        self.assertEqual(source_blocks, out_blocks, "24 字节插值块必须逐字节相同")
        for block in source_blocks:
            self.assertEqual(len(block), 24)
        source_layout, out_layout = vmd_layout(source_bytes), vmd_layout(out_bytes)
        self.assertEqual((source_layout["bone_count"], source_layout["morph_count"]),
                         (out_layout["bone_count"], out_layout["morph_count"]))
        # 这份产物必须**同时**带着票 24 要补的两样东西 —— 否则本用例抓不到它们（这是前提，不是结论）：
        # ① 模型名字段 = CP932 的「カメラ・照明」+ 0x00 + 残串 "on Data"（12 + 1 + 7 = 20 字节）；
        self.assertEqual(source_layout["model_name"],
                         b"\x83J\x83\x81\x83\x89\x81E\x8f\xc6\x96\xbe" + b"\x00" + b"on Data")
        # ② 尾段 = 1 条灯光（4 + 28） + 1 条自阴影（4 + 9） + IK 计数（4） = 49 字节。
        self.assertEqual(len(source_layout["tail"]), 49, "真实产物是 1 条灯光 + 1 条自阴影 + 0 条 IK")
        self.assertEqual(out_layout["model_name"], source_layout["model_name"],
                         "模型名字段（含 NUL 之后的残串）必须原样带过")
        self.assertEqual(out_layout["tail"], source_layout["tail"],
                         "灯光/自阴影两段必须原样带过（从前这里会少 37 字节 = 32 + 13 - 8）")
        # ★ 票 24 的主钉 ★ 整文件逐字节（取代「相机段相同 + 整文件必然不同」那条降级断言）：
        # --rewrite 从 io::read_vmd_file 起手，只改写相机段，其余段与字节原样带过。
        self.assertEqual(source_bytes, out_bytes,
                         "整文件必须逐字节相同（源 %d 字节 sha256=%s / 写回 %d 字节 sha256=%s）"
                         % (len(source_bytes), sha256_of(source), len(out_bytes), sha256_of(out)))

    def test_real_mmd_unsorted_camera_keys_are_handed_back_in_file_order(self):
        """真实 MMD 产物 cam-authored.vmd 的相机键**在文件里是乱序的**（0,15,7,26,30）——整文件逐字节复现。

        ★ 这条限制是怎么被撤掉的（降级 -> 撤销的完整来历）★
          ① 票 23 之前：nanoem 的 qsort 把键顺序丢了 ⇒ 写回必然升序，整文件 cmp **不可能**相同，
             所以退而只断言「逐键记录相同 + 键集合相同」；
          ② 票 23：读侧改成按**文件里的原始出现顺序**建相机轨（src/io/vmd_reader.cpp 的
             order_by_file_index）⇒ 顺序回来了。但整文件仍不是同一条字节串：缺的两样与键顺序**无关**，
             属于这条算子路径（--rewrite 从内部动作模型出发、只写相机段的 VmdFile）—— 模型名字段里
             NUL 之后的残串 + 灯光段 1 条 + 自阴影段 1 条。那时这里把这两条**逐字节算清**
             （assertNotEqual + 手工拼出「去掉这两条之后的剩余字节」必须是写回产物）；
          ③ 票 24（本用例现在的形态）：--rewrite 改成从 io::read_vmd_file 起手（写侧仍是唯一的
             io::write_vmd），相机段的改写只动相机键，其余段与字节原样带过 ⇒ 上面那两条不再丢，
             于是那条降级断言被**撤销**，换成整文件 assertEqual。

        前提（本用例的判别力来源；前提变了就要重写本用例）：
          * 输入确实是乱序（0,15,7,26,30）；
          * 输入确实带模型名残串与灯光/自阴影两段 —— 否则票 24 修的那两样在这里不被考。
        """
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_SHA, "外部产物被改动过")
        source_bytes = read_bytes(source)
        source_layout = vmd_layout(source_bytes)
        source_records, source_frames = camera_records(source_bytes)
        self.assertNotEqual(source_frames, sorted(source_frames),
                            "这份产物在文件里是乱序的（0,15,7,26,30）——前提变了就要重写本用例")
        self.assertEqual(source_layout["model_name"],
                         b"\x83J\x83\x81\x83\x89\x81E\x8f\xc6\x96\xbe" + b"\x00" + b"on Data",
                         "前提：模型名字段里有 NUL 之后的残串（票 24 要带过的第一条）")
        self.assertEqual(len(source_layout["tail"]), 49,
                         "前提：尾段 = 1 条灯光(4+28) + 1 条自阴影(4+9) + IK 计数(4) —— 票 24 的第二条")
        out = work_file("cam-authored.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("cam1.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out_bytes = read_bytes(out)
        out_records, out_frames = camera_records(out_bytes)
        # ② 票 23 撤销的那一条：顺序必须原样保留。
        self.assertEqual(out_frames, source_frames,
                         "写回的相机键必须与文件里同一个顺序（升序化 = 票 23 修掉的那个缺陷）")
        # ③ 顺序一致之后，按**下标**逐条比对（不再按帧号配对）—— 这条是给失败定位用的，判据在 ④。
        for index, (record, block) in enumerate(zip(out_records, camera_interp_blocks(out_bytes))):
            self.assertEqual(record, source_records[index], "第 %d 条 61 字节记录必须逐字节相同" % index)
            self.assertEqual(block, camera_interp_blocks(source_bytes)[index],
                             "第 %d 条 24 字节插值块必须逐字节相同" % index)
        # ④ ★ 票 24 的主钉 ★ 整文件逐字节相同：顺序（票 23）+ 模型名残串与灯光/自阴影两段（票 24）
        #    一起被保住。从前这里只是 assertNotEqual + 手工拼「剩余字节」。
        self.assertEqual(out_bytes, source_bytes,
                         "整文件必须逐字节相同（源 %d 字节 sha256=%s / 写回 %d 字节 sha256=%s）"
                         % (len(source_bytes), CAM_AUTHORED_SHA, len(out_bytes), sha256_of(out)))

    def test_the_round_trip_check_catches_one_flipped_byte(self):
        """反证：把写回产物里插值块的第 2 个字节改掉，逐字节比对必须红。"""
        source = os.path.join(FIXTURES, "camera-only.vmd")
        out = work_file("camera-only.mdm.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("camera-only.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        tampered = bytearray(read_bytes(out))
        layout = vmd_layout(tampered)
        position = layout["camera_off"] + CAMERA_INTERP_OFFSET + 1
        self.assertEqual(tampered[position], MMD_DEFAULT_GROUP[1],
                         "第一个相机键的第 2 个插值字节：默认块 (x1,x2,y1,y2) = (20,107,20,107)")
        tampered[position] ^= 0x01
        self.assertNotEqual(bytes(tampered), read_bytes(source), "改 1 字节必须被抓到")

    def test_the_rewrite_refuses_a_camera_byte_the_internal_motion_cannot_carry(self):
        """守卫/反证（票 24）：相机段里**内部动作模型装不下**的那个字节 ⇒ **拒绝**（rc=1 + 点名），不留产物。

        内部动作模型的透视开关是 **bool**（core/scene.h 的 CameraKeyframe::perspective），而 VMD 相机键的
        投影字节是 1 个字节（io/vmd_file.h 的 VmdCameraKey::projection）：投影字节 = 2 时读进来是
        「非透视」、写回去就变成 1 —— 照常产出的话，交出去的文件里那个字节**已经和源不一样了**。
        本仓的规矩是「要么原样带过、要么点名拒绝，不许静默改字节」（判据与 collapse.source_not_reproducible
        同一形状），所以这条自检是：把「文件级模型自己重编码」与「改写后的重编码」逐字节比，不一致 ⇒
        rc=1 + 点名首差偏移 + **不留任何产物**（判据放在写出任何产物之前）。
        （正控是 test_our_camera_only_fixture_round_trips_the_whole_file_byte_for_byte：改写恒等的样机仍成功。）
        """
        source = os.path.join(FIXTURES, "camera-only.vmd")
        source_bytes = read_bytes(source)
        layout = vmd_layout(source_bytes)
        at = layout["camera_off"] + CAMERA_PROJECTION_OFFSET
        self.assertEqual(source_bytes[at], 0, "前提：样机第一条相机键的投影字节是 0（パース有り）")
        patched = patch_projection_bytes(source, work_file("camera-only-proj2.vmd"), frames=[0], value=2)
        self.assertEqual(read_bytes(patched)[at], 2, "前提：patch 真的把那个投影字节改成了 2")
        out = work_file("camera-only-proj2.mdm.vmd")
        dump = work_file("proj2.jsonl")
        proc = run_mmdm("camera_dump", "--motion", patched, "--output", dump, "--rewrite", out)
        blob = proc.stdout + proc.stderr
        # ① rc=1（不是"照常产出 + 一句 warning"）。
        self.assertEqual(proc.returncode, 1, blob)
        # ② 点名 + 首差偏移（这条判据的核心：说清哪个字节对不上）。
        self.assertIn("camera_dump.rewrite_camera_section_not_identity", blob,
                      "投影字节不是 0/1 时改写不是恒等 —— 必须点名拒绝\n" + blob)
        self.assertIn("first difference is at byte %d" % at, blob,
                      "点名的必须是**首差偏移**（byte %d）\n%s" % (at, blob))
        # ③ 不留产物（判据在写出任何产物之前 ⇒ 连 --output 的 JSONL 也不该有）。
        self.assertFalse(os.path.exists(out), "拒绝时不许留下半截 VMD")
        self.assertFalse(os.path.exists(dump), "拒绝时不许留下半截 dump（判据在写出产物之前）")


class CameraSamplingAnalyticTest(unittest.TestCase):
    """B. 采样解析解：手算期望值 vs 实测（含透视关掉的一组）。"""

    ASPECT = 16.0 / 9.0
    # 手算常量（来历见模块 docstring）：cam-authored.vmd 的键
    #   帧 0 : distance=-51 look_at=(-8.35992,7.09253,3.5019) angle=(-0.17,2.8,0) fov=30
    #   帧 7 : distance=-51 look_at=(4.94498,2.00034,-0.300689) angle 同上
    #   帧 15: distance=-51 look_at=(2.76326,5.36775,-0.138505)
    #   帧 26: distance=-57 look_at=(-3.23278,6.31144,8.94885) angle=(-0.71,4.64,0)
    #   帧 30: distance=-57 look_at=(3.01663,3.90728,20.0244) angle=(-0.02,3.17,0)
    FRAME0_EYE = (-25.444342, 15.222302, 50.862529)
    FRAME0_VIEW = (-0.942222165, -0.056674166, -0.330159705, -6.318754328,
                   0.0, 0.985584767, -0.169182351, -6.397826506,
                   0.334988644, -0.159407361, -0.928639813, 58.183082511,
                   0.0, 0.0, 0.0, 1.0)
    # 帧 4 = 帧 0 与帧 7 之间（默认线性曲线、右端点曲线也默认）t = 4/7 的线性插值。
    FRAME4_LOOK_AT = (-0.757129, 4.182709, 1.328994)
    FRAME4_EYE = (-17.84155, 12.312485, 48.689625)
    # 帧 28 = 帧 26 与帧 30 之间 t = 2/4 的线性插值（两条曲线都是默认）。
    FRAME28_LOOK_AT = (-0.108077, 5.109363, 14.486641)
    FRAME28_DISTANCE = -57.0
    # cam-authored-2.vmd：帧 0 与帧 20；帧 20 的 X 曲线被用户拉成 (0,127,127,0)。
    # 帧 5：time = 0.25，x(t) = 3t^2 - 2t^3 二分反解 ⇒ t ≈ 0.326656，y(t) ≈ 0.479234
    # ⇒ look_at.x = 0 + (23.55 - 0) * 0.479234 = 11.2818（线性插值会得到 5.8875，差别 5.4 —— 判别力很强）。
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
        """① 键上（帧 0）② 线性段内（帧 4）③ 另一段（帧 28）：**只看语义参数**（矩阵在下一个用例）。"""
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_SHA, "外部产物被改动过")
        rows = {row["frame"]: row for row in
                self.dump(source, "--aspect", repr(self.ASPECT), name="cam1-aspect")}
        self.assertEqual(sorted(rows), list(range(0, 31)), "默认帧范围 = 0..最后一个键（30）")

        # ① 帧 0：越过插值，直接就是键值。
        row0 = rows[0]
        self.assert_close(row0["distance"], -51.0, 1e-6, "帧 0 距离 = 键值")
        self.assert_vec_close(row0["look_at"], (-8.35992, 7.09253, 3.5019), 1e-4, "帧 0 注视点 = 键值")
        self.assert_vec_close(row0["angle"], (-0.17, 2.8, 0.0), 1e-6, "帧 0 欧拉角 = 键值")
        self.assert_close(row0["fov"], 30.0, 1e-6, "帧 0 视野角 = 键值")
        self.assertTrue(row0["perspective"])
        # eye = look_at + R(angle)*(0,0,distance)：手算值（见模块 docstring 的 0.17/2.8 那组）。
        self.assert_vec_close(row0["eye"], self.FRAME0_EYE, 1e-4, "帧 0 眼位置")

        # ② 帧 4：右端点（帧 7）是默认线性曲线 ⇒ t = 4/7 的线性插值。
        row4 = rows[4]
        self.assert_close(row4["distance"], -51.0, 1e-4, "帧 4 距离（两端都是 -51）")
        self.assert_vec_close(row4["look_at"], self.FRAME4_LOOK_AT, 1e-4, "帧 4 注视点 = lerp(k0,k7,4/7)")
        self.assert_vec_close(row4["eye"], self.FRAME4_EYE, 1e-4, "帧 4 眼位置")
        # 帧 7 是键：与帧 4 的线性关系可以反过来手算校验。
        row7 = rows[7]
        for axis in range(3):
            self.assert_close(
                row4["look_at"][axis],
                rows[0]["look_at"][axis] + (row7["look_at"][axis] - rows[0]["look_at"][axis]) * 4.0 / 7.0,
                1e-4, "帧 4 的三个分量都必须是 4/7 线性插值")
        # 帧 0 的 x 手算（-8.35992 + (4.94498 + 8.35992) * 4/7 = -0.75713）与实测必须一致。
        self.assert_close(row4["look_at"][0], -8.35992 + (4.94498 - (-8.35992)) * 4.0 / 7.0, 1e-4,
                          "帧 4 的 x 就是 4/7 的线性插值（手算）")

        # ③ 帧 28：帧 26 -> 帧 30 的 t = 0.5；两条曲线都是默认（线性），距离两端都是 -57。
        row28 = rows[28]
        self.assert_vec_close(row28["look_at"], self.FRAME28_LOOK_AT, 1e-4, "帧 28 注视点 = 帧 26 与帧 30 的中点")
        self.assert_close(row28["distance"], self.FRAME28_DISTANCE, 1e-4, "帧 28 距离")

    def test_view_and_projection_matrices_match_the_analytic_solutions(self):
        """视图/投影矩阵的解析解（**只**断言矩阵：验收第 4 条要把"改投影约定"的后果限制在这里）。

        view = (T(eye)*R(angle)) 的刚体逆：帧 0 的 R 来自 angle=(-0.17,2.8,0)，手算元素见 FRAME0_VIEW。
        projection = 垂直 FOV 30 的左手透视（aspect = 16/9，near 1.25 / far 500，见 camera.h 的常量）。
        """
        source = mmd_authored(*CAM_AUTHORED_REL)
        rows = {row["frame"]: row for row in
                self.dump(source, "--aspect", repr(self.ASPECT), name="cam1-matrices")}
        self.assert_vec_close(rows[0]["view"], self.FRAME0_VIEW, 1e-4, "帧 0 视图矩阵（解析解）")
        self.assert_vec_close(rows[0]["projection"], FOV_PROJECTION_30_ASPECT_16_9, 1e-4,
                              "帧 0 投影矩阵（垂直 FOV 30）")
        # 视图矩阵的平移列必须是 -R^T * eye（刚体逆），与语义层的 eye 一致。
        eye = rows[0]["eye"]
        view = rows[0]["view"]
        for row in range(3):
            expected = -(view[row * 4 + 0] * eye[0] + view[row * 4 + 1] * eye[1] + view[row * 4 + 2] * eye[2])
            self.assert_close(view[row * 4 + 3], expected, 1e-3, "view 平移列[row %d] = -R^T*eye" % row)
        # 相机朝 +Z 看（左手系）：把 look_at 变换到相机空间，x/y 必须约等于 0、z 必须等于 |distance|。
        look = rows[0]["look_at"]
        camera_space = [(view[0] * look[0] + view[1] * look[1] + view[2] * look[2] + view[3]),
                        (view[4] * look[0] + view[5] * look[1] + view[6] * look[2] + view[7]),
                        (view[8] * look[0] + view[9] * look[1] + view[10] * look[2] + view[11])]
        self.assert_close(camera_space[0], 0.0, 1e-3, "look_at 在相机空间里 x=0")
        self.assert_close(camera_space[1], 0.0, 1e-3, "look_at 在相机空间里 y=0")
        self.assert_close(camera_space[2], abs(rows[0]["distance"]), 1e-3,
                          "look_at 在相机空间里 z=|distance|（相机看向 +Z，distance 为负 ⇒ 眼在 -Z 侧）")

    def test_sampling_uses_the_right_endpoint_curve_and_y_is_not_inverted(self):
        """非默认贝塞尔段：帧 5 的 X 通道用**右端点（帧 20）**那条反 S 曲线 (0,127,127,0)。

        判别力：同一帧的线性插值会给出 5.8875，实测必须是 11.2818（差 5.4，容差 1e-4 之下不可能混淆）；
        若把 y 反转（y = 1 - y(t)）或取了左端点（帧 0，全默认 ⇒ 线性）这里都会红。
        """
        source = mmd_authored(*CAM_AUTHORED_2_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_2_SHA, "外部产物被改动过")
        rows = {row["frame"]: row for row in self.dump(source, "--end", "25", name="cam2")}
        row5 = rows[5]
        self.assert_close(row5["look_at"][0], self.CAM2_FRAME5_LOOK_AT_X, 1e-4, "帧 5 的 X 必须走反 S 曲线")
        self.assertNotAlmostEqual(row5["look_at"][0], self.CAM2_FRAME5_LINEAR_LOOK_AT_X, places=3,
                                  msg="实测值与线性插值相同 ⇒ 曲线没被用上（右端点归属被破坏）")
        # Y/Z 通道是默认线性：帧 5 的 Y = 10 + (9.9-10)*0.25，X 与 Y 用**不同**的 y，正好证明通道是分开的。
        self.assert_close(row5["look_at"][1], 10.0 + (9.9 - 10.0) * 0.25, 1e-4, "Y 通道线性")
        self.assert_close(row5["look_at"][2], 0.0, 1e-6, "Z 通道两端都是 0")

    def test_outside_the_key_range_holds_the_nearest_key(self):
        """区间外是常数外推（同骨骼：早于全部键用帧号最小的键、晚于全部键用左端点）。"""
        source = mmd_authored(*CAM_AUTHORED_REL)
        rows = {row["frame"]: row for row in
                self.dump(source, "--start", "0", "--end", "35", name="cam1-tail")}
        last_key = rows[30]
        for frame in (31, 33, 35):
            self.assert_vec_close(rows[frame]["look_at"], last_key["look_at"], 1e-6,
                                  "帧 %d 在最后一个键之后：必须等于帧 30 的键值" % frame)
            self.assert_close(rows[frame]["distance"], last_key["distance"], 1e-6, "帧 %d 距离冻结" % frame)
            self.assert_vec_close(rows[frame]["angle"], last_key["angle"], 1e-6, "帧 %d 角度冻结" % frame)

    def test_before_the_first_key_holds_the_first_key(self):
        """早于第一个键：用**帧号最小**的键做常数外推（不是线性外推回过去）。

        样机 camera-only.vmd 的键在 0/15/30；把第一个键的帧号改成 40（键变成 15/30/40，读侧排序后
        第一个键是 15），于是帧 0..14 全在「第一个键之前」。
        """
        self.assertTrue(os.path.isfile(os.path.join(FIXTURES, "camera-only.vmd")))
        shifted = patch_first_camera_frame(os.path.join(FIXTURES, "camera-only.vmd"),
                                           work_file("camera-only-shifted.vmd"), 40)
        rows = {row["frame"]: row for row in self.dump(shifted, "--start", "0", "--end", "40",
                                                      name="shifted")}
        first_key = rows[15]
        for frame in (0, 7, 14):
            self.assert_vec_close(rows[frame]["look_at"], first_key["look_at"], 1e-6,
                                  "帧 %d 在第一个键之前：冻结在帧 15" % frame)
            self.assert_close(rows[frame]["distance"], first_key["distance"], 1e-6, "帧 %d 距离冻结" % frame)
        self.assertNotEqual(rows[0]["look_at"], rows[40]["look_at"], "前提：两端键值不同（否则本用例没有判别力）")

    def test_perspective_off_gives_an_orthographic_projection(self):
        """透视关掉的一组：投影必须是正交，垂直高度 = (25/45)*|distance|；且开关不插值（取左端点的值）。

        样机 camera-only.vmd 的三个键原本都是透视开；这里把**帧 0 那个键**的投影字节改成 1，
        于是：帧 0 ⇒ false；帧 7（左端点是帧 0、右端点是帧 15=true）⇒ 必须仍是 **false**（左端点/常数插值）；
        帧 15 ⇒ true（左端点就是它自己）。
        """
        source = os.path.join(FIXTURES, "camera-only.vmd")
        patched = patch_projection_bytes(source, work_file("camera-only-ortho.vmd"), frames=[0])
        rows = {row["frame"]: row for row in
                self.dump(patched, "--end", "15", "--aspect", repr(self.ASPECT), name="ortho")}
        self.assertFalse(rows[0]["perspective"], "帧 0 的投影字节被改成 1 ⇒ 平行投影")
        self.assertFalse(rows[7]["perspective"],
                         "帧 7 落在帧 0(off) -> 帧 15(on) 之间：开关不插值，取左端点 ⇒ 仍是 off")
        self.assertTrue(rows[15]["perspective"], "帧 15 自己的字节没改 ⇒ 透视开")
        # 帧 7 的距离：区间 0 -> 15 的曲线取**右端点**（帧 15）的距离通道 (x1,y1,x2,y2)=(12,44,88,100)
        # （样机声明，见 src/fixtures/fixture_specs.cpp:464 的 middle.curve[4]）。手算：time = 7/15 时
        # 二分反解 x(t) = time 后取 y(t) ⇒ y ≈ 0.5913 ⇒ distance = -25 + (-15)*0.5913 = -33.8699。
        distance = rows[7]["distance"]
        self.assertAlmostEqual(distance, -33.869853, places=3)
        self.assertNotAlmostEqual(distance, -25.0 + (-40.0 - (-25.0)) * 7.0 / 15.0, places=2,
                                  msg="实测距离与线性插值相同 ⇒ 右端点那条 S 形曲线没被用上")
        height = (25.0 / 45.0) * abs(distance)
        expected = (2.0 / (height * self.ASPECT), 0.0, 0.0, 0.0,
                    0.0, 2.0 / height, 0.0, 0.0,
                    0.0, 0.0, 1.0 / (500.0 - 1.25), -1.25 / (500.0 - 1.25),
                    0.0, 0.0, 0.0, 1.0)
        self.assert_vec_close(rows[7]["projection"], expected, 1e-4, "帧 7 的正交投影（解析解）")
        # 帧 0 是键：distance 就是 -25，正交高度 = 25/45*25。
        height0 = (25.0 / 45.0) * 25.0
        self.assert_close(rows[0]["projection"][0], 2.0 / (height0 * self.ASPECT), 1e-4, "帧 0 正交宽度")
        self.assert_close(rows[0]["projection"][5], 2.0 / height0, 1e-4, "帧 0 正交高度")
        self.assert_close(rows[0]["projection"][14], 0.0, 1e-9, "正交的 w' = 1")
        self.assert_close(rows[0]["projection"][15], 1.0, 1e-9)
        # 投影矩阵里出现了 distance ⇒ eye 与投影都随采样走，但语义字段本身没被矩阵改动。
        self.assert_vec_close(rows[0]["eye"], (0.0, 10.495835, -24.875104), 1e-4, "帧 0 眼位置")


class CameraTwoFunctionIndependenceTest(unittest.TestCase):
    """C. 两个函数的独立性：矩阵是渲染细节，不许影响语义参数的输出。"""

    ASPECT = 16.0 / 9.0

    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_semantic_fields_are_byte_identical_with_and_without_aspect(self):
        """同一份动作跑两次：一次不给 --aspect、一次给；**语义字段逐字节相同**，矩阵只在后者出现。"""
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
                             "第 %d 行：加了 --aspect 之后语义字段变了（矩阵函数漏进了语义层）" % index)
            self.assertIn(',"view":[', b)
            self.assertIn(',"projection":[', b)
            self.assertNotIn("view", a, "不给 --aspect 时不许出现矩阵")
        self.assertGreater(len(plain_lines), 0)

    def test_the_projection_convention_check_has_discriminating_power(self):
        """判别力自检：把 FOV 当成**水平**（proj[0] = f、proj[5] = f*aspect）与垂直的期望值必须不同。

        这条不依赖被测二进制：它证明"垂直 FOV"这个断言不是恒真的（改成水平约定必然红），
        也就是验收第 4 条里那次"改约定 -> 矩阵断言红、语义断言仍绿"的实验在用例层面站得住。
        """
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
        """同一输入两次运行必须逐字节相同（含浮点格式）。"""
        first = work_file("repro-1.jsonl")
        second = work_file("repro-2.jsonl")
        for out in (first, second):
            proc = run_mmdm("camera_dump", "--motion", os.path.join(FIXTURES, "camera-only.vmd"),
                            "--output", out)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(read_bytes(first), read_bytes(second))

    def test_csv_row_per_frame_and_the_same_semantic_prefix(self):
        """CSV 出口：表头 + 每帧一行；给 --aspect 时语义列必须与不给时逐字段相同。"""
        source = os.path.join(FIXTURES, "camera-only.vmd")
        plain = work_file("plain.csv")
        with_aspect = work_file("aspect.csv")
        for out, extra in ((plain, []), (with_aspect, ["--aspect", "1.5"])):
            proc = run_mmdm("camera_dump", "--motion", source, "--output", out, "--format", "csv", *extra)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        plain_lines = read_bytes(plain).decode("utf-8").splitlines()
        aspect_lines = read_bytes(with_aspect).decode("utf-8").splitlines()
        self.assertEqual(len(plain_lines), 31 + 1, "表头 + 31 帧（0..30）")
        self.assertTrue(plain_lines[0].startswith("frame,distance,look_at_x"))
        for index, (a, b) in enumerate(zip(plain_lines, aspect_lines)):
            self.assertEqual(",".join(b.split(",")[:13]), a, "第 %d 行的语义列变了" % index)
            self.assertEqual(len(b.split(",")), 13 + 32, "带 --aspect 的 CSV 行 = 13 语义列 + 32 矩阵列")


class CameraDumpFailurePathsTest(unittest.TestCase):
    """D. 失败路径（每条守护检查都要有一条会红的路）。"""

    def setUp(self):
        require_mmdm()
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_a_motion_without_camera_keys_is_a_failure_not_an_empty_dump(self):
        """0 相机键 ⇒ rc=1 + 点名（不是"0 行、rc=0"）。选择这条的理由写在算子文件头：
        rc 是判定，不是"跑完了"；一份 0 相机键的动作空转成功会被读成"解算过了"。"""
        source = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("none.jsonl"))
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        self.assertIn("0 camera keyframes", blob)
        self.assertFalse(os.path.exists(work_file("none.jsonl")), "失败时不许留下半截产物")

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
        """混装文件（骨键 + 相机键）不许 rewrite：MMD 的相机动作与模型动作是两个文件。"""
        source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        layout = vmd_layout(read_bytes(source))
        self.assertTrue(layout["bone_count"] > 0 and layout["camera_count"] > 0,
                        "前提：这份样机既带骨键又带相机键（历史负例）")
        out = work_file("mixed.vmd")
        proc = run_mmdm("camera_dump", "--motion", source, "--output", work_file("mixed.jsonl"),
                        "--rewrite", out)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("camera-only", proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(out), "拒绝时不许留下半截 VMD")


if __name__ == "__main__":
    unittest.main(verbosity=2)
