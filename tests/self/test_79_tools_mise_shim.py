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
from tools.toolchain import compiler_cache  # noqa: E402
import fake_program  # noqa: E402
import tmp_root  # noqa: E402

BASE = tmp_root.tmp_dir("mmdm-tool-shim")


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

    def test_auto_does_not_fall_back_to_path(self):
        decoy = os.path.join(self.work, "path", "sccache")
        fake_program.write(os.path.dirname(decoy), "sccache", "import sys\nsys.exit(0)\n")
        env = dict(os.environ)
        env["PATH"] = os.path.dirname(decoy) + os.pathsep + env.get("PATH", "")
        env["MMDM_MACHINE_CACHE"] = os.path.join(self.work, "machine-cache")
        selection = compiler_cache.resolve("auto", self.work, environ=env)
        if selection.enabled:
            self.assertNotEqual(os.path.normcase(selection.launcher),
                                os.path.normcase(os.path.abspath(decoy)))
        else:
            self.assertIn("mise which", selection.note)


if __name__ == "__main__":
    unittest.main(verbosity=2)
