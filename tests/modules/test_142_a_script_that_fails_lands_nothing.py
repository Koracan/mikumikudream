#!/usr/bin/env python3
# WINDOW-MODULE: one window serves every arm of this module: a console line answers only inside one, and the
#                 window's own control port is where its run is judged against the command line's host.
"""A run that does not finish lands nothing, and a front end that joined somebody else's layer decides nothing.

Each arm is one run sent to a front end over its control port and read back through the 'state' operator: the whole
edit identity, the undo depth and the cursor. A run that wrote and then raised leaves all three where they were; a
command, a console line or a refused call inside a run is that run's own answer, so the run still commits as one cell.
The command line's host and the window answer the same failing script the same way."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe                                                # noqa: E402
from control_port_support import Port, a_run_request, fold        # noqa: E402
from windowless_host_launcher import MMDM                         # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow       # noqa: E402

LABEL = "t142-a-script-that-fails"
NL = chr(10)


def a_script(*lines):
    return NL.join(lines) + NL


READING = a_script(
    "import mmdm",
    "seen = mmdm.invoke_operator('state')['data']",
    "result = {'edit_identity': seen['edit_identity'], 'undo_depth': seen['undo_depth'],",
    "          'undo_cursor': seen['undo_cursor'], 'cell': seen['history_cell_identity']}",
)

A_FRAME = [100]


def a_frame():
    """Every run writes a frame no other run wrote, so no step of this module can be a write of the value already there
    (the checkpoint compares the two and pushes nothing when they are one value)."""
    A_FRAME[0] += 1
    return A_FRAME[0]


def a_write(frame):
    return a_script(
        "import mmdm",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % frame,
    )


def a_write_then_a_raise(frame):
    return a_script(
        "import mmdm",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % frame,
        "raise RuntimeError('this script was asked to fail')",
    )


def a_command_that_fails():
    return a_script(
        "import mmdm",
        "",
        "@mmdm.command",
        "def a_command_that_fails():",
        "    mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
        "    raise RuntimeError('this command was asked to fail')",
        "",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
        "a_command_that_fails()",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
    )


def a_console_line_that_fails():
    return a_script(
        "import mmdm",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
        "raise RuntimeError('this console line was asked to fail')",
    )


def a_console_line_that_fails_inside_a_run():
    return a_script(
        "import mmdm",
        "from mmdm import window",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
        "window.console(%s)" % json.dumps(a_console_line_that_fails()),
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
    )


def a_refused_call_the_run_catches():
    return a_script(
        "import mmdm",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
        "try:",
        "    mmdm.invoke_operator('set_start_frame', frame='not a frame')",
        "except Exception:",
        "    pass",
        "mmdm.invoke_operator('set_start_frame', frame=%d)" % a_frame(),
    )

THE_ARMS = {}


def the_command_line_host():
    if "command line" not in THE_ARMS:
        THE_ARMS["command line"] = PortOnAHostWithNoWindow(label=LABEL)
    return THE_ARMS["command line"]


def the_window():
    if "window" not in THE_ARMS:
        THE_ARMS["window"] = Port(label=LABEL)
    return THE_ARMS["window"]


def tearDownModule():
    for arm in THE_ARMS.values():
        arm.close()
    THE_ARMS.clear()


def told(answer):
    return fold(json.dumps(answer, ensure_ascii=False, sort_keys=True))


def skipped_because_nothing_was_built():
    return NL.join(("the executable this criterion drives is not there: %s is missing, so this tree was never built"
                    % MMDM,
                    "  paths searched: $MMDM_EXE, %s" % product_exe.cli(),
                    "  fetch back with: mise run build (mise run test builds first; only a bare python run needs"
                    " this)"))


class AScriptThatFailsLandsNothingTest(unittest.TestCase):

    def setUp(self):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest(skipped_because_nothing_was_built())

    def reading(self, arm):
        answer = arm.ask_json(a_run_request(READING))
        self.assertEqual(answer.get("status"), "ok", told(answer))
        return answer.get("result")

    def one_step(self, arm, code=None):
        """One run that finishes: what it wrote is one cell, so the arm after it starts from a landed value."""
        before = self.reading(arm)
        answer = arm.ask_json(a_run_request(code if code is not None else a_write(a_frame())))
        self.assertEqual(answer.get("status"), "ok", told(answer))
        after = self.reading(arm)
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth") + 1,
                         "one writing run is one step: %r then %r" % (before, after))
        self.assertNotEqual(after.get("edit_identity"), before.get("edit_identity"),
                            "the write this criterion needs did not move the document: %r then %r"
                            % (before, after))
        self.assertEqual(after.get("cell"), after.get("edit_identity"),
                         "the step is not the value the cursor stands on: %r" % (after,))
        return before, after

    def a_run_that_did_not_finish(self, arm):
        """The run writes and then raises: the answer says so and the session stands where it did."""
        _before, landed = self.one_step(arm)
        answer = arm.ask_json(a_run_request(a_write_then_a_raise(a_frame())))
        self.assertEqual(answer.get("status"), "error",
                         "a run that raised is not a run that finished: %s" % told(answer))
        back = self.reading(arm)
        self.assertEqual(back, landed,
                         "a run that did not finish left what it landed standing: it was %r and it is %r"
                         % (landed, back))
        return answer

    def test_a_script_that_writes_and_then_raises_lands_nothing(self):
        self.a_run_that_did_not_finish(the_command_line_host())

    def test_the_window_rolls_the_same_script_back_the_same_way(self):
        self.a_run_that_did_not_finish(the_window())

    def test_a_failing_command_inside_a_run_does_not_carry_the_run_with_it(self):
        arm = the_window()
        self.one_step(arm)
        self.one_step(arm, a_command_that_fails())

    def test_a_failing_console_line_inside_a_run_does_not_carry_the_run_with_it(self):
        arm = the_window()
        self.one_step(arm)
        self.one_step(arm, a_console_line_that_fails_inside_a_run())

    def test_a_refused_call_the_run_catches_is_not_a_failure(self):
        arm = the_command_line_host()
        self.one_step(arm)
        self.one_step(arm, a_refused_call_the_run_catches())

    def test_the_command_line_and_the_window_agree_on_the_same_failure(self):
        on_the_command_line = self.a_run_that_did_not_finish(the_command_line_host())
        in_the_window = self.a_run_that_did_not_finish(the_window())
        self.assertEqual(on_the_command_line.get("status"), in_the_window.get("status"),
                         "the two front ends answered the same failing script differently: %s / %s"
                         % (told(on_the_command_line), told(in_the_window)))
        print("%s both said %r" % (LABEL, in_the_window.get("message")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
