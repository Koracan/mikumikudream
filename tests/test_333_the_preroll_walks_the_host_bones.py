#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07：预滚只走宿主骨。

这一条判什么：

一、预滚插值的骨访问次数（01 那一格 preroll_bone_reads）跟着宿主骨数走，不跟着总骨数乘步数走。同一份工程把
   总骨数翻倍（多出来的四根骨一根刚体都不挂）、刚体一模一样时，这一格不变；并且它非零、每一帧都是同一个数、
   不超过"宿主骨数 × 这一趟预滚最多摆几次"，又少于"总骨数 × 同样的次数"——后者正是把预滚退回全部骨时的价。
二、没有刚体的模型在预滚里一次都不被访问：两模型工程（一份带刚体、一份零刚体）上这一格与带刚体那份单独跑一遍
   完全相同，跳过计数是 1，而零刚体那份的每一根骨仍在报告里各占一行（报告没有跟着遍历一起收窄）。

期望值从哪来：三份样机由本模块的 spec 经产品自己的 generate_fixtures 写出来（落在 build/test-tmp 下，不进
assets/）；宿主骨数是产品自己刚体行里那几根骨（去重），总骨数是产品自己的骨行数，次数来自本模块给的那一条
--preroll 与预滚的语义。判据不读 src/，不取任何钟，不睡。

为什么它仍然绿（产品换一种同样正确的写法）：判的是这一格与骨数、刚体数、模型数之间的关系，不判它用什么结构
遍历（宿主骨列表、闭包，还是每根骨现查索引），也不钉"最后一次摆正"那一次调用——比它少一次仍然在上下界之内。

不判什么：不判预滚的步数与 blend/hold 的切分（不在这一票）；不判 rest_pose 与 blend_target 的内存（它们仍是
全骨数组，这一票只省遍历）；不判时长（那一格是次数，不是时间）；不判"宿主骨以外的骨没被写"（那是 06 的
test_317）。"""
import unittest

import preroll_host_bones_support as support

support.use("333")


class ThePrerollWalksTheHostBones(unittest.TestCase):
    """一：这一格跟着宿主骨数走，骨数翻倍它不动。"""

    @classmethod
    def setUpClass(cls):
        cls.base_proc, cls.base, _ = support.probe("base", "base")
        cls.wide_proc, cls.wide, _ = support.probe("wide", "wide")
        for tag, proc, data in (("base", cls.base_proc, cls.base), ("wide", cls.wide_proc, cls.wide)):
            support.premise(proc, data, tag)

    def test_the_doubled_bone_count_costs_nothing(self):
        problems, base, base_shape = support.cost_problems(self.base, "the four-bone model")
        problems += support.cost_problems(self.wide, "the eight-bone model")[0]
        problems += support.invariance_problems(self.wide, self.base, "the eight-bone model")
        bodies = [(body.get("bone"), body.get("mode")) for body in support.bodies_of(self.base)]
        other_bodies = [(body.get("bone"), body.get("mode")) for body in support.bodies_of(self.wide)]
        if bodies != other_bodies:
            problems.append("the two models declare %r and %r rigid bod(y/ies): they were meant to be the same"
                            " project with the same bodies, only more bones" % (bodies, other_bodies))
        wide_bones = len(support.bone_rows(self.wide, "the eight-bone model"))
        base_bones = len(support.bone_rows(self.base, "the four-bone model"))
        if wide_bones != 2 * base_bones:
            problems.append("the two models carry %d and %d bone row(s): the second was meant to be the first with"
                            " its bone count doubled, so the cell below is not about doubling anything"
                            % (base_bones, wide_bones))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T333] A: preroll_bone_reads=%r on %d bone(s) and %r on %d bone(s) (host bones %r, ceiling %d, the"
              " whole model would cost %d)"
              % (base, base_bones, support.reads_of(self.wide, "A")[0], wide_bones, support.host_bones_of(self.base),
                 base_shape[0] * support.BLENDS_AT_MOST, base_bones * support.BLENDS_AT_MOST))


class TheModelWithoutBodiesIsNotVisited(unittest.TestCase):
    """二：零刚体的那份模型一次都不被预滚访问，它的骨仍在报告里。"""

    @classmethod
    def setUpClass(cls):
        cls.base_proc, cls.base, _ = support.probe("base-alone", "base")
        cls.two_proc, cls.two, _ = support.probe("two-models", "base", second="free")
        for tag, proc, data in (("base alone", cls.base_proc, cls.base), ("two models", cls.two_proc, cls.two)):
            support.premise(proc, data, tag)

    def test_the_free_model_adds_no_bone_access(self):
        problems, two, _ = support.cost_problems(self.two, "the two-model project")
        problems += support.invariance_problems(self.two, self.base, "the two-model project")
        problems += support.skipped_problems(self.two, 1, "the two-model project")
        free_rows = len(support.bone_rows(self.two, "the two-model project")) - len(
            support.bone_rows(self.base, "the model that holds the bodies"))
        if free_rows <= 0:
            problems.append("the project's reading carries no bone row beyond the model that holds the rigid"
                            " bodies: the model without a rigid body has no bones of its own, so 'its bones are"
                            " not visited' cannot be told from 'it has nothing to visit'")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T333] B: preroll_bone_reads=%r with the model without bodies and %r without it (that model keeps %d"
              " bone row(s) of its own in the report; host bones %r)"
              % (two, support.reads_of(self.base, "B")[0], free_rows, support.host_bones_of(self.two)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
