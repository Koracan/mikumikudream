#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import contextlib
import io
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
from test_59_window_wiring import (  # noqa: E402
    assert_one_accounting_line, run_probe, run_raw, text_of, steps, one_step,
)
from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402

# 产物是「写完立刻读回来」读的，而 Windows 在改名 / 独占的那一刻会拒绝打开：读不到是这一刻
# 读不到，不是一次观测。这条读回只有一份实现，住在那份烘焙产物模块里；这里用的是那一份，
# 不再抄第二份 —— 否则下一次「判决随负载翻转」会在另一个文件里重演。
import test_70_atomic_bake_products as atomic_bake  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_END = 40
CLI_PRODUCT_NAME = "single-joint-pendulum_baked.vmd"

#   那一族 op 语法的两个**切法标记**：帮助里那一段的小标题，与解析期拒绝里那句"语法："。
#   判据从渲染出来的那段文本里切，不从源码里读（"渲染的不是那一份"要当场被抓到）。
GRAMMAR_HEADING = "op grammar (one --op per operation, run in the order given):"
REFUSAL_GRAMMAR_MARK = ". Syntax:"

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
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_viewport", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_timeline", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panels", 0),
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "align_camera", 0),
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
    return atomic_bake.read_back(absolute(relative))[1][1]


def size_and_sha256_of(relative):
    # 字节数与摘要取自**同一次**读：产物正在被换掉时，两次读各自撞一次窗口。
    return atomic_bake.read_back(absolute(relative))[1][:2]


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
    timeout = kwargs.pop("timeout", 1800)
    exe = kwargs.pop("exe", None) or cli_exe()
    if kwargs:
        raise TypeError("run_cli got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env, cwd=ROOT)


def cli_materialize_motion(model, motion, out):
    dump = work("cli-motion/materialize.json")
    os.makedirs(os.path.dirname(absolute(dump)), exist_ok=True)
    return run_cli("timeline_dump", "--output", dump, "--model", model, "--motion", motion,
                   "--profile", "none", "--scrub", "0", "--project-write-motion", out,
                   exe=gui_environment().exe)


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
    return ("  GUI : mmdm_gui.exe window_probe --profile none --op open-model:%s \\\n"
            "                     --op open-motion:%s --op export-baked-vmd:%s\n"
            "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start %d --end %d --physics off"
            % (model, motion, product, model, motion, cli_dir, start, end))


def assert_exported_product(test, proc, product, expected_sha256, dir_before=None, source_sha=None,
                            note=""):
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["op"], "export-baked-vmd:" + product,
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
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "export-baked-vmd:" + cls.product)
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
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd",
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
        seed = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, "frame:5",
                         "save-project:" + cls.project)
        if seed.returncode != 0:
            raise AssertionError("cannot produce the project file that 'open project' needs:\n%s" % text_of(seed))
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.from_project = work("from-project.vmd")
        cls.direct = work("direct.vmd")
        cls.proc_project = run_probe("open-project:" + cls.project,
                                     "export-baked-vmd:" + cls.from_project)
        cls.proc_direct = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                                    "export-baked-vmd:" + cls.direct)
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
        proc = run_probe("export-baked-vmd:" + product)
        step = assert_named_refusal(self, proc, words=("no session yet",), product=product,
                                    source_sha=self.source_sha)
        self.assertEqual(step["state_fields"]["has_session"], "0", step["raw"])

    def test_without_a_motion_is_refused_by_name(self):
        product = work("no-motion.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "export-baked-vmd:" + product)
        step = assert_named_refusal(self, proc, words=("has no motion yet",), product=product,
                                    source_sha=self.source_sha)
        self.assertEqual(step["state_fields"]["has_model"], "1", step["raw"])
        self.assertEqual(step["state_fields"]["has_motion"], "0", step["raw"])

    def test_a_target_directory_that_does_not_exist_is_refused_by_name(self):
        missing_dir = TMP + "/no-such-dir-anywhere"
        shutil.rmtree(absolute(missing_dir), ignore_errors=True)
        product = missing_dir + "/half.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product)
        assert_named_refusal(self, proc, words=("DIRECTORY", "does not exist", "NO half product"), path=product,
                             product=product, source_sha=self.source_sha)
        self.assertFalse(os.path.isdir(absolute(missing_dir)),
                         "this layer must not create directories on the user's behalf: %s" % missing_dir)

    def test_a_target_that_is_a_directory_is_refused_by_name(self):
        product = work("target-is-a-dir.vmd")
        os.makedirs(absolute(product), exist_ok=True)
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product)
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
            proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "export-baked-vmd:" + product)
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
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:",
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
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        step = assert_named_refusal(self, proc, words=("is EMPTY", "silently taken for the user cancelling"),
                                    source_sha=self.source_sha)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        assert_one_accounting_line(self, step, account=1, why=step["raw"])

    def test_a_headless_menu_click_without_an_injection_refuses_by_name(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd")
        step = assert_named_refusal(self, proc, words=("$MMDM_FILE_DIALOG_ANSWERS", "platform=offscreen",
                                                       "a modal dialog is NEVER shown"),
         source_sha=self.source_sha)
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        assert_one_accounting_line(self, step, account=1, why=step["raw"])

def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


class ReadsProductsBackThroughTheOneImplementationTest(unittest.TestCase):
    """本模块的读回就是那一份实现，不是副本：同一个函数、同一套重试、同一个上界与同一条点名。"""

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
        original = atomic_bake.read_back

        def recording(path, with_blob=False):
            calls.append(path)
            return original(path, with_blob)

        atomic_bake.read_back = recording
        try:
            digest = sha256_of(relative)
        finally:
            atomic_bake.read_back = original
        self.assertEqual(calls, [absolute(relative)],
                         "that read-back did not go through the one implementation (it has its own copy of the"
                          " reading): it read %s" % calls)
        self.assertEqual(digest, hashing.sha256_bytes(payload), "what came back is not the digest of that batch of bytes")

    def test_a_product_that_is_unreadable_for_a_moment_is_read_back_anyway(self):
        payload = bytes(range(256)) * 16
        relative = self.write_product("read-back/held-for-a-moment.vmd", payload)
        path = absolute(relative)
        token = atomic_bake.hold_open(path)
        original = atomic_bake.observe_product
        state = {"denials": 0, "released": False}

        # 松手由「真的读不到」驱动，不看时钟：注入的窗口是一处构造出来的现场，不是一次赛跑。
        def let_go_on_the_third_denial(observed_path, with_blob=False):
            observation = original(observed_path, with_blob)
            if observation[0] == atomic_bake.OBSERVED_UNREADABLE:
                state["denials"] += 1
                if state["denials"] == 3:
                    atomic_bake.release(token)
                    state["released"] = True
            return observation

        transcript = io.StringIO()
        try:
            with self.assertRaises(OSError, msg="the injection did not take effect: the file was still"
                                         " readable while it was held open %s" % relative):
                open(path, "rb").close()
            atomic_bake.observe_product = let_go_on_the_third_denial
            with contextlib.redirect_stdout(transcript):
                digest = sha256_of(relative)
        finally:
            atomic_bake.observe_product = original
            if not state["released"]:
                atomic_bake.release(token)
        self.assertEqual(state["denials"], 3,
                         "the injected window did not take effect: not all three reads while it was held open"
                         " were unreadable (%d of them)" % state["denials"])
        self.assertEqual(digest, hashing.sha256_bytes(payload), "hold for a while and read back, and it is not that batch of bytes")
        self.assertIn(path, transcript.getvalue(), "after the retry it did not report that path in the output (the unreadable was swallowed silently)")
        self.assertIn("was unreadable", transcript.getvalue(), "after the retry it did not report it in the output (the unreadable was swallowed silently)")

    def test_a_product_that_never_comes_back_is_red_by_its_own_name(self):
        relative = self.write_product("read-back/never-comes-back.vmd", b"held for the whole read back")
        path = absolute(relative)
        token = atomic_bake.hold_open(path)
        try:
            with self.assertRaises(AssertionError) as caught:
                sha256_of(relative)
        finally:
            atomic_bake.release(token)
        message = str(caught.exception)
        self.assertIn("产物长时间读不回来", message,
                      "when it cannot be read back it did not use its own name: %s" % message)
        self.assertIn(path, message, "the naming does not contain that path: %s" % message)
        self.assertIn("上界", message, "the verdict does not contain the bound: %s" % message)


class ContractTest(unittest.TestCase):
    def test_the_action_ledger_only_changed_the_one_ticket_number(self):
        proc = run_probe("trigger:mmdm_action_new_project")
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
        #   20 = 19 + 1, both halves measured commit by commit (git log -G on this file, short shas):
        #     * the 19: 14 (gui-wiring 05, 78e8df7b) -> 15 (the physics-preview row, gui-wiring 09, 48b721b7)
        #       -> 16 (the align-session-camera row, gui-wiring 10, 51b73c2e) -> 19 (real-time-preview 05,
        #       64cb775a: the two preview cells landed in real-time-preview 04, cff1a9be, and this module
        #       caught up with them in that same commit, together with reset physics);
        #     * the +1: the menu rewiring that split 'import PMX . VMD' into two rows (open_model /
        #       open_motion, session-command-layer-removal 06, cbc15fd0). That ticket brought test_59 / 60 /
        #       64 / 82 along and missed this module (and test_61 / test_62); test_66 caught up in that
        #       feature's ticket 08 (66cabea9) and these three caught up on green/full-tier. This criterion
        #       counts that the list is still the same one, so it should have gone red right then.
        #   the same list and the same number as the other ledgers (test_59/60/61/62/64/66/82).
        self.assertEqual(len([n for n, s in ACTIONS.items() if s[2] == 0]), 20,
                         "every entry of the action ledger must be ticket=0 by now (the old 16 plus align-session-camera,"
                         " the two preview cells, reset physics and the two import entries)")
        # 显示文本（label=）走语言目录、随语言变 ⇒ 这一条改判**稳定读数**：那一项的稳定名、命令、
        # 所在菜单（措辞不判，也不跟机器区域走）。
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
        #   这条判定不是恒真：抽掉一个菜单名之后它必须是假的（产品那一侧的反证见报告：把菜单真的
        #   改名 → 冒烟的按名查找当场点名，同一条判据红）。
        self.assertFalse(all(n in blob.replace("mmdm_menu_help", "") for n in names),
                         "after pulling out mmdm_menu_help this verdict is still green => it has no teeth")

    def test_the_new_op_is_named_in_the_grammar_of_the_refusal(self):
        #   第一条腿：解析期的点名拒绝给出**完整**语法（新 op 没被登记就看不见）。
        proc = run_raw("window_probe", "--op", "bogus-op:text")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("export-baked-vmd:<path>", blob,
                      "the error for an unknown op has to give the **complete** grammar (a new op that is not"
                      " registered would stay invisible):\n%s" % blob)

    def test_the_new_op_is_named_in_the_entries_own_help_and_the_user_list_does_not(self):
        #   第二条腿：op 语法是这一族的私有词汇，只由那条**内部**入口自己的帮助给出；面向用户的那
        #   一面（--help 的入口清单）不登记它，也不列这一条入口。两条腿各判各的，所以摘掉语法里的
        #   一个 op 时它们各自会红（而不是前一条先红、把后一条藏起来）。
        helped = text_of(run_raw("--help", "window_probe"))
        self.assertIn("export-baked-vmd:<path>", helped,
                      "the own help of this entry does not document that op:\n%s" % helped)
        listed = text_of(run_raw("--help"))
        self.assertNotIn("export-baked-vmd:", listed,
                         "the user-facing --help must not document the op grammar of the protocol injection:\n%s" % listed)
        self.assertNotIn("window_probe", listed,
                         "the one meaning of an internal entry is not to be in the list:\n%s" % listed)

    def test_the_entry_help_and_the_refusal_render_the_very_same_grammar(self):
        #   "一处事实，一处来源"：帮助里那一段语法与拒绝文本里那一段**逐字相同**。手抄第二份再改一个
        #   字就会在这里红（它就是"不许手抄第二份"那条守卫）。两段各自的取法都写在下面：
        #   帮助里靠**它自己那个小标题**、拒绝里靠那句"语法：" —— 都是从渲染出来的那段文本里切，
        #   不从源码里读，所以"渲染的不是那一份"会当场被抓到。
        helped = run_raw("--help", "window_probe").stdout
        self.assertIn(GRAMMAR_HEADING, helped,
                      "the own help of this entry has no op-grammar section:\n%s" % helped)
        grammar_in_help = helped.split(GRAMMAR_HEADING + "\n", 1)[1].strip()
        refused = run_raw("window_probe", "--op", "bogus-op:text")
        refused_text = text_of(refused)
        self.assertEqual(refused.returncode, 2, refused_text)
        self.assertIn(REFUSAL_GRAMMAR_MARK, refused_text, refused_text)
        grammar_in_refusal = refused_text.rsplit(REFUSAL_GRAMMAR_MARK, 1)[1].strip()
        self.assertTrue(grammar_in_help, "the grammar section in the help is empty: %s" % helped)
        if grammar_in_help != grammar_in_refusal:
            first = next((i for i, (a, b) in enumerate(zip(grammar_in_help, grammar_in_refusal))
                          if a != b), min(len(grammar_in_help), len(grammar_in_refusal)))
            self.fail("the op grammar in the entry help and in the refusal text is not the same one"
                      " (it drifts from character %d on):\n"
                      "  help %r\n  refusal %r\n  both have to come from window_op_grammar()" % (first + 1, 
                      grammar_in_help[first:first + 60], grammar_in_refusal[first:first + 60]))

    def test_the_export_action_is_wired_and_logs_exactly_one_line(self):
        product = work("contract/menu.vmd")
        os.makedirs(os.path.dirname(absolute(product)), exist_ok=True)
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd",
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
        cls.proc = run_probe("open-model:" + cls.model, "open-motion:" + cls.motion,
                             "export-baked-vmd:" + cls.product)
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
        note = ("  GUI : mmdm_gui.exe window_probe --profile none --op open-model:%s \\\n"
                "                     --op open-motion:%s --op export-baked-vmd:%s\n"
                "  CLI : mmdm_gui.exe timeline_dump --output <dump.json> --model %s --motion %s --profile none \\\n"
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
