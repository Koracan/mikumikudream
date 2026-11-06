#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 19：导出是一件作业。发起那一次只答"已开始"，结果从读数 export_progress 里读。

削过（票 13）：原来这里还判长真资产那一族的五条与三条拒绝臂，长真资产那几条与夹具那几条是同一件坏事，
拒绝面与 test_63 重复。重新立的条件：进度在某个入口上不再有读数可读。

第二轮（误咬表）：又删了 7 条（长真资产骨数/末帧、取消的账本拆分与 undo 数字、尾段阶段名、doctored 结论句、
判据自己的读数形状三条）。

第三轮（稳不住就删）：删掉「导出期间事件循环真的转过」那一条，连同它的判据函数与那本 doctored 读数 ——
它判的是两个墙钟比值，而分母里装着泵看不见的那一段。

削过（票 15c）：删了两句判词（progress callback threw / left a product behind）。

削过（票 19）：导出不再等在调用里，于是这条判据按行为改了几处名与形 ——
「进度事件」这一格由读数自己的计数器答（工作线程逐帧折进去，仍是 +1、单调）；
「逐帧事件序列 seq=」与「回调抛异常」随回调一起消失（前台不再有每个事件一个读者）；
「条比读数慢 / 条不动是假进度」两条消失（条的唯一来源就是这条读数，假进度在结构上不可能）；
判「调用不等」的那一臂改读「导出期间再发起一次按名拒绝」（第一次调用回来时飞行还在跑，这是不看钟的见证）；
判「取消」的那一臂改由脚本问 export_progress 采样、按读数说 finished 才读产物；
把文件按住那一钩子搬进了读数那条路（$MMDM_EXPORT_HOLD 现在按住的是读它的人）。
重新立的条件：导出结果在某个入口上不再有读数可读，或读数不再由工作线程逐帧折出来。
"""
import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import text_of  # noqa: E402
from test_70_atomic_bake_products import (  # noqa: E402
    export_reading as the_export_reading, export_readings, one_call, one_step, run_probe as the_python_entry, run_raw,
    script_path, steps, steps_named, the_fixtures_opened,
)
from test_82_i18n_catalog import i18n_blocks, read_catalog  # noqa: E402
from test_63_export_baked_vmd import sha256_of, absolute  # noqa: E402
from door_support import door, door_script, wait_for_the_export  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"

TMP = tmp_root.tmp_dir("t68-export-progress")

# 控件文案随语言变：语言在这里点名，期望值只从 i18n/catalog.tsv 取，不跟机器区域走
UI_LANGUAGE = "zh"
CANCEL_KEY = "export.progress.cancel"
CANCEL_BUTTON_KEY = "export.cancel"
CANCEL_BUTTON_TIP_KEY = "export.cancel_tooltip"
CANCEL_OUTCOME = "this export CAN BE CANCELLED"
CANCEL_RUN_OUTCOME = "CANCELLED "
NOTHING_INSTALLED_OUTCOME = "NOTHING WAS INSTALLED"
DISCARDED_OUTCOME = "operator call that was already in flight is discarded"
ALREADY_RUNNING_OUTCOME = "ALREADY RUNNING"
CANCEL_ENV = "MMDM_EXPORT_CANCEL_AFTER"
CANCEL_AT = 5
SENTINEL_BYTES = b"this file was already here\n"
SETTLE_READINGS = 600
SETTLE_PAUSE = 0.2


def run_probe(*calls, **kwargs):
    env = dict(kwargs.pop("env", None) or {})
    env.setdefault("MMDM_UI_LANG", UI_LANGUAGE)
    return the_python_entry(*calls, env=env, **kwargs)


def run_a_script(source, env=None):
    extra = dict(env or {})
    extra.setdefault("MMDM_UI_LANG", UI_LANGUAGE)
    return run_raw("python", "--profile", "none", "--script", script_path(source), env=extra)


def the_real_opened(model, motion):
    return door(absolute(model), absolute(motion))


def the_cancel_script(model, motion, paths):
    """一整段真资产的飞行：发起、再发起（被拒）、取消、采样、等读数自己说 finished、再采样、再导出。

    中间那段等是**被取消那次烘焙走到自己尽头**的见证：烘焙本身打断不了，所以会话要等它走完才空出来，
    而那件事只有读数能说（不读钟）。"""
    return ("import mmdm\n"
            "import time\n"
            "\n"
            "def call(name, **params):\n"
            "    try:\n"
            "        mmdm.invoke_operator(name, **params)\n"
            "    except Exception:\n"
            "        pass\n"
            "\n"
            + door_script(absolute(model), absolute(motion))
            + "call('export_baked_vmd', path=%r)\n" % paths["kept"]
            + "call('export_baked_vmd', path=%r)\n" % paths["again"]
            + "call('cancel_export')\n"
            + "call('export_progress')\n"
            + "for _ in range(%d):\n" % SETTLE_READINGS
            + "    if mmdm.invoke_operator('export_progress')['data'].get('finished'):\n"
              "        break\n"
              "    time.sleep(%r)\n" % SETTLE_PAUSE
            + "call('export_progress')\n"
            + "call('export_baked_vmd', path=%r)\n" % paths["after"])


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


def reading_of(proc, index=None, kind=None):
    found = export_readings(proc, index=index, kind=kind)
    return found[-1] if found else None


def live_range(step):
    return int(step["state_fields"]["start"]), int(step["state_fields"]["end"])


def assert_the_frame_reading(test, reading, expected, note=""):
    test.assertEqual(reading["started"], "1", reading)
    test.assertEqual(int(reading["frames"]), expected,
                     "the reading counts %s frames, the live range of the session is %d: %s\n%s"
                     % (reading["frames"], expected, reading, note))
    test.assertEqual(int(reading["frame_first"]), 1, "the first frame the reading saw is not 1: %s" % reading)
    test.assertEqual(int(reading["frame_last"]), expected, "the reading did not reach 100%%: %s" % reading)
    test.assertEqual(int(reading["frame_total"]), expected, reading)
    test.assertEqual(reading["per_frame"], "1",
                     "the frames are not +1 per frame (a skipped number or a repeat => the progress does not "
                     "follow the frames): %s" % reading)
    test.assertEqual(reading["monotone"], "1", "the frame sequence is not monotonically non-decreasing: %s" % reading)
    test.assertGreater(int(reading["stages"]), 0,
                       "the segment after the frame bake (the 'finalize' stage) is not named: %s" % reading)
    test.assertNotEqual(reading["stage"], "-", "the stage name is empty: %s" % reading)


def assert_the_samples_do_not_go_backwards(test, reading):
    test.assertEqual(reading["sampled_monotone"], "1",
                     "the samples the front end took of the reading while it waited are not non-decreasing: %s"
                     % reading)
    samples = [int(item) for item in reading["frame_samples"].split(",") if item]
    test.assertTrue(samples, "the wait took no sample of the reading at all: %s" % reading)
    test.assertEqual(samples, sorted(samples), "the sampled frame counts are not non-decreasing: %s" % samples)
    test.assertEqual(samples[-1], int(reading["frame_total"]),
                     "the last sample is not the whole range: %s" % samples)


def assert_the_progress_cell_followed(test, reading, note=""):
    test.assertEqual(reading["widget_found"], "1", "the widget mmdm_progress is not in the tree: %s" % reading)
    test.assertEqual(reading["widget_seen"], "1", "the widget was never written to: %s" % reading)
    test.assertEqual(int(reading["widget_ahead_max"]), 0,
                     "the progress bar ran AHEAD of the reading it is written from (ahead_max=%s): %s"
                     % (reading["widget_ahead_max"], reading))
    test.assertEqual(int(reading["widget_value"]), int(reading["frame_total"]),
                     "after the export the progress bar is not at 100%% (value=%s total=%s): %s\n%s"
                     % (reading["widget_value"], reading["frame_total"], reading, note))
    test.assertLess(int(reading["widget_low"]), int(reading["widget_high"]),
                    "the progress bar stayed on the same value all the time (low=%s high=%s): %s"
                    % (reading["widget_low"], reading["widget_high"], reading))


def assert_the_cancel_is_offered(test, reading, note=""):
    test.assertIn(catalog_text(CANCEL_KEY), reading["widget_during_text"],
                  "the progress cell (the interface) never said that this export can be cancelled: %r\n%s"
                  % (reading["widget_during_text"], note))


def assert_the_cancel_control_is_the_catalog_row(test, proc, note=""):
    panels = i18n_blocks(proc)["window i18n after-ops"]["panels"]
    test.assertEqual(catalog_text(CANCEL_BUTTON_KEY), panels.get("progress_cancel", "?"),
                     "the cancel control does not carry the catalog row %s (the interface copy has to come from the "
                     "catalog): %r\n%s" % (CANCEL_BUTTON_KEY, panels.get("progress_cancel"), note))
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


def cancelled_reading_problems(reading):
    """一条读数是不是"取消落在某个帧边界上、什么都没装"的那一份（空列表 = 是）。"""
    if reading is None:
        return ["there is no reading of this export at all"]
    problems = []
    if reading["started"] != "1":
        problems.append("the reading does not say an export was started")
    if reading["finished"] != "1":
        problems.append("the reading is not finished, so the cancel has no verdict")
    if reading["cancelled"] != "1":
        problems.append("the reading does not say the export was cancelled")
    if reading["ok"] != "0":
        problems.append("a cancelled export reported success (ok=%s)" % reading["ok"])
    if int(reading["frame_last"]) >= int(reading["frame_total"]):
        problems.append("the cancel landed only after every frame (%s of %s)"
                        % (reading["frame_last"], reading["frame_total"]))
    for needle in (CANCEL_RUN_OUTCOME, NOTHING_INSTALLED_OUTCOME, DISCARDED_OUTCOME):
        if needle not in reading["problem"]:
            problems.append("the verdict does not carry %r: %s" % (needle, reading["problem"][:300]))
    if not re.search(r"CANCELLED (before frame 1|at frame \d+ of \d+)", reading["problem"]):
        problems.append("the verdict does not say where the cancel landed: %s" % reading["problem"][:300])
    return problems


class TheExportIsAJobTest(unittest.TestCase):
    """发起那一次只答"已开始"，产物与它的账在读数里；进度条由读数写，一样跟着走。"""

    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.product = work("one/gui-product.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.source_sha = {cls.model: sha256_of(cls.model), cls.motion: sha256_of(cls.motion)}
        cls.proc = run_probe(*the_real_opened(cls.model, cls.motion), one_call("export_baked_vmd", path=cls.product))
        cls.blob = text_of(cls.proc)
        cls.note = ("  the one window call: mmdm_gui.exe python --profile none --script"
                    " new_project / add_model(path=%s) / open_motion(path=%s) / export_baked_vmd(path=%s)"
                    % (cls.model, cls.motion, cls.product))

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob[-4000:])
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_call_answered_and_the_reading_carries_the_product(self):
        step = steps_named(self.proc, "export_baked_vmd")[-1]
        self.assertEqual(step["ok"], "1", "the export call must report ok=1 (it answered as soon as the bake"
                                         " began): %s" % step["raw"])
        self.assertEqual(step["status"], "ok", step["raw"])
        self.assertIn("STARTED", step["message"],
                      "the answer of the call does not say that the bake was started and that it does not wait: %s"
                      % step["raw"])
        self.assertIn("CANCELLED", step["message"].upper(), step["raw"])
        reading = reading_of(self.proc, kind="EXPORT")
        self.assertIsNotNone(reading, "the probe printed no [EXPORT] line: %s" % self.blob[-4000:])
        self.assertEqual(reading["finished"], "1", reading)
        self.assertEqual(reading["ok"], "1", reading)
        self.assertEqual(reading["cancelled"], "0", reading)
        self.assertEqual(os.path.normcase(reading["product"]), os.path.normcase(absolute(self.product)),
                         "the reading names another product than the one this call named: %s" % reading)
        size, sha = os.path.getsize(absolute(self.product)), sha256_of(self.product)
        self.assertGreater(size, 0, "the product has 0 bytes: %s" % self.product)
        self.assertEqual(int(reading["product_bytes"]), size,
                         "the reading reports %s bytes, on disk there are %d: %s"
                         % (reading["product_bytes"], size, reading))
        self.assertEqual(reading["product_sha256"], sha,
                         "the reading reports sha256=%s, the bytes on that path are sha256=%s"
                         % (reading["product_sha256"], sha))
        for relative, digest in self.source_sha.items():
            self.assertEqual(sha256_of(relative), digest,
                             "the export changed the source file: %s" % relative)
        print("[T68] the reading: %s %s bytes sha256=%s (frames %s..%s of %s, stage %s %s/%s)"
              % (reading["product"], reading["product_bytes"], reading["product_sha256"][:16],
                 reading["frame_first"], reading["frame_last"], reading["frame_total"],
                 reading["stage"], reading["stage_step"], reading["stage_steps"]))

    def test_the_reading_is_the_real_frame_sequence(self):
        reading = reading_of(self.proc, kind="EXPORT")
        start, end = live_range(steps_named(self.proc, "export_baked_vmd")[-1])
        assert_the_frame_reading(self, reading, end - start + 1, note=self.note)
        assert_the_samples_do_not_go_backwards(self, reading)
        print("[T68] the reading counts %s frames (+1=%s, monotone=%s), %s stage event(s) (last %s); the wait"
              " sampled %s of them: %s"
              % (reading["frames"], reading["per_frame"], reading["monotone"], reading["stages"], reading["stage"],
                 reading["polls"], reading["frame_samples"]))

    def test_the_progress_cell_follows_the_reading(self):
        reading = reading_of(self.proc, kind="EXPORT")
        assert_the_progress_cell_followed(self, reading, note=self.note)
        assert_the_cancel_is_offered(self, reading, note=self.note)
        assert_the_cancel_control_is_the_catalog_row(self, self.proc, note=self.note)
        print("[T68] the progress cell: %s/%s (range %s..%s, ahead=%s behind=%s), it said %r"
              % (reading["widget_value"], reading["widget_max"], reading["widget_low"], reading["widget_high"],
                 reading["widget_ahead_max"], reading["widget_behind_max"], reading["widget_during_text"]))


class TheCallDoesNotWaitTest(unittest.TestCase):
    """调用回来时飞行还在跑（真资产一整段）：第二次发起按名拒绝；取消落在帧边界上、什么都不装；
    被取消那次烘焙走到自己的尽头之后，同一份会话再导出的字节与从没取消过的一样。"""

    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.paths = {"kept": work("cancel/kept.vmd"), "again": work("cancel/again.vmd"),
                     "after": work("cancel/after.vmd")}
        os.makedirs(os.path.dirname(absolute(cls.paths["kept"])), exist_ok=True)
        with open(absolute(cls.paths["kept"]), "wb") as handle:
            handle.write(SENTINEL_BYTES)
        cls.kept_sha = sha256_of(cls.paths["kept"])
        cls.proc = run_a_script(the_cancel_script(cls.model, cls.motion, cls.paths))
        cls.blob = text_of(cls.proc)
        cls.never_cancelled = work("cancel/never-cancelled.vmd")
        run_probe(*the_real_opened(cls.model, cls.motion), one_call("export_baked_vmd", path=cls.never_cancelled))
        cls.note = ("  the same one window call: export_baked_vmd(path=%s) then export_baked_vmd(path=%s)"
                    " (refused: ALREADY RUNNING), cancel_export, one export_progress sample, a wait bounded by the"
                    " reading itself until it says finished, one more sample, then export_baked_vmd(path=%s)"
                    % (cls.paths["kept"], cls.paths["again"], cls.paths["after"]))

    def test_a_second_export_while_the_first_runs_is_refused_by_name(self):
        first = steps_named(self.proc, "export_baked_vmd")[0]
        second = steps_named(self.proc, "export_baked_vmd")[1]
        self.assertEqual(first["ok"], "1", first["raw"])
        self.assertEqual(second["ok"], "0",
                         "the second export ran although the first one had not finished: the first call had"
                         " waited for the flight, and that is exactly what this ticket removes: %s" % second["raw"])
        self.assertEqual(second["status"], "refused", second["raw"])
        self.assertIn(ALREADY_RUNNING_OUTCOME, second["message"],
                      "the refusal does not name the state it is about: %s" % second["raw"])
        print("[T68] the call answered while the flight ran; a second export was refused: %s"
              % second["message"][:200])

    def test_the_cancel_settles_as_a_cancelled_reading(self):
        cancel = steps_named(self.proc, "cancel_export")[-1]
        self.assertEqual(cancel["ok"], "1", "the cancel was not accepted while the export was running: %s"
                         % cancel["raw"])
        sampled = steps_named(self.proc, "export_progress")
        first = reading_of(self.proc, int(sampled[0]["index"]))
        self.assertEqual(first["started"], "1", first)
        self.assertEqual(first["finished"], "0",
                         "the reading said the export had finished right after the cancel although its bake was"
                         " still running: the job's end and the bake's end are not the same event: %s" % first)
        reading = reading_of(self.proc, int(sampled[-1]["index"]))
        problems = cancelled_reading_problems(reading)
        self.assertEqual(problems, [], "; ".join(problems))
        print("[T68] the cancel settled: %s" % reading["problem"][:260])

    def test_the_cancelled_run_settled_and_deleted_its_temporary_directory(self):
        settled = reading_of(self.proc, kind="EXPORT")
        self.assertIsNotNone(settled, "the probe printed no [EXPORT] line: %s" % self.blob[-2000:])
        first = steps_named(self.proc, "export_baked_vmd")[0]
        scratch = reading_of(self.proc, int(first["index"]))["scratch"]
        self.assertNotEqual(scratch, "-", "the reading names no temporary directory when the export starts")
        self.assertFalse(os.path.exists(scratch),
                         "the cancelled export left its temporary directory behind: %s" % scratch)
        self.assertEqual(sha256_of(self.paths["kept"]), self.kept_sha,
                         "the cancelled export wrote to the file that was already there: %s" % self.paths["kept"])
        self.assertEqual(part_files(self.paths["kept"]), [],
                         "half a product was left next to the target: %s" % part_files(self.paths["kept"]))
        self.assertFalse(os.path.exists(absolute(self.paths["again"])),
                         "the refused export left a product behind: %s" % self.paths["again"])
        print("[T68] the temporary directory of the cancelled export is gone: %s; the target still holds its %d"
              " bytes (sha256=%s)" % (scratch, len(SENTINEL_BYTES), self.kept_sha[:16]))

    def test_exporting_again_in_the_same_session_gives_the_never_cancelled_bytes(self):
        after = steps_named(self.proc, "export_baked_vmd")[-1]
        self.assertEqual(after["ok"], "1", "the export after the cancel was not green: %s" % after["raw"])
        self.assertNotIn(ALREADY_RUNNING_OUTCOME, after["message"],
                         "the session was still blocked by the cancelled export: %s" % after["raw"])
        self.assertEqual(sha256_of(self.paths["after"]), sha256_of(self.never_cancelled),
                         "the export after the cancel is not byte-for-byte the never-cancelled product:\n  after %s\n"
                         "  never %s" % (sha256_of(self.paths["after"]), sha256_of(self.never_cancelled)))
        reading = reading_of(self.proc, kind="EXPORT")
        self.assertEqual(os.path.normcase(reading["product"]), os.path.normcase(absolute(self.paths["after"])),
                         "the settled reading is not about the export that ran after the cancel: %s" % reading)
        print("[T68] after the cancel the same session exported again: %s bytes sha256=%s"
              % (os.path.getsize(absolute(self.paths["after"])), sha256_of(self.paths["after"])[:16]))


class TheCancelControlStopsARealBakeTest(unittest.TestCase):
    """真窗口那一格取消控件按下去：工作线程在下一个帧边界上停，盘上不留半个产物，读数说它落在哪。"""

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.relpath(gt.require_miku(), ROOT).replace(os.sep, "/")
        cls.motion = os.path.relpath(gt.require_lamb(), ROOT).replace(os.sep, "/")
        cls.product = work("real/cancel-control.vmd")
        cls.proc = run_probe(*door(cls.model, cls.motion), one_call("export_baked_vmd", path=cls.product),
                             env={CANCEL_ENV: str(CANCEL_AT)})
        cls.blob = text_of(cls.proc)
        cls.reading = reading_of(cls.proc, kind="EXPORT")

    def test_the_window_cancel_control_stopped_the_flight(self):
        self.assertEqual(self.proc.returncode, 0, self.blob[-4000:])
        reading = self.reading
        self.assertIsNotNone(reading, "the probe printed no [EXPORT] line: %s" % self.blob[-4000:])
        self.assertEqual(reading["started"], "1", reading)
        self.assertEqual(reading["finished"], "1", reading)
        problems = cancelled_reading_problems(reading)
        self.assertEqual(problems, [], "the cancel control next to the progress cell did not stop this bake"
                                       " (%s was set to %d): %s\n%s"
                         % (CANCEL_ENV, CANCEL_AT, "; ".join(problems), self.blob[-3000:]))
        print("[T68] the real bake (%s frames) was stopped by the window's own cancel control: %s"
              % (reading["frame_total"], reading["problem"][:240]))

    def test_the_product_was_never_installed(self):
        self.assertFalse(os.path.exists(absolute(self.product)),
                         "the cancelled export left a product behind: %s" % self.product)
        self.assertEqual(part_files(self.product), [], "half a product was left next to the target")
        scratch = self.reading["scratch"]
        self.assertNotEqual(scratch, "-", "the reading names no temporary directory: %s" % self.reading)
        self.assertFalse(os.path.exists(scratch),
                         "the cancelled export left its temporary directory behind: %s" % scratch)
        print("[T68] nothing on %s, no .part file, and %s is gone" % (self.product, scratch))

    def test_the_progress_cell_was_lit_and_said_it_could_be_cancelled(self):
        assert_the_cancel_is_offered(self, self.reading)
        self.assertEqual(self.reading["widget_seen"], "1",
                         "the progress cell was never written to during the cancelled bake: %s" % self.reading)
        print("[T68] the cell said %r while the bake was being stopped" % self.reading["widget_during_text"])


class TheCriterionGoesRedForFakeCancelsTest(unittest.TestCase):
    """反证：同一个判决套在一次正常跑完的导出上是红的（它没有取消，产物真的落地了）。"""

    @classmethod
    def setUpClass(cls):
        cls.product = work("counter-proof/complete.vmd")
        cls.proc = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.product))
        cls.reading = reading_of(cls.proc, kind="EXPORT")

    def test_a_completed_export_is_not_a_cancelled_one(self):
        self.assertTrue(os.path.isfile(absolute(self.product)), "the completed export installed nothing")
        problems = cancelled_reading_problems(self.reading)
        self.assertTrue(problems, "a completed export (the product really landed) passed the cancel verdict: %s"
                        % self.reading)
        print("[T68] counter-proof: the completed export is not a cancelled one -- %s" % "; ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
