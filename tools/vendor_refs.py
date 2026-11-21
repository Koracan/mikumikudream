#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vendor 参考源与 saba harness 的定位、取回与 pin 核对。

显式指定的 vendor 目录是权威：不可用就红；没指定而参考源不在则跳过。
取回时先核 pin 才接受参考源；跳过理由里带取回命令与全部候选。

自证：
    <python> tools/vendor_refs.py
定位与跳过/红的判定都在这一处。
"""
import os
import shutil
import subprocess
import sys
import unittest
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import dsh_root  # noqa: E402

import hashing  # noqa: E402

# 显式覆盖指向 vendor 根而不是某个参考源；指定了就是权威，不回落。
VENDOR_DIR_ENV = "MMDM_VENDOR_DIR"
ANCESTOR_LOOKUPS = 6

FETCH_COMMAND = "mise run fetch_vendor_refs"
FETCH_COMMANDS = {
    "saba-harness": "mise run fetch_saba_harness",
}

URLS = {
    "nanoem": "https://github.com/hkrn/nanoem.git",
    # id_ 形态取原始字节并跟随跳转，不能要包装页。
    "bullet": ("https://web.archive.org/web/20160101164118id_/"
               "http://bullet.googlecode.com/files/bullet-2.76.tgz"),
    "vulkan-headers": ("https://github.com/KhronosGroup/Vulkan-Headers/archive/refs/tags/"
                       "vulkan-sdk-1.4.363.0.tar.gz"),
}

PATHS = {
    "nanoem": os.path.join("nanoem"),
    "bullet": os.path.join("bullet", "bullet-2.76.tgz"),
    "vulkan-headers": os.path.join("vulkan-headers",
                                   "Vulkan-Headers-vulkan-sdk-1.4.363.0.tar.gz"),
    # saba harness 是构建产物，不是上游原封字节。
    "saba-harness": os.path.join("saba-harness", "saba_dump.exe"),
}


FILE_REFS = ("bullet", "saba-harness", "vulkan-headers")


class VendorRefUnavailable(unittest.SkipTest):
    """SkipTest 子类：参考源不在是跳过，调用方无需自己 try/except。"""


class VendorRefBroken(AssertionError):
    """AssertionError 子类：环境坏了必须红，不能跳过。"""


class VendorRefFetchError(RuntimeError):
    """取回失败；工具模式下变成 FAIL，绝不静默继续。"""


class VendorSite(object):
    """解析结果：vendor 根（或 None）、找过的全部候选、是否显式指定。"""

    __slots__ = ("root", "candidates", "override", "main_root", "main_why")

    def __init__(self, root, candidates, override=None, main_root=None, main_why=None):
        self.root = root
        self.candidates = list(candidates)
        self.override = override
        self.main_root = main_root
        self.main_why = main_why

    @property
    def found(self):
        return self.root is not None

    def describe(self):
        head = ("vendor root = %s" % self.root) if self.found else "vendor root **not found**"
        if self.override is not None and not self.found:
            head = "$%s=%s is not a directory" % (VENDOR_DIR_ENV, self.override)
        return (head + "; candidates searched (in lookup order): " + dsh_root.render(self.candidates)
                + dsh_root.main_note(self.main_why))


def vendor_candidates(anchor=REPO_ROOT, main=None):
    """按查找顺序给出全部候选；每条都要出现在跳过理由里。"""
    return dsh_root.candidates(("vendor",), anchor=anchor, lookups=ANCESTOR_LOOKUPS, main=main)


def vendor_site(anchor=REPO_ROOT):
    """解析 vendor 根；找不到返回 root=None 而不抛，由 require 决定红还是跳过。"""
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    all_candidates = vendor_candidates(anchor, main)
    override = os.environ.get(VENDOR_DIR_ENV)
    if override:
        root = os.path.abspath(override)
        return VendorSite(root if os.path.isdir(root) else None, all_candidates, override=root,
                          main_root=main[0], main_why=main[1])
    for _label, path in all_candidates:
        if os.path.isdir(path):
            return VendorSite(path, all_candidates, main_root=main[0], main_why=main[1])
    return VendorSite(None, all_candidates, main_root=main[0], main_why=main[1])


def nearest_dsh(anchor=REPO_ROOT):
    """祖先链上最近的 .dsh/ 目录（本机工作区，不是版本库内容），没有就 None。"""
    directory = os.path.abspath(anchor)
    for _ in range(ANCESTOR_LOOKUPS + 1):
        candidate = os.path.join(directory, ".dsh")
        if os.path.isdir(candidate):
            return candidate
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
    return None


def target_root(site=None, anchor=REPO_ROOT):
    """参考源的落点：没有解析到时用主检出的 .dsh，让各工作树共用一份。"""
    resolved = site or vendor_site(anchor)
    if resolved.root:
        return resolved.root
    if resolved.override:
        return resolved.override
    if resolved.main_root:
        return os.path.join(resolved.main_root, ".dsh", "vendor")
    dsh = nearest_dsh(anchor)
    if dsh:
        return os.path.join(dsh, "vendor")
    return os.path.join(os.path.abspath(anchor), ".dsh", "vendor")


def path_of(ref, site=None, anchor=REPO_ROOT):
    """参考源在解析出的 vendor 根下的绝对路径，不判存在性。"""
    return os.path.join(target_root(site, anchor), PATHS[ref])


def fetch_hint(ref=None):
    if ref in FETCH_COMMANDS:
        return ("this one can be regenerated: run %s (it fetches by pin and rebuilds internally)" % FETCH_COMMANDS[ref])
    return ("the reference source can be regenerated: run %s (or <python> tools/verify_<name>_vendor.py --fetch)"
            % FETCH_COMMAND)


def require(ref, anchor=REPO_ROOT, kind=None):
    """显式指定却不在是红；没显式指定而不在则跳过。"""
    if ref not in PATHS:
        raise KeyError("unknown reference source %r (the options are: %s)" % (ref, ", ".join(sorted(PATHS))))
    if kind is None:
        kind = "file" if ref in FILE_REFS else "dir"
    resolved = vendor_site(anchor)
    wanted = PATHS[ref]
    hint = fetch_hint(ref)
    if resolved.override is not None and not resolved.found:
        raise VendorRefBroken(
            "$%s=%s is not a directory (explicitly given but not there = a broken environment, not no reference source). The reference source wanted is %s. %s %s"
            % (VENDOR_DIR_ENV, resolved.override, ref, resolved.describe(), hint))
    path = os.path.join(target_root(resolved, anchor), wanted)
    ok = os.path.isdir(path) if kind == "dir" else os.path.isfile(path)
    if resolved.override is not None and not ok:
        raise VendorRefBroken(
            "$%s=%s: this vendor root does not hold that reference source: %s. %s %s"
            % (VENDOR_DIR_ENV, resolved.override, path, resolved.describe(), hint))
    if not ok:
        raise VendorRefUnavailable(
            "the vendor reference source is not on this machine (clean clone / not fetched yet?): the reference source wanted is %s -> %s. %s %s"
            % (ref, path, resolved.describe(), hint))
    return path


sha256_file = hashing.sha256_file


def _git(args, cwd=None, check=True):
    """跑一条 git 命令，返回 (rc, stdout, stderr)；check=True 时非零 rc 抛异常。"""
    proc = subprocess.run(["git"] + list(args), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", "replace").strip()
    if check and proc.returncode != 0:
        raise VendorRefFetchError("git %s failed (rc=%d): %s" % (" ".join(args), proc.returncode, err))
    return proc.returncode, out, err


def _clone(url, dest, depth=None, branch=None, log=print):
    """把 url clone 到 dest（已存在就复用）；返回本次是否新克隆。"""
    if os.path.isdir(os.path.join(dest, ".git")):
        log("[INFO] a read-only clone is already there, not fetching again: %s" % dest)
        return False
    parent = os.path.dirname(dest)
    os.makedirs(parent, exist_ok=True)
    args = ["clone", "--quiet"]
    if depth:
        args += ["--depth", str(depth)]
    if branch:
        args += ["--branch", branch]
    args += [url, dest]
    log("[INFO] git clone %s -> %s" % (url, dest))
    try:
        _git(args)
    except VendorRefFetchError:
        # 半成品 clone 不能留在盘上冒充参考源。
        _discard(dest)
        raise
    return True


def _discard(path):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _check_commit(dest, rev, expect_commit, log=print, refetch_sha=None):
    """核对 rev 解析出的 commit 是否等于 expect_commit；返回 commit，不符就抛。"""
    rc, _out, _err = _git(["cat-file", "-e", "%s^{commit}" % rev], cwd=dest, check=False)
    if rc != 0 and refetch_sha:
        log("[INFO] the clone does not hold %s, fetching once more by sha (--depth 1)" % rev)
        _git(["fetch", "--quiet", "--depth", "1", "origin", refetch_sha], cwd=dest)
        rc, _out, _err = _git(["cat-file", "-e", "%s^{commit}" % rev], cwd=dest, check=False)
    if rc != 0:
        raise VendorRefFetchError(
            "the pinned revision is not in the clone: %s (%s) -- the pin does not match, go red on the spot, do not continue" % (rev, dest))
    _rc, out, _err = _git(["rev-parse", "%s^{commit}" % rev], cwd=dest)
    commit = out.strip()
    if commit != expect_commit:
        raise VendorRefFetchError(
            "the pin does not match: %s resolves to %s while the pin says %s (%s)" % (rev, commit, expect_commit, dest))
    return commit


def fetch_nanoem(vendor_root, expect_commit, log=print):
    dest = os.path.join(vendor_root, PATHS["nanoem"])
    log("[INFO] fetching nanoem: %s -> %s" % (URLS["nanoem"], dest))
    _clone(URLS["nanoem"], dest, log=log)
    commit = _check_commit(dest, expect_commit, expect_commit, log=log, refetch_sha=expect_commit)
    log("[OK] nanoem pin check passed: git rev-parse %s^{commit} == %s" % (expect_commit, commit))
    # 上游 HEAD 只是信息；pin 钉的是 commit，HEAD 会动。
    rc, out, _err = _git(["ls-remote", URLS["nanoem"], "HEAD"], check=False)
    head = out.split()[0] if (rc == 0 and out.split()) else "(not found)"
    if head == expect_commit:
        log("[INFO] the upstream HEAD happens to still be this pin: %s" % head)
    else:
        log("[WARN] the upstream HEAD is no longer the pin (HEAD=%s, pin=%s); the check still runs against the pinned commit."
            % (head, expect_commit))
    return dest


def fetch_tag_clone(url, dest, tag, expect_commit, name, log=print):
    log("[INFO] fetching %s: %s (tag %s) -> %s" % (name, url, tag, dest))
    _clone(url, dest, depth=1, branch=tag, log=log)
    commit = _check_commit(dest, tag, expect_commit, log=log)
    log("[OK] %s pin check passed: %s resolves to %s == pin" % (name, tag, commit))
    return dest


def fetch_tarball(ref, vendor_root, url, expect_sha256, log=print):
    """下载 tarball，下载完就核 sha256，不符就删掉半成品并红。"""
    dest = os.path.join(vendor_root, PATHS[ref])
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isfile(dest):
        actual = sha256_file(dest)
        if actual == expect_sha256:
            log("[INFO] already on disk with a matching sha256, not downloading again: %s" % dest)
        else:
            log("[WARN] the copy on disk has a mismatching sha256 (%s), downloading again: %s" % (actual[:16] + "...", dest))
    if not os.path.isfile(dest) or sha256_file(dest) != expect_sha256:
        part = dest + ".part"
        log("[INFO] downloading %s -> %s" % (url, dest))
        try:
            with urllib.request.urlopen(url, timeout=120) as response, open(part, "wb") as handle:
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    handle.write(chunk)
        except Exception as exc:  # noqa: BLE001
            _discard(part)
            raise VendorRefFetchError("the download failed: %s (%s)" % (exc, url))
        actual = sha256_file(part)
        if actual != expect_sha256:
            os.remove(part)
            raise VendorRefFetchError(
                "the %s tarball sha256 is not the pinned value: got %s, pin says %s (the half-finished download %s was deleted)"
                % (ref, actual, expect_sha256, part))
        os.replace(part, dest)
    size = os.path.getsize(dest)
    actual = sha256_file(dest)
    if actual != expect_sha256:
        raise VendorRefFetchError("the %s tarball sha256 does not match: got %s, pin says %s" % (ref, actual, expect_sha256))
    log("[OK] %s tarball pin check passed: %d bytes, sha256 = %s" % (ref, size, actual))
    return dest


def fetch_bullet(vendor_root, url, expect_sha256, log=print):
    return fetch_tarball("bullet", vendor_root, url, expect_sha256, log=log)


def fetch_vulkan_headers(vendor_root, url, expect_sha256, log=print):
    return fetch_tarball("vulkan-headers", vendor_root, url, expect_sha256, log=log)


def status(anchor=REPO_ROOT):
    resolved = vendor_site(anchor)
    print("[INFO] anchor = %s" % os.path.abspath(anchor))
    print("[INFO] main checkout = %s%s"
          % (resolved.main_root or "(unavailable)",
             "" if resolved.main_why is None else " (%s)" % resolved.main_why))
    print("[INFO] %s" % resolved.describe())
    print("[INFO] fetch command: %s" % FETCH_COMMAND)
    for _ref in sorted(FETCH_COMMANDS):
        print("[INFO] fetch command (%s): %s" % (_ref, FETCH_COMMANDS[_ref]))
    for ref in sorted(PATHS):
        site = vendor_site(anchor)
        if not resolved.found and site.override is None:
            print("[SKIP] %-8s %s (no vendor root among the candidates)" % (ref, PATHS[ref]))
            continue
        try:
            print("[OK] %-8s %s" % (ref, require(ref, anchor=anchor)))
        except VendorRefUnavailable as exc:
            print("[SKIP] %-8s %s" % (ref, exc))
        except VendorRefBroken as exc:
            print("[FAIL] %-8s %s" % (ref, exc))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in ("--status", "-s"):
        print("usage: %s [--status]" % os.path.basename(__file__), file=sys.stderr)
        return 2
    return status()


if __name__ == "__main__":
    sys.exit(main())
