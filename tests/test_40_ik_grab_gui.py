#!/usr/bin/env python3
"""削过（票 11）：删掉的是同一件坏事在第二条入口上的重演（鼠标那一臂的 ik-off 拒绝）与注入缝自己的拼错处理（is not recognised 是措辞）。重新立：那条拒绝只在鼠标那一臂上成立。

票 02 改判：接管账没有了，「这一帧由 IK 驱动」= 这一帧有没有那个控制器的键。
- 一次抓取写的是控制器自己的键，图一个字节都不动（原判据读的是图里那一格 takeover.count 与图文本的 sha 变化）；
- 一次手势仍是一条事务，但栈上只剩一条 delta（kind=bone_key），撤销把动作的字节还回这一份模型的那一半；
- 两条注入（MMDM_TAKEOVER_BYPASS 的两个方向）随图写入那一半一起删掉：抓取不再写图，那条缝没有主体了，
  而"键只能由算子写"这条不变量由既有的 $MMDM_EDIT_BYPASS 守着（它的反证在 test_37 / test_41 那一族里）。
- 量"抓了哪几帧"改用产品自报的 ik_graph_driven_frames（这一份动作里由控制器键驱动的帧数）。

撤销之后产物的字节（改形）：原来判的是"产物与源文件 single-leg-ik.vmd 逐字节相同"。模型的产物不再带场景
的镜头轨（镜头那一段归场景，有自己的导出门），于是同一条判据改判"产物与源文件清空镜头那一段之后逐字节
相同"——仍是同一件事：撤销把这一刀干净地滚了回去，只是把镜头那半从源文件里先摘掉。期望值从 fixture 自己
的字节算（without_the_camera_section），不从实现自报。重立的条件：模型的导出门重新把场景镜头焊回产物，
或者这份 fixture 换成不带镜头键的一份（那时两半相等，这条臂要说清它量的是哪一半）。
"""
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

import fixture_bytes as fb  # noqa: E402
import hashing  # noqa: E402

from test_13_gui_shell import text_of  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t40-grab-gui")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")

IK_BONE = "左足ＩＫ"
IK_BONE_INDEX = 5
ON_FRAME = 20
OFF_FRAME = 12

INJECTIONS = ("MMDM_GIZMO_FLIP_AXIS", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_GIZMO_HIT_NEAREST", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_VIEWPORT_CORRUPT_VERTEX")

DERIVED = os.path.join(TMP, "derived.ikgraph")
DERIVED_MIKU = os.path.join(TMP, "derived-miku.ikgraph")


def run_cli(*argv, env=None):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the standalone producer %s is missing; build it with: mise run build" % CLI)
    base = dict(os.environ)
    for name in INJECTIONS:
        base.pop(name, None)
    for name, value in (env or {}).items():
        base[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=base)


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
    proc = run_cli(*argv, env=env)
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
    text = read_bytes(DERIVED).decode("utf-8")
    if "takeover" in text:
        raise AssertionError("a freshly derived graph still carries a per frame takeover account")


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
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "the graph the session handed over is not the derived graph byte for byte")
        self.assertNotEqual(dump["edit_before_sha256"], dump_without["edit_before_sha256"],
                            "the summary is the same with and without a graph => the graph cell is not part of it")
        print("[t40-gui] summary (2): with a graph edit_digest()=%s (%s); without a graph=%s (%s)"
              % (dump["edit_before_sha256"], dump["edit_graph"][:23],
                 dump_without["edit_before_sha256"], dump_without["edit_graph"]))

    def test_J1_grab_translate_handle_keys_the_controller_and_leaves_the_graph_alone(self):
        (px, py), _ = find_handle_pixel("leg", "translate", "translate_x")
        out_graph = os.path.join(TMP, "grab20.ikgraph")
        #   一次手势 = 拖 + 回车：松开只结束这次拖拽，键在回车那一下写（keypose 那条动作）。
        proc, dump = gizmo_dump("grab20.json",
                                ["select:%d" % IK_BONE_INDEX,
                                 "grab:translate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (px, py, px + 20, py),
                                 "keypose:%s:%d" % (IK_BONE, ON_FRAME)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        grabbed = dump["results"][1]
        result = dump["results"][2]
        self.assertTrue(grabbed["ok"], grabbed.get("error"))
        self.assertFalse(grabbed["edit"]["attempted"],
                         "the release of the grab reached the write-back seam: a release only ends the drag")
        self.assertEqual(grabbed["undo_depth"], 0, "the release of the grab left an entry on the undo stack")
        self.assertEqual(result["kind"], "keypose")
        self.assertTrue(result["ok"], result.get("error"))
        self.assertTrue(result["takeover_considered"], "this grab was not treated as a takeover (the bone is an IK bone)")
        self.assertEqual(result["takeover_chain"], IK_BONE)
        self.assertTrue(result["takeover_attempted"], "the step that makes sure the controller's key exists was never run through the operator")
        self.assertTrue(result["takeover"]["ok"], result["takeover"]["problem"])
        self.assertEqual(result["takeover"]["operator"], "ik_takeover")

        before = world_position(result["bone_world_before"])
        after = world_position(result["bone_world_after"])
        axis = [float(piece) for piece in grabbed["drag"]["axis_vector"]]
        along = sum((after[i] - before[i]) * axis[i] for i in range(3))
        amount = float(grabbed["amount"])
        self.assertGreater(abs(amount), 1e-6, "this drag moved nothing (amount ~= 0) => the criterion is vacuous")
        self.assertLess(abs(along - amount), 1e-3 * max(1.0, abs(amount)),
                        "the bone world matrix displacement along the handle axis %.9g disagrees with amount %.9g (the contract does not hold)" % (along, amount))
        self.assertTrue(result["pose_changed"], "the pose digest did not change => the edit is not visible")
        self.assertNotEqual(result["upload_after"]["digest"], grabbed["upload_before"]["digest"],
                            "the uploaded bytes did not change across the gesture => the picture did not follow")
        self.assertFalse(result["upload_changed"],
                         "writing the candidate pose changed the bytes to upload: the key does not reproduce what the"
                         " drag showed")

        self.assertEqual(result["graph_sha_before"], result["graph_sha_after"],
                         "the grab changed the constraint graph: a grab keys the controller, it does not write the graph")
        self.assertEqual(result["graph_sha_before"], sha256_file(DERIVED))
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED),
                         "the graph the session handed over is not the derived graph byte for byte")

        #   同一条命令行入口：它也只写动作里的键，图一个字节都不动。
        cli_marked = os.path.join(TMP, "grab20-cli.ikgraph")
        shutil.copyfile(DERIVED, cli_marked)
        cli_motion = os.path.join(TMP, "grab20-cli.vmd")
        mark = run_cli("ik_takeover", "--model", LEG_PMX, "--bindings", cli_marked, "--motion", LEG_VMD,
                       "--frame", str(ON_FRAME), "--output", cli_motion)
        self.assertEqual(mark.returncode, 0, digest_text(mark))
        self.assertEqual(read_bytes(cli_marked), read_bytes(DERIVED),
                         "the CLI entry rewrote the constraint graph")
        print("[t40-gui] J1: amount=%.9g vs along-axis displacement=%.9g (diff %.3g); graph unchanged (%s); the CLI wrote %d bytes of motion"
              % (amount, along, abs(along - amount), result["graph_sha_before"][:12],
                 os.path.getsize(cli_motion) if os.path.isfile(cli_motion) else -1))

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
        self.assertIn(IK_BONE, result["takeover_problem"])
        self.assertIn("frame %d" % OFF_FRAME, result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"], "the refused run handed the key to the operator anyway")
        self.assertFalse(result["edit"]["wrote_edit"])
        self.assertTrue(dump["edit_unchanged"], "the digest of the edit data changed after the refusal => someone wrote something")
        self.assertFalse(result["upload_changed"])
        self.assertEqual(result["upload_before"]["digest"], result["upload_after"]["digest"])
        self.assertEqual(dump["ik_graph_driven_frames"], 2,
                         "the refused run keyed a frame anyway (this motion drives exactly two frames)")
        self.assertFalse(os.path.isfile(out_graph),
                         "a refused run wrote the graph out anyway (a refusal leaves no product behind)")
        self.assertEqual(dump["undo_depth"], 0, "a refused run must not leave an entry on the undo stack")
        print("[t40-gui] J2: rc=%d | %s" % (proc.returncode, result["takeover_problem"][:150]))

    def test_J2_rotate_handle_of_an_ik_bone_is_refused_by_name(self):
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
                                 "grab:rotate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (rx, ry, rx + 10, ry),
                                 "keypose:%s:%d" % (IK_BONE, ON_FRAME)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        result = dump["results"][2]
        self.assertTrue(result["takeover_refused"], "the rotation handle holding the IK bone was not picked by name")
        self.assertIn("ROTATE handle", result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"], "the refused run wrote keys anyway")
        self.assertTrue(dump["edit_unchanged"])
        self.assertFalse(result["upload_changed"])
        self.assertFalse(os.path.isfile(out_graph),
                         "a refused run wrote the graph out anyway (a refusal leaves no product behind)")
        print("[t40-gui] rotate handle (hit %s): rc=%d | %s"
              % (handle, proc.returncode, result["takeover_problem"][:120]))

    def test_J7_J8_one_gesture_is_one_undo_transaction_and_one_undo_reverts_the_key(self):
        out_graph = os.path.join(TMP, "undo.ikgraph")
        proc, dump = gizmo_dump("undo.json",
                                ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME), "undo"],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        edit, undo = dump["results"][0], dump["results"][1]
        self.assertEqual(edit["undo_depth"], 1)
        self.assertEqual(edit["undo_cursor"], 1)
        self.assertEqual(edit["undo_record_calls"], 1,
                         "this gesture writes ONE key (a grab has no second record any more): it must be one delta")
        self.assertEqual(edit["undo_dangling_deltas"], 0, "some delta landed outside the transaction")
        self.assertIn("deltas=1", edit["undo_top"], "the transaction on top of the stack is not one delta: %s" % edit["undo_top"][:120])
        self.assertIn("kind=bone_key", edit["undo_top"])
        self.assertTrue(undo["undo_ok"], undo["undo_problem"])
        self.assertEqual(undo["undo_deltas"], 1)
        self.assertEqual(undo["undo_cursor_before"], 1)
        self.assertEqual(undo["undo_cursor_after"], 0)
        self.assertEqual(undo["undo_digest_after"], dump["edit_before_sha256"],
                         "after the undo the session digest did not return bit for bit to the pre-edit one")
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "the graph moved although nothing writes it")
        #   产物是这一份模型的那一半：源文件里镜头那一段不属于它（判据的期望值从源文件字节摘掉那一段得到）。
        model_half = fb.without_the_camera_section(read_bytes(LEG_VMD))
        self.assertLess(len(model_half), os.path.getsize(LEG_VMD),
                        "the fixture %s carries no camera key: this arm cannot tell the model half from the whole"
                        " file" % LEG_VMD)
        self.assertEqual(undo["undo_product_bytes"], len(model_half),
                         "after the undo the product holds %r bytes, and the model half of the source (its camera"
                         " section removed) holds %d" % (undo["undo_product_bytes"], len(model_half)))
        self.assertEqual(undo["undo_product_sha256"], hashing.sha256_bytes(model_half),
                         "after the undo the product bytes != the model half of the source file (the key did not"
                         " roll back cleanly)")
        self.assertIn("ik_takeover", text)
        print("[t40-gui] J7/J8: one delta; after the undo digest=%s (== before the edit); graph %s -> %s; product %s (== the model half of the source)"
              % (undo["undo_digest_after"][:12], undo["graph_sha_before"][:12],
                 undo["graph_sha_after"][:12], undo["undo_product_sha256"][:16]))

    def test_J6_only_the_grabbed_frame_is_keyed(self):
        out_graph = os.path.join(TMP, "j6.ikgraph")
        proc, dump = gizmo_dump("j6.json", ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "the session's grab wrote the graph")
        one_frame = dump["ik_graph_driven_frames"]
        self.assertEqual(one_frame, 3, "the grabbed frame is not counted among the driven ones (this motion drives 2)")
        whole = os.path.join(TMP, "j6-all.ikgraph")
        shutil.copyfile(DERIVED, whole)
        allmotion = run_cli("ik_takeover", "--model", LEG_PMX, "--bindings", whole, "--frames", "all",
                            "--motion", LEG_VMD, "--output", os.path.join(TMP, "j6-all.vmd"))
        self.assertEqual(allmotion.returncode, 0, digest_text(allmotion))
        self.assertEqual(read_bytes(whole), read_bytes(DERIVED), "the whole-motion run rewrote the graph")
        control, dump_control = gizmo_dump("j6-control.json", ["select:%d" % IK_BONE_INDEX],
                                           motion=os.path.join(TMP, "j6-all.vmd"),
                                           extra=["--ik-graph", DERIVED])
        self.assertEqual(control.returncode, 0, digest_text(control))
        self.assertGreater(dump_control["ik_graph_driven_frames"], one_frame,
                           "the control group (--frames all) keyed no more frames than one grab => this criterion "
                           "cannot tell the two semantics apart")
        print("[t40-gui] J6: the session drove %d frame(s); the control group (--frames all) drove %d"
              % (one_frame, dump_control["ik_graph_driven_frames"]))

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
        self.assertEqual(edit["graph_sha_before"], edit["graph_sha_after"],
                         "miku: the grab wrote the constraint graph")
        self.assertEqual(read_bytes(after), read_bytes(DERIVED_MIKU),
                         "miku: the graph the session handed over is not the derived graph")
        log = os.path.join(TMP, "miku-undo.ikgraph")
        proc2, dump2 = gizmo_dump("miku-undo.json",
                                  ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME), "undo"],
                                  model=miku, extra=["--ik-graph", DERIVED_MIKU, "--ik-graph-out", log])
        self.assertEqual(proc2.returncode, 0, digest_text(proc2))
        undo = dump2["results"][1]
        self.assertTrue(undo["undo_ok"], undo["undo_problem"])
        self.assertEqual(read_bytes(log), read_bytes(DERIVED_MIKU), "miku: the graph moved across the undo")
        self.assertEqual(undo["undo_digest_after"], dump2["edit_before_sha256"])
        print("[t40-gui] miku (%d constraint names / trigger frame %d): graph unchanged (%s); the undo returns the digest byte-for-byte"
              % (len(constraints), ON_FRAME, edit["graph_sha_before"][:12]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
