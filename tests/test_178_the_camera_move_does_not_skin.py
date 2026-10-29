#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10 削过：删了1 条只做反证（把 skin_count 改成 3）；留下的五条判的是转视角不蒙皮、开关网格只重建世界线、换帧与撤销回到整趟，以及 MMDM_VIEWPORT_POSE_IDENTITY=stuck 那一臂。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
票 15a 改过：反证的判词不再按 "skin count" / "batch digest" 两句判，改成读那两格本身（skin_count 是 0、这一拍的 conclusion_batch_sha256 仍是换帧那一份）。
"""
# WINDOW-MODULE: 本模块起真窗口（上传账只有真窗口才有），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""转视角不再重蒙皮：姿态没变的那一拍不蒙皮、不重写顶点流，只换相机与叠加层。

射程：真窗口上那条上传账自己报的几格（这一拍新建了几个缓冲、传了多少顶点字节、蒙皮几次、
凭什么跳过），加上那一批的字节摘要与相机摘要。不读源码，不读墙钟，不看这台机器有多忙。

四条会失败的路径：

一，转视角之后的那一拍：上传的顶点字节是 0、蒙皮次数是 0，而相机摘要真的变了（画面确实重画了）。
二，开关网格只重建世界线：顶点那一侧与索引那一侧都不动。
三，姿态一变（下一帧）立刻回到整趟：顶点字节是整条流、蒙皮次数不为 0、字节摘要真的变了。
四，反证：把姿态身份恒等成"没变"（$MMDM_VIEWPORT_POSE_IDENTITY=stuck），画面必须停住 ——
   那一条判据在那一臂上必须红，而且要点名它判的是哪一格、期望什么、实际拿到什么。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_62_viewport_timeline_binding import (  # noqa: E402
    BATCH_NUMBERS,
    call,
    ledger_cells_of,
    run_probe,
    steps,
    text_of,
    viewports,
)
from door_support import door  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
#   顶点流是八格 float（位置 / 法线 / uv）：整条流的字节。
VERTEX_STRIDE = 32

def the_door(model, motion):
    return [call(name, **params) for name, params in door(model, motion)]


#   这一串 op 就是这个模块的现场：一次转视角、一次开关网格、一次换帧，每一步后面跟一次上传账。
OPS = the_door(FIXTURE_MODEL, FIXTURE_MOTION) + [
       call("set_frame", frame=5),
       call("move_camera", gesture="orbit", dx=30, dy=0),
       call("viewport_ledger"),
       call("render_display", grid="off"),
       call("viewport_ledger"),
       call("set_frame", frame=9),
       call("viewport_ledger"),
       call("select_bone", index=1),
       call("edit_pose", component="pz", value=2),
       call("undo"),
       call("viewport_ledger")]
FRAME_OP = 3
CAMERA_OP = 4
GRID_OP = 6
POSE_OP = 8
EDIT_OP = 11
UNDO_OP = 12
CAMERA_LEDGER = 5
GRID_LEDGER = 7
POSE_LEDGER = 9
UNDO_LEDGER = 13
STUCK_ENV = "MMDM_VIEWPORT_POSE_IDENTITY"

SKIN_COUNT = re.compile(r"skin_count=(?P<count>\d+)")


def skin_count_of(message):
    """上传账那句话里的蒙皮次数：装配自己数的那一格，跟着它交下来的那一批走。

    姿态没变的那一拍不交新的一批，所以它读的仍是手上那一批的数；换了相机的那
    一拍交上去的是一份重新装配过的批次，它蒙了几次就读几次 —— 这一条判的正是那一批。"""
    match = SKIN_COUNT.search(message or "")
    if match is None:
        return None
    return int(match.group("count"))


def whole_stream_bytes(viewport):
    """这一批的整条顶点流有多少字节（批次身份里的顶点个数 × 顶点流的步长）。"""
    numbers = BATCH_NUMBERS.match(viewport["upload_identity"])
    if numbers is None:
        return None
    return int(numbers.group("vertices")) * VERTEX_STRIDE


def cells_of(step):
    return ledger_cells_of(step["message"])


def camera_move_problems(cells, skin, before, after):
    """转视角之后的那一拍该答什么：顶点字节 0、蒙皮次数 0，而相机真的动了、画面真的重画了。"""
    problems = []
    if cells is None:
        return ["the upload ledger's answer carries none of the cells that say what this beat rebuilt"]
    if skin is None:
        problems.append("the ledger's answer carries no skin count: the reading does not say how many times"
                        " the assembly skinned this beat")
    elif skin != 0:
        problems.append("the skin count reads %d, expected 0: the pose did not change, so the assembly must"
                        " not skin a single vertex this beat" % skin)
    if int(cells.get("uploaded_bone_matrix_rows") or 0) != 0:
        problems.append("the uploaded bone matrix rows read %s, expected 0: the pose did not change, so this beat's"
                        " bone matrix stream is already on the device" % cells.get("uploaded_bone_matrix_rows"))
    if int(cells["uploaded_vertex_bytes"]) != 0:
        problems.append("the uploaded vertex bytes read %d, expected 0: the pose did not change, so those bytes"
                        " are already on the device and none of them may be transferred again"
                        % int(cells["uploaded_vertex_bytes"]))
    if int(cells["created_vertex_buffers"]) != 0:
        problems.append("the created vertex buffers read %d, expected 0: the vertex stream hit, so no buffer"
                        " may be built for it" % int(cells["created_vertex_buffers"]))
    if before["camera"] == after["camera"]:
        problems.append("the camera digest did not change (%s before and after the camera move): the picture was"
                        " not redrawn, so this beat proves nothing" % before["camera"])
    if int(after["uploads"]) <= int(before["uploads"]):
        problems.append("the upload count did not grow (%s before, %s after the camera move): the camera move"
                        " did not put a new batch on the device"
                        % (before["uploads"], after["uploads"]))
    return problems


def grid_problems(cells, skin):
    """开关网格只重建世界线：顶点那一侧与索引那一侧都不动。"""
    problems = []
    if cells is None:
        return ["the upload ledger's answer carries none of the cells that say what this beat rebuilt"]
    wanted = {"created_vertex_buffers": 0, "created_index_buffers": 0,
              "created_material_buffers": 0, "created_world_line_buffers": 1,
              "uploaded_vertex_bytes": 0, "uploaded_index_bytes": 0,
              "uploaded_bone_matrix_bytes": 0, "uploaded_bone_matrix_rows": 0}
    for name, key in (("created vertex buffers", "created_vertex_buffers"),
                      ("created index buffers", "created_index_buffers"),
                      ("created material buffers", "created_material_buffers"),
                      ("created world-line buffers", "created_world_line_buffers"),
                      ("uploaded vertex bytes", "uploaded_vertex_bytes"),
                      ("uploaded index bytes", "uploaded_index_bytes"),
                      ("uploaded bone matrix bytes", "uploaded_bone_matrix_bytes"),
                      ("uploaded bone matrix rows", "uploaded_bone_matrix_rows")):
        got = int(cells[key])
        if got != wanted[key]:
            problems.append("the %s cell reads %d, expected %d: only the world lines may move when the grid"
                            " switch moves" % (name, got, wanted[key]))
    if skin is None:
        problems.append("the ledger's answer carries no skin count: the reading does not say how many times"
                        " the assembly skinned this beat")
    elif skin != 0:
        problems.append("the skin count reads %d, expected 0: the grid switch is not a pose change, so the"
                        " assembly must not skin a single vertex" % skin)
    return problems


def full_pass_problems(cells, skin, whole):
    """姿态变了的那一拍立刻回到整趟：这一拍的骨矩阵流整条重传、蒙皮真的发生了，而静置网格一个字节也不动。

    改形的理由（本票）：原来这里判"整条顶点流又传了一遍"（uploaded_vertex_bytes = 整条流）。顶点流
    进了资产那一半之后，"整趟"这个词落在每拍那一半上：骨矩阵流整条重传（行数 = 骨数 + 1，字节 =
    行数 × 64），而静置顶点流交给 GPU 的字节是 0。不是弱化：换的是"哪一半在这时候动"，而且加了一条原来
    没有的（换了姿态之后资产那一半一个字节都没动），另外 whole 那一格仍旧要求批次身份里还带着整条静置流。
    """
    problems = []
    if cells is None:
        return ["the upload ledger's answer carries none of the cells that say what this beat rebuilt"]
    if whole is None:
        return ["the ledger's last identity is not a batch identity, so the still vertex stream is unknown"]
    if int(cells["uploaded_vertex_bytes"]) != 0:
        problems.append("the uploaded vertex bytes read %d, expected 0: the still mesh belongs to the asset, so a"
                        " pose change must not send it again" % int(cells["uploaded_vertex_bytes"]))
    rows = int(cells.get("uploaded_bone_matrix_rows") or 0)
    if rows <= 0:
        problems.append("the uploaded bone matrix rows read %d: a pose change has to send this beat's bone matrix"
                        " stream again" % rows)
    elif int(cells["uploaded_bone_matrix_bytes"]) != rows * 64:
        problems.append("the uploaded bone matrix bytes read %s for %d row(s): that half is rows x 64 = %d"
                        % (cells["uploaded_bone_matrix_bytes"], rows, rows * 64))
    if skin is None:
        problems.append("the ledger's answer carries no skin count: the reading does not say how many times"
                        " the assembly skinned this beat")
    elif skin <= 0:
        problems.append("the skin count reads %d, expected more than 0: the pose changed, so the assembly has to"
                        " skin it again" % skin)
    return problems


def pose_change_problems(cells, skin, before, after, whole):
    """姿态一变（下一帧）立刻回到整趟，而且画面真的跟着动了。"""
    problems = full_pass_problems(cells, skin, whole)
    if before["conclusion_batch_sha256"] == after["conclusion_batch_sha256"]:
        problems.append("the batch digest did not change (%s before and after the frame change): the picture is"
                        " frozen on the old pose" % before["conclusion_batch_sha256"])
    return problems


class TheCameraMoveDoesNotSkinTest(unittest.TestCase):
    """姿态没变的那一拍：相机动了，画面重画了，而顶点那一侧一个字节也没有动。"""

    @classmethod
    def setUpClass(cls):
        cls.plain = cls.read_run(None)
        cls.stuck = cls.read_run({STUCK_ENV: "stuck"})

    @classmethod
    def read_run(cls, env):
        proc = run_probe(*OPS, platform="windows", env=env or {})
        blob = text_of(proc)
        if proc.returncode != 0:
            raise AssertionError("the window probe did not run (rc=%d):\n%s" % (proc.returncode, blob))
        rows = steps(proc)
        views = viewports(proc)
        for index in (CAMERA_LEDGER, GRID_LEDGER, POSE_LEDGER, UNDO_LEDGER):
            if index not in rows:
                raise AssertionError("the probe printed no [STEP] line for op #%d:\n%s" % (index, blob))
            if index not in views:
                raise AssertionError("the probe printed no [VIEWPORT] line for op #%d:\n%s" % (index, blob))
        return {"proc": proc, "blob": blob, "steps": rows, "viewports": views}

    def cells(self, run, index):
        return cells_of(run["steps"][index])

    def skin(self, run, index):
        return skin_count_of(run["steps"][index]["message"])

    def test_the_camera_move_neither_skins_nor_retransfers_the_vertex_stream(self):
        run = self.plain
        problems = camera_move_problems(self.cells(run, CAMERA_LEDGER), self.skin(run, CAMERA_LEDGER),
                                       run["viewports"][FRAME_OP], run["viewports"][CAMERA_OP])
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["steps"][CAMERA_LEDGER]["raw"])

    def test_toggling_the_grid_rebuilds_only_the_world_lines(self):
        run = self.plain
        problems = grid_problems(self.cells(run, GRID_LEDGER), self.skin(run, GRID_LEDGER))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["steps"][GRID_LEDGER]["raw"])

    def test_a_pose_change_goes_straight_back_to_the_full_pass(self):
        run = self.plain
        whole = whole_stream_bytes(run["viewports"][POSE_OP])
        problems = pose_change_problems(self.cells(run, POSE_LEDGER), self.skin(run, POSE_LEDGER),
                                        run["viewports"][FRAME_OP], run["viewports"][POSE_OP], whole)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["steps"][POSE_LEDGER]["raw"])

    def test_an_undo_goes_straight_back_to_the_full_pass_and_restores_the_picture(self):
        """撤销是另一种姿态变化：编辑版本动了，那一拍立刻回到整趟，画面回到撤销前的那一份。"""
        run = self.plain
        whole = whole_stream_bytes(run["viewports"][UNDO_OP])
        problems = full_pass_problems(self.cells(run, UNDO_LEDGER), self.skin(run, UNDO_LEDGER), whole)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["steps"][UNDO_LEDGER]["raw"])
        self.assertEqual(run["viewports"][UNDO_OP]["conclusion_batch_sha256"],
                         run["viewports"][POSE_OP]["conclusion_batch_sha256"],
                         "the undo did not bring back the very bytes of the frame before the edit:\n%s"
                         % run["viewports"][UNDO_OP]["raw"])

    def test_the_stuck_pose_identity_freezes_the_picture_and_names_what_it_judged(self):
        """反证：姿态身份恒等成"没变"时，那一条判据必须红，而且要说出它判的是哪一格。"""
        run = self.stuck
        whole = whole_stream_bytes(run["viewports"][POSE_OP])
        problems = pose_change_problems(self.cells(run, POSE_LEDGER), self.skin(run, POSE_LEDGER),
                                        run["viewports"][FRAME_OP], run["viewports"][POSE_OP], whole)
        self.assertTrue(problems,
                        "the pose identity was held still and the picture did not freeze: this criterion cannot"
                        " see a frozen picture, so its green means nothing")
        self.assertEqual(self.skin(run, POSE_LEDGER), 0,
                         "the beat after a pose change skinned under a stuck identity: the picture did not"
                         " freeze, so this counter-proof measures nothing\n%s" % run["steps"][POSE_LEDGER]["raw"])
        self.assertEqual(run["viewports"][POSE_OP]["conclusion_batch_sha256"],
                         run["viewports"][FRAME_OP]["conclusion_batch_sha256"],
                         "the batch digest moved on the pose change although the identity was held still (the"
                         " picture was redrawn)\n%s" % run["viewports"][POSE_OP]["raw"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
