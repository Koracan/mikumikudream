#!/usr/bin/env python
#MISE description="清理 .dsh/ 与 build/ 下的临时文件（白名单之外全删；默认只打印计划，--apply 才真的删）"
"""清理 .dsh/ 与 build/ 下的临时文件：白名单之外全删，默认只打印计划，--apply 才真的删。

    mise run clean [--apply] [--keep GLOB]... [--purge GLOB]...

白名单见本文件的几张表；带项目文件的目录与整跑正在用的东西不删。仓库外的路径只报一行，不动。
顺带按身份收这一棵树自己的旧孤儿窗口。

退出码：0 计划或删完 / 1 参数被点名拒绝 / 2 有整跑持锁 / 3 删除有失败 / 4 判不了锁 /
        5 有孤儿窗口没收到。
"""
import fnmatch
import os
import shutil
import stat
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import dsh_root  # noqa: E402

DSH_DIRNAME = ".dsh"
BUILD_DIRNAME = "build"

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PACK_DIR = "MMDM_PACK_EXE_DIR"
#: 不经 mise 直接起本脚本时才用得上。
DEFAULT_PACK_DIR = os.path.join(BUILD_DIRNAME, "portable-build")

EXIT_OK = 0
EXIT_BAD_ARGUMENTS = 1
EXIT_WHOLE_RUN = 2
EXIT_DELETE_FAILED = 3
EXIT_NO_LOCK_JUDGE = 4
EXIT_WINDOWS_LEFT = 5


ORPHAN_TOOL = os.path.join(ROOT, "tools", "build_dir_orphans.py")

USAGE = """usage: mise run clean [--apply] [--keep GLOB]... [--purge GLOB]...
  no argument            print the plan (dry run): what stays, what would be deleted, how big
  --apply                really delete (this entry never deletes without it); it also collects this
                         tree's own orphan windows (see "orphan windows" below)
  --keep GLOB            keep one more path (glob against the repo-relative path, "build/mine";
                         repeatable; a directory that matches is kept whole)
  --purge GLOB           delete even a whitelisted path ("build/dist/stage"); repeatable
  -h | --help | /?       this text

whitelist (everything else under <repo>/.dsh and <repo>/build is deleted):
  .dsh/{tda,lamb,vendor,qt,embed,ground,pyside6}        (the list comes from tools/dsh_root.py)
  .dsh/{wt,skills}
  build/{CMakeCache.txt,build.ninja,rules.ninja,cmake_install.cmake,CPackConfig.cmake,
         CPackSourceConfig.cmake,compile_commands.json,.ninja_deps,.ninja_log}
  build/{CMakeFiles,.qt,src,third_party,_deps,i18n,config,projects,cache,dist,screenshots,
         test-results,bench-results} and the portable build tree ($MMDM_PACK_EXE_DIR)
  the build's own products at the root of each build tree: *.exe *.dll *.pdb *.lib *.exp *.ilk
  (the layout rules only look at the root of a build tree: a scene directory holding a copy of a
  build/ tree is deleted whole instead of being half kept)

orphan windows of this tree (printed in both modes; collected only with --apply):
  a process whose program is a file under one of this tree's build directories, whose command line
  is exactly "<that program> --port 0", and whose parent is gone -- the windows a whole run started
  and an interrupted run left behind, still holding <tree>/build/mmdm_gui.exe open (LNK1104). They
  are collected one by one by identity (pid + the creation time read on their own handle), never by
  image name; another tree's windows, windows with a live parent, and windows started on a project
  file or a named port are left alone. Each one is printed as a [ORPHAN] line (pid + command line).
"""


#: .dsh/ 下整棵保留的七类资源 -> 为什么不能删。
DSH_RESOURCE_REASONS = {
    dsh_root.SUB_TDA:
        "the policy asset <repo>/.dsh/tda/miku.pmx: cases that need the full character go RED without"
        " it, and it cannot be committed (redistribution terms) -- the download link is in"
        " tests/ground_truth.py",
    dsh_root.SUB_LAMB:
        "the policy asset <repo>/.dsh/lamb/lamb-long.vmd: same class as tda (RED when missing; the"
        " password of the archive is in the video description)",
    dsh_root.SUB_VENDOR:
        "the third-party reference sources + the saba oracle harness (~285 MB, ~15 minutes to fetch):"
        " one earlier cleanup deleted this and turned three verifiers into permanently red scripts --"
        " `mise run fetch_vendor_refs` fetches it back",
    dsh_root.SUB_QT:
        "the pinned Qt 6.11.2 / win64_msvc2022_64 install (~320 MB, ~15 minutes): `mise run fetch_qt`"
        " fetches it back, and without it every GUI target is loudly skipped",
    dsh_root.SUB_EMBED:
        "the pinned embeddable CPython archive (~12 MB): `mise run fetch_python_embed` fetches it back,"
        " and packaging reads it",
    dsh_root.SUB_GROUND:
        "the collection scene (class (c) buffer): no criterion reads it, but it is the raw material of"
        " the ingests and cannot be rebuilt from the repo -- ingest it, then `--purge` it",
    dsh_root.SUB_PYSIDE6:
        "the offline stage of the pinned PySide6-Essentials / shiboken6 wheels (~78 MB, sha256 in"
        " tools/pyside6_wheels.py, $MMDM_PYSIDE6_WHEEL_DIR): a machine with the network gets them"
        " back with `mise run fetch_pyside6`, a machine without one has no other way to get them",
}

#: 不在七类里但删了会疼的几条 -> 理由。
DSH_EXTRA_REASONS = {
    "wt":
        "the parallel worktrees live here (<repo>/.dsh/wt/<name>): deleting one throws away that tree's"
        " checkout and leaves stale git worktree bookkeeping behind",
    "skills":
        "the per-checkout agent skills: re-installing them costs a fetch, and a live session may be"
        " reading them right now",
}

#: 显式覆盖指到仓库里时也算权威，不许被清理删掉。
FILE_OVERRIDE_ENVS = ("MMDM_TDA_MIKU", "MMDM_LAMB_FILE", "MMDM_PYTHON_EMBED_ZIP")


#: 整棵保留的目录名（任何一层）-> 理由。
BUILD_KEEP_DIRS = {
    "CMakeFiles":
        "CMake's own bookkeeping and the per-target object files (deleting it means a cold configure"
        " and a full rebuild)",
    ".qt":
        "the Qt deploy support files CMake writes at generate time",
    "src":
        "the per-target directories: CMakeFiles/ + cmake_install.cmake + that target's .lib",
    "third_party":
        "the built third-party dependencies (bullet / nanoem libs and their cmake configs)",
    "_deps":
        "where FetchContent lands (this configuration has none; kept so a future one is not deleted)",
    "i18n":
        "the UI text catalog the build deploys next to the exe (build/i18n/catalog.tsv)",
    "config":
        "one of the dev build's own data roots (it sits next to the exe): build/config/ holds the"
        " control-port preference and friends",
    "projects":
        "one of the dev build's own data roots: **projects saved by hand land here** -- not regenerable",
    "cache":
        "one of the dev build's own data roots: runtime caches next to the exe",
    "screenshots":
        "PNGs written by hand into the dev build (the screenshot operator takes the path it is given)",
    "test-results":
        "the whole run's result files (the evidence channel of): tickets quote these exact"
        " paths, so deleting them is a deliberate act (`--purge build/test-results`)",
    "bench-results":
        "one bench run's readings (text + a machine readable twin,): a bench run leaves its premises"
        " and every item's reading here, and a report quotes the exact path, so deleting it is a"
        " deliberate act (`--purge build/bench-results`)",
    "dist":
        "the portable package's product directory (the zip + the staging tree; `mise run pack`)",
    ".cache":
        "clangd LSP cache",
    "generated":
        "cmake generated code",
}

#: 整份保留的文件名（任何一层）-> 理由。
BUILD_KEEP_FILES = {
    "CMakeCache.txt":
        "the configure cache (also the file the GUI-switch guard compares)",
    "build.ninja":
        "ninja's build graph",
    "rules.ninja":
        "the same, for the generator that writes one",
    "cmake_install.cmake":
        "CMake's install script (one at every level)",
    "CPackConfig.cmake":
        "CPack's configuration, written at generate time",
    "CPackSourceConfig.cmake":
        "the same, for the source package",
    "compile_commands.json":
        "the compilation database (kept whenever it exists)",
    ".ninja_deps":
        "the header dependencies (deleting it means the next build recompiles everything)",
    ".ninja_log":
        "ninja's build log: incremental builds and trustworthy relinks read it",
}

#: 下面三张名字表只认距构建根一层以内的条目，避免假 build/ 因里面有个 exe 就半棵留下。
BUILD_KEEP_SUFFIXES = {
    ".exe":
        "build products: mmdm.exe / mmdm_gui.exe and the per-target test exes (the stale guard judges"
        " exactly build/*.exe)",
    ".dll":
        "build products: the shipped python3*.dll and anything else the build links",
    ".pdb":
        "debug symbols of the objects above (a relink needs them to mean anything)",
    ".lib":
        "the static libraries of the targets (they live in src/<target>/ and third_party/)",
    ".exp":
        "linker export files that sit next to a .dll",
    ".ilk":
        "incremental link state",
}


class Keep(object):
    """一条路径为什么留下；walk 控制是否继续往里判，inherit 让子节点默认跟着保留。"""

    __slots__ = ("reason", "walk", "inherit")

    def __init__(self, reason, walk=False, inherit=False):
        self.reason = reason
        self.walk = walk
        self.inherit = inherit


def match_any(rel, patterns):
    """返回命中的模式或 None；模式是相对某一棵树的 posix 路径 glob。"""
    for pattern in patterns:
        if fnmatch.fnmatch(rel, pattern):
            return pattern
    return None


def rebase(value, prefix):
    """把仓库相对的路径挪到某一棵树里；不在那棵树里就给 None。"""
    value = value.replace("\\", "/").strip("/")
    prefix = prefix.replace("\\", "/").strip("/")
    if value == prefix or not value.startswith(prefix + "/"):
        return None
    return value[len(prefix) + 1:]


def purge_inside(rel, purge):
    """purge 模式指着 rel 里面时，整棵保留的目录也得走进去。"""
    return any(pattern.startswith(rel + "/") for pattern in purge)


def entry_bytes(path):
    """读不动按 0；大小只给人看，不参与判决。"""
    try:
        if os.path.isfile(path) or os.path.islink(path):
            return os.path.getsize(path)
    except OSError:
        return 0
    total = 0
    for base, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return total


def human(size):
    if size < 1024:
        return "%d B" % size
    value = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024 or unit == "TB":
            return "%.1f %s" % (value, unit)
    return "%.1f TB" % value


def plan_tree(root, rule, purge):
    """-> (kept, deleted, unreadable)。

    deleted 里整棵删得掉的目录只报自己一条；unreadable 当保留并让祖先留下。depth 从构建根算起，
    遇到嵌套构建根重新从 0 算。
    """
    def walk(path, rel, inherited, depth):
        purge_hit = match_any(rel, purge) if rel else None
        if purge_hit is not None:
            return [], [(rel, entry_bytes(path))], []
        decision = rule(rel, depth) if rel else None
        if rel and decision is None and inherited is not None:
            if not purge_inside(rel, purge):
                return [(rel, inherited)], [], []
            decision = Keep(inherited, walk=True, inherit=True)
        elif rel and decision is not None and not decision.walk and purge_inside(rel, purge):
            decision = Keep(decision.reason, walk=True, inherit=True)
        kept = [(rel, decision.reason)] if (rel and decision is not None) else []
        if decision is not None and not decision.walk:
            return kept, [], []
        if not os.path.isdir(path):
            if decision is None and rel:
                return [], [(rel, entry_bytes(path))], []
            return kept, [], []
        try:
            names = sorted(os.listdir(path))
        except OSError as exc:
            return kept, [], [(rel or root, str(exc))]
        inner = decision.reason if (decision is not None and decision.inherit) else None
        deleted, unreadable, survivors = [], [], False

        inner_depth = 0 if (decision is not None and decision.walk and not decision.inherit) \
            else depth + 1
        for name in names:
            child = "%s/%s" % (rel, name) if rel else name
            child_kept, child_deleted, child_unreadable = walk(os.path.join(path, name), child, inner,
                                                              inner_depth)
            kept += child_kept
            deleted += child_deleted
            unreadable += child_unreadable
            if child_kept or child_unreadable:
                survivors = True
        if survivors or not rel:
            return kept, deleted, unreadable
        if decision is None:
            return kept, [(rel, entry_bytes(path))], unreadable
        return kept, deleted, unreadable

    if not os.path.isdir(root):
        return [], [], []
    return walk(root, "", None, 0)


def dsh_rule(extra_keep, keep_patterns, purge):

    table = {}
    for sub in dsh_root.SUBS:
        table[sub] = DSH_RESOURCE_REASONS[sub]
    table.update(DSH_EXTRA_REASONS)
    table.update(extra_keep)

    def rule(rel, _depth=0):
        hit = match_any(rel, keep_patterns)
        if hit is not None:
            return Keep("(--keep %s)" % hit)
        reason = table.get(rel)
        if reason is None:
            return None
        if purge_inside(rel, purge):
            return Keep(reason, walk=True, inherit=True)
        return Keep(reason)

    return rule


def build_rule(nested_roots, keep_patterns):


    def rule(rel, depth=0):
        hit = match_any(rel, keep_patterns)
        if hit is not None:
            return Keep("(--keep %s)" % hit)
        if rel in nested_roots:
            return Keep(nested_roots[rel], walk=True)
        if depth > 1:
            return None
        name = rel.rsplit("/", 1)[-1]
        if name in BUILD_KEEP_DIRS:
            return Keep(BUILD_KEEP_DIRS[name])
        if name in BUILD_KEEP_FILES:
            return Keep(BUILD_KEEP_FILES[name])
        lowered = name.lower()
        for suffix in sorted(BUILD_KEEP_SUFFIXES):
            if lowered.endswith(suffix):
                return Keep(BUILD_KEEP_SUFFIXES[suffix])
        return None

    return rule


def lock_judge():
    """-> (rc, 判词行)；拿不到锁的实现就答不出来，给 rc=4。"""
    tests_dir = os.path.join(ROOT, "tests")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    try:
        import run_all_lock
    except ImportError as exc:  # noqa: BLE001
        return EXIT_NO_LOCK_JUDGE, [
            "cannot judge whether a whole run is in progress: the lock implementation is missing (%s)"
            % exc,
            "  looking for: %s" % os.path.join(tests_dir, "run_all_lock.py"),
            "  this entry refuses to delete what a whole run may be using (build/test-tmp/)"]
    lock = run_all_lock.RunLock()
    if not os.path.exists(lock.path):
        return EXIT_OK, []
    holder = lock.holder() or {}
    pid = holder.get("pid")
    if pid and run_all_lock.process_alive(pid):
        return EXIT_WHOLE_RUN, [
            "a whole run is in progress in this checkout: pid %s holds %s (since %s)"
            % (pid, lock.path, holder.get("started") or "an unknown time"),
            "  that run is sharing build/test-tmp/<module>/ with us, so nothing was touched",
            "  wait for pid %s, or delete %s by hand if that pid was recycled" % (pid, lock.path)]
    return EXIT_OK, []


def path_in_repo(value):
    """环境变量给的那个路径 -> 仓库内的绝对路径；空 / 不在仓库里就是 None。"""
    if not value:
        return None
    absolute = os.path.abspath(value)
    try:
        if os.path.commonpath([absolute, ROOT]) != ROOT:
            return None
    except ValueError:  # 不同盘符时 commonpath 会抛
        return None
    return absolute


def is_inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


#: 嵌套的构建树目录要留，里面按同一张表判。
NESTED_TREE_REASON = ("another build tree (MMDM_BUILD_DIR / MMDM_PACK_EXE_DIR) is nested here: the"
                      " directory stays and its inside is judged by the same build table")


def roots(notes):
    """-> [(名字, 绝对路径, 嵌套的构建树)]；仓库外的值只报一行，嵌套的不单独走。"""
    candidates = [os.path.join(ROOT, BUILD_DIRNAME)]
    for value in (os.environ.get(ENV_BUILD_DIR),):
        if path_in_repo(value) is not None:
            candidates.append(path_in_repo(value))
    pack_value = os.environ.get(ENV_PACK_DIR)
    pack = path_in_repo(pack_value) if pack_value else os.path.join(ROOT, DEFAULT_PACK_DIR)
    if pack is not None:
        candidates.append(pack)
    for name, value in ((ENV_BUILD_DIR, os.environ.get(ENV_BUILD_DIR)),
                        (ENV_PACK_DIR, pack_value)):
        if value and path_in_repo(value) is None:
            notes.append("%s=%s is outside this repo: left alone (this entry only walks %s)"
                         % (name, value, ROOT))
    unique, seen = [], set()
    for path in candidates:
        absolute = os.path.abspath(path)
        if absolute not in seen:
            seen.add(absolute)
            unique.append(absolute)
    trees = [(DSH_DIRNAME, os.path.join(ROOT, DSH_DIRNAME), {})]
    for path in unique:
        if any(path != other and is_inside(path, other) for other in unique):
            continue
        nested = {}
        for other in unique:
            if other != path and is_inside(other, path):
                nested[os.path.relpath(other, path).replace("\\", "/")] = NESTED_TREE_REASON
        trees.append((BUILD_DIRNAME, path, nested))
    return trees


def overrides_in_repo():
    """显式覆盖里指到仓库内的那些 -> {仓库相对路径（posix）: 理由}；目录级与文件级一视同仁。"""
    found = {}
    for name in list(dsh_root.OVERRIDE_ENVS.values()) + list(FILE_OVERRIDE_ENVS):
        path = path_in_repo(os.environ.get(name))
        if path is not None:
            found[os.path.relpath(path, ROOT).replace("\\", "/")] = \
                "$%s points here (an explicit override is authoritative)" % name
    return found


def parse_arguments(argv):
    """-> (kind, payload)：kind ∈ {help, refuse, run}；refuse 的 payload 是判词行。"""
    apply_delete = False
    keep, purge = [], []
    index = 0
    while index < len(argv):
        token = argv[index]
        lowered = token.lower()
        if lowered in ("-h", "--help", "/?"):
            return "help", None
        if lowered == "--apply":
            apply_delete = True
            index += 1
            continue
        if lowered in ("--keep", "--purge"):
            if index + 1 >= len(argv):
                return "refuse", ["%s takes a value: a path or glob relative to the repo root, e.g."
                                  " \"%s build/dist/stage\"" % (token, token)]
            (keep if lowered == "--keep" else purge).append(
                argv[index + 1].replace("\\", "/").strip("/"))
            index += 2
            continue
        if lowered.startswith(("--keep=", "--purge=")):
            return "refuse", ["%s: write the value as a separate token (\"--keep build/mine\")" % token]
        return "refuse", ["%r is not an argument of mise run clean" % token]
    for pattern in purge:
        if pattern in keep:
            return "refuse", ["%s is both --keep and --purge: that is a contradiction" % pattern]
    return "run", (apply_delete, keep, purge)


def remove_path(path):
    """Windows 上只读文件会让删除失败，所以先清只读位再重试。"""
    if not os.path.isdir(path) or os.path.islink(path):
        try:
            os.remove(path)
            return
        except OSError as first:
            os.chmod(path, stat.S_IWRITE)
            try:
                os.remove(path)
            except OSError:
                raise first
        return
    try:
        shutil.rmtree(path)
        return
    except OSError as first:
        for base, dirs, names in os.walk(path):
            for name in list(names) + list(dirs):
                try:
                    os.chmod(os.path.join(base, name), stat.S_IWRITE)
                except OSError:
                    pass
        shutil.rmtree(path, ignore_errors=True)
        if os.path.exists(path):
            raise first


def apply_plan(deleted):
    """-> 删不掉的路径及其原因（其余照删）。"""
    failures = []
    for rel, _size in deleted:
        try:
            remove_path(os.path.join(ROOT, rel.replace("/", os.sep)))
        except OSError as exc:
            failures.append((rel, str(exc)))
    return failures


def sweep_orphan_windows(build_trees, apply_delete):
    """-> (要转印的报告行, 没收掉的个数, 一句"看不见")；工具不在或看不见不算失败，但要说出来。"""
    if not os.path.isfile(ORPHAN_TOOL):
        return [], 0, ("the orphan window sweeper is not on this tree (%s), so this tree's windows were"
                       " left alone" % ORPHAN_TOOL)
    argv = [sys.executable, ORPHAN_TOOL]
    for path in build_trees:
        argv += ["--build-dir", path]
    if apply_delete:
        argv.append("--apply")
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        return [], 0, "the orphan window sweeper could not be started (%s)" % exc
    lines = [line for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines() if line.strip()]
    if proc.returncode == 1:
        return lines, 0, "this tree's orphan windows could not be looked for (the sweeper said so above)"
    return lines, 1 if proc.returncode == 3 else 0, None


def main(argv):
    kind, payload = parse_arguments(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "refuse":
        for line in payload:
            print("[FAIL] " + line, file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return EXIT_BAD_ARGUMENTS
    apply_delete, keep_patterns, purge_patterns = payload

    rc, lines = lock_judge()
    if rc != EXIT_OK:
        for line in lines:
            print("[FAIL] " + line, file=sys.stderr)
        return rc

    notes = []
    trees = roots(notes)
    extra_keep = overrides_in_repo()
    print("[INFO] clean %s" % ROOT)
    print("[INFO] trees: %s" % ", ".join(path for _kind, path, _nested in trees))
    print("[INFO] the whitelist and its reasons are the tables in this file; everything else is deleted")

    # 先收窗口再删盘上的文件；默认只打计划，报告行由那个工具成形，这里只转印。
    build_trees = [path for kind, path, _nested in trees if kind == BUILD_DIRNAME]
    window_lines, windows_left, window_why = sweep_orphan_windows(build_trees, apply_delete)
    if window_why:
        print("[WARN] %s" % window_why)
    for line in window_lines:
        print(line)

    kept, deleted, unreadable = [], [], []
    for kind, path, nested in trees:
        prefix = os.path.relpath(path, ROOT).replace("\\", "/")
        if not os.path.isdir(path):
            notes.append("%s does not exist: nothing to do there" % path)
            continue
        keep_here = [rebased for rebased in (rebase(value, prefix) for value in keep_patterns)
                     if rebased]
        purge_here = [rebased for rebased in (rebase(value, prefix) for value in purge_patterns)
                      if rebased]
        if kind == DSH_DIRNAME:
            here_keep = {}
            for rel, reason in extra_keep.items():
                rebased = rebase(rel, prefix)
                if rebased:
                    here_keep[rebased] = reason
            rule = dsh_rule(here_keep, keep_here, purge_here)
        else:
            rule = build_rule(nested, keep_here)
        tree_kept, tree_deleted, tree_unreadable = plan_tree(path, rule, purge_here)
        kept.extend(("%s/%s" % (prefix, rel) if rel else prefix, reason) for rel, reason in tree_kept)
        deleted.extend(("%s/%s" % (prefix, rel) if rel else prefix, size) for rel, size in tree_deleted)
        unreadable.extend(tree_unreadable)

    for pattern in purge_patterns:
        if not any(fnmatch.fnmatch(rel, pattern) for rel, _size in deleted):
            print("[FAIL] --purge %s matched nothing: it is not on the whitelist and not on disk"
                  % pattern, file=sys.stderr)
            return EXIT_BAD_ARGUMENTS
    for pattern in keep_patterns:
        if not any(fnmatch.fnmatch(rel, pattern) for rel, _reason in kept + deleted):
            notes.append("--keep %s matched nothing on this tree" % pattern)

    for line in notes:
        print("[INFO] %s" % line)
    for rel, reason in kept:
        print("[KEEP] %s -- %s" % (rel, " ".join(reason.split())))
    for rel, size in deleted:
        print("[DEL ] %s (%s)" % (rel, human(size)))
    for rel, why in unreadable:
        print("[WARN] cannot read %s: %s (kept: what cannot be read is not deleted)" % (rel, why))

    kept_bytes = sum(entry_bytes(os.path.join(ROOT, rel.replace("/", os.sep))) for rel, _r in kept)
    freed = sum(size for _rel, size in deleted)
    print("[SUMMARY] keep %d entries (%s) / delete %d entries (%s)"
          % (len(kept), human(kept_bytes), len(deleted), human(freed)))
    for rel, size in sorted(deleted, key=lambda item: item[1], reverse=True)[:5]:
        print("[SUMMARY]   biggest: %s (%s)" % (rel, human(size)))

    if not apply_delete:
        print("[OK] plan only: nothing was deleted (pass --apply to delete)")
        return EXIT_OK
    print("[INFO] deleting %d entries" % len(deleted))
    failures = apply_plan(deleted)
    if failures:
        for rel, why in failures:
            print("[FAIL] could not delete %s: %s" % (rel, why), file=sys.stderr)
        print("[FAIL] %d of %d entries were not deleted" % (len(failures), len(deleted)), file=sys.stderr)
        return EXIT_DELETE_FAILED
    print("[OK] deleted %d entries, freed %s" % (len(deleted), human(freed)))
    if windows_left:
        print("[FAIL] orphan window(s) this tree's plan named could not be collected (see the [ORPHAN]"
              " lines above)", file=sys.stderr)
        return EXIT_WINDOWS_LEFT
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
