#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**两次**），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里
#   有一笔预算：这一票的两条臂各自是一台**离屏**控制端口 —— 一台开场声明实时预览、一台开场声明导出预览，
#   同一份小脚本在它们上面**逐条**跑（每条命令一条请求，命令前后各读一次那条按需的相位读数）。
#   两条臂不能共用一台窗口（一台窗口不可能同时在两份预览里），所以两次是下限。冷启的数是 worker 里真的数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。**分钟级的那两条 268 臂不在这里**（它们是票面读数，
#   见 .scratch/real-time-preview/issues/09-*.md）。
"""实时预览下没人再付"重放到你站的那一帧"那一笔；导出预览那条路仍然如实付它，产物一字不差。

判的是**相位读数**（op=phases 的名单，按**名字**取，不按位置），而且每一条读数都从**一次真跑**里取：
控制端口那个窗口自己的答案、两次累计相位读数之差、以及脚本自己印出来的点名读数（appearance() / evidence()）。
一台窗口 = 一条臂；两条臂跑的是**同一份小脚本**（同一串命令、同一份编辑值），只差开场声明那一个字
（set_preview(<名字>)），所以两条臂互为对照。

这一票买的四样：

1. **实时那条路不付那一笔**：世界已经站在你那一帧上（先挪游标 + 点名要一次外观把它走到那儿），此后在同
   一帧上改一次编辑数据，evaluation_replay 那一相**不随这一帧有多深而涨** —— 那是"重放到你站的那一帧"
   这笔账的形状（连续跑 depth+1 帧），不是"再算一帧"的形状。
2. **导出那条路如实付**：同一串命令、同一个入口，那一相**真的涨**，而且涨得随帧深而变（从起始帧连续跑
   到光标那一帧）。
3. **两条臂之间的差**：同一个深帧上，该付的那条路比不付的那条贵若干倍。
4. **实时那份不产生产物**：同一份脚本跑完之后点名要的产物摘要（evidence() 的 product_sha256 /
   product_bytes）与**全程导出**那一次逐位相同（两条臂各一次真跑）。

读数怎么摊：每一步 = **一条编辑命令 + 紧跟它的那次点名读**（appearance()），括号是"编辑命令之前读一次
相位、读之后（也就是那次点名读之后）再读一次"。这一笔账落在这一对里的哪一条请求上**不进判据**：产品今天
把编辑之后的收尾（refresh_after_edit + 站在活范围那一帧上重新求值）做在**编辑命令自己那一条请求里**
（实测：导出的编辑命令那一条就付掉了整笔重放，紧跟的那次读是 0），别的形状（将来把它挪到那次读上）照样
判得出来 —— 判的是"这一对花了多少"，不是"哪一条请求花的"。每一条请求自己的差还是逐条打出来（"逐条对"）。

反证每条都有：同一个判据函数喂给**弄坏的相位读数**必须红，并在那句话里点名它比的是**哪两个数**
（相名 + 两次累计读数）；控制臂先自证真读数本来是绿的。四条反证臂：实时那条路开始重放（喂导出那一份）、
导出那条路不再付（喂实时那一份）、两条臂一样贵、以及一臂交了另一份产物。

前提：真资产 miku.pmx + lamb-long.vmd（缺 ⇒ 红，不 skip —— 这一族判的是产品，不是工具链）。
"""

import hashlib
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from ground_truth import require_lamb, require_miku      # noqa: E402 —— 真资产的定位与红契约
from test_92_control_port import Port                    # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                          # noqa: E402

TMP = tmp_root.tmp_dir("t119-nothing-replays-unless-named-in-real-time")

#: 这一格的两个取值（两个入口都点名的名字，一个字不改）。
EXPORT = "export"
REAL_TIME = "real-time"

#: 那一相的名字（产品那一侧同一组名字）：判据按**名字**取，不按位置。
REPLAY_PHASE = "evaluation_replay"
#: "这条命令真的改了编辑数据"那一相（test_104 判过它的遍数；这里拿它当**前提**：这几条命令不是空跑）。
DIGEST_PHASE = "edit_digest"
CALLS_KEY = "calls"
MS_KEY = "ms"
PHASES_OP = "phases"

#: 那份小脚本：三个帧深（浅 / 中 / 深），每一个上**一条真的改了编辑数据的命令** + 紧跟它的那次点名读。
#: 帧深差得开（6 / 300 / 600）是为了让"随帧深增长"这件事在读数上分得出来。
DEPTHS = (6, 300, 600)
BONE = 0
EDIT_COMPONENT = "py"
EDIT_VALUES = (5.0, 7.0, 9.0)

#: 一条请求最多等多久（真资产上一条编辑命令是秒级：一次重建 + 一段重放）。
READ_TIMEOUT_S = 900

#: 闸门（**比例**，不是绝对毫秒：数字随机器与负载移动，读的是两条臂之间的差）。
#:   实测（这一棵树、这个二进制、醒着的机器，三次跑）：实时那条臂那一步 157 / 204 / 169 ms（浅 / 中 / 深），
#:   深比浅 1.07（另两跑 0.86 与 1.11）；导出那条臂 102 / 479 / 936 ms，深比浅 9.2（另两跑 7.5 与 9.5）。所以：
#:   * 不付的那条路：深帧那一步 ≤ 浅帧那一步的 2.5 倍（实测 1.07，留 2.3 倍余量）；
#:   * 该付的那条路：深帧 ≥ 浅帧的 4 倍（实测 9.5，留 2.4 倍余量）；
#:   * 同一个深帧上两条臂相差 ≥ 4 倍（实测 7.2）；
#:   * 不付的那条路的"增长"只能是该付的那条路增长的 1/4 以下（实测 10/682 ≈ 0.015，余量最大的一条，
#:     也是"实时那条路没有在重放"最直接的那一句）。
FLAT_RATIO = 2.5
GROWTH_RATIO = 4.0
APART_RATIO = 4.0
GROWTH_SHARE = 0.25

#: 脚本自己印出来的那两行点名的读数（判据读的就是产品自己交出来的那几格）。
APPEARANCE_MARK = "T119-APPEARANCE "
EVIDENCE_MARK = "T119-EVIDENCE "
#: 产物摘要那两格 + 一句判"不是空读数"的话用的十六进制形态。
HEX64 = re.compile(r"^[0-9a-f]{64}$")
PRODUCT_CELLS = ("product_sha256", "product_bytes")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


# ============================================================ 相位读数（按名字取，两次读数之差）


def reading_of(block, phase):
    """一块相位读数里某一相那两格：读不到就交回 None（**不拿 0 冒充**读不到）。"""
    if not isinstance(block, dict):
        return None
    reading = block.get(phase)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    ms = reading.get(MS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    if isinstance(ms, bool) or not isinstance(ms, (int, float)):
        return None
    return {CALLS_KEY: calls, MS_KEY: float(ms)}


def phase_delta(before, after, phase):
    """一个括号里某一相走了多少：两次**累计**读数之差。

    读数只按名字取。两次里任何一次**没有这一格**都交回 None —— "读不到"与"没花钱"是两件事，
    判据自己会点名前者。
    """
    was = reading_of(before, phase)
    now = reading_of(after, phase)
    if was is None or now is None:
        return None
    return {CALLS_KEY: now[CALLS_KEY] - was[CALLS_KEY],
            MS_KEY: round(now[MS_KEY] - was[MS_KEY], 6),
            "phase_before": was, "phase_after": now}


def sum_deltas(first, second):
    """一对请求合计的那一笔（两次读数之差相加）；任何一边读不到就是读不到。"""
    if first is None or second is None:
        return None
    return {CALLS_KEY: first[CALLS_KEY] + second[CALLS_KEY],
            MS_KEY: round(first[MS_KEY] + second[MS_KEY], 6),
            "phase_before": first["phase_before"], "phase_after": second["phase_after"]}


def phase_text(phase, reading):
    """一句话里的那两次读数里的第二个（反证要点名的就是相名 + 这两个数）。"""
    if reading is None:
        return "%s: no reading at all (the phase is not in the answer)" % phase
    return "%s: calls=%s ms=%s" % (phase, reading[CALLS_KEY], reading[MS_KEY])


def two_readings_text(phase, reading, what):
    """同一个括号的两次累计读数（"读之前是多少、读之后是多少"）。"""
    if reading is None:
        return "%s (%s): no reading at all (the phase is not in the answer)" % (phase, what)
    return ("%s (%s): the reading before said calls=%s ms=%s and after it said calls=%s ms=%s"
            % (phase, what, reading["phase_before"][CALLS_KEY], reading["phase_before"][MS_KEY],
               reading["phase_after"][CALLS_KEY], reading["phase_after"][MS_KEY]))


# ============================================================ 纯判据函数


def step_ms(step):
    """一步那一笔的毫秒；那一相读不到就是 None。"""
    reading = step.get("replay")
    return None if reading is None else float(reading[MS_KEY])


def growth_problems(label, steps, relation, ratio):
    """同一相在几步上的读数：该付的那条路要随帧深涨，不付的那条路不许涨。空 = 一致。

    relation="grows"          —— 帧最深那一步 ≥ 帧最浅那一步的 ratio 倍（那条路真的从起始帧跑到了你站的帧）；
    relation="does-not-grow"  —— 帧最深那一步 ≤ 帧最浅那一步的 ratio 倍（那一笔不随帧深增长）。

    每一步的读数是"编辑命令 + 紧跟它的那次点名读"合起来的那一笔（见模块 docstring）：这一笔落在两条请求里的
    哪一条不进这条判据。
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


def product_identity_problems(label, arm_a, arm_b):
    """实时那条路跑完之后点名到的产物摘要与全程导出那一次逐位相同。空 = 一致。"""
    problems = []
    for name, arm in (("the arm opened in the real-time preview", arm_a),
                      ("the arm opened in the export preview", arm_b)):
        if arm.get("preview") != arm.get("declared"):
            problems.append("%s: %s did not land in the copy it declared (it declared %r and the session reads"
                            " %r), so the product below was not named in that copy"
                            % (label, name, arm.get("declared"), arm.get("preview")))
        sha = arm.get("product_sha256")
        if not HEX64.match(str(sha or "")):
            problems.append("%s: %s reports no product sha256 (%r)" % (label, name, sha))
        if int(arm.get("product_bytes") or 0) <= 0:
            problems.append("%s: %s reports %r bytes of product (an empty product is not a product)"
                            % (label, name, arm.get("product_bytes")))
    if arm_a.get("declared") == arm_b.get("declared"):
        problems.append("%s: the two arms declare the same copy (%r): this is not the comparison of the two"
                        " previews" % (label, arm_a.get("declared")))
    for cell in PRODUCT_CELLS:
        left = arm_a.get(cell)
        right = arm_b.get(cell)
        if left != right:
            problems.append("%s: %s differs between the two arms: the arm opened in the real-time preview reads"
                            " %r while the arm opened in the export preview reads %r - the real-time preview"
                            " produces nothing of its own, what is delivered is this edit data's product"
                            % (label, cell, left, right))
    return problems


def two_worlds_problems(label, arm_a, arm_b):
    """控制组：两条臂在同一帧上自己那一份**外观**不同（两份世界从第一帧起就不一样）。空 = 一致。

    没有这一条，"产物摘要逐位相同"可能只是"什么都没发生"：两条臂各有自己那一份世界（ADR-0036 第 4 条）。
    """
    problems = []
    pair = (("the arm opened in the real-time preview", str(arm_a.get("own_appearance") or "")),
            ("the arm opened in the export preview", str(arm_b.get("own_appearance") or "")))
    for name, value in pair:
        if not HEX64.match(value):
            problems.append("%s: %s reports no appearance fingerprint (%r)" % (label, name, value))
    if pair[0][1] and pair[0][1] == pair[1][1]:
        problems.append("%s: the two arms hand over the very same batch of bytes (%s) at frame %s after the"
                        " same string of commands: the two previews are not two worlds here, so 'the product is"
                        " the same' would not say anything"
                        % (label, pair[0][1][:16], arm_a.get("own_frame")))
    return problems


def premise_problems(label, arm):
    """前提：这一臂真的是它声明的那一份，这几条编辑命令**真的改了编辑数据**，读点名到的是那一帧。空 = 一致。"""
    problems = []
    if arm.get("preview") != arm.get("declared"):
        problems.append("%s: the session reads preview=%r while this arm declared %r"
                        % (label, arm.get("preview"), arm.get("declared")))
    if arm.get("has_model") is not True or arm.get("has_motion") is not True:
        problems.append("%s: the session carries no model/motion, so there is nothing to edit: %s"
                        % (label, fold(json.dumps(arm.get("opened") or {}, sort_keys=True))))
    for step in arm.get("steps") or []:
        edit = step.get("edit") or {}
        if not edit.get("ok"):
            problems.append("%s: the edit command at frame %s did not run: %s"
                            % (label, step.get("frame"), fold(edit.get("problem") or "")))
        digest = edit.get("digest")
        calls = None if digest is None else digest.get(CALLS_KEY)
        if not calls:
            problems.append("%s: the edit command at frame %s recomputed %s %r time(s) (%s): a command that"
                            " really changes the edit data recomputes it, and this criterion is about the"
                            " commands that do"
                            % (label, step.get("frame"), DIGEST_PHASE, calls,
                               two_readings_text(DIGEST_PHASE, digest,
                                                 "the edit at frame %s" % step.get("frame"))))
        if step.get("cursor") != step.get("frame"):
            problems.append("%s: the read after the edit at frame %s answered for frame %r"
                            % (label, step.get("frame"), step.get("cursor")))
        if step.get("world_frame") != step.get("frame"):
            problems.append("%s: after the read the cursor stands on frame %r while the world stands on %r:"
                            " this criterion compares the frames the world already stands on"
                            % (label, step.get("cursor"), step.get("world_frame")))
        if not HEX64.match(str(step.get("appearance") or "")):
            problems.append("%s: the read after the edit at frame %s answered no upload fingerprint (%r)"
                            % (label, step.get("frame"), step.get("appearance")))
    return problems


# ============================================================ 那份小脚本（一条臂一份，只差一个字）


def appearance_request():
    """点名要外观那一条请求：产品把答案印成一行 JSON，判据读的就是那一行。"""
    return "import json\nprint(%r + json.dumps(mmdm.session.appearance(), sort_keys=True))" % APPEARANCE_MARK


def evidence_request():
    return "import json\nprint(%r + json.dumps(mmdm.session.evidence(), sort_keys=True))" % EVIDENCE_MARK


def entries(preview):
    """那份小脚本一**条请求**一项地摆出来：[{kind, frame, lines}]。

    第一条是开场声明（装载 + 点名哪一份 + 站到浅帧上 + 世界走到那一帧），落在**同一条请求**里：一条请求
    是原子的，节拍插不进中间，所以缺省值不参与。后面每一项就是这个列表里的一项。
    """
    plan = [{"kind": "declare", "frame": DEPTHS[0], "lines": [
        "mmdm.session.open_model(%r)" % require_miku(),
        "mmdm.session.open_motion(%r)" % require_lamb(),
        "mmdm.session.set_preview(%r)" % preview,
        "mmdm.session.select_bone(%d)" % BONE,
        "mmdm.session.set_frame(%d)" % DEPTHS[0],
        appearance_request(),
    ]}]
    for index, depth in enumerate(DEPTHS):
        if index:
            plan.append({"kind": "cursor", "frame": depth,
                         "lines": ["mmdm.session.set_frame(%d)" % depth]})
            plan.append({"kind": "reach", "frame": depth, "lines": [appearance_request()]})
        plan.append({"kind": "edit", "frame": depth,
                     "lines": ["mmdm.session.edit_pose(%r, %r)" % (EDIT_COMPONENT, EDIT_VALUES[index])]})
        plan.append({"kind": "read", "frame": depth, "lines": [appearance_request()]})
    plan.append({"kind": "evidence", "frame": DEPTHS[-1], "lines": [evidence_request()]})
    return plan


def script_text(preview):
    """那份小脚本的**文本**（一条臂一份，两条只差 set_preview 那一个字）：sha256 与行数进读数。"""
    lines = ["# T119: the same small script in both previews - only the declared copy differs",
             "import mmdm", "import json"]
    for entry in entries(preview):
        lines += entry["lines"]
    return "\n".join(lines) + "\n"


def named_of(text, mark):
    """一条请求的答案里产品自己印出来的那一行 JSON（没有 / 不是一个 JSON 就是 None）。"""
    for line in (text or "").splitlines():
        if line.startswith(mark):
            try:
                return json.loads(line[len(mark):])
            except ValueError:
                return None
    return None


class Arm(object):
    """一条臂：一台离屏控制端口 + 那份小脚本**逐条**跑一遍，每条请求前后各读一次相位。"""

    def __init__(self, preview):
        self.preview = preview
        self.label = "t119-%s" % preview.replace("-", "")
        self.port = Port(label=self.label, timeout=READ_TIMEOUT_S)
        if self.port.port is None:
            raise AssertionError("the %s arm opened no control port at all: %s"
                                 % (preview, fold("\n".join(self.port.lines))))
        self.rows = []

    def ask(self, request):
        return self.port.ask_json(request, read_timeout=READ_TIMEOUT_S)

    def run(self, lines):
        """一条请求 = 这一项的那几行（逐条跑：一项一条请求），前后各读一次相位。"""
        before = self.phases()
        answer = self.ask({"op": "run_script", "script": "import mmdm\n" + "\n".join(lines)})
        after = self.phases()
        row = {"kind": None, "frame": None, "lines": list(lines), "ok": answer.get("ok"),
               "duration_ms": answer.get("duration_ms"), "state": answer.get("state") or {},
               "text": answer.get("text") or "",
               "replay": phase_delta(before, after, REPLAY_PHASE),
               "digest": phase_delta(before, after, DIGEST_PHASE)}
        if not answer.get("ok"):
            row["problem"] = fold(json.dumps({name: answer.get(name)
                                              for name in ("refused", "refusal", "text", "traceback")}))
        self.rows.append(row)
        return row

    def phases(self):
        block = self.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    def close(self):
        self.port.close()


def run_arm(preview):
    """跑一条臂：那份小脚本逐条跑完，把每一步摊平成读数（判据读的就是它）。"""
    os.makedirs(TMP, exist_ok=True)
    arm = Arm(preview)
    try:
        text = script_text(preview)
        script = os.path.join(TMP, "the-same-small-script-%s.py" % preview.replace("-", ""))
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        report = {"declared": preview, "script": script,
                  "script_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                  "script_lines": len(text.splitlines()),
                  "rows": [], "steps": []}
        pending_edit = None
        for entry in entries(preview):
            row = arm.run(entry["lines"])
            row["kind"] = entry["kind"]
            row["frame"] = entry["frame"]
            report["rows"].append(row)
            if entry["kind"] == "declare":
                report["opened"] = row["state"]
            if entry["kind"] == "edit":
                pending_edit = row
            if entry["kind"] == "read":
                report["steps"].append({
                    "frame": entry["frame"], "edit": pending_edit, "read": row,
                    "replay": sum_deltas(pending_edit.get("replay"), row.get("replay")),
                    "cursor": row["state"].get("frame"),
                    "world_frame": row["state"].get("world_frame"),
                    "appearance": (named_of(row["text"], APPEARANCE_MARK) or {}).get("upload_fingerprint"),
                })
        opened = report.get("opened") or {}
        evidence = named_of([row for row in report["rows"] if row["kind"] == "evidence"][0]["text"],
                            EVIDENCE_MARK) or {}
        report.update({"preview": opened.get("preview"), "has_model": opened.get("has_model"),
                       "has_motion": opened.get("has_motion"), "undo_depth": opened.get("undo_depth"),
                       "end_frame": opened.get("end_frame"), "evidence": evidence,
                       "edit_digest": evidence.get("edit_digest"),
                       "product_bytes": evidence.get("product_bytes"),
                       "product_sha256": evidence.get("product_sha256")})
        report["own_appearance"] = report["steps"][0].get("appearance") if report["steps"] else None
        report["own_frame"] = report["steps"][0].get("frame") if report["steps"] else None
        report["window_lines"] = arm.port.lines[-5:]
        return report
    finally:
        arm.close()


class TheSmallScriptInTheTwoPreviewsTest(unittest.TestCase):
    """同一份小脚本、两条入口臂：实时那一臂不付"重放到你站的那一帧"，导出那一臂照付，产物一字不差。"""

    @classmethod
    def setUpClass(cls):
        cls.real_time = run_arm(REAL_TIME)
        cls.export = run_arm(EXPORT)
        broken = [row.get("problem") for arm in (cls.real_time, cls.export) for row in arm["rows"]
                  if not row["ok"]]
        assert not broken, "an arm did not run its script: %s" % fold(json.dumps(broken))
        print("[T119] premise: one and the same %d-line small script in two copies (only the declared copy"
              " differs), the real fixtures %s / %s, the frames %s"
              % (cls.real_time["script_lines"], os.path.basename(require_miku()),
                 os.path.basename(require_lamb()), list(DEPTHS)))
        for arm in (cls.real_time, cls.export):
            print("[T119] arm %-9s script %s (%d lines)  session: preview=%s has_model=%s frame=%s"
                  " world_frame=%s end_frame=%s"
                  % (arm["declared"], arm["script_sha256"][:12], arm["script_lines"], arm["preview"],
                     arm["has_model"], (arm["opened"] or {}).get("frame"),
                     (arm["opened"] or {}).get("world_frame"), arm["end_frame"]))
            for row in arm["rows"]:
                print("[T119]   %-8s frame %-5s ok=%-5s %-6s ms  %s"
                      % (row["kind"], row["frame"], row["ok"], row["duration_ms"],
                         two_readings_text(REPLAY_PHASE, row["replay"],
                                           "the %s request" % row["kind"])))
            for step in arm["steps"]:
                print("[T119]   step frame %-5s edit+read = calls=%s ms=%s   (before the edit %s | after the"
                      " read %s)"
                      % (step["frame"], (step["replay"] or {}).get(CALLS_KEY), step_ms(step),
                         phase_text(REPLAY_PHASE, (step["replay"] or {}).get("phase_before")),
                         phase_text(REPLAY_PHASE, (step["replay"] or {}).get("phase_after"))))
            print("[T119] arm %-9s own appearance at frame %s: %s   product: sha256=%s bytes=%s digest=%s"
                  % (arm["declared"], arm["own_frame"], str(arm["own_appearance"])[:16],
                     str(arm["product_sha256"])[:16], arm["product_bytes"], str(arm["edit_digest"])[:16]))

    # ---- 前提（这一臂真的是它声明的那一份，而且这几条命令真的改了编辑数据）----

    def test_the_premise_is_the_two_declared_copies_and_commands_that_really_edited(self):
        problems = premise_problems("the real-time arm", self.real_time)
        problems += premise_problems("the export arm", self.export)
        if self.real_time["declared"] == self.export["declared"]:
            problems.append("the two arms declare the same copy (%r)" % self.real_time["declared"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(self.real_time["script_sha256"], self.export["script_sha256"],
                            "the two arms ran the very same script text, so the one line that says which copy"
                            " they are looking at did not take part: %s" % self.real_time["script_sha256"])
        for arm in (self.real_time, self.export):
            self.assertEqual(len(arm["steps"]), len(DEPTHS),
                             "the %s arm carried %d step(s) instead of %d (one edit per frame)"
                             % (arm["declared"], len(arm["steps"]), len(DEPTHS)))

    def test_commands_that_changed_nothing_turn_the_premise_red(self):
        #   反证臂：这条前提判的是"这几条命令真的改了编辑数据"，喂给"摘要一遍都没重算"的读数必须红。
        control = premise_problems("the real-time arm", self.real_time)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        silent = dict(self.real_time)
        silent["steps"] = []
        for step in self.real_time["steps"]:
            blank = dict(step)
            blank["edit"] = dict(step["edit"])
            blank["edit"]["digest"] = {CALLS_KEY: 0, MS_KEY: 0.0,
                                       "phase_before": {CALLS_KEY: 3, MS_KEY: 1.0},
                                       "phase_after": {CALLS_KEY: 3, MS_KEY: 1.0}}
            silent["steps"].append(blank)
        problems = premise_problems("the real-time arm", silent)
        self.assertTrue(problems, "an arm whose edits recomputed the edit data zero times is still taken as a"
                                  " premise: %r" % (problems,))
        self.assertIn(DIGEST_PHASE, "\n".join(problems))

    # ---- 判据 1：实时那条路不付那一笔（那一相不随帧深增长）

    def test_the_real_time_arm_does_not_pay_the_replay_to_its_frame(self):
        problems = growth_problems("the arm opened in the real-time preview", self.real_time["steps"],
                                   "does-not-grow", FLAT_RATIO)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.real_time["preview"], REAL_TIME)

    def test_a_real_time_arm_that_replayed_from_the_start_frame_turns_that_criterion_red(self):
        #   反证臂：把导出那一份读数喂给同一条判据函数 —— 那条路真的在重放到你站的那一帧 ⇒ 必须红，
        #   并点名它比的是哪两个数（相名 + 两次读数差的那两个毫秒数）。
        control = growth_problems("the arm opened in the real-time preview", self.real_time["steps"],
                                  "does-not-grow", FLAT_RATIO)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        paying = list(self.export["steps"])
        problems = growth_problems("the arm opened in the real-time preview", paying, "does-not-grow", FLAT_RATIO)
        self.assertTrue(problems, "an arm whose edit read replayed from the start frame to the frame it stands"
                                  " on is still judged as not paying it: %r" % (problems,))
        joined = "\n".join(problems)
        self.assertIn(REPLAY_PHASE, joined)
        self.assertIn("%s" % step_ms(paying[-1]), joined)
        self.assertIn("%s" % step_ms(paying[0]), joined)
        #   同一个形状喂给"增长份额"那条判据也一样：那条路自己的增长就是这笔账。
        problems = growth_share_problems("the two arms", paying, self.export["steps"], GROWTH_SHARE)
        self.assertTrue(problems, "an arm whose growth equals the paying arm's growth is still judged as not"
                                  " paying it: %r" % (problems,))
        self.assertIn(REPLAY_PHASE, "\n".join(problems))

    # ---- 判据 2：导出那条路如实付

    def test_the_export_arm_pays_the_replay_to_its_frame(self):
        problems = growth_problems("the arm opened in the export preview", self.export["steps"],
                                   "grows", GROWTH_RATIO)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.export["preview"], EXPORT)

    def test_an_export_arm_that_stopped_paying_turns_that_criterion_red(self):
        control = growth_problems("the arm opened in the export preview", self.export["steps"],
                                  "grows", GROWTH_RATIO)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        flat = list(self.real_time["steps"])
        problems = growth_problems("the arm opened in the export preview", flat, "grows", GROWTH_RATIO)
        self.assertTrue(problems, "an export arm that paid the same at a shallow frame and a deep one is still"
                                  " judged as paying the replay: %r" % (problems,))
        joined = "\n".join(problems)
        self.assertIn(REPLAY_PHASE, joined)
        self.assertIn("%s" % step_ms(flat[-1]), joined)

    # ---- 判据 3：同一个深帧上两条臂相差若干倍

    def test_the_two_arms_are_apart_at_the_deep_frame(self):
        problems = apart_problems("the two arms", self.real_time["steps"], self.export["steps"], APART_RATIO)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_two_arms_that_cost_the_same_turn_that_criterion_red(self):
        control = apart_problems("the two arms", self.real_time["steps"], self.export["steps"], APART_RATIO)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        #   喂给"两条臂一样贵"的那一份读数：把该付那一条的深帧读数换成不付那一条的。
        same = [dict(step) for step in self.export["steps"]]
        same[-1]["replay"] = dict(self.real_time["steps"][-1]["replay"])
        problems = apart_problems("the two arms", self.real_time["steps"], same, APART_RATIO)
        self.assertTrue(problems, "two arms that cost the same at the deep frame are still judged as apart: %r"
                                  % (problems,))
        joined = "\n".join(problems)
        self.assertIn(REPLAY_PHASE, joined)
        self.assertIn("%s" % step_ms(same[-1]), joined)

    def test_the_real_time_arms_growth_is_a_share_of_the_export_arms(self):
        problems = growth_share_problems("the two arms", self.real_time["steps"], self.export["steps"],
                                         GROWTH_SHARE)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_arm_whose_growth_is_the_paying_arms_turns_that_criterion_red(self):
        control = growth_share_problems("the two arms", self.real_time["steps"], self.export["steps"],
                                        GROWTH_SHARE)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        #   喂给"不付的那条路自己也涨了这么多"的那一份读数（它的增长 = 该付那条的增长）。
        copy = [dict(step) for step in self.real_time["steps"]]
        copy[-1]["replay"] = dict(self.export["steps"][-1]["replay"])
        problems = growth_share_problems("the two arms", copy, self.export["steps"], GROWTH_SHARE)
        self.assertTrue(problems, "an arm whose growth equals the paying arm's is still judged as not paying: %r"
                                  % (problems,))
        joined = "\n".join(problems)
        self.assertIn(REPLAY_PHASE, joined)
        self.assertIn("%s" % (step_ms(copy[-1]) - step_ms(copy[0])), joined)

    # ---- 判据 4：实时那份不产生产物（点名到的产物摘要与全程导出那一次相同）

    def test_the_real_time_arm_reports_the_same_product_as_the_all_export_run(self):
        problems = product_identity_problems("the two arms", self.real_time, self.export)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.real_time["product_sha256"], self.export["product_sha256"])

    def test_an_arm_that_reports_another_product_turns_that_criterion_red(self):
        control = product_identity_problems("the two arms", self.real_time, self.export)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        other = dict(self.export)
        other["product_sha256"] = "0" * 64
        problems = product_identity_problems("the two arms", self.real_time, other)
        self.assertTrue(problems, "two arms that hand over different products are still judged as fine: %r"
                                  % (problems,))
        joined = "\n".join(problems)
        self.assertIn("product_sha256", joined)
        self.assertIn("0" * 16, joined)
        #   另一份：那一格整个缺席（空串 / 0 字节），也不许当成"相同"。
        missing = dict(self.export)
        missing["product_sha256"] = ""
        missing["product_bytes"] = 0
        problems = product_identity_problems("the two arms", self.real_time, missing)
        self.assertTrue(problems, "an arm that reports no product at all is still judged as fine: %r"
                                  % (problems,))
        self.assertIn("product_sha256", "\n".join(problems))

    def test_the_two_arms_really_are_two_worlds(self):
        problems = two_worlds_problems("the two arms", self.real_time, self.export)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_two_arms_that_upload_the_same_bytes_turn_that_control_red(self):
        control = two_worlds_problems("the two arms", self.real_time, self.export)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        merged = dict(self.export)
        merged["own_appearance"] = self.real_time["own_appearance"]
        problems = two_worlds_problems("the two arms", self.real_time, merged)
        self.assertTrue(problems, "two arms that hand over the same batch while each stands in its own copy are"
                                  " still judged as fine: %r" % (problems,))
        self.assertIn(str(self.real_time["own_appearance"])[:16], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
