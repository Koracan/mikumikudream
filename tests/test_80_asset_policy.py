#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""缺失资产策略：物理那一族的**八个模块必须给出同一结论**。

## 单一规则（写一遍；八个模块都按它判）

* **policy 资产**（.dsh/tda/miku.pmx、.dsh/lamb/lamb-long.vmd）缺 ⇒ **红** + 取回途径。
  唯一实现是 tests/ground_truth.py 的 require_miku / require_lamb —— 模块里**别手搓候选表**
  （那正是"两份实现"的味道：两份候选表迟早给出两个结论）。
* 模块自己的**一次性现场文件**缺 ⇒ 只许**响亮 skip**，而且必须同时具备四样：点名文件 + 全部候选 +
  "没有下载源" + 可复跑的 recipe，并且该模块还**有一条不依赖 .dsh/ 的样机臂**（否则这条 skip
  会把整条判据变静音）。今天只有 test_76_physics_hang 的 .dsh/tmp/bow.vmd 属于这一类。

寻址顺序本身只写在 tools/dsh_root.py 里（dsh-layout 的寻址表与它是同一份），本模块不重抄。

## 三种情形（每种都有正/反两臂）

  (a) **显式覆写指向不存在的路径**（$MMDM_TDA_MIKU / $MMDM_LAMB_FILE）：八个模块的资产臂**全红**，
      理由里点名文件、给全部候选、给取回入口与"为什么不 skip"。反臂：不设覆写时同一批目标**不因
      这条理由红**（它们读得到真实的 .dsh/ 资产，并且有一条真跑绿了的控制臂）。
  (b) **自动缺失**（干净克隆）：把 tests/ + tools/ 的 .py 复制到**仓库外**的临时目录
      （那里没有 .dsh/、也没有主检出的候选），$MMDM_DSH_ROOT 指一个空目录、清掉显式覆写
      ⇒ 八个模块**全红**。这一条今天在 test_76 上是 **skip**，正是本票修掉的那一处（先红后绿）。
  (c) **只有一次性现场文件缺**：把 test_76 的 SCENE_MOTION 指到一个不存在的名字 ⇒ test_76 给出
      **一条**响亮 skip（文件 + 全部候选 + "没有下载源" + recipe + 样机臂那一句），其余六个模块
      的资产臂**不受影响**（两份清单由本模块静态双向对账）。
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402
import hashing  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL_SHA256 = "01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47"

#: 物理那一族的每一个模块 -> 它的**资产臂**入口（类、或 类.方法）。入口必须是"读到资产才跑得下去"
#: 的那一个：判据只判这个入口的结论，不判整模块（整模块里有不依赖 .dsh/ 的样机臂）。
PHYSICS_MODULES = {
    "test_05_physics": "DeterminismTest.test_real_asset_repeat_runs_are_bit_identical",
    "test_65_physics_in_the_window": "RealAssetPreviewTest",
    "test_72_joint_limit_guard": "RealAssetJointLimitTest",
    "test_73_mode2_angular_guard": "Mode2AngularGuardTest",
    "test_74_mmd_tools_replay": "MmdToolsReplayTest",
    "test_75_preroll": "ControlBonesAreUntouchedTest",
    "test_76_physics_hang": "RealAssetHangTest",
    "test_77_implicit_ground": "TheRealAssetNeverDropsBelowThePlaneTest",
    "test_77_mode2_writeback": "Mode2WritebackPositionFenceTest",
    "test_77_probe_world_and_identity": "TheProbeAndTheBakeAreTheSameWorldTest",
}

#: 读 lamb（标准动作）的那几个（本模块静态对账：与源码里出现 require_lamb 的模块集合一致）。
LAMB_CONSUMERS = ("test_65_physics_in_the_window", "test_72_joint_limit_guard",
                  "test_73_mode2_angular_guard", "test_74_mmd_tools_replay", "test_75_preroll")

#: "既读 miku、又传物理入口"的模块里，**不属于**物理那一族的：它们也跑 bake --physics，
#: 但判的是导出/原子写，不是 stepper 的行为。名单要双向对账 —— 新来一个模块时，作者必须选一边。
NOT_PHYSICS_JUDGEMENT = {
    "test_63_export_baked_vmd": "它判导出的 VMD 与打包，不判 stepper 的行为",
    "test_70_atomic_bake_products": "它判烘焙产物的原子写，不判 stepper 的行为",
    "test_06_bake": "它判烘焙产物能不能复现**同一次烘焙**的真值（逐帧逐骨的世界矩阵），不判 stepper 的行为"
        "（--physics on 只是让真资产上这条判据非平凡：一份不含物理的产物什么都验不了）",
    "test_111_one_world_machinery_two_policies":
        "它判的是导出预览那条路的世界推进读数（三条重建判定的理由、「在同一帧上续走」那一口），真资产那一臂走的是"
        " timeline_dump；它也跑 physics_probe，但用的是**合成场景**（判的是公共结构那一口，不是 stepper 在真资产上的行为）",
}

#: 一次性现场文件（.dsh/tmp/bow.vmd）只有这几个模块读它（test_77 那三族都经 test_76 的 require_scene()
#: 定位它，所以那一份文件缺时它们同样响亮 skip）。
ONE_OFF_SCENE_CONSUMERS = ("test_76_physics_hang", "test_77_implicit_ground", "test_77_mode2_writeback",
                           "test_77_probe_world_and_identity")

#: 控制臂：一条**真跑绿**的资产臂（证明 (a)(b) 的红是覆写造成的，不是这些模块本来就红）。
CONTROL_MODULE = "test_72_joint_limit_guard"
CONTROL_TARGET = "RealAssetJointLimitTest"

MISSING_MIKU = os.path.join(tmp_root.tmp_dir("t80-policy"), "no-such-dir", "miku.pmx")
MISSING_LAMB = os.path.join(tmp_root.tmp_dir("t80-policy"), "no-such-dir", "lamb-long.vmd")


def module_text(name):
    with open(os.path.join(HERE, name + ".py"), encoding="utf-8") as handle:
        return handle.read()


def clean_env(**extra):
    """清掉显式覆写（它们比自动候选权威），再按需加上这一次的旋钮。"""
    env = {key: value for key, value in os.environ.items()
           if key not in ("MMDM_TDA_MIKU", "MMDM_TDA_DIR", "MMDM_LAMB_FILE", "MMDM_LAMB_DIR",
                          "MMDM_HANG_MOTION")}
    env["MMDM_EXE"] = MMDM
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra)
    return env


def run_arm(root, module, target, env, timeout=900):
    proc = subprocess.run([sys.executable, os.path.join(root, "tests", module + ".py"), target],
                          cwd=root, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    return proc, (proc.stdout or "") + (proc.stderr or "")


def prepare_clean_clone():
    """把 tests/ + tools/ 的 .py 复制到**仓库外**的临时目录：那里没有 .dsh/、也没有主检出候选。"""
    root = tempfile.mkdtemp(prefix="t80-clean-clone-")
    for name in ("tests", "tools"):
        os.makedirs(os.path.join(root, name))
        for source in glob.glob(os.path.join(ROOT, name, "*.py")):
            shutil.copyfile(source, os.path.join(root, name, os.path.basename(source)))
    empty = os.path.join(root, "empty-dsh")
    os.makedirs(empty)
    return root, empty


class AssetPolicyTest(unittest.TestCase):
    """一条规则、八个模块、三种情形。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(os.path.dirname(MISSING_MIKU), exist_ok=True)
        assert not os.path.exists(MISSING_MIKU) and not os.path.exists(MISSING_LAMB)

    def test_the_eight_modules_are_the_ones_that_need_the_real_assets(self):
        """前置（双向清单）：列出的模块真的提到资产入口；提到资产入口的物理模块也真的都在表里。"""
        for module, target in PHYSICS_MODULES.items():
            text = module_text(module)
            self.assertIn(target.split(".")[0], text, "%s does not mention %s" % (module, target))
            self.assertTrue("require_miku" in text or "require_scene" in text,
                            "the asset arm of %s does not go through the require_miku of tests/ground_truth.py" % module)
        derived = set()
        for path in glob.glob(os.path.join(HERE, "test_*.py")):
            name = os.path.splitext(os.path.basename(path))[0]
            if name in ("test_78_physics_fences", "test_79_physics_long_range",
                        "test_80_asset_policy"):
                continue
            text = module_text(name)
            if ("require_miku" in text or "require_scene" in text) and (
                    "physics_probe" in text or "eval_probe" in text or '"--physics"' in text
                    or "'--physics'" in text):
                derived.add(name)
        derived -= set(NOT_PHYSICS_JUDGEMENT)
        self.assertEqual(sorted(PHYSICS_MODULES), sorted(derived),
                         "the module set of the physics entry points plus the real assets does not agree with this table (the table is hand-written, so the reconciliation has to run both ways)")
        # 名单外的那几个必须真的在 NOT_PHYSICS_JUDGEMENT 里写着理由（不许悄悄多出来）
        broad = set()
        for path in glob.glob(os.path.join(HERE, "test_*.py")):
            name = os.path.splitext(os.path.basename(path))[0]
            if name in ("test_78_physics_fences", "test_79_physics_long_range",
                        "test_80_asset_policy"):
                continue
            text = module_text(name)
            if ("require_miku" in text or "require_scene" in text) and (
                    "physics_probe" in text or "eval_probe" in text or '"--physics"' in text
                    or "'--physics'" in text):
                broad.add(name)
        self.assertEqual(sorted(set(NOT_PHYSICS_JUDGEMENT)), sorted(broad - set(PHYSICS_MODULES)),
                         "the module set outside the list changed: a new module either goes into PHYSICS_MODULES, or NOT_PHYSICS_JUDGEMENT records why it does not judge the stepper")
        lamb = set(name for name in PHYSICS_MODULES if "require_lamb" in module_text(name))
        self.assertEqual(sorted(LAMB_CONSUMERS), sorted(lamb), "the module set reading lamb changed")
        one_off = set(name for name in PHYSICS_MODULES if "bow.vmd" in module_text(name))
        self.assertEqual(sorted(ONE_OFF_SCENE_CONSUMERS), sorted(one_off),
                         "the module set reading the one-off field file (bow.vmd) changed")

    def test_the_control_arm_really_runs_green_without_any_override(self):
        """反臂：不设覆写时同一条资产臂**真的绿**（证明下面那些红是覆写造成的）。"""
        proc, text = run_arm(ROOT, CONTROL_MODULE, CONTROL_TARGET, clean_env())
        self.assertEqual(0, proc.returncode, "%s is not green on the real assets:\n%s" % (CONTROL_MODULE, text[-1500:]))
        self.assertNotIn("RequiredAssetMissing", text, text[-800:])
        print("[T80] control arm: %s.%s is rc=0 with no override" % (CONTROL_MODULE, CONTROL_TARGET))

    def test_a_missing_miku_makes_all_seven_arms_red_with_the_retrieval_path(self):
        """判据 (a) ：显式覆写指向不存在的模型 ⇒ 八个模块全红，且理由里有点名 + 候选 + 取回入口。"""
        results = {}
        for module, target in PHYSICS_MODULES.items():
            proc, text = run_arm(ROOT, module, target, clean_env(MMDM_TDA_MIKU=MISSING_MIKU))
            results[module] = proc.returncode
            self.assertNotEqual(0, proc.returncode, "%s: a missing explicitly given model did not go red:\n%s" % (module, text))
            self.assertNotIn("skipped", text.lower(), "%s: the case that has to go red was skipped:\n%s" % (module, text))
            self.assertIn(MISSING_MIKU, text, "the reason of %s does not name that path:\n%s" % (module, text))
            self.assertIn("candidates searched (in lookup order)", text, "the reason of %s does not give all candidates:\n%s" % (module, text))
            self.assertIn(gt.MIKU_DOWNLOAD_URL, text, "the reason of %s does not give the retrieval entry point:\n%s" % (module, text))
            self.assertIn("explicitly given but not there", text, "the reason of %s does not say which kind of absence it is:\n%s" % (module, text))
        print("[T80] explicit override missing: %s" % "; ".join("%s rc=%d" % (m, results[m]) for m in sorted(results)))

    def test_a_missing_lamb_makes_its_consumers_red_with_their_retrieval_path(self):
        """判据 (a) ：lamb 的覆写缺失 ⇒ 读它的那几个模块全红（同一条规则，另一份资产）。"""
        for module in LAMB_CONSUMERS:
            proc, text = run_arm(ROOT, module, PHYSICS_MODULES[module],
                                 clean_env(MMDM_LAMB_FILE=MISSING_LAMB))
            self.assertNotEqual(0, proc.returncode, "%s: a missing lamb override did not go red:\n%s" % (module, text))
            self.assertIn(MISSING_LAMB, text, text)
            self.assertIn(gt.LAMB_DOWNLOAD_URL, text, text)
            print("[T80] lamb override missing: %s rc=%d" % (module, proc.returncode))

    def test_a_clean_clone_without_any_dsh_makes_all_seven_arms_red(self):
        """判据 (b) ：自动缺失（干净克隆 + 空 $MMDM_DSH_ROOT）⇒ 八个模块全红。

        今天 test_76 会在这里 **skip**（那是"整对现场缺"的老口径），这正是本票修掉的那一处：
        模型那一半必须按 policy 报红。允许 skip 的那一半见下一条（只有一次性现场文件缺）。
        """
        root, empty = prepare_clean_clone()
        self.assertFalse(os.path.abspath(root).startswith(os.path.abspath(ROOT) + os.sep),
                         "the clean clone must not live inside the checked-out tree (the ancestor chain would find the real .dsh/): %s" % root)
        skipped = []
        for module, target in PHYSICS_MODULES.items():
            proc, text = run_arm(root, module, target, clean_env(MMDM_DSH_ROOT=empty))
            if proc.returncode == 0:
                skipped.append(module)
            self.assertNotEqual(0, proc.returncode,
                                "%s: it did not go red on a machine with no .dsh/ at all:\n%s" % (module, text[-1200:]))
            self.assertIn(gt.MIKU_DOWNLOAD_URL, text, "the reason of %s does not give the retrieval entry point:\n%s" % (module, text[-1200:]))
            self.assertIn("why it does not skip like the other assets", text, "the reason of %s does not say why it does not skip" % module)
            print("[T80] clean clone: %s rc=%d" % (module, proc.returncode))
        self.assertEqual([], skipped, "these modules skipped themselves on an automatic absence (policy says a missing model must go red): %r" % skipped)

    def test_only_the_one_off_scene_file_missing_gives_one_loud_skip(self):
        """判据 (c) ：只有 .dsh/tmp/bow.vmd 缺 ⇒ 读它的那两个模块各一条响亮 skip，理由四样齐；其余不受影响。"""
        import test_76_physics_hang as t76
        original = t76.SCENE_MOTION
        self.assertEqual(("tmp", "bow.vmd"), original, "the relative path of the one-off field file changed")
        try:
            t76.SCENE_MOTION = ("tmp", "bow-vmd-that-is-not-there.vmd")
            with self.assertRaises(unittest.SkipTest) as ctx:
                t76.require_scene()
        finally:
            t76.SCENE_MOTION = original
        reason = str(ctx.exception)
        self.assertIn("bow-vmd-that-is-not-there.vmd", reason, reason)
        self.assertIn("no download source", reason, "the skip reason has to say that this file has no download source:\n%s" % reason)
        self.assertIn("candidates searched (in lookup order)", reason, "the skip reason must give all candidates:\n%s" % reason)
        self.assertIn("(missing)", reason, "the candidates in the skip reason must be marked present or absent:\n%s" % reason)
        self.assertIn("recipe", reason, "the skip reason must give a reproducible recipe:\n%s" % reason)
        self.assertIn("chain-mode2-hang", reason, "the skip reason must point out the sample arm that does not depend on .dsh/:\n%s" % reason)
        self.assertIn("the model half is here", reason, "the skip reason must say the model half has already passed the policy gate:\n%s" % reason)
        print("[T80] only the one-off field file is missing: one loud skip, reason of %d chars" % len(reason))

        # 剩下的模块不读那份文件（它们不可能被这一条影响）：清单两向对账
        for module in PHYSICS_MODULES:
            if module in ONE_OFF_SCENE_CONSUMERS:
                continue
            self.assertNotIn("bow.vmd", module_text(module),
                             "%s reads that one-off field file too, so it must not be listed among the unaffected ones" % module)

    def test_the_real_miku_on_this_machine_is_the_pinned_one(self):
        """前置：本机那份 miku 的 sha256 就是票面钉住的那一份（(b) 的正臂读的是真资产）。"""
        path = gt.require_miku()
        self.assertEqual(MODEL_SHA256, hashing.sha256_file(path),
                         "the miku on this machine is not the one pinned by the issue: %s" % path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
