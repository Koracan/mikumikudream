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

    def test_the_licenses_carry_the_pip_texts(self):
        self.assertEqual(support.check_licenses(self.package), [])

    def test_the_cli_uses_the_external_python_prefix(self):
        rc, out, err = support.run_cli(self.package, ["--python-info"], self.work, self.env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        info = dict(line[len("[INFO] "):].split(": ", 1) for line in blob.splitlines()
                    if line.startswith("[INFO] ") and ": " in line)
        self.assertEqual(os.path.normcase(os.path.normpath(info.get("python home", ""))),
                         os.path.normcase(os.path.normpath(self.prefix)), blob)
        self.assertEqual(info.get("python home source"), "system", blob)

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
