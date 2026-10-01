#!/usr/bin/env python3
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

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
    # 留一枚“上一次配置”的 GUI 产物：它得能真的被执行，才谈得上“跑它等于判别的代码”。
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
        self.assertIn("不是当前构建图的 target", proc.stderr)
        self.assertIn("不参与陈旧判定", proc.stderr)
        line = harness.result_line(proc)
        self.assertIn("未跑 全量档 0 条", line)
        self.assertIn("mmdm_gui.exe 不是本次配置的 target", line)
        self.assertIn("未跑 1 条（test_aaa_window）", line)
        self.assertIn('重建：cmd //c "tools\\build.bat"', line)
        self.assertIn("通过 1", line, "只有那个不碰它的模块算通过")
        self.assertNotIn("[FAIL] ", proc.stdout, "没跑就不许判它红")
        body = harness.result_body(proc)
        self.assertIn("[NOT-RUN] 未跑：它执行了", harness.module_text(body, "test_aaa_window"))
        self.assertIn("mmdm_gui.exe", harness.module_text(body, "test_aaa_window"))
        self.assertNotIn("[NOT-RUN]", harness.module_text(body, "test_bbb_cli"))

    def test_the_same_module_is_judged_once_the_graph_knows_the_binary(self):
        repo = repo_with_a_leftover_gui("known", {
            "test_aaa_window.py": GUI_CONSUMER,
            "test_bbb_cli.py": harness.trivial_module(cases=1),
        }, ninja=("mmdm.exe", "mmdm_gui.exe"))
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(harness.section_names(harness.result_body(proc)),
                         ["test_aaa_window", "test_bbb_cli"])
        self.assertIn("通过 2", harness.result_line(proc))
        self.assertNotIn("[NOT-RUN]", harness.result_body(proc))
        self.assertIn("异配置 0 条", harness.result_line(proc))

    def test_a_leftover_binary_nobody_runs_does_not_disturb_the_run(self):
        repo = harness.make_repo("unused-leftover", {
            "test_aaa_cli.py": harness.trivial_module(cases=1),
        }, ninja=("mmdm.exe",), gui_exe=True)
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("不是当前构建图的 target", proc.stderr)
        self.assertIn("异配置 0 条", harness.result_line(proc))
        self.assertIn("通过 1", harness.result_line(proc))
        self.assertIn("未判", harness.result_body(proc), "陈旧结论里要说清它没被判过")


if __name__ == "__main__":
    unittest.main(verbosity=2)
