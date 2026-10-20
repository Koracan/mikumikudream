#!/usr/bin/env python3
# SELF-TEST-MODULE: scripts/githooks/pre-commit -- the commits the hook never formatted
"""已提交的 src/ 树是不是格式化的。

判的是 HEAD 里那批字节，不是工作树：钩子管正常路径，这条判据管绕过钩子的路径（--no-verify、
机器提交、别人搬进来的合并内容）。所以「我刚改了文件、还没提交、钩子还没跑」不该让它红——
那是唯一不算缺陷的那种情形，而一条结论取决于「你什么时候跑的」判据，与一条读负载的判据是同
一类缺陷（ADR-0043）。绿的那一跑说出它看了多少个文件；短了（HEAD 里没有 src/ 的 C/C++ 源、git
读不动）就点名红，不借绿。
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

WORK = tmp_root.tmp_dir("test_159_the_source_tree_is_formatted")
THROWAWAY = tmp_root.outside_tmp_dir("mmdm-format-guard")
SOURCE_SUFFIXES = (".c", ".cpp", ".h", ".hpp")
CONFIG_NAME = ".clang-format"
PIN_SECTION = "tools"
PIN_KEY = "clang-format"
# PATH 上的 clang-format 在 mise 下是一个 .EXE 垫片，它转手调 .cmd，于是命令行落进 cmd.exe 的 8191 个
# 字符。按这个预算切批：路径数不再是判据的成本，进程数才是。
COMMAND_LINE_BUDGET = 6000
SURFACE_FLOOR = 200
VIOLATION = re.compile(r"^(?P<path>.+?):(?P<line>[0-9]+):(?P<column>[0-9]+): (?:warning|error): (?P<text>.+)$")

FORMATTED = "int plain(void) { return 2; }\n"
UNFORMATTED = "int plain(void) {\n    return 2;\n}\n"


class Report(object):
    """一条判词：problems 空即绿；summary 说这一趟到底看了多少个文件。"""

    def __init__(self, problems=(), summary="", files=0):
        self.problems = list(problems)
        self.summary = summary
        self.files = files

    @property
    def ok(self):
        return not self.problems

    def text(self):
        return "\n".join(self.problems) if self.problems else self.summary


def decode(blob):
    return (blob or b"").decode("utf-8", "replace")


def one_line(text, lines=3):
    kept = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return " | ".join(kept[-lines:])


def git_env():
    env = dict(os.environ)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
        env.pop(key, None)
    # 一次性仓库不许往上发现别的仓库：那条「git 读不动就红」的用例要的是真的没有仓库，不是这台机器的布局。
    env["GIT_CEILING_DIRECTORIES"] = THROWAWAY
    return env


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=repo, env=git_env(), capture_output=True)


def pinned_version(repo):
    """版本那一格读的是资产（mise.toml 的 [tools]），不读被测工具自己说的话。"""
    path = os.path.join(repo, "mise.toml")
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError as error:
        return None, "cannot read the tool table %s: %s" % (path, error)
    section = ""
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section != PIN_SECTION or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() == PIN_KEY:
            return value.strip().strip('"').strip("'"), None
    return None, "%s pins no %s under [%s], so there is no version to judge against" % (path, PIN_KEY, PIN_SECTION)


def tool_on_path(env):
    return shutil.which("clang-format", path=env.get("PATH", ""))


def tool_version(tool, env):
    proc = subprocess.run([tool, "--version"], env=env, capture_output=True)
    text = decode(proc.stdout) + decode(proc.stderr)
    if proc.returncode != 0:
        return None, "clang-format --version exited %d: %s" % (proc.returncode, one_line(text))
    marker = "version "
    if marker not in text:
        return None, "clang-format --version said nothing that reads as a version: %r" % one_line(text)
    return text.split(marker, 1)[1].split()[0], None


def committed_sources(repo):
    proc = git(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", "src")
    if proc.returncode != 0:
        return None, "git ls-tree HEAD -- src exited %d, so this tree was not read: %s" % (
            proc.returncode, one_line(decode(proc.stdout) + decode(proc.stderr)))
    entries = [name for name in decode(proc.stdout).split("\0") if name]
    names = [name for name in entries if name.endswith(SOURCE_SUFFIXES)]
    if not names:
        return None, ("HEAD holds no C/C++ source under src/ (%d entries came back), so a green here would be a"
                      " short reading and not a formatted tree" % len(entries))
    return names, None


def head_blobs(repo, names):
    proc = subprocess.Popen(["git", "cat-file", "--batch"], cwd=repo, env=git_env(),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = proc.communicate("".join("HEAD:%s\n" % name for name in names).encode("utf-8"))
    if proc.returncode != 0:
        return None, "git cat-file --batch exited %d: %s" % (proc.returncode, one_line(decode(err)))
    blobs = {}
    at = 0
    for name in names:
        end = out.find(b"\n", at)
        if end < 0:
            return None, "git cat-file --batch stopped short at %s (%d bytes came back)" % (name, len(out))
        header = out[at:end].split()
        if len(header) < 3 or header[1] != b"blob":
            return None, "HEAD:%s is not a blob in this commit: %s" % (name, decode(out[at:end]))
        size = int(header[2])
        start = end + 1
        blobs[name] = out[start:start + size]
        if len(blobs[name]) != size:
            return None, "HEAD:%s came back short (%d of %d bytes)" % (name, len(blobs[name]), size)
        at = start + size + 1
    return blobs, None


def materialize(root, blobs):
    """把 HEAD 的 blob 原样写到仓外那份拷贝上，再读回来比一遍。

    比这一遍是因为格式化器只认路径：判据要么把字节交给某个文件，要么不判。这一比就把那条通道钉住
    了——写出去的若是被归一化过的字节，红里会说是拷贝不是 blob，而不是把它栽给那棵树。
    """
    shutil.rmtree(root, ignore_errors=True)
    for name in sorted(blobs):
        path = os.path.join(root, name.replace("/", os.sep))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(blobs[name])
    problems = []
    for name in sorted(blobs):
        path = os.path.join(root, name.replace("/", os.sep))
        with open(path, "rb") as handle:
            back = handle.read()
        if back != blobs[name]:
            problems.append("%s: the copy handed to clang-format is not the blob HEAD holds (%d bytes on disk,"
                            " %d in the commit)" % (name, len(back), len(blobs[name])))
    return problems


def chunks(names, budget=COMMAND_LINE_BUDGET):
    part, size = [], 0
    for name in names:
        if part and size + len(name) + 1 > budget:
            yield part
            part, size = [], 0
        part.append(name)
        size += len(name) + 1
    if part:
        yield part


def head_name(repo):
    proc = git(repo, "rev-parse", "--short", "HEAD")
    return decode(proc.stdout).strip() if proc.returncode == 0 else "HEAD"


def judge(repo, work, env=None):
    """判一份已提交的树。repo 是树，work 是放 HEAD 那份拷贝的空目录。"""
    env = dict(os.environ) if env is None else env
    pin, problem = pinned_version(repo)
    if problem is not None:
        return Report([problem])
    tool = tool_on_path(env)
    if tool is None:
        return Report(["clang-format is not on PATH, so this tree was not judged at all (the hook takes the same"
                       " tool off PATH, and mise.toml pins %s)" % pin])
    found, problem = tool_version(tool, env)
    if problem is not None:
        return Report([problem])
    if found != pin:
        return Report(["clang-format on PATH reports version %s but mise.toml [tools] pins %s: this is not the"
                       " tool that formats the commits, so nothing was judged (%s)" % (found, pin, tool)])
    names, problem = committed_sources(repo)
    if problem is not None:
        return Report([problem])
    blobs, problem = head_blobs(repo, names)
    if problem is not None:
        return Report([problem])
    problems = materialize(work, blobs)
    if problems:
        return Report(problems)
    style = "--style=file:" + os.path.join(repo, CONFIG_NAME)
    violations, unread, processes = {}, [], 0
    for part in chunks(names):
        processes += 1
        proc = subprocess.run([tool, "--dry-run", "--Werror", style] + part, cwd=work, env=env, capture_output=True)
        # 判词只读 stderr：每一条格式化诊断都在那一侧，而 stdout 上是垫片自己的话（这台机器上是它那一行
        # chcp）。把 stdout 算进判词，绿就会被包装器的一句话翻成红。
        lines = [line.strip() for line in decode(proc.stderr).splitlines() if line.strip()]
        current, record, named_here = None, False, 0
        for line in lines:
            match = VIOLATION.match(line)
            if match is not None:
                current = match.group("path").replace("\\", "/")
                record = current not in violations
                if record:
                    violations[current] = [line]
                    named_here += 1
                continue
            if current is None:
                unread.append(line)
            elif record:
                violations[current].append(line)
        if not lines and proc.returncode != 0:
            unread.append("clang-format exited %d over %d committed paths and said nothing on stderr (%r)"
                          % (proc.returncode, len(part), one_line(decode(proc.stdout))))
        if named_here and proc.returncode == 0:
            unread.append("clang-format named %d committed path(s) as unformatted and still exited 0, so that"
                          " answer is not a verdict" % named_here)
    if unread:
        return Report(["clang-format could not judge the committed tree, so nothing here is a formatting verdict"
                       " (%d paths, %s):" % (len(names), tool)] + unread[:10])
    head = head_name(repo)
    if violations:
        named = [line for path in sorted(violations) for line in violations[path]]
        return Report(["%d of %d committed C/C++ files under src/ in HEAD %s would be reformatted: a commit that"
                       " bypassed the pre-commit hook carried them in" % (len(violations), len(names), head)] + named)
    return Report(summary=("%d of %d committed C/C++ files under src/ in HEAD %s are formatted: clang-format %s"
                           " --dry-run --Werror --style=file:%s said nothing over %d process(es)"
                           % (len(names), len(names), head, found, CONFIG_NAME, processes)),
                  files=len(names))


def write_text(repo, rel, text):
    path = os.path.join(repo, rel.replace("/", os.sep))
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def read_text(repo, rel):
    with open(os.path.join(repo, rel.replace("/", os.sep)), encoding="utf-8") as handle:
        return handle.read()


def bare_repo(name):
    repo = os.path.join(THROWAWAY, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(repo)
    shutil.copyfile(os.path.join(ROOT, "mise.toml"), os.path.join(repo, "mise.toml"))
    shutil.copyfile(os.path.join(ROOT, CONFIG_NAME), os.path.join(repo, CONFIG_NAME))
    return repo


def throwaway_repo(name):
    repo = bare_repo(name)
    os.makedirs(os.path.join(repo, "src"))
    git(repo, "init", "-q", ".")
    for key, value in (("user.email", "format@example.invalid"), ("user.name", "format demo"),
                       ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        git(repo, "config", key, value)
    # 行尾规则钉在树里：没有它，Windows 上的 autocrlf 会把提交进去的字节换成 CRLF，而这个判据数的是
    # blob 的字节，红的原因就成了机器的设置而不是那棵树。
    write_text(repo, ".gitattributes", "* text eol=lf\n")
    write_text(repo, "src/plain.cpp", FORMATTED)
    git(repo, "add", "--", ".gitattributes", CONFIG_NAME, "mise.toml", "src/plain.cpp")
    proc = git(repo, "commit", "-q", "-m", "base: the tree as the hook leaves it")
    assert proc.returncode == 0, "the base commit of the throwaway repo did not happen:\n%s" % one_line(
        decode(proc.stdout) + decode(proc.stderr), 10)
    return repo


def work_of(repo):
    """HEAD 那份拷贝落在这棵树里面：PATH 上的 clang-format 是 mise 的垫片，它按 cwd 找配置，落在树外就
    只剩一句「没有激活的工具」。"""
    return os.path.join(repo, "committed-copy")


def fixture_env(repo):
    env = dict(os.environ)
    env["MISE_TRUSTED_CONFIG_PATHS"] = repo
    env["MISE_TASK_OUTPUT"] = "interleave"
    return env


def judge_fixture(repo):
    return judge(repo, work_of(repo), env=fixture_env(repo))


def working_copy_reds(repo, rel):
    """那份没提交的改动在同一个格式化器眼里到底算不算违例（这条用例的正控）。"""
    tool = tool_on_path(fixture_env(repo))
    proc = subprocess.run([tool, "--dry-run", "--Werror", "--style=file:" + os.path.join(repo, CONFIG_NAME), rel],
                          cwd=repo, env=fixture_env(repo), capture_output=True)
    return proc.returncode, one_line(decode(proc.stdout) + decode(proc.stderr))


def write_stub(folder, reported):
    """一个只回答 --version 的 clang-format：这条臂判的是版本那一句，不是格式。"""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    if os.name == "nt":
        path = os.path.join(folder, "clang-format.cmd")
        with open(path, "w", encoding="ascii", newline="") as handle:
            handle.write("@echo off\r\necho %s\r\nexit /b 0\r\n" % reported)
    else:
        path = os.path.join(folder, "clang-format")
        with open(path, "w", encoding="ascii", newline="\n") as handle:
            handle.write("#!/bin/sh\necho '%s'\nexit 0\n" % reported)
        os.chmod(path, 0o755)
    return folder


class TheCommittedTreeOfThisRepositoryTest(unittest.TestCase):

    def test_the_committed_src_tree_is_formatted_and_reports_its_surface(self):
        report = judge(ROOT, WORK)
        print("[T159] %s" % report.text())
        self.assertEqual(report.problems, [], "the committed src/ tree is not formatted:\n%s" % report.text())
        self.assertGreaterEqual(report.files, SURFACE_FLOOR,
                                "the guard judged %d files, under the floor of %d: that is a short reading of the"
                                " tree, not a formatted one" % (report.files, SURFACE_FLOOR))
        pin, problem = pinned_version(ROOT)
        self.assertIsNone(problem, problem)
        self.assertIn("clang-format " + pin, report.summary,
                      "the green has to say which version judged it, and mise.toml pins %s:\n%s" % (pin, report.summary))


class AnUncommittedEditDoesNotTurnTheGuardRedTest(unittest.TestCase):

    def test_a_working_copy_edited_into_an_unformatted_state_stays_green(self):
        repo = throwaway_repo("uncommitted")
        write_text(repo, "src/plain.cpp", UNFORMATTED)
        self.assertEqual(read_text(repo, "src/plain.cpp"), UNFORMATTED,
                         "the working copy is formatted again, so this case shows nothing")
        red, said = working_copy_reds(repo, "src/plain.cpp")
        self.assertNotEqual(red, 0, "clang-format finds nothing wrong with the working copy, so it is not"
                            " unformatted and this case has no material")
        self.assertIn("src/plain.cpp:", said, "the working copy did not red as a formatting violation of"
                      " src/plain.cpp, so this case would be reading something else: %s" % said)
        report = judge_fixture(repo)
        self.assertEqual(report.problems, [],
                         "an uncommitted edit is not a defect of the committed tree, and the guard red on it:\n%s"
                         % report.text())
        self.assertIn("1 of 1", report.summary, "the guard has to say it judged the committed file:\n%s"
                      % report.summary)
        committed = decode(git(repo, "show", "HEAD:src/plain.cpp").stdout)
        self.assertEqual(committed, FORMATTED,
                         "the blob in HEAD moved, so this case no longer shows that the guard reads HEAD")
        self.assertEqual(read_text(repo, "src/plain.cpp"), UNFORMATTED,
                         "the working copy went back to the committed bytes, so there is no uncommitted edit left")


class TheCommitThatBypassedTheHookTest(unittest.TestCase):

    def test_a_no_verify_commit_of_an_unformatted_file_is_red_and_names_it(self):
        repo = throwaway_repo("bypassed")
        self.assertEqual(judge_fixture(repo).problems, [],
                         "the base commit is not green, so the red below would not be this case's doing")
        write_text(repo, "src/plain.cpp", UNFORMATTED)
        write_text(repo, "src/second.h", "int second(void);\n")
        git(repo, "add", "--", "src/plain.cpp", "src/second.h")
        proc = git(repo, "commit", "--no-verify", "-m", "unformatted: the hook was bypassed on purpose")
        self.assertEqual(proc.returncode, 0, "the --no-verify commit did not happen:\n%s"
                         % one_line(decode(proc.stdout) + decode(proc.stderr), 10))
        report = judge_fixture(repo)
        print("[T159] %s" % report.text())
        self.assertIn("src/plain.cpp", report.text(),
                      "the red has to name the path the bypassed commit carried in:\n%s" % report.text())
        self.assertIn("1 of 2", report.text(),
                      "the red has to say how many of how many it found:\n%s" % report.text())
        self.assertNotIn("src/second.h:", report.text(),
                         "src/second.h is formatted, and the red named it anyway:\n%s" % report.text())


class AShortReadingIsANamedRedTest(unittest.TestCase):

    def test_a_head_with_no_src_sources_is_red_and_says_what_it_saw(self):
        repo = bare_repo("no-src")
        git(repo, "init", "-q", ".")
        git(repo, "config", "user.email", "format@example.invalid")
        git(repo, "config", "user.name", "format demo")
        proc = git(repo, "commit", "-q", "--allow-empty", "-m", "an empty tree")
        self.assertEqual(proc.returncode, 0, one_line(decode(proc.stdout) + decode(proc.stderr), 10))
        report = judge_fixture(repo)
        self.assertFalse(report.ok, "an empty src/ tree was judged green:\n%s" % report.text())
        self.assertIn("no C/C++ source under src/", report.text(), report.text())

    def test_a_tree_whose_git_fails_is_red_and_names_the_command(self):
        repo = bare_repo("not-a-repo")
        report = judge_fixture(repo)
        self.assertFalse(report.ok, "a directory that is not a git repository was judged green:\n%s" % report.text())
        self.assertIn("git ls-tree", report.text(), report.text())


class AFormatToolOfAnotherVersionTest(unittest.TestCase):

    def test_another_version_is_red_and_names_both_the_found_one_and_the_pin(self):
        folder = write_stub(os.path.join(THROWAWAY, "stub-version"), "clang-format version 99.0.0")
        env = dict(os.environ)
        env["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
        pin, problem = pinned_version(ROOT)
        self.assertIsNone(problem, problem)
        report = judge(ROOT, WORK, env=env)
        print("[T159] %s" % report.text())
        self.assertFalse(report.ok, "a clang-format of another version was accepted:\n%s" % report.text())
        self.assertIn("99.0.0", report.text(), "the red has to name the version it found:\n%s" % report.text())
        self.assertIn(pin, report.text(), "the red has to name the pinned version %s:\n%s" % (pin, report.text()))


def setUpModule():
    if shutil.which("clang-format") is None:
        raise AssertionError("clang-format is not on PATH, so there is no tool to judge the tree with:"
                             " run these cases through mise run test --tier self-test (mise.toml pins the tool)")


def tearDownModule():
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
