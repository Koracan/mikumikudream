#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**三次**），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：一台**真显示**的控制端口（实时预览那一档的全部点名读数 ——
#   静置时外观在涨而帧号一个字不变、世界帧号就在游标那一帧上、切到导出之后游标与世界两格如实分开），
#   加**两次**脚本入口（同一份脚本、只差 --preview 一个字：开场实时 / 全程导出）。冷启的数是 worker 里
#   真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
"""判据与它们的锚点（real-time-preview 票 07）：把这一族的保证变成会红的东西，并给它们点名读数。

**这一档的每一条判据读的都是点名读数**：视口身份（widgets.viewport.identitint）、移交计数
（widgets.handovers）、相位（op=phases 的名单，按名字取）、世界帧号（state.world_frame）、会话状态
（state）、以及点名要的两样（appearance() 的外观、evidence() 的证据）。**一条都不读像素**：读像素那条
属于**全量档**（tests/test_15_packaged_acceptance_extended 在打包产物上驱动一台真窗口按 `screenshot` 算子截图），
而且像素**落后一个事件循环回合** —— 交付那条算子自己先把事件抽一遍再抓（见提交 766d720
"截图先交后抓 / 第一次按快门必须拍到会话此刻那一份"），所以在快档里把像素当读数只会拿到上一拍。

三条判据（每条都带反证；反证喂给同一条判据函数，红里点名它比的是哪两样）：

1. **实时预览真的在走**：两张点名的读数在涨（点名要的外观、窗口被交了几次），而**帧号一个字不变**
   （游标 / 视口自己那一格 / 世界帧号三处都不动，而且世界就在游标那一帧上继续走）。票 04 的
   tests/test_114 已有同形的一条（它读的是视口身份与相位记账），这一条按**这一族点名的读数**锚住它，
   不去改它那一条。
2. **世界帧号与游标的关系**：实时下世界就在游标那一帧上继续走（两格相等、都不动）；导出下两格
   **可以不同**，而且如实报出（只挪游标的那条命令不碰世界 —— 这是"世界帧号那一格"在导出预览里的定义）。
3. **产物与模式无关**：**行为**上同一份脚本跑两遍（一遍开场实时、中途切回导出；一遍全程导出），
   在导出态点名到的**证据**逐位相同 —— evidence() 的编辑数据摘要 / 产物字节 / 产物 sha256，加上
   点名要的**外观**（appearance() 的 upload_batch_sha256 与 upload_frame）；**结构**上产物那条路
   （bake / 导出 / 那一个编码器）读不到模式这一格（文本判据 + 反证，见
   TheProductPathCannotReadTheModeCellTest）。

   这一条的两个半边分工写在明处：**产物那三格**在模式上不可达（产物是这份编辑数据的函数，结构那一半
   钉着那条路读不到模式这一格）；**外观那两格**靠票 05 的"切到导出 = 同步重建 + 从起始帧连续跑到你站的
   那一帧"（切完那一刻，这一份世界就是"从一开始就在导出"的那一份）。票 05 合进 main 之前，这两格在
   两臂上并不相同（本票面 §与票 05 的接缝 记过那一跑）；合并之后它们必须逐位相同 —— 这条断言就是
   那份接缝收口的地方。

## 三条重建判定（票面第 6 条）

它们住在这一族的两条既有判据里，本票复核过、一条都不缺，也没有放松：

* **帧号倒回**：tests/test_111 的 TheFrameRewoundJudgmentTest（正控 + 只关这一条的反证）；
* **世界输入水印换了**：tests/test_111 的 TheWorldInputsChangedJudgmentTest（注入缝 + 只关这一条的反证）；
* **同一帧重跑**：tests/test_111 的 TheSameFrameRerunJudgmentTest（三台臂 + 只关这一条的反证），
  以及 tests/test_103 的 TheEditTest（同一串命令的两条预览互为反证）。

三条反证走同一个声明式开关 $MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT（frame-rewound /
world-inputs-changed / same-frame-rerun），而那三条判定已经一条都不在公共结构里（票 01 的文本判据钉着）。

前置：真资产 miku.pmx + lamb-long.vmd（缺 ⇒ 红，不是 skip —— 这一族判的是产品，不是工具链）。
"""

import json
import os
import re
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from ground_truth import require_lamb, require_miku      # noqa: E402 —— 真资产的定位与红契约
from test_13_gui_shell import gui_environment, text_of   # noqa: E402 —— 窗口二进制与它需要的 Qt bin
from test_92_control_port import Port                    # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                          # noqa: E402

TMP = tmp_root.tmp_dir("t117-criteria-and-anchors")

#: 这一格的两个取值（真窗口缺省实时预览；导出那一份是可复现的那一份）。
EXPORT = "export"
REAL_TIME = "real-time"
#: 真显示那一档：常驻循环只有真窗口才有（离屏是空壳）。
DISPLAY_PLATFORM = "windows"

#: 常驻那一笔在相位读数里的**自己的名字**（产品那一侧同一组名字；判据按名字取，不按位置）。
RESIDENT_PHASE = "real_time_world_advance"

#: 站在哪一帧，以及"只挪游标"那一次挪几帧（世界帧号与游标正是这一条要分开报的两格）。
STAND_FRAME = 6
#: 那一台真窗口用的夹具：仓里那对单关节摆（4 根骨、动作只有 0 与 40 两帧，摆过去一定换一帧姿态）——
#: 这一半判的是"世界怎么往下走、读数在不在涨"，不是资产；真资产那两条臂在下面（点名要证据那一族）。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CURSOR_MOVE = 2
#: 静置一个括号的时长（节拍是 1000/30 ms，这一段里能走二十几拍）。
#   静置那一段的**拍数**（票 06：这一段原来是 IDLE_S = 0.9 秒的睡；0.9 s 在名义 30 拍/秒下就是
#   那 27 拍 —— 判据等的是产品自报的拍数到了这个数，不是"睡够 0.9 秒"）。
IDLE_BEATS = 27

#: 一个 sha256 的十六进制形态（点名要的读数都是它：摘要 / 产物 sha256）。
HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: 这一臂点名要来的那三格：证据那两格（evidence() 的 product_bytes / product_sha256）+ 编辑数据
#: 那一份摘要（**另一条**点名请求，digest(scope=edit_data)，两条臂各自求一次）。
EVIDENCE_CELLS = ("edit_digest", "product_bytes", "product_sha256")
#: 导出态那两臂必须逐位相同的**全部**格：证据三格 + 点名要的外观两格（身份与它点名的帧号）。
EXPORT_STATE_CELLS = EVIDENCE_CELLS + ("appearance_in_the_export_state", "appearance_frame_in_the_export_state")

#: 脚本那一臂印出来的那些行（判据读的就是产品自己交出来的那几格）。
ARM_MARK = "T117-ARM "
#: 那条算子的答案由它自己印出来（端口把算子的返回值交给脚本，脚本印成一行 JSON）。
NAMED_MARK = "T117-NAMED "

#: 那一份脚本（**一条**，两条臂跑的是同一份文本；只差入口上 --preview 那一个字）。它的形状是
#: "开场声明哪一份 -> 站到某一帧 -> 点名要这一份的外观 -> 切回导出 -> 在导出态点名要证据、摘要与外观"
#: （摘要那 64 位由 digest 那条请求给：证据那一格里没有它）。
#: 驱动那一半走的是**算子面**（脚本入口上那条已发布的路）：每一条会话动作点的是这条算子的名字，
#: 而它答案里那份数据就是会话状态文档（点名要的那几族读数只在点它们的那一次里在）。
#: 切预览那一次留着答案本身（不取 `['data']`），因为下面印的 'ok' 那一格问的是**这一条请求跑起来了
#: 没有** —— 那正是答案上的一格；拒绝会让它抛出来，而"抛出来"与"跑起来了"不是同一件读数。
ARM_SCRIPT = "\n".join([
    "import json",
    "import mmdm",
    "",
    "def named(name, **params):",
    "    return mmdm.invoke_operator(name, **params)['data']",
    "",
    "def line(tag, payload):",
    "    print(" + repr(ARM_MARK) + " + tag + ' ' + json.dumps(payload, sort_keys=True))",
    "",
    "named('select_bone', index=0)",
    "named('set_frame', frame=%d)" % STAND_FRAME,
    "opened = named('state')",
    "named('edit_pose', component='py', value=1.0)",
    "own = named('appearance')",
    "own_state = named('state')",
    "switch = mmdm.invoke_operator('set_preview', name='export')",
    "after = named('state')",
    "exported = named('appearance')",
    "evidence = named('evidence')",
    "digest = named('digest', scope='edit_data', frame='None', start_frame='None', preview='None')",
    "line('opened', {'preview': opened.get('preview'), 'frame': opened.get('frame'),",
    "                'world_frame': opened.get('world_frame')})",
    "line('own-copy', {'preview': own_state.get('preview'), 'appearance': own.get('upload_batch_sha256'),",
    "                  'frame': own.get('upload_frame')})",
    "line('switch', {'ok': switch.get('ok'), 'preview_before': own_state.get('preview'),",
    "                'preview_after': after.get('preview')})",
    "line('exported', {'preview': evidence.get('preview'), 'appearance': exported.get('upload_batch_sha256'),"
    "                  'frame': exported.get('upload_frame'), 'edit_digest': digest.get('digest_value'),",
    "                  'product_bytes': evidence.get('product_bytes'),",
    "                  'product_sha256': evidence.get('product_sha256')})",
])

# ---------------------------------------------------------------- 产物那条路

#: 产物那条路里**整份文件都只做产物**的那些：一个模式名 / 模式值都不许出现（不必按函数体切）。
PRODUCT_FILES = (
    "src/eval/vmd_draft.h",              # 那**一个** VMD 编码器（reproduce_motion）
    "src/eval/vmd_draft.cpp",
    "src/session/edit_seam.h",               # 点名要来的产物读数（product_evidence）
    "src/session/edit_seam.cpp",
    "src/bake/bake_operator.cpp",        # 交付那条路：算子自带世界、从起始帧跑到末帧
    "src/export/abc_file.h",             # 另一条导出（Alembic）：同一个形状
    "src/export/abc_file.cpp",
    "src/export/export_abc_operator.cpp",
    "src/export/abc_selftest_operator.cpp",
)

#: 产物那条路的**两个函数体**（它们住在还会话/世界的文件里，所以只取那一段文本）：
#: 每个 = (文件, 起点那一句, 终点那一句, 它是什么)。
PRODUCT_BODIES = (
    ("src/session/timeline_edit.cpp",
     "bool TimelineSession::write_motion_bytes(",
     "ProjectEvidence TimelineSession::project_evidence() const {",
     "把这一份会话的动作物化成算子吃的那批字节"),
    #   终点那一句取的是同一份文件里**紧随其后**的那一个函数（会话那一份拆开之后，导出那条命令后面
    #   接的是"建议的导出文件名"）：取出来的那一段文本与拆之前逐字相同。
    ("src/session/app_session_load.cpp",
     "AppOutcome AppSession::do_export_baked_vmd(",
     "std::string AppSession::suggested_export_name() const {",
     "导出那条命令：把物化出来的动作交给算子，再把产物装上盘"),
)

#: 模式这一格的**名字与取值**（含那个枚举与它持用的策略）。判据只认这些英文名字；
#: 读之前先把 // 之后切掉（注释里的说法由评审管）。
MODE_TOKENS = ("kPreviewExport", "kPreviewRealTime", "preview", "WorldStartPoint",
               "world_start", "world_policy", "starts_over")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def code_lines(text):
    """去掉 // 注释之后的那些行（判"这段文本里有没有那个词"时不判注释的措辞）。"""
    out = []
    for line in text.split("\n"):
        cut = line.find("//")
        if cut >= 0:
            line = line[:cut]
        out.append(line)
    return out


def source_pairs(rels):
    """把仓库里的源码读成 (路径, 文本) 一对一对（判据只读，不改工作树）。"""
    pairs = []
    for rel in rels:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            pairs.append((rel, handle.read()))
    return pairs


def body_between(text, rel, start_anchor, end_anchor):
    """一个函数体的文本：从 start_anchor 那一句起、到 end_anchor 那一句止（锚点不在了就点名）。"""
    start = text.find(start_anchor)
    end = text.find(end_anchor)
    if start < 0 or end <= start:
        raise AssertionError("cannot find the product-path passage %r .. %r in %s (this criterion has come"
                             " adrift from the code: the passage moved or was renamed)"
                             % (start_anchor, end_anchor, rel))
    return text[start:end]


def product_path_pairs():
    """产物那条路的源码：整份文件那些 + 那两个函数体（后者住在还会话/世界的文件里）。"""
    pairs = list(source_pairs(PRODUCT_FILES))
    for rel, start_anchor, end_anchor, _why in PRODUCT_BODIES:
        text = dict(source_pairs((rel,))).get(rel)
        if text is None:
            continue
        pairs.append((rel + " [" + start_anchor + " ... ]", body_between(text, rel, start_anchor, end_anchor)))
    return pairs


def offenders_of(lines, tokens):
    found = []
    for index, line in enumerate(lines, start=1):
        for token in tokens:
            if token in line:
                found.append((index, token, line.strip()[:120]))
    return found


def mode_read_offenders(pairs):
    """产物那条路上有哪几处读到了模式这一格（空 = 读不到 —— 这正是要钉住的结构事实）。"""
    found = []
    for rel, text in pairs:
        for index, token, excerpt in offenders_of(code_lines(text), MODE_TOKENS):
            found.append("%s:%d reads the mode cell (it names %r): %s" % (rel, index, token, excerpt))
    return found


def patch_after(pairs, victim, anchor, injected):
    """在 anchor 那一行**之后**插一行（只插一次），其余原样 —— 反证就在真实文件的文本上做。"""
    out = []
    for rel, text in pairs:
        if not rel.startswith(victim) or anchor not in text:
            out.append((rel, text))
            continue
        out.append((rel, text.replace(anchor, anchor + "\n" + injected, 1)))
    return out


# ---------------------------------------------------------------- 读数（摊平成一份，判据按名字取）

def viewport_of(widgets):
    block = widgets.get("viewport")
    return block if isinstance(block, dict) else {}


def identity_of(widgets):
    return str(viewport_of(widgets).get("identity") or "")


def viewport_frame_of(widgets):
    return viewport_of(widgets).get("frame")


def handovers_of(widgets):
    value = widgets.get("handovers")
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else -1


def phase_delta(before, after):
    """两次相位读数之差：按**名字**减，不假设顺序，也不假设只有这几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            "calls": int(now.get("calls") or 0) - int(was.get("calls") or 0),
            "ms": round(float(now.get("ms") or 0.0) - float(was.get("ms") or 0.0), 6),
        }
    return delta


def cell(delta, name):
    reading = delta.get(name)
    return reading if isinstance(reading, dict) else {"calls": 0, "ms": 0.0}


def beats_of(delta):
    """这一段里常驻那一拍走了几次（按它自己的名字读）。"""
    return int(cell(delta, RESIDENT_PHASE).get("calls") or 0)


def reading_of(state, widgets, appearance, delta):
    """一次**点名读数**：这一票点名的六样里那几样摊平成一份（判据按名字取，不按位置）。"""
    return {
        "preview": state.get("preview"),
        "frame": state.get("frame"),
        "world_frame": state.get("world_frame"),
        "viewport_frame": viewport_frame_of(widgets),
        "viewport_identity": identity_of(widgets),
        "appearance": str(appearance.get("upload_batch_sha256") or ""),
        "appearance_frame": appearance.get("upload_frame"),
        "handovers": handovers_of(widgets),
        "beats": beats_of(delta),
        "beats_ms": cell(delta, RESIDENT_PHASE).get("ms"),
    }


def describe(reading):
    return json.dumps({name: reading.get(name) for name in
                       ("preview", "frame", "world_frame", "appearance", "handovers", "beats")}, sort_keys=True)


# ---------------------------------------------------------------- 纯判据函数

def running_problems(label, before, after):
    """实时预览真的在走：两张点名的读数在涨，而帧号一个字不变。空 = 一致。

    两张点名的读数 = **点名要的外观**（要上传的那批字节，appearance()）与**移交计数**（窗口被交了几次）；
    三处帧号 = 游标 / 视口自己那一格 / 世界帧号，一处都不许动。世界帧号还必须在游标那一帧上：
    常驻那一拍是"在同一帧上再走一帧的物理量"，不是把世界拖到别处去。
    """
    problems = []
    if int(after.get("beats") or 0) <= 0:
        problems.append("%s: the resident advancement (%s) recorded not one beat (%r): the real-time preview is"
                        " not running" % (label, RESIDENT_PHASE, after.get("beats")))
    if not after.get("appearance") or after.get("appearance") == before.get("appearance"):
        problems.append("%s: the batch of bytes the viewport would upload is the same one (%s) although the world"
                        " kept running: the named appearance did not move"
                        % (label, str(before.get("appearance"))[:12] or "(none)"))
    if int(after.get("handovers") or 0) <= int(before.get("handovers") or 0):
        problems.append("%s: the hand-over count did not move (%s -> %s): the window was never handed the world"
                        " this beat produced" % (label, before.get("handovers"), after.get("handovers")))
    if after.get("frame") != before.get("frame"):
        problems.append("%s: the cursor moved (%r -> %r) while nobody operated it: the world running must not"
                        " push the cursor" % (label, before.get("frame"), after.get("frame")))
    if after.get("viewport_frame") != before.get("viewport_frame"):
        problems.append("%s: the viewport's own frame moved (%r -> %r) while nobody operated it"
                        % (label, before.get("viewport_frame"), after.get("viewport_frame")))
    if after.get("world_frame") != before.get("world_frame"):
        problems.append("%s: the world frame moved (%r -> %r): one beat is one frame's worth of physics ON the"
                        " frame the world already stands on, it does not walk the world away"
                        % (label, before.get("world_frame"), after.get("world_frame")))
    if after.get("world_frame") != after.get("frame"):
        problems.append("%s: the cursor stands on frame %r while the world stands on frame %r: in the real-time"
                        " preview the world keeps going ON the frame the cursor stands on"
                        % (label, after.get("frame"), after.get("world_frame")))
    if after.get("beats_ms") is not None and float(after.get("beats_ms") or 0.0) <= 0.0:
        problems.append("%s: %s recorded %r milliseconds over %s beat(s): the milliseconds cell does not move"
                        % (label, RESIDENT_PHASE, after.get("beats_ms"), after.get("beats")))
    return problems


def relation_problems(label, reading, wanted_frame, relation, wanted_world=None):
    """世界帧号与游标的关系：on-the-cursor = 两格相同；may-differ = 两格可以不同（如实报出）。空 = 一致。

    wanted_world = 这一格在游标动之前读到的那一帧：只挪游标那条命令不碰世界，所以它必须原样留着。
    """
    problems = []
    if reading.get("frame") != wanted_frame:
        problems.append("%s: the cursor should stand on frame %s and the state says %r"
                        % (label, wanted_frame, reading.get("frame")))
    world = reading.get("world_frame")
    if relation == "on-the-cursor":
        if world != reading.get("frame"):
            problems.append("%s: the cursor stands on frame %r while the world stands on frame %r - in the"
                            " real-time preview the world keeps going ON the frame the cursor stands on"
                            % (label, reading.get("frame"), world))
    elif relation == "may-differ":
        if world == reading.get("frame"):
            problems.append("%s: the world frame reads %r, the same number as the cursor (%r) - moving the cursor"
                            " alone must not carry the world along, and the two cells are reported separately"
                            % (label, world, reading.get("frame")))
    else:
        raise ValueError("unknown relation %r" % (relation,))
    if wanted_world is not None and world != wanted_world:
        problems.append("%s: the world frame reads %r while it stood on %r before the cursor moved: moving the"
                        " cursor does not run the world" % (label, world, wanted_world))
    return problems


def product_identity_problems(label, arm_a, arm_b):
    """两臂在导出态点名到的 evidence() 逐位相同，而两条臂确实是各开各的那一份。空 = 一致。"""
    problems = []
    if arm_a.get("preview_before") != REAL_TIME or arm_b.get("preview_before") != EXPORT:
        problems.append("%s: the two arms are not the two copies this criterion compares (before the switch they"
                        " read %r and %r)" % (label, arm_a.get("preview_before"), arm_b.get("preview_before")))
    for name, arm in (("the arm opened in the real-time preview", arm_a),
                      ("the arm opened in the export preview", arm_b)):
        if arm.get("preview_after") != EXPORT:
            problems.append("%s: %s does not read the export preview after the switch (%r): the evidence below"
                            " would not be the one named in the export state"
                            % (label, name, arm.get("preview_after")))
        if not HEX64.match(str(arm.get("edit_digest") or "")):
            problems.append("%s: %s reports no edit-data digest (%r)" % (label, name, arm.get("edit_digest")))
        if not HEX64.match(str(arm.get("product_sha256") or "")):
            problems.append("%s: %s reports no product sha256 (%r)" % (label, name, arm.get("product_sha256")))
        if int(arm.get("product_bytes") or 0) <= 0:
            problems.append("%s: %s reports %r bytes of product" % (label, name, arm.get("product_bytes")))
        if not HEX64.match(str(arm.get("appearance_in_the_export_state") or "")):
            problems.append("%s: %s reports no appearance identity in the export state (%r)"
                            % (label, name, arm.get("appearance_in_the_export_state")))
        if arm.get("appearance_frame_in_the_export_state") != STAND_FRAME:
            problems.append("%s: %s names the appearance for frame %r while the session stands on frame %s"
                            % (label, name, arm.get("appearance_frame_in_the_export_state"), STAND_FRAME))
    for cell_name in EXPORT_STATE_CELLS:
        left = arm_a.get(cell_name)
        right = arm_b.get(cell_name)
        if left != right:
            problems.append("%s: %s differs between the two arms: the arm opened in the real-time preview reads"
                            " %r while the arm opened in the export preview reads %r - what the session delivers"
                            " must not depend on which copy it was looking at"
                            % (label, cell_name, left, right))
    return problems


def two_worlds_problems(label, arm_a, arm_b):
    """控制组：两臂在同一串命令之后、还没切之前，各自那一份**外观**必须不同。空 = 一致。

    没有这一条，"证据逐位相同"可能只是"什么都没发生"：两条臂各自跑在自己的那一份世界上，而两份世界
    从第一帧起就不一样（ADR-0036 第 4 条），所以它们交出来的字节必须不同。
    """
    problems = []
    pair = (("the arm opened in the real-time preview", str(arm_a.get("appearance_in_own_copy") or "")),
            ("the arm opened in the export preview", str(arm_b.get("appearance_in_own_copy") or "")))
    for name, value in pair:
        if not HEX64.match(value):
            problems.append("%s: %s reports no appearance identity (%r)" % (label, name, value))
    if pair[0][1] and pair[0][1] == pair[1][1]:
        problems.append("%s: the two arms hand over the SAME batch of bytes (%s) after the same string of"
                        " commands while each one stands in its own copy: the two previews are not two worlds"
                        " here, so 'the evidence is the same' would not say anything"
                        % (label, pair[0][1][:12]))
    return problems


# ---------------------------------------------------------------- 那一台真窗口

class TheRealWindowInTheRealTimePreviewTest(unittest.TestCase):
    """一台**真显示**的控制端口窗口：这一族点名的读数在实时预览下真的在走，而帧号一个字不变。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t117-anchors", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   **显式声明**这一档要看的是哪一份（缺省值不参与）：装载、站到某一帧与那一条声明落在**同一条
        #   请求**里 —— 一条请求是原子的，节拍器插不进中间，所以从会话出现的第一刻起它就在这一份预览下。
        #   最后那一次点名要外观是必要的：世界要等一个**需要它的读**点名才走过去，这一条判的是"世界就站
        #   在游标那一帧上继续走"，所以先把世界走到那一帧上（那一步的读数不参与判据）。
        cls.opened_request = cls.run_script(
            "mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
            "mmdm.invoke_operator('set_preview', name=%r)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']\nmmdm.invoke_operator('appearance')['data']"
            % (PENDULUM_MODEL, PENDULUM_MOTION, REAL_TIME, STAND_FRAME))
        cls.opened = cls.opened_request.get("state") or {}

        # ---- 静置一个括号：括号里只有节拍与那几次点名读数（游标没动、世界没重建）。
        cls.before = cls.reading()
        #   票 06：这里原来睡 0.9 s（"静置一个括号"）。现在等的是一个**产品自报**的读数：从上面那份
        #   读数起，常驻那一拍真的又走了至少 IDLE_BEATS 拍（判据不掐表、也不睡；等不到由 runner 那道
        #   停滞检测收走，整块记未判定）。
        standing_since = cls.phases()
        cls.after = cls.reading()
        while beats_of(phase_delta(standing_since, cls.phases())) < IDLE_BEATS:
            cls.after = cls.reading()
        cls.idle_beats = beats_of(phase_delta(standing_since, cls.phases()))

        # ---- 导出那一半：切到导出（`set_preview` 那条算子），再把游标挪几帧 —— 世界不动，两格如实分开。
        #   这一读**只读状态**：点名的外观会把世界跑到游标那一帧上，那就把"只挪游标不碰世界"这条读数
        #   自己弄没了（跑世界的是那次点名，不是那次挪动）。
        cls.world_before_move = cls.after.get("world_frame")
        cls.to_export = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.moved = cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % (STAND_FRAME + CURSOR_MOVE))
        cls.after_move_state = cls.state()
        cls.after_move = reading_of(cls.after_move_state, {}, {}, {})

        print("[T117] the window: opened in %r, cursor %r, world frame %r"
              % (cls.opened.get("preview"), cls.opened.get("frame"), cls.opened.get("world_frame")))
        print("[T117] standing for %d resident beat(s): %s -> %s"
              % (cls.idle_beats, describe(cls.before), describe(cls.after)))
        print("[T117] the resident beat over that stretch: %s call(s) / %r ms, handovers %s -> %s, viewport"
              " identity %s -> %s" % (cls.after.get("beats"), cls.after.get("beats_ms"),
                                         cls.before.get("handovers"), cls.after.get("handovers"),
                                         str(cls.before.get("viewport_identity"))[:12],
                                         str(cls.after.get("viewport_identity"))[:12]))
        print("[T117] switched to %r (ok=%r) and moved the cursor to frame %s: %s"
              % (EXPORT, (cls.to_export.get("ok")), STAND_FRAME + CURSOR_MOVE, describe(cls.after_move)))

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
    def state(cls):
        return cls.run_script("mmdm.invoke_operator('state')['data']").get("state") or {}

    @classmethod
    def named(cls, code):
        """一条算子交回的那个对象（脚本印出来、判据读那一行 JSON）。"""
        answer = cls.run_script("import json\nprint(%r + json.dumps(%s, sort_keys=True))" % (NAMED_MARK, code))
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(NAMED_MARK):
                return json.loads(line[len(NAMED_MARK):])
        raise AssertionError("the named request printed no answer: %s" % fold(json.dumps(answer)))

    @classmethod
    def widgets(cls):
        block = cls.ask({"op": "widgets"}).get("widgets")
        return block if isinstance(block, dict) else {}

    @classmethod
    def phases(cls):
        block = cls.ask({"op": "phases"}).get("phases")
        return block if isinstance(block, dict) else {}

    @classmethod
    def appearance(cls):
        return cls.named("mmdm.invoke_operator('appearance')['data']")

    @classmethod
    def reading(cls):
        """一次点名读数的括号：相位（按名字减）+ 视口那一格 + 点名要的外观 + 会话状态。"""
        phases_before = cls.phases()
        widgets = cls.widgets()
        appearance = cls.appearance()
        state = cls.state()
        phases_after = cls.phases()
        return reading_of(state, widgets, appearance, phase_delta(phases_before, phases_after))

    # ---- 前提：这一档确实是实时预览那一份

    def test_the_premise_is_the_real_time_preview_on_a_real_window(self):
        problems = []
        if self.opened.get("preview") != REAL_TIME:
            problems.append("the window did not take the declared copy: the cell reads %r, and this whole module"
                            " judges the real-time preview" % self.opened.get("preview"))
        if self.opened.get("has_model") is not True or self.opened.get("has_motion") is not True:
            problems.append("the session carries no model/motion, so there is nothing for the world to run: %s"
                            % fold(json.dumps(self.opened, sort_keys=True)))
        if self.before.get("viewport_frame") is None:
            problems.append("the on-demand widget reading carries no viewport frame: %s"
                            % fold(json.dumps(self.before, sort_keys=True)))
        self.assertEqual(problems, [], "\n".join(problems))

    # ---- 判据 1：实时真的在走（两张点名的读数在涨，而帧号一个字不变）

    def test_the_real_time_preview_keeps_running_by_its_named_readings(self):
        problems = running_problems("the standing window in the real-time preview", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(int(self.after.get("beats") or 0), 0)

    def test_a_window_that_moves_the_cursor_turns_that_criterion_red(self):
        control = running_problems("the standing window", self.before, self.after)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        #   喂给"那两张点名的读数一个都没动"的那一份读数。
        frozen = dict(self.after)
        frozen["appearance"] = self.before.get("appearance")
        frozen["handovers"] = self.before.get("handovers")
        problems = running_problems("the standing window", self.before, frozen)
        self.assertTrue(problems, "a window whose named appearance and hand-over count both stood still while the"
                                  " resident advancement ran is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("appearance", joined)
        self.assertIn("hand-over", joined)
        #   喂给"游标被世界推走了"的那一份读数。
        pushed = dict(self.after)
        pushed["frame"] = int(self.after.get("frame") or 0) + 1
        problems = running_problems("the standing window", self.before, pushed)
        self.assertTrue(problems, "a world that pushed the cursor is still judged as fine")
        self.assertIn("cursor", "\n".join(problems))
        #   喂给"世界走开了"的那一份读数。
        away = dict(self.after)
        away["world_frame"] = int(self.after.get("world_frame") or 0) + 1
        problems = running_problems("the standing window", self.before, away)
        self.assertTrue(problems, "a world frame that walked away from the cursor's frame is still judged as fine")
        self.assertIn("world frame moved", "\n".join(problems))
        #   喂给"一拍都没走"的那一份读数。
        silent = dict(self.after)
        silent["beats"] = 0
        problems = running_problems("the standing window", self.before, silent)
        self.assertTrue(problems, "a window whose resident phase recorded nothing is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))

    # ---- 判据 2：世界帧号与游标的关系

    def test_the_world_keeps_going_on_the_frame_the_cursor_stands_on(self):
        problems = relation_problems("the standing window in the real-time preview", self.after, STAND_FRAME,
                                     "on-the-cursor", wanted_world=STAND_FRAME)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_world_that_walked_away_from_the_cursor_turns_that_criterion_red(self):
        control = relation_problems("the standing window", self.after, STAND_FRAME, "on-the-cursor",
                                    wanted_world=STAND_FRAME)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        drifted = dict(self.after)
        drifted["world_frame"] = STAND_FRAME + 3
        problems = relation_problems("the standing window", drifted, STAND_FRAME, "on-the-cursor",
                                     wanted_world=STAND_FRAME)
        self.assertTrue(problems, "a world that stands on another frame than the cursor is still judged as fine")
        self.assertIn(str(STAND_FRAME + 3), "\n".join(problems))

    def test_in_the_export_preview_the_two_cells_may_differ_and_are_reported_as_they_are(self):
        wanted_frame = STAND_FRAME + CURSOR_MOVE
        problems = relation_problems("the same window in the export preview, after moving the cursor alone",
                                     self.after_move, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(self.after_move.get("world_frame"), self.after_move.get("frame"),
                            "the two cells read the same number here, so this criterion did not judge the"
                            " 'they may differ' half at all: %s" % describe(self.after_move))

    def test_a_cursor_move_that_carried_the_world_turns_that_criterion_red(self):
        wanted_frame = STAND_FRAME + CURSOR_MOVE
        control = relation_problems("the same window in the export preview", self.after_move, wanted_frame,
                                    "may-differ", wanted_world=self.world_before_move)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        carried = dict(self.after_move)
        carried["world_frame"] = wanted_frame
        problems = relation_problems("the same window in the export preview", carried, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertTrue(problems, "a cursor move that carried the world along is still judged as fine")
        self.assertIn("carry the world along", "\n".join(problems))
        #   另一份：世界没跟着游标走，但它自己走开了（帧号被推了一格）。
        ran_away = dict(self.after_move)
        walked = int(self.world_before_move or 0) + 1
        ran_away["world_frame"] = walked
        problems = relation_problems("the same window in the export preview", ran_away, wanted_frame, "may-differ",
                                     wanted_world=self.world_before_move)
        self.assertTrue(problems, "a world that moved on its own while only the cursor was moved is judged fine")
        self.assertIn(str(walked), "\n".join(problems))


# ---------------------------------------------------------------- 两条脚本入口臂

def run_arm(preview, tag):
    """脚本入口的一条臂：同一份脚本、只差 --preview 那一个字。读数就是它自己印出来的那几行。"""
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "the-same-script.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(ARM_SCRIPT)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    argv = [environment.exe, "python", "--script", script, "--model", require_miku(),
            "--motion", require_lamb(), "--preview", preview]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    lines = {}
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        if stripped.startswith(ARM_MARK):
            head, _sep, payload = stripped[len(ARM_MARK):].partition(" ")
            lines[head] = json.loads(payload)
    arm = {"tag": tag, "preview": preview, "returncode": proc.returncode,
           "text": (proc.stdout or "") + (proc.stderr or ""), "lines": lines}
    opened = lines.get("opened") or {}
    own = lines.get("own-copy") or {}
    switch = lines.get("switch") or {}
    exported = lines.get("exported") or {}
    arm.update({"preview_before": switch.get("preview_before") or opened.get("preview"),
                "appearance_in_own_copy": own.get("appearance"),
                "preview_after": switch.get("preview_after") or exported.get("preview"),
                "appearance_in_the_export_state": exported.get("appearance"),
                "appearance_frame_in_the_export_state": exported.get("frame"),
                "edit_digest": exported.get("edit_digest"),
                "product_bytes": exported.get("product_bytes"),
                "product_sha256": exported.get("product_sha256")})
    return arm


class TheProductDoesNotDependOnTheCopyTest(unittest.TestCase):
    """同一份脚本、两条入口臂：开场实时（中途切回导出）与全程导出。"""

    @classmethod
    def setUpClass(cls):
        cls.opened_real_time = run_arm(REAL_TIME, "opened-real-time")
        cls.all_export = run_arm(EXPORT, "all-export")
        for arm in (cls.opened_real_time, cls.all_export):
            assert arm["returncode"] == 0, "the arm %s did not run: %s" % (arm["tag"], fold(arm["text"]))
        evidence_text = lambda arm: json.dumps({name: arm.get(name) for name in EVIDENCE_CELLS}, sort_keys=True)
        print("[T117] arm opened in %r: the appearance in its own copy %s, the evidence %s"
              % (cls.opened_real_time.get("preview_before"),
                 str(cls.opened_real_time.get("appearance_in_own_copy"))[:16], evidence_text(cls.opened_real_time)))
        print("[T117] arm opened in %r: the appearance in its own copy %s, the evidence %s"
              % (cls.all_export.get("preview_before"),
                 str(cls.all_export.get("appearance_in_own_copy"))[:16], evidence_text(cls.all_export)))
        print("[T117] in the export state the two arms hand over %s and %s; the evidence and the appearance the"
              " criterion compares cell by cell are %s"
              % (str(cls.opened_real_time.get("appearance_in_the_export_state"))[:16],
                 str(cls.all_export.get("appearance_in_the_export_state"))[:16],
                 json.dumps({name: cls.opened_real_time.get(name) for name in EXPORT_STATE_CELLS}, sort_keys=True)))

    def test_the_named_evidence_is_bit_for_bit_the_same_in_the_export_state(self):
        problems = product_identity_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_arms_really_are_two_worlds(self):
        problems = two_worlds_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_arm_that_wrote_other_bytes_turns_that_criterion_red(self):
        control = product_identity_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        other = dict(self.all_export)
        other["product_sha256"] = "0" * 64
        problems = product_identity_problems("the two entry arms", self.opened_real_time, other)
        self.assertTrue(problems, "two arms whose products differ are still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("product_sha256", joined)
        self.assertIn("0" * 12, joined)
        #   另一份：那一格整个缺席（空 = 没有产物），也不许当成"相同"。
        missing = dict(self.all_export)
        missing["product_bytes"] = 0
        missing["edit_digest"] = ""
        problems = product_identity_problems("the two entry arms", self.opened_real_time, missing)
        self.assertTrue(problems, "an arm that reports no evidence at all is still judged as fine")
        self.assertIn("edit_digest", "\n".join(problems))
        #   再一份：切到导出之后交出来的**外观**不同（那正是票 05 那条接缝没合上时的读数）。
        stale = dict(self.all_export)
        stale["appearance_in_the_export_state"] = self.opened_real_time.get("appearance_in_own_copy")
        problems = product_identity_problems("the two entry arms", self.opened_real_time, stale)
        self.assertTrue(problems, "two arms that hand over different bytes in the export state are still judged"
                                  " as fine")
        joined = "\n".join(problems)
        self.assertIn("appearance_in_the_export_state", joined)
        self.assertIn(str(self.opened_real_time.get("appearance_in_own_copy"))[:12], joined)
        #   还有一份：两臂其实不是两份（同一个起点），那这条比较就不是在比"两种模式"。
        same = dict(self.all_export)
        same["preview_before"] = REAL_TIME
        problems = product_identity_problems("the two entry arms", self.opened_real_time, same)
        self.assertTrue(problems, "two arms opened in the same copy are still judged as fine")
        self.assertIn(REAL_TIME, "\n".join(problems))

    def test_two_arms_that_hand_over_the_same_bytes_turn_the_control_red(self):
        control = two_worlds_problems("the two entry arms", self.opened_real_time, self.all_export)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        merged = dict(self.all_export)
        merged["appearance_in_own_copy"] = self.opened_real_time.get("appearance_in_own_copy")
        problems = two_worlds_problems("the two entry arms", self.opened_real_time, merged)
        self.assertTrue(problems, "two arms that hand over the same batch while each stands in its own copy are"
                                  " still judged as fine")
        self.assertIn(str(self.opened_real_time.get("appearance_in_own_copy"))[:12], "\n".join(problems))


# ---------------------------------------------------------------- 结构：产物那条路读不到模式这一格

class TheProductPathCannotReadTheModeCellTest(unittest.TestCase):
    """结构那条：产物那条路（bake / 导出 / 那一个编码器）的源码里读不到模式这一格。"""

    def test_the_scan_surface_is_the_product_path(self):
        pairs = product_path_pairs()
        names = [rel for rel, _text in pairs]
        for rel in PRODUCT_FILES:
            self.assertIn(rel, names, "%s is not on the product-path scan surface" % rel)
        for rel, _start_anchor, _end, why in PRODUCT_BODIES:
            self.assertTrue(any(name.startswith(rel + " [") for name in names),
                            "the product-path passage of %s (%s) is not on the scan surface" % (rel, why))
        self.assertGreaterEqual(len(pairs), len(PRODUCT_FILES) + len(PRODUCT_BODIES), names)

    def test_the_product_path_names_no_mode(self):
        offenders = mode_read_offenders(product_path_pairs())
        self.assertEqual(offenders, [],
                         "the path that writes what is delivered can read the mode cell (then 'the real-time"
                         " preview never pollutes the product' is a promise instead of an unreachable path):\n"
                         + "\n".join(offenders))

    def test_a_mode_read_in_the_product_evidence_turns_that_criterion_red(self):
        pairs = product_path_pairs()
        self.assertEqual(mode_read_offenders(pairs), [],
                         "the control group (the untouched sources) is already red: this criterion has no"
                         " discriminating power")
        patched = patch_after(pairs, "src/session/edit_seam.cpp",
                              "EditProductEvidence product_evidence(const TimelineSession &session) {",
                              "    const bool unused = (session.meta().preview == kPreviewRealTime);")
        offenders = mode_read_offenders(patched)
        self.assertTrue(any(item.startswith("src/session/edit_seam.cpp:") and "preview" in item
                            for item in offenders),
                        "reading the mode cell inside the product evidence did not go red: %r" % (offenders,))

    def test_a_mode_read_in_the_materialised_motion_turns_that_criterion_red(self):
        pairs = product_path_pairs()
        patched = patch_after(pairs, "src/session/timeline_edit.cpp",
                              "bool TimelineSession::write_motion_bytes(",
                              "    const bool unused = world_policy_.starts_over();")
        offenders = mode_read_offenders(patched)
        self.assertTrue(any("src/session/timeline_edit.cpp [" in item and "world_policy" in item for item in offenders),
                        "reading the session's world policy inside the materialised motion did not go red: %r"
                        % (offenders,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
