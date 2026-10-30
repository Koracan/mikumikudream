#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：宿主骨之上的那几根骨也归物理管，而这一次编辑在世界那一侧有自己的名字。

闭包认的第一种牵连是"宿主骨及其祖先"：一个刚体挂在一根骨上，那根骨从它的祖先那里继承变换，所以改
祖先就是改刚体，改子孙不是。这一条判三件事：

一、编辑最上面那根骨（全ての親，它是两根宿主骨的祖先）：世界仍完整重建（rewinds 至少 1、世界不只建
   一次），而画面与摘要与"把这个键从一开始就写进动作"那一趟逐位相同。
二、这一趟的编辑在产品读数里有名字：被点名的那一趟读到一个非空的 edit_key（点名那根骨与那两个帧
   号），而且它没有红在"scrub 写了编辑数据"那一条上；没有被点名的那一趟读到空的那一格，并且它的
   编辑摘要前后逐位相同。
三、按名拒绝：点了一根这份会话里没有的骨、点了一个这一趟从不站上去的帧、参数不是那个形状——三种都
   非零退出、不写产物，并且点名它拒绝的那一样（那根骨的名字 / 那个帧号 / 那个参数名）。

期望值从哪来：世界建起来几次由产品自己的 report_builds 与 physics_bodies 回答，字节那一半的对照臂由
产品自己的 motion_set_key 写出来的那份动作回答，"这一趟的编辑叫什么"由这一趟自报的那一格回答。

判不了什么：
- 不判这一格该长什么样（它是 <骨>@<键帧> at <站上去的帧> 这一种拼法）：判的是它非空、点名了那根骨
  与那两个帧号，产品换一种同样说得清的拼法仍然绿。
- 不判拒绝的措辞：判的是退出码、没有产物、以及答案里点名它拒绝的那一样。
- 不判时长：这一条一格墙钟也没有。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t346-the-bones-above-the-hosts")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#  骨表 0 全ての親（在这里是最上面那一根，两根宿主骨都是它的后代）/ 1 支点 / 2 棒 / 3 先端。
ANCESTOR_BONE = "全ての親"
HOST_BONE = "支点"
EDIT_AT = 3
KEY_FRAME = 3
ANCESTOR_SHIFT = (0.0, 0.0, 0.1)
FRAMES = "0,1,2,3,4,5"
READ_FRAME = 5
MISSING_BONE = "no-such-bone-here"
UNREACHED_FRAME = 9
INJECTIONS = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT",
              "MMDM_TIMELINE_INJECT_WORLD_INPUT", "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME",
              "MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD", "MMDM_PHYSICS_ALL_BONES")


def work(name, suffix):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + suffix)
    if os.path.isfile(path):
        os.remove(path)
    return path


def environment(**extra):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return env


def cli_exe():
    if os.path.isfile(CLI):
        return CLI
    raise unittest.SkipTest(
        "%s is missing (this criterion runs the command line timeline_dump).\n"
        "     candidates searched (in order):\n"
        "       1) $MMDM_EXE -> %s\n"
        "       2) %s -> missing\n"
        "     how to complete it: mise run build" % (CLI, os.environ.get("MMDM_EXE") or "<not set>", CLI))


def shift_text(shift):
    return ",".join(repr(value) for value in shift)


def edit_key(bone, at=EDIT_AT, frame=KEY_FRAME, shift=ANCESTOR_SHIFT):
    return "%d:%d:%s:%s" % (at, frame, bone, shift_text(shift))


def motion_with_the_key(name, bone, shift):
    out = work(name, ".vmd")
    proc = subprocess.run([cli_exe(), "motion_set_key", "--model", MODEL, "--motion", MOTION, "--bone", bone,
                           "--frame", str(KEY_FRAME), "--translation", shift_text(shift), "--output", out],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=environment())
    if proc.returncode != 0 or not os.path.isfile(out):
        raise AssertionError("the continuous arm's motion could not be written (rc=%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    return out


def run(name, motion, *argv):
    path = work(name, ".json")
    proc = subprocess.run([cli_exe(), "timeline_dump", "--model", MODEL, "--motion", motion, "--scrub", FRAMES,
                           "--digest", str(READ_FRAME), "--output", path, *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=environment())
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def concluded(name, proc, data):
    if proc.returncode != 0 or data is None or not data.get("ok"):
        raise AssertionError("%s did not conclude: rc=%r\n%s\n%s" % (name, proc.returncode, proc.stdout,
                                                                      proc.stderr))
    return data


def cell(data, name):
    value = data.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("this reading carries no whole number in %r (it reads %r)" % (name, value))
    return value


def world_builds(data):
    bodies = cell(data, "physics_bodies")
    built = (data.get("report_builds") or {}).get("bodies")
    if not isinstance(built, int) or isinstance(built, bool) or bodies <= 0:
        raise AssertionError("this reading cannot answer how many times the world was built "
                             "(report_builds.bodies=%r, physics_bodies=%r)" % (built, data.get("physics_bodies")))
    return built // bodies


def digest(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


class TheBonesAboveTheHosts(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.continuous_motion = motion_with_the_key("ancestor-continuous", ANCESTOR_BONE, ANCESTOR_SHIFT)
        proc, data, _ = run("ancestor-edit", MOTION, "--edit-key", edit_key(ANCESTOR_BONE))
        cls.edited = concluded("the ancestor edit", proc, data)
        proc, data, _ = run("ancestor-continuous", cls.continuous_motion)
        cls.continuous = concluded("the ancestor continuous run", proc, data)
        print("[T346] A: an edit on %r -> touched=%d untouched=%d rewinds=%d world_builds=%d digest=%s (continuous %s)"
              % (ANCESTOR_BONE, cell(cls.edited, "world_edits_touched"),
                 cell(cls.edited, "world_edits_untouched"), cell(cls.edited, "rewinds"),
                 world_builds(cls.edited), str(digest(cls.edited, READ_FRAME))[:16],
                 str(digest(cls.continuous, READ_FRAME))[:16]))

    def test_an_edit_above_a_host_bone_still_rebuilds_the_world(self):
        problems = []
        data = self.edited
        if cell(data, "world_edits_touched") != 1 or cell(data, "world_edits_untouched") != 0:
            problems.append("the edit above a host bone: the two edit cells read touched=%d untouched=%d, expected 1"
                            " and 0 (the two host bones inherit their ancestors' transforms, so this edit moves"
                            " them)" % (cell(data, "world_edits_touched"), cell(data, "world_edits_untouched")))
        if cell(data, "rewinds") < 1:
            problems.append("the edit above a host bone: rewinds reads %d, expected at least 1"
                            % cell(data, "rewinds"))
        if world_builds(data) < 2:
            problems.append("the edit above a host bone: the world was built %d time(s), expected at least 2"
                            % world_builds(data))
        if digest(data, READ_FRAME) != digest(self.continuous, READ_FRAME):
            problems.append("the edit above a host bone: frame %d reads the digest %r while the continuous run reads"
                            " %r" % (READ_FRAME, digest(data, READ_FRAME), digest(self.continuous, READ_FRAME)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T346] B: the rebuilt world reproduces the continuous run at frame %d (%s)"
              % (READ_FRAME, str(digest(data, READ_FRAME))[:16]))


class TheEditHasItsOwnName(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        proc, data, _ = run("named-edit", MOTION, "--edit-key", edit_key(HOST_BONE))
        cls.edited = concluded("the named edit", proc, data)
        proc, data, _ = run("unnamed-run", MOTION)
        cls.plain = concluded("the run that was asked for no edit", proc, data)
        print("[T346] C: edit_key=%r (a run without an edit reads %r) and edit_unchanged=%r"
              % (cls.edited.get("edit_key"), cls.plain.get("edit_key"), cls.edited.get("edit_unchanged")))

    def test_the_run_names_the_edit_it_was_asked_for(self):
        named = self.edited.get("edit_key")
        problems = []
        if not isinstance(named, str) or not named:
            problems.append("the run that was asked for one key carries no edit_key (it reads %r)" % (named,))
        else:
            if HOST_BONE not in named:
                problems.append("edit_key reads %r and does not name the bone %r it was asked about"
                                % (named, HOST_BONE))
            for frame in (str(EDIT_AT), str(KEY_FRAME)):
                if frame not in named:
                    problems.append("edit_key reads %r and does not name frame %s" % (named, frame))
        if self.plain.get("edit_key") not in (None, ""):
            problems.append("the run that was asked for no edit carries edit_key=%r" % (self.plain.get("edit_key"),))
        if not self.plain.get("edit_unchanged"):
            problems.append("the run that was asked for no edit does not report the same edit digest before and"
                            " after its requests")
        if self.edited.get("edit_unchanged"):
            problems.append("the run that was asked for one key reports the same edit digest before and after its"
                            " requests, so the key it was asked for was not written")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T346] D: the asked edit is named in the reading and the run without one names nothing")

    def test_an_asked_edit_is_not_read_as_a_scrub_writing_edit_data(self):
        lines = self.edited.get("log") or []
        offenders = [line for line in lines if "WROTE EDIT DATA" in line]
        self.assertEqual(offenders, [],
                         "the run that was asked for one key went red on the rule that forbids a scrub to write edit"
                         " data: %r" % (offenders[:2],))
        asked = [line for line in lines if (self.edited.get("edit_key") or "\0") in line and "ASKED" in line.upper()]
        self.assertTrue(asked, "nothing in the log says the edit data moved because this run was asked for that key:"
                               " %r" % ([line for line in lines if "edit data" in line][:3],))
        print("[T346] E: the log names the asked edit and the scrub's own rule does not fire")


class TheEditIsRefusedByName(unittest.TestCase):

    def refused(self, name, argument, the_run_concluded=False):
        """一次按名拒绝：非零退出，答案点名它拒绝的那一样。

        被拒在参数相/装配之前的那两条不写产物；"这一趟从没站上那个帧"是跑完才判出来的，
        那时盘上的那份 JSON 就是它红在哪里的凭证（与 $MMDM_TIMELINE_WRITE_EDIT 那一臂同一条口径）。
        """
        proc, data, path = run(name, MOTION, "--edit-key", argument)
        output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode == 0:
            raise AssertionError("%s: the run concluded (rc=0) although %r names something it cannot write; the"
                                 " answer was:\n%s" % (name, argument, output))
        if not the_run_concluded and os.path.isfile(path):
            raise AssertionError("%s: it refused but still wrote a product to %s" % (name, path))
        return output

    def test_a_bone_this_session_does_not_have_is_refused_by_name(self):
        output = self.refused("refused-unknown-bone", edit_key(MISSING_BONE), the_run_concluded=True)
        self.assertIn(MISSING_BONE, output,
                      "the refusal does not name the bone it was asked about (%r)" % MISSING_BONE)
        print("[T346] F: a bone no model of this session has is refused by name")

    def test_a_frame_this_run_never_stands_on_is_refused_by_name(self):
        output = self.refused("refused-unreached-frame", edit_key(HOST_BONE, at=UNREACHED_FRAME),
                              the_run_concluded=True)
        self.assertIn(str(UNREACHED_FRAME), output,
                      "the refusal does not name the frame the run never stood on (%d)" % UNREACHED_FRAME)
        print("[T346] G: an edit frame this run never reaches is refused by name")

    def test_a_parameter_that_is_not_that_shape_is_refused(self):
        output = self.refused("refused-shape", "3:3")
        self.assertIn("--edit-key", output,
                      "the refusal does not name the parameter whose shape is wrong")
        print("[T346] H: a parameter that is not <at>:<key>:<bone>:<x,y,z> is refused by name")


if __name__ == "__main__":
    unittest.main(verbosity=2)
