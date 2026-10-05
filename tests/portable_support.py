#!/usr/bin/env python3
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
MISE = "mise"
TMP = os.path.join(ROOT, "build", "test-tmp", "portable")
STAGE_ROOT = os.path.join(TMP, "stage")
DIST = os.path.join(TMP, "dist")
CLEAN_ROOT = os.path.join(os.environ.get("TEMP") or TMP, "mmdm-portable-accept")
#: 便携 exe 目录与打包脚本认同一个覆盖变量（理由行里已经在说"$…可以覆盖"，这里要真的认它）。
#:   判据拿它去和 exe 自己报出来的数据根**逐字**比（那个根是绝对的），所以这里交给调用方的
#:   必须是绝对路径：mise.toml 里那个默认值是相对的（build/portable-build），相对值按仓库根解析。
PORTABLE_EXE_DIR = os.path.abspath(os.path.join(
    ROOT, os.environ.get(pack_portable.EXE_DIR_ENV) or os.path.join("build", "portable-build")))

PACK_TIMEOUT = 1800
BUILD_TIMEOUT = 3600

#: 整跑的前置阶段打完包后，用这两个变量把产物交给各模块（模块只读它，不再各打一份）。
PACKAGE_ZIP_ENV = "MMDM_TEST_PACKAGE_ZIP"
PACKAGE_STAGE_ENV = "MMDM_TEST_PACKAGE_STAGE"


def _skip(reason):
    # skipTest() 只有绑在实例上才存在：从 setUpClass 那类“类上的调用点”调它拿到的是函数本身，
    # 于是 TypeError 而不是跳过。抛 SkipTest 两头都对。
    raise unittest.SkipTest(reason)


def portable_build_available():
    missing = [name for name, _package in common.EXE_MAP
               if not os.path.isfile(os.path.join(PORTABLE_EXE_DIR, name))]
    return (not missing), missing


def portable_build_reason(missing):
    return ("the portable build products are not there: %s is missing %s\n"
            "  paths searched: %s ($%s can override it)\n"
            "  fetch back with: mise run portable-build\n"
            "  (it sets MMDM_BUILD_DIR=%s and MMDM_PORTABLE_BUILD=ON, then calls mise run build;\n"
            "   without MMDM_QT_ROOT the GUI target takes no part in the build => mmdm_gui.exe will be missing)"
            % (PORTABLE_EXE_DIR, ", ".join(missing), PORTABLE_EXE_DIR,
               pack_portable.EXE_DIR_ENV, PORTABLE_EXE_DIR))


def package_prerequisites():
    """共享前置阶段能不能打这个包：(ok, 不能的理由)。**缺件不是失败** —— 由模块自己 skip 并说清缺什么。"""
    ok, missing = portable_build_available()
    if not ok:
        return False, portable_build_reason(missing)
    try:
        deploy_qt.require_qt()
    except deploy_qt.QtUnavailable as exc:
        return False, str(exc)
    try:
        python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        return False, str(exc)
    try:
        deploy_crt.require_crt_dir()
    except deploy_crt.CrtUnavailable as exc:
        return False, str(exc)
    return True, ""


def require_qt(_testcase=None):
    try:
        return deploy_qt.require_qt()
    except deploy_qt.QtUnavailable as exc:
        _skip(str(exc))


def require_python_embed(_testcase=None):
    try:
        return python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        _skip(str(exc))


def require_crt(_testcase=None):
    try:
        path, label, _cands, toolset = deploy_crt.require_crt_dir()
        return path, label, toolset
    except deploy_crt.CrtUnavailable as exc:
        _skip(str(exc))


def require_portable_build(_testcase=None):
    ok, missing = portable_build_available()
    if not ok:
        _skip(portable_build_reason(missing))
    return PORTABLE_EXE_DIR


def build_portable(timeout=BUILD_TIMEOUT):
    """走 mise 那条便携构建任务（tools/pack_portable.py 之前必须先有便携构建的产物）。"""
    argv = [MISE, "run", "portable-build"]
    env = dict(os.environ)
    env["MISE_TRUSTED_CONFIG_PATHS"] = ROOT
    try:
        proc = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run %s: %s" % (" ".join(argv), exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def package_paths(exe_dir=None, stage_root=None, dist=None):
    """默认那份包的 (zip, 解包目录)：前置阶段与消费者说的必须是同一份。"""
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    return (os.path.join(dist or DIST, name + ".zip"),
            os.path.join(stage_root or STAGE_ROOT, name))


def pack_argv(exe_dir=None, stage_root=None, dist=None, extra=()):
    return [PYTHON, os.path.join(TOOLS, "pack_portable.py"),
            "--exe-dir", exe_dir or PORTABLE_EXE_DIR,
            "--stage-root", stage_root or STAGE_ROOT,
            "--dist", dist or DIST] + list(extra)


def package_handoff():
    """整跑的前置阶段有没有把包交过来：(zip, stage) 或 None。"""
    zip_path = os.environ.get(PACKAGE_ZIP_ENV)
    stage = os.environ.get(PACKAGE_STAGE_ENV)
    if not zip_path or not stage:
        return None
    if not os.path.isfile(zip_path) or not os.path.isfile(os.path.join(stage, common.MANIFEST_NAME)):
        return None
    return zip_path, stage


def run_pack(exe_dir=None, stage_root=None, dist=None, extra=(), timeout=PACK_TIMEOUT):
    argv = pack_argv(exe_dir, stage_root, dist, extra)
    dist = dist or DIST
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    try:
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run the packaging script: %s" % exc, None
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), os.path.join(dist, name + ".zip")


def package(_testcase=None, extra=()):
    handoff = package_handoff() if not extra else None
    if handoff is not None:
        return handoff[0], handoff[1], "[STAGE] using the one the whole run prestage packaged: %s" % handoff[0]
    require_qt()
    require_python_embed()
    require_crt()
    exe_dir = require_portable_build()
    if not os.path.isfile(os.path.join(exe_dir, common.GUI_BUILD_NAME)):
        _skip("the portable build does not contain %s (did the GUI target take no part in the build?): %s\n"
              "  fetch back with: mise run portable-build (MMDM_QT_ROOT=... has to be given first)"
              % (common.GUI_BUILD_NAME, exe_dir))
    zip_path, stage = package_paths()
    rc, blob, _zip = run_pack(exe_dir, extra=extra)
    if rc == 4:
        _skip("the packaging script says something is missing (rc=4):\n" + blob)
    if rc != 0:
        raise AssertionError("packaging failed (rc=%d):\n%s" % (rc, blob))
    return zip_path, stage, blob


_PACKAGE_CACHE = {}


def package_once(testcase, extra=()):
    if "result" not in _PACKAGE_CACHE:
        _PACKAGE_CACHE["result"] = package(testcase, extra=extra)
    return _PACKAGE_CACHE["result"]


def stale_package():
    result = _PACKAGE_CACHE.get("result")
    if not result:
        return True
    zip_path, stage, _blob = result
    return not (os.path.isfile(zip_path) and os.path.isfile(os.path.join(stage, common.MANIFEST_NAME)))


def unpack_to(zip_path, dest):
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)
    names = common.extract_zip(zip_path, dest)
    tops = {name.split("/", 1)[0] for name in names}
    if len(tops) != 1:
        raise AssertionError("the zip does not have a single top-level directory: %r" % sorted(tops))
    return os.path.join(dest, tops.pop())
KEEP_ENV = common.KEEP_ENV
purified_env = common.purified_env


def run_in(testcase, argv, cwd, env=None, timeout=900):
    try:
        return subprocess.run(argv, cwd=cwd, env=env if env is not None else purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        testcase.fail("cannot run %r: %s" % (argv, exc))
