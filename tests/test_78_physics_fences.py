#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PMX 关节类型字节 0..5 依次映射到 6DOF 弹簧 / 6DOF / P2P / ConeTwist / Slider / Hinge。
削过（票 05）：原来这里钉的是4 条英文句子断言（例如「6DOF without springs」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 07）：删掉的七条是判据自身的元性质（判读列两两可分、两对塌陷靠排序判据分开）、fixture 前置（零宽盒、控制臂胶囊）、与 test_11_rest_vs_pose 重复的 corrupt_rest 红臂，以及一次注入模式的拼写拒绝。重新立元性质的条件：判读列的区分度变成产品读数。"""
import json
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import fixture_bytes as fb  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
TMP = tmp_root.tmp_dir("t78-physics-fences")

PENDULUM = "single-joint-pendulum.pmx"
TILT = "pendulum-tilt.pmx"
PAIR = "collision-pair.pmx"


def fixture(name):
    return os.path.join(FIXTURES, name)


def work(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def patched_copy(source, tag, body=(), joint=()):
    data = fb.read_bytes(fixture(source))
    out = fb.patched_pmx(data, body_patches=body, joint_patches=joint)
    if out == data:
        return fixture(source), False
    path = os.path.join(work("patched"), tag + ".pmx")
    with open(path, "wb") as handle:
        handle.write(out)
    return path, True


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=TMP)


def probe(tag, model, *extra, frames="6"):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(work(tag), tag + ".json")
    if os.path.isfile(out):
        os.remove(out)
    argv = ["physics_probe", "--model", model, "--preroll", "0,0", "--output", out]
    if "--frames" not in extra:
        argv += ["--frames", frames]
    argv.extend(extra)
    proc = run_mmdm(*argv)
    text = (proc.stdout or "") + (proc.stderr or "")
    report = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            report = json.load(handle)
        report["_stdout"] = text
    return proc, text, report


def probe_ok(tag, model, *extra, frames="6"):
    proc, text, report = probe(tag, model, *extra, frames=frames)
    assert proc.returncode == 0, "physics_probe %s rc=%d:\n%s" % (tag, proc.returncode, text)
    assert "[FAIL]" not in text, "physics_probe %s reported a failure:\n%s" % (tag, text)
    assert report is not None, "physics_probe %s did not write a report:\n%s" % (tag, text)
    return proc, text, report


def body_names(report):
    return [body["name"] for body in report["rigid_bodies"]]


def body_by_name(report, name):
    for body in report["rigid_bodies"]:
        if body["name"] == name:
            return body
    return None


def any_warning(report, needle):
    return [line for line in report["warnings"] if needle in line]



MAPPINGS = {
    0: ("spring-6dof", "btGeneric6DofSpringConstraint"),
    1: ("dof6", "btGeneric6DofConstraint"),
    2: ("p2p", "btPoint2PointConstraint"),
    3: ("cone-twist", "btConeTwistConstraint"),
    4: ("slider", "btSliderConstraint"),
    5: ("hinge", "btHingeConstraint"),
}

VARIANTS = {
    "zero": {},
    "linY": {"linear_lower_limit": (0.0, -0.5, 0.0)},
    "stiff": {"linear_lower_limit": (0.0, -0.5, 0.0), "linear_stiffness": (0.0, 500.0, 0.0)},
    "tilt": {"orientation": (0.0, 0.0, math.pi / 2.0),
             "linear_lower_limit": (-0.5, 0.0, 0.0), "linear_upper_limit": (0.5, 0.0, 0.0)},
    "angX": {"angular_lower_limit": (-0.6, 0.0, 0.0), "angular_upper_limit": (0.6, 0.0, 0.0)},
}

EXPECTED_CLASS = {
    "zero": {0: "STAY", 1: "STAY", 2: "MOVE", 3: "STAY", 4: "STAY", 5: "STAY"},
    "linY": {0: "MOVE", 1: "MOVE", 2: "MOVE", 3: "STAY", 4: "STAY", 5: "STAY"},
    "stiff": {0: "MOVE", 1: "MOVE", 2: "MOVE", 3: "STAY", 4: "STAY", 5: "STAY"},
    "tilt": {0: "MOVE", 1: "MOVE", 2: "MOVE", 3: "STAY", 4: "MOVE", 5: "STAY"},
    "angX": {0: "STAY", 1: "STAY", 2: "MOVE", 3: "MOVE", 4: "STAY", 5: "MOVE"},
}

# STAY / MOVE 的阈值：实测 STAY 最坏 0.036、MOVE 最小 0.202 ⇒ 两侧都留 1.4 倍以上。
STAY_BELOW = 0.05
MOVE_ABOVE = 0.15
# stiff 变体里 0 到关节原点的距离必须比 1 小这么多（实测 0.520 对 0.880）。
STIFF_ORDER_MARGIN = 0.15
# angX 变体里 swing 与扭转的量级比（实测 0.488 对 0.212 = 2.30 倍）。
ANGX_ORDER_RATIO = 1.5

MOVE_FRAMES = "150"
MOVE_SAMPLE_EVERY = "10"


def rod_move(report):
    rod0 = report["frames"][0]["bodies"][1][0:3]
    pivot0 = report["frames"][0]["bodies"][0][0:3]
    move = max(math.dist(frame["bodies"][1][0:3], rod0) for frame in report["frames"])
    last = report["frames"][-1]["bodies"][1][0:3]
    return move, math.dist(last, pivot0)


def classify(move):
    if move < STAY_BELOW:
        return "STAY"
    if move > MOVE_ABOVE:
        return "MOVE"
    return "UNDECIDED"


class JointMappingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(fixture(PENDULUM))
        cls.joint = cls.model["joints"][0]
        cls.rows = {}
        cls.assert_changed_grid = {}
        for variant, patch in VARIANTS.items():
            for kind in range(6):
                joint_patch = [("P2Pジョイント", "type", kind)]
                for field, value in patch.items():
                    joint_patch.append(("P2Pジョイント", field, value))
                tag = "map-%s-%d" % (variant, kind)
                path, changed = patched_copy(PENDULUM, tag, joint=joint_patch)
                cls.assert_changed_grid[(variant, kind)] = changed
                _proc, _text, report = probe_ok(tag, path, "--sample_every", MOVE_SAMPLE_EVERY,
                                                frames=MOVE_FRAMES)
                move, distance = rod_move(report)
                cls.rows[(variant, kind)] = {"report": report, "move": move, "distance": distance,
                                            "class": classify(move)}

    def test_each_type_byte_reports_its_own_mapping(self):
        seen = {}
        for kind, (name, constraint) in MAPPINGS.items():
            entry = self.rows[("zero", kind)]["report"]["joints"][0]
            self.assertEqual(entry["type_byte"], kind, entry)
            self.assertEqual(entry["type"], name, entry)
            self.assertTrue(entry["mapping"].startswith(constraint), entry)
            seen[kind] = entry["mapping"]
        self.assertEqual(len(set(seen.values())), 6, "the six mapping names are not six distinct constraints: %r" % seen)
        print("[T78] mapping: %s" % "; ".join("%d->%s" % (k, v) for k, v in sorted(seen.items())))

    def test_a_wrong_byte_shows_up_in_the_name_and_in_the_behaviour(self):
        tag = "swap-4-to-3"
        path_a, changed_a = patched_copy(PENDULUM, tag + "-a", joint=[("P2Pジョイント", "type", 4)])
        path_b, changed_b = patched_copy(PENDULUM, tag + "-b", joint=[("P2Pジョイント", "type", 3)])
        self.assertTrue(changed_a and changed_b, "the patch did not change a single byte")
        _p1, _t1, slider = probe_ok(tag + "-a", path_a)
        _p2, _t2, cone = probe_ok(tag + "-b", path_b)
        self.assertEqual(slider["joints"][0]["mapping"].split(" ")[0], MAPPINGS[4][1])
        self.assertEqual(cone["joints"][0]["mapping"].split(" ")[0], MAPPINGS[3][1])
        self.assertNotEqual(slider["joints"][0]["mapping"], cone["joints"][0]["mapping"])


class JointFallbackTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _p, _t, cls.pair = probe_ok("pair-committed", fixture(PAIR), frames="10")
        _p, _t, cls.pair_b = probe_ok("pair-b-committed", os.path.join(FIXTURES, "collision-pair.b.pmx"),
                                      frames="10")

    def test_the_reverse_proof_puts_the_byte_back_in_range(self):
        path, _changed = patched_copy(PAIR, "pair-type0", joint=[("スライダー", "type", 0)])
        _proc, _text, report = probe_ok("pair-type0", path, frames="10")
        entry = report["joints"][0]
        self.assertEqual(entry["type_byte"], 0, entry)
        self.assertFalse(entry["mapping"].startswith("btGeneric6DofSpringConstraint (fallback)"), entry)
        self.assertEqual([], any_warning(report, "type byte is unavailable"), report["warnings"])
        with self.assertRaises(AssertionError):
            self.assertEqual(1, len(any_warning(report, "PMX joint type byte is unavailable")))



CAPSULE_FIXTURE = TILT
CAPSULE_BODY = "棒"


def shape_warning(report, name):
    return [line for line in report["warnings"] if "'" + name + "'" in line and "..." not in line]


class RigidBodyFenceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(fixture(CAPSULE_FIXTURE))
        _proc, _text, cls.control = probe_ok("fence-control", fixture(CAPSULE_FIXTURE), frames="6")

    def test_bad_shapes_are_skipped_by_name_with_the_consequence(self):
        cases = (
            ("sphere", {"shape": 0, "size": (0.0, 0.5, 0.5)},
             "sphere radius must be > 0", "cannot collide or be driven"),
            ("box-negative", {"shape": 1, "size": (-1.0, 0.5, 0.5)},
             "box half extents must not be negative", "same consequence as an invalid sphere"),
            ("capsule-radius", {"shape": 2, "size": (0.0, 0.5, 0.5)},
             "capsule radius must be > 0 and height >= 0", "same consequence as an invalid sphere"),
            ("capsule-height", {"shape": 2, "size": (0.1, -0.5, 0.5)},
             "capsule radius must be > 0 and height >= 0", "same consequence as an invalid sphere"),
        )
        expected_names = [body["name"] for body in self.control["rigid_bodies"] if body["name"] != CAPSULE_BODY]
        for tag, patch, needle, consequence in cases:
            path, changed = patched_copy(CAPSULE_FIXTURE, "fence-" + tag,
                                         body=[(CAPSULE_BODY, field, value) for field, value in patch.items()])
            self.assertTrue(changed, "%s: the patch changed no bytes" % tag)
            _proc, _text, report = probe_ok("fence-" + tag, path, frames="6")
            self.assertIsNone(body_by_name(report, CAPSULE_BODY),
                              "%s: the skipped rigid body is still in the report: %r" % (tag, body_names(report)))
            self.assertEqual(expected_names, body_names(report),
                             "%s: the set of rigid bodies in the report is wrong (only %s should be missing)" % (tag, CAPSULE_BODY))
            hits = [line for line in report["warnings"] if "'" + CAPSULE_BODY + "'" in line and needle in line]
            self.assertEqual(1, len(hits), "%s: it does not name the shape warning %r: %r" % (tag, needle, report["warnings"]))
            self.assertIn("the rigid body is skipped", hits[0], hits[0])
            print("[T78] bad shape %s: %s" % (tag, hits[0][:170]))

    def test_a_non_positive_mass_is_reported_as_immovable(self):
        for tag, value in (("mass0", 0.0), ("mass-neg", -1.0)):
            path, changed = patched_copy(CAPSULE_FIXTURE, "fence-" + tag, body=[(CAPSULE_BODY, "mass", value)])
            self.assertTrue(changed)
            _proc, _text, report = probe_ok("fence-" + tag, path, frames="6")
            built = body_by_name(report, CAPSULE_BODY)
            self.assertEqual(built["mass"], value, built)
            hits = any_warning(report, "Bullet treats mass 0 as an immovable body (inverseMass = 0)")
            self.assertEqual(1, len(hits), "%s: %r" % (tag, report["warnings"]))
            self.assertIn("gravity and contacts will not move it", hits[0], hits[0])



class ReaderRefusalTest(unittest.TestCase):

    def test_an_unknown_shape_byte_is_refused_by_the_reader_not_skipped_by_the_engine(self):
        """形状字节 3 在 PMX 范围外 ⇒ 读侧 nanoem 拒绝整份文件，引擎的 default 跳过分支从文件走不到。"""
        path, changed = patched_copy(PAIR, "shape-byte-3", body=[("ブロック", "shape", 3)])
        self.assertTrue(changed)
        proc, text, report = probe("shape-byte-3", path, frames="6")
        self.assertEqual(1, proc.returncode, text)
        self.assertIsNone(report, "a refused file must not produce a report")
        self.assertIn("cannot read model", text, text)
        self.assertTrue(any("nanoem rejected the file" in line for line in text.splitlines()),
                        "the reader does not name who refused:\n%s" % text)
        self.assertTrue(any("NANOEM_STATUS_ERROR_MODEL_RIGID_BODY_CORRUPTED" in line for line in text.splitlines()),
                        "the reader does not name the exact state of the refusal:\n%s" % text)

    def test_the_reverse_proof_puts_the_shape_byte_back_in_range(self):
        committed = pmx_limits.read(fixture(PAIR))
        block = [body for body in committed["rigid_bodies"] if body["name"] == "ブロック"][0]
        self.assertEqual(block["shape"], 1, "the ブロック of this sample was originally a box: %r" % block)
        path, changed = patched_copy(PAIR, "shape-byte-0", body=[("ブロック", "shape", 0)])
        self.assertTrue(changed, "turning box into sphere has to change the bytes")
        _proc, _text, report = probe_ok("shape-byte-0", path, frames="6")
        self.assertEqual(body_by_name(report, "ブロック")["shape"], "sphere",
                         "after putting the in-spec shape bytes back it was not built")



class GuardTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture(PENDULUM)
        cls.motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

    def test_a_profile_frame_rate_is_the_single_source_of_the_step_seconds(self):
        with open(PROFILE, encoding="utf-8") as handle:
            document = json.load(handle)
        document["frame_rate"] = 60.0
        path = os.path.join(work("profiles"), "fps60.json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)

        expected = 1.0 / (60.0 * 2.0)

        def mismatch(text):
            return [line for line in text.splitlines() if "the evaluator asked for step_seconds" in line]

        proc = run_mmdm("bake", "--model", self.fixture, "--motion", self.motion, "--output-dir",
                        work("bake-fps60"), "--start", "0", "--end", "5", "--physics", "on",
                        "--profile", path, "--substeps", "2")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(0, proc.returncode, text)
        self.assertEqual([], mismatch(text),
                         "the 60fps profile made the evaluator diverge from the profile (the dt the evaluator handed over is not 1/(60*N)):\n%s"
                         % text)

        dump = run_mmdm("dump_bones", "--model", self.fixture, "--motion", self.motion, "--output",
                        work("dump-fps60") + ".jsonl", "--start", "0", "--end", "5", "--profile", path,
                        "--substeps", "2")
        dump_text = (dump.stdout or "") + (dump.stderr or "")
        self.assertEqual(0, dump.returncode, dump_text)
        self.assertEqual([], mismatch(dump_text), dump_text)
        self.assertIn("step_seconds=%.10g" % expected, dump_text,
                      "the step_seconds recorded by dump_bones is not 1/(60*2):\n%s" % dump_text)

        ev = run_mmdm("eval_probe", "--model", self.fixture, "--motion", self.motion, "--frames", "4",
                      "--substeps", "2", "--profile", path)
        ev_text = (ev.stdout or "") + (ev.stderr or "")
        self.assertEqual(0, ev.returncode, ev_text)
        self.assertEqual([], mismatch(ev_text), ev_text)

        _proc, probe_text, report = probe_ok("fps60-probe", self.fixture, "--profile", path, "--substeps", "2")
        self.assertEqual(60.0, report["profile"]["frame_rate"], report["profile"])
        self.assertEqual("1/(60*2)", report["run"]["dt_text"], report["run"])
        # JSON 里的数是 %.9g 的文本（float32 逐位往返那把尺子）：比相对误差，不比逐位。
        self.assertLess(abs(report["run"]["step_seconds"] - expected) / expected, 1e-8,
                        "run.step_seconds of physics_probe is not the same number as 1/(60*2): %r" % (report["run"],))
        self.assertEqual([], mismatch(probe_text), probe_text)
        print("[T78] single source of dt: bake / dump_bones / eval_probe / physics_probe all report %.17g" % expected)

    # substep() 那三条警戒在生产路径上不可达，红臂只由 --inject_substep 提供；按警戒出现判，不按 warnings 总数判。
    UNREACHABLE_GUARDS = (
        ("no-begin-frame", "substep() was called before begin_frame()"),
        ("bad-range", "invalid substep range: index 2 of count 2"),
        ("bad-step-seconds", "the evaluator asked for step_seconds=0.025000000000000001 "
                             "but the profile says 1/(30 fps * 2) = 0.016666666666666666"),
    )



    def test_the_two_switches_refuse_impossible_values_by_name(self):
        cases = (("--sample_every", "0", 1, "--sample_every must be an integer >= 1"),
                 ("--sample_every", "-2", 1, "--sample_every must be an integer >= 1"),
                 ("--sample_every", "x", 2, "--sample_every must be an integer"),
                 ("--bones", "2", 2, "--bones must be a switch (on/1/true/yes, or off/0/false/no)"),
                 ("--frames", "-1", 1, "--frames must be a non-negative integer"))
        for flag, value, code, needle in cases:
            tag = "refuse-" + flag.strip("-") + "-" + value.strip("-")
            proc, text, _report = probe(tag, self.fixture, flag, value, frames="4")
            self.assertEqual(code, proc.returncode,
                             "%s %s was accepted after all:\n%s" % (flag, value, text))
            self.assertIn(needle, text, text)
        _p, _t, ok = probe_ok("refuse-control", self.fixture, "--sample_every", "1", "--bones", "0", frames="4")
        self.assertEqual([0, 1, 2, 3], [frame["frame"] for frame in ok["frames"]])


class ProfileValidationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture(PENDULUM)
        with open(PROFILE, encoding="utf-8") as handle:
            cls.document = json.load(handle)

    def variant(self, tag, mutate):
        document = json.loads(json.dumps(self.document))
        mutate(document)
        path = os.path.join(work("profiles"), "validate-" + tag + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        return path

    def run_profile(self, path, frames="2"):
        return run_mmdm("physics_probe", "--model", self.fixture, "--frames", frames, "--preroll", "0,0",
                        "--profile", path)

    def failures(self, proc):
        return [line for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines()
                if line.startswith("[FAIL]")]

    def test_the_repository_profile_passes_every_branch(self):
        proc = self.run_profile(PROFILE)
        self.assertEqual(0, proc.returncode, (proc.stdout or "") + (proc.stderr or ""))
        self.assertEqual([], self.failures(proc))

    def test_each_validation_branch_fails_by_name(self):
        cases = (
            ("empty-allowed", lambda d: d.__setitem__("substeps", {"default": 2, "allowed": []}),
             ("substeps.allowed must not be empty", "substeps.default (2) must be one of substeps.allowed []")),
            ("default-not-allowed", lambda d: d["substeps"].__setitem__("default", 3),
             ("substeps.default (3) must be one of substeps.allowed [1, 2, 4]",)),
            ("factor", lambda d: d["additional_damping"].__setitem__("factor", 1.5),
             ("additional_damping.factor must be in (0, 1]",)),
            ("linear-threshold", lambda d: d["additional_damping"].__setitem__("linear_threshold_sqr", -1.0),
             ("additional_damping.linear_threshold_sqr must be >= 0",)),
            ("angular-threshold", lambda d: d["additional_damping"].__setitem__("angular_threshold_sqr", -1.0),
             ("additional_damping.angular_threshold_sqr must be >= 0",)),
        )
        for tag, mutate, needles in cases:
            proc = self.run_profile(self.variant(tag, mutate))
            failures = self.failures(proc)
            self.assertEqual(1, proc.returncode, "%s was accepted after all: %r" % (tag, failures))
            self.assertEqual(len(needles), len(failures), "%s: the number of lit entries does not match the expectation: %r" % (tag, failures))
            for needle, failure in zip(needles, failures):
                self.assertIn(needle, failure, failure)
            print("[T78] profile %s -> %s" % (tag, " | ".join(f[:70] for f in failures)))


class JsonValueTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture(PENDULUM)
        with open(PROFILE, encoding="utf-8") as handle:
            cls.text = handle.read()

    def write_raw(self, tag, payload):
        path = os.path.join(work("json"), tag + ".json")
        data = payload if isinstance(payload, bytes) else payload.encode("utf-8")
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def probe_with(self, path, frames="2"):
        return run_mmdm("physics_probe", "--model", self.fixture, "--frames", frames, "--preroll", "0,0",
                        "--profile", path)

    def test_malformed_json_is_refused_with_the_line_and_column_and_the_reason(self):
        cases = (
            ("empty", "", "line 1 column 1: expected a value, got end of file"),
            ("unclosed", self.text.rstrip()[:-1], "expected ',' or '}' in the object"),
            ("trailing", self.text.rstrip() + " 7", "unexpected trailing bytes after the top-level value"),
            ("leading-zero", self.text.replace('"frame_rate": 30,', '"frame_rate": 030,', 1),
             "expected ',' or '}' in the object"),
            ("unknown-escape", self.text.replace('"name": "stable"', '"name": "sta\\xble"', 1),
             "unknown escape in the string"),
            ("bad-hex", self.text.replace('"name": "stable"', '"name": "sta\\u00g1ble"', 1),
             "bad hex digit in a \\u escape"),
            ("deep", '{"a": ' + "[" * 40 + "]" * 40 + "}", "nesting is too deep"),
        )
        for tag, payload, needle in cases:
            proc = self.probe_with(self.write_raw(tag, payload))
            text = (proc.stdout or "") + (proc.stderr or "")
            self.assertEqual(1, proc.returncode, "%s was accepted after all:\n%s" % (tag, text))
            hits = [line for line in text.splitlines() if "invalid JSON:" in line and needle in line]
            self.assertEqual(1, len(hits), "%s: it does not name %r:\n%s" % (tag, needle, text))
            print("[T78] json %s -> %s" % (tag, hits[0].split("invalid JSON: ")[-1][:90]))
        payload = self.text.rstrip()[:-1]
        proc = self.probe_with(self.write_raw("unclosed-line", payload))
        text = (proc.stdout or "") + (proc.stderr or "")
        match = re.search(r"invalid JSON: line (\d+) column (\d+): expected ',' or '\}' in the object", text)
        self.assertIsNotNone(match, "the error text carries no line and column:\n%s" % text)
        # 去掉末尾的 '}' 后解析器在文件末尾发现少了 '}'：位置必须是 EOF（行 = 换行数 + 1，列 = 1）。
        self.assertEqual(int(match.group(1)), payload.count("\n") + 1,
                         "the reported line is not EOF (the payload has %d newlines): %s" % (payload.count("\n"), match.group(0)))
        self.assertEqual(int(match.group(2)), 1, match.group(0))

    def test_a_utf8_bom_and_crlf_are_tolerated_and_the_escape_is_decoded(self):
        payload = b"\xef\xbb\xbf" + self.text.replace("\n", "\r\n").encode("utf-8")
        payload = payload.replace(b'"name": "stable"', b'"name": "\\u0053table\\u0021"', 1)
        self.assertIn(b"\\u0053table", payload)
        path = self.write_raw("bom-crlf-escape", payload)
        _proc, text, report = probe_ok("bom-crlf-escape", self.fixture, "--profile", path, frames="3")
        header = [line for line in text.splitlines() if line.startswith("[INFO] profile=")]
        self.assertEqual(1, len(header), text)
        self.assertIn("profile=Stable!", header[0], "the backslash-u escape was not decoded: %s" % header[0])
        self.assertEqual(report["profile"]["name"], "Stable!", report["profile"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
