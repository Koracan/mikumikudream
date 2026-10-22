#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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

import portable_common as common           # noqa: E402
import portable_support as support         # noqa: E402
import verify_qt                           # noqa: E402
from test_59_window_wiring import run_cli, run_raw, run_script_probe, text_of   # noqa: E402
from test_67_help_is_visible import payload_block               # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-body-drop.pmx")
REPRODUCIBLE_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
NOT_REPRODUCIBLE_MOTION = os.path.join(ROOT, "assets", "mmd-authored", "cam-authored.vmd")
TMP = tmp_root.tmp_dir("t69-pointers")
ABOUT_CALL = "mmdm.invoke_operator('trigger_action', action='mmdm_action_help_about')"

SOURCE_OFFER = "licenses/Qt-SOURCE-OFFER.txt"
OUR_PATH_PREFIXES = ("assets/", "docs/", "licenses/", "profiles/", "scripts/", "src/", "tests/",
                     "third_party/", "tools/")
# 生成的那一份按 LGPLv3 只承诺官方发布页与 git tag
HASH_PROMISE = "md5"
CODE_POINTER = re.compile(r"(?P<symbol>[A-Za-z_][A-Za-z0-9_]*)\(\) in\s*"
                          r"(?P<file>src/[A-Za-z0-9_./-]+\.(?:h|cpp))")
SECTION_NUMBER = re.compile(r"§\s*\d[\d.]*")
NAMED_PATH = re.compile(r"(?<![\w/])(?P<path>[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.(?:py|md|h|cpp|txt|json))")


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def entries(text):
    out, current = [], []
    for line in text.split("\n"):
        if (line.startswith("- ") or line.startswith("* ")) and current:
            out.append("\n".join(current))
            current = []
        if line.strip():
            current.append(line)
        elif current:
            out.append("\n".join(current))
            current = []
    if current:
        out.append("\n".join(current))
    return out


def missing_named_paths(text, stage, in_package_only=False):
    problems = []
    for match in NAMED_PATH.finditer(text):
        path = match.group("path")
        if path in problems or not path.startswith(OUR_PATH_PREFIXES):
            continue
        candidates = [os.path.join(stage, path.replace("/", os.sep))]
        if not in_package_only:
            candidates.append(os.path.join(ROOT, path.replace("/", os.sep)))
        if not any(os.path.isfile(candidate) for candidate in candidates):
            problems.append(path)
    return problems


def pointer_problems(text):
    """产品自己那句日志里的代码指针：指名要有一个，指名的那份文件要在盘上。

    换形之前它还在被指名的那份 src/ 文件里找那个符号、并要求打印这句话的那份文件里也有它 —— 那是读源码
    文本（ADR-0045），换形后判不了，写在这里：符号还在不在它指的那份文件里、这句话是不是由那份文件打印
    的，从此没有判据点名。指名的文件在不在盘上是文件清单，仍在射程内。
    """
    problems = []
    for match in SECTION_NUMBER.finditer(text):
        problems.append("cites the document section number %r: it drifts with every doc revision, so a reader cannot find anything by it" % match.group(0))
    matches = list(CODE_POINTER.finditer(text))
    if not matches:
        problems.append("this sentence has no code pointer at all (point at a symbol in the code, or say the whole thing)")
    for match in matches:
        path = match.group("file")
        full = os.path.join(ROOT, path.replace("/", os.sep))
        if not os.path.isfile(full):
            problems.append("%s (the file it points at is not there)" % path)
    return problems


def source_pointer_problems(text, stage, marker):
    units = [unit for unit in entries(text) if marker in unit]
    if not units:
        return ["not one sentence says where to get the Qt source (marker=%r): the source-offer path is an LGPLv3 obligation" % marker]
    problems = []
    for unit in units:
        if SOURCE_OFFER not in unit:
            problems.append("does not name %s: the one source of 'where to get the source' is the copy generated inside the package" % SOURCE_OFFER)
        if HASH_PROMISE in unit:
            problems.append("promises %r: the generated copy does not transcribe the hash of the official release page, so the promise runs against the artifact"
                            % HASH_PROMISE)
        for match in SECTION_NUMBER.finditer(unit):
            problems.append("cites the document section number %r" % match.group(0))
        for path in missing_named_paths(unit, stage, in_package_only=True):
            problems.append("%s (the place this sentence names is not in the package: a reader does not have it)" % path)
    return problems


def offer_problems(offer_text):
    problems = []
    for needle, why in (("download.qt.io", "the official source release page"),
                        ("code.qt.io", "the git repository address"),
                        (verify_qt.QT_VERSION, "the pinned version number"),
                        ("v" + verify_qt.QT_VERSION, "the pinned tag")):
        if needle not in offer_text:
            problems.append("missing %s (%s)" % (needle, why))
    if HASH_PROMISE in offer_text:
        problems.append("%r appears in it: this package does not transcribe the hash of the official release page" % HASH_PROMISE)
    return problems


def timeline_run(name, argv):
    os.makedirs(TMP, exist_ok=True)
    return run_cli("timeline_dump", "--output", os.path.join(TMP, name + ".json"), *argv)


def log_lines(proc, needle):
    return [line for line in text_of(proc).splitlines() if needle in line]


def walkthrough(name, argv):
    return timeline_run(name, ["--model", MODEL, "--scrub", "0"] + list(argv))


class TheLoadLogsPointAtTheirOwnImplementationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.motion_run = walkthrough("motion", ["--motion", NOT_REPRODUCIBLE_MOTION])
        cls.control_run = walkthrough("reproducible", ["--motion", REPRODUCIBLE_MOTION])
        cls.project = os.path.join(TMP, "cam-authored-project.json")
        timeline_run("save", ["--model", MODEL, "--scrub", "0",
                              "--motion", NOT_REPRODUCIBLE_MOTION, "--project-save", cls.project])
        cls.load_run = timeline_run("load", ["--project-load", cls.project])

    def test_the_sentence_is_on_the_not_reproducible_path_only(self):
        for proc, which in ((self.motion_run, "--motion"), (self.load_run, "the project file")):
            self.assertEqual(len(log_lines(proc, "deliberate difference")), 1,
                             "the load log (%s) does not hold that 'deliberate difference' conclusion:\n%s" % (which, text_of(proc)))
        self.assertEqual(log_lines(self.control_run, "deliberate difference"), [],
                         "the 'not reproducible' sentence is printed on a reproducible action too:\n%s" % text_of(self.control_run))

    def test_the_motion_path_sentence_points_at_a_file_that_is_there(self):
        for line in log_lines(self.motion_run, "deliberate difference"):
            problems = pointer_problems(line)
            self.assertEqual(problems, [], "the pointer in the load log points at nothing: %s\nthe original sentence: %s" % (problems, line))

    def test_the_project_path_sentence_points_at_a_file_that_is_there(self):
        for line in log_lines(self.load_run, "deliberate difference"):
            problems = pointer_problems(line)
            self.assertEqual(problems, [], "the pointer in the project-file log points at nothing: %s\nthe original sentence: %s"
                             % (problems, line))

    def test_a_pointer_at_a_file_that_is_not_there_is_red_and_names_it(self):
        line = log_lines(self.motion_run, "deliberate difference")[0]
        self.assertEqual(pointer_problems(line), [], "the control arm (the sentence the product printed) is red to begin with")
        named = CODE_POINTER.search(line)
        self.assertIsNotNone(named, "the sentence the product printed carries no code pointer at all: %s" % line)
        patched = line.replace(named.group("file"), "src/session/no-such-unit.cpp", 1)
        self.assertNotEqual(patched, line, "the sentence names no source path this counter-evidence can move")
        problems = pointer_problems(patched)
        self.assertTrue(problems, "a pointer at a file that is not there stayed green")
        self.assertIn("src/session/no-such-unit.cpp", "\n".join(problems))


class TheNonFiniteRefusalNamesItsOwnApplicabilityDomainTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.refused = os.path.join(TMP, "must-not-exist.json")
        cls.saved = os.path.join(TMP, "control-project.json")
        for path in (cls.refused, cls.saved):
            if os.path.isfile(path):
                os.remove(path)
        # 1e999 落进 float32 就是 Inf：--camera-aspect 只要求 > 0，所以拒写发生在写盘那一步
        cls.refused_run = walkthrough("non-finite", ["--motion", REPRODUCIBLE_MOTION,
                                                     "--camera-aspect", "1e999",
                                                     "--project-save", cls.refused])
        cls.saved_run = walkthrough("finite", ["--motion", REPRODUCIBLE_MOTION,
                                               "--camera-aspect", "1.6", "--project-save", cls.saved])

    def test_the_refusal_names_the_field_and_writes_nothing(self):
        lines = log_lines(self.refused_run, "is not a finite float")
        self.assertEqual(len(lines), 1, "there is no such refusal to write:\n%s" % text_of(self.refused_run))
        self.assertIn("viewport.camera_aspect", lines[0], "the refusal has to name which field it is: %s" % lines[0])
        self.assertFalse(os.path.isfile(self.refused),
                         "it said 'rather write nothing' yet it wrote the file out: %s" % self.refused)

    def test_the_control_save_does_write(self):
        self.assertTrue(os.path.isfile(self.saved),
                        "the same session only has a legal aspect, so it must be writable:\n%s" % text_of(self.saved_run))

    def test_the_refusal_points_at_a_file_that_is_there(self):
        lines = log_lines(self.refused_run, "is not a finite float")
        problems = pointer_problems(lines[0])
        self.assertEqual(problems, [], "the pointer in the refusal points at nothing: %s\nthe original sentence: %s" % (problems, lines[0]))
        # 删掉的一半：原来它还打开 src/session/project_file.cpp，断言那个门就在写盘那条路上（project_write
        # 里调了 document_is_finite）。换形后判不了什么：门在不在那条路上，只有读源码看得出（ADR-0045）。
        # 它原来拦的那件事——一个非有限值照样被写到盘上——由上面这条用例按产物判：那份文件必须没有被写出来。


class TheAboutBoxOnlyNamesWhatThePackageHasTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip_path, cls.stage, _blob = support.package_once(cls)
        cls.proc = run_script_probe(ABOUT_CALL)
        cls.payload, _begin = payload_block(cls.proc, 0, "about")

    def offer_path(self):
        return os.path.join(self.stage, SOURCE_OFFER.replace("/", os.sep))

    def offer_text(self):
        self.assertTrue(os.path.isfile(self.offer_path()),
                        "the package has no %s (the LGPLv3 source-offer path): %s" % (SOURCE_OFFER, self.stage))
        return read_text(self.offer_path())

    def test_the_about_command_is_green(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertNotIn("[FAIL]", text_of(self.proc))

    def test_the_package_really_has_the_exe_that_prints_it(self):
        self.assertTrue(os.path.isfile(os.path.join(self.stage, common.GUI_PACKAGE_NAME)),
                        "the package has no %s: the exe that prints this about text is in the package" % common.GUI_PACKAGE_NAME)

    def test_every_license_path_the_about_box_names_is_in_the_package(self):
        missing = missing_named_paths(self.payload, self.stage, in_package_only=True)
        self.assertEqual(missing, [], "the about box names these, but the package does not have them: %s\npayload:\n%s" % (missing, self.payload))

    def test_the_source_offer_it_names_is_in_the_package_and_says_where(self):
        self.assertIn(SOURCE_OFFER, self.payload, "the about box does not name the source-offer path:\n%s" % self.payload)
        problems = offer_problems(self.offer_text())
        self.assertEqual(problems, [], "the packaged %s does not spell out where to get the source: %s" % (SOURCE_OFFER, problems))

    def test_the_about_box_makes_no_hash_promise(self):
        problems = source_pointer_problems(self.payload, self.stage, "where to get the source")
        self.assertEqual(problems, [], "the 'where to get the source' sentence in the about box: %s\npayload:\n%s"
                         % (problems, self.payload))


class TheLicensesReadmePointsAtTheGeneratedOfferTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip_path, cls.stage, _blob = support.package_once(cls)
        cls.readme = read_text(os.path.join(ROOT, "licenses", "README.md"))

    def test_the_source_sentence_points_at_the_generated_offer(self):
        problems = source_pointer_problems(self.readme, self.stage, "Qt 的源码")
        self.assertEqual(problems, [], "the 'where to get the source' sentence in licenses/README.md: %s" % problems)

    def test_every_path_the_readme_names_exists(self):
        missing = missing_named_paths(self.readme, self.stage)
        self.assertEqual(missing, [], "licenses/README.md names these, but neither the repository nor the package has them: %s" % missing)

    def test_the_notices_it_names_exists_in_the_repository_and_in_the_package(self):
        self.assertIn("THIRD_PARTY_NOTICES", self.readme)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "THIRD_PARTY_NOTICES")),
                        "there is no THIRD_PARTY_NOTICES in the repository (licenses/README.md points at it)")
        self.assertTrue(os.path.isfile(os.path.join(self.stage, "licenses", "THIRD_PARTY_NOTICES")),
                        "there is no licenses/THIRD_PARTY_NOTICES in the package (licenses/README.md points at it)")

    def test_the_section_it_names_is_in_the_packaged_notices(self):
        notices = read_text(os.path.join(self.stage, "licenses", "THIRD_PARTY_NOTICES"))
        for needle in ("### 10.2 ", "发行包的最小附带集合"):
            self.assertIn(needle, notices, "%r, which the README points at, is not in the packaged THIRD_PARTY_NOTICES" % needle)

    def test_the_offer_it_names_is_in_the_package_and_says_where(self):
        path = os.path.join(self.stage, SOURCE_OFFER.replace("/", os.sep))
        self.assertTrue(os.path.isfile(path), "the package has no %s" % SOURCE_OFFER)
        problems = offer_problems(read_text(path))
        self.assertEqual(problems, [], "the packaged %s does not spell out where to get the source: %s" % (SOURCE_OFFER, problems))


if __name__ == "__main__":
    unittest.main()
