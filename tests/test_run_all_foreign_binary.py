#!/usr/bin/env python3
"""原来这里判 stderr 上那两句 foreign 解释与 [RESULT] 行里的 not-run 从句；
现在同一件事读 header 的 not-run 格子 + kind=case 的 status；foreign 的解释仍留在 stderr 给人读。
"""
# SELF-TEST-MODULE: tests/run_all.py -- the foreign-binary watch
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all  # noqa: E402
import run_all_harness as harness  # noqa: E402

PYTHON = sys.executable

GUI_CONSUMER = '''import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUI = os.path.join(REPO, "build", "mmdm_gui.exe")


class WindowProbeTest(unittest.TestCase):
    def test_it_runs_the_window_binary(self):
        proc = subprocess.run([GUI, "-c", "import sys; sys.exit(0)"], capture_output=True)
        self.assertEqual(proc.returncode, 0)
'''


def repo_with_a_leftover_gui(name, modules, ninja):
    repo = harness.make_repo(name, modules, ninja=ninja, gui_exe=True)
    shutil.copyfile(PYTHON, os.path.join(repo, "build", "mmdm_gui.exe"))
    return repo


class ForeignBinaryTest(unittest.TestCase):
    def test_a_module_that_runs_a_foreign_artifact_is_not_judged(self):
        repo = repo_with_a_leftover_gui("foreign", {
            "test_aaa_window.py": GUI_CONSUMER,
            "test_bbb_cli.py": harness.trivial_module(cases=1),
        }, ninja=("mmdm.exe",))
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        not_run = harness.header_cell(proc, "not-run")
        self.assertNotIn("full tier 0 cases", not_run)
        self.assertIn("mmdm_gui.exe is not a target of this configuration", not_run)
        self.assertIn("not run 1 case (test_aaa_window)", not_run)
        self.assertIn('rebuild: mise run build', not_run)
        self.assertEqual(harness.run_record(proc).get("passed"), 1,
                         "only the module that never touches it counts as passed")
        self.assertEqual([row.get("status") for row in harness.case_records(proc)
                          if row.get("module") == "test_aaa_window"],
                         [run_all.NOT_RUN_STATUS],
                         "not run means it must not be judged red")
        body = harness.result_body(proc)
        self.assertIn("[NOT-RUN] not run: it executed", harness.module_text(body, "test_aaa_window"))
        self.assertIn("mmdm_gui.exe", harness.module_text(body, "test_aaa_window"))
        self.assertNotIn("[NOT-RUN]", harness.module_text(body, "test_bbb_cli"))
        self.assertIn(run_all.NOT_RUN_STATUS, harness.NOT_COUNTED_STATUSES,
                      "the reader of the result file and the runner have to agree on which statuses"
                      " are not one of the [RUN] counts")
        rows = harness.case_rows(body)
        self.assertEqual([row["status"] for row in rows if row["module"] == "test_aaa_window"],
                         [run_all.NOT_RUN_STATUS],
                         "a module that ran a foreign artifact takes part in nothing: %s" % rows)
        self.assertEqual(harness.account(body)["problems"], [])

    def test_the_same_module_is_judged_once_the_graph_knows_the_binary(self):
        repo = repo_with_a_leftover_gui("known", {
            "test_aaa_window.py": GUI_CONSUMER,
            "test_bbb_cli.py": harness.trivial_module(cases=1),
        }, ninja=("mmdm.exe", "mmdm_gui.exe"))
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(harness.section_names(harness.result_body(proc)),
                         ["test_aaa_window", "test_bbb_cli"])
        self.assertIn("passed 2", harness.result_line(proc))
        self.assertNotIn("[NOT-RUN]", harness.result_body(proc))
        self.assertIn("foreign build 0 cases", harness.result_line(proc))

    def test_a_leftover_binary_nobody_runs_does_not_disturb_the_run(self):
        repo = harness.make_repo("unused-leftover", {
            "test_aaa_cli.py": harness.trivial_module(cases=1),
        }, ninja=("mmdm.exe",), gui_exe=True)
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("is not a target of this build graph", proc.stderr)
        self.assertIn("foreign build 0 cases", harness.result_line(proc))
        self.assertIn("passed 1", harness.result_line(proc))
        self.assertIn("no verdict", harness.result_body(proc), "the staleness verdict has to make clear that it was never judged")


if __name__ == "__main__":
    unittest.main(verbosity=2)
