#!/usr/bin/env python3
"""票 05 的产物级守门判据：交付的 build/mmdm.exe 的字节里不许出现 "TEST INJECTION" 这句自称。

拦的是哪件真事：产品在自己身上留下"这一跑是测试注入"这句话。判据靠它反认出一条反证臂，交付出去
就成了产品对自己的假陈述 —— 用户手里那份 exe 说自己的运行是测试。

产品换一种同样正确的写法它为什么仍绿：它判的是产物里没有这一句自称（14 个字节），不判旋钮叫什么、
不判哪一行、不判措辞长什么样。改名、改写、换一处措辞，只要不再自称测试注入就绿（C 臂就是这句话）。

反证只能从外面伪造，产品里没有为它留任何开关：把这句话塞进一份副本 exe（盘上的字节），同一把尺子
必红并点名偏移量；B 臂塞进去，C 臂在同一个偏移塞一段同样合法的措辞，仍绿。

判不了什么：只判票面点名的 build/mmdm.exe，窗口程序那个 exe 不在这条射程里；也不判"产品里没有为判据
存在的分支" —— 那条由各票的删/留表守，这里只是最后一道粗糙的边界。
"""
import os
import re
import unittest

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ARTIFACT = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t379-the-artifact-claim")

CLAIM = b"TEST INJECTION"
ALLOWED = b"this export reads its own progress (a simulation of an outside world, not a normal path)"
WINDOW = 64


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


def missing_reason():
    candidates = (("MMDM_EXE", os.environ.get("MMDM_EXE")),
                  ("build/mmdm.exe (the default)", os.path.join(ROOT, "build", "mmdm.exe")))
    lines = ["%s is not there: this criterion judges the bytes of the delivered artifact and no other evidence"
             % ARTIFACT, "looked for, in this order:"]
    for name, path in candidates:
        if not path:
            lines.append("  %s = <unset>" % name)
        else:
            lines.append("  %s = %s: %s" % (name, path, "exists" if os.path.isfile(path) else "absent"))
    lines.append("build it with: mise run build")
    return "\n".join(lines)


def artifact_bytes():
    if not os.path.isfile(ARTIFACT):
        raise unittest.SkipTest(missing_reason())
    with open(ARTIFACT, "rb") as handle:
        return handle.read()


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


class TheDeliveredArtifactTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifact = artifact_bytes()
        print("[T379] the artifact under judgement: %s (%d bytes)" % (ARTIFACT, len(cls.artifact)))

    def test_the_delivered_artifact_carries_no_test_claim(self):
        problems = claim_problems(self.artifact, "the delivered artifact %s" % ARTIFACT)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T379] A: %d bytes of %s, not one of them says %r"
              % (len(self.artifact), os.path.basename(ARTIFACT), CLAIM.decode("ascii")))


class TheCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifact = artifact_bytes()
        cls.at = max(1, len(cls.artifact) // 2)
        cls.claimed_path, cls.claimed, cls.claimed_offsets = spliced_readings(
            cls.artifact, CLAIM, cls.at, "claim")
        cls.allowed_path, cls.allowed, cls.allowed_offsets = spliced_readings(
            cls.artifact, ALLOWED, cls.at, "allowed")

    def test_a_spliced_claim_turns_the_rule_red_and_names_the_offset(self):
        problems = claim_problems(self.claimed, "the doctored copy %s" % os.path.basename(self.claimed_path))
        self.assertTrue(problems, "a copy of the artifact with %r spliced in at offset %d stayed green: the rule"
                                  " does not read the bytes it says it reads" % (CLAIM, self.at))
        joined = "\n".join(problems)
        self.assertIn("offset %d:" % self.at, joined,
                      "the red does not name the offset the claim sits at:\n%s" % joined)
        self.assertEqual(self.claimed_offsets,
                         sorted(shifted(offsets_of(self.artifact), self.at, CLAIM) + [self.at]),
                         "the doctored copy does not carry the claim exactly once more, and at the offset the"
                         " splice names (%d); the artifact's own hits are at %r"
                         % (self.at, offsets_of(self.artifact)))
        print("[T379] B: %s -> %s" % (os.path.basename(self.claimed_path), problems[0][:240]))

    def test_the_same_offset_carrying_another_wording_stays_green(self):
        self.assertEqual(self.allowed_offsets, shifted(offsets_of(self.artifact), self.at, ALLOWED),
                         "a copy whose offset %d carries an allowed wording changed the verdict: the rule judges"
                         " more than the claim %r, so a product written another correct way would go red"
                         % (self.at, CLAIM))
        self.assertEqual(self.allowed[:self.at], self.artifact[:self.at])
        self.assertEqual(self.allowed[self.at + len(ALLOWED):], self.artifact[self.at:])
        print("[T379] C: the same offset %d carrying %r adds no hit (%d hit(s) before, %d after)"
              % (self.at, ALLOWED[:32].decode("ascii"), len(offsets_of(self.artifact)),
                 len(self.allowed_offsets)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
