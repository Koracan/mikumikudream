#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PySide6 与 shiboken6 的 pin：版本必须等于 Qt 的 pin，ABI 必须是 abi3。

版本只有一处：tools/runtime/verify_qt.py 的 QT_VERSION；本文件不抄版本号。
盘上那一份由两处独立读数对账（dist-info 的 METADATA 与包自己写的 __version__），
只改一处逃不掉；ABI 读 dist-info 的 WHEEL Tag，abi3 之外一律红。
这份脚本只决定「接受什么」，取回与安装决定「装什么」（tools/runtime/pyside6_wheels.py），不一致就红。

用法：
  <python> tools/runtime/verify_pyside6.py [--root PREFIX] [--expect X.Y.Z] [--print-pin] [--quiet]
  <python> tools/runtime/verify_pyside6.py --self-test

退出码：0 = 通过；2 = 校验未通过；3 = 没有可校验的前缀 / 本平台没有 pin。
"""
import argparse
import glob
import os
import re
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.runtime import verify_qt

#: Qt 的 pin 是唯一来源；绑定与宿主 Qt 必须同一个版本，否则两份 Qt 类型不是同一套。
PIN = verify_qt.QT_VERSION

#: 随包与开发机上的两件：PyPI 项目名与它装出来的模块名不是同一个字符串。
PACKAGES = (
    {"project": "PySide6-Essentials", "module": "PySide6"},
    {"project": "shiboken6", "module": "shiboken6"},
)

#: 绑定必须是 abi3：同一份 .pyd 跨 CPython 系列可用，换 patch 不用重取 wheel。
ABI = "abi3"
ABI_MARKER = "-" + ABI + "-"

PREFIX_ENV = "MMDM_PYTHON_ROOT"
VERSION_RE = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.M)
MAX_LISTED = 6


def site_packages(root):
    """前缀里 site-packages 的位置；Windows 是 Lib/，POSIX 在 lib/pythonX.Y/ 下。"""
    windows = os.path.join(root, "Lib", "site-packages")
    if os.path.isdir(windows):
        return windows
    for found in sorted(glob.glob(os.path.join(root, "lib", "python*", "site-packages"))):
        return found
    return windows


def dist_info_dirs(site, project):
    """project 装出来的那些 dist-info；目录名的大小写各平台的 wheel 不一致，所以按小写认。"""
    wanted = project.replace("-", "_").lower() + "-"
    try:
        names = os.listdir(site)
    except OSError:
        return []
    return [os.path.join(site, name) for name in sorted(names)
            if name.lower().startswith(wanted) and name.lower().endswith(".dist-info")]


def _fields(path, names):
    """读 dist-info 那份 key: value 文本里的几行；读不到就是 {}。"""
    found = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                key, separator, value = line.partition(":")
                if separator and key.strip() in names:
                    found.setdefault(key.strip(), []).append(value.strip())
    except OSError:
        return {}
    return found


def metadata_version(dist_info):
    """(版本 或 None, Name 或 None)：打包元数据自己写的那一句。"""
    fields = _fields(os.path.join(dist_info, "METADATA"), ("Name", "Version"))
    version = (fields.get("Version") or [None])[0]
    name = (fields.get("Name") or [None])[0]
    return version, name


def wheel_tags(dist_info):
    return _fields(os.path.join(dist_info, "WHEEL"), ("Tag",)).get("Tag") or []


def module_version(site, module):
    """包自己写下的 __version__：与 dist-info 独立的第二处读数。"""
    path = os.path.join(site, module, "__init__.py")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            found = VERSION_RE.search(handle.read())
    except OSError:
        return None
    return found.group(1) if found else None


def check(root=None, expect=PIN, quiet=False):
    """-> (rc, 行)；rc=0 只表示两个包都钉在 expect 上且都是 abi3。"""
    if root is None:
        root = os.environ.get(PREFIX_ENV)
    if not root:
        return 3, ["[FAIL] there is no CPython prefix to check: pass --root <prefix> (or set %s); the pinned "
                   "version = %s (from tools/runtime/verify_qt.py QT_VERSION)" % (PREFIX_ENV, expect)]
    root = os.path.abspath(root)
    site = site_packages(root)
    if not os.path.isdir(site):
        return 3, ["[FAIL] %s has no site-packages, so the bindings cannot be installed there (%s)"
                   % (root, site)]
    failures, oks = [], []
    for package in PACKAGES:
        project, module = package["project"], package["module"]
        found_dirs = dist_info_dirs(site, project)
        if not found_dirs:
            failures.append("[FAIL] %s is not installed in %s: no %s-*.dist-info was found (install the pinned "
                            "wheel with: mise run fetch_pyside6)" % (project, site, project.replace("-", "_")))
            continue
        if len(found_dirs) > 1:
            failures.append("[FAIL] %s has more than one install in %s: %s -- two copies of one package mean it is "
                            "not clear which one the interpreter would import"
                            % (project, site, ", ".join(os.path.basename(d) for d in found_dirs)))
            continue
        dist_info = found_dirs[0]
        metadata_version_, metadata_name = metadata_version(dist_info)
        own = module_version(site, module)
        if not metadata_version_:
            failures.append("[FAIL] %s: %s has no Version line, so the installed version of %s cannot be read"
                            % (project, os.path.basename(dist_info), project))
        if own is None:
            failures.append("[FAIL] %s: %s/%s/__init__.py does not claim a __version__ -- the second, independent "
                            "reading of the version is missing" % (project, site, module))
        tags = wheel_tags(dist_info)
        if not tags:
            failures.append("[FAIL] %s: %s/WHEEL has no Tag line, so the ABI of this install cannot be read"
                            % (project, os.path.basename(dist_info)))
        elif not any(ABI_MARKER in tag for tag in tags):
            failures.append("[FAIL] %s is not the %s wheel: WHEEL Tag says %s (found tags: %s), the pin expects an %s "
                            "tag -- the wheel was taken from the wrong place, or the pin moved"
                            % (project, ABI, ", ".join(tags[:MAX_LISTED]), ", ".join(tags), ABI))
        if metadata_version_ and metadata_version_ != expect:
            failures.append("[FAIL] %s is not pinned to the Qt pin: found %s (metadata: %s), the pin expects %s "
                            "(tools/runtime/verify_qt.py QT_VERSION) -- change the pin, or install the pinned wheel with: "
                            "mise run fetch_pyside6" % (project, metadata_version_, os.path.basename(dist_info),
                                                        expect))
        if own and own != expect:
            failures.append("[FAIL] %s is not pinned to the Qt pin: found %s (its own %s/__init__.py), the pin expects "
                            "%s (tools/runtime/verify_qt.py QT_VERSION)" % (project, own, module, expect))
        if own and metadata_version_ and own != metadata_version_:
            failures.append("[FAIL] %s disagrees with itself: the metadata says %s and %s/__init__.py says %s -- one of "
                            "the two was replaced, and neither reading alone would have caught it"
                            % (project, metadata_version_, module, own))
        if not failures:
            oks.append("%s %s (%s, %s)" % (project, own, os.path.basename(dist_info), tags[0] if tags else "(no tag)"))
    if failures:
        return 2, failures
    if quiet:
        return 0, []
    return 0, ["[OK] the bindings are pinned to the Qt pin: %s / %s both at %s, both %s, both readings agree "
               "(dist-info METADATA and the package's own __version__) -- %s"
               % (PACKAGES[0]["project"], PACKAGES[1]["project"], expect, ABI, "; ".join(oks))]


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)


def _fake_package(site, project, module, version, tag, own_version=None):
    """在临时前缀里造一份安装；own_version 与 version 不同就是「两处读数打架」。"""
    dist_info = os.path.join(site, "%s-%s.dist-info" % (project.replace("-", "_"), version))
    _write(os.path.join(dist_info, "METADATA"), "Metadata-Version: 2.4\nName: %s\nVersion: %s\n"
           % (project.replace("-", "_"), version))
    _write(os.path.join(dist_info, "WHEEL"), "Wheel-Version: 1.0\nGenerator: self-test\nRoot-Is-Purelib: false\n"
           "Tag: %s\n" % tag)
    _write(os.path.join(site, module, "__init__.py"), '__version__ = "%s"\n'
           % (version if own_version is None else own_version))


def self_test(root=None):
    """正控是盘上那份真安装；反证全部在临时目录里造，每条都必须红并点名。"""
    import tempfile
    if root is None:
        root = os.environ.get(PREFIX_ENV)
    if not root:
        print("[FAIL] the self-test needs the prefix to check: pass --root <prefix> (or set %s)" % PREFIX_ENV)
        return 3
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    tag = "cp310-%s-win_amd64" % ABI

    def fake(tmp, versions, tag_of=None, own_version=None):
        """造一份临时安装；versions 给每个项目的版本，tag_of 给某个项目换 Tag。"""
        site = site_packages(tmp)
        for package in PACKAGES:
            project, module = package["project"], package["module"]
            _fake_package(site, project, module, versions[project],
                          (tag_of or {}).get(project, tag), own_version)
        return tmp

    def probe(tag_text, versions, expect_needles, build=None, expect=PIN):
        with tempfile.TemporaryDirectory(prefix="mmdm-pyside6-selftest-") as tmp:
            fake(os.path.join(tmp), versions, **(build or {}))
            rc, lines = check(os.path.join(tmp), expect=expect)
            blob = "\n".join(lines)
            missing = [needle for needle in expect_needles if needle not in blob]
            note(rc == 2 and not missing, "%s (rc=%d%s)" % (tag_text, rc,
                                                           "" if not missing else ", missing " + ", ".join(missing)),
                 " | ".join(lines))

    print("=== positive control: the install this build uses has to be green ===")
    rc, lines = check(root)
    note(rc == 0, "the real prefix (rc=%d)" % rc, " | ".join(lines))

    good = {package["project"]: PIN for package in PACKAGES}
    print("=== counter-evidence 1: another version => red, naming the package, the found version and the expected one ===")
    probe("PySide6-Essentials 6.10.0 => red",
          dict(good, **{"PySide6-Essentials": "6.10.0"}),
          ["PySide6-Essentials", "6.10.0", PIN])
    print("=== counter-evidence 2: a non-abi3 tag => red, naming the tag ===")
    probe("a cp314-cp314 install => red", good,
          ["cp314-cp314-win_amd64", ABI], {"tag_of": {"shiboken6": "cp314-cp314-win_amd64"}})
    print("=== counter-evidence 3: metadata and the package disagree => red, both readings named ===")
    probe("metadata %s vs __init__.py 6.9.3 => red" % PIN, good, ["6.9.3", "disagrees with itself"],
          {"own_version": "6.9.3"})
    print("=== counter-evidence 4: one package missing => red, naming which one ===")
    with tempfile.TemporaryDirectory(prefix="mmdm-pyside6-selftest-") as tmp:
        fake(os.path.join(tmp), good)
        site = site_packages(os.path.join(tmp))
        shutil.rmtree(os.path.join(site, "shiboken6"))
        shutil.rmtree(os.path.join(site, "shiboken6-%s.dist-info" % PIN))
        rc, lines = check(os.path.join(tmp))
        note(rc == 2 and "shiboken6" in "\n".join(lines), "shiboken6 gone => red and named (rc=%d)" % rc,
             " | ".join(lines))
    print("=== counter-evidence 5: --expect a wrong version => red (the pin is what the build obeys) ===")
    rc, lines = check(root, expect="6.5.0")
    note(rc == 2 and "6.5.0" in "\n".join(lines) and PIN in "\n".join(lines),
         "expect 6.5.0 => red, naming both versions (rc=%d)" % rc, " | ".join(lines[:2]))
    if failures:
        print("[FAIL] %d self-proofs do not hold:" % len(failures))
        for item in failures:
            print("[FAIL]   " + item)
        return 1
    print("[OK] self-proof: the positive control and all 5 counter-evidence cases hold")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="check that PySide6 and shiboken6 are pinned to the Qt pin (%s) and are abi3" % PIN)
    parser.add_argument("--root", default=None, help="the CPython prefix to check (default $%s)" % PREFIX_ENV)
    parser.add_argument("--expect", default=PIN,
                        help="the expected version (X.Y.Z); the default is the pin from tools/runtime/verify_qt.py, this "
                             "argument exists for the counter-evidence only")
    parser.add_argument("--print-pin", action="store_true", help="only print the pinned version and exit")
    parser.add_argument("--quiet", action="store_true", help="only speak up when something is wrong")
    parser.add_argument("--self-test", action="store_true", help="positive control plus every counter-evidence case")
    args = parser.parse_args(argv)

    if args.print_pin:
        print(PIN)
        return 0
    if args.self_test:
        return self_test(args.root)
    rc, lines = check(args.root, expect=args.expect, quiet=args.quiet)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
