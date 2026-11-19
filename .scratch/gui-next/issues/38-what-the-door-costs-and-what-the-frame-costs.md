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

**Status:** ready-for-agent

## 要回答的问题

1. 换帧那 1.1 ms 花在哪：物理从上一帧走到这一帧？IK / collapse？还是 View 的 identity？**先 profile，不许猜**（这一轮我已经因为猜错过两次）。
2. 同一帧的 83 µs 里，物理占多少、求值占多少。
3. 帧真的跳很远（例如 0 → 300）时，代价是按**跳过的帧数**长，还是常数？这决定了「拖动播放头」能不能做。

## 判据

- [ ] 一张拆解表：门 / 物理 / 求值 / identity，各自的 µs，逐项可复现（一条命令）。
- [ ] bench 的 20 µs 警告**只对门**响：把 `set_frame` 那条改成「物理关、同一帧」的量法，并在票面写明为什么这样改判（门是产品开销，物理是这一帧的活）。
- [ ] 「换帧」与「拖动播放头」各自的代价单独一条读数，带一个**明说的预算**（例如播放 30 fps 时每帧 33.3 ms 里允许多少），而不是硬套 20 µs。
- [ ] 如果发现一处**可以直接修**的开销（例如 identity 每帧重算、或物理被多算一次），修它在**另一张票**里；这一票只量、只改 bench 的判法、只报。

## 不许碰

physics 的语义与结果（不许为了让数字好看而改物理）、`set_frame` 的拒绝语义（越界必须拒绝）、算子表、bench 的 runner 与 registry。
