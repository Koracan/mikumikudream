#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import unittest
import zipfile

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import portable_common as common   # noqa: E402

import tmp_root   # noqa: E402

TMP = tmp_root.tmp_dir("packages")
WHEELS = os.path.join(TMP, "wheels")
MMDM = os.path.join(ROOT, "build", common.CLI_BUILD_NAME)


def norm(text):
    return (text or "").replace("\\", "/")


def wheel(directory, name, version, module_body, extra_files=()):
    """一个够 pip 认得、也够我们的判据读的 wheel：没有网络，也没有索引。"""
    entries = {"%s/__init__.py" % name: module_body + "\nVERSION = %r\n" % version}
    for one in extra_files:
        entries[one] = ""
    entries["%s-%s.dist-info/METADATA" % (name, version)] = ("Metadata-Version: 2.1\nName: %s\nVersion: %s\n"
                                                             % (name, version))
    entries["%s-%s.dist-info/WHEEL" % (name, version)] = (
        "Wheel-Version: 1.0\nGenerator: hand\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
    entries["%s-%s.dist-info/RECORD" % (name, version)] = "".join("%s,,\n" % one for one in entries)
    with zipfile.ZipFile(os.path.join(directory, "%s-%s-py3-none-any.whl" % (name, version)), "w") as archive:
        for arcname, text in entries.items():
            archive.writestr(arcname, text)


class ThePackagesRootTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        probe = subprocess.run([sys.executable, "-m", "pip", "--version"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
        if probe.returncode != 0:
            raise unittest.SkipTest(
                "[SKIP] no pip for %s: '%s -m pip --version' said rc=%d: %s\n"
                "this module installs from hand-made wheels, so it needs the pip the gesture would use; give it one "
                "with 'python -m ensurepip --upgrade', or point $MMDM_PIP_PYTHON at an interpreter that has it."
                % (sys.executable, sys.executable, probe.returncode, (probe.stdout + probe.stderr).strip()))
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(WHEELS)
        wheel(WHEELS, "demo", "1.0", "", extra_files=("demo/only_in_the_old_one.py",))
        wheel(WHEELS, "demo", "2.0", "")
        wheel(WHEELS, "broken", "1.0", "raise ImportError('this tree is not what it says')")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)

    def data_root(self, name):
        path = os.path.join(TMP, "data-" + name)
        os.makedirs(path)
        return path

    def run_mmdm(self, data, args, script=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MMDM_", "PYTHON"))}
        env["MMDM_DATA_DIR"] = data
        env["MMDM_PIP_PYTHON"] = sys.executable
        if script is not None:
            path = os.path.join(data, "script.py")
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(script)
            args = ["python", path]
        return subprocess.run([MMDM] + args, cwd=data, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    def install(self, data, requirements):
        return self.run_mmdm(data, ["packages", "install"] + requirements + ["--", "--no-index", "--find-links", WHEELS])

    def listing(self, data):
        proc = self.run_mmdm(data, ["packages", "list"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc.stdout + proc.stderr

    def test_an_empty_root_says_what_it_holds(self):
        out = self.listing(self.data_root("empty"))
        self.assertIn("requirements: (none)", out)
        self.assertIn("nothing is installed", out)

    def test_a_local_wheel_lands_in_the_root_and_imports_from_it(self):
        data = self.data_root("install")
        proc = self.install(data, ["demo==1.0"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("demo 1.0", self.listing(data),
                      "the root must hold what requirements.txt names, and say which version it is")
        proc = self.run_mmdm(data, None, "import demo\nprint('DEMO', demo.VERSION, demo.__file__)\n")
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("DEMO 1.0", out, out)
        self.assertIn(norm(os.path.join(data, "packages")), norm(out),
                      "the module the script imported must be the one in the root, not another one on this machine: " + out)

    def test_a_tree_that_does_not_import_is_not_swapped_in(self):
        data = self.data_root("refused")
        self.assertEqual(self.install(data, ["demo==1.0"]).returncode, 0, "the first install is the one that must hold")
        proc = self.install(data, ["broken"])
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "a tree whose module does not import must be refused: " + out)
        self.assertIn("broken -> ImportError: this tree is not what it says", out.replace("\r", ""),
                      "the refusal must name the module it could not import, and what it said: " + out)
        self.assertFalse(os.path.isdir(os.path.join(data, "packages", "broken")),
                         "the refused tree must not reach the root: " + out)
        listing = self.listing(data)
        self.assertIn("demo 1.0", listing, "the install that held before must still hold: " + listing)
        self.assertNotIn("broken 1.0", listing, listing)

    def test_a_new_version_replaces_the_whole_tree(self):
        data = self.data_root("rebuild")
        self.assertEqual(self.install(data, ["demo==1.0"]).returncode, 0, "the first install must hold")
        stale = os.path.join(data, "packages", "demo", "only_in_the_old_one.py")
        self.assertTrue(os.path.isfile(stale), "the fixture wheel must really put that file there")
        proc = self.install(data, ["demo==2.0"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(stale),
                         "the root is rebuilt whole: no file of the version that was there may survive")
        proc = self.run_mmdm(data, None, "import demo\nprint('DEMO', demo.VERSION)\n")
        self.assertIn("DEMO 2.0", proc.stdout + proc.stderr, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
