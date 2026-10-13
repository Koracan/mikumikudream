#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预滚：世界种子、起始帧契约、完整有效输入集与两个快照（真资产 + 长动作 + 显式覆写）。

这一票的机制判据都挂在这里（角限位盒那支按成因拆开的起始暂态半边在
tests/test_73_mode2_angular_guard.py，关节限位那族在 tests/test_72_joint_limit_guard.py）：

  1. **控制骨逐位不变**：从可见起始帧起，物理开与物理关（纯 FK）跑出来的**控制骨**世界矩阵逐字节
     相同。控制骨 = 既不是模式 1/2 刚体的宿主、也不在它们的子树里、也不是 deform_after_physics 的骨
     —— 集合由资产的 PMX 字节算出来（不是从产物反推），并且要点名「物理确实碰不到的骨」与
     「物理碰得到的骨」两批都不为空，否则这条相等是空转的。
  2. **完整有效输入集**：manifest 记 profile 的来源摘要与来源、子步、重力、起始帧、预滚两段长度，
     以及每一项是从 profile 来还是被命令行覆写过；覆写不改变 profile 名。
  3. **收敛诊断**：预滚结束时动态刚体的最大线/角速度与预滚期间逐帧最大位移出现在 manifest 里；
     它只报不判（这一条只断言它被记下来、并且换输入时它的数会动）。
  4. **两个单帧快照**：起始姿态可行性的两个口径分开记（平移盒判跟随骨的关节、角盒判含 mode 2 的
     关节），零容差、只报不判；判到的关节数由资产算出来对账。
  5. **一致性比较逐项比较**：只在预滚长度上不同的两份产物必须被判为不一致。
  6. **关闭值只有一条世界**：0 + 0 的两条入口（一份写着 0 + 0 的 profile、与 --preroll 0,0）给出
     同一批产物字节与同一行自检摘要；确实动起来的只有记账里的「这一次的预滚是从哪来的」。
  7. **确定性**：同一起始帧 + 同一帧号逐位相同；回溯重建（同一条 stepper 重跑同一段帧）与连续跑
     逐位相同 —— 预滚是世界种子的一部分，所以它必须被一起重放。
  8. **覆写开关**：--preroll 只收 <blend_steps>,<hold_steps> 两个非负十进制整数，写错就点名拒绝；
     而且覆写真的进到世界里（换值换产物）。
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
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402
import hashing  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

PROFILE = os.path.join(ROOT, "profiles", "stable.json")
SUBSTEPS = 2
END = 120
FIXTURE = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum")
FIXTURE_END = 12

#: 预滚长度（物理步）：混合 20 + 保持 200 —— 取值理由与实测表在 tests/test_73_mode2_angular_guard.py 的
#: 文件头（保持段必须长到让尾巴链真的停下来）。
#: 重锚（预滚默认落地）：这个数现在是 profile 的默认值，但本文件大多数用例**仍然显式给**它 —— 因为它们
#: 判的是「这一次的运行被命令行覆写过」这条记账（physics_inputs.preroll_source = override、覆写值原样
#: 进账、产物里看得出覆写发生过），而「不给覆写时来源是 profile」那一半由
#: tests/test_73_mode2_angular_guard.py 的主判据判。两半合起来才是完整的来源面。
PREROLL = "20,200"
PREROLL_STEPS = 220

#: 刚体模式字节：0 = follow-bone，1 = physics，2 = physics-and-bone。
PHYSICS_MODES = (1, 2)

TMP = tmp_root.tmp_dir("t75-preroll")


def run_mmdm(*argv, cwd=None, timeout=1800):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or ROOT, timeout=timeout)


def workdir(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        shutil.rmtree(path)
    os.makedirs(path)
    return path


def bake(tag, model, motion=None, physics=True, preroll=None, end=END, ground_truth=True, profile=None):
    """跑一次 bake，取回 (proc, manifest, ground-truth 行) —— 产物面就是判据面。

    profile=None 走仓库那份；给路径时走那一份（关闭预滚那条 profile 路线用它）。
    """
    directory = workdir(tag)
    truth = os.path.join(directory, "gt.jsonl")
    argv = ["bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(end),
            "--physics", "on" if physics else "off", "--profile", profile or PROFILE]
    if ground_truth:
        argv += ["--ground-truth", truth]
    if physics:
        argv += ["--substeps", str(SUBSTEPS)]
    if preroll is not None:
        argv += ["--preroll", preroll]
    if motion:
        argv += ["--motion", motion]
    proc = run_mmdm(*argv)
    if proc.returncode != 0:
        raise AssertionError("bake %s failed (rc=%d):\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    manifest_path = os.path.join(directory, "manifest.json")
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    rows = {}
    if ground_truth:
        with open(truth, encoding="utf-8") as handle:
            for line in handle:
                line = line.rstrip("\n")
                if not line:
                    continue
                record = json.loads(line)
                rows.setdefault(int(record["frame"]), {})[int(record["idx"])] = line
    vmd = os.path.join(directory, os.path.splitext(os.path.basename(model))[0] + "_baked.vmd")
    return {"tag": tag, "dir": directory, "proc": proc, "manifest": manifest, "rows": rows, "vmd": vmd,
            "stdout": proc.stdout}


def sha256_of(path):
    # 唯一一份实现是 tools/hashing.py（本仓只有那一份 sha256 实现，见它的守卫）；这里不再自带一份。
    return hashing.sha256_file(path)


def ok_line(stdout):
    for line in stdout.splitlines():
        if line.startswith("[OK] bake "):
            return line
    return None


def physics_touched_bones(model):
    """物理碰得到的骨：模式 1/2 刚体的宿主、它们的整棵子树、以及 deform_after_physics 的骨。

    期望值来自**资产字节**（pmx_limits 从 PMX 段读出来的骨层级与刚体段），不是从产物反推。
    """
    parent = [bone["parent"] for bone in model["bones"]]
    hosts = set()
    for body in model["rigid_bodies"]:
        if body["mode"] not in PHYSICS_MODES:
            continue
        if body["bone"] is not None and int(body["bone"]) >= 0:
            hosts.add(int(body["bone"]))
    touched = set(hosts)
    changed = True
    while changed:   # 子树：物理写回会沿层级传下去
        changed = False
        for index, ancestor in enumerate(parent):
            if index in touched or ancestor is None:
                continue
            if int(ancestor) in touched:
                touched.add(index)
                changed = True
    for index, bone in enumerate(model["bones"]):
        if bone.get("deform_after_physics"):
            touched.add(index)
    return touched


class ControlBonesAreUntouchedTest(unittest.TestCase):
    """① 控制骨在物理开与物理关两跑里逐位相同（ADR-0022 起始帧契约第 3 条）。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.on = bake("control-on", cls.model_path, cls.motion, preroll=PREROLL)
        cls.off = bake("control-fk", cls.model_path, cls.motion, physics=False)
        cls.touched = physics_touched_bones(cls.model)

    def test_the_two_sets_are_both_non_empty(self):
        """前置：控制骨那批与物理碰得到的那批都不许为空，否则下面的相等是空转的。"""
        total = len(self.model["bones"])
        self.assertGreater(len(self.touched), 0, "not one bone was touched by the physics: this one has no resolving power")
        self.assertLess(len(self.touched), total, "every bone is counted as reachable by the physics: the control-bone batch is empty")
        print("[T75] asset %s: %d of %d bones are reachable by the physics (mode 1/2 hosts + subtrees + deform_after_physics), "
              "%d control bones" % (os.path.basename(self.model_path), total, len(self.touched),
                              total - len(self.touched)))

    def test_the_control_bones_are_bit_identical_to_the_pure_fk_run(self):
        """判据本体 ：每一帧、每一根控制骨的 ground-truth 行逐字节相同。"""
        control = [index for index in range(len(self.model["bones"])) if index not in self.touched]
        frames = sorted(set(self.on["rows"]) & set(self.off["rows"]))
        self.assertEqual(frames, list(range(END + 1)), "the frame sets of the two runs are incomplete")
        compared = 0
        mismatched = []
        for frame in frames:
            for index in control:
                left = self.on["rows"][frame].get(index)
                right = self.off["rows"][frame].get(index)
                self.assertIsNotNone(left, "the physics-on run is missing frame %d bone #%d" % (frame, index))
                self.assertIsNotNone(right, "the pure-FK run is missing frame %d bone #%d" % (frame, index))
                compared += 1
                if left != right:
                    mismatched.append((frame, index))
        print("[T75] control bones bit-for-bit: %d frames x %d bones = %d samples, %d of them differ"
              % (len(frames), len(control), compared, len(mismatched)))
        if mismatched:
            frame, index = mismatched[0]
            self.fail("a control bone was touched by the physics (%d samples differ, the first one: frame %d bone %r):\n  physics on %s\n  pure FK %s"
                      % (len(mismatched), frame, self.model["bones"][index]["name"],
                         self.on["rows"][frame][index], self.off["rows"][frame][index]))

    def test_the_physics_bones_do_move_between_the_two_runs(self):
        """反证：物理碰得到的那批骨必须真的不同，否则上面那条相等只是因为物理没跑。"""
        moved = 0
        for frame in sorted(self.on["rows"]):
            for index in sorted(self.touched):
                left = self.on["rows"][frame].get(index)
                right = self.off["rows"][frame].get(index)
                if left is not None and right is not None and left != right:
                    moved += 1
        self.assertGreater(moved, 0, "physics on and off differ by not one byte across the two runs: the physics did not enter the product")


class ManifestAccountingTest(unittest.TestCase):
    """②③④ 完整有效输入集、收敛诊断、两个快照。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.on = bake("accounting-on", cls.model_path, cls.motion, preroll=PREROLL)
        cls.off = bake("accounting-off", cls.model_path, cls.motion, preroll="0,0")

    def test_the_effective_input_set_is_complete_and_itemised(self):
        """判据本体 ：manifest 里那一段就是这一次模拟的有效输入，逐项点名，含来源。"""
        physics = self.on["manifest"]["physics"]
        inputs = self.on["manifest"]["physics_inputs"]
        self.assertEqual(sorted(inputs.keys()),
                         sorted(["profile_name", "profile_version", "profile_sha256", "profile_origin",
                                 "profile_source", "substeps", "substeps_source", "gravity", "gravity_source",
                                 "start_frame", "start_frame_source", "preroll_blend_steps",
                                 "preroll_hold_steps", "preroll_source"]))
        self.assertEqual(inputs["profile_name"], physics["profile_name"])
        self.assertEqual(inputs["profile_version"], physics["profile_version"])
        self.assertEqual(inputs["profile_sha256"], physics["profile_sha256"])
        self.assertEqual(inputs["profile_sha256"], sha256_of(PROFILE),
                         "the source digest of the profile is not the sha256 of that file's bytes")
        self.assertEqual(inputs["profile_source"], "file")
        self.assertNotEqual(inputs["profile_origin"], "")
        self.assertEqual(inputs["substeps"], SUBSTEPS)
        self.assertEqual(inputs["substeps_source"], "override", "--substeps was given explicitly")
        self.assertEqual(inputs["gravity"], [0, -98, 0])
        self.assertEqual(inputs["gravity_source"], "profile")
        self.assertEqual(inputs["start_frame"], 0)
        self.assertEqual(inputs["start_frame_source"], "invocation")
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200])
        self.assertEqual(inputs["preroll_source"], "override")
        self.assertEqual(physics["profile_name"], "stable", "an override must not change the profile name")
        # 反证：换掉覆写值，这一段必须跟着动。
        other = self.off["manifest"]["physics_inputs"]
        self.assertNotEqual([other["preroll_blend_steps"], other["preroll_hold_steps"]], [20, 200])
        self.assertEqual(other["preroll_source"], "override")

    def test_the_settling_diagnostic_carries_velocity_and_displacement(self):
        """收敛诊断：两个速度 + 逐帧最大位移都记下来，且不自动延长预滚（长度就是给的那两段）。"""
        settling = self.on["manifest"]["settling"]
        self.assertEqual(sorted(settling.keys()),
                         sorted(["blend_steps", "hold_steps", "steps", "dynamic_bodies",
                                 "max_linear_velocity", "max_angular_velocity", "max_step_displacement"]))
        self.assertEqual(settling["blend_steps"], 20)
        self.assertEqual(settling["hold_steps"], 200)
        self.assertEqual(settling["steps"], PREROLL_STEPS,
                         "the steps the preroll records must be exactly the two segments given (never lengthened automatically)")
        self.assertGreater(settling["dynamic_bodies"], 0)
        self.assertGreater(settling["max_linear_velocity"], 0.0, "the velocity diagnostic was not measured")
        self.assertGreater(settling["max_angular_velocity"], 0.0, "the angular velocity diagnostic was not measured")
        self.assertGreater(settling["max_step_displacement"], 0.0, "the displacement diagnostic was not measured")
        print("[T75] convergence diagnostic (preroll 20 + 200 steps, %d dynamic bodies): max |v| = %.6g, max |w| = %.6g, "
              "max per-frame displacement = %.6g"
              % (settling["dynamic_bodies"], settling["max_linear_velocity"], settling["max_angular_velocity"],
                 settling["max_step_displacement"]))
        # 反证：预滚关闭时这些数必须是"没跑过"（步数 0、速度 0 —— 种子是零速度），而不是随手一个数。
        off = self.off["manifest"]["settling"]
        self.assertEqual(off["steps"], 0)
        self.assertEqual(off["blend_steps"], 0)
        self.assertEqual(off["hold_steps"], 0)
        self.assertEqual(off["max_linear_velocity"], 0.0)
        self.assertEqual(off["max_angular_velocity"], 0.0)
        self.assertEqual(off["max_step_displacement"], 0.0)
        self.assertGreater(off["dynamic_bodies"], 0, "under the off value the dynamic rigid body count must not be 0 (it simply did not run)")

    def test_the_two_feasibility_snapshots_are_itemised_and_scoped_by_the_asset(self):
        """两个单帧快照：口径分开、零容差、判到的关节数由资产算出来对账。"""
        feasibility = self.on["manifest"]["start_pose_feasibility"]
        self.assertEqual(sorted(feasibility.keys()), ["preroll_end", "start_frame", "tolerance"])
        self.assertEqual(feasibility["tolerance"], 0, "the zero tolerance has to be written out")
        for label, snapshot in (("preroll_end", feasibility["preroll_end"]),
                                ("start_frame", feasibility["start_frame"])):
            self.assertEqual(sorted(snapshot.keys()), ["angular", "frame", "translation"])
            self.assertEqual(snapshot["frame"], 0, "both snapshots are taken at the seed frame (not one visible frame number moves)")
            for family in ("translation", "angular"):
                self.assertEqual(sorted(snapshot[family].keys()),
                                 ["judged", "violating", "worst_axis", "worst_excess", "worst_joint"])
                self.assertGreater(snapshot[family]["judged"], 0, "%s.%s did not judge a single joint" % (label, family))
                self.assertLessEqual(snapshot[family]["violating"], snapshot[family]["judged"])
        # 判到的关节数来自资产：平移盒判「两体都跟随骨（模式 0/1）」的关节、角盒判「含 mode 2」的关节。
        bodies = self.model["rigid_bodies"]
        translation_expected = 0
        angular_expected = 0
        for joint in self.model["joints"]:
            index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
            if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
                continue
            modes = (bodies[index_a]["mode"], bodies[index_b]["mode"])
            if 2 in modes:
                angular_expected += 1
            elif all(mode in (0, 1) for mode in modes):
                translation_expected += 1
        for label, snapshot in (("preroll_end", feasibility["preroll_end"]),
                                ("start_frame", feasibility["start_frame"])):
            self.assertEqual(snapshot["translation"]["judged"], translation_expected,
                             "%s: the joint count judged by the translation box differs from what the assets give" % label)
            self.assertEqual(snapshot["angular"]["judged"], angular_expected,
                             "%s: the joint count judged by the angle box differs from what the assets give" % label)
        angular = feasibility["start_frame"]["angular"]
        print("[T75] snapshot (zero tolerance): angle box %d/%d out of bounds at the visible start frame, worst %.3f deg @ %s; the preroll-off run %d/%d, "
              "worst %.3f deg @ %s"
              % (angular["violating"], angular["judged"], angular["worst_excess"] * 180.0 / 3.141592653589793,
                 angular["worst_joint"],
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["violating"],
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["judged"],
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["worst_excess"]
                 * 180.0 / 3.141592653589793,
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["worst_joint"]))
        # 反证：预滚关闭时起始帧由作者写下的姿态起步，越界量必须更大（那正是预滚要消掉的东西）。
        self.assertGreater(
            self.off["manifest"]["start_pose_feasibility"]["preroll_end"]["angular"]["worst_excess"],
            angular["worst_excess"],
            "at the frame the author wrote down with the preroll off, the angular out-of-range is no bigger than after the preroll: the snapshot has no resolving power")

    def test_an_infeasible_start_pose_is_a_warning_never_a_failure(self):
        """不可行的起始姿态只发 [WARN]，进程仍然 rc=0，产物照写（动作不可行不是软件的责任）。"""
        text = self.off["stdout"]
        self.assertIn("[WARN] bake.start_pose_infeasible", text)
        self.assertNotIn("[FAIL]", text)
        self.assertTrue(os.path.isfile(self.off["vmd"]), "the warning swallowed the product anyway")


class ConsistencyTest(unittest.TestCase):
    """⑤ 一致性比较逐项比较：只在预滚长度上不同的两份产物必须被判为不一致。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.vmd")
        cls.a = bake("consistency-a", cls.model_path, cls.motion, preroll="0,0", end=30)
        cls.b = bake("consistency-b", cls.model_path, cls.motion, preroll="20,200", end=30)

    def compose(self, sources, name):
        target = os.path.join(TMP, name + ".json")
        if os.path.isfile(target):
            os.remove(target)
        proc = run_mmdm("report", "--compose", target, "--from", ",".join(sources))
        return proc, target

    def test_two_products_differing_only_in_the_preroll_length_are_inconsistent(self):
        """判据本体 ：同一份 profile、同一模型/动作/起始帧，只有 --preroll 不同 ⇒ 不一致。"""
        left = os.path.join(self.a["dir"], "manifest.json")
        right = os.path.join(self.b["dir"], "manifest.json")
        self.assertEqual(self.a["manifest"]["physics"], self.b["manifest"]["physics"],
                         "the two differ in inputs other than the preroll, so the counter-evidence is not 'different only in the preroll length'")
        proc, target = self.compose([left, right], "consistency-different-preroll")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 1, "two artifacts that differ only in the preroll length were accepted as identical:\n%s" % text)
        self.assertIn("physics_inputs.preroll_", text, text)
        self.assertFalse(os.path.isfile(target), "on failure it must not leave a half-written manifest behind")

    def test_the_same_manifest_composes_cleanly(self):
        """正向控制：把同一份 manifest 当两个来源合一次，必须成功（否则上面那条红是仪器自己的）。"""
        left = os.path.join(self.a["dir"], "manifest.json")
        # 副本必须留在**同一个目录**里：manifest 里的产物路径是相对它自己所在目录的。
        copy = os.path.join(self.a["dir"], "manifest-copy.json")
        shutil.copyfile(left, copy)
        proc, target = self.compose([left, copy], "consistency-same")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 0, text)
        self.assertTrue(os.path.isfile(target))

    def test_a_different_start_frame_is_compared_too(self):
        """补上比较里漏掉的那一项：起始帧。篡改 physics.start_frame 必须被点名拒绝。"""
        left = os.path.join(self.a["dir"], "manifest.json")
        with open(left, encoding="utf-8") as handle:
            document = json.load(handle)
        document["physics"]["start_frame"] = 3
        tampered = os.path.join(self.a["dir"], "manifest-start-frame.json")
        with open(tampered, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        proc, target = self.compose([left, tampered], "consistency-start-frame-out")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 1, "two artifacts with different start frames were accepted as identical:\n%s" % text)
        self.assertIn("physics.start_frame", text, text)
        self.assertFalse(os.path.isfile(target))


def zero_preroll_profile():
    """仓库那份 profile 的副本，只把预滚两段写成 0 + 0：关闭预滚的**文件路线**。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "zero-preroll-profile.json")
    with open(PROFILE, encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = {"blend_steps": 0, "hold_steps": 0}
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class ZeroZeroLeavesTheProductsAloneTest(unittest.TestCase):
    """⑥ 关闭值（0 + 0）：两条**到达关闭**的路给出同一个世界 —— 产物字节与自检摘要行逐字节相同，
    记账里唯一不同的一项是「这一次的预滚是从 profile 来的，还是从命令行覆写来的」。

    重锚（预滚默认落地）：这一条原来判的是"不覆写"与"显式 --preroll 0,0"给出同一批字节，前提是仓库
    那份 profile 带的就是 0 + 0 —— 那时"不覆写"就等于关闭。现在仓库那份带的是交付默认值（混合 20 +
    保持 200），"不覆写"跑的是 220 步预滚，那条等式随之作废（这也正是这一票要说的话：默认不再是关闭）。
    关闭值仍然可达，而且一直有两条路：一份**写着 0 + 0 的 profile**，以及 **--preroll 0,0**。这一条改成
    判这两条路一致 —— 判的还是同一件事（关闭值是一个不动的世界种子：同一个世界、同一批字节），
    只是入口从"默认值"换成"显式写下的关闭值"。
    """

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.vmd")
        # 两跑用的是**同一份** profile（它就是那份写着 0 + 0 的），差别只有一个开关：第二跑把同样的
        # 0 + 0 再显式写一遍。这样"除了来源那一项，记账逐字段相同"这句话还能原样成立（profile 摘要
        # 也一样，因为两份是同一个文件）。
        zero = zero_preroll_profile()
        cls.plain = bake("zero-plain", cls.model_path, cls.motion, end=20, profile=zero)
        cls.explicit = bake("zero-explicit", cls.model_path, cls.motion, preroll="0,0", end=20,
                            profile=zero)

    def test_the_baked_bytes_and_the_summary_line_do_not_move(self):
        """同一个关闭值走两条路（profile 写 0 + 0 / --preroll 0,0）必须得到同一批字节。"""
        self.assertEqual(sha256_of(self.plain["vmd"]), sha256_of(self.explicit["vmd"]),
                         "the same off value took two paths, yet the product bytes differ")
        self.assertIsNotNone(ok_line(self.plain["stdout"]))
        self.assertEqual(ok_line(self.plain["stdout"]), ok_line(self.explicit["stdout"]),
                         "the self-check digest line moved")
        print("[T75] 0 + 0: artifact %s (identical both times), self-check line %r"
              % (sha256_of(self.plain["vmd"])[:16], ok_line(self.plain["stdout"])))

    def test_only_the_accounting_moves(self):
        """manifest 里动的必须只有「这一次的预滚是从命令行覆写的」这件事，其余逐字段相同。"""
        before = self.plain["manifest"]
        after = self.explicit["manifest"]
        for section in ("schema", "tool", "bullet", "conventions", "timeline", "physics", "settling",
                        "start_pose_feasibility", "inputs", "outputs"):
            self.assertEqual(before[section], after[section], "the %s section of 0 + 0 moved" % section)
        self.assertEqual(before["physics_inputs"]["preroll_source"], "profile")
        self.assertEqual(after["physics_inputs"]["preroll_source"], "override",
                         "the fact that an override happened has to be visible")
        self.assertEqual({k: v for k, v in before["physics_inputs"].items() if k != "preroll_source"},
                         {k: v for k, v in after["physics_inputs"].items() if k != "preroll_source"})
        self.assertNotIn("preroll", before["operators"][0]["params"])
        self.assertEqual(after["operators"][0]["params"]["preroll"], "0,0")


class DeterminismTest(unittest.TestCase):
    """⑦ 确定性：同一输入逐位相同；回溯重建与连续跑逐位相同。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
        cls.profile = os.path.join(TMP, "preroll-profile.json")
        os.makedirs(TMP, exist_ok=True)
        with open(PROFILE, encoding="utf-8") as handle:
            document = json.load(handle)
        document["preroll"] = {"blend_steps": 20, "hold_steps": 200}
        with open(cls.profile, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        cls.first = bake("determinism-a", cls.model_path, cls.motion, preroll=PREROLL, end=FIXTURE_END)
        cls.second = bake("determinism-b", cls.model_path, cls.motion, preroll=PREROLL, end=FIXTURE_END)

    def test_two_runs_write_the_same_bytes_and_the_same_manifest(self):
        self.assertEqual(sha256_of(self.first["vmd"]), sha256_of(self.second["vmd"]))
        left = os.path.join(self.first["dir"], "manifest.json")
        right = os.path.join(self.second["dir"], "manifest.json")
        with open(left, "rb") as a, open(right, "rb") as b:
            self.assertEqual(a.read(), b.read(), "the manifests of the same input are not bit for bit identical")

    def probe(self, *extra):
        out = os.path.join(TMP, "eval-probe.json")
        proc = run_mmdm("eval_probe", "--model", self.model_path, "--motion", self.motion,
                        "--profile", self.profile, "--frames", str(FIXTURE_END + 1), "--start", "0",
                        "--output", out, *extra)
        return proc, (proc.stdout or "") + (proc.stderr or "")

    def test_a_rewind_replays_the_preroll_bit_for_bit(self):
        """判据本体 ：同一条 stepper 重跑同一段帧（世界回退重建）必须与第一遍逐位相同。

        预滚是世界种子的一部分：重建时必须把它一起重跑，否则回溯会得到另一个世界。
        eval_probe 的 repeat(same stepper) 这一条就是那个量。
        """
        proc, text = self.probe()
        self.assertEqual(proc.returncode, 0, text)
        line = [item for item in text.splitlines() if "same stepper, bit-identical after rewind" in item]
        self.assertTrue(line, "eval_probe did not report the 'same stepper, bit-identical after rewind' line:\n%s" % text)
        self.assertTrue(line[0].startswith("[OK]"), line[0])
        self.assertIn("differing=0", line[0], line[0])
        self.assertIn("rewound=yes", line[0], "re-running the same span of frames did not trigger a world rebuild, so this one is vacuous: %s" % line[0])
        print("[T75] rewind rebuild: %s" % line[0])

    def test_the_rewind_comparison_is_not_vacuous(self):
        """反证：把比较错开一帧（--shift_compare 1），同一对数据必须红。"""
        proc, text = self.probe("--shift_compare", "1")
        self.assertNotEqual(proc.returncode, 0, "the comparison shifted by one frame was green anyway:\n%s" % text)
        self.assertIn("differing=", text)


class PrerollOverrideTest(unittest.TestCase):
    """⑧ 覆写开关：只收两个非负十进制整数；写错点名拒绝；值真的进到世界里。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.vmd")

    def bake_with(self, preroll, tag):
        directory = workdir(tag)
        return run_mmdm("bake", "--model", self.model_path, "--motion", self.motion, "--output-dir", directory,
                        "--start", "0", "--end", "10", "--physics", "on", "--profile", PROFILE,
                        "--substeps", str(SUBSTEPS), "--preroll", preroll)

    #: 两族写错法各自有它的判处，两族都要具名拒绝（这一条判的就是"写错要点名"）：
    #:   * **形状**那一族（不是"逗号分隔的整数"）由**参数表**在分路之前拒绝 —— 拒绝 = 什么都没做 ⇒ rc=2；
    #:   * **意思**那一族（形状对了，但不是两段非负整数 / 超了实用上限）由算子自己拒绝 ⇒ rc=1。
    #: 分开读比"一律非零"强：它同时钉住"这一格收的是哪一类值"与"算子自己判的那一半还在"。
    SHAPE_BAD = ("20,", ",20", "a,b", "1 2,3")
    MEANING_BAD = ("20", "1,2,3", "-1,3")

    def test_values_of_the_wrong_shape_are_refused_by_the_declaration(self):
        for bad in self.SHAPE_BAD:
            with self.subTest(preroll=bad):
                proc = self.bake_with(bad, "shape-" + bad.replace(",", "_").replace(" ", "_"))
                text = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 2, "--preroll %r was accepted anyway:\n%s" % (bad, text))
                self.assertIn("--preroll", text, text)
                self.assertIn("integers separated by commas", text, text)

    def test_values_whose_shape_is_right_are_still_refused_by_name(self):
        for bad in self.MEANING_BAD:
            with self.subTest(preroll=bad):
                proc = self.bake_with(bad, "bad-" + bad.replace(",", "_").replace("-", "m"))
                text = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 1, "--preroll %r was accepted anyway:\n%s" % (bad, text))
                self.assertIn("--preroll expects <blend_steps>,<hold_steps>", text, text)

    def test_it_needs_physics_on(self):
        """没有 stepper 就没有世界可种：覆写在那时不会跑，所以点名拒绝而不是静默记账。"""
        directory = workdir("refused-off")
        proc = run_mmdm("bake", "--model", self.model_path, "--motion", self.motion, "--output-dir", directory,
                        "--start", "0", "--end", "10", "--physics", "off", "--profile", PROFILE,
                        "--preroll", PREROLL)
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--preroll", text)
        self.assertIn("no effect", text)

    #: 实用上限（与 src/physics/physics_profile.cpp 的 kMaxPracticalPrerollSteps 同一件事）：两段之和。
    #: 取值理由写在那边的注释里 —— 实测最大的资产约 0.25 ms/步，十万步已经是 25 秒的纯步进，
    #: 而本仓已记录的用法都不超过 250 步；超过它的一次诊断调用与"卡死"没有区别。
    PREROLL_PRACTICAL_LIMIT = 100000

    def test_an_impractically_long_preroll_is_refused_by_name(self):
        """判据 ：--preroll 的实用上限 —— 恰好到上限接受、多一步点名拒绝（拒绝就是红，不是记账）。

        两条臂互为反证：同一句调用只差一个数，一条必须绿、一条必须红；拒绝发生在建世界之前
        （所以没有 manifest），而且点名了它要多少步、上限是多少。
        """
        limit = self.PREROLL_PRACTICAL_LIMIT
        over = self.bake_with("%d,%d" % (limit + 1, 0), "over-limit")
        over_text = (over.stdout or "") + (over.stderr or "")
        self.assertEqual(1, over.returncode, "a --preroll over the limit was accepted anyway:\n%s" % over_text)
        self.assertIn("--preroll %d,0 asks for %d physics steps" % (limit + 1, limit + 1), over_text, over_text)
        self.assertIn("beyond the practical limit of %d" % limit, over_text, over_text)
        self.assertIn("no recorded use here exceeds 250", over_text, over_text)
        self.assertFalse(os.path.isfile(os.path.join(TMP, "over-limit", "manifest.json")),
                         "the call over the limit was refused, yet it still built a world / wrote a manifest")
        print("[T75] preroll limit: %s" % [line for line in over_text.splitlines() if "[FAIL]" in line][0][:200])

        at_limit = self.bake_with("%d,%d" % (limit - 1, 1), "at-limit")
        at_text = (at_limit.stdout or "") + (at_limit.stderr or "")
        self.assertEqual(0, at_limit.returncode, "a --preroll exactly at the limit was refused:\n%s" % at_text)
        with open(os.path.join(TMP, "at-limit", "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["settling"]["steps"], limit,
                         "the call that is exactly at the limit did not really run the whole way (the limit criterion and the bookkeeping disagree)")

        one_below = self.bake_with("%d,%d" % (limit, 0), "one-below")
        self.assertEqual(0, one_below.returncode, (one_below.stdout or "") + (one_below.stderr or ""))

    def test_the_override_really_reaches_the_world(self):
        """反证：换掉覆写值，产物字节必须跟着换（否则覆写只是记了个账）。"""
        zero = self.bake_with("0,0", "reach-zero")
        full = self.bake_with(PREROLL, "reach-full")
        self.assertEqual(zero.returncode, 0, zero.stdout + zero.stderr)
        self.assertEqual(full.returncode, 0, full.stdout + full.stderr)
        zero_sha = sha256_of(os.path.join(TMP, "reach-zero", "chain-pinned_baked.vmd"))
        full_sha = sha256_of(os.path.join(TMP, "reach-full", "chain-pinned_baked.vmd"))
        self.assertNotEqual(zero_sha, full_sha, "the products with the preroll on and off are bit for bit identical => the override never entered the world")
        with open(os.path.join(TMP, "reach-full", "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["settling"]["steps"], PREROLL_STEPS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
