#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：模型池给每一份模型一个身份（单调递增、删除不复用、界面与读数报成 #3）。

六组读数（票面六格一条一组）加一条反证。期望值来自资产的字节（PMX 头里那一段名字）、产品自己写下的
工程文件与产品自己的读数，没有一处来自被测实现自报的期望：

一、加入两份之后，「当前模型」那一格报出身份与名字（#2 与资产的名字）；产品今天真有的那条删除
   （撤销一次追加）把一份拿走之后，还留着的那一份读的还是它原来的号；重做把它原样带回来，还是那个号
   —— 号住在撤销记录里，不在"再算一遍"里。
二、结构视图的模型行与读数对同一份实例报同一个号：行上显示的是 #2 加名字，读数是 #2 与名字。
   窗口的模型列表今天不存在（窗口里点名模型的只有结构视图那一行），所以票面说的两处今天是同一处，
   共用同一个拼法（src/core/scene.h 的 model_identity_text / model_label_text）。
三、存盘再开，两份身份与存盘前一模一样：读数两侧对照，再对盘上那两段各自写下的 identity 数。
四、同一份 PMX 实例化两次拿到两个不同的号：三份实例读 #1 / #2 / #3，三份的名字一样（身份不是
   名字，也不是资产路径），盘上三段是三个不同的 identity 加同一条 reference。
五、身份不复用：撤掉一份再加一份，新拿到的是更大的号；再走一轮还是更大；盘上两段的号是这两个，被撤掉
   的那个号不在文件里任何一处。
六、反证：把新那一份读成被撤掉的号，第五条那条判据必红。

判不了什么：
- 0 份模型时"当前模型缺席"那一格是 04；本模块每一臂都至少留一份模型。
- 字面意义上的"删掉第一份"要 05 的删除算子：今天产品真的执行的删除只有"撤销一次追加"，它拿掉的
  只能是末尾那一份，所以第一条判的是"拿走一份之后，留下的身份不动"这个形状。
- 分配器只在一份会话的寿命里记得自己发过什么号；工程文件里只有活着的身份，所以"存盘再开之后
  刚才被撤掉的号也发不出去"这一条今天没有任何一处记得（04/05 若把游标写进工程，这一条要跟着改）。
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

from test_248_a_multi_model_project_survives_the_round_trip import model_segments  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402

import tmp_root  # noqa: E402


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


TMP = tmp_root.tmp_dir("t273-pool-identities")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
ADDED = os.path.join(FIXTURES, "append-chain.pmx")

#   调用者环境里带着的注入会让被测的那条路变成另一条；本模块判的是普通路径。
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE")

#   身份写出来的那一串：# 加一个正整数。形状本身就是票面说的 #3 那种形式。
IDENTITY = re.compile(r"^#([1-9]\d*)$")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def text_of(proc):
    return ((proc.stdout or "") + (proc.stderr or "")).strip()


def pmx_name(path):
    """资产自己写下的名字：PMX 头里那一段（四段文本的第一段，长度前缀 4 字节）。"""
    data = read_bytes(path)
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX file: the asset cannot name this module's two models"
                             % os.path.basename(path))
    encoding = data[9]
    at = 9 + data[8]
    length = int.from_bytes(data[at:at + 4], "little")
    raw = data[at + 4:at + 4 + length]
    return raw.decode("utf-16-le" if encoding == 0 else "utf-8", "replace")


def one_model_project(name):
    """产品自己存下的一份单模型工程：本模块每一臂都从"已经有一份模型"的会话开始。"""
    path = work(name + ".project.json")
    proc = run_cli("timeline_dump", "--output", work(name + ".dump.json"), "--model", MODEL,
                   "--profile", "none", "--scrub", "0", "--project-save", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s" % text_of(proc))
    return path


def identity_on_disk(segment):
    found = re.search(r'"identity": (\d+)', segment)
    if found is None:
        raise AssertionError('the model segment carries no "identity": %r' % (segment[:200],))
    return int(found.group(1))


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = run_operator(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


class PoolCase(unittest.TestCase):
    """产品面：一次无窗口会话，一条命令一次回答；读数只取产品自己的答案。"""

    def a_session(self, project):
        port = PortOnAHostWithNoWindow("t273-" + os.path.basename(project))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r"
                        % (os.path.basename(project), answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def add(self, port, model):
        answer = self.ask(port, "add_model", path=model)
        self.assertTrue(answer["ok"], "adding the model %s was refused: %r"
                        % (os.path.basename(model), answer.get("text")))
        return answer

    def undo(self, port):
        answer = self.ask(port, "undo")
        self.assertTrue(answer["ok"], "the undo was refused: %r" % (answer.get("text"),))
        return answer

    def redo(self, port):
        answer = self.ask(port, "redo")
        self.assertTrue(answer["ok"], "the redo was refused: %r" % (answer.get("text"),))
        return answer

    def save(self, port, name):
        path = work(name + ".project.json")
        answer = self.ask(port, "save_project", path=path)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return path

    def standing_on(self, port, index):
        """把当前模型挪到第 index 份：select_bone 的 model 参数是那一个入口，点名的是身份。"""
        identity = identity_at(port, index)
        answer = self.ask(port, "select_bone", index=0, model=identity)
        self.assertTrue(answer["ok"], "selecting bone 0 of the model %s was refused: %r"
                        % (identity, answer.get("text")))
        return answer

    def row_model(self, port):
        answer = self.ask(port, "row_model")
        self.assertTrue(answer["ok"], "the row model was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def the_identity(self, state, what):
        """读数里那一格，按 #号 的形状读出来（缺了它不是 0，是这一格不在）。"""
        text = state.get("model_identity")
        self.assertIsNotNone(text, "the state reading carries no model_identity cell (%s): the current model's"
                                   " identity has to be one of the cells the reading reports, in the form #3: %r"
                                   % (what, state))
        self.assertTrue(IDENTITY.match(str(text)),
                        "the state reading reports model_identity=%r (%s): an identity is written #3"
                        % (text, what))
        return str(text)

    def number(self, identity):
        found = IDENTITY.match(str(identity))
        self.assertIsNotNone(found, "the identity %r is not the form #3" % (identity,))
        return int(found.group(1))

    def the_identities_in_order(self, port, count):
        out = []
        for index in range(count):
            self.standing_on(port, index)
            out.append(self.the_identity(self.state(port), "model %d" % index))
        return out

    def the_pool_gave_a_new_number(self, fresh, removed):
        """票面最后一条：新的号不是被拿走的那一个，而且更大。"""
        self.assertNotEqual(fresh, removed,
                            "the pool handed out %r again: a number a removed model instance had is never handed"
                            " out a second time" % (removed,))
        self.assertGreater(self.number(fresh), self.number(removed),
                           "the model that was added after the removal reads %r and the removed one had %r: the"
                           " allocator is monotonic, so a new instance always gets a larger number"
                           % (fresh, removed))


class TheReadingNamesTheCurrentModelsIdentityTest(PoolCase):
    """一、加入两份：读数报身份与名字；拿走一份之后，留下的身份不变；重做回来还是那个号。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.names = [pmx_name(MODEL), pmx_name(ADDED)]
        if cls.names[0] == cls.names[1]:
            raise AssertionError("the two assets carry the same model name (%r): the name cell could not tell"
                                 " the two models apart" % (cls.names[0],))

    def test_the_reading_reports_the_identity_and_the_name_of_the_current_model(self):
        port = self.a_session(one_model_project("names"))
        first = self.state(port)
        self.assertEqual(first.get("instances"), 1,
                         "the one-model project reads %r model instance(s)" % (first.get("instances"),))
        self.assertEqual(self.the_identity(first, "the one model the project holds"), "#1",
                         "the first model a session holds does not carry the first identity: %r" % (first,))
        self.assertEqual(first.get("model_name"), self.names[0],
                         "the reading names %r as the current model, and the asset names itself %r"
                         % (first.get("model_name"), self.names[0]))

        self.add(port, ADDED)
        second = self.state(port)
        self.assertEqual(second.get("instances"), 2,
                         "after one append the reading reports %r model instance(s)" % (second.get("instances"),))
        self.assertEqual(second.get("model_index"), 1,
                         "after one append the current model reads %r, and the appended one is model 1"
                         % (second.get("model_index"),))
        added = self.the_identity(second, "the appended model")
        self.assertEqual(added, "#2",
                         "the appended model reads identity %r; it is the second instance the pool handed a"
                         " number to, so #2" % (added,))
        self.assertEqual(second.get("model_name"), self.names[1],
                         "the reading names %r as the current model, and the appended asset names itself %r"
                         % (second.get("model_name"), self.names[1]))

        #  产品今天真有的那条删除：撤销一次追加（拿掉的是新加的那一份）。
        self.undo(port)
        taken_out = self.state(port)
        self.assertEqual(taken_out.get("instances"), 1,
                         "after undoing the append the scene holds %r model instance(s)"
                         % (taken_out.get("instances"),))
        self.assertEqual(self.the_identity(taken_out, "the model that stayed"), "#1",
                         "taking one model out moved the remaining model's identity to %r: what is left keeps"
                         " the number it had" % (self.the_identity(taken_out, "the model that stayed"),))
        self.assertEqual(taken_out.get("model_name"), self.names[0],
                         "the model that stayed is %r and the reading names %r"
                         % (self.names[0], taken_out.get("model_name")))

        #  重做：撤销记录里带着那个号，回来的是同一份实例，不是池里新发的第二个号。
        self.redo(port)
        back = self.state(port)
        self.assertEqual(back.get("instances"), 2,
                         "after the redo the scene holds %r model instance(s)" % (back.get("instances"),))
        self.assertEqual(self.the_identity(back, "the model the redo put back"), added,
                         "undo and redo of an append re-allocated the identity: %r -> %r (the undo record carries"
                         " the number the pool handed out, so the same instance comes back)"
                         % (added, self.the_identity(back, "the model the redo put back")))


class TheStructureRowAndTheReadingAgreeTest(PoolCase):
    """二、结构视图的模型行与读数对同一份实例报同一个号，行上显示的是号加名字。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.names = [pmx_name(MODEL), pmx_name(ADDED)]

    def a_row_and_a_reading(self, port, index, what):
        self.standing_on(port, index)
        state = self.state(port)
        identity = self.the_identity(state, what)
        row = self.row_model(port)
        instances = state.get("instances") or 0
        self.assertEqual(row.get("roots"), ["camera:0"] + ["model:%d" % one for one in range(instances)],
                         "the row model's top-level rows are %r, and the scene holds the camera lane beside %d"
                         " model row(s)" % (row.get("roots"), instances))
        rows = [entry for entry in (row.get("rows") or []) if entry.get("identity") == "model:%d" % index]
        self.assertEqual(len(rows), 1, "the row model holds %d row(s) named model:%d" % (len(rows), index))
        shown = rows[0].get("name")
        self.assertTrue(str(shown).startswith(identity + " "),
                        "the model row of model %d displays %r, and the reading reports the identity %r: the row"
                        " shows the number the reading reports" % (index, shown, identity))
        return identity, state.get("model_name"), shown

    def test_the_model_row_shows_the_number_the_reading_reports(self):
        port = self.a_session(one_model_project("row"))
        self.add(port, ADDED)
        for index in (0, 1):
            name = self.names[index]
            identity, named, shown = self.a_row_and_a_reading(port, index, "model %d" % index)
            self.assertEqual(named, name, "model %d is the asset named %r, the reading says %r"
                             % (index, name, named))
            self.assertEqual(shown, "%s %s" % (identity, name),
                             "the model row displays %r; the identity and the name together are %r (the window"
                             " list and the row share one spelling, so this is what both show)"
                             % (shown, "%s %s" % (identity, name)))

    def test_the_second_model_reads_another_number_than_the_first(self):
        port = self.a_session(one_model_project("row-two"))
        self.add(port, ADDED)
        first, _name, _shown = self.a_row_and_a_reading(port, 0, "model 0")
        second, _name2, _shown2 = self.a_row_and_a_reading(port, 1, "model 1")
        self.assertNotEqual(first, second,
                            "the two instances read the same identity %r in the row model and in the reading"
                            % (first,))


class TheIdentitySurvivesTheRoundTripTest(PoolCase):
    """三、存盘再开，两份身份与存盘前相同。"""

    def test_the_two_identities_are_the_same_after_a_save_and_a_reopen(self):
        port = self.a_session(one_model_project("roundtrip"))
        self.add(port, ADDED)
        before = self.the_identities_in_order(port, 2)
        saved = self.save(port, "roundtrip")
        written = [identity_on_disk(segment) for segment in model_segments(saved)]
        self.assertEqual(written, [self.number(identity) for identity in before],
                         "the file the product saved writes the identities %r, and the readings before the save"
                         " were %r: one of the two is not the identity of a model" % (written, before))
        reopened = self.a_session(saved)
        after = self.the_identities_in_order(reopened, 2)
        self.assertEqual(after, before, "opening the saved document renumbered the models: %r -> %r"
                         % (before, after))


class TheSameAssetTwiceGetsTwoIdentitiesTest(PoolCase):
    """四、同一份 PMX 实例化两次，两份身份不同（不是名字，也不是资产路径）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.name = pmx_name(MODEL)

    def test_two_instances_of_one_pmx_carry_two_identities(self):
        port = self.a_session(one_model_project("twice"))
        self.add(port, MODEL)
        self.add(port, MODEL)
        identities = self.the_identities_in_order(port, 3)
        self.assertEqual(len(set(identities)), 3,
                         "three instances of the same PMX read %r: an identity derived from the asset (its path or"
                         " its name) collides here, an allocator does not" % (identities,))
        self.assertEqual(identities, ["#1", "#2", "#3"],
                         "three instances read %r; a pool that hands out one new number per instance reads"
                         " ['#1', '#2', '#3']" % (identities,))
        names = []
        for index in range(3):
            self.standing_on(port, index)
            names.append(self.state(port).get("model_name"))
        self.assertEqual(names, [self.name] * 3,
                         "the three instances do not read the one asset's name %r: %r" % (self.name, names))
        saved = self.save(port, "twice")
        segments = model_segments(saved)
        written = [identity_on_disk(segment) for segment in segments]
        self.assertEqual(written, [self.number(identity) for identity in identities],
                         "the three segments on disk write the identities %r, the readings were %r"
                         % (written, identities))
        self.assertEqual(len(set(json.loads(segment)["reference"] for segment in segments)), 1,
                         "the three instances do not name one reference: %r"
                         % ([json.loads(segment)["reference"] for segment in segments],))


class ADeletedNumberIsNotHandedOutAgainTest(PoolCase):
    """五、身份不复用：撤掉一份再加入一份，新的拿到更大的号；六、反证那一臂在最后。"""

    def test_a_new_model_never_takes_the_number_a_removed_one_had(self):
        port = self.a_session(one_model_project("no-reuse"))
        self.add(port, ADDED)
        removed = self.the_identity(self.state(port), "the appended model")
        self.undo(port)
        gone = self.state(port)
        self.assertEqual(gone.get("instances"), 1,
                         "after undoing the append the scene holds %r model instance(s)"
                         % (gone.get("instances"),))
        self.assertNotEqual(self.the_identity(gone, "the model that stayed"), removed,
                            "the model that stayed reads %r, the number the removed instance had: the identity is"
                            " not the position" % (removed,))
        self.add(port, ADDED)
        fresh = self.the_identity(self.state(port), "the model that was added after the removal")
        self.the_pool_gave_a_new_number(fresh, removed)
        self.undo(port)
        self.add(port, ADDED)
        again = self.the_identity(self.state(port), "the third model this session added")
        self.assertGreater(self.number(again), self.number(fresh),
                           "a second removal and a second append read %r after %r: the allocator only ever grows"
                           % (again, fresh))
        saved = self.save(port, "no-reuse")
        written = [identity_on_disk(segment) for segment in model_segments(saved)]
        self.assertEqual(written, [1, self.number(again)],
                         "the document writes the identities %r; the numbers this session handed out (and did not"
                         " take back) are 1 and %r - the removed one (%r) has to be in neither the scene nor the"
                         " file" % (written, self.number(again), self.number(removed)))

    def test_a_reused_number_is_caught(self):
        """反证：把新加入的那一份读成被撤掉的号，第五条那条判据必红。"""
        port = self.a_session(one_model_project("counter-arm"))
        self.add(port, ADDED)
        removed = self.the_identity(self.state(port), "the appended model")
        self.undo(port)
        self.add(port, ADDED)
        reading = self.state(port)
        fresh = self.the_identity(reading, "the model that was added after the removal")
        self.the_pool_gave_a_new_number(fresh, removed)
        reused = dict(reading)
        reused["model_identity"] = removed
        with self.assertRaises(AssertionError):
            self.the_pool_gave_a_new_number(self.the_identity(reused, "the doctored reading"), removed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
