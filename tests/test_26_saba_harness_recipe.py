#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import vendor_refs  # noqa: E402

PY = sys.executable
RECIPE = os.path.join(TOOLS, "saba_harness")
VERIFY = os.path.join(TOOLS, "verify_saba_harness.py")
TASK = os.path.join(ROOT, "mise-tasks", "fetch_saba_harness.py")
RECIPE_FILES = ("saba_dump.cpp", "saba_physics_stub.cpp", "CMakeLists.txt",
                "compare_bone_dumps.py", "README.md", "selftest.py", "fidelity.py")


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def tracked(path):
    proc = subprocess.run(["git", "ls-files", "--error-unmatch", path], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode == 0


class SabaRecipeIsInGitTest(unittest.TestCase):
    def test_every_recipe_file_exists_and_is_tracked(self):
        for name in RECIPE_FILES:
            path = os.path.join(RECIPE, name)
            self.assertTrue(os.path.isfile(path), "配方文件不在盘上：%s" % path)
            self.assertTrue(tracked(path),
                            "%s 在盘上但**没有被 git 跟踪** —— 配方必须进版本库，否则删掉就没法重建" % path)

    def test_the_verifier_and_the_task_are_tracked_too(self):
        for path in (VERIFY, TASK):
            self.assertTrue(os.path.isfile(path), "不在盘上：%s" % path)
            self.assertTrue(tracked(path), "没有被 git 跟踪：%s" % path)


class SabaFetchChainTest(unittest.TestCase):
    def test_the_task_calls_the_verifier_in_fetch_mode(self):
        text = read(TASK)
        self.assertIn("verify_saba_harness", text, "the fetch task must call the verifier (the pin lives only there)")
        self.assertIn(".fetch()", text, "the fetch task must go through the fetch path (fetch + deploy + build + verify)")
        self.assertIn("pinned_python", text, "it has to follow the CPython pin discipline of the repository")


    def test_the_pin_lives_in_the_verifier_and_is_a_full_sha(self):
        text = read(VERIFY)
        found = re.search(r"SABA_REV\s*=\s*\"([0-9a-f]{40})\"", text)
        self.assertTrue(found, "SABA_REV must be 40 hexadecimal characters (the pin lives only here)")
        self.assertIn("SABA_URL", text)
        self.assertIn("import vendor_refs", text, "the locating must go through the single implementation")

    def test_vendor_refs_registers_the_harness_and_its_own_fetch_command(self):
        text = read(os.path.join(TOOLS, "vendor_refs.py"))
        self.assertIn("\"saba-harness\"", text, "this one has to be registered in the reference source table")
        self.assertIn("FETCH_COMMANDS", text, "there is exactly one fetch command per reference source")
        self.assertIn("mise run fetch_saba_harness", text)


class SabaDeployedHarnessTest(unittest.TestCase):
    def test_the_verifier_is_green_on_this_machine(self):
        try:
            vendor_refs.require("saba-harness")
        except vendor_refs.VendorRefUnavailable as exc:
            self.skipTest(str(exc))
        proc = subprocess.run([PY, VERIFY], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(0, proc.returncode, out)
        self.assertIn("[OK]", out)

    def test_a_tampered_deployed_copy_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "vendor")
            harness = os.path.join(root, "saba-harness")
            os.makedirs(harness, exist_ok=True)
            for name in RECIPE_FILES:
                shutil.copyfile(os.path.join(RECIPE, name), os.path.join(harness, name))
            source = os.path.join(root, "saba")
            os.makedirs(source, exist_ok=True)
            pin = re.search(r"SABA_REV\s*=\s*\"([0-9a-f]{40})\"", read(VERIFY)).group(1)
            with open(os.path.join(source, "REVISION.txt"), "w", encoding="utf-8") as handle:
                handle.write("origin https://example.invalid/saba.git" + chr(10))
                handle.write("revision " + pin + chr(10))
            open(os.path.join(harness, "saba_dump.exe"), "wb").close()
            env = dict(os.environ)
            env["MMDM_VENDOR_DIR"] = root
            clean = subprocess.run([PY, VERIFY], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
            clean_out = clean.stdout.decode("utf-8", "replace")
            self.assertEqual(0, clean.returncode,
                             "沙箱前提不成立（干净副本就该绿）：" + clean_out)
            with open(os.path.join(harness, "saba_dump.cpp"), "ab") as handle:
                handle.write(b"\n// tampered\n")
            dirty = subprocess.run([PY, VERIFY], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
            dirty_out = dirty.stdout.decode("utf-8", "replace")
            self.assertNotEqual(0, dirty.returncode,
                                "改了一个字节却没红 —— 这条校验是空的：\n" + dirty_out)
            self.assertIn("saba_dump.cpp", dirty_out, "红的时候必须点名是哪个文件：\n" + dirty_out)

    def test_an_explicit_but_broken_vendor_root_is_red_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            env["MMDM_VENDOR_DIR"] = tmp
            proc = subprocess.run(
                [PY, "-c",
                 "import sys; sys.path.insert(0, %r); import vendor_refs;"
                 "vendor_refs.require(\"saba-harness\")" % TOOLS],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            out = proc.stdout.decode("utf-8", "replace")
            self.assertNotEqual(0, proc.returncode, "显式指定却缺必须是红：\n" + out)
            self.assertIn("VendorRefBroken", out)


if __name__ == "__main__":
    unittest.main()
