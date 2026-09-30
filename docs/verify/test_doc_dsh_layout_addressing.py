#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/agents/dsh-layout.md` 的「寻址顺序」一节 —— 文档即契约。

来源：`tests/test_02_dsh_root.py::TheAddressingOrderIsWrittenDownTest`（3 条）整类搬过来。
★ 切分：`tools/dsh_root.py` 的**行为**判据（主钉 + 反证，19 条）留在 `tests/test_02_dsh_root.py`；
搬走的只是「文档有没有把顺序与理由写下来」这一半。

★ 会失败的路径 ★

* 文档里少掉任一个 `$MMDM_*` / `/.dsh/<子路径>` / `tools/dsh_root.py` ⇒ 红；
* 把 `<主检出>` 那一段挪到 `<anchor>` 之后 ⇒ 顺序判据红（`assertLess`）；
* 「为什么主检出优先」两句或「覆盖仍高于自动候选」被删 ⇒ 红。
"""
import unittest

import doc_support


class TheAddressingOrderIsWrittenDownTest(unittest.TestCase):
    """文档即契约：`docs/agents/dsh-layout.md` 的「寻址顺序」一节必须把四条顺序与四个子路径写下来。"""

    def test_the_layout_doc_has_the_addressing_section(self):
        doc = doc_support.read("docs", "agents", "dsh-layout.md")
        self.assertIn("寻址顺序", doc)
        self.assertIn("tools/dsh_root.py", doc, "必须点名唯一实现")
        for name in ("MMDM_TDA_MIKU", "MMDM_TDA_DIR", "MMDM_VENDOR_DIR", "MMDM_QT_ROOT",
                     "MMDM_GROUND_DIR"):
            self.assertIn("$" + name, doc, "①那一条里必须点名 %s" % name)
        for parts in (("tda",), ("vendor",), ("qt",), ("ground",)):
            self.assertIn("/.dsh/" + parts[0], doc)
        # 顺序：主检出那一条**写在** anchor 那一条前面（文档里第一次出现的位置就是顺序表）
        self.assertLess(doc.index("<主检出>"), doc.index("<anchor>"),
                        "「寻址顺序」那一节必须把②主检出写在③anchor 前面")
        self.assertIn("第一自动候选", doc)

    def test_the_doc_says_why_the_main_checkout_comes_first(self):
        doc = doc_support.read("docs", "agents", "dsh-layout.md")
        for needle in ("仓库外", "只有主检出那一份"):
            self.assertIn(needle, doc, "要写清「为什么主检出优先」：%r" % needle)

    def test_the_doc_says_the_override_still_wins(self):
        doc = doc_support.read("docs", "agents", "dsh-layout.md")
        self.assertIn("覆盖仍高于自动候选", doc,
                      "要写清「显式覆盖仍高于主检出」—— 显式意图优先（票 47 的读法）")
