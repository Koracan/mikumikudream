#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：运行时相对 exe 定位 Python 家目录。

被钉住的三件事（票面逐条）：

  * **正控**：把构建产物拷到一个干净目录、连同一个最小运行时，它能起来并 `import` 到标准库；
  * **反证 ①**：exe 旁的运行时**用不了**（缺件 / ABI 不符）⇒ **红**并**点名找过哪些路径**，
    不是静默回退到构建机那条路径；
  * **反证 ②**：两侧版本不一致 ⇒ **红**。

「最小运行时」的取材（**不进包、也不入库**，`docs/agents/dsh-layout.md` 的 (b) 类）：

  * 优先 `$MMDM_PYTHON_RUNTIME`（显式覆盖；**指错就是红**，不回落到自动候选）；
  * 否则用「跑本套件的那个解释器」自己的前缀（`docs/build/python-pin.md`：它就是被 pin 的那一份）；
  * 两者都不成 ⇒ **响亮 skip**（理由里带：缺哪一个具体目录、按顺序找过的全部候选、取回命令）。

为什么**不**拿官方 embeddable 包当默认取材：那要联网下载（11.9 MB），而本用例要判的是
「exe 会不会去找它旁边的运行时」，不是"包里的标准库是不是官方那份"——后者是票 02 的活。
本用例用 `sys.prefix` 那一份（它已经在盘上、而且就是被 pin 的那一份）造一个形状相同的运行时目录。
"""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import verify_python_pin as pin  # noqa: E402 —— pin 的唯一来源

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
# 测试产物落 build/（已被 .gitignore 覆盖）；不落 %TEMP%，因为子进程环境是空的。
TMP = os.path.join(ROOT, "build", "test-tmp", "python-home")
RUNTIME_ENV = "MMDM_PYTHON_RUNTIME"


def run(argv, cwd=None, env=None, timeout=300):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd, env=env)


def unset_mmdm_env(extra=None):
    """剥掉全部 MMDM_* 与 PYTHON*（判据必须在"什么都没设"的子进程里成立）。"""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("MMDM_") and not k.startswith("PYTHON")}
    env.update(extra or {})
    return env


def norm(text):
    """判路径用：分隔符统一成正斜杠（Windows 上两种都会出现）。"""
    return (text or "").replace("\\", "/")


def runtime_candidates():
    """按查找顺序给出候选（标签, 路径）。"""
    return [("$%s" % RUNTIME_ENV, os.environ.get(RUNTIME_ENV, "")),
            ("跑本套件的解释器前缀（= pin 的那一份）", os.path.dirname(os.path.abspath(sys.executable)))]


def library_dll(prefix):
    """前缀里那个 python3XX.dll（不是 python3.dll）的文件名；没有 -> None。"""
    if not os.path.isdir(prefix):
        return None
    for name in os.listdir(prefix):
        low = name.lower()
        if low.startswith("python3") and low.endswith(".dll") and low != "python3.dll":
            return name
    return None


def find_runtime():
    """-> (目录, 逐条说明)；显式给了却不在 -> (None, 说明)（调用方**红**，不回落到自动候选）。"""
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


def missing_reason(lines):
    return ("找不到能造\"最小运行时\"的 CPython 前缀（需要前缀里同时有 python.exe、Lib/、python3XX.dll）。\n"
            "按查找顺序找过的候选：\n" + "\n".join(lines) + "\n"
            "取回途径：用 pin 的那一份解释器跑（%s），或显式给 $%s=<前缀>；"
            "pin 的版本见 tools/verify_python_pin.py（= %s）。") % (sys.executable, RUNTIME_ENV, pin.PIN_VERSION)


def stage_runtime(dest, source, make_pth=True):
    """在 dest 造一个**形状相同**的运行时目录：python.exe + python3XX.dll + Lib/ (+ ._pth)。

    `make_pth`：取材的那一份（本机安装的 CPython）本来没有 `._pth`，而 embeddable 形态必须有，
    所以补一份**形状相同**的进来 —— 补的是"官方包里就是这些行"（`python3XX.zip` + `.`；
    这里没有 zip，就用 `Lib` + `.`）。它是本用例的反证③能成立的前提，也让正控走的是**真那条路**
    （运行期自己读 `._pth` 决定 sys.path），而不是碰巧靠 config.home 混过去。
    """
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
            raise unittest.SkipTest("被测的 mmdm.exe 不在：%s（先跑 tools\\test.bat 构建）" % MMDM)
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
        """干净目录 + 最小运行时：exe 与 python3XX.dll 在根，运行时在 python/。"""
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

    # ---- 正控 ----

    def test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib(self):
        """★ 主钉 ★ 拷到一个干净目录 + 一个最小运行时 ⇒ 起来，并且**真的 import 到标准库**。"""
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
        self.assertIn("VER " + pin.PIN_VERSION, blob, blob)
        self.assertIn("JSON_OK", blob, blob)
        # ★ 关键判据：用的是**exe 旁边**那一份，而不是构建机那条编译期路径。
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(),
                      "没有用 exe 旁边那一份运行时：\n" + blob)
        self.assertNotIn(norm(os.path.dirname(os.path.abspath(sys.executable))).lower(),
                         norm(proc.stdout).lower(),
                         "跑的却是构建机那一份运行时（编译期写死的 home）：\n" + blob)

    def test_python_info_says_which_runtime_and_where_it_looked(self):
        """`--python-info` 是判据出口：来源、ABI、编译期写的值、按顺序找过的候选，逐条都在。"""
        root = self.stage("info")
        proc = run([os.path.join(root, "mmdm.exe"), "--python-info"], cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: portable", blob, blob)
        self.assertIn("python abi: ", blob, blob)
        self.assertIn("baked MMDM_PYTHON_HOME:", blob, blob)
        self.assertIn("[candidate]", blob, "候选表必须逐条打出来（含找过但不在的）：\n" + blob)
        self.assertIn(norm(os.path.join(root, "python")).lower(), norm(blob).lower(), blob)
        # 这个出口**不加载** CPython：连运行时都找不到的目录里也得能跑出结论（见下一条反证）。
        self.assertNotIn("[TRACE]", blob)

    def test_the_flag_rejects_an_extra_argument(self):
        """`--python-info` 与 `--version` 同一纪律：多一个参数就拒绝，不许静默丢弃。"""
        proc = run([MMDM, "--python-info", "extra"], env=unset_mmdm_env())
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--python-info takes no arguments", proc.stderr)

    def test_the_pth_file_is_named_after_the_abi(self):
        """★ 反证 ③ ★ 把 exe 旁那份 ._pth 改成别的 ABI ⇒ 它就不再被认，脚本跑不起来。

        ._pth 的名字里嵌着 ABI（python314._pth）：名字错了 = 读不到 = 标准库找不到，
        而症状只是一句 Failed to import encodings。所以它必须**按 ABI 算**，不许随便挑一个。
        """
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
        # 名字对了才读得到：换一个 ABI 名字之后 ._pth 查不到 ⇒ 标准库找不到 ⇒ 脚本跑不起来。
        script = os.path.join(root, "probe.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("print(\"SHOULD NOT RUN\")\n")
        proc = run([os.path.join(root, "mmdm.exe"), "-b", "--python", script],
                   cwd=root, env=unset_mmdm_env())
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "._pth 的名字换了 ABI 却还是跑起来了：%s" % blob)
        self.assertNotIn("SHOULD NOT RUN", proc.stdout, blob)

    def test_the_pth_contents_take_effect_over_the_stock_paths(self):
        """★ 反证 ④ ★ 把 ._pth 指向一个不存在的地方 ⇒ **标准库就找不到**了。

        这条钉的是「._pth 的内容真的进了 sys.path」，而不是"靠 config.home 碰巧混过去"：
        exe 旁边那一份是 stock 布局（有 Lib/），如果 ._pth 被忽略，Lib/ 就会被找到、
        脚本照样跑起来 ⇒ 这条用例就绿 —— 那正是"守卫空转"的样子。
        """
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

    # ---- 反证 ①：exe 旁的运行时用不了 ⇒ 红 + 点名全部候选 ----

    def test_a_broken_runtime_next_to_the_exe_is_red_by_name(self):
        """★ 反证 ① ★ 把 exe 旁那个运行时目录挖空 ⇒ **红**，并点名找过的全部候选。

        判据的两半都要在：
          * **红**（rc ≠ 0）—— 不许静默回退到编译期那条路径；
          * 话里**点名找过的全部候选**（含"存在但 ABI 读不出来"的那一条）。
        """
        root = self.stage("broken")
        runtime = os.path.join(root, "python")
        # 造出「目录在盘上、但这一份是什么 ABI 读不出来」：目录里只留一个不像运行时的文件。
        # （**不动** exe 旁边那两个 python3XX.dll —— 它们得在，进程才起得来；本用例判的是
        #  "exe 会不会去用它旁边那一份运行时"，不是"缺 DLL 时加载器报什么"。）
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
        # 而且不许退化成"默默用了编译期那条"：run_python_script 也得红。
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
        """★ 反证 ② ★ 把包里的运行时改成另一个 ABI（3.13）⇒ 红，并点名两个版本。"""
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
        """回退是**可见**的：exe 旁边没有可用的 runtime 时，提示里点名那条编译期路径。"""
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
        # 编译期那条路径在这台机器上存在（本用例的前置就是它跑得起来）⇒ 走回退，并且**说出来**。
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: baked", blob, blob)
        self.assertIn("[WARN]", blob,
                      "回退必须有一条可见提示（静默沿用构建机路径是票 01 要消灭的失败模式）")
        self.assertIn(norm(os.path.dirname(os.path.abspath(sys.executable))).lower(),
                      norm(blob).lower(), blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
