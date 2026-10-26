#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PMX 关节类型字节 0..5 依次映射到 6DOF 弹簧 / 6DOF / P2P / ConeTwist / Slider / Hinge。
削过（票 05）：原来这里钉的是4 条英文句子断言（例如「6DOF without springs」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 07）：删掉的七条是判据自身的元性质（判读列两两可分、两对塌陷靠排序判据分开）、fixture 前置（零宽盒、控制臂胶囊）、与 test_11_rest_vs_pose 重复的 corrupt_rest 红臂，以及一次注入模式的拼写拒绝。重新立元性质的条件：判读列的区分度变成产品读数。
第五刀（清理票 05）：删掉的是散文 needle（形状跳过的成因与后果、mass 那两句、cannot read model / nanoem rejected the file、开关与 profile 校验与七种 JSON 解析器的原话、the evaluator asked for step_seconds 那一行）与死常量 UNREACHABLE_GUARDS / STIFF_ORDER_MARGIN / ANGX_ORDER_RATIO，以及 dt_text 那一整串；STAY/MOVE 由实测绝对值改成同一变体内的相对排序。留下的面：退出码、status、状态枚举、刚体名（排序后比较）、mass、shape、JSON 行列值、step_seconds 的数值。重新立散文面的条件：产品把成因与拒绝理由做成具名的 cause / code 格。"""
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

MOVE_FRAMES = "150"
MOVE_SAMPLE_EVERY = "10"


def rod_move(report):
    rod0 = report["frames"][0]["bodies"][1][0:3]
    return max(math.dist(frame["bodies"][1][0:3], rod0) for frame in report["frames"])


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
                cls.rows[(variant, kind)] = {"report": report, "move": rod_move(report)}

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

    def test_the_type_byte_decides_whether_the_joint_moves(self):
        for variant, classes in EXPECTED_CLASS.items():
            moves = {kind: self.rows[(variant, kind)]["move"] for kind in classes}
            still = sorted(moves[kind] for kind, want in classes.items() if want == "STAY")
            moving = sorted(moves[kind] for kind, want in classes.items() if want == "MOVE")
            self.assertLess(still[-1], moving[0],
                            "%s: a joint that should hold still travelled %r while one that should move travelled "
                            "only %r (per type byte: %r)" % (variant, still[-1], moving[0], moves))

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


CAPSULE_FIXTURE = TILT
CAPSULE_BODY = "棒"


class RigidBodyFenceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(fixture(CAPSULE_FIXTURE))
        _proc, _text, cls.control = probe_ok("fence-control", fixture(CAPSULE_FIXTURE), frames="6")

    def test_bad_shapes_are_skipped_by_name(self):
        cases = (
            ("sphere", {"shape": 0, "size": (0.0, 0.5, 0.5)}),
            ("box-negative", {"shape": 1, "size": (-1.0, 0.5, 0.5)}),
            ("capsule-radius", {"shape": 2, "size": (0.0, 0.5, 0.5)}),
            ("capsule-height", {"shape": 2, "size": (0.1, -0.5, 0.5)}),
        )
        expected_names = sorted(body["name"] for body in self.control["rigid_bodies"] if body["name"] != CAPSULE_BODY)
        for tag, patch in cases:
            path, changed = patched_copy(CAPSULE_FIXTURE, "fence-" + tag,
                                         body=[(CAPSULE_BODY, field, value) for field, value in patch.items()])
            self.assertTrue(changed, "%s: the patch changed no bytes" % tag)
            _proc, _text, report = probe_ok("fence-" + tag, path, frames="6")
            self.assertIsNone(body_by_name(report, CAPSULE_BODY),
                              "%s: the skipped rigid body is still in the report: %r" % (tag, body_names(report)))
            self.assertEqual(expected_names, sorted(body_names(report)),
                             "%s: the set of rigid bodies in the report is wrong (only %s should be missing)" % (tag, CAPSULE_BODY))
            hits = [line for line in report["warnings"] if "'" + CAPSULE_BODY + "'" in line]
            self.assertEqual(1, len(hits), "%s: the skipped body is not named exactly once: %r" % (tag, report["warnings"]))
            print("[T78] bad shape %s: one warning names %s" % (tag, CAPSULE_BODY))

    def test_a_non_positive_mass_is_reported_as_immovable(self):
        for tag, value in (("mass0", 0.0), ("mass-neg", -1.0)):
            path, changed = patched_copy(CAPSULE_FIXTURE, "fence-" + tag, body=[(CAPSULE_BODY, "mass", value)])
            self.assertTrue(changed)
            _proc, _text, report = probe_ok("fence-" + tag, path, frames="6")
            built = body_by_name(report, CAPSULE_BODY)
            self.assertEqual(built["mass"], value, built)
            hits = [line for line in report["warnings"] if "'" + CAPSULE_BODY + "'" in line]
            self.assertEqual(1, len(hits), "%s: the immovable body is not named exactly once: %r" % (tag, report["warnings"]))



class ReaderRefusalTest(unittest.TestCase):

    def test_an_unknown_shape_byte_is_refused_by_the_reader_not_skipped_by_the_engine(self):
        """形状字节 3 在 PMX 范围外 ⇒ 读侧 nanoem 拒绝整份文件，引擎的 default 跳过分支从文件走不到。"""
        path, changed = patched_copy(PAIR, "shape-byte-3", body=[("ブロック", "shape", 3)])
        self.assertTrue(changed)
        proc, text, report = probe("shape-byte-3", path, frames="6")
        self.assertEqual(1, proc.returncode, text)
        self.assertIsNone(report, "a refused file must not produce a report")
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

        def relative_gap(value):
            return abs(value - expected) / expected

        dump = run_mmdm("dump_bones", "--model", self.fixture, "--motion", self.motion, "--output",
                        work("dump-fps60") + ".jsonl", "--start", "0", "--end", "5", "--profile", path,
                        "--substeps", "2")
        dump_text = (dump.stdout or "") + (dump.stderr or "")
        self.assertEqual(0, dump.returncode, dump_text)
        recorded = re.findall(r"step_seconds=(\S+)", dump_text)
        self.assertTrue(recorded, "dump_bones recorded no step_seconds:\n%s" % dump_text)
        for value in recorded:
            self.assertLess(relative_gap(float(value)), 1e-8,
                            "dump_bones recorded step_seconds=%s, which is not 1/(60*2):\n%s" % (value, dump_text))

        _proc, _probe_text, report = probe_ok("fps60-probe", self.fixture, "--profile", path, "--substeps", "2")
        self.assertEqual(60.0, report["profile"]["frame_rate"], report["profile"])
        # JSON 里的数是 %.9g 的文本（float32 逐位往返那把尺子）：比相对误差，不比逐位。
        self.assertLess(relative_gap(report["run"]["step_seconds"]), 1e-8,
                        "run.step_seconds of physics_probe is not the same number as 1/(60*2): %r" % (report["run"],))
        print("[T78] single source of dt: dump_bones and physics_probe both report %.17g" % expected)

    def test_the_two_switches_refuse_impossible_values_by_name(self):
        cases = (("--sample_every", "0", 1),
                 ("--sample_every", "-2", 1),
                 ("--sample_every", "x", 2),
                 ("--bones", "2", 2),
                 ("--frames", "-1", 1))
        for flag, value, code in cases:
            tag = "refuse-" + flag.strip("-") + "-" + value.strip("-")
            proc, text, _report = probe(tag, self.fixture, flag, value, frames="4")
            self.assertEqual(code, proc.returncode,
                             "%s %s was accepted after all:\n%s" % (flag, value, text))
            self.assertIn(flag, text, "the refusal does not name %s:\n%s" % (flag, text))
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
             ("substeps.allowed", "substeps.default")),
            ("default-not-allowed", lambda d: d["substeps"].__setitem__("default", 3),
             ("substeps.default",)),
            ("factor", lambda d: d["additional_damping"].__setitem__("factor", 1.5),
             ("additional_damping.factor",)),
            ("linear-threshold", lambda d: d["additional_damping"].__setitem__("linear_threshold_sqr", -1.0),
             ("additional_damping.linear_threshold_sqr",)),
            ("angular-threshold", lambda d: d["additional_damping"].__setitem__("angular_threshold_sqr", -1.0),
             ("additional_damping.angular_threshold_sqr",)),
        )
        for tag, mutate, fields in cases:
            proc = self.run_profile(self.variant(tag, mutate))
            failures = self.failures(proc)
            self.assertEqual(1, proc.returncode, "%s was accepted after all: %r" % (tag, failures))
            self.assertEqual(len(fields), len(failures), "%s: the number of lit entries does not match the expectation: %r" % (tag, failures))
            for field, failure in zip(fields, failures):
                self.assertIn(field, failure, failure)
            print("[T78] profile %s -> %d lit entr(y/ies): %s" % (tag, len(failures), ", ".join(fields)))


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

    def test_malformed_json_is_refused_with_the_line_and_column(self):
        cases = (
            ("empty", ""),
            ("unclosed", self.text.rstrip()[:-1]),
            ("trailing", self.text.rstrip() + " 7"),
            ("leading-zero", self.text.replace('"frame_rate": 30,', '"frame_rate": 030,', 1)),
            ("unknown-escape", self.text.replace('"name": "stable"', '"name": "sta\\xble"', 1)),
            ("bad-hex", self.text.replace('"name": "stable"', '"name": "sta\\u00g1ble"', 1)),
            ("deep", '{"a": ' + "[" * 40 + "]" * 40 + "}"),
        )
        for tag, payload in cases:
            proc = self.probe_with(self.write_raw(tag, payload))
            text = (proc.stdout or "") + (proc.stderr or "")
            self.assertEqual(1, proc.returncode, "%s was accepted after all:\n%s" % (tag, text))
        payload = self.text.rstrip()[:-1]
        proc = self.probe_with(self.write_raw("unclosed-line", payload))
        text = (proc.stdout or "") + (proc.stderr or "")
        match = re.search(r"line (\d+) column (\d+)", text)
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
