#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run clean -- it judges the entry point that deletes things, not the product
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TOOLS, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_dir_holders as holders  # noqa: E402
import dsh_root  # noqa: E402
import process_identity  # noqa: E402
import run_all_harness as harness  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.outside_tmp_dir("mmdm-mise-clean")  # 每次整跑一个唯一落点：两棵树同时跑档位时不互删现场。
MISE = "mise"

COPIED_TOOLS = ("dsh_root.py", "build_dir_holders.py", "build_dir_orphans.py", "process_identity.py")
COPIED_TESTS = tuple(harness.RUNNER_PARTS)

KEEP_FILES = (
    ".dsh/tda/miku.pmx",
    ".dsh/lamb/lamb-long.vmd",
    ".dsh/vendor/nanoem/README.md",
    ".dsh/qt/6.11.2/msvc2022_64/bin/Qt6Core.dll",
    ".dsh/embed/python-embed.zip",
    ".dsh/ground/collect/scene.vmd",
    ".dsh/wt/w1/keep.txt",
    ".dsh/skills/skill.md",
    ".dsh/tmp/bow.vmd",
    "build/CMakeCache.txt",
    "build/build.ninja",
    "build/.ninja_deps",
    "build/.ninja_log",
    "build/cmake_install.cmake",
    "build/CPackConfig.cmake",
    "build/CMakeFiles/mmdm.dir/src/core/a.obj",
    "build/.qt/QtDeploySupport.cmake",
    "build/src/core/cmake_install.cmake",
    "build/src/core/mmdm_core.lib",
    "build/third_party/alembic/Alembic.lib",
    "build/i18n/catalog.tsv",
    "build/config/control-port",
    "build/projects/saved-by-hand.mmdm",
    "build/cache/blob.bin",
    "build/screenshots/mmdm_gui.png",
    "build/test-results/20261008T000000Z-fast-j8.txt",
    "build/bench-results/20261011T035633Z-bench.txt",
    "build/dist/pkg.zip",
    "build/dist/stage/pkg/mmdm.exe",
    "build/mmdm.exe",
    "build/mmdm_gui.exe",
    "build/python314.dll",
    "build/portable-build/build.ninja",
    "build/portable-build/CMakeCache.txt",
    "build/portable-build/CMakeFiles/a.obj",
    "build/portable-build/src/core/mmdm_core.lib",
    "build/portable-build/i18n/catalog.tsv",
    "build/portable-build/mmdm.exe",
)

SCENE_FILES = (
    ".dsh/probe.py",
    ".dsh/raw.json",
    ".dsh/t17/dump.jsonl",
    ".dsh/tmp/scratch/out.txt",
    ".dsh/evidence/t27.log",
    ".dsh/__pycache__/x.pyc",
    "build/_probe_facts/big.jsonl",
    "build/tmp-probe/x.py",
    "build/loose.py",
    "build/lead18x/x.log",
    "build/test-tmp/t03/out.txt",
    "build/logs/fetch_qt.log",
    "build/mcp/mmdm-mcp.py",
    "build/portable-build/junk.log",
    "build/legacy_scan/cc/d1/build/mmdm.exe",
    "build/legacy_scan/cc/d1/build/CMakeCache.txt",
)

LOOK_ALIKE_BUILD_TREE = "build/legacy_scan"


def write(path, text="x\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def wipe(path):
    for base, dirs, names in os.walk(path):
        for name in list(names) + list(dirs):
            try:
                os.chmod(os.path.join(base, name), stat.S_IWRITE)
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


def make_fake_repo(name, with_trees=True):
    repo = os.path.join(TMP, name)
    wipe(repo)
    os.makedirs(repo)
    shutil.copyfile(os.path.join(ROOT, "mise.toml"), os.path.join(repo, "mise.toml"))
    shutil.copytree(os.path.join(ROOT, "mise-tasks"), os.path.join(repo, "mise-tasks"))
    os.makedirs(os.path.join(repo, "tools"))
    os.makedirs(os.path.join(repo, "tests"))
    for name_ in COPIED_TOOLS:
        shutil.copyfile(os.path.join(TOOLS, name_), os.path.join(repo, "tools", name_))
    for name_ in COPIED_TESTS:
        shutil.copyfile(os.path.join(HERE, name_), os.path.join(repo, "tests", name_))
    if with_trees:
        for rel in KEEP_FILES + SCENE_FILES:
            write(os.path.join(repo, rel.replace("/", os.sep)))
    return repo


def clean_env(repo, extra=None):
    env = dict(os.environ)
    for key in ("MMDM_BUILD_DIR", "MMDM_PACK_EXE_DIR", "MMDM_DSH_ROOT",
                "MMDM_TDA_DIR", "MMDM_TDA_MIKU", "MMDM_LAMB_DIR", "MMDM_LAMB_FILE",
                "MMDM_VENDOR_DIR", "MMDM_QT_ROOT", "MMDM_GROUND_DIR", "MMDM_EMBED_DIR",
                "MMDM_PYTHON_EMBED_ZIP"):
        env.pop(key, None)
    env["MISE_TRUSTED_CONFIG_PATHS"] = repo
    env["MISE_TASK_OUTPUT"] = "interleave"
    for key, value in (extra or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def run_clean(repo, args=(), extra_env=None):
    proc = subprocess.run([sys.executable, os.path.join("mise-tasks", "clean.py"), *args],
                          cwd=repo, env=clean_env(repo, extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_mise_clean(repo, args=()):
    proc = subprocess.run([MISE, "run", "clean", *args], cwd=repo, env=clean_env(repo),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def exists(repo, rel):
    return os.path.exists(os.path.join(repo, rel.replace("/", os.sep)))


def lock_path(repo):
    proc = subprocess.run([sys.executable, "-c",
                           "import sys; sys.path.insert(0, 'tests'); import run_all_lock;"
                           " print(run_all_lock.RUN_LOCK_PATH)"],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


class EveryFakeRepoHoldsWhatItsFilesImportTest(unittest.TestCase):

    def test_every_fake_repo_a_builder_builds_is_import_complete(self):
        import test_tools_mise_test

        repos = [("mise clean (this module)", make_fake_repo("guard-imports-clean")),
                 ("the runner harness", harness.make_repo(
                     "guard-imports-harness", {"test_aaa_plain.py": harness.trivial_module()})),
                 ("mise test (the self-test sibling)",
                  test_tools_mise_test.make_fake_repo("guard-imports-test")[0])]
        for label, repo in repos:
            with self.subTest(builder=label):
                self.assertEqual(harness.uncopied_imports(repo), [],
                                 "the fake repo of %s is missing a part its own files import" % label)


class CleanPlanTest(unittest.TestCase):
    def test_the_default_is_a_plan_and_nothing_is_deleted(self):
        repo = make_fake_repo("plan-only")
        rc, out = run_clean(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[OK] plan only: nothing was deleted", out)
        self.assertIn("[DEL ] .dsh/probe.py", out)
        self.assertIn("[KEEP] .dsh/tda", out)
        for rel in SCENE_FILES:
            self.assertTrue(exists(repo, rel), "the dry run deleted %s:\n%s" % (rel, out))

    def test_apply_deletes_the_scene_and_keeps_every_whitelisted_path(self):
        repo = make_fake_repo("apply")
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(rc, 0, out)
        for rel in SCENE_FILES:
            self.assertFalse(exists(repo, rel), "the scene path %s survived:\n%s" % (rel, out))
        for rel in KEEP_FILES:
            self.assertTrue(exists(repo, rel), "the whitelisted path %s was deleted:\n%s" % (rel, out))
        self.assertIn("[OK] deleted", out)

    def test_a_look_alike_build_tree_under_a_scene_dir_goes_whole(self):
        repo = make_fake_repo("look-alike")
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(os.path.join(repo, LOOK_ALIKE_BUILD_TREE.replace("/", os.sep))),
                         "a scene directory holding a fake build/ tree has to go whole:\n%s" % out)
        self.assertTrue(exists(repo, "build/CMakeCache.txt"))

    def test_the_bow_scene_survives_while_the_rest_of_tmp_goes(self):
        repo = make_fake_repo("bow")
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(rc, 0, out)
        self.assertTrue(exists(repo, ".dsh/tmp/bow.vmd"), out)
        self.assertFalse(exists(repo, ".dsh/tmp/scratch/out.txt"), out)
        self.assertFalse(os.path.exists(os.path.join(repo, ".dsh", "tmp", "scratch")), out)

    def test_a_tree_without_dsh_or_build_is_green(self):
        repo = make_fake_repo("empty", with_trees=False)
        rc, out = run_clean(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("does not exist: nothing to do there", out)
        self.assertIn("[SUMMARY] keep 0 entries", out)


class CleanArgumentsTest(unittest.TestCase):
    def test_an_unknown_argument_is_refused_by_name(self):
        repo = make_fake_repo("bad-arg")
        rc, out = run_clean(repo, ("--applyy",))
        self.assertEqual(rc, 1, out)
        self.assertIn("--applyy", out)
        for rel in SCENE_FILES:
            self.assertTrue(exists(repo, rel), "--applyy still deleted %s" % rel)

    def test_keep_protects_a_path_the_table_would_delete(self):
        repo = make_fake_repo("keep")
        rc, out = run_clean(repo, ("--apply", "--keep", "build/_probe_facts"))
        self.assertEqual(rc, 0, out)
        self.assertTrue(exists(repo, "build/_probe_facts/big.jsonl"), out)
        self.assertFalse(exists(repo, "build/tmp-probe/x.py"), out)

    def test_a_keep_that_matches_nothing_is_reported(self):
        repo = make_fake_repo("keep-miss")
        rc, out = run_clean(repo, ("--keep", "build/nothing-here"))
        self.assertEqual(rc, 0, out)
        self.assertIn("--keep build/nothing-here matched nothing", out)

    def test_purge_deletes_a_whitelisted_path(self):
        repo = make_fake_repo("purge")
        rc, out = run_clean(repo, ("--apply", "--purge", "build/test-results"))
        self.assertEqual(rc, 0, out)
        self.assertFalse(exists(repo, "build/test-results/20261008T000000Z-fast-j8.txt"), out)
        self.assertTrue(exists(repo, "build/dist/pkg.zip"), out)
        self.assertTrue(exists(repo, ".dsh/tda/miku.pmx"), out)

    def test_purge_can_point_inside_a_whitelisted_directory(self):
        repo = make_fake_repo("purge-nested")
        rc, out = run_clean(repo, ("--apply", "--purge", "build/dist/stage"))
        self.assertEqual(rc, 0, out)
        self.assertFalse(exists(repo, "build/dist/stage/pkg/mmdm.exe"), out)
        self.assertTrue(exists(repo, "build/dist/pkg.zip"), out)

    def test_purge_that_matches_nothing_is_refused_and_deletes_nothing(self):
        repo = make_fake_repo("purge-miss")
        rc, out = run_clean(repo, ("--apply", "--purge", "build/vendro"))
        self.assertEqual(rc, 1, out)
        self.assertIn("--purge build/vendro matched nothing", out)
        for rel in SCENE_FILES:
            self.assertTrue(exists(repo, rel), "a refused purge still deleted %s" % rel)

    def test_a_path_that_is_both_keep_and_purge_is_refused(self):
        repo = make_fake_repo("keep-and-purge")
        rc, out = run_clean(repo, ("--keep", "build/dist", "--purge", "build/dist"))
        self.assertEqual(rc, 1, out)
        self.assertIn("contradiction", out)
        self.assertTrue(exists(repo, "build/dist/pkg.zip"))


class CleanSafetyGateTest(unittest.TestCase):
    def test_a_live_whole_run_refuses_and_touches_nothing(self):
        repo = make_fake_repo("live-run")
        lock = lock_path(repo)
        write(lock, '{"pid": %d, "token": "case", "started": "now"}\n' % os.getpid())
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(rc, 2, out)
        self.assertIn(str(os.getpid()), out)
        self.assertIn("whole run is in progress", out)
        for rel in SCENE_FILES:
            self.assertTrue(exists(repo, rel), "the live-run refusal still deleted %s" % rel)
        self.assertTrue(os.path.exists(lock), "the refusal must not touch the lock itself")

    def test_a_stale_lock_does_not_block_the_cleanup(self):
        repo = make_fake_repo("stale-run")
        finished = subprocess.Popen([sys.executable, "-c", "pass"], cwd=repo)
        finished.wait()
        write(lock_path(repo), '{"pid": %d, "token": "gone", "started": "long ago"}\n'
              % finished.pid)
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(rc, 0, out)
        self.assertFalse(exists(repo, "build/tmp-probe/x.py"), out)

    def test_a_read_only_scene_file_is_still_deleted(self):
        repo = make_fake_repo("read-only")
        target = os.path.join(repo, "build", "loose.py")
        os.chmod(target, stat.S_IREAD)
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(target), out)

    def test_an_in_repo_build_dir_is_cleaned_alongside_build(self):
        # dist / portable-build / test-tmp 都硬编码在 <repo>/build 下。
        repo = make_fake_repo("in-repo-build-dir")
        write(os.path.join(repo, "build2", "CMakeCache.txt"))
        write(os.path.join(repo, "build2", "src", "core", "mmdm_core.lib"))
        write(os.path.join(repo, "build2", "scene.py"))
        rc, out = run_clean(repo, ("--apply",),
                            extra_env={"MMDM_BUILD_DIR": os.path.join(repo, "build2")})
        self.assertEqual(rc, 0, out)
        self.assertFalse(exists(repo, "build2/scene.py"), out)
        self.assertTrue(exists(repo, "build2/CMakeCache.txt"), out)
        self.assertTrue(exists(repo, "build2/src/core/mmdm_core.lib"), out)
        self.assertFalse(exists(repo, "build/tmp-probe/x.py"), out)

    def test_an_out_of_repo_build_dir_is_reported_and_left_alone(self):
        repo = make_fake_repo("outside-build")
        outside = os.path.join(TMP, "outside-build-tree")
        wipe(outside)
        write(os.path.join(outside, "junk.py"))
        rc, out = run_clean(repo, ("--apply",), extra_env={"MMDM_BUILD_DIR": outside})
        self.assertEqual(rc, 0, out)
        self.assertIn("MMDM_BUILD_DIR=%s is outside this repo" % outside, out)
        self.assertTrue(os.path.exists(os.path.join(outside, "junk.py")),
                        "an out-of-repo build dir must not be touched:\n%s" % out)
        self.assertFalse(exists(repo, "build/tmp-probe/x.py"), out)


class CleanWhitelistTableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("mmdm_clean_entry",
                                                      os.path.join(ROOT, "mise-tasks", "clean.py"))
        cls.clean = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.clean)

    def test_every_resource_dsh_root_knows_is_on_the_whitelist_with_a_reason(self):
        self.assertEqual(set(self.clean.DSH_RESOURCE_REASONS), set(dsh_root.SUBS),
                         "the resource whitelist and tools/dsh_root.py's SUBS drifted apart")
        for name, reason in self.clean.DSH_RESOURCE_REASONS.items():
            self.assertTrue(str(reason).strip(), "the reason for .dsh/%s is empty" % name)

    def test_every_build_rule_carries_a_reason(self):
        for table in (self.clean.BUILD_KEEP_DIRS, self.clean.BUILD_KEEP_FILES,
                      self.clean.BUILD_KEEP_SUFFIXES, self.clean.DSH_EXTRA_REASONS):
            self.assertTrue(table, "a whitelist table is empty")
            for name, reason in table.items():
                self.assertTrue(str(reason).strip(), "the reason for %s is empty" % name)
        for suffix in self.clean.BUILD_KEEP_SUFFIXES:
            self.assertTrue(suffix.startswith("."), "%s is not a suffix" % suffix)

    def test_the_build_state_without_which_a_rebuild_is_cold_is_on_the_whitelist(self):
        for name in ("CMakeCache.txt", "build.ninja", ".ninja_deps", ".ninja_log"):
            self.assertIn(name, self.clean.BUILD_KEEP_FILES)
        for name in ("CMakeFiles", "src", "third_party", "dist"):
            self.assertIn(name, self.clean.BUILD_KEEP_DIRS)
        for suffix in (".exe", ".dll", ".lib"):
            self.assertIn(suffix, self.clean.BUILD_KEEP_SUFFIXES)


class CleanMiseWiringTest(unittest.TestCase):
    def test_mise_run_clean_runs_the_entry_point(self):
        repo = make_fake_repo("mise-wiring")
        rc, out = run_mise_clean(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[KEEP] .dsh/tda", out)
        self.assertIn("[OK] plan only: nothing was deleted", out)
        for rel in SCENE_FILES:
            self.assertTrue(exists(repo, rel), "mise run clean deleted %s without --apply" % rel)



PROBE_EXE = "mmdm_orphan_probe_%s.exe"

PROBE_STARTER = ("import subprocess, sys\n"
                 "p = subprocess.Popen([sys.argv[1]] + sys.argv[2:], stdin=0)\n"
                 "print(p.pid, flush=True)\n")
PROBE_STARTER_STAYS = PROBE_STARTER + "sys.stdin.read()\n"

INJECTION = ("    window_lines, windows_left, window_why = sweep_orphan_windows(build_trees, apply_delete)",
             "    window_lines, windows_left, window_why = sweep_orphan_windows(build_trees, False)"
             "        # reverse proof: the collecting step is gone")


def probe_source():
    windows = os.environ.get("SystemRoot") or "C:" + os.sep + "Windows"
    return os.path.join(windows, "System32", "cmd.exe")


def install_probe(tree_root, label):
    build = os.path.join(tree_root, "build")
    os.makedirs(build, exist_ok=True)
    exe = os.path.join(build, PROBE_EXE % label)
    source = probe_source()
    assert os.path.isfile(source), "the probe program is not there: %s" % source
    shutil.copyfile(source, exe)
    return exe


def table_row(pid):
    for row in (holders.rows() or []):
        if int(row[0]) == int(pid):
            return row
    return None


def await_gone(pid, what):
    while table_row(pid):
        pass


def await_window_row(pid):
    while True:
        row = table_row(pid)
        if row is None or (row[2] and row[3]):
            return row


def start_probe(exe, args, parent_stays):
    read_fd, write_fd = os.pipe()
    os.set_inheritable(read_fd, True)
    starter = subprocess.Popen([sys.executable, "-c",
                                PROBE_STARTER_STAYS if parent_stays else PROBE_STARTER, exe, *args],
                               stdin=read_fd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True)
    os.close(read_fd)
    line = starter.stdout.readline()
    assert line.strip().isdigit(), ("the probe starter (pid %d) did not hand over a pid: it said %r"
                                    % (starter.pid, line))
    pid = int(line.strip())
    if not parent_stays:
        starter.wait()
        await_gone(starter.pid, "the probe's parent (the starter)")
    return pid, starter, write_fd


def sweep_problems(rc, out, pid, command, assigned, named, collected):
    problems = []
    named_lines = [line for line in (out or "").splitlines() if line.startswith("[ORPHAN]")]
    this_one = [line for line in named_lines if line.startswith("[ORPHAN] pid %d -- " % pid)]
    reported = [line for line in named_lines
                if line.startswith("[ORPHAN] pid %d %s" % (pid, process_identity.COLLECTED))]
    if named and not this_one:
        problems.append("%s: pid %d (%s) is a test-shaped orphan window of this tree, but the plan does"
                        " not name it\n--- mise run clean said:\n%s" % (assigned, pid, command, out))
    if this_one and command not in this_one[0]:
        problems.append("%s: pid %d (%s) is named, but not by its command line: %s"
                        % (assigned, pid, command, this_one[0]))
    if not named and this_one:
        problems.append("%s: pid %d (%s) must be left alone, but the plan names it: %s"
                        % (assigned, pid, command, this_one[0]))
    if collected and not reported:
        problems.append("%s: pid %d (%s) is a test-shaped orphan window of this tree, but mise run clean"
                        " --apply did not collect it\n--- mise run clean said:\n%s"
                        % (assigned, pid, command, out))
    if not collected and table_row(pid) is None:
        problems.append("%s: pid %d (%s) must be left alone, but it is not in the process list any more"
                        % (assigned, pid, command))
    if rc != 0:
        problems.append("%s: mise run clean returned rc=%d (expected 0)" % (assigned, rc))
    return problems


def drop_the_collection(repo):
    path = os.path.join(repo, "mise-tasks", "clean.py")
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    old, new = INJECTION
    assert text.count(old) == 1, ("the injection site is not unique in mise-tasks/clean.py (found %d):"
                                  " the verdict below would be about something else" % text.count(old))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.replace(old, new))


class CleanOrphanWindowSweepTest(unittest.TestCase):

    def started(self, tree_root, label, args=("--port", "0"), parent_stays=False):
        exe = install_probe(tree_root, label)
        pid, starter, write_fd = start_probe(exe, args, parent_stays)
        self.addCleanup(self.reap, pid, starter, write_fd)
        row = await_window_row(pid)
        self.assertIsNotNone(row, "the window this case started (pid %d) is not in the process list: the"
                                  " case cannot judge anything without it" % pid)
        self.assertEqual(os.path.normcase(row[2]), os.path.normcase(exe),
                         "the window's image path is not the one this case put in %s" % exe)
        return pid, row[3]

    def reap(self, pid, starter, write_fd):
        for one, what in ((pid, "the probe this case started"),
                          (starter.pid, "the starter this case started")):
            try:
                process_identity.collect(process_identity.of(one, witness=what))
            except Exception:                    # noqa: BLE001
                pass
        try:
            os.close(write_fd)
        except OSError:
            pass
        for one, what in ((starter.pid, "the starter this case started"),
                          (pid, "the probe this case started")):
            await_gone(one, what)
        starter.wait()

    def judge(self, rc, out, pid, command, named, collected):
        problems = sweep_problems(rc, out, pid, command, self.id().split(".")[-1], named, collected)
        self.assertEqual(problems, [], "\n".join(problems))
        if collected:
            await_gone(pid, "the orphan window this case asked clean to collect")

    def test_the_plan_names_this_trees_orphan_and_apply_collects_it(self):
        repo = make_fake_repo("orphan-of-this-tree")
        pid, command = self.started(repo, "orphan")
        rc, out = run_clean(repo)
        self.assertIsNotNone(table_row(pid), "a plan-only run must not touch a window:\n%s" % out)
        self.assertEqual(sweep_problems(rc, out, pid, command, "the plan", named=True, collected=False),
                         [], out)
        rc, out = run_clean(repo, ("--apply",))
        self.judge(rc, out, pid, command, named=True, collected=True)

    def test_a_copy_without_the_collection_leaves_the_orphan_and_the_verdict_says_who_survived(self):
        repo = make_fake_repo("orphan-without-collection")
        drop_the_collection(repo)
        pid, command = self.started(repo, "no-collection")
        rc, out = run_clean(repo, ("--apply",))
        problems = sweep_problems(rc, out, pid, command, "the reverse proof", named=True, collected=True)
        self.assertTrue(problems, "with the collecting step removed the same verdict must go red, but it"
                                  " stayed green:\n%s" % out)
        for text in problems:
            self.assertIn(str(pid), text)
            self.assertIn(command, text)
        self.assertIsNotNone(table_row(pid), "the reverse proof is only about the case's verdict: the"
                                             " window is still there (the case reaps it itself)")

    def test_a_window_with_a_live_parent_is_left_alone(self):
        repo = make_fake_repo("orphan-live-parent")
        pid, command = self.started(repo, "live-parent", parent_stays=True)
        rc, out = run_clean(repo, ("--apply",))
        self.judge(rc, out, pid, command, named=False, collected=False)

    def test_the_same_shaped_window_of_another_tree_is_left_alone(self):
        repo = make_fake_repo("orphan-other-tree")
        other = os.path.join(TMP, "orphan-other-tree-window")
        wipe(other)
        self.addCleanup(wipe, other)
        pid, command = self.started(other, "other-tree")
        rc, out = run_clean(repo, ("--apply",))
        self.assertNotIn(other, out, "a window of another tree must not even be named:\n%s" % out)
        self.judge(rc, out, pid, command, named=False, collected=False)

    def test_a_named_port_or_a_project_file_is_left_alone(self):
        repo = make_fake_repo("orphan-not-test-shaped")
        scene = os.path.join(repo, "a-project-file.mmdm")
        write(scene, "a project file, as far as any window is concerned.\n")
        arms = [self.started(repo, "named-port", args=("--port", "46123")),
                self.started(repo, "project-first", args=(scene, "--port", "0")),
                self.started(repo, "project-last", args=("--port", "0", scene))]
        rc, out = run_clean(repo, ("--apply",))
        self.assertEqual(len(arms), 3)
        for pid, command in arms:
            self.judge(rc, out, pid, command, named=False, collected=False)



if __name__ == "__main__":
    unittest.main(verbosity=2)
