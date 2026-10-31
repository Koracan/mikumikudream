#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：控制器进得了行模型、点得中、拖得动、撤销得掉。

判据只判产品面：结构视图那一份读数（row_model 的 rows / controller_rows）、视口那条路（gizmo_dump 推按键与
指针，读回选中、残差、姿态水印、撤销栈），以及会话自报的几格计数。期望值来自资产与票面：
样机 arms-without-ik.pmx 的四条控制器（票 05 的命名规则 left_arm_ik / left_elbow_pole / 右同构）、
"残差 <= 1e-4 m"（票面）、"骨型控制器不镜像进控制器组"（0029 + 票面）。

一、读数报出「控制器有几行、分别是谁」，与生成出来的数量一致。
二、视口里点控制器画出来的那一块，选中的就是它；点骨选中的是骨（画的那一档形状与点的那一档是同一处定义）。
三、拖动控制器后末端残差 <= 1e-4 m（产品自报，与 internal_ik 的 residual 同一条读数），从视口这条路走。
四、拖过之后回车落一个键：driven_frames 0 -> 1；Esc 丢掉候选、动作不变（没有键、没有撤销项、姿态回到拖之前）。
五、一次拖拽一次撤销：撤销之后 driven_frames 回 0、姿态水印回到拖之前那一份、一次一个 delta。
六、骨型控制器在控制器组里不出现第二行（同名的一根骨仍然只是一行骨）。

反证打在哪几条上，逐条在用例里点名：把骨名那条轨道也当成控制器行（读数的拷贝）、
把"画出来的"那一侧丢掉控制器（读数的拷贝：控制器标记数写成 0，而点得中的候选还是四份）、
把残差那一格改大（产品读数的拷贝）。改的都是判据的输入，仓里的字节一个字都不动。

判不了什么，先写清楚：
- 控制器标记的像素形状（菱形）没有判：那一层只在 gpu 渲染器里落笔，判像素要一次窗口模块的离屏帧；
  这里判的是"画出来的那一份事实"与"点得中的那一份候选"是同一个数（圆心、半径、形状，同一处定义）。
- 撤销之后"键回到拖之前"读的是 driven_frames（它就是「这一帧有没有那个控制器的键」）；
  键的字节本身住在工程文件里，这条路上没有第二个出口。
- 折叠成 FK 属于票 07；这里只判预览这一半真的把链解出来了。
"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
WORK = tmp_root.tmp_dir("t243-controllers-grabbable")

FRAME = 20
VIEWPORT = "1280x800"
TOLERANCE_METRES = 1e-4
# 票 05 的命名规则：左右各一个目标与一个极向量。
CONTROLLERS = ("left_arm_ik", "left_elbow_pole", "right_arm_ik", "right_elbow_pole")
GOAL = "left_arm_ik"
DRAG_GOAL = "left_arm_ik"
BONE_TYPED = "左足ＩＫ"
# 拖拽的像素：沿着世界 X 走 20 个像素（样机的相机默认距离 -45、fov 30）。
DRAG_PIXELS = 20.0
# 骨与控制器标记之间的最小间隔：判"点骨选中的是骨"时用的那根骨要与每个控制器都分得开。
APART = 20.0
# 画与点这一对：产品自报的标记半径就是拾取用的那个数。
MARKER_RADIUS = 7.5


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def run_cli(*argv):
    if not os.path.isfile(MMDM):
        raise unittest.SkipTest("the product %s is missing; build it with: mise run build" % MMDM)
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def gizmo(name, ops, frame=FRAME):
    path = work(name)
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
            "--viewport-size", VIEWPORT, "--frame", str(frame)]
    for op in ops:
        argv += ["--op", op]
    proc = run_cli(*argv)
    if proc.returncode != 0:
        raise AssertionError("gizmo_dump refused %r (rc=%d): %s" % (ops, proc.returncode, fold(proc.stdout + proc.stderr)))
    if not os.path.isfile(path):
        raise AssertionError("gizmo_dump said ok and wrote no report at %r" % path)
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def ask(port, operator, **params):
    return entry_answer(port, operator, params)


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused (exit_code=%r): %s"
                             % (what, answer.get("exit_code"), fold(answer.get("text"))))
    return answer


def row_document(port, what):
    answer = ran(ask(port, "row_model"), "row_model (%s)" % what)
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("row_model answered no data at all: %s" % fold(json.dumps(answer)))
    return data


def controller_rows(document):
    return [row for row in document.get("rows") or [] if row.get("kind") == "controller"]


def controller_row_problems(document, expected_names, bone_typed=None):
    """控制器那一组有几行、分别是谁、挂在哪个组下面，以及骨型控制器有没有第二行。"""
    problems = []
    rows = controller_rows(document)
    names = [row.get("name", "") for row in rows]
    if sorted(names) != sorted(expected_names):
        problems.append("the controller group holds %r, the session's controllers are %r"
                        % (sorted(names), sorted(expected_names)))
    if document.get("controller_rows") != len(names):
        problems.append("the reading counts %r controller row(s) and lists %d"
                        % (document.get("controller_rows"), len(names)))
    groups = [row for row in document.get("rows") or []
              if row.get("kind") == "group" and row.get("identity", "").startswith("group:controller")]
    if len(groups) != (1 if names else 0):
        problems.append("there are %d controller group(s) for %d controller row(s): the non-bone controllers are"
                        " one group of their own" % (len(groups), len(names)))
    for row in rows:
        if row.get("level") != 2:
            problems.append("%r sits at level %r, the controller rows are the group's children (level 2)"
                            % (row.get("name"), row.get("level")))
        if not groups or row.get("parent") != groups[0].get("identity"):
            problems.append("%r is parented to %r and the controller group is %r"
                            % (row.get("name"), row.get("parent"), groups[0].get("identity") if groups else None))
        if row.get("kind_text") == "bone":
            problems.append("%r is a controller row wearing the bone's kind text" % (row.get("name"),))
    if bone_typed is not None:
        twice = [row for row in rows if row.get("name") == bone_typed]
        if twice:
            problems.append("the bone-typed controller %r has %d row(s) of its own in the controller group: its value"
                            " lives in that bone's key, so it is only its bone row" % (bone_typed, len(twice)))
        bones = [row for row in document.get("rows") or []
                 if row.get("kind") == "bone" and row.get("name") == bone_typed]
        if len(bones) != 1:
            problems.append("the bone %r has %d bone row(s) (it must still be exactly one bone row)"
                            % (bone_typed, len(bones)))
    return problems


def candidates_of(result):
    return [one for one in result.get("candidates") or []]


def controller_candidates(document):
    for result in document.get("results") or []:
        controllers = [one for one in candidates_of(result) if one.get("controller")]
        if controllers:
            return controllers
    return []


def bone_candidates(document):
    out = []
    for result in document.get("results") or []:
        out.extend([one for one in candidates_of(result) if not one.get("controller")])
    return out


def probe(name):
    """一次探针：先把这个会话的控制器建起来，再在 (0,0) 上按一下。

    按下那一下答不出"选中了什么"，但那一条答案带着这一帧的全部候选（每根骨、每个控制器的标记圆心与半径）——
    判据要用的像素就是从这一份读数里取的，不是自己算投影。
    """
    document = gizmo("probe-%s.json" % name, ["controllers", "pick:0,0"])
    if not controller_candidates(document):
        raise AssertionError("this session draws no controller marker at all (its controller ops answered %r):"
                             " there is nothing to pick here"
                             % ([one.get("controller_names") for one in document["results"]],))
    return document


def marker_pixel(candidate):
    return (round(float(candidate["marker"][0]), 1), round(float(candidate["marker"][1]), 1))


def distance(one, other):
    return math.sqrt(sum((float(one[i]) - float(other[i])) ** 2 for i in range(3)))


def picked_problems(document, pixel, expected_controller=None, expected_bone=None):
    """在某个像素上按一下：选中的是控制器还是骨，命中的是不是画在那个像素上的那一个。"""
    problems = []
    result = document["results"][-1]
    if not result.get("picked"):
        problems.append("the press at %r picked nothing (%d candidate(s), %d hit(s))"
                        % (pixel, result.get("candidate_count"), result.get("hit_count")))
        return problems
    if expected_controller is not None:
        if result.get("controller") != expected_controller:
            problems.append("the press at %r selected %r, the marker drawn there is the controller %r"
                            % (pixel, result.get("controller") or (result.get("bone_name") or "nothing"),
                               expected_controller))
        if not result.get("picked_controller"):
            problems.append("the press at %r says it picked a controller and picked_controller is false" % (pixel,))
        if result.get("bone") != -1:
            problems.append("the press on the controller %r also reports bone #%r: a controller is not a bone"
                            % (expected_controller, result.get("bone")))
    if expected_bone is not None:
        if result.get("bone") != expected_bone:
            problems.append("the press at %r selected bone #%r / %r, the marker drawn there is bone #%d"
                            % (pixel, result.get("bone"), result.get("bone_name"), expected_bone))
        if result.get("picked_controller"):
            problems.append("the press at %r on bone #%d says it picked the controller %r"
                            % (pixel, expected_bone, result.get("controller")))
    return problems


def drawn_and_picked_problems(document):
    """画出来的那一份事实与点得中的那一份候选是同一条控制器、同一个圆心、同一个半径、同一档形状。"""
    problems = []
    drawn = None
    for result in document.get("results") or []:
        if result.get("kind") == "controllers":
            drawn = int(result.get("controller_markers") or 0)
            break
    if drawn is None:
        return ["the report holds no 'controllers' op, so there is no drawn count to compare with"]
    controllers = controller_candidates(document)
    if drawn != len(controllers):
        problems.append("%d controller marker(s) are drawn and %d controller candidate(s) can be picked: what is"
                        " painted and what is picked are not the same thing" % (drawn, len(controllers)))
    for one in controllers:
        if one.get("shape") != "diamond":
            problems.append("the controller %r is drawn as %r, and controllers have a shape of their own (diamond)"
                            % (one.get("name"), one.get("shape")))
        if abs(float(one.get("marker_reach")) - MARKER_RADIUS) > 1e-6:
            problems.append("the controller %r is picked within %r pixel(s) and every marker of this layer is %.1f"
                            % (one.get("name"), one.get("marker_reach"), MARKER_RADIUS))
    for one in bone_candidates(document):
        if one.get("shape") not in ("square", "circle"):
            problems.append("bone %r wears the shape %r, and bones have two shapes (square / circle)"
                            % (one.get("name"), one.get("shape")))
    return problems


def residual_problems(result, tolerance=TOLERANCE_METRES):
    """残差由产品自报：那几条来自控制器的约束里，解出来的最大残差与末端到目标的距离。"""
    problems = []
    ik = result.get("ik") or {}
    if not ik.get("ran"):
        problems.append("this frame ran no controller solve at all (%r)" % (ik.get("text"),))
        return problems
    if int(ik.get("solved") or 0) < 1:
        problems.append("not one controller constraint was solved on this frame: %r" % (ik.get("text"),))
        return problems
    worst = float(ik.get("residual") or 0.0)
    if worst > tolerance:
        problems.append("the product reports a maximum residual of %.9g m for this frame and the ticket allows"
                        " %.9g m: %r" % (worst, tolerance, ik.get("text")))
    for chain in ik.get("chains") or []:
        if not chain.get("applied"):
            continue
        gap = distance(chain.get("end") or (0, 0, 0), chain.get("goal") or (0, 0, 0))
        if gap > tolerance:
            problems.append("the chain of %r ends %.9g m away from its goal (reported residual %.9g) and the ticket"
                            " allows %.9g m" % (chain.get("constraint"), gap, float(chain.get("residual") or 0.0),
                                                tolerance))
        if chain.get("outcome") != "converged":
            problems.append("the chain of %r reports %r, and a reachable goal is converged"
                            % (chain.get("constraint"), chain.get("outcome")))
    return problems


def key_landed_problems(dragged, keyed):
    """回车之后"这一帧由 IK 驱动"必须为真，并且写下去的键复现的是拖动给的那一份画面。"""
    problems = []
    if int(dragged.get("ik", {}).get("driven_frames") or 0) != 0:
        problems.append("a frame is driven before anything was written (%r)"
                        % (dragged.get("ik", {}).get("driven_frames"),))
    if int(keyed.get("ik", {}).get("driven_frames") or 0) != 1:
        problems.append("the Return did not land a controller key: 'this frame is driven by IK' is 'this frame has"
                        " that controller's key', and the reading says %r"
                        % (keyed.get("ik", {}).get("driven_frames"),))
    if keyed.get("ik", {}).get("pose_sha256") != dragged.get("ik", {}).get("pose_sha256"):
        problems.append("writing the key changed the picture (%r vs %r): the key does not reproduce what the drag"
                        " showed" % (keyed.get("ik", {}).get("pose_sha256"),
                                     dragged.get("ik", {}).get("pose_sha256")))
    return problems


def came_back_problems(before, dragged, keyed, undone):
    """一次拖拽一次撤销：一次一个 delta、键没了、姿态回到拖之前那一份。"""
    problems = []
    if int(keyed.get("undo_depth") or 0) != int(before.get("undo_depth") or 0) + 1:
        problems.append("one Return on a controller did not land exactly one undo step: %r -> %r"
                        % (before.get("undo_depth"), keyed.get("undo_depth")))
    if int(undone.get("undo_deltas") or 0) != 1:
        problems.append("one undo took %r delta(s): one gesture is one transaction" % (undone.get("undo_deltas"),))
    if not undone.get("undo_ok"):
        problems.append("the undo did not happen: %r" % (undone.get("undo_problem"),))
    if int(undone.get("ik", {}).get("driven_frames") or 0) != 0:
        problems.append("after the undo this frame is still driven by a controller key: %r" % (undone.get("ik"),))
    if undone.get("ik", {}).get("pose_sha256") != before.get("ik", {}).get("pose_sha256"):
        problems.append("the pose after the undo is not the pose before the drag (%r vs %r)"
                        % (undone.get("ik", {}).get("pose_sha256"), before.get("ik", {}).get("pose_sha256")))
    if dragged.get("ik", {}).get("pose_sha256") == before.get("ik", {}).get("pose_sha256"):
        problems.append("precondition: the drag moved nothing, so 'the pose came back' proves nothing")
    return problems


def searched_goal(document):
    """那一条要拖的约束（焦距上的目标控制器）：它的候选与它这一帧解出来的那一条。"""
    controllers = dict((one["controller"], one) for one in controller_candidates(document))
    if DRAG_GOAL not in controllers:
        raise AssertionError("this session draws no marker for the controller %r (it draws %r)"
                             % (DRAG_GOAL, sorted(controllers)))
    return controllers[DRAG_GOAL]


def write_project(document, name):
    path = work(name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)
    return path


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def with_a_controller_track(project, name, track_name, rest):
    document = read_json(project)
    motion = document["scene"]["models"][0]["motion"]
    tracks = motion.setdefault("controller_tracks", [])
    tracks.append({"name": track_name, "parent_bone": "", "rest": list(rest), "keys": []})
    return write_project(document, name)


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



class TheRowsSayWhichControllersThereAreTest(unittest.TestCase):
    """一、六：控制器有几行、分别是谁；骨型控制器不出现第二行。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t243-rows") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %r" % (operator, params))
            cls.before = row_document(port, "before generating")
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.after = row_document(port, "after generating")
            cls.project = work("rows.project.json")
            ran(ask(port, "save_project", path=cls.project), "save_project")
        cls.typed_ok = with_a_controller_track(cls.project, "rows-typed.project.json", BONE_TYPED, (0.0, 0.0, 0.0))
        cls.other = with_a_controller_track(cls.project, "rows-other.project.json", "elbow_probe", (0.5, 0.5, 0.5))
        with PortOnAHostWithNoWindow("t243-rows-typed") as port:
            ran(ask(port, "open_project", path=cls.typed_ok), "open_project (a bone-named controller track)")
            cls.typed = row_document(port, "a bone-named controller track")
            cls.typed_value = ran(ask(port, "controller_value", name=BONE_TYPED, frame=FRAME),
                                  "controller_value %r" % (BONE_TYPED,)).get("data") or {}
        with PortOnAHostWithNoWindow("t243-rows-other") as port:
            ran(ask(port, "open_project", path=cls.other), "open_project (a controller track)")
            cls.with_extra = row_document(port, "one more controller track")

    def test_the_reading_names_the_four_controllers_the_generation_made(self):
        print("[T243] before: controller_rows=%r; after: controller_rows=%r"
              % (self.before.get("controller_rows"), self.after.get("controller_rows")))
        self.assertEqual(self.before.get("controller_rows"), 0,
                         "this motion carried no controller before the generation, and the reading says %r"
                         % (self.before.get("controller_rows"),))
        problems = controller_row_problems(self.after, CONTROLLERS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(sorted(row["name"] for row in controller_rows(self.after)), sorted(CONTROLLERS),
                         "the controller rows are %r" % ([row["name"] for row in controller_rows(self.after)],))

    def test_a_controller_that_is_not_a_bone_gets_a_row_of_its_own(self):
        """正控：同一条轨道，名字不是骨时它有一行（判据不是"控制器组永远是空的"）。"""
        problems = controller_row_problems(self.with_extra, list(CONTROLLERS) + ["elbow_probe"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_row_selects_the_controller_and_the_return_keys_it(self):
        """从结构视图那一行选中控制器，再敲一次回车：这一帧就由那个控制器的键驱动。"""
        rows = [row for row in controller_rows(self.after) if row.get("name") == GOAL]
        self.assertEqual(len(rows), 1, "the controller %r has %d row(s) in the row model" % (GOAL, len(rows)))
        with PortOnAHostWithNoWindow("t243-row-select") as port:
            ran(ask(port, "open_project", path=self.project), "open_project")
            before = ran(ask(port, "ik_graph"), "ik_graph (before the row was clicked)").get("data") or {}
            picked = ran(ask(port, "select_row", row=rows[0]["identity"], mode="replace"),
                         "select_row %r" % (rows[0]["identity"],))
            keyed = ran(ask(port, "keypose", bone="None", frame=str(FRAME)), "keypose (no bone named)")
            after = ran(ask(port, "ik_graph"), "ik_graph (after the Return)").get("data") or {}
        print("[T243] row %r -> select_row: %s" % (rows[0]["identity"], fold(picked.get("text"), 300)))
        self.assertIn(GOAL, picked.get("text") or "",
                      "the structure view refused to select the controller row %r: %s"
                      % (rows[0]["identity"], fold(picked.get("text"))))
        self.assertEqual(int(before.get("ik_graph_driven_frames") or 0), 0,
                         "a frame is driven before anything was written: %r" % (before,))
        self.assertEqual(int(after.get("ik_graph_driven_frames") or 0), 1,
                         "the Return after clicking the controller's row did not land a controller key: %r (%s)"
                         % (after, fold(keyed.get("text"), 400)))

    def test_a_bone_typed_controller_has_no_second_row(self):
        print("[T243] a bone-named track: controller_rows=%r, controller_value kind=%r"
              % (self.typed.get("controller_rows"), self.typed_value.get("controller_kind")))
        problems = controller_row_problems(self.typed, CONTROLLERS, bone_typed=BONE_TYPED)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.typed_value.get("controller_kind"), "bone",
                         "the name %r is a bone of this model, so its value lives in that bone's key: the reading says"
                         " %r" % (BONE_TYPED, self.typed_value.get("controller_kind")))
        self.assertIs(self.typed_value.get("controller_shadowed"), True,
                      "the motion also holds a track under the bone's name, and the reading does not say so: %r"
                      % (self.typed_value,))

    def test_counter_evidence_a_bone_typed_controller_row_is_caught(self):
        document = json.loads(json.dumps(self.typed))
        document["rows"].append({"identity": "controller:9", "kind": "controller", "name": BONE_TYPED,
                                 "kind_text": "controller", "level": 2, "parent": "group:controller",
                                 "special": False, "empty_reason": "", "key_frames": []})
        document["controller_rows"] = (document.get("controller_rows") or 0) + 1
        problems = controller_row_problems(document, CONTROLLERS, bone_typed=BONE_TYPED)
        self.assertTrue(problems, "a physics-style second row for a bone-typed controller stayed green")
        self.assertIn(BONE_TYPED, " ".join(problems),
                      "the red does not name the bone that grew a controller row: %r" % (problems,))


class TheMarkerThatIsPickedIsTheMarkerThatIsDrawnTest(unittest.TestCase):
    """二：画出来的那一块与点得中的是同一件事；点控制器选中的是控制器，点骨选中的是骨。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.probe = probe("marker")
        cls.goal = searched_goal(cls.probe)
        cls.pixel = marker_pixel(cls.goal)
        cls.on_the_controller = gizmo("pick-controller.json", ["controllers", "pick:%.1f,%.1f" % cls.pixel])
        others = [one for one in bone_candidates(cls.probe)
                  if all(distance(one["marker"] + [0], other["marker"] + [0]) > APART
                         for other in controller_candidates(cls.probe))]
        if not others:
            raise AssertionError("every bone marker of this frame sits within %.0f pixels of a controller marker:"
                                 " this criterion cannot tell a bone from a controller here" % APART)
        cls.bone = others[0]
        cls.bone_pixel = marker_pixel(cls.bone)
        cls.on_the_bone = gizmo("pick-bone.json", ["controllers", "pick:%.1f,%.1f" % cls.bone_pixel])
        cls.outside = gizmo("pick-outside.json", ["controllers", "pick:%.1f,%.1f"
                                                  % (cls.pixel[0] + MARKER_RADIUS + 3.0, cls.pixel[1])])

    def test_the_drawn_controllers_are_the_picked_candidates(self):
        problems = drawn_and_picked_problems(self.probe)
        print("[T243] drawn %r / picked %d: %r"
              % ([one.get("name") for one in controller_candidates(self.probe)],
                 len(controller_candidates(self.probe)), problems))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(sorted(one["controller"] for one in controller_candidates(self.probe)), sorted(CONTROLLERS),
                         "the markers drawn on this frame are not the four controllers the generation made")

    def test_a_press_on_the_controller_marker_selects_that_controller(self):
        print("[T243] press on the controller marker at %r -> %r"
              % (self.pixel, (self.on_the_controller["results"][-1].get("bone_name"),
                              self.on_the_controller["results"][-1].get("controller"))))
        problems = picked_problems(self.on_the_controller, self.pixel, expected_controller=self.goal["controller"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.on_the_controller["results"][-1].get("selected_controller"), self.goal["controller"],
                         "the controller was picked and the session's selection is %r"
                         % (self.on_the_controller["results"][-1].get("selected_controller"),))

    def test_a_press_on_a_bone_marker_selects_that_bone(self):
        problems = picked_problems(self.on_the_bone, self.bone_pixel, expected_bone=self.bone["bone"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.on_the_bone["results"][-1].get("selected_controller"), "",
                         "pressing a bone marker left a controller selected: %r"
                         % (self.on_the_bone["results"][-1].get("selected_controller"),))

    def test_a_press_outside_the_marker_reach_picks_no_controller(self):
        result = self.outside["results"][-1]
        self.assertNotEqual(result.get("controller"), self.goal["controller"],
                            "a press %.1f pixels off the controller marker still selected it: the picked area is"
                            " larger than the drawn one" % (MARKER_RADIUS + 3.0,))

    def test_counter_evidence_a_drawn_side_that_drops_controllers_is_caught(self):
        self.assertEqual(drawn_and_picked_problems(self.probe), [], "precondition: the untouched session is one thing")
        doctored = json.loads(json.dumps(self.probe))
        marked = 0
        for result in doctored.get("results") or []:
            if result.get("kind") == "controllers":
                result["controller_markers"] = 0
                marked += 1
                break
        self.assertEqual(marked, 1, "this reading carries no 'controllers' op to change (it holds %r)"
                         % ([result.get("kind") for result in doctored.get("results") or []],))
        problems = drawn_and_picked_problems(doctored)
        print("[T243] painted 0 of %d controller(s): %r" % (len(controller_candidates(self.probe)), problems))
        self.assertTrue(problems, "a reading that paints no controller marker and still picks them stayed green:"
                                  " 'what is painted is what is picked' would not hold here")
        self.assertIn("painted", " ".join(problems),
                      "the red does not say the painted and the picked sides disagree: %r" % (problems,))


class TheChainEndLandsOnTheControllerTest(unittest.TestCase):
    """三、四、五：拖得动（残差 <= 1e-4 m）、回车落键、Esc 丢掉、一次拖拽一次撤销。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.probe = probe("chain")
        cls.pixel = marker_pixel(searched_goal(cls.probe))
        cls.drag = "drag:translate_x:world:axis:0:%.1f,%.1f:%.1f,%.1f" % (cls.pixel[0], cls.pixel[1],
                                                                         cls.pixel[0] + DRAG_PIXELS, cls.pixel[1])
        cls.gesture = gizmo("gesture.json", ["controllers", cls.drag, "keypose:%s:%d" % (GOAL, FRAME), "undo"])
        cls.escaped = gizmo("escape.json", ["controllers", cls.drag, "cancel", "undo"])

    def op(self, document, kind):
        for result in document["results"]:
            if result["kind"] == kind:
                return result
        raise AssertionError("this run holds no %r op (it holds %r)"
                             % (kind, [one["kind"] for one in document["results"]]))

    def test_the_drag_solves_the_chain_onto_the_controller(self):
        dragged = self.op(self.gesture, "drag")
        print("[T243] drag: %s" % (dragged["ik"].get("text"),))
        problems = residual_problems(dragged)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(dragged.get("controller"), GOAL,
                         "the drag moved %r and the marker under the pointer is %r"
                         % (dragged.get("controller"), GOAL))
        self.assertEqual(dragged.get("selected_controller"), GOAL,
                         "the selected controller after the drag is %r" % (dragged.get("selected_controller"),))
        self.assertGreater(abs(float(dragged.get("amount") or 0.0)), 1e-3,
                           "this drag moved nothing (amount %.9g): the criterion would be vacuous"
                           % (float(dragged.get("amount") or 0.0),))

    def test_the_return_keys_the_controller_and_this_frame_becomes_ik_driven(self):
        dragged = self.op(self.gesture, "drag")
        keyed = self.op(self.gesture, "keypose")
        print("[T243] keypose: driven %r -> %r" % (dragged["ik"].get("driven_frames"), keyed["ik"].get("driven_frames")))
        self.assertEqual(key_landed_problems(dragged, keyed), [], "the Return did not key the controller")
        problems = residual_problems(keyed)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_drag_is_one_undo_and_the_pose_comes_back(self):
        before = self.op(self.gesture, "controllers")
        dragged = self.op(self.gesture, "drag")
        keyed = self.op(self.gesture, "keypose")
        undone = self.op(self.gesture, "undo")
        print("[T243] undo: deltas=%r depth %r -> %r pose %r -> %r"
              % (undone.get("undo_deltas"), undone.get("undo_depth_before"), undone.get("undo_depth_after"),
                 keyed["ik"].get("pose_sha256"), undone["ik"].get("pose_sha256")))
        self.assertEqual(came_back_problems(before, dragged, keyed, undone), [], "one drag is one undo, and the"
                         " pose and the key come back")

    def test_the_escape_drops_the_candidate_and_the_action_stays(self):
        before = self.op(self.escaped, "controllers")
        dropped = self.op(self.escaped, "cancel")
        undone = self.op(self.escaped, "undo")
        print("[T243] escape: %s" % (dropped["ik"].get("text"),))
        self.assertTrue(dropped.get("ok"), dropped.get("error"))
        self.assertEqual(int(dropped["ik"].get("solved") or 0), 0,
                         "after the Esc this frame still solves a controller constraint, so a candidate is still"
                         " held: %r" % (dropped["ik"],))
        self.assertEqual(dropped["ik"].get("pose_sha256"), before["ik"].get("pose_sha256"),
                         "after the Esc the pose is not the one the keys put there (%r vs %r)"
                         % (dropped["ik"].get("pose_sha256"), before["ik"].get("pose_sha256")))
        self.assertEqual(int(dropped.get("undo_depth") or 0), int(before.get("undo_depth") or 0),
                         "Esc left an entry on the undo stack: %r -> %r"
                         % (before.get("undo_depth"), dropped.get("undo_depth")))
        #  栈上那一格是生成控制器的那一笔：Esc 之后再撤销一次，撤掉的是生成，不是那条手势。
        self.assertTrue(undone.get("undo_ok"), undone.get("undo_problem"))
        self.assertEqual(int(undone["ik"].get("graph_constraints") or 0), 0,
                         "the undo after the Esc did not take the generation away, so something else was on top of"
                         " the stack: %r" % (undone["ik"],))

    def test_counter_evidence_a_return_that_writes_no_key_is_caught(self):
        """反证一：回车没落键（把产品读数那一格改成 0），"这一帧由 IK 驱动"这条判据必须红。"""
        dragged = self.op(self.gesture, "drag")
        keyed = json.loads(json.dumps(self.op(self.gesture, "keypose")))
        self.assertEqual(key_landed_problems(dragged, keyed), [], "precondition: the untouched reading is a key")
        keyed["ik"]["driven_frames"] = 0
        problems = key_landed_problems(dragged, keyed)
        self.assertTrue(problems, "a Return that lands no key stayed green")
        self.assertIn("key", " ".join(problems), "the red does not say the key did not land: %r" % (problems,))

    def test_counter_evidence_an_undo_that_leaves_the_pose_is_caught(self):
        """反证二：撤销之后姿态停在拖拽那一份（把产品读数那一格换成拖动的水印），这条判据必须红。"""
        before = self.op(self.gesture, "controllers")
        dragged = self.op(self.gesture, "drag")
        keyed = self.op(self.gesture, "keypose")
        undone = json.loads(json.dumps(self.op(self.gesture, "undo")))
        self.assertEqual(came_back_problems(before, dragged, keyed, undone), [], "precondition: the untouched undo"
                         " puts the pose back")
        undone["ik"]["pose_sha256"] = dragged["ik"]["pose_sha256"]
        problems = came_back_problems(before, dragged, keyed, undone)
        self.assertTrue(problems, "an undo that left the dragged pose behind stayed green")
        self.assertIn("pose", " ".join(problems), "the red does not name the pose that did not come back: %r"
                      % (problems,))

    def test_counter_evidence_a_residual_over_the_tolerance_is_caught(self):
        dragged = json.loads(json.dumps(self.op(self.gesture, "drag")))
        self.assertEqual(residual_problems(dragged), [], "precondition: the untouched reading is inside %.9g m"
                         % TOLERANCE_METRES)
        dragged["ik"]["residual"] = 1.0e-3
        for chain in dragged["ik"]["chains"]:
            chain["residual"] = 1.0e-3
        problems = residual_problems(dragged)
        self.assertTrue(problems, "a residual of 1e-3 m stayed green against a 1e-4 m tolerance")
        self.assertIn("residual", " ".join(problems), "the red does not name the residual: %r" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
