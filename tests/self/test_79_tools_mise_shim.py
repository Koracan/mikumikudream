#!/usr/bin/env python3
import json
import os
import shutil
import socket
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)
from tools.toolchain import cmake_driver, compiler_cache  # noqa: E402
import fake_program  # noqa: E402
import tmp_root  # noqa: E402

WINDOWS = os.name == "nt"
BASE = tmp_root.tmp_dir("mmdm-tool-shim")


def write_file(path, data, executable=False):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode) as handle:
        handle.write(data)
    if executable and not WINDOWS:
        os.chmod(path, 0o755)
    return path


class ToolShimResolutionTest(unittest.TestCase):

    def same_path(self, first, second):
        self.assertEqual(os.path.normcase(os.path.abspath(first)),
                         os.path.normcase(os.path.abspath(second)))

    def setUp(self):
        self.work = os.path.join(BASE, self._testMethodName)
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)
        self.shims = os.path.join(self.work, "shims")
        self.real = os.path.join(self.work, "real")
        self.mise_dir = os.path.join(self.work, "mise")
        self.sentinel = os.path.join(self.work, "mise-called")
        self.cmake = write_file(os.path.join(self.real, "cmake" + (".exe" if WINDOWS else "")),
                                "the real cmake\n", executable=True)
        body = (
            "import os, sys\n"
            "targets = %r\n"
            "args = sys.argv[1:]\n"
            "if len(args) == 2 and args[0] == 'which' and args[1] in targets:\n"
            "    with open(%r, 'a', encoding='utf-8') as handle:\n"
            "        handle.write(args[1] + '\\n')\n"
            "    print(targets[args[1]])\n"
            "    sys.exit(0)\n"
            "sys.exit(1)\n" % ({"cmake": self.cmake}, self.sentinel)
        )
        self.mise = fake_program.write(self.mise_dir, "mise", body)
        if WINDOWS:
            shim_bytes = b"fake mise shim launcher"
            write_file(os.path.join(self.mise_dir, "mise-shim.exe"), shim_bytes)
            self.shim = write_file(os.path.join(self.shims, "cmake.cmd"), shim_bytes)
        else:
            os.makedirs(self.shims, exist_ok=True)
            self.shim = os.path.join(self.shims, "cmake")
            os.symlink(self.mise, self.shim)

    def env_with(self, *directories):
        env = dict(os.environ)
        env["PATH"] = os.pathsep.join(directories)
        return env

    def test_a_shim_in_front_resolves_to_the_real_program_via_mise(self):
        env = self.env_with(self.shims, self.mise_dir, self.real)
        self.same_path(cmake_driver.resolve_executable("cmake", env), self.cmake)
        self.assertTrue(os.path.isfile(self.sentinel))

    def test_a_real_program_is_kept_even_under_a_shims_directory(self):
        misleading = os.path.join(self.work, "misleading", "shims")
        real = write_file(os.path.join(misleading, "cmake" + (".cmd" if WINDOWS else "")),
                          "real program, not a shim\n", executable=True)
        env = self.env_with(misleading, self.shims, self.mise_dir)
        self.same_path(cmake_driver.resolve_executable("cmake", env), real)
        self.assertFalse(os.path.exists(self.sentinel))

    def test_without_mise_the_candidate_is_returned_as_is(self):
        env = self.env_with(self.shims)
        self.same_path(cmake_driver.resolve_executable("cmake", env), self.shim)

    def test_a_failed_mise_lookup_falls_through_to_the_next_real_program(self):
        fake_program.write(self.mise_dir, "mise", "import sys\nsys.exit(1)\n")
        env = self.env_with(self.shims, self.mise_dir, self.real)
        self.same_path(cmake_driver.resolve_executable("cmake", env), self.cmake)


class CompilerCacheStatsTest(unittest.TestCase):

    def setUp(self):
        self.work = os.path.join(BASE, "cache-" + self._testMethodName)
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)
        self.counter = os.path.join(self.work, "calls")
        body = (
            "import json, os\n"
            "counter = %r\n"
            "calls = int(open(counter).read()) + 1 if os.path.exists(counter) else 1\n"
            "open(counter, 'w', encoding='utf-8').write(str(calls))\n"
            "stats = {'compile_requests': 3, 'cache_hits': {'counts': {'disk': 2}},"
            " 'cache_misses': {'counts': {'disk': 1}}}\n"
            "print(json.dumps({'stats': stats}))\n" % self.counter
        )
        self.launcher = fake_program.write(os.path.join(self.work, "bin"), "sccache", body)

    def selection(self, env):
        return compiler_cache.Selection("sccache", launcher=self.launcher, version="test",
                                        cache_dir=self.work, root=self.work, environ=env)

    def calls(self):
        if not os.path.exists(self.counter):
            return 0
        with open(self.counter, encoding="utf-8") as handle:
            return int(handle.read())

    def free_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    def test_no_server_reads_zero_stats_without_starting_sccache(self):
        env = dict(os.environ)
        env["SCCACHE_SERVER_PORT"] = str(self.free_port())
        env.pop("SCCACHE_SERVER_UDS", None)
        self.assertEqual(self.selection(env).read_stats(),
                         {"requests": 0, "hits": 0, "misses": 0})
        self.assertEqual(self.calls(), 0)

    def test_occupied_port_and_uds_still_query_sccache(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            env = dict(os.environ)
            env["SCCACHE_SERVER_PORT"] = str(listener.getsockname()[1])
            stats = self.selection(env).read_stats()
            self.assertEqual((stats["requests"], stats["hits"], stats["misses"]), (3, 2, 1))
        env = dict(os.environ)
        env["SCCACHE_SERVER_PORT"] = str(self.free_port())
        env["SCCACHE_SERVER_UDS"] = "/tmp/sccache.sock"
        stats = self.selection(env).read_stats()
        self.assertEqual(stats["requests"], 3)
        self.assertEqual(self.calls(), 2)

    def test_explicit_tool_override_is_kept(self):
        explicit = fake_program.write(
            os.path.join(self.work, "explicit"), "sccache",
            "import sys\nif sys.argv[1:] == ['--version']:\n    print('sccache 9.9.9')\n")
        env = dict(os.environ)
        env["MMDM_MACHINE_CACHE"] = os.path.join(self.work, "machine-cache")
        selection = compiler_cache.resolve("auto", self.work, tool=explicit, environ=env)
        self.assertEqual(selection.launcher, explicit)


if __name__ == "__main__":
    unittest.main(verbosity=2)
