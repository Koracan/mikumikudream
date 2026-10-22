#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（上传账只有真窗口才有），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""视口那一侧按身份分别重建：索引流、材质段与世界线没变就不重建、不重传；顶点流在批次身份变了的那一拍才重传。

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


def cell_problems(cells, expected):
    problems = []
    for name, key in (("created vertex buffers", "vertex_buffers"),
                      ("created index buffers", "index_buffers"),
                      ("created material buffers", "material_buffers"),
                      ("created world-line buffers", "world_line_buffers"),
                      ("uploaded vertex bytes", "vertex_bytes"),
                      ("uploaded index bytes", "index_bytes")):
        got = int(cells[key])
        want = expected[key]
        if got != want:
            problems.append("the %s cell reads %d, expected %d" % (name, got, want))
    return problems


class TheViewportRebuildsOnlyWhatChangedTest(unittest.TestCase):
    """上传账自己报的那几格：没变的那三族不重建、不重传；顶点流在批次身份变了的那一拍才重传。"""

    OPS = [call("open_model", path=FIXTURE_MODEL), call("open_motion", path=FIXTURE_MOTION),
           call("set_frame", frame=5), call("viewport_ledger")]
    LEDGER_OP = 3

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
        step = steps(proc).get(cls.LEDGER_OP)
        viewport = viewports(proc).get(cls.LEDGER_OP)
        if step is None or viewport is None:
            raise AssertionError("the probe printed no line for the ledger op:\n%s" % blob)
        cells = ledger_cells_of(step["message"])
        if cells is None:
            raise AssertionError("the upload ledger's answer carries none of the cells that say what this beat"
                                 " rebuilt:\n%s" % step["raw"])
        return {"step": step, "viewport": viewport, "cells": cells, "blob": blob}

    def whole_stream(self, reading):
        numbers = BATCH_NUMBERS.match(reading["viewport"]["upload_identity"])
        self.assertIsNotNone(numbers,
                             "the ledger's last identity is not a batch identity: %s" % reading["viewport"]["raw"])
        return {"instances": int(numbers.group("instances")),
                "vertices": int(numbers.group("vertices")) * VERTEX_STRIDE,
                "indices": int(numbers.group("indices")) * INDEX_STRIDE}

    def expected(self, reading, vertex_buffers):
        """这一拍该答什么：没变的那三族不重建、不重传；批次身份变了的那一拍把整条顶点流重传上去。"""
        whole = self.whole_stream(reading)
        return {"vertex_buffers": vertex_buffers,
                "index_buffers": 0,
                "material_buffers": 0,
                "world_line_buffers": 0,
                "vertex_bytes": whole["vertices"],
                "index_bytes": 0}

    def assert_a_beat_after_the_first_one(self, reading):
        uploads = int(reading["viewport"]["uploads"])
        self.assertGreaterEqual(uploads, 3,
                                "this run uploaded %d time(s): the record the ledger answers has to be a beat"
                                " AFTER the first one that carried the geometry, otherwise those cells would"
                                " answer that first beat and not the beat after it" % uploads)

    def test_the_index_stream_that_did_not_change_is_not_rebuilt_and_not_retransferred(self):
        reading = self.d3d11
        self.assert_a_beat_after_the_first_one(reading)
        self.assertEqual(int(reading["cells"]["index_buffers"]), 0,
                         "the index stream did not change between the two beats, yet %d index buffer(s) were"
                         " created: the index stream was rebuilt for nothing"
                         % int(reading["cells"]["index_buffers"]))
        self.assertEqual(int(reading["cells"]["index_bytes"]), 0,
                         "the index stream did not change between the two beats, yet %d index byte(s) were"
                         " transferred: it was re-transmitted for nothing"
                         % int(reading["cells"]["index_bytes"]))

    def test_the_material_segments_that_did_not_change_are_not_rebuilt(self):
        reading = self.d3d11
        self.assert_a_beat_after_the_first_one(reading)
        self.assertEqual(int(reading["cells"]["material_buffers"]), 0,
                         "the material segments did not change between the two beats, yet the material family"
                         " was rebuilt %d time(s)" % int(reading["cells"]["material_buffers"]))

    def test_the_world_lines_that_did_not_change_are_not_rebuilt(self):
        reading = self.d3d11
        self.assert_a_beat_after_the_first_one(reading)
        self.assertEqual(int(reading["cells"]["world_line_buffers"]), 0,
                         "the grid and the axes did not change between the two beats, yet the world-line buffer"
                         " was built %d time(s)" % int(reading["cells"]["world_line_buffers"]))

    def test_the_vertex_stream_is_uploaded_when_the_batch_identity_changed(self):
        reading = self.d3d11
        whole = self.whole_stream(reading)
        self.assertEqual(int(reading["cells"]["vertex_bytes"]), whole["vertices"],
                         "the vertex stream was transferred %d byte(s), expected the whole stream (%d bytes):"
                         " the accounting must not become the updated part"
                         % (int(reading["cells"]["vertex_bytes"]), whole["vertices"]))
        self.assertEqual(int(reading["viewport"]["upload_vertex_bytes"]), whole["vertices"],
                         "the whole-stream cell reads %s byte(s), expected %d: the batch still carries the whole"
                         " vertex stream" % (reading["viewport"]["upload_vertex_bytes"], whole["vertices"]))
        self.assertGreater(int(reading["cells"]["vertex_bytes"]), 0,
                         "no vertex byte was transferred at all: the batch identity changed, so the whole vertex"
                         " stream has to go up again")

    def test_a_backend_that_is_not_direct3d11_creates_the_vertex_buffer_again_every_beat(self):
        """反例臂：后端判断报出别的名字（产品已有那一格）时，新建数必须回到每拍 1。"""
        reading = self.other_backend
        self.assert_a_beat_after_the_first_one(reading)
        whole = self.whole_stream(reading)
        self.assertEqual(int(reading["cells"]["vertex_buffers"]), whole["instances"],
                         "the backend judgment reported a backend that is not Direct3D11, so the vertex buffer"
                         " has to be created again on every beat: the cells read %d, expected %d"
                         % (int(reading["cells"]["vertex_buffers"]), whole["instances"]))
        self.assertEqual(int(reading["cells"]["vertex_bytes"]), whole["vertices"],
                         "the whole vertex stream must still be transferred on that backend: %d byte(s),"
                         " expected %d" % (int(reading["cells"]["vertex_bytes"]), whole["vertices"]))
        self.assertEqual(int(self.d3d11["cells"]["vertex_buffers"]), 0,
                         "on Direct3D11 the vertex buffer is reused (the capacity did not change), so the"
                         " created count reads %d" % int(self.d3d11["cells"]["vertex_buffers"]))

    def test_a_wrong_number_in_the_cells_is_red_and_names_the_number(self):
        reading = self.d3d11
        expected = self.expected(reading, 0)
        doctored = re.sub(r"created_index_buffers=\d+", "created_index_buffers=7", reading["step"]["message"])
        self.assertNotEqual(doctored, reading["step"]["message"],
                            "the doctored reading is the very same reading: nothing was filled wrong")
        problems = cell_problems(ledger_cells_of(doctored), expected)
        self.assertTrue(problems, "a cell that reads 7 instead of the number of buffers this beat really created"
                              " is green: this criterion cannot see a wrong number")
        self.assertIn("7", " ".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
