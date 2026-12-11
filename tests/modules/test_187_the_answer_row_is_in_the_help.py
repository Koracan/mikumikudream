#!/usr/bin/env python3
"""答案的形状住在 help() 里：每条算子的 docstring 末尾一条 Returns，答案类自己的 docstring 是同一个表达式。"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t187-the-answer-row")
MARK = "[T4187] "

#: 导出的 data 格里那些类型词，写成 Python 自己的词。用例自己一张表：产品那边怎么拼不由它读。
KIND_WORDS = {"object": "dict", "list": "list", "string": "str", "int": "int", "number": "float",
              "bool": "bool", "null": "None"}

SCRIPT = """
import contextlib
import inspect
import io
import json
import typing

import mmdm.ops as ops

functions = {}
for name in dir(ops):
    held = getattr(ops, name)
    if not inspect.isfunction(held):
        continue
    answer = typing.get_type_hints(held).get("return")
    functions[name] = {"doc": held.__doc__ or "", "answer_doc": getattr(answer, "__doc__", None)}


def called(target):
    held = io.StringIO()
    with contextlib.redirect_stdout(held):
        help(target)
    return held.getvalue()


facts = {"functions": functions,
         "help_set_frame": called(ops.set_frame),
         "help_crossings": called(ops.crossings),
         "help_answer": called(typing.get_type_hints(ops.set_frame)["return"])}
print(%r + json.dumps(facts, sort_keys=True))
""" % MARK


def flat_expression(fields):
    return "{" + ", ".join('"%s": %s' % (str(field.get("name", "")), flat_type(field)) for field in fields) + "}"


def flat_type(field):
    kind = str(field.get("type", ""))
    inner = field.get("fields") or []
    if kind == "object" and inner:
        return flat_expression(inner)
    if kind == "list" and inner:
        return "list[" + flat_expression(inner) + "]"
    return KIND_WORDS[kind]


def the_facts():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-answer-row.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([product_exe.cli(), "python", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run to its end (rc=%d):\n%s\n%s"
                             % (done.returncode, done.stdout, done.stderr))
    for line in done.stdout.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("the script printed no reading line:\n%s\n%s" % (done.stdout, done.stderr))


class TheAnswerRowIsInTheHelp(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(subprocess.run([product_exe.cli(), "--api-json"], capture_output=True, text=True,
                                                encoding="utf-8", errors="replace").stdout)
        cls.facts = the_facts()

    def declared(self):
        for entry in self.payload["operators"]:
            yield str(entry["name"]), "Returns: " + flat_expression(entry["data"]["fields"])

    def test_every_operator_ends_its_docstring_on_the_answer_expression(self):
        self.assertTrue(self.payload["operators"], "that export point reports no operator at all")
        wrapped = [name for name, _line in self.declared() if name not in self.facts["functions"]]
        self.assertEqual(wrapped, [], "these operators are not Python functions in that module: %r" % (wrapped,))
        for name, line in self.declared():
            doc = self.facts["functions"][name]["doc"]
            self.assertEqual(doc.splitlines()[-1], line,
                             "%s does not end its docstring on the answer's shape: %r" % (name, doc.splitlines()[-1]))

    def test_the_answer_class_carries_the_same_expression(self):
        for name, line in self.declared():
            self.assertEqual(self.facts["functions"][name]["answer_doc"], line[len("Returns: "):],
                             "the answer class of %s does not carry the same expression as its call" % name)

    def test_help_shows_the_returns_line_under_the_prose(self):
        lines = [line for line in self.facts["help_set_frame"].splitlines() if line.strip()]
        self.assertEqual(lines[-1].strip(), "Returns: " + flat_expression(self.entry("set_frame")["data"]["fields"]),
                         "the help page of set_frame does not end on the answer's shape: %r" % (lines[-3:],))
        answer = flat_expression(self.entry("set_frame")["data"]["fields"])
        self.assertIn(answer, self.facts["help_answer"],
                      "help() of the answer class does not print the expression under the class name")

    def test_a_list_of_objects_is_read_into_the_expression(self):
        shape = flat_expression(self.entry("crossings")["data"]["fields"])
        self.assertIn("list[{", shape,
                      "the answer of crossings names no key inside a list, so the recursion is never read: %r"
                      % (shape,))
        self.assertIn(shape, self.facts["help_crossings"],
                      "the help page of crossings does not carry that shape")

    def entry(self, name):
        found = [entry for entry in self.payload["operators"] if str(entry["name"]) == name]
        self.assertEqual(len(found), 1, "that export point carries %d entries named %r" % (len(found), name))
        return found[0]


if __name__ == "__main__":
    unittest.main()
