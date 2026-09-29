#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 56b：把「摘要清零」的判据**接进闸门** —— 它以前只是个手工工具（tests/ 里没有任何东西跑它）。

★ 为什么要有这个模块 ★ 判据放在 tools/ 下、没人跑，就只是**一句话**；接进套件之后，
「清干净了」才是**被强制的**（跑 test_*.py 就会红）。

四件事，每一件都有**会失败的路径**（规矩 1：自证不算证据）：
  ① 在本树上跑真判据 ⇒ rc=0，而且必须报出它扫了多少个受版本控制的文本文件（[SUMMARY] 那一行）；
     脚本不在 / 解释器跑不动 / git 不可用 ⇒ **红**，**不许 skip**（主判据没有"跳过"这条退路）。
  ② 反证：把几个受版本控制的文件拷进一个临时 git 仓库，往里塞一条**假的长十六进制摘要**
     （连"见证"字样都不带）⇒ 判据必须点名 文件:行，删掉那一行 ⇒ 转绿。
  ③ 反证：往**已登记过**的那份文件里塞同样的假摘要（主题词对不上）⇒ 照样红 —— 登记是按
     **类别 + 主题词**的，不是整文件的通行证。
  ④ 反证：往副本里塞一条**假的见证测量**（第三方… <样本数> 样本）⇒ B 的样本数模式必须红。

★ 注入用的值全是**当场编的**（不带任何被移除见证的真实测量）—— 这个模块自己也守 56b 的纪律 ★
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GUARD = os.path.join(ROOT, "tools", "check_purged_summaries.py")
PY = sys.executable

# 拷进临时仓库的那几个受版本控制的文件：一份干净的文档 + 一份**已登记**的文档（vendor pin）+ 两份额外的。
COPY = (
    "docs/agents/test-disciplines.md",       # 干净：一条长十六进制摘要都没有
    "docs/adr/0002-absorb-saba-source.md",   # 已登记：vendor pin，主题词 nanoem / commit
    "docs/build/vendor-refs.md",             # 已登记：参考源表
    "CONTEXT.md",
)
# 当场编的 64 位十六进制摘要（a-f 与数字都有 ⇒ 判据认它是"像摘要的串"）。
FORGED = "a1b2c3d4" * 8
# 当场编的样本数（不是任何真实测量的值）。
FORGED_SAMPLES = 987654
# 当场编的字节数（不是任何真实资源的体量）。
FORGED_BYTES = 123456


def run_guard(root=None):
    """跑真判据；返回 (rc, 原始输出)。--root 让它判另一个树（自证用的临时副本）。"""
    cmd = [PY, GUARD]
    if root:
        cmd += ["--root", root]
    proc = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline=chr(10)) as handle:
        handle.write(text)


class ThePurgeGuardIsInTheGateTest(unittest.TestCase):
    """① 真判据在本树上必须绿，且必须**报出扫描面的大小**（否则"扫了 0 个文件"也会装成绿）。"""

    def test_the_guard_is_green_on_this_tree_and_reports_its_census(self):
        self.assertTrue(os.path.isfile(GUARD), "判据脚本不在：%s（主判据不许缺）" % GUARD)
        rc, out = run_guard()
        self.assertIn("[SUMMARY]", out, "判据必须打印 [SUMMARY]（含扫描面的大小）：\n" + out)
        self.assertEqual(0, rc, "本树的判据不是绿的：\n" + out)
        self.assertIn("[OK] 判据成立", out)

    def test_the_summary_says_how_many_files_were_scanned(self):
        rc, out = run_guard()
        match = re.search(r"\[SUMMARY\] 扫描 (\d+) 个受版本控制的文本文件", out)
        self.assertIsNotNone(match, "判据必须报出它扫了多少个文件：\n" + out)
        self.assertGreater(int(match.group(1)), 100,
                           "扫描面小得可疑（这不是本仓库？）：\n" + out)
        self.assertEqual(0, rc, out)


class AForgedDigestMustRedTheGuardTest(unittest.TestCase):
    """②③④ 反证：全部在**临时 git 仓库**里做（不动真树、不改期望值）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        for rel in COPY:
            src = os.path.join(ROOT, rel.replace("/", os.sep))
            dst = os.path.join(self.root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
        self._git("init", "-q")
        self._git("add", "-A")
        self.assertGreater(len(self._git("ls-files").strip().splitlines()), 0,
                           "临时仓库必须有被跟踪的文件")

    def tearDown(self):
        self._tmp.cleanup()

    def _git(self, *args):
        proc = subprocess.run(["git", "-C", self.root] + list(args),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(0, proc.returncode,
                         "git %s 失败：%s" % (" ".join(args), proc.stdout.decode("utf-8", "replace")))
        return proc.stdout.decode("utf-8", "replace")

    def _append(self, rel, line):
        path = os.path.join(self.root, rel.replace("/", os.sep))
        write(path, read(path) + line + chr(10))
        return path

    def test_the_clean_copy_is_green(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "干净副本就应该绿（前提不成立）：\n" + out)

    def test_a_forged_digest_is_red_and_removing_it_goes_green_again(self):
        rel = "docs/agents/test-disciplines.md"
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, out)
        line = "（反证用）某份外来资源的摘要 = %s" % FORGED
        path = self._append(rel, line)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "塞了一条假的长十六进制摘要却没红：\n" + out)
        self.assertIn("[RED] D 未登记的长十六进制摘要", out)
        # ★ 必须**点名 文件:行** ★
        self.assertIn("%s:" % rel, out)
        number = len(read(path).splitlines())
        self.assertIn("%s:%d:" % (rel, number), out,
                      "红的话必须点名那一行（%s:%d）：\n%s" % (rel, number, out))
        # 删掉注入的那一行 ⇒ 绿
        keep = [l for l in read(path).splitlines() if FORGED not in l]
        write(path, chr(10).join(keep) + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "删掉注入的那一行之后必须转绿：\n" + out)

    def test_a_forged_digest_on_a_registered_file_still_reds(self):
        """③ 登记是**类别 + 主题词**，不是整文件的通行证：已登记文件里主题词对不上的假摘要照样红。"""
        rel = "docs/adr/0002-absorb-saba-source.md"
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, out)
        self._append(rel, "（反证用）某份外来资源的摘要 = %s" % FORGED)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "已登记文件里换了主题词的假摘要必须照样红：\n" + out)
        self.assertIn("[RED] D 未登记的长十六进制摘要", out)
        self.assertIn("%s:" % rel, out)

    def test_a_forged_byte_count_about_an_external_source_is_red(self):
        """④b 假的字节数 + "源文件"同处一行 ⇒ D2 红（判"它在讲谁"，不判数字本身）。"""
        rel = "docs/agents/test-disciplines.md"
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, out)
        self._append(rel, "（反证用）源文件 %d 字节" % FORGED_BYTES)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "塞了一条假的「源文件 <N> 字节」却没红：\n" + out)
        self.assertIn("[RED] D 未登记的外部来源的字节数", out)
        self.assertIn("%s:" % rel, out)

    def test_a_forged_witness_measurement_is_red(self):
        """④ 假的见证测量（样本数）⇒ B 的样本数模式红。"""
        rel = "docs/build/vendor-refs.md"
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, out)
        self._append(rel, "（反证用）第三方动作实测 %d 样本" % FORGED_SAMPLES)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "塞了一条假的样本数却没红：\n" + out)
        self.assertIn("[RED] B 测量（样本数", out)

# ★ 票 56c：判据 E（tests/** 与 .scratch/** 上的"见证语境 + 测量形状"）★
# 这两个面**不进**第 2/3 条反证用的那份 COPY（那几份是 docs 面），单独搭一份副本：
SURFACE_TESTS = "tests/proof_case.py"          # 拷自 tests/test_02_fixtures.py
SURFACE_SCRATCH = ".scratch/proof/face.md"     # 当场写的临时票面（也进 git）


class TheWitnessContextSurfaceIsJudgedTest(unittest.TestCase):
    """⑤ 反证：E 管 tests/** 与 .scratch/** 上"挂在见证语境旁的测量"，而且**不许假红**。

    三条路都是**会失败**的：
      (i)  往 tests/ 的一条"历史触发点"标注旁塞"N 字节"与一条长摘要 ⇒ E 必须红并点名 文件:行；
      (ii) 同一招塞进 .scratch/ 的票面 ⇒ 照样红；
      (iii) 往 tests/ 里塞一条**我们自己资产**的 sha（旁边没有任何第三方/见证词）⇒ 必须**绿**
           —— 这一条证明 E 不是"一律红"（E 不搬 D 的一律登记，那两个面本来就钉着几十上百条我们自己的 sha）。
    注入的值全是当场编的（不带任何被移除见证的真实测量）。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        dst = os.path.join(self.root, SURFACE_TESTS.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "tests", "test_02_fixtures.py"), dst)
        face = os.path.join(self.root, SURFACE_SCRATCH.replace("/", os.sep))
        os.makedirs(os.path.dirname(face), exist_ok=True)
        write(face, "# 临时票面（反证用）" + chr(10) + chr(10) + "本票面只是 E 判据的反证靶子。" + chr(10))
        self._git("init", "-q")
        self._git("add", "-A")

    def tearDown(self):
        self._tmp.cleanup()

    def _git(self, *args):
        proc = subprocess.run(["git", "-C", self.root] + list(args),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(0, proc.returncode,
                         "git %s 失败：%s" % (" ".join(args), proc.stdout.decode("utf-8", "replace")))
        return proc.stdout.decode("utf-8", "replace")

    def _append(self, rel, line):
        path = os.path.join(self.root, rel.replace("/", os.sep))
        write(path, read(path) + line + chr(10))
        return path

    def test_the_clean_surface_copy_is_green(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "干净副本就应该绿（前提不成立）：\n" + out)

    def test_a_measurement_beside_a_historical_marker_in_tests_is_red_and_names_the_line(self):
        path = self._append(SURFACE_TESTS, "（反证用）历史触发点：该类资源的体量 %d 字节" % FORGED_BYTES)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "tests/ 里塞在历史触发点旁的字节数却没红：\n" + out)
        self.assertIn("[RED] E 见证语境里的测量", out)
        number = len(read(path).splitlines())
        self.assertIn("%s:%d:" % (SURFACE_TESTS, number),
                      "红的话必须点名那一行（%s:%d）：\n%s" % (SURFACE_TESTS, number, out))

    def test_a_digest_beside_a_historical_marker_in_a_scratch_face_is_red(self):
        self._append(SURFACE_SCRATCH, "（反证用）历史触发点：该类资源的摘要 %s" % FORGED)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, ".scratch/ 票面里塞了长摘要却没红：\n" + out)
        self.assertIn("[RED] E 见证语境里的测量", out)
        self.assertIn("%s:" % SURFACE_SCRATCH, out)

    def test_our_own_asset_pin_without_third_party_words_stays_green(self):
        """(iii) ★ 不许假红 ★：我们自己资产的 sha（旁边没有任何第三方/见证词）⇒ 必须绿。"""
        self._append(SURFACE_TESTS,
                     "# assets/fixtures/manifest.json 的 sha256 = 5e6f7a8b9c0d1e2f3a4b5c6d7e8f90a1")
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "我们自己资产的 pin（旁边没有第三方词）被误判成红了：\n" + out)
        self.assertNotIn("[RED] E", out)



if __name__ == "__main__":
    unittest.main(verbosity=2)
