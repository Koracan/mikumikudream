#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：往场景里再放一个模型。

判的是一条会话语义的动作：把一份 PMX 追加进场景、它成为新的当前模型。

票 09 退场一条：「替换当前模型那个入口行为不变」—— 那个入口（open_model）已经不存在，它判的事实
（按一次会把整个场景换成一份）没有对应的产品面了。删的理由：判一条已经不存在的入口，产品换一种同样
正确的写法（把"导入模型"写成追加）时它只会红。重新立的条件：产品重新出现一个"清场并装载"的入口，
且它自报这次装载落在了哪一份、清掉了几份。缺的覆盖：本模块只判追加，不判"清场"那一侧；
"导入是追加"这一条由本模块的一、二、三、五与 test_281 判。

五组读数，期望值都来自资产或产品自己写下的字节：
一、在一个已有一个模型的会话上追加第二个：state 报 instances=2 且 model_index 落在新的那一个上
   （它的 reference 与名字是那一份资产的）。
二、追加完立刻存盘再打开：scene.models 两段都在，第二段的 reference 指向那份资产；产品再存回一次，
   两段与整份文档逐字节相同（比的是产品自己的两次输出）。
三、追加的那一个的下标与 reference 都能被读数点名（select_bone --model 的答案与 state 的两格）。
四、（票 09 退场：原来这里判"再来一次 open_model 之后场景里只有它一个"。那个入口已不存在，
   见文件头。）
五、追加一个读不进来的文件：具名拒绝，场景仍旧只有一个模型、撤销栈没动、一个字节没写（前后两次
   存盘的字节相同）；追加是一次可撤销的事务：撤销一次回到只有第一个模型的场景（存盘字节与追加前相同）。

判不了什么：
- 删除与重排不在这一批：身份仍是下标，只在「只追加」时成立。本模块判的是「没有重排」（追加前后
  第一段的 reference 没变、第二段是新的那一份）。
- 追加的模型长什么样（像素、上传、物理刚体进同一个世界）不在本模块：装配与物理那一族看着它；
  本模块只判会话自报的模型数与当前模型，以及盘上的字节。
- 两个不同文件读成同一份 reference 的那种工程：reference 分不开，只有 model_index 可分——本模块
  用的是 collision-pair.pmx / collision-pair.b.pmx 这一对不同资产与不同名字。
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

from test_248_a_multi_model_project_survives_the_round_trip import model_segments  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from door_support import door  # noqa: E402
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


TMP = tmp_root.tmp_dir("t258-one-more-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")
MISSING = os.path.join(FIXTURES, "missing-%s.pmx")
FRAME = 0

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)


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


def gizmo_report(name, model):
    report = work(name + ".gizmo.json")
    proc = run_cli("gizmo_dump", "--model", model, "--frame", str(FRAME), "--profile", "none",
                   "--output", report, "--op", "pick:640,400")
    if proc.returncode != 0 or not os.path.isfile(report):
        raise AssertionError("the model-name reading this module's setup needs cannot be produced:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        return json.load(handle)


def same_file(reference, asset):
    return os.path.normcase(os.path.realpath(reference)) == os.path.normcase(os.path.realpath(asset))


def resolved_against(project, reference):
    """工程文件里的 reference 是相对它的：按工程文件所在的目录解析，再与那份资产比。"""
    if os.path.isabs(reference):
        return reference
    return os.path.join(os.path.dirname(project), reference)


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = run_operator(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


class TheSceneTakesOneMoreModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.names = [gizmo_report("name-a", PAIR)["model_name"], gizmo_report("name-b", PAIR_B)["model_name"]]
        if cls.names[0] == cls.names[1]:
            raise AssertionError("the two assets carry the same model name (%r): the name cell cannot tell the two "
                                 "models apart" % (cls.names[0],))

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 ------------------------------------------

    def a_session(self, model=PAIR):
        port = PortOnAHostWithNoWindow("t258-" + os.path.basename(model))
        port.__enter__()
        self.addCleanup(port.close)
        for name, params in door(model):
            answer = self.ask(port, name, **params)
            self.assertTrue(answer["ok"], "the door's %s call for %s was refused: %r"
                            % (name, model, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def add(self, port, model):
        answer = self.ask(port, "add_model", path=model)
        self.assertTrue(answer["ok"], "adding the model %s was refused: %r" % (model, answer.get("text")))
        return answer

    def save(self, port, name):
        path = work(name + ".project.json")
        answer = self.ask(port, "save_project", path=path)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return path

    def the_reading_names_the_model(self, state, index, reference, name, instances):
        self.assertEqual(state.get("instances"), instances,
                         "the state reading reports instances=%r, and the scene holds %d model instance(s)"
                         % (state.get("instances"), instances))
        self.assertEqual(state.get("model_index"), index,
                         "the state reading reports model_index=%r, and the current model is %d"
                         % (state.get("model_index"), index))
        self.assertEqual(state.get("model_reference"), reference,
                         "the state reading reports model_reference=%r, and model %d's reference is %r"
                         % (state.get("model_reference"), index, reference))
        self.assertEqual(state.get("model_name"), name,
                         "the state reading reports model_name=%r, and model %d is the asset named %r"
                         % (state.get("model_name"), index, name))

    def the_two_segments_are(self, path, first, second):
        segments = model_segments(path)
        self.assertEqual(len(segments), 2,
                         "the file %s holds %d model object(s), and the scene holds 2"
                         % (os.path.basename(path), len(segments)))
        for index, asset in ((0, first), (1, second)):
            reference = json.loads(segments[index])["reference"]
            self.assertTrue(same_file(resolved_against(path, reference), asset),
                            "model %d's reference in %s resolves to %r, and that model is %r"
                            % (index, os.path.basename(path), resolved_against(path, reference), asset))
        return segments

    # ---- 一、追加之后：模型数 2，当前模型是新的那一个 ------------------------------------------

    def test_adding_a_model_makes_it_the_second_one_and_the_current_one(self):
        port = self.a_session()
        before = self.state(port)
        self.the_reading_names_the_model(before, 0, PAIR, self.names[0], 1)
        self.add(port, PAIR_B)
        after = self.state(port)
        self.the_reading_names_the_model(after, 1, PAIR_B, self.names[1], 2)

    # ---- 二、追加完立刻存盘再打开：两个模型都在，逐字节相同 ------------------------------------

    def test_the_added_scene_survives_a_save_and_a_reopen_byte_for_byte(self):
        port = self.a_session()
        self.add(port, PAIR_B)
        saved = self.save(port, "added")
        segments = self.the_two_segments_are(saved, PAIR, PAIR_B)
        self.assertFalse(os.path.isabs(json.loads(segments[1])["reference"]),
                         "the added model's reference was written as an absolute path: %r"
                         % (json.loads(segments[1])["reference"],))

        resaved = work("added-resaved.project.json")
        reopened_path = work("added-reopen.json")
        proc = run_cli("timeline_dump", "--output", reopened_path, "--project-load", saved, "--scrub", str(FRAME),
                       "--project-save", resaved)
        self.assertEqual(proc.returncode, 0, "the project the product just saved cannot be opened again:\n%s"
                         % proc.stdout)
        with open(reopened_path, encoding="utf-8") as handle:
            reopened = json.load(handle)
        self.assertEqual(reopened.get("instances"), 2,
                         "reopening the saved project reads %r model instance(s), and it holds 2"
                         % (reopened.get("instances"),))
        self.assertEqual(model_segments(resaved), segments,
                         "opening and saving the document the product wrote is not a fixed point:\n before %r\n"
                         "  after %r" % ([segment[:300] for segment in segments],
                                        [segment[:300] for segment in model_segments(resaved)]))
        self.assertEqual(read_bytes(resaved), read_bytes(saved),
                         "the two saves are not the same bytes: %d -> %d bytes"
                         % (len(read_bytes(saved)), len(read_bytes(resaved))))

    # ---- 三、追加的那一个的下标与 reference 都能被点名 ----------------------------------------

    def test_the_added_models_index_and_reference_are_named(self):
        port = self.a_session()
        answer = self.add(port, PAIR_B)
        self.assertIn("model 1", answer["text"],
                      "the answer to the append does not name the index it landed on: %r" % (answer["text"],))
        self.assertIn("collision-pair.b.pmx", answer["text"],
                      "the answer to the append does not name the model it added: %r" % (answer["text"],))
        self.assertNotIn("collision-pair.vmd", answer["text"])
        landed = self.state(port)
        self.assertTrue(same_file(landed.get("model_reference"), PAIR_B),
                        "the state reading names %r as the current model's reference, and the appended file is %r"
                        % (landed.get("model_reference"), PAIR_B))
        select = self.ask(port, "select_bone", index=0, model=identity_at(port, 1))
        self.assertTrue(select["ok"], "selecting a bone of the added model was refused: %r"
                        % (select.get("text"),))
        self.assertIn("model 1", select["text"], "the select answer does not name the added model: %r"
                      % (select["text"],))
        self.assertIn("collision-pair.b.pmx", select["text"],
                      "the select answer does not name the added model's reference: %r" % (select["text"],))
        first = self.ask(port, "select_bone", index=0, model=identity_at(port, 0))
        self.assertTrue(first["ok"], "the model that was there before is not addressable any more: %r"
                        % (first.get("text"),))
        self.assertIn("collision-pair.pmx", first["text"],
                      "the first model's reference is not the one the session started from: %r" % (first["text"],))

    # ---- 五、读不进来的文件：具名拒绝，场景不动，一个字节没写 ----------------------------------

    def test_a_file_that_cannot_be_read_is_refused_by_name_and_writes_nothing(self):
        missing = MISSING % "added"
        self.assertFalse(os.path.isfile(missing), "the premise of this case needs a file that is not there: %r"
                         % (missing,))
        port = self.a_session()
        # 存盘会把工程路径记进会话，所以先存一次：两次读数之间只差这一条被拒的调用。
        refused_path = self.save(port, "refused-before")
        before = self.state(port)
        answer = self.ask(port, "add_model", path=missing)
        self.assertFalse(answer["ok"], "a model file that cannot be read was accepted: %r" % (answer.get("text"),))
        self.assertIn("missing-added.pmx", answer["text"],
                      "the refusal does not name the file it could not read: %r" % (answer["text"],))
        self.assertFalse(os.path.isfile(missing), "the refused append wrote %r" % (missing,))
        after = self.state(port)
        # 一次被拒的调用照旧落一行账（每一条动作恰好一行），其余每一格都不许动。
        self.assertEqual(dict((name, value) for name, value in after.items() if name != "account_lines"),
                         dict((name, value) for name, value in before.items() if name != "account_lines"),
                         "a refused append changed the session's own reading: %r -> %r" % (before, after))
        refused_after = self.save(port, "refused-after")
        self.assertEqual(read_bytes(refused_after), read_bytes(refused_path),
                         "a refused append left something behind in the session: the two documents differ")
        self.assertEqual(len(model_segments(refused_after)), 1,
                         "after a refused append the scene holds %d model instance(s)"
                         % len(model_segments(refused_after)))

    def test_the_append_is_one_undoable_transaction(self):
        port = self.a_session()
        before = self.state(port)
        baseline = self.save(port, "undo-baseline")
        self.add(port, PAIR_B)
        added = self.state(port)
        self.assertEqual(added["undo_depth"], before["undo_depth"] + 1,
                         "one append has to land exactly one undo entry: %r -> %r" % (before, added))
        two = self.save(port, "undo-two")
        self.assertEqual(len(model_segments(two)), 2, "the append did not reach the document")
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo of the append was refused: %r" % (undo.get("text"),))
        undone = self.state(port)
        self.the_reading_names_the_model(undone, 0, PAIR, self.names[0], 1)
        self.assertEqual(undone["undo_cursor"], before["undo_cursor"],
                         "undoing the append did not walk the cursor back to where it started: %r -> %r"
                         % (before, undone))
        self.assertEqual(undone["undo_depth"], before["undo_depth"] + 1,
                         "the undo of the append dropped its own entry from the stack: %r -> %r"
                         % (before, undone))
        back = self.save(port, "undo-back")
        self.assertEqual(read_bytes(back), read_bytes(baseline),
                         "after one append and one undo the document is not the one before the append:\n"
                         " before %r\n  after %r" % (read_bytes(baseline)[:400], read_bytes(back)[:400]))

    # ---- 反证：判据自己能被改坏的读数判红 ----------------------------------------------------

    def test_a_doctored_reading_is_caught(self):
        port = self.a_session()
        self.add(port, PAIR_B)
        state = self.state(port)
        self.the_reading_names_the_model(state, 1, PAIR_B, self.names[1], 2)
        one_model = dict(state)
        one_model["instances"] = 1
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(one_model, 1, PAIR_B, self.names[1], 2)
        not_current = dict(state)
        not_current["model_index"] = 0
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(not_current, 1, PAIR_B, self.names[1], 2)
        wrong_reference = dict(state)
        wrong_reference["model_reference"] = PAIR
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(wrong_reference, 1, PAIR_B, self.names[1], 2)
        wrong_name = dict(state)
        wrong_name["model_name"] = self.names[0]
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(wrong_name, 1, PAIR_B, self.names[1], 2)

        saved = self.save(port, "doctored")
        segments = model_segments(saved)
        with self.assertRaises(AssertionError):
            self.the_two_segments_are(saved, PAIR, PAIR)


if __name__ == "__main__":
    unittest.main()
