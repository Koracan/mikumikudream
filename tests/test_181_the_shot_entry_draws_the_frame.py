#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10 削过：删了1 条只做反证（把模型挪到相机背后判它红）；留下的四条判的是 shot 里有模型、上传的那一批就是装配的那一批、模型占视口的份额与整窗图一致、以及离屏判否不留 PNG。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
"""
# WINDOW-MODULE: 本模块起窗口进程（真窗口上画出来的那一帧只有真窗口才有），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""真窗口上 viewport_render --shot 写下的那张图，就是它当帧画的那一帧。

射程：产品的两条入口（viewport_render 与 python）、它们写下的 PNG，以及它们自己报的那几格
（上传上去的那一批的身份、视口在整窗图里的位置与它自己的那一对像素）。
不读源码，不读墙钟。

窗口那一跑也是"器械不替谁取画面"那件事的判据：门那三条写调用后面没有 flush，所以每一步手里还是
同一批（空场景那批），上传账也一条没多；换批的是脚本里点名的那一条 flush，换到的是这一跑装进去的
那一份模型。探针若自己踢拍，第二步就换批，这条红；产品若让写调用顺手取画面，也只有这条会红。

两臂：viewport_render 写下的那一张（视口自己的帧缓冲）与 python 写下的那一张整窗图。
模型像素是差分出来的：同一条命令再画一张，那一次两个实例在相机背后，于是两张不一样的地方
就是模型（网格与坐标轴在两张里一模一样，相机也没动过）。
削过（票 05）：原来这里钉的是1 条英文句子断言（例如「has no RHI at all」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE,):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door, door_script  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_62_viewport_timeline_binding import (  # noqa: E402
    identity_cells,
    pixels_of,
    run_gui,
    steps,
    text_of,
    viewports,
)

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "material-facts.pmx")
MOTION = os.path.join(FIXTURES, "material-facts.vmd")

#   把两个实例挪到相机背后：这一份动作没有相机键，相机在 z=-45 朝 +z 看，z=-500 在它背后，
#   所以那一张图里没有模型（网格与坐标轴还在，相机也没动过）。
OUT_OF_VIEW = "0:t=0,0,-500|1:t=0,0,-500"

TMP = tmp_root.tmp_dir("t181-shot-frame")

#   这一扇窗口那一跑：门那三条写调用之后什么都不点名（探针不替谁取画面），读画面的人自己点名一次
#   flush —— 要读的就是"这一次编辑 + 这一次 flush 之后的那一张"，--shot 只是把它写下来。
WRITING_OPS = len(door(MODEL, MOTION))
PICTURE_OP = WRITING_OPS
WINDOW_SCRIPT = door_script(MODEL, MOTION) + "mmdm.invoke_operator('flush')\n"

SHOT_LINE = re.compile(
    r"^\[OK\] gui viewport shot: path=(?P<path>\S+) size=(?P<width>\d+)x(?P<height>\d+) "
    r"bytes=(?P<bytes>\d+) sha256=(?P<sha256>[0-9a-f]{64}) colors=(?P<colors>\d+) "
    r"nonblank=(?P<nonblank>\S+) platform=(?P<platform>\S+)$")
RENDER_LINE = re.compile(
    r"^\[OK\] gui viewport render: platform=(?P<platform>\S+) size=(?P<width>\d+)x(?P<height>\d+) "
    r"backend=(?P<backend>\S+) frames=(?P<frames>\d+) submitted=(?P<submitted>\d+) "
    r"uploaded_identity=(?P<identity>\S*) viewport_pixels=(?P<pvw>\d+)x(?P<pvh>\d+) "
    r"aspect=(?P<aspect>\S+)$")
SCENE_LINE = re.compile(r"^\[OK\] gui viewport: requested=(?P<backend>\S+) .*? "
                         r"scene_identity=(?P<identity>\S+)$")

#   饱和度：模型那几块材质的颜色是彩的，网格与坐标轴是灰的（坐标轴是彩的，但它们在两张图里
#   一模一样，不在差分里）。差分出来的像素里彩的那些，就是模型自己的颜色。
SATURATION = 30

#   两臂之差：模型占视口高度的那一份。同一次跑里两条臂画的是同一个模型、同一台相机，
#   视口的高度也一样，所以这两份该是同一份；留 0.02（视口高度的两个百分点）给那些
#   不改变形状的差别（设备像素比、抗锯齿的边缘）。
SHARE_TOLERANCE = 0.02


def shot_path(name):
    return os.path.join(TMP, name)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def line_of(proc, pattern, what):
    for line in (proc.stdout or "").splitlines():
        row = line.strip()
        match = pattern.match(row)
        if match is not None:
            return match.groupdict()
    raise AssertionError("the run printed no %s line:\n%s" % (what, text_of(proc)))


def saturated(colour):
    return max(colour) - min(colour) > SATURATION


def picture_of(path):
    width, height, channels, pixels = png_pixels(path)
    return {"width": width, "height": height, "channels": channels, "pixels": pixels}


def differing_pixels(first, second):
    """两张图不一样的地方：模型（在第二张里它挪到了相机背后）。"""
    if (first["width"], first["height"], first["channels"]) != (
            second["width"], second["height"], second["channels"]):
        raise AssertionError("the two pictures are not even the same size: %dx%d vs %dx%d"
                             % (first["width"], first["height"], second["width"], second["height"]))
    width, height, channels = first["width"], first["height"], first["channels"]
    stride = width * channels
    left, right = first["pixels"], second["pixels"]
    found = []
    for y in range(height):
        at = y * stride
        row_left = left[at:at + stride]
        row_right = right[at:at + stride]
        if row_left == row_right:
            continue
        for x in range(width):
            column = x * channels
            if row_left[column:column + channels] != row_right[column:column + channels]:
                found.append((x, y, tuple(row_left[column:column + 3])))
    return found


def model_colours(differing):
    return set(bytes(colour) for _x, _y, colour in differing if saturated(colour))


def model_reading(picture, rect, colours):
    """模型在那张图（rect 那一块）里的读数：像素数、占那一块高度的那一份。"""
    width, height, channels = picture["width"], picture["height"], picture["channels"]
    pixels = picture["pixels"]
    x0, y0, x1, y1 = rect
    count = 0
    rows = []
    for y in range(y0, y1):
        at = y * width * channels
        row = pixels[at:at + width * channels]
        for x in range(x0, x1):
            column = x * channels
            if row[column:column + 3] in colours:
                count += 1
                rows.append(y)
    if not rows:
        return {"pixels": 0, "share": 0.0, "rows": 0}
    return {"pixels": count,
            "share": (max(rows) - min(rows) + 1) / float(y1 - y0),
            "rows": max(rows) - min(rows) + 1}


def share_problems(shot, window):
    problems = []
    if shot["pixels"] <= 0:
        problems.append("the shot holds no model pixels at all: the picture the entry wrote is the empty"
                        " scene (the model is not in it), so it is not the frame that was drawn")
        return problems
    if window["pixels"] <= 0:
        problems.append("the window picture holds no model pixels at all: the reference arm has no model"
                        " in it, so the two arms cannot be compared")
        return problems
    gap = abs(shot["share"] - window["share"])
    if gap > SHARE_TOLERANCE:
        problems.append("the model takes %.4f of the viewport height in the shot and %.4f in the window"
                        " picture: the two arms differ by %.4f, more than the %.2f this criterion allows"
                        % (shot["share"], window["share"], gap, SHARE_TOLERANCE))
    return problems


def instance_count(identity):
    """那一批带了几份实例：批次身份自己那一格（0 就是空场景的那一批）。"""
    text = identity_cells(identity or "").get("instances")
    return int(text) if text is not None and text.lstrip("-").isdigit() else None


def took_no_picture_problems(writing_ops, picture_op, rows, views, pixels):
    """写调用一条画面都没取，换画面的那一次是 flush 自己那一行。

    每条写调用之后手里那一批、那一对像素都停在第一步那一张上（改了会话不等于换了画面）；只有点名
    flush 的那一步换了批，换到的是这一次编辑之后的那一批（这里：这一跑那扇门装进去的那一份模型）。
    """
    problems = []
    for index in list(range(writing_ops)) + [picture_op]:
        if index not in rows:
            problems.append("the probe printed no [STEP] line for op #%d" % index)
        if index not in views:
            problems.append("the probe printed no [VIEWPORT] line for op #%d" % index)
        if index not in pixels:
            problems.append("the probe printed no [PIXELS] line for op #%d" % index)
    if problems:
        return problems
    held = views[0]
    held_pixels = pixels[0]
    for index in range(1, writing_ops):
        row = views[index]
        if row["upload_identity"] != held["upload_identity"]:
            problems.append("after the writing call #%d the widget holds the batch %s instead of %s: a writing call"
                            " took a picture, and the picture is nobody's but the one someone names"
                            % (index, row["upload_identity"], held["upload_identity"]))
        if row["uploads"] != held["uploads"]:
            problems.append("after the writing call #%d the upload ledger reads %s records instead of %s: that call"
                            " handed a batch over" % (index, row["uploads"], held["uploads"]))
        read = pixels[index]
        if (read["widget"], read["assembly"], read["matched"]) != (held_pixels["widget"],
                                                                  held_pixels["assembly"],
                                                                  held_pixels["matched"]):
            problems.append("after the writing call #%d the picture's own pixel pair moved (%s / %s / matched=%s),"
                            " and the pair it had was %s / %s / matched=%s"
                            % (index, read["widget"], read["assembly"], read["matched"],
                               held_pixels["widget"], held_pixels["assembly"], held_pixels["matched"]))
    picture = views[picture_op]
    if picture["upload_identity"] == held["upload_identity"]:
        problems.append("the flush handed over the batch the widget already held (%s): asking for the picture"
                        " changed nothing" % (picture["upload_identity"],))
    if int(picture["uploads"]) <= int(held["uploads"]):
        problems.append("the upload ledger reads %s record(s) before and %s after the flush: that call handed no"
                        " batch over" % (held["uploads"], picture["uploads"]))
    if picture["scene_upload"] != picture["upload_identity"]:
        problems.append("after the flush the widget holds %s while the last batch handed over is %s"
                        % (picture["scene_upload"], picture["upload_identity"]))
    if instance_count(picture["upload_identity"]) in (None, 0):
        problems.append("the batch the flush handed over carries no instance at all (%s): the picture is not this"
                        " run's session" % (picture["upload_identity"],))
    if instance_count(held["upload_identity"]) not in (0, None):
        problems.append("the batch the widget held before any writing call already carried %s instance(s) (%s):"
                        " the control arm is not the scene this run opened"
                        % (instance_count(held["upload_identity"]), held["upload_identity"]))
    return problems


class TheShotEntryDrawsTheFrameTest(unittest.TestCase):
    """真窗口上 viewport_render --shot 写下的那张图：模型在里面，而且它占视口高度的那一份与
    同一次跑里 python --shot 那张整窗图里模型占的那一份对得上。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.shot_png = shot_path("viewport-render-shot.png")
        cls.empty_png = shot_path("viewport-render-empty-scene.png")
        cls.window_png = shot_path("window-probe-shot.png")
        cls.offscreen_png = shot_path("offscreen-must-not-exist.png")
        for path in (cls.shot_png, cls.empty_png, cls.window_png, cls.offscreen_png):
            rm(path)

        cls.render = cls.run_render(cls.shot_png)
        cls.empty = cls.run_render(cls.empty_png, "--instances", OUT_OF_VIEW)
        cls.window = cls.run_window()
        cls.offscreen = cls.run_offscreen()

        cls.shot_picture = picture_of(cls.shot_png)
        cls.empty_picture = picture_of(cls.empty_png)
        cls.window_picture = picture_of(cls.window_png)

    @staticmethod
    def run_render(path, *extra):
        proc = run_gui("viewport_render", "--model", MODEL, "--motion", MOTION, "--shot", path,
                       *extra, platform="windows")
        blob = text_of(proc)
        if proc.returncode != 0:
            raise AssertionError("the render entry did not run (rc=%d):\n%s" % (proc.returncode, blob))
        return {"proc": proc, "blob": blob,
                "shot": line_of(proc, SHOT_LINE, "gui viewport shot"),
                "render": line_of(proc, RENDER_LINE, "gui viewport render"),
                "scene": line_of(proc, SCENE_LINE, "gui viewport")}

    @staticmethod
    def run_window():
        script = os.path.join(TMP, "the-window-run.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + WINDOW_SCRIPT)
        proc = run_gui("python", "--profile", "none", "--script", script,
                       "--shot", shot_path("window-probe-shot.png"), platform="windows")
        blob = text_of(proc)
        if proc.returncode != 0:
            raise AssertionError("the window probe did not run (rc=%d):\n%s" % (proc.returncode, blob))
        rows = viewports(proc)
        if not rows:
            raise AssertionError("the probe printed no [VIEWPORT] row (the viewport's own reading):\n%s" % blob)
        row = rows[max(rows)]
        at_x, at_y = (int(value) for value in row["viewport_at"].split(","))
        width, height = int(row["width"]), int(row["height"])
        return {"proc": proc, "blob": blob, "row": row,
                "rect": (at_x, at_y, at_x + width, at_y + height),
                "size": (width, height),
                "steps": steps(proc), "viewports": rows, "pixels": pixels_of(proc)}

    @staticmethod
    def run_offscreen():
        path = shot_path("offscreen-must-not-exist.png")
        rm(path)
        proc = run_gui("viewport_render", "--model", MODEL, "--motion", MOTION, "--shot", path,
                       platform="offscreen")
        return {"proc": proc, "blob": text_of(proc), "path": path}

    def model_pixels(self):
        differing = differing_pixels(self.shot_picture, self.empty_picture)
        return differing, model_colours(differing)

    def test_the_shot_holds_the_model(self):
        differing, colours = self.model_pixels()
        self.assertTrue(differing,
                        "the shot and the same shot with the model moved behind the camera are the very"
                        " same picture: there is no model in the one the entry wrote")
        reading = model_reading(self.shot_picture, (0, 0, self.shot_picture["width"],
                                                    self.shot_picture["height"]), colours)
        self.assertGreater(reading["pixels"], 0,
                           "the picture the entry wrote holds no model pixels at all (it is the empty"
                           " scene), so it is not the frame that was drawn")

    def test_the_batch_that_was_uploaded_is_the_one_the_entry_assembled(self):
        identity = self.render["render"]["identity"]
        self.assertTrue(identity,
                        "the entry reported no uploaded identity at all: the batch that reached the"
                        " device is not the one it assembled (the window handed over something else)")
        self.assertEqual(identity, self.render["scene"]["identity"],
                         "the uploaded batch is not the batch the entry assembled")

    def test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window(self):
        _differing, colours = self.model_pixels()
        shot = model_reading(self.shot_picture, (0, 0, self.shot_picture["width"],
                                                 self.shot_picture["height"]), colours)
        window = model_reading(self.window_picture, self.window["rect"], colours)
        problems = share_problems(shot, window)
        self.assertEqual(problems, [], "%s" % problems)

    def test_no_writing_call_takes_a_picture_and_the_one_that_does_is_the_flush(self):
        """器械不替谁取画面：那三条写调用之后手里还是同一批，换批的是点名 flush 的那一行。

        这一跑那扇门（新工程 / 追加一份模型 / 装一份动作）后面一条 flush 都没有写别的：每一步印出来的
        批次身份都与第一步那一个相同（空场景那一批），上传账一条也没多；点名 flush 的那一步才换批，
        换到的是这一跑那扇门装进去的那一份模型。探针若自己踢拍，第二步就换批，这条红；产品若让写调用
        顺手取画面，也只有这条会红。反证：把这几格读数改坏，同一个判定函数必须叫。
        """
        run = self.window
        problems = took_no_picture_problems(WRITING_OPS, PICTURE_OP, run["steps"], run["viewports"],
                                            run["pixels"])
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["blob"][-4000:])
        print("[t181] the writing calls held %s (%s upload record(s)); the flush took %s"
              % (run["viewports"][0]["upload_identity"], run["viewports"][0]["uploads"],
                 run["viewports"][PICTURE_OP]["upload_identity"]))

    def test_the_reading_of_the_writing_calls_goes_red_when_it_is_doctored(self):
        """反证：同一个判定函数，喂进去的读数改一处（一批换了、账多一条、像素那一对动了、flush 没换批），
        它必须叫，并且点名那一步。"""
        run = self.window
        rows, views, pixels = run["steps"], run["viewports"], run["pixels"]
        self.assertEqual(took_no_picture_problems(WRITING_OPS, PICTURE_OP, rows, views, pixels), [],
                         "the control arm is red to begin with")
        doctored = []
        a_call_took_the_picture = dict(views)
        a_call_took_the_picture[1] = dict(views[1], upload_identity=views[PICTURE_OP]["upload_identity"])
        doctored.append(("a writing call that brought a batch of its own", a_call_took_the_picture, pixels))
        a_call_was_uploaded = dict(views)
        a_call_was_uploaded[2] = dict(views[2], uploads=str(int(views[0]["uploads"]) + 1))
        doctored.append(("a writing call that handed a batch over", a_call_was_uploaded, pixels))
        a_pair_moved = dict(pixels)
        a_pair_moved[1] = dict(pixels[1], assembly="1024x768")
        doctored.append(("a picture that was reassembled for another pair", views, a_pair_moved))
        a_flush_that_changed_nothing = dict(views)
        a_flush_that_changed_nothing[PICTURE_OP] = dict(views[PICTURE_OP],
                                                       upload_identity=views[0]["upload_identity"])
        doctored.append(("a flush that handed over the batch already held", a_flush_that_changed_nothing, pixels))
        for label, the_views, the_pixels in doctored:
            with self.subTest(doctored=label):
                self.assertTrue(took_no_picture_problems(WRITING_OPS, PICTURE_OP, rows, the_views, the_pixels),
                                "the criterion stayed green on a reading whose %s was changed" % label)

    def test_the_offscreen_platform_still_refuses_by_name_and_leaves_no_png(self):
        blob = self.offscreen["blob"]
        self.assertNotEqual(self.offscreen["proc"].returncode, 0,
                            "no RHI can be obtained offscreen => it has to fail (no pretending it"
                            " drew):\n%s" % blob)
        self.assertFalse(os.path.exists(self.offscreen["path"]),
                         "on failure it must not leave half a PNG behind")


if __name__ == "__main__":
    unittest.main(verbosity=2)
