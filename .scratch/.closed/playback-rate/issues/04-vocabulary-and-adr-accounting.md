# 04: 词表与 ADR 收账

**What to build:** `CONTEXT.md` 四条（**节拍 / 名义节拍周期 / 日程落后 / 世界落后**，本次已落，核对措辞与行为一致）；`ADR-0036 §5` 补记一条（“落后现实时间就落后、落后的部分丢掉”按 ADR-0040 有算术后果：长括号利率带正偏 = 丢掉的时间 ÷ 时长，机器相关）；端口声明与生成的端口文档里与“33 ms 节拍”有关的措辞逐条改掉。

**Blocked by:** 01, 02

**Status:** landed（收尾：main `72fc977`；每条的验收帐见 Comments）

- [x] 四条词与代码行为一致；**不许**在代码注释里引用文档。
- [x] `ADR-0036 §5` 补记落上；措辞与 ADR-0040 不重复（一处事实一处来源）。
- [x] 全仓扫“33 ms / 节拍 / 定时器”的正文句：与新口径冲突的逐条改或登记例外，并贴扫描结果。

## Comments

- 落地：分支 `feat/pr-04-vocabulary-and-adr-accounting`（`56a51f0`，父 = main `f844a55`，fast-forward 进 main）。改动面 5 个文件、+16/−6：`CONTEXT.md`、`docs/adr/0036-*.md`、`src/gui/control_port.cpp`（一句注释）、`src/gui/timeline.cpp:8`（一句注释）、`tools/per_command_baseline.py`（三句）。
- **四条词逐条对账**（票面第 1 条）：节拍 / 名义节拍周期 / 日程落后 / 世界落后 各自对到落地处（`continue_the_world_one_beat`、`kBeatPeriodNs`+`nominal_beat_period_ms_text`、`beat_schedule_lag_ms`+`advance_beat_schedule`、不追补那一半 + `test_122` 的两条不变量）。**只改了一处措辞**：节拍从"一拍推一帧"改成"一拍推**一帧的物理量**" —— 落地的行为是世界时间走一帧而帧号/游标不动，原写法会被读成"一拍推游标一帧"；另三条一字未改。四条词全仓只有 `CONTEXT.md` 那一份（没有第二处来源），代码注释里没有一处指向文档（由既有判据 `tests/test_71_*` 管，快档里 6/6 绿）。
- **`ADR-0036 §5` 补记**（`docs/adr/0036-*.md:36-44`）：只记后果（长括号利率带正偏 = 丢掉的时间 ÷ 括号时长，随机器抖动变）+ 它落在哪几格读数上；机制、理由、实测数、被否决项仍只住 ADR-0040。`docs/adr/summary.md` 没动（避免第二处来源）。**我的裁决：补记里"正偏 = 丢掉的时间 ÷ 括号时长"那半句保留** —— 票面点名的就是这条内容（"按 ADR-0040 有算术后果：长括号利率带正偏 = 丢掉的时间 ÷ 时长，机器相关"），而且它落在**后果那一页**（"这条决定留下了什么后果"），与 0040 §4 把同一件事写成"这条决定的后果"是两个决定的各自后果，不是同一份事实的两个来源；0040 的机制/理由/被否决项在补记里一个字都没有。
- **全仓扫描（票面第 3 条）**：逐字命令 `git grep -n -E '33 ?ms|33 ?毫秒|33\.3333'`（33 条）、`git grep -n '节拍'`（124 条）、`git grep -n '定时器'`（42 条）、相位计数那一条（3 条）、`playback_timer_interval_ms`（3 条）。**改了 5 处**：`control_port.cpp`（"那六相"→"那八相"）、`timeline.cpp:8`（"那七个相位名"→"那八个相位名"）、`tools/per_command_baseline.py` 的 20 / 276 / 293（"六个相位"→"八个相位"）。其余逐条登记：`.scratch/**` 的历史陈述（票面明写不许动）、ADR 的历史陈述（**不重写历史**）、`docs/adr/0038:7` 那句与节拍无关、`test_122` 的 33 ms 是判据把门槛下取整到的**边界值**（判的是事实）、`src/**` 里 60 余处是代码标识符。**我的裁决：`per_command_baseline.py` 的 276 / 293 那两处（票面没登记）一并收下** —— 同一句族同一份文件，留着就是同一处事实的第二个说法。
- **端口声明与 `tools/control_port_prose.md` 一个字没改**：它们已经是新口径（T01/T03 的落地），这一票在该处 0 命中 ⇒ 没有"端口措辞"的欠账。
- **`mise run pack`**：绿两次、zip 逐字节相同（`71 entries, 29129168 bytes, sha256=3ae4ba1b…`）；包内 `docs/CONTROL-PORT.md` 的 `timeline` 那一行（"interval_ms ... the nominal beat period ... not how long one beat waited"）与八相那一段（含 `viewport_beat_present`）逐字核过；`[OK] docs/CONTROL-PORT.md == that exit (byte for byte + both-way set check ...)`。
- 判据：pattern 213/0（`20261012T135422Z-pattern-j8.txt`、`…135656Z…` 两次）、快档 2380/0（`20261012T135113Z-fast-j8.txt`）。
- **复核（tech lead）**：我逐行读过 `56a51f0` 的 diff（上列 5 处，无一行行为代码；`src/gui/timeline.{h,cpp}` 的实现一字未动）；全量档 + 自检档 + bench 由我在收尾那一笔在 main 上跑。
- **登记（那条一次性红，已返工）**：T04 在同一份内容上连跑 5 遍 pattern，红过 1 次（`build/test-results/20261012T134637Z-pattern-j8.txt`，`211 pass / 2 fail`），两条都来自 `test_122` 的"放行后 12 s 不涨"差分臂（`resident 492.2 / clock 490.7 ms` 的增长对 300 ms 带，而占住前 4.1 s 本机只偷 0.9 ms ⇒ 那 12 s 里窗口线程又被饿住约半秒）。**这不是产品行为变了**（T04 一行行为代码都没有；同一趟里另外 7 个模块全绿），是那条带的形状在 8 路并跑下站不住 —— 已按 `docs/agents/test-disciplines.md` §1.3 退回 **票 02 的主人**返工（分支 `feat/pr-02b-the-growth-band-survives-load`），并要求"不连发 / 从不回落 / 日程落后 <= 一格"那几半一个字都不许放宽、喂追补那版读数仍然必须红。
- 登记（同一批退回的顺手活）：`tests/test_114:71`（还引着票 01 删掉的 `playback_timer_interval_ms`）、`tests/test_114:127` 与 `tests/test_117:276`（"只有七个名字"）三处过期措辞，随票 02 那次返工一起改（我已授权）。
- 没做到的：无（该票不涉及真窗口测量）。
