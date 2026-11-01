#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（控制端口那一条），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""这一批指向的那一份资产几何：换模型之后是另一份，同一个资产版本之内是同一份。

射程：产品自报的那几格（外观读数与装配读数那句话里的 asset_geometry_id、asset_geometry_reused、
vertex_buffer_writes、vertex_buffer_allocations、vertex_buffer_writes_on_a_held_buffer）、
批次身份文本、视口 dump 的记账格（顶点与索引仍是整条流、材质段仍是一资产一段首尾相接）、
以及窗口那一层的被驱动的交画面计数。不读源码，不读墙钟。

装配那一侧现在多了一个对象（资产几何：索引流与材质段，不可变，共享所有权），批次只是指向它。
这一批判的就是那个指向：换一份资产就是另一份，同一份资产（哪怕重新读进来一遍）是同一份，
而撤销与换动作改的是编辑数据，不是那份几何。

还有一条不变量跟那一份几何一起判：会话**不许写它已经交出去的那块顶点流缓冲** —— 顶点流住在
一小池缓冲上，池子只把没人拿着的那一块交出来写；视口手里那份（已经交出去了）一个字都不许改。

票 17：删了 2 条。「产品报了几格装配读数」只判前提（读数够两条）；「池子再要一块就红」是把读数造坏的反证（同一件坏事的第二个样本，红记在票 17 的注入表里）。重新立的条件：装配那条读数不再一次报三格。"""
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

from test_13_gui_shell import gui_environment   # noqa: E402
from test_62_viewport_timeline_binding import call, run_probe, steps, text_of  # noqa: E402
from test_92_control_port import Port           # noqa: E402
from control_port_support import run_code       # noqa: E402
from door_support import door                   # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
OTHER_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
OTHER_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
BONE = 0

#   这一格每条实例各说一句：读那个人给的那一条（同一个对象 = 索引流与材质段命中）。
APPEARANCE_CELLS = re.compile(r"asset_geometry_id=(?P<id>\d+) asset_geometry_reused=(?P<reused>yes|no)")
POOL_CELLS = re.compile(
    r"vertex_buffer_writes=(?P<writes>\d+) vertex_buffer_allocations=(?P<allocations>\d+) "
    r"vertex_buffer_writes_on_a_held_buffer=(?P<on_a_held>\d+)")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:\d+/vertices:\d+/indices:\d+"
    r"/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
VERTEX_STRIDE = 32
INDEX_STRIDE = 4

READ_WIDGETS = "import mmdm\nresult = mmdm.invoke_operator('widgets')['data']\n"
EXPORT = "export"

READ_APPEARANCE = """
import mmdm
answer = mmdm.invoke_operator('appearance')
data = answer.get('data') or {}
state = mmdm.invoke_operator('state')['data'] or {}
result = {'log': answer.get('log') or [],
          'identity': data.get('upload_identity'),
          'vertices': data.get('upload_vertices'),
          'indices': data.get('upload_indices'),
          'batch_sha256': data.get('upload_batch_sha256'),
          'model_index': state.get('model_index'),
          'instances': state.get('instances')}
"""


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def hand_over_problems(label, before, after, wanted):
    """一次调用交了几幅：被驱动那一格只由最外层调用收尾的跟上喂，所以一次调用恰好 +1，读数 +0。"""
    moved = after - before
    if moved == wanted:
        return []
    return ["%s: the driven hand-over count moved by %d over this call (expected %d): %d -> %d"
            % (label, moved, wanted, before, after)]


def run_cli(*argv):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([os.path.join(ROOT, "build", "mmdm.exe"), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


class TheBatchSharesTheAssetGeometryTest(unittest.TestCase):
    """产品自报的几格：这一批指向的那份资产几何是不是同一个对象，以及交画面与记账的形状。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t172-asset-geometry")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.readings = {}
        for operator, params in door(MODEL, MOTION):
            cls.run_op(operator, "mmdm.invoke_operator(%r, **%r)['data']" % (operator, params))
        cls.run_op("select_bone", "mmdm.invoke_operator('select_bone', index=%d)['data']" % BONE)
        cls.readings["first"] = cls.appearance()
        cls.readings["second"] = cls.appearance()
        cls.run_op("edit_pose", "mmdm.invoke_operator('edit_pose', component='py', value=12.3456789)['data']")
        cls.readings["after_the_edit"] = cls.appearance()
        cls.run_op("undo", "mmdm.invoke_operator('undo')['data']")
        cls.readings["after_the_undo"] = cls.appearance()
        cls.run_op("open_another_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % OTHER_MOTION)
        cls.readings["after_another_motion"] = cls.appearance()
        cls.run_op("import_another_model", "mmdm.invoke_operator('add_model', path=%r)['data']" % OTHER_MODEL)
        cls.readings["after_another_model"] = cls.appearance()
        cls.dump = cls.viewport_dump()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_op(cls, label, code):
        answer = run_code(cls.port.port, "import mmdm\n" + code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        return answer

    @classmethod
    def appearance(cls):
        answer = run_code(cls.port.port, READ_APPEARANCE)
        if answer.get("status") != "ok":
            raise AssertionError("the appearance reading did not run: %s" % fold(json.dumps(answer)))
        printed = answer.get("result")
        if not isinstance(printed, dict):
            raise AssertionError("the appearance reading carries no cells: %s" % fold(json.dumps(answer)))
        log = " ".join(printed.get("log") or [])
        found = list(APPEARANCE_CELLS.finditer(log))
        if not found:
            raise AssertionError("the appearance answer names no asset geometry: %s" % fold(log))
        printed["geometries"] = [(int(one.group("id")), one.group("reused") == "yes") for one in found]
        printed["asset_geometry_id"] = printed["geometries"][0][0]
        printed["asset_geometry_reused"] = printed["geometries"][0][1]
        printed["log_text"] = log
        return printed

    @classmethod
    def driven_handovers(cls):
        answer = run_code(cls.port.port, READ_WIDGETS)
        if answer.get("status") != "ok":
            raise AssertionError("the widget reading did not run: %s" % fold(answer.get("message")))
        widgets = answer.get("result") or {}
        value = widgets.get("driven_handovers")
        if not isinstance(value, int):
            raise AssertionError("the widget reading carries no driven hand-over count: %s" % fold(json.dumps(answer)))
        return value

    @classmethod
    def viewport_dump(cls):
        path = os.path.join(ROOT, "build", "test-results", "t172-viewport-dump.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            os.remove(path)
        proc = run_cli("viewport_dump", "--output", path, "--model", MODEL, "--motion", MOTION)
        if proc.returncode != 0 or not os.path.isfile(path):
            raise AssertionError("the viewport dump did not run (rc=%d): %s" % (proc.returncode, fold(proc.stdout)))
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def test_the_asset_geometry_is_one_object_within_one_asset_version(self):
        first = self.readings["first"]
        second = self.readings["second"]
        self.assertEqual(first["asset_geometry_id"], second["asset_geometry_id"],
                         "two readings inside one asset version report two different asset geometries"
                         " (%s and %s): the shared object is not shared" % (first["asset_geometry_id"],
                                                                          second["asset_geometry_id"]))
        self.assertTrue(second["asset_geometry_reused"],
                        "the second reading inside one asset version says the asset geometry was not reused:"
                        " %s" % second["log_text"])

    def test_an_undo_hits_the_index_and_the_materials_and_invalidates_the_vertex_stream(self):
        before = self.readings["first"]
        edited = self.readings["after_the_edit"]
        undone = self.readings["after_the_undo"]
        self.assertNotEqual(before["identity"], edited["identity"],
                            "that edit did not move the batch identity at all: the arm below would spin on"
                            " nothing")
        self.assertEqual(before["asset_geometry_id"], undone["asset_geometry_id"],
                         "after an undo the batch points at another asset geometry (%s instead of %s): the"
                         " index stream and the material segments were rebuilt although the asset did not"
                         " change" % (undone["asset_geometry_id"], before["asset_geometry_id"]))
        self.assertTrue(undone["asset_geometry_reused"],
                        "after an undo the asset geometry was not reused: %s" % undone["log_text"])
        self.assertNotEqual(before["identity"], undone["identity"],
                            "the batch identity is the same before the edit and after the undo: the vertex"
                            " stream is not invalidated, so nothing has to be uploaded again")

    def test_another_motion_hits_the_index_and_the_materials(self):
        before = self.readings["first"]
        after = self.readings["after_another_motion"]
        self.assertEqual(before["asset_geometry_id"], after["asset_geometry_id"],
                         "after another motion the batch points at another asset geometry (%s instead of %s):"
                         " the same asset was read in again, so the index stream and the material segments"
                         " must hit" % (after["asset_geometry_id"], before["asset_geometry_id"]))
        self.assertTrue(after["asset_geometry_reused"],
                        "after another motion the asset geometry was not reused: %s" % after["log_text"])

    def test_another_model_is_another_asset_geometry(self):
        #   导入第二份模型是往池里追加：这一批此刻有两条实例，每一条各说一句。读的是会话说"当前模型"
        #   的那一条（product 自报 model_index），不是第 0 条。
        before = self.readings["first"]
        after = self.readings["after_another_model"]
        index = after.get("model_index")
        self.assertIsInstance(index, int, "the session names no current model: %s" % after["log_text"])
        self.assertEqual(after.get("instances"), len(after["geometries"]),
                         "the session says %r instance(s) and this batch names %d: %s"
                         % (after.get("instances"), len(after["geometries"]), after["log_text"]))
        current_id, current_reused = after["geometries"][index]
        self.assertNotEqual(before["asset_geometry_id"], current_id,
                            "after another model the batch still points at the same asset geometry (%s): the"
                            " index stream and the material segments of the new asset are the old ones"
                            % before["asset_geometry_id"])
        #   票 05 改过这一格：第二份资产的那一份几何是不是"新造的"由谁在两次读数之间装配过它决定
        #   （这次调用收尾的跟上会装配它一次），那是"装配了几次"的事实，不是"这份资产是谁的"。这一臂换成
        #   同一件事的唯一来源：第一份模型那份几何还是原来那一个对象、而且命中。
        first_id, first_reused = after["geometries"][0]
        self.assertEqual(first_id, before["asset_geometry_id"],
                         "after another model the first model's batch points at another asset geometry (%s"
                         " instead of %s): the same asset was read again, so its index stream and material"
                         " segments must hit" % (first_id, before["asset_geometry_id"]))
        self.assertTrue(first_reused,
                        "after another model the first model's asset geometry was not reused: %s"
                        % after["log_text"])

    def test_one_call_hands_over_exactly_one_picture(self):
        #   一段调用恰好一幅，靠的是结构：被驱动那一格只由最外层调用收尾的跟上喂，读数什么都不改，窗口不为它
        #   装配。这一条只在常驻拍关着的窗口上判（导出预览）—— 常驻拍自己也交画面，它一开这一格就数起两件事。
        answer = self.run_op("set_preview_export",
                             "mmdm.invoke_operator('set_preview', name='export')['data']\n"
                             "result = mmdm.invoke_operator('state')['data']\n")
        preview = (answer.get("result") or {}).get("preview")
        self.assertEqual(preview, EXPORT,
                         "this window is not in the export preview (%r), so a resident beat is running and this"
                         " cell counts two kinds of hand-over: %s" % (preview, json.dumps(answer.get("result"),
                                                                                          sort_keys=True)))
        before = self.driven_handovers()
        self.run_op("a_doing_call", "mmdm.invoke_operator('set_frame', frame=3)['data']")
        after = self.driven_handovers()
        self.assertEqual(hand_over_problems("one call that changed the session", before, after, 1), [],
                         "\n".join(hand_over_problems("one call that changed the session", before, after, 1)))
        before_a_reading = self.driven_handovers()
        self.appearance()
        after_a_reading = self.driven_handovers()
        self.assertEqual(hand_over_problems("one reading that changed nothing", before_a_reading,
                                            after_a_reading, 0), [],
                         "\n".join(hand_over_problems("one reading that changed nothing", before_a_reading,
                                                      after_a_reading, 0)))
        #   反证：把这两格写成"交了两幅"与"读数交了一幅"，同一条判定必须各红一次并点名那两个数。
        problems = hand_over_problems("one call that changed the session", before, after + 1, 1)
        self.assertTrue(problems, "a call that handed the picture over twice is still judged as exactly one =>"
                                  " this criterion spins on nothing")
        self.assertIn(str(after + 1), "\n".join(problems))
        problems = hand_over_problems("one reading that changed nothing", before_a_reading,
                                      after_a_reading + 1, 0)
        self.assertTrue(problems, "a reading that handed the picture over is still judged as handing nothing"
                                  " => this criterion spins on nothing")
        self.assertIn(str(after_a_reading + 1), "\n".join(problems))

    def test_the_accounting_still_reads_the_whole_stream(self):
        appearance = self.readings["first"]
        dump = self.dump
        self.assertRegex(str(appearance["identity"]), BATCH_IDENTITY,
                         "the batch identity text is not the eight cells it has always been: %r"
                         % appearance["identity"])
        instance = (dump.get("instances") or [{}])[0]
        self.assertEqual(appearance["vertices"], instance.get("vertex_count"),
                         "the appearance reading counts %r vertices, the dump counts %r: the vertex accounting"
                         " is no longer the whole stream" % (appearance["vertices"], instance.get("vertex_count")))
        self.assertEqual(appearance["indices"], instance.get("index_count"),
                         "the appearance reading counts %r indices, the dump counts %r: the index accounting"
                         " is no longer the whole stream" % (appearance["indices"], instance.get("index_count")))
        instances = dump.get("instances") or []
        whole_vertices = sum((one.get("vertex_count") or 0) for one in instances)
        whole_indices = sum((one.get("index_count") or 0) for one in instances)
        self.assertEqual(dump.get("vertex_bytes"), whole_vertices * VERTEX_STRIDE,
                         "the dump's vertex bytes are %r, expected the whole stream of every instance (%d bytes)"
                         % (dump.get("vertex_bytes"), whole_vertices * VERTEX_STRIDE))
        self.assertEqual(dump.get("index_bytes"), whole_indices * INDEX_STRIDE,
                         "the dump's index bytes are %r, expected the whole stream of every instance (%d bytes)"
                         % (dump.get("index_bytes"), whole_indices * INDEX_STRIDE))
        segments = instance.get("materials") or []
        offset = 0
        for segment in segments:
            self.assertEqual(segment.get("index_offset"), offset,
                             "the material segments are not one contiguous run per asset: %r" % segments)
            offset += segment.get("index_count") or 0
        self.assertEqual(offset, instance.get("index_count"),
                         "the material segments cover %r indices, the stream has %r" % (offset,
                                                                                      instance.get("index_count")))
        self.assertRegex(str(appearance["batch_sha256"]), HEX64,
                         "the appearance reading carries no content digest: %r" % appearance["batch_sha256"])


def pool_problems(first, last):
    """这一批顶点流写得下去而池子不新要一块：写次数要真的往前走，新分配的块不许变多。"""
    problems = []
    if last["writes"] <= first["writes"]:
        problems.append("the writes did not go on (%d -> %d): the criterion would spin on nothing"
                        % (first["writes"], last["writes"]))
    if last["allocations"] != first["allocations"]:
        problems.append("the pool asked for %d new vertex buffer(s) while it went from %d to %d write(s):"
                        " every beat that allocates the whole stream again is the cost this ticket took"
                        " away, and it must not come back"
                        % (last["allocations"] - first["allocations"], first["writes"], last["writes"]))
    return problems


class TheSessionNeverRewritesAHandedOutBufferTest(unittest.TestCase):
    """会话不许写它已经交出去的那块顶点流缓冲，而且那笔"每拍不重新分配"不能被请回来。

    射程：产品自报的三格（装配那条读数里的 vertex_buffer_writes、vertex_buffer_allocations、
    vertex_buffer_writes_on_a_held_buffer）。顶点流住在会话侧一小池缓冲上，池子只把没人拿着
    的那一块交出来写 —— 视口手里那份（已经交出去了）一个字都不许改。

    这一条走窗口那一条路（探针那串 op 每一条都交一次画面，视口于是真的拿着那一块）。
    不读源码，不读墙钟：拍数是产品自己报的那一格（vertex_buffer_writes），不是钟。

    前提（这一条自己开的）：顶点流只在姿态变了的那一拍才写（姿态没变就不必再蒙一次），
    所以"写次数往前走"这件事要靠真的换帧来造出来 —— 每一拍装配之前先换一帧。
    """

    OPS = ([call(name, **params) for name, params in door(MODEL, MOTION)]
           + [one for frame in (5, 6, 7, 8)
              for one in (call("set_frame", frame=frame), call("appearance"))])

    @classmethod
    def setUpClass(cls):
        proc = run_probe(*cls.OPS)
        cls.proc = proc
        cls.readings = []
        for index, step in sorted(steps(proc).items()):
            #  [STEP] 的 op 那一格现在是算子名（脚本那条路交的是算子名加参数）。
            if (step.get("op") or "") != "appearance":
                continue
            message = step.get("message") or ""
            cells = POOL_CELLS.search(message)
            if cells is None:
                raise AssertionError("the assembly reading names no vertex buffer cells: %s" % fold(message))
            cls.readings.append({"writes": int(cells.group("writes")),
                                 "allocations": int(cells.group("allocations")),
                                 "on_a_held_buffer": int(cells.group("on_a_held")),
                                 "message": message})

    def test_the_session_never_writes_a_buffer_somebody_else_holds(self):
        for reading in self.readings:
            self.assertEqual(reading["on_a_held_buffer"], 0,
                             "the session rewrote a vertex buffer that somebody else was holding %d time(s):"
                             " the batch that was handed over changes under the viewport's feet, and the"
                             " upload ledger then records bytes that belong to another beat"
                             % reading["on_a_held_buffer"])

    def test_the_pool_stays_warm_while_the_beats_go_on(self):
        problems = pool_problems(self.readings[0], self.readings[-1])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
