#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import verify_python_pin as pin  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("python-home")
SHARED_LIB_ROOT = tmp_root.tmp_dir("python-home-shared")
SHARED_LIB = os.path.join(SHARED_LIB_ROOT, "Lib")
RUNTIME_ENV = "MMDM_PYTHON_RUNTIME"


def run(argv, cwd=None, env=None):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd, env=env)


def unset_mmdm_env(extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("MMDM_") and not k.startswith("PYTHON")}
    env.update(extra or {})
    return env


def norm(text):
    return (text or "").replace("\\", "/")


def runtime_candidates():
    return [("$%s" % RUNTIME_ENV, os.environ.get(RUNTIME_ENV, "")),
            ("the interpreter prefix running this suite (one from the pinned series)", os.path.dirname(os.path.abspath(sys.executable)))]


def library_dll(prefix):
    if not os.path.isdir(prefix):
        return None
    for name in os.listdir(prefix):
        low = name.lower()
        if low.startswith("python3") and low.endswith(".dll") and low != "python3.dll":
            return name
    return None


def find_runtime():
    lines = []
    explicit = os.environ.get(RUNTIME_ENV, "")
    for label, path in runtime_candidates():
        if not path:
            lines.append("[SKIP]   %s: not set" % label)
            continue
        has_exe = os.path.isfile(os.path.join(path, "python.exe"))
        has_lib = os.path.isdir(os.path.join(path, "Lib"))
        has_dll = library_dll(path) is not None
        usable = has_exe and has_lib and has_dll
        lines.append("[SKIP]   %s: %s (python.exe=%s, Lib/=%s, python3XX.dll=%s)"
                     % (label, path, "present" if has_exe else "absent", "present" if has_lib else "absent",
                        "present" if has_dll else "absent"))
        if label.startswith("$"):
            if path and not usable:
                return None, lines + ["[SKIP]   explicitly given but incomplete => the caller turns red, it does not fall back to the automatic candidates"]
            if usable:
                return path, lines
            continue
        if usable:
            return path, lines
    return None, lines


def baked_home(root):
    proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
    blob = proc.stdout + proc.stderr
    found = re.search(r"baked MMDM_PYTHON_HOME:\s*(\S+)", blob)
    if not found:
        return None, blob
    baked = found.group(1).strip()
    return (None if baked == "(undefined)" else baked), blob


def missing_reason(lines):
    return ("no CPython prefix that can build a \"minimal runtime\" was found (the prefix needs python.exe, Lib/ and python3XX.dll all at once).\n"
            "the candidates tried, in lookup order:\n" + "\n".join(lines) + "\n"
            "how to get it back: run with an interpreter from the pinned series (%s), or give $%s=<prefix> explicitly; "
            "the pinned series is in tools/verify_python_pin.py (= %s).") % (sys.executable, RUNTIME_ENV, pin.PIN_SERIES)


def junction(link, target):
    """符号链接要 SeCreateSymbolicLinkPrivilege（管理员或开发者模式），目录联接不要；硬链接不能跨卷（前缀在 C:、暂存目录在 D:）"""
    if not os.path.isdir(target):
        raise AssertionError("mklink /J: the target is not a directory: %s" % target)
    if os.path.lexists(link):
        if os.path.realpath(link) == os.path.realpath(target):
            return "already a junction to %s" % target
        raise AssertionError("mklink /J: refusing to drop a junction onto something that is already there: %s" % link)
    proc = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "mklink", "/J", link, target],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("mklink /J failed: rc=%d, %s -> %s\n%s"
                             % (proc.returncode, link, target, proc.stdout + proc.stderr))
    if os.path.realpath(link) != os.path.realpath(target):
        raise AssertionError("mklink /J said rc=0 but %s does not resolve to %s" % (link, target))
    return proc.stdout.strip()


def stage_shared_lib(source):
    shutil.rmtree(SHARED_LIB_ROOT, ignore_errors=True)
    os.makedirs(SHARED_LIB_ROOT, exist_ok=True)
    shutil.copytree(os.path.join(source, "Lib"), SHARED_LIB)
    return SHARED_LIB


def shared_lib():
    if not os.path.isdir(SHARED_LIB):
        raise AssertionError(
            "the shared Lib tree is not there: %s\n"
            "setUpClass stages it (stage_shared_lib) before any case runs; anything that stages a runtime "
            "outside that fixture has to call stage_shared_lib itself." % SHARED_LIB)
    return SHARED_LIB


def stage_runtime(dest, source, make_pth=True, private_lib=False):
    os.makedirs(dest, exist_ok=True)
    dll = library_dll(source)
    assert dll, "the source prefix has no python3XX.dll: %s" % source
    shutil.copyfile(os.path.join(source, "python.exe"), os.path.join(dest, "python.exe"))
    shutil.copyfile(os.path.join(source, dll), os.path.join(dest, dll))
    lib = os.path.join(dest, "Lib")
    if private_lib:
        shutil.copytree(os.path.join(source, "Lib"), lib)
    else:
        junction(lib, shared_lib())
    pth = dll.replace(".dll", "._pth")
    if make_pth and not os.path.isfile(os.path.join(dest, pth)):
        with open(os.path.join(dest, pth), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("Lib\n.\n")
    return dll


@unittest.skipUnless(os.name == "nt", "ticket 01's relative location only holds on Windows (this repo's packaging scope)")
class PythonHomeIsRelativeToTheExeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("the mmdm.exe under test is not there: %s (run mise run test to build it first)" % MMDM)
        cls.source, cls.lines = find_runtime()
        cls.explicit = os.environ.get(RUNTIME_ENV, "")
        if cls.source is None and not cls.explicit:
            raise unittest.SkipTest(missing_reason(cls.lines))
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        stage_shared_lib(cls.source)

    def setUp(self):
        if self.explicit and self.source is None:
            self.fail("$%s points at an incomplete CPython prefix => red (it does not fall back to the automatic candidates):\n%s"
                      % (RUNTIME_ENV, "\n".join(self.lines)))

    def stage(self, name, private_lib=False):
        root = os.path.join(TMP, name)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for item in os.listdir(os.path.dirname(MMDM)):
            low = item.lower()
            if low.startswith("python3") and low.endswith(".dll"):
                shutil.copyfile(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        shutil.copyfile(MMDM, os.path.join(root, "mmdm.exe"))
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
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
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

    def test_python_info_says_which_runtime_and_where_it_looked(self):
        root = self.stage("info")
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: portable", blob, blob)
        self.assertIn("python abi: ", blob, blob)
        self.assertIn("baked MMDM_PYTHON_HOME:", blob, blob)
        self.assertIn("[candidate]", blob, "the candidate table must be printed line by line (including the ones looked for but absent):\n" + blob)
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(), blob)
        self.assertNotIn("[TRACE]", blob)

    def test_the_flag_rejects_an_extra_argument(self):
        proc = run([MMDM, "--python-info", "extra"], env=unset_mmdm_env())
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--python-info takes no arguments", proc.stderr)

    def test_the_pth_file_is_named_after_the_abi(self):
        root = self.stage("pth-name")
        runtime = os.path.join(root, "python")
        renamed = []
        for item in os.listdir(runtime):
            if item.lower().endswith("._pth"):
                other = item.replace("314", "313")
                os.rename(os.path.join(runtime, item), os.path.join(runtime, other))
                renamed.append(other)
        self.assertTrue(renamed,
                        "the runtime taken from has no ._pth (this case builds its counter-proof on it): %s" % os.listdir(runtime))
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "._pth was renamed to a different ABI yet it still ran: %s" % blob)
        self.assertNotIn("SHOULD NOT RUN", proc.stdout, blob)

    def test_the_pth_contents_take_effect_over_the_stock_paths(self):
        root = self.stage("pth-effects")
        runtime = os.path.join(root, "python")
        pth = [n for n in os.listdir(runtime) if n.lower().endswith("._pth")]
        self.assertTrue(pth, "the runtime taken from has no ._pth: %s" % os.listdir(runtime))
        with open(os.path.join(runtime, pth[0]), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("no-such-lib-dir\n")
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0,
                        "._pth points at a place that does not exist, yet the standard library was still found (so ._pth did not take effect):\n" + blob)
        self.assertNotIn("SHOULD NOT RUN", proc.stdout, blob)


    def test_a_broken_runtime_next_to_the_exe_is_red_by_name(self):
        root = self.stage("broken")
        runtime = os.path.join(root, "python")
        shutil.rmtree(runtime)
        os.makedirs(runtime)
        with open(os.path.join(runtime, "not-a-runtime.txt"), "w", encoding="ascii") as handle:
            handle.write("this directory is on disk but is not a python runtime\n")
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the runtime is unusable yet it is still green:\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn(norm(runtime).lower(), norm(blob).lower(),
                      "if red, it must name that one unusable runtime directory:\n" + blob)
        self.assertIn("[candidate]", blob, "if red, it must list **all** the candidates it looked for:\n" + blob)
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc2 = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                    cwd=root, env=unset_mmdm_env())
        blob2 = proc2.stdout + proc2.stderr
        self.assertNotEqual(proc2.returncode, 0, blob2)
        self.assertNotIn("SHOULD NOT RUN", proc2.stdout,
                         "the runtime is unusable yet the script still ran (it silently fell back to the build machine's copy):\n" + blob2)

    def test_an_abi_mismatch_next_to_the_exe_is_red(self):
        root = self.stage("abi")
        runtime = os.path.join(root, "python")
        mismatched = []
        for item in os.listdir(runtime):
            if item.lower().startswith("python314"):
                other = item.replace("python314", "python313")
                os.rename(os.path.join(runtime, item), os.path.join(runtime, other))
                mismatched.append((item, other))
        self.assertTrue(mismatched, "there is no python314* to modify: %s" % os.listdir(runtime))
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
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
                shutil.copyfile(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        shutil.copyfile(MMDM, os.path.join(root, "mmdm.exe"))
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: baked", blob, blob)
        self.assertIn("[WARN]", blob,
                      "the fallback needs a visible notice (silently reusing the build machine path is the failure mode ticket 01 exists to kill)")
        baked, _info = baked_home(root)
        self.assertTrue(baked, "a development build should carry a compile-time home to fall back to:\n" + blob)
        self.assertIn(norm(baked).lower(), norm(blob).lower(),
                      "the fallback notice must name **the compile-time home it fell back to**:\n" + blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
