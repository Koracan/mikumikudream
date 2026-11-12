# 09b 报告：手势机器搬进算子层

分支 `stageii/09b-the-gizmo-machine`，基线 `9e08b97a`。九个提交，一次一个概念：

- `63a7fd7d` 手势那一步在存储里有一格（`DerivedStore::GestureSlot`，账与丢弃表跟着改，账的版本 5 → 6）。
- `9808efdb` 手柄机器搬进算子层（`the_gizmo_machine()`、拖动开始/移动/结束、候选姿态、控制器拖动、相机拖动、拾取与手柄几何），并把相机与手柄的那几格收成一处，旧读数改读它。
- `eaaf53e7` IK 抢占的规则是一个纯值决定与一次纯值写（`core/edit_data_write.h` 的骨键门）。
- `0554decf` 控制器折叠整份落在**一份值**上（影子值里写、重放、通过才交出），不再需要"探针会话"。
- `01f4c99e` 器械的第十二个探针 `probe_the_gizmo`。
- `2db6851c` 相机拖动保留它没动的候选格（旧树同一条）。
- `e99ea2dd` 器械按族拆开：`Probe` 进 `tests/the_probe.h`，手柄那一族进 `tests/the_gizmo_probe.cpp`，`the_shadow_tree_runs.cpp` 回到 1500 行以内。
- `516805f2` 报告点名最后那次绿的快档结果文件。
- 本文件。

先说一条事实订正：**`GizmoGesture` 早就是 `View` 的一格**，由 `20d51f25`（"the gesture is a cell of the view, and the host's copy goes"）落在基线里。本票没有给 `View` 加格，也没有改它的身份投影；本票搬的是机器。下面第 1 节把那一格的现状逐行贴出来，并说明它为什么必须是值的一格。

## 一、手势为什么是值的一格

位置与默认值（`src/session/view.h`，本票未改）：

```cpp
View(FrameIndex cursor, Selection selection, GestureOverride candidate, std::string preview, bool attached,
     EditorCamera editor_camera, AppViewFlags panels = AppViewFlags(),
     cpu_render::DisplayOptions display = cpu_render::DisplayOptions(), bool overlay = false, bool playing = false,
     GizmoGesture gesture = GizmoGesture());
```

```cpp
//   The gesture the pointer is in the middle of: it has one home, this cell, so a new value is a new view and
//   no one has to ask whether the gesture still belongs to the value it was started on.
const GizmoGesture &gesture() const { return gesture_; }
```

```cpp
GizmoGesture gesture_;
```

它怎么进身份（`src/session/view.cpp`）：

- `compute()`（`view.root`）**不含** `gesture_`：第 186–198 行只写游标、选择、候选、预览、附着、编辑器相机、面板、显示、播放。
- `compute_frame_key()`（`view.frame`）**不含** `gesture_`：第 200–205 行只写候选与预览。
- `compute_picture_key()`（`view.picture`）**含** `gesture_`：第 207–217 行，`write_the_gesture(payload, gesture_);` 在候选之后、附着之前。

这条投影是 2026-11-13 的裁决（`design-the-three-layers.md` 的补充裁决）：装配计划不进 `frame_key`（它不改变这一帧求值出来的东西），也不进 `identity`（否则每次鼠标移动重算状态快照），进 `picture_key`（视口拖动时确实画它）。本票没有动它；探针把这三句话读成了可复算的行：begin 只让 `picture_key` 动、根身份不动；move 因为写了候选而让根身份动；release 不动根身份；discard 让根身份动。

为什么它必须是值的一格，而不是参数、不是宿主：

- **不是参数**：手势跨很多次调用（按下、每一次移动、松开、写键/丢弃）。参数是"这一次调用"的，下一次调用就没有了；把它放参数里，调用者必须自己保管现场，于是现场有两个来源。参数里今天只有"这一次指针在哪、画布多大"，那是真的每次不同；手势本身是上一次调用写下的值。
- **不是宿主**：宿主手里的是运行现场（画面、跑的方式、端口），而手势是"这一份内容现在被怎样拖着"。两份只差手势的值必须是两份不同的值；放在宿主上，把值交给口再拿回来时，手势会活过它所属的那份值（旧树那只 `the_value_sequence` 就是这个问题）。住进 `View` 之后，"这条手势还属于这份值吗"由结构回答：另一份值就是另一份视图，手势随着它一起没了。
- **是视图的第三格**：它改变"这份内容现在被怎样看/怎样拖"，不改变编辑数据、不进撤销史、不进工程文件，正好是视图那一份的语义。

## 二、机器与存储的分界

`the_gizmo_machine()` 在 `src/operators_next/gizmo_machine.cpp` 的末尾：

```cpp
GizmoMachine &the_gizmo_machine() {
    static GizmoMachine the_machine;
    return the_machine;
}
```

`GizmoMachine`（`gizmo_machine.h`）只有方法，没有数据成员：它按次收 `(typed request, const EditData &, const View &, const EditStack &)`，返回 `GestureStep` / `TakeoverStep` / `ControllerFold`；它不持有三份值、不持有会话指针、不持有一格缓存。它的格是**算法**：

| 文件 | 那一块算法 |
| --- | --- |
| `gizmo_machine.cpp` | 帧、姿态表、两台相机、父骨世界旋转、像素射线、手柄几何、拖动的稳定键 |
| `gizmo_gesture.cpp` | 按/移动/松开/取消、拾取、骨的拖动、控制器的拖动、相机的拖动、候选姿态 |
| `gizmo_takeover.cpp` | IK 抢占：哪条链、这一帧 IK 开没开、控制器的键怎么写 |
| `gizmo_collapse.cpp` | 控制器折叠：驱动帧、解算、写哪些骨键、让哪些 IK 开关、丢哪些控制器键、重放自证 |

缓存进了存储的哪一格：

```cpp
struct GestureSlot {
    Identity edit_version;
    Identity drag;      // 这一次拖动的稳定输入（drag_request、drag_bones、drag_controller、frame、site、指针）
    FrameIndex frame = -1;
    bool holds = false;
    bool hit = false;   // 上一次问的那一步是不是这一格答的
    long long builds = 0;
    long long hits = 0;
    session::GizmoGesture step;   // 这一步算出来的候选与手势输出格

    long long bytes() const;
    bool let_it_go();
};
```

键为什么不是视图身份：这一步**会写视图**，所以用视图身份当键，重放时身份已经变了，永远不命中。键取的是"决定这一步结果的那些输入"（`gizmo_detail::the_drag_key_of`），输出格（`transform`、`group`、`move_*`、`candidate_seed_*`）不在键里，因为它们正是这一格要算的东西。编辑数据身份单独一格（`edit_version`），帧单独一格。

存储的格表与账（`DerivedStore::the_account()`，本票后共 11 格）：

```cpp
return {{CellAccount{"gesture", gesture.bytes(), dropped.gesture},
         CellAccount{"profile", profile.bytes(), dropped.profile},
         CellAccount{"timeline_end", timeline_end.bytes(), dropped.timeline_end},
         CellAccount{"parsed_graphs", the_bytes_of_the_parsed_graphs(), dropped.parsed_graphs},
         CellAccount{"derived_graphs", the_bytes_of_the_derived_graphs(), dropped.derived_graphs},
         CellAccount{"row_model", row_model.bytes(), dropped.row_model},
         CellAccount{"frames", the_bytes_of_the_frames(), dropped.frames},
         CellAccount{"product_evidence", the_bytes_of_the_product_evidence(), dropped.product_evidence},
         CellAccount{"rig", rig.bytes(), dropped.rig}, CellAccount{"state", state.bytes(), 0},
         CellAccount{"world", world.bytes(), dropped.world}}};
```

- `kDroppableCellCount` 8 → 9，`kDerivedCellCount` 10 → 11。
- `DroppedCells::gesture` 与丢弃表的第一行：一步手势是"一次拖动 + 一次候选"，比名字解析还便宜，所以它最先被丢。
- `bytes()` 与 `let_it_go()` 与格子定义同一头；`held_bytes()` 仍是 `the_account().total()` 一行。
- `ledger_family.cpp` 的 `kTheLedgerVersion` 5 → 6：账多了一行，读同一份账的旧号码不能假装还是同一份。

姿态那一半没有新格：候选进入 `View::frame_key()`，所以"同一手势重放"在 `RigSlot` 上也是命中（`rig.changes` 不动）。探针同时读了两处：`gesture.builds/hits` 说手势那一步没重算，`rig.changes` 说姿态也没重算。

## 三、两条规则怎么搬的

### 3.1 拖动开始/结束的判定

照旧树的 `GizmoSession::press / press_pointer / begin_modal / begin_drag / begin_controller_drag / begin_camera_drag / move / release / cancel_drag`：判定顺序、拒绝文案、拖动请求的每一格（`pivot`、`basis`、`view_forward`、`start_ray`、`snap`、`turn_around`）都逐句搬，只把"取哪一格"从 `TimelineSession/AppSession` 改成 `EditData/View`：

- 播放中不许开始（`view.playing()`，旧 `playback_runs_`）。
- 帧被用户改走、而候选已经被会话收走 → 这条拖动取消（`the_frame_change_took_the_gesture`）。
- 游标被节拍走一格、而候选还在 → 拖动跟着那一格走（`land_on_the_displayed_frame`）。
- 骨只按自己的父骨世界读数换算键空间（`gizmo_key_space`），每根骨一次；候选里装的是键空间的数。
- 固定的那一根轴（`the_fixed_axis_of` / `turn_around`）与"位说不能动、只能绕自己的轴转"的拒绝照旧。
- 松开**不丢候选**：`dragging=false`，候选留到 Return 写键或 Esc 丢弃。这是旧树 `release` 的语义，原样搬；探针单独读这一行（`candidate_still_held=yes`）。
- 取消（Esc）才同时丢拖动格与候选，并且走 `the_gesture_after_the_drag_let_go` 这一处（`view_writes.cpp` 的 `discard_candidate_pose` 也改读它，所以"丢掉拖动"只有一处）。

### 3.2 IK 抢占（`ik_takeover` 的语义）

`GizmoMachine::the_takeover_subject_of` 与 `the_frame_is_taken_over`（`gizmo_takeover.cpp`）：

- 主语解析照 `eval/ik_takeover.h` 的 `ik_takeover_resolve_subject`（按 IK 骨名、约束名、约束号；多个匹配按名拒绝）。
- 这一帧 IK 开没开只问 `MotionSampler::ik_switch_at`（`motion_sampler.h` 的 `ik_switch_on` 是"这一帧 IK 开了吗"的唯一实现）。
- 关着时用 `ik_takeover_ik_off_message`；模型自带 IK 但会话没有图的文字照旧树 `ik_off_without_graph_text` 搬。
- 抢占写的是**控制器自己的那一根骨键**（MMD 语义：控制器键就是"这一帧由 IK 驱动"），值从 `MotionSampler::bone_at` 取，写门是 `core/edit_data_write.h` 的 `write_a_bone_key`；控制器已有键就不写（`wrote_key=false`），这不是拒绝。
- 控制器不是骨（非骨控制器）时按名拒绝：新层的值还没有控制器那一格，写下去没有家。这句话在 07b2 的控制器写门进来后由 07c 接。

### 3.3 控制器折叠（`collapse_controllers` 的语义）

`GizmoMachine::the_controllers_are_collapsed`（`gizmo_collapse.cpp`）按旧 `TimelineSession::collapse_controllers_into_plain_fk` 搬：

- 只看文档自己那一格的约束图（`the_carried_graph`）：从骨架派生出来的那一半没有控制器约束，驱动不了任何东西。
- 驱动帧 = 每个控制器键所在的帧；采样与源姿态在写任何键之前读完。
- **影子值**：所有写入落在一份 `EditData probe` 上（旧树的 `ProbeValue` 就是这一份的壳），于是"这一笔写下去之后这一帧是什么姿态"问的是答案将要交出的那份值，真会话一个字节都没动。
- 每帧先让路：模型自带 IK 驱动这条链时，按旧 `ik_switch_concession` 写"这一帧关掉、下一帧恢复"的开关键；写不了就整份放弃。
- 解算 `solve_internal_ik`、写链上每一节与相邻两节之间的骨键（含捩り骨，否则纯 FK 重放不是刚体）、记录目标与末端朝向。
- 写完在影子值上重放：末端到目标的位置与朝向都过容差才交出；不过就整份放弃（旧树同一句话："a fold a consumer cannot replay is not handed out"）。
- 控制器键最后一起丢，和骨键、开关键在**同一份值**上：一次落地就是一步撤销。
- 与旧树的一处差别：旧提交阶段写一半失败会留下已写的骨键（"the bone keys already written stay in the data"）；新层交出的是一份值，失败就交回原值，所以没有半份折叠。这是值化带来的改善，不是规则改变。

## 四、器械读数

第十二个探针 `probe_the_gizmo` 在 `tests/the_gizmo_probe.cpp`（`Probe` 与两个共用读数在 `tests/the_probe.h`），自己一台 `SessionHost`，用 `assets/fixtures/arms-without-ik.pmx`、末尾 30 帧、选第 0 根骨，指针 800×600：

```
probe=gizmo host=new view_identity=16b229... models=0 depth=0 cursor=0
step=4 gizmo when=standing models=1 bone=0 identity=#1
step=5 gizmo when=before view_identity=fdd738... picture_key=92489e... edit_identity=9e44bf...
step=7 gizmo when=begun ok=yes dragging=yes drag_bones=1 frame=0 view_moved=no picture_moved=yes edit_same=yes
step=9 gizmo when=moved ok=yes group=1 candidate_bones=1 view_moved=yes edit_same=yes store_builds=1 store_hits=0 rig_changes=20
step=11 gizmo when=replayed ok=yes hit=yes store_builds=1 store_hits=1 rig_changes=20 view_moved=no
step=13 gizmo when=ended ok=yes dragging=no candidate_still_held=yes group=1 edit_same=yes view_moved=no
step=15 gizmo when=discarded ok=yes candidate_bones=0 group=0 dragging=no seed_bone=-1 edit_same=yes view_moved=yes
step=16 ... refusal="[FAIL] gizmo: no drag is in progress - a handle must be pressed before a move ..."
step=17 gizmo when=moved-with-no-drag refused=yes says-no-drag=yes view_same=yes
step=18 gizmo when=takeover-subject bone=センター is_ik=no graph_chain=no ik_on=no
step=19 gizmo when=takeover ok=no refused=yes says-no-chain=yes edit_same=yes
step=20 gizmo when=collapse ok=no changed=no says-no-graph=yes edit_same=yes
probe=gizmo done steps=20 failures=0
instrument done steps=199 failures=0
```

（上面把身份截短了；完整两行原始输出在 `build/test-results` 旁边那次运行的日志里，本文件保留的是同一行的前 16 位。探针本身不写死任何身份：每一处都是"前 / 后有没有变"。）

七条读数对票面：

1. 开始：`dragging=yes`、`drag_bones=1`、`frame=0`；`picture_key` 变、根身份不变；编辑数据一格未动。这正是第 1 节那条投影的可复算证据。
2. 移动：`group=1`、`candidate_bones=1`、根身份变（候选是根身份的一格）、编辑数据不变。
3. 重放同一个指针位置：`hit=yes`、`store_builds` 仍 1、`store_hits` 1、`rig_changes` 不动；同一手势重放不再重算。
4. 松开：`dragging=no`、`candidate_still_held=yes`、`group=1`、编辑数据不变、根身份不动。松开保候选是旧树语义。
5. 丢弃：`candidate_bones=0`、`group=0`、`dragging=no`、`seed_bone=-1`，编辑数据不变，根身份变。候选从生到灭，用的是已搬的 `discard_candidate_pose`。
6. 反证：没有拖动时移动被按名拒绝，视图不动。
7. 两条规则：`takeover` 按名拒绝（这张图没有它点名的链）且零写；`collapse` 按名拒绝（没有文档约束图）且零写。

## 五、热点文件逐行理由

### `src/session/view.h` / `view.cpp`

本票**没有改**这两份文件。贴出来是因为验收要求；理由在第 1 节：一格手势在 `gesture_`，默认 `GizmoGesture()`，只进 `picture_key`，不进 `identity`/`frame_key`。若下一票要重判这条投影，它是一次单独的值改动，不在本票里顺手改。

### `src/operators_next/derived_store.h`

- `GestureSlot` 的每一格都点名：`edit_version`、`drag`、`frame` 是键；`holds/hit/builds/hits` 是账；`step` 是答案。理由：键必须是稳定输入，不能是这一步写出去的身份；账要能回答"这次重放命中了吗"。
- `bytes()`：容器按元素大小加字符串长度；`step` 里四个字符串、`drag_bones` 与 `group` 的每个元素都算。理由：尺子与格子同头，`held_bytes()` 只剩加法。
- `let_it_go()`：整格清空。理由：它能被重算，丢弃语义透明。
- 丢弃表把它放第一：一步拖动比一次名字解析还便宜；理由写在表头那句里。
- 账的 11 行：新格一行，其余不动；版本 6。理由：账是读者看得见的一份，多一行就必须说这是第几版。

### `src/operators_next/rig_family.cpp`

删掉本地的 `the_frame_the_gesture_stands_on`、`the_scene_camera_at`、`the_camera_the_viewport_looks_through`、`the_families_to_draw`、`the_handle_geometry_of`，改 `using namespace gizmo_detail;`。理由：这五件事现在同时被机器与 `handles` 读数读；留两份就是"同一事实两处来源"，改一处忘一处会让手柄画的位置与点中的位置分开。行数从 824 降到 706。

### `src/operators_next/view_writes.cpp`

`the_scene_camera_here` 改调 `gizmo_detail::the_scene_camera_at`，`the_gesture_let_go` 改调 `gizmo_detail::the_gesture_after_the_drag_let_go`。理由：候选盖在镜头轨上的那一份、以及"丢掉拖动"的那一组格，机器也要读；两处各写一份就会在"丢弃候选"这一步分叉。

### `tests`（器械）

- 器械按族拆开：`Probe` 与 `shape_name/yes_no` 进 `tests/the_probe.h`（153 行），手柄那一族（三个门 + `probe_the_gizmo`）进 `tests/the_gizmo_probe.cpp`（317 行），主文件 1363 行。理由：`tests/the_shadow_tree_runs.cpp` 在本票之前已经 1498 行，再塞一个探针就过 1500 行的线；16 号报告也要求"每族自己提供 `probe_the_<family>(Probe &)`，器械按顺序调它们"。`src/host_next/CMakeLists.txt` 只是多列一个源文件，不是一条层边。
- 三个只给器械用的算子（`instrument_begin_the_gesture` / `instrument_move_the_gesture` / `instrument_end_the_gesture`），可见性 Internal，写面只有视图。理由：这一票不注册产品算子，但视图仍然要经口落地；器械自己开三个门是 16 号报告已经立下的做法。
- 探针每步只读这一步自己的格：`begun/moved/replayed/ended/discarded` 各一行，身份全是相对（前/后有没有变）。
- `probe_the_gizmo` 自己一台 host、自己一段 `open_session`，不复用别的探针的 host：`store` 是进程内一份，读数按差量读。

## 六、注释逐处理由

本票新增的注释都写了"为什么必须这样"，逐条：

- `gizmo_machine_detail.h` 的帧/相机/姿态/父骨/像素射线/手柄请求/丢弃拖动/拖动键：每一处都说"为什么是一处"（机器与读数共用、候选与键不分家、键不能是视图身份）。
- `GizmoMachine` 与 `GestureStep/TakeoverSubject/ControllerFold` 的注释：说"这一步的答案是什么、拒绝不是异常"；这是类型名说不出的那一半。
- `gizmo_gesture.cpp` 的 `the_key_space_translation/rotation`：说"键空间只有一处定义"；`SkippedBone`：说它记录哪一条规则拒绝了这根骨；`the_skipped_text`：说拒绝文案拼的是哪两半。
- `gizmo_collapse.cpp` 的 `bones_to_fold` / `the_ik_switch_is_written` / 影子值 / 重放：每一处都是旧树试出来的知识（捩り骨、两个记录歧义、先采样后写键、写不回去就不交）。
- `derived_store.h` 的 `GestureSlot` 与其 `hit`：说"键不是视图身份"与"命中是这一格答的"。
- `tests` 的三个包装与探针：说"器械自己的门"与"身份只读相对"。

没有 TODO、FIXME、欠账注释；非 `.md` 文件没有 Markdown；字符串字面量全英文；新文件没有 CJK。

## 七、与票面的几处不同（都有据）

1. **`View` 加格已经做过**（`20d51f25`，基线 `9e08b97a` 里）。本票没有加格、没有改身份投影；报告按事实写，不写成"我加的"。这条已与派单人对过。
2. 票面说"加这一格之后所有视图身份都会变"；现状是只有 `picture_key` 变（2026-11-13 的补充裁决）。探针因此读成：begin 只动 `picture_key`，move/discard 动根身份，release 不动。这是那条裁决的可复算读数，不是本票改的。
3. 票面说"开始拖动 → 移动 → 结束"读到"结束后那一格回到空"；旧树 `release` 保候选到 `discard_candidate_pose`，所以探针读到"松开后拖动没了、候选还在"，再读 `discard_candidate_pose` 之后那一格才空。派单人也确认按旧树语义搬。
4. 这一票不注册产品算子：机器的方法没有进注册表，产品 73 条不变；探针的三个门是器械自己的 Internal 算子。
5. 折叠与抢占都返回**一份值**（`TakeoverStep::edit` / `ControllerFold::edit`），没有落地点；07c 的算子把这份值放进 `AnswerWith<EditData>` 就是它们的产品面。

## 八、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，0 warning；`[OK] build\mmdm.exe` |
| 2 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 3 | `./build/shadow_tree_runs.exe` | `probe=gizmo done steps=20 failures=0`；`instrument done steps=199 failures=0` |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586b...`、`d73c62a1...`，与基线同一条 |
| 5 | `./build/mmdm.exe --api-json \| ... len(operators)` | 73 |
| 6 | `git diff --numstat -- src/session src/operators src/core` | 零行（旧树一个字节没动） |
| 7 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0，结果文件 `build/test-results/20261112T211126Z-fast-j4.txt` |

器械是从 worktree 根跑的；它需要的 `.dsh/tda/miku.pmx` 存在（世界探针的老依赖，09a1 已记）。第十二个探针自己用仓库里跟踪的 `assets/fixtures/arms-without-ik.pmx`，不新增依赖。

## 九、下一票接点

- **07c**（`edit_pose` / `edit_camera` / `ik_takeover` / `collapse_controllers` / `build_controllers` / `build_ik_graph`）：机器已经给出 `the_gesture_begins* / moves / ends / is_cancelled / the_handle_under_the_pointer / the_handles_to_draw / the_takeover_subject_of / the_frame_is_taken_over / the_controllers_are_collapsed`。07c 只需要把 `Params` 解析成 `GestureBegin/GestureAt/ModalDrag/TakeoverRequest`，把 `GestureStep.view` 放进 `AnswerWith<View>`、把 `TakeoverStep.edit`/`ControllerFold.edit` 放进 `AnswerWith<EditData>`，并写算子文本。写键那一半已经在 `core/edit_data_write.h`，不欠账。
- **07b2**（值级编辑）：它的控制器写门进来后，`the_frame_is_taken_over` 里"控制器不是骨"那条拒绝可以换成控制器键的写门；本票没有为它留开关或兼容口。
- **06b**（`pick` / `render_display`）：`the_handle_under_the_pointer` 与 `the_handles_to_draw` 已经是拾取几何的唯一入口；06b 的 `pick` 直接读它，不再抄一份 `pick_bone` 前的请求装配。
- **09a2**（帧记事本）：`probe_the_gizmo` 读的 `rig.changes` 是姿态格；帧记事本进来时，"同一候选重放"还会多一条帧记录的命中，本票没有替它写。
- **10**（前端搬家）：界面层的 `gizmo_mouse` 只把 `Params` 交给 07c 的算子；前端不再直接持有 `GizmoSession`，也不再有 `the_value_sequence`。
