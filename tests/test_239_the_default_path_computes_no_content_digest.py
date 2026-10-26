#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：每个求值过的帧不再算一次全模型内容摘要。

判的是三件事，全部只读产品自报的读数（不起窗口：命令行的 timeline_dump 与无窗口宿主各是一条产品面）：

* 默认路径（播放、切帧、一次手势）这一趟算的内容摘要份数是 0；
* 点名求摘要时值仍然是改动之前那个值（那一格 sha256 是改动之前从产品上读到的，写死在 PINNED 里）；
* 帧缓存与"这一帧变没变"改由身份回答：同一帧再来一次拿回同一个身份与同一个姿态水印，缓存命中交回的
  也是那一帧自己的身份。

四条用例的坏法（反证）在各条的说明里点名：把 digest_frame 放回 go_to（本票删掉的那一行）会让 A、B、D 红；
把 PINNED 换掉一个十六进制位会让 B 红；把缓存注入成 off-by-one 会让 C 红。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
import tmp_root                                              # noqa: E402

TMP = tmp_root.tmp_dir("t239-digests-on-demand")

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = "assets/fixtures/single-joint-pendulum.pmx"
MOTION = "assets/fixtures/single-joint-pendulum.vmd"

# 点名求的那一帧，与改动之前从产品上读到的那一枚 sha256：同一份资产、同一份动作、同一帧。
# 改动之前的两条读数（timeline_dump 的 frames.digest 与 digest --scope frame 的 digest_value）逐字相同，
# 所以这一枚既是"点名的值"，也是"帧摘要退出默认路径之前的字节"。
NAMED_FRAME = 5
NAMED_FRAME_DIGEST = "b2e147853ad13e572e2397ff4a6ec1966157cd59e6a41f34c0845397b8ac410c"
# 同一份资产另一帧：证明这一枚判的是内容（两帧的字节不同），不是一条写死的常数。
OTHER_FRAME = 6
OTHER_FRAME_DIGEST = "5b7c6231d8c0177ceb1cfabce8b5102e6325ff16dfcff5bea30e1cac8275b4ac"
# 姿态水印（改动之前这一帧的 frames.pose_sha256）：它留在默认路径上，因为它不蒙皮。
NAMED_FRAME_POSE = "2a5981964d490ddca97746e9b73ef164fdf7f5b65f9accce901890f2d5bee98a"

HEX64 = re.compile(r"^[0-9a-f]{64}$")
COUNT_CELL = "digests_computed"
DIGEST_CELL = "digest_value"
SCOPE_EDIT = "edit_data"
SCOPE_FRAME = "frame"
INJECTIONS = ("MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(overrides)
    return env


def timeline_dump(name, *argv, **kwargs):
    """这一趟的读数：timeline_dump 写出来的那份 JSON（命令行的产品面，不起窗口）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = [MMDM, "timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION] + list(argv)
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=environment(**kwargs.pop("env", {})))
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def count_of(data, label):
    """这一趟算了几份内容摘要：产品自报的那一格（不是判据自己数的）。"""
    if not isinstance(data, dict) or COUNT_CELL not in data:
        raise AssertionError("%s: the run carries no %r cell, so 'this run computed none' is unreadable: %s"
                             % (label, COUNT_CELL, fold(json.dumps(data or {}))[:400]))
    value = data[COUNT_CELL]
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: %r is not a count: %r" % (label, COUNT_CELL, value))
    return value


def samples_of(data, frame):
    return [request for request in data["requests"] if request["frame"] == frame]


def named_of(data, frame):
    digests = data.get("named_digests")
    if not isinstance(digests, dict):
        raise AssertionError("this run carries no named_digests block at all: %s"
                             % fold(json.dumps(data))[:400])
    return digests.get(str(frame))


def frames_digest_code(scope):
    return ("mmdm.invoke_operator('digest', scope=%r, frame='None', start_frame='None', preview='None')['data']"
            % scope)


class TheDefaultPathComputesNoContentDigestTest(unittest.TestCase):
    """默认路径那两条（播放与切帧）：这一趟的份数是 0，而且每一帧都带着身份与姿态水印。"""

    @classmethod
    def setUpClass(cls):
        cls.played, cls.play = timeline_dump("play", "--play", "0-8")
        cls.scrubbed, cls.scrub = timeline_dump("scrub", "--scrub", "5,3,5")
        cls.frame, cls.one = timeline_dump("one", "--scrub", str(NAMED_FRAME))
        for label, proc, data in (("the play run", cls.played, cls.play),
                                  ("the scrub run", cls.scrubbed, cls.scrub),
                                  ("the direct seek", cls.frame, cls.one)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%d): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))
            print("[T239] %s: %r content digest(s) over %d request(s)"
                  % (label, count_of(data, label), len(data["requests"])))

    def test_a_play_through_the_range_computes_none(self):
        self.assertEqual(count_of(self.play, "a play run over 0-8"), 0,
                         "playing 0-8 computed content digests: a frame's whole-model digest is only"
                         " computed when a request names it, and a play run names none (this run says it"
                         " computed %r)" % (count_of(self.play, "a play run over 0-8"),))
        self.assertEqual([request["kind"] for request in self.play["requests"]], ["play"] * 9,
                         "this criterion is about a play run, and this one is not one: %s"
                         % fold(json.dumps(self.play["requests"])[:400]))

    def test_a_scrub_that_comes_back_to_the_same_frame_computes_none(self):
        self.assertEqual(count_of(self.scrub, "a scrub 5,3,5"), 0,
                         "a scrub (and the cache hit it ends on) computed content digests: this run says"
                         " %r" % (count_of(self.scrub, "a scrub 5,3,5"),))
        self.assertEqual(self.scrub["requests"][-1]["cache"], "hit",
                         "the last step of 5,3,5 is not a cache hit, so the hit path was not judged at all:"
                         " %s" % fold(json.dumps(self.scrub["requests"][-1]))[:400])

    def test_every_request_carries_its_own_identity_and_the_cheap_pose_watermark(self):
        for request in self.play["requests"] + self.scrub["requests"]:
            frame = request["frame"]
            identity = request["frame_identity"]
            self.assertTrue(identity.startswith("frame:%d/" % frame),
                            "frame %d: the identity does not start with its own frame number: %r"
                            % (frame, identity))
            self.assertIn("/edit:", identity, "frame %d: the identity carries no edit version: %r"
                          % (frame, identity))
            watermark = request["pose_sha256"]
            self.assertTrue(watermark == "" or HEX64.match(watermark),
                            "frame %d: the request carries something that is neither empty nor a sha256 as"
                            " its pose watermark: %r" % (frame, watermark))
        self.assertNotIn("frames", self.play["requests"][0],
                         "a request still carries a frames block, so this run still computes the"
                         " whole-model digests on its way through the range: %s"
                         % fold(json.dumps(self.play["requests"][0]))[:600])
        self.assertEqual(self.one["requests"][0]["pose_sha256"], NAMED_FRAME_POSE,
                         "the pose watermark of frame %d moved away from the value this frame had before"
                         " the whole-model digest left the default path (%r -> %r)"
                         % (NAMED_FRAME, NAMED_FRAME_POSE, self.one["requests"][0]["pose_sha256"]))


class TheNamedDigestIsStillTheSameBytesTest(unittest.TestCase):
    """点名求的那一条：值逐字节等于改动之前那一枚，而且它随帧变（判的是内容，不是常数）。"""

    @classmethod
    def setUpClass(cls):
        cls.named, cls.named_data = timeline_dump("named", "--scrub", str(NAMED_FRAME),
                                                 "--digest", str(NAMED_FRAME))
        cls.other, cls.other_data = timeline_dump("named-other", "--scrub", str(OTHER_FRAME),
                                                 "--digest", str(OTHER_FRAME))
        cls.rewind, cls.rewind_data = timeline_dump("named-rewind", "--scrub",
                                                    "%d,%d" % (OTHER_FRAME, NAMED_FRAME),
                                                    "--digest", str(NAMED_FRAME))
        cls.refused, cls.refused_data = timeline_dump("named-unreached", "--scrub", str(NAMED_FRAME),
                                                      "--digest", str(OTHER_FRAME))
        for label, proc, data in (("the named request", cls.named, cls.named_data),
                                  ("the other frame", cls.other, cls.other_data),
                                  ("the rewind to the same frame", cls.rewind, cls.rewind_data)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%d): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))
        print("[T239] named frame %d -> %r (this run says it computed %r content digest(s))"
              % (NAMED_FRAME, named_of(cls.named_data, NAMED_FRAME),
                 count_of(cls.named_data, "the named request")))
        print("[T239] the same naming for frame %d -> %r" % (OTHER_FRAME, named_of(cls.other_data, OTHER_FRAME)))

    def test_naming_one_frame_is_the_value_this_frame_had_before(self):
        found = named_of(self.named_data, NAMED_FRAME)
        self.assertEqual(found, NAMED_FRAME_DIGEST,
                         "the named content digest of frame %d of %s is not the value this frame produced"
                         " before the digest left the default path (%r != %r): the computation's feed order"
                         " moved with it" % (NAMED_FRAME, os.path.basename(MODEL), found, NAMED_FRAME_DIGEST))
        self.assertEqual(count_of(self.named_data, "the named request"), 1,
                         "naming one frame's digest computed %r of them: a request that names one frame"
                         " pays for exactly one" % (count_of(self.named_data, "the named request"),))

    def test_the_named_value_follows_the_bytes_and_not_a_constant(self):
        other = named_of(self.other_data, OTHER_FRAME)
        self.assertEqual(other, OTHER_FRAME_DIGEST,
                         "the named digest of frame %d is not the value this frame had before the change"
                         " (%r != %r)" % (OTHER_FRAME, other, OTHER_FRAME_DIGEST))
        self.assertNotEqual(named_of(self.named_data, NAMED_FRAME), other,
                            "two different frames of the same run carry the same content digest (%r), so the"
                            " value is not a function of the bytes" % (other,))

    def test_the_same_frame_reached_another_way_carries_the_same_value(self):
        self.assertEqual(named_of(self.rewind_data, NAMED_FRAME), NAMED_FRAME_DIGEST,
                         "the same frame reached by a rewind names another content digest than a direct"
                         " seek does: %r vs %r"
                         % (named_of(self.rewind_data, NAMED_FRAME), NAMED_FRAME_DIGEST))

    def test_a_frame_the_run_never_stood_on_is_refused_by_name(self):
        self.assertEqual(self.refused.returncode, 1,
                         "naming the digest of a frame this run never stood on did not go red (rc=%d): %s"
                         % (self.refused.returncode, fold(self.refused.stdout + self.refused.stderr)))
        said = (self.refused.stdout or "") + (self.refused.stderr or "")
        self.assertIn("--digest %d" % OTHER_FRAME, said,
                      "the refusal does not name the frame it refused: %s" % fold(said))


class TheCacheAnswersWithTheIdentityTest(unittest.TestCase):
    """缓存与"这一帧变没变"由身份回答：命中交回的是那一帧自己的身份，值不因缓存而变。"""

    @classmethod
    def setUpClass(cls):
        cls.cached, cls.cached_data = timeline_dump("cache-on", "--scrub", "5,3,5")
        cls.fresh, cls.fresh_data = timeline_dump("cache-off", "--scrub", "5,3,5", "--no-frame-cache")
        cls.corrupt, cls.corrupt_data = timeline_dump("cache-corrupt", "--play", "0-8",
                                                      env={"MMDM_TIMELINE_CACHE_CORRUPT": "off-by-one"})
        for label, proc, data in (("the cached run", cls.cached, cls.cached_data),
                                  ("the uncached run", cls.fresh, cls.fresh_data)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s did not run (rc=%d): %s"
                                     % (label, proc.returncode, fold(proc.stdout + proc.stderr)))
        print("[T239] the cached frame %d: %s"
              % (NAMED_FRAME, json.dumps([(request["cache"], request["cached_frame"],
                                           request["frame_identity"], request["pose_sha256"][:12])
                                          for request in samples_of(cls.cached_data, NAMED_FRAME)])))

    def test_the_same_frame_twice_is_the_same_identity_and_the_same_watermark(self):
        first, again = samples_of(self.cached_data, NAMED_FRAME)[0], samples_of(self.cached_data, NAMED_FRAME)[-1]
        fresh = samples_of(self.fresh_data, NAMED_FRAME)[0]
        self.assertEqual(again["cache"], "hit", "the second visit to frame %d is not a cache hit: %s"
                         % (NAMED_FRAME, fold(json.dumps(again))[:400]))
        self.assertEqual(again["frame_identity"], first["frame_identity"],
                         "the cached answer's identity is not the identity of the frame it answers (%r vs %r):"
                         " the cache must hand back the same 'which frame' answer"
                         % (again["frame_identity"], first["frame_identity"]))
        self.assertEqual(again["cached_frame"], NAMED_FRAME,
                         "the hit does not name the frame it records: %r" % (again["cached_frame"],))
        self.assertEqual(again["pose_sha256"], first["pose_sha256"],
                         "the cached answer's pose watermark differs from the fresh one (%r vs %r)"
                         % (again["pose_sha256"], first["pose_sha256"]))
        self.assertEqual(first["frame_identity"], fresh["frame_identity"],
                         "the cache-on and cache-off runs answer different identities for the same frame"
                         " (%r vs %r)" % (first["frame_identity"], fresh["frame_identity"]))
        self.assertLess(self.cached_data["evaluations"], self.fresh_data["evaluations"],
                        "the cache saved no evaluation at all (%r vs %r): it is not an accelerator"
                        % (self.cached_data["evaluations"], self.fresh_data["evaluations"]))

    def test_a_cache_that_answers_with_another_frame_is_caught_by_that_frame_cell(self):
        self.assertEqual(self.corrupt.returncode, 1,
                         "handing back the previous frame from the cache did not go red: %s"
                         % fold(self.corrupt.stdout + self.corrupt.stderr))
        mismatched = [request for request in self.corrupt_data["requests"] if request["cache_mismatch"]]
        self.assertTrue(mismatched, "no request reports cache_mismatch although the injection answered with"
                                   " another frame: %s" % fold(json.dumps(self.corrupt_data["requests"]))[:600])
        hit = mismatched[0]
        recorded = samples_of(self.corrupt_data, hit["cached_frame"])[0]
        self.assertNotEqual(hit["frame"], hit["cached_frame"],
                            "the 'wrong frame' hit records its own frame, so the injection measured nothing")
        self.assertEqual(hit["cached_identity"], recorded["frame_identity"],
                         "the hit did not hand over the identity of the frame it records (%r vs %r)"
                         % (hit["cached_identity"], recorded["frame_identity"]))
        self.assertEqual(hit["pose_sha256"], recorded["pose_sha256"],
                         "the hit's pose watermark is not the recorded frame's watermark, so the two frames"
                         " cannot be told apart by the cells this run reports")


class TheDigestCountCellTest(unittest.TestCase):
    """那一格读数的语义：没有人点名时它不存在；点名以后它只数这一趟真正算过的那几份。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t239-digest-count")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.walked = [cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)
                      for frame in (0, 3, NAMED_FRAME)]
        cls.ordinary = cls.answer(frames_digest_code(SCOPE_EDIT), "ORDINARY")
        cls.named = cls.answer(frames_digest_code(SCOPE_FRAME), "NAMED")
        cls.again = cls.answer(frames_digest_code(SCOPE_FRAME), "AGAIN")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def answer(cls, code, mark):
        answer = cls.run_script("import json\nprint(%r, json.dumps(%s, sort_keys=True))" % (mark, code))
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(mark + " "):
                return json.loads(line[len(mark) + 1:])
        raise AssertionError("the named request printed no answer at all: %s" % fold(json.dumps(answer)))

    def test_an_ordinary_answer_carries_no_digest_count(self):
        walk = self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % OTHER_FRAME)
        cells = (walk.get("state") or {})
        self.assertTrue(cells, "the session answer carries no cells at all: %s" % fold(json.dumps(walk)))
        self.assertNotIn(COUNT_CELL, cells,
                         "an ordinary answer (a frame move) carries %r, so the count leaks out of the request"
                         " that named it - and a value nobody named is not a value this session has"
                         % COUNT_CELL)

    def test_a_walk_that_names_nothing_leaves_the_count_at_zero(self):
        for answer in self.walked:
            self.assertTrue(answer.get("ok"), "moving the frame did not run: %s" % fold(json.dumps(answer)))
        self.assertTrue(HEX64.match(self.ordinary.get(DIGEST_CELL) or ""),
                        "the named edit-data request answered no digest: %s"
                        % fold(json.dumps(self.ordinary)))
        self.assertEqual(self.ordinary.get(COUNT_CELL), 0,
                         "after walking to three frames and naming only the edit data, this session says it"
                         " computed %r content digest(s): the default path computes none, and the edit-data"
                         " digest is not a frame's whole-model digest"
                         % (self.ordinary.get(COUNT_CELL),))

    def test_naming_one_frame_counts_exactly_one_and_hands_over_the_same_value(self):
        self.assertEqual(self.named.get(COUNT_CELL), 1,
                         "naming frame %d's content digest counted %r of them: the count has to be the"
                         " number of whole-model digests this request really computed"
                         % (NAMED_FRAME, self.named.get(COUNT_CELL)))
        self.assertEqual(self.named.get(DIGEST_CELL), NAMED_FRAME_DIGEST,
                         "the session face and the dump face hand over different digests for the same frame"
                         " (%r vs %r): one implementation, one value"
                         % (self.named.get(DIGEST_CELL), NAMED_FRAME_DIGEST))
        self.assertEqual(self.named.get("digest_frame"), NAMED_FRAME,
                         "the answer says this digest is about frame %r while the session stands on frame %d"
                         % (self.named.get("digest_frame"), NAMED_FRAME))

    def test_a_request_that_names_a_digest_counts_only_what_it_computed_itself(self):
        self.assertEqual(self.again.get(COUNT_CELL), 1,
                         "the second named frame request says it computed %r content digest(s) while it names"
                         " one frame: each request counts what it computed itself, not what the session"
                         " computed before it" % (self.again.get(COUNT_CELL),))
        self.assertEqual(self.again.get(DIGEST_CELL), NAMED_FRAME_DIGEST,
                         "the same request twice gave two different digests (%r / %r)"
                         % (self.named.get(DIGEST_CELL), self.again.get(DIGEST_CELL)))
        after = self.answer(frames_digest_code(SCOPE_EDIT), "AFTER")
        self.assertEqual(after.get(COUNT_CELL), 0,
                         "after a named frame digest, naming the edit data says %r content digest(s): that is"
                         " the previous request's value handed out again as if it were this one's"
                         % (after.get(COUNT_CELL),))
        self.assertEqual(self.named.get(COUNT_CELL), 1,
                         "the first named frame request changed its answer after later requests (%r)"
                         % (self.named.get(COUNT_CELL),))


class TheGesturePathComputesNoContentDigestTest(unittest.TestCase):
    """一次手势：gizmo_dump 那一条命令行产品面按住一个手柄、拖动、再把这一笔落成键；日志里那一格必须是 0。"""

    COUNT_LINE = re.compile(r"content_digests=(?P<count>\d+)")
    FRAME = 5
    BONE = 0
    PROBE_PIXEL = "640,400"

    @classmethod
    def setUpClass(cls):
        cls.dir = tmp_root.tmp_dir("t239-gesture")
        os.makedirs(cls.dir, exist_ok=True)
        cls.probe, probe = cls.run_gizmo("probe", ["select:%d" % cls.BONE,
                                                   "hit:translate:%s" % cls.PROBE_PIXEL])
        results = (probe or {}).get("results") or []
        if len(results) < 2:
            raise AssertionError("the geometry probe answered no handle reading at all, so this criterion"
                                 " judged nothing: %s" % fold("\n".join(cls.lines(cls.probe))))
        cls.bone_name_text = results[0].get("bone_name") or ""
        cls.midpoint = None
        for candidate in results[1].get("handle_hit", {}).get("candidates") or []:
            if candidate["name"] != "translate_x":
                continue
            start, end = candidate["screen_a"], candidate["screen_b"]
            cls.midpoint = (int(round((start[0] + end[0]) / 2.0)), int(round((start[1] + end[1]) / 2.0)))
        if not cls.bone_name_text or cls.midpoint is None:
            raise AssertionError("the geometry probe named no bone to grab or found no translate_x handle"
                                 " (%r / %r), so this criterion judged nothing: %s"
                                 % (cls.bone_name_text, cls.midpoint, fold("\n".join(cls.lines(cls.probe)))))
        x, y = cls.midpoint
        cls.gesture, dump = cls.run_gizmo(
            "gesture",
            ["select:%d" % cls.BONE,
             "grab:translate:world:axis:0:%d,%d:%d,%d" % (x, y, x + 100, y),
             "keypose:%s:%d" % (cls.bone_name_text, cls.FRAME)])
        grabbed = [result for result in (dump or {}).get("results") or []
                   if result.get("kind") == "grab"]
        cls.grabbed = grabbed[0] if grabbed else {}
        cls.blob = "\n".join(cls.lines(cls.gesture))
        cls.counts = [int(match.group("count")) for match in cls.COUNT_LINE.finditer(cls.blob)]
        print("[T239] the gesture run (rc=%d) grabbed translate_x at %r and printed %d content-digest"
              " reading(s): %r" % (cls.gesture.returncode, cls.midpoint, len(cls.counts), cls.counts[:8]))

    @classmethod
    def lines(cls, proc):
        return [line for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines() if line.strip()]

    @classmethod
    def run_gizmo(cls, label, ops):
        path = os.path.join(cls.dir, label + ".json")
        if os.path.isfile(path):
            os.remove(path)
        argv = [MMDM, "gizmo_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
                "--frame", str(cls.FRAME)]
        for op in ops:
            argv += ["--op", op]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=ROOT, env=environment())
        data = None
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        return proc, data

    def test_the_gesture_really_grabbed_a_handle(self):
        self.assertEqual(self.gesture.returncode, 0, "the gesture run did not run: %s" % fold(self.blob))
        hit = self.grabbed.get("handle_hit") or {}
        self.assertTrue(hit.get("ok") and hit.get("hit"),
                        "the gesture never grabbed a handle, so nothing walked the gesture path: %s"
                        % fold(json.dumps(self.grabbed))[:800])

    def test_a_drag_through_the_gesture_computes_none(self):
        self.assertTrue(self.counts,
                        "the gesture run printed no content_digests cell at all, so this criterion judged"
                        " nothing: %s" % fold(self.blob))
        self.assertEqual(max(self.counts), 0,
                         "a drag computed %d frame content digest(s) on its way through the gesture (the"
                         " cells this run printed are %r): the digest is computed only when a request names"
                         " it, and a gesture names none" % (max(self.counts), self.counts))


if __name__ == "__main__":
    unittest.main(verbosity=2)
