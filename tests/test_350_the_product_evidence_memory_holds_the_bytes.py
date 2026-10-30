#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 20 的反证：同一份编辑交出的产物一份值；改过那一格的读数必红。

一条前门跑两趟：命令行那一趟 gizmo_dump 点名要"那一次编辑之后的产物"（--op setkey），它的报告在盘上
写下那一份产物的字节数与 sha256。

判什么

一、两趟交出的是同一份产物（逐位相同），并且它不是空的（字节数 > 0、sha256 是 64 位十六进制）。
二、反证（改答案里的值）：把第二趟报告里那一份产物的 sha256 改掉一个字符，同一条判据必红并点名第几份产物。

判不了什么

- 不判编码一份产物用了多久（省下的钱要 bench 去记）。
- 不判"记忆化之后算法没变"：值的契约由既有的字节判据守着。
- 不判窗口那一路（这一族都在命令行上跑）。
"""
import json
import os
import re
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

TMP = tmp_root.tmp_dir("t350-the-product-memory")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BYTES_CELL = "product_bytes"
SHA_CELL = "product_sha256"
DIVERGE_OP = "setkey:\u30bb\u30f3\u30bf\u30fc:6:0.5,1.5,2.5:0,0,0.0871557,0.9961947"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def dump_of(name):
    """一趟 gizmo_dump：它点名要那一次编辑之后的产物，报告落在盘上。"""
    path = os.path.join(TMP, "dump-%s.json" % name)
    os.makedirs(TMP, exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    for one in once.INJECTIONS:
        env.pop(one, None)
    proc = subprocess.run([CLI, "gizmo_dump", "--output", path, "--model", ground_truth.require_miku(),
                           "--motion", ground_truth.require_lamb(), "--frame", "6", "--op", DIVERGE_OP],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    document = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    if proc.returncode != 0 or document is None:
        raise AssertionError("the gizmo dump %r did not run (rc=%d): %s"
                             % (name, proc.returncode, fold(proc.stdout + proc.stderr)))
    products = []
    for result in document.get("results") or []:
        edit = result.get("edit") or {}
        if edit.get("wrote_edit"):
            products.append({BYTES_CELL: edit.get(BYTES_CELL), SHA_CELL: edit.get(SHA_CELL)})
    return {"document": document, "products": products, "path": path}


_DUMPS = {}


def a_dump(name):
    if name not in _DUMPS:
        _DUMPS[name] = dump_of(name)
    return _DUMPS[name]


def product_problems(first, second):
    """两趟交出的产物必须逐位相同，而且它不是空的：它判的是"一份产物一份值"。"""
    problems = []
    left, right = first.get("products") or [], second.get("products") or []
    if not left or not right:
        return ["one of the two runs wrote no product at all (%r / %r): there is nothing to compare"
                % (left, right)]
    if len(left) != len(right):
        return ["the two runs wrote %d and %d products: they are not the same run" % (len(left), len(right))]
    for at in range(len(left)):
        one, other = left[at], right[at]
        for where, product in (("the first run", one), ("the second run", other)):
            if not isinstance(product.get(BYTES_CELL), int) or product.get(BYTES_CELL) <= 0:
                problems.append("%s: product %d is %r byte(s) long, and a product it wrote is not empty"
                                % (where, at, product.get(BYTES_CELL)))
            if not isinstance(product.get(SHA_CELL), str) or not HEX64.match(product.get(SHA_CELL) or ""):
                problems.append("%s: product %d carries %r where its sha256 is 64 lowercase hex digits"
                                % (where, at, product.get(SHA_CELL)))
        if one != other:
            problems.append("product %d of the same edit is %s in one run and %s in the other"
                            % (at, json.dumps(one), json.dumps(other)))
    return problems


class TheTwoRunsHandOverOneProductTest(unittest.TestCase):
    """一、二：两趟同一份产物；改坏那一格必红并点名第几份。"""

    def test_two_runs_of_the_same_edit_hand_over_the_same_product(self):
        first = a_dump("first")
        second = a_dump("second")
        problems = product_problems(first, second)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T350] A: the dump's product %s bytes sha256=%s (both runs)"
              % (first["products"][0][BYTES_CELL], str(first["products"][0][SHA_CELL])[:16]))

    def test_a_product_that_moved_one_character_is_red(self):
        first = a_dump("first")
        second = a_dump("second")
        self.assertEqual(product_problems(first, second), [],
                         "the control arms are not green: the counter-proof would spin on nothing")
        doctored = json.loads(json.dumps(second))
        value = str(doctored["products"][0].get(SHA_CELL))
        if not HEX64.match(value):
            raise AssertionError("this arm cannot change a digit of %r: the product carries no sha256" % (value,))
        doctored["products"][0][SHA_CELL] = value[:-1] + ("0" if value[-1] != "0" else "1")
        red = product_problems(first, doctored)
        self.assertTrue(red, "a product that hands over another sha256 for the same edit is still judged as the"
                             " same product")
        self.assertIn("product 0", " ".join(red))
        print("[T350] B: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
