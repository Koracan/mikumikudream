# 01: 节拍钟改走绝对日程 + 落后只丢不补

**What to build:** 实时预览的节拍从“33 ms 重复定时器”改成**绝对日程**：到点时刻按拍号算（纯函数）、每拍把“到下一拍还有多少毫秒”交给定时器、落后到一整格时把日程重锚到“现在”（欠账丢掉、绝不连发）。机制与理由见 `docs/adr/0040-the-beat-keeps-a-schedule-and-never-makes-up-lost-time.md`（本票不重述）。

**Blocked by:** None (can start immediately)

**Status:** landed（收尾：main `72fc977`；每条的验收帐见 Comments）

- [x] 拍周期从 46.875 ms 落到名义 33.3333 ms：真窗口里一段 **≥100 s** 的“拍数 ÷ 时长”落在名义节拍周期上（孔径 ≈ ±0.08%）；贴原始读数行与逐字命令行。
- [x] 卡顿（用一条占住窗口线程的脚本，见 `run_script`）之后：**一拍都不补**、放行后没有任何一格超过 40 拍/秒、**世界落后 = 占住时长本身**且此后 12 s 不涨不被吃掉（占住 3 s / 6 s 两档都量）。
- [x] “拍号 → 到点时刻”是**纯函数**（判据第一段要能在没有窗口的情况下打到它）。
- [x] `interval_ms` 那一格改成报**名义节拍周期**（33.3333）；钟自己的三个数（名义节拍周期 / 日程落后 / 已走拍数）能在读数里点到名。
- [x] 既有那条钉 `interval_ms == "33"` 的判据按新含义改写（它今天钉的是一个常量，不是行为）。
- [x] 注释按仓里的口径（默认不写；只在“看不出为什么必须这样写”处写少量能自证的）。
- [x] 回报贴：改动前后的拍周期读数、卡顿两档的原始输出、`test_15` / `test_114` 的原始 [CASE]/[RUN] 行。

## 备注

落地形状已经是量过的原型（“拍号算到点时刻 + 每拍重设 + 落后重锚到 now”）：那个补丁在当前 main 上锚点全命中（`timeline_panel.cpp` +60 / `.h` +9）—— 可以直接拿它当起点，但**判据与读数那一半要按本票重写**。


## 收尾后重量（§0.1）：真资产的每拍工作与每拍进程 CPU

前提：main `59f04e8`；被测二进制 `build/mmdm_gui.exe` sha1 `e728f04fea6cd231f42c6d0bce1ecf1378db9163`（三跑跑的是同一个 exe —— 我在三跑之间提交的那一笔只动 `.scratch/`）；真资产 miku.pmx + lamb-long.vmd；**同一条命令连跑三遍、每遍 3 x 6 s 括号**（共九条，18:08→18:18）；机器干净（九条括号的 machine_before/after 都只有本次那台 `mmdm_gui` 与量尺自己的两个 `python`；守卫 12 连清，等了 55 s）。逐字命令、原始读数与三跑全文：`.dsh/wt/clock-harness/miku/`（`log-miku.txt` 42–149 行、`miku-work.jsonl` 5–16 行、`machine-miku.log`、`quiet.log`、`stray-check.log`、`SUMMARY-59f04e8.md`）。

| 跑 | #1 工作 | #1 CPU | #2 工作 | #2 CPU | #3 工作 | #3 CPU |
|---|---|---|---|---|---|---|
| 旧（`3068221`） | 3.751 | 7.568 | 4.251 | 7.267 | 4.208 | 6.714 |
| run1 | 4.336 | 8.654 | 4.447 | 8.413 | 4.410 | 6.731 |
| run2 | 4.177 | 7.389 | 4.196 | 7.267 | 4.150 | 7.452 |
| run3 | 4.141 | 7.080 | 4.024 | 6.350 | 3.935 | 6.029 |

工作 = resident + assembly；CPU = 进程外 `GetProcessTimes` 差 ÷ 拍数；单位 ms。四相（`edit_digest` / `motion_encode` / `evaluation_replay` / `outline_and_live_range`）九条全是 calls=0，七相全文在 `log-miku.txt`。

均值：旧 4.070 / 7.183；run1 4.398 / 7.933（+8.1% / +10.4%）；run2 4.174 / 7.369（+2.6% / +2.6%）；run3 4.033 / 6.487（−0.9% / −9.7%）；**九条池化 4.202 / 7.263（+3.2% / +1.1%）**。

⇒ **结论：与 `3068221` 那一档同档，分不出涨落。** 单条从 −12.6% 到 +15.8%，而同一台机器 8 分钟内三跑的均值自己就摆了 ±10%（run1 > run2 > run3，每跑内部又都是第一条最高 —— 旧那一跑同样第一条最高）⇒ 拿单跑当结论是错的：本票早先那一版（`fa5140c`）只贴了 run1 里最高的两条 4.41 / 8.41 并当成"涨了"，本条按三跑改掉。⇒ **票 03 的"约 3 ms 无名"照旧成立**：无名 = CPU − 工作，旧 3.06、run1 3.54 / run2 3.20 / run3 2.45、九条池化 **3.06 ms**。工作仍只占名义周期 33.3333 ms 的 13%（余 29 ms）。

拍周期：旧 46.51~46.88 ms、本条 46.16~47.25 ms（6 s 孔径 ±0.7%）—— 两条都在"46 那一档"，**粗栅格那一半本档没有量到**（本档没有换 PreciseTimer / 绝对日程；那是票 01 要落的东西）。

本档没有归因的：①三跑均值单调下降、每跑第一条最高（九条括号的机器格与每 3 s 看门人都没看到别的进程，"第一跑冷缓存"只是候选、没有证据）；②拍周期那 1 ms 级的摆动。

器械的毛病（不影响数）：`miku_work.py` 把**绝对路径**交给 `sha1sum`，MSYS 于是给整行加一个前导反斜杠 ⇒ 读数里 `exe_sha1` 那一格多一个 `\`（40 位十六进制逐字相同；旧 `3068221` 那一份记录里也有同一个毛病）。已改成把**正斜杠**的相对路径交给它（`os.path.relpath(...).replace(os.sep, "/")` + `cwd=ROOT`）—— 只换成相对路径不够：`relpath` 在 Windows 上给的是反斜杠，一样被转义；自证：同一条表达式跑出来是 `e728f04f…`。

## 复现命令与孔径（持久那一份：原来只有 `.dsh/tmp/` 里的报告记着，而 `mise run clean` 会清它）

器械与脚本现在住 `.dsh/wt/clock-harness/`（在 `mise run clean` 的白名单里，不会被清；在主检出根跑，脚本自己按 AGENTS.md 找仓库根）：

| 路径 | 是什么 |
|---|---|
| `clock-harness/measure.py` | 长括号：一段时长里度过的拍数 ÷ 墙钟（控制端口 `op=phases` 的 `real_time_world_advance.calls` 差） |
| `clock-harness/blocked_bracket.py` / `ratchet_bracket.py` | 卡顿括号（`run_script` 里的 `time.sleep(N)` 占住窗口线程，与一次长导出命令是同一件事）与棘轮（6 s → 卡 → 6 s → 卡 → 6 s） |
| `clock-harness/frames.py` / `qt_timer_probe.*` / `parse_probe.py` | 300 帧紧循环探针；裸 Qt 事件循环微基准（把"定时器服务那一层"的钱与工作量分开） |
| `clock-harness/wait_quiet_strict.py` / `watch_machine.py` | 括号前的 12 连清守卫（名单含 `python.exe` 与 `cl/link/cmake/ninja/msbuild/mise`）与括号中每 3 s 一个看门人 |
| `clock-harness/miku/miku_work.py` | 真资产（miku + lamb-long）上每拍工作（分相）与每拍进程 CPU（进程外 `GetProcessTimes` 差 ÷ 拍数） |
| `clock-harness/prototype/patch_clock.py` | **原型**（V1~V9 每一档的落法；`show` 报当前源码是哪一档）。只读参考：它的 ROOT 是主检出，别在这里跑它 |
| `clock-harness/results-v8/` / `results-miku/` | 旧 main（`50f6213` / `3068221`）上量到的那几份原始读数 |

逐字命令（工作树根）：

```bash
python .dsh/wt/clock-harness/wait_quiet_strict.py 2400 12            # 括号前：12 连清
python .dsh/wt/clock-harness/watch_machine.py <log> --interval 3 &   # 括号中：每 3 s 一格机器状态
CLOCK_SPANS=6,6,6,100 python .dsh/wt/clock-harness/measure.py <tag> light --no-poll
python .dsh/wt/clock-harness/blocked_bracket.py <tag> 3000 12        # 占住 3 s（6 s 同形）
python .dsh/wt/clock-harness/miku/miku_work.py "$PWD"                # 真资产：3 x 6 s 括号
```

**孔径**（取件流水 50 ms 一格）：6 s ≈ ±0.7%、100 s ≈ ±0.08%、600 s ≈ ±80 ppm ⇒ 判 0.1% 只有 ≥100 s 够用，6 s 那几条只能说明"大致在名义附近"。计时与真窗口类测量要**独占机器**：别的 agent 的编译或窗口会把读数抬高（曾经等 910 s 才等到干净），撞上就作废、留证据重跑。

**两条别重走的更正**：`play:<n>` 是 `timeline_->tick()` 的紧循环、不经过节拍器 ⇒ 它量的是每帧工作量，**不是钟**；"每拍重设定时器 0.4~1.0 ms"与请求间隔、工作量都无关，那是**执行器**的钱不是浪费（"只在间隔变了才重设"那一档更差）。

## Comments

- 落地：分支 `feat/pr-01-the-beat-clock-runs-on-the-schedule`（`bd37f2b` → rebase 到 main 后 `7897b75`，fast-forward 进 main）。改动面 10 个文件、+266/−18。
- 机制（只动实时预览那条路）：ADR-0040 的决定 1~3 落在 `src/gui/timeline.{h,cpp}` 的四个纯函数（`beat_due_ns` / `beat_interval_ms` / `beat_schedule_lag_ms` / `nominal_beat_period_ms_text`）与 `timeline_panel` 的 `arm_beat_clock` / `advance_beat_schedule`；`Qt::PreciseTimer` 拿掉 15.625 ms 栅格（原型 V5/V6/V8 那一族本来就带它）；日程在**这一拍干完活之后**推进（`tick(); advance_beat_schedule();`）—— 探针那种手动连调 `tick()` 不推日程，`test_114` 的"同一个 tick 里推帧与常驻互斥"形状判据一字未动。算式只有 `timeline.cpp` 那一份（全仓 grep 无第二处）。
- 三个数（同名同义、两条缝）：面板那一行 `interval_ms=33.3333 beat_count=… schedule_lag_ms=…`（`interval_ms` 改成报**名义节拍周期**）；`op=widgets` 的 `timeline` 那一块同样三格；端口声明表的 `timeline` 那一格与 `test_92` 的字段表跟着改。活窗口那三格真的在动（T01 的读数：`beat_count` 38→70→102→134、`schedule_lag_ms` 恒 0~1）。
- 纯函数缝：`mmdm_gui.exe timeline_probe`（offscreen、无真窗口）印出钟自己那份日程。复核逐字：`[BEAT] nominal_period_ns=33333333 interval_ms=33.3333 ordinals=0..30 anchor_ns=0` / `due_ns=0,33333333,…,999999990`（30 个间隔之和 = 30 x 33333333）。
- 判据：既有那条钉 `interval_ms == "33"` 的判据按新含义重写（期望值来自 1000/30 的**定义**）+ 自带反证臂（喂 `"33"` ⇒ 红并点名 `'33'` 与 `'33.3333'`）；纯函数算术判据今天买到的是"那条判据打得进去"（`beat_schedule_problems`），红路径（喂"逐拍累加"那版的值）按票面纪律留给票 02。
- 读数（T01 自己量，逐字命令与原始行在它的回报里）：≥100 s = 3023 拍 / 100.792 s = **33.341846 ms（+255 ppm = +0.026%）**；卡顿 3 s / 6 s：最大桶 40 拍/秒、最大槽跳变 4 拍、落后 3003.8 / 5983.4 ms（= 占住时长本身），此后 12 s 不涨不被吃掉。
- **复核（tech lead，在合并后的 main 上重量一遍）**：`7897b75`，exe sha1 `203a43aef4e7da5f25211bb6fcd07ff6e0da7681`；12 连清（55 s）、括号中机器状态干净（0 台别的 mmdm 窗口）；**≥100 s = 3029 拍 / 101.000 s = 33.344359 ms（+330.8 ppm = +0.033%）**，孔径 ±0.08%（±800 ppm）；6 s 三档 33.372 / 33.371 / 33.213 ms（+1167 / +1130 / −3611 ppm，孔径 ±0.7%）；卡顿 3 s：落后 3049.7 ms、最大桶 36 拍/秒、最大槽跳变 4 拍、`caught_up_after_s = null`；卡顿 6 s：落后 6016.8 ms（窗口自报占住 6029 ms）、最大桶 36 拍/秒、12 s 末仍是 6016.8 ms。原始读数 `.dsh/wt/clock-harness/verify-main.log`。
- 全量档（合并后的 main，`MMDM_TEST_LOAD=idle`）：`[RUN] tier=full jobs=8 elapsed=713.0s cases=2766 pass=2766 fail=0 error=0 skip=0`（`build/test-results/20261012T105617Z-full-j8.txt`）。
- 两处偏差的裁决：①**重锚形状**（T01 落成"锚 = 现在 − 已走拍数 x 一格"、拍号单调，而不是原型逐字的 `anchor=now; ordinal=0; due=now`）—— **接受**：同一条机制下它满足 ADR-0040 决定 3（重锚到"现在"，不是"现在 + 一格"）与本票的验收（一拍都不补 + 世界落后 = 占住时长本身），而且"已走拍数"因此是单调读数（原型那个 `ordinal = 0` 会与这一格冲突）。②6 s 档 +0.9~1.8 kppm：落在 ±0.7% 孔径内；ADR-0040 §4 本来就写明长括号利率带正偏（机器相关）。
- 登记（不在本票射程，别顺手改）：`tests/test_114_the_world_keeps_running.py` 第 71 行那句行注释还引着本票删掉的 `playback_timer_interval_ms`（只是注释，那条判据自己绿）；`src/gui/main.cpp:165` 一处 `%d` 配 `qsizetype` 的编译警告来自 `dd4db8a`，与本票无关。
- 没做到的：无（三条真窗口读数都拿到干净读数；纯函数算术判据的红路径按票面留给票 02）。
