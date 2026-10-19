#!/usr/bin/env python3
import ast
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc       # noqa: E402
import control_port_doc   # noqa: E402
import portable_common as common   # noqa: E402
import prose_forms   # noqa: E402
import skill_doc     # noqa: E402
import hashing       # noqa: E402

from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

import tmp_root

from api_json_support import (CONTROL_PORT_TABLES,
                          api_exit,
                          control_port_problems)

class TheControlPortIsDeclaredOnceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()

    def test_the_block_is_shaped_the_way_the_pinned_shape_says(self):
        problems = control_port_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_readings_are_not_empty(self):
        block = self.payload["control_port"]
        self.assertGreaterEqual(len(block["ops"]), 5,
                                "only %d ops were reported: 'what can this port take' would still be a"
                                " matter of reading the implementation" % len(block["ops"]))
        self.assertTrue([row for row in block["ops"] if row["control"]],
                        "not one op is marked control-class: the class that answers while the window's"
                        " thread is stuck is not readable")
        self.assertTrue([row for row in block["ops"] if row["takes"]],
                        "not one op declares a request field, so what an op takes is not readable")
        for key in CONTROL_PORT_TABLES:
            self.assertTrue(block.get(key), "the block reports no %s at all" % key)
        self.assertTrue([row for row in block["ops"] if row["control"] and row["why"]],
                        "the control-class rows carry no reason why they must not wait for the window's"
                        " thread")
        self.assertTrue(block["limits"], "the block reports no limit value at all")


class TheControlPortBlockCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()

    def test_the_control_arm_is_silent(self):
        self.assertEqual(control_port_problems(self.payload), [])

    def test_a_control_class_op_that_lost_its_why_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        victim = next(row for row in payload["control_port"]["ops"] if row["control"])
        victim["why"] = ""
        problems = control_port_problems(payload)
        self.assertTrue(problems, "a control-class op lost the reason it cannot wait for the window's"
                                  " thread and the criterion is still green => it spins on nothing")
        self.assertIn(victim["op"], "\n".join(problems),
                      "when it goes red it has to name that op: %s" % "\n".join(problems))

    def test_a_take_that_is_not_a_declared_request_field_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        row = next(item for item in payload["control_port"]["ops"] if item["takes"])
        row["takes"] = row["takes"] + ["no_such_request_field"]
        problems = control_port_problems(payload)
        self.assertTrue(problems, "an op takes a field the request field table does not declare and the"
                                  " criterion is still green => it spins on nothing")
        self.assertIn("no_such_request_field", "\n".join(problems))

    def test_a_limit_that_is_not_a_number_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload["control_port"]["limits"]["client_timeout_ms"] = "soon"
        problems = control_port_problems(payload)
        self.assertTrue(problems, "a limit that is not a whole number is still green")
        self.assertIn("client_timeout_ms", "\n".join(problems))

    def test_dropping_a_block_table_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        del payload["control_port"]["control_block_fields"]
        problems = control_port_problems(payload)
        self.assertTrue(problems, "a block table the exit owes is gone and the criterion is still green")
        self.assertIn("control_block_fields", "\n".join(problems))



if __name__ == "__main__":
    unittest.main(verbosity=2)
