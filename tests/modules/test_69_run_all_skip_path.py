#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the missing-asset skip contract
import os
import re
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_support as support      # noqa: E402
from tools.portable import portable_common as common   # noqa: E402
import run_all            # noqa: E402
import run_all_harness as harness      # noqa: E402

import tmp_root

PYTHON = sys.executable
RUN_ALL = os.path.join(TESTS, "run_all.py")
EMPTY_EXE_DIR = os.path.join(tmp_root.tmp_dir("skip-path"), "no-portable-build")
FIXED_EXE_DIR = os.path.join(tmp_root.tmp_dir("skip-path"), "portable-build")

# skipTest 只绑在实例上；名字白名单会被下划线前缀绕开，所以判接收者不是 self
RECEIVER_RE = re.compile(r"(?<![\w.])(?!self\.)([A-Za-z_][\w.]*)\.skipTest\(")


class FakeCaseForClassLevelCalls(unittest.TestCase):
    def test_placeholder(self):
        pass


class MissingThingStillSkipsTest(unittest.TestCase):
    def test_a_missing_portable_build_is_a_refusal_not_a_silent_skip(self):
        """Portable build 缺失必须拒跑而不是 skip；skip 会让整类覆盖静默变成绿。"""
        os.makedirs(EMPTY_EXE_DIR, exist_ok=True)
        env = dict(os.environ)
        env["MMDM_PACK_EXE_DIR"] = EMPTY_EXE_DIR
        env.pop(support.PACKAGE_ARCHIVE_ENV, None)
        env.pop(support.PACKAGE_STAGE_ENV, None)
        proc = subprocess.run([PYTHON, RUN_ALL, "--pattern", "test_08_qt_whitelist.py", "-j", "1",
                               "--tier", "full"],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=600, env=env)
        combined = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, combined)
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED,
                            "nothing was judged here: the product-red code would be a lie")
        self.assertIn(EMPTY_EXE_DIR, combined, "the refusal has to name the directory it looked in")
        self.assertIn('mise run portable-build', combined, "the refusal has to carry the fetch-back command")
        self.assertIn("test_08_qt_whitelist", combined,
                      "the refusal has to name the modules that need the artifact")
        self.assertNotIn("TypeError", combined)
        self.assertNotIn("[SKIP-CENSUS]", combined,
                         "nothing may be skipped: the artifact criteria are either judged or refused")

    @staticmethod
    def collected(body):
        return int(re.search(r"(?m)^collected = (\d+) cases", body).group(1))

    def test_the_helper_style_skip_calls_accept_a_class(self):
        def missing(exception):
            def raiser():
                raise exception("missing asset (fixture)")
            return raiser

        saved = support.PORTABLE_EXE_DIR
        try:
            support.PORTABLE_EXE_DIR = EMPTY_EXE_DIR
            with self.assertRaises(unittest.SkipTest) as caught:
                support.require_portable_build(FakeCaseForClassLevelCalls)
            reason = str(caught.exception)
            self.assertIn('mise run portable-build', reason)
            self.assertIn(EMPTY_EXE_DIR, reason)
        finally:
            support.PORTABLE_EXE_DIR = saved

        probes = [
            (support.deploy_qt, "require_qt", support.deploy_qt.QtUnavailable, support.require_qt),
            (support.python_embed, "require", support.python_embed.PythonEmbedUnavailable,
             support.require_python_embed),
        ]
        if common.IS_WINDOWS:
            # require_crt 在本平台不是一个缺口而是一条事实（没有 app-local 的 C/C++ 运行库），它不跳过，
            # 所以这条探针只在有那个缺口的地方成立。
            probes.append((support.deploy_crt, "require_crt_dir", support.deploy_crt.CrtUnavailable,
                           support.require_crt))
        for module, name, exception, helper in probes:
            saved_call = getattr(module, name)
            setattr(module, name, missing(exception))
            try:
                with self.assertRaises(unittest.SkipTest) as caught:
                    helper(FakeCaseForClassLevelCalls)
                self.assertIn("missing asset (fixture)", str(caught.exception))
            finally:
                setattr(module, name, saved_call)


class SkipCallSiteCensusTest(unittest.TestCase):
    def test_no_skip_call_site_targets_a_class_or_a_foreign_receiver(self):
        hits = []
        for directory in (TESTS, TOOLS):
            for name in sorted(os.listdir(directory)):
                if not name.endswith(".py"):
                    continue
                path = os.path.join(directory, name)
                with open(path, "r", encoding="utf-8") as handle:
                    for number, line in enumerate(handle, 1):
                        if RECEIVER_RE.search(line):
                            hits.append("%s:%d: %s" % (path, number, line.strip()))
        self.assertEqual(hits, [], "skipTest() only exists when bound to an instance; these receivers (class / fixture) would, in the missing-asset"
                         "case, raise a TypeError instead of skipping:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main(verbosity=2)
