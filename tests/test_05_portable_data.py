#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：便携数据目录 —— 数据跟着包走；包放在不可写的地方也不崩。

**会失败的路径**（本文件里真的跑）：

  * 强制走便携路（`$MMDM_DATA_MODE=portable`）⇒ 数据根必须**真的**就是 exe 旁，
    而且 config/ projects/ cache/ **真的**被建出来了（不是只打印一行声明）；
  * 强制走用户目录路（`$MMDM_DATA_MODE=user`）⇒ 数据根必须在 `%LOCALAPPDATA%` 下；
  * **真的不可写**：用 icacls 给一个目录 deny 写权限（不是"看属性位"）⇒ 探针必须判出不可写、
    退到用户目录、打出一条可见的 [WARN]，而且 **rc=0（不崩）**；把 deny 撤掉 ⇒ 必须回到便携路；
  * `$MMDM_DATA_MODE` 打错 ⇒ rc=2 并点名那个值（不许静默按自动判）；
  * `--data-dir` 多给参数 ⇒ rc=2。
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

import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402

#: 用**便携构建**的那个 CLI（票 05 的判据是产品行为，与 dev 构建无关；两个都指向同一份实现）。
MMDM_CANDIDATES = (os.path.join(support.PORTABLE_EXE_DIR, common.CLI_BUILD_NAME),
                   os.path.join(ROOT, "build", common.CLI_BUILD_NAME))


def cli_path(testcase):
    for path in MMDM_CANDIDATES:
        if os.path.isfile(path):
            return path
    testcase.fail("找不到 mmdm.exe（试过：%s）—— 先跑 tools\\build.bat 或 tools\\pack.bat --build-only"
                  % "; ".join(MMDM_CANDIDATES))


def run_data_dir(mmdm, env=None, extra=(), cwd=None):
    full = dict(os.environ)
    full.update(env or {})
    return subprocess.run([mmdm, "--data-dir"] + list(extra), cwd=cwd or os.path.dirname(mmdm),
                          env=full, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def field(blob, name):
    for line in blob.splitlines():
        if line.startswith("[INFO] %s:" % name):
            return line.split(":", 1)[1].strip()
    return None


def norm(path):
    return os.path.normcase(os.path.normpath(path)) if path else path


class TheTwoAutomaticPathsTest(unittest.TestCase):

    def test_the_portable_mode_really_puts_data_next_to_the_exe(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "portable"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(field(blob, "data mode"), "portable")
        root = field(blob, "data root")
        self.assertEqual(norm(root), norm(os.path.dirname(mmdm)),
                         "强制走便携路时数据根必须就是 exe 旁")
        for name in ("config", "projects", "cache"):
            self.assertTrue(os.path.isdir(os.path.join(root, name)),
                            "数据真的落在那儿才算数：%s 没被建出来" % name)

    def test_the_user_mode_really_lands_under_localappdata(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "user"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(field(blob, "data mode"), "user")
        root = field(blob, "data root")
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.environ.get("USERPROFILE", ""),
                                                             "AppData", "Local")
        self.assertTrue(norm(root).startswith(norm(base)),
                        "强制走用户目录路时数据根必须在 %%LOCALAPPDATA%% 下：%r" % root)

    def test_a_typo_in_the_mode_is_red_and_names_the_value(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, {"MMDM_DATA_MODE": "porable"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("porable", blob)

    def test_the_outlet_refuses_extra_arguments(self):
        mmdm = cli_path(self)
        proc = run_data_dir(mmdm, extra=["extra"])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--data-dir takes no arguments", blob)


class TheUnwritableCaseTest(unittest.TestCase):
    """★ 票 05 的硬要求 ★ 不可写时**不许崩**，而且要有可见提示说明数据落在哪。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="t05-unwritable-")
        self.ro = os.path.join(self.tmp, "ro")
        os.makedirs(self.ro)
        self.mmdm = cli_path(self)
        # 只拷 exe：--data-dir 不加载 CPython，判据只与"exe 在哪"和"那儿能不能写"有关。
        self.target = os.path.join(self.ro, common.CLI_BUILD_NAME)
        shutil.copyfile(self.mmdm, self.target)

    def tearDown(self):
        self.deny(False)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def deny(self, on):
        """用 icacls 给目录加/去写拒绝。**读属性位判不出这件事**（实测：加完 deny 之后
        FILE_ATTRIBUTE_READONLY 一点没变，而 CreateFile 已经 5 号拒绝了）。"""
        action = "/deny" if on else "/remove:d"
        target = "'%s'" % self.ro.replace("'", "''")
        # 注意：这是 **PowerShell** 的格式串，占位符是 {0}，不是 Python 的 %s。
        # 写成 %s 的话 icacls 会去找一个叫 "%s" 的账户（实测：No mapping between account names
        # and security IDs was done），deny 根本没加，失败路径反而把自己判红。
        arg = "('{0}:(WD,AD,WA)' -f $env:USERNAME)" if on else "$env:USERNAME"
        script = "icacls %s %s %s" % (target, action, arg)
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def test_a_really_unwritable_directory_falls_back_without_crashing(self):
        rc, blob = self.deny(True)
        self.assertEqual(rc, 0, "icacls 没成功（这台机器的权限模型不一样）：%s" % blob)
        try:
            proc = run_data_dir(self.target, {}, cwd=self.tmp)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0,
                             "不可写**不许崩**（rc 应当是 0）：\n%s" % out)
            self.assertEqual(field(out, "data mode"), "user",
                             "不可写时必须退到用户目录：\n%s" % out)
            self.assertIn("[WARN]", out, "降级必须**看得见**（一条 [WARN] 说明数据落在哪）：\n%s" % out)
            base = os.environ.get("LOCALAPPDATA") or ""
            if base:
                self.assertTrue(norm(field(out, "data root")).startswith(norm(base)), out)
        finally:
            self.deny(False)
        proc = run_data_dir(self.target, {}, cwd=self.tmp)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertEqual(field(out, "data mode"), "portable",
                         "deny 撤掉之后必须回到便携路（否则上面那条判的是别的东西）：\n%s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
