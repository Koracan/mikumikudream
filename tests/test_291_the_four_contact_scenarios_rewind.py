#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：带非零冲量接触点的四类样机上，快照后退与"从起始帧连续跑到那一帧"逐位相同。

这四类正是"销毁重建再灌状态"那条路会不同的场景（0032 的归因），所以它们也是"世界对象留在内存里"这条决定的
判据所在：单摆、钉住链、物理写回、两模型碰撞对。判的是点名摘要里的骨世界矩阵（world 那一份）与姿态水印，
外加世界自己那几格账。两模型碰撞对没有新的样机字节：那两份模型的样子由产品自己的存盘加一段文本拼出来
（与 test_248 同法），不新增 assets。

判不了什么：不判这四类之外的场景，不判接触点冲量本身（快照里那一份由 test_290 的两条反证各判一半），
不判超过一条快照间隔之外的规模。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t291-the-four-contact-scenarios")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

END_FRAME = 120
TAIL_FROM = 95
BACKWARDS_TO = 90
FORWARD_TO = 100

PAIR_FROM = 22
PAIR_BACK_TO = 20
PAIR_TO = 25

CONTACT_SCENARIOS = ("single-joint-pendulum", "chain-pinned", "deform-after-physics", "collision-pair")

INJECT_ENV = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT",
              "MMDM_TIMELINE_WORLD_INPUT_FROM_ENV", "MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME",
              "MMDM_PHYSICS_NO_INERTIA_UPDATE", "MMDM_PHYSICS_SNAPSHOT_NUDGE")


def cli_exe():
    explicit = os.environ.get("MMDM_EXE")
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$MMDM_EXE was given explicitly but it is not a file: %s (an explicit value that"
                             " points at nothing is a red)" % explicit)
    if os.path.isfile(CLI):
        return CLI
    raise unittest.SkipTest(
        "%s is missing (this criterion runs the command line timeline_dump).\n"
        "     candidates searched (in order):\n"
        "       1) $MMDM_EXE -> %s\n"
        "       2) %s -> missing\n"
        "     how to complete it: mise run build" % (CLI, "<not set>", CLI))


def run_cli(*argv):
    env = dict(os.environ)
    for name in INJECT_ENV:
        env.pop(name, None)
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def timeline_dump(name, *argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def model_arm(name, fixture, *argv):
    return timeline_dump(name, "--model", os.path.join(FIXTURES, fixture + ".pmx"),
                         "--motion", os.path.join(FIXTURES, fixture + ".vmd"), *argv)


def digest_of(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


def sample_at(data, frame):
    for sample in data.get("requests") or []:
        if sample.get("frame") == frame:
            return sample
    return {}


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def model_segments(path):
    """工程文件 scene.models 数组里每一个模型对象的字节切片（按花括号深度切，字符串里的括号不算）。"""
    text = read_text(path)
    marker = '"models": ['
    at = text.find(marker)
    if at < 0:
        raise AssertionError("the project file %s has no scene.models array" % path)
    out = []
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for pos in range(at + len(marker), len(text)):
        ch = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = pos
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(text[start:pos + 1])
        elif ch == "]" and depth == 0:
            break
    return out


IDENTITY = re.compile(r'"identity": (\d+)')


def two_model_project(name):
    """产品自己存下的一份单模型工程里复制出第二份模型（换引用、换实例平移、换身份）：不新增样机字节。"""
    os.makedirs(TMP, exist_ok=True)
    one = os.path.join(TMP, name + "-one.json")
    if os.path.isfile(one):
        os.remove(one)
    proc, _ = timeline_dump(name + "-save", "--model", os.path.join(FIXTURES, "collision-pair.pmx"),
                            "--motion", os.path.join(FIXTURES, "collision-pair.vmd"),
                            "--scrub", "0", "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("the one-model project this criterion's setup needs was not written:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    segments = model_segments(one)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (one, len(segments)))
    second = segments[0].replace("collision-pair.pmx", "collision-pair.b.pmx", 1)
    second = second.replace('"translation": [0, 0, 0]', '"translation": [2, 0, 0]', 1)
    found = IDENTITY.search(second)
    if found is not None:
        second = second[:found.start(1)] + "2" + second[found.end(1):]
    if second == segments[0]:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two models apart")
    text = read_text(one)
    end = text.index(segments[0]) + len(segments[0])
    two = os.path.join(TMP, name + "-two.json")
    with open(two, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return two


class TheFourContactScenariosTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = {}
        for fixture in CONTACT_SCENARIOS:
            straight_proc, straight = model_arm(fixture + "-straight", fixture, "--end", str(END_FRAME),
                                                "--scrub", str(FORWARD_TO), "--digest", str(FORWARD_TO))
            rewind_proc, rewind = model_arm(fixture + "-rewind", fixture, "--end", str(END_FRAME),
                                            "--no-frame-cache", "--scrub",
                                            "%d,%d,%d" % (TAIL_FROM, BACKWARDS_TO, FORWARD_TO),
                                            "--digest", str(FORWARD_TO))
            for label, proc, data in ((fixture + " continuous", straight_proc, straight),
                                      (fixture + " rewind", rewind_proc, rewind)):
                if proc.returncode != 0 or data is None or not data.get("ok"):
                    raise AssertionError("%s did not conclude: rc=%r\n%s\n%s"
                                         % (label, proc.returncode, proc.stdout, proc.stderr))
            cls.arms[fixture] = (straight, rewind)
            print("[T291] %-22s straight digest %s | rewind digest %s | restored=%s replayed=%s rewinds=%d"
                  % (fixture, str(digest_of(straight, FORWARD_TO))[:16],
                     str(digest_of(rewind, FORWARD_TO))[:16],
                     [s.get("world_restored_frame") for s in rewind["requests"]],
                     [s.get("world_replayed") for s in rewind["requests"]], rewind["rewinds"]))

    def test_the_two_model_collision_pair_rewinds_bit_for_bit(self):
        project = two_model_project("collision-pair")
        straight_proc, straight = timeline_dump("collision-pair-two-straight", "--project-load", project,
                                                "--scrub", str(PAIR_TO), "--digest", str(PAIR_TO))
        rewind_proc, rewind = timeline_dump("collision-pair-two-rewind", "--project-load", project,
                                            "--scrub", "%d,%d,%d" % (PAIR_FROM, PAIR_BACK_TO, PAIR_TO),
                                            "--digest", str(PAIR_TO))
        for label, proc, data in (("the two-model continuous run", straight_proc, straight),
                                  ("the two-model rewind", rewind_proc, rewind)):
            if proc.returncode != 0 or data is None or not data.get("ok"):
                raise AssertionError("%s did not conclude: rc=%r\n%s\n%s"
                                     % (label, proc.returncode, proc.stdout, proc.stderr))
        self.assertEqual(straight["instances"], 2,
                         "the setup project does not hold two model instances: %r" % (straight["instances"],))
        self.assertEqual(rewind["instances"], 2, rewind["instances"])
        back = sample_at(rewind, PAIR_BACK_TO)
        print("[T291] the two-model collision pair: restored=%r replayed=%r rewinds=%d digest %s vs %s"
              % (back.get("world_restored_frame"), back.get("world_replayed"), rewind["rewinds"],
                 str(digest_of(rewind, PAIR_TO))[:16], str(digest_of(straight, PAIR_TO))[:16]))
        self.assertEqual(rewind["rewinds"], 0, rewind.get("log"))
        self.assertGreaterEqual(back.get("world_restored_frame"), 0,
                                "the two-model rewind named no snapshot: %r" % (back,))
        self.assertEqual(back["world_restored_frame"] + back["world_replayed"], PAIR_BACK_TO, back)
        self.assertEqual(digest_of(rewind, PAIR_TO), digest_of(straight, PAIR_TO),
                         "the two-model collision pair replayed another world than the continuous run "
                         "(the digest covers the bone world matrices of both instances)")
        self.assertEqual(sample_at(rewind, PAIR_TO)["pose_sha256"], sample_at(straight, PAIR_TO)["pose_sha256"])
        self.assertFalse(sample_at(rewind, PAIR_TO)["frame_mismatch"], "the same frame came out with another pose")

    def test_every_contact_scenario_lands_on_the_frame_of_the_continuous_run(self):
        problems = []
        for fixture in CONTACT_SCENARIOS:
            straight, rewind = self.arms[fixture]
            back = sample_at(rewind, BACKWARDS_TO)
            landed = sample_at(rewind, FORWARD_TO)
            if rewind["rewinds"] != 0:
                problems.append("%s: the backwards scrub discarded the world (%d rebuild(s))"
                                % (fixture, rewind["rewinds"]))
            if back.get("world_restored_frame") is None or back["world_restored_frame"] < 0:
                problems.append("%s: the rewind named no snapshot (%r)" % (fixture, back))
            else:
                if back["world_restored_frame"] + back["world_replayed"] != BACKWARDS_TO:
                    problems.append("%s: the replay did not start right after the snapshot (%r)"
                                    % (fixture, back))
                if back["world_replayed"] > rewind["world_snapshot_interval"]:
                    problems.append("%s: the replayed tail is longer than one snapshot interval (%r)"
                                    % (fixture, back))
            if digest_of(rewind, FORWARD_TO) != digest_of(straight, FORWARD_TO):
                problems.append("%s: the frame the rewind landed on is not the continuous run's frame"
                                " (digest %s vs %s)"
                                % (fixture, str(digest_of(rewind, FORWARD_TO))[:16],
                                   str(digest_of(straight, FORWARD_TO))[:16]))
            if landed.get("pose_sha256") != sample_at(straight, FORWARD_TO).get("pose_sha256"):
                problems.append("%s: the pose watermark of that frame differs from the continuous run's" % fixture)
            for cell in ("world_inputs_digest", "world_steps", "world_steps_at_frame_begin", "world_substeps",
                         "physics_advanced"):
                if landed.get(cell) != sample_at(straight, FORWARD_TO).get(cell):
                    problems.append("%s: %s reads %r while the continuous run reads %r"
                                    % (fixture, cell, landed.get(cell),
                                       sample_at(straight, FORWARD_TO).get(cell)))
            if landed.get("frame_mismatch"):
                problems.append("%s: the same frame came out with another pose watermark after the rewind"
                                % fixture)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
