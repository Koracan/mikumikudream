#!/usr/bin/env python
#MISE description="Fetch Qt"
"""取回钉住的 Qt：安装什么与装完的校验都在同一处（版本、arch、archives、modules、aqtinstall 的 pin）。

装到主检出 .local/qt；aqt 的 venv、下载与日志留在本树 .tmp/qt；已装且校验通过就什么都不做。
显式 MMDM_QT_ROOT 只校验那一份，不另装，也不回落。
安装要十几分钟，适合放后台并重定向日志。
pip 显式给 --index-url：本机配置可能指向解不出 aqtinstall 的镜像，钉死的配方不继承机器配置。

退出码：0 绿（已装且过了校验也算）/ 1 pinned CPython 不在或不符 / 2 校验器不在 / 3 venv 建不起来 /
        4 aqtinstall 装不上 / 5 没有 aqt.exe / 6 install-qt 失败 / 7 没通过校验 / 8 下载失败 /
        9 tarball 的 sha256 不符 / 10 建不了下载目录。
"""
import os
import pathlib
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.common import hashing  # noqa: E402
from tools.common import local_root  # noqa: E402
from tools.runtime import pinned_python  # noqa: E402
from tools.runtime import verify_qt  # noqa: E402

VERIFIER = os.path.join(ROOT, "tools", "runtime", "verify_qt.py")

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_NO_VERIFIER = 2
EXIT_VENV = 3
EXIT_PIP = 4
EXIT_NO_AQT = 5
EXIT_AQT = 6
EXIT_VERIFY = 7
EXIT_DOWNLOAD = 8
EXIT_HASH = 9
EXIT_MKDIR = 10


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def download(url, dest):
    """用 urllib 而不是 curl：少一个外部依赖和一层转义。"""
    try:
        with urllib.request.urlopen(url) as response, open(dest, "wb") as handle:
            handle.write(response.read())
    except Exception as exc:  # noqa: BLE001
        fail("download failed: %s（%s）" % (url, exc))
        return False
    return True


def already_installed(python, qt_root):
    """已装且过了 pin 就什么都不做；判据是校验器自己。"""
    if not os.path.isfile(os.path.join(str(qt_root), verify_qt.STAMP_NAME)):
        return False
    return subprocess.run([python, VERIFIER, "--root", str(qt_root)], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def verify_explicit(python, qt_root):
    print("[INFO] %s is given explicitly: %s" % (verify_qt.ENV_QT_ROOT, qt_root))
    rc = subprocess.run([python, VERIFIER, "--root", str(qt_root)]).returncode
    if rc != 0:
        fail("the explicitly given %s did not pass %s (rc=%d); nothing was installed and no other path was tried"
             % (verify_qt.ENV_QT_ROOT, VERIFIER, rc))
        return EXIT_VERIFY
    return EXIT_OK


def unloadable_platform_plugins(qt_root):
    """-> 平台插件缺的共享库（ldd 的 not found 行）；打不开窗口多半是机器缺 xcb，不是 Qt 装错。"""
    if os.name == "nt":
        return []
    missing = []
    for name in ("libqxcb.so", "libqoffscreen.so"):
        path = os.path.join(qt_root, "plugins", "platforms", name)
        if not os.path.isfile(path):
            continue
        try:
            proc = subprocess.run(["ldd", path], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        except OSError:
            return []
        for line in (proc.stdout or "").splitlines():
            entry = "%s needs %s" % (name, line.strip()) if "not found" in line else ""
            if entry and entry not in missing:
                missing.append(entry)
    return missing


def installed_aqt_version(venv_python):
    """-> venv 里的 aqtinstall 版本或 None；问当前进程会报 PackageNotFoundError，看不出原因。"""
    try:
        proc = subprocess.run([venv_python, "-c",
                               "import importlib.metadata as m; print(m.version('aqtinstall'))"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def main():
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_NO_VERIFIER,
                                    exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    explicit = os.environ.get(verify_qt.ENV_QT_ROOT, "")
    if explicit:
        return verify_explicit(python, explicit)

    tree_tmp = pathlib.Path(local_root.REPO_ROOT) / ".tmp" / "qt"
    qt_out = local_root.local_dir(anchor=ROOT) / "qt"
    qt_root = qt_out / verify_qt.QT_VERSION / verify_qt.QT_DIR_NAME
    venv = tree_tmp / "venv"
    downloads = tree_tmp / "downloads"
    tarball = downloads / ("aqtinstall-%s.tar.gz" % verify_qt.AQTINSTALL_COMMIT)

    if already_installed(python, qt_root):
        print("[INFO] Qt %s %s already installed and verified: %s"
              % (verify_qt.QT_VERSION, verify_qt.QT_ARCH, qt_root))
        print("[INFO] remove %s to install it again"
              % os.path.join(str(qt_root), verify_qt.STAMP_NAME))
        return EXIT_OK

    archives = " ".join(verify_qt.QT_ARCHIVES)
    modules = " ".join(verify_qt.QT_MODULES)
    print("[INFO] Qt %s / %s / archives=%s / modules=%s / aqtinstall git+%s"
          % (verify_qt.QT_VERSION, verify_qt.QT_ARCH, archives, modules, verify_qt.AQTINSTALL_COMMIT))
    print("[INFO] install root %s" % qt_root)

    try:
        tree_tmp.mkdir(parents=True, exist_ok=True)
        qt_out.mkdir(parents=True, exist_ok=True)
        downloads.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        fail("cannot create the working directories (%s, %s): %s" % (tree_tmp, qt_out, exc))
        return EXIT_MKDIR

    venv_python = venv / ("Scripts" if os.name == "nt" else "bin") / (
        "python.exe" if os.name == "nt" else "python")
    if not os.path.isfile(venv_python):
        print("[INFO] create venv %s" % venv)
        if subprocess.run([python, "-m", "venv", str(venv)]).returncode != 0:
            fail("venv creation failed: %s -m venv %s" % (python, venv))
            return EXIT_VENV

    if not os.path.isfile(tarball):
        print("[INFO] download %s -> %s" % (verify_qt.AQTINSTALL_TARBALL, tarball))
        if not download(verify_qt.AQTINSTALL_TARBALL, str(tarball)):
            return EXIT_DOWNLOAD
    size = os.path.getsize(tarball)
    digest = hashing.sha256_file(tarball)
    print("[INFO] %s %d bytes sha256 %s" % (tarball, size, digest))
    if digest != verify_qt.AQTINSTALL_TARBALL_SHA256:
        fail("the aqtinstall tarball does not match the pinned sha256 %s (got %s)"
             % (verify_qt.AQTINSTALL_TARBALL_SHA256, digest))
        return EXIT_HASH

    print("[INFO] pip install the pinned aqtinstall source (SETUPTOOLS_SCM_PRETEND_VERSION=%s)"
          % verify_qt.AQTINSTALL_VERSION)
    env = dict(os.environ, SETUPTOOLS_SCM_PRETEND_VERSION=verify_qt.AQTINSTALL_VERSION)
    if subprocess.run([str(venv_python), "-m", "pip", "install", "--disable-pip-version-check",
                       "--index-url", "https://pypi.org/simple", str(tarball)], env=env).returncode != 0:
        fail("pip install of the pinned aqtinstall source failed")
        return EXIT_PIP
    installed = installed_aqt_version(venv_python)
    print("[INFO] aqtinstall version: %s (pinned git+%s)"
          % (installed, verify_qt.AQTINSTALL_COMMIT))
    if installed != verify_qt.AQTINSTALL_VERSION:
        fail("installed aqtinstall version is not the pinned %s (git+%s)"
             % (verify_qt.AQTINSTALL_VERSION, verify_qt.AQTINSTALL_COMMIT))
        return EXIT_NO_AQT
    aqt = venv / ("Scripts" if os.name == "nt" else "bin") / (
        "aqt.exe" if os.name == "nt" else "aqt")
    if not os.path.isfile(aqt):
        fail("aqt is missing after pip install: %s" % aqt)
        return EXIT_NO_AQT

    platform_name = "windows" if os.name == "nt" else "linux"
    print("[INFO] aqt install-qt %s desktop %s %s --archives %s --modules %s"
          % (platform_name, verify_qt.QT_VERSION, verify_qt.QT_ARCH, archives, modules))
    # cwd 是本树的 .tmp/qt：aqt 把 aqtinstall.log 写进 CWD。
    # --archives 要多个 argv 元素：一个带空格的词会被当成不存在的档案名，而 aqt 可能照旧 rc=0。
    argv = [str(aqt), "install-qt", platform_name,
            "desktop", verify_qt.QT_VERSION, verify_qt.QT_ARCH, "--archives",
            *verify_qt.QT_ARCHIVES, "--modules", *verify_qt.QT_MODULES,
            "--outputdir", str(qt_out), "--timeout", "30"]
    if subprocess.run(argv, cwd=str(tree_tmp)).returncode != 0:
        fail("aqt install-qt failed; nothing was stamped")
        return EXIT_AQT

    print("[INFO] write + check the install record (%s)" % verify_qt.STAMP_NAME)
    # 安装记录里 archives 与 modules 都用逗号分隔。
    rc = subprocess.run([python, VERIFIER, "--root", str(qt_root), "--write-stamp", "--archives",
                         ",".join(verify_qt.QT_ARCHIVES), "--modules",
                         ",".join(verify_qt.QT_MODULES),
                         "--aqt-commit", verify_qt.AQTINSTALL_COMMIT]).returncode
    if rc != 0:
        fail("the freshly installed Qt did not pass tools/runtime/verify_qt.py (rc=%d); no stamp was written"
             % rc)
        return EXIT_VERIFY

    missing_libraries = unloadable_platform_plugins(qt_root)
    for line in missing_libraries:
        fail("a platform plugin cannot load its shared libraries: " + line)
    if missing_libraries:
        print("[WARN] the window cannot open until the distribution packages that provide those libraries are"
              " installed; the rest of this install is fine", file=sys.stderr)

    print("[OK] Qt %s %s archives=%s modules=%s installed at %s"
          % (verify_qt.QT_VERSION, verify_qt.QT_ARCH, archives, modules, qt_root))
    print("[INFO] build the GUI with: mise run build")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
