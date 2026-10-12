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
