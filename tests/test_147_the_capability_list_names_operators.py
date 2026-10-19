#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from api_json_support import operator_face  # noqa: E402

class Capability(tuple):

    __slots__ = ()

    def __new__(cls, visible, operator, why):
        return tuple.__new__(cls, (visible, operator, why))

    visible = property(lambda self: self[0])
    operator = property(lambda self: self[1])
    why = property(lambda self: self[2])

    def renamed(self, operator):
        return Capability(self.visible, operator, self.why)


CAPABILITY_LIST = (
    Capability("file.new_project", "new_project",
               "the File menu's new-project row clears the session, the undo stack and the selection:"
               " new_project is that whole step and nothing else"),
    Capability("file.import_pmx", "open_model",
               "the File menu's import-PMX row asks for one .pmx and takes that model into the session:"
               " open_model takes exactly that path and installs exactly that model"),
    Capability("file.import_vmd", "open_motion",
               "the File menu's import-VMD row asks for one .vmd and puts that motion into the session:"
               " open_motion takes exactly that path and installs exactly that motion"),
    Capability("file.open_project", "open_project",
               "the File menu's open-project row reads one project file into the session: open_project"
               " takes that path and reads that project"),
    Capability("file.save_project", "save_project",
               "the File menu's save row (and the save branch of the close-the-window flow) writes the"
               " session into its project file: save_project is that write, including the path it asks"
               " for only when the session has no landing place yet"),
    Capability("file.export_baked_vmd", "export_baked_vmd",
               "the File menu's export row bakes this session's motion into a VMD: export_baked_vmd is"
               " that bake, and the file it writes is the one the command line writes byte for byte"),
    Capability("timeline.scrub", "set_frame",
               "the timeline's slider and its frame / time fields move the session's cursor to a frame:"
               " set_frame moves that same cursor (the panel additionally runs the world so it can draw,"
               " which is the panel's own business)"),
    Capability("outliner.bone_row", "select_bone",
               "clicking a bone row in the outliner selects that bone: select_bone takes the bone index"
               " and selects it"),
    Capability("outliner.model_row", "select_model",
               "clicking the outliner's first row selects the model itself instead of a bone:"
               " select_model is that selection with no bone in it"),
    Capability("viewport.click", "pick",
               "clicking a pixel of the viewport selects the bone under it, and a click that hits no bone"
               " clears the selection: pick takes that pixel pair and does exactly that"),
    Capability("properties.pose_field", "edit_pose",
               "typing a new number into a pose field of the properties panel changes that one pose"
               " component of the selected bone: edit_pose takes the component and the value and sets it"),
    Capability("edit.keypose", "keypose",
               "the Edit menu's key row writes the pose the window is showing into a key at the frame it"
               " is showing: keypose takes the bone and the frame and writes that pose as a key"),
    Capability("viewport.drag_handle", "motion_set_key",
               "dragging a translate or rotate handle onto a bone writes that bone's transform at that"
               " frame: the drag is input, the write it produces is motion_set_key"),
    Capability("viewport.grab_handle", "ik_takeover",
               "dragging a grab handle on an IK chain takes that frame over through the solver - the"
               " takeover marker is what makes a grab different from a plain drag: ik_takeover is the"
               " writer of that marker"),
    Capability("edit.undo", "undo",
               "the Edit menu's undo row steps the session's undo stack back one step: undo steps that"
               " same stack back one step"),
    Capability("edit.redo", "redo",
               "the Edit menu's redo row steps the session's undo stack forward one step: redo steps that"
               " same stack forward one step"),
    Capability("view.export_preview", "set_preview",
               "the View menu's export-preview row puts the session in the export preview: set_preview"
               " takes the preview's name, and 'export' is that one"),
    Capability("view.real_time_preview", "set_preview",
               "the View menu's real-time-preview row puts the session in the real-time preview: the same"
               " set_preview row, with the other name"),
    Capability("view.physics_toggle", "toggle_physics",
               "the View menu's physics row switches the session's physics profile and rebuilds the"
               " session with it: toggle_physics switches that profile"),
    Capability("view.reset_physics", "reset_physics",
               "the View menu's reset-physics row discards the physics world's history and reseeds it on"
               " the frame the session stands on: reset_physics is that reset"),
)

MINIMUM_ROWS = 16


def cells_of(row):
    try:
        visible, operator, why = row
    except (TypeError, ValueError):
        return "", "", ""
    return tuple(str(cell or "").strip() for cell in (visible, operator, why))


def capability_problems(capabilities, operator_names):
    problems = []
    rows = tuple(capabilities or ())
    names = set(operator_names or ())
    if not rows:
        problems.append("the capability list is EMPTY: this criterion judges nothing then (an empty list is"
                        " not 'the window can change nothing' but 'nobody looked')")
    if not names:
        problems.append("the exit reported not one operator name: every row below is judged against"
                        " nothing (the reading came up short, or the machine-readable exit moved)")
    seen = {}
    for position, row in enumerate(rows, 1):
        visible, operator, why = cells_of(row)
        label = ("row %d (%s -> %s)" % (position, visible or "(no stable name)",
                                        operator or "(no operator name)"))
        if not visible:
            problems.append("%s carries no stable name for the thing the user sees" % label)
        elif visible in seen:
            problems.append("%s repeats the stable name of row %d: one user-visible thing is one row"
                            " (two rows leave it open which one the user did)" % (label, seen[visible]))
        else:
            seen[visible] = position
        if not why:
            problems.append("%s carries no sentence saying why the two are one thing" % label)
        if not operator:
            problems.append("%s names no operator at all" % label)
        elif operator not in names:
            problems.append("%s names the operator %s, and the exit does not report that operator (the row:"
                            " %s -> %s: %s)" % (label, operator, visible, operator, why))
    return problems


def row_naming(operator, capabilities=None):
    capabilities = CAPABILITY_LIST if capabilities is None else capabilities
    return [row for row in capabilities if cells_of(row)[1] == operator]


class TheCapabilityListTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.face = operator_face()
        cls.names = set(cls.face)
        named = {cells_of(row)[1] for row in CAPABILITY_LIST}
        print("[T147] capability rows: %d, naming %d distinct operator(s) of the %d the exit reports"
              % (len(CAPABILITY_LIST), len(named), len(cls.names)))

    def test_the_exit_really_reports_operators(self):
        self.assertGreaterEqual(len(self.names), 20,
                                "the exit reports only %d operator(s): the reading or the exit moved"
                                % len(self.names))
        self.assertIn("pick", self.names)

    def test_the_list_covers_the_change_tier(self):
        self.assertGreaterEqual(len(CAPABILITY_LIST), MINIMUM_ROWS,
                                "the capability list has only %d row(s): a whole family of the change"
                                " tier is gone (view state / help / quit / bookkeeping are the only ones"
                                " that belong out of it)" % len(CAPABILITY_LIST))

    def test_every_row_names_an_operator_the_exit_reports(self):
        problems = capability_problems(CAPABILITY_LIST, self.names)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_empty_list_or_an_empty_exit_is_red(self):
        self.assertTrue(capability_problems((), self.names), "an empty capability list went green")
        self.assertTrue(capability_problems(CAPABILITY_LIST, ()), "an empty exit went green")

    def test_a_renamed_operator_is_red_and_names_that_line(self):
        self.assertEqual(capability_problems(CAPABILITY_LIST, self.names), [],
                         "the control group is red to begin with")
        victim = CAPABILITY_LIST[0]
        doctored = (victim.renamed(victim.operator + "_renamed"),) + tuple(CAPABILITY_LIST[1:])
        problems = capability_problems(doctored, self.names)
        named = "\n".join(problems)
        self.assertTrue(problems, "a row whose operator name was changed stayed green")
        self.assertIn(victim.visible, named, named)
        self.assertIn(victim.operator + "_renamed", named, named)

    def test_an_operator_the_exit_dropped_is_red_and_names_that_line(self):
        rows = row_naming("ik_takeover")
        self.assertEqual(len(rows), 1,
                         "the list names ik_takeover on %d row(s): the counter-proof needs exactly one"
                         % len(rows))
        victim = rows[0]
        dropped = self.names - {victim.operator}
        problems = capability_problems(CAPABILITY_LIST, dropped)
        named = "\n".join(problems)
        self.assertTrue(problems, "an operator the exit quietly dropped stayed green")
        self.assertIn(victim.visible, named, named)
        self.assertIn("does not report that operator", named, named)

    def test_an_incomplete_row_is_red_and_names_that_line(self):
        victim = CAPABILITY_LIST[1]
        arms = {
            "no operator name": (victim.renamed(""), "names no operator at all"),
            "no sentence": (Capability(victim.visible, victim.operator, ""),
                            "carries no sentence saying why the two are one thing"),
            "a stable name twice": (Capability(CAPABILITY_LIST[0].visible, "pick",
                                              "the same row again"),
                                    "repeats the stable name of row"),
            "not even three cells": (("only_a_name",), "carries no stable name"),
        }
        for arm, (broken, expected) in sorted(arms.items()):
            with self.subTest(arm=arm):
                problems = capability_problems((CAPABILITY_LIST[0], broken), self.names)
                named = "\n".join(problems)
                self.assertTrue(problems, "the arm %r went green" % arm)
                self.assertIn(expected, named, named)


if __name__ == "__main__":
    unittest.main(verbosity=2)
