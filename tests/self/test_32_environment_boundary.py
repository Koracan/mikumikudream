#!/usr/bin/env python3
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import run_all_harness as harness  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t71-env-boundary")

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


TRIVIAL_MODULE = '''import unittest


class D3TrivialTest(unittest.TestCase):
    def test_trivial_runs(self):
        self.assertTrue(True)
'''


def fake_repo(name, module_name, source):
    os.makedirs(TMP, exist_ok=True)
    repo = harness.make_repo(name, {module_name: source,
                                    "test_zzz_trivial_d3.py": TRIVIAL_MODULE})
    return repo, os.path.join(repo, "build", "mmdm.exe")


def run_fake(repo, _exe, *extra):
    return harness.run(repo, *extra)


class ModuleBoundaryIsJudgedTest(unittest.TestCase):

    LEAK_CASE = "test_aa_leaks_a_key.LeaksTest.test_leaves_a_key_behind"
    DROP_CASE = "test_aa_drops_a_key.DropsTest.test_drops_a_key_the_runner_set"
    TRIVIAL_CASE = "test_zzz_trivial_d3.D3TrivialTest.test_trivial_runs"

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def leak_reason(self, proc, case):
        rows = [row for row in harness.case_records(proc) if row.get("case") == case]
        self.assertEqual(len(rows), 1, "there has to be exactly one case record: %s" % rows)
        self.assertEqual(rows[0].get("status"), "fail", rows)
        return str(rows[0].get("reason") or "")

    def assert_account_closes(self, proc):
        account = harness.account(harness.result_body(proc))
        self.assertEqual(account["problems"], [],
                         "the [CASE] rows and the [RUN] counts are not one account: %s" % account["problems"])

    def test_a_module_that_leaves_a_key_behind_is_red_and_named_by_key_and_module(self):
        repo, exe = fake_repo("env-leak", "test_aa_leaks_a_key.py", LEAVES_A_KEY_BEHIND)
        proc = run_fake(repo, exe)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 1, blob)
        leak = self.leak_reason(proc, self.LEAK_CASE)
        self.assertIn("MMDM_LEAKED_KEY", leak, "the case record has to name which key: %s" % leak)
        self.assertIn("module test_aa_leaks_a_key", leak,
                      "the case record has to name which module changed it: %s" % leak)
        self.assertEqual(harness.case_records(proc, "test_zzz_trivial_d3")[0].get("status"), "pass",
                         "a module that changed nothing must not be named along with it")
        body = harness.result_body(proc)
        self.assertEqual(harness.run_record(proc).get("failed"), 1, blob)
        rows = {row["case"]: row["status"] for row in harness.case_rows(body)}
        self.assertEqual(rows.get(self.LEAK_CASE), "fail",
                         "the leaking case's own [CASE] line has to carry the verdict: %s" % rows)
        self.assertEqual(rows.get(self.TRIVIAL_CASE), "pass", rows)
        self.assert_account_closes(proc)

    def test_a_module_that_puts_every_key_back_is_green(self):
        repo, exe = fake_repo("env-restore", "test_aa_restores.py", PUTS_EVERY_KEY_BACK)
        proc = run_fake(repo, exe)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        run = harness.run_record(proc)
        self.assertEqual((run.get("passed"), run.get("failed"), run.get("errored")), (2, 0, 0), blob)
        rows = {row["case"]: row["status"] for row in harness.case_rows(harness.result_body(proc))}
        self.assertEqual(set(rows.values()), {"pass"},
                         "an environment that goes back key by key must not leave a verdict: %s" % rows)
        self.assert_account_closes(proc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
