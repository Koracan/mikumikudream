#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
from test_66_viewport_navigation import INJECTIONS, PIXEL_OF, STEP, text_of  # noqa: E402

MODEL = "assets/fixtures/single-joint-pendulum.pmx"
MOTION = "assets/fixtures/single-joint-pendulum.vmd"
BONE = 0
# 两个挪到的帧必须与答案点名的那一帧不同，否则两处合法落点重合、判据空转
SETUP_FRAME = 5
SECOND_FRAME = 2

# 抓整词 frame=：upload_frame= 不算（下划线是词的一部分）
FRAME_CELL = re.compile(r"\bframe=(?P<frame>-?\d+)")

OPS = ("open-model:" + MODEL, "open-motion:" + MOTION,
       "frame:%d" % SETUP_FRAME, "pixel-of:%d" % BONE,
       "frame:%d" % SECOND_FRAME, "pixel-of:%d" % BONE)

# 设游标那条 op 与只读那条 op 之间没有别的 op，所以前者的收尾状态就是后者的起点
READS = ((2, SETUP_FRAME, 3), (4, SECOND_FRAME, 5))

PARKED_ON_THE_OLD_FRAME = "old-frame"
PARKED_ON_THE_NAMED_FRAME = "named-frame"
PARKED_SOMEWHERE_ELSE = "third-place"
UNREADABLE = "unreadable"

LEGAL = (PARKED_ON_THE_OLD_FRAME, PARKED_ON_THE_NAMED_FRAME)


def run_probe(*ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_probe got extra keyword arguments: %r" % (kwargs,))
    argv = ["window_probe"]
    for op in ops:
        argv += ["--op", op]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def _line_map(proc, pattern):
    out = {}
    for line in proc.stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out[int(fields["index"])] = fields
    return out


def cursor_after(proc, index):
    row = _line_map(proc, STEP).get(index)
    if row is None:
        raise AssertionError("the probe printed no [STEP] line for op #%d, so the cursor after it was never"
                             " read:\n%s" % (index, text_of(proc)[-800:]))
    match = FRAME_CELL.search(row["state"])
    if match is None:
        raise AssertionError("the state cell of op #%d carries no frame at all (a cell that was not read is"
                             " RED, it is not 'the cursor stayed put'):\n%s" % (index, row["raw"]))
    return int(match.group("frame"))


def named_frame(proc, index):
    row = _line_map(proc, PIXEL_OF).get(index)
    if row is None:
        raise AssertionError("op #%d has no [PIXEL-OF] line, so no frame was named by the answer:\n%s"
                             % (index, text_of(proc)[-800:]))
    if row["ok"] != "1":
        raise AssertionError("op #%d refused the bone pixel, so the answer named no frame and this criterion"
                             " has nothing to judge (a refusal is not a green):\n%s" % (index, row["raw"]))
    return int(row["frame"])


def cursor_verdict(before, named, after):
    for label, value in (("before", before), ("named", named), ("after", after)):
        if isinstance(value, bool) or not isinstance(value, int):
            return UNREADABLE, ("the %s frame of this read is not a frame number (%r) - a cell that was not"
                                " read is RED, it is not 'the cursor stayed put'" % (label, value))
    if after == before:
        return PARKED_ON_THE_OLD_FRAME, (
            "the cursor came to rest at frame %d - the frame it was already on before this read"
            " (the answer named frame %d)" % (after, named))
    if after == named:
        return PARKED_ON_THE_NAMED_FRAME, (
            "the cursor came to rest at frame %d - the frame the answer itself named (it was on frame %d"
            " before the read)" % (after, before))
    return PARKED_SOMEWHERE_ELSE, (
        "the cursor came to rest at frame %d, which is neither the frame it was on before this read"
        " (frame %d) nor the frame the answer named (frame %d)" % (after, before, named))


def cursor_problems(readings):
    if not readings:
        return ["nothing was judged: this run carried no (before / named / after) triple at all - an empty"
                " set is RED, it is not 'the cursor stayed put everywhere'"]
    problems = []
    for label, before, named, after in readings:
        branch, why = cursor_verdict(before, named, after)
        if branch not in LEGAL:
            problems.append("%s: %s" % (label, why))
    return problems


class TheJudgementTest(unittest.TestCase):

    def test_the_old_frame_is_one_of_the_two_places(self):
        branch, why = cursor_verdict(5, 0, 5)
        self.assertEqual(branch, PARKED_ON_THE_OLD_FRAME, why)
        self.assertIn("frame 5", why, why)

    def test_the_named_frame_is_the_other_place(self):
        branch, why = cursor_verdict(5, 0, 0)
        self.assertEqual(branch, PARKED_ON_THE_NAMED_FRAME, why)
        self.assertIn("frame 0", why, why)

    def test_a_third_place_is_red_and_names_all_three_frames(self):
        branch, why = cursor_verdict(5, 0, 7)
        self.assertEqual(branch, PARKED_SOMEWHERE_ELSE, why)
        for frame in ("frame 7", "frame 5", "frame 0"):
            self.assertIn(frame, why,
                          "a red has to name all three frames (where it landed / where it was / what the"
                          " answer named); this one does not say %r: %s" % (frame, why))
        self.assertEqual(cursor_problems([("op 3 (pixel-of:0)", 5, 0, 7)]),
                         ["op 3 (pixel-of:0): " + why],
                         "the same bad input has to come out of the set-level judgement too")

    def test_a_cell_that_was_not_read_is_red_not_green(self):
        for readings in ((None, 0, 0), (5, None, 5), (5, 0, None), (5, 0, "5")):
            with self.subTest(readings=readings):
                branch, why = cursor_verdict(*readings)
                self.assertEqual(branch, UNREADABLE,
                                 "a cell that was not read was taken for a green: %r -> %s"
                                 % (readings, why))
                self.assertEqual(len(cursor_problems([("op 3 (pixel-of:0)",) + readings])), 1)

    def test_a_run_that_carried_no_reading_at_all_is_red(self):
        problems = cursor_problems([])
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("nothing was judged", problems[0])
        self.assertEqual(cursor_problems([("op 3 (pixel-of:0)", 5, 0, 0)]), [])


class _FakeProbe(object):

    def __init__(self, text):
        self.stdout = text
        self.stderr = ""
        self.returncode = 0


FAKE_STEP = (
    "[STEP] window op 3 pixel-of:0 ok=1 status=ok action=pixel_of command=pixel_of account_delta=0"
    " account_lines=1 record_delta=1 record_lines=1 upload=frame:99 viewport=frame:99"
    " upload_vertices=1 upload_indices=1 upload_frame=99"
    " state=has_session=1 frame=5 start=0 end=40 load_end=40 upload_error=- message=nothing\n")
FAKE_PIXEL_OF = (
    "[PIXEL-OF] window op 3 ok=1 bone=0 name='x' frame=7 size=1x1 world=(0,0,0) pixel=(0,0)"
    " look_at=(0,0,0) look_at_pixel=(0,0) camera=- view=[] projection=[] error=-\n")


class TheReadingTest(unittest.TestCase):

    def test_the_cursor_comes_from_the_state_cell_and_not_from_a_neighbouring_cell(self):
        proc = _FakeProbe(FAKE_STEP + FAKE_PIXEL_OF)
        self.assertEqual(cursor_after(proc, 3), 5, "the cursor was not read off the state cell")
        self.assertEqual(named_frame(proc, 3), 7, "the frame the answer named was not read off [PIXEL-OF]")

    def test_a_missing_line_or_cell_is_red_and_never_a_zero(self):
        for text in (FAKE_PIXEL_OF, FAKE_STEP.replace(" frame=5", "")):
            with self.subTest(read="the cursor", text=text):
                with self.assertRaises(AssertionError):
                    cursor_after(_FakeProbe(text), 3)
        for text in (FAKE_STEP, FAKE_STEP + FAKE_PIXEL_OF.replace("ok=1", "ok=0")):
            with self.subTest(read="the named frame", text=text):
                with self.assertRaises(AssertionError):
                    named_frame(_FakeProbe(text), 3)


class TheCursorParksOnOneOfTwoFramesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(*OPS)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def readings(self):
        out = []
        for setter, expected_before, read_only in READS:
            out.append({
                "label": "op %d (%s) -> op %d (%s)" % (setter, OPS[setter], read_only, OPS[read_only]),
                "expected_before": expected_before,
                "before": cursor_after(self.proc, setter),
                "named": named_frame(self.proc, read_only),
                "after": cursor_after(self.proc, read_only),
            })
        return out

    def test_the_two_legal_places_really_are_two_places_this_time(self):
        for read in self.readings():
            self.assertEqual(read["before"], read["expected_before"],
                             "%s: the cursor was not on the frame this run asked for before the read, so this"
                             " read is not the one this criterion set up" % read["label"])
            self.assertNotEqual(read["before"], read["named"],
                                "%s: the frame the answer named is the frame the cursor was already on, so"
                                " the two legal places are one place and this criterion would run vacuously"
                                % read["label"])

    def test_a_third_landing_place_would_be_red_on_this_runs_own_numbers(self):
        for read in self.readings():
            third = max(read["before"], read["named"]) + 1
            problems = cursor_problems([(read["label"], read["before"], read["named"], third)])
            self.assertEqual(len(problems), 1,
                             "%s: a landing place of %d (neither %d nor %d) was taken for a green: %r"
                             % (read["label"], third, read["before"], read["named"], problems))
            for frame in (third, read["before"], read["named"]):
                self.assertIn("frame %d" % frame, problems[0],
                              "%s: the red does not name frame %d: %s"
                              % (read["label"], frame, problems[0]))

    def test_the_cursor_parks_on_the_old_frame_or_the_one_the_answer_named(self):
        readings = self.readings()
        self.assertEqual(len(readings), len(READS), readings)
        problems = cursor_problems([(read["label"], read["before"], read["named"], read["after"])
                                    for read in readings])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
