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
四、同一帧上改一根骨之后立刻读：那一帧不再判成命中，装配拿到的六格等于"编辑之后从头跑到那一帧"的那一份，
   并且与编辑之前那一份不同（否则这一条判的是空气）。
五、反证（产品级）：`$MMDM_TIMELINE_CACHE_CORRUPT=stale-pose` 让命中交回旧的驻留姿态（改前那一版命中
   什么都不做），第一条与二条必红并点名是那几格动了；同一份判据在不注入时是绿的。

另外一条反证沿用既有的 `$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`：它把上一帧那一条连身份一起当成这一帧的，
所以那一条由 `cache_mismatch` 当场点名（test_15 判）。

判不了什么

- 不判缓存省下的墙钟：这一族只数次数（evaluations / world_replayed）。
- 不判缓存的内存上限：这一批按帧号索引、一条也不挤出去，代价写在票面的"判不了什么"里。
- 不判世界重放被省掉：命中不推世界，但那不省掉世界——它是票 09 的另一半。
"""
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

# 这一份动作到第 620 帧：退回来的那一段有一百帧深，够看出"重放计数不涨"
BACK = 500
DEEP = 600
NEXT = 601
EDIT_FRAME = 5
EDIT_WRITE = 3

POSE_CELLS = ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256", "normal_sha256", "pose_sha256",
              "digest")
CACHE_CORRUPT = "MMDM_TIMELINE_CACHE_CORRUPT"
WRITE_EDIT = "MMDM_TIMELINE_WRITE_EDIT"
INJECTIONS = (CACHE_CORRUPT, "MMDM_TIMELINE_TIME_BASE", WRITE_EDIT, "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT", "MMDM_PHYSICS_NO_INERTIA_UPDATE",
              "MMDM_PHYSICS_SNAPSHOT_NUDGE", "MMDM_MODEL_COUNTS_FROM_THE_BATCH")
STALE_POSE_ARM = "stale-pose"
STALE_ENTRY_ARM = "stale-entry"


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
    """同一帧上改一根骨之后立刻读：那一帧不再判成命中，拿到的是编辑之后那一份姿态。"""

    @classmethod
    def setUpClass(cls):
        simple = {"model": EDIT_MODEL, "motion": EDIT_MOTION}
        cls.proc_plain, cls.plain = timeline_dump("edit-plain", "--scrub",
                                                  "%d,%d,%d" % (EDIT_FRAME, EDIT_WRITE, EDIT_FRAME),
                                                  "--digest", str(EDIT_FRAME), **simple)
        cls.proc_edit, cls.edit = timeline_dump("edit-read", "--scrub",
                                                "%d,%d,%d" % (EDIT_FRAME, EDIT_WRITE, EDIT_FRAME),
                                                "--digest", str(EDIT_FRAME), env={WRITE_EDIT: str(EDIT_WRITE)},
                                                **simple)
        #   同一条路、同一份注入，只把缓存关掉：这一臂是"编辑之后那一帧该长什么样"的答案本身。
        cls.proc_off, cls.off = timeline_dump("edit-off", "--scrub",
                                              "%d,%d,%d" % (EDIT_FRAME, EDIT_WRITE, EDIT_FRAME), "--no-frame-cache",
                                              "--digest", str(EDIT_FRAME), env={WRITE_EDIT: str(EDIT_WRITE)},
                                              **simple)
        cls.proc_stale, cls.stale = timeline_dump("edit-stale", "--scrub",
                                                  "%d,%d,%d" % (EDIT_FRAME, EDIT_WRITE, EDIT_FRAME),
                                                  "--digest", str(EDIT_FRAME),
                                                  env={WRITE_EDIT: str(EDIT_WRITE), CACHE_CORRUPT: STALE_ENTRY_ARM},
                                                  **simple)
        #   写了一个键的那两臂是红的（产品自己把"切帧写了编辑数据"报成失败）—— 那是注入自己的账，记下它，
        #   读数照读：这一条判的是那一帧的姿态，不是这一次跑得干不干净。
        for label, proc, data in (("the run that wrote nothing", cls.proc_plain, cls.plain),
                                  ("the run that wrote a key", cls.proc_edit, cls.edit),
                                  ("the same walk with the cache off", cls.proc_off, cls.off),
                                  ("the injected run", cls.proc_stale, cls.stale)):
            if data is None or proc.returncode not in (0, 1):
                raise AssertionError("%s did not run (rc=%s): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))
        for label, data in (("the run that wrote a key", cls.edit), ("the run with the cache off", cls.off)):
            if not any(WRITE_EDIT in line and "TEST INJECTION" in line for line in data.get("log") or []):
                raise AssertionError("%s did not carry the injection's own line, so it is not the run this"
                                     " criterion means: %r" % (label, (data.get("log") or [])[:2]))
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

    def test_the_counter_proof_answers_with_the_pose_from_before_the_edit(self):
        injected = sample_at(self.stale, EDIT_FRAME)
        self.assertEqual(injected.get("cache"), "hit",
                         "the injection did not take effect: the frame the edit data moved under was not answered"
                         " from the entry - %s" % fold(json.dumps(injected))[:600])
        before = sample_at(self.plain, EDIT_FRAME)
        moved = moved_cells(pose_cells(injected), pose_cells(sample_at(self.edit, EDIT_FRAME)))
        self.assertTrue(moved,
                        "an entry the edit data moved under still answers the frame the edit produced, so the"
                        " criterion above is blind to it: %s" % cells_text(pose_cells(injected)))
        print("[T297] the injected read moved %r" % (moved,))
        self.assertEqual(moved_cells(pose_cells(injected), pose_cells(before)), [],
                         "the injected read does not answer the frame as it was before the edit, so it is not the"
                         " counter-proof this criterion means: %s vs %s"
                         % (cells_text(pose_cells(injected)), cells_text(pose_cells(before))))

    def test_the_edit_really_moved_the_bytes_of_that_frame(self):
        plain = sample_at(self.plain, EDIT_FRAME)
        edited = sample_at(self.edit, EDIT_FRAME)
        self.assertNotEqual(pose_cells(plain), pose_cells(edited),
                            "the key the injection wrote did not change frame %d at all, so the criterion above"
                            " compares two identical frames and judges nothing: %s"
                            % (EDIT_FRAME, cells_text(pose_cells(edited))))
        self.assertNotEqual(sample_at(self.plain, EDIT_FRAME)["edit_identity"],
                            edited["edit_identity"],
                            "the edit did not move the frame's identity: the cache would still call the old entry"
                            " the same one")


class TheCounterProofTest(unittest.TestCase):
    """产品级反证：命中直接返回旧的驻留姿态（改前那一版命中什么都不做）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.data = timeline_dump("counter-proof", "--scrub", "%d,%d,%d" % (BACK, DEEP, BACK),
                                           "--digest", str(BACK), env={CACHE_CORRUPT: STALE_POSE_ARM})
        cls.proc_control, cls.control = timeline_dump("counter-proof-control", "--scrub",
                                                      "%d,%d,%d" % (BACK, DEEP, BACK), "--digest", str(BACK))
        for label, proc, data in (("the injected run", cls.proc, cls.data),
                                  ("the control", cls.proc_control, cls.control)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%s): %s\n%s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr),
                                        fold(json.dumps(data))[:600]))
        print("[T297] the injected hit: %s | the control hit: %s"
              % (cells_text(pose_cells(sample_at(cls.data, BACK))),
                 cells_text(pose_cells(sample_at(cls.control, BACK)))))

    def test_the_injection_is_loud(self):
        self.assertTrue(any(CACHE_CORRUPT in line and STALE_POSE_ARM in line and "TEST INJECTION" in line
                            for line in self.data.get("log") or []),
                        "no line named that this is a test injection while the injection was in effect: %r"
                        % (self.data.get("log") or [])[-3:])

    def test_the_control_arm_is_green(self):
        hit = sample_at(self.control, BACK)
        self.assertEqual(hit.get("cache"), "hit", hit)
        self.assertEqual(moved_cells(pose_cells(hit), pose_cells(sample_at(self.control, BACK, 0))), [],
                         "the un-injected hit already answers with another frame: %s vs %s"
                         % (cells_text(pose_cells(hit)), cells_text(pose_cells(sample_at(self.control, BACK, 0)))))

    def test_the_injected_hit_answers_another_frames_picture(self):
        injected = pose_cells(sample_at(self.data, BACK))
        control = pose_cells(sample_at(self.control, BACK))
        moved = moved_cells(injected, control)
        self.assertTrue(moved,
                        "a hit that returns the pose the session still holds answers the frame itself any more, so"
                        " the criterion above is blind to it: %s" % cells_text(injected))
        print("[T297] the counter-proof moved %r" % (moved,))
        self.assertIn("vertex_sha256", moved,
                      "the counter-proof did not move the skinned vertices (it moved %r): 'the hit hands back the"
                      " old pose' has to show in the picture" % (moved,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
