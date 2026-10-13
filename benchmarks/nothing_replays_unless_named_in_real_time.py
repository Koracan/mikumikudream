#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：那四条比例搬进 bench —— 一条编辑的「重放到你站的那一帧」那笔账，在两个预览里。

**为什么它住在 bench**：这四条判据的结论全建在产品自己量的墙钟上（op=phases 报出来的
evaluation_replay 那一相的毫秒）。ADR-0037 把「结论依赖墙钟」的那一族从 test 搬进自己的入口
（mise run bench），于是它们的**控制臂与反证臂**跟着一起搬过来：控制臂是同一次跑里两条臂自己的
读数（实时那条路不付那一笔、导出那条路如实付），反证臂是把两条臂喂成同一份读数（见本文件末尾那个
自证 CLI）。阈值**逐字搬**，一条不动。

**harness 不新造第二份**：起窗口、逐条请求、读相位、真资产定位、临时根、那份小脚本本身，全部从它们
今天住的地方 import —— 那条测量形状的主人是
tests/test_119_nothing_replays_unless_named_in_real_time.py（它留下的行为那一半继续用同一份实现），
起窗口那一层仍是 test_92_control_port.Port。

**一条待测项 = 一次跑里的两条臂**（一台离屏窗口各一条）：四条比例里有两条的分子分母分属两条臂
（「两臂相差」与「实时那条路的增长份额」），所以它们**必须**在同一条待测项里量 —— 拆成两条待测项
只会为同一批数字再起一次窗口，而「一次窗口调用跑一串读数」正是这一族的账。

**这一条读数必须声明它是哪一份预览、世界从哪一帧起**：bench 读的是**不可复现**的实时预览，所以
那几格是这条读数的身份。身份只从**会话自己交出来的答案**里读（产品没答这一格就是没有身份 ⇒ 这条
读数标 invalid 并点名缺的是哪一格），**绝不**拿缺省值顶上去；两条臂各自的身份也逐格落进 [READING] 行。

## 那四条比例（阈值逐字搬，实测与余量写在常量那一段）

  1. 不付的那条路（实时臂）：深帧那一步 <= 浅帧那一步的 FLAT_RATIO 倍；
  2. 该付的那条路（导出臂）：深帧那一步 >= 浅帧那一步的 GROWTH_RATIO 倍；
  3. 同一个深帧上两条臂相差 >= APART_RATIO 倍；
  4. 不付那条路的"增长"只能是该付那条路增长的 GROWTH_SHARE 分之一以下。

判据只比**同一次跑内的两条臂**；绝对毫秒只记不判（它们进 [READING] 行，不进任何判决）。

**command 那一格**（票 02 的契约）：写的是**这次读数所量的那串产品命令**（逐字，一行，" | " 连起来），
不是这一条待测项自己的 runner 调用。开场那条请求带着随机器而变的绝对路径，它逐字落在读数格 <臂>.script
指向的那份脚本里（那份脚本就是这一串命令所在的同一份文本）。

## 控制臂 + 反证臂（**常驻**：每次真跑都当场喂一遍）

这一条待测项每次真跑都拿**它自己这一跑的读数**喂一遍同一批臂（票 03/05 那一族的形状）：

* **控制臂**（5 条）在这一跑的真读数上必须绿：身份声明齐、四条比例各自成立；
* **反证臂**（5 条）必须红**并点名它比的是哪两个数**（相名 + 那两个毫秒数 / 缺的是哪一格身份）：
  实时臂喂导出那一份（它开始重放）、导出臂喂实时那一份（它不再付）、该付那条喂不付那条的深帧读数、
  不付那条喂该付那条的深帧读数、以及把身份那几格摘掉的样子。

判空 = 这一条判据不再能红 ⇒ 守卫变成空转（"spins on nothing"）⇒ 这条待测项作废并点名那一臂；控制臂红了
也照样作废并点名。两条臂的判词每次真跑都打成转录行（`[BENCH-ARM] control arms: …` /
`[BENCH-ARM] counter-proof arms: …`），红了从 [ITEM] 行的 invalid 那一格读得到。

存盘的那一份读数也可以**重新**喂一遍（同一份臂表，不是第二份实现）：

    python benchmarks/nothing_replays_unless_named_in_real_time.py --against <机读那一份.jsonl>

任何一条不如预期 ⇒ 那个命令退出码非 0。
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

#: 搬走的那一半的主人：测量形状（那份小脚本、两条臂怎么跑、相位怎么读）与留在 test 的那几条
#: （前提 / 产物身份 / 两份世界）都还住在这里，本模块**import 它**，不抄第二份。
import test_119_nothing_replays_unless_named_in_real_time as moved  # noqa: E402

from test_13_gui_shell import gui_environment  # noqa: E402 —— 窗口二进制在哪：只有一份实现
from registry import bench_item  # noqa: E402 —— 待测项的声明只有那一份实现

REAL_TIME = moved.REAL_TIME
EXPORT = moved.EXPORT
REPLAY_PHASE = moved.REPLAY_PHASE
CALLS_KEY = moved.CALLS_KEY
MS_KEY = moved.MS_KEY

#: 两条臂在一台待测项里的角色（顺序 = run_the_two_arms 起窗口的顺序）。
#: 不付那一笔的是实时臂（**被测的那一份**，也是这条读数的身份所指的那一份），该付的是它的导出参照。
FLAT_ARM = REAL_TIME
PAYING_ARM = EXPORT

#: 闸门（**比例**，不是绝对毫秒）—— 从 tests/test_119_*.py 逐字搬来，一个都不动。
#:   实测（那一棵树、那个二进制、醒着的机器，三次跑）：实时那条臂那一步 157 / 204 / 169 ms（浅 / 中 / 深），
#:   深比浅 1.07（另两跑 0.86 与 1.11）；导出那条臂 102 / 479 / 936 ms，深比浅 9.2（另两跑 7.5 与 9.5）。所以：
#:   * 不付的那条路：深帧那一步 <= 浅帧那一步的 2.5 倍（实测 1.07，留 2.3 倍余量）；
#:   * 该付的那条路：深帧 >= 浅帧的 4 倍（实测 9.5，留 2.4 倍余量）；
#:   * 同一个深帧上两条臂相差 >= 4 倍（实测 7.2）；
#:   * 不付的那条路的"增长"只能是该付的那条路增长的 1/4 以下（实测 10/682 ~= 0.015，余量最大的一条，
#:     也是"实时那条路没有在重放"最直接的那一句）。
FLAT_RATIO = 2.5
GROWTH_RATIO = 4.0
APART_RATIO = 4.0
GROWTH_SHARE = 0.25

#: 这一条待测项的名字（结果文件里的键）与**逐字那串产品命令**。
#: 那串命令 = 这一条读数所量的东西，一行、" | " 连起来（顺序就是产品收到它们的顺序）：三个帧深各一条**编辑
#: 命令** + 紧跟它的那次点名读（那一对就是判据读的那个括号），两个游标跳 + 它们各自的那次点名读（实时那条路
#: 靠它把世界走到你站的帧上），最后是点名要产物的那次读。两条臂跑的是**同一串**（只差开场声明里 set_preview
#: 那一个字），所以这一格只有一份；开场那条请求（装载真资产 + 声明哪一份 + 站到浅帧）里带着**随机器而变的
#: 绝对路径**，它逐字地在读数格 <臂>.script / <臂>.script_sha256 指着的那份脚本里。
#: 这一格必须是**字面量**（registry 不 import 模块就读声明），两处漂了由 runner 自己的身份判据当场点名。
ITEM_NAME = "the_replay_account_in_the_two_previews"
ITEM_COMMAND = (
"{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('edit_pose', component='py', value=5.0)['data']\"} | "
                "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
                "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('set_frame', frame=300)['data']\"} | "
                "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
                "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('edit_pose', component='py', value=7.0)['data']\"} | "
                "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
                "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('set_frame', frame=600)['data']\"} | "
                "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
                "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('edit_pose', component='py', value=9.0)['data']\"} | "
                "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
                "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-EVIDENCE ' + json.dumps(mmdm.invoke_operator('evidence')['data'], sort_keys=True))\"}"
)

#: 这一条读数**必须**声明的那三格（spec 第二章：待测项的身份是软的，缺了标 invalid，
#: 但不许静默按缺省值算）。preview = 哪一份预览、start_frame = 世界从哪一帧起、
#: world_frame = 世界现在停在哪一帧。
IDENTITY_KEYS = ("preview", "world_frame", "start_frame")

#: 默认的结果目录（自证 CLI 不带 --against 时去那儿找最新那一份机读孪生）。
DEFAULT_RESULTS = os.path.join(ROOT, "build", "bench-results")

#: 自证 CLI 的退出码：0 = 全部如预期；1 = 有一条不如预期；2 = 没法判（点名的那些理由）。
EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_CANNOT_CHECK = 2


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


# ============================================================ 四条比例（从 test_119 逐字搬）

#: 相名 + 那两个数怎么写进判词：那一份实现留在 test_119（它在那边也用来打转录），不抄第二份。
step_ms = moved.step_ms
phase_text = moved.phase_text


def growth_problems(label, steps, relation, ratio):
    """同一相在几步上的读数：该付的那条路要随帧深涨，不付的那条路不许涨。空 = 一致。

    relation="grows"          —— 帧最深那一步 >= 帧最浅那一步的 ratio 倍（那条路真的从起始帧跑到了你站的帧）；
    relation="does-not-grow"  —— 帧最深那一步 <= 帧最浅那一步的 ratio 倍（那一笔不随帧深增长）。

    每一步的读数是"编辑命令 + 紧跟它的那次点名读"合起来的那一笔（见 test_119 的模块 docstring）：
    这一笔落在两条请求里的哪一条不进这条判据。
    """
    if len(steps) < 2:
        return ["%s: this criterion compares the shallowest step with the deepest one and there are %d step(s)"
                % (label, len(steps))]
    shallow = steps[0]
    deep = steps[-1]
    thin = step_ms(shallow)
    thick = step_ms(deep)
    if thin is None or thick is None:
        return ["%s: the phase %s was not read on both ends of this comparison: %s (at frame %s) and %s (at"
                " frame %s) - a number that was never read cannot be compared with anything"
                % (label, REPLAY_PHASE, phase_text(REPLAY_PHASE, shallow.get("replay")), shallow.get("frame"),
                   phase_text(REPLAY_PHASE, deep.get("replay")), deep.get("frame"))]
    if relation == "does-not-grow":
        if thick > ratio * thin:
            return ["%s: the phase %s grew with the frame the cursor stands on: at frame %s one edit cost %s ms"
                    " (%s) and at frame %s the same edit cost %s ms (%s) - %.2fx, and %s is supposed to stay put"
                    " over the frame depth in this preview (the world already stands on that frame, so an edit"
                    " on it is one frame's worth of work, not a replay from the start frame to it)"
                    % (label, REPLAY_PHASE, shallow.get("frame"), thin,
                       phase_text(REPLAY_PHASE, shallow.get("replay")), deep.get("frame"), thick,
                       phase_text(REPLAY_PHASE, deep.get("replay")),
                       (thick / thin) if thin > 0 else float("inf"), REPLAY_PHASE)]
    elif relation == "grows":
        if thick <= 0 or thin <= 0 or thick < ratio * thin:
            return ["%s: the phase %s did not grow with the frame the cursor stands on: at frame %s one edit"
                    " cost %s ms (%s) and at frame %s it cost %s ms (%s) - %.2fx, and this preview is supposed"
                    " to run the world from the start frame to the frame you stand on (that is the account it"
                    " owes; if it stopped paying it, this criterion has to say so)"
                    % (label, REPLAY_PHASE, shallow.get("frame"), thin,
                       phase_text(REPLAY_PHASE, shallow.get("replay")), deep.get("frame"), thick,
                       phase_text(REPLAY_PHASE, deep.get("replay")),
                       (thick / thin) if thin > 0 else float("inf"))]
    else:
        raise ValueError("unknown relation %r" % (relation,))
    return []


def apart_problems(label, flat_steps, paying_steps, ratio):
    """同一个深帧上两条臂相差多少：不付的那条必须比该付的那条便宜 ratio 倍以上。空 = 一致。"""
    if not flat_steps or not paying_steps:
        return ["%s: one of the two arms carries no step at all (%d / %d)"
                % (label, len(flat_steps), len(paying_steps))]
    flat = flat_steps[-1]
    paying = paying_steps[-1]
    if flat.get("frame") != paying.get("frame"):
        return ["%s: the two arms are not read at the same frame (%r / %r): two numbers from two different"
                " frames are not a comparison" % (label, flat.get("frame"), paying.get("frame"))]
    cheap = step_ms(flat)
    dear = step_ms(paying)
    if cheap is None or dear is None:
        return ["%s: at frame %s the phase %s was not read on both arms (%s / %s)"
                % (label, flat.get("frame"), REPLAY_PHASE,
                   phase_text(REPLAY_PHASE, flat.get("replay")),
                   phase_text(REPLAY_PHASE, paying.get("replay")))]
    if dear < ratio * cheap:
        return ["%s: at frame %s the arm that does not pay the replay cost %s ms (%s) while the arm that does"
                " pay cost %s ms (%s) - only %.2fx apart, and the two are supposed to be %s times apart (the"
                " one runs the world from the start frame to that frame, the other does not)"
                % (label, flat.get("frame"), cheap, phase_text(REPLAY_PHASE, flat.get("replay")), dear,
                   phase_text(REPLAY_PHASE, paying.get("replay")),
                   (dear / cheap) if cheap > 0 else float("inf"), ratio)]
    return []


def growth_share_problems(label, flat_steps, paying_steps, share):
    """不付的那条路的"增长"只能是该付的那条路增长的 share 分之一以下。空 = 一致。

    这一条是"实时那条路没有在重放"最直接的那一句：两条臂跑的是同一串命令、同两个帧深，所以"帧深带来的
    增长"在两条臂上本该一个有一个没有。该付的那条路**一点都没涨**时这条判据也红（没有可比的增长）。
    """
    if len(flat_steps) < 2 or len(paying_steps) < 2:
        return ["%s: one of the two arms carries fewer than two steps (%d / %d)"
                % (label, len(flat_steps), len(paying_steps))]
    flat_thin, flat_thick = step_ms(flat_steps[0]), step_ms(flat_steps[-1])
    pay_thin, pay_thick = step_ms(paying_steps[0]), step_ms(paying_steps[-1])
    if None in (flat_thin, flat_thick, pay_thin, pay_thick):
        return ["%s: the phase %s was not read on all four ends of this comparison (%r / %r / %r / %r)"
                % (label, REPLAY_PHASE, flat_thin, flat_thick, pay_thin, pay_thick)]
    paying_growth = pay_thick - pay_thin
    flat_growth = flat_thick - flat_thin
    if paying_growth <= 0:
        return ["%s: the arm that owes the replay recorded no growth at all over the frame depth (%s ms at"
                " frame %s -> %s ms at frame %s): there is nothing to compare the other arm's growth with, and"
                " this criterion cannot be green on a reading where the account it is about never moved"
                % (label, pay_thin, paying_steps[0].get("frame"), pay_thick, paying_steps[-1].get("frame"))]
    if flat_growth > share * paying_growth:
        return ["%s: the arm that does not owe the replay grew by %s ms over the frame depth (%s ms at frame %s"
                " -> %s ms at frame %s) while the arm that owes it grew by %s ms - that is %.2f of it, and it is"
                " supposed to be at most %.2f: a growth that size is the replay-to-your-frame account itself,"
                " not one frame's worth of work (the phase named here is %s)"
                % (label, flat_growth, flat_thin, flat_steps[0].get("frame"), flat_thick,
                   flat_steps[-1].get("frame"), paying_growth, flat_growth / paying_growth, share,
                   REPLAY_PHASE)]
    return []


# ============================================================ 身份（缺了 ⇒ 这条读数 invalid）


def declared(value):
    """这一格算不算**声明了**：None / 空白串都不算（0 与 False 是答过的值，不算没答）。"""
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def identity_problems(reading):
    """这条读数声明了它是哪一份预览、世界从哪一帧起吗（含两条臂自己交出来的那几格）。空 = 齐了。

    **不填缺省值**：产品那一格没答就是没答，判词只说缺哪一格，不许拿"实时预览"这种名字顶上去。
    """
    problems = []
    for key in IDENTITY_KEYS:
        if declared(reading.get(key)) is None:
            problems.append("the reading declares no %s: this run has to name which copy of the preview it"
                            " read and which frame the world stands on / starts from (bench reads the"
                            " irreproducible real-time preview, so the identity is the only thing that makes"
                            " this reading usable), and no default may stand in for that declaration" % key)
    for arm in reading.get("arms") or []:
        label = arm.get("label") or "an arm"
        for key in IDENTITY_KEYS:
            if declared(arm.get(key)) is None:
                problems.append("%s: the session's own answer carries no %s, so this reading has no identity"
                                " (nothing may stand in for a cell the product did not answer)" % (label, key))
        if arm.get("preview") != arm.get("declared"):
            problems.append("%s: the session reads preview=%r while this arm declared %r -> this reading is"
                            " not about the copy it says it is about"
                            % (label, arm.get("preview"), arm.get("declared")))
    return problems


def identity_sentences(arms):
    """这一条读数的身份那三格（人读的那一句）：两条臂**自己交出来**的那几格，一个缺省值都不填。

    待测项与自证 CLI 都读这一份写法，所以同一条读数在文件里与在自证里说的是同一句话。
    """
    return {"preview": "%s (one offscreen window each, in this one run)"
                       % " + ".join(str(arm.get("preview")) for arm in arms),
            "world_frame": " / ".join("%s %s" % (arm.get("label"), arm.get("world_frame"))
                                      for arm in arms),
            "start_frame": " / ".join("%s %s" % (arm.get("label"), arm.get("start_frame"))
                                      for arm in arms)}


def arm_identity(report):
    """一条臂自己的身份：会话自己交出来的那几格（**不填缺省值**）。"""
    opened = report.get("opened") or {}
    steps = report.get("steps") or []
    return {"label": report.get("declared"),
            "declared": report.get("declared"),
            "preview": report.get("preview"),
            "start_frame": opened.get("start_frame"),
            "world_frame": (steps[-1].get("world_frame") if steps else None)}


# ============================================================ 读数（只记不判的那几格）


def ratio(top, bottom, digits=4):
    """两个读数之比；下面那个读不到 / 不是正数 ⇒ None（**不拿 0 或 1 冒充**）。"""
    for value in (top, bottom):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
    return round(float(top) / float(bottom), digits) if bottom > 0 else None


def _first(values):
    return values[0] if values else None


def _last(values):
    return values[-1] if values else None


def _growth(values):
    """几步上的那笔"增长"：最深那一步减最浅那一步；任一端读不到就是读不到。"""
    thin, thick = _first(values), _last(values)
    return None if thin is None or thick is None else thick - thin


def arm_readings(identity, report):
    """一条臂的读数：身份那三格、那份小脚本（sha256 + 行数）、每一步那几格、产物那两格。"""
    label = identity["label"]
    rows = {"%s.preview" % label: identity["preview"],
            "%s.start_frame" % label: identity["start_frame"],
            "%s.world_frame" % label: identity["world_frame"],
            "%s.script" % label: report.get("script"),
            "%s.script_sha256" % label: report.get("script_sha256"),
            "%s.script_lines" % label: report.get("script_lines")}
    for step in report.get("steps") or []:
        frame = step.get("frame")
        replay = step.get("replay") or {}
        digest = (step.get("edit") or {}).get("digest") or {}
        rows["%s.step.%s.replay_calls" % (label, frame)] = replay.get(CALLS_KEY)
        rows["%s.step.%s.replay_ms" % (label, frame)] = replay.get(MS_KEY)
        rows["%s.step.%s.digest_calls" % (label, frame)] = digest.get(CALLS_KEY)
    rows["%s.product_sha256" % label] = report.get("product_sha256")
    rows["%s.product_bytes" % label] = report.get("product_bytes")
    return rows


def waited_ms(arms):
    """两条臂跑完，调用方在产品那几条请求上等了多少：逐条答案自己报的 duration_ms 之和。"""
    total = 0.0
    for report in arms:
        for row in report.get("rows") or []:
            value = row.get("duration_ms")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total += float(value)
    return total


def run_the_two_arms():
    """两条臂各起一台离屏窗口，跑同一份小脚本（只差 set_preview 那一个字）。-> ([报告], 墙钟 ms)"""
    started = time.perf_counter()
    arms = [moved.run_arm(preview) for preview in (FLAT_ARM, PAYING_ARM)]
    return arms, (time.perf_counter() - started) * 1000.0


def report_lines(arms, identities, readings):
    """这一条读数自己那几行（进 [TRANSCRIPT] 尾部：红了也看得见判的是哪几个数）。

    行数是**数着来的**：结果文件的转录块只留子进程 stdout 的最后 6 行非空行，而 runner 自己还要占用一行
    （那条 [BENCH-ITEM]），所以这里只打 2 行 —— 两条臂挤成一行、两组臂挤成另一行，于是"哪一份预览、
    世界从哪一帧起、四条比例、这一批臂作不作数"在这几行里一个都不少。
    """
    print("[BENCH-ARM] %s"
          % " | ".join("%s preview=%s start_frame=%s world_frame=%s replay ms %s"
                       % (identity["label"], identity["preview"], identity["start_frame"],
                          identity["world_frame"],
                          [step_ms(step) for step in report.get("steps") or []])
                       for identity, report in zip(identities, arms)))
    print("[BENCH-RATIO] real-time growth=%s (<= %s)  export growth=%s (>= %s)  the two arms apart=%s"
          " (>= %s)  real-time growth share=%s (<= %s)"
          % (readings.get("real-time.growth_ratio"), FLAT_RATIO,
             readings.get("export.growth_ratio"), GROWTH_RATIO,
             readings.get("two_arms.apart_ratio"), APART_RATIO,
             readings.get("real-time.growth_share"), GROWTH_SHARE))


def the_replay_account_in_the_two_previews():
    """这一条待测项：两条臂各一台窗口，四条比例是它的判据，身份是它必须声明的那几格。"""
    arms, wall_ms = run_the_two_arms()
    identities = [arm_identity(report) for report in arms]
    flat, paying = arms[0], arms[1]
    readings = {"duration_ms": round(waited_ms(arms), 3),
                "arms_wall_ms": round(wall_ms, 3)}
    for identity, report in zip(identities, arms):
        readings.update(arm_readings(identity, report))
    flat_ms = [step_ms(step) for step in flat.get("steps") or []]
    paying_ms = [step_ms(step) for step in paying.get("steps") or []]
    readings["real-time.growth_ratio"] = ratio(_last(flat_ms), _first(flat_ms))
    readings["export.growth_ratio"] = ratio(_last(paying_ms), _first(paying_ms))
    readings["two_arms.apart_ratio"] = ratio(_last(paying_ms), _last(flat_ms))
    readings["real-time.growth_share"] = ratio(_growth(flat_ms), _growth(paying_ms))
    reading = {"command": ITEM_COMMAND,
               "guest_exe": os.path.abspath(gui_environment().exe)}
    reading.update(identity_sentences(identities))
    reading["arms"] = identities
    reading["readings"] = readings
    report_lines(arms, identities, readings)

    #   前提（这几条命令真的改了编辑数据、这一臂真的站在它声明的那一份里 —— 那几条住在 test_119，
    #   这里**import 同一份实现**）：没有它，"不随帧深长"可以在一场什么都没发生的跑上绿。
    premise = (moved.premise_problems("the real-time arm", flat)
               + moved.premise_problems("the export arm", paying))
    #   控制臂 + 反证臂**每一次真跑都当场喂一遍**（票 03/05 那一族的形状）：控制臂在这一跑自己的读数上必须
    #   绿，反证臂必须红并点名它比的是哪两个数。判据一旦判空（不再能红），这一条待测项就作废 —— 守卫变空洞
    #   是这一族最怕的事，所以它随每一次真跑被判一次，不靠人记得去跑那个自证 CLI。
    control, reverse = arm_verdicts(flat.get("steps"), paying.get("steps"), reading)
    for line in arm_lines(control, reverse):
        print(line)
    vacuity = arm_vacuity_problems(control, reverse)
    problems = identity_problems(reading) + premise
    if problems:
        return _void(reading, "the reading is invalid: " + " | ".join(problems))
    if vacuity:
        return _void(reading, "the criterion is red: " + " | ".join(vacuity))
    print("[BENCH-VERDICT] green: the four ratios hold on this run's own two arms, and every counter-proof arm"
          " still goes red on them")
    return reading


def _void(reading, why):
    """一条被作废的读数：**照旧带着它的身份与逐字命令行**回去（读数进文件、标 invalid）。

    判词是**一行**：结果文件里一条待测项就是一行（换行会把那一行劈成两行）。
    """
    print("[BENCH-VERDICT] %s" % why)
    handed = dict(reading)
    handed["error"] = why
    return handed


# ============================================================ 自证：把读数喂回去（控制臂 + 反证臂）


def steps_of(label, readings):
    """从 [READING] 行里把一条臂的步骤表拼回来（判据读的那一种形状：frame + 那一相那两格）。

    某一格缺席 ⇒ 那一步的读数是 None（"读不到"与"没花钱"是两件事，判据自己会点名前者）。
    """
    frames = []
    pattern = re.compile(re.escape(label) + r"[.]step[.](-?[0-9]+)[.]replay_ms$")
    for key in readings:
        found = pattern.match(key)
        if found:
            frames.append(int(found.group(1)))
    steps = []
    for frame in sorted(frames):
        calls = readings.get("%s.step.%s.replay_calls" % (label, frame))
        ms = readings.get("%s.step.%s.replay_ms" % (label, frame))
        steps.append({"frame": frame,
                      "replay": None if calls is None or ms is None
                                else {CALLS_KEY: calls, MS_KEY: ms}})
    return steps


def reading_from_readings(readings):
    """这一跑自己交出来的那几格 -> 一条读数（身份那三格与两条臂各自的那几格）。"""
    arms = []
    for label in (FLAT_ARM, PAYING_ARM):
        arms.append({"label": label, "declared": label,
                     "preview": readings.get("%s.preview" % label),
                     "start_frame": readings.get("%s.start_frame" % label),
                     "world_frame": readings.get("%s.world_frame" % label)})
    reading = {}
    reading.update(identity_sentences(arms))
    reading["arms"] = arms
    return reading


def stripped_reading(reading):
    """这条读数把身份那几格摘掉的写法（反证臂：产品没答的格子谁都不许顶）。"""
    stripped = dict(reading)
    for key in IDENTITY_KEYS:
        stripped[key] = None
    stripped["arms"] = [dict(arm, **{key: None for key in IDENTITY_KEYS})
                        for arm in reading.get("arms") or []]
    return stripped


def with_deep(arm_steps, source_steps):
    """把一条臂的**深帧那一步**换成另一条臂的（反证臂：两条臂喂成同一份读数）。"""
    copied = [dict(step) for step in arm_steps]
    if copied and source_steps:
        copied[-1] = dict(source_steps[-1])
    return copied


def _end_ms(steps, first=False):
    """几步里的那一端那笔毫秒；没有那一步 / 那一相读不到 ⇒ None（判词照旧点名，不抛异常）。"""
    if not steps:
        return None
    return step_ms(steps[0] if first else steps[-1])


def arm_verdicts(flat_steps, paying_steps, reading):
    """这一跑的两条臂 + 这条读数自己声明的那几格 -> (控制臂, 反证臂)。

    两边的形状一样：{label, what, problems}（反证臂多一格 needles）。**待测项与自证 CLI 读的是同一份表**，
    所以"这一跑判过什么"与"重新喂一遍判什么"是同一件事，不会两处各写一份。

    控制臂的 problems 必须空（判据在这一跑的真读数上绿）；反证臂的 problems 必须**非空**且点名 needles
    （相名 + 它比的那两个数），判空了就是空转 —— 见 arm_vacuity_problems()。
    """
    fed_flat = with_deep(flat_steps, paying_steps)
    control = [
        {"label": "identity-declared",
         "what": "the reading declares which copy of the preview it read and which frame the world starts"
                 " from",
         "problems": identity_problems(reading)},
        {"label": "real-time-does-not-pay",
         "what": "the arm opened in the real-time preview does not pay the replay",
         "problems": growth_problems("the arm opened in the real-time preview", flat_steps,
                                     "does-not-grow", FLAT_RATIO)},
        {"label": "export-pays",
         "what": "the arm opened in the export preview pays the replay",
         "problems": growth_problems("the arm opened in the export preview", paying_steps,
                                     "grows", GROWTH_RATIO)},
        {"label": "two-arms-apart",
         "what": "the two arms are apart at the deep frame",
         "problems": apart_problems("the two arms", flat_steps, paying_steps, APART_RATIO)},
        {"label": "real-time-growth-is-a-share",
         "what": "the real-time arm's growth is a share of the export arm's",
         "problems": growth_share_problems("the two arms", flat_steps, paying_steps, GROWTH_SHARE)},
    ]
    reverse = [
        {"label": "fed-the-export-readings",
         "what": "the real-time arm fed the export arm's whole readings (it replayed from the start frame)",
         "problems": growth_problems("the arm opened in the real-time preview", paying_steps,
                                     "does-not-grow", FLAT_RATIO),
         "needles": [REPLAY_PHASE, str(_end_ms(paying_steps, first=True)), str(_end_ms(paying_steps))]},
        {"label": "fed-the-real-time-readings",
         "what": "the export arm fed the real-time arm's whole readings (it stopped paying)",
         "problems": growth_problems("the arm opened in the export preview", flat_steps, "grows",
                                     GROWTH_RATIO),
         "needles": [REPLAY_PHASE, str(_end_ms(flat_steps))]},
        {"label": "fed-the-cheap-deep-reading",
         "what": "the paying arm fed the flat arm's deep reading (the two arms cost the same)",
         "problems": apart_problems("the two arms", flat_steps, with_deep(paying_steps, flat_steps),
                                    APART_RATIO),
         "needles": [REPLAY_PHASE, str(_end_ms(flat_steps))]},
        {"label": "fed-the-dear-deep-reading",
         "what": "the flat arm fed the paying arm's deep reading (its own growth is the paying growth)",
         "problems": growth_share_problems("the two arms", fed_flat, paying_steps, GROWTH_SHARE),
         "needles": [REPLAY_PHASE, str(_growth([step_ms(step) for step in fed_flat]))]},
        {"label": "identity-stripped",
         "what": "the reading with its identity stripped (which copy, which frame the world starts from)",
         "problems": identity_problems(stripped_reading(reading)),
         "needles": list(IDENTITY_KEYS)},
    ]
    return control, reverse


def arm_vacuity_problems(control, reverse):
    """这一批臂作数不作数：控制臂红了 / 反证臂判空 / 反证臂红了却没点名。空 = 都作数。"""
    problems = []
    for arm in control:
        if arm["problems"]:
            problems.append("the control arm %s came back red (%s): %s"
                            % (arm["label"], arm["what"], " | ".join(arm["problems"])))
    for arm in reverse:
        if not arm["problems"]:
            problems.append("the counter-proof arm %s spins on nothing: %s can no longer fail on the reading"
                            " it is about (%s), so this criterion would be green on anything"
                            % (arm["label"], arm["what"], ITEM_NAME))
            continue
        joined = " | ".join(arm["problems"])
        unnamed = [needle for needle in arm["needles"] if needle not in joined]
        if unnamed:
            problems.append("the counter-proof arm %s went red without naming %s: %s"
                            % (arm["label"], " / ".join(repr(needle) for needle in unnamed), joined))
    return problems


def arm_lines(control, reverse):
    """那一行转录（两组挤成一行）：每个臂的名字 + 它在这一跑是绿是红（红了也在转录里读得到）。"""
    return ["[BENCH-ARM] arms: control %s | counter-proof %s"
            % (" ".join("%s=%s" % (arm["label"], "green" if not arm["problems"] else "RED")
                        for arm in control),
               " ".join("%s=%s" % (arm["label"], "red" if arm["problems"] else "GREEN")
                        for arm in reverse))]


def self_check(readings):
    """**重新**把一份存盘读数喂给同一批臂（待测项自己每次真跑也会喂一遍）。-> 退出码。"""
    flat = steps_of(FLAT_ARM, readings)
    paying = steps_of(PAYING_ARM, readings)
    control, reverse = arm_verdicts(flat, paying, reading_from_readings(readings))
    for arm in control:
        print("[SELF-CHECK] control %s: %s"
              % (arm["what"], "green" if not arm["problems"] else "RED: " + " | ".join(arm["problems"])))
    for arm in reverse:
        print("[SELF-CHECK] counter-proof %s: %s"
              % (arm["what"],
                 ("red: " + " | ".join(arm["problems"])) if arm["problems"] else "GREEN"))
    unexpected = arm_vacuity_problems(control, reverse)
    for problem in unexpected:
        fail(problem)
    print("[SELF-CHECK] %d control arm(s) green, %d counter-proof arm(s) red and naming their numbers"
          % (len(control), len(reverse)))
    return EXIT_UNEXPECTED if unexpected else EXIT_OK


def readings_from_twin(path):
    """机读那一份里属于这一条待测项的那些 [READING] 行 -> {键: 值}。"""
    rows = {}
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("kind") == "reading" and record.get("item") == ITEM_NAME:
                rows[record["key"]] = record["value"]
    return rows


def newest_twin(directory=DEFAULT_RESULTS):
    """默认那一份：结果目录里最新的机读孪生（没有就是 None）。"""
    if not os.path.isdir(directory):
        return None
    twins = [os.path.join(directory, name) for name in os.listdir(directory)
             if name.endswith(".jsonl")]
    return max(twins, key=os.path.getmtime) if twins else None


USAGE = """usage: python benchmarks/nothing_replays_unless_named_in_real_time.py [--against RESULT.jsonl]

   --against RESULT.jsonl   the machine-readable twin of ONE bench run; the readings it holds for this
                            item are fed back to this item's four ratios and to its identity gate
                            (default: the newest *.jsonl under %s)
   -h | --help              this text

 the control arms have to come back green (they read that run's own two arms) and every counter-proof
 arm has to come back red AND name what it compared (the phase, the two numbers, the identity cell)
 exit codes: 0 all as expected / 1 one arm went the other way / 2 nothing to check against""" \
    % DEFAULT_RESULTS


def main(argv):
    if any(token.lower() in ("-h", "--help", "/?") for token in argv):
        print(USAGE)
        return EXIT_OK
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--against", default=None)
    known, extras = parser.parse_known_args(argv)
    if extras:
        fail("%r is not an argument of this self-check (its whole surface is: --against RESULT.jsonl)"
             % extras[0])
        return EXIT_CANNOT_CHECK
    path = known.against or newest_twin()
    if not path:
        fail("nothing to check against: no *.jsonl under %s (run mise run bench first, or name one with"
             " --against)" % DEFAULT_RESULTS)
        return EXIT_CANNOT_CHECK
    if not os.path.isfile(path):
        fail("nothing to check against: %s is not on disk" % path)
        return EXIT_CANNOT_CHECK
    readings = readings_from_twin(path)
    if not readings:
        fail("%s holds no readings for the item %r (a bench run of this tree writes them under [READING]"
             " lines)" % (path, ITEM_NAME))
        return EXIT_CANNOT_CHECK
    print("[SELF-CHECK] against %s: %d reading(s) of %s" % (path, len(readings), ITEM_NAME))
    return self_check(readings)


# BENCH-ITEM: the_replay_account_in_the_two_previews -- the evaluation_replay ledger of one edit at three frame depths, in the two previews
BENCH_ITEMS = (
    bench_item("the_replay_account_in_the_two_previews",
               "one offscreen window per preview, one and the same small script at three frame depths"
               " far apart (one request per command, the on-demand phase reading taken before and after"
               " each): the evaluation_replay ledger of one edit in the real-time arm (which must not pay"
               " the replay-to-your-frame account) and in its export reference (which must), plus the four"
               " ratios between them and the identity of both arms (which copy, which frame the world"
               " starts from)",
"{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('edit_pose', component='py', value=5.0)['data']\"} | "
               "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
               "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('set_frame', frame=300)['data']\"} | "
               "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
               "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('edit_pose', component='py', value=7.0)['data']\"} | "
               "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
               "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('set_frame', frame=600)['data']\"} | "
               "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
               "{\"op\": \"run_script\", \"script\": \"import mmdm\\nmmdm.invoke_operator('edit_pose', component='py', value=9.0)['data']\"} | "
               "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-APPEARANCE ' + json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))\"} | "
               "{\"op\": \"run_script\", \"script\": \"import json\\nprint('T119-EVIDENCE ' + json.dumps(mmdm.invoke_operator('evidence')['data'], sort_keys=True))\"}",
               the_replay_account_in_the_two_previews),
)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
