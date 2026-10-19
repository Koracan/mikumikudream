#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import glob
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import cmake_driver  # noqa: E402
import tmp_root  # noqa: E402

BUILD_DIR = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
COMPILE_COMMANDS = os.path.join(BUILD_DIR, "compile_commands.json")
SRC = os.path.join(ROOT, "src")
SESSION_SRC = os.path.join(SRC, "session")
WITNESS_WHITELIST = os.path.join(HERE, "witness_whitelist_header.cpp")
WITNESS_INTERNAL = os.path.join(HERE, "witness_internal_header.cpp")
# 守卫宏唯一一处定义在 src/session/CMakeLists.txt 的 target_compile_definitions，PRIVATE
GUARD_MACRO = "MMDM_SESSION_LIBRARY"
LAYER_FACT = "session library"
ACTION_FACT = "include"
INTERNAL_SUFFIX = "_internal.h"
TMP = tmp_root.tmp_dir("t144-internal-header-guard")

WORLD = {}


def fold(text, limit=500):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def split_command(line):
    tokens = []
    current = []
    quoted = False
    started = False
    for character in line or "":
        if character == '"':
            quoted = not quoted
            current.append(character)
            started = True
            continue
        if character in " \t" and not quoted:
            if started:
                tokens.append("".join(current))
            current = []
            started = False
            continue
        current.append(character)
        started = True
    if started:
        tokens.append("".join(current))
    if quoted:
        raise AssertionError("this command line has an unbalanced double quote: %r" % line)
    return tokens


def compilations(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        entries = json.load(handle)
    found = []
    for entry in entries:
        tokens = entry.get("arguments")
        if tokens is None:
            tokens = split_command(entry.get("command") or "")
        found.append({"file": str(entry.get("file", "")),
                      "directory": entry.get("directory") or BUILD_DIR,
                      "tokens": [str(token) for token in tokens]})
    return found


def is_under(path, directory):
    path = os.path.normcase(os.path.abspath(path))
    directory = os.path.normcase(os.path.abspath(directory))
    return path.startswith(directory + os.sep)


DEFINE_PREFIXES = ("/d", "-d")


def _define_name(token):
    lowered = token.lower()
    for prefix in DEFINE_PREFIXES:
        if lowered.startswith(prefix):
            return lowered[len(prefix):].split("=", 1)[0]
    return ""


def carries_the_macro(tokens):
    wanted = GUARD_MACRO.lower()
    return any(_define_name(token) == wanted for token in tokens)


def without_the_macro(tokens):
    wanted = GUARD_MACRO.lower()
    return [token for token in tokens if _define_name(token) != wanted]


def with_the_macro(tokens):
    if carries_the_macro(tokens):
        return list(tokens)
    return without_the_macro(tokens) + ["/D" + GUARD_MACRO]


def guard_problems(result, header, extra=""):
    if result.returncode == 0:
        return ["%s compiles in a translation unit that does not define %s: nothing stops an outside translation"
                " unit from including it%s" % (header, GUARD_MACRO, extra)]
    text = (result.stdout or "") + (result.stderr or "")
    lowered = text.lower()
    missing = [fact for fact in (LAYER_FACT, ACTION_FACT) if fact not in lowered]
    if missing:
        return ["%s does not compile without %s, but that reading does not say %s: the diagnostic has to name"
                " which layer may include it%s (got: %s)"
                % (header, GUARD_MACRO, " and ".join(repr(fact) for fact in missing), extra, fold(text))]
    return []


def acceptance_problems(result, header, extra=""):
    if result.returncode == 0:
        return []
    return ["%s does not compile although %s is defined: the guard locks the session library out of its own"
            " header, and the library itself could not be built%s (got: %s)"
            % (header, GUARD_MACRO, extra,
               fold((result.stderr or "") + (result.stdout or "")))]


def macro_definition_problems(entries):
    problems = []
    inside = [(source, tokens) for source, tokens in entries if is_under(source, SESSION_SRC)]
    outside = [(source, tokens) for source, tokens in entries if not is_under(source, SESSION_SRC)]
    if not inside:
        problems.append("not a single translation unit of the session library is in this table (%d entries"
                        " walked): 'whether /D%s is defined for the library itself' would be true of an empty"
                        " set" % (len(entries), GUARD_MACRO))
    for source, tokens in sorted(inside):
        if not carries_the_macro(tokens):
            problems.append("%s compiles without /D%s although it is a session-library translation unit: the"
                            " library's own headers would refuse it" % (source, GUARD_MACRO))
    for source, tokens in sorted(outside):
        if carries_the_macro(tokens):
            problems.append("%s compiles with /D%s although it is not a session-library translation unit: the"
                            " guard is open to whoever copies that flag" % (source, GUARD_MACRO))
    return problems


def internal_headers():
    return sorted(glob.glob(os.path.join(SESSION_SRC, "*" + INTERNAL_SUFFIX)))


def generated_unit(header, directory):
    name = os.path.basename(header).replace(".h", "") + ".cpp"
    path = os.path.join(directory, "unit_" + name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("//   generated by tests/test_144_the_internal_headers_are_guarded.py\n"
                     '#include "session/%s"\n\nvoid witness_%s() {}\n'
                     % (os.path.basename(header), name.replace(".", "_")))
    return path


def compiler_environment(toolchain):
    """这台机器上一次 vcvars 要十几秒，而本模块要编十几份见证，所以整套环境只问它一次"""
    if os.name != "nt":
        return dict(os.environ)
    proc = subprocess.run(toolchain.wrap(["set"]), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    printed = {}
    for line in (proc.stdout or "").splitlines():
        name, separator, value = line.partition("=")
        if not separator or not name.strip():
            continue
        # Windows 的环境名不分大小写：同名不同写法的那一份留着最后见到的那个
        printed[name.strip().upper()] = (name.strip(), value)
    environment = dict(printed.values())
    missing = [name for name in ("PATH", "INCLUDE", "LIB") if name not in printed]
    if proc.returncode != 0 or missing:
        raise AssertionError("the compiler environment could not be read (rc=%d, these are missing: %s):"
                             " every witness in this module has to be compiled in it, so there is nothing to"
                             " read without it (%s)" % (proc.returncode, missing or "nothing",
                                                        fold((proc.stderr or "") + (proc.stdout or ""))))
    return environment


class LibraryCompile(object):

    def __init__(self, entry, workdir, environment):
        self.source = entry["file"]
        self.directory = entry["directory"]
        self.tokens = list(entry["tokens"])
        self.workdir = workdir
        self.environment = environment

    def _is_the_source(self, token):
        return os.path.normcase(os.path.abspath(token)) == os.path.normcase(os.path.abspath(self.source))

    def argv(self, source, name, macro=None, include_first=None):
        object_path = os.path.join(self.workdir, name + ".obj")
        pdb_path = os.path.join(self.workdir, name + ".pdb")
        tokens = list(self.tokens)
        if macro is True:
            tokens = with_the_macro(tokens)
        elif macro is False:
            tokens = without_the_macro(tokens)
        retargeted = []
        named_the_source = False
        index = 0
        while index < len(tokens):
            token = tokens[index]
            lowered = token.lower()
            if self._is_the_source(token):
                retargeted.append(source)
                named_the_source = True
                index += 1
                continue
            if lowered.startswith("/fo"):
                retargeted.append("/Fo" + object_path)
                index += 1
                continue
            if lowered.startswith("/fd"):
                retargeted.append("/Fd" + pdb_path)
                index += 1
                continue
            if token in ("-o", "-MF") and index + 1 < len(tokens):
                retargeted.extend([token, object_path if token == "-o" else object_path + ".d"])
                index += 2
                continue
            retargeted.append(token)
            index += 1
        if not named_the_source:
            raise AssertionError("the session library's own compile command does not name its own source (%s):"
                                 " %s" % (self.source, " ".join(tokens)))
        if include_first:
            retargeted.insert(1, "-I" + include_first)
        return retargeted

    def run(self, source, name, **kwargs):
        return subprocess.run(self.argv(source, name, **kwargs), cwd=self.directory, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", env=self.environment)


def world():
    if WORLD:
        return WORLD
    if not os.path.isfile(COMPILE_COMMANDS):
        raise AssertionError("there is no %s: the compile command is the evidence and this machine has none"
                             " (run mise run build first - that is not a skip, it is a missing criterion)"
                             % COMPILE_COMMANDS)
    try:
        toolchain = cmake_driver.toolchain()
    except cmake_driver.ToolchainMissing as exc:
        raise AssertionError("the compiler environment could not be resolved (%s: %s): the witnesses have to be"
                             " compiled by the toolchain that builds the library (run mise run build first)"
                             % (exc.label, exc.path))
    entries = compilations(COMPILE_COMMANDS)
    session = sorted((entry for entry in entries if is_under(entry["file"], SESSION_SRC)),
                     key=lambda entry: entry["file"].lower())
    if not session:
        raise AssertionError("not a single session-library translation unit is in %s: there is no compile command"
                             " to hand the witnesses" % COMPILE_COMMANDS)
    command = session[0]
    if not carries_the_macro(command["tokens"]):
        raise AssertionError("the session library's own compile command does not define %s: %s"
                             % (GUARD_MACRO, " ".join(command["tokens"])))
    os.makedirs(TMP, exist_ok=True)
    WORLD.update({"entries": entries, "session": session,
                  "compile": LibraryCompile(command, TMP, compiler_environment(toolchain))})
    return WORLD




class TheWitnessPairTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.compile = world()["compile"]

    def test_01_the_whitelist_header_compiles_for_an_outside_translation_unit(self):
        result = self.compile.run(WITNESS_WHITELIST, "whitelist", macro=False)
        self.assertEqual(result.returncode, 0,
                         "a translation unit that includes session/app_session.h does not compile without %s:"
                         " the public header of the session library is closed to the outside (this reading has"
                         " to see a green compile, or 'the internal header does not compile' means nothing):"
                         " %s" % (GUARD_MACRO, fold((result.stderr or "") + (result.stdout or ""))))

    def test_02_the_internal_header_does_not_compile_for_an_outside_translation_unit(self):
        result = self.compile.run(WITNESS_INTERNAL, "internal-without-guard", macro=False)
        problems = guard_problems(result, "session/app_session_internal.h")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_internal_header_compiles_for_the_library_itself(self):
        result = self.compile.run(WITNESS_INTERNAL, "internal-with-guard", macro=True)
        problems = acceptance_problems(result, "session/app_session_internal.h")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_a_failure_that_names_no_layer_is_red(self):
        silent = subprocess.CompletedProcess(args=[], returncode=2, stdout="",
                                             stderr="witness_internal_header.cpp(3): error C2065: 'x':"
                                                    " undeclared identifier")
        problems = guard_problems(silent, "session/app_session_internal.h")
        self.assertTrue(problems, "a diagnostic that says nothing about the layer reads as a working guard:"
                                  " this criterion cannot tell a door from a typo")
        self.assertIn("session/app_session_internal.h", "\n".join(problems),
                      "it goes red without naming the header it judged: %s" % "\n".join(problems))
        self.assertIn(LAYER_FACT, "\n".join(problems),
                      "it goes red without naming the fact it missed (%r): %s" % (LAYER_FACT,
                                                                                 "\n".join(problems)))
        real = self.compile.run(WITNESS_INTERNAL, "internal-without-guard-again", macro=False)
        self.assertEqual(guard_problems(real, "session/app_session_internal.h"), [],
                         "the control arm is red: the real diagnostic does not pass the same reading")
        accepted = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        problems = guard_problems(accepted, "session/app_session_internal.h")
        self.assertTrue(problems, "a successful compile reads as 'the guard is there': this criterion cannot"
                                  " see a missing guard")
        self.assertIn(GUARD_MACRO, "\n".join(problems), "\n".join(problems))




class EveryInternalHeaderIsAGuardedDoorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.compile = world()["compile"]
        cls.headers = internal_headers()

    def test_00_the_set_is_not_empty(self):
        self.assertGreater(len(self.headers), 0,
                           "there is not one *%s under %s: this criterion would be green about an empty set"
                           " (it has nothing to judge)" % (INTERNAL_SUFFIX, SESSION_SRC))

    def test_01_every_internal_header_refuses_an_outside_translation_unit(self):
        for header in self.headers:
            name = "session/" + os.path.basename(header)
            with self.subTest(header=name):
                unit = generated_unit(header, TMP)
                result = self.compile.run(unit, "set-outside-" + os.path.basename(header), macro=False)
                problems = guard_problems(result, name)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_02_every_internal_header_still_compiles_for_the_library(self):
        for header in self.headers:
            name = "session/" + os.path.basename(header)
            with self.subTest(header=name):
                unit = generated_unit(header, TMP)
                result = self.compile.run(unit, "set-inside-" + os.path.basename(header), macro=True)
                problems = acceptance_problems(result, name)
                self.assertEqual(problems, [], "\n".join(problems))




class WhatTheGuardIsTest(unittest.TestCase):
    """守卫是那个宏，不是别的东西 —— 这一点由同一份真头的两次编译说清。

    原来这里把真头里守卫那几行从文本里删掉、写成一份影子头再编一次，用「影子头编得过」证明这扇门是守卫
    关上的。那一步要打开并改写真源码的文本，已经不做了：现在同一份真头、同一份见证，只把 /D<宏> 拿掉与
    加上各编一次（test_02 / test_03）。两次编译之间唯一的差别就是那个宏；若门是被别的东西（一个拼错的名字、
    缺一个 include）关上的，加上宏的那一次也会编不过 —— 而它编得过。
    """

    def test_the_pair_of_compiles_differs_by_the_macro_alone(self):
        compile = world()["compile"]
        without = compile.argv(WITNESS_INTERNAL, "pair", macro=False)
        with_macro = compile.argv(WITNESS_INTERNAL, "pair", macro=True)
        self.assertTrue(carries_the_macro(with_macro), with_macro)
        self.assertFalse(carries_the_macro(without), without)
        self.assertEqual(without_the_macro(with_macro), without,
                         "the two compiles differ in more than the macro, so the pair cannot say the macro is what"
                         " stops an outside translation unit")



class TheMacroIsDefinedOnlyForTheLibraryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.entries = [(entry["file"], entry["tokens"]) for entry in world()["entries"]]

    def test_01_the_library_defines_it_and_nobody_else_does(self):
        problems = macro_definition_problems(self.entries)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(self.entries), 50,
                                "only %d translation units are in %s: this reading is walking almost nothing"
                                % (len(self.entries), COMPILE_COMMANDS))
        self.assertGreaterEqual(len(world()["session"]), 2,
                                "only %d session-library translation units were read: the library side of this"
                                " reading would be a single sample" % len(world()["session"]))

    def test_02_a_translation_unit_that_copies_the_macro_is_red_and_named(self):
        doctored = list(self.entries)
        outside = next((index for index, (source, _tokens) in enumerate(doctored)
                        if not is_under(source, SESSION_SRC)), None)
        self.assertIsNotNone(outside, "no translation unit outside the session library was read: this"
                                      " counter-proof has nothing to doctor")
        source, tokens = doctored[outside]
        doctored[outside] = (source, with_the_macro(tokens))
        problems = macro_definition_problems(doctored)
        self.assertTrue(problems, "a translation unit outside the library that also defines %s is still green:"
                                  " the guard is open to whoever copies the flag" % GUARD_MACRO)
        self.assertIn(source, "\n".join(problems), "\n".join(problems))

    def test_03_a_library_translation_unit_without_the_macro_is_red_and_named(self):
        doctored = list(self.entries)
        inside = next((index for index, (source, _tokens) in enumerate(doctored)
                       if is_under(source, SESSION_SRC)), None)
        self.assertIsNotNone(inside, "no session-library translation unit was read: this counter-proof has"
                                     " nothing to doctor")
        source, tokens = doctored[inside]
        doctored[inside] = (source, without_the_macro(tokens))
        problems = macro_definition_problems(doctored)
        self.assertTrue(problems, "a session-library translation unit that no longer defines %s is still green"
                                  % GUARD_MACRO)
        self.assertIn(source, "\n".join(problems), "\n".join(problems))

    def test_04_an_empty_table_is_red(self):
        problems = macro_definition_problems([])
        self.assertTrue(problems, "an empty compile table reads as 'the macro is defined exactly where it"
                                  " belongs': this criterion would be silent about everything")
        self.assertIn(GUARD_MACRO, "\n".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
