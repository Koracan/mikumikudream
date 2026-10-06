#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import run_probe as window_probe, run_raw, text_of, steps, one_step  # noqa: E402
from test_82_i18n_catalog import read_catalog  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_63_export_baked_vmd import cli_bake, sha256_of, absolute, CLI_PRODUCT_NAME  # noqa: E402
import ground_truth as gt  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_END = 40

TMP = "build/test-tmp/t68-export-progress"

PROGRESS = re.compile(
    r"^\[PROGRESS\] window op (?P<index>\d+) ticks=(?P<ticks>-?\d+) op_ms=(?P<op_ms>-?\d+) "
    r"events=(?P<events>\d+) frames=(?P<frames>\d+) frame_first=(?P<frame_first>-?\d+) "
    r"frame_last=(?P<frame_last>-?\d+) frame_total=(?P<frame_total>-?\d+) "
    r"per_frame=(?P<per_frame>[01]) monotone=(?P<monotone>[01]) stages=(?P<stages>\d+) "
    r"stage=(?P<stage>\S+) stage_step=(?P<stage_step>-?\d+)/(?P<stage_steps>-?\d+) "
    r"first_event_ms=(?P<first_event_ms>-?\d+) last_event_ms=(?P<last_event_ms>-?\d+) "
    r"seq=(?P<seq>.+?) widget_seen=(?P<widget_seen>[01]) "
    r"widget_visible_during=(?P<widget_visible_during>[01]) "
    r"widget_ahead_max=(?P<widget_ahead_max>-?\d+) widget_behind_max=(?P<widget_behind_max>-?\d+) "
    r"widget_low=(?P<widget_low>-?\d+) widget_high=(?P<widget_high>-?\d+) "
    r"widget_during_value=(?P<widget_during_value>-?\d+) widget_during_max=(?P<widget_during_max>-?\d+) "
    r"widget_during_text='(?P<widget_during_text>.*?)' widget_found=(?P<widget_found>[01]) "
    r"widget_value=(?P<widget_value>-?\d+) widget_max=(?P<widget_max>-?\d+) "
    r"widget_visible=(?P<widget_visible>[01]) widget_text='(?P<widget_text>.*?)' "
    r"feedback_wired=(?P<feedback_wired>[01]) feedback_mode=(?P<feedback_mode>\S+) "
    r"feedback_callbacks=(?P<feedback_callbacks>-?\d+) "
    r"feedback_widget_writes=(?P<feedback_widget_writes>-?\d+) "
    r"feedback_thrown=(?P<feedback_thrown>-?\d+) session_frames=(?P<session_frames>-?\d+) "
    r"session_first=(?P<session_first>-?\d+) session_last=(?P<session_last>-?\d+) "
    r"session_total=(?P<session_total>-?\d+) session_per_frame=(?P<session_per_frame>[01]) "
    r"session_monotone=(?P<session_monotone>[01]) session_stages=(?P<session_stages>-?\d+) "
    r"session_stage=(?P<session_stage>\S+) session_pumps=(?P<session_pumps>-?\d+) "
    r"session_callback_errors=(?P<session_callback_errors>-?\d+) "
    r"session_callback_error='(?P<session_callback_error>.*)'$")

# 控件那一格随语言变（目录里一行一种语言），而探针读回来的正是那一格：语言在这里点名，
# 期望值从 i18n/catalog.tsv 这一份被声明的资产里取 —— 判据不许跟着跑它那台机器的区域走，
# 也不许手抄一句中文、只因为这台机器的区域恰好是中文才匹配。
UI_LANGUAGE = "zh"
NO_CANCEL_KEY = "export.progress.no_cancel"
NO_CANCEL_OUTCOME = "this work offers NO CANCEL"   # 接口文本：结论那一行


def run_probe(*ops, **kwargs):
    env = dict(kwargs.pop("env", None) or {})
    env.setdefault("MMDM_UI_LANG", UI_LANGUAGE)
    return window_probe(*ops, env=env, **kwargs)


def catalog_text(key, language=UI_LANGUAGE):
    table, _rows, _raw = read_catalog()
    text = table.get((key, language), "")
    if not text:
        raise AssertionError("the i18n catalog (i18n/catalog.tsv) has no %s text for %s: the expectation of this "
                             "criterion has to come from that declared asset" % (language, key))
    return text


def work(name):
    # 交给 exe 的 op 文本按第一个 ':' 切分：路径不许带盘符（会被当成 op 名）。
    path = os.path.join(ROOT, TMP, name.replace("/", os.sep))
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    return TMP + "/" + name


def progress_of(proc, index=None):
    found = []
    for line in text_of(proc).splitlines():
        match = PROGRESS.match(line.strip())
        if match is not None:
            found.append(match.groupdict())
    if not found:
        return None
    if index is None:
        return found[-1]
    for item in found:
        if int(item["index"]) == index:
            return item
    return None


def step_of(proc, index=None):
    return one_step(proc, index) if index is not None else steps(proc)[-1]


def live_range(step):
    return int(step["state_fields"]["start"]), int(step["state_fields"]["end"])


def fixture_cli_sha():
    directory = TMP + "/cli-out"
    proc = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, directory, 0, FIXTURE_END)
    product = directory + "/" + CLI_PRODUCT_NAME
    if proc.returncode != 0 or not os.path.isfile(absolute(product)):
        raise AssertionError("that CLI command is not green by itself (without it there is no second thing to compare byte for byte):\n%s"
                             % text_of(proc))
    return sha256_of(product), product


def assert_responsive(test, proc, min_op_ms, note=""):
    # ticks 只可能来自探针自己的 QTimer（被测实现碰不到它）⇒ 这是证据，不是自报。
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "no [PROGRESS] line:\n%s\n%s" % (note, text_of(proc)[-4000:]))
    ticks = int(prog["ticks"])
    op_ms = int(prog["op_ms"])
    test.assertGreater(ticks, 0,
                       "the event loop did not turn **even once** during the export (ticks=%d) => the window is frozen while baking:\n%s"
                       % (ticks, note))
    test.assertGreaterEqual(op_ms, min_op_ms,
                            "this bake only lasted %d ms -- too short to measure a freeze (requires >= %d ms):\n%s"
                            % (op_ms, min_op_ms, note))
    test.assertGreater(int(prog["session_pumps"]), 0,
                       "the session never asked the window to turn the event loop (session_pumps=0):\n%s\n%s" % (note, prog))
    print("[T68] responsiveness: op_ms=%d ticks=%d pumps=%s (long enough bake: %d ms lower bound)"
          % (op_ms, ticks, prog["session_pumps"], min_op_ms))
    return prog


def assert_frame_progress(test, proc, note=""):
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "no [PROGRESS] line:\n%s" % note)
    step = step_of(proc)
    start, end = live_range(step)
    expected = end - start + 1
    frames = int(prog["frames"])
    test.assertEqual(frames, expected,
                     "the number of progress events (%d) does not match the live frame range of the session (%d..%d = %d):\n%s\n%s"
                     % (frames, start, end, expected, note, prog))
    test.assertEqual(int(prog["frame_first"]), 1, "the first frame progress is not 1: %s" % prog)
    test.assertEqual(int(prog["frame_last"]), expected, "the last frame progress is not the total frame count (it did not reach 100%%): %s" % prog)
    test.assertEqual(int(prog["frame_total"]), expected, "the self-reported total frame count does not match the live range of the session: %s" % prog)
    test.assertEqual(prog["per_frame"], "1",
                     "the progress is **not +1 per frame** (a skipped number or a repeat => the progress does not follow the frames): %s" % prog)
    test.assertEqual(prog["monotone"], "1", "the progress sequence is not monotonically non-decreasing: %s" % prog)
    test.assertGreater(frames, 2, "the progress has only %d values (requires >= 3 different values): %s" % (frames, prog))
    test.assertGreaterEqual(int(prog["stages"]), 1,
                            "the segment after the frame bake (self-consistency check / final check) is not named: %s" % prog)
    test.assertNotEqual(prog["stage"], "-", "the stage name is empty: %s" % prog)
    test.assertEqual(int(prog["session_frames"]), frames, "the outcome reports a different number of frame events: %s" % prog)
    test.assertEqual(int(prog["session_first"]), 1, prog)
    test.assertEqual(int(prog["session_last"]), expected, prog)
    test.assertEqual(int(prog["session_total"]), expected, prog)
    test.assertEqual(prog["session_per_frame"], "1", prog)
    test.assertEqual(prog["session_monotone"], "1", prog)
    return prog


def assert_the_widget_followed(test, proc, note=""):
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "no [PROGRESS] line:\n%s" % note)
    test.assertEqual(prog["widget_found"], "1", "the widget mmdm_progress is not in the tree: %s" % prog)
    test.assertEqual(prog["widget_seen"], "1", "the widget **was never written to** (the progress never reached the widget): %s" % prog)
    test.assertEqual(int(prog["widget_ahead_max"]), 0,
                     "the widget ran **ahead of** the progress (ahead_max=%s) -- that is a fake progress bar: %s"
                     % (prog["widget_ahead_max"], prog))
    total = int(prog["frame_total"])
    stride = max(1, total // 100)
    test.assertLessEqual(int(prog["widget_behind_max"]), stride + 1,
                         "the widget lags the progress too far (behind_max=%s > throttle stride %d+1) -- it is not following: %s"
                         % (prog["widget_behind_max"], stride, prog))
    test.assertLess(int(prog["widget_low"]), int(prog["widget_high"]),
                    "the widget stayed on the same value all the time (low=%s high=%s): %s"
                    % (prog["widget_low"], prog["widget_high"], prog))
    test.assertEqual(int(prog["widget_value"]), total,
                     "after the export the widget is not 100%% (value=%s total=%d): %s"
                     % (prog["widget_value"], total, prog))
    return prog


def assert_progress_closed(test, proc, note=""):
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "no [PROGRESS] line:\n%s" % note)
    test.assertEqual(int(prog["events"]), 0, "the refused export still emitted progress events: %s" % prog)
    test.assertEqual(int(prog["frames"]), 0, prog)
    test.assertEqual(int(prog["session_frames"]), 0, prog)
    test.assertEqual(prog["widget_seen"], "0", "the refused export still wrote the widget: %s" % prog)
    test.assertEqual(int(prog["feedback_widget_writes"]), 0, prog)
    test.assertEqual(prog["widget_visible_during"], "0", "the refused export still lit the progress bar: %s" % prog)
    return prog


def assert_no_cancel_is_written(test, step, prog, note=""):
    test.assertIn(NO_CANCEL_OUTCOME, step["message"],
                  "the outcome does not state that no cancel is offered: %s\n%s" % (step["raw"], note))
    during = prog["widget_during_text"] if prog["widget_seen"] == "1" else prog["widget_text"]
    test.assertIn(catalog_text(NO_CANCEL_KEY), during,
                  "the widget (the interface) does not state that no cancel is offered: %s\n%s" % (during, note))


class ProgressIsRealTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.on = work("fixture/progress-on.vmd")
        cls.off = work("fixture/progress-off.vmd")
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "export-baked-vmd:" + cls.on)
        cls.proc_off = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                                 "export-baked-vmd:" + cls.off,
                                 env={"MMDM_EXPORT_PROGRESS": "off"})
        cls.cli_sha, cls.cli_product = fixture_cli_sha()
        cls.note = ("  GUI : mmdm_gui.exe window_probe --profile none --op open-model:%s \\\n"
                    "                     --op open-motion:%s --op export-baked-vmd:%s\n"
                    "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start 0 --end %d "
                    "--physics off" % (FIXTURE_MODEL, FIXTURE_MOTION, cls.on, FIXTURE_MODEL,
                                       FIXTURE_MOTION, TMP + "/cli-out", FIXTURE_END))

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertNotIn("[FAIL]", text_of(self.proc))

    def test_the_product_is_byte_identical_to_the_cli_product(self):
        from test_63_export_baked_vmd import assert_exported_product
        step = assert_exported_product(
            self, self.proc, self.on, self.cli_sha,
            source_sha={FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                        FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)},
            note=self.note)
        print("[T68] fixture: GUI %s bytes sha256=%s == CLI %s"
              % (re.search(r"the product (\d+) bytes", step["message"]).group(1),
                 sha256_of(self.on), self.cli_sha))

    def test_the_progress_is_the_real_frame_sequence(self):
        prog = assert_frame_progress(self, self.proc, note=self.note)
        self.assertEqual(prog["seq"], ",".join(str(k) for k in range(1, FIXTURE_END + 2)),
                         "the **whole sequence** of the fixture 41 frames is not 1..41 (the probe prints them all when the count is <= 64): %s" % prog)
        print("[T68] fixture: %s frame progress events (1..%s, per-frame +1=%s, monotone=%s); %s stage events (last %s)"
              % (prog["frames"], prog["frame_last"], prog["per_frame"], prog["monotone"],
                 prog["stages"], prog["stage"]))

    def test_the_widget_really_followed_the_progress(self):
        prog = assert_the_widget_followed(self, self.proc, note=self.note)
        print("[T68] fixture: widget %s/%s (range %s..%s, ahead=%s behind=%s, text %r)"
              % (prog["widget_value"], prog["widget_max"], prog["widget_low"], prog["widget_high"],
                 prog["widget_ahead_max"], prog["widget_behind_max"], prog["widget_during_text"]))

    def test_the_event_loop_turned_during_the_fixture_export(self):
        assert_responsive(self, self.proc, 1, note=self.note)

    def test_the_bytes_are_the_same_with_and_without_the_progress_feedback(self):
        self.assertEqual(self.proc_off.returncode, 0, text_of(self.proc_off))
        off_sha = sha256_of(self.off)
        on_sha = sha256_of(self.on)
        self.assertEqual(on_sha, off_sha,
                         "the bytes of the export with and without the progress differ (did the progress get into the product?):\n  on  %s\n  off %s"
                         % (on_sha, off_sha))
        self.assertEqual(on_sha, self.cli_sha,
                         "both of the on/off pair differ from the CLI product:\n  GUI %s\n  CLI %s"
                         % (on_sha, self.cli_sha))
        # 关必须是真的关，否则上面的字节比较是空转（事件 0 条、控件 0 次写入、回调没装）。
        off = progress_of(self.proc_off)
        self.assertEqual(int(off["events"]), 0, "after the progress was turned off the probe still received progress events: %s" % off)
        self.assertEqual(off["feedback_wired"], "0", "after the progress was turned off the callback is still installed: %s" % off)
        self.assertEqual(int(off["feedback_widget_writes"]), 0, off)
        self.assertEqual(int(off["session_frames"]), FIXTURE_END + 1,
                         "after the progress was turned off the bake did **not** run through anyway (the self-reported frame event count is wrong): %s" % off)
        print("[T68] progress on %s == progress off %s == CLI %s (the progress-off run: events=0 / 0 widget writes)"
              % (on_sha[:16], off_sha[:16], self.cli_sha[:16]))

    def test_the_no_cancel_decision_is_written_on_the_interface_and_in_the_outcome(self):
        step = step_of(self.proc)
        assert_no_cancel_is_written(self, step, progress_of(self.proc), note=self.note)
        print("[T68] cancel: the interface and the outcome both say %r / %r"
              % (catalog_text(NO_CANCEL_KEY), NO_CANCEL_OUTCOME))

    def test_the_progress_is_not_a_command(self):
        step = step_of(self.proc)
        self.assertEqual(step["log_delta"], "1",
                         "the export made the command log grow by more than one line (did the progress become a command?): %s" % step["raw"])


class LongRealBakeStaysResponsiveTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.relpath(gt.require_miku(), ROOT).replace(os.sep, "/")
        cls.motion = os.path.relpath(gt.require_lamb(), ROOT).replace(os.sep, "/")
        cls.product = work("real/real-export.vmd")
        cls.proc = run_probe("open-model:" + cls.model, "open-motion:" + cls.motion,
                             "export-baked-vmd:" + cls.product, timeout=1800)

    def test_the_probe_is_green_and_reports_the_real_asset(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc)[-4000:])
        step = step_of(self.proc)
        self.assertEqual(step["state_fields"]["bones"], "206", step["raw"])
        self.assertGreater(int(step["state_fields"]["end"]), 7000, step["raw"])

    def test_the_event_loop_really_turned_during_the_long_bake(self):
        assert_responsive(self, self.proc, 30000, note="the real asset 0..7191 frames (minutes)")

    def test_the_progress_covers_the_whole_real_range(self):
        prog = assert_frame_progress(self, self.proc, note="the real asset 0..7191 frames")
        self.assertGreater(int(prog["frames"]), 7000, prog)
        print("[T68] real asset: %s frame progress events (1..%s), stage %s %s/%s, the first at %s ms, the last at %s ms,"
              " this op took %s ms in total, ticks=%s"
              % (prog["frames"], prog["frame_last"], prog["stage"], prog["stage_step"],
                 prog["stage_steps"], prog["first_event_ms"], prog["last_event_ms"], prog["op_ms"],
                 prog["ticks"]))

    def test_the_real_product_is_on_disk_and_matches_what_the_outcome_reported(self):
        step = step_of(self.proc)
        match = re.search(r"the product (?P<bytes>\d+) bytes sha256=(?P<sha>[0-9a-f]{64})", step["message"])
        self.assertIsNotNone(match, step["raw"])
        path = absolute(self.product)
        self.assertTrue(os.path.isfile(path), "the real asset run produced no product: %s" % self.product)
        size = os.path.getsize(path)
        self.assertGreater(size, 1000000,
                           "the product of the real asset is only %d bytes (not in the 83MB class): %s" % (size, step["raw"]))
        self.assertEqual(size, int(match.group("bytes")), step["raw"])
        self.assertEqual(sha256_of(self.product), match.group("sha"), step["raw"])
        print("[T68] real asset product: %s %d bytes sha256=%s" % (self.product, size, match.group("sha")))

    def test_the_progress_is_not_a_command(self):
        self.assertEqual(step_of(self.proc)["log_delta"], "1", step_of(self.proc)["raw"])


class FailurePathsKeepTheProgressClosedTest(unittest.TestCase):

    def test_without_a_session_is_refused_and_the_progress_never_moved(self):
        product = work("failure/no-session.vmd")
        proc = run_probe("export-baked-vmd:" + product)
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        step = step_of(proc)
        self.assertIn("there is no session yet", step["message"], step["raw"])
        assert_progress_closed(self, proc, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(product)), "the refused export left a product behind: %s" % product)

    def test_without_a_motion_is_refused_and_the_progress_never_moved(self):
        product = work("failure/no-motion.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "export-baked-vmd:" + product)
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        step = step_of(proc)
        self.assertIn("has no motion yet", step["message"], step["raw"])
        assert_progress_closed(self, proc, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(product)), product)

    def test_a_missing_target_directory_is_refused_and_the_progress_never_moved(self):
        missing = TMP + "/failure/no-such-dir"
        shutil.rmtree(absolute(missing), ignore_errors=True)
        product = missing + "/half.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product)
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        step = step_of(proc)
        self.assertIn("does not exist", step["message"], step["raw"])
        assert_progress_closed(self, proc, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(product)), product)
        self.assertFalse(os.path.exists(absolute(product + ".part")), product + ".part")

    def test_a_throwing_progress_callback_does_not_freeze_the_window(self):
        product = work("failure/throwing-callback.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product, env={"MMDM_EXPORT_PROGRESS": "throw"})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "after the callback threw this export did not run through (is the window stuck?):\n%s" % blob[-4000:])
        step = step_of(proc)
        self.assertEqual(step["ok"], "1", step["raw"])
        cli_sha, _ = fixture_cli_sha()
        self.assertEqual(sha256_of(product), cli_sha,
                         "the callback throwing changed the product (so the exception went through the bake):\n%s" % step["raw"])
        prog = progress_of(proc)
        self.assertEqual(prog["feedback_thrown"], "1", "the injected exception was not really thrown: %s" % prog)
        self.assertGreaterEqual(int(prog["session_callback_errors"]), 1,
                                "the exception thrown by the callback was not caught and named: %s" % prog)
        self.assertIn("progress callback threw", prog["session_callback_error"],
                      "the naming text does not make clear that it was the progress callback that threw: %s" % prog)
        self.assertIn("NAMED", step["message"], step["raw"])
        self.assertNotIn("[FAIL]", blob, blob[-4000:])
        print("[T68] throwing callback: caught and named (%s), the export ran through anyway, product %s == CLI %s"
              % (prog["session_callback_error"][:40], sha256_of(product)[:16], cli_sha[:16]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
