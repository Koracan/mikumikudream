#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D3 的**负例**：`tools\test.bat` 之外"直接跑 tests/run_all.py"这条入口必须挡住陈旧二进制。

守卫本身要能被证伪，所以这里**真的构造一个陈旧条件**：在临时目录里搭一个假仓库 ——

    <tmp>/repo/
        tests/run_all.py        <- 把**当次**的 tests/run_all.py 复制过来（不是硬编码副本）
        tests/test_zzz_trivial_d3.py
        src/main.cpp            <- 源文件
        src/deep/nested/late.cpp（可选：比 exe 新）
        build/mmdm.exe          <- 哑文件，mtime 由用例摆布

于是：exe 旧 -> 默认 rc=2 且**一行 `Ran N tests` 都没有**；给 `--allow-stale-binary` -> 明确放行（WARN）
并真的跑那个假用例；exe 新 -> 不用开关也跑。
因为复制的是**当次**的 run_all.py，把守卫从 run_all.py 里删掉/削弱，这个用例就会红。
"""
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_all   # noqa: E402 —— 主逻辑在 if __name__ == "__main__" 里，import 是安全的

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN_ALL = os.path.join(HERE, "run_all.py")
PYTHON = sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "d3-stale-guard")

TRIVIAL_TEST = """import unittest


class D3TrivialTest(unittest.TestCase):
    def test_trivial_runs(self):
        self.assertTrue(True)
"""


def build_fake_repo(name, exe_mtime, newest_src_mtime, nested=None, docs=None,
                    description=None, stamp_mtime=None):
    """搭一个假仓库，返回 (repo_root, exe_path)。

    nested=(相对路径, mtime) 验"递归扫 src"；docs=(相对路径, mtime) 在 src/ 下放一个 Markdown
    （验"文档不是构建输入"）；description=(相对路径, mtime) 放一个 CMakeLists.txt（验构建描述那条规则）；
    stamp_mtime 给 build/build.ninja 的 mtime（None = 不生成，模拟"还没 configure 过"）。
    """
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "tests"))
    os.makedirs(os.path.join(repo, "build"))
    os.makedirs(os.path.join(repo, "src"))
    shutil.copyfile(RUN_ALL, os.path.join(repo, "tests", "run_all.py"))
    with open(os.path.join(repo, "tests", "test_zzz_trivial_d3.py"), "w",
              encoding="utf-8", newline="\n") as handle:
        handle.write(TRIVIAL_TEST)
    src = os.path.join(repo, "src", "main.cpp")
    with open(src, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("// d3\n")
    os.utime(src, (newest_src_mtime, newest_src_mtime))
    if nested is not None:
        rel, mtime = nested
        nested_path = os.path.join(repo, "src", *rel.split("/"))
        os.makedirs(os.path.dirname(nested_path), exist_ok=True)
        with open(nested_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// d3 nested\n")
        os.utime(nested_path, (mtime, mtime))
    if docs is not None:
        rel, mtime = docs
        doc_path = os.path.join(repo, "src", *rel.split("/"))
        os.makedirs(os.path.dirname(doc_path), exist_ok=True)
        with open(doc_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# d3 doc\n")
        os.utime(doc_path, (mtime, mtime))
    if description is not None:
        rel, mtime = description
        desc_path = os.path.join(repo, "src", *rel.split("/"))
        os.makedirs(os.path.dirname(desc_path), exist_ok=True)
        with open(desc_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# fake build description\n")
        os.utime(desc_path, (mtime, mtime))
    if stamp_mtime is not None:
        stamp = os.path.join(repo, "build", "build.ninja")
        with open(stamp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# fake ninja stamp\n")
        os.utime(stamp, (stamp_mtime, stamp_mtime))
    exe = os.path.join(repo, "build", "mmdm.exe")
    with open(exe, "wb") as handle:
        handle.write(b"not a real exe; the trivial test never runs mmdm\n")
    os.utime(exe, (exe_mtime, exe_mtime))
    return repo, exe


def run_fake(repo, exe, *extra):
    return subprocess.run([PYTHON, os.path.join(repo, "tests", "run_all.py"),
                           "--mmdm", exe, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300, cwd=repo)


class StaleBinaryGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.now = 1700000000.0          # 固定时间戳：与"现在几点"无关，用例可复现
        cls.old = cls.now - 3600.0

    def test_stale_binary_is_refused_by_default(self):
        """★ 主负例 ★ exe 比 src 旧 -> 默认拒绝运行，而且**一个用例都没跑**。"""
        repo, exe = build_fake_repo("stale", exe_mtime=self.old, newest_src_mtime=self.now)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, "陈旧必须 rc=2（不是 0，也不是 1）：%r" % (proc.stdout,))
        blob = proc.stdout + proc.stderr
        self.assertIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("tools\\test.bat", blob)
        self.assertIn("--allow-stale-binary", blob)
        self.assertIn("main.cpp", blob, "必须点出 src 里最新的那个文件")
        self.assertNotIn("Ran 1 test", blob, "拒绝运行就必须一行测试都没跑（假绿的唯一形态）")
        self.assertNotIn("[OK] 1 个用例全部通过", blob)

    def test_stale_check_walks_src_recursively(self):
        """陈旧的判据是 src/** 里**最新的**文件：嵌套深也能被抓到。"""
        repo, exe = build_fake_repo("stale-nested", exe_mtime=self.now,
                                    newest_src_mtime=self.old,
                                    nested=("deep/nested/late.cpp", self.now + 60.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        self.assertIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("late.cpp", blob)

    def test_allow_stale_binary_flag_lets_it_through_with_a_warning(self):
        """显式开关：放行并打 WARN，用例真的跑（所以这个开关本身不是"假绿"的旁路）。"""
        repo, exe = build_fake_repo("stale-allowed", exe_mtime=self.old, newest_src_mtime=self.now)
        proc = run_fake(repo, exe, "--allow-stale-binary")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[WARN] 陈旧二进制", proc.stderr)
        self.assertIn("Ran 1 test", proc.stdout)
        self.assertIn("[OK] 1 个用例全部通过", proc.stdout)

    def test_fresh_binary_is_not_refused(self):
        """反证的另一半：exe 比 src 新时不许误报（否则守卫会被当成噪声关掉）。"""
        repo, exe = build_fake_repo("fresh", exe_mtime=self.now + 100.0, newest_src_mtime=self.now)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)
        self.assertNotIn("拒绝在陈旧二进制上跑测试", proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", proc.stdout)

    def test_missing_src_dir_does_not_block(self):
        """没有 src/ 可比时**不拦**（那是"这个树里没有源码"，不是"旧"），只是如实打印。"""
        repo, exe = build_fake_repo("no-src", exe_mtime=self.old, newest_src_mtime=self.now)
        shutil.rmtree(os.path.join(repo, "src"))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("跳过陈旧检查", proc.stdout)

    def test_markdown_under_src_is_not_a_build_input(self):
        """src/**/*.md 永远不进二进制 -> 它比 exe 新也**不许**判陈旧。

        实测动机：改一句 src/io/README.md 之后，ninja 认为 "no work to do"、exe 的 mtime 不变，
        于是 tools\\test.bat 会**永久**被这条守卫挡住（假阳性），文档被当成了源码。
        """
        repo, exe = build_fake_repo("md-newer", exe_mtime=self.now, newest_src_mtime=self.old,
                                    docs=("io/README.md", self.now + 120.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)
        self.assertNotIn("拒绝在陈旧二进制上跑测试", proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", proc.stdout)

    def test_markdown_skip_does_not_hide_a_newer_cpp(self):
        """反面：跳过 .md 不能顺手把 .cpp 也跳掉（同一个 src/ 里两者都在）。"""
        repo, exe = build_fake_repo("md-newer-cpp", exe_mtime=self.now, newest_src_mtime=self.old,
                                    nested=("io/impl.cpp", self.now + 120.0),
                                    docs=("io/README.md", self.now + 240.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("拒绝在陈旧二进制上跑测试", proc.stdout + proc.stderr)
        self.assertIn("impl.cpp", proc.stdout + proc.stderr)

    def test_build_description_newer_than_exe_without_a_configure_stamp_is_stale(self):
        """改了构建描述但**还没 configure**（没有 build.ninja 可比）-> 保守判陈旧。"""
        repo, exe = build_fake_repo("desc-no-stamp", exe_mtime=self.now, newest_src_mtime=self.old,
                                    description=("io/CMakeLists.txt", self.now + 60.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("拒绝在陈旧二进制上跑测试", proc.stdout + proc.stderr)
        self.assertIn("CMakeLists.txt", proc.stdout + proc.stderr)

    def test_build_description_consumed_by_a_configure_is_not_stale(self):
        """★ 坑的修复点 ★ 描述比 exe 新、但 build/build.ninja 比描述新（= 已经 configure 过）-> 不拦。

        真实场景：改一句注释的 CMakeLists.txt -> 跑一遍 build（cmake 重写 build.ninja，ninja 无事可做，
        exe 的 mtime 不动）-> 若不这样判，测试入口会被**永久**卡死（E7 在 *.md 上踩过的同一个坑）。
        """
        repo, exe = build_fake_repo("desc-consumed", exe_mtime=self.now, newest_src_mtime=self.old,
                                    description=("io/CMakeLists.txt", self.now + 60.0),
                                    stamp_mtime=self.now + 120.0)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)
        self.assertIn("Ran 1 test", proc.stdout)

    def test_newer_source_next_to_a_consumed_description_is_still_stale(self):
        """反面：描述已被消费，但同一个 src/ 里还有比 exe 新的 .cpp -> 仍然必须拦（不许放过真陈旧）。"""
        repo, exe = build_fake_repo("desc-consumed-src", exe_mtime=self.now,
                                    newest_src_mtime=self.old,
                                    nested=("io/impl.cpp", self.now + 30.0),
                                    description=("io/CMakeLists.txt", self.now + 60.0),
                                    stamp_mtime=self.now + 120.0)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("impl.cpp", proc.stdout + proc.stderr)

    def test_suffix_census_forces_a_decision(self):
        """src/** 下出现第四种后缀时这条会红（逼人来 run_all.py 里做决定，而不是默默放行/默默拦）。

        现状（实测 census）：41 个 *.cpp / 31 个 *.h / 11 个 CMakeLists.txt / 1 个 *.md。
        """
        self.assertEqual(tuple(run_all.NON_BUILD_SUFFIXES), (".md",),
                         "排除集合只能这么宽：宽一格就可能把构建输入漏掉")
        # .cpp/.h = 源码与头；.txt = CMakeLists.txt（构建描述）；.md = 文档；.cmake = 构建描述（规则已备）
        known = {".cpp", ".h", ".txt", ".md", ".cmake"}
        unknown = {}
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in filenames:
                suffix = os.path.splitext(name)[1].lower() or "(none)"
                if suffix not in known:
                    unknown[os.path.join(dirpath, name)] = suffix
        self.assertEqual(unknown, {}, "src/ 下出现了没分类的后缀，请到 tests/run_all.py 里做决定")
        self.assertTrue(run_all.is_build_description(os.path.join("src", "io", "CMakeLists.txt")))
        self.assertTrue(run_all.is_documentation(os.path.join("src", "io", "README.md")))
        self.assertFalse(run_all.is_documentation(os.path.join("src", "io", "vmd_file.h")))

    def test_the_real_test_entry_still_passes_its_own_guard(self):
        """真仓库里那条入口（本段改的 tests/run_all.py）必须自证不陈旧 —— 否则全量测试会当场红。"""
        proc = subprocess.run([PYTHON, RUN_ALL, "--mmdm", os.path.join(ROOT, "build", "mmdm.exe"),
                               "--pattern", "test_zzz_nothing_matches_this.py"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
