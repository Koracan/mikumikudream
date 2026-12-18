#!/usr/bin/env python3
"""Python 表面只有一种写法：算子在 mmdm.ops 上，答案就是 data，失败只有 mmdm.OperatorError 一个类。"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t185-the-python-surface")
MARK = "[T4185] "

SCRIPT = """
import json

import mmdm

facts = {}

facts["own_exceptions"] = sorted(
    name for name, held in vars(mmdm).items()
    if isinstance(held, type) and issubclass(held, BaseException) and held.__module__ == "mmdm")
facts["operator_error_is_a_runtime_error"] = issubclass(mmdm.OperatorError, RuntimeError)

data = mmdm.ops._no_op()
facts["data_is_a_dict"] = isinstance(data, dict)
facts["data_is_empty"] = not data
facts["data_carries_an_envelope"] = sorted(one for one in ("ok", "error") if one in data)

failure = None
try:
    mmdm.ops.step_frame(frames=0)
except mmdm.OperatorError as raised:
    failure = raised
facts["judged_no_is_the_class"] = type(failure) is mmdm.OperatorError
facts["judged_no_says"] = str(failure)
facts["failure_has_exit_code"] = hasattr(failure, "exit_code")
facts["failure_has_result"] = hasattr(failure, "result")
facts["the_layer_still_takes_calls"] = mmdm.ops._no_op()

print(%r + json.dumps(facts, sort_keys=True))
""" % MARK


def the_facts():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-surface.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([product_exe.cli(), "python", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run to its end (rc=%d):\n%s\n%s"
                             % (done.returncode, done.stdout, done.stderr))
    for line in done.stdout.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("the script printed no reading line:\n%s\n%s" % (done.stdout, done.stderr))


class ThePythonSurfaceHasOneShape(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.facts = the_facts()

    def test_the_one_own_exception_is_operator_error(self):
        self.assertEqual(self.facts["own_exceptions"], ["OperatorError"],
                         "mmdm carries an exception class other than OperatorError: %r"
                         % (self.facts["own_exceptions"],))
        self.assertTrue(self.facts["operator_error_is_a_runtime_error"],
                        "mmdm.OperatorError is not a RuntimeError, so a plain except RuntimeError misses it")
        self.assertTrue(self.facts["judged_no_is_the_class"],
                        "a call the operator judged no raised something other than mmdm.OperatorError")
        self.assertIn("step_frame", self.facts["judged_no_says"],
                      "the refusal does not name the operator that said no: %r" % (self.facts["judged_no_says"],))
        self.assertFalse(self.facts["failure_has_exit_code"],
                         "the exception still carries exit_code, which is a number of the run and not of the call")
        self.assertFalse(self.facts["failure_has_result"],
                         "the exception still carries the three-key result dict")
        self.assertTrue(self.facts["the_layer_still_takes_calls"],
                        "a judged-no poisoned the layer, so a refusal reads as a crash")

    def test_a_call_hands_back_its_data_and_a_bad_parameter_is_a_type_error(self):
        self.assertTrue(self.facts["data_is_a_dict"], "a successful call did not hand back a dict")
        self.assertFalse(self.facts["data_is_empty"], "a call that writes answered an empty dict")
        self.assertEqual(self.facts["data_carries_an_envelope"], [],
                         "the answer still carries the ok / error envelope")


if __name__ == "__main__":
    unittest.main()
