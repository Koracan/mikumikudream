#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条 motion_delete_key 的端到端成本：轨上键数 vs 文档里别的轨（票 19 的那把尺子）。

票 04 第七条说「一条 motion_delete_key 的端到端成本与整份动作的键数无关」。今天有两套互相矛盾的
读数：交接文件那套在只有一条轨的工程上量到 10 -> 1000 键涨 4.5 倍（之后平），票 04 核对那套在
miku.pmx + lamb-long.vmd（83 条带键的骨轨）上量到 400 -> 6400 键一路平。两套读数各自都只动了
一个旋钮，却都没有把两个变量分开：被删那条轨上的键数，与文档里别的轨（别的键）。

这一份就是那把尺子，一次跑、一台窗口、一条计时路径（产品进程里 mmdm.invoke_operator 前后各一次
perf_counter），把这四族场景都量一遍：

* single-loaded-N / single-built-N：交接文件那一套的工程形状 —— 工程里只有一条轨。前者把
  那份轨从一份生成的 VMD 里装进来（键一次到位），后者用 N 次 motion_set_key 把它一条一条写出来
  （「键是怎么进去的」是这条读数的一个对照臂）。这一族里「轨上键数」与「文档里的键」是同一个数，
  正是交接文件那套读数分不开的那一对。同一族还各跑一遍 physics=on：交接文件那份读数没有说物理是
  关的（票 04 核对那份说了），而写一个键要不要让世界走过一遍，正是「别的东西」的一项候选。
* lamb-track-*：票 04 核对那一套的工程形状 —— miku.pmx + lamb-long.vmd，被删的是文档自己的轨
  （键最少的 / 键最多的那条），一个键都不新写。轨上键数从 1 到 835，文档里的东西一个字没动。
* lamb-probe-N：票 19 要的那一格 —— 同一份工程里既有 lamb-long 的 83 条带键骨轨，被删的那条轨
  又是 10 / 400 / 1000 / 1600 / 5000 / 6400 键。样本 = lamb-long.vmd 原文加上那条探针轨（键由
  tools/mmd_harness/vmd.py 的字节布局一次写入，不是一条条点出来的），于是「轨上键数」只动那一格。
* tracks-N：把「别的轨」这一项单独抽出来 —— 生成的 VMD 里 N 条轨、每条 1 个键，被删的永远是同一条
  探针轨（1 个键、同一根骨）。N = 1 / 10 / 83 三档上键数只从 1 涨到 83，轨数却涨 83 倍：这一族与
  lamb-track-densest（83 条轨、14901 个键）合起来，就把「键数」与「轨数」分开了。

## 每一档量什么、怎么量

一个括号 = 一条产品命令，计时在产品进程里：脚本自己用 perf_counter 夹住那一次
mmdm.invoke_operator，交回微秒。调用方那一侧的往返不进读数（它会把窗口与端口的固定开销摊进来），
这与交接文件那条路同形。每档五个电池：

* state × SAMPLES：纯读的底噪（同一个 state 算子，写一个键都不做）。
* delete-cold × SAMPLES：删一条已经在轨上的键，随后（不计时）把那条键写回去。第一次触碰这条轨
  的那一下就在这个电池的第一个样本里。
* delete-warm × SAMPLES：同一批帧再删一遍 —— 与上一臂之差就是「首次触碰」那一项。
* set × SAMPLES：在同一条轨已有的帧上改写（键数不动），与删键互为对照。
* digest(edit_data) × DIGEST_SAMPLES：整份编辑数据的一份内容摘要要多久。它替「一次写重建了几份
  身份」这个问题给出一个外部可比的大小；一次写真的调用了几次 merkle_identity 这一格今天没有产品
  读数，所以这条待测项不下那个结论（见读数格 merkle_identity_per_write）。

## 两个括号形状（为什么同一档里既有电池也有逐条请求）

默认的五个电池是**一条请求量完一串样本**：控制口一轮只处理一条请求，一条样本一条请求会把那一轮的
等待摊到每一个样本上。single-loaded-1000-per-request 那一档把同一份工程、同一条轨、同一批样本拆成
一条样本一条请求，于是它与 single-loaded-1000 的差**不是算子的账**，是那个形状的固定开销 —— 两套旧
读数在绝对量级上对不上（交接文件 0.6 ms、票 04 核对 0.7-0.8 ms、这里 0.1-0.3 ms），这一格就是给那
个差别留的位子。

每档报 p50 与 p95（最近秩：第 ceil(0.95 n) 小的那一个），样本数是 SAMPLES。绝对毫秒只记不判：
这一条待测项一条判词都没有，红了只可能是前提或身份坏了（写被拒绝、轨找不到、声明与真的跑的那条命令
对不上）。

## 身份

声明的 command 那一格是一条真的跑过的产品命令的逐字文本：single-loaded-10 那一档的第一个
删键样本（センター 的 0 帧）。run() 交回的就是它，并且真的跑过的那条脚本必须与它逐字相同（对不上
就红）。其余各档发的是同一条命令的另一种实参（同一个算子、同一个计时壳），它们的骨名与帧号逐档进读数
（bin.<档>.bone / bin.<档>.first_frame），读的人不必猜。

## 复用，不新造第二份

起窗口 / 发一条请求 = tests/control_port_support.py 的 Port 与 run_code；真资产 =
tests/ground_truth.py（缺 ⇒ 红，不 skip）；临时根 = tests/tmp_root.py 那一个；VMD 字节 =
tools/mmd_harness/vmd.py；倍数样本的帧与值 = tools/mmd_harness/scale_motion.py；待测项声明 =
benchmarks/registry.py 的 bench_item。
"""
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                              # noqa: E402 —— 真资产的定位与红契约
import tmp_root                                  # noqa: E402 —— 临时文件的唯一落点
from control_port_support import Port, run_code  # noqa: E402 —— 起窗口 / 发一条请求：只有一份实现
from gui_shell_support import gui_environment     # noqa: E402 —— 窗口二进制在哪：只有一份实现
from mmd_harness import scale_motion, vmd        # noqa: E402 —— VMD 字节布局与倍数样本：只有一份实现

from registry import bench_item                  # noqa: E402 —— 待测项那份声明的唯一实现

#: 本文件的名字（读数里那一格 item_argv 按它拼）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]

#: 每档的样本数（票 19 要至少 30；p95 要看得住，给到 40）。
SAMPLES = 40
#: 整份编辑数据一份内容摘要量几次（它只用来给「重建身份」一个外部大小，不是这条读数的判据）。
DIGEST_SAMPLES = 10

#: 这份模型上那根中心骨（交接文件那套读数用的就是它；miku.pmx 有它）。
CENTER_BONE = u"\u30bb\u30f3\u30bf\u30fc"

#: 各族的键数档与轨数档。
SINGLE_KEYS = (10, 1000, 5000)                  # 工程里只有这一条轨（交接文件那份工程形状）
BUILT_KEYS = (1000, 5000)                       # 同一条轨、键一条条点出来（对照臂）
PROBE_KEYS = (10, 400, 1000, 1600, 5000, 6400)  # 既有 lamb 的 83 条轨，探针轨又是这么多键
TRACK_SCALES = (1, 10, 83)                      # N 条轨、每条 1 个键（被删的那条永远只有 1 个键）

#: 帧域与真动作同一条（lamb-long.vmd 是 0..7191），于是各档之间没有「帧深」这一项。
SPAN = scale_motion.DEFAULT_SPAN

#: 那几条不计时的写用掉的偏移：值每次都不同（同一个值再写一遍是写回缝的短路）。
RESTORE_BASE = 0.5
REWRITE_BASE = 0.25
DIGEST_WARM_BASE = 2.5


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    """待测项自己的原始输出行（runner 把最后几行抄进结果文件的转录块，红了也在那里看得见）。"""
    print("[BENCH] " + line, flush=True)


def bone_source(name):
    """骨名在脚本里的写法：非 ASCII 一律写成四位十六进制的转义形式，于是本文件的字面量与发出去的脚本都是 ASCII。"""
    out = []
    for character in name:
        out.append(character if ord(character) < 128 else "\\u%04x" % ord(character))
    return "".join(out)


def delete_command(bone, frame):
    """一条删键的产品命令（逐字）：这是这条待测项量那一条命令。"""
    return "mmdm.invoke_operator('motion_delete_key', bone='%s', frame=%d)" % (bone_source(bone), frame)


def set_command(bone, frame, value):
    """一条写键的产品命令（逐字）：计时的那一次与不计时的还原都用同一条。"""
    return ("mmdm.invoke_operator('motion_set_key', bone='%s', frame=%d, translation=[%.6f, %.6f, %.6f])"
            % (bone_source(bone), frame, value, value / 2.0, value / 3.0))


def state_command():
    """纯读底噪那一条：会话此刻的状态（一次写都不做）。"""
    return "mmdm.invoke_operator('state')['data']"


def digest_command():
    """整份编辑数据的一份内容摘要（点名要它，所以这条命令自己付那一份）。"""
    return ("mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None',"
            " preview='None')['data']")


def timed_script(command):
    """一个括号：这条产品命令在产品进程里自己量（perf_counter 前后各一次），交回微秒。"""
    return ("import time\n"
            "import mmdm\n"
            "t0 = time.perf_counter()\n"
            "%s\n"
            "result = (time.perf_counter() - t0) * 1000000.0" % command)


DIGEST_SCRIPT = timed_script(digest_command())


def percentile(values, fraction):
    """最近秩分位：第 ceil(fraction * n) 小的那一个（p95 / 40 个样本取第 38 小的那一个）。"""
    ordered = sorted(values)
    if not ordered:
        return None
    index = int(math.ceil(fraction * len(ordered))) - 1
    return ordered[max(0, min(index, len(ordered) - 1))]


def median(values):
    return percentile(values, 0.5)


def sample_frame(frames, index, count):
    """第 index 个样本用那一帧：把这一档的帧均匀走一遍（同一帧在一档里可能被删多次）。"""
    return frames[(index * len(frames)) // count]


class Session(object):
    """一台离屏窗口 + 一个装载好的会话：一个括号就是一条请求，计时在产品进程里。"""

    def __init__(self, label):
        self.port = Port(label=label)

    def close(self):
        self.port.close()

    def run(self, code):
        """跑一段会话脚本（不带 import mmdm），交回答案里的 result。"""
        answer = run_code(self.port.port, "import mmdm\n" + code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s"
                                 % (fold(code), fold(json.dumps(answer, ensure_ascii=False))))
        return answer.get("result")

    def timed(self, script):
        """发一个括号，交回它自己量的那一个微秒数。"""
        answer = run_code(self.port.port, script)
        if answer.get("status") != "ok":
            raise AssertionError("a bracket did not run: %s"
                                 % fold(json.dumps(answer, ensure_ascii=False)))
        return float(answer["result"])

    def battery(self, script):
        """发一个电池，交回它自己量的那一串微秒数（一次请求里量完一串样本）。"""
        answer = run_code(self.port.port, script)
        if answer.get("status") != "ok":
            raise AssertionError("a battery did not run: %s"
                                 % fold(json.dumps(answer, ensure_ascii=False)))
        values = answer.get("result")
        if not isinstance(values, list) or not values:
            raise AssertionError("a battery came back with no sample at all: %r" % (values,))
        return [float(value) for value in values]

    def rows(self):
        """这一份文档的行模型里那些骨行（每行带着它自己那条轨的帧号）。"""
        data = self.run("result = mmdm.invoke_operator('row_model')['data']")
        rows = data.get("rows") if isinstance(data, dict) else None
        return [row for row in (rows or []) if row.get("kind") == "bone"]


def open_document(session, model, motion=None, physics="off"):
    """开场：空工程 -> 追加这一份模型 -> 物理按这一档的声明 -> （要动作时）装上它。-> 骨行。"""
    session.run("mmdm.invoke_operator('new_project')['data']")
    session.run("mmdm.invoke_operator('add_model', path=%r)['data']" % model)
    session.run("mmdm.invoke_operator('switch_physics', on=%r)['data']" % physics)
    if motion is not None:
        session.run("mmdm.invoke_operator('open_motion', path=%r)['data']" % motion)
    return session.rows()


def track_row(rows, bone):
    for row in rows:
        if row.get("name") == bone:
            return row
    raise AssertionError("this document has no bone row named %r (its first rows are: %s)"
                         % (bone, ", ".join(row.get("name") or "" for row in rows[:8])))


def document_shape(rows):
    """这份文档有几条带键的轨、一共几个键（逐档进读数：两族的差别就在这两格上）。"""
    with_keys = [row for row in rows if row.get("key_frames")]
    return {"tracks": len(with_keys), "keys": sum(len(row["key_frames"]) for row in with_keys)}


def single_track_sample(sample_dir, keys):
    """工程里只有一条轨：一份只有这根骨、keys 个键的 VMD（键一次到位）。"""
    path = os.path.join(sample_dir, "single-track-%d.vmd" % keys)
    return scale_motion.build_sample(path, [CENTER_BONE], keys)["path"]


def lamb_with_probe_sample(sample_dir, keys, bone, lamb):
    """lamb-long.vmd 原文 + 一条探针轨（keys 个键）：文档里别的轨一个字不动。"""
    source = vmd.read(lamb)
    frames = scale_motion.frames_of(keys, SPAN)
    block = vmd.canonical_block(vmd.LINEAR)
    bones = list(source.bones) + [vmd.Bone(bone, frame, scale_motion.value_of(1, index),
                                           (0.0, 0.0, 0.0, 1.0), block)
                                  for index, frame in enumerate(frames)]
    bones.sort(key=lambda record: (record.name, record.frame))
    path = os.path.join(sample_dir, "lamb-probe-%d.vmd" % keys)
    with open(path, "wb") as handle:
        handle.write(vmd.build(vmd.Vmd(model_name=source.model_name, bones=bones)))
    return path


def pick_probe_bone(session, rows):
    """探针轨用哪根骨：lamb 里没有键的第一根（写进去再删掉，能写才算）。"""
    for row in rows:
        if row.get("key_frames"):
            continue
        name = row.get("name") or ""
        try:
            session.run(set_command(name, 0, 0.001))
            session.run(delete_command(name, 0))
        except AssertionError:
            continue
        return name
    raise AssertionError("no bone without keys accepted a key write, so the probe track has no track"
                         " to live on (a document needs one free bone)")


def battery_script(commands, before=None, after=None):
    """一个电池的脚本：每条被计时的命令都用自己的 perf_counter 夹住（计时仍在产品进程里）。

    before / after 是夹在每一条被计时命令前后那一条不计时的产品命令（预热、还原）。一条请求量完
    一整串样本，是因为控制口一轮只处理一条请求（它的轮询间隔就是每条请求的固定开销），一条样本一条
    请求会把几十秒花在等轮询上；被计时的那几下与拆成一条条请求时逐字相同。
    """
    lines = ["import time", "import mmdm", "samples = []"]
    for index, command in enumerate(commands):
        if before is not None:
            lines.append(before[index])
        lines.extend(["t0 = time.perf_counter()", command,
                      "samples.append((time.perf_counter() - t0) * 1000000.0)"])
        if after is not None:
            lines.append(after[index])
    lines.append("result = samples")
    return "\n".join(lines)


def samples_of(session, commands, before=None, after=None, per_request=False):
    """一串样本：要么一条请求量完（电池），要么一条样本一条请求（另一个括号形状，见下）。

    per_request 那一档是**另一个计时形状**的对照臂：控制口一轮只处理一条请求，所以一条样本一条请求
    会把那一轮的开销摊到每一个样本上。它量的是「一条脚本里的第一次调用」，不是算子的稳态成本 ——
    两个形状都在读数里，读的人看得见差在哪一格。
    """
    if not per_request:
        return session.battery(battery_script(commands, before=before, after=after))
    values = []
    for index, command in enumerate(commands):
        if before is not None:
            session.run(before[index])
        values.append(session.timed(timed_script(command)))
        if after is not None:
            session.run(after[index])
    return values


def state_battery(session, per_request=False):
    """纯读底噪：同一个 state 算子量 SAMPLES 次。"""
    return samples_of(session, [state_command()] * SAMPLES, per_request=per_request)


def delete_battery(session, bone, frames, base, alone_first=False, per_request=False):
    """一个删键电池：删一条已经在轨上的键（计时），随后把那条键写回去（不计时）。-> (微秒, 脚本)。

    alone_first 那一条单独发出去：声明里那一格逐字就是它，所以它得真的是一条被发过的请求。
    """
    commands = [delete_command(bone, sample_frame(frames, index, SAMPLES)) for index in range(SAMPLES)]
    restores = [set_command(bone, sample_frame(frames, index, SAMPLES), base + index * 0.0001)
                for index in range(SAMPLES)]
    scripts = [timed_script(command) for command in commands]
    readings = []
    start = 0
    if alone_first:
        readings.append(session.timed(scripts[0]))
        session.run(restores[0])
        start = 1
    readings += samples_of(session, commands[start:], after=restores[start:], per_request=per_request)
    return readings, scripts


def rewrite_battery(session, bone, frames, per_request=False):
    """一个改写电池：在同一条轨已有的帧上改写（键数不动，与删键互为对照）。"""
    commands = [set_command(bone, sample_frame(frames, index, SAMPLES), REWRITE_BASE + index * 0.0001)
                for index in range(SAMPLES)]
    return samples_of(session, commands, per_request=per_request)


def digest_battery(session, bone, frames, per_request=False):
    """整份编辑数据的一份内容摘要，每量一次之前先写一个键（版本动了，摘要才要真的算）。"""
    warms = [set_command(bone, sample_frame(frames, index, DIGEST_SAMPLES),
                         DIGEST_WARM_BASE + index * 0.0001) for index in range(DIGEST_SAMPLES)]
    return samples_of(session, [digest_command()] * DIGEST_SAMPLES, before=warms,
                      per_request=per_request)


def build_keys_script(bone, keys):
    """把 keys 个键一条一条写出来（不计时的设置那一半）：同一条产品命令，帧逐条不同。"""
    return ("for index in range(%d):\n"
            "    mmdm.invoke_operator('motion_set_key', bone='%s', frame=index,"
            " translation=[0.01, 0.005, 0.003333])\n"
            "result = True" % (keys, bone_source(bone)))


def measure_bin(session, label, bone, frames, shape, first_frame, alone_first=False,
                per_request=False):
    """一档：纯读底噪 -> 删键（冷）-> 删键（暖）-> 改写 -> 整份摘要。"""
    note("bin %s: bone=%s track_keys=%d document_tracks=%d document_keys=%d"
         % (label, bone, len(frames), shape["tracks"], shape["keys"]))
    state_us = state_battery(session, per_request=per_request)
    cold, scripts = delete_battery(session, bone, frames, RESTORE_BASE, alone_first=alone_first,
                                   per_request=per_request)
    warm, _other = delete_battery(session, bone, frames, RESTORE_BASE + 1.0,
                                  per_request=per_request)
    rewrite_us = rewrite_battery(session, bone, frames, per_request=per_request)
    digest_us = digest_battery(session, bone, frames, per_request=per_request)
    return {"label": label, "bone": bone, "track_keys": len(frames),
            "document_tracks": shape["tracks"], "document_keys": shape["keys"],
            "first_frame": first_frame, "state": state_us, "cold": cold, "warm": warm,
            "rewrite": rewrite_us, "digest": digest_us, "scripts": scripts}


def describe(bin_record):
    """一档的那一行（原始读数；判词在这里一格都没有）。"""
    state_p50, state_p95 = median(bin_record["state"]), percentile(bin_record["state"], 0.95)
    delete_p50, delete_p95 = median(bin_record["cold"]), percentile(bin_record["cold"], 0.95)
    return ("bin %-18s bone=%-6s track_keys=%-5d doc_tracks=%-3d doc_keys=%-6d |"
            " state p50=%7.1f p95=%7.1f | delete p50=%7.1f p95=%7.1f (warm %7.1f, first %7.1f) |"
            " least %7.1f | minus state %7.1f | set p50=%7.1f | digest(edit_data) p50=%8.1f"
            % (bin_record["label"], bin_record["bone"], bin_record["track_keys"],
               bin_record["document_tracks"], bin_record["document_keys"], state_p50, state_p95,
               delete_p50, delete_p95, median(bin_record["warm"]), bin_record["cold"][0],
               min(delete_p50, median(bin_record["warm"])), delete_p50 - state_p50,
               median(bin_record["rewrite"]), median(bin_record["digest"])))


def bin_readings(bin_record):
    """一档的全部读数格（读的人按档名取，不必解析那一行散文）。"""
    label = bin_record["label"]
    state_p50 = median(bin_record["state"])
    delete_p50 = median(bin_record["cold"])
    cells = {
        "bone": bin_record["bone"],
        "track_keys": bin_record["track_keys"],
        "document_tracks": bin_record["document_tracks"],
        "document_keys": bin_record["document_keys"],
        "first_frame": bin_record["first_frame"],
        "samples": SAMPLES,
        "state_p50_us": round(state_p50, 3),
        "state_p95_us": round(percentile(bin_record["state"], 0.95), 3),
        #   delete_p50_us 取两臂里小的那一个（同一条命令的两次独立测量，干扰只会加上去）；
        #   冷 / 暖两臂各自的中位与冷臂的 p95 分别成格，读的人看得见那一格是怎么来的。
        "delete_p50_us": round(min(delete_p50, median(bin_record["warm"])), 3),
        "delete_p95_us": round(percentile(bin_record["cold"], 0.95), 3),
        "delete_cold_p50_us": round(median(bin_record["cold"]), 3),
        "delete_warm_p50_us": round(median(bin_record["warm"]), 3),
        "delete_first_sample_us": round(bin_record["cold"][0], 3),
        "delete_minus_state_us": round(min(delete_p50, median(bin_record["warm"])) - state_p50, 3),
        "set_p50_us": round(median(bin_record["rewrite"]), 3),
        "digest_edit_data_p50_us": round(median(bin_record["digest"]), 3),
    }
    return {"bin.%s.%s" % (label, name): value for name, value in cells.items()}


def least_p50(bin_record):
    """这一档的删键成本（p50）：取冷 / 暖两臂里小的那一个（两臂量的是同一条命令）。"""
    return min(median(bin_record["cold"]), median(bin_record["warm"]))


def ratio_of(bins, later, earlier):
    """两档的比（同一把尺子、同一次跑）：读的人不必自己拿计算器。"""
    by_label = {record["label"]: record for record in bins}
    if later not in by_label or earlier not in by_label:
        return None
    first = least_p50(by_label[earlier])
    second = least_p50(by_label[later])
    if not first:
        return None
    return round(second / first, 3)


def declared_command():
    """声明里那一格的唯一一份：run() 交回的就是它（结果文件里那一行与源码里的字面量不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == "single_key_write_cost":
            return entry["command"]
    raise AssertionError("this module declares no item named single_key_write_cost")


def single_key_write_cost():
    """待测项：一档一档地量，交回那张表与它的身份。"""
    declared = declared_command()
    reference = timed_script(delete_command(CENTER_BONE, 0))
    if reference != declared:
        raise AssertionError("the command line this item declares is not the bracket it runs: the"
                             " handoff's first delete is %r while the declaration spells %r"
                             % (reference, declared))
    model = ground_truth.require_miku()
    motion = ground_truth.require_lamb()
    sample_dir = os.path.join(tmp_root.tmp_dir("bench-single-key-write-cost"), "samples")
    if os.path.isdir(sample_dir):
        shutil.rmtree(sample_dir)
    os.makedirs(sample_dir, exist_ok=True)
    note("the assets this ruler uses: model=%s motion=%s" % (model, motion))
    session = Session(label="bench-single-key-write-cost")
    bins = []
    try:
        if session.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold(" | ".join(session.port.lines[-6:])))
        #   第一族：工程里只有一条轨（交接文件那份工程形状），物理关与物理开各一遍。
        for keys in SINGLE_KEYS:
            path = single_track_sample(sample_dir, keys)
            for physics, suffix in (("off", ""), ("on", "-physics-on")):
                rows = open_document(session, model, path, physics=physics)
                row = track_row(rows, CENTER_BONE)
                bins.append(measure_bin(session, "single-loaded-%d%s" % (keys, suffix), CENTER_BONE,
                                        row["key_frames"], document_shape(rows),
                                        row["key_frames"][0],
                                        alone_first=(keys == SINGLE_KEYS[0] and physics == "off")))
        #   对照臂：同一个工程、同一条轨，样本一条一条请求（「括号形状」这一项）。
        rows = open_document(session, model, single_track_sample(sample_dir, SINGLE_KEYS[1]))
        row = track_row(rows, CENTER_BONE)
        bins.append(measure_bin(session, "single-loaded-%d-per-request" % SINGLE_KEYS[1], CENTER_BONE,
                                row["key_frames"], document_shape(rows), row["key_frames"][0],
                                per_request=True))
        #   对照臂：同一条轨，键一条一条点出来（「键是怎么进去的」这一项）。
        for keys in BUILT_KEYS:
            rows = open_document(session, model)
            session.run(build_keys_script(CENTER_BONE, keys))
            rows = session.rows()
            row = track_row(rows, CENTER_BONE)
            bins.append(measure_bin(session, "single-built-%d" % keys, CENTER_BONE,
                                    row["key_frames"], document_shape(rows), row["key_frames"][0]))
        #   第二族：lamb-long 那份工程自己的轨，键最少与最多的两条（一个键都不新写）。
        rows = open_document(session, model, motion)
        with_keys = sorted([row for row in rows if row.get("key_frames")],
                           key=lambda row: len(row["key_frames"]))
        for label, row in (("lamb-track-fewest", with_keys[0]), ("lamb-track-densest", with_keys[-1])):
            bins.append(measure_bin(session, label, row["name"], row["key_frames"],
                                    document_shape(rows), row["key_frames"][0]))
        #   第三族：把「别的轨」抽出来 —— N 条轨、每条 1 个键，被删的是同一条探针轨（同 1 个键）。
        rows = open_document(session, model)
        probe = pick_probe_bone(session, rows)
        spare = [row["name"] for row in session.rows()
                 if not row.get("key_frames") and row.get("name") != probe]
        for tracks in TRACK_SCALES:
            names = [probe] + spare[:max(0, tracks - 1)]
            if len(names) < tracks:
                raise AssertionError("this model has only %d free bones, so a %d-track sample cannot"
                                     " be built without putting keys on a bone that already has"
                                     " them" % (len(names), tracks))
            path = scale_motion.build_sample(os.path.join(sample_dir, "tracks-%d.vmd" % tracks),
                                             names, 1)["path"]
            rows = open_document(session, model, path)
            row = track_row(rows, probe)
            bins.append(measure_bin(session, "tracks-%d" % tracks, probe, row["key_frames"],
                                    document_shape(rows), row["key_frames"][0]))
        #   第四族：同一份工程里既有那 83 条带键的骨轨，探针轨又是 N 个键（两个变量分开了）。
        rows = open_document(session, model)
        note("the probe track lives on the bone %r (no key of that motion lands on it)" % probe)
        for keys in PROBE_KEYS:
            path = lamb_with_probe_sample(sample_dir, keys, probe, motion)
            rows = open_document(session, model, path)
            row = track_row(rows, probe)
            bins.append(measure_bin(session, "lamb-probe-%d" % keys, probe, row["key_frames"],
                                    document_shape(rows), row["key_frames"][0]))
        state = session.run("result = mmdm.invoke_operator('state')['data']")
    finally:
        session.close()

    for record in bins:
        note(describe(record))
    #   第一个样本单独看一眼：第一次触碰那条轨的那一下贵不贵（冷那一臂里就有它）。
    note("the first sample of the cold arm against that arm's median: %s"
         % " | ".join("%s %.1f vs %.1f" % (record["label"], record["cold"][0], median(record["cold"]))
                      for record in bins))
    readings = {}
    for record in bins:
        readings.update(bin_readings(record))
    ratios = (("single_5000_over_10", "single-loaded-5000", "single-loaded-10"),
              ("single_built_1000_over_loaded_1000", "single-built-1000", "single-loaded-1000"),
              ("single_built_5000_over_loaded_5000", "single-built-5000", "single-loaded-5000"),
              ("lamb_probe_5000_over_10", "lamb-probe-5000", "lamb-probe-10"),
              ("lamb_probe_6400_over_400", "lamb-probe-6400", "lamb-probe-400"),
              ("lamb_track_densest_over_fewest", "lamb-track-densest", "lamb-track-fewest"),
              ("lamb_densest_over_single_1000", "lamb-track-densest", "single-loaded-1000"),
              ("tracks_83_over_1", "tracks-83", "tracks-1"),
              ("per_request_over_battery", "single-loaded-1000-per-request",
               "single-loaded-1000"),
              ("lamb_densest_over_tracks_83", "lamb-track-densest", "tracks-83"),
              ("single_5000_over_10_physics_on", "single-loaded-5000-physics-on",
               "single-loaded-10-physics-on"),
              ("single_1000_physics_on_over_off", "single-loaded-1000-physics-on",
               "single-loaded-1000"),
              ("single_5000_physics_on_over_off", "single-loaded-5000-physics-on",
               "single-loaded-5000"))
    for name, later, earlier in ratios:
        value = ratio_of(bins, later, earlier)
        readings["ratio.%s" % name] = value if value is not None else "not measured"
    note("the ratios this table reads off (delete p50, the least of the two arms, one run): %s"
         % " | ".join("%s = %s" % (name, readings["ratio.%s" % name]) for name, _later, _earlier in ratios))
    #   这一格是那条判据的替代品：一次写里真的调用了几次 merkle_identity，产品今天没有一格读数说得出来
    #   （那次插桩已经还原），所以这里只把「整份编辑数据的一份内容摘要」这个大小摆在旁边。
    readings["merkle_identity_per_write"] = ("not a reading: one write's merkle_identity call count is"
                                             " not measurable without instrumentation (the digests"
                                             " the product reports are content digests named by a"
                                             " request, not identity rebuilds)")
    headline = [record for record in bins if record["label"] == "lamb-probe-5000"]
    readings["headline_bin"] = "lamb-probe-5000"
    readings["duration_ms"] = round(least_p50(headline[0]) / 1000.0, 3) if headline else None
    readings["item_argv"] = "python benchmarks/run_bench.py --_item %s:single_key_write_cost" % MODULE
    readings["ruler"] = ("perf_counter around one mmdm.invoke_operator inside the product process,"
                         " %d samples per arm, p50 / p95 nearest-rank" % SAMPLES)
    return {"command": declared,
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": state.get("preview"),
            "world_frame": "cursor frame %s (the world's own position is not a reading)"
                           % state.get("frame"),
            "start_frame": state.get("start_frame"),
            "readings": readings}


#   声明放在最后：第 4 个位置参数是对象引用，所以那个函数必须已经存在；标记与声明两半都有，
#   收集（父进程）一次都不 import 这个模块。
# BENCH-ITEM: single_key_write_cost -- one motion_delete_key's cost against the keys on the deleted track and against the other tracks of the same document
BENCH_ITEMS = (
    bench_item("single_key_write_cost",
               "the contract this reads is ticket 04's seventh criterion: one motion_delete_key costs"
               " the same whatever the motion's key count is. Two readings disagree today (a 4.5x step"
               " from 10 to 1000 keys on a one-track document, flat from 400 to 6400 on miku +"
               " lamb-long), and neither separated the two variables: the keys on the deleted track,"
               " and the other tracks of the same document. This item measures BOTH with one ruler -"
               " perf_counter around one mmdm.invoke_operator inside the product process, 40 samples"
               " per arm, p50 and p95 - on one offscreen window: a one-track document at 10 / 1000 /"
               " 5000 keys with physics off and with physics on (loaded from a generated VMD, and"
               " built by hand at 1000), the lamb-long document's own fewest-key and densest tracks,"
               " N tracks of one key each (N = 1 / 10 / 83, the deleted track always the same one-key"
               " track), and the same lamb-long document with a probe track of 10 / 400 / 1000 / 1600 /"
               " 5000 / 6400 keys. A state read is the read-only floor each arm is reported against,"
               " and one whole edit-data digest is measured beside it as the size of one rebuilt"
               " identity. No judgement: absolute milliseconds are recorded, never compared against a"
               " stored baseline",
               ("import time\n"
                "import mmdm\n"
                "t0 = time.perf_counter()\n"
                "mmdm.invoke_operator('motion_delete_key', bone='\\u30bb\\u30f3\\u30bf\\u30fc', frame=0)\n"
                "result = (time.perf_counter() - t0) * 1000000.0"),
               single_key_write_cost),
)
