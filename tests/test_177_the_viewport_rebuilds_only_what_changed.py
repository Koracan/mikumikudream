#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10 削过：删了1 条只做反证（把索引计数改成 7 判它红）；留下的五条判的是没变的那三族不重建、变了的那一半（骨矩阵流）必须传，以及另一个后端每拍重建。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
票 05 改过一句：那一臂不再说"整条顶点流重传"，改成"没变的不重传、变了必须传"（见 expected() 那一段）。
"""
# WINDOW-MODULE: 本模块起窗口进程（上传账只有真窗口才有），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""视口那一侧按身份分别重建：索引流、材质段与世界线没变就不重建、不重传；静置顶点流只在资产换的那一刻传一次，
每拍那一半（骨矩阵流与形态权重）按实例的版本命中，变了才传。

射程：上传账那条具名读数自己报的那几格（这一拍新建了几个缓冲、传了多少字节、凭什么跳过），
加上批次身份文本里的那几个数（这一批带了多少顶点与索引）与整条流的字节。
不读源码，不读墙钟，不看这台机器有多忙。

接缝只有一条：真窗口上的那条上传账（无头那一份照旧具名拒绝：没有 RHI 就没有上传）。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door  # noqa: E402
from test_62_viewport_timeline_binding import (  # noqa: E402
    BATCH_NUMBERS,
    FIXTURE_MODEL,
    FIXTURE_MOTION,
    call,
    ledger_cells_of,
    run_probe,
    steps,
    text_of,
    viewports,
)

#   顶点流是八格 float（位置 / 法线 / uv），索引是四字节一个的整数：两条流的步长。
VERTEX_STRIDE = 32
INDEX_STRIDE = 4
#   这台样机自己声明了 4 根骨（产品那边一读就有；这里写死的是资产的事实，不是产品的中间量）。
FIXTURE_BONES = 4


#   这一族读的是产品自己印出来的格名：上传账那条读数里的名字就是这几个。
def cell_problems(cells, expected):
    problems = []
    for name, key in (("created vertex buffers", "created_vertex_buffers"),
                      ("created index buffers", "created_index_buffers"),
                      ("created material buffers", "created_material_buffers"),
                      ("created world-line buffers", "created_world_line_buffers"),
                      ("uploaded vertex bytes", "uploaded_vertex_bytes"),
                      ("uploaded index bytes", "uploaded_index_bytes"),
                      ("uploaded bone matrix bytes", "uploaded_bone_matrix_bytes")):
        got = int(cells[key])
        want = expected[key]
        if got != want:
            problems.append("the %s cell reads %d, expected %d" % (name, got, want))
    return problems


class TheViewportRebuildsOnlyWhatChangedTest(unittest.TestCase):
    """上传账自己报的那几格：没变的那三族不重建、不重传；顶点流在批次身份变了的那一拍才重传。"""

    #   探针不踢拍：每一条改会话的调用后面跟一条 beat_viewport 点名一张画面（老的那一脚现在写在脚本里），
    #   上传账读的就是换帧那一步之后的那一张。
    _WRITES = [call(operator, **params) for operator, params in door(FIXTURE_MODEL, FIXTURE_MOTION)]
    _WRITES += [call("set_frame", frame=5)]
    OPS = []
    for _op in _WRITES:
        OPS += [_op, call("beat_viewport")]
    LEDGER_OP = len(OPS)
    OPS.append(call("viewport_ledger"))

    @classmethod
    def setUpClass(cls):
        cls.d3d11 = cls.read_ledger(None)
        cls.other_backend = cls.read_ledger({"MMDM_VIEWPORT_BACKEND_NAME": "OpenGL"})

    @classmethod
    def read_ledger(cls, env):
        proc = run_probe(*cls.OPS, platform="windows", env=env or {})
        blob = text_of(proc)
        if proc.returncode != 0:
            raise AssertionError("the window probe did not run (rc=%d):\n%s" % (proc.returncode, blob))
        rows = steps(proc)
        views = viewports(proc)
        step = rows.get(cls.LEDGER_OP)
        viewport = views.get(cls.LEDGER_OP)
        if step is None or viewport is None:
            raise AssertionError("the probe printed no line for the ledger op:\n%s" % blob)
        cells = ledger_cells_of(step["message"])
        if cells is None:
            raise AssertionError("the upload ledger's answer carries none of the cells that say what this beat"
                                 " rebuilt:\n%s" % step["raw"])
        return {"step": step, "viewport": viewport, "cells": cells, "blob": blob,
                "steps": rows, "viewports": views}

    def whole_stream(self, reading):
        numbers = BATCH_NUMBERS.match(reading["viewport"]["upload_identity"])
        self.assertIsNotNone(numbers,
                             "the ledger's last identity is not a batch identity: %s" % reading["viewport"]["raw"])
        return {"instances": int(numbers.group("instances")),
                "vertices": int(numbers.group("vertices")) * VERTEX_STRIDE,
                "indices": int(numbers.group("indices")) * INDEX_STRIDE}

    def expected(self, reading, vertex_buffers):
        """这一拍该答什么：没变的一个字节也不重传，变了的那一半必须传。

        改形（票 05，按 docs/agents/test-disciplines.md §0.4）：原来这一格说"批次身份变了的那一拍把整条
        顶点流重传上去"（uploaded_vertex_bytes = 整条流）；票 10 把顶点流分成静置网格与骨矩阵流之后，同一句
        话落在真的一拍一变的骨矩阵流上（行数 × 64），静置那三族一个字节也不重传。为什么不是弱化：这一格
        原来证明的是"换了一拍就把该传的传上去"，现在两句都在（没变的 0、变了的整条），而"这一批没有省上传"
        由传出去的那一半自己说 —— 一次真正的上传仍是整条流的量。"""
        whole = self.whole_stream(reading)
        rows = (FIXTURE_BONES + 1) * whole["instances"]
        return {"created_vertex_buffers": vertex_buffers,
                "created_index_buffers": 0,
                "created_material_buffers": 0,
                "created_world_line_buffers": 0,
                "uploaded_vertex_bytes": 0,
                "uploaded_index_bytes": 0,
                "uploaded_bone_matrix_bytes": rows * 64}

    def changed_beat(self, reading):
        """这一跑里批次身份（产品自报的 conclusion_batch_sha256）与上一拍不同的那一拍（最后一个这样的一拍）。

        上传账只答缓存里最后一拍的 facts，而那最后一拍不一定是身份变的那一拍（一次重画可以合法地再记
        一拍缓存命中）；这里按产品自己报的批摘要找出身份真的换了的那一拍。
        """
        views = reading["viewports"]
        indices = sorted(views)
        changed = None
        for position in range(1, len(indices)):
            previous = views[indices[position - 1]].get("conclusion_batch_sha256")
            current = views[indices[position]].get("conclusion_batch_sha256")
            if previous in (None, "-") or current in (None, "-"):
                continue
            if current != previous:
                changed = indices[position]
        return changed

    def assert_a_beat_after_the_first_one(self, reading):
        uploads = int(reading["viewport"]["uploads"])
        self.assertGreaterEqual(uploads, 3,
                                "this run uploaded %d time(s): the record the ledger answers has to be a beat"
                                " AFTER the first one that carried the geometry, otherwise those cells would"
                                " answer that first beat and not the beat after it" % uploads)

    def test_the_index_stream_that_did_not_change_is_not_rebuilt_and_not_retransferred(self):
        reading = self.d3d11
        self.assert_a_beat_after_the_first_one(reading)
        self.assertEqual(int(reading["cells"]["created_index_buffers"]), 0,
                         "the index stream did not change between the two beats, yet %d index buffer(s) were"
                         " created: the index stream was rebuilt for nothing"
                         % int(reading["cells"]["created_index_buffers"]))
        self.assertEqual(int(reading["cells"]["uploaded_index_bytes"]), 0,
                         "the index stream did not change between the two beats, yet %d index byte(s) were"
                         " transferred: it was re-transmitted for nothing"
                         % int(reading["cells"]["uploaded_index_bytes"]))

    def test_the_material_segments_that_did_not_change_are_not_rebuilt(self):
        reading = self.d3d11
        self.assert_a_beat_after_the_first_one(reading)
        self.assertEqual(int(reading["cells"]["created_material_buffers"]), 0,
                         "the material segments did not change between the two beats, yet the material family"
                         " was rebuilt %d time(s)" % int(reading["cells"]["created_material_buffers"]))

    def test_the_world_lines_that_did_not_change_are_not_rebuilt(self):
        reading = self.d3d11
        self.assert_a_beat_after_the_first_one(reading)
        self.assertEqual(int(reading["cells"]["created_world_line_buffers"]), 0,
                         "the grid and the axes did not change between the two beats, yet the world-line buffer"
                         " was built %d time(s)" % int(reading["cells"]["created_world_line_buffers"]))

    def test_the_per_beat_half_is_uploaded_when_the_batch_identity_changed(self):
        """改了哪一句：原来这一臂判"批次身份变了那一拍把整条顶点流重传"（uploaded_vertex_bytes = 整条流）。
        票 10 之后顶点流分成两半，票 05 之后每一份实例各答各的"变了没有"，于是这一臂判的是那两句：
        没变的不重传（静置顶点流、索引流一个字节也不传），变了必须传（这一拍的骨矩阵流，行数 x 64）。
        不是弱化：这一臂原来证明的是"换了一拍就把该重传的传上去"，现在两句都在，而且加了一条原来没有的：
        换了拍之后静置那一半一个字节都没动。

        这一批没有省上传：一次真正的上传仍是整条流的量（静置网格按资产整条传、骨矩阵流按实例整条传，
        没有一次上传是半条流）。下面那一格 upload_vertex_bytes 说的是"这一批带着多少顶点字节"，不是
        "传了多少"；传了多少由上传账那几格说。"""
        reading = self.d3d11
        beat = self.changed_beat(reading)
        self.assertIsNotNone(
            beat,
            "this run has no beat whose batch identity changed: every [VIEWPORT] line carries the same"
            " conclusion_batch_sha256, so this criterion would judge a beat that did not change the batch:\n%s"
            % reading["blob"])
        change = reading["viewports"][beat]
        whole = self.whole_stream({"viewport": change})
        #   那一半读得成"行数 x 64"：行数由产品自己报，字节数与它对得上才算数。
        rows = int(change["upload_bone_matrix_rows"])
        self.assertGreater(rows, 0, "op #%d transferred no bone matrix row at all" % beat)
        self.assertEqual(int(change["upload_bone_matrix_bytes"]), rows * 64,
                         "the beat whose batch identity changed (op #%d) transferred %s byte(s) of bone matrices"
                         " and %d row(s): that half is rows x 64 = %d"
                         % (beat, change["upload_bone_matrix_bytes"], rows, rows * 64))
        self.assertEqual(rows, (FIXTURE_BONES + 1) * whole["instances"],
                         "the beat carries %d bone matrix row(s), expected (%d bones + 1) x %d instance(s)"
                         % (rows, FIXTURE_BONES, whole["instances"]))
        self.assertEqual(int(change["upload_vertex_bytes"]), whole["vertices"],
                         "the [VIEWPORT] upload_vertex_bytes cell of op #%d reads %s; that cell is the whole vertex"
                         " stream the batch carries (it is not what was transferred), and this batch carries %d"
                         " byte(s): this batch did not upload part of a stream, it saved the re-skinning and the"
                         " writing, not the bytes" % (beat, change["upload_vertex_bytes"], whole["vertices"]))
        ledger = reading["viewport"]
        cells = reading["cells"]
        self.assertEqual(int(cells["uploaded_vertex_bytes"]), 0,
                         "the upload ledger says %s vertex byte(s) really went up on that beat: the still mesh"
                         " belongs to the asset, so a change of beat must not re-send it"
                         % cells["uploaded_vertex_bytes"])
        #   最后那一条上传记录仍是身份变了的那一拍时，这一拍该答什么由 expected() 说全套：
        #   没变的那三族与静置顶点流一个字节也不传，变了的那一半整条传（行数 x 64）。
        if (int(ledger["uploads"]) == int(change["uploads"])
                and ledger["upload_identity"] == change["upload_identity"]):
            problems = cell_problems(cells, self.expected(reading, 0))
            self.assertEqual(problems, [], "\n".join(problems) + "\n" + ledger["raw"])
        print("[T177-upload] the beat whose batch identity changed is op #%d: identity=%s batch=%s"
              " upload_bone_matrix_bytes=%s (%d rows of 64); the batch's whole vertex stream %s; uploads %s -> %s"
              % (beat, change["upload_identity"], change["conclusion_batch_sha256"],
                 change["upload_bone_matrix_bytes"], rows, change["upload_vertex_bytes"], change["uploads"],
                 ledger["uploads"]))

    def test_a_backend_that_is_not_direct3d11_creates_the_beat_buffer_again_every_beat(self):
        """反例臂：后端判断报出别的名字（产品已有那一格）时，每拍那一半的缓冲必须每拍重建。

        改形：原来判的是顶点缓冲（那时整条顶点流都是每拍那一半）；顶点流进了资产那一半之后，
        同一条前提落在骨矩阵缓冲上（它才是现在每拍重传的那两格），而顶点缓冲在后端说谎的那一臂上
        依旧只建一次 —— 加这一条是要它别跟着一起重建。"""
        reading = self.other_backend
        self.assert_a_beat_after_the_first_one(reading)
        whole = self.whole_stream(reading)
        self.assertEqual(int(reading["cells"]["created_bone_matrix_buffers"]), 2 * whole["instances"],
                         "the backend judgment reported a backend that is not Direct3D11, so the two per-beat"
                         " buffers (bone matrices and morph weights) have to be created again on every beat:"
                         " the cells read %d, expected %d"
                         % (int(reading["cells"]["created_bone_matrix_buffers"]), 2 * whole["instances"]))
        self.assertGreater(int(reading["cells"]["uploaded_bone_matrix_bytes"]), 0,
                           "that beat transferred no bone matrix byte at all")
        self.assertEqual(int(reading["cells"]["created_vertex_buffers"]), 0,
                         "the still mesh is already resident (the asset geometry did not change), yet %d vertex"
                         " buffer(s) were created again" % int(reading["cells"]["created_vertex_buffers"]))
        self.assertEqual(int(self.d3d11["cells"]["created_vertex_buffers"]), 0,
                         "on Direct3D11 the vertex buffer is reused (the capacity did not change), so the"
                         " created count reads %d" % int(self.d3d11["cells"]["created_vertex_buffers"]))
        self.assertEqual(int(self.d3d11["cells"]["created_bone_matrix_buffers"]), 0,
                         "on Direct3D11 the per-beat buffers are reused (the capacity did not change), so the"
                         " created count reads %d" % int(self.d3d11["cells"]["created_bone_matrix_buffers"]))

if __name__ == "__main__":
    unittest.main(verbosity=2)
