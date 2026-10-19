#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the test tree's temp root (build/test-tmp) has exactly one implementation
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

import tmp_root  # noqa: E402

ROOT = os.path.dirname(HERE)


SCAN_DIRS = ("tests", "tools", "mise-tasks", "benchmarks")

DOCSTRING_HOLDERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)

IMPLEMENTATION = os.path.join("tests", "tmp_root.py")

CLEAN_TABLES = os.path.join("mise-tasks", "clean.py")

BUILD_TREE_PROBES = {"link-probe": "tests/test_86_deterministic_relink.py"}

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
    assignments = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            assignments.append((node.targets[0].id, node.value))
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
    keep_dirs, keep_files, keep_suffixes, spares = keep
    if segment in keep_dirs or segment in keep_files or segment in spares:
        return True
    lowered = segment.lower()
    return any(lowered.endswith(suffix) for suffix in keep_suffixes)


def module_offenders(path, root_name, build_name, keep):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    try:
        with warnings.catch_warnings():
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


SCATTERED_NAME = "t99a_stray_scratch"
VICTIM_MODULE = "tests/test_09_oracle.py"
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
    root = os.path.abspath(root)
    tmp_root_module = load_under_test(os.path.join(root, IMPLEMENTATION), "mmdm_tmp_root_under_test")
    clean = load_under_test(os.path.join(root, CLEAN_TABLES), "mmdm_clean_tables_under_test")
    root_name = os.path.basename(tmp_root_module.TEST_TMP)
    spare_names = {os.path.basename(clean.DEFAULT_PACK_DIR)} | set(BUILD_TREE_PROBES)
    keep = (clean.BUILD_KEEP_DIRS, clean.BUILD_KEEP_FILES, clean.BUILD_KEEP_SUFFIXES, spare_names)
    return root_name, clean.BUILD_DIRNAME, keep


def surface_files():
    found = []
    for directory in SCAN_DIRS:
        for base, _dirs, names in os.walk(os.path.join(ROOT, directory)):
            for name in sorted(names):
                if name.endswith(".py"):
                    found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
    return sorted(found)


def verdict(offenders):
    return ["[%s] %s" % (rule, why) for rule, _line, why in offenders]


def scan(root):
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

    @classmethod
    def setUpClass(cls):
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


    def test_the_tables_are_the_ones_the_tree_has(self):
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
        offenders, scanned = scan(ROOT)
        self.assertEqual([], verdict(offenders), "the repository tree is not clean")
        judged = [rel for rel in surface_files() if rel != IMPLEMENTATION.replace(os.sep, "/")]
        self.assertEqual(len(scanned), len(judged),
                         "the scan surface is not the whole tests/+tools/+mise-tasks/ surface (minus the"
                         " one implementation itself): %d vs %d" % (len(scanned), len(judged)))

    def test_the_clean_copy_is_clean(self):
        offenders, scanned = scan(self.root)
        self.assertEqual([], verdict(offenders), "a clean copy is not clean (premise violated)")
        self.assertEqual(len(scanned), len(COPY_FILES) - 1)


    def test_a_module_that_spells_the_temp_root_again_is_red_and_names_file_and_line(self):
        self._append(VICTIM_MODULE,
                     'SECOND_TMP = os.path.join(ROOT, "build", "%s", "t09")' % self.root_name)
        offenders = self._copy_offenders()
        self.assertTrue(any(why.startswith(VICTIM_MODULE + ":") and rule == "A"
                            for rule, _line, why in offenders),
                        "if red, it has to name file:line under [A]:\n" + "\n".join(verdict(offenders)))


    def test_a_scratch_landing_at_the_build_tree_root_is_red_and_names_the_name(self):
        _root_name, build_name, _keep = tables(self.root)
        self._append(VICTIM_MODULE, 'STRAY = os.path.join(ROOT, "%s", "%s")' % (build_name, SCATTERED_NAME))
        offenders = self._copy_offenders()
        self.assertTrue(any(rule == "B" and why.startswith(VICTIM_MODULE + ":") and SCATTERED_NAME in why
                            for rule, _line, why in offenders),
                        "if red, it has to name file:line and the stray name:\n" + "\n".join(verdict(offenders)))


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
