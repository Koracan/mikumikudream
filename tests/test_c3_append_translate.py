#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 C3：移動付与（平移付与）的语义 = 付与親的**动画平移** × 付与率（求值 + bake 的逆变换）。

真值（真实 MikuMikuDance v9.32 x64，plan §15.2 A1；★ 票 48 起采集物**就在仓库里** ★：
`assets/oracle/append-translate/oracle.jsonl`（sha256 `153e1755…`，逐字节复制自
`.dsh/ground/collect/append-translate/out/oracle.jsonl`，入库**零改动** —— 它的 provenance 钉的
model/motion sha256 与本文件下面的两个常量逐字节一致，见 `assets/oracle/README.md` 的「票 48」一节）：

    付与親       动画平移每帧 +0.3 X（31 帧稠密键）→ 世界位移 +9.000000
    移動付与子1  （付与率 1.0，层次父 = 全ての親，只开 0x0200）→ 世界位移 +9.000000
    移動付与子2  （付与率 0.5，同上）→ 世界位移 +4.500000
    対照         （无付与标记 = 样机内部负控）→ 0.000000
    逐帧恒等式：max|c1 − p| = 4.77e-07、max|c2 − 0.5·p| = 2.38e-07（float32 噪声）

改前（`src/eval/skeleton_evaluator.cpp::apply_append` 的平移源取 `base_translate -
initial_translate`，即只有骨骼形态带来的位移）：子1 / 子2 的世界位移 = 0.000000
（与真值差 9.000000 / 4.500000）。本文件的判据是**解析解**，不是拿实现自己的输出当期望值：

    付与親 局部 x = 0.3·f        （它的父骨 全ての親 不动，所以世界 x 也是 0.3·f）
    子1   世界 x = 1.0 + 0.3·f   （静止偏移 1.0 + 付与率 1.0 × 付与親的动画平移）
    子2   世界 x = 2.0 + 0.15·f  （静止偏移 2.0 + 付与率 0.5 × 付与親的动画平移）
    対照  世界 x = 1.0（恒）

**变量隔离**在用例里独立重推一遍（不照抄票面）：子1/子2 的 flags **只含** 0x0200（不含 0x0100）、
付与率 1.0 / 0.5、付与親 = 付与親骨、**层次父 = 全ての親**（⇒ 层级继承解释不了位移），
VMD 里只有 付与親 一条轨（31 键稠密），三根子骨 0 键（⇒ 子骨自己的动画平移恒为 0，位移只能来自付与）。
PMX 的字节由 `test_c3c5_collect_assets.PmxWalker`（与 `src/io` 无关的独立最小解析器）读，
所以「付与率 / 标志位读错」会让本用例红。

bake 那一半（ADR-0004：受付与/付与親影响的骨骼写**逆变换后的局部值**）：消费者（MMD、mmd_tools）
总会重新施加付与（付与没有开关），所以烘出的子骨**局部平移**必须是「去掉付与影响后的值」。
按同一套解析解：子骨自己的动画平移是 0（源动作里 0 键），付与量由消费者按付与率重新施加
⇒ 写进 VMD 的 key 必须是 **x = 0**；而子骨的**终值**局部 x 是 1.0 + 0.3·f（子2：2.0 + 0.15·f）——
把终值直接写进去就会在 MMD 里被**再加一次**（世界位移 19.0 而不是真值的 9.0，就是「烘出来的动作
位移翻倍」）。本文件同时钉「写进去的是 0」与「终值确实不是 0」两侧，并做一次纯 FK 回放对账。
"""
import importlib.util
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

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp", "c3")

MODEL = os.path.join(FIXTURES, "append-translate.pmx")
MOTION = os.path.join(FIXTURES, "append-translate.vmd")

# 样机字节锚点（= assets/fixtures/manifest.json 与真值 provenance.json 里的 sha256）：
# 下面的解析解是按**这些确切的字节**推出来的，样机一改就必须重新推、重新采真值。
MODEL_SHA256 = "cda86219d76119d9a7edeb4af87a78f0afae4892727f85592e169c3b344c648e"
MOTION_SHA256 = "c32657511611a90af3601919c0e11dc10641dafe4362fa74d5e4a8e1096ff303"

PARENT = "付与親"
CHILD_FULL = "移動付与子1"
CHILD_HALF = "移動付与子2"
CONTROL = "対照"
ROOT_BONE = "全ての親"
BONES = (ROOT_BONE, PARENT, CHILD_FULL, CHILD_HALF, CONTROL)

RATE = {CHILD_FULL: 1.0, CHILD_HALF: 0.5}
REST_X = {ROOT_BONE: 0.0, PARENT: 0.0, CHILD_FULL: 1.0, CHILD_HALF: 2.0, CONTROL: 1.0}
REST_YZ = {CHILD_FULL: (1.0, 0.0), CHILD_HALF: (1.0, 0.0), CONTROL: (0.5, 0.0)}
PER_FRAME_X = 0.3          # 付与親 的动画平移：每帧 +0.3 X（帧 0..30）
LAST_FRAME = 30
POS_TOL = 1.0e-5           # 值本身是 float32（VMD 的键就是 4 字节 float）


def _load_c3c5_helpers():
    """拿 test_c3c5_collect_assets 里的**独立**最小 PMX 遍历器（不 import 项目里的任何东西）。"""
    path = os.path.join(HERE, "test_c3c5_collect_assets.py")
    spec = importlib.util.spec_from_file_location("_c3c5_collect_assets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


C3C5 = _load_c3c5_helpers()


sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def combined(process):
    return (process.stdout or "") + (process.stderr or "")


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def read_vmd_bone_keys(path):
    """只读 VMD 的骨骼段（自带的极小解析器，不 import 项目代码也不 import 别的测试）。"""
    with open(path, "rb") as handle:
        raw = handle.read()
    assert raw[:20] == b"Vocaloid Motion Data", "not a VMD: %s" % path
    count = struct.unpack_from("<i", raw, 50)[0]
    offset = 54
    keys = []
    for _ in range(count):
        name = raw[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        position = struct.unpack_from("<3f", raw, offset + 19)
        rotation = struct.unpack_from("<4f", raw, offset + 31)
        keys.append({"name": name, "frame": frame, "position": position, "rotation": rotation})
        offset += 111
    assert offset <= len(raw), "trailing structure mismatch in %s" % path
    return keys


def track(keys):
    out = {}
    for key in keys:
        out.setdefault(key["name"], []).append(key)
    return out


def load_world_positions(path):
    """dump_bones --format json / bake --ground-truth 的 JSONL -> {(frame, bone): (x, y, z)}。"""
    table = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            matrix = row["m"]
            table[(int(row["frame"]), row["bone"])] = (matrix[3], matrix[7], matrix[11])
    return table


# 真实 MMD 的采集物 ★ 票 48 起在**仓库里** ★：assets/oracle/append-translate/oracle.jsonl。
# 历史：本文件先是自己写了一份「往上找父目录」的副本 + 模块级 skipUnless，后来定位规则只剩
# tests/ground_truth.py 一份（去仓库外读）—— 入库之后**那条依赖也没有了** ⇒ 本文件**不再 import
# ground_truth**（这份字节连同它的 sha256 一起随仓库走）。
# $MMDM_APPEND_TRANSLATE_TRUTH 仍然保留：显式**文件**覆盖（设了却指不到文件 = 红），但被覆盖的
# 那份也**必须**逐字节等于下面的 sha256（否则「真值是关于这份字节的」这条前提就没了）。
TRUTH_PATH = os.path.join(ROOT, "assets", "oracle", "append-translate", "oracle.jsonl")
TRUTH_SHA256 = "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792"
TRUTH_ENV = "MMDM_APPEND_TRANSLATE_TRUTH"


def require_mmd_truth():
    """要采集物（库内）：$MMDM_APPEND_TRANSLATE_TRUTH 显式覆盖时用它；**文件不在 ⇒ 红**（不是 skip）。"""
    declared = os.environ.get(TRUTH_ENV)
    if declared:
        declared = os.path.abspath(declared)
        if not os.path.isfile(declared):
            raise AssertionError("$%s=%s 显式指向的这个文件不存在（显式指定却不在 = 环境坏了，"
                                 "不是「没有真值」）" % (TRUTH_ENV, declared))
        return declared
    if not os.path.isfile(TRUTH_PATH):
        raise AssertionError("库内真值不在：%s —— 它随仓库一起走（assets/oracle/append-translate/），"
                             "缺了 = 仓库不完整，不是「本机没有真值」" % TRUTH_PATH)
    return TRUTH_PATH


class FixtureIsolationTest(unittest.TestCase):
    """先证明「这份样机 + 动作能判这一条」，再谈数字（不然数字没有解释力）。"""

    def test_fixture_bytes_are_the_pinned_ones(self):
        self.assertEqual(sha256_file(MODEL), MODEL_SHA256,
                         "append-translate.pmx 的字节变了：解析解与真值都必须重新推")
        self.assertEqual(sha256_file(MOTION), MOTION_SHA256,
                         "append-translate.vmd 的字节变了：解析解与真值都必须重新推")

    def test_pmx_isolates_the_translation_append_bit(self):
        walker = C3C5.PmxWalker(C3C5.read_bytes(MODEL), "append-translate.pmx").walk_to_bones()
        by_name = {bone["name"]: bone for bone in walker.bones}
        for name, ratio in RATE.items():
            bone = by_name[name]
            self.assertTrue(bone["flags"] & 0x0200, name + " 必须开 移動付与（0x0200）")
            self.assertFalse(bone["flags"] & 0x0100, name + " 不能开 回転付与（0x0100，隔离变量）")
            self.assertAlmostEqual(bone["append"][1], ratio, places=6, msg=name + " 的付与率")
            self.assertEqual(bone["append"][0], by_name[PARENT]["index"], name + " 的付与親")
            # ★ 层次父是 全ての親（不是 付与親）：位移**不可能**由层级继承解释
            self.assertEqual(bone["parent"], by_name[ROOT_BONE]["index"],
                             name + " 的层次父必须是 全ての親（否则层级继承也能解释位移）")
        control = by_name[CONTROL]
        self.assertFalse(control["flags"] & 0x0300, "対照 骨不能有任何付与标记（内部负控）")
        self.assertIsNone(control["append"], "対照 骨的付与字段根本不该被写出")
        for name in (ROOT_BONE, PARENT):
            self.assertIsNone(by_name[name]["append"], name + " 自己不吃付与（两种口径同解）")

    def test_motion_drives_only_the_append_parent(self):
        tracks = track(read_vmd_bone_keys(MOTION))
        self.assertEqual(sorted(tracks), [PARENT], "VMD 里只能有付与親 一条轨（子骨 0 键的隔离）")
        keys = sorted(tracks[PARENT], key=lambda key: key["frame"])
        self.assertEqual([key["frame"] for key in keys], list(range(LAST_FRAME + 1)),
                         "付与親 必须是逐帧稠密键（插值不参与求值）")
        for key in keys:
            self.assertAlmostEqual(key["position"][0], PER_FRAME_X * key["frame"], places=5,
                                   msg="付与親 帧 %d 的动画平移 x" % key["frame"])
            self.assertAlmostEqual(max(abs(key["position"][1]), abs(key["position"][2])), 0.0, places=6)
            self.assertAlmostEqual(max(abs(key["rotation"][0]), abs(key["rotation"][1]),
                                       abs(key["rotation"][2])), 0.0, places=6)
            self.assertAlmostEqual(key["rotation"][3], 1.0, places=6)


class EvalAppendTranslateTest(unittest.TestCase):
    """求值侧：子骨的世界平移 = 付与親的**动画平移** × 付与率（解析解）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.out = os.path.join(case_dir("eval"), "dump.jsonl")
        process = run_mmdm("dump_bones", "--model", MODEL, "--motion", MOTION,
                           "--start", "0", "--end", str(LAST_FRAME), "--output", cls.out, "--format", "json")
        cls.process = process
        if process.returncode != 0:
            raise AssertionError("dump_bones failed (rc=%d):\n%s" % (process.returncode, combined(process)))
        cls.world = load_world_positions(cls.out)

    def test_parent_animation_translation_is_untouched(self):
        for frame in range(LAST_FRAME + 1):
            self.assertAlmostEqual(self.world[(frame, PARENT)][0], PER_FRAME_X * frame, delta=POS_TOL,
                                   msg="付与親 帧 %d 的世界 x（它自己不吃付与，两种口径同解）" % frame)
            self.assertAlmostEqual(self.world[(frame, ROOT_BONE)][0], 0.0, delta=POS_TOL)

    def test_child_world_x_is_the_parent_animation_translation_times_the_ratio(self):
        for name, ratio in RATE.items():
            for frame in range(LAST_FRAME + 1):
                want = REST_X[name] + ratio * PER_FRAME_X * frame
                got = self.world[(frame, name)][0]
                self.assertAlmostEqual(
                    got, want, delta=POS_TOL,
                    msg="%s 帧 %d 的世界 x：期望 %.6f（静止偏移 %.1f + 付与率 %.1f × 付与親的动画平移 "
                        "%.3f），实测 %.6f —— 只吃「骨骼形态带来的位移」时这里会恒等于静止偏移"
                        % (name, frame, want, REST_X[name], ratio, PER_FRAME_X * frame, got))

    def test_control_bone_stays_put_and_the_ratio_is_actually_discriminating(self):
        for frame in range(LAST_FRAME + 1):
            self.assertAlmostEqual(self.world[(frame, CONTROL)][0], REST_X[CONTROL], delta=POS_TOL,
                                   msg="対照（无付与标记）帧 %d 必须不动" % frame)
        displacement = {}
        for name in BONES:
            displacement[name] = self.world[(LAST_FRAME, name)][0] - self.world[(0, name)][0]
        self.assertAlmostEqual(displacement[PARENT], 9.0, delta=POS_TOL)
        self.assertAlmostEqual(displacement[CHILD_FULL], 9.0, delta=POS_TOL)
        self.assertAlmostEqual(displacement[CHILD_HALF], 4.5, delta=POS_TOL)
        self.assertAlmostEqual(displacement[CONTROL], 0.0, delta=POS_TOL)
        # 反证的分辨力：把付与率读成 1.0（或读成 0 / 丢了这条轨）都会让下面两条断言之一失败
        self.assertGreater(abs(displacement[CHILD_HALF] - displacement[PARENT]), 1.0,
                           "子2 的位移必须明显**不等于**付与親的位移（否则「率读成 1.0」就分辨不出来）")
        self.assertAlmostEqual(displacement[CHILD_HALF], 0.5 * displacement[PARENT], delta=POS_TOL)

    def test_children_do_not_drift_in_the_other_axes(self):
        for name in RATE:
            for frame in range(LAST_FRAME + 1):
                _, y, z = self.world[(frame, name)]
                rest_y, rest_z = REST_YZ[name]
                self.assertAlmostEqual(y, rest_y, delta=POS_TOL, msg="%s 帧 %d 的 y" % (name, frame))
                self.assertAlmostEqual(z, rest_z, delta=POS_TOL, msg="%s 帧 %d 的 z" % (name, frame))

    def test_matches_the_real_mmd_truth_all_four_bones(self):
        truth_path = require_mmd_truth()
        self.assertEqual(sha256_file(truth_path), TRUTH_SHA256,
                         "入库的真值字节被改动过 ⇒ 本文件的（以及解析解的）对账不再成立：%s" % truth_path)
        provenance_path = os.path.join(os.path.dirname(truth_path), "provenance.json")
        with open(provenance_path, encoding="utf-8") as handle:
            provenance = json.load(handle)
        self.assertEqual(provenance["model"]["0"]["sha256"], sha256_file(MODEL),
                         "真值采集时用的 PMX 与本仓库的样机不是同一份字节 ⇒ 不能拿来对账")
        self.assertEqual(provenance["motion"]["sha256"], sha256_file(MOTION),
                         "真值采集时用的 VMD 与本仓库的样机不是同一份字节 ⇒ 不能拿来对账")
        self.assertEqual(provenance["mmd_version"], "MikuMikuDance v9.32 x64")
        truth = load_world_positions(truth_path)
        worst = 0.0
        worst_key = None
        samples = 0
        for (frame, name), point in truth.items():
            if name not in BONES:
                continue
            got = self.world[(frame, name)]
            deviation = max(abs(got[axis] - point[axis]) for axis in range(3))
            samples += 1
            if deviation > worst:
                worst, worst_key = deviation, (frame, name)
        self.assertEqual(samples, len(BONES) * (LAST_FRAME + 1), "真值的 (帧, 骨) 覆盖不全")
        self.assertLess(worst, POS_TOL,
                        "与真实 MMD v9.32 的最大世界位置差 %.3e（在 %s）超过 %.1e" % (worst, worst_key, POS_TOL))


class BakeAppendReverseTransformTest(unittest.TestCase):
    """bake 侧：烘出的子骨**局部平移**是「去掉付与影响后的值」（= 0），不是终值。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.out = case_dir("bake")
        cls.gt = os.path.join(cls.out, "gt.jsonl")
        process = run_mmdm("bake", "--model", MODEL, "--motion", MOTION, "--output-dir", cls.out,
                           "--start", "0", "--end", str(LAST_FRAME), "--ground-truth", cls.gt)
        cls.process = process
        if process.returncode != 0:
            raise AssertionError("bake failed (rc=%d):\n%s" % (process.returncode, combined(process)))
        cls.tracks = track(read_vmd_bone_keys(os.path.join(cls.out, "append-translate_baked.vmd")))
        cls.ground_truth = load_world_positions(cls.gt)

    def test_append_children_are_dense_and_written_as_the_inverse_transformed_value(self):
        for name, ratio in RATE.items():
            self.assertIn(name, self.tracks, "%s 必须被写（付与没有开关）" % name)
            keys = self.tracks[name]
            self.assertEqual([key["frame"] for key in keys], list(range(LAST_FRAME + 1)),
                             "%s 必须逐帧稠密（付与量逐帧由付与親的动画决定）" % name)
            for key in keys:
                # 解析解：子骨自己的动画平移是 0（源动作里 0 键），付与由消费者按率重新施加，
                # 所以写进去的局部平移必须是 0。若写终值（1.0 + 0.3·f），MMD 里会被再加一次。
                self.assertLess(max(abs(value) for value in key["position"]), 1e-6,
                                "%s 帧 %d 的局部平移必须是逆变换后的值（0），实测 %r —— 写终值就会在 MMD 里"
                                "被再加一次（位移翻倍）" % (name, key["frame"], key["position"]))
                self.assertLess(max(abs(key["rotation"][0]), abs(key["rotation"][1]),
                                    abs(key["rotation"][2]), abs(key["rotation"][3] - 1.0)), 1e-6,
                                "%s 帧 %d 的旋转必须是单位四元数（没开回転付与、自己也没键）"
                                % (name, key["frame"]))
            # 反证：终值**确实不是** 0（否则上面的断言没有分辨力）
            final_x = self.ground_truth[(LAST_FRAME, name)][0]
            self.assertAlmostEqual(final_x, REST_X[name] + ratio * PER_FRAME_X * LAST_FRAME, delta=POS_TOL,
                                   msg="%s 帧 %d 的终值世界 x（= 终值局部 x）" % (name, LAST_FRAME))

    def test_the_parent_keeps_its_own_animation_keys(self):
        self.assertIn(PARENT, self.tracks)
        keys = sorted(self.tracks[PARENT], key=lambda key: key["frame"])
        self.assertEqual([key["frame"] for key in keys], list(range(LAST_FRAME + 1)),
                         "付与親 是纯 FK 骨：沿用源动作自己的键（31 个稠密键）")
        for key in keys:
            self.assertAlmostEqual(key["position"][0], PER_FRAME_X * key["frame"], places=5,
                                   msg="付与親 帧 %d 的动画平移必须原样保留（消费者要用它算付与）" % key["frame"])

    def test_control_and_root_are_not_written_at_all(self):
        for name in (CONTROL, ROOT_BONE):
            self.assertNotIn(name, self.tracks,
                             "%s 没有键、也不需要逆变换：一个键都不该写" % name)

    def test_baked_vmd_replays_into_the_mmd_truth_world_positions(self):
        """纯 FK 回放（我们自己的 reader + 求值器，IK 关掉）：世界位置必须等于真值的解析解。"""
        replay_path = os.path.join(self.out, "replay.jsonl")
        process = run_mmdm("dump_bones", "--model", MODEL,
                           "--motion", os.path.join(self.out, "append-translate_baked.vmd"),
                           "--start", "0", "--end", str(LAST_FRAME), "--output", replay_path,
                           "--format", "json")
        self.assertEqual(process.returncode, 0, "dump_bones failed:\n%s" % combined(process))
        replay = load_world_positions(replay_path)
        for name, ratio in RATE.items():
            for frame in range(LAST_FRAME + 1):
                want = REST_X[name] + ratio * PER_FRAME_X * frame
                self.assertAlmostEqual(replay[(frame, name)][0], want, delta=POS_TOL,
                                       msg="回放 %s 帧 %d 的世界 x" % (name, frame))
        for frame in range(LAST_FRAME + 1):
            self.assertAlmostEqual(replay[(frame, PARENT)][0], PER_FRAME_X * frame, delta=POS_TOL)
            self.assertAlmostEqual(replay[(frame, CONTROL)][0], REST_X[CONTROL], delta=POS_TOL)


if __name__ == "__main__":
    unittest.main()
