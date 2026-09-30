#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 40：★ 判据不是「跑通了」，而是「用派生约束折叠出来的产物 == 用模型自带 IK 求值出来的姿势」★

判据的形状（两个独立生产者 + 按链现场量的地板，**没有写死的容差**）：

  1. 生产者 A = **会话**：`dump_bones` 在**被编辑过的动作**上求值（求值器的模型自带 IK 开着）——
     这就是用户在预览里看见的姿势；
  2. 生产者 B = **产物**：`dump_bones` 在 `collapse` 写出来的纯 FK VMD 上求值（那份产物把模型自带 IK
     整段关掉、把贡献折进了链节的键）；
  3. **地板按链现场量**：地板 = 该链**自己的模型 IK** 在**这份动作**里（IK 开着的那几帧上）能达到的
     最差残差 `max |末端 − IK骨|` —— 由独立解析 VMD 的 IK 段定出「哪几帧开着」（不是实现自己印的数）。
     要求：产物的偏差**不超过模型自带 IK 自己都达不到的那个量级**。实测（本机，single-leg-ik）：
     地板 1.360255668e-04（f25）、产物的目标到达 7.601680012e-06 @f20、产物 vs 会话 7.652771463e-05 @f20
     —— 与上一轮设计轮的 7.652771e-05 逐位相同（`cmp_pose.py`）。
     ★ 这条判据的牙 ★：派生错（链序不反转 / 目标骨错 / 少一条相交约束）、求解器崩掉、
     折叠的键写错 —— 都会让偏差冲到 1e-2..1e0 量级而红。它**不**去抓「两套解算器的分歧」这件事本身
     （miku 尾链 0.182 那个现象会从这条判据下面过：那里的地板就是 0.183）—— 那是**票 41** 的判据，
     本票**登记**它、不用常数把它藏掉。

另外两条（都会红）：
  * **控制组**：派生出来的图**不带接管**时，collapse 的产物与源文件**逐字节相同**（ADR-0011）——
    证明「图存在」本身不改交付物；
  * **限位盒**：派生必须带上 PMX 的限位盒（结构断言在 tests/test_40_ik_graph_from_model.py 里），
    这里补测它的**影响**：把盒子关掉再折一遍，逐值比较两个产物。

跑法：<python> tests/run_all.py（或 cmd //c tools\\test.bat）
"""
import json
import os
import shutil
import struct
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

import ground_truth as gt  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t40_fold")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")

IK_BONE = "左足ＩＫ"
END_BONE = "左足首"
#: 目标点写在 **IK 骨自己的键**里（不是请求里）：值取上一轮 grab20.json 的 edit_transform.translate，
#: 这样两份产物（上一轮的原型图 / 本轮的派生图）可以按同一条编辑比。
MOVED = "0.0631080866,-0.152944013,0.154983431"
EDITED_FRAME = 20

#: 这份动作的 IK 段（独立解析出来的**事实**，与 tests/test_08b_fk_to_ik_snapshot.py:73 和
#: tests/test_02_fixtures.py:451-454 钉的是同一份数据）：帧 0 关、15 开、30 关
#: ⇒ 左足ＩＫ 在 [15, 29] 上使能（没有记录的骨默认开，motion_sampler.h:60）。
IK_RECORDS = [(0, False), (15, True), (30, False)]


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def sha256(path):
    return hashing.sha256_bytes(read_bytes(path))


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def parse_vmd_ik_records(path):
    """**独立**解析 VMD 的 IK 段（本判据用来自证「哪几帧 IK 开着」）。

    布局（与 tests/test_08b_fk_to_ik_snapshot.py:225-237 同一份规范）：header 50 字节 + 骨段
    (n*111) + 形态段 (n*23) + 相机段 (n*61) + 光源段 (n*28) + 自阴影段 (n*6)，然后
    每个 IK 记录 = frame(4) + visible(1) + count(4)，每条目 = 20 字节名字 + 1 字节状态。
    """
    data = read_bytes(path)
    assert data[0:20] == b"Vocaloid Motion Data", "不是 VMD：%r" % data[0:20]
    offset = 50
    bone_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + bone_count * 111
    morph_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + morph_count * 23
    camera_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + camera_count * 61
    light_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + light_count * 28
    shadow_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + shadow_count * 6
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    records = []
    for _ in range(ik_count):
        frame, visible, states = struct.unpack_from("<IBi", data, offset)
        offset += 9
        entries = {}
        for _ in range(states):
            name = data[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            entries[name] = data[offset + 20] != 0
            offset += 21
        records.append({"frame": frame, "visible": visible, "entries": entries})
    return records


def ik_enabled_at(records, bone, frame):
    """这一帧这条 IK 使能吗（与 motion_sampler 的语义同一条：落在记录之间取**左**记录，之前取第一条）。"""
    chosen = None
    for record in records:
        if record["frame"] <= frame:
            chosen = record
        elif chosen is None:
            chosen = record
            break
    if chosen is None:
        return True   # 一个 IK 记录都没有 ⇒ 默认开
    return chosen["entries"].get(bone, True)


def load_dump(path):
    """dump_bones 的 JSONL → {frame: {idx: (name, (x,y,z), m)}}（m = 16 个数，逐元素比也用它）。"""
    frames = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            entry = json.loads(line)
            m = entry["m"]
            frames.setdefault(entry["frame"], {})[entry["idx"]] = (entry["bone"], (m[3], m[7], m[11]), m)
    return frames


def distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def selfcheck_lines(text):
    return [line for line in text.splitlines() if "collapse.selfcheck" in line]


class DerivedFoldMatchesEvaluatorTest(unittest.TestCase):
    """★ 主体判据：single-leg-ik（一条链、能出产物）★"""

    @classmethod
    def setUpClass(cls):
        cls.dir = os.path.join(WORK, "leg")
        os.makedirs(cls.dir, exist_ok=True)
        cls.graph = os.path.join(cls.dir, "derived.ikgraph")
        cls.control = os.path.join(cls.dir, "control.vmd")
        cls.edited = os.path.join(cls.dir, "edited.vmd")
        cls.product = os.path.join(cls.dir, "product.vmd")
        cls.nolim_graph = os.path.join(cls.dir, "nolim.ikgraph")
        cls.nolim_product = os.path.join(cls.dir, "nolim_product.vmd")

        derive = run_mmdm("ik_graph_from_model", "--model", LEG_MODEL, "--bindings", cls.graph)
        assert derive.returncode == 0, derive.stdout + derive.stderr

        # 控制组：图在、但没有接管 ⇒ 产物 == 源文件（逐字节）
        cls.control_log = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", LEG_MOTION,
                                  "--bindings", cls.graph, "--output", cls.control)
        assert cls.control_log.returncode == 0, cls.control_log.stdout + cls.control_log.stderr

        # 编辑：把新目标点写进 **IK 骨自己的键**（通道里没有目标点这一格）
        edit = run_mmdm("motion_set_key", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--bone", IK_BONE,
                        "--frame", str(EDITED_FRAME), "--translation", MOVED, "--output", cls.edited)
        assert edit.returncode == 0, edit.stdout + edit.stderr
        # 接管这一帧（快照语义：目标点取该帧源姿态里那根 goal 骨的位置 = 刚写下的那条键）
        mark = run_mmdm("ik_takeover", "--model", LEG_MODEL, "--motion", cls.edited, "--bindings", cls.graph,
                        "--frame", str(EDITED_FRAME))
        assert mark.returncode == 0, mark.stdout + mark.stderr
        cls.mark_log = mark
        cls.fold_log = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", cls.edited, "--bindings", cls.graph,
                               "--output", cls.product)

        # 两个独立生产者：会话（被编辑过的动作）与产物（纯 FK）
        cls.dumps = {}
        for tag, motion in (("source", LEG_MOTION), ("session", cls.edited), ("product", cls.product)):
            path = os.path.join(cls.dir, tag + ".json")
            cls.dumps[tag] = path
            if tag == "product" and cls.fold_log.returncode != 0:
                continue
            dump = run_mmdm("dump_bones", "--model", LEG_MODEL, "--motion", motion, "--start", "0", "--end", "30",
                            "--output", path)
            assert dump.returncode == 0, dump.stdout + dump.stderr

        # 限位盒的影响：把派生图里的盒子关掉，同一条编辑再折一遍
        text = open(cls.graph, encoding="utf-8").read().replace("limit=on", "limit=off")
        open(cls.nolim_graph, "w", encoding="utf-8", newline="").write(text)
        cls.nolim_log = run_mmdm("collapse", "--model", LEG_MODEL, "--motion", cls.edited,
                                 "--bindings", cls.nolim_graph, "--output", cls.nolim_product)
        cls.nolim_dump = os.path.join(cls.dir, "nolim.json")
        if cls.nolim_log.returncode == 0:
            dump = run_mmdm("dump_bones", "--model", LEG_MODEL, "--motion", cls.nolim_product, "--start", "0",
                            "--end", "30", "--output", cls.nolim_dump)
            assert dump.returncode == 0, dump.stdout + dump.stderr

    # ---- 控制组 ----
    def test_the_graph_alone_does_not_change_the_deliverable(self):
        self.assertEqual(read_bytes(self.control), read_bytes(LEG_MOTION),
                         "派生图在没有接管帧时改了交付物（ADR-0011：图的不存在性不改变产物）")
        self.assertIn("collapse.takeover: frames=0", self.control_log.stdout)

    # ---- 产物存在 ----
    def test_the_derived_graph_folds_into_a_product(self):
        text = self.fold_log.stdout + self.fold_log.stderr
        print(text, end="")
        self.assertEqual(self.fold_log.returncode, 0,
                         "派生约束在 single-leg-ik 上折叠不出产物（本票的主判据之一就是「能出产物」）：%s" % text)
        self.assertTrue(os.path.exists(self.product), "折叠没有留下产物：%s" % self.product)
        self.assertTrue(selfcheck_lines(text), "日志里没有 collapse.selfcheck（自检没跑？）：%s" % text)

    # ---- ★ 按链现场量的地板 + 产物内部的目标到达 ★ ----
    def test_the_product_reaches_the_goal_within_the_chain_floor(self):
        records = parse_vmd_ik_records(LEG_MOTION)
        self.assertEqual([(r["frame"], ik_enabled_at(records, IK_BONE, r["frame"])) for r in records], IK_RECORDS,
                         "这份动作的 IK 记录帧变了：地板的前提（哪几帧 IK 开着）不成立了")
        session = load_dump(self.dumps["session"])
        product = load_dump(self.dumps["product"])
        bones = {entry[0]: idx for idx, entry in session[EDITED_FRAME].items()}
        end_idx, ik_idx = bones[END_BONE], bones[IK_BONE]

        ik_on = [frame for frame in sorted(session) if ik_enabled_at(records, IK_BONE, frame)]
        self.assertTrue(ik_on, "这份动作里这条 IK 一帧都没开过：地板无从谈起")
        floor = max(distance(session[f][end_idx][1], session[f][ik_idx][1]) for f in ik_on)
        product_reach = distance(product[EDITED_FRAME][end_idx][1], product[EDITED_FRAME][ik_idx][1])
        session_reach = distance(session[EDITED_FRAME][end_idx][1], session[EDITED_FRAME][ik_idx][1])
        print("chain floor (session |end-IK| worst over IK-on frames %s) = %.9e" % (ik_on, floor))
        print("product |end-IK| @f%d = %.9e ; session |end-IK| @f%d = %.9e"
              % (EDITED_FRAME, product_reach, EDITED_FRAME, session_reach))
        self.assertLessEqual(product_reach, floor,
                             "产物的目标到达 %.9e 超过了该链现场量的地板 %.9e（模型自带 IK 自己都到不了那么准）"
                             % (product_reach, floor))
        self.assertLessEqual(product_reach, session_reach,
                             "产物比会话还差：产物 %.9e > 会话 %.9e" % (product_reach, session_reach))

    # ---- ★ 产物 == 会话给你看的姿势（按同一块地板）★ ----
    def test_the_product_reproduces_the_pose_the_evaluator_shows(self):
        session = load_dump(self.dumps["session"])
        product = load_dump(self.dumps["product"])
        source = load_dump(self.dumps["source"])
        records = parse_vmd_ik_records(LEG_MOTION)
        ik_on = [f for f in sorted(session) if ik_enabled_at(records, IK_BONE, f)]
        bones = {entry[0]: idx for idx, entry in session[EDITED_FRAME].items()}
        end_idx, ik_idx = bones[END_BONE], bones[IK_BONE]
        floor = max(distance(session[f][end_idx][1], session[f][ik_idx][1]) for f in ik_on)

        def worst(a, b, frames=None):
            best = (0.0, None, None)
            for frame in (frames if frames is not None else sorted(a)):
                for idx in a[frame]:
                    if idx not in b.get(frame, {}):
                        continue
                    d = distance(a[frame][idx][1], b[frame][idx][1])
                    if d > best[0]:
                        best = (d, frame, a[frame][idx][0])
            return best

        fold_delta, fold_frame, fold_bone = worst(product, session)
        edit_delta, edit_frame, edit_bone = worst(session, source, [EDITED_FRAME])
        print("worst |product - session| = %.9e @f%s (%s)" % (fold_delta, fold_frame, fold_bone))
        print("worst |session - source| @f%d = %.9e (%s)  [the edit is real]" % (EDITED_FRAME, edit_delta, edit_bone))
        self.assertLessEqual(fold_delta, floor,
                             "产物与会话的姿势差 %.9e 超过了该链现场量的地板 %.9e（最差在 %s @f%s）"
                             % (fold_delta, floor, fold_bone, fold_frame))
        # 比较不是空的：这条编辑真的改了会话的姿势，而产物跟的是**会话**、不是源文件。
        self.assertGreater(edit_delta, 0.0, "这条编辑没有改变会话的姿势（比较是空的）")
        self.assertLess(fold_delta, edit_delta,
                        "产物离会话比离源文件还远：|prod-session|=%.9e 不小于 |session-source|=%.9e"
                        % (fold_delta, edit_delta))

    # ---- 产物内部：模型自带 IK 整段被关掉（独立解析产物字节）----
    def test_the_product_switches_the_models_ik_off_over_the_whole_motion(self):
        records = parse_vmd_ik_records(self.product)
        self.assertTrue(records, "产物里连一条 IK 记录都没有：消费端会拿源动作的状态去解算")
        for record in records:
            for name, enabled in record["entries"].items():
                self.assertFalse(enabled, "产物在帧 %d 上把 %s 留着开（消费端会覆盖我们写下的 FK 键）"
                                 % (record["frame"], name))

    # ---- 限位盒：必须派生进来，并且量出它在这一帧的影响 ----
    def test_the_pmx_limit_box_is_derived_and_its_effect_is_measured(self):
        self.assertEqual(self.nolim_log.returncode, 0, self.nolim_log.stdout + self.nolim_log.stderr)
        with_limits = load_dump(self.dumps["product"])
        without_limits = load_dump(self.nolim_dump)
        worst = (0.0, None, None)
        elements = 0
        for frame in with_limits:
            for idx in with_limits[frame]:
                # 逐元素比（16 个数）：-0.0 == 0.0 在 Python 里成立，所以符号零**不算**差异 ——
                # 这正是要量出来的事实（实测：关掉盒子只在 左ひざ 的旋转里留下 15 个末位元素，
                # 最差 6e-08；位置逐位相同、字节不同（-0.0 与 +0.0 的符号位））。
                a, b = with_limits[frame][idx][2], without_limits[frame][idx][2]
                for k in range(16):
                    if a[k] != b[k]:
                        elements += 1
                        if abs(a[k] - b[k]) > worst[0]:
                            worst = (abs(a[k] - b[k]), frame, "%s[%d]" % (with_limits[frame][idx][0], k))
        print("limit box effect: %d matrix elements differ, worst |with - without| = %.9e @f%s (%s)"
              % (elements, worst[0], worst[1], worst[2]))
        records = parse_vmd_ik_records(LEG_MOTION)
        session = load_dump(self.dumps["session"])
        ik_on = [f for f in sorted(session) if ik_enabled_at(records, IK_BONE, f)]
        marker = {entry[0]: idx for idx, entry in session[EDITED_FRAME].items()}
        floor = max(distance(session[f][marker[END_BONE]][1], session[f][marker[IK_BONE]][1]) for f in ik_on)
        print("limit box effect: worst |with - without| = %.9e @f%s (%s)" % (worst[0], worst[1], worst[2]))
        print("bytes: with=%d without=%d  sha(with)=%s  sha(without)=%s"
              % (os.path.getsize(self.product), os.path.getsize(self.nolim_product), sha256(self.product),
                 sha256(self.nolim_product)))
        self.assertLessEqual(worst[0], floor,
                             "把 PMX 的限位盒关掉之后产物变了 %.9e（超过该链现场量的地板 %.9e）："
                             "那说明这个盒子在**改变姿势**，派生必须原样带上它" % (worst[0], floor))


class MikuIntersectingConstraintsTest(unittest.TestCase):
    """★ 「必须带齐所有相交约束」的 A/B（miku：左足ＩＫ 与 左つま先ＩＫ 共用链节 左足首）★

    判据来自**票 31 的既有边界守卫**（唯一一份实现）：图里少了那条相交的 IK ⇒ 点名拒绝；
    派生出来的图（10 条约束）⇒ 边界过。本文件不复制那条判定，只跑这两遍。
    """

    @classmethod
    def setUpClass(cls):
        cls.miku = gt.require_miku()
        cls.dir = os.path.join(WORK, "miku")
        os.makedirs(cls.dir, exist_ok=True)
        cls.derived = os.path.join(cls.dir, "derived.ikgraph")
        cls.legonly = os.path.join(cls.dir, "legonly.ikgraph")
        cls.derived_marked = os.path.join(cls.dir, "derived-marked.ikgraph")
        derive = run_mmdm("ik_graph_from_model", "--model", cls.miku, "--bindings", cls.derived)
        assert derive.returncode == 0, derive.stdout + derive.stderr
        shutil.copyfile(cls.derived, cls.derived_marked)
        legonly = run_mmdm("fk_to_ik", "--model", cls.miku, "--motion", LEG_MOTION, "--chain", "左足,左ひざ",
                           "--end", END_BONE, "--goal_bone", IK_BONE, "--bindings", cls.legonly)
        assert legonly.returncode == 0, legonly.stdout + legonly.stderr
        for graph in (cls.derived_marked, cls.legonly):
            mark = run_mmdm("ik_takeover", "--model", cls.miku, "--bindings", graph, "--frame", "0")
            assert mark.returncode == 0, mark.stdout + mark.stderr
        cls.legonly_fold = run_mmdm("collapse", "--model", cls.miku, "--motion", LEG_MOTION,
                                   "--bindings", cls.legonly, "--output", os.path.join(cls.dir, "legonly.vmd"))
        cls.derived_fold = run_mmdm("collapse", "--model", cls.miku, "--motion", LEG_MOTION,
                                   "--bindings", cls.derived_marked, "--output", os.path.join(cls.dir, "derived.vmd"))

    def test_a_graph_missing_an_intersecting_ik_is_refused_by_name(self):
        text = self.legonly_fold.stdout + self.legonly_fold.stderr
        print(text, end="")
        self.assertNotEqual(self.legonly_fold.returncode, 0,
                            "只带 左足ＩＫ 的图竟然折出了产物（票 31 的边界守卫没拦住）：%s" % text)
        self.assertIn("collapse.fold_boundary", text, "拒绝不是票 31 的边界守卫给的：%s" % text)
        self.assertIn("左つま先ＩＫ", text, "边界守卫没有点名那条缺掉的相交 IK：%s" % text)
        self.assertIn("左足首", text, "边界守卫没有点名被转到的链外骨：%s" % text)

    def test_the_derived_graph_carries_every_intersecting_constraint(self):
        text = self.derived_fold.stdout + self.derived_fold.stderr
        # 独立读一遍被标了接管帧的那份图：10 条约束 / 恰好 1 帧被接管。
        values = {}
        for line in open(self.derived_marked, encoding="utf-8").read().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
        self.assertEqual(values["constraint.count"], "10", "派生出来的图不是 10 条约束")
        self.assertEqual(values["takeover.count"], "1", "被接管帧数不是 1")
        self.assertEqual(values["takeover.0.frame"], "0", "被接管的是帧 0（本测试标的）")
        # ★ 判据：**票 31 的边界守卫没有拦它**（拦了就是派生漏了相交约束）★
        self.assertNotIn("collapse.fold_boundary", text,
                         "派生出来的图（10 条约束）也被边界守卫拦了：那说明派生漏了相交约束 —— %s" % text)
        # 记录（不是断言）：miku + 这份仓库内动作 + 帧 0 的折叠结果。帧 20 会红在自检上
        # （左足D/左ひざD 的 1.17e-04，票 41 的既有缺陷：折叠的链节解算与求值器不同答），
        # 那条缺陷由票 41 负责，本票**登记**它（见票面 Comments 与 build/tmp40/ 的原始日志）。
        print("miku derived-graph fold rc=%d" % self.derived_fold.returncode)
        print("\n".join(selfcheck_lines(text)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
