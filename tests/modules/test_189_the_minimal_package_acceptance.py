#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import shutil
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import minimal_support as support


def norm(path):
    return os.path.normcase(os.path.normpath(path))


class TheMinimalPackageTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.archive, cls.package, cls.package_dir = support.pack_package()
        cls.prefix = support.stage_prefix()
        cls.env = support.prefix_env(cls.prefix)
        cls.work = support.work("run")

    def test_the_archive_unpacks_to_the_package_tree(self):
        self.assertEqual(support.check_archive(self.package, self.archive), [])
        self.assertEqual(os.path.basename(self.package), os.path.basename(self.package_dir))
        self.assertTrue(os.path.isdir(self.package_dir))

    def test_the_package_holds_only_the_required_files_and_crt_closure(self):
        self.assertEqual(support.check_layout(self.package), [])

    def test_the_cli_uses_the_external_python_prefix(self):
        rc, out, err = support.run_cli(self.package, ["--python-info"], self.work, self.env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        info = dict(line[len("[INFO] "):].split(": ", 1) for line in blob.splitlines()
                    if line.startswith("[INFO] ") and ": " in line)
        self.assertEqual(os.path.normcase(os.path.normpath(info.get("python home", ""))),
                         os.path.normcase(os.path.normpath(self.prefix)), blob)
        self.assertEqual(info.get("python home source"), "system", blob)
        self.assertNotIn("packages root", blob)

    def test_the_minimal_cli_offers_no_pip_command(self):
        rc, out, err = support.run_cli(self.package, ["--help"], self.work, self.env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        self.assertNotIn("  mmdm pip ", blob)
        data = support.work("no-pip")
        env = support.prefix_env(self.prefix, {"MMDM_DATA_DIR": data})
        rc, out, err = support.run_cli(self.package, ["pip", "--version"], self.work, env)
        blob = out + err
        self.assertNotEqual(rc, 0, "the minimal package dispatched a pip command:\n" + blob)
        self.assertFalse(os.path.exists(os.path.join(data, "packages")),
                         "a refused pip command still created the private packages directory:\n" + blob)

    def test_a_script_imports_from_the_external_user_site(self):
        work = support.work("user-site")
        user_base = os.path.join(work, "user-base")
        os.makedirs(user_base)
        env = support.prefix_env(self.prefix, {"PYTHONUSERBASE": user_base})
        probe = os.path.join(work, "report_user_site.py")
        with open(probe, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import site\nprint('USER_SITE=' + (site.getusersitepackages() or ''))\n")
        rc, out, err = support.run_cli(self.package, ["python", probe], work, env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        lines = [line for line in out.splitlines() if line.startswith("USER_SITE=")]
        self.assertEqual(len(lines), 1, blob)
        user_site = lines[0][len("USER_SITE="):].strip()
        self.assertTrue(user_site, blob)
        self.assertTrue(norm(user_site).startswith(norm(user_base) + os.sep),
                        "the interpreter did not report a user site under PYTHONUSERBASE %r: %r\n%s"
                        % (user_base, user_site, blob))
        os.makedirs(user_site, exist_ok=True)
        marker = os.path.join(user_site, "mmdm_user_site_probe.py")
        with open(marker, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("ORIGIN = 'user-site'\n")
        importer = os.path.join(work, "import_user_site.py")
        with open(importer, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm_user_site_probe, os\n"
                         "print('ORIGIN=' + mmdm_user_site_probe.ORIGIN)\n"
                         "print('MODULE=' + os.path.abspath(mmdm_user_site_probe.__file__))\n")
        rc, out, err = support.run_cli(self.package, ["python", importer], work, env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        self.assertIn("ORIGIN=user-site", out, blob)
        modules = [line for line in out.splitlines() if line.startswith("MODULE=")]
        self.assertEqual(len(modules), 1, blob)
        self.assertEqual(norm(modules[0][len("MODULE="):].strip()), norm(marker), blob)

    def test_the_external_runtime_ignores_stale_private_directories(self):
        work = support.work("stale-private")
        package = os.path.join(work, "package")
        shutil.copytree(self.package, package)
        vendor = os.path.join(package, "python_vendor")
        os.makedirs(vendor)
        with open(os.path.join(vendor, "mmdm_vendor_probe.py"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("ORIGIN = 'vendor'\n")
        data = os.path.join(work, "data")
        packages = os.path.join(data, "packages")
        os.makedirs(packages)
        with open(os.path.join(packages, "mmdm_stale_probe.py"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("ORIGIN = 'stale-packages'\n")
        env = support.prefix_env(self.prefix, {"MMDM_DATA_DIR": data})
        script = os.path.join(work, "lookup.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import importlib.util\n"
                         "for name in ('mmdm_vendor_probe', 'mmdm_stale_probe'):\n"
                         "    spec = importlib.util.find_spec(name)\n"
                         "    print(name + '=' + ('found' if spec is not None else 'absent'))\n")
        rc, out, err = support.run_cli(package, ["python", script], work, env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        self.assertIn("mmdm_vendor_probe=absent", out, blob)
        self.assertIn("mmdm_stale_probe=absent", out, blob)

    def test_running_a_script_creates_no_private_packages_directory(self):
        work = support.work("fresh-data")
        data = os.path.join(work, "data")
        os.makedirs(data)
        env = support.prefix_env(self.prefix, {"MMDM_DATA_DIR": data})
        script = os.path.join(work, "plain.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print('OK')\n")
        rc, out, err = support.run_cli(self.package, ["python", script], work, env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        self.assertFalse(os.path.exists(os.path.join(data, "packages")),
                         "the external runtime touched a private packages directory:\n" + blob)

    def test_the_documents_are_generated_from_the_package_own_api(self):
        self.assertEqual(support.check_documents(self.package, self.work, self.env), [])

    def test_the_stub_matches_the_packaged_cli(self):
        self.assertEqual(support.check_stub(self.package, self.env), [])

    def test_the_mcp_client_runs_a_script_and_the_session_stops(self):
        work = support.work("mcp")
        data = os.path.join(work, "data")
        os.makedirs(data)
        env = support.prefix_env(self.prefix, {"MMDM_DATA_DIR": data})
        stop = (None, "", "")
        try:
            rc, blob, port = support.start_session(self.package, work, env)
            self.assertEqual(rc, 0, blob)
            self.assertIsInstance(port, int, blob)
            script = b"import mmdm\nresult = {'minimal_mcp': True, 'frame': mmdm.ops.state()['frame']}\n"
            rc, out, err = support.run_mcp(self.package, ["run", "-", "--json"], work, env, stdin=script)
            said = out.decode("utf-8", errors="replace") + err.decode("utf-8", errors="replace")
            self.assertEqual(rc, 0, said)
            answer = json.loads(out.decode("utf-8"))
            self.assertEqual(answer.get("status"), "ok", said)
            self.assertEqual(answer.get("result"), {"minimal_mcp": True, "frame": 0}, said)
        finally:
            stop = support.run_cli(self.package, ["--session", "stop"], work, env)
        self.assertEqual(stop[0], 0, (stop[1] + stop[2])[-500:])

    def test_pack_refuses_a_portable_build_directory(self):
        root = os.path.join(support.TMP, "negative")
        shutil.rmtree(root, ignore_errors=True)
        build_dir = os.path.join(root, "build")
        os.makedirs(build_dir)
        self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(build_dir, "CMakeCache.txt"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("MMDM_PORTABLE_BUILD:BOOL=ON\n")
        dist = os.path.join(root, "dist")
        rc, blob = support.run_pack(build_dir, dist)
        archive, package_dir = support.package_paths(dist)
        self.assertNotEqual(rc, 0, blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("MMDM_PORTABLE_BUILD=ON", blob)
        self.assertFalse(os.path.exists(archive))
        self.assertFalse(os.path.exists(package_dir))


if __name__ == "__main__":
    unittest.main(verbosity=2)
