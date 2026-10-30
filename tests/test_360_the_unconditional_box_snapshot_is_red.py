#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10 的反证：把盒快照退回"每到一个点就建"（产品级注入 $MMDM_PHYSICS_EAGER_BOX_SNAPSHOT=1），第一条必红。

四件事同时成立才算这一臂成立：

一、注入臂上 test_359 第一条用的那同一个判词（preview_problems：预览读到的 box_snapshots 必须是 0）必须红，
   并且红里点名"判什么（box_snapshots）/ 期望什么（0）/ 实际拿到什么（那一格读到的数）"。
二、两臂的命名读数逐字相同：探针那两行"start pose feasibility"是产品的原始字节，bake 的 manifest 整份字节
   也相同（这个注入只改"什么时候建"，不改"建出来是什么"）。
三、两臂的帧字节（刚体行与骨行）、步数与焊在探针 JSON 里的 frames 长度逐位相同。
四、产品自己说出这是注入：注入臂的 stdout 里有一行 [WARN] 点名 MMDM_PHYSICS_EAGER_BOX_SNAPSHOT 且写着
   TEST INJECTION，干净臂那一行一个字也没有。

期望值从哪来：红的期望值来自产品自己的规则（预览不点名，所以是 0），实际值来自同一份产品在注入臂上读到的
数；两臂相同的三样都是同一趟跑出来的两份字节，不是两次恰好一样的跑。
判不了什么：不判"注入确实让每一个点都建了"以外的时序；也不判别的资产上的值（那一半在 test_359）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_359_the_box_snapshot_is_built_when_asked as t359  # noqa: E402

EAGER_ENV = t359.EAGER_ENV
PLAY = t359.PLAY
TAIL_FROM = t359.TAIL_FROM


class TheUnconditionalSnapshotIsRed(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.clean_play_proc, cls.clean_play = t359.dump("injected-play-clean", "--play", PLAY)
        cls.eager_play_proc, cls.eager_play = t359.dump("injected-play", "--play", PLAY, eager=True)
        cls.clean_rewind_proc, cls.clean_rewind = t359.dump("injected-rewind-clean", "--scrub", "%d,0" % TAIL_FROM)
        cls.eager_rewind_proc, cls.eager_rewind = t359.dump("injected-rewind", "--scrub", "%d,0" % TAIL_FROM,
                                                            eager=True)
        cls.clean_probe_proc, cls.clean_probe = t359.probe("injected-probe-clean", t359.FRAMES)
        cls.eager_probe_proc, cls.eager_probe = t359.probe("injected-probe", t359.FRAMES, eager=True)
        for label, proc in (("the clean preview", cls.clean_play_proc),
                            ("the injected preview", cls.eager_play_proc),
                            ("the clean rewind preview", cls.clean_rewind_proc),
                            ("the injected rewind preview", cls.eager_rewind_proc),
                            ("the clean probe", cls.clean_probe_proc), ("the injected probe", cls.eager_probe_proc)):
            t359.houses(proc, label)

    def test_the_injected_preview_turns_the_first_item_red(self):
        for eager, label in ((self.eager_play, "the injected preview of a play"),
                             (self.eager_rewind, "the injected preview of a rewind")):
            problems = t359.preview_problems(eager, label)
            self.assertTrue(problems, "the preview with the snapshot built unconditionally stayed green: the first"
                                      " acceptance item of this ticket is not being judged\n%s"
                            % (self.eager_play_proc.stdout if "play" in label else self.eager_rewind_proc.stdout))
            joined = "\n".join(problems)
            self.assertIn("box_snapshots", joined, "the red does not name the cell it is about:\n%s" % joined)
            self.assertIn("expected 0", joined, "the red does not name what was expected:\n%s" % joined)
            print("[T360] A: %s is red on the cell it froze: %s" % (label, problems[0][:240]))

    def test_the_injection_moves_no_named_reading_and_no_frame_byte(self):
        self.assertEqual(t359.named_lines(self.clean_probe_proc.stdout),
                         t359.named_lines(self.eager_probe_proc.stdout),
                         "the named feasibility lines differ between the two arms:\n%s\n---\n%s"
                         % (self.clean_probe_proc.stdout, self.eager_probe_proc.stdout))
        self.assertEqual(t359.frame_bytes(self.clean_probe), t359.frame_bytes(self.eager_probe),
                         "the two arms read different rigid body rows or bone rows: the injection is about when a"
                         " snapshot is built, not about what the world did")
        self.assertEqual(self.clean_probe.get("run"), self.eager_probe.get("run"),
                         "the two arms read a different 'run' block (%r vs %r): the physics advance must be the same"
                         % (self.clean_probe.get("run"), self.eager_probe.get("run")))
        clean_builds = self.clean_probe.get("box_builds") or {}
        eager_builds = self.eager_probe.get("box_builds") or {}
        self.assertEqual(clean_builds, eager_builds,
                         "the two arms read different box_builds (%r vs %r): both runs are asked for the reading, so"
                         " both build two snapshots out of one geometry" % (clean_builds, eager_builds))
        print("[T360] B: %d named line(s), the run block and the frame bytes are the same in the two arms;"
              " box_builds=%r in both" % (len(t359.named_lines(self.clean_probe_proc.stdout)), clean_builds))

    def test_the_injection_says_out_loud_that_it_is_one(self):
        injected = self.eager_probe_proc.stdout or ""
        clean = self.clean_probe_proc.stdout or ""
        self.assertIn(EAGER_ENV, injected, "the injected arm's stdout does not name %s:\n%s" % (EAGER_ENV, injected))
        self.assertIn("TEST INJECTION", injected,
                      "the injected arm's stdout does not say TEST INJECTION:\n%s" % injected)
        self.assertNotIn(EAGER_ENV, clean, "the clean arm's stdout names the injection switch:\n%s" % clean)
        self.assertNotIn("TEST INJECTION", clean, "the clean arm's stdout says TEST INJECTION:\n%s" % clean)
        print("[T360] C: the injected arm names %s and says TEST INJECTION; the clean arm says neither" % EAGER_ENV)


if __name__ == "__main__":
    unittest.main(verbosity=2)
