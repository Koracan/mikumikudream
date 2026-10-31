#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：行模型是一片森林——镜头站在顶级，每一份模型自己一棵。

一个真会话里先读 0 份模型的那一版，再按产品自己的门追加三份模型（三份形状差得够远：8 骨 4 枠 4 形态 /
3 骨 2 枠 1 形态 / 4 骨 2 枠 1 形态，其中一份的形态类别是 other），再读一次。判两件事：

一、0 份模型时表里只剩镜头那一行：roots 是 ["camera:0"]，它自己 level 0、parent 空串、has_model 假。
二、三份模型时顶级行是四个（镜头 + 三份模型），每份模型自己那一棵的行逐格是它那份资产在该动作下的行：
   身份、类、层级、父行——期望值由 tests/fixture_bytes.py 自己解析 PMX 字节得出（与票 02 的行模型判据同一份
   读者），不读 src/ 下的文本，不取钟。

反证在 test_369：从判据这一侧把读数改坏（roots 声称只有一棵、一行换成另一棵树的身份），这两条必红并点名。

判不了什么：
- 不判"第几棵树是哪一份模型"以外的东西：行的顺序就是场景里模型的顺序，这一条由 roots 与每棵树的身份读。
- 不判折叠、列宽、拖拽（射程之外）。
- 不判镜头轨的键帧：镜头那一行在哪一层由这里判，它的键帧由 test_190 / test_285 判。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from test_190_the_row_model_reads_the_disk import expected_rows  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t368-the-outline-holds-every-model")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODELS = ("structure-groups.pmx", "collision-pair.pmx", "single-joint-pendulum.pmx")
WANT_ROOTS = ["camera:0", "model:0", "model:1", "model:2"]
ROW_CELLS = ("identity", "kind", "level", "parent")
NO_MOTION = {"bone_keys": [], "morph_keys": [], "camera_keys": [], "ik_keys": []}


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def model_of(identity):
    """一行身份属于第几号模型：第一号不带前缀，之后的带 model:<n>/。认不出时答 None。"""
    if not identity.startswith("model:"):
        return 0
    head = identity[len("model:"):].split("/", 1)[0]
    return int(head) if head.isdigit() else None


def prefixed(rows, model):
    """同一份资产的行换到第 model 号模型上：模型行是 model:<n>，其余每一行带 model:<n>/ 前缀。"""
    owner = "model:%d" % model
    out = []
    for row in rows:
        one = dict(row)
        if row["kind"] == "model":
            one["identity"] = owner
        else:
            one["identity"] = owner + "/" + row["identity"]
        if row["parent"]:
            one["parent"] = owner if row["parent"] == "model:0" else owner + "/" + row["parent"]
        out.append(one)
    return out


def expected_tree(pmx, model):
    """一份模型自己那一棵：模型行到它自己的骨 / 形态 / ik，身份从字节读，镜头那一行不属于它。"""
    rows = [row for row in expected_rows(pmx, NO_MOTION) if row.get("kind") != "camera"]
    if model:
        rows = prefixed(rows, model)
    return [dict((cell, row[cell]) for cell in ROW_CELLS) for row in rows]


def top_level_problems(reading, want_roots, where):
    """顶级行：roots 那一格、那些行的 level / parent，以及"parent 为空的行是不是就是它们"。"""
    rows = reading.get("rows") or []
    roots = reading.get("roots")
    problems = []
    if not isinstance(roots, list):
        problems.append("%s: the reading carries no roots cell (%r): the top-level rows are the scene's camera"
                        " lane and one row per model, and the criterion reads them from that cell"
                        % (where, roots))
        return problems
    if roots != list(want_roots):
        problems.append("%s: the top-level rows are %r, and this scene's camera lane plus %d model row(s) are %r"
                        " (expected %r, got %r)"
                        % (where, roots, len(want_roots) - 1, list(want_roots), list(want_roots), roots))
    by_identity = dict((row.get("identity"), row) for row in rows)
    for identity in roots:
        row = by_identity.get(identity)
        if row is None:
            problems.append("%s: the root %r is not a row of this table" % (where, identity))
        elif row.get("level") != 0 or (row.get("parent") or ""):
            problems.append("%s: the root %r has level=%r parent=%r, and a top-level row is level 0 with an"
                            " empty parent (expected level 0, parent ''; got level %r, parent %r)"
                            % (where, identity, row.get("level"), row.get("parent"), row.get("level"),
                               row.get("parent")))
    top = [row.get("identity") for row in rows if row.get("level") == 0 and not (row.get("parent") or "")]
    if top != list(roots):
        problems.append("%s: the rows whose parent is empty are %r and the roots cell says %r"
                        " (expected %r, got %r)" % (where, top, roots, top, roots))
    return problems


KIND_CELL = {"bone": "bone_rows", "morph": "morph_rows", "ik": "ik_rows",
             "controller": "controller_rows", "group": "groups"}


def counts_problems(reading, expected_trees, where):
    """读数自己数的骨 / 形态 / ik / 控制器 / 组：每一棵树上那几类行加起来，镜头那一格是场景的那一行。"""
    want = dict((cell, 0) for cell in KIND_CELL.values())
    for _model, rows in expected_trees:
        for row in rows:
            cell = KIND_CELL.get(row["kind"])
            if cell:
                want[cell] += 1
    want["camera_rows"] = 1
    problems = []
    for cell in sorted(want):
        if reading.get(cell) != want[cell]:
            problems.append("%s: %s=%r and the rows this scene's assets describe hold %d"
                            " (expected %d, got %r)" % (where, cell, reading.get(cell), want[cell], want[cell],
                                                        reading.get(cell)))
    return problems


def tree_problems(reading, expected_trees, where):
    """每一份模型自己那一棵：行序、身份、类、层级、父行逐格，期望值来自那份资产的字节。"""
    rows = reading.get("rows") or []
    problems = []
    models = [model for model, _rows in expected_trees]
    for row in rows:
        if row.get("kind") == "camera":
            continue
        owner = model_of(row.get("identity") or "")
        if owner is None or owner not in models:
            problems.append("%s: the row %r belongs to no model of this scene (%r)"
                            % (where, row.get("identity"), models))
    order = [model_of(row.get("identity") or "") for row in rows if row.get("kind") != "camera"]
    seen = [owner for index, owner in enumerate(order) if index == 0 or order[index - 1] != owner]
    if seen != models:
        problems.append("%s: the models' trees stand in the order %r and the scene's order is %r"
                        " (expected %r, got %r)" % (where, seen, models, models, seen))
    for model, expected in expected_trees:
        got = [row for row in rows
               if row.get("kind") != "camera" and model_of(row.get("identity") or "") == model]
        if len(got) != len(expected):
            problems.append("%s: model %d's tree holds %d row(s) and its asset's bytes describe %d"
                            " (expected %d, got %d): %r"
                            % (where, model, len(got), len(expected), len(expected), len(got),
                               [row.get("identity") for row in got]))
        for index, want in enumerate(expected):
            if index >= len(got):
                break
            have = got[index]
            for cell in ROW_CELLS:
                if have.get(cell) != want[cell]:
                    problems.append("%s: model %d row %d: %s=%r and the asset's bytes say %r"
                                    " (expected %r, got %r)"
                                    % (where, model, index, cell, have.get(cell), want[cell], want[cell],
                                       have.get(cell)))
                    break
    return problems


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def the_expected_trees():
    return [(model, expected_tree(fb.pmx(read_bytes(os.path.join(FIXTURES, name))), model))
            for model, name in enumerate(MODELS)]


def the_readings(label):
    """一条真会话：先读 0 份模型的那一版，再按产品自己的门追加三份模型，再读一次。"""
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        raise AssertionError("the host with no window opened no control port at all")
    try:
        ran = ask(port, "new_project")
        if not ran.get("ok"):
            raise AssertionError("new_project did not run: %r" % (ran.get("text"),))
        empty = ask(port, "row_model").get("data")
        for name in MODELS:
            added = ask(port, "add_model", path=os.path.join(FIXTURES, name))
            if not added.get("ok"):
                raise AssertionError("adding %s to the scene did not run: %r" % (name, added.get("text")))
        full = ask(port, "row_model").get("data")
        state = ask(port, "state").get("data") or {}
    finally:
        port.close()
    for label_, reading in (("the scene with no model", empty), ("the scene with three models", full)):
        if not isinstance(reading, dict):
            raise AssertionError("the row model reading of %s answered no data block" % label_)
    return empty, full, state


class TheOutlineHoldsEveryModel(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.empty, cls.full, cls.state = the_readings("t368-forest")
        cls.expected_trees = the_expected_trees()

    def test_1_the_empty_scene_is_the_camera_row_alone(self):
        problems = top_level_problems(self.empty, ["camera:0"], "the scene with no model")
        rows = self.empty.get("rows") or []
        if len(rows) != 1:
            problems.append("the scene with no model holds %d row(s) and there is exactly one: the camera lane"
                            " (expected 1, got %d): %r"
                            % (len(rows), len(rows), [row.get("identity") for row in rows]))
        if rows:
            camera = rows[0]
            if camera.get("kind") != "camera" or camera.get("identity") != "camera:0":
                problems.append("the one row of an empty scene is %r (%r), and it is the camera lane camera:0"
                                " (expected camera:0, got %r)"
                                % (camera.get("identity"), camera.get("kind"), camera.get("identity")))
            if camera.get("level") != 0 or (camera.get("parent") or ""):
                problems.append("the camera row of an empty scene has level=%r parent=%r, and it is a top-level"
                                " row (expected level 0, parent ''; got level %r, parent %r)"
                                % (camera.get("level"), camera.get("parent"), camera.get("level"),
                                   camera.get("parent")))
        if self.empty.get("has_model") is not False:
            problems.append("the row model of a scene that holds no model says has_model=%r (expected False)"
                            % (self.empty.get("has_model"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_2_the_three_models_are_three_trees_beside_the_camera(self):
        self.assertEqual(self.state.get("instances"), len(MODELS),
                         "the premise is a session holding %d model(s), and it holds %r"
                         % (len(MODELS), self.state.get("instances")))
        problems = top_level_problems(self.full, WANT_ROOTS, "the scene with three models")
        cameras = [row for row in self.full.get("rows") or [] if row.get("kind") == "camera"]
        if len(cameras) != 1:
            problems.append("the table holds %d camera row(s), and the scene's camera lane is one row no model"
                            " owns (expected 1, got %d)" % (len(cameras), len(cameras)))
        if (self.full.get("rows") or [{}])[0].get("identity") != "camera:0":
            problems.append("the first row of the table is %r, and the camera lane stands first"
                            % ((self.full.get("rows") or [{}])[0].get("identity"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_each_tree_is_the_rows_its_own_asset_describes(self):
        problems = tree_problems(self.full, self.expected_trees, "the scene with three models")
        problems += counts_problems(self.full, self.expected_trees, "the scene with three models")
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
