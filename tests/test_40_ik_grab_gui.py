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
        raise unittest.SkipTest("缺独立生产者 %s；补：mise run build" % CLI)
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
        raise AssertionError("gizmo_dump 报成功却没落盘 %s：\n%s" % (path, text_of(proc)))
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
        raise AssertionError("会话交出来的图文本里没有 takeover.count=（格式变了？）")
    if count != len(frames):
        raise AssertionError("takeover.count=%d 但数出来 %d 条（格式变了？）" % (count, len(frames)))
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
        raise AssertionError("像素探针跑不起来：\n%s" % digest_text(probe))
    pivot = dump["results"][1]["handle_hit"]["pivot_screen"]
    ops = ["select:%d" % IK_BONE_INDEX, "hit:%s:8,8" % mode]
    for px, py in hit_pixels_around(pivot):
        ops.append("hit:%s:%.1f,%.1f" % (mode, px, py))
    probe, dump = gizmo_dump("pixel-probe2-%s.json" % label, ops, frame=frame)
    if probe.returncode != 0:
        raise AssertionError("像素探针跑不起来：\n%s" % digest_text(probe))
    for index, result in enumerate(dump["results"]):
        hit = result.get("handle_hit") or {}
        if index >= 2 and hit.get("hit") and hit.get("handle") == wanted:
            return (result["px"], result["py"]), pivot
    raise AssertionError("在这台会话相机下找不到命中 %s 的像素（试了 16 个）" % wanted)


def setUpModule():
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺独立生产者 %s；补：mise run build" % CLI)
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)
    derive = run_cli("ik_graph_from_model", "--model", LEG_PMX, "--bindings", DERIVED)
    if derive.returncode != 0:
        raise AssertionError("ik_graph_from_model 失败（独立生产者建不出来图）：%s" % digest_text(derive))
    if parse_ik_graph_text(read_bytes(DERIVED).decode("utf-8")) != []:
        raise AssertionError("刚派生出来的图不该有接管帧")


class IkGrabChannelGuiTest(unittest.TestCase):
    def test_session_holds_the_graph_and_the_digest_slot_is_a_real_sha(self):
        without, dump_without = gizmo_dump("no-graph.json", ["select:%d" % IK_BONE_INDEX])
        self.assertEqual(without.returncode, 0, digest_text(without))
        self.assertEqual(dump_without["edit_graph"], "graph=absent", "没有图时必须写**点名的**取值")
        self.assertEqual(dump_without["ik_graph_text_sha256"], "")

        out_graph = os.path.join(TMP, "echo.ikgraph")
        proc, dump = gizmo_dump("with-graph.json", ["select:%d" % IK_BONE_INDEX],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        derived_sha = sha256_file(DERIVED)
        self.assertEqual(dump["edit_graph"], "graph=" + derived_sha,
                         "摘要里图那一格必须是**真图的 sha256**（唯一序列化器写出来那份文本的）")
        self.assertEqual(dump["ik_graph_text_sha256"], derived_sha)
        self.assertEqual(dump["ik_graph_constraints"], 1)
        self.assertEqual(dump["ik_graph_taken_over"], 0)
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "会话交出来的图不是派生图的原样字节")
        self.assertNotEqual(dump["edit_before_sha256"], dump_without["edit_before_sha256"],
                            "有图与没图的摘要一样 ⇒ 图那一格没被纳入")
        print("[t40-gui] 摘要②：有图 edit_digest()=%s（%s）；没图=%s（%s）"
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
        self.assertTrue(result["takeover_considered"], "这一抓没被当成接管（骨是 IK 骨）")
        self.assertEqual(result["takeover_chain"], IK_BONE)
        self.assertTrue(result["takeover_attempted"], "没有把'落一条标记'交给算子跑过")
        self.assertTrue(result["takeover"]["ok"], result["takeover"]["problem"])
        self.assertEqual(result["takeover"]["operator"], "ik_takeover")

        before = world_position(result["bone_world_before"])
        after = world_position(result["bone_world_after"])
        axis = [float(piece) for piece in result["drag"]["axis_vector"]]
        along = sum((after[i] - before[i]) * axis[i] for i in range(3))
        amount = float(result["amount"])
        self.assertGreater(abs(amount), 1e-6, "这一次拖拽没动（amount≈0）⇒ 判据是空的")
        self.assertLess(abs(along - amount), 1e-3 * max(1.0, abs(amount)),
                        "骨世界矩阵沿手柄轴的位移 %.9g 与 amount %.9g 对不上（契约不成立）" % (along, amount))
        self.assertTrue(result["pose_changed"], "姿态指纹没变 ⇒ 编辑不可见")
        self.assertTrue(result["upload_changed"], "上传的那批字节没变 ⇒ 画面没跟着动")

        self.assertNotEqual(result["graph_sha_before"], result["graph_sha_after"], "图文本 sha 没变")
        self.assertEqual(result["graph_sha_before"], sha256_file(DERIVED))
        self.assertEqual(dump["ik_graph_taken_over"], 1)
        self.assertEqual(parse_ik_graph_text(read_bytes(out_graph).decode("utf-8")), [ON_FRAME])

        cli_marked = os.path.join(TMP, "grab20-cli.ikgraph")
        shutil.copyfile(DERIVED, cli_marked)
        mark = run_cli("ik_takeover", "--model", LEG_PMX, "--bindings", cli_marked, "--frame", str(ON_FRAME))
        self.assertEqual(mark.returncode, 0, digest_text(mark))
        self.assertEqual(read_bytes(out_graph), read_bytes(cli_marked), "会话写的图 != CLI 写的图（逐字节）")
        print("[t40-gui] J1: amount=%.9g vs 沿轴位移=%.9g（差 %.3g）；图 %s -> %s；产物 %d 字节 sha256=%s"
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
        self.assertFalse(result["takeover_considered"], "落不了地的拖拽居然被当成了一次接管")
        self.assertTrue(dump["edit_unchanged"], "被拦下的注入居然写了东西")
        self.assertEqual(result["graph_sha_before"], result["graph_sha_after"])
        print("[t40-gui] J1 反证（$MMDM_GIZMO_FLIP_AXIS=x）：rc=%d | %s"
              % (proc.returncode, (result.get("error") or "")[:130]))


    def test_J2_ik_off_frame_is_named_and_nothing_is_written(self):
        out_graph = os.path.join(TMP, "off12.ikgraph")
        proc, dump = gizmo_dump("off12.json", ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, OFF_FRAME)],
                                frame=OFF_FRAME, extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        result = dump["results"][0]
        self.assertTrue(result["takeover_refused"], "IK 关着的帧没有被点名拒绝")
        self.assertTrue(result["takeover_ik_off"])
        self.assertIn("SWITCHED OFF", result["takeover_problem"])
        self.assertIn("NOTHING was written", result["takeover_problem"])
        self.assertIn(IK_BONE, result["takeover_problem"])
        self.assertIn("frame %d" % OFF_FRAME, result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"], "被拒的这一次居然把键交给了算子")
        self.assertFalse(result["edit"]["wrote_edit"])
        self.assertTrue(dump["edit_unchanged"], "被拒之后编辑数据摘要变了 ⇒ 有人写了东西")
        self.assertFalse(result["upload_changed"])
        self.assertEqual(result["upload_before"]["fingerprint"], result["upload_after"]["fingerprint"])
        self.assertEqual(result["graph_sha_before"], result["graph_sha_after"])
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "被拒之后图变了")
        self.assertEqual(dump["undo_depth"], 0, "被拒的一次不该在撤销栈里留条目")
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
        self.assertFalse(result["upload_changed"], "IK 关着的帧上画面本来就不动 —— 那是这条判据的另一半")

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
        self.assertIsNotNone(chosen, "在这台相机下找不到命中旋转手柄的像素")
        rx, ry, handle = chosen
        out_graph = os.path.join(TMP, "rotate.ikgraph")
        proc, dump = gizmo_dump("rotate.json",
                                ["select:%d" % IK_BONE_INDEX,
                                 "grab:rotate:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (rx, ry, rx + 10, ry)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        text = digest_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        result = dump["results"][1]
        self.assertTrue(result["takeover_refused"], "抓着 IK 骨的旋转手柄没有被点名")
        self.assertIn("ROTATE handle", result["takeover_problem"])
        self.assertIn("NOTHING was written", result["takeover_problem"])
        self.assertFalse(result["edit"]["attempted"], "被拒的这一次居然写了键")
        self.assertTrue(dump["edit_unchanged"])
        self.assertFalse(result["upload_changed"])
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED))
        print("[t40-gui] 旋转手柄（命中 %s）：rc=%d | %s"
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
                            "注入**没有**改图 ⇒ 这一发是空子弹（ADR-0011 的补记点名要求）")
        self.assertEqual(result["takeover"]["status"], "bypassed")
        self.assertTrue(result["takeover"]["bypassed"])
        self.assertNotEqual(dump["violation"], "", "绕过算子改了图，可是整跑没有点名违规")
        print("[t40-gui] J5（标记方向）：注入真的改了图 %s -> %s，status=%s"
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
        self.assertTrue(mark["takeover"]["ok"], "标记方向不该被这个取值绕过")
        self.assertFalse(undo["undo_ok"], "绕过算子的恢复居然被当成成功")
        self.assertNotEqual(undo["graph_sha_before"], undo["graph_sha_after"],
                            "注入**没有**改图 ⇒ 空反证")
        self.assertIn("bypassed", undo["undo_problem"])
        self.assertFalse(undo["graph_restored"])
        print("[t40-gui] J5（恢复方向）：图 %s -> %s，undo 点名：%s"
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
        self.assertTrue(dump["results"][0]["takeover"]["ok"], "拼错的注入被当成了注入")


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
        self.assertEqual(edit["undo_record_calls"], 2, "两条状态变化应该各记一条 delta")
        self.assertEqual(edit["undo_dangling_deltas"], 0, "有 delta 落在事务外")
        self.assertIn("deltas=2", edit["undo_top"], "栈顶那条事务不是两条 delta：%s" % edit["undo_top"][:120])
        self.assertIn("kind=bone_key", edit["undo_top"])
        self.assertIn("kind=ik_takeover", edit["undo_top"])
        self.assertTrue(undo["undo_ok"], undo["undo_problem"])
        self.assertEqual(undo["undo_deltas"], 2)
        self.assertEqual(undo["undo_cursor_before"], 1)
        self.assertEqual(undo["undo_cursor_after"], 0)
        self.assertTrue(undo["graph_restored"], undo["graph_problem"])
        self.assertEqual(undo["undo_digest_after"], dump["edit_before_sha256"],
                         "撤销之后会话摘要没有逐位回到编辑前")
        self.assertEqual(read_bytes(out_graph), read_bytes(DERIVED), "撤销之后图没有回到派生图")
        self.assertEqual(undo["undo_product_bytes"], os.path.getsize(LEG_VMD))
        self.assertEqual(undo["undo_product_sha256"], sha256_file(LEG_VMD),
                         "撤销之后产品字节 != 源文件字节（键那一半没回退干净）")
        self.assertIn("motion_restore_record", text)
        self.assertIn("restored through the operator=true", text)
        self.assertEqual(text.count("the motion range recomputed after the edit"), 2,
                         "refresh_after_edit() 被调了不止一次（每条事务只许一次）")
        print("[t40-gui] J7/J8: 条目 deltas=2；撤销后 digest=%s（== 编辑前）；图 %s -> %s；产品 %s（== 源）"
              % (undo["undo_digest_after"][:12], undo["graph_sha_before"][:12],
                 undo["graph_sha_after"][:12], undo["undo_product_sha256"][:16]))


    def test_J6_only_the_grabbed_frame_is_marked(self):
        out_graph = os.path.join(TMP, "j6.ikgraph")
        proc, dump = gizmo_dump("j6.json", ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME)],
                                extra=["--ik-graph", DERIVED, "--ik-graph-out", out_graph])
        self.assertEqual(proc.returncode, 0, digest_text(proc))
        marked = parse_ik_graph_text(read_bytes(out_graph).decode("utf-8"))
        self.assertEqual(marked, [ON_FRAME], "会话标了不止我点的那一帧：%r" % (marked,))
        whole = os.path.join(TMP, "j6-all.ikgraph")
        shutil.copyfile(DERIVED, whole)
        allmotion = run_cli("ik_takeover", "--model", LEG_PMX, "--bindings", whole, "--frames", "all",
                            "--motion", LEG_VMD)
        self.assertEqual(allmotion.returncode, 0, digest_text(allmotion))
        frames = parse_ik_graph_text(read_bytes(whole).decode("utf-8"))
        self.assertGreater(len(frames), 1, "控制组（--frames all）只标了一帧 ⇒ 这条判据分不出两种语义")
        self.assertNotEqual(frames, [ON_FRAME])
        print("[t40-gui] J6: 会话标了 %r；控制组（--frames all）标了 %d 帧" % (marked, len(frames)))


    def test_full_character_model_miku_takeover_and_undo(self):
        miku = gt.require_miku()
        if not os.path.isfile(DERIVED_MIKU):
            derive = run_cli("ik_graph_from_model", "--model", miku, "--bindings", DERIVED_MIKU)
            self.assertEqual(derive.returncode, 0, "miku 建图失败：%s" % digest_text(derive))
        derived_text = read_bytes(DERIVED_MIKU).decode("utf-8")
        constraints = [line for line in derived_text.splitlines()
                       if line.startswith("constraint.") and ".link." not in line
                       and ".end." not in line and ".name=" in line]
        self.assertGreaterEqual(len(constraints), 10, "miku 的图不该缺约束（实测 10 条自带 IK / 47 个链节）")
        links = [line for line in derived_text.splitlines() if ".link." in line and ".name=" in line]
        self.assertGreaterEqual(len(links), 47, "miku 的图不该缺链节（实测 47 个链节）")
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
        self.assertEqual(read_bytes(after), read_bytes(cli_marked), "miku：会话与 CLI 的图不是逐字节相同")
        log = os.path.join(TMP, "miku-undo.ikgraph")
        proc2, dump2 = gizmo_dump("miku-undo.json",
                                  ["setkey:%s:%d:0.05,0,0:0,0,0,1" % (IK_BONE, ON_FRAME), "undo"],
                                  model=miku, extra=["--ik-graph", DERIVED_MIKU, "--ik-graph-out", log])
        self.assertEqual(proc2.returncode, 0, digest_text(proc2))
        undo = dump2["results"][1]
        self.assertTrue(undo["undo_ok"], undo["undo_problem"])
        self.assertTrue(undo["graph_restored"], undo["graph_problem"])
        self.assertEqual(read_bytes(log), read_bytes(DERIVED_MIKU), "miku：撤销之后图没有逐字节回到派生图")
        self.assertEqual(undo["undo_digest_after"], dump2["edit_before_sha256"])
        print("[t40-gui] miku（%d 条约束名 / 触发帧 %d）：图 %s -> %s，撤销回到派生图（逐字节）"
              % (len(constraints), ON_FRAME, edit["graph_sha_before"][:12], edit["graph_sha_after"][:12]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
