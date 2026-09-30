#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/build/vendor-refs.md`、`docs/build/python-pin.md` 与通报 / README 的**可再生成记账**。

来源：`tests/test_02_discipline_docs.py::TheRegenerableInputsAreRecordedTest`（4 条）整类搬过来。

★ 会失败的路径 ★

* 参考源文档里少掉任一个脚本名 / 取回命令 / `--fetch` / `MMDM_VENDOR_DIR` ⇒ 红；
* `THIRD_PARTY_NOTICES` 里少掉任一个 pin 或取回配方 ⇒ 红；
* 四份 `third_party/*/README.md` 任一份不再写「怎么复核」⇒ 红；
* `docs/build/python-pin.md` 少掉 `tools/verify_python_pin.py` / `PIN_VERSION` / `configure` ⇒ 红。
"""
import unittest

import doc_support


class TheRegenerableInputsAreRecordedTest(unittest.TestCase):
    """票面第二条：三个 vendor 脚本的输入可再生成 —— 文档与通报都要记账（否则下次清理又成死脚本）。"""

    def test_the_vendor_doc_names_all_three_scripts_and_the_fetch_command(self):
        doc = doc_support.read("docs", "build", "vendor-refs.md")
        for needle in ("verify_nanoem_vendor.py", "verify_bullet_vendor.py",
                       "verify_alembic_vendor.py", "fetch_vendor_refs.bat", "vendor_refs.py",
                       "verify_saba_harness.py", "fetch_saba_harness.bat", "saba-harness"):
            self.assertIn(needle, doc)
        for needle in ("--fetch", "MMDM_VENDOR_DIR"):
            self.assertIn(needle, doc)

    def test_third_party_notices_record_the_fetch_recipe_and_every_pin(self):
        notices = doc_support.read("THIRD_PARTY_NOTICES")
        self.assertIn("fetch_vendor_refs.bat", notices,
                      "通报里要写清「这些参考源怎么再生成」（只追加，不改历史）")
        for pin in ("30acffaa29f5d2eb9e997d69418f2e4b97b5894f",
                    "99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3",
                    "6f59e4d0c9012c67e242da510b31d96504db8e01",
                    "fbcfb9833fe78277299080e8700fcf749a468bb0",
                    "29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332"):
            self.assertIn(pin, notices, "通报里缺 pin %s" % pin[:12])

    def test_each_vendored_readme_says_how_to_recheck_it(self):
        for lib, script in (("nanoem", "verify_nanoem_vendor.py"),
                            ("bullet-2.76", "verify_bullet_vendor.py"),
                            ("alembic", "verify_alembic_vendor.py"),
                            ("imath", "verify_alembic_vendor.py")):
            readme = doc_support.read("third_party", lib, "README.md")
            self.assertIn(script, readme, "third_party/%s/README.md 没写校验脚本" % lib)
            self.assertIn("fetch_vendor_refs.bat", readme,
                          "third_party/%s/README.md 没写「参考源怎么再生成」" % lib)

    def test_the_python_pin_doc_exists_and_names_the_single_source(self):
        doc = doc_support.read("docs", "build", "python-pin.md")
        self.assertIn("tools/verify_python_pin.py", doc)
        self.assertIn("PIN_VERSION", doc)
        self.assertIn("configure", doc)
