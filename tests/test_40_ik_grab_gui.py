#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import math
import os
import shutil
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

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
import ground_truth as gt  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t40-grab-gui")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")

IK_BONE = "左足ＩＫ"
IK_BONE_INDEX = 5
ON_FRAME = 20
OFF_FRAME = 12

INJECTIONS = ("MMDM_TAKEOVER_BYPASS", "MMDM_GIZMO_FLIP_AXIS", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_GIZMO_HIT_NEAREST", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_VIEWPORT_CORRUPT_VERTEX")

DERIVED = os.path.join(TMP, "derived.ikgraph")
DERIVED_MIKU = os.path.join(TMP, "derived-miku.ikgraph")


def run_cli(*argv, timeout=900):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the standalone producer %s is missing; build it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_gui(*argv, env=None, timeout=900):
    environment = gui_environment()
    base = dict(os.environ)
    base["PATH"] = environment.qt_bin + os.pathsep + base.get("PATH", "")
    base["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        base.pop(name, None)
    for name, value in (env or {}).items():
        base[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=base)


def gizmo_dump(name, ops, extra=(), env=None, model=LEG_PMX, motion=LEG_VMD, frame=ON_FRAME,
               viewport="1280x800"):
    path = os.path.join(TMP, name)
    argv = ["gizmo_dump", "--output", path, "--model", model, "--viewport-size", viewport,
            "--frame", str(frame)]
    if motion:
        argv += ["--motion", motion]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_gui(*argv, env=env)
    if proc.returncode == 0 and not os.path.isfile(path):
        raise AssertionError("gizmo_dump reported success but wrote nothing to %s:\n%s" % (path, text_of(proc)))
    payload = None
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    return proc, payload


def digest_text(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def world_position(matrix_text):
    value = [float(piece) for piece in matrix_text.split(",")]
    return (value[3], value[7], value[11])

def parse_ik_graph_text(text):
    frames = []
    count = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("takeover.count="):
            count = int(line.split("=", 1)[1])
        elif line.startswith("takeover.") and ".frame=" in line:
            frames.append(int(line.rsplit("=", 1)[1]))
    if count is None:
        raise AssertionError("the graph text handed over by the session carries no takeover.count= (did the format change?)")
    if count != len(frames):
        raise AssertionError("takeover.count=%d but %d entries were counted (did the format change?)" % (count, len(frames)))
    return sorted(frames)


def hit_pixels_around(pivot, radii=(30.0, 45.0)):
    out = []
    for radius in radii:
        for angle in range(0, 360, 45):
            out.append((round(pivot[0] + radius * math.cos(math.radians(angle)), 1),
                        round(pivot[1] + radius * math.sin(math.radians(angle)), 1)))
    return out


def find_handle_pixel(label, mode, wanted, frame=ON_FRAME):
    probe, dump = gizmo_dump("pixel-probe-%s.json" % label,
                             ["select:%d" % IK_BONE_INDEX, "hit:%s:8,8" % mode], frame=frame)
    if probe.returncode != 0:
        raise AssertionError("the pixel probe does not run:\n%s" % digest_text(probe))
    pivot = dump["results"][1]["handle_hit"]["pivot_screen"]
    ops = ["select:%d" % IK_BONE_INDEX, "hit:%s:8,8" % mode]
    for px, py in hit_pixels_around(pivot):
        ops.append("hit:%s:%.1f,%.1f" % (mode, px, py))
    probe, dump = gizmo_dump("pixel-probe2-%s.json" % label, ops, frame=frame)
    if probe.returncode != 0:
        raise AssertionError("the pixel probe does not run:\n%s" % digest_text(probe))
    for index, result in enumerate(dump["results"]):
        hit = result.get("handle_hit") or {}
        if index >= 2 and hit.get("hit") and hit.get("handle") == wanted:
            return (result["px"], result["py"]), pivot
    raise AssertionError("no pixel matching %s was found under this session camera (16 were tried)" % wanted)


def setUpModule():
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the standalone producer %s is missing; build it with: mise run build" % CLI)
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)
    derive = run_cli("ik_graph_from_model", "--model", LEG_PMX, "--bindings", DERIVED)
    if derive.returncode != 0:
        raise AssertionError("ik_graph_from_model failed (the standalone producer cannot derive a graph): %s" % digest_text(derive))
    if parse_ik_graph_text(read_bytes(DERIVED).decode("utf-8")) != []:
        raise AssertionError("a freshly derived graph must not carry takeover frames")


class IkGrabChannelGuiTest(unittest.TestCase):
    def test_session_holds_the_graph_and_the_digest_slot_is_a_real_sha(self):
        without, dump_without = gizmo_dump("no-graph.json", ["select:%d" % IK_BONE_INDEX])
        self.assertEqual(without.returncode, 0, digest_text(without))
        self.assertEqual(dump_without["edit_graph"], "graph=absent", "with no graph the **named** value must be written")
        self.assertEqual(dump_without["ik_graph_text_sha256"], "")

        out_graph = os.path.join(TMP, "echo.ikgraph")
        proc, dump = gizmo_dump("with-graph.json", ["select:%d" % IK_BONE_INDEX],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        derived_sha = sha256_file(DERIVED)
        self.assertEqual(dump["edit_graph"], "graph=" + derived_sha,
                         "the graph cell of the summary must be the **sha256 of the real graph** (of the text the single serializer writes)")
        self.assertEqual(dump["ik_graph_text_sha256"], derived_sha)
        self.assertEqual(dump["ik_graph_constraints"], 1)
        self.assertEqual(dump["ik_graph_taken_over"], 0)
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "the graph the session handed over is not the derived graph byte for byte")
        self.assertNotEqual(dump["edit_before_sha256"], dump_without["edit_before_sha256"],
                            "the summary is the same with and without a graph => the graph cell is not part of it")
        print("[t40-gui] summary (2): with a graph edit_digest()=%s (%s); without a graph=%s (%s)"
              % (dump["edit_before_sha256"], dump["edit_graph"][:23],
                 dump_without["edit_before_sha256"], dump_without["edit_graph"]))


    def test_J1_grab_translate_handle_takes_the_frame_over(self):
        (px, py), _ = find_handle_pixel("leg", "translate", "translate_x")
        out_graph = os.path.join(TMP, "grab20.ikgraph")
        proc, dump = gizmo_dump("grab20.json",
                                ["select:%d" % IK_BONE_INDEX,
                                 "grab:translate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (px, py, px + 20, py)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        result = dump["results"][1]
        self.assertTrue(result["ok"], result.get("error"))
        self.assertTrue(result["takeover_considered"], "this grab was not treated as a takeover (the bone is an IK bone)")
        self.assertEqual(result["takeover_chain"], IK_BONE)
        self.assertTrue(result["takeover_attempted"], "the 'write one marker' step was never run through the operator")
        self.assertTrue(result["takeover"]["ok"], result["takeover"]["problem"])
        self.assertEqual(result["takeover"]["operator"], "ik_takeover")

        before = world_position(result["bone_world_before"])
        after = world_position(result["bone_world_after"])
        axis = [float(piece) for piece in result["drag"]["axis_vector"]]
        along = sum((after[i] - before[i]) * axis[i] for i in range(3))
        amount = float(result["amount"])
        self.assertGreater(abs(amount), 1e-6, "this drag moved nothing (amount ~= 0) => the criterion is vacuous")
        self.assertLess(abs(along - amount), 1e-3 * max(1.0, abs(amount)),
                        "the bone world matrix displacement along the handle axis %.9g disagrees with amount %.9g (the contract does not hold)" % (along, amount))
        self.assertTrue(result["pose_changed"], "the pose fingerprint did not change => the edit is not visible")
        self.assertTrue(result["upload_changed"], "the uploaded bytes did not change => the picture did not follow")

        self.assertNotEqual(result["graph_sha_before"], result["graph_sha_after"], "the sha of the graph text did not change")
        self.assertEqual(result["graph_sha_before"], sha256_file(DERIVED))
        self.assertEqual(dump["ik_graph_taken_over"], 1)
        self.assertEqual(parse_ik_graph_text(read_bytes(out_graph).decode("utf-8")), [ON_FRAME])

        cli_marked = os.path.join(TMP, "grab20-cli.ikgraph")
        shutil.copyfile(DERIVED, cli_marked)
        mark = run_cli("ik_takeover", "--model", LEG_PMX, "--bindings", cli_marked, "--frame", str(ON_FRAME))
        self.assertEqual(mark.returncode, 0, digest_text(mark))
        self.assertEqual(read_bytes(out_graph), read_bytes(cli_marked), "the graph the session wrote != the graph the CLI wrote (byte for byte)")
        print("[t40-gui] J1: amount=%.9g vs along-axis displacement=%.9g (diff %.3g); graph %s -> %s; artifact %d bytes sha256=%s"
              % (amount, along, abs(along - amount), result["graph_sha_before"][:12],
                 result["graph_sha_after"][:12], os.path.getsize(out_graph), sha256_file(out_graph)[:16]))

    def test_J1_failure_path_flip_axis_makes_the_gesture_fail(self):
        (px, py), _ = find_handle_pixel("leg", "translate", "translate_x")
        ops = ["select:%d" % IK_BONE_INDEX,
               "grab:translate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (px, py, px + 20, py)]
        proc, dump = gizmo_dump("flip.json", ops, env={"MMDM_GIZMO_FLIP_AXIS": "x"})
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("MMDM_GIZMO_FLIP_AXIS", text)
        self.assertIn("REQUESTED mathematics", text)
        result = dump["results"][1]
        self.assertFalse(result["ok"])
        self.assertFalse(result["takeover_considered"], "a drag that could not land was taken for a takeover")
        self.assertTrue(dump["edit_unchanged"], "the rejected injection wrote something anyway")
        self.assertEqual(result["graph_sha_before"], result["graph_sha_after"])
        print("[t40-gui] J1 counter-proof ($MMDM_GIZMO_FLIP_AXIS=x): rc=%d | %s"
              % (proc.returncode, (result.get("error") or "")[:130]))


    def test_J2_ik_off_frame_is_named_and_nothing_is_written(self):
        out_graph = os.path.join(TMP, "off12.ikgraph")
        proc, dump = gizmo_dump("off12.json", ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, OFF_FRAME)],
                                frame=OFF_FRAME, extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        result = dump["results"][0]
        self.assertTrue(result["takeover_refused"], "the frame with IK off was not refused by name")
        self.assertTrue(result["takeover_ik_off"])
        self.assertIn("SWITCHED OFF", result["takeover_problem"])
        self.assertIn("NOTHING was written", result["takeover_problem"])
        self.assertIn(IK_BONE, result["takeover_problem"])
        self.assertIn("frame %d" % OFF_FRAME, result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"], "the refused run handed the key to the operator anyway")
        self.assertFalse(result["edit"]["wrote_edit"])
        self.assertTrue(dump["edit_unchanged"], "the digest of the edit data changed after the refusal => someone wrote something")
        self.assertFalse(result["upload_changed"])
        self.assertEqual(result["upload_before"]["fingerprint"], result["upload_after"]["fingerprint"])
        self.assertEqual(result["graph_sha_before"], result["graph_sha_after"])
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "the graph changed after the refusal")
        self.assertEqual(dump["undo_depth"], 0, "a refused run must not leave an entry on the undo stack")
        print("[t40-gui] J2: rc=%d | %s" % (proc.returncode, result["takeover_problem"][:150]))

    def test_J2_mouse_grab_on_an_ik_off_frame_is_named_too(self):
        (px, py), _ = find_handle_pixel("leg-off", "translate", "translate_x", frame=OFF_FRAME)
        proc, dump = gizmo_dump("off12-grab.json",
                                ["select:%d" % IK_BONE_INDEX,
                                 "grab:translate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (px, py, px + 20, py)],
                                frame=OFF_FRAME, extra=["--ik-graph", DERIVED])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        result = dump["results"][1]
        self.assertTrue(result["takeover_refused"])
        self.assertIn("SWITCHED OFF", result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"])
        self.assertFalse(result["upload_changed"], "the picture does not move on a frame with IK off -- that is the other half of this criterion")

    def test_J2_rotate_handle_of_an_ik_bone_is_refused_by_name(self):
        rx, ry = None, None
        probe, dump = gizmo_dump("rotate-probe.json", ["select:%d" % IK_BONE_INDEX, "hit:rotate:8,8"],
                                 extra=["--ik-graph", DERIVED])
        self.assertEqual(probe.returncode, 0, digest_text(probe))
        pivot = dump["results"][1]["handle_hit"]["pivot_screen"]
        ops = ["select:%d" % IK_BONE_INDEX, "hit:rotate:8,8"]
        for px, py in hit_pixels_around(pivot):
            ops.append("hit:rotate:%.1f,%.1f" % (px, py))
        probe, dump = gizmo_dump("rotate-probe2.json", ops, extra=["--ik-graph", DERIVED])
        self.assertEqual(probe.returncode, 0, digest_text(probe))
        chosen = None
        for index, result in enumerate(dump["results"]):
            hit = result.get("handle_hit") or {}
            if index >= 2 and hit.get("hit") and str(hit.get("handle", "")).startswith("rotate"):
                chosen = (result["px"], result["py"], hit["handle"])
                break
        self.assertIsNotNone(chosen, "no pixel hitting the rotation handle was found under this camera")
        rx, ry, handle = chosen
        out_graph = os.path.join(TMP, "rotate.ikgraph")
        proc, dump = gizmo_dump("rotate.json",
                                ["select:%d" % IK_BONE_INDEX,
                                 "grab:rotate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (rx, ry, rx + 10, ry)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        result = dump["results"][1]
        self.assertTrue(result["takeover_refused"], "the rotation handle holding the IK bone was not picked by name")
        self.assertIn("ROTATE handle", result["takeover_problem"])
        self.assertIn("NOTHING was written", result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"], "the refused run wrote keys anyway")
        self.assertTrue(dump["edit_unchanged"])
        self.assertFalse(result["upload_changed"])
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED))
        print("[t40-gui] rotate handle (hit %s): rc=%d | %s"
              % (handle, proc.returncode, result["takeover_problem"][:120]))


    def test_J5_mark_direction_bypassing_the_operator_is_caught(self):
        ops = ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME)]
        proc, dump = gizmo_dump("bypass-mark.json", ops, extra=["--ik-graph", DERIVED],
                                env={"MMDM_TAKEOVER_BYPASS": "direct-write"})
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("MMDM_TAKEOVER_BYPASS", text)
        result = dump["results"][0]
        self.assertNotEqual(result["graph_sha_before"], result["graph_sha_after"],
                            "the injection did **not** change the graph => this shot is a blank bullet (the addendum of ADR-0011 asks for it by name)")
        self.assertEqual(result["takeover"]["status"], "bypassed")
        self.assertTrue(result["takeover"]["bypassed"])
        self.assertNotEqual(dump["violation"], "", "the graph was changed behind the operator's back, yet the full run named no violation")
        print("[t40-gui] J5 (mark direction): the injection really changed the graph %s -> %s, status=%s"
              % (result["graph_sha_before"][:12], result["graph_sha_after"][:12],
                 result["takeover"]["status"]))

    def test_J5_restore_direction_bypassing_the_operator_is_caught(self):
        ops = ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME), "undo"]
        out_ok = os.path.join(TMP, "restore-ok.ikgraph")
        green, dump_green = gizmo_dump("restore-ok.json", ops,
                                       extra=["--ik-graph", DERIVED, "--ik-graph-out", out_ok])
        self.assertEqual(green.returncode, 0, digest_text(green))
        self.assertTrue(dump_green["results"][1]["undo_ok"], dump_green["results"][1]["undo_problem"])
        self.assertEqual(read_bytes(out_ok), read_bytes(DERIVED))
        out_by = os.path.join(TMP, "restore-bypass.ikgraph")
        proc, dump = gizmo_dump("restore-bypass.json", ops,
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_by],
                                env={"MMDM_TAKEOVER_BYPASS": "direct-write-restore"})
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("MMDM_TAKEOVER_BYPASS", text)
        mark, undo = dump["results"][0], dump["results"][1]
        self.assertTrue(mark["takeover"]["ok"], "the marker direction must not be bypassed by this value")
        self.assertFalse(undo["undo_ok"], "the restore that bypassed the operator was taken for a success")
        self.assertNotEqual(undo["graph_sha_before"], undo["graph_sha_after"],
                            "the injection did **not** change the graph => vacuous counter-evidence")
        self.assertIn("bypassed", undo["undo_problem"])
        self.assertFalse(undo["graph_restored"])
        print("[t40-gui] J5 (undo direction): graph %s -> %s, the undo names: %s"
              % (undo["graph_sha_before"][:12], undo["graph_sha_after"][:12],
                 undo["undo_problem"][:110]))

    def test_J5_a_misspelled_injection_is_not_silently_ignored(self):
        ops = ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME)]
        out_graph = os.path.join(TMP, "typo.ikgraph")
        proc, dump = gizmo_dump("bypass-typo.json", ops,
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph],
                                env={"MMDM_TAKEOVER_BYPASS": "direct_writes"})
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        self.assertIn("is not recognised", digest_text(proc))
        self.assertTrue(dump["results"][0]["takeover"]["ok"], "the misspelled injection was taken for an injection")


    def test_J7_J8_one_gesture_is_one_transaction_and_undo_reverts_both_halves(self):
        out_graph = os.path.join(TMP, "undo.ikgraph")
        proc, dump = gizmo_dump("undo.json",
                                ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME), "undo"],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        edit, undo = dump["results"][0], dump["results"][1]
        self.assertEqual(edit["undo_depth"], 1)
        self.assertEqual(edit["undo_cursor"], 1)
        self.assertEqual(edit["undo_record_calls"], 2, "the two state changes should each record one delta")
        self.assertEqual(edit["undo_dangling_deltas"], 0, "some delta landed outside the transaction")
        self.assertIn("deltas=2", edit["undo_top"], "the transaction on top of the stack is not two deltas: %s" % edit["undo_top"][:120])
        self.assertIn("kind=bone_key", edit["undo_top"])
        self.assertIn("kind=ik_takeover", edit["undo_top"])
        self.assertTrue(undo["undo_ok"], undo["undo_problem"])
        self.assertEqual(undo["undo_deltas"], 2)
        self.assertEqual(undo["undo_cursor_before"], 1)
        self.assertEqual(undo["undo_cursor_after"], 0)
        self.assertTrue(undo["graph_restored"], undo["graph_problem"])
        self.assertEqual(undo["undo_digest_after"], dump["edit_before_sha256"],
                         "after the undo the session digest did not return bit for bit to the pre-edit one")
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "after the undo the graph did not return to the derived graph")
        self.assertEqual(undo["undo_product_bytes"], os.path.getsize(LEG_VMD))
        self.assertEqual(undo["undo_product_sha256"], sha256_file(LEG_VMD),
                         "after the undo the product bytes != the source file bytes (the key half did not roll back cleanly)")
        self.assertIn("motion_restore_record", text)
        self.assertIn("restored through the operator=true", text)
        self.assertEqual(text.count("the motion range recomputed after the edit"), 2,
                         "refresh_after_edit() was called more than once (only once per transaction)")
        print("[t40-gui] J7/J8: the entry has deltas=2; after the undo digest=%s (== before the edit); graph %s -> %s; product %s (== source)"
              % (undo["undo_digest_after"][:12], undo["graph_sha_before"][:12],
                 undo["graph_sha_after"][:12], undo["undo_product_sha256"][:16]))


    def test_J6_only_the_grabbed_frame_is_marked(self):
        out_graph = os.path.join(TMP, "j6.ikgraph")
        proc, dump = gizmo_dump("j6.json", ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        marked = parse_ik_graph_text(read_bytes(out_graph).decode("utf-8"))
        self.assertEqual(marked, [ON_FRAME], "the session marked more frames than the one I clicked: %r" % (marked,))
        whole = os.path.join(TMP, "j6-all.ikgraph")
        shutil.copyfile(DERIVED, whole)
        allmotion = run_cli("ik_takeover", "--model", LEG_PMX, "--bindings", whole, "--frames", "all",
                            "--motion", LEG_VMD)
        self.assertEqual(allmotion.returncode, 0, digest_text(allmotion))
        frames = parse_ik_graph_text(read_bytes(whole).decode("utf-8"))
        self.assertGreater(len(frames), 1, "the control group (--frames all) marked only one frame => this criterion cannot tell the two semantics apart")
        self.assertNotEqual(frames, [ON_FRAME])
        print("[t40-gui] J6: the session marked %r; the control group (--frames all) marked %d frames" % (marked, len(frames)))


    def test_full_character_model_miku_takeover_and_undo(self):
        miku = gt.require_miku()
        if not os.path.isfile(DERIVED_MIKU):
            derive = run_cli("ik_graph_from_model", "--model", miku, "--bindings", DERIVED_MIKU)
            self.assertEqual(derive.returncode, 0, "deriving the graph for miku failed: %s" % digest_text(derive))
        derived_text = read_bytes(DERIVED_MIKU).decode("utf-8")
        constraints = [line for line in derived_text.splitlines()
                       if line.startswith("constraint.") and ".link." not in line
                       and ".end." not in line and ".name=" in line]
        self.assertGreaterEqual(len(constraints), 10, "miku's graph must not be missing constraints (measured: 10 native IK / 47 chain links)")
        links = [line for line in derived_text.splitlines() if ".link." in line and ".name=" in line]
        self.assertGreaterEqual(len(links), 47, "miku's graph must not be missing chain links (measured: 47 chain links)")
        after = os.path.join(TMP, "miku-after.ikgraph")
        proc, dump = gizmo_dump("miku-after.json", ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME)],
                                model=miku, extra=["--ik-graph", DERIVED_MIKU, "--ik-graph-out", after])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        edit = dump["results"][0]
        self.assertTrue(edit["takeover"]["ok"], edit["takeover"]["problem"])
        self.assertEqual(edit["takeover"]["status"], "ok")
        self.assertNotEqual(edit["graph_sha_before"], edit["graph_sha_after"])
        self.assertEqual(parse_ik_graph_text(read_bytes(after).decode("utf-8")), [ON_FRAME])
        cli_marked = os.path.join(TMP, "miku-cli.ikgraph")
        shutil.copyfile(DERIVED_MIKU, cli_marked)
        mark = run_cli("ik_takeover", "--model", miku, "--bindings", cli_marked, "--frame", str(ON_FRAME))
        self.assertEqual(mark.returncode, 0, digest_text(mark))
        self.assertEqual(read_bytes(after), read_bytes(cli_marked), "miku: the graphs of the session and of the CLI are not byte for byte identical")
        log = os.path.join(TMP, "miku-undo.ikgraph")
        proc2, dump2 = gizmo_dump("miku-undo.json",
                                  ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME), "undo"],
                                  model=miku, extra=["--ik-graph", DERIVED_MIKU, "--ik-graph-out", log])
        self.assertEqual(proc2.returncode, 0, digest_text(proc2))
        undo = dump2["results"][1]
        self.assertTrue(undo["undo_ok"], undo["undo_problem"])
        self.assertTrue(undo["graph_restored"], undo["graph_problem"])
        self.assertEqual(read_bytes(log), read_bytes(DERIVED_MIKU), "miku: after the undo the graph did not return byte for byte to the derived graph")
        self.assertEqual(undo["undo_digest_after"], dump2["edit_before_sha256"])
        print("[t40-gui] miku (%d constraint names / trigger frame %d): graph %s -> %s, the undo returns to the derived graph (byte-for-byte)"
              % (len(constraints), ON_FRAME, edit["graph_sha_before"][:12], edit["graph_sha_after"][:12]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
