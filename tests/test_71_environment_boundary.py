#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the worker environment boundary
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_harness as harness  # noqa: E402
from test_run_all_stale_guard import build_fake_repo, result_body, run_fake  # noqa: E402

import tmp_root

PYTHON = sys.executable
TMP = tmp_root.tmp_dir("t71-env-boundary")

# 这两个模块在同一个进程里 exec 采集器（假 mmdbridge），所以它们给采集器准备环境的方式
# 决定了后面每个模块跑在什么环境里。
COLLECTOR_MODULES = ("test_09_oracle_vertices.py", "test_27_collect_semantics.py")

ENV_PROBE = '''import importlib.util
import json
import os
import sys
import unittest


def load(path):
    name = os.path.splitext(os.path.basename(path))[0]
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    module = load(sys.argv[1])
    before = dict(os.environ)
    with open(os.devnull, "w") as sink:
        result = unittest.TextTestRunner(stream=sink, verbosity=2).run(
            unittest.TestLoader().loadTestsFromModule(module))
    after = dict(os.environ)
    changed = [{"key": key, "before": before.get(key), "after": after.get(key)}
               for key in sorted(set(before) | set(after)) if before.get(key) != after.get(key)]
    print("@REPORT@ " + json.dumps({"module": module.__name__, "tests": result.testsRun,
                                    "bad": len(result.failures) + len(result.errors),
                                    "changed": changed}, ensure_ascii=False))


if __name__ == "__main__":
    main()
'''

LEAVES_A_KEY_BEHIND = '''import os
import unittest


class LeaksTest(unittest.TestCase):
    def test_leaves_a_key_behind(self):
        os.environ["MMDM_LEAKED_KEY"] = "left behind"
        self.assertTrue(True)
'''

DROPS_A_KEY = '''import os
import unittest


class DropsTest(unittest.TestCase):
    def test_drops_a_key_the_runner_set(self):
        os.environ.pop("MMDM_EXE", None)
'''

PUTS_EVERY_KEY_BACK = '''import os
import unittest


class RestoresTest(unittest.TestCase):
    def test_puts_every_key_back(self):
        saved = {key: os.environ.get(key) for key in ("MMDM_ABSENT_BEFORE", "MMDM_EXE")}
        os.environ["MMDM_ABSENT_BEFORE"] = "temporary"
        os.environ["MMDM_EXE"] = "somewhere else"
        try:
            self.assertEqual(os.environ["MMDM_EXE"], "somewhere else")
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
'''


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def fake_repo(name, module_name, source):
    os.makedirs(TMP, exist_ok=True)
    repo, exe = build_fake_repo(name, exe_mtime=1700000100.0, newest_src_mtime=1700000000.0)
    write(os.path.join(repo, "tests", module_name), source)
    return repo, exe


def probe_report(proc, label):
    lines = [line for line in proc.stdout.splitlines() if line.startswith("@REPORT@ ")]
    if len(lines) != 1:
        raise AssertionError("the probe of %s did not hand back exactly one report (rc=%s):\n%s\n%s"
                             % (label, proc.returncode, proc.stdout[-2000:], proc.stderr[-2000:]))
    return json.loads(lines[0][len("@REPORT@ "):])


class ModuleBoundaryIsJudgedTest(unittest.TestCase):
    """改了环境的那条用例要自己把环境放回去；判决落在**那条用例**身上。

    逐用例判（不是借一条虚构用例的身份承载判决）：那条真用例的 [CASE] 行记失败。虚构名字不在
    收集名单里，按名字查判决的那一层会把它记成「没有判决的用例 = 通过」，一条真的失败从账上
    消失、只留在转录里 —— 按 [CASE] 行 grep 就漏了。
    """

    LEAK_CASE = "test_aa_leaks_a_key.LeaksTest.test_leaves_a_key_behind"
    DROP_CASE = "test_aa_drops_a_key.DropsTest.test_drops_a_key_the_runner_set"
    TRIVIAL_CASE = "test_zzz_trivial_d3.D3TrivialTest.test_trivial_runs"

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def leak_line(self, proc, blob):
        """那条判决（stdout + stderr 里唯一的一行 [FAIL]）。"""
        lines = [line for line in blob.splitlines() if line.startswith("[FAIL] ")]
        self.assertEqual(len(lines), 1, "there has to be exactly one verdict line: %s" % blob)
        return lines[0]

    def assert_account_closes(self, proc):
        """[CASE] 行的账必须与 [RUN] 的五个计数是**同一份账**（这一族修的就是这件事）。"""
        account = harness.account(result_body(proc))
        self.assertEqual(account["problems"], [],
                         "the [CASE] rows and the [RUN] counts are not one account: %s" % account["problems"])

    def test_a_module_that_leaves_a_key_behind_is_red_and_named_by_key_and_module(self):
        repo, exe = fake_repo("env-leak", "test_aa_leaks_a_key.py", LEAVES_A_KEY_BEHIND)
        proc = run_fake(repo, exe)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 1, blob)
        leak = self.leak_line(proc, blob)
        self.assertIn("MMDM_LEAKED_KEY", leak, "the verdict has to name which key: %s" % blob)
        self.assertIn(self.LEAK_CASE, leak,
                      "the verdict has to name the **case** that changed it: %s" % blob)
        self.assertIn("module test_aa_leaks_a_key", leak,
                      "the verdict has to name which module changed it: %s" % blob)
        self.assertIn("was missing before", leak, "the verdict has to spell out what it looked like before and after: %s" % blob)
        self.assertNotIn("test_zzz_trivial_d3", leak,
                         "a module that changed nothing must not be named along with it: %s" % blob)
        body = result_body(proc)
        # 一个模块一个进程之后没有一条 "Ran 2 tests" 了：改成点名两条真用例都跑了。
        for line in ("test_leaves_a_key_behind (test_aa_leaks_a_key.LeaksTest.test_leaves_a_key_behind) ... ok",
                     "test_trivial_runs (test_zzz_trivial_d3.D3TrivialTest.test_trivial_runs) ... ok"):
            self.assertIn(line, body, "judging the environment must not swallow the cases themselves: %s" % body)
        self.assertIn("[RESULT] passed 1, failed 1", proc.stdout, blob)
        #   判决落在真凶那一条上：它自己那一行记 fail，另一条（环境放回去了的）记 pass。
        rows = {row["case"]: row["status"] for row in harness.case_rows(body)}
        self.assertEqual(rows.get(self.LEAK_CASE), "fail",
                         "the leaking case's own [CASE] line has to carry the verdict: %s" % rows)
        self.assertEqual(rows.get(self.TRIVIAL_CASE), "pass", rows)
        self.assert_account_closes(proc)

    def test_a_module_that_removes_a_key_is_red_and_named_by_key(self):
        repo, exe = fake_repo("env-drop", "test_aa_drops_a_key.py", DROPS_A_KEY)
        proc = run_fake(repo, exe)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 1, blob)
        drop = self.leak_line(proc, blob)
        self.assertIn(self.DROP_CASE, drop, blob)
        self.assertIn("MMDM_EXE", drop, blob)
        self.assertIn("missing after", drop, "dropping a key has to be named too: %s" % blob)
        self.assert_account_closes(proc)

    def test_a_module_that_puts_every_key_back_is_green(self):
        repo, exe = fake_repo("env-restore", "test_aa_restores.py", PUTS_EVERY_KEY_BACK)
        proc = run_fake(repo, exe)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[RESULT] passed 2, failed 0, errored 0", proc.stdout, blob)
        self.assertNotIn("[FAIL] ", blob, "an environment that goes back key by key must not be judged red: %s" % blob)
        rows = {row["case"]: row["status"] for row in harness.case_rows(result_body(proc))}
        self.assertEqual(set(rows.values()), {"pass"},
                         "an environment that goes back key by key must not leave a verdict: %s" % rows)
        self.assert_account_closes(proc)


class CollectorModulesPutTheEnvironmentBackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.probe = os.path.join(TMP, "env_probe.py")
        write(cls.probe, ENV_PROBE)

    def test_the_modules_that_exec_the_collector_leave_no_key_behind(self):
        for name in COLLECTOR_MODULES:
            proc = subprocess.run([PYTHON, self.probe, os.path.join(HERE, name)],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=900, cwd=ROOT, env=dict(os.environ))
            report = probe_report(proc, name)
            self.assertEqual(report["changed"], [],
                             "the environment did not go back to what it was before module %s ran: %s (%s of its own %s cases did not pass)"
                             % (name, json.dumps(report["changed"], ensure_ascii=False),
                                report["tests"], report["bad"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
