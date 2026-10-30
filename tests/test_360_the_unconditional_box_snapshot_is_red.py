#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10 的反证（判据这一侧把读数改坏，产品里没有为它留开关）。

四件事：

一、干净那一趟先要是绿的：同一个判词（t359.preview_problems：预览读到的 box_snapshots 必须是 0）在产品的
   原文读数上返回空 —— 所以下面那条红不是判据本身红了。
二、把同一份读数里的 box_snapshots 改成"每到一个点就建"（2），第一条必红，红里点名"判什么（box_snapshots）/
   期望什么（0）/ 实际拿到什么（2）"。
三、改的只有那一格：两份读数除 box_snapshots 之外逐格相同。
四、红落在两趟预览上：--play 那一趟与"退到起始帧"（世界重建一次）那一趟。

判不了什么：票 01 删掉了"每到一个点就建"那条注入之后，这一条判不了"用产品另一条实现跑出来的时序"，只判判词
对那一格敏感；也判不了"按需建出来的命名读数与逐点建出来的字节相同"——那句话需要两臂各跑一趟，现在只剩一趟。
"""
import json
import unittest

import test_359_the_box_snapshot_is_built_when_asked as t359

DOCTORED_SNAPSHOTS = 2


def boxes_but_one(document):
    """两份读数里除 box_snapshots 以外的全部格子。"""
    copy = json.loads(json.dumps(document))
    copy.pop("box_snapshots", None)
    return copy


class TheUnconditionalSnapshotIsRed(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.play_proc, cls.play = t359.dump("doctored-play", "--play", t359.PLAY)
        cls.rewind_proc, cls.rewind = t359.dump("doctored-rewind", "--scrub", "%d,0" % t359.TAIL_FROM)
        t359.houses(cls.play_proc, "the preview of a play")
        t359.houses(cls.rewind_proc, "the preview of a rewind to the start frame")
        cls.doctored = {}
        for tag, data in (("play", cls.play), ("rewind", cls.rewind)):
            copy = json.loads(json.dumps(data))
            copy["box_snapshots"] = DOCTORED_SNAPSHOTS
            cls.doctored[tag] = copy

    def test_the_clean_preview_is_green_first(self):
        problems = t359.preview_problems(self.play, "the clean preview of a play")
        problems += t359.preview_problems(self.rewind, "the clean preview of a rewind")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T360] A: the clean previews read box_snapshots=%r and %r and the first item is green on both"
              % (self.play.get("box_snapshots"), self.rewind.get("box_snapshots")))

    def test_the_doctored_preview_turns_the_first_item_red(self):
        for tag, label in (("play", "the doctored preview of a play"),
                           ("rewind", "the doctored preview of a rewind")):
            problems = t359.preview_problems(self.doctored[tag], label)
            self.assertTrue(problems, "the preview whose box_snapshots cell was doctored to %d stayed green: the"
                                      " first acceptance item of this ticket is not being judged"
                            % DOCTORED_SNAPSHOTS)
            joined = "\n".join(problems)
            self.assertIn("box_snapshots", joined, "the red does not name the cell it is about:\n%s" % joined)
            self.assertIn("expected 0", joined, "the red does not name what was expected:\n%s" % joined)
            self.assertIn("reads box_snapshots=%d" % DOCTORED_SNAPSHOTS, joined,
                          "the red does not name what the doctored reading carries:\n%s" % joined)
            print("[T360] %s: %s" % ("B" if tag == "play" else "C", problems[0][:240]))

    def test_the_doctoring_moves_no_other_cell(self):
        for tag, cleaned in (("play", self.play), ("rewind", self.rewind)):
            self.assertEqual(boxes_but_one(cleaned), boxes_but_one(self.doctored[tag]),
                             "the doctored %s reading differs from the clean one somewhere besides box_snapshots:"
                             " the counter-proof was meant to change that one cell" % tag)
        print("[T360] D: both doctored readings differ from the clean ones only in box_snapshots=%d"
              % DOCTORED_SNAPSHOTS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
