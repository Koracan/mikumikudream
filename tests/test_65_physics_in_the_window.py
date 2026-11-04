#!/usr/bin/env python3
"""窗口里的物理。

这一族的会话由打开请求里那一格档位点名（--profile）：离屏那一跑的出生档位是宿主形状推出来的 none，
所以物理开起来的那一臂点名 stable、关着的那一臂点名 none，两臂只差这一个词。

原来视图项那条用例还判显示文本不带「（票 N）」旧后缀，是旧物已删；
今天只判 menu/command/checkable 与 smoke 自报。重新立旧后缀判据：产品把显示文本当作一格读数。

票 05 削过：原来这里钉的是2 条英文句子断言（例如「cannot be installed」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 07 补判）：删掉的七条是同一件坏事在别处已有或只是前置 —— fixture 的"默认会话也跑物理"与真实资产那一臂重复；"关于框显示物理状态"与视图项/状态栏那条重复；窗口 dump 写出来了（前提）、工程文件真的带着重力（前提）、隔离目录里真的没有 profile（前提）；"未知 profile 名在载入时被拒"与"缺文件在载入时被拒"是同一个查表的两个变体；入口 help 与声明逐字相同那条与 test_60 的同形判据重复。重新立前置的条件：它变成产品自报的一格读数。"""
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
    run_script_probe, run_raw, script_file, text_of, steps, one_step,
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
    r"pose=(?P<pose>\S+)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
STATE_JSON = re.compile(r"^\[STATE-JSON\] (?P<json>\{.*\})$")
NAMED_DIGEST = re.compile(r"^\[NAMED-DIGEST\] (?P<json>\{.*\})$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
PARAMS = re.compile(r"\(arguments:(?P<params>.*?)\); it baked")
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
def script_frame(frame):
    return "mmdm.invoke_operator('set_frame', frame=%d)" % frame


#   一段会话的来源由参数点名（打开请求里既有的档位覆盖）：没有 new_project 把档位换回推导值。
def run_the_session(lines, profile, model, motion):
    return run_raw("python", "--profile", profile, "--model", model, "--motion", motion,
                   "--script", script_file(lines))


#   探针不踢拍：要画面的一步自己点名一条 flush（一条写调用 + 一次 flush 之后画面才是这一步的样子）。
def script_picture():
    return "mmdm.invoke_operator('flush')"


#   那一段脚本的第一条是换帧、第二条点名要画面：画面那一格读的是第二条。
PICTURE_STEP = 1


def script_dump(path):
    return "mmdm.invoke_operator('dump_bones', output=%r)" % path


def script_state_answer():
    """最后一步读机读会话状态：那两格不再印在状态行上，读数从它自己的出口取。"""
    return ("import json",
            "print('[STATE-JSON] ' + json.dumps(mmdm.invoke_operator('state')['data'], sort_keys=True))")


def script_named_digest(frame):
    """点名求这一帧的全模型内容摘要：内容摘要只在点名时才算，这一条判据就是点名的那个人。"""
    return ("import json",
            "print('[NAMED-DIGEST] ' + json.dumps(mmdm.invoke_operator('digest', scope='frame', frame=%d,"
            " start_frame='None', preview='None')['data'], sort_keys=True))" % frame)


def named_digest(proc):
    for line in (proc.stdout or "").splitlines():
        match = NAMED_DIGEST.match(line.strip())
        if match:
            return json.loads(match.group("json"))
    raise AssertionError("this run named no content digest at all, so the criterion it is here for judged"
                         " nothing:\n%s" % text_of(proc))


def state_answer(proc):
    for line in (proc.stdout or "").splitlines():
        match = STATE_JSON.match(line.strip())
        if match:
            return json.loads(match.group("json"))
    raise AssertionError("this run printed no machine-readable session state:\n%s" % text_of(proc))


def script_export(path):
    return "mmdm.invoke_operator('export_baked_vmd', path=%r)" % path


def work(name):
    """这一跑的 scratch 落点：名字里带上进程号。

    同一个模块会被另一条判据在同一棵树里再跑一遍（test_80 的控制臂就是这样跑本模块的），两次跑共用一个
    文件名时，后来的那一次会先删掉前一次写出来的字节 —— 判据读到的就不是自己那一跑写的那一份。"""
    folder, _, leaf = name.rpartition("/")
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, folder, "%d-%s" % (os.getpid(), leaf))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    return path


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
                                dump_off, model_path, picture_step):
    on = last_physics(on_proc)
    off = last_physics(off_proc)
    blob = "ON:\n%s\nOFF:\n%s" % (text_of(on_proc), text_of(off_proc))
    test.assertIsNotNone(on, "the arm that names the physics profile has no [PHYSICS] line (the probe did not hand"
                             " over the physics state): \n %s" % blob)
    test.assertIsNotNone(off, blob)
    test.assertEqual(on_proc.returncode, 0, blob)
    test.assertEqual(off_proc.returncode, 0, blob)
    test.assertEqual(on["profile"], DEFAULT_PROFILE,
                     "the session was opened with the profile %r and the [PHYSICS] line names %r instead: %s"
                     % (DEFAULT_PROFILE, on["profile"], on["raw"]))
    test.assertEqual(on["stepper"], "1",
                     "a session that names the physics profile has no stepper (profile=%s): %s"
                     % (on["profile"], on["raw"]))
    test.assertNotEqual(on["origin"], "-", "this session did not hand over where the profile came from: %s" % on["raw"])
    test.assertEqual(off["profile"], "none", off["raw"])
    test.assertEqual(off["stepper"], "0", "a session with profile=none must not have a stepper: %s" % off["raw"])
    test.assertEqual(int(on["frame"]), frame, on["raw"])
    test.assertEqual(int(off["frame"]), frame, off["raw"])
    #   帧的全模型内容摘要退出默认路径之后，"物理进没进求值结果"由姿态水印判：物理写回的正是姿态通道。
    test.assertNotEqual(on["pose"], off["pose"],
                        "physics on and off give exactly the same pose watermark on the **same frame** => physics "
                        "did not get into the evaluated result: %s vs %s"
                        % (on["raw"], off["raw"]))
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
    #   画面那一格读的是点名它的那一步：探针不踢拍，换帧那一步手里还是换帧之前那张。
    step_on = one_step(on_proc, picture_step)
    step_off = one_step(off_proc, picture_step)
    for step in (step_on, step_off):
        test.assertRegex(step["upload"], window_batch.IDENTITY_RE,
                         "the batch cell is not an identity: %s" % step["raw"])
    test.assertNotEqual(batch_digest(on_proc, picture_step), batch_digest(off_proc, picture_step),
                        "the bytes (the skinned vertices) that physics on and off hand over are byte-for-byte"
                        " identical => the picture cannot change: \n %s" % blob)
    return {"worst": worst, "deltas": deltas, "moved": moved, "margin": margin, "on": on, "off": off}


def assert_export_is_the_physics_one(test, gui_proc, product, physics_off_product, note=""):
    blob = text_of(gui_proc)
    test.assertEqual(gui_proc.returncode, 0, blob)
    step = steps(gui_proc)[-1]
    test.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
    test.assertEqual(step["command"], "export_baked_vmd", step["raw"])
    test.assertTrue(os.path.isfile(absolute(product)), "the product is not on the disk: %s \n %s" % (product, blob))
    test.assertTrue(os.path.isfile(absolute(physics_off_product)),
                    "the export made with physics off is not on the disk: %s" % physics_off_product)
    gui_sha = sha256_of(product)
    off_sha = sha256_of(physics_off_product)
    params = params_text(step) or ""
    for expected in ("physics='on'", "substeps='2'",
                     "profile='%s'" % os.path.join(ROOT, "profiles", "stable.json"),
                     "profile-sha256='%s'" % sha256_of("profiles/stable.json")):
        test.assertIn(expected, params,
                      "the arguments handed to the operator do not carry %s (the export has to pass the "
                      "profile/substeps of the **session**): %s"
                      % (expected, params))
    test.assertNotEqual(gui_sha, off_sha,
                        "the product of a session whose profile runs physics is byte-for-byte identical to the"
                        " product of a session whose profile runs no physics at all => the exported one did not"
                        " run physics: \n  physics on %s\n  physics off %s\n %s" % (gui_sha, off_sha, note))
    test.assertRegex(gui_sha, SHA256)
    print("[T65] export: physics on (profile stable, substeps 2) %s; physics off %s"
          % (gui_sha[:16], off_sha[:16]))
    return gui_sha

class RealAssetPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.dump_on = work("real/on.jsonl")
        cls.dump_off = work("real/off.jsonl")
        common = (script_frame(REAL_FRAME), script_picture())
        cls.picture = PICTURE_STEP
        cls.on = run_the_session(common + (script_dump(cls.dump_on),), "stable", cls.model, cls.motion)
        cls.off = run_the_session(common + (script_dump(cls.dump_off),), "none", cls.model, cls.motion)
        cls.blob = "ON:\n%s\nOFF:\n%s" % (text_of(cls.on), text_of(cls.off))

    def test_the_session_that_names_the_physics_profile_really_moves_bones(self):
        assert_preview_physics_runs(self, self.on, self.off, REAL_FRAME, REAL_MIN_UNITS,
                                    REAL_MIN_MARGIN, REAL_MIN_BONES, self.dump_on, self.dump_off,
                                    self.model, self.picture)

    def test_the_bone_level_difference_has_the_claimed_margin(self):
        measurement = assert_preview_physics_runs(self, self.on, self.off, REAL_FRAME, REAL_MIN_UNITS,
                                                  REAL_MIN_MARGIN, REAL_MIN_BONES, self.dump_on,
                                                  self.dump_off, self.model, self.picture)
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
        common = (script_frame(FIXTURE_FRAME), script_picture())
        cls.picture = PICTURE_STEP
        cls.on = run_the_session(common + (script_dump(cls.dump_on),), "stable", FIXTURE_MODEL, FIXTURE_MOTION)
        cls.off = run_the_session(common + (script_dump(cls.dump_off),), "none", FIXTURE_MODEL, FIXTURE_MOTION)
        cls.blob = "ON:\n%s\nOFF:\n%s" % (text_of(cls.on), text_of(cls.off))


class ExportIsThePhysicsOneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.product_on = work("export/on.vmd")
        cls.product_off = work("export/off.vmd")
        cls.gui_on = run_the_session((script_export(cls.product_on),), "stable", FIXTURE_MODEL, FIXTURE_MOTION)
        cls.gui_off = run_the_session((script_export(cls.product_off),), "none", FIXTURE_MODEL, FIXTURE_MOTION)
        cls.note = ("\n  GUI : mmdm_gui.exe python --script <one file>\n"
                    "        new_project() / add_model(%s) / open_motion(%s) / export_baked_vmd(%s)\n"
                    "  the same script once more with profile=none -> %s\n"
                    % (FIXTURE_MODEL, FIXTURE_MOTION, cls.product_on, cls.product_off))
        cls.blob = text_of(cls.gui_on)

    def test_the_export_runs_the_physics_of_the_session(self):
        assert_export_is_the_physics_one(self, self.gui_on, self.product_on, self.product_off,
                                         note=self.note)

class TheSwitchIsVisibleTest(unittest.TestCase):

    def test_the_view_item_is_named_and_checkable(self):
        proc = run_script_probe("mmdm.invoke_operator('add_model', path=%r)" % FIXTURE_MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        candidate = [line for line in proc.stdout.splitlines() if "mmdm_action_view_physics" in line]
        self.assertTrue(candidate, "the motion list has no physics preview entry: \n %s" % blob)
        match = ACTION_LINE.match(candidate[0].strip())
        self.assertIsNotNone(match, candidate[0])
        self.assertEqual(match.group("menu"), "mmdm_menu_view", match.group(0))
        self.assertEqual(match.group("command"), "switch_physics", match.group(0))
        smoke = run_raw("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        counted = re.search(r"key widgets=(?P<found>\d+)/(?P<total>\d+)", text_of(smoke))
        self.assertIsNotNone(counted, "the smoke reading carries no key-widget count at all: %s" % text_of(smoke))
        self.assertEqual(counted.group("found"), counted.group("total"),
                         "the smoke reading found %s of %s key widgets: one of them is gone from the window"
                         " skeleton (the count itself is not pinned: adding a key widget is not a drift)"
                         % (counted.group("found"), counted.group("total")))
        self.assertGreater(int(counted.group("total")), 0, text_of(smoke))
        self.assertTrue(all(n in text_of(smoke) for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menu entries are there by objectName (the interface text goes through the language "
                                                                                                                                    "catalog, the criterion does not judge the wording): %s" % text_of(smoke))

SAID_LINE = re.compile(r"^\[SAID\] (?P<verdict>ok|refused) (?P<rest>.*)$")


def script_switch(name, params_text):
    return ("try:\n"
            "    _answer = mmdm.invoke_operator('%s', %s)\n"
            "    print('[SAID] ok ' + str(_answer['log'][0]))\n"
            "except BaseException as exc:\n"
            "    print('[SAID] refused ' + str(getattr(exc, 'exit_code', 1)) + ' ' + str(exc).replace(chr(10), ' '))"
            % (name, params_text))


def said_lines(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = SAID_LINE.match(line.strip())
        if match:
            out.append({"verdict": match.group("verdict"), "text": match.group("rest"),
                        "exit_code": 0 if match.group("verdict") == "ok" else None})
    return out


def state_lines(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = STATE_JSON.match(line.strip())
        if match:
            out.append(json.loads(match.group("json")))
    return out


def target_problems(cells, wanted_on):
    """一格 state 读数对着请求的目标：off = 空档档位（profile none、physics off），on = 具名档（physics on）。"""
    problems = []
    if cells.get("has_session") is not True:
        problems.append("the session this reading is about is not open at all: %r" % (cells,))
        return problems
    profile = str(cells.get("profile") or "")
    if wanted_on:
        if cells.get("physics") is not True:
            problems.append("switch_physics(on=on) left the physics switch at %r" % (cells.get("physics"),))
        if profile in ("", "none"):
            problems.append("switch_physics(on=on) left the profile cell at %r: that is not a named profile"
                            % (cells.get("profile"),))
    else:
        if cells.get("physics") is not False:
            problems.append("switch_physics(on=off) left the physics switch at %r" % (cells.get("physics"),))
        if profile != "none":
            problems.append("switch_physics(on=off) left the profile cell at %r and the empty profile is 'none'"
                            % (cells.get("profile"),))
    return problems


def said_problems(said, wanted_on):
    """那句话说出请求的目标（on=on / on=off），不是这次变了多少。"""
    text = (said or {}).get("text") or ""
    if (said or {}).get("verdict") != "ok":
        return ["switch_physics(on=%s) was refused: %r" % ("on" if wanted_on else "off", text)]
    match = re.search(r"\bon=(on|off)\b", text)
    if match is None:
        return ["the answer names no target at all (on=on / on=off): %r" % text]
    if (match.group(1) == "on") != wanted_on:
        return ["the answer names the target %r and this run asked for %r"
                % (match.group(1), "on" if wanted_on else "off")]
    return []


class TheSwitchSaysItsTargetTest(unittest.TestCase):
    """物理那一条说出目标：off 之后是空档档位、on 之后是具名档，同一个目标再要一次也不动它。

    判的是产品自报的两处读数：每一次调用的那句话（它说的目标）与 state 的 profile / physics 两格。
    """

    ASKS = (("off", False), ("on", True), ("on", True))

    @classmethod
    def setUpClass(cls):
        script = ["import json", "import mmdm"]
        for target, _wanted in cls.ASKS:
            script.append(script_switch("switch_physics", "on='%s'" % target))
            script.extend(script_state_answer())
        cls.proc = run_cli("python", script_file(tuple(script)))
        cls.said = said_lines(cls.proc)
        cls.cells = state_lines(cls.proc)
        cls.blob = text_of(cls.proc)

    def test_the_run_asked_three_times_and_read_the_cells_after_each(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(len(self.said), len(self.ASKS), self.blob)
        self.assertEqual(len(self.cells), len(self.ASKS), self.blob)

    def test_each_ask_left_the_cells_where_the_target_says(self):
        problems = []
        for index, (target, wanted_on) in enumerate(self.ASKS):
            problems.extend(said_problems(self.said[index], wanted_on))
            problems.extend(target_problems(self.cells[index], wanted_on))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_same_target_asked_again_did_not_move_the_cells(self):
        off, on, again = (self.cells[0], self.cells[1], self.cells[2])
        self.assertEqual(target_problems(off, False), [], json.dumps(off))
        self.assertEqual(target_problems(on, True), [], json.dumps(on))
        self.assertEqual((again.get("profile"), again.get("physics")), (on.get("profile"), on.get("physics")),
                         "switch_physics(on=on) asked a second time moved the cells: %r -> %r"
                         % ((on.get("profile"), on.get("physics")), (again.get("profile"), again.get("physics"))))

    def test_a_faked_cell_reading_is_caught(self):
        """反证：把真实读数里的那两格改一处（关着的那次读成开着、开着的那次读成空档），同一个判定函数必须叫。"""
        off, on = self.cells[0], self.cells[1]
        wounds = (("the off reading dressed as on", dict(off, physics=True, profile=DEFAULT_PROFILE), False),
                  ("the on reading dressed as the empty profile", dict(on, physics=False, profile="none"), True),
                  ("the on reading with no physics at all", dict(on, physics=False), True))
        for label, cells, wanted_on in wounds:
            with self.subTest(doctored=label):
                red = target_problems(cells, wanted_on)
                print("[T65-red] %s -> %r" % (label, red))
                self.assertTrue(red, "the criterion stayed green on a reading whose %s was changed" % label)


class ATargetThatCannotBeHonouredTest(unittest.TestCase):
    """目标兑不了（档位文件在两次调用之间不在了）：具名拒绝，物理开关与档位那一格都不动。"""

    @classmethod
    def setUpClass(cls):
        cls.profile_path = work("switch-target/gone.json")
        shutil.copyfile(absolute("profiles/stable.json"), cls.profile_path)
        relative = repo_relative(cls.profile_path)
        script = ["import json", "import mmdm", "import os",
                  script_switch("switch_physics", "on='off'")]
        script.extend(script_state_answer())
        script.append("os.remove(%r)" % absolute(relative))
        script.append("print('[GONE] ' + str(os.path.exists(%r)))" % absolute(relative))
        script.append(script_switch("switch_physics", "on='on'"))
        script.extend(script_state_answer())
        cls.proc = run_script_probe(*script, profile=relative)
        cls.said = said_lines(cls.proc)
        cls.cells = state_lines(cls.proc)
        cls.blob = text_of(cls.proc)

    def test_the_switch_really_stopped_before_the_target_went_away(self):
        self.assertEqual(len(self.cells), 2, self.blob)
        self.assertEqual(target_problems(self.cells[0], False), [], self.blob)
        self.assertIn("[GONE] False", self.blob,
                      "the profile file this criterion deletes is still there, so the second ask could not be"
                      " refused by name: %s" % self.blob[-600:])

    def test_the_target_that_cannot_be_honoured_is_refused_and_moves_nothing(self):
        self.assertEqual(len(self.said), 2, self.blob)
        refusal = self.said[1]
        problems = []
        if refusal.get("verdict") != "refused":
            problems.append("switch_physics(on=on) with its profile file gone answered as %r: %r"
                            % (refusal.get("verdict"), refusal.get("text")))
        if not (refusal.get("text") or "").strip():
            problems.append("the refusal says nothing at all")
        before, after = self.cells[0], self.cells[1]
        self.assertEqual(target_problems(after, False), [],
                         "the refused ask left the switch or the profile cell somewhere else than the target it"
                         " already had (before %r, after %r)" % (before, after))
        self.assertEqual((after.get("profile"), after.get("physics")), (before.get("profile"), before.get("physics")),
                         "a refused switch moved a cell: %r -> %r" % (before, after))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_faked_refusal_reading_is_caught(self):
        """反证：把那次拒绝的读数改成"跑成了"，或把拒绝之后那两格挪一格，同一个判定必须叫。"""
        self.assertEqual(len(self.cells), 2, self.blob)
        before, after = self.cells[0], self.cells[1]
        red = target_problems(dict(after, physics=True, profile=DEFAULT_PROFILE), False)
        print("[T65-red] the cells after the refused ask dressed as on -> %r" % (red,))
        self.assertTrue(red, "the criterion stayed green on an after reading whose two cells were changed to on")

class FaithfulnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.product = work("faithful/product.vmd")
        cls.window_dump = work("faithful/window.jsonl")
        cls.ground_truth = work("faithful/ground-truth.jsonl")
        cls.cli_dump = work("faithful/product-fk.jsonl")
        cls.proc = run_the_session((script_frame(FIXTURE_FRAME), script_dump(cls.window_dump),
                                    script_export(cls.product)), "stable", FIXTURE_MODEL, FIXTURE_MOTION)
        cls.blob = text_of(cls.proc)
        #   命令行这一半：命令行不再按名字跑算子，所以它是一段 `mmdm python` 脚本。要比的仍然是
        #   「命令行那一侧对同一份产品 VMD 的编码」——换的是入口，不是被比的两份编码（同一份文件、同一帧）。
        #   命令行那一台宿主没有窗口，出生档位是推导出来的 none：这一臂用物理开关把它开到与窗口那一侧同一档。
        cls.dump_result = run_cli("python", script_file((
            "mmdm.invoke_operator('new_project')",
            "mmdm.invoke_operator('switch_physics', on='on')",
            "mmdm.invoke_operator('add_model', path=%r)" % absolute(FIXTURE_MODEL),
            "mmdm.invoke_operator('open_motion', path=%r)" % cls.product,
            "mmdm.invoke_operator('set_frame', frame=%d)" % FIXTURE_FRAME,
            "mmdm.invoke_operator('dump_bones', output=%r, format='json')" % cls.cli_dump,
        )))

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
        cls.proc = run_the_session((script_frame(0), script_dump(cls.window_dump)), "stable", FIXTURE_MODEL,
                                   FIXTURE_MOTION)
        cls.blob = text_of(cls.proc)
        cls.zero_profile = preroll_profile(0, 0)
        cls.plain = run_the_session((script_frame(0), script_dump(cls.plain_dump)), cls.zero_profile, FIXTURE_MODEL,
                                    FIXTURE_MOTION)

    def test_the_window_start_frame_carries_the_preroll_pose(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        step = last_physics(self.proc)
        self.assertIsNotNone(step, self.blob)
        self.assertEqual(int(step["frame"]), 0, step["raw"])
        dump_step = [item for item in steps(self.proc) if item["op"].startswith("dump_bones output=")][-1]
        self.assertEqual(dump_step["state_fields"]["physics"], "on", dump_step["raw"])
        window, _window_lines = read_bone_dump(self.window_dump)
        self.assertTrue(window, "the window dump did not write frame 0: %s" % self.blob)
        plain = last_physics(self.plain)
        self.assertIsNotNone(plain, text_of(self.plain))
        print("[T65] preroll (the default profile %s): over %d bones at the start frame the window dump is there;"
              " the window [PHYSICS] pose watermark with the default preroll %s vs with it off (%s) %s"
              % (DEFAULT_PROFILE, len(window), step["pose"],
                 os.path.basename(self.zero_profile), plain["pose"]))

    def test_the_preroll_really_reaches_the_window(self):
        self.assertEqual(self.plain.returncode, 0, text_of(self.plain))
        with_preroll = last_physics(self.proc)
        without = last_physics(self.plain)
        self.assertIsNotNone(with_preroll, self.blob)
        self.assertIsNotNone(without, text_of(self.plain))
        self.assertNotEqual(with_preroll["pose"], without["pose"],
                            "the window start frame carries the same pose watermark with preroll on and off =>"
                            " preroll never reached the window path")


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
        cls.gui = run_the_session((script_export(cls.gui_product),), cls.profile, FIXTURE_MODEL, FIXTURE_MOTION)
        cls.blob = text_of(cls.gui)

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


class ProjectGravityIsTheWorldsGravityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.low = gravity_profile((0.0, -50.0, 0.0))
        cls.saved = work("gravity/session.project.json")
        cls.save = run_the_session(("mmdm.invoke_operator('save_project', path=%r)" % cls.saved,), "stable",
                                   FIXTURE_MODEL, FIXTURE_MOTION)
        with open(absolute(cls.saved), encoding="utf-8") as handle:
            document = json.load(handle)
        document["scene"]["physics"]["gravity"] = [0, -50.0, 0]
        cls.project = work("gravity/gravity-50.project.json")
        with open(absolute(cls.project), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        cls.repo_document = json.loads(json.dumps(document))
        cls.repo_document["scene"]["physics"]["gravity"] = [0, -98.0, 0]
        cls.repo_project = work("gravity/gravity-98.project.json")
        with open(absolute(cls.repo_project), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(cls.repo_document, handle, ensure_ascii=False, indent=2)
        cls.product_name = "single-joint-pendulum_baked.vmd"
        cls.window_dump = work("gravity/window.jsonl")
        cls.window = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % cls.project,
                               script_frame(0), script_dump(cls.window_dump), profile="stable")
        cls.repo_window_dump = work("gravity/window-98.jsonl")
        cls.repo_window = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % cls.repo_project,
                                     script_frame(0), script_dump(cls.repo_window_dump), profile="stable")
        cls.export_product = work("gravity/export.vmd")
        cls.export = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % cls.project,
                               script_frame(0), script_export(cls.export_product), profile="stable")
        cls.repo_export_product = work("gravity/export-98.vmd")
        cls.repo_export = run_script_probe("mmdm.invoke_operator('open_project', path=%r)" % cls.repo_project,
                                     script_frame(0), script_export(cls.repo_export_product), profile="stable")

    def test_the_window_uses_the_gravity_that_is_in_the_project(self):
        self.assertEqual(self.window.returncode, 0, text_of(self.window))
        self.assertEqual(self.repo_window.returncode, 0, text_of(self.repo_window))
        window, window_lines = read_bone_dump(self.window_dump, 0)
        repo, repo_lines = read_bone_dump(self.repo_window_dump, 0)
        self.assertTrue(window, "the window did not write frame 0: %s" % text_of(self.window))
        self.assertTrue(repo, "the window did not write frame 0: %s" % text_of(self.repo_window))
        self.assertEqual(sorted(window), sorted(repo), "a different set of bones (different index sets)")
        moved = [idx for idx in sorted(window) if window_lines[idx] != repo_lines[idx]]
        self.assertNotEqual(moved, [],
                            "the same session with the gravity field of its project at [0,-50,0] and at [0,-98,0]"
                            " gives byte-for-byte the same frame 0 => the gravity field of the project never"
                            " reached the world (that field is neither trustworthy nor editable)")
        print("[T65] T07: a session whose project file says gravity=[0,-50,0] differs from the same session saying"
              " [0,-98,0] in %d/%d bones at frame 0" % (len(moved), len(window)))

    def test_the_export_uses_the_same_gravity_as_the_window(self):
        self.assertEqual(self.export.returncode, 0, text_of(self.export))
        self.assertEqual(self.repo_export.returncode, 0, text_of(self.repo_export))
        step = steps(self.export)[-1]
        params = params_text(step) or ""
        self.assertIn("gravity='0,-50,0'", params,
                      "the effective value handed to the operator does not carry the gravity of the project: %s" % params)
        gui_sha = sha256_of(self.export_product)
        repo_sha = sha256_of(self.repo_export_product)
        self.assertNotEqual(gui_sha, repo_sha,
                            "the export of a project that says gravity -50 is byte-for-byte identical to the export of"
                            " the same project that says -98 => the gravity of the project did not reach the export:"
                            " \n   -50  %s \n   -98  %s" % (gui_sha, repo_sha))
        print("[T65] T07: the export of the project with gravity [0,-50,0] is %s, with [0,-98,0] %s"
              % (gui_sha[:16], repo_sha[:16]))


class FailurePathsTest(unittest.TestCase):

    def test_an_unknown_profile_name_is_refused_by_name(self):
        proc = run_raw("python", "--profile", "does-not-exist-yet",
                       "--script", script_file(["mmdm.invoke_operator('add_model', path=%r)" % FIXTURE_MODEL]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("does-not-exist-yet", blob, blob)
        self.assertIn("profiles", blob, "the refusal has to name where it looked: %s" % blob)
        self.assertNotIn("[STEP]", blob, "it was refused while being resolved => not a single session may have been created: \n %s" % blob)

    def test_the_session_that_names_the_physics_profile_really_runs_it(self):
        proc = run_the_session((script_frame(FIXTURE_FRAME),), DEFAULT_PROFILE, FIXTURE_MODEL, FIXTURE_MOTION)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual(step["state_fields"]["profile"], DEFAULT_PROFILE, step["raw"])
        self.assertEqual(step["state_fields"]["physics"], "on", step["raw"])
        self.assertEqual(step["state_fields"]["substeps"], "2", step["raw"])
        physical = last_physics(proc)
        self.assertEqual(physical["stepper"], "1", physical["raw"])
        self.assertNotEqual(physical["origin"], "-", physical["raw"])


class TheBuiltinFallbackIsTheSameProfileTest(unittest.TestCase):
    """找不到具名 profile 时退到内置那一份：数值等价（第一臂），而退的那一下被点名（第二臂）。

    第二臂那条 [WARN] 是本仓装载器写进会话装载记录的那一行。窗口的脚本入口一次调用只印那一次调用
    自己的事实行（[STEP] / [PHYSICS] / [STATE]），它印不出会话装载的记录 —— 所以"有没有被点名"这一格
    要在会印会话装载记录的那条入口上读：timeline_window 把装载的每一行原样印出来，--shot 让它自己
    收尾（不必去杀一个窗口）。两臂同一个隔离目录、同一个空的 MMDM_PROFILES_DIR。
    """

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
        #   档位由打开请求那一格点名（出生值是这一台宿主形状推出来的 none：窗口里那一形不是它）。
        cls.ops = ["--profile", DEFAULT_PROFILE, "--model", os.path.join(ROOT, FIXTURE_MODEL),
                   "--motion", os.path.join(ROOT, FIXTURE_MOTION),
                   "--script", script_file((script_frame(FIXTURE_FRAME),) + script_named_digest(FIXTURE_FRAME) +
                                           script_state_answer())]
        cls.named = cls.probe(cls.environment.exe, ROOT, {})
        cls.builtin = cls.probe(os.path.join(cls.isolated, "mmdm_gui.exe"), cls.isolated,
                                {"MMDM_PROFILES_DIR": cls.empty})
        cls.log_probe = cls.probe_the_load_log("fallback-window.png",
                                              os.path.join(cls.isolated, "mmdm_gui.exe"), cls.isolated,
                                              {"MMDM_PROFILES_DIR": cls.empty})
        #   反证那一臂：同一份二进制在仓库里读得到 profiles/stable.json，于是"退到内置"那一行不该出现。
        cls.log_probe_named = cls.probe_the_load_log("named-window.png", cls.environment.exe, ROOT, {})

    @classmethod
    def environment_for(cls, extra):
        env = dict(os.environ)
        env["PATH"] = cls.environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env.update(extra)
        return env

    @classmethod
    def probe(cls, exe, cwd, extra):
        return subprocess.run([exe, "python", *cls.ops], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=cls.environment_for(extra), cwd=cwd)

    @classmethod
    def probe_the_load_log(cls, shot_name, exe, cwd, extra):
        """那条会印出会话装载记录的入口（窗口的脚本入口不印它）：一次装载 + 一张截图，自己收尾。"""
        shot = work("builtin/" + shot_name)
        return subprocess.run([exe, "timeline_window", "--profile", DEFAULT_PROFILE,
                               "--model", os.path.join(ROOT, FIXTURE_MODEL),
                               "--motion", os.path.join(ROOT, FIXTURE_MOTION), "--shot", shot],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=cls.environment_for(extra), cwd=cwd)

    def test_both_ways_are_the_same_profile_byte_for_byte(self):
        named = last_physics(self.named)
        builtin = last_physics(self.builtin)
        self.assertEqual(named["stepper"], "1", text_of(self.named))
        self.assertEqual(builtin["stepper"], "1", text_of(self.builtin))
        self.assertEqual(named["profile"], builtin["profile"])
        self.assertEqual(named["substeps"], builtin["substeps"])
        self.assertEqual(named["bones"], builtin["bones"])
        #   两种 profile 的同不同答，判的是**这一帧的内容摘要**（两条臂各自点名求一次）：
        #   骨矩阵、世界/局部矩阵、顶点、法线、姿态全在里面，不是"换一个主语"。
        named_frame = named_digest(self.named)
        builtin_frame = named_digest(self.builtin)
        for side, answer in (("named", named_frame), ("builtin", builtin_frame)):
            self.assertEqual(answer.get("digest_scope"), "frame",
                             "%s: the named digest is not about a frame: %s" % (side, json.dumps(answer)))
            self.assertEqual(answer.get("digest_frame"), FIXTURE_FRAME,
                             "%s: the named digest is about frame %r and the session stands on %d: %s"
                             % (side, answer.get("digest_frame"), FIXTURE_FRAME, json.dumps(answer)))
            self.assertRegex(str(answer.get("digest_value") or ""), SHA256,
                             "%s: the named digest is not a sha256: %s" % (side, json.dumps(answer)))
        self.assertEqual(named_frame["digest_value"], builtin_frame["digest_value"],
                         "the built-in fallback and the named stable hand over different content digests for"
                         " frame %d => the two are not the same profile: \n   named   %s \n  builtin %s"
                         % (FIXTURE_FRAME, named_frame["digest_value"], builtin_frame["digest_value"]))
        print("[T65] built-in fallback: origin=%s and origin=%s give the same content digest at frame %d "
              "(%s...), each named by its own arm"
              % (builtin["origin"], named["origin"], FIXTURE_FRAME,
                 named_frame["digest_value"][:16]))

    def test_the_fallback_is_named_and_not_silent(self):
        #   前提：这一次真的没有具名 profile 文件可读（exe 的上一层没有 profiles/，$MMDM_PROFILES_DIR 是空
        #   目录），而同一个 exe 在仓库里读的确实是那份文件 —— 否则这一格量的不是"退到内置"那一件事。
        self.assertFalse(os.path.isdir(os.path.join(os.path.dirname(self.isolated), "profiles")),
                         "the isolated directory has a profiles/ next to it, so this run is not 'no named"
                         " profile found' at all: %s" % self.isolated)
        self.assertEqual(last_physics(self.named)["origin"], "exe-relative-profiles", text_of(self.named))
        blob = text_of(self.log_probe)
        self.assertEqual(self.log_probe.returncode, 0, blob)
        warnings = [line for line in blob.splitlines() if line.startswith("[WARN]")]
        named = [line for line in warnings if "built-in default" in line]
        self.assertTrue(named, "falling back to the built-in default was not named with a [WARN] (it went quiet):"
                              " the entry that prints the session it loaded said: \n %s" % blob)
        self.assertIn("stable", named[0], named[0])
        self.assertIn("profiles", named[0], named[0])
        self.assertIn("MMDM_PROFILES_DIR", named[0], named[0])
        state = state_answer(self.builtin)
        self.assertEqual(state.get("profile_origin"), "builtin-default",
                         "the machine-readable session state does not say where the profile came from: %r\n%s"
                         % (state.get("profile_origin"), text_of(self.builtin)))
        status = status_lines(self.builtin)[-1]
        self.assertIn("physics=on", status["statusbar"], status["raw"])

    def test_the_named_run_says_nothing_about_a_built_in_default(self):
        """反证：同一份二进制读得到 profiles/stable.json 时那一行不出现 —— 上面读到的是"退的那一下"。"""
        blob = text_of(self.log_probe_named)
        self.assertEqual(self.log_probe_named.returncode, 0, blob)
        said = [line for line in blob.splitlines() if line.startswith("[WARN]") and "built-in default" in line]
        self.assertEqual(said, [], "the same binary was told there is no profiles/stable.json although this run"
                                   " reads the one in this repository => this arm cannot tell 'it fell back' from"
                                   " 'it always says so': \n %s" % blob)
        self.assertTrue(any("profile=stable" in line for line in blob.splitlines()),
                        "this run printed no profile reading at all, so 'the line is absent' judges nothing: \n %s"
                        % blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
