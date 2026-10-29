#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 04：0 份模型的场景是一份工程。

七条判据各判一件产品事实，另加一条反证：

一、启动窗口之后读数立刻是"有会话、模型数 0"：has_session 为真、instances 为 0，
   当前模型那一格（model_index / model_identity）**缺席**——不是 0，也不是没有会话。
二、新建工程得到同一份空工程：先开一份模型（instances 1），new_project 之后 instances 回到 0，
   当前模型那一格同样缺席，而 has_session 仍为真。
三、存一份 0 模型工程：盘上那份文件里 scene.models 是空的；打开它成功，读数模型数 0。
四、0 模型工程打开再存回逐字节相同（今天的红锚：装载拒、存盘补一份）。
   "往返"由产品自己走两遍：窗口存下第一份，命令行装载它再存第二份，两份文件逐字节比。
五、0 份时求值不拒绝：一拍跑完（逐拍的 evaluations 在长），该拍的求值结果集为空（results = 0）。
   同一条的视口那一半：0 份时视口照出一帧——判的是产品自报的读数（appearance：upload_frame 有值、
   upload_batch_sha256 有值，而顶点与索引都是 0），不判像素（见"判不了什么"）。
六、0 份时时间轴末尾为 0；行模型与结构视图是同一份表：工程那一行是根（project:0），场景自己的镜头那一行
   （camera:0）挂在它下面，has_model 是假。
七、0 份时不再有"哪个模型的约束图"那种假绿：ik_graph 这一格是具名拒绝，不是 ok 加一个空身份。

反证：把"空就补一份"塞回存盘（$MMDM_PROJECT_PAD_AN_EMPTY_SCENE=1，产品里那一句就是今天那句），
往返这一条必红——盘上多出那一份模型，两份文件不再逐字节相同。

判不了什么：
- 像素不判：空场景要画的是"什么都没有"，而视口自己还画网格与坐标轴，"没有模型的像素"与
  "有模型但没画出来"在像素上分不开。这里判的是产品自报的那一帧读数（帧号、顶点数、索引数、批次摘要）。
- 空工程要不要给一句欢迎语、要不要有"另存为"的落点，不在本票。
- 物理与碰撞在 0 份时无意义（本模块只读 profile 与 substeps 两格，不判刚体数）。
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

import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from control_port_support import Port  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402

TMP = tmp_root.tmp_dir("t277-an-empty-scene")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PAD_SWITCH = "MMDM_PROJECT_PAD_AN_EMPTY_SCENE"
#   调用者环境里带着的注入会让被测的那条路变成另一条；本模块判的是普通路径。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", PAD_SWITCH,
              "MMDM_WINDOW_NO_FRAME_CACHE")
CURRENT_MODEL_CELLS = ("model_index", "model_identity")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, **kw):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(kw.get("env") or {})
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def timeline_dump(name, *argv, **kw):
    report = work(name + ".json")
    proc = run_cli("timeline_dump", "--output", report, *argv, env=kw.get("env"))
    data = None
    if os.path.isfile(report):
        private = dict(os.environ)
        for one in INJECTIONS:
            private.pop(one, None)
        with open(report, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, report


def model_segments(path):
    """scene.models 数组里每一个模型对象的字节切片（按花括号深度切，字符串里的括号不算）。"""
    text = read_bytes(path).decode("utf-8")
    marker = '"models": ['
    at = text.find(marker)
    if at < 0:
        raise AssertionError("the project file %s has no scene.models array" % path)
    out = []
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for pos in range(at + len(marker), len(text)):
        ch = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = pos
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(text[start:pos + 1])
        elif ch == "]" and depth == 0:
            break
    return out


def round_trip_problems(label, first, second, opened, second_opened):
    """两份工程文件逐字节比：往返这一条的判据只有这一处。"""
    problems = []
    for path, opened_flag, which in ((first, opened, "the first save"), (second, second_opened, "the second save")):
        if not opened_flag or not os.path.isfile(path):
            problems.append("%s: %s (%s) is not there as a product the product can open"
                            % (label, which, path))
    if problems:
        return problems
    left = read_bytes(first)
    right = read_bytes(second)
    if left != right:
        problems.append("%s: opening and saving a 0-model project is not a fixed point: %d -> %d bytes"
                        " (the first file holds %d model object(s), the second %d)"
                        % (label, len(left), len(right), len(model_segments(first)), len(model_segments(second))))
    for path, which in ((first, "the first"), (second, "the second")):
        models = model_segments(path)
        if models:
            problems.append("%s: %s file the product wrote holds %d model object(s) for a scene with 0 models:"
                            " %r" % (label, which, len(models), models[0][:200]))
    return problems


class AnEmptySceneIsAProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t277-empty")
        cls.startup = cls.ask(cls, "state")["data"]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.port.close()
        except Exception:
            pass

    def ask(self, operator, params=None):
        request = {"op": "run_operator", "operator": operator, "context": "invoke"}
        if params is not None:
            request["params"] = params
        answer = self.port.ask_json(request)
        print("[T277] %-18s ok=%s refused=%s data=%s"
              % (operator, answer.get("ok"), answer.get("refused"),
                 json.dumps(answer.get("data") or {}, sort_keys=True)[:600]))
        return answer

    def cells(self, answer):
        data = answer.get("data")
        if not isinstance(data, dict):
            raise AssertionError("the answer carries no data block at all: %s" % json.dumps(answer, sort_keys=True)[:800])
        return data

    def state_now(self):
        return self.cells(self.ask("state"))

    def assert_empty_project(self, cells, label):
        self.assertTrue(cells.get("has_session") is True,
                        "%s: there is no session (has_session=%r) where a 0-model project should be: %r"
                        % (label, cells.get("has_session"), cells))
        self.assertEqual(cells.get("instances"), 0,
                         "%s: the session reports %r model instance(s) where it should hold none: %r"
                         % (label, cells.get("instances"), cells))
        for cell in CURRENT_MODEL_CELLS:
            self.assertNotIn(cell, cells,
                             "%s: the current-model cell %r is there (%r) in a session that holds no model:"
                             " it has to be ABSENT, not a 0 that stands for nothing: %r"
                             % (label, cell, cells.get(cell), cells))
        self.assertEqual(cells.get("has_model"), False,
                         "%s: has_model is %r in a session that holds no model: %r"
                         % (label, cells.get("has_model"), cells))
        self.assertEqual(cells.get("end_frame"), 0,
                         "%s: the timeline end is %r where a scene with no key has 0: %r"
                         % (label, cells.get("end_frame"), cells))

    def save_the_empty_project(self, label, port):
        path = work(label + ".project.json")
        answer = port.ask_json({"op": "run_operator", "operator": "save_project", "context": "invoke",
                                "params": {"path": path}})
        print("[T277] save_project %-22s ok=%s refused=%s path=%s"
              % (label, answer.get("ok"), answer.get("refused"), path))
        return path, answer

    def test_1_the_window_starts_on_a_session_that_holds_no_model(self):
        cells = self.startup
        self.assert_empty_project(cells, "the startup window")
        # 与"还没有会话"分开：没有会话时 has_session 是假，而这里是真。同一份读数里 two cells 一起判。
        self.assertNotIn("model_reference", cells,
                         "the startup empty project answers a model reference %r: the cell names the current"
                         " model's file and has to be absent here: %r" % (cells.get("model_reference"), cells))

    def test_2_the_new_project_row_opens_the_same_empty_project(self):
        for operator, params in door(MODEL):
            opened = self.ask(operator, params)
            self.assertTrue(opened.get("ok"), "the door's %s call cannot run: %s"
                            % (operator, json.dumps(opened, sort_keys=True)[:800]))
        before = self.state_now()
        self.assertEqual(before.get("instances"), 1,
                         "the premise is not there: the session holds %r model instance(s) after opening one model"
                         % (before.get("instances"),))
        self.assertIn("model_index", before, "the premise is not there: a session with one model has no"
                                            " current-model cell: %r" % (before,))
        made = self.ask("new_project")
        self.assertTrue(made.get("ok"), "new project was refused: %s" % json.dumps(made, sort_keys=True)[:800])
        self.assert_empty_project(self.state_now(), "new project")

    def test_3_a_zero_model_project_is_written_empty_and_opens(self):
        self.ask("new_project")
        path, answer = self.save_the_empty_project("empty", self.port)
        self.assertTrue(answer.get("ok"), "saving a 0-model project was refused: %s"
                        % json.dumps(answer, sort_keys=True)[:800])
        self.assertTrue(os.path.isfile(path), "the save reports ok yet wrote nothing to %s" % path)
        models = model_segments(path)
        self.assertEqual(models, [],
                         "the file the product wrote for a scene with 0 models holds %d model object(s): %r"
                         % (len(models), models[:1]))
        document = read_json(path)
        self.assertEqual(document["scene"]["models"], [],
                         "scene.models in the written file is %r, not an empty array"
                         % (document["scene"]["models"],))
        reopened = self.ask("open_project", {"path": path})
        self.assertTrue(reopened.get("ok"), "a project whose scene.models is empty cannot be opened: %s"
                        % json.dumps(reopened, sort_keys=True)[:1200])
        cells = self.state_now()
        self.assertEqual(cells.get("instances"), 0,
                         "the reopened 0-model project reports %r model instance(s): %r"
                         % (cells.get("instances"), cells))
        self.assertEqual(cells.get("has_session"), True, "%r" % (cells,))
        for cell in CURRENT_MODEL_CELLS:
            self.assertNotIn(cell, cells,
                             "the reopened 0-model project answers %r=%r: the cell has to be absent: %r"
                             % (cell, cells.get(cell), cells))

    def test_4_a_zero_model_project_round_trips_byte_for_byte(self):
        self.ask("new_project")
        first, answer = self.save_the_empty_project("round-trip-first", self.port)
        self.assertTrue(answer.get("ok"), "the first save of the empty project was refused: %s"
                        % json.dumps(answer, sort_keys=True)[:800])
        second = work("round-trip-second.project.json")
        proc, data, _ = timeline_dump("round-trip-second", "--project-load", first, "--scrub", "0",
                                      "--project-save", second)
        opened = proc.returncode == 0 and data is not None and data.get("ok") is True
        print("[T277] round trip: the command line opened the 0-model project: rc=%r ok=%r instances=%r;"
              " the second file %s" % (proc.returncode, (data or {}).get("ok"), (data or {}).get("instances"),
                                       "exists" if os.path.isfile(second) else "is missing"))
        self.assertTrue(opened, "opening the 0-model project %s failed, so it cannot be saved back: \n %s"
                        % (first, text_of(proc)))
        problems = round_trip_problems("the 0-model round trip", first, second, True, os.path.isfile(second))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_5_one_beat_evaluates_with_an_empty_result_set_and_the_viewport_shows_a_frame(self):
        first = work("eval-empty.project.json")
        self.ask("new_project")
        saved, answer = self.save_the_empty_project("eval-empty", self.port)
        self.assertTrue(answer.get("ok"), "the empty project cannot be saved: %s"
                        % json.dumps(answer, sort_keys=True)[:800])
        os.replace(saved, first)
        proc, data, _ = timeline_dump("eval-empty", "--project-load", first, "--scrub", "0", "--play", "0-0")
        self.assertEqual(proc.returncode, 0, "a scrub on a 0-model project is refused: \n %s" % text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        self.assertTrue(data.get("ok"), "the scrub on the empty scene did not come out ok: %r" % (data.get("error"),))
        self.assertEqual(data.get("instances"), 0, "%r" % (data.get("instances"),))
        samples = data.get("requests") or []
        self.assertEqual(len(samples), 2,
                         "the scrub and the one beat of play did not both run on the empty scene's one frame: %r"
                         % (samples,))
        for sample in samples:
            self.assertGreaterEqual(sample.get("evaluations") or 0, 1,
                                    "frame %r never evaluated (evaluations=%r): refusing to evaluate is what an"
                                    " empty session must not do: %r" % (sample.get("frame"),
                                                                        sample.get("evaluations"), sample))
            self.assertEqual(sample.get("results"), 0,
                             "frame %r evaluated to %r result(s) with no model in the scene: the result set of a"
                             " beat with no model is EMPTY: %r"
                             % (sample.get("frame"), sample.get("results"), sample))
            self.assertIn("bones:0", str(sample.get("frame_identity")),
                          "frame %r did not come out with an empty skeleton: %r" % (sample.get("frame"),
                                                                                    sample.get("frame_identity")))
        self.assertEqual([sample.get("frame") for sample in samples], [0, 0],
                         "the empty scene's timeline has exactly one frame (end 0): %r"
                         % ([sample.get("frame") for sample in samples],))
        shown = self.ask("appearance")
        self.assertTrue(shown.get("ok"), "naming the appearance of an empty scene was refused: %s"
                        % json.dumps(shown, sort_keys=True)[:800])
        cells = self.cells(shown)
        self.assertEqual(cells.get("upload_vertices"), 0,
                         "the empty scene handed the viewport %r vertex/vertices: %r"
                         % (cells.get("upload_vertices"), cells))
        self.assertEqual(cells.get("upload_indices"), 0,
                         "the empty scene handed the viewport %r index/indices: %r"
                         % (cells.get("upload_indices"), cells))
        frame = cells.get("upload_frame")
        self.assertIsInstance(frame, int,
                              "the empty scene produced no frame at all (upload_frame=%r): a frame is still a frame"
                              " even when nothing is in it: %r" % (frame, cells))
        self.assertGreaterEqual(frame, 0, "upload_frame=%r is not a frame: %r" % (frame, cells))
        self.assertRegex(str(cells.get("upload_batch_sha256") or ""), "^[0-9a-f]{64}$",
                         "the empty frame's batch has no content digest (%r), so 'a frame was produced' is not"
                         " said by the product: %r" % (cells.get("upload_batch_sha256"), cells))

    def test_6_the_timeline_ends_at_zero_and_the_structure_view_holds_the_project_row(self):
        self.ask("new_project")
        cells = self.state_now()
        self.assertEqual(cells.get("end_frame"), 0,
                         "the timeline end of an empty scene is %r, not 0: %r" % (cells.get("end_frame"), cells))
        rows = self.cells(self.ask("row_model"))
        self.assertEqual(rows.get("rows_total"), 2,
                         "the row model of an empty scene holds %r row(s): the project root and the scene's camera"
                         " lane are the two a model does not own: %r" % (rows.get("rows_total"), rows))
        self.assertFalse(rows.get("has_model"), "the row model says it has a model (%r): %r"
                         % (rows.get("has_model"), rows))
        project_rows = [row for row in rows.get("rows") or [] if row.get("kind") == "project"]
        self.assertEqual(len(project_rows), 1,
                         "the row model's root is not the project row: %r" % (rows.get("rows"),))
        self.assertEqual([row.get("identity") for row in rows.get("rows") or ()],
                         ["project:0", "camera:0"],
                         "the row model of an empty scene is %r, not the project root plus the camera lane: %r"
                         % ([row.get("identity") for row in rows.get("rows") or ()], rows))
        view = self.cells(self.ask("structure_view"))
        self.assertEqual(view.get("rows"), 2,
                         "the structure view holds %r row(s) for an empty scene: the project root and the camera"
                         " lane: %r" % (view.get("rows"), view))
        self.assertEqual(view.get("identities"), ["project:0", "camera:0"],
                         "the structure view's rows are %r, not the project root plus the camera lane: %r"
                         % (view.get("identities"), view))
        self.assertTrue(view.get("identities_match_the_row_model"),
                        "the widget and the row model disagree about the empty scene's rows: %r" % (view,))

    def test_7_the_constraint_graph_cell_is_absent_not_an_empty_identity(self):
        self.ask("new_project")
        answer = self.ask("ik_graph")
        self.assertFalse(answer.get("ok"),
                         "the constraint graph reading is ok in a session with no model: that is the false green"
                         " this arm is about (ok plus a model index nobody has): %s"
                         % json.dumps(answer, sort_keys=True)[:1200])
        self.assertTrue(answer.get("refused"), "the constraint graph reading is neither ok nor a refusal: %s"
                        % json.dumps(answer, sort_keys=True)[:1200])
        #   "缺席"是这两处：拒绝的答案里没有图的那几格，状态那一份里也没有（不是报一个空身份当答案）。
        for where, cells in (("the refusal's own block", answer.get("data") or {}),
                             ("the state reading", answer.get("state") or {})):
            found = sorted(name for name in cells if name.startswith("ik_graph_"))
            self.assertEqual(found, [],
                             "%s carries the constraint-graph cells %r in a session that holds no model: the cell"
                             " has to be ABSENT: %s" % (where, found, json.dumps(answer, sort_keys=True)[:1200]))

    def test_8_putting_the_pad_back_makes_the_round_trip_red(self):
        #   这一跑把"空就补一份"塞回存盘：产品里那一句就是今天的那句（$MMDM_PROJECT_PAD_AN_EMPTY_SCENE=1）。
        padded = Port(label="t277-padded", env={PAD_SWITCH: "1"})
        try:
            made = padded.ask_json({"op": "run_operator", "operator": "new_project", "context": "invoke"})
            self.assertTrue(made.get("ok"), "new project was refused in the padded run: %s"
                            % json.dumps(made, sort_keys=True)[:800])
            path, answer = self.save_the_empty_project("padded", padded)
        finally:
            try:
                padded.close()
            except Exception:
                pass
        self.assertTrue(os.path.isfile(path), "the padded run wrote no project file at %s" % path)
        models = model_segments(path)
        self.assertEqual(len(models), 1,
                         "with the pad put back the file should hold the invented model, and it holds %d:"
                         " the counter-arm cannot tell the two apart" % len(models))
        self.ask("new_project")
        honest, answer = self.save_the_empty_project("counter-arm-honest", self.port)
        self.assertTrue(answer.get("ok"), "the honest save of the empty project was refused: %s"
                        % json.dumps(answer, sort_keys=True)[:800])
        problems = round_trip_problems("the counter-arm", honest, path, True, True)
        self.assertTrue(problems, "the pad produces a different file and the round-trip criterion is still green:"
                                  " it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("model object", joined,
                      "the round-trip criterion went red without naming the invented model: %r" % (problems,))


if __name__ == "__main__":
    unittest.main()
