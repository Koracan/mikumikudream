#!/usr/bin/env python3
# SELF-TEST-MODULE: scripts/githooks/pre-commit -- the two source rules the hook carries (comments, CJK literals)
"""票 17：删了 2 条。「块注释里的票号也被拒」与「一行注释点名一份文档被拒且点名文件与行」是同一条规则的第二个样本；「把合并跳过那三行摘掉之后同一个合并被拒」是弄坏副本里那份钩子文本的反证（裁定 A：内部写法的反证删掉，红记在票 17 的注入表里）。重新立的条件：钩子把「这一次为什么让路」写成自己的读数（一句具名的自报），那时让路与不让路都能直接读。

这里判钩子的两条规则：注释卫生，与「src/ 下的字符串字面量不带 CJK，唯一例外是 src/mmd/names.h」。两条都是钩子 + mise run lint 一份实现（scripts/lint/source_hygiene.py），钩子只判这次提交的文件，所以假仓库里那条带着 CJK 的旧文件必须一路活到最后一个用例。"""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import tmp_root  # noqa: E402

TMP = tmp_root.outside_tmp_dir("mmdm-hook-comments")
HOOK = os.path.join(ROOT, "scripts", "githooks", "pre-commit")

POINTER = "// the tuning below follows docs/build/qt-gui.md § 3\n"


def write(repo, rel, text, newline="\n"):
    path = os.path.join(repo, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline=newline) as handle:
        handle.write(text)
    return path


def read(repo, rel):
    with open(os.path.join(repo, rel.replace("/", os.sep)), encoding="utf-8") as handle:
        return handle.read()


def git(repo, *args):
    proc = subprocess.run(["git"] + list(args), cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=git_env(repo))
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def git_env(repo):
    env = dict(os.environ)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
        env.pop(key, None)
    # 假仓库在仓外，mise 会把它当未信任配置：钩子里的 clang-format 走 mise 的 shim，不指名信任就挂住不出判。
    env["MISE_TRUSTED_CONFIG_PATHS"] = repo
    env["MISE_TASK_OUTPUT"] = "interleave"
    return env


def hook_text():
    with open(HOOK, encoding="utf-8", newline="") as handle:
        return handle.read().replace("\r\n", "\n")


def make_repo(name, hook=None):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "src"))
    git(repo, "init", "-q", ".")
    for key, value in (("user.email", "hook@example.invalid"), ("user.name", "hook demo"),
                       ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        git(repo, "config", key, value)
    shutil.copyfile(os.path.join(ROOT, "mise.toml"), os.path.join(repo, "mise.toml"))
    shutil.copyfile(os.path.join(ROOT, ".clang-format"), os.path.join(repo, ".clang-format"))
    lint_dir = os.path.join(repo, "scripts", "lint")
    os.makedirs(lint_dir, exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "scripts", "lint", "source_hygiene.py"),
                    os.path.join(lint_dir, "source_hygiene.py"))
    write(repo, ".gitattributes", "* text eol=lf\n")
    write(repo, "src/plain.cpp", "int plain(void) { return 2; }\n")
    # 这条注释是规则搬进钩子之前的树留下的：它已经违例，而它不在后续那些提交里。
    write(repo, "src/untouched.h", "int untouched(void);\n// 票 12: the sweep that dropped this line\n")
    write(repo, "src/legacy.h", 'inline const char *kLegacyName = "全ての親";\n')
    git(repo, "add", "--", ".gitattributes", ".clang-format", "mise.toml",
        "src/plain.cpp", "src/untouched.h", "src/legacy.h")
    rc, out = git(repo, "commit", "-q", "-m", "base: the tree as it was before the rule moved")
    assert rc == 0, "the base commit of the fake repo did not happen:\n%s" % out
    if hook is not None:
        install(repo, hook)
    return repo


def install(repo, text=None):
    target = os.path.join(repo, "scripts", "githooks")
    os.makedirs(target, exist_ok=True)
    with open(os.path.join(target, "pre-commit"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text if text is not None else hook_text())
    git(repo, "config", "core.hooksPath", "scripts/githooks")


def commit(repo, message, *paths):
    git(repo, "add", "--", *paths)
    return git(repo, "commit", "-m", message)


def branch(repo):
    rc, out = git(repo, "symbolic-ref", "--short", "HEAD")
    assert rc == 0, out
    return out.strip()


def setUpModule():
    if shutil.which("clang-format") is None:
        raise AssertionError("clang-format is not on PATH, so the hook cannot get past its first step:"
                             " run these cases through mise run test --tier self-test (mise.toml pins the tool)")


class TheHookJudgesOnlyTheSourceFilesOfThisCommitTest(unittest.TestCase):

    def test_a_clean_commit_passes_silently_and_never_reads_the_untouched_file(self):
        repo = make_repo("clean", hook=hook_text())
        write(repo, "src/plain.cpp", "int plain(void) { return 2; }\n\nint second(void) { return 3; }\n")
        # 范围与格式化那一份一致：本次提交里的 .md 与 src/ 下不叫 C/C++ 的文本都不判，哪怕它们写着同样的字。
        write(repo, "docs/notes.md", "the sweep that dropped it: 票 99\n")
        write(repo, "src/notes.txt", "// 票 99: not a C/C++ source, so this line is never read\n")
        rc, out = commit(repo, "clean: one more function, no pointer anywhere in it",
                         "src/plain.cpp", "docs/notes.md", "src/notes.txt")
        self.assertEqual(rc, 0, "a commit with no pointer in its comments was refused:\n%s" % out)
        self.assertNotIn("[pre-commit]", out,
                         "a clean commit is supposed to pass silently, and the hook said something:\n%s" % out)
        self.assertIn("票 12", read(repo, "src/untouched.h"),
                      "src/untouched.h is now clean: it can no longer show that an unmodified file is not read")

    def test_a_comment_pointing_at_a_document_is_refused_by_file_and_line(self):
        repo = make_repo("pointer", hook=hook_text())
        write(repo, "src/plain.cpp", "int plain(void) { return 2; }\n\n" + POINTER
              + "int second(void) { return 3; }\n", newline="\r\n")
        rc, out = commit(repo, "violating: a comment points at a document", "src/plain.cpp")
        self.assertNotEqual(rc, 0, "a comment pointing at docs/build/qt-gui.md was let through:\n%s" % out)
        self.assertIn("[pre-commit] refusing the commit", out, out)
        self.assertIn("src/plain.cpp:3: comment: docs/", out,
                      "the refusal has to name the file, the line and the rule the pointer sits on:\n%s" % out)
        self.assertIn("§ 3", out, "the refusal has to name the word it judged:\n%s" % out)
        rc, log = git(repo, "log", "--format=%s")
        self.assertNotIn("violating: a comment points at a document", log,
                         "the refused commit went in anyway:\n%s" % log)

    def test_the_same_words_inside_a_string_or_a_raw_string_are_not_comments(self):
        repo = make_repo("literals", hook=hook_text())
        write(repo, "src/plain.cpp",
              "int plain(void) { return 2; }\n"
              "\n"
              "const char *help = \"see docs/build/qt-gui.md § 3 and ticket 12\";\n"
              "const char *shader = R\"hlsl(\n"
              "  // § 3: this is HLSL text, not a C++ comment\n"
              ")hlsl\";\n")
        rc, out = commit(repo, "clean: the pointers live in product output, which this rule does not judge",
                         "src/plain.cpp")
        self.assertEqual(rc, 0, "a string literal and a raw string were read as comments:\n%s" % out)
        self.assertNotIn("[pre-commit]", out, out)


class TheHookJudgesTheCjkLiteralsOfThisCommitTest(unittest.TestCase):

    def test_a_cjk_literal_is_refused_by_file_and_line(self):
        repo = make_repo("cjk", hook=hook_text())
        write(repo, "src/plain.cpp",
              "int plain(void) { return 2; }\n"
              "\n"
              'inline const char *kName = "全ての親";\n')
        rc, out = commit(repo, "violating: a CJK literal in a source file", "src/plain.cpp")
        self.assertNotEqual(rc, 0, "a CJK string literal under src/ was let through:\n%s" % out)
        self.assertIn("[pre-commit] refusing the commit", out, out)
        self.assertIn("src/plain.cpp:3: cjk-literal:", out,
                      "the refusal has to name the file, the line and the rule:\n%s" % out)
        rc, log = git(repo, "log", "--format=%s")
        self.assertNotIn("violating: a CJK literal in a source file", log, log)

    def test_the_names_file_is_the_only_file_allowed_to_hold_cjk(self):
        repo = make_repo("cjk-names", hook=hook_text())
        write(repo, "src/mmd/names.h", 'inline constexpr const char *kMmdBoneAllParent = "全ての親";\n')
        rc, out = commit(repo, "clean: the one file that holds the names", "src/mmd/names.h")
        self.assertEqual(rc, 0, "src/mmd/names.h is the whitelist and was refused anyway:\n%s" % out)
        write(repo, "src/mmd/other.h", 'inline constexpr const char *kOtherName = "全ての親";\n')
        rc, out = commit(repo, "violating: a second file starts holding names", "src/mmd/other.h")
        self.assertNotEqual(rc, 0, "the whitelist is a list of paths, and a second path went through:\n%s" % out)
        self.assertIn("src/mmd/other.h:1: cjk-literal:", out, out)

    def test_a_cjk_comment_is_not_a_literal(self):
        repo = make_repo("cjk-comment", hook=hook_text())
        write(repo, "src/plain.cpp",
              "int plain(void) { return 2; }\n"
              "\n"
              "// 注释里的中文是本仓的惯例，这条规矩只管字面量\n"
              "int second(void) { return 3; }\n")
        rc, out = commit(repo, "clean: the comment is Chinese, which is the convention here", "src/plain.cpp")
        self.assertEqual(rc, 0, "a Chinese comment was read as a string literal:\n%s" % out)

    def test_a_cjk_literal_in_a_file_this_commit_does_not_touch_is_not_read(self):
        repo = make_repo("cjk-legacy", hook=hook_text())
        write(repo, "src/plain.cpp", "int plain(void) { return 2; }\n\nint second(void) { return 3; }\n")
        rc, out = commit(repo, "clean: the hook reads this commit's files only", "src/plain.cpp")
        self.assertEqual(rc, 0, "a file that this commit does not touch was read anyway:\n%s" % out)
        self.assertIn("全ての親", read(repo, "src/legacy.h"),
                      "src/legacy.h lost its CJK literal: this case can no longer show anything")


class TheHookJudgesTheSpecTextsOfThisCommitTest(unittest.TestCase):
    """规格文本不进 clang-format，但同一条规则判它：只动规格的提交也要走到那一步。"""

    def test_a_cjk_literal_in_a_spec_is_refused_by_file_and_line(self):
        repo = make_repo("specs", hook=hook_text())
        write(repo, "fixtures/specs/one.spec",
              "fixture one\n"
              "\n"
              'pmx model_name="model.structure-group"\n')
        rc, out = commit(repo, "clean: a spec text with nothing wrong in it", "fixtures/specs/one.spec")
        self.assertEqual(rc, 0, "a spec-only commit with no CJK literal was refused:\n%s" % out)
        self.assertNotIn("[pre-commit]", out, out)

        write(repo, "fixtures/specs/one.spec",
              "fixture one\n"
              "\n"
              'pmx model_name="\u30d6\u30ed\u30c3\u30af"\n')
        rc, out = commit(repo, "violating: a CJK literal in a spec text", "fixtures/specs/one.spec")
        self.assertNotEqual(rc, 0, "a CJK literal in a spec was let through:\n%s" % out)
        self.assertIn("[pre-commit] refusing the commit", out, out)
        self.assertIn("fixtures/specs/one.spec:3: cjk-literal:", out,
                      "the refusal has to name the spec file and the line:\n%s" % out)
        rc, log = git(repo, "log", "--format=%s")
        self.assertNotIn("violating: a CJK literal in a spec text", log, log)


class TheWholeTreeEntryRefusesToReadNothingTest(unittest.TestCase):

    def test_a_tree_that_is_too_small_is_red_not_green(self):
        repo = make_repo("vacuum", hook=hook_text())
        script = os.path.join(repo, "scripts", "lint", "source_hygiene.py")
        proc = subprocess.run([sys.executable, script, "--all"], cwd=repo, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 2,
                         "a whole-tree scan that found almost no file came back green:\n%s%s"
                         % (proc.stdout, proc.stderr))
        self.assertIn("a scan that read nothing is not a clean tree", proc.stderr, proc.stderr)

    def test_a_tree_with_no_spec_text_is_red_not_green(self):
        repo = make_repo("vacuum-specs", hook=hook_text())
        for index in range(60):
            write(repo, "src/generated_%02d.cpp" % index, "int f%d(void) { return %d; }\n" % (index, index))
        script = os.path.join(repo, "scripts", "lint", "source_hygiene.py")
        proc = subprocess.run([sys.executable, script, "--all"], cwd=repo, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 2,
                         "a whole-tree scan that read no spec text at all came back green:\n%s%s"
                         % (proc.stdout, proc.stderr))
        self.assertIn("fixtures/specs", proc.stderr, proc.stderr)
        self.assertIn("a scan that read nothing is not a clean tree", proc.stderr, proc.stderr)


class TheMergeCommitIsSkippedByTheExistingConventionTest(unittest.TestCase):

    def merge_scenario(self, name, hook):
        repo = make_repo(name)
        mainline = branch(repo)
        install(repo, hook)
        # 侧枝是在这条规则不在的时候写下的：它带着一处违例，合并那一刻才回到主干这一侧。
        git(repo, "config", "--unset", "core.hooksPath")
        git(repo, "checkout", "-q", "-b", "side")
        write(repo, "src/side.cpp", "// 票 77: the side branch borrows the shape from here\nint side(void) { return 4; }\n")
        rc, out = commit(repo, "side: a comment the hook never saw", "src/side.cpp")
        assert rc == 0, out
        git(repo, "checkout", "-q", mainline)
        install(repo, hook)
        # 普通 merge 走的是 git 的 pre-merge-commit（本仓不装），走 pre-commit 的是"合并后再 commit"这一步，
        # 所以这里停在 --no-commit：MERGE_HEAD 在场，钩子照既有约定让路。
        rc, out = git(repo, "merge", "--no-commit", "--no-ff", "side")
        assert rc == 0, out
        rc, out = git(repo, "commit", "-m", "merge side")
        return repo, rc, out

    def test_a_merge_commit_carrying_a_pointer_passes_without_bypassing_the_hook(self):
        repo, rc, out = self.merge_scenario("merge", hook_text())
        self.assertEqual(rc, 0, "a merge commit was refused, so the commit has no way through but --no-verify:\n%s" % out)
        self.assertIn("票 77", read(repo, "src/side.cpp"),
                      "the merged-in file carries no pointer any more: this case can no longer show anything")
        rc, parents = git(repo, "rev-list", "--parents", "-n1", "HEAD")
        self.assertEqual(len(parents.split()), 3,
                         "HEAD is not a merge commit, so nothing was skipped:\n%s" % parents)


if __name__ == "__main__":
    unittest.main(verbosity=2)
