#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：同一个尺寸下连要五张图，设备、目标与管线各建一次，静态几何只传一次。

判的是产品自己报出来的四格（render_frame 的答案行里的 devices / targets / pipelines /
static_geometry_uploads），以及盘上那五张 PNG 的字节与尺寸。四格说的是这台宿主的一生，不是这一张的：
它们是宿主手里那一份离屏设备自己的账。

一、一个真显示窗口、一份会话，同一个尺寸连要五张图：每一张的答案里那四格都是 1；
   五张图逐字节相同（命中不换画面），而且五张的尺寸是同一对。
二、这不是"第一张就报 1、后面几格涨"：每一张都读一次，五张一起判，涨一张就点名是第几张、哪一格。

判不了什么

- 判不了"变快了"：没有一处取钟，也没有一处把时长交给超时参数；这一票判的是计数。
- 判不了两个渲染器之间的差异，也判不了窗口那条视口路径（它有自己的一整套资源）。
- 判不了同进程两套设备并存的真实代价：那要靠跑，本批不跑。
- 反证（把设备换回"每张新建"）不在这里：产品和它的注入开关住在 295，同一条判定函数在那边被
  喂成红色。
"""
# WINDOW-MODULE: 离屏的 gpu 只在有显示的窗口进程里画得出来（离屏平台拿不到 RHI，选 gpu 是具名拒绝），
#   所以本模块起一个真显示窗口，在它自己的控制端口上要图；它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold  # noqa: E402
from door_support import door_script  # noqa: E402
from test_28_gui_screenshot import png_ihdr  # noqa: E402

import hashing  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t293-offscreen-keeps-its-device")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
FRAME = 5
#: 同一个尺寸下要几张图：五张是票面点的数，多一张只把同一条判据拉长。
PICTURES = 5
GPU = "gpu"

#: 产品自报的那四格：这一台宿主为这些图建过几次设备 / 目标 / 管线，资产几何真的传上设备过几张。
CELLS = ("devices", "targets", "pipelines", "static_geometry_uploads")
CELL = re.compile(r"\b(devices|targets|pipelines|static_geometry_uploads)=(\d+)")
SIZE = re.compile(r"\bwidth=(\d+) height=(\d+)")
#: 同一个尺寸下连要图该长什么样：设备、目标与管线各建一次，资产几何只传一次。
ONE_EACH = {"devices": 1, "targets": 1, "pipelines": 1, "static_geometry_uploads": 1}


def render_line_of(answer, label):
    """这一条答案里那行 render_frame 的读数（没有它 = 被判的东西不在答案里）。"""
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return body
    raise AssertionError("%s: the answer carries no render_frame line at all, so the four counts below are"
                         " not there to read: %s" % (label, fold(str((answer or {}).get("text")), 700)))


def counts_of(answer, label):
    """那一行里那四格：名字到值（缺一格 = 仪器坏了，不是这一格没有）。"""
    line = render_line_of(answer, label)
    found = {name: int(value) for name, value in CELL.findall(line)}
    missing = [name for name in CELLS if name not in found]
    if missing:
        raise AssertionError("%s: the render_frame line carries no %s cell; this module reads those four by"
                             " name, so a renamed or dropped cell is the INSTRUMENT broken, not the product:"
                             "\n%s" % (label, ", ".join(missing), line))
    return found


def size_of(answer, label):
    found = SIZE.search(render_line_of(answer, label))
    if found is None:
        raise AssertionError("%s: the render_frame line names no picture size: %s"
                             % (label, render_line_of(answer, label)))
    return int(found.group(1)), int(found.group(2))


def count_problems(label, counts, expected):
    """那四格各自与期望比：不一致就点名判什么 / 期望多少 / 实际拿到多少。"""
    problems = []
    for name in CELLS:
        if name not in counts:
            problems.append("%s: the reading carries no %s cell at all (it reads %r)"
                            % (label, name, counts))
            continue
        if int(counts[name]) != int(expected[name]):
            problems.append("%s: the %s cell reads %d, expected %d (the reading is %r)"
                            % (label, name, int(counts[name]), int(expected[name]), counts))
    return problems


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_operator(port, name, params):
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params)})


class TheFivePicturesOfOneSizeBuildTheDeviceOnceTest(unittest.TestCase):
    """一个真显示窗口、一份会话：同一个尺寸连要五张图，四格一次都不涨。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t293-pictures", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + door_script(MODEL, MOTION)
                                    + "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME})
        if not (loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(str(loaded), 700))
        turned = run_operator(cls.port, "render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so each picture would"
                                 " carry the grid and the axes: %s" % fold(str(turned), 700))
        cls.pictures = []
        for index in range(PICTURES):
            path = out_path("the-same-size-%d.png" % index)
            if os.path.isfile(path):
                os.remove(path)
            answer = run_operator(cls.port, "render_frame", {"output": path, "device": GPU})
            cls.pictures.append({"answer": answer, "path": path})

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def answered(self, index, picture):
        answer = picture["answer"]
        self.assertEqual(answer.get("exit_code"), 0,
                         "picture #%d was not drawn at all: %s" % (index, fold(str(answer), 700)))
        self.assertTrue(os.path.isfile(picture["path"]),
                        "picture #%d is not on disk: %s" % (index, picture["path"]))
        return answer

    def test_every_picture_of_that_size_reports_one_device_one_target_one_pipeline_and_one_upload(self):
        problems = []
        for index, picture in enumerate(self.pictures):
            answer = self.answered(index, picture)
            problems += count_problems("picture #%d" % index, counts_of(answer, "picture #%d" % index),
                                       ONE_EACH)
            print("[T293] picture #%d: %r size=%r" % (index, counts_of(answer, "picture #%d" % index),
                                                      size_of(answer, "picture #%d" % index)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_all_five_pictures_were_taken_at_one_size(self):
        sizes = [size_of(self.answered(index, picture), "picture #%d" % index)
                 for index, picture in enumerate(self.pictures)]
        self.assertEqual(len(set(sizes)), 1,
                         "the five pictures were taken at %r: they are not one size, so 'the same size rebuilds"
                         " nothing' is not what this run observed" % (sizes,))

    def test_the_reuse_did_not_change_the_picture(self):
        digests = [hashing.sha256_file(picture["path"]) for picture in self.pictures]
        widths = [png_ihdr(picture["path"])[:2] for picture in self.pictures]
        problems = []
        if len(set(widths)) != 1:
            problems.append("the five pictures decode to the sizes %r: they are not one picture" % (widths,))
        if len(set(digests)) != 1:
            problems.append("the five pictures of one unchanged session are %r: the device being kept changed"
                            " what the same request draws" % (digests,))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
