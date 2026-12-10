#!/usr/bin/env python3
"""mmdm.undo_group: a script's own layer is one undo step, a second step is refused, and a wrapped function joins."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                                    # noqa: E402
from control_port_support import fold, run_code                 # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

PRELUDE = operator_call_support.prelude() + "import mmdm\n"
READ = ("cells = call('state')['data']\n"
        "result = {'start_frame': cells['start_frame'], 'undo_depth': cells['undo_depth'],\n"
        "          'undo_cursor': cells['undo_cursor']}\n")
UNDO = "call('undo')\n"
FIRST = 12
SECOND = 24
THIRD = 36


def told(answer):
    return fold(json.dumps(answer, ensure_ascii=False, sort_keys=True))


class UndoGroupTest(unittest.TestCase):

    def setUp(self):
        self.host = PortOnAHostWithNoWindow(label="t184-undo-group")
        if self.host.port is None:
            self.host.close()
            raise unittest.SkipTest("this tree published no host to ask: mise run build")

    def tearDown(self):
        self.host.close()

    def ran(self, code):
        answer = run_code(self.host.port, PRELUDE + code)
        self.assertEqual(answer.get("status"), "ok", "the script did not run: %s" % told(answer))
        return answer.get("result") or {}

    def reading(self):
        return self.ran(READ)

    def test_one_script_is_one_step_and_one_undo_brings_both_writes_back(self):
        before = self.reading()
        wrote = self.ran("call('set_start_frame', frame=%d)\n"
                         "call('set_start_frame', frame=%d)\n" % (FIRST, SECOND) + READ)
        self.assertEqual(wrote.get("start_frame"), SECOND,
                         "the two writes did not land: %r" % (wrote,))
        self.assertEqual(wrote.get("undo_depth"), before.get("undo_depth"),
                         "a write inside the script pushed a cell of its own: %r then %r" % (before, wrote))
        after = self.reading()
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth") + 1,
                         "one script is one cell: %r then %r" % (before, after))
        back = self.ran(UNDO + READ)
        self.assertEqual(back.get("start_frame"), before.get("start_frame"),
                         "one undo left the first write standing: %r, %r, then %r" % (before, after, back))
        self.assertEqual(back.get("undo_depth"), after.get("undo_depth"),
                         "an undo moved the depth: %r then %r" % (after, back))

    def test_a_second_step_is_refused_and_the_open_layer_still_closes(self):
        before = self.reading()
        answer = self.ran("call('set_start_frame', frame=%d)\n"
                          "raised = None\n"
                          "try:\n"
                          "    with mmdm.undo_group():\n"
                          "        call('set_start_frame', frame=%d)\n"
                          "except mmdm.OperatorError as failure:\n"
                          "    raised = {'is_the_class': type(failure) is mmdm.OperatorError,\n"
                          "              'is_a_runtime_error': isinstance(failure, RuntimeError),\n"
                          "              'sentence': str(failure)}\n"
                          "call('set_start_frame', frame=%d)\n"
                          "result = {'raised': raised}\n" % (FIRST, SECOND, THIRD))
        raised = answer.get("raised")
        self.assertTrue(raised, "a step opened inside an open step went through: %r" % (answer,))
        self.assertTrue(raised.get("is_the_class"),
                        "the refusal was not mmdm.OperatorError: %r" % (raised,))
        self.assertTrue(raised.get("is_a_runtime_error"),
                        "mmdm.OperatorError is not a RuntimeError: %r" % (raised,))
        self.assertIn("already open", str(raised.get("sentence")),
                      "the sentence does not say a step is already open: %r" % (raised,))
        after = self.reading()
        self.assertEqual(after.get("start_frame"), THIRD,
                         "the open layer stopped taking writes after the refusal: %r then %r" % (before, after))
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth") + 1,
                         "the refused step left a half cell behind: %r then %r" % (before, after))
        back = self.ran(UNDO + READ)
        self.assertEqual(back.get("start_frame"), before.get("start_frame"),
                         "one undo did not bring the whole layer back: %r, %r, then %r" % (before, after, back))

    def test_a_wrapped_function_joins_the_step_it_is_called_in(self):
        before = self.reading()
        wrote = self.ran("def write_once():\n"
                         "    call('set_start_frame', frame=%d)\n"
                         "wrapped = mmdm.callback(write_once)\n"
                         "returned = wrapped()\n"
                         "call('set_start_frame', frame=%d)\n"
                         "cells = call('state')['data']\n"
                         "result = {'returned': returned, 'start_frame': cells['start_frame'],\n"
                         "          'undo_depth': cells['undo_depth']}\n" % (SECOND, THIRD))
        self.assertIsNone(wrote.get("returned"),
                          "the wrapper handed back something the function did not return: %r" % (wrote,))
        self.assertEqual(wrote.get("start_frame"), THIRD,
                         "the wrapped function wrote nothing into the open layer: %r" % (wrote,))
        self.assertEqual(wrote.get("undo_depth"), before.get("undo_depth"),
                         "the wrapped function opened a cell of its own: %r then %r" % (before, wrote))
        after = self.reading()
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth") + 1,
                         "the wrapped write and the script's own are one cell: %r then %r" % (before, after))
        back = self.ran(UNDO + READ)
        self.assertEqual(back.get("start_frame"), before.get("start_frame"),
                         "one undo did not bring both writes back: %r, %r, then %r" % (before, after, back))


if __name__ == "__main__":
    unittest.main(verbosity=2)
