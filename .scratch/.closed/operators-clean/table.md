# 算子表整理：功能重复与可见性

范围：`./build/mmdm_gui.exe --api-json`（`schema: mmdm.api/8`）。119 条算子，64 visible / 55 internal。表内的注册处与实现处都对着 `src/` 核过，不是只读摘要。

判断标准：通过控制端口操纵 mmdm 的用户是否需要使用它。`tools/api_doc_prose.md:128` 对 internal 的原话是 "an acceptance instrument"：注册了、可调用，但不进包内 PYTHON-API.md。

用法：每条最右一列 `决定` 空着，逐条填。可填 `删` / `转 internal` / `转 visible` / `留` / `改语义：…`。空 = 未定。

## 一、功能重复（有把握）

| # | A | B | 关系 | 证据 | 建议 | 决定 |
|---|---|---|---|---|---|---|
| 1 | `digest` | `content_digest` | 完全等价 | `digest_family.cpp:258,264` 两个实现都只是 `digest_of_a_call()` 的转手；`:332,:346` 参数表与 data 声明共用；拒绝语写死 `content_digest`（`:189`） | 删 `content_digest`，留 `digest` | 删 `content_digest`，留 `digest` |
| 2 | `camera_set_key` | `motion_set_camera_key` | 等价（两份实现） | `camera_family.cpp:108` `camera_key_that_lands` 对 `edit_writes.cpp:682` `camera_key_written`；同一组六个数字、同一把线性曲线与整度 FOV；B 只多三个 "not accepted by the window" 的遗留参数 `model/motion/output` | 留 `camera_set_key`，`motion_set_camera_key` 转 internal 或删 | 删motion_set_camera_key，现存用户另寻替代 |
| 3 | `undo` | `motion_restore_record` | A 覆盖 B（B 是单键撤销） | `record_writes.cpp:222,287` 只读 `history.value_above()` 那一格，把某个键原样放回或去掉 | 转 internal | 删motion_restore_record，现存用户另寻替代 |
| 4 | `undo` | `motion_restore_morph_record` | 同上 | 同 `record_writes.cpp:287`；且它同时是 `delete_key` 的 morph 删除路径（`edit_writes.cpp:585` 摘要） | 转 internal；morph 删除应另有其门 | 删motion_restore_morph_record，现存用户另寻替代 |
| 5 | `select_row` | `select_bone` | A 覆盖 B | `view_writes.cpp:408-409` 与 `:558-559` 是同一条 `selection_on_row_model` + `selection_after_a_bone_click`，data 也是同一个 `write_row_selected_data`；B 只少一个 `mode` | `select_bone` 转 internal | `select_bone` 转 internal |
| 6 | `select_row` | `select_model` | A 覆盖 B | `view_writes.cpp:478-496`（清空、停在当前模型）≡ `:539-549` 的 `model:` 分支 | `select_model` 转 internal | `select_model` 转 internal |
| 7 | `select_row` | `structure_row` | B 是 A 的控件门 | `interface_structure.cpp:483-488` 循环 `window->call("select_row", …)` | 保持 internal；A 补 `extend` 才能删 B保持 internal | 保持 internal                                   |
| 8 | `switch_panel` | `dock_close` | 等价 | `interface_window.cpp:570-572` 自述"真正写格的是 close 等待的 `switch_panel`"；`window.cpp:659-662` 就是 `switch_panel(panel,false)` | 保持 internal | 保持 internal |
| 9 | `handles` | `camera_gizmo` | B ⊂ A | `interface_viewport.cpp:497-498` 只写 `handles_of(...).camera`；`handles` 的 data 已含 camera gizmo（`rig_family.cpp:757`） | 删 `camera_gizmo` | 删 `camera_gizmo` |
| 10 | `screenshot` | `viewport_picture_shot` | B ⊂ A | `interface_viewport.cpp:384-385` 自述：要视口那几张，向窗口要一次整窗抓图再裁 | 删 `viewport_picture_shot` | 删 `viewport_picture_shot` |
| 11 | `motion_set_key` / `motion_set_morph_key` / `motion_set_camera_key` | `edit_pose` / `edit_morph` / `edit_camera` 的 `commit` 相位 | 同一次写，两三个门 | `gesture_writes.cpp:205`（`bone_key_written(…,"motion_set_key")`）、`:303`（`operator_named("motion_set_morph_key")`）、`:255`（`camera_key_written`） | 不删；`edit_*` 只留 preview 那一半 | edit_* 只留 preview |
| 12 | `set_frame` | `time_frame` | B 是 A 的输入框门 | `window.cpp:193-195` | 保持 internal | 保持 internal |
| 13 | `set_start_frame` | `time_start` | B 是 A 的输入框门 | `window.cpp:199-201` | 保持 internal | 保持 internal |
| 14 | `time_view` | `time_display` | A 覆盖 B | `interface_time.cpp:75-93` 两者共用 `write_time_view_data`；B 只多 setter | 删 `time_display` | 删 `time_display` |
| 15 | `delete_key` | `time_key` / `structure_key`（`key=delete`） | A 覆盖 B | `keymap.cpp:158` + `window.cpp:208`：Delete 只有一个落点 `delete_key` | 保持 internal | 保持 internal |
| 16 | `viewport_pointer` | `view_mouse` / `gizmo_mouse` | A 覆盖 B | `interface_viewport.cpp:704-706` 自述 "the one door a script has to a pointer"：发真 QMouseEvent，由 item 转成同一批调用 | 删 `view_mouse`、`gizmo_mouse` | 删 `view_mouse`、`gizmo_mouse` |
| 17 | `window_key` | `viewport_key` | A 覆盖 B | `interface_window.cpp:789` 按"一个键 + 修饰键"投递并回答落在哪个控件 | 删 `viewport_key` | 删 `viewport_key` |
| 18 | `set_profile` | `switch_physics` | A 覆盖 B | `value_writes.cpp:190` `physics = named != "none"`；B 只把这一格翻过来 | `switch_physics` 转 internal 或删 | `switch_physics` 转 internal |
| 19 | `render_display` / `switch_panel` | `display_switches` / `panel_switches` | 读数被写算子覆盖 | `view_writes.cpp:213-219`、`:202-211`：写算子的 data 已报出四个开关、六个面板 | 保持 internal | 保持 internal |

注：`playback` 不在重复之列。`play_pause` 无参数且只 toggle（`view_writes.cpp:371-372`），所以 `playing` 今天没有只读门——那是可见性问题，见表三。

## 二、功能重复（不确定，需要先定语义）

| # | A | B | 疑虑 | 为什么不下结论 | 决定 |
|---|---|---|---|---|---|
| 1 | `new_project` | `open_session` | 空文档构造器重复 | `loaders_family.cpp:47-53` 与 `:116-122` 都是 `project_with_run_options` + `write_project` 作用在空 `EditData` 上；但 `open_session` 是唯一能写 `camera_aspect` 的算子门（`:78`） | 删 open_session |
| 2 | `build_controllers` | `build_ik_graph` | 同一套推导：一个连值一起装，一个只填 store | `edit_writes.cpp:287` 的拒绝语把用户指向 `build_ik_graph + ik_takeover + collapse_controllers` 三步 | 见第六节 |
| 3 | `set_controller_value` | `ik_takeover` | 都是给某个 controller 在某一帧写一个键；后者由机器选值 | 若 `ik_takeover` 转 internal，这条写就只剩 gizmo 可达 | 见第六节 |
| 4 | `motion_set_*` | `keypose` | `keypose` 是同一写的批量版（选中每一行） | 单行"写任意值"仍只有 `motion_set_*` | 不动 |
| 5 | `step_frame` | `play` | 都是"光标相对移动 N 帧" | 只差上限：`play` 夹到 `max_key_frame`（`interface_time.cpp:536`），`step_frame` 不夹 | 删 play |
| 6 | `render_frame` | `set_render_device` | 一次性的 `device` 覆盖 vs 改这次运行的格子 | 持久性不同 | 不动 |
| 7 | `digest(viewport_batch)` | `appearance` | 一批字节 vs 那批字节的哈希 | `appearance` 把原始字节交出去 | 不动 |
| 8 | `row_model` | `structure_view` / `time_view` | 后两个是同一份行模型的两种画法 | 它们还带控件几何（矩形、缩进、列宽） | 不动 |
| 9 | `trigger_action` | 它落到的那个算子 | 每个菜单行就是一次调用 | ADR 0020 要求包验收读菜单表，可能是故意留的 | 不动 |
| 10 | `delete_key`（单键用法） | `motion_delete_key` / `motion_delete_camera_key` | `select_key` + `delete_key` 两次调用可覆盖 | 它们本身就是 `delete_key` 的内部原语 | 不动 |

## 三、可见性（有把握）

| 算子 | 现状 | 应为 | 理由 | 决定 |
|---|---|---|---|---|
| `beat_viewport` | internal | visible | `docs/agents/operator-usage.md:9` 明写脚本中途要最新视口就自己调它；ADR 0026 第 9 行"现在就要画面只有一处：`beat_viewport`" | visible |
| `refresh_widgets` | internal | visible | 同上 `operator-usage.md:9`；ADR 0020 第 5 行"脚本也能显式来一次" | visible |
| `ik_takeover` | visible | internal | `ik_writes.cpp:81-103` 自称 "the interactive entry"，是 gizmo 手势的机器入口 | internal |
| `motion_restore_morph_record` | visible | internal | 单键撤销（表一 #4）；一条算子两个职责 | 删掉 |
| `motion_restore_record` | visible | internal | 同上，两兄弟应一致 | 删掉 |
| `content_digest` | visible | internal 或删 | 与 `digest` 逐字等价（表一 #1） | 删掉 |
| `camera_set_key` / `motion_set_camera_key` | 两条都 visible | 只留一条 | 表一 #2；倾向留 `camera_set_key` | 删 motion_set_camera_key |
| `select_bone` | visible | internal | `select_row` 完全覆盖，且还多 `add/remove` | internal |
| `select_model` | visible | internal | `select_row("model:N")` 等价 | internal |
| `properties` | internal | visible | 用户能写这七格（`edit_pose`/`edit_morph`/`edit_camera` 都 visible），却没有 visible 门能读回求值后的七格：`controller_value` 读的是键值，`state` 只给 frame 与 identity 哈希 | visible |
| `playback` | internal | visible | `play_pause` 无参数且 toggle，`playing` 无只读门；而 `beat_viewport` 的行为取决于它（`interface_viewport.cpp:909`） | visible |

## 四、可见性（不确定，两条路都能自圆其说）

| 算子 | 现状 | 倾向 | 争点 | 决定 |
|---|---|---|---|---|
| `model_usage` | visible | 转 internal | 与 `phases`/`world_diagnostics`/`viewport_ledger`/`derived_store` 同类成本账，四个兄弟都 internal | internal |
| `appearance` | visible | 转 internal | 交出的是上次装配的原始字节，形状像验收读数 | internal |
| `dump_bones` | visible | 转 internal | `output` 必填落盘、`model` 是 pin，形状就是验收 | internal |
| `discard_candidate_pose` | internal | 转 visible | 用户用 `edit_pose(phase=preview)` 举起候选后需要放下，今天只能靠 `set_frame` 顺手丢 | visible |
| `timeline` | internal | 保持 internal | `max_key_frame` 已在 `set_frame` 的答复里（`frame_family.cpp:44`），独占格只剩 fps | visible |
| `open_session` | internal | 看 `new_project` 怎么处理 | 若 `new_project` 是唯一用户门，`camera_aspect` 就无处可写 | 删 open_session |
| `build_ik_graph` | internal | 保持 internal，改文案 | 但 `edit_writes.cpp:287` 的拒绝语让用户去跑它 | 见第六节 |
| `pixel_of` | internal | 保持 internal | 今天无替代（`pick` 是反方向），但没有也要得着的理由 | internal |
| `keymap` / `window_key` / `window_pointer` | 全 internal | 整组一起定 | 键表 + 真事件是同一层，要么整组 visible 要么整组 internal | visible |

## 五、跨条目的决定

| # | 事项 | 说明 | 决定 |
|---|---|---|---|
| 1 | `ik_takeover` 的流程文案 | `edit_writes.cpp:287` 指导用户跑 `build_ik_graph + ik_takeover + collapse_controllers`；把 `ik_takeover` 转 internal 后这句必须改，否则文档指的是跑不通的路 | 见第六节 |
| 2 | morph 缺一条自己的删除门 | `delete_key` 三个行走了三个门：bone→`motion_delete_key`、camera→`motion_delete_camera_key`、morph→`motion_restore_morph_record`（`edit_writes.cpp:585`）。表一 #4 重复的根因在这里 | 加删除门 |
| 3 | toggle 与 set 混用 | `play_pause` 无参数、`attach_view` 不传参也翻转（`view_writes.cpp:228`），而 `switch_panel`/`render_display`/`set_preview` 是"给目标状态"；`tools/api_doc_prose.md:113` 已为 `set_preview` 写死"never toggles" | play_pause和attach_view 改为必传参数；要注意有界面控件使用它们的 toggle行为，要改为用内置脚本先读当前状态，再改为相反状态 |


## 六、IK 与控制器：理想分工

本节取代表二 #2、#3 与表五 #1，并回答表四里空着的 `build_ik_graph`：删。

### 6.1 诊断：乱在三处"同一件事两个家"

1. "这一帧被 IK 驱动"有两个来源：ik 轨（`motion_sampler.h:43-51`，轨道没有键也算 on）与控制器键的有无（`ik_takeover` 的语义、`scene-editing.md:164`）。代价已经是代码：`collapse_controllers` 必须在折过的帧写一条 off 键、下一帧再恢复（`gizmo_collapse.cpp:356-371`）。
2. 目标值的家由名字临时决定：是骨就写骨键，否则写控制器轨道（`set_controller_value` 的分支）；而"家"又要在别的门里建立与维持（`build_controllers` 造轨道、`set_controller_value` 删同名轨道）。于是"先建还是先写"成了用户必须知道的顺序。
3. 图是骨架已经说过的话的第二份：结构本来是资产的纯函数（PMX IK + 骨名层级），却存成编辑数据里的一段文本；只有文档格那一份进求值（`derived_store.cpp:157`），于是"图建没建好"这个问题才存在。

补一条事实：今天没有"开关 IK"的写门。ik 轨只由 VMD 读进来（`io/vmd_reader.cpp:625-629`），只有 `collapse_controllers` 会为折链去写它（`gizmo_collapse.cpp:195`）。

### 6.2 三个事实

| 事实 | 住哪 | 谁写 | 进撤销/工程文件 |
|---|---|---|---|
| 链（目标骨、链上诸骨、限位、极向量、两个控制器的捕获位置） | 派生存储，按资产身份做键，按需算 | 没人写 | 不进 |
| 开关（这一帧这条链驱不驱动） | 编辑数据，ik 轨（VMD 0x20 记录，原样往返） | 一个写门 | 进 |
| 值（目标、极向量） | 编辑数据：骨型链 = 那根骨的骨键，合成链 = 它自己轨道上的一帧 | 同一个写门 | 进 |

开关与值是同一个记录 `(chain, frame)`、一个写门；序列化出去才分成"骨键 + IK 记录"。骨型链的目标就是那根骨自己的键——同一个格被读两次，不是第二个来源。

### 6.3 三条算子

| 算子 | 形状 | 写 | 语义 |
|---|---|---|---|
| `ik_chains` | (model?) | 无 | 这个模型的链：名字、目标骨或合成目标、链上诸骨、极向量、目标值住在哪、哪些帧带键、这一帧驱不驱动。取代 `ik_graph` 与 `controller_value` |
| `ik_key` | (chain, frame, driven?, goal?, pole?) | 编辑数据 | 命名至少一个；省略的格保留这一帧现在显示的值。`driven=true` 就是今天的"接管"；`driven=false` 就是关；`goal`/`pole` 给世界坐标，层内换算到它那个家（换算点只有 `controller_world_point` 一处） |
| `ik_collapse` | (model?) | 编辑数据 | 读派生链，把 folded 帧的 `driven=false` 写进同一步；不再需要"让步 + 恢复"那套 |

删键不给专名：`row_model` 里每条链出两行（目标与开关），`select_key` / `delete_key` / `keypose` / `properties` 按行工作。用户的模型只有一句话：这个模型有几条链，每条链在某一帧驱不驱动、目标在哪。

### 6.4 消失的七条

| 删掉 | 职责去了哪 |
|---|---|
| `build_ik_graph` | 链派生进 `ik_chains`；不再有用户可见的 "缓存格" |
| `build_controllers` | 同上：链与两个控制器的捕获位置都是派生，`ik_key` 第一次写值时按派生结果建轨道 |
| `ik_takeover` | `ik_key(chain, frame, driven=true)`，且不再顺带写骨键 |
| `set_controller_value` | `ik_key` |
| `controller_value` | `ik_chains` 的一行 |
| `ik_graph` | `ik_chains` |
| `collapse_controllers` | 保留，改名 `ik_collapse`，读派生、写一步 |

`edit_writes.cpp:287` 那句"fold this segment into pure FK (build_ik_graph + ik_takeover + collapse_controllers)"随之改成"这条链这一帧由 IK 驱动，先 `ik_key(chain, frame, driven=false)` 再写，或 `ik_collapse`"。

### 6.5 三条不变量

1. 派生不进门：凡是资产能算出来的，没有写算子、没有撤销项、没有工程文件成员。"建没建好"在类型上不存在。
2. 一处事实一处来源：`driven` 只住 ik 轨，`goal` 只住它那个家；"有键=被驱动"这条第二判据删掉之后，`IkSwitchConcession` 那套同步机制随之消失。
3. 名字不暴露家：调用者永远说 chain；是不是骨、写进骨键还是轨道，是这一层的事，`ik_chains` 只把答案念出来。

### 6.6 落地顺序

1. `ik_chains`（今天 `ik_plan_controllers` + `ik_derive_constraints` 的结果直接端出来，不写值）与 `ik_key`（先只做开关，新增 ik 轨写入器）。`ik_takeover` / `set_controller_value` 退场。
2. `row_model` 出链行，`delete_key` / `keypose` / `properties` 认它们；删 IK 专用的删除路径。
3. 图搬出编辑数据：删 graph 格与工程文件成员、删两条 `build_*`；`ik_collapse` 改读派生（按需派生已经在 `model_graphs.cpp:52-66`）。
4. 删 `ik_graph` / `controller_value`。
5. 删"有键=被驱动"与让步机制。

### 6.7 两处还要拍板

1. 手写/修正图的家：理想是资产 sidecar（跟 `.pmx` 走、跟资产缓存一起读），因为一段 graph 文本是结构事实的第二份。退一步是编辑数据里存"链覆盖"（增删链、改极向量捕获位置），不是整段文本。本期不做，见 spec 的 Out of Scope。
2. 骨型目标的语义代价：`driven` 只住 ik 轨之后，"给 IK 骨写骨键"不再等于"接管这一帧"。导出到 MMD 是两份记录（0x20 与骨键），行为应当一致，但这动的是与 MMD 的语义对齐，要在真实 MMD 上验一次（`docs/agents/mmd-harness.md`）。
