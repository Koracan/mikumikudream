#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19 的反证：关掉记忆化，第一条必红；两臂交出的摘要值必须逐位相同。

产品级注入 $MMDM_EDIT_DIGEST_FORGOTTEN=1：每点名一次就把编辑数据整份重算一次（记忆化被拿掉，别的都不动）。
产品自己在第一次用到它时打一行 [WARN] ... TEST INJECTION ...。

两臂（同一份脚本、同一份资产、只差那一个环境变量），各自跑 tests/test_341 那五条括号：

一、控制臂：五条括号的 calls 与"一个版本算一次"一致（1 / 0 / 0 / 1 / 0），两对同版本的括号逐位相同，
   编辑前后值不同 —— 同一份判据，这里是绿的。
二、注入臂：同一条判据必红，红里点名判什么（同一版本再点名）、期望 0、实际拿到 1。
三、两臂的值逐位相同：注入只拿掉"记住"，不许改"值"。第一次点名那一份、编辑之后那一份，两臂各比一次。
四、注入那一行在产品自报里：带注入跑一趟 timeline_dump，它的 stderr 有那一行并点名这个环境变量；
   不带注入的那一趟没有。同一趟 dump 交出的 edit_before_sha256 与控制臂第一次点名那一份逐位相同
   （值跨前端、跨注入都还是那一份）。

判不了什么

- 不判算一份摘要用了多久（注入拿掉的是"记住"，省下的钱要 bench 去记）。
- 不判"记忆化之后算法没变"：这一条只证明两臂的值相同，值本身的契约由 test_121 与既有的字节判据守着。
- 不判窗口那一路（这一族都在无窗口宿主上跑；窗口那一路的消费者是 test_121）。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                        # noqa: E402
import tmp_root                                            # noqa: E402
import test_341_the_edit_digest_is_computed_once_per_version as once  # noqa: E402

#: 反证：编辑数据的摘要不再按版本记住（把这一票的改动退回去）。
INJECTION = "MMDM_EDIT_DIGEST_FORGOTTEN"
TMP = tmp_root.tmp_dir("t343-the-digest-memory")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WARN_PREFIX = "[WARN]"
TEST_INJECTION = "TEST INJECTION"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_ARMS = {}


def an_arm(injected):
    key = "injected" if injected else "plain"
    if key not in _ARMS:
        _ARMS[key] = once.an_arm("t343-the-digest-memory-" + key, {INJECTION: "1"} if injected else None)
    return _ARMS[key]


def the_plain_arm():
    return an_arm(False)


def the_injected_arm():
    return an_arm(True)


def same_values_problems(plain, injected):
    """两臂的每一次点名都要交出同一份值（注入只拿掉"记住"，不许改"值"）。"""
    problems = []
    if len(plain) != len(injected):
        return ["the two arms ran %d and %d brackets: they are not the same script"
                % (len(plain), len(injected))]
    for at in range(len(plain)):
        one, other = plain[at].get("value"), injected[at].get("value")
        if not isinstance(one, str) or not isinstance(other, str):
            problems.append("%s: one of the two arms handed over no digest at all (%r / %r)"
                            % (plain[at]["label"], one, other))
            continue
        if one != other:
            problems.append("%s: the two arms handed over two different digests of the same version (%s != %s):"
                            " turning the memory off must not change the value" % (plain[at]["label"], one, other))
    return problems


def dump_of(injected):
    """一趟 timeline_dump：它的 log/stderr 与它自己交出的 edit_before_sha256。"""
    path = os.path.join(TMP, "dump-%s.json" % ("injected" if injected else "plain"))
    os.makedirs(TMP, exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    for name in once.INJECTIONS:
        env.pop(name, None)
    if injected:
        env[INJECTION] = "1"
    proc = subprocess.run([CLI, "timeline_dump", "--output", path,
                           "--model", ground_truth.require_miku(), "--motion", ground_truth.require_lamb()],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the timeline dump did not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return {"stderr": proc.stderr or "", "log": list(data.get("log") or []),
            "value": data.get("edit_before_sha256"), "path": path}


_DUMPS = {}


def the_dump(injected):
    if injected not in _DUMPS:
        _DUMPS[injected] = dump_of(injected)
    return _DUMPS[injected]


class TheMemoryIsTheOnlyDifferenceTest(unittest.TestCase):
    """一、二、三：同一份判据，控制臂绿、注入臂红；两臂的值逐位相同。"""

    def test_the_control_arm_holds_one_computation_per_version(self):
        problems = once.once_per_version_problems(the_plain_arm())
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T343] A: the control arm's calls %r"
              % ([record["calls"] for record in the_plain_arm()],))

    def test_the_injection_takes_the_memory_away_and_that_criterion_goes_red(self):
        self.assertEqual(once.once_per_version_problems(the_plain_arm()), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        injected = the_injected_arm()
        red = once.once_per_version_problems(injected)
        self.assertTrue(red, "with the memory switched off, a second naming of one version computes the digest"
                            " again and the criterion is still judged as remembering it")
        self.assertIn(injected[1]["label"], " | ".join(red),
                      "when it goes red it has to name the bracket it judged: %s" % red)
        self.assertIn("expected 0", " | ".join(red),
                      "when it goes red it has to say how many it expected: %s" % red)
        self.assertIn("got 1", " | ".join(red),
                      "when it goes red it has to say what it got: %s" % red)
        print("[T343] B: injected calls %r -> %s"
              % ([record["calls"] for record in injected], red[0][:260]))

    def test_the_two_arms_hand_over_the_same_digests(self):
        problems = same_values_problems(the_plain_arm(), the_injected_arm())
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T343] C: plain %r / injected %r"
              % ([str(record["value"])[:16] for record in the_plain_arm()],
                 [str(record["value"])[:16] for record in the_injected_arm()]))


class TheProductSaysTheInjectionIsOnTest(unittest.TestCase):
    """四：注入那一行在产品自报里；同一趟 dump 的值与控制臂那一份逐位相同。"""

    def test_the_injection_line_is_the_product_s_own(self):
        injected = the_dump(True)
        plain = the_dump(False)
        said = [line for line in injected["log"] + injected["stderr"].splitlines()
                if WARN_PREFIX in line and TEST_INJECTION in line]
        self.assertTrue(said, "the injected run names no [WARN] ... TEST INJECTION line at all (stderr %r, log %r)"
                        % (fold(injected["stderr"]), injected["log"][-3:]))
        self.assertIn(INJECTION, "\n".join(said),
                      "the injected run's warning does not name %s, so the two arms are not one difference: %s"
                      % (INJECTION, fold("\n".join(said))))
        self.assertNotIn(INJECTION, "\n".join(plain["stderr"].splitlines() + plain["log"]),
                         "the run without the injection names %s too, so the two arms are not one difference"
                         % INJECTION)
        print("[T343] D: %s" % said[0][:260])

    def test_the_dump_hands_over_the_value_the_session_remembered(self):
        plain = the_dump(False)
        injected = the_dump(True)
        self.assertRegex(str(plain["value"]), "^[0-9a-f]{64}$")
        self.assertEqual(plain["value"], injected["value"],
                         "the dump of an edit data that nothing edited handed over two different digests with"
                         " and without the memory (%r / %r)" % (plain["value"], injected["value"]))
        self.assertEqual(plain["value"], the_plain_arm()[0]["value"],
                         "the dump's own digest of the edit data is not the value the session handed over for"
                         " the same bytes (%r / %r)" % (plain["value"], the_plain_arm()[0]["value"]))
        print("[T343] E: the dump's edit_before_sha256 = %s (both arms, and the session's own first naming)"
              % str(plain["value"])[:16])


if __name__ == "__main__":
    unittest.main(verbosity=2)
