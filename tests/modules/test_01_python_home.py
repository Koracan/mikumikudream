#!/usr/bin/env python3
import os
import re
import shutil
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.runtime import python_embed                # noqa: E402
from tools.runtime import verify_python_pin as pin  # noqa: E402
from python_runtime_support import (                   # noqa: E402
    RUNTIME_ENV, copy_the_program, find_runtime, junction, link_or_copy, missing_reason, norm,
    prefix_only_env, run, runtime_library, source_stdlib, stage_partial_prefix,
    stage_prefix, unset_mmdm_env,
)

import product_exe                                  # noqa: E402
import tmp_root

IS_WINDOWS = os.name == "nt"
MMDM = product_exe.cli()
#: 那份最小运行时与它旁边那个程序在包里都叫这个名字（本平台的程序没有后缀）。
EXE_NAME = os.path.basename(MMDM)
TMP = tmp_root.tmp_dir("python-home")
SHARED_LIB_ROOT = tmp_root.tmp_dir("python-home-shared")
#: 几个用例共用的那棵标准库：Windows 是 Lib/，本平台是 lib/pythonX.Y/。
SHARED_LIB = os.path.join(SHARED_LIB_ROOT, "Lib")
STDLIB_SKIP = ("site-packages", "__pycache__", "idlelib", "tkinter", "turtledemo",
               "ensurepip", "pydoc_data", "test", "tests")


def baked_home(root):
    proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=unset_mmdm_env())
    blob = proc.stdout + proc.stderr
    found = re.search(r"baked MMDM_PYTHON_HOME:\s*(\S+)", blob)
    if not found:
        return None, blob
    baked = found.group(1).strip()
    return (None if baked == "(undefined)" else baked), blob


def stage_shared_lib(source):
    """把标准库摆一份共用的：几个暂存的运行时都指向它，这个类只复制一次。"""
    shutil.rmtree(SHARED_LIB_ROOT, ignore_errors=True)
    os.makedirs(SHARED_LIB_ROOT, exist_ok=True)
    shutil.copytree(source_stdlib(source), SHARED_LIB,
                    ignore=shutil.ignore_patterns(*STDLIB_SKIP))
    return SHARED_LIB


def shared_lib():
    if not os.path.isdir(SHARED_LIB):
        raise AssertionError(
            "the shared standard library tree is not there: %s\n"
            "setUpClass stages it (stage_shared_lib) before any case runs; anything that stages a runtime "
            "outside that fixture has to call stage_shared_lib itself." % SHARED_LIB)
    return SHARED_LIB


def stage_runtime(dest, source, make_pth=True, private_lib=False):
    """在 dest 摆一份最小运行时；返回它那份运行时库的文件名。"""
    os.makedirs(dest, exist_ok=True)
    library = runtime_library(source)
    assert library, "the source prefix carries no runtime library: %s" % source
    if not IS_WINDOWS:
        os.makedirs(os.path.join(dest, "lib"), exist_ok=True)
        shutil.copyfile(os.path.join(source, "lib", library), os.path.join(dest, "lib", library))
        stdlib = os.path.join(dest, "lib", python_embed.stdlib_dir_name(source))
        if private_lib:
            shutil.copytree(source_stdlib(source), stdlib)
        else:
            os.symlink(shared_lib(), stdlib, target_is_directory=True)
        return library
    shutil.copyfile(os.path.join(source, "python.exe"), os.path.join(dest, "python.exe"))
    shutil.copyfile(os.path.join(source, library), os.path.join(dest, library))
    lib = os.path.join(dest, "Lib")
    if private_lib:
        shutil.copytree(os.path.join(source, "Lib"), lib)
    else:
        junction(lib, shared_lib())
    pth = library.replace(".dll", "._pth")
    if make_pth and not os.path.isfile(os.path.join(dest, pth)):
        with open(os.path.join(dest, pth), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("Lib\n.\n")
    return library


def stage_prefix_copy(dest, source):
    """在另一个目录摆一份独立前缀（顶层文件复制，Lib 与 DLLs 共用），只靠 PATH 提供库时用它。"""
    return stage_prefix(dest, source, shared_lib())


class PythonHomeIsRelativeToTheExeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("the program under test is not there: %s (run mise run test to build it first)" % MMDM)
        cls.source, cls.lines = find_runtime()
        cls.explicit = os.environ.get(RUNTIME_ENV, "")
        if cls.source is None and not cls.explicit:
            raise unittest.SkipTest(missing_reason(cls.lines))
        cls.addClassCleanup(shutil.rmtree, TMP, ignore_errors=True)
        cls.addClassCleanup(shutil.rmtree, SHARED_LIB_ROOT, ignore_errors=True)
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        stage_shared_lib(cls.source)

    def setUp(self):
        if self.explicit and self.source is None:
            self.fail("$%s points at an incomplete CPython prefix => red (it does not fall back to the automatic candidates):\n%s"
                      % (RUNTIME_ENV, "\n".join(self.lines)))

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def stage(self, name, private_lib=False):
        root = os.path.join(TMP, name)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for item in os.listdir(os.path.dirname(MMDM)):
            low = item.lower()
            if low.startswith("python3") and low.endswith(".dll"):
                link_or_copy(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        copy_the_program(MMDM, os.path.join(root, EXE_NAME))
        shutil.copytree(os.path.join(os.path.dirname(MMDM), "python_scripts"), os.path.join(root, "python_scripts"))
        stage_runtime(os.path.join(root, "python"), self.source, private_lib=private_lib)
        return root


    def test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib(self):
        root = self.stage("clean")
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import sys, json\n"
                         "print(\"VER\", \"%d.%d.%d\" % sys.version_info[:3])\n"
                         "print(\"PREFIX\", sys.prefix)\n"
                         "print(\"JSON_OK\", json.dumps({\"k\": [1, 2, 3]}, sort_keys=True))\n")
        proc = run([os.path.join(root, EXE_NAME), "python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        found = re.search(r"VER (\d+\.\d+(?:\.\d+)?)", blob)
        self.assertIsNotNone(found, "the runtime did not report its own version:\n" + blob)
        self.assertEqual(pin.series_of(found.group(1)), pin.PIN_SERIES,
                         "the series of the minimal runtime next to the exe %s != the pinned series %s:\n%s"
                         % (pin.series_of(found.group(1)), pin.PIN_SERIES, blob))
        self.assertIn("JSON_OK", blob, blob)
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(),
                      "it did not use the runtime next to the exe:\n" + blob)
        baked, _info = baked_home(root)
        self.assertTrue(baked, "a development build should carry a compile-time home, otherwise this case has no resolving power:\n" + blob)
        self.assertNotIn(norm(baked).lower(), norm(proc.stdout).lower(),
                         "but it ran the **compile-time baked home** instead (the minimal runtime next to the exe was not used):\n" + blob)

    def test_a_broken_runtime_next_to_the_exe_is_red_by_name(self):
        root = self.stage("broken")
        runtime = os.path.join(root, "python")
        shutil.rmtree(runtime)
        os.makedirs(runtime)
        with open(os.path.join(runtime, "not-a-runtime.txt"), "w", encoding="ascii") as handle:
            handle.write("this directory is on disk but is not a python runtime\n")
        proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the runtime is unusable yet it is still green:\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn(norm(runtime).lower(), norm(blob).lower(),
                      "if red, it must name that one unusable runtime directory:\n" + blob)
        self.assertIn("[candidate]", blob, "if red, it must list **all** the candidates it looked for:\n" + blob)
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc2 = run([os.path.join(root, EXE_NAME), "python", script],
                    cwd=root, env=unset_mmdm_env())
        blob2 = proc2.stdout + proc2.stderr
        self.assertNotEqual(proc2.returncode, 0, blob2)
        self.assertNotIn("SHOULD NOT RUN", proc2.stdout,
                         "the runtime is unusable yet the script still ran (it silently fell back to the build machine's copy):\n" + blob2)

    def test_an_abi_mismatch_next_to_the_exe_is_red(self):
        root = self.stage("abi")
        runtime = os.path.join(root, "python")
        mismatched = []
        if IS_WINDOWS:
            for item in os.listdir(runtime):
                if item.lower().startswith("python314"):
                    other = item.replace("python314", "python313")
                    os.rename(os.path.join(runtime, item), os.path.join(runtime, other))
                    mismatched.append((item, other))
        else:
            lib = os.path.join(runtime, "lib")
            for item in os.listdir(lib):
                low = item.lower()
                if low.startswith("python3.14") or low.startswith("libpython3.14"):
                    other = item.replace("3.14", "3.13")
                    os.rename(os.path.join(lib, item), os.path.join(lib, other))
                    mismatched.append((item, other))
        self.assertTrue(mismatched, "there is no python314*/python3.14* to modify: %s" % os.listdir(runtime))
        proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the ABI does not match yet it is still green:\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("3.13", blob, "if red, it must name the ABI set it **found**:\n" + blob)
        self.assertIn("3.14", blob, "if red, it must name the **expected** ABI set (the one the exe was compiled against):\n" + blob)

    def test_a_runtime_that_is_not_there_falls_back_visibly(self):
        root = os.path.join(TMP, "no-runtime")
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for item in os.listdir(os.path.dirname(MMDM)):
            low = item.lower()
            if low.startswith("python3") and low.endswith(".dll"):
                link_or_copy(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        copy_the_program(MMDM, os.path.join(root, EXE_NAME))
        proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN]", blob,
                      "the fallback needs a visible notice (silently reusing the build machine path is the failure mode ticket 01 exists to kill)")
        baked, _info = baked_home(root)
        self.assertTrue(baked, "a development build should carry a compile-time home to fall back to:\n" + blob)
        self.assertIn(norm(baked).lower(), norm(blob).lower(),
                      "the fallback notice must name **the compile-time home it fell back to**:\n" + blob)

    def test_a_development_exe_uses_the_installation_of_the_loaded_library(self):
        root = os.path.join(TMP, "system")
        prefix = os.path.join(TMP, "system-prefix")
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        copy_the_program(MMDM, os.path.join(root, EXE_NAME))
        shutil.copytree(os.path.join(os.path.dirname(MMDM), "python_scripts"), os.path.join(root, "python_scripts"))
        stage_prefix_copy(prefix, self.source)
        env = prefix_only_env(prefix)
        proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        home = re.search(r"python home:\s*(.+)", blob)
        source = re.search(r"python home source:\s*(\S+)", blob)
        self.assertIsNotNone(home, blob)
        self.assertIsNotNone(source, blob)
        self.assertEqual(os.path.normcase(os.path.normpath(home.group(1).strip())),
                         os.path.normcase(os.path.normpath(prefix)), blob)
        self.assertEqual(source.group(1).strip(), "system", blob)
        script = ("import _sqlite3, sys, mmdm\n"
                  "print('PREFIX', sys.prefix)\n"
                  "print('SQLITE', _sqlite3.__file__)\n")
        proc2 = run([os.path.join(root, EXE_NAME), "python", "-"], cwd=root, env=env, input=script)
        blob2 = proc2.stdout + proc2.stderr
        self.assertEqual(proc2.returncode, 0, blob2)
        self.assertIn("PREFIX " + prefix, proc2.stdout, blob2)
        self.assertIn(norm(prefix).lower(), norm(proc2.stdout).lower(), blob2)
        self.assertIn("SQLITE ", proc2.stdout, blob2)

    def test_an_explicit_home_override_wins_over_the_loaded_library(self):
        root = os.path.join(TMP, "explicit")
        chosen = os.path.join(TMP, "explicit-chosen")
        on_path = os.path.join(TMP, "explicit-path")
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        copy_the_program(MMDM, os.path.join(root, EXE_NAME))
        shutil.copytree(os.path.join(os.path.dirname(MMDM), "python_scripts"), os.path.join(root, "python_scripts"))
        stage_prefix_copy(chosen, self.source)
        stage_prefix_copy(on_path, self.source)
        env = prefix_only_env(on_path, {"MMDM_PYTHON_HOME": chosen})
        proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        home = re.search(r"python home:\s*(.+)", blob)
        source = re.search(r"python home source:\s*(\S+)", blob)
        self.assertIsNotNone(home, blob)
        self.assertIsNotNone(source, blob)
        self.assertEqual(os.path.normcase(os.path.normpath(home.group(1).strip())),
                         os.path.normcase(os.path.normpath(chosen)), blob)
        self.assertEqual(source.group(1).strip(), "baked", blob)

    def test_a_partial_installation_on_path_is_red_and_not_mixed_with_the_build_prefix(self):
        root = os.path.join(TMP, "partial")
        partial = os.path.join(TMP, "partial-prefix")
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        copy_the_program(MMDM, os.path.join(root, EXE_NAME))
        shutil.copytree(os.path.join(os.path.dirname(MMDM), "python_scripts"), os.path.join(root, "python_scripts"))
        stage_partial_prefix(partial, self.source)
        env = prefix_only_env(partial)
        proc = run([os.path.join(root, EXE_NAME), "--python-info"], cwd=root, env=env)
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "a partial installation on PATH must not be mixed with the build prefix:\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("python home: (none)", blob)
        self.assertIn(norm(partial).lower(), norm(blob).lower(), blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
