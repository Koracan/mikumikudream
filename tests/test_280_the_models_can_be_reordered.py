#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：模型可以重排（交换是它的特例）。

一个算子把一份模型挪到另一个位置：一次手势一个事务、可撤销、进工程文件；身份不随位置变，动作跟着模型走。
期望值全部来自盘上的字节（产品自己写下的工程文件那几段）与产品自己的读数，没有一处来自被测实现自报的期望。

七组读数（票面七条一条一组）：

一、三份模型，把第 1 份挪到第 3 位：三份的身份各自不变、各自那一段动作一个字节不变（盘上三段逐段相同、
   只是次序换成了新的那一个），读数报出的顺序变了，而且这一挪恰好涨一条撤销记录。
二、交换是这个算子的特例，两条路必须一致：相邻两份的交换是一次挪（把 #1 挪到 #2 的位置），从另一头挪
   （把 #2 挪到 #1 的位置）得到同一个顺序、同一份读数、同一份盘上的字节；隔开的两份互换是两次挪，
   两次挪的先后次序不改变结论。
三、撤销回到原顺序，存盘逐字节相同；一次挪一次撤销，游标不多不少走一格。
四、"挪一下什么都没变"不是一次手势：挪到自己已经在的位置按名拒绝，撤销栈不动，盘上的字节一个不差。
五、存盘再开，顺序与身份都与存盘前一致，再存回逐字节相同。
六、被挪动的那一份正是当前模型时它仍是当前模型（按身份认，不按位置认）；没被挪的那一份也跟着换了下标
   而身份不变。
七、装配与物理跟着新顺序：装配的第一条实例换成了挪到前面的那一份资产（顶点数由资产字节读出），
   两份几何各跟自己的资产；物理世界在顺序变了之后被重建（产品自己数的重建请求多一格），而每份模型
   带进世界的刚体数仍是它自己的（盘上那份顺序存下来之后，物理世界的刚体总数还是两份资产之和）。
反证：把"身份按位置算"那种写法留下（$MMDM_MODEL_IDENTITY_FROM_POSITION=1，读数按位置报号），
   第六、七条那两条判据必红；同一份判据在不注入时是绿的，所以红的不是判据本身。

判不了什么：
- 窗口上的上移、下移与拖拽排序不在这一票（spec 的"不在这一批"）：本模块只判算子与读数。
- 每份模型的动作是不是"它自己那一份"只按盘上的字节判：一整段（身份、动作、变换、约束图）跟着实例走，
  本模块不另造三份互不相同的动作来逐个点名。
- 物理世界自报的"每一份模型有几个刚体"这一格产品今天不报（它只报刚体总数），所以第七条的物理那一半
  判的是"顺序变了 => 世界被重建（产品自己数的请求）"与"每份模型带给世界的刚体数不变（总数 = 两份资产之和）"，
  不是"世界里的第一批刚体属于谁"。
"""
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t280-reorder-models")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = "arms-without-ik.pmx"
ARMS_MOTION = "arms-without-ik.vmd"
LEG = "single-leg-ik.pmx"
LEG_MOTION = "single-leg-ik.vmd"
PAIR = "collision-pair.pmx"
PAIR_MOTION = "collision-pair.vmd"
CHAIN = "chain-hang.pmx"
CHAIN_MOTION = "chain-hang.vmd"

SECOND_OFFSET = -0.85
THIRD_OFFSET = -1.7
#   注入：读数按位置报号那种写法（反证那一臂用它把产品换一种同样"说得过去"的写法）。
POSITION_INJECTION = "MMDM_MODEL_IDENTITY_FROM_POSITION"

#   调用者环境里带着的注入会让被测的那条路变成另一条；本模块判的是普通路径。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_PROJECT_PAD_AN_EMPTY_SCENE", POSITION_INJECTION)

#   算子答案里那几格：挪的是哪一份、从哪儿到哪儿、前一天与后一天的顺序（身份，位置序）。
MOVED = re.compile(r"move_model: identity (?P<identity>#\d+) moved from (?P<from>\d+) to (?P<to>\d+)")
ORDER = re.compile(r"the order before: (?P<before>[^;]*); the order after: (?P<after>[^;]*)")
IDENTITY = re.compile(r"^#([1-9]\d*)$")
IDENTITY_ON_DISK = re.compile(r'"identity": (\d+)')
REQUESTS_TOTAL = re.compile(r"requests_total=(\d+)")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def asset(path):
    return os.path.join(FIXTURES, path)


def counts_of(path):
    return fb.pmx(read_bytes(asset(path)))["counts"]


def canonical_float(value):
    """产品写工程文件用的浮点文本形状（9 位有效数字）。"""
    narrowed = struct.unpack("<f", struct.pack("<f", value))[0]
    return "%.9g" % narrowed


def one_model_project(name, model, motion, profile):
    path = work(name + ".project.json")
    proc = run_cli("timeline_dump", "--model", asset(model), "--motion", asset(motion), "--profile", profile,
                   "--scrub", "0", "--output", work(name + ".timeline.json"), "--project-save", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs (%s): \n %s"
                             % (model, text_of(proc)))
    return path


def with_more_models(source, target, extra):
    """把产品写下的那一段模型复制成更多份：每一份换 reference / 换实例平移 / 换身份，其余逐字节照抄。

    extra 是一串 (asset, offset, identity)。第一份保持原样（身份 1）。"""
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    base = segments[0]
    reference = json.loads(base)["reference"]
    made = [base]
    for model, offset, identity in extra:
        swapped = reference[:reference.rfind("/") + 1] + model if model != os.path.basename(reference) else reference
        copy = base.replace(reference, swapped, 1)
        copy = copy.replace('"translation": [0, 0, 0]',
                            '"translation": [%s, 0, 0]' % canonical_float(offset), 1)
        copy = with_another_identity(copy, identity)
        if copy in made or copy == base:
            raise AssertionError("the copied model segment did not change: the setup cannot tell two models apart")
        made.append(copy)
    text = read_text(source)
    end = text.index(base) + len(base)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + "".join(",\n      " + segment for segment in made[1:]) + text[end:])
    return target


def three_model_project():
    one = one_model_project("three-base", ARMS, ARMS_MOTION, "none")
    return with_more_models(one, work("three-models.project.json"),
                            [(LEG, SECOND_OFFSET, 2), (ARMS, THIRD_OFFSET, 3)])


def two_model_project(name, first, first_motion, second, second_motion, profile):
    one = one_model_project(name + "-base", first, first_motion, profile)
    return with_more_models(one, work(name + ".project.json"), [(second, SECOND_OFFSET, 2)])


class AHostOnAProject(unittest.TestCase):
    """产品面：一次无窗口会话，一条命令一次回答；读数只取产品自己的答案与盘上的字节。"""

    def a_session(self, project, env=None):
        port = PortOnAHostWithNoWindow("t280-" + os.path.basename(project) + ("-" + str(len(env or {}))),
                                       env=env)
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r"
                        % (os.path.basename(project), answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                              "params": dict((name, str(value)) for name, value in params.items())})

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def order(self, port):
        """读数里那一格：场景的顺序，按身份写成 #3 这种形式。"""
        reading = self.state(port)
        order = reading.get("model_order")
        if order is None:
            raise AssertionError("the state reading carries no model_order cell: the order of the scene is one"
                                 " cell the readings have to name, and it is not there: %r" % (reading,))
        for identity in order:
            self.assertTrue(IDENTITY.match(str(identity)),
                            "the order cell reports %r: an identity is written #3" % (identity,))
        return list(order)

    def move(self, port, identity, to):
        answer = self.ask(port, "move_model", identity=identity, to=to)
        self.assertTrue(answer["ok"], "moving the model %s to position %d was refused: %r"
                        % (identity, to, answer.get("text")))
        return answer

    def refusal(self, port, identity, to):
        answer = self.ask(port, "move_model", identity=identity, to=to)
        self.assertFalse(answer["ok"], "moving the model %s to position %d was accepted: %r"
                         % (identity, to, answer.get("text")))
        return answer["text"]

    def cells_of_the_move(self, answer):
        text = answer.get("text") or ""
        found = MOVED.search(text)
        if found is None:
            raise AssertionError("the answer of the move names no identity / from / to cell: %r" % (text,))
        order = ORDER.search(text)
        if order is None:
            raise AssertionError("the answer of the move names no order before / order after cell: %r" % (text,))
        return {"identity": found.group("identity"), "from": int(found.group("from")), "to": int(found.group("to")),
                "before": order.group("before").strip(), "after": order.group("after").strip(), "text": text}

    def select(self, port, model):
        answer = self.ask(port, "select_bone", index=0, model=model)
        self.assertTrue(answer["ok"], "selecting bone 0 of model %d was refused: %r"
                        % (model, answer.get("text")))
        return answer

    def standing(self, port):
        """当前模型那一格：下标 + 身份 + 名字。"""
        reading = self.state(port)
        return reading.get("model_index"), reading.get("model_identity"), reading.get("model_name")

    def identities_in_order(self, port):
        count = self.state(port).get("instances") or 0
        out = []
        for index in range(count):
            self.select(port, index)
            out.append(self.state(port).get("model_identity"))
        return out

    def save(self, port, name):
        path = work(name + ".project.json")
        answer = self.ask(port, "save_project", path=path)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return path

    def segments(self, path):
        segments = model_segments(path)
        if not segments:
            raise AssertionError("the saved document %s holds no model object" % os.path.basename(path))
        return segments

    def identities_on_disk(self, path):
        return [int(IDENTITY_ON_DISK.search(segment).group(1)) for segment in self.segments(path)]

    def derive_the_graphs(self, port):
        """每一份模型自己那一张约束图是"站到它上面"时派生的，而且只填空的那一格：站一轮不够，站两轮。"""
        count = self.state(port).get("instances") or 0
        for _round in range(2):
            for index in range(count):
                self.select(port, index)

    def the_graphs_by_identity(self, path):
        """盘上每一段里那一份模型自己带的约束图，按身份认（没有图的那一份是 None）。"""
        out = {}
        for segment in self.segments(path):
            parsed = json.loads(segment)
            blob = parsed.get("ik_graph") or {}
            out[parsed["identity"]] = blob.get("text") if blob.get("present") else None
        return out

    def a_reordered_copy(self, project, identity, to, name):
        """同一份工程在另一台宿主上挪一次再存下来：两次挪的那两臂比的都是产品自己写下的字节。"""
        port = self.a_session(project)
        self.move(port, identity, to)
        return self.save(port, name)


class TheFirstModelGoesToTheThirdPositionTest(AHostOnAProject):
    """一、三份模型，把第 1 份挪到第 3 位：身份各自不变、动作各自不变、读数报出的顺序变了。"""

    def test_the_three_identities_and_their_motions_come_back_at_their_own_model(self):
        project = three_model_project()
        port = self.a_session(project)
        #   两份存盘之间不站到任何一份上去：逐模型那一张图是"站到那一份上"时派生的，
        #   于是这两份文档之间只有那张被挪动的顺序变了（下面那一段逐字节比的就是它）。
        before = self.save(port, "three-before")
        segments_before = self.segments(before)
        self.assertEqual(len(segments_before), 3,
                         "the setup project holds %d model object(s), not 3" % len(segments_before))
        self.assertEqual(self.identities_on_disk(before), [1, 2, 3],
                         "the setup project does not hold the three identities this case judges")
        self.assertEqual(self.order(port), ["#1", "#2", "#3"],
                         "the one cell that names the order does not name the order of the setup")
        depth_before = self.state(port).get("undo_depth")

        answer = self.move(port, "#1", 2)
        cells = self.cells_of_the_move(answer)
        self.assertEqual((cells["identity"], cells["from"], cells["to"]), ("#1", 0, 2),
                         "the answer of the move says %r: the model #1 was at position 0 and it was moved to 2"
                         % (cells,))
        self.assertEqual(cells["before"], "#1,#2,#3",
                         "the answer names the order before the move as %r, and the session reported #1,#2,#3"
                         % (cells["before"],))
        self.assertEqual(cells["after"], "#2,#3,#1",
                         "the answer names the order after the move as %r: moving the first of three models to the"
                         " third position gives #2,#3,#1" % (cells["after"],))

        self.assertEqual(self.order(port), ["#2", "#3", "#1"],
                         "after moving #1 to the third position the reading still reports the old order")
        self.assertEqual(self.state(port).get("instances"), 3,
                         "the scene holds %r model instance(s) after a move" % (self.state(port).get("instances"),))

        after = self.save(port, "three-after")
        segments_after = self.segments(after)
        self.assertEqual(self.identities_on_disk(after), [2, 3, 1],
                         "the file that was saved writes the identities %r: a move changes the order and nothing"
                         " else" % (self.identities_on_disk(after),))
        self.assertEqual(segments_after, [segments_before[1], segments_before[2], segments_before[0]],
                         "the model segments of the saved file are not the same three segments in the new order:"
                         " an identity, a motion or a transform travelled with a position\n before %r\n  after %r"
                         % ([segment[:200] for segment in segments_before],
                            [segment[:200] for segment in segments_after]))
        self.assertEqual(self.state(port).get("undo_depth"), depth_before + 1,
                         "one move has to land exactly one undo entry: %r -> %r"
                         % (depth_before, self.state(port).get("undo_depth")))
        #   顺序那一格与"站到第几份上"那一格说的是同一件事：逐个站上去读，身份与顺序一格一格对得上。
        self.assertEqual(self.identities_in_order(port), ["#2", "#3", "#1"],
                         "the identities the reading reports position by position are not the order the one cell"
                         " names")


    def test_the_constraint_graph_of_each_model_travels_with_its_model(self):
        port = self.a_session(three_model_project())
        self.derive_the_graphs(port)
        before = self.save(port, "graph-before")
        graphs_before = self.the_graphs_by_identity(before)
        self.assertTrue([text for text in graphs_before.values() if text],
                        "not one model of this setup carries a constraint graph: the premise of 'the graph travels"
                        " with its model' is missing")
        self.move(port, "#1", 2)
        after = self.save(port, "graph-after")
        self.assertEqual(self.identities_on_disk(after), [2, 3, 1],
                         "the saved document does not hold the order the move made")
        self.assertEqual(self.the_graphs_by_identity(after), graphs_before,
                         "a model's own constraint graph stayed behind at the position it used to stand on: a graph"
                         " belongs to the model it was derived for, not to a position")


class ASwapIsTheSameOperatorTest(AHostOnAProject):
    """二、交换是这个算子的特例：相邻两份一次挪，两条路一致；隔开的两份两次挪。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.project = three_model_project()

    def test_a_swap_of_two_neighbouring_models_is_one_move_and_the_two_sides_agree(self):
        from_the_left = self.a_session(self.project)
        self.move(from_the_left, "#1", 1)
        left = {"order": self.order(from_the_left), "standing": self.standing(from_the_left),
                "bytes": read_bytes(self.save(from_the_left, "swap-left"))}

        from_the_right = self.a_session(self.project)
        self.move(from_the_right, "#2", 0)
        right = {"order": self.order(from_the_right), "standing": self.standing(from_the_right),
                 "bytes": read_bytes(self.save(from_the_right, "swap-right"))}

        self.assertEqual(left["order"], ["#2", "#1", "#3"],
                         "moving #1 to the position #2 holds is the swap of the first two models, and the reading"
                         " says %r" % (left["order"],))
        self.assertEqual(left["order"], right["order"],
                         "moving #1 onto #2's position and moving #2 onto #1's position give two different orders:"
                         " %r vs %r (a swap is one move, whichever side of the pair it is made from)"
                         % (left["order"], right["order"]))
        self.assertEqual(left["standing"], right["standing"],
                         "the two ways to make the same swap leave the current model in two different states:"
                         " %r vs %r" % (left["standing"], right["standing"]))
        self.assertEqual(left["bytes"], right["bytes"],
                         "the two ways to make the same swap write two different project files (%d vs %d bytes):"
                         " one order, one document" % (len(left["bytes"]), len(right["bytes"])))

    def test_a_swap_of_two_models_far_apart_is_two_moves_and_the_order_agrees(self):
        one_way = self.a_session(self.project)
        self.move(one_way, "#1", 2)
        self.move(one_way, "#3", 0)
        first = {"order": self.order(one_way), "bytes": read_bytes(self.save(one_way, "swap-away-one"))}

        the_other_way = self.a_session(self.project)
        self.move(the_other_way, "#3", 0)
        self.move(the_other_way, "#1", 2)
        second = {"order": self.order(the_other_way), "bytes": read_bytes(self.save(the_other_way, "swap-away-two"))}

        self.assertEqual(first["order"], ["#3", "#2", "#1"],
                         "swapping the first and the third model by two moves gives %r" % (first["order"],))
        self.assertEqual(first["order"], second["order"],
                         "the two orders the two moves are made in give two different orders: %r vs %r"
                         % (first["order"], second["order"]))
        self.assertEqual(first["bytes"], second["bytes"],
                         "the two orders the two moves are made in write two different project files:"
                         " the same swap has to be the same document")


class UndoTakesTheOrderBackTest(AHostOnAProject):
    """三、撤销回到原顺序，存盘逐字节相同；四、"挪一下什么都没变"不是一次手势。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.project = three_model_project()

    def test_one_undo_puts_the_order_back_byte_for_byte(self):
        port = self.a_session(self.project)
        before = read_bytes(self.save(port, "undo-before"))
        depth_before = self.state(port).get("undo_depth")
        self.move(port, "#1", 2)
        moved = read_bytes(self.save(port, "undo-moved"))
        self.assertNotEqual(moved, before,
                            "moving a model to another position wrote the same document: the order is not saved")
        answer = self.ask(port, "undo")
        self.assertTrue(answer["ok"], "the undo of a move was refused: %r" % (answer.get("text"),))
        self.assertEqual(self.order(port), ["#1", "#2", "#3"],
                         "one undo of one move did not put the order back")
        undone = read_bytes(self.save(port, "undo-undone"))
        self.assertEqual(undone, before,
                         "undoing a move does not come back to the document before it: %d -> %d bytes"
                         % (len(before), len(undone)))
        reading = self.state(port)
        self.assertEqual(reading.get("undo_depth"), depth_before + 1,
                         "the move is one gesture = one entry, and the undo does not take it off the stack: %r -> %r"
                         % (depth_before, reading.get("undo_depth")))
        self.assertEqual(reading.get("undo_cursor"), depth_before,
                         "after one undo the cursor stands at %r and the stack held %r entries before the move"
                         % (reading.get("undo_cursor"), depth_before))

    def test_a_move_that_changes_nothing_is_refused_by_name_and_writes_no_entry(self):
        port = self.a_session(self.project)
        before = read_bytes(self.save(port, "noop-before"))
        depth_before = self.state(port).get("undo_depth")
        blob = self.refusal(port, "#2", 1)
        self.assertIn("#2", blob, "the refusal does not name the model that was asked to move: \n %s" % blob)
        self.assertIn("1", blob, "the refusal does not name the position that model is already on: \n %s" % blob)
        self.assertEqual(self.state(port).get("undo_depth"), depth_before,
                         "a move that changes nothing landed an undo entry: %r -> %r"
                         % (depth_before, self.state(port).get("undo_depth")))
        self.assertEqual(read_bytes(self.save(port, "noop-after")), before,
                         "a move that changes nothing changed the document on disk")
        self.assertEqual(self.order(port), ["#1", "#2", "#3"], "a refused move changed the order")

    def test_an_identity_or_a_position_the_scene_does_not_hold_is_refused_by_name(self):
        port = self.a_session(self.project)
        depth_before = self.state(port).get("undo_depth")
        unknown_model = self.refusal(port, "#9", 0)
        self.assertIn("#9", unknown_model, "the refusal does not name the identity that was asked for: \n %s"
                      % unknown_model)
        not_an_identity = self.refusal(port, "2", 0)
        self.assertIn("identity", not_an_identity,
                      "a bare number is refused as something other than an identity: \n %s" % not_an_identity)
        past_the_end = self.refusal(port, "#1", 7)
        self.assertIn("7", past_the_end, "the refusal does not name the position that was asked for: \n %s"
                      % past_the_end)
        self.assertEqual(self.state(port).get("undo_depth"), depth_before,
                         "the three refusals landed undo entries: %r -> %r"
                         % (depth_before, self.state(port).get("undo_depth")))
        self.assertEqual(self.order(port), ["#1", "#2", "#3"], "a refused move changed the order")


class TheOrderSurvivesTheRoundTripTest(AHostOnAProject):
    """五、存盘再开，顺序与身份都与存盘前一致，再存回逐字节相同。"""

    def test_the_saved_order_opens_in_the_order_it_was_saved_in(self):
        port = self.a_session(three_model_project())
        self.move(port, "#1", 2)
        saved = self.save(port, "round-trip")
        identities_before = self.identities_on_disk(saved)
        self.assertEqual(self.order(port), ["#2", "#3", "#1"], "the order moved while the session was saved")

        reopened = self.a_session(saved)
        self.assertEqual(self.order(reopened), ["#2", "#3", "#1"],
                         "opening the saved document reordered the models back: the order is edit data")
        again = self.save(reopened, "round-trip-again")
        self.assertEqual(self.identities_on_disk(again), identities_before,
                         "opening the saved document renumbered the models: %r -> %r"
                         % (identities_before, self.identities_on_disk(again)))
        self.assertEqual(read_bytes(again), read_bytes(saved),
                         "opening and saving a reordered project is not a fixed point: %d -> %d bytes"
                         % (len(read_bytes(saved)), len(read_bytes(again))))


class TheCurrentModelIsAnInstanceTest(AHostOnAProject):
    """六、被挪动的那一份仍是当前模型（按身份认，不按位置认）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.project = three_model_project()

    def the_current_model_criteria(self, reading, expected):
        """票面第五条：当前模型是那一份实例，不是那个位置。"""
        index, identity, name = reading
        self.assertEqual(identity, expected["identity"],
                         "after the move the current model reads %r and it was %r: the current model is an instance,"
                         " not a position" % (identity, expected["identity"]))
        self.assertEqual(index, expected["index"],
                         "the current model reads index %r and that instance stands at position %r"
                         % (index, expected["index"]))
        self.assertEqual(name, expected["name"],
                         "the current model changed its name %r -> %r across the move"
                         % (expected["name"], name))

    def test_the_model_that_moved_stays_the_current_model(self):
        port = self.a_session(self.project)
        self.select(port, 0)
        before = self.standing(port)
        self.assertEqual(before[1], "#1", "the setup does not stand on the first model: %r" % (before,))
        self.move(port, "#1", 2)
        self.the_current_model_criteria(self.standing(port),
                                       {"identity": "#1", "index": 2, "name": before[2]})

    def test_a_model_that_was_not_moved_keeps_its_identity_and_follows_its_position(self):
        port = self.a_session(self.project)
        self.select(port, 1)
        before = self.standing(port)
        self.assertEqual(before[1], "#2", "the setup does not stand on the second model: %r" % (before,))
        self.move(port, "#1", 2)
        self.the_current_model_criteria(self.standing(port),
                                       {"identity": "#2", "index": 0, "name": before[2]})

    def test_the_readings_name_the_order_in_one_cell(self):
        port = self.a_session(self.project)
        before = self.order(port)
        self.move(port, "#3", 0)
        after = self.order(port)
        self.assertEqual(after, ["#3", "#1", "#2"],
                         "the order cell does not name the order after the move: %r -> %r" % (before, after))


class TheAssemblyAndThePhysicsFollowTheOrderTest(AHostOnAProject):
    """七、装配与物理跟着新顺序，读数点名。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.vertices = {ARMS: counts_of(ARMS)["vertices"], LEG: counts_of(LEG)["vertices"]}
        cls.bodies = {PAIR: counts_of(PAIR)["rigid_bodies"], CHAIN: counts_of(CHAIN)["rigid_bodies"]}
        if cls.vertices[ARMS] == cls.vertices[LEG]:
            raise AssertionError("both assets have %d vertices: the assembly reading could not name the order"
                                 % cls.vertices[ARMS])
        cls.view_project = two_model_project("two-view", ARMS, ARMS_MOTION, LEG, LEG_MOTION, "none")
        cls.physics_project = two_model_project("two-physics", PAIR, PAIR_MOTION, CHAIN, CHAIN_MOTION, "stable")

    def the_appearance(self, port):
        answer = self.ask(port, "appearance")
        self.assertTrue(answer["ok"], "the assembly reading was refused: %r" % (answer.get("text"),))
        return answer

    def the_geometry_ids(self, port):
        ids = re.findall(r"(?:instance (\d+) )?asset_geometry_id=(\d+)", self.ask(port, "appearance").get("text") or "")
        if not ids:
            raise AssertionError("the assembly reading names no asset geometry instance: %r"
                                 % (self.ask(port, "appearance").get("text"),))
        return [int(identifier) for _instance, identifier in ids]

    def test_the_assembly_draws_the_new_first_model_first(self):
        port = self.a_session(self.view_project)
        first = self.the_appearance(port)
        self.assertEqual(first["data"].get("upload_vertices"), self.vertices[ARMS],
                         "the first assembled instance has %r vertices and the first model's asset has %d: the"
                         " assembly does not follow the order of the scene"
                         % (first["data"].get("upload_vertices"), self.vertices[ARMS]))
        ids_before = self.the_geometry_ids(port)
        self.assertEqual(len(ids_before), 2, "the assembly of a two-model scene names %r geometry object(s)"
                         % (len(ids_before),))
        self.assertNotEqual(ids_before[0], ids_before[1],
                            "the two models are drawn with one asset geometry object: %r" % (ids_before,))

        self.move(port, "#2", 0)
        second = self.the_appearance(port)
        self.assertEqual(second["data"].get("upload_vertices"), self.vertices[LEG],
                         "after moving the second model to the first position the first assembled instance still has"
                         " %r vertices (the asset that was there before has %d): the assembly did not follow"
                         % (second["data"].get("upload_vertices"), self.vertices[ARMS]))
        ids_after = self.the_geometry_ids(port)
        self.assertEqual(ids_after, [ids_before[1], ids_before[0]],
                         "the two asset geometry objects did not swap with the two models: %r -> %r (each model keeps"
                         " its own geometry)" % (ids_before, ids_after))
        self.assertEqual(self.order(port), ["#2", "#1"],
                         "the reading does not name the order the assembly was built in")

    def test_the_physics_world_is_rebuilt_when_the_order_changes(self):
        port = self.a_session(self.physics_project)
        self.assertTrue(self.ask(port, "set_preview", name="real-time")["ok"],
                        "the session cannot be put in the real-time preview, so it holds no world to judge")
        self.assertTrue(self.ask(port, "set_frame", frame="0")["ok"], "the session cannot stand on frame 0")

        def requests_total():
            answer = self.ask(port, "reset_physics")
            self.assertTrue(answer["ok"], "the physics world cannot be reseeded, so its own count cannot be read: %r"
                            % (answer.get("text"),))
            found = REQUESTS_TOTAL.search(answer["text"])
            if found is None:
                raise AssertionError("the reset reading names no requests_total cell: %r" % (answer["text"],))
            return int(found.group(1))

        start = requests_total()
        control = requests_total()
        self.assertEqual(control - start, 1,
                         "a reseed with nothing between two reseeds asked the world for %d rebuild(s), and a reseed"
                         " asks for exactly one: this arm is the control of the next one" % (control - start,))

        self.move(port, "#1", 1)
        after_the_move = requests_total()
        self.assertEqual(after_the_move - control, 2,
                         "after the order changed the world was asked for %d rebuild(s): one for the reorder (the"
                         " bodies of a model are the bodies of its position, so a new order is a new world) plus this"
                         " reseed's own" % (after_the_move - control,))

        saved = self.save(port, "physics-reordered")
        self.assertEqual(self.identities_on_disk(saved), [2, 1],
                         "the physics arm's document does not hold the order the world was rebuilt for")
        report = work("physics-reordered.timeline.json")
        proc = run_cli("timeline_dump", "--project-load", saved, "--scrub", "0", "--output", report)
        self.assertEqual(proc.returncode, 0, "the reordered project cannot be opened: \n %s" % text_of(proc))
        with open(report, encoding="utf-8") as handle:
            document = json.load(handle)
        self.assertEqual(document.get("physics_bodies"), self.bodies[PAIR] + self.bodies[CHAIN],
                         "the world of the reordered project holds %r rigid bod(y/ies), and the two assets name"
                         " %d + %d: a model's bodies must not move to another model with its position"
                         % (document.get("physics_bodies"), self.bodies[PAIR], self.bodies[CHAIN]))


class AnIdentityComputedFromAPositionIsCaughtTest(AHostOnAProject):
    """反证：把"身份按位置算"那种写法留下，第六条与第七条那两条判据必红。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.project = three_model_project()

    def the_current_model_criterion(self, reading, expected):
        index, identity, name = reading
        self.assertEqual(identity, expected["identity"],
                         "after the move the current model reads %r and it was %r" % (identity, expected["identity"]))
        self.assertEqual(index, expected["index"],
                         "the current model reads index %r and that instance stands at position %r"
                         % (index, expected["index"]))
        self.assertEqual(name, expected["name"], "the current model changed its name across the move")

    def the_order_criterion(self, before, after):
        self.assertNotEqual(after, before,
                            "the order cell names the same order before and after a move: the reading does not name"
                            " the order")

    def test_a_position_derived_identity_makes_the_last_two_criteria_red(self):
        port = self.a_session(self.project)
        self.select(port, 0)
        before_reading = self.standing(port)
        before_order = self.order(port)
        self.move(port, "#1", 2)
        self.the_current_model_criterion(self.standing(port), {"identity": "#1", "index": 2,
                                                               "name": before_reading[2]})
        self.the_order_criterion(before_order, self.order(port))

        lying = self.a_session(self.project, env={POSITION_INJECTION: "1"})
        self.select(lying, 0)
        doctored_reading = self.standing(lying)
        doctored_order = self.order(lying)
        self.assertEqual(self.move(lying, "#1", 2)["ok"], True,
                         "with the identity read from the position the move itself stops working: the counter-arm"
                         " would judge the operator instead of the reading")
        with self.assertRaises(AssertionError):
            self.the_current_model_criterion(self.standing(lying), {"identity": "#1", "index": 2,
                                                                    "name": doctored_reading[2]})
        with self.assertRaises(AssertionError):
            self.the_order_criterion(doctored_order, self.order(lying))


if __name__ == "__main__":
    unittest.main(verbosity=2)
