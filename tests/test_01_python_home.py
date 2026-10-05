#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import verify_python_pin as pin  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "python-home")
RUNTIME_ENV = "MMDM_PYTHON_RUNTIME"


def run(argv, cwd=None, env=None, timeout=300):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd, env=env)


def unset_mmdm_env(extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("MMDM_") and not k.startswith("PYTHON")}
    env.update(extra or {})
    return env


def norm(text):
    return (text or "").replace("\\", "/")


def runtime_candidates():
    return [("$%s" % RUNTIME_ENV, os.environ.get(RUNTIME_ENV, "")),
            ("跑本套件的解释器前缀（pin 的那个系列里的一份）", os.path.dirname(os.path.abspath(sys.executable)))]


def library_dll(prefix):
    if not os.path.isdir(prefix):
        return None
    for name in os.listdir(prefix):
        low = name.lower()
        if low.startswith("python3") and low.endswith(".dll") and low != "python3.dll":
            return name
    return None


def find_runtime():
    lines = []
    explicit = os.environ.get(RUNTIME_ENV, "")
    for label, path in runtime_candidates():
        if not path:
            lines.append("[SKIP]   %s：未设" % label)
            continue
        has_exe = os.path.isfile(os.path.join(path, "python.exe"))
        has_lib = os.path.isdir(os.path.join(path, "Lib"))
        has_dll = library_dll(path) is not None
        usable = has_exe and has_lib and has_dll
        lines.append("[SKIP]   %s：%s（python.exe=%s, Lib/=%s, python3XX.dll=%s）"
                     % (label, path, "在" if has_exe else "不在", "在" if has_lib else "不在",
                        "在" if has_dll else "不在"))
        if label.startswith("$"):
            if path and not usable:
                return None, lines + ["[SKIP]   显式指定了但不成套 ⇒ 调用方判红，不回落到自动候选"]
            if usable:
                return path, lines
            continue
        if usable:
            return path, lines
    return None, lines


def baked_home(root):
    """跑一次那个 exe 的 `--python-info`，读出**它自己报的**编译期 home。

    为什么不用 `sys.executable` 的前缀当代理：pin 是**系列**，构建用的 patch 与跑测试的 patch
    允许不同（3.14.6 构建 + 3.14.7 跑测试是正常组合）。这两条判据要问的是"回退到哪条编译期
    home / 跑的是不是那条 home"，那就去读它自己报的那条 —— 拿跑测试的解释器当代理，正是票 01
    要消灭的那种「我指向 X、跑的却是 Y」。返回（home 或 None, 那次运行的输出）。
    """
    proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
    blob = proc.stdout + proc.stderr
    found = re.search(r"baked MMDM_PYTHON_HOME:\s*(\S+)", blob)
    if not found:
        return None, blob
    baked = found.group(1).strip()
    return (None if baked == "(undefined)" else baked), blob


def missing_reason(lines):
    return ("找不到能造\"最小运行时\"的 CPython 前缀（需要前缀里同时有 python.exe、Lib/、python3XX.dll）。\n"
            "按查找顺序找过的候选：\n" + "\n".join(lines) + "\n"
            "取回途径：用 pin 的那个系列里的解释器跑（%s），或显式给 $%s=<前缀>；"
            "pin 的系列见 tools/verify_python_pin.py（= %s）。") % (sys.executable, RUNTIME_ENV, pin.PIN_SERIES)


def stage_runtime(dest, source, make_pth=True):
    os.makedirs(dest, exist_ok=True)
    dll = library_dll(source)
    assert dll, "取材前缀里没有 python3XX.dll：%s" % source
    shutil.copyfile(os.path.join(source, "python.exe"), os.path.join(dest, "python.exe"))
    shutil.copyfile(os.path.join(source, dll), os.path.join(dest, dll))
    shutil.copytree(os.path.join(source, "Lib"), os.path.join(dest, "Lib"))
    pth = dll.replace(".dll", "._pth")
    if make_pth and not os.path.isfile(os.path.join(dest, pth)):
        with open(os.path.join(dest, pth), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("Lib\n.\n")
    return dll


@unittest.skipUnless(os.name == "nt", "票 01 的相对定位只在 Windows 上成立（本仓库的打包范围）")
class PythonHomeIsRelativeToTheExeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("被测的 mmdm.exe 不在：%s（先跑 mise run test 构建）" % MMDM)
        cls.source, cls.lines = find_runtime()
        cls.explicit = os.environ.get(RUNTIME_ENV, "")
        if cls.source is None and not cls.explicit:
            raise unittest.SkipTest(missing_reason(cls.lines))
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)

    def setUp(self):
        if self.explicit and self.source is None:
            self.fail("$%s 指到了一份不成套的 CPython 前缀 ⇒ 红（不回落到自动候选）：\n%s"
                      % (RUNTIME_ENV, "\n".join(self.lines)))

    def stage(self, name):
        root = os.path.join(TMP, name)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for item in os.listdir(os.path.dirname(MMDM)):
            low = item.lower()
            if low.startswith("python3") and low.endswith(".dll"):
                shutil.copyfile(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        shutil.copyfile(MMDM, os.path.join(root, "mmdm.exe"))
        stage_runtime(os.path.join(root, "python"), self.source)
        return root


    def test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib(self):
        root = self.stage("clean")
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import sys, json\n"
                         "print(\"VER\", \"%d.%d.%d\" % sys.version_info[:3])\n"
                         "print(\"PREFIX\", sys.prefix)\n"
                         "print(\"JSON_OK\", json.dumps({\"k\": [1, 2, 3]}, sort_keys=True))\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        # 判据是**系列**：exe 旁边那份最小运行时可以是同一个系列里的任意 patch（patch 是事实）。
        found = re.search(r"VER (\d+\.\d+(?:\.\d+)?)", blob)
        self.assertIsNotNone(found, "运行时没有报出它自己的版本：\n" + blob)
        self.assertEqual(pin.series_of(found.group(1)), pin.PIN_SERIES,
                         "exe 旁边那份最小运行时的系列 %s != pin 的系列 %s：\n%s"
                         % (pin.series_of(found.group(1)), pin.PIN_SERIES, blob))
        self.assertIn("JSON_OK", blob, blob)
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(),
                      "没有用 exe 旁边那一份运行时：\n" + blob)
        baked, _info = baked_home(root)
        self.assertTrue(baked, "开发构建应当有一条编译期 home，本用例才有分辨力：\n" + blob)
        self.assertNotIn(norm(baked).lower(), norm(proc.stdout).lower(),
                         "跑的却是**编译期写死的那条 home**（exe 旁那份最小运行时没被用上）：\n" + blob)

    def test_python_info_says_which_runtime_and_where_it_looked(self):
        root = self.stage("info")
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: portable", blob, blob)
        self.assertIn("python abi: ", blob, blob)
        self.assertIn("baked MMDM_PYTHON_HOME:", blob, blob)
        self.assertIn("[candidate]", blob, "候选表必须逐条打出来（含找过但不在的）：\n" + blob)
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(), blob)
        self.assertNotIn("[TRACE]", blob)

    def test_the_flag_rejects_an_extra_argument(self):
        proc = run([MMDM, "--python-info", "extra"], env=unset_mmdm_env())
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--python-info takes no arguments", proc.stderr)

    def test_the_pth_file_is_named_after_the_abi(self):
        root = self.stage("pth-name")
        runtime = os.path.join(root, "python")
        renamed = []
        for item in os.listdir(runtime):
            if item.lower().endswith("._pth"):
                other = item.replace("314", "313")
                os.rename(os.path.join(runtime, item), os.path.join(runtime, other))
                renamed.append(other)
        self.assertTrue(renamed,
                        "取材的那一份运行时里没有 ._pth（本用例靠它造反证）：%s" % os.listdir(runtime))
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "._pth 的名字换了 ABI 却还是跑起来了：%s" % blob)
        self.assertNotIn("SHOULD NOT RUN", proc.stdout, blob)

    def test_the_pth_contents_take_effect_over_the_stock_paths(self):
        root = self.stage("pth-effects")
        runtime = os.path.join(root, "python")
        pth = [n for n in os.listdir(runtime) if n.lower().endswith("._pth")]
        self.assertTrue(pth, "取材的运行时里没有 ._pth：%s" % os.listdir(runtime))
        with open(os.path.join(runtime, pth[0]), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("no-such-lib-dir\n")
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0,
                        "._pth 指向了不存在的地方，标准库却还是被找到了（说明 ._pth 没生效）：\n" + blob)
        self.assertNotIn("SHOULD NOT RUN", proc.stdout, blob)


    def test_a_broken_runtime_next_to_the_exe_is_red_by_name(self):
        root = self.stage("broken")
        runtime = os.path.join(root, "python")
        shutil.rmtree(runtime)
        os.makedirs(runtime)
        with open(os.path.join(runtime, "not-a-runtime.txt"), "w", encoding="ascii") as handle:
            handle.write("this directory is on disk but is not a python runtime\n")
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "运行时用不了却还是绿的：\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn(norm(runtime).lower(), norm(blob).lower(),
                      "红的话里要点名那一个用不了的运行时目录：\n" + blob)
        self.assertIn("[candidate]", blob, "红的话里要列出找过的**全部**候选：\n" + blob)
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc2 = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                    cwd=root, env=unset_mmdm_env())
        blob2 = proc2.stdout + proc2.stderr
        self.assertNotEqual(proc2.returncode, 0, blob2)
        self.assertNotIn("SHOULD NOT RUN", proc2.stdout,
                         "运行时用不了却还是跑起了脚本（静默回退到构建机那一份）：\n" + blob2)

    def test_an_abi_mismatch_next_to_the_exe_is_red(self):
        root = self.stage("abi")
        runtime = os.path.join(root, "python")
        mismatched = []
        for item in os.listdir(runtime):
            if item.lower().startswith("python314"):
                other = item.replace("python314", "python313")
                os.rename(os.path.join(runtime, item), os.path.join(runtime, other))
                mismatched.append((item, other))
        self.assertTrue(mismatched, "没有 python314* 可改：%s" % os.listdir(runtime))
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "ABI 不符却还是绿的：\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("3.13", blob, "红的话里要点名**找到**的那一套 ABI：\n" + blob)
        self.assertIn("3.14", blob, "红的话里要点名**期望**的那一套 ABI（exe 编译时用的）：\n" + blob)

    def test_a_runtime_that_is_not_there_falls_back_visibly(self):
        root = os.path.join(TMP, "no-runtime")
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for item in os.listdir(os.path.dirname(MMDM)):
            low = item.lower()
            if low.startswith("python3") and low.endswith(".dll"):
                shutil.copyfile(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        shutil.copyfile(MMDM, os.path.join(root, "mmdm.exe"))
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: baked", blob, blob)
        self.assertIn("[WARN]", blob,
                      "the fallback needs a visible notice (silently reusing the build machine path is the failure mode ticket 01 exists to kill)")
        baked, _info = baked_home(root)
        self.assertTrue(baked, "开发构建应当有一条编译期 home 可回退：\n" + blob)
        self.assertIn(norm(baked).lower(), norm(blob).lower(),
                      "回退那条提示要点名**它回退到的那条**编译期 home：\n" + blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
