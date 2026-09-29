#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 56：第三方见证（hutao / tok）的**摘要**必须清干净 —— 只留"结论标注"与不可改的功能性引用。

背景：用户 2026-09-29「**不保留 hutao 和 tok 的任何依赖或摘要**」。依赖在票 51 / 55b 清完；
本脚本判**摘要**：仓内**任何受版本控制文件**里对那两份第三方资产的**测量与描述**
（sha256 / 字节数 / 样本数 / 统计表 / 消费清单 / EULA 正文 / "我们量过它们"的转记）必须 **0 处**。

★ 这不是"数一数还剩几个名字"，而是三条**会失败**的判据 ★

  A **未登记的幸存者**：任何受版本控制文件里出现 hutao / tok（tok 排除 token/tokens 那一族）
    的行，必须逐条对上 DECLARED_SURVIVORS 里的一条登记（原因写在登记里）。**没登记的 ⇒ 红**，
    并点名 "文件:行号: 行内容"。⇒ 这条挡住"名字悄悄长回来"，也挡住新写的一段描述。
  B **测量**：在**扫描面**上不许出现 sha256 / 字节数 / 样本数 / 统计（数量词）/ 小数测量 / 比率 /
    表格行 / 消费清单 / EULA 正文。扫描面 = (1) 每一条名字命中的行 **正负 2 行**上下文；
    (2) 每一行含「第三方 / 见证 / 历史触发点 / EULA」的行（名字清掉之后，剩下的描述只能挂在这些词上）。
    命中 ⇒ **红**，并点名 "文件:行号: 模式: 行内容"。
  C **指纹**：那两份见证的**独有指纹**（摘要值 / 字节数 / 记录数 / 帧数 / 冻结的小数）**全仓**不许出现
    （third_party/** 除外 —— 那是上游源码）。指纹清单是**人写**的常量，每一条都注了它是什么。
    ⇒ 这条挡住"把名字删了、数字换个地方留下"。

  D **文档面里的长十六进制摘要 / 外部来源的字节数**（★ 票 56b 加的第二条判据 ★）：A/B/C 的共同盲区是
    "名字清掉了、第三方语境也中性化了，可**值**还在"（实测：docs/build/qt-gui.md 里有一批只剩值的行，
    名字表与语境表都看不见）。D 不认名字、只认**形状**：
      D1 文档面里任何**看起来像摘要**的长十六进制串（>=16 位十六进制，且 a-f 与数字都出现过 ——
         纯数字的小数/大整数因此排掉）都必须在 DECLARED_DOC_CATEGORIES 里有一条**类别**登记
         （类别说清"这是谁的摘要"）。没登记 ⇒ 红，点名 文件:行。
      D2 同一面上，数字 + 「字节/bytes」的**字节数**若与"外来的源 / 上游 / 见证 / 那份…"同处一行
         （★ 判"它在讲谁"，不判数字本身 ★）⇒ 也要有类别登记，否则红。
      ★ 登记表只放**类别**与**主题词**（正则），不放数值 ★：写进值就等于把"最后一份测量"留在判据里。

  E **`tests/**`、`.scratch/**`、`src/**` 与 `assets/**` 上的"见证语境 + 测量形状"**（★ 票 56c 加的第三条
    判据；票 56d 把面扩到 `src/**`，票 56e 把**上下文词表**补上"形状词"，★ 票 56g 把面扩到 `assets/**` ★）：
    B 只扫"名字命中行正负 2 行 + 含第三方语境的每一行"，而这四个面上**名字早就清干净了**（值级复核发现 11 个
    文件里还留着样本数 / 体量 / 结构统计 / 派生摘要）。E 不认名字、只认**上下文**：在这四个面上，
    **测量形状的 token 落在锚的正负 2 行内** ⇒ 红并点名 文件:行。E 的锚有**两类**：
      ① **名字词** —— 「第三方…见证 / 已移除…见证 / 历史触发点」；
      ② ★ **形状词**（票 56e）★ —— 「非规范(插值)块 / 非法 CP932（名字段）/ 交错(记录)段 / 扁平(记录)段 /
         记录数 / 帧域 / 逐帧 oracle」这些**描述那份见证形状**的词。★ 为什么必须补 ★：票 56e 开工时
         `tests/test_23_vmd_key_order.py` 里**还剩下**的三个结构统计就是**正例的活样本** —— 那一行一个
         "第三方/见证"字都没有，用的是形状词 ⇒ 只有名字词的旧锚看不见它（票 56e 已把它清掉）。
    ★ 为什么连 `assets/**` 也要判（票 56g）★：`assets/oracle/README.md` 上留着一条**别处都判过**的转抄
    （被更正过一次的 Blender 对照的采样数与读数）—— 而它落在旧的三条面**之外** ⇒「面外」=「没人判」。
    所以面补齐；★ 判法一字不放宽 ★（还是"名字词 ∪ 形状词 ±2 行内的**值形状** token"）。
    ★ 同时**不许误伤我们自己的资产** ★：`assets/oracle/*/provenance.json`、`assets/oracle/*/oracle.jsonl`、
    `assets/fixtures/**` 里是成百上千条**我们自己**的摘要与体量，它们**没有见证语境** ⇒ 天然绿
    （在那一面上搬"一律登记"只会让 `assets/**` 一律红）；有见证语境的走**逐条类别登记**
    （见下面 DECLARED_WITNESS_CATEGORIES 里 `assets/` 的那几条）。
    ★ 为什么**不**把 D 的"一律登记"搬过来 ★：`tests/**` 里本来就钉着**我们自己资产**的几十上百条 sha
    （assets/fixtures/**、入库 oracle 的 pin），`src/**` 里更是到处是我们自己的常数与量 —— 一律登记只会
    让登记表变噪声、更容易被"换个值"骗过；这些面上的"我们自己的测量"没有第三方词在旁边 ⇒ 天然绿。
    所以 E 与 D 互补：D（docs）管形状 + 类别登记，E（tests/.scratch/src）管语境 + **极窄的类别例外**
    （除了既有 DECLARED_MEASUREMENTS 那几条功能性例外，票 56d 还给 `src/**` 加了一张**类别**登记表
    DECLARED_WITNESS_CATEGORIES：只登记"形状与词都说明这一行讲的是**我们自己**"的那几行，而且必须点到
    文件；"抽掉一条 ⇒ 自检红"是它的会失败路径）。形状那一档（我们自己的资产/样机名、格式常数与小体量
    字节数）**照旧留在代码里**（见 is_witness_ctx_exempt）—— 不然 `src/**` 上会一律红。
    ★ E 的边界（写清，别当盲区）★ 它**不**扫 docs/**（那一面归 D）与 third_party/**；
    "连名字词、形状词都不带、只留一个数"的行它抓不到（要值级复核）。
    ★ E 的**剩余盲区**（票 56e 写清）★ 有了形状词之后，"既有形状词、又没有值"的行**没有被判的东西**
    （那种行不红 —— 反证 (iv) 就钉着这一条，别把它当假红的借口）；另外**值形状的排法**只剩两种：
    数字在前、形状词紧随（"146 条非规范块"）⇒ 判；形状词在前、数字隔着一层文字（"帧域 0..518"、
    表格行 "非规范块 | 146"）⇒ **不判**（宽一档就会把 `tests/**` 与历轮票面里我们自己的表格一律判红）。
    ★ 这两种残余都由**按值复核**兜 ★：谁做、什么时候做 —— **tech lead 在每一轮"清残留"类票的开工时**
    （以及每轮收官验收前）**按值**扫一遍受版本控制的文件：拿那份见证的结构统计 / 体量 / 帧域 / 摘要
    当**指纹**（在历史 revision 上取"名字命中行附近"的数值 token，或直接对那份材料现算），逐个判"这个数是
    谁的"（我们自己的样机 / 库存资产 / 允许依赖的读数**留**，见证派生的**清**）。票 56c 与票 56e 都是这么扫的
    （56e 就是这么扫出 `tests/test_25_interleaved_tracks.py` 那两处的）。★ 指纹**不进仓库** ★：
    只活在那一轮的复核现场（纪律：不许把见证测量值写进脚本 / 登记表 / 票面）。

★ 五条互补：A 管"名字"，C 管"数字"，B 管"名字附近与第三方语境里的数字"，D 管"**中性化之后只剩值**的行"，
E 管"**中性化之后、名字清干净了、但值还挂在见证语境（名字词或形状词）旁边**的行"
（`tests/**` / `.scratch/**` / `src/**` / `assets/**`）★
五条都真红过（反证见票 56 / 56b / 56c 的实现轮回报：往一份文档里塞一条 sha256 / 一个样本数 ⇒ 红并点名那一行；
往一份**没有登记过**的文档里塞一条假的长十六进制摘要 ⇒ D 红；往一份**已登记但主题词对不上**的文档里
塞一条"某份外来资源的摘要 = <假值>"（连"见证"字样都不带）⇒ 只有 D 红 —— 那正是 A/B/C 的盲区；
往 `tests/**` 的一条"历史触发点"标注旁塞 "N 字节" / 一条长摘要 ⇒ **E** 红并点名 文件:行；
同一招塞进 `.scratch/**` 的票面 ⇒ 同样 E 红；而 `tests/**` 里**我们自己资产**的 sha（旁边没有
第三方/见证词）⇒ 必须**绿**（证明 E 不是"一律红"）；★ 票 56e ★ 往一条**形状词**注释旁塞
「<当场编的数> 条非规范插值块」⇒ 同样 E 红（结构统计那一档），而**我们自己的样机**要这样一行绿，
必须在 DECLARED_WITNESS_CATEGORIES 里有一条**类别**登记（抽掉 ⇒ 立刻红）。）

★ 本脚本自己就是判据，所以它自己必须能红 ★ 使用方式：
  <python> tools/check_purged_summaries.py                       # 判据（rc=0 绿 / 1 红）
  <python> tools/check_purged_summaries.py --table               # 逐文件命中数（证据表，后）
  <python> tools/check_purged_summaries.py --table --baseline master   # 逐文件命中数（证据表，前/后）
  <python> tools/check_purged_summaries.py --list-survivors      # 允许幸存的清单（逐条）
  <python> tools/check_purged_summaries.py --list-markers        # 结论文本里那些"历史触发点"标注（逐条）
  <python> tools/check_purged_summaries.py --list-digests        # 文档面里每一条长十六进制串（逐条，带登记状态）
  <python> tools/check_purged_summaries.py --only docs/          # 只扫一个前缀（实现轮分工自检用）
  <python> tools/check_purged_summaries.py --list-categories    # 判据 E 的**类别**登记表（逐条 + 它豁免了哪几行）
  <python> tools/check_purged_summaries.py --root <DIR>          # 判别处的树（tests/test_56b_* 的自证路：拷一份 + 注入假摘要 ⇒ 必须红）

★ 为什么扫描面要这么划（边界要写清楚，别当盲区）★
  * tok 按子串匹配但排除 token/tokens：TOK_REL / tok.vmd / saba_tok 是名字，
    token 是普通英文词（src/gui/gizmo_session.cpp 的 chain_token 之类）。
  * third_party/** 与二进制文件不扫：上游源码不是我们的说法；二进制没有"描述"。
  * B 的"第三方语境"是**保守**面：名字清干净之后，一段关于见证的描述只可能挂在
    「第三方 / 见证 / 历史触发点」这些词上（我们的样机/资产不这么叫）。它抓不到"完全中性化、
    连第三方字样都不带、却仍在转抄见证测量"的句子 —— 这条**残留风险**由 C 的指纹清单与 D1 兜。
  * ★ D 的"文档面" = 受版本控制的 docs/** 与仓库根的 *.md ★（**不含** .scratch/**：那是**轮次记录**，
    它自己就是证据表，里面的数字是记录本身；票 56b 的票面把那一面上的同类残留逐条列出来上报，
    不在本脚本里假装覆盖）。也不含生成物 assets/fixtures/{README.md,manifest.json}（见 SKIP_FILES）。
  * D1 只认"像摘要"的串：>=16 位十六进制、且 a-f 与数字都出现过；D2 判**谁**（源/上游/见证/那份…），
    不判数字本身。
  * ★ D 的已知盲区（写清楚，别当没有）★ 登记是**按类别 + 主题词**的，不是按值 —— 按值就等于把测量
    写进判据里。所以"把一条已登记行上的值换掉"抓不到；那一层由 B（见证语境）与 C（指纹清单）兜，
    剩下的由人工**值级**复核兜。

★ 会失败的路径（验收要求的反证，实测原始输出见票 56 / 56b 的实现轮回报）★
  1. 往任一文档里插一行「第三方模型见证的 sha256 = <64 位十六进制串>」⇒ B 与 D1 同时红；
  2. 往任一文档里插一行「第三方动作实测 <样本数> 样本」⇒ B 红（样本数）、C 红（指纹）；
  3. 把一条 DECLARED_SURVIVORS / DECLARED_DOC_CATEGORIES 的 reason（或 category）删掉 ⇒ 登记表自检红；
  4. 往一份**没有登记过**的文档里塞一条假的长十六进制摘要 ⇒ D1 红（点名 文件:行），删掉 ⇒ 绿；
  5. 往一份**已登记但主题词对不上**的文档里塞一条"某份外来资源的摘要 = <假值>"（连"见证"字样都不带）
     ⇒ 只有 D1 红（那正是 A/B/C 的盲区）。
  6. ★ 票 56d ★ 往 `src/**` 的一条"历史触发点"标注**旁**塞 "N 字节" / 一条长摘要 ⇒ E 红并点名 文件:行；
     而 `src/**` 里**我们自己**的常数（旁边没有任何第三方/见证词）⇒ 照样绿（E 在 src/** 上不是一律红）；
     把 DECLARED_WITNESS_CATEGORIES 里那条类别抽掉 ⇒ 它豁免的那一行立刻红（登记表是承重的）。
  7. ★ 票 56e ★ 往一条**形状词**注释旁塞「<当场编的数> 条非规范插值块」⇒ E 红（结构统计）并点名 文件:行
     （注入值当场编的；实测原始输出见票 56e 的票面）；
  8. ★ 票 56e ★ 同一招换成**我们自己的入库样机**（content-rich）的结构计数 ⇒ 也要有**类别**登记才绿；
     把那条登记抽掉 ⇒ 它豁免的那一行立刻红（样机名不是通行证，登记是承重的）；
  9. ★ 票 56e ★ 只有**形状词**、**没有值**的注释 ⇒ 必须绿（E 的剩余盲区，不许假红）。
 10. ★ 票 56g ★ 往 `assets/**` 的一份 markdown 里塞一条**见证结构统计**（形状词旁的值）⇒ E 红并点名
     文件:行；删掉 ⇒ 转绿；同一面上**我们自己资产**的摘要与体量（旁边没有任何见证语境）⇒ 照样绿
     （E 在 `assets/**` 上不是一律红）；
 11. ★ 票 56g ★ 把 `assets/` 那条**类别**登记抽掉 ⇒ 它豁免的那一行（`assets/oracle/status.json` 里
     我们自己那两份入库样机的样本数）立刻红并点名 文件:行（登记是承重的）。
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# ---- 判据 A 的登记表：**功能性**引用（不是摘要）------------------------------------------------
# 每一条都必须是"改了就会改行为"的那一类：本票边界只许动注释/文档文本，所以这些行登记保留。
# 想加一条 ⇒ 必须写 reason（脚本会红），而且要在票面上说明"为什么它不是摘要"。
DECLARED_SURVIVORS = [
    dict(
        glob=r"[.]scratch/gui-motion-editing/issues/56-purge-the-summaries[.]md",
        line=r".",
        reason="**本票的票面**：它必须写下判据的**命令行**（那条 grep 的正则就是证据表的口径）与前后计数表 —— "
               "这是**证据**，不是对那两份见证的描述。它的表里没有任何见证的测量值。",
    ),
    dict(
        glob=r"scripts/mmd_oracle_collect[.]py",
        line=r".",
        reason="\u2605 **字节被钉死（tech lead 2026-09-30 裁决：保持不动、登记为例外）** ★：本脚本是"
               "入库 provenance 里 collector_sha256 的那一份（tests/test_58_real_mmd_attribution.py 的"
               "COLLECTOR_SHA256 直接钉住它的 sha256）⇒ **改一个字就断掉「真值 ↔ 它当时的采集器」这条链**。"
               "它留下的那一行是**运行期体积警告**（诊断行为：告诉操作者这次采集会写多大），"
               "不是文档里对见证的转抄；要销掉它得另开一票重钉 provenance 的 collector_sha256。",
    ),
    dict(
        glob=r"tools/check_purged_summaries[.]py",
        line=r".",
        reason="**本轮的判据本体**：它必须**点名**它要挡的东西（挡不住的名字写在注释里也照样是「点名了要挡什么」）"
               "—— 与 tests/test_io_docs_pins.py 的 FORBIDDEN_DOC_CLAIMS 同一先例。"
               "★ 它**不带任何见证的测量值** ★：测量清单是**类别**（十六进制串 / 数字+量纲 / 比率 / "
               "4 位以上数字），不是具体值 —— 否则「最后一份见证测量」就留在仓库里了。",
    ),
    # ★ 票 56b 删掉的登记（它们已经匹配不到任何一行 ⇒ 留着就是"登记表在说谎"）★
    #   tools/saba_harness/{selftest,fidelity}.py、tools/blender_abc_check.bat 三处原来是"按真名打开
    #   仓库外那两份见证"的功能性引用；56b 把它们**换成库内样机**（assets/fixtures/**）之后，
    #   仓库里再没有这些名字，所以登记一并删掉（不是放宽判据：现在真出现就红）。
    #   tools/saba_harness/*.cpp 的两条登记在 56 那一轮就已经是死条目（那些文件当时就没有命中）。
]

# ---- 判据 B 的测量模式 -------------------------------------------------------------------------
# **强模式**：一出现就是"对见证的测量"，在**扫描面**（名字行正负 2 行 + 第三方语境行）上一律红。
STRONG_PATTERNS = [
    ("sha256/摘要", re.compile(r"\b[0-9a-fA-F]{40,64}\b|\bsha-?256\b")),
    ("字节数", re.compile(r"\d[\d,.]*\s*(?:字节|bytes\b|KiB|MiB|KB\b|MB\b)")),
    ("样本数", re.compile(r"\d[\d,]*\s*(?:样本|samples?\b)|\d+\s*帧\s*[x×]\s*\d+")),
    ("小数测量", re.compile(r"\d+[.]\d{3,}")),
    ("比率/分数", re.compile(r"\d+\s*/\s*\d+")),
    ("量纲/实验值", re.compile(r"(?:max_abs|max_rel|over)\s*[=~]\s*[（(]?\d|[±]\s*\d")),
    ("角度量纲", re.compile(r"\d+(?:[.]\d+)?\s*[°度]")),
]

# **弱模式**：只有**这一行自己**在讲那份见证（讲见证的行 / 名字命中行）时才算测量 ——
# 否则它只是恰好落在名字行正负 2 行里的**我们自己的**统计表/数量（那是别人的地盘，不许误伤）。
WEAK_PATTERNS = [
    ("统计（数量）", re.compile(r"\d[\d,]*\s*(?:顶点|面\b|刚体|关节|骨骼|支?骨|轨|条|键|帧|形态|段|行|副|根)")),
    ("长数字（4 位以上）", re.compile(r"(?<![\d-])\d{4,}(?![\d-])")),
    ("统计表行", re.compile(r"\|\s*\d[\d,.]*\s*\|")),
    ("消费清单", re.compile(r"(?:[\w/.-]+[.](?:py|cpp|h|hpp|bat|md|json)\b[^\n]*?){3,}")),
    ("EULA 正文", re.compile(r"再配布|配布条件|Prohibitions|許諾|ライセンス条項")),
]

# ★ 为什么这里**没有**一张"见证测量值"的清单 ★
# 那种清单（摘要值 / 字节数 / 记录数 …）**本身就是摘要** —— 把它写进判据脚本，等于让"最后一份见证测量"
# 留在仓库里，跟本票的指令自相矛盾。所以判据 B 用**类别**而不是**具体值**：
#   * 任何 40~64 位十六进制串（摘要值）、任何"数字 + 量纲"、任何比率/小数/角度
#     ⇒ 落在**扫描面**（名字命中行正负 2 行 + 讲见证的行）上就红；
#   * 讲见证的那一行上任何 **4 位以上的数字**都红（见证的测量值是 5~7 位数；日期里那一段用
#     前后不是数字/连字符的边界排掉）。
# ★ 已知盲区（写清楚，别当没有）★ 一句**完全中性化**、连「第三方…见证 / 历史触发点 / 政策移除」
# 字样都不带的句子里的数字抓不到 —— 要抓它就得在仓里留一张见证测量清单，那与本票指令冲突。
# 这条盲区由**人工复核 diff** 兜（实现轮的 diff 逐片看过）。

MARKER_RE = re.compile(r"历史触发点|见证已按政策移除")
# ★ "讲见证的那一行"怎么认（名字清掉之后）★：被移除的那两份见证在文本里**一律带「见证」二字**
# （中性措辞 = 「那份第三方模型见证 / 第三方动作见证 / 第三方烘焙见证」），历史标注则带「历史触发点 / 政策移除」。
# 这里**故意不把裸的「第三方」算进来**：本仓里「第三方资源 / 第三方资产 / 第三方通报」说的是**允许依赖**的
# 那几家（ADR-0005 的正面清单：nanoem / bullet / alembic / saba / Qt / TDA 的 miku），把它们算进扫描面
# 会去误伤别人的登记（AGENTS.md 的纪律条文、THIRD_PARTY_NOTICES 的 pin 表）。
WITNESS_WORD_RE = re.compile(r"第三方[^\n]{0,6}见证|已移除[^\n]{0,10}见证|历史触发点|政策移除")
CONTEXT_WORDS_RE = re.compile(r"第三方|见证|历史触发点|EULA")
CONTEXT_LINES = 2


def fragment(line, pattern, width=44):
    """把命中的那一小段连同左右窗口打出来：证据要**点名那一行**，但不许把整行 500 字都倒出来。"""
    match = pattern.search(line)
    if not match:
        return line[:2 * width]
    start = max(0, match.start() - width)
    end = min(len(line), match.end() + width)
    return ("…" if start else "") + line[start:end] + ("…" if end < len(line) else "")
SKIP_DIR_PREFIXES = ("third_party/",)
# ★ 生成物不参与行级扫描（说清理由）★ assets/fixtures/{README.md,manifest.json} 是 generate_fixtures
# 的**确定性输出**：它把一份样机的 notes 用 "; " 拼成**一行**，所以"我们的样机参数"与"历史触发点标注"
# 必然会落到同一行上 —— 行级判据在那里只会制造假红。它的**来源**（src/fixtures/fixture_specs.cpp 的
# notes 文本）在扫描面上被判；生成物与来源的一致性由 tests/test_02_fixtures.py 钉住。
SKIP_FILES = ("assets/fixtures/README.md", "assets/fixtures/manifest.json")
BINARY_SNIFF = b"\x00"
NAME_RE = re.compile(r"hutao|tok(?!en)", re.IGNORECASE)


def git(*args):
    out = subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True)
    if out.returncode != 0:
        raise SystemExit("git %s 失败：%s" % (" ".join(args), out.stderr.decode("utf-8", "replace")))
    return out.stdout


def tracked_files():
    return [p for p in git("ls-files", "-z").decode("utf-8", "replace").split("\x00") if p]


def read_text(path):
    with open(os.path.join(ROOT, path), "rb") as handle:
        raw = handle.read()
    if BINARY_SNIFF in raw[:8000]:
        return None
    return raw.decode("utf-8", "replace")


def read_at_rev(rev, path):
    out = subprocess.run(["git", "show", "%s:%s" % (rev, path)], cwd=ROOT, capture_output=True)
    if out.returncode != 0:
        return None
    raw = out.stdout
    if BINARY_SNIFF in raw[:8000]:
        return None
    return raw.decode("utf-8", "replace")


def name_hits(text):
    """返回 [(行号, 行内容)]：含 hutao / tok（tok 排除 token 族）的行。"""
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        if NAME_RE.search(line):
            hits.append((number, line))
    return hits


def files_at_rev(rev):
    listing = git("ls-tree", "-r", "--name-only", rev).decode("utf-8", "replace")
    return [p for p in listing.splitlines() if p]


def is_declared(path, line):
    return any(re.match(entry["glob"], path) and entry.get("line") and re.search(entry["line"], line)
               for entry in DECLARED_SURVIVORS)


def scan(rev=None, only=()):
    """返回 dict(报告)。rev=None ⇒ 工作树；否则某个 revision（做"前/后"对照表用）。"""
    report = dict(hits=[], undeclared=[], measurements=[], markers=[], per_file={}, why={},
                  doc_digests=[], doc_bytes=[], doc_undeclared=[], witness_ctx=[], witness_declared=[],
                  scanned=0)
    paths = files_at_rev(rev) if rev else tracked_files()
    for path in paths:
        if path.startswith(SKIP_DIR_PREFIXES) or path in SKIP_FILES:
            continue
        if only and not any(path.startswith(prefix) or prefix in path for prefix in only):
            continue
        text = read_at_rev(rev, path) if rev else read_text(path)
        if text is None:
            continue
        report["scanned"] += 1
        lines = text.splitlines()
        hits = name_hits(text)
        if hits:
            report["per_file"][path] = len(hits)
        for number, line in hits:
            report["hits"].append((path, number, line))
            if not is_declared(path, line):
                report["undeclared"].append((path, number, line))
        for number, line in enumerate(lines, 1):
            if MARKER_RE.search(line):
                report["markers"].append((path, number, line))
        # 判据 B：扫描面 = 名字命中的行正负 CONTEXT_LINES 行 + 含第三方语境的每一行
        surface = set()
        for number, _line in hits:
            for offset in range(-CONTEXT_LINES, CONTEXT_LINES + 1):
                if 1 <= number + offset <= len(lines):
                    surface.add(number + offset)
        for number, line in enumerate(lines, 1):
            if CONTEXT_WORDS_RE.search(line):
                surface.add(number)
        _ = WITNESS_WORD_RE  # 弱模式只在"这一行自己在讲见证"时生效（见下）
        reasons = {}
        for number, _line in hits:
            for offset in range(-CONTEXT_LINES, CONTEXT_LINES + 1):
                reasons.setdefault(number + offset, []).append("名字命中行正负 %d 行" % CONTEXT_LINES)
        for number in sorted(surface):
            line = lines[number - 1]
            if WITNESS_WORD_RE.search(line):
                reasons.setdefault(number, []).append("这一行自己在讲见证")
            for label, pattern in STRONG_PATTERNS:
                if pattern.search(line):
                    report["measurements"].append((path, number, label, line))
                    report["why"].setdefault((path, number), sorted(set(reasons.get(number, []))))
        for number in sorted(surface):
            line = lines[number - 1]
            if not (WITNESS_WORD_RE.search(line) or any(number == hit_number for hit_number, _ in hits)):
                continue
            for label, pattern in WEAK_PATTERNS:
                if pattern.search(line):
                    report["measurements"].append((path, number, label, line))
        # ★ 判据 E（票 56c；票 56d 把面扩到 src/**）★ tests/**、.scratch/** 与 src/** 上的
        # "见证语境 + 测量形状" —— 这三个面上名字早就清干净了（所以 A/B 看不见），但值还挂在
        # 「第三方/见证词 / 历史触发点」的旁边。E 不认名字、只认**上下文**：测量形状的 token 落在
        # 那些词的 ±2 行内 ⇒ 红。
        # ★ 这里**不搬** D 的"一律登记"：tests/** 里钉着几十上百条**我们自己资产**的 sha（旁边没有
        # 第三方/见证词）⇒ 天然绿；src/** 里到处是我们自己的常数 ⇒ 宽类别会让那一面"一律红"。★
        if is_witness_surface(path):
            ctx_lines = set()
            for number, line in enumerate(lines, 1):
                if WITNESS_ANCHOR_RE.search(line):
                    for offset in range(-CONTEXT_LINES, CONTEXT_LINES + 1):
                        if 1 <= number + offset <= len(lines):
                            ctx_lines.add(number + offset)
            for number in sorted(ctx_lines):
                line = lines[number - 1]
                label = None
                if digest_tokens(line):
                    label = "长十六进制摘要"
                else:
                    for name, pattern in WITNESS_MEASURE_PATTERNS:
                        if pattern.search(line):
                            label = name
                if not label:
                    continue
                # ★ 票 56d：先问**类别**登记表（类别 + 主题词），再走形状豁免 ★
                if is_declared_witness_category(WITNESS_LABEL_KINDS[label], path, line):
                    report["witness_declared"].append((path, number, label, line))
                    continue
                    continue
                if label == "字节数" and is_witness_ctx_exempt(line):
                    continue
                if label == "长十六进制摘要" and OUR_ASSET_RE.search(line):
                    continue
                report["witness_ctx"].append((path, number, label, line))
        # ★ 判据 D（票 56b）★ 文档面里"只剩值"的两类行：不认名字、只认形状 ——
        # D1 长十六进制摘要、D2 与"外来的源/上游/见证/那份…"同处一行的字节数。
        if is_doc_surface(path):
            for number, line in enumerate(lines, 1):
                if digest_tokens(line):
                    report["doc_digests"].append((path, number, line))
                    if not is_declared_doc_line("digest", path, line):
                        report["doc_undeclared"].append((path, number, "长十六进制摘要", line))
                if BYTE_COUNT_RE.search(line) and EXTERNAL_SUBJECT_RE.search(line):
                    report["doc_bytes"].append((path, number, line))
                    if not is_declared_doc_line("bytes", path, line):
                        report["doc_undeclared"].append((path, number, "外部来源的字节数", line))
    report["measurements"] = [entry for entry in report["measurements"]
                              if not is_declared_measurement(entry[0], entry[3])]
    report["witness_ctx"] = [entry for entry in report["witness_ctx"]
                             if not is_declared_measurement(entry[0], entry[3])]
    return report


# ---- 判据 B 的**例外**登记：这些行里的数字**不是**对那两份见证的测量 --------------------------------
# 与判据 A 的登记表同一纪律：每条都要写 reason；没有 reason ⇒ 登记表自检红。
DECLARED_MEASUREMENTS = [
    dict(
        glob=r"tools/check_purged_summaries[.]py",
        line=r".",
        reason="**判据本体**：它要写下**类别**（十六进制串 / 数字+量纲 / 比率 / 小数 / 长数字）、"
               "登记表的正则、以及每条登记的原因 —— 那些行里必然出现量纲名与已登记的功能性路径。"
               "★ 它不带任何见证的测量值（清单是类别，不是具体值）★。",
    ),
    dict(
        glob=r"[.]scratch/gui-motion-editing/issues/56-purge-the-summaries[.]md",
        line=r".",
        reason="**本票的票面**：前后计数表与窄跑/模拟的用例数就是**证据**（不是对那两份见证的测量）。",
    ),
    dict(
        glob=r"[.]scratch/gui-motion-editing/issues/56e-shape-words[.]md",
        line=r".",
        reason="**本票（56e）的票面**：它必须写下判据 E 的三条反证 —— 含**当场编的**注入值（一个结构计数、"
                "一条「我们自己的样机」的结构计数）与前后计数表 / 清单（那些计数与清单是**证据**，不是对那两份"
                "见证的测量）。★ 它的表里没有任何见证的测量值（值级残留都在别处、已清）★。",
    ),
    dict(
        glob=r"[.]scratch/gui-motion-editing/issues/56c-the-last-values[.]md",
        line=r".",
        reason="**本票（56c）的票面**：它必须写下判据 E 的三条反证 —— 含**当场编的**注入值（一个字节数、"
               "一条假摘要）与前后计数表。那是**证据**，不是对那两份见证的描述。★ 它的表里没有任何见证"
               "的测量值（值级残留都在别处、已清）★。",
    ),
    dict(
        glob=r"[.]scratch/gui-motion-editing/issues/56g-assets-surface[.]md",
        line=r".",
        reason="**本票（56g）的票面**：它必须写下判据 E 的**三条反证**（含**当场编的**注入值与前后计数）"
               "以及两条证据的**复算口径** —— 后者要**点名**入库 provenance 里那个**摘要字段**与 "
               "`sha256sum`：那是「**怎么复算**」，不是对那两份见证的描述。★ 它的表里没有任何见证的"
               "测量值（值级残留都在别处、已清）★。",
    ),
    dict(
        glob=r"scripts/mmd_oracle_collect[.]py",
        line=r"注意体积",
        reason="★ **tech lead 2026-09-30 裁决：保持不动、登记为例外** ★ 这一行是那个采集器的**运行期体积"
               "警告**（诊断行为，不是文档里对见证的转抄）；它的 sha256 是入库 provenance 的 collector_sha256"
               "（test_58 直接钉住）⇒ 改它就断链。要销掉得另开一票重钉 provenance。",
    ),
    dict(
        glob=r"AGENTS\.md",
        line=r"缓冲（采集/真值）必须被消费",
        reason="**允许依赖**的第三方资源（ADR-0005 的正面清单）与缓冲消费纪律：这里的 sha256 是"
               "**纪律名词**（\"把数字/sha256/命令摘要写下来再删\"），不是对那两份见证的测量。",
    ),
    dict(
        glob=r"THIRD_PARTY_NOTICES",
        line=r"pin|额外条款|附加条款",
        reason="本文件登记的是**允许依赖**的第三方（nanoem / bullet / alembic / saba / Qt）的 pin 与许可，"
               "以及\"怎么写这份通报\"的规则；被移除的那两份见证从来没进过依赖清单（不可入库、也不 vendor）。",
    ),
    # ★ 票 56b 删掉的两条登记（已经匹配不到任何一行）★ tools/blender_abc_check.bat 与
    # tools/saba_harness/fidelity.py 原来各有"功能性路径探测 / 基线常量"的例外；56b 把 .bat 重指向
    # 库内样机、把 fidelity.py 的第三方基线删掉之后，这两条登记没有对象了 ⇒ 删掉（不是放宽）。
    dict(
        glob=r"docs/build/vendor-refs\.md",
        line=r"第三方字节",
        reason="**允许依赖**的 vendor 参考源（saba harness 的 tarball + 两个 clone）的体积 —— "
               "与那两份被移除的见证无关（它们根本不进 vendor 参考源）。",
    ),
    dict(
        glob=r"tests/test_28_gui_screenshot\.py",
        line=r"报告里的 sha256 与字节数",
        reason="GUI 截图的 PNG 报告：sha256 / 字节数是**我们自己产物**的比对值；"
               "同一行的**不引第三方库**说的是「实现只用 stdlib」，不是那份见证。",
    ),
    dict(
        glob=r"assets/oracle/status\.json",
        line=r"t11-two-key-attribution|最大测地角",
        reason="票 58 **已入库**的真值（我们自己手工采的那一份「插值曲线归属」见证）的记账："
               "sha256 / 角度是**它的**值，不是被移除的那两份的测量。",
    ),
    dict(
        glob=r"tests/test_18_interp_curve_attribution\.py",
        line=r"最大测地角|72[.]606204",
        reason="同上（票 58 已入库的那一份见证）：这两个角度值是**入库真值**（assets/oracle/"
               "t11-two-key-attribution/**）的读数 —— 我们自己的测量。★ 票 56c 修正：这一行原来还写着"
               "被移除那份见证的读数（已按政策移除、不再匹配任何一行），登记**不许说谎** ⇒ 去掉。",
    ),
    dict(
        glob=r"src/io/pmx_file\.cpp",
        line=r"文件声明 1 字节却写 4 字节",
        reason="PMX 索引宽度的**格式事实**（1/4 字节是布局，不是对见证的测量）；它只是因为落在"
               "某条允许幸存行的正负 2 行里才被算进扫描面。",
    ),
    # ★ 票 56b 删掉的那条（tools/saba_harness/fidelity.py 的第三方基线）★ —— 基线已按 tech lead 的裁决
    # 从代码里删掉（剩下的基线输入全是**库内**样机 assets/fixtures/**），所以这一条例外不再需要。
]


def is_declared_measurement(path, line):
    return any(re.match(entry["glob"], path) and re.search(entry["line"], line)
               for entry in DECLARED_MEASUREMENTS)


# ---- 判据 D（票 56b）：文档面里的**长十六进制摘要**与**外部来源的字节数**必须有**类别**登记 -------------
# ★ 这张表只放"类别"与"主题词"（glob/line 正则）★：写进值就等于把最后一份测量留进判据里。
# verify_registry() 会红掉三件事：没有 category、kind 不认识、登记里带了长十六进制串。
DOC_SURFACE_RE = re.compile(r"^(?:docs/|[^/]+[.]md$)")
DIGEST_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z_])[0-9a-fA-F]{16,}(?![0-9A-Za-z_])")
BYTE_COUNT_RE = re.compile(r"\d[\d,]*\s*(?:字节|bytes?\b)")
EXTERNAL_SUBJECT_RE = re.compile(
    r"源文件|源字节|源里|源动作|原始文件|外来的|外来|外部|上游|第三方|见证|那份|该份")

DECLARED_DOC_CATEGORIES = [
    # --- ① 允许依赖的 vendor pin（ADR-0005 的正面清单）：与那两份被移除的见证无关 -------------------
    dict(kind="digest", glob=r"docs/adr/000[125]-[^/]*[.]md",
         line=r"sha256|commit|nanoem|bullet|tarball",
         category="允许依赖的 vendor 参考源的 pin（nanoem / bullet-2.76 tarball；ADR-0005 正面清单）",
         reason="这些 commit / sha256 是**允许依赖**的上游锚点（ADR-0005 的正面清单）；被移除的那两份见证"
                "从来没进过依赖清单（不可入库、也不 vendor），所以这一格的摘要不是它们的测量。"),
    dict(kind="digest", glob=r"docs/build/vendor-refs[.]md",
         line=r"nanoem|bullet|alembic|imath|saba",
         category="允许依赖的 vendor 参考源的 pin（nanoem / bullet / alembic / imath / saba）",
         reason="本文件整篇就是**参考源表**（每份的取回命令 + pin）；那些 hex 是上游的锚点。"),
    dict(kind="digest", glob=r"docs/agents/dsh-layout[.]md",
         line=r"nanoem|bullet|alembic|imath|saba",
         category="允许依赖的 vendor 参考源的 pin（同上；.dsh 布局表里那一列）",
         reason="同一张参考源表在 .dsh 布局文档里的投影：pin 只住 tools/verify_*_vendor.py，这里是转录。"),
    dict(kind="digest", glob=r"docs/build/qt-gui[.]md",
         line=r"aqtinstall|Qt|md5|commit",
         category="允许依赖的 Qt 安装器 / 归档 pin（ADR-0005 正面清单）",
         reason="Qt 是**允许依赖**的工具链：这两行的 hex 是 aqtinstall 的 commit 与官方归档的 sha256。"),
    # --- ② 我们自己的产品 / 会话 / 姿态摘要（我们的测量）-----------------------------------------
    dict(kind="digest", glob=r"docs/build/qt-gui[.]md",
         line=r"fingerprint|_sha256|sha256|指纹|pose|上传|控件=|无头=|变了=|可见=|摘要|graph="
              r"|edit[-_]digest|逐字节相同|J1",
         category="我们自己产品 / 会话 / 姿态 / 截图的摘要（GUI 会话与产物的实测输出；我们的测量）",
         reason="这些值是 transform_sha256 / pose_sha256 / vertex_bytes_sha256 / 截图指纹 / edit_digest 的"
                "读数 —— 生产者是我们自己的实现，输入是**库内**样机（assets/fixtures/**）与我们的产物。"
                "★ 主题词是有意的：登记**不是**整文件的通行证（换一行不带这些词的假摘要照样红）。"),
    dict(kind="digest", glob=r"docs/build/fk-ik-edit-pipeline[.]md",
         line=r"sha256|<H>",
         category="我们自己产物（导出 PMX / 派生 IK 图文本）的摘要；我们的测量",
         reason="文档在这里钉的是「我们写出来的那份产物的 sha256」（导出前后不变那条判据的锚点）。"),
    # --- ③ 字节数：判"它在讲谁"，不判数字本身 -----------------------------------------------------
    dict(kind="bytes", glob=r"CONTEXT[.]md", line=r"字节骨骼名",
         category="VMD **格式事实**（骨骼名字段是 15 字节）—— 数字是格式的，不是对某份见证的测量",
         reason="这是格式的布局常数（VMD 规范），与「某份资源量出来多少」不是一回事。"),
    dict(kind="bytes", glob=r"docs/build/qt-gui[.]md", line=r"插值块",
         category="VMD **格式事实**（每条骨键的插值块是 64 字节）",
         reason="同上：64 是格式常数。它出现的那几行在讲「盘上那份动作的块不是规范形状」，"
                "但被点亮的是这个常数，不是某份资源的体量。"),
    dict(kind="bytes", glob=r"docs/build/qt-gui[.]md", line=r"cam-authored",
         category="我们自己**入库**的资产 assets/mmd-authored/cam-authored.vmd 的体量（我们的测量）",
         reason="这份资产随 git 走（assets/mmd-authored/**），体量可以当场复核；不是仓库外资源的测量。"),
    dict(kind="bytes", glob=r"docs/build/qt-gui[.]md", line=r"那份图|派生图",
         category="我们自己会话 / 产物的图文本体量（我们的测量）",
         reason="IK 约束图的文本是**我们自己**序列化器写出来的产物（判据比的是两份字节）。"),
    dict(kind="bytes", glob=r"docs/build/fk-ik-edit-pipeline[.]md", line=r"实现写出来的那份字节",
         category="我们自己实现的产物体量（派生 IK 图文本；我们的测量）",
         reason="这一行讲的是「实现写出来的那份字节」与设计轮原型差在哪（实现比原型小，差在格式精度）。"),
    dict(kind="bytes", glob=r"docs/adr/0006-[^/]*[.]md", line=r"[.]pmm",
         category="ADR-0006 里对**外部 .pmm 样本**的体量记账（设计取舍的证据）",
         reason=".pmm 是外部格式的样本（不是依赖、也没入库）：那些数字是「永不写出 .pmm」这条决定的证据。"),
]


def is_declared_doc_line(kind, path, line):
    return any(entry["kind"] == kind and re.match(entry["glob"], path)
               and re.search(entry["line"], line)
               for entry in DECLARED_DOC_CATEGORIES)


def is_doc_surface(path):
    """文档面：受版本控制的 docs/** 与仓库根的 *.md（不含 .scratch/**，理由见文件头）。"""
    return bool(DOC_SURFACE_RE.match(path))


# ---- 判据 E（票 56c；票 56d 扩 src、票 56g 扩 assets）的作用面：tests/**、.scratch/**、src/**、assets/** ----
# ★ 这些面上**没有** D 的"一律登记" ★：`tests/**` 与 `assets/**` 里钉着几十上百条**我们自己资产**的 sha
# （assets/fixtures/**、入库 oracle 的 provenance / oracle.jsonl 的 pin），`src/**` 里到处是我们自己的
# 常数（格式宽度、采样上限、样机读数）—— 一律登记会让登记表变成噪声（也会让 `assets/**` 一律红）。E 判的是**上下文**：
# 测量形状的 token 落在「第三方/见证词 / 历史触发点」的 ±2 行内才红（裸的「政策移除」不算锚）。
# ★ 票 56d：`src/**` 那一面另配一张**类别**登记表（DECLARED_WITNESS_CATEGORIES）★ —— 它的注释块里
# "见证怎么怎么样"与"我们自己的常数"必然同处几行，所以那面加的是**极窄的类别例外**（必须点到文件、
# 必须写类别与理由、抽掉一条就红），不是"整面通行证"，也不放宽形状。
# ★ 票 56g：`assets/` 也进来 ★ —— 理由见文件头（`assets/oracle/README.md` 上那条转抄落在三条面**之外**，
#   而"面外"就是"没人判"）。判法不放宽：值形状照旧只有那四类，锚照旧只有名字词 ∪ 形状词。
#   ★ 我们的资产不进登记表也能绿 ★：`assets/fixtures/{README.md,manifest.json}` 是**生成物**（见 SKIP_FILES，
#   生成物与来源的一致性由 tests/test_02_fixtures.py 钉住）；其余 `assets/**` 的摘要 / 体量要么在
#   没有见证语境的上下文里（⇒ 不进扫描面），要么有语境而**逐条类别登记**。
WITNESS_SURFACE_RE = re.compile(r"^(?:tests/|[.]scratch/|src/|assets/)")
# ★ E 的锚 = **名字词** + **形状词** ★
#   ① 名字词：「第三方<0~6 个任意字符>见证 / 已移除<0~10 个任意字符>见证」= 中性措辞；「历史触发点」= 标准
#      历史标注（反证 (i) 那条就塞在它旁边）。故意**不含**裸的「政策移除」★ —— 那是**清值后的类别占位符**，
#      它本来就该跟「（数字按政策移除）」同处一行；把它当锚会让每一条已经合规的行都变成扫描面中心。
#      裸的「第三方资源 / 第三方库」（ADR-0005 的正面清单）**不算**锚。
#   ② ★ 形状词（票 56e）★：**描述那份见证形状**的词 —— 非规范(插值)块 / 非法 CP932（名字段）/ 交错(记录)段 /
#      扁平(记录)段 / 记录数 / 帧域 / 逐帧 oracle。
#      ★ 为什么必须加（这是野外的活样本）★ 票 23 的残留那一行是「1894 段 / 146 条非规范块 / 4 条非法 CP932 名」——
#      它**一个名字词都不带**，用的是**形状词**；旧锚（只有名字词）在它附近看不见东西 ⇒ E 漏过它。
WITNESS_NAME_ANCHOR = r"第三方[^\n]{0,6}见证|已移除[^\n]{0,10}见证|历史触发点"
WITNESS_SHAPE_ANCHOR = (r"非规范(?:插值)?块|非法[^\n]{0,4}CP932|名字段不是合法\s?CP932|"
                        r"交错(?:记录)?段|扁平(?:记录)?段|记录数|帧域|逐帧\s?oracle")
WITNESS_ANCHOR_RE = re.compile(WITNESS_NAME_ANCHOR + "|" + WITNESS_SHAPE_ANCHOR)
# ★ E 判的**形状**：**值级**的四类 —— 长十六进制摘要串 / 数字+字节(bytes) / 数字+样本(samples) /
# **数字+（中文量词）+形状词**（结构统计，票 56e）★
# 故意**不含** B 那些更宽的类别（比率、小数、角度、4 位以上数字、裸的统计数量词）：
# 那两个面上「见证引用」与「**我们自己**的实测」（判据条数、跑次数、样机统计、误差数）必然同处几行，
# 把宽类别也算进来，E 就退化成"一律红" —— 与"别把 D 的一律登记搬过来"同一个道理。
WITNESS_MEASURE_PATTERNS = [
    ("字节数", re.compile(r"\d[\d,.]*\s*(?:字节|bytes\b|KiB|MiB|KB\b|MB\b)")),
    # ★ 票 56d：`个` 是中文量词，不是放宽 ★ —— "N 个样本"与"N 样本"是同一个**值级形状**（数字+样本，
    # 声明的三类里本来就有它）；少了这个量词，`src/**` 里最自然的写法会整个漏过去。
    ("样本数", re.compile(r"\d[\d,]*\s*个?\s*(?:样本|samples?\b)")),
    # ★ 票 56e：**结构统计** = 数字 +（中文量词）+ 一个**形状词 / 结构单位**，紧挨着同处一行 ★
    #   为什么它必须进这一档：那条活样本（"146 条非规范块 / 4 条非法 CP932 名 / 239 个骨名"）是**值级 token** ——
    #   数字与形状词紧挨着；它既不是摘要、也不是字节/样本 ⇒ 旧的三类整个漏掉。
    #   量词（条 / 段 / 个 / 根 / 块）是**同一个值级形状的一部分**：票 56d 踩过一次（少一个中文量词就漏一条），
    #   所以这里把量词写进模式里，不许省。
    #   ★ 故意只认「**数字在前、形状词紧随**」这一种排法 ★：反过来（"非规范块数 -1"、"帧域 0..518" 这种
    #   形状词在前、数字隔着一层文字的行）**不算** —— 宽一档就会把 `tests/**` 里我们自己的样机断言与表格
    #   一律判红；那种排法由**按值复核**兜（见文件头的"剩余盲区"）。
    ("结构统计", re.compile(r"\d[\d,]*\s*(?:条|段|个|根|块)?\s*(?:" + WITNESS_SHAPE_ANCHOR + r")")),
]
# ★ E 的**类别**例外（★ 只看形状与词，不看值；一个见证测量值都不写进这张表 ★）★
# 这两个面上「见证引用」与下面两类数必然同处几行，而它们**不是**对见证的测量：
#   ① **我们自己的库存资产**：同行点名 assets/** 或我们自己的样机 / CLI 产物 / 允许依赖的工具
#      （single-leg-ik、chain-hang、content-rich、mmd-authored、mmd_tools…）。
#   ② **格式常数与小体量**：字节/bytes 的**小体量**（< BYTE_SMALL_MAX）。这是**类别阈值**，不是值：
#      VMD/PMX 的字段宽度与块大小是 15 / 16 / 24 / 51 / 64 / 111 / 233 这一档，我们自己的小样机与
#      日志是 10^3 档；而被移除的那两份见证的体量是 10^5~10^7 档（模型 ~10^6、动作 ~10^5、烘焙 ~10^7）。
#      ⇒ 小档一律不判，大档与摘要串照判。**MB/KiB 不适用**（那是大档的单位，必须照判）。
BYTE_SMALL_MAX = 10000
BYTE_ONLY_RE = re.compile(r"(\d[\d,.]*)\s*(?:字节|bytes\b)")
OUR_ASSET_RE = re.compile(
    r"assets/|mmd-authored|cam-authored|ikon-nocam|ikoff-nocam|ikoff-bakeshape|append-translate|"
    r"single-leg-ik|chain-hang|append-chain|content-rich|shrinkable-tail|two-key-attribution|"
    r"miku-leg-ik|sdef-skin|degenerate-clamp|mmd_tools|[.]dsh[/\\]|build[/\\]")

# ---- 判据 E 在 `src/**` 上的**类别**例外：一张只放**类别 + 主题词**的登记表（★ 票 56d ★）--------------
# ★ 为什么这里可以有一张表，而形状豁免仍然留在代码里 ★
#   形状豁免（OUR_ASSET_RE 与"小体量字节数 < 10^4"）是**类别阈值**，没有"谁"的问题，留在代码里最省事；
#   ★ 票 56e：「结构统计」这一类**没有**形状豁免 ★ —— 我们自己的样机也长着这些形状（content-rich 就有上百条
#   非规范插值块、shrinkable-tail 也有名字段不是合法 CP932 的记录），所以「这一行讲的是我们自己的样机」必须
#   **逐条登记**（见下面的 our-sample-structure-counts）；只按样机名放行会让那一档变成"改个名字就绕过去"。
#   而这一条是"这一行被点名的原因是我们自己的东西" —— 那种判定必须**逐条写明类别与理由**，而且要能被
#   verify_registry（缺字段 / kind 不认识 / 带值 / 整面通行证 ⇒ 红）与反证（抽掉一条 ⇒ 那一行立刻红）检查。
# ★ 纪律（与 D 的登记表同一条）★ 只许放**类别**与**主题词**（glob/line 正则）：写进数值就等于把
#   "最后一份测量"留在判据里；glob 必须点到**文件**，不许是"整个 src/ 面"的通行证。
# ★ 它**不**用来登记"见证语境里的读数"★ —— 那些是被清掉的对象（类别占位符），不是被登记的对象。
DECLARED_WITNESS_CATEGORIES = [
    dict(
        id="writer-sample-limits",
        kind="bytes",
        glob=r"src/export/export_abc_operator\.cpp",
        line=r"kSampleWarnVertices|kSampleLimitVertices|采样上限|顶点数上限",
        category="我们自己写出器的**采样上限**（以及按每顶点 12 字节折算出来的体量）—— 我们的常数",
        reason="那两个阈值是**我们的** OOM 政策（超过就提醒 / 超过就明确失败），折算出来的 MB/GB 与"
               "被移除的那两份见证无关；它落在见证语境的 ±2 行内，只是因为同一个注释块里还写着"
               "「真资产有多大」那一句（那一句的体积本身早已按政策类别化）。",
    ),
    # --- ④ ★ 票 56e：我们**自己**的样机的**结构统计** ★ -------------------------------------------
    # ★ 这一档**没有**形状豁免，只有登记 ★：`content-rich` / `shrinkable-tail` 故意长着与那份见证**同样的形状**
    #   （上百条非规范插值块、名字段不是合法 CP932 的记录），所以"这一行讲的是我们自己的样机"必须**逐条登记** ——
    #   按样机名放行会让这一档变成"改个名字就绕过去"（那正是票 56e 的假红反证要盯的两件事）。
    dict(
        id="our-sample-structure-counts",
        kind="structure",
        glob=r"tests/test_(?:20_project_file|32_motion_edit)[.]py",
        line=r"非规范插值块|名字段不是合法 ?CP932|交错段|骨记录|骨名|形态键",
        category="我们自己**入库样机**（content-rich / shrinkable-tail）的结构计数 —— 我们的测量",
        reason="这两份样机随仓库走（assets/fixtures/**，由 src/fixtures/fixture_specs.cpp 生成），它们的结构计数"
               "（键数 / 骨名数 / 交错段数 / 非规范插值块数 / 非法名字段数）是**我们自己**资产的事实 ——"
               "当场可复算（tests/fixture_bytes.py 与 tests/test_55_fixture_shape.py 就是那第二份实现），"
               "不是对被移除那两份见证的测量。",
    ),
    dict(
        id="lamb-standard-motion-digest",
        kind="digest",
        glob=r"[.]scratch/gui-motion-editing/issues/50-[^/]*[.]md",
        line=r"lamb|非规范插值块",
        category="票 50 的**标准动作 lamb**（另一份外部资产、不入库、与那两份被移除的见证无关）的摘要记账",
        reason="lamb-long.vmd 是票 50 引入的标准动作样板（分发条件不允许再配布 ⇒ 不进 git），它的 sha256 / 体量与"
               "结构事实由**受版本控制的** tests/test_50_lamb_witness.py 记账。这一行的主题是它 —— 它落在形状词的"
               "邻域里，只是因为同一张表在报「与规范块不同的骨键是每一条」这件形状事实。",
    ),
    dict(
        id="lamb-standard-motion-bytes",
        kind="bytes",
        glob=r"[.]scratch/gui-motion-editing/issues/50-[^/]*[.]md",
        line=r"lamb|非规范插值块|字节",
        category="票 50 的标准动作 lamb 的体量记账（同上；主题不是那两份被移除的见证）",
        reason="同一张表 / 同一条原始输出行：体量是 lamb 自己的（我们自己的读取器读出来的）。",
    ),
    dict(
        id="reader-distortion-test-inputs",
        kind="bytes",
        glob=r"[.]scratch/cli-bake-pipeline/issues/03-[^/]*[.]md",
        line=r"畸变测试|截断",
        category="我们自己读侧的**输入畸变测试**用的截断长度（测试输入，不是对某份资源的测量）",
        reason="那一行是我们自己造坏文件用的长度（前半 / 仅头 / 空 / 去尾若干）；它落进扫描面只是因为同一段"
               "在讲读侧对「非法 CP932」的拒收策略 —— 被点亮的是**测试输入**，不是某份资源的体量。",
    ),
    # --- ⑤ ★ 票 56g：`assets/**` 上**我们自己入库样机**的样本数（面扩进来之后它才第一次被点亮）★ ---------
    # ★ 它为什么会落进见证语境 ★：同一份 status.json 的上面几行（`default_oracle_note`）是那条**中性措辞的
    #   见证引用** ⇒ 这一行落在它 ±2 行内。而这一行讲的是**我们自己**刚入库的两份采集的**样本数**。
    # ★ 为什么"有语境"却仍然合法 ★：那两个数就在**同一个文件**里（collected_vertex_samples /
    #   collected_samples 的 samples 字段），随 git 走、当场可复算；assets/oracle/README.md 的记账表也逐份列着。
    dict(
        id="our-ingested-sample-counts-in-status",
        kind="samples",
        glob=r"assets/oracle/status[.]json",
        line=r"sdef-skin|append-translate",
        category="我们自己**入库**的两份采集（sdef-skin / append-translate）的样本数 —— 我们的测量",
        reason="这两份是**我们自己**在真实 MMD 里采、自己入库的真值（字节钉在同一个 status.json 的 sha256 与"
               "provenance_sha256 里，消费者是 tests/test_14_* 与 tests/test_c3_*）；样本数在同一份文件里"
               "**当场可复算**，assets/oracle/README.md 的记账表也逐份列着。它落进扫描面，只是因为上面那一行"
               "在讲「见证的样本不得入库」这条政策 —— 与那两份被移除的见证的样本数无关。",
    ),
]
# E 的形状标签 -> 登记表的 kind（登记必须说清它豁免的是**哪一类形状**）。
WITNESS_LABEL_KINDS = {"长十六进制摘要": "digest", "字节数": "bytes", "样本数": "samples",
                       "结构统计": "structure"}
# verify_registry 的探针：登记表若把 glob 写成"整面通行证"（`src/`、`.*` 之类），这条路径会被匹配到 ⇒ 红。
WITNESS_CATEGORY_PROBE = "src/__not_a_file__/nothing_here.cpp"


def is_declared_witness_category(kind, path, line):
    """E 的**类别**例外：这一行的形状 + 主题词已在登记表里说清"它讲的是我们自己"。★ 只看形状与词，不看值 ★"""
    return any(entry["kind"] == kind and re.match(entry["glob"], path) and re.search(entry["line"], line)
               for entry in DECLARED_WITNESS_CATEGORIES)


def is_witness_ctx_exempt(line):
    """E 的类别例外（理由见上）。★ 只看形状与词，不看值 ★"""
    if OUR_ASSET_RE.search(line):
        return True
    counts = [float(match.group(1).replace(",", "")) for match in BYTE_ONLY_RE.finditer(line)]
    return bool(counts) and max(counts) < BYTE_SMALL_MAX


def is_witness_surface(path):
    """判据 E 的扫描面：受版本控制的 tests/** 与 .scratch/**。"""
    return bool(WITNESS_SURFACE_RE.match(path))


def digest_tokens(line):
    """这一行里"看起来像摘要"的长十六进制串：>=16 位，且 a-f 与数字都出现过。

    两个条件一起把"纯数字的小数/大整数"（例如一行里的 0.3333333333333333）排掉 ——
    那种串不是摘要，判它只会制造假红。
    """
    out = []
    for match in DIGEST_TOKEN_RE.finditer(line):
        token = match.group(0)
        if re.search(r"[a-fA-F]", token) and re.search(r"[0-9]", token):
            out.append(token)
    return out


def verify_registry():
    """登记表自检：每一行登记都要有原因、都要能匹配（否则登记表在说谎）。"""
    problems = []
    for entry in DECLARED_SURVIVORS + DECLARED_MEASUREMENTS:
        if not entry.get("reason"):
            problems.append("登记缺 reason：%r" % (entry,))
        for key in ("glob", "line"):
            if not entry.get(key):
                problems.append("登记缺 %s：%r" % (key, entry))
        for key in ("glob", "line"):
            if entry.get(key):
                try:
                    re.compile(entry[key])
                except re.error as error:
                    problems.append("登记里的正则坏了：%r（%s）" % (entry, error))
    # ★ 判据 D 的登记表（票 56b）：**类别**是这张表唯一允许的内容，值一个都不许有 ★
    for entry in DECLARED_DOC_CATEGORIES:
        if not entry.get("category"):
            problems.append("D 登记缺 category（这张表只许放类别与主题词）：%r" % (entry,))
        if entry.get("kind") not in ("digest", "bytes"):
            problems.append("D 登记的 kind 不认识（只许 digest / bytes）：%r" % (entry,))
        if not entry.get("reason"):
            problems.append("D 登记缺 reason：%r" % (entry,))
        for key in ("glob", "line"):
            if not entry.get(key):
                problems.append("D 登记缺 %s：%r" % (key, entry))
                continue
            try:
                re.compile(entry[key])
            except re.error as error:
                problems.append("D 登记里的正则坏了：%r（%s）" % (entry, error))
        for key in ("glob", "line", "category", "reason"):
            if digest_tokens(entry.get(key) or ""):
                problems.append("D 登记里带了**值**（登记表只许放类别与主题词）：%r" % (entry,))
    # ★ 判据 E 的**类别**登记表（票 56d）：字段、kind、正则、窄度、以及"不许带值" ★
    seen_ids = set()
    for entry in DECLARED_WITNESS_CATEGORIES:
        for key in ("id", "kind", "glob", "line", "category", "reason"):
            if not entry.get(key):
                problems.append("E 登记缺 %s：%r" % (key, entry))
        if entry.get("id") in seen_ids:
            problems.append("E 登记的 id 重复：%r" % (entry.get("id"),))
        seen_ids.add(entry.get("id"))
        if entry.get("kind") not in ("digest", "bytes", "samples", "structure"):
            problems.append("E 登记的 kind 不认识（只许 digest / bytes / samples / structure）：%r" % (entry,))
        for key in ("glob", "line"):
            if entry.get(key):
                try:
                    re.compile(entry[key])
                except re.error as error:
                    problems.append("E 登记里的正则坏了：%r（%s）" % (entry, error))
        if entry.get("glob") and re.match(entry["glob"], WITNESS_CATEGORY_PROBE):
            problems.append("E 登记的 glob 太宽（整面的通行证，必须点到文件）：%r" % (entry,))
        for key in ("id", "kind", "glob", "line", "category", "reason"):
            if digest_tokens(entry.get(key) or ""):
                problems.append("E 登记里带了**值**（登记表只许放类别与主题词）：%r" % (entry,))
    return problems


def print_table(report, title):
    print("== %s ==" % title)
    for path, count in sorted(report["per_file"].items(), key=lambda item: (-item[1], item[0])):
        print("%6d  %s" % (count, path))
    print("%6d  <总计：%d 个文件>" % (sum(report["per_file"].values()), len(report["per_file"])))


def main(argv=None):
    parser = argparse.ArgumentParser(description="票 56 的摘要清零判据")
    parser.add_argument("--table", action="store_true", help="打印逐文件命中数（证据表）")
    parser.add_argument("--baseline", metavar="REV", help="同时打印某个 revision 的逐文件命中数（前/后对照）")
    parser.add_argument("--list-survivors", action="store_true", help="打印允许幸存的清单（逐条）")
    parser.add_argument("--list-markers", action="store_true", help="打印结论标注（逐条）")
    parser.add_argument("--only", action="append", default=[], help="只扫这个前缀（可重复）")
    parser.add_argument("--list-digests", action="store_true",
                        help="逐条列出文档面里的长十六进制串与外部来源字节数（带登记状态）")
    parser.add_argument("--list-categories", action="store_true",
                        help="逐条列出判据 E 的**类别**登记表（带它豁免了哪几行）")
    parser.add_argument("--root", metavar="DIR",
                        help="判别处的树（默认 = 本脚本所在的仓库根）；自证测试用它拷一份 + 注入假摘要")
    parser.add_argument("--quiet", action="store_true", help="只出判据结论，不列表")
    args = parser.parse_args(argv)

    global ROOT
    if args.root:
        ROOT = os.path.abspath(args.root)

    problems = verify_registry()
    report = scan(only=tuple(args.only))
    if args.baseline:
        print_table(scan(rev=args.baseline, only=tuple(args.only)), "命中数（前：%s）" % args.baseline)
    if args.table:
        print_table(report, "命中数（后：工作树）")
    if args.list_survivors and not args.quiet:
        print("== 允许幸存的清单（逐条：功能性引用）==")
        for path, number, line in report["hits"]:
            print("%s:%d: %s%s" % (path, number, " OK  " if is_declared(path, line) else " !! 未登记  ",
                                   line.strip()))
    if args.list_markers and not args.quiet:
        print("== 结论标注（历史触发点；逐条）==")
        for path, number, line in report["markers"]:
            print("%s:%d: %s" % (path, number, line.strip()))
    if args.list_digests and not args.quiet:
        print("== 文档面里的长十六进制摘要（逐条：登记状态）==")
        for path, number, line in report["doc_digests"]:
            status = "OK  " if is_declared_doc_line("digest", path, line) else "!! 未登记  "
            print("%s:%d: %s%s" % (path, number, status, fragment(line, DIGEST_TOKEN_RE)))
        print("== 文档面里与「外来的源/上游/见证/那份…」同处一行的字节数（逐条：登记状态）==")
        for path, number, line in report["doc_bytes"]:
            status = "OK  " if is_declared_doc_line("bytes", path, line) else "!! 未登记  "
            print("%s:%d: %s%s" % (path, number, status, fragment(line, BYTE_COUNT_RE)))

    if args.list_categories and not args.quiet:
        print("== 判据 E 的**类别**登记表（逐条 + 它豁免的行）==")
        for entry in DECLARED_WITNESS_CATEGORIES:
            print("%s  kind=%s  glob=%s  line=/%s/" % (entry["id"], entry["kind"], entry["glob"], entry["line"]))
            print("    类别：%s" % entry["category"])
        for path, number, label, line in report["witness_declared"]:
            print("    豁免 %s:%d （%s）: %s" % (path, number, label, fragment(line, WITNESS_ANCHOR_RE)))
    for problem in problems:
        print("[RED] 登记表自检：%s" % problem)
    for path, number, line in report["undeclared"]:
        print("[RED] A 未登记的幸存者 %s:%d: %s" % (path, number, line.strip()))
    for path, number, label, line in report["measurements"]:
        pattern = dict(STRONG_PATTERNS + WEAK_PATTERNS)[label]
        print("[RED] B 测量（%s / %s）%s:%d: %s"
              % (label, "、".join(report["why"].get((path, number), ["?"])), path, number,
                 fragment(line, pattern)))
    for path, number, kind, line in report["doc_undeclared"]:
        print("[RED] D 未登记的%s %s:%d: %s" % (kind, path, number, fragment(line, DIGEST_TOKEN_RE)))
    for path, number, label, line in report["witness_ctx"]:
        print("[RED] E 见证语境里的测量（%s）%s:%d: %s"
              % (label, path, number, fragment(line, dict(WITNESS_MEASURE_PATTERNS).get(label, DIGEST_TOKEN_RE))))
    total = (len(problems) + len(report["undeclared"]) + len(report["measurements"])
             + len(report["doc_undeclared"]) + len(report["witness_ctx"]))
    print("[SUMMARY] 扫描 %d 个受版本控制的文本文件 / 名字命中 %d 处 / 允许幸存 %d 处 / 测量 %d 处 / "
          "结论标注 %d 处 / D 文档面长十六进制 %d 处（未登记 %d）/ D 外部来源字节数 %d 处（未登记 %d）/ "
          "E tests+.scratch+src+assets 见证语境里的测量 %d 处（类别登记豁免 %d 处）"
          % (report["scanned"], len(report["hits"]), len(report["hits"]) - len(report["undeclared"]),
             len(report["measurements"]), len(report["markers"]),
             len(report["doc_digests"]),
             sum(1 for entry in report["doc_undeclared"] if entry[2] == "长十六进制摘要"),
             len(report["doc_bytes"]),
             sum(1 for entry in report["doc_undeclared"] if entry[2] == "外部来源的字节数"),
             len(report["witness_ctx"]), len(report["witness_declared"])))
    if total:
        print("[RED] 判据不成立：%d 处（见上）" % total)
        return 1
    print("[OK] 判据成立：无未登记的名字、无测量、文档面没有未登记的摘要 / 外部来源字节数、"
          "tests+.scratch+src+assets 面上没有挂在见证语境旁的测量（E 的类别登记表那几条豁免由 verify_registry "
          "与反证盯着）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
