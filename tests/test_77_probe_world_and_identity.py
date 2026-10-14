#!/usr/bin/env python3
"""探针这一个入口的三条不变量（T77 拆出的一族）：

  * 判据 A：physics_probe 与 bake 是**同一个世界** —— 逐帧逐骨的世界矩阵逐字节相同；
  * 判据 B：每一份 probe --output 都自带格式身份（schema + version），源码里那一份与产物里
    那一份是同一个值（摘掉一半必须红，并点名少的是哪一半）；
  * 判据 C：第三个世界（physics_selftest）被点名拒绝 —— 帧率 / 重力 / 默认 N 不一致时它必须
    拒绝，而不是接受并忽略。
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

from physics_invariants_support import (PROBE_FRAMES,
                                        TMP,
                                        cli_exe,
                                        lex_lines,
                                        load_pairs,
                                        patch_pairs,
                                        real_asset_scene)

# ------------------------------------------------------------------ 判据 A：probe 与 bake 是**同一个世界**
#
# 不变量（票 13 的 A）：只有一个世界驱动器；探针与烘焙是**同一个种子**。
# 读数：physics_probe --model … --motion … 的 --ground-truth 与 bake --ground-truth **逐行逐位**相同。
# 两份用的是同一套交换格式（逐帧 {"frame","bone","idx","m"} 的世界矩阵，与 dump_bones --format json 同形）。
# 为什么这不是同义反复：两次运行是两个进程、两个算子、两套入口参数（--frames 与 --end），
# 连起来它们的只有"世界怎么被种下去"这一件事 —— 探针带着姿态通道，于是预滚是 rest -> pose，
# 与 bake 逐位同一条路。
#
# 红臂（同一棵树里跑）：$MMDM_PHYSICS_NO_POSE_SEED=1 让**步进器**假装没有姿态通道（世界退回第二条
# 循环：预滚目标是建模静置态）。求值器照常发布姿态通道、--output 与 --ground-truth 照常写出完整的一批帧
# —— 于是红的是**世界**（同形状的两份数据、数字不同），不是**仪器**（探针没有数据可写）。
PROBE_WORLD_FRAMES = 121                 # 0..120，与墙里 dump/bake 的实资产那一段同一批帧
PROBE_WORLD_END = 120
PROBE_WORLD_PROFILE = "stable"
PROBE_WORLD_SUBSTEPS = 2
NO_POSE_SEED_ENV = "MMDM_PHYSICS_NO_POSE_SEED"


def probe_world_run(model, motion, no_pose_seed=False):
    """跑一次 physics_probe（带动作 + --ground-truth），交回 (proc, 文本, gt 行, --output 的 JSON)。"""
    directory = os.path.join(TMP, "probe-world-red" if no_pose_seed else "probe-world")
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "probe-gt.jsonl")
    out = os.path.join(directory, "probe.json")
    for path in (truth, out):
        if os.path.isfile(path):
            os.remove(path)
    argv = [cli_exe(), "physics_probe", "--model", model, "--motion", motion,
            "--start", "0", "--frames", str(PROBE_WORLD_FRAMES),
            "--profile", PROBE_WORLD_PROFILE, "--substeps", str(PROBE_WORLD_SUBSTEPS),
            "--output", out, "--ground-truth", truth]
    env = dict(os.environ)
    env.pop(NO_POSE_SEED_ENV, None)
    if no_pose_seed:
        env[NO_POSE_SEED_ENV] = "1"
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT, env=env)
    lines = None
    if os.path.isfile(truth):
        with open(truth, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, text_of(proc), lines, data


def bake_world_truth(model, motion):
    """跑一次 bake --ground-truth（同一份模型/动作/profile/帧范围）并只交回那些行。"""
    directory = os.path.join(TMP, "bake-world")
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "bake-gt.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [cli_exe(), "bake", "--model", model, "--motion", motion,
            "--start", "0", "--end", str(PROBE_WORLD_END),
            "--profile", PROBE_WORLD_PROFILE, "--substeps", str(PROBE_WORLD_SUBSTEPS),
            "--ground-truth", truth, "--output-dir", os.path.join(directory, "out")]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT)
    lines = None
    if os.path.isfile(truth):
        with open(truth, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    return proc, text_of(proc), lines


def frame_body_row(data, frame, index):
    """--output 的逐帧刚体位姿里那一行（帧号要真的在，否则这条正控是空的）。"""
    for row in data["frames"]:
        if row["frame"] == frame:
            if index >= len(row["bodies"]):
                raise AssertionError("帧 %d 只有 %d 个刚体样本，取不到 #%d"
                                     % (frame, len(row["bodies"]), index))
            return row["bodies"][index]
    raise AssertionError("%d 帧上没有刚体样本（采样的帧集变了？）" % frame)


class TheProbeAndTheBakeAreTheSameWorldTest(unittest.TestCase):
    """判据 A ：真资产 miku + bow.vmd 上，探针的逐帧刚体位姿与 bake --ground-truth 逐行逐位相同。"""

    @classmethod
    def setUpClass(cls):
        cls.model, cls.motion = require_real_scene()
        cls.bake_proc, cls.bake_text, cls.truth = bake_world_truth(cls.model, cls.motion)
        cls.proc, cls.text, cls.lines, cls.data = probe_world_run(cls.model, cls.motion)
        cls.red_proc, cls.red_text, cls.red_lines, cls.red_data = probe_world_run(
            cls.model, cls.motion, no_pose_seed=True)
        for label, proc, text, lines in (("physics_probe", cls.proc, cls.text, cls.lines),
                                         ("physics_probe 红臂", cls.red_proc, cls.red_text, cls.red_lines),
                                         ("bake", cls.bake_proc, cls.bake_text, cls.truth)):
            if proc.returncode != 0 or not lines:
                raise AssertionError("%s 失败（rc=%d，gt 行 %s）：\n%s\n%s"
                                     % (label, proc.returncode,
                                        "无" if lines is None else len(lines), text, proc.stderr))

    def test_the_probe_writes_the_same_bone_world_matrices_as_the_bake(self):
        self.assertEqual(len(self.lines), len(self.truth),
                         "两份交换格式的行数不同：probe %d 行，bake %d 行"
                         % (len(self.lines), len(self.truth)))
        differing = [i for i, (a, b) in enumerate(zip(self.lines, self.truth)) if a != b]
        self.assertEqual(differing, [],
                         "同一份模型/动作/profile/帧范围上，physics_probe --ground-truth 与 bake "
                         "--ground-truth 有 %d 行不同，第一条在第 %d 行：\n  probe: %s\n  bake : %s"
                         % (len(differing), differing[0] + 1 if differing else 0,
                            self.lines[differing[0]] if differing else "",
                            self.truth[differing[0]] if differing else ""))
        self.assertGreater(len(self.truth), PROBE_WORLD_FRAMES,
                           "交换格式只有 %d 行：这条判据在比两份几乎空的文件" % len(self.truth))
        print("[T77] 判据 A：探针与烘焙在 miku + bow.vmd 上写出同一份逐帧骨世界矩阵"
              "（%d 行，逐行逐位相同）" % len(self.truth))

    def test_putting_the_world_back_on_the_second_loop_is_red(self):
        self.assertNotEqual(self.red_lines, self.truth,
                            "反证开关 %s=1 之后探针的交换格式仍然与 bake 逐行相同 ⇒ 这条判据没有分辨力"
                            % NO_POSE_SEED_ENV)
        differing = [i for i, (a, b) in enumerate(zip(self.red_lines, self.truth)) if a != b]
        first = differing[0]
        self.assertGreater(len(differing), 100,
                           "红臂只让 %d 行不同（第一条在第 %d 行）—— 两个世界差得太小，"
                           "这条判据可能只在比最后一位小数" % (len(differing), first + 1))
        self.assertIn(NO_POSE_SEED_ENV, self.red_text,
                      "the red-arm run did not name which switch it set itself (a reader cannot tell that this run is the counter-evidence)")
        print("[T77] 判据 A 红臂（%s=1）：%d/%d 行不同，第一条在第 %d 行"
              % (NO_POSE_SEED_ENV, len(differing), len(self.truth), first + 1))
        print("        probe:%s" % self.red_lines[first][:200])
        print("        bake :%s" % self.truth[first][:200])

    def test_the_red_arm_moved_the_bodies_not_only_the_dump(self):
        for frame in (0, 60):
            self.assertNotEqual(frame_body_row(self.red_data, frame, 3),
                                frame_body_row(self.data, frame, 3),
                                "反证开关那一跑在帧 %d 上的刚体位姿与正控逐位相同："
                                "世界没有被换掉，只是落盘的那一份变了" % frame)
        self.assertEqual(self.data["run"]["frames"], PROBE_WORLD_FRAMES,
                         "探针报告的可见帧数与判据说的不是同一段：%r" % (self.data["run"],))
        print("[T77] criterion A red arm: the pose of rigid body #3 at frames 0 and 60 really changed the world (not only the copy that landed on disk)")

# ------------------------------------------------------------------ 判据 B：每一份 probe --output 都带格式身份
#
# 不变量（票 13 的 B）：探针的产物自带**格式身份**（schema + version）。读的人不必靠字段猜版本，
# 新旧两种读法也不必靠"有没有某个业务字段"来分辨：两个字段都在 = 新格式，两个都不在 = 旧格式。
#
# 形状判据钉住"以后不许再出没有身份的输出"：写 --output 的那一处必须**同时**写出两半 ——
# 少一半就红，并且点名少的是哪一半。红臂在真实文件的文本上做（内存副本，不动工作树）。
# 运行那一半另有两条：产物里的身份与源码里的常量必须**是同一个值**（两处不会漂），
# 以及"旧格式"这一读法真的能把一份缺身份的文件分辨出来（在内存里把两半摘掉）。
PROBE_REPORT_FILE = "src/physics/physics_probe_operator.cpp"
#: 写报告那一处的锚点。刻意**不**写引号/反斜杠：C++ 源码里那一行是 json += "\"operator\":\"physics_probe\""，
#: 锚点只认「同一行里同时有 json +=、operator、physics_probe」这三样。
PROBE_REPORT_ANCHOR = ("json +=", "operator", "physics_probe")
PROBE_IDENTITY_WINDOW = 12
PROBE_SCHEMA_PREFIX = "mmdm.physics.probe/"
PROBE_SCHEMA_CONST = re.compile(r'kProbeOutputSchema\s*=\s*"([^"]+)"')
PROBE_VERSION_CONST = re.compile(r"kProbeOutputVersion\s*=\s*(\d+)")


def probe_report_identity_offenders(pairs):
    """写 --output 的那一处必须同时写出 schema 与 version（少一半 = 没有身份）。"""
    offenders = []
    scanned = 0
    for rel, text in pairs:
        if rel != PROBE_REPORT_FILE:
            continue
        scanned += 1
        no_comments = lex_lines(text)[0]
        anchor = None
        for index, line in enumerate(no_comments):
            if all(token in line for token in PROBE_REPORT_ANCHOR):
                anchor = index
                break
        if anchor is None:
            offenders.append("%s 找不到探针写 --output 的那一处（锚点 %r 变了？）"
                             % (rel, " + ".join(PROBE_REPORT_ANCHOR)))
            continue
        window = no_comments[anchor:anchor + PROBE_IDENTITY_WINDOW + 1]
        # 判的是**身份常量**有没有被写进去，不是 "schema" 这个字面量：报告里 profile 那一段也有
        # schema/version（那是 profile 的身份），按字面量找会让"摘掉身份"那一跑照样绿。
        for field, constant in (("schema", "kProbeOutputSchema"), ("version", "kProbeOutputVersion")):
            if not any(constant in line and "json +=" in line for line in window):
                offenders.append("%s:%d 附近没有把 %s 写进报告（没有 %s）：探针 --output 的格式身份少了一半"
                                 % (rel, anchor + 1, field, constant))
    if not scanned:
        offenders.append("%s 不在扫描面上（判据扫了个空就是没分辨力）" % PROBE_REPORT_FILE)
    return offenders


def declared_probe_identity():
    """源码里声明的那一对身份常量（产物必须与它们逐字相同，否则两处会漂）。"""
    text = dict(load_pairs(ROOT, [PROBE_REPORT_FILE]))[PROBE_REPORT_FILE]
    schema = PROBE_SCHEMA_CONST.search(text)
    version = PROBE_VERSION_CONST.search(text)
    if schema is None or version is None:
        raise AssertionError("%s 里找不到 kProbeOutputSchema / kProbeOutputVersion 的声明"
                             % PROBE_REPORT_FILE)
    return schema.group(1), int(version.group(1))


def probe_identity_missing(data):
    """一份 probe --output 缺哪些身份字段：空 = 新格式；两个都缺 = 旧格式（这一个读法是确定的）。"""
    missing = []
    schema = data.get("schema")
    if not isinstance(schema, str) or not schema.startswith(PROBE_SCHEMA_PREFIX):
        missing.append("schema")
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        missing.append("version")
    return missing


def probe_output(tag, argv):
    """跑一次 physics_probe 并交回 (proc, --output 的 JSON)。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "identity-" + tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", *argv, "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


class EveryProbeOutputCarriesItsFormatIdentityTest(unittest.TestCase):
    """判据 B ：探针的每一份 --output 都带格式身份，且源码里那一份与产物里那一份是同一个值。"""

    @classmethod
    def setUpClass(cls):
        cls.model, cls.motion = require_real_scene()
        cls.declared = declared_probe_identity()
        cls.runs = {}
        cls.runs["synthetic"] = probe_output(
            "synthetic", ["--synthetic", "chain-clean", "--frames", str(PROBE_FRAMES), "--bones", "0"])
        cls.runs["motion"] = probe_output(
            "motion", ["--model", cls.model, "--motion", cls.motion, "--start", "0", "--frames", "3",
                       "--profile", PROBE_WORLD_PROFILE, "--substeps", str(PROBE_WORLD_SUBSTEPS),
                       "--bones", "0"])
        cls.runs["seam"] = probe_output(
            "seam", ["--synthetic", "chain-clean", "--frames", str(PROBE_FRAMES),
                     "--inject_substep", "bad-range"])
        for label, (proc, data) in cls.runs.items():
            if proc.returncode != 0 or data is None:
                raise AssertionError("physics_probe（%s 那一跑）失败：\n%s\n%s"
                                     % (label, text_of(proc), proc.stderr))

    def test_every_output_has_both_halves(self):
        for label, (_proc, data) in self.runs.items():
            self.assertEqual(probe_identity_missing(data), [],
                             "physics_probe 的 %s 那一跑没有格式身份（缺 %r）：\n%s"
                             % (label, probe_identity_missing(data), json.dumps(data, ensure_ascii=False)[:400]))
        print("[T77] 判据 B：%d 份 probe --output 都带 schema=%s version=%d"
              % (len(self.runs), self.declared[0], self.declared[1]))

    def test_the_product_and_the_source_declare_the_same_identity(self):
        for label, (_proc, data) in self.runs.items():
            self.assertEqual((data.get("schema"), data.get("version")), self.declared,
                             "physics_probe 的 %s 那一跑产物的身份与源码里的常量不是同一个值"
                             "（两处会漂）：产物 %r vs 源码 %r"
                             % (label, (data.get("schema"), data.get("version")), self.declared))

    def test_an_output_without_the_identity_is_read_as_the_old_format(self):
        _proc, data = self.runs["synthetic"]
        old = {key: value for key, value in data.items() if key not in ("schema", "version")}
        self.assertEqual(probe_identity_missing(old), ["schema", "version"],
                         "with both halves removed the reading still says it has an identity => the old and new readings cannot tell them apart")
        half = dict(old, schema=data["schema"])
        self.assertEqual(probe_identity_missing(half), ["version"],
                         "with only the schema left the reading has to name the missing version")
        print("[T77] 判据 B：缺身份的产物被读成旧格式（点名 %r），只给一半也被点名"
              % (probe_identity_missing(old),))

    def test_dropping_the_identity_is_red_and_names_the_half(self):
        pairs = load_pairs(ROOT, [PROBE_REPORT_FILE])
        self.assertEqual(probe_report_identity_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        identity_lines = [line for line in lex_lines(pairs[0][1])[0]
                          if "json +=" in line and ("kProbeOutputSchema" in line or
                                                    "kProbeOutputVersion" in line)]
        self.assertEqual(len(identity_lines), 2, "身份两半在源码里不是两行：%r" % identity_lines)
        version_line = [line for line in identity_lines if "kProbeOutputVersion" in line][0]
        half = patch_pairs(pairs, PROBE_REPORT_FILE, version_line, "")
        half_offenders = probe_report_identity_offenders(half)
        self.assertTrue(any("version" in item for item in half_offenders),
                        "只给一半（摘掉 version）却没红：%r" % (half_offenders,))
        both = patch_pairs(pairs, PROBE_REPORT_FILE, "\n".join(identity_lines), "")
        both_offenders = probe_report_identity_offenders(both)
        self.assertTrue(any("schema" in item for item in both_offenders) and
                        any("version" in item for item in both_offenders),
                        "两半都摘掉却没同时点名两个：%r" % (both_offenders,))
        print("[T77] 判据 B 红臂：摘掉 version -> %s" % half_offenders[0])
        print("[T77] 判据 B 红臂：两半都摘 -> %s" % "；".join(both_offenders))

# ------------------------------------------------------------------ 判据 C：第三个世界被点名（physics_selftest）
#
# 不变量：physics_selftest 是**另一个独立世界**（它的配方编译在二进制里：帧率 30、重力 (0,-98,0)、
# 默认 N=2、自己的地面盒与两个单位盒、自己的阻尼配方，不读任何 profile 文件）。这件事必须由它自己说出来，
# 而 --profile 要么**一致**（那时它不改变这一跑的数，给一条点名 WARN、rc=0），要么**点名拒绝**
# （那份 profile 会给出另一个世界，本算子无法履行它）—— 不许"接受并忽略"。
#
# 为什么选"显式化 + 拒绝"而不是"并进同一个驱动器"：spec 的「登记不做」第 8 条记着这个算子的价值恰在
# "另一个独立世界"，只要求它在常量与 profile 不一致时报出来；而"并进去"要把它自己的地面盒/两个单位盒/
# 阻尼配方整套换成 MMDM 世界，改的是它的数、也不再是那个朴素 Bullet 冒烟测试。
SELFTEST_WORLD_MARK = "its own independent world"
SELFTEST_RECIPE_TEXT = ("frame_rate=30", "gravity=(0, -98, 0)", "default N=2")


def selftest_run(*argv):
    """跑一次 physics_selftest（CLI），交回 (proc, stdout+stderr)。"""
    proc = subprocess.run([cli_exe(), "physics_selftest", *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600, cwd=ROOT)
    return proc, text_of(proc)


def other_world_profile(tag="other-world"):
    """stable 的副本，只改三处**配方常量**（帧率 / 重力 / 默认 N）—— 那就是另一个世界。"""
    os.makedirs(TMP, exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["frame_rate"] = 60
    document["gravity"] = [0, -50, 0]
    document["substeps"] = {"default": 4, "allowed": [1, 2, 4]}
    path = os.path.join(TMP, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class TheThirdWorldIsNamedAndRefusesTest(unittest.TestCase):
    """判据 C ：独立世界被点名；--profile 要么一致（WARN，rc=0），要么点名拒绝（rc≠0）。"""

    def test_the_operator_names_its_own_world(self):
        proc, text = selftest_run()
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn(SELFTEST_WORLD_MARK, text,
                      "physics_selftest 没有点名它是另一个独立世界：读的人只能靠读源码才知道"
                      "他看到的数不是 bake / 物理探针那个世界里的数：\n" + text[:600])
        for token in SELFTEST_RECIPE_TEXT:
            self.assertIn(token, text, "点名里缺了配方常量 %r" % token)
        # 正控：它点名的就是它真的用的那几个数（没给 --profile 时与改动前逐行相同的那几栏）。
        self.assertIn("N=2", text)
        self.assertIn("steps=180", text)
        self.assertNotIn("[WARN]", text, "没给 --profile 时不该有警告（既有判据）：\n" + text[:600])

    def test_a_profile_that_agrees_is_a_named_warning_not_a_refusal(self):
        proc, text = selftest_run("--profile", "stable")
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("--profile 'stable'", text)
        self.assertIn("NO effect", text)

    def test_a_profile_that_would_change_the_world_is_refused_by_name(self):
        path = other_world_profile()
        proc, text = selftest_run("--profile", path)
        self.assertNotEqual(proc.returncode, 0,
                            "一个会给出另一个世界的 profile 被接受了（rc=0）：这正是「接受并忽略」\n"
                            + text[:800])
        self.assertIn("[FAIL]", text)
        self.assertIn(path, text, "the refusing run did not name which profile it refused")
        for token in ("frame_rate=60", "gravity=(0, -50, 0)", "default N=4"):
            self.assertIn(token, text, "拒绝的理由里没有点名不一致的那一项 %r" % token)
        self.assertNotIn("[OK] bullet 2.76 linked", text,
                         "the refusing run ran the recipe anyway: the refusal has to happen before the world is built")
        print("[T77] 判据 C：另一个世界（帧率/重力/默认 N 都不一致）被点名拒绝（rc=%d）" % proc.returncode)

    def test_an_explicit_n_only_removes_the_n_conflict(self):
        path = other_world_profile()
        proc, text = selftest_run("--profile", path, "--substeps", "4")
        self.assertNotEqual(proc.returncode, 0,
                            "--substeps 抵掉 N 那一项之后，帧率与重力两项仍然必须拒绝：\n" + text[:800])
        self.assertIn("frame_rate=60", text)
        self.assertIn("gravity=(0, -50, 0)", text)
        self.assertNotIn("default N=4", text,
                         "--substeps 给了 N 之后不该再拿 profile 的默认 N 说事（那一项已经被覆写）：\n"
                         + text[:800])

def require_real_scene():
    """真资产那一对（policy 模型 .dsh/tda/miku.pmx + 一次性现场动作 .dsh/tmp/bow.vmd）。

    定位 / 身份 / skip 口径的**唯一实现**是 tests/test_76_physics_hang.py 的 require_scene()
    （policy 资产缺 = 红 + 取回途径；一次性现场文件缺 = 响亮 skip）—— 这里不重抄候选表。
    只补一句：**在本模块里**这条 skip 为什么不会把判据变静音。
    """
    try:
        return real_asset_scene()
    except unittest.SkipTest as skip:
        raise unittest.SkipTest(
            "本模块还有一条不依赖 .dsh/ 的臂：合成场景上的产物身份（schema / version 两半，摘掉一半必须红）与第三个世界 physics_selftest 的点名拒绝 —— 它们与资产无关。"
            "\n%s" % skip)

if __name__ == "__main__":
    unittest.main(verbosity=2)
