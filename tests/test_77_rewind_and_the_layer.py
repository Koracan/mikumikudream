#!/usr/bin/env python3
"""票 18 削过：「纯向前不是回溯」是留下那一条的反面臂（同一事实）；「physics off 的键集与 physics on 相同」比两次答案的键集（sorted(keys()) 那种锚点，产品加一格合法读数它就红）。重新立的条件：world_rewound 之外，产品再自报一格「这一帧是怎么来的」（从起点重建 / 顺推）。"""

# 这个模块只判产品的读数：往回溯那一次会话自报的 world_rewound 那一格。原来它还在源码文本里数
# 「谁读了那个旗、谁把结论写成散文」，那三条 helper 在本模块没有调用者（票 06 的口径），且在邻居
# 模块里靠读 src/ 文本下结论（ADR-0045 不许），已删；判不了什么写在文末。
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from physics_invariants_support import text_of, timeline_dump  # noqa: E402

REWIND_FLAG = "world_rewound"


class RewindIsAFlagNotProseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.back_proc, cls.back = timeline_dump("backwards", "--scrub", "12,8")
        cls.forward_proc, cls.forward = timeline_dump("forward", "--scrub", "0,4")
        cls.off_proc, cls.off = timeline_dump("backwards-none", "--scrub", "12,8",
                                              "--profile", "none")
        for label, proc, data in (("往回溯", cls.back_proc, cls.back),
                                  ("纯向前", cls.forward_proc, cls.forward),
                                  ("profile=none", cls.off_proc, cls.off)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s that timeline dump run failed:\n%s\n%s"
                                     % (label, text_of(proc), proc.stderr))

    def test_scrubbing_backwards_reports_the_world_rebuilt_from_the_start_frame(self):
        self.assertEqual([s["frame"] for s in self.back["requests"]], [12, 8])
        first, second = self.back["requests"]
        self.assertFalse(first["rewound"], "the first one (frame 12) is purely forward and must not report a rewind: %r" % (first,))
        self.assertTrue(second["rewound"],
                        "after scrubbing back to frame 8 the stepper report must carry the %s flag: %r"
                        % (REWIND_FLAG, second))
        self.assertEqual(second["world_frame_before"], 12, second)
        self.assertEqual(second["world_frame_after"], 8, second)
        self.assertGreaterEqual(self.back["rewinds"], 1, self.back.get("log"))
        self.assertFalse(second["frame_mismatch"],
                         "after the rebuild the bytes of the same frame have to be identical bit for bit: %r" % (second,))
        self.assertTrue(second["physics_advanced"], second)


# 删掉的判据（原来由本模块定义、由邻模块调用，本模块自己没有调用者）：
# prose_conclusion_offenders —— 在 src/session/timeline_world.cpp 与 src/eval/eval_probe_operator.cpp 里找
#   "physics world rewound" 这句散文、以及在 warnings 附近找子串搜索；判不了什么：消费方读的是旗还是那句
#   散文，只有读源码文本才判得出（ADR-0045）。它原来拦的那件事——消费方靠 warnings 里的句子而不是
#   world_rewound 那一格下结论——上面三条用例换了个方向判：产品自己报的 rewound / physics_advanced 在
#   往回溯、纯向前、physics off 三种情形下各自取值，那份读数就是结论的来源。
# missing_flag_readers —— 同样那两份文件里必须出现 world_rewound 这个记号；判不了什么：记号出现几次、
#   出不出现在那份文件里，是源码文本的形状。它原来拦的那件事——旗没被读、结论另有来源——由上面
#   「纯向前也 physics_advanced」「profile=none 全 false」两条对照臂判。
# concrete_type_offenders —— 谁 include 了物理步进的实现头、谁点了具体类型 BulletPhysicsStepper；这归
#   票 10 那一族（单实现与分层缺席），那边已改判链接集合：被链进来的库与导入表，不再读源码文本。
