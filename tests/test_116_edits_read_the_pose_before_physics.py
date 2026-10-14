#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**七**次），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：三台是手柄几何那一条路（**同一串** op，两次 --profile stable
#   的两种预览 + 一次 --profile none —— 后者既是"没有世界"那一档，也是"物理写回之前那一遍"的独立参照），
#   两台是**同一个抓取手势**的两种预览，两台是脚本入口那条属性面板编辑的两种预览。七次都是真的起进程
#   （冷启的数 worker 里真的数出来：数在 subprocess.Popen 那条缝上），不是按耗时估的。
"""视口里"拿鼠标改"的几何输入读的是**物理写回之前**那一遍姿态，所以同一次编辑在两种预览下写出同一批字节。

判的是**外部行为与读数**，每一条读数都从**一次真跑**里取：gizmo_dump 的 JSON 报告（手柄命中那一块、
拾取候选那一块、写回那一块的产物 sha256 与装配摘要）、脚本入口那条算子的答案、以及 src/ 上的一处
**结构**声明（"这一处只有一处"这种事在读数上不可见，见最后那一条）。不测内部类、不测私有顺序。

这一票要买的东西：

* **手柄落点 / 枢轴 / 局部空间的基 / 命中测试**取的是**物理写回之前**那一遍（键空间那一层的世界姿态）。
  它只由（动作，帧号）决定 ⇒ 两种预览下**逐位相同**，而且与 **--profile none**（那一档里两遍本来就是
  同一份）逐位相同。
* 两种预览下**同一个抓取手势写出的字节逐位相同**：产物 sha256 / 编辑数据摘要 / 命中那根手柄 / 吸附后的
  量 / 局部空间那三个轴，全都一样；而**画的那一批字节**（装配摘要）照样不同 —— 装配那条路读的仍然是
  物理写回之后那一遍（票 04/07 的读数因此一格都没动）。
* **属性面板**（脚本入口那条 edit_pose）同理：两种预览下同一次编辑的产物 sha256 逐位相同。
* 物理**关**的时候（--profile none）手柄落在**画的那一份**上、逐位相同 —— 也就是与改动前逐位相同
  （改动前它读的就是那一份）；**与物理无关的骨**（读数判出来：物理写回没动过它）在物理**开**的时候
  也必须落在画的那一份上、逐位相同。
* **不给骨头分类**：上面那条规则对每一根被读过的骨都成立（判的是"两遍一不一样"，不是"它在不在某个
  集合里"），而源码上"这一遍收哪些骨"只有**一处**实现、逐骨一条判据都没有。

为什么每一台臂都要先打一个键：两种预览的世界**只在被重建过之后**才不同（导出那条路重建、实时那条路
接着走）。没有这一笔，两边的画的那一份本来就逐位相同，"两边的读数一样"就什么都没判。所以每一台臂里
都有一条控制组：**画的那一份在两种预览下确实不同**（读数来自拾取候选里那根骨的头，物理写回之后那一遍）。

边界（如实记下）：**拾取**（press 那一下按像素找骨）读的仍然是**画的那一份**（物理写回之后）——"点你
看见的那根骨"就是它的意思，而它是**选择**、不是编辑的几何输入。后果也量在判据里：两个世界不同的时候，
同一个 drag 像素可以在两边拾到不同的骨（实测 153 / 128），所以"同一次编辑写出同一批字节"这条判据用的是
**点名了骨**的抓取手势（select:骨 + grab:）—— 手势一模一样、骨一模一样，差的只有预览这一格。
"""

import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_lamb, require_miku  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t116-edits-read-the-pose")

#: 这一档的两种取值（那两个名字就是产品自己的名字）。
EXPORT = "export"
REAL_TIME = "real-time"
PREVIEWS = (EXPORT, REAL_TIME)
#: 没有世界的那一档：物理关的时候"两遍"是同一份，所以它同时是"改动前"的参照。
NO_WORLD = "none"
WITH_WORLD = "stable"

#: 打键那一笔（让两种预览的世界分开），以及读"画的那一份"那一笔（拾取候选里每一根骨的世界位置）。
#: 骨名用转义写：源码里不出现非 ASCII。
DIVERGE_OP = "setkey:\u30bb\u30f3\u30bf\u30fc:6:0.5,1.5,2.5:0,0,0.0871557,0.9961947"
DRAWN_POSE_OP = "pick:1,1"
#: 编辑站在哪一帧：起始帧之后几帧，物理已经走出可见的差。
FRAME = 6
#: 手柄命中那一笔用的像素（与既有的手柄判据同一个点）。
HIT_PIXEL = (640, 300)
#: 读数要走过的那几根骨：不按"它属于哪一类"挑，只是**采样** —— 两遍一不一样的结论由读数给出。
SAMPLED_BONES = (2, 19, 128, 138, 153)

#: 同一个抓取手势（点名了骨，所以它**不**经过拾取那一半）：局部空间 + axis，手柄由屏幕命中决定。
GRAB_BONE = 128
GRAB_OFFSET = (60, 40)

#: 属性面板那台臂：脚本入口上"选骨 -> 站到那一帧 -> 改一个分量 -> 点名要证据与外观"。
PANEL_BONE = 128
PANEL_COMPONENT = "py"
PANEL_VALUE = 1.0

#: 判据要的读数不能被注入改掉：这几条注入是别的模块的自变量，本模块从"没有注入"出发。
INJECTIONS = ("MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS",
              "MMDM_GIZMO_HIT_NEAREST")

#: 脚本入口那条臂自己打出来的那一行（读数就一个 JSON 对象，判据按名字取值）。
PANEL_MARKER = "T116 "
PANEL_SCRIPT = """import json
import mmdm


def session_call(name, **params):
    return mmdm.invoke_operator(name, **params)["data"]


session_call("select_bone", index=%(bone)d)
session_call("set_frame", frame=%(frame)d)
edit = session_call("edit_pose", component=%(component)r, value=%(value)r)
evidence = session_call("evidence")
appearance = session_call("appearance")
digest = session_call("digest", scope="edit_data", frame="None", start_frame="None", preview="None")
print("%(marker)s" + json.dumps({
    "edit_digest": digest["digest_value"],
    "product_bytes": evidence["product_bytes"],
    "product_sha256": evidence["product_sha256"],
    #   这一格判的是"两个预览下**画的字节**必须不同"⇒ 读**点名**要出来的内容摘要（appearance 的 upload_batch_sha256）。
    #   不读 upload_identity：那是这一批的**身份**，两个预览的名字/序号本来就不同，拿它比"变没变"永远为真。
    "assembly_digest": appearance["upload_batch_sha256"],
    "assembly_frame": appearance["upload_frame"],
    "edit_frame": edit["frame"],
    "edit_bone": edit["selected_bone_name"],
}, sort_keys=True))
""" % {"bone": PANEL_BONE, "frame": FRAME, "component": PANEL_COMPONENT, "value": PANEL_VALUE,
       "marker": PANEL_MARKER}

#: 这一族那两份（拆开之后：会话本体那一半 + 操作那一族那一半）—— 判的是"这一族里"这件事，
#: 所以两半都要读进来（切段仍按函数名找，签名一个字没动）。
GIZMO_HALVES = ("src/session/gizmo_session.cpp", "src/session/gizmo_session_ops.cpp")

#: 结构判据读的那几处：这一族里读姿态的函数（按在文件里出现的顺序切段）。
EDIT_HOSTS = ("begin_drag", "hit_test", "run_keypose_op", "pose_fields", "edit_pose_component")
DRAWN_HOSTS = ("project_bone_pixel", "pose_digest_at", "press")
HOST_HEADS = (("project_bone_pixel", "GizmoSession::BonePixelProjection GizmoSession::project_bone_pixel(int bone)"),
              ("pose_digest_at", "std::string GizmoSession::pose_digest_at("),
              ("press", "GizmoOpResult GizmoSession::press(float px, float py)"),
              ("begin_drag", "bool GizmoSession::begin_drag("),
              ("hit_test", "GizmoHandleHit GizmoSession::hit_test("),
              ("run_keypose_op", "GizmoOpResult GizmoSession::run_keypose_op("),
              ("pose_fields", "GizmoPoseFields GizmoSession::pose_fields("),
              ("edit_pose_component", "GizmoOpResult GizmoSession::edit_pose_component("),
              ("run_hit_op", "GizmoOpResult GizmoSession::run_hit_op("))
#: 编辑那一侧读姿态的那一处（**唯一**入口），以及它读的那一份（物理写回之前）。
EDIT_CALL = "edit_pose_pass(timeline())"
EDIT_ENTRY = "const std::vector<ModelEvaluation> &edit_pose_pass(TimelineSession &session) {"
EDIT_READ = "session.evaluator().poses_before_write_back()"
ACCESSOR = "poses_before_write_back"
#: 画的那一份（物理写回之后）**只**许在这三处被读：它们说的都是"你看见的那份"。
DRAWN_CALL = "timeline().evaluator().results()"
#: 收集那一半（两遍共用）与"逐骨一条判据都没有"那件事。
COLLECT_ENTRY = "void collect_poses(std::vector<Runtime>& runtimes,"
COLLECT_CALL = "collect_poses("
BONE_COLLECT_CALL = "runtimes[i].collect("
RUNTIME_COLLECT = "void collect(std::vector<BonePose>& out) const {"
#: 分类一旦被写进来，会是这几个词里的一两个（控制骨集合 / 逐骨判写回位 / 读模型文件）。
CLASSIFY_TOKENS = ("has_physics_world", "physics_driven", "deform_after_physics", "after_physics",
                   "skeleton.bones", "bone.name", "ifstream", "if (", "if(")


def os_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())[:limit]


def run_gui(*argv, **kwargs):
    """这一族的入口一次真跑（离屏）。"""
    timeout = kwargs.pop("timeout", 1800)
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env, cwd=ROOT)


def gizmo_dump(tag, ops, profile, preview):
    """一次 gizmo_dump：读数就是它自己写下来的那份 JSON 报告。"""
    path = os_path(tag + ".json")
    rm(path)
    argv = ["gizmo_dump", "--output", path, "--model", require_miku(), "--motion", require_lamb(),
            "--profile", profile, "--preview", preview, "--frame", str(FRAME)]
    for op in ops:
        argv += ["--op", op]
    proc = run_gui(*argv)
    document = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    return proc, document


# ---------------------------------------------------------------- 读数


def results_of(document):
    if not isinstance(document, dict):
        return []
    return [result for result in (document.get("results") or []) if isinstance(result, dict)]


def hits_of(document):
    """报告里每一笔 hit 的命中那一块（按 op 顺序：select 一根骨、hit 一次）。"""
    return [result["handle_hit"] for result in results_of(document) if result.get("kind") == "hit"]


def drawn_heads_of(document):
    """**画的那一份**（物理写回之后那一遍）：拾取候选里每一根骨的世界位置（骨下标 -> 三个数）。

    这一份独立于手柄那一块：它来自 press 里的 pick_bone，读的是 results()。
    """
    for result in results_of(document):
        if result.get("kind") == "pick" and result.get("candidates"):
            return {candidate["bone"]: list(candidate["head"]) for candidate in result["candidates"]}
    return {}


def pivots_of(document):
    """被读过的那几根骨各自的手柄枢轴（与 SAMPLED_BONES 对齐；缺一条就是 None）。"""
    return [list(hit["pivot"]) for hit in hits_of(document)]


def screens_of(document):
    return [list(hit["pivot_screen"]) for hit in hits_of(document)]


def axes_of(hit):
    """命中那一块里每根候选手柄的轴（basis 不在 JSON 里，局部空间的基就落在轴上面）。"""
    return {candidate["name"]: list(candidate["axis"]) for candidate in hit["candidates"]}


def gestures_of(document):
    """报告里最后一笔手势（grab / drag）那一块 —— 它自己就是"这一次编辑"的账。"""
    for result in reversed(results_of(document)):
        if result.get("kind") in ("grab", "drag"):
            return result
    return None


def assembly_digest_of(document):
    """这一跑最后交出去的那一批字节的摘要（画的那一份；装配那条路）。"""
    if not isinstance(document, dict):
        return ""
    return str((document.get("upload_after") or {}).get("digest") or "")


def panel_line(stdout):
    """脚本入口那条臂自己打出来的那一行（缺了就是 None）。"""
    for line in (stdout or "").splitlines():
        if line.startswith(PANEL_MARKER):
            return line[len(PANEL_MARKER):]
    return None


def panel_cells(proc):
    line = panel_line(proc.stdout)
    if line is None:
        return None
    try:
        return json.loads(line)
    except ValueError:
        return None


# ---------------------------------------------------------------- 纯判据函数


def same_pose_problems(label, left, right, left_name, right_name):
    """两份姿态读数必须**逐位**相同：不同就点名是哪两份、差在第几个分量上。"""
    if left is None or right is None:
        return ["%s: %s is %r while %s is %r (this comparison needs both of them)"
                % (label, left_name, left, right_name, right)]
    if list(left) != list(right):
        differing = [index for index in range(min(len(left), len(right))) if left[index] != right[index]]
        return ["%s: %s = %s while %s = %s (they differ at component(s) %s)"
                % (label, left_name, json.dumps(list(left)), right_name, json.dumps(list(right)), differing)]
    return []


def handle_pose_problems(label, arms):
    """手柄的枢轴与落点在**点名的那几台臂**上必须逐位相同。

    arms = {臂名: (枢轴列表, 屏幕点列表)}。逐根骨各比一次（骨的采样顺序由 SAMPLED_BONES 固定）。
    """
    problems = []
    names = sorted(arms)
    base = arms[names[0]]
    for name in names[1:]:
        other = arms[name]
        for index, bone in enumerate(SAMPLED_BONES):
            if index >= len(base[0]) or index >= len(other[0]):
                problems.append("%s: bone #%d is missing from one of the readings (%s has %d hit(s), %s has %d)"
                                % (label, bone, names[0], len(base[0]), name, len(other[0])))
                continue
            problems += same_pose_problems("%s (bone #%d)" % (label, bone), base[0][index], other[0][index],
                                           "the pivot of %s" % names[0], "the pivot of %s" % name)
            problems += same_pose_problems("%s (bone #%d)" % (label, bone), base[1][index], other[1][index],
                                           "the handle landing (pixels) of %s" % names[0],
                                           "the handle landing (pixels) of %s" % name)
    return problems


def gesture_problems(label, left, right):
    """同一个抓取手势在两种预览下写出的东西必须逐位相同；而画的那一批字节必须不同。

    left / right = 一次真跑的读数：{词: 值}。判的是**点名的那几样**，不是整份报告。
    """
    problems = []
    for key in ("handle", "pivot", "axes", "amount", "edit_after_sha256", "product_sha256", "wrote_edit"):
        was, now = left.get(key), right.get(key)
        if was != now:
            problems.append("%s: %s = %r under one preview while %r under the other (%s vs %s)"
                            % (label, key, was, now, left.get("preview"), right.get("preview")))
    if not left.get("product_sha256") or not right.get("product_sha256"):
        problems.append("%s: one of the two arms wrote no product at all (this comparison would be 'nothing"
                        " happened' twice): %r / %r"
                        % (label, left.get("product_sha256"), right.get("product_sha256")))
    if left.get("assembly_digest") == right.get("assembly_digest"):
        problems.append("%s: the bytes the window would draw are the SAME in both previews (%s): the two"
                        " worlds did not diverge, so 'the edit's bytes agree' means nothing"
                        % (label, left.get("assembly_digest")))
    return problems


def panel_problems(label, left, right):
    """属性面板那一次编辑：产物与摘要逐位相同；而画的那一批字节必须不同。"""
    problems = []
    #   编辑数据那一格由**点名**求（digest 那条请求）：两条臂各求一次，两次必须逐位相同 ——
    #   两处读到的都是同一份编辑数据的 64 位。
    for key in ("product_sha256", "product_bytes", "edit_digest", "edit_bone", "edit_frame"):
        was, now = left.get(key), right.get(key)
        if was != now:
            problems.append("%s: %s = %r under one preview while %r under the other (%s vs %s)"
                            % (label, key, was, now, left.get("preview"), right.get("preview")))
    if not left.get("product_sha256"):
        problems.append("%s: this edit produced no product bytes at all (nothing was written): %r"
                        % (label, left.get("product_sha256")))
    if left.get("assembly_digest") == right.get("assembly_digest"):
        problems.append("%s: the bytes the viewport would upload are the SAME in both previews (%s): the two"
                        " worlds did not diverge, so this comparison means nothing"
                        % (label, left.get("assembly_digest")))
    return problems


def source_files():
    """src/ 下每一个 .cpp / .h 的源码（判"只有一处"时读的是全仓）。"""
    out = {}
    for folder, _dirs, names in os.walk(os.path.join(ROOT, "src")):
        for name in sorted(names):
            if not name.endswith((".cpp", ".h")):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as handle:
                out[os.path.relpath(path, ROOT).replace("\\", "/")] = handle.read()
    return out


def slice_body(text, head, stop):
    """那一段（头到下一个出现 stop 的地方）；找不到就是 None。"""
    start = text.find(head)
    if start < 0:
        return None
    finish = text.find(stop, start + len(head))
    return text[start:] if finish < 0 else text[start:finish]


def host_bodies(session_source):
    """这一族里读姿态的那几个函数各自的段（头到下一个头）。"""
    positions = [(session_source.find(head), name) for name, head in HOST_HEADS]
    bodies = {}
    for at, name in positions:
        if at < 0:
            bodies[name] = None
            continue
        following = [position for position, _ in positions if position > at]
        finish = min(following) if following else len(session_source)
        bodies[name] = session_source[at:finish]
    return bodies


def one_pass_problems(sources):
    """编辑读的那一份姿态在源码上**只有一处**吗？而那一遍**没有给骨头分类**吗？（空 = 一致）

    sources = {相对路径: 源码}。这一条判的是**结构**：读数上不可见 —— 只搬一半（起拖搬了、手柄命中
    没搬）不会有任何行为判据变红，所以"只有一处"只能从源码上判。反证见那几条用例。
    """
    problems = []
    session = "".join(sources.get(path, "") for path in GIZMO_HALVES)
    evaluator = sources.get("src/eval/skeleton_evaluator.cpp", "")
    header = sources.get("src/eval/skeleton_evaluator.h", "")

    #   ① 编辑那一侧只有**一个**入口，而且它读的就是"物理写回之前那一遍"。
    if session.count(EDIT_ENTRY) != 1:
        problems.append("this family defines the edit-side entry of the pose %d time(s) (expected exactly"
                        " one: %r)" % (session.count(EDIT_ENTRY), EDIT_ENTRY))
    if session.count(EDIT_READ) != 1:
        problems.append("this family reads %r %d time(s) (expected exactly one: that entry is the only"
                        " place that says WHICH pass the edit reads)" % (EDIT_READ, session.count(EDIT_READ)))
    bodies = host_bodies(session)
    missing = [name for name in EDIT_HOSTS + DRAWN_HOSTS if bodies.get(name) is None]
    if missing:
        problems.append("these functions cannot be located in gizmo_session.cpp any more: %s (did one of them"
                        " move or get renamed?)" % ", ".join(sorted(missing)))
        return problems
    #   ② 五个编辑侧的读点，各一处，都在点名的那几个函数体里。
    for host in EDIT_HOSTS:
        count = bodies[host].count(EDIT_CALL)
        if count != 1:
            problems.append("this family's %s reads the edit pose %d time(s) (expected exactly one: the"
                            " handle's pivot/basis in begin_drag, the same in hit_test - the two places the grab"
                            " path goes through - and the key-space numbers of keypose / the panel)"
                            % (host, count))
    strays = [host for host, body in sorted(bodies.items()) if host not in EDIT_HOSTS and EDIT_CALL in body]
    if strays:
        problems.append("this family reads the edit pose from %s: the only places allowed are %s"
                        % (", ".join(strays), ", ".join(EDIT_HOSTS)))
    #   ③ 画的那一份只许在点名的那三处被读：它们说的都是"你看见的那份"（骨在哪一像素、姿态摘要、
    #      拾取那一下按像素找骨）。别处再读一次，就是编辑那一侧漏了一处。
    if session.count(DRAWN_CALL) != len(DRAWN_HOSTS):
        problems.append("this family reads the drawn pass (%r) %d time(s) (expected exactly %d: %s -"
                        " every other pose read in this file is the edit side)"
                        % (DRAWN_CALL, session.count(DRAWN_CALL), len(DRAWN_HOSTS), ", ".join(DRAWN_HOSTS)))
    for host in DRAWN_HOSTS:
        if bodies[host].count(DRAWN_CALL) < 1:
            problems.append("the drawn pass is not read from %s any more: that function describes what you SEE"
                            " (the drawn pose), so it must read %r" % (host, DRAWN_CALL))
    for host, body in sorted(bodies.items()):
        if host not in DRAWN_HOSTS and DRAWN_CALL in body:
            problems.append("gizmo_session.cpp's %s reads the drawn pass (%r): the edit side must read the pose"
                            " from before physics writes back, not the one the picture is drawn from"
                            % (host, DRAWN_CALL))
    #   ④ 那一遍本身：访问器只有一份声明，两遍共用**同一处**收集。
    if header.count(ACCESSOR) != 1:
        problems.append("skeleton_evaluator.h names %r %d time(s) (expected exactly one: the declaration of the"
                        " accessor that says WHICH pass the edit reads)" % (ACCESSOR, header.count(ACCESSOR)))
    if evaluator.count(COLLECT_ENTRY) != 1:
        problems.append("skeleton_evaluator.cpp defines the shared collection %d time(s) (expected exactly one:"
                        " both passes are collected by it)" % evaluator.count(COLLECT_ENTRY))
    if evaluator.count(COLLECT_CALL) != 4:
        problems.append("skeleton_evaluator.cpp calls the shared collection %d time(s) (expected exactly four:"
                        " the definition plus the three places that fill a pass - the write-back half, and the two"
                        " frames that take the pose before the write-back, evaluate() and"
                        " republish_after_physics())" % evaluator.count(COLLECT_CALL))
    if evaluator.count(BONE_COLLECT_CALL) != 1:
        problems.append("skeleton_evaluator.cpp collects a bone pass %d time(s) (expected exactly one: %r) - a"
                        " second one is where a per-bone policy would live"
                        % (evaluator.count(BONE_COLLECT_CALL), BONE_COLLECT_CALL))
    #   ⑤ 不给骨头分类：那两处收集逐骨**一条判据都没有**（两遍收的是同一批骨、同一批字段）。
    collect_body = slice_body(evaluator, COLLECT_ENTRY, "\n}")
    bone_body = slice_body(evaluator, RUNTIME_COLLECT, "\n    }")
    if collect_body is None:
        problems.append("the body of the shared collection cannot be located in skeleton_evaluator.cpp")
    else:
        hits = [token for token in CLASSIFY_TOKENS if token in collect_body]
        if hits:
            problems.append("the shared collection (%r) carries %s: it must collect the same bones, field for"
                            " field, for both passes - a per-bone test or a bone-name table here IS the"
                            " classification ADR-0036 forbids" % (COLLECT_ENTRY, ", ".join(hits)))
    if bone_body is None:
        problems.append("the body of the per-bone collection (%r) cannot be located in skeleton_evaluator.cpp"
                        % RUNTIME_COLLECT)
    else:
        hits = [token for token in CLASSIFY_TOKENS if token in bone_body]
        if hits:
            problems.append("the per-bone collection (%r) carries %s: every bone of the model goes into both"
                            " passes (the world is what differs, not the membership)"
                            % (RUNTIME_COLLECT, ", ".join(hits)))
    return problems


# ---------------------------------------------------------------- 判据


#: 几何那三台臂只跑一次：两个判据类共用同一批读数（手势那一条要用的像素就是它交出来的落点）。
#: 七台窗口进程 = 这三台 + 同一个抓取手势的两台 + 属性面板的两台；没有第八台。
GEOMETRY_ARMS = {}


def geometry_arms():
    """跑一次那三台臂（**同一个 op 串**），交回 {臂名: (进程, 报告)}；再问就是同一批读数。"""
    if not GEOMETRY_ARMS:
        os.makedirs(TMP, exist_ok=True)
        ops = [DIVERGE_OP, DRAWN_POSE_OP]
        for bone in SAMPLED_BONES:
            ops += ["select:%d" % bone, "hit:translate:%d,%d" % HIT_PIXEL]
        for arm, profile, preview in (("stable/export", WITH_WORLD, EXPORT),
                                      ("stable/real-time", WITH_WORLD, REAL_TIME),
                                      ("none/export", NO_WORLD, EXPORT)):
            proc, document = gizmo_dump("geometry-" + arm.replace("/", "-"), ops, profile, preview)
            if proc.returncode != 0 or document is None:
                raise AssertionError("the geometry arm %s did not run (rc=%d): %s"
                                     % (arm, proc.returncode, fold(text_of(proc))))
            GEOMETRY_ARMS[arm] = (proc, document)
            print("[T116] %s: pivots=%s drawn=%s"
                  % (arm, pivots_of(document),
                     [drawn_heads_of(document).get(bone) for bone in SAMPLED_BONES]))
    return GEOMETRY_ARMS


class TheHandleReadsThePoseBeforePhysicsTest(unittest.TestCase):
    """手柄落点 / 枢轴 / 命中测试取的是**物理写回之前**那一遍。

    三台臂、**同一串** op：--profile stable 的两种预览 + --profile none（没有世界那一档，它同时就是
    "物理写回之前那一遍"的独立参照：那一档里两遍是同一份）。
    """

    @classmethod
    def setUpClass(cls):
        cls.ops = [DIVERGE_OP, DRAWN_POSE_OP]
        cls.arms = geometry_arms()

    def arm(self, name):
        return self.arms[name][1]

    # ---- 判据 ----

    def test_the_two_previews_land_the_handle_on_the_same_pose(self):
        problems = handle_pose_problems("the two previews", {
            "the export preview": (pivots_of(self.arm("stable/export")), screens_of(self.arm("stable/export"))),
            "the real-time preview": (pivots_of(self.arm("stable/real-time")),
                                      screens_of(self.arm("stable/real-time")))})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_pose_is_the_one_before_physics_writes_back(self):
        #   没有世界那一档里两遍本来就是同一份 ⇒ 它读到的就是"物理写回之前那一遍"的独立参照。
        for arm in ("stable/export", "stable/real-time"):
            with self.subTest(arm=arm):
                problems = handle_pose_problems("the %s arm" % arm, {
                    "the %s arm" % arm: (pivots_of(self.arm(arm)), screens_of(self.arm(arm))),
                    "the no-world arm": (pivots_of(self.arm("none/export")),
                                         screens_of(self.arm("none/export")))})
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_worlds_really_diverged_and_the_handle_is_not_the_drawn_pose(self):
        #   控制组（这一族判据非空转的理由）：画的那一份在两种预览下**确实**不同，而手柄没有落在它上面。
        drawn = {arm: drawn_heads_of(self.arm(arm)) for arm in self.arms}
        differing = [bone for bone in SAMPLED_BONES
                     if drawn["stable/export"].get(bone) != drawn["stable/real-time"].get(bone)]
        self.assertTrue(differing,
                        "the two previews draw the same pose for every sampled bone (%s): this module's whole"
                        " scenario did not diverge, so its criteria would be vacuous"
                        % [drawn["stable/export"].get(bone) for bone in SAMPLED_BONES])
        for arm in ("stable/export", "stable/real-time"):
            with self.subTest(arm=arm):
                hits = hits_of(self.arm(arm))
                for index, bone in enumerate(SAMPLED_BONES):
                    if bone not in differing:
                        continue
                    self.assertNotEqual(list(hits[index]["pivot"]), drawn[arm].get(bone),
                                        "%s: the handle of bone #%d sits exactly on the pose the picture is drawn"
                                        " from (%s) - the edit is reading the pass physics wrote back"
                                        % (arm, bone, drawn[arm].get(bone)))

    def test_a_bone_physics_does_not_touch_is_bit_for_bit_the_drawn_pose(self):
        #   与物理无关的骨（读数判出来：物理写回没动过它 ⇒ 没有世界那一档与两种预览下都是同一个位置）
        #   在物理**开**的时候也必须落在画的那一份上、逐位相同 —— 也就是与改动前逐位相同。
        drawn = {arm: drawn_heads_of(self.arm(arm)) for arm in self.arms}
        untouched = [bone for bone in SAMPLED_BONES
                     if drawn["none/export"].get(bone) == drawn["stable/export"].get(bone)
                     and drawn["none/export"].get(bone) == drawn["stable/real-time"].get(bone)]
        self.assertTrue(untouched,
                        "not one of the sampled bones %s is left alone by physics (%s): then this criterion has"
                        " nothing to say (its premise is the reading, not a bone-name list)"
                        % (list(SAMPLED_BONES), [drawn["none/export"].get(bone) for bone in SAMPLED_BONES]))
        for arm in ("stable/export", "stable/real-time"):
            with self.subTest(arm=arm):
                hits = hits_of(self.arm(arm))
                for index, bone in enumerate(SAMPLED_BONES):
                    if bone not in untouched:
                        continue
                    self.assertEqual(list(hits[index]["pivot"]), drawn[arm].get(bone),
                                     "%s: bone #%d is left alone by physics yet its handle sits at %s while the"
                                     " picture is drawn from %s (with no world the two passes are the same pose, so"
                                     " this is the behaviour from before the change)"
                                     % (arm, bone, hits[index]["pivot"], drawn[arm].get(bone)))

    def test_no_world_means_the_handle_is_exactly_the_drawn_pose(self):
        #   物理关（--profile none / 空步进器）：两遍是同一份 ⇒ 手柄落在画的那一份上、逐位相同。
        document = self.arm("none/export")
        drawn = drawn_heads_of(document)
        hits = hits_of(document)
        self.assertTrue(hits, "the no-world arm ran no handle hit at all: %s"
                        % fold(text_of(self.arms["none/export"][0])))
        for index, bone in enumerate(SAMPLED_BONES):
            with self.subTest(bone=bone):
                self.assertEqual(list(hits[index]["pivot"]), drawn.get(bone),
                                 "with no world the handle of bone #%d sits at %s while the picture is drawn from"
                                 " %s: physics off must behave exactly as it did before (there the handle read the"
                                 " drawn pass, and the two passes are one)"
                                 % (bone, hits[index]["pivot"], drawn.get(bone)))

    def test_a_handle_that_is_not_the_drawn_pose_turns_that_criterion_red(self):
        #   反证：把真读数换成**画的那一份**（= 改动前的读数）⇒ 必须红，并点名它比的是哪两样。
        drawn = {arm: drawn_heads_of(self.arm(arm)) for arm in self.arms}
        moved = [bone for bone in SAMPLED_BONES
                 if drawn["stable/export"].get(bone) != drawn["stable/real-time"].get(bone)]
        self.assertTrue(moved, "the two previews do not move any sampled bone: this counter-evidence has no"
                               " material on this machine")
        bone = moved[0]
        index = SAMPLED_BONES.index(bone)
        control = handle_pose_problems("the two previews", {
            "the export preview": (pivots_of(self.arm("stable/export")), screens_of(self.arm("stable/export"))),
            "the real-time preview": (pivots_of(self.arm("stable/real-time")),
                                      screens_of(self.arm("stable/real-time")))})
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = pivots_of(self.arm("stable/export"))
        self.assertNotEqual(list(broken[index]), drawn["stable/export"].get(bone))
        broken[index] = drawn["stable/export"].get(bone)
        problems = handle_pose_problems("the two previews", {
            "the export preview": (broken, screens_of(self.arm("stable/export"))),
            "the real-time preview": (pivots_of(self.arm("stable/real-time")),
                                      screens_of(self.arm("stable/real-time")))})
        self.assertTrue(problems, "a handle that sits on the drawn pose is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("bone #%d" % bone, joined)
        self.assertIn("the pivot of", joined)

    def test_a_handle_that_left_the_drawn_pose_turns_the_no_world_criterion_red(self):
        #   反证（另一条）：与"物理关 ⇒ 落在画的那一份上"相反的读数必须红并点名是哪一根骨、哪两份读数。
        document = self.arm("none/export")
        drawn = drawn_heads_of(document)
        hits = hits_of(document)
        bone = SAMPLED_BONES[0]
        index = SAMPLED_BONES.index(bone)
        self.assertEqual(list(hits[index]["pivot"]), drawn.get(bone), "the control arm is red to begin with")
        drifted = [hits[index]["pivot"][0] + 1.0] + list(hits[index]["pivot"][1:])
        self.assertNotEqual(drifted, list(hits[index]["pivot"]))
        problems = same_pose_problems("with no world, bone #%d" % bone, drifted, drawn.get(bone),
                                      "the handle", "the drawn pose")
        self.assertTrue(problems, "a handle that drifted off the drawn pose is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("the handle", joined)
        self.assertIn("the drawn pose", joined)


class TheSameGestureWritesTheSameBytesTest(unittest.TestCase):
    """两种预览下**同一个抓取手势**写出的字节逐位相同，而画的那一批字节照样不同。

    手势是点名的（select:骨 + grab:）：那一路上既走起拖那一处（枢轴 / 局部空间的基 / 起手变换），也走
    手柄命中那一处（命中测试用的就是同一份枢轴与基）。像素取自报告自己交出来的落点（--profile stable
    --preview export 的 pivot_screen）—— 所以这一条判的是"同一根骨上的同一个手势"。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        #   像素与枢轴取自**几何那条路**上报告自己交出来的落点（同一根骨、同一串 op）：这里不另起窗口，
        #   否则这一族要多一台进程，而它量的是同一件事。
        index = SAMPLED_BONES.index(GRAB_BONE)
        document = geometry_arms()["stable/export"][1]
        screen = screens_of(document)[index]
        cls.pixel = (int(round(screen[0])), int(round(screen[1])))
        cls.pivot_of_the_handle = list(pivots_of(document)[index])
        cls.grab_op = "grab:translate:local:axis:0:%d,%d:%d,%d" % (
            cls.pixel[0], cls.pixel[1], cls.pixel[0] + GRAB_OFFSET[0], cls.pixel[1] + GRAB_OFFSET[1])
        cls.ops = [DIVERGE_OP, "select:%d" % GRAB_BONE, cls.grab_op]
        cls.arms = {}
        for preview in PREVIEWS:
            proc, doc = gizmo_dump("gesture-" + preview, cls.ops, WITH_WORLD, preview)
            if proc.returncode != 0 or doc is None:
                raise AssertionError("the grab arm of the %s preview did not run (rc=%d): %s"
                                     % (preview, proc.returncode, fold(text_of(proc))))
            cls.arms[preview] = (proc, doc)
        for preview in PREVIEWS:
            print("[T116] grab under %s: %s" % (preview, json.dumps(cls.reading(preview), sort_keys=True)))

    @classmethod
    def reading(cls, preview):
        document = cls.arms[preview][1]
        gesture = gestures_of(document)
        if gesture is None:
            return {"preview": preview}
        edit = gesture.get("edit") or {}
        hit = gesture.get("handle_hit") or {}
        return {"preview": preview,
                "handle": hit.get("handle") or "",
                "pivot": list(hit.get("pivot") or []),
                "axes": axes_of(hit) if hit.get("candidates") else {},
                "amount": gesture.get("amount"),
                "edit_after_sha256": edit.get("after_sha256") or "",
                "product_sha256": edit.get("product_sha256") or "",
                "wrote_edit": bool(edit.get("wrote_edit")),
                "assembly_digest": assembly_digest_of(document)}

    def test_the_grab_gesture_really_grabbed_a_handle_and_wrote_a_key(self):
        for preview in PREVIEWS:
            with self.subTest(preview=preview):
                reading = self.reading(preview)
                self.assertTrue(reading.get("handle"),
                                "under %s the grab grabbed no handle at all: %s"
                                % (preview, fold(text_of(self.arms[preview][0]))))
                self.assertTrue(reading.get("wrote_edit"),
                                "under %s the gesture wrote nothing: the edit block says %r"
                                % (preview, (gestures_of(self.arms[preview][1]) or {}).get("edit")))

    def test_the_same_gesture_writes_the_same_bytes_in_both_previews(self):
        problems = gesture_problems("the same grab gesture", self.reading(EXPORT), self.reading(REAL_TIME))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_gesture_reads_the_pose_before_physics_writes_back(self):
        for preview in PREVIEWS:
            with self.subTest(preview=preview):
                problems = same_pose_problems("the %s grab" % preview, self.reading(preview).get("pivot"),
                                              self.pivot_of_the_handle, "the handle it grabbed with",
                                              "the handle's landing place")
                self.assertEqual(problems, [], "\n".join(problems))

    def test_reverting_one_arm_to_its_old_reading_turns_that_criterion_red(self):
        #   反证：喂一份"改动前"的读数（枢轴落在物理写回之后那一份上 ⇒ 轴与量都不一样）⇒ 必须红，
        #   并点名它比的是哪两样、是哪一份预览。
        left, right = self.reading(EXPORT), self.reading(REAL_TIME)
        control = gesture_problems("the same grab gesture", left, right)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = dict(right)
        broken["pivot"] = list(left["pivot"][:1]) + [left["pivot"][1] + 0.5] + list(left["pivot"][2:])
        broken["amount"] = (right.get("amount") or 0.0) + 1.0
        problems = gesture_problems("the same grab gesture", left, broken)
        self.assertTrue(problems, "a gesture that landed somewhere else is still judged as the same edit")
        joined = "\n".join(problems)
        self.assertIn("pivot", joined)
        self.assertIn("amount", joined)
        self.assertIn(REAL_TIME, joined)

    def test_two_previews_that_draw_the_same_bytes_turn_the_divergence_premise_red(self):
        #   反证（控制组那条）：两条臂画出来的字节一样 ⇒ "编辑写出的字节一样"这句话就没意义了。
        left, right = self.reading(EXPORT), self.reading(REAL_TIME)
        broken = dict(right)
        broken["assembly_digest"] = left["assembly_digest"]
        problems = gesture_problems("the same grab gesture", left, broken)
        self.assertTrue(problems, "two arms that draw the same bytes are still judged as two worlds")
        self.assertIn("did not diverge", "\n".join(problems))


class ThePanelEditWritesTheSameBytesTest(unittest.TestCase):
    """属性面板那一次编辑（脚本入口上的 edit_pose）：两种预览下写出的字节逐位相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        script = os_path("panel-script.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(PANEL_SCRIPT)
        cls.arms = {}
        for preview in PREVIEWS:
            proc = run_gui("python", "--script", script, "--model", require_miku(),
                           "--motion", require_lamb(), "--preview", preview)
            cells = panel_cells(proc)
            if proc.returncode != 0 or cells is None:
                raise AssertionError("the panel arm of the %s preview did not run (rc=%d): %s"
                                     % (preview, proc.returncode, fold(text_of(proc))))
            cells["preview"] = preview
            cls.arms[preview] = (proc, cells)
        for preview in PREVIEWS:
            print("[T116] panel edit under %s: %s" % (preview,
                                                      json.dumps(cls.arms[preview][1], sort_keys=True)))

    def reading(self, preview):
        return self.arms[preview][1]

    def test_the_same_panel_edit_writes_the_same_bytes_in_both_previews(self):
        problems = panel_problems("the same panel edit", self.reading(EXPORT), self.reading(REAL_TIME))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_edit_really_landed_on_the_bone_this_module_names(self):
        for preview in PREVIEWS:
            with self.subTest(preview=preview):
                reading = self.reading(preview)
                self.assertEqual(reading.get("edit_frame"), FRAME)
                self.assertEqual(reading.get("assembly_frame"), FRAME)
                self.assertTrue(reading.get("product_sha256"),
                                "under %s the panel edit produced no product at all" % preview)

    def test_a_panel_edit_that_wrote_other_bytes_turns_that_criterion_red(self):
        left, right = self.reading(EXPORT), self.reading(REAL_TIME)
        control = panel_problems("the same panel edit", left, right)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = dict(right)
        broken["product_sha256"] = "0" * 64
        problems = panel_problems("the same panel edit", left, broken)
        self.assertTrue(problems, "two different products are still judged as the same edit")
        joined = "\n".join(problems)
        self.assertIn("product_sha256", joined)
        self.assertIn(EXPORT, joined)


class TheEditReadsOnePosePassTest(unittest.TestCase):
    """结构声明：编辑读的那一份姿态**只有一处**说了算，而那一遍**没有给骨头分类**。

    这一条判的是源码（src/），因为它在读数上不可见：只搬一半（起拖搬了、手柄命中那一处没搬）不会有任何
    行为判据变红 —— 抓取那条路今天两处都走，而两处各读各的正好会让手柄落在两个地方。反证在下面几条用例
    里：把两处中的任意一处换回"画的那一份" ⇒ 红并点名是哪个函数；给收集那一遍加一条逐骨判据 ⇒ 红并点名
    是哪个词；别处再读一次编辑那一份 ⇒ 红并点名那一处落在哪个函数里。
    """

    def test_the_edit_pose_has_one_entry_and_one_pass(self):
        problems = one_pass_problems(source_files())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_moving_one_half_of_the_duplicate_back_turns_that_criterion_red(self):
        #   反证①：两处里任意一处换回"画的那一份"（只搬一半）⇒ 红，并点名是哪个宿主函数。
        control = one_pass_problems(source_files())
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        for host in ("begin_drag", "hit_test"):
            with self.subTest(host=host):
                sources = source_files()
                session = sources["src/session/gizmo_session_ops.cpp"]
                head = dict(HOST_HEADS)[host]
                at = session.find(head)
                self.assertTrue(at >= 0, "the host %s cannot be located any more" % host)
                inside = session.find(EDIT_CALL, at)
                self.assertTrue(inside >= 0, "this counter-evidence has no material on this machine")
                sources["src/session/gizmo_session_ops.cpp"] = (session[:inside] + DRAWN_CALL
                                                        + session[inside + len(EDIT_CALL):])
                problems = one_pass_problems(sources)
                self.assertTrue(problems, "a half-moved duplicate (%s) is still judged as one place" % host)
                self.assertIn(host, " ".join(problems))

    def test_a_third_place_reading_the_edit_pose_turns_that_criterion_red(self):
        #   反证②：别处再读一次编辑那一份 ⇒ 红，并点名那一处落在哪个函数里。
        sources = source_files()
        session = sources["src/session/gizmo_session_ops.cpp"]
        marker = "GizmoOpResult GizmoSession::run_hit_op(const GizmoOp &op, int index) {\n"
        self.assertIn(marker, session, "the function this counter-evidence injects into moved")
        sources["src/session/gizmo_session_ops.cpp"] = session.replace(
            marker, marker + "    const auto &extra = " + EDIT_CALL + ";\n", 1)
        problems = one_pass_problems(sources)
        self.assertTrue(problems, "a third place reading the edit pose is still judged as one place")
        self.assertIn("run_hit_op", " ".join(problems))

    def test_a_drawn_pass_read_left_in_an_edit_host_turns_that_criterion_red(self):
        #   反证③：编辑那一侧（这里用 begin_drag）再读一次"画的那一份" ⇒ 红，并点名那个函数。
        sources = source_files()
        session = sources["src/session/gizmo_session_ops.cpp"]
        marker = "    drag_request_.pivot = world_translation(pose.world);\n"
        self.assertIn(marker, session, "the pivot line this counter-evidence injects next to moved")
        sources["src/session/gizmo_session_ops.cpp"] = session.replace(
            marker, "    const auto &drawn = " + DRAWN_CALL + ";\n" + marker, 1)
        problems = one_pass_problems(sources)
        self.assertTrue(problems, "a drawn-pass read left in begin_drag is still judged as fine")
        joined = " ".join(problems)
        self.assertIn("begin_drag", joined)
        self.assertIn("the drawn pass", joined)

    def test_a_per_bone_classification_in_the_collection_turns_that_criterion_red(self):
        #   反证④：给那一遍加一条逐骨判据（"物理写回的骨跳过"那一类）⇒ 红，并点名是哪个词。
        sources = source_files()
        evaluator = sources["src/eval/skeleton_evaluator.cpp"]
        marker = "        BonePose& pose = out[i];\n"
        self.assertIn(marker, evaluator, "the per-bone collection's loop body moved")
        sources["src/eval/skeleton_evaluator.cpp"] = evaluator.replace(
            marker, marker + "        if (state[i].has_physics_world) continue;\n", 1)
        problems = one_pass_problems(sources)
        self.assertTrue(problems, "a per-bone classification inside the one collection is still judged fine")
        self.assertIn("has_physics_world", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)

