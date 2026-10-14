#!/usr/bin/env python3
"""审计正文不许被静默截断（T77 拆出的一族）。

形状那一半（固定长度的栈数组，容量与写入一起判）+ 真跑那一半：一次重活的最长审计正文
不许被截短。反证在真实文件的文本上做（内存副本，不动工作树）。
"""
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

from physics_invariants_support import (TMP,
                                        cli_exe,
                                        lex_lines,
                                        load_pairs,
                                        patch_pairs)

# ------------------------------------------------------------------ 判据：审计正文不许被静默截断

#: 审计正文（报告里的 warnings / extreme_values）在 src/physics 这两处组装：文字由 format_text 拼。
#: 命中的形状 = 一个**栈上的定长数组** + 往它里面 snprintf/vsnprintf —— 超长的正文会被静默砍掉尾巴，
#: 读的人不会知道自己少了半句。
AUDIT_FILES = ("src/physics/bullet_physics_stepper_assembly.cpp", "src/physics/bullet_physics_stepper.cpp",
              "src/physics/physics_probe_operator.cpp")
BUFFER_DECL = re.compile(r"\bchar\s+(\w+)\s*\[\s*(\d+)\s*\]")
WRITE_TOKENS = ("snprintf(", "vsnprintf(")
#: 命中判定看「这个栈数组所在那一行 ±N 行」：真实的写法是声明与写入各占一行。
AUDIT_WINDOW = 2

#: 「正文长到需要动态长度」的实证：clamp 这个合成场景里最长的一条正文今天有 **739** 字符
#: （旧写法是 768 的栈缓冲，只剩 29 字符余量）。上限只要被压到 739 以下，这条判据立刻红 ——
#: 这就是它要求的反证形状（票面：把上限压小必须红）。
LONG_AUDIT_MIN = 700
LONG_AUDIT_SCENE = "clamp"
LONG_AUDIT_FRAMES = 240


def capped_audit_buffers(pairs):
    """审计正文里还有没有「定长栈数组 + snprintf」这种会砍正文的写法。"""
    offenders = []
    for rel, text in pairs:
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only):
            if not BUFFER_DECL.search(line):
                continue
            window = range(max(0, index - AUDIT_WINDOW), min(len(code_only), index + AUDIT_WINDOW + 1))
            hit = None
            for near in window:
                for token in WRITE_TOKENS:
                    if token in code_only[near]:
                        hit = (token, near + 1)
                        break
                if hit is not None:
                    break
            if hit is not None:
                offenders.append("%s:%d the audit body went into a fixed-length stack array (%r on line %d):"
                                 "an over-long body has its tail silently cut" % (rel, index + 1, hit[0], hit[1]))
    return offenders


def audit_texts(name):
    """跑一次 clamp 合成场景，把产物 --output 里的审计正文读回来（warnings + extreme_values）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--synthetic", LONG_AUDIT_SCENE,
                           "--frames", str(LONG_AUDIT_FRAMES), "--bones", "0", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    texts = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        for key in ("warnings", "extreme_values"):
            texts.extend(data.get(key) or [])
    return proc, texts


class AuditTextIsNotTruncatedTest(unittest.TestCase):
    """审计正文的长短由内容决定，不由一个栈上的常量决定。

    正控（行为）：clamp 场景里最长的那条正文必须整条出来 —— 它的长度今天远在一个 768 的栈缓冲之上
    能看见的地方（739 字符），所以「上限压低」这件事会立刻被这一条抓住。

    形状（代码）：那两个组装审计正文的文件里，没有「定长栈数组 + snprintf/vsnprintf」。
    它的反证在内存副本上做（不动工作树）：把这种写法塞回真实文件的文本里，扫描器必须点名 文件:行。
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

    def test_the_audit_path_has_no_fixed_size_buffer(self):
        pairs = load_pairs(ROOT, AUDIT_FILES)
        self.assertEqual(len(pairs), len(AUDIT_FILES), [rel for rel, _text in pairs])
        self.assertEqual(capped_audit_buffers(pairs), [],
                         "the audit body went back to a fixed-length stack array (an over-long entry would be silently cut)")

    def test_putting_a_fixed_size_buffer_back_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, AUDIT_FILES)
        self.assertEqual(capped_audit_buffers(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        anchor = ('format_text("model %zu \'%s\' rigid body %d \'%s\'", '
                  "model_index, model.name.c_str(),")
        patched = patch_pairs(pairs, AUDIT_FILES[0], anchor,
                              "    char buffer[768];\n"
                              "    std::snprintf(buffer, sizeof(buffer), \"%s\", label.c_str());\n"
                              "    const std::string label = " + anchor)
        offenders = capped_audit_buffers(patched)
        self.assertTrue(any(o.startswith(AUDIT_FILES[0] + ":") and "fixed-length stack array" in o for o in offenders),
                        "putting the fixed-length stack array back into the real file did not go red: %r" % (offenders,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
