#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import run_raw, text_of  # noqa: E402
from test_70_atomic_bake_products import (  # noqa: E402
    one_call, one_step, run_probe as the_window_probe, steps, the_fixtures_opened,
)
from test_82_i18n_catalog import read_catalog, i18n_blocks  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_63_export_baked_vmd import cli_bake, sha256_of, absolute, CLI_PRODUCT_NAME  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_END = 40

TMP = tmp_root.tmp_dir("t68-export-progress")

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

# 控件文案随语言变：语言在这里点名，期望值只从 i18n/catalog.tsv 取，不跟机器区域走
UI_LANGUAGE = "zh"
CANCEL_KEY = "export.progress.cancel"
CANCEL_BUTTON_KEY = "export.cancel"
CANCEL_BUTTON_TIP_KEY = "export.cancel_tooltip"
CANCEL_OUTCOME = "this export CAN BE CANCELLED"
CANCEL_RUN_OUTCOME = "CANCELLED "
NOTHING_INSTALLED_OUTCOME = "NOTHING WAS INSTALLED"
DISCARDED_OUTCOME = "operator call that was already in flight is discarded"
CANCELLED_AT_FRAME = re.compile(r"CANCELLED at frame (?P<frame>\d+) of (?P<total>\d+)")
CANCELLED_AT_STAGE = re.compile(
    r"CANCELLED after frame (?P<frame>\d+) of (?P<total>\d+) \(the frame bake was complete\), "
    r"inside the '(?P<stage>[^']*)' stage at step (?P<step>\d+)/(?P<steps>\d+)")
CANCEL_ENV = "MMDM_EXPORT_CANCEL_AFTER"
CANCEL_AT = 5
# 真资产 0..7191 ⇒ 帧事件恰好 7192 条，之后才是收尾那一条阶段事件
TAIL_CANCEL_AFTER = 7193
NO_SESSION_STEP = 0
NO_MOTION_STEP = 2
MISSING_DIR_STEP = 7
CANCELLED_STEP = 8
AFTER_CANCEL_STEP = 9
SENTINEL_BYTES = b"this file was already here\n"


def run_probe(*calls, **kwargs):
    env = dict(kwargs.pop("env", None) or {})
    env.setdefault("MMDM_UI_LANG", UI_LANGUAGE)
    return the_window_probe(*calls, env=env, **kwargs)


def catalog_text(key, language=UI_LANGUAGE):
    table, _rows, _raw = read_catalog()
    text = table.get((key, language), "")
    if not text:
        raise AssertionError("the i18n catalog (i18n/catalog.tsv) has no %s text for %s: the expectation of this "
                             "criterion has to come from that declared asset" % (language, key))
    return text


def work(name):
    path = os.path.join(TMP, name.replace("/", os.sep))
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


def assert_responsive(test, proc, note=""):
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "no [PROGRESS] line:\n%s\n%s" % (note, text_of(proc)[-4000:]))
    ticks = int(prog["ticks"])
    op_ms = int(prog["op_ms"])
    first_ms = int(prog["first_event_ms"])
    last_ms = int(prog["last_event_ms"])
    test.assertGreater(ticks, 0,
                       "the event loop did not turn **even once** during the export (ticks=%d) => the window is frozen while baking:\n%s"
                       % (ticks, note))
    test.assertGreater(int(prog["session_pumps"]), 0,
                       "the session never asked the window to turn the event loop (session_pumps=0):\n%s\n%s" % (note, prog))
    test.assertGreater(op_ms, 0, "this export reports no duration at all (op_ms=%d):\n%s\n%s"
                       % (op_ms, note, prog))
    test.assertLessEqual(first_ms * 2, op_ms,
                         "the first frame progress only came at %d ms of a %d ms bake: the progress was not"
                         " streamed while the frames were baked, it was dumped at the end:\n%s\n%s"
                         % (first_ms, op_ms, note, prog))
    test.assertGreaterEqual((last_ms - first_ms) * 4, op_ms,
                            "the frame progress spans only %d ms of a %d ms bake: the events arrived in one"
                            " lump instead of spread over the bake (that is what a frozen window looks like):\n%s\n%s"
                            % (last_ms - first_ms, op_ms, note, prog))
    print("[T68] responsiveness: op_ms=%d ticks=%d pumps=%s (progress %d..%d ms: %d%% of the bake)"
          % (op_ms, ticks, prog["session_pumps"], first_ms, last_ms, 100 * (last_ms - first_ms) // max(op_ms, 1)))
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
                            "the segment after the frame bake (the 'finalize' stage: deriving the dense curves,"
                            " encoding, writing and installing the product) is not named: %s" % prog)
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


def assert_progress_closed(test, proc, index=None, note=""):
    prog = progress_of(proc, index)
    test.assertIsNotNone(prog, "no [PROGRESS] line:\n%s" % note)
    test.assertEqual(int(prog["events"]), 0, "the refused export still emitted progress events: %s" % prog)
    test.assertEqual(int(prog["frames"]), 0, prog)
    test.assertEqual(int(prog["session_frames"]), 0, prog)
    test.assertEqual(prog["widget_seen"], "0", "the refused export still wrote the widget: %s" % prog)
    test.assertEqual(int(prog["feedback_widget_writes"]), 0, prog)
    test.assertEqual(prog["widget_visible_during"], "0", "the refused export still lit the progress bar: %s" % prog)
    return prog



def assert_cancel_is_written(test, step, prog, note=""):
    test.assertIn(CANCEL_OUTCOME, step["message"],
                  "the outcome does not state that this export can be cancelled: %s\n%s" % (step["raw"], note))
    during = prog["widget_during_text"] if prog["widget_seen"] == "1" else prog["widget_text"]
    test.assertIn(catalog_text(CANCEL_KEY), during,
                  "the progress cell (the interface) does not state that this export can be cancelled: %s\n%s"
                  % (during, note))


def i18n_panels(proc, tag="window i18n after-ops"):
    return i18n_blocks(proc)[tag]["panels"]


def assert_the_cancel_control_is_the_catalog_row(test, proc, note=""):
    panels = i18n_panels(proc)
    test.assertEqual(catalog_text(CANCEL_BUTTON_KEY), panels.get("progress_cancel", "?"),
                     "the cancel control does not carry the catalog row %s (the interface copy has to come from the catalog): %r\n%s"
                     % (CANCEL_BUTTON_KEY, panels.get("progress_cancel"), note))
    test.assertEqual(catalog_text(CANCEL_BUTTON_TIP_KEY), panels.get("progress_cancel_tip", "?"),
                     "the tooltip of the cancel control is not the catalog row %s: %r\n%s"
                     % (CANCEL_BUTTON_TIP_KEY, panels.get("progress_cancel_tip"), note))
    test.assertEqual("0", panels.get("progress_cancel_visible", "?"),
                     "the cancel control is still lit after the export finished (a button that does nothing): %r\n%s"
                     % (panels.get("progress_cancel_visible"), note))


def part_files(target):
    parent = os.path.dirname(absolute(target))
    if not os.path.isdir(parent):
        return []
    stem = os.path.basename(target) + "."
    return sorted(name for name in os.listdir(parent) if name.startswith(stem))


_CANCEL_RUN = {}


def cancel_window_run():
    if "run" in _CANCEL_RUN:
        return _CANCEL_RUN["run"]
    paths = {
        "no_session": work("cancel/no-session.vmd"),
        "no_motion": work("cancel/no-motion.vmd"),
        "missing": TMP + "/cancel/no-such-dir/half.vmd",
        "kept": work("cancel/kept.vmd"),
        "after": work("cancel/after-cancel.vmd"),
    }
    shutil.rmtree(os.path.dirname(absolute(paths["missing"])), ignore_errors=True)
    os.makedirs(os.path.dirname(absolute(paths["kept"])), exist_ok=True)
    with open(absolute(paths["kept"]), "wb") as handle:
        handle.write(SENTINEL_BYTES)
    kept_sha = sha256_of(paths["kept"])
    proc = run_probe(
        one_call("export_baked_vmd", path=paths["no_session"]),
        one_call("open_model", path=FIXTURE_MODEL),
        one_call("export_baked_vmd", path=paths["no_motion"]),
        one_call("open_motion", path=FIXTURE_MOTION),
        one_call("outline_row", row=1),
        one_call("keypose", bone="", frame=-1),
        one_call("undo"),
        one_call("export_baked_vmd", path=paths["missing"]),
        one_call("export_baked_vmd", path=paths["kept"]),
        one_call("export_baked_vmd", path=paths["after"]),
        env={CANCEL_ENV: str(CANCEL_AT)})
    _CANCEL_RUN["run"] = (proc, paths, kept_sha)
    return _CANCEL_RUN["run"]


def cancel_where(message):
    stage = CANCELLED_AT_STAGE.search(message)
    if stage:
        return "stage", stage.group("stage"), stage
    frame = CANCELLED_AT_FRAME.search(message)
    if frame:
        return "frame", int(frame.group("frame")), frame
    return "", None, None


def cancel_reading(proc, index, target, before_state):
    step = step_of(proc, index)
    where, named, match = cancel_where(step["message"])
    return {
        "op": step["op"],
        "ok": step["ok"],
        "status": step["status"],
        "message": step["message"],
        "accounting_lines": int(step["account_delta"]) + int(step["record_delta"]),
        "account_delta": int(step["account_delta"]),
        "state": step["state_fields"],
        "before": before_state,
        "progress": progress_of(proc, index),
        "target": target,
        "target_exists": os.path.isfile(absolute(target)),
        "target_sha": sha256_of(target) if os.path.isfile(absolute(target)) else "",
        "strays": part_files(target),
        "where": where,
        "named": named,
        "frame": int(match.group("frame")) if match else None,
        "total": int(match.group("total")) if match else None,
        "stage": match.group("stage") if where == "stage" else None,
        "stage_step": int(match.group("step")) if where == "stage" else None,
        "stage_steps": int(match.group("steps")) if where == "stage" else None,
    }


def cancel_verdict(reading, target_sha_before, target_existed):
    problems = []
    prog = reading["progress"]
    if prog is None:
        problems.append("there is no [PROGRESS] line for this export: without progress there is no boundary to cancel on")
        return {"ok": False, "why": "; ".join(problems)}
    frames = int(prog["frames"])
    frame_last = int(prog["frame_last"])
    frame_total = int(prog["frame_total"])
    if reading["ok"] != "0":
        problems.append("ok=%s: a cancelled export must not report success (this is the world where the cancel is not"
                        " offered, or where it only suppresses the install at the very end)" % reading["ok"])
    if reading["status"] != "cancelled":
        problems.append("status=%r (expected 'cancelled')" % reading["status"])
    if CANCEL_RUN_OUTCOME not in reading["message"]:
        problems.append("the outcome does not name the cancel (%r is missing): %s"
                        % (CANCEL_RUN_OUTCOME, reading["message"][:300]))
    if NOTHING_INSTALLED_OUTCOME not in reading["message"]:
        problems.append("the outcome does not say that nothing was installed (%r is missing): %s"
                        % (NOTHING_INSTALLED_OUTCOME, reading["message"][:300]))
    if not frames:
        problems.append("not one progress event reached the front end: the cancel did not land on a boundary")
    landed = reading["target_exists"] and (not target_existed or reading["target_sha"] != target_sha_before)
    discarded = (not landed) and not reading["strays"] and DISCARDED_OUTCOME in reading["message"]
    if not discarded:
        problems.append("the operator call's result was NOT discarded: it reached the target path (target exists=%s"
                        " sha=%s, the file that was there before=%s), or half a product was left next to it (%s), or the"
                        " outcome never says that the in-flight call's product was thrown away (%r is missing) - a cancel"
                        " has to throw the bake's result away, not install it"
                        % (reading["target_exists"], (reading["target_sha"] or "-")[:16],
                           target_sha_before[:16] if target_existed else "-", reading["strays"], DISCARDED_OUTCOME))
    if reading["where"] == "":
        problems.append("the outcome does not say where the cancel landed (neither the frame of the frame bake nor the"
                        " stage of the segment it landed in is named): %s" % reading["message"][:300])
    elif reading["where"] == "stage":
        if frame_last != frame_total:
            problems.append("the outcome says the cancel landed inside the %r stage, but the frame bake had only reached"
                            " frame %d of %d: that segment starts after the frame bake"
                            % (reading["stage"], frame_last, frame_total))
        if reading["stage"] != prog["stage"]:
            problems.append("the stage named in the outcome (%r) is not the stage the front end really saw last (%r)"
                            % (reading["stage"], prog["stage"]))
    elif reading["named"] != frames:
        problems.append("the frame named in the outcome (%s) is not the number of progress events really delivered (%d)"
                        % (reading["named"], frames))
    if target_existed:
        if not reading["target_exists"]:
            problems.append("the file that was already there is GONE: %s" % reading["target"])
        elif reading["target_sha"] != target_sha_before:
            problems.append("the file that was already there changed (%s -> %s): the cancelled export wrote to it"
                            % (target_sha_before[:16], reading["target_sha"][:16]))
    elif reading["target_exists"]:
        problems.append("the cancelled export left a product behind: %s" % reading["target"])
    if reading["strays"]:
        problems.append("half products were left next to the target: %s" % reading["strays"])
    if (reading["state"].get("undo_depth") != reading["before"].get("undo_depth")
            or reading["state"].get("undo_cursor") != reading["before"].get("undo_cursor")):
        problems.append("the undo stack moved (depth %s->%s cursor %s->%s): a cancelled export must not leave a half undo point"
                        % (reading["before"].get("undo_depth"), reading["state"].get("undo_depth"),
                           reading["before"].get("undo_cursor"), reading["state"].get("undo_cursor")))
    if reading["accounting_lines"] != 1:
        problems.append("this op wrote %d accounting line(s) altogether (expected exactly 1)"
                        % reading["accounting_lines"])
    else:
        wanted_account = 1 if reading["ok"] == "1" else 0
        if reading["account_delta"] != wanted_account:
            problems.append("this export wrote %d session-account line(s) (expected %d: a written export is a"
                            " session action, a cancelled one did nothing to the session)"
                            % (reading["account_delta"], wanted_account))
    return {"ok": not problems, "why": "; ".join(problems)}


def with_message(reading, message):
    where, named, match = cancel_where(message)
    fake = dict(reading)
    fake["message"] = message
    fake["where"] = where
    fake["named"] = named
    fake["frame"] = int(match.group("frame")) if match else None
    fake["total"] = int(match.group("total")) if match else None
    fake["stage"] = match.group("stage") if where == "stage" else None
    fake["stage_step"] = int(match.group("step")) if where == "stage" else None
    fake["stage_steps"] = int(match.group("steps")) if where == "stage" else None
    return fake


def tail_cancel_verdict(reading):
    problems = []
    if reading["where"] != "stage":
        problems.append("the outcome does not name the finalize segment the cancel landed in (it names the boundary"
                        " %r instead): that segment reports no frame at all, so a frame number there reads like the"
                        " run had reached its very last frame - got: %s"
                        % (reading["where"] or "(nothing)", reading["message"][:300]))
        return {"ok": False, "why": "; ".join(problems)}
    if not reading["stage"]:
        problems.append("the outcome names an empty stage: %s" % reading["message"][:300])
    if reading["stage_step"] is None or not reading["stage_steps"]:
        problems.append("the outcome does not say which step of the %r stage the cancel landed on (step=%s/%s)"
                        % (reading["stage"], reading["stage_step"], reading["stage_steps"]))
    elif not 1 <= reading["stage_step"] <= reading["stage_steps"]:
        problems.append("the step named (%s of %s) is not a step of that stage"
                        % (reading["stage_step"], reading["stage_steps"]))
    prog = reading["progress"]
    if prog is None:
        problems.append("there is no [PROGRESS] line for this export: the stage named in the outcome cannot be"
                        " reconciled with what the front end really received")
    elif reading["stage"] != prog["stage"]:
        problems.append("the stage named in the outcome (%r) is not the stage the front end really saw last (%r)"
                        % (reading["stage"], prog["stage"]))
    return {"ok": not problems, "why": "; ".join(problems)}


class ProgressIsRealTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.on = work("fixture/progress-on.vmd")
        cls.off = work("fixture/progress-off.vmd")
        cls.proc = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.on))
        cls.proc_off = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.off),
                                 env={"MMDM_EXPORT_PROGRESS": "off"})
        cls.cli_sha, cls.cli_product = fixture_cli_sha()
        cls.note = ("  GUI : mmdm_gui.exe window_probe --profile none --script <a script of three calls>\n"
                    "        open_model(path=%s) / open_motion(path=%s) / export_baked_vmd(path=%s)\n"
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
        assert_responsive(self, self.proc, note=self.note)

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
        off = progress_of(self.proc_off)
        self.assertEqual(int(off["events"]), 0, "after the progress was turned off the probe still received progress events: %s" % off)
        self.assertEqual(off["feedback_wired"], "0", "after the progress was turned off the callback is still installed: %s" % off)
        self.assertEqual(int(off["feedback_widget_writes"]), 0, off)
        self.assertEqual(int(off["session_frames"]), FIXTURE_END + 1,
                         "after the progress was turned off the bake did **not** run through anyway (the self-reported frame event count is wrong): %s" % off)
        print("[T68] progress on %s == progress off %s == CLI %s (the progress-off run: events=0 / 0 widget writes)"
              % (on_sha[:16], off_sha[:16], self.cli_sha[:16]))

    def test_the_cancel_decision_is_written_on_the_interface_and_in_the_outcome(self):
        step = step_of(self.proc)
        assert_cancel_is_written(self, step, progress_of(self.proc), note=self.note)
        assert_the_cancel_control_is_the_catalog_row(self, self.proc, note=self.note)
        print("[T68] cancel: the outcome says %r, the progress cell says %r, the control says %r"
              % (CANCEL_OUTCOME, catalog_text(CANCEL_KEY), catalog_text(CANCEL_BUTTON_KEY)))

    def test_the_progress_is_not_a_command(self):
        step = step_of(self.proc)
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "the export wrote more than one accounting line (did the progress become a command?): %s" % step["raw"])
        self.assertEqual(step["account_delta"], "1",
                         "this export wrote no session-account line (an export is a session action): %s" % step["raw"])


class LongRealBakeStaysResponsiveTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.relpath(gt.require_miku(), ROOT).replace(os.sep, "/")
        cls.motion = os.path.relpath(gt.require_lamb(), ROOT).replace(os.sep, "/")
        cls.product = work("real/real-export.vmd")
        cls.proc = run_probe(one_call("open_model", path=cls.model), one_call("open_motion", path=cls.motion),
                             one_call("export_baked_vmd", path=cls.product))

    def test_the_probe_is_green_and_reports_the_real_asset(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc)[-4000:])
        step = step_of(self.proc)
        self.assertEqual(step["state_fields"]["bones"], "206", step["raw"])
        self.assertGreater(int(step["state_fields"]["end"]), 7000, step["raw"])

    def test_the_event_loop_really_turned_during_the_long_bake(self):
        assert_responsive(self, self.proc,
                          note="the real asset 0..7191 frames (profile none / physics off)")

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
        step = step_of(self.proc)
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1, step["raw"])
        self.assertEqual(step["account_delta"], "1", step["raw"])


class FailurePathsKeepTheProgressClosedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.paths, _kept_sha = cancel_window_run()
        cls.throwing_product = work("cancel/throwing-callback.vmd")
        cls.throwing = run_probe(*the_fixtures_opened(),
                                 one_call("export_baked_vmd", path=cls.throwing_product),
                                 env={"MMDM_EXPORT_PROGRESS": "throw"})

    def test_without_a_session_is_refused_and_the_progress_never_moved(self):
        step = step_of(self.proc, NO_SESSION_STEP)
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        self.assertIn("carries no scene", step["message"], step["raw"])
        self.assertIn("no session to act on", step["message"], step["raw"])
        assert_progress_closed(self, self.proc, NO_SESSION_STEP, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(self.paths["no_session"])),
                         "the refused export left a product behind: %s" % self.paths["no_session"])

    def test_without_a_motion_is_refused_and_the_progress_never_moved(self):
        step = step_of(self.proc, NO_MOTION_STEP)
        self.assertIn("has no motion yet", step["message"], step["raw"])
        assert_progress_closed(self, self.proc, NO_MOTION_STEP, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(self.paths["no_motion"])), self.paths["no_motion"])

    def test_a_missing_target_directory_is_refused_and_the_progress_never_moved(self):
        step = step_of(self.proc, MISSING_DIR_STEP)
        self.assertIn("does not exist", step["message"], step["raw"])
        assert_progress_closed(self, self.proc, MISSING_DIR_STEP, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(self.paths["missing"])), self.paths["missing"])
        self.assertEqual(part_files(self.paths["missing"]), [],
                         "the refused export left half a product behind: %s" % part_files(self.paths["missing"]))

    def test_a_throwing_progress_callback_does_not_freeze_the_window(self):
        proc = self.throwing
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "after the callback threw this export did not run through (is the window stuck?):\n%s" % blob[-4000:])
        step = step_of(proc)
        self.assertEqual(step["ok"], "1", step["raw"])
        cli_sha, _ = fixture_cli_sha()
        self.assertEqual(sha256_of(self.throwing_product), cli_sha,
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
              % (prog["session_callback_error"][:40], sha256_of(self.throwing_product)[:16], cli_sha[:16]))


class CancelStopsTheExportTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.paths, cls.kept_sha = cancel_window_run()
        cls.cli_sha, cls.cli_product = fixture_cli_sha()
        cls.note = ("  the same one window call: mmdm_gui.exe window_probe --profile none --script"
                    " export_baked_vmd(path=%s) ... export_baked_vmd(path=%s) (op %d, the target that was already"
                    " there) export_baked_vmd(path=%s)   (with $%s=%d)"
                    % (cls.paths["no_session"], cls.paths["kept"], CANCELLED_STEP, cls.paths["after"],
                       CANCEL_ENV, CANCEL_AT))

    def test_the_cancelled_export_is_not_ok_and_says_what_it_did(self):
        reading = cancel_reading(self.proc, CANCELLED_STEP, self.paths["kept"],
                                 step_of(self.proc, CANCELLED_STEP - 1)["state_fields"])
        verdict = cancel_verdict(reading, self.kept_sha, True)
        self.assertTrue(verdict["ok"], "the cancelled export did not hold up: %s\n%s\n%s"
                        % (verdict["why"], step_of(self.proc, CANCELLED_STEP)["raw"], self.note))
        print("[T68] cancel: the outcome names the boundary it landed on as %s=%r; the product was never installed"
              " (%s is untouched byte for byte, sha256=%s)"
              % (reading["where"], reading["named"], self.paths["kept"], self.kept_sha[:16]))

    def test_the_progress_stopped_at_the_boundary_the_cancel_landed_on(self):
        prog = progress_of(self.proc, CANCELLED_STEP)
        self.assertEqual(prog["per_frame"], "1", prog)
        self.assertEqual(prog["monotone"], "1", prog)
        self.assertGreaterEqual(int(prog["frames"]), CANCEL_AT,
                                "the cancel was pressed after %d progress events but only %s were delivered: %s"
                                % (CANCEL_AT, prog["frames"], prog))
        self.assertLess(int(prog["frames"]), int(prog["frame_total"]),
                        "the cancel was pressed after event %d of a %s-event run, yet every frame was delivered"
                        " (%s of %s): the cancel changed nothing until the very end: %s"
                        % (CANCEL_AT, prog["frame_total"], prog["frames"], prog["frame_total"], prog))
        self.assertEqual(int(prog["session_frames"]), int(prog["frames"]), prog)
        self.assertEqual(int(prog["session_last"]), int(prog["frame_last"]), prog)
        self.assertGreater(int(prog["session_pumps"]), 0, prog)
        self.assertEqual(prog["widget_seen"], "1",
                         "the progress cell was never written to during the cancelled export: %s" % prog)
        self.assertIn(catalog_text(CANCEL_KEY), prog["widget_during_text"],
                      "the progress cell did not offer the cancel while the export was running: %r" % prog["widget_during_text"])
        print("[T68] cancel: the progress stopped at %s/%s (delivered %s events, last at %s ms, this op took %s ms)"
              % (prog["frame_last"], prog["frame_total"], prog["frames"], prog["last_event_ms"], prog["op_ms"]))

    def test_the_file_that_was_already_there_is_untouched_and_nothing_half_written_remains(self):
        self.assertEqual(sha256_of(self.paths["kept"]), self.kept_sha,
                         "the cancelled export wrote to the file that was already there: %s" % self.paths["kept"])
        self.assertEqual(part_files(self.paths["kept"]), [],
                         "half a product was left next to the target: %s" % part_files(self.paths["kept"]))
        for name in ("no_session", "no_motion", "missing"):
            self.assertFalse(os.path.exists(absolute(self.paths[name])),
                             "the refused export left a product behind: %s" % self.paths[name])
        print("[T68] cancel: %s still holds its %d bytes (sha256=%s), no .part file anywhere in that directory"
              % (self.paths["kept"], len(SENTINEL_BYTES), self.kept_sha[:16]))

    def test_cancelling_costs_exactly_one_command_and_leaves_no_half_undo_point(self):
        before = step_of(self.proc, CANCELLED_STEP - 1)["state_fields"]
        step = step_of(self.proc, CANCELLED_STEP)
        self.assertEqual((before["undo_depth"], before["undo_cursor"]), ("1", "0"), before)
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "the cancel wrote more than the one line every command gets: %s" % step["raw"])
        self.assertEqual(step["account_delta"], "0",
                         "the cancelled export wrote a session-account line: it installed nothing and left the"
                         " session untouched, so what happened belongs to the front-end record: %s" % step["raw"])
        self.assertEqual(step["record_delta"], "1", step["raw"])
        self.assertEqual((step["state_fields"]["undo_depth"], step["state_fields"]["undo_cursor"]),
                         (before["undo_depth"], before["undo_cursor"]),
                         "the cancelled export moved the undo stack (a half undo point): %s" % step["raw"])
        print("[T68] cancel: one command line, undo stack unchanged at depth %s cursor %s"
              % (step["state_fields"]["undo_depth"], step["state_fields"]["undo_cursor"]))

    def test_exporting_again_in_the_same_session_gives_the_never_cancelled_bytes(self):
        step = step_of(self.proc, AFTER_CANCEL_STEP)
        self.assertEqual(step["ok"], "1", "the export after the cancel was not green: %s" % step["raw"])
        self.assertNotIn("ALREADY RUNNING", step["message"],
                         "the session was still blocked by the cancelled export: %s" % step["raw"])
        self.assertEqual(sha256_of(self.paths["after"]), self.cli_sha,
                         "the export after the cancel is not byte-for-byte the never-cancelled product "
                         "(the CLI product of the same session):\n  GUI %s\n  CLI %s"
                         % (sha256_of(self.paths["after"]), self.cli_sha))
        prog = assert_frame_progress(self, self.proc, note=self.note)
        assert_cancel_is_written(self, step, prog, note=self.note)
        print("[T68] after the cancel the same session exports again: %s bytes sha256=%s == CLI %s (the whole range "
              "1..%s in %s progress events)" % (os.path.getsize(absolute(self.paths["after"])),
                                                sha256_of(self.paths["after"])[:16], self.cli_sha[:16],
                                                prog["frame_last"], prog["frames"]))


class CancelLandsInTheTailSegmentTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.relpath(gt.require_miku(), ROOT).replace(os.sep, "/")
        cls.motion = os.path.relpath(gt.require_lamb(), ROOT).replace(os.sep, "/")
        cls.product = work("real/tail-cancel.vmd")
        cls.proc = run_probe(one_call("open_model", path=cls.model), one_call("open_motion", path=cls.motion),
                             one_call("export_baked_vmd", path=cls.product),
                             env={CANCEL_ENV: str(TAIL_CANCEL_AFTER)})
        cls.reading = cancel_reading(cls.proc, None, cls.product, step_of(cls.proc, 1)["state_fields"])

    def test_the_outcome_names_the_stage_and_the_step_that_pass_reached(self):
        verdict = tail_cancel_verdict(self.reading)
        if not verdict["ok"] and self.reading["where"] != "stage":
            self.fail("the injected cancel (after %d progress events) did not land in the tail segment at all:"
                      " %s\n%s" % (TAIL_CANCEL_AFTER, verdict["why"], step_of(self.proc)["raw"]))
        self.assertTrue(verdict["ok"], "the conclusion does not name the segment the cancel landed in: %s\n%s"
                        % (verdict["why"], step_of(self.proc)["raw"]))
        print("[T68] tail cancel: the outcome names %r=%r at step %s/%s (the frame bake had reached %s of %s,"
              " that segment reports no frame at all)"
              % (self.reading["where"], self.reading["named"], self.reading["stage_step"],
                 self.reading["stage_steps"], self.reading["frame"], self.reading["total"]))

    def test_the_cancel_in_the_tail_is_a_real_cancel(self):
        prog = self.reading["progress"]
        self.assertIsNotNone(prog, step_of(self.proc)["raw"])
        self.assertEqual(prog["stage"], "finalize",
                         "the tail segment never reached the front end, so this run is not about the tail at all: %s" % prog)
        self.assertGreaterEqual(int(prog["stages"]), 1, prog)
        self.assertEqual(int(prog["frame_last"]), int(prog["frame_total"]),
                         "the frame bake had not finished when the cancel landed (so it did not land in the tail): %s" % prog)
        verdict = cancel_verdict(self.reading, "", False)
        self.assertTrue(verdict["ok"], "the cancel that landed in the tail is not a real cancel: %s\n%s"
                        % (verdict["why"], step_of(self.proc)["raw"]))
        self.assertFalse(os.path.isfile(absolute(self.product)),
                         "the cancelled export installed a product after all: %s" % self.product)
        print("[T68] tail cancel: the product was never installed (%s does not exist), no half product next to it,"
              " progress %s/%s frames with %s stage event(s) (%s %s/%s)"
              % (self.product, prog["frame_last"], prog["frame_total"], prog["stages"], prog["stage"],
                 prog["stage_step"], prog["stage_steps"]))

    def test_a_conclusion_that_falls_back_to_the_frame_number_goes_red(self):
        reading = self.reading
        old = reading["message"].replace(
            "CANCELLED after frame %d of %d (the frame bake was complete), inside the '%s' stage at step %d/%d"
            % (reading["frame"], reading["total"], reading["stage"], reading["stage_step"], reading["stage_steps"]),
            "CANCELLED at frame %d of %d" % (reading["frame"], reading["total"]))
        self.assertNotEqual(old, reading["message"],
                            "the conclusion no longer has the shape this red arm swaps (the tail clause moved):"
                            " %s" % reading["message"][:300])
        control = tail_cancel_verdict(reading)
        self.assertTrue(control["ok"], "the control run has to be green under this criterion first: %s" % control["why"])
        self.assertTrue(cancel_verdict(with_message(reading, old), "", False)["ok"],
                        "the old wording is not what the 'result discarded' criterion catches: that one is about the"
                        " thrown-away result, this one is about the segment being named")
        verdict = tail_cancel_verdict(with_message(reading, old))
        self.assertFalse(verdict["ok"],
                         "a conclusion that falls back to the frame number passed the tail criterion: %s" % verdict["why"])
        self.assertIn("does not name", verdict["why"], verdict["why"])
        print("[T68] tail cancel counter-proof (the old wording, 'at frame N of N'): %s" % verdict["why"])


class TheCriterionGoesRedForFakeCancelsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.paths, cls.kept_sha = cancel_window_run()

    def test_without_a_cancel_the_same_criterion_goes_red(self):
        reading = cancel_reading(self.proc, AFTER_CANCEL_STEP, self.paths["after"],
                                 step_of(self.proc, AFTER_CANCEL_STEP - 1)["state_fields"])
        verdict = cancel_verdict(reading, "", False)
        self.assertFalse(verdict["ok"],
                         "a completed export (the product really landed) passed the cancel criterion: %s" % verdict["why"])
        self.assertIn("ok=1", verdict["why"], verdict["why"])
        self.assertIn("left a product behind", verdict["why"], verdict["why"])
        print("[T68] counter-proof 1 (the cancel is not offered at all): %s" % verdict["why"])

    def test_a_cancel_whose_result_is_never_discarded_goes_red(self):
        reading = cancel_reading(self.proc, CANCELLED_STEP, self.paths["kept"],
                                 step_of(self.proc, CANCELLED_STEP - 1)["state_fields"])
        control = cancel_verdict(reading, self.kept_sha, True)
        self.assertTrue(control["ok"], "the control run has to be green under this criterion first: %s" % control["why"])
        fake = with_message(reading, reading["message"].replace(
            DISCARDED_OUTCOME,
            "the operator was allowed to run to completion and its result was then dropped"))
        self.assertNotEqual(fake["message"], reading["message"],
                            "the sentence this counter-proof swaps is not in the conclusion any more (%r): the anchor"
                            " moved, so this red arm has to be re-shaped with it" % DISCARDED_OUTCOME)
        verdict = cancel_verdict(fake, self.kept_sha, True)
        self.assertFalse(verdict["ok"],
                         "a fake cancel (nothing installed, but the bake was never thrown away) passed the criterion: %s"
                         % verdict["why"])
        self.assertIn("NOT discarded", verdict["why"], verdict["why"])
        self.assertNotIn("left a product behind", verdict["why"],
                         "this red arm has to red on the discarded anchor, not on a half product being left behind: %s"
                         % verdict["why"])
        print("[T68] counter-proof 2 (the bake is not thrown away, the work runs to completion): %s" % verdict["why"])




def progress_line(**overrides):
    fields = {
        "index": 1, "ticks": 4500, "op_ms": 5000, "events": 40, "frames": 40,
        "frame_first": 1, "frame_last": 40, "frame_total": 40, "per_frame": 1, "monotone": 1,
        "stages": 1, "stage": "finalize", "stage_step": 1, "stage_steps": 1,
        "first_event_ms": 100, "last_event_ms": 4600, "seq": "1,2,3",
        "widget_seen": 1, "widget_visible_during": 1, "widget_ahead_max": 0, "widget_behind_max": 0,
        "widget_low": 1, "widget_high": 40, "widget_during_value": 20, "widget_during_max": 40,
        "widget_during_text": "20/40", "widget_found": 1, "widget_value": 40, "widget_max": 40,
        "widget_visible": 1, "widget_text": "40/40",
        "feedback_wired": 1, "feedback_mode": "signal", "feedback_callbacks": 1,
        "feedback_widget_writes": 1, "feedback_thrown": 0,
        "session_frames": 40, "session_first": 1, "session_last": 40, "session_total": 40,
        "session_per_frame": 1, "session_monotone": 1, "session_stages": 1,
        "session_stage": "finalize", "session_pumps": 900, "session_callback_errors": 0,
        "session_callback_error": "",
    }
    fields.update(overrides)
    return ("[PROGRESS] window op %(index)d ticks=%(ticks)d op_ms=%(op_ms)d events=%(events)d"
            " frames=%(frames)d frame_first=%(frame_first)d frame_last=%(frame_last)d frame_total=%(frame_total)d"
            " per_frame=%(per_frame)d monotone=%(monotone)d stages=%(stages)d stage=%(stage)s"
            " stage_step=%(stage_step)d/%(stage_steps)d first_event_ms=%(first_event_ms)d"
            " last_event_ms=%(last_event_ms)d seq=%(seq)s widget_seen=%(widget_seen)d"
            " widget_visible_during=%(widget_visible_during)d widget_ahead_max=%(widget_ahead_max)d"
            " widget_behind_max=%(widget_behind_max)d widget_low=%(widget_low)d widget_high=%(widget_high)d"
            " widget_during_value=%(widget_during_value)d widget_during_max=%(widget_during_max)d"
            " widget_during_text='%(widget_during_text)s' widget_found=%(widget_found)d"
            " widget_value=%(widget_value)d widget_max=%(widget_max)d widget_visible=%(widget_visible)d"
            " widget_text='%(widget_text)s' feedback_wired=%(feedback_wired)d"
            " feedback_mode=%(feedback_mode)s feedback_callbacks=%(feedback_callbacks)d"
            " feedback_widget_writes=%(feedback_widget_writes)d feedback_thrown=%(feedback_thrown)d"
            " session_frames=%(session_frames)d session_first=%(session_first)d"
            " session_last=%(session_last)d session_total=%(session_total)d"
            " session_per_frame=%(session_per_frame)d session_monotone=%(session_monotone)d"
            " session_stages=%(session_stages)d session_stage=%(session_stage)s"
            " session_pumps=%(session_pumps)d session_callback_errors=%(session_callback_errors)d"
            " session_callback_error='%(session_callback_error)s'") % fields


class DoctoredReading(object):

    def __init__(self, line):
        self.stdout = line + "\n"
        self.stderr = ""


class TheResponsivenessCriterionCanGoRedTest(unittest.TestCase):

    def why_red(self, text):
        with self.assertRaises(AssertionError) as caught:
            assert_responsive(self, DoctoredReading(text), note="a doctored reading")
        return str(caught.exception)

    def test_the_healthy_reading_is_green_first(self):
        assert_responsive(self, DoctoredReading(progress_line()), note="the control reading")

    def test_progress_dumped_at_the_end_goes_red_and_names_that(self):
        why = self.why_red(progress_line(op_ms=5000, first_event_ms=4900, last_event_ms=5000))
        self.assertIn("dumped at the end", why, why)

    def test_progress_arriving_in_one_lump_goes_red_and_names_that(self):
        why = self.why_red(progress_line(op_ms=5000, first_event_ms=100, last_event_ms=200))
        self.assertIn("arrived in one lump", why, why)

    def test_a_frozen_window_goes_red_on_the_tick_arm(self):
        why = self.why_red(progress_line(ticks=0, op_ms=0, first_event_ms=0, last_event_ms=0))
        self.assertIn("did not turn **even once**", why, why)

    def test_a_session_that_never_asks_goes_red_on_the_pump_arm(self):
        why = self.why_red(progress_line(session_pumps=0))
        self.assertIn("never asked the window", why, why)

    def test_an_export_that_reports_no_duration_goes_red(self):
        why = self.why_red(progress_line(op_ms=0, first_event_ms=0, last_event_ms=0))
        self.assertIn("no duration", why, why)


if __name__ == "__main__":
    unittest.main(verbosity=2)
