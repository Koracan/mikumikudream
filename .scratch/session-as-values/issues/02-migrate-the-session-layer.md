# 02: 按表迁移：会话层

**What to build:** 会话层按表迁完：编辑数据与视图成为两个不可变值，写门是纯函数，从旧值与一次编辑造出新值，结构共享，哈希随构造生成，同时交出这一笔的 delta；撤销历史成为一串带游标的旧值，随调用传进来；存盘点是一个值；脏是两个身份不相等。本批结束时该目录里不再有旧写法。

**Blocked by:** 01, 12, 13, 14, 15

**Status:** resolved

- [x] `grep -rn "ctx.scene" src/` 与 `grep -rn "ctx.ik_graph" src/` 零命中（借条收 const 编辑数据、姿态持有者与资产只读表）
- [x] 表里属于本批的行数打到 0
- [x] 撤销与重做回到旧值，旧身份热命中，不重算
- [x] 存盘与未存盘由两个身份比较得出，不是会话上的一格
- [x] 不新增任何"写完再重算一遍哈希"的路径：哈希只在构造值的时候产生
- [x] 派生（求值结果、世界、帧缓存、画面）本批仍住在原处，但登记进表并指到 04 或 05 的批次，数量与 01 的表一致
- [x] 轨内的键表按帧键的稀疏持久 trie（32 叉、按帧号 5 位一层下降，缺席的子树是空指针、不留洞元素），不是稠密序列；取、写、删都不搬元素，成本与轨长无关
- [x] 键序是规范帧序（帧升序，同帧按 `file_record` 决胜，`file_record < 0` 排后）：同一组键经两条编辑路得到同一叶身份与同一根身份
- [x] 不给任何批量删除的门：两万个键就是两万次单键删除，产品负责让每次删除便宜
- [x] 撤销史按作用域记一个值、不按写记：两万次写只推一个撤销项，写门本身仍是纯函数
- [x] 世界保持惰性：循环里没有查询时，世界在下一次查询重建一次
(End of file - total 13 lines)

## Comments

范围裁定（领队，票 02 开工时）：

- 票面写的「会话层」不是这次改动的边界。`Scene` 一旦从会话上消失，凡是以它为参数的签名都得同一次改：`src/core/scene.h`、`src/eval`、`src/physics`、`src/bake`、`src/render`、`src/io`、`src/gui/window_script.cpp` 以及直接读 `session.scene()` 的器械。允许改，但每一处只改签名与读的位置，不改它算的东西；判据被动到时，语义不许放松，并在报告里逐条列出。
- `Scene` 与 `ModelInstance` 从 `core/scene.h` 删掉，不留"资产那一半"的兼容类型：资产半边已由 `ModelAsset` 与资产缓存表达，交换格式（`Motion` 那一族键结构）留给 `src/io`。消费者改为显式收 const 编辑数据、姿态持有者与资产缓存三者，不另造一个自持事实的复合体。
- 顺序按 B0 姿态离场 → B1 编辑数据上会话 → B2 撤销史与存盘点随调用 → A 视图上会话 → C 派生键（批 04/05）。每一步一次提交，每次编译与快档绿，每次只让旧写法变少。
- 选择的身份是模型号（`ModelValue::model_identity`），位置由一次读算出；"号变位置"的换算只许有一处。
(End of file - total 28 lines)


## Comments

实测读数（便携包，无窗口宿主，一份外部的稠密第三方动作，约 30 MB、26.7 万骨键、105 条骨轨、帧 0..5452；模型 206 骨；physics off、preview export）：

| 这一格量的是什么 | 数字 |
| --- | --- |
| 一帧求值 | 0.25 ms |
| 一次世界重建（帧 203 / 帧 5452） | 32.0 ms / 879 ms |
| 一张 `render_frame` 写成 PNG（3 MB） | 103 ms |
| 两万次单键删除，端到端 | 123.1 s，每次中位 6.00 ms（p90 7.58、p99 8.28） |
| 同样两万次 `state`（算子口基线） | 0.8 s，每次中位 0.036 ms |
| 删一个不存在的帧（只走口、不写容器） | 5.47 ms/次 |

三条结论：算子口本身约 0.04 ms，不是瓶颈；真删掉一个键那一下约 0.68 ms；每次调用里 5.47 ms 落在"每次重建整份动作的键索引"（随键数线性长，键数降 7.5% 时这一格降 7.5%）。所以键表的形状对了，但删键的成本不在键表上——它在派生量没有按键取（票 04 的验收已补上这一条）。

另两条读数：两万次删除把 `undo_depth` 推到 20001（撤销史按作用域记一个值因此是必要的，见票 02 的裁决）；`row_model` 与 `evidence` 跟撤销走、不跟删除走（票 04 的验收已补上）。

**B0（姿态离场）的改动面**（数过的，不是估的）：真读 `ModelInstance::pose` 的 26 处（`skeleton_evaluator.cpp` 6、物理侧 9、`asset_cache.cpp`/`timeline_digest.cpp`/`timeline_frame_cache.cpp` 各 1、`test_265` 8）；决定工作量的是传参面：求值那 6 条方法的调用点 24 处散在 8 个文件，物理那 11 条签名（含快照两条）的调用点 48 处。合计约 100 处、约 30 个文件，一次原子提交。

顺序：`core/pose_set.h/.cpp`（`resize`/at/adopt，行上的帧号只在 `adopt` 盖）→ 删 `ModelInstance::pose` → 求值器 6 条方法各加一格、内部 Runtime 改收 `PoseChannel &`（热路径不认识持有者）→ 物理 11 条签名各加一格 → 会话侧三处改读会话持有的那一份 → 两条器械改读 → 绿了再提交。

裁定（B1 开工时）：①`EditData` 与十五道写门下移 `src/core`，借条因此收得到 const 编辑数据；②写门补一条：`set_controller_value` 今天会丢掉与骨同名的控制器轨，那是今天的第十六种写——给它一道自己的门（名与骨同名的控制器轨消失），不许塞进 `write_a_controller_key` 的某个布尔里，也不许在会话侧补一刀；③`Scene`/`ModelInstance` 的删除与「会话换地基」是同一次合并，不许切成两个绿提交。

落地（B1 的第 3–6 刀）：`22ec1f1e`，单个 squash 提交。`Scene`、`ModelInstance`、`SceneWarning`（改叫 `LoadWarning`）都没了，`src/core/scene.h` 改名 `src/core/model_asset.h`；会话持 `edit_`，`take_the_edit` 是唯一落地点（28 处调用）。grep 复核：五项真零命中，剩下三项是别的名字（`ctx.ik_graph_read`、`save_point_edit_version()`、`SceneObject`/`SceneCamera`）。

裁定（领队）：值的身份改成构造时算好（eager），不留 `mutable Identity` 记忆化。理由是 ADR 0050 写的就是「哈希随节点一起生成」，而且两个线程同时问身份写同一块内存是数据竞争（哪怕写的是同样的字节，那也是未定义行为）。值身份只由子身份合成，一次构造多一枚摘要，代价是常数。

落地（票 02 的第二刀：装载语义按 ADR 0059，`mig/core`）：一个 squash 提交。装一份动作、一条镜头轨现在**是一步**：走同一道门（`write_the_motion`/`write_the_camera_track`，两种新 delta：`motion_load`/`camera_track_load`）、经 `take_the_edit` 进一格；`EditStack::end_gesture` 里"把装载折进 cursor 当前格"那一段删掉；读一份工程文件时历史换成一格基线（`EditStack::start_the_history_over`）、存盘点设成那份身份。"格子写完不再修改"写进 `undo.h` 一句注释。判据：`test_413` 补三案（装动作后撤销回到装载之前那份值、同一格两次取回同一身份；装工程之后 `undo_depth`=0 且拒词逐字；装完再编辑再撤销顺序正确）与一条跨进程读数（装动作→撤销 与"从未装载"同帧 `content_digest(scope=frame)` 相同）。另改两条旧判据：`test_195`（退到栈底按几下不再写死，读栈自己）、`test_283`（撤销两格从"不许动"改成"长一格"）。快档 cases=1413 passed=1407 failed=0 skip=6。

A（视图上会话）**未完成**，WIP 在 `mig/core-view-wip`（两个 WIP 提交，快档同样全绿）：`TimelineSession` 已持 `View view_`，唯一落地点 `take_the_view`（`view_` 私有，除它之外没有第二处写）。已搬三格：游标（原 `display_frame_`，经 `write_the_cursor`）、编辑器相机（原 `editor_camera_`，经 `write_the_editor_camera`）、视角附着（原 `view_attachment_` 读者与 `AppSession::view_attached_` 那一格，经 `write_the_view_attachment`；换文档时宿主把偏好再说一遍）。画面的版本键（`AppPictureVersion`）现在同时带编辑数据身份与视图身份。未搬：选择（`GizmoSession::selection_` 134 处；且 `GizmoSelection::model` 是位置而 `View::Selection::model_identity` 是号）、手势覆盖（`GestureOverride` 与 `GestureValue` 两型并存，264 处）、预览起点（与 `world_policy_` 同一处写）、显示开关（机器层偏好，换文档要宿主再说一遍）、面板（spec 第 60 行：面板与滚动位置属于窗口，不属于视图）。

一处已知的洞（删折叠之后暴露）：`derive_the_ik_graph_for`（换当前模型时补图）与 `switch_profile` 的重力写仍是"值变了但没有格子"。折叠在时它顺手把 cursor 那一格改成新值，删掉之后这两处会让 `edit_` 与 `entries_[cursor_]` 分叉。修法只有两条：把它并进模型落地那一步（`append_the_model` 里补图），或让"值变了就压一格"（推导于是成为可撤销的一步）。

裁定（A 收口时）：

1. `switch_profile` 里直写 `edit_ = write_the_project(...)` 是违反「一次写进一格」的一处，改成走 `take_the_edit`、压一格。
2. `derive_the_ik_graph_for` 那一条不许压格，也不许再往文档里写：它把资产的 PMX IK 派生出一段图文本、再当作文档的一格装进去，那是把派生量搬进编辑数据（正是禁令里的镜像）。改成「文档里没有图时按需派生」，派生结果住在派生存储里、键是那份模型值的身份；读图的那几条从派生那一侧取。
3. 装载的存盘点：导入即脏。装载改了值，值不等于存盘点就该点亮星；`do_open_motion` 与 `do_open_camera` 里那两行 `note_the_save_point` 删掉。
4. 面板与显示开关按 spec 属窗口、不属视图；A 只搬游标、编辑器相机、视角附着，余下三格另开票 16。
5. 要立起来的判据：`edit_` 永远等于 `entries_[cursor_]`（值变了就必须有格子，格子变了值就必须跟着变）。

落地（票 02 的第三刀：值变了就必须有格子，`mig/core`）：一个 squash 提交。

1. `switch_profile` 的重力写走 `take_the_edit`、压一格（新 delta 种类 `project`，带 before/after 两个身份）；档位解析出来的重力与文档已载的那一格相同时不落步（于是"翻物理开关"这个常见动作不多一格）。`open()` 里那三处 `write_the_project` 也从直写改成走写吧台（建值那一段历史是关着的，于是照旧不压格）。
2. `derive_the_ik_graph_for` 删掉。文档里没有图时，读图的那几条（`ik_graph` 读数、`state` 的图那几格、gizmo 的解析、产物证据）按需从那一份模型派生，结果住在会话的派生存储里（键 = 模型值的身份 + 资产指针），一个字节都不写回 `edit_`。求值那一半（`run_the_ik_half`、`the_models_whose_pose_moved`）、折叠与两个 build 的"手上这份对不上"仍只读文档自己那一格：派生出来的那一半没有控制器约束，解不出也折不掉。`edit_graph_slot` 只算文档里的图。
3. 导入即脏：`do_open_motion` 与 `do_open_camera` 里那两行 `note_the_save_point` 删掉；`reload_with_profile` 那一行同一条理由也删掉（换档落的是重力那一格）。
4. 不变量判据：新读数 `EditStack::history_cell_identity()` 与 `TimelineSession::edit_identity()`，`state` 因此多两格 `edit_identity` / `history_cell_identity`。新器械 `test_414` 在开场、写吧台、两种装载、撤销、重做、换档、另一份文档、按需取派生图每一步都比一次（取派生那一步还判值一个字节没动）。`test_413` 补两案：导入即脏且撤销一次回到存盘点那一份；换档之后撤销回旧的重力（重力从产品写出的工程文件里读）。反证：把 `switch_profile` 那一处改回直写 `edit_`，`test_414` 红并点名那一步的两份身份。
5. 旧判据按新语义改（五条，理由都是"门自己就把会话置成未存盘"）：`test_413`（开场那一份读数改成未存盘）、`test_130`（清退那一臂先存一次盘才站在存盘点上）、`test_192`/`test_201`（候选姿态判"脏没变"，不再判"脏是假"）、`test_211`（两条 state 读数都挪到存盘之后）、`test_330`（开场那一格读未存盘）。
6. 快档：cases=1420 passed=1414 failed=0 skip=6。

## Comments

核（结账审计，`mig/audit2`，树 `ab91f030`；`mise run build` 绿，快档 `cases=1471 passed=1471 failed=0 skip=0`，自检 `402/402`）。十一条逐条给今天的读数；跑得出来的贴读数，跑不出来的贴 `grep` 与行号。第 2 条不成立，票不结。

1. 成立。`grep -rn "ctx.scene" src/` 零命中；`grep -rn "ctx.ik_graph" src/` 六处全是另一个名字 `ctx.ik_graph_read`（`src/eval/ik_takeover_operator.cpp:159/183/193/198/207`、`src/session/session_borrow.cpp:18`），与票面注释记的那一项一致；`ctx.journal` 也零命中。

2. 不成立：101 行里 已迁 70 / 未迁 31。逐行看过代码，判据是"那一行点名的旧写法还在不在"。在的 31 行分六族，见下面的"还差什么"。

3. 成立。两条独立进程上，同一帧 `content_digest(scope=frame)` 写前 / 写后 / 撤销后：`bb6b82b144ddbc89…` → `00cf6e65dbfd3632…` → `bb6b82b144ddbc89…`（重做回到 `00cf6e65dbfd3632…`），`state.edit_identity` 同步回到 `835d079ec65d4920…`；`state.history_cell_identity` 与同一刻的 `edit_identity` 逐字相同（`58b471c8…`）；派生存储 `frames_answered` 3 → 4（撤销之后那一帧由缓存作答）、`world_diagnostics.rebuilds` 全程 0。另一进程（带物理）：`c18d1438…` → `f551d362…` → `c18d1438…`，`edit_identity` 回到 `be2ca6c2…`。判据 `test_413` 的 A/B/G 三案今天绿。残留一处，记在第 2 条刷新那一族里，不改这一条的判词：撤销之后 `recompute_the_range` 仍把游标那一帧再发布一遍（`src/session/timeline_edit.cpp:492-497`）。

4. 成立。`state.dirty = timeline_session().edit().identity() != the_project_->save_point()`（`src/session/app_session.cpp:702`）；存盘点那一格是 `Identity`（`src/session/project_layer.h:56`、`:74`），写它的三处都在存盘 / 开文档那一侧（`src/session/app_session_load.cpp:128/181/594`）；没有第二个"存过没有"的布尔。

5. 成立。所有 `identity_ = compute()` 都在构造函数里（`src/core/edit_data.cpp:46/52/64/70/84/94`、`src/core/edit_values.cpp:89/99/340/344/355/357/366/370`、`src/core/project_value.cpp:26/30/42/56`、`src/session/view.cpp:87/96`）；`grep -rn "set_the_identity\|note_the_identity\|force_the_identity" src/` 零命中；`edit_digest_now()` 交的是已算好的身份（`src/session/timeline_digest.cpp:410`）。

6. 成立。表里 04 = 27 行、05 = 21 行，会话层八批 101+21+27+21+11+9+17+10 = 217，与 01 的"会话层 217 行"一致；四类派生各自有行并指到 04/05：帧缓存 `inputs.md:165`、每帧记名 `:166`、求值器 `:174`、画面与装配 `:188-189`、世界 `:200`。今天它们已不在会话上——04/05 落地把它们搬进了 `DerivedStore`——所以这一条的"仍住在原处"按那张表读，不按代码读。

7. 成立，两笔读数。形状：`kKeyMapBranching=32`、`kKeyMapShift=5`、`kKeyMapLevels=7`，缺席子树是空指针，叶子用 32 位 `present` 掩码不留洞（`src/core/persistent_key_map.h:17-21`、`:87-94`）。不搬元素：`test_408` 的 KEYMAP 读数里 32 键与 100,000 键上的一次写、一次删是同一组计数（`set-32 hashed=32 copied=33` 对 `set-100000 hashed=32 copied=33`；`erase-32 hashed=31 copied=32` 对 `erase-100000 hashed=31 copied=32`），删一个不存在的帧零成本且身份不变（`erase-absent hashed=0 copied=0`）。端到端与轨长无关（同一条轨、同一把尺子，只计那一次 `motion_set_key` / `motion_delete_key`，中位，25 次）：轻样机 `single-joint-pendulum`（`state` 底噪 19.0 / 19.2 / 54.2 µs）10 键 81.3 / 73.7 µs、1000 键 99.9 / 94.2 µs、5000 键 271.7 / 265.2 µs；`miku.pmx` 上 10 键 235.8 / 351.6、1000 键 268.9 / 383.4、5000 键 312.4 / 469.5。10 → 1000 键是 1.23 / 1.28 倍（`miku.pmx` 上 1.14 / 1.09 倍），不是票 19 那笔账的 4–5 倍，与 main 上新落的尺子 `benchmarks/the_single_key_write_cost.py`（`33e48ac9`）同一个结论——那一份量到 10 → 6400 键 1.01–1.19 倍、交接文件那 4.5 倍复现不出来（票 19 第一条自己这么写），所以这一条不转票 19。5000 键那一档涨到 3.3–3.6 倍，但同一档的 `state` 底噪也从 19 涨到 54 µs（撤销史上限 1024 格），这笔账留给票 19 用它的尺子重测。

8. 成立。键序是 `the_canonical_order` / `the_canonical_key_order`（`src/core/edit_data.cpp:13-21`、`src/core/value_doors.h:18-26`：帧升序，`file_record>=0` 排前，同档按 `file_record` 升序，`file_record<0` 排后）。两条编辑路：同一组五个键按两种顺序写（`motion_set_key` 帧 13/5/9/21/7 与 7/21/9/5/13）得到同一枚 `digest(scope=edit_data)` = `428b18dd1c0b5db90e593d31b226014c36a8200c96eb0b6fa8e6d9e3e7207801`，空值那一份两边都是 `153bd1dc…`；容器那一层 `test_408` 的 `two-roads`（1000 键正序与逆序）两边都是 `a21577da77216ecf44317d8d61427e5069410e58b1bebbfb9a6be2fd894a805d`；同帧多条按规范序（`repeated-frame` 那一案，`find(10)` 是 `file_record` 最小的那条）。

9. 成立。`PersistentKeyMap` 的写面只有 `set(frame, one)` 与 `erase(frame)`（`src/core/persistent_key_map.h:66`、`:68`），没有批量删除；`grep -rn "erase_all\|erase_every\|delete_the_keys\|bulk" src/` 零命中；算子表里带 delete 的只有 `motion_delete_key`（`src/eval/motion_edit_operator.cpp:263`）与 `camera_key_delete`（`src/eval/camera_key_edit.cpp:138`），都是一次一个键。两万键就是两万次单键删除这条形状由 `test_408` 的 `erase-20000-across-200-tracks` 那一案顶着（`made=20000 copied=640000 removed=20000`）。

10. 成立。装一份 14,901 骨键的动作是一步（`undo_depth` 1 → 2、`undo_cursor` 1 → 2），一次 `build_controllers`（它写的是一条覆盖一千余帧的控制器轨）也是一步（2 → 3）；撤销一次把游标退回一格（`[depth, cursor]` 从 `[3, 3]` 到 `[3, 2]`），不是两万格；写门仍是纯函数（`src/core/edit_data_write.h:12-17`、`:25-29`）。

11. 成立。带物理的会话上，在带刚体的那根骨上连写 50 个键、循环里一次查询都不做：`world_diagnostics.rebuilds` 2 → 2；接着一次 `set_frame` 查询 → 3（一次）；再查一次 → 3，`hit=true`、`substeps=0`。

还差什么、由哪一票接（31 行 = 六族；A–D 与 F 没有别的票认领，留在票 02；E 接的是票 10）：

- A 撤销史与事务边界 13 行（账本 `inputs.md:61-71`、`:81`、`:120`）：`undo_stack_` 仍是会话成员（`src/session/timeline.h:950`），`EditStack` 仍是带 `entries_/cursor_/gesture_open_/pending_` 的类（`src/session/undo.h:34`），`begin_gesture`/`end_gesture`/`record`/`set_cursor`/`clear` 全在（`src/session/undo.cpp:190/208/244/299/311`），`redo_or_undo` 照旧（`src/session/timeline_edit.cpp:128`），`save_project` 仍前后读栈三格（`src/session/timeline_edit.cpp:595-602`），`begin_an_edit_gesture`/`end_an_edit_gesture` 还在（`src/session/app_session.cpp:749/763`）；宿主持有的那一份值 `EditHistory`（`src/session/edit_history.h:14`）零调用者。
- B 编辑之后统一刷新 5 行（`inputs.md:33/39/43/44/119`）：`refresh_after_edit`（`src/session/timeline.h:774`，调用点 `src/session/app_session_load.cpp:279`、`src/session/app_session_edit.cpp:204`）与 `recompute_the_range`（`src/session/timeline_edit.cpp:465`）还在，`write_the_asked_edit` 仍以它收尾（同文件 `:446`），`load_motion_into` 同（`src/session/timeline.cpp:905`），`move_the_model` 仍手清 `derived_.frames`/`derived_.records`（`src/session/timeline_edit.cpp:318-319`）。
- C `request_` 4 行（`inputs.md:41/75/76/84`）：`TimelineRequest request_` 仍是会话成员（`src/session/timeline.h:942`），`cache_enabled()`/`camera_aspect()` 从它读（同文件 `:703`/`:755`），`from_project()` 读它的 `project_load_path`（同文件 `:842`），开会话时起始帧与 fps 落在它和 `meta_` 上（`src/session/timeline.cpp:197/215-219`、`:459`），`request_.start_frame` 二十余处读。
- D 两个建造门与折叠 3 行（`inputs.md:53/55/56`）：`build_ik_graph_from_model` 仍是 `EditGesture` + `set_ik_graph_text` + `undo_stack_.record`（`src/session/timeline_ik_graph.cpp:62-80`），`build_controllers_from_model` 同形（`src/session/timeline_controllers.cpp:142/200/202`），`collapse_controllers_into_plain_fk` 同形（`src/session/timeline_collapse.cpp:588`）；三处都直接写 `edit_`，没走 `take_the_edit`。（顺带：`set_ik_graph_text`/`clear_ik_graph` 也是直接 `edit_ = next`，见 `src/session/timeline_digest.cpp:527/541`；那是账本行 20/21 的落地细节，本遍判它们已迁，记在这里供下一遍看。）
- E 手势与派生残余 3 行（`inputs.md:87/92/93`）：`go_to` 仍把答案写进会话的 `scratch_` 再交引用（`src/session/timeline.h:985`、`src/session/timeline.cpp:1166-1167`），`clear_gesture_override` 仍 `republish_the_frame`（`src/session/timeline_gesture.cpp:96-102`），`drop_the_gesture` 还在（同文件 `:69`）。这三件与票 05 "留三件事"同族（`timeline_edit.cpp:490` 与 `timeline_gesture.cpp:82` 仍按 `world_readings().world_frame` 判），那一族留给票 10。
- F 另 3 行：`load_the_model` 仍把 `meta_.model_path`/`meta_.model_name` 按刚落下的那一份改写（`inputs.md:38`，`src/session/timeline.cpp:733-734`）；选中的键仍住在工程层（`inputs.md:111`，`src/session/project_layer.h:16/43/69`，而 `View::Selection::key`（`src/session/view.h:33`）没有读者）；派生的三个末尾仍是每次现场走查（`inputs.md:124`，`src/session/timeline_edit.cpp:372-397`，`camera_track_max_frame` 每次都遍历整条镜头轨）——最后这一行的编织归派生存储（04/17），行留在票 02。

对票 18 的那一勾：它搬走的是票 03 账本 S12–S18 那一组（手势现场），批 02 自己的 101 行当时就没到 0，今天还差 31 行——所以"勾掉批 02"这个动作不对，清单里已改回未勾。

## Comments

第二遍（mig/s02）：A/B/E 按裁定改归属，C/D/F 落地；101 行重数是 已迁 80 / 按决定保留 13 / 接票 10 号 8 / 仍缺 0。

逐族落点：

- A 撤销史与事务边界 13 行（inputs.md:61-71、:81、:120）：不搬。账本里这 13 行的新写法改写成落地后的说法、归属写成「02（按决定保留）」，依据是 ADR 0054 第 26 行的追补——撤销史留在会话上，因为「手上的值就是游标站着的那一格」这条不变量跨两个持有者维护不了，搬出去的只有派生存储。代码一格未改。
- B 编辑后统一刷新 5 行（inputs.md:33/39/43/44/119）：归属改成「10（删旧路：会话上那些收敛全删）」；票 10 的验收里点名 refresh_after_edit、recompute_the_range、write_the_asked_edit 的收尾、load_motion_into 的收尾、move_the_model 手清 derived_.frames/derived_.records。
- C request_ 4 行（inputs.md:41/75/76/84）：TimelineRequest request_ 这个成员删掉。起始帧与 fps 由编辑数据的 timeline 叶回答（edit_.start_frame()/edit_.fps()，TimelineValue 早就在值里）；帧缓存开关、请求原文里的物理档与解析出来的子步在开场那一次 the_project_with_the_run_options 里落进文档自己的 session 段，宽高比落进 viewport 段，此后存盘与 go_to 都读值；from_project() 由文档自己的 format 回答；两个没有读者的读者（cache_enabled()、camera_aspect()）删掉；load_motion_into 写它读的那条路径（相对化留给存盘那一次）；「这次装载点名的那份图文件」是开场那一笔的一次性注记，图装上去就清空；switch_profile 的那一份请求从值与自己那两格（preview、time_base）重建，不再从旧请求抄。
  读数：grep -rn "request_" src/session/ 是 24 行，全部是别的名字（request_export_cancel、request_for、request_index、request_json、request_named、request_named_the_axis、request_of、request_rebuild、request_this_call_names）；成员的点号形式 grep -rn "request\." src/session/ 是 0。
- D 两个建造门与折叠 3 行（inputs.md:53/55/56）：set_ik_graph_text/clear_ik_graph 改成走 take_the_edit（delta 就是 write_the_graph 交出的那一份）；build_ik_graph_from_model 删掉手搭的 delta 与 undo_stack_.record，由写门自己记；build_controllers_from_model 的那一份值走 take_the_edit 落地；折叠本来就走 take_the_edit（ctx.edit 是 const，写经 writable_session）。take_the_old_value 删掉，撤销与重做调用 take_the_edit(值, 空 delta)（那一路上历史是关着的，不记 delta）。
  读数：grep -n "edit_ =" src/session/ 只剩一行——src/session/timeline_digest.cpp:586 的 edit_ = std::move(edit);，在 take_the_edit 里面。
- E 手势与派生残余 3 行（inputs.md:87/92/93）：归属改成「10（删旧路：会话上那些收敛全删）」；票 10 的验收里点名 go_to 的 scratch_ 引用、clear_gesture_override 的 republish、drop_the_gesture。
- F 另 3 行（inputs.md:38/111/124）：meta_ 上的 model_path/model_name/motion_path 三格与三处写法删掉（来源读实例自己的 record，名字读资产）；选中的键从工程层搬进 View::Selection::key（AppSelectedKey 与 select_the_key 删掉，select_key/delete_key 经 write_the_selection 写视图，窗口读 SelectedKey）；true_max_key_frame 删掉（一份模型的末尾就是 MotionValue::max_frame()），镜头轨的末尾与 live 末尾各在派生存储里留一格、按身份作答（SessionCache::camera_track_end/live_end）。

判据（新编号从 425 起；红/绿原文如下）：

- 绿：tests/test_425_the_inputs_are_values_and_the_doors_are_one_place.py 三案，快档里
  [T425] A: start=7 from_project=False document.start=7 document.aspect=2 document.cache=False; frames asked off=2->2, reopened=2->2, on=5->6
  [T425] B: depth 2 -> 3 -> 3; value a9dd1bf4601d -> 7b2e216572d3 -> a9dd1bf4601d; cell a9dd1bf4601d -> 7b2e216572d3 -> a9dd1bf4601d
  反证（判据这一侧改坏读数，必须红）：
  [T425] D: the document reads session.frame_cache=True where the call asked for off
  [T425] E: the value '7b2e216572d34564' stands away from the cell its cursor names 'a9dd1bf4601d04aa'
- 红（C，改坏一处）：把 from_project() 改成恒真 → test_the_named_inputs_are_answered_by_the_values 红：
  AssertionError: an empty project reads from_project=True
  改回 !edit_.project().format().empty() 转绿。
- 红（D，改坏一处）：把 set_ik_graph_text 改回直写 edit_ = next → test_one_graph_write_is_one_step_of_the_one_door 红：
  [T425] B: depth 2 -> 2 -> 2; value a9dd1bf4601d -> 7b2e216572d3 -> 49a33b4e2e91; cell a9dd1bf4601d -> a9dd1bf4601d -> 49a33b4e2e91
  the value '7b2e216572d34564' stands away from the cell its cursor names 'a9dd1bf4601d04aa'
  改回 take_the_edit(std::move(next), delta) 转绿。
- 红（F 的镜头轨末尾那一格，改坏一处）：把 camera_track_max_frame() 的身份判据去掉（只 holds 就答）→ test_283 红：
  AssertionError: 0 != 30 : the session's end frame is 0 and the loaded track's last key is at 30: the end is derived from the keys, so a track that reaches further has to reach there
  改回按身份作答转绿。
- 判不了什么：F1（元数据不再另记一份）与 F2（选中的键搬进视图）在控制口上没有读者（状态那两格本来就读实例自己的来源；选中的键只有窗口的 live_reading 读），所以没有行为判据，只有结构。F3 里「镜头轨的末尾不混进一份模型的末尾」也没有控制口读数（状态只答 live end，range 那一对数只出现在会话自己的日志行里，没有算子读它），所以那一处只有结构，能判的只有镜头轨末尾那一格（test_283）。

构建与两档：mise run build 绿；快档 cases=1474 passed=1474 failed=0 errored=0（-j 12，分支 mig/s02，exe sha256 2f5a5a603bf640f2）；自检档 cases=402 passed=402 failed=0 errored=0。
