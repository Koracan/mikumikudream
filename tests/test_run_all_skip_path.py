#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the missing-asset skip contract
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_support as support      # noqa: E402
import run_all_harness as harness      # noqa: E402

PYTHON = sys.executable
RUN_ALL = os.path.join(HERE, "run_all.py")
EMPTY_EXE_DIR = os.path.join(ROOT, "build", "test-tmp", "skip-path", "no-portable-build")
FIXED_EXE_DIR = os.path.join(ROOT, "build", "test-tmp", "skip-path", "portable-build")

#: skipTest() 只绑在用例**实例**上：接收者不是 `self` 的调用点在"缺件"场景下会 TypeError / AttributeError。
#: 名字白名单会被下划线前缀绕开（`_case.skipTest` 里 `case` 前面没有词边界），所以判"不是 self"而不是判几个名字。
RECEIVER_RE = re.compile(r"(?<![\w.])(?!self\.)([A-Za-z_][\w.]*)\.skipTest\(")


class FakeCaseForClassLevelCalls(unittest.TestCase):
    # setUpClass 那类调用点交出去的就是这个（一个类，不是实例）。
    def test_placeholder(self):
        pass


class MissingThingStillSkipsTest(unittest.TestCase):
    def test_a_missing_portable_build_skips_with_a_reason_and_a_retrieve_command(self):
        os.makedirs(EMPTY_EXE_DIR, exist_ok=True)
        env = dict(os.environ)
        env["MMDM_PACK_EXE_DIR"] = EMPTY_EXE_DIR
        # 整跑的前置阶段会把它的包交给子进程；这里要的是"缺件"，别把外层那份带进来。
        env.pop(support.PACKAGE_ZIP_ENV, None)
        env.pop(support.PACKAGE_STAGE_ENV, None)
        #   这一条判的是"缺件要逐条 skip"，而它借的那个模块（test_03_qt_whitelist）现在**属于全量档**
        #   （消费便携产物的那一族整体移到了全量档：包是发布物，不是提交前的默认动作）。
        #   所以要显式声明档位，否则快档根本不收集它，"缺件"这件事就无从发生 —— 那样这条判据会
        #   悄悄变成"什么都没跑也算绿"。
        proc = subprocess.run([PYTHON, RUN_ALL, "--pattern", "test_03_qt_whitelist.py", "-j", "1",
                               "--tier", "full"],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=600, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        counts = harness.result_line(proc)
        skipped = int(re.search(r"skipped (\d+)", counts).group(1))
        #   跳过的条数**不写死**：写死一个数字的话，模块里加一条用例（票 15 就给 test_03 加了一条）
        #   这条判据会以"4 != 5"红，而那与它要判的事（缺件 ⇒ 逐条 skip、不是 error）无关。
        #   真正的不变量是：skip 逐条列出来，且它的条数与汇总对得上（下面按汇总那个数去核）。
        self.assertGreater(skipped, 0,
                           "the portable build is missing yet not one case skipped (this family of modules collected %s cases):\n%s"
                           % (self.collected(body), counts))
        self.assertIn("errored 0", counts, "a missing asset must not turn into an error")
        self.assertIn("failed 0", counts)
        self.assertIn("[SKIP-CENSUS] skipped %d" % skipped, body,
                      "the number of per-item skip reasons does not match the summary")
        self.assertIn("paths searched", body, "the reason has to name the places it searched")
        self.assertIn(EMPTY_EXE_DIR, body, "the reason has to name that directory by name")
        self.assertIn('mise run portable-build', body, "the reason has to carry the fetch-back command")
        self.assertNotIn("TypeError", body)

    @staticmethod
    def collected(body):
        """结果文件里那一行收集条数（判"这一族到底有几条用例"，而不是记一个会过期的数字）。"""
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

        probes = (
            (support.deploy_qt, "require_qt", support.deploy_qt.QtUnavailable, support.require_qt),
            (support.python_embed, "require", support.python_embed.PythonEmbedUnavailable,
             support.require_python_embed),
            (support.deploy_crt, "require_crt_dir", support.deploy_crt.CrtUnavailable,
             support.require_crt),
        )
        for module, name, exception, helper in probes:
            saved_call = getattr(module, name)
            setattr(module, name, missing(exception))
            try:
                with self.assertRaises(unittest.SkipTest) as caught:
                    helper(FakeCaseForClassLevelCalls)
                self.assertIn("missing asset (fixture)", str(caught.exception))
            finally:
                setattr(module, name, saved_call)

    def test_the_binary_helpers_of_the_other_modules_accept_a_class_too(self):
        import test_25_interleaved_tracks as t25      # noqa: E402
        import test_31_fold_boundary as t31           # noqa: E402
        missing = os.path.join(ROOT, "build", "test-tmp", "skip-path", "no-such-exe.exe")
        for helper in (t25.require_binaries, t31.require_binaries):
            with self.assertRaises(unittest.SkipTest) as caught:
                helper(FakeCaseForClassLevelCalls, missing)
            self.assertIn(missing, str(caught.exception))


class SkipCallSiteCensusTest(unittest.TestCase):
    def test_no_skip_call_site_targets_a_class_or_a_foreign_receiver(self):
        hits = []
        for directory in (HERE, TOOLS):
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
