# 11: 删掉试算——算子、后端、参数类型与判据

**What to build:** 把 `try_poses` 这条算子与它整条后端拿掉，为下一轮换数据结构重造腾出干净的地面：算子的注册与实现、`src/eval` 下那五对文件、参数类型的 `turn groups` 一型、派生存储里穿透那一格、四份只服务它的样机与它们的五条判据、`docs/adr` 里 0061 与 0062 两份决定。留下导出预览世界与逐帧姿态的那一格缓存（`pose_table`）与它借的三道世界门，下一轮要用它。

**为什么它是真事:** 试算的方向被判定为错的。它按「一帧问几千次」设计，而引擎那一侧的单次代价压不下去：网格那一轮把逐候选从 4,031 ms 压到 6.90 ms，门槛 1.7 ms 还是没到（10 号票 §8），而整条链路上「一次调用十八个候选 88.59 s」（08 号票）说的是同一件事——问题不在常数因子，在这个数据结构本身。继续在它身上加层，只会把更多判据钉在一个要换掉的口径上。

**Blocked by:** 10

**Status:** done

- [x] `src/operators/trial_family.{h,cpp}` 整个删，`families.cpp` 的 include 与调用一起删。
- [x] `src/eval` 的五对文件整个删：`penetration_parts`、`penetration_depth`、`penetration_cells`、`trial_pose`、`trial_candidates`。
- [x] 参数类型 `turn groups` 一型整个删：`ParamType::TurnGroups`、`Turn`、`TurnGroups`、`ParamValue` 里那一支、`param_turn_groups`、`NativeValueKind::TurnLists`、`put_param` 那个重载、注册表里那一格与那个上限守卫、Python 边界上 list-of-list-of-list 那支转换。
- [x] 派生存储：`PenetrationSlot` 与它那一格、`bytes()`/`let_it_go()`、`DroppedCells::penetration`、账本那一行、丢弃顺序那一行，`kDroppableCellCount` 11 → 10；只给试算开的两道门 `penetration_facts_of` 与 `skinned_of` 一起删（`SkeletonEvaluator::skin_of` 是蒙皮的唯一算式，留着）。
- [x] 版本：`kTheLedgerVersion` 13 → 14（账本少一格），`MMDM_API_VERSION` 47 → 48（发布表少一格、参数类型闭集少一型）。
- [x] `tests/test_170`、`172`、`173`、`174`、`175` 删；`tests/test_171`（部位着色）留着；`tests/test_45` 的 `DECLARED` 只留还在的样机。
- [x] 四份样机删：`fold-within-one-part`、`rest-ik-pull`、`depth-within-a-radius`、`sleeve-carried-by-the-wrist`（spec、`.pmx`/`.vmd`、manifest 条目、符号表与名字表里那几行）。
- [x] `leg-through-skirt` 与 `shared-corner-across-parts` 留着：部位着色要拿前者渲一张图。
- [x] 文档：`docs/adr/0061`、`0062` 删；`0063` 去掉与试算有关的段落；`0064` 改写成只讲「启发式修复不进算子层」那一条；`summary.md` 跟着改；`disciplines.md` 里那两份样机的小节只讲渲染那一半。
- [x] `mise run build` 干净；`portable-build` + `--tier full`、`--tier self-test`、`--tier fast` 全绿。
- [x] `--api-json`：schema `mmdm.api/48`、115 条算子、没有 `try_poses`、参数类型的闭集里没有 turn groups。

## Report

### 删了什么

一次删除，不留开关、不留桩、不留「此处已移除」的注释：

| 面 | 删掉的 |
|---|---|
| 算子 | `try_poses` 整条：`src/operators/trial_family.{h,cpp}`、`families.cpp` 的 include 与 `register_trial_family()` |
| 后端 | `src/eval/penetration_parts`、`penetration_depth`、`penetration_cells`、`trial_pose`、`trial_candidates`（五对文件） |
| 参数类型 | `ParamType::TurnGroups`、`Turn`、`TurnGroups`、`kTurnGroupsAtMost`/`kTurnsAtMost`、`ParamValue` 的那一支、`param_turn_groups`、`NativeValueKind::TurnLists`、`put_param(TurnGroups)`、`type_expectation`/`param_type_name`/`native_kind_problem` 各一格、`store_turn_groups`、`Registry::add` 的上限守卫、Python 边界的 list-of-list-of-list 判定与整个转换分支 |
| 派生存储 | `PenetrationSlot`、第 12 格、`bytes_of_penetration`/`let_a_penetration_go`、`DroppedCells::penetration`、账本那行、丢弃顺序那行、`penetration_for`/`note_penetration`、`penetration_facts_of`、`skinned_of`、`#include "eval/penetration_depth.h"` |
| 判据 | `test_170`、`test_172`、`test_173`、`test_174`、`test_175` |
| 样机 | 四份的 spec、提交的 `.pmx`/`.vmd`、manifest 里的 8 条、`spec_tables.cpp` 里它们的符号行、`names.h` 里只被这几份引用的名字 |
| 文档 | `docs/adr/0061`、`0062`；`0063` 与 `0064` 改写；`summary.md` 两行删一行改；`docs/glossary/physics-time.md` 的「试算」与 `scene-editing.md` 的「档位」两条词条 |

### 留了什么给下一轮

下一轮要复用的那一份**世界缓存**是 `pose_table`，它现在没有读者（这正是留着它的原因：读它的是下一轮的试算）。

- `src/operators/pose_table.{h,cpp}`：`PoseTableSlot` 一格装下整个范围（`first`/`last`、`frames` 每帧一行 `PoseTableRow`），键是值的身份、预览的名字与范围的两端，所以写一次键它就不答了。
- 入口是 `the_settled_pose_of_a_frame(edit, view, asked)`：范围由 `the_frames_a_pose_table_covers(edit)` 现算（起始帧到最大有键帧），范围外按名拒绝；范围内先把表走一遍——`world_walked_over_a_run` 把导出预览的世界从范围头带到范围尾，每个沉降帧的写回行直接落进它自己那一行——然后`write_back_folded_into_the_pose` 把行折进当帧姿态，再读一次姿态（控制器那一半在这一读里跑完）。
- 三道世界门在 `src/operators/world.{h,cpp}`：`FrameSettlement`（一句「这一帧走了没有、写回了哪些行」的回调）、`world_walked_over_a_run`（一趟走完一个范围，逐帧交给回调）、`write_back_folded_into_the_pose`（把一帧的写回行折进交出去的姿态）。
- 它在派生存储里的那一格是 `DerivedStore::pose_table`，能丢（`let_it_go()`，丢弃顺序里排在姿态之前、世界之后），账本里叫 `pose_table`。

### 这一轮没有动的东西

`render_frame` 的 `part_colours`、`src/cpu_render/part_colours.h`、`tests/test_171`、`tests/window_ledger.py` 里它那两行；`SkeletonEvaluator::skin_of`（蒙皮的唯一算式）；表示枠/材质的部位规则（`docs/adr/0063`）。

### 读数

    mise run build                 -> [OK] build/mmdm.exe
                                      （357 次编译请求里 0 条本仓警告；日志里 18 条 warning 全在 third_party/nanoem，是原有的）
    mise run portable-build        -> [OK] build/portable-build/mmdm.exe
    mise run test --tier full      -> passed 743, failed 0, errored 0, skipped 0, unknown 0 => green (217.1s)
    mise run test --tier self-test -> passed 413, failed 0, errored 0, skipped 0, unknown 0 => green (102.0s)
    mise run test --tier fast      -> passed 674, failed 0, errored 0, skipped 0, unknown 0 => green (34.7s)
    build/mmdm_gui.exe --api-json  -> schema "mmdm.api/48"; 115 operators; try_poses absent;
                                      param types in use = curves, integer, number, numbers, switch, text, texts

`grep -rn 'try_poses\|penetration_\|trial_\|turn groups\|TurnGroups' src/` 只剩 Bullet 自己的
`split_impulse_penetration_threshold`（求解器参数，改动前就在，与这一条无关）；
`grep -rn 'turn groups\|TurnGroups\|TurnLists\|kTurnsAtMost\|kTurnGroupsAtMost' src/` 为空。
