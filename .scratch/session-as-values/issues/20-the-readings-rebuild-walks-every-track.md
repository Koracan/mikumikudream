# 20: 每次写完重建会话读数时按轨走查一遍

**What to build:** 一次写（或任何一次调用）收尾时重建会话读数，不许按轨走查——今天 `note_the_call` → `AppState` 重建 → `timeline_end()` → `live_end_frame()` → `MotionValue::max_frame()` 每条带键轨查一次，于是"删一个键"的成本随工程里的轨数线性长。

**Blocked by:** 19

**Status:** open

- [ ] 读数：把 `note_the_call` 那一趟拿掉复量，`lamb-track-densest` 269→180 µs、`lamb-probe-6400` 238→184 µs、`tracks-83` 119→104 µs、`tracks-1` 68→66 µs（票 19 第二步的插桩读数）
- [ ] 末尾帧不再每次现场走查：要么值里记一格（每次写更新它），要么 `AppState` 只问它真需要的那几格
- [ ] 目标：`tracks-83` 与 `tracks-1` 的 p50 差 < 1.3×（今天 1.75×，绝对 +51 µs）
- [ ] 与票 19 的目标合起来看：一次 `motion_delete_key` 的 p50 ≤ 一次纯读的两倍（今天 67.9–118.6 µs 对 15 µs）
- [ ] 成本只有读数；用 `benchmarks/the_single_key_write_cost.py` 同一把尺子前后对照，每条改动给"改坏 → 变慢 → 改回"的读数

## Comments

来源：票 19 第二步的插桩（分支 `mig/cost2`，并入 main `054d2031`）。它按票面"钱不在身份上就停下来报告"的规矩停在了这里：把整段 `MotionSampler` 拿掉复量，`tracks-83` 没变化；把 `note_the_call` 拿掉，才掉 15–89 µs。
