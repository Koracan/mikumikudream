#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那个 python/python.exe：净化环境里真的跑一次，标准库、绑定与内建脚本都要 import 到。

它是 exe 之外的第二份解释器（窗口的 Python 侧与 mmdm python 在 Windows 上就是跑它），路径配置读的是它加载到的
python3XX.dll 旁边那份 ._pth —— 那两个 DLL 在包根，所以这一条判的是包根那份 ._pth
写对了没有，而不是 python/ 里有没有文件。三件事（encodings / PySide6+shiboken6 /
mmdm 库）各自只在一处成立：前两件由包内的 zip 与 site-packages 给，第三件由包根的
python_scripts/ 给。._pth 的路径里没有 plugins：这个 stub 不装载插件，插件根是宿主放进 sys.path 的那一条。

判据自己造一个用户站（临时的 APPDATA 里放一个标记模块），所以机器上有没有用户站都不影响
读数：包说它自带一切，那这个标记就必须 import 不到，sys.path 也必须整个落在包内。
"""
import io
import os
import sys
import shutil
import subprocess
import tempfile

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import portable_common as common
from tools.runtime import python_embed
from tools.runtime import verify_pyside6

STUB_EXE_NAME = "python.exe"
STUB_LINE_PREFIX = "[STUB] "
STUB_TIMEOUT = 300
STUB_MARKER_NAME = "mmdm_user_site_marker"
STUB_MARKER_VALUE = "from-the-user-site"
STUB_FACTS = ("python", "prefix", "path", "usersite", "leaked", "qversion", "shiboken6", "widgets",
              "mmdm", "mmdm-window", "window")

#: 问解释器自己它的用户站在哪：APPDATA 已经是判据造的那一份，所以答案就是这一趟要种标记的地方。
USER_SITE_PROBE = "import site;print(site.getusersitepackages() or '')"

STUB_PROBE = ("import sys\n"
              "import site\n"
              "try:\n"
              "    import " + STUB_MARKER_NAME + "\n"
              "except ImportError:\n"
              "    print('[STUB] leaked none')\n"
              "else:\n"
              "    print('[STUB] leaked ' + " + STUB_MARKER_NAME + ".VALUE)\n"
              "import encodings\n"
              "from mmdm import i18n\n"
              "from mmdm import window\n"
              "import shiboken6\n"
              "from PySide6 import QtCore, QtWidgets\n"
              "print('[STUB] python ' + sys.version.split()[0])\n"
              "print('[STUB] prefix ' + sys.prefix)\n"
              "print('[STUB] path ' + ';'.join(sys.path))\n"
              "print('[STUB] usersite ' + str(site.ENABLE_USER_SITE))\n"
              "print('[STUB] qversion ' + QtCore.qVersion())\n"
              "print('[STUB] shiboken6 ' + shiboken6.__version__)\n"
              "print('[STUB] widgets ' + QtWidgets.QLabel.__name__)\n"
              "print('[STUB] mmdm ' + i18n.__file__)\n"
              "print('[STUB] mmdm-window ' + window.__file__)\n"
              "print('[STUB] window ' + str(window.window()))\n")


def stub_path(package_root):
    return os.path.join(package_root, python_embed.PYTHON_DIR_NAME, STUB_EXE_NAME)


def stub_env(package_root, appdata):
    """APPDATA 指到判据自己造的用户站；运行库就在 python/ 里，PATH 不用动。"""
    env = common.purified_env()
    env["APPDATA"] = appdata
    return env


def ask_user_site(stub, env, work, timeout):
    """-> 解释器自己报的用户站路径；问不出来时是空串。"""
    proc = subprocess.run([stub, "-c", USER_SITE_PROBE], cwd=work, env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return (proc.stdout or "").strip()


def plant_marker(user_site):
    """把标记模块种进那个用户站。-> 标记模块的路径"""
    os.makedirs(user_site, exist_ok=True)
    marker = os.path.join(user_site, STUB_MARKER_NAME + ".py")
    with open(marker, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("VALUE = %r\n" % STUB_MARKER_VALUE)
    return marker


def stub_facts(blob):
    """-> ({格子: 值}, [缺的格子])；一行一个 "<格子> <值>"，第一个词是格子名。"""
    facts = {}
    for line in str(blob).splitlines():
        if not line.startswith(STUB_LINE_PREFIX):
            continue
        key, _, value = line[len(STUB_LINE_PREFIX):].partition(" ")
        facts[key] = value.strip()
    return facts, [key for key in STUB_FACTS if not facts.get(key)]


def one_line(text, limit=400):
    flat = " | ".join(line.strip() for line in str(text).splitlines() if line.strip())
    return flat[:limit]


def check_the_stub_interpreter(package_root, timeout=STUB_TIMEOUT):
    """-> (rc, 行)。跑的是包内那个解释器本身，不是 exe 里嵌的那一份。"""
    root = os.path.abspath(package_root)
    rel = "%s/%s" % (python_embed.PYTHON_DIR_NAME, STUB_EXE_NAME)
    if not common.IS_WINDOWS:
        return 0, ["[INFO] this platform ships no stub interpreter: the runtime is the prefix under %s/, and the "
                   "package's programs embed or resolve it themselves, which the bindings criterion already drives"
                   % python_embed.PYTHON_DIR_NAME]
    stub = stub_path(root)
    if not os.path.isfile(stub):
        return 2, ["[FAIL] the package has no %s: the window's Python side and mmdm python drive the package's "
                   "Python through that file, so without it that front door is closed" % rel]
    work = tempfile.mkdtemp(prefix="mmdm-stub-interpreter-")
    try:
        env = stub_env(root, os.path.join(work, "appdata"))
        user_site = ask_user_site(stub, env, work, timeout)
        if not user_site or common.is_inside(user_site, root):
            return 2, ["[FAIL] the packaged stub interpreter reports its user site as %r, so a marker module cannot be "
                       "planted where site would look (the package is %s)" % (user_site, root)]
        marker = plant_marker(user_site)
        proc = subprocess.run([stub, "-c", STUB_PROBE], cwd=work, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, ["[FAIL] the packaged stub interpreter could not be run (%s): %s" % (rel, exc)]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    blob = (proc.stdout or "") + (proc.stderr or "")
    facts, missing = stub_facts(blob)
    if facts.get("leaked", "none") != "none":
        return 2, ["[FAIL] the packaged stub interpreter imported %s (VALUE=%r) from a user site-packages it was handed "
                   "(%s): the package ships every module it imports, so whatever this machine's Python user happens to "
                   "have installed must not be reachable from it" % (STUB_MARKER_NAME, facts["leaked"], marker)]
    if proc.returncode != 0 or missing:
        return 2, ["[FAIL] the packaged stub interpreter (%s) cannot import what the package ships (rc=%d, missing "
                   "reading(s): %s): %s" % (rel, proc.returncode, ", ".join(missing) or "none", one_line(blob))]
    lines = []
    if facts["usersite"] != "False":
        lines.append("[FAIL] the packaged stub interpreter still has site's user site enabled (site.ENABLE_USER_SITE is "
                     "%s): on a machine where that directory exists it would go on the search path (this one kept %s out "
                     "by other means, or by luck)" % (facts["usersite"], STUB_MARKER_NAME))
    if python_embed.series_of(facts["python"]) != python_embed.SERIES:
        lines.append("[FAIL] the packaged stub interpreter is Python %s and the package ships the %s series: the "
                     "python/ folder is not the copy the rest of the package was built against"
                     % (facts["python"], python_embed.SERIES))
    if facts["qversion"] != verify_pyside6.PIN:
        lines.append("[FAIL] the bindings inside the stub interpreter answer Qt %s and the pin is %s: the wheel that "
                     "was shipped is not the pinned one" % (facts["qversion"], verify_pyside6.PIN))
    if facts["shiboken6"] != verify_pyside6.PIN:
        lines.append("[FAIL] the stub interpreter imports shiboken6 %s and the pin is %s"
                     % (facts["shiboken6"], verify_pyside6.PIN))
    for key in ("prefix", "mmdm", "mmdm-window"):
        if not common.is_inside(facts[key], root):
            lines.append("[FAIL] what the stub interpreter reports as its %s is %s, which is not inside the package %s: "
                         "something outside the package answered" % (key, facts[key], root))
    stray = [entry for entry in facts["path"].split(";") if entry and not common.is_inside(entry, root)]
    if stray:
        lines.append("[FAIL] the stub interpreter's search path names things outside the package (%s): the package would "
                     "work here only because this machine has that path" % ", ".join(stray))
    if lines:
        return 2, lines
    lines.append("[OK] the packaged stub interpreter runs in the purified environment: Python %s imports encodings, "
                 "PySide6 %s (QtCore and the QtWidgets the dialogs draw with), shiboken6 %s and the mmdm library with "
                 "its window handle, it cannot "
                 "import %s from the user site-packages it was handed (site's user site is off), it tells a script "
                 "that asks for a window there is none (%r) instead of raising, and its whole search path is inside "
                 "the package (%s)"
                 % (facts["python"], facts["qversion"], facts["shiboken6"], STUB_MARKER_NAME, facts["window"],
                    facts["path"]))
    return 0, lines


def packaged_python_stub(root, timeout=300, env=None):
    exe = os.path.join(os.path.abspath(root), common.CLI_PACKAGE_NAME)
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    try:
        try:
            proc = subprocess.run([exe, "--python-stub"], cwd=work,
                                  env=env if env is not None else common.purified_env(),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --python-stub: %s" % (common.CLI_PACKAGE_NAME, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --python-stub will not run (rc=%d): %s"
                          % (common.CLI_PACKAGE_NAME, proc.returncode, blob.strip().replace("\n", " | ")[:400])]
        return proc.stdout or "", []
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_ops_stub(root, env=None):
    lines = []
    path = os.path.join(os.path.abspath(root), common.OPS_STUB_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- the program prints it in the same packaging pass as"
                   " the documented operator surface" % common.OPS_STUB_PATH]
    expected, more = packaged_python_stub(root, env=env)
    lines += more
    if expected is None:
        return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    if text != expected:
        differs = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                                   expected.splitlines()), 1)
                   if left != right][:5]
        lines.append("[FAIL] %s and the stub that exit prints are not the same bytes: they differ from line %s on"
                     % (common.OPS_STUB_PATH, differs or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF" % common.OPS_STUB_PATH)
        return 2, lines
    lines.append("[OK] %s == that exit (byte for byte: %d annotated definition(s), %d private answer type(s))"
                 % (common.OPS_STUB_PATH, common.stub_definitions(text), text.count("_typing.TypedDict(")))
    return 0, lines


def check_py_typed(root):
    path = os.path.join(os.path.abspath(root), common.PY_TYPED_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- without this marker a type checker ignores %s"
                   % (common.PY_TYPED_PATH, common.OPS_STUB_PATH)]
    with open(path, "rb") as handle:
        raw = handle.read()
    if raw:
        return 2, ["[FAIL] %s is not empty (%d bytes)" % (common.PY_TYPED_PATH, len(raw))]
    return 0, ["[OK] %s is there and is an empty file (0 bytes): the marker that makes a type checker read %s"
               % (common.PY_TYPED_PATH, common.OPS_STUB_PATH)]
