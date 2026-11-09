# 19: 单键写的那 0.5 ms 花在身份重建上

**What to build:** 一次单键写（set 或 delete）的端到端成本降到微秒量级，且与轨上键数无关：钱花在"重建整份模型的身份三到四次"与"每次哈希都做 hex 往返"上，这两处去掉。

**Blocked by:** 04

**Status:** open（修法 1+2 已落；目标未达，剩下的钱在每轨一次查询与状态重建上）

- [x] 用同一把尺子重测：`benchmarks/the_single_key_write_cost.py`（618 行、13 条读、40 样本/档、冷暖两臂取小者、5 次独立跑）。结论：**沿键数这一轴是平的**（10→6400 键 1.01–1.19×），**沿轨数与括号形状不平**（1→83 条轨 +46 µs、约 0.56 µs/条轨；一条样本一条请求 1.29–1.48×；物理开 1.20–1.44×）。交接文件那 4.5 倍复现不出来，它是括号形状 × 物理 × 轨集三样乘出来的水平差，不是键数斜率。
- [x] **先补一次临时插桩**（跑完 `git checkout` 还原并写进报告）：在今天这棵树上量一次写里 `merkle_identity` 的次数与 `build`/`compose` 两段各占多少。交接文件那 39 次与 40–85/27–83 µs 是两棵树之前的形状，今天一次删键的整笔账只有 100.9–280 µs（纯读底噪 15–21 µs），装不装得下要先看
- [x] 按插桩结果修：**修法 2**（不可变的那几半沿用身份，载荷没变就不重算）为主，**修法 1**（`merkle_identity` 直接出 32 字节、不经 hex 往返）当乘数一起做；**不做修法 4**（键映射叶子分层身份）——键数这一轴已经平了，没有据
- [ ] 目标改成量的、不改口径：一次 `motion_delete_key` 的 p50 ≤ **一次纯读（`state`）的两倍**（今天 100.9–137.2 µs 对 15.5–20.7 µs），且 10 键与 6400 键两档的 p50 差 < 1.3×（今天已达标，别把它弄坏）
- [x] 顺带盯按轨数增长的那 46 µs：若插桩显示它落在每轨一份身份，随修法 2 一起降；若落在别的（例如每轨一次查询），写进报告让下一票处理
- [x] 成本只有读数，不进快档判据；基准已进 `benchmarks/` 并按该目录规矩登记（`# BENCH-ITEM:` + `BENCH_ITEMS`，`python benchmarks/run_bench.py --list` 收得到）

## Comments

**第一步（只量）**：读数见上（尺子 `benchmarks/the_single_key_write_cost.py`，并入 main `33e48ac9`）。三条要点：①与键数无关成立、与工程无关的常数不成立（轨数、物理、括号形状都会抬）；②39 次 `merkle_identity` 的外部上界装得下低端、装不下高端，必须插桩才说得准；③原目标 5–15 µs 比一次纯读（15.5–20.7 µs）还低，是个不可能的目标，已改成不超过一次纯读的两倍。

**第二步（插桩 + 修法 2 与修法 1）**：插桩是临时的（探针与读数在 `.dsh/tmp/`，跑完 `git checkout` 还原，树上没有计时代码）。

插桩读数（一次 `motion_delete_key`；探针自身把绝对值抬 2–3 倍，所以只看次数与相对形状）：

| 档 | 轨道 | 轨上键 | `merkle_identity` 次数 |
| --- | --- | --- | --- |
| `tracks-1` | 1 | 1 | 32 |
| `tracks-83` | 83 | 1 | 33 |
| `single-loaded-6400` | 1 | 6400 | 39（其中 `persistent-key-map.node` 6） |
| `lamb-track-densest` | 84 | 835 | 39 |

按标签（`tracks-1`）：`edit-data.motion` ×5、`edit-data.model` ×5、`edit-data.model-record` ×4、`edit-data.static` ×4、`edit-data.graph` ×4、`edit-data.root` ×2、`edit-data.profile` ×2、`edit-data.camera-track` ×2、`persistent-vector.leaf` ×2、`edit-data.project` ×1、`edit-data.timeline` ×1。真正"载荷变了才该算"的只有 7 次（motion / model / root / vector leaf+node），**25 次是没人读的默认值**：`EditDelta` 的两个模型载荷每次 delta 默认造 2 个 `ModelValue`（各 5 次身份），一次写造 2 个 `EditDelta`（`EditOutcome out` 与 `*out = EditDelta{}`）= 20 次；撤销栈 `UndoEntry entry; entry.value = value;` 先默认造一份 `EditData` = 5 次；写门里 camera_track 与 profile 载荷没变却重建 = 2 次。分段（`tracks-1`，探针读数）：`merkle` 42 µs（head 9 / hash 26 / hexdigest 12 / 解回 1）、写门 51 µs（motion 重建 9、model 2、槽 `set` 5、`EditData` 构造 19 里 profile 13）、落地点 `take_the_edit` 3 µs、存储结算 `settle` 1 µs、答案装配 6 µs。

按轨数涨的那一笔**不在身份上，也不在采样上**：把整段 `MotionSampler` 拿掉用同一把尺子复量，`tracks-83` 没有变化；把 `note_the_call`（每次写完会话重建一遍 `AppState`，其中 `timeline_end()` → `live_end_frame()` → `MotionValue::max_frame()` 每轨查一次）拿掉复量：`lamb-track-densest` 269→180 µs、`lamb-probe-6400` 238→184 µs、`tracks-83` 119→104 µs、`tracks-1` 68→66 µs。这一笔留给下一票。

修了四处（每一处的依据是插桩的哪一行）：①`Sha256::digest()` 直接出 32 字节、`merkle_identity` 不再 `hex_digest()` 再解回字节，标签不再造临时 `std::string`、head 预留容量（依据：每次 hexdigest 12 + 解回 1 µs，39 次约 17 µs）；②`EditDelta` 的两个模型载荷改成 `std::optional<ModelValue>`（依据：每次写 4 个默认 `ModelValue` = 20 次身份）；③撤销栈那一格用值就地造（依据：每次写一份默认 `EditData` = 5 次身份）；④`EditData::with_the_model_at`：写门改成旧值整份复制、只换那一格模型、只重算根，于是 camera_track 与 profile 沿用它自己的身份（依据：两者各重算一次）。

前后对照（同一把尺子、两棵树交替、各 3 次跑取最小；纯读底噪两臂都在 15 µs 上下）：

| 档 | 修前 p50 | 修后 p50 | 比 |
| --- | --- | --- | --- |
| `single-loaded-10` | 126.9 | 86.6 | 0.68 |
| `single-loaded-1000` | 123.6 | 90.0 | 0.73 |
| `single-loaded-5000` | 136.0 | 101.3 | 0.74 |
| `tracks-1` | 98.5 | 67.9 | 0.69 |
| `tracks-83` | 146.3 | 118.6 | 0.81 |
| `lamb-probe-6400` | 268.8 | 238.1 | 0.89 |
| `lamb-track-densest` | 290.0 | 269.3 | 0.93 |

反证读数（把一处改回去 → 同一把尺子变慢 → 改回）：把 `EditDelta` 的默认模型与撤销栈那份默认 `EditData` 放回去，`tracks-1` 68→113 µs、`tracks-83` 119→194 µs、`single-loaded-10` 89→115 µs；只把 hex 往返放回去，`single-loaded-10` 87–90→96.5 µs、`tracks-83` 119–125→145.9 µs。

目标：**未达**。一次删键 67.9 µs（1 轨 1 键）到 118.6 µs（83 轨）对纯读 15.4–15.8 µs，而判据是纯读的两倍（31 µs）。身份这一项从 33 次约 40 µs 降到约 6 次 7 µs；剩下的 52–100 µs 是写门自己的复制与那一次 `AppState` 重建。键数两档 5000/10 = 1.17、lamb 6400/10 = 1.19（都 <1.3，没弄坏）；轨数斜率还在（83/1 = 1.75，绝对 +51 µs，修前 +48 µs）。

第二步（分支 `mig/cost2`，并入 main `054d2031`）：插桩读到一次删键 32–39 次身份，其中**只有 7 次是载荷真变了**，25 次是没人读的默认值（`EditDelta` 的两个模型载荷 × 一次写两个 `EditDelta` = 20 次；撤销一格先默认造一份 `EditData` = 5 次；写门里 camera_track 与 profile 载荷没变却重建 = 2 次）。修了四处（`merkle` 直接出 32 字节、`EditDelta` 的模型载荷改 `std::optional`、撤销那格就地造、`with_the_model_at` 只换那一格），同一把尺子：`single-loaded-10` 126.9→86.6、`tracks-1` 98.5→67.9、`tracks-83` 146.3→118.6、`lamb-track-densest` 290.0→269.3 µs。键数两轴没弄坏（5000/10 = 1.17、lamb 6400/10 = 1.19）。

**目标仍未达**（≤ 一次纯读的两倍 = 31 µs）：剩下的是写门自己的复制与一次 `AppState` 重建。后者按轨走查，已单独立票 **20**。裁定：`EditDelta` 用 `std::optional<ModelValue>` 这一刀先认——"没带模型就不带"是一个形状；若日后要走"空值身份记忆化"的统一机制，那一处会翻案，记在这里。

