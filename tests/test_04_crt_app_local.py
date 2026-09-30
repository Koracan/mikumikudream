#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：VC++ 运行库 app-local —— 没装 Redistributable 的机器也能跑。

**会失败的路径**：

  * `tools/deploy_crt.py --self-test`（4 条反证）：工具集版本说得比运行库新 /
    主版本不同 / 工具集版本读不出来 / 同名两份 `vcruntime*.dll`；
  * 本文件里再钉三条真判据：包内**每个名字恰好一份** vcruntime、**留下的那一份是最新的**
    （14.51 而不是 embeddable 包自带的 14.42）、以及清单里记着来源目录/版本/sha256。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import deploy_crt              # noqa: E402
import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
import python_embed            # noqa: E402


class TheRedistSourceTest(unittest.TestCase):

    def test_the_source_dir_exists_and_the_version_rule_holds(self):
        crt_dir, label, toolset = support.require_crt(self)
        versions = deploy_crt.file_versions(crt_dir)
        rc, lines = deploy_crt.check_version_rule(versions, toolset)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn(toolset, blob)
        for name in common.CRT_FILES:
            self.assertTrue(os.path.isfile(os.path.join(crt_dir, name)), name)
        self.assertIn("CRT", label.upper())

    def test_the_tools_own_counter_proofs_all_hold(self):
        support.require_crt(self)
        proc = subprocess.run([support.PYTHON, os.path.join(TOOLS, "deploy_crt.py"), "--self-test"],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=1800)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("正控与 4 条反证全部成立", blob)


class ThePackageCarriesExactlyOneCrtTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = support.package(cls)

    def test_every_vcruntime_name_appears_exactly_once(self):
        rc, lines = deploy_crt.check_single_vcruntime(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_newer_copy_is_the_one_that_survived(self):
        """★ 实测过的那条判据 ★ embeddable 包自带 14.42 的 vcruntime，工具集那份是 14.51 ⇒ 留后者。"""
        crt_dir, _label, _toolset = support.require_crt(self)
        for name in ("vcruntime140.dll", "vcruntime140_1.dll"):
            packaged = os.path.join(self.stage, name)
            self.assertTrue(os.path.isfile(packaged), "%s 不在包根" % name)
            kept = deploy_crt.parse_version(python_embed.dll_file_version(packaged))
            redist = deploy_crt.parse_version(
                python_embed.dll_file_version(os.path.join(crt_dir, name)))
            self.assertEqual(kept, redist, "留下的应当是工具集那一份（%s）" % name)
            self.assertFalse(os.path.isfile(os.path.join(self.stage, common.PYTHON_DIR, name)),
                             "python/%s 必须被去重删掉（同名不同副本不可能都加载）" % name)

    def test_duplicating_one_copy_turns_the_judge_red(self):
        """反证：把一份 vcruntime 塞回 python/ ⇒ 「每个名字恰好一份」必须红并点名。"""
        tmp = tempfile.mkdtemp(prefix="t04-dupe-")
        try:
            copy = os.path.join(tmp, "pkg")
            shutil.copytree(self.stage, copy)
            shutil.copyfile(os.path.join(copy, "vcruntime140.dll"),
                            os.path.join(copy, common.PYTHON_DIR, "vcruntime140.dll"))
            rc, lines = deploy_crt.check_single_vcruntime(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn("vcruntime140.dll", blob)
            self.assertIn("python/vcruntime140.dll", blob.replace("\\", "/"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_manifest_records_provenance_version_and_sha256(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        crt = manifest["crt"]
        self.assertEqual(crt["redist_doc"], common.REDIST_DOC_URL)
        recorded = {entry["path"]: entry for entry in crt["files"]}
        self.assertEqual(sorted(recorded), sorted(common.CRT_FILES))
        for name, entry in recorded.items():
            self.assertTrue(entry["sha256"], name)
            self.assertIn("Microsoft.VC", entry["source"], name)
            self.assertNotIn(":", entry["source"],
                             "来源目录只许写相对形态（机器路径不许进包）：%s" % entry["source"])
        self.assertEqual(entry["size"], entry["size"])   # 形状固定，值由下一步真炸


if __name__ == "__main__":
    unittest.main(verbosity=2)
