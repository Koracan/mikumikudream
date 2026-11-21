# 38: set_frame 的 20 µs 里，哪些是门，哪些是这一帧本来就要做的活

**What to build:** 把 `set_frame` 的耗时拆成「门的开销」与「这一帧本来就要算的东西」，并让 bench 只对**门**打 20 µs 的警告。

**Evidence（我在 `miku.pmx` + `lamb-long.vmd` 上量的，CLI，产品自己的 python 入口）**：

```
preview export     set_frame 0..29（每次都换帧）   1176.9 us/call
preview export     同一帧 30 次                    136.2 us/call
preview real-time  set_frame 0..29                 1131.9 us/call
preview real-time  同一帧 30 次                    105.5 us/call
physics off        同一帧 30 次                     10.3 us/call
physics on         同一帧 30 次                     82.7 us/call
```

读法：**门本身约 10 µs**（物理关、同一帧）；物理开启后同样的调用变成 83–136 µs；**换帧**再加约 1.1 ms。也就是说 bench 里那条 132 µs 的 `[WARN]` 里，绝大部分不是门，是这一帧的物理与求值。

**Blocked by:** 34

**Status:** done（读数在下面）

## 要回答的问题

1. 换帧那 1.1 ms 花在哪：物理从上一帧走到这一帧？IK / collapse？还是 View 的 identity？**先 profile，不许猜**（这一轮我已经因为猜错过两次）。
2. 同一帧的 83 µs 里，物理占多少、求值占多少。
3. 帧真的跳很远（例如 0 → 300）时，代价是按**跳过的帧数**长，还是常数？这决定了「拖动播放头」能不能做。

## 判据

- [x] 一张拆解表：门 / 物理 / 求值 / identity，各自的 µs，逐项可复现（一条命令）。
- [x] bench 的 20 µs 警告**只对门**响：把 `set_frame` 那条改成「物理关、同一帧」的量法，并在票面写明为什么这样改判（门是产品开销，物理是这一帧的活）。
- [x] 「换帧」与「拖动播放头」各自的代价单独一条读数，带一个**明说的预算**（例如播放 30 fps 时每帧 33.3 ms 里允许多少），而不是硬套 20 µs。
- [x] 如果发现一处**可以直接修**的开销（例如 identity 每帧重算、或物理被多算一次），修它在**另一张票**里；这一票只量、只改 bench 的判法、只报。

## 不许碰

physics 的语义与结果（不许为了让数字好看而改物理）、`set_frame` 的拒绝语义（越界必须拒绝）、算子表、bench 的 runner 与 registry。

## 读数

一条命令复现整张表（产品自己的 python 入口，真资产 miku.pmx + lamb-long.vmd，帧 10，7 轮 × 21 次，轮中位数再取中位数）：

    python benchmarks/run_bench.py --_item frame_cost:frame_cost

下面这一跑是整跑里的一条（`build/bench-results/20261119T175640Z-bench`，frame_cost：status=measured、
invalid=-、elapsed 8.1s、72 格读数）。拆解表（一帧向前走，physics on，2 substeps）：

| 行 | real-time | export | 读到的是什么 |
| --- | --- | --- | --- |
| 门 | 11.5 µs | 11.5 µs | 调用总时长减世界读数时长（physics off、同一帧） |
| View 的 identity | 8.1 µs | 8.1 µs | 换帧那次 View 写入（写两遍 View，每遍三个 identity） |
| 世界的 identity | 90.5 µs | 128.0 µs | physics on、同一帧命中的世界读数 |
| 求值 | 321.6 µs | 326.6 µs | `phases` 的 evaluation_replay 相位增量 |
| 物理加写回折叠 | 786.1 µs | 758.2 µs | 世界读数减上面两行 |
| 合计 | 1217.8 µs | 1232.4 µs | |
| 量到的 | 1228.7 µs | 1242.6 µs | |

残差 10.9 / 10.2 µs（1%）。物理与写回折叠在一行里：产品没有把折叠单独记成一格，这是这张表量不出来的那一刀。
同一次跑里同一帧的那次调用是 102.5 / 141.6 µs；门单独量（`one_call_cost`，7 × 51）是 9.6 µs。
票面原来那组数（门 10.3、同帧 82.7–136.2、换帧 1176.9–1131.9）与这一跑同量级：换帧 1228.7–1242.6 对
1176.9–1131.9，同帧 export 141.6 对 136.2。

换帧与拖动播放头（预算 = timeline 自己 fps 的一帧，30 fps 就是 33.3 ms）：

| 读数 | real-time | export |
| --- | --- | --- |
| 换一帧 | 1228.7 µs（预算的 3.7%） | 1242.6 µs（3.7%） |
| 播放头 0→30 | 34.6 ms（刚好越过 1.0 倍） | 31.2 ms（93.7%，在预算里） |
| 播放头 0→150 | 166.7 ms（5.0 倍） | 156.9 ms（4.7 倍） |
| 播放头 0→300 | 315.4 ms（9.5 倍） | 313.1 ms（9.4 倍） |
| 播放头 300→0 | 1.3 ms（3.9%） | 86.2 ms（2.6 倍） |
| 一帧跳过的代价 | 1048 µs/帧，一个预算里跨 31 帧 | 1040 µs/帧 |

世界重建（`reset_physics` 之后在 real-time 走一帧，不种 pre-roll）：2.56 ms。export 往回跳的 86.2 ms 是
世界被重建、profile 的 pre-roll（blend 20 + hold 200，共 220 步）又跑了一遍。

合并 main 之后在同一棵树上又整跑过一次（`20261119T180329Z-bench`：14 items、14 measured、0 invalid、
exit 0）：门 10.5 µs、换帧 1234.2 / 1250.9 µs、同一帧 103.3 / 146.3 µs、0→300 306.5 / 311.3 ms、
300→0 1.3 / 86.6 ms —— 与上表同量级。

## 三问的答案

1. 换帧的 1.1 ms 花在哪。物理（2 substeps 加写回折叠）786 µs，64%；求值 322 µs，26%；世界的 identity
   90.5–128.0 µs，8–10%；View 的 identity 8.1 µs，0.7%；门 11.5 µs，0.9%；残差 1%。IK/collapse 不是答案：
   这条会话没有 `build_controllers`，`derived_store` 的 `ik_half` 里 runs 在涨，但 constraints=0、ran=false，
   IK 半场是 0。
2. 同一帧的 83 µs 里物理与求值各占多少。都是 0：`world_diagnostics` 是命中（hit=true、substeps=0），
   `evaluation_replay` 的 calls 增量也是 0。那一整格 102.5 / 141.6 µs 里的 90.5 / 128.0 µs 是世界的 identity：
   每次带物理的读都把物理骨集与投在其上的求值摘要重算一遍。
3. 0 → 300 按跳过的帧数长还是常数。按帧数长：34.6 / 166.7 / 315.4 ms 对 30 / 150 / 300 帧，约 1.05 ms/帧
   （0→300 那一次走 300 帧，600 substeps）。往回是另一条规则：real-time 恒定 1.3 ms（不重跑历史，只在
   那一帧上走一步），export 86.2 ms（重建）。

## 为什么这样改判

门是产品自己的开销：每次调用都要付，跟这一帧算什么都不相干。物理与求值是这一帧本来就要算的活：同一帧不付，
换帧才付。20 µs 那条线如果照着「物理开、同一帧」量，响的是世界的 identity（约 95–125 µs）；照着「换帧」量，
响的是物理（约 780 µs）。两者都不是门，退化时也说不出是产品慢了还是这一帧本来就贵。

所以 `one_call_cost` 里 set_frame 那一臂改成 physics 关、同一帧，20 µs 的警告只对它响；其余几臂照旧进表、
照旧记数，不再拿这条线去套。换帧与播放头各自有预算（一个 33.3 ms 的播放帧），只记不判。

改动的两处：`benchmarks/one_call_cost.py`（set_frame 那一臂换成门）、新增 `benchmarks/frame_cost.py`
（拆解表与两条预算）。`src/` 一行没动。

## 另立的票

- 39：世界的 key 每次读都重算（拆解表里 identity 那一行）。
- 40：export 规则下往回拖一次播放头，世界就重建一次并把 pre-roll 又跑一遍。

读数的原始文件在 `build/bench-results/`（被 .gitignore 挡住，不进产物）。
