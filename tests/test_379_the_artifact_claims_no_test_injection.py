#!/usr/bin/env python3
"""票 05 的产物级守门判据：交付的两份产物（build/mmdm.exe 与 build/mmdm_gui.exe）的字节里都不许出现
"TEST INJECTION" 这句自称（14 个字节）。

拦的是哪件真事：产品在自己身上留下"这一跑是测试注入"这句话。判据靠它反认出一条反证臂，交付出去
就成了产品对自己的假陈述 —— 用户手里那份 exe 说自己的运行是测试。喊得出这句话的只能是产品的字节，
所以 A 臂读产物、不读源码文本：票 07 就是这么被 grep 骗过一次 —— 一句自报被拆成 "(this is a TEST" +
" INJECTION, not a normal path)" 两段字面量，源码里那 14 个连续字节零命中，产物里那三处却一个不少。
零命中这条验收的唯一权威读数就是这里。

产品换一种同样正确的写法它为什么仍绿：它判的是产物里没有这一句自称（14 个字节），不判旋钮叫什么、
不判哪一行、不判措辞长什么样。改名、改写、换一处措辞，只要不再自称测试注入就绿（C 臂就是这句话）。

反证只能从外面伪造，产品里没有为它留任何开关：把这句话塞进一份副本 exe（盘上的字节），同一把尺子
必红并点名文件与偏移量；B 臂塞进去，C 臂在同一个偏移塞一段同样合法的措辞，仍绿。两份产物各判一次，
因为它们是两条编译路径（mmdm.exe 不链接 Qt，窗口那一份把界面层与它自己的自检一起链进去），一处干净
不证明另一处干净。

判不了什么：也不判"产品里没有为判据存在的分支" —— 那条由各票的删/留表守，这里只是最后一道粗糙的边界。
"""
import os
import re
import unittest

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = tmp_root.tmp_dir("t379-the-artifact-claim")

CLAIM = b"TEST INJECTION"
ALLOWED = b"this export reads its own progress (a simulation of an outside world, not a normal path)"
WINDOW = 64


def artifact_paths():
    """交付的那一对产物住在同一个构建目录里：$MMDM_EXE 指到哪里，另一份就是它的兄弟。"""
    explicit = os.environ.get("MMDM_EXE")
    base = os.path.dirname(os.path.abspath(explicit)) if explicit else os.path.join(ROOT, "build")
    return [os.path.join(base, "mmdm.exe"), os.path.join(base, "mmdm_gui.exe")]


def offsets_of(data, claim=CLAIM):
    return [match.start() for match in re.finditer(re.escape(claim), data)]


def claim_problems(data, label):
    found = offsets_of(data)
    if not found:
        return []
    segments = []
    for offset in found:
        start = max(0, offset - WINDOW)
        segments.append("offset %d: %r" % (offset, data[start:offset + len(CLAIM) + WINDOW]))
    return ["%s is %d byte(s) long and carries %r %d time(s): %s"
            % (label, len(data), CLAIM.decode("ascii"), len(found), "; ".join(segments))]


def missing_reason(path):
    explicit = os.environ.get("MMDM_EXE")
    lines = ["%s is not there: this criterion judges the bytes of the delivered artifact and no other evidence"
             % path,
             "the pair under judgement is: %s" % ", ".join(artifact_paths()),
             "  $MMDM_EXE = %s" % (explicit if explicit else "<unset>: the tree's own build/ is used"),
             "build it with: mise run build"]
    return "\n".join(lines)


def artifact_bytes(path):
    if not os.path.isfile(path):
        raise unittest.SkipTest(missing_reason(path))
    with open(path, "rb") as handle:
        return handle.read()


def artifacts():
    return [(path, artifact_bytes(path)) for path in artifact_paths()]


def a_copy_with(data, splice, at, tag):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "mmdm-%s-at-%d.exe" % (tag, at))
    with open(path, "wb") as handle:
        handle.write(data[:at] + splice + data[at:])
    return path


def shifted(original, at, splice):
    return sorted(hit + len(splice) if hit >= at else hit for hit in original)


def spliced_readings(data, splice, at, tag):
    path = a_copy_with(data, splice, at, tag)
    with open(path, "rb") as handle:
        copy = handle.read()
    return path, copy, offsets_of(copy)


class TheDeliveredArtifactsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifacts = artifacts()
        for path, data in cls.artifacts:
            print("[T379] the artifact under judgement: %s (%d bytes)" % (path, len(data)))

    def test_neither_delivered_artifact_carries_the_test_claim(self):
        problems = []
        for path, data in self.artifacts:
            problems += claim_problems(data, "the delivered artifact %s" % path)
        self.assertEqual(problems, [], "\n".join(problems))
        for path, data in self.artifacts:
            print("[T379] A: %d bytes of %s, not one of them says %r"
                  % (len(data), path, CLAIM.decode("ascii")))


class TheCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifacts = artifacts()

    def each_artifact(self):
        for path, data in self.artifacts:
            at = max(1, len(data) // 2)
            claimed_path, claimed, claimed_offsets = spliced_readings(data, CLAIM, at, "claim")
            allowed_path, allowed, allowed_offsets = spliced_readings(data, ALLOWED, at, "allowed")
            yield (path, data, at, claimed_path, claimed, claimed_offsets,
                   allowed_path, allowed, allowed_offsets)

    def test_a_spliced_claim_turns_the_rule_red_and_names_file_and_offset(self):
        for (path, data, at, claimed_path, claimed, claimed_offsets,
             _allowed_path, _allowed, _allowed_offsets) in self.each_artifact():
            with self.subTest(artifact=os.path.basename(path)):
                problems = claim_problems(claimed, "the doctored copy %s" % os.path.basename(claimed_path))
                self.assertTrue(problems, "a copy of %s with %r spliced in at offset %d stayed green: the rule"
                                          " does not read the bytes it says it reads" % (path, CLAIM, at))
                joined = "\n".join(problems)
                self.assertIn("offset %d:" % at, joined,
                              "the red does not name the offset the claim sits at:\n%s" % joined)
                self.assertIn("the doctored copy", joined, "the red does not name the file it read:\n%s" % joined)
                self.assertEqual(claimed_offsets,
                                 sorted(shifted(offsets_of(data), at, CLAIM) + [at]),
                                 "the doctored copy of %s does not carry the claim exactly once more, and at the"
                                 " offset the splice names (%d); the artifact's own hits are at %r"
                                 % (path, at, offsets_of(data)))
                print("[T379] B: %s (%d bytes) -> %s"
                      % (os.path.basename(claimed_path), len(claimed), problems[0][:240]))

    def test_the_same_offset_carrying_another_wording_stays_green(self):
        for (path, data, at, _claimed_path, _claimed, _claimed_offsets,
             allowed_path, allowed, allowed_offsets) in self.each_artifact():
            with self.subTest(artifact=os.path.basename(path)):
                self.assertEqual(allowed_offsets, shifted(offsets_of(data), at, ALLOWED),
                                 "a copy of %s whose offset %d carries an allowed wording changed the verdict: the"
                                 " rule judges more than the claim %r, so a product written another correct way"
                                 " would go red" % (path, at, CLAIM))
                self.assertEqual(allowed[:at], data[:at])
                self.assertEqual(allowed[at + len(ALLOWED):], data[at:])
                print("[T379] C: %s, the same offset %d carrying %r adds no hit (%d hit(s) before, %d after)"
                      % (os.path.basename(allowed_path), at, ALLOWED[:32].decode("ascii"),
                         len(offsets_of(data)), len(allowed_offsets)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
