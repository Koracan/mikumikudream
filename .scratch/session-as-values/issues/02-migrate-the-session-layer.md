# 02: 按表迁移：会话层

**What to build:** 会话层按表迁完：编辑数据与视图成为两个不可变值，写门是纯函数，从旧值与一次编辑造出新值，结构共享，哈希随构造生成，同时交出这一笔的 delta；撤销历史成为一串带游标的旧值，随调用传进来；存盘点是一个值；脏是两个身份不相等。本批结束时该目录里不再有旧写法。

**Blocked by:** 01, 12, 13, 14, 15

**Status:** ready-for-agent

- [ ] `grep -rn "ctx.scene" src/` 与 `grep -rn "ctx.ik_graph" src/` 零命中（借条收 const 编辑数据、姿态持有者与资产只读表）
- [ ] 表里属于本批的行数打到 0
- [ ] 撤销与重做回到旧值，旧身份热命中，不重算
- [ ] 存盘与未存盘由两个身份比较得出，不是会话上的一格
- [ ] 不新增任何"写完再重算一遍哈希"的路径：哈希只在构造值的时候产生
- [ ] 派生（求值结果、世界、帧缓存、画面）本批仍住在原处，但登记进表并指到 04 或 05 的批次，数量与 01 的表一致
- [ ] 轨内的键表按帧键的稀疏持久 trie（32 叉、按帧号 5 位一层下降，缺席的子树是空指针、不留洞元素），不是稠密序列；取、写、删都不搬元素，成本与轨长无关
- [ ] 键序是规范帧序（帧升序，同帧按 `file_record` 决胜，`file_record < 0` 排后）：同一组键经两条编辑路得到同一叶身份与同一根身份
- [ ] 不给任何批量删除的门：两万个键就是两万次单键删除，产品负责让每次删除便宜
- [ ] 撤销史按作用域记一个值、不按写记：两万次写只推一个撤销项，写门本身仍是纯函数
- [ ] 世界保持惰性：循环里没有查询时，世界在下一次查询重建一次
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