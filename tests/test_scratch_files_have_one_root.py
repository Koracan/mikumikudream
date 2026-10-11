#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the test tree's temp root (build/test-tmp) has exactly one implementation
"""`build/test-tmp/` 是测试临时文件的**唯一落点**：只有一处实现，而且没有一条用例把文件零散写在构建树根上。

被判的是**测试机器本身**（不是产品）—— 那个根的唯一实现与每条用例自己的落点；所以这一条住在**自检档**
（`mise run test --tier self-test`），快档与全量档都不收它。

## 两条规则

扫面 = `tests/` + `tools/` + `mise-tasks/` + `benchmarks/`：bench 的待测项也要用**那一个**
临时根（`tests/tmp_root.py`），它自己的结果目录 `build/bench-results` 则由规则 [B] 经
`mise run clean` 的白名单认下 —— 所以这棵树一并进扫面，bench 不许变成第二个 scratch 落点。

* **[A] 只有一处实现**：`<repo>/tests/tmp_root.py` 是那个根的定义处。别的模块要 scratch 就
  `import tmp_root`（`tmp_root.tmp_dir("<模块>")`），不许自己拼 `build` / `test-tmp`。
  扫的是**路径构造**：`os.path.join(...)` 的参数里出现那个根的名字，或者一整个以构建目录名开头、且含
  那个根的名字的路径字面量。文档字符串与报告行那种散文不算（只有整条、无空白的路径字面量才算 —— 见
  `WHOLE_LITERAL_RE`）。
* **[B] 没有零散落点**：用例在**构建树根那一层**新造的名字，必须是构建产物，或者 `mise-tasks/clean.py`
  白名单里的东西（那份表是唯一的：`BUILD_KEEP_DIRS` / `BUILD_KEEP_FILES` / `BUILD_KEEP_SUFFIXES`，
  就是 `mise run clean` 会留下的那些）。其余的一律进临时目录。判的形状：模块级常量里那棵构建树
  （`ROOT` / `REPO_ROOT` 那些由 `__file__` 算出来的锚点 + 一个字面量 `build`），以及直接拼在
  锚点后面的 `build`；取它后面那一个字面量当落点名。**假仓库**（`repo` 是形参、不是模块级锚点）
  因此不进这条 —— 那些模块写的是夹具自己的 `build/`。
* **[C] 名单不许腐烂**：`EXEMPTIONS`（这些文件里有一处是**别的仓库**的临时目录）与
  `BUILD_TREE_PROBES`（这几棵树是**真构建树**，不是零散临时文件）都得**双向**判：文件不在、或者里面
  已经没有它点名的那处东西 ⇒ 红。

## 两条腿都在

* **真树**：本仓当前这棵树必须干净 —— 干净不许是空话，所以那条用例要自报扫了多少模块、那个根叫什么、
  认了哪几条名单（.scratch/verify-suite 票 03 的教训：只判副本的守卫会让真树的裁决没人跑）。
* **副本上的逐条故障**：每一条规则都真的能红（先红 → 修好 → 转绿），红的时候点名 文件:行 或那条名单。
  副本只装 `COPY_FILES` 那几份 —— 它只是故障的载体，装上 230 份就是白付二十多秒。

为什么要有这一条：一处自己拼的 `build/test-tmp` 就是第二份实现 —— `tests/run_all_lock.py` 的整跑锁
（同一 checkout 只允许一份整跑）认的是同一个根，两份迟早会让锁守着一个没人用的目录；而**没进临时目录**
的落点更直接：它们就落在 `ls build/` 里，一次实测攒下 100 多个零散文件与目录（`mise run clean` 的扫描结果）。
"""
import ast
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import unittest
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402 —— 那个根的唯一实现（本模块要说的就是"别处不许再写一份"）

ROOT = os.path.dirname(HERE)


SCAN_DIRS = ("tests", "tools", "mise-tasks", "benchmarks")

#: 文档字符串的家：只有它们的第一个字符串语句算散文（别的块里那一句是死代码，照判）。
DOCSTRING_HOLDERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)

#: 那个根的**唯一实现**（它自己当然要写这个根；这也是规则 [A] 的"一处"）。
IMPLEMENTATION = os.path.join("tests", "tmp_root.py")

#: 构建树根那一层允许的名字来自这里（唯一一份：`mise run clean` 的表）。
CLEAN_TABLES = os.path.join("mise-tasks", "clean.py")

#: 允许在构建树根那一层留着的东西（`mise run clean` 的表之外，唯一另算的一条）：
#: 这一次冷构建的探针**就是一棵真构建树**（`MMDM_BUILD_DIR` 指到它），构建树按约定住在构建目录根
#: 那一层 —— `build/portable-build` 同理；它不是零散临时文件，而且那条用例自己 `addClassCleanup`
#: 就把它删掉。
BUILD_TREE_PROBES = {"link-probe": "tests/test_86_deterministic_relink.py"}

#: [C]：这些文件里会冒出那个根的名字，因为写的是**假仓库**（夹具里那棵树）的临时目录。
#: 键 = 仓库相对路径，值 = 为什么这一条非留不可（一处对应一处，烂了就红）。
EXEMPTIONS = {
    "tests/test_run_all_lock.py":
        "整跑锁的锁文件路径是**期望值**本身（票面说的就是 <repo>/build/test-tmp/run-all.lock），而且它"
        "写成相对路径按**假仓库**解析（harness.make_repo 造的那棵树）；同一文件里两个夹具模块"
        "（HOLDER_MODULE / NESTING_MODULE，写进假仓库的 tests/ 里）也按那个仓库拼自己的临时目录。"
        "这些都不是本 checkout 的那一份。",
    "tests/test_tools_mise_clean.py":
        "`build/...` 那几条是**假仓库**的现场清单（夹具照它造一棵树，好让 mise run clean 判白名单），"
        "包括 `build/test-tmp/t03/out.txt` 这条要被删掉的现场垃圾；判据读的是那棵树，不是这一个。",
}

RELATIVE_PATH_RE = r"^%s[\\/][^\s]*$"
#: 一个**整条**路径字面量（没有空白）：散文里的路径（报告行、理由行）不算 —— 那种句子里总有空白。
WHOLE_LITERAL_RE = r"^%S+$"


def load_under_test(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def constant_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def is_join(node):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "join" and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "path")


def is_build_root_value(value, anchors, build_roots, build_name):
    """这个表达式的**最外层**是不是「锚点 + "build"」那一下 —— 只有那一下才是构建树根。

    看最外层是为了不把**落点**误当成树根："join(TEMP or join(ROOT, \"build\"), \"mmdm-mise-build\")"
    的最外层落在 mmdm-mise-build 上，它不是树根；"join(ROOT, \"build\", \"t23\")" 同理（那个名字由规则
    [B] 点名，别再当成第二棵树根）。
    """
    candidates = [value] + list(getattr(value, "values", []))
    for node in candidates:
        if not is_join(node) or len(node.args) != 2:
            continue
        if constant_str(node.args[1]) != build_name:
            continue
        first = node.args[0]
        if isinstance(first, ast.Name) and first.id in anchors | build_roots:
            return True
        if "__file__" in {item.id for item in ast.walk(first) if isinstance(item, ast.Name)}:
            return True
    return False


def anchors_and_build_roots(tree, build_name, root_name):
    """模块级常量里：哪些是"由 __file__ 算出来的锚点"，哪些是"构建树"（锚点 + 最后一下是 "build"）。

    锚点要**传递**地看：本仓最常见的写法是 "HERE = ...__file__..." 之后 "ROOT = os.path.dirname(HERE)"，
    只认直接写 __file__ 的那种会漏掉一半的模块。
    """
    assignments = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            assignments.append((node.targets[0].id, node.value))
    #   每个赋值里的名字先取一次：不动点要来回几遍，每遍重走一遍大字典（run_all_collect 里那种）就慢了。
    entries = []
    for name, value in assignments:
        names = {item.id for item in ast.walk(value) if isinstance(item, ast.Name)}
        entries.append((name, value, names))
    anchors, build_roots = set(), set()
    for _pass in range(len(entries) + 2):
        grew = False
        for name, value, names in entries:
            if name in anchors or name in build_roots:
                continue
            if "__file__" not in names and not (names & anchors):
                continue
            if is_build_root_value(value, anchors, build_roots, build_name):
                build_roots.add(name)
            else:
                anchors.add(name)
            grew = True
        if not grew:
            break
    return anchors, build_roots


def allowed_at_build_root(segment, keep):
    """这个名字可以落在构建树根那一层吗（产物 / clean 的白名单 / 那几棵真构建树）。"""
    keep_dirs, keep_files, keep_suffixes, spares = keep
    if segment in keep_dirs or segment in keep_files or segment in spares:
        return True
    lowered = segment.lower()
    return any(lowered.endswith(suffix) for suffix in keep_suffixes)


def module_offenders(path, root_name, build_name, keep):
    """这个模块里的 [A] / [B] 落点 -> [(规则, 行号, 判词)]。

    整棵树只走一遍（这份判据在 200 多个模块上跑，走五遍就是几倍的墙钟）：这一遍里同时收
    文档字符串、字符串常量与 join 调用，判词在那之后再算。
    """
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    try:
        with warnings.catch_warnings():      # 别的文件里一个 \. 转义不该混进本判据的输出
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(text)
    except SyntaxError as exc:
        return [("A", exc.lineno or 1, "cannot be parsed: %s" % exc)]
    anchors, build_roots = anchors_and_build_roots(tree, build_name, root_name)
    relative_path = re.compile(RELATIVE_PATH_RE % re.escape(build_name))
    whole_literal = re.compile(WHOLE_LITERAL_RE)
    root_segment = re.compile(r"(?:^|/)%s(?:/|$)" % re.escape(root_name))

    docs, constants, joins = set(), [], []
    for node in ast.walk(tree):
        if isinstance(node, DOCSTRING_HOLDERS):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                docs.add(id(body[0].value))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            constants.append(node)
        elif is_join(node):
            joins.append(node)
    join_arguments = {id(argument) for node in joins for argument in node.args
                      if isinstance(argument, ast.Constant)}

    found = []
    for node in constants:
        if id(node) in docs:
            continue
        value = node.value
        if (id(node) in join_arguments or whole_literal.match(value)) \
                and root_segment.search(value.replace("\\", "/")):
            found.append(("A", node.lineno, "spells the test temp root itself: %r" % value))
        elif relative_path.match(value):
            segment = value.replace("\\", "/").split("/", 1)[1].split("/", 1)[0]
            if not allowed_at_build_root(segment, keep):
                found.append(("B", node.lineno, "lands %r at the root of the build tree" % value))

    for node in joins:
        args = node.args
        for index, argument in enumerate(args):
            landing = None
            if isinstance(argument, ast.Name) and argument.id in build_roots:
                landing = constant_str(args[index + 1]) if index + 1 < len(args) else None
            elif (constant_str(argument) == build_name and index >= 1
                  and isinstance(args[index - 1], ast.Name)
                  and args[index - 1].id in anchors | build_roots):
                landing = constant_str(args[index + 1]) if index + 1 < len(args) else None
            if landing is None:
                continue
            segment = landing.replace("\\", "/").split("/", 1)[0]
            if not allowed_at_build_root(segment, keep):
                found.append(("B", node.lineno,
                              "lands %r at the root of the build tree (it is neither a build product nor on"
                              " the mise run clean whitelist): move it under tests/tmp_root.py" % landing))
    found.sort(key=lambda item: (item[1], item[0]))
    return found


#: 一个**没被登记过**的名字，落在构建树根上就成了零散文件（历史上真出现过 100 多个）。
SCATTERED_NAME = "t99a_stray_scratch"
#: 被点着的那条用例（它有模块级 ROOT，注入的那一行才成立）。
VICTIM_MODULE = "tests/test_09_oracle.py"
#: 副本只装这几份：一处实现 + 两条豁免点名的文件 + 那棵真构建树 + 被注入的那条用例。
#: **全量的裁决在真树那条用例里**（它判的就是本仓这一棵）；副本只是故障的载体。
COPY_FILES = (
    "tests/tmp_root.py",
    "mise-tasks/clean.py",
    "tools/dsh_root.py",
    VICTIM_MODULE,
    "tests/test_run_all_lock.py",
    "tests/test_tools_mise_clean.py",
    "tests/test_86_deterministic_relink.py",
)


def tables(root):
    """那棵树里的实现与两张表（判决与证据读的是同一份：一处实现、那个根的名字、构建树根上允许的名字）。"""
    root = os.path.abspath(root)
    tmp_root_module = load_under_test(os.path.join(root, IMPLEMENTATION), "mmdm_tmp_root_under_test")
    clean = load_under_test(os.path.join(root, CLEAN_TABLES), "mmdm_clean_tables_under_test")
    root_name = os.path.basename(tmp_root_module.TEST_TMP)
    spare_names = {os.path.basename(clean.DEFAULT_PACK_DIR)} | set(BUILD_TREE_PROBES)
    keep = (clean.BUILD_KEEP_DIRS, clean.BUILD_KEEP_FILES, clean.BUILD_KEEP_SUFFIXES, spare_names)
    return root_name, clean.BUILD_DIRNAME, keep


def surface_files():
    """那三棵树里的全部 .py（真树那条用例要用它的条数当前提：面扫小了要说出来）。"""
    found = []
    for directory in SCAN_DIRS:
        for base, _dirs, names in os.walk(os.path.join(ROOT, directory)):
            for name in sorted(names):
                if name.endswith(".py"):
                    found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
    return sorted(found)


def verdict(offenders):
    """判决的原文（红了就把它整段贴出来：规则 + 判词）。"""
    return ["[%s] %s" % (rule, why) for rule, _line, why in offenders]


def scan(root):
    """走一遍那棵树 -> (offenders, 扫过的模块)。

    offenders = [(规则, 行号, 判词)]：[A] / [B] 是落点违规，[C] 是那张名单烂了。
    """
    root = os.path.abspath(root)
    root_name, build_name, keep = tables(root)
    offenders, scanned = [], []
    for directory in SCAN_DIRS:
        for base, _dirs, names in os.walk(os.path.join(root, directory)):
            for name in sorted(names):
                if not name.endswith(".py"):
                    continue
                rel = os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/")
                if rel == IMPLEMENTATION.replace(os.sep, "/"):
                    continue
                scanned.append(rel)
                found = module_offenders(os.path.join(base, name), root_name, build_name, keep)
                if rel in EXEMPTIONS:
                    if not found:
                        offenders.append(("C", 0, "%s: this exemption is stale (nothing in it names a test"
                                                 " temp root any more)" % rel))
                    continue
                for rule, line, why in found:
                    offenders.append((rule, line, "%s:%d: %s" % (rel, line, why)))
    for rel in sorted(EXEMPTIONS):
        if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep))):
            offenders.append(("C", 0, "%s: this exemption points at a file that is not in the tree" % rel))
    #   另外那一条名单也要双向判：它点的那棵树里的那个名字，今天还在不在。
    for name, module in sorted(BUILD_TREE_PROBES.items()):
        path = os.path.join(root, module.replace("/", os.sep))
        if not os.path.isfile(path):
            offenders.append(("C", 0, "%s: this build tree probe points at a file that is not in the tree"
                                     % module))
            continue
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            body = handle.read()
        if name not in body:
            offenders.append(("C", 0, "%s: this build tree probe is stale (the module no longer names %r)"
                                     % (module, name)))
    return offenders, scanned



class ScratchFilesHaveOneRootTest(unittest.TestCase):
    """正控（真树与副本都干净 + 证据面）+ 反证（每一条规则都真的能红并点名）。"""

    @classmethod
    def setUpClass(cls):
        #   副本只造一次：它只是**故障的载体**（真树的裁决在真树那条用例里），每个反证用完自己还原。
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = os.path.join(cls._tmp.name, "copy")
        cls.root_name = os.path.basename(tmp_root.TEST_TMP)
        for rel in COPY_FILES:
            cls._copy(rel)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def _path(cls, rel):
        return os.path.join(cls.root, rel.replace("/", os.sep))

    @classmethod
    def _copy(cls, rel):
        dst = cls._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    @classmethod
    def _read(cls, rel):
        with open(cls._path(rel), "r", encoding="utf-8") as handle:
            return handle.read()

    @classmethod
    def _write(cls, rel, text):
        with open(cls._path(rel), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def _patch(self, rel, text):
        """改副本里的一份文件，用例结束时还原（故障不许漏给下一条用例）。"""
        self.addCleanup(self._write, rel, self._read(rel))
        self._write(rel, text)

    def _remove(self, rel):
        self.addCleanup(self._copy, rel)
        os.remove(self._path(rel))

    def _append(self, rel, line):
        self._patch(rel, self._read(rel).rstrip("\n") + "\n" + line + "\n")

    def _copy_offenders(self):
        offenders, scanned = scan(self.root)
        self.assertTrue(scanned, "the copy was not scanned at all")
        return offenders

    # ---------------------------------- 证据 + 正控 ----------------------------------

    def test_the_tables_are_the_ones_the_tree_has(self):
        """证据面：一处实现、那个根叫什么、构建树根上允许哪些名字、认了哪几条名单（都要真的非空）。"""
        root_name, build_name, keep = tables(ROOT)
        keep_dirs, keep_files, keep_suffixes, spares = keep
        print("[TMP-ROOT] the one implementation: %s -> %s" % (IMPLEMENTATION, tmp_root.TEST_TMP))
        print("[TMP-ROOT] the root's name: %r; scanned: %s" % (root_name, ", ".join(SCAN_DIRS)))
        print("[TMP-ROOT] allowed at the root of %s/: dirs=%s files=%s suffixes=%s also=%s"
              % (build_name, ", ".join(sorted(keep_dirs)), ", ".join(sorted(keep_files)),
                 ", ".join(sorted(keep_suffixes)), ", ".join(sorted(spares))))
        for rel, why in sorted(EXEMPTIONS.items()):
            print("[TMP-ROOT] exemption %s -- %s" % (rel, " ".join(why.split())))
        for name, module in sorted(BUILD_TREE_PROBES.items()):
            print("[TMP-ROOT] a build tree of its own: %r (%s)" % (name, module))
        self.assertEqual(root_name, "test-tmp", "the shared root moved: %s" % tmp_root.TEST_TMP)
        self.assertEqual(build_name, "build", "the build directory's name changed")
        self.assertTrue(keep_dirs and keep_files and keep_suffixes and spares,
                        "the allow list came back empty: the clean tables were not read")

    def test_the_tree_that_is_in_the_repository_is_clean(self):
        """真树必须干净：这是**裁决**那一半（不是只判一份副本）。"""
        offenders, scanned = scan(ROOT)
        self.assertEqual([], verdict(offenders), "the repository tree is not clean")
        judged = [rel for rel in surface_files() if rel != IMPLEMENTATION.replace(os.sep, "/")]
        self.assertEqual(len(scanned), len(judged),
                         "the scan surface is not the whole tests/+tools/+mise-tasks/ surface (minus the"
                         " one implementation itself): %d vs %d" % (len(scanned), len(judged)))

    def test_the_clean_copy_is_clean(self):
        """副本照本仓当前的样子复制（只装 COPY_FILES 那几份）：它干净，下面的红才说明是注入造成的。"""
        offenders, scanned = scan(self.root)
        self.assertEqual([], verdict(offenders), "a clean copy is not clean (premise violated)")
        self.assertEqual(len(scanned), len(COPY_FILES) - 1)

    # ---------------------------------- 反证 [A] ----------------------------------

    def test_a_module_that_spells_the_temp_root_again_is_red_and_names_file_and_line(self):
        self._append(VICTIM_MODULE,
                     'SECOND_TMP = os.path.join(ROOT, "build", "%s", "t09")' % self.root_name)
        offenders = self._copy_offenders()
        self.assertTrue(any(why.startswith(VICTIM_MODULE + ":") and rule == "A"
                            for rule, _line, why in offenders),
                        "if red, it has to name file:line under [A]:\n" + "\n".join(verdict(offenders)))

    # ---------------------------------- 反证 [B] ----------------------------------

    def test_a_scratch_landing_at_the_build_tree_root_is_red_and_names_the_name(self):
        _root_name, build_name, _keep = tables(self.root)
        self._append(VICTIM_MODULE, 'STRAY = os.path.join(ROOT, "%s", "%s")' % (build_name, SCATTERED_NAME))
        offenders = self._copy_offenders()
        self.assertTrue(any(rule == "B" and why.startswith(VICTIM_MODULE + ":") and SCATTERED_NAME in why
                            for rule, _line, why in offenders),
                        "if red, it has to name file:line and the stray name:\n" + "\n".join(verdict(offenders)))

    # ---------------------------------- 反证 [C] ----------------------------------

    def test_an_exemption_whose_file_is_gone_is_red(self):
        victim = sorted(EXEMPTIONS)[0]
        self._remove(victim)
        offenders = self._copy_offenders()
        self.assertTrue(any(rule == "C" and why.startswith("%s: this exemption points at a file" % victim)
                            for rule, _line, why in offenders),
                        "a missing exemption file has to be named:\n" + "\n".join(verdict(offenders)))

    def test_an_exemption_that_is_no_longer_needed_is_red(self):
        victim = sorted(EXEMPTIONS)[0]
        mutated = self._read(victim).replace(self.root_name, self.root_name + "-gone")
        self.assertNotEqual(self._read(victim), mutated, "the exemption's file does not name the root at all")
        self._patch(victim, mutated)
        offenders = self._copy_offenders()
        self.assertTrue(any(rule == "C" and why.startswith("%s: this exemption is stale" % victim)
                            for rule, _line, why in offenders),
                        "a stale exemption has to be named:\n" + "\n".join(verdict(offenders)))

    def test_a_build_tree_probe_that_is_no_longer_there_is_red(self):
        victim = sorted(BUILD_TREE_PROBES.values())[0]
        name = [key for key, value in BUILD_TREE_PROBES.items() if value == victim][0]
        self._patch(victim, self._read(victim).replace(name, name.replace("-", "_")))
        offenders = self._copy_offenders()
        self.assertTrue(any(rule == "C" and why.startswith("%s: this build tree probe is stale" % victim)
                            for rule, _line, why in offenders),
                        "a stale build tree probe has to be named:\n" + "\n".join(verdict(offenders)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
