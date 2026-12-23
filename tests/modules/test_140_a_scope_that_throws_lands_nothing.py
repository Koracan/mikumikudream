#!/usr/bin/env python3
"""A layer that fails lands nothing: a script that writes and then throws leaves the session where it started.

The one call that throws is the internal '_fail_on_purpose'; what is judged is the session read back afterwards - the
whole edit identity, the undo depth and the cursor - and that the next ordinary write still pushes exactly one cell.
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import product_exe                                                 # noqa: E402
from control_port_support import fold, run_code                    # noqa: E402
from windowless_host_launcher import MMDM                          # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow        # noqa: E402

READING = (operator_call_support.prelude() +
           "seen = call('_appearance')['data']\n"
           "hist = call('history')['data']\n"
           "result = {'edit_identity': seen['edit_identity'], 'undo_depth': hist['depth'],\n"
           "          'undo_cursor': hist['cursor']}\n")

WRITE = (operator_call_support.prelude() +
         "call('set_start_frame', frame=%d)\n")

WRITE_THEN_THROW = (operator_call_support.prelude() +
                    "import mmdm\n"
                    "call('set_start_frame', frame=%d)\n"
                    "mmdm.ops._fail_on_purpose()\n")


def told(answer):
    return fold(json.dumps(answer, ensure_ascii=False, sort_keys=True))


def skipped_because_nothing_was_built():
    return ("the executable this criterion drives is not there: %s is missing, so this tree was never built\n"
            "  paths searched: %s, %s\n"
            "  fetch back with: mise run build (mise run test builds first; only a bare python run needs this)"
            % (MMDM, "$MMDM_EXE", product_exe.cli()))


class AScopeThatThrowsLandsNothingTest(unittest.TestCase):

    def setUp(self):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest(skipped_because_nothing_was_built())
        self.host = PortOnAHostWithNoWindow(label="t140-a-scope-that-throws")

    def tearDown(self):
        self.host.close()

    def reading(self):
        answer = run_code(self.host.port, READING)
        self.assertEqual(answer.get("status"), "ok", told(answer))
        return answer.get("result")

    def ran(self, code):
        answer = run_code(self.host.port, code)
        self.assertEqual(answer.get("status"), "ok", told(answer))
        return answer

    def test_a_script_that_writes_and_then_throws_leaves_the_session_as_it_was(self):
        before = self.reading()
        self.ran(WRITE % 12)
        landed = self.reading()
        self.assertNotEqual(landed.get("edit_identity"), before.get("edit_identity"),
                            "the write this criterion needs did not move the document: %r then %r"
                            % (before, landed))
        self.assertEqual(landed.get("undo_depth"), before.get("undo_depth") + 1,
                         "one writing scope is one step: %r then %r" % (before, landed))

        answer = run_code(self.host.port, WRITE_THEN_THROW % 20)
        self.assertEqual(answer.get("status"), "error",
                         "a scope whose call threw is not a scope that ran: %s" % told(answer))

        back = self.reading()
        self.assertEqual(back, landed,
                         "a failed layer left the value it landed standing: it was %r and it is %r"
                         % (landed, back))

        self.ran(WRITE % 30)
        after = self.reading()
        self.assertEqual(after.get("undo_depth"), landed.get("undo_depth") + 1,
                         "a write after a failed layer is still one step: %r then %r" % (landed, after))
        self.assertNotEqual(after.get("edit_identity"), landed.get("edit_identity"),
                            "the write after a failed layer moved nothing: %r then %r" % (landed, after))


if __name__ == "__main__":
    unittest.main()
