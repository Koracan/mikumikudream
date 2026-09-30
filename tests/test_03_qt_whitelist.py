#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：Qt 部署白名单与版本校验 —— 只收真正需要的，而且**双向**核对 windeployqt。

**会失败的路径**：

  * 白名单里多一个 windeployqt 不认的名字 ⇒ 交叉核对红（本文件里真的跑一遍）；
  * windeployqt 列了一个既不在白名单、也不在 QT_DROPPED 的名字 ⇒ 红（同上，模拟一次）；
  * 从白名单里删掉 `platforms/qwindows.dll` ⇒ **判据**红并点名（本文件里删真包的副本）；
  * 包内出现 `platforms/qoffscreen.dll` **缺失** ⇒ 净化环境的无头 GUI 起不来
    （那是**行为**反证，在 tests/test_06_portable_package.py 里跑；本文件钉"它在白名单里、
    而且真的进了包"，因为它是**实测**踩出来的：只收 qwindows 时包起不来）。
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import check_portable          # noqa: E402
import deploy_qt               # noqa: E402
import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
import verify_qt               # noqa: E402


class TheWhitelistIsCrossCheckedTest(unittest.TestCase):

    def test_the_whitelist_and_windeployqt_agree_in_both_directions(self):
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        if not os.path.isfile(exe):
            support.require_portable_build(self)
        rc, lines = deploy_qt.crosscheck(qt_root, exe)
        self.assertEqual(rc, 0, "\n".join(lines))
        self.assertIn("platforms/qoffscreen.dll", deploy_qt.whitelist_paths(),
                      "无头那条路要 qoffscreen.dll（实测：不收它时这个包起不来）")
        self.assertIn("platforms/qoffscreen.dll", common.QT_EXTRA,
                      "白名单比 windeployqt 多的每一条都要在 QT_EXTRA 里写清理由")

    def test_an_extra_whitelist_entry_without_a_reason_is_red(self):
        """反证①：白名单里多一个没人解释的名字 ⇒ 交叉核对必须红并点名。"""
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        support.require_portable_build(self)
        saved = common.QT_DLL_WHITELIST
        try:
            common.QT_DLL_WHITELIST = tuple(saved) + ("Qt6Bogus.dll",)
            rc, lines = deploy_qt.crosscheck(qt_root, exe)
        finally:
            common.QT_DLL_WHITELIST = saved
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, blob)
        self.assertIn("Qt6Bogus.dll", blob)

    def test_a_windeployqt_candidate_with_no_place_to_go_is_red(self):
        """反证②：windeployqt 列了一个没处去的名字 ⇒ 必须红（Qt 的需求变了，人要来做决定）。"""
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        support.require_portable_build(self)
        saved = dict(common.QT_DROPPED)
        try:
            common.QT_DROPPED.pop("dxcompiler.dll", None)
            rc, lines = deploy_qt.crosscheck(qt_root, exe)
        finally:
            common.QT_DROPPED.clear()
            common.QT_DROPPED.update(saved)
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, blob)
        self.assertIn("dxcompiler.dll", blob)


class ThePackageHasExactlyTheWhitelistTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = support.package(cls)

    def test_no_sqldrivers_no_translations_no_shader_compiler(self):
        for rel in common.walk_files(self.stage):
            first = rel.split("/")[0].lower()
            self.assertNotIn(first, common.QT_FORBIDDEN_DIRS, rel)
            self.assertNotIn(rel.split("/")[-1].lower(), common.QT_FORBIDDEN_NAMES, rel)
        rc, lines = check_portable.check_forbidden(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_dropping_a_required_plugin_turns_the_judge_red(self):
        """★ 票 03 的指定反证 ★ 从副本里删掉 platforms/qwindows.dll ⇒ 判据必须红并点名。"""
        tmp = tempfile.mkdtemp(prefix="t03-drop-")
        try:
            copy = os.path.join(tmp, "pkg")
            shutil.copytree(self.stage, copy)
            os.remove(os.path.join(copy, "platforms", "qwindows.dll"))
            rc, lines, _manifest = check_portable.check_tree(copy, dumpbin=False)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn("platforms/qwindows.dll", blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_import_closure_covers_every_qt_dll(self):
        tool, tried = common.find_dumpbin()
        if tool is None:
            self.fail("找不到 dumpbin（导入表闭包要它）：%s" % "; ".join(tried))
        rc, lines = deploy_qt.dependency_closure(self.stage, tool)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_manifest_records_the_qt_version_and_the_whitelist(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        self.assertEqual(manifest["qt"]["version"], verify_qt.QT_VERSION)
        self.assertEqual(sorted(manifest["qt"]["whitelist"]),
                         sorted(deploy_qt.whitelist_paths()))
        packaged = {entry["path"] for entry in manifest["qt"]["files"]}
        self.assertEqual(packaged, set(deploy_qt.whitelist_paths()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
