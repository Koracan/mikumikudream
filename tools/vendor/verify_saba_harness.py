#!/usr/bin/env python3
"""校验 saba oracle harness 的 pin、部署配方与构建产物。

pin 只住在本文件，不另写一份。
用法：
  <python> tools/vendor/verify_saba_harness.py
  <python> tools/vendor/verify_saba_harness.py --fetch
  <python> tools/vendor/verify_saba_harness.py --status

校验逐字节：部署的配方必须与仓库配方一致；有上游 clone 时，部署源码还必须与它的 src 一致。
退出码：0 = 就位；1 = 有问题；--status 恒为 0。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.toolchain import cmake_driver
from tools.vendor import vendor_refs

from tools.common import hashing

SABA_URL = "https://github.com/benikabocha/saba.git"
SABA_REV = "29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332"

SABA_UPSTREAM_DIRNAME = "saba-upstream"
SABA_UPSTREAM_ENV = "MMDM_SABA_UPSTREAM"
SABA_SOURCE_DIRNAME = "saba"
REVISION_FILENAME = "REVISION.txt"

RECIPE_DIRNAME = "saba_harness"
RECIPE_FILES = (
    "saba_dump.cpp", "saba_physics_stub.cpp", "CMakeLists.txt",
    "compare_bone_dumps.py", "selftest.py", "fidelity.py",
)
SABA_SUBTREES = ("src", os.path.join("external", "glm"), os.path.join("external", "spdlog"))
SABA_EXTRA_FILES = ("LICENCE",)
SHA_RE = re.compile(r"\b[0-9a-f]{40}\b")

#: CMake 在 POSIX 上不给后缀，harness_exe() 那个路径却是两边同一份（消费者按名字找）。
BUILD_PRODUCT = "saba_dump.exe" if os.name == "nt" else "saba_dump"


sha256_file = hashing.sha256_file


def recipe_dir():
    return os.path.join(REPO_ROOT, "tools", "vendor", RECIPE_DIRNAME)


def harness_dir():
    return os.path.dirname(vendor_refs.path_of("saba-harness"))


def harness_exe():
    return vendor_refs.path_of("saba-harness")


def vendor_root():
    return vendor_refs.target_root()


def source_dir():
    return os.path.join(vendor_root(), SABA_SOURCE_DIRNAME)


def upstream_candidates():
    """候选上游 clone 按查找顺序；全部都要出现在诊断里。"""
    found = []
    override = os.environ.get(SABA_UPSTREAM_ENV)
    if override:
        found.append(("$%s (given explicitly)" % SABA_UPSTREAM_ENV, os.path.abspath(override)))
    found.append(("<vendor>/%s" % SABA_UPSTREAM_DIRNAME, os.path.join(vendor_root(), SABA_UPSTREAM_DIRNAME)))
    return found


def git_head(path):
    if not os.path.isdir(os.path.join(path, ".git")):
        return None
    proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", "replace").strip()


def tree_hashes(root):
    """relpath -> sha256，只走文件，顺序稳定。"""
    out = {}
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            out[os.path.relpath(full, root).replace(os.sep, "/")] = sha256_file(full)
    return out


def tree_diff(a_root, b_root):
    """两棵树不一致的条目：[(rel, 状态)]。"""
    a, b = tree_hashes(a_root), tree_hashes(b_root)
    diff = []
    for rel in sorted(set(a) | set(b)):
        if a.get(rel) != b.get(rel):
            diff.append((rel, "only in A" if rel not in b else ("only in B" if rel not in a else "different content")))
    return diff


def recorded_revision():
    """从 REVISION.txt 取 revision：(sha 或 None, 路径, 首行)。"""
    path = os.path.join(source_dir(), REVISION_FILENAME)
    if not os.path.isfile(path):
        return None, path, ""
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    match = SHA_RE.search(text)
    first = text.strip().splitlines()[0] if text.strip() else ""
    return (match.group(0) if match else None), path, first


def recipe_drift():
    drift = []
    for name in RECIPE_FILES:
        src = os.path.join(recipe_dir(), name)
        dst = os.path.join(harness_dir(), name)
        want = sha256_file(src) if os.path.isfile(src) else None
        got = sha256_file(dst) if os.path.isfile(dst) else None
        if want != got:
            drift.append((name, want, got))
    return drift


def revision_file_text():
    lines = [
        "origin   %s" % SABA_URL,
        "revision %s" % SABA_REV,
        "license  MIT (see LICENCE)",
        "",
        "A subset copied from the pinned upstream revision (nothing was modified):",
        "  src/                        upstream src/ as-is",
        "  external/glm/include/       needed by every MMD/Base TU",
        "  external/spdlog/include/    needed by Saba/Base/Log.cpp",
        "  LICENCE                     upstream MIT license text",
        "",
        "MMDPhysics.cpp is compiled AS-IS against the repository vendored Bullet 2.76",
        "(CMake target saba_mmdphysics_bullet_compile_check); the running exe swaps it",
        "for saba_physics_stub.cpp (physics must not write back into bones).",
        "",
        "Re-fetch and re-verify: mise run fetch_saba_harness",
        "pin lives in tools/vendor/verify_saba_harness.py (SABA_REV).",
        "",
    ]
    return chr(10).join(lines)


def deploy_recipe(log=print):
    os.makedirs(harness_dir(), exist_ok=True)
    for name in RECIPE_FILES:
        src = os.path.join(recipe_dir(), name)
        if not os.path.isfile(src):
            raise vendor_refs.VendorRefFetchError("a recipe file is missing: %s" % src)
        shutil.copyfile(src, os.path.join(harness_dir(), name))
    log("[INFO] recipe deployed: %s -> %s (%d files)" % (recipe_dir(), harness_dir(), len(RECIPE_FILES)))


def usable_upstream():
    for label, path in upstream_candidates():
        if git_head(path):
            return label, path
    return None, None


def deploy_saba_source(log=print):
    _label, upstream = usable_upstream()
    if upstream is None:
        tried = "; ".join("%s=%s" % (lbl, p) for lbl, p in upstream_candidates())
        raise vendor_refs.VendorRefFetchError(
            "no usable upstream clone (looked at: %s). Run --fetch first (it clones into"
            " <vendor>/%s), or point $%s at an existing clean clone."
            % (tried, SABA_UPSTREAM_DIRNAME, SABA_UPSTREAM_ENV))
    dest = source_dir()
    for rel in SABA_SUBTREES:
        src = os.path.join(upstream, rel)
        if not os.path.isdir(src):
            raise vendor_refs.VendorRefFetchError("the upstream has no %s (%s)" % (rel, upstream))
        shutil.rmtree(os.path.join(dest, rel), ignore_errors=True)
        shutil.copytree(src, os.path.join(dest, rel))
    for name in SABA_EXTRA_FILES:
        src = os.path.join(upstream, name)
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(dest, name))
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, REVISION_FILENAME), "w", encoding="utf-8", newline=chr(10)) as handle:
        handle.write(revision_file_text())
    log("[INFO] saba source deployed: %s (revision %s, from %s)" % (dest, SABA_REV, upstream))


def deploy(log=print):
    deploy_recipe(log=log)
    return verify()


def fetch(log=print):
    root = vendor_root()
    os.makedirs(root, exist_ok=True)
    upstream = os.path.join(root, SABA_UPSTREAM_DIRNAME)
    vendor_refs._clone(SABA_URL, upstream, log=log)
    vendor_refs._check_commit(upstream, SABA_REV, SABA_REV, log=log, refetch_sha=SABA_REV)
    deploy_saba_source(log=log)
    deploy_recipe(log=log)
    build(log=log)
    return verify()


def build(log=print):
    """构建部署副本，并把 saba_dump.exe 放到判据认的那个位置。"""
    source = harness_dir()
    recipe = os.path.join(source, "CMakeLists.txt")
    if not os.path.isfile(recipe):
        raise vendor_refs.VendorRefFetchError(
            "the recipe is not deployed yet (run mise run fetch_saba_harness first): %s" % recipe)
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        raise vendor_refs.VendorRefFetchError("the toolchain is not there (%s): %s" % (exc.label, exc.path))
    ok, detail = toolchain.compiler_present()
    if not ok:
        raise vendor_refs.VendorRefFetchError("no clang-cl on PATH (%s)" % detail)
    build_dir = os.path.join(source, "build")
    log("[INFO] configure %s -> %s" % (source, build_dir))
    rc = toolchain.run([toolchain.cmake, "-S", source, "-B", build_dir, "-G", "Ninja",
                        cmake_driver.define("CMAKE_MAKE_PROGRAM", toolchain.ninja),
                        "-DCMAKE_BUILD_TYPE=Release"] + toolchain.compiler_args(),
                       cwd=source).returncode
    if rc != 0:
        raise vendor_refs.VendorRefFetchError("configure failed (rc=%d); the build was not attempted" % rc)
    log("[INFO] build saba_dump + saba_mmdphysics_bullet_compile_check")
    rc = toolchain.run([toolchain.cmake, "--build", build_dir], cwd=source).returncode
    if rc != 0:
        raise vendor_refs.VendorRefFetchError("the build failed (rc=%d): %s was not rebuilt"
                                              % (rc, BUILD_PRODUCT))
    built = os.path.join(build_dir, BUILD_PRODUCT)
    if not os.path.isfile(built):
        raise vendor_refs.VendorRefFetchError("the build ended but the product is not there: %s" % built)
    shutil.copy(built, harness_exe())
    log("[OK] build passed (rc=0): %s" % harness_exe())


def problems():
    bad = []
    hint = vendor_refs.fetch_hint("saba-harness")
    for name in RECIPE_FILES:
        if not os.path.isfile(os.path.join(recipe_dir(), name)):
            bad.append("the repository recipe is missing a file: %s" % os.path.join(recipe_dir(), name))
    recorded, revision_path, first_line = recorded_revision()
    if recorded is None:
        bad.append("the saba source copy is unusable: %s does not exist or holds no 40-hex revision (fetch: %s)" % (revision_path, hint))
    elif recorded != SABA_REV:
        bad.append("the revision of the saba source copy does not match: first line of %s is %s, the pin is %s" % (revision_path, first_line, SABA_REV))
    explicit = os.environ.get(SABA_UPSTREAM_ENV)
    if explicit and not git_head(os.path.abspath(explicit)):
        # 显式指定却不可用是环境坏了，必须红，不是没有上游。
        bad.append("$%s points at %s explicitly, but that is not a usable clone"
                   " (no .git there, or git cannot read a HEAD from it)"
                   % (SABA_UPSTREAM_ENV, os.path.abspath(explicit)))
    clones = [(label, path) for label, path in upstream_candidates() if git_head(path)]
    if not clones and not explicit:
        tried = "; ".join("%s=%s" % (label, path) for label, path in upstream_candidates())
        print("[INFO] no upstream clone (looked at: %s) => only the first layer is checked"
              " (REVISION.txt + deployed == recipe)" % tried)
        print("[INFO] checking the source bytes too needs a read-only upstream clone:"
              " point $%s at one, or run --fetch" % SABA_UPSTREAM_ENV)
        print("[INFO] fetch command: %s" % hint)
    for label, path in clones:
        head = git_head(path)
        if head != SABA_REV:
            bad.append("the HEAD of the upstream clone does not match: %s (%s) is %s, the pin is %s" % (path, label, head, SABA_REV))
            continue
        diff = tree_diff(os.path.join(path, "src"), os.path.join(source_dir(), "src"))
        if diff:
            sample = ", ".join("%s(%s)" % item for item in diff[:3])
            bad.append("the deployed src and the src of the upstream clone differ (%d places, e.g.: %s) --"
                       " modified source means the pin is fake"
                       % (len(diff), sample))
    if not os.path.isfile(harness_exe()):
        bad.append("the build product is not there: %s (rebuild: %s)" % (harness_exe(), hint))
    if not os.path.isfile(os.path.join(harness_dir(), "compare_bone_dumps.py")):
        bad.append("the comparator is not there: %s" % os.path.join(harness_dir(), "compare_bone_dumps.py"))
    for name, want, got in recipe_drift():
        bad.append("the deployed harness differs from the repository recipe: %s (recipe %s /"
                   " deployed %s) -- they differ **byte for byte** (both sides are pinned to CRLF by"
                   " the rule), so changing one side means redeploying"
                   " (the fix: <python> tools/vendor/verify_saba_harness.py --deploy)"
                   % (name, (want or "absent")[:12], (got or "absent")[:12]))
    return bad


def verify():
    bad = problems()
    if bad:
        for item in bad:
            print("[FAIL] %s" % item)
        return 1
    print("[OK] saba harness is in place: exe=%s (saba %s; deployed == recipe)" % (harness_exe(), SABA_REV[:12]))
    for label, path in upstream_candidates():
        head = git_head(path)
        if head:
            print("[OK] the src of the upstream clone matches byte for byte: %s (HEAD=%s)" % (path, head[:12]))
    return 0


def status():
    print("[INFO] repo root        = %s" % REPO_ROOT)
    print("[INFO] vendor root      = %s" % vendor_root())
    print("[INFO] recipe (git)     = %s" % recipe_dir())
    print("[INFO] harness (deploy) = %s" % harness_dir())
    print("[INFO] saba source      = %s" % source_dir())
    print("[INFO] pin              = %s" % SABA_REV)
    for label, path in upstream_candidates():
        print("[INFO] upstream clones  = %s -> %s" % (label, git_head(path) or "(unusable)"))
    print("[INFO] fetch command    = %s" % vendor_refs.fetch_hint("saba-harness"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="saba oracle harness: pin / fetch / verify")
    ap.add_argument("--fetch", action="store_true", help="fetch the upstream + deploy the recipe + rebuild + verify")
    ap.add_argument("--deploy", action="store_true",
                    help="only redeploy the recipe (use it after changing tools/vendor/saba_harness/**)")
    ap.add_argument("--status", action="store_true", help="only print the status (rc is always 0)")
    args = ap.parse_args(argv)
    if args.status:
        return status()
    if args.deploy:
        return deploy()
    if args.fetch:
        try:
            return fetch()
        except vendor_refs.VendorRefFetchError as exc:
            print("[FAIL] %s" % exc)
            return 1
    return verify()


if __name__ == "__main__":
    sys.exit(main())
