#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PMX 关节类型字节 0..5 依次映射到 6DOF 弹簧 / 6DOF / P2P / ConeTwist / Slider / Hinge。"""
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

    def test_every_grid_cell_is_really_an_input_patch(self):
        unchanged = [cell for cell, changed in self.assert_changed_grid.items() if not changed]
        self.assertEqual([("zero", 2)], sorted(unchanged),
                         "the cells left unpatched are more than (zero, 2): %r" % sorted(unchanged))
        self.assertEqual(30, len(self.assert_changed_grid))

    def test_the_committed_fixture_really_is_one_zero_width_box(self):
        self.assertEqual(len(self.model["joints"]), 1, "the joint count of the sample machine changed")
        for field in ("linear_lower_limit", "linear_upper_limit", "angular_lower_limit", "angular_upper_limit"):
            self.assertEqual(list(self.joint[field]), [0.0, 0.0, 0.0], "the %s of the sample is not all zero" % field)
        self.assertEqual(self.joint["type"], 2, "the type byte of the sample machine is not P2P")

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

    def test_the_class_matrix_matches_the_freedom_table(self):
        observed = {}
        for variant in VARIANTS:
            for kind in range(6):
                cell = self.rows[(variant, kind)]
                observed[(variant, kind)] = cell["class"]
                self.assertNotEqual(cell["class"], "UNDECIDED",
                                    "the displacement %.4f of %s/%d falls inside the undecided band [%g, %g]: this criterion has no resolving power"
                                    % (cell["move"], variant, kind, STAY_BELOW, MOVE_ABOVE))
                self.assertEqual(cell["class"], EXPECTED_CLASS[variant][kind],
                                 "type byte %d under the %s variant: expected %s, measured %s (displacement %.4f)"
                                 % (kind, variant, EXPECTED_CLASS[variant][kind], cell["class"], cell["move"]))
        for kind in range(6):
            print("[T78] the classification vector of type %d is %s; the displacements are %s"
                  % (kind, [observed[(v, kind)] for v in VARIANTS],
                     " ".join("%s=%.4f" % (v, self.rows[(v, kind)]["move"]) for v in VARIANTS)))

    def test_the_two_collapsed_pairs_are_separated_by_their_ordering_criteria(self):
        distance = {kind: self.rows[("stiff", kind)]["distance"] for kind in range(6)}
        self.assertLess(distance[0], distance[1] - STIFF_ORDER_MARGIN,
                        "in the stiff variant the one carrying stiffness is not closer to the joint origin than the one without: %r" % distance)
        move = {kind: self.rows[("angX", kind)]["move"] for kind in range(6)}
        self.assertGreater(move[3], ANGX_ORDER_RATIO * move[5],
                           "in the angX variant the swing displacement is not %g times the twist: %r" % (ANGX_ORDER_RATIO, move))
        print("[T78] ordering criteria: stiff distance to the joint origin %s; angX displacement %s"
              % ({k: round(v, 4) for k, v in distance.items()}, {k: round(v, 4) for k, v in move.items()}))

    def test_the_judged_columns_are_pairwise_distinguishable(self):
        vectors = {}
        distance = {kind: self.rows[("stiff", kind)]["distance"] for kind in range(6)}
        move = {kind: self.rows[("angX", kind)]["move"] for kind in range(6)}
        for kind in range(6):
            classes = tuple(self.rows[(v, kind)]["class"] for v in VARIANTS)
            closer = distance[kind] < distance[1] - STIFF_ORDER_MARGIN
            dominates = move[kind] > ANGX_ORDER_RATIO * move[5]
            vectors[kind] = classes + (closer, dominates)
        pairs = [(a, b) for a in range(6) for b in range(a + 1, 6) if vectors[a] == vectors[b]]
        self.assertEqual([], pairs, "the **judged vectors** of these type bytes are identical => swapping them turns nothing red: %r"
                         % [(a, b, vectors[a]) for a, b in pairs])
        self.assertEqual(4, len({vectors[kind][:5] for kind in range(6)}),
                         "the group count of the classification matrix changed (the two pairs inside the group must be separated by the ordering criterion)")
        print("[T78] the judged vectors differ pairwise: %s" % {k: (vectors[k][:5], vectors[k][5:]) for k in sorted(vectors)})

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

    def test_the_committed_pair_covers_types_one_three_and_four(self):
        by_type = {joint["type_byte"]: joint for joint in self.pair["joints"]}
        self.assertEqual(sorted(by_type), [1, 4], self.pair["joints"])
        self.assertEqual(by_type[1]["mapping"].split(" ")[0], MAPPINGS[1][1])
        self.assertEqual(by_type[4]["mapping"].split(" ")[0], MAPPINGS[4][1])
        cone = self.pair_b["joints"][0]
        self.assertEqual(cone["type_byte"], 3, cone)
        self.assertEqual(cone["mapping"].split(" ")[0], MAPPINGS[3][1])
        for kind in (1, 3, 4):
            report = self.pair if kind != 3 else self.pair_b
            entry = by_type[kind] if kind != 3 else cone
            self.assertTrue(entry["approximate"], entry)
            hits = [line for line in report["warnings"]
                    if "PMX type %d" % kind in line and "(approximate)" in line]
            self.assertEqual(1, len(hits), "the warning for type %d does not name that it is an approximate mapping: %r" % (kind, report["warnings"]))
        self.assertIn("6DOF without springs", by_type[1]["note"], by_type[1])
        for kind, needle, report in ((4, "only the frame's X axis can slide/rotate", self.pair),
                                     (1, "MMD's conventions for this type are not verified", self.pair),
                                     (3, "swing1", self.pair_b)):
            hits = [line for line in report["warnings"]
                    if "PMX type %d" % kind in line and needle in line]
            self.assertEqual(1, len(hits), "the warning for type %d does not name %r: %r" % (kind, needle, report["warnings"]))

    def test_an_unavailable_type_byte_falls_back_to_the_6dof_spring(self):
        path, changed = patched_copy(PAIR, "pair-type6", joint=[("スライダー", "type", 6)])
        self.assertTrue(changed, "the patch did not change a single byte: the input of this criterion is empty")
        _proc, text, report = probe_ok("pair-type6", path, frames="10")
        entry = report["joints"][0]
        self.assertEqual(entry["type_byte"], -1,
                         "a type byte outside the range is normalized to -1 by the reader, yet the report gives %r" % entry)
        self.assertEqual(entry["type"], "unknown", entry)
        self.assertTrue(entry["mapping"].startswith("btGeneric6DofSpringConstraint (fallback)"), entry)
        self.assertTrue(entry["approximate"], entry)
        self.assertIn("falling back to the 6DOF-spring reading", entry["note"], entry)
        hits = any_warning(report, "PMX joint type byte is unavailable")
        self.assertEqual(1, len(hits), report["warnings"])
        self.assertIn("(byte -1", hits[0], hits[0])
        self.assertIn("Consequence:", hits[0], hits[0])
        self.assertTrue(any("type byte" in line and "outside the PMX range" in line for line in text.splitlines()),
                        "the reader does not name that this file's joint type bytes are unusable:\n%s" % text)

    def test_the_reverse_proof_puts_the_byte_back_in_range(self):
        path, _changed = patched_copy(PAIR, "pair-type0", joint=[("スライダー", "type", 0)])
        _proc, _text, report = probe_ok("pair-type0", path, frames="10")
        entry = report["joints"][0]
        self.assertEqual(entry["type_byte"], 0, entry)
        self.assertFalse(entry["mapping"].startswith("btGeneric6DofSpringConstraint (fallback)"), entry)
        self.assertEqual([], any_warning(report, "type byte is unavailable"), report["warnings"])
        with self.assertRaises(AssertionError):
            self.assertEqual(1, len(any_warning(report, "PMX joint type byte is unavailable")))

    def test_a_joint_with_an_invalid_pair_is_skipped_by_name(self):
        for tag, key, value, expected in (("pair-same", "rigid_body_b", 0, "0/0"),
                                          ("pair-none", "rigid_body_a", -1, "-1/1")):
            path, changed = patched_copy(PAIR, tag, joint=[("スライダー", key, value)])
            self.assertTrue(changed, "%s: the patch changed no bytes" % tag)
            _proc, _text, report = probe_ok(tag, path, frames="10")
            entry = report["joints"][0]
            self.assertEqual(entry["note"], "invalid rigid body pair", entry)
            self.assertEqual("", entry["mapping"], entry)
            hits = any_warning(report, "must be two different valid indices")
            self.assertEqual(1, len(hits), report["warnings"])
            self.assertIn(expected, hits[0], hits[0])
            self.assertIn("the joint is skipped", hits[0], hits[0])
            self.assertEqual(2, len(report["rigid_bodies"]), "the rigid body must not be affected by this path")

    def test_a_joint_whose_rigid_body_was_skipped_is_skipped_too(self):
        path, changed = patched_copy(PENDULUM, "pendulum-anchor-skipped", body=[("支点", "size", (0.0, 0.5, 0.5))])
        self.assertTrue(changed, "the patch did not change a single byte")
        _proc, _text, report = probe_ok("pendulum-anchor-skipped", path, frames="6")
        self.assertEqual(["棒"], body_names(report), "a skipped rigid body must not show up in the report")
        entry = report["joints"][0]
        self.assertEqual(entry["note"], "referenced rigid body was skipped (invalid shape)", entry)
        hits = any_warning(report, "one of the referenced rigid bodies was skipped earlier")
        self.assertEqual(1, len(hits), report["warnings"])
        shape_hits = any_warning(report, "sphere radius must be > 0")
        self.assertEqual(1, len(shape_hits), report["warnings"])



CAPSULE_FIXTURE = TILT
CAPSULE_BODY = "棒"


def shape_warning(report, name):
    return [line for line in report["warnings"] if "'" + name + "'" in line and "..." not in line]


class RigidBodyFenceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(fixture(CAPSULE_FIXTURE))
        _proc, _text, cls.control = probe_ok("fence-control", fixture(CAPSULE_FIXTURE), frames="6")

    def test_the_control_fixture_is_a_capsule_and_produces_no_shape_warning(self):
        capsule = [body for body in self.model["rigid_bodies"] if body["name"] == CAPSULE_BODY][0]
        self.assertEqual(capsule["shape"], 2, "the %s of the sample is no longer a capsule: %r" % (CAPSULE_BODY, capsule))
        built = body_by_name(self.control, CAPSULE_BODY)
        self.assertIsNotNone(built, "the capsule rigid body was not built: %r" % body_names(self.control))
        self.assertEqual(built["shape"], "capsule", built)
        self.assertEqual([], [line for line in self.control["warnings"] if "shape:" in line],
                         "a shape warning appeared in the positive control: %r" % self.control["warnings"])
        self.assertEqual(2, len(self.control["rigid_bodies"]), body_names(self.control))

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
            self.assertIn(consequence, hits[0], hits[0])
            print("[T78] bad shape %s: %s" % (tag, hits[0][:170]))

    def test_the_degenerate_box_is_built_and_reported_as_zero_thickness(self):
        path, changed = patched_copy(CAPSULE_FIXTURE, "fence-degenerate",
                                     body=[(CAPSULE_BODY, "shape", 1), (CAPSULE_BODY, "size", (0.5, 0.0, 0.5))])
        self.assertTrue(changed)
        _proc, _text, report = probe_ok("fence-degenerate", path, frames="6")
        built = body_by_name(report, CAPSULE_BODY)
        self.assertIsNotNone(built, "the degenerate box was dropped: %r" % body_names(report))
        self.assertEqual(built["shape"], "box", built)
        hits = any_warning(report, "zero thickness")
        self.assertEqual(1, len(hits), report["warnings"])
        self.assertIn("built as-is", hits[0], hits[0])
        self.assertIn("inertia about that axis is 0", hits[0], hits[0])
        self.assertNotIn("the rigid body is skipped", hits[0], hits[0])

    def test_an_out_of_range_collision_group_is_reported_and_masked(self):
        path, changed = patched_copy(CAPSULE_FIXTURE, "fence-group16", body=[(CAPSULE_BODY, "group", 16)])
        self.assertTrue(changed)
        _proc, _text, report = probe_ok("fence-group16", path, frames="6")
        built = body_by_name(report, CAPSULE_BODY)
        self.assertEqual(built["collision_group"], 16, built)
        hits = any_warning(report, "is outside 0..15")
        self.assertEqual(1, len(hits), report["warnings"])
        self.assertIn("using group 0", hits[0], hits[0])
        self.assertIn("collide with the wrong set of bodies", hits[0], hits[0])

    def test_a_zero_mask_is_reported_as_colliding_with_nothing(self):
        path, changed = patched_copy(CAPSULE_FIXTURE, "fence-mask0", body=[(CAPSULE_BODY, "mask", 0)])
        self.assertTrue(changed)
        _proc, _text, report = probe_ok("fence-mask0", path, frames="6")
        built = body_by_name(report, CAPSULE_BODY)
        self.assertEqual(built["collision_mask"], 0, built)
        hits = any_warning(report, "collision mask is 0")
        self.assertEqual(1, len(hits), report["warnings"])
        self.assertIn("pass through everything", hits[0], hits[0])
        self.assertIn("no contacts are generated for it", hits[0], hits[0])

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

    def test_no_host_bone_is_reported_as_the_normalised_form(self):
        path, changed = patched_copy(CAPSULE_FIXTURE, "fence-nobone", body=[(CAPSULE_BODY, "bone", -1)])
        self.assertTrue(changed)
        _proc, _text, report = probe_ok("fence-nobone", path, frames="6")
        built = body_by_name(report, CAPSULE_BODY)
        self.assertEqual(built["bone"], -1, built)
        hits = any_warning(report, "treated as 'no host bone'")
        self.assertEqual(1, len(hits), report["warnings"])
        self.assertIn("host bone index -1 is out of range", hits[0], hits[0])
        self.assertIn("nowhere to write the physics result back", hits[0], hits[0])
        self.assertEqual([], any_warning(self.control, "no host bone"),
                         "this warning must not appear in the positive control (the host bone exists)")

    def test_the_reverse_proof_of_a_skipped_body_puts_the_value_back(self):
        path, changed = patched_copy(CAPSULE_FIXTURE, "fence-capsule-legal",
                                     body=[(CAPSULE_BODY, "size", (0.1, 0.5, 0.5))])
        self.assertTrue(changed)
        _proc, _text, report = probe_ok("fence-capsule-legal", path, frames="6")
        built = body_by_name(report, CAPSULE_BODY)
        self.assertIsNotNone(built, "after putting the legal radius back the rigid body still was not built")
        self.assertEqual(built["shape"], "capsule", built)
        self.assertEqual([], [line for line in report["warnings"] if "capsule radius" in line],
                         report["warnings"])
        with self.assertRaises(AssertionError):
            self.assertIsNone(body_by_name(report, CAPSULE_BODY), "counter-evidence broken: after putting the legal value back the rigid body disappeared instead")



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

    def test_a_positive_out_of_range_host_bone_arrives_normalised_to_minus_one(self):
        """PMX 的 -1 表示无宿主骨；正数越界会被读侧 nanoem 归一到 -1，引擎那条正数越界分支从文件走不到。"""
        index_size = fb.pmx(fb.read_bytes(fixture(PAIR)))["widths"]["bone_index_size"]
        self.assertEqual(1, index_size, "the bone index width of collision-pair.pmx changed: %d" % index_size)
        path, changed = patched_copy(PAIR, "bone-99", body=[("ブロック", "bone", 99)])
        self.assertTrue(changed)
        _proc, _text, report = probe_ok("bone-99", path, frames="6")
        built = body_by_name(report, "ブロック")
        self.assertEqual(built["bone"], -1, "the out-of-range bone index was not normalized to -1: %r" % built)
        hits = any_warning(report, "treated as 'no host bone'")
        self.assertEqual(1, len(hits), report["warnings"])
        self.assertIn("host bone index -1 is out of range", hits[0], hits[0])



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

    def test_the_three_unreachable_guards_are_silent_on_every_production_path(self):
        _proc, text, report = probe_ok("inject-none", self.fixture, "--inject_substep", "none", frames="6")
        for mode, needle in self.UNREACHABLE_GUARDS:
            self.assertNotIn(needle, text, "without injection the warning %s appeared:\n%s" % (mode, text))
        self.assertNotIn("deliberately illegal substep context", text, text)
        self.assertEqual([], [line for line in report["warnings"]
                              if "substep" in line or "step_seconds" in line or "begin_frame" in line],
                         report["warnings"])

    def test_each_unreachable_guard_has_a_red_arm_through_the_injection_seam(self):
        _proc, _text, control = probe_ok("inject-none-keys", self.fixture, "--inject_substep", "none",
                                         frames="6")
        for mode, needle in self.UNREACHABLE_GUARDS:
            proc, text, report = probe_ok("inject-" + mode, self.fixture, "--inject_substep", mode, frames="6")
            self.assertEqual(0, proc.returncode, text)
            # 警戒行以 [WARN] + 原文开头；缝自己那一行只是引用期望的原文，不算命中。
            hits = [line for line in text.splitlines() if line.startswith("[WARN] " + needle)]
            self.assertEqual(1, len(hits), "%s: it does not name that warning (%r):\n%s" % (mode, needle, text))
            self.assertTrue(any(line.startswith("[WARN] --inject_substep " + mode) for line in text.splitlines()),
                            "the seam does not name what was injected this time:\n%s" % text)
            self.assertEqual(sorted(control.keys() - {"_stdout"}), sorted(report.keys() - {"_stdout"}),
                             "%s: the injection changed the JSON key set of --output" % mode)
            ledger = lambda run: {k: v for k, v in run["run"].items() if k != "stepper_steps"}
            self.assertEqual(ledger(control), ledger(report),
                             "%s: the injection changed that run's bookkeeping" % mode)
            print("[T78] injection %s -> %s" % (mode, hits[0][:150]))

    def test_a_misspelled_injection_mode_is_refused_by_name(self):
        proc, text, _report = probe("inject-bogus", self.fixture, "--inject_substep", "bogus", frames="4")
        self.assertEqual(1, proc.returncode, text)
        self.assertIn("--inject_substep 'bogus' is not one of: none | no-begin-frame | bad-range | "
                      "bad-step-seconds", text, text)



    def test_the_corrupt_rest_red_path_of_this_probe_fails_by_name(self):
        _control_proc, control_text, control = probe_ok("rest-control", self.fixture, "--corrupt_rest", "0",
                                                        frames="6")
        self.assertEqual(control["rest"]["corrupt_rest"], False, control["rest"])
        self.assertEqual(control["rest"]["snapshot_changed"], 0, control["rest"])
        self.assertEqual(control["rest"]["file_changed"], 0, control["rest"])
        self.assertTrue(any(line.startswith("[OK] rest data unchanged") for line in control_text.splitlines()),
                        control_text)

        proc, text, report = probe("rest-corrupt", self.fixture, "--corrupt_rest", "1", frames="6")
        self.assertEqual(1, proc.returncode, "corrupt_rest 1 was not red after all:\n%s" % text)
        self.assertEqual(3, report["rest"]["snapshot_changed"], report["rest"])
        self.assertEqual(3, report["rest"]["file_changed"], report["rest"])
        hits = [line for line in text.splitlines() if line.startswith("[FAIL] rest data unchanged")]
        self.assertEqual(1, len(hits), text)
        self.assertIn("deliberately corrupted: this MUST fail", hits[0], hits[0])
        self.assertIn("changed_vs_snapshot=3", hits[0], hits[0])
        self.assertTrue(any("were deliberately bumped by +1" in line for line in text.splitlines()), text)
        print("[T78] corrupt_rest red path: %s" % hits[0][:180])

    def test_the_sample_window_and_the_bones_switch_have_the_documented_shape(self):
        frames, every = 10, 3
        _p, _t, sampled = probe_ok("shape-every3", self.fixture, "--sample_every", str(every),
                                   "--bones", "0", frames=str(frames))
        expected = [index for index in range(frames) if index % every == 0 or index == frames - 1]
        self.assertEqual([frame["frame"] for frame in sampled["frames"]], expected,
                         "the set of sampled frames is not the rule stated in the output: %r" % [f["frame"] for f in sampled["frames"]])
        self.assertEqual(len(expected), 4, "the premise of this case (4 sample frames) changed")
        self.assertEqual({0}, {len(frame["bones"]) for frame in sampled["frames"]}, "--bones 0 still wrote bones")
        self.assertEqual({2}, {len(frame["bodies"]) for frame in sampled["frames"]})
        self.assertEqual(sampled["run"]["frames"], frames)
        self.assertEqual(sampled["run"]["steps"], frames * sampled["run"]["substeps"],
                         "steps must be exactly frames x N (the output has no skip column)")

        _p, _t, with_bones = probe_ok("shape-bones1", self.fixture, "--sample_every", str(every),
                                      "--bones", "1", frames=str(frames))
        model = pmx_limits.read(self.fixture)
        self.assertEqual({len(model["bones"])}, {len(frame["bones"]) for frame in with_bones["frames"]},
                         "the bone count of --bones 1 is not the bone count of the model")

        _p, _t, every1 = probe_ok("shape-every1", self.fixture, frames=str(frames))
        self.assertEqual(list(range(frames)), [frame["frame"] for frame in every1["frames"]],
                         "without --sample_every it must be every frame")
        print("[T78] sampled frames %s; bone count with --bones 0 is %s, with --bones 1 is %s"
              % ([f["frame"] for f in sampled["frames"]], sorted({len(f["bones"]) for f in sampled["frames"]}),
                 sorted({len(f["bones"]) for f in with_bones["frames"]})))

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

    def test_the_red_arm_is_that_branch_and_not_the_loader(self):
        legal = self.variant("factor-legal", lambda d: d["additional_damping"].__setitem__("factor", 1.0))
        proc = self.run_profile(legal)
        self.assertEqual(0, proc.returncode, (proc.stdout or "") + (proc.stderr or ""))
        self.assertEqual([], self.failures(proc))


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

    def test_the_kind_name_table_is_used_in_the_type_errors(self):
        cases = (("erp", True, '"erp": true', "expected a number, got bool"),
                 ("erp", None, '"erp": null', "expected a number, got null"),
                 ("erp", [1], '"erp": [1]', "expected a number, got array"),
                 ("gravity", "up", '"gravity": "up"', "expected an array of 3 numbers, got string"),
                 ("substeps", 1, '"substeps": 1', "expected an object, got number"))
        for key, value, _raw, needle in cases:
            document = json.loads(self.text)
            document[key] = value
            path = self.write_raw("kind-" + key + "-" + str(value).replace(" ", "")[:6], json.dumps(document))
            proc = self.probe_with(path)
            text = (proc.stdout or "") + (proc.stderr or "")
            hits = [line for line in text.splitlines() if needle in line]
            self.assertEqual(1, len(hits), "%s=%r: it does not name %r:\n%s" % (key, value, needle, text))

    def test_a_duplicate_key_keeps_the_first_occurrence(self):
        """那份 JSON 解析器保序、find() 返回第一个 ⇒ 重复键取第一个。"""
        payload = self.text.replace('"frame_rate": 30,', '"frame_rate": 60,\n  "frame_rate": 30,', 1)
        self.assertNotEqual(payload, self.text, "the substitution did not hit the frame_rate line")
        path = self.write_raw("duplicate-frame-rate", payload)
        _proc, text, report = probe_ok("duplicate-first", self.fixture, "--profile", path, "--substeps", "2")
        self.assertEqual(60.0, report["profile"]["frame_rate"],
                         "the duplicate key did not fall into the profile with the first one winning:\n%s" % text)
        self.assertEqual("1/(60*2)", report["run"]["dt_text"], report["run"])
        self.assertLess(abs(report["run"]["step_seconds"] * 60.0 * 2.0 - 1.0), 1e-8, report["run"])

        flipped = payload.replace('"frame_rate": 60,\n  "frame_rate": 30,',
                                  '"frame_rate": 30,\n  "frame_rate": 60,', 1)
        self.assertNotEqual(flipped, payload, "the counter-evidence did not reach the byte order")
        _proc2, text2, report2 = probe_ok("duplicate-flipped", self.fixture,
                                          "--profile", self.write_raw("duplicate-flipped", flipped),
                                          "--substeps", "2")
        self.assertEqual(30.0, report2["profile"]["frame_rate"],
                         "counter-proof: after putting 30 after the first one, 60 is still in effect (meaning the last one is taken):\n%s" % text2)
        self.assertEqual("1/(30*2)", report2["run"]["dt_text"], report2["run"])
        self.assertLess(abs(report2["run"]["step_seconds"] * 30.0 * 2.0 - 1.0), 1e-8, report2["run"])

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

    def test_an_unknown_key_is_reported_in_file_order(self):
        payload = self.text.replace('"name": "stable"',
                                    '"name": "stable",\n  "zz_first": 1,\n  "zz_second": 2', 1)
        self.assertNotEqual(payload, self.text)
        _proc, text, _report = probe_ok("unknown-keys", self.fixture, "--profile",
                                        self.write_raw("unknown-keys", payload), frames="2")
        hits = [line for line in text.splitlines() if "is not a known profile field and is ignored" in line]
        self.assertEqual(2, len(hits), text)
        self.assertIn("zz_first", hits[0], hits[0])
        self.assertIn("zz_second", hits[1], hits[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
