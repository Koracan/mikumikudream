#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 31：折叠的**正确性边界** —— 模型自带的 IK 把链节之外的骨转起来时，纯 FK 产物复现不出源姿态。

## 这条边界的形状

`collapse`（ADR-0004/0010 的主线）在有接管时会把**与影响集相交的模型自带 IK** 在整段
`[0..max_frame]` 上关掉，并把它对**链节**的贡献折进动画键；而键**只写给链节**。于是：
模型自带 IK 旋转的骨若落在链节集**之外**，那份旋转就没有任何键承载 ⇒ 消费者重放纯 FK 时对不上。
判据：**与影响集相交的模型自带 IK 的关节集 ⊆ 我们的链节集**。

票 25 让真采集（`（已移除的本机第三方见证现场）`）第一次能进塌陷之后，这条第一次露出来：
腿链 `左足,左ひざ / end 左足首` + 那份第三方模型见证：自检 `max_position_error=（数字按政策移除）` /
`max_rotation_error=0.57361865`，全部落在 `左足首` / `左つま先` / `左足首D` / `左足先EX`。
臂链没有这条（那份第三方模型见证 没有手臂 IK）。

**票 31 做的事**：把这条前提写成代码里**可判定**的条件，不满足就**点名拒绝**（哪个 IK 骨、转到哪些
链外的骨、为什么、能怎么办），而不是把两个数字留给用户。判据本身**没有放宽**：折叠自检的阈值
（1e-4 / 1e-4）与基线检查（重编码 vs 源文件原始字节）都一个字节没动。

## 期望值从哪来（**不是**被测实现自己造的）

  * 单腿样机：`assets/fixtures/single-leg-ik.pmx` 的骨层级/下标由 `inspect` 冻结
    （`hip=1, knee=2, ankle=3, toe=4, 左足ＩＫ=5`，与 test_08b / test_30 同一批常量）；
    模型自带 IK 的关节是 `knee`，target 是 `ankle`；
  * 真资产：`（已移除的本机第三方见证现场）`（（数量按政策移除） / （数字按政策移除） 由票 25 冻结）+
    `（已移除的本机第三方见证现场）`（（数量按政策移除）），定位**只许**走 `tests/ground_truth.py`；
  * 点名的话术要求（谁 / 转到谁 / 为什么 / 怎么办）来自票面第 1 条，不是从实现里反推的。

## ★ 会红的路径（反证）★

  1. **把条件判定去掉**（让它永远不产生 violation）⇒：
     `test_a_live_model_ik_whose_joint_is_outside_the_chain_is_refused_by_name`、
     `test_the_refusal_is_not_the_self_check_numbers`、
     `test_the_narrow_leg_chain_is_refused_by_name_on_the_witness` 三条红
     （退回到今天的 `collapse.selfcheck_failed` + 0.875 / 0.574 两个数字）。
  2. **把「真的相交」那条豁免去掉**（整段关着的 IK 也拒）⇒
     `test_an_ik_that_the_source_never_switches_on_does_not_trigger_the_condition` 红
     （把一条本来能逐帧复现的产物弄红）。
  3. **把条件收紧成「所有模型自带 IK 的关节都要在链上」**（不看是否相交）⇒
     臂链那条 `test_the_arm_chain_on_the_same_assets_still_succeeds` 必须红（那份第三方模型见证 的腿 IK 与臂链不相交）。

跑法：`<python> tests/run_all.py`（或 `cmd //c tools\\test.bat`，带 Qt 时 skip 基线 = 0 条）。
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402 —— 真值现场定位的**唯一**实现（票 01）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "test-tmp", "fold-boundary")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")            # 模型自带 IK 在帧 15/20 一带开着
IK_OFF_MOTION = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")   # 模型自带 IK **整段**关着

# 单腿样机的骨下标与名字（inspect 的输出；test_08b / test_30_internal_ik.py 用同一批常量）。
HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, TOE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左つま先", "左足ＩＫ"

# ★ 票 51 ★ 这里原来有 WITNESS_MODEL_REL / WITNESS_REL / WITNESS_SHA 与四条链的常量（第三方模型 + 第三方动作）：
# 按用户 2026-09-29 的决定整条清掉 —— 见 RealAssetBoundaryTest 那一段的登记。


# 自检的两个阈值（**判据不许放宽**：这两个数在本票里一个字节都没动）。
TOLERANCE = 1.0e-4
TOLERANCE_TEXT = "tolerance 9.99999975e-05 / 9.99999975e-05"
SELFCHECK_RE = re.compile(r"collapse\.selfcheck: frames=(\d+) samples=(\d+) max_position_error=(\S+) "
                          r"max_rotation_error=(\S+)")
DRAGS_RE = re.compile(r"drags \[([^\]]*)\]")


def require_binaries(case, *paths):
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        case.skipTest("构建产物不在本机：%s（找过：%s；先 cmd //c tools\\build.bat；或用 MMDM_EXE 环境变量"
                      "指到别处的 mmdm.exe）" % (", ".join(missing), "; ".join(paths)))


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def convert(model, motion, chain, end, bindings):
    return run_mmdm("fk_to_ik", "--model", model, "--motion", motion, "--chain", chain, "--end", end,
                    "--bindings", bindings)


def take_over(model, motion, bindings):
    return run_mmdm("ik_takeover", "--model", model, "--motion", motion, "--bindings", bindings,
                    "--frames", "all")


def collapse(model, motion, output, bindings):
    return run_mmdm("collapse", "--model", model, "--motion", motion, "--output", output,
                    "--bindings", bindings)


def text_of(proc):
    return proc.stdout + proc.stderr


def selfcheck_errors(proc):
    """自检行里的两个数（没有那一行就断言失败 —— "没有数字"也必须是可见的失败，不许当成通过）。"""
    match = SELFCHECK_RE.search(text_of(proc))
    if match is None:
        raise AssertionError("没有 collapse.selfcheck 行：\n" + text_of(proc)[-4000:])
    return float(match.group(3)), float(match.group(4))


def assert_below_tolerance(case, proc, what):
    position, rotation = selfcheck_errors(proc)
    case.assertLessEqual(position, TOLERANCE, "%s：位置误差 %s 超出自检阈值\n%s" % (what, position, text_of(proc)))
    case.assertLessEqual(rotation, TOLERANCE, "%s：旋转误差 %s 超出自检阈值\n%s" % (what, rotation, text_of(proc)))
    return position, rotation


def build_graph(tag, model, motion, chain, end, taken_over=True):
    """转换（+ 可选整段接管）→ 约束图路径；返回 (graph, procs)。"""
    os.makedirs(WORK, exist_ok=True)
    graph = os.path.join(WORK, tag + ".ikgraph")
    if os.path.exists(graph):
        os.remove(graph)
    first = convert(model, motion, chain, end, graph)
    second = None
    if taken_over:
        second = take_over(model, motion, graph)
    return graph, (first, second)


class FixtureBoundaryTest(unittest.TestCase):
    """判据本身（可判定性 + 精确性），全部用**仓库内**的样机，不依赖真值现场。"""

    @classmethod
    def setUpClass(cls):
        require_binaries(cls, MMDM)
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        # 四条流：窄链（IK 关节在链外）/ 窄链 + IK 整段关 / 好链（关节在链上）/ 窄链但**没有接管**。
        cls.narrow, (cls.narrow_fk, cls.narrow_mark) = build_graph("leg-narrow", LEG_MODEL, LEG_MOTION,
                                                                   "hip", "ankle")
        cls.narrow_off, (cls.narrow_off_fk, cls.narrow_off_mark) = build_graph(
            "leg-narrow-ikoff", LEG_MODEL, IK_OFF_MOTION, "hip", "ankle")
        cls.good, (cls.good_fk, cls.good_mark) = build_graph("leg-good", LEG_MODEL, LEG_MOTION,
                                                             "hip,knee", "ankle")
        cls.clean, (cls.clean_fk, _) = build_graph("leg-clean", LEG_MODEL, LEG_MOTION, "hip", "ankle",
                                                   taken_over=False)
        for name, procs in (("narrow", (cls.narrow_fk, cls.narrow_mark)),
                            ("narrow-ikoff", (cls.narrow_off_fk, cls.narrow_off_mark)),
                            ("good", (cls.good_fk, cls.good_mark)),
                            ("clean", (cls.clean_fk,))):
            for index, proc in enumerate(procs):
                if proc is None:
                    continue
                if proc.returncode != 0:
                    raise AssertionError("%s 第 %d 步（建档）就红了，后面的用例没有意义：\n%s"
                                         % (name, index, text_of(proc)))

    def collapse_case(self, tag, graph, motion=LEG_MOTION):
        output = os.path.join(WORK, tag + ".vmd")
        if os.path.exists(output):
            os.remove(output)
        return collapse(LEG_MODEL, motion, output, graph), output

    def test_a_live_model_ik_whose_joint_is_outside_the_chain_is_refused_by_name(self):
        """★ 主钉 ★ 前提不满足 ⇒ rc=1，且话里**点名**：哪个 IK 骨、转到哪根链外的骨、为什么、怎么办。"""
        proc, output = self.collapse_case("leg-narrow-refused", self.narrow)
        text = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "窄链被当成可复现了 —— 前提判定没生效？\n" + text)
        self.assertIn("collapse.fold_boundary:", text)
        self.assertIn(IK_NAME, text, "拒绝必须点名那个 IK 骨")
        self.assertIn("'" + KNEE_NAME + "' (index %d)" % KNEE, text,
                      "拒绝必须点名它转到**哪根链外的骨**（不是只给数量）")
        self.assertIn("WHY:", text, "拒绝必须说清为什么折叠复现不出源姿态")
        self.assertIn("WHAT TO DO:", text, "拒绝必须给用户至少一条可操作的路")
        self.assertIn("rotates outside the chain", text)
        self.assertFalse(os.path.isfile(output), "拒绝时不许留下产物（落盘纪律）")
        print("[INFO] fixture 窄链拒绝（节选）：%s" % text.strip().splitlines()[-1][:600])

    def test_the_refusal_is_not_the_self_check_numbers(self):
        """票 31 的**核心**：用户拿到的是点名的话，**不是**今天的 0.875 / 0.574 两个数字。

        判定发生在解算 / 写盘**之前**：输出里不该出现 `collapse.selfcheck`（更没有 failed）。
        把条件判定去掉 ⇒ 这条红，输出退回 `collapse.selfcheck_failed` + 两个数字。
        """
        proc, _ = self.collapse_case("leg-narrow-not-numbers", self.narrow)
        text = text_of(proc)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("collapse.selfcheck_failed", text,
                         "又退回「只有数字」的拒绝了 —— 点名的前提判定没生效\n" + text[-3000:])
        self.assertNotIn("collapse.selfcheck:", text,
                         "前提判定必须发生在自检**之前**（拒绝时不该跑到自检那一步）\n" + text[-3000:])
        self.assertIn("collapse.fold_boundary:", text)

    def test_an_ik_that_the_source_never_switches_on_does_not_trigger_the_condition(self):
        """精确性：源动作**整段关着**的 IK 一个骨都没转过（关掉它/不折它都不改变姿态）——
        那不是这条前提要拒的形状。把「真的相交」那条豁免去掉 ⇒ 这条红。

        同一条窄链（joint=膝盖 仍在链外）、同一份模型，只换动作：`ik-toggle-off-nocam.vmd` 里
        `左足ＩＫ` 整段 off ⇒ 必须绿，而且产物逐帧复现源姿态（自检误差 0）。
        """
        proc, output = self.collapse_case("leg-narrow-ikoff", self.narrow_off, motion=IK_OFF_MOTION)
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, "整段关着的 IK 不该触发前提拒绝：\n" + text[-4000:])
        self.assertIn("collapse.fold_boundary.skip:", text, "豁免必须**说出来**（不静默）")
        self.assertIn(IK_NAME, text, "豁免要点名是哪根 IK 没开过")
        self.assertTrue(os.path.isfile(output), "绿的运行必须留下产物")
        position, rotation = assert_below_tolerance(self, proc, "整段关着的 IK")
        print("[INFO] fixture 窄链 + IK 整段关：rc=0 max_position_error=%s max_rotation_error=%s"
              % (position, rotation))

    def test_the_condition_does_not_fire_when_nothing_is_taken_over(self):
        """没有接管时本算子就是「读进来 + 写出去」，没有折叠这回事 ⇒ 前提不适用（输出逐字节 = 源文件）。

        这条同时防止「把判定提到 takeover 之前」这种扩大化：那会把纯粹的 io 往返也挡住。
        """
        proc, output = self.collapse_case("leg-clean", self.clean)
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, "没有接管时不该触发前提拒绝：\n" + text[-4000:])
        self.assertNotIn("collapse.fold_boundary", text)
        self.assertIn("collapse.takeover: frames=0", text)
        self.assertEqual(read_bytes(output), read_bytes(LEG_MOTION),
                         "转换后立刻塌陷必须把源动作逐字节抄回去（ADR-0011）")

    def test_the_condition_passes_when_every_driven_joint_is_a_chain_link(self):
        """正控：把模型自带 IK 的关节（膝盖）放进链里 ⇒ 前提满足、照常折叠、自检过。"""
        proc, output = self.collapse_case("leg-good", self.good)
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, "关节都在链上时不该被拒：\n" + text[-4000:])
        self.assertNotIn("collapse.fold_boundary", text)
        self.assertTrue(os.path.isfile(output))
        position, rotation = assert_below_tolerance(self, proc, "好链")
        print("[INFO] fixture 好链：rc=0 max_position_error=%s max_rotation_error=%s" % (position, rotation))

    def test_the_self_check_tolerance_is_unchanged(self):
        """**判据不许放宽**的机器钉子：自检阈值仍是 1e-4 / 1e-4（源码常量渲染出来的那串文本）。"""
        proc, _ = self.collapse_case("leg-good-tolerance", self.good)
        self.assertEqual(proc.returncode, 0)
        self.assertIn(TOLERANCE_TEXT, text_of(proc),
                      "自检阈值被改过 —— 本票不许动它（要改先改票面）\n" + text_of(proc)[-2000:])


# ★ 票 51：RealAssetBoundaryTest **删除**。它判的是「**模型自带的 IK** 会把链外的骨转起来 ⇒ 纯 FK
# 折叠必须**点名拒绝**（点名那根 IK 骨 + 被拖下水的骨集），而臂链照常通过、把被带动的骨并进链之后
# 又能折叠」（源 = 被移除的那一份模型 + 动作，票 25/31）。
#   ★ 今天谁判：**该性质由本文件的 FixtureBoundaryTest 保住（库内样机）** ★ —— 同一份文件里
#   FixtureBoundaryTest 用 single-leg-ik.pmx + ik-toggle-* 判同样的三件事（拒绝/点名/并进链后通过）。
#   ★ 丢掉的是「在**真实**模型自带的 IK 上那一组具体骨名与数字」 ★（登记见票 51 的表）。



if __name__ == "__main__":
    unittest.main(verbosity=2)
