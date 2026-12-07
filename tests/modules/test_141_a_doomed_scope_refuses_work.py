#!/usr/bin/env python3
"""A layer that already failed refuses what comes next: the call after it writes nothing, and says so.

The layer is doomed by the internal 'fail_on_purpose', whose throw the script catches; what is judged is the answer
of the calls that follow it - a refused call, its rc, and the sentence naming the rollback - together with the
session read back after the layer closed: the whole edit identity, the undo depth and the cursor.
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

import product_exe                                                 # noqa: E402
from control_port_support import fold, run_code                    # noqa: E402
from windowless_host_launcher import MMDM                          # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow        # noqa: E402

READING = ("import mmdm\n"
           "seen = mmdm.invoke_operator('state')['data']\n"
           "result = {'edit_identity': seen['edit_identity'], 'undo_depth': seen['undo_depth'],\n"
           "          'undo_cursor': seen['undo_cursor']}\n")

WRITE = ("import mmdm\n"
         "mmdm.invoke_operator('set_start_frame', frame=%d)\n")

DOOMED_THEN_THE_CALLS = ("import mmdm\n"
                         "mmdm.invoke_operator('set_start_frame', frame=20)\n"
                         "try:\n"
                         "    mmdm.invoke_operator('fail_on_purpose')\n"
                         "except Exception:\n"
                         "    pass\n"
                         "tried = {}\n"
                         "for name, params in (('set_start_frame', {'frame': 30}), ('undo', {}), ('redo', {})):\n"
                         "    try:\n"
                         "        mmdm.invoke_operator(name, **params)\n"
                         "        tried[name] = 'ran'\n"
                         "    except Exception as failure:\n"
                         "        tried[name] = [type(failure).__name__, getattr(failure, 'exit_code', None),\n"
                         "                       str(failure)]\n"
                         "result = tried\n")

RC_REFUSED = 2
THE_DOOMED_SENTENCE = "going to be rolled back"


def told(answer):
    return fold(json.dumps(answer, ensure_ascii=False, sort_keys=True))


def skipped_because_nothing_was_built():
    return ("the executable this criterion drives is not there: %s is missing, so this tree was never built\n"
            "  paths searched: %s, %s\n"
            "  fetch back with: mise run build (mise run test builds first; only a bare python run needs this)"
            % (MMDM, "$MMDM_EXE", product_exe.cli()))


class ADoomedScopeRefusesWorkTest(unittest.TestCase):

    def setUp(self):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest(skipped_because_nothing_was_built())
        self.host = PortOnAHostWithNoWindow(label="t141-a-doomed-scope-refuses-work")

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

    def drives_a_doomed_layer(self):
        """One write that lands, then one script that writes, fails, and calls three more times."""
        before = self.reading()
        self.ran(WRITE % 12)
        landed = self.reading()
        self.assertNotEqual(landed.get("edit_identity"), before.get("edit_identity"),
                            "the write this criterion needs did not move the document: %r then %r"
                            % (before, landed))
        answer = run_code(self.host.port, DOOMED_THEN_THE_CALLS)
        self.assertEqual(answer.get("status"), "ok",
                         "the script caught the throw, so the run itself ran to its end: %s" % told(answer))
        return landed, answer.get("result") or {}

    def refused(self, tried, name):
        if name not in tried:
            self.fail("the call '%s' left no answer behind; the script recorded %r" % (name, tried))
        answer = tried[name]
        if answer == "ran":
            self.fail("a call in a layer that is going to be rolled back ran anyway, and what it landed would be"
                      " thrown away: '%s'" % name)
        self.assertEqual(len(answer), 3, "the recorded answer of '%s' is not [type, rc, sentence]: %r"
                         % (name, answer))
        kind, rc, sentence = answer
        self.assertEqual(kind, "ContextRefusedError",
                         "'%s' was refused as %s rather than as a refused context: %r" % (name, kind, answer))
        self.assertEqual(rc, RC_REFUSED, "a refusal answers rc=%d: '%s' said rc=%r" % (RC_REFUSED, name, rc))
        self.assertIn(THE_DOOMED_SENTENCE, sentence,
                      "the refusal of '%s' does not name the layer as one that is going to be rolled back: %r"
                      % (name, sentence))

    def test_a_doomed_layer_refuses_the_call_that_would_write(self):
        landed, tried = self.drives_a_doomed_layer()
        self.refused(tried, "set_start_frame")
        back = self.reading()
        self.assertEqual(back.get("edit_identity"), landed.get("edit_identity"),
                         "a failed layer left the value it landed standing: it was %r and it is %r"
                         % (landed, back))
        self.assertEqual(back.get("undo_depth"), landed.get("undo_depth"),
                         "a failed layer pushed a cell: %r then %r" % (landed, back))
        self.assertEqual(back.get("undo_cursor"), landed.get("undo_cursor"),
                         "a failed layer moved the cursor: %r then %r" % (landed, back))

    def test_a_doomed_layer_refuses_undo_and_redo(self):
        landed, tried = self.drives_a_doomed_layer()
        self.refused(tried, "undo")
        self.refused(tried, "redo")
        back = self.reading()
        self.assertEqual(back.get("undo_cursor"), landed.get("undo_cursor"),
                         "the cursor moved in a layer that is going to be rolled back: %r then %r"
                         % (landed, back))
        self.assertEqual(back.get("undo_depth"), landed.get("undo_depth"),
                         "the undo depth moved in a layer that is going to be rolled back: %r then %r"
                         % (landed, back))
        self.assertEqual(back.get("edit_identity"), landed.get("edit_identity"),
                         "the value a doomed layer stood on was not put back: %r then %r" % (landed, back))


if __name__ == "__main__":
    unittest.main()
