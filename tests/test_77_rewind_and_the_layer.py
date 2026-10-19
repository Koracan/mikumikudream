#!/usr/bin/env python3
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

import tmp_root

from physics_invariants_support import (lex_lines,
                                        load_pairs,
                                        patch_pairs,
                                        source_files,
                                        text_of,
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
SEARCH_WINDOW = 2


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
