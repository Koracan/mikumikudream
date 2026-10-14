#!/usr/bin/env python3
"""相邻的洞：settling 的累加与刚体系数（T77 拆出的一族）。

  * settling 读数的 max_of 不许把一颗 NaN 刚体顶掉（NaN 留着，读数才看得见它）；
  * 刚体系数（阻尼 / 摩擦 / 弹性）非有限时必须点名，不许只报一个笼统的「越界」。
两条都是当初修非有限值那一族时**顺带**发现的洞，所以它们住在一起。
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

from physics_invariants_support import (CHAIN,
                                        FIXTURES,
                                        NONFINITE_BODY,
                                        TMP,
                                        cli_exe)

# ------------------------------------------------------------------ 判据：相邻的洞（settling 的 max_of / 刚体系数的非有限值）

#: 票据 B 段登记的两个洞，形态不同、判据也不同：
#:   1. max_of 遇 NaN 会返回**另一个**操作数 ⇒ settling 三笔账里，一个 NaN 刚体后面跟着一颗有限刚体，
#:      读数就变成一个有限的数（非有限值于是不可见）。需要**两个实例**才看得见：一个实例时
#:      NaN 自己跟自己比还是 NaN。
#:   2. 刚体的摩擦/恢复/阻尼是「资产里的值直接交给 Bullet」的那一批，而报告对它们只有两条**比较**
#:      （被夹了吗 / 等于 0 吗）—— NaN 与任何数的比较都是假，于是既不点名、也没有说法。
CHAIN_BODY = "リンク0"        # chain-hang 的 mode 1 刚体（夹具自己让 4/5 个关节越界）
CHAIN_ANCHOR = "アンカー"      # chain-hang 的 mode 0 刚体（运动学；改它的系数不会把世界改发散）
NONFINITE_SETTLING_SOURCE = os.path.join(FIXTURES, "single-body-drop.pmx")
SETTLING_LINE = re.compile(r"settling .*max per-step displacement=(?P<value>\S+)")
COEFFICIENT_VERDICT = "is NOT finite"


def patched_fixture(name, source, patches):
    """夹具副本（原资产一个字不动）：patches = [(刚体名, 字段, 值)]，走 fixture_bytes 的唯一实现。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".pmx")
    data = fixture_bytes.patched_body_floats(fixture_bytes.read_bytes(source), patches)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def coefficient_probe(name, model):
    """跑一次 physics_probe（chain-hang 动作、2 帧）并把 --output 读回来。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model, "--motion",
                           os.path.join(FIXTURES, "chain-hang.vmd"), "--frames", "2", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    report = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


def is_non_finite_reading(token):
    """settling 那一格印出来的是不是非有限值（%.9g 会印 nan / -nan(ind) / inf）。"""
    try:
        return not math.isfinite(float(token))
    except ValueError:
        return True   # -nan(ind) 这种印法 float() 解析不了，它本身就是非有限的证据


def two_instance_settling(name, model):
    """两个实例（offset 3,0,0）+ 预滚，读 settling 那一行（那是 max_of 累加出来的读数）。"""
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model, "--model2",
                           NONFINITE_SETTLING_SOURCE, "--model2_offset", "3,0,0", "--frames", "2"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    match = SETTLING_LINE.search(text_of(proc))
    return proc, (match.group("value") if match else None)


class TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest(unittest.TestCase):
    """不变量：非有限的输入必须可见 —— 一个 NaN 刚体的位移不许被后面那颗有限刚体的读数顶掉。

    缝：把 mode 1 刚体「落下物」的静置**位置**写成 NaN（那颗刚体的位移因此是 NaN），两个实例同一个
    世界（第二个实例是干净夹具；offset 只是把它们分开）。判据读 settling 那一行的
    「max per-step displacement」：那是步进器对每一颗动态刚体逐个 max_of 累加出来的数。

    红臂 = 去掉 max_of 的那一句（NaN 留下来）= 回到三目表达式的行为；先红原文见
    .scratch/physics-structure/evidence/nonfinite-gates.md 第三节。
    """

    @classmethod
    def setUpClass(cls):
        cls.nan_model = patched_fixture("nan-position", NONFINITE_SETTLING_SOURCE,
                                        [(NONFINITE_BODY, "position[0]", float("nan"))])
        cls.nan_proc, cls.nan_value = two_instance_settling("settling-nan", cls.nan_model)
        cls.clean_proc, cls.clean_value = two_instance_settling("settling-clean",
                                                                NONFINITE_SETTLING_SOURCE)
        if cls.nan_value is None or cls.clean_value is None:
            raise AssertionError("cannot read the settling line:\n%s\n%s"
                                 % (text_of(cls.nan_proc)[:800], text_of(cls.clean_proc)[:800]))

    def test_the_seam_really_put_a_non_finite_body_in_the_world(self):
        text = text_of(self.nan_proc)
        self.assertIn("dynamic bodies=2", text, "the two instances each have one dynamic rigid body:\n" + text[:800])
        self.assertIn("physics produced non-finite body position values", text,
                      "the injection did not really put a non-finite rigid body into the world:\n" + text[:800])

    def test_a_non_finite_displacement_is_not_erased_by_the_next_finite_body(self):
        self.assertTrue(is_non_finite_reading(self.nan_value),
                        "the non-finite displacement was pushed out by the finite rigid body behind it (the reading came out as %r): %s"
                        % (self.nan_value, text_of(self.nan_proc)[:800]))

    def test_the_control_run_reads_a_finite_displacement(self):
        self.assertFalse(is_non_finite_reading(self.clean_value),
                         "the reading of the clean run must not be non-finite: %r" % (self.clean_value,))
        self.assertGreater(float(self.clean_value), 0.0,
                           "the clean run has to measure a real displacement: %r" % (self.clean_value,))

    def test_the_seam_did_not_turn_the_other_two_settling_readings_non_finite(self):
        """反证三问第 2 条：只有被判的那一格该变。缝只让一颗刚体的**位移**是 NaN；两个速度读数是
        别的量，本来就不是非有限的，不该跟着变。"""
        text = text_of(self.nan_proc)
        for field in ("max |linear velocity|", "max |angular velocity|"):
            match = re.search(re.escape(field) + r"=(?P<value>\S+)", text)
            self.assertIsNotNone(match, "cannot read %s: %s" % (field, text[:800]))
            self.assertFalse(is_non_finite_reading(match.group("value")),
                             "%s also became non-finite -- that means what moved is not the thing being judged: %r"
                             % (field, match.group("value")))


class TheRigidBodyCoefficientsAreNamedWhenTheyAreNotFiniteTest(unittest.TestCase):
    """不变量：非有限的输入必须**可见**（点名）。

    缝：夹具副本上把某个刚体系数（摩擦 / 恢复 / 线性阻尼）的 f32 写成 NaN。这四个系数今天只有两条
    判定，而两条都是比较（NaN 与任何数比都是假）—— 于是三个字段里没有一个会被点名，
    阻尼还会被说成「被 Bullet 夹到 NaN」（那是错的：夹取也是比较）。

    读数取自 the [WARN]（报告里 warnings 那一份）。damping 那一格刻意打在 **mode 0** 的刚体上：
    打在 mode 1 上会把世界改发散，而探针在发散那一支上会**提前返回**、把所有世界警戒都丢掉
    （见下面那条登记缺口）。
    """

    #: (报告里的字段名, PMX 里的字段名, 刚体名)：PMX 文件里线性阻尼那一段叫 move_damping，
    #: 而报告把它叫 linear_damping（两处名字都点出来，读的人不用猜）。
    CASES = (("friction", "friction", CHAIN_BODY),
             ("restitution", "restitution", CHAIN_BODY),
             ("linear_damping", "move_damping", CHAIN_ANCHOR))

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for field, pmx_field, body in cls.CASES:
            model = patched_fixture("nonfinite-" + field, CHAIN,
                                    [(body, pmx_field + "[0]", float("nan"))])
            cls.runs[field] = (body, coefficient_probe("coefficient-" + field, model))
        cls.clean_proc, cls.clean_report = coefficient_probe("coefficient-clean", CHAIN)

    def test_each_non_finite_coefficient_is_named_with_its_field(self):
        for field, (body, (proc, _report)) in self.runs.items():
            text = text_of(proc)
            self.assertEqual(proc.returncode, 0, "this run should have finished as usual:\n" + text[:1200])
            lines = [row for row in text.splitlines() if COEFFICIENT_VERDICT in row]
            self.assertTrue(lines, "%s is NaN, yet not one sentence names it:\n%s" % (field, text[:1200]))
            line = lines[0]
            self.assertIn(field, line, "the naming does not say which field: %s" % line)
            self.assertIn(body, line, "the naming does not say which rigid body: %s" % line)

    def test_a_non_finite_damping_is_not_reported_as_a_bullet_clamp(self):
        text = text_of(self.runs["linear_damping"][1][0])
        self.assertNotIn("clamps it to nan", text,
                         "a non-finite value was described as clamped to NaN by Bullet -- clamping is a comparison too, so that statement is wrong:\n" + text[:1200])
        self.assertNotIn("clamps it to", text, "a non-finite damping must not take the clamping verdict:\n" + text[:1200])

    def test_the_clean_run_names_nothing(self):
        self.assertNotIn(COEFFICIENT_VERDICT, text_of(self.clean_proc),
                         "the clean run reports non-finite too -- that means this criterion is not triggered by the seam")

    def test_the_seam_only_moved_the_field_it_names(self):
        """反证三问第 2 条：改了一个字段，被改的读数只有那一格；其余读数逐位相同。"""
        changed = {"friction": "friction_effective", "restitution": "restitution_effective",
                   "linear_damping": "linear_damping_effective"}
        for field, (_body, (_proc, report)) in self.runs.items():
            self.assertIsNotNone(report, field)
            patched_by_index = {entry["index"]: entry for entry in report["rigid_bodies"]}
            for entry in self.clean_report["rigid_bodies"]:
                other = patched_by_index[entry["index"]]
                for key in ("linear_damping_effective", "angular_damping_effective", "friction_effective",
                            "restitution_effective", "mass", "mode", "initial_position"):
                    if key == changed[field]:
                        continue
                    self.assertEqual(entry[key], other[key],
                                     "%s: changed %s, and the %s of rigid body %s changed with it"
                                     % (field, field, entry["index"], key))

    def test_the_probe_drops_the_report_warnings_when_it_refuses_a_diverged_run(self):
        """登记（本票不修，只点名）：探针那条「body position 必须有限」的拒绝发生在把
        report.warnings 打进 log **之前**，所以一次发散的那跑里，上面那条点名（以及所有世界警戒）
        都不会出现在 stdout 上 —— 打在 mode 1 刚体上的 NaN 阻尼正好是这种情形。

        这条判据钉住的是**现状**：谁把 warnings 提前打印了，它会红 —— 那时把这条判据改成
        「发散那一跑也点名了原因」即可（那是更好的行为，只是不属于本票）。"""
        model = patched_fixture("nonfinite-damping-mode1", CHAIN,
                                [(CHAIN_BODY, "move_damping[0]", float("nan"))])
        proc, _report = coefficient_probe("coefficient-damping-mode1", model)
        text = text_of(proc)
        self.assertIn("physics produced non-finite body position values", text,
                      "the NaN damping on this rigid body was supposed to send the world diverging:\n" + text[:1200])
        self.assertNotIn("clamps it to", text, "the diverging branch must not produce a wrong statement:\n" + text[:1200])
        self.assertNotIn(COEFFICIENT_VERDICT, text,
                         "the probe now prints report.warnings into the log -- rewrite this criterion as a visible naming:\n"
                         + text[:1200])

if __name__ == "__main__":
    unittest.main(verbosity=2)
