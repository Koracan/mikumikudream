#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A kept world puts back the whole of itself: on a real asset the rewind is bit for bit the continuous run.

tda 的 miku 配 lamb 的长动作，是"世界快照"第一次有真实使用场景的地方：90 个刚体 / 69 个关节 / 206 根骨、
接触对几百条。判的是四条走法：短尾（40,3,40）、长帧深（900,800,900）、跨多份快照（2000,1993）、长尾（间隔调到
60 的 900,700）。每一条判三处：这一次后退走的是"留在快照上"那条路（world_rebuild_reason=none、rewinds=0、
world_restored_frame>=0、world_replayed 正好是尾段）、目标帧与落回那一帧的骨世界矩阵摘要与姿态水印与直线跑逐位
相同、世界自己那几格账（world_inputs_digest / world_steps / world_steps_at_frame_begin / world_substeps /
physics_advanced）逐格相同。

控制臂：--world-snapshots=off（世界不再留快照，只能重建，字节仍相同）。

反证臂：$MMDM_PHYSICS_SNAPSHOT_SKIP 逐个少放回一处状态（接触对、流形数组顺序、pair 数组顺序、两棵树）。
少放回一处之后，产品自己的自证应当发现"放回去的世界重放不出那一帧"，丢掉它、从起始帧重跑一次，并在读数里点名
snapshot-mismatch；兜底之后字节仍然对，所以红落在"重建理由 / 重跑次数"那两格上 —— 那正是产品自己说"这份快照
不成立"的出口。

判不了什么：proxies 这一处在这份资产上不承重（少放回它仍然自证通过，见下面的记录），所以它没有判据；不判
捕获与恢复的墙钟（那两格只记不判）；不判这两份之外的资产（关节很多的软体 / 布料、睡着的世界、复合形状都没有
资产）；不判代理在动态与固定两棵 broadphase 树之间搬家（没有实现，这样的世界会走兜底，而那一条没有判据）；
不判"一对多流形"（按一对一流形重排）；不判树的内部节点身份（恢复时复用，外部若持有会看到复用）。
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

import ground_truth  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t303-the-snapshot-holds-the-real-world")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")

LIFECYCLE = "MMDM_PHYSICS_SNAPSHOT_LIFECYCLE"
SKIP = "MMDM_PHYSICS_SNAPSHOT_SKIP"
INTERVAL = "MMDM_PHYSICS_SNAPSHOT_INTERVAL"

#   这一趟必须从没有注入出发：这些名字一个都不许留在环境里。
INJECT_ENV = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT",
              "MMDM_TIMELINE_WORLD_INPUT_FROM_ENV", "MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME",
              "MMDM_PHYSICS_NO_INERTIA_UPDATE", "MMDM_PHYSICS_SNAPSHOT_NUDGE",
              LIFECYCLE, SKIP, INTERVAL, "MMDM_PHYSICS_SNAPSHOT_CAPACITY")

WORLD_ACCOUNT = ("world_inputs_digest", "world_steps", "world_steps_at_frame_begin", "world_substeps",
                 "physics_advanced")

#   走法 → 后退落在哪一帧、最后停在哪一帧、尾段几帧、调什么：短尾、长帧深、跨多份快照、长尾。
WALKS = (("40,3,40", 3, 40, 3, {}),
         ("900,800,900", 800, 900, 10, {}),
         ("2000,1993", 1993, 1993, 3, {}),
         ("900,700", 700, 700, 40, {INTERVAL: "60"}))

#   少放回一处就应当被产品自己发现的那几处。proxies 不在这张单子里：在这份资产上它对尾段没有影响（票面写着
#   "判不了什么"），把它放进来会是一条今天碰巧绿、换个合法写法就红（或者相反）的判据。
LOAD_BEARING = ("pairs", "manifold-order", "pair-order", "trees")


def cli_exe():
    explicit = os.environ.get("MMDM_EXE")
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$MMDM_EXE points at something that is not a file: %s (an explicit value that points"
                             " at nothing is a red)" % explicit)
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
    for name in INJECT_ENV:
        env.pop(name, None)
    for name, value in (kwargs.pop("env", None) or {}).items():
        env[name] = value
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def timeline_dump(name, scrub, digest, *argv, **kwargs):
    if not os.path.isfile(PROFILE):
        raise AssertionError("the physics profile this criterion runs with is missing: %s" % PROFILE)
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    env = kwargs.pop("env", None)
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    proc = run_cli("timeline_dump", "--output", path,
                   "--model", ground_truth.require_miku(ROOT), "--motion", ground_truth.require_lamb(ROOT),
                   "--profile", PROFILE, "--no-frame-cache", "--scrub", scrub, "--digest", digest, *argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def digest_of(data, frame):
    return (data.get("named_digests") or {}).get(str(frame))


def sample_at(data, frame):
    for sample in data.get("requests") or []:
        if sample.get("frame") == frame:
            return sample
    return {}


class TheSnapshotHoldsTheRealWorldTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for scrub, back, final, tail, env in WALKS:
            digest = "%d,%d" % (back, final) if back != final else str(final)
            tag = scrub.replace(",", "-")
            arms = {}
            arms["rewind"] = timeline_dump("rewind-" + tag, scrub, digest, env=dict(env))
            arms["straight"] = timeline_dump("straight-" + str(final), str(final), str(final), env=dict(env))
            arms["direct"] = timeline_dump("direct-" + str(back), str(back), str(back), env=dict(env))
            arms["off"] = timeline_dump("off-" + tag, scrub, digest, "--world-snapshots=off", env=dict(env))
            for label, (proc, data) in arms.items():
                if proc.returncode != 0 or data is None:
                    raise AssertionError("%s did not conclude: rc=%r\n%s\n%s"
                                         % (label, proc.returncode, proc.stdout[-3000:], proc.stderr[-3000:]))
                if not data.get("ok"):
                    raise AssertionError("%s did not hold up: %s" % (label, data.get("error")))
            cls.runs[scrub] = dict(back=back, final=final, tail=tail, env=env,
                                   **{label: data for label, (_proc, data) in arms.items()})
            landed = sample_at(arms["rewind"][1], back)
            print("[T303] %-12s tail=%-2d restored=%s replayed=%s reason=%s rewinds=%s evaluations=%s"
                  " snapshots=%s every=%s one_snapshot_bytes=%s"
                  % (scrub, tail, landed.get("world_restored_frame"), landed.get("world_replayed"),
                     landed.get("world_rebuild_reason"), arms["rewind"][1].get("rewinds"),
                     arms["rewind"][1].get("evaluations"), arms["rewind"][1].get("world_snapshots"),
                     arms["rewind"][1].get("world_snapshot_interval"),
                     arms["rewind"][1].get("world_snapshot_bytes")))

    def test_a_backwards_scrub_stays_on_the_snapshot_and_replays_only_the_tail(self):
        problems = []
        for scrub, run in self.runs.items():
            rewind = run["rewind"]
            landed = sample_at(rewind, run["back"])
            if rewind.get("rewinds") != 0:
                problems.append("%s: the backwards scrub discarded the world %r time(s) (reason %r)"
                                % (scrub, rewind.get("rewinds"), landed.get("world_rebuild_reason")))
            if landed.get("world_rebuild_reason") != "none":
                problems.append("%s: the rebuild reason is %r, not none: %r"
                                % (scrub, landed.get("world_rebuild_reason"), landed))
            if landed.get("world_restored_frame", -1) < 0:
                problems.append("%s: the rewind named no snapshot: %r" % (scrub, landed))
            if landed.get("world_replayed") != run["tail"]:
                problems.append("%s: it replayed %r frame(s), the tail is %d"
                                % (scrub, landed.get("world_replayed"), run["tail"]))
            if landed.get("world_restored_frame", 0) + landed.get("world_replayed", 0) != run["back"]:
                problems.append("%s: the snapshot plus the replayed tail is not the frame it landed on (%d): %r"
                                % (scrub, run["back"], landed))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_frames_are_the_frames_of_a_straight_run_bit_for_bit(self):
        problems = []
        for scrub, run in self.runs.items():
            for frame, reference in ((run["back"], "direct"), (run["final"], "straight")):
                other = run[reference]
                if digest_of(run["rewind"], frame) != digest_of(other, frame):
                    problems.append("%s: the bone world matrices of frame %d differ from the run that walks %s"
                                    " (%s vs %s)" % (scrub, frame, reference,
                                                     str(digest_of(run["rewind"], frame))[:16],
                                                     str(digest_of(other, frame))[:16]))
                if sample_at(run["rewind"], frame).get("pose_sha256") != sample_at(other, frame).get("pose_sha256"):
                    problems.append("%s: the pose watermark of frame %d differs from the run that walks %s"
                                    % (scrub, frame, reference))
                if sample_at(run["rewind"], frame).get("frame_mismatch"):
                    problems.append("%s: frame %d came out with another pose watermark the second time it was"
                                    " reached" % (scrub, frame))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_worlds_own_account_matches_cell_by_cell(self):
        problems = []
        for scrub, run in self.runs.items():
            for frame, reference in ((run["back"], "direct"), (run["final"], "straight")):
                landed, expected = sample_at(run["rewind"], frame), sample_at(run[reference], frame)
                for cell in WORLD_ACCOUNT:
                    if landed.get(cell) != expected.get(cell):
                        problems.append("%s frame %d: %s reads %r on the snapshot path while the run that walks"
                                        " %s reads %r" % (scrub, frame, cell, landed.get(cell), reference,
                                                          expected.get(cell)))
            if run["rewind"].get("world_steps") != run["straight"].get("world_steps"):
                problems.append("%s: the world took %r steps while the straight run took %r"
                                % (scrub, run["rewind"].get("world_steps"), run["straight"].get("world_steps")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_turning_the_snapshots_off_rebuilds_the_world_and_keeps_the_bytes(self):
        problems = []
        for scrub, run in self.runs.items():
            off = run["off"]
            landed = sample_at(off, run["back"])
            if off.get("world_snapshots") != 0:
                problems.append("%s: the world kept %r snapshot(s) although the switch is off"
                                % (scrub, off.get("world_snapshots")))
            if off.get("rewinds", 0) < 1:
                problems.append("%s: the backwards scrub with the snapshots off did not rebuild the world" % scrub)
            if landed.get("world_rebuild_reason") != "no-snapshot":
                problems.append("%s: with the snapshots off the reason is %r, not no-snapshot"
                                % (scrub, landed.get("world_rebuild_reason")))
            for frame, reference in ((run["back"], "direct"), (run["final"], "straight")):
                if digest_of(off, frame) != digest_of(run[reference], frame):
                    problems.append("%s: with the snapshots off frame %d is not the frame of the run that walks %s"
                                    % (scrub, frame, reference))
        self.assertEqual(problems, [], "\n".join(problems))

    #   少放回一处之后，接在后面的那一帧（这里是从 800 往前走到 900）不是第一次算出来的字节：产品自己的自证
    #   在那一段上发现，把世界丢掉、从起始帧重跑一次、点名 snapshot-mismatch。所以红落在"重建理由 / 重跑次数"
    #   那两格上，而兜底之后的字节仍然是直线跑的那一份 —— 判据判的是"产品自己说这份快照不成立"，不是骨矩阵。
    def test_leaving_one_part_of_the_contact_state_out_is_caught_and_named(self):
        problems = []
        straight = self.runs["900,800,900"]["straight"]
        for category in LOAD_BEARING:
            proc, data = timeline_dump("skip-" + category, "900,800,900", "800,900", env={SKIP: category})
            if proc.returncode != 0 or data is None:
                problems.append("%s: this arm did not conclude (rc=%r)" % (category, proc.returncode))
                continue
            reasons = [request.get("world_rebuild_reason") for request in data.get("requests") or []]
            if "snapshot-mismatch" not in reasons:
                problems.append("%s: leaving this part of the contact state out of the snapshot was not caught by"
                                " the world's own account (the reasons this run names are %r)" % (category, reasons))
            if data.get("rewinds") != 1:
                problems.append("%s: the world was discarded %r time(s) instead of once (reasons %r)"
                                % (category, data.get("rewinds"), reasons))
            if digest_of(data, 900) != digest_of(straight, 900):
                problems.append("%s: after the fallback the frame is not the straight run's frame" % category)
            print("[T303] skip %-14s reasons=%r rewinds=%r" % (category, reasons, data.get("rewinds")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_switch_off_is_the_world_of_before_this_state_set(self):
        problems = []
        for scrub, run in self.runs.items():
            env = dict(run["env"])
            env[LIFECYCLE] = "0"
            digest = "%d,%d" % (run["back"], run["final"]) if run["back"] != run["final"] else str(run["final"])
            proc, data = timeline_dump("lifecycle-off-" + scrub.replace(",", "-"), scrub, digest, env=env)
            if proc.returncode != 0 or data is None:
                problems.append("%s: the arm with the switch off did not conclude (rc=%r)"
                                % (scrub, proc.returncode))
                continue
            for cell in ("world_snapshot_bytes", "world_snapshot_retained", "world_snapshot_bytes_bodies",
                         "world_snapshot_capture_ms", "world_snapshot_restore_ms"):
                if cell in data:
                    problems.append("%s: with the switch off the run still reports %s" % (scrub, cell))
            if data.get("world_snapshot_interval") != 10:
                problems.append("%s: with the switch off the interval is %r, it is 10"
                                % (scrub, data.get("world_snapshot_interval")))
            if data.get("world_snapshots") > 64:
                problems.append("%s: with the switch off the ring holds %r snapshots, it holds at most 64"
                                % (scrub, data.get("world_snapshots")))
            for frame, reference in ((run["back"], "direct"), (run["final"], "straight")):
                if digest_of(data, frame) != digest_of(run[reference], frame):
                    problems.append("%s: with the switch off frame %d is not the frame of the run that walks %s"
                                    % (scrub, frame, reference))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
