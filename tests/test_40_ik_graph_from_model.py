#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 40：`ik_graph_from_model`（**唯一**能建出 N 条约束的图的入口）的判据。

为什么要有这个算子（上一轮的实测）：`fk_to_ik` 连跑两次仍然是 `constraint.count=1`（第二次
覆盖第一次）⇒「派生 PMX 自带的每一条 IK」today 没有任何入口。而只带一条链的图**不够**：
miku 的 左足ＩＫ 与 左つま先ＩＫ 共用链节 左足首，图里只有 左足ＩＫ 时 collapse 被票 31 的边界守卫
点名拒绝（tests/test_40_ik_derive_fold.py 里跑这条 A/B）。

反证与独立生产者（本文件一位实现都不信）：
  * 期望值来自 `mmdm inspect --format json` 读出来的 **PMX 事实**（enabled IK 的条数、目标骨、
    关节表、迭代数、限位盒的弧度值）—— 不是被测实现自己印的数；
  * 「链序必须反转」用**父子关系**独立验证：links[k] 必须是 links[k+1] 的祖先（PMX 的关节表是
    末端在前）；
  * 两条**指名反证**：没有 enabled IK 的模型 ⇒ 点名拒绝；派生出来的图套到**另一个模型**上 ⇒ 点名拒绝。

跑法：<python> tests/run_all.py（或 cmd //c tools\\test.bat）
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt  # noqa: E402  —— 不可提交资产定位的**唯一**实现

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t40_derive")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
NO_IK_MODEL = os.path.join(FIXTURES, "append-chain.pmx")

#: ★ 实测值，不是外推 ★ miku（Tda式ミク・アペンド，206 骨）的自带 IK：10 条 / 47 个链节。
#: 图的文本大小 = **10668 字节**（sha256 见下）。上一轮的**原型**（Python，用 double 把 PMX 的
#: 弧度换成度）给出 10698 字节；差的 30 字节 = 每一条启用的限位盒那两行：真正的写侧
#: （ik_constraint_graph.cpp:55-57 的 format_limit_degrees）格式的是 **float32 度**
#: （-180 而不是 -180.000005、-0.5 而不是 -0.499999996，10 条里 2 条有盒子 ⇒ 30 字节）。
#: 判据取的是**实现写出来的那份字节**，并把差值原因写在这里（比外推与「约 10 KB」都可查）。
MIKU_GRAPH_BYTES = 10668
MIKU_GRAPH_SHA256 = "f22dabeae5500b28c0f9af1ac113a5e6a2d70e110a1159963ad4f0c73f577159"


def run_mmdm(*argv, cwd=None, timeout=900):
    return subprocess.run([MMDM, *argv], cwd=cwd or ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def inspect_model(path):
    proc = run_mmdm("inspect", "--model", path, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspect failed: %s%s" % (proc.stdout, proc.stderr))
    return json.loads(proc.stdout)["models"][0]


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def parse_graph(path):
    """把 .ikgraph 文本读成 dict（**独立**的一份极小解析器：本文件只读它要断言的键）。"""
    lines = read_text(path).splitlines()
    values = {}
    for line in lines:
        if not line.strip() or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value
    return values


def ik_facts(model):
    """PMX 事实（独立生产者 = mmdm inspect）：enabled 的 IK 骨，按骨下标升序。"""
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
    """descendant 沿 parent 链能不能走到 ancestor（独立于被测实现：只用 inspect 的父子表）。"""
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
        """派生出来的图逐条对上 PMX 事实（inspect）：条数 / 目标 / 链序反转 / 迭代数 / 限位盒。"""
        model = inspect_model(model_path)
        bones = model["bones"]
        facts = ik_facts(model)
        values = parse_graph(graph_path)

        self.assertEqual(int(values["constraint.count"]), len(facts),
                         "constraint.count 与模型里 enabled 的 IK 条数不一致")
        self.assertEqual(values["model.name"], model["name"], "图里记的模型名不对（回读对账用）")
        self.assertEqual(int(values["model.bone.count"]), len(bones), "图里记的骨数不对")
        self.assertEqual(int(values["takeover.count"]), 0,
                         "派生**不是**编辑：逐帧脏标记必须全空（ADR-0011 的惰性接管）")
        self.assertIn("0 taken over frame(s)", stdout, "日志也要说清 0 帧被接管")

        limit_boxes = 0
        for i, fact in enumerate(facts):
            at = "constraint.%d." % i
            self.assertEqual(values[at + "end.bone"], str(fact["target"]), "%s：末端骨不对" % at)
            self.assertEqual(values[at + "end.name"], bones[fact["target"]]["name"], "%s：末端骨名不对" % at)
            self.assertEqual(values[at + "goal_bone"], str(fact["index"]),
                             "%s：目标骨必须是 IK 骨**自己**（MMD 语义：目标点就是那根骨的世界位置）" % at)
            self.assertEqual(int(values[at + "iterations"]), fact["iterations"], "%s：迭代数没有原样搬" % at)
            self.assertEqual(values[at + "name"], "pmx_ik.%d.%s" % (fact["index"], fact["name"]), "%s：约束名不对" % at)

            joints = fact["joints"]
            self.assertEqual(int(values[at + "link.count"]), len(joints), "%s：链节数不对" % at)
            chain = []
            for k in range(len(joints)):
                link = at + "link.%d." % k
                # ★ 链序反转 ★ PMX 的关节表是末端在前。
                joint = joints[len(joints) - 1 - k]
                self.assertEqual(values[link + "bone"], str(joint["bone"]), "%s：链序没有反转" % link)
                self.assertEqual(values[link + "name"], bones[joint["bone"]]["name"], "%s：链节骨名不对" % link)
                chain.append(joint["bone"])
                if joint["has_angle_limit"]:
                    limit_boxes += 1
                    self.assertEqual(values[link + "limit"], "on", "%s：PMX 有盒子，派生的约束里却关着" % link)
                    for axis, key in enumerate(("lower.degrees", "upper.degrees")):
                        got = [float(x) for x in values[link + key].split(",")]
                        want_rad = joint["lower_limit"] if key.startswith("lower") else joint["upper_limit"]
                        for a in range(3):
                            want = want_rad[a] * 180.0 / 3.141592653589793
                            # 差只来自「float32 度」的格式（写侧就是 float32）：1e-3 度是量级余量。
                            self.assertAlmostEqual(got[a], want, places=3,
                                                   msg="%s%s：限位盒的度数与 PMX 的弧度不一致" % (link, key))
                else:
                    self.assertEqual(values[link + "limit"], "off", "%s：PMX 没有盒子，派生的却开着" % link)
            # 反转的**结构性**证明：links[k] 必须是 links[k+1] 的祖先（不是抄来的顺序，是父子关系）。
            for k in range(len(chain) - 1):
                self.assertTrue(is_ancestor(bones, chain[k], chain[k + 1]),
                                "链节 %d/%d 不是祖先关系：%s -> %s" % (k, k + 1, bones[chain[k]]["name"],
                                                                     bones[chain[k + 1]]["name"]))
            self.assertEqual(values[at + "goal_position"], "0,0,0",
                             "%s：目标点不在请求里（goal_bone 才是目标）" % at)
        return limit_boxes

    def test_single_leg_fixture_matches_the_pmx_facts(self):
        proc, graph_path = self.derive("leg", LEG_MODEL)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print(proc.stdout, end="")
        self.assertTrue(os.path.exists(graph_path), "没有写出图：%s" % graph_path)
        boxes = self.assert_graph_matches_the_model(LEG_MODEL, graph_path, proc.stdout)
        self.assertEqual(boxes, 1, "单腿样机的膝上应该恰好有一个限位盒（PMX 里有）")

    def test_full_character_model_derives_all_ten_chains(self):
        """miku：10 条链 / 47 个链节 ⇒ ★ 10668 字节（实测；上一轮原型 10698 的原因见文件头）★。"""
        miku = gt.require_miku()
        proc, graph_path = self.derive("miku", miku)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print(proc.stdout, end="")
        boxes = self.assert_graph_matches_the_model(miku, graph_path, proc.stdout)
        self.assertEqual(boxes, 2, "miku 只有左右ひざ两个限位盒（实测）")
        raw = open(graph_path, "rb").read()
        self.assertEqual(len(raw), MIKU_GRAPH_BYTES,
                         "miku 的派生图字节数变了（实测值 %d，上一轮原型是 10698：差在 float32 度格式）"
                         % MIKU_GRAPH_BYTES)
        self.assertEqual(hashing.sha256_bytes(raw), MIKU_GRAPH_SHA256,
                         "miku 的派生图字节变了（同一条链上两次派生应当逐字节相同）")
        self.assertIn("constraints=10 links=47", proc.stdout, "日志要报出实测规模（10 条 / 47 链节）")

    def test_two_fk_to_ik_runs_still_leave_one_constraint(self):
        """反面的基线：**没有**这个算子时，两条链也建不出 N 条约束的图（第二次覆盖第一次）。"""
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
        self.assertEqual(values["constraint.count"], "1", "fk_to_ik 连跑两次竟然建出了 N 条约束的图")
        self.assertEqual(values["constraint.0.iterations"], "7", "第二次没有覆盖第一次（那才奇怪）")

    def test_a_model_without_any_ik_is_refused_by_name(self):
        proc, graph_path = self.derive("no-ik", NO_IK_MODEL)
        self.assertNotEqual(proc.returncode, 0, "没有自带 IK 的模型竟然派生成功了：%s" % proc.stdout)
        text = proc.stdout + proc.stderr
        self.assertIn("no enabled IK", text, "拒绝文本没有说清「这个模型没有 enabled 的 IK」：%s" % text)
        self.assertIn("nothing was written", text, "拒绝文本没有说清「什么都没写」：%s" % text)
        self.assertFalse(os.path.exists(graph_path), "被拒绝的运行竟然留下了产物：%s" % graph_path)

    def test_a_graph_from_another_model_is_refused_by_name(self):
        """把 A 的图套到 B 上必须**点名**拒绝（这是本项目最不能接受的一类事故）。"""
        out_dir = os.path.join(WORK, "cross")
        os.makedirs(out_dir, exist_ok=True)
        graph_path = os.path.join(out_dir, "leg.ikgraph")
        derive = run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", graph_path)
        self.assertEqual(derive.returncode, 0, derive.stdout + derive.stderr)
        before = hashing.sha256_bytes(open(graph_path, "rb").read())
        proc = run_mmdm("ik_takeover", "--model", NO_IK_MODEL, "--bindings", graph_path, "--frame", "0")
        self.assertNotEqual(proc.returncode, 0, "错模型的图竟然被接受了：%s" % proc.stdout)
        text = proc.stdout + proc.stderr
        self.assertIn("does not match", text, text)
        self.assertIn("6", text, "拒绝文本没有点名骨数：%s" % text)
        after = hashing.sha256_bytes(open(graph_path, "rb").read())
        self.assertEqual(before, after, "被拒绝的运行竟然改了图（sha256 变了）")

    def test_deriving_is_deterministic_and_round_trips_byte_for_byte(self):
        """两次派生逐字节相同；读→写（接管一帧）两遍也逐字节相同（票 20 可以直接内嵌这段文本）。"""
        out_dir = os.path.join(WORK, "roundtrip")
        os.makedirs(out_dir, exist_ok=True)
        a = os.path.join(out_dir, "a.ikgraph")
        b = os.path.join(out_dir, "b.ikgraph")
        self.assertEqual(run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", a).returncode, 0)
        self.assertEqual(run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", b).returncode, 0)
        first = open(a, "rb").read()
        self.assertEqual(first, open(b, "rb").read(), "两次派生的字节不同（不确定性？）")
        # 读→写两遍：接管同一帧两遍，第二遍在第 1 遍写出的文本上跑，字节必须一样。
        c = os.path.join(out_dir, "c.ikgraph")
        self.assertEqual(run_mmdm("ik_takeover", "--model", LEG_MODEL, "--bindings", a, "--frame", "20").returncode, 0)
        open(c, "wb").write(open(a, "rb").read())
        self.assertEqual(run_mmdm("ik_takeover", "--model", LEG_MODEL, "--bindings", c, "--frame", "20").returncode, 0)
        self.assertEqual(open(a, "rb").read(), open(c, "rb").read(),
                         "解析 + 序列化不是逐字节稳定的（同一份文本读一遍再写会变）")

    def test_the_operator_writes_exactly_one_file_and_has_no_motion_flag(self):
        """`派生只看模型` 是**结构**：参数表里没有 --motion/--output，而且只落盘一份图。"""
        helped = run_mmdm("ik_graph_from_model", "--help")
        self.assertEqual(helped.returncode, 0, helped.stdout + helped.stderr)
        # 只看 usage 行（= 注册表渲染出来的**参数表**）：正文里说「没有 --motion」是说明，不算参数。
        usage = [line for line in helped.stdout.splitlines() if line.strip().startswith("mmdm ik_graph_from_model")]
        self.assertEqual(len(usage), 1, "没有找到 usage 行：\n%s" % helped.stdout)
        for absent in ("--motion", "--output"):
            self.assertNotIn(absent, usage[0],
                             "%s 的参数表里出现了 %s：那会让「它不读动作」不再是结构：%s"
                             % ("ik_graph_from_model", absent, usage[0]))
        work = os.path.join(WORK, "cwd")
        os.makedirs(work, exist_ok=True)
        for name in os.listdir(work):
            os.remove(os.path.join(work, name))
        graph_path = os.path.join(work, "only.ikgraph")
        proc = run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", graph_path, cwd=work)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(sorted(os.listdir(work)), ["only.ikgraph"],
                         "除了图之外还产生了别的文件：%s" % sorted(os.listdir(work)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
