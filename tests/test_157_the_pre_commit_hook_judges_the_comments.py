#!/usr/bin/env python3
# SELF-TEST-MODULE: scripts/githooks/pre-commit -- the comment rule the hook carries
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


MERGE_SKIP = ('for state in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do\n'
              '    if git rev-parse -q --verify "$state" >/dev/null 2>&1; then exit 0; fi\n'
              'done\n')


def hook_text(without_merge_skip=False):
    with open(HOOK, encoding="utf-8", newline="") as handle:
        text = handle.read().replace("\r\n", "\n")
    if not without_merge_skip:
        return text
    assert MERGE_SKIP in text, \
        "the merge skip is no longer the three lines this counter-proof removes: the counter-proof has no material"
    return text.replace(MERGE_SKIP, "# the merge skip is removed here on purpose: the counter-proof needs it gone\n")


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
    write(repo, ".gitattributes", "* text eol=lf\n")
    write(repo, "src/plain.cpp", "int plain(void) { return 2; }\n")
    # 这条注释是规则搬进钩子之前的树留下的：它已经违例，而它不在后续那些提交里。
    write(repo, "src/untouched.h", "int untouched(void);\n// 票 12: the sweep that dropped this line\n")
    git(repo, "add", "--", ".gitattributes", ".clang-format", "mise.toml",
        "src/plain.cpp", "src/untouched.h")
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
        self.assertIn("src/plain.cpp:3: docs/", out,
                      "the refusal has to name the file and the line the pointer sits on:\n%s" % out)
        self.assertIn("§ 3", out, "the refusal has to name the word it judged:\n%s" % out)
        rc, log = git(repo, "log", "--format=%s")
        self.assertNotIn("violating: a comment points at a document", log,
                         "the refused commit went in anyway:\n%s" % log)

    def test_a_ticket_number_inside_a_block_comment_is_refused_too(self):
        repo = make_repo("ticket", hook=hook_text())
        write(repo, "src/plain.cpp", "/* 票 12: the sweep that dropped this line */\n"
              + "int plain(void) { return 2; }\n")
        rc, out = commit(repo, "violating: a block comment names a ticket", "src/plain.cpp")
        self.assertNotEqual(rc, 0, "a ticket number inside a block comment was let through:\n%s" % out)
        self.assertIn("src/plain.cpp:1: 票 12", out,
                      "the refusal has to name the line the block comment sits on:\n%s" % out)

    def test_the_same_words_inside_a_string_or_a_raw_string_are_not_comments(self):
        repo = make_repo("literals", hook=hook_text())
        write(repo, "src/plain.cpp",
              "int plain(void) { return 2; }\n"
              "\n"
              "const char *help = \"see docs/build/qt-gui.md § 3 and 票 12\";\n"
              "const char *shader = R\"hlsl(\n"
              "  // § 3: this is HLSL text, not a C++ comment\n"
              ")hlsl\";\n")
        rc, out = commit(repo, "clean: the pointers live in product output, which this rule does not judge",
                         "src/plain.cpp")
        self.assertEqual(rc, 0, "a string literal and a raw string were read as comments:\n%s" % out)
        self.assertNotIn("[pre-commit]", out, out)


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

    def test_without_the_skip_the_same_merge_commit_is_refused(self):
        repo, rc, out = self.merge_scenario("merge-no-skip", hook_text(without_merge_skip=True))
        self.assertNotEqual(rc, 0, "with the merge skip gone the hook judged the merge commit and let it through:\n%s" % out)
        self.assertIn("src/side.cpp:1: 票 77", out,
                      "the refusal has to name the file and the line the merge brought in:\n%s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
