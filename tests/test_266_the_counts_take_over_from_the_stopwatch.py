#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 第二条与第三条读的是真窗口自己那两格（时间视图的格子重建账、上传账），
#   离屏的空壳既没有控件也没有 RHI，所以它在 tests/window_ledger.py 的预算表里有一笔预算。
"""票 19：判据读计数，不读秒表。

"不卡"被翻成三条计数，每条只读产品自报的那几格，一格毫秒也没有：

一、暂停且物理不推任何骨时连推十拍，蒙皮的次数不涨（skin_count 的增量为 0）。
二、同一帧连推十拍，格子重建的次数不涨（cell_rebuilds 的增量为 0）。
三、把键总数翻倍，一拍传上去的字节数不随键数增长（两臂一比，不比任何基线）。

读数从哪儿来

一读的是器械 tests/test_265_the_beat_keeps_its_state.cpp 的行（窗口驱动的那一条会话，每个测点一行，
  六格之一就是 skin_count：这一次装配蒙了几次）。二与三读的是一扇真窗口的 python 脚本：它连着推拍、
  每一拍读一次 time_view 与 viewport_ledger，再在同一份会话里换一份键数翻倍的动作。
  没有新造读数：两处都是 17 / 18 / 上传账已经有的那几格。

为什么它仍然绿（产品换一种同样正确的写法）

一只判"这一拍蒙了没有"，不判凭什么不蒙：记住姿态身份、比一个摘要、比顶点流、把缓存放进会话或求值器
  都行，只要那一拍没重算顶点，它就是 0；重算了就是 ≥1。
二只判"格子的那一版变了几次"，不判格子长什么样：换成别的容器、别再存身份字符串、按需取行都行；
  它红的唯一情形是"一拍就是一次重建"（包括只重建看得见的那一段 —— 那仍是每拍付一遍的活）。
三只判"这一拍的字节数跟不跟键数走"：整条流重传是绿（今天这样），只传动过的顶点也是绿（那一笔跟顶点
  数走、不跟键数走），换一种顶点布局、换一种打包方式也绿。它红的唯一情形是每拍传的量里有一项乘上了键数。

先红后绿：三条各自把对应的工作塞回每一拍（装配每拍都蒙、格子每拍都重建、顶点流按键数长），那一条就红，
红里点名判什么 / 期望什么 / 实际拿到什么；另有三条只喂坏读数（不改产品）的反证，与产品级的那些同形。
三条都不取钟、不设超时：等的是"产品自报的拍数真的走了一拍"这个事件，等不到就红并点名，不按秒退。

判不了什么

- 三条合起来不等于"不卡"：它们判的是"没做不该做的事"。真正的时长由 16 建的 bench 读数回答，永不作判据。
- "物理关"在真窗口那一侧没有可判的拍：把物理真的关掉（产品自己的物理预览开关，profile 从 stable 变成
  none）之后世界不再站在游标上，驻留节拍一拍都不来（十次泵，beat_count 一格没动）。所以第一条的现场是
  物理在走、而刚体一根都不在骨上（世界每拍往前，姿态逐位不动）—— 这正是"这一拍没有东西该被重蒙"。
- 两臂的键数是 16 / 32（4 骨的小样机）：真资产上 98.5 倍那一档只有 bench 的 cells_total 在看着，它不在测试里。
- 上传账那几格要真窗口的 RHI（离屏空壳按缺窗口具名拒绝）；本模块不判渲染后端之间的差别。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
import instrument_self_report as instrument  # noqa: E402
from mmd_harness import scale_motion  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t266-counts")
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "beat_keeps_its_state_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is beat_keeps_its_state_test, declared in"
             " src/session/CMakeLists.txt")

MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#   第一条的那一份样机：刚体为 0 —— 世界每拍往前走，而一根骨也不由物理写回。
STILL = "single-leg-ik"
#   第一条的对照臂：物理真的在推骨，每一拍都该重蒙。
MOVING = "single-joint-pendulum"

#: 三条判据的拍数：票面写的就是十拍。
BEATS = 10
#: 第三条的两臂只差一个旋钮：每轨键数，dense 那一臂正好是 few 的两倍。
ARM_KEYS = (("few", 4), ("many", 8))
ARM_BEATS = 3
#: 两臂共享的帧域。
SPAN = 30
#: 泵事件循环的次数上限：到了还没等到拍，就是"这一拍根本没来"，由判词点名，不是超时。
PUMP_TRIES = 600

SCRIPT = """
import json
import mmdm


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get('data')
    return data if isinstance(data, dict) else {}


def say(tag, name, payload):
    print(tag + " " + name + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def view():
    cells = named('time_view')
    return {key: cells.get(key) for key in ('frame', 'playing', 'filter', 'rows', 'cells_total',
                                            'cell_rebuilds', 'cells_built')}


def ledger():
    cells = named('viewport_ledger')
    return {key: cells.get(key) for key in ('uploads', 'skin_count', 'uploaded_vertex_bytes',
                                            'uploaded_bone_matrix_bytes', 'uploaded_bone_matrix_rows',
                                            'last_identity', 'last_scene_frame', 'platform')}


def beats():
    return (named('widgets').get('time_view') or {}).get('beat_count')


def state():
    cells = named('state')
    return {key: cells.get(key) for key in ('preview', 'physics', 'profile', 'frame', 'instances',
                                            'model_path', 'playing')}


def pump_one_beat():
    start = beats()
    pumps = 0
    while pumps < @PUMP_TRIES@ and beats() == start:
        mmdm.invoke_operator('flush')
        pumps += 1
    return {"from": start, "to": beats(), "pumps": pumps}


def keys():
    total = 0
    for row in (named('row_model').get('rows') or []):
        if str(row.get('kind')) == 'bone':
            total += len(row.get('key_frames') or [])
    return total


@DOOR@
say("STATE", "opened", state())
say("VIEW", "paused-before", view())
for beat in range(1, @BEATS@ + 1):
    walked = pump_one_beat()
    say("BEAT", "beat-%d" % beat, {"walked": walked, "beat_count": beats(), "view": view()})
say("VIEW", "paused-after", view())

say("SAID", "filter-all", named('time_display', filter='all'))
say("VIEW", "filter-after", view())
say("SAID", "filter-back", named('time_display', filter='selected'))
say("VIEW", "filter-back", view())

for arm, motion in (("few", @FEW@), ("many", @MANY@)):
    say("SAID", arm + "-motion", named('open_motion', path=motion))
    say("ARM", arm, {"keys": keys(), "state": state(), "ledger": ledger()})
    for beat in range(1, @ARM_BEATS@ + 1):
        walked = pump_one_beat()
        say("ARM BEAT", arm + "-%d" % beat, {"walked": walked, "beat_count": beats(), "ledger": ledger()})
"""

TAG = re.compile(r"^(?P<tag>(?:ARM )?[A-Z][A-Z -]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")

def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_cli(*argv):
    """产品自己的命令行那一半（读骨名造样本）：一条窗口都不起。"""
    exe = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(exe):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % exe)
    env = dict(os.environ)
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def inspect_model(relative_path):
    proc = run_cli("inspect", "--model", relative_path, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspecting %s failed (rc=%d): %s"
                             % (relative_path, proc.returncode, fold(proc.stderr or proc.stdout)))
    entry = json.loads(proc.stdout)["models"][0]
    return {"model_name": entry["name"], "names": [bone["name"] for bone in entry["bones"]]}


def build_arms(model):
    """两臂的动作样本：同一个生成器、同一个模型、同一条帧域，只有每轨键数不同。"""
    os.makedirs(TMP, exist_ok=True)
    arms = {}
    for label, keys_per_track in ARM_KEYS:
        path = os.path.join(TMP, "%s.vmd" % label)
        record = scale_motion.build_sample(path, model["names"], keys_per_track, span=SPAN,
                                           model_name=model["model_name"])
        record["label"] = label
        arms[label] = record
    return arms


def write_script(arms):
    path = work("the-counts.py")
    body = (SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION))
            .replace("@FEW@", repr(arms["few"]["path"])).replace("@MANY@", repr(arms["many"]["path"]))
            .replace("@BEATS@", str(BEATS)).replace("@ARM_BEATS@", str(ARM_BEATS))
            .replace("@PUMP_TRIES@", str(PUMP_TRIES)))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_window(arms):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    #   上传账只有真窗口才有：离屏的空壳没有 RHI，那条读数会按缺窗口具名拒绝。
    env["QT_QPA_PLATFORM"] = "windows"
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM",
                 "MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "MMDM_VIEWPORT_POSE_IDENTITY"):
        env.pop(name, None)
    #   不点名 --profile：驻留节拍要的正是真的物理步进器（空步进器的会话里世界不站在游标上，一拍都不来）。
    return subprocess.run([environment.exe, "python", "--script", write_script(arms)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def read_instrument(fixture):
    model = os.path.join(ROOT, "assets", "fixtures", "%s.pmx" % fixture)
    motion = os.path.join(ROOT, "assets", "fixtures", "%s.vmd" % fixture)
    reading = instrument.read(UNIT, cwd=ROOT,
                              args=("--model", model, "--motion", motion, "--frame", "0",
                                    "--steps", str(BEATS)), hint=UNIT_HINT)
    if reading.returncode != 0:
        raise AssertionError("the instrument ended rc=%d on %r: %s"
                             % (reading.returncode, fixture, fold(reading.all_text)))
    return reading


_RUN = []


def the_run():
    """整支模块共用一跑：两次器械（每条起一个控制台进程，不起窗口）与一扇真窗口。"""
    if not _RUN:
        arms = build_arms(inspect_model(MODEL))
        proc = run_window(arms)
        _RUN.append({"arms": arms, "proc": proc, "readings": readings(proc),
                     "still": read_instrument(STILL).keeps(), "moving": read_instrument(MOVING).keeps()})
    return _RUN[0]


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def the_run_text():
    run = the_run()
    return fold((run["proc"].stdout or "") + (run["proc"].stderr or ""))


def payload(tag, name):
    for found_tag, found_name, data in the_run()["readings"]:
        if found_tag == tag and found_name == name:
            return data
    raise AssertionError("the window script printed no %r reading for %r: %s"
                         % (tag, name, the_run_text()))


def view(name):
    return payload("VIEW", name)


def number(reading, key, where):
    value = reading.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the reading carries no %r counter (it reads %r): %s"
                             % (where, key, value, json.dumps(reading.get(key))))
    return value


def flag(reading, key, where):
    """一条读数里的那一格开关：它是 true/false，不是数。"""
    value = reading.get(key)
    if not isinstance(value, bool):
        raise AssertionError("%s: the reading carries no %r flag (it reads %r)" % (where, key, value))
    return value


def by_name(rows):
    return {row["name"]: row for row in rows}


def skin_problems(rows, opened_name="beats/opened", beats=BEATS):
    """一：暂停且物理不推任何骨时连推十拍，skin_count 的增量为 0。"""
    problems = []
    found = by_name(rows)
    opened = found.get(opened_name)
    if opened is None:
        return ["the instrument printed no %r point: this arm has no starting point to count the beats from"
                % opened_name]
    total = 0
    for beat in range(1, beats + 1):
        name = "beats/beat-%d" % beat
        row = found.get(name)
        if row is None:
            problems.append("the instrument printed no %r point: the beat count stops short of %d"
                            % (name, beats))
            continue
        if row["beats"] != beat:
            problems.append("%s: the point says the world advanced %d time(s), expected %d: the beats this"
                            " criterion brackets did not run, so its zeros are the zeros of nothing"
                            % (name, row["beats"], beat))
        if row["write_backs"] != opened["write_backs"] + beat:
            problems.append("%s: the physics write-back ran %d time(s), expected %d (one per beat): the beat"
                            " never reached the pose"
                            % (name, row["write_backs"], opened["write_backs"] + beat))
        if row["pose_serial"] != opened["pose_serial"]:
            problems.append("%s: the published pose is #%d while the starting point published #%d: this arm is"
                            " supposed to be the one where no pose value moves at all"
                            % (name, row["pose_serial"], opened["pose_serial"]))
        total += row["skin_count"]
        if row["skin_count"] != 0:
            problems.append("%s: the beat skinned %d time(s), expected 0: the world advanced and no rigid"
                            " body pushes a bone, so every pose value is bit for bit where it was and the"
                            " vertex stream is still the one on the device (the beats so far stand at %d)"
                            % (name, row["skin_count"], total))
    if total != 0:
        problems.append("the %d same-frame beat(s) skinned %d time(s) in all, expected an increment of 0"
                        % (beats, total))
    return problems


def cell_problems(beats_readings, before, after, control, beats=BEATS):
    """二：同一帧连推十拍，格子重建次数的增量为 0。"""
    problems = []
    if len(beats_readings) != beats:
        problems.append("the window script printed %d paused beat reading(s), expected %d"
                        % (len(beats_readings), beats))
    for reading in beats_readings:
        walked = reading.get("walked") or {}
        where = "the paused beat %r" % reading.get("beat")
        if walked.get("to") == walked.get("from"):
            problems.append("%s: the resident beat did not come at all (beat_count stayed at %r over %r"
                            " pump(s)): a criterion about what one paused beat does is not answered by"
                            " zero beats" % (where, walked.get("from"), walked.get("pumps")))
        now = reading.get("view") or {}
        if flag(now, "playing", where):
            problems.append("%s: the time view says it is playing: this arm has to be the paused one" % where)
        if number(now, "cell_rebuilds", where) != number(before, "cell_rebuilds", "the reading before the beats"):
            problems.append("%s: the cell list was rebuilt %d time(s) over the ten same-frame beats, expected"
                            " an increment of 0: no row and no visible range changed, so there is nothing to"
                            " rebuild (%d before, %d now)"
                            % (where, number(now, "cell_rebuilds", where) - number(before, "cell_rebuilds", where),
                               number(before, "cell_rebuilds", where), number(now, "cell_rebuilds", where)))
        if number(now, "frame", where) != number(before, "frame", "the reading before the beats"):
            problems.append("%s: the cursor stands on frame %d and stood on %d before the beats: the ten beats"
                            " are supposed to be ten beats on one frame"
                            % (where, number(now, "frame", where), number(before, "frame", "the reading before the beats")))
    if number(before, "cells_total", "the reading before the beats") <= 0:
        problems.append("the time view holds no cell at all before the beats: 'a beat rebuilds no cell' would be"
                        " a statement about an empty panel")
    total = number(after, "cell_rebuilds", "the reading after the beats") - number(before, "cell_rebuilds",
                                                                                   "the reading before the beats")
    if total != 0:
        problems.append("the %d same-frame beats rebuilt the cell list %d time(s) in all, expected an increment"
                        " of 0" % (beats, total))
    switched = number(control, "cell_rebuilds", "the filter switch") - number(after, "cell_rebuilds",
                                                                              "the reading after the beats")
    if switched != 1:
        problems.append("one row filter switch rebuilt the cell list %d time(s), expected exactly 1: the counter"
                        " this criterion reads has to move when the visible rows really change, otherwise a"
                        " zero above is a dead counter" % switched)
    return problems


def upload_problems(few, many, few_beats, many_beats):
    """三：把键总数翻倍，一拍的上传字节数不随键数增长。

    改形（本票）：这一臂量的是这一拍的那一半（每拍上传的字节）。顶点流进了资产那一半之后，
    每拍那一半是骨矩阵流，于是"一拍传了多少字节"读成 uploaded_bone_matrix_bytes，并要求它与
    uploaded_bone_matrix_rows x 64 对得上。不是弱化：同一句话（"一拍的量不随键数长"）换成真的那一半，
    而且"骨矩阵那一半一条也没传"仍然是红的（下面那一条 > 0）。
    """
    problems = []
    few_keys, many_keys = int(few["keys"]), int(many["keys"])
    if few_keys <= 0:
        problems.append("the arm with the fewer keys counts no bone key at all: the two arms cannot be told"
                        " apart (%s)" % json.dumps(few)[:400])
    if many_keys != 2 * few_keys:
        problems.append("the two arms stand at %d and %d key(s), expected exactly double: the sample the"
                        " criterion builds is what makes this a doubling" % (few_keys, many_keys))
    for label, arm, beats in (("few", few, few_beats), ("many", many, many_beats)):
        walked = [reading for reading in beats if (reading.get("walked") or {}).get("to")
                  != (reading.get("walked") or {}).get("from")]
        if len(walked) != len(beats) or len(beats) != ARM_BEATS:
            problems.append("the %s arm walked %d of the %d beat(s) it brackets: a beat that never came puts no"
                            " batch on the device, so the byte count below it is the previous batch's"
                            % (label, len(walked), ARM_BEATS))
        uploads = [number(reading.get("ledger") or {}, "uploads", "the %s arm" % label) for reading in beats]
        if len(uploads) >= 2 and len(set(uploads)) != len(uploads):
            problems.append("the %s arm's upload count did not grow across its beats (%s): every one of those"
                            " beats has to hand a new batch over, otherwise the byte count is not this beat's"
                            % (label, uploads))
    if not few_beats or not many_beats:
        problems.append("one of the two arms printed no beat at all (few %d, many %d reading(s)): there is no"
                        " byte count to compare" % (len(few_beats), len(many_beats)))
        return problems
    few_bytes = number((few_beats[-1] or {}).get("ledger") or {}, "uploaded_bone_matrix_bytes",
                       "the few-key arm")
    many_bytes = number((many_beats[-1] or {}).get("ledger") or {}, "uploaded_bone_matrix_bytes",
                        "the many-key arm")
    if few_bytes <= 0:
        problems.append("the arm with %d key(s) transferred not one bone matrix byte over its beats: 'the bytes"
                        " do not follow the keys' would be a comparison of nothing with nothing" % few_keys)
    for label, beats in (("few", few_beats), ("many", many_beats)):
        rows = number((beats[-1] or {}).get("ledger") or {}, "uploaded_bone_matrix_rows", "the %s arm" % label)
        size = number((beats[-1] or {}).get("ledger") or {}, "uploaded_bone_matrix_bytes", "the %s arm" % label)
        if rows <= 0 or size != rows * 64:
            problems.append("the %s arm's per beat half reads %d row(s) and %d byte(s): that half is rows x 64"
                            % (label, rows, size))
    if many_bytes > few_bytes:
        problems.append("one beat uploaded %d byte(s) on the arm with %d key(s) and %d byte(s) on the arm with"
                        " %d key(s): the bytes one beat transfers must not grow with the motion's key count"
                        % (few_bytes, few_keys, many_bytes, many_keys))
    return problems


class TheCountsTakeOverFromTheStopwatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = the_run()
        proc = run["proc"]
        if proc.returncode != 0:
            raise AssertionError("the window run this module reads ended rc=%d: %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        opened = payload("STATE", "opened")
        if opened.get("preview") != "real-time" or not opened.get("physics"):
            raise AssertionError("this window is not the real-time preview with a physics stepper"
                                 " (preview=%r physics=%r): its resident beat is what the beats below are made of"
                                 % (opened.get("preview"), opened.get("physics")))
        print("[T266] the arms: few=%d keys many=%d keys (per track %d / %d, span %d)"
              % (run["arms"]["few"]["keys"], run["arms"]["many"]["keys"], ARM_KEYS[0][1], ARM_KEYS[1][1], SPAN))

    def beats_readings(self):
        out = []
        for tag, name, data in the_run()["readings"]:
            if tag == "BEAT":
                record = dict(data)
                record["beat"] = name
                out.append(record)
        return out

    def arm_beats(self, label):
        out = []
        for tag, name, data in the_run()["readings"]:
            if tag == "ARM BEAT" and name.startswith(label + "-"):
                record = dict(data)
                record["beat"] = name
                out.append(record)
        return out

    def test_ten_paused_beats_skin_nothing(self):
        rows = the_run()["still"]
        problems = skin_problems(rows)
        found = by_name(rows)
        walked = [found["beats/beat-%d" % beat]["beats"] for beat in range(1, BEATS + 1)
                  if "beats/beat-%d" % beat in found]
        skins = [found["beats/beat-%d" % beat]["skin_count"] for beat in range(1, BEATS + 1)
                 if "beats/beat-%d" % beat in found]
        print("[T266] %r, %d beat(s) on one frame: the world advanced %s, skin_count per beat %s"
              % (STILL, BEATS, walked, skins))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_control_arm_skins_every_beat_the_physics_moves_a_bone(self):
        rows = the_run()["moving"]
        found = by_name(rows)
        skins = [found["beats/beat-%d" % beat]["skin_count"] for beat in range(1, BEATS + 1)
                 if "beats/beat-%d" % beat in found]
        print("[T266] the control arm %r: skin_count per beat %s" % (MOVING, skins))
        self.assertEqual(len(skins), BEATS,
                         "the control arm printed %d of the %d beats this criterion reads: %s"
                         % (len(skins), BEATS, fold(the_run_text())))
        self.assertEqual([one for one in skins if one < 1], [],
                         "the control arm %r skinned %s over its %d beats, and the physics really pushes a bone"
                         " there: a zero on the other arm would mean nothing if this counter never reads one"
                         % (MOVING, skins, BEATS))

    def test_ten_same_frame_beats_rebuild_no_cell(self):
        readings = self.beats_readings()
        before, after = view("paused-before"), view("paused-after")
        control = view("filter-after")
        problems = cell_problems(readings, before, after, control)
        print("[T266] ten paused beats: cell_rebuilds %s -> %s, cells_built %s -> %s, cells_total %s,"
              " beat_count %s -> %s; one filter switch %s -> %s"
              % (before.get("cell_rebuilds"), after.get("cell_rebuilds"), before.get("cells_built"),
                 after.get("cells_built"), after.get("cells_total"),
                 (readings[0].get("walked") or {}).get("from") if readings else None,
                 (readings[-1].get("walked") or {}).get("to") if readings else None,
                 after.get("cell_rebuilds"), control.get("cell_rebuilds")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_doubling_the_keys_does_not_grow_one_beats_upload(self):
        machines = (("few", ARM_KEYS[0][1]), ("many", ARM_KEYS[1][1]))
        arms = {label: payload("ARM", label) for label, _per in machines}
        beats = {label: self.arm_beats(label) for label, _per in machines}
        problems = upload_problems(arms["few"], arms["many"], beats["few"], beats["many"])
        print("[T266] one beat, two arms in one window: keys %d -> %d, uploaded_bone_matrix_bytes/beat %s vs %s"
              % (arms["few"]["keys"], arms["many"]["keys"],
                 [((reading.get("ledger") or {}).get("uploaded_bone_matrix_bytes")) for reading in beats["few"]],
                 [((reading.get("ledger") or {}).get("uploaded_bone_matrix_bytes")) for reading in beats["many"]]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_re_skin_that_follows_the_beat_is_named(self):
        """反证：把"每一拍都重蒙"塞回读数里，第一条必须红，且点名判什么 / 期望什么 / 实际拿到什么。"""
        rows = [dict(row) for row in the_run()["still"]]
        harmed = False
        for row in rows:
            if row["name"] == "beats/beat-2":
                row["skin_count"] = 1
                harmed = True
        self.assertTrue(harmed, "the reading this counter-proof doctors carries no beat-2 point at all: %s"
                        % [row["name"] for row in rows][:8])
        problems = skin_problems(rows)
        print("[T266] the doctored re-skin: %s" % (problems[:2],))
        self.assertTrue(problems, "a beat that skinned once got past this criterion: its zero means nothing")
        self.assertTrue(any("beat-2" in line and "expected 0" in line for line in problems),
                        "the red did not name the point, the expected count and the count it read: %s"
                        % "\n".join(problems))

    def test_a_cell_rebuild_that_follows_the_beat_is_named(self):
        """反证：把"每一拍重建一次"塞回读数里，第二条必须红。"""
        readings = [dict(record) for record in self.beats_readings()]
        harmed = False
        for record in readings:
            if record["beat"] == "beat-4":
                record["view"] = dict(record["view"])
                record["view"]["cell_rebuilds"] = number(record["view"], "cell_rebuilds", "beat-4") + 1
                harmed = True
        self.assertTrue(harmed, "the readings this counter-proof doctors carry no beat-4 at all")
        problems = cell_problems(readings, view("paused-before"), view("paused-after"), view("filter-after"))
        print("[T266] the doctored rebuild: %s" % (problems[:2],))
        self.assertTrue(problems, "a beat that rebuilt the cell list once got past this criterion")
        self.assertTrue(any("beat-4" in line and "increment of 0" in line for line in problems),
                        "the red did not name the beat, the expected increment and the increment it read: %s"
                        % "\n".join(problems))

    def test_upload_bytes_that_follow_the_keys_are_named(self):
        """反证：把"字节数跟着键数走"塞回读数里，第三条必须红。"""
        arms = {label: payload("ARM", label) for label, _per in ARM_KEYS}
        few_beats = [dict(record) for record in self.arm_beats("few")]
        many_beats = [dict(record) for record in self.arm_beats("many")]
        last = many_beats[-1]
        last["ledger"] = dict(last["ledger"])
        #   这一臂量的那一半是骨矩阵流（本票）：把它翻倍，第三条必须红。
        last["ledger"]["uploaded_bone_matrix_bytes"] = (
            number(last["ledger"], "uploaded_bone_matrix_rows", "the many arm") * 64 * 2)
        problems = upload_problems(arms["few"], arms["many"], few_beats, many_beats)
        print("[T266] the doctored bytes: %s" % (problems[:2],))
        self.assertTrue(problems, "an arm whose bytes doubled with its keys got past this criterion")
        self.assertTrue(any("must not grow with the motion's key count" in line for line in problems),
                        "the red did not name the two byte counts and the two key totals: %s"
                        % "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
