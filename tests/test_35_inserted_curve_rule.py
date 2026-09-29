#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 35：「新插入的键的曲线从哪来」只有**一份**实现（折叠与编辑两个调用点）。

## 被测的形状

这条规则（右邻优先 → 左邻 → MMD 默认 20,20,107,107）原来在**两个**地方各写了一遍：
src/eval/collapse_operator.cpp 的 write_link_key（整段折叠给链节骨插键）与
src/eval/motion_edit.cpp 的 fill_inserted_curves（motion_set_key 插键）。它决定**导出的字节**，
所以两处漂开之后，同一个键在「折叠出来的动作」与「编辑出来的动作」里会拿到**不同的曲线** ——
而两边各自的测试**都还是绿的**。这正是 ADR-0010「一份实现」要防的形状。

现在它住在 src/eval/vmd_draft.h 的 inserted_key_curves（唯一实现）+ src/eval/vmd_draft.cpp 的
类型胶水（两个键类型的曲线都是 4×4 个量化字节，所以规则按字节写一次就够两条路用）。

## 这份用例管三件事

  A. **census**：两个调用点**都调**那一个函数，而且都**不再自己算**（旧的内联代码必须消失），
     默认曲线的常量只在一处。谁要是把规则抄回调用点，这一批就红。
  B. **两个调用点对同一个键写出同一组曲线**（入库样机 assets/fixtures/content-rich.{pmx,vmd} / 左腕@10）：
     折叠产物的那条键与编辑产物的那条键，4 条曲线必须逐字节相同，而且都等于从**源文件**独立推出来的
     「右邻 左腕@50」的那组曲线。
  C. 判据**不是空的**：源里 左腕@0 与 左腕@20 的曲线不同、且都与默认不同 —— 否则两组曲线都"一样"，
     B 就测不出任何东西。

两档规则改动 ⇒ **必须两边一起红**（报告里给三次原始输出）：
  * 在 inserted_key_curves 里把「右邻优先」改成「左邻优先」⇒ 本文件的 B 红 + test_10 的折叠用例红
    + test_32 的插入/左邻用例红；
  * 在 inserted_key_curves 里把默认曲线换掉 ⇒ test_10 的默认档红 + test_32 的默认档红；
  * 把**一个**调用点改回自己算（绕开唯一实现）⇒ 本文件的 census 红（这就是"只有一边红"的警报）。

跑法：<python> tests/run_all.py（或 cmd //c tools\test.bat）
"""
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
EVAL_SRC = os.path.join(ROOT, "src", "eval")
WORK = os.path.join(ROOT, "build", "t35_curve_rule")

# ★ 票 55b ★：源动作改读**入库样机**（票 55a 生成、随仓库走）—— 不再读 .dsh/ground/ 下那份第三方动作。
# 为什么换成它：本票要的是「同一根骨上至少两条键、曲线逐键不同、且都不是 MMD 默认曲线」，
# content-rich.vmd 的 左腕 在帧 0 与 50 上各有一条键，实测两条曲线互不相同、也都不是默认
# （见 BothCallSitesAgreeTest.test_the_pins_are_not_vacuous 打出来的实测值）。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
SOURCE = os.path.join(FIXTURES, "content-rich.vmd")

# 规则的家 + 两个调用点（census 只看这几份）。
RULE_HOME = "vmd_draft.h"
RULE_IMPL = "vmd_draft.cpp"
CALL_SITES = ("collapse_operator.cpp", "motion_edit.cpp")
CENSUS_FILES = (RULE_HOME, RULE_IMPL) + CALL_SITES

DEFAULT_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))
DEFAULT_LITERAL = re.compile(r"20\s*,\s*20\s*,\s*107\s*,\s*107")


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*args):
    return subprocess.run([MMDM] + [str(a) for a in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


# ---------------------------------------------------------------- 独立的 VMD 字节解析（期望值不来自被测实现）
def bone_records(blob):
    """[(名字, 帧, 111 字节原始记录, 记录起点)]。"""
    count = struct.unpack_from("<i", blob, 50)[0]
    out = []
    for index in range(count):
        offset = 54 + index * 111
        rec = blob[offset:offset + 111]
        out.append((rec[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                    struct.unpack_from("<I", rec, 15)[0], rec, offset))
    return out


def record_curves(rec):
    blk = rec[47:111]
    return tuple(tuple(blk[c * 16:c * 16 + 16][k] for k in (0, 4, 8, 12)) for c in range(4))


def canonical_curve_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [[xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
            [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
            [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
            [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0]]
    return bytes(v for row in rows for v in row)


class OneImplementationCensusTest(unittest.TestCase):
    """A. 这条规则**只有一份实现** —— 两个调用点都只调它，谁都不许自己再算一遍。"""

    def test_both_call_sites_call_the_one_function(self):
        for name in CALL_SITES:
            text = read_text(os.path.join(EVAL_SRC, name))
            hits = text.count("inserted_key_curves(")
            self.assertEqual(hits, 1,
                             "%s 调用 inserted_key_curves() 的次数是 %d（应当正好 1 次）："
                             "插键曲线的规则只有 src/eval/%s 那一份，别在调用点自己算" % (name, hits, RULE_HOME))
            print("T35 CENSUS: %-22s calls inserted_key_curves() exactly once" % name)

    def test_neither_call_site_reimplements_the_rule(self):
        banned = {
            "collapse_operator.cpp": ["source->curve[channel]", "io::VmdBezier{}"],
            "motion_edit.cpp": ["source->ix", "source->irotation", "key.ix = "],
        }
        for name, patterns in banned.items():
            text = read_text(os.path.join(EVAL_SRC, name))
            for pattern in patterns:
                self.assertNotIn(pattern, text,
                                 "%s 里又出现了 '%s'（旧的内联实现）⇒ 规则被抄回来了："
                                 "请改 src/eval/%s 的 inserted_key_curves" % (name, pattern, RULE_HOME))
            print("T35 CENSUS: %-22s has no inlined copy of the rule" % name)

    def test_the_default_curve_literal_lives_in_exactly_one_file(self):
        found = {}
        for name in CENSUS_FILES:
            hits = len(DEFAULT_LITERAL.findall(read_text(os.path.join(EVAL_SRC, name))))
            if hits:
                found[name] = hits
        self.assertTrue(found, "默认曲线 (20,20,107,107) 在 %s 里一个都没有？规则的家没了" % (CENSUS_FILES,))
        self.assertEqual(sorted(found), [RULE_HOME],
                         "默认曲线字面量散落在多处：%s ⇒ 改成只有 %s 一份（io::VmdBezier/InterpolationCurve 的"
                         "成员初值是**类型**默认值，不是这条规则，不在本 census 范围里）" % (found, RULE_HOME))
        self.assertIn("return kDefaultInsertedKeyCurves;", read_text(os.path.join(EVAL_SRC, RULE_HOME)),
                      "规则里没有回到默认曲线那一档（inserted_key_curves 的 return 被改了？）")
        print("T35 CENSUS: default curve literal only in %s (%d hit(s)); the rule still returns it"
              % (RULE_HOME, found[RULE_HOME]))


class BothCallSitesAgreeTest(unittest.TestCase):
    """B. 同一个键，折叠插入的那条与编辑插入的那条，曲线必须逐字节相同（入库样机 content-rich.vmd）。"""

    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE
        cls.model = MODEL
        cls.blob = read_bytes(cls.source)
        cls.records = bone_records(cls.blob)
        cls.bone = "左腕"
        cls.frame = 10
        cls.right_frame = 50            # 左腕 的下一条源键（content-rich：0/50/100/…/620）
        cls.left_frame = 0              # 左腕 的上一条源键

    def curves_at(self, name, frame):
        for rec_name, rec_frame, rec, _offset in self.records:
            if rec_name == name and rec_frame == frame:
                return record_curves(rec)
        raise AssertionError("源文件里没有 %s@%d" % (name, frame))

    def test_the_pins_are_not_vacuous(self):
        """右邻、左邻、默认三者必须真的不同，否则下面那条比对什么都测不出来。"""
        right = self.curves_at(self.bone, self.right_frame)
        left = self.curves_at(self.bone, self.left_frame)
        self.assertNotEqual(right, left, "左腕@%d 与 左腕@%d 的曲线相同 ⇒ 判据是空的" % (self.right_frame, self.left_frame))
        self.assertNotEqual(right, DEFAULT_CURVES, "左腕@%d 的曲线就是默认 ⇒ 判据是空的" % self.right_frame)
        print("T35 AGREE: 左腕@%d curves=%s (left=%s default=%s)"
              % (self.right_frame, right, left, DEFAULT_CURVES))

    def fold_arm_chain(self):
        work = ensure_work()
        graph = os.path.join(work, "arm.ikgraph")
        output = os.path.join(work, "arm.collapse.vmd")
        converted = run_mmdm("fk_to_ik", "--model", self.model, "--chain", "左腕,左ひじ", "--end", "左手首",
                             "--bindings", graph)
        self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
        marked = run_mmdm("ik_takeover", "--model", self.model, "--bindings", graph,
                          "--motion", self.source, "--frames", "all")
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = run_mmdm("collapse", "--model", self.model, "--motion", self.source, "--bindings", graph,
                        "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def edit_one_key(self):
        work = ensure_work()
        output = os.path.join(work, "edit.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", str(self.frame),
                        "--translation", "0,0,0", "--rotation", "0,0,0.25881905,0.96592583",
                        "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves(self):
        folded, fold_proc = self.fold_arm_chain()
        edited, edit_proc = self.edit_one_key()
        expected = canonical_curve_block(self.curves_at(self.bone, self.right_frame))

        fold_rec = [r for r in bone_records(read_bytes(folded)) if r[0] == self.bone and r[1] == self.frame]
        edit_rec = [r for r in bone_records(read_bytes(edited)) if r[0] == self.bone and r[1] == self.frame]
        self.assertEqual(len(fold_rec), 1, "折叠产物里 左腕@%d 不是一条记录" % self.frame)
        self.assertEqual(len(edit_rec), 1, "编辑产物里 左腕@%d 不是一条记录" % self.frame)
        source_keys = {(n, f) for n, f, _r, _o in self.records}
        self.assertNotIn((self.bone, self.frame), source_keys, "源文件本来就有 左腕@%d ⇒ 这不是「新插入」" % self.frame)

        fold_block = fold_rec[0][2][47:111]
        edit_block = edit_rec[0][2][47:111]
        print("T35 AGREE: fold block =%s" % fold_block.hex())
        print("T35 AGREE: edit block =%s" % edit_block.hex())
        print("T35 AGREE: expected   =%s (右邻 左腕@%d)" % (expected.hex(), self.right_frame))
        self.assertEqual(fold_block, expected,
                         "折叠插入的曲线不是右邻（左腕@%d）的：\n%s" % (self.right_frame, fold_proc.stdout[-400:]))
        self.assertEqual(edit_block, expected,
                         "编辑插入的曲线不是右邻（左腕@%d）的：%s" % (self.right_frame, edit_proc.stdout[-400:]))
        self.assertEqual(fold_block, edit_block,
                         "两个调用点对同一个键写出了**不同**的曲线 ⇒ 「一份实现」的缺口又回来了")
        print("T35 AGREE: ★ 两条调用点（折叠 / 编辑）对 左腕@%d 写出了逐字节相同的曲线 ★" % self.frame)


if __name__ == "__main__":
    unittest.main(verbosity=2)
