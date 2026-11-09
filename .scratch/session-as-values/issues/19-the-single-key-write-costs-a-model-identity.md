# 19: 单键写的那 0.5 ms 花在身份重建上

**What to build:** 一次单键写（set 或 delete）的端到端成本降到微秒量级，且与轨上键数无关：钱花在"重建整份模型的身份三到四次"与"每次哈希都做 hex 往返"上，这两处去掉。

**Blocked by:** 04

**Status:** open（等选修法）

- [ ] 先用**同一把尺子**重测：同一棵树上，同一条轨 10 / 1000 / 5000 键的 set 与 delete 中位数，以及一份真工程（多模型多轨）上的同一条轨；把这套读数写给票 04 第七条做裁判（见 Comments 的冲突）
- [ ] `merkle_identity` 直接产出 32 字节摘要：不经 `std::string` 拼接、不生成 64 字符十六进制再解析回来（今天 `src/core/merkle.cpp:117` 三件事都做）
- [ ] 一次单键写的 `merkle_identity` 次数从 39 降到 ≤ 8：不可变的那几半（`StaticValue`、`GraphValue`、`ModelRecord`、`profile`、`camera_track`）在载荷没变时沿用身份，不重新算
- [ ] `EditData` 构造不再无条件重算 `profile_identity_`（`src/core/edit_data_write.cpp:34` 那条 `with_a_model` 路径每次新建 `EditData`）
- [ ] 判据：删键 p50 ≤ 15 µs，且 10 键与 5000 键两档的 p50 差 < 2×（今天：135 µs 与 671 µs，差 5×）
- [ ] 成本只有读数，不进快档判据；可复现的基准脚本进 `benchmarks/`，并按该目录的规矩登记

## Comments

**来源**：`C:\\Users\\korac\\AppData\\Local\\Temp\\handoff-mmdm-delete-key-cost.md`（讨论分支的结论，读数都在当前树上真跑过）。

**读数（主检出，`.dsh/tda/miku.pmx`，`センター` 骨，中位数）**：`state` 14 µs（量具底噪）／轨道 10 键 set 149 µs delete 135 µs／1000 键 676 / 618 µs／5000 键 663 / 671 µs。临时插桩（已还原）读到：写门内 `build` 40–85 µs、`compose` 27–83 µs；`merkle_identity` 39 次/写、每次 1.2–4 µs、合计 157 µs；落地点 1–2 µs；其余 40–150 µs 在调用管道。

**机制**（读代码）：`ModelValue` 按值持有四个孩子，构造时 `compute()` 合成身份（`src/core/edit_data.h:44`）；`with_a_model` 每次重建 `CameraTrackValue` 并新建 `EditData`（后者每次重算 `profile_identity_`），而 `the_model_with` 传的是孩子副本、每份副本构造时重算身份——整份模型的身份一次写里重算三到四次（`src/core/edit_data_write.cpp:34` 起）。键映射与向量本身是对的：一次写只重建路径上的节点，删键是 7 个节点指针拷贝。

**冲突（要裁判）**：票 04 核对（`2a12cfda`，已并进 main）判第七条"成立"，读数是 400/1600/6400 键 0.72/0.81/0.83 ms（平）；本文件那套读数是 10/1000/5000 键 135/618/671 µs（10→1000 涨 4.5×，之后平）。两套都在这棵树上，差别只可能出在量具：一份工程 83 条带键轨与一份单轨工程，管道底噪不同。所以第一条验收是"同一把尺子重测"，在它跑出来之前，第七条既不算成立也不算不成立。

**修法（按收益排）**：1. `merkle_identity` 出字节（3.4 → 约 0.5 µs，一次写省约 100 µs）；2. 不可变那几半共享载荷或沿用身份（39 次 → 约 8 次）；3. 同一次写里沿用 `profile` 与 `camera_track` 的身份；4. 键映射叶子按槽位分层身份。预期 1+2 之后到 5–15 µs 且与键数无关。
