#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 20 的反证：关掉记忆化，第一条必红；两臂交出的产物字节必须逐位相同。

产品级注入 $MMDM_PRODUCT_EVIDENCE_FORGOTTEN=1：每点名一次就把那一份产物整份重编码一次（记忆化被拿掉，
别的都不动）。产品自己在第一次用到它时打一行 [WARN] ... TEST INJECTION ...。

两臂（同一份脚本、同一份资产、只差那一个环境变量），各自跑 tests/test_349 那六条括号：

一、控制臂：六条括号的 calls 与"一个版本编码一次"一致（1 / 0 / 0 / 1 / 0，镜头轨那一条不判次数），三对
   同版本的括号逐位相同，真写前后不同 —— 同一份判据，这里是绿的。
二、注入臂：同一条判据必红，红里点名判什么（同一版本再点名）、期望 0、实际拿到 1。
三、两臂的值逐位相同：注入只拿掉"记住"，不许改"值"。每一次点名都比一次。
四、注入那一行在产品自报里：带注入跑一趟 gizmo_dump（它点名要那一份产物），它的 stderr 有那一行并点名
   这个环境变量；不带注入的那一趟没有。同一趟在盘上写下的报告里，两个臂交出的产物字节数与 sha256 逐位
   相同（注入只改"编码几次"，不改"编出来是什么"）。

判不了什么

- 不判编码一份产物用了多久（注入拿掉的是"记住"，省下的钱要 bench 去记）。
- 不判"记忆化之后算法没变"：这一条只证明两臂的值相同；值本身的契约由既有的字节判据守着。
- 不判窗口那一路（这一族都在无窗口宿主上跑）。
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
import test_349_the_product_evidence_is_encoded_once_per_version as once  # noqa: E402

#: 反证：一份模型的产物证据不再按版本记住（把这一票的改动退回去）。
INJECTION = "MMDM_PRODUCT_EVIDENCE_FORGOTTEN"
TMP = tmp_root.tmp_dir("t350-the-product-memory")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WARN_PREFIX = "[WARN]"
TEST_INJECTION = "TEST INJECTION"
BYTES_CELL = "product_bytes"
SHA_CELL = "product_sha256"
DIVERGE_OP = "setkey:\u30bb\u30f3\u30bf\u30fc:6:0.5,1.5,2.5:0,0,0.0871557,0.9961947"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_ARMS = {}


def an_arm(injected):
    key = "injected" if injected else "plain"
    if key not in _ARMS:
        _ARMS[key] = once.an_arm("t350-the-product-memory-" + key, {INJECTION: "1"} if injected else None)
    return _ARMS[key]


def the_plain_arm():
    return an_arm(False)


def the_injected_arm():
    return an_arm(True)


def same_values_problems(plain, injected):
    """两臂的每一次点名都要交出同一份产物（注入只拿掉"记住"，不许改"值"）。"""
    problems = []
    if len(plain) != len(injected):
        return ["the two arms ran %d and %d brackets: they are not the same script"
                % (len(plain), len(injected))]
    for at in range(len(plain)):
        one, other = plain[at].get("value"), injected[at].get("value")
        if not isinstance(one, dict) or not isinstance(other, dict):
            problems.append("%s: one of the two arms handed over no product at all (%r / %r)"
                            % (plain[at]["label"], one, other))
            continue
        if one != other:
            problems.append("%s: the two arms handed over two different products of the same version (%s != %s):"
                            " turning the memory off must not change the value"
                            % (plain[at]["label"], json.dumps(one), json.dumps(other)))
    return problems


def dump_of(injected):
    """一趟 gizmo_dump：它点名要那一次编辑之后的产物，报告落在盘上，stderr 是产品自己那一份。"""
    path = os.path.join(TMP, "dump-%s.json" % ("injected" if injected else "plain"))
    os.makedirs(TMP, exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    for name in once.INJECTIONS:
        env.pop(name, None)
    if injected:
        env[INJECTION] = "1"
    proc = subprocess.run([CLI, "gizmo_dump", "--output", path, "--model", ground_truth.require_miku(),
                           "--motion", ground_truth.require_lamb(), "--frame", "6", "--op", DIVERGE_OP],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    document = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    if proc.returncode != 0 or document is None:
        raise AssertionError("the gizmo dump did not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    products = []
    for result in document.get("results") or []:
        edit = result.get("edit") or {}
        if edit.get("wrote_edit"):
            products.append({BYTES_CELL: edit.get(BYTES_CELL), SHA_CELL: edit.get(SHA_CELL)})
    return {"stderr": proc.stderr or "", "log": list(document.get("log") or []),
            "products": products, "path": path}


_DUMPS = {}


def the_dump(injected):
    if injected not in _DUMPS:
        _DUMPS[injected] = dump_of(injected)
    return _DUMPS[injected]


class TheMemoryIsTheOnlyDifferenceTest(unittest.TestCase):
    """一、二、三：同一份判据，控制臂绿、注入臂红；两臂的值逐位相同。"""

    def test_the_control_arm_holds_one_encode_per_version(self):
        problems = once.once_per_version_problems(the_plain_arm())
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T350] A: the control arm's calls %r"
              % ([record["calls"] for record in the_plain_arm()],))

    def test_the_injection_takes_the_memory_away_and_that_criterion_goes_red(self):
        self.assertEqual(once.once_per_version_problems(the_plain_arm()), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        injected = the_injected_arm()
        red = once.once_per_version_problems(injected)
        self.assertTrue(red, "with the memory switched off, a second naming of one version encodes the product"
                            " again and the criterion is still judged as remembering it")
        self.assertIn(injected[1]["label"], " | ".join(red),
                      "when it goes red it has to name the bracket it judged: %s" % red)
        self.assertIn("expected 0", " | ".join(red),
                      "when it goes red it has to say how many it expected: %s" % red)
        self.assertIn("got 1", " | ".join(red),
                      "when it goes red it has to say what it got: %s" % red)
        print("[T350] B: injected calls %r -> %s"
              % ([record["calls"] for record in injected], red[0][:260]))

    def test_the_two_arms_hand_over_the_same_bytes(self):
        problems = same_values_problems(the_plain_arm(), the_injected_arm())
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T350] C: plain %r / injected %r"
              % ([(record["value"] or {}).get(SHA_CELL, "")[:16] for record in the_plain_arm()],
                 [(record["value"] or {}).get(SHA_CELL, "")[:16] for record in the_injected_arm()]))


class TheProductSaysTheInjectionIsOnTest(unittest.TestCase):
    """四：注入那一行在产品自报里；同一趟 dump 在盘上的产物两臂逐位相同。"""

    def test_the_injection_line_is_the_product_s_own(self):
        injected = the_dump(True)
        plain = the_dump(False)
        said = [line for line in plain["log"] + injected["log"] + injected["stderr"].splitlines()
                if WARN_PREFIX in line and TEST_INJECTION in line]
        said_in_injected = [line for line in injected["log"] + injected["stderr"].splitlines()
                            if WARN_PREFIX in line and TEST_INJECTION in line]
        self.assertTrue(said_in_injected,
                        "the injected run names no [WARN] ... TEST INJECTION line at all (stderr %r, log %r)"
                        % (fold(injected["stderr"]), injected["log"][-3:]))
        self.assertIn(INJECTION, "\n".join(said),
                      "the injected run's warning does not name %s, so the two arms are not one difference: %s"
                      % (INJECTION, fold("\n".join(said))))
        self.assertNotIn(INJECTION, "\n".join(plain["stderr"].splitlines() + plain["log"]),
                         "the run without the injection names %s too, so the two arms are not one difference"
                         % INJECTION)
        print("[T350] D: %s" % said[0][:260])

    def test_the_dump_writes_the_same_product_in_both_arms(self):
        plain = the_dump(False)
        injected = the_dump(True)
        self.assertTrue(plain["products"], "the dump wrote no product at all: %s" % json.dumps(plain["products"]))
        problems = []
        if len(plain["products"]) != len(injected["products"]):
            problems.append("the two arms wrote %d and %d products: they are not the same run"
                            % (len(plain["products"]), len(injected["products"])))
        for at in range(min(len(plain["products"]), len(injected["products"]))):
            one, other = plain["products"][at], injected["products"][at]
            if not one.get(SHA_CELL) or not one.get(BYTES_CELL):
                problems.append("product %d of the plain arm is empty (%s): the criterion would spin on nothing"
                                % (at, json.dumps(one)))
            if one != other:
                problems.append("product %d of the same edit is %s with the memory and %s without it"
                                % (at, json.dumps(one), json.dumps(other)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T350] E: the dump's product %s bytes sha256=%s (both arms)"
              % (plain["products"][0][BYTES_CELL], str(plain["products"][0][SHA_CELL])[:16]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
