#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条会话上的动作的代价不随工程规模长：票 03 从 tests/test_109 搬过来的**计时那一半**。

结论依赖墙钟的判据有自己的入口（mise run bench），判据只许**同一次跑内的两臂之差**。
行为那一半（那四相的调用差必须为 0、一条编辑命令一遍摘要都不算、每次编辑真的改了值、样本形状）留在
tests/test_109_the_cost_stops_growing_with_the_project_size.py 的**快档**里 —— 档位语义一个字没动，
那一半照旧跑它那一台真窗口。这一份只带**结论依赖墙钟**、今天还量得出来的那一条。

## 这一条待测项：只记

编辑那一条（编辑命令除摘要之外那笔账的涨幅）随它的分母一起退场：它减的是相位账里的 edit_digest.ms，
而那一格今天没有任何生产者（digest 算子在 edit_data 这一档答的是这一版的 identity，不再计一份摘要的
耗时；Phase::EditDigest 整棵树上没有一处 note 进去），所以"除摘要之外那笔账"没有分母可减，旧读数会在
每一次跑里红在一个不存在的格上。读数要重新立，得先让产品真的报出那份摘要的耗时。

* read_only_command_slope：同一段只读脚本（选一根骨 + 擦到它已经站着的帧）在 1x / 2x / 4x 动作规模上
  的那一次往返（duration_ms，调用方这一侧量的），逐对算微秒 / 键的斜率 —— **只转录，不判**。三档各自的
  毫秒与键数、相邻两档的
  斜率都进读数，而这条读数里没有一个数会变成判词：它不抛、不让那条读数是 void、也不让整趟跑退出码 11。
  它什么时候该重新立，写在读数里那一格 restand_on_reading：产品能为一条只读遍历自报「这一趟访问了几个
  键」时，判据按那个计数重立；绝对毫秒继续只记不判。

## 判据的形状（这一份不许越界）

* **同一次跑内的两臂之比**：三档规模在**同一台窗口**上先后量出（一台窗口量一档会让窗口自己的预热落进
  那一档的第一个括号里，两档就不可比），每一档取重复里**最小的那一次**（min-of-N：干扰最少的那一份；为什么
  取最小值见下面 READ_REPEATS 那段注释）。
* **绝对读数只记不判**：每一档的 duration_ms 与样本的键数都进结果文件，两档之间只写斜率，不判它。
  **不与存盘基线比**：这一份一次都不读上一次跑的数。
* 只读这一条今天一个判词都没有，它的反证是同一条拼法在注入老闸那次跑里的红（tests/test_267）。

## 复用，不新造第二份

起窗口 / 发一条请求 / 收那一封五格的答案 = tests/control_port_support.py 的 Port 与 run_code；
真资产定位 = tests/ground_truth.py
（缺 ⇒ **红**，不 skip）；倍数样本 = tools/mmd_harness/scale_motion.py；临时根 = tests/tmp_root.py
那**一个**（样本落在这个条目自己的临时目录下面）—— 搬了家也不多出第二个落点。bracket()（发一条请求并
等它的五格答案 + 读一次 state）就是**量的那一下**。

## 交回 runner 的那一份声明

run() 交回 {"command": ..., "preview": ..., "world_frame": ..., "start_frame": ..., "readings": {...}}：

* command = 这一条读数**所量的那几条产品命令的逐字文本**（一行；产品那一侧的现场就在这一格里，
  spec user story 27：「每个待测项点得出来它量的是产品的哪一格」）。它必须与声明里那一格逐字相同
  —— runner 拿这一格当身份（对不上就把那条读数标 invalid），所以本模块**只有一处**写它：
  BENCH_ITEMS 里那一格；run() 交回的是 declared_command() 读回来的同一个字符串，而本条目真的跑了
  哪几条命令由 read_command_line() 逐字拼出来、与它当场对账（对不上就红，见 identity_problems()）。
  多行脚本按 \\n 拼成一行（这套命令的线上形态是一段脚本，读的人要能一眼看完）。
* 本条待测项**自己的**命令行不占这一格（那一格是给读结果文件的人回到产品用的）：它在读数里，
  key = item_argv。
* readings["duration_ms"] 是**最大那一档**上那条命令在调用方这一侧的往返；三档各自那一条、样本的键数、
  相邻两档的斜率与「什么时候重新立」那一格各自成格，读的人不必猜。
"""
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
import tmp_root                                       # noqa: E402 —— 临时文件的唯一落点
from control_port_support import Port, run_code       # noqa: E402 —— 既有那个起真窗口的 harness，与那一条请求
from gui_shell_support import gui_environment          # noqa: E402 —— 窗口二进制在哪：只有一份实现
from mmd_harness import scale_motion                  # noqa: E402 —— 动作侧倍数样本的唯一生成器

from door import door_script                          # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item                       # noqa: E402 —— 待测项那份声明的唯一实现

#: 本文件的名字（声明里那一格命令行按它拼：改名 ⇒ 与声明对不上 ⇒ runner 把那条读数标 invalid 并点名）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#: 三档规模与它们的键数。**共享同一帧域**（0..7191），所以两档之间的差里没有"帧深"那一项。
SCALES = scale_motion.DEFAULT_SCALES                   # (1, 2, 4)
KEYS_PER_TRACK = scale_motion.DEFAULT_KEYS_PER_TRACK   # 1x 每轨 73 个键 ⇒ 206 轨 ⇒ 15038 键
SPAN = scale_motion.DEFAULT_SPAN                       # 0..7191，与真动作同一条帧域
#: 那**同一段**小脚本：一条纯读命令（选一根骨 + 擦到它已经站着的帧）。三档跑的字面量逐字相同。
READ_SCRIPT = "mmdm.invoke_operator('select_bone', index=0)\nmmdm.invoke_operator('set_frame', frame=0)"
#: 一个括号重复几次：取**最小的那一次**（干扰最少的那一份读数），**每一次原始读数都打出来**。
#:
#: **这个估计量为什么取最小值**（票 06 的具名决定）：在这一条命令上，干扰只会**加上去** —— 调度器把这一
#: 格排到后面、别的进程抢 CPU 与内存带宽、缺页与 IO、频率回落，没有哪一条路径能让一条命令**比它自己的费
#: 更快**（样本与命令逐字相同，进程也不会偷偷少做）。于是一组重复里的**最小值**是这一组里最接近"安静机器
#: 上这条命令自己那笔账"的那一份；取平均 / 取中位数 / 取最大值都会把这一段里别人的活一起摊进来 —— 那是
#: 机器的性质，不是产品的账（读数这一侧的立场）。判据吃的是**两次读数之差**（三档规模上的斜率），两档上
#: 的干扰是各自独立的随机量、落到差上就是噪声，会把"平的"读成"涨的"：所以取最小值是压这一项噪声的办法，
#: 而不是把余量放宽。**加厚**（N 变大）就是给"最小值落在一次没有干扰的括号上"更多机会：min-of-N 对 N
#: 单调不增，它在带载时因此更靠近安静值 —— 票 06 的回报里摆的就是这个数（同一次带载读数里 min-of-2 与
#: min-of-3/4 各是多少、判据因此从红到绿）。代价是 N 倍括号，这一票把秒数也贴在回报里。
#:
#: 取的是**整个括号**里的最小值，不是逐格各取最小值：一个括号的毫秒与它自己的状态必须来自同一次运行，
#: 混着取最小的会把两笔账配错。cheapest() 是这一件事的唯一实现。
#: 今天这个数（票 06 加厚：只读 3 -> 4）：
READ_REPEATS = 4

#: 会话状态那一条只读算子的代码（每档的现场身份从它取）。
STATE_CODE = "import mmdm\nresult = mmdm.invoke_operator('state')['data']"


#: 只读那一半的读数里那格「什么时候该重新立」的名字，以及它的答案：**一个读数名**（机读），不是一句散文。
#: 产品一旦能为一条只读遍历自报「这一趟访问了几个键」，判据就按那个计数重立；绝对毫秒继续只记不判。
#: 这两处是这条待测项唯一没有判词的证据 —— 读的人与判据读同一格，不必去解析散文。
RESTAND_CELL = "restand_on_reading"
RESTAND_ON_READING = "read_only_traversal_keys_touched"



def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    """待测项自己的原始输出行（runner 把最后几行抄进结果文件的转录块，红了也在那里看得见）。"""
    print("[BENCH] " + line, flush=True)


def slope_us_per_key(earlier, later):
    """两档之间"每条命令的耗时"对"键数"的斜率（微秒 / 键）：(keys, ms) 两点。"""
    return (later[1] - earlier[1]) * 1000.0 / float(later[0] - earlier[0])


def restand_declaration():
    """只读那一半「什么时候该重新立」的唯一一份：{读数里那一格的名字: 产品该自报的那一条读数}。

    它是一个**名字**，不是一句判词：读的人不必去解析散文，判据与读的人读的是同一格。
    """
    return {RESTAND_CELL: RESTAND_ON_READING}


def cheapest(brackets, key):
    """一组重复读数里最小的那一个（干扰最少的那一份）：交回**那一个括号**。

    为什么不是每一格各取最小：一个括号的毫秒与它自己的状态必须来自同一次运行，混着取最小的会把两笔账
    配错。为什么是**最小值**（而不是平均 / 中位数 / 最大值）、以及加厚为什么帮得上忙：见上面
    READ_REPEATS 那段注释。
    """
    return min(brackets, key=lambda bracket: float(bracket[key]))


def read_only_points(scales):
    """三档规模 -> [(档名, 键数, round_trip_ms)]：每档取 min-of-N 的**那一个括号**。

    取的是**整个括号**里最小的那一个（不是逐格各取最小）：那一档的毫秒与它自己的那两格分相读数必须来自
    同一次运行。为什么是 min-of-N 见上面 READ_REPEATS 那段注释。
    """
    return [(scale["label"], scale["record"]["keys"],
             cheapest(scale["reads"], "round_trip_ms")["round_trip_ms"]) for scale in scales]


def read_only_readings(points, repeats, tracks, span=None):
    """只读那一半的读数：**只转录，一个斜率都不判**。-> readings

    points = [(档名, 键数, duration_ms), ...]（每档已经取过 min-of-N）。三档各自的毫秒与键数、相邻两档
    的微秒 / 键斜率、样本的轨道数与帧域、以及「什么时候该重新立」那一格，都逐格写进读数。键数撞上时那
    一对的斜率**缺席**并说出为什么：除零没有答案，而抛异常会把这条读数变成 void —— 那正是这一票要拿掉
    的那件事。
    """
    ordered = sorted(points, key=lambda point: point[1])
    if not ordered:
        return {RESTAND_CELL: RESTAND_ON_READING, "reads_per_scale": repeats,
                "tracks": tracks, "span": span}
    readings = {"duration_ms": ordered[-1][2],
                "reads_per_scale": repeats,
                "tracks": tracks,
                "span": span,
                "item_argv": self_command("read_only_command_slope")}
    readings.update(restand_declaration())
    for label, keys, milliseconds in ordered:
        readings["duration_ms_scale_%s" % label] = milliseconds
        readings["keys_scale_%s" % label] = keys
    collisions = key_axis_problems(ordered)
    readings["key_axis"] = collisions[0] if collisions else "scaled: %s keys" % " / ".join(
        "%d" % keys for _label, keys, _milliseconds in ordered)
    if not collisions:
        for earlier, later in zip(ordered, ordered[1:]):
            readings["slope_us_per_key_%s_to_%s" % (earlier[0], later[0])] = round(
                slope_us_per_key((earlier[1], earlier[2]), (later[1], later[2])), 6)
    return readings


def model_bones(session, model):
    """这一份模型有几根骨：这台窗口自己的状态读数（样机每根骨一条轨，轨数因此不必知道骨名）。"""
    for code in door_script(model).splitlines():
        answer = session.ask(code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (code, fold(json.dumps(answer))))
    bones = session.state().get("bones")
    if not isinstance(bones, int) or bones <= 0:
        raise AssertionError("the model this item needs did not load: %r" % (session.state(),))
    return bones


class Session(object):
    """一台离屏窗口 + 一个装载好的会话：bracket() 就是量的那一下（与留在 test 里的那一半同形）。

    起窗口 / 发一条请求 / 收那一封五格的答案都是 tests/control_port_support.py 的 Port 与 run_code（同一形状，一台窗口跑完整串
    请求）；这一层只把"一个括号"与"相位账"这两件小事写一次，不新造第二份 harness。
    """

    def __init__(self, label):
        self.label = label
        self.port = Port(label=label)

    def close(self):
        self.port.close()

    def ask(self, code):
        return run_code(self.port.port, "import mmdm\n" + code)

    def state(self):
        """此刻的会话状态（同一台窗口上那条只读算子）。"""
        block = run_code(self.port.port, STATE_CODE).get("result")
        return block if isinstance(block, dict) else {}

    def bracket(self, label, code):
        """一个括号：发那段脚本、等它的五格答案，再读一次会话状态（那个括号的现场）。

        那个括号的墙钟是**调用方这一侧**量的那一次往返：答案里没有"这条请求跑了多久"这一格了。
        """
        began = time.perf_counter()
        answer = self.ask(code)
        round_trip_ms = (time.perf_counter() - began) * 1000.0
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s"
                                 % (label, fold(json.dumps(answer))))
        state = self.state()
        record = {"label": label, "code": code,
                  "round_trip_ms": round(round_trip_ms, 3),
                  "ok": answer.get("status"),
                  "undo_depth": state.get("undo_depth"), "frame": state.get("frame"),
                  "start_frame": state.get("start_frame"),
                  "preview": state.get("preview")}
        note("bracket %-14s round_trip_ms=%-7r undo_depth=%r"
             % (label, record["round_trip_ms"], record["undo_depth"]))
        return record


def measure_one_scale(session, model, record):
    """一档规模：把会话换成这一份样本，再取 READ_REPEATS 个只读括号的读数。"""
    label = record["label"]
    for code in door_script(model, record["path"]).splitlines():
        answer = session.ask(code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (code, fold(json.dumps(answer))))
    note("scale %s: keys=%d tracks=%d keys/track=%d bytes=%d span=%d"
         % (label, record["keys"], record["tracks"], record["keys_per_track"], record["bytes"],
            record["span"]))
    reads = [session.bracket("%s read[%d]" % (label, i), READ_SCRIPT) for i in range(READ_REPEATS)]
    return {"label": label, "record": record, "reads": reads}


def measure_family(item_label):
    """三档规模在**同一台窗口**上各量一遍（换样本 → READ_REPEATS 个只读括号）。

    一台窗口量一档会让窗口自己的预热落进那一档的第一个括号里，两档就不可比 —— 所以三档共用这一台。
    样本落在**唯一**那个临时根下面；每一次重跑都从空目录开始（样本是生成的证据，不是随包的资产）。
    -> {"model", "bones", "scales"}
    """
    model = ground_truth.require_miku()
    sample_dir = os.path.join(tmp_root.tmp_dir(item_label), "samples")
    if os.path.isdir(sample_dir):
        shutil.rmtree(sample_dir)
    session = Session(label=item_label)
    try:
        if session.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold(" | ".join(session.port.lines)))
        bones = model_bones(session, model)
        note("the fixed point on the geometry axis: %s (%d bones)" % (model, bones))
        family = scale_motion.build_scales(sample_dir,
                                           ["bone.%04d" % index for index in range(bones)])
        scales = [measure_one_scale(session, model, record) for record in family]
    finally:
        session.close()
    return {"model": model, "bones": bones, "scales": scales}


def biggest_scale(scales):
    """键数最多的那一档（它那一条命令的墙钟读数就是这条待测项的 headline 读数）。"""
    return max(scales, key=lambda scale: scale["record"]["keys"])


def key_axis_problems(points):
    """规模那一轴真的成比例吗（**前提**，不是判据）：两档的键数撞上就没法算斜率。"""
    keys = sorted(point[1] for point in points)
    if len(set(keys)) != len(keys):
        return ["two scales have the same key count (%s), so the key-count axis is not scaled at all and"
                " a slope would divide by zero" % keys]
    return []


def self_command(item_name):
    """本条目**自己的**逐字命令行（读数格 item_argv；**不占** command 那一格 —— 那一格是产品的现场）。

    解释器那一格拼的是 python（这台机器上真正用的是 mise 供的那一个 —— 源码里的字符串字面量装不下
    机器自己的路径）。
    """
    return "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, item_name)


def declared_command(item_name):
    """声明里那一格的**唯一**一份：run() 交回的就是它（结果文件里那一行与源码里的字面量因此不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r (it declares: %s)"
                         % (item_name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


def read_command_line():
    """这一条待测项真的跑的那几条**产品**命令（逐字、一行）：三档跑的都是同一段小脚本。"""
    return READ_SCRIPT.replace("\n", " | ")


def identity_problems(item_name, ran_line):
    """这一条读数**量的是产品的哪一格**：真的跑的那几条命令必须与声明里那一格逐字相同。-> [problem, ...]

    判据里的读数与这一格说的是同一件事 —— 它错了，那条读数的身份就错了，所以本条目自己先红（不把
    一个身份不对的读数交上去让 runner 去标 invalid、让读的人猜是哪一边漂了）。
    """
    declared = declared_command(item_name)
    if ran_line == declared:
        return []
    return ["%s: the product commands this item really ran are not the ones its declaration spells: ran %r,"
            " declared %r (the declaration is the identity a reader follows back to the product, so the two"
            " may not drift)" % (item_name, ran_line, declared)]


def read_only_command_slope():
    """待测项之一：同一段只读脚本在三档规模上的斜率 —— **只记不判**（票 01）。

    这里是这条读数唯一的出口：三档各自的毫秒与键数、相邻两档的斜率与「什么时候该重新立」都进读数，
    而**没有一个数会变成判词** —— 不抛、不让这条读数是 void、不让整趟跑退出码 11。它以前拿 0.5 微秒 / 键
    判红，那条红的形状与「这台机器量不出来」一模一样，正是这一票拿掉的那件事。
    """
    family = measure_family("bench-read-only-slope")
    #   身份与读数说的是同一件事：真的跑的那几条产品命令必须与声明里那一格逐字相同。
    identity = identity_problems("read_only_command_slope", read_command_line())
    if identity:
        raise AssertionError("this item's identity is broken: %s" % " | ".join(identity))
    points = read_only_points(family["scales"])
    ordered = sorted(points, key=lambda point: point[1])
    arm = cheapest(biggest_scale(family["scales"])["reads"], "round_trip_ms")
    readings = read_only_readings(points, READ_REPEATS, family["scales"][0]["record"]["tracks"],
                                  family["scales"][0]["record"]["span"])
    note("the read-only command, one point per scale (the least of %d repeats each): %s"
         % (READ_REPEATS, " | ".join("%s keys=%d duration_ms=%r" % point for point in ordered)))
    note("the read-only command slopes, recorded and never judged: %s"
         % " | ".join("%s -> %s = %s us/key"
                      % (earlier[0], later[0],
                         readings.get("slope_us_per_key_%s_to_%s" % (earlier[0], later[0]),
                                      "not a slope (two scales share one key count)"))
                      for earlier, later in zip(ordered, ordered[1:])))
    note("the re-stand condition of this item: %s=%s -- when the product reports how many keys a"
         " read-only traversal touched, the judgement gets re-stood on that count, and the"
         " milliseconds above stay record-only" % (RESTAND_CELL, RESTAND_ON_READING))
    return {"command": declared_command("read_only_command_slope"),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": arm.get("preview"),
            "world_frame": "cursor frame %s (the world's own position is not a reading)" % arm.get("frame"),
            "start_frame": arm.get("start_frame"), "readings": readings}


# BENCH-ITEM: read_only_command_slope -- one read-only session action's cost per key across the 1x / 2x / 4x motion scales, recorded and never judged
BENCH_ITEMS = (
    bench_item("read_only_command_slope",
               "one read-only session action's cost per key across the 1x / 2x / 4x motion scales, RECORDED"
               " AND NEVER JUDGED: the same read-only script measured on ONE offscreen window at 1x / 2x / 4x"
               " motion scale (15038 / 30076 / 60152 keys, one shared frame domain), the least of 4 brackets"
               " each, and the us/key slope between two of those scales written down with no ceiling over it."
               " This item hands back a reading whatever the slope is: it never voids a run, so a red here"
               " cannot be mistaken for a machine that could not measure. It gets a criterion back when the"
               " product reports how many keys a read-only traversal touched (the reading cell"
               " restand_on_reading names it); until then absolute milliseconds stay record-only",
               "mmdm.invoke_operator('select_bone', index=0) | mmdm.invoke_operator('set_frame', frame=0)",
               read_only_command_slope),
)
