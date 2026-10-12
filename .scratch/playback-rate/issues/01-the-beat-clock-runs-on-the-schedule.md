# 01: 节拍钟改走绝对日程 + 落后只丢不补

**What to build:** 实时预览的节拍从“33 ms 重复定时器”改成**绝对日程**：到点时刻按拍号算（纯函数）、每拍把“到下一拍还有多少毫秒”交给定时器、落后到一整格时把日程重锚到“现在”（欠账丢掉、绝不连发）。机制与理由见 `docs/adr/0040-the-beat-keeps-a-schedule-and-never-makes-up-lost-time.md`（本票不重述）。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 拍周期从 46.875 ms 落到名义 33.3333 ms：真窗口里一段 **≥100 s** 的“拍数 ÷ 时长”落在名义节拍周期上（孔径 ≈ ±0.08%）；贴原始读数行与逐字命令行。
- [ ] 卡顿（用一条占住窗口线程的脚本，见 `run_script`）之后：**一拍都不补**、放行后没有任何一格超过 40 拍/秒、**世界落后 = 占住时长本身**且此后 12 s 不涨不被吃掉（占住 3 s / 6 s 两档都量）。
- [ ] “拍号 → 到点时刻”是**纯函数**（判据第一段要能在没有窗口的情况下打到它）。
- [ ] `interval_ms` 那一格改成报**名义节拍周期**（33.3333）；钟自己的三个数（名义节拍周期 / 日程落后 / 已走拍数）能在读数里点到名。
- [ ] 既有那条钉 `interval_ms == "33"` 的判据按新含义改写（它今天钉的是一个常量，不是行为）。
- [ ] 注释按仓里的口径（默认不写；只在“看不出为什么必须这样写”处写少量能自证的）。
- [ ] 回报贴：改动前后的拍周期读数、卡顿两档的原始输出、`test_15` / `test_114` 的原始 [CASE]/[RUN] 行。

## 备注

落地形状已经是量过的原型（“拍号算到点时刻 + 每拍重设 + 落后重锚到 now”）：那个补丁在当前 main 上锚点全命中（`timeline_panel.cpp` +60 / `.h` +9）—— 可以直接拿它当起点，但**判据与读数那一半要按本票重写**。


## 收尾后重量（§0.1）：真资产的每拍工作与每拍进程 CPU

前提：main `cdf67be`；被测二进制 `build/mmdm_gui.exe` sha1 `e728f04fea6cd231f42c6d0bce1ecf1378db9163`（构建时刻晚于 `src/` 下每一份输入）；真资产 miku.pmx + lamb-long.vmd；3 x 6 s 括号；机器干净（守卫 12 连清，等了 55 s；三条括号的 machine_before/after 都只有本次那台 `mmdm_gui` 与量尺自己的两个 `python`）。原始读数：`.dsh/wt/clock-harness/miku/miku-work.jsonl`（这一次那 3 条 bracket）、`log-miku.txt`、`machine-miku.log`、`quiet.log`。

| 读数 | `3068221` 上那一档（旧） | 收尾后的 main（本条） | 变化 |
|---|---|---|---|
| 每拍工作（resident + assembly） | 3.751 / 4.251 / 4.208 ms（中位 4.21） | **4.336 / 4.447 / 4.410 ms**（中位 4.41） | +0.20 ms |
| 每拍进程 CPU（进程外 GetProcessTimes 差 ÷ 拍数） | 7.568 / 7.267 / 6.714 ms（中位 7.27） | **8.654 / 8.413 / 6.731 ms**（中位 8.41） | +1.14 ms |
| 拍周期 | 46.877 / 46.513 / 46.882 ms | **46.155 / 46.156 / 46.156 ms** | −0.72 ms |

分解（本条）：`real_time_world_advance` 1.397 / 1.394 / 1.394 ms/拍 + `viewport_assembly` 2.940 / 3.053 / 3.016 ms/拍；摘要那三相（`edit_digest` / `motion_encode` / `evaluation_replay`）calls 仍是 0。

⇒ **无名那一段（每拍进程 CPU − 每拍工作）从 ≈3.0 ms 涨到 ≈4.0 ms**（旧那一格是 7.27 − 4.21 = 3.06，本条是 8.41 − 4.41 = 4.00），工作仍只占名义周期 33.3333 ms 的 13%。票 01 的读数与验收以**本条**为准；票 03 那一格按本条改口径（它那一票自己再重量一次）。

本档没有归因的：①46.155 ms/拍与旧档 46.88 ms/拍 差 0.72 ms（6 s 孔径 ±0.7%，两条都只说明"大致在 46 那一档"）；②它仍然不是 33.3333 ms —— 粗栅格那一半没有被这一档量到（本档没有换 PreciseTimer / 绝对日程）。

读数里 `exe_sha1` 那一格前面多一个 `\`：那是 `sha1sum` 收到**含反斜杠的绝对路径**时对整行做的转义，不是 sha 的一部分；真值是 `e728f04f…f1378db9163`（另跑一次 `sha1sum build/mmdm_gui.exe` 从主检出根核过）。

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
