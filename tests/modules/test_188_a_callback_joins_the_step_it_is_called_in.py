#!/usr/bin/env python3
"""mmdm.callback: a wrapped function joins the step it is called in, so its write and the script's are one cell."""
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
READ = ("cells = call('timeline')['data']\n"
        "hist = call('history')['data']\n"
        "result = {'start_frame': cells['start_frame'], 'undo_depth': hist['depth']}\n")
UNDO = "call('undo')\n"
WRAPPED = 24
AFTER = 36

WRAP_THEN_WRITE = (
    "def write_once():\n"
    "    call('set_start_frame', frame={wrapped})\n"
    "wrapped = mmdm.callback(write_once)\n"
    "returned = wrapped()\n"
    "call('set_start_frame', frame={after})\n"
    "cells = call('timeline')['data']\n"
    "hist = call('history')['data']\n"
    "result = {{'returned': returned, 'start_frame': cells['start_frame'],\n"
    "          'undo_depth': hist['depth']}}\n"
).format(wrapped=WRAPPED, after=AFTER)


def told(answer):
    return fold(json.dumps(answer, ensure_ascii=False, sort_keys=True))


class ACallbackJoinsTest(unittest.TestCase):

    def setUp(self):
        self.host = PortOnAHostWithNoWindow(label="t188-callback-joins")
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

    def test_a_wrapped_function_writes_into_the_step_it_is_called_in(self):
        before = self.reading()
        wrote = self.ran(WRAP_THEN_WRITE)
        self.assertIsNone(wrote.get("returned"),
                          "the wrapper handed back something the function did not return: %r" % (wrote,))
        self.assertEqual(wrote.get("start_frame"), AFTER,
                         "the wrapped function wrote nothing into the open step: %r" % (wrote,))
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
