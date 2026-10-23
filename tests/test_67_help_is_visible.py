#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条英文句子断言（例如「there is no action named 'mmdm_action_no_such_help'」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
行数与键集合这一族（票 05 补判）：数出来的东西留在原样 —— 这里的「恰好 N 行」判的是「读数少了一条」这件坏法，行数多了不是合法改动会做的事；把字面量换成地板的做法试过，是放宽，已退回。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_59_window_wiring import run_raw, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t67-help-visible")
PROBE_RUNS = {}
PRODUCT_OPS = ("save_project", "export_baked_vmd", "dump_bones")


def trigger(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


HELP_USAGE = trigger("mmdm_action_help_usage")
HELP_ABOUT = trigger("mmdm_action_help_about")
NO_SUCH_HELP = trigger("mmdm_action_no_such_help")
NEW_PROJECT = trigger("mmdm_action_new_project")


def write_script(lines):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。

    文件名由内容定：两条不同的脚本落在两个路径上，于是"逐字相同的命令行共用一扇窗口"这条预算纪律
    仍然只对逐字相同的输入生效。
    """
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def probe_process(lines, **kwargs):
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("probe_process got unexpected keyword arguments: %r" % (kwargs,))
    argv = ["python"]
    if profile is not None:
        argv += ["--profile", profile]
    argv += ["--script", write_script(lines)]
    return run_raw(*argv, env=extra)


def probe_key(kwargs):
    extra = tuple(sorted((kwargs.get("env") or {}).items()))
    inherited = tuple(sorted((name, value) for name, value in os.environ.items()
                             if name.startswith("MMDM_")))
    return (kwargs.get("profile", "none"), extra, inherited)


def remember(ops, kwargs, proc, serves_prefixes):
    if any(needle in line for line in ops for needle in PRODUCT_OPS):
        return
    PROBE_RUNS.setdefault(probe_key(kwargs), []).append((tuple(ops), proc, serves_prefixes))


def run_probe(*ops, **kwargs):
    for recorded, proc, serves_prefixes in PROBE_RUNS.get(probe_key(kwargs), ()):
        if recorded == tuple(ops) or (serves_prefixes and recorded[:len(ops)] == tuple(ops)):
            return proc
    proc = probe_process(ops, **kwargs)
    remember(ops, kwargs, proc, False)
    return proc


def warm_probe(*ops, **kwargs):
    proc = probe_process(ops, **kwargs)
    remember(ops, kwargs, proc, True)
    return proc


HELP_LINE = re.compile(
    r"^\[HELP\] window op (?P<index>\d+) kind=(?P<kind>\S+) platform=(?P<platform>\S+) "
    r"headless=(?P<headless>[01]) interactive=(?P<interactive>[01]) display=(?P<display>\S+) "
    r"reason='(?P<reason>[^']*)' display_calls=(?P<display_calls>\d+) shown=(?P<shown>\d+) "
    r"panel_found=(?P<panel_found>[01]) panel_visible=(?P<panel_visible>[01]) "
    r"payload_bytes=(?P<payload_bytes>\d+) payload_lines=(?P<payload_lines>\d+) "
    r"payload_sha256=(?P<payload_sha256>\S+) panel_text_bytes=(?P<panel_text_bytes>\d+) "
    r"panel_text_sha256=(?P<panel_text_sha256>\S+) "
    r"panel_text_matches_payload=(?P<panel_text_matches_payload>[01]) "
    r"statusbar_has_payload=(?P<statusbar_has_payload>[01]) truth_table=(?P<truth_table>\S+)$")
HELP_BEGIN = re.compile(r"^\[HELP-PAYLOAD\] window op (?P<index>\d+) kind=(?P<kind>\S+) "
                        r"begin bytes=(?P<bytes>\d+) lines=(?P<lines>\d+) sha256=(?P<sha256>\S+)$")
HELP_END = re.compile(r"^\[HELP-PAYLOAD\] window op (?P<index>\d+) kind=(?P<kind>\S+) end$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
STEP_LINE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) ")
VERSION_LINE = re.compile(r"^mmdm_gui (?P<version>\S+) \(MikuMikuDream\)$")
QT_VERSION_LINE = re.compile(r"^Qt: build (?P<build>\S+) / runtime (?P<runtime>\S+)$")
PROBE_INFO = re.compile(r"^\[INFO\] gui window probe: platform=(?P<platform>\S+) ")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")

TRUTH_TABLE = "headless:log-only,hidden:log-only,window:show"
HELP_DOCK = "mmdm_dock_help"
HELP_TEXT = "mmdm_help_text"
REPO_LICENSE_FILES = ("licenses/LICENSE", "licenses/THIRD_PARTY_NOTICES",
                      "licenses/Qt-LGPL-3.0.txt", "licenses/Qt-GPL-3.0.txt")
PACKER = "tools/portable_common.py"
PACKER_SOURCE_OFFER = "licenses/Qt-SOURCE-OFFER.txt"
PACKER_ENTRY = re.compile(r'\("(?P<package>licenses/[^"]+)",\s*"(?P<source>repo:[^"]+)"\)')


def sha256_text(text):
    return hashing.sha256_bytes(text.encode("utf-8"))


def flatten(text):
    return text.replace("\n", " / ")


def steps(proc):
    """探针的 [STEP] 行 -> [字段字典]：标签那一格读到 ok= 之前为止（脚本里它是算子名加参数）。"""
    out = []
    for line in (proc.stdout or "").splitlines():
        match = STEP_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out.append(fields)
    return out


def help_lines(proc):
    out = []
    for line in proc.stdout.split("\n"):
        match = HELP_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["index"] = int(fields["index"])
            out.append(fields)
    return out


def payload_block(proc, index, kind):
    lines = proc.stdout.split("\n")
    start = None
    for position, line in enumerate(lines):
        match = HELP_BEGIN.match(line.strip())
        if match and int(match.group("index")) == index and match.group("kind") == kind:
            start = (position, match.groupdict())
            break
    if start is None:
        raise AssertionError("the probe did not print the [HELP-PAYLOAD] begin line of op %d kind=%s:\n%s"
                             % (index, kind, text_of(proc)))
    position, fields = start
    collected = []
    for line in lines[position + 1:]:
        match = HELP_END.match(line.strip())
        if match and int(match.group("index")) == index and match.group("kind") == kind:
            return "\n".join(collected) + "\n", fields
        collected.append(line)
    raise AssertionError("the probe did not print the [HELP-PAYLOAD] end line of op %d kind=%s:\n%s"
                         % (index, kind, text_of(proc)))


def status_of(proc, index):
    for line in proc.stdout.split("\n"):
        match = STATUS_LINE.match(line)
        if match and int(match.group("index")) == index:
            fields = match.groupdict()
            fields["raw"] = line
            return fields
    raise AssertionError("the probe did not print the [STATUS] line of the op number %d:\n%s" % (index, text_of(proc)))


def action_lines(proc):
    out = {}
    for line in proc.stdout.split("\n"):
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def version_facts():
    proc = run_raw("--version")
    blob = text_of(proc)
    version = None
    qt = None
    for line in proc.stdout.split("\n"):
        match = VERSION_LINE.match(line.strip())
        if match:
            version = match.group("version")
        match = QT_VERSION_LINE.match(line.strip())
        if match:
            qt = (match.group("build"), match.group("runtime"))
    if proc.returncode != 0 or version is None or qt is None:
        raise AssertionError("mmdm_gui --version gave no usable version / Qt facts (rc=%d):\n%s"
                             % (proc.returncode, blob))
    return version, qt[0], qt[1]


def platform_fact(proc):
    for line in proc.stdout.split("\n"):
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.group("platform")
    raise AssertionError("the probe did not print the platform= line:\n%s" % text_of(proc))


def missing_about_items(about_text, version, qt_build, qt_runtime, platform):
    required = [
        ("the version (the one --version reports)", version),
        ("the Qt build version", "build %s" % qt_build),
        ("the Qt runtime version", "runtime %s" % qt_runtime),
        ("the platform", "platform: %s" % platform),
        ("the license text of the MIT license of this project", "licenses/LICENSE"),
        ("the third-party notices (the one place the license texts come from)", "licenses/THIRD_PARTY_NOTICES"),
        ("the LGPLv3 text of Qt", "licenses/Qt-LGPL-3.0.txt"),
        ("the GPLv3 text of Qt (on top of the LGPLv3 one)", "licenses/Qt-GPL-3.0.txt"),
        ("the source-offer path of Qt (the obligation of the LGPLv3)", PACKER_SOURCE_OFFER),
    ]
    return [(what, needle) for what, needle in required if needle not in about_text]


def same_source_problem(help_stdout, payload):
    if not payload.strip():
        return "the window path carries **not one byte of payload** (Help → 用法 received no text at all)"
    if payload == help_stdout:
        return None
    expected = help_stdout.split("\n")
    actual = payload.split("\n")
    for number in range(max(len(expected), len(actual))):
        left = expected[number] if number < len(expected) else "<no such line>"
        right = actual[number] if number < len(actual) else "<no such line>"
        if left != right:
            return ("the payload of Help → 用法 is **not the same copy** as the stdout of mmdm_gui --help: it drifts from line %d on: "
                    "--help is %r, in the window it is %r (payload %d bytes / --help %d bytes)"
                    % (number + 1, left, right, len(payload), len(help_stdout)))
    return ("the payload of Help → 用法 differs from the stdout of mmdm_gui --help word for word, but a line-by-line comparison shows no difference (line endings?"
            " payload %d bytes / --help %d bytes)" % (len(payload), len(help_stdout)))


def package_license_mapping():
    with open(os.path.join(ROOT, PACKER.replace("/", os.sep)), encoding="utf-8") as handle:
        recipe = handle.read()
    return {match.group("package"): match.group("source")[len("repo:"):]
            for match in PACKER_ENTRY.finditer(recipe)}


def license_file_problems(about_text):
    problems = []
    mapping = package_license_mapping()
    for package in REPO_LICENSE_FILES:
        if package not in about_text:
            continue
        if package not in mapping:
            problems.append("%s (the packaging recipe %s has no mapping for it => that copy will not appear in the package)" % (package, PACKER))
            continue
        source = mapping[package]
        if not os.path.isfile(os.path.join(ROOT, source.replace("/", os.sep))):
            problems.append("%s <- %s (the repository file the recipe points at is not there)" % (package, source))
    return problems


def setUpModule():
    warm_probe(HELP_USAGE, HELP_ABOUT)


class TheUsageTextHasOneSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.help = run_raw("--help")
        cls.probe = run_probe(HELP_USAGE)
        cls.help_text = cls.help.stdout
        cls.payload, cls.begin = payload_block(cls.probe, 0, "usage")
        cls.help_line = help_lines(cls.probe)[0]

    def test_both_paths_are_green(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))
        self.assertNotIn("[FAIL]", text_of(self.probe))

    def test_the_usage_payload_is_byte_identical_to_the_command_line_help(self):
        problem = same_source_problem(self.help_text, self.payload)
        self.assertIsNone(problem, problem)

    def test_the_payload_block_is_self_consistent(self):
        self.assertEqual(int(self.begin["bytes"]), len(self.payload.encode("utf-8")),
                         "the payload byte count disagrees with the [HELP-PAYLOAD] line:\n%s" % text_of(self.probe))
        self.assertEqual(int(self.begin["lines"]), len(self.payload.splitlines()),
                         "the payload line count disagrees with the [HELP-PAYLOAD] line:\n%s" % text_of(self.probe))
        self.assertEqual(self.begin["sha256"], sha256_text(self.payload),
                         "the sha256 of the payload does not match that probe line (two rulers disagree?)")

    def test_the_probe_itself_says_the_payload_matches_the_help_output(self):
        self.assertEqual(self.help_line["payload_sha256"], sha256_text(self.help_text),
                         "the payload_sha256 the probe reports does not match the stdout of mmdm_gui --help: %s"
                         % self.help_line["raw"])

    def test_the_two_sides_are_not_both_empty(self):
        self.assertGreater(len(self.payload.encode("utf-8")), 600, "the payload is too short to be that help")
        for needle in ("usage:", "global flags:", "entries:"):
            self.assertIn(needle, self.payload, "the payload is missing %r (that is not the help in question)" % needle)
        for dead in ("--screenshot-size", "--rhi-probe", "--viewport-dump", "--gizmo-dump",
                     "--camera", "--instances", "--viewport-print-vertices", "--viewport-shot"):
            self.assertNotIn(dead, self.payload,
                             "the payload still carries %r: it is no longer a parameter declared by any entry point, yet it is still printed in the first section" % dead)


    def test_a_one_character_drift_would_red_the_criterion(self):
        marker = "entries:"
        self.assertIn(marker, self.payload, "this counter-evidence has no material on this machine (there is no entries: in the payload)")
        broken = self.payload.replace(marker, marker + " ", 1)
        problem = same_source_problem(self.help_text, broken)
        self.assertIsNotNone(problem, "after changing one byte of the payload the criterion is still green => it is vacuous")
        self.assertIn("not the same copy", problem)


    def test_the_panel_and_the_status_bar_hold_that_very_payload(self):
        self.assertEqual(self.help_line["kind"], "usage", self.help_line["raw"])
        self.assertEqual(self.help_line["panel_found"], "1",
                         "the two objectNames of the help panel are not on the tree (%s / %s): %s"
                         % (HELP_DOCK, HELP_TEXT, self.help_line["raw"]))
        self.assertEqual(self.help_line["panel_text_matches_payload"], "1",
                         "the live widget text in the help panel is not the same copy as the payload in the verdict: %s" % self.help_line["raw"])
        self.assertEqual(self.help_line["panel_text_sha256"], self.help_line["payload_sha256"],
                         "the sha256 of the copy in the panel differs from the payload: %s" % self.help_line["raw"])
        self.assertEqual(self.help_line["statusbar_has_payload"], "1",
                         "the payload cannot be read in that status-bar line: %s" % self.help_line["raw"])


class TheAboutTextCarriesEveryRequiredItemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.probe = run_probe(HELP_ABOUT)
        cls.payload, cls.begin = payload_block(cls.probe, 0, "about")
        cls.help_line = help_lines(cls.probe)[0]
        cls.version, cls.qt_build, cls.qt_runtime = version_facts()
        cls.platform = platform_fact(cls.probe)

    def test_the_about_command_is_green(self):
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))
        self.assertNotIn("[FAIL]", text_of(self.probe))

    def test_every_required_item_is_reachable(self):
        missing = missing_about_items(self.payload, self.version, self.qt_build, self.qt_runtime,
                                      self.platform)
        self.assertEqual(missing, [],
                         "these items are missing from About (each one has to be reachable): %s\npayload:\n%s" % (missing, self.payload))

    def test_the_expected_values_come_from_the_products_own_other_exits(self):
        self.assertTrue(self.version, "--version did not give a version")
        self.assertTrue(self.qt_build and self.qt_runtime, "--version did not give the Qt version")
        self.assertEqual(self.platform, "offscreen",
                         "this file runs headless (the probe reports platform=%s) -- the About cell has to follow it" % self.platform)

    def test_the_license_files_the_about_box_names_will_really_be_in_the_package(self):
        problems = license_file_problems(self.payload)
        self.assertEqual(problems, [],
                         "About names these license texts, but by the packaging recipe they never reach the package / are not in the repository: %s"
                         % problems)

    def test_the_source_offer_path_is_the_one_the_packer_generates(self):
        with open(os.path.join(ROOT, PACKER.replace("/", os.sep)), encoding="utf-8") as handle:
            recipe = handle.read()
        self.assertIn(PACKER_SOURCE_OFFER, recipe,
                      "the packaging recipe (%s) has no %s => the source-offer path that About names never appears in the package"
                      % (PACKER, PACKER_SOURCE_OFFER))

    def test_the_panel_and_the_status_bar_hold_that_very_payload(self):
        self.assertEqual(self.help_line["kind"], "about", self.help_line["raw"])
        self.assertEqual(self.help_line["panel_text_matches_payload"], "1",
                         "the live widget text in the help panel is not the same copy as the payload in the verdict: %s" % self.help_line["raw"])
        self.assertEqual(self.help_line["statusbar_has_payload"], "1",
                         "the payload cannot be read in that status-bar line: %s" % self.help_line["raw"])


class NoModalWhenHeadlessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(HELP_USAGE, HELP_ABOUT)
        cls.lines = help_lines(cls.proc)

    def test_both_help_commands_went_through_the_display_decision(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(len(self.lines), 2, "each of the two Help commands wants one [HELP] line:\n%s" % text_of(self.proc))
        self.assertEqual([fields["kind"] for fields in self.lines], ["usage", "about"],
                         "the kind of the two Help commands is wrong: %s" % [f["raw"] for f in self.lines])

    def test_headless_decides_log_only_and_says_why(self):
        for fields in self.lines:
            self.assertEqual(fields["platform"], "offscreen", fields["raw"])
            self.assertEqual(fields["headless"], "1", fields["raw"])
            self.assertEqual(fields["display"], "log-only",
                             "headless, the display decision has to be log-only (the rule of ticket 02: a modal exec() would wait forever): %s"
                             % fields["raw"])
            self.assertTrue(fields["reason"].strip(), "log-only has to name why: %s" % fields["raw"])
            for needle in ("headless", "offscreen"):
                self.assertIn(needle, fields["reason"],
                              "the reason has to name the cause \"headless / offscreen\": %s" % fields["raw"])

    def test_headless_shows_no_panel(self):
        for fields in self.lines:
            self.assertGreaterEqual(int(fields["display_calls"]), 1, fields["raw"])
            self.assertEqual(fields["shown"], "0", "headless, **not one panel may light up**: %s" % fields["raw"])
            self.assertEqual(fields["panel_visible"], "0", "headless, no panel may be visible: %s" % fields["raw"])
            self.assertEqual(fields["panel_found"], "1",
                             "the panel widgets have to be on the tree (just not lit): %s" % fields["raw"])

    def test_the_truth_table_is_the_documented_one(self):
        for fields in self.lines:
            self.assertEqual(fields["truth_table"], TRUTH_TABLE,
                             "the truth table of the pure function drifted: %s" % fields["raw"])

    def test_the_probe_judgement_is_not_vacuous(self):
        self.assertNotIn("[FAIL]", text_of(self.proc))
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))


class TheStatusBarCarriesTheConclusionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(HELP_USAGE, HELP_ABOUT)
        cls.payloads = {kind: payload_block(cls.proc, index, kind)[0]
                        for index, kind in ((0, "usage"), (1, "about"))}

    def test_the_status_bar_ends_with_the_folded_payload(self):
        for index, kind in ((0, "usage"), (1, "about")):
            status = status_of(self.proc, index)["statusbar"]
            folded = flatten(self.payloads[kind])
            self.assertTrue(status.endswith(folded),
                            "that status-bar line cannot be read as the payload of Help → %s (the root cause of ticket 11: the verdict only went into the log):\n"
                            "  status bar %d bytes: %r\n  payload folded onto one line %d bytes: %r"
                            % (kind, len(status), status[-200:], len(folded), folded[-200:]))

    def test_the_session_line_is_still_the_prefix(self):
        for index in (0, 1):
            status = status_of(self.proc, index)["statusbar"]
            self.assertTrue(status.startswith("session:"),
                            "the status-bar prefix is no longer the session-status line: %r" % status[:120])

    def test_the_first_line_of_the_payload_is_readable_too(self):
        for index, kind in ((0, "usage"), (1, "about")):
            status = status_of(self.proc, index)["statusbar"]
            first = self.payloads[kind].splitlines()[0]
            self.assertIn(first, status, "not even the first line of the payload can be read in the status bar: %r" % first)


class FailurePathsTest(unittest.TestCase):
    def test_an_unknown_action_name_is_refused_by_name(self):
        proc = run_probe(NO_SUCH_HELP)
        blob = text_of(proc)
        #   被拒的那一条照样印它自己那一行、照样点名，只是整跑不是绿的（脚本里那一条没有跑成）。
        #   这一跑不是绿的**形态**是拒绝：脚本里那条拒绝没有被接住，于是进程以拒绝那一档收尾。
        self.assertEqual(proc.returncode, 2,
                         "an unknown action name did not end the run in the refusal band (rc=%d):\n%s"
                         % (proc.returncode, blob))
        self.assertIn("mmdm_action_no_such_help", blob)
        self.assertIn("mmdm_action_help_usage", blob,
                      "the refusal text has to print the list (including those two Help items):\n%s" % blob)

    def test_a_run_without_help_ops_prints_no_help_evidence(self):
        proc = run_probe(NEW_PROJECT)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotIn("[HELP]", text_of(proc), text_of(proc))
        self.assertNotIn("[HELP-PAYLOAD]", text_of(proc), text_of(proc))

    def test_the_headless_branch_names_the_platform_as_the_reason(self):
        proc = run_probe(HELP_USAGE)
        fields = help_lines(proc)[0]
        self.assertEqual(fields["display"], "log-only", fields["raw"])
        self.assertIn("offscreen", fields["reason"], fields["raw"])
        self.assertIn("status bar", fields["reason"],
                      "the reason has to say where the verdict went (that status-bar line): %s" % fields["raw"])


class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(HELP_USAGE, HELP_ABOUT)
        cls.blob = text_of(cls.proc)

    def test_the_two_help_actions_are_still_there_with_their_commands(self):
        found = action_lines(self.proc)
        for name, command in (("mmdm_action_help_usage", "help_usage"),
                              ("mmdm_action_help_about", "help_about")):
            self.assertIn(name, found, "the action list is missing %s:\n%s" % (name, self.blob))
            self.assertEqual(found[name]["menu"], "mmdm_menu_help", found[name])
            self.assertEqual(found[name]["command"], command, found[name])
            self.assertEqual(found[name]["ticket"], "0", found[name])

    def test_the_key_widget_contract_is_untouched(self):
        self.assertIn("key widgets=15/15", self.blob, self.blob)

    def test_each_help_trigger_still_produces_exactly_one_log_line(self):
        from test_59_window_wiring import assert_one_accounting_line
        lines = steps(self.proc)
        self.assertEqual(len(lines), 2, "each of the two triggers wants one [STEP] line:\n%s" % self.blob)
        for step in lines:
            self.assertEqual(step["ok"], "1", step["raw"])
            assert_one_accounting_line(self, step, account=0,
                                       why="help does not touch the session: %s" % step["raw"])





MAX_HELP_LINE_BYTES = 200
ENTRY_LINE = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")
SEAM = re.compile(r"\S {2,}(?P<name>--[a-z][a-z0-9-]*)")


FORBIDDEN = (
    ("ticket number", re.compile(r"票\s*\d+|ticket\s*\d+"), "票 12 的规矩"),
    ("ADR number", re.compile(r"ADR[-\s]?\d+"), "按 ADR-0017 的口径"),
    ("in-repo path",
     re.compile(r"(?<![-\w])(?:src|tests|docs|tools|profiles|assets|third_party|licenses)/|\.[a-z][a-z0-9_]*/"),
     "见 docs/build/qt-gui.md"),
    ("internal symbol name",
     re.compile(r"[A-Za-z_][A-Za-z0-9_]*::|\.(?:cpp|h|hpp)\b"),
     "看 mmdm::usage_text() 与 src/gui/usage_text.cpp"),
    ("doc section pointer", re.compile(r"§\d+"), "见 §3"),
)




def entry_line_occurrences(text):
    found = {}
    for number, line in enumerate(text.split("\n"), 1):
        match = ENTRY_LINE.match(line)
        if match:
            found.setdefault(match.group("name"), []).append(number)
    return found


def entry_line_names(text):
    return {name: numbers[0] for name, numbers in entry_line_occurrences(text).items()}


def width_problems(text, limit=MAX_HELP_LINE_BYTES):
    problems = []
    for number, line in enumerate(text.split("\n"), 1):
        width = len(line.encode("utf-8"))
        if width > limit:
            problems.append("line-width: line %d is %d bytes, expected <= %d: %r"
                            % (number, width, limit, line[:40]))
    return problems


def seam_problems(text):
    problems = []
    for number, line in enumerate(text.split("\n"), 1):
        for match in SEAM.finditer(line):
            problems.append("seam: line %d glues %r onto %s (a section boundary has to end its own line)"
                            % (number, line[max(0, match.start() - 12):match.start()], match.group("name")))
    return problems


def entry_problems(text, wanted):
    starts = entry_line_names(text)
    return ["entry-head: %s never starts a line in this text" % name
            for name in sorted(wanted) if name not in starts]



def shape_problems(text):
    return width_problems(text) + seam_problems(text)


class TheHelpLineShapeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.help = run_raw("--help")
        cls.text = cls.help.stdout

    def test_the_help_run_itself_is_green(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        self.assertGreater(len(self.text.encode("utf-8")), 600, text_of(self.help))

    def test_no_line_is_wider_than_the_limit(self):
        problems = width_problems(self.text)
        self.assertEqual(problems, [], "%d lines are over the width limit: %s" % (len(problems), problems))

    def test_no_section_boundary_is_glued_to_the_next_one(self):
        problems = seam_problems(self.text)
        self.assertEqual(problems, [], "there are still seams between the sections: %s" % problems)

    def test_the_rules_together_are_silent_on_this_text(self):
        self.assertEqual(shape_problems(self.text), [])

    def test_the_rules_reach_something_to_judge(self):
        # 本树此刻 mmdm_gui --help 26 行、最宽一行 130 字节、行首长名 4 个：下界只量判据还扫得到东西
        lines = self.text.split("\n")
        widest = max(len(line.encode("utf-8")) for line in lines)
        self.assertGreaterEqual(len(lines), 15, "the help is down to %d lines: the shape criterion would scan an empty thing" % len(lines))
        self.assertGreaterEqual(len(entry_line_names(self.text)), 2,
                                "only %d names start a line" % len(entry_line_names(self.text)))
        self.assertGreater(widest, 100,
                           "the widest line is only %d bytes => the limit of 200 is an empty phrase" % widest)
        self.assertLess(widest, MAX_HELP_LINE_BYTES)


    def test_widening_one_line_past_the_limit_is_red_and_names_that_line(self):
        lines = self.text.split("\n")
        widths = [len(line.encode("utf-8")) for line in lines[:-1]]
        widest = widths.index(max(widths))
        joined = lines[widest]
        taken = 0
        while len(joined.encode("utf-8")) <= MAX_HELP_LINE_BYTES and widest + taken + 1 < len(lines) - 1:
            taken += 1
            joined += lines[widest + taken]
        self.assertGreater(len(joined.encode("utf-8")), MAX_HELP_LINE_BYTES,
                           "the widest line plus every line under it still does not break the limit => this counter-evidence has no material on this machine")
        broken = "\n".join(lines[:widest + 1] + [joined] + lines[widest + taken + 1:])
        problems = width_problems(broken)
        self.assertTrue(problems, "after joining the widest line with the ones under it the 200-byte check is still green => it is vacuous")
        self.assertIn("line-width: line %d" % (widest + 2), problems[0])

    def test_taking_the_newline_before_a_named_line_is_red_and_names_it(self):
        lines = self.text.split("\n")
        heads = [match.group("name")
                 for line in lines for match in [ENTRY_LINE.match(line)] if match]
        checked = 0
        for number, line in enumerate(lines, 1):
            match = ENTRY_LINE.match(line)
            previous = lines[number - 2] if number >= 2 else ""
            if match is None or number < 2 or not previous.strip():
                continue
            broken = "\n".join(lines[:number - 2] + [previous + line] + lines[number:])
            problems = entry_problems(broken, [match.group("name")])
            checked += 1
            self.assertTrue(problems,
                            "after taking the newline in front of line %d (%s) away, \"that name starts a line\" is still green"
                            % (number, match.group("name")))
            self.assertIn(match.group("name"), " ".join(problems))
        self.assertEqual(entry_problems(self.text, heads), [],
                         "the untouched copy was judged problematic => this criterion is broken")
        self.assertGreaterEqual(len(heads), 2, "this help starts only %d long names on their own line" % len(heads))
        self.assertGreaterEqual(checked, 2, "it only walked %d line starts, the traversal did not run over everything" % checked)


    def test_gluing_any_line_onto_the_next_named_line_is_red_and_names_that_line(self):
        lines = self.text.split("\n")
        checked = 0
        for number, line in enumerate(lines, 1):
            match = ENTRY_LINE.match(line)
            previous = lines[number - 2] if number >= 2 else ""
            if match is None or number < 2 or not previous.strip() or previous.endswith(" "):
                continue
            broken = "\n".join(lines[:number - 2] + [previous + line] + lines[number:])
            problems = seam_problems(broken)
            checked += 1
            self.assertTrue(problems,
                             "after gluing the previous line onto the one before line %d (%s), the seam rule is still green"
                             % (number, match.group("name")))
            self.assertIn("seam: line %d" % (number - 1), " ".join(problems))
        self.assertGreaterEqual(checked, 2, "it only walked %d line starts, the traversal did not run over everything" % checked)



class TheHelpTextCarriesNoProcessOrPointersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = run_raw("--help").stdout

    def test_none_of_them_appear(self):
        hits = ["%s -> %r on line %d" % (name, match.group(0), number)
                for name, pattern, _probe in FORBIDDEN
                for number, line in enumerate(self.text.split("\n"), 1)
                for match in pattern.finditer(line)]
        self.assertEqual(hits, [], "the help text carries process and pointers: %s" % hits)

    def test_every_rule_can_still_fail(self):
        for name, pattern, probe in FORBIDDEN:
            self.assertTrue(pattern.search(probe),
                            "the rule %s does not even fire on its own sample => it cannot judge anything (sample %r)"
                            % (name, probe))


class HelpRefusesAnUnrecognisedExtraArgumentTest(unittest.TestCase):
    def test_help_alone_is_still_green(self):
        proc = run_raw("--help")
        self.assertEqual(proc.returncode, 0, text_of(proc))

    def test_help_with_junk_is_rc2_and_names_the_junk(self):
        proc = run_raw("--help", "junk")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("junk", blob, blob)
        self.assertEqual(proc.stdout, "",
                         "the refusal means nothing was done: stdout must not carry half a screen of help\n%s" % proc.stdout)

    def test_a_flag_shaped_surplus_gets_the_same_verdict(self):
        proc = run_raw("--help", "--no-such-flag")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--no-such-flag", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)

    def test_the_short_spelling_is_judged_the_same_way(self):
        proc = run_raw("-h", "junk")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("junk", blob, blob)

    def test_a_flag_shaped_surplus_is_still_refused_after_the_guard_tables_are_gone(self):
        for surplus in (["--screenshot-size", "640x480"], ["--version"], ["--model", "M"]):
            with self.subTest(surplus=surplus):
                proc = run_raw("--help", *surplus)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertIn(surplus[0], blob, blob)
                self.assertEqual(proc.stdout, "",
                                 "the refusal means nothing was done: stdout must not carry half a screen of help\n%s" % proc.stdout)

    def test_the_refusal_is_about_the_surplus_not_about_help(self):
        refused = run_raw("--help", "junk")
        accepted = run_raw("--help")
        self.assertNotEqual(refused.returncode, accepted.returncode,
                           "giving one more argument and not giving it lead to the same conclusion => that gate has no teeth")
        self.assertIn("junk", text_of(refused))
        self.assertNotIn("junk", text_of(accepted))

    def test_the_gate_only_accepts_names_the_entry_table_declares(self):
        declared = "python"
        helped = run_raw("--help", declared)
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertTrue(helped.stdout.strip(), "the --help of that entry in the registry is empty")
        for junk in ("junk", "--no-such-flag", "--model", declared + "_x"):
            with self.subTest(junk=junk):
                proc = run_raw("--help", junk)
                self.assertEqual(proc.returncode, 2, text_of(proc))
                self.assertIn(junk, text_of(proc))


if __name__ == "__main__":
    unittest.main()
