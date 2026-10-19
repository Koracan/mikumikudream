#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import text_of  # noqa: E402

from physics_invariants_support import TMP, cli_exe  # noqa: E402

# clamp 场景里最长的一条审计正文今天 739 字符（旧写法是 768 的栈缓冲，只剩 29 字符余量）。
LONG_AUDIT_MIN = 700
LONG_AUDIT_SCENE = "clamp"
LONG_AUDIT_FRAMES = 240



def body_problems(index, body):
    """一条审计正文有没有收住：它自己带的那几对括号要成对。

    每一条正文都带一句括起来的解释（"(it still collides and can push other bodies)"），被一把固定的刀
    截断时留下的那半截少一个右括号。这条只看产品自己写在 --output 里的那几个字节，不看它是由哪种缓冲
    拼出来的。
    """
    problems = []
    where = "the audit body #%d (%d chars)" % (index, len(body))
    if body.count("(") != body.count(")"):
        problems.append("%s: %d left parenthesis/parentheses and %d right one(s): a tail was cut off"
                        % (where, body.count("("), body.count(")")))
    return problems


def incomplete_bodies(texts):
    problems = []
    for index, body in enumerate(texts):
        problems.extend(body_problems(index, body))
    return problems


def audit_texts(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--synthetic", LONG_AUDIT_SCENE,
                           "--frames", str(LONG_AUDIT_FRAMES), "--bones", "0", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    texts = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        for key in ("warnings", "extreme_values"):
            texts.extend(data.get(key) or [])
    return proc, texts


class AuditTextIsNotTruncatedTest(unittest.TestCase):
    """这条判的是产品自己写出来的那几条审计正文：它们要整条出来，不能少一截尾巴。

    原来它还读 src/physics 下三份文件的文本（找 "char buffer[N]" 声明、并要求旁边没有 snprintf 写入）。
    那是读源码（ADR-0045），换形后判不了什么：正文是走进了定长栈数组还是 std::string，只有源码看得出；
    换来的这条判的是同一件事的后果——正文真的被截断时它红并点名是第几条、差几个右括号。刀落在一个恰好
    括号成对的位置上时这条判不出来（那时只剩上面那条「最长的一条至少 700 字符」的下界）。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.texts = audit_texts("audit-texts")
        if cls.proc.returncode != 0 or not cls.texts:
            raise AssertionError("the clamp scenario produced no audit body:\n%s\n%s"
                                 % (text_of(cls.proc), cls.proc.stderr))

    def test_the_longest_audit_body_comes_out_whole(self):
        longest = max(len(item) for item in self.texts)
        print("[T77] clamp scenario audit body: %d entries, longest %d chars (the lower bound of this criterion is %d)"
              % (len(self.texts), longest, LONG_AUDIT_MIN))
        self.assertGreaterEqual(longest, LONG_AUDIT_MIN,
                                "the longest audit body is only %d chars（下界 %d）：the body was cut by a fixed cap "
                                "（旧写法的上限是 768；after the cut a reader cannot see that half a sentence is missing）"
                                % (longest, LONG_AUDIT_MIN))

    def test_every_audit_body_closes_its_parentheses_and_its_sentence(self):
        problems = incomplete_bodies(self.texts)
        self.assertEqual(problems, [], "these audit bodies came out cut:\n" + "\n".join(problems))

    def test_a_body_cut_by_a_fixed_cap_is_red_and_names_it(self):
        self.assertEqual(incomplete_bodies(self.texts), [],
                         "the control arm (the product's own bodies) is already red: this criterion has no discriminating power")
        victim = max(self.texts, key=len)
        cut = victim[:LONG_AUDIT_MIN]
        self.assertNotEqual(cut, victim, "the longest body is not longer than the cap this counter-evidence applies")
        problems = incomplete_bodies([cut])
        self.assertTrue(problems, "a body cut at %d chars stayed green (it was not noticed as truncated)" % LONG_AUDIT_MIN)
        self.assertIn("audit body #0", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
