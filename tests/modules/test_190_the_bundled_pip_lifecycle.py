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
from tools.runtime import pip_wheels                    # noqa: E402
import portable_support as support                      # noqa: E402
import tmp_root                                         # noqa: E402

TMP = tmp_root.tmp_dir("the-bundled-pip")
WHEELS = os.path.join(TMP, "wheels")
EMPTY_BIN = os.path.join(TMP, "empty-bin")
SCRIPT = os.path.join(TMP, "read_demo.py")


def norm(text):
    return (text or "").replace("\\", "/").lower()


def write_wheel(directory, name, version):
    entries = {
        "%s/__init__.py" % name: "VERSION = %r\n" % version,
        "%s-%s.dist-info/METADATA" % (name, version):
            "Metadata-Version: 2.1\nName: %s\nVersion: %s\n" % (name, version),
        "%s-%s.dist-info/WHEEL" % (name, version):
            "Wheel-Version: 1.0\nGenerator: hand\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    entries["%s-%s.dist-info/RECORD" % (name, version)] = "".join("%s,,\n" % one for one in entries)
    path = os.path.join(directory, "%s-%s-py3-none-any.whl" % (name, version))
    with zipfile.ZipFile(path, "w") as archive:
        for arcname, text in entries.items():
            archive.writestr(arcname, text)


class TheBundledPipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(WHEELS)
        os.makedirs(EMPTY_BIN)
        write_wheel(WHEELS, "demo", "1.0")
        write_wheel(WHEELS, "demo", "2.0")
        with open(SCRIPT, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import demo\n"
                         "import os\n"
                         "print('DEMO', demo.VERSION, os.path.abspath(demo.__file__))\n")
        _archive, cls.package, _blob = support.package_once(cls)
        cls.cli = os.path.join(os.path.abspath(cls.package), common.CLI_PACKAGE_NAME)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)

    def data_root(self, name):
        path = os.path.join(TMP, "data-" + name)
        os.makedirs(path, exist_ok=True)
        return path

    def run_mmdm(self, data, args):
        env = common.purified_env({"MMDM_DATA_DIR": data})
        env["PATH"] = EMPTY_BIN
        return subprocess.run([self.cli] + list(args), cwd=TMP, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    def test_the_packaged_pip_is_the_bundled_one_and_needs_no_path_python(self):
        proc = self.run_mmdm(self.data_root("version"), ["pip", "--version"])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("pip %s" % pip_wheels.PIN, blob)
        vendor = os.path.join(os.path.abspath(self.package), pip_wheels.VENDOR_DIR_NAME, "pip")
        self.assertIn(norm(vendor), norm(blob),
                      "mmdm pip did not report the package's own python_vendor/pip as its source: " + blob)

    def test_an_offline_wheel_installs_lists_shows_freezes_checks_upgrades_imports_and_uninstalls(self):
        data = self.data_root("lifecycle")
        install = self.run_mmdm(data, ["pip", "install", "--no-index", "--find-links", WHEELS, "demo==1.0"])
        self.assertEqual(install.returncode, 0, install.stdout + install.stderr)
        listing = self.run_mmdm(data, ["pip", "list"])
        self.assertEqual(listing.returncode, 0, listing.stdout + listing.stderr)
        self.assertIn("demo", listing.stdout)
        self.assertIn("1.0", listing.stdout)
        shown = self.run_mmdm(data, ["pip", "show", "demo"])
        self.assertEqual(shown.returncode, 0, shown.stdout + shown.stderr)
        self.assertIn("demo", shown.stdout)
        self.assertIn("1.0", shown.stdout)
        frozen = self.run_mmdm(data, ["pip", "freeze"])
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        self.assertIn("demo==1.0", frozen.stdout)
        checked = self.run_mmdm(data, ["pip", "check"])
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        script = self.run_mmdm(data, ["python", SCRIPT])
        out = script.stdout + script.stderr
        self.assertEqual(script.returncode, 0, out)
        self.assertIn("DEMO 1.0", out)
        packages = os.path.normcase(os.path.normpath(os.path.join(data, "packages")))
        self.assertIn(norm(packages), norm(out),
                      "demo was not imported from the data root's packages prefix: " + out)
        upgrade = self.run_mmdm(data, ["pip", "install", "--no-index", "--find-links", WHEELS, "--upgrade",
                                      "demo==2.0"])
        self.assertEqual(upgrade.returncode, 0, upgrade.stdout + upgrade.stderr)
        upgraded = self.run_mmdm(data, ["python", SCRIPT])
        self.assertEqual(upgraded.returncode, 0, upgraded.stdout + upgraded.stderr)
        self.assertIn("DEMO 2.0", upgraded.stdout + upgraded.stderr)
        uninstall = self.run_mmdm(data, ["pip", "uninstall", "-y", "demo"])
        self.assertEqual(uninstall.returncode, 0, uninstall.stdout + uninstall.stderr)
        missing = self.run_mmdm(data, ["python", SCRIPT])
        self.assertNotEqual(missing.returncode, 0,
                            "demo still imported after pip uninstall: " + missing.stdout + missing.stderr)
        still = self.run_mmdm(data, ["pip", "--version"])
        self.assertEqual(still.returncode, 0,
                         "the bundled pip stopped working after uninstall: " + still.stdout + still.stderr)

    def test_changing_the_data_root_isolates_environments(self):
        first = self.data_root("isolated-a")
        second = self.data_root("isolated-b")
        install = self.run_mmdm(first, ["pip", "install", "--no-index", "--find-links", WHEELS, "demo==1.0"])
        self.assertEqual(install.returncode, 0, install.stdout + install.stderr)
        present = self.run_mmdm(first, ["python", SCRIPT])
        self.assertEqual(present.returncode, 0, present.stdout + present.stderr)
        absent = self.run_mmdm(second, ["python", SCRIPT])
        self.assertNotEqual(absent.returncode, 0,
                            "the package installed under one MMDM_DATA_DIR was visible under another: "
                            + absent.stdout + absent.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
