#!/usr/bin/env python3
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
                      "the headless path needs qoffscreen.dll (measured: without collecting it this package does not start)")
        self.assertIn("platforms/qoffscreen.dll", common.QT_EXTRA,
                      "every entry the whitelist has beyond windeployqt needs its reason written down in QT_EXTRA")

    def test_an_extra_whitelist_entry_without_a_reason_is_red(self):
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

    def test_a_really_used_dll_dropped_from_the_whitelist_is_red(self):
        """★ 票 15 改过这一条 ★ 弹掉一个**真被用到**的 Qt 运行库 ⇒ 交叉核对必须红并点名它。

        为什么不再拿 dxcompiler.dll 做这一条的反证（票 06 那条臂就是这么写的）：那个候选**不是**
        我们 pin 的那一份 Qt 带出来的 —— 本机实测 $QT/bin 里没有它，它是 windeployqt 从 PATH 上**别的**
        东西里找到的（"D:\\Program Files\\Video2X Qt6"、Windows SDK 的 bin）。于是那条臂判的是
        「跑它那台机器的 PATH 上恰好装了什么」，而不是「我们要打包的那一份 Qt 需要什么」。

        windeployqt_env() 现在把 PATH 收成**只有 pin 的那一份 Qt 的 bin**（见 tools/deploy_qt.py），
        候选清单于是与机器无关；这一条改用一条**确定会被列出来**的候选（Qt6Network.dll：控制端口走
        的就是它）做反证，红得起来也与机器无关。
        """
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        support.require_portable_build(self)
        self.assertIn("Qt6Network.dll", common.QT_DLL_WHITELIST,
                      "the counter-evidence of this one assumes Qt6Network.dll is in the whitelist (it is the one the control port uses)")
        saved = tuple(common.QT_DLL_WHITELIST)
        try:
            common.QT_DLL_WHITELIST = tuple(x for x in saved if x != "Qt6Network.dll")
            rc, lines = deploy_qt.crosscheck(qt_root, exe)
        finally:
            common.QT_DLL_WHITELIST = saved
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, "dropping a dll that is really used did not go red:\n%s" % blob)
        self.assertIn("Qt6Network.dll", blob)
        rc, lines = deploy_qt.crosscheck(qt_root, exe)
        self.assertEqual(rc, 0, "it must turn green again after the restore:\n%s" % "\n".join(lines))

    def test_the_candidates_do_not_depend_on_the_machine_path(self):
        """★ 票 15 登记的常规读数 ★「PATH 里没有 Qt」时，那条臂必须仍然绿。

        windeployqt 靠 PATH 解析依赖，而它的候选清单会随 PATH 变（本机实测 13 / 14 / 15 三种）——
        所以这一条在**净化环境**（PATH 只有 Windows 那两个目录）里跑一遍：它必须与在真实环境里
        给出同一个清单、同一个结论。windeployqt_env() 只把 PATH 收成 pin 的那一份 Qt 的 bin，
        于是这条恒等。
        """
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        if not os.path.isfile(exe):
            support.require_portable_build(self)
        purified = common.purified_env()
        for name in ("Qt6Core.dll", "windeployqt.exe", "python.exe"):
            found, _blob = self.ask_where(purified, name)
            self.assertFalse(found, "%s is on the PATH of the purified environment anyway" % name)
        real, _blob = deploy_qt.windeployqt_candidates(qt_root, exe)
        clean, blob = deploy_qt.windeployqt_candidates(qt_root, exe, base=purified)
        self.assertEqual(sorted(clean), sorted(real),
                         "the candidate list changed with PATH => windeployqt consumes the caller environment:\n%s" % blob[-300:])
        self.assertTrue(real, "not a single candidate was listed:\n%s" % blob[-300:])
        rc, lines = deploy_qt.crosscheck(qt_root, exe, base=purified)
        self.assertEqual(rc, 0, "that arm must stay green when there is no Qt on PATH:\n%s" % "\n".join(lines))

    @staticmethod
    def ask_where(env, name):
        """在给定环境里问 Windows「这个名字在不在 PATH 上」。-> (找得到吗, 原始输出)"""
        import subprocess
        proc = subprocess.run(["where", name], env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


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
            self.fail("dumpbin was not found (the import table closure needs it): %s" % "; ".join(tried))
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
