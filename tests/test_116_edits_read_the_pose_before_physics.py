#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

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
CLI = os.path.join(ROOT, "build", "mmdm.exe")

EXPORT = "export"
REAL_TIME = "real-time"
PREVIEWS = (EXPORT, REAL_TIME)
NO_WORLD = "none"
WITH_WORLD = "stable"

DIVERGE_OP = "setkey:\u30bb\u30f3\u30bf\u30fc:6:0.5,1.5,2.5:0,0,0.0871557,0.9961947"
DRAWN_POSE_OP = "pick:1,1"
FRAME = 6
HIT_PIXEL = (640, 300)
SAMPLED_BONES = (2, 19, 128, 138, 153)

GRAB_BONE = 128
GRAB_OFFSET = (60, 40)

PANEL_BONE = 128
PANEL_COMPONENT = "py"
PANEL_VALUE = 1.0

INJECTIONS = ("MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS",
              "MMDM_GIZMO_HIT_NEAREST")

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

GIZMO_HALVES = ("src/session/gizmo_session.cpp", "src/session/gizmo_session_ops.cpp")

EDIT_HOSTS = ("begin_drag", "hit_request", "run_keypose_op", "pose_fields", "edit_pose_component")
DRAWN_HOSTS = ("project_bone_pixel", "pose_digest_at", "press")
HOST_HEADS = (("project_bone_pixel", "GizmoSession::BonePixelProjection GizmoSession::project_bone_pixel(int bone)"),
              ("pose_digest_at", "std::string GizmoSession::pose_digest_at("),
              ("press", "GizmoOpResult GizmoSession::press(float px, float py)"),
              ("begin_drag", "bool GizmoSession::begin_drag("),
              ("hit_request", "bool GizmoSession::hit_request("),
              ("hit_test", "GizmoHandleHit GizmoSession::hit_test("),
              ("run_keypose_op", "GizmoOpResult GizmoSession::run_keypose_op("),
              ("pose_fields", "GizmoPoseFields GizmoSession::pose_fields("),
              ("edit_pose_component", "GizmoOpResult GizmoSession::edit_pose_component("),
              ("run_hit_op", "GizmoOpResult GizmoSession::run_hit_op("))
EDIT_CALL = "edit_pose_pass(timeline())"
EDIT_ENTRY = "const std::vector<ModelEvaluation> &edit_pose_pass(TimelineSession &session) {"
EDIT_READ = "session.evaluator().poses_before_write_back()"
ACCESSOR = "poses_before_write_back"
DRAWN_CALL = "timeline().evaluator().results()"
COLLECT_ENTRY = "void collect_poses(std::vector<Runtime>& runtimes,"
COLLECT_CALL = "collect_poses("
BONE_COLLECT_CALL = "runtimes[i].collect("
RUNTIME_COLLECT = "void collect(std::vector<BonePose>& out) const {"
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
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing (the gizmo reading is an operator of the command line"
                                " program now); build it: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def gizmo_dump(tag, ops, profile, preview):
    path = os_path(tag + ".json")
    rm(path)
    argv = ["gizmo_dump", "--output", path, "--model", require_miku(), "--motion", require_lamb(),
            "--profile", profile, "--preview", preview, "--frame", str(FRAME)]
    for op in ops:
        argv += ["--op", op]
    proc = run_cli(*argv)
    document = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    return proc, document




def results_of(document):
    if not isinstance(document, dict):
        return []
    return [result for result in (document.get("results") or []) if isinstance(result, dict)]


def hits_of(document):
    return [result["handle_hit"] for result in results_of(document) if result.get("kind") == "hit"]


def drawn_heads_of(document):
    for result in results_of(document):
        if result.get("kind") == "pick" and result.get("candidates"):
            return {candidate["bone"]: list(candidate["head"]) for candidate in result["candidates"]}
    return {}


def pivots_of(document):
    return [list(hit["pivot"]) for hit in hits_of(document)]


def screens_of(document):
    return [list(hit["pivot_screen"]) for hit in hits_of(document)]


def axes_of(hit):
    return {candidate["name"]: list(candidate["axis"]) for candidate in hit["candidates"]}


def gestures_of(document):
    for result in reversed(results_of(document)):
        if result.get("kind") in ("grab", "drag"):
            return result
    return None


def assembly_digest_of(document):
    if not isinstance(document, dict):
        return ""
    return str((document.get("upload_after") or {}).get("digest") or "")


def panel_line(stdout):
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




def same_pose_problems(label, left, right, left_name, right_name):
    if left is None or right is None:
        return ["%s: %s is %r while %s is %r (this comparison needs both of them)"
                % (label, left_name, left, right_name, right)]
    if list(left) != list(right):
        differing = [index for index in range(min(len(left), len(right))) if left[index] != right[index]]
        return ["%s: %s = %s while %s = %s (they differ at component(s) %s)"
                % (label, left_name, json.dumps(list(left)), right_name, json.dumps(list(right)), differing)]
    return []


def handle_pose_problems(label, arms):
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
    problems = []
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
    start = text.find(head)
    if start < 0:
        return None
    finish = text.find(stop, start + len(head))
    return text[start:] if finish < 0 else text[start:finish]


def host_bodies(session_source):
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
    problems = []
    session = "".join(sources.get(path, "") for path in GIZMO_HALVES)
    evaluator = sources.get("src/eval/skeleton_evaluator.cpp", "")
    header = sources.get("src/eval/skeleton_evaluator.h", "")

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
    for host in EDIT_HOSTS:
        count = bodies[host].count(EDIT_CALL)
        if count != 1:
            problems.append("this family's %s reads the edit pose %d time(s) (expected exactly one: the"
                            " handle's pivot/basis in begin_drag, the same in hit_request - the one request both"
                            " the hit test and the drawn handle are built from - and the key-space numbers of"
                            " keypose / the panel)" % (host, count))
    strays = [host for host, body in sorted(bodies.items()) if host not in EDIT_HOSTS and EDIT_CALL in body]
    if strays:
        problems.append("this family reads the edit pose from %s: the only places allowed are %s"
                        % (", ".join(strays), ", ".join(EDIT_HOSTS)))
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




GEOMETRY_ARMS = {}


def geometry_arms():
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

    @classmethod
    def setUpClass(cls):
        cls.ops = [DIVERGE_OP, DRAWN_POSE_OP]
        cls.arms = geometry_arms()

    def arm(self, name):
        return self.arms[name][1]


    def test_the_two_previews_land_the_handle_on_the_same_pose(self):
        problems = handle_pose_problems("the two previews", {
            "the export preview": (pivots_of(self.arm("stable/export")), screens_of(self.arm("stable/export"))),
            "the real-time preview": (pivots_of(self.arm("stable/real-time")),
                                      screens_of(self.arm("stable/real-time")))})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_pose_is_the_one_before_physics_writes_back(self):
        for arm in ("stable/export", "stable/real-time"):
            with self.subTest(arm=arm):
                problems = handle_pose_problems("the %s arm" % arm, {
                    "the %s arm" % arm: (pivots_of(self.arm(arm)), screens_of(self.arm(arm))),
                    "the no-world arm": (pivots_of(self.arm("none/export")),
                                         screens_of(self.arm("none/export")))})
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_worlds_really_diverged_and_the_handle_is_not_the_drawn_pose(self):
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

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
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
        left, right = self.reading(EXPORT), self.reading(REAL_TIME)
        broken = dict(right)
        broken["assembly_digest"] = left["assembly_digest"]
        problems = gesture_problems("the same grab gesture", left, broken)
        self.assertTrue(problems, "two arms that draw the same bytes are still judged as two worlds")
        self.assertIn("did not diverge", "\n".join(problems))


class ThePanelEditWritesTheSameBytesTest(unittest.TestCase):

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


if __name__ == "__main__":
    unittest.main(verbosity=2)

