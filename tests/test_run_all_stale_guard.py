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
import json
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


def run_fake(repo, exe, *extra, **kwargs):
    env = dict(os.environ)
    env.update(kwargs.get("env") or {})
    return subprocess.run([PYTHON, os.path.join(repo, "tests", "run_all.py"),
                           "--mmdm", exe, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300, cwd=repo, env=env)


FAKE_NINJA = os.path.join(HERE, "fake_ninja_for_tests", "fake_ninja.py")


def fake_ninja_env(repo, targets, deps=None):
    """在假仓库里摆一张"构建图" + 一个假的 ninja（.cmd 包一层 python 替身），返回子进程环境。

    targets=None ⇒ **不写图**（图读不到 = 构建图不可用那条路径）。
    为什么用 .cmd 包一层：守卫按"可执行文件路径"调 ninja（$MMDM_NINJA），Windows 上直接 exec 一个 .py
    不可靠；.cmd 是 CreateProcess 认的形态（与 tools\\*.bat 同一条路）。
    """
    build = os.path.join(repo, "build")
    os.makedirs(build, exist_ok=True)
    graph = os.path.join(build, "fake-graph.json")
    if targets is not None:
        with open(graph, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"targets": targets, "deps": deps or {}}, handle, ensure_ascii=False, indent=2)
    wrapper = os.path.join(build, "fake-ninja.cmd")
    with open(wrapper, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("@echo off\r\n\"%s\" \"%s\" %%*\r\n" % (PYTHON, FAKE_NINJA))
    return {"MMDM_NINJA": wrapper, "FAKE_NINJA_GRAPH": graph}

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




class PerBinaryStaleGuardTest(unittest.TestCase):
    """★ 票 22 ★ 陈旧判定**按二进制**分别算：合成树 + 假 ninja（不依赖本机有没有 Qt / ninja）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.now = 1700000000.0
        cls.old = cls.now - 3600.0
        cls.newer = cls.now + 120.0

    def _repo_with_gui_source(self, name):
        """一棵"没装 Qt"形状的树：src/main.cpp（旧）+ src/gui/main.cpp（新）+ build/mmdm.exe（现在）。"""
        repo, exe = build_fake_repo(name, exe_mtime=self.now, newest_src_mtime=self.old)
        gui = os.path.join(repo, "src", "gui", "main.cpp")
        os.makedirs(os.path.dirname(gui), exist_ok=True)
        with open(gui, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// 只有 mmdm_gui.exe 会吃它\n")
        os.utime(gui, (self.newer, self.newer))
        return repo, exe, gui

    def test_a_gui_only_source_does_not_stale_the_cli_binary(self):
        """★ 主正例（票 22 的假红）★ src/gui/main.cpp 比 mmdm.exe 新，但**没有二进制消费它**
        （Qt 没装 ⇒ build/mmdm_gui.exe 不存在）⇒ 不许判陈旧 ⇒ rc=0 且用例真的跑。"""
        repo, exe, _gui = self._repo_with_gui_source("gui-not-consumed")
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)
        self.assertIn("构建图", proc.stdout, "这条必须是**问过构建图**才通过的，不是撞运气")
        self.assertNotIn("拒绝在陈旧二进制上跑测试", proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", proc.stdout)

    def test_the_same_source_is_stale_once_a_gui_binary_exists(self):
        """★ 盲区反证 ★ 同一个 src/gui/main.cpp：一旦 build/mmdm_gui.exe 存在 ⇒ **必须红**
        （否则我们只是把假红换成了"拿旧 GUI 二进制跑出假绿"）。删掉它又回到绿。"""
        repo, exe, _gui = self._repo_with_gui_source("gui-consumed")
        gui_exe = os.path.join(repo, "build", "mmdm_gui.exe")
        with open(gui_exe, "wb") as handle:
            handle.write(b"not a real exe; the guard never runs it\n")
        os.utime(gui_exe, (self.now, self.now))
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"],
                                    "mmdm_gui.exe": ["../src/gui/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("mmdm_gui.exe", blob)
        self.assertIn("main.cpp", blob)
        self.assertNotIn("Ran 1 test", blob, "拒绝运行就必须一行用例都没跑（假绿的唯一形态）")
        os.remove(gui_exe)
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", proc.stdout)

    def test_headers_count_as_inputs_via_the_depfile(self):
        """★ 盲区反证 ★ `-t inputs` **看不见头文件**（它只走 build.ninja 声明过的边）：
        头的归属靠 `-t deps`（depfile）。被 depfile 指到的头 ⇒ 红；没有任何 obj 依赖的头 ⇒ 不红。"""
        repo, exe = build_fake_repo("headers", exe_mtime=self.now, newest_src_mtime=self.old)
        head = os.path.join(repo, "src", "core", "scene.h")
        os.makedirs(os.path.dirname(head), exist_ok=True)
        with open(head, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// 被 main.cpp.obj 的 depfile 指着\n")
        os.utime(head, (self.newer, self.newer))
        obj = "src/CMakeFiles/mmdm.dir/main.cpp.obj"
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp", obj]},
                             deps={obj: ["../src/core/scene.h"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("scene.h", blob)
        # 反面：同一个目录里另一个头**没有**出现在任何 depfile 里 ⇒ 不许判陈旧（否则谁都能卡住入口）
        lonely = os.path.join(repo, "src", "core", "lonely.h")
        with open(lonely, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// 没有任何 obj 依赖它（死文件）\n")
        os.utime(lonely, (self.newer + 60.0, self.newer + 60.0))
        os.utime(exe, (self.newer + 300.0, self.newer + 300.0))
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)

    def test_an_unavailable_build_graph_falls_back_conservatively_and_says_so(self):
        """★ 保守回退 ★ 构建图读不到（build.ninja 被改名 / 没装 ninja）⇒ **保守判定**：
        src/ 下非文档文件全算输入 ⇒ 这里必然红，而且**必须打印它试过什么**。"""
        repo, exe, _gui = self._repo_with_gui_source("graph-unavailable")
        env = fake_ninja_env(repo, None)          # targets=None ⇒ 不写图 ⇒ 替身报"加载失败"
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("构建图", blob)
        self.assertIn("保守", blob)
        self.assertIn("试过", blob)
        self.assertIn("fake-ninja", blob, "要说清它试过的**是哪条命令**")

    def test_a_broken_graph_does_not_block_a_tree_that_is_actually_fresh(self):
        """反面：构建图读不到、而且**没有任何 src 文件比 exe 新** ⇒ 不拦（保守 ≠ 一律拦）；
        但理由必须**明说**是保守判定，不许冒充"确认不新鲜"。"""
        repo, exe = build_fake_repo("graph-unavailable-fresh", exe_mtime=self.now,
                                    newest_src_mtime=self.old)
        env = fake_ninja_env(repo, None)
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)
        self.assertIn("保守", proc.stdout)
        self.assertIn("Ran 1 test", proc.stdout)



    def test_a_silent_empty_depfile_is_not_taken_for_ok(self):
        """★ 盲区反证（实测踩到过）★ @BT@build/.ninja_deps@BT@ 不在时 @BT@ninja -t deps@BT@ **rc=0 但一行都没有**
        （不是报错）⇒「头文件归谁」这时未知 ⇒ 必须退成保守（宁可拦），不许冒充「确认不新鲜」。"""
        repo, exe, _gui = self._repo_with_gui_source("silent-empty-deps")
        obj = "src/CMakeFiles/mmdm.dir/main.cpp.obj"
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp", obj]})   # 没有 deps 段 ⇒ -t deps 空
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("保守", blob)
        self.assertIn("头文件归", blob, "要说清为什么退成保守，别默默放过")


    def _repo_with_a_foreign_gui_exe(self, name, cli_src_newer=False):
        """一棵「上一次带 Qt 配过、这次 GUI 是 OFF」形状的树：build/mmdm_gui.exe 在盘上但**不在图里**。"""
        repo, exe, _gui = self._repo_with_gui_source(name)
        gui_exe = os.path.join(repo, "build", "mmdm_gui.exe")
        with open(gui_exe, "wb") as handle:
            handle.write(b"left over from another configuration\n")
        os.utime(gui_exe, (self.now, self.now))
        if cli_src_newer:
            main_cpp = os.path.join(repo, "src", "main.cpp")
            os.utime(main_cpp, (self.newer + 30.0, self.newer + 30.0))
        return repo, exe, gui_exe

    def test_a_binary_from_another_configuration_is_not_guarded_but_warns(self):
        """★ 本票核心（第二种假红）★ build/mmdm_gui.exe 在盘上，但 @BT@-t inputs@BT@ 报 unknown target
        （= 这次配置 GUI 是 OFF，它是上一次带 Qt 配置留下的产物）⇒ **不许判陈旧**（否则 src/gui/** 一改
        就永久挡住整批用例），但**必须**有一条 [WARN] 点名那个文件与原因 —— 绝不静默忽略。"""
        repo, exe, _gui_exe = self._repo_with_a_foreign_gui_exe("foreign-gui")
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[INFO] 陈旧检查通过", proc.stdout)
        self.assertIn("Ran 1 test", proc.stdout)
        self.assertNotIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("[WARN]", blob)
        self.assertIn("mmdm_gui.exe", blob)
        self.assertIn("不是当前构建图的 target", blob)
        self.assertIn("unknown target", blob, "要说清是 ninja 这么说的")
        self.assertIn("不参与陈旧判定", blob)
        self.assertIn("未判", blob, "汇总里也要标明它没被判过")

    def test_a_foreign_binary_does_not_shadow_a_real_staleness(self):
        """反面：foreign 的只是**它自己**不判，不许把别的二进制的真陈旧一起放过去。"""
        repo, exe, _gui_exe = self._repo_with_a_foreign_gui_exe("foreign-gui-stale", cli_src_newer=True)
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("拒绝在陈旧二进制上跑测试", blob)
        self.assertIn("main.cpp", blob)
        self.assertNotIn("Ran 1 test", blob, "拒绝运行就必须一行用例都没跑")
        self.assertIn("[WARN]", blob, "即使拒绝了，也要说清哪个产物没被判")
        self.assertIn("mmdm_gui.exe", blob)

    def test_a_graph_that_knows_nothing_is_conservative_not_foreign(self):
        """★ 两种「unknown target」必须分清 ★ 图**有别的节点**而不含这个 exe = 确定的事实（foreign）；
        图**一个节点都没有**（build.ninja 空的 / 被改坏）= 「我不知道」⇒ 保守（宁可拦）。"""
        repo, exe, _gui = self._repo_with_gui_source("empty-graph")
        env = fake_ninja_env(repo, {})          # 图文件在，但里面没有任何 target / 节点
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("保守", blob)
        self.assertIn("一个节点都没有", blob)
        self.assertNotIn("不是当前构建图的 target", blob, "这不叫 foreign，别混")

class RealBuildGraphTest(unittest.TestCase):
    """真仓库上的两件事：① 构建图把源/头**按二进制**分对；② census（后缀 + **目录**）逼人做决定。"""

    def test_the_real_graph_attributes_sources_and_headers_per_binary(self):
        """★ 不 skip ★ 有构建图就核对它（含 depfile 的头）；没有就核对"保守回退"的形态。"""
        src = os.path.join(ROOT, "src")
        graph = run_all.BuildGraph(os.path.join(ROOT, "build"))
        status, nodes, note = graph.inputs_for("mmdm.exe")
        if status != "ok":
            # 本机没有可用构建图：如实登记"退化成保守"，并断言它**说清了自己试过什么**
            self.assertIn(status, ("unavailable", "unknown-target"), note)
            self.assertTrue(graph.ninja_tried or graph.tried, "至少要记账它试过什么")
            _stale, _reason, detail = run_all.check_stale_binary(
                os.path.join(ROOT, "build", "mmdm.exe"), src, os.path.join(ROOT, "build"), graph=graph)
            self.assertTrue(detail["binaries"])
            self.assertTrue(all(check["mode"] == "conservative" for check in detail["binaries"]),
                            "构建图拿不到时必须保守，而不是当成'确认不新鲜'")
            return

        def has(suffix):
            wanted = os.path.normcase(os.path.join(ROOT, suffix))
            return any(os.path.normcase(os.path.normpath(path)) == wanted for path in nodes)

        self.assertTrue(has(os.path.join("src", "cli", "main.cpp")), note)
        self.assertTrue(has(os.path.join("src", "core", "scene.h")),
                        "-t inputs 看不见头：头必须从 -t deps 补进来（%s）" % note)
        self.assertFalse(has(os.path.join("src", "gui", "main.cpp")),
                         "Qt 没装 ⇒ src/gui 不属于 mmdm.exe（这正是票 22 的假红）")

    def test_directory_census_forces_a_decision(self):
        """★ census（票 22：从后缀扩到**目录**）★ src/ 下出现没归类的目录 ⇒ 红；
        登记表还要与**构建图**对得上（不多不少）。"""
        src = os.path.join(ROOT, "src")
        on_disk = {name for name in os.listdir(src) if os.path.isdir(os.path.join(src, name))}
        known = set(run_all.SOURCE_DIR_OWNERS)
        self.assertEqual(sorted(on_disk - known), [],
                         "src/ 下出现了没归类的目录：到 tests/run_all.py 的 SOURCE_DIR_OWNERS 里做决定")
        self.assertEqual(sorted(known - on_disk), [], "登记表里有已经不存在的目录：删掉它")
        build_dir = os.path.join(ROOT, "build")
        graph = run_all.BuildGraph(build_dir)
        checked, unknown = [], []
        if os.path.isdir(build_dir):
            for name in sorted(os.listdir(build_dir)):
                if not name.lower().endswith(".exe"):
                    continue
                status, nodes, note = graph.inputs_for(name)
                if status != "ok":
                    unknown.append("%s（%s：%s）" % (name, status, note))
                    continue
                dirs = {os.path.relpath(path, src).split(os.sep)[0] for path in nodes
                        if run_all.is_under(path, src) and os.path.isfile(path)
                        and not run_all.is_documentation(path)}
                expected = {directory for directory, owners in run_all.SOURCE_DIR_OWNERS.items()
                            if name in owners}
                self.assertEqual(dirs, expected,
                                 "%s 的构建图与 SOURCE_DIR_OWNERS 对不上（图=%s 登记=%s）"
                                 % (name, sorted(dirs), sorted(expected)))
                checked.append(name)
        if checked:
            self.assertIn("mmdm.exe", checked, "至少 mmdm.exe 要在图里被比过，否则这条 census 是空的")
        else:
            # 没有可用构建图：目录登记那两半仍然有效（上面已断言），交叉核对如实登记"没比"
            self.assertTrue(graph.tried or graph.ninja_tried,
                            "没有可用构建图时至少要记账它试过什么：%s" % unknown)
if __name__ == "__main__":
    unittest.main(verbosity=2)
