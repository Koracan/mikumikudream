#!/usr/bin/env python3
"""跑起来才有读数的那一族：驱动一台不带窗口的进程（命令行程序、后台宿主，或判据自己造的一台假端口），读数落在它们的答案与产物上。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_111_one_world_machinery_two_policies.py: TheContinueOnTheSameFrameEntry
  * tests/test_134_the_port_declares_what_this_host_serves.py: TheWindowlessHostServesTheSharedHalfOnly
  * tests/test_135_the_windowless_host_edits.py: TheWholeChain
  * tests/test_28_gui_screenshot.py: GuiScreenshotTask
  * tests/test_77_world_advance.py: TheWorldIsRebuiltByItsInputsNotByTheFrameNumber, TheWorldProvesHowFarTheFrameAdvanced
  * tests/test_92_control_port.py: TheClientKeepsTheConnectionOpenUntilTheAnswer
  * tests/test_99_mcp_kill.py: TheKillVerbIsOneCommandOnTheWire
"""
import os
import sys
import json
import shutil
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root
import test_123_session_state_shape as shape

TMP = tmp_root.tmp_dir("test_141_a_run_keeps_no_window")
#: 包装程序那一族要的那棵"包形状的树"：**本模块**自己那一棵（test_99 那一棵归它自己）。
#: 两个模块在 -j8 下并发跑，所以根由这边给、树由这边建：谁也不删对方的 scratch，
#: 也不假设"反正别人替我建好了"。
PACKAGE = os.path.join(TMP, "package")

from test_111_one_world_machinery_two_policies import (
    CONTINUE_FRAMES,
    CONTINUE_K,
    CONTINUE_RESET_ENV,
    CONTINUE_SUBSTEPS,
    continue_probe,
)
from test_134_the_port_declares_what_this_host_serves import (
    INTERFACE_BLOCKS,
    SERVES_CELL,
    SHARED_OPS,
    a_running_host,
    ordinary_leaves_the_blocks_out_problems,
    run_mmdm,
    served_problems,
)
from test_135_the_windowless_host_edits import (
    CAPABILITY_ROWS,
    EXPORT,
    MODEL,
    MOTION,
    WindowlessHost,
    account_lines_of,
    as_int,
    data_of,
    fold,
    params_for,
    ran,
    sha256_file,
    state_of,
)
from test_28_gui_screenshot import (DEFAULT_HEIGHT, DEFAULT_WIDTH, _p, _rm, png_ihdr, run_task, text_of)
from test_77_world_advance import (
    INJECT_INDEX,
    INPUT_CHANGE_MODES,
    PROBE_FRAMES,
    PROBE_SUBSTEPS,
    SEAM_FRAMES,
    SEAM_SUBSTEPS,
    frame_rows,
    probe_run,
    seam_probe,
)
from test_92_control_port import (
    LateAnsweringPort,
    Port,
    client_shape_problems,
    exchange,
    recording_the_clients_socket,
)
from test_99_mcp_kill import (
    NUL,
    Said,
    StubPort,
    VICTIM,
    as_text,
    fixed_answer,
    parse_json,
    request_bytes,
    transparency_problems,
    victim_problems,
    write_port_file,
)
from test_99_mcp_kill import stage_package as _stage_package_in
from test_99_mcp_kill import wrapper_call as _wrapper_call_in


def stage_package():
    """本模块自己那棵包形状的树（根是这一份的 TMP）。"""
    return _stage_package_in(TMP)


def wrapper_call(argv, data, stdin=None):
    """跑一次包装程序：树在本模块的 scratch 里，缺了就先建（不靠别的模块的 setUpModule）。"""
    if not os.path.isfile(os.path.join(PACKAGE, "mcp", "mmdm-mcp.py")):
        stage_package()
    return _wrapper_call_in(argv, data, stdin, root=TMP)


class TheContinueOnTheSameFrameEntryTest(unittest.TestCase):
    """判据 ：「在同一帧上再走 k 个子步」那一条口不重置世界。

    这是实时那条路真正需要的东西：它对"再要一次同一帧"的答案是接着走，而不是把世界扔掉重建。
    三条见证：世界帧号那一格不动、世界的步数恰好 +k、世界没有报回溯。
    反证把这一口退化成"重置 + 重放"：步数会多出整整一段预滚，且世界报出回溯 => 红。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.data = continue_probe()
        assert cls.proc.returncode == 0 and cls.data is not None, text_of(cls.proc)
        cls.reset_proc, cls.reset = continue_probe({CONTINUE_RESET_ENV: "1"})
        assert cls.reset_proc.returncode == 0 and cls.reset is not None, text_of(cls.reset_proc)
        run = cls.data["run"]
        print("[T111] continue on the same frame: k=%s world_frame=%s steps_delta=%s stepper_steps=%s"
              % (run["continue_substeps"], run["continue_world_frame"], run["continue_steps_delta"],
                 run["stepper_steps"]))
        print("[T111] the reset counter-proof: world_frame=%s steps_delta=%s"
              % (cls.reset["run"]["continue_world_frame"], cls.reset["run"]["continue_steps_delta"]))

    def test_the_same_frame_continues_without_moving_the_world_frame(self):
        run = self.data["run"]
        self.assertEqual(run["continue_substeps"], CONTINUE_K, run)
        self.assertEqual(run["continue_world_frame"], CONTINUE_FRAMES - 1,
                         "the continue entry moved the world to another frame: %r" % run)
        self.assertEqual(run["steps"], CONTINUE_FRAMES * CONTINUE_SUBSTEPS,
                         "the driver accounting moved: %r" % run)

    def test_the_world_takes_exactly_k_more_substeps_and_reports_no_rewind(self):
        run = self.data["run"]
        self.assertEqual(run["continue_steps_delta"], CONTINUE_K,
                         "the world did not take exactly k more substeps (a reset re-runs the pre-roll, so "
                         "the delta is not k): %r" % run)
        self.assertEqual(run["stepper_steps"],
                         run["preroll_steps"] + CONTINUE_FRAMES * CONTINUE_SUBSTEPS + CONTINUE_K, run)
        self.assertFalse(any("world_rewound" in line and "=1" in line
                             for line in self.proc.stdout.splitlines()),
                         "the continue entry reported a rewind: %s" % self.proc.stdout)

    def test_the_reset_counter_proof_is_red_on_the_same_readings(self):
        """反证：把这一口换成"重置 + 重放"，上面两条读数都必须变。"""
        run = self.reset["run"]
        self.assertNotEqual(run["continue_steps_delta"], CONTINUE_K,
                            "the reset counter-proof still took exactly k steps: the criterion cannot see "
                            "a reset")
        self.assertTrue(run["continue_steps_delta"] < 0,
                        "a reset re-runs the pre-roll, so the step ledger must jump: %r" % run)
        self.assertTrue(any("world_rewound=1" in line for line in self.reset_proc.stdout.splitlines()),
                        "the reset counter-proof did not report the rewind it caused: %s"
                        % self.reset_proc.stdout)


class TheWindowlessHostServesTheSharedHalfOnlyTest(unittest.TestCase):
    """一台真的跑着的后台宿主：它服务哪些请求由端口状态报出，而界面层那两条不在它的表里。"""

    @classmethod
    def setUpClass(cls):
        proc = run_mmdm("--api-json")
        if proc.returncode != 0:
            raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                                 % (proc.returncode, fold(proc.stderr)))
        cls.cli_payload = json.loads(proc.stdout)
        with a_running_host() as host:
            cls.status = host.ask({"op": "status"})
            cls.ordinary = host.ask({"op": "run_operator", "operator": "version"})
            cls.refusals = dict((op, host.ask({"op": op})) for op, _block in INTERFACE_BLOCKS)
            #   共享那一半里那条**答一块读数**的请求（分相累计）：它读的是会话那一侧的账，不需要
            #   界面层 —— 这台宿主上它真的答得出来（读数里的细节住在 tests/test_133）。
            cls.phases = host.ask({"op": "phases"})
            #   对照臂：同一条**在表里**的请求在这台宿主上真的跑（那几句的句子是"没有这条请求"，而
            #   这一条有它自己的结局）—— 两种结局在这一模块里分得开。
            cls.script = host.ask({"op": "run_script", "script": "print(1)"})

    def test_the_status_names_exactly_what_the_two_tables_declare(self):
        problems = served_problems(self.status.get(SERVES_CELL), self.cli_payload,"mmdm.exe")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_one_on_demand_request_of_the_shared_half_really_answers_here(self):
        #   共享那一半里那条按需 op 与界面层那两条走同一条路（都在组合表里），但**它不需要界面层**
        #   —— 这台没有窗口的宿主上它答得出它那一块（那几格的数住在 tests/test_133 那些判据里）。
        self.assertIs(self.phases.get("refused"), False,
                      "phases was refused on a host without an interface layer, although it reads the"
                      " session's own account and needs no view: %s"
                      % fold(self.phases.get("refusal") or self.phases.get("text") or ""))
        self.assertEqual(self.phases.get("exit_code"), 0,
                         "the phases answer is not green on this host: %r" % self.phases.get("exit_code"))
        block = self.phases.get("phases")
        self.assertIsInstance(block, dict, "the phases answer carries no block of that name: %s"
                              % fold(json.dumps(sorted(self.phases), ensure_ascii=False)))
        self.assertTrue(block, "that block is empty: %r" % (block,))

    def test_it_names_the_operator_half_and_not_the_interface_one(self):
        served = self.status.get(SERVES_CELL) or []
        for name in SHARED_OPS:
            with self.subTest(op=name):
                self.assertIn(name, served, "this host does not say it serves %r: %r" % (name, served))
        for name, _block in INTERFACE_BLOCKS:
            with self.subTest(op=name):
                self.assertNotIn(name, served,
                                 "this host says it serves %r although it has no interface layer: %r"
                                 % (name, served))

    def test_each_of_them_is_a_named_refusal_instead_of_an_empty_value(self):
        for op, answer in sorted(self.refusals.items()):
            with self.subTest(op=op):
                self.assertIs(answer.get("refused"), True,
                              "%s was not refused on this host: exit_code=%r text=%s"
                              % (op, answer.get("exit_code"), fold(answer.get("text") or "")))
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s was refused with exit_code=%r (a refusal is 2)"
                                 % (op, answer.get("exit_code")))
                sentence = answer.get("refusal") or ""
                self.assertIn(op, sentence, "the refusal line does not name %r: %s" % (op, fold(sentence)))
                self.assertIn("no request op named", sentence,
                              "%s is not refused as a request this host does not take (it is in the table"
                              " but refuses): %s" % (op, fold(sentence)))

    def test_the_refusal_reports_the_same_list_the_status_reports(self):
        #   同一处来源：那句拒绝报出的"它收哪几条"就是端口状态报出的那一格（逐条、顺序也一样）。
        served = self.status.get(SERVES_CELL) or []
        for op, answer in sorted(self.refusals.items()):
            with self.subTest(op=op):
                sentence = answer.get("refusal") or ""
                for name in served:
                    self.assertIn(name, sentence,
                                  "the refusal for %s does not report %r among the requests this host"
                                  " serves: %s" % (op, name, fold(sentence)))

    def test_a_request_that_is_in_the_table_really_runs_here(self):
        #   对照臂：run_script 在表里（上面那一格里有它），而它在这一台上**真的跑** —— 它那一句与
        #   "没有这条请求"不是同一句，所以"不在表里"这个结论有分辨力（那两条的结局不是同一件事）。
        self.assertIn("run_script", self.status.get(SERVES_CELL) or [])
        self.assertIs(self.script.get("refused"), False,
                      "run_script was refused on a host without an interface layer: %s"
                      % fold(self.script.get("refusal") or self.script.get("text") or ""))
        self.assertEqual(self.script.get("exit_code"), 0,
                         "run_script did not run on this host: %s" % fold(self.script.get("text") or ""))
        self.assertIn("1", self.script.get("text") or "",
                      "the script's own output is not in that answer: %s"
                      % fold(self.script.get("text") or ""))
        self.assertNotIn("no request op named", self.script.get("refusal") or "",
                         "run_script is answered as if it were not in the table: %s"
                         % fold(self.script.get("refusal") or ""))

    def test_a_status_that_names_a_request_this_host_does_not_serve_is_red(self):
        #   反证：把那一格与那两张表弄不同步（多报一条界面层的请求）⇒ 判定必须红并点名它。
        served = list(self.status.get(SERVES_CELL) or []) + [INTERFACE_BLOCKS[0][0]]
        problems = served_problems(served, self.cli_payload, "mmdm.exe")
        self.assertTrue(problems, "a served list with an extra name passed => that reconciliation spins on"
                        " nothing")
        self.assertIn(INTERFACE_BLOCKS[0][0], " ".join(problems))
        #   另一头：少报一条 ⇒ 同样红并点名。
        dropped = (self.status.get(SERVES_CELL) or [])[1:]
        problems = served_problems(dropped, self.cli_payload, "mmdm.exe")
        self.assertTrue(problems, "a served list missing a name passed => that reconciliation spins on nothing")
        self.assertIn(SHARED_OPS[0], " ".join(problems))

    def test_an_ordinary_answer_on_this_host_carries_none_of_the_three_blocks(self):
        self.assertTrue(self.ordinary.get("ok"), "run_operator version is not ok here: %s"
                        % fold(self.ordinary.get("refusal") or ""))
        problems = ordinary_leaves_the_blocks_out_problems(self.ordinary, "an ordinary answer")
        self.assertEqual(problems, [], "%s" % problems)
        #   控制组：它带着会话读数那一块（所以"没有那三块"不是"什么都没带"）。
        self.assertIsInstance(self.ordinary.get("state"), dict,
                              "that ordinary answer carries no state block at all: %s"
                              % fold(json.dumps(sorted(self.ordinary))))


class TheWholeChainTest(unittest.TestCase):
    """没有窗口的宿主上：装模型与动作、擦洗、编辑、撤销、导出 —— 每一条读数都从端口答案读。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = WindowlessHost("the-chain").start()
        cls.empty = state_of(cls.host.action("state"))
        cls.opened_model = ran(cls.host.action("open_model", {"path": MODEL}), "open_model")
        cls.opened_motion = ran(cls.host.action("open_motion", {"path": MOTION}), "open_motion")
        cls.scrubbed = ran(cls.host.action("set_frame", {"frame": 5}), "set_frame")
        cls.selected = ran(cls.host.action("select_bone", {"index": 1}), "select_bone")
        #   一条**只碰会话**的按需读数：装配（那批"要上传的字节"）。它要**同一对像素**（相机矩阵的
        #   aspect 与拾取用的是同一对，而那一对是这一台宿主自己交的）—— 没交过的话它会具名拒绝。
        cls.appearance = ran(cls.host.action("appearance"), "appearance")
        cls.before_edit = ran(cls.host.action("evidence"), "evidence (before the edit)")
        cls.edited = ran(cls.host.action("edit_pose", {"component": "rx", "value": 0.25}), "edit_pose")
        cls.after_edit = ran(cls.host.action("evidence"), "evidence (after the edit)")
        cls.the_state = state_of(cls.host.action("state"))
        cls.undone = ran(cls.host.action("undo"), "undo")
        cls.after_undo = ran(cls.host.action("evidence"), "evidence (after the undo)")
        cls.out = os.path.join(TMP, "baked.vmd")
        if os.path.isfile(cls.out):
            os.remove(cls.out)
        cls.exported = ran(cls.host.action("export_baked_vmd", {"path": cls.out}), "export_baked_vmd")
        cls.refusals = dict((name, cls.host.action(name, params_for(name)))
                            for name in CAPABILITY_ROWS)
        cls.final = state_of(cls.host.action("state"))
        cls.stop_rc = cls.host.stop()
        print("[T135] the windowless host: port=%s pid=%s; bones=%s frame=%s end=%s; the edit moved the"
              " encoded bytes %s -> %s; after the undo %s; the export wrote %s bytes"
              % (cls.host.port, cls.host.pid, cls.the_state.get("bones"), cls.the_state.get("frame"),
                 cls.the_state.get("end_frame"), str(data_of(cls.before_edit).get("product_sha256"))[:12],
                 str(data_of(cls.after_edit).get("product_sha256"))[:12],
                 str(data_of(cls.after_undo).get("product_sha256"))[:12],
                 os.path.getsize(cls.out) if os.path.isfile(cls.out) else -1))

    def test_the_host_started_and_its_session_is_empty(self):
        self.assertGreater(self.host.port or 0, 0, "the host published no port: %s"
                           % fold(self.host.start_stdout + self.host.start_stderr))
        self.assertFalse(self.empty.get("has_session"),
                         "the session of a host that has just started is not empty: %s"
                         % json.dumps(self.empty, sort_keys=True))
        self.assertIn("surface", self.empty, "the state answer carries no surface cell: %s"
                      % json.dumps(self.empty, sort_keys=True))

    def test_the_model_and_the_motion_really_loaded(self):
        self.assertTrue(self.the_state.get("has_model"), "the model did not load: %s"
                        % json.dumps(self.the_state, sort_keys=True))
        self.assertTrue(self.the_state.get("has_motion"), "the motion did not load: %s"
                        % json.dumps(self.the_state, sort_keys=True))
        self.assertGreater(int(self.the_state.get("bones") or 0), 0,
                           "the loaded model reports no bone at all: %s"
                           % json.dumps(self.the_state, sort_keys=True))
        self.assertEqual(as_int(self.the_state.get("end_frame")), 40,
                         "the live range of the motion that was loaded is not what the motion says: %s"
                         % json.dumps(self.the_state, sort_keys=True))

    def test_the_cursor_really_moved_to_the_frame_that_was_asked_for(self):
        self.assertEqual(as_int(state_of(self.scrubbed).get("frame")), 5,
                         "the cursor is not on the frame this request asked for: %s"
                         % fold(self.scrubbed.get("text") or ""))

    def test_the_edit_really_went_through_the_write_back_seam(self):
        line = "\n".join(account_lines_of(self.edited))
        self.assertEqual(as_int(state_of(self.edited).get("undo_depth"), 0), 1,
                         "the edit left no undo entry: %s" % fold(self.edited.get("text") or ""))
        self.assertIs(state_of(self.edited).get("dirty"), True,
                      "the edit did not move the save point: %s" % fold(self.edited.get("text") or ""))
        self.assertIn("motion_set_key", line,
                      "the edit did not go through the write-back seam (the account line names it): %s"
                      % fold(line))
        self.assertEqual(len(account_lines_of(self.edited)), 1,
                         "one action left %d line(s) on the session's own account: %r"
                         % (len(account_lines_of(self.edited)), account_lines_of(self.edited)))

    def test_the_assembly_runs_on_the_canvas_this_host_handed_over(self):
        """装配在这台上跑得起来：那一对像素是**这一台宿主自己交的**（没交过 ⇒ 那句话会是具名拒绝）。"""
        self.assertGreater(as_int(data_of(self.appearance).get("upload_vertices"), 0), 0,
                           "the assembly produced no vertices on a host with no window: %s"
                           % fold(json.dumps(data_of(self.appearance))[:300]))
        self.assertTrue(data_of(self.appearance).get("upload_batch_sha256"),
                        "the assembly carries no content digest: %s"
                        % fold(json.dumps(data_of(self.appearance))[:300]))
        self.assertIn("vertices", self.appearance.get("text") or "",
                      "the answer's own line does not report what was assembled: %s"
                      % fold(self.appearance.get("text") or ""))

    def test_the_edit_changed_the_bytes_this_session_encodes_to(self):
        self.assertTrue(data_of(self.before_edit).get("product_sha256"),
                        "the evidence reading before the edit carries nothing: %s"
                        % fold(json.dumps(self.before_edit)))
        self.assertNotEqual(data_of(self.before_edit).get("product_sha256"),
                            data_of(self.after_edit).get("product_sha256"),
                            "the edit did not change the bytes this session encodes to: %s"
                            % fold(json.dumps(data_of(self.after_edit))))

    def test_undo_really_stepped_back_to_those_bytes(self):
        self.assertEqual(as_int(state_of(self.undone).get("undo_cursor")), 0,
                         "the undo did not step the cursor back: %s" % fold(self.undone.get("text") or ""))
        self.assertEqual(data_of(self.after_undo).get("product_sha256"),
                         data_of(self.before_edit).get("product_sha256"),
                         "after the undo this session does not encode to the bytes it encoded to before"
                         " the edit: %s" % fold(json.dumps(data_of(self.after_undo))))

    def test_the_export_wrote_the_product_it_reported(self):
        text = self.exported.get("text") or ""
        self.assertTrue(os.path.isfile(self.out), "the export answered rc=0 and wrote nothing: %s"
                        % fold(text))
        reported_bytes = int(text.split(" bytes")[0].split()[-1])
        reported_sha = text.split("sha256=")[1].split(";")[0].split(")")[0].strip()
        self.assertEqual(reported_bytes, os.path.getsize(self.out),
                         "the export reported %d bytes and the file on disk is %d: %s"
                         % (reported_bytes, os.path.getsize(self.out), fold(text)))
        self.assertEqual(reported_sha, sha256_file(self.out),
                         "the sha256 the export reported is not the one on disk: %s" % fold(text))

    def test_the_state_document_lost_the_window_cell_and_kept_the_rest_in_order(self):
        """那一格不在（它是**宿主**的事实），而其余每一格与声明表逐格对得上（两向、顺序也算）。"""
        self.assertNotIn("has_window", self.the_state,
                         "the session state document still carries the window cell: %s"
                         % json.dumps(self.the_state, sort_keys=True))
        wanted = shape.expected_cells(shape.read_declared_cells(), True, False, False, False, False)
        problems = shape.shape_problems("a real answer from a host with no window", self.the_state,
                                        wanted)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_preview_starts_as_the_export_preview_here(self):
        self.assertEqual(self.the_state.get("preview"), EXPORT,
                         "a host with no window does not read the export preview: %s"
                         % json.dumps(self.the_state, sort_keys=True))

    def test_the_counter_proof_the_chain_moved_the_session_at_all(self):
        """反证（这一段读数不是空转的）：装的不是空会话、编辑真的动了字节、缺省预览不是随手一个值。"""
        control = []
        if self.the_state.get("has_model") is not True:
            control.append("the session has no model => every reading above would be about an empty one")
        if str(data_of(self.before_edit).get("product_sha256")) == \
                str(data_of(self.after_edit).get("product_sha256")):
            control.append("the edit did not move the encoded bytes => 'the undo brought them back'"
                           " judged nothing")
        if self.the_state.get("preview") == self.empty.get("preview") and self.empty.get("has_session"):
            control.append("the preview reads the same before and after loading => it is not a reading")
        self.assertEqual(control, [], "\n".join(control))


class GuiScreenshotTaskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_bat_writes_the_default_product_without_any_qt_on_path(self):
        out = _p("bat-default.png")
        _rm(out)
        #   这一栏藏的是 **Qt**，不是整台机器。Qt 自动寻找的**第一自动候选是主检出**：
        #   `<git-common-dir>/..` + `/.dsh/qt/<版本>/<arch>`（tools/dsh_root.py 的寻址顺序 ②，
        #   也就是 `.git` 所在的那棵树），而把它算出来要跑一次 `git rev-parse`。所以**找到 git 的
        #   那个目录必须留在 PATH 上** —— 连 git 一起擦掉，这条用例在**工作树**里判的就不是
        #   "Qt 不在 PATH 上"，而是"没有 git 时能不能找到 Qt"，那是一次与它要判的事无关的红。
        #   Qt 仍然不在这一栏上：_subprocess_env() 会先把测试自己解析到的 qt_bin 顶到 PATH 上，
        #   这一栏（作为覆盖）把它整条顶掉。
        git_exe = shutil.which("git")
        if git_exe is None:
            #   找不到 git 就如实说清，**不许**悄悄退回旧行为（那等于把这条用例换成它不想判的那件事）：
            #   照旧跑下去，红的话还是那同一句判词（"Qt 找不到 … fetch it with: mise run fetch_qt"），
            #   只是它此刻说的是"没有 git"，不是"没有 Qt"。
            print("[INFO] no git on PATH: this fixture cannot keep the first automatic Qt candidate "
                  "(the main checkout's .dsh/qt, computed with git) reachable -- a red from here is "
                  "about git, not about Qt", file=sys.stderr)
        scrubbed = [r"C:\Windows\system32", r"C:\Windows"]
        if git_exe:
            scrubbed.insert(0, os.path.dirname(git_exe))
        proc = run_task(env={"MMDM_SCREENSHOT_OUT": out,
                            "PATH": os.pathsep.join(scrubbed),
                            "QT_QPA_PLATFORM": None})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "the bat has to find Qt on its own (the PATH is scrubbed clean):\n%s" % blob)
        self.assertEqual(png_ihdr(out)[:2], (DEFAULT_WIDTH, DEFAULT_HEIGHT), blob)
        self.assertIn("platform=offscreen", blob,
                      "without QT_QPA_PLATFORM set the bat defaults to offscreen:\n%s" % blob)

    def test_bat_passes_the_exe_exit_code_through(self):
        #   尺寸不合法现在是**入口的拒绝**（rc=2），不是 1：bat 只负责把 exe 的码原样传出来，
        #   所以这里判的是"传出来的那个码与 exe 自己的一致"，以及失败不留产物。
        out = _p("bat-bad-size.png")
        _rm(out)
        proc = run_task("--screenshot-size", "0x0", env={"MMDM_SCREENSHOT_OUT": out})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "the bat has to pass the exe exit code through unchanged:\n%s" % blob)
        self.assertIn("rc=2", blob, "the bat has to report the code the exe handed back:\n%s" % blob)
        self.assertFalse(os.path.exists(out), "a failure must not leave a product behind: %s" % out)


    def test_bat_refuses_an_explicitly_wrong_qt_root(self):
        wrong = _p("no-such-qt-root")
        proc = run_task(env={"MMDM_QT_ROOT": wrong})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 4, blob)
        self.assertIn("has no bin", blob, blob)
        self.assertIn(wrong, blob, "it has to name that wrong path:\n%s" % blob)

    def test_bat_names_a_missing_exe(self):
        proc = run_task(env={"MMDM_GUI_EXE": _p("no-such-mmdm_gui.exe")})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("mmdm_gui.exe not found", blob, blob)
        self.assertIn("no-such-mmdm_gui.exe", blob, blob)


class TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest(unittest.TestCase):
    """判据 ：重建世界看的是**世界输入水印**，不是帧号。

    缝的形状（`--inject_input_change`，见 src/physics/physics_probe_internal.h 的 InputChangeInjector）：
    在第 INJECT_INDEX 帧先走一次正常的 begin_frame()，然后在**不改帧号**的前提下换一处输入，再对
    **同一个帧号**调一次 begin_frame()。结论读步进器报告里的 `PhysicsRunReport.world_rewound` 标志与两个
    世界水印（`physics_world_digest`，来源是 `ResolvedPhysicsInputs`）—— 都读字段，不读散文。

    四条臂：
      * `none`：同帧号 + 同水印 + 世界一步都没走 ⇒ **不许**重建（「只看帧号」的旧判据
        `frame <= last_frame` 会把它当成回溯，红臂就落在这一条上）；
      * `gravity`：换重力 ⇒ **必须**重建，而且注入那一帧之后的轨迹要与 none 那一跑不同
        （否则缝没接到世界上，判据是空转），注入之前的帧必须**逐位相同**（注入只从那帧起生效）；
      * `substeps` / `profile-identity`：各换一处输入 ⇒ 都必须重建（水印前后不同）；
      * 记账：重建会重置步进器自己的步数账（预滚重跑），所以 stepper_steps 必须恰好等于
        preroll + (frames - 注入下标) x N —— 这是「重建恰好发生在那一帧」的第二条独立见证。

    红臂（真的会红）：把 begin_frame 的重建判据改回「只看帧号」（`frame <= impl_->last_frame`）⇒
    none 那一跑也报 world_rewound，第一条判据当场红（一次实验的原始输出在回报里；可重放的形状那一半
    而**形状那一半**搬到 tests/test_111_one_world_machinery_two_policies.py（三条判定现在住在导出策略里）。
    """

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for mode in INPUT_CHANGE_MODES:
            proc, data, seams, path = seam_probe(mode, mode)
            if proc.returncode != 0 or data is None or len(seams) != 1:
                raise AssertionError("physics_probe --inject_input_change %s failed (rc=%s, %d seam lines):\n%s\n%s"
                                     % (mode, proc.returncode, len(seams), text_of(proc), proc.stderr))
            cls.runs[mode] = (proc, data, seams[0], path)
        cls.control_proc, cls.control, cls.control_seams, cls.control_path = seam_probe("control")
        if cls.control_proc.returncode != 0 or cls.control is None:
            raise AssertionError("the control group (no seam) failed:\n%s\n%s" % (text_of(cls.control_proc),
                                                                      cls.control_proc.stderr))
        print("[T77] input seam: %s; control group stepper_steps=%s preroll=%s"
              % (sorted((mode, cls.runs[mode][2]["rewound"]) for mode in INPUT_CHANGE_MODES),
                 cls.control["run"]["stepper_steps"], cls.control["run"]["preroll_steps"]))

    def _seam(self, mode):
        return self.runs[mode][2]

    def _stepper_steps(self, data, rebuilt_at_index):
        """步进器自己的步数账：预滚 + 可见帧的 N 个子步。在 rebuilt_at_index 重建过一次时，
        那一帧之前的账被重置（预滚重跑），所以只剩从那一帧起的那几帧。"""
        run = data["run"]
        visible = SEAM_FRAMES if rebuilt_at_index is None else SEAM_FRAMES - rebuilt_at_index
        return run["preroll_steps"] + visible * SEAM_SUBSTEPS

    def test_the_seam_really_fires_on_the_frame_it_names(self):
        """正控（非空转）：四个 mode 都真的落在 INJECT_INDEX 那一帧上，水印也真的是个数。"""
        for mode in INPUT_CHANGE_MODES:
            seam = self._seam(mode)
            self.assertEqual(seam["mode"], mode, seam)
            self.assertEqual(int(seam["frame"]), INJECT_INDEX, seam)
            self.assertNotEqual(seam["before"], "0x0000000000000000",
                                "the watermark is the sentinel value 0: the seam did not read a real watermark: %r" % (seam,))
            self.assertNotEqual(seam["after"], "0x0000000000000000", seam)
        self.assertEqual(self.control_seams, [],
                         "the seam line showed up even without --inject_input_change: the default path was touched")

    def test_the_same_frame_with_the_same_inputs_is_not_rebuilt(self):
        """判据 ：同一帧号、同一输入、世界一步都没走 ⇒ 不重建（「同一帧再来一次」不是回溯）。

        三条互相独立的见证：
          * 步进器报告里的 world_rewound = 0（结论的唯一来源）；
          * 两个水印相同（这一次确实没换输入），而且步数账是「没重建过」那一份；
          * 这一跑与**完全不给缝**的对照组逐字节相同（缝本身不许动世界）。
        """
        _proc, data, seam, path = self.runs["none"]
        self.assertEqual(seam["rewound"], "0",
                         "same frame number, same input, the world did not move, yet it was treated as a rewind rebuild: %r" % (seam,))
        self.assertEqual(seam["before"], seam["after"], "mode=none changed the input: %r" % (seam,))
        self.assertEqual(data["run"]["stepper_steps"], self._stepper_steps(data, None),
                         "the stepper accounting of mode=none does not look like the never-rebuilt one: %r" % (data["run"],))
        with open(path, "rb") as handle:
            injected_bytes = handle.read()
        with open(self.control_path, "rb") as handle:
            control_bytes = handle.read()
        self.assertEqual(injected_bytes, control_bytes,
                         "the mode=none seam moved the world: this run is not the same bytes as the control group without a seam")

    def test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still(self):
        """判据 ：同一帧号换一处世界输入 ⇒ **必须**重建，而且轨迹真的跟着变。

        两条来源互相追认：
          * world_rewound = 1（步进器报告的标志）且两个水印不同（这一次真的换了输入）；
          * 注入那一帧**之后**的刚体位姿与 mode=none 那一跑不同，而注入**之前**的帧逐位相同
            （注入只从那一帧起生效 —— 否则「重建发生在哪一帧」就说不清了）。
        """
        _proc, data, seam, _path = self.runs["gravity"]
        self.assertEqual(seam["rewound"], "1",
                         "the same frame number with a changed gravity did not rebuild the world (the world keeps running with the old input momentum): %r" % (seam,))
        self.assertNotEqual(seam["before"], seam["after"],
                            "the gravity changed and the watermark did not: the seam never reached the watermark (the criterion would spin on nothing): %r" % (seam,))
        self.assertEqual(data["run"]["stepper_steps"], self._stepper_steps(data, INJECT_INDEX),
                         "the number of rebuilds is not exactly one (the stepper accounting does not line up): %r" % (data["run"],))
        clean = frame_rows(self.runs["none"][1])
        injected = frame_rows(data)
        self.assertEqual(clean[:INJECT_INDEX], injected[:INJECT_INDEX],
                         "the trajectory **before** the injected frame already changed: the injection does not take effect from frame %d on" % INJECT_INDEX)
        changed = [index for index in range(INJECT_INDEX, SEAM_FRAMES) if clean[index] != injected[index]]
        self.assertNotEqual(changed, [],
                            "after changing gravity every frame trajectory is still the same as without the change: the world was not rebuilt (the seam never reached the world)")
        print("[T77] input seam gravity: injected frame %d, the trajectory of these frames changed after it: %s" % (INJECT_INDEX, changed))

    def test_every_seam_mode_that_changes_an_input_rebuilds_the_world(self):
        """判据 ：另外两处输入（N 与 profile 身份）各自也必须触发重建（水印前后不同）。"""
        for mode in ("substeps", "profile-identity"):
            _proc, data, seam, _path = self.runs[mode]
            self.assertNotEqual(seam["before"], seam["after"], "%s: the watermark did not change: %r" % (mode, seam))
            self.assertEqual(seam["rewound"], "1",
                             "%s: the input changed and the world was not rebuilt: %r" % (mode, seam))
            self.assertEqual(data["run"]["stepper_steps"], self._stepper_steps(data, INJECT_INDEX),
                             "%s：the number of rebuilds is not exactly one (the stepper accounting does not line up): %r" % (mode, data["run"]))

    def test_the_seam_says_out_loud_that_it_is_an_injection_off_the_production_path(self):
        """缝必须老实说自己是注入、不在生产路径上，而且不许动 --output 的 JSON 键集。"""
        control_keys = sorted(self.control.keys())
        for mode in INPUT_CHANGE_MODES:
            proc, data, _seam, _path = self.runs[mode]
            text = text_of(proc)
            warn = [line for line in text.splitlines() if line.startswith("[WARN] --inject_input_change " + mode)]
            self.assertEqual(len(warn), 1, "%s: the seam did not name what this injection injected:\n%s" % (mode, text))
            self.assertIn("deliberate injection", warn[0], warn[0])
            self.assertIn("NOT on any production path", warn[0], warn[0])
            self.assertEqual(sorted(data.keys()), control_keys,
                             "%s: the injection changed the key set of the --output JSON (that would move the synthetic-scenario product in the byte wall)" % mode)

    def test_a_misspelled_mode_or_an_unreachable_frame_is_refused_by_name(self):
        """判据 ：拼错的 mode、跑不到那一帧、以及「点了名却没有人用」的帧号都必须点名拒绝。"""
        bogus_proc, _d, _s, _p = seam_probe("bogus", "bogus")
        self.assertEqual(bogus_proc.returncode, 1, text_of(bogus_proc))
        self.assertIn("--inject_input_change 'bogus' is not one of: none | gravity | substeps | profile-identity",
                      text_of(bogus_proc), text_of(bogus_proc))
        far, _d2, _s2, _p2 = seam_probe("far", "gravity", frame=99)
        self.assertEqual(far.returncode, 1, text_of(far))
        self.assertIn("outside the driven range", text_of(far), text_of(far))
        alone, _d3, _s3, _p3 = seam_probe("alone", None, extra=["--inject_input_frame", "2"])
        self.assertEqual(alone.returncode, 1, text_of(alone))
        self.assertIn("--inject_input_frame needs --inject_input_change", text_of(alone), text_of(alone))
        stacked, _d4, _s4, _p4 = seam_probe("stacked", "gravity", extra=["--inject_substep", "bad-range"])
        self.assertEqual(stacked.returncode, 1, text_of(stacked))
        self.assertIn("were both given", text_of(stacked), text_of(stacked))


class TheWorldProvesHowFarTheFrameAdvancedTest(unittest.TestCase):
    """帧内推进量由世界证明：请求了几步不算数，世界积分了几步才算。

    「请求的步数」始终是 frames*N（驱动器自己的账），「世界走的步数」是 stepSimulation 的返回值
    之和（maxSubSteps=1 夹取）；报告里的 run.stepper_steps 记的是后者（含预滚那一栏）。两条账只在
    「世界真的没走」时允许分岔 —— 这正是注入 dt=0 那一次要看见的东西。
    """

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for mode in ("none", "zero-step-seconds", "plus-one-ulp"):
            proc, data = probe_run("steps-" + mode, "--inject_substep", mode)
            if proc.returncode != 0 or data is None:
                raise AssertionError("physics_probe --inject_substep %s failed:\n%s\n%s"
                                     % (mode, text_of(proc), proc.stderr))
            cls.runs[mode] = data

    def _counters(self, mode):
        run = self.runs[mode]["run"]
        return run["steps"], run["stepper_steps"]

    def test_a_normal_run_asks_for_and_walks_the_same_number_of_steps(self):
        requested, walked = self._counters("none")
        self.assertEqual(requested, PROBE_FRAMES * PROBE_SUBSTEPS,
                         "the driver's own accounting is frames*N: %r" % (requested,))
        self.assertGreater(walked, requested, "stepper_steps holds the preroll column: %r" % (walked,))
        # 正控的另一半：dt = 固定步 + 1ulp 不许把这一步吃掉（边界上世界仍然恰好走一步）。
        self.assertEqual(self._counters("plus-one-ulp")[1], walked,
                         "one digit past the fixed step makes the world take one step fewer: the accounting is sensitive to the fixed-step boundary")

    def test_a_zero_step_frame_cannot_claim_a_step_the_world_did_not_take(self):
        requested, walked = self._counters("none")
        zero_requested, zero_walked = self._counters("zero-step-seconds")
        self.assertEqual(zero_requested, requested,
                         "the injection only changes whether the world moved, not how many steps the driver asked for: %r vs %r"
                         % (zero_requested, requested))
        self.assertEqual(zero_walked, walked - 1,
                         "the dt=0 substep moved the world not at all, yet the report counts it as having moved"
                         "(the ledger has to be what the world says, not what ++ produced): %r vs %r"
                         % (zero_walked, walked))


class TheClientKeepsTheConnectionOpenUntilTheAnswerTest(unittest.TestCase):
    # 票 01（裸 socket 那一半）/ ADR-0034：一次请求 = 连上、发"请求 + NUL"、**不半关**、读到 EOF。
    #
    # 票 08：判法不再是"观测一小段、看那一段里有没有 EOF"（忙的时候看不见 ⇒ 假绿），而是两件都可判的
    # 事：①假服务端那一侧等两个可判事件（请求收全 / 对端把连接关掉），读的是"那条请求整个到了、NUL
    # 之后没有别的东西"；②客户端那一侧按**调用顺序**读它有没有做那次 shutdown(SHUT_WR)
    # （RecordingSocket：同一进程、按程序顺序，与机器忙闲无关）。
    #
    # 它不起窗口，所以进快档。

    def observe(self, ask):
        """跑一次客户端（后台线程）-> (那条连接上的调用顺序, 那台假服务端, 客户端收回来的字节)。

        等的事件：①客户端那条连接**收掉了**（它自己的线程走完 —— 请求发出去、答案读完、连接关掉）；
        ②假服务端那一侧也读到那个关闭（同一个事实的另一端）。两样都不设界、不看钟。
        """
        with LateAnsweringPort() as server:
            got = {}
            recorder = recording_the_clients_socket()

            def body():
                with recorder:
                    got["body"] = ask(server.port)

            thread = threading.Thread(target=body, daemon=True)
            thread.start()
            thread.join()
            server.peer_closed.wait()
            self.assertTrue(server.request_complete.is_set(),
                            "the fake server never read a whole request (that request did not end at its "
                            "NUL byte): it received %r" % (server.received,))
            return recorder.calls, server, got.get("body")

    @staticmethod
    def ask_the_way_this_family_does(port):
        """**这一族共用的那一个**客户端（Port.ask_raw 的实现），不跑 __init__（这一条不起窗口）。"""
        probe = Port.__new__(Port)
        probe.port = port
        return probe.ask_raw(b'{"op": "status"}')

    def test_the_shared_client_shape_does_not_half_close(self):
        calls, server, body = self.observe(self.ask_the_way_this_family_does)
        self.assertIsNotNone(body, "the client never got an answer back from the fake server")
        problems = client_shape_problems(calls, len(body))
        self.assertEqual(problems, [], "\n".join(problems))
        #   而那台假服务端那一侧的两条事实也对得上：请求整个到了（NUL 结尾），NUL 之后**一个字节都没有**。
        self.assertTrue(server.received.endswith(b"\x00"),
                        "the request the fake server received does not end at its NUL byte: %r"
                        % server.received[-40:])
        self.assertEqual(json.loads(server.received.rstrip(b"\x00").decode("utf-8"))["op"], "status",
                         "what arrived is not the request: %r" % server.received[-120:])
        self.assertEqual(server.after_nul, b"",
                         "the client sent bytes after the NUL that ends its request: %r" % server.after_nul)

    def test_a_client_that_half_closes_is_red(self):
        #   反证（同一条判据的负控）：只把那一次 shutdown(SHUT_WR) 加回来（exchange 的 half_close=True）
        #   ⇒ 同一个判定必须红并点名那次半关。所以上面那条判的正是那一次系统调用，不是别的什么。
        calls, _server, body = self.observe(lambda port: exchange(port, b'{"op": "status"}', half_close=True))
        self.assertIsNotNone(body, "the half-closing client never got an answer either")
        problems = client_shape_problems(calls, len(body))
        self.assertTrue(problems, "a client that half-closes is still judged as not having sent EOF => this "
                                  "criterion spins on nothing")
        self.assertIn("shutdown", "\n".join(problems))

    def test_the_shape_judgement_has_teeth_on_a_connection_closed_early(self):
        #   反证（另两种坏法）：把连接提前收掉（没读到那个 0 字节）/ 读到一半就停 —— 都必须红。
        #   对照：一条正常的顺序（发、读整条、读到 0、关）是空的。
        self.assertEqual(client_shape_problems([("sendall", 17), ("recv", 20), ("recv", 0), ("close",)], 20),
                         [], "the control group is red to begin with")
        self.assertTrue(client_shape_problems([("sendall", 17), ("close",)], 21),
                        "a client that closed without taking the answer is still green")
        self.assertTrue(client_shape_problems([("sendall", 17), ("recv", 20), ("close",)], 21),
                        "a client that stopped reading in the middle of the answer is still green")
        self.assertTrue(client_shape_problems([("recv", 20), ("recv", 0), ("close",)], 20),
                        "a client that never sent a request is still green")


class TheKillVerbIsOneCommandOnTheWireTest(unittest.TestCase):
    """`mmdm-mcp kill` 的线上形状：就是一格 `{"op":"kill"}`，多给的参数是这条动词自己的具名拒绝。

    这一组不需要窗口：判据自己造一台假端口，于是**发出去**与**收回来**的两串字节都在手里。
    """

    def setUp(self):
        self.data = os.path.join(TMP, "stub", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_it_is_one_command_that_puts_exactly_one_field_on_the_wire(self):
        answer = fixed_answer(0, killed=VICTIM)
        expected = request_bytes({"op": "kill"})
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["kill"], self.data)
        self.assertEqual(stub.requests, [expected + NUL],
                         "mmdm-mcp kill did not put exactly one {\"op\":\"kill\"} request on the wire:\n"
                         "  got      %r\n  expected %r" % (stub.requests, expected + NUL))
        self.assertEqual(sorted(parse_json(stub.requests[0][:-1]).keys()), ["op"],
                         "the kill request carries more than the op cell: %r" % stub.requests[0])
        self.assertEqual(proc.returncode, 0, "the killed-one verdict did not come back as 0: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, answer[:-1], "the kill answer was not passed through byte for byte")

    def test_the_two_verdicts_come_back_byte_for_byte_with_their_own_exit_code(self):
        for exit_code, killed, note in ((0, VICTIM, "it killed the one that was running"),
                                        (1, None, "nothing was running")):
            with self.subTest(verdict=note):
                answer = fixed_answer(exit_code, killed=killed)
                with StubPort(answer=answer) as stub:
                    write_port_file(self.data, stub.port)
                    proc = wrapper_call(["kill"], self.data)
                self.assertEqual(proc.stdout, answer[:-1],
                                 "%s: the answer was not passed through byte for byte:\n  got      %r\n"
                                 "  expected %r" % (note, proc.stdout, answer[:-1]))
                self.assertEqual(proc.returncode, exit_code,
                                 "%s: the exit code is %r instead of the response's exit_code %r: %s"
                                 % (note, proc.returncode, exit_code, fold(as_text(proc.stderr))))
                self.assertEqual(parse_json(proc.stdout)["exit_code"], proc.returncode,
                                 "the exit code and the answer disagree about the verdict")

    def test_killing_nothing_is_not_a_silent_success(self):
        # 「什么都没在跑」那一条必须**说出来**：stdout 上有那串字节、退出码 1，而不是空 stdout + 0。
        answer = fixed_answer(1, killed=None)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["kill"], self.data)
        self.assertTrue(proc.stdout.strip(), "a silent success: this kill wrote nothing to stdout")
        self.assertEqual(proc.returncode, 1,
                         "a kill with nothing running is 'ran, verdict no' => 1 (got %r)" % proc.returncode)
        self.assertNotEqual(proc.returncode, 0, "a kill with nothing running came back as a success")
        response = parse_json(proc.stdout)
        self.assertIsNone(response["control"]["killed"],
                          "a kill with nothing running names a victim: %r" % response["control"])
        self.assertTrue(str(response["text"]).strip(),
                        "the answer says nothing about what happened: %r" % response)

    def test_a_kill_with_an_argument_is_refused_here_and_sends_nothing(self):
        # `kill` 不带参数（恐慌出口只做一件事）：多给的词是**这条动词自己的**具名拒绝，rc=2，不发请求。
        with StubPort(answer=fixed_answer(0, killed=VICTIM)) as stub:
            write_port_file(self.data, stub.port)
            for argv in (["kill", "now"], ["kill", "--all"], ["kill", "{}"]):
                with self.subTest(argv=argv):
                    proc = wrapper_call(argv, self.data)
                    self.assertEqual(proc.returncode, 2, "%s is not a refusal (rc=%r): %s"
                                     % (argv, proc.returncode, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"", "%s wrote to stdout while refusing" % argv)
                    self.assertIn("[FAIL] mmdm-mcp: refusing:", as_text(proc.stderr), fold(as_text(proc.stderr)))
            self.assertEqual(stub.requests, [], "a refused kill still went on the wire: %r" % stub.requests)

    def test_a_kill_request_with_an_extra_field_is_the_ports_business(self):
        # 边界：这**一条动词**只发那一格；表外字段那件拒绝由**端口**具名给出（票 06 判那一句），
        # 所以这一份用 request 那根管子证明包装程序不自己发明第二句。
        request = request_bytes({"op": "kill", "script": "1 + 1"})
        answer = fixed_answer(2)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["request", "--"], self.data, stdin=request)
        self.assertEqual(stub.requests, [request + NUL],
                         "the raw pipe rewrote the request: %r" % stub.requests)
        self.assertEqual(proc.stdout, answer[:-1], "that answer was not passed through byte for byte")
        self.assertEqual(proc.returncode, 2, "the port's refusal did not come back as 2: %s"
                         % fold(as_text(proc.stderr)))

    def test_a_rewritten_answer_or_a_wrong_exit_code_is_red(self):
        answer = fixed_answer(0, killed=VICTIM)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["kill"], self.data)
        self.assertEqual(transparency_problems(proc, answer), [],
                         "control group: a faithful pass-through has to be green")
        # 反证①：stdout 少一个字节
        self.assertTrue(transparency_problems(Said(proc.stdout[:-1], proc.returncode), answer),
                        "a rewritten answer is still green => that criterion spins on nothing")
        # 反证②：退出码与响应里的 exit_code 不一致
        self.assertTrue(transparency_problems(Said(proc.stdout, 7), answer),
                        "an exit code that disagrees with the answer is still green")

    def test_a_kill_that_names_no_victim_is_red(self):
        # 反证：「什么都没在跑」那一条在「点名它杀掉了什么」这条判据上必须红。
        nothing = parse_json(fixed_answer(1, killed=None)[:-1])
        problems = victim_problems(nothing)
        self.assertTrue(problems, "a kill that names no victim is still green => that criterion spins on "
                                  "nothing")
        self.assertIn("exit_code", " ".join(problems))
