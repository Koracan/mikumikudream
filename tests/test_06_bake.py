# -*- coding: utf-8 -*-
"""票 06（烘焙：塌陷为纯 FK 并写出 VMD）的验收测试。

只通过 mmdm.exe 的子进程调用；**VMD 的字节由测试自己解析**（下面 parse_vmd），
不 import 项目里的任何东西 —— 这样「帧 0 的 IK 关闭键」「插值曲线是不是常量默认块」
这些断言是在**产物字节**上做的，不靠被实现自己解释一遍。

逐条对着票面的验收清单：
  * 一条命令写出 VMD（+ manifest）      -> test_writes_vmd_and_manifest_is_verifiable
  * 物理骨骼逐帧稠密 / 非物理骨骼稀疏   -> test_dense_physics_and_sparse_fk_key_counts
  * 插值曲线是真实贝塞尔、随运动变化    -> test_curves_are_real_bezier_not_a_constant_default_block
  * 帧 0 写出 IK 关闭键                 -> test_frame0_ik_off_key_replaces_the_source_ik_tracks
  * 受付与/付与親影响的骨骼写逆变换值   -> test_append_children_get_the_inverse_transformed_local
  * 每个模型实例各出一份 VMD            -> test_writes_vmd_and_manifest_is_verifiable（文件名规则）
  * 自洽（必要但不充分）                -> test_baked_vmd_replays_into_the_same_world_matrices
  * 物理确实进了产物                    -> test_physics_profile_changes_the_artifact
  * 确定性                              -> test_two_runs_are_bit_identical
  * 端到端（无头 Blender + mmd_tools）  -> 不在这里：Blender 很慢，是**手动**门槛，
                                          见 tools/blender_bake_check.bat + tools/compare_bake_blender.py
                                          与票 06 Comments 里的实测数字
"""

import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp", "t06")

# VMD 的 64 字节插值块里，通道 k 的 (x1, y1, x2, y2) 落在字节 16k + {0,4,8,12}
# （mmd_tools core/vmd/exporter.py::__getVMDBoneInterpolation 与真实 MMD 产物一致；
#  src/io/vmd_file.cpp::put_bone_interpolation 写的是同一套布局）。
DEFAULT_BLOCK = bytes(
    [20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
     20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
     20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
     20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0]
)


if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（tests/ground_truth.py）

# 真实资产（hutao.pmx）不在仓库里（ADR-0005）。原来本文件自己写了一份「往上找父目录」的副本
# （4 种候选、找不到返回 None ⇒ 调用处静默 skip）；**那份已删**，定位规则只剩 tests/ground_truth.py 一份。
HUTAO_REL = ("hutao", "hutao.pmx")
HUTAO_ENV = "MMDM_HUTAO"


def require_hutao():
    """要 hutao.pmx：**现场整体不在本机 ⇒ 跳过**（理由里带它找过的全部候选）；**现场在而文件不在 ⇒ 红**。"""
    return gt.require(*HUTAO_REL, env=HUTAO_ENV)


# 票 49（坑 2）：这条 skip 理由原来只有一句 "no tok.vmd / tok-baked-hutao.vmd near hutao.pmx" ——
# **原因、找过的全部路径、取回命令**三样都没有（违反 AGENTS.md ② / docs/agents/test-disciplines.md §2）。
# 下面两个函数是那条理由的**唯一**来源：候选表与理由分开，`tests/test_02_discipline_docs.py` 有一条
# 守卫逐条钉着「每一条找过的路径都在理由里 + 取回命令在理由里」（把候选文本删掉 ⇒ 守卫红）。
TOK_MOTION_NAMES = ("tok.vmd", "tok-baked-hutao.vmd")   # 这条用例能用的两份源动作
TOK_MOTION_FETCH = (
    "按 docs/mmd-oracle-refresh.md 用真实 MMD 采一份真值现场到 <repo>/.dsh/ground/ 下"
    "（tok.vmd / tok-baked-hutao.vmd 就放在现场根）；已经有现成的现场就用 $MMDM_GROUND_DIR 指过去"
    "（<py> tests/ground_truth.py 会把候选与结论打出来）")


def tok_motion_candidates(model):
    """本条用例找过的**全部**候选路径 `(标签, 路径)`，顺序 = 查找顺序。"""
    directories = (
        ("hutao.pmx 所在目录（= 真值现场的 hutao/）", os.path.dirname(model)),
        ("hutao/ 的上一级（= 真值现场根）", os.path.dirname(os.path.dirname(model))),
        ("本测试树的仓库根（REPO_ROOT）", REPO_ROOT),
    )
    return [("%s 下的 %s" % (label, name), os.path.join(directory, name))
            for label, directory in directories for name in TOK_MOTION_NAMES]


def tok_motion_missing_reason(model, candidates):
    """一条源动作都找不到时的 skip 理由：**原因 + 找过的全部路径（标明在不在）+ 取回命令**。"""
    return ("真实资产端到端要的源动作一份都不在（%s）；hutao.pmx 是在的（%s）。找过的全部候选路径"
            "（按查找顺序）：%s。取回命令：%s"
            % (" / ".join(TOK_MOTION_NAMES), model,
               "; ".join("%s -> %s%s" % (label, path,
                                         "(存在)" if os.path.isfile(path) else "(不存在)")
                         for label, path in candidates),
               TOK_MOTION_FETCH))


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def combined(process):
    return (process.stdout or "") + (process.stderr or "")


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def bake(name, model, motion, start, end, *extra, profile=None):
    """跑一次 bake，返回 (输出目录, 进程)；要求 rc=0。"""
    out = case_dir(name)
    args = ["bake", "--model", model, "--output-dir", out, "--start", str(start), "--end", str(end)]
    if motion:
        args += ["--motion", motion]
    if profile is not None:
        args += ["--profile", profile]
    args += list(extra)
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("bake failed (rc=%d):\n%s" % (process.returncode, combined(process)))
    return out, process


def vmd_name(model_path):
    stem = os.path.splitext(os.path.basename(model_path))[0]
    return stem + "_baked.vmd"


# --------------------------------------------------------------------------- #
# 独立的最小 VMD 读取器（只读测试关心的字段）
# --------------------------------------------------------------------------- #

def parse_vmd(path):
    raw = open(path, "rb").read()
    assert raw[:20] == b"Vocaloid Motion Data", "not a VMD: %s" % path
    offset = 50
    count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4
    bones = []
    for _ in range(count):
        name = raw[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        position = struct.unpack_from("<3f", raw, offset + 19)
        rotation = struct.unpack_from("<4f", raw, offset + 31)
        interp = raw[offset + 47:offset + 111]
        bones.append({"name": name, "frame": frame, "position": position, "rotation": rotation, "interp": interp})
        offset += 111
    morph_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4
    morphs = []
    for _ in range(morph_count):
        name = raw[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        weight = struct.unpack_from("<f", raw, offset + 19)[0]
        morphs.append({"name": name, "frame": frame, "weight": weight})
        offset += 23
    camera_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4 + camera_count * 61
    light_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4 + light_count * 28
    shadow_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4 + shadow_count * 8
    ik_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4
    ik = []
    for _ in range(ik_count):
        frame = struct.unpack_from("<I", raw, offset)[0]
        visible = raw[offset + 4]
        offset += 5
        entries = struct.unpack_from("<i", raw, offset)[0]
        offset += 4
        enables = []
        for _ in range(entries):
            name = raw[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, raw[offset + 20]))
            offset += 21
        ik.append({"frame": frame, "visible": visible, "enables": enables})
    assert offset == len(raw), "trailing bytes: %d != %d" % (offset, len(raw))
    return {"bones": bones, "morphs": morphs, "ik": ik, "bytes": len(raw), "model_name": raw[30:50]}


def channel(interp, index):
    return tuple(interp[index * 16 + 4 * j] for j in range(4))


def track(parsed):
    out = {}
    for key in parsed["bones"]:
        out.setdefault(key["name"], []).append(key)
    return out


def reader_curve(block, index):
    """我们的 reader 看到的通道 index 的 (x1,y1,x2,y2) —— 真实 MMD 布局。

    64 字节块 = 4 个 16 字节的通道块（起点 0/16/32/48），块内 stride 4。
    这是 mmd_tools 导入侧的读法（vmd/importer.py:498 convert_interpolation((0, 16, 32)) 与
    :547 interp[idx : idx + 16 : 4]）。票 10 之前我们（和 saba）读的是转置形式 block[index + 4*j]，
    只在 X/Y 上碰巧一致；票 10 已改为真实布局。
    """
    return channel(block, index)


def rebuild_block(curves):
    """按 src/io/vmd_file.cpp::put_bone_interpolation 的布局把 4 条曲线拼回 64 字节。"""
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def inspect_model(model, motion=None):
    args = ["inspect", "--model", model, "--format", "json"]
    if motion:
        args += ["--motion", motion]
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("inspect failed:\n%s" % combined(process))
    return json.loads(process.stdout)["models"][0]


def load_world_matrices(path):
    table = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            table[(int(row["frame"]), row["bone"])] = [float(v) for v in row["m"]]
    return table


def per_frame_max_deviation(a, b):
    """每一帧上所有共同骨的最大 |Δ|（4x4 世界矩阵的全部 16 个数）。"""
    out = {}
    for (frame, bone) in sorted(set(a) & set(b)):
        deviation = max(abs(x - y) for x, y in zip(a[(frame, bone)], b[(frame, bone)]))
        if deviation > out.get(frame, -1.0):
            out[frame] = deviation
    return out


def world_max_deviation(a, b):
    common = sorted(set(a) & set(b))
    worst = (0.0, None)
    for key in common:
        deviation = max(abs(x - y) for x, y in zip(a[key], b[key]))
        if deviation > worst[0]:
            worst = (deviation, key)
    return worst, len(common)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------- #
# 用例
# --------------------------------------------------------------------------- #

class TestBakeOutputs(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)

    def test_writes_vmd_and_manifest_is_verifiable(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        out, process = bake("drop-manifest", model, motion, 0, 30)
        text = combined(process)
        vmd = os.path.join(out, vmd_name(model))
        manifest_path = os.path.join(out, "manifest.json")
        self.assertTrue(os.path.isfile(vmd), "no VMD at %s\n%s" % (vmd, text))
        self.assertTrue(os.path.isfile(manifest_path), "no manifest at %s" % manifest_path)
        self.assertIn("[OK] bake", text)
        # 文件名规则：<模型文件主干名>_baked.vmd（票面 Comments 写清的就是这一条）
        self.assertEqual(os.path.basename(vmd), "single-body-drop_baked.vmd")

        manifest = json.load(open(manifest_path, encoding="utf-8"))
        self.assertEqual(manifest["schema"], "mmdm.manifest/1")
        self.assertEqual(manifest["timeline"]["fps"], 30)
        self.assertEqual(manifest["timeline"]["start"], 0)
        self.assertEqual(manifest["timeline"]["end"], 30)
        self.assertEqual(manifest["timeline"]["frames"], 31)
        self.assertEqual(manifest["physics"]["substeps"], 2)
        self.assertEqual(manifest["physics"]["profile_name"], "stable")
        self.assertGreaterEqual(manifest["physics"]["profile_version"], 1)
        self.assertRegex(manifest["physics"]["profile_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(manifest["bullet"]["bt_bullet_version"], 276)
        self.assertEqual(manifest["conventions"]["unit"], "mmd_unit_8cm")
        self.assertEqual(manifest["conventions"]["coordinate_system"], "mmd")
        self.assertEqual(manifest["conventions"]["handedness"], "left")
        self.assertEqual(manifest["conventions"]["up_axis"], "y")
        self.assertEqual(manifest["conventions"]["fps"], 30)
        self.assertEqual(manifest["operators"][0]["name"], "bake")
        roles = {(entry["role"], os.path.basename(entry["path"])) for entry in manifest["inputs"]}
        self.assertIn(("model", "single-body-drop.pmx"), roles)
        self.assertIn(("motion", "single-body-drop.vmd"), roles)
        outputs = manifest["outputs"]
        self.assertEqual([entry["role"] for entry in outputs], ["baked_motion"])
        self.assertEqual(os.path.basename(outputs[0]["path"]), "single-body-drop_baked.vmd")
        # manifest 里的 sha256/字节数必须与实际产物一致
        self.assertEqual(outputs[0]["sha256"], sha256_of(vmd))
        self.assertEqual(outputs[0]["bytes"], os.path.getsize(vmd))
        for entry in manifest["inputs"]:
            self.assertEqual(entry["sha256"], sha256_of(entry["path"]))
        # 票 08 的校验器必须认这份 manifest（模型/动作/产物/哈希全都自洽）
        verify = run_mmdm("report", "--verify", manifest_path)
        self.assertEqual(verify.returncode, 0, "report --verify failed:\n%s" % combined(verify))

    def test_dense_physics_and_sparse_fk_key_counts(self):
        """物理刚体的宿主骨逐帧稠密；纯 FK 骨保持源动作的稀疏关键帧（一个键都不多加）。"""
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        out, _ = bake("drop-keys", model, motion, 0, 30)
        baked = track(parse_vmd(os.path.join(out, vmd_name(model))))
        source = track(parse_vmd(motion))

        # 落下物 是模式 1（physics）刚体的宿主 -> 0..30 每帧一个键 = 31
        self.assertEqual(len(baked["落下物"]), 31)
        self.assertEqual([key["frame"] for key in baked["落下物"]], list(range(31)))
        # 全ての親 是纯 FK：源动作有 2 个键（0 / 30），烘焙后**还是 2 个键**
        self.assertEqual(len(baked["全ての親"]), len(source["全ての親"]))
        self.assertEqual([key["frame"] for key in baked["全ての親"]],
                         [key["frame"] for key in source["全ての親"]])
        # 地面 是模式 0（跟随骨骼）的宿主：不是物理驱动，源动作也没有键 -> 烘焙产物里没有键
        self.assertNotIn("地面", baked)
        total_dense = 31
        total_sparse = len(baked["全ての親"])
        self.assertEqual(len(baked["落下物"]) + len(baked["全ての親"]), total_dense + total_sparse)

    def test_curves_are_real_bezier_not_a_constant_default_block(self):
        """稠密骨骼的插值曲线从轨迹推出来（不是常量默认块），稀疏骨骼沿用源动作的真实曲线。"""
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        out, _ = bake("pendulum-curves", model, motion, 0, 40)
        baked = track(parse_vmd(os.path.join(out, vmd_name(model))))
        source = track(parse_vmd(motion))

        dense_blocks = [key["interp"] for key in baked["棒"]]
        self.assertEqual(len(dense_blocks), 41)
        # (a) 稠密骨骼的曲线**不是**常量默认块
        self.assertNotEqual(dense_blocks[0], DEFAULT_BLOCK,
                            "a per-frame-dense bone still got the constant default interpolation block")
        # (b) 曲线随轨迹变化：摆的来回换向会把切线从 >1/3 翻到 <1/3
        self.assertGreater(len(set(dense_blocks)), 10,
                           "the dense bone's curves do not vary with the trajectory: %d distinct block(s)"
                           % len(set(dense_blocks)))
        # (c) 负对照：源动作的曲线**也是**非默认的，所以 (a) 不是「反正都一样」的假断言
        source_blocks = [key["interp"] for key in source["支点"]]
        self.assertTrue(all(block != DEFAULT_BLOCK for block in source_blocks))

        # 稀疏骨骼（支点）的曲线必须逐字节等于「我们的 reader 从源文件读到的那 4 条曲线」——
        # 烘焙的保真契约就是这一条：消费者重放烘出的文件，要拿到我们求值时用的同一条曲线。
        baked_sparse = {key["frame"]: key["interp"] for key in baked["支点"]}
        for key in source["支点"]:
            layer = baked_sparse[key["frame"]]
            expected = rebuild_block([reader_curve(key["interp"], index) for index in range(4)])
            self.assertEqual(layer, expected,
                             "frame %d: the sparse key did not keep the curve our reader read" % key["frame"])
            # 四条通道都逐字节保住源曲线。票 10 修好 reader 之前，这里只能对 Z/R 比 x1 以外的三个值
            # （那时 nanoem 只给前 16 字节）。修好之后必须全比 —— 否则这条用例会退化成
            # 「对旧缺陷的无条件接受」。
            for index in range(4):
                self.assertEqual(channel(layer, index), channel(key["interp"], index),
                                 "channel %d of frame %d was not preserved" % (index, key["frame"]))

    def test_frame0_ik_off_key_replaces_the_source_ik_tracks(self):
        """帧 0 一条 IK 关闭键；源动作里「帧 15 重新打开 IK」的轨道**不能**被搬过去。"""
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        motion = os.path.join(FIXTURES, "single-leg-ik.vmd")
        source = parse_vmd(motion)
        # 源动作：0=关、15=开、30=关 —— 如果照搬，消费者会在帧 15 重新解 IK
        self.assertEqual([key["frame"] for key in source["ik"]], [0, 15, 30])
        self.assertTrue(any(enable == 1 for _key in source["ik"] for _name, enable in _key["enables"]))

        out, _ = bake("leg-ik", model, motion, 0, 30)
        baked = parse_vmd(os.path.join(out, vmd_name(model)))
        self.assertEqual(len(baked["ik"]), 1, "the bake must write exactly one IK-off key (frame 0)")
        key = baked["ik"][0]
        self.assertEqual(key["frame"], 0)
        self.assertEqual(key["visible"], 1)
        self.assertEqual(len(key["enables"]), 1)
        name, enable = key["enables"][0]
        self.assertEqual(name, "左足ＩＫ")
        self.assertEqual(enable, 0, "the frame-0 IK key must DISABLE the chain")

        # IK 链的 link（左足/左ひざ）逐帧稠密；IK 骨自己（左足ＩＫ）保持源动作的 2 个键
        tracks = track(baked)
        self.assertEqual(len(tracks["左足"]), 31)
        self.assertEqual(len(tracks["左ひざ"]), 31)
        self.assertEqual([key["frame"] for key in tracks["左足ＩＫ"]], [0, 30])

    def test_append_children_get_the_inverse_transformed_local(self):
        """受付与影响的骨骼写的是「逆变换后的局部值」：这两根子骨自己没有任何动画，所以是恒等。"""
        model = os.path.join(FIXTURES, "append-chain.pmx")
        motion = os.path.join(FIXTURES, "append-chain.vmd")
        out, _ = bake("append", model, motion, 0, 20, "--ground-truth", os.path.join(TMP, "append", "gt.jsonl"))
        baked = track(parse_vmd(os.path.join(out, vmd_name(model))))
        for name in ("回転付与子", "移動付与子"):
            self.assertEqual(len(baked[name]), 21, "%s must be per-frame dense (append has no off switch)" % name)
            for key in baked[name]:
                x, y, z, w = key["rotation"]
                self.assertAlmostEqual(w, 1.0, places=6, msg="%s frame %d: %r" % (name, key["frame"], key["rotation"]))
                self.assertLess(max(abs(x), abs(y), abs(z)), 1e-6)
                self.assertLess(max(abs(v) for v in key["position"]), 1e-6)
        # 源动作的「親」在帧 20 转了 30 度（0.2588 = sin(15°)）——若把**终值**直接写进去，
        # 回転付与子 的局部旋转会是 0.6*30° = 18°（x ≈ 0.1564），上面的恒等断言就会失败。
        source = track(parse_vmd(motion))
        last = [key for key in source["親"] if key["frame"] == 20][0]
        self.assertAlmostEqual(last["rotation"][0], 0.258819, places=5)
        # 反证：终值确实不是恒等（用世界矩阵反算子骨的局部 = inv(父世界) * 子世界）
        # 如果 bake 写的是终值而不是逆变换后的局部值，上面那两条恒等断言就会失败。
        gt = load_world_matrices(os.path.join(TMP, "append", "gt.jsonl"))
        parent_world = gt[(20, "親")]
        child_world = gt[(20, "回転付与子")]
        final_local = mat_mul(inverse_rigid(parent_world), child_world)
        self.assertGreater(abs(final_local[0]), 0.05,
                           "the FINAL local of the append child should be far from identity (%.4f)" % final_local[0])
        # 而写进 VMD 的是逆变换后的值（恒等），两者必须不同
        self.assertLess(abs(baked["回転付与子"][-1]["rotation"][0]), 1e-6)

    def test_baked_vmd_replays_into_the_same_world_matrices(self):
        """自洽（必要但不充分）：烘出的 VMD 喂回我们自己的 reader + SkeletonEvaluator（纯 FK、IK 关掉），
        逐帧世界矩阵与直接求值（含物理）的产物比。容差 1e-5 MMD 单位，实测远小于它。"""
        cases = [("single-body-drop", 0, 30), ("single-leg-ik", 0, 30), ("append-chain", 0, 20),
                 ("single-joint-pendulum", 0, 40)]
        for name, start, end in cases:
            model = os.path.join(FIXTURES, name + ".pmx")
            motion = os.path.join(FIXTURES, name + ".vmd")
            out = case_dir("selfcheck-" + name)
            ground_truth = os.path.join(out, "gt.jsonl")
            bake("selfcheck-" + name, model, motion, start, end, "--ground-truth", ground_truth)
            replay_path = os.path.join(out, "replay.jsonl")
            replay = run_mmdm("dump_bones", "--model", model, "--motion", os.path.join(out, vmd_name(model)),
                              "--output", replay_path, "--start", str(start), "--end", str(end))
            self.assertEqual(replay.returncode, 0, "dump_bones failed:\n%s" % combined(replay))
            truth = load_world_matrices(ground_truth)
            (worst, key), common = world_max_deviation(truth, load_world_matrices(replay_path))
            self.assertGreater(common, 0, "no common samples for %s" % name)
            # 容差：值本身是 float32（VMD 的键就是 4 字节 float），残余随模型的尺度放大
            # （同一个旋转的 1e-7 弧度误差在 80 单位的摆臂上就是 1e-5 单位）。
            extent = max(max(abs(m[3]), abs(m[7]), abs(m[11])) for m in truth.values())
            tolerance = 1e-5 * (1.0 + extent / 10.0)
            self.assertLess(worst, tolerance,
                            "%s: max world-matrix deviation %.3e at %s over %d samples (tol %.1e)"
                            % (name, worst, key, common, tolerance))

    def test_physics_profile_changes_the_artifact(self):
        """给 profile（物理推进）与不给（空实现）烘出的 VMD 必须不同，并给出量化差异。

        票 02 的返工项 ④（单摆样机从"两个动态刚体互钉、整体自由落体"改成"静态支点 + 一根真的摆起来的棒"）
        改了这条用例的**形状**：原样机上物理与空实现的差异要到帧 40 才成规模（峰值在末帧），新样机上
        **帧 0 就有**（票 11 的相位：帧 k 含本帧自己的子步）、峰值前移到摆动最猛的帧 6。
        原来的断言 `worst 落在帧 40` 其实钉的是旧样机"没有可绕之物"那个缺陷（绿灯站在缺陷上），
        所以这里换成**形状断言**：最早分歧帧、帧 0 的量级、峰值位置、差异随时间长出来。
        """
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        on_dir = case_dir("physics-on")
        off_dir = case_dir("physics-off")
        gt_on = os.path.join(on_dir, "gt.jsonl")
        gt_off = os.path.join(off_dir, "gt.jsonl")
        bake("physics-on", model, motion, 0, 40, "--ground-truth", gt_on, profile=PROFILE)
        bake("physics-off", model, motion, 0, 40, "--ground-truth", gt_off, "--physics", "off", profile=PROFILE)
        on_bytes = open(os.path.join(on_dir, vmd_name(model)), "rb").read()
        off_bytes = open(os.path.join(off_dir, vmd_name(model)), "rb").read()
        self.assertNotEqual(on_bytes, off_bytes, "physics did not enter the artifact")

        a = load_world_matrices(gt_on)
        b = load_world_matrices(gt_off)
        per_frame = per_frame_max_deviation(a, b)
        peak = max(per_frame.values())
        peak_frame = max(per_frame, key=lambda frame: per_frame[frame])
        frame0 = per_frame[0]          # 起始帧（--start 0）—— ADR-0009 之后它必须**逐位等于 FK 姿态**
        first_moving = per_frame[1]    # 起始帧之后的第一帧：物理从这里开始积累
        self.assertGreater(peak, 1.0,
                           "expected the physics to move a physics bone a lot; got %.3f at frame %d"
                           % (peak, peak_frame))
        # 帧 0 的差异必须存在（票 11 之后帧 k 含本帧自己的子步），但只该是**一帧**的量级：
        # 实测帧 0 = 0.128096（旧样机上是 0.0816）、峰值 = 1.14193 @ frame 6。
        # ★ 重锚（票 18，2026-09-28）★ 单摆样机的 VMD 带非默认曲线，所以求值一改这里的数就跟着变：
        #   峰值 1.150 -> 1.14193（帧 0 的 0.128 逐位未变）。三条断言都是**形状/量级**断言
        #   （最早分歧帧、帧 0 的上界、峰值位置、逐帧都有差异、尾部仍在动），一个都没放宽。
        #   复现：本用例把同一组数打成 `[INFO] pendulum physics vs none …`。
        # ★ 重锚（票 03，ADR-0009）★ 起始帧内**不推进物理** ⇒ 帧 0 的物理差异必须**恰好是 0**
        #   （这一帧的输出逐位等于作者写下的 FK 姿态），最早分歧帧因此是**帧 1**。
        #   本用例在票 03 之前钉的是旧口径（"帧 k 含本帧自己的子步"，帧 0 实测 0.128096）。
        #   实测（票 03 的构建，--substeps 2）：帧 0 = 0、帧 1 = 0.107812725、峰值 = 1.151793122 @ 帧 7、
        #   末 10 帧峰值 = 1.031241805。形状断言（峰值在哪、逐帧都在动、尾部还很大）一条没放宽，
        #   只是把"帧 0 有差异"换成了"帧 0 **必须没有**差异 + 帧 1 起才有"。
        self.assertEqual(frame0, 0.0, "起始帧（帧 0）的输出必须逐位等于 FK 姿态：实测差值 %g" % frame0)
        self.assertGreater(first_moving, 1e-3, "起始帧之后必须真的动了：实测 %g" % first_moving)
        self.assertLess(first_moving, 0.2, "起始帧之后的第一帧只该积累一帧的物理：实测 %g" % first_moving)
        self.assertGreater(peak, 5.0 * first_moving,
                           "差异必须随时间长出来（帧 1 = %g，peak = %g）" % (first_moving, peak))
        # ★ 顺手修掉一个**空转断言**（票 03 发现的）★ 旧写法是 `self.assertEqual(min(per_frame), 0)`，
        #   而 `min(dict)` 取的是**最小的键**，永远是 0 —— 那条断言无论内容怎么变都不会红。
        #   现在按"值 > 1e-6 的最小帧号"来判，并且要求它**恰好是 1**（帧 0 必须没有差异）。
        earliest_differing = min(frame for frame, value in per_frame.items() if value > 1e-6)
        self.assertEqual(earliest_differing, 1,
                         "最早分歧帧应当是起始帧之后的那一帧（帧 0 不许有差异）：实测 %d" % earliest_differing)
        self.assertTrue(all(value > 1e-6 for frame, value in per_frame.items() if frame >= 1),
                        "物理必须从帧 1 起每一帧都在产物里：只有 %d/%d 帧有差异"
                        % (sum(1 for frame, value in per_frame.items() if frame >= 1 and value > 1e-6),
                           len(per_frame) - 1))
        self.assertLessEqual(peak_frame, 10,
                             "峰值应当落在摆动最猛的早期：实测在帧 %d" % peak_frame)
        tail = max(per_frame[frame] for frame in sorted(per_frame)[-10:])
        self.assertGreater(tail, 2.0 * first_moving,
                           "差异必须延续到尾部，不只是开头动一下（帧 1 = %g，末 10 帧峰值 = %g）"
                           % (first_moving, tail))
        # 把实测值打出来，好让上面注释里的数字**可核对**（票 18 重锚时就是这么核的）：
        print("[INFO] pendulum physics vs none: frame0=%g peak=%g @ frame %d tail=%g (per frame %s)"
              % (frame0, peak, peak_frame, tail, ["%.4g" % per_frame[frame] for frame in sorted(per_frame)]))
        # 键的布局两侧相同（物理只改值，不改稠密/稀疏分流）
        self.assertEqual(len(parse_vmd(os.path.join(on_dir, vmd_name(model)))["bones"]),
                         len(parse_vmd(os.path.join(off_dir, vmd_name(model)))["bones"]))

    def test_two_runs_are_bit_identical(self):
        """确定性：同一输入连跑两次（不同目录）-> 产物与 manifest 逐位相同（票 08 的比较器）。"""
        checker = os.path.join(REPO_ROOT, "tools", "check_determinism.py")
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        workdir = case_dir("determinism")
        process = subprocess.run(
            [sys.executable, checker, "--workdir", workdir, "--", MMDM, "bake", "--model", model,
             "--motion", motion, "--output-dir", "{out}", "--start", "0", "--end", "40",
             "--profile", PROFILE],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
        self.assertEqual(process.returncode, 0, "check_determinism failed:\n%s\n%s"
                         % (process.stdout, process.stderr))

    def test_default_profile_warns_it_is_the_builtin_default(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        _out, process = bake("default-profile", model, motion, 0, 5)
        text = combined(process)
        self.assertIn("bake.physics_profile_builtin_default", text)
        self.assertIn("built-in default", text)
        # 给了 --profile 就不该再发这条警告
        _out2, named = bake("named-profile", model, motion, 0, 5, profile=PROFILE)
        self.assertNotIn("bake.physics_profile_builtin_default", combined(named))
        # manifest 里 profile 的来源可追
        manifest = json.load(open(os.path.join(case_dir("named-profile"), "manifest.json"), encoding="utf-8"))
        self.assertEqual(manifest["operators"][0]["params"]["profile_origin"], "file-path")

    def test_builtin_default_matches_the_named_stable_profile(self):
        """缺省（内置默认）与 --profile profiles/stable.json 必须烘出**逐位相同**的 VMD。

        票面要求「缺省用 profiles/stable.json 的内置等价物」；这条**能失败**：src/physics 的结构默认值与
        stable.json 有一处不同（solver.split_impulse 是引擎默认 true，文件里显式写 false），bake 的缺省路径
        就地对齐到文件的值（见 src/bake/bake_operator.cpp）。谁改了一边没改另一边，这里立刻红。

        用摆（有模式 1 刚体、参数真的会进结果）：单刚体下落的 3 根骨太简，split_impulse 可能量不出来。
        """
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        builtin_dir, builtin = bake("builtin-default-equivalence", model, motion, 0, 40)
        named_dir, _ = bake("builtin-default-equivalence-named", model, motion, 0, 40, profile=PROFILE)
        self.assertIn("bake.physics_profile_builtin_default", combined(builtin))

        builtin_bytes = open(os.path.join(builtin_dir, vmd_name(model)), "rb").read()
        named_bytes = open(os.path.join(named_dir, vmd_name(model)), "rb").read()
        self.assertEqual(sha256_of(os.path.join(builtin_dir, vmd_name(model))),
                         sha256_of(os.path.join(named_dir, vmd_name(model))),
                         "the built-in default is not numerically equivalent to profiles/stable.json "
                         "(%d vs %d bytes)" % (len(builtin_bytes), len(named_bytes)))

        # manifest 除 profile 相关字段外必须完全一致（产物哈希当然也一致，因为字节相同）
        a = json.load(open(os.path.join(builtin_dir, "manifest.json"), encoding="utf-8"))
        b = json.load(open(os.path.join(named_dir, "manifest.json"), encoding="utf-8"))
        for manifest in (a, b):
            manifest.pop("physics")
            manifest.pop("operators")
        self.assertEqual(a, b)

    def test_error_paths(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        cases = [
            (["bake"], "requires --model"),
            (["bake", "--model", model], "requires --output-dir"),
            (["bake", "--model", model, "--output-dir", TMP, "--physics", "maybe"], "--physics expects"),
            (["bake", "--model", model, "--output-dir", TMP, "--start", "10", "--end", "5"], "before --start"),
            (["bake", "--model", model, "--motion", motion, "--output-dir", TMP, "--profile",
              "no/such/profile.json"], "does not exist"),
        ]
        for args, needle in cases:
            process = run_mmdm(*args)
            self.assertNotEqual(process.returncode, 0, "expected a failure for %r" % (args,))
            self.assertIn("[FAIL]", combined(process))
            self.assertIn(needle, combined(process), "unexpected message for %r:\n%s" % (args, combined(process)))

    def test_real_asset_end_to_end(self):
        """真资产：hutao + tok.vmd（**稀疏**源动作）烘一遍，自洽 + 稀疏性数字。

        门在用例里（不是模块级 skipUnless）：现场整体不在 ⇒ gt.require 抛 SkipTest（带全部候选）；
        现场在而 hutao.pmx 不在 ⇒ **红**。
        """
        model = require_hutao()
        candidates = tok_motion_candidates(model)
        motion = None
        for _label, candidate in candidates:
            if os.path.isfile(candidate):
                motion = candidate
                break
        if not motion:
            # AGENTS.md ②：skip 理由 = **原因 + 找过的全部路径（标明在不在）+ 取回命令**。
            # 三样都由 tok_motion_missing_reason() 生成（tests/test_02_discipline_docs.py 有守卫钉着它）。
            self.skipTest(tok_motion_missing_reason(model, candidates))
        out = case_dir("hutao")
        ground_truth = os.path.join(out, "gt.jsonl")
        process = run_mmdm("bake", "--model", model, "--motion", motion, "--output-dir", out,
                           "--ground-truth", ground_truth, "--profile", PROFILE)
        self.assertEqual(process.returncode, 0, combined(process))
        text = combined(process)
        self.assertIn("[OK] bake", text)
        self.assertIn("need per-frame keys", text)

        replay_path = os.path.join(out, "replay.jsonl")
        replay = run_mmdm("dump_bones", "--model", model, "--motion", os.path.join(out, vmd_name(model)),
                          "--output", replay_path)
        self.assertEqual(replay.returncode, 0, combined(replay))
        (worst, key), common = world_max_deviation(load_world_matrices(ground_truth),
                                                   load_world_matrices(replay_path))
        self.assertGreater(common, 100000)
        self.assertLess(worst, 1e-4, "hutao: max deviation %.3e at %s" % (worst, key))


def mat_mul(a, b):
    out = [0.0] * 16
    for i in range(4):
        for j in range(4):
            out[i * 4 + j] = sum(a[i * 4 + k] * b[k * 4 + j] for k in range(4))
    return out


def inverse_rigid(matrix):
    """世界矩阵的刚体逆（左上 3x3 转置 + 平移回代），布局是行主序的 16 个数。"""
    rotation = [[matrix[0], matrix[1], matrix[2]],
                [matrix[4], matrix[5], matrix[6]],
                [matrix[8], matrix[9], matrix[10]]]
    translation = [matrix[3], matrix[7], matrix[11]]
    out = [0.0] * 16
    for i in range(3):
        for j in range(3):
            out[i * 4 + j] = rotation[j][i]
    for i in range(3):
        out[i * 4 + 3] = -(out[i * 4] * translation[0] + out[i * 4 + 1] * translation[1]
                           + out[i * 4 + 2] * translation[2])
    out[15] = 1.0
    return out


if __name__ == "__main__":
    unittest.main()
