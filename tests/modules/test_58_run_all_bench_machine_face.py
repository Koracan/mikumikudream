#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run bench -- the bench entry point's usage face (the readings machine)
"""The usage face of the bench entry: the name is required, one run is one item, --list is the catalogue,
a parameter an item does not declare is refused by name, a core this machine does not have is refused, a
finished run records the command line it was given, and an item that crashed is still a finished run.

Every criterion drives the real entry point (mise run bench ...) in this checkout; none of them calls the
argument parser or the runner's internals.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (os.path.join(ROOT, "tools"), TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fake_program  # noqa: E402
import ground_truth  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

MISE = shutil.which("mise")
TMP = tmp_root.tmp_dir("bench-entry")
ITEM = "one_call_cost"
CLI = product_exe.cli()
TIMEOUT_SECONDS = 300

#: The stand-in for a product that answers nothing: the item really starts it, and it really fails.
CRASH_BODY = ('import sys\n'
              'sys.stderr.write("this stand-in is not the product: the item starts it and it goes'
              ' no further\\n")\n'
              'sys.exit(3)\n')


def bench(*args):
    if MISE is None:
        raise unittest.SkipTest("mise is not on PATH; this repository is driven through it")
    proc = subprocess.run([MISE, "run", "bench"] + [str(arg) for arg in args], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=TIMEOUT_SECONDS)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def fresh_dir(name):
    path = os.path.join(TMP, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def records_in(results):
    names = sorted(name for name in os.listdir(results) if name.endswith(".jsonl"))
    if len(names) != 1:
        raise AssertionError("one run leaves one readings file, this directory holds %d: %s"
                             % (len(names), names))
    with open(os.path.join(results, names[0]), "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().splitlines() if line.strip()]


def of_kind(rows, kind):
    return [row for row in rows if row.get("kind") == kind]


def the_run_row(results):
    rows = of_kind(records_in(results), "run")
    if len(rows) != 1:
        raise AssertionError("one run writes one run record, this file holds %d" % len(rows))
    return rows[0]


class TheNameIsRequiredTest(unittest.TestCase):

    def test_a_run_without_a_name_is_refused(self):
        code, out = bench()
        self.assertEqual(code, 2, "a run with no item is a usage error (exit 2): %s" % out)
        self.assertIn("a name is required", out)

    def test_a_second_name_is_refused(self):
        code, out = bench(ITEM, ITEM, "--no-build")
        self.assertEqual(code, 2, "one run measures one item, so a second name is a usage error: %s" % out)
        self.assertIn("is a second name", out)


class TheListIsTheCatalogueTest(unittest.TestCase):

    def test_the_list_names_the_item_its_surface_and_its_parameters(self):
        code, out = bench("--list")
        self.assertEqual(code, 0, out)
        listed = [line for line in out.splitlines() if line.startswith(ITEM + "  surface=")]
        self.assertEqual(len(listed), 1, "the listing has one line per item: %s" % out)
        line = listed[0]
        self.assertIn("surface=cli", line)
        self.assertIn("module=items/%s.py" % ITEM, line)
        self.assertIn("--rounds int=7", line, line)
        self.assertIn("--calls int=51", line, line)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "benchmarks", "items", ITEM + ".py")),
                        "the listed module is a file of this tree: %s" % line)


class TheRefusalsNameWhatTheyRefuseTest(unittest.TestCase):

    def test_an_undeclared_parameter_is_refused_and_the_declared_ones_are_named(self):
        code, out = bench(ITEM, "--no-build", "--frame", "3")
        self.assertEqual(code, 2, out)
        self.assertIn("--frame is not a parameter of " + ITEM, out)
        self.assertIn("--rounds", out, "the refusal names the parameters this item declares: %s" % out)
        self.assertIn("--calls", out, "the refusal names the parameters this item declares: %s" % out)

    def test_a_core_this_machine_does_not_have_is_refused(self):
        for core in ("-2", "9999"):
            with self.subTest(core=core):
                code, out = bench(ITEM, "--no-build", "--cpu", core)
                self.assertEqual(code, 2, "--cpu %s is not a core of this machine: %s" % (core, out))
                self.assertIn("--cpu " + core, out)


class TheRunRecordIsTheCommandLineTest(unittest.TestCase):

    def test_a_real_run_records_the_command_line_it_was_given(self):
        if not os.path.isfile(CLI):
            self.skipTest("no %s on disk (mise run build makes it)" % CLI)
        try:
            ground_truth.require_miku()
            ground_truth.require_lamb()
        except ground_truth.RequiredAssetMissing as exc:
            self.skipTest(str(exc))
        results = fresh_dir("real")
        code, out = bench(ITEM, "--mmdm", CLI, "--rounds", "1", "--calls", "1", "--cpu", "0",
                          "--results", results)
        self.assertEqual(code, 0, out)
        run = the_run_row(results)
        self.assertEqual(run["item"], ITEM, run)
        self.assertEqual(run["params"], {"rounds": 1, "calls": 1}, run)
        self.assertEqual(run["cpu"], 0, run)
        items = of_kind(records_in(results), "item")
        self.assertEqual([row["status"] for row in items], ["measured"],
                         "the item this run names really ran: %s" % items)

    def test_an_item_that_crashes_still_exits_0(self):
        fake = fake_program.write(os.path.join(TMP, "crashed"), "not-a-product", CRASH_BODY)
        results = fresh_dir("crashed-results")
        code, out = bench(ITEM, "--mmdm", fake, "--results", results)
        self.assertEqual(code, 0, "a finished run is exit 0 even when its item crashed: %s" % out)
        run = the_run_row(results)
        self.assertEqual(run["item"], ITEM, run)
        items = of_kind(records_in(results), "item")
        self.assertEqual(len(items), 1, items)
        self.assertEqual(items[0]["status"], "crashed", items[0])
        self.assertNotEqual(items[0]["exit_code"], 0, items[0])
        self.assertTrue(items[0]["stderr_tail"].strip(), "a crash says what happened: %s" % items[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
