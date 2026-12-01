#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钉死的 PySide6 wheel：文件名里的版本从 pin 读，字节的身份是记下来的 sha256。

装什么在这里定，接受什么在 tools/runtime/verify_pyside6.py 定：装完由那份校验器对账，
两处不一致就红。装法是把 wheel 原样解进前缀的 site-packages（wheel 的根就是那里），
不经过 pip：同一份 wheel 在任何机器上解出同样的字节，也不依赖前缀里有没有 pip。
wheel 里的 Qt 副本一件都不落进前缀之外——剪它的是打包那一步（tools/runtime/deploy_pyside6.py）。

用法：
  <python> tools/runtime/pyside6_wheels.py --print-info
  <python> tools/runtime/pyside6_wheels.py --root PREFIX --fetch
  <python> tools/runtime/pyside6_wheels.py --root PREFIX --install-only DIR

退出码：0 = 绿 / 2 = 本平台没有记录 / 3 = 没有前缀 / 4 = 记录里的版本不是 pin /
        8 = 下载失败 / 9 = 字节不符 / 10 = 建不了目录 / 11 = 解不开 / 12 = 装完没过校验。
"""
import argparse
import json
import os
import platform
import re
import shutil
import sys
import urllib.request
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.common import local_root
from tools.common import hashing
from tools.runtime import verify_pyside6

PIN = verify_pyside6.PIN
WHEEL_DIR_ENV = local_root.OVERRIDE_ENVS[local_root.SUB_PYSIDE6]
PYPI_JSON = "https://pypi.org/pypi/%s/%s/json"

#: 记录的是字节：文件名带版本（与 pin 对账），sha256 与大小是这份 wheel 的身份。
#: 键是 wheel 的平台段：一台机器只取自己那一个，别的平台的记录与它无关。
MANYLINUX_X86_64 = "manylinux_2_34_x86_64"
RECORDED = {
    "win_amd64": (
        {"project": "PySide6-Essentials",
         "filename": "pyside6_essentials-6.11.2-cp310-abi3-win_amd64.whl",
         "sha256": "c8a29def77032773a30879f7f24415b5395ad08592d147c170824ef4c735dfc1",
         "size": 76913043},
        {"project": "shiboken6",
         "filename": "shiboken6-6.11.2-cp310-abi3-win_amd64.whl",
         "sha256": "6ab0eba1c904455df621f9a6df3ca2bb896bab8670572d2bc4e37804ae91f19a",
         "size": 1226578},
    ),
    MANYLINUX_X86_64: (
        {"project": "PySide6-Essentials",
         "filename": "pyside6_essentials-6.11.2-cp310-abi3-manylinux_2_34_x86_64.whl",
         "sha256": "aaf9f25f0f324874085fa5b26a610318db8a8e243cf85bb3e5400595191c7778",
         "size": 80108947},
        {"project": "shiboken6",
         "filename": "shiboken6-6.11.2-cp310-abi3-manylinux_2_34_x86_64.whl",
         "sha256": "7a7a0a72a9ed26c9bf77d42246b1c736486befb8f31aa2fb29957ea4cdd1c1c2",
         "size": 272435},
    ),
}


def platform_tag():
    """本平台记录用的键：Windows x64 是 win_amd64，Linux x64 是那份 manylinux。"""
    if os.name == "nt":
        return "win_amd64"
    if sys.platform.startswith("linux") and platform.machine() in ("x86_64", "AMD64"):
        return MANYLINUX_X86_64
    return ""


PLATFORM = platform_tag()

EXIT_OK = 0
EXIT_NO_PLATFORM = 2
EXIT_NO_PREFIX = 3
EXIT_PIN = 4
EXIT_DOWNLOAD = 8
EXIT_HASH = 9
EXIT_MKDIR = 10
EXIT_UNPACK = 11
EXIT_VERIFY = 12


def glibc_version():
    """本机 glibc 的 major.minor；读不到就是 None。"""
    try:
        text = os.confstr("CS_GNU_LIBC_VERSION") or ""
    except (ValueError, OSError):
        return None
    found = re.search(r"(\d+)\.(\d+)", text)
    return (int(found.group(1)), int(found.group(2))) if found else None


def records():
    """本平台的 wheel 记录；-> (records, 为什么没有)。"""
    if PLATFORM not in RECORDED:
        return (), ("this host (%s/%s) has no recorded PySide6 wheel: a platform is served by adding its wheel"
                    " (project, filename, size, sha256) to RECORDED in tools/runtime/pyside6_wheels.py"
                    % (sys.platform, platform.machine()))
    if PLATFORM.startswith("manylinux_"):
        need = tuple(int(part) for part in PLATFORM.split("_")[1].split("."))
        have = glibc_version()
        if have is None or have < need:
            return (), ("the recorded wheel is %s and this host runs glibc %s: the .so files in that wheel are"
                        " built against %d.%d and will not load here"
                        % (PLATFORM, "%d.%d" % have if have else "(unknown)", need[0], need[1]))
    return RECORDED[PLATFORM], None


def wheel_version(filename):
    """wheel 文件名里的版本段（名字-版本-pytag-abitag-plattag.whl）。"""
    parts = os.path.basename(filename).split("-")
    return parts[1] if len(parts) >= 5 else None


def pin_problems(pin=PIN):
    """记录里的版本必须是 pin：pin 一动，记录就得跟着重新取并记哈希。"""
    found, why = records()
    if why:
        return [why]
    problems = []
    for record in found:
        version = wheel_version(record["filename"])
        if version != pin:
            problems.append("[FAIL] the recorded wheel %s carries version %s, the pin is %s (tools/runtime/verify_qt.py "
                            "QT_VERSION) -- after moving the pin fetch the new wheels and record their sha256"
                            % (record["filename"], version, pin))
    return problems


def index_url(project, version):
    return PYPI_JSON % (project, version)


def resolve_url(record, timeout=120):
    """问 PyPI 这份 wheel 在哪个地址；下载后由 sha256 判它是不是同一份字节。"""
    try:
        with urllib.request.urlopen(index_url(record["project"], wheel_version(record["filename"])),
                                    timeout=timeout) as response:
            payload = json.load(response)
    except Exception as exc:  # noqa: BLE001
        return None, "the PyPI index for %s could not be read (%s): %s" % (
            record["project"], index_url(record["project"], wheel_version(record["filename"])), exc)
    for entry in payload.get("urls") or ():
        if entry.get("filename") == record["filename"]:
            return entry.get("url"), None
    names = ", ".join(entry.get("filename", "?") for entry in (payload.get("urls") or ()))
    return None, ("PyPI does not publish %s for that version (it publishes: %s)"
                  % (record["filename"], names))


def download(record, directory, timeout=600):
    """取回一份 wheel 并校验大小与 sha256；-> (rc, 行, 路径或 None)。"""
    target = os.path.join(directory, record["filename"])
    if os.path.isfile(target):
        size, digest = os.path.getsize(target), hashing.sha256_file(target)
        if size == record["size"] and digest == record["sha256"]:
            return EXIT_OK, ["[INFO] %s is already here and its bytes match: %s" % (record["filename"], target)], target
        os.remove(target)
    url, why = resolve_url(record)
    if url is None:
        return EXIT_DOWNLOAD, ["[FAIL] " + why], None
    partial = target + ".part"
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError:
        return EXIT_MKDIR, ["[FAIL] cannot create %s" % directory], None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response, open(partial, "wb") as handle:
            shutil.copyfileobj(response, handle)
    except Exception as exc:  # noqa: BLE001
        if os.path.exists(partial):
            os.remove(partial)
        return EXIT_DOWNLOAD, ["[FAIL] the download failed: %s (%s)" % (url, exc)], None
    size, digest = os.path.getsize(partial), hashing.sha256_file(partial)
    if size != record["size"] or digest != record["sha256"]:
        os.remove(partial)
        return EXIT_HASH, ["[FAIL] what was downloaded is not the recorded wheel: %s" % record["filename"],
                           "[FAIL]   found: %d bytes sha256=%s" % (size, digest),
                           "[FAIL]   recorded: %d bytes sha256=%s (change the record only after checking why the "
                           "upstream bytes moved)" % (record["size"], record["sha256"])], None
    os.replace(partial, target)
    return EXIT_OK, ["[OK] %s: %d bytes sha256=%s (from %s)" % (record["filename"], size, digest, url)], target


def remove_previous(site, record):
    """同名的旧安装先删干净：解 wheel 不会删掉上一版多出来的文件。"""
    removed = []
    module = next(package["module"] for package in verify_pyside6.PACKAGES
                  if package["project"] == record["project"])
    for path in [os.path.join(site, module)] + verify_pyside6.dist_info_dirs(site, record["project"]):
        if os.path.isdir(path):
            shutil.rmtree(path)
            removed.append(os.path.basename(path))
        elif os.path.isfile(path):
            os.remove(path)
            removed.append(os.path.basename(path))
    return removed


def unpack(wheel, site):
    """把 wheel 原样解进 site-packages；-> (rc, 文件数, 为什么)。"""
    try:
        with zipfile.ZipFile(wheel) as archive:
            names = sorted(name for name in archive.namelist()
                           if not name.endswith("/") and "__pycache__" not in name.split("/"))
            for name in names:
                archive.extract(name, site)
    except (zipfile.BadZipFile, OSError) as exc:
        return EXIT_UNPACK, 0, "%s (%s)" % (wheel, exc)
    return EXIT_OK, len(names), None


def install(prefix, wheels_dir):
    """-> (rc, 行)；把两份 wheel 解进前缀的 site-packages，然后用校验器对账。"""
    found, why = records()
    if why:
        return EXIT_NO_PLATFORM, ["[SKIP] " + why]
    problems = pin_problems()
    if problems:
        return EXIT_PIN, problems
    if not prefix:
        return EXIT_NO_PREFIX, ["[FAIL] no CPython prefix was given (pass --root <prefix> or set %s)"
                                % verify_pyside6.PREFIX_ENV]
    site = verify_pyside6.site_packages(prefix)
    lines = ["[INFO] PySide6 %s (the Qt pin) / abi3 -> %s" % (PIN, site),
             "[INFO] the wheels come from %s" % wheels_dir]
    for record in found:
        rc, more, wheel = download(record, wheels_dir)
        lines += more
        if rc != EXIT_OK:
            return rc, lines
        removed = remove_previous(site, record)
        if removed:
            lines.append("[INFO] the previous install was removed first: %s" % ", ".join(removed))
        rc, count, why = unpack(wheel, site)
        if rc != EXIT_OK:
            return rc, lines + ["[FAIL] the wheel could not be unpacked: %s" % why]
        lines.append("[OK] %s -> %d files under %s" % (record["filename"], count, site))
    rc, more = verify_pyside6.check(prefix)
    lines += more
    if rc != 0:
        return EXIT_VERIFY, lines + ["[FAIL] the installed wheels are not the pinned ones: tools/runtime/verify_pyside6.py "
                                     "went red (see the lines above)"]
    return EXIT_OK, lines


def wheel_dir():
    """-> 放 wheel 的目录；覆盖点名的位置即使还不存在也用它（下载要去那里建）。"""
    resolved = local_root.site(local_root.SUB_PYSIDE6)
    if resolved.found:
        return resolved.root
    if resolved.override:
        return resolved.override
    return local_root.default_path(local_root.SUB_PYSIDE6)


def main(argv=None):
    parser = argparse.ArgumentParser(description="the pinned PySide6 / shiboken6 wheels (%s, abi3)" % PIN)
    parser.add_argument("--root", default=None, help="the CPython prefix to install into (default $%s)"
                        % verify_pyside6.PREFIX_ENV)
    parser.add_argument("--fetch", action="store_true", help="fetch the recorded wheels, install them and check them")
    parser.add_argument("--install-only", default=None, metavar="DIR",
                        help="install the wheels that are already in DIR (do not go online)")
    parser.add_argument("--print-info", action="store_true", help="print the record and the verdict (never goes red)")
    args = parser.parse_args(argv)

    prefix = args.root or os.environ.get(verify_pyside6.PREFIX_ENV) or ""
    prefix = os.path.abspath(prefix) if prefix else ""
    directory = os.path.abspath(args.install_only) if args.install_only else wheel_dir()
    if args.print_info:
        found, why = records()
        print("[INFO] the pinned version: %s (from tools/runtime/verify_qt.py QT_VERSION; tools/runtime/verify_pyside6.py holds the "
              "criterion)" % PIN)
        print("[INFO] the prefix: %s (site-packages = %s)" % (prefix or "(unset)", verify_pyside6.site_packages(prefix)
                                                             if prefix else "(unset)"))
        print("[INFO] the wheel directory: %s ($%s overrides it)" % (directory, WHEEL_DIR_ENV))
        if why:
            print("[SKIP] " + why)
            return 0
        for record in found:
            print("[INFO] %s %d bytes sha256=%s" % (record["filename"], record["size"], record["sha256"]))
        print("[INFO] the index: %s" % index_url(found[0]["project"], wheel_version(found[0]["filename"])))
        print("[INFO] install with: mise run fetch_pyside6")
        return 0
    if args.fetch or args.install_only:
        rc, lines = install(prefix, directory)
        for line in lines:
            print(line)
        return rc
    rc, lines = verify_pyside6.check(prefix or None)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
