#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import cmake_driver  # noqa: E402
import tmp_root  # noqa: E402
from test_82_i18n_catalog import strip_comments  # noqa: E402
from test_124_session_actions_are_operators import parse_rows  # noqa: E402
import test_144_the_internal_headers_are_guarded as guarded  # noqa: E402

HEADER = os.path.join(ROOT, "src", "session", "app_session.h")
WITNESS_ACTION = os.path.join(HERE, "witness_outside_calls_a_session_action.cpp")
WITNESSED_ACTION = "set_frame"
FAMILY_KIND = "Action"
# MSVC / clang / gcc 的诊断都带着「私有」这个词，判据只要求这一个词出现，不判整句措辞
ACCESS_FACT = "private"
TMP = tmp_root.tmp_dir("t148-session-actions-are-private")

ALLOWED_FACE = (
    ("construction", (
        "mmdm::gui::AppSession made{mmdm::gui::HostFacts{}};",
        "session_.set_profile(\"witness\");",
        "session_.set_viewport_size(1280, 800);",
        "session_.the_host_starts_the_session_in(\"export\");",
        "session_.use_the_host(nullptr, \"witness\");",
    )),
    ("readings", (
        "session_.state();",
        "session_.state_text();",
        "session_.physics();",
        "session_.selected_pose();",
        "session_.view_camera();",
        "session_.evidence();",
        "session_.appearance();",
        "session_.has_session();",
        "session_.views();",
        "session_.preview_cell();",
        "session_.profile_choice();",
        "session_.export_in_progress();",
        "session_.session_account();",
        "session_.front_end_record();",
        "session_.last_write_back();",
        "session_.carried_evidence();",
        "session_.project_path();",
        "session_.last_error();",
    )),
    ("borrow", (
        "session_.borrow_interaction_context(\"witness\", nullptr);",
    )),
    ("ask", (
        "session_.ask_the_user_for_a_path(mmdm::gui::FileDialogKind::OpenModel);",
    )),
    ("bookkeeping", (
        "session_.note_refusal(\"witness\", \"witness\", \"witness\");",
        "session_.note_console(\"print(1)\", \"ok\", true);",
        "session_.note_viewport_ledger(0, \"\", \"\", 0, 0, \"offscreen\");",
        "session_.note_viewport_assembly();",
        "session_.note_bone_pixel(0);",
        "session_.note_help_usage();",
        "session_.note_help_about();",
        "session_.note_quit(true, \"witness\");",
        "session_.note_playback(0, 0, 0, 0);",
    )),
    ("view-state", (
        "session_.orbit_view(1.0f, 2.0f);",
        "session_.pan_view(1.0f, 2.0f);",
        "session_.zoom_view(1);",
        "session_.align_view();",
        "mmdm::gui::ViewNavigationEvent navigation;",
        "session_.navigate_view(navigation);",
        "session_.toggle_view(\"panels\");",
    )),
    ("gesture", (
        "mmdm::gui::GizmoOp op;",
        "session_.mouse_op(op);",
    )),
    ("live objects", (
        "session_.timeline_session();",
        "session_.gizmo();",
    )),
)

WORLD = {}


def fold(text, limit=500):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]



CLASS_HEAD = re.compile(r"^\s*class\s+AppSession\b")
ACCESS_LINE = re.compile(r"^(public|private|protected)\s*:\s*$")
DECLARATION = re.compile(r"(?<![A-Za-z0-9_])([a-z_][a-z0-9_]*)\s*\(")


def header_text():
    with open(HEADER, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def class_faces(text):
    public = {}
    private = {}
    problems = []
    depth = 0
    section = None
    started = False
    opening = 0
    for number, line in enumerate(strip_comments(text).splitlines(), 1):
        if not started:
            if CLASS_HEAD.match(line):
                started = True
                opening = number
                depth = line.count("{") - line.count("}")
            continue
        if depth == 1:
            match = ACCESS_LINE.match(line.strip())
            if match:
                section = match.group(1)
                continue
            if section in ("public", "private"):
                target = public if section == "public" else private
                for declaration in DECLARATION.finditer(line):
                    target.setdefault(declaration.group(1), number)
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            return public, private, problems
    problems.append("the body of class AppSession never closes in %s (it starts at line %d): this criterion"
                    " cannot tell which side of it a name is declared on" % (HEADER, opening))
    return public, private, problems


def session_action_names(rows=None):
    rows = parse_rows() if rows is None else rows
    return {row["name"] for row in rows if row["kind"] == FAMILY_KIND}


def allowed_names():
    names = []
    for _category, calls in ALLOWED_FACE:
        for call in calls:
            match = re.search(r"\.([a-z_][a-z0-9_]*)\s*\(", call)
            if match:
                names.append(match.group(1))
    return names


def face_problems(public, private, family, problems=None):
    problems = list(problems or [])
    if not family:
        problems.append("the declaration table yielded not one %s row: 'no session action is on the public face'"
                        " would be true of an empty family (this criterion judges nothing)" % FAMILY_KIND)
    if not public:
        problems.append("AppSession's public face was read as empty: 'not one session action is on it' is then"
                        " true of nothing at all (the reader moved, or the class body changed shape)")
    if not private:
        problems.append("AppSession's private side was read as empty: 'they are still declared, just not out here'"
                        " cannot be judged against nothing")
    for name in sorted(family):
        if name in public:
            problems.append("%s is on AppSession's public face (line %d of src/session/app_session.h): it is a"
                            " session action, so a translation unit outside the session library must not be able"
                            " to call it - the window, the ports and the scripts reach it through its operator"
                            % (name, public[name]))
        elif name not in private:
            problems.append("%s is neither on the public face nor on the private side of AppSession: it left the"
                            " class, so 'it is not public' is true of a method nobody has" % name)
    return problems


def allowed_face_problems(public, problems=None):
    problems = list(problems or [])
    if not public:
        problems.append("AppSession's public face was read as empty: the allowed face below is judged against"
                        " nothing")
        return problems
    for name in allowed_names():
        if name not in public:
            problems.append("%s is not on AppSession's public face any more: the host face lost one of its names"
                            " - what outside code may still call is exactly this list" % name)
    return problems


def declaration_lines(text, name):
    pattern = re.compile(r"^[ \t]+[^\n]*\b%s\s*\([^\n]*;[ \t]*$" % re.escape(name), re.M)
    return [match.group(0) for match in pattern.finditer(text)]


def _the_one_declaration(name):
    lines = declaration_lines(header_text(), name)
    if len(lines) != 1:
        raise AssertionError("the declaration of %r is not exactly one line in %s (%d found): this counter-proof"
                             " has no reading" % (name, HEADER, len(lines)))
    return lines[0]


def became_public(name):
    line = _the_one_declaration(name)

    def patch(text):
        return text.replace(line, "public:\n" + line + "\nprivate:", 1)

    return patch


def became_private(name):
    line = _the_one_declaration(name)

    def patch(text):
        return text.replace(line, "private:\n" + line + "\npublic:", 1)

    return patch




def shadow_header(name, patch):
    text = header_text()
    patched = patch(text)
    if patched == text:
        raise AssertionError("the shadow copy of %s was not patched: this counter-proof would have no reading"
                             % HEADER)
    root = os.path.join(TMP, name)
    os.makedirs(os.path.join(root, "session"), exist_ok=True)
    path = os.path.join(root, "session", "app_session.h")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(patched)
    return root


def host_face_unit(directory):
    os.makedirs(directory, exist_ok=True)
    lines = ["//   generated by tests/test_148_the_session_actions_are_the_library_private.py",
             "//   the outside translation unit that has to compile: one call per allowed category",
             '#include "session/app_session.h"', "",
             "void witness_outside_uses_the_host_face(mmdm::gui::AppSession& session_) {"]
    for category, calls in ALLOWED_FACE:
        lines.append("    //   " + category)
        for call in calls:
            lines.append("    " + call)
    lines.extend(["}", ""])
    path = os.path.join(directory, "unit_outside_host_face.cpp")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))
    return path


def access_problems(result, name, extra=""):
    if result.returncode == 0:
        return ["%s compiles in a translation unit outside the session library: nothing stops an outside"
                " translation unit from calling a session action%s" % (name, extra)]
    text = (result.stdout or "") + (result.stderr or "")
    lowered = text.lower()
    missing = [fact for fact in (name.lower(), ACCESS_FACT) if fact not in lowered]
    if missing:
        return ["%s does not compile outside the session library, but that reading does not say %s: the"
                " diagnostic has to name the method and say it is not public%s (got: %s)"
                % (name, " and ".join(repr(fact) for fact in missing), extra, fold(text))]
    return []


def acceptance_problems(result, what, extra=""):
    if result.returncode == 0:
        return []
    return ["%s does not compile outside the session library: the host face is what an outside translation unit"
            " may still call, so this reading has to be green%s (got: %s)"
            % (what, extra, fold((result.stderr or "") + (result.stdout or "")))]


class CompletedReading(object):

    __slots__ = ("returncode", "stdout", "stderr")

    def __init__(self, returncode, stdout, stderr):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def world():
    if WORLD:
        return WORLD
    if not os.path.isfile(guarded.COMPILE_COMMANDS):
        raise AssertionError("there is no %s: the compile command is the evidence and this machine has none"
                             " (run mise run build first - that is not a skip, it is a missing criterion)"
                             % guarded.COMPILE_COMMANDS)
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        raise AssertionError("the compiler environment could not be resolved (%s: %s): the witnesses have to be"
                             " compiled by the toolchain that builds the library (run mise run build first)"
                             % (exc.label, exc.path))
    entries = guarded.compilations(guarded.COMPILE_COMMANDS)
    session = sorted((entry for entry in entries if guarded.is_under(entry["file"], guarded.SESSION_SRC)),
                     key=lambda entry: entry["file"].lower())
    if not session:
        raise AssertionError("not a single session-library translation unit is in %s: there is no compile command"
                             " to hand the witnesses" % guarded.COMPILE_COMMANDS)
    objects = os.path.join(TMP, "objects")
    os.makedirs(objects, exist_ok=True)
    WORLD.update({"compile": guarded.LibraryCompile(session[0], objects,
                                                    guarded.compiler_environment(toolchain))})
    return WORLD




class TheSessionActionsAreOffThePublicFaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.text = header_text()
        cls.public, cls.private, cls.shape = class_faces(cls.text)
        cls.family = session_action_names()
        print("[T148] the public face: %d name(s); the private side: %d name(s); the session actions read out of"
              " the declaration table: %d" % (len(cls.public), len(cls.private), len(cls.family)))

    def test_00_the_family_is_read_out_of_the_declaration_table(self):
        self.assertEqual(self.shape, [], "\n".join(self.shape))
        self.assertGreaterEqual(len(self.family), 18,
                                "only %d %s row(s) were read out of the declaration table: 'not one session"
                                " action is on the public face' would then be true of almost nothing"
                                % (len(self.family), FAMILY_KIND))
        for name in ("set_frame", "select_bone", "save_project", "pick", "set_preview"):
            self.assertIn(name, self.family, "%r is not in the family read out of the table" % name)

    def test_01_not_one_session_action_is_on_the_public_face(self):
        problems = face_problems(self.public, self.private, self.family, self.shape)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_every_session_action_is_still_declared_on_the_private_side(self):
        problems = [problem for problem in face_problems(self.public, self.private, self.family, self.shape)
                    if "left the class" in problem]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_host_face_is_still_on_the_public_face(self):
        problems = allowed_face_problems(self.public, self.shape)
        self.assertEqual(problems, [], "\n".join(problems))
        categories = [category for category, _calls in ALLOWED_FACE]
        self.assertGreaterEqual(len(categories), 8,
                                "the allowed face has only %d category(ies): it is a sample, not the list of"
                                " what is left" % len(categories))
        self.assertGreaterEqual(len(allowed_names()), 30,
                                "the allowed face table reads only %d name(s): it would be a sample, not the list"
                                % len(allowed_names()))

    def test_04_a_session_action_moved_back_to_the_public_face_is_red_and_named(self):
        self.assertEqual(face_problems(self.public, self.private, self.family, self.shape), [],
                         "the control group is red to begin with")
        public, private, shape = class_faces(became_public("set_frame")(self.text))
        problems = face_problems(public, private, self.family, shape)
        self.assertTrue(problems, "a public set_frame reads as 'the session actions are private': this criterion"
                                  " cannot see the door open")
        self.assertIn("set_frame is on AppSession's public face", "\n".join(problems), "\n".join(problems))

    def test_05_a_reading_hidden_on_the_private_side_is_red_and_named(self):
        self.assertEqual(allowed_face_problems(self.public, self.shape), [],
                         "the control group is red to begin with")
        public, _private, shape = class_faces(became_private("state")(self.text))
        problems = allowed_face_problems(public, shape)
        self.assertTrue(problems, "a private state() reads as 'the readings are still reachable': this criterion"
                                  " cannot see a method that left the host face")
        self.assertIn("state is not on AppSession's public face", "\n".join(problems), "\n".join(problems))

    def test_06_empty_faces_and_an_empty_family_are_red(self):
        self.assertTrue(face_problems(self.public, self.private, set(), self.shape), "an empty family went green")
        self.assertTrue(face_problems({}, self.private, self.family, self.shape),
                        "an empty public face went green")
        self.assertTrue(face_problems(self.public, {}, self.family, self.shape),
                        "an empty private side went green")
        self.assertTrue(allowed_face_problems({}, []), "an empty public face went green on the allowed list")
        _public, _private, shape = class_faces("int not_the_class() { return 0; }\n")
        self.assertTrue(shape, "a text without class AppSession reads as a clean face")




class TheCompilerTestifiesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.compile = world()["compile"]
        cls.unit = host_face_unit(os.path.join(TMP, "units"))

    def test_01_an_outside_call_of_a_session_action_does_not_compile(self):
        result = self.compile.run(WITNESS_ACTION, "outside-action", macro=False)
        problems = access_problems(result, WITNESSED_ACTION)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_the_host_face_compiles_for_an_outside_translation_unit(self):
        result = self.compile.run(self.unit, "outside-host-face", macro=False)
        problems = acceptance_problems(result, "the outside translation unit that calls the host face")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T148] the allowed face that compiles from outside: %s"
              % ", ".join("%s (%d)" % (category, len(calls)) for category, calls in ALLOWED_FACE))

    def test_03_a_public_session_action_compiles_and_that_judgement_turns_red(self):
        control = self.compile.run(WITNESS_ACTION, "outside-action-again", macro=False)
        self.assertEqual(access_problems(control, WITNESSED_ACTION), [],
                         "the control arm is red: the real tree does not refuse that call")
        shadow = shadow_header("shadow-action-public", became_public(WITNESSED_ACTION))
        result = self.compile.run(WITNESS_ACTION, "outside-action-public", macro=False, include_first=shadow)
        self.assertEqual(result.returncode, 0,
                         "the witness still does not compile with %s on the public side of a shadow copy of"
                         " app_session.h (%s): this counter-proof did not reach the door, so it says nothing (%s)"
                         % (WITNESSED_ACTION, shadow, fold((result.stderr or "") + (result.stdout or ""))))
        problems = access_problems(result, WITNESSED_ACTION,
                                   extra=" (fed the shadow copy where it is public: %s)" % shadow)
        self.assertTrue(problems, "with that declaration public again the call compiles just as well and the"
                                  " judgement stays green: this criterion cannot see an open door")
        self.assertIn(WITNESSED_ACTION, "\n".join(problems), "\n".join(problems))

    def test_04_hiding_one_reading_stops_that_witness(self):
        shadow = shadow_header("shadow-state-private", became_private("state"))
        result = self.compile.run(self.unit, "outside-host-face-state-private", macro=False, include_first=shadow)
        self.assertNotEqual(result.returncode, 0,
                            "the host-face witness still compiles with state() hidden on the private side of a"
                            " shadow copy of app_session.h (%s): that witness does not really walk the host face,"
                            " so the list of what is left would be a guess" % shadow)
        text = ((result.stdout or "") + (result.stderr or "")).lower()
        for fact in ("state", ACCESS_FACT):
            self.assertIn(fact, text, "that reading does not name %r, so it is not the reading this arm is about:"
                                      " %s" % (fact, fold(text)))
        control = self.compile.run(self.unit, "outside-host-face-control", macro=False)
        self.assertEqual(control.returncode, 0,
                         "the real header does not compile that witness: this counter-proof cannot tell the shadow"
                         " from the real one (%s)" % fold((control.stderr or "") + (control.stdout or "")))

    def test_05_a_failure_that_names_no_private_member_is_red(self):
        silent = CompletedReading(2, "", "witness(3): error C2065: 'x': undeclared identifier")
        problems = access_problems(silent, WITNESSED_ACTION)
        self.assertTrue(problems, "a typo reads as 'the door is shut': this criterion cannot tell a door from a typo")
        self.assertIn(WITNESSED_ACTION, "\n".join(problems), "\n".join(problems))
        self.assertIn(ACCESS_FACT, "\n".join(problems), "\n".join(problems))
        accepted = CompletedReading(0, "", "")
        problems = access_problems(accepted, WITNESSED_ACTION)
        self.assertTrue(problems, "a successful compile reads as 'the door is shut'")
        self.assertIn("compiles in a translation unit outside the session library", "\n".join(problems),
                      "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
