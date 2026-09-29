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

★ 票 56g：判据 E 的**第四张面** —— `assets/**` ★（见文件末尾 TheWitnessContextSurfaceCoversAssetsTest）：
  往 `assets/**` 的一份 markdown 里塞一条**见证结构统计** ⇒ E 红并点名 文件:行（删掉 ⇒ 转绿）；
  同一面上**我们自己资产**的摘要与体量（旁边没有任何见证语境）⇒ 必须**绿**（不许假红）；
  抽掉 `assets/` 那条**类别**登记 ⇒ 它豁免的那一行立刻红（登记是承重的）。
"""
import contextlib
import importlib.util
import io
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


# ★ 票 56d：判据 E 的作用面从 `tests/**` + `.scratch/**` 扩到 `src/**`，而且 src 那一面配了一张**类别**登记表
# （`tools/check_purged_summaries.py` 的 DECLARED_WITNESS_CATEGORIES）。下面四条都在**临时 git 仓库**里做，
# 注入的值全是当场编的（不带任何被移除见证的真实测量）。★
SURFACE_SRC = "src/fixtures/fixture_specs.cpp"                 # 拷自 src/：本来就有「历史触发点」注释
SURFACE_SRC_PLAIN = "src/eval/math.h"                          # 拷自 src/：干净，旁边没有任何第三方/见证词
SURFACE_SRC_CATEGORY = "src/export/export_abc_operator.cpp"    # 拷自 src/：登记表那条**类别**豁免的对象
CATEGORY_ID_UNDER_TEST = "writer-sample-limits"                # 抽掉这条 ⇒ 自检必须红（登记表是承重的）
CATEGORY_ANCHOR = "kSampleWarnVertices"                        # 那条豁免钉的那一行（行号现场算，不写死）


class TheWitnessContextSurfaceCoversSrcTest(unittest.TestCase):
    """⑥⑦⑧ 反证：E 管 `src/**`，**不许假红**，而且那张类别登记表是**承重**的。

    四条路都是**会失败**的：
      (i)   往 `src/**` 一条**已有的**「历史触发点」注释**旁**塞"N 字节"与一条长摘要 ⇒ E 必须红并点名 文件:行；
      (ii)  往 `src/**` 里塞一条**我们自己**的常数（旁边没有任何第三方/见证词）⇒ 必须**绿**；
      (ii-b) 格式常数那一档的**小体量**字节数挂在见证语境旁 ⇒ 照样**绿**（形状豁免那一档没被搬掉）；
      (iii) 把 E 登记表里那条**类别**抽掉 ⇒ 它豁免的那一行立刻红并点名 文件:行（登记表不是摆设）。
    注入的值全是当场编的（不带任何被移除见证的真实测量）。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        for rel in (SURFACE_SRC, SURFACE_SRC_PLAIN, SURFACE_SRC_CATEGORY):
            dst = os.path.join(self.root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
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

    def _path(self, rel):
        return os.path.join(self.root, rel.replace("/", os.sep))

    def _insert_after_marker(self, rel, new_lines):
        """把注入的几行插在**已有的**那条标准历史标注**正下方**（于是落在锚的邻域内）。"""
        path = self._path(rel)
        lines = read(path).splitlines()
        index = next(i for i, text in enumerate(lines)
                     if "历史触发点" in text and text.lstrip().startswith("//"))
        for offset, text in enumerate(new_lines, 1):
            lines.insert(index + offset, text)
        write(path, chr(10).join(lines) + chr(10))
        return [index + 1 + offset for offset in range(1, len(new_lines) + 1)]

    def test_a_forged_value_beside_a_historical_marker_in_src_is_red_and_names_the_line(self):
        """(i) `src/**` 的「历史触发点」注释旁塞 N 字节 + 长摘要 ⇒ 红并点名 文件:行。"""
        numbers = self._insert_after_marker(
            SURFACE_SRC,
            ["// （反证用）该类资源的体量 %d 字节" % FORGED_BYTES,
             "// （反证用）该类资源的摘要 %s" % FORGED])
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "src/ 的「历史触发点」旁塞了字节数与长摘要却没红：\n" + out)
        self.assertIn("[RED] E 见证语境里的测量", out)
        for number in numbers:
            self.assertIn("%s:%d:" % (SURFACE_SRC, number),
                          "红的话必须点名那一行（%s:%d）：\n%s" % (SURFACE_SRC, number, out))

    def test_our_own_constant_in_src_without_third_party_words_stays_green(self):
        """(ii) ★ 不许假红 ★：我们自己的常数（旁边没有任何第三方/见证词）⇒ 必须绿。"""
        self._append_to(self._path(SURFACE_SRC_PLAIN),
                        "// （反证用）我们自己的常数：顶点步长 %d 字节、姿态的摘要 %s（这一行谈的只是我们自己的量）"
                        % (FORGED_BYTES, FORGED))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "src/ 里我们自己的常数被误判成红了：\n" + out)
        self.assertNotIn("[RED] E", out)

    def test_a_format_constant_byte_count_beside_a_marker_stays_green(self):
        """(ii-b) 格式常数那一档的小体量字节数挂在见证语境旁也照样绿 —— E 在 src/ 上不是一律红。"""
        self._insert_after_marker(
            SURFACE_SRC,
            ["// （反证用）本读侧的字段宽度 %d 字节（格式常数，不是对任何资源的测量）" % 64])
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "见证语境旁的格式常数（小体量字节数）被误报成红了：\n" + out)
        self.assertNotIn("[RED] E", out)

    def test_dropping_the_witness_category_makes_the_guard_red_and_name_the_line(self):
        """(iii) 登记表**承重**：抽掉 E 的那条类别 ⇒ 它豁免的那一行立刻红并点名 文件:行。"""
        spec = importlib.util.spec_from_file_location("purged_guard_under_test", GUARD)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = os.path.abspath(self.root)
        identifiers = [entry.get("id") for entry in module.DECLARED_WITNESS_CATEGORIES]
        self.assertIn(CATEGORY_ID_UNDER_TEST, identifiers,
                      "E 的登记表里没有那条类别，自证不成立：%r" % identifiers)
        number = next(i for i, text in enumerate(read(self._path(SURFACE_SRC_CATEGORY)).splitlines(), 1)
                      if CATEGORY_ANCHOR in text)
        code, out = self._run_module(module)
        self.assertEqual(0, code, "干净副本就应该绿（前提不成立）：\n" + out)
        module.DECLARED_WITNESS_CATEGORIES[:] = [entry for entry in module.DECLARED_WITNESS_CATEGORIES
                                                if entry.get("id") != CATEGORY_ID_UNDER_TEST]
        code, out = self._run_module(module)
        self.assertNotEqual(0, code, "抽掉那条类别之后必须红：\n" + out)
        self.assertIn("[RED] E 见证语境里的测量", out)
        self.assertIn("%s:%d:" % (SURFACE_SRC_CATEGORY, number),
                      "抽掉那条类别之后必须点名它豁免的那一行（%s:%d）：\n%s"
                      % (SURFACE_SRC_CATEGORY, number, out))

    def _run_module(self, module):
        """在进程内跑一次判据本体（把它的 stdout 收进字符串里）—— 返回 (rc, 输出)。"""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = module.main([])
        self.assertIn("[SUMMARY]", buffer.getvalue())
        return code, buffer.getvalue()

    def _append_to(self, path, line):
        write(path, read(path) + line + chr(10))
        return path




# ★ 票 56e：判据 E 的**上下文词表**补上了**形状词**（非规范插值块 / 非法 CP932 名字段 / 交错记录段 / 扁平段 /
# 帧域 / 逐帧 oracle）★ —— 因为野外那条活样本（tests/test_23_vmd_key_order.py 里剩下的那三个结构统计）
# 用的是形状词，一个「第三方 / 见证」字都没有。★ 而不许假红 ★：我们自己的样机**长着同样的形状**
# （content-rich 就有上百条非规范块），所以「形状词 + 值」这一档**没有形状豁免**，只能**逐条类别登记**
# （DECLARED_WITNESS_CATEGORIES 里 kind="structure" 的那一条）。下面四条反证把这三件事都钉住。
SURFACE_SHAPE = "tests/proof_shape.py"              # 拷自 tests/test_02_fixtures.py（干净，没有形状词）
SHAPE_CATEGORY_ID = "our-own-sample-structure-for-the-proof"
#: 当场编的结构计数（不是任何真实资产的读数）。
FORGED_STRUCTURE = 987654


class TheShapeWordContextIsJudgedTest(unittest.TestCase):
    """⑨⑩⑪⑫ 反证（票 56e）：E 现在把**形状词**也算上下文，而且「我们自己的样机」那一档由**登记**说了算。

    四条路都是**会失败**的：
      (i)   往一条含形状词的注释旁塞「<当场编的数> 条非规范插值块」⇒ E 必须红并点名 文件:行；
      (ii)  同一招换成「我们自己的入库样机 content-rich」的计数 + 一条**类别登记** ⇒ 必须绿；
      (iii) 把 (ii) 那条类别登记抽掉 ⇒ 立刻红并点名 文件:行（登记是承重的，样机名不是通行证）；
      (iv)  只有形状词、**没有值**的注释 ⇒ 必须绿（那是 E 写明的剩余盲区，不该报红）。
    注入的数全是当场编的（不带任何真实资产的读数）。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        dst = os.path.join(self.root, SURFACE_SHAPE.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "tests", "test_02_fixtures.py"), dst)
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

    def _path(self):
        return os.path.join(self.root, SURFACE_SHAPE.replace("/", os.sep))

    def _append(self, line):
        """把一行追加到临时仓的拷件里；返回它的行号（判据必须点名的那一行）。"""
        with open(self._path(), "a", encoding="utf-8", newline=chr(10)) as handle:
            handle.write(line + chr(10))
        with open(self._path(), "r", encoding="utf-8") as handle:
            return len(handle.read().splitlines())

    def _run_module(self, module):
        """在进程内跑一次判据本体（把它的 stdout 收进字符串里）—— 返回 (rc, 输出)。"""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = module.main([])
        self.assertIn("[SUMMARY]", buffer.getvalue())
        return code, buffer.getvalue()

    def _loaded(self):
        """加载判据本体（登记表可以在进程内增删，用来演示「抽掉一条 ⇒ 红」）。"""
        spec = importlib.util.spec_from_file_location("purged_guard_shape_under_test", GUARD)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = os.path.abspath(self.root)
        return module

    def test_the_clean_copy_is_green(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "干净副本就应该绿（前提不成立）：" + chr(10) + out)

    def test_a_structural_count_beside_a_shape_word_comment_is_red_and_names_the_line(self):
        """(i) 形状词也算上下文：形状词旁的结构计数必须红并点名那一行。"""
        self._append("# （反证用）这份样机的形状：非规范插值块 / 交错记录段")
        number = self._append("# （反证用）%d 条非规范插值块" % FORGED_STRUCTURE)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "形状词旁塞了一条结构计数却没红：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量（结构统计）", out)
        self.assertIn("%s:%d:" % (SURFACE_SHAPE, number),
                      "红的话必须点名那一行（%s:%d）：" % (SURFACE_SHAPE, number) + chr(10) + out)

    def test_a_shape_word_without_a_value_stays_green(self):
        """(iv) 只有形状词、没有值的注释 ⇒ 绿（E 的剩余盲区，不许假红）。"""
        self._append("# （反证用）这份样机的形状：非规范插值块与交错记录段 —— 这里一个数都没有")
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "只有形状词、没有值的注释被误报成红了：" + chr(10) + out)
        self.assertNotIn("[RED] E", out)

    def test_our_own_sample_structure_count_needs_its_own_category_entry(self):
        """(ii)+(iii) ★ 不许假红，而且登记承重 ★：我们自己的样机名**不是**通行证。"""
        number = self._append("# （反证用）我们自己的入库样机 content-rich.vmd：%d 条非规范插值块"
                              % FORGED_STRUCTURE)
        module = self._loaded()
        code, out = self._run_module(module)
        self.assertNotEqual(0, code, "还没有登记就绿了 ⇒ 样机名变成了通行证：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量（结构统计）", out)
        module.DECLARED_WITNESS_CATEGORIES.append(dict(
            id=SHAPE_CATEGORY_ID, kind="structure", glob=r"tests/proof_shape[.]py",
            line=r"非规范插值块",
            category="（反证用）我们自己样机的结构计数",
            reason="（反证用）这一行讲的是我们自己的入库样机，不是被移除的那份见证。"))
        code, out = self._run_module(module)
        self.assertEqual(0, code, "给了类别登记之后必须绿：" + chr(10) + out)
        module.DECLARED_WITNESS_CATEGORIES[:] = [entry for entry in module.DECLARED_WITNESS_CATEGORIES
                                                if entry.get("id") != SHAPE_CATEGORY_ID]
        code, out = self._run_module(module)
        self.assertNotEqual(0, code, "抽掉那条类别之后必须红：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量（结构统计）", out)
        self.assertIn("%s:%d:" % (SURFACE_SHAPE, number),
                      "抽掉那条类别之后必须点名它豁免的那一行（%s:%d）：" % (SURFACE_SHAPE, number)
                      + chr(10) + out)


# ★ 票 56f：把判据的**两条反证**按票面要求再钉一遍 —— 一条塞进 `.scratch/**` 的**票面**（E 那一面），
# 一条塞进 `docs/adr/**` 的**真 ADR**（D 那一面）；★ 顺带钉住「不许假红」★：我们自己的结构计数
# 只要**逐条类别登记**了就必须绿（样机名不是通行证，登记才是）。注入的值全是当场编的。
SCRATCH_SHAPE_FACE = ".scratch/proof/face56f.md"  # 当场写的临时票面（也进 git）
ADR_SURFACE = "docs/adr/0011-fk-ik-round-trip-is-bit-exact.md"  # 真 ADR：D 的文档面上的一份
#: 当场编的结构计数（不是任何真实资产的读数）。
FORGED_STRUCTURE_56F = 987654
#: 当场编的长十六进制摘要（a-f 与数字都有 ⇒ 判据认它是「像摘要的串」）。
FORGED_DIGEST_56F = "f00dcafe" * 8
#: 当场编的、**我们自己的**结构计数（拿来演示「登记了就绿」）。
OWN_STRUCTURE_56F = 246810
OWN_CATEGORY_ID_56F = "scratch-face-own-structure-for-the-proof"


class TheScratchFaceAndTheAdrAreJudgedTest(unittest.TestCase):
    # ⑬⑭⑮ 反证（票 56f）：票面塞见证结构统计 ⇒ E 红并点名；ADR 塞长摘要 ⇒ D1 红并点名；我们自己的计数登记后绿。
    #
    # 三条路都是**会失败**的：
    #   (i)   往 `.scratch/**` 的一份**票面**里塞一条见证**结构统计** ⇒ E 必须红并点名 文件:行；
    #   (ii)  往 `docs/adr/**` 的**真 ADR** 里塞一条长十六进制摘要（连「见证」字样都不带）⇒ D1 必须红并点名 文件:行；
    #   (iii) ★ 不许假红 ★：同一份票面里写一条**我们自己**的样机的结构计数 ⇒ 先红（样机名不是通行证），
    #         给它一条**类别**登记之后必须绿（登记是承重的）。
    # 注入的值全是当场编的（不带任何被移除见证的真实测量）。

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        face = os.path.join(self.root, SCRATCH_SHAPE_FACE.replace("/", os.sep))
        os.makedirs(os.path.dirname(face), exist_ok=True)
        write(face, "# 临时票面（票 56f 的反证靶子）" + chr(10))
        adr = os.path.join(self.root, ADR_SURFACE.replace("/", os.sep))
        os.makedirs(os.path.dirname(adr), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, ADR_SURFACE.replace("/", os.sep)), adr)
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
        # 追加一行到临时仓的拷件里；返回它的行号（判据必须点名的那一行）。
        path = os.path.join(self.root, rel.replace("/", os.sep))
        with open(path, "a", encoding="utf-8", newline=chr(10)) as handle:
            handle.write(line + chr(10))
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return len(handle.read().splitlines())

    def _run_module(self, module):
        # 在进程内跑一次判据本体（登记表可以在进程内增删）—— 返回 (rc, 输出)。
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = module.main([])
        self.assertIn("[SUMMARY]", buffer.getvalue())
        return code, buffer.getvalue()

    def _loaded(self):
        # 加载判据本体（ROOT 指向临时副本）。
        spec = importlib.util.spec_from_file_location("purged_guard_face56f_under_test", GUARD)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = os.path.abspath(self.root)
        return module

    def test_the_clean_copy_is_green(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "干净副本就应该绿（前提不成立）：" + chr(10) + out)

    def test_a_witness_structure_count_in_a_scratch_face_is_red_and_names_the_line(self):
        # (i) 票面里的见证**结构统计**（形状词旁的值）⇒ E 红并点名那一行。
        number = self._append(SCRATCH_SHAPE_FACE,
                              "（反证用）历史触发点：这类资源的形状统计 %d 条非规范插值块"
                              % FORGED_STRUCTURE_56F)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "票面里塞了一条见证结构统计却没红：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量", out)
        self.assertIn("%s:%d:" % (SCRATCH_SHAPE_FACE, number),
                      "红的话必须点名那一行（%s:%d）：" % (SCRATCH_SHAPE_FACE, number) + chr(10) + out)

    def test_a_forged_digest_in_an_adr_is_red_and_names_the_line(self):
        # (ii) `docs/adr/**` 里塞一条假的长十六进制摘要（不带任何见证字样）⇒ 只有 D1 能抓（A/B/C 的盲区）。
        number = self._append(ADR_SURFACE, "（反证用）某份外来资源的摘要 = %s" % FORGED_DIGEST_56F)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "ADR 里塞了一条假摘要却没红：" + chr(10) + out)
        self.assertIn("[RED] D 未登记的长十六进制摘要", out)
        self.assertIn("%s:%d:" % (ADR_SURFACE, number),
                      "红的话必须点名那一行（%s:%d）：" % (ADR_SURFACE, number) + chr(10) + out)

    def test_our_own_count_needs_its_category_entry_to_stay_green(self):
        # (iii) ★ 不许假红 ★：我们自己的样机名**不是**通行证，**类别登记**才是。
        number = self._append(SCRATCH_SHAPE_FACE,
                              "（反证用）我们自己的入库样机 content-rich.vmd：%d 条非规范插值块"
                              % OWN_STRUCTURE_56F)
        module = self._loaded()
        code, out = self._run_module(module)
        self.assertNotEqual(0, code, "还没有登记就绿了 ⇒ 样机名变成了通行证：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量（结构统计）", out)
        self.assertIn("%s:%d:" % (SCRATCH_SHAPE_FACE, number), out)
        module.DECLARED_WITNESS_CATEGORIES.append(dict(
            id=OWN_CATEGORY_ID_56F, kind="structure", glob=r"[.]scratch/proof/face56f[.]md",
            line=r"非规范插值块",
            category="（反证用）我们自己入库样机的结构计数",
            reason="（反证用）这一行讲的是我们自己的入库样机，不是被移除的那份见证。"))
        code, out = self._run_module(module)
        self.assertEqual(0, code, "给了类别登记之后必须绿：" + chr(10) + out)

# ★ 票 56g：判据 E 的第四张面 —— `assets/**` ★
# ★ 为什么扩 ★：`assets/oracle/README.md` 上留着一条**别处都判过**的转抄（被更正过一次的 Blender 对照的
# 采样数与读数），它落在旧的三条面（tests/.scratch/src）**之外** ⇒「面外」=「没人判」。
# ★ 判法一字不放宽 ★：还是"名字词 ∪ 形状词 ±2 行内的值形状 token"，不做"一律登记"。
# ★ 不许误伤我们自己的资产 ★：`assets/oracle/*/provenance.json`（我们自己的摘要）与我们自己资产的体量
# 在旁边**没有见证语境**时天然绿；有语境的那一条走**逐条类别登记**（抽掉 ⇒ 立刻红）。
# 注入的值全是当场编的（不是任何真实资产的读数）。
ASSETS_MARKDOWN = "assets/oracle/README.md"                     # 拷自 assets/：**真的**那一份 assets markdown
ASSETS_PROVENANCE = "assets/oracle/single-body-drop/provenance.json"  # 拷自 assets/：我们自己的摘要 / 体量
ASSETS_STATUS = "assets/oracle/status.json"                     # 拷自 assets/：里面有那条**类别登记**豁免的行
ASSETS_CATEGORY_ID = "our-ingested-sample-counts-in-status"     # 抽掉它 ⇒ 它豁免的那一行必须红
ASSETS_ANCHOR = "t48_ingest_note"                               # 那一行的**主题词**（JSON 键，不是测量值）
#: 当场编的结构计数（不是任何真实资产的读数）。
FORGED_STRUCTURE_56G = 987654
#: 当场编的字节数（不是任何真实资产的体量）。
FORGED_BYTES_56G = 4321
#: 当场编的长十六进制摘要（a-f 与数字都有 ⇒ 判据认它是「像摘要的串」）。
FORGED_DIGEST_56G = "deadbeef" * 8


class TheWitnessContextSurfaceCoversAssetsTest(unittest.TestCase):
    """⑯⑰⑱ 反证（票 56g）：E 现在也管 `assets/**`，而且**不许假红**，登记表**承重**。

    三条都是**会失败**的：
      (i)   往 `assets/**` 的一份 markdown 里塞「形状词 + <当场编的数> 非规范插值块」⇒ E 必须红
            并点名 文件:行；把那一行删掉 ⇒ 转绿。★ 故意**不**带「第三方/见证/历史触发点」那些词 ★ ——
            那样 B 的扫描面看不见它（B 的语境词表里没有形状词），红的那一条**只可能**是 E：这条面
            （以及 E 的形状锚）是**承重**的，不是"顺手也会红"。
      (ii)  ★ 不许假红 ★：`assets/oracle/*/provenance.json` 里我们自己的摘要 + 我们自己资产的体量
            （旁边没有任何第三方/见证词）⇒ 必须绿；
      (iii) 把 `assets/` 那条**类别**登记抽掉 ⇒ 它豁免的那一行（`status.json` 里我们自己入库的两份采集的
            样本数）立刻红并点名 文件:行（登记不是摆设）。
    注入的值全是当场编的（不带任何被移除见证的真实测量）。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        for rel in (ASSETS_MARKDOWN, ASSETS_PROVENANCE, ASSETS_STATUS):
            dst = os.path.join(self.root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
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

    def _path(self, rel):
        return os.path.join(self.root, rel.replace("/", os.sep))

    def _append(self, rel, line):
        # 追加一行到临时仓的拷件里；返回它的行号（判据必须点名的那一行）。
        path = self._path(rel)
        with open(path, "a", encoding="utf-8", newline=chr(10)) as handle:
            handle.write(line + chr(10))
        return len(read(path).splitlines())

    def _run_module(self, module):
        # 在进程内跑一次判据本体（登记表可以在进程内增删）—— 返回 (rc, 输出)。
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = module.main([])
        self.assertIn("[SUMMARY]", buffer.getvalue())
        return code, buffer.getvalue()

    def _loaded(self):
        # 加载判据本体（ROOT 指向临时副本）。
        spec = importlib.util.spec_from_file_location("purged_guard_assets_under_test", GUARD)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = os.path.abspath(self.root)
        return module

    def test_the_clean_assets_copy_is_green(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "干净副本就应该绿（前提不成立）：" + chr(10) + out)
        self.assertNotIn("[RED] E", out)

    def test_a_witness_structure_count_in_an_assets_markdown_is_red_and_names_the_line(self):
        # (i) 面扩到 assets/**：形状词旁的结构统计必须红并点名 文件:行；删掉 ⇒ 转绿。
        path = self._path(ASSETS_MARKDOWN)
        number = self._append(ASSETS_MARKDOWN,
                              "（反证用）该类资源的形状统计 %d 非规范插值块" % FORGED_STRUCTURE_56G)
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "assets/ 的 markdown 里塞了一条见证结构统计却没红：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量（结构统计）", out)
        self.assertIn("%s:%d:" % (ASSETS_MARKDOWN, number),
                      "红的话必须点名那一行（%s:%d）：" % (ASSETS_MARKDOWN, number) + chr(10) + out)
        keep = [l for l in read(path).splitlines() if "反证用" not in l]
        write(path, chr(10).join(keep) + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "删掉注入的那一行之后必须转绿：" + chr(10) + out)

    def test_our_own_asset_digest_and_volume_on_the_assets_face_stay_green(self):
        # (ii) ★ 不许假红 ★：我们自己的摘要 + 我们自己资产的体量（旁边没有见证语境）⇒ 必须绿。
        self._append(ASSETS_PROVENANCE,
                     "（反证用）我们自己的入库资产 assets/oracle/single-body-drop/oracle.jsonl 的摘要 %s、"
                     "体量 %d 字节（这一行谈的只是我们自己的量）" % (FORGED_DIGEST_56G, FORGED_BYTES_56G))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "assets/ 上我们自己的摘要 / 体量被误判成红了：" + chr(10) + out)
        self.assertNotIn("[RED] E", out)

    def test_dropping_the_assets_category_makes_the_guard_red_and_name_the_line(self):
        # (iii) 登记表**承重**：抽掉 assets/ 的那条类别 ⇒ 它豁免的那一行立刻红并点名 文件:行。
        module = self._loaded()
        identifiers = [entry.get("id") for entry in module.DECLARED_WITNESS_CATEGORIES]
        self.assertIn(ASSETS_CATEGORY_ID, identifiers,
                      "E 的登记表里没有那条类别，自证不成立：%r" % identifiers)
        number = next(i for i, text in enumerate(read(self._path(ASSETS_STATUS)).splitlines(), 1)
                      if ASSETS_ANCHOR in text)
        code, out = self._run_module(module)
        self.assertEqual(0, code, "干净副本就应该绿（前提不成立）：" + chr(10) + out)
        module.DECLARED_WITNESS_CATEGORIES[:] = [entry for entry in module.DECLARED_WITNESS_CATEGORIES
                                                if entry.get("id") != ASSETS_CATEGORY_ID]
        code, out = self._run_module(module)
        self.assertNotEqual(0, code, "抽掉那条类别之后必须红：" + chr(10) + out)
        self.assertIn("[RED] E 见证语境里的测量", out)
        self.assertIn("%s:%d:" % (ASSETS_STATUS, number),
                      "抽掉那条类别之后必须点名它豁免的那一行（%s:%d）：" % (ASSETS_STATUS, number)
                      + chr(10) + out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
