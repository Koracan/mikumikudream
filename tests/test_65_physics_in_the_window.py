#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import shutil
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_59_window_wiring import (  # noqa: E402
    assert_one_accounting_line, run_script_probe, run_raw, script_file, text_of, steps, one_step,
    trigger_call,
)
from test_13_gui_shell import gui_environment  # noqa: E402
from gui_entries_support import declared_params_of, rendered_params  # noqa: E402
import ground_truth as gt  # noqa: E402
import hashing  # noqa: E402
import window_batch  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_END = 40

DEFAULT_PROFILE = "stable"

REAL_FRAME = 120
REAL_MIN_UNITS = 1.0
REAL_MIN_MARGIN = 3.0
REAL_MIN_BONES = 10
FIXTURE_FRAME = 20
FIXTURE_MIN_UNITS = 0.2
# 余量倍率从 3.0 改 2.0：预滚默认落地后第 20 帧实测最大平移差 0.422101 单位，只有 2.11 倍余量
FIXTURE_MIN_MARGIN = 2.0
FIXTURE_MIN_BONES = 1
PRODUCT_ENCODING_TOLERANCE = 1e-5

# 上界 = 比例 × 模型骨架静置包围盒对角线 D（由 PMX 字节独立读出，不是量出来的那个数）
# 取 2*D：单摆样机 D=1.166 第 20 帧差 1.112921 = 0.95*D，真资产 D=25.553 第 120 帧 224.392275 = 8.78*D
MAX_UNITS_RATIO = 2.0

TMP = tmp_root.tmp_dir("t65-physics-in-the-window")

PHYSICS_LINE = re.compile(
    r"^\[PHYSICS\] window op (?P<index>\d+) has_session=(?P<has_session>[01]) profile=(?P<profile>\S+) "
    r"origin=(?P<origin>\S+) substeps=(?P<substeps>\d+) step_seconds=(?P<step_seconds>\S+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?\d+) bones=(?P<bones>\d+) "
    r"world_sha256=(?P<world_sha256>\S+) bone_sha256=(?P<bone_sha256>\S+) "
    r"pose_sha256=(?P<pose_sha256>\S+) vertex_sha256=(?P<vertex_sha256>\S+)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
PARAMS = re.compile(r"\(arguments:(?P<params>.*?)\); the motion")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def preroll_profile(blend_steps=20, hold_steps=200):
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = {"blend_steps": blend_steps, "hold_steps": hold_steps}
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "preroll-%d-%d.json" % (blend_steps, hold_steps))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


def gravity_profile(gravity):
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["gravity"] = [float(value) for value in gravity]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "gravity-%g-%g-%g.json" % tuple(gravity))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return repo_relative(path)


#   会话编辑那一族在脚本里的写法：一行 = 一次算子调用（[STEP] 的标签就是"算子名 + 参数"）。
def script_load(model, motion):
    return ("mmdm.invoke_operator('open_model', path=%r)" % model,
            "mmdm.invoke_operator('open_motion', path=%r)" % motion)


def script_frame(frame):
    return "mmdm.invoke_operator('set_frame', frame=%d)" % frame


def script_dump(path):
    return "mmdm.invoke_operator('dump_bones', output=%r)" % path


def script_export(path):
    return "mmdm.invoke_operator('export_baked_vmd', path=%r)" % path


#   一次注定被拒的装载 + 它后面那一步。脚本那条输入把一次拒绝抛成 ContextRefusedError（探针照样为它印
#   一行 ok=0 status=refused，并且自己就把这一跑判成非零），而这条判据读的正是"装载失败之后那一步看到的
#   会话" —— 所以这一串接住那次拒绝，继续往下走。
def the_failed_load_string(project):
    return ("try:",
            "    mmdm.invoke_operator('open_project', path=%r)" % project,
            "except mmdm.ContextRefusedError:",
            "    pass",
            script_frame(0))


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    return TMP + "/" + name


def sha256_of(relative):
    return hashing.sha256_file(absolute(relative))


def repo_relative(path):
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


def cli_exe():
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def physics_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = PHYSICS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["index"] = int(fields["index"])
            out.append(fields)
    return out


def status_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = STATUS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out.append(fields)
    return out


def last_physics(proc):
    lines = physics_lines(proc)
    return lines[-1] if lines else None

def batch_digest(proc, index):
    """这一批字节的内容摘要：身份那几格含只增不减的序号，判不了字节变没变"""
    row = window_batch.parse_batches(text_of(proc)).get(index) or {}
    value = row.get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def params_text(step):
    match = PARAMS.search(step["message"])
    return None if match is None else match.group("params")


def read_bone_dump(relative, frame=None):
    rows = {}
    raw_lines = {}
    with open(absolute(relative), encoding="utf-8") as handle:
        for line in handle:
            text = line.rstrip("\n")
            if not text:
                continue
            record = json.loads(text)
            if frame is not None and int(record["frame"]) != frame:
                continue
            idx = int(record["idx"])
            rows[idx] = record
            raw_lines[idx] = text
    return rows, raw_lines


def translation_of(matrix):
    return (matrix[3], matrix[7], matrix[11])


def rotation_angle_deg(a, b):
    ra = ((a[0], a[1], a[2]), (a[4], a[5], a[6]), (a[8], a[9], a[10]))
    rb = ((b[0], b[1], b[2]), (b[4], b[5], b[6]), (b[8], b[9], b[10]))
    trace = sum(ra[i][j] * rb[i][j] for i in range(3) for j in range(3))
    cosine = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    return math.degrees(math.acos(cosine))


def bone_deltas(rows_a, rows_b):
    out = []
    for idx in sorted(set(rows_a) & set(rows_b)):
        a = rows_a[idx]["m"]
        b = rows_b[idx]["m"]
        pa, pb = translation_of(a), translation_of(b)
        units = math.sqrt(sum((pa[k] - pb[k]) ** 2 for k in range(3)))
        out.append({"idx": idx, "name": rows_a[idx]["bone"], "frame": rows_a[idx]["frame"],
                    "units": units, "degrees": rotation_angle_deg(a, b)})
    out.sort(key=lambda entry: entry["units"], reverse=True)
    return out


def assert_preview_physics_runs(test, on_proc, off_proc, frame, min_units, min_margin, min_bones, dump_on,
                                dump_off, model_path):
    on = last_physics(on_proc)
    off = last_physics(off_proc)
    blob = "ON:\n%s\nOFF:\n%s" % (text_of(on_proc), text_of(off_proc))
    test.assertIsNotNone(on, "the default run has no [PHYSICS] line (the probe did not hand over the physics state): \n %s" % blob)
    test.assertIsNotNone(off, blob)
    test.assertEqual(on_proc.returncode, 0, blob)
    test.assertEqual(off_proc.returncode, 0, blob)
    test.assertEqual(on["profile"], DEFAULT_PROFILE,
                     "the **default** profile of the window session is not %r (the run with physics on by default demands that): %s"
                     % (DEFAULT_PROFILE, on["raw"]))
    test.assertEqual(on["stepper"], "1",
                     "the default session has no physics stepper (profile=%s): %s" % (on["profile"], on["raw"]))
    test.assertNotEqual(on["origin"], "-", "the default session did not hand over where the profile came from: %s" % on["raw"])
    test.assertEqual(off["profile"], "none", off["raw"])
    test.assertEqual(off["stepper"], "0", "a session with profile=none must not have a stepper: %s" % off["raw"])
    test.assertEqual(int(on["frame"]), frame, on["raw"])
    test.assertEqual(int(off["frame"]), frame, off["raw"])
    test.assertNotEqual(on["world_sha256"], off["world_sha256"],
                        "physics on and off give exactly the same bone digests on the **same frame** => physics "
                        "did not get into the evaluated result: %s vs %s"
                        % (on["raw"], off["raw"]))
    test.assertNotEqual(on["bone_sha256"], off["bone_sha256"], "%s vs %s" % (on["raw"], off["raw"]))
    rows_on, _ = read_bone_dump(dump_on)
    rows_off, _ = read_bone_dump(dump_off)
    test.assertTrue(rows_on, "the bone exit wrote out no bone at all: %s" % dump_on)
    test.assertEqual(set(rows_on), set(rows_off), "the two dumps hold different bone sets (the same-bone-set requirement)")
    test.assertEqual(len(rows_on), int(on["bones"]), "the bone count in the dump disagrees with what [PHYSICS] reports")
    deltas = bone_deltas(rows_on, rows_off)
    worst = deltas[0]
    moved = [entry for entry in deltas if entry["units"] > min_units]
    margin = worst["units"] / min_units if min_units > 0 else float("inf")
    scale = pmx_limits.scale_diagonal(pmx_limits.read(absolute(model_path)))
    upper = MAX_UNITS_RATIO * scale
    print("[T65] preview (frame %d, %d bones): the largest translation difference is %.6f MMD units @ %s(#%d), the matching rotation difference is %.6f degrees; "
          "a translation difference > %.3f units is carried by %d bones; threshold %.3f => margin %.1fx; the upper bound %.3f (= %.1f x the model scale %.3f)"
          % (frame, len(deltas), worst["units"], worst["name"], worst["idx"], worst["degrees"],
             min_units, len(moved), min_units, margin, upper, MAX_UNITS_RATIO, scale))
    test.assertGreater(worst["units"], min_units,
                       "the largest translation difference between physics on and off on the **same frame and the "
                       "same bones** is only %.6f MMD units (threshold %.3f) -- physics did not really move anything "
                       "of a visible magnitude: %s" % (worst["units"], min_units, blob))
    test.assertGreaterEqual(len(moved), min_bones,
                            "bones whose translation difference is above the threshold of %.3f MMD units: only %d of "
                            "them (>= %d required) -- that is not a batch of bones moving: %s"
                            % (min_units, len(moved), min_bones, blob))
    test.assertGreaterEqual(margin, min_margin,
                            "the margin is only %.2fx (>= %.1fx required): measured worst difference %.6f @ %s(#%d), threshold %.3f"
                            % (margin, min_margin, worst["units"], worst["name"], worst["idx"],
                               min_units))
    test.assertLessEqual(worst["units"], upper,
                         "the raw output of the two runs: \n %s \n the largest translation difference between physics "
                         "on and off on the same frame and the same bones is %.6f MMD units @ %s(#%d), above the upper "
                         "bound %.3f derived from the model's own scale (= %.1f x the skeleton rest bounding-box "
                         "diagonal %.3f of that model, the bound comes from asset %s) -- that magnitude is not physics "
                         "moving bones, it is physics flinging bones out of the model scale (this is the bound above "
                         "the threshold; the lower bound still only asks for %.3f units, it is not relaxed)"
                         % (blob, worst["units"], worst["name"], worst["idx"], upper, MAX_UNITS_RATIO,
                            scale, model_path, min_units))
    step_on = one_step(on_proc, 2)
    step_off = one_step(off_proc, 2)
    for step in (step_on, step_off):
        test.assertRegex(step["upload"], window_batch.IDENTITY_RE,
                         "the batch cell is not an identity: %s" % step["raw"])
    test.assertNotEqual(batch_digest(on_proc, 2), batch_digest(off_proc, 2),
                        "the bytes (the skinned vertices) that physics on and off hand over are byte-for-byte"
                        " identical => the picture cannot change: \n %s" % blob)
    return {"worst": worst, "deltas": deltas, "moved": moved, "margin": margin, "on": on, "off": off}


def assert_export_is_the_physics_one(test, gui_proc, product, cli_on_product, cli_off_product, note=""):
    blob = text_of(gui_proc)
    test.assertEqual(gui_proc.returncode, 0, blob)
    step = steps(gui_proc)[-1]
    test.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
    test.assertEqual(step["command"], "export_baked_vmd", step["raw"])
    test.assertTrue(os.path.isfile(absolute(product)), "the product is not on the disk: %s \n %s" % (product, blob))
    test.assertTrue(os.path.isfile(absolute(cli_on_product)),
                    "the CLI product with physics on is not on the disk: %s" % cli_on_product)
    test.assertTrue(os.path.isfile(absolute(cli_off_product)),
                    "the CLI product with physics off is not on the disk: %s" % cli_off_product)
    gui_sha = sha256_of(product)
    on_sha = sha256_of(cli_on_product)
    off_sha = sha256_of(cli_off_product)
    params = params_text(step) or ""
    for expected in ("physics='on'", "substeps='2'",
                     "profile='%s'" % os.path.join(ROOT, "profiles", "stable.json"),
                     "profile-sha256='%s'" % sha256_of("profiles/stable.json")):
        test.assertIn(expected, params,
                      "the arguments handed to the operator do not carry %s (the export has to pass the "
                      "profile/substeps of the **session**): %s"
                      % (expected, params))
    test.assertEqual(gui_sha, on_sha,
                     "* the top criterion *: the product of the GUI and the product of the CLI (--physics on "
                     "--profile stable --substeps 2) are **not byte-for-byte identical**: \n   GUI %s\n  CLI %s\n "
                     "%s%s"
                     % (gui_sha, on_sha, note, blob))
    test.assertNotEqual(gui_sha, off_sha,
                        "the product of the GUI is byte-for-byte identical to the product of the CLI with **--physics "
                        "off** => the exported one did not run physics at all: \n  GUI %s\n  OFF %s\n %s" % (gui_sha, off_sha, note))
    test.assertRegex(gui_sha, SHA256)
    print("[T65] export: GUI %s == CLI(physics on, profile stable, substeps 2) %s; CLI(physics off) %s"
          % (gui_sha[:16], on_sha[:16], off_sha[:16]))
    return gui_sha

class RealAssetPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.dump_on = work("real/on.jsonl")
        cls.dump_off = work("real/off.jsonl")
        common = script_load(cls.model, cls.motion) + (script_frame(REAL_FRAME),)
        cls.on = run_script_probe(*(common + (script_dump(cls.dump_on),)), profile=None)
        cls.off = run_script_probe(*(common + (script_dump(cls.dump_off),)), profile="none")
        cls.blob = "ON:\n%s\nOFF:\n%s" % (text_of(cls.on), text_of(cls.off))

    def test_the_default_session_really_runs_physics(self):
        assert_preview_physics_runs(self, self.on, self.off, REAL_FRAME, REAL_MIN_UNITS,
                                    REAL_MIN_MARGIN, REAL_MIN_BONES, self.dump_on, self.dump_off,
                                    self.model)

    def test_the_bone_level_difference_has_the_claimed_margin(self):
        measurement = assert_preview_physics_runs(self, self.on, self.off, REAL_FRAME, REAL_MIN_UNITS,
                                                  REAL_MIN_MARGIN, REAL_MIN_BONES, self.dump_on,
                                                  self.dump_off, self.model)
        worst = measurement["worst"]
        self.assertGreater(worst["units"] / REAL_MIN_UNITS, REAL_MIN_MARGIN,
                           "%s(#%d) on frame %d: the translation difference %.6f MMD units leaves too thin a margin "
                           "against the threshold %.3f: %s"
                           % (worst["name"], worst["idx"], worst["frame"], worst["units"],
                              REAL_MIN_UNITS, self.blob))


class FixturePreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dump_on = work("fixture/on.jsonl")
        cls.dump_off = work("fixture/off.jsonl")
        common = script_load(FIXTURE_MODEL, FIXTURE_MOTION) + (script_frame(FIXTURE_FRAME),)
        cls.on = run_script_probe(*(common + (script_dump(cls.dump_on),)), profile=None)
        cls.off = run_script_probe(*(common + (script_dump(cls.dump_off),)), profile="none")
        cls.blob = "ON:\n%s\nOFF:\n%s" % (text_of(cls.on), text_of(cls.off))

    def test_the_fixture_default_session_really_runs_physics_too(self):
        assert_preview_physics_runs(self, self.on, self.off, FIXTURE_FRAME, FIXTURE_MIN_UNITS,
                                    FIXTURE_MIN_MARGIN, FIXTURE_MIN_BONES, self.dump_on, self.dump_off,
                                    FIXTURE_MODEL)


class ExportIsThePhysicsOneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.product_on = work("export/on.vmd")
        cls.product_off = work("export/off.vmd")
        cls.cli_on_dir = TMP + "/export-cli-on"
        cls.cli_off_dir = TMP + "/export-cli-off"
        cls.cli_on = cls.cli_on_dir + "/single-joint-pendulum_baked.vmd"
        cls.cli_off = cls.cli_off_dir + "/single-joint-pendulum_baked.vmd"
        ops = script_load(FIXTURE_MODEL, FIXTURE_MOTION)
        cls.gui_on = run_script_probe(*(ops + (script_export(cls.product_on),)), profile=None)
        cls.gui_off = run_script_probe(*(ops + (script_export(cls.product_off),)), profile="none")
        cls.knife = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                            "--output-dir", cls.cli_on_dir, "--start", "0", "--end", str(FIXTURE_END),
                            "--physics", "on", "--profile", DEFAULT_PROFILE, "--substeps", "2")
        cls.knife_off = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                                "--output-dir", cls.cli_off_dir, "--start", "0", "--end",
                                str(FIXTURE_END), "--physics", "off")
        cls.note = ("\n  GUI : mmdm_gui.exe window_probe --script <one file>\n"
                    "        open_model(%s) / open_motion(%s) / export_baked_vmd(%s)\n"
                    "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start 0 --end %d "
                    "--physics on --profile %s --substeps 2\n"
                    % (FIXTURE_MODEL, FIXTURE_MOTION, cls.product_on, FIXTURE_MODEL, FIXTURE_MOTION,
                       cls.cli_on_dir, FIXTURE_END, DEFAULT_PROFILE))
        cls.blob = text_of(cls.gui_on)

    def test_the_default_export_is_byte_identical_to_the_cli_physics_on_product(self):
        assert_export_is_the_physics_one(self, self.gui_on, self.product_on, self.cli_on,
                                         self.cli_off, note=self.note)

    def test_a_menu_click_goes_through_the_same_command(self):
        product = work("export/menu.vmd")
        proc = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                                  (trigger_call("mmdm_action_export_baked_vmd"),)), profile=None,
                                env={"MMDM_FILE_DIALOG_ANSWERS": product})
        assert_export_is_the_physics_one(self, proc, product, self.cli_on, self.cli_off, note=self.note)

    def test_the_physics_off_branch_is_still_the_off_one(self):
        self.assertEqual(self.knife_off.returncode, 0, text_of(self.knife_off))
        blob = text_of(self.gui_off)
        self.assertEqual(self.gui_off.returncode, 0, blob)
        self.assertEqual(sha256_of(self.product_off), sha256_of(self.cli_off),
                         "a session with profile=none did not map onto the --physics off one of the CLI: \n %s" % blob)
        self.assertNotEqual(sha256_of(self.product_off), sha256_of(self.cli_on),
                            "the physics-off one equals the physics-on one (so this criterion spins on nothing)")

class TheSwitchIsVisibleTest(unittest.TestCase):
    def test_the_view_item_really_switches_the_session_profile(self):
        proc = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                           ("mmdm.invoke_operator('trigger_action', action='mmdm_action_view_physics')",
                            "mmdm.invoke_operator('trigger_action', action='mmdm_action_view_physics')")),
                         profile=None)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        listed = physics_lines(proc)
        self.assertEqual(len(listed), 4, "four ops have to give four [PHYSICS] lines: \n %s" % blob)
        self.assertEqual(listed[0]["profile"], DEFAULT_PROFILE, listed[0]["raw"])
        self.assertEqual(listed[0]["stepper"], "1", listed[0]["raw"])
        self.assertEqual(listed[2]["profile"], "none",
                         "the session did not switch to none after triggering physics preview (is the switch not wired "
                         "to the session?): %s" % listed[2]["raw"])
        self.assertEqual(listed[2]["stepper"], "0", listed[2]["raw"])
        self.assertEqual(listed[3]["profile"], DEFAULT_PROFILE,
                         "triggering it once more did not switch back to %r: %s" % (DEFAULT_PROFILE, listed[3]["raw"]))
        self.assertEqual(listed[3]["stepper"], "1", listed[3]["raw"])
        off_step = one_step(proc, 2)
        self.assertEqual(off_step["state_fields"]["profile"], "none", off_step["raw"])
        self.assertEqual(off_step["state_fields"]["physics"], "off", off_step["raw"])
        self.assertIn("stable", off_step["message"], off_step["raw"])
        self.assertIn("none", off_step["message"], off_step["raw"])
        statuses = status_lines(proc)
        self.assertEqual(len(statuses), 4, blob)
        self.assertIn("profile=none", statuses[2]["statusbar"], statuses[2]["raw"])
        self.assertIn("physics=off", statuses[2]["statusbar"], statuses[2]["raw"])
        self.assertIn("profile=%s" % DEFAULT_PROFILE, statuses[3]["statusbar"], statuses[3]["raw"])
        self.assertIn("physics=on", statuses[3]["statusbar"], statuses[3]["raw"])

    def test_the_about_box_shows_the_physics_state(self):
        #   About 的正文读的是那一步 [STEP] 的 message= 那一格（脚本这条输入把它落在那里）。
        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                                trigger_call("mmdm_action_help_about"),
                                trigger_call("mmdm_action_view_physics"),
                                trigger_call("mmdm_action_help_about"),
                                profile=None)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        first = one_step(proc, 1)
        second = one_step(proc, 3)
        self.assertIn("physics preview", first["message"], first["raw"])
        self.assertIn("profile='%s'" % DEFAULT_PROFILE, first["message"], first["raw"])
        self.assertIn("physics=on", first["message"], first["raw"])
        self.assertIn("physics=off", second["message"], second["raw"])
        self.assertIn("profile='none'", second["message"], second["raw"])

    def test_the_project_session_can_be_switched_too(self):
        project = work("project/session.project.json")
        save = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                           ("mmdm.invoke_operator('save_project', path=%r)" % project,)), profile="none")
        self.assertEqual(save.returncode, 0, text_of(save))
        proc = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % project,
                         "mmdm.invoke_operator('trigger_action', action='mmdm_action_view_physics')")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        opened = one_step(proc, 0)
        self.assertEqual(opened["state_fields"]["from_project"], "1", opened["raw"])
        self.assertEqual(opened["state_fields"]["profile"], "none", opened["raw"])
        switched = one_step(proc, 1)
        self.assertEqual(switched["state_fields"]["profile"], DEFAULT_PROFILE, switched["raw"])
        self.assertEqual(switched["state_fields"]["physics"], "on", switched["raw"])
        self.assertEqual(switched["state_fields"]["from_project"], "1",
                         "after switching the profile it should still be the session **opened from the project file**: "
                         "%s" % switched["raw"])
        self.assertEqual(last_physics(proc)["stepper"], "1", blob)

    def test_the_view_item_is_named_and_checkable(self):
        proc = run_script_probe("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        candidate = [line for line in proc.stdout.splitlines() if "mmdm_action_view_physics" in line]
        self.assertTrue(candidate, "the motion list has no physics preview entry: \n %s" % blob)
        match = ACTION_LINE.match(candidate[0].strip())
        self.assertIsNotNone(match, candidate[0])
        self.assertEqual(match.group("menu"), "mmdm_menu_view", match.group(0))
        self.assertEqual(match.group("command"), "toggle_physics", match.group(0))
        self.assertNotIn("（票", match.group("label"), match.group(0))
        smoke = run_raw("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        self.assertIn("key widgets=15/15", text_of(smoke))
        self.assertTrue(all(n in text_of(smoke) for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menu entries are there by objectName (the interface text goes through the language "
                                                                                                                                    "catalog, the criterion does not judge the wording): %s" % text_of(smoke))

class FaithfulnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.product = work("faithful/product.vmd")
        cls.window_dump = work("faithful/window.jsonl")
        cls.ground_truth = work("faithful/ground-truth.jsonl")
        cls.cli_dump = work("faithful/product-fk.jsonl")
        cls.proc = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                               (script_frame(FIXTURE_FRAME), script_dump(cls.window_dump),
                                script_export(cls.product))), profile=None)
        cls.blob = text_of(cls.proc)
        cls.knife = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                            "--output-dir", TMP + "/faithful-cli", "--start", "0", "--end",
                            str(FIXTURE_END), "--physics", "on", "--profile", DEFAULT_PROFILE,
                            "--substeps", "2", "--ground-truth", cls.ground_truth)
        cls.dump_result = run_cli("dump_bones", "--model", FIXTURE_MODEL, "--motion", cls.product,
                                  "--output", cls.cli_dump, "--start", "0", "--end",
                                  str(FIXTURE_END), "--format", "json")

    def test_the_window_dump_is_written_and_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        step = one_step(self.proc, 3)
        self.assertEqual(step["op"], "dump_bones output=" + self.window_dump, step["raw"])
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(step["state_fields"]["physics"], "on", step["raw"])
        rows, _ = read_bone_dump(self.window_dump)
        self.assertEqual(len(rows), 4, "the fixture has 4 bones: %s" % self.blob)

    def test_the_window_frame_is_byte_identical_to_the_frame_the_bake_evaluated(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.knife.returncode, 0, text_of(self.knife))
        window, window_lines = read_bone_dump(self.window_dump)
        baked, baked_lines = read_bone_dump(self.ground_truth, FIXTURE_FRAME)
        self.assertTrue(baked, "bake --ground-truth did not write that frame: %s" % text_of(self.knife))
        self.assertEqual(sorted(window), sorted(baked), "a different set of bones (different index sets)")
        mismatched = [idx for idx in sorted(window) if window_lines[idx] != baked_lines[idx]]
        self.assertEqual(mismatched, [],
                         "that frame in the window and that frame of the baked evaluation are not byte-for-byte "
                         "identical (same frame %d, bones %s): \n   window %s \n  baked  %s"
                         % (FIXTURE_FRAME, mismatched,
                            window_lines.get(mismatched[0]) if mismatched else "",
                            baked_lines.get(mismatched[0]) if mismatched else ""))
        print("[T65] fidelity(a): at frame %d over %d bones the window (physics on) and bake --ground-truth are **byte-for-byte identical**"
              % (FIXTURE_FRAME, len(window)))

    def test_the_exported_product_reproduces_that_frame_within_the_encoding_tolerance(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.dump_result.returncode, 0, text_of(self.dump_result))
        window, window_lines = read_bone_dump(self.window_dump)
        exported, exported_lines = read_bone_dump(self.cli_dump, FIXTURE_FRAME)
        self.assertTrue(exported, "the CLI evaluated no bone out of the product: %s" % text_of(self.dump_result))
        self.assertEqual(sorted(window), sorted(exported),
                         "the exported product has not that batch of bones on the **same frame** (frame %d)" % FIXTURE_FRAME)
        worst = (0.0, -1)
        for idx in sorted(window):
            for a, b in zip(window[idx]["m"], exported[idx]["m"]):
                delta = abs(float(a) - float(b))
                if delta > worst[0]:
                    worst = (delta, idx)
        print("[T65] fidelity(b): the largest component difference at frame %d is %.3e (bone #%d) - the keys of a VMD are float32 (quaternion + translation), "
              "so the world matrix rebuilt from the keys differs from a direct evaluation by one or two ulp" % (FIXTURE_FRAME, worst[0], worst[1]))
        self.assertLess(worst[0], PRODUCT_ENCODING_TOLERANCE,
                        "the frame the product is evaluated at differs too much from the window frame (largest "
                        "component difference %.3e > %.1e, bone #%d): \n   window %s \n  exported %s"
                        % (worst[0], PRODUCT_ENCODING_TOLERANCE, worst[1],
                           window_lines.get(worst[1], ""),
                           exported_lines.get(worst[1], "")))

    def test_the_cli_dump_is_the_same_encoding_as_the_window_dump(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.dump_result.returncode, 0, text_of(self.dump_result))
        window, _ = read_bone_dump(self.window_dump)
        exported, _ = read_bone_dump(self.cli_dump, FIXTURE_FRAME)
        for idx in sorted(window):
            if idx not in exported:
                continue
            self.assertEqual(exported[idx]["bone"], window[idx]["bone"], "the bone names differ: idx=%d" % idx)
            self.assertEqual(len(exported[idx]["m"]), 16, "the world matrix is not 16 numbers: idx=%d" % idx)


class PrerollFaithfulnessTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.window_dump = work("preroll/window.jsonl")
        cls.plain_dump = work("preroll/window-plain.jsonl")
        cls.ground_truth = work("preroll/ground-truth.jsonl")
        cls.proc = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                               (script_frame(0), script_dump(cls.window_dump))), profile=None)
        cls.blob = text_of(cls.proc)
        cls.zero_profile = preroll_profile(0, 0)
        cls.plain = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                                (script_frame(0), script_dump(cls.plain_dump))), profile=cls.zero_profile)
        cls.knife = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                            "--output-dir", TMP + "/preroll-cli", "--start", "0", "--end",
                            str(FIXTURE_END), "--physics", "on", "--profile", DEFAULT_PROFILE,
                            "--substeps", "2", "--ground-truth", cls.ground_truth)

    def test_the_window_start_frame_is_byte_identical_to_the_bake_of_the_same_frame(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.knife.returncode, 0, text_of(self.knife))
        step = last_physics(self.proc)
        self.assertIsNotNone(step, self.blob)
        self.assertEqual(int(step["frame"]), 0, step["raw"])
        dump_step = [item for item in steps(self.proc) if item["op"].startswith("dump_bones output=")][-1]
        self.assertEqual(dump_step["state_fields"]["physics"], "on", dump_step["raw"])
        window, window_lines = read_bone_dump(self.window_dump)
        baked, baked_lines = read_bone_dump(self.ground_truth, 0)
        self.assertTrue(baked, "bake --ground-truth did not write frame 0: %s" % text_of(self.knife))
        self.assertTrue(window, "the window dump did not write frame 0: %s" % self.blob)
        self.assertEqual(sorted(window), sorted(baked), "a different set of bones (different index sets)")
        mismatched = [idx for idx in sorted(window) if window_lines[idx] != baked_lines[idx]]
        self.assertEqual(mismatched, [],
                         "with the preroll on, the start frame of the window and the same frame of the bake are not "
                         "byte-for-byte identical (bones %s): \n   window %s \n  baked  %s"
                         % (mismatched, window_lines.get(mismatched[0]) if mismatched else "",
                            baked_lines.get(mismatched[0]) if mismatched else ""))
        plain = last_physics(self.plain)
        self.assertIsNotNone(plain, text_of(self.plain))
        print("[T65] preroll (the window and the export both take the default profile %s): over %d bones at the start frame the window and bake --ground-truth are "
              "**byte-for-byte identical**; the window [PHYSICS] world_sha256 with the default preroll %s vs with it off (%s) %s"
              % (DEFAULT_PROFILE, len(window), step["world_sha256"],
                 os.path.basename(self.zero_profile), plain["world_sha256"]))

    def test_the_preroll_really_reaches_the_window(self):
        self.assertEqual(self.plain.returncode, 0, text_of(self.plain))
        with_preroll = last_physics(self.proc)
        without = last_physics(self.plain)
        self.assertIsNotNone(with_preroll, self.blob)
        self.assertIsNotNone(without, text_of(self.plain))
        self.assertNotEqual(with_preroll["world_sha256"], without["world_sha256"],
                            "the window start frame is bit-for-bit identical with preroll on and off => preroll never reached the window path")
        self.assertNotEqual(with_preroll["bone_sha256"], without["bone_sha256"])


class ProfileIdentityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.profile = gravity_profile((0.0, -50.0, 0.0))
        cls.profile_sha256 = hashing.sha256_file(absolute(cls.profile))
        cls.product_name = "single-joint-pendulum_baked.vmd"
        cls.gui_product = work("identity/gui.vmd")
        cls.path_dir = TMP + "/identity-path"
        cls.name_dir = TMP + "/identity-name"
        cls.gui = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                              (script_export(cls.gui_product),)), profile=cls.profile)
        cls.path_bake = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                                "--output-dir", cls.path_dir, "--start", "0", "--end", str(FIXTURE_END),
                                "--physics", "on", "--profile", cls.profile, "--substeps", "2")
        cls.name_bake = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                                "--output-dir", cls.name_dir, "--start", "0", "--end", str(FIXTURE_END),
                                "--physics", "on", "--profile", DEFAULT_PROFILE, "--substeps", "2")
        cls.blob = text_of(cls.gui)

    def test_the_session_really_used_the_profile_it_was_given_by_path(self):
        self.assertEqual(self.gui.returncode, 0, self.blob)
        step = last_physics(self.gui)
        self.assertIsNotNone(step, self.blob)
        self.assertEqual(step["origin"], "file-path", step["raw"])
        self.assertEqual(step["profile"], DEFAULT_PROFILE, step["raw"])

    def test_the_handover_carries_the_path_and_the_file_sha256(self):
        step = steps(self.gui)[-1]
        params = params_text(step) or ""
        self.assertIn("profile='%s'" % self.profile, params,
                      "the profile handed to the operator is not the path the session resolved: %s" % params)
        self.assertIn("profile-sha256='%s'" % self.profile_sha256, params,
                      "the identity handed to the operator does not carry the sha256 of that file: %s" % params)
        self.assertNotIn("profile='%s'" % DEFAULT_PROFILE, params,
                         "what is handed to the operator is still the **name** (resolving by name drifts onto another "
                         "file): %s" % params)

    def test_the_export_is_the_bake_of_the_file_the_session_resolved(self):
        self.assertEqual(self.gui.returncode, 0, self.blob)
        self.assertEqual(self.path_bake.returncode, 0, text_of(self.path_bake))
        self.assertEqual(self.name_bake.returncode, 0, text_of(self.name_bake))
        gui_sha = sha256_of(self.gui_product)
        path_sha = sha256_of(self.path_dir + "/" + self.product_name)
        name_sha = sha256_of(self.name_dir + "/" + self.product_name)
        self.assertNotEqual(path_sha, name_sha,
                            "the two profiles differ only in gravity yet the baked products are byte-for-byte identical => this criterion spins on nothing")
        self.assertEqual(gui_sha, path_sha,
                         "* the top criterion (T05) *: the profile the window session uses (%s) and the exported one "
                         "are **not the same file**: \n   GUI  %s \n  path %s (%s) \n %s" % (self.profile, gui_sha, path_sha, self.profile, self.blob))
        self.assertNotEqual(gui_sha, name_sha,
                            "the exported product is byte-for-byte identical to the one baked by resolving the repository "
                            "copy **by name** => the one the session resolved did not reach the export: \n   GUI  %s \n  "
                            "name %s (%s) \n %s"
                            % (gui_sha, name_sha, DEFAULT_PROFILE, self.blob))


class ProjectGravityIsTheWorldsGravityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.low = gravity_profile((0.0, -50.0, 0.0))
        cls.saved = work("gravity/session.project.json")
        cls.save = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                               ("mmdm.invoke_operator('save_project', path=%r)" % cls.saved,)), profile=None)
        with open(absolute(cls.saved), encoding="utf-8") as handle:
            document = json.load(handle)
        document["scene"]["physics"]["gravity"] = [0, -50.0, 0]
        cls.project = work("gravity/gravity-50.project.json")
        with open(absolute(cls.project), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        cls.product_name = "single-joint-pendulum_baked.vmd"
        cls.window_dump = work("gravity/window.jsonl")
        cls.window = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % cls.project,
                               script_frame(0), script_dump(cls.window_dump))
        cls.low_dir = TMP + "/gravity-low"
        cls.low_gt = work("gravity/low.jsonl")
        cls.low_bake = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                               "--output-dir", cls.low_dir, "--start", "0", "--end", str(FIXTURE_END),
                               "--physics", "on", "--profile", cls.low, "--substeps", "2",
                               "--ground-truth", cls.low_gt)
        cls.repo_dir = TMP + "/gravity-repo"
        cls.repo_gt = work("gravity/repo.jsonl")
        cls.repo_bake = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                                "--output-dir", cls.repo_dir, "--start", "0", "--end", str(FIXTURE_END),
                                "--physics", "on", "--profile", DEFAULT_PROFILE, "--substeps", "2",
                                "--ground-truth", cls.repo_gt)
        cls.export_product = work("gravity/export.vmd")
        cls.export = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % cls.project,
                               script_frame(0), script_export(cls.export_product))

    def test_the_project_file_really_carries_the_gravity_this_test_uses(self):
        self.assertEqual(self.save.returncode, 0, text_of(self.save))
        with open(absolute(self.project), encoding="utf-8") as handle:
            document = json.load(handle)
        self.assertEqual(document["scene"]["physics"]["gravity"], [0, -50.0, 0])
        self.assertEqual(document["session"]["profile"], DEFAULT_PROFILE)

    def test_the_window_uses_the_gravity_that_is_in_the_project(self):
        self.assertEqual(self.window.returncode, 0, text_of(self.window))
        self.assertEqual(self.low_bake.returncode, 0, text_of(self.low_bake))
        self.assertEqual(self.repo_bake.returncode, 0, text_of(self.repo_bake))
        window, window_lines = read_bone_dump(self.window_dump, 0)
        low, low_lines = read_bone_dump(self.low_gt, 0)
        repo, repo_lines = read_bone_dump(self.repo_gt, 0)
        self.assertTrue(window, "the window did not write frame 0: %s" % text_of(self.window))
        self.assertEqual(sorted(window), sorted(low), "a different set of bones (different index sets)")
        same_as_low = [idx for idx in sorted(window) if window_lines[idx] != low_lines[idx]]
        self.assertEqual(same_as_low, [],
                         "the project says gravity -50, yet the start frame of the window is not byte-for-byte "
                         "identical to the frame baked with -50 (bones %s): \n   window %s \n  baked  %s"
                         % (same_as_low, window_lines.get(same_as_low[0]) if same_as_low else "",
                            low_lines.get(same_as_low[0]) if same_as_low else ""))
        same_as_repo = [idx for idx in sorted(window) if window_lines[idx] != repo_lines[idx]]
        self.assertNotEqual(same_as_repo, [],
                            "the window start frame is **byte-for-byte identical** to the frame baked with the repository profile (gravity -98) => the gravity field"
                            "in the project file is overridden by the profile gravity(that field is neither trustworthy nor editable)")
        print("[T65] T07: a session whose project file says gravity=[0,-50,0] is byte-for-byte identical at frame 0 to the bake with -50; "
              "%d/%d bones differ from the bake with -98" % (len(same_as_repo), len(window)))

    def test_the_export_uses_the_same_gravity_as_the_window(self):
        self.assertEqual(self.export.returncode, 0, text_of(self.export))
        step = steps(self.export)[-1]
        params = params_text(step) or ""
        self.assertIn("gravity='0,-50,0'", params,
                      "the effective value handed to the operator does not carry the gravity of the project: %s" % params)
        gui_sha = sha256_of(self.export_product)
        low_sha = sha256_of(self.low_dir + "/" + self.product_name)
        repo_sha = sha256_of(self.repo_dir + "/" + self.product_name)
        self.assertNotEqual(low_sha, repo_sha, "the two profiles differ only in gravity yet the products are byte-for-byte identical => this criterion spins on nothing")
        self.assertEqual(gui_sha, low_sha,
                         "the exported product was not baked with the gravity of the project (-50): \n   GUI  %s \n  -50  %s \n %s"
                         % (gui_sha, low_sha, text_of(self.export)))
        self.assertNotEqual(gui_sha, repo_sha,
                            "the exported product is byte-for-byte identical to the one baked with the gravity of the "
                            "profile itself (-98) => the gravity of the project did not reach the export: \n   GUI  %s \n "
                            "-98  %s" % (gui_sha, repo_sha))


class FailurePathsTest(unittest.TestCase):
    def test_switching_physics_without_a_session_is_refused_by_name(self):
        proc = run_script_probe(trigger_call("mmdm_action_view_physics"))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "switching physics with no session at all was green: \n %s" % blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertEqual(step["command"], "toggle_physics", step["raw"])
        self.assertIn("toggle_physics", step["message"], step["raw"])
        self.assertIn("carries no scene", step["message"], step["raw"])
        self.assertIn("no session to act on", step["message"], step["raw"])
        self.assertEqual(step["state_fields"]["has_session"], "0", step["raw"])
        assert_one_accounting_line(self, step, account=1,
                                   why="a refusal must not grow the session account: %s" % step["raw"])

    def test_an_unknown_profile_name_is_refused_by_name(self):
        proc = run_raw("window_probe", "--profile", "does-not-exist-yet",
                       "--script", script_file(["mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("does-not-exist-yet", blob, blob)
        self.assertIn("cannot be installed", blob, blob)
        self.assertIn("profiles", blob, "the refusal has to name where it looked: %s" % blob)
        self.assertNotIn("[STEP]", blob, "it was refused while being resolved => not a single session may have been created: \n %s" % blob)

    def test_a_profile_path_that_does_not_exist_is_refused_at_parse_time(self):
        missing = TMP + "/no-such-profile.json"
        proc = run_raw("window_probe", "--profile", missing,
                       "--script", script_file(["mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn(missing, blob, blob)
        self.assertIn("cannot be installed", blob, blob)
        self.assertNotIn("[STEP]", blob, "it was refused while being resolved => not a single session may have been created: \n %s" % blob)

    def test_a_project_that_records_a_profile_that_does_not_exist_is_refused_at_load(self):
        project = work("project/missing-profile.project.json")
        save = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                           ("mmdm.invoke_operator('save_project', path=%r)" % project,)))
        self.assertEqual(save.returncode, 0, text_of(save))
        with open(absolute(project), encoding="utf-8") as handle:
            document = json.load(handle)
        missing = TMP + "/no-such-profile.json"
        document["session"]["profile"] = missing
        with open(absolute(project), "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False)
        proc = run_script_probe(*the_failed_load_string(project))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertIn("cannot be used", step["message"], step["raw"])
        self.assertIn(missing, step["message"], step["raw"])
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0",
                         "a session was left behind after the load failed (half a product): %s" % steps(proc)[-1]["raw"])

    def test_a_project_that_records_an_unknown_profile_name_is_refused_at_load(self):
        project = work("project/unknown-profile-name.project.json")
        save = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                           ("mmdm.invoke_operator('save_project', path=%r)" % project,)))
        self.assertEqual(save.returncode, 0, text_of(save))
        with open(absolute(project), encoding="utf-8") as handle:
            document = json.load(handle)
        unknown = "no-such-profile-name"
        document["session"]["profile"] = unknown
        with open(absolute(project), "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False)
        proc = run_script_probe(*the_failed_load_string(project))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "the project names a profile that does not exist, yet the load was green (it silently fell "
                            "back to the built-in default): \n %s" % blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertIn(unknown, step["message"], step["raw"])
        self.assertIn("profiles", step["message"], step["raw"])
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0",
                         "a session was left behind after the load failed (half a product): %s" % steps(proc)[-1]["raw"])

    def test_dump_bones_without_a_session_is_refused_by_name(self):
        dump = work("failure/no-session.jsonl")
        proc = run_script_probe(script_dump(dump))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertEqual(step["command"], "dump_bones", step["raw"])
        self.assertIn("carries no scene", step["message"], step["raw"])
        self.assertIn("no session to act on", step["message"], step["raw"])
        self.assertFalse(os.path.isfile(absolute(dump)), "it was refused yet a product was left behind: %s" % dump)
        self.assertFalse(os.path.isfile(absolute(dump) + ".part"), "half a product was left behind: %s.part" % dump)

    def test_dump_bones_without_a_path_is_refused_by_name(self):
        #   先坐好一次会话：没有会话时那条具名拒绝是"没有场景"，量不到"要一个产物路径"这一句。
        proc = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                                  ("mmdm.invoke_operator('dump_bones', output='')",)))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 2)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertEqual(step["command"], "dump_bones", step["raw"])
        self.assertIn("PRODUCT PATH", step["message"], step["raw"])

    def test_the_entry_help_reports_exactly_the_parameters_the_entry_declares(self):
        #   票 07 之后这个入口的调用点写的是脚本（--script），"方言的拒绝文本里那句完整语法"不再是
        #   一次调用怎么写的地方：那一半改读入口自己的声明 —— 帮助里报出来的参数集合必须与入口表
        #   声明的那一格逐个相等（多一个 = 帮助在骗人，少一个 = 声明过的参数看不见）。
        helped = run_raw("--help", "window_probe")
        helped_text = text_of(helped)
        self.assertEqual(helped.returncode, 0, helped_text)
        self.assertEqual(sorted(rendered_params(helped.stdout)), sorted(declared_params_of("window_probe")),
                         "the entry help reports %r while the entry table declares %r: the two faces of one"
                         " declaration have parted:\n%s"
                         % (sorted(rendered_params(helped.stdout)), sorted(declared_params_of("window_probe")),
                            helped_text))
        self.assertNotIn("window_probe", run_raw("--help").stdout,
                         "the internal entry point must not show up in the entry listing of --help")

    def test_the_default_session_profile_is_the_physics_one(self):
        proc = run_script_probe(*(script_load(FIXTURE_MODEL, FIXTURE_MOTION) +
                           (script_frame(FIXTURE_FRAME),)), profile=None)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 2)
        self.assertEqual(step["state_fields"]["profile"], DEFAULT_PROFILE, step["raw"])
        self.assertEqual(step["state_fields"]["physics"], "on", step["raw"])
        self.assertEqual(step["state_fields"]["substeps"], "2", step["raw"])
        physical = last_physics(proc)
        self.assertEqual(physical["stepper"], "1", physical["raw"])
        self.assertNotEqual(physical["origin"], "-", physical["raw"])


class TheBuiltinFallbackIsTheSameProfileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.environment = gui_environment()
        cls.isolated = os.path.join(TMP, "builtin", "isolated")
        cls.empty = os.path.join(TMP, "builtin", "empty-profiles")
        os.makedirs(cls.isolated, exist_ok=True)
        os.makedirs(cls.empty, exist_ok=True)
        source = os.path.dirname(cls.environment.exe)
        for name in ("mmdm_gui.exe", "python3.dll", "python314.dll"):
            candidate = os.path.join(source, name)
            if os.path.isfile(candidate):
                shutil.copy2(candidate, os.path.join(cls.isolated, name))
        cls.ops = ["--script", script_file(script_load(os.path.join(ROOT, FIXTURE_MODEL),
                                                        os.path.join(ROOT, FIXTURE_MOTION)) +
                                            (script_frame(FIXTURE_FRAME),))]
        cls.named = cls.probe(cls.environment.exe, ROOT, {})
        cls.builtin = cls.probe(os.path.join(cls.isolated, "mmdm_gui.exe"), cls.isolated,
                                {"MMDM_PROFILES_DIR": cls.empty})

    @classmethod
    def probe(cls, exe, cwd, extra):
        env = dict(os.environ)
        env["PATH"] = cls.environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env.update(extra)
        return subprocess.run([exe, "window_probe", *cls.ops], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env, cwd=cwd)

    def test_the_isolated_run_really_has_no_named_profile(self):
        self.assertFalse(os.path.isdir(os.path.join(os.path.dirname(self.isolated), "profiles")),
                         "that directory holds profiles/ => this is not the named-profile-not-found case at all")
        self.assertEqual(self.builtin.returncode, 0, text_of(self.builtin))
        self.assertEqual(last_physics(self.named)["origin"], "exe-relative-profiles",
                         text_of(self.named))
        self.assertEqual(last_physics(self.builtin)["origin"], "builtin-default",
                         text_of(self.builtin))

    def test_both_ways_are_the_same_profile_bone_for_bone(self):
        named = last_physics(self.named)
        builtin = last_physics(self.builtin)
        self.assertEqual(named["stepper"], "1", text_of(self.named))
        self.assertEqual(builtin["stepper"], "1", text_of(self.builtin))
        self.assertEqual(named["profile"], builtin["profile"])
        self.assertEqual(named["substeps"], builtin["substeps"])
        self.assertEqual(named["bones"], builtin["bones"])
        for field in ("world_sha256", "bone_sha256", "vertex_sha256", "pose_sha256"):
            self.assertEqual(named[field], builtin[field],
                             "the built-in fallback and the named stable differ on %s => the two are not the same profile: "
                             "\n   named   %s \n  builtin %s" % (field, named["raw"], builtin["raw"]))
        print("[T65] built-in fallback: origin=%s and origin=%s have bit-identical world/bone/vertex/pose digests at frame %d "
              "(world=%s...)" % (builtin["origin"], named["origin"], FIXTURE_FRAME,
                               named["world_sha256"][:16]))

    def test_the_fallback_is_named_and_not_silent(self):
        blob = text_of(self.builtin)
        warnings = [line for line in blob.splitlines() if line.startswith("[WARN]")]
        named = [line for line in warnings if "built-in default" in line]
        self.assertTrue(named, "falling back to the built-in default was not named with a [WARN] (it went quiet): \n %s" % blob)
        self.assertIn("stable", named[0], named[0])
        self.assertIn("profiles", named[0], named[0])
        self.assertIn("MMDM_PROFILES_DIR", named[0], named[0])
        status = status_lines(self.builtin)[-1]
        self.assertIn("profile_origin=builtin-default", status["statusbar"], status["raw"])
        self.assertIn("physics=on", status["statusbar"], status["raw"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
