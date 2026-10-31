#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次 python 入口跑完整串：打开两模型工程、点结构视图的行、读时间
#   视图的三档过滤、切到第二个模型之后再把这两块视图读一遍），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 06：行身份知道自己属于哪一个模型；一块行模型里有每一份模型那一棵。

一个工程里放两个模型：第一个是 collision-pair.pmx（3 根骨、2 个表示枠、1 个形态），第二个是
structure-groups.pmx（8 根骨、4 个表示枠、4 个形态）。两份形状差得够远，"行换过去了"才读得出来。

判的是同一件事的四个面：
一、同一份行模型里两份模型各一棵：第一份的行与它自己那份单模型工程逐格相同（产品另一条读数：同一份资产、
   同一个动作、没有第二个模型），第二份的行是它自己的（身份全部带 model:1/ 前缀，骨行与形态行数由那份资产
   的字节说）。一份模型的行不会因为另一份进来而改一格。
二、行身份按模型寻址：两份行身份集合不相交，同一个骨下标在两个模型上是两个身份；两种拼法（有前缀与
   没有前缀）都认，落到同一行；选中站在第二份模型上时，第一份模型的行按名拒绝。
三、两块视图读的是同一份行模型：结构视图摆出全部模型的那些行（与当前站在哪一份模型无关）；时间视图的
   选中档只摆当前模型那条父链，最宽一档摆出整份行模型；三档过滤每一档都是行模型身份序列的一个子序列。
四、反证从判据这一侧伪造：把某一行的父行改到另一棵树上、把结构视图的行换成别的、把时间视图最宽一档
   少一行，判定函数必红并点名。产品里没有为了让判据变红的开关。

期望值来自资产的字节（tests/fixture_bytes.py 自己解析 PMX/VMD）、产品另一条读数（同一份资产的单模型
工程）、以及行模型自己那格 parent；没有一条读 src/ 下的文本，不取钟。

判不了什么：
- 模型之间能不能互相碰撞、第二个模型的像素与上传不在本票（那是 01 与 11 的读数）。
- 结构视图的折叠与三栏宽度、时间视图的缩放滚动不在本票，它们各有一条既有判据。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_190_the_row_model_reads_the_disk import expected_rows  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t254-row-identity-knows-its-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIRST = "collision-pair.pmx"
SECOND = "structure-groups.pmx"
MOTION = "collision-pair.vmd"
FIRST_MOTION = "collision-pair.vmd"

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)
PRINTED = "T254 "


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def environment(**extra):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(extra)
    return env


def run_cli(*argv, **extra):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=environment(**extra))


def save_one_model_project():
    path = work("one-model.project.json")
    proc = run_cli("timeline_dump", "--model", os.path.join(FIXTURES, FIRST), "--motion",
                   os.path.join(FIXTURES, MOTION), "--profile", "none", "--scrub", "0",
                   "--project-save", path, "--output", work("one-model.json"))
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s"
                             % text_of(proc)[:1200])
    return path


def with_second_model(source, target):
    with open(source, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    segment = segments[0]
    second = segment.replace(FIRST, SECOND, 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two references apart")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def model_name_of(reference):
    path = work("name-" + reference + ".json")
    proc = run_cli("timeline_dump", "--model", os.path.join(FIXTURES, reference), "--profile", "none",
                   "--output", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the model name of %s cannot be read: %s" % (reference, text_of(proc)[:800]))
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["model_name"]


# ---- 行身份的两个格子：这一行属于哪一个模型、它是哪一类 ----------------------------------------

def model_of(identity):
    if not identity.startswith("model:"):
        return 0
    head = identity[len("model:"):]
    return int(head.split("/", 1)[0])


def kind_of(identity):
    rest = identity
    if rest.startswith("model:") and "/" in rest:
        rest = rest.split("/", 1)[1]
    return rest.split(":", 1)[0]


def prefixed(rows, model):
    """同一份资产的行，换到第 model 个模型上：模型行是 model:<n>，其余每一行带 model:<n>/ 前缀。"""
    out = []
    for row in rows:
        one = dict(row)
        owner = "model:%d" % model
        if row["kind"] == "model":
            one["identity"] = owner
        else:
            one["identity"] = owner + "/" + row["identity"]
        if row["parent"]:
            one["parent"] = owner if row["parent"] == "model:0" else owner + "/" + row["parent"]
        out.append(one)
    return out


def tree_rows(reading, model):
    """一条读数里第 model 号模型自己那一棵：镜头那一行是场景的，不属于任何一份模型。"""
    return [row for row in reading.get("rows") or ()
            if row.get("kind") != "camera" and model_of(row.get("identity") or "") == model]


def expected_tree(pmx, motion, model):
    rows = [row for row in expected_rows(pmx, motion) if row.get("kind") != "camera"]
    return prefixed(rows, model) if model else rows


# ---- 判据函数：每一条都只判一类事实，坏读数喂进来必须红 --------------------------------------

def row_problems(expected, got, where):
    """逐行对账：身份、类、层级、父行、名字、有键的帧（期望值来自字节或另一条产品读数）。"""
    problems = []
    if len(expected) != len(got):
        problems.append("%s: the tree holds %d row(s) where the expectation says %d: %r"
                        % (where, len(got), len(expected), [row.get("identity") for row in got]))
    for index, want in enumerate(expected):
        if index >= len(got):
            break
        have = got[index]
        place = "%s row %d (%s)" % (where, index, want["identity"])
        if have.get("identity") != want["identity"]:
            problems.append("%s: the row model puts %r there" % (place, have.get("identity")))
            continue
        for cell in ("kind", "level", "parent", "name"):
            if cell in want and have.get(cell) != want[cell]:
                problems.append("%s: %s=%r, the expectation says %r" % (place, cell, have.get(cell), want[cell]))
        if "special" in want and bool(have.get("special")) != want["special"]:
            problems.append("%s: special=%r, the expectation says %r"
                            % (place, have.get("special"), want["special"]))
        if list(have.get("key_frames") or ()) != list(want["key_frames"]):
            problems.append("%s: key_frames=%r, the expectation says %r"
                            % (place, have.get("key_frames"), want["key_frames"]))
    return problems


def belongs_problems(rows, model, where):
    problems = []
    for row in rows:
        owner = model_of(row.get("identity") or "")
        if owner != model:
            problems.append("%s: the row %r belongs to model %d, and this reading is about model %d"
                            % (where, row.get("identity"), owner, model))
    return problems


def counts_problems(reading, model, pmx):
    """骨行与形态行各有多少：那份资产的字节说。"""
    problems = []
    rows = tree_rows(reading, model)
    want_bones = pmx["counts"]["bones"]
    want_morphs = pmx["counts"]["morphs"]
    got_bones = len([row for row in rows if row.get("kind") == "bone"])
    got_morphs = len([row for row in rows if row.get("kind") == "morph"])
    if got_bones != want_bones:
        problems.append("model %d's tree holds %d bone row(s) and its asset holds %d bones"
                        % (model, got_bones, want_bones))
    if got_morphs != want_morphs:
        problems.append("model %d's tree holds %d morph row(s) and its asset holds %d morphs"
                        % (model, got_morphs, want_morphs))
    return problems


def model_row_problems(reading, model, identity, name):
    rows = tree_rows(reading, model)
    problems = []
    if not rows:
        return ["model %d's tree holds no row at all" % model]
    first = rows[0]
    if first.get("kind") != "model":
        problems.append("the first row of model %d is %r, not the model row" % (model, first.get("identity")))
    if first.get("identity") != "model:%d" % model:
        problems.append("the model row of model %d is named %r" % (model, first.get("identity")))
    if first.get("parent") or first.get("level") != 0:
        problems.append("the model row of model %d has level=%r parent=%r, and it is a top-level row"
                        % (model, first.get("level"), first.get("parent")))
    #  03：模型行显示的是身份加名字（与读数报的那个身份同一串），不是名字本身。
    if first.get("name") != identity + " " + name:
        problems.append("the model row of model %d displays %r, and its identity plus that asset's name is %r"
                        % (model, first.get("name"), identity + " " + name))
    return problems


def ancestors(rows, identity):
    by_identity = dict((row.get("identity"), row) for row in rows)
    chain = []
    cursor = by_identity.get(identity)
    while cursor is not None:
        chain.append(cursor)
        parent = cursor.get("parent") or ""
        if not parent:
            break
        cursor = by_identity.get(parent)
        if cursor is None:
            chain.append({"identity": parent, "missing": True})
            break
    return chain


def chain_problems(rows, model):
    """每一行只有一条父链：父行在同一棵树上、属于同一个模型、层级严格递减、走到模型行为止。"""
    problems = []
    by_identity = dict((row.get("identity"), row) for row in rows)
    for row in rows:
        identity = row.get("identity")
        parent = row.get("parent") or ""
        if row.get("kind") == "model":
            if parent:
                problems.append("the model row %r has the parent %r" % (identity, parent))
            continue
        if not parent:
            problems.append("the row %r has no parent: every row below the model row has exactly one"
                            % (identity,))
            continue
        if parent not in by_identity:
            problems.append("the row %r names the parent %r, which is not a row of this model" % (identity, parent))
            continue
        if model_of(parent) != model:
            problems.append("the row %r has the parent %r of model %d (this model is %d): the chain crossed a model"
                            % (identity, parent, model_of(parent), model))
        chain = ancestors(rows, identity)
        if chain and chain[-1].get("missing"):
            problems.append("walking the parents of %r leaves this model at %r" % (identity, chain[-1]["identity"]))
            continue
        if not chain or chain[-1].get("identity") != "model:%d" % model:
            problems.append("walking the parents of %r does not end on the model row %r: %r"
                            % (identity, "model:%d" % model, [step.get("identity") for step in chain]))
            continue
        levels = [step.get("level") for step in chain]
        for before, after in zip(levels, levels[1:]):
            if not (isinstance(before, int) and isinstance(after, int) and after < before):
                problems.append("the chain of %r does not climb one level at a time: levels %r" % (identity, levels))
                break
        if any(step.get("kind") == "model" for step in chain[:-1]):
            problems.append("the chain of %r meets a second model row on the way up: %r"
                            % (identity, [step.get("identity") for step in chain]))
    return problems


def subsequence_problems(visible, all_rows, where):
    """一档过滤只拿掉行：留下来的每一个身份都在行模型里，顺序也还是行模型里的顺序。"""
    problems = []
    identities = [row.get("identity") for row in all_rows]
    cursor = 0
    for identity in visible:
        while cursor < len(identities) and identities[cursor] != identity:
            cursor += 1
        if cursor >= len(identities):
            problems.append("%s: the row %r is shown and is not the next row of the row model (%r): the filter"
                            " moved a row or invented an identity" % (where, identity, identities))
            break
        cursor += 1
    return problems


def all_rows_problems(reading, rows, where):
    """最宽那一档摆的就是整份行模型：身份序列逐格相同，少一行多一行都红。"""
    want = [row.get("identity") for row in rows]
    got = list(reading.get("identities") or ())
    if got != want:
        return ["%s: the widest level shows %r where the row model holds %r" % (where, got, want)]
    return []


def view_row_problems(reading, rows, where, shows_every_row=True):
    problems = subsequence_problems(reading.get("identities") or (), rows, where)
    if reading.get("identities_match_the_row_model") is not True and reading.get(
            "identities_are_the_row_model") is not True:
        problems.append("%s: the view says its rows are not the row model's rows (%r of %r)"
                        % (where, reading.get("rows"), reading.get("row_model_rows")))
    if shows_every_row and reading.get("rows") != len(rows):
        problems.append("%s: the view holds %r row(s) and the row model holds %d"
                        % (where, reading.get("rows"), len(rows)))
    return problems


# ---- 无窗口那一半：行模型与按身份寻址 --------------------------------------------------------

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



class TheRowIdentityKnowsItsModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model = save_one_model_project()
        cls.two_model = with_second_model(cls.one_model, work("two-model.project.json"))
        cls.references = [json.loads(segment)["reference"] for segment in model_segments(cls.two_model)]
        if len(cls.references) != 2:
            raise AssertionError("the setup project does not hold two models: %r" % (cls.references,))
        cls.first = fb.pmx(read_bytes(os.path.join(FIXTURES, FIRST)))
        cls.second = fb.pmx(read_bytes(os.path.join(FIXTURES, SECOND)))
        cls.motion = fb.vmd(read_bytes(os.path.join(FIXTURES, FIRST_MOTION)))
        cls.first_name = model_name_of(FIRST)
        cls.second_name = model_name_of(SECOND)
        if cls.first_name == cls.second_name:
            raise AssertionError("the two assets carry the same model name (%r): the model row cannot tell them"
                                 " apart" % cls.first_name)
        if cls.first["counts"]["bones"] == cls.second["counts"]["bones"]:
            raise AssertionError("the two assets carry the same number of bones: 'the rows switched' would not be"
                                 " readable")
        cls.first_rows = expected_tree(cls.first, cls.motion, 0)
        cls.second_rows = expected_tree(cls.second, cls.motion, 1)

    # ---- 现场 -------------------------------------------------------------------------------

    def a_session(self, project, **extra):
        port = PortOnAHostWithNoWindow("t254-" + os.path.basename(project), env=extra or None)
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return entry_answer(port, operator, dict((name, str(value)) for name, value in params.items()))

    def rows_of(self, port):
        answer = self.ask(port, "row_model")
        self.assertTrue(answer["ok"], "the row model reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def land_on(self, port, identity, bone=0):
        answer = self.ask(port, "select_bone", index=bone, model=identity)
        self.assertTrue(answer["ok"], "landing on bone %d of the model %s was refused: %r"
                        % (bone, identity, answer.get("text")))

    # ---- 一、一棵树各自那份资产 --------------------------------------------------------------

    def test_the_first_models_rows_are_the_rows_of_its_own_project(self):
        alone = self.rows_of(self.a_session(self.one_model))
        together = self.rows_of(self.a_session(self.two_model))
        prefix = len(alone.get("rows") or [])
        self.assertEqual((together.get("rows") or [])[:prefix], alone.get("rows"),
                         "putting a second model into the project changed the first model's rows: the first"
                         " %d row(s) are %r and the one-model project's are %r"
                         % (prefix, [row.get("identity") for row in (together.get("rows") or [])[:prefix]],
                            [row.get("identity") for row in alone.get("rows") or ()]))
        self.assertEqual(row_problems(self.first_rows, tree_rows(together, 0), "model 0"), [],
                         "the first model's rows are not the rows its own asset and motion describe")

    def test_the_second_models_rows_are_its_own(self):
        port = self.a_session(self.two_model)
        together = self.rows_of(port)
        state = self.ask(port, "state")["data"]
        order = state.get("model_order") or []
        problems = model_row_problems(together, 1, order[1] if len(order) > 1 else "#2", self.second_name)
        problems += counts_problems(together, 1, self.second)
        problems += row_problems(self.second_rows, tree_rows(together, 1), "model 1")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_four_top_level_rows_are_the_camera_and_the_two_models(self):
        together = self.rows_of(self.a_session(self.two_model))
        self.assertEqual(together.get("roots"), ["camera:0", "model:0", "model:1"],
                         "the top-level rows are %r, not the camera lane beside the two model rows"
                         % (together.get("roots"),))
        cameras = [row for row in together.get("rows") or () if row.get("kind") == "camera"]
        self.assertEqual(len(cameras), 1,
                         "the table holds %d camera row(s): the camera lane is one row the scene owns"
                         % len(cameras))
        self.assertEqual((cameras[0].get("level"), cameras[0].get("parent")), (0, ""),
                         "the camera row is level=%r parent=%r, and it is a top-level row"
                         % (cameras[0].get("level"), cameras[0].get("parent")))

    def test_no_identity_is_shared_between_the_two_models(self):
        together = self.rows_of(self.a_session(self.two_model))
        first_identities = [row.get("identity") for row in tree_rows(together, 0)]
        second_identities = [row.get("identity") for row in tree_rows(together, 1)]
        shared = sorted(set(first_identities) & set(second_identities))
        self.assertEqual(shared, [], "the same identity names a row of both models: %r" % (shared,))
        first_bones = [identity for identity in first_identities if kind_of(identity) == "bone"]
        second_bones = [identity for identity in second_identities if kind_of(identity) == "bone"]
        self.assertEqual(len(first_bones), self.first["counts"]["bones"])
        self.assertEqual(len(second_bones), self.second["counts"]["bones"])

    # ---- 二、两种拼法都认，且各说各的模型 ---------------------------------------------------

    def test_both_spellings_of_an_identity_reach_the_same_row(self):
        port = self.a_session(self.one_model)
        named = self.ask(port, "select_row", row="bone:1")
        self.assertTrue(named["ok"], "the identity 'bone:1' was refused on a one model session: %r"
                        % (named.get("text"),))
        self.assertEqual(self.ask(port, "state")["data"].get("selected_bone"), 1,
                         "'bone:1' did not land on bone 1: %r" % (self.ask(port, "state")["data"],))
        explicit = self.ask(port, "select_row", row="model:0/bone:1")
        self.assertTrue(explicit["ok"], "the same row spelled 'model:0/bone:1' was refused: %r"
                        % (explicit.get("text"),))
        self.assertEqual(self.ask(port, "state")["data"].get("selected_bone"), 1,
                         "'model:0/bone:1' did not land on bone 1")

    def test_an_identity_of_the_other_model_is_refused_by_name(self):
        port = self.a_session(self.two_model)
        self.land_on(port, "#2")
        mine = self.ask(port, "select_row", row="model:1/bone:0")
        self.assertTrue(mine["ok"], "the identity this model's own row carries was refused: %r"
                        % (mine.get("text"),))
        state = self.ask(port, "state")["data"]
        self.assertEqual(state.get("model_index"), 1,
                         "the row 'model:1/bone:0' landed on model %r" % (state.get("model_index"),))
        self.assertEqual(state.get("selected_bone"), 0, "the row 'model:1/bone:0' landed on bone %r"
                         % (state.get("selected_bone"),))
        before = self.ask(port, "state")["data"]
        other = self.ask(port, "select_row", row="bone:0")
        self.assertFalse(other["ok"], "while the selection stands on model 1, the identity 'bone:0' (a row of"
                                      " model 0) was accepted: %r" % (other.get("text"),))
        self.assertIn("bone:0", other.get("text") or "",
                      "the refusal does not name the identity asked for: %r" % (other.get("text"),))
        self.assertEqual(self.ask(port, "state")["data"], before,
                         "a refused row identity moved the session's selection")

    # ---- 三、一条父链 ------------------------------------------------------------------------

    def test_every_row_has_exactly_one_parent_chain(self):
        together = self.rows_of(self.a_session(self.two_model))
        problems = chain_problems(tree_rows(together, 0), 0)
        problems += chain_problems(tree_rows(together, 1), 1)
        self.assertEqual(problems, [], "\n".join(problems))
        bone = [row for row in tree_rows(together, 1) if kind_of(row.get("identity")) == "bone"][0]
        chain = [step.get("identity") for step in ancestors(tree_rows(together, 1), bone["identity"])]
        self.assertEqual(len(chain), 3, "a bone row's chain is the model row, its group and the bone itself: %r"
                         % (chain,))
        self.assertEqual(chain[-1], "model:1", "the chain of a bone row of model 1 ends on %r" % (chain[-1],))

    # ---- 四、反证：从判据这一侧把读数改坏 ------------------------------------------------

    def test_the_judgements_turn_red_on_bad_readings(self):
        together = self.rows_of(self.a_session(self.two_model))
        control = tree_rows(together, 1)
        self.assertEqual(chain_problems(control, 1), [], "the control reading is judged red")
        self.assertEqual(belongs_problems(control, 1, "control"), [], "the control reading is judged red")
        crossed = json.loads(json.dumps(control))
        crossed[1]["parent"] = "model:0"
        self.assertTrue(chain_problems(crossed, 1),
                        "a row whose parent is of another model was accepted")
        severed = json.loads(json.dumps(control))
        severed[1]["parent"] = ""
        self.assertTrue(chain_problems(severed, 1), "a row with no parent was accepted")
        doctor = json.loads(json.dumps(control))
        for row in doctor:
            if row.get("kind") == "bone":
                row["identity"] = "bone:0"
                break
        self.assertTrue(belongs_problems(doctor, 1, "the rows of model 0"),
                        "a row of model 1 respelled as model 0's row was accepted as the rows of model 1")
        wrong_name = json.loads(json.dumps(together))
        wrong_name["rows"][1]["name"] = "not the model row's name"
        self.assertTrue(model_row_problems(wrong_name, 0, "#1", self.first_name),
                        "the model row named something else and was accepted")


# ---- 有窗口那一半：两块视图读同一份行模型 ------------------------------------------------------

SCRIPT = r"""
import json
import mmdm

PROJECT = @PROJECT@


def named(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")),
            "said": " ".join(str(line) for line in (answer.get("log") or []))}


def say(tag, payload):
    print("T254 " + tag + " " + json.dumps(payload, ensure_ascii=True, sort_keys=True), flush=True)

named("open_project", path=PROJECT)
say("CELLS open", named("state"))
say("ROWS model0", named("row_model"))
say("VIEW model0", named("structure_view"))
named("time_display", filter="selected")
say("TIME model0 none", named("time_view"))
say("CLICK model0 bone0", trying("structure_row", row="bone:0"))
say("CELLS model0 bone0", named("state"))
say("TIME model0 selected", named("time_view"))
named("time_display", filter="all")
say("TIME model0 all", named("time_view"))
named("time_display", filter="with_keys")
say("TIME model0 with_keys", named("time_view"))
say("SELECT model1", trying("select_bone", index=0, model="#2"))
say("CELLS model1", named("state"))
say("ROWS model1", named("row_model"))
say("VIEW model1", named("structure_view"))
named("time_display", filter="selected")
say("TIME model1 selected", named("time_view"))
named("time_display", filter="all")
say("TIME model1 all", named("time_view"))
named("time_display", filter="with_keys")
say("TIME model1 with_keys", named("time_view"))
say("CLICK model1 bone1", trying("structure_row", row="model:1/bone:1"))
say("CELLS model1 bone1", named("state"))
named("time_display", filter="selected")
say("TIME model1 bone1", named("time_view"))
say("CLICK model0 bone0 again", trying("structure_row", row="bone:0"))
"""


def script_file():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-views.py")
    body = SCRIPT.replace("@PROJECT@", repr(TWO_MODEL_HOLDER["path"]))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


TWO_MODEL_HOLDER = {}

TAGGED = re.compile(r"^%s(?P<tag>.+?) (?P<json>\{.*\})$" % PRINTED)


def readings(blob):
    out = {}
    for raw in (blob or "").splitlines():
        found = TAGGED.match(raw.strip())
        if found is None:
            continue
        out[found.group("tag")] = json.loads(found.group("json"))
    return out


class TheTwoViewsReadTheOneRowModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        if TWO_MODEL_HOLDER.get("path") is None:
            one_model = save_one_model_project()
            TWO_MODEL_HOLDER["path"] = with_second_model(one_model, os.path.join(TMP, "views.project.json"))
        cls.project = TWO_MODEL_HOLDER["path"]
        cls.second = fb.pmx(read_bytes(os.path.join(FIXTURES, SECOND)))
        cls.second_name = model_name_of(SECOND)
        environment_ = gui_environment()
        env = environment(**{})
        env["PATH"] = environment_.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        cls.proc = subprocess.run([environment_.exe, "python", "--profile", "none", "--script", script_file()],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  env=env, cwd=ROOT)
        cls.blob = text_of(cls.proc)
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, cls.blob[:2000]))
        cls.cells = readings(cls.blob)
        wanted = ["CELLS open", "ROWS model0", "VIEW model0", "TIME model0 none", "CLICK model0 bone0",
                  "CELLS model0 bone0", "TIME model0 selected", "TIME model0 all", "TIME model0 with_keys",
                  "SELECT model1", "CELLS model1", "ROWS model1", "VIEW model1", "TIME model1 selected",
                  "TIME model1 all", "TIME model1 with_keys", "CLICK model1 bone1", "CELLS model1 bone1",
                  "TIME model1 bone1"]
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s): %s" % (missing, cls.blob[:2000]))

    def reading(self, tag):
        self.assertIn(tag, self.cells, "the script printed no %r line" % tag)
        return self.cells[tag]

    # ---- 结构视图 ----------------------------------------------------------------------------

    def test_the_structure_view_shows_every_models_rows_in_the_row_models_order(self):
        problems = []
        for tag in ("VIEW model0", "VIEW model1"):
            rows = self.reading("ROWS model0").get("rows") or []
            problems += view_row_problems(self.reading(tag), rows, tag)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_switching_the_current_model_moves_no_row_of_the_structure_view(self):
        before = self.reading("VIEW model0")
        after = self.reading("VIEW model1")
        self.assertTrue(before.get("identities"), "the structure view holds no row at all: %r" % (before,))
        self.assertEqual(after.get("identities"), before.get("identities"),
                         "moving the current model moved rows of the structure view: the row model is the"
                         " session's, so the outline does not depend on which model the selection stands on")
        self.assertEqual(self.reading("ROWS model1"), self.reading("ROWS model0"),
                         "the row model document changed when the current model moved")

    # ---- 时间视图 ----------------------------------------------------------------------------

    def test_the_time_view_aggregates_one_parent_chain_of_the_current_model(self):
        problems = []
        for model, rows_tag, cell_tag, bone in ((0, "ROWS model0", "TIME model0 selected", "bone:0"),
                                                (1, "ROWS model1", "TIME model1 bone1", "model:1/bone:1")):
            rows = self.reading(rows_tag).get("rows") or []
            visible = self.reading(cell_tag)
            shown = visible.get("identities") or []
            #   一条父链从模型行往下念（行模型里的顺序），祖先的走来方向是自下而上，所以翻过来。
            chain = [step.get("identity") for step in reversed(ancestors(rows, bone))]
            problems += subsequence_problems(shown, rows, "the time view of model %d" % model)
            if shown != chain:
                problems.append("the time view of model %d shows %r where the chain of %r is %r"
                                % (model, shown, bone, chain))
            if len(chain) != 3:
                problems.append("the chain of %r holds %d row(s): %r" % (bone, len(chain), chain))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_selected_level_shows_only_the_current_models_rows(self):
        problems = []
        for model, tag in ((0, "TIME model0 none"), (0, "TIME model0 selected"), (1, "TIME model1 selected")):
            reading = self.reading(tag)
            problems += belongs_problems([{"identity": identity} for identity in reading.get("identities") or ()],
                                         model, tag)
            problems += subsequence_problems(reading.get("identities") or (),
                                             self.reading("ROWS model0").get("rows") or [], tag)
        none_selected = self.reading("TIME model0 none").get("identities") or []
        self.assertEqual(none_selected, ["model:0"],
                         "with no bone selected the time view shows the model row alone, and it shows %r"
                         % (none_selected,))
        self.assertEqual(problems, [], "\n".join(problems))

    # ---- 三档过滤：只拿行、不换行、不造新身份 --------------------------------------------------

    def test_the_three_row_filters_only_take_rows_away(self):
        problems = []
        rows = self.reading("ROWS model0").get("rows") or []
        for all_tag in ("TIME model0 all", "TIME model1 all"):
            problems += all_rows_problems(self.reading(all_tag), rows, all_tag)
        for model in (0, 1):
            with_keys = self.reading("TIME model%d with_keys" % model)
            problems += subsequence_problems(with_keys.get("identities") or (), rows,
                                             "TIME model%d with_keys" % model)
            for identity in with_keys.get("identities") or ():
                row = [one for one in rows if one.get("identity") == identity]
                if not row:
                    problems.append("the 'rows with keys' level shows %r, which is not a row of the row model"
                                    % (identity,))
                elif not (row[0].get("key_frames") or ()) and identity != rows[0].get("identity"):
                    problems.append("the 'rows with keys' level shows %r and that row holds no key" % (identity,))
        self.assertEqual(problems, [], "\n".join(problems))

    # ---- 反证：坏的视图读数必须在判据这一侧变红 ----------------------------------------------

    def test_the_judgements_turn_red_on_bad_view_readings(self):
        rows = self.reading("ROWS model1").get("rows") or []
        control = self.reading("VIEW model0")
        self.assertEqual(view_row_problems(control, rows, "control"), [],
                         "the control reading is judged red")
        missing = dict(control, identities=(control.get("identities") or [])[:-1], rows=control.get("rows") - 1)
        self.assertTrue(view_row_problems(missing, rows, "a row missing"),
                        "a structure view with one row fewer than the row model was accepted")
        invented = dict(control, identities=["model:1/bone:99"])
        self.assertTrue(view_row_problems(invented, rows, "an invented row"),
                        "a row the row model does not hold was accepted")
        moved = list(reversed(control.get("identities") or ()))
        self.assertTrue(subsequence_problems(moved, rows, "reversed"),
                        "a reversed row order was accepted as the row model's order")
        every = dict(self.reading("TIME model1 all"))
        every["identities"] = (every.get("identities") or [])[:-1]
        self.assertTrue(all_rows_problems(every, rows, "one row missing"),
                        "the widest filter level was accepted with one row fewer than the row model")


if __name__ == "__main__":
    unittest.main(verbosity=2)
