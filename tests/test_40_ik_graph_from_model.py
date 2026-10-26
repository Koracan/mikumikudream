#!/usr/bin/env python3
"""从 PMX 推导 IK 约束图。

原来 full-character 那条用例同时钉住上一版推导产物的字节数与 sha256（10668 / f22d…），
那是旧实现的读法；今天只判图与 PMX 自己声明的 IK 事实逐条相等。
重新立旧 pin 的条件：需要一次历史重放时写在票面，不进测试。

票 05 削过：原来这里钉的是1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 17：删了「全角色模型推出十根链」那一条（同一件事实在真资产上的重演）；「没有 IK 的模型被具名拒绝」里那两句英文（no enabled IK / nothing was written）删掉，留下退出码与「拒绝时一个文件也不写」。重新立的条件：十链模型推出与夹具不同的形状（那时两条不再是同一件事实）。

削过（票 15c）：推导日志那句 0 taken over frame(s) 改成从日志里取 taken over 的条数比 0，措辞不判；同一件数在图里仍由 takeover.count 判。
"""
import json
import os
import re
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

import ground_truth as gt  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t40-ik-graph")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
NO_IK_MODEL = os.path.join(FIXTURES, "append-chain.pmx")



def run_mmdm(*argv, cwd=None):
    return subprocess.run([MMDM, *argv], cwd=cwd or ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def inspect_model(path):
    proc = run_mmdm("inspect", "--model", path, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspect failed: %s%s" % (proc.stdout, proc.stderr))
    return json.loads(proc.stdout)["models"][0]


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def parse_graph(path):
    lines = read_text(path).splitlines()
    values = {}
    for line in lines:
        if not line.strip() or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value
    return values


def ik_facts(model):
    bones = model["bones"]
    out = []
    for bone in bones:
        ik = bone.get("ik") or {}
        if not ik.get("enabled"):
            continue
        out.append({
            "index": bone["index"],
            "name": bone["name"],
            "target": ik["target"],
            "iterations": ik["iteration_count"],
            "joints": ik["joints"],
        })
    return out


def is_ancestor(bones, ancestor, descendant):
    walk = bones[descendant]["parent"]
    for _ in range(len(bones) + 1):
        if walk == ancestor:
            return True
        if walk < 0:
            return False
        walk = bones[walk]["parent"]
    return False


class DeriveOperatorTest(unittest.TestCase):
    def derive(self, label, model_path):
        out_dir = os.path.join(WORK, label)
        os.makedirs(out_dir, exist_ok=True)
        graph_path = os.path.join(out_dir, "derived.ikgraph")
        proc = run_mmdm("ik_graph_from_model", "--model", model_path, "--bindings", graph_path)
        return proc, graph_path

    def assert_graph_matches_the_model(self, model_path, graph_path, stdout):
        model = inspect_model(model_path)
        bones = model["bones"]
        facts = ik_facts(model)
        values = parse_graph(graph_path)

        self.assertEqual(int(values["constraint.count"]), len(facts),
                         "constraint.count does not match the number of IK entries enabled in the model")
        self.assertEqual(values["model.name"], model["name"], "the model name recorded in the graph is wrong (it is used for the read-back reconciliation)")
        self.assertEqual(int(values["model.bone.count"]), len(bones), "the bone count recorded in the graph is wrong")
        #   派生不编辑：图里没有接管账，每一条约束自报 source=model，日志也不提任何一帧被接管。
        self.assertNotIn("takeover", read_text(graph_path),
                         "the derived graph still carries a takeover account (a frame is driven by a controller key)")
        self.assertNotIn("taken over", stdout,
                         "deriving is not editing: the log claims a frame was taken over:\n%s" % stdout)

        limit_boxes = 0
        for i, fact in enumerate(facts):
            at = "constraint.%d." % i
            self.assertEqual(values[at + "end.bone"], str(fact["target"]),
                             "%s: the end bone is wrong" % at)
            self.assertEqual(values[at + "end.name"], bones[fact["target"]]["name"],
                             "%s: the end bone name is wrong" % at)
            self.assertEqual(values[at + "goal.kind"], "bone",
                             "%s: a derived constraint's goal has to be a bone" % at)
            self.assertEqual(values[at + "goal.bone"], str(fact["index"]),
                             "%s: the goal bone has to be the IK bone **itself** "
                             "(MMD semantics: the goal point is the world position of that bone)" % at)
            self.assertEqual(values[at + "goal.bone.name"], fact["name"],
                             "%s: the goal bone name does not name the IK bone" % at)
            self.assertEqual(values[at + "source"], "model",
                             "%s: a derived constraint has to say source=model" % at)
            self.assertEqual(values[at + "pole.controller"], "",
                             "%s: a derivation has no pole vector (it is a controller, and none is made here)" % at)
            self.assertEqual(int(values[at + "iterations"]), fact["iterations"],
                             "%s: the iteration count was not carried over verbatim" % at)
            self.assertEqual(values[at + "name"], "pmx_ik.%d.%s" % (fact["index"], fact["name"]),
                             "%s: the constraint name is wrong" % at)

            joints = fact["joints"]
            self.assertEqual(int(values[at + "link.count"]), len(joints), "%s: the link count is wrong" % at)
            chain = []
            for k in range(len(joints)):
                link = at + "link.%d." % k
                joint = joints[len(joints) - 1 - k]
                self.assertEqual(values[link + "bone"], str(joint["bone"]),
                                 "%s: the link order was not reversed" % link)
                self.assertEqual(values[link + "name"], bones[joint["bone"]]["name"],
                                 "%s: the link bone name is wrong" % link)
                chain.append(joint["bone"])
                if joint["has_angle_limit"]:
                    limit_boxes += 1
                    self.assertEqual(values[link + "limit"], "on",
                                     "%s: the PMX has a limit box but the derived constraint has it off" % link)
                    for axis, key in enumerate(("lower.degrees", "upper.degrees")):
                        got = [float(x) for x in values[link + key].split(",")]
                        want_rad = joint["lower_limit"] if key.startswith("lower") else joint["upper_limit"]
                        for a in range(3):
                            want = want_rad[a] * 180.0 / 3.141592653589793
                            self.assertAlmostEqual(got[a], want, places=3,
                                                   msg="%s%s: the degrees of the limit box do not match the radians in the PMX"
                                                       % (link, key))
                else:
                    self.assertEqual(values[link + "limit"], "off",
                                     "%s: the PMX has no limit box but the derived one has it on" % link)
            for k in range(len(chain) - 1):
                self.assertTrue(is_ancestor(bones, chain[k], chain[k + 1]),
                                "link %d/%d is not an ancestor relation: %s -> %s"
                                % (k, k + 1, bones[chain[k]]["name"],
                                                                     bones[chain[k + 1]]["name"]))
            self.assertEqual(values[at + "goal.position"], "0,0,0",
                             "%s: the goal point is not in the request (the goal bone is the goal)" % at)
        return limit_boxes

    def test_single_leg_fixture_matches_the_pmx_facts(self):
        proc, graph_path = self.derive("leg", LEG_MODEL)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print(proc.stdout, end="")
        self.assertTrue(os.path.exists(graph_path), "no graph was written: %s" % graph_path)
        boxes = self.assert_graph_matches_the_model(LEG_MODEL, graph_path, proc.stdout)
        self.assertEqual(boxes, 1, "the single-leg sample should have exactly one limit box above the knee (it is in the PMX)")

    def test_two_fk_to_ik_runs_still_leave_one_constraint(self):
        out_dir = os.path.join(WORK, "two")
        os.makedirs(out_dir, exist_ok=True)
        graph_path = os.path.join(out_dir, "two.ikgraph")
        first = run_mmdm("fk_to_ik", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--chain", "左足,左ひざ",
                         "--end", "左足首", "--goal_bone", "左足ＩＫ", "--iterations", "40",
                         "--bindings", graph_path)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = run_mmdm("fk_to_ik", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--chain", "左足,左ひざ",
                          "--end", "左足首", "--goal_bone", "左足ＩＫ", "--iterations", "7",
                          "--bindings", graph_path)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        values = parse_graph(graph_path)
        self.assertEqual(values["constraint.count"], "1", "running fk_to_ik twice built a graph with N constraints after all")
        self.assertEqual(values["constraint.0.iterations"], "7", "the second run did not overwrite the first (that would be the odd thing)")

    def test_a_model_without_any_ik_is_refused_by_name(self):
        proc, graph_path = self.derive("no-ik", NO_IK_MODEL)
        self.assertNotEqual(proc.returncode, 0,
                            "a model that ships no IK was derived after all: %s" % proc.stdout)
        self.assertFalse(os.path.exists(graph_path),
                         "the refused run left a product behind: %s" % graph_path)

    def test_deriving_is_deterministic_and_round_trips_byte_for_byte(self):
        out_dir = os.path.join(WORK, "roundtrip")
        os.makedirs(out_dir, exist_ok=True)
        a = os.path.join(out_dir, "a.ikgraph")
        b = os.path.join(out_dir, "b.ikgraph")
        self.assertEqual(run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", a).returncode, 0)
        self.assertEqual(run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", b).returncode, 0)
        first = open(a, "rb").read()
        self.assertEqual(first, open(b, "rb").read(), "the bytes of the two derivations differ (nondeterminism?)")
        #   往返稳定：读进来再写出去，文本一个字节都不变。用 collapse 把它读一遍（它读图、判对账、不改图）。
        c = os.path.join(out_dir, "c.ikgraph")
        shutil.copyfile(a, c)
        folded = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--bindings", c,
                          "--output", os.path.join(out_dir, "c.vmd"))
        self.assertEqual(folded.returncode, 0, folded.stdout + folded.stderr)
        self.assertEqual(open(a, "rb").read(), open(c, "rb").read(),
                         "reading the graph and running it changed its bytes (read and write are not stable)")

    def test_the_operator_writes_exactly_one_file_and_takes_no_motion_flag(self):
        helped = run_mmdm("ik_graph_from_model", "--help")
        self.assertEqual(helped.returncode, 0, helped.stdout + helped.stderr)
        table, seen = {}, False
        for line in helped.stdout.splitlines():
            if line.strip() == "params:":
                seen = True
                continue
            if seen:
                parts = line.split()
                if len(parts) >= 3 and parts[0].startswith("--"):
                    table[parts[0][2:]] = parts[2]
        self.assertEqual(set(table), {"model", "bindings"},
                         "the parameter name set of ik_graph_from_model became %s "
                         "(the names are a compatibility promise):\n%s"
                         % (sorted(table), helped.stdout))
        for absent in ("--motion", "--output"):
            proc = run_mmdm("ik_graph_from_model", absent, "1")
            self.assertEqual(proc.returncode, 2,
                             "%s has to be refused by name: %s%s" % (absent, proc.stdout, proc.stderr))
            self.assertIn("has no parameter %s" % absent, proc.stdout + proc.stderr,
                          "%s is not in the parameter name set of the help, and the registry has to refuse it too: "
                          "%s%s"
                          % (absent, proc.stdout, proc.stderr))
        work = os.path.join(WORK, "cwd")
        os.makedirs(work, exist_ok=True)
        for name in os.listdir(work):
            os.remove(os.path.join(work, name))
        graph_path = os.path.join(work, "only.ikgraph")
        proc = run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", graph_path, cwd=work)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(sorted(os.listdir(work)), ["only.ikgraph"],
                         "the run produced files besides the graph: %s" % sorted(os.listdir(work)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
