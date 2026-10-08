#!/usr/bin/env python3
import json
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t40-ik-derive-fold")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")

IK_BONE = "左足ＩＫ"
END_BONE = "左足首"
MOVED = "0.0631080866,-0.152944013,0.154983431"
EDITED_FRAME = 20

IK_RECORDS = [(0, False), (15, True), (30, False)]


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def sha256(path):
    return hashing.sha256_bytes(read_bytes(path))


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def parse_vmd_ik_records(path):
    data = read_bytes(path)
    assert data[0:20] == b"Vocaloid Motion Data", "not a VMD: %r" % data[0:20]
    offset = 50
    bone_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + bone_count * 111
    morph_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + morph_count * 23
    camera_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + camera_count * 61
    light_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + light_count * 28
    shadow_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + shadow_count * 6
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    records = []
    for _ in range(ik_count):
        frame, visible, states = struct.unpack_from("<IBi", data, offset)
        offset += 9
        entries = {}
        for _ in range(states):
            name = data[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            entries[name] = data[offset + 20] != 0
            offset += 21
        records.append({"frame": frame, "visible": visible, "entries": entries})
    return records


def ik_enabled_at(records, bone, frame):
    chosen = None
    for record in records:
        if record["frame"] <= frame:
            chosen = record
        elif chosen is None:
            chosen = record
            break
    if chosen is None:
        return True
    return chosen["entries"].get(bone, True)


def load_dump(path):
    frames = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            entry = json.loads(line)
            m = entry["m"]
            frames.setdefault(entry["frame"], {})[entry["idx"]] = (entry["bone"], (m[3], m[7], m[11]), m)
    return frames


def distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def selfcheck_lines(text):
    return [line for line in text.splitlines() if "collapse.selfcheck" in line]


class DerivedFoldMatchesEvaluatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = os.path.join(WORK, "leg")
        os.makedirs(cls.dir, exist_ok=True)
        cls.graph = os.path.join(cls.dir, "derived.ikgraph")
        cls.control = os.path.join(cls.dir, "control.vmd")
        cls.edited = os.path.join(cls.dir, "edited.vmd")
        cls.product = os.path.join(cls.dir, "product.vmd")
        cls.nolim_graph = os.path.join(cls.dir, "nolim.ikgraph")
        cls.nolim_product = os.path.join(cls.dir, "nolim_product.vmd")

        derive = run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", cls.graph)
        assert derive.returncode == 0, derive.stdout + derive.stderr

        cls.control_log = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", LEG_MOTION,
                                  "--bindings", cls.graph, "--output", cls.control)
        assert cls.control_log.returncode == 0, cls.control_log.stdout + cls.control_log.stderr

        edit = run_mmdm("motion_set_key", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--bone", IK_BONE,
                        "--frame", str(EDITED_FRAME), "--translation", MOVED, "--output", cls.edited)
        assert edit.returncode == 0, edit.stdout + edit.stderr
        mark = run_mmdm("ik_takeover", "--model", LEG_MODEL, "--motion", cls.edited, "--bindings", cls.graph,
                        "--frame", str(EDITED_FRAME))
        assert mark.returncode == 0, mark.stdout + mark.stderr
        cls.mark_log = mark
        cls.fold_log = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", cls.edited, "--bindings", cls.graph,
                               "--output", cls.product)

        cls.dumps = {}
        for tag, motion in (("source", LEG_MOTION), ("session", cls.edited), ("product", cls.product)):
            path = os.path.join(cls.dir, tag + ".json")
            cls.dumps[tag] = path
            if tag == "product" and cls.fold_log.returncode != 0:
                continue
            dump = run_mmdm("dump_bones", "--model", LEG_MODEL, "--motion", motion, "--start", "0", "--end", "30",
                            "--output", path)
            assert dump.returncode == 0, dump.stdout + dump.stderr

        text = open(cls.graph, encoding="utf-8").read().replace("limit=on", "limit=off")
        open(cls.nolim_graph, "w", encoding="utf-8", newline="").write(text)
        cls.nolim_log = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", cls.edited,
                                 "--bindings", cls.nolim_graph, "--output", cls.nolim_product)
        cls.nolim_dump = os.path.join(cls.dir, "nolim.json")
        if cls.nolim_log.returncode == 0:
            dump = run_mmdm("dump_bones", "--model", LEG_MODEL, "--motion", cls.nolim_product, "--start", "0",
                            "--end", "30", "--output", cls.nolim_dump)
            assert dump.returncode == 0, dump.stdout + dump.stderr

    def test_the_graph_alone_does_not_change_the_deliverable(self):
        self.assertEqual(read_bytes(self.control), read_bytes(LEG_MOTION),
                         "the derived graph changed the deliverable while there was no taken-over frame (ADR-0011: the non-existence of the graph does not change the product)")
        self.assertIn("collapse.takeover: frames=0", self.control_log.stdout)

    def test_the_derived_graph_folds_into_a_product(self):
        text = self.fold_log.stdout + self.fold_log.stderr
        print(text, end="")
        self.assertEqual(self.fold_log.returncode, 0,
                         "the derived constraints fold into no product on single-leg-ik (producing a product is one of the main criteria here): %s" % text)
        self.assertTrue(os.path.exists(self.product), "the fold left no product behind: %s" % self.product)
        self.assertTrue(selfcheck_lines(text), "the log holds no collapse.selfcheck (did the self check not run?): %s" % text)

    def test_the_product_reaches_the_goal_within_the_chain_floor(self):
        records = parse_vmd_ik_records(LEG_MOTION)
        self.assertEqual([(r["frame"], ik_enabled_at(records, IK_BONE, r["frame"])) for r in records], IK_RECORDS,
                         "the IK record frames of this motion changed: the premise of the floor (on which frames IK is on) no longer holds")
        session = load_dump(self.dumps["session"])
        product = load_dump(self.dumps["product"])
        bones = {entry[0]: idx for idx, entry in session[EDITED_FRAME].items()}
        end_idx, ik_idx = bones[END_BONE], bones[IK_BONE]

        ik_on = [frame for frame in sorted(session) if ik_enabled_at(records, IK_BONE, frame)]
        self.assertTrue(ik_on, "this IK is not on for a single frame in this motion: there is no floor to speak of")
        floor = max(distance(session[f][end_idx][1], session[f][ik_idx][1]) for f in ik_on)
        product_reach = distance(product[EDITED_FRAME][end_idx][1], product[EDITED_FRAME][ik_idx][1])
        session_reach = distance(session[EDITED_FRAME][end_idx][1], session[EDITED_FRAME][ik_idx][1])
        print("chain floor (session |end-IK| worst over IK-on frames %s) = %.9e" % (ik_on, floor))
        print("product |end-IK| @f%d = %.9e ; session |end-IK| @f%d = %.9e"
              % (EDITED_FRAME, product_reach, EDITED_FRAME, session_reach))
        self.assertLessEqual(product_reach, floor,
                             "the product reaches the goal by %.9e, over the measured floor of %.9e for this chain (the IK the model ships with does not reach that accurately either)"
                             % (product_reach, floor))
        self.assertLessEqual(product_reach, session_reach,
                             "the product is worse than the session: product %.9e > session %.9e" % (product_reach, session_reach))

    def test_the_product_reproduces_the_pose_the_evaluator_shows(self):
        session = load_dump(self.dumps["session"])
        product = load_dump(self.dumps["product"])
        source = load_dump(self.dumps["source"])
        records = parse_vmd_ik_records(LEG_MOTION)
        ik_on = [f for f in sorted(session) if ik_enabled_at(records, IK_BONE, f)]
        bones = {entry[0]: idx for idx, entry in session[EDITED_FRAME].items()}
        end_idx, ik_idx = bones[END_BONE], bones[IK_BONE]
        floor = max(distance(session[f][end_idx][1], session[f][ik_idx][1]) for f in ik_on)

        def worst(a, b, frames=None):
            best = (0.0, None, None)
            for frame in (frames if frames is not None else sorted(a)):
                for idx in a[frame]:
                    if idx not in b.get(frame, {}):
                        continue
                    d = distance(a[frame][idx][1], b[frame][idx][1])
                    if d > best[0]:
                        best = (d, frame, a[frame][idx][0])
            return best

        fold_delta, fold_frame, fold_bone = worst(product, session)
        edit_delta, edit_frame, edit_bone = worst(session, source, [EDITED_FRAME])
        print("worst |product - session| = %.9e @f%s (%s)" % (fold_delta, fold_frame, fold_bone))
        print("worst |session - source| @f%d = %.9e (%s)  [the edit is real]" % (EDITED_FRAME, edit_delta, edit_bone))
        self.assertLessEqual(fold_delta, floor,
                             "the pose difference between the product and the session is %.9e, over the measured floor of %.9e for this chain (worst at %s @f%s)"
                             % (fold_delta, floor, fold_bone, fold_frame))
        self.assertGreater(edit_delta, 0.0, "this edit did not change the pose of the session (the comparison is empty)")
        self.assertLess(fold_delta, edit_delta,
                        "the product is further from the session than from the source file: |prod-session|=%.9e is not smaller than |session-source|=%.9e"
                        % (fold_delta, edit_delta))

    def test_the_product_switches_the_models_ik_off_over_the_whole_motion(self):
        records = parse_vmd_ik_records(self.product)
        self.assertTrue(records, "there is not one IK record in the product: the consumer will solve with the state of the source motion")
        for record in records:
            for name, enabled in record["entries"].items():
                self.assertFalse(enabled, "at frame %d the product leaves %s switched on (the consumer would override the FK keys we wrote)"
                                 % (record["frame"], name))

    def test_the_pmx_limit_box_is_derived_and_its_effect_is_measured(self):
        self.assertEqual(self.nolim_log.returncode, 0, self.nolim_log.stdout + self.nolim_log.stderr)
        with_limits = load_dump(self.dumps["product"])
        without_limits = load_dump(self.nolim_dump)
        worst = (0.0, None, None)
        elements = 0
        for frame in with_limits:
            for idx in with_limits[frame]:
                a, b = with_limits[frame][idx][2], without_limits[frame][idx][2]
                for k in range(16):
                    if a[k] != b[k]:
                        elements += 1
                        if abs(a[k] - b[k]) > worst[0]:
                            worst = (abs(a[k] - b[k]), frame, "%s[%d]" % (with_limits[frame][idx][0], k))
        print("limit box effect: %d matrix elements differ, worst |with - without| = %.9e @f%s (%s)"
              % (elements, worst[0], worst[1], worst[2]))
        records = parse_vmd_ik_records(LEG_MOTION)
        session = load_dump(self.dumps["session"])
        ik_on = [f for f in sorted(session) if ik_enabled_at(records, IK_BONE, f)]
        marker = {entry[0]: idx for idx, entry in session[EDITED_FRAME].items()}
        floor = max(distance(session[f][marker[END_BONE]][1], session[f][marker[IK_BONE]][1]) for f in ik_on)
        print("limit box effect: worst |with - without| = %.9e @f%s (%s)" % (worst[0], worst[1], worst[2]))
        print("bytes: with=%d without=%d  sha(with)=%s  sha(without)=%s"
              % (os.path.getsize(self.product), os.path.getsize(self.nolim_product), sha256(self.product),
                 sha256(self.nolim_product)))
        self.assertLessEqual(worst[0], floor,
                             "the product changed by %.9e after the PMX limit box was turned off (over the measured floor of %.9e for this chain): "
                             "that means the box **changes the pose**, so the derivation has to carry it over unchanged" % (worst[0], floor))


class MikuIntersectingConstraintsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.miku = gt.require_miku()
        cls.dir = os.path.join(WORK, "miku")
        os.makedirs(cls.dir, exist_ok=True)
        cls.derived = os.path.join(cls.dir, "derived.ikgraph")
        cls.legonly = os.path.join(cls.dir, "legonly.ikgraph")
        cls.derived_marked = os.path.join(cls.dir, "derived-marked.ikgraph")
        derive = run_mmdm("ik_graph_from_model", "--model", cls.miku, "--bindings", cls.derived)
        assert derive.returncode == 0, derive.stdout + derive.stderr
        shutil.copyfile(cls.derived, cls.derived_marked)
        legonly = run_mmdm("fk_to_ik", "--model", cls.miku, "--motion", LEG_MOTION, "--chain", "左足,左ひざ",
                           "--end", END_BONE, "--goal_bone", IK_BONE, "--bindings", cls.legonly)
        assert legonly.returncode == 0, legonly.stdout + legonly.stderr
        for graph in (cls.derived_marked, cls.legonly):
            mark = run_mmdm("ik_takeover", "--model", cls.miku, "--bindings", graph, "--frame", "0")
            assert mark.returncode == 0, mark.stdout + mark.stderr
        cls.legonly_fold = run_mmdm("collapse", "--model", cls.miku, "--motion", LEG_MOTION,
                                   "--bindings", cls.legonly, "--output", os.path.join(cls.dir, "legonly.vmd"))
        cls.derived_fold = run_mmdm("collapse", "--model", cls.miku, "--motion", LEG_MOTION,
                                   "--bindings", cls.derived_marked, "--output", os.path.join(cls.dir, "derived.vmd"))

    def test_a_graph_missing_an_intersecting_ik_is_refused_by_name(self):
        text = self.legonly_fold.stdout + self.legonly_fold.stderr
        print(text, end="")
        self.assertNotEqual(self.legonly_fold.returncode, 0,
                            "a graph that only carries 左足ＩＫ folded into a product after all (the fold-boundary guard did not stop it): %s" % text)
        self.assertIn("collapse.fold_boundary", text, "the refusal did not come from the fold-boundary guard: %s" % text)
        self.assertIn("左つま先ＩＫ", text, "the boundary guard did not name the missing intersecting IK: %s" % text)
        self.assertIn("左足首", text, "the boundary guard did not name the off-chain bone that was retargeted: %s" % text)

    def test_the_derived_graph_carries_every_intersecting_constraint(self):
        text = self.derived_fold.stdout + self.derived_fold.stderr
        values = {}
        for line in open(self.derived_marked, encoding="utf-8").read().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
        self.assertEqual(values["constraint.count"], "10", "the derived graph does not have 10 constraints")
        self.assertEqual(values["takeover.count"], "1", "the number of taken-over frames is not 1")
        self.assertEqual(values["takeover.0.frame"], "0", "frame 0 is the one taken over (the one this test marks)")
        self.assertNotIn("collapse.fold_boundary", text,
                         "the derived graph (10 constraints) was stopped by the boundary guard too: that means the derivation left out an intersecting constraint - %s" % text)
        print("miku derived-graph fold rc=%d" % self.derived_fold.returncode)
        print("\n".join(selfcheck_lines(text)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
