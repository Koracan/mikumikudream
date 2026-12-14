#!/usr/bin/env python3
# SELF-TEST-MODULE: scripts/lint/source_hygiene.py -- the two directory rules (a plus that assembles text, a closed set spelled twice)
"""The two rules that guard a swept directory, judged on made-up sources.

The rules are what keeps a swept directory swept, so each one has to be shown to name what it catches and to leave
alone what it does not judge: a plus in a comment or a raw string is data, two literals side by side are one literal,
and a directory the rule does not cover is not its business. A whole-tree scan that read almost nothing is red too,
because a scan that read nothing is not a clean tree.
"""
import os
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)
import tmp_root  # noqa: E402

TMP = tmp_root.outside_tmp_dir("mmdm-source-rules")
SCRIPT = os.path.join(ROOT, "scripts", "lint", "source_hygiene.py")

#: 规则护着 src/operators 与 src/session；规则之外的落地处用仪器那一层，它永远不进边界表。
JUDGED = "src/operators/made-up.cpp"
UNJUDGED = "src/fixtures/dsl/made-up.cpp"

PLUS = 'std::string one(int n) { return "n=" + std::to_string(n); }\n'
APPENDING = 'void two(std::string &out) { out += "done"; }\n'
HARMLESS = ('// "a" + "b" in a comment is a comment\n'
            'const char *kRaw = R"( "x" + "y" )";\n'
            'int operator+(int a, int b) { return a + b; }\n'
            'const char *kOne = "ab" "cd";\n')
CLOSED_SET = ('const std::string mode = kMode(params);\n'
              'if (mode == "a") { }\n')
DECLARATION = 'void declare() { add(kMode.required("how", {"a", "b", "c"})); }\n'
NAMED_SET = 'void declare() { add(kMode.required("how", param_values(kModeNames))); }\n'


def a_repo(name):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "scripts", "lint"))
    shutil.copyfile(SCRIPT, os.path.join(repo, "scripts", "lint", "source_hygiene.py"))
    return repo


def write(repo, rel, text):
    path = os.path.join(repo, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def scan(repo, *paths):
    proc = subprocess.run([sys.executable, os.path.join(repo, "scripts", "lint", "source_hygiene.py")] + list(paths),
                          cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout, proc.stderr


class ThePlusRuleNamesWhatItCatchesTest(unittest.TestCase):

    def test_a_plus_that_assembles_text_is_named_with_its_line(self):
        repo = a_repo("plus")
        write(repo, JUDGED, PLUS)
        rc, out, err = scan(repo, JUDGED)
        self.assertEqual(1, rc, "a plus beside a literal was not named at all:\n%s" % (out + err))
        self.assertIn("%s:1: text-plus:" % JUDGED, out,
                      "the hit does not name the file, the line and the rule:\n%s" % out)

    def test_an_appending_plus_is_named(self):
        repo = a_repo("appending")
        write(repo, JUDGED, APPENDING)
        rc, out, err = scan(repo, JUDGED)
        self.assertEqual(1, rc, "an += with a literal on the right was not named at all:\n%s" % (out + err))
        self.assertIn("%s:1: text-plus:" % JUDGED, out, "the hit does not name the file and the line:\n%s" % out)

    def test_a_plus_the_rule_does_not_judge_is_left_alone(self):
        repo = a_repo("unjudged")
        write(repo, UNJUDGED, PLUS)
        rc, out, err = scan(repo, UNJUDGED)
        self.assertEqual(0, rc, "a directory outside the rule's table was judged anyway:\n%s" % (out + err))

    def test_what_is_not_code_or_not_a_plus_is_left_alone(self):
        repo = a_repo("harmless")
        write(repo, JUDGED, HARMLESS)
        rc, out, err = scan(repo, JUDGED)
        self.assertEqual(0, rc, "a comment, a raw string, an operator+ or two literals side by side was named:\n%s"
                         % (out + err))


class TheClosedSetRuleNamesWhatItCatchesTest(unittest.TestCase):

    def test_a_value_taken_from_a_parameter_and_compared_to_a_literal_is_named(self):
        repo = a_repo("closed-set")
        write(repo, JUDGED, CLOSED_SET)
        rc, out, err = scan(repo, JUDGED)
        self.assertEqual(1, rc, "a kMode value compared to a literal was not named at all:\n%s" % (out + err))
        self.assertIn("%s:2: closed-set-literal:" % JUDGED, out,
                      "the hit does not name the file, the line and the rule:\n%s" % out)

    def test_a_declaration_that_spells_its_own_value_list_is_named(self):
        repo = a_repo("declaration")
        write(repo, JUDGED, DECLARATION)
        rc, out, err = scan(repo, JUDGED)
        self.assertEqual(1, rc, "a hand-written values list in a declaration was not named at all:\n%s" % (out + err))
        self.assertIn("%s:1: closed-set-literal:" % JUDGED, out,
                      "the hit does not name the file, the line and the rule:\n%s" % out)

    def test_a_declaration_that_names_its_value_list_is_left_alone(self):
        repo = a_repo("named-set")
        write(repo, JUDGED, NAMED_SET)
        rc, out, err = scan(repo, JUDGED)
        self.assertEqual(0, rc, "a values list taken from a name table was named anyway:\n%s" % (out + err))

    def test_the_same_text_outside_the_rules_table_is_left_alone(self):
        repo = a_repo("closed-set-outside")
        write(repo, UNJUDGED, CLOSED_SET + DECLARATION + NAMED_SET)
        rc, out, err = scan(repo, UNJUDGED)
        self.assertEqual(0, rc, "a directory outside the closed set's table was judged anyway:\n%s" % (out + err))


class AScanThatReadAlmostNothingIsRedTest(unittest.TestCase):

    def test_a_whole_tree_scan_of_a_tree_that_is_not_that_small_is_red(self):
        repo = a_repo("empty-tree")
        git(repo, "init", "-q", ".")
        git(repo, "config", "user.email", "lint@example.invalid")
        git(repo, "config", "user.name", "lint demo")
        write(repo, "src/plain.cpp", "int plain(void) { return 2; }\n")
        git(repo, "add", "--", "src/plain.cpp")
        rc, out, err = scan(repo, "--all")
        self.assertEqual(2, rc, "a whole-tree scan that read one file was not red:\n%s" % (out + err))
        self.assertIn("not that small", err, "the red did not say the tree is not that small:\n%s" % err)


if __name__ == "__main__":
    unittest.main(verbosity=2)
