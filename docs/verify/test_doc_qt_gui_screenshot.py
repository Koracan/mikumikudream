#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/build/qt-gui.md` 的截图那一节 —— 文档说法 + ★ **默认尺寸与代码常量对账** ★。

来源：`tests/test_28_gui_screenshot.py::HelpAndDocPinsTest` 的那一条文档钉搬过来，并按裁决**加牙**：
原先只钉字面量 `1280x800` —— 而它与 `tests/test_28_gui_screenshot.py` 里的 `DEFAULT_WIDTH/HEIGHT`
是**同一份写死值**（两处一起错也照样绿）。现在默认尺寸从**唯一来源** `src/gui/screenshot.h` 的
`kDefaultScreenshotWidth/Height` 读出来跟文档对账：代码改了默认值、文档没跟着改 ⇒ 这里红。

★ 会失败的路径 ★

* 文档里少掉清单里的任一个词 ⇒ 红并点名缺哪一个；
* 把 `src/gui/screenshot.h` 的默认宽度改成别的数（文档没跟着改）⇒ 红并点名两边的值。
"""
import re
import unittest

import doc_support

DOC = ("docs", "build", "qt-gui.md")
HEADER = ("src", "gui", "screenshot.h")

DEFAULT_SIZE_RE = re.compile(r"constexpr\s+int\s+kDefaultScreenshot(Width|Height)\s*=\s*(\d+)\s*;")


def default_size():
    """默认截图尺寸的**唯一来源**：代码常量（不再读第二份写死的字面量）。"""
    found = dict((name, int(value)) for name, value in DEFAULT_SIZE_RE.findall(doc_support.read(*HEADER)))
    if set(found) != set(("Width", "Height")):
        raise AssertionError("src/gui/screenshot.h 里找不到 kDefaultScreenshotWidth/Height：%r" % found)
    return found["Width"], found["Height"]


class TheBuildDocHasTheScreenshotSectionTest(unittest.TestCase):

    def test_the_build_doc_has_the_screenshot_section_and_says_it_is_not_acceptance(self):
        doc = doc_support.read(*DOC)
        for needle in ("--screenshot", "--screenshot-size", "gui_screenshot.bat",
                       "build\\screenshots", "%dx%d" % default_size(), "这不是验收", "无头冒烟",
                       "QT_QPA_PLATFORM", "offscreen", "windows", "fontdir", "requested=",
                       "scaled="):
            self.assertIn(needle, doc, "docs/build/qt-gui.md 的截图那节缺 %r" % needle)
        self.assertIn("不做", doc, "要写清**不做**像素金值比对")
        self.assertIn("基线 PNG", doc, "要写清不往仓库放基线 PNG")

    def test_the_documented_default_size_is_the_one_in_the_code(self):
        """★ 加牙 ★：文档里的默认尺寸必须等于 `src/gui/screenshot.h` 的常量。"""
        width, height = default_size()
        size = "%dx%d" % (width, height)
        doc = doc_support.read(*DOC)
        self.assertIn(size, doc,
                      "文档里的默认截图尺寸与 src/gui/screenshot.h 的 %s 对不上（改代码就要改文档）" % size)
