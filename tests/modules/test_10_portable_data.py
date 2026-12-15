#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import portable_common as common   # noqa: E402

IS_WINDOWS = common.IS_WINDOWS

MMDM_CANDIDATES = (os.path.join(ROOT, "build", common.CLI_BUILD_NAME),)


def cli_path(testcase):
    for path in MMDM_CANDIDATES:
        if os.path.isfile(path):
            return path
    testcase.fail("%s not found (tried: %s) -- run mise run build or mise run portable-build first"
                  % (common.CLI_BUILD_NAME, "; ".join(MMDM_CANDIDATES)))


def run_data_dir(mmdm, env=None, extra=(), cwd=None):
    full = dict(os.environ)
    full.update(env or {})
    return subprocess.run([mmdm, "--data-dir"] + list(extra), cwd=cwd or os.path.dirname(mmdm),
                          env=full, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def field(blob, name):
    for line in blob.splitlines():
        if line.startswith("[INFO] %s:" % name):
            return line.split(":", 1)[1].strip()
    return None


def norm(path):
    return os.path.normcase(os.path.normpath(path)) if path else path


def user_base():
    """用户态落点的根是平台自己的用户目录：Windows 是 %LOCALAPPDATA%，Linux 是 XDG 数据目录（缺省 ~/.local/share）。"""
    if IS_WINDOWS:
        return (os.environ.get("LOCALAPPDATA")
                or os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "Local"))
    return os.environ.get("XDG_DATA_HOME") or os.path.join(os.environ.get("HOME", ""), ".local", "share")


def assert_under_user_dir(case, out, why):
    """那条判据两平台各自成立：落点必须在平台自己的用户目录下。"""
    base = user_base()
    case.assertTrue(os.path.isabs(base or ""),
                    "the environment names no user directory of this platform (%r): this case cannot say where the"
                    " data must land" % base)
    root = field(out, "data root")
    case.assertTrue(root and norm(root).startswith(norm(os.path.join(base, ""))),
                    "%s the data root must be under this platform's own user directory %r: %r" % (why, base, root))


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

    def test_generic_data_dirs_do_not_create_or_report_packages(self):
        mmdm = cli_path(self)
        root = tempfile.mkdtemp(prefix="t05-data-dirs-")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        proc = run_data_dir(mmdm, {"MMDM_DATA_DIR": root}, cwd=root)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        for name in ("config", "projects", "cache"):
            self.assertTrue(os.path.isdir(os.path.join(root, name)),
                            "the data must really land there: %s was not created" % name)
        self.assertFalse(os.path.exists(os.path.join(root, "packages")),
                         "the generic data dirs must not create packages/:\n" + blob)
        self.assertNotIn("[INFO]   packages dir:", proc.stdout,
                         "the generic data dirs must not report a packages directory:\n" + blob)

    def test_the_user_mode_really_lands_under_the_platform_user_dir(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "user"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(field(blob, "data mode"), "user")
        assert_under_user_dir(self, blob, "when the user directory is forced,")

class TheUnwritableCaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="t05-unwritable-")
        self.ro = os.path.join(self.tmp, "ro")
        os.makedirs(self.ro)
        self.mmdm = cli_path(self)
        self.target = os.path.join(self.ro, common.CLI_BUILD_NAME)
        shutil.copyfile(self.mmdm, self.target)
        if not IS_WINDOWS:
            #  复制不搬权限位，Linux 上复制出来的那份要自己带上可执行位。
            os.chmod(self.target, 0o755)

    def tearDown(self):
        self.deny(False)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def deny(self, on):
        """把这个目录真的变成不可写 / 收回：Linux 收写权限位，Windows 用 icacls 拒写。"""
        if not IS_WINDOWS:
            os.chmod(self.ro, 0o500 if on else 0o700)
            return 0, ""
        action = "/deny" if on else "/remove:d"
        target = "'%s'" % self.ro.replace("'", "''")
        arg = "('{0}:(WD,AD,WA)' -f $env:USERNAME)" if on else "$env:USERNAME"
        script = "icacls %s %s %s" % (target, action, arg)
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def test_a_really_unwritable_directory_falls_back_without_crashing(self):
        rc, blob = self.deny(True)
        self.assertEqual(rc, 0, "the directory could not be made unwritable (this machine has a different permission"
                         " model): %s" % blob)
        try:
            proc = run_data_dir(self.target, {}, cwd=self.tmp)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0,
                             "an unwritable directory must not crash (rc should be 0):\n%s" % out)
            self.assertEqual(field(out, "data mode"), "user",
                             "when unwritable it must fall back to the user directory:\n%s" % out)
            self.assertIn("[WARN]", out, "the fallback must be visible (one [WARN] says where the data landed):\n%s" % out)
            assert_under_user_dir(self, out, "when the exe's directory is unwritable,")
        finally:
            self.deny(False)
        proc = run_data_dir(self.target, {}, cwd=self.tmp)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertEqual(field(out, "data mode"), "portable",
                         "after the deny is removed it must go back to the portable path (otherwise the case above judges something else):\n%s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
