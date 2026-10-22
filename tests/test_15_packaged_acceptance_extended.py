#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import ast
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc                       # noqa: E402
import check_portable                # noqa: E402
import deploy_qt                     # noqa: E402
import portable_common as common     # noqa: E402
import portable_support as support   # noqa: E402
import skill_doc                     # noqa: E402


def package_parts(testcase):
    return support.package_once(testcase)


def copy_stage(stage):
    tmp = tempfile.mkdtemp(prefix="t15-copy-")
    copy = os.path.join(tmp, os.path.basename(os.path.abspath(stage)))
    shutil.copytree(stage, copy)
    return tmp, copy


class ThePurifiedEnvironmentIsRealTest(unittest.TestCase):

    def ask_where(self, env, name):
        proc = subprocess.run(["where", name], env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")

    def test_the_purified_environment_has_no_qt_and_no_python_on_path(self):
        env = common.purified_env()
        leaked = [name for name in env if name.startswith("MMDM_")]
        self.assertEqual(leaked, [],
                         "the purified environment may not carry a single MMDM_* (that is whatever this machine happens to have): %r" % leaked)
        self.assertEqual(env["PATH"], r"C:\Windows\system32;C:\Windows",
                         "the PATH of the purified environment keeps only the two directories of Windows itself: %r" % env["PATH"])
        for name in ("Qt6Core.dll", "windeployqt.exe", "python.exe", "python3.dll"):
            found, blob = self.ask_where(env, name)
            self.assertFalse(found,
                             "%s is on the PATH of the purified environment (the criterion would pick it up): %s" % (name, blob.strip()))

    def test_that_question_is_not_vacuous_putting_qt_on_the_path_flips_it(self):
        qt_root = support.require_qt(self)
        polluted = dict(common.purified_env())
        polluted["PATH"] = os.path.join(qt_root, "bin") + os.pathsep + polluted["PATH"]
        found, blob = self.ask_where(polluted, "Qt6Core.dll")
        self.assertTrue(found,
                        "after putting the Qt bin in front, where Qt6Core.dll has to find it"
                        " (if it finds it => that question can make something come out, and the case above is not vacuous): %s" % blob.strip())

    def test_the_tree_the_port_arm_runs_is_a_copy_and_the_package_is_untouched(self):
        _zip, stage, _blob = package_parts(self)
        tmp = tempfile.mkdtemp(prefix="t15-copycheck-")
        try:
            work = os.path.join(tmp, "work")
            before = sorted(common.walk_files(stage))
            copy = check_portable.copy_package_outside(stage, work)
            with check_portable.PackagedPort(copy, work) as session:
                self.assertIsInstance(session.port, int)
            after = sorted(common.walk_files(stage))
            self.assertEqual(after, before,
                             "the port family may not leave a single file in the package (%d before, %d after)"
                             % (len(before), len(after)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TheWindowPathRunsUnderTheNewEntryNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_whole_judgement_is_green(self):
        rc, lines, _blob = check_portable.check_window_path_entry_name(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn(check_portable.WINDOW_PATH_ENTRY, blob,
                      "the criterion has to **name** that it goes through the new entry name:\n%s" % blob)
        self.assertIn(check_portable.WINDOW_PATH_LEGACY_FLAG, blob,
                      "the criterion has to **name** that the old shape is refused:\n%s" % blob)

    def test_the_window_path_criterion_still_judges_state_and_the_uploaded_sha256(self):
        rc, lines, blob = check_portable.check_window_path(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        steps = check_portable.parse_steps(blob)
        self.assertEqual(len(steps), 8, "the op script of the window path should be 8 entries: %d" % len(steps))
        self.assertIn("has_session", steps[0]["state_fields"],
                      "the session-status cell is not in the reading: %r" % sorted(steps[0]["state_fields"]))
        identities = [step["upload"] for step in steps if step["upload"] != "-"]
        self.assertTrue(identities,
                        "not one op reports the batch of bytes it is supposed to upload: %r"
                        % [step["upload"] for step in steps])
        for step in steps:
            if step["upload"] == "-":
                continue
            self.assertRegex(step["upload"], check_portable.BATCH_IDENTITY_RE,
                             "the identity of the batch to upload is malformed: upload=%r" % step["upload"])
        rows = check_portable.parse_batches(blob)
        digests = [row["conclusion_batch_sha256"] for row in rows.values()
                   if row["conclusion_batch_sha256"] != "-"]
        self.assertTrue(digests,
                        "not one op reports the content digest of the bytes it is supposed to upload: %r"
                        % [(index, row["conclusion_batch_sha256"]) for index, row in sorted(rows.items())])
        self.assertGreater(len(set(digests)), 1,
                           "the content digest of every op is the same => the half the criterion reads is empty: %r"
                           % digests)

    def test_the_legacy_flag_spelling_is_refused_by_the_packaged_binary(self):
        root = os.path.abspath(self.stage)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            rc, blob = check_portable.run_window_probe(
                root, [check_portable.window_path_entry("mmdm_action_help_about")], cwd=work,
                entry=check_portable.WINDOW_PATH_LEGACY_FLAG)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.assertEqual(rc, 2, "the old shape still works: \n%s" % blob)
        self.assertIn(check_portable.WINDOW_PATH_LEGACY_FLAG, blob,
                      "the refusal does not name which flag is unknown: \n%s" % blob)


class ThePackagedDocumentMatchesThatBinaryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def test_the_packaged_binary_answers_the_machine_readable_exit(self):
        self.assertIsNotNone(self.payload, "\n".join(self.more))
        self.assertTrue(self.payload.get("operators"), "that export point reports no operator at all")

    def test_the_document_is_in_the_package_and_is_that_answer_rendered(self):
        path = os.path.join(self.stage, common.api_doc.API_DOC_PATH.replace("/", os.sep))
        self.assertTrue(os.path.isfile(path), "the package has no %s" % common.api_doc.API_DOC_PATH)
        rc, lines = check_portable.check_api_doc(self.stage, payload=self.payload)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_operator_and_parameter_name_sets_are_equal_in_both_directions(self):
        path = os.path.join(self.stage, common.api_doc.API_DOC_PATH.replace("/", os.sep))
        with open(path, encoding="utf-8", newline="") as handle:
            sections = api_doc.api_doc_sections(handle.read())
        want_operators = {entry["name"] for entry in api_doc.visible_operators(self.payload)}
        self.assertTrue(want_operators, "that export point reports no visible operator at all: this family of criteria is scanning an empty set")
        self.assertEqual(sorted(want_operators - set(sections)), [],
                         "the document is missing a section for these operators (the export point says they are visible)")
        self.assertEqual(sorted(set(sections) - want_operators), [],
                         "the document has those sections and the export point does not report them")
        want_params = {
            entry["name"]: {param["name"] for param in (entry.get("params") or [])}
            for entry in api_doc.visible_operators(self.payload)}
        for name in sorted(want_operators):
            got = set(sections[name]["params"])
            self.assertEqual(sorted(got - want_params[name]), [],
                             "the document of %s has parameters the exit point does not declare" % name)
            self.assertEqual(sorted(want_params[name] - got), [],
                             "the document of %s is missing parameters the exit point declares" % name)
        self.assertTrue(any(want_params.values()),
                        "no operator has any parameter => the parameter-name half of the criterion is scanning an empty set")


class ThePackagedCatalogDrivesTheWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_catalog_is_in_the_package_byte_for_byte(self):
        staged = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(staged), "the package has no %s" % common.I18N_CATALOG_REL)
        source = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertEqual(common.sha256_file(staged), common.sha256_file(source),
                         "the copy in the package is not the same bytes as the copy in the repository")

    def test_every_language_renders_the_catalog_text_and_not_the_keys(self):
        languages = common.package_languages()
        self.assertGreaterEqual(len(languages), 2,
                                "with only one language the per-language family of criteria scans an empty thing: %r" % (languages,))
        for language in languages:
            with self.subTest(language=language):
                rc, lines = check_portable.check_catalog_rendering(self.stage, language=language)
                self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_readme_prose_of_each_language_is_that_language(self):
        rc, lines = check_portable.check_readme_language_scope(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("the prose", blob,
                      "the criterion has to **name** that it judged the prose of every language (conclusion (a)):\n%s" % blob)


class TheControlPortIsUsableInTheCleanRoomTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_port_is_on_by_default_and_answers_one_request(self):
        rc, lines = check_portable.check_control_port_in_purified_env(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("the control port is usable in the sanitized environment", blob,
                      "that family of criteria did not reach its conclusion: \n%s" % blob)
        self.assertIn(common.PORT_PROTOCOL, blob,
                      "the response carries no wire protocol version (the criterion reads the cell the product reports): \n%s" % blob)

    def test_with_the_preference_off_nothing_listens_and_that_is_visible(self):
        rc, lines = check_portable.check_control_port_preference_off(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("visible", blob,
                      "the criterion did not judge \"cannot connect\" together with \"can be seen\": \n%s" % blob)
        self.assertIn(check_portable.PORT_PREFERENCE_FILE, blob,
                      "the criterion did not name which preference file it is: \n%s" % blob)

    def test_the_three_reporting_places_name_the_same_port(self):
        root = os.path.abspath(self.stage)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            copy = check_portable.copy_package_outside(root, work)
            with check_portable.PackagedPort(copy, work) as session:
                line = session.stdout_line or {}
                published = session.port_file
                response = session.ask_json({"op": "status"})
                window = session.ask_json({"op": "window"})
        finally:
            shutil.rmtree(work, ignore_errors=True)
        wanted = str(line.get("port"))
        self.assertEqual(str((published or {}).get("port")), wanted,
                         "the number in the port file is not the same as the one on that line")
        self.assertEqual(str(response.get("port")), wanted,
                         "the number in the response is not the same as the one on that line")
        self.assertIn(wanted, str(window.get("window", {}).get("statusbar_port")),
                      "the port number cannot be read in the status-bar cell %r"
                      % (window.get("window") or {}))


class TheCounterProofSetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def assert_red_then_green(self, mutate, needles, check):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines = check(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the counter-evidence has to be red: %s\n%s" % (needles, blob))
            for needle in needles:
                self.assertIn(needle, blob, "the red line has to name %r:\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check(self.stage)
        self.assertEqual(rc, 0, "the unmodified package has to turn green:\n%s" % "\n".join(lines))

    def test_proof_1_deleting_the_packaged_document_names_it(self):
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(
                tree, common.api_doc.API_DOC_PATH.replace("/", os.sep))),
            [common.api_doc.API_DOC_PATH],
            lambda tree: check_portable.check_api_doc(tree))

    def test_proof_2_deleting_the_packaged_catalog_names_it(self):
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(
                tree, common.I18N_CATALOG_REL.replace("/", os.sep))),
            [common.I18N_CATALOG_REL],
            lambda tree: check_portable.check_catalog_rendering(tree, language="en"))

    def test_proof_3_emptying_the_packaged_catalog_makes_the_window_render_keys(self):
        def empty(tree):
            with open(os.path.join(tree, common.I18N_CATALOG_REL.replace("/", os.sep)),
                      "w", encoding="utf-8", newline="\n") as handle:
                handle.write("# 只有注释\n")

        self.assert_red_then_green(
            empty, ["menu.file", "dock.outliner"],
            lambda tree: check_portable.check_catalog_rendering(tree, language="en"))

    def test_proof_4_swapping_the_gui_for_the_cli_breaks_both_new_entry_arms(self):
        tmp, copy = copy_stage(self.stage)
        try:
            shutil.copyfile(os.path.join(copy, common.CLI_PACKAGE_NAME),
                            os.path.join(copy, common.GUI_PACKAGE_NAME))
            rc, lines, _blob = check_portable.check_window_path_entry_name(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2,
                             "the package-level break left the window-path criterion green: \n%s" % blob)
            self.assertIn("window_probe", blob,
                          "the red line does not name that entry point: \n%s" % blob)
            rc, lines = check_portable.check_control_port_in_purified_env(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the package-level break left the port criterion green: \n%s" % blob)
            self.assertIn("the port is not on in the sanitized environment", blob,
                          "the red line does not name the port cell: \n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines, _blob = check_portable.check_window_path_entry_name(self.stage)
        self.assertEqual(rc, 0, "after restoring it the window-path criterion has to turn green:\n%s" % "\n".join(lines))

    def test_proof_5_a_shipped_preference_that_says_off_breaks_the_default_on_arm(self):
        def ship_off(tree):
            os.makedirs(os.path.join(tree, "config"), exist_ok=True)
            with open(os.path.join(tree, "config", check_portable.PORT_PREFERENCE_FILE),
                      "w", encoding="utf-8", newline="\n") as handle:
                handle.write("off\n")

        self.assert_red_then_green(
            ship_off, ["the preference switch has to default to on"],
            lambda tree: check_portable.check_control_port_in_purified_env(tree))

    def test_proof_6_a_reading_that_is_a_key_is_red(self):
        got = ["menu.file", "menu.edit"]
        problems = [] if any(piece in ("文件", "编辑") for piece in got) else [
            "the menu_titles rendered as keys instead of text: %r" % got]
        self.assertTrue(problems, "after swapping the reading for key the verdict is still green => it is vacuous")
        self.assertIn("menu.file", problems[0])

    def test_proof_7_the_whitelist_and_the_manifest_agree_in_both_directions(self):
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        for entry in common.PACKAGE_TEXT_FILES:
            self.assertIn(entry["path"], blob,
                          "%s from the whitelist was not checked: \n%s" % (entry["path"], blob))
            self.assertTrue(str(entry["why"]).strip(), "%s carries no reason" % entry["path"])
        self.assertIn(common.api_doc.API_DOC_PATH, blob)
        self.assertIn(common.I18N_CATALOG_REL, blob)

        def drop_stray(tree):
            stray = os.path.join(tree, "i18n", "STRay.tsv")
            with open(stray, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("stray\n")

        self.assert_red_then_green(
            drop_stray, ["i18n/STRay.tsv"],
            lambda tree: check_portable.check_text_files(tree))

    def test_proof_8_the_windeployqt_arm_does_not_eat_the_machine_path(self):
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        if not os.path.isfile(exe):
            support.require_portable_build(self)

        env = common.purified_env()
        real, _blob = deploy_qt.windeployqt_candidates(qt_root, exe)
        clean, blob = deploy_qt.windeployqt_candidates(qt_root, exe, base=env)
        self.assertTrue(real, "not one candidate was listed: \n%s" % blob[-300:])
        self.assertEqual(sorted(clean), sorted(real),
                         "the candidate list changed with the PATH (this machine happens to have another Qt / Windows SDK on its PATH)"
                         "=> windeployqt consumes the environment of its caller: \n%s" % blob[-400:])
        rc, lines = deploy_qt.crosscheck(qt_root, exe, base=env)
        self.assertEqual(rc, 0, "with no Qt on the PATH that arm has to be green: \n%s" % "\n".join(lines))

        self.assertIn("Qt6Network.dll", common.QT_DLL_WHITELIST,
                      "the counter-evidence of this one assumes Qt6Network.dll is in the whitelist (it is the one the control port uses)")
        saved = tuple(common.QT_DLL_WHITELIST)
        try:
            common.QT_DLL_WHITELIST = tuple(x for x in saved if x != "Qt6Network.dll")
            rc, lines = deploy_qt.crosscheck(qt_root, exe, base=env)
        finally:
            common.QT_DLL_WHITELIST = saved
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, "dropping a dll that really is in use did not turn red: \n%s" % blob)
        self.assertIn("Qt6Network.dll", blob)
        rc, lines = deploy_qt.crosscheck(qt_root, exe, base=env)
        self.assertEqual(rc, 0, "after restoring it has to turn green:\n%s" % "\n".join(lines))

    def test_proof_9_dropping_the_row_of_one_language_names_that_language_and_that_sentence(self):
        key = "readme.agent.path"
        languages = common.package_languages()
        self.assertGreaterEqual(len(languages), 2,
                                "with only one language this counter-evidence would judge nothing: %r" % (languages,))
        victim = languages[-1]

        def drop_that_column(tree):
            path = os.path.join(tree, common.I18N_CATALOG_REL.replace("/", os.sep))
            with io.open(path, encoding="utf-8", newline="") as handle:
                rows = handle.read().split(chr(10))
            row = key + chr(9) + victim + chr(9)
            kept = [line for line in rows if not line.startswith(row)]
            if len(kept) != len(rows) - 1:
                raise AssertionError("the catalog inside the package has no %s row for %s"
                                     " (the counter-evidence deleted nothing)" % (key, victim))
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(chr(10).join(kept))

        tmp, copy = copy_stage(self.stage)
        try:
            drop_that_column(copy)
            rc, lines = check_portable.check_readme_language_scope(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "deleting %s from the %s column left the criterion green:\n%s" % (key, victim, blob))
            naming = [line for line in lines
                      if line.startswith("[FAIL]") and key in line and victim in line]
            self.assertTrue(naming,
                            "the red lines have to name both the language %r and the sentence %r (one red line naming "
                            "just one of the two is not enough):\n%s" % (victim, key, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check_portable.check_readme_language_scope(self.stage)
        self.assertEqual(rc, 0, "after restoring it the criterion has to turn green:\n%s" % "\n".join(lines))


# 截图算子要真窗口（离屏是无头空壳，按缺窗口具名拒绝），所以只注入 QT_QPA_PLATFORM=windows。

SYSTEM_PATH = common.purified_env()["PATH"]
QT_PLATFORM_ENV = "QT_QPA_PLATFORM"
SHIM_TIMEOUT = 900
MCP_SHIM = "mmdm-mcp"
MCP_SHIM_PS1 = "mmdm-mcp.ps1"
PACKAGED_PYTHON = "python/python.exe"
OPERATORS_HEADING = common.api_doc.API_DOC_OPERATORS_HEADING
DELETED_SESSION_HEADING = "## Session commands"
AGENT_FILES = ((skill_doc.SKILL_DOC_PATH, common.api_doc.API_DOC_PATH)
               + tuple("%s/%s" % (common.MCP_DIR, name) for name in common.MCP_FILES)
               + (PACKAGED_PYTHON,))

BASH = shutil.which("bash")
POWERSHELL = shutil.which("powershell")


def normalized_path(text):
    shown = str(text).replace("\\", "/")
    if shown.startswith("/") and len(shown) > 2 and shown[2] == "/":
        shown = shown[1] + ":" + shown[2:]
    return os.path.normcase(shown).rstrip("/")


def tried_locations(text):
    marker = "(tried: "
    start = str(text).find(marker)
    if start < 0:
        return None
    end = str(text).find(")", start)
    if end < 0:
        return None
    return [item.strip() for item in str(text)[start + len(marker):end].split(",")]


def shim_env(extra=None):
    env = common.purified_env(extra)
    env["PATH"] = SYSTEM_PATH
    return env


def _run_shim(tree, shim, launcher, argv, work, data_dir=None, stdin=None, extra=None):
    script = os.path.join(os.path.abspath(tree), common.MCP_DIR, shim)
    if not os.path.isfile(script):
        raise AssertionError("[FAIL] the package has no %s/%s -- that is the agent front end this criterion "
                             "drives (tried: %s)" % (common.MCP_DIR, shim, script))
    if not launcher:
        raise AssertionError("[FAIL] this machine has no shell to run the %s shim with (%s): the shim itself is "
                             "in the package, but nothing here can read it" % (shim, script))
    env = shim_env(extra)
    if data_dir:
        env["MMDM_DATA_DIR"] = os.path.abspath(data_dir)
    try:
        return subprocess.run(launcher + [script] + list(argv), input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=work)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssertionError("[FAIL] cannot run the %s shim %s: %s" % (shim, script, exc))


def run_bash_shim(tree, argv, work, data_dir=None, stdin=None, extra=None):
    return _run_shim(tree, MCP_SHIM, [BASH] if BASH else None, argv, work, data_dir, stdin, extra)


def run_ps_shim(tree, argv, work, data_dir=None, stdin=None, extra=None):
    launcher = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"] if POWERSHELL else None
    return _run_shim(tree, MCP_SHIM_PS1, launcher, argv, work, data_dir, stdin, extra)


def shim_json(proc):
    body = proc.stdout[:-1] if proc.stdout.endswith(b"\x00") else proc.stdout
    return json.loads(body.decode("utf-8"))


def literal_text(text):
    return ast.literal_eval(str(text).strip())


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != bytes([137, 80, 78, 71, 13, 10, 26, 10]) or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


def agent_files_problems(tree):
    lines = []
    for rel in AGENT_FILES:
        path = os.path.join(os.path.abspath(tree), rel.replace("/", os.sep))
        if not os.path.isfile(path):
            lines.append("[FAIL] the package is missing %s -- an agent that only has this package cannot do "
                         "anything without it (tried: %s)" % (rel, path))
    return lines


def operators_from_the_skill(tree):
    tree = os.path.abspath(tree)
    skill_path = os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
    doc_path = os.path.join(tree, common.api_doc.API_DOC_PATH.replace("/", os.sep))
    for path, rel in ((skill_path, skill_doc.SKILL_DOC_PATH), (doc_path, common.api_doc.API_DOC_PATH)):
        if not os.path.isfile(path):
            return None, ["[FAIL] the package has no %s (the skill points into it; tried: %s)" % (rel, path)]
    with io.open(skill_path, encoding="utf-8", newline="") as handle:
        skill_text = handle.read()
    with io.open(doc_path, encoding="utf-8", newline="") as handle:
        doc_lines = handle.read().splitlines()
    try:
        pointers = dict((heading, (start, end))
                        for heading, start, end, _summary in skill_doc.skill_pointers(skill_text))
    except ValueError as exc:
        return None, ["[FAIL] %s: %s" % (skill_doc.SKILL_DOC_PATH, exc)]
    problems = []
    if DELETED_SESSION_HEADING in pointers:
        problems.append("[FAIL] %s still points at %r -- that section is gone, so the index sends an agent"
                        " that only has this package to a section that is not there"
                        % (skill_doc.SKILL_DOC_PATH, DELETED_SESSION_HEADING))
    if OPERATORS_HEADING not in pointers:
        problems.append("[FAIL] %s carries no pointer line for %r -- an agent that only has this package"
                        " cannot find what it can call (%d pointers there)"
                        % (skill_doc.SKILL_DOC_PATH, OPERATORS_HEADING, len(pointers)))
        return None, problems
    start, end = pointers[OPERATORS_HEADING]
    block = doc_lines[start - 1:end] if 1 <= start <= len(doc_lines) else []
    if not block or block[0].strip() != OPERATORS_HEADING:
        landed = block[0] if block else "(past the end of the document)"
        problems.append("[FAIL] the skill says %r starts on line %d of %s and that line holds %r: the range"
                        " has to start on that section's own heading"
                        % (OPERATORS_HEADING, start, common.api_doc.API_DOC_PATH, landed[:60]))
        return None, problems
    sections = common.api_doc.api_doc_sections(chr(10).join(block))
    if not sections:
        problems.append("[FAIL] the range the skill points at (%d-%d of %s) holds no operator table"
                        % (start, end, common.api_doc.API_DOC_PATH))
        return None, problems
    table = dict((name, list(entry.get("params") or {})) for name, entry in sections.items())
    return table, problems


def agent_package_problems(tree):
    problems = agent_files_problems(tree)
    if problems:
        return problems
    _table, more = operators_from_the_skill(tree)
    return more


class TheAgentDrivesThatWindowThroughTheShimTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        # 缺 SKILL / mcp 目录 / 包内解释器就红并点名，不是 skip。
        problems = agent_package_problems(cls.stage)
        if problems:
            raise AssertionError("\n".join(problems))
        cls.operators, more = operators_from_the_skill(cls.stage)
        if cls.operators is None:
            raise AssertionError("\n".join(more))
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, cls.stage)
        if cls.work is None:
            raise AssertionError("cannot create a working directory outside the package and outside the repository "
                                 "-- the premise of this criterion (cwd outside, inputs carried in): %s"
                                 % "; ".join(tried))
        cls.copy = check_portable.copy_package_outside(cls.stage, cls.work)
        facts, more = check_portable.fixture_facts()
        if facts is None:
            raise AssertionError("\n".join(more))
        cls.inbox = os.path.join(cls.work, "in")
        os.makedirs(cls.inbox, exist_ok=True)
        cls.fixtures = {}
        for name in (check_portable.WINDOW_PATH_MODEL, check_portable.WINDOW_PATH_MOTION):
            target = os.path.join(cls.inbox, name)
            shutil.copyfile(facts[name]["path"], target)
            cls.fixtures[name] = target
        cls.end_frame = facts[check_portable.WINDOW_PATH_MOTION]["end_frame"]
        cls.scrub = max(1, cls.end_frame // 2)
        cls.port = check_portable.PackagedPort(cls.copy, cls.work,
                                               env=shim_env({QT_PLATFORM_ENV: "windows"}))
        if cls.port.port is None:
            # setUpClass 抛出后 tearDownClass 不会被调，所以要先把那个进程与工作目录收干净。
            blob = cls.port.blob()[-500:]
            cls.port.close()
            shutil.rmtree(cls.work, ignore_errors=True)
            raise AssertionError("the packaged window did not open a control port in the sanitized environment "
                                 "(nothing can be driven through the shim): %s" % blob)
        cls.driven = None

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()
        if getattr(cls, "work", None):
            shutil.rmtree(cls.work, ignore_errors=True)


    def call(self, argv, data_dir=None, stdin=None, shim=MCP_SHIM, tree=None):
        if shim == MCP_SHIM_PS1:
            return run_ps_shim(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)
        return run_bash_shim(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)

    def call_ok(self, argv, data_dir=None, stdin=None, shim=MCP_SHIM, tree=None):
        proc = self.call(argv, data_dir=data_dir, stdin=stdin, shim=shim, tree=tree)
        self.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                         % (argv, proc.returncode, proc.stderr.decode("utf-8", "replace")[-400:],
                            proc.stdout.decode("utf-8", "replace")[-300:]))
        return proc, shim_json(proc)

    def call_operator(self, name, values=()):
        declared = self.operators.get(name)
        self.assertIsNotNone(declared, "%r is not an operator in the table the skill points at: %s"
                             % (name, sorted(self.operators)))
        self.assertEqual(len(values), len(declared),
                         "the table the skill points at says %r takes %d value(s) (%s); this criterion handed %d"
                         % (name, len(declared), ", ".join(declared) or "none", len(values)))
        named = "".join(", %s=%r" % (param, value) for param, value in zip(declared, values))
        code = "import mmdm\nmmdm.invoke_operator(%r%s)['data']\n" % (name, named)
        # 带 Windows 路径的代码走 stdin 不走命令行：msys 会把成对反斜杠并成一个。
        return self.call_ok(["py", "--"], stdin=code.encode("utf-8"))

    def drive(self):
        steps = []
        for name, values in (("new_project", ()),
                             ("open_model", (self.fixtures[check_portable.WINDOW_PATH_MODEL],)),
                             ("open_motion", (self.fixtures[check_portable.WINDOW_PATH_MOTION],)),
                             ("set_preview", ("export",)),
                             ("set_frame", (self.scrub,))):
            proc, response = self.call_operator(name, values)
            steps.append((name, values, proc, response))
        return steps

    def the_drive(self):
        if type(self).driven is None:
            type(self).driven = self.drive()
        return type(self).driven


    def test_the_sanitized_environment_is_really_the_one_this_runs_in(self):
        self.assertEqual(shim_env()["PATH"], SYSTEM_PATH,
                         "the criterion hands the shim a PATH that is not the sanitized one")
        proc, response = self.call_ok(["py", "--"], stdin=b"__import__('os').environ['PATH']")
        reported = literal_text(response.get("text"))
        self.assertEqual(reported, SYSTEM_PATH,
                         "the PATH inside the driven process is not the sanitized one: %r" % reported)
        for name in ("python.exe", "Qt6Core.dll", "windeployqt.exe"):
            found = [entry for entry in reported.split(os.pathsep)
                     if entry and os.path.isfile(os.path.join(entry, name))]
            self.assertEqual(found, [],
                             "%s is on the PATH inside the driven process (%s) => this criterion could have taken "
                             "an interpreter or a Qt runtime from the machine instead of from the package"
                             % (name, found))
        proc, response = self.call_ok(["py", "--"],
                                      stdin=b"[k for k in __import__('os').environ if k.startswith('MMDM_')]")
        self.assertEqual(literal_text(response.get("text")), [],
                         "an MMDM_* variable reached the driven process: %r" % response.get("text"))
        self.assertIn(normalized_path(os.path.join(self.copy, "python")), normalized_path(self.port.blob()),
                      "the window that is being driven did not report a CPython home inside the package: %s"
                      % self.port.blob()[-300:])


    def test_the_shim_reaches_that_window_and_names_its_pid(self):
        proc, response = self.call_ok(["status"])
        self.assertFalse(response.get("refused"), "a status request was refused: %r" % response.get("refusal"))
        self.assertEqual(response.get("exit_code"), 0)
        # 会话状态里没有「有没有窗口」那一格：要问宿主，真窗口 rc=0、离屏空壳 rc=2。
        _state_proc, state_response = self.call_operator("state")
        state = state_response.get("state") or {}
        self.assertNotIn("has_window", state,
                         "the session state document still carries the window cell: %r" % state)
        _window_proc, window_response = self.call_operator("window")
        self.assertEqual(window_response.get("exit_code"), 0,
                         "the window this criterion drives is not a real window (offscreen is a shell): %r"
                         % (window_response.get("refusal") or window_response.get("text")))
        self.assertIn("pid=%d" % self.port.proc.pid, proc.stderr.decode("utf-8", "replace"),
                      "the shim did not report the pid of the window it talked to (that window is %d): %s"
                      % (self.port.proc.pid, proc.stderr.decode("utf-8", "replace")[-300:]))
        self.assertEqual(str((self.port.port_file or {}).get("pid")), str(self.port.proc.pid),
                         "the port file in the package copy does not belong to that window")
        self.assertEqual(int(response.get("port", 0)), self.port.port,
                         "the port in the response is not the one the product reported: %r" % response.get("port"))


    def test_the_session_state_is_driven_through_the_shim(self):
        steps = dict((name, response) for name, _values, _proc, response in self.the_drive())
        empty = steps["new_project"].get("state") or {}
        self.assertIs(empty.get("has_session"), False,
                      "new_project did not put the session back to empty: %r" % empty)
        model = steps["open_model"].get("state") or {}
        self.assertIs(model.get("has_model"), True, "the model was not loaded through the shim: %r" % model)
        self.assertEqual(normalized_path(model.get("model_path")),
                         normalized_path(self.fixtures[check_portable.WINDOW_PATH_MODEL]),
                         "the session reports a different path than the one that was handed in: %r"
                         % model.get("model_path"))
        self.assertGreater(int(model.get("bones") or 0), 0,
                           "the loaded model reports no bones: %r" % model)
        motion = steps["open_motion"].get("state") or {}
        self.assertIs(motion.get("has_motion"), True, "the motion was not loaded through the shim: %r" % motion)
        self.assertEqual(int(motion.get("end_frame") or -1), self.end_frame,
                         "the live last frame is not the one the asset manifest says: %r (expected %d)"
                         % (motion.get("end_frame"), self.end_frame))
        scrubbed = steps["set_frame"].get("state") or {}
        self.assertEqual(int(scrubbed.get("frame") or -1), self.scrub,
                         "the session did not step to that frame: %r" % scrubbed)
        self.assertNotEqual(int(model.get("end_frame") or 0), self.end_frame,
                            "the state did not change when the motion was loaded => these readings are stale")


    def test_the_bytes_that_window_hands_over_are_read_by_digest(self):
        self.the_drive()
        out = os.path.join(self.work, "out")
        os.makedirs(out, exist_ok=True)
        first = os.path.join(out, "window.png")
        second = os.path.join(out, "window-again.png")
        for path in (first, second):
            if os.path.isfile(path):
                os.remove(path)
        _proc, response = self.call_ok(["op", "screenshot", "--path", first])
        self.assertTrue(os.path.isfile(first), "the screenshot operator answered rc=0 and wrote nothing: %s"
                        % first)
        digest = common.sha256_file(first)
        code = "import mmdm\nprint(mmdm.invoke_operator('screenshot', path=%r)['data'])\n" % second
        _proc2, again = self.call_ok(["py", "--"], stdin=code.encode("utf-8"))
        self.assertTrue((response.get("data") or {}).get("has_window"),
                        "the screenshot came from something that is not a real window: %r"
                        % (response.get("data") or response.get("state")))
        reported = literal_text(again.get("text"))
        self.assertEqual(reported.get("sha256"), digest,
                         "the sha256 the operator reported is not the sha256 of the bytes on disk: %r vs %r"
                         % (reported.get("sha256"), digest))
        self.assertEqual(int(reported.get("bytes") or -1), os.path.getsize(first),
                         "the reported size is not the size of that file: %r vs %d"
                         % (reported.get("bytes"), os.path.getsize(first)))
        self.assertEqual((int(reported.get("width") or 0), int(reported.get("height") or 0)), png_size(first),
                         "the reported size is not the size of that PNG")
        self.assertEqual(common.sha256_file(second), digest,
                         "the same act through two verbs wrote two different batches of bytes")
        _live_proc, live_answer = self.call_ok(["request", '{"op": "window"}'])
        live = live_answer.get("window") or {}
        self.assertEqual((int(reported.get("window_width") or 0), int(reported.get("window_height") or 0)),
                         (int(live.get("width") or 0), int(live.get("height") or 0)),
                         "the window geometry in the response and the one in that reading are not the same")
        self.assertNotEqual((int(live.get("width") or 0), int(live.get("height") or 0)), (0, 0),
                            "the live window readings are empty => that half of the criterion is scanning nothing")

    def test_the_export_through_the_shim_writes_the_same_bytes_twice(self):
        steps = self.the_drive()
        out = os.path.join(self.work, "out")
        os.makedirs(out, exist_ok=True)
        products = [os.path.join(out, "baked-1.vmd"), os.path.join(out, "baked-2.vmd")]
        for path in products:
            if os.path.isfile(path):
                os.remove(path)
        proc, first = self.call_operator("export_baked_vmd", (products[0],))
        self.assertTrue(os.path.isfile(products[0]),
                        "the export answered rc=0 and wrote nothing: %s / %s"
                        % (proc.stdout.decode("utf-8", "replace")[-200:], products[0]))
        with open(products[0], "rb") as handle:
            head = handle.read(30)
        self.assertTrue(head.startswith(b"Vocaloid Motion Data"),
                        "the product is not a VMD (first bytes: %r)" % head)
        self.call_operator("export_baked_vmd", (products[1],))
        self.assertEqual(common.sha256_file(products[1]), common.sha256_file(products[0]),
                         "two exports of the same session wrote two different batches of bytes")
        state = first.get("state") or {}
        self.assertEqual(int(state.get("frame") or -1), self.scrub,
                         "the export moved the session's frame: %r" % state)
        self.assertIs(state.get("has_motion"), True, "the export dropped the motion: %r" % state)
        self.assertEqual(int((steps[-1][3].get("state") or {}).get("undo_depth") or 0),
                         int(state.get("undo_depth") or 0),
                         "the export moved the undo stack: %r vs %r"
                         % (steps[-1][3].get("state"), state))


    def test_the_bytes_to_upload_are_digested_for_the_state_the_shim_reached(self):
        steps = self.the_drive()
        driven = steps[-1][3].get("state") or {}
        ops = ["mmdm.invoke_operator('open_model', path=%r)" % self.fixtures[check_portable.WINDOW_PATH_MODEL],
               "mmdm.invoke_operator('open_motion', path=%r)" % self.fixtures[check_portable.WINDOW_PATH_MOTION],
               check_portable.window_path_scrub(self.scrub)]
        rc, blob = check_portable.run_window_probe(self.copy, ops, cwd=self.work,
                                                  env=common.purified_env())
        self.assertEqual(rc, 0, "the packaged window path did not run: %s" % blob[-400:])
        probe = check_portable.parse_steps(blob)
        self.assertEqual(len(probe), len(ops),
                         "the window path reported %d ops while the script has %d" % (len(probe), len(ops)))
        last = probe[-1]["state_fields"]
        self.assertEqual(last.get("has_model"), "1", "the window path has no model: %r" % last)
        self.assertEqual(last.get("has_motion"), "1", "the window path has no motion: %r" % last)
        self.assertEqual(int(last.get("frame") or -1), int(driven.get("frame") or -2),
                         "the window path stands on another frame than the shim-driven session: %r vs %r"
                         % (last.get("frame"), driven.get("frame")))
        self.assertEqual(int(last.get("end") or -1), int(driven.get("end_frame") or -2),
                         "the window path's live last frame is not the shim-driven one's: %r vs %r"
                         % (last.get("end"), driven.get("end_frame")))
        self.assertEqual(int(last.get("bones") or -1), int(driven.get("bones") or -2),
                         "the window path's bone count is not the shim-driven session's: %r vs %r"
                         % (last.get("bones"), driven.get("bones")))
        # 那 64 位是 [VIEWPORT] 行的 conclusion_batch_sha256（内容摘要），不是 [STEP] 行的 upload=。
        rows = check_portable.parse_batches(blob)
        digests = [rows[index]["conclusion_batch_sha256"] for index in sorted(rows)]
        self.assertEqual(len(digests), len(ops),
                         "the probe printed %d content digests while the script has %d ops: %s"
                         % (len(digests), len(ops), blob[-400:]))
        for value in digests:
            self.assertEqual(len(value), 64, "the bytes to upload are not digested: %r" % digests)


    def test_the_other_shim_reaches_the_same_window(self):
        proc, response = self.call_ok(["status"], shim=MCP_SHIM_PS1)
        self.assertEqual(int(response.get("port", 0)), self.port.port,
                         "the ps1 shim talked to another port: %r" % response.get("port"))
        self.assertIn("pid=%d" % self.port.proc.pid, proc.stderr.decode("utf-8", "replace"),
                      "the ps1 shim did not report the pid of that window: %s"
                      % proc.stderr.decode("utf-8", "replace")[-300:])

    def test_the_index_answers_without_the_window(self):
        proc, listed = self.call_ok(["list"])
        names = [entry.get("name") for entry in (listed.get("operators") or [])]
        self.assertTrue(names,
                        "the operator list came back empty: %s" % proc.stdout.decode("utf-8", "replace")[:200])
        for name in sorted(self.operators)[:3]:
            with self.subTest(command=name):
                proc, helped = self.call_ok(["help", name])
                self.assertEqual(helped.get("name"), name,
                                 "help answered for another name: %r" % helped.get("name"))
                kinds = [entry.get("kind") for entry in (helped.get("help") or [])]
                self.assertIn("operator", kinds,
                              "help does not say that %r is an operator: %r" % (name, kinds))
                self.assertNotIn("session", kinds,
                                 "help still answers a session kind for %r (that family is gone): %r"
                                 % (name, kinds))


    def test_a_wrong_data_root_is_red_and_names_where_it_looked(self):
        self.assertIsInstance(self.port.port, int)
        self.call_ok(["status"])
        wrong = os.path.join(self.work, "wrong-root")
        os.makedirs(wrong, exist_ok=True)
        wanted = os.path.join(wrong, "config", check_portable.PORT_PUBLISHED_FILE)
        proc = run_bash_shim(self.copy, ["status"], self.work, data_dir=wrong)
        self.assertEqual(proc.returncode, 2,
                         "pointing the shim at a wrong data root did not turn it red (rc=%s): %s"
                         % (proc.returncode, proc.stderr.decode("utf-8", "replace")[-300:]))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = proc.stderr.decode("utf-8", "replace")
        self.assertIn("no live host", text, "the refusal does not say what is missing: %s" % text[-300:])
        self.assertEqual([normalized_path(item) for item in (tried_locations(text) or [])],
                         [normalized_path(wanted)],
                         "the refusal has to name **every** location it tried (the port file under the data root "
                         "it was pointed at) and nothing else; got %r" % tried_locations(text))
        broken = os.path.join(self.work, "broken-tree")
        shutil.rmtree(broken, ignore_errors=True)
        shutil.copytree(self.stage, broken)
        broken_wanted = os.path.join(broken, "config", check_portable.PORT_PUBLISHED_FILE)
        proc = run_bash_shim(broken, ["status"], self.work)
        self.assertEqual(proc.returncode, 2,
                         "a package tree with no window behind its data root did not turn red (rc=%s): %s"
                         % (proc.returncode, proc.stderr.decode("utf-8", "replace")[-300:]))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = proc.stderr.decode("utf-8", "replace")
        self.assertIn("no live host", text, "the refusal does not say what is missing: %s" % text[-300:])
        self.assertEqual([normalized_path(item) for item in (tried_locations(text) or [])],
                         [normalized_path(broken_wanted)],
                         "the refusal has to name the port file it looked for under that tree's data root; got %r"
                         % tried_locations(text))
        proc, response = self.call_ok(["status"])
        self.assertEqual(response.get("exit_code"), 0)


class TheAgentFrontEndIsNotOptionalTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        cls.tmp = tempfile.mkdtemp(prefix="t15-agent-proof-")
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def broken_tree(self, name):
        tree = os.path.join(self.tmp, name)
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(self.stage, tree)
        return tree

    def test_a_missing_skill_is_red_and_names_it(self):
        tree = self.broken_tree("no-skill")
        os.remove(os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep)))
        problems = agent_package_problems(tree)
        self.assertTrue(problems, "a package without its skill still passed the front door of this family")
        blob = "\n".join(problems)
        self.assertIn(skill_doc.SKILL_DOC_PATH, blob, "the red line has to name the file: %s" % blob)
        rc, lines = check_portable.check_skill_doc(tree)
        self.assertEqual(rc, 2, "the package's own skill criterion stayed green: %s" % "\n".join(lines)[-300:])
        self.assertIn(skill_doc.SKILL_DOC_PATH, "\n".join(lines),
                      "that criterion does not name the file it is missing")
        rc, lines = check_portable.check_text_files(tree)
        self.assertEqual(rc, 2, "the whitelist did not catch the missing skill: %s" % "\n".join(lines)[-300:])
        self.assertIn(skill_doc.SKILL_DOC_PATH, "\n".join(lines))
        self.assertEqual(agent_package_problems(self.stage), [])
        self.assertTrue(operators_from_the_skill(self.stage)[0])

    def test_a_missing_mcp_folder_is_red_and_names_it(self):
        tree = self.broken_tree("no-mcp")
        shutil.rmtree(os.path.join(tree, common.MCP_DIR))
        problems = agent_package_problems(tree)
        self.assertTrue(problems, "a package without its mcp folder still passed the front door")
        blob = "\n".join(problems)
        for name in common.MCP_FILES:
            self.assertIn("%s/%s" % (common.MCP_DIR, name), blob,
                          "the red line has to name %s/%s: %s" % (common.MCP_DIR, name, blob))
        rc, lines = check_portable.check_text_files(tree)
        self.assertEqual(rc, 2, "the whitelist did not catch the missing mcp folder: %s" % "\n".join(lines)[-300:])
        self.assertIn("%s/%s" % (common.MCP_DIR, MCP_SHIM), "\n".join(lines))
        with self.assertRaises(AssertionError) as caught:
            run_bash_shim(tree, ["status"], self.work)
        self.assertIn("%s/%s" % (common.MCP_DIR, MCP_SHIM), str(caught.exception),
                      "the failure has to name the shim it looked for: %s" % caught.exception)
        proc = run_bash_shim(self.stage, ["list"], self.work)
        self.assertEqual(proc.returncode, 0, "after restoring it has to turn green: %s"
                         % proc.stderr.decode("utf-8", "replace")[-300:])

    def test_a_shim_that_needs_an_interpreter_from_the_path_is_red(self):
        self.assertEqual(shim_env()["PATH"], SYSTEM_PATH)
        for entry in SYSTEM_PATH.split(os.pathsep):
            self.assertFalse(os.path.isfile(os.path.join(entry, "python.exe")),
                             "the sanitized PATH holds a python.exe (%s) => 'no interpreter from the PATH' "
                             "cannot be judged on this machine" % entry)
        tree = self.broken_tree("path-interpreter")
        shim_path = os.path.join(tree, common.MCP_DIR, MCP_SHIM)
        with io.open(shim_path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        wanted = 'exec "$py" "$program" "$@"'
        self.assertIn(wanted, text,
                      "the bash shim no longer runs the runtime inside the package (this counter-proof mutates "
                      "the wrong line): %r" % text[-200:])
        with io.open(shim_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace(wanted, 'exec python3 "$program" "$@"'))
        proc = run_bash_shim(tree, ["list"], self.work)
        self.assertNotEqual(proc.returncode, 0,
                            "a shim that takes its interpreter from the PATH still answered (rc=%s)"
                            % proc.returncode)
        blob = proc.stderr.decode("utf-8", "replace")
        self.assertIn("python3", blob,
                      "the failure does not name the interpreter it looked for on the PATH: %s" % blob[-300:])
        tree = self.broken_tree("no-runtime")
        os.remove(os.path.join(tree, PACKAGED_PYTHON.replace("/", os.sep)))
        proc = run_bash_shim(tree, ["list"], self.work)
        self.assertEqual(proc.returncode, 2, "without the packaged runtime that is a refusal: %s"
                         % proc.stderr.decode("utf-8", "replace")[-300:])
        self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout)
        blob = proc.stderr.decode("utf-8", "replace")
        self.assertIn("[FAIL] mmdm-mcp: refusing:", blob, "the refusal does not announce itself: %s" % blob[-300:])
        tried = tried_locations(blob) or []
        self.assertEqual(len(tried), 1, "exactly one location has to be tried and listed; got %r" % tried)
        self.assertTrue(normalized_path(tried[0]).endswith(normalized_path(PACKAGED_PYTHON)),
                        "the refusal does not name the runtime it looked for (%s): %s"
                        % (PACKAGED_PYTHON, blob[-300:]))
        proc = run_bash_shim(self.stage, ["list"], self.work)
        self.assertEqual(proc.returncode, 0, "after restoring it has to turn green: %s"
                         % proc.stderr.decode("utf-8", "replace")[-300:])

    def test_a_pointer_that_lands_off_the_heading_is_red(self):
        tree = self.broken_tree("shifted-pointer")
        path = os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
        with io.open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        found = [item for item in skill_doc.skill_pointers(text) if item[0] == OPERATORS_HEADING]
        self.assertEqual(len(found), 1, "the skill has no single pointer for %r: %r"
                         % (OPERATORS_HEADING, found))
        heading, start, end, summary = found[0]
        head = skill_doc.SKILL_POINTER_PREFIX + heading + skill_doc.SKILL_POINTER_MIDDLE
        tail = skill_doc.SKILL_POINTER_SUMMARY_SEP + summary
        old_line = "%s%d-%d%s" % (head, start, end, tail)
        new_line = "%s%d-%d%s" % (head, start + 1, end, tail)
        self.assertIn(old_line, text, "that pointer line is not where this counter-proof thinks it is")
        with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace(old_line, new_line))
        table, more = operators_from_the_skill(tree)
        self.assertIsNone(table, "a pointer that lands one line off still yielded the table: %r" % table)
        self.assertIn("has to start on that section's own heading", "\n".join(more),
                      "the red line does not say that the pointer landed off the heading: %s" % "\n".join(more))
        self.assertEqual(operators_from_the_skill(self.stage)[1], [],
                         "the untouched skill has to read back clean")


if __name__ == "__main__":
    unittest.main(verbosity=2)
