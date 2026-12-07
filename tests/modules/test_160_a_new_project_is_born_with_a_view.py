#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A new project is born with a view: the second document of one process stands where it begins.

Two documents are built the same way in one process - new_project, add_model, open_motion, physics off - and
the first one is left standing on frame 45. The new project that starts the second one hands the session a view
born again: the cursor on the frame the new document begins at and the preview this run is born with. The
second import therefore lands its motion where it is written (shift_frames 0), and frame 45 of the second
document is frame 45 of the first, bone for bone.
"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe                                                     # noqa: E402
import tmp_root                                                        # noqa: E402

TMP = tmp_root.tmp_dir("t158-a-new-project-is-born-with-a-view")
MMDM = product_exe.cli()
MODEL = os.path.join(ROOT, "assets", "fixtures", "chain-hang.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "chain-hang.vmd")
#: 第一份文档停在这一帧：链的后半段走了这么远，两份文档落在不同的源时间上差约 0.72。
STOP = 45
#: 没有窗口的一跑出生在导出那一套预览上。
BIRTH_PREVIEW = "export"
MARK = "[T158] "

SCRIPT = """
import json
import os
import sys

import mmdm

MODEL, MOTION, STOP, WORK, MARK = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def dump(name):
    path = os.path.join(WORK, name + ".jsonl")
    return path, call("dump_bones", output=path)


out = {}
out["first"] = {}
out["first"]["new"] = call("new_project")
out["first"]["add"] = call("add_model", path=MODEL)
out["first"]["select"] = call("select_row", row="model:0")
out["first"]["motion"] = call("open_motion", path=MOTION)
out["first"]["physics"] = call("switch_physics", on=False)
out["first"]["stop"] = call("set_frame", frame=STOP)
out["first"]["state"] = call("state")
out["first"]["path"], out["first"]["dump"] = dump("first")

out["second"] = {}
out["second"]["new"] = call("new_project")
out["second"]["state_born"] = call("state")
out["second"]["add"] = call("add_model", path=MODEL)
out["second"]["select"] = call("select_row", row="model:0")
out["second"]["motion"] = call("open_motion", path=MOTION)
out["second"]["physics"] = call("switch_physics", on=False)
out["second"]["stop"] = call("set_frame", frame=STOP)
out["second"]["state"] = call("state")
out["second"]["path"], out["second"]["dump"] = dump("second")
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def poses_of(path):
    rows = {}
    for line in read_bytes(path).decode("utf-8").splitlines():
        row = json.loads(line)
        rows[row["bone"]] = [float(value) for value in row["m"]]
    return rows


def widest(one, two):
    worst = (None, None)
    for bone in sorted(set(one) & set(two)):
        where = max(abs(a - b) for a, b in zip(one[bone], two[bone]))
        if worst[0] is None or where > worst[0]:
            worst = (where, bone)
    return worst


_RUN = {}


def the_read():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    work = os.path.join(TMP, "work")
    for stale in os.listdir(TMP):
        path = os.path.join(TMP, stale)
        if os.path.isfile(path):
            os.remove(path)
    if not os.path.isdir(work):
        os.makedirs(work)
    script = os.path.join(TMP, "the-two-documents.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", script, "--", MODEL, MOTION, str(STOP), work, MARK], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the script printed no reading line: %s"
                             % fold((done.stdout or "") + (done.stderr or "")))
    read = {"answer": report,
            "first": poses_of(report["first"]["path"]),
            "second": poses_of(report["second"]["path"]),
            "first_bytes": read_bytes(report["first"]["path"]),
            "second_bytes": read_bytes(report["second"]["path"])}
    _RUN["run"] = read
    return read


def call_problems(read):
    problems = []
    for tag in ("first", "second"):
        for name in ("new", "add", "select", "motion", "physics", "stop", "dump"):
            answer = read["answer"][tag][name]
            if answer.get("ok") is not True:
                problems.append("the %s document could not %s: %s"
                                % (tag, name, fold(str(answer.get("text") or answer.get("error")))))
    return problems


def born_view_problems(read):
    problems = call_problems(read)
    if problems:
        return problems
    born = (read["answer"]["second"]["state_born"].get("data") or {})
    stopped = (read["answer"]["first"]["state"].get("data") or {})
    if stopped.get("frame") != STOP:
        problems.append("the first document stands on frame %r, while it was placed on %d: this criterion has no"
                        " document to inherit a cursor from" % (stopped.get("frame"), STOP))
    if born.get("start_frame") != 0:
        problems.append("the new document begins at frame %r, while a document this run makes begins at 0"
                        % (born.get("start_frame"),))
    if born.get("frame") != born.get("start_frame"):
        problems.append("the new document begins at frame %r yet the session stands on frame %r: the view was not"
                        " born again" % (born.get("start_frame"), born.get("frame")))
    if born.get("preview") != BIRTH_PREVIEW:
        problems.append("the new document is born on preview %r, while this run has no window and is born on %r"
                        % (born.get("preview"), BIRTH_PREVIEW))
    return problems


def same_frames_problems(read):
    problems = call_problems(read)
    if problems:
        return problems
    for tag in ("first", "second"):
        shift = (read["answer"][tag]["motion"].get("data") or {}).get("shift_frames")
        if shift != 0:
            problems.append("the motion of the %s document landed %r frame(s) away from where it is written, while"
                            " the cursor of a document born with its own view stands on the start frame"
                            % (tag, shift))
    if read["first_bytes"] == read["second_bytes"]:
        return problems
    where, bone = widest(read["first"], read["second"])
    problems.append("frame %d of the two documents differs (widest gap %.9g on %r): the two are one scene built"
                    " twice in one process" % (STOP, where or 0.0, bone))
    return problems


class ANewProjectIsBornWithAViewTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_the_new_document_stands_where_it_begins(self):
        problems = born_view_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        born = self.read["answer"]["second"]["state_born"]["data"]
        print("[T158] born: frame=%r start_frame=%r preview=%r (the document before it stood on frame %r)"
              % (born.get("frame"), born.get("start_frame"), born.get("preview"),
                 (self.read["answer"]["first"]["state"].get("data") or {}).get("frame")))

    def test_the_second_document_imports_where_the_motion_is_written(self):
        problems = same_frames_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        shifts = [(read_tag, (self.read["answer"][read_tag]["motion"].get("data") or {}).get("shift_frames"))
                  for read_tag in ("first", "second")]
        print("[T158] shift_frames=%r at frame %d over %d bone(s)" % (shifts, STOP, len(self.read["second"])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
