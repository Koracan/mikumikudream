#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import shutil
import stat
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from gui_entries_support import PARAM_ROW, declared_params_of  # noqa: E402
from test_59_window_wiring import assert_one_accounting_line, run_raw, text_of  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402

# Windows 在改名或独占的那一刻会拒绝打开：读不到是这一刻读不到，不是一次观测
import test_70_atomic_bake_products as atomic_bake  # noqa: E402
from test_70_atomic_bake_products import (  # noqa: E402
    one_call, one_step, run_probe, steps, the_fixtures_opened,
)

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_END = 40
CLI_PRODUCT_NAME = "single-joint-pendulum_baked.vmd"

PROBE_ENTRY = "python"

TMP = tmp_root.tmp_dir("t63-export-baked-vmd")

ACTIONS = {
    "mmdm_action_new_project": ("mmdm_menu_file", "new_project", 0),
    "mmdm_action_import_pmx": ("mmdm_menu_file", "open_model", 0),
    "mmdm_action_import_vmd": ("mmdm_menu_file", "open_motion", 0),
    "mmdm_action_open_project": ("mmdm_menu_file", "open_project", 0),
    "mmdm_action_save_project": ("mmdm_menu_file", "save_project", 0),
    "mmdm_action_export_baked_vmd": ("mmdm_menu_file", "export_baked_vmd", 0),
    "mmdm_action_quit": ("mmdm_menu_file", "quit", 0),
    "mmdm_action_undo": ("mmdm_menu_edit", "undo", 0),
    "mmdm_action_redo": ("mmdm_menu_edit", "redo", 0),
    "mmdm_action_keypose": ("mmdm_menu_edit", "keypose", 0),
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "move_camera", 0),
    "mmdm_action_view_gizmo": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_grid": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_axes": ("mmdm_menu_view", "render_display", 0),
    #   票 02 加的两条预览格子动作 + 票 05 加的重置物理（票 02 漏更了这一份账，票 05 顺手改齐）。
    "mmdm_action_view_preview_export": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_preview_real_time": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_reset_physics": ("mmdm_menu_view", "reset_physics", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}

ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
DIALOG_LINE = re.compile(
    r"^\[DIALOG\] kind=(?P<kind>\S+) what='(?P<what>.*?)' filter='(?P<filter>.*?)' "
    r"source=(?P<source>\S+) path=(?P<path>.*)$")
PRODUCT = re.compile(r"the product (?P<bytes>\d+) bytes sha256=(?P<sha>[0-9a-f]{64})")
MOTION = re.compile(r"materialised (?P<bytes>\d+) bytes sha256=(?P<sha>[0-9a-f]{64}), the single encoder "
                    r"reproduce_motion; byte-for-byte identical to the source motion=(?P<same>[01])")
PARAMS = re.compile(r"\(arguments:(?P<params>.*?)\); the motion")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(relative):
    return atomic_bake.read_once(absolute(relative))[1][1]


def size_and_sha256_of(relative):
    return atomic_bake.read_once(absolute(relative))[1][:2]


def listing(relative):
    path = absolute(relative)
    if not os.path.isdir(path):
        return set()
    return set(os.listdir(path))


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    return TMP + "/" + name


def cli_exe():
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def run_cli(*argv, **kwargs):
    exe = kwargs.pop("exe", None) or cli_exe()
    if kwargs:
        raise TypeError("run_cli got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def cli_materialize_motion(model, motion, out):
    dump = work("cli-motion/materialize.json")
    os.makedirs(os.path.dirname(absolute(dump)), exist_ok=True)
    return run_cli("timeline_dump", "--output", dump, "--model", model, "--motion", motion,
                   "--profile", "none", "--scrub", "0", "--project-write-motion", out)


def cli_bake(model, motion, out_dir, start, end):
    shutil.rmtree(absolute(out_dir), ignore_errors=True)
    return run_cli("bake", "--model", model, "--motion", motion, "--output-dir", out_dir,
                   "--start", str(start), "--end", str(end), "--physics", "off")


def export_step(proc, index=None):
    return one_step(proc, index) if index is not None else steps(proc)[-1]


def product_fields(step):
    match = PRODUCT.search(step["message"])
    return None if match is None else match.groupdict()


def motion_fields(step):
    match = MOTION.search(step["message"])
    return None if match is None else match.groupdict()


def params_text(step):
    match = PARAMS.search(step["message"])
    return None if match is None else match.group("params")


def two_commands(model, motion, product, cli_dir, start, end):
    return ("  GUI : mmdm_gui.exe python --profile none --script <a script of three calls>\n"
            "        open_model(path=%s) / open_motion(path=%s) / export_baked_vmd(path=%s)\n"
            "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start %d --end %d --physics off"
            % (model, motion, product, model, motion, cli_dir, start, end))


def assert_exported_product(test, proc, product, expected_sha256, dir_before=None, source_sha=None,
                            note=""):
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["op"], "export_baked_vmd path=" + product,
                     "the last op is not this export: %s" % step["raw"])
    test.assertEqual(step["ok"], "1", "the export must report ok=1: %s\n%s" % (step["raw"], note))
    test.assertEqual(step["status"], "ok", step["raw"])
    fields = product_fields(step)
    test.assertIsNotNone(fields, "the outcome does not report the accounting of the product"
                             " (byte count + sha256): %s" % step["raw"])
    reported_bytes = int(fields["bytes"])
    reported_sha = fields["sha"]
    test.assertRegex(reported_sha, SHA256, "the self-reported sha256 is not 64 lower-case hex digits: %s"
                            % step["raw"])
    path = absolute(product)
    test.assertTrue(os.path.isfile(path),
                    "the product is **not on disk**: %s (expected sha256=%s)\n%s\n%s"
                    % (product, expected_sha256, note, blob[-4000:]))
    size, actual_sha = size_and_sha256_of(product)
    test.assertGreater(size, 0, "the product has 0 bytes (**an empty file is not green**): %s" % product)
    test.assertEqual(size, reported_bytes,
                     "it reports %d bytes, on disk there are %d bytes: %s" % (reported_bytes, size, step["raw"]))
    test.assertEqual(actual_sha, reported_sha,
                     "the self-reported sha256 differs from the one on disk: %s" % step["raw"])
    test.assertEqual(actual_sha, expected_sha256,
                     "the product of the GUI and the one of that CLI command are **not byte for byte\n  identical**:\n  GUI %s\n  CLI %s\n%s\n%s"
                     % (actual_sha, expected_sha256, note, step["raw"]))
    if source_sha:
        for relative, digest in source_sha.items():
            test.assertEqual(sha256_of(relative), digest,
                             "the export changed the source file: %s (this is the 'not one byte may move' of the"
                             " ticket): %s"
                             % (relative, step["raw"]))
    if dir_before is not None:
        after = listing(os.path.dirname(product))
        extra = sorted(after - dir_before)
        test.assertEqual(extra, [os.path.basename(product)],
                         "more than just the product turned up in the product directory (a leftover .part /"
                         " a manifest that landed in the wrong place?): %s\n%s"
                         % (extra, step["raw"]))
    return step


def run_probe_catching_nothing(*calls, **kwargs):
    """这些臂判的正是"拒绝要被点名、而且这一跑不许看着像绿的"：脚本不去接住它，于是这一跑以拒绝收场。"""
    return run_probe(*calls, catching=False, **kwargs)


def assert_named_refusal(test, proc, words=(), path=None, product=None, source_sha=None):
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["ok"], "0", "a failed action must report ok=0 (no silent success): %s" % step["raw"])
    test.assertEqual(step["status"], "refused", "a failed action must be refused by name: %s" % step["raw"])
    test.assertNotEqual(proc.returncode, 0, "it was refused by name, yet rc=0 (a failure must not look green):\n%s" % blob)
    for word in words:
        test.assertIn(word, step["message"],
                      "the refusal text does not contain %r (it has to name the file + the reason + what to do): %s"
                      % (word, step["raw"]))
    if path is not None:
        test.assertIn(path, step["message"], "the refusal text does not contain that path %r: %s"
                      % (path, step["raw"]))
    if product is not None:
        test.assertFalse(os.path.exists(absolute(product)), "the failure left a half product behind: %s" % product)
        test.assertFalse(os.path.exists(absolute(product + ".part")),
                         "the failure left a temporary file behind: %s.part" % product)
    if source_sha:
        for relative, digest in source_sha.items():
            test.assertEqual(sha256_of(relative), digest, "the refused export touched the source file: %s" % relative)
    return step

class ProductMatchesTheCliByteForByteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.product = work("one/gui-product.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.cli_dir = TMP + "/cli-out"
        cls.dir_before = listing(TMP + "/one")
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.proc = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.product))
        cls.blob = text_of(cls.proc)
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.cli_dir, 0, FIXTURE_END)
        cls.cli_product = cls.cli_dir + "/" + CLI_PRODUCT_NAME
        cls.cli_size, cls.cli_sha = (size_and_sha256_of(cls.cli_product)
                                     if os.path.isfile(absolute(cls.cli_product)) else (0, ""))
        cls.note = two_commands(FIXTURE_MODEL, FIXTURE_MOTION, cls.product, cls.cli_dir, 0, FIXTURE_END)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_cli_bake_is_green_and_wrote_its_own_product(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        self.assertTrue(os.path.isfile(absolute(self.cli_product)), text_of(self.cli))
        self.assertRegex(self.cli_sha, SHA256, text_of(self.cli))

    def test_the_gui_product_is_byte_identical_to_the_cli_product(self):
        step = assert_exported_product(self, self.proc, self.product, self.cli_sha,
                                       dir_before=self.dir_before, source_sha=self.source_sha,
                                       note=self.note)
        fields = product_fields(step)
        print("[T63] GUI product %s %s bytes sha256=%s" % (self.product, fields["bytes"], fields["sha"]))
        print("[T63] CLI product %s %s bytes sha256=%s"
              % (self.cli_product, self.cli_size, self.cli_sha))
        print("[T63] the same sha256=%s (the two commands:\n%s)" % (self.cli_sha, self.note))

    def test_the_source_pmx_and_vmd_are_untouched(self):
        for relative, digest in self.source_sha.items():
            self.assertEqual(sha256_of(relative), digest, "the source file was changed: %s" % relative)

    def test_only_the_product_landed_in_the_product_directory(self):
        extra = sorted(listing(TMP + "/one") - self.dir_before)
        self.assertEqual(extra, [os.path.basename(self.product)],
                         "more than just the product turned up in the product directory: %s" % extra)
        self.assertFalse(os.path.exists(absolute(self.product + ".part")), "a .part was left behind")

    def test_the_outcome_reports_the_operator_entry_and_the_parameter_semantics(self):
        step = export_step(self.proc)
        self.assertIn('run_operator("bake")', step["message"], step["raw"])
        params = params_text(step)
        self.assertIsNotNone(params, step["raw"])
        for expected in ("model='%s'" % FIXTURE_MODEL, "physics='off'", "start='0'",
                         "end='%d'" % FIXTURE_END, "motion='", "output-dir='" ):
            self.assertIn(expected, params, "the parameters do not contain %r: %s" % (expected, params))
        self.assertEqual(step["state_fields"]["has_motion"], "1", step["raw"])

    def test_the_motion_handed_to_the_operator_is_the_session_motion_byte_for_byte(self):
        fields = motion_fields(export_step(self.proc))
        self.assertIsNotNone(fields, export_step(self.proc)["raw"])
        self.assertEqual(fields["same"], "1", "the session motion of the fixture should reproduce the source"
                         " VMD byte for byte: %s" % fields)
        self.assertEqual(fields["sha"], sha256_of(FIXTURE_MOTION),
                         "the materialised motion is not the same batch of bytes as the source VMD: %s" % fields)
        self.assertGreater(int(fields["bytes"]), 0, fields)

    def test_the_operator_own_log_lines_are_printed_verbatim(self):
        lines = [line for line in self.blob.splitlines() if line.startswith("[INFO] bake:")]
        self.assertGreaterEqual(len(lines), 5, "the [INFO] lines of the operator were not printed:\n%s" % self.blob)
        wrote = [line for line in lines if "wrote" in line and "_baked.vmd" in line]
        self.assertTrue(wrote, "the 'wrote' line of the operator was not printed:\n%s" % "\n".join(lines))
        self.assertIn(self.cli_sha, wrote[0], "the sha256 the operator reports differs from the one on"
                         " disk / from the CLI: %s" % wrote[0])

    def test_the_status_bar_reports_the_product_path_and_its_byte_count(self):
        status = None
        for line in self.proc.stdout.splitlines():
            match = STATUS_LINE.match(line.strip())
            if match is not None:
                status = match.groupdict()
        self.assertIsNotNone(status, self.blob)
        self.assertTrue(status["statusbar"].startswith("session:"),
                        "on success the status bar still starts with the session state line (the contract of"
                         " ticket 01 stays): %s" % status)
        fields = product_fields(export_step(self.proc))
        self.assertIn(self.product, status["statusbar"], status)
        self.assertIn(fields["bytes"] + " bytes", status["statusbar"], status)
        self.assertIn(self.cli_sha, status["statusbar"], status)

    def test_the_menu_item_goes_through_the_same_command_with_an_injected_answer(self):
        product = work("one/from-menu.vmd")
        proc = run_probe(*the_fixtures_opened(),
                         one_call("trigger_action", action="mmdm_action_export_baked_vmd"),
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = export_step(proc)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        assert_one_accounting_line(self, step, account=1,
                                   why="an export really acts on the session: %s" % step["raw"])
        self.assertEqual(sha256_of(product), self.cli_sha,
                         "the product of the menu entry differs from the one of the CLI:\n%s" % step["raw"])
        self.assertFalse(os.path.exists(absolute(product + ".part")), "a .part was left behind")
        dialogs = [line for line in blob.splitlines() if line.startswith("[DIALOG]")]
        self.assertEqual(len(dialogs), 1, blob)
        self.assertIn("kind=export-baked-vmd", dialogs[0], dialogs[0])
        self.assertIn("*.vmd", dialogs[0], dialogs[0])

class ProjectSessionExportsTheSameBytesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = work("session.project.json")
        seed = run_probe(*the_fixtures_opened(), one_call("set_frame", frame=5),
                         one_call("save_project", path=cls.project))
        if seed.returncode != 0:
            raise AssertionError("cannot produce the project file that 'open project' needs:\n%s" % text_of(seed))
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.from_project = work("from-project.vmd")
        cls.direct = work("direct.vmd")
        cls.proc_project = run_probe(one_call("open_project", path=cls.project),
                                     one_call("export_baked_vmd", path=cls.from_project))
        cls.proc_direct = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.direct))
        cls.cli_dir = TMP + "/cli-out-project"
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.cli_dir, 0, FIXTURE_END)
        cls.cli_product = cls.cli_dir + "/" + CLI_PRODUCT_NAME
        cls.cli_sha = size_and_sha256_of(cls.cli_product)[1] if os.path.isfile(absolute(cls.cli_product)) else ""
        cls.note = two_commands(FIXTURE_MODEL, FIXTURE_MOTION, cls.from_project, cls.cli_dir,
                                0, FIXTURE_END)

    def test_both_paths_are_green(self):
        self.assertEqual(self.proc_project.returncode, 0, text_of(self.proc_project))
        self.assertEqual(self.proc_direct.returncode, 0, text_of(self.proc_direct))
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))

    def test_the_project_session_export_is_byte_identical_to_the_cli_product(self):
        assert_exported_product(self, self.proc_project, self.from_project, self.cli_sha,
                                source_sha=self.source_sha, note=self.note)

    def test_the_two_gui_paths_agree_byte_for_byte(self):
        first = sha256_of(self.from_project)
        second = sha256_of(self.direct)
        self.assertEqual(first, second,
                         "the bytes exported by the project-file path and by the model+motion path differ:\n"
                         "  project %s\n  direct %s\n%s\n%s"
                         % (first, second, export_step(self.proc_project)["raw"],
                            export_step(self.proc_direct)["raw"]))
        self.assertEqual(first, self.cli_sha, "both GUI paths differ from the product of the CLI: %s" % first)

    def test_the_project_session_names_the_resolved_model_and_still_calls_the_operator_entry(self):
        step = export_step(self.proc_project)
        params = params_text(step)
        self.assertIsNotNone(params, step["raw"])
        self.assertIn("physics='off'", params, params)
        self.assertIn("single-joint-pendulum.pmx", params, params)
        self.assertIn('run_operator("bake")', step["message"], step["raw"])
        self.assertEqual(step["state_fields"]["from_project"], "1", step["raw"])
        fields = motion_fields(step)
        self.assertIsNotNone(fields, step["raw"])
        self.assertEqual(fields["sha"], sha256_of(FIXTURE_MOTION),
                         "the motion materialised by the project-file path differs from the source VMD (the same"
                          " input has to give the same batch of bytes): %s" % fields)


class FailurePathsTest(unittest.TestCase):
    def setUp(self):
        self.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                           FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}

    def test_without_a_session_is_refused_by_name(self):
        product = work("no-session.vmd")
        proc = run_probe_catching_nothing(one_call("export_baked_vmd", path=product))
        step = assert_named_refusal(self, proc, words=("carries no scene", "no session to act on"),
                                    product=product, source_sha=self.source_sha)
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        self.assertEqual(step["state_fields"]["has_session"], "0", step["raw"])

    def test_without_a_motion_is_refused_by_name(self):
        product = work("no-motion.vmd")
        proc = run_probe_catching_nothing(one_call("open_model", path=FIXTURE_MODEL), one_call("export_baked_vmd", path=product))
        step = assert_named_refusal(self, proc, words=("has no motion yet",), product=product,
                                    source_sha=self.source_sha)
        self.assertEqual(step["state_fields"]["has_model"], "1", step["raw"])
        self.assertEqual(step["state_fields"]["has_motion"], "0", step["raw"])

    def test_a_target_directory_that_does_not_exist_is_refused_by_name(self):
        missing_dir = TMP + "/no-such-dir-anywhere"
        shutil.rmtree(absolute(missing_dir), ignore_errors=True)
        product = missing_dir + "/half.vmd"
        proc = run_probe_catching_nothing(*the_fixtures_opened(), one_call("export_baked_vmd", path=product))
        assert_named_refusal(self, proc, words=("DIRECTORY", "does not exist", "NO half product"), path=product,
                             product=product, source_sha=self.source_sha)
        self.assertFalse(os.path.isdir(absolute(missing_dir)),
                         "this layer must not create directories on the user's behalf: %s" % missing_dir)

    def test_a_target_that_is_a_directory_is_refused_by_name(self):
        product = work("target-is-a-dir.vmd")
        os.makedirs(absolute(product), exist_ok=True)
        proc = run_probe_catching_nothing(*the_fixtures_opened(), one_call("export_baked_vmd", path=product))
        assert_named_refusal(self, proc, words=("DIRECTORY", "cannot write"), path=product,
                             source_sha=self.source_sha)
        self.assertTrue(os.path.isdir(absolute(product)), "the refused export touched that directory: %s" % product)
        self.assertEqual(os.listdir(absolute(product)), [], "the refused export wrote something into that directory")

    def test_a_target_that_cannot_be_written_is_refused_and_leaves_nothing(self):
        product = work("read-only.vmd")
        with open(absolute(product), "wb") as handle:
            handle.write(b"preexisting bytes that must survive a refused export")
        before = sha256_of(product)
        os.chmod(absolute(product), stat.S_IREAD)
        try:
            proc = run_probe_catching_nothing(*the_fixtures_opened(), one_call("export_baked_vmd", path=product))
            step = assert_named_refusal(self, proc, words=("NO half product is left",), path=product,
                                        source_sha=self.source_sha)
            self.assertEqual(sha256_of(product), before,
                             "the refused export changed the file that was already there: %s" % step["raw"])
        finally:
            os.chmod(absolute(product), stat.S_IWRITE | stat.S_IREAD)
        self.assertFalse(os.path.exists(absolute(product + ".part")), "a .part temporary file was left behind")

    def test_a_target_directory_that_does_not_exist_is_refused_by_the_dialog_wrapper_too(self):
        missing_dir = TMP + "/wrapper-no-such-dir"
        shutil.rmtree(absolute(missing_dir), ignore_errors=True)
        product = missing_dir + "/half.vmd"
        proc = run_probe_catching_nothing(*the_fixtures_opened(), one_call("export_baked_vmd", path=""),
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        step = assert_named_refusal(self, proc, words=("file dialog", "DIRECTORY", "does not exist"), path=product,
                                    product=product, source_sha=self.source_sha)
        dialogs = [line for line in text_of(proc).splitlines() if line.startswith("[DIALOG]")]
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertIn("kind=export-baked-vmd", dialogs[0], dialogs[0])
        self.assertIn("source=queue-rejected", dialogs[0], dialogs[0])
        self.assertFalse(os.path.isdir(absolute(missing_dir)), missing_dir)
        self.assertEqual(step["state_fields"]["has_motion"], "1", step["raw"])

    def test_an_empty_answer_queue_is_a_named_refusal(self):
        proc = run_probe_catching_nothing(*the_fixtures_opened(),
                         one_call("trigger_action", action="mmdm_action_export_baked_vmd"),
                         env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        step = assert_named_refusal(self, proc, words=("is EMPTY", "silently taken for the user cancelling"),
                                    source_sha=self.source_sha)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        assert_one_accounting_line(self, step, account=1, why=step["raw"])

    def test_a_headless_menu_click_without_an_injection_refuses_by_name(self):
        proc = run_probe_catching_nothing(*the_fixtures_opened(),
                         one_call("trigger_action", action="mmdm_action_export_baked_vmd"))
        step = assert_named_refusal(self, proc, words=("$MMDM_FILE_DIALOG_ANSWERS", "platform=offscreen",
                                                       "a modal dialog is NEVER shown"),
         source_sha=self.source_sha)
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        assert_one_accounting_line(self, step, account=1, why=step["raw"])

def parameter_set_problems(wanted, got, what):
    """帮助报出来的参数集合与入口声明的那一份：两个方向都点名。"""
    problems = []
    for missing in sorted(set(wanted) - set(got)):
        problems.append("%s: declared but not rendered by its help: --%s" % (what, missing))
    for extra in sorted(set(got) - set(wanted)):
        problems.append("%s: rendered by its help but not declared: --%s" % (what, extra))
    return problems


def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


class ReadsProductsBackThroughTheOneImplementationTest(unittest.TestCase):

    def write_product(self, name, payload):
        relative = work(name)
        os.makedirs(os.path.dirname(absolute(relative)), exist_ok=True)
        with open(absolute(relative), "wb") as handle:
            handle.write(payload)
        return relative

    def test_the_read_back_is_the_one_implementation_not_a_copy(self):
        payload = b"read back through the one implementation"
        relative = self.write_product("read-back/one-implementation.vmd", payload)
        calls = []
        original = atomic_bake.read_once

        def recording(path, with_blob=False):
            calls.append(path)
            return original(path, with_blob)

        atomic_bake.read_once = recording
        try:
            digest = sha256_of(relative)
        finally:
            atomic_bake.read_once = original
        self.assertEqual(calls, [absolute(relative)],
                         "that read-back did not go through the one implementation (it has its own copy of the"
                          " reading): it read %s" % calls)
        self.assertEqual(digest, hashing.sha256_bytes(payload), "what came back is not the digest of that batch of bytes")

    def test_the_read_back_is_one_read_and_a_denial_is_named(self):
        relative = self.write_product("read-back/held-open.vmd", b"held open for the whole read back")
        path = absolute(relative)
        token = atomic_bake.hold_open(path)
        calls = []
        original = atomic_bake.observe_product

        def counting(observed_path, with_blob=False):
            calls.append(observed_path)
            return original(observed_path, with_blob)

        try:
            with self.assertRaises(OSError, msg="the injection did not take effect: the file was still"
                                         " readable while it was held open %s" % relative):
                open(path, "rb").close()
            atomic_bake.observe_product = counting
            with self.assertRaises(AssertionError) as caught:
                sha256_of(relative)
        finally:
            atomic_bake.observe_product = original
            atomic_bake.release(token)
        message = str(caught.exception)
        self.assertEqual(calls, [path],
                         "the read back looked %d time(s) at %s: that is a retry loop again" % (len(calls), path))
        self.assertIn(path, message, "the naming does not contain that path: %s" % message)
        self.assertIn("could not be read", message,
                      "the read back did not say it could not read it (the denial was swallowed): %s" % message)

    def test_a_product_the_export_reported_but_is_not_there_is_red_by_its_own_name(self):
        relative = work("read-back/never-there.vmd")
        os.makedirs(os.path.dirname(absolute(relative)), exist_ok=True)
        path = absolute(relative)
        with self.assertRaises(AssertionError) as caught:
            sha256_of(relative)
        message = str(caught.exception)
        self.assertIn(path, message, "the naming does not contain that path: %s" % message)
        self.assertIn("NOT on disk at all", message,
                      "a path that holds nothing at all was not named as such: %s" % message)


class ContractTest(unittest.TestCase):
    def test_the_action_ledger_only_changed_the_one_ticket_number(self):
        proc = run_probe(one_call("trigger_action", action="mmdm_action_new_project"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = action_lines(proc)
        expected = set(ACTIONS)
        self.assertEqual(expected - set(found), set(),
                         "these actions are missing from the window: %s\n%s" % (sorted(expected - set(found)), blob))
        self.assertEqual(set(found) - expected, set(),
                         "the window has these extra actions (the list of this file has to keep up): %s\n%s"
                         % (sorted(set(found) - expected), blob))
        for name, fields in found.items():
            menu, command, ticket = ACTIONS[name]
            self.assertEqual(fields["menu"], menu, "%s is wired to the wrong menu: %s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s is wired to the wrong command: %s" % (name, fields))
            self.assertEqual(int(fields["ticket"]), ticket, "the ticket ledger of %s is wrong: %s" % (name, fields))
            self.assertNotIn("（票", fields["label"],
                             "the display text of %s still carries a fossilised suffix: %s"
                             % (name, fields))
        self.assertEqual(len([n for n, s in ACTIONS.items() if s[2] == 0]), 23,
                         "every entry of the action ledger must be ticket=0 by now (the old 16 plus align-session-camera,"
                         " the two preview cells, reset physics and the two import entries)")
        export_baked = found["mmdm_action_export_baked_vmd"]
        self.assertEqual("mmdm_action_export_baked_vmd", export_baked["objectName"], blob)
        self.assertEqual("export_baked_vmd", export_baked["command"], blob)
        self.assertEqual("0", export_baked["ticket"], blob)
        self.assertEqual("mmdm_menu_file", export_baked["menu"], blob)
        self.assertNotIn("（票", export_baked["label"], blob)

    def test_the_smoke_test_contract_is_untouched(self):
        proc = run_raw("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        names = ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")
        self.assertTrue(all(n in blob for n in names),
                        "all four menus are there by objectName (the interface wording goes through the language"
                        " catalogue, the criterion does not judge phrasing): %s" % blob)
        self.assertFalse(all(n in blob.replace("mmdm_menu_help", "") for n in names),
                         "after pulling out mmdm_menu_help this verdict is still green => it has no teeth")

    def test_the_entry_help_renders_the_parameter_set_the_entry_declares(self):
        declared = declared_params_of(PROBE_ENTRY)
        self.assertTrue(declared, "the entry table declares no parameter for %r: this criterion would read"
                                  " nothing" % PROBE_ENTRY)
        helped = text_of(run_raw("--help", PROBE_ENTRY))
        printed = [match.group("name").lstrip("-") for line in helped.splitlines()
                   for match in (PARAM_ROW.match(line),) if match is not None]
        problems = parameter_set_problems(declared, printed, "the entry %r" % PROBE_ENTRY)
        self.assertEqual(problems, [], "\n".join(problems))
        trimmed = [name for name in declared if name != declared[0]]
        self.assertIn(declared[0], "\n".join(parameter_set_problems(trimmed, printed, "a doctored table")),
                      "dropping one of the declared names from the table went green: this check has no teeth")

    def test_the_entry_documents_exactly_the_parameters_it_declares_and_the_removed_name_is_not_a_listed_entry(self):
        #  这一条原本判的是"入口自己的帮助里写着那套动词语法、而用户看的那份帮助里没有"。动词串已经删了（票 12），
        #  同一件事今天落在声明上：这个入口帮助里报的参数集合就是它声明的那些；而那个被并掉的入口名不该还留在清单里。
        helped = text_of(run_raw("--help", "python"))
        rendered = set(re.findall(r"^\s+--([a-z0-9-]+)", helped, re.MULTILINE))
        declared = set(declared_params_of("python"))
        self.assertEqual(declared - rendered, set(),
                         "the own help of this entry does not document every parameter it declares: %s\n%s"
                         % (sorted(declared - rendered), helped))
        self.assertEqual(rendered - declared, set(),
                         "the own help of this entry documents a parameter it does not declare: %s\n%s"
                         % (sorted(rendered - declared), helped))
        listed = text_of(run_raw("--help"))
        self.assertNotIn("window_probe", listed,
                         "an entry name that was merged away is still in the user-facing list:\n%s" % listed)

    def test_a_parameter_the_entry_does_not_declare_is_refused_by_name_and_nothing_runs(self):
        proc = run_raw(PROBE_ENTRY, "--no-such-parameter", "text")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--no-such-parameter", blob,
                      "the refusal does not name the parameter it does not have, so a reader cannot tell a"
                      " typo from a missing feature:\n%s" % blob)
        self.assertNotIn("[STEP]", proc.stdout or "",
                         "a command line naming a parameter this entry does not declare still ran something:\n%s"
                         % blob)

    def test_the_export_action_is_wired_and_logs_exactly_one_line(self):
        product = work("contract/menu.vmd")
        os.makedirs(os.path.dirname(absolute(product)), exist_ok=True)
        proc = run_probe(*the_fixtures_opened(),
                         one_call("trigger_action", action="mmdm_action_export_baked_vmd"),
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = export_step(proc)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        self.assertEqual(step["ok"], "1", step["raw"])
        assert_one_accounting_line(self, step, account=1, why=step["raw"])
        self.assertTrue(os.path.isfile(absolute(product)), blob)


class RealAssetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.source_sha = {cls.model: sha256_of(cls.model), cls.motion: sha256_of(cls.motion)}
        cls.product = work("real/gui-real.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.proc = run_probe(one_call("open_model", path=cls.model), one_call("open_motion", path=cls.motion),
                             one_call("export_baked_vmd", path=cls.product))
        cls.blob = text_of(cls.proc)
        step = export_step(cls.proc)
        cls.end = int(step["state_fields"]["end"])
        cls.motion_fields = motion_fields(step) or {}
        cls.materialized = TMP + "/real/session-motion.vmd"
        os.makedirs(os.path.dirname(absolute(cls.materialized)), exist_ok=True)
        cls.materialize = cli_materialize_motion(cls.model, cls.motion, cls.materialized)
        cls.cli_dir = TMP + "/real-cli-out"
        cls.cli = cli_bake(cls.model, cls.materialized, cls.cli_dir, 0, cls.end)
        cls.cli_product = cls.cli_dir + "/miku_baked.vmd"
        cls.cli_size, cls.cli_sha = (size_and_sha256_of(cls.cli_product)
                                     if os.path.isfile(absolute(cls.cli_product)) else (0, ""))

    def test_the_gui_probe_is_green_and_reports_the_real_asset(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        step = export_step(self.proc)
        self.assertEqual(step["state_fields"]["bones"], "206", step["raw"])
        self.assertEqual(step["state_fields"]["model"], "Tda式ミク・アペンド", step["raw"])
        self.assertGreater(self.end, 7000, step["raw"])

    def test_the_cli_materializes_the_same_motion_bytes_the_gui_handed_over(self):
        self.assertEqual(self.materialize.returncode, 0, text_of(self.materialize))
        self.assertTrue(os.path.isfile(absolute(self.materialized)), text_of(self.materialize))
        self.assertNotEqual(self.motion_fields, {}, self.blob)
        materialized_sha = sha256_of(self.materialized)
        self.assertEqual(materialized_sha, self.motion_fields["sha"],
                         "the motion materialised by the CLI is not the same batch of bytes as the one the GUI"
                         " handed to the operator:\n  CLI %s\n  GUI %s"
                         % (materialized_sha, self.motion_fields["sha"]))

    def test_the_real_export_is_byte_identical_to_the_cli_product(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        note = ("  GUI : mmdm_gui.exe python --profile none --script <a script of three calls>\n"
                "        open_model(path=%s) / open_motion(path=%s) / export_baked_vmd(path=%s)\n"
                "  CLI : mmdm.exe timeline_dump --output <dump.json> --model %s --motion %s --profile none \\\n"
                "                     --scrub 0 --project-write-motion %s   (materialises the same motion bytes)\n"
                "        mmdm.exe bake --model %s --motion %s --output-dir %s --start 0 --end %d --physics off"
                % (self.model, self.motion, self.product, self.model, self.motion, self.materialized,
                   self.model, self.materialized, self.cli_dir, self.end))
        step = assert_exported_product(self, self.proc, self.product, self.cli_sha,
                                       source_sha=self.source_sha, note=note)
        print("[T63] real assets: GUI %s bytes sha256=%s == CLI %s bytes sha256=%s"
              % (product_fields(step)["bytes"], product_fields(step)["sha"],
                 self.cli_size, self.cli_sha))


def repo_relative(path):
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


if __name__ == "__main__":
    unittest.main(verbosity=2)
