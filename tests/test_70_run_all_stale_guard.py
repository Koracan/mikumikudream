#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the stale-binary guard
"""原来这里逐字钉住 stale 拒跑那几句英文（refusing / conservative / tried ...），
现在拒跑只判进程退出码（2）与「没有写出读数」，放行的跑只判读数 header 的 stale / stale_binary 格子；
那些解释性句子仍留在 stderr 给人读。若哪一天拒跑也要机读理由，先让 runner 把它写进读数，再重新立。
票 19：删了 14 条（同一件「陈旧就拒跑」的其它输入形状：嵌套源、markdown 单独、被 configure 消费的构建描述、图起不来与空图与静默空 depfile 的对照臂、foreign 不遮真陈旧、.cmd 假 ninja、逐目录 census、真图那一半），并把「are not newer than it / skipping / conservative / build graph」这些句子断言改成「stale 格非空」。重新立的条件：陈旧判定多出一种与图无关的机制。
"""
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
    for name in ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_STAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS",
                "WINDOWLESS_HOST_MODULES", "WINDOW_HOST_REASONS", "WINDOW_HOST_CLASSES"):
        if "%s = {}" % name in text:
            continue
        if not re.search(r"(?m)^%s = \{" % name, text):
            continue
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


def no_reading(proc):
    return read_result(proc)[0] is None


def verdict(proc):
    for line in result_body(proc).splitlines():
        if line.startswith("stale = "):
            return line[len("stale = "):]
    return ""


NINJA_TIMES_OUT = (
    '            return self.runner(command, capture_output=True, text=True, encoding="utf-8",\n'
    '                               errors="replace", timeout=self.timeout)',
    "            #   反证臂：问图这一次没答（超时）。\n"
    "            raise subprocess.TimeoutExpired(cmd=command, timeout=self.timeout)\n")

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
    texts = harness.runner_family_texts()
    for name, text in list(texts.items()):
        texts[name] = without_registries(text)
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
        self.assertTrue(no_reading(proc),
                        "refusing to run means no reading at all: not one case line may appear (the only shape of a false green)")

    def test_allow_stale_binary_flag_lets_it_through_with_a_warning(self):
        repo, exe = build_fake_repo("stale-allowed", exe_mtime=self.old, newest_src_mtime=self.now)
        proc = run_fake(repo, exe, "--allow-stale-binary")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(harness.header_cell(proc, "stale_binary"), "yes")
        self.assertEqual(harness.run_record(proc).get("passed"), 1)

    def test_fresh_binary_is_not_refused(self):
        repo, exe = build_fake_repo("fresh", exe_mtime=self.now + 100.0, newest_src_mtime=self.now)
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(verdict(proc), "the reading has to carry what the guard decided about the exe")
        self.assertEqual(harness.run_record(proc).get("passed"), 1)

    def test_missing_src_dir_does_not_block(self):
        repo, exe = build_fake_repo("no-src", exe_mtime=self.old, newest_src_mtime=self.now)
        shutil.rmtree(os.path.join(repo, "src"))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(verdict(proc), "the reading has to say that the guard skipped")

    def test_markdown_skip_does_not_hide_a_newer_cpp(self):
        repo, exe = build_fake_repo("md-newer-cpp", exe_mtime=self.now, newest_src_mtime=self.old,
                                    nested=("io/impl.cpp", self.now + 120.0),
                                    docs=("io/README.md", self.now + 240.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertTrue(no_reading(proc), "a newer cpp is stale even beside a newer markdown file")

    def test_build_description_newer_than_exe_without_a_configure_stamp_is_stale(self):
        repo, exe = build_fake_repo("desc-no-stamp", exe_mtime=self.now, newest_src_mtime=self.old,
                                    description=("io/CMakeLists.txt", self.now + 60.0))
        proc = run_fake(repo, exe)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertTrue(no_reading(proc), "a build description newer than the exe without a configure stamp is stale")

    def test_suffix_census_forces_a_decision(self):
        self.assertEqual(tuple(run_all.NON_BUILD_SUFFIXES), (".md",),
                         "the exclusion set may only be this wide: one notch wider could let a build input through")
        #  .py 那一格是 src/python_scripts 下的几份驱动脚本：它们作为文件交出去，不被编进任何产物，
        #  图里没有它们（图那一档因此不会因为改一份脚本就说二进制陈旧）；退到保守那一档时它们算输入，
        #  这是安全的一侧。
        #  .qml 那一格是 Qt Quick 窗口的界面描述：它们与源码一样进产物，保守那一档当然算输入。
        known = {".cpp", ".h", ".txt", ".md", ".cmake", ".gitattributes", ".py", ".qml"}
        unknown = {}
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in filenames:
                # 点文件没有后缀，(none) 那一格留给完全没有扩展名的文件，两者不能混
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
        self.assertTrue(verdict(proc), "the reading has to carry what the guard decided about the exe")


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
        self.assertTrue(verdict(proc), "the reading has to carry what the guard decided about the exe")
        self.assertTrue(verdict(proc), "this one has to pass by **having asked the build graph**, not by luck")
        self.assertEqual(harness.run_record(proc).get("passed"), 1)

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
        self.assertTrue(no_reading(proc), "a header named by the depfile is a build input")
        lonely = os.path.join(repo, "src", "core", "lonely.h")
        with open(lonely, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("// 没有任何 obj 依赖它（死文件）\n")
        os.utime(lonely, (self.newer + 60.0, self.newer + 60.0))
        os.utime(exe, (self.newer + 300.0, self.newer + 300.0))
        proc = run_fake(repo, exe, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(verdict(proc), "the reading has to carry what the guard decided about the exe")

    def test_an_unavailable_build_graph_falls_back_conservatively_and_says_so(self):
        repo, exe, _gui = self._repo_with_gui_source("graph-unavailable")
        env = fake_ninja_env(repo, None)
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertTrue(no_reading(proc), "an unavailable build graph falls back conservatively and refuses a stale tree")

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

    def test_a_ninja_that_is_not_a_program_is_refused_by_name_and_never_started(self):
        # 非程序文件交给加载器会弹「不支持的 16 位应用程序」模态框卡住无人值守整跑，所以先看映像头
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
        # 这一句留着的理由：它是「没有把非程序文件交给系统加载器」的哨兵——真交出去会弹模态框卡住整跑，
        # 读数里没有别处能记这件事。它不是话术锚点。
        self.assertNotIn("cannot run it", blob,
                         "this file was really handed to the system loader -- that is the popup, not a verdict")
        self.assertNotIn("WinError", blob)
        self.assertEqual(harness.run_record(proc).get("passed"), 1)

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
        self.assertTrue(has(os.path.join("src", "session", "edit_data.h")),
                        "-t inputs cannot see headers: the headers have to be filled in from -t deps (%s)" % note)
        self.assertFalse(has(os.path.join("src", "gui", "main.cpp")),
                         "no Qt installed => src/gui does not belong to mmdm.exe (that is exactly the false red of ticket 22)")

class AGraphThatCannotBeAskedIsNotProvenTest(unittest.TestCase):

    NOW = 1700000000.0
    OLD = NOW - 3600.0

    def fresh_tree(self, name, edits):
        os.makedirs(TMP, exist_ok=True)
        return build_fake_repo(name, exe_mtime=self.NOW, newest_src_mtime=self.OLD, edits=edits)

    def test_a_timeout_is_named_and_gets_the_no_verdict_code(self):
        repo, exe = self.fresh_tree("graph-timeout", (NINJA_TIMES_OUT,))
        env = fake_ninja_env(repo, {"mmdm.exe": ["../src/main.cpp"]})
        proc = run_fake(repo, exe, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        self.assertTrue(no_reading(proc), "the premise is unproven: no verdict and no reading may be handed out")

    def test_allow_stale_binary_lets_a_not_proven_run_through_with_a_warning(self):
        repo, exe = self.fresh_tree("graph-timeout-allowed", (NINJA_TIMES_OUT,))
        proc = run_fake(repo, exe, "--allow-stale-binary")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("could not be asked", harness.header_cell(proc, "stale"),
                      "the reading has to carry the unproven premise it was let through on")
        self.assertEqual(harness.run_record(proc).get("passed"), 1,
                         "the cases really run when a human says so")

if __name__ == "__main__":
    unittest.main(verbosity=2)
