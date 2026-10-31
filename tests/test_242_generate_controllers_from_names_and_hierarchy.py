#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：按 MMD 的标准骨名与层级认出链，为手臂合成 IK 约束、目标控制器与极向量。

判据只判产品面：会话动作 build_controllers 的退出码与拒词、它自己的答案、ik_graph 那条阅读的五格、
controller_value 那条阅读的十格、盘上工程文件里那一份图文本与那一份动作。期望值来自样机本身
（骨名 / 父骨 / 静置坐标，tests/test_236 已把这份骨架钉住）、MMD 标准骨架的名字，以及票面写下的命名规则
（left_arm_ik / left_elbow_pole，右同构），不来自被测实现。

一、二、三、四（生成那一半）：样机上生成后，读数报出「合成了几条、哪几条链、每条来源=生成」；两条手臂
    各一条约束（末端是手首，链是 腕 -> ひじ，捩り骨不在链里）；模型自带的腿 IK 那几条约束逐字节没变；
    左右两处都生成到，链长与控制器形状对称，且极向量取在能让肘朝外拐的那一侧（用链的几何算出来的）。
五、miku（require_miku()，缺了就红）：手臂那一对出现，模型自己那几条（腿、发、尾……）一字不变。
六、认不出链的模型（没有那三根标准骨名）：按名拒绝，图与动作前后逐字节相同。
七、撤销一次：图与动作（控制器轨道）都回到生成之前；生成之后再写一帧控制器的值，撤销一次也回到那一笔之前。
八、跨票（与票 07 联测）：生成完立刻折叠与源动作逐字节相同。今天能判的那一半：生成一个键都没写
    （ik_graph_driven_frames = 0、动作那一节前后相同），并且用现成的 collapse 算子折这一份动作得到源动作的
    字节。整份带生成控制器的图折叠属于 07 的会话折叠：CLI 那条路读的是磁盘上的模型与动作，而 VMD 没有
    控制器轨道的位置，所以它对生成的图按名拒绝（本模块把那条拒词也钉住，它是有话的，不是静默）。

反证打在哪几条上，逐条在用例里点名：把捩り骨塞回链里（图文本的拷贝）、改掉腿的一条限位（图文本的拷贝）、
给生成的控制器加一个键（工程里动作那一节的拷贝）。改的都是判据的输入，仓里的字节一个字都不动。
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

import ground_truth  # noqa: E402
import hashing  # noqa: E402
from door_support import door  # noqa: E402
from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
WORK = tmp_root.tmp_dir("t242-build-controllers")

GRAPH_CELLS = ("ik_graph_constraints", "ik_graph_derived", "ik_graph_generated", "ik_graph_driven_frames",
               "ik_graph_source")
CONTROLLER_CELLS = ("controller_kind", "controller_name", "controller_key", "controller_value",
                    "controller_rotation", "controller_parent", "controller_rest", "controller_shadowed")

# 样机的两条手臂链（骨名与父骨来自 assets/fixtures/arms-without-ik.pmx；命名规则来自票面）。
ARMS = {
    "left": {"side": "left", "arm": "左腕", "twist": "左腕捩", "elbow": "左ひじ", "wrist": "左手首",
             "shoulder": "左肩", "goal": "left_arm_ik", "pole": "left_elbow_pole"},
    "right": {"side": "right", "arm": "右腕", "twist": "右腕捩", "elbow": "右ひじ", "wrist": "右手首",
              "shoulder": "右肩", "goal": "right_arm_ik", "pole": "right_elbow_pole"},
}
LEG_IK = ("左足ＩＫ", "右足ＩＫ")
TWIST_MARK = "捩"
ARMS_WITH_IK = 2  # 两条手臂：每条链一条约束
FRAMES_WITHOUT_KEYS = (0, 30)


def fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, document):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)
    return path


def ask(port, operator, **params):
    return entry_answer(port, operator, params)


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused (exit_code=%r): %s"
                             % (what, answer.get("exit_code"), fold(answer.get("text"))))
    return answer


def cells(answer, what, names):
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("%s answered no data cell at all: %s" % (what, fold(json.dumps(answer))))
    missing = [name for name in names if name not in data]
    if missing:
        raise AssertionError("%s answered without the cells %s (it answered %s): %s"
                             % (what, missing, sorted(data), fold(json.dumps(data))))
    return dict((name, data[name]) for name in names)


def graph_cells(answer, what):
    return cells(answer, what, GRAPH_CELLS)


def controller_cells(answer, what):
    return cells(answer, what, CONTROLLER_CELLS)


def save_project(port, name):
    path = work(name)
    ran(ask(port, "save_project", path=path), "save_project %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("save_project said ok and wrote no file at %r" % path)
    return path


def the_graph_blob(document, model=0):
    """工程里那一份模型的图（单模型时在第一段里）：图跟着模型走，工程顶层不再有那一格。"""
    return document["scene"]["models"][model]["ik_graph"]


def graph_text(path):
    blob = the_graph_blob(read_json(path))
    if not blob.get("present"):
        return ""
    if "text" in blob:
        return blob["text"]
    return bytes.fromhex(blob["text_hex"]).decode("utf-8")


def motion_section(path):
    """工程文件里那一份动作（键那一半）：生成不许改动作，比的就是这一节。控制器轨道是生成物，不算。"""
    document = read_json(path)
    motion = dict(document["scene"]["models"][0]["motion"])
    motion.pop("controller_tracks", None)
    return json.dumps(motion, ensure_ascii=False, sort_keys=True)


def controller_tracks(path):
    document = read_json(path)
    return document["scene"]["models"][0]["motion"].get("controller_tracks") or []


def graph_entries(text):
    """图文本按票面的 v2 键表读成 {constraint 下标: {字段: 值}}；link.<k>.<字段> 保留原键。"""
    entries = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if not sep or not key.startswith("constraint."):
            continue
        head, _, tail = key[len("constraint."):].partition(".")
        if not head.isdigit():
            continue
        entries.setdefault(int(head), {})[tail] = value
    return entries


def constraint_blocks(text):
    """{约束下标: 它自己的那些行}：比一个对象自己的字节时比的就是那一块。"""
    blocks = {}
    for line in text.splitlines():
        key, sep, _value = line.partition("=")
        if not sep or not key.startswith("constraint."):
            continue
        head, _, _tail = key[len("constraint."):].partition(".")
        if not head.isdigit():
            continue
        blocks.setdefault(int(head), []).append(line)
    return dict((index, "\n".join(lines)) for index, lines in blocks.items())


def blocks_with_source(text, source):
    """{约束名: 它自己的那些行}，只取自报这一档来源的那几条。"""
    blocks = constraint_blocks(text)
    return dict((one.get("name", ""), blocks[index]) for index, one in graph_entries(text).items()
                if one.get("source") == source and index in blocks)


def generated_entries(text):
    entries = graph_entries(text)
    return [one for _index, one in sorted(entries.items()) if one.get("source") == "controller"]


def derived_entries(text):
    entries = graph_entries(text)
    return [one for _index, one in sorted(entries.items()) if one.get("source") == "model"]


def inspect_model(path):
    """产品的读数：inspect --format json 的那一份答案（骨名 / 父骨 / 静置坐标 / IK 都在里面）。"""
    proc = subprocess.run([MMDM, "inspect", "--model", path, "--format", "json"], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("inspect refused %s: %s" % (path, fold(proc.stdout + proc.stderr)))
    return json.loads(proc.stdout)["models"][0]


def bones_by_name(model):
    return dict((bone["name"], bone) for bone in model["bones"])


def position_of(model, name):
    bone = bones_by_name(model).get(name)
    if bone is None:
        raise AssertionError("the sample holds no bone named %r" % name)
    return [float(value) for value in bone["origin"]]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def chain_problems(entries, model, sides=ARMS):
    """合成的每一条约束的形状：末端是手首，链是 [腕, ひじ]，捩り骨不在里面，目标与极向量都是控制器。"""
    problems = []
    wanted = dict((names["wrist"], names) for names in sides.values())
    seen = {}
    for one in entries:
        wrist = one.get("end.name", "")
        if wrist not in wanted:
            problems.append("the generated graph holds a constraint ending at %r, and the two arm chains end at %r"
                            % (wrist, sorted(wanted)))
            continue
        seen[wrist] = seen.get(wrist, 0) + 1
        names = wanted[wrist]
        bones = bones_by_name(model)
        links = int(one.get("link.count", "0"))
        if links != 2:
            problems.append("%s: the chain carries %d link(s), the ticket declares the two link chain 腕 -> ひじ"
                            % (wrist, links))
        got_links = [one.get("link.%d.name" % k) for k in range(links)]
        if got_links != [names["arm"], names["elbow"]]:
            problems.append("%s: the chain links are %r, the sample declares [腕, ひじ] = %r"
                            % (wrist, got_links, [names["arm"], names["elbow"]]))
        for k in range(links):
            if one.get("link.%d.limit" % k) != "off":
                problems.append("%s: link %d carries a joint limit (%r), and the generated chain has none"
                                % (wrist, k, one.get("link.%d.limit" % k)))
        if one.get("end.bone") != str(bones[names["wrist"]]["index"]):
            problems.append("%s: the end bone index is %r, the sample puts %r at %d"
                            % (wrist, one.get("end.bone"), names["wrist"], bones[names["wrist"]]["index"]))
        if one.get("goal.kind") != "controller":
            problems.append("%s: the goal kind is %r, a generated chain is driven by a controller"
                            % (wrist, one.get("goal.kind")))
        if one.get("goal.bone") != "-1" or one.get("goal.bone.name") != "":
            problems.append("%s: the constraint carries a bone goal as well (%r / %r)"
                            % (wrist, one.get("goal.bone"), one.get("goal.bone.name")))
        if one.get("goal.controller") != names["goal"]:
            problems.append("%s: the goal controller is %r, the ticket names it %r"
                            % (wrist, one.get("goal.controller"), names["goal"]))
        if one.get("pole.controller") != names["pole"]:
            problems.append("%s: the pole controller is %r, the ticket names it %r"
                            % (wrist, one.get("pole.controller"), names["pole"]))
    for wrist in sorted(wanted):
        if seen.get(wrist, 0) != 1:
            problems.append("the generated graph holds %d constraint(s) ending at %r, exactly one is declared"
                            % (seen.get(wrist, 0), wrist))
    return problems


def symmetry_problems(model, readings, sides=ARMS):
    """左右对称：两条链一样长，两个控制器的捕获位置关于中线镜像，极向量在肘朝外拐的那一侧。"""
    problems = []
    bones = bones_by_name(model)
    lengths = {}
    for side in sorted(sides):
        names = sides[side]
        arm = position_of(model, names["arm"])
        elbow = position_of(model, names["elbow"])
        wrist = position_of(model, names["wrist"])
        lengths[side] = distance(arm, elbow) + distance(elbow, wrist)
        goal = readings[names["goal"]]
        pole = readings[names["pole"]]
        shoulder = position_of(model, names["shoulder"])
        if goal["controller_parent"] != names["shoulder"]:
            problems.append("%s: the target controller is captured in %r, the chain root's parent bone is %r"
                            % (side, goal["controller_parent"], names["shoulder"]))
        if pole["controller_parent"] != names["shoulder"]:
            problems.append("%s: the pole controller is captured in %r, the chain root's parent bone is %r"
                            % (side, pole["controller_parent"], names["shoulder"]))
        # 捕获位置活在父骨空间里：世界位置 = 父骨位置 + rest（静置没有旋转）。
        target_world = [shoulder[i] + float(goal["controller_rest"][i]) for i in range(3)]
        if distance(target_world, wrist) > 1.0e-5:
            problems.append("%s: the target controller was captured at %r, the chain end %r rests at %r (a controller"
                            " captured elsewhere would drag the arm on the first solve)"
                            % (side, target_world, names["wrist"], wrist))
        pole_world = [shoulder[i] + float(pole["controller_rest"][i]) for i in range(3)]
        away = [pole_world[i] - arm[i] for i in range(3)]
        down = [wrist[i] - arm[i] for i in range(3)]
        down_length = math.sqrt(sum(value * value for value in down))
        unit = [value / down_length for value in down]
        along = sum(away[i] * unit[i] for i in range(3))
        sideways = [away[i] - unit[i] * along for i in range(3)]
        outward = [arm[i] - shoulder[i] for i in range(3)]
        outward_along = sum(outward[i] * unit[i] for i in range(3))
        outward_side = [outward[i] - unit[i] * outward_along for i in range(3)]
        sideways_length = math.sqrt(sum(value * value for value in sideways))
        outward_length = math.sqrt(sum(value * value for value in outward_side))
        if sideways_length <= 1.0e-4:
            problems.append("%s: the pole vector sits on the chain line (perpendicular length %.9g), so the elbow has"
                            " no side to bend to" % (side, sideways_length))
            continue
        cosine = sum(sideways[i] * outward_side[i] for i in range(3)) / (sideways_length * outward_length)
        if cosine < 0.99:
            problems.append("%s: the pole vector is on the wrong side of the chain (cosine to the side the chain root"
                            " is on, seen from the shoulder, is %.6f): the elbow would bend inward" % (side, cosine))
    if abs(lengths["left"] - lengths["right"]) > 1.0e-5:
        problems.append("the two chains are not the same length: %r" % lengths)
    for role in ("goal", "pole"):
        left = [float(value) for value in readings[sides["left"][role]]["controller_rest"]]
        right = [float(value) for value in readings[sides["right"][role]]["controller_rest"]]
        if abs(left[0] + right[0]) > 1.0e-5 or abs(left[1] - right[1]) > 1.0e-5 or abs(left[2] - right[2]) > 1.0e-5:
            problems.append("the two %s controllers are not mirror images: left %r / right %r" % (role, left, right))
    return problems


def key_problems(project):
    """生成不许改动作：四条控制器轨道一个键都没有。"""
    problems = []
    names = [track["name"] for track in controller_tracks(project)]
    if sorted(names) != sorted([ARMS[side][role] for side in ARMS for role in ("goal", "pole")]):
        problems.append("the saved motion holds the controller tracks %r" % (names,))
    for track in controller_tracks(project):
        if track["keys"]:
            problems.append("the generated controller %r already carries %d key(s): generation writes no key"
                            % (track["name"], len(track["keys"])))
    return problems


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



class TheTwoArmsGetOneConstraintAndTwoControllersEachTest(unittest.TestCase):
    """一、三、四（生成那一半）：样机上生成之后的读数、图文本与两条链的对称。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t242-build") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            cls.before = save_project(port, "before.project.json")
            cls.answer = ask(port, "build_controllers")
            cls.built = graph_cells(ran(cls.answer, "build_controllers"), "build_controllers")
            cls.reading = graph_cells(ran(ask(port, "ik_graph"), "ik_graph"), "ik_graph")
            cls.after = save_project(port, "after.project.json")
            cls.controllers = {}
            for side in sorted(ARMS):
                for role in ("goal", "pole"):
                    name = ARMS[side][role]
                    cls.controllers[name] = controller_cells(
                        ran(ask(port, "controller_value", name=name, frame=FRAMES_WITHOUT_KEYS[0]),
                            "controller_value %r" % (name,)),
                        "controller_value %r" % (name,))
        cls.model = inspect_model(MODEL)
        cls.text = graph_text(cls.after)
        with PortOnAHostWithNoWindow("t242-derive") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            cls.derived_project = save_project(port, "derived.project.json")
        cls.derived_text = graph_text(cls.derived_project)

    def test_the_action_reports_the_two_chains_it_generated(self):
        print("[T242] build_controllers: %s" % fold(self.answer.get("text"), 900))
        text = self.answer.get("text") or ""
        missing = [ARMS[side][role] for side in sorted(ARMS) for role in ("arm", "elbow", "wrist")
                   if ARMS[side][role] not in text]
        self.assertEqual(missing, [], "the action's own answer does not name the chains it generated (these bones "
                                      "are missing from it): %s" % fold(text))
        missing = [ARMS[side][role] for side in sorted(ARMS) for role in ("goal", "pole")
                   if ARMS[side][role] not in text]
        self.assertEqual(missing, [], "the action does not name the controllers it created (%r): %s"
                         % (missing, fold(text)))

    def test_the_reading_counts_generated_and_derived_apart(self):
        print("[T242] reading: %s" % json.dumps(self.reading, ensure_ascii=False))
        legs = len(derived_entries(self.derived_text))
        self.assertEqual(self.reading["ik_graph_derived"], legs,
                         "this sample's own IK has %d chain(s), and the reading says %r are derived from the model: %r"
                         % (legs, self.reading["ik_graph_derived"], self.reading))
        self.assertEqual(self.reading["ik_graph_generated"], ARMS_WITH_IK,
                         "two arms are two generated constraints, and the reading says %r: %r"
                         % (self.reading["ik_graph_generated"], self.reading))
        self.assertEqual(self.reading["ik_graph_constraints"], legs + ARMS_WITH_IK,
                         "the graph holds the model's own chains plus the two generated ones: %r" % (self.reading,))
        self.assertEqual(self.reading["ik_graph_generated"] + self.reading["ik_graph_derived"],
                         self.reading["ik_graph_constraints"],
                         "the two counts do not add up to the number of constraints: %r" % (self.reading,))
        self.assertEqual(self.reading["ik_graph_source"], "controller",
                         "this graph came from build_controllers (a derived half and a generated half), and the"
                         " reading says its source is %r: %r" % (self.reading["ik_graph_source"], self.reading))
        self.assertEqual(self.reading["ik_graph_driven_frames"], 0,
                         "no controller of this graph carries a key yet, so no frame is driven: %r" % (self.reading,))
        self.assertEqual(self.built, self.reading,
                         "the action's own answer and the ik_graph reading disagree about the graph the action just"
                         " built: %r vs %r" % (self.built, self.reading))

    def test_each_generated_constraint_has_the_declared_shape(self):
        entries = generated_entries(self.text)
        print("[T242] generated constraints: %s" % json.dumps(entries, ensure_ascii=False)[:1200])
        self.assertEqual(len(entries), ARMS_WITH_IK,
                         "the graph holds %d generated constraint(s), the two arms are two: %r"
                         % (len(entries), [one.get("name") for one in entries]))
        self.assertEqual(chain_problems(entries, self.model), [],
                         "the generated chains are not the chains the ticket declares")

    def test_the_twist_bone_is_in_no_chain(self):
        twists = [ARMS[side]["twist"] for side in ARMS]
        for name in twists:
            self.assertNotIn(name, self.text,
                             "the graph names the twist bone %r: a twist bone stays in the hierarchy (append driven)"
                             " and out of every chain" % (name,))
        entries = generated_entries(self.text)
        for one in entries:
            for field, value in one.items():
                if not field.startswith("link.") or not field.endswith(".name"):
                    continue
                self.assertNotIn(TWIST_MARK, value,
                                 "%s: link %s is %r, a twist bone" % (one.get("name"), field, value))
        self.assertEqual(chain_problems(entries, self.model), [], "the generated chains are not the declared chains")

    def test_generated_counter_evidence_a_twist_bone_in_the_chain_is_caught(self):
        entries = [dict(one) for one in generated_entries(self.text)]
        self.assertEqual(chain_problems(entries, self.model), [], "precondition: the untouched graph is the declared"
                                                                  " shape")
        left = [one for one in entries if one.get("end.name") == ARMS["left"]["wrist"]][0]
        left["link.0.name"] = ARMS["left"]["twist"]
        problems = chain_problems(entries, self.model)
        self.assertTrue(problems, "a chain whose root link is the twist bone stayed green: this criterion is empty")
        self.assertIn(ARMS["left"]["twist"], " ".join(problems),
                      "the red does not name the twist bone that was pulled into the chain: %r" % (problems,))

    def test_generated_counter_evidence_a_missing_generated_constraint_is_caught(self):
        entries = [one for one in generated_entries(self.text) if one.get("end.name") != ARMS["right"]["wrist"]]
        problems = chain_problems(entries, self.model)
        self.assertTrue(problems, "a graph with only one generated arm stayed green")
        self.assertIn(ARMS["right"]["wrist"], " ".join(problems),
                      "the red does not name the arm whose constraint vanished: %r" % (problems,))

    def test_the_model_own_leg_ik_is_byte_for_byte_the_derived_one(self):
        before = blocks_with_source(self.derived_text, "model")
        after = blocks_with_source(self.text, "model")
        print("[T242] derived constraints: %d before / %d after; legs %r" % (len(before), len(after), list(LEG_IK)))
        self.assertEqual(sorted(before), sorted(after),
                         "the derivable constraints changed name set when the arms were generated: %r -> %r"
                         % (sorted(before), sorted(after)))
        differing = [name for name in sorted(before) if before[name] != after[name]]
        self.assertEqual(differing, [], "the constraints derived from the model's own IK changed by a character when"
                                        " the arms were generated: %r" % (differing,))
        for ik_bone in LEG_IK:
            found = [name for name in after if name.endswith(ik_bone)]
            self.assertEqual(len(found), 1, "the derived graph holds %d constraint(s) for %r: %r"
                             % (len(found), ik_bone, sorted(after)))

    def test_leg_counter_evidence_a_changed_limit_is_caught(self):
        after = dict(blocks_with_source(self.text, "model"))
        name = sorted(after)[0]
        self.assertIn("limit=on", after[name], "precondition: the first derived constraint carries a limit box")
        after[name] = after[name].replace("limit=on", "limit=off", 1)
        before = blocks_with_source(self.derived_text, "model")
        differing = [key for key in sorted(before) if before[key] != after.get(key)]
        self.assertTrue(differing, "a changed leg limit stayed green: the comparison cannot see a difference")
        self.assertEqual(differing, [name], "the red does not name the constraint whose limit moved: %r" % (differing,))

    def test_both_sides_come_out_mirrored(self):
        problems = symmetry_problems(self.model, self.controllers)
        self.assertEqual(problems, [], "\n".join(problems))
        for side in sorted(ARMS):
            print("[T242] %s: target rest %r, pole rest %r, parent %r"
                  % (side, self.controllers[ARMS[side]["goal"]]["controller_rest"],
                     self.controllers[ARMS[side]["pole"]]["controller_rest"],
                     self.controllers[ARMS[side]["goal"]]["controller_parent"]))

    def test_symmetry_counter_evidence_a_pole_on_the_inner_side_is_caught(self):
        readings = dict((name, dict(values)) for name, values in self.controllers.items())
        left = readings[ARMS["left"]["pole"]]
        rest = [float(value) for value in left["controller_rest"]]
        left["controller_rest"] = [-rest[0], rest[1], rest[2]]
        problems = symmetry_problems(self.model, readings)
        self.assertTrue(problems, "a pole vector mirrored onto the inner side stayed green")
        self.assertIn("side", " ".join(problems), "the red does not say the pole is on the wrong side: %r" % (problems,))

    def test_the_names_are_ascii_stable_and_not_a_bone_name(self):
        names = [ARMS[side][role] for side in sorted(ARMS) for role in ("goal", "pole")]
        bones = set(bones_by_name(self.model))
        for name in names:
            self.assertTrue(all(ord(character) < 128 for character in name),
                            "the generated controller name %r is not ASCII: a name that is a bone's name would put its"
                            " value into that bone's key, so the generator's names are ASCII and never a bone" % (name,))
            self.assertNotIn(name, bones, "the generated controller %r is also a bone of this model" % (name,))
        self.assertEqual(len(set(names)), 4, "the two sides do not carry four distinct controller names: %r" % (names,))
        with PortOnAHostWithNoWindow("t242-again") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            ran(ask(port, "build_controllers"), "build_controllers (second session)")
            again = graph_text(save_project(port, "again.project.json"))
        second = sorted([one.get("goal.controller", "") for one in generated_entries(again)] +
                        [one.get("pole.controller", "") for one in generated_entries(again)])
        self.assertEqual(second, sorted(names),
                         "a second session on the same model generated different controller names: %r vs %r"
                         % (second, sorted(names)))

    def test_generation_wrote_no_key(self):
        problems = key_problems(self.after)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(motion_section(self.before), motion_section(self.after),
                         "generating controllers changed the session's motion (the action must stay untouched)")
        with PortOnAHostWithNoWindow("t242-keys") as port:
            for operator, path in (("open_project", self.after),):
                ran(ask(port, operator, path=path), "%s %s" % (operator, path))
            for frame in FRAMES_WITHOUT_KEYS:
                for name in (ARMS["left"]["goal"], ARMS["left"]["pole"]):
                    reading = controller_cells(ran(ask(port, "controller_value", name=name, frame=frame),
                                                   "controller_value %r @%d" % (name, frame)),
                                               "controller_value %r @%d" % (name, frame))
                    self.assertIs(reading["controller_key"], False,
                                  "%r carries a key at frame %d right after generation: %r" % (name, frame, reading))

    def test_key_counter_evidence_a_written_key_is_caught(self):
        document = read_json(self.after)
        motion = document["scene"]["models"][0]["motion"]
        tracks = motion.get("controller_tracks") or []
        self.assertTrue(tracks, "precondition: the saved motion holds the generated controller tracks")
        tracks[0]["keys"] = [{"frame": 7, "position": [0.0, 0.0, 0.0], "rotation": [0.0, 0.0, 0.0, 1.0]}]
        path = write_json(work("tampered-keys.project.json"), document)
        problems = key_problems(path)
        self.assertTrue(problems, "a generated controller with a key stayed green")
        self.assertIn(tracks[0]["name"], " ".join(problems),
                      "the red does not name the controller that grew a key: %r" % (problems,))


class TheGeneratedControllersAreControllersTest(unittest.TestCase):
    """两个新增入口：创建之后按名地址得到 controller；从未创建的名字写不进去（按名拒绝）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t242-address") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.generated = save_project(port, "addressed.project.json")
            cls.generated_reading = controller_cells(
                ran(ask(port, "controller_value", name=ARMS["left"]["goal"], frame=0),
                    "controller_value after generation"),
                "controller_value after generation")
            cls.unknown = "elbow_controller_nobody_created"
            cls.refused_path_before = save_project(port, "refused-before.project.json")
            cls.refusal = ask(port, "set_controller_value", name=cls.unknown, frame=10, position="0,0,0")
            cls.refused_path_after = save_project(port, "refused-after.project.json")
            cls.write = ask(port, "set_controller_value", name=ARMS["left"]["goal"], frame=10, position="0.2,0.1,0")
            cls.written = save_project(port, "written.project.json")
            cls.keyed = controller_cells(ran(ask(port, "controller_value", name=ARMS["left"]["goal"], frame=10),
                                             "controller_value after the write"),
                                         "controller_value after the write")
            ran(ask(port, "undo"), "undo (one controller key)")
            cls.undone = save_project(port, "written-undone.project.json")
            cls.after_undo = controller_cells(ran(ask(port, "controller_value", name=ARMS["left"]["goal"], frame=10),
                                                  "controller_value after the undo"),
                                              "controller_value after the undo")
            cls.depth_after_undo = ran(ask(port, "state"), "state").get("data", {})

    def test_a_created_controller_is_a_controller_by_name(self):
        reading = self.generated_reading
        print("[T242] the generated controller reads: %s" % json.dumps(reading, ensure_ascii=False))
        self.assertEqual(reading["controller_kind"], "controller",
                         "after generation the name %r is a controller the motion holds, and the reading says %r: %r"
                         % (ARMS["left"]["goal"], reading["controller_kind"], reading))
        self.assertEqual(reading["controller_parent"], ARMS["left"]["shoulder"],
                         "the captured position has to live in the chain root's parent bone: %r" % (reading,))
        self.assertIs(reading["controller_shadowed"], False,
                      "no bone carries that name, so there are not two sources: %r" % (reading,))

    def test_a_write_under_a_never_created_name_is_refused_by_name(self):
        print("[T242] the refused write: %s" % fold(self.refusal.get("text")))
        self.assertNotEqual(self.refusal.get("exit_code"), 0,
                            "writing a value under the name %r was accepted: a write never creates a controller"
                            % (self.unknown,))
        self.assertIn(self.unknown, self.refusal.get("text") or "",
                      "the refusal does not name %r: %s" % (self.unknown, fold(self.refusal.get("text"))))
        self.assertEqual(read_bytes(self.refused_path_before), read_bytes(self.refused_path_after),
                         "a refused write changed the project anyway")

    def test_a_written_value_of_a_generated_controller_lands_in_its_own_track(self):
        print("[T242] after the write: %s" % json.dumps(self.keyed, ensure_ascii=False))
        self.assertIs(self.keyed["controller_key"], True,
                      "the write said ok and this frame still has no key: %r" % (self.keyed,))
        keys = [track for track in controller_tracks(self.written) if track["name"] == ARMS["left"]["goal"]]
        self.assertEqual(len(keys), 1, "the saved motion holds %d track(s) for %r" % (len(keys), ARMS["left"]["goal"]))
        self.assertEqual([key["frame"] for key in keys[0]["keys"]], [10],
                         "the written key did not land in the controller's own track: %r" % (keys[0]["keys"],))

    def test_one_undo_takes_the_controller_key_back(self):
        self.assertIs(self.after_undo["controller_key"], False,
                      "undo left the controller key in place: %r" % (self.after_undo,))
        self.assertEqual(self.after_undo["controller_kind"], "controller",
                         "undoing a controller key took the whole track away: %r" % (self.after_undo,))
        self.assertEqual(read_bytes(self.generated), read_bytes(self.undone),
                         "undoing one controller key did not put the project back: %d -> %d bytes"
                         % (len(read_bytes(self.generated)), len(read_bytes(self.undone))))
        print("[T242] state after the undo: %s" % json.dumps(self.depth_after_undo, ensure_ascii=False)[:400])


class TheWholeThingIsOneUndoStepTest(unittest.TestCase):
    """七：撤销一次，图与动作（控制器轨道）都回到生成之前。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t242-undo") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            cls.before = save_project(port, "undo-before.project.json")
            cls.depth_before = ran(ask(port, "state"), "state").get("data", {})
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.after = save_project(port, "undo-after.project.json")
            cls.depth_after = ran(ask(port, "state"), "state").get("data", {})
            cls.undo = ask(port, "undo")
            cls.undone = save_project(port, "undo-undone.project.json")
            cls.depth_undone = ran(ask(port, "state"), "state").get("data", {})
            cls.reading = graph_cells(ran(ask(port, "ik_graph"), "ik_graph (after the undo)"),
                                      "ik_graph (after the undo)")
            cls.controllers = {}
            for side in sorted(ARMS):
                for role in ("goal", "pole"):
                    name = ARMS[side][role]
                    cls.controllers[name] = controller_cells(
                        ran(ask(port, "controller_value", name=name, frame=0), "controller_value %r" % (name,)),
                        "controller_value %r" % (name,))

    def test_one_undo_puts_the_project_back_byte_for_byte(self):
        ran(self.undo, "undo")
        self.assertEqual(self.depth_after["undo_depth"], self.depth_before["undo_depth"] + 1,
                         "the generation did not land exactly one undo step: %r -> %r"
                         % (self.depth_before["undo_depth"], self.depth_after["undo_depth"]))
        self.assertEqual(self.depth_undone["undo_cursor"], self.depth_before["undo_cursor"],
                         "one undo did not walk the cursor back: %r" % (self.depth_undone,))
        self.assertEqual(read_bytes(self.before), read_bytes(self.undone),
                         "undoing the generation did not put the project back (graph + controller tracks together):"
                         " %d -> %d bytes" % (len(read_bytes(self.before)), len(read_bytes(self.undone))))
        self.assertNotEqual(read_bytes(self.before), read_bytes(self.after),
                            "precondition: generating changed the project (otherwise undo proves nothing)")

    def test_after_the_undo_the_graph_and_the_controllers_are_gone(self):
        print("[T242] after one undo: %s" % json.dumps(self.reading, ensure_ascii=False))
        self.assertEqual(self.reading["ik_graph_constraints"], 0,
                         "this session held no graph before the generation, and one undo did not take it away: %r"
                         % (self.reading,))
        self.assertEqual(self.reading["ik_graph_source"], "none",
                         "the graph this session held before the generation came from nowhere: %r" % (self.reading,))
        for name in sorted(self.controllers):
            self.assertEqual(self.controllers[name]["controller_kind"], "missing",
                             "the controller %r outlived the undo: %r" % (name, self.controllers[name]))

    def test_undo_counter_evidence_a_graph_restored_without_the_tracks_is_caught(self):
        document = read_json(self.before)
        the_graph_blob(document).clear()
        the_graph_blob(document).update(the_graph_blob(read_json(self.after)))
        leaked = write_json(work("leak-graph-only.project.json"), document)
        self.assertNotEqual(read_bytes(self.before), read_bytes(leaked),
                            "a project whose graph came back without its controller tracks stayed byte-identical to"
                            " the one before the generation: the byte comparison cannot see it")


def tamper_graph(project_path, mutate):
    """把工程里那一份图换成改过一个字符的那一份（载体是 text 或 text_hex，节数与摘要一起写回去）。"""
    document = read_json(project_path)
    blob = the_graph_blob(document)
    text = blob["text"] if "text" in blob else bytes.fromhex(blob["text_hex"]).decode("utf-8")
    text = mutate(text)
    payload = text.encode("utf-8")
    if "text" in blob:
        blob["text"] = text
        blob.pop("text_hex", None)
    else:
        blob["text_hex"] = payload.hex()
        blob.pop("text", None)
    blob["bytes"] = len(payload)
    blob["sha256"] = hashing.sha256_bytes(payload)
    return write_json(work("tampered-graph.project.json"), document)


def nudge_a_generated_iteration(text):
    entries = graph_entries(text)
    targets = [index for index, one in entries.items() if one.get("source") == "controller"]
    if not targets:
        raise AssertionError("the graph holds no generated constraint to tamper with")
    prefix = "constraint.%d.iterations=" % targets[0]
    lines = []
    for line in text.splitlines():
        if line.startswith(prefix):
            line = prefix + str(int(line[len(prefix):]) + 1)
        lines.append(line)
    return "\n".join(lines) + "\n"


class AGraphThatIsNotThisOneIsRefusedUnlessForcedTest(unittest.TestCase):
    """「图不是刚派生的那一份时点名拒绝；显式 force 才覆盖，整体一次事务」。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t242-force") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.plain = save_project(port, "force-plain.project.json")
        cls.generated_text = graph_text(cls.plain)
        cls.tampered = tamper_graph(cls.plain, nudge_a_generated_iteration)
        cls.tampered_text = graph_text(cls.tampered)
        with PortOnAHostWithNoWindow("t242-force-run") as port:
            ran(ask(port, "open_project", path=cls.tampered), "open_project (the tampered graph)")
            #   产品自己把这份工程再写一遍：字节比较的基准是它，不是我手写的那一份 JSON 的排版。
            cls.roundtrip = save_project(port, "force-roundtrip.project.json")
            cls.refusal = ask(port, "build_controllers")
            cls.refused_project = save_project(port, "force-refused.project.json")
            cls.forced = ask(port, "build_controllers", force="on")
            cls.forced_project = save_project(port, "force-forced.project.json")
            cls.undo = ask(port, "undo")
            cls.undone_project = save_project(port, "force-undone.project.json")

    def test_a_tampered_graph_is_refused_by_name_and_nothing_is_written(self):
        print("[T242] the refusal: %s" % fold(self.refusal.get("text")))
        self.assertNotEqual(self.generated_text, self.tampered_text,
                            "precondition: the tampered graph differs from the generated one")
        self.assertNotEqual(self.refusal.get("exit_code"), 0,
                            "a graph that is not the one this action produces was replaced without force")
        text = self.refusal.get("text") or ""
        self.assertIn("force", text, "the refusal does not say force is what replaces it: %s" % fold(text))
        self.assertEqual(graph_text(self.roundtrip), self.tampered_text,
                         "precondition: the session opened the graph that was tampered with")
        self.assertEqual(read_bytes(self.refused_project), read_bytes(self.roundtrip),
                         "a refused build_controllers changed the project")

    def test_force_replaces_it_as_one_undoable_action(self):
        ran(self.forced, "build_controllers --force on")
        self.assertEqual(graph_text(self.forced_project), self.generated_text,
                         "force did not put the graph this action produces into the session")
        names = [track["name"] for track in controller_tracks(self.forced_project)]
        self.assertEqual(sorted(names), sorted([ARMS[side][role] for side in ARMS for role in ("goal", "pole")]),
                         "replacing the graph changed the controller tracks (%r): the tracks the session already held"
                         " are reused, not made a second time" % (names,))
        ran(self.undo, "undo (the forced build)")
        self.assertEqual(read_bytes(self.undone_project), read_bytes(self.roundtrip),
                         "one undo did not put back the graph (and the tracks) this session held before the forced"
                         " build")


class AModelWhoseChainCannotBeRecognizedIsRefusedByNameTest(unittest.TestCase):
    """六：认不出链的模型点名拒绝、什么都不写（图与动作都前后逐字节相同）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t242-refused") as port:
            for operator, params in door(LEG_MODEL, LEG_MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            cls.before = save_project(port, "refused-model-before.project.json")
            cls.answer = ask(port, "build_controllers")
            cls.after = save_project(port, "refused-model-after.project.json")
            cls.reading = graph_cells(ran(ask(port, "ik_graph"), "ik_graph"), "ik_graph")

    def test_the_refusal_names_the_bones_it_could_not_find(self):
        print("[T242] the refusal: %s" % fold(self.answer.get("text")))
        self.assertNotEqual(self.answer.get("exit_code"), 0,
                            "a model without the standard arm bones was accepted: there is no chain to recognize")
        text = self.answer.get("text") or ""
        missing = [ARMS[side][role] for side in sorted(ARMS) for role in ("arm", "elbow", "wrist") if ARMS[side][role] not in text]
        self.assertEqual(missing, [], "the refusal does not name the standard bones this model lacks (%r): %s"
                         % (missing, fold(text)))

    def test_nothing_was_written(self):
        self.assertEqual(read_bytes(self.before), read_bytes(self.after),
                         "a refused build_controllers changed the project (%d -> %d bytes)"
                         % (len(read_bytes(self.before)), len(read_bytes(self.after))))
        self.assertEqual(self.reading["ik_graph_constraints"], 0,
                         "a refused build_controllers installed a graph: %r" % (self.reading,))
        self.assertEqual(controller_tracks(self.after), [], "a refused build_controllers created a controller track")


class TheFoldRightAfterGeneratingIsTheSourceActionTest(unittest.TestCase):
    """八（与票 07 联测）：生成完立刻折叠与源动作逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.source_bytes = read_bytes(MOTION)
        with PortOnAHostWithNoWindow("t242-fold") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            cls.before = save_project(port, "fold-before.project.json")
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.reading = graph_cells(ran(ask(port, "ik_graph"), "ik_graph"), "ik_graph")
            cls.after = save_project(port, "fold-after.project.json")
        with PortOnAHostWithNoWindow("t242-fold-derive") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            ran(ask(port, "build_ik_graph"), "build_ik_graph (a derivation of this model's own IK)")
            cls.derived = save_project(port, "fold-derived.project.json")
        cls.derived_path = work("derived.ikgraph")
        with open(cls.derived_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(graph_text(cls.derived))
        cls.generated_path = work("generated.ikgraph")
        with open(cls.generated_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(graph_text(cls.after))

    def test_generating_leaves_nothing_for_the_fold_to_do(self):
        print("[T242] driven frames after generating: %r" % (self.reading["ik_graph_driven_frames"],))
        self.assertEqual(self.reading["ik_graph_driven_frames"], 0,
                         "a frame is driven right after generating, so the fold would do something: %r"
                         % (self.reading,))
        self.assertEqual(motion_section(self.before), motion_section(self.after),
                         "generating changed the session's motion, so 'fold right after generating' is not the source"
                         " action any more")

    def test_collapsing_that_motion_is_the_source_action_byte_for_byte(self):
        out = work("folded.vmd")
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", MOTION, "--bindings", self.derived_path,
                        "--output", out)
        self.assertEqual(proc.returncode, 0, "the fold refused this motion + the graph the same session derives: %s"
                         % fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(out), "the fold wrote no product")
        self.assertEqual(read_bytes(out), self.source_bytes,
                         "the fold right after generating is not the source action byte for byte (%d vs %d bytes)"
                         % (len(read_bytes(out)), len(self.source_bytes)))
        self.assertIn("no controller of this graph carries a key", proc.stdout + proc.stderr,
                      "the fold does not report that it solved nothing: %s" % fold(proc.stdout + proc.stderr))

    def test_the_cli_fold_refuses_the_generated_graph_by_name(self):
        """跨票的边界，钉住它：CLI 折叠读的是磁盘上的动作，而 VMD 没有控制器轨道的位置。"""
        out = work("folded-generated.vmd")
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", MOTION, "--bindings", self.generated_path,
                        "--output", out)
        self.assertNotEqual(proc.returncode, 0,
                            "the CLI fold accepted a graph whose controllers live in a session's motion, and a VMD has"
                            " no place for them: %s" % fold(proc.stdout + proc.stderr))
        self.assertIn(ARMS["left"]["goal"], proc.stdout + proc.stderr,
                      "the refusal does not name the controller it could not resolve: %s"
                      % fold(proc.stdout + proc.stderr))
        self.assertFalse(os.path.isfile(out), "the refused fold still wrote a product")

    def test_fold_counter_evidence_a_driven_chain_is_caught(self):
        """反证：把生成的那条约束改成骨目标并指向肘，折叠真的动起来 -> 输出不再是源动作的字节。"""
        text = graph_text(self.after)
        bones = bones_by_name(inspect_model(MODEL))
        #   两条生成的约束都改成骨目标（节点指向一根在动作里有键的骨），左臂那条指向肘：折叠就真的动了。
        goal_of = {ARMS["left"]["wrist"]: ARMS["left"]["elbow"]}
        goals = {}
        for index, one in graph_entries(text).items():
            if one.get("source") != "controller":
                continue
            wrist = one.get("end.name", "")
            goals[index] = goal_of.get(wrist, wrist)
        lines = []
        for line in text.splitlines():
            key = line.partition("=")[0]
            for index, bone in goals.items():
                prefix = "constraint.%d." % index
                if key == prefix + "goal.kind":
                    line = key + "=bone"
                elif key == prefix + "goal.bone":
                    line = key + "=%d" % bones[bone]["index"]
                elif key == prefix + "goal.bone.name":
                    line = key + "=" + bone
                elif key in (prefix + "goal.controller", prefix + "pole.controller"):
                    line = key + "="
            lines.append(line)
        driven = "\n".join(lines) + "\n"
        self.assertTrue(goals, "precondition: the generated graph holds constraints to drive")
        path = work("driven.ikgraph")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(driven)
        out = work("folded-driven.vmd")
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", MOTION, "--bindings", path, "--output", out)
        self.assertEqual(proc.returncode, 0, "the counter-proof's graph was refused (it proves nothing then): %s"
                         % fold(proc.stdout + proc.stderr))
        self.assertNotEqual(read_bytes(out), self.source_bytes,
                            "a graph that drives the left arm by a keyed bone goal folded to the source bytes: the byte"
                            " comparison of this module cannot see a fold that moves something")


class MikuGetsTheArmPairAndKeepsItsOwnChainsTest(unittest.TestCase):
    """五：miku（require_miku()，缺了就红）上生成：手臂那一对出现，模型自己那几条一字不变。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.path = ground_truth.require_miku()
        with PortOnAHostWithNoWindow("t242-miku") as port:
            for operator, params in door(cls.path):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            cls.before = save_project(port, "miku-before.project.json")
            cls.answer = ask(port, "build_controllers")
            cls.reading = graph_cells(ran(cls.answer, "build_controllers"), "build_controllers")
            cls.after = save_project(port, "miku-after.project.json")
        with PortOnAHostWithNoWindow("t242-miku-derive") as port:
            for operator, params in door(cls.path):
                ran(ask(port, operator, **params), "%s %s" % (operator, params))
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            cls.derived_project = save_project(port, "miku-derived.project.json")
        cls.model = inspect_model(cls.path)
        cls.text = graph_text(cls.after)
        cls.derived_text = graph_text(cls.derived_project)

    def test_the_arm_pair_appears(self):
        print("[T242] miku: %s" % fold(self.answer.get("text"), 700))
        ran(self.answer, "build_controllers on this model")
        self.assertEqual(self.reading["ik_graph_generated"], ARMS_WITH_IK,
                         "two arm chains were generated, and the reading says %r: %r"
                         % (self.reading["ik_graph_generated"], self.reading))
        entries = generated_entries(self.text)
        self.assertEqual(chain_problems(entries, self.model), [],
                         "miku's generated chains are not the declared arm chains: %r"
                         % ([one.get("name") for one in entries],))

    def test_the_models_own_chains_are_untouched(self):
        before = blocks_with_source(self.derived_text, "model")
        after = blocks_with_source(self.text, "model")
        self.assertEqual(sorted(before), sorted(after),
                         "generating on miku changed the constraints derived from its own IK: %r -> %r"
                         % (sorted(before), sorted(after)))
        differing = [name for name in sorted(before) if before[name] != after[name]]
        self.assertEqual(differing, [], "generating on miku changed a constraint the model brought with it: %r"
                                        % (differing,))
        legs = [name for name in after if any(name.endswith(ik_bone) for ik_bone in ("左足ＩＫ", "右足ＩＫ"))]
        self.assertEqual(len(legs), 2, "miku's two leg chains are not both in the graph any more: %r" % (sorted(after),))

    def test_the_generated_miku_controllers_are_captured_in_the_shoulder(self):
        with PortOnAHostWithNoWindow("t242-miku-read") as port:
            ran(ask(port, "open_project", path=self.after), "open_project miku-after")
            for side in sorted(ARMS):
                for role in ("goal", "pole"):
                    name = ARMS[side][role]
                    reading = controller_cells(ran(ask(port, "controller_value", name=name, frame=0),
                                                   "controller_value %r" % (name,)),
                                               "controller_value %r" % (name,))
                    self.assertEqual(reading["controller_kind"], "controller",
                                     "%r is not a controller on miku: %r" % (name, reading))
                    self.assertTrue(reading["controller_parent"].startswith(ARMS[side]["shoulder"][:2]),
                                    "%r was captured in %r, and this model's shoulder bone is the one above %r"
                                    % (name, reading["controller_parent"], ARMS[side]["arm"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
