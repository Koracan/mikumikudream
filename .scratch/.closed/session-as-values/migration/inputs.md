# 输入的迁移账本

这份表是票 02、03、07 的唯一账本：会话上每一个读写编辑数据与视图的点、每一条算子今天的可写面与它的新可写面，各占一行，每一行都有归属批次。

表按目录分三节：会话层（`src/session/**`）、算子层（`src/operators/**` 与散在别处的算子装配）、前端（`src/gui`、`src/cli`、`src/control`、`src/python_scripts`、`mcp`、`tools`、`scripts`）。同一格只在一节里落行，落在它文件所在的那一节；两节交叉的地方写「见另一节」。

新写法只有这几种：读编辑数据、写编辑数据（经写门，纯函数从旧值与一次编辑造出新值）、读视图、写视图、删除（写明为什么没有替代）、派生值（写明进派生存储、读哪个键）、按名字发起一次算子调用、读算子答案。

归属批次：02 两份输入与写门、撤销史、存盘点；03 算子层与前端；04 派生键与作用域收尾；05 世界成为资源；07 声明那一格换成 writes；08 实时预览拍化；09 渲染帧与诊断；10 删旧路。

## 本表不收什么

- 镜像：同一份编辑数据在会话上再放一份可写的副本，两边靠写点对齐。两份字节就有两个身份，键从此不可信。
- 写完再重算哈希：哈希随构造生成；改完再补一次哈希是把一致性交回给纪律。
- 临时 accessor：为了让旧调用点编译得过而开的一条可变通路，它只是把删除推迟到下一批。
- using 别名：给旧名字换一个拼法，读者以为搬完了，写的还是同一格。
- 转发函数：把一次读或一次写原样转给另一格，账本上就多出一行看不出写了什么的位置。

这五种都是中间形态：它们让「这一次调用写的是哪一份输入」重新变成要靠人记得的问题。

## 一、会话层

### 批 02：会话层的两份输入与写门、撤销史、存盘点

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/timeline.h:920 scene_` | 一个 `Scene scene_` 成员；`scene()` 交 const 引用，`scene_for_write_back()` 交可变引用，两者是同一份字节 | 读编辑数据：`scene()` 改为读编辑数据的根，叶子按事实分（每份模型的动作、静态变换与形态权重、约束图、顺序、物理档、镜头轨、工程其它段） | 02 |
| `src/session/timeline.h:711 scene()` | 交 `const Scene &`，全部读数（装配、行模型、摘要、导出、判词）都从这里读 | 读编辑数据：读编辑数据的根，一次读拿到的是不可变值 | 02 |
| `src/session/timeline.h:748 scene_for_write_back()` | `return scene_;`；`load_motion_into`、`edit_seam` 的七条门、`session_borrow`、`timeline_collapse` 都拿它直接改 | 删除：一次写是写门的纯函数，从旧值与一次编辑造出新值；把可变场景交出去这条路没有替代 | 02 |
| `src/session/timeline_edit.cpp:400 TimelineSession::append_model` | `scene_.models.push_back(...)` 之后 `model_edit_versions_.push_back(0)`，再 `install_the_graph_the_request_named(landed)`；图装不上时两处 `pop_back` 一起退 | 写编辑数据：顺序叶与那份模型自己的叶（含它那一格图）由一次写门调用造出新值，失败时旧值原样返回 | 02 |
| `src/session/timeline_edit.cpp:538 TimelineSession::remove_the_model` | 从 `project_.models`、`ik_graphs_`、`scene_.models`、`model_edit_versions_` 各 `erase` 一处，末尾 `note_edit_data_may_have_changed()` | 写编辑数据：删一份模型是顺序叶与它那几片叶的一次写，交出的 `taken` 就是这一笔的 delta | 02 |
| `src/session/timeline_edit.cpp:579 TimelineSession::restore_the_model` | 按 `taken.index` 往四条向量里 `insert`，再 `set_ik_graph_text(at, ...)` 装回图，`note_edit_data_may_have_changed()` | 写编辑数据：撤销回到旧值本身（旧值还活着），没有"往向量里插回去"这个动作 | 02 |
| `src/session/timeline_edit.cpp:491 TimelineSession::move_the_model` | `move_the_model_slot(from, to)`，`note_edit_data_may_have_changed()`，清 `frame_cache_`/`frames_`/`replay_watermarks_`，`world_frame_ = -1` 或 `world_results_stale_ = true` | 写编辑数据：只写顺序叶；清缓存与世界那几格不是这次写的责任，键变了自然不命中 | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline_edit.cpp:453 TimelineSession::move_the_model_slot` | `move_the_entry` 依次挪 `scene_.models`、`model_edit_versions_`、`ik_graphs_`、`project_.models` 四条并列向量，让它们保持同一序 | 删除：顺序是编辑数据的一叶，一份值里"第几位"由顺序表达，四条并列向量不再存在 | 02 |
| `src/session/timeline_edit.cpp:426 TimelineSession::raise_the_identity_cursor` | `identity_cursor_ = std::max(identity_cursor_, identity)`，只增不减 | 写编辑数据：模型的身份与"下一个号"是工程其它段的一叶，由写门一次造出新值 | 02 |
| `src/session/timeline_edit.cpp:431 TimelineSession::allocate_model_identity` | `raise_the_identity_cursor(identity_cursor_ + 1)` | 写编辑数据：分配号是写门内部的一步，外面读不到"发到几号" | 02 |
| `src/session/timeline.h:925 identity_cursor_` | 会话上一格 `int identity_cursor_ = 0`，`append_model` 与 `restore_the_model` 都读它 | 删除：号随编辑数据走，会话上不再有一个可读的分配游标 | 02 |
| `src/session/timeline.cpp:627 TimelineSession::load_the_model` | 读文件、`append_model`，然后把 `meta_.model_path` 与 `meta_.model_name` 按刚落下的那一份改写 | 写编辑数据：那份模型的叶一次写；它从哪个文件来写在实例上，读数不另记一份 | 02 |
| `src/session/timeline.cpp:732 TimelineSession::load_motion_into` | `Scene &scene = scene_for_write_back(); target.motion = std::move(staging.motion); target.motion_source = path;` 再 `project_.models[model].motion_source = ...`，末尾 `refresh_after_edit(model)` | 写编辑数据：那份模型的动作叶一次写；工程里那一段跟着同一次写走（它说的是同一份来源） | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline.cpp:824 TimelineSession::load_camera_track` | `scene_.camera_keyframes = std::move(camera_motion.camera_keyframes)`，`camera_source_ = ...`，`scene_.timeline.end = max(...)`，`note_edit_data_may_have_changed()` | 写编辑数据：镜头轨叶一次写；末尾是读出来的派生量，不跟着写 | 02 |
| `src/session/timeline.cpp:394 scene_.timeline.start/end/fps` | 开会话时直接写 `scene_.timeline.start`、`.end`、`.fps` 三格；工程那一路随后又把 `end` 改成 live 值 | 写编辑数据：起始帧与 fps 是编辑数据的一叶；`end` 不在值里，它是全部键与镜头轨算出来的派生量 | 02 |
| `src/session/timeline_edit.cpp:755 TimelineSession::recompute_the_numbers` | 把 `scene_.models[model].motion.max_frame = true_max` 与 `scene_.timeline.end = range.timeline_end_after` 写回场景；`end_pinned_` 为真时跳过末尾那一格 | 派生值：一份动作的末尾与 live 末尾进派生存储，键是那份动作叶与镜头轨叶的投影；场景里不再存 `max_frame` | 02 |
| `src/session/timeline_edit.cpp:694 TimelineSession::recompute_the_range` | 一次调用里做完重算数字、清 `frames_`/`replay_watermarks_`、判这次编辑碰不碰得到世界、清 `frame_cache_`、推 `edit_version_`、必要时 `republish_the_frame` | 删除：编辑之后没有"统一刷新"这一步；写门造出新值，键变了自然不命中 | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline.h:767 TimelineSession::refresh_after_edit` | 编辑之后的统一入口；`load_motion_into`、`delete_model`、`collapse_controllers`、`gizmo fill_range_after_edit`、`note_the_scope_closed` 都调它 | 删除：写门之外没有第二刀，一次写交出新的编辑数据与它这一笔的 delta | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline.h:928 ik_graphs_` 与 `:567 IkGraphSlot` | 一条与 `scene_.models` 并列的向量（每份模型一格：`has`、`graph`、`source`、`origin`），`append`/`remove`/`move` 三处各跟着挪一格，越界读还会把它扩容 | 写编辑数据：图那一格住在编辑数据里，按那份模型的身份走，不按位置；没有一条与场景并列的向量要人跟着对齐 | 02 |
| `src/session/timeline_digest.cpp:456 TimelineSession::set_ik_graph_text` | 解析文本、对账模型，然后 `slot.graph = std::move(graph); slot.has = true; slot.source = source; slot.origin = origin;`，末尾 `note_edit_data_may_have_changed(model)` | 写编辑数据：约束图叶（一份模型一格）一次写，纯函数造出新值 | 02 |
| `src/session/timeline_digest.cpp:492 TimelineSession::clear_ik_graph` | 把 `slot.graph`、`slot.has`、`slot.source`、`slot.origin` 四格清零，`note_edit_data_may_have_changed(model)` | 写编辑数据：删掉那一格是一次写，不是把四格清空 | 02 |
| `src/session/timeline_digest.cpp:420 TimelineSession::slot_at`（非 const） | 读者一越界就 `ik_graphs_.resize(model + 1)`，一次读会改会话的形状 | 删除：读不许扩容，越界按名拒绝，图那一格只由写门添 | 02 |
| `src/session/timeline_digest.cpp:426 TimelineSession::slot_at`（const） | 越界时交一份静态空槽 `kNoSlot`，把"没有"读成一份空图 | 读编辑数据：越界由调用者按名拒绝，不读成一份空槽 | 02 |
| `src/session/timeline_digest.cpp:433 TimelineSession::ik_graph_of` | 交 `&slot.graph`，`slot.has` 为假时交 nullptr | 读编辑数据：那份模型的约束图叶 | 02 |
| `src/session/timeline_digest.cpp:442 TimelineSession::ik_graph_text` | `ik_constraint_graph_to_text(*graph)` 每次现场序列化 | 读编辑数据：文本由叶序列化，序列化一次的结果是那一叶的派生值（键=叶身份） | 02 |
| `src/session/timeline_digest.cpp:438 TimelineSession::ik_graph_source` 与 `:440 ik_graph_origin` | 两格字符串与图并列住在 `IkGraphSlot` 里 | 读编辑数据：来源与来历是图叶自己的两格，写在值里 | 02 |
| `src/session/timeline_ik_graph.cpp:12 TimelineSession::build_ik_graph_from_model` | `EditGesture gesture(undo_stack_, "build-ik-graph")` 开事务，`set_ik_graph_text(...)` 写格，再 `undo_stack_.record(tagged)` | 写编辑数据：一次写门调用造出带新图的新值，它交出的 delta 进宿主那一串撤销史 | 02 |
| `src/session/timeline_ik_graph.cpp:99 TimelineSession::derive_the_ik_graph_for` | 当前模型换过去时那一格空就 `set_ik_graph_text(...)` 填上，"派生不是一次编辑"靠日志那一句说 | 写编辑数据：空的图那一格由写门补上，这一笔的 delta 为空（不进撤销史），于是"不是一次编辑"由值说 | 02 |
| `src/session/timeline_controllers.cpp:38 TimelineSession::build_controllers_from_model` | `EditGesture gesture(undo_stack_, "build-controllers")`，写图，`undo_stack_.record(delta)` | 写编辑数据：一次写门调用，delta 进宿主那一串 | 02 |
| `src/session/timeline_collapse.cpp:174 TimelineSession::collapse_controllers_into_plain_fk` | 先在影子 `Scene scratch` 上解一遍，再 `ctx.scene = &scene_for_write_back()` 写进会话，`undo_stack_.record(delta)`，失败时 `apply_controller_key_restore(scene_for_write_back(), ...)` 退回去 | 写编辑数据：一次事务造出新值（骨键与控制器轨同一次写）；影子场景只是这一次写的草稿，不是会话的第二份 | 02 |
| `src/session/timeline.h:548 TimelineSession::note_edit_data_may_have_changed` | `edit_version_++`，点名模型时 `model_edit_versions_[*model]++`；二十处调用点各自记得叫它 | 删除：身份是内容哈希、随构造生成，没有需要人记得推进的号 | 02 |
| `src/session/timeline.h:556 TimelineSession::edit_version` | 交合并的 `edit_version_`；帧缓存、行模型、画面版本、世界判词都拿它当键的一半 | 删除：同一个问题由编辑数据的身份回答 | 02 |
| `src/session/timeline.h:558 TimelineSession::edit_version_of` | 交一份模型自己的号，`the_models_whose_pose_moved` 与帧缓存的逐模型键读它 | 删除：逐模型的"变了没有"由那份模型自己的叶身份回答 | 02 |
| `src/session/timeline.h:562 TimelineSession::model_edit_versions` | 交整条 `model_edit_versions_` 向量（按场景序） | 删除：没有一条要人跟着模型列表挪的号 | 02 |
| `src/session/timeline.h:929 undo_stack_` | 会话成员 `EditStack undo_stack_`；`open()` 里 `clear()`，`switch_profile` 把它留下并在日志里报深度 | 按决定保留：撤销史仍是会话上那一串带游标的旧值（ADR 0054:26：`手上的值就是游标站着的那一格`跨两个持有者维护不了，搬出去的只有派生存储） | 02（按决定保留） |
| `src/session/timeline.h:750 TimelineSession::undo_stack()` | 交 `EditStack &`；`borrow_session_for_operator` 与 `edit_seam` 的七条门把它塞进借条的 `journal` | 按决定保留：`undo_stack()` 交的是这一串本身；借条上没有撤销史那一格（`ctx.journal` 零命中），一笔编辑的 delta 由写门交给会话 | 02（按决定保留） |
| `src/session/timeline.h:752 undo_depth` 与 `:753 undo_cursor` | `undo_stack_.depth()` 与 `undo_stack_.cursor()`；状态读数与每次答案都印这两格 | 按决定保留：深度与游标读的是会话上这一串（ADR 0054:26） | 02（按决定保留） |
| `src/session/timeline.h:754 undo_top_serialized` 与 `:755 undo_record_calls`、`:756 undo_dangling_deltas` | 栈顶那一条 delta 序列化成文本，另有两格计数答"记了几笔、有几笔没进事务"；存盘前后读它们证明一个字节没变 | 按决定保留：栈顶与两格计数是这一串自己的读数，仍旧服务存盘前后那三格证明 | 02（按决定保留） |
| `src/session/undo.h:20 class EditStack : public EditJournal` | 一个带 `entries_`、`cursor_`、`gesture_open_`、`pending_` 的对象，由会话持有 | 按决定保留：`EditStack` 仍是带 `entries_/cursor_/gesture_open_/pending_` 的那个对象（ADR 0054:26） | 02（按决定保留） |
| `src/session/undo.cpp:170 EditStack::begin_gesture` | 开一层事务，`gesture_open_ = true`，记 `gesture_label_`；`nested_gestures_` 记嵌套 | 按决定保留：一笔手势的边界仍由 `begin_gesture`/`end_gesture` 这一对开合 | 02（按决定保留） |
| `src/session/undo.cpp:187 EditStack::end_gesture` | 收事务，把 `pending_` 折成一条 `UndoEntry` 压进 `entries_`，游标跟到栈顶 | 按决定保留：收事务时把 `pending_` 折成一条 `UndoEntry`，值是那一刻的整份编辑数据，游标跟到栈顶 | 02（按决定保留） |
| `src/session/undo.cpp:208 EditStack::record` | `record_calls_++`；不在事务里时 `dangling_deltas_++` 并记下问题，在事务里就并进 `pending_` | 按决定保留：delta 由写门在事务里记进 `pending_`；不在事务里时仍计为 dangling（那条纪律没放松） | 02（按决定保留） |
| `src/session/undo.cpp:242 EditStack::set_cursor` 与 `:244 clear` | 游标按 `entries_.size()` 夹取；`open()` 调 `clear()` 兑现"打开一份工程没有撤销史" | 按决定保留：游标按 `entries_.size()` 夹取；`open()` 仍调 `clear()`（打开一份工程没有撤销史） | 02（按决定保留） |
| `src/session/timeline_edit.cpp:113 TimelineSession::redo_or_undo` | 读 `undo_stack_.entry_above/below`，按 delta 种类逐条恢复（模型进出、挪位、图、控制器轨、IK 开关、形态键、镜头键、骨键），成功时 `undo_stack_.set_cursor(...)` | 按决定保留：撤销回到那一串里的旧值（整份落回，不是逐 delta 重放），delta 只留作这一笔点了谁 | 02（按决定保留） |
| `src/session/timeline.h:761 undo` 与 `:762 redo` | `redo_or_undo(true/false, model)`，交一份 `UndoOutcome` | 按决定保留：`undo`/`redo` 是这一串上的两个移动，交一份 `UndoOutcome`（落到哪一份模型由值算） | 02（按决定保留） |
| `src/session/project_layer.h:57 ProjectLayer::save_point_edit_version` | 存盘点是一格 `long long save_point_edit_version_`，与 `edit_version_` 比大小 | 读编辑数据：存盘点是一份编辑数据值，脏是它与当前值的身份不相等 | 02 |
| `src/session/project_layer.h:58 ProjectLayer::note_the_save_point` | 存盘之后写一格号；`app_session_load.cpp:124/163/430/464/576` 与 `app_session_readings.cpp:322` 五处调它 | 写编辑数据：存盘点换成一份值（存盘那一刻的那一份），没有号可写 | 02 |
| `src/session/app_session.cpp:706 AppSession::make_the_state` 的 dirty | `state.dirty = edit_version() != save_point_edit_version()` | 读编辑数据：拿当前值的身份与存盘点的身份比，比的是两份值 | 02 |
| `src/session/timeline.h:916 request_` | 一整份 `TimelineRequest` 住在会话上（起止帧、profile、substeps、frame_cache、preview、四条路径、aspect），`open()` 里还被工程文件覆写几格 | 删除：一次会话的输入由编辑数据（起止帧、物理档、帧缓存开关）与视图承载；路径只是那一次装载调用读的文件 | 02 |
| `src/session/timeline.h:695 TimelineSession::cache_enabled` 与 `:744 camera_aspect` | 两格都从 `request_` 读：帧缓存开不开是会话的一格，宽高比也随会话活一生 | 删除：帧缓存是派生存储自己的事；宽高比随调用进来（像素那一对是现场），两者都不占输入一格 | 02 |
| `src/session/timeline.h:918 end_pinned_` | 一格里钉住末尾，`load_camera_track` 与 `recompute_the_numbers` 都读它 | 写编辑数据：钉住的末尾写在编辑数据里，它是时间轴跨度的一部分 | 02 |
| `src/session/timeline.h:932 project_` | 会话成员 `ProjectDocument project_`：`open()` 里 `project_read` 装进来，`load_motion_into` 改一段，`remove/restore/move` 增删挪，`save_project` 抄一份再 `fill_project_document` | 写编辑数据：工程其它段与每份模型那一段各是一片叶，装载那一次调用造出带它的新值；存盘读它 | 02 |
| `src/session/timeline.h:923 camera_source_` | 一格字符串：这份镜头轨是从哪个文件来的；`open()` 与 `load_camera_track` 写它 | 写编辑数据：来源是镜头轨叶自己的一格 | 02 |
| `src/session/timeline_edit.cpp:796 TimelineSession::fill_project_document` | 把 `scene_` 与 `meta_` 抄进一份 `ProjectDocument`：模型数、每份的变换/动作/图、镜头轨、重力、viewport 那一格（含 `display_frame_`）、session 三格 | 读编辑数据：文档是具名清单的组合（叶子按事实取），不是把值抄进另一份结构 | 02 |
| `src/session/timeline_edit.cpp:834 TimelineSession::save_project` | `ProjectDocument doc = project_; fill_project_document(path, model, &doc);` 再写字节，前后读撤销栈三格证明没动 | 按决定保留：存盘前后仍读栈三格证明一个字节没动（同一串，同一读数）；本行主体（文档由值组合）已落地 | 02（按决定保留） |
| `src/session/timeline_edit.cpp:907 TimelineSession::write_motion_bytes` 与 `:927 write_camera_bytes` | 前者从 `scene_.models[model]` 现场 `reproduce_motion` 出 VMD 字节，后者从 `scene_.camera_keyframes` 逐条 `to_vmd_camera_key` | 读编辑数据：那份模型的动作叶与场景的镜头轨叶各编码成字节 | 02 |
| `src/session/timeline_edit.cpp:945 TimelineSession::model_reference` 与 `:953 project_evidence` | 前者先读 `project_.models[index].reference`、没有工程时读 `scene_.models[index].source_path`（两处来源按工程优先排）；后者把 `project_`、`request_`、`project_record_end_`、图与动作拼成一份证据 | 读编辑数据：来源只有一处（写在实例上）；证据是那几片叶的投影 | 02 |
| `src/session/timeline.h:819 TimelineSession::from_project` 与 `:822 project_format`、`:823 project_record_end`、`:824 project_frame` | 四格都从会话的工程状态读：`request_.project_load_path` 非空、`project_.format`、`project_record_end_`、`project_.viewport.frame` | 删除：工程在不在值里回答第一格；格式与记录末尾是文档自己的字段；工程里那个游标是视图的游标 | 02 |
| `src/session/timeline.h:939 display_frame_` | 一格 `int display_frame_ = -1`；唯一写点是 `stand_on`，`go_to`、`advance`、`step_frame`、装配、读数都从它读 | 写视图：游标是视图的一格，写它只有一条门 | 02 |
| `src/session/timeline_gesture.cpp:60 TimelineSession::stand_on` | `display_frame_ = frame;` 之后 `if (moved) drop_the_gesture();` —— 换帧顺手丢候选 | 写视图：一次写把游标换成新帧；候选自带帧号，帧号对不上它自然失效 | 02 |
| `src/session/timeline.cpp:1033 TimelineSession::go_to` | 交 `const TimelineFrameSample &`，样本住在会话的 `scratch_` 上；里面先 `stand_on(frame)`，再问帧缓存、再 `seek_world` | 写视图：游标那一格写一次；这一帧的答案由派生存储按键取，返回一份值 | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline.h:980 gesture_` | 会话成员 `GestureOverride gesture_`；`put_the_gesture` 写它，`run_the_ik_half`、`scene_camera_only`、帧缓存判词、`note_the_frame_as_reached` 都读它 | 写视图：候选自带帧号与模型号，是视图的一格，帧号对不上即失效 | 02 |
| `src/session/timeline.h:983 gesture_version_` | 一格计数，`put_the_gesture` 里 `gesture_version_++`；帧缓存判词与"驻留状态还成不成立"都读它 | 删除：视图的身份是内容哈希，没有第二个号说"候选换过没有" | 02 |
| `src/session/timeline.h:661 has_gesture_override` 与 `:662 gesture_override` | 两个读者：一个交布尔，一个交 `const GestureOverride &` | 读视图：候选那一格在不在、是什么，读的是视图里同一格 | 02 |
| `src/session/timeline.h:655 TimelineSession::set_gesture_override` | 转发到 `put_the_gesture`（`timeline_gesture.cpp:55`），八个调用点各自造一份候选再交给它 | 写视图：一次写把候选换掉，纯函数造出新的视图值 | 02 |
| `src/session/timeline.h:658 TimelineSession::clear_gesture_override` | `drop_the_gesture()` 之后 `republish_the_frame(display_frame_)` —— 清候选顺手把这一帧再算一遍 | 写视图：把候选那一格去掉就是一次写；画面是按键取的派生值，没有"再发布"这一刀 | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline.h:874 drop_the_gesture` | 在 `stand_on` 与 `clear_gesture_override` 里调 `put_the_gesture(GestureOverride{})` | 删除：没有"丢"这个动作，失效由帧号对不上说 | 10（删旧路：会话上那些收敛全删） |
| `src/session/timeline.h:903 put_the_gesture` | 写 `gesture_`、`gesture_version_++`，再把候选推给求值器 `evaluator_->set_gesture_override(...)` —— 一次写改两处 | 写视图：唯一写点，纯函数从旧视图造出带新候选的新值；求值读的是传进来的视图 | 02 |
| `src/session/timeline.cpp:955 TimelineSession::camera_at` | 附着着或编辑器相机没启用时交 `scene_camera_only(frame)`，否则现场把 `EditorCamera` 换算成 `CameraParameters` | 读视图：这一帧的取景由视图的视角附着那一格与编辑数据的镜头轨叶回答 | 02 |
| `src/session/timeline.h:926 editor_camera_` | 会话成员 `EditorCamera editor_camera_`；`open()` 里重置成 `EditorCamera{}`，三步轨道手势与取消附着都写它 | 写视图：编辑器相机那六个数是视图的一格 | 02 |
| `src/session/timeline.h:728 TimelineSession::set_editor_camera` | `editor_camera_ = editor;` —— 轨道、平移、推拉三步都经它写 | 写视图：一次写换掉编辑器相机那一格 | 02 |
| `src/session/timeline.cpp:965 TimelineSession::hand_the_view_back_to_the_editor_camera` | 从 `scene_camera_only(frame)` 造一份 `EditorCamera`、`editor.active = true` 写回，再把候选的相机那一格清掉 | 写视图：取消附着那一下把取景种进编辑器相机那一格，同一次写里去掉候选的相机格 | 02 |
| `src/session/timeline.h:737 TimelineSession::scene_camera_only` | 先看候选的相机格（帧号相等才算），否则 `scene_camera_at(scene_.camera_keyframes, camera_source_, frame)` | 读视图：候选那一格在视图里；这一帧的镜头轨由编辑数据的镜头轨叶回答，两处都是 const | 02 |
| `src/session/timeline.h:927 view_attachment_` 与 `:732 the_view_is_attached` | 会话上一格 `std::function<bool()> view_attachment_`，读的是机器层的一个布尔；空读者按关着算 | 删除：附着是视图里的一个布尔（宿主写它），会话不留一个读者函数 | 02 |
| `src/session/gizmo_session.h:550 selection_` | `GizmoSelection selection_`：模型下标、骨下标组、控制器名、形态名组、相机布尔，全在拾取会话上 | 写视图：选择是视图的一格（身份是名字，带模型号） | 02 |
| `src/session/gizmo_session_ops.cpp:1157 GizmoSession::clear_selection` | `selection_ = GizmoSelection{}` 之后把 `model` 补回去 | 写视图：把选择那一格清空是一次写 | 02 |
| `src/session/gizmo_session_ops.cpp:1163 GizmoSession::stand_on_the_model` | `selection_ = GizmoSelection{}; selection_.model = model;` —— 换模型顺手清选择 | 写视图：当前模型与选择在同一次写里落定 | 02 |
| `src/session/gizmo_session.h:426 GizmoSession::the_current_model_moved_to` | `selection_.model = model;` —— 重排之后只换下标，骨一根不动 | 写视图：重排之后当前模型跟着那一份实例走，是视图的一次写 | 02 |
| `src/session/gizmo_session.cpp:803 select_morph`、`:816 select_camera`、`:1168 select_controller` | 三个入口各调 `selection_.apply_morph/apply_camera/apply_controller` | 写视图：三处都是选择那一格的一次写 | 02 |
| `src/session/gizmo_session.cpp:779 GizmoSelection::apply` 与 `:805 apply_camera` | 按 `SelectMode` 就地改 `bones`/`controller`/`morphs`/`camera` 四格 | 写视图：从旧选择与一次点击造出新选择 | 02 |
| `src/session/gizmo_session.h:226 GizmoSelection` 与 `:438 model_index` | 一个可变结构，`model`、`bones`、`controller`、`morphs`、`camera` 五格，`empty()`/`main()`/`main_morph()` 三个读者；`model_index()` 就是"当前模型" | 读视图：选择与当前模型都是视图里的值，五个格子在值里 | 02 |
| `src/session/app_session.cpp:556 AppSession::current_model` | 读 `gizmo().model_index()`，与场景的模型数比一次得出 `present` | 读视图：当前模型那一格在视图里，`present` 由场景里那一份模型在不在回答 | 02 |
| `src/session/app_session_edit.cpp:448 AppSession::stand_on_the_model` | 换了模型就 `gizmo().stand_on_the_model(model)`，没换就 `clear_selection()`，再 `follow_the_current_model(model)` | 写视图：换人与清选择是同一次写（当前模型换掉，选择清空） | 02 |
| `src/session/app_session_edit.cpp:460 AppSession::select_model` 与 `:444 select_bone` | 前者判空判越界后 `stand_on_the_model(model)`；后者造一个 `GizmoOp{SelectBone}` 交给 `gizmo().run_op` | 写视图：两处都是视图的一次写（当前模型那一格、骨选择那一格） | 02 |
| `src/session/project_layer.h:16 AppSelectedKey` 与 `:46 select_the_key`、`:72 selected_key_` | 选中的那个键（行身份加帧）住在工程层，算子可读写、不进撤销栈、不进工程文件 | 写视图：选中的键是视图的一格，随同一次写换掉 | 02 |
| `src/session/edit_seam.cpp:173 apply_edit_request` | 拿 `Scene &scene = session.scene_for_write_back()`，填借条（`ctx.scene`、`ctx.active_model`、`ctx.journal`），调 `motion_set_key`/`motion_delete_key`，成功时 `session.note_the_edit(touch)` | 写编辑数据：借条上是 const 编辑数据；写门从旧值与这次编辑造出新值，delta 交给宿主 | 02 |
| `src/session/edit_seam.cpp:228 apply_restore_request` | 同一形状，`ctx.restore = &restore`、`ctx.journal = nullptr`，走 `motion_restore_record` | 写编辑数据：撤销回到旧值，不再经过一条"恢复"算子去改可变场景 | 02 |
| `src/session/edit_seam.cpp:278 apply_morph_edit_request` 与 `:350 apply_morph_restore_request` | 两条都拿 `scene_for_write_back()`，后者用 `ctx.journal = an_edit ? &session.undo_stack() : nullptr` —— 一个布尔决定记不记账 | 写编辑数据：形态权重叶的一次写；写门那次调用的 delta 为空就是不记账，没有布尔 | 02 |
| `src/session/edit_seam.cpp:324 apply_camera_delete_request` 与 `:396 apply_camera_key_request` | 两条都 `ctx.scene = &session.scene_for_write_back()`、`ctx.journal = &undo_stack()`，走 `motion_delete_camera_key` 与 `camera_set_key`，后者成功时再 `note_edit_data_may_have_changed()` | 写编辑数据：镜头轨叶的一次写 | 02 |
| `src/session/edit_seam.cpp:429 apply_takeover_request` | `ctx.scene = &session.scene_for_write_back()`、`ctx.ik_graph = session.ik_graph_for_write_back(...)` —— 借条上带一份可写图 | 写编辑数据：控制器键叶与 IK 开关叶的一次写 | 02 |
| `src/session/timeline.h:577 TimelineSession::ik_graph_for_write_back` | 交 `&slot_at(model).graph`，让算子直接改图 | 删除：借条上没有可写图，写图是一次写门调用 | 02 |
| `src/session/session_borrow.cpp:12 borrow_session_for_operator` | 先摆 `ctx.scene_read = &session.scene()`；算子不是只读时再摆 `ctx.scene = &session.scene_for_write_back()`、`ctx.ik_graph = session.ik_graph_for_write_back(...)`、`ctx.journal = &session.undo_stack()` | 删除：借条上只有 const 编辑数据、const 视图与派生存储的引用；写的那一半由可写面那一组声明，写门另开一条路 | 02 |
| `src/session/timeline_edit.cpp:640 TimelineSession::write_the_asked_edit` | 找到带这根骨的模型，造一份 `EditRequest`，`apply_edit_request`，`edit_records_written_++`，`refresh_after_edit(model)` | 写编辑数据：一次写门调用；没有"写完之后再刷一遍" | 10（删旧路：会话上那些收敛全删） |
| `src/session/app_session.cpp:747 begin_an_edit_gesture` 与 `:761 end_an_edit_gesture` | `++edit_gestures_`；最外层时 `timeline.undo_stack().begin_gesture(operator_name)`，并用 `the_gesture_is_ours_` 记"这一层是不是我们开的"，收尾时才 `end_gesture()` | 按决定保留：事务的边界仍在会话上，`begin_an_edit_gesture`/`end_an_edit_gesture` 开合一次调用那一层，嵌套由 `the_gesture_is_ours_` 记 | 02（按决定保留） |
| `src/session/timeline.h:638 TimelineSession::note_the_edit` 与 `:640 note_the_camera_track_edit` | 前者把一份 `PhysicsEditTouch` 存进 `the_edit_being_refreshed_`，等下一次刷新消费；后者造 `scene_camera=true` 的同一份注记 | 删除：写门知道它写了哪几片叶，没有一张注记要在两次调用之间活着 | 02 |
| `src/session/timeline.h:743 camera_keyframes` | `scene_.camera_keyframes.size()` | 读编辑数据：镜头轨叶的键数 | 02 |
| `src/session/timeline.h:777 motion_end` 与 `:780 timeline_end` | 读 `scene_.models[model].motion.max_frame` 与 `scene_.timeline.end` 两格存着的数 | 派生值：两个末尾都进派生存储，键是那份动作叶与镜头轨叶的投影 | 02 |
| `src/session/timeline_edit.cpp:615 true_max_key_frame`、`:621 camera_track_max_frame`、`:628 live_end_frame` | 三个现场遍历，前者把镜头轨的末尾混进一份模型的末尾里 | 派生值：进派生存储，键分别是那份动作叶、镜头轨叶、以及两者合起来的投影 | 02 |
| `src/session/timeline.cpp:867 scene_bone_keys` 与 `:874 scene_morph_keys` | 遍历 `scene_.models` 数键，答"这份工程有多少键" | 读编辑数据：那几片动作叶的计数 | 02 |
| `src/session/timeline_edit.cpp:483 model_order`、`:469 index_of_the_model`、`:477 model_identity_cell` | 三个都遍历 `scene_.models`：拼一串身份、按身份线性找位置、拼一格身份文本 | 读编辑数据：顺序叶（身份按位置序） | 02 |
| `src/session/timeline_edit.cpp:682 TimelineSession::follow_the_current_model` | 换模型时重算数字，`range.changed` 时 `world_results_stale_ = true`，游标越界就 `stand_on(end)` | 读编辑数据：换模型不写任何输入；末尾与游标各自读它们自己的那一格 | 02 |

本批 101 行。


### 批 03：算子层与前端

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/session_rows.cpp:69 run_state` | 调 `session.state()` 交一份快照，读数与动作都走这一个入口 | 读编辑数据：一次调用的读数从 const 的编辑数据与 const 的视图取，不向会话要一份快照 | 03 |
| `src/session/session_rows.cpp:281 run_set_frame` | 转给 `AppSession::set_frame`，里面 `timeline_session().go_to(frame)` | 写视图：显式移动帧那一条算子写游标那一格 | 03 |
| `src/session/session_rows.cpp:303 run_select_bone`、`:327 run_pick`、`:338 run_select_model` | 三条都转给 `AppSession::select_bone/select_model/pick`，选择落在拾取会话上 | 写视图：三条算子写选择与当前模型那两格 | 03 |
| `src/session/session_rows.cpp:644 run_undo` 与 `:649 run_redo` | 转给 `AppSession::undo/redo`，答案里读撤销栈的深度、游标、栈顶 | 写编辑数据：撤销回到宿主那一串里的旧值，答案报落到哪一份模型 | 03 |
| `src/session/session_rows.cpp:654 run_set_preview` | 转给 `AppSession::set_preview`，里面 `the_preview_is_now` 同时改 `preview_` 与 `world_policy_` | 写视图：预览起点是视图的一格，世界跟着它的键换 | 03 |
| `src/session/session_rows.cpp` 的 `run_discard_candidate_pose`、`run_step_frame` | 前者转给 `discard_candidate_pose`（清候选再重发布这一帧），后者转给 `step_frame`（`go_to` 并夹到 live range） | 写视图：两条各写视图的一格（候选那一格、游标那一格） | 03 |
| `src/session/reading_operators.cpp:23 run_timeline` | 读 `session.session_generation()` 与 `timeline_end()` 拼一条读数 | 派生值：层号与末尾是诊断读数，键是宿主事实与编辑数据的投影 | 03 |
| `src/session/app_session.h:840 views_` 与 `src/session/app_session_view.cpp:795 AppSession::switch_panel` | 四个面板布尔住在会话上，`switch_panel` 取 `the_panel_cell(&views_, panel)` 就地改 | 删除：面板显隐与滚动位置属于窗口，会话不再有这一格 | 03 |
| `src/session/app_session.h:843 display_`、`:844 overlay_` 与 `src/session/app_session_view.cpp:813 AppSession::render_display` | 一份 `DisplayOptions` 与叠加层布尔住在会话上，`render_display` 一次写两格 | 删除：显示开关属于窗口；画不画那一层由窗口在画的那一处决定 | 03 |
| `src/session/app_session.h:828 render_device_`、`:829 the_device_was_asked_` 与 `AppSession::the_render_device` | 第一次有人读时问一次设备，答案落进一格并记住 | 派生值：这一跑用哪个渲染器是宿主事实，进诊断读数，不进任何键 | 03 |
| `src/session/app_session.h:834 nav_drag_` | 一次导航拖拽的按钮与上一个像素留在会话上（`ViewNavigationDrag`） | 删除：指针现场属于窗口，随调用进来 | 03 |
| `src/session/gizmo_session.h:551 transform_` | 这一次手势的变换留在拾取会话上，按下写它、拖动改它、松手读它 | 删除：一次手势的中间量随调用走，会话不留一格 | 03 |
| `src/session/gizmo_session.h:553 drag_start_`、`:554 drag_parent_world_`、`:555 drag_bones_`、`:556 drag_main_`、`:557 drag_controller_` | 按下那一刻的起点、父骨世界旋转与那一组骨（或那一个控制器）留在会话上，整条手势不变 | 删除：同一件事随那一条手势的调用传进来 | 03 |
| `src/session/gizmo_session.h:565 drag_spec_`、`:566 drag_armed_`、`:567 grab_spec_`、`:568 grab_mode_`、`:569 grab_armed_`、`:570 dragging_` | 六格手势状态机：装没装、抓没抓、拖没拖 | 删除：没有常驻手势对象，一次调用自己带着它的模式 | 03 |
| `src/session/gizmo_session.h:564 gesture_group_`、`:577 candidate_seed_bone_`、`:578 candidate_seed_pose_sha256_`、`:579 candidate_seed_bone_world_` | 最近一帧的候选与按下那一刻的姿态留着，好让松手那一拍报出 before/after | 删除：before 读编辑数据、after 读写门交出的新值，没有要留的种子 | 03 |
| `src/session/gizmo_session.h:541 site_` | 每个指针入口把像素那一对落到会话一格，内部只读这一格 | 删除：像素那一对随调用进来，不占会话一格 | 03 |
| `src/session/gizmo_session.h:539 request_` | 一整份 `GizmoSessionRequest`（起止帧、profile、preview、ik_graph_path、upload_evidence）住在拾取会话上 | 删除：起止帧与预览是输入，`upload_evidence` 是这一次调用的事，都不住在会话上 | 03 |
| `src/session/gizmo_session.h:549 evaluated_frame_` | 一格"这一帧算过了没有"，`evaluate_at` 命中就不推世界 | 删除：算过没有是派生存储的命中，不是会话的一格 | 03 |
| `src/session/gizmo_session.h:543 the_operator_session_`、`:546 playback_runs_`、`:548 overlay_on_` | 三个读者留在会话上：借条那一个会话、播放那一格、叠加层开关 | 删除：三个读者随调用进来，会话不留第二份 | 03 |
| `src/session/app_session.cpp:549 AppSession::begin` 与 `:784 AppSession::finish` | 一次调用在 `finish` 里落 `carried_` 的七格（generation、door_scope、notes、log_line、status、message、file_path） | 派生值：这一次调用的账进诊断读数，键是这一次调用 | 03 |
| `src/session/gizmo_run.cpp` 的 `GizmoRun` 与 `gizmo_run_json` | 一次无窗口的拾取跑把每一步、每一份读数攒进一份结构再序列化 | 派生值：一次跑的账进诊断读数，答案本体只留值 | 03 |

本批 21 行：已迁 11 / 未迁 10（票 03 第三遍重数）。


### 批 04：派生键与作用域收尾

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/timeline.h:936 frame_cache_` | 会话成员 `FrameCache frame_cache_`：`remember` 写、`find` 读，编辑之后由 `recompute_the_range` 清 | 派生值：帧缓存进派生存储，键是帧号加编辑数据的投影加世界键 | 04 |
| `src/session/timeline.h:937 frames_` | 一格 `std::map<FrameIndex, TimelineFrameState>`，`note_the_frame_as_reached` 写它，`go_to` 拿它自证"同一帧第二次到达字节一样" | 派生值：一帧的记号进派生存储，键同帧缓存那一把 | 04 |
| `src/session/timeline.h:947 cache_` | 会话成员 `mutable SessionCache cache_`：状态快照、行模型、装配、两份摘要、产物证据全在里面，各按一个号记住 | 派生值：派生存储由宿主唯一持有、随调用传进来，接口只有"按键取值、取不到就算" | 04 |
| `src/session/session_cache.h:31 SessionCache` | 一个带 `state`、`row_model`、`assembly`、`view`、`edit_digest_*`、`product_evidence`、`camera_digest_*` 的结构，另有 `the_world_tail_was_rejected` 一格 | 派生值：同一个存储，键从"版本号"换成两份输入的身份 | 04 |
| `src/session/session_cache.h:75 the_state_still_answers` 与 `:79 hold_the_state` | 拿 `AppStateStamp` 逐格比一遍，比得过就交手里那一份 | 派生值：键是编辑数据的身份与视图的身份，比的是两份值 | 04 |
| `src/session/app_state.h:80 AppStateStamp` | 一张版本戳：会话代、存盘点、模型数、编辑版本、会话序号、手势版本、游标、世界帧、脏、撤销深度与游标、当前模型、选择四格、附着、预览、设备、工程路径，`the_same_version` 逐格比 | 删除：两份输入的身份就是戳，没有第二张要逐格对齐的表 | 04 |
| `src/session/app_session.cpp:606 the_state_stamp`、`:632 state()`、`:643 make_the_state` | 三个函数：拼戳、比戳、拼状态；拼出来的状态落进 `cache().state` 并带一个 `changes` 计数 | 派生值：状态进派生存储，键是编辑数据身份加视图身份；计数那一格不要 | 04 |
| `src/session/app_session_rows.cpp:12 the_row_model_slot` 与 `:27 the_row_model` | 命中条件是 `slot.session_generation`、`slot.edit_version` 与 `holds`，不命中就 `build_row_model(scene())` 并 `++row_model_cursor` | 派生值：行模型进派生存储，键是编辑数据里模型、镜头轨、顺序那几片叶的投影 | 04 |
| `src/session/row_model.cpp:454 build_row_model` | 从 `const Scene &` 拼出整份行模型（镜头一行、每份模型一棵树） | 派生值：纯函数，输入是编辑数据的投影，结果进派生存储 | 04 |
| `src/session/timeline.h:935 evaluator_` | 会话成员 `std::unique_ptr<SkeletonEvaluator>`，驻留状态里有这一帧的结果、姿态通道、候选与"上一次是什么版本" | 派生值：求值结果进派生存储，键是帧号加编辑数据投影加视图身份；驻留那一个对象不再是会话的成员 | 04 |
| `src/session/timeline.h:977 resident_edit_version_`、`:979 resident_model_edit_versions_`、`:984 resident_gesture_version_`、`:905 the_resident_state_holds_this_edit_version` | 三格号加一个写点：驻留状态是按哪一版编辑数据、哪几份模型、哪一版候选做出来的 | 删除：驻留状态不是会话的格，命中与否由键回答 | 04 |
| `src/session/timeline_world.cpp:350 same_frame_conditions` 与 `:359 the_models_whose_pose_moved` | 两份判词：同帧快路径合法的三个条件；哪几份模型的姿态要从驻留状态重算 | 删除：键不等就重算，没有一张判词要说"这一份要不要" | 04 |
| `src/session/timeline_frame_cache.cpp:14 the_frame_cache_beat_key`、`:83 the_model_keys_of_this_beat`、`:52 hold_the_cached_frame`、`:61 remember_the_frame_in_the_cache` | 四步：拼这一拍的键（帧、起始帧、预览、会话序号、编辑版本、逐模型身份与版本）、交回命中那一份、把这一趟算的写进条目 | 派生值：同一把键进派生存储，键是帧号加编辑数据投影加世界键 | 04 |
| `src/session/timeline_digest.cpp:412 edit_digest_key` 与 `:520 edit_digest_now` | 键拼成 `edit_version/models/model_edit_versions` 一串；值是把场景与图序列化再哈希 | 派生值：键就是编辑数据的根哈希，值是同一份哈希 | 04 |
| `src/session/edit_seam.cpp:139 product_evidence_key` 与 `:143 product_evidence_now` | 键是 `edit_digest_key() + "/" + model`；值是把那一份动作编码一遍再哈希 | 派生值：键是那一份模型动作叶的身份，值是编码字节的哈希 | 04 |
| `src/session/timeline.cpp:976 camera_matrix_sha256` | 按宽高比与矩阵对一次 `cache_.the_camera_digest_for`，不命中就现算再记住 | 派生值：键是那一对相机矩阵（宽高比在里面），进派生存储 | 04 |
| `src/session/timeline_digest.cpp:447 ik_graph_sha256` 与 `:503 edit_graph_slot` | 前者每次把图序列化再哈希；后者把每一份模型的图拼成 `graph=<sha>` 一串 | 派生值：键是图叶的身份，`graph=` 那一串是它的投影 | 04 |
| `src/session/timeline_digest.cpp:534 frame_identity`、`:546 frame_identity_cells` 与 `src/session/frame_cells.h:12 TimelineFrameIdentity` | 帧身份拼一串：帧号、起始帧、预览、会话序号、编辑版本、骨数、顶点数 | 派生值：帧身份是帧号加编辑数据身份加世界键，写在派生条目的键里 | 04 |
| `src/session/timeline.h:922 assets_` | 会话成员 `ParsedAssetCache assets_`：`open()` 里清空，同一个文件第二次装进来时命中同一个 `shared_ptr` | 派生值：解析出来的资产进派生存储，键是文件内容哈希 | 04 |
| `src/session/timeline.h:930 carrier_` | 一格 `CarrierVerdict`：装载时算一次"这份动作能不能逐字节写回去"，两个装载口各自写它 | 派生值：判词进派生存储，键是那一份动作叶的身份 | 04 |
| `src/session/project_layer.cpp:19 note_the_generation_moved`、`:79 session_generation_` 与 `src/session/app_session.cpp:626 AppSession::session_generation` | 层号从一张静态表里取下一个号，层内每变一次再取一个；控件靠它认"挂的那一份换了" | 派生值：层号是宿主事实，进诊断读数；它不参与任何键 | 04 |
| `src/session/timeline.h:541 session_sequence_` 与 `src/session/timeline.cpp:158 begin_a_new_session_generation` | 一格会话代，`open()` 与 `switch_profile()` 各 `++` 一次；帧身份、帧缓存键都带它 | 派生值：会话代是派生存储的作用域标记（换会话即换作用域），不写进键 | 04 |
| `src/session/gizmo_session.h:582 gesture_assembly_` | 拾取会话里一份常驻装配，同一对象每一拍原地覆写 | 派生值：装配进派生存储，会话不留一份 | 04 |
| `src/session/app_session_view.cpp:111 assemble_the_scene` 与 `:85 the_picture_version` | 前者把这一对像素照着会话此刻那一版装进 `cache().view`；后者拼一版画面版本（帧、姿态号、世界步数、编辑版本、相机摘要） | 派生值：画面进派生存储，键是帧号加编辑数据投影加姿态加相机 | 04 |
| `src/session/viewport_scene.h:272 ViewportAssembly` 与 `src/session/session_cache.h:19 AppViewport` | 一份常驻装配（逐模型的顶点池、资产几何、上一批实例）与一份画面（帧、宽高、场景） | 派生值：两者都是派生存储里的条目，按帧与姿态取 | 04 |
| `src/session/app_session_view.cpp:73 the_picture_request` | 读 `display_frame()`、`overlay_` 与选择四格拼一份装配请求 | 派生值：装配请求由视图与派生存储组合，键是视图身份 | 04 |
| `src/session/timeline.h:623 frame_state` | 先问帧缓存，不命中再问 `frames_`，都问不到交一份 `present=false` | 派生值：一帧的记号按键取，取不到就是没有 | 04 |

本批 27 行。


### 批 05：世界成为资源

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/timeline.h:933 owned_stepper_` | 会话成员 `std::unique_ptr<PhysicsStepper>`：`open()` 建、`switch_profile` 换、`seek_world` 推、`reset_physics` 重建 | 派生值：世界是派生存储里唯一一份资源，按键取用；位置是它的内部账 | 05 |
| `src/session/timeline.h:934 world_profile_` | 一格 `PhysicsProfile`，`open()` 里定下来，`apply_world_input_injection` 还能改重力与名字 | 读编辑数据：物理档叶，世界那把键的一半（profile、帧率、子步、重力、求解器、阻尼、预滚步数） | 05 |
| `src/session/timeline.h:951 world_policy_` | 一格 `ExportWorldPolicy`：世界从起始帧还是从当前状态开始，`open` 与 `switch_preview` 写它 | 读视图：预览起点是视图的一格；世界策略只是键与路径的一部分 | 05 |
| `src/session/timeline.h:940 world_frame_` | 一格"世界站在哪一帧"；六处写（`open`、`switch_profile`、`move_the_model`、`switch_preview`、`reset_physics`、`seek_world`），十几处读 | 删除：世界的位置是它的内部账，外面说不出它站在哪一帧 | 05 |
| `src/session/timeline.h:941 world_results_stale_` | 一格"世界这一份结果旧了没有"，编辑、重排、换模型、重建各写一次 | 删除：结果旧不旧由两把键相不相等回答 | 05 |
| `src/session/timeline.h:944 the_channel_is_behind_the_picture_` | 一格"画面换过、姿态通道还没跟上"，`republish_the_frame` 与 `continue_the_world_one_beat` 各写它 | 删除：姿态是值，世界读的是传进来的那一份，没有一条通道要追 | 05 |
| `src/session/timeline.h:629 wanted_world_inputs_digest` | 把 profile 与预滚合起来算一枚 `physics_world_digest(resolve_physics_inputs(...), scene_)` | 派生值：物理输入摘要是世界那把键的一半，进派生存储 | 05 |
| `src/session/timeline.h:630 advance_world_policy` | 注入、预滚、`world_policy_.apply(...)`，重建一次就 `rebuild_requests_++` | 派生值：把世界带到某个键（快照回退或重放尾段），交出姿态 | 05 |
| `src/session/timeline.h:837 seek_world` | 按 `world_frame_` 与目标比出起点，两趟循环里 `advance_world_policy`、`evaluator_->evaluate`、`run_the_ik_half`，末尾写 `world_frame_` 与 `world_results_stale_` | 派生值：同一件事换成"把世界带到这个键"，位置不进任何格 | 05 |
| `src/session/timeline.h:840 put_the_world_back` | `owned_stepper_->restore_nearest_snapshot(scene_, target)`，够不着快照就从起始帧重建；写 `world_from_a_snapshot_` 与日志 | 派生值：快照环回退是资源自己的路径，只有导出预览用它 | 05 |
| `src/session/timeline.h:842 apply_world_snapshots` | `owned_stepper_->set_world_snapshots(request_.world_snapshots && world_policy_.starts_over())` | 派生值：快照环的开关由键与预览决定，不由会话一格决定 | 05 |
| `src/session/timeline.h:847 note_the_replayed_frame` | 把每一帧第一次到达时的姿态水印记进 `replay_watermarks_`，快照路径靠它自证 | 派生值：自证由条目自己的门承担，记在那一份姿态旁边 | 05 |
| `src/session/timeline.h:872 apply_seed_preroll` | 从 `world_policy_.start()` 与 `world_profile_` 算预滚，`owned_stepper_->set_seed_preroll(...)` | 派生值：预滚是世界种子的一部分，写在世界那把键里 | 05 |
| `src/session/timeline.h:963 world_from_a_snapshot_` 与 `:966 replay_watermarks_` | 一格布尔加一张水印表：这一棵树是放回快照来的还是重建来的，重放过的每一帧第一次的字节 | 删除：自证降为"这一个条目的门"，两条会话级的账没有替代 | 05 |
| `src/session/timeline.h:649 TimelineSession::switch_preview` | 换 `world_policy_`，清 `frames_` 与 `replay_watermarks_`，切到导出时清帧缓存、`world_frame_ = -1`、`world_results_stale_ = false`，再 `go_to(frame)` | 写视图：只写预览起点那一格；世界跟着键换，没有"切模式顺手清别人状态" | 05 |
| `src/session/timeline.h:650 TimelineSession::reset_physics` | `apply_seed_preroll()`、`request_rebuild(frame, note)`、`evaluator_->evaluate`、写 `world_frame_` 与 `world_results_stale_` | 派生值：世界资源的一次重建，交出这一帧的姿态 | 05 |
| `src/session/timeline.h:626 world_frame()`、`:627 world_starts_over`、`:628 world_policy`、`:685 world_stands_on_the_cursor`、`:687 world_results_are_stale` | 五个读者：世界站在哪一帧、从哪开始、策略是什么、世界在不在游标上、结果旧不旧 | 删除：五个都读世界的位置或它的陈旧，删掉那一格它们没有对象 | 05 |
| `src/session/timeline.h:960 the_edit_being_refreshed_` 与 `:871 the_edit_at_hand_reaches_the_world` | 一次写挂一张 `PhysicsEditTouch`，刷新时 `owned_stepper_->does_this_edit_reach_the_world(scene_, touch, world_frame_)` 答碰不碰得到 | 删除：判词换成两把键比一次；没有一张注记要在两次调用之间活着 | 05 |
| `src/session/timeline.h:986 scratch_` | 一格 `TimelineFrameSample`，`go_to` 与 `advance` 把答案写进去再交引用 | 删除：答案是一份值，不是会话上的一格缓冲 | 05 |
| `src/session/timeline_world.cpp:33 world_start_point_for`、`:47 world_start_point_text`、`src/session/timeline.h:150 WorldRebuildReason`、`:164 ExportWorldPolicy` | 一个枚举、两个文本函数、一个重建理由枚举、一个策略类：都在描述世界从哪开始、为什么重建 | 派生值：世界的路径与它自己的账进诊断读数，键是世界那把键 | 05 |
| `src/session/timeline.h:692 standing_of` | 三种关系：世界算的就是这一帧、缓存答得了这一帧、还没算过 | 派生值：三种关系由键回答，写在诊断读数里 | 05 |

本批 21 行。


### 批 07：按算子组改成 writes

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/session_decls.h` 的 `SessionDecl::readonly` | 一个布尔 `/*readonly=*/`，由"这条算子带哪一半"推出；报告里印这个布尔 | 写编辑数据：这一格从布尔换成可写面的一组取值（空集、只写视图、写编辑数据），它说的正是这一次调用能不能写编辑数据；报告里印这一组 | 07 |
| `src/session/session_decls.cpp:44-152` 读数那一组（`state`、`log`、`evidence`、`appearance`、`model_usage`、`digest`、`ik_graph`、`controller_value`） | 八条都写 `/*readonly=*/true`，借条上只摆 `scene_read` 与 `ik_graph_read` | 读编辑数据：这一组的调用只拿 const 编辑数据、const 视图与派生存储，声明上是空集 | 07 |
| `src/session/session_decls.cpp:292-329` 出口那一组（`export_baked_vmd`、`export_camera`、`dump_bones`） | 三条也写 `/*readonly=*/true`，但它们会写文件 | 读编辑数据：声明上是空集，写文件是外部效果，不是写输入 | 07 |
| `src/session/session_decls.cpp:156-288` 编辑数据那一组（`new_project`、`build_ik_graph`、`build_controllers`、`collapse_controllers`、`add_model`、`move_model`、`open_motion`、`open_camera`、`open_project`、`save_project`、`delete_model`） | 十一条写 `/*readonly=*/false`，靠"不是只读"表达它们会改场景 | 写编辑数据：这一组声明 `{document}`，一次调用交出新的编辑数据与它这一笔的 delta | 07 |
| `src/session/session_decls.cpp:396-547` 写键那一组（`edit_pose`、`edit_morph`、`camera_set_key`、`edit_camera`、`keypose`、`set_controller_value`、`set_key_curve`） | 七条写 `/*readonly=*/false`，走 `scene_for_write_back()` 加借条上的 `journal` | 写编辑数据：这一组声明 `{document}`，写的是动作叶、形态叶、镜头轨叶与控制器键叶 | 07 |
| `src/session/session_decls.cpp:333-390` 与 `:728-811` 视图那一组（`set_frame`、`select_bone`、`pick`、`select_model`、`select_row`、`select_key`、`step_frame`、`discard_candidate_pose`） | 八条写 `/*readonly=*/false` —— 布尔说不清"写游标算不算写" | 写视图：这一组声明 `{view}`，写的是游标、选择、候选那几格 | 07 |
| `src/session/session_decls.cpp:567`、`:656`、`:672`（`set_preview`、`attach_view`、`move_view`） | 三条写 `/*readonly=*/false`；预览起点、视角附着、编辑器相机各住一处 | 写视图：这三条各写视图的一格（预览起点、附着、编辑器相机） | 07 |
| `src/session/session_decls.cpp:605`（`switch_physics`） | 一条写 `/*readonly=*/false`，换物理档等于重装求值器与步进器 | 写编辑数据：这条声明 `{document}`，写的是物理档叶 | 07 |
| `src/session/session_decls.cpp:594`（`reset_physics`） | 一条写 `/*readonly=*/false`，重建世界 | 派生值：这一条声明写的是世界资源（不是输入），一次调用把世界重建一次 | 07 |
| `src/session/session_decls.cpp:551`、`:559`（`undo`、`redo`） | 两条写 `/*readonly=*/false`，走撤销栈的游标 | 写编辑数据：这两条声明 `{document}`，回到宿主那一串里的旧值 | 07 |
| `src/session/session_decls.cpp:581`、`:676`、`:694`（`set_render_device`、`switch_panel`、`render_display`） | 三条写 `/*readonly=*/false`，改的是会话上的设备、面板与显示开关 | 删除：渲染器与面板两格是宿主与窗口的事实，会话上没有替代；显示开关换成视图的一格（见合并裁定第四条） | 07 |

本批 11 行。


### 批 08：实时预览拍化

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/timeline.h:667 TimelineSession::beat_the_gesture` | 世界站在这一帧就 `republish_the_frame(frame)`，不站就 `go_to(frame)`；成功时把 `resident_gesture_version_` 补齐 | 派生值：每拍一次调用，推一次实时预览、拿回一份姿态；候选与它的版本不再是驻留状态的一部分 | 08 |
| `src/session/timeline.h:660 TimelineSession::republish_the_frame` | 世界在这一帧且结果不旧时，`evaluator_->republish_after_physics(scene_, frame, the_models_whose_pose_moved(frame))`、`run_the_ik_half`，候选换过就立 `the_channel_is_behind_the_picture_` | 派生值：姿态按键取（帧号加编辑投影加视图身份），没有"把这一帧再发布一遍"这个动作 | 08 |
| `src/session/timeline.h:622 TimelineSession::advance` | 游标加一格再 `go_to(next)`；越过 live 末尾就写一句失败并交 `scratch_` | 写视图：每拍一次调用推进游标一格（`beat_viewport` 是钟里唯一改视图的那一处） | 08 |
| `src/session/app_session_view.cpp:59 AppSession::resident_world_beat` | 只在 `preview_ == kPreviewRealTime` 时 `continue_the_world_one_beat()`，别的模式下这一句什么都不做 | 派生值：走一拍是一条调用（推预览、装配、画视口、泵事件），没有"常驻拍"要按模式开关 | 08 |
| `src/session/app_session_view.cpp:291 AppSession::the_playback_walks_a_beat` | 播放时 `timeline_session().advance()`，走到末帧就 `note_the_playback(false)` | 写视图：`beat_viewport` 推进游标；走到末帧由钟停下，不写会话的另一格 | 08 |
| `src/session/project_layer.h:66 playing`、`:67 note_the_playback` 与 `src/session/app_session.h:566 playing`、`:567 note_the_playback` | 一格"正在播"住在工程层，拾取会话与两条手势门都拿一个读者问它 | 删除：播放不再是一格正在播，是钟在调 `beat_viewport` | 08 |
| `src/session/gizmo_session.h:376 GizmoSession::set_the_playback_runs` | 会话拿一个 `std::function<bool()>` 问"在播吗"，起手势时在门口拒绝 | 删除：起手势读的是宿主那一格，会话不留读者 | 08 |
| `src/session/gizmo_session_ops.cpp:673 GizmoSession::hold_the_candidate_pose` | 造一份候选交给 `timeline().set_gesture_override(candidate)`，再 `timeline().beat_the_gesture(frame, &problem)` 要这一拍 | 写视图：一次写把候选换掉；这一拍要的姿态由一次调用取回 | 08 |
| `src/session/timeline_world.cpp:381 TimelineSession::continue_the_world_one_beat` | 世界不在游标上先 `go_to`，再 `place_the_anchors` 与 `continue_substeps`，推进了才 `republish_after_physics` 或 `republish_the_physics_pass` | 派生值：推一拍、拿回一份姿态；没有常驻对象、没有订阅表、没有现场 | 08 |

本批 9 行。


### 批 09：渲染帧与诊断

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/timeline.h:617 named_frame_digest` 与 `src/session/timeline_digest.cpp:581` | 点名算一帧的六份流（骨、世界、局部、顶点、法线、姿态）与它们的合并哈希 | 派生值：进派生存储，键是帧号加编辑数据投影加世界键 | 09 |
| `src/session/timeline_digest.cpp:643 TimelineSession::digest_frame` | 帧缓存答得了就读条目里那一份，否则蒙一次皮读驻留结果 | 派生值：同一把键，读的是派生存储里的那一份姿态 | 09 |
| `src/session/timeline_digest.cpp:564 TimelineSession::pose_watermark` | 每根骨 7 个 float 加两个标志算一枚水印；进帧身份、进快照自证 | 派生值：姿态本身是值，可比较可哈希，水印这一层不再需要 | 09 |
| `src/session/timeline.h:718 TimelineSession::skin_for_render` | 渲染前 `evaluator_->skin(scene_, instance)`，把顶点写进求值器那一份结果 | 派生值：渲染帧读一份姿态，蒙皮是它自己的派生（键是姿态加资产） | 09 |
| `src/session/timeline.h:919 meta_` | 一份 `TimelineRun`，跑的过程中一路写：结束帧、profile、世界账、缓存命中、撤销深度、工程证据、日志 | 派生值：一次跑的账进诊断读数，答案本体只有值 | 09 |
| `src/session/timeline.h:938 log_` 与 `src/session/timeline.cpp:710 log()` | 会话一生的日志向量，几十处 `push_back`，`log()` 交 const 引用 | 派生值：诊断读数的一条，不进任何判据 | 09 |
| `src/session/timeline.h:952 evaluations_`、`:953 cache_hits_`、`:954 cache_misses_`、`:955 rewinds_`、`:956 rebuild_requests_` | 五格计数：算了几帧、命中几次、失效几次、重建几次、请求几次；每处写点自己 `++` | 派生值：五格都进诊断读数，键是这一次调用 | 09 |
| `src/session/timeline.h:961 replayed_after_snapshot_`、`:967 edit_records_written_`、`:957 world_edits_touched_`、`:958 world_edits_untouched_` | 四格计数：快照之后重放了几帧、写了几条键、几次编辑碰到世界、几次碰不到 | 派生值：四格都进诊断读数 | 09 |
| `src/session/timeline.h:968 last_error_` 与 `:969 violation_` | 两格字符串：会话最后一句话与它抓到的一次违约；几十处写、几十处读 | 删除：判词随答案回去，会话不留最后一句话 | 09 |
| `src/session/timeline.h:601 ik_half`、`:603 ik_half_totals`、`:981 ik_half_`、`:982 ik_half_totals_` | 求值之后那一半的读数与逐项累计，住两格，`run_the_ik_half` 每帧写 | 派生值：进诊断读数（解了几条、残差多少、复制了几份姿态） | 09 |
| `src/session/timeline.h:714 physics_report`、`:631 world_readings`、`:632 physics_report_builds`、`:646 snapshot_readings` | 四个读者都从 `owned_stepper_` 交它自己的读数（刚体数、步数、快照账） | 派生值：进诊断读数，键是世界那把键 | 09 |
| `src/session/timeline.h:700 cache_hits`、`:701 cache_misses`、`:706 rewinds`、`:707 edit_records_written`、`:634 world_edits_touched`、`:635 world_edits_untouched`、`:648 replayed_after_snapshot` | 七个读者把上面那几格计数交给答案 | 派生值：读的是同一条诊断读数，不是会话的格 | 09 |
| `src/session/timeline_frame_cache.cpp:95 count_the_models_the_cache_invalidated` 与 `:104 cache_hits_by_model`、`:112 cache_invalidations_by_model` | 逐模型的命中与失效各记一格，读数按场景序交向量 | 派生值：进诊断读数（哪一份模型命中了） | 09 |
| `src/session/phase_ledger.cpp` 的 `PhaseTimer` 与 `phase_totals` | 一份进程级相位账（编辑摘要、编码、装配、重放、状态、行模型、实时推进、拍），两个会话共用 | 派生值：进诊断读数，明写它不是语义的一部分 | 09 |
| `src/session/content_digest.cpp`、`content_digest_operator.cpp`、`digest_sources.cpp` | 摘要源那一个接口加 `content_digest` 算子，三个作用域各自算 | 派生值：内容摘要进派生存储，键是它算的那几片叶 | 09 |
| `src/session/session_state.cpp` 与 `session_state_json.cpp` | 状态那一格的文本与 JSON：三十余格读数，每格一个名字 | 派生值：状态是诊断读数的一格，答案的值不从这里出 | 09 |
| `src/session/timeline.h:696 cache_size` | `frame_cache_.size()` 进读数，答"缓存里现在有几条" | 派生值：缓存大小是诊断读数的一格 | 09 |

本批 17 行。


### 批 10：删旧路

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| `src/session/app_session.cpp:775 AppSession::note_the_scope_closed` | 一段脚本收尾时 `refresh_after_edit(current_model().index, false)` —— 补那一刀 | 删除：作用域收尾不再补一刀，写门那一次调用已经交出新的编辑数据 | 10 |
| `src/session/app_session_edit.cpp:219 AppSession::reevaluate_at_the_live_frame` | 编辑之后把游标挪回 live range 再 `go_to` 一遍，答案里附一句 | 删除：编辑不挪游标，读者按键取 | 10 |
| `src/session/app_session_edit.cpp:244 AppSession::refresh_after_edit` | 一条公开的门：刷新时间线那一侧再重算这一帧 | 删除：没有"编辑之后刷新"这条门 | 10 |
| `src/session/timeline.h:694 TimelineSession::the_world_and_the_cursor_text` | 一句话说世界与游标的关系，四条移动帧的答案都印它 | 删除：没有世界的位置，就没有这句话 | 10 |
| `src/session/timeline.h:624 set_named_frame_checks` 与 `:945 named_frame_checks_` | 会话上一格开关；打开时 `go_to` 多判两条（缓存交回了另一帧、水印与第一次不同） | 删除：判据从调用口进，不在会话上开一个开关 | 10 |
| `src/session/timeline.h:970 the_load_is_finished_`、`src/session/timeline.cpp:587 finish_the_load`、`:571 check_the_injected_frames` | 一格闩加两个检查函数：装载完成由调用者说，注入帧的边界在这里对账 | 删除：装载完成是那几条门的事实，没有一格拉住它 | 10 |
| `src/session/timeline.h:948 inject_world_input_mode_`、`:949 inject_world_input_frame_`、`:950 injected_world_input_` 与 `src/session/timeline_world.cpp:112 apply_world_input_injection` | 从两个环境变量改一次世界输入（重力或 profile 名字），让导出策略看见不同的水印 | 删除：世界输入只从编辑数据与物理档来，模拟外部世界那一条路没有替代 | 10 |
| `src/session/app_session_view.cpp:106 hand_the_batch_in`、`src/session/app_session.h:841 handed_batch_`、`:842 has_handed_batch_` | 外面装配好的一批交进会话，会话把它当成"手里这一张"再交出去 | 删除：画面不再从会话交给窗口 | 10 |
| `src/session/app_session_view.cpp:95 the_picture_is_the_one_in_hand`、`src/session/app_session.h:847 picture_version_`、`:848 the_picture_version_is_held_` | 一格画面版本加一个布尔，答"手里这一张还是不是会话此刻那一张" | 保留，但收进一格（票 22）：`SessionCache::AppPictureInHand` = 画面 + 它的版本 + 它有没有交到控件手里；`picture_version_` 与 `the_picture_version_is_held_` 两格删掉。判据要它（test_62 那一臂：一条读数为答案装配之后，控件手里仍是上一批，点名的那一条 beat_viewport 必须换批） | 10 |
| `src/session/app_session_view.cpp:159 assemble_the_view`、`:165 the_view_of_this_call`、`src/session/app_session.h:600 the_view` | 三条交画面的门，其中一条还改"手里这一张"的记账 | 收成一条（票 22）：`assemble_the_view(site, world_start, TheWidgetGetsIt)` 是唯一的装配与唯一写那一格的地方；`the_view_of_this_call` 与它靠的口上"这一次已经取走"那一格删掉，`the_view` 改名 `the_picture_in_hand`（那一格的读者，不是第四条门） | 10 |

本批 10 行。


### 覆盖清单（会话层）

按文件分组，一行一个名字，行末是它的归属批次。

#### `src/session/app_session_edit.cpp`

- `AppSession::stand_on_the_model` — 02
- `AppSession::select_model` — 02
- `select_bone` — 02
- `AppSession::reevaluate_at_the_live_frame` — 10
- `AppSession::refresh_after_edit` — 10

#### `src/session/app_session_rows.cpp`

- `the_row_model_slot` — 04
- `the_row_model` — 04

#### `src/session/app_session_view.cpp`

- `assemble_the_view`（并进原 `assemble_the_scene`）— 04 / 10
- `the_picture_version` — 04
- `the_picture_request` — 04
- `AppSession::resident_world_beat` — 08
- `AppSession::the_playback_walks_a_beat` — 08
- `hand_the_batch_in` — 10
- `handed_batch_` — 10
- `has_handed_batch_` — 10
- `the_picture_is_the_one_in_hand` — 10（留）
- `picture_version_` — 10
- `the_picture_version_is_held_` — 10
- `assemble_the_view` — 10（留，收成唯一一条门）
- `the_view_of_this_call` — 10
- `the_view` — 10（改名 `the_picture_in_hand`）

#### `src/session/app_session.cpp`

- `AppSession::make_the_state` — 02
- `AppSession::current_model` — 02
- `begin_an_edit_gesture` — 02
- `end_an_edit_gesture` — 02
- `AppSession::begin` — 03
- `AppSession::finish` — 03
- `the_state_stamp` — 04
- `state()` — 04
- `make_the_state` — 04
- `AppSession::note_the_scope_closed` — 10

#### `src/session/app_session.h`

- `views_` — 03
- `AppSession::switch_panel` — 03
- `display_` — 03
- `overlay_` — 03
- `AppSession::render_display` — 03
- `render_device_` — 03
- `the_device_was_asked_` — 03
- `AppSession::the_render_device` — 03
- `nav_drag_` — 03

#### `src/session/app_state.h`

- `AppStateStamp` — 04

#### `src/session/edit_seam.cpp`

- `apply_edit_request` — 02
- `apply_restore_request` — 02
- `apply_morph_edit_request` — 02
- `apply_morph_restore_request` — 02
- `apply_camera_delete_request` — 02
- `apply_camera_key_request` — 02
- `apply_takeover_request` — 02
- `product_evidence_key` — 04
- `product_evidence_now` — 04

#### `src/session/gizmo_run.cpp`

- `GizmoRun` — 03
- `gizmo_run_json` — 03

#### `src/session/gizmo_session_ops.cpp`

- `GizmoSession::clear_selection` — 02
- `GizmoSession::stand_on_the_model` — 02
- `GizmoSession::hold_the_candidate_pose` — 08

#### `src/session/gizmo_session.cpp`

- `select_morph` — 02
- `select_camera` — 02
- `select_controller` — 02
- `GizmoSelection::apply` — 02
- `apply_camera` — 02

#### `src/session/gizmo_session.h`

- `selection_` — 02
- `GizmoSession::the_current_model_moved_to` — 02
- `GizmoSelection` — 02
- `model_index` — 02
- `transform_` — 03
- `drag_start_` — 03
- `drag_parent_world_` — 03
- `drag_bones_` — 03
- `drag_main_` — 03
- `drag_controller_` — 03
- `drag_spec_` — 03
- `drag_armed_` — 03
- `grab_spec_` — 03
- `grab_mode_` — 03
- `grab_armed_` — 03
- `dragging_` — 03
- `gesture_group_` — 03
- `candidate_seed_bone_` — 03
- `candidate_seed_pose_sha256_` — 03
- `candidate_seed_bone_world_` — 03
- `site_` — 03
- `request_` — 03
- `evaluated_frame_` — 03
- `the_operator_session_` — 03
- `playback_runs_` — 03
- `overlay_on_` — 03
- `gesture_assembly_` — 04
- `GizmoSession::set_the_playback_runs` — 08

#### `src/session/phase_ledger.cpp`

- `PhaseTimer` — 09
- `phase_totals` — 09

#### `src/session/project_layer.cpp`

- `note_the_generation_moved` — 04
- `session_generation_` — 04
- `AppSession::session_generation` — 04

#### `src/session/project_layer.h`

- `ProjectLayer::save_point_edit_version` — 02
- `ProjectLayer::note_the_save_point` — 02
- `AppSelectedKey` — 02
- `select_the_key` — 02
- `selected_key_` — 02
- `playing` — 08
- `note_the_playback` — 08

#### `src/session/reading_operators.cpp`

- `run_timeline` — 03

#### `src/session/row_model.cpp`

- `build_row_model` — 04

#### `src/session/session_borrow.cpp`

- `borrow_session_for_operator` — 02

#### `src/session/session_cache.h`

- `SessionCache` — 04
- `the_state_still_answers` — 04
- `hold_the_state` — 04

#### `src/session/session_decls.cpp`

- 算子 `state` — 07
- 算子 `log` — 07
- 算子 `evidence` — 07
- 算子 `appearance` — 07
- 算子 `model_usage` — 07
- 算子 `digest` — 07
- 算子 `ik_graph` — 07
- 算子 `controller_value` — 07
- 算子 `export_baked_vmd` — 07
- 算子 `export_camera` — 07
- 算子 `dump_bones` — 07
- 算子 `new_project` — 07
- 算子 `build_ik_graph` — 07
- 算子 `build_controllers` — 07
- 算子 `collapse_controllers` — 07
- 算子 `add_model` — 07
- 算子 `move_model` — 07
- 算子 `open_motion` — 07
- 算子 `open_camera` — 07
- 算子 `open_project` — 07
- 算子 `save_project` — 07
- 算子 `delete_model` — 07
- 算子 `edit_pose` — 07
- 算子 `edit_morph` — 07
- 算子 `camera_set_key` — 07
- 算子 `edit_camera` — 07
- 算子 `keypose` — 07
- 算子 `set_controller_value` — 07
- 算子 `set_key_curve` — 07
- 算子 `set_frame` — 07
- 算子 `select_bone` — 07
- 算子 `pick` — 07
- 算子 `select_model` — 07
- 算子 `select_row` — 07
- 算子 `select_key` — 07
- 算子 `step_frame` — 07
- 算子 `discard_candidate_pose` — 07
- 算子 `set_preview` — 07
- 算子 `switch_physics` — 07
- 算子 `attach_view` — 07
- 算子 `move_view` — 07
- 算子 `reset_physics` — 07
- 算子 `undo` — 07
- 算子 `redo` — 07
- 算子 `set_render_device` — 07
- 算子 `switch_panel` — 07
- 算子 `render_display` — 07

#### `src/session/session_decls.h`

- `SessionDecl::readonly` — 07

#### `src/session/session_rows.cpp`

- `run_state` — 03
- `run_set_frame` — 03
- `run_select_bone` — 03
- `run_pick` — 03
- `run_select_model` — 03
- `run_undo` — 03
- `run_redo` — 03
- `run_set_preview` — 03
- `run_discard_candidate_pose` — 03
- `run_step_frame` — 03

#### `src/session/timeline_collapse.cpp`

- `TimelineSession::collapse_controllers_into_plain_fk` — 02

#### `src/session/timeline_controllers.cpp`

- `TimelineSession::build_controllers_from_model` — 02

#### `src/session/timeline_digest.cpp`

- `TimelineSession::set_ik_graph_text` — 02
- `TimelineSession::clear_ik_graph` — 02
- `TimelineSession::slot_at` — 02
- `TimelineSession::ik_graph_of` — 02
- `TimelineSession::ik_graph_text` — 02
- `TimelineSession::ik_graph_source` — 02
- `ik_graph_origin` — 02
- `edit_digest_key` — 04
- `edit_digest_now` — 04
- `ik_graph_sha256` — 04
- `edit_graph_slot` — 04
- `frame_identity` — 04
- `frame_identity_cells` — 04
- `TimelineFrameIdentity` — 04
- `TimelineSession::digest_frame` — 09
- `TimelineSession::pose_watermark` — 09

#### `src/session/timeline_edit.cpp`

- `TimelineSession::append_model` — 02
- `TimelineSession::remove_the_model` — 02
- `TimelineSession::restore_the_model` — 02
- `TimelineSession::move_the_model` — 02
- `TimelineSession::move_the_model_slot` — 02
- `TimelineSession::raise_the_identity_cursor` — 02
- `TimelineSession::allocate_model_identity` — 02
- `TimelineSession::recompute_the_numbers` — 02
- `TimelineSession::recompute_the_range` — 02
- `TimelineSession::redo_or_undo` — 02
- `TimelineSession::fill_project_document` — 02
- `TimelineSession::save_project` — 02
- `TimelineSession::write_motion_bytes` — 02
- `write_camera_bytes` — 02
- `TimelineSession::model_reference` — 02
- `project_evidence` — 02
- `TimelineSession::write_the_asked_edit` — 02
- `true_max_key_frame` — 02
- `camera_track_max_frame` — 02
- `live_end_frame` — 02
- `model_order` — 02
- `index_of_the_model` — 02
- `model_identity_cell` — 02
- `TimelineSession::follow_the_current_model` — 02

#### `src/session/timeline_frame_cache.cpp`

- `the_frame_cache_beat_key` — 04
- `the_model_keys_of_this_beat` — 04
- `hold_the_cached_frame` — 04
- `remember_the_frame_in_the_cache` — 04
- `count_the_models_the_cache_invalidated` — 09
- `cache_hits_by_model` — 09
- `cache_invalidations_by_model` — 09

#### `src/session/timeline_gesture.cpp`

- `TimelineSession::stand_on` — 02

#### `src/session/timeline_ik_graph.cpp`

- `TimelineSession::build_ik_graph_from_model` — 02
- `TimelineSession::derive_the_ik_graph_for` — 02

#### `src/session/timeline_world.cpp`

- `same_frame_conditions` — 04
- `the_models_whose_pose_moved` — 04
- `world_start_point_for` — 05
- `world_start_point_text` — 05
- `TimelineSession::continue_the_world_one_beat` — 08

#### `src/session/timeline.cpp`

- `TimelineSession::load_the_model` — 02
- `TimelineSession::load_motion_into` — 02
- `TimelineSession::load_camera_track` — 02
- `scene_.timeline.start/end/fps` — 02
- `TimelineSession::go_to` — 02
- `TimelineSession::camera_at` — 02
- `TimelineSession::hand_the_view_back_to_the_editor_camera` — 02
- `scene_bone_keys` — 02
- `scene_morph_keys` — 02
- `camera_matrix_sha256` — 04

#### `src/session/timeline.h`

- `scene_` — 02
- `scene()` — 02
- `scene_for_write_back()` — 02
- `identity_cursor_` — 02
- `TimelineSession::refresh_after_edit` — 02
- `TimelineSession::note_edit_data_may_have_changed` — 02
- `TimelineSession::edit_version` — 02
- `TimelineSession::edit_version_of` — 02
- `TimelineSession::model_edit_versions` — 02
- `undo_stack_` — 02
- `TimelineSession::undo_stack()` — 02
- `undo_depth` — 02
- `undo_cursor` — 02
- `undo_top_serialized` — 02
- `undo_record_calls` — 02
- `undo_dangling_deltas` — 02
- `undo` — 02
- `redo` — 02
- `request_` — 02
- `TimelineSession::cache_enabled` — 02
- `camera_aspect` — 02
- `end_pinned_` — 02
- `project_` — 02
- `TimelineSession::from_project` — 02
- `project_format` — 02
- `project_record_end` — 02
- `project_frame` — 02
- `display_frame_` — 02
- `gesture_` — 02
- `gesture_version_` — 02
- `has_gesture_override` — 02
- `gesture_override` — 02
- `TimelineSession::set_gesture_override` — 02
- `TimelineSession::clear_gesture_override` — 02
- `drop_the_gesture` — 02
- `put_the_gesture` — 02
- `editor_camera_` — 02
- `TimelineSession::set_editor_camera` — 02
- `TimelineSession::scene_camera_only` — 02
- `view_attachment_` — 02
- `the_view_is_attached` — 02
- `TimelineSession::ik_graph_for_write_back` — 02
- `TimelineSession::note_the_edit` — 02
- `note_the_camera_track_edit` — 02
- `camera_keyframes` — 02
- `motion_end` — 02
- `timeline_end` — 02
- `frame_cache_` — 04
- `frames_` — 04
- `cache_` — 04
- `evaluator_` — 04
- `resident_edit_version_` — 04
- `resident_model_edit_versions_` — 04
- `resident_gesture_version_` — 04
- `the_resident_state_holds_this_edit_version` — 04
- `assets_` — 04
- `carrier_` — 04
- `camera_source_` — 02
- `session_sequence_` — 04
- `begin_a_new_session_generation` — 04
- `frame_state` — 04
- `owned_stepper_` — 05
- `world_profile_` — 05
- `world_policy_` — 05
- `world_frame_` — 05
- `world_results_stale_` — 05
- `the_channel_is_behind_the_picture_` — 05
- `wanted_world_inputs_digest` — 05
- `advance_world_policy` — 05
- `seek_world` — 05
- `put_the_world_back` — 05
- `apply_world_snapshots` — 05
- `note_the_replayed_frame` — 05
- `apply_seed_preroll` — 05
- `world_from_a_snapshot_` — 05
- `replay_watermarks_` — 05
- `TimelineSession::switch_preview` — 05
- `TimelineSession::reset_physics` — 05
- `world_frame()` — 05
- `world_starts_over` — 05
- `world_policy` — 05
- `world_stands_on_the_cursor` — 05
- `world_results_are_stale` — 05
- `the_edit_being_refreshed_` — 05
- `the_edit_at_hand_reaches_the_world` — 05
- `scratch_` — 05
- `ik_graphs_` — 02
- `IkGraphSlot` — 02
- `standing_of` — 05
- `WorldRebuildReason` — 05
- `ExportWorldPolicy` — 05
- `TimelineSession::beat_the_gesture` — 08
- `TimelineSession::republish_the_frame` — 08
- `TimelineSession::advance` — 08
- `named_frame_digest` — 09
- `TimelineSession::skin_for_render` — 09
- `meta_` — 09
- `log_` — 09
- `log()` — 09
- `evaluations_` — 09
- `cache_hits_` — 09
- `cache_misses_` — 09
- `rewinds_` — 09
- `rebuild_requests_` — 09
- `replayed_after_snapshot_` — 09
- `edit_records_written_` — 09
- `world_edits_touched_` — 09
- `world_edits_untouched_` — 09
- `last_error_` — 09
- `violation_` — 09
- `ik_half` — 09
- `ik_half_totals` — 09
- `ik_half_` — 09
- `ik_half_totals_` — 09
- `physics_report` — 09
- `world_readings` — 09
- `physics_report_builds` — 09
- `snapshot_readings` — 09
- `cache_hits` — 09
- `cache_misses` — 09
- `rewinds` — 09
- `edit_records_written` — 09
- `world_edits_touched` — 09
- `world_edits_untouched` — 09
- `replayed_after_snapshot` — 09
- `TimelineSession::the_world_and_the_cursor_text` — 10
- `set_named_frame_checks` — 10
- `named_frame_checks_` — 10
- `the_load_is_finished_` — 10
- `finish_the_load` — 10
- `check_the_injected_frames` — 10
- `inject_world_input_mode_` — 10
- `inject_world_input_frame_` — 10
- `injected_world_input_` — 10
- `apply_world_input_injection` — 10
- `cache_size` — 09

#### `src/session/undo.cpp`

- `EditStack::begin_gesture` — 02
- `EditStack::end_gesture` — 02
- `EditStack::record` — 02
- `EditStack::set_cursor` — 02
- `clear` — 02

#### `src/session/undo.h`

- `EditStack` — 02

#### `src/session/viewport_scene.h`

- `ViewportAssembly` — 04
- `AppViewport` — 04

全文 217 行：02 批 101、03 批 21、04 批 27、05 批 21、07 批 11、08 批 9、09 批 17、10 批 10。

## 二、算子层

### 与会话层账本的分工

`inputs-session.md` 的 03 批记了 `src/session` 下这 21 个格，本文件一个都不重复记：

- `session_rows.cpp` 的六个门行：`run_state`、`run_set_frame`、`run_select_bone` / `run_pick` / `run_select_model` 那一行、`run_undo` / `run_redo`、`run_set_preview`、`run_discard_candidate_pose` / `run_step_frame`；
- `reading_operators.cpp:23 run_timeline`；
- `app_session.h` 的 `views_`、`display_`、`overlay_`、`render_device_`、`the_device_was_asked_`、`nav_drag_` 与 `app_session_view.cpp` 的 `switch_panel` / `render_display`；
- `gizmo_session.h` 的手势现场八组：`transform_`；`drag_start_` / `drag_parent_world_` / `drag_bones_` / `drag_main_` / `drag_controller_`；`drag_spec_` / `drag_armed_` / `grab_spec_` / `grab_mode_` / `grab_armed_` / `dragging_`；`gesture_group_` / `candidate_seed_bone_` / `candidate_seed_pose_sha256_` / `candidate_seed_bone_world_`；`site_`；`request_`；`evaluated_frame_`；`the_operator_session_` / `playback_runs_` / `overlay_on_`；
- `app_session.cpp` 的 `begin` / `finish`，与 `gizmo_run.cpp` 的 `GizmoRun` / `gizmo_run_json`。

本文件里指向那一份的行只有一条：`session_borrow.cpp:12 borrow_session_for_operator`（它的格记在 `inputs-session.md` 的 02 批，本文件只记 03 批里那格的后果）。03 批里另七行写在 `src/session`，记的是借条与装配的形状而不是格本身：`session_decls.h:54`、`session_operator_list.cpp:51`、`session_borrow.cpp:26`、`session_borrow.h:19`、`session_rows.cpp:35`、`reading_operators.cpp:19`、`session_action_door_internal.h:15`。

另外 `session_decls.*` 那几行两份账本都记了：`inputs-session.md` 的 07 批按行区间分组记，本文件按族记。两处对四条判得不一样，合并时以一处为准：`switch_physics`（它记 `{document}`，这里记 `{view}`）、`reset_physics`（它记世界资源，这里记 `{view}`）、`render_display` / `switch_panel` / `set_render_device`（它记删除，这里记 `{view}`）、`log`（它算进读数组，这里记作没有算子的那一行）。



#### 批 03：借条与调用路径换成两份值

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/operators/interaction_context.h:237 ReadingContext | 一格 `const Session &session`，加 `scene_read`、`ik_graph_read`、`active_model`、`frame`、`selection`、`restore`/`morph_restore`、`digest_sources`、`surface`、`viewport` 九格；读的是会话对象上的指针。 | 读编辑数据：const 编辑数据；读视图：const 视图；外加派生存储的引用。场景与约束图按编辑数据的具名叶子取，帧、选择、手势覆盖从视图读，restore 由写门从旧值造。 | 03 |
| src/operators/interaction_context.h:257 InteractionContext | 继承 ReadingContext，多一格 `Session &writable_session` 与 `Scene *scene`、`IkConstraintGraph *ik_graph`、`EditJournal *journal`；这就是“只读借条能把自己下转成可写会话”的那一格。 | 写编辑数据：多出来的只有按 writes 声明给出的那一份可写值（视图或编辑数据）。派生存储与撤销历史是随调用进来的参数，不挂在借条上。 | 03 |
| src/operators/interaction_context.h:220 Session::note_what_this_call_did | 算子在自己的实现里回头写会话，把这一行账写进会话的日志；同一样东西 `OperatorResult::record` 又存一份。 | 删除：那一行账只由答案的 record 带回，调用者读答案。两处来源里会话那一处没有读者。 | 03 |
| src/operators/interaction_context.h:227 Session::begin_an_edit_gesture / :228 end_an_edit_gesture | 口在写那一半前后开合会话的撤销手势；空手势不压栈由会话自己判。 | 写编辑数据：写门从旧值与一笔编辑造新值并交出 delta，撤销历史由调用者持有。这两格删除。 | 03 |
| src/operators/interaction_context.h:166 EditJournal / :153 EditDelta | 十种 delta 结构加一个 `record(const EditDelta&)` 接口，由会话的撤销栈实现并被调用。 | 写编辑数据：delta 是写门的返回值，撤销历史是一串带游标的旧值。EditJournal 删除。 | 03 |
| src/operators/interaction_context.h:207 ViewportSite | 借出方在构造借条那一刻把它落到 `ctx.viewport`，摘要那一路再 `digests_.the_site_is(site)` 取一次。 | 算子调用：仍是这一次调用的参数（不进视图、不进编辑数据），只从借条的构造签名交进来一次。 | 03 |
| src/operators/interaction_context.h:11 BoneSelection | 借条上指向 `SessionBorrow::selection_`，由 `state.selected_bone_indices` 填；读与写两侧都读这一格。 | 读视图：选择是视图的一格。写门要“这一次选中哪几根骨”时读视图，借条不再带这一格。 | 03 |
| src/operators/registry.h:307 set_reads / :310 set_does | 两条不同签名的函数类型（`ReadingContext&` 与 `InteractionContext&`），一条算子只装其中一半，另一半因此编译不过。 | 算子调用：按 writes 声明装一条实现，空集装只读那一半，非空装写那一半（同一份类型保证仍在）。 | 03 |
| src/operators/registry.h:301 rules_of_the_call / :302 rules_of_the_context | 第二条规则收 `const InteractionContext &`，于是纯读数也算得出可写的那一份。 | 读编辑数据：与读视图：第二条规则只收这两份 const 值，于是纯读数算不出任何可写的面。 | 03 |
| src/operators/registry.h:253 SessionAccess::borrow_interaction_context | 借条从会话借出，借出的是一整张可写借条；`set_the_borrowed_surface` 与 `restore_the_borrowed_surface` 借它改一次前台名。 | 算子调用：借出 const 编辑数据、const 视图与派生存储的引用；会话的唯一持有者仍是宿主。前台名仍随调用进来。 | 03 |
| src/operators/registry.h:410 OperatorDoor::call / :453 | `call(name, params, out, InteractionContext &context, problem)`：上下文由调用者先借好再交进来，口只执行。 | 算子调用：口按名字与 writes 声明构造上下文，调用者只送这一次的现场（前台名与那一对像素）。 | 03 |
| src/operators/registry.cpp:645 run_the_call | `if (does_) { begin_an_edit_gesture; out = does_(params, context); end_an_edit_gesture; } else out = reads_(params, context);` | 算子调用：一条实现，读那一半只拿 const 两份值，写那一半拿可写的那一份。撤销手势那两句消失。 | 03 |
| src/operators/registry.cpp:82 context_copy_at_frame / :88 context_copy_with_selection | 复制一张借条、只换 `frame` 或 `selection` 的指针，造一张“这一帧 / 这一次选择”的借条给内层调用。 | 删除：帧与选择在视图里，读者读视图，不需要第二张借条。 | 03 |
| src/operators/registry.h:89 AnswerShape / :118 OperatorAnswer | 十一格形状（None / Text / State / RowModel / Switches / Handles / Timeline / Properties / Status / Appearance / Digest / ExportProgress），文本那一半按需生成。 | 读答案：形状不改；State 那一份从“会话快照”变成读算子从两份值算出的答案，文本仍是它的一个读者。 | 03 |
| src/operators/registry.h:227 OperatorResult | `ok/log/outputs/changed_edit_data/answer/data_json/refused/refusal/record`；`changed_edit_data` 是“改没改会话”的布尔，由算子自报。 | 读答案：那个布尔删除（写的是哪一份由声明说）；record 与 answer 留下。 | 03 |
| src/operators/registry.cpp:639 say_the_call | 口把一次调用的事件按注册先后说给监听者，事件里带借条上的前台名、深度与答案。 | 读答案：监听者仍按注册先后听；事件带 writes 那一组与这一次的耗时。 | 03 |
| src/session/session_decls.h:54 answer_shape | 每一行声明一个 AnswerShape（Text 是这一行自己写下的文本，State 是会话状态那一份）。 | 读答案：不改；答案形状与 writes 是两格。 | 03 |
| src/session/session_operator_list.cpp:51 session_operators | 声明表逐行装成算子，再加 phases、content_digest、row_model、open_session、set_profile 五条与 `reading_operators()` 那五条。 | 算子调用：同一份名字照样装；装载时读每一行的 writes 决定装哪一半。 | 03 |
| src/session/session_borrow.cpp:26 SessionBorrow::borrow | 每条调用借一张票：`ticket_.emplace(session_)`（直接由 AppSession 造 InteractionContext）、落 surface 与 site、`AppState state = session_.state()` 取 active_model 与 frame、由 `state.selected_bone_indices` 填 selection。 | 算子调用：借出 const 编辑数据、const 视图、派生存取的引用；这类“从会话快照里抄几格进借条”的动作整体消失。 | 03 |
| 见 inputs-session.md：src/session/session_borrow.cpp:12 borrow_session_for_operator | 这一格（借条上摆 `ctx.scene = &scene_for_write_back()`、`ctx.ik_graph = ...`、`ctx.journal = &undo_stack()`）由会话层账本记，它在那一份的 02 批。 | 写编辑数据：本文件不重复记这一格；它在 03 批里的后果写在 `session_borrow.cpp:26` 那一行——借条上不再有可写的那一份，写门收 const 旧值与一笔编辑。 | 03 |
| src/session/session_borrow.h:19 SessionBorrow | 借条加 `AppSessionDigests digests_`、`BoneSelection selection_`、`std::optional<InteractionContext> ticket_`。 | 算子调用：只借出三件引用，不持一张可选的票，也不存选择与摘要。 | 03 |
| src/session/session_rows.cpp:35 the_session（物理上在 src/session，本行只记下转那一条路） | `static_cast<AppSession&>(static_cast<InteractionContext&>(ticket).writable_session)`：只读行也从这里拿一份可写会话。 | 删除：读那一半收不到任何可写的那一份（这一行不重复会话层对格子的记账）。 | 03 |
| src/session/reading_operators.cpp:19 the_session_read（物理上在 src/session，本行只记下转那一条路） | `const_cast<AppSession&>(static_cast<const AppSession&>(ticket.session))`：五条读数靠它拿可写会话。 | 删除：timeline / export_progress / handles / properties / status 五条读 const 两份值。 | 03 |
| src/session/session_action_door_internal.h:15 SessionLibraryDoor | 四十个静态方法把 AppSession 的动作转给声明表那些行（new_project、add_model、undo、move_view、set_frame 等）。 | 删除：动作住在写门里，写门收旧值与一笔编辑，外面够不到 AppSession；这一格没有替代。 | 03 |

本批 24 行：已迁 12 / 未迁 8 / 表已过期 4（票 03 第三遍重数）。表已过期那四行是 O5（`EditJournal` 已删）、O7（`BoneSelection` 已进视图）、O13（`context_copy_at_frame` / `context_copy_with_selection` 已删）与 O20（指向会话层账本的重复记账）；它们的旧格都不在了，退场。

#### 批 04：身份、派生键与作用域收尾

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/operators/interaction_context.h:232 Session::note_the_scope_closed | 一段最外层作用域收尾时，会话自己重算一次派生格（脏、世代号、行模型、画面）。 | 删除：派生按内容键取，收尾没有“重算一遍”这一步。 | 04 |
| src/operators/interaction_context.h:225 Session::session_generation | 换一份会话才长一格的号，口把它记进每一次调用的事件。 | 删除：身份是两份值的内容哈希，不是一格计数器。 | 04 |
| src/operators/interaction_context.h:192 DigestSources | 六个虚函数（current_frame / start_frame / preview / edit_data / viewport_batch / one_frame）由借出方实现，摘要读数从这里取字节。 | 读编辑数据 / 读视图：摘要那条读数按派生键取（编辑数据身份、视图身份、帧与预览档从视图读）。六个虚函数删除。 | 04 |
| src/operators/registry.h:387 OperatorScopeReport | `calls/deepest/it_was_one_call/a_writing_half_ran/session_written/session_generation_before/after` 七格。 | 读答案：只留这一段跑过几条调用、跑过写那一半没有；三个世代号与 session_written 删除。 | 04 |
| src/operators/registry.cpp:599 open_the_scope | 开作用域时读 `session.session_generation()` 记进报告的两格。 | 删除：报告不再带号。 | 04 |
| src/operators/registry.cpp:689 / :709 OperatorDoor::call | 调用前后各读一次 `context.writable_session.session_generation()`，差值就是“这一次改了什么”。 | 删除：写的是哪一份由声明说，改没改由两份身份比。 | 04 |
| src/operators/registry.cpp:707 the_scope_.session_written | 按 `out.changed_edit_data` 判这一段写没写会话。 | 删除：收尾不再判这一格。 | 04 |
| src/operators/registry.h:444 the_scope_of_this_call | “这一次最外层作用域的号”，会话记它那两份记录属于哪一次调用时读这一格。 | 删除：记录跟着答案走，不再有“哪一次调用”的坐标。 | 04 |

本批 8 行。

#### 批 05：世界与画面成为资源

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/operators/interaction_context.h:230 Session::note_the_camera_track_edit | 写镜头键时算子告诉会话“这一笔碰不到世界”，物理世界那一格据此跳过重建。 | 删除：世界按两把键判（物理输入摘要加物理骨集投影），镜头键落进编辑数据的那一片叶子就够了。 | 05 |
| src/operators/registry.h:449 the_one_of_this_call_is_taken / :450 note_the_one_of_this_call_is_taken | 记“这一次调用的那一份画面被取走了没有”，常驻拍与变尺寸两条路每拍都要装一张新的。 | 删除：画面是查询给的姿态，没有“要不要装”这一问。 | 05 |

本批 2 行。

#### 批 07：声明那一格换成 writes，按算子组重写

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/operators/registry.h:283 OperatorDeclaration | 两格：`AnswerShape answer_shape` 与 `OperatorVisibility visibility`；“带哪一半”由装法隐含。 | 读答案：三格，第三格是 writes（空集、只写视图、写编辑数据，也可以是两者的并）。 | 07 |
| src/operators/registry.h:314 readonly() | `return !does_;` | 删除：读者读 `declaration.writes`。 | 07 |
| src/operators/registry.h:374 OperatorCallEvent / :377 bool readonly | 事件里一个布尔，由“有没有写那一半”推出。 | 读答案：事件里带 writes 那一组，不印布尔。 | 07 |
| src/session/session_decls.h:47 readonly | 每一行一格 `bool readonly`，表里写成 `/*readonly=*/false` 的注释形。 | 读答案：每一行一格 writes 集合。 | 07 |
| src/session/session_decls.h:37 SessionDeclImpl::run(ReadingContext&, ...) | 每一行的实现只收只读借条，写那一行自己在实现里下转拿可写会话。 | 算子调用：两半分开的签名，读那一半收两份 const 值，写那一半收可写的那一份与撤销历史的引用。 | 07 |
| src/session/session_decls.cpp:43 table | 一张 `std::vector<SessionDecl>`，每行 `SessionDeclKind`（Action / NamedReading / Count）加 `/*readonly=*/`。 | 读答案：每行一格 writes；kind 与 readonly 两格合成一格（Count 那一行没有算子，见批 10）。 | 07 |
| src/session/session_decls.cpp:44 / :61 / :74 / :84 / :95 / :123 / :134（state / evidence / appearance / model_usage / digest / ik_graph / controller_value） | 七行 `readonly=true` 的读数，读的是会话上现成的几格。 | 读答案：writes 为空集，读 const 两份值。 | 07 |
| src/session/session_decls.cpp:156 / :217 / :223 / :247 / :260 / :276 / :284（new_project / add_model / move_model / open_motion / open_camera / open_project / save_project） | 七行 `readonly=false`：换工程、进出模型、读盘写盘，全部写会话。 | 写编辑数据：writes 为 {document}（open_project 与 new_project 还换视图里的游标与选择，那一格由宿主重置，不进这一行的声明）。 | 07 |
| src/session/session_decls.cpp:380 / :396 / :411 / :452 / :477 / :494 / :521 / :430（delete_model / edit_pose / edit_morph / edit_camera / keypose / set_controller_value / set_key_curve / camera_set_key） | 八行 `readonly=false`，写的是键与场景。其中 edit_pose / edit_morph / edit_camera 带 `--phase`：preview 只把数握在候选里，commit 才落一个键。 | 写编辑数据：commit 那一臂 writes 为 {document}；preview 那一臂 writes 为 {view}（候选住在视图的手势覆盖里）。一行的可写面随参数变，因此这三条要么拆成两个名字，要么把 phase 提进声明。 | 07 |
| src/session/session_decls.cpp:333 / :341 / :353 / :371 / :728 / :750 / :781（set_frame / select_bone / pick / select_model / select_row / select_key / step_frame） | 七行 `readonly=false`：游标与选择都写在会话上，不算编辑，也不进撤销栈；今天的声明只说“不是只读”。 | 写视图：writes 为 {view}。 | 07 |
| src/session/session_decls.cpp:567 set_preview | 一条 `readonly=false`，换预览档（世界从起始帧起，还是接着当前状态走）。 | 写视图：writes 为 `{view}`，写的是预览起点那一格。 | 07 |
| src/session/session_decls.cpp:581 set_render_device | 一条 `readonly=false`，把渲染器名字写在会话上（闭集，不进工程，不脏）。 | 删除：渲染器是宿主事实，进诊断读数，两份输入一份都不写，算子表里这一行没有输入可写。 | 07 |
| src/session/session_decls.cpp:594 reset_physics | 一条 `readonly=false`，重建世界并写会话上的世界帧与陈旧位。 | 派生值：世界资源的一次重建，writes 是空集，两份输入一个字节不动。 | 07 |
| src/session/session_decls.cpp:605 switch_physics | 一条 `readonly=false`，换物理档等于重装求值器与步进器。 | 写编辑数据：writes 为 `{document}`，写的是物理档叶。 | 07 |
| src/session/session_decls.cpp:622 move_view | 一条 `readonly=false`，把三步相机手势写在会话的编辑器相机上。 | 写视图：writes 为 `{view}`，写的是编辑器相机那一格。 | 07 |
| src/session/session_decls.cpp:656 attach_view | 一条 `readonly=false`，把视角附着那一格翻过来。 | 写视图：writes 为 `{view}`，写的是视角附着那一格。 | 07 |
| src/session/session_decls.cpp:676 switch_panel | 一条 `readonly=false`，把面板开关写在会话上。 | 删除：面板与滚动位置属于窗口，不属于视图，算子表里这一行没有输入可写。 | 07 |
| src/session/session_decls.cpp:694 render_display | 一条 `readonly=false`，把显示开关写在会话上。 | 写视图：writes 为 `{view}`，写的是显示开关那一格。 | 07 |
| src/session/session_decls.cpp:551 / :559 / :805（undo / redo / discard_candidate_pose） | 三行 `readonly=false`：撤销与重做改文档与游标，丢候选改手势覆盖。 | 写编辑数据：writes 为 {document, view}（撤销换回旧文档，游标与选择跟着落回那一份文档说的位置）。 | 07 |
| src/session/session_decls.cpp:164 / :182 / :202（build_ik_graph / build_controllers / collapse_controllers） | 三行 `readonly=false`，写约束图与控制器轨。 | 写编辑数据：writes 为 {document}（约束图是编辑数据的一片叶子）。 | 07 |
| src/session/session_decls.cpp:292 / :303 / :313（export_baked_vmd / export_camera / dump_bones） | 三行写成 `readonly=true`（写产品文件，不写会话），却带着 `SessionDeclKind::Action`。 | 读答案：writes 为空集；写盘是它自己的副作用，不进可写面。 | 07 |
| src/session/session_decls.cpp:794 cancel_export | `readonly=false`，写会话上的导出作业那一格。 | 读答案：writes 为空集（作业那一格随导出这一条路走，不是输入）。 | 07 |
| src/session/session_operator_list.cpp:30 make_the_row_operator | `if (row.readonly) { op.set_reads(...) } else { op.set_does(...) }` 两条臂。 | 算子调用：三臂（空集、只写视图、写编辑数据），写臂按 writes 交出可写的那一份。 | 07 |
| src/session/session_operator_list.cpp:17 invoke_the_session_row | `row.impl.run(ctx, params, ctx.surface)`：读与写两种行都从这一处进。 | 算子调用：读行收 ReadingContext，写行收写那一半的上下文，两处各自一行。 | 07 |
| src/session/session_operator_list.cpp:21 the_session_row_context_rule | 上下文规则收 `const InteractionContext &`。 | 读答案：收两份 const 值。 | 07 |
| src/registration/registration.cpp:17 check_the_installed_declaration / :80 operator_modules（物理上在 src/registration，算子装配） | 两条检查钉住“一条名字恰好带两半中的一半”：既带 `reads_` 又带 `does_` 是问题，两半都不带也是问题；`operator_modules()` 把五张表（eval / fixtures / interface / render / session）一处装进注册表。 | 读答案：可写面那一组由类型与注册表共同保证——类型让读那一半拿不到可写值，注册表只校验每一条的 writes 落在闭集里、且装上的那一半与它一致；五张表仍从 `operator_modules()` 一处装。 | 07 |

本批 26 行。

另：`src/eval/operator_list.cpp`、`src/render/operator_list.cpp`、`src/fixtures/operator_list.cpp` 三个文件逐个核过，都只有工厂调用，不带声明那一格（没有 `readonly`，也没有 `set_reads` / `set_does`），所以各不落行。

#### 批 09：渲染帧与诊断读数

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/operators/registry.cpp:718 the_call.elapsed_ms | 调用事件里带这一次的耗时（`steady_clock` 前后差），与答案一起说给监听者。 | 读答案：耗时只进诊断读数，不进答案。 | 09 |
| src/render/render_frame_session_operator.cpp:29 make_render_frame_session_operator（物理上在 src/render） | 读数那一半里 `static_cast<const AppSession &>(ctx.session)` 下行成会话，再读 `the_view_of_this_call(ctx.viewport)`、`render_device_cell()`、`display_options()`，把装配、设备与显示开关直接交给渲染；拒绝时还把 `session_state_json(session, surface)` 拼进答案。 | 读答案：const 编辑数据、const 视图与派生存取（装配那一份从查询给的姿态来），设备与显示开关从视图读；拒绝的答案不再带会话快照。 | 09 |

本批 2 行。

#### 批 10：删旧路

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/session/session_decls.cpp:53 log（kCountFaceNote，SessionDeclKind::Count） | 一行“会话的账”，因为 `face_note` 非空而不装成算子；它读会话的日志。 | 删除：会话没有日志这一格；答案的 record 就是那一行。 | 10 |

本批 1 行。


## 三、前端


#### 批 03：借条与调用路径换成两份值

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/gui/session_executor.h:49 WindowSessionAccess / :53 borrow_interaction_context | 从宿主借一张可写借条，`the_surface()` 交出这一次的前台名。 | 算子调用：同一条入口，借出的是两份 const 值与派生存取的引用。 | 03 |
| src/gui/session_executor.cpp:486 WindowSessionAccess::borrow_interaction_context | `host_.borrow_a_ticket(operator_name, borrowed_surface_)`，票里带着可写会话。 | 算子调用：借条只带 const 的编辑数据与视图；现场（像素）在借条构造那一处从 `the_viewport_site()` 取。 | 03 |
| src/gui/session_executor.cpp:329 run_the_operator_call | 调前先 `the_session_of(binding.borrow_interaction_context(name))` 拿到 AppSession，记 `last_write_back().generation` 与 `carried_evidence().generation`；调后再读 `carried_evidence()` 九格与 `last_write_back()` 六格拼 outcome。 | 读答案：一次按名字的调用加答案的 record；两个世代号与十五格证据不再从会话抄。 | 03 |
| src/gui/session_executor.cpp:270 run_the_script_row | 跑完脚本后 `session.state()`、`session.views()`、`session.carried_evidence()` 直接读会话，拒绝时还再读一次。 | 读答案：一段脚本收尾由 state、views、status 三条读数答（各自是一次按名字的调用）。 | 03 |
| src/gui/session_executor.cpp:387 the_row_is_checked / :413 the_row_can_act | 勾选读 `state.preview`、`state.physics`、`state.view_attached` 与显示开关答案；能不能按读 `state.undo_cursor`、`state.undo_depth`。 | 读答案：勾选读视图那三格与显示开关答案；能不能按读答案里的撤销两格。 | 03 |
| src/gui/session_executor.cpp:227 run_the_operator_row / :462 run_menu_action | 菜单行把参数凑齐之后走 `run_the_operator_call`；落点在脚本上的那一行走 `run_the_script_row`。 | 算子调用：两条路都不变（一次按名字的调用，或一段脚本），只是参数里再没有从会话读出来的那几格。 | 03 |
| src/gui/interface_reading_operators.cpp:34 the_session_of | `static_cast<AppSession&>(ticket.writable_session)`：界面层每一条写算子从这里拿整份会话。 | 删除：写门收可写的那一份值，界面层没有第二处把 AppSession 交出来。 | 03 |
| src/gui/interface_reading_operators.cpp:39 the_session_this_call_reads | `static_cast<const AppSession&>(ticket.session)`：界面层的读数从这里拿整份会话。 | 删除：读那一半收两份 const 值。 | 03 |
| src/gui/interface_reading_operators.cpp:570 the_display_switches_answer / :578 the_panel_switches_answer / :598 the_playback_answer | 三个函数吃 `const AppSession&`，直接读 `display_options()`、`views()`、`overlay()`、`playing()` 四格。 | 读答案：三份答案只由那三条读数算子造，窗口读它上一次跟上读回来的那几份。 | 03 |
| src/gui/interface_reading_operators.cpp:65 the_reading_answer | `host.call(name, Params(), answer, surface, &problem)` 后把 `answer.answer` 交回；state 那一份里带着 world_frame、world_results_stale、changes 三格。 | 读答案：同一条路；state 那一份改成三格身份（编辑数据、视图、存盘点）加派生存取答得出的读数。 | 03 |
| src/gui/interface_reading_operators.cpp:515 the_time_view | `session.state()`、`session.the_row_model()`、`session.selected_key()`、`session.playing()` 四格直接读，再喂给控件。 | 读答案：state 与 row_model 两条答案，加视图里的游标与选择；控件只吃答案。 | 03 |
| src/gui/the_catch_up_seam.cpp:96 refresh_the_widgets | 读九条答案（state / display_switches / panel_switches / playback / row_model / timeline / handles / properties / status）后写标题、状态行、菜单勾选、视图标志、进度格子、面板与时间视图；`the_catch_up_is_running_` 防重入。 | 读答案：同一个实现只写控件（九条答案），它的两次触发是调用收尾那一次与脚本显式的那一次 refresh_widgets 调用；它不装配、不画、不泵事件、不推进游标。 | 03 |
| src/gui/the_catch_up_seam.cpp:37 attach_the_time_view / :52 the_playback_running / :58 the_export_job_is_running | 三个函数各读一条答案（timeline 的 generation、playback 的 playing 格、export_progress 的 running 格）。 | 读答案：形状不改；timeline 的 generation 那一格随批 04 换成视图身份。 | 03 |
| src/gui/shell.cpp:517 retranslate_ui / :621 build_menus | 换语言与建菜单各读三条答案（state / display_switches / panel_switches）再写菜单项。 | 读答案：两处都只读答案，不碰会话。 | 03 |
| src/gui/shell.cpp:288 console line-entered / :409 language button / :447 cancel button | 控件回调各发一次按名字的调用：console、set_language、cancel_export。 | 算子调用：三条名字不变，调用者不再顺手读会话。 | 03 |
| src/gui/shell.cpp:314 set_frame_move_callback / :317 | 时间视图拖帧与帧号回车各发一次 `set_frame`。 | 算子调用：`set_frame` 一次按名字的调用，它写视图（声明见批 07）。 | 03 |
| src/gui/shell.cpp:323 set_key_callback / :326 | 视口按键发一次 `viewport_key`。 | 算子调用：同一条名字。 | 03 |
| src/gui/shell.cpp:342 set_cell_clicked / :348 set_delete_pressed | 时间视图的菱形与删除键各发一次 `select_key`、`delete_key`。 | 算子调用：两条名字不变。 | 03 |
| src/gui/shell.cpp:365 set_row_clicked / :369 | 结构视图的一行发一次 `select_row`。 | 算子调用：名字不变。 | 03 |
| src/gui/shell.cpp:372 the_row_menu provider / :378 the_row_menu item | 两次读 state 答案（右键菜单要看那一行能不能用），后者再按名字调一次内层算子。 | 读答案：菜单那一份从窗口手里那一次跟上读回来的 state 答案取，不新开调用。 | 03 |
| src/gui/shell.cpp:613 console toggle / :617 | 视图菜单的控制台那一行翻面之后发一次 `switch_panel`。 | 算子调用：名字不变；翻的是读回来的面板开关答案。 | 03 |
| src/gui/shell.cpp:660 run_the_session_operator | 窗口自己那一处调用口：`run_the_operator_call` 之后 `apply_outcome`。 | 算子调用：不改形状。 | 03 |
| src/gui/shell.cpp:692 close_the_window_now | 收一份 AppSession，调 `session.note_quit(true, ...)` 直接写会话再关窗。 | 算子调用：`close_window` 的答案带那一行账，窗口不再拿得到会话。 | 03 |
| src/gui/shell.cpp:206 land_the_refusal / :216 note_what_this_call_did | 两个内联函数把 `session.note_refusal(...)` 与 `session.note_what_this_call_did(...)` 直接写在窗口头文件里。 | 删除：拒绝与那一行账由算子答案带回（`the_refusal` 用答案造，不写会话）。 | 03 |
| src/gui/interface_action_operators.cpp:48 run_the_close_window / :186 run_the_help / :198 run_a_console_scrap | 三个实现收 AppSession，直接 `note_quit`、`note_help_usage/about`、`note_console` 写会话的账。 | 读答案：账由答案的 record 带回；控制台那一段脚本仍是一个最外层作用域。 | 03 |
| src/gui/interface_action_operators.cpp:102 a_gesture_is_in_the_way | 读 `state.gesture_bones`、`state.gesture_morphs`、`gizmo().dragging()`：手上有没有候选姿态。 | 读视图：手势覆盖自带帧号与模型号，读视图那一格。 | 03 |
| src/gui/interface_input_operators.cpp:262 run_the_window_key | 前后比 `session.carried_evidence().generation` 判“这个键落到会话上过没有”，再用 `note_what_this_call_did`、`note_refusal` 写账。 | 读答案：这一次调用的内层落点从答案的 record 读，账不再写回会话。 | 03 |
| src/gui/interface_input_operators.cpp:389 run_the_structure_row / :516 run_the_time_cell / :554 run_the_time_key / :585 run_the_time_frame / :689 run_the_properties_field | 五处形状相同：控件先处理，再按 `carried_evidence().generation` 判内层有没有落地，拒绝走 `session.note_refusal`。 | 读答案：内层落点读答案，拒绝由答案带回。 | 03 |
| src/gui/structure_menu.cpp:92 run_the_row_menu_item / :123 run_the_structure_menu | 读 state 答案开菜单，选中之后 `window.run_the_session_operator(kDeleteModelName, ...)`；拒绝走 `land_the_refusal(session, ...)`。 | 读答案：菜单与拒绝都从答案取；内层仍是按名字的一次调用。 | 03 |
| src/gui/interface_viewport_input_operators.cpp:305 run_the_view_mouse | `session.navigate_view(navigation, site, "mmdm_viewport")`：界面层直接改会话里那台相机（第二条路）。 | 算子调用：翻成 `move_view` 的一次按名字调用；窗口只把 handled 写进控件。 | 03 |
| src/gui/interface_viewport_input_operators.cpp:346 run_the_gizmo_mouse | `session.gizmo().press/drag/release` 直接改会话的手柄与候选姿态，再 `note_gizmo_outcome` 写账。 | 写视图：手势覆盖是视图的一格，拖拽的一格是一次按名字的调用（gizmo_mouse）。 | 03 |
| src/gui/interface_viewport_input_operators.cpp:410 run_the_viewport_key | 直接拿 `session.gizmo()` 开模态拖拽、丢拖拽；确认那一格再 `run_named_action(keypose)`。 | 写视图：拖拽的开关是视图的手势覆盖；确认那一格仍是一次 keypose 调用。 | 03 |
| src/gui/shell.cpp:933 the_viewport_pixels_moved | 尺寸变了重读 display_switches 与 handles 两条答案，再把手里那一批重交一次（不重新装配）。 | 读答案：只重读那两条答案；那一对像素随下一次调用进借条。 | 03 |
| src/gui/interface_input_operators.cpp:346 run_the_window_focus / :480 run_the_structure_display / :606 run_the_time_display / :649 run_the_divider | 四条只动窗口自己的格子（焦点、三栏宽度、时间视图呈现、分隔像素），不碰会话。 | 读答案：不改；它们本来就声明成空集。 | 03 |
| src/cli/session_host.cpp:598 run_the_host | `SessionHost::the_one(...)`、`host.the_canvas_is(kCanvasWidth, kCanvasHeight)`、`port.start_the_wire`、`CliHostDrain::drain_once` 轮询。 | 算子调用：同一个宿主，画布那一对像素仍随调用进来（没有窗口那一跑没有 beat_viewport）。 | 03 |
| src/cli/temporary_session.cpp:41 run_a_script_in_a_temporary_session | 自造 `session::AppSession session`、`HostSessionAccess access(session, "script")`，再开一层 `ScriptScope(session, access)`。 | 算子调用：自造两份值与一份派生存储，借条从它借出；一段脚本仍是一个最外层作用域。 | 03 |
| src/cli/embedded_python_module.cpp:351 py_invoke_operator | `OperatorDoor::instance().the_access_of_this_script()` 取借条源，`call(name, params, result, access->borrow_interaction_context(name))`。 | 算子调用：脚本口唯一那条路，借出两份值。 | 03 |
| src/cli/embedded_python_module.cpp:278 make_result_dict | 按声明形状读 `result.answer.text()` 或 `data_json`，把 data 交回脚本。 | 读答案：不改形状。 | 03 |
| src/control/host.cpp:33 borrow_a_ticket / :37 SessionHost::call | `session_.borrow_interaction_context(name, session_access_->the_site_of_this_run(), surface)` 之后 `OperatorDoor::call(...)`。 | 算子调用：同一处，借出两份值，现场仍由 HostView 或画布说。 | 03 |
| src/control/host.cpp:17 SessionHost::SessionHost | 造 `HostSessionAccess(session_, "control")`、`port_->use_the_session(session_)`、`port_->use_the_session_access(...)`、`beat_(session_, *session_access_)` 四份都把会话交出去。 | 算子调用：宿主仍是唯一持有者；控制端口与常驻拍拿到的是口，不是会话。 | 03 |
| src/control/host_session_access.cpp:5 HostSessionAccess::borrow_interaction_context | `session_.borrow_interaction_context(operator_name, the_site_of_this_run(), surface_)`。 | 算子调用：同一条入口，交出两份值。 | 03 |
| src/control/control_port.cpp:95 use_the_session / :97 use_the_session_access / :109 session_for_cancel | 端口自己存一份 `AppSession *`（取消与“跑这一段代码”都用它）。 | 算子调用：端口不认识会话，只认识口与那一份借条源。 | 03 |
| src/control/control_port_dispatch.cpp:178 run_the_code_request | `ScriptScope(*session, *session_access)` 开一段作用域，跑完 `session->note_console(line.code, line.verdict, line.judged_yes)` 写会话的账。 | 读答案：作用域还在；note_console 那一次写删除，那一行由这一次请求的答案带回。 | 03 |
| src/control/control_port_dispatch.cpp:59 clear_the_running_one_and_the_queue | `session_for_cancel.load()->request_export_cancel()`：端口线程直接拍会话。 | 算子调用：取消走 `cancel_export` 的一条按名字调用。 | 03 |
| src/python_scripts/close_window.py:11 invoke_operator | 按名字读 state 的 dirty 格，再调 close_window、ask_choice、trigger_action。 | 读答案：调用形状不变。 | 03 |
| src/python_scripts/save_project.py:5 invoke_operator | 读 state 的 project_path，必要时 ask_path，再 save_project。 | 读答案：调用形状不变。 | 03 |
| src/python_scripts/gizmo_probe.py:11 select_bone / :12 pixel_of / :13 gizmo_mouse | 按名字调 select_bone、pixel_of、gizmo_mouse 三条。 | 算子调用：名字不变；pixel_of 的声明见批 07，投影见批 09。 | 03 |
| src/python_scripts/gizmo_window.py:11 select_bone / :13 gizmo_mouse / :17 flush | 按名字调 select_bone、pixel_of、gizmo_mouse，并在中间点名 flush 三次。 | 算子调用：flush 换成 beat_viewport（批 08）；其余名字不变。 | 03 |
| src/python_scripts/timeline_probe.py:12 set_frame / :15 play_pause / :16 play | 按名字调 set_frame 四次、play_pause、play(ticks=2)、playback。 | 算子调用：play 那一条换成两次 beat_viewport（批 08）；其余名字不变。 | 03 |
| mcp/mmdm-mcp.py:355 run | 把一段 Python 交给控制端口的 run_script，脚本里用 `mmdm.invoke_operator` 够到会话。 | 算子调用：线上形状不变（两条请求、一种答案）。 | 03 |
| tools/door.py:19 door_codes / :28 door_lines / :35 wait_for_the_export | 生成 `mmdm.invoke_operator('new_project'/'add_model'/'open_motion')` 与 export_progress 轮询那几行。 | 算子调用：名字不变。 | 03 |
| tools/check_portable_host.py:96 ask_one / :100 STATE_CODE / :485 set_frame 与 state | 把 state、set_frame、任意算子名拼成脚本，经控制端口跑。 | 读答案：调用形状不变。 | 03 |
| tools/per_command_baseline.py:78 select_bone | 拼一条 select_bone 的调用。 | 算子调用：名字不变。 | 03 |
| tools/saba_harness/fidelity.py:84 set_frame 与 dump_bones | 拼 set_frame 与 dump_bones 两条调用。 | 算子调用：名字不变。 | 03 |
| tools/check_portable_window.py:199 trigger_action / :203 set_frame | 经脚本拼 trigger_action 与 set_frame。 | 算子调用：名字不变。 | 03 |
| src/gui/shell.cpp:281 OperatorDoor::instance().listen(*this) | 窗口造出来时把自己挂到口上当第一个听众，于是每一次调用它都先听见。 | 算子调用：仍在这一处挂上口；听的是 writes 那一组，不是一个布尔。 | 03 |

本批 56 行：已迁 36 / 未迁 20（票 03 第三遍重数）。

#### 批 04：身份、派生键与作用域收尾

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/gui/the_catch_up_seam.cpp:86 note_the_scope_closed | 一段脚本收尾时，若 `the_scope.a_writing_half_ran` 或进度灯亮着就刷新控件；这也是“收尾补一刀”在前端的另一半。 | 读答案：收尾仍刷新控件一次（读一次 state 答案即可），没有“重算派生”的那一刀。 | 04 |
| src/gui/shell.h:165 writing_calls_since_the_refresh / :174 the_widget_refreshes | 窗口自己数“控件比会话旧了几条写调用”，据此说清读数是不是上一拍的。 | 删除：控件只持上一次答案，判新旧用两份值的身份。 | 04 |
| src/gui/time_view.h:168 attach_session(rows, rows_version, ..., generation) | 面板记 `attached_generation_`（会话世代号）与 `rows_version`（`state.changes`），据此判“要不要重挂”。 | 读答案：记视图身份与行模型身份两格。 | 04 |
| src/gui/time_view.cpp:592 set_rows(rows, state.changes, ...) | 行模型换了没有靠 `state.changes` 比。 | 读答案：行模型的身份自带，比身份。 | 04 |
| src/gui/structure_view.cpp:374 the_state_.state()->changes != state->changes | 结构视图拿 `changes`（会话状态的第几次）判要不要重建行。 | 读答案：比行模型身份与视图身份。 | 04 |
| src/gui/shell.cpp:1084 the_window_title / :1091 the_title_follows_the_save_point | 标题那颗星读 `state.dirty`（会话的脏那一格）。 | 读答案：比编辑数据身份与存盘点身份（两个身份不相等就是脏）。 | 04 |
| src/gui/shell.cpp:1071 write_the_session_status_line | 状态行读 `state.undo_depth`、`undo_cursor`、`physics`、`preview`、`candidate_poses` 五格。 | 读答案：五格里前三格改由撤销答案与视图格答；两句话（失败判词 / 会话读数）各来自一条答案。 | 04 |
| src/control/resident_beat.cpp:40 session_.session_generation() != the_generation_ | 常驻拍靠会话世代号判“换了一份工程”，换号就重锚日程。 | 读答案：工程的换人由宿主说（一份工程一份派生存储），日程不靠号判。 | 04 |

本批 8 行。

#### 批 05：世界与画面成为资源

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/control/resident_beat.cpp:49 session_.resident_world_beat() | 停着的那一拍推一次世界。 | 删除：世界按两把键在查询里推进，钟不再直接推它。 | 05 |
| src/control/resident_beat.cpp:51 session_.the_picture_is_the_one_in_hand(site) | 问会话“手里那一张还是不是这一拍会装出来的那一张”，据此整拍跳过。 | 删除：一拍就是一次 beat_viewport，没有“这一拍要不要装”这一问。 | 05 |
| src/control/resident_beat.cpp:73 session_.assemble_the_view(site) | 装配一次、留在会话手里，再把那一批交出去。 | 读答案：窗口按一次查询给的姿态自己装配；装配不再写进会话。 | 05 |
| src/gui/shell.cpp:975 the_window_already_holds | 比较视口手里的 `scene().frame`、`identity`、`camera_matrix_sha256`、`bone_overlay` 与刚装好的那一批。 | 删除：窗口按姿态重画，不存在“同一批交两遍”这件事。 | 05 |
| src/gui/interface_reading_operators.cpp:394 the_pair_is_the_assemblys / AppAppearance::is_the_session_version | 画面读数里带一格“我是会话此刻那一版”，按这一次调用带进来的像素对问。 | 读答案：同一份输入同一份字节，没有“旧不旧”这一格。 | 05 |
| src/gui/window_script.cpp:145 print_viewport_evidence 的 scene_frame | 把“会话站在哪一帧”与“视口手里那一批站在哪一帧”并排印出来，两者不一致就是证据。 | 读答案：两条答案的身份并排（编辑数据身份与视口那一批的身份），不再有世界帧这一格。 | 05 |

本批 6 行。

#### 批 07：声明那一格换成 writes，按算子组重写

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/gui/interface_reading_operators.cpp:773 make_the_reading / :784 make_the_writing_reading | 两个工厂：一个装只读那一半，一个装写那一半（注释写着“推世界的那两条带着写那一半”）。 | 算子调用：一个工厂加一格 writes。 | 07 |
| src/gui/interface_reading_operators.cpp:608 the_display_switches / :619 the_panel_switches / :630 the_playback | 三条读数直接读会话的三格（`display_options()`、`views()`、`playing()`），声明是 AnswerShape::Switches。 | 读视图：writes 为空集，读视图里的显示开关、面板开关、播放格。 | 07 |
| src/gui/interface_layer_operators.cpp:329 make_a_window_operator / :338 make_a_window_reading | 两个工厂把界面层那几条分成写那一半与读那一半，可见性由参数说。 | 算子调用：一个工厂加 writes；window_key、console、close_window、play 这几条今天写会话，改成写视图或只读。 | 07 |
| src/cli/api_json.cpp:103 readonly | `"readonly": <布尔>`：出口那条算子报它改不改会话。 | 读答案：报 writes 那一组（空集 / 只写视图 / 写编辑数据），不印布尔。 | 07 |
| tools/api_doc.py:387 readonly_cell | 文档的“只读”那一行只来自出口的 readonly 布尔格。 | 读答案：那一行读 writes 那一组。 | 07 |
| src/gui/interface_reading_operators.cpp:94 the_bone_pixel（pixel_of）的声明 | 装的是 `make_the_writing_reading` 那一臂（带写那一半）；一条读数带哪一半，只由“要不要装写那一半”这一条决定。 | 读答案：声明换成只读那一半，writes 为空集——它读的是画面上的一个像素，不是输入。 | 07 |
| src/gui/interface_reading_operators.cpp:845 make_the_writing_reading(kFlushOperatorName, ...) | flush 带着写那一半装上去（注释：它把画面与世界一起挪）。 | 删除：flush 这个名字，那一臂改成 beat_viewport 的写视图（批 08）。 | 07 |
| src/gui/interface_reading_operators.cpp:860 make_the_reading(kRefreshWidgetsOperatorName, ...) | refresh_widgets 装成只读那一半，但实现会写一整片控件。 | 读答案：同名算子，声明 writes 为空集（它写的是窗口，不是输入）。 | 07 |
| src/gui/interface_layer_operators.cpp:375 make_the_windows_own_operator（window / screenshot / set_language） | 三条窗口自己的算子装成只读那一半，读的是窗口。 | 读答案：形状不改；screenshot 仍是屏幕上那张图的唯一来源。 | 07 |
| src/gui/interface_input_operators.cpp:779 view_mouse / :803 gizmo_mouse / :822 viewport_key / :834 trigger_action / :848 structure_row / :870 structure_menu / :923 properties_field / :948 window_key / :981 time_cell / :1001 time_key / :1016 time_frame | 十一条输入算子用 `make_a_window_operator` 装成写那一半（其中好几条其实只动视图或只动窗口）。 | 算子调用：写视图（游标、选择、手势覆盖）或写编辑数据（落一个键）由各自的 writes 说；只动窗口的那几条写成空集。 | 07 |
| src/cli/interface_layer_operators.cpp:5 interface_layer_operators | 这个前端没有界面层，交的是空表：界面层那几条名字在这里不存在。 | 读答案：同样空表；没有窗口的一跑里 beat_viewport 与 refresh_widgets 都不存在。 | 07 |

本批 11 行。

#### 批 08：窗口的一拍 beat_viewport

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/control/resident_beat.h:44 ResidentBeat / :17 kBeatOperatorName / :20 kTheBeatSurface | 常驻拍是宿主的一口钟：每 33 毫秒开一次 `beat` 调用，再推世界、装配、交接。 | 算子调用：钟每 33 毫秒开一次 `beat_viewport`（写视图）；没有常驻对象、没有订阅表。 | 08 |
| src/control/resident_beat.cpp:38 the_beat_arrived | 一拍三件事：播放就开一条 `beat` 调用，停着就 `resident_world_beat()`，然后按 `the_picture_is_the_one_in_hand` 决定交接还是跳过，最后排下一拍。 | 算子调用：一次 `beat_viewport`（推实时预览、装配、画视口、泵事件），然后排下一拍。 | 08 |
| src/control/resident_beat.cpp:62 open_the_playback_call | 为播放另开一条 `beat` 调用（借一张票、进口、判词由算子写）。 | 删除：播放那一格并进 `beat_viewport`，一拍一条调用。 | 08 |
| src/control/resident_beat.cpp:72 hand_the_picture_over | `view->take_the_batch(ViewportScene(assembled.scene), display_options)`：把会话装好的那一批交给窗口。 | 删除：没有交接那一拍；窗口从一次查询拿一份姿态。 | 08 |
| src/control/resident_beat.cpp:84 advance_the_schedule | 钟的日程（到点时刻、走过的拍数、欠了多少）住在宿主这一侧。 | 算子调用：日程仍住宿主；到点那一次调用是 beat_viewport，不再分两条。 | 08 |
| src/control/host.h:21 HostView / :33 take_the_batch / :35 the_beat_was_skipped | 宿主与窗口之间那一份契约：宿主装配好一批字节交下来，窗口只上屏；整拍跳过时只交显示开关。 | 删除：这两个回调没有对象；窗口自己装配、自己画（`modal_is_up` 与 `the_viewport_site` 两格留下）。 | 08 |
| src/control/host.h:70 the_beat_arrived / :72 use_the_beat_clock | 宿主把“这一拍到了”转给常驻拍，把这一跑的事件循环交的钟装上去。 | 算子调用：同一口钟，转给的是 `beat_viewport` 那次调用。 | 08 |
| src/gui/window_beat_clock.cpp:6 WindowBeatClock | 一个 QTimer，`arm_after` / `stop` 由宿主的日程说；到点叫 `HostBeatClock::the_beat_arrived`。 | 算子调用：同一个钟，到点开的是 `beat_viewport`；脚本显式走一拍走同一个实现。 | 08 |
| src/gui/interface_action_operators.cpp:159 run_the_beat | `beat` 那条算子的实现：`the_playback_walks_a_beat` 推一格，再让时间视图落帧。 | 写视图：`beat_viewport` 的实现，写的是视图里的游标（播放时它就是推进游标的那一处）。 | 08 |
| src/gui/interface_action_operators.cpp:58 the_playback_walks_a_beat | `session.the_playback_walks_a_beat()` 把游标与世界往前带一格，走到末帧就让播放停；`time_view.the_beat_landed(sample, ...)` 交给控件。 | 写视图：推一拍写视图的游标；世界由姿态查询推进，控件读姿态那一份答案。 | 08 |
| src/gui/interface_action_operators.cpp:65 run_the_play | `play(ticks)`：`note_the_playback(true)`、循环 `the_playback_walks_a_beat`、`note_the_playback(false)`、再 `note_playback(ticks, from, to, frame)` 写账。 | 算子调用：ticks 次 `beat_viewport`，答案由那几次调用各自带回。 | 08 |
| src/gui/interface_action_operators.cpp:122 run_the_play_pause | `session.note_the_playback(!was)` 直接写会话的播放格，先判 `a_gesture_is_in_the_way`。 | 写视图：播放格是视图的一格，`play_pause` 写它；拿着候选姿态时按名拒绝。 | 08 |
| src/gui/interface_reading_operators.cpp:377 the_catch_up（flush） | `window.pump_the_beat()` 踢一拍、泵事件循环，再读 `viewport->scene()`、`session.the_view()`、`viewport->report()` 与 `viewport_scene_digest(scene)` 拼答案。 | 写视图：`flush` 这个名字删除，要画面的人显式调一次 `beat_viewport`，答案读那一次调用给的姿态。 | 08 |
| src/gui/interface_reading_operators.cpp:795 pump_the_beat_once | `the_catch_up(*this, session, surface)`：flush 与 pixel_of 两条读数共用的那一次泵。 | 算子调用：`beat_viewport` 的实现一处，两处调用者都改成按名字叫它。 | 08 |
| src/gui/the_catch_up_seam.cpp:152 pump_the_beat / :162 kick_the_beat | `kick_the_beat` 让宿主那一拍照刻发生（`host_.the_beat_arrived()`），`pump_the_beat` 再更新视口、泵事件循环。 | 删除：一次 `beat_viewport` 调用就是“现在走一拍并把画面画出来”，没有踢与泵两步。 | 08 |
| src/gui/the_catch_up_seam.cpp:167 take_the_batch / :182 the_beat_was_skipped | 窗口收下宿主装配好的那一批（`viewport_->set_scene(...)`），跳过时只换显示开关再重画。 | 删除：窗口自己按姿态装配；`arm_beat_present` 与 `set_display_options` 那一半留在窗口自己那一处。 | 08 |
| src/gui/shell.cpp:496 host_.attach_the_view(this) / :497 use_the_beat_clock | 窗口把自己交给宿主当视口，并交出一口 Qt 时钟。 | 算子调用：时钟那一格留着；“把自己交给宿主当视口”那一条只剩像素与模态两格。 | 08 |
| src/gui/shell.h:159 kick_the_beat / :161 pump_the_beat | 窗口头文件里那两条“让这一拍现在发生”的公开入口。 | 删除：显式走一拍是 `beat_viewport` 的一次按名字调用。 | 08 |
| mcp/mmdm-mcp.py:363 shot_code | 一段固定代码：`flush`、`refresh_widgets`、`screenshot(path)` 三条连调。 | 算子调用：第一条换成 `beat_viewport`；第二条与第三条不改（屏幕那张图只有 screenshot 一处来源）。 | 08 |
| tools/check_portable_window.py:208 flush | 窗口验收脚本里点名 `flush` 拿一张新画面。 | 算子调用：换成 `beat_viewport`。 | 08 |
| src/python_scripts/gizmo_window.py:17 / :20 / :23 flush | 三段之间各点名一次 flush 取新画面。 | 算子调用：三处都换成 `beat_viewport`。 | 08 |
| src/python_scripts/timeline_probe.py:16 play(ticks=2) | 一条 `play` 让时间轴走两拍。 | 算子调用：两次 `beat_viewport`。 | 08 |
| src/gui/the_catch_up_seam.cpp:64 note_the_call | 口上的监听者：按 `the_call.readonly` 判“改没改会话”、按 `depth != 1` 判最外层，再给 flush、beat 与九条读数各开一条例外，最后 `refresh_the_widgets()`。 | 算子调用：收尾那一次触发只看事件的 writes 那一组（空集就不刷控件），刷的仍是 refresh_widgets 那一处实现；窗口的钟与控件因此正交，例外表整片消失。 | 08 |

本批 23 行。

#### 批 09：渲染帧与诊断读数

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/gui/interface_reading_operators.cpp:831 the_upload_ledger（viewport_ledger） | 读视口这一侧的真上传账（每一批的字节、骨矩阵行数、叠加层重建次数），与画面那几格一起印。 | 读答案：搬进诊断读数（它不是语义的一部分，也不进判据）。 | 09 |
| src/gui/interface_reading_operators.cpp:76 the_beat_cells_json | 把 `beat_handovers`、`geometry_handovers`、`beat_count`、`schedule_lag_ms` 四格拼进 flush 与视口账本的答案。 | 读答案：四格搬进诊断读数；答案本体只剩值。 | 09 |
| src/gui/interface_reading_operators.cpp:196 the_empty_ledger_is_not_green / :398 the_pair_is_the_assemblys | 画面读数的答案里带“这一对像素是不是装配的那一对”“上传记了几次”这类账。 | 读答案：账进诊断读数；画面答案只留姿态、帧与那一批的身份。 | 09 |
| src/gui/window_script.cpp:331 physical.pose_sha256 | 探针把 `state.pose_sha256`（姿态的廉价水印）印在每一步的证据行里。 | 读答案：换成姿态那一份答案的身份；它不是语义，只在诊断读数里。 | 09 |
| src/gui/screenshot.cpp:capture_a_shot（经 MainWindow::capture_a_shot） | `capture_screenshot(*this, request)` 抓整窗成 PNG，答案里带字节、sha256、是否重采样。 | 算子调用：`screenshot(path)` 一次按名字的调用；它是屏幕上那张图的唯一来源，仍只在界面层。 | 09 |
| src/gui/interface_reading_operators.cpp:96 the_bone_pixel 里的 session.gizmo().project_bone_pixel | 投影先把世界推到这一帧（`project_bone_pixel(bone, ctx.viewport)`）再记下那一对像素，于是这条读数必须拿写那一半。 | 读答案：投影吃一次姿态查询给的姿态，世界按两把键推进；推了几帧、是重建还是快照恢复进诊断读数。 | 09 |

本批 6 行。

#### 批 10：删旧路

| 位置 | 旧写法 | 新写法 | 归属批次 |
| --- | --- | --- | --- |
| src/gui/the_catch_up_seam.cpp:66 if (the_call.name == kFlushOperatorName) return | 监听者里给 flush 开一条例外：它泵画面，不算“控件比会话旧”。 | 删除：flush 这个名字不在，例外也没有对象。 | 10 |
| src/gui/the_catch_up_seam.cpp:79 if (the_call.name == kBeatOperatorName) return | 监听者里给 `beat` 开一条例外：每一拍不整片重写控件。 | 删除：`beat_viewport` 与控件是两条正交的算子，谁也不叫醒谁。 | 10 |
| src/gui/shell.h:329 the_catch_up_is_running / :331 writing_calls_since_the_refresh | 窗口自己记“刷新正跑着”“控件落后几条写调用”两格。 | 删除：两条正交算子之后没有“跑到一半”这件事。 | 10 |
| src/gui/interface_reading_operators.cpp:56 kFlushOperatorName = "flush" | 一处名字常量，四份读者（窗口、脚本、mcp、验收脚本）。 | 删除：名字改成 `beat_viewport`，旧名不再存在。 | 10 |
| src/gui/session_executor.cpp:370 the write-back 六格 / :353 carried evidence 九格 | 调用收尾从会话抄一遍“写回的那一笔”与“携带的证据”，拼进 outcome。 | 删除：答案的 record 已经带着它们。 | 10 |
| src/gui/shell.cpp:1122 show_help_payload 里的 help_display 账 | 窗口自己记“帮助显示了几次、面板在不在”，与答案无关。 | 删除：那一份账没有读者（帮助正文由答案带）。 | 10 |
| src/control/host.cpp:44 the_beat_arrived / :48 beat_hand_overs / :50 beat_count / :52 schedule_lag_ms | 宿主把自己那口钟的四个数交出去，给 flush 与视口账本印。 | 读答案：四个数只进诊断读数；`the_beat_arrived` 那一格换成按名字开 `beat_viewport`。 | 10 |

本批 7 行。


## 合并裁定

声明那一格以第二节（算子层）的行为准：第一节 07 批按行区间复述的是同一批声明，判词与本节一致，两处的差别只在「按会话上哪一格归类」与「按算子族归类」。

两份账本在 `session_decls.*` 上有六处判得不一样。按今天的代码与叶子清单裁定如下，票 06 的 `writes` 表以这一节为准：

- `switch_physics` 写编辑数据（`{document}`）：物理档是编辑数据的一片叶，换档就是换它，不是换视图。
- `reset_physics` 的 writes 是空集：它重建世界，世界是派生存储里的资源，两份输入一个字节不动。
- `switch_panel` 的 writes 是空集：面板与滚动位置属于窗口，不属于视图，于是它没有输入可写。
- `render_display` 写视图（`{view}`）：显示开关是视图的一格。
- `set_render_device` 的 writes 是空集：它自己声明「不是一次编辑、不进工程文件」，渲染器是宿主事实，进诊断读数。
- `log` 不是一条算子：它是 `SessionDeclKind::Count` 那一行，不装成算子，票 06 的表里因此没有它这一行。

## 总计

| 批次 | 行数 |
| --- | --- |
| 02 | 101 |
| 03 | 101 |
| 04 | 43 |
| 05 | 29 |
| 07 | 48 |
| 08 | 32 |
| 09 | 25 |
| 10 | 18 |
| 全文 | 397 |

每一批的末尾各自写着该批行数；会话层 217 行、算子层 63 行、前端 117 行。
