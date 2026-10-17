#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the stale-binary guard
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_all   # noqa: E402
import run_all_harness as harness  # noqa: E402

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN_ALL = os.path.join(HERE, "run_all.py")
PYTHON = sys.executable
TMP = tmp_root.tmp_dir("d3-stale-guard")

TRIVIAL_TEST = """import unittest


class D3TrivialTest(unittest.TestCase):
    def test_trivial_runs(self):
        self.assertTrue(True)
"""


def without_registries(text):
    """假仓库里没有名单上那些真模块：把这些表清空（它们钉的是本仓的 tests/ 目录，不是这个夹具）。

    类词表一起清空（与 tests/run_all_harness.py 那一份同源）：假仓库只带它自己用的那一类。
    """
    for name in ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_STAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS",
                "WINDOWLESS_HOST_MODULES", "WINDOW_HOST_REASONS", "WINDOW_HOST_CLASSES"):
        if "%s = {}" % name in text:
            continue
        if not re.search(r"(?m)^%s = \{" % name, text):
            continue                          # 这张表不住这一份文件里（窗口那一侧的账住 window_ledger.py）
        text = re.sub(r"(?ms)^%s = \{.*?\n\}" % name, "%s = {}" % name, text, count=1)
        assert "%s = {}" % name in text, "%s was not cleared" % name
    return text


def read_result(proc):
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[FILE] "):
            path = line[len("[FILE] "):].split(" (")[0].strip()
            with open(path, "r", encoding="utf-8") as handle:
                return path, handle.read()
    return None, ""


def result_body(proc):
    _path, body = read_result(proc)
    return body


def verdict(proc):
    for line in result_body(proc).splitlines():
        if line.startswith("stale = "):
            return line[len("stale = "):]
    return ""


#: 反证臂（票 load/03）：问构建图的**那一次尝试**没答 —— 超时。机器忙的时候正是这一条会响，
#: 而它从前被 `except (OSError, subprocess.SubprocessError)` 一起吞掉、降级成「图不可用 ⇒ 保守
#: 判断」（守卫失去牙 = 可能假绿）。注入的是**死法**：不取时间、不等任何秒数，判据判的仍然是
#: runner 对这一种死法的记录。
NINJA_TIMES_OUT = (
    '            return self.runner(command, capture_output=True, text=True, encoding="utf-8",\n'
    '                               errors="replace", timeout=self.timeout)',
    "            #   反证臂：问图这一次没答（超时）。\n"
    "            raise subprocess.TimeoutExpired(cmd=command, timeout=self.timeout)\n")

#: 同一族的另一半：那次尝试**起不来**（OSError）。它也是「问不到」，不是「这台机器上没有东西可问」
#: （那三条前判：ninja 找不到 / 构建目录不在 / 那个文件不能起 —— 它们照旧走保守模式）。
NINJA_WILL_NOT_START = (
    '            return self.runner(command, capture_output=True, text=True, encoding="utf-8",\n'
    '                               errors="replace", timeout=self.timeout)',
    "            #   反证臂：那次尝试起不来。\n"
    "            raise OSError(\"the graph could not be started\")\n")


def build_fake_repo(name, exe_mtime, newest_src_mtime, nested=None, docs=None,
                    description=None, stamp_mtime=None, edits=()):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "tests"))
    os.makedirs(os.path.join(repo, "build"))
    os.makedirs(os.path.join(repo, "src"))
    #   整族一起复制：run_all.py 现在 import 它拆出来的那几层，缺一份就起不来。
    texts = harness.runner_family_texts()
    for name, text in list(texts.items()):
        #   整族都过一遍：窗口那一侧的账住在 window_ledger.py，不只在持有 FULL_TIER_ONLY 的那一份里。
        texts[name] = without_registries(text)
    #   注入**死法**（票 load/03）：改的必须是整族里唯一的那一处，否则夹具当场红。
    harness.write_runner_family(os.path.join(repo, "tests"), harness.apply_edits(texts, edits))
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
    #   **这里没有超时**（本族口径）：一次假仓库的整跑要是卡住了，那是 runner 自己那道停滞检测的
    #   事 —— 判据不该在它旁边再放一道自己的界（界只有一道，而且那一道读的是「整跑有没有在推进」）。
    return subprocess.run([PYTHON, os.path.join(repo, "tests", "run_all.py"),
                           "--mmdm", exe, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=repo, env=env)


FAKE_NINJA = os.path.join(HERE, "fake_ninja_for_tests", "fake_ninja.py")


def fake_ninja_env(repo, targets, deps=None):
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
        cls.now = 1700000000.0
        cls.old = cls.now - 3600.0

    def test_stale_binary_is_refused_by_default(self):
        repo, exe = build_fake_repo("stale", exe_mtime=self.old, newest_src_mtime=self.now)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, "a stale binary has to give rc=2 (neither 0 nor 1): %r" % (proc.stdout,))
        blob = proc.stdout + proc.stderr
        self.assertIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("mise run test", blob)
        self.assertIn("--allow-stale-binary", blob)
        self.assertIn("main.cpp", blob, "it has to name the newest file under src")
        self.assertNotIn("Ran 1 test", blob, "refusing to run means not one test line may appear (the only shape of a false green)")
        self.assertNotIn("[RESULT]", proc.stdout, "refusing to run means there must be no summary line")

    def test_stale_check_walks_src_recursively(self):
        repo, exe = build_fake_repo("stale-nested", exe_mtime=self.now,
                                    newest_src_mtime=self.old,
                                    nested=("deep/nested/late.cpp", self.now + 60.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        self.assertIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("late.cpp", blob)

    def test_allow_stale_binary_flag_lets_it_through_with_a_warning(self):
        repo, exe = build_fake_repo("stale-allowed", exe_mtime=self.old, newest_src_mtime=self.now)
        proc = run_fake(repo, exe, "--allow-stale-binary")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[WARN] stale binary", proc.stderr)
        self.assertIn("Ran 1 test", result_body(proc))
        self.assertIn("[RESULT] passed 1, failed 0", proc.stdout)

    def test_fresh_binary_is_not_refused(self):
        repo, exe = build_fake_repo("fresh", exe_mtime=self.now + 100.0, newest_src_mtime=self.now)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))
        self.assertNotIn("refusing to run the tests on a stale binary", proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", result_body(proc))

    def test_missing_src_dir_does_not_block(self):
        repo, exe = build_fake_repo("no-src", exe_mtime=self.old, newest_src_mtime=self.now)
        shutil.rmtree(os.path.join(repo, "src"))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("skipping the staleness check", verdict(proc))

    def test_markdown_under_src_is_not_a_build_input(self):
        repo, exe = build_fake_repo("md-newer", exe_mtime=self.now, newest_src_mtime=self.old,
                                    docs=("io/README.md", self.now + 120.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))
        self.assertNotIn("refusing to run the tests on a stale binary", proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", result_body(proc))

    def test_markdown_skip_does_not_hide_a_newer_cpp(self):
        repo, exe = build_fake_repo("md-newer-cpp", exe_mtime=self.now, newest_src_mtime=self.old,
                                    nested=("io/impl.cpp", self.now + 120.0),
                                    docs=("io/README.md", self.now + 240.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("refusing to run the tests on a stale binary", proc.stdout + proc.stderr)
        self.assertIn("impl.cpp", proc.stdout + proc.stderr)

    def test_build_description_newer_than_exe_without_a_configure_stamp_is_stale(self):
        repo, exe = build_fake_repo("desc-no-stamp", exe_mtime=self.now, newest_src_mtime=self.old,
                                    description=("io/CMakeLists.txt", self.now + 60.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("refusing to run the tests on a stale binary", proc.stdout + proc.stderr)
        self.assertIn("CMakeLists.txt", proc.stdout + proc.stderr)

    def test_build_description_consumed_by_a_configure_is_not_stale(self):
        repo, exe = build_fake_repo("desc-consumed", exe_mtime=self.now, newest_src_mtime=self.old,
                                    description=("io/CMakeLists.txt", self.now + 60.0),
                                    stamp_mtime=self.now + 120.0)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))
        self.assertIn("Ran 1 test", result_body(proc))

    def test_newer_source_next_to_a_consumed_description_is_still_stale(self):
        repo, exe = build_fake_repo("desc-consumed-src", exe_mtime=self.now,
                                    newest_src_mtime=self.old,
                                    nested=("io/impl.cpp", self.now + 30.0),
                                    description=("io/CMakeLists.txt", self.now + 60.0),
                                    stamp_mtime=self.now + 120.0)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("impl.cpp", proc.stdout + proc.stderr)

    def test_suffix_census_forces_a_decision(self):
        self.assertEqual(tuple(run_all.NON_BUILD_SUFFIXES), (".md",),
                         "the exclusion set may only be this wide: one notch wider could let a build input through")
        # .gitattributes: 那树树边上的行尾规则（ADR-0016）。它不在 ninja 图里，但把它当构建输入处理是保守的那一侧（
        # 碰它只可能让守卫说「陈旧」，不可能让它说「带新」），所以这个后缀的推论结论是「已分类，等同常视为构建输入」。
        known = {".cpp", ".h", ".txt", ".md", ".cmake", ".gitattributes"}
        unknown = {}
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in filenames:
                # A dotfile has no splitext suffix, and (none) is the slot this census keeps for a
                # file with no extension at all -- a tree-local .gitattributes is not that, it is a
                # named file whose whole name is the kind. Keep the two apart, or the census can no
                # longer tell them apart.
                suffix = (os.path.splitext(name)[1].lower()
                          or (name.lower() if name.startswith(".") else "(none)"))
                if suffix not in known:
                    unknown[os.path.join(dirpath, name)] = suffix
        self.assertEqual(unknown, {}, "an unclassified suffix showed up under src/, make the call in tests/run_all.py")
        self.assertTrue(run_all.is_build_description(os.path.join("src", "io", "CMakeLists.txt")))
        self.assertTrue(run_all.is_documentation(os.path.join("src", "io", "README.md")))
        self.assertFalse(run_all.is_documentation(os.path.join("src", "io", "vmd_file.h")))

    def test_the_real_test_entry_still_passes_its_own_guard(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--mmdm", os.path.join(ROOT, "build", "mmdm.exe"),
                               "--pattern", "test_zzz_nothing_matches_this.py"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))


class PerBinaryStaleGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.now = 1700000000.0
        cls.old = cls.now - 3600.0
        cls.newer = cls.now + 120.0

    def _repo_with_gui_source(self, name):
        repo, exe = build_fake_repo(name, exe_mtime=self.now, newest_src_mtime=self.old)
        gui = os.path.join(repo, "src", "gui", "main.cpp")
        os.makedirs(os.path.dirname(gui), exist_ok=True)
        with open(gui, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// 只有 mmdm_gui.exe 会吃它\n")
        os.utime(gui, (self.newer, self.newer))
        return repo, exe, gui

    def test_a_gui_only_source_does_not_stale_the_cli_binary(self):
        repo, exe, _gui = self._repo_with_gui_source("gui-not-consumed")
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))
        self.assertIn("build graph", verdict(proc), "this one has to pass by **having asked the build graph**, not by luck")
        self.assertNotIn("refusing to run the tests on a stale binary", proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", result_body(proc))

    def test_the_same_source_is_stale_once_a_gui_binary_exists(self):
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
        self.assertIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("mmdm_gui.exe", blob)
        self.assertIn("main.cpp", blob)
        self.assertNotIn("Ran 1 test", blob, "refusing to run means not one case line may appear (the only shape of a false green)")
        os.remove(gui_exe)
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Ran 1 test", result_body(proc))

    def test_headers_count_as_inputs_via_the_depfile(self):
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
        lonely = os.path.join(repo, "src", "core", "lonely.h")
        with open(lonely, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// 没有任何 obj 依赖它（死文件）\n")
        os.utime(lonely, (self.newer + 60.0, self.newer + 60.0))
        os.utime(exe, (self.newer + 300.0, self.newer + 300.0))
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))

    def test_an_unavailable_build_graph_falls_back_conservatively_and_says_so(self):
        repo, exe, _gui = self._repo_with_gui_source("graph-unavailable")
        env = fake_ninja_env(repo, None)
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("build graph", blob)
        self.assertIn("conservative", blob)
        self.assertIn("tried", blob)
        self.assertIn("fake-ninja", blob, "it has to spell out **which command** it tried")

    def test_a_broken_graph_does_not_block_a_tree_that_is_actually_fresh(self):
        repo, exe = build_fake_repo("graph-unavailable-fresh", exe_mtime=self.now,
                                    newest_src_mtime=self.old)
        env = fake_ninja_env(repo, None)
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("are not newer than it", verdict(proc))
        self.assertIn("conservative", verdict(proc))
        self.assertIn("Ran 1 test", result_body(proc))


    def test_a_silent_empty_depfile_is_not_taken_for_ok(self):
        repo, exe, _gui = self._repo_with_gui_source("silent-empty-deps")
        obj = "src/CMakeFiles/mmdm.dir/main.cpp.obj"
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp", obj]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("conservative", blob)
        self.assertIn("header ownership", blob, "it has to say why it fell back to the conservative mode, not let it slide by silently")


    def _repo_with_a_foreign_gui_exe(self, name, cli_src_newer=False):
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
        repo, exe, _gui_exe = self._repo_with_a_foreign_gui_exe("foreign-gui")
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("are not newer than it", verdict(proc))
        self.assertIn("Ran 1 test", result_body(proc))
        self.assertNotIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("[WARN]", blob)
        self.assertIn("mmdm_gui.exe", blob)
        self.assertIn("is not a target of this build graph", blob)
        self.assertIn("unknown target", blob, "it has to make clear that ninja is the one saying it")
        self.assertIn("does not take part in the staleness verdict", blob)
        self.assertIn("no verdict", verdict(proc), "the summary has to mark it as never judged")

    def test_a_foreign_binary_does_not_shadow_a_real_staleness(self):
        repo, exe, _gui_exe = self._repo_with_a_foreign_gui_exe("foreign-gui-stale", cli_src_newer=True)
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("refusing to run the tests on a stale binary", blob)
        self.assertIn("main.cpp", blob)
        self.assertNotIn("Ran 1 test", blob, "refusing to run means not one case line may appear")
        self.assertIn("[WARN]", blob, "even when it refuses, it has to say which artifact was never judged")
        self.assertIn("mmdm_gui.exe", blob)

    def test_a_graph_that_knows_nothing_is_conservative_not_foreign(self):
        repo, exe, _gui = self._repo_with_gui_source("empty-graph")
        env = fake_ninja_env(repo, {})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("conservative", blob)
        self.assertIn("does not hold a single node", blob)
        self.assertNotIn("is not a target of this build graph", blob, "that is not called foreign, do not mix them up")

    def test_a_ninja_that_is_not_a_program_is_refused_by_name_and_never_started(self):
        # 守卫为什么会去起 ninja：它要问构建图（-t inputs / -t deps）。把一个**不是程序**的文件
        # 交给系统加载器，Windows 会弹「不支持的 16 位应用程序」模态框（Wow64 Emulation Layer
        # 事件 1109），无人值守的整跑就停在那儿等人点确定。所以起之前要先看映像头，自己给判词 ——
        # 判据要的是**守卫的话**，不是加载器的话：后者会留下一句 OSError（WinError 216）。
        repo, exe = build_fake_repo("ninja-not-a-program", exe_mtime=self.now,
                                    newest_src_mtime=self.old)
        bogus = os.path.join(repo, "build", "ninja.exe")
        with open(bogus, "w", encoding="ascii", newline="\r\n") as handle:
            handle.write("fake\n")
        proc = run_fake(repo, exe, env={"MMDM_NINJA": bogus})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("not a program that can be started", verdict(proc),
                      "the guard has to refuse it by name instead of handing it to the loader: %s" % verdict(proc))
        self.assertIn("ninja.exe", verdict(proc))
        self.assertNotIn("cannot run it", blob,
                         "this file was really handed to the system loader -- that is the popup, not a verdict")
        self.assertNotIn("WinError", blob)
        self.assertIn("Ran 1 test", result_body(proc))

    def test_a_cmd_fake_ninja_is_still_started_because_cmd_can_run_scripts(self):
        # 正控：假 ninja 是 .cmd（也不是映像，但 Windows 的 CreateProcess 会拿 cmd 去读它）⇒
        # 上面那一判不许把它一起拒掉，否则整个构建图家族的正控会跟着变红。
        repo, exe = build_fake_repo("ninja-is-a-cmd", exe_mtime=self.now, newest_src_mtime=self.old)
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        self.assertTrue(env["MMDM_NINJA"].lower().endswith(".cmd"))
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("build graph", verdict(proc), "a .cmd stand-in has to be started as before: %s" % verdict(proc))
        self.assertNotIn("not a program that can be started", blob)

class RealBuildGraphTest(unittest.TestCase):
    def test_the_real_graph_attributes_sources_and_headers_per_binary(self):
        src = os.path.join(ROOT, "src")
        graph = run_all.BuildGraph(os.path.join(ROOT, "build"))
        status, nodes, note = graph.inputs_for("mmdm.exe")
        if status != "ok":
            self.assertIn(status, ("unavailable", "unknown-target"), note)
            self.assertTrue(graph.ninja_tried or graph.tried, "it has to account for at least what it tried")
            _stale, _reason, detail = run_all.check_stale_binary(
                os.path.join(ROOT, "build", "mmdm.exe"), src, os.path.join(ROOT, "build"), graph=graph)
            self.assertTrue(detail["binaries"])
            self.assertTrue(all(check["mode"] == "conservative" for check in detail["binaries"]),
                            "when the build graph is unavailable it has to be conservative, not treated as a confirmed freshness")
            return

        def has(suffix):
            wanted = os.path.normcase(os.path.join(ROOT, suffix))
            return any(os.path.normcase(os.path.normpath(path)) == wanted for path in nodes)

        self.assertTrue(has(os.path.join("src", "cli", "main.cpp")), note)
        self.assertTrue(has(os.path.join("src", "core", "scene.h")),
                        "-t inputs cannot see headers: the headers have to be filled in from -t deps (%s)" % note)
        self.assertFalse(has(os.path.join("src", "gui", "main.cpp")),
                         "no Qt installed => src/gui does not belong to mmdm.exe (that is exactly the false red of ticket 22)")

    def test_directory_census_forces_a_decision(self):
        src = os.path.join(ROOT, "src")
        on_disk = {name for name in os.listdir(src) if os.path.isdir(os.path.join(src, name))}
        known = set(run_all.SOURCE_DIR_OWNERS)
        self.assertEqual(sorted(on_disk - known), [],
                         "an unclassified directory showed up under src/: make the call in SOURCE_DIR_OWNERS in tests/run_all.py")
        self.assertEqual(sorted(known - on_disk), [], "the registry holds a directory that no longer exists: delete it")
        build_dir = os.path.join(ROOT, "build")
        graph = run_all.BuildGraph(build_dir)
        checked, unknown = [], []
        if os.path.isdir(build_dir):
            for name in sorted(os.listdir(build_dir)):
                if not name.lower().endswith(".exe"):
                    continue
                status, nodes, note = graph.inputs_for(name)
                if status != "ok":
                    unknown.append("%s (%s: %s)" % (name, status, note))
                    continue
                dirs = {os.path.relpath(path, src).split(os.sep)[0] for path in nodes
                        if run_all.is_under(path, src) and os.path.isfile(path)
                        and not run_all.is_documentation(path)}
                expected = {directory for directory, owners in run_all.SOURCE_DIR_OWNERS.items()
                            if name in owners}
                self.assertEqual(dirs, expected,
                                 "the build graph of %s does not line up with SOURCE_DIR_OWNERS (graph=%s registry=%s)"
                                 % (name, sorted(dirs), sorted(expected)))
                checked.append(name)
        if checked:
            self.assertIn("mmdm.exe", checked, "mmdm.exe at least has to have been compared through the graph, otherwise this census is empty")
        else:
            self.assertTrue(graph.tried or graph.ninja_tried,
                            "with no usable build graph it has to account for at least what it tried: %s" % unknown)


class AGraphThatCannotBeAskedIsNotProvenTest(unittest.TestCase):
    """**问不到图 ≠ 图不可用**（票 load/03）：一次「没证出来」必须**具名**，而且不许静默降级。

    它把哪两种结局分开：①**问到了**图（那时守卫按图判，陈旧与否都是证出来的）与②**没问到**
    （这一次尝试失败了 —— 超时 / 起不来）。②从前落进「图不可用 ⇒ 保守判断」，于是机器一忙守卫就
    失去牙（证不出 = 可能假绿）；现在它是**具名的未判定**：整跑自己那个「没产出判定」的码，
    判词带上理由与试过的每一条路径，一个模块都不跑。

    死法是**按构造**注入的（改假仓库里 runner 副本的那一行）：它不取时间、不等任何秒数 ——
    判据等的是一个可判事件（子进程结束），不设自己的界，也不重试。
    """

    NOW = 1700000000.0
    OLD = NOW - 3600.0

    def fresh_tree(self, name, edits):
        os.makedirs(TMP, exist_ok=True)
        return build_fake_repo(name, exe_mtime=self.NOW, newest_src_mtime=self.OLD, edits=edits)

    def test_a_timeout_is_named_and_gets_the_no_verdict_code(self):
        repo, exe = self.fresh_tree("graph-timeout", (NINJA_TIMES_OUT,))
        #   那一句判词要报出**这次试过的那条命令**：夹具里它正是那个假 ninja 的包装。
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        #   ①码：这一次**没有判定**（不是 0 —— 那是静默降级；也不是 2 —— 那是「证明陈旧」那种拒跑）。
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        #   ②具名：这**一次没证出来**这件事、理由（那次尝试没答 + 多久没答）、以及试过的每一条路径。
        self.assertIn("this run produced no verdict", blob)
        self.assertIn("the build graph could not be asked", blob)
        self.assertIn("did not answer within", blob)
        self.assertIn("TimeoutExpired", blob)
        self.assertIn("fake-ninja", blob, "it has to spell out **which command** it tried")
        #   ③一个模块都没跑，也不许长得像「证明陈旧」那一次。
        self.assertNotIn("Ran 1 test", blob, "the premise is unproven: no verdict may be handed out")
        self.assertNotIn("refusing to run the tests on a stale binary", blob)
        self.assertNotIn("[RESULT]", proc.stdout, "there is no run to summarise")

    def test_a_graph_that_cannot_be_started_is_the_same_named_shape(self):
        repo, exe = self.fresh_tree("graph-will-not-start", (NINJA_WILL_NOT_START,))
        proc = run_fake(repo, exe)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        self.assertIn("could not be started", blob)
        self.assertIn("the build graph could not be asked", blob)
        self.assertNotIn("Ran 1 test", blob)

    def test_allow_stale_binary_lets_a_not_proven_run_through_with_a_warning(self):
        """放行那条口子与陈旧那一次同形：人明确说了「我知道我在干什么」，而**判词里说得清清楚楚**。"""
        repo, exe = self.fresh_tree("graph-timeout-allowed", (NINJA_TIMES_OUT,))
        proc = run_fake(repo, exe, "--allow-stale-binary")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN]", blob)
        self.assertIn("the build graph could not be asked", blob)
        self.assertIn("verdicts of the current sources", blob)
        self.assertIn("Ran 1 test", result_body(proc), "the cases really run when a human says so")

    def test_a_graph_that_answers_is_still_judged_by_the_graph(self):
        """正控：同一棵新鲜的树、图**答得出来** ⇒ 绿，而且判词说它是**按图**判的。"""
        repo, exe = build_fake_repo("graph-answers", exe_mtime=self.NOW, newest_src_mtime=self.OLD)
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("build graph", verdict(proc))
        self.assertNotIn("could not be asked", blob)
        self.assertIn("Ran 1 test", result_body(proc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
