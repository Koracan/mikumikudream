#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from test_92_control_port import Port                  # noqa: E402

PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_hand_over", "viewport_beat_upload_and_draw")
HAND_OVER_PHASE = "viewport_beat_hand_over"
UPLOAD_AND_DRAW_PHASE = "viewport_beat_upload_and_draw"
#   那一拍到窗口的钱分两格：交接一格、上传+画一格。判据按名字取，不按位置。
WINDOW_HALF_PHASES = (HAND_OVER_PHASE, UPLOAD_AND_DRAW_PHASE)
PHASES_OP = "phases"
CALLS_KEY = "calls"
MS_KEY = "ms"
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
DECLARED_PHASE_TABLE = "phase_fields"
READ_COMMAND = "mmdm.invoke_operator('set_frame', frame=500)['data']\nmmdm.invoke_operator('appearance')['data']"
EDIT_COMMAND = "mmdm.invoke_operator('edit_pose', component='py', value=1.5)['data']"
SELECT_BONE = "mmdm.invoke_operator('select_bone', index=0)['data']"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def reading_problems(block, label):
    problems = []
    if not isinstance(block, dict):
        return ["%s: there is no phase block at all (%r)" % (label, block)]
    missing = sorted(set(PHASE_NAMES) - set(block))
    if missing:
        problems.append("%s: the phase block carries no reading for %s (it carries %r)"
                        % (label, ", ".join(missing), sorted(block)))
    for name in PHASE_NAMES:
        reading = block.get(name)
        if not isinstance(reading, dict):
            problems.append("%s: the reading for %s is not an object of two cells (%r)"
                            % (label, name, reading))
            continue
        calls = reading.get(CALLS_KEY)
        if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
            problems.append("%s: the call count of %s is not a count of runs (%r)"
                            % (label, name, calls))
        ms = reading.get(MS_KEY)
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or ms < 0:
            problems.append("%s: the milliseconds of %s are not a total in milliseconds (%r)"
                            % (label, name, ms))
    return problems


def delta_of(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def declared_phase_names_problems(label, declared, expected):
    problems = []
    missing = sorted(set(expected) - set(declared))
    extra = sorted(set(declared) - set(expected))
    if missing:
        problems.append("%s: the names this criterion expects are missing over there: %s (it declares %s)"
                        % (label, missing, sorted(declared)))
    if extra:
        problems.append("%s: it declares names this criterion does not expect: %s (it declares %s)"
                        % (label, extra, sorted(declared)))
    return problems


def read_declared_phase_names():
    proc = subprocess.run([CLI, "--api-json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("--api-json answered rc=%s: %s" % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    table = ((payload.get("control_port") or {}).get(DECLARED_PHASE_TABLE)) or []
    if not isinstance(table, list):
        raise AssertionError("the control port's %s is not a table of field declarations (%r)"
                             % (DECLARED_PHASE_TABLE, table))
    return [str(row.get("name") or "") for row in table if isinstance(row, dict)]


def named_ms(delta):
    return sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in delta)


def unnamed_ms_per_beat(cpu_ms, delta, beats):
    return round((float(cpu_ms) - named_ms(delta)) / float(beats), 6)


def the_window_half_names_money_problems(label, cpu_ms, beats, delta):
    problems = []
    for name in WINDOW_HALF_PHASES:
        reading = delta.get(name)
        if not isinstance(reading, dict):
            problems.append("%s: this reading carries no %s at all (it carries %s), so the money this beat"
                            " spends on getting the batch to the window is not named there"
                            % (label, name, sorted(delta)))
            continue
        half_ms = float(reading.get(MS_KEY) or 0.0)
        if half_ms <= 0.0:
            problems.append("%s: %s recorded %r over this stretch: a phase recorded as 0 leaves the unnamed"
                            " band exactly where it was, so that half of the money this beat spends on the"
                            " window is invisible again (%s)"
                            % (label, name, reading.get(MS_KEY), json.dumps(reading)))
    if problems:
        return problems
    with_it = unnamed_ms_per_beat(cpu_ms, delta, beats)
    blanked = dict(delta)
    for name in WINDOW_HALF_PHASES:
        blanked[name] = {CALLS_KEY: 0, MS_KEY: 0.0}
    without = unnamed_ms_per_beat(cpu_ms, blanked, beats)
    half_ms = sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in WINDOW_HALF_PHASES)
    per_beat = round(half_ms / float(beats), 6)
    if abs(round(without - with_it, 6) - per_beat) > 1e-6:
        problems.append("%s: blanking %s out grows the unnamed band by %r ms per beat while those phases"
                        " recorded %r ms over %r beat(s) (%r ms per beat): the band is not that sum"
                        % (label, " and ".join(WINDOW_HALF_PHASES), round(without - with_it, 6), half_ms, beats,
                           per_beat))
    return problems


def non_decreasing_problems(earlier, later, label):
    problems = []
    for name in sorted(set(earlier) | set(later)):
        was = earlier.get(name) if isinstance(earlier.get(name), dict) else {}
        now = later.get(name) if isinstance(later.get(name), dict) else {}
        for key in (CALLS_KEY, MS_KEY):
            if float(now.get(key) or 0.0) < float(was.get(key) or 0.0):
                problems.append("%s: %s went DOWN between two reads (%s: %r -> %r): this block is the"
                                " accumulation of a whole session, not a per-request reading"
                                % (label, name, key, was.get(key), now.get(key)))
    return problems


class ThePhasesOfACommandAreReadableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t102-phases")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.reads = []
        cls.answers = {}
        cls.brackets = {}

        before_any_session = cls.ask({"op": PHASES_OP})
        cls.answers[PHASES_OP] = set(before_any_session.keys())
        cls.before_any_session = before_any_session.get(PHASES_OP)
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.reads.append(("after the session was opened", cls.phases()))
        with_a_session = cls.ask({"op": PHASES_OP})
        cls.answers[PHASES_OP] = set(with_a_session.keys())
        cls.phase_block = with_a_session.get(PHASES_OP)
        cls.window_state = with_a_session.get("state") or {}

        cls.run_command(SELECT_BONE)
        cls.brackets["read"] = cls.bracket("set_frame+appearance", READ_COMMAND)
        cls.brackets["edit"] = cls.bracket("edit_pose", EDIT_COMMAND)
        cls.answers["run_script"] = set(cls.run_command("mmdm.invoke_operator('state')['data']").keys())
        cls.answers["widgets"] = set(cls.ask({"op": "widgets"}).keys())
        cls.answers["status"] = set(cls.ask({"op": "status"}).keys())

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        cls.reads.append(("%s: before" % label, before))
        answer = cls.run_command(code)
        after = cls.phases()
        cls.reads.append(("%s: after" % label, after))
        delta = delta_of(before, after)
        print("[T102] bracket %s: %s" % (label, code))
        print("[T102]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for name in PHASE_NAMES:
            reading = delta.get(name) or {}
            print("[T102]   %-24s calls=%-4s ms=%s"
                  % (name, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        return {"label": label, "code": code, "answer": answer, "delta": delta,
                "duration_ms": answer.get("duration_ms")}


    def test_a_session_without_a_real_window_reads_the_nine_phases_by_name(self):
        self.assertNotIn("has_window", self.window_state,
                         "the session state document still carries the window cell: %s"
                         % fold(json.dumps(self.window_state)))
        self.assertEqual(self.ask({"op": "run_operator", "operator": "window",
                                   "context": "invoke"}).get("exit_code"), 2,
                         "the window operator did not refuse by name on this offscreen window: %s"
                         % fold(json.dumps(self.window_state)))
        self.assertIs(self.window_state.get("has_session"), True,
                      "there is no session to read phases for: %s" % fold(json.dumps(self.window_state)))
        problems = reading_problems(self.phase_block, "a phase reading on that session")
        self.assertEqual(problems, [], "\n".join(problems))
        problems = reading_problems(self.before_any_session, "a phase reading before any session")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T102] the session reads the nine phases by name: %s" % json.dumps(self.phase_block))

    def test_an_ordinary_answer_carries_no_phase_block(self):
        ordinary = self.answers.get("run_script")
        with_the_block = self.answers.get(PHASES_OP)
        self.assertTrue(ordinary, "no run_script answer was recorded")
        self.assertTrue(with_the_block, "no phases answer was recorded")
        extra = sorted(with_the_block - ordinary)
        missing = sorted(ordinary - with_the_block)
        self.assertEqual(missing, [],
                         "the phases answer is missing fields the ordinary answer carries: %s" % missing)
        self.assertEqual(extra, [PHASES_OP],
                         "a phases answer differs from an ordinary answer by %s, and the only thing it"
                         " may add is %r (an ordinary answer carrying a phase block would make every"
                         " answer a reading)" % (extra, PHASES_OP))
        for op in ("status", "widgets"):
            keys = self.answers.get(op) or set()
            self.assertNotIn(PHASES_OP, keys,
                             "a %s answer carries a phase block too (%s): the reading is supposed to"
                             " appear only in the answer to the request that asks for it"
                             % (op, sorted(keys)))

    def test_the_two_readings_only_grow_between_reads(self):
        problems = []
        for (was_label, was), (now_label, now) in zip(self.reads, self.reads[1:]):
            problems += non_decreasing_problems(was, now, "%s -> %s" % (was_label, now_label))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bracket_moved_at_least_one_of_the_two_readings(self):
        for name, bracket in sorted(self.brackets.items()):
            moved = [phase for phase in PHASE_NAMES
                     if int((bracket["delta"].get(phase) or {}).get(CALLS_KEY) or 0) > 0]
            self.assertTrue(moved, "the %s bracket moved not one call count: %s"
                            % (name, json.dumps(bracket["delta"])))

    def test_the_names_are_the_ones_the_declaration_declares(self):
        declared = read_declared_phase_names()
        print("[T102] the declaration declares these phase names: %s" % json.dumps(sorted(declared)))
        problems = declared_phase_names_problems("the port declaration (mmdm --api-json)",
                                                declared, PHASE_NAMES)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(sorted(self.phase_block), sorted(PHASE_NAMES),
                         "the answer carries %s while this criterion expects %s"
                         % (sorted(self.phase_block), sorted(PHASE_NAMES)))
        for name in WINDOW_HALF_PHASES:
            self.assertIn(name, self.phase_block,
                          "the half of one beat that %s is read out of the accumulations by name too: %s"
                          % (name, json.dumps(self.phase_block)))
        counter = declared_phase_names_problems(
            "a declaration that has no name for the two halves of the beat",
            [name for name in declared if name not in WINDOW_HALF_PHASES], PHASE_NAMES)
        self.assertTrue(counter, "a declaration without %s is judged as fine => this criterion spins on"
                                 " nothing" % " and ".join(WINDOW_HALF_PHASES))
        self.assertIn(HAND_OVER_PHASE, "\n".join(counter),
                      "when it goes red it has to name the phase that is missing: %s" % counter)


if __name__ == "__main__":
    unittest.main(verbosity=2)
