#!/usr/bin/env python3
"""票 07 第二段（t07b）的 CLI 缝测试：export_abc（逐帧蒙皮顶点 -> ABC + manifest.json）。

只经 subprocess 跑 mmdm（plan §7）；Blender 往返在 tests/blender/abc_check.py（离线人工跑，
由 tools/blender_abc_check.bat 驱动）。覆盖：

  * 产物形状：Ogawa ABC（无相机、无 Xform）+ plan §6.1 的 manifest.json（含 timeline.fps == 30）；
  * 锚点（本票最有价值的一条）：静置姿态导出的顶点必须等于资产（PMX）的原始静置顶点 ——
    这条不经过我们自己的任何一环。它就是 t07b2 查出「蒙皮少了 bind 逆」的探测器：
    修之前：**每一个**顶点都被自己的骨骼静置原点挪走（顶点总数、平均/最大位移与落在容差内的比例按政策移除）；
    修之后：绝大多数顶点落在 1e-5 内（比例与最大残差按政策移除）—— 残差全部来自 t04 的 IK 求解器在静置姿态下
    对左腿 IK 链那几根骨头的偏离（链长按政策移除），见 Comments；不是蒙皮）。
  * 面索引原样透传（PMX 原生顺序，不再逐面反转）；
  * 物理确实进了产物：给/不给 --profile 的逐帧逐顶点差异（量化出来的数字打印在断言里）；
  * 确定性：tools/check_determinism.py 在两个独立目录里逐位比较（--no-ignore-json-fields）。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(MMDM)))
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（tests/ground_truth.py）
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp", "export-abc")
PYTHON = sys.executable

# Ogawa 流头（与 tests/test_07_abc.py 同一份事实来源）。
OGAWA_MAGIC = b"Ogawa"
OGAWA_VERSION = bytes([0xff, 0x00, 0x01])

# 真资产 = **完整人物模型**（.dsh/tda/miku.pmx，走唯一实现 require_miku()：缺 ⇒ **红**）
# + 库内那份**能驱动它**的动作（assets/fixtures/miku-leg-ik-near-reach.vmd，帧 0..120 逐帧稠密，
# 一轨 左足ＩＫ）。★ 票 51：原来要的是第三方模型 + 第三方烘焙动作（.dsh/ground/**，ADR-0005
# 不进仓库）⇒ 依赖整条清掉。
MOTION = os.path.join(ROOT, "assets", "fixtures", "miku-leg-ik-near-reach.vmd")


def require_real_model():
    """要那份完整人物模型：**缺 ⇒ RequiredAssetMissing（红）**。"""
    return gt.require_miku()


def require_real_motion():
    """要库内那份驱动它的动作：**缺了就是红**（仓库不完整）。"""
    if not os.path.isfile(MOTION):
        raise AssertionError("库内动作缺失（仓库不完整）：%s" % MOTION)
    return MOTION


def run_mmdm(*argv, timeout=600, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or TMP)


sha256_of = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def max_abs_diff(frames_a, frames_b):
    """两份期望 JSON 的逐帧逐顶点最大绝对差 + 取得它的帧号。"""
    worst, worst_frame = 0.0, None
    for a, b in zip(frames_a, frames_b):
        for pa, pb in zip(a["blender_vertices"], b["blender_vertices"]):
            d = max(abs(x - y) for x, y in zip(pa, pb))
            if d > worst:
                worst, worst_frame = d, a["frame"]
    return worst, worst_frame


class ExportAbcFixtureTest(unittest.TestCase):
    """样机上的 export_abc（不依赖真资产样本、不依赖 Blender）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.fixtures = os.path.join(TMP, "fixtures")
        process = run_mmdm("generate_fixtures", "--output-dir", cls.fixtures, timeout=600)
        if process.returncode != 0:
            raise AssertionError("generate_fixtures failed: %s%s" % (process.stdout, process.stderr))
        cls.drop_pmx = os.path.join(cls.fixtures, "single-body-drop.pmx")
        cls.drop_vmd = os.path.join(cls.fixtures, "single-body-drop.vmd")
        cls.chain_pmx = os.path.join(cls.fixtures, "chain-hang.pmx")
        cls.chain_vmd = os.path.join(cls.fixtures, "chain-hang.vmd")

    def export(self, pmx, abc_name, extra=(), motion=None, expected=None, manifest=None):
        abc = os.path.join(TMP, abc_name)
        argv = ["export_abc", "--model", pmx, "--output", abc]
        if motion:
            argv += ["--motion", motion]
        if expected:
            argv += ["--expected-file", os.path.join(TMP, expected)]
        if manifest:
            argv += ["--manifest", os.path.join(TMP, manifest)]
        argv += list(extra)
        return run_mmdm(*argv), abc, expected

    # ---------------------------------------------------------------- 产物形状

    def test_abc_and_manifest_are_written(self):
        process, abc, _ = self.export(self.drop_pmx, "drop.abc", motion=self.drop_vmd,
                                      expected="drop.json", manifest="drop.manifest.json",
                                      extra=["--start", "0", "--end", "5"])
        out = process.stdout + process.stderr
        self.assertEqual(process.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)
        self.assertTrue(os.path.isfile(abc))
        with open(abc, "rb") as handle:
            head = handle.read(8)
        self.assertEqual(head[:5], OGAWA_MAGIC, "Ogawa 魔数不对: %r" % head)
        self.assertEqual(head[5:8], OGAWA_VERSION, "Ogawa 版本头不对: %r" % head)

        manifest = load_json(os.path.join(TMP, "drop.manifest.json"))
        self.assertEqual(manifest["schema"], "mmdm.manifest/1")
        self.assertEqual(manifest["tool"]["name"], "MikuMikuDream")
        self.assertEqual(manifest["bullet"]["version"], "2.76")
        self.assertEqual(manifest["bullet"]["bt_bullet_version"], 276)
        self.assertEqual(manifest["conventions"]["fps"], 30)
        # plan 6.1 硬要求 4：ABC 里没有 fps 字段，外部消费方唯一的 fps 来源就是这里。
        self.assertEqual(manifest["timeline"]["fps"], 30)
        self.assertEqual((manifest["timeline"]["start"], manifest["timeline"]["end"]), (0, 5))
        self.assertEqual(manifest["timeline"]["frames"], 6)

        roles = [entry["role"] for entry in manifest["inputs"]]
        self.assertEqual(roles, ["model", "motion"])
        for entry in manifest["inputs"] + manifest["outputs"]:
            path = entry["path"]
            self.assertTrue(os.path.isfile(path), "manifest 记的路径不存在: %s" % path)
            self.assertEqual(entry["sha256"], sha256_of(path), "sha256 对不上: %s" % path)
            self.assertEqual(entry["bytes"], os.path.getsize(path), "字节数对不上: %s" % path)
        self.assertEqual([entry["role"] for entry in manifest["outputs"]], ["mesh_abc", "expected_vertices"])
        self.assertEqual(manifest["operators"][0]["name"], "export_abc")
        self.assertEqual(manifest["operators"][0]["params"]["end"], "5")

        # 没有 --profile 时物理没被推进，manifest 里必须是明确的「没有物理」标记（不是某份 profile 的摘要）。
        self.assertEqual(manifest["physics"]["profile_name"], "none")
        self.assertEqual(manifest["physics"]["profile_sha256"], hashing.sha256_bytes(b"none"))
        self.assertEqual(manifest["physics"]["gravity"], [0, 0, 0])
        self.assertIn("physics is NOT advanced", out)

    def test_face_indices_are_passed_through_unchanged(self):
        """面索引是 PMX 原生顺序的原样透传（票 07 11 节的正解；镜像已由 abc = (x,y,-z) 完成）。"""
        _, _, expected = self.export(self.drop_pmx, "faces.abc", motion=self.drop_vmd,
                                     expected="faces.json", extra=["--start", "0", "--end", "0"])
        exp = load_json(os.path.join(TMP, expected))
        self.assertEqual(exp["schema"], "mmdm-abc-export-expected/1")
        counts = exp["face_vertex_counts"]
        self.assertEqual(set(counts), {3}, "PMX 的面都是三角形")
        self.assertEqual(len(exp["face_indices"]), sum(counts))
        self.assertEqual(exp["abc_face_indices"], exp["face_indices"],
                         "abc_face_indices 不再等于内部面顺序：绕向规则被改动过？")
        self.assertTrue(all(0 <= i < exp["vertex_count"] for i in exp["face_indices"]))
        self.assertEqual([f["frame"] for f in exp["frames"]], [0])
        for frame in exp["frames"]:
            self.assertEqual(len(frame["blender_vertices"]), exp["vertex_count"])

    # ---------------------------------------------------------------- 物理

    def test_physics_changes_the_exported_vertices(self):
        """给 --profile 与不给时，逐帧顶点必须真的不同（物理接线的硬证据）。

        两个已量化的性质（都在断言里，数字打印出来）：
          * **起始帧（帧 0）逐位相同**：ADR-0009 说起始帧内不推进物理，它的输出就是作者写下的姿态
            （票 03 之前这里的性质是"第 0 帧也相同"，但**理由**完全不同 —— 那时是票 05 把物理写回
            Bone::origin、而本帧的求值运行时早于那次写回造成的偏离；票 11 之后帧 0 有差异，
            票 03 之后又变成"必须逐位相同"，这次是**语义**，不是实现副作用）；
          * **帧 1 起**差异随帧数增长（重力/关节把刚体拉开），最大超过 0.05。
        实测（票 03 的构建）：帧 0 = 0、帧 1 = 0.074764639、worst = 0.28389448 @ 帧 5。
        """
        _, _, plain = self.export(self.chain_pmx, "chain-plain.abc", motion=self.chain_vmd,
                                  expected="chain-plain.json", extra=["--start", "0", "--end", "10"])
        process, _, phys = self.export(self.chain_pmx, "chain-phys.abc", motion=self.chain_vmd,
                                       expected="chain-phys.json",
                                       extra=["--start", "0", "--end", "10", "--profile", "stable",
                                              "--substeps", "2"])
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        a = load_json(os.path.join(TMP, plain))["frames"]
        b = load_json(os.path.join(TMP, phys))["frames"]
        per_frame = []
        for fa, fb in zip(a, b):
            d = max(max(abs(x - y) for x, y in zip(pa, pb))
                    for pa, pb in zip(fa["blender_vertices"], fb["blender_vertices"]))
            per_frame.append((fa["frame"], d))
        # 注意解包顺序：max() 返回的是 (frame, 距离) 这个元组，别把帧号当成距离
        #（第一版就是这么写的：worst 拿到帧号 3，assertGreater(worst, 0.05) 永远成立 —— 一个不会失败的断言）。
        worst_frame, worst = max(per_frame, key=lambda item: item[1])
        print("[INFO] chain-hang physics vs none: frame0=%g worst frame %d = %g (per frame %s)"
              % (per_frame[0][1], worst_frame, worst, ["%.4g" % d for _, d in per_frame]))
        # 票 11 收紧（原断言：per_frame[0][1] == 0.0，理由写的是「物理在下一帧才可见」）。
        # 那条「下一帧才可见」是票 05 把物理结果写回 Bone::origin、而本帧的求值运行时在那之前建好造成的
        # —— 是上一版集成的**偏离**，不是语义。票 11 把物理结果接进姿态通道之后，帧 k 的产物包含**它自己
        # 那一帧**的子步：帧 0 因此有差异，且只该有一帧的量级，不许「一上来就跳到稳定态」。
        # 数字因票 02 的样机返工而移动（其第 ③/④ 项：chain-hang 的铰链类型字节 6 -> 5、刚度从 X 轴挪到
        # 受载的 Y 轴 20000，下垂从「粘滑极限环」变成收敛的下垂）：帧 0 = 0.0815737、全程 worst = 0.28705
        # （票 11 那时记的是 0.089731 / 0.383692）。
        # ★ 重锚（票 18，2026-09-28）★ worst 0.293744 -> 0.28705。
        # ★ 再重锚（票 03，2026-09-28 + ADR-0009）★ 起始帧内不推进物理 ⇒ **帧 0 的差异必须是 0**，
        #   最早分歧帧是帧 1；worst 0.28705 -> 0.28389448（@ 帧 5，不再是帧 3），帧 1 = 0.074764639。
        #   量级不变式的形状一条没放宽：帧 0 恰好为 0、（删掉的）"帧 0 < 0.2"换成"帧 0 == 0"、
        #   worst > 0.05、worst 出现在起始帧**之后**（帧 0 不再是最大，因为它是 0）。
        #   复现：本用例会打印 `[INFO] chain-hang physics vs none: frame0=… worst frame …`。
        self.assertEqual(per_frame[0][1], 0.0,
                         "起始帧（帧 0）的导出顶点必须与 --physics off 逐位相同：实测差异 %g" % per_frame[0][1])
        self.assertGreater(per_frame[1][1], 0.0, "起始帧之后必须真的动了：实测 %g" % per_frame[1][1])
        self.assertLess(per_frame[1][1], 0.2, "帧 1 只该积累一帧的物理：实测 %g" % per_frame[1][1])
        self.assertLess(per_frame[0][1], worst, "帧 0 不该是全程最大（worst=%g 在第 %d 帧）" % (worst, worst_frame))
        self.assertGreater(worst_frame, 0, "worst 必须在起始帧之后（帧 0 是 0）：实测在第 %d 帧" % worst_frame)
        self.assertGreater(worst, 0.05, "物理没有进产物：逐帧最大差异只有 %g" % worst)
        self.assertNotEqual(sha256_of(os.path.join(TMP, "chain-plain.abc")),
                            sha256_of(os.path.join(TMP, "chain-phys.abc")),
                            "两次导出的 ABC 逐位相同 —— 物理没进产物")

        # profile 三元组：只有名字不够（plan 6.1 硬要求 3）。
        manifest = load_json(os.path.join(TMP, "chain-phys.manifest.json"))
        profile_path = os.path.join(ROOT, "profiles", "stable.json")
        self.assertTrue(os.path.isfile(profile_path), profile_path)
        self.assertEqual(manifest["physics"]["profile_name"], "stable")
        self.assertGreaterEqual(manifest["physics"]["profile_version"], 1)
        self.assertEqual(manifest["physics"]["profile_sha256"], sha256_of(profile_path),
                         "profile_sha256 不是那份 profile 文件的摘要")
        self.assertEqual(manifest["physics"]["substeps"], 2)
        self.assertEqual(manifest["physics"]["gravity"], [0, -98, 0])

    def test_dump_bones_vertices_agree_with_the_export(self):
        """与 dump_bones --vertices（另一个算子）逐帧逐顶点对齐：两条 CLI 通路给同一份顶点。"""
        _, _, expected = self.export(self.drop_pmx, "xcheck.abc", motion=self.drop_vmd,
                                     expected="xcheck.json", extra=["--start", "0", "--end", "5"])
        exp = load_json(os.path.join(TMP, expected))
        path = os.path.join(TMP, "xcheck-bones.jsonl")
        vertices_path = os.path.join(TMP, "xcheck-vertices.jsonl")
        process = run_mmdm("dump_bones", "--model", self.drop_pmx, "--motion", self.drop_vmd,
                           "--start", "0", "--end", "5", "--output", path, "--format", "json",
                           "--vertices", vertices_path)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        with open(vertices_path, "r", encoding="utf-8") as handle:
            dumped = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(dumped), len(exp["frames"]))
        worst = 0.0
        for record, frame in zip(dumped, exp["frames"]):
            self.assertEqual(record["frame"], frame["frame"])
            self.assertEqual(record["count"], exp["vertex_count"])
            for internal, blender in zip(record["v"], frame["blender_vertices"]):
                # dump_bones 给的是内部 MMD 坐标 (x, y, z)；期望 JSON 给的是 Blender 侧 (x, z, y)。
                want = (blender[0], blender[2], blender[1])
                worst = max(worst, max(abs(p - q) for p, q in zip(internal, want)))
        print("[INFO] dump_bones --vertices vs export_abc expected JSON: max |d| = %.3e" % worst)
        self.assertLessEqual(worst, 1e-6)

    def test_rest_pose_vertices_are_exact_on_the_fixture(self):
        """锚点（样机版，最严）：没有动画、没有物理时，导出顶点必须等于资产（PMX）的原始顶点。

        与 那份第三方模型见证 那条同源（同一条锚点，样机是可控的最小资产），两组**分别**钉住、都断言**正确行为**：
        BDEF1/BDEF2 顶点逐位相同（实测 0.000e+00），BDEF4 顶点也等于原始顶点（实测 max 2e-08，
        只要 ≤1e-5）—— 样机上因此不再有「哪一组对不上」的豁免。

        **因为票 02 的样机返工（提交 16d8e12，其第 ② 项「BDEF4 权重和改回 1」）**，这条用例从
        「BDEF1/2 逐位相同 + BDEF4 **恰好 1.1 倍**」升级成上面的真断言：那半条 1.1 倍断言的是
        **样机缺陷留下的观测**（src/fixtures/fixture_specs.cpp:185-187 的 comment 写「权重和为 1」，
        实际 0.4/0.3/0.2/0.2 = 1.1），是「绿灯站在缺陷上」的样本，缺陷修掉后它必然红 —— 现在换成
        「产量 == 资产」，并保留 BDEF4 这一组单独判，这样将来权重和或 BDEF4 蒙皮任一处回归都会立刻现形。
        """
        for name in ("single-body-drop", "chain-hang"):
            pmx = os.path.join(self.fixtures, name + ".pmx")
            _, _, expected = self.export(pmx, "rest-anchor-%s.abc" % name,
                                         expected="rest-anchor-%s.json" % name)
            raw_path = os.path.join(TMP, "rest-anchor-%s-raw.json" % name)
            process = run_mmdm("abc_selftest", "--model", pmx,
                               "--output", os.path.join(TMP, "rest-anchor-%s-raw.abc" % name),
                               "--expected-file", raw_path)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            ours = load_json(os.path.join(TMP, expected))["frames"][0]["blender_vertices"]
            raw = load_json(raw_path)["frames"][0]["blender_vertices"]
            self.assertEqual(len(ours), len(raw))
            single, bdef4, ratios = [], [], []
            for index, (pa, pb) in enumerate(zip(ours, raw)):
                d = max(abs(x - y) for x, y in zip(pa, pb))
                if index % 3 == 2:
                    bdef4.append(d)
                    ratios.append(max(abs(pa[k] / pb[k] - 1.0) for k in range(3) if abs(pb[k]) > 1e-3))
                else:
                    single.append(d)
            print("[INFO] fixture rest anchor (%s): BDEF1/2 max |d| = %.3g (%d verts), BDEF4 max |d| = %.3g, max |ratio-1| = %.3g (%d verts)"
                  % (name, max(single), len(single), max(bdef4), max(ratios), len(bdef4)))
            self.assertEqual(max(single), 0.0,
                             "%s: BDEF1/BDEF2 顶点必须逐位等于资产原始顶点" % name)
            self.assertLessEqual(max(bdef4), 1e-5,
                                 "%s: BDEF4 顶点也必须等于资产原始顶点（票 02 之后权重和为 1）" % name)
            self.assertLessEqual(max(ratios), 1e-5,
                                 "%s: BDEF4 顶点的缩放不再是 1（样机的权重和又不是 1 了？）" % name)

    # ---------------------------------------------------------------- 参数与失败面

    def test_frame_range_flags_drive_the_timeline(self):
        _, _, expected = self.export(self.drop_pmx, "range.abc", motion=self.drop_vmd,
                                     expected="range.json", manifest="range.manifest.json",
                                     extra=["--start", "3", "--end", "7"])
        exp = load_json(os.path.join(TMP, expected))
        self.assertEqual(exp["frame_count"], 5)
        self.assertEqual(exp["start_frame"], 3)
        self.assertEqual([f["frame"] for f in exp["frames"]], [3, 4, 5, 6, 7])
        manifest = load_json(os.path.join(TMP, "range.manifest.json"))
        self.assertEqual((manifest["timeline"]["start"], manifest["timeline"]["end"],
                          manifest["timeline"]["frames"]), (3, 7, 5))

    def test_end_before_start_fails(self):
        process, abc, _ = self.export(self.drop_pmx, "bad-range.abc", extra=["--start", "5", "--end", "2"])
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stdout + process.stderr)
        self.assertFalse(os.path.exists(abc))

    def test_missing_required_parameters(self):
        process = run_mmdm("export_abc", "--output", os.path.join(TMP, "x.abc"))
        self.assertEqual(process.returncode, 2)
        self.assertIn("--model", process.stdout + process.stderr)
        process = run_mmdm("export_abc", "--model", self.drop_pmx)
        self.assertEqual(process.returncode, 2)
        self.assertIn("--output", process.stdout + process.stderr)

    def test_unknown_profile_path_fails_instead_of_silently_using_the_builtin(self):
        process, _, _ = self.export(self.drop_pmx, "noprofile.abc", extra=["--profile", "no/such.json"])
        self.assertNotEqual(process.returncode, 0)
        out = process.stdout + process.stderr
        self.assertIn("[FAIL]", out)
        self.assertIn("does not exist", out)

    # ---------------------------------------------------------------- 确定性

    def test_two_runs_are_bit_identical(self):
        """tools/check_determinism.py（票 08）在两个独立目录里跑同一命令，逐文件比 sha256。

        --no-ignore-json-fields：连 manifest 的 JSON 字段豁免都不要（我们的 manifest 里本来就没有时间戳）。
        输出路径用相对的（cwd 就是各自的 run 目录），这样 manifest 里记的 output 路径两次一样。
        """
        workdir = os.path.join(TMP, "determinism")
        shutil.rmtree(workdir, ignore_errors=True)
        os.makedirs(workdir)
        command = [PYTHON, os.path.join(ROOT, "tools", "check_determinism.py"),
                   "--workdir", workdir, "--no-ignore-json-fields", "--",
                   MMDM, "export_abc", "--model", self.chain_pmx, "--motion", self.chain_vmd,
                   "--start", "0", "--end", "5", "--profile", "stable", "--substeps", "2",
                   "--output", "x.abc", "--manifest", "x.manifest.json", "--expected-file", "x.json"]
        process = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=600)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertIn("[OK] deterministic", process.stdout)


class RealModelExportAbcTest(unittest.TestCase):
    """完整人物模型（+ 库内那份驱动它的动作）上的 export_abc：资产锚点 + 多帧逐帧导出。

    ★ 票 51：类名与资产都换了（原来是第三方模型 + 第三方烘焙动作）。判据的形状没改，
    数字按新资产**实测**重标定（见下面每条用例的注释）。
    """

    def setUp(self):
        self.pmx = require_real_model()

    def test_rest_pose_export_matches_the_raw_asset_vertices(self):
        """钩子：静置姿态导出的顶点 == PMX 文件里的原始静置顶点（不经过我们自己的任何一环）。

        探测器：t07b2 修蒙皮之前，这条比较是 100% 顶点被挪动（平均 12.76、最大 17.51、0% 在 1e-5 内）；
        残差来自 t04 的 IK 求解器在静置姿态下对**模型自带 IK 链**的偏离，不是蒙皮。
        ★ 票 51：资产换成完整人物模型（10 根 IK 骨 / 47 个链节，比原来那份多）⇒ 三个门限按新资产的
        实测重标定：exact 80.33% / <=1e-5 85.72% / max 0.00294（原来是 91.5% / 17.51 那一套）。
        注意 max 那条**收紧了**（0.05 -> 0.01）：新资产的残差比原来小一个数量级。"""
        tmp = tempfile.mkdtemp(prefix="mmdm-abc-anchor-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        ours = os.path.join(tmp, "rest.json")
        raw = os.path.join(tmp, "raw.json")
        process = run_mmdm("export_abc", "--model", self.pmx, "--output", os.path.join(tmp, "rest.abc"),
                           "--expected-file", ours, "--manifest", os.path.join(tmp, "rest.manifest.json"))
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        process = run_mmdm("abc_selftest", "--model", self.pmx, "--output", os.path.join(tmp, "raw.abc"),
                           "--expected-file", raw)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)

        a = load_json(ours)["frames"][0]["blender_vertices"]
        b = load_json(raw)["frames"][0]["blender_vertices"]
        self.assertEqual(len(a), len(b))
        diffs = [max(abs(x - y) for x, y in zip(pa, pb)) for pa, pb in zip(a, b)]
        near = sum(1 for d in diffs if d <= 1e-7)
        within = sum(1 for d in diffs if d <= 1e-5)
        print("[INFO] anchor model rest: exact %d/%d (%.2f%%), <=1e-5 %d/%d (%.2f%%), max %.6g"
              % (near, len(diffs), 100.0 * near / len(diffs), within, len(diffs),
                 100.0 * within / len(diffs), max(diffs)))
        self.assertGreaterEqual(near, int(0.80 * len(diffs)),
                                "只有 %d/%d 个顶点精确等于资产原始顶点" % (near, len(diffs)))
        self.assertGreaterEqual(within, int(0.85 * len(diffs)),
                                "只有 %d/%d 个顶点在 1e-5 内（修蒙皮之前是 0%%）" % (within, len(diffs)))
        self.assertLessEqual(max(diffs), 0.01,
                             "最大偏差 %g：蒙皮/求值出问题了（修蒙皮之前这里是 17.51）" % max(diffs))

    def test_animated_multi_frame_export(self):
        """真动作 + 物理的多帧导出：帧数/顶点数/面数、逐帧确实在动、绕向判据被明确跳过。"""
        motion = require_real_motion()
        tmp = tempfile.mkdtemp(prefix="mmdm-abc-anim-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        abc = os.path.join(tmp, "anim.abc")
        expected = os.path.join(tmp, "anim.json")
        manifest_path = os.path.join(tmp, "anim.manifest.json")
        process = run_mmdm("export_abc", "--model", self.pmx, "--motion", motion, "--start", "0",
                           "--end", "9", "--profile", "stable", "--substeps", "2", "--output", abc,
                           "--expected-file", expected, "--manifest", manifest_path)
        out = process.stdout + process.stderr
        self.assertEqual(process.returncode, 0, out)
        exp = load_json(expected)
        self.assertEqual(exp["frame_count"], 10)
        self.assertEqual(len(exp["frames"]), 10)
        self.assertEqual([f["frame"] for f in exp["frames"]], list(range(10)))
        counts = exp["face_vertex_counts"]
        self.assertEqual(set(counts), {3})
        self.assertGreater(exp["vertex_count"], 1000)
        self.assertGreater(len(counts), 1000)
        # 动画帧只比位置：资产法线是静置姿态的事实，绕向判据在这里必须被明确标注为跳过。
        self.assertEqual(exp["winding_check"], "none")
        self.assertNotIn("blender_normals", exp)
        self.assertIn("REST pose", exp["winding_check_note"])
        # 动画确实进了逐帧数据（不是 10 份相同的采样）。
        worst = max(max(abs(x - y) for x, y in zip(pa, pb))
                    for pa, pb in zip(exp["frames"][0]["blender_vertices"],
                                      exp["frames"][5]["blender_vertices"]))
        print("[INFO] model frames 0 vs 5: max |d| = %.6g (motion really moved the mesh)" % worst)
        self.assertGreater(worst, 1e-3)
        self.assertGreater(os.path.getsize(abc), 100000)
        manifest = load_json(manifest_path)
        self.assertEqual(manifest["timeline"]["fps"], 30)
        self.assertEqual((manifest["timeline"]["start"], manifest["timeline"]["end"],
                          manifest["timeline"]["frames"]), (0, 9, 10))
        self.assertEqual(manifest["physics"]["profile_name"], "stable")
        self.assertEqual(manifest["physics"]["substeps"], 2)
        self.assertEqual([entry["role"] for entry in manifest["outputs"]],
                         ["mesh_abc", "expected_vertices"])


if __name__ == "__main__":
    unittest.main(verbosity=2)




