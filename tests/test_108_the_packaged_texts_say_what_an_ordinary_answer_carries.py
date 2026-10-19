#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import ast
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc            # noqa: E402
import control_port_doc    # noqa: E402
import skill_doc           # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from test_13_gui_shell import run_gui   # noqa: E402
import tmp_root            # noqa: E402

TMP = tmp_root.tmp_dir("t108-packaged-texts")
PACKAGE = os.path.join(TMP, "package")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MCP_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
CELLS_PREFIX = "CELLS "

ABSENT = ("absent", "not in", "not part of", "does not carry", "carries no", "leaves it out",
          "not there", "missing", "nobody named")
NAMED = ("name", "named", "names it", "asks for", "ask for", "by name", "on demand", "on-demand")
NOT_BEFORE = ("previous", "older", "earlier", "last time", "copy of", "before")
LOOK = ("look at", "on screen", "what it shows", "you are looking at", "editing", "see")
DELIVER = ("deliver", "delivery", "criteria", "criterion", "judge", "reproducib", "export")
REPRODUCIBLE = ("reproducib", "bit for bit", "bit-for-bit", "same reading", "same bytes")

MENU = ("menu",)
SETS = ("set the value", "sets the value", "sets it", "sets that", "set it to", "assign",
        "sets the mode")
TOGGLES = ("toggle", "invert", "flip", "complement")
REFUSED = ("refused by name", "refused", "rejected", "rejects", "refusal")
UNKNOWN = ("not one of the two", "unknown", "unrecognised", "unrecognized", "a name it does not know",
           "nonsense name")
FALLBACK = ("falling back", "fall back", "fallback", "default")
REAL_WINDOW = ("real window", "real one this platform", "window is a real one", "can actually draw",
               "can draw", "real display", "headless")
DEFAULT = ("opens in", "starts in", "default", "runs unless")
SYNCHRONOUS = ("synchronous", "synchronously", "waits", "wait for", "before the command answers",
               "answers when the work is done", "answers when it is done", "comes back when")
REBUILD = ("rebuild", "replay", "runs it from the start frame", "from the start frame")
PREROLL = ("pre-roll", "preroll", "pre roll")
SAME_BYTES = ("same bytes", "bit for bit", "bit-for-bit", "identical bytes", "the same bytes")
PRODUCT = ("product", "delivery", "bake", "write back")
NEVER_REACHES = ("never reach", "cannot reach", "does not reach", "never pollute", "cannot pollute",
                 "never touches", "cannot touch")
DISCARD = ("discard", "history", "reseed", "reseeded", "seed")
MOTION = ("motion",)
NO_UNDO = ("no undo", "not an edit", "undo entry", "undo stack", "leaves no undo")

CLAIMS = (
    ("the edit-data digest and the product's bytes are produced only when a request names them",
     (("all", ("evidence",)), ("any", ABSENT), ("any", NAMED))),
    ("the batch of bytes the viewport uploads is produced only when a request names it",
     (("all", ("appearance",)), ("any", ABSENT), ("any", NAMED))),
    ("the live widget readings and the phase accumulations are the two on-demand blocks",
     (("all", ("widgets", "phases")), ("any", ABSENT), ("any", NAMED))),
    ("a cell nobody named is absent, not the copy of an earlier answer",
     (("any", ABSENT), ("any", NOT_BEFORE), ("any", NAMED))),
    ("one preview is the one you look at, the other is the one delivery and criteria read",
     (("all", ("real-time", "export")), ("any", LOOK), ("any", DELIVER))),
    ("the shortest path to a reproducible reading is the export preview first, then the reading",
     (("all", ("export",)), ("any", ("first", "before")), ("any", REPRODUCIBLE))),
    ("which copy you are looking at: the export preview is the reproducible one delivery and criteria"
     " read, the real-time preview is the one you look at and is not reproducible",
     (("all", ("real-time", "export")), ("any", LOOK), ("any", DELIVER), ("any", REPRODUCIBLE))),
    ("the switch is the set_preview operator that sets the value it is given (never a toggle), the window's"
     " menu carries the same operator, and --preview declares the mode when the session is opened",
     (("all", ("set_preview", "--preview")), ("any", MENU), ("any", SETS), ("any", TOGGLES))),
    ("a preview name that is not one of the two is refused by name instead of falling back to the"
     " default",
     (("any", REFUSED), ("any", UNKNOWN), ("any", FALLBACK))),
    ("a session whose window is a real one this platform can draw in opens in the real-time preview,"
     " and every other session opens in the export preview",
     (("all", ("real-time", "export")), ("any", REAL_WINDOW), ("any", DEFAULT))),
    ("switching to the export preview synchronously rebuilds the world and runs it from the start"
     " frame to the frame the session stands on, pre-roll included, before the command answers",
     (("all", ("export",)), ("any", SYNCHRONOUS), ("any", REBUILD), ("any", PREROLL))),
    ("the same edit writes the same bytes in both previews, so the real-time preview never reaches"
     " the product delivery reads",
     (("any", SAME_BYTES), ("any", ("edit",)), ("any", PRODUCT), ("any", NEVER_REACHES))),
    ("reset_physics discards the world's history, reseeds it on the frame the session stands on, and"
     " does not touch the motion, does not move the frame number and leaves no undo entry",
     (("all", ("reset_physics",)), ("any", DISCARD), ("any", MOTION), ("any", NO_UNDO))),
)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def paragraphs(text):
    out, current = [], []
    for line in str(text).splitlines():
        if line.strip():
            current.append(line)
        elif current:
            out.append("\n".join(current))
            current = []
    if current:
        out.append("\n".join(current))
    return out


def says(paragraph, requirements):
    low = paragraph.lower()
    for kind, items in requirements:
        if kind == "all":
            if not all(str(item).lower() in low for item in items):
                return False
        elif not any(str(item).lower() in low for item in items):
            return False
    return True


def describe(requirements):
    parts = []
    for kind, items in requirements:
        parts.append("%s of %s" % ("all" if kind == "all" else "any",
                                   ", ".join(repr(item) for item in items)))
    return " + ".join(parts)


def claim_hits(text, requirements):
    return [paragraph for paragraph in paragraphs(text) if says(paragraph, requirements)]


def claim_problems(text, label, claims):
    problems = []
    for what, requirements in claims:
        if not claim_hits(text, requirements):
            problems.append("%s: nothing in %s says \"%s\" (no paragraph carries %s) - that sentence has"
                            " to be there" % (label, label, what, describe(requirements)))
    return problems


def without_the_claim(text, requirements):
    kept = [paragraph for paragraph in paragraphs(text) if not says(paragraph, requirements)]
    return "\n\n".join(kept) + "\n"




GUI_EXIT = "mmdm_gui --api-json"


def api_exit():
    proc = run_gui("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s answered rc=%s: %s" % (GUI_EXIT, proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)


def rendered_texts(payload):
    doc = api_doc.api_doc_text(payload)
    return {
        skill_doc.SKILL_DOC_PATH: skill_doc.skill_doc_text(payload, doc),
        api_doc.API_DOC_PATH: doc,
        control_port_doc.CONTROL_PORT_DOC_PATH: control_port_doc.control_port_doc_text(payload),
    }


class TheThreeTextsSayWhatAnOrdinaryAnswerCarriesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_exit()
        cls.texts = rendered_texts(cls.payload)

    def test_the_readings_are_not_empty(self):
        self.assertEqual(len(self.texts), 3,
                         "the three texts of the package did not all render: %r" % sorted(self.texts))
        for path, text in sorted(self.texts.items()):
            with self.subTest(path=path):
                self.assertGreater(len(text.splitlines()), 5, "%s rendered as an empty thing" % path)
        self.assertGreaterEqual(len(CLAIMS), 6, "the claim table lost an entry: %r" % (CLAIMS,))

    def test_every_claim_is_said_in_every_one_of_the_three_texts(self):
        problems = []
        for path, text in sorted(self.texts.items()):
            found = paragraphs(text)
            print("[T108] %s: %d line(s), %d paragraph(s)" % (path, len(text.splitlines()), len(found)))
            for what, requirements in CLAIMS:
                hits = claim_hits(text, requirements)
                print("[T108]   %-4s %s <- %s" % (len(hits) and "ok" or "MISS", what,
                                                 fold(hits[0], 96) if hits else "(no paragraph says it)"))
                if not hits:
                    problems.append("%s: nothing in %s says \"%s\" (no paragraph carries %s) - that"
                                    " sentence has to be there"
                                    % (path, path, what, describe(requirements)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim(self):
        for path, text in sorted(self.texts.items()):
            self.assertEqual(claim_problems(text, path, CLAIMS), [],
                             "the control arm is red to begin with: %s" % path)
            for what, requirements in CLAIMS:
                with self.subTest(path=path, claim=what):
                    trimmed = without_the_claim(text, requirements)
                    self.assertNotEqual(trimmed, text,
                                        "this injection dropped no paragraph => it judges nothing (%s / %s)"
                                        % (path, what))
                    problems = claim_problems(trimmed, path, CLAIMS)
                    self.assertIn(what, "\n".join(problems),
                                  "after that sentence was taken out the criterion has to name the claim"
                                  " %r: %s" % (what, "\n".join(problems) or "(no problem at all)"))




def stage_package():
    shutil.rmtree(PACKAGE, ignore_errors=True)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in MCP_FILES:
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def py_run(code, data_dir):
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py"), "py", code],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=TMP)


def response_of(proc):
    try:
        return json.loads(proc.stdout.rstrip(bytes([0])).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def example_problems(label, proc):
    blob = fold(proc.stdout.decode("utf-8", "replace") + " / " + proc.stderr.decode("utf-8", "replace"))
    response = response_of(proc)
    problems = []
    if proc.returncode != 0:
        problems.append("%s: the documented example did not run under py (rc=%s): %s"
                        % (label, proc.returncode, blob))
    if response is None:
        problems.append("%s: py answered no JSON object at all: %s" % (label, blob))
        return problems
    if response.get("exit_code") != 0:
        problems.append("%s: the documented example is not a judged-yes run (exit_code=%r): %s"
                        % (label, response.get("exit_code"), blob))
    if response.get("refused"):
        problems.append("%s: the documented example was refused: %s" % (label, blob))
    if str(response.get("traceback") or "").strip():
        problems.append("%s: the documented example came back with a traceback: %s" % (label, blob))
    state = response.get("state") or {}
    if state.get("has_session") is not True:
        problems.append("%s: the documented example did not run in a session (has_session=%r): %s"
                        % (label, state.get("has_session"), blob))
    return problems


def printed_lists(response):
    out = []
    for line in str(response.get("text") or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith("["):
            continue
        try:
            value = ast.literal_eval(stripped)
        except (ValueError, SyntaxError):
            return None
        if not isinstance(value, list):
            return None
        out.append([str(item) for item in value])
    return out


A_SCRIPT_THAT_READS_THE_ABSENT_CELL = ("import mmdm",
                                       chr(112) + "rint(mmdm.invoke_operator('state')['data'][" + chr(34)
                                       + "product_sha256" + chr(34) + "])")




DELETED_DOC_GROUP = "## Session commands"


def doc_fenced_examples(text):
    blocks, current = [], None
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if current is None:
            if stripped.startswith(api_doc.API_DOC_CODE_FENCE):
                current = []
            continue
        if stripped == api_doc.API_DOC_CODE_FENCE:
            blocks.append(current)
            current = None
            continue
        current.append(line)
    return blocks


def declared_example_problems(text):
    declared = []
    module_example = api_doc.api_doc_module_example(text)
    if module_example is not None:
        declared.append(list(module_example))
    for _name, section in sorted(api_doc.api_doc_entry_sections(text).items()):
        if section.get("example"):
            declared.append(list(section["example"]))
    problems = []
    for block in doc_fenced_examples(text):
        if list(block) not in declared:
            problems.append("the document shows a fenced example no section of it declares: %r"
                            % (block,))
    return problems

def deleted_doc_problems(text):
    problems = []
    headings = [line.strip() for line in str(text or "").splitlines()
                if line.strip().startswith(api_doc.API_DOC_GROUP_PREFIX)]
    if DELETED_DOC_GROUP in headings:
        problems.append("the document still renders the deleted group %r" % DELETED_DOC_GROUP)
    problems += declared_example_problems(text)
    return problems


class TheDocumentedExamplesRunOnTheLiveSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        stage_package()
        cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.module_example = api_doc.api_doc_module_example(cls.doc)
        cls.port = PortOnAHostWithNoWindow(label="t108-docs")
        if cls.port.port is None:
            raise AssertionError("that host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % FIXTURE_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % FIXTURE_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.cells = {"ordinary": cls.cells_of("mmdm.invoke_operator('state')['data']"),
                     "evidence": cls.cells_of("mmdm.invoke_operator('evidence')['data']"),
                     "appearance": cls.cells_of("mmdm.invoke_operator('appearance')['data']")}
        print("[T108] the premise: this windowless host drives the session (data=%s)" % cls.port.data)
        print("[T108] the example the module section shows : %r" % (cls.module_example,))
        print("[T108] the fenced example the document shows under %r: %r"
              % (api_doc.API_DOC_ENTRIES_HEADING, cls.module_example))
        for key in sorted(cls.cells):
            print("[T108] this session answers naming %-10s with %d cell(s): %s"
                  % (key, len(cls.cells[key]), ", ".join(cls.cells[key])))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def cells_of(cls, expression):
        answer = cls.run_script("import json\nprint(%r + json.dumps(sorted(%s)))"
                                % (CELLS_PREFIX, expression))
        for line in str(answer.get("text") or "").splitlines():
            if line.startswith(CELLS_PREFIX):
                return sorted(str(item) for item in json.loads(line[len(CELLS_PREFIX):]))
        raise AssertionError("the named request printed no cells: %s" % fold(json.dumps(answer)))

    @classmethod
    def verbatim(cls, lines):
        return chr(10).join(list(lines)) + chr(10)


    def test_the_document_shows_the_module_example_and_no_deleted_section(self):
        self.assertIsNotNone(self.module_example,
                             "the document shows no fenced example under %r" % api_doc.API_DOC_ENTRIES_HEADING)
        self.assertEqual(len(self.module_example), 2,
                         "the example under %r is not the two-line script it says it is: %r"
                         % (api_doc.API_DOC_ENTRIES_HEADING, self.module_example))
        problems = deleted_doc_problems(self.doc)
        self.assertEqual(problems, [], "the deleted section left a trace in the document: %s"
                         % "; ".join(problems))

    def test_a_document_that_still_carries_the_deleted_section_is_red_and_names_it(self):
        tail = chr(10).join([DELETED_DOC_GROUP, "", "### state", "",
                             api_doc.API_DOC_CODE_FENCE_LANG,
                             "import mmdm",
                             "print(sorted(mmdm.invoke_operator('state')['data']))",
                             api_doc.API_DOC_CODE_FENCE, ""])
        problems = deleted_doc_problems(self.doc.rstrip() + chr(10) + chr(10) + tail)
        print("[T108] the counter-proof arm (a document that still shows that section): %s"
              % fold("; ".join(problems)))
        self.assertNotEqual(problems, [], "a document that still shows the deleted section passed => this"
                                          " criterion cannot tell the two apart")
        self.assertIn(DELETED_DOC_GROUP, "\n".join(problems), fold("\n".join(problems)))

    def test_naming_a_block_adds_its_cells_and_the_ordinary_answer_is_the_small_one(self):
        ordinary = self.cells["ordinary"]
        self.assertTrue(ordinary, "this session answers no cell at all: %r" % (self.cells,))
        for key in ("evidence", "appearance"):
            with self.subTest(block=key):
                adds = sorted(set(self.cells[key]) - set(ordinary))
                self.assertTrue(adds, "naming the %s adds no cell at all on this session: the criterion"
                                      " has nothing to compare (cells=%r)" % (key, self.cells[key]))
                self.assertEqual(self.cells[key], sorted(set(ordinary) | set(adds)),
                                 "naming the %s does not simply add its own block: %r vs %r"
                                 % (key, self.cells[key], sorted(set(ordinary) | set(adds))))
    def test_the_shortest_example_runs_and_prints_this_session_s_own_frame(self):
        before = self.run_script("mmdm.invoke_operator('state')['data']").get("state") or {}
        frame = before.get("frame")
        self.assertIsInstance(frame, int, "this session answers no frame at all: %r" % fold(str(before)))
        distinctive = 7 if frame != 7 else 9
        self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % distinctive)
        try:
            proc = py_run(self.verbatim(self.module_example), self.port.data)
            blob = fold(proc.stdout.decode("utf-8", "replace") + " / "
                        + proc.stderr.decode("utf-8", "replace"))
            problems = example_problems(api_doc.API_DOC_ENTRIES_HEADING, proc)
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertIn(str(distinctive), str(response_of(proc).get("text") or ""),
                          "the example printed something else than the frame this session stands on (%r): %s"
                          % (distinctive, blob))
        finally:
            self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)

    def test_a_script_that_reads_the_absent_cell_turns_that_criterion_red(self):
        good = [example_problems(api_doc.API_DOC_ENTRIES_HEADING,
                                 py_run(self.verbatim(self.module_example), self.port.data))]
        self.assertEqual(good, [[]], "the control arm is red to begin with: %r" % (good,))
        bad = example_problems("a script that reads a cell an ordinary answer does not carry",
                               py_run(self.verbatim(A_SCRIPT_THAT_READS_THE_ABSENT_CELL), self.port.data))
        print("[T108] the counter-proof arm (a script that reads the absent cell): %s" % fold("; ".join(bad)))
        self.assertNotEqual(bad, [], "a script that reads the absent cell ran as a judged-yes run =>"
                                     " the criterion cannot tell a real reading from a wrong one")
        self.assertIn("product_sha256", fold("\n".join(bad)),
                      "the red has to name the cell that was read: %s" % fold("\n".join(bad)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
