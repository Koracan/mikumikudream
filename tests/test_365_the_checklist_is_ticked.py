#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The eighteen boxes this batch closed are ticked, and every tick names a ticket that is really resolved.

The checklist is the batch's own bookkeeping: a ticked box claims "this item landed", and the parenthesised
pointer after it claims "and this ticket is where it landed". Both halves are facts a reader can check
without trusting the prose: the box is `[x]`, the line carries a `ticket NN:` pointer, and the file
`issues/NN-*.md` beside it exists with a Status line that reads `resolved`. A tick that points at nothing
(a ticket number written from memory, a ticket that is still claimed) is exactly the thing this criterion
stops: it turns the checklist into a second source of "what landed" that nobody can reconcile.

Two paths are not spelled here, and that is deliberate: the checklist and the ticket directory are found
through git's own index. The checklist is the one tracked file named `performance/checklist.md`; the ticket
directory is the one holding the closing ticket this criterion serves. A tracked text file may not write out
where the process records live -- tests/test_71 judges exactly that, and a criterion is a tracked text file
too. Discovering them keeps that rule intact and gives the two paths one source instead of two: if either
anchor stops being unique, this criterion says so by name instead of silently judging the wrong file.

Why it stays green when the product is written another way: it judges no product at all. It reads the box
marks of the checklist and the Status line of the ticket a pointer names, so any rewrite of the product, any
rewrite of a ticket's Report, and any re-wording of the sentence after the pointer leave every case here
green. The eighteen names are the batch's own data, spelled once, in TICKED.

Counter-proofs (all in memory: no file on disk is touched, and each names the box or the ticket it broke):

- one box un-ticked -> red, naming that box and saying the box is not ticked;
- one box's pointer taken away -> red, naming that box and saying no ticket is named;
- one pointer's ticket set to `claimed` -> red, naming the ticket and the status it reads;
- one pointer at a ticket this tree does not carry -> red, naming the number.

What this cannot judge

- Whether the item really landed. That is each item's own ticket's criteria, and the pointer is the whole of
  what this file can say about it.
- Whether the sentence after the pointer is true: judging words is judging a copy, not a fact.
- The fifty-seven boxes this batch did not do: an unticked one is silent here, on purpose, because "not done
  yet" is not a defect.
- Anything the product does: it opens no source file, runs no binary and reads no built artifact.
"""
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CHECKLIST_SUFFIX = "performance/checklist.md"
CLOSING_TICKET_SUFFIX = "issues/22-the-batch-closes.md"

TICKED = ("A4", "A6", "A8", "A10", "B1", "B4", "B10", "B11", "B12",
          "C1", "C2", "C4", "C5", "E5", "F1", "F2", "G1", "G3")

BOX = re.compile(r"^- \[(?P<mark>[ xX])\] (?P<name>[A-Z]\d+) ")
POINTER = re.compile(r"\uff08\u7968\s*(?P<number>\d{2})\uff1a")
STATUS = re.compile(r"^\*{0,2}Status:\*{0,2}\s*(?P<value>\S+)", re.MULTILINE)
TICKET_NAME = re.compile(r"^(?P<number>\d{2})-.*\.md$")

_LOCATIONS = {}


def tracked_paths(root=ROOT):
    try:
        proc = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    except OSError as exc:
        raise AssertionError("git ls-files could not run in %s (%s): this criterion cannot prove anything blind"
                             % (root, exc))
    if proc.returncode != 0:
        raise AssertionError("git ls-files failed in %s (rc=%d): %s"
                             % (root, proc.returncode, proc.stderr.decode("utf-8", "replace")))
    return [chunk.decode("utf-8", "surrogateescape").replace("\\", "/")
            for chunk in proc.stdout.split(b"\0") if chunk]


def the_one(paths, suffix, what):
    hits = sorted(path for path in paths if path.endswith("/" + suffix))
    if len(hits) != 1:
        raise AssertionError("%s: this tree carries %d tracked path(s) ending with %r, expected exactly one (%s)"
                             % (what, len(hits), "/" + suffix, ", ".join(hits) or "none"))
    return hits[0]


def locations():
    if "value" not in _LOCATIONS:
        paths = tracked_paths()
        checklist = os.path.join(ROOT, the_one(paths, CHECKLIST_SUFFIX, "the checklist").replace("/", os.sep))
        closing = os.path.join(ROOT, the_one(paths, CLOSING_TICKET_SUFFIX,
                                             "the ticket this criterion serves").replace("/", os.sep))
        _LOCATIONS["value"] = (checklist, os.path.dirname(closing))
    return _LOCATIONS["value"]


def checklist_text():
    path, _issues = locations()
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def boxes(text):
    found = {}
    for line in text.splitlines():
        match = BOX.match(line)
        if match:
            found.setdefault(match.group("name"), (match.group("mark"), line))
    return found


def ticket_status(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    match = STATUS.search(text)
    return None if match is None else match.group("value")


def tickets_in(directory):
    readings = {}
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return readings
    for name in names:
        match = TICKET_NAME.match(name)
        if match:
            path = os.path.join(directory, name)
            readings[match.group("number")] = {"path": path, "status": ticket_status(path)}
    return readings


def tickets_on_disk():
    _checklist, issues = locations()
    return tickets_in(issues)


def problems(text, tickets=None):
    if tickets is None:
        tickets = tickets_on_disk()
    found = boxes(text)
    said = []
    for name in TICKED:
        entry = found.get(name)
        if entry is None:
            said.append("the checklist carries no box for %s: this batch closed it, so its box has to be there"
                        % name)
            continue
        mark, line = entry
        if mark not in ("x", "X"):
            said.append("%s: the box reads [%s], expected [x]: this batch closed that item, so its box is"
                        " ticked" % (name, mark))
        pointer = POINTER.search(line)
        if pointer is None:
            said.append("%s: the line after the box names no ticket (no \uff08\u7968 NN\uff1a...\uff09 pointer "
                        "carried by this line): a tick has to say which ticket it landed in" % name)
            continue
        number = pointer.group("number")
        ticket = tickets.get(number)
        if ticket is None or not ticket.get("path"):
            said.append("%s: the pointer names ticket %s and this tree has no issues/%s-*.md: the ticket a tick"
                        " names has to be there" % (name, number, number))
            continue
        status = ticket.get("status")
        if status != "resolved":
            said.append("%s: the pointer names ticket %s and its Status reads %r, expected 'resolved': a tick"
                        " that names an unresolved ticket is a claim nobody has closed"
                        % (name, number, status))
    return said


class TheEighteenBoxesAreTickedTest(unittest.TestCase):

    def test_every_box_this_batch_closed_is_ticked_and_names_a_ticket(self):
        found = boxes(checklist_text())
        missing = [name for name in TICKED if name not in found]
        self.assertEqual(missing, [], "the checklist has no box for %s" % ", ".join(missing))
        unticked = [name for name in TICKED if found[name][0] not in ("x", "X")]
        self.assertEqual(unticked, [], "these boxes are not ticked: %s" % ", ".join(unticked))
        without = [name for name in TICKED if POINTER.search(found[name][1]) is None]
        self.assertEqual(without, [], "these boxes name no ticket: %s" % ", ".join(without))

    def test_every_pointer_names_a_ticket_that_is_there_and_resolved(self):
        said = problems(checklist_text())
        self.assertEqual(said, [], "\n".join(said))

    def test_the_pointers_read_the_tickets_on_this_tree(self):
        found = boxes(checklist_text())
        numbers = sorted(set(POINTER.search(found[name][1]).group("number") for name in TICKED))
        self.assertEqual(len(numbers), len(TICKED),
                         "the eighteen boxes name %d distinct ticket(s), expected one each: %s"
                         % (len(numbers), ", ".join(numbers)))
        on_disk = tickets_on_disk()
        said = ["ticket %s is named by a box and this tree has no issues/%s-*.md" % (number, number)
                for number in numbers if number not in on_disk]
        self.assertEqual(said, [], "\n".join(said))


class TheReadingIsRedWhenATickIsBrokenTest(unittest.TestCase):
    """Each arm breaks one fact in a copy of the reading; the file on disk is never written."""

    def doctored(self, name, replace):
        lines = []
        for line in checklist_text().splitlines(True):
            match = BOX.match(line)
            if match and match.group("name") == name:
                line = replace(line)
            lines.append(line)
        return "".join(lines)

    def test_an_unticked_box_is_red_and_names_it(self):
        text = self.doctored("A6", lambda line: line.replace("- [x] ", "- [ ] ", 1))
        said = problems(text)
        self.assertTrue(any(sentence.startswith("A6:") and "expected [x]" in sentence for sentence in said),
                        "an un-ticked A6 has to be red and name that box; this reading said %r" % (said,))

    def test_a_box_without_a_pointer_is_red_and_names_it(self):
        text = self.doctored("B4", lambda line: line.split("\uff08\u7968")[0].rstrip() + "\n")
        said = problems(text)
        self.assertTrue(any(sentence.startswith("B4:") and "names no ticket" in sentence for sentence in said),
                        "a B4 whose pointer is gone has to be red and name that box; this reading said %r"
                        % (said,))

    def test_a_pointer_to_a_claimed_ticket_is_red_and_names_it(self):
        tickets = tickets_on_disk()
        number = "09"
        self.assertIn(number, tickets, "the reading has to carry ticket %s for this arm to break it" % number)
        broken = dict((key, dict(value)) for key, value in tickets.items())
        broken[number]["status"] = "claimed"
        said = problems(checklist_text(), broken)
        self.assertTrue(any(("ticket %s" % number) in sentence and "'claimed'" in sentence for sentence in said),
                        "a pointer at a claimed ticket has to be red and name it; this reading said %r"
                        % (said,))

    def test_a_pointer_to_a_missing_ticket_is_red_and_names_it(self):
        tickets = tickets_on_disk()
        missing = "97"
        self.assertNotIn(missing, tickets, "this arm needs a ticket number this tree does not carry")
        broken = dict((key, dict(value)) for key, value in tickets.items())
        broken.pop("10", None)
        broken[missing] = {"path": "", "status": "resolved"}
        text = checklist_text().replace("\uff08\u7968 10\uff1a", "\uff08\u7968 %s\uff1a" % missing, 1)
        said = problems(text, broken)
        self.assertTrue(any(("ticket %s" % missing) in sentence and "has no issues/" in sentence
                            for sentence in said),
                        "a pointer at a ticket this tree does not carry has to be red and name it; this"
                        " reading said %r" % (said,))


if __name__ == "__main__":
    unittest.main()
