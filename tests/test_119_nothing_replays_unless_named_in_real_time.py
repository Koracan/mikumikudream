#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""削过（票 20）：删了 3 条。三条反证都是把内存里的读数换一种布局（把 digest 格写成 0、把两臂的 product 拼成
一个、把 upload 批次的 sha 抄成另一臂的）再要求判定函数红：坏法落在判定函数的输入上，不在产品上，删。留下的
那条正控（两个预览交出来的 product 是同一批字节、两臂各自是两套世界）要红，只需让 real-time 预览自己造一份
product（见票 20 的注入表）。若哪天端口把「这条命令重算了多少帧」写成一份独立读数，代价那条可以按那份读数重新立。

票 19 改形过一条（premise_problems 里那一格 edit_digest calls）：
原来判「一次编辑那一括号里点名两次 = 编辑摘要算两次」（#: 一条括号点名两次：两个新版本各算一次是上限，而下限是一次（同一次算出来的那份值可以再交出一次）。
DIGESTS_PER_NAMED_EDIT = 2，恰好）。
改成判「一次点名算一次，但同一版本第二次点名不付钱」：一条括号里两次点名，最多算两次、至少算一次；
另加一条整臂的账「这些点名里至少有一次没付钱」（这一串里上一括号的 after 那一份就是下一括号的 before 那一份）。
为什么不是弱化：旧判据把「2」钉死了，于是「同一版本第二次点名是 O(1)」这个形状在它眼里是红的（票 19 之后实测 1）；
新判据仍抓得住「顺手多算一份」（超过那个上限就红），并且多判了一件旧判据看不见的事——记忆真的命中了。
"""

import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code               # noqa: E402
from door_support import door_script                     # noqa: E402
from ground_truth import require_lamb, require_miku      # noqa: E402
import hashing                                          # noqa: E402
from test_92_control_port import Port                    # noqa: E402

import tmp_root                                          # noqa: E402

TMP = tmp_root.tmp_dir("t119-nothing-replays-unless-named-in-real-time")

EXPORT = "export"
REAL_TIME = "real-time"

REPLAY_PHASE = "evaluation_replay"
DIGEST_PHASE = "edit_digest"
#: 一条括号点名两次：两个新版本各算一次是上限，而下限是一次（同一次算出来的那份值可以再交出去一次）。
#   这一对点名不算：身份是那份值自己的一格。
DIGESTS_PER_NAMING_PAIR = 0
DIGESTS_PER_NEW_VERSION = 0
CALLS_KEY = "calls"
MS_KEY = "ms"
PHASES_READ = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']\n"
STATE_READ = "\nresult = mmdm.invoke_operator('state')['data']\n"

DEPTHS = (6, 300, 600)
BONE = 0
EDIT_COMPONENT = "py"
EDIT_VALUES = (5.0, 7.0, 9.0)

# 一条请求最多等多久：真资产上一条编辑命令是秒级（一次重建加一段重放）
READ_TIMEOUT_S = 900


APPEARANCE_MARK = "T119-APPEARANCE "
EVIDENCE_MARK = "T119-EVIDENCE "
EDIT_WITNESS_MARK = "T119-EDIT-WITNESS "
HEX64 = re.compile(r"^[0-9a-f]{64}$")
PRODUCT_CELLS = ("product_sha256", "product_bytes")


def ran(answer):
    return answer.get("status") == "ok"


def state_of(answer):
    block = answer.get("result")
    return block if isinstance(block, dict) else {}


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]




def reading_of(block, phase):
    if not isinstance(block, dict):
        return None
    reading = block.get(phase)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    ms = reading.get(MS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    if isinstance(ms, bool) or not isinstance(ms, (int, float)):
        return None
    return {CALLS_KEY: calls, MS_KEY: float(ms)}


def phase_delta(before, after, phase):
    was = reading_of(before, phase)
    now = reading_of(after, phase)
    if was is None or now is None:
        return None
    return {CALLS_KEY: now[CALLS_KEY] - was[CALLS_KEY],
            MS_KEY: round(now[MS_KEY] - was[MS_KEY], 6),
            "phase_before": was, "phase_after": now}


def sum_deltas(first, second):
    if first is None or second is None:
        return None
    return {CALLS_KEY: first[CALLS_KEY] + second[CALLS_KEY],
            MS_KEY: round(first[MS_KEY] + second[MS_KEY], 6),
            "phase_before": first["phase_before"], "phase_after": second["phase_after"]}


def phase_text(phase, reading):
    if reading is None:
        return "%s: no reading at all (the phase is not in the answer)" % phase
    return "%s: calls=%s ms=%s" % (phase, reading[CALLS_KEY], reading[MS_KEY])


def two_readings_text(phase, reading, what):
    if reading is None:
        return "%s (%s): no reading at all (the phase is not in the answer)" % (phase, what)
    return ("%s (%s): the reading before said calls=%s ms=%s and after it said calls=%s ms=%s"
            % (phase, what, reading["phase_before"][CALLS_KEY], reading["phase_before"][MS_KEY],
               reading["phase_after"][CALLS_KEY], reading["phase_after"][MS_KEY]))




def step_ms(step):
    reading = step.get("replay")
    return None if reading is None else float(reading[MS_KEY])


def product_identity_problems(label, arm_a, arm_b):
    problems = []
    for name, arm in (("the arm opened in the real-time preview", arm_a),
                      ("the arm opened in the export preview", arm_b)):
        if arm.get("preview") != arm.get("declared"):
            problems.append("%s: %s did not land in the copy it declared (it declared %r and the session reads"
                            " %r), so the product below was not named in that copy"
                            % (label, name, arm.get("declared"), arm.get("preview")))
        sha = arm.get("product_sha256")
        if not HEX64.match(str(sha or "")):
            problems.append("%s: %s reports no product sha256 (%r)" % (label, name, sha))
        if int(arm.get("product_bytes") or 0) <= 0:
            problems.append("%s: %s reports %r bytes of product (an empty product is not a product)"
                            % (label, name, arm.get("product_bytes")))
    if arm_a.get("declared") == arm_b.get("declared"):
        problems.append("%s: the two arms declare the same copy (%r): this is not the comparison of the two"
                        " previews" % (label, arm_a.get("declared")))
    for cell in PRODUCT_CELLS:
        left = arm_a.get(cell)
        right = arm_b.get(cell)
        if left != right:
            problems.append("%s: %s differs between the two arms: the arm opened in the real-time preview reads"
                            " %r while the arm opened in the export preview reads %r - the real-time preview"
                            " produces nothing of its own, what is delivered is this edit data's product"
                            % (label, cell, left, right))
    return problems


def two_worlds_problems(label, arm_a, arm_b):
    problems = []
    pair = (("the arm opened in the real-time preview", str(arm_a.get("own_appearance") or "")),
            ("the arm opened in the export preview", str(arm_b.get("own_appearance") or "")))
    for name, value in pair:
        if not HEX64.match(value):
            problems.append("%s: %s reports no appearance identity (%r)" % (label, name, value))
    if pair[0][1] and pair[0][1] == pair[1][1]:
        problems.append("%s: the two arms hand over the very same batch of bytes (%s) at frame %s after the"
                        " same string of commands: the two previews are not two worlds here, so 'the product is"
                        " the same' would not say anything"
                        % (label, pair[0][1][:16], arm_a.get("own_frame")))
    return problems


def premise_problems(label, arm):
    problems = []
    if arm.get("preview") != arm.get("declared"):
        problems.append("%s: the session reads preview=%r while this arm declared %r"
                        % (label, arm.get("preview"), arm.get("declared")))
    if arm.get("has_model") is not True or arm.get("has_motion") is not True:
        problems.append("%s: the session carries no model/motion, so there is nothing to edit: %s"
                        % (label, fold(json.dumps(arm.get("opened") or {}, sort_keys=True))))
    for step in arm.get("steps") or []:
        edit = step.get("edit") or {}
        if not edit.get("ok"):
            problems.append("%s: the edit command at frame %s did not run: %s"
                            % (label, step.get("frame"), fold(edit.get("problem") or "")))
        digest = edit.get("digest")
        calls = None if digest is None else digest.get(CALLS_KEY)
        if not isinstance(calls, int) or isinstance(calls, bool) or not (
                DIGESTS_PER_NEW_VERSION <= calls <= DIGESTS_PER_NAMING_PAIR):
            problems.append("%s: the edit request at frame %s computed the edit-data digest %r time(s); this"
                            " bracket names that digest twice (before and after its edit), so one version is"
                            " computed once and a version this session has already answered costs nothing"
                            " (expected %d..%d, got %r): %s"
                            % (label, step.get("frame"), calls, DIGESTS_PER_NEW_VERSION,
                               DIGESTS_PER_NAMING_PAIR, calls,
                               two_readings_text(DIGEST_PHASE, digest,
                                                 "the edit at frame %s" % step.get("frame"))))
        witness = step.get("witness") or []
        values = [str((entry or {}).get("digest_value") or "") for entry in witness]
        undo_before = witness[0].get("undo_depth") if len(witness) == 2 else None
        undo = witness[1].get("undo_depth") if len(witness) == 2 else None
        if len(values) != 2 or not all(HEX64.match(value) for value in values):
            problems.append("%s: the two digests this criterion named around the edit at frame %s are not two"
                            " sha256 values (%r): without them there is nothing to hold the product's own"
                            " ledger against" % (label, step.get("frame"), values))
        elif values[0] == values[1]:
            problems.append("%s: the two digests this criterion named around the edit at frame %s are EQUAL"
                            " (%s): the edit changed nothing, so this step is not an edit"
                            % (label, step.get("frame"), values[0][:16]))
        if undo_before is None or undo is None:
            problems.append("%s: the edit at frame %s carries no undo depth on one of the two sides (%r ->"
                            " %r)" % (label, step.get("frame"), undo_before, undo))
        elif int(undo) <= int(undo_before):
            problems.append("%s: the edit at frame %s produced no undo step (depth %r -> %r): it changed"
                            " nothing" % (label, step.get("frame"), undo_before, undo))
        if step.get("cursor") != step.get("frame"):
            problems.append("%s: the read after the edit at frame %s answered for frame %r"
                            % (label, step.get("frame"), step.get("cursor")))
        if step.get("world_frame") != step.get("frame"):
            problems.append("%s: after the read the cursor stands on frame %r while the world stands on %r:"
                            " this criterion compares the frames the world already stands on"
                            % (label, step.get("cursor"), step.get("world_frame")))
        if not HEX64.match(str(step.get("appearance") or "")):
            problems.append("%s: the read after the edit at frame %s answered no upload identityint (%r)"
                            % (label, step.get("frame"), step.get("appearance")))
    problems += memory_problems(label, arm)
    return problems


def memory_problems(label, arm):
    """整条臂的账：这些点名里至少有一次是从记忆里答的（同一版本被点名两次，第二次是 O(1)）。"""
    namings = 0
    paid = 0
    for step in arm.get("steps") or []:
        digest = ((step.get("edit") or {}).get("digest")) or {}
        calls = digest.get(CALLS_KEY)
        namings += 2
        if isinstance(calls, int) and not isinstance(calls, bool):
            paid += calls
    if not namings:
        return ["%s: this arm names the edit-data digest nowhere, so 'it was remembered once' is not observed"
                % label]
    if paid >= namings:
        return ["%s: this arm's %d naming(s) of the edit-data digest paid %d computation(s) in all; a version this"
                " session has already answered costs nothing when it is named again, so at least one of them has"
                " to come out of the memory (expected fewer than %d, got %d)"
                % (label, namings, paid, namings, paid)]
    return []




def appearance_request():
    return "import json\nprint(%r + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))" % APPEARANCE_MARK


def evidence_request():
    return "import json\nprint(%r + json.dumps(mmdm.invoke_operator('evidence')['data'], sort_keys=True))" % EVIDENCE_MARK


def edit_witness_request():
    return ("import json\ndigested = mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None', preview='None')['data']\n"
            "print(%r + json.dumps({'digest_value': digested['digest_value'],\n"
            "                       'undo_depth': mmdm.invoke_operator('state')['data']['undo_depth']}, sort_keys=True))"
            % EDIT_WITNESS_MARK)


def entries(preview):
    plan = [{"kind": "declare", "frame": DEPTHS[0],
             "lines": door_script(require_miku(), require_lamb()).splitlines() + [
        #   这一条判的是两个预览是两个世界：物理得真的在走（离屏宿主出生的档位是 none）。
        "mmdm.invoke_operator('switch_physics', on='on')['data']",
        "mmdm.invoke_operator('set_preview', name=%r)['data']" % preview,
        "mmdm.invoke_operator('select_bone', index=%d)['data']" % BONE,
        "mmdm.invoke_operator('set_frame', frame=%d)['data']" % DEPTHS[0],
        #   打开工程换掉的是项目层：手里那一张跟着旧层走掉了，要一张画面就点名 flush（与窗口上同一条规矩）。
        "mmdm.invoke_operator('flush')['data']",
        appearance_request(),
    ]}]
    for index, depth in enumerate(DEPTHS):
        if index:
            plan.append({"kind": "cursor", "frame": depth,
                         "lines": ["mmdm.invoke_operator('set_frame', frame=%d)['data']" % depth]})
            plan.append({"kind": "reach", "frame": depth, "lines": [appearance_request()]})
        plan.append({"kind": "edit", "frame": depth,
                     "lines": [edit_witness_request(),
                               "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUES[index]),
                               edit_witness_request()]})
        plan.append({"kind": "read", "frame": depth, "lines": [appearance_request()]})
    plan.append({"kind": "evidence", "frame": DEPTHS[-1], "lines": [evidence_request()]})
    return plan


def script_text(preview):
    lines = ["# T119: the same small script in both previews - only the declared copy differs",
             "import mmdm", "import json"]
    for entry in entries(preview):
        lines += entry["lines"]
    return "\n".join(lines) + "\n"


def named_of(text, mark):
    for line in (text or "").splitlines():
        if line.startswith(mark):
            try:
                return json.loads(line[len(mark):])
            except ValueError:
                return None
    return None


def named_all(text, mark):
    out = []
    for line in (text or "").splitlines():
        if line.startswith(mark):
            try:
                out.append(json.loads(line[len(mark):]))
            except ValueError:
                out.append(None)
    return out


class Arm(object):

    def __init__(self, preview):
        self.preview = preview
        self.label = "t119-%s" % preview.replace("-", "")
        self.port = Port(label=self.label)
        if self.port.port is None:
            raise AssertionError("the %s arm opened no control port at all: %s"
                                 % (preview, fold("\n".join(self.port.lines))))
        self.rows = []

    def run(self, lines):
        before = self.phases()
        answer = run_code(self.port.port, "import mmdm\n" + "\n".join(lines) + "\n" + STATE_READ)
        after = self.phases()
        row = {"kind": None, "frame": None, "lines": list(lines), "ok": ran(answer),
               "state": state_of(answer), "text": answer.get("stdout") or "",
               "replay": phase_delta(before, after, REPLAY_PHASE),
               "digest": phase_delta(before, after, DIGEST_PHASE)}
        if not row["ok"]:
            row["problem"] = fold(json.dumps({"message": answer.get("message"),
                                              "stderr": answer.get("stderr")}))
        self.rows.append(row)
        return row

    def phases(self):
        block = run_code(self.port.port, PHASES_READ).get("result")
        return block if isinstance(block, dict) else {}

    def close(self):
        self.port.close()


def run_arm(preview):
    os.makedirs(TMP, exist_ok=True)
    arm = Arm(preview)
    try:
        text = script_text(preview)
        script = os.path.join(TMP, "the-same-small-script-%s.py" % preview.replace("-", ""))
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        report = {"declared": preview, "script": script,
                  "script_sha256": hashing.sha256_bytes(text.encode("utf-8")),
                  "script_lines": len(text.splitlines()),
                  "rows": [], "steps": []}
        pending_edit = None
        for entry in entries(preview):
            row = arm.run(entry["lines"])
            row["kind"] = entry["kind"]
            row["frame"] = entry["frame"]
            report["rows"].append(row)
            if entry["kind"] == "declare":
                report["opened"] = row["state"]
            if entry["kind"] == "edit":
                pending_edit = row
                row["witness"] = named_all(row["text"], EDIT_WITNESS_MARK)
            if entry["kind"] == "read":
                report["steps"].append({
                    "frame": entry["frame"], "edit": pending_edit, "read": row,
                    "witness": (pending_edit or {}).get("witness"),
                    "replay": sum_deltas(pending_edit.get("replay"), row.get("replay")),
                    "cursor": row["state"].get("frame"),
                    "world_frame": row["state"].get("world_frame"),
                    "appearance": (named_of(row["text"], APPEARANCE_MARK) or {}).get("upload_batch_sha256"),
                })
        opened = report.get("opened") or {}
        evidence = named_of([row for row in report["rows"] if row["kind"] == "evidence"][0]["text"],
                            EVIDENCE_MARK) or {}
        report.update({"preview": opened.get("preview"), "has_model": opened.get("has_model"),
                       "has_motion": opened.get("has_motion"), "undo_depth": opened.get("undo_depth"),
                       "end_frame": opened.get("end_frame"), "evidence": evidence,
                       "product_bytes": evidence.get("product_bytes"),
                       "product_sha256": evidence.get("product_sha256")})
        report["own_appearance"] = report["steps"][0].get("appearance") if report["steps"] else None
        report["own_frame"] = report["steps"][0].get("frame") if report["steps"] else None
        report["window_lines"] = arm.port.lines[-5:]
        return report
    finally:
        arm.close()


class TheSmallScriptInTheTwoPreviewsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.real_time = run_arm(REAL_TIME)
        cls.export = run_arm(EXPORT)
        broken = [row.get("problem") for arm in (cls.real_time, cls.export) for row in arm["rows"]
                  if not row["ok"]]
        assert not broken, "an arm did not run its script: %s" % fold(json.dumps(broken))
        print("[T119] premise: one and the same %d-line small script in two copies (only the declared copy"
              " differs), the real fixtures %s / %s, the frames %s"
              % (cls.real_time["script_lines"], os.path.basename(require_miku()),
                 os.path.basename(require_lamb()), list(DEPTHS)))
        for arm in (cls.real_time, cls.export):
            print("[T119] arm %-9s script %s (%d lines)  session: preview=%s has_model=%s frame=%s"
                  " world_frame=%s end_frame=%s"
                  % (arm["declared"], arm["script_sha256"][:12], arm["script_lines"], arm["preview"],
                     arm["has_model"], (arm["opened"] or {}).get("frame"),
                     (arm["opened"] or {}).get("world_frame"), arm["end_frame"]))
            for row in arm["rows"]:
                print("[T119]   %-8s frame %-5s ok=%-5s %s"
                      % (row["kind"], row["frame"], row["ok"],
                         two_readings_text(REPLAY_PHASE, row["replay"],
                                           "the %s request" % row["kind"])))
            for step in arm["steps"]:
                print("[T119]   step frame %-5s edit+read = calls=%s ms=%s   (before the edit %s | after the"
                      " read %s)"
                      % (step["frame"], (step["replay"] or {}).get(CALLS_KEY), step_ms(step),
                         phase_text(REPLAY_PHASE, (step["replay"] or {}).get("phase_before")),
                         phase_text(REPLAY_PHASE, (step["replay"] or {}).get("phase_after"))))
            print("[T119] arm %-9s own appearance at frame %s: %s   product: sha256=%s bytes=%s"
                  % (arm["declared"], arm["own_frame"], str(arm["own_appearance"])[:16],
                     str(arm["product_sha256"])[:16], arm["product_bytes"]))
            for step in arm["steps"]:
                witness = step.get("witness") or []
                print("[T119]   the two digests this criterion named around the edit at frame %s: %s -> %s"
                      " (edit_digest calls=%r)"
                      % (step["frame"],
                         str((witness[0] if witness else {}).get("digest_value"))[:16],
                         str((witness[1] if len(witness) == 2 else {}).get("digest_value"))[:16],
                         ((step.get("edit") or {}).get("digest") or {}).get(CALLS_KEY)))


    def test_the_premise_is_the_two_declared_copies_and_commands_that_really_edited(self):
        problems = premise_problems("the real-time arm", self.real_time)
        problems += premise_problems("the export arm", self.export)
        if self.real_time["declared"] == self.export["declared"]:
            problems.append("the two arms declare the same copy (%r)" % self.real_time["declared"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(self.real_time["script_sha256"], self.export["script_sha256"],
                            "the two arms ran the very same script text, so the one line that says which copy"
                            " they are looking at did not take part: %s" % self.real_time["script_sha256"])
        for arm in (self.real_time, self.export):
            self.assertEqual(len(arm["steps"]), len(DEPTHS),
                             "the %s arm carried %d step(s) instead of %d (one edit per frame)"
                             % (arm["declared"], len(arm["steps"]), len(DEPTHS)))


    def test_the_real_time_arm_reports_the_same_product_as_the_all_export_run(self):
        problems = product_identity_problems("the two arms", self.real_time, self.export)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.real_time["product_sha256"], self.export["product_sha256"])

    def test_the_two_arms_really_are_two_worlds(self):
        problems = two_worlds_problems("the two arms", self.real_time, self.export)
        self.assertEqual(problems, [], "\n".join(problems))



if __name__ == "__main__":
    unittest.main(verbosity=2)
