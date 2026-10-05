#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402

MMDM_CANDIDATES = (os.path.join(support.PORTABLE_EXE_DIR, common.CLI_BUILD_NAME),
                   os.path.join(ROOT, "build", common.CLI_BUILD_NAME))


def cli_path(testcase):
    for path in MMDM_CANDIDATES:
        if os.path.isfile(path):
            return path
    testcase.fail("mmdm.exe not found (tried: %s) -- run mise run build or mise run portable-build first"
                  % "; ".join(MMDM_CANDIDATES))


def run_data_dir(mmdm, env=None, extra=(), cwd=None):
    full = dict(os.environ)
    full.update(env or {})
    return subprocess.run([mmdm, "--data-dir"] + list(extra), cwd=cwd or os.path.dirname(mmdm),
                          env=full, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def field(blob, name):
    for line in blob.splitlines():
        if line.startswith("[INFO] %s:" % name):
            return line.split(":", 1)[1].strip()
    return None


def norm(path):
    return os.path.normcase(os.path.normpath(path)) if path else path


class TheTwoAutomaticPathsTest(unittest.TestCase):
    def test_the_portable_mode_really_puts_data_next_to_the_exe(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "portable"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(field(blob, "data mode"), "portable")
        root = field(blob, "data root")
        self.assertEqual(norm(root), norm(os.path.dirname(mmdm)),
                         "when the portable path is forced the data root must be right next to the exe")
        for name in ("config", "projects", "cache"):
            self.assertTrue(os.path.isdir(os.path.join(root, name)),
                            "the data must really land there: %s was not created" % name)

    def test_the_user_mode_really_lands_under_localappdata(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "user"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(field(blob, "data mode"), "user")
        root = field(blob, "data root")
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.environ.get("USERPROFILE", ""),
                                                             "AppData", "Local")
        self.assertTrue(norm(root).startswith(norm(base)),
                        "when the user directory path is forced the data root must be under %%LOCALAPPDATA%%: %r" % root)

    def test_a_typo_in_the_mode_is_red_and_names_the_value(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "porable"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("porable", blob)

    def test_the_outlet_refuses_extra_arguments(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, extra=["extra"])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--data-dir takes no arguments", blob)


class TheUnwritableCaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="t05-unwritable-")
        self.ro = os.path.join(self.tmp, "ro")
        os.makedirs(self.ro)
        self.mmdm = cli_path(self)
        self.target = os.path.join(self.ro, common.CLI_BUILD_NAME)
        shutil.copyfile(self.mmdm, self.target)

    def tearDown(self):
        self.deny(False)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def deny(self, on):
        action = "/deny" if on else "/remove:d"
        target = "'%s'" % self.ro.replace("'", "''")
        arg = "('{0}:(WD,AD,WA)' -f $env:USERNAME)" if on else "$env:USERNAME"
        script = "icacls %s %s %s" % (target, action, arg)
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def test_a_really_unwritable_directory_falls_back_without_crashing(self):
        rc, blob = self.deny(True)
        self.assertEqual(rc, 0, "icacls did not succeed (this machine has a different permission model): %s" % blob)
        try:
            proc = run_data_dir(self.target, {}, cwd=self.tmp)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0,
                             "an unwritable directory must not crash (rc should be 0):\n%s" % out)
            self.assertEqual(field(out, "data mode"), "user",
                             "when unwritable it must fall back to the user directory:\n%s" % out)
            self.assertIn("[WARN]", out, "the fallback must be visible (one [WARN] says where the data landed):\n%s" % out)
            base = os.environ.get("LOCALAPPDATA") or ""
            if base:
                self.assertTrue(norm(field(out, "data root")).startswith(norm(base)), out)
        finally:
            self.deny(False)
        proc = run_data_dir(self.target, {}, cwd=self.tmp)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertEqual(field(out, "data mode"), "portable",
                         "after the deny is removed it must go back to the portable path (otherwise the case above judges something else):\n%s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
