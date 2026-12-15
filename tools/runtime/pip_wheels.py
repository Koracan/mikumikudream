#!/usr/bin/env python3
"""Pinned pip wheel: fetch it into .local/pip and stage python_vendor beside an exe."""
import argparse
import os
import shutil
import sys
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.common import hashing
from tools.common import local_root
from tools.runtime import wheel_cache

PIN = "26.3.1"
WHEEL = {
    "project": "pip",
    "filename": "pip-%s-py3-none-any.whl" % PIN,
    "sha256": "5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb",
    "size": 1951159,
}
VENDOR_DIR_NAME = "python_vendor"
DIST_INFO_NAME = "pip-%s.dist-info" % PIN
REQUIRED = (
    "pip/__init__.py",
    "pip/__main__.py",
    DIST_INFO_NAME + "/METADATA",
    DIST_INFO_NAME + "/licenses/LICENSE.txt",
    DIST_INFO_NAME + "/licenses/AUTHORS.txt",
    "pip/_vendor/vendor.txt",
)


class PipWheelUnavailable(Exception):
    pass


def wheel_dir(anchor=local_root.REPO_ROOT):
    return local_root.local_dir(anchor) / "pip"


def local_wheel(anchor=local_root.REPO_ROOT):
    return wheel_dir(anchor) / WHEEL["filename"]


def wheel_ok(path):
    if not os.path.isfile(path):
        return False, "not in the cache: %s" % path
    size = os.path.getsize(path)
    digest = hashing.sha256_file(path)
    if size != WHEEL["size"] or digest != WHEEL["sha256"]:
        return False, "%s has %d bytes sha256=%s, the pin is %d bytes sha256=%s" % (
            path, size, digest, WHEEL["size"], WHEEL["sha256"])
    return True, ""


def ensure_wheel(directory=None, timeout=600):
    directory = os.fspath(directory or wheel_dir())
    target = os.path.join(directory, WHEEL["filename"])
    ok, _why = wheel_ok(target)
    if ok:
        return wheel_cache.EXIT_OK, ["[INFO] %s is already here and its bytes match: %s"
                                     % (WHEEL["filename"], target)], target
    return wheel_cache.download(WHEEL, directory, timeout=timeout)


def require_wheel(directory=None, timeout=600):
    rc, lines, path = ensure_wheel(directory=directory, timeout=timeout)
    if rc != wheel_cache.EXIT_OK:
        raise PipWheelUnavailable("\n".join(lines))
    return path


def stage(package_dir, wheel=None, directory=None):
    """Extract the hash-pinned wheel at <package_dir>/python_vendor; -> (rc, lines)."""
    try:
        wheel = wheel if wheel is not None else require_wheel(directory=directory)
    except PipWheelUnavailable as exc:
        return wheel_cache.EXIT_DOWNLOAD, str(exc).splitlines()
    ok, why = wheel_ok(wheel)
    if not ok:
        return wheel_cache.EXIT_HASH, ["[FAIL] " + why]
    target = os.path.join(os.path.abspath(package_dir), VENDOR_DIR_NAME)
    try:
        if os.path.isdir(target):
            shutil.rmtree(target)
        os.makedirs(target, exist_ok=True)
        with zipfile.ZipFile(wheel) as archive:
            names = sorted(name for name in archive.namelist()
                           if not name.endswith("/") and "__pycache__" not in name.split("/"))
            for name in names:
                archive.extract(name, target)
    except (zipfile.BadZipFile, OSError) as exc:
        return wheel_cache.EXIT_HASH, ["[FAIL] the pip wheel could not be unpacked: %s (%s)" % (wheel, exc)]
    missing = [rel for rel in REQUIRED if not os.path.isfile(os.path.join(target, rel.replace("/", os.sep)))]
    if missing:
        return wheel_cache.EXIT_HASH, ["[FAIL] the staged pip tree is missing: %s" % ", ".join(missing)]
    return wheel_cache.EXIT_OK, [
        "[OK] pip %s staged at %s/ (%d files from the verified %s)"
        % (PIN, VENDOR_DIR_NAME, len(names), WHEEL["filename"])
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description="pinned pip wheel (%s)" % PIN)
    parser.add_argument("--fetch", action="store_true", help="download and verify the pinned wheel into .local/pip")
    parser.add_argument("--print-info", action="store_true")
    args = parser.parse_args(argv)
    if args.print_info:
        print("[INFO] pinned pip: %s" % PIN)
        print("[INFO] wheel: %s (%d bytes, sha256=%s)" % (WHEEL["filename"], WHEEL["size"], WHEEL["sha256"]))
        print("[INFO] cache: %s" % wheel_dir())
        print("[INFO] layout: %s/ beside the exe and inside the packaged runtime" % VENDOR_DIR_NAME)
        print("[INFO] fetch with: mise run fetch_pip")
        return wheel_cache.EXIT_OK
    if args.fetch:
        rc, lines, _path = ensure_wheel()
        for line in lines:
            print(line)
        return rc
    ok, why = wheel_ok(os.fspath(local_wheel()))
    print("[OK] " + os.fspath(local_wheel()) if ok else "[FAIL] " + why)
    return wheel_cache.EXIT_OK if ok else wheel_cache.EXIT_HASH


if __name__ == "__main__":
    sys.exit(main())
