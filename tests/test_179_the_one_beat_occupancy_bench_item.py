#!/usr/bin/env python3
"""原来这里在 refusals 之外还逐字找一句「exe cannot be measured for this run」；
现在同一件事读退出码与「结果目录是空的」（refusal_problems 已经判这两样）。
票 19：删了 5 条反证（把声明的名字或标记改掉、把待测项写进档位表、把前提拒绝拆掉、把默认结果目录挪走）：坏法都落在副本里器械自己的声明上，正控留下；红路径记在票 19 的注入表。重新立的条件：待测项的声明面多出一处不由 registry.collected_items 收集的地方。
"""
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: mise run bench -- the one-beat occupancy bench item (the bench machine face)
"""这一票加的那一条 bench 待测项：声明齐两半、不进任何测试档、缺一格机器前提就拒绝开跑、
结果落在 bench 的结果目录里。

射程：这一族判的是**仓库里非产品的那一半** —— bench 的登记表与它的 runner（读数机器），
以及测试机器自己的档位名单。它不读产品源码（src/ 下任何文本），不读墙钟，也不看这台机器当时
有多忙。

四条，各带一条会失败的路径（反证）：

一，声明的两半：标记与 BENCH_ITEMS 那一项彼此点名。拆开一半（把声明里的名字改掉，或者把标记
   那一行删掉），收集阶段就红并点名。
二，档位：bench 待测项不是测试模块，任何一档都不许收它。把它的名字写进档位表，那一条就红。
三，前提是硬的：缺一格前提，runner 拒绝开始（不量、不写结果文件、点名缺的是哪一格）。把那条
   拒绝拆掉，同一条命令就量起来了 —— 那一条就红。
四，结果目录：一次 bench 跑的结果落在 build/bench-results/。把默认目录改掉，那一条就红。
"""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
BENCH = os.path.join(ROOT, "benchmarks")
for _path in (TOOLS, HERE, BENCH):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import registry                        # noqa: E402 —— 声明的收集只有那一份
import report as bench_report          # noqa: E402 —— bench 的结果目录只有那一份
import run_bench                       # noqa: E402 —— runner 的退出码表与默认结果目录只有那一份
import run_all_collect                 # noqa: E402 —— 测试机器的档位名单只有那一份
import window_ledger                   # noqa: E402 —— 窗口那本预算表只有那一份
import tmp_root                        # noqa: E402 —— 临时根只有那一份

import test_run_all_bench_machine_face as bench_face  # noqa: E402 —— 那棵假 bench 树只有那一份

TMP = tmp_root.tmp_dir("t179-one-beat-occupancy")
#   假树落在**这一族自己**的临时根下（那个 helper 住在另一个模块里，它自己的临时根换成这一族的）。
bench_face.TMP = TMP

#: 这一票加的那一条待测项：它的模块名与它的名字（结果文件里那一行的键）。
ITEM_MODULE = "one_beat_occupancy"
ITEM_NAME = "one_beat_occupancy"


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def copy_benchmarks(name):
    """一棵假树，它的 benchmarks/ 是真的那一棵的副本（改坏的东西只落在副本上）。"""
    root = os.path.join(TMP, name)
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(BENCH, os.path.join(root, "benchmarks"))
    return root


def fake_bench(name):
    """一棵假 bench 树：runner 的那几份零件 + 一条便宜的假待测项（跑得起来，不起窗口）。"""
    return bench_face.make_fake_bench(name)


def run_the_runner(root, *args):
    """跑那棵树自己的 runner。-> (退出码, 它说的全部话)"""
    return bench_face.run_runner(root, *args)


def result_files(root):
    """那棵树自己写下的结果文件（人读一份 + 机读一份）。"""
    return bench_face.result_files(os.path.join(root, bench_report.RESULTS_DIRNAME))


def refusal_problems(rc, out, files):
    """这一跑**拒绝开始**该长什么样。空 = 它真的拒绝了。"""
    problems = []
    if rc != bench_face.bench_exit("EXIT_PREMISE_MISSING"):
        problems.append("the run exited %s, expected the premise one (%s): a run whose machine premise"
                        " is missing has to refuse to start instead of measuring"
                        % (rc, bench_face.bench_exit("EXIT_PREMISE_MISSING")))
    if "cannot be measured for this run" not in out:
        problems.append("the refusal does not name the premise that cannot be measured: %s" % out[-300:])
    if "no result file was written" not in out:
        problems.append("the refusal does not say that it left no reading behind: %s" % out[-300:])
    if files:
        problems.append("the refused run wrote result files anyway: %s" % files)
    if "[INFO] bench item " in out:
        problems.append("the refused run started measuring anyway: %s" % out[-300:])
    return problems


def results_dir_problems(root):
    """一次 bench 跑的结果该落在哪里。空 = 落在 bench 的结果目录里。"""
    problems = []
    files = result_files(root)
    if len(files) != 2:
        problems.append("a bench run left %d file(s) in %s, expected 2 (the text one and its machine"
                        " readable twin): %s" % (len(files), bench_report.RESULTS_DIRNAME, files))
    return problems


def tier_tables():
    """测试机器的档位名单（每一本都按模块名索引）。"""
    return (("the full tier table", run_all_collect.FULL_TIER_ONLY),
            ("the self-test tier table", run_all_collect.SELF_TEST_ONLY),
            ("the window cold start budget table", window_ledger.WINDOW_COLD_START_BUDGETS),
            ("the package stage table", run_all_collect.PACKAGE_STAGE_CONSUMERS))


def tier_problems(tables, module_name):
    problems = []
    for label, table in tables:
        if module_name in table:
            problems.append("%s names %s: a bench item is not a test module, so no test tier may collect it"
                            % (label, module_name))
    return problems


class TheItemIsDeclaredOnBothHalvesTest(unittest.TestCase):
    """声明的两半：标记点着这个名字，BENCH_ITEMS 那一项也点着它。"""

    def test_the_collection_is_green_and_both_halves_name_the_item(self):
        collected, _items, problems = registry.collected_items(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))
        mine = [entry for entry in collected if entry["name"] == ITEM_NAME]
        self.assertEqual(len(mine), 1, "the collection picked up %d item(s) named %r: %s"
                         % (len(mine), ITEM_NAME, [entry["name"] for entry in collected]))
        entry = mine[0]
        self.assertEqual(entry["module"], ITEM_MODULE, entry)
        self.assertTrue(str(entry["why"]).strip(), "the item declares no reason: %s" % entry)
        self.assertTrue(str(entry["command"]).strip(), "the item declares no command line: %s" % entry)
        text = read(os.path.join(BENCH, ITEM_MODULE + ".py"))
        self.assertIn(ITEM_NAME, registry.marker_names(text),
                      "the marker does not name the item: %s" % registry.marker_lines(text))

class TheItemIsInNoTestTierTest(unittest.TestCase):
    """bench 待测项不进任何一档：它不是测试模块。"""

    def test_no_test_tier_names_this_bench_item(self):
        problems = tier_problems(tier_tables(), ITEM_MODULE)
        self.assertEqual(problems, [], "\n".join(problems))
        collected = run_all_collect.module_names(run_all_collect.DEFAULT_PATTERN)
        self.assertNotIn(ITEM_MODULE, collected,
                         "the test machine's own scan picked the bench item up: %s" % collected)
        self.assertFalse(os.path.isfile(os.path.join(HERE, ITEM_MODULE + ".py")),
                         "the bench item's module sits in the test tree, so the test machine would collect it")

class ThePremiseIsHardTest(unittest.TestCase):
    """机器前提是硬的：缺一格就拒绝开始（不量、不写结果文件、点名缺的是哪一格）。"""

    def test_a_missing_premise_refuses_the_run_before_any_item_starts(self):
        results = os.path.join(TMP, "refused")
        shutil.rmtree(results, ignore_errors=True)
        proc = subprocess.run([sys.executable, os.path.join("benchmarks", "run_bench.py"),
                               "--mmdm", os.path.join(TMP, "no-such-binary.exe"),
                               "--results", results],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        out = (proc.stdout or "") + (proc.stderr or "")
        files = sorted(os.listdir(results)) if os.path.isdir(results) else []
        problems = refusal_problems(proc.returncode, out, files)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(files, [], "a refused run leaves no result file behind")

class TheResultLandsInTheBenchResultsDirectoryTest(unittest.TestCase):
    """一次 bench 跑的结果落在 bench 的结果目录里。"""

    def test_a_bench_run_leaves_its_two_files_in_the_bench_results_directory(self):
        root = fake_bench("results-dir")
        rc, out = run_the_runner(root)
        self.assertEqual(rc, 0, out)
        problems = results_dir_problems(root)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(os.path.normcase(run_bench.DEFAULT_RESULTS),
                         os.path.normcase(os.path.join(ROOT, bench_report.RESULTS_DIRNAME)),
                         "the runner's default results directory is not the bench results directory")

if __name__ == "__main__":
    unittest.main(verbosity=2)
