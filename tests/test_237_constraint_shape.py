#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：一条约束能说「目标是控制器」、能带极向量、能自报来源。

判据只判产品面：算子的退出码与拒词、产品自报的读数（ik_graph 那条阅读的四格）、盘上的产物字节。
期望值来自票面写下的图文本 v2 键表（规范），不来自被测实现。

一、正控：一份手写的 v2 图（一条骨目标 + 一条控制器目标 + 一条极向量）读得进去、写得回来，
    逐字节稳定；同一份图在会话的 ik_graph 读数里报成 derived=1 / generated=1 / constraints=2。
二、反证（都按名拒绝、退出码非零）：
    缺一条约束的极向量那一格（missing key）、未知键、重复键、
    换一份模型来读（点名是名字还是骨数对不上）、
    版本 1 的图（点名版本号与原因：帐没有去处）。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
OTHER_MODEL = os.path.join(FIXTURES, "append-chain.pmx")
WORK = tmp_root.tmp_dir("t237-constraint-shape")

MODEL_NAME = "左脚ＩＫ"
BONE_COUNT = 6
IK_BONE = "左足ＩＫ"
HIP, KNEE, ANKLE = "左足", "左ひざ", "左足首"


def run_mmdm(*argv, env=None):
    base = dict(os.environ)
    for name in ("MMDM_TAKEOVER_BYPASS", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_GIZMO_IGNORE_CONSTRAINT"):
        base.pop(name, None)
    base.update(env or {})
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=base)


def graph_text(constraints, model_name=MODEL_NAME, bone_count=BONE_COUNT):
    """按票面的 v2 键表拼一份图：每一格都写出来，读器要求每一格都在。"""
    out = ["mmdm.ik.constraint-graph/2",
           "model.name=%s" % model_name,
           "model.bone.count=%d" % bone_count,
           "constraint.count=%d" % len(constraints)]
    for index, one in enumerate(constraints):
        at = "constraint.%d." % index
        out += [
            at + "name=" + one["name"],
            at + "end.bone=%d" % one["end_bone"],
            at + "end.name=" + one["end_name"],
            at + "goal.kind=" + one["goal_kind"],
            at + "goal.bone=%d" % one["goal_bone"],
            at + "goal.bone.name=" + one["goal_bone_name"],
            at + "goal.controller=" + one["goal_controller"],
            at + "goal.position=" + one["goal_position"],
            at + "pole.controller=" + one["pole_controller"],
            at + "source=" + one["source"],
            at + "iterations=%d" % one["iterations"],
            at + "link.count=%d" % len(one["links"]),
        ]
        for k, link in enumerate(one["links"]):
            at_link = at + "link.%d." % k
            out += [
                at_link + "bone=%d" % link["bone"],
                at_link + "name=" + link["name"],
                at_link + "limit=" + link["limit"],
                at_link + "lower.degrees=" + link["lower"],
                at_link + "upper.degrees=" + link["upper"],
            ]
    return "\n".join(out) + "\n"


def bone_goal_constraint(**override):
    one = {
        "name": "pmx_ik.5." + IK_BONE,
        "end_bone": 3,
        "end_name": ANKLE,
        "goal_kind": "bone",
        "goal_bone": 5,
        "goal_bone_name": IK_BONE,
        "goal_controller": "",
        "goal_position": "0,0,0",
        "pole_controller": "",
        "source": "model",
        "iterations": 40,
        "links": [
            {"bone": 1, "name": HIP, "limit": "off", "lower": "0,0,0", "upper": "0,0,0"},
            {"bone": 2, "name": KNEE, "limit": "on", "lower": "-180,0,0", "upper": "-0.498473287,0,0"},
        ],
    }
    one.update(override)
    return one


def controller_goal_constraint(**override):
    one = bone_goal_constraint(name="arm.ik.target")
    one.update({
        "goal_kind": "controller",
        "goal_bone": -1,
        "goal_bone_name": "",
        "goal_controller": IK_BONE,
        "pole_controller": KNEE,
        "source": "controller",
    })
    one.update(override)
    return one


def write_graph(name, text):
    path = os.path.join(WORK, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_graph(path):
    """用产品自己把它读进来再写出去：gizmo_dump 读图、装配摘要、并且把会话手上那一份写到 --ik-graph-out。"""
    out_path = os.path.join(WORK, "roundtrip-" + os.path.basename(path))
    if os.path.isfile(out_path):
        os.remove(out_path)
    proc = run_mmdm("gizmo_dump", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--frame", "0",
                    "--viewport-size", "320x200", "--ik-graph", path, "--ik-graph-out", out_path,
                    "--op", "select:5",
                    "--output", os.path.join(WORK, "dump-" + os.path.basename(path)))
    return proc, out_path


def parse_dump(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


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



class AWellFormedGraphTest(unittest.TestCase):
    """一、正控：骨目标 + 控制器目标 + 极向量，写得出去、读得回来、逐字节稳定。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.text = graph_text([bone_goal_constraint(), controller_goal_constraint()])
        cls.graph = write_graph("mixed.ikgraph", cls.text)
        cls.proc, cls.roundtrip = read_graph(cls.graph)

    def test_the_product_reads_a_bone_goal_and_a_controller_goal(self):
        self.assertEqual(self.proc.returncode, 0,
                         "a graph with a bone goal and a controller goal (and one pole vector) was refused: %s%s"
                         % (self.proc.stdout, self.proc.stderr))
        self.assertTrue(os.path.isfile(self.roundtrip), "the entry wrote no graph back (nothing to compare)")

    def test_the_round_trip_is_byte_for_byte_stable(self):
        self.assertEqual(read_bytes(self.graph), read_bytes(self.roundtrip),
                         "the graph the product hands back is not the graph it read (read and write disagree) - the "
                         "text it wrote is:\n%s" % read_bytes(self.roundtrip).decode("utf-8", "replace"))


class TheReadingCountsBothSourcesTest(unittest.TestCase):
    """一（读数那一半）：会话自己报这张图里几条来自模型、几条来自控制器。"""

    def test_the_cells_split_the_graph_by_its_source(self):
        os.makedirs(WORK, exist_ok=True)
        text = graph_text([bone_goal_constraint(), controller_goal_constraint()])
        project = os.path.join(WORK, "sources.project.json")
        with PortOnAHostWithNoWindow("t237-shape") as port:
            for operator, params in door(LEG_MODEL, LEG_MOTION):
                answer = entry_answer(port, operator, params)
                self.assertEqual(answer.get("exit_code"), 0, "%s answered %r" % (operator, answer))
            #   先让会话手上有一份图（派生），工程才带 blob 那一格；随后把 blob 换成我按票面键表手写的那一份。
            built = entry_answer(port, "build_ik_graph", {})
            self.assertEqual(built.get("exit_code"), 0, "build_ik_graph answered %r" % (built,))
            saved = entry_answer(port, "save_project", {"path": project})
            self.assertEqual(saved.get("exit_code"), 0, "save_project answered %r" % (saved,))
        with open(project, encoding="utf-8") as handle:
            document = json.load(handle)
        #   工程里的图是不透明的 blob（十六进制载体），跟模型走（单模型时在第一段里）：
        #   只换它的内容，节数与摘要跟着它一起写回去。
        blob = document["scene"]["models"][0]["ik_graph"]
        payload = text.encode("utf-8")
        if "text" in blob:
            blob["text"] = text
            blob.pop("text_hex", None)
        else:
            blob["text_hex"] = payload.hex()
            blob.pop("text", None)
        blob["bytes"] = len(payload)
        blob["sha256"] = hashing.sha256_bytes(payload)
        with open(project, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle)
        with PortOnAHostWithNoWindow("t237-shape-reading") as port:
            opened = entry_answer(port, "open_project", {"path": project})
            self.assertEqual(opened.get("exit_code"), 0,
                             "the session could not open the project carrying the hand written graph: %r" % (opened,))
            answer = entry_answer(port, "ik_graph", {})
            self.assertEqual(answer.get("exit_code"), 0, "the ik_graph reading answered %r" % (answer,))
        data = answer.get("data") or {}
        for cell in ("ik_graph_constraints", "ik_graph_derived", "ik_graph_generated", "ik_graph_source"):
            self.assertIn(cell, data, "the ik_graph reading carries no %s cell: %r" % (cell, sorted(data)))
        print("T237 reading: constraints=%s derived=%s generated=%s driven=%s source=%s"
              % (data["ik_graph_constraints"], data["ik_graph_derived"], data["ik_graph_generated"],
                 data.get("ik_graph_driven_frames"), data["ik_graph_source"]))
        self.assertEqual(data["ik_graph_constraints"], 2, "the graph I wrote has two constraints: %r" % (data,))
        self.assertEqual(data["ik_graph_derived"], 1, "exactly one constraint says source=model: %r" % (data,))
        self.assertEqual(data["ik_graph_generated"], 1,
                         "exactly one constraint says source=controller - the reading cannot tell the two apart: %r"
                         % (data,))
        self.assertEqual(data["ik_graph_derived"] + data["ik_graph_generated"], data["ik_graph_constraints"],
                         "the two counts do not add up to the number of constraints: %r" % (data,))


class AMisspelledGraphIsRefusedByNameTest(unittest.TestCase):
    """二、反证：缺一格、未知键、重复键都按名拒绝，不静默补默认值。"""

    def refused(self, name, text, needle):
        os.makedirs(WORK, exist_ok=True)
        path = write_graph(name, text)
        proc, out_path = read_graph(path)
        self.assertNotEqual(proc.returncode, 0, "a graph that %s was accepted:\n%s" % (needle, text))
        self.assertFalse(os.path.isfile(out_path), "the refused run still wrote a graph back")
        self.assertIn(needle, proc.stdout + proc.stderr,
                      "the refusal does not name what is wrong (it should say %r): %s%s"
                      % (needle, proc.stdout, proc.stderr))

    def test_a_constraint_missing_its_pole_vector_cell_is_refused(self):
        one = bone_goal_constraint()
        text = graph_text([one, controller_goal_constraint()])
        broken = "\n".join(line for line in text.splitlines()
                           if not line.startswith("constraint.1.pole.controller=")) + "\n"
        self.refused("no-pole.ikgraph", broken, "missing key 'constraint.1.pole.controller'")

    def test_an_unknown_key_is_refused(self):
        text = graph_text([bone_goal_constraint()]) + "constraint.0.pole.vector=" + KNEE + "\n"
        self.refused("unknown-key.ikgraph", text, "unknown key 'constraint.0.pole.vector'")

    def test_a_duplicate_key_is_refused(self):
        text = graph_text([bone_goal_constraint()]) + "constraint.0.source=controller\n"
        self.refused("duplicate-key.ikgraph", text, "duplicate key 'constraint.0.source'")

    def test_a_goal_kind_that_is_not_one_of_the_three_is_refused(self):
        text = graph_text([bone_goal_constraint(goal_kind="target")])
        self.refused("bad-kind.ikgraph", text, "goal.kind': expected 'bone', 'controller' or 'point'")

    def test_a_source_that_is_not_one_of_the_two_is_refused(self):
        text = graph_text([bone_goal_constraint(source="generated")])
        self.refused("bad-source.ikgraph", text, "source': expected 'model' or 'controller'")


class AVersionOneGraphIsRefusedByNameTest(unittest.TestCase):
    """二、反证：版本 1 的图按名拒绝，拒词点名版本号与原因（账没有去处）。"""

    def test_the_old_magic_is_refused_with_the_version_and_the_reason(self):
        os.makedirs(WORK, exist_ok=True)
        text = graph_text([bone_goal_constraint()]).replace("mmdm.ik.constraint-graph/2",
                                                           "mmdm.ik.constraint-graph/1", 1)
        path = write_graph("v1.ikgraph", text)
        proc, out_path = read_graph(path)
        self.assertNotEqual(proc.returncode, 0, "a version 1 graph was read by this build:\n%s" % text)
        self.assertFalse(os.path.isfile(out_path), "the refused run still wrote a graph back")
        blob = proc.stdout + proc.stderr
        self.assertIn("mmdm.ik.constraint-graph/1", blob, "the refusal does not name the version it found: %s" % blob)
        self.assertIn("mmdm.ik.constraint-graph/2", blob, "the refusal does not name the version it reads: %s" % blob)
        self.assertIn("takeover account", blob,
                      "the refusal does not say WHY version 1 has no home any more (the account is gone): %s" % blob)


class AnotherModelsGraphIsRefusedByNameTest(unittest.TestCase):
    """二、反证：换一份模型来读时按名拒绝，拒词点名是名字还是骨数对不上。"""

    def test_a_different_bone_count_is_refused_by_name(self):
        os.makedirs(WORK, exist_ok=True)
        path = write_graph("bones.ikgraph", graph_text([bone_goal_constraint()], bone_count=BONE_COUNT + 1))
        proc, out_path = read_graph(path)
        self.assertNotEqual(proc.returncode, 0, "a graph built for another bone count was applied")
        self.assertFalse(os.path.isfile(out_path), "the refused run still wrote a graph back")
        blob = proc.stdout + proc.stderr
        self.assertIn(str(BONE_COUNT + 1), blob, "the refusal does not name the bone count it was built for: %s" % blob)
        self.assertIn(str(BONE_COUNT), blob, "the refusal does not name the bone count of this model: %s" % blob)

    def test_a_different_model_name_is_refused_by_name(self):
        os.makedirs(WORK, exist_ok=True)
        path = write_graph("model.ikgraph", graph_text([bone_goal_constraint()], model_name="another-model"))
        proc, out_path = read_graph(path)
        self.assertNotEqual(proc.returncode, 0, "a graph built for another model was applied")
        self.assertFalse(os.path.isfile(out_path), "the refused run still wrote a graph back")
        blob = proc.stdout + proc.stderr
        self.assertIn("another-model", blob, "the refusal does not name the model the graph was built for: %s" % blob)
        self.assertIn(MODEL_NAME, blob, "the refusal does not name the model it was applied to: %s" % blob)

    def test_a_controller_name_that_resolves_to_nothing_is_refused_by_name(self):
        os.makedirs(WORK, exist_ok=True)
        path = write_graph("controller.ikgraph",
                           graph_text([bone_goal_constraint(), controller_goal_constraint(goal_controller="肘の控制器")]))
        proc, out_path = read_graph(path)
        self.assertNotEqual(proc.returncode, 0, "a controller name nothing resolves was accepted")
        self.assertFalse(os.path.isfile(out_path), "the refused run still wrote a graph back")
        blob = proc.stdout + proc.stderr
        self.assertIn("肘の控制器", blob, "the refusal does not name the controller: %s" % blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
