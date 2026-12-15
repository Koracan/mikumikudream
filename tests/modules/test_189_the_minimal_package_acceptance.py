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

from tools.packaging.pack_common import SCRIPT_PACKAGE_DIR   # noqa: E402
from tools.portable import portable_common as common          # noqa: E402
from tools.runtime import python_embed                        # noqa: E402
import minimal_support as support                             # noqa: E402
import tmp_root                                               # noqa: E402


def info_field(blob, name):
    prefix = "[INFO] %s: " % name
    for line in (blob or "").splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return None


def printed_fields(blob):
    found = {}
    for line in (blob or "").splitlines():
        name, _, value = line.partition(" ")
        if name.isupper():
            found[name] = value.strip()
    return found


def normpath(text):
    return os.path.normcase(os.path.normpath(text))


class TheMinimalArchiveTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.archive, cls.package, cls.package_dir, cls.blob = support.package()

    def test_the_archive_holds_one_named_root_and_the_unpacked_tree(self):
        rc, lines = support.check_archive(self.package, self.archive)
        self.assertEqual(rc, 0, "\n".join(lines))
        expected = support.package_name()
        self.assertEqual(os.path.basename(self.package), expected)
        self.assertEqual(os.path.basename(self.package_dir), expected)
        self.assertTrue(os.path.isdir(self.package_dir),
                        "the package directory beside the archive is missing: %s" % self.package_dir)

    def test_the_package_holds_exactly_what_a_minimal_package_promises(self):
        rc, lines = support.check_layout(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))


class TheMinimalRuntimePrefixTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _archive, cls.package, _package_dir, _blob = support.package()
        cls.env = support.prefix_env()

    def work(self, name):
        path = support.work_root(name)
        os.makedirs(os.path.join(path, "data"), exist_ok=True)
        return path

    def test_the_unpacked_cli_uses_the_independent_python_prefix(self):
        work = self.work("python-info")
        rc, out, err = support.run_the_cli(self.package, ["--python-info"], work, self.env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        prefix = support.runtime_prefix()
        home = info_field(blob, "python home")
        self.assertIsNotNone(home, blob)
        self.assertEqual(normpath(home), normpath(prefix),
                         "the unpacked CLI did not resolve the independent prefix on PATH/LD_LIBRARY_PATH:%s" % blob)
        self.assertEqual(info_field(blob, "python home source"), "system", blob)
        self.assertEqual(info_field(blob, "python abi"), python_embed.SERIES, blob)
        baked = info_field(blob, "baked MMDM_PYTHON_HOME")
        self.assertIsNotNone(baked, blob)
        self.assertNotEqual(normpath(baked or ""), normpath(prefix),
                            "the staged prefix has to be independent of the build-time baked home:%s" % blob)

    def test_the_unpacked_cli_runs_a_script_that_imports_the_packaged_mmdm(self):
        work = self.work("script")
        script = os.path.join(work, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n"
                         "state = mmdm.ops.state()\n"
                         "print('MMDM_FILE', mmdm.__file__)\n"
                         "print('FRAME', state['frame'])\n"
                         "print('HAS_MODEL', state['has_model'])\n")
        env = support.prefix_env({"MMDM_DATA_DIR": os.path.join(work, "data")})
        rc, out, err = support.run_the_cli(self.package, ["python", script], work, env)
        blob = out + err
        self.assertEqual(rc, 0, blob)
        fields = printed_fields(out)
        script_package = os.path.join(self.package, SCRIPT_PACKAGE_DIR.replace("/", os.sep))
        self.assertIn("MMDM_FILE", fields, blob)
        self.assertTrue(normpath(fields["MMDM_FILE"]).startswith(normpath(script_package)),
                        "the script imported mmdm from %r instead of the packaged %s: %s"
                        % (fields.get("MMDM_FILE"), script_package, blob))
        self.assertEqual(fields.get("FRAME"), "0", blob)
        self.assertEqual(fields.get("HAS_MODEL"), "False", blob)

    def test_the_unpacked_cli_is_a_windowless_host_in_a_purified_environment(self):
        rc, lines = support.check_host(self.package, self.env)
        self.assertEqual(rc, 0, "\n".join(lines))


class TheMinimalDocumentsAndStubTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _archive, cls.package, _package_dir, _blob = support.package()
        cls.env = support.prefix_env()
        cls.work = support.work_root("docs")
        os.makedirs(cls.work, exist_ok=True)
        cls.payload = support.api_payload(cls.package, cls.work, cls.env)

    def test_the_packaged_stub_matches_the_program(self):
        rc, lines = support.check_stub(self.package, self.env)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_documents_are_generated_from_the_package_own_api(self):
        problems = support.docs_problems(self.package, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))


class TheMinimalMcpTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _archive, cls.package, _package_dir, _blob = support.package()
        cls.work = support.work_root("mcp")
        os.makedirs(cls.work, exist_ok=True)
        cls.copy = support.copy_package(cls.package, cls.work)

    def test_the_mcp_client_runs_a_script_in_the_packaged_session(self):
        data = os.path.join(self.work, "data-live")
        os.makedirs(data, exist_ok=True)
        env = support.prefix_env({"MMDM_DATA_DIR": data})
        record = None
        stop_rc, stop_out, stop_err = 1, "", "the session was never stopped"
        try:
            rc, out, err, start, fields, port, pid = support.start_session(self.copy, self.work, env)
            blob = out + err
            self.assertEqual(rc, 0, blob)
            self.assertIsNotNone(start, "no start line: %s" % blob)
            self.assertIsInstance(port, int, blob)
            self.assertIsInstance(pid, int, blob)
            record = support.host_record(pid, witness="the host printed this pid on its own start line")
            script = ("import mmdm\n"
                      "state = mmdm.ops.state()\n"
                      "result = {'minimal_mcp': True, 'frame': state['frame'],\n"
                      "          'has_model': state['has_model']}\n").encode("utf-8")
            mrc, mout, merr = support.run_mcp(self.copy, ["run", "-", "--json"], self.work, env, stdin=script)
            said = mout.decode("utf-8", errors="replace") + merr.decode("utf-8", errors="replace")
            self.assertEqual(mrc, 0, said)
            answer = json.loads(mout.decode("utf-8"))
            self.assertEqual(answer.get("status"), "ok", said)
            self.assertEqual(answer.get("result"),
                             {"minimal_mcp": True, "frame": 0, "has_model": False}, said)
        finally:
            stop_rc, stop_out, stop_err = support.stop_session(self.copy, self.work, env)
            if record is not None:
                support.collect_host(self.copy, self.work, env, record)
        self.assertEqual(stop_rc, 0, (stop_out + stop_err)[-500:])

    def test_the_mcp_client_refuses_a_data_root_with_no_host(self):
        data = os.path.join(self.work, "data-empty")
        os.makedirs(os.path.join(data, "config"), exist_ok=True)
        env = support.prefix_env({"MMDM_DATA_DIR": data})
        rc, out, err = support.run_mcp(self.copy, ["run", "-", "--json"], self.work, env,
                                       stdin=b"result = {'nothing': True}\n")
        blob = out.decode("utf-8", errors="replace") + err.decode("utf-8", errors="replace")
        self.assertEqual(rc, 2, blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("control-port.json", blob)


class TheMinimalPackNegativeTest(unittest.TestCase):

    def setUp(self):
        self.root = os.path.join(support.TMP, "negative-" + self._testMethodName)
        shutil.rmtree(self.root, ignore_errors=True)
        os.makedirs(self.root)
        self.addCleanup(tmp_root.remove_tree, self.root)

    def fake_build(self, cache_lines, name="build"):
        build_dir = os.path.join(self.root, name)
        os.makedirs(build_dir, exist_ok=True)
        if cache_lines is not None:
            with open(os.path.join(build_dir, "CMakeCache.txt"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write("\n".join(cache_lines) + "\n")
        return build_dir

    def pack_into(self, build_dir, name="dist"):
        dist = os.path.join(self.root, name)
        rc, blob = support.run_pack(build_dir, dist)
        archive, package_dir = support.package_paths(dist)
        return rc, blob, archive, package_dir

    def test_pack_refuses_a_build_directory_not_recorded_as_dev(self):
        build_dir = self.fake_build(["MMDM_PORTABLE_BUILD:BOOL=ON"])
        rc, blob, archive, package_dir = self.pack_into(build_dir)
        self.assertNotEqual(rc, 0, blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("MMDM_PORTABLE_BUILD=ON", blob)
        self.assertFalse(os.path.exists(archive), "a refused pack still wrote an archive: %s" % archive)
        self.assertFalse(os.path.exists(package_dir), "a refused pack still wrote a package: %s" % package_dir)

    def test_pack_refuses_a_build_directory_without_a_cache(self):
        build_dir = self.fake_build(None)
        rc, blob, archive, _package_dir = self.pack_into(build_dir)
        self.assertNotEqual(rc, 0, blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("CMakeCache.txt", blob)
        self.assertIn("mise run build", blob)
        self.assertFalse(os.path.exists(archive))

    def test_pack_refuses_a_dev_cache_without_dev_products(self):
        build_dir = self.fake_build(["MMDM_PORTABLE_BUILD:BOOL=OFF"])
        rc, blob, archive, package_dir = self.pack_into(build_dir)
        self.assertEqual(rc, 4, blob)
        self.assertIn("[SKIP]", blob)
        self.assertIn(common.CLI_PACKAGE_NAME, blob)
        self.assertIn("mise run build", blob)
        self.assertFalse(os.path.exists(archive))
        self.assertFalse(os.path.exists(package_dir))


if __name__ == "__main__":
    unittest.main(verbosity=2)
