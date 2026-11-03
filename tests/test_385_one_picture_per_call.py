#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一张画面属不属于这一次调用：调用里第一个要它的人装出来，同一次调用里第二个要它的人拿到同一张，
下一次调用拿不到上一次那一张。

判什么
------
一、一次调用里两个读者先后要画面（这一条探针自己装配一张，产品自己那条 appearance 再读一次）：
   装配只发生一次，两个读者拿到的是同一张（同一对像素、同一份批次摘要）。
二、连续两次调用各自要画面，而且两次之间视口尺寸换了一对像素（换尺寸不是一次调用）：每一次都装一次，
   第二次交出来的是按新那一对装出来的那一张，不是第一次的那一张。
三、一条装配的读数（视口批次摘要）之后，下一次调用要画面时不交出一张旧的：尺寸换了，那一次调用交出来
   的是新的那一对，而且装配又发生了一次。
四、产品自己写到盘上的那张图也是那一对像素：把第二、三条里 render_frame 写下的 PNG 读回来，它的宽高
   就是那一次调用带进来的那一对。

判的都是产品自报的读数：相位表里 viewport_assembly 那一格（一次装配加一，phases 算子的读者读的也是
它）、会话交出去的那一张的像素对与批次摘要、以及产品写下的那张图的字节。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
判的是"这一次调用装了几次、交出去的是不是这一次那一张"，不判那一格住在哪儿、由谁清：状态住在一个
bool 上、住在口的调用作用域上、还是由一次调用的对象自己拿着，四条都照判。像素对也不与任何绝对宽度比，
只与这一次调用自己带进来的那一对比。

判不了什么
----------
- 判不了"谁在什么时候清那一格"：那是结构（口开的时候清、口关之后读作没被取走），没有一格读数看得见它；
  这一条由口的那一处代码保证，不配判据。
- 判不了同一次调用里第二个读者拿到的字节与第一个逐字节相同：两个读者拿到的是同一张时，装配一次与装配
  两次的字节也相同（同一姿态、同一尺寸），所以这件事只有"装了几次"那一格看得见。
- 判不了常驻拍与变尺寸那两条路每次都装新的：它们不属于任何一次调用，这一条也是结构。

跑过的注入（各改一处、重编、跑本模块，跑完改回去）
--------------------------------------------------
* 这一票之前的样子（这一格住在会话上、由会话命令清）：三条全红 —— 第一条"一次调用装 2 次（第二个读者
  自己又装了一张）"、第二与第三条"这一次调用装 0 次、交出的是上一次那一对 640x360，而这一次调用带的是
  800x450 / 840x480"（连盘上那张图也是 640x360）。
* 把 the_view_of_this_call 那一问换成"会话手里装过一张就交它"（这一格退回会话上、没有人清）：第二与第
  三条红（同一句话），第一条仍绿 —— 那一格在会话上时，一次调用里装几次只取决于谁在中间清过它，而这一条
  注入不清。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402
from bone_overlay_pixels import read_png  # noqa: E402

import tmp_root  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "one_picture_per_call_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is one_picture_per_call_test, declared in"
             " src/registration/CMakeLists.txt")

TMP = tmp_root.tmp_dir("t385-one-picture-per-call")

#  这一次跑里该被读到的每一步：哪一段、第几步。哪一步带哪一对像素由器械自己说（site_width / site_height）。
PICTURES = (("two-calls", 1), ("two-calls", 2), ("after-a-reading", 1), ("after-a-reading", 2))
READERS = "two-readers"


def file_of(row):
    return os.path.join(TMP, row["file"])


def png_size(path):
    width, height, _channels, _bytes = read_png(path)
    return width, height


def problems_of(pictures, readers, size_of=png_size):
    """这一份读数里，交出去的那一张不属于那一次调用之处。"""
    problems = []
    seen = {}
    for row in pictures:
        key = (row["scenario"], row["step"])
        if key in seen:
            problems.append("%r: the instrument reported that step twice" % (key,))
        seen[key] = row
    for key in PICTURES:
        label = "%s (step %d)" % key
        row = seen.get(key)
        if row is None:
            problems.append("%s: this run has no reading for that step (it reported %r): a step nobody reported and"
                            " a step that never ran look the same here" % (label, sorted(seen)))
            continue
        took = row["assemblies"]
        if took != 1:
            problems.append("%s: this call assembled %d time(s), expected exactly 1 - the picture belongs to the"
                            " call it is asked for, so asking twice inside one call does not assemble twice, and"
                            " asking in the next call does not hand out the one before it" % (label, took))
        carried = (row["site_width"], row["site_height"])
        handed = (row["width"], row["height"])
        if handed != carried:
            problems.append("%s: the picture this call handed out is %dx%d and the pair this call carried is %dx%d:"
                            " it is another call's assembly" % (label, handed[0], handed[1], carried[0], carried[1]))
        if not row["ok"]:
            problems.append("%s: the picture this call handed out is not ok" % label)
        if row["file"] != "-":
            size = size_of(file_of(row))
            if size != carried:
                problems.append("%s: the picture the product wrote (%r) is %dx%d and the pair this call carried is"
                                " %dx%d: what it drew is another call's assembly"
                                % (label, row["file"], size[0], size[1], carried[0], carried[1]))
    got = [row for row in readers if row["scenario"] == READERS]
    if len(got) != 1:
        problems.append("the call with two readers came back %d time(s), expected exactly 1: a call nobody reported"
                        " and a call that never ran look the same here" % len(got))
        return problems
    row = got[0]
    if row["assemblies"] != 1:
        problems.append("%s: one call with two readers assembled %d time(s), expected exactly 1 - the second reader"
                        " of a call gets the picture the first one took" % (READERS, row["assemblies"]))
    if not row["same"]:
        problems.append("%s: the two readers of one call did not get the same picture" % (READERS,))
    carried = (row["site_width"], row["site_height"])
    handed = (row["width"], row["height"])
    if handed != carried:
        problems.append("%s: the picture the two readers got is %dx%d and the pair this call carried is %dx%d"
                        % (READERS, handed[0], handed[1], carried[0], carried[1]))
    return problems


def doctor(rows, scenario, step, cell, value):
    """把读数里的一格改掉：改了那一格，判决必须红（这一条判据不是空的）。"""
    out = []
    for row in rows:
        copy = dict(row)
        if copy.get("scenario") == scenario and copy.get("step") == step:
            copy[cell] = value
        out.append(copy)
    return out


def without(rows, scenario, step):
    """把某一步那一行整行拿掉：它没说的话，判决必须红。"""
    return [row for row in rows if not (row.get("scenario") == scenario and row.get("step") == step)]


class OnePicturePerCallTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        #   上一趟留下的那几张图要先扫掉：这一趟产品没写下的图不许以旧的那一张顶上。
        for name in os.listdir(TMP):
            if name.endswith(".png"):
                os.remove(os.path.join(TMP, name))
        cls.reading = instrument.read(UNIT, cwd=ROOT, args=("--directory", TMP), hint=UNIT_HINT)
        cls.pictures = cls.reading.pictures()
        cls.readers = cls.reading.readers()

    def test_the_instrument_ran_and_said_what_it_saw(self):
        self.assertEqual(self.reading.returncode, 0, self.reading.stderr)
        self.assertEqual(self.reading.problems, [], "\n".join(self.reading.problems))
        self.assertTrue(self.pictures, "the instrument reported no picture line at all: there is nothing to judge")
        self.assertTrue(self.readers, "the instrument reported no two-reader line at all: there is nothing to judge")
        print("[t385] %r"
              % ([(row["scenario"], row["step"], row["assemblies"], (row["width"], row["height"]),
                   (row["site_width"], row["site_height"]), row["file"]) for row in self.pictures],))
        print("[t385] two readers: %r" % ([row for row in self.readers],))

    def test_a_call_hands_out_the_picture_it_assembled_once(self):
        problems = problems_of(self.pictures, self.readers)
        self.assertEqual(problems, [], "\n".join(problems))

    #  反证：每一格读数都是"把那一格改坏，判决就得红"。

    def test_a_call_that_assembled_twice_is_red(self):
        problems = problems_of(doctor(self.pictures, "two-calls", 2, "assemblies", 2), self.readers)
        self.assertTrue(problems, "a call that assembled twice is still judged as fine => this criterion spins on"
                                  " nothing")
        self.assertIn("assembled 2 time(s)", " ".join(problems))

    def test_a_call_that_assembled_nothing_is_red(self):
        problems = problems_of(doctor(self.pictures, "after-a-reading", 2, "assemblies", 0), self.readers)
        self.assertTrue(problems, "a call that handed out the picture of the call before it is still judged as fine")
        self.assertIn("assembled 0 time(s)", " ".join(problems))

    def test_a_picture_of_another_call_is_red(self):
        rows = self.pictures
        other = [row for row in rows if (row["scenario"], row["step"]) == ("two-calls", 1)][0]
        problems = problems_of(doctor(rows, "two-calls", 2, "width", other["width"]), self.readers)
        self.assertTrue(problems, "a call whose picture is the size of the call before it is still judged as fine")
        self.assertIn("it is another call's assembly", " ".join(problems))

    def test_a_step_that_was_not_reported_is_red(self):
        problems = problems_of(without(self.pictures, "after-a-reading", 2), self.readers)
        self.assertTrue(problems, "a reading that lost one step is still judged as fine")
        self.assertIn("no reading for that step", " ".join(problems))

    def test_two_readers_that_assembled_twice_are_red(self):
        readers = [dict(row, assemblies=2) for row in self.readers]
        problems = problems_of(self.pictures, readers)
        self.assertTrue(problems, "a call whose two readers assembled twice is still judged as fine")
        self.assertIn("assembled 2 time(s)", " ".join(problems))

    def test_two_readers_with_two_pictures_are_red(self):
        readers = [dict(row, same=0) for row in self.readers]
        problems = problems_of(self.pictures, readers)
        self.assertTrue(problems, "a call whose two readers got two pictures is still judged as fine")
        self.assertIn("did not get the same picture", " ".join(problems))

    def test_a_picture_on_disk_that_belongs_to_another_call_is_red(self):
        """把盘上那一张换掉：判决读的是那几份字节，不是器械说了什么。"""
        other = [row for row in self.pictures if (row["scenario"], row["step"]) == ("two-calls", 1)][0]
        with open(file_of(other), "rb") as handle:
            other_bytes = handle.read()
        swapped = os.path.join(TMP, "two-calls-2-swapped.png")
        with open(swapped, "wb") as handle:
            handle.write(other_bytes)
        problems = problems_of(doctor(self.pictures, "two-calls", 2, "file", os.path.basename(swapped)),
                               self.readers)
        self.assertTrue(problems, "a picture on disk of another call's size is still judged as fine")
        self.assertIn("what it drew is another call's assembly", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
