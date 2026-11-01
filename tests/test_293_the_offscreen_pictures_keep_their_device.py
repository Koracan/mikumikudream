#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：同一个尺寸下连要五张图，设备、目标与管线各建一次，静态几何只传一次。

判的是产品自己报出来的四格（render_frame 的答案行里的 devices / targets / pipelines /
static_geometry_uploads）与答案里那一对像素 —— 两者都在同一条答案行里，所以判据不需要猜尺寸：
它读的就是产品自报的那一格。

一、第一条规则（一台刚起来的宿主）：第一张图把设备、目标与管线各建一次，资产几何传一次。
二、第二条规则（相邻两张图之间，逐对判，不是汇总判）：尺寸没变就四格一格都不动；尺寸变了就目标与
   管线各多一个，设备与静态几何不动。逐对判的意思是"哪一步动了、没动的"由产品自报的尺寸说 ——
   判据里没有"我以为尺寸已经是新的"这种隐含前提。
三、五张图里凡是同一尺寸的，逐字节相同（命中不换画面）。

票 08 补一次（同一分支）：这三条原来假设"要图的时候尺寸已经变过了"。机器忙的时候视口的重建事件落得
晚，那个假设不成立，于是它会无辜变红（main 上一次整档红在 294 的同一臂上：边界不动，尺寸真的变了与否
是读出来的，不是假定的）。现在等的是一个可判事件 —— 下一张图自己报的那一对像素；等不到就一直要下一张
（每次要图是一个事件，不是一段时长），由 runner 的停滞检测收走。同一趟里还暴露出产品的一个真缺陷
（目标放下再建可能拿到同一个地址，"指针没变"于是把管线留在上一对里，读数会读到目标动了、管线没动），
修在 src/gpu_render/offscreen_frame.cpp 的那一对号上。

判不了什么

- 判不了"变快了"：没有一处取钟，也没有一处把时长交给超时参数；这一票判的是计数。
- 判不了两个渲染器之间的差异，也判不了窗口那条视口路径（它有自己的一整套资源）。
票 03 改过一句前提：这几张图改在导出预览里要。常驻拍只在实时预览里跑，而移动帧现在把世界带到了游标上，
于是实时预览里每一拍都推一次世界 —— 那几张图之间就有东西会动了。导出预览里变化之间谁也不走。
- 判不了同进程两套设备并存的真实代价：那要靠跑，本批不跑。
- 反证（把设备换回"每张新建"）不在这里：产品和它的注入开关住在 295，这里的判定函数在那边被喂成红色。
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

from control_port_support import Port, fold, run_code  # noqa: E402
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
#: 一台刚起来的宿主的第一张图该是什么样：设备、目标与管线各建一次，资产几何只传一次。
ONE_EACH = {"devices": 1, "targets": 1, "pipelines": 1, "static_geometry_uploads": 1}
#: 尺寸变了以后该动的那两格；另外两格不该动。
MOVES_ON_A_NEW_SIZE = ("targets", "pipelines")


def ran(answer):
    return answer.get("status") == "ok"


def said_of(answer):
    """这一条答案里产品自己说的那几句：那一行 message 与那个流的全部文字。"""
    return " ".join(str(part or "") for part in ((answer or {}).get("message"),
                                                 (answer or {}).get("stderr")))


def render_line_of(answer, label):
    """这一条答案里那行 render_frame 的读数（没有它 = 被判的东西不在答案里）。"""
    for line in str((answer or {}).get("stdout") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            return body
    raise AssertionError("%s: the answer carries no render_frame line at all, so the four counts below are"
                         " not there to read: %s" % (label, fold(str((answer or {}).get("stdout")), 700)))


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


def one_more_of(before):
    """尺寸变了以后那四格该是什么：目标与管线各多一个，设备与静态几何不动。"""
    expected = dict(before)
    for name in MOVES_ON_A_NEW_SIZE:
        expected[name] = int(before[name]) + 1
    return expected


def step_problems(label, before, after):
    """相邻两张图之间那条规则：尺寸没变就一格不动；尺寸变了就目标与管线各多一个。

    before / after 是一张图的读数：{"size": (w, h), "counts": {...}}。尺寸读的是产品自己那一格，
    所以"尺寸什么时候变"不是判据的假设，而是它读到的事实。
    """
    if tuple(before["size"]) == tuple(after["size"]):
        problems = []
        for name in CELLS:
            if int(after["counts"][name]) != int(before["counts"][name]):
                problems.append("%s: this picture is %dx%d, the same size as the one before it, and the %s"
                                " cell moved from %d to %d: nothing of that size changed, so nothing may be"
                                " built or transferred again"
                                % (label, after["size"][0], after["size"][1], name,
                                   int(before["counts"][name]), int(after["counts"][name])))
        return problems
    named = "%s: the size changed from %dx%d to %dx%d" % ((label,) + tuple(before["size"]) + tuple(after["size"]))
    return count_problems(named, after["counts"], one_more_of(before["counts"]))


def run_problems(pictures):
    """一串连续要来的图该满足的那两条规则：第一张从零建一次，之后只按尺寸变。

    pictures 是 [{label, size, counts}, ...]（按要图的顺序）。293 / 294 / 295 读的是同一条判定。
    """
    if not pictures:
        return ["no picture was read at all: there is nothing to judge"]
    problems = count_problems(pictures[0]["label"], pictures[0]["counts"], ONE_EACH)
    for before, after in zip(pictures, pictures[1:]):
        problems += step_problems(after["label"], before, after)
    return problems


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_operator(port, name, params):
    """一条算子调用：它的账行进 stdout（产品自己印的那几行），它交出的 data 进 result。"""
    code = ("import mmdm\n"
            "found = mmdm.invoke_operator(%s, **%s)\n"
            "print('\\n'.join(found['log']))\n"
            "result = found['data']\n" % (repr(name), repr(dict(params))))
    return run_code(port.port, code)


def reading_of(port, path, label):
    """要一张图，把它自己报的那一对像素与那四格读回来。"""
    if os.path.isfile(path):
        os.remove(path)
    answer = run_operator(port, "render_frame", {"output": path, "device": GPU})
    if not ran(answer):
        raise AssertionError("%s was not drawn at all: %s" % (label, fold(str(answer), 700)))
    if not os.path.isfile(path):
        raise AssertionError("%s is not on disk: %s" % (label, path))
    return {"label": label, "size": size_of(answer, label), "counts": counts_of(answer, label),
            "answer": answer, "path": path}


def pictures_until_the_size_changes(port, reference, prefix):
    """要到"这一张的尺寸与 reference 不同"为止，把路上要的每一张都交回来（含那一张）。

    等的是一个可判事件：下一张图自己报的那一对像素。等不到就一直要下一张 —— 每次要图是一个事件，
    不是一段时长；要是它永远不变，由 runner 的停滞检测收走这一块（那是"未判定"，不是红）。
    """
    taken = []
    while True:
        label = "%s #%d" % (prefix, len(taken))
        picture = reading_of(port, out_path("%s-%d.png" % (prefix.replace(" ", "-"), len(taken))), label)
        taken.append(picture)
        print("[T293] %s is %dx%d, the four cells read %r"
              % (label, picture["size"][0], picture["size"][1], picture["counts"]))
        if tuple(picture["size"]) != tuple(reference):
            return taken


class TheFivePicturesOfOneSizeBuildTheDeviceOnceTest(unittest.TestCase):
    """一个真显示窗口、一份会话：同一个尺寸连要五张图，四格一次都不涨。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t293-pictures", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   这几张图要在导出预览里要：常驻拍只在实时预览里跑，而它每一拍都推一次世界 —— 那几张图之间就有
        #   东西会动了。导出预览里变化之间谁也不走，于是"同一个请求画出同一个文件"说的才是设备那件事。
        stand = "mmdm.invoke_operator('set_preview', name='export')\n"
        stand += "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME
        loaded = run_code(cls.port.port, "import mmdm\n" + door_script(MODEL, MOTION) + stand)
        if not ran(loaded):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(str(loaded), 700))
        turned = run_operator(cls.port, "render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if not ran(turned):
            raise AssertionError("the three overlay switches could not be turned off, so each picture would"
                                 " carry the grid and the axes: %s" % fold(str(turned), 700))
        cls.pictures = [reading_of(cls.port, out_path("the-same-size-%d.png" % index),
                                   "picture #%d" % index) for index in range(PICTURES)]

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_the_first_picture_builds_one_of_each(self):
        first = self.pictures[0]
        print("[T293] the first picture of this host: %r at %r" % (first["counts"], first["size"]))
        problems = count_problems(first["label"], first["counts"], ONE_EACH)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_step_of_the_same_size_rebuilds_nothing(self):
        problems = []
        steps = 0
        for before, after in zip(self.pictures, self.pictures[1:]):
            if tuple(before["size"]) != tuple(after["size"]):
                continue
            steps += 1
            problems += step_problems(after["label"], before, after)
        self.assertTrue(steps > 0,
                        "no two consecutive pictures of this run share a size (%r), so 'the same size rebuilds"
                        " nothing' is not what this run observed"
                        % ([picture["size"] for picture in self.pictures],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_whole_run_follows_the_two_rules(self):
        print("[T293] sizes: %r" % ([picture["size"] for picture in self.pictures],))
        problems = run_problems(self.pictures)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_pictures_of_one_size_are_one_and_the_same_file(self):
        first_size = self.pictures[0]["size"]
        mine = [picture for picture in self.pictures if tuple(picture["size"]) == tuple(first_size)]
        self.assertTrue(len(mine) > 1,
                        "only %d picture(s) of this run were taken at %r, so there is nothing to compare byte"
                        " for byte" % (len(mine), first_size))
        digests = [hashing.sha256_file(picture["path"]) for picture in mine]
        widths = [png_ihdr(picture["path"])[:2] for picture in mine]
        problems = []
        if len(set(widths)) != 1:
            problems.append("these pictures decode to the sizes %r: they are not one picture" % (widths,))
        if len(set(digests)) != 1:
            problems.append("the pictures of one unchanged session are %r: the device being kept changed what"
                            " the same request draws" % (digests,))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
