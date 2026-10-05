#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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
from test_59_window_wiring import run_probe, run_raw, text_of   # noqa: E402
from test_67_help_is_visible import payload_block               # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-body-drop.pmx")
REPRODUCIBLE_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
NOT_REPRODUCIBLE_MOTION = os.path.join(ROOT, "assets", "mmd-authored", "cam-authored.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t69-pointers")
ABOUT_ACTION = "trigger:mmdm_action_help_about"

SOURCE_OFFER = "licenses/Qt-SOURCE-OFFER.txt"
#: 只判本仓库/包里那一类路径：上游源码树里的 LICENSES/… 不是要我们保证的东西。
OUR_PATH_PREFIXES = ("assets/", "docs/", "licenses/", "profiles/", "scripts/", "src/", "tests/",
                     "third_party/", "tools/")
#: 承诺「哈希记在某处」的字：生成的那一份按 LGPLv3 只承诺官方发布页与 git tag。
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


def pointer_problems(text, emitter):
    problems = []
    for match in SECTION_NUMBER.finditer(text):
        problems.append("引了文档小节号 %r：它随文档改版漂，读者按它找不到东西" % match.group(0))
    matches = list(CODE_POINTER.finditer(text))
    if not matches:
        problems.append("这句话一处代码指路都没有（要指就指到代码里的符号，或把话说完整）")
    emitter_body = read_text(os.path.join(ROOT, emitter))
    for match in matches:
        path = match.group("file")
        symbol = match.group("symbol")
        full = os.path.join(ROOT, path.replace("/", os.sep))
        if not os.path.isfile(full):
            problems.append("%s（指到的文件不在）" % path)
        elif symbol not in read_text(full):
            problems.append("%s 里没有 %s（指了一个那里面不存在的东西）" % (path, symbol))
        elif symbol not in emitter_body:
            problems.append("打出这句话的 %s 里没有 %s：指路指的不是这句话的实现" % (emitter, symbol))
    return problems


def source_pointer_problems(text, stage, marker):
    units = [unit for unit in entries(text) if marker in unit]
    if not units:
        return ["文本里没有一句讲「Qt 源码在哪拿」（marker=%r）：源码获取路径是 LGPLv3 的义务" % marker]
    problems = []
    for unit in units:
        if SOURCE_OFFER not in unit:
            problems.append("没有点名 %s：'源码在哪拿'的唯一来源是包内生成的那一份" % SOURCE_OFFER)
        if HASH_PROMISE in unit:
            problems.append("承诺了 %r：生成的那一份不转抄官方发布页的哈希，承诺与产物方向相反"
                            % HASH_PROMISE)
        for match in SECTION_NUMBER.finditer(unit):
            problems.append("引了文档小节号 %r" % match.group(0))
        for path in missing_named_paths(unit, stage, in_package_only=True):
            problems.append("%s（这一句点名的位置不在包里：读者手里没有它）" % path)
    return problems


def offer_problems(offer_text):
    problems = []
    for needle, why in (("download.qt.io", "官方源码发布页"),
                        ("code.qt.io", "git 仓库地址"),
                        (verify_qt.QT_VERSION, "pin 的版本号"),
                        ("v" + verify_qt.QT_VERSION, "pin 的那个 tag")):
        if needle not in offer_text:
            problems.append("缺 %s（%s）" % (needle, why))
    if HASH_PROMISE in offer_text:
        problems.append("里面出现了 %r：本包不转抄官方发布页的哈希" % HASH_PROMISE)
    return problems


def timeline_run(name, argv):
    os.makedirs(TMP, exist_ok=True)
    return run_raw("timeline_dump", "--output", os.path.join(TMP, name + ".json"), *argv)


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
        for proc, which in ((self.motion_run, "--motion"), (self.load_run, "工程文件")):
            self.assertEqual(len(log_lines(proc, "deliberate difference")), 1,
                             "装载日志（%s）里没有那条「有意差别」的结论：\n%s" % (which, text_of(proc)))
        self.assertEqual(log_lines(self.control_run, "deliberate difference"), [],
                         "可复现的动作上也打出了「不可复现」那句话：\n%s" % text_of(self.control_run))

    def test_the_motion_path_sentence_points_at_its_implementation(self):
        for line in log_lines(self.motion_run, "deliberate difference"):
            problems = pointer_problems(line, "src/gui/timeline.cpp")
            self.assertEqual(problems, [], "装载日志里的指路指不到东西：%s\n原句：%s" % (problems, line))

    def test_the_project_path_sentence_points_at_its_implementation(self):
        for line in log_lines(self.load_run, "deliberate difference"):
            problems = pointer_problems(line, "src/gui/timeline.cpp")
            self.assertEqual(problems, [], "工程文件那条日志里的指路指不到东西：%s\n原句：%s"
                             % (problems, line))


class TheNonFiniteRefusalNamesItsOwnApplicabilityDomainTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.refused = os.path.join(TMP, "must-not-exist.json")
        cls.saved = os.path.join(TMP, "control-project.json")
        for path in (cls.refused, cls.saved):
            if os.path.isfile(path):
                os.remove(path)
        # 1e999 落进 float32 就是 Inf：--camera-aspect 只要求 > 0 ⇒ 拒写发生在**写盘**那一步
        cls.refused_run = walkthrough("non-finite", ["--motion", REPRODUCIBLE_MOTION,
                                                     "--camera-aspect", "1e999",
                                                     "--project-save", cls.refused])
        cls.saved_run = walkthrough("finite", ["--motion", REPRODUCIBLE_MOTION,
                                               "--camera-aspect", "1.6", "--project-save", cls.saved])

    def test_the_refusal_names_the_field_and_writes_nothing(self):
        lines = log_lines(self.refused_run, "is not a finite float")
        self.assertEqual(len(lines), 1, "没有那条拒写：\n%s" % text_of(self.refused_run))
        self.assertIn("viewport.camera_aspect", lines[0], "拒写要点名是哪一个字段：%s" % lines[0])
        self.assertFalse(os.path.isfile(self.refused),
                         "说了「宁可不写」却把文件写出来了：%s" % self.refused)

    def test_the_control_save_does_write(self):
        self.assertTrue(os.path.isfile(self.saved),
                        "同一个会话只是 aspect 合法就该写得出去：\n%s" % text_of(self.saved_run))

    def test_the_refusal_points_at_the_gate_that_defines_the_domain(self):
        lines = log_lines(self.refused_run, "is not a finite float")
        problems = pointer_problems(lines[0], "src/gui/project_file.cpp")
        self.assertEqual(problems, [], "拒写里的指路指不到东西：%s\n原句：%s" % (problems, lines[0]))
        body = read_text(os.path.join(ROOT, "src", "gui", "project_file.cpp"))
        write_at = body.find("bool project_write(")
        self.assertNotEqual(write_at, -1, "there is no project_write() in src/gui/project_file.cpp")
        self.assertNotEqual(body.find("document_is_finite(doc", write_at), -1,
                            "the gate it points at is not on the write-to-disk path (project_write does not call it)")


class TheAboutBoxOnlyNamesWhatThePackageHasTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip_path, cls.stage, _blob = support.package_once(cls)
        cls.proc = run_probe(ABOUT_ACTION)
        cls.payload, _begin = payload_block(cls.proc, 0, "about")

    def offer_path(self):
        return os.path.join(self.stage, SOURCE_OFFER.replace("/", os.sep))

    def offer_text(self):
        self.assertTrue(os.path.isfile(self.offer_path()),
                        "包里没有 %s（LGPLv3 的源码获取途径）：%s" % (SOURCE_OFFER, self.stage))
        return read_text(self.offer_path())

    def test_the_about_command_is_green(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertNotIn("[FAIL]", text_of(self.proc))

    def test_the_package_really_has_the_exe_that_prints_it(self):
        self.assertTrue(os.path.isfile(os.path.join(self.stage, common.GUI_PACKAGE_NAME)),
                        "包里没有 %s：打印这段关于文本的那份 exe 就在包里" % common.GUI_PACKAGE_NAME)

    def test_every_license_path_the_about_box_names_is_in_the_package(self):
        missing = missing_named_paths(self.payload, self.stage, in_package_only=True)
        self.assertEqual(missing, [], "关于里点名了这些，可包里没有：%s\n载荷：\n%s" % (missing, self.payload))

    def test_the_source_offer_it_names_is_in_the_package_and_says_where(self):
        self.assertIn(SOURCE_OFFER, self.payload, "关于没有点名源码获取路径：\n%s" % self.payload)
        problems = offer_problems(self.offer_text())
        self.assertEqual(problems, [], "包内 %s 没有写清「源码在哪拿」：%s" % (SOURCE_OFFER, problems))

    def test_the_about_box_makes_no_hash_promise(self):
        problems = source_pointer_problems(self.payload, self.stage, "where to get the source")
        self.assertEqual(problems, [], "关于里「源码在哪拿」那一句：%s\n载荷：\n%s"
                         % (problems, self.payload))


class TheLicensesReadmePointsAtTheGeneratedOfferTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip_path, cls.stage, _blob = support.package_once(cls)
        cls.readme = read_text(os.path.join(ROOT, "licenses", "README.md"))

    def test_the_source_sentence_points_at_the_generated_offer(self):
        problems = source_pointer_problems(self.readme, self.stage, "Qt 的源码")
        self.assertEqual(problems, [], "licenses/README.md 里「源码在哪拿」那一句：%s" % problems)

    def test_every_path_the_readme_names_exists(self):
        missing = missing_named_paths(self.readme, self.stage)
        self.assertEqual(missing, [], "licenses/README.md 点名了这些，可仓库与包里都没有：%s" % missing)

    def test_the_notices_it_names_exists_in_the_repository_and_in_the_package(self):
        self.assertIn("THIRD_PARTY_NOTICES", self.readme)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "THIRD_PARTY_NOTICES")),
                        "there is no THIRD_PARTY_NOTICES in the repository (licenses/README.md points at it)")
        self.assertTrue(os.path.isfile(os.path.join(self.stage, "licenses", "THIRD_PARTY_NOTICES")),
                        "there is no licenses/THIRD_PARTY_NOTICES in the package (licenses/README.md points at it)")

    def test_the_section_it_names_is_in_the_packaged_notices(self):
        notices = read_text(os.path.join(self.stage, "licenses", "THIRD_PARTY_NOTICES"))
        for needle in ("### 10.2 ", "发行包的最小附带集合"):
            self.assertIn(needle, notices, "README 指的 %r 不在包内 THIRD_PARTY_NOTICES 里" % needle)

    def test_the_offer_it_names_is_in_the_package_and_says_where(self):
        path = os.path.join(self.stage, SOURCE_OFFER.replace("/", os.sep))
        self.assertTrue(os.path.isfile(path), "包里没有 %s" % SOURCE_OFFER)
        problems = offer_problems(read_text(path))
        self.assertEqual(problems, [], "包内 %s 没有写清「源码在哪拿」：%s" % (SOURCE_OFFER, problems))


if __name__ == "__main__":
    unittest.main()
