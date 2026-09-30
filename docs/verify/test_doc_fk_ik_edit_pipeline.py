#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/build/fk-ik-edit-pipeline.md` 的「怎么跑」那一半。

来源：`tests/test_11_cli_closure.py::ExampleScriptTest::test_the_script_and_its_recipe_are_where_the_ticket_says`。
★ **切分**（不整文件搬）：实例脚本与 `.bat` 在不在 `tools/` 下那一半**留在主套件**（那是产品断言）；
「配方文档里有没有写清怎么跑、有没有点名脚本与真正的命令串」这一半搬到这里。

★ 会失败的路径 ★：把文档里的 `fk_ik_edit_pipeline.py` / `fk_ik_edit_pipeline.bat` / `--out-dir` /
`mmdm -b --python` 任一项删掉 ⇒ 红并点名缺哪一个。
"""
import unittest

import doc_support


class TheRecipeDocNamesTheScriptAndTheCommandTest(unittest.TestCase):

    def test_the_doc_names_the_script_the_bat_and_the_real_command(self):
        doc = doc_support.read("docs", "build", "fk-ik-edit-pipeline.md")
        self.assertIn("fk_ik_edit_pipeline.py", doc)
        self.assertIn("fk_ik_edit_pipeline.bat", doc)
        self.assertIn("--out-dir", doc)
        self.assertIn("mmdm -b --python", doc, "文档里没有那条真正的命令串")
