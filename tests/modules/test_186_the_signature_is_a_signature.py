#!/usr/bin/env python3
"""算子就是 Python 函数：签名、注解、答案类型都是解释器自己拿得出来的东西，不是拼出来的文字。"""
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

TMP = tmp_root.tmp_dir("t186-the-signature-is-a-signature")
MARK = "[T4186] "

SCRIPT = """
import contextlib
import inspect
import io
import json
import typing

import mmdm.ops as ops


def params_of(held):
    return [[one.name, str(one.annotation), one.default is inspect.Parameter.empty]
            for one in inspect.signature(held).parameters.values()]


def how_a_call_fails(call):
    try:
        call()
    except BaseException as raised:
        return [type(raised).__name__, str(raised)]
    return []


facts = {}
facts["set_frame_is_a_python_function"] = inspect.isfunction(ops.set_frame)
facts["set_frame_params"] = params_of(ops.set_frame)
facts["set_frame_signature"] = str(inspect.signature(ops.set_frame))
hints = typing.get_type_hints(ops.set_frame)
facts["set_frame_hints"] = sorted(hints)
facts["set_frame_return_is_a_typed_dict"] = typing.is_typeddict(hints["return"])
facts["set_frame_return_keys"] = sorted(hints["return"].__annotations__)
facts["set_frame_return_module"] = hints["return"].__module__
facts["set_preview_annotation"] = str(inspect.signature(ops.set_preview).parameters["name"].annotation)
facts["set_preview_signature"] = str(inspect.signature(ops.set_preview))
facts["motion_set_key_params"] = params_of(ops.motion_set_key)
facts["module_of_a_function"] = ops.set_frame.__module__
facts["name_of_a_function"] = ops.set_frame.__name__
facts["qualname_of_a_function"] = ops.set_frame.__qualname__

gathered = io.StringIO()
with contextlib.redirect_stdout(gathered):
    help(ops.set_frame)
facts["help_lines"] = gathered.getvalue().splitlines()[:12]

facts["a_misspelled_parameter"] = how_a_call_fails(lambda: ops.set_frame(fram=0))
facts["a_parameter_left_out"] = how_a_call_fails(lambda: ops.set_frame())
facts["none_for_a_required_one"] = how_a_call_fails(lambda: ops.set_frame(None))

every = {}
broken = []
for name in vars(ops):
    if name.startswith("__"):
        continue
    held = getattr(ops, name)
    if not inspect.isfunction(held):
        continue
    every[name] = str(inspect.signature(held))
    try:
        resolved = typing.get_type_hints(held)
    except Exception as failure:
        broken.append([name, str(failure)])
        continue
    if not typing.is_typeddict(resolved.get("return")):
        broken.append([name, "its return is not a TypedDict"])
facts["functions_the_module_carries"] = len(every)
facts["functions_whose_hints_do_not_resolve"] = broken
facts["names_that_are_not_python_functions"] = sorted(
    name for name in vars(ops) if isinstance(getattr(ops, name), type(len)))
facts["dir_names"] = list(dir(ops))
facts["dir_names_that_are_not_carried"] = sorted(name for name in dir(ops) if not hasattr(ops, name))
facts["all_count"] = len(ops.__all__)
facts["all_are_functions"] = sorted(name for name in ops.__all__ if not inspect.isfunction(getattr(ops, name)))

print(%r + json.dumps(facts, sort_keys=True))
""" % MARK


def the_facts():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-signature.py")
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


class TheSignatureIsASignature(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.facts = the_facts()

    def test_an_operator_is_a_python_function_with_a_real_signature(self):
        self.assertTrue(self.facts["set_frame_is_a_python_function"],
                        "mmdm.ops.set_frame is not a Python function, so nothing it says can carry annotations")
        self.assertEqual(self.facts["set_frame_params"], [["frame", "<class 'int'>", True]],
                         "the signature of set_frame is not the one its declaration names: %r"
                         % (self.facts["set_frame_params"],))
        self.assertEqual(self.facts["set_frame_signature"], "(frame: int) -> mmdm.ops._SetFrameAnswer",
                         "inspect.signature does not render the annotated signature: %r"
                         % (self.facts["set_frame_signature"],))
        self.assertEqual(self.facts["module_of_a_function"], "mmdm.ops",
                         "the function says it belongs to %r" % (self.facts["module_of_a_function"],))
        self.assertEqual(self.facts["name_of_a_function"], "set_frame",
                         "the function is named %r" % (self.facts["name_of_a_function"],))
        self.assertEqual(self.facts["qualname_of_a_function"], "set_frame",
                         "the function is qualified as %r" % (self.facts["qualname_of_a_function"],))

    def test_the_answer_type_is_a_real_typed_dict(self):
        self.assertTrue(self.facts["set_frame_return_is_a_typed_dict"],
                        "the return annotation of set_frame is not a TypedDict subclass")
        self.assertEqual(self.facts["set_frame_return_keys"],
                         ["came_from_frame", "frame", "hit", "max_key_frame", "no_op", "start_frame", "substeps",
                          "walked_frames", "world_builds", "written"],
                         "the answer type does not name the keys the declaration names: %r"
                         % (self.facts["set_frame_return_keys"],))
        self.assertEqual(self.facts["set_frame_return_module"], "mmdm.ops",
                         "the answer type was made somewhere else than the module: %r"
                         % (self.facts["set_frame_return_module"],))
        self.assertEqual(self.facts["set_frame_hints"], ["frame", "return"],
                         "typing.get_type_hints resolves other names than the parameters and the answer: %r"
                         % (self.facts["set_frame_hints"],))

    def test_a_closed_set_is_a_literal_and_an_optional_one_may_be_none(self):
        self.assertEqual(self.facts["set_preview_signature"],
                         "(name: Literal['export', 'real-time']) -> mmdm.ops._SetPreviewAnswer",
                         "a parameter whose declaration names its values is not a Literal: %r"
                         % (self.facts["set_preview_signature"],))
        params = self.facts["motion_set_key_params"]
        required = [one for one in params if one[2]]
        optional = [one for one in params if not one[2]]
        self.assertEqual([one[0] for one in required], ["name", "frame"],
                         "the required parameters are not the first two: %r" % (params,))
        self.assertEqual([one[1] for one in required], ["<class 'str'>", "<class 'int'>"],
                         "the required parameters are not annotated with their declared types: %r" % (params,))
        self.assertTrue(optional, "no parameter of motion_set_key reads as optional")
        for one in optional:
            self.assertTrue(one[1].endswith(" | None"),
                            "the optional parameter %r is annotated %r and not with a None" % (one[0], one[1]))

    def test_python_itself_refuses_the_calls_the_declaration_forbids(self):
        misspelled = self.facts["a_misspelled_parameter"]
        self.assertEqual(misspelled[0], "TypeError", "a misspelled parameter raised %r" % (misspelled,))
        self.assertIn("fram", misspelled[1], "the TypeError does not name the parameter: %r" % (misspelled[1],))
        left_out = self.facts["a_parameter_left_out"]
        self.assertEqual(left_out[0], "TypeError", "a missing required parameter raised %r" % (left_out,))
        self.assertIn("frame", left_out[1], "the TypeError does not name the parameter: %r" % (left_out[1],))

    def test_none_for_a_required_parameter_names_it(self):
        refused = self.facts["none_for_a_required_one"]
        self.assertEqual(refused[0], "TypeError", "None for a required parameter raised %r" % (refused,))
        self.assertIn("set_frame", refused[1], "the TypeError does not name the operator: %r" % (refused[1],))
        self.assertIn("frame", refused[1], "the TypeError does not name the parameter: %r" % (refused[1],))

    def test_help_shows_the_signature_and_the_prose(self):
        lines = self.facts["help_lines"]
        self.assertEqual(lines[0], "Help on function set_frame in module mmdm.ops:",
                         "help() does not read as a function of that module: %r" % (lines[:1],))
        self.assertEqual(lines[2], "set_frame(frame: int) -> _SetFrameAnswer",
                         "the help page does not show the annotated signature: %r" % (lines[2:3],))
        text = "\n".join(lines)
        self.assertIn("frame: the frame to scrub to", text,
                      "the help page does not carry the parameter's own sentence")
        self.assertIn("Moves the view.", text, "the help page does not end on what the call writes")

    def test_every_function_the_module_carries_resolves_its_hints(self):
        self.assertGreaterEqual(self.facts["functions_the_module_carries"], 95,
                                "the module carries %d functions, and the table registers 95 operators"
                                % (self.facts["functions_the_module_carries"],))
        self.assertEqual(self.facts["functions_whose_hints_do_not_resolve"], [],
                         "these functions cannot name their own types: %r"
                         % (self.facts["functions_whose_hints_do_not_resolve"],))
        not_functions = [name for name in self.facts["names_that_are_not_python_functions"]
                         if not name.startswith("_invoke_")]
        self.assertEqual(not_functions, ["_call"],
                         "the module carries something other than Python functions, the native adapters and the one"
                         " _call: %r" % (self.facts["names_that_are_not_python_functions"],))
        self.assertEqual(self.facts["all_are_functions"], [],
                         "__all__ promises a name that is not a function: %r" % (self.facts["all_are_functions"],))
        self.assertEqual(self.facts["all_count"], 63,
                         "__all__ names %d operators, and this build promises 63" % (self.facts["all_count"],))

    def test_dir_names_are_the_operator_table(self):
        shown = self.facts["dir_names"]
        self.assertEqual(len(shown), self.facts["functions_the_module_carries"],
                         "dir() shows %d names and the table registers %d operators"
                         % (len(shown), self.facts["functions_the_module_carries"]))
        self.assertEqual(len([name for name in shown if not name.startswith("_")]), 63,
                         "dir() shows %d visible names, and this build promises 63"
                         % (len([name for name in shown if not name.startswith("_")]),))
        self.assertEqual(self.facts["dir_names_that_are_not_carried"], [],
                         "dir() names something the module does not carry: %r"
                         % (self.facts["dir_names_that_are_not_carried"],))


if __name__ == "__main__":
    unittest.main()
