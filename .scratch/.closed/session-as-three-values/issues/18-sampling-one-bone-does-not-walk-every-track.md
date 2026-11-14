# 18: 为一根骨采样不许把每条轨都算一遍

**What to build:** 问一根骨在某一帧的姿态，不许把工程里每条带键轨都采样一遍。今天 `MotionSampler.sample()` 这么干，于是「删一个键」的成本仍随轨数线性长：83 条轨时那一段约 25 µs，是 1 条轨与 83 条轨之间剩下的全部斜率。

**Blocked by:** 15

**Status:** done

- [x] 先量：一段脚本里一次求值要为几根骨各采一次样；关掉采样之后斜率掉到多少
- [x] 一刀：按骨号取那一条轨，采样只算被问到的那一根骨
- [x] 目标读数：1 条轨与 83 条轨的 p50 比值，一次删键对一次纯读的倍数
- [x] 基准照旧用那把尺子（两臂交替、各 3 次取最小）；给出「改坏 → 变慢 → 改回」的原文
- [x] 姿态的答案若变，判据会红：fast 与 self-test 按原样全绿，答案没变

## Comments

来源：票 15（旧 slug 的票 30）。它把按名字找骨改成随资产建一次的表（p50 端到端 53.2 → 48.2 µs、比值 2.47 → 2.262），并把剩下的斜率定位到 `MotionSampler.sample()`：为了一根骨把 83 条轨每条算一遍、每条 3 趟 `neighbourhood_of`。

### 一，先量

探针是本地临时插桩（`sample()` 每次调用往一个文件写一行，量完就删，不进提交）：

- 一次 `motion_delete_key`：1 次 `MotionSampler::sample()`，那一次把 83 条带键骨轨各算一遍、写满 206 个骨格（ik_tracks=0、morph_tracks=0）；`state` 与 `row_model` 两条纯读请求 0 次采样。
- `motion_set_key`（把删掉的键写回）：改前 2 次整份采样（其中一次是 `skeleton_evaluator` 给视口算这一帧的姿态），改后写门内 0 次、只剩那一次求值。
- 把采样关掉（本地临时让 `sample()` 只 `resize` 就返回，量完删除）：tracks-1 / tracks-83 的删键 p50 = 22.4 / 28.3 µs，比值 1.263；「删键减纯读」= 10.5 / 10.1 µs，平了。基线同一个差是 26.5 µs（21.7 → 48.2），于是 83 条轨上剩下的斜率整个在采样里，与票 15 的「关掉后约 0」一致。

### 二，这一刀

`MotionSampler` 多两条按骨号问的路：`bone_at(frame, bone)` 与 `ik_switch_at(frame, bone)`。它们只在构造时那张「轨序号 → 骨号」表里找到那一格，只对那一条轨调 `neighbourhood_of`；插值（三条分支、曲线、slerp）抽成 `the_bone_motion_at` 一处，`sample()`（整份姿态：求值器、IK 应用、折叠读）与 `bone_at` 都走它，于是没有第二份曲线。写门这条路上的 `SampledMotion` 整个消失：`judge_ik_solved_key` 改成拿 sampler + frame，`ik_local_owner` 的「这条 IK 这一帧开没开」变成一个按骨号问的函数（`ik_bone_driving` 那条全姿态调用照旧用 `ik_switch_on`）。`read_controller_value`、`read_ik_switch`、`ik_takeover`、`gizmo_session` 的单骨读、单开关读都改成窄路。顺手删掉 `MotionMatchStats` 与 `stats()`（全仓没有读者）。

### 三，读数

两臂交替、各 3 次，40 样本/臂，同一把尺子（`benchmarks/the_single_key_write_cost.py` 的 tracks-N 两档；删键 p50 取冷 / 暖两臂里小的那一个）：

| 臂 | tracks-1 p50 (µs) | tracks-83 p50 (µs) | 比值 |
| --- | --- | --- | --- |
| 改前 | 21.2 | 47.2 | 2.226 |
| 改前 | 21.2 | 45.0 | 2.123 |
| 改前 | 23.3 | 45.6 | 1.957 |
| 改前，两臂各取最小 | 21.2 | 45.0 | 2.12 |
| 改后 | 21.5 | 25.9 | 1.205 |
| 改后 | 21.4 | 25.9 | 1.210 |
| 改后 | 23.8 | 23.1 | 0.971 |
| 改后，两臂各取最小 | 21.4 | 23.1 | 1.08 |

一次删键对一次纯读（同一档的 state p50）的倍数：改前 tracks-83 是 2.987 / 2.866 / 2.942；改后 tracks-83 是 1.639 / 1.263 / 1.453，tracks-1 是 1.361 / 1.321 / 1.506。

官方一跑（`mise run bench --no-build --label v18-after`，40 样本/臂，读数在 `build/bench-results/20261110T142501Z-v18-after.txt`）：`bin.tracks-1.delete_p50_us=19.5`、`bin.tracks-83.delete_p50_us=25.5`、`ratio.tracks_83_over_1=1.308`。同一份待测项单独再跑两次：1.228（20.6 / 25.3）与 1.36（17.8 / 24.2）。票 15 在同一把尺子上的官方读数是 2.262（20.6 / 46.6）。

绝对值只记不判：这台机器上 state 的 p50 自己会在 15.6～20.9 µs 之间摆，单跑一次的比值跟着在 1.23～1.36 之间走；「各 3 次取最小」那一格是 1.08（改前 2.12），斜率从 23.8 µs 掉到 1.7 µs。

### 四，改坏 → 变慢 → 改回

改坏 = 让 `bone_at` 回到老形状（先 `sample()` 整份姿态，再取那一根骨），其余一个字不动；原文：

    === round 1 broken ===
    {"exe": "D:/Koracan/source/cpp/mikumikudream/.dsh/wt/t-v18/build/mmdm_gui_broken.exe", "bins": {"tracks-1": {"state_p50": 16.0, "delete_p50": 27.8, "cold_p50": 37.2, "warm_p50": 27.8, "set_p50": 65.4}, "tracks-83": {"state_p50": 21.1, "delete_p50": 60.7, "cold_p50": 61.6, "warm_p50": 60.7, "set_p50": 78.1}}, "ratio.tracks_83_over_1": 2.183, "delete_over_state_1": 1.738, "delete_over_state_83": 2.877}
    === round 1 after (restored) ===
    {"exe": "D:/Koracan/source/cpp/mikumikudream/.dsh/wt/t-v18/build/mmdm_gui_after.exe", "bins": {"tracks-1": {"state_p50": 15.6, "delete_p50": 28.5, "cold_p50": 29.9, "warm_p50": 28.5, "set_p50": 41.8}, "tracks-83": {"state_p50": 25.7, "delete_p50": 40.4, "cold_p50": 42.7, "warm_p50": 40.4, "set_p50": 46.1}}, "ratio.tracks_83_over_1": 1.418, "delete_over_state_1": 1.827, "delete_over_state_83": 1.572}
    === round 2 broken ===
    {"exe": "D:/Koracan/source/cpp/mikumikudream/.dsh/wt/t-v18/build/mmdm_gui_broken.exe", "bins": {"tracks-1": {"state_p50": 16.6, "delete_p50": 33.8, "cold_p50": 37.7, "warm_p50": 33.8, "set_p50": 73.2}, "tracks-83": {"state_p50": 21.0, "delete_p50": 67.1, "cold_p50": 67.1, "warm_p50": 81.9, "set_p50": 100.8}}, "ratio.tracks_83_over_1": 1.985, "delete_over_state_1": 2.036, "delete_over_state_83": 3.195}
    === round 2 after (restored) ===
    {"exe": "D:/Koracan/source/cpp/mikumikudream/.dsh/wt/t-v18/build/mmdm_gui_after.exe", "bins": {"tracks-1": {"state_p50": 15.8, "delete_p50": 22.4, "cold_p50": 29.0, "warm_p50": 22.4, "set_p50": 46.2}, "tracks-83": {"state_p50": 15.9, "delete_p50": 27.2, "cold_p50": 27.2, "warm_p50": 30.0, "set_p50": 49.7}}, "ratio.tracks_83_over_1": 1.214, "delete_over_state_1": 1.418, "delete_over_state_83": 1.711}

改回之后 ccache 把那一份二进制原封不动交回来（`1 requests: 1 hit / 0 miss`），所以「改回」那一臂量的就是这一刀的二进制。

### 五，判据

一条没动：没有删、没有加。骨的答案与整份采样里的那一格逐格相同，这件事今天由「只有一份插值（`the_bone_motion_at`）」保证，不由一条判据看着；比值与时长本来就不许立判据。答案没变由三条判据全绿证明：

    mise run test --tier fast --no-build -j 14      -> passed 1489, failed 0 (20261110T144729Z-fast-j14)
    mise run test --tier self-test --no-build       -> passed 402, failed 0 (20261110T144958Z-self-test-j8)

件数：5 个源文件改，+104 / −109 行；没有新文件、没有新判据，删掉 `MotionMatchStats`（6 格）与 `stats()`。
