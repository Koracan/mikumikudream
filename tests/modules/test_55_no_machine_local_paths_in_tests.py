#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/*.py -- the test tree's own path hygiene (no module builds a path out of a machine-local absolute path)
import ast
import glob
import os
import re
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

from run_all_collect import MODULES  # noqa: E402


def _is_absolute_path_literal(node):
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and bool(re.match(r"^([A-Za-z]:[\\/]|//)", node.value)))


def module_offenders(path):
    with open(path, "r", encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    offenders = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "join"):
            continue
        for argument in node.args:
            if _is_absolute_path_literal(argument):
                offenders.append("%s:%d builds the path out of a machine-local absolute path %r"
                                 % (os.path.basename(path), node.lineno, argument.value))
                break
    return offenders


class NoMachineLocalPathInATestModuleTest(unittest.TestCase):
    def test_no_test_module_builds_a_path_out_of_a_machine_local_absolute_path(self):
        offenders = []
        for path in sorted(glob.glob(os.path.join(MODULES, "test_*.py"))):
            offenders.extend(module_offenders(path))
        self.assertEqual(offenders, [],
                         "a test module may not build a path out of a machine-local absolute path "
                         "(only the locator of that asset names concrete locations: tests/ground_truth.py for the "
                         "model and the motion, tools/vendor/vendor_refs.py for the vendor references, tools/runtime/verify_qt.py "
                         "for Qt; ask one of them for the path instead):\n  "
                         + "\n  ".join(offenders))


if __name__ == "__main__":
    unittest.main(verbosity=2)
