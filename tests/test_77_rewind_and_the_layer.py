#!/usr/bin/env python3
"""物理不变量（T01）：S2 = 报告接口上移到 core + rewind 走标志而不匹配散文。

判什么（每条都有正控，和一条**真的会红**的反证）：

1. rewind 握手（行为）。GUI 时间轴往回溯（--scrub 12,8）之后：
   * 第二次请求必须 rewound=true，而且世界真的从 12 帧回到起点连续跑到 8 帧重建
     （world_frame_before/world_frame_after + rewinds >= 1，同一帧的字节由 frame_mismatch 追认）；
   * 一次**纯向前**的请求必须 rewound=false **而** physics_advanced=true。
     这条负控是必要的：否则 rewound 可能只是「物理开着」的同义语，正控也就没有分辨力。
   * profile=none 那一路必须给同一组键、明确的 false（「物理关」也有报告对象）。

2. 跨层只传标志不传散文（形状）。src/session/timeline_world.cpp 与 src/eval/eval_probe_operator.cpp 的
   rewind 结论只许读报告里的 world_rewound 标志。命中任一条即红，并点名 文件:行：
   * 消费方在**代码或字符串**里出现散文 "physics world rewound"（注释里出现不算：判据不判措辞）；
   * 消费方在**代码**里对 warnings 做子串搜索（find( / npos / strstr / std::search）——
     这是同形状的另一种坏法：换一个针（例如 "world rebuilt"）也照样红。
   反证是把散文匹配放回**真实文件**的文本里（在内存副本上做，不动工作树），两条都必须红。

3. 物理开/关共用同一接口（形状）。src/physics/physics_stepper_impl.h 与类型名
   BulletPhysicsStepper 只许出现在步进器自己那两个文件里（实现头 + 它的 .cpp）；
   消费方一律走 core/physics_stepper.h 的接口与 physics/physics_stepper_factory.h 的工厂。
   谁再加一次 include 或 downcast，就会重新长出「物理关那条路没有报告对象」那类分支。

（本模块是那一份拆出来的一族：rewind 握手 + 跨层只传标志 + 物理开/关共用同一接口；
共用的仪器与共用常量在 tests/physics_invariants_support.py 那唯一一份里。）
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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

from physics_invariants_support import (lex_lines,
                                        load_pairs,
                                        patch_pairs,
                                        source_files,
                                        timeline_dump)

REWIND_FLAG = "world_rewound"
REWIND_PROSE = "physics world rewound"
CONSUMER_FILES = ("src/session/timeline_world.cpp", "src/eval/eval_probe_operator.cpp")

IMPL_HEADER = "physics/physics_stepper_impl.h"
CONCRETE_TYPE = "BulletPhysicsStepper"
IMPL_ALLOWED = ("src/physics/bullet_physics_stepper.cpp", "src/physics/bullet_physics_stepper_assembly.cpp",
                "src/physics/bullet_physics_stepper_preroll.cpp",
                "src/physics/bullet_physics_stepper_internal.h", "src/physics/physics_stepper_impl.h")

SEARCH_TOKENS = ("find(", "npos", "strstr", "std::search")
# 命中判定看的是「warnings 所在那一行 ±N 行」：真实的那两处坏法都写成
#   for (const std::string &line : ...report().warnings) { if (line.find(...) != npos) ... }
# 这种跨行形状，只判同一行会漏掉它们（这条判据的第一版就漏了，反证当场把它抓住）。
SEARCH_WINDOW = 2

# ------------------------------------------------------------------ 判据 2：只传标志

def prose_conclusion_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        no_comments, code_only = lex_lines(text)
        for index, line in enumerate(no_comments, start=1):
            if REWIND_PROSE in line:
                offenders.append("%s:%d matched the prose %r (the consumer must not know this sentence)"
                                 % (rel, index, REWIND_PROSE))
        for index, line in enumerate(code_only):
            if "warnings" not in line:
                continue
            window = range(max(0, index - SEARCH_WINDOW), min(len(code_only), index + SEARCH_WINDOW + 1))
            hit = None
            for near in window:
                for token in SEARCH_TOKENS:
                    if token in code_only[near]:
                        hit = (token, near + 1)
                        break
                if hit is not None:
                    break
            if hit is not None:
                offenders.append("%s:%d matched a substring search on warnings（%r 在第 %d 行）："
                                 "(another needle still lands on the prose conclusion)" % (rel, index + 1, hit[0], hit[1]))
    return offenders


def missing_flag_readers(pairs):
    problems = []
    seen = {rel for rel, _text in pairs}
    for rel in CONSUMER_FILES:
        if rel not in seen:
            problems.append("%s is not on the scan surface (a criterion that scans an empty set has no discriminating power)" % rel)
            continue
        text = dict(pairs)[rel]
        if REWIND_FLAG not in "".join(lex_lines(text)[1]):
            problems.append("%s does not read %s: the verdict does not come from the flag" % (rel, REWIND_FLAG))
    return problems


# ------------------------------------------------------------------ 判据 3：同一接口

def concrete_type_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        if rel in IMPL_ALLOWED:
            continue
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only, start=1):
            if IMPL_HEADER in line:
                offenders.append("%s:%d the consumer includes the implementation header %s" % (rel, index, IMPL_HEADER))
            if CONCRETE_TYPE in line:
                offenders.append("%s:%d the consumer names the concrete implementation type %s (the downcast back door)"
                                 % (rel, index, CONCRETE_TYPE))
    return offenders


# ------------------------------------------------------------------ 判据 1：rewind 是标志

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
                        "after scrubbing back to frame 8 the stepper report must carry the world_rewound flag: %r" % (second,))
        self.assertEqual(second["world_frame_before"], 12, second)
        self.assertEqual(second["world_frame_after"], 8, second)
        self.assertGreaterEqual(self.back["rewinds"], 1, self.back.get("log"))
        self.assertFalse(second["frame_mismatch"],
                         "after the rebuild the bytes of the same frame have to be identical bit for bit: %r" % (second,))
        self.assertTrue(second["physics_advanced"], second)

    def test_a_forward_only_request_is_not_a_rewind_but_does_advance_physics(self):
        self.assertEqual([s["frame"] for s in self.forward["requests"]], [0, 4])
        for sample in self.forward["requests"]:
            self.assertFalse(sample["rewound"],
                             "a purely forward request does not rebuild the world, so rewound must not be true: %r" % (sample,))
            self.assertTrue(sample["physics_advanced"],
                            "the negative control has to show rewound is not a synonym of physics-on, "
                            "so physics really has to have advanced  along the way: %r" % (sample,))
        self.assertEqual(self.forward["rewinds"], 0)

    def test_physics_off_answers_the_same_questions_with_false(self):
        self.assertEqual([s["frame"] for s in self.off["requests"]], [12, 8])
        for sample in self.off["requests"]:
            self.assertIn("rewound", sample)
            self.assertFalse(sample["rewound"], sample)
            self.assertFalse(sample["physics_advanced"], sample)
        self.assertEqual(sorted(self.off["requests"][0].keys()),
                         sorted(self.back["requests"][0].keys()),
                         "physics off and physics on have to give the same set of keys (a missing report is not a state)")


class CrossLayerPassesFlagsNotProseTest(unittest.TestCase):
    def test_the_real_consumers_read_the_flag_and_do_not_know_the_prose(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        self.assertEqual(len(pairs), len(CONSUMER_FILES), [rel for rel, _t in pairs])
        self.assertEqual(prose_conclusion_offenders(pairs), [])
        self.assertEqual(missing_flag_readers(pairs), [])
        for rel, text in pairs:
            self.assertGreater(len("".join(lex_lines(text)[1])), 5000,
                               "%s it read too little code, the scanner may have read the wrong file" % rel)

    def test_putting_the_prose_match_back_into_the_gui_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        self.assertEqual(prose_conclusion_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, "src/session/timeline_world.cpp",
                              "        if (!owned_stepper_->report().world_rewound) {",
                              '        bool reported = false;\n'
                              '        for (const std::string &line : owned_stepper_->report().warnings) {\n'
                              '            if (line.find("' + REWIND_PROSE + '") != std::string::npos) reported = true;\n'
                              '        }\n'
                              '        if (!reported) {')
        offenders = prose_conclusion_offenders(patched)
        self.assertTrue(any(o.startswith("src/session/timeline_world.cpp:") and REWIND_PROSE in o
                            for o in offenders),
                        "putting the prose match back into the GUI did not go red: %r" % (offenders,))

    def test_a_paraphrased_needle_is_red_too(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        patched = patch_pairs(pairs, "src/eval/eval_probe_operator.cpp",
                              "        const bool rewound = stepper_a->report().world_rewound;",
                              '        bool rewound = false;\n'
                              '        for (const std::string &line : stepper_a->report().warnings) {\n'
                              '            if (line.find("world rebuilt") != std::string::npos) rewound = true;\n'
                              '        }')
        offenders = prose_conclusion_offenders(patched)
        self.assertTrue(any(o.startswith("src/eval/eval_probe_operator.cpp:") and "warnings" in o
                            for o in offenders),
                        "the prose conclusion under a different needle was not caught (the criterion only knows that one sentence): %r" % (offenders,))


class PhysicsOffSharesTheSameInterfaceTest(unittest.TestCase):
    def test_the_concrete_stepper_is_named_only_by_its_own_two_files(self):
        rels = source_files(ROOT)
        self.assertGreaterEqual(len(rels), 150,
                                "it only scanned %d src/**/*.{cpp,h} files: the scanner missed a whole directory" % len(rels))
        for rel in IMPL_ALLOWED:
            self.assertIn(rel, rels, "%s is not in the scanned listing" % rel)
        offenders = concrete_type_offenders(load_pairs(ROOT, rels))
        self.assertEqual(offenders, [],
                         "the consumer grew another path to the concrete implementation (physics on/off no longer share one interface):\n"
                         + "\n".join(offenders))
        # 防空洞：那两个文件里必须真的出现，否则「只许它们出现」是空的。
        allowed_text = "".join(text for _rel, text in load_pairs(ROOT, IMPL_ALLOWED))
        self.assertIn(CONCRETE_TYPE, allowed_text)
        self.assertIn(IMPL_HEADER, allowed_text)

    def test_a_downcast_in_a_consumer_is_red(self):
        rels = ("src/bake/bake_operator.cpp",)
        pairs = load_pairs(ROOT, rels)
        self.assertEqual(concrete_type_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, rels[0],
                              "    NullPhysicsStepper null_stepper;",
                              "    if (auto* bullet = dynamic_cast<BulletPhysicsStepper*>(stepper); "
                              "bullet != nullptr) { (void)bullet; }\n"
                              "    NullPhysicsStepper null_stepper;")
        offenders = concrete_type_offenders(patched)
        self.assertTrue(any(o.startswith("src/bake/bake_operator.cpp:") and CONCRETE_TYPE in o
                            for o in offenders),
                        "putting the downcast back into the consumer did not go red: %r" % (offenders,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
