#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：帧缓存的条目存的是那一帧的姿态与蒙皮，退回到算过的帧时画面与摘要直接来自缓存。

判的只有产品自报的读数与产品的退出码：一条命中的缓存条目，交出来的六格（骨 / 世界 / 局部 / 顶点 / 法线 /
姿态水印）与"从起始帧连续跑到那一帧"逐位相同；命中不推世界、也不假装世界站在那里；把缓存关掉逐位相同；
同一帧上写了一个键之后再读，拿到的是编辑之后那一份。

五条判据：

一、命中交回的那几格就是那一帧自己的：与"直接跑到那一帧"以及同一趟里第一次到那一帧逐位相同（六份流 + 合并）。
二、命中之后世界停在别处，而读数说得出来：帧号是退回来的那一帧、世界那一格是它真正站着的那一帧、
   "世界站在这一帧上"为假；下一个缓存答不了的帧才让世界跑过去。
三、`--no-frame-cache` 与开着缓存逐位相同（缓存只是加速：它不改一个字节），缓存那一格自己说它是 off。
四、同一帧上写一根骨之后立刻读：那一帧不再判成命中，装配拿到的六格等于"编辑之后从头跑到那一帧"的那一份，
   并且与编辑之前那一份不同（否则这一条判的是空气）。那一笔键由产品自己的门写下去（`--edit-key`，
   它在自报里印一行 "THIS RUN WAS ASKED FOR ONE KEY"）。
五、反证（改答案里的值）：把命中的那几格换成**另一帧**交出来的那几格（"命中交回别处的画面"那个形状），
   第一条的判词必红并点名动过的流；把编辑之后那一帧换成编辑之前那一份，第四条必红。

判不了什么

- 不判缓存省下的墙钟：这一族只数次数（evaluations / world_replayed）。
- 不判缓存的内存上限：这一批按帧号索引、一条也不挤出去，代价写在票面的"判不了什么"里。
- 不判世界重放被省掉：命中不推世界，但那不省掉世界——它是票 09 的另一半。
"""
import copy
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t297-the-frame-cache-keeps-the-frame")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "content-rich.vmd")
EDIT_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
EDIT_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)

# 这一份动作到第 620 帧：退回来的那一段有一百帧深，够看出"重放计数不涨"
BACK = 500
DEEP = 600
NEXT = 601
EDIT_FRAME = 5
EDIT_WRITE = 3
#   写下去的那一笔键：站在第 EDIT_WRITE 帧上写第 EDIT_WRITE 帧的键（骨表 0 全ての親 / 1 支点 / 2 棒 / 3 先端）。
EDITED_BONE = "\u652f\u70b9"
EDIT_SHIFT = "0.1,0.2,0.3"
EDIT_KEY = "%d:%d:%s:%s" % (EDIT_WRITE, EDIT_WRITE, EDITED_BONE, EDIT_SHIFT)
ONE_KEY_LINE = "THIS RUN WAS ASKED FOR ONE KEY"

POSE_CELLS = ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256", "normal_sha256", "pose_sha256",
              "digest")


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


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


def run_cli(*argv, **kwargs):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in (kwargs.pop("env", None) or {}).items():
        env[name] = value
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def timeline_dump(name, *argv, **kwargs):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    model = kwargs.pop("model", MODEL)
    motion = kwargs.pop("motion", MOTION)
    proc = run_cli("timeline_dump", "--output", path, "--model", model, "--motion", motion, *argv,
                   env=kwargs.pop("env", None))
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def sample_at(data, frame, nth=-1):
    hits = [sample for sample in data.get("requests") or [] if sample.get("frame") == frame]
    return hits[nth] if hits else {}


def pose_cells(sample):
    return {name: (sample.get("frames") or {}).get(name) for name in POSE_CELLS}


def digest_of(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


def moved_cells(left, right):
    return [name for name in POSE_CELLS if left.get(name) != right.get(name)]


def cells_text(cells):
    return json.dumps({name: str(cells.get(name))[:16] for name in POSE_CELLS}, sort_keys=True)


class TheCachedFrameIsTheFrameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc_straight, cls.straight = timeline_dump("straight", "--scrub", str(BACK), "--digest", str(BACK))
        cls.proc_cached, cls.cached = timeline_dump("cached", "--scrub", "%d,%d,%d" % (BACK, DEEP, BACK),
                                                    "--digest", str(BACK))
        cls.proc_off, cls.off = timeline_dump("off", "--scrub", "%d,%d,%d" % (BACK, DEEP, BACK), "--no-frame-cache",
                                              "--digest", str(BACK))
        cls.proc_next, cls.next = timeline_dump("next", "--scrub", "%d,%d,%d,%d" % (BACK, DEEP, BACK, NEXT),
                                                "--digest", str(BACK))
        for label, proc, data in (("the straight run", cls.proc_straight, cls.straight),
                                  ("the cached run", cls.proc_cached, cls.cached),
                                  ("the run with the cache off", cls.proc_off, cls.off),
                                  ("the run that walks on", cls.proc_next, cls.next)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%s): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))
            if not data.get("ok"):
                raise AssertionError("%s did not hold up: %s" % (label, fold(data.get("error"))))
        print("[T297] the cached run: evaluations=%d hits=%d replayed=%d | the run with the cache off:"
              " evaluations=%d replayed=%d"
              % (cls.cached["evaluations"], cls.cached["cache_hits"], cls.cached["world_replayed_frames"],
                 cls.off["evaluations"], cls.off["world_replayed_frames"]))
        for sample in cls.cached["requests"]:
            print("[T297]   frame %-5s cache=%-4s world=%s->%s stands=%-5s replayed=%-3s %s"
                  % (sample["frame"], sample["cache"], sample["world_frame_before"], sample["world_frame_after"],
                     sample.get("world_stands_on_the_frame"), sample["world_replayed"],
                     cells_text(pose_cells(sample))))

    def test_the_hit_is_really_a_hit_and_the_last_request_of_the_walk(self):
        last = self.cached["requests"][-1]
        self.assertEqual(last["frame"], BACK, last)
        self.assertEqual(last["cache"], "hit",
                         "the last request of %d,%d,%d is not answered from the cache: %s"
                         % (BACK, DEEP, BACK, fold(json.dumps(last))[:600]))
        self.assertEqual(last["cached_frame"], BACK,
                         "the hit does not name the frame it answers: %r" % (last.get("cached_frame"),))
        self.assertGreaterEqual(self.cached["cache_hits"], 1, self.cached.get("log"))
        self.assertLess(self.cached["evaluations"], self.off["evaluations"],
                        "the hit saved no evaluation at all (%s vs %s): nothing was answered from the cache"
                        % (self.cached["evaluations"], self.off["evaluations"]))

    def test_the_hit_hands_over_the_frame_itself_bit_for_bit(self):
        hit = pose_cells(sample_at(self.cached, BACK))
        first = pose_cells(sample_at(self.cached, BACK, 0))
        straight = pose_cells(sample_at(self.straight, BACK))
        moved = moved_cells(hit, straight)
        self.assertEqual(moved, [],
                         "the frame the cache handed back is not the frame of a continuous run: the cell(s) %s"
                         " differ\n hit      %s\n straight %s" % (moved, cells_text(hit), cells_text(straight)))
        self.assertEqual(moved_cells(hit, first), [],
                         "the same frame came out differently the second time it was reached: %s vs %s"
                         % (cells_text(first), cells_text(hit)))
        for name in POSE_CELLS:
            self.assertTrue(hit.get(name), "the hit carries nothing in the %r cell: %r" % (name, hit))
        self.assertEqual(digest_of(self.cached, BACK), digest_of(self.straight, BACK),
                         "the named digest of the cached frame is not the digest of the same frame reached"
                         " directly (%r vs %r)" % (digest_of(self.cached, BACK), digest_of(self.straight, BACK)))
        self.assertEqual(digest_of(self.cached, BACK), digest_of(self.off, BACK),
                         "the digest of the cached frame differs from the run with the cache off (%r vs %r)"
                         % (digest_of(self.cached, BACK), digest_of(self.off, BACK)))
        self.assertEqual(sample_at(self.cached, BACK)["pose_sha256"], sample_at(self.straight, BACK)["pose_sha256"],
                         "the hit's pose watermark is not the frame's own")

    def test_the_hit_leaves_the_world_where_it_stands_and_says_so(self):
        hit = sample_at(self.cached, BACK)
        self.assertEqual(hit["frame"], BACK, hit)
        self.assertEqual(hit["world_frame_after"], DEEP,
                         "the cache hit moved the world (it stands at %r, expected %r): a cached frame is answered"
                         " without running the world" % (hit["world_frame_after"], DEEP))
        self.assertIs(hit.get("world_stands_on_the_frame"), False,
                      "the hit claims the world stands on the frame it answered, while the world is on another"
                      " frame: %s" % fold(json.dumps(hit))[:600])
        self.assertEqual(hit["world_replayed"], 0,
                         "a hit replayed %r frame(s) of the world: %s" % (hit["world_replayed"], hit))
        direct = sample_at(self.straight, BACK)
        self.assertIs(direct.get("world_stands_on_the_frame"), True,
                      "the continuous run does not say the world stands on the frame it produced: %r" % (direct,))
        uncached = sample_at(self.off, BACK)
        self.assertIs(uncached.get("world_stands_on_the_frame"), True,
                      "the run with the cache off does not run the world to the frame it answers: %r" % (uncached,))
        self.assertEqual(uncached["world_frame_after"], BACK, uncached)

    def test_the_next_frame_the_cache_cannot_answer_runs_the_world(self):
        on = sample_at(self.next, NEXT)
        self.assertEqual(on["frame"], NEXT, on)
        self.assertNotEqual(on["cache"], "hit", "a frame no run ever computed is answered from the cache: %r" % (on,))
        self.assertEqual(on["world_frame_after"], NEXT, on)
        self.assertIs(on.get("world_stands_on_the_frame"), True,
                      "the request that could not be answered from the cache left the world elsewhere: %r" % (on,))
        self.assertGreater(on["evaluations"], sample_at(self.next, BACK)["evaluations"],
                           "walking on to frame %d evaluated nothing: the world did not run" % NEXT)


class TheCacheOffChangesNoByteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc_on, cls.on = timeline_dump("bit-on", "--scrub", "%d,%d,%d" % (BACK, DEEP, BACK),
                                            "--digest", str(BACK))
        cls.proc_off, cls.off = timeline_dump("bit-off", "--scrub", "%d,%d,%d" % (BACK, DEEP, BACK),
                                              "--no-frame-cache", "--digest", str(BACK))
        for label, proc in (("the cached run", cls.proc_on), ("the run with the cache off", cls.proc_off)):
            if proc.returncode != 0:
                raise AssertionError("%s did not run (rc=%s): %s" % (label, proc.returncode, fold(proc.stdout)))

    def test_the_cells_and_the_bytes_are_the_same_with_and_without_the_cache(self):
        problems = []
        left = self.on["requests"]
        right = self.off["requests"]
        if len(left) != len(right):
            problems.append("the two runs carry %d and %d request(s)" % (len(left), len(right)))
        for one, other in zip(left, right):
            if one["frame"] != other["frame"]:
                problems.append("the two runs walked different frames (%r vs %r)" % (one["frame"], other["frame"]))
                continue
            if one["frame_identity"] != other["frame_identity"]:
                problems.append("frame %d: the identity differs (%r vs %r)"
                                % (one["frame"], one["frame_identity"], other["frame_identity"]))
            moved = moved_cells(pose_cells(one), pose_cells(other))
            if moved:
                problems.append("frame %d: the cell(s) %s differ between the cached run and the run with the cache"
                                " off\n on  %s\n off %s"
                                % (one["frame"], moved, cells_text(pose_cells(one)), cells_text(pose_cells(other))))
            if one["pose_sha256"] != other["pose_sha256"]:
                problems.append("frame %d: the pose watermark differs (%r vs %r)"
                                % (one["frame"], one["pose_sha256"], other["pose_sha256"]))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual([sample["cache"] for sample in right], ["off"] * len(right),
                         "turning the cache off does not report itself in the cache cell: %r"
                         % ([sample["cache"] for sample in right],))
        self.assertEqual(self.on["named_digests"], self.off["named_digests"],
                         "the named digests of the two runs differ: %r vs %r"
                         % (self.on["named_digests"], self.off["named_digests"]))
        self.assertEqual(self.on["frame_cache"], True, self.on)
        self.assertEqual(self.off["frame_cache"], False, self.off)


class TheEditUnderTheCacheTest(unittest.TestCase):
    """同一帧上写一根骨之后立刻读：那一帧不再判成命中，拿到的是编辑之后那一份姿态。"""

    @classmethod
    def setUpClass(cls):
        simple = {"model": EDIT_MODEL, "motion": EDIT_MOTION}
        steps = "%d,%d,%d" % (EDIT_FRAME, EDIT_WRITE, EDIT_FRAME)
        cls.proc_plain, cls.plain = timeline_dump("edit-plain", "--scrub", steps, "--digest", str(EDIT_FRAME),
                                                  **simple)
        cls.proc_edit, cls.edit = timeline_dump("edit-read", "--scrub", steps, "--digest", str(EDIT_FRAME),
                                                "--edit-key", EDIT_KEY, **simple)
        #   同一条路、同一个键，只把缓存关掉：这一臂是"编辑之后那一帧该长什么样"的答案本身。
        cls.proc_off, cls.off = timeline_dump("edit-off", "--scrub", steps, "--no-frame-cache",
                                              "--digest", str(EDIT_FRAME), "--edit-key", EDIT_KEY, **simple)
        for label, proc, data in (("the run that wrote nothing", cls.proc_plain, cls.plain),
                                  ("the run that wrote a key", cls.proc_edit, cls.edit),
                                  ("the same walk with the cache off", cls.proc_off, cls.off)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%s): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))
        for label, data in (("the run that wrote a key", cls.edit), ("the run with the cache off", cls.off)):
            if not any(ONE_KEY_LINE in line for line in data.get("log") or []):
                raise AssertionError("%s did not carry the product's own line about the key it was asked for, so it"
                                     " is not the run this criterion means: %r" % (label, (data.get("log") or [])[:2]))
        print("[T297] the edit: before it %s | after it %s | the same walk with the cache off %s"
              % (cells_text(pose_cells(sample_at(cls.plain, EDIT_FRAME))),
                 cells_text(pose_cells(sample_at(cls.edit, EDIT_FRAME))),
                 cells_text(pose_cells(sample_at(cls.off, EDIT_FRAME)))))

    def test_the_frame_read_after_the_edit_is_the_edited_frame(self):
        edited = sample_at(self.edit, EDIT_FRAME)
        self.assertNotEqual(edited.get("cache"), "hit",
                            "the frame read after a key was written on it was answered from the cache: the entry"
                            " was made from the edit data BEFORE that write - %s" % fold(json.dumps(edited))[:600])
        self.assertEqual(edited["frame"], EDIT_FRAME, edited)
        off = sample_at(self.off, EDIT_FRAME)
        moved = moved_cells(pose_cells(edited), pose_cells(off))
        self.assertEqual(moved, [],
                         "the frame read after the edit is not the frame the same walk with the cache off"
                         " produces: the cell(s) %s differ"
                         "\n after the edit %s\n the edit's own run %s"
                         % (moved, cells_text(pose_cells(edited)), cells_text(pose_cells(off))))
        self.assertEqual(digest_of(self.edit, EDIT_FRAME), digest_of(self.off, EDIT_FRAME),
                         "the named digest of the frame read after the edit is not the digest the same walk"
                         " produces with the cache off (%r vs %r)"
                         % (digest_of(self.edit, EDIT_FRAME), digest_of(self.off, EDIT_FRAME)))

    def test_a_reading_that_answers_from_before_the_edit_is_red(self):
        doctored = copy.deepcopy(self.edit)
        victim = sample_at(doctored, EDIT_FRAME)
        before = sample_at(self.plain, EDIT_FRAME, 0)
        self.assertTrue(pose_cells(before), "the run that wrote nothing carries no picture for frame %d, so there is"
                                            " nothing to put in place of the edited one" % EDIT_FRAME)
        victim["frames"] = copy.deepcopy(before["frames"])
        moved = moved_cells(pose_cells(victim), pose_cells(sample_at(self.off, EDIT_FRAME)))
        self.assertTrue(moved, "a hit that answers with the picture from before the edit is still judged as the"
                               " edited frame: %s" % cells_text(pose_cells(victim)))
        self.assertIn("vertex_sha256", moved,
                      "the red does not name the skinned vertices (it moved %r): 'the entry is the pre-edit one'"
                      " has to show in the picture" % (moved,))
        print("[T297] the pre-edit entry moved %r" % (moved,))

    def test_the_edit_really_moved_the_bytes_of_that_frame(self):
        plain = sample_at(self.plain, EDIT_FRAME)
        edited = sample_at(self.edit, EDIT_FRAME)
        self.assertNotEqual(pose_cells(plain), pose_cells(edited),
                            "the key this run was asked for did not change frame %d at all, so the criterion above"
                            " compares two identical frames and judges nothing: %s"
                            % (EDIT_FRAME, cells_text(pose_cells(edited))))
        self.assertNotEqual(sample_at(self.plain, EDIT_FRAME)["edit_identity"],
                            edited["edit_identity"],
                            "the edit did not move the frame's identity: the cache would still call the old entry"
                            " the same one")


class TheHitThatHandsOverAnotherFrameTest(unittest.TestCase):
    """一二的独立反证：把命中交回的那几格换成另一帧的，第一条必红。"""

    @classmethod
    def setUpClass(cls):
        cls.proc_straight, cls.straight = timeline_dump("counter-straight", "--scrub", str(BACK),
                                                        "--digest", str(BACK))
        #   另一帧那几格也在这一趟里：命中的反证要拿"别处的画面"换进来，别处得先有画面。
        cls.proc_cached, cls.cached = timeline_dump("counter-cached", "--scrub", "%d,%d,%d" % (BACK, DEEP, BACK),
                                                    "--digest", "%d,%d" % (BACK, DEEP))
        for label, proc, data in (("the cached run", cls.proc_cached, cls.cached),
                                  ("the straight run", cls.proc_straight, cls.straight)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%s): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))

    def test_the_control_hit_answers_the_frame_itself(self):
        hit = pose_cells(sample_at(self.cached, BACK))
        self.assertEqual(sample_at(self.cached, BACK).get("cache"), "hit",
                         "this run carries no hit to counter-prove: %r" % (sample_at(self.cached, BACK),))
        self.assertEqual(moved_cells(hit, pose_cells(sample_at(self.straight, BACK))), [],
                         "the un-doctored hit already answers with another frame: %s"
                         % cells_text(hit))

    def test_a_hit_that_answers_another_frames_picture_is_red(self):
        doctored = copy.deepcopy(self.cached)
        victim = sample_at(doctored, BACK)
        elsewhere = sample_at(doctored, DEEP)
        self.assertTrue(pose_cells(elsewhere), "this run carries no picture for frame %d, so there is nothing to put"
                                               " in the hit's place" % DEEP)
        victim["frames"] = copy.deepcopy(elsewhere["frames"])
        moved = moved_cells(pose_cells(victim), pose_cells(sample_at(self.cached, BACK)))
        self.assertTrue(moved, "a hit that returns another frame's picture is still judged as the frame itself, so"
                               " the criterion above is blind to it: %s" % cells_text(pose_cells(victim)))
        self.assertIn("vertex_sha256", moved,
                      "the counter-proof did not move the skinned vertices (it moved %r): 'the hit hands back"
                      " another frame' has to show in the picture" % (moved,))
        print("[T297] a hit answering frame %d moved %r" % (DEEP, moved))


if __name__ == "__main__":
    unittest.main(verbosity=2)
