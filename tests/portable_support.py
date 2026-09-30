#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携打包那批用例的**共用支撑**（它不是用例：文件名不以 test_ 开头，run_all.py 不会收它）。

被三件事共用：

  * **建一次便携构建**（`build/portable-build/`，票 06 的「不烘构建机绝对路径」那一次构建）——
    第一次跑到就建，之后复用；建不动就**响亮 skip**（原因 + 路径 + 取回命令）；
  * **打一次包**（`tools/pack_portable.py`）——判据与被判的产物都从这里来；
  * **净化环境**（票 09）：剥掉 PATH 上的 Qt / Python、清空所有 `MMDM_*`、cwd 不在仓库里。
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check_portable          # noqa: E402
import deploy_crt              # noqa: E402
import deploy_qt               # noqa: E402
import pack_portable           # noqa: E402
import portable_common as common   # noqa: E402
import python_embed            # noqa: E402
import verify_qt               # noqa: E402

PYTHON = sys.executable
#: 一次性产物都住在 build 下（gitignore 覆盖）—— 一个字节都不许落进仓库外没规矩的地方。
TMP = os.path.join(ROOT, "build", "test-tmp", "portable")
STAGE_ROOT = os.path.join(TMP, "stage")
DIST = os.path.join(TMP, "dist")
#: 解压/验收的地方：**仓库外**（票 09 要求 cwd 不在仓库里）。
CLEAN_ROOT = os.path.join(os.environ.get("TEMP") or TMP, "mmdm-portable-accept")
PORTABLE_EXE_DIR = os.path.join(ROOT, "build", "portable-build")

PACK_TIMEOUT = 1800
BUILD_TIMEOUT = 3600


def portable_build_available():
    """便携构建的两个 exe 都在？->（是否, 缺哪些）"""
    missing = [name for name, _package in common.EXE_MAP
               if not os.path.isfile(os.path.join(PORTABLE_EXE_DIR, name))]
    return (not missing), missing


def portable_build_reason(missing):
    return ("便携构建的产物不在：%s 里缺 %s\n"
            "  找过的地方：%s（$%s 可以覆盖）\n"
            "  取回：cmd //c \"tools\\pack.bat\" --build-only\n"
            "  （它设 MMDM_BUILD_DIR=%s 与 MMDM_PORTABLE_BUILD=ON，再调 tools\\build.bat；\n"
            "   没设 MMDM_QT_ROOT 时 GUI 目标不参与构建 ⇒ 会缺 mmdm_gui.exe）"
            % (PORTABLE_EXE_DIR, ", ".join(missing), PORTABLE_EXE_DIR,
               pack_portable.EXE_DIR_ENV, PORTABLE_EXE_DIR))


def require_qt(testcase):
    """Qt 不在就**响亮 skip**（原因 + 全部候选 + 取回命令）。返回 Qt 安装根。"""
    try:
        return deploy_qt.require_qt()
    except deploy_qt.QtUnavailable as exc:
        testcase.skipTest(str(exc))


def require_python_embed(testcase):
    """embeddable 归档不在就**响亮 skip**（同上）。返回归档路径。"""
    try:
        return python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        testcase.skipTest(str(exc))


def require_crt(testcase):
    """VC++ 可分发目录不在就**响亮 skip**（同上）。返回 (目录, 标签, 工具集版本)。"""
    try:
        path, label, _cands, toolset = deploy_crt.require_crt_dir()
        return path, label, toolset
    except deploy_crt.CrtUnavailable as exc:
        testcase.skipTest(str(exc))


def require_portable_build(testcase):
    """便携构建不在就**响亮 skip**。返回 exe 目录。"""
    ok, missing = portable_build_available()
    if not ok:
        testcase.skipTest(portable_build_reason(missing))
    return PORTABLE_EXE_DIR


def build_portable(timeout=BUILD_TIMEOUT):
    """跑一次便携构建（pack.bat --build-only）。->（rc, 输出）"""
    bat = os.path.join(TOOLS, "pack.bat")
    env = dict(os.environ)
    env["MSYS_NO_PATHCONV"] = "1"
    try:
        proc = subprocess.run(["cmd", "/c", bat, "--build-only"], cwd=ROOT, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "跑不动 %s：%s" % (bat, exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_pack(exe_dir=None, stage_root=None, dist=None, extra=(), timeout=PACK_TIMEOUT):
    """跑一次打包脚本（**走命令行**，与文档里那条命令是同一条）。->（rc, 输出, zip 路径）"""
    exe_dir = exe_dir or PORTABLE_EXE_DIR
    stage_root = stage_root or STAGE_ROOT
    dist = dist or DIST
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    argv = [PYTHON, os.path.join(TOOLS, "pack_portable.py"),
            "--exe-dir", exe_dir, "--stage-root", stage_root, "--dist", dist] + list(extra)
    try:
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "跑不动打包脚本：%s" % exc, None
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), os.path.join(dist, name + ".zip")


def package(testcase, extra=()):
    """确保有一个打好的包（一次），返回（zip 路径, 暂存目录, 日志）。

    缺 Qt / 缺 embeddable 归档 / 缺便携构建 ⇒ 在里面就**响亮 skip**。
    """
    require_qt(testcase)
    require_python_embed(testcase)
    require_crt(testcase)
    exe_dir = require_portable_build(testcase)
    if not os.path.isfile(os.path.join(exe_dir, common.GUI_BUILD_NAME)):
        testcase.skipTest("便携构建里没有 %s（GUI 目标没参与构建？）：%s\n  取回：cmd //c "
                          "\"tools\\pack.bat\" --build-only（要先 set MMDM_QT_ROOT=...）"
                          % (common.GUI_BUILD_NAME, exe_dir))
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    rc, blob, zip_path = run_pack(exe_dir, extra=extra)
    if rc == 4:
        testcase.skipTest("打包脚本说缺东西（rc=4）：\n" + blob)
    if rc != 0:
        # 这里**不能**用 testcase.assertEqual：setUpClass 传进来的是**类**，而 TestCase 的断言
        # 方法要靠 __init__ 装好的 _getAssertEqualityFunc（实测：AttributeError）。
        raise AssertionError("打包失败了（rc=%d）：\n%s" % (rc, blob))
    return zip_path, os.path.join(STAGE_ROOT, name), blob


#: ★ 进程内缓存 ★ 整批用例只打一次包（run_all.py 把所有模块跑在同一个进程里）。
#: 注意：判据只会**读**这份产物；一切反证都在自己的副本上做（谁改它谁负责）。
_PACKAGE_CACHE = {}


def package_once(testcase, extra=()):
    """打一次包并缓存（跨模块共用）。返回（zip 路径, 暂存目录, 日志）。"""
    if "result" not in _PACKAGE_CACHE:
        _PACKAGE_CACHE["result"] = package(testcase, extra=extra)
    return _PACKAGE_CACHE["result"]


def stale_package():
    """缓存里那份包还在不在（不在就让下一次 package_once 重打）。"""
    result = _PACKAGE_CACHE.get("result")
    if not result:
        return True
    zip_path, stage, _blob = result
    return not (os.path.isfile(zip_path) and os.path.isfile(os.path.join(stage, common.MANIFEST_NAME)))


def unpack_to(zip_path, dest):
    """解到仓库外的一个干净目录，返回解出来的**包根**（zip 里那层单目录）。"""
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)
    names = common.extract_zip(zip_path, dest)
    tops = {name.split("/", 1)[0] for name in names}
    if len(tops) != 1:
        raise AssertionError("zip 里不是单层目录：%r" % sorted(tops))
    return os.path.join(dest, tops.pop())


#: 净化环境要保留的变量（Windows 自己需要的那几个）。**MMDM_* 一个都不留。**
KEEP_ENV = ("SystemRoot", "SystemDrive", "windir", "ComSpec", "PATHEXT", "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME", "TEMP", "TMP")


def purified_env(extra=None):
    """★ 票 09 的净化环境 ★ 剥掉 PATH 上的 Qt / Python、清空所有 `MMDM_*`。"""
    env = {name: os.environ[name] for name in KEEP_ENV if name in os.environ}
    # PATH 只留 Windows 自己那两个目录：Qt（.dsh/qt/**/bin）与 CPython 都不在上面。
    env["PATH"] = r"C:\Windows\system32;C:\Windows"
    for name in [name for name in env if name.startswith("MMDM_")]:
        del env[name]
    env["TEMP"] = env.get("TEMP") or os.environ.get("TEMP") or r"C:\Windows\Temp"
    env["TMP"] = env["TEMP"]
    env.update(extra or {})
    return env


def run_in(testcase, argv, cwd, env=None, timeout=900):
    """在一个净化过的环境里跑一条命令（cwd 由调用方给，**不在仓库里**）。"""
    try:
        return subprocess.run(argv, cwd=cwd, env=env if env is not None else purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        testcase.fail("跑不动 %r：%s" % (argv, exc))
