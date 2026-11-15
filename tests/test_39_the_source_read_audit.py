#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all_worker.py -- the audit hook that makes reading src/ red
"""一个判据打开并读取 src/ 下的文件时整跑红，红里点名是谁读了哪一个文件的哪一行。

判据自己走既有的假仓库族：一次性仓库里放一个故意读 src/ 的模块，跑真入口，读它留下的读数；
把那一行去掉，同一套假仓库转绿。三档各跑一次，窄跑也跑一次 —— 钩子装在每一个 worker 进程里，
所以档位与 --pattern 走的是同一条路。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all                              # noqa: E402
import run_all_harness as harness           # noqa: E402

READING_MODULE = "test_aaa_reads_the_source.py"
CLEAN_MODULE = "test_bbb_reads_the_test_tree.py"
#  registry 表记的是模块名（runner 自己补 .py），文件名带后缀：两处各写对的那一半
READING_NAME = READING_MODULE[: -len(".py")]
CLEAN_NAME = CLEAN_MODULE[: -len(".py")]
PROBE = "test_aaa_reads_the_source.ProbeTest.test_a_reads_a_source_file"
PROBE_BYSTANDER = "test_aaa_reads_the_source.ProbeTest.test_b_judges_the_product"
SOURCE_FILE = "src/main.cpp"
THE_READ = 'open(os.path.join(ROOT, "src", "main.cpp")).read()'

HEADER = """import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


class ProbeTest(unittest.TestCase):
"""

A_CLEAN_CASE = "    def test_b_judges_the_product(self):\n        self.assertTrue(True)\n"


def reading_module(suffix=""):
    return HEADER + "    def test_a_reads_a_source_file(self):\n        %s\n" % THE_READ + A_CLEAN_CASE + suffix


def line_of_the_read():
    for number, line in enumerate(reading_module().split("\n"), 1):
        if THE_READ in line:
            return number
    raise AssertionError("the fixture no longer holds the read: this criterion would spin on nothing")


def clean_module():
    return HEADER + A_CLEAN_CASE


OUTSIDE_FILES = (("tests/a_fixture.txt", "a fixture of the criteria half\n"),
                 ("tools/a_reader.txt", "a tool's own text\n"),
                 ("i18n/catalog.tsv", "key\tlang\ttext\n"),
                 ("vendor/a_source.cpp", "// a vendored source\n"),
                 ("build/test-results/a_product.txt", "a product of this build\n"))


def outside_module():
    """读 tests/ tools/ i18n/ vendor/ build/ 与临时目录的模块：钩子不该碰它。"""
    body = [HEADER]
    for index, (rel, text) in enumerate(OUTSIDE_FILES):
        body.append("    def test_c%d_reads_%s(self):"
                    % (index, rel.replace("/", "_").replace(".", "_").replace("-", "_")))
        body.append("        with open(os.path.join(ROOT, %r), encoding='utf-8') as handle:" % rel)
        body.append("            self.assertEqual(handle.read(), %r)" % text)
    body.append("    def test_d_reads_a_temp_file(self):")
    body.append("        with tempfile.TemporaryDirectory() as folder:")
    body.append("            path = os.path.join(folder, 'a_scratch_file.txt')")
    body.append("            with open(path, 'w', encoding='utf-8') as handle:")
    body.append("                handle.write('a scratch file\\n')")
    body.append("            with open(path, encoding='utf-8') as handle:")
    body.append("                self.assertEqual(handle.read(), 'a scratch file\\n')")
    return "\n".join(body) + "\n"


def rows_named(body):
    return [row for row in harness.case_rows(body) if "status" in row]


class TheReadingCaseTurnsTheWholeRunRedTest(unittest.TestCase):

    def assert_named(self, reason, blob):
        self.assertIn(SOURCE_FILE, reason,
                      "the red has to name the file that was opened (%s): %s" % (SOURCE_FILE, blob))
        self.assertIn(READING_MODULE[: -len(".py")], reason,
                      "the red has to name the criterion that opened it: %s" % blob)
        self.assertIn(":%d " % line_of_the_read(), reason,
                      "the red has to name the line the read happened on (%d): %s"
                      % (line_of_the_read(), blob))

    def failed_rows(self, proc):
        body = harness.result_body(proc)
        self.assertIn("verdict = product-red", body, proc.stdout + proc.stderr)
        failed = [row for row in rows_named(body) if row["status"] == "fail"]
        self.assertTrue(failed, "this run judged nothing:\n%s" % body)
        self.assert_named(failed[0]["reason"], body)
        self.assertEqual(harness.account(body)["problems"], [], body)
        return failed

    def test_the_default_tier_run_is_red_and_names_the_reader_and_the_file(self):
        repo = harness.make_repo("src-read-audit-fast", {READING_MODULE: reading_module()})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED,
                         "a case that opens a src/ file has to make the whole run red:\n%s"
                         % (proc.stdout + proc.stderr))
        self.assertEqual([row["case"] for row in self.failed_rows(proc)], [PROBE],
                         "exactly that case is red, and the case beside it is not")

    def test_the_same_fake_repo_turns_green_once_that_line_is_gone(self):
        repo = harness.make_repo("src-read-audit-green", {READING_MODULE: clean_module()})
        proc = harness.run(repo, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0,
                         "the same fake repository without the read has to be green (so the red above comes"
                         " from the read, not from the fixture):\n%s" % blob)
        self.assertIn("verdict = green", harness.result_body(proc), blob)

    def test_the_self_test_tier_run_is_red_too(self):
        repo = harness.make_repo("src-read-audit-self", {READING_MODULE: reading_module(
            "# SELF-TEST-MODULE: a criterion of the test machine\n")},
                                 registries={"SELF_TEST_ONLY": {READING_NAME: "a criterion of the test machine"}})
        proc = harness.run(repo, "--tier", "self-test", "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, proc.stdout + proc.stderr)
        self.failed_rows(proc)

    def test_the_full_tier_run_is_red_too(self):
        repo = harness.make_repo("src-read-audit-full", {READING_MODULE: reading_module()},
                                 registries={"FULL_TIER_ONLY": {READING_NAME: "[slow] a criterion of the full tier"}})
        proc = harness.run(repo, "--tier", "full", "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, proc.stdout + proc.stderr)
        self.failed_rows(proc)

    def test_a_pattern_narrow_run_is_red_too(self):
        repo = harness.make_repo("src-read-audit-narrow",
                                 {READING_MODULE: reading_module(), CLEAN_MODULE: clean_module()})
        proc = harness.run(repo, "--pattern", READING_MODULE, "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual([row["case"] for row in rows_named(body)],
                         [PROBE, PROBE_BYSTANDER],
                         "a narrow run collects the whole module the pattern names:\n%s" % body)
        self.failed_rows(proc)


class TheHookDoesNotMisfireTest(unittest.TestCase):

    def test_a_run_that_reads_every_other_directory_stays_green(self):
        repo = harness.make_repo("src-read-audit-outside", {CLEAN_MODULE: outside_module()})
        for rel, text in OUTSIDE_FILES:
            path = os.path.join(repo, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        proc = harness.run(repo, "-j", "2")
        body = harness.result_body(proc)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0,
                         "reading tests/ tools/ i18n/ vendor/ build/ and a temp dir is not reading the source"
                         " and has to stay green:\n%s" % blob)
        self.assertIn("verdict = green", body, blob)
        self.assertEqual(len([row for row in rows_named(body) if row["status"] == "pass"]),
                         len(OUTSIDE_FILES) + 1, body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
