#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vendor 参考源与 saba oracle harness（`.dsh/vendor/<name>/`）的定位、取回与 pin 核对 —— **唯一**实现。

## 这是什么

三个 vendor 校验脚本（`tools/verify_nanoem_vendor.py` / `verify_bullet_vendor.py` /
`verify_alembic_vendor.py`）都要拿「上游原始产物」当参考：nanoem 的 pin 死 commit、
Bullet 2.76 的官方 tarball、Alembic 1.8.12 / Imath 3.2.1 的 pin 死 tag。
这些参考源**不进版本库**（第三方字节 + 体积），躺在仓库根的 `.dsh/vendor/` 下（`.dsh` 已 gitignore）。

2026-09 的一次清理把旧的 `.dsh/vendor` 与 `.dsh/spike` 删掉之后，三个脚本全成了
「参考源找不到就 FAIL」的死脚本 —— 本文件就是为了让它们的输入**可再生成**而加的：
每个脚本都能 `--fetch` 自己取回来，并且**取回时就把 pin 核过**
（nanoem 核 commit、alembic / imath 核 tag、bullet 核 tarball 的 sha256），pin 不符**当场红**。

`saba-harness` 也走这里 —— 它不是「上游原封产物」，而是**测试用的独立 oracle 可执行**：
配方进 git（`tools/saba_harness/**`：C++ 源码 + CMakeLists + 比较器 + README + 自测），
产物由 `mise run fetch_saba_harness` 按 `tools/verify_saba_harness.py` 里的 `SABA_REV` 重建。
为什么它必须在这里判：2026-09 的清理把它删掉后，5 条 saba 交叉验证用例**静默跳过**了很久 ——
「这一份在不在」只能有一个地方判（本文件），skip 理由里必须带取回命令。

## 定位规则（顺序即优先级 —— **唯一实现**：`tools/dsh_root.py`）

候选表与顺序由 `tools/dsh_root.py`（`.dsh/` 寻址的**唯一**实现）给出，本文件只负责“缺了是红还是 skip”：

  ① `$MMDM_VENDOR_DIR`（显式**目录**：整个 vendor 根；**权威**，不回落）
  ② ★ **主检出的 `<main>/.dsh/vendor`**（`<git-common-dir>/..`；**第一自动候选**）★
  ③ `<anchor>/.dsh/vendor`
  ④ 从 anchor 往上逐级找 `<p>/.dsh/vendor`（最多 `ANCESTOR_LOOKUPS` 级）

anchor 默认 = 本文件所在仓库的根。集成工作树在 `<repo>/.dsh/wt/<name>` 下（本仓库的并行票就是这么摆的），
所以② 与 ④ 都会命中**主检出**的 `<repo>/.dsh/vendor` —— 与真值现场（`tests/ground_truth.py`）
同一套寻址：参考源是全机共用的一份，不按工作树各存一份。

★ **为什么主检出排在 anchor 前面** ★：工作树可能在**仓库外**
（`git worktree add --detach ../verify-t05`），那时 anchor 与祖先链都碰不到主检出 ⇒ “寻址不到”
会伪装成“参考源没有”。参考源全机只有主检出那一份。

## 跳过 vs 红（与 `tests/ground_truth.py` 同一份契约）

这里的「现场」就是**那一份参考源**（nanoem / bullet / alembic / imath / **saba-harness** 各算一个）：

  | 情形 | 行为 |
  |---|---|
  | `$MMDM_VENDOR_DIR` 设了但**不是一个目录** | `VendorRefBroken`（AssertionError）⇒ **红** |
  | `$MMDM_VENDOR_DIR` 设了、目录在，但**这一份参考源不在** | **红**（显式指定却不在 = 环境坏了） |
  | 没显式指定，而**这一份参考源不在盘上** | `VendorRefUnavailable`（SkipTest）⇒ **跳过**，理由里带**取回命令**与**找过的所有候选路径** |
  | 参考源在、但**类型不对**（该是目录却是个文件） | **红** |

只取一部分参考源是**合法的工作状态**（三份由各自的脚本 `--fetch` 取回；本仓库还有并行 worktree），
所以「这一份不在」是 skip —— 但它**不会静默溜走**：理由会进 `[SKIP-CENSUS]`。
每一份参考源各自带取回命令（`FETCH_COMMANDS`，只有一份）：saba harness 是**编译**出来的，要跑它自己的脚本；
`mise run fetch_vendor_refs` 一次把另外三份都取回，并且**取回时就逐份核 pin**。

「显式指定」永远优先于任何猜测：显式指定却不在 = 环境坏了，**不是**「没有参考源」。


自证（把候选与结论直接打出来）：

    <python> tools/vendor_refs.py
"""
import os
import shutil
import subprocess
import sys
import unittest
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# `.dsh/` 下“哪一份资源在哪”的规矩**只有一份**：`tools/dsh_root.py`
# （顺序：显式覆盖 > 主检出的 `.dsh/` > `<anchor>/.dsh/` > 祖先链）。本文件只负责“缺了是红还是 skip”。
_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import dsh_root  # noqa: E402 —— `.dsh/` 寻址的唯一实现

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

# 显式覆盖：指向 **vendor 根目录**（不是某个参考源）。**指定了就是权威**：不回落到自动候选。
VENDOR_DIR_ENV = "MMDM_VENDOR_DIR"
# 从 anchor 往上找几级。6 级足够覆盖 <repo>/.dsh/wt/<name>（3 级）与将来更深的布局。
ANCESTOR_LOOKUPS = 6

# 唯一的取回命令（skip 理由与文档都引用它；改这里等于改所有提示）。
FETCH_COMMAND = "mise run fetch_vendor_refs"
# 个别参考源的取回命令不一样（saba harness 要 clone 上游 + 编译）。**名字 -> 命令，只有一份**。
FETCH_COMMANDS = {
    "saba-harness": "mise run fetch_saba_harness",
}

# 上游地址。**pin 不在这里** —— pin 留在各自的校验脚本里（那里是反证的靶子）：
#   nanoem -> tools/verify_nanoem_vendor.py 的 NANOEM_SHA
#   bullet -> tools/verify_bullet_vendor.py 的 TGZ_SHA256
#   alembic / imath -> tools/verify_alembic_vendor.py 的 VENDORS[*]["rev"] / ["commit"]
#   saba-harness -> tools/verify_saba_harness.py 的 SABA_REV（另有自己的取回命令，见 FETCH_COMMANDS）
URLS = {
    "nanoem": "https://github.com/hkrn/nanoem.git",
    "alembic": "https://github.com/alembic/alembic.git",
    "imath": "https://github.com/AcademySoftwareFoundation/Imath.git",
    # Wayback Machine 的 `id_` 形态 = 取原始字节、不要 archive.org 的包装页；必须跟随 302。
    "bullet": ("https://web.archive.org/web/20160101164118id_/"
               "http://bullet.googlecode.com/files/bullet-2.76.tgz"),
}

# 每个参考源在 vendor 根下的相对路径（`require()` 与 `--status` 都用它）。
PATHS = {
    "nanoem": os.path.join("nanoem"),                      # 只读 clone
    "alembic": os.path.join("alembic"),                    # 只读 clone（tag）
    "imath": os.path.join("imath"),                        # 只读 clone（tag）
    "bullet": os.path.join("bullet", "bullet-2.76.tgz"),   # 官方 tarball
    # saba oracle harness 的**构建产物**（不是上游原封字节；配方在 tools/saba_harness/）。
    "saba-harness": os.path.join("saba-harness", "saba_dump.exe"),
}


# 哪几份参考源按**文件**判存在性（其余按目录）。只有一份。
FILE_REFS = ("bullet", "saba-harness")


class VendorRefUnavailable(unittest.SkipTest):
    """参考源**整体不在本机**（干净克隆 / 没取过）：合法状态 ⇒ 跳过（理由里带取回命令与全部候选）。

    它是 unittest.SkipTest 的子类：用例里直接调用 require() 就行，不需要自己写 try/except。
    """


class VendorRefBroken(AssertionError):
    """环境坏了，**必须红**：显式指定却不在，或 vendor 根在而要用的参考源不在。

    它是 AssertionError 的子类 ⇒ 在用例里抛出来就是一条失败（不是 skip）。
    """


class VendorRefFetchError(RuntimeError):
    """取回失败（网络 / git / 校验不过）——工具模式下变成一条 FAIL，绝不静默继续。"""


class VendorSite(object):
    """解析结果：vendor 根（没有就是 None）+ 找过的**全部**候选 + 是否显式指定过。"""

    __slots__ = ("root", "candidates", "override", "main_root", "main_why")

    def __init__(self, root, candidates, override=None, main_root=None, main_why=None):
        self.root = root
        self.candidates = list(candidates)
        self.override = override
        self.main_root = main_root          # 主检出根（拿不到就是 None）：下载时落在它下面
        self.main_why = main_why            # 主检出那条候选为什么没进候选表（None = 进了）

    @property
    def found(self):
        return self.root is not None

    def describe(self):
        """结论 + 找过的**全部**候选 + 主检出那一步的结论；skip / 红的理由全用它。"""
        head = ("vendor root = %s" % self.root) if self.found else "vendor root **not found**"
        if self.override is not None and not self.found:
            head = "$%s=%s is not a directory" % (VENDOR_DIR_ENV, self.override)
        return (head + "; candidates searched (in lookup order): " + dsh_root.render(self.candidates)
                + dsh_root.main_note(self.main_why))


def vendor_candidates(anchor=REPO_ROOT, main=None):
    """找过的**全部**候选，`(标签, 绝对路径)`，顺序 = 查找顺序。

    ★ 与 `tests/ground_truth.py` 的 `candidates()` 同构（**同一份实现**：`tools/dsh_root.py`）：
    **每一条候选都必须出现在 skip 理由里**，否则「跳过」就等于没人看见那个死掉的检查（票 02 的纪律）。

    顺序：① `$MMDM_VENDOR_DIR`（显式，权威）> ② **`<主检出>/.dsh/vendor`**（第一自动候选）>
    ③ `<anchor>/.dsh/vendor` > ④ 祖先链（最多 `ANCESTOR_LOOKUPS` 级）。
    """
    return dsh_root.candidates(("vendor",), anchor=anchor, lookups=ANCESTOR_LOOKUPS, main=main)


def vendor_site(anchor=REPO_ROOT):
    """解析 vendor 根；解析不到时 root=None（**不抛**，由 require 决定是红还是 skip）。

    显式覆盖（`$MMDM_VENDOR_DIR`）是**权威**：它在就用它，它不在就 root=None（由 require 判**红**）
    —— **不**回落到下面那些自动候选。
    """
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    all_candidates = vendor_candidates(anchor, main)
    override = os.environ.get(VENDOR_DIR_ENV)
    if override:
        root = os.path.abspath(override)
        # 显式指定：**就算它不存在**也照实记下来（require 会据此报红，并把这条列进诊断）。
        return VendorSite(root if os.path.isdir(root) else None, all_candidates, override=root,
                          main_root=main[0], main_why=main[1])
    for _label, path in all_candidates:
        if os.path.isdir(path):
            return VendorSite(path, all_candidates, main_root=main[0], main_why=main[1])
    return VendorSite(None, all_candidates, main_root=main[0], main_why=main[1])


def nearest_dsh(anchor=REPO_ROOT):
    """祖先链上最近的一个 `.dsh/` 目录（本机工作区，不是版本库内容）；没有就 None。"""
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
    """要用的 vendor 根：解析到的那个；都没有时落在**主检出 / 祖先链上已有的 `.dsh/`** 里。

    为什么不落在 `<anchor>/.dsh/vendor`：本仓库的并行 worktree 就在 `<repo>/.dsh/wt/<name>`下，
    落在 anchor 就等于每个 worktree 各克隆/各下载一份；参考源是**全机共用的一份**，
    所以优先用主检出的 `.dsh`（寻址顺序的②），再退到祖先链上已有的那个 `.dsh`。
    """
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
    """参考源 `ref`（见 PATHS）在解析到的 vendor 根下的绝对路径（**不判存在性**）。"""
    return os.path.join(target_root(site, anchor), PATHS[ref])


def fetch_hint(ref=None):
    if ref in FETCH_COMMANDS:
        return ("this one can be regenerated: run %s (it fetches by pin and rebuilds internally)" % FETCH_COMMANDS[ref])
    return ("the reference source can be regenerated: run %s (or <python> tools/verify_<name>_vendor.py --fetch)"
            % FETCH_COMMAND)


def require(ref, anchor=REPO_ROOT, kind=None):
    """要一个参考源：返回绝对路径。跳过还是红，见本文件头顶那张表。

    一句话：**显式指定却不在 ⇒ 红**；**没显式指定而这一份参考源不在盘上 ⇒ skip**
    （理由里带取回命令与**找过的所有候选路径** —— 那正是 `[SKIP-CENSUS]` 要打印的东西）。

    `kind`：`"dir"` / `"file"`；默认按 PATHS 的语义（bullet 是 tarball，其余是 clone 目录）。
    """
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


# ---------------------------------------------------------------- 取回（pin 核对在取回里就做）

sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def _git(args, cwd=None, check=True):
    """跑一条 git 命令，返回 (rc, stdout, stderr)。check=True 时非零 rc 抛 VendorRefFetchError。"""
    proc = subprocess.run(["git"] + list(args), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", "replace").strip()
    if check and proc.returncode != 0:
        raise VendorRefFetchError("git %s failed (rc=%d): %s" % (" ".join(args), proc.returncode, err))
    return proc.returncode, out, err


def _clone(url, dest, depth=None, branch=None, log=print):
    """把 url clone 到 dest（已存在就复用）。返回 True = 这次新克隆的。"""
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
    """把半成品（目录或文件）从盘上删掉：它不能留在那里冒充参考源。"""
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _check_commit(dest, rev, expect_commit, log=print, refetch_sha=None):
    """核对 rev 在 clone 里解析到的 commit == expect_commit；不通过就抛。返回 commit。"""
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
    """取回（或复用）nanoem 的只读 clone，并核对 pin 的 commit 在里面。"""
    dest = os.path.join(vendor_root, PATHS["nanoem"])
    log("[INFO] fetching nanoem: %s -> %s" % (URLS["nanoem"], dest))
    _clone(URLS["nanoem"], dest, log=log)
    commit = _check_commit(dest, expect_commit, expect_commit, log=log, refetch_sha=expect_commit)
    log("[OK] nanoem pin check passed: git rev-parse %s^{commit} == %s" % (expect_commit, commit))
    # 上游 HEAD 只是**信息**：pin 钉的是 commit，不是浮动的 HEAD（HEAD 将来会动，那不该让校验变红）。
    rc, out, _err = _git(["ls-remote", URLS["nanoem"], "HEAD"], check=False)
    head = out.split()[0] if (rc == 0 and out.split()) else "(not found)"
    if head == expect_commit:
        log("[INFO] the upstream HEAD happens to still be this pin: %s" % head)
    else:
        log("[WARN] the upstream HEAD is no longer the pin (HEAD=%s, pin=%s); the check still runs against the pinned commit."
            % (head, expect_commit))
    return dest


def fetch_tag_clone(url, dest, tag, expect_commit, name, log=print):
    """取回（或复用）某个上游 tag 的只读 clone，并核对 tag 解析到的 commit == pin。"""
    log("[INFO] fetching %s: %s (tag %s) -> %s" % (name, url, tag, dest))
    _clone(url, dest, depth=1, branch=tag, log=log)
    commit = _check_commit(dest, tag, expect_commit, log=log)
    log("[OK] %s pin check passed: %s resolves to %s == pin" % (name, tag, commit))
    return dest


def fetch_bullet(vendor_root, url, expect_sha256, log=print):
    """下载官方 Bullet 2.76 tarball，**下载完就核 sha256**（不符就删掉半成品并红）。"""
    dest = os.path.join(vendor_root, PATHS["bullet"])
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
        except Exception as exc:  # noqa: BLE001 - 网络问题也要变成一条当场红
            _discard(part)
            raise VendorRefFetchError("the download failed: %s (%s)" % (exc, url))
        actual = sha256_file(part)
        if actual != expect_sha256:
            os.remove(part)
            raise VendorRefFetchError(
                "the bullet tarball sha256 is not the pinned value: got %s, pin says %s (the half-finished download %s was deleted)"
                % (actual, expect_sha256, part))
        os.replace(part, dest)
    size = os.path.getsize(dest)
    actual = sha256_file(dest)
    if actual != expect_sha256:
        raise VendorRefFetchError("the bullet tarball sha256 does not match: got %s, pin says %s" % (actual, expect_sha256))
    log("[OK] bullet tarball pin check passed: %d bytes, sha256 = %s" % (size, actual))
    return dest


def status(anchor=REPO_ROOT):
    """诊断：vendor 根 + 每个参考源在不在（`--status` 与 skip 理由共用同一份候选）。"""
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
