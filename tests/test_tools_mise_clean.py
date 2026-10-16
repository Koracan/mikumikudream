#!/usr/bin/env python3
"""`mise run clean`（mise-tasks/clean.py）自己的契约：白名单、dry run 默认、两条安全闸。

假仓库里跑的是**真的**入口脚本，配一棵假 `.dsh/`（白名单条目 + 现场垃圾）与一棵假 `build/`
（CMake 记账 + 产物 + 现场垃圾）；锁的判据也是**真的** `tests/run_all_lock.py`（锁文件路径由它自己按
那棵树算出来）。假仓库放在 %TEMP% 下而不是 build/test-tmp：mise 会沿目录向上找配置，放在仓里会连本仓的
mise.toml 一起合进来。

这些用例判的是**白名单本身**（哪一条留下、哪一条被删），因为这条入口的语义是"不在表里的一律删" ——
表写错就会删掉不该删的东西，所以每条判据都点名一个具体的路径。
"""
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

import dsh_root  # noqa: E402 —— `.dsh/<子路径>` 的六类资源只有这一份名单（判据照它长）
import run_all_harness as harness  # noqa: E402 —— 假仓库要哪几份 runner 件只有那一份名单

TMP = os.path.join(os.environ.get("TEMP") or os.path.join(ROOT, "build"), "mmdm-mise-clean")
MISE = "mise"

#: 假仓库里要放**真的**那几份：入口脚本（整个 mise-tasks/）+ `.dsh` 的名单 + 锁那条路要的那几份
#: （锁的判据按自己那棵树算锁文件路径，所以假仓库里那把锁就是它认的那一把）。
COPIED_TOOLS = ("dsh_root.py",)
#: **不手抄**：runner 那几份的那一份名单住在 run_all_harness.RUNNER_PARTS（给整跑起子进程的夹具
#: 用的就是它）。手抄一份会漂 —— 2026-10-17：run_all_collect 多了一个 `import not_judged`，这个
#: 手抄清单少一份，假仓库里的入口当场起不来（一整个模块 16 条红）。下面那条判据就钉这件事。
COPIED_TESTS = tuple(harness.RUNNER_PARTS)

#: 白名单侧：清理之后必须**还在**的路径（每一条都点名一个理由，见 clean.py 的表）。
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

#: 现场侧：清理之后必须**不在**的路径（含两条"看起来像构建树"的：便携构建树里面的垃圾，
#: 以及一个整棵都是假的构建树）。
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

#: 一棵整棵都是假的"构建树"（上面那两条就在这里）：它自己的名字不在构建表里，所以整棵删得掉 ——
#: 构建表只认**构建根那一层**的布局，认不出"某个现场目录里还嵌着一棵假 build/"。
LOOK_ALIKE_BUILD_TREE = "build/legacy_scan"


def write(path, text="x\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def wipe(path):
    """删掉一棵假树：上一轮可能留下只读文件（Windows 的 rmtree 会因此半路失败）。"""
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
    # 外面按文档推荐设着的旋钮不许把用例的结论弄漂（None = 删掉）。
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
    """那个假仓库里整跑锁的路径 —— 问**唯一实现**（tests/run_all_lock.py 按自己那棵树算）。"""
    proc = subprocess.run([sys.executable, "-c",
                           "import sys; sys.path.insert(0, 'tests'); import run_all_lock;"
                           " print(run_all_lock.RUN_LOCK_PATH)"],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


class EveryFakeRepoHoldsWhatItsFilesImportTest(unittest.TestCase):
    """**手抄的清单会漂** —— 这一条把那种漂当场点名，而不是等它变成"一整个模块红"。

    2026-10-17 那次：`tests/run_all_collect.py` 多了一个 `import not_judged`，两个各自手抄一份
    runner 件清单的 builder 造出来的假仓库立刻在 import 那一句死掉 —— 拿 clean 那个说，一条少件变成
    `test_tools_mise_clean` 一整个模块 16 条红，而且红在一个与它判的东西毫无关系的地方。

    钉的是**三份 builder 的产物都 import 得动**：它们手上每一份文件 import 的**本仓模块**（tests/ 或
    tools/ 下有文件的那种）那棵树里都要有一份。唯一实现在 run_all_harness.uncopied_imports；三份
    builder 也**共用那一份名单**（run_all_harness.RUNNER_PARTS）。它住在快档，于是"清单漂了"在天天
    跑的那一道闸上就现形（其中一份 builder 属于自检档，它自己的红只在自检档看得见 —— 这里连它一起钉）。
    """

    def test_every_fake_repo_a_builder_builds_is_import_complete(self):
        import test_tools_mise_test  # 自检档那位同步：假仓库的第三份 builder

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
        #   正控：真的那一棵构建树还在（判据不是"把 build/ 全删了"）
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
        #   $MMDM_BUILD_DIR 指到仓库里另一棵树：它按**同一张表**判，而 <repo>/build 照样在射程里
        #   （dist / portable-build / test-tmp 都硬编码在那儿）。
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
        self.assertFalse(exists(repo, "build/tmp-probe/x.py"), out)      # 仓库里那棵照删


class CleanWhitelistTableTest(unittest.TestCase):
    """表本身：`.dsh` 的六类资源与 dsh_root.SUBS **双向**判，理由非空（这条入口的判决全在表里）。"""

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
        #   正控：这条入口至少必须保住"没有它就得从零 configure / 全量重编译"的那几样。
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
