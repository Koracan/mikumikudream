#!/usr/bin/env python3
# SELF-TEST-MODULE: the json_echo operator of build/mmdm.exe -- the case corpus and the CPython judge are the
# test machine's own evidence: what they judge is whether one reading of one text agrees with an independent
# implementation, and the corpus is data a ticket has to be able to flip, not a product behaviour.
"""One JSON case corpus and its judge.

Cases are the bytes of one text. The judge is CPython's json, an implementation that is not ours: an agreed case
must read the same on both sides (or be refused by both), and a stricter row is one this build refuses on purpose,
with a sentence that says where the text breaks.
The product answers through the internal json_echo operator, one call per case, so nothing here reads src/.
"""
import json
import os
import re
import struct
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

MMDM = product_exe.cli()
WORK = tmp_root.tmp_dir("json-corpus")
OPERATOR = "json_echo"

AGREE = "agree"
STRICTER = "stricter"
JUDGED = "judged"
RECORDED = "recorded"

POSITION = re.compile(r"line [0-9]+ column [0-9]+")


def agreed(name, raw):
    return {"name": name, "bytes": raw, "expect": AGREE}


def stricter(name, raw, standing):
    return {"name": name, "bytes": raw, "expect": STRICTER, "standing": standing}


def family(title, cases):
    return {"family": title, "cases": list(cases)}


CORPUS = (
    family("empty document", [
        agreed("empty", b""),
    ]),
    family("whitespace only", [
        agreed("one space", b" "),
        agreed("mixed whitespace", b" \t\r\n "),
    ]),
    family("trailing bytes", [
        agreed("number then number", b"1 2"),
        agreed("object then junk", b"{}x"),
        agreed("array then array", b"[] []"),
        agreed("null then null", b"null null"),
        agreed("trailing whitespace only", b"{} \r\n\t"),
    ]),
    family("byte order mark", [
        agreed("bom before an object", b"\xef\xbb\xbf{}"),
        agreed("bom inside an object", b'{"a":\xef\xbb\xbf1}'),
    ]),
    family("unterminated", [
        agreed("unterminated string", b'"abc'),
        agreed("unterminated escape", b'"\\'),
        agreed("unterminated object", b'{"a":1'),
        agreed("unterminated array", b"[1,2"),
        agreed("unterminated object after a key", b'{"a"'),
        agreed("unterminated object after a colon", b'{"a":'),
    ]),
    family("control characters", [
        agreed("raw unit separator", b'"a\x01b"'),
        agreed("raw tab", b'"a\tb"'),
        agreed("raw line feed", b'"a\nb"'),
        agreed("raw carriage return", b'"a\rb"'),
        agreed("raw record separator", b'{"a":"\x1f"}'),
    ]),
    family("every escape", [
        agreed("the two letter escapes", b'"\\"\\\\\\/\\b\\f\\n\\r\\t"'),
        agreed("the escaped control code points", b'"\\u0000\\u001f"'),
        agreed("an escaped delete character", b'"\\u007f"'),
        agreed("two and three byte code points", b'"\\u00e9\\u4e2d"'),
        agreed("uppercase hex digits", b'"\\u00E9\\u004E"'),
        agreed("an escape outside a string", b"[\\n]"),
        agreed("an unknown escape", b'"\\x"'),
        agreed("a truncated unicode escape", b'"\\u12"'),
        agreed("a unicode escape that is not hex", b'"\\uZZZZ"'),
        agreed("an escaped solidus", b'"\\/"'),
    ]),
    family("surrogate pair and lone surrogate", [
        agreed("paired surrogates", b'"\\ud83d\\ude00"'),
        agreed("uppercase paired surrogates", b'"\\uD83D\\uDE00"'),
        agreed("the lowest paired surrogates", b'"\\uD800\\uDC00"'),
        agreed("the highest paired surrogates", b'"\\uDBFF\\uDFFF"'),
        stricter("lone high surrogate", b'"\\ud83d"', JUDGED),
        stricter("lone low surrogate", b'"\\ude00"', JUDGED),
        stricter("high surrogate then a plain escape", b'"\\ud83d\\u0041"', JUDGED),
    ]),
    family("star plane characters", [
        agreed("raw four byte code point", b'"\xf0\x9f\x98\x80"'),
        agreed("the last code point", b'"\xf4\x8f\xbf\xbf"'),
        agreed("raw three byte code point", b'"\xee\x80\x80"'),
        agreed("raw two byte code point", b'"\xc2\x80"'),
        agreed("star plane in a member name", u'{"\U0001F600":1}'.encode("utf-8")),
        agreed("star plane as a surrogate pair in a member name", b'{"\\ud83d\\ude00":1}'),
    ]),
    family("invalid utf 8", [
        stricter("a lone continuation byte", b'"\x80"', JUDGED),
        stricter("an overlong two byte form", b'"\xc0\xaf"', JUDGED),
        stricter("a truncated three byte form", b'"\xe4\xb8"', JUDGED),
        stricter("a surrogate written as utf 8", b'"\xed\xa0\x80"', JUDGED),
        stricter("a code point past the last one", b'"\xf5\x80\x80\x80"', JUDGED),
        stricter("byte ff inside a string", b'"\xff"', JUDGED),
        stricter("byte ff outside a string", b"\xff", JUDGED),
        stricter("byte fe inside a member name", b'{"\xfe":1}', JUDGED),
    ]),
    family("integers past 64 bits", [
        stricter("two to the sixty third", b"9223372036854775808", JUDGED),
        stricter("one below the smallest", b"-9223372036854775809", JUDGED),
        stricter("thirty digits", b"[123456789012345678901234567890]", JUDGED),
        stricter("an integer past 64 bits beside one that fits", b"[1,18446744073709551616]", JUDGED),
    ]),
    family("numbers past the range of a double", [
        stricter("one e four hundred", b"1e400", JUDGED),
        stricter("negative one e four hundred", b"[-1e400]", JUDGED),
        stricter("one e three hundred nine", b"1e309", JUDGED),
    ]),
    family("deep nesting", [
        agreed("sixty arrays", b"[" * 60 + b"1" + b"]" * 60),
        agreed("sixty objects", b'{"a":' * 60 + b"1" + b"}" * 60),
        stricter("one hundred arrays", b"[" * 100 + b"1" + b"]" * 100, JUDGED),
        stricter("one hundred objects", b'{"a":' * 100 + b"1" + b"}" * 100, JUDGED),
    ]),
    family("duplicate keys", [
        stricter("the same key twice", b'{"a":1,"a":2}', JUDGED),
        stricter("the same key spelled with an escape", b'{"a":1,"\\u0061":2}', JUDGED),
        stricter("the same key in a nested object", b'{"o":{"k":1,"k":2}}', JUDGED),
        stricter("the same key in an array element", b'[{"k":1,"k":2}]', JUDGED),
    ]),
    family("keys that are not strings", [
        agreed("a number key", b"{1:2}"),
        agreed("a null key", b"{null:1}"),
        agreed("a bool key", b"{true:0}"),
        agreed("an array key", b"{[]:0}"),
    ]),
    family("literal prefixes", [
        agreed("truex", b"truex"),
        agreed("tru", b"tru"),
        agreed("nulll", b"nulll"),
        agreed("falsey", b"falsey"),
        agreed("uppercase true", b"TRUE"),
        agreed("a bare n", b"n"),
        agreed("a truncated literal inside an array", b"[tru]"),
        agreed("a truncated literal as a member value", b'{"a":nul}'),
    ]),
    family("number literals", [
        agreed("zero", b"0"),
        agreed("minus zero", b"-0"),
        agreed("minus zero with a fraction", b"-0.0"),
        agreed("a fraction", b"1.0"),
        agreed("an exponent", b"1E+2"),
        agreed("a negative fraction with an exponent", b"-1.5e-3"),
        agreed("half", b"0.5"),
        agreed("the largest integer that fits", b"9223372036854775807"),
        agreed("the smallest integer that fits", b"-9223372036854775808"),
        agreed("the largest finite double", b"1e308"),
        agreed("the smallest normal double", b"2.2250738585072014e-308"),
        agreed("a leading zero", b"01"),
        agreed("a plus sign", b"+1"),
        agreed("a leading dot", b".5"),
        agreed("a trailing dot", b"1."),
        agreed("an exponent with nothing after it", b"1e"),
        agreed("every shape inside one array", b"[0,-1,1.5,1e2,-0.0]"),
    ]),
    family("member order", [
        agreed("out of alphabetical order", b'{"b":1,"a":2,"c":3}'),
        agreed("digit names keep document order", b'{"10":1,"2":2}'),
        agreed("an empty name", b'{"":1," ":2}'),
        agreed("arrays and objects nested", b'{"a":{"b":1},"c":[{"d":null},[],{}]}'),
    ]),
    family("top level scalars", [
        agreed("true", b"true"),
        agreed("false", b"false"),
        agreed("null", b"null"),
        agreed("a string", b'"x"'),
        agreed("an empty string", b'""'),
        agreed("an empty object", b"{}"),
        agreed("an empty array", b"[]"),
        agreed("a raw delete character", b'"\x7f"'),
    ]),
    family("whitespace between tokens", [
        agreed("around every token", b' \t\r\n{ "a" : [ 1 , 2 ] , "b" : { } } \n'),
    ]),
)

CPYTHON_REFUSED = object()


def every_case():
    for group in CORPUS:
        for one in group["cases"]:
            yield one


def cpython_reading(raw):
    """What CPython reads, or its own sentence with the position when it refuses."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return CPYTHON_REFUSED, "not UTF-8 at byte %d (%s)" % (exc.start, exc.reason)
    try:
        return json.loads(text), ""
    except json.JSONDecodeError as exc:
        return CPYTHON_REFUSED, "line %d column %d (char %d): %s" % (exc.lineno, exc.colno, exc.pos, exc.msg)


def cells_of(echo):
    if not isinstance(echo, dict) or not echo:
        return "no cell at all" if isinstance(echo, dict) else repr(echo)
    return "the cells " + ", ".join(sorted(echo))


def a_scalar_difference(echo, wanted, path, kind):
    if not isinstance(echo, dict) or set(echo) != set(wanted):
        return (path, "%s: our reading answers %s" % (kind, cells_of(echo)))
    for key, value in wanted.items():
        ours = echo[key]
        if type(ours) is not type(value) or ours != value:
            return (path, "%s: our reading answers %r, CPython answers %r" % (kind, ours, value))
    return None


def an_array_difference(echo, value, path):
    if not isinstance(echo, dict) or set(echo) != {"elements"} or not isinstance(echo["elements"], list):
        return (path, "an array: our reading answers %s" % cells_of(echo))
    ours = echo["elements"]
    if len(ours) != len(value):
        return (path, "an array: our reading answers %d elements, CPython answers %d" % (len(ours), len(value)))
    for at, (one, other) in enumerate(zip(ours, value)):
        found = a_difference(one, other, "%s[%d]" % (path, at))
        if found is not None:
            return found
    return None


def a_member_name(echo):
    if not isinstance(echo, dict) or set(echo) != {"key", "value"} or not isinstance(echo["key"], str):
        return None
    try:
        return bytes.fromhex(echo["key"])
    except ValueError:
        return None


def an_object_difference(echo, value, path):
    if not isinstance(echo, dict) or set(echo) != {"members"} or not isinstance(echo["members"], list):
        return (path, "an object: our reading answers %s" % cells_of(echo))
    ours = echo["members"]
    if len(ours) != len(value):
        return (path, "an object: our reading answers %d members, CPython answers %d" % (len(ours), len(value)))
    for at, (member, (key, other)) in enumerate(zip(ours, value.items())):
        name = a_member_name(member)
        if name is None:
            return ("%s[%d]" % (path, at), "a member: our reading answers %s" % cells_of(member))
        if name != key.encode("utf-8"):
            return ("%s[%d]" % (path, at),
                    "a member name: our reading answers %r, CPython answers %r" % (name, key))
        found = a_difference(member["value"], other, path + "[%s]" % json.dumps(key, ensure_ascii=False))
        if found is not None:
            return found
    return None


def a_difference(echo, value, path="$"):
    """Our echo against what CPython read: (path, reason) of the first difference, or None."""
    if value is None:
        return a_scalar_difference(echo, {}, path, "null")
    if isinstance(value, bool):
        return a_scalar_difference(echo, {"truth": value}, path, "a bool")
    if isinstance(value, int):
        return a_scalar_difference(echo, {"integer": value}, path, "an integral number")
    if isinstance(value, float):
        if not isinstance(echo, dict) or set(echo) != {"number"} or not isinstance(echo["number"], float):
            return (path, "a number: our reading answers %s" % cells_of(echo))
        # Bit patterns and not ==: -0.0 == 0.0 would hide a sign that a reading has to carry.
        if struct.pack("<d", echo["number"]) != struct.pack("<d", value):
            return (path, "a number: our reading answers %r, CPython answers %r" % (echo["number"], value))
        return None
    if isinstance(value, str):
        return a_scalar_difference(echo, {"bytes": value.encode("utf-8").hex()}, path, "a string")
    if isinstance(value, list):
        return an_array_difference(echo, value, path)
    if isinstance(value, dict):
        return an_object_difference(echo, value, path)
    return (path, "CPython read a %s, which is not a JSON kind" % type(value).__name__)


def a_disagreement(one, readings):
    """One case's judgement: None when it holds, else one sentence naming the case and the position."""
    ours = readings.get(one["name"])
    if ours is None:
        return "case %s: the operator answered nothing for this case" % one["name"]
    if one["expect"] == STRICTER:
        if one["standing"] != JUDGED:
            return None
        if ours["ok"]:
            return "case %s: this row is a judged refusal and our reading takes the text" % one["name"]
        if not POSITION.search(ours["error"]):
            return ("case %s: this row is refused without saying where the text breaks (%s)"
                    % (one["name"], ours["error"]))
        return None
    value, why = cpython_reading(one["bytes"])
    if value is CPYTHON_REFUSED:
        if not ours["ok"]:
            return None
        return "case %s: CPython refuses this text (%s) and our reading takes it" % (one["name"], why)
    if not ours["ok"]:
        return "case %s: CPython reads this text and our reading refuses it (%s)" % (one["name"], ours["error"])
    found = a_difference(ours.get("document"), value)
    if found is not None:
        return "case %s at %s: %s" % (one["name"], found[0], found[1])
    return None


PROBE = """import json
import sys

import mmdm

with open(sys.argv[1], encoding="utf-8") as handle:
    corpus = json.load(handle)

for one in corpus:
    try:
        answer = mmdm.invoke_operator("json_echo", hex=one["hex"])
    except BaseException as exc:
        held = getattr(exc, "result", None)
        error = held.get("error") if isinstance(held, dict) else None
        print(json.dumps({"name": one["name"], "ok": False,
                          "error": error if isinstance(error, str) else str(exc)}))
        continue
    print(json.dumps({"name": one["name"], "ok": True, "error": "",
                      "document": answer["data"]["document"]}))
"""


def a_script(name, text):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def run_the_corpus():
    corpus = a_script("corpus.json", json.dumps(
        [{"name": one["name"], "hex": one["bytes"].hex()} for one in every_case()]))
    proc = subprocess.run([MMDM, "python", a_script("probe.py", PROBE), "--", corpus],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("%s could not run the corpus (rc=%d): %s"
                             % (MMDM, proc.returncode, (proc.stderr or proc.stdout)[-2000:]))
    readings = {}
    for line in (proc.stdout or "").splitlines():
        if line.startswith("{"):
            one = json.loads(line)
            readings[one["name"]] = one
    missing = [one["name"] for one in every_case() if one["name"] not in readings]
    if missing:
        raise AssertionError("the probe answered nothing for %d cases (%s): %s"
                             % (len(missing), ", ".join(missing[:8]), (proc.stderr or "")[-1200:]))
    return readings


class TheCorpusIsWholeTest(unittest.TestCase):

    def test_every_family_holds_cases(self):
        empty = [group["family"] for group in CORPUS if not group["cases"]]
        self.assertEqual([], empty, "these families hold no case at all: %s" % empty)

    def test_every_case_has_a_name_of_its_own(self):
        names = [one["name"] for one in every_case()]
        twice = sorted(set(name for name in names if names.count(name) > 1))
        self.assertEqual([], twice, "these case names are used twice (a reading would stand for two cases): %s" % twice)

    def test_every_stricter_row_says_whether_it_is_judged_yet(self):
        undeclared = [one["name"] for one in every_case()
                      if one["expect"] == STRICTER and one.get("standing") not in (JUDGED, RECORDED)]
        self.assertEqual([], undeclared, "these stricter rows do not say whether they are judged yet: %s" % undeclared)


class TheReadingAgreesWithCpythonTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = run_the_corpus()
        for group in CORPUS:
            judged = len([one for one in group["cases"]
                          if one["expect"] == AGREE or one["standing"] == JUDGED])
            print("[READING] json corpus: %-42s %3d cases (%2d agreed, %2d stricter: %d judged, %d recorded)"
                  % (group["family"], len(group["cases"]),
                     len([one for one in group["cases"] if one["expect"] == AGREE]),
                     len([one for one in group["cases"] if one["expect"] == STRICTER]),
                     judged, len(group["cases"]) - judged))
        recorded = [one["name"] for one in every_case()
                    if one["expect"] == STRICTER and one["standing"] == RECORDED]
        print("[READING] json corpus: %d cases in %d families; recorded, not judged yet: %d%s"
              % (len(list(every_case())), len(CORPUS), len(recorded),
                 (" (" + ", ".join(recorded) + ")") if recorded else ""))

    def test_every_case_reads_the_way_the_judge_reads_it(self):
        for group in CORPUS:
            for one in group["cases"]:
                with self.subTest(family=group["family"], case=one["name"]):
                    said = a_disagreement(one, self.readings)
                    self.assertIsNone(said, said)


class TheOperatorIsAnInternalEntryTest(unittest.TestCase):

    def test_the_table_carries_it_as_an_internal_entry(self):
        proc = subprocess.run([MMDM, "--api-json"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        self.assertEqual(0, proc.returncode, "%s --api-json did not run: %s"
                         % (MMDM, (proc.stderr or proc.stdout)[-1200:]))
        found = [one for one in json.loads(proc.stdout)["operators"] if one["name"] == OPERATOR]
        self.assertEqual(1, len(found), "the table does not carry %s exactly once" % OPERATOR)
        self.assertFalse(found[0]["visible"],
                         "%s answers visible=true: it would enter the package's Python API and become a promise"
                         % OPERATOR)
        self.assertEqual([], found[0]["writes"], "%s writes something" % OPERATOR)


if __name__ == "__main__":
    unittest.main(verbosity=2)
