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
#: 这轮跑里 `<前缀>/Lib` 的**唯一一份**物理拷贝。八条用例里六条各造一份"最小运行时"，而
#: `Lib/` 是**一条不可变的树**（本模块里没有任何一条用例写过它，见 stage_runtime 的注释），
#: 所以它只搬一遍；每条用例的 `runtime/Lib` 改为一条指向它的**目录联接**（junction），不是拷贝。
#: 它住在 TMP **外面**：setUpClass 只删 TMP，于是"上一轮留下的东西"从 6 棵物理树变成 6 条联接
#: （联接本体 0 字节），共享那棵由 stage_shared_lib 连同前缀一起删掉重来。
SHARED_LIB_ROOT = os.path.join(ROOT, "build", "test-tmp", "python-home-shared")
SHARED_LIB = os.path.join(SHARED_LIB_ROOT, "Lib")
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
            ("the interpreter prefix running this suite (one from the pinned series)", os.path.dirname(os.path.abspath(sys.executable)))]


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
            lines.append("[SKIP]   %s: not set" % label)
            continue
        has_exe = os.path.isfile(os.path.join(path, "python.exe"))
        has_lib = os.path.isdir(os.path.join(path, "Lib"))
        has_dll = library_dll(path) is not None
        usable = has_exe and has_lib and has_dll
        lines.append("[SKIP]   %s: %s (python.exe=%s, Lib/=%s, python3XX.dll=%s)"
                     % (label, path, "present" if has_exe else "absent", "present" if has_lib else "absent",
                        "present" if has_dll else "absent"))
        if label.startswith("$"):
            if path and not usable:
                return None, lines + ["[SKIP]   explicitly given but incomplete => the caller turns red, it does not fall back to the automatic candidates"]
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
    return ("no CPython prefix that can build a \"minimal runtime\" was found (the prefix needs python.exe, Lib/ and python3XX.dll all at once).\n"
            "the candidates tried, in lookup order:\n" + "\n".join(lines) + "\n"
            "how to get it back: run with an interpreter from the pinned series (%s), or give $%s=<prefix> explicitly; "
            "the pinned series is in tools/verify_python_pin.py (= %s).") % (sys.executable, RUNTIME_ENV, pin.PIN_SERIES)


def junction(link, target):
    """在 `link` 上建一条指向 `target` 的**目录联接**（junction），返回 mklink 自己的输出。

    为什么是联接不是符号链接：符号链接要 SeCreateSymbolicLinkPrivilege（管理员或开发者模式），
    目录联接不要 —— 普通账号就能建。硬链接也不行：文件不能跨卷（开发前缀在 C:、暂存目录在 D:）。
    联接对本仓的 `directory_exists`/`file_exists`（`GetFileAttributesW`，顺着重解析点解析过去）与
    对 CPython 都完全透明：它看起来就是一个普通目录。

    幂等：`link` 已经是指向 `target` 的那条联接就当无事发生；**别的东西**占着 `link` 就点名报错
    —— 绝不落上去，也绝不替调用方把它删掉重来（`stage()` 先 `shutil.rmtree(root)` 再 `makedirs`，
    这个顺序保持不变，所以正常路径上 `link` 一定是不存在的）。
    """
    if not os.path.isdir(target):
        raise AssertionError("mklink /J: the target is not a directory: %s" % target)
    if os.path.lexists(link):
        if os.path.realpath(link) == os.path.realpath(target):
            return "already a junction to %s" % target
        raise AssertionError("mklink /J: refusing to drop a junction onto something that is already there: %s" % link)
    proc = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "mklink", "/J", link, target],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("mklink /J failed: rc=%d, %s -> %s\n%s"
                             % (proc.returncode, link, target, proc.stdout + proc.stderr))
    if os.path.realpath(link) != os.path.realpath(target):
        raise AssertionError("mklink /J said rc=0 but %s does not resolve to %s" % (link, target))
    return proc.stdout.strip()


def stage_shared_lib(source):
    """把 `<source>/Lib` 搬成**这轮跑唯一的那棵**共享树，返回它的路径。

    每轮跑都重来一遍（整棵先删再搬），不跨轮复用：前缀换过的那一轮拿到的一定是**那份**前缀的树，
    不可能是上一轮的残留。省掉的那五遍是纯冗余（这条树按约定没人写），这一遍不是。
    """
    shutil.rmtree(SHARED_LIB_ROOT, ignore_errors=True)
    os.makedirs(SHARED_LIB_ROOT, exist_ok=True)
    shutil.copytree(os.path.join(source, "Lib"), SHARED_LIB)
    return SHARED_LIB


def shared_lib():
    """这轮跑里已经 stage 好的那棵共享树。`setUpClass` 在任何一条用例跑之前一定先 stage 过一遍。"""
    if not os.path.isdir(SHARED_LIB):
        raise AssertionError(
            "the shared Lib tree is not there: %s\n"
            "setUpClass stages it (stage_shared_lib) before any case runs; anything that stages a runtime "
            "outside that fixture has to call stage_shared_lib itself." % SHARED_LIB)
    return SHARED_LIB


def stage_runtime(dest, source, make_pth=True, private_lib=False):
    """造一份"最小运行时"。`._pth` 的命名与内容一个字没动，只改了 `Lib/` 从哪来。

    `Lib/` 默认**不再拷贝**：它是一条指向这轮跑那棵共享树的**目录联接**。载重前提（动手前复核过）：
    这个模块里 `Lib` 只出现在三处 —— 探测候选前缀（`find_runtime` 的 `os.path.isdir(.../Lib)`）、
    这里建联接、以及 `._pth` 里那行 `Lib\n` 的**内容**（写的是 `._pth` 这个文件，不是 `Lib/`）。
    八条用例对 staged 树的写只有三处，全在 `runtime/` 顶层或 `root/` 下：改 `._pth` 的内容、
    改 `._pth` / `python314*` 的**名字**、把整个 `runtime/` 删掉重建。`runtime/Lib/` 里一个字节都没写。

    `private_lib=True` 是**"自己拷一份"的出口**：将来哪条用例要**写** `Lib`，就走这一条
    （`self.stage(name, private_lib=True)`，见 `PythonHomeIsRelativeToTheExeTest.stage`）。共享那棵
    按约定是只读的 —— 顺着联接写进去，另外五条用例会看见。
    """
    os.makedirs(dest, exist_ok=True)
    dll = library_dll(source)
    assert dll, "the source prefix has no python3XX.dll: %s" % source
    shutil.copyfile(os.path.join(source, "python.exe"), os.path.join(dest, "python.exe"))
    shutil.copyfile(os.path.join(source, dll), os.path.join(dest, dll))
    lib = os.path.join(dest, "Lib")
    if private_lib:
        shutil.copytree(os.path.join(source, "Lib"), lib)
    else:
        junction(lib, shared_lib())
    pth = dll.replace(".dll", "._pth")
    if make_pth and not os.path.isfile(os.path.join(dest, pth)):
        with open(os.path.join(dest, pth), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("Lib\n.\n")
    return dll


@unittest.skipUnless(os.name == "nt", "ticket 01's relative location only holds on Windows (this repo's packaging scope)")
class PythonHomeIsRelativeToTheExeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("the mmdm.exe under test is not there: %s (run mise run test to build it first)" % MMDM)
        cls.source, cls.lines = find_runtime()
        cls.explicit = os.environ.get(RUNTIME_ENV, "")
        if cls.source is None and not cls.explicit:
            raise unittest.SkipTest(missing_reason(cls.lines))
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        # 这轮跑唯一的一次 `copytree(<前缀>/Lib)`：下面每条用例的 `runtime/Lib` 都是指向它的联接。
        stage_shared_lib(cls.source)

    def setUp(self):
        if self.explicit and self.source is None:
            self.fail("$%s points at an incomplete CPython prefix => red (it does not fall back to the automatic candidates):\n%s"
                      % (RUNTIME_ENV, "\n".join(self.lines)))

    def stage(self, name, private_lib=False):
        """造一条用例的现场。`private_lib=True` ⇒ `runtime/Lib` 是一份**自己的**物理拷贝，

        而不是指向共享那棵的联接：**要写 `Lib` 的用例走这一条**（今天六条都不需要，所以默认联接）。
        """
        root = os.path.join(TMP, name)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for item in os.listdir(os.path.dirname(MMDM)):
            low = item.lower()
            if low.startswith("python3") and low.endswith(".dll"):
                shutil.copyfile(os.path.join(os.path.dirname(MMDM), item), os.path.join(root, item))
        shutil.copyfile(MMDM, os.path.join(root, "mmdm.exe"))
        stage_runtime(os.path.join(root, "python"), self.source, private_lib=private_lib)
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
        self.assertIsNotNone(found, "the runtime did not report its own version:\n" + blob)
        self.assertEqual(pin.series_of(found.group(1)), pin.PIN_SERIES,
                         "the series of the minimal runtime next to the exe %s != the pinned series %s:\n%s"
                         % (pin.series_of(found.group(1)), pin.PIN_SERIES, blob))
        self.assertIn("JSON_OK", blob, blob)
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(),
                      "it did not use the runtime next to the exe:\n" + blob)
        baked, _info = baked_home(root)
        self.assertTrue(baked, "a development build should carry a compile-time home, otherwise this case has no resolving power:\n" + blob)
        self.assertNotIn(norm(baked).lower(), norm(proc.stdout).lower(),
                         "but it ran the **compile-time baked home** instead (the minimal runtime next to the exe was not used):\n" + blob)

    def test_python_info_says_which_runtime_and_where_it_looked(self):
        root = self.stage("info")
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: portable", blob, blob)
        self.assertIn("python abi: ", blob, blob)
        self.assertIn("baked MMDM_PYTHON_HOME:", blob, blob)
        self.assertIn("[candidate]", blob, "the candidate table must be printed line by line (including the ones looked for but absent):\n" + blob)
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
                        "the runtime taken from has no ._pth (this case builds its counter-proof on it): %s" % os.listdir(runtime))
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "._pth was renamed to a different ABI yet it still ran: %s" % blob)
        self.assertNotIn("SHOULD NOT RUN", proc.stdout, blob)

    def test_the_pth_contents_take_effect_over_the_stock_paths(self):
        root = self.stage("pth-effects")
        runtime = os.path.join(root, "python")
        pth = [n for n in os.listdir(runtime) if n.lower().endswith("._pth")]
        self.assertTrue(pth, "the runtime taken from has no ._pth: %s" % os.listdir(runtime))
        with open(os.path.join(runtime, pth[0]), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("no-such-lib-dir\n")
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0,
                        "._pth points at a place that does not exist, yet the standard library was still found (so ._pth did not take effect):\n" + blob)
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
        self.assertNotEqual(proc.returncode, 0, "the runtime is unusable yet it is still green:\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn(norm(runtime).lower(), norm(blob).lower(),
                      "if red, it must name that one unusable runtime directory:\n" + blob)
        self.assertIn("[candidate]", blob, "if red, it must list **all** the candidates it looked for:\n" + blob)
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc2 = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                    cwd=root, env=unset_mmdm_env())
        blob2 = proc2.stdout + proc2.stderr
        self.assertNotEqual(proc2.returncode, 0, blob2)
        self.assertNotIn("SHOULD NOT RUN", proc2.stdout,
                         "the runtime is unusable yet the script still ran (it silently fell back to the build machine's copy):\n" + blob2)

    def test_an_abi_mismatch_next_to_the_exe_is_red(self):
        root = self.stage("abi")
        runtime = os.path.join(root, "python")
        mismatched = []
        for item in os.listdir(runtime):
            if item.lower().startswith("python314"):
                other = item.replace("python314", "python313")
                os.rename(os.path.join(runtime, item), os.path.join(runtime, other))
                mismatched.append((item, other))
        self.assertTrue(mismatched, "there is no python314* to modify: %s" % os.listdir(runtime))
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the ABI does not match yet it is still green:\n" + blob)
        self.assertIn("[FAIL]", blob)
        self.assertIn("3.13", blob, "if red, it must name the ABI set it **found**:\n" + blob)
        self.assertIn("3.14", blob, "if red, it must name the **expected** ABI set (the one the exe was compiled against):\n" + blob)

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
        self.assertTrue(baked, "a development build should carry a compile-time home to fall back to:\n" + blob)
        self.assertIn(norm(baked).lower(), norm(blob).lower(),
                      "the fallback notice must name **the compile-time home it fell back to**:\n" + blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
