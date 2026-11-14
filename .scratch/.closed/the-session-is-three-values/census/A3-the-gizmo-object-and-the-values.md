# A3 普查：手柄对象（GizmoSession）与三份值自身

只读普查。没有改动 src/、tests/、CMakeLists、docs/ 与任何产品代码；本次只写了这一个文件，没有构建、没有跑测试、没有跑 mmdm.exe。

## 普查口径

格 = 一个数据成员声明（成员变量、struct 字段），一行算一格；同一行声明两个字段的（例如 `int width = 0, height = 0;`）算一格。访问器、`constexpr`/`static const` 常量、`using` 别名、函数声明、`enum` 不算格。

这本报告数的是"今天住在会话对象图上的格"里属于我这片的那一块：手柄对象的六个成员，加上三份值自身的每一个成员，加上被它们按声明持有的成员结构（Selection、SelectedKey、AppViewFlags、UndoEntry、SavePoint）的字段。后四个展开是这张票点名要的（"选择有几处家"、"存盘点"、"史的一格是什么"），其余结构体不展开，理由见本节末。

数格的命令原文（在仓库根跑；awk 的 owner 白名单就是这十二个类型）：

```bash
awk '
BEGIN {
  split("GizmoSession View AppViewFlags Selection SelectedKey EditData ModelValue ModelRecord EditStack UndoEntry EditHistory SavePoint", want, " ");
  for (i in want) keep[want[i]] = 1;
  owner = ""; kind = ""; sec = "";
}
match($0, /^(class|struct) [A-Za-z_]+ \{/) {
  kind = ($1 == "class") ? "class" : "struct";
  owner = $2; sec = (kind == "class") ? "wait" : "data";
  next;
}
owner != "" && $0 ~ /^};/ { owner = ""; kind = ""; sec = ""; next; }
owner != "" && kind == "class" && $0 ~ /^  private:/ { sec = "data"; next; }
owner != "" && kind == "struct" && sec == "data" && $0 ~ /\(/ { sec = "stop"; next; }
owner != "" && sec == "data" && keep[owner] && $0 ~ /^    [A-Za-z_][A-Za-z0-9_:<>]*(<[^;]*>)?[ \t]+[ *&]*[A-Za-z_][A-Za-z0-9_]*([ \t]*=[^;]*)?;$/ {
  print FILENAME ":" FNR "\t" owner "::" $0;
}' src/session/gizmo_session.h src/session/view.h src/core/edit_data.h src/session/undo.h src/session/edit_history.h | wc -l
58
```

分类型的读数（同一条命令去掉 `| wc -l`，按 owner 归并）：

| 类型 | 文件 | 声明的行 | 格数 |
| --- | --- | --- | --- |
| GizmoSession | src/session/gizmo_session.h | 444-450 | 6 |
| View | src/session/view.h | 90-101 | 12 |
| AppViewFlags | src/session/view.h | 42-45 | 4 |
| Selection | src/session/view.h | 28-33 | 6 |
| SelectedKey | src/session/view.h | 20-22 | 3 |
| EditData | src/core/edit_data.h | 99-105 | 7 |
| ModelValue | src/core/edit_data.h | 59-64 | 6 |
| ModelRecord | src/core/edit_data.h | 36-40 | 5 |
| EditStack | src/session/undo.h | 62-64 | 3 |
| UndoEntry | src/session/undo.h | 23-25 | 3 |
| EditHistory | src/session/edit_history.h | 35-36 | 2 |
| SavePoint | src/session/edit_history.h | 42 | 1 |
| 合计 | | | 58 |

主表行数（写完之后数这份文件自己）：

```bash
$ grep -cE '^\| `[A-Za-z]' .scratch/the-session-is-three-values/census/A3-the-gizmo-object-and-the-values.md
58
```

两个合并口径，供与 A1 那张表对齐时换算：

- 把"被持有的结构体"整体记一格（A1 的做法）：AppViewFlags 4→1（记在 View::panels_ 上）、Selection 6→1（View::selection_）、SelectedKey 3→1（Selection::key）、UndoEntry 3→1（EditStack::entries_ 的元素），58 格并成 46 个不同的格。本表不先合并，因为这张票要按成员回答"选择/存盘点/史的一格"。
- 不数载荷：一次装配、一次读数、一次调用的结构体不是对象图上的格——GizmoOp（gizmo_session.h:40）、GizmoOpResult（:86）、GizmoUploadEvidence（:62）、GizmoPoseFields（:23）、GizmoSkippedBone（:80）、GizmoPoseEditRequest（:33）、GizmoSessionRequest（:202）、GizmoSession 里的嵌套 GizmoModel（:240）与 TakeoverSubject（:414）与 BonePixelProjection（:270）、GizmoGesture（gizmo_gesture.h:49，30 格，住在宿主上 control/host.h:134）、GizmoDragSpec/GizmoBoneKey/GizmoDragBone/GizmoDragController（gizmo_gesture.h:15,23,30,38）、Ray/FixedAxisProjection/PickCandidate/PickDecision/PickResult/CameraGazePick（selection.h:17,41,66,90,107,123）、gizmo.h 的九个结构、edit_data_write.h 的十个写请求、view_write.h 的十二个门（全是函数）。它们的家在持有它的那一格或那一次调用，不是独立的一处事实；GizmoGesture 自己就这么说（gizmo_gesture.h:46-48：会话一个字节都不留）。
- 不数的子值：View 按声明持有的 GestureOverride、EditorCamera、cpu_render::DisplayOptions，EditData 持有的 StaticValue/MotionValue/GraphValue/CameraTrackValue/ProjectValue/PhysicsProfile，声明都在 src/core/，不在我这次覆盖的文件里，展开留给 core 那张表。它们整体各记一格（本表第 22、25、27、32-38 行）。

与旧数字的差：

- handoff/旧普查（.scratch/session-as-values/migration/inputs.md:796）列了 gizmo_session.h 上 22 格（transform_、drag_start_/drag_parent_world_/drag_bones_/drag_main_/drag_controller_、drag_spec_/drag_armed_/grab_spec_/grab_mode_/grab_armed_/dragging_、gesture_group_/candidate_seed_bone_/candidate_seed_pose_sha256_/candidate_seed_bone_world_、site_、request_、evaluated_frame_、the_operator_session_/playback_runs_/overlay_on_）。今天只有 6 格：17 格搬进了调用者手上那份 GizmoGesture（site、frame、evaluated_frame、transform、drag_start、drag_parent_world、drag_bones、drag_main、drag_controller、group、drag_spec、drag_armed、dragging、grab_spec、grab_mode、grab_armed、candidate_seed_bone、candidate_seed_pose_sha256、candidate_seed_bone_world 里对应的那几格），overlay_on_ 归了 View::overlay_（gizmo_session.h:290 现在转发），request_ 变成了 adopt 的形参（:225、:171），只剩 the_operator_session_ 与 playback_runs_ 原样。旧数字不是权威，我这个 6 是数出来的。
- handoff 的"AppSession 14 格"不在我的范围（A1 那张表数了一遍也是 14）；"约 256 个形参位"是算子签名的参数位，我没有复核，也不宣称。
- 一处与 A1 的读数不一致，合并时要核：A1 把 GizmoGesture 记成 23 格（A1 口径 §不数的三类第 1 条），我按同一条命令数是 30 格（`sed -n '50,81p' src/session/gizmo_gesture.h | grep -cE '^    [A-Za-z_].*;$'` → 30）。两者都不进这两张表，但"宿主手里那条手势现场有多大"这句要用一个数。

判"视图 / 编辑数据"的一把全仓尺子，先在这里贴出来，后面省得每行重说：工程文件的读写里没有视图——`grep -n 'preview\|panel\|display\|overlay\|selection\|cursor' src/session/project_file.cpp src/session/project_file_json.cpp src/session/project_file_internal.h` 零命中；`grep -rn 'preview' src/core/project_value.h src/core/project_value.cpp` 也零命中。于是 View 的每一格都不进盘上的字节，而 EditData 的每一格都进（project_file_json.cpp 按 ProjectValue 的成员逐段写）。

## 主表

| 格 | 文件:行 | 类型 | 去处 | 写者 | 读者 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| `GizmoSession::timeline_` | src/session/gizmo_session.h:444 | `TimelineSession &` | 删 | src/session/gizmo_session.cpp:159（构造初始化列表，唯一写点；引用不能重绑） | 访问器 src/session/gizmo_session.h:231,232；131 个调用点：src/session/gizmo_session.cpp 37 处、src/session/gizmo_session_ops.cpp 48 处、src/session/gizmo_session_controllers.cpp 12 处、src/session/gizmo_session_camera.cpp 4 处、src/operators/gizmo_actions.cpp 29 处、src/operators/the_readings.cpp:363 1 处 | 为够到会话而缝的三条线里的第一条：机器手上攥着会话，就有了绕过算子读写会话的第二条路。目标形状里机器收三份 const 值加派生存储（spec:69）。它读到的 edit()/view()/undo_stack()/evaluator() 全是会话的事实，不是机器的事实。 |
| `GizmoSession::the_operator_session_` | src/session/gizmo_session.h:445 | `AppSession *` | 删 | src/session/gizmo_session.h:228（setter，唯一调用 src/session/project_layer.cpp:27） | src/session/gizmo_session.h:229（getter）→ src/operators/gizmo_actions.cpp:383,400,457,538,648,711 | 七处读者都把它当第一实参递给写回门（apply_edit_request / apply_morph_edit_request / apply_camera_key_request / WritingContext / apply_takeover_request）；目标里写回门就是算子本身，参数是三份值，这条指针没有可递的东西。A1 的 4.7 第二条同一结论。 |
| `GizmoSession::log_` | src/session/gizmo_session.h:446 | `std::vector<std::string>` | 删 | src/session/gizmo_session.cpp:162（note 的 push_back，全仓所有 gizmo 行都从这里进）、:175（adopt 清空） | 零。访问器 src/session/gizmo_session.h:233 全仓零调用者（`grep -rn 'gizmo[^;]*log(' src` 无命中） | 结果不是状态（spec:72）：行里装的是某一步的拒绝文本——拒绝已经同时写进答案与这里（refuse_the_write：src/session/gizmo_session_ops.cpp:724 写 result.error、:725 写 note()），同一句两个家——与装载那一刻的观察（gizmo_session.cpp:179-215 那段 INFO/WARN 就是"这一刻看到了什么"）。零读者说明它已经只是写给自己；那一步的答案才是它的家。 |
| `GizmoSession::timeline_log_seen_` | src/session/gizmo_session.h:447 | `std::size_t` | 删 | src/session/gizmo_session.cpp:168、:176 | src/session/gizmo_session.cpp:166（同一函数内） | 它唯一的用途是把另一本账抄进 log_（:164-169），而那个函数的唯一入口 drain_timeline_log（声明 :361）全仓零调用者：游标在死函数里转一圈。连 drain_timeline_log 一起删。 |
| `GizmoSession::playback_runs_` | src/session/gizmo_session.h:448 | `std::function<bool()>` | 删 | src/session/gizmo_session.h:288（setter，唯一调用 src/session/project_layer.cpp:25） | src/session/gizmo_session_ops.cpp:151 | 它不持事实：那个 lambda 只读 ProjectLayer::playing_（那一格的事实与去处见 A1 主表）。目标里"在不在播"由视图那份 const 值直接回答（A1 的 4.7 第三条），回调与它包住的 this 一起死。它落在 视图/宿主面 哪一边取决于 A1 的 6.3，见本报告 6.2。 |
| `GizmoSession::gesture_assembly_` | src/session/gizmo_session.h:450 | `ViewportAssembly` | 派生存储 | src/session/gizmo_session.cpp:174（adopt 重置）、:484（作 out 参数交给装配器原地覆写） | src/session/gizmo_session.cpp:484 | 装配是从三份值加资产算出来的派生；留一格只为原地覆写省一次分配（:483 的注释自己说"常驻那一份"）。派生值的家是宿主唯一持有的派生存储（spec:68），会话不留一份。 |
| `SelectedKey::present` | src/session/view.h:20 | `bool` | 视图 | src/session/app_session_keys.cpp:53（`selection.key = SelectedKey{true, asked, frame}`，三格一次写）、src/operators/edit_actions.cpp:355（清） | src/session/view.cpp:20（进 identity_ 与 picture_key_ 的载荷）、src/session/app_session.h:533（selected_key() 的唯一复制口）→ src/operators/edit_actions.cpp:287、src/gui/interface_input_operators.cpp:535 → src/gui/time_view.cpp:976 | view.h:17-18 自己说它不是编辑、不进工程文件，但下一次写要落在它那一笔上，所以归视图。唯一写点就是那一次赋值，没有第二个家。 |
| `SelectedKey::row` | src/session/view.h:21 | `std::string` | 视图 | src/session/app_session_keys.cpp:53、src/operators/edit_actions.cpp:355 | src/session/view.cpp:21、src/session/app_session.h:533 → src/operators/edit_actions.cpp:295,298、src/gui/time_view.cpp:977 | 行身份（哪一行的那一笔键）；读者拿它去定位与拒绝（edit_actions.cpp:295-298 点名这一行不是行身份时要拒）。视图事实。 |
| `SelectedKey::frame` | src/session/view.h:22 | `FrameIndex` | 视图 | src/session/app_session_keys.cpp:53、src/operators/edit_actions.cpp:355 | src/session/view.cpp:22、src/session/app_session.h:533 → src/operators/edit_actions.cpp:304,308,322、src/gui/time_view.cpp:978 | 与 View::cursor_ 不是重复：游标说"停在哪一帧"，这一格说"选中的那一笔键在哪个帧"，两格今天可以不同（选中一笔键同时把游标挪过去，但写法是两次写）。视图事实。 |
| `Selection::model_identity` | src/session/view.h:28 | `int` | 视图 | src/session/view_write.cpp:159、:165（清空与换模型各一处）；其余门保留旧值（view_write.cpp:65,91,111,137,150,170 的 `Selection next = old`） | src/session/readings.cpp:16、src/session/app_session.cpp:569,585、src/operators/edit_actions.cpp:400、src/operators/gizmo_actions.cpp:133,217,328,337,501、src/session/gizmo_session.h:352、src/session/gizmo_session_camera.cpp:95、src/session/gizmo_session_controllers.cpp:35、src/session/gizmo_session_ops.cpp:691、src/session/view.cpp:110,130（哈希） | "当前模型"只从这一格认（gizmo_session.h:352：model_index 就是 index_of_the_model(selection().model_identity)）；它不进工程文件、不进撤销栈，是看的样子。视图。 |
| `Selection::bones` | src/session/view.h:29 | `std::vector<BoneIndex>` | 视图 | src/session/view_write.cpp:72,76,78,82,99,119,125,129,137,144,151,171（每个门造新 Selection，经 17 处 write_the_selection 落进 View） | src/session/gizmo_session.h:355、src/session/gizmo_session.cpp:511,520、src/session/gizmo_session_ops.cpp:137,167,222,537,684,963、src/session/gizmo_session_controllers.cpp:216、src/session/gizmo_session_camera.cpp:20、src/operators/gizmo_actions.cpp:206,228,243,244,248、src/session/view.cpp:110,130 | 骨那一组是纯看的选择：不进撤销栈、不进工程文件；写只有一条门（write_the_selection），落点只有一处（View::selection_）。视图。 |
| `Selection::controller` | src/session/view.h:30 | `std::string` | 视图 | src/session/view_write.cpp:66,94-102,120,126,143,151 | src/session/gizmo_session_controllers.cpp:109,184,216、src/session/gizmo_session_camera.cpp:20、src/session/gizmo_session_ops.cpp:335,338,339,461,462,537,543,544,573,754,755,756、src/session/gizmo_session.cpp:520、src/operators/gizmo_actions.cpp:206,480、src/operators/session_actions.cpp:323、src/session/readings.cpp:80、src/session/view.cpp:110,130 | 控制器名字即身份，与骨、形态互斥（view_write.cpp:99-102 一次清掉另两格，保证"只有一组在兼任"）；同一处家。视图。 |
| `Selection::morphs` | src/session/view.h:31 | `std::vector<std::string>` | 视图 | src/session/view_write.cpp:67,112,118-130,144,152 | src/session/app_session_edit.cpp:492、src/session/gizmo_session_camera.cpp:21、src/session/view.cpp:110,130 | 形态那一组与骨那一组同形（一次点击可以加选）；没有第二处存它。视图。 |
| `Selection::on_the_scene_camera` | src/session/view.h:32 | `bool` | 视图 | src/session/view_write.cpp:68,101,121,127,139,145,153 | src/session/gizmo_session_camera.cpp:23、src/session/gizmo_session_ops.cpp:537、src/session/readings.cpp:81、src/operators/the_readings.cpp:67,327、src/session/app_session_view.cpp:54、src/session/view.cpp:110,130 | 它决定回车写的是镜头键（gizmo_session_camera.cpp:19-24），但仍是"选中的是谁"：一条视图事实，落笔的产物才是编辑数据。 |
| `Selection::key` | src/session/view.h:33 | `SelectedKey` | 视图 | src/session/app_session_keys.cpp:53、src/operators/edit_actions.cpp:355 | src/session/view.cpp:20-22、src/session/app_session.h:533 | 声明层面它是一格（类型 SelectedKey），内容由前 3 行逐格交代；合并口径下这一格与那 3 行只算一格。视图。 |
| `AppViewFlags::viewport` | src/session/view.h:42 | `bool` | 视图 | src/session/app_session_view.cpp:415（可写那一支就地改一份拷贝）→ :422 write_the_panels；src/session/app_session_load.cpp:140（换文档时把 standing 的四格搬进新 View） | src/session/view.cpp:70-75（哈希）、src/session/view.cpp:138-154（the_panel_cell，画与读同一条）、src/session/app_session_view.cpp:414,427、src/gui/interface_reading_operators.cpp:521 | 面板开关是看的方式：不进工程文件（project_file*.cpp 里 panel 零命中），写只有一条门（write_the_panels），四处开关的读法只有 the_panel_cell 一处。视图。 |
| `AppViewFlags::timeline` | src/session/view.h:43 | `bool` | 视图 | 同上一行 | 同上一行 | 同上一行。 |
| `AppViewFlags::panels` | src/session/view.h:44 | `bool` | 视图 | 同上一行 | 同上一行 | 同上一行。 |
| `AppViewFlags::console` | src/session/view.h:45 | `bool` | 视图 | 同上一行 | 同上一行 | 同上一行。 |
| `View::cursor_` | src/session/view.h:90 | `FrameIndex` | 视图 | src/session/view_write.cpp:8-13（write_the_cursor），唯一实际调用 src/session/timeline_gesture.cpp:66；构造期初值 src/session/view.cpp:94 | src/session/readings.cpp:115、src/session/timeline.h:609、src/session/view_write.cpp:9,16,21,26,31,36,41,46,51,58（作为下一次写的入参）、src/session/view.cpp:109,129（哈希） | 游标是"停在哪一帧"，而且它不是帧的键的一部分（view.h:78-80：the frame is already the key），所以它只改看的地方、不改这一帧的答案。视图。 |
| `View::selection_` | src/session/view.h:91 | `Selection` | 视图 | 17 处 write_the_selection：src/operators/edit_actions.cpp:356、src/operators/gizmo_actions.cpp:136,247,611、src/session/app_session_keys.cpp:54、src/session/gizmo_session.cpp:177,391,396、src/session/gizmo_session_ops.cpp:61,72,85,116,119,123,974,982,989 | 15 处读：src/session/gizmo_session.h:353、src/operators/session_actions.cpp:323、src/operators/the_readings.cpp:67,327、src/session/app_session.cpp:569,585、src/session/app_session.h:533、src/session/app_session_edit.cpp:492、src/session/app_session_keys.cpp:52、src/session/app_session_view.cpp:54、src/session/readings.cpp:16,80,81、src/session/view_write.cpp:11,16,21,26,31,36,41,46,51,58、src/session/view.cpp:110,130 | 全仓唯一持有 Selection 的格（`grep -rn 'Selection [a-z_]*;' src` 只命中 view.h:91）。"选择住在拾取会话里"（src/session/project_layer.h:33 那句注释）是过期的副本：GizmoSession 六个成员里没有选择，selection() 只是转发（gizmo_session.h:353）。视图。 |
| `View::gesture_` | src/session/view.h:92 | `GestureOverride` | 视图 | src/session/view_write.cpp:20-23（write_the_gesture），调用点 src/session/timeline_gesture.cpp:57,66,96；src/session/view_write.cpp:55-60（write_the_framing_handed_back），调用点 src/session/timeline.cpp:1039 | src/session/timeline.h:656,657,723、src/session/timeline.cpp:1057,1140、src/session/timeline_gesture.cpp:29,81,94,109、src/session/timeline_world.cpp:324,426,503、src/session/view_write.cpp:11,16,26,31,36,41,46,51,56、src/session/view.cpp:111,122,131 | 候选姿态是"手上还没落笔的那一份"：进求值、不进编辑数据、不进撤销栈（timeline.h:656-657 与 core/gesture_override.h 的说法一致）。视图。 |
| `View::preview_` | src/session/view.h:93 | `std::string` | 视图 | src/session/view_write.cpp:25-28（write_the_preview），调用点 src/session/timeline.cpp:233、src/session/timeline_world.cpp:240 | src/session/app_session.h:499、src/session/app_session_readings.cpp:267,316、src/session/app_session_view.cpp:36、src/session/readings.cpp:83、src/session/timeline.h:551,619,683、src/session/timeline_digest.cpp:619、src/session/timeline_world.cpp:225,346、src/session/view_write.cpp:11,16,21,31,36,41,46,51,58、src/session/view.cpp:112,123 | 预览起点是看的方式（不进工程文件），但它同时决定求值的世界起点（timeline.h:619）⇒ 它改的是烘焙出来的字节。按 spec 的"看的方式"记视图，矛盾与拍板点见 6.1。 |
| `View::attached_` | src/session/view.h:94 | `bool` | 视图 | src/session/view_write.cpp:30-33（write_the_view_attachment），调用点 src/session/timeline.cpp:187,204 | src/session/app_session_load.cpp:138、src/session/timeline.h:717、src/session/view_write.cpp:11,16,21,26,36,41,46,51、src/session/view.cpp:113,132 | 视口用谁的取景，纯看；换文档时它被特意保留（timeline.cpp:203-204：它说"这台机器怎么看"，不是"这份文档是什么"）。视图。 |
| `View::editor_camera_` | src/session/view.h:95 | `EditorCamera` | 视图 | src/session/view_write.cpp:35-38（write_the_editor_camera），调用点 src/session/timeline.cpp:183；src/session/view_write.cpp:55-60（write_the_framing_handed_back），调用点 src/session/timeline.cpp:1039 | src/operators/the_readings.cpp:85,345、src/session/app_session_view.cpp:176,196、src/session/gizmo_session_ops.cpp:54、src/session/timeline.cpp:1026,1029、src/session/timeline.h:712、src/session/viewport_scene.cpp:1123、src/session/view_write.cpp:11,16,21,26,31,41,46,52,58、src/session/view.cpp:114,133 | 编辑器机位是看的方式；场景相机的镜头键才是编辑数据（下一段 EditData::camera_track_），两件事两处家。视图。 |
| `View::panels_` | src/session/view.h:96 | `AppViewFlags` | 视图 | src/session/view_write.cpp:40-43（write_the_panels），调用点 src/session/app_session_view.cpp:422；src/session/view_write.cpp:50-53（write_the_ways_of_looking），调用点 src/session/app_session_load.cpp:140 | src/session/app_session_view.cpp:414,427、src/gui/interface_reading_operators.cpp:521、src/session/view_write.cpp:11,36,41,52 | 四格面板开关的整体（逐格见前四行）；视图。 |
| `View::display_` | src/session/view.h:97 | `cpu_render::DisplayOptions` | 视图 | src/session/view_write.cpp:45-48（write_the_display），调用点 src/session/app_session_view.cpp:434；src/session/view_write.cpp:50-53，调用点 src/session/app_session_load.cpp:140 | src/session/app_session.h:523、src/session/app_session_view.cpp:435、src/gui/interface_reading_operators.cpp:513、src/session/view_write.cpp:12,17,22,27,32,37,42,52,59 | 显示开关（gizmo/grid/axes）是看的方式；不进工程文件。视图。 |
| `View::overlay_` | src/session/view.h:98 | `bool` | 视图 | src/session/view_write.cpp:45-48，调用点 src/session/app_session_view.cpp:434；src/session/view_write.cpp:50-53，调用点 src/session/app_session_load.cpp:140 | src/session/gizmo_session.h:290、src/session/app_session.h:525、src/session/app_session_view.cpp:50,440、src/operators/the_readings.cpp:347、src/operators/session_rows.cpp:1143、src/gui/interface_reading_operators.cpp:516、src/session/viewport_scene.cpp:1123、src/session/view_write.cpp:12,17,22,27,32,37,42,52,59 | 叠加层开关：画与点得中读同一格（gizmo_session.h:289 的注释、gizmo_session_ops.cpp:54）。视图。 |
| `View::identity_` | src/session/view.h:99 | `Identity` | 视图 | src/session/view.cpp:87（默认构造）、:96（九参构造；十个写门全走它） | src/session/readings.cpp:46（唯一读者：状态答案的缓存戳） | 值是内容哈希（view.cpp:107-118 把九格写进 merkle），随值走；不进工程文件。与 frame_key_、picture_key_ 不是重复（载荷不同），但三者同一次构造算三遍，见 6.2。 |
| `View::frame_key_` | src/session/view.h:100 | `Identity` | 视图 | src/session/view.cpp:88、:97 | src/session/timeline.cpp:161,205、src/session/timeline_digest.cpp:620、src/session/timeline_frame_cache.cpp:20、src/session/timeline_gesture.cpp:80,123、src/session/timeline_world.cpp:360,464 | 只写"会改这一帧求值结果"的格（view.cpp:120-125：候选与预览），游标不在里面（view.h:78-80）。它是"这一帧的答案还作不作数"的另一半。 |
| `View::picture_key_` | src/session/view.h:101 | `Identity` | 视图 | src/session/view.cpp:89、:98 | src/session/app_session_view.cpp:60（唯一读者） | 画面那一份投影（view.cpp:127-136：游标、选择、候选、附着、机位、显示），不含预览与面板。 |
| `EditData::identity_` | src/core/edit_data.h:99 | `Identity` | 编辑数据 | src/core/edit_data.cpp:85,95（两个构造）、:115（with_the_model_at 换一格后重算） | 活的读者 23 处：src/core/edit_data_write.cpp:417,418、src/session/app_session_load.cpp:124,177,544、src/session/app_session_view.cpp:63、src/session/edit_seam.cpp:85、src/session/readings.cpp:26,44,139、src/session/timeline.cpp:159,1079、src/session/timeline.h:523、src/session/timeline_digest.cpp:587,606,625、src/session/timeline_edit.cpp:139,386、src/session/timeline_frame_cache.cpp:22、src/session/timeline_world.cpp:359,381,464、src/session/viewport_scene.cpp:1131；死读者 2 处：src/session/edit_history.cpp:16、src/session/edit_history.h:44 | 编辑数据是值：所有写门都造新值（类型上没有任何可写访问器，由编译器保证），身份就是它的内容。存盘、脏、缓存键、撤销不变量都读这一格。 |
| `EditData::model_slots_` | src/core/edit_data.h:100 | `PersistentVector<ModelValue>` | 编辑数据 | src/core/edit_data.cpp:90（构造）、:114（with_the_model_at 唯一就地换一格） | src/core/edit_data.cpp:101,124,125、src/core/edit_data_write.cpp:343,397,409,420,434,447,448,457,458,490,499,522；其余全部经 model_at()/motion_of()/graph_of() 读同一格里的元素 | 模型池（按槽序）；顺序那一格与它分开，所以"移动一份模型"只写 order_ 一片叶子（edit_data.h:68-70）。 |
| `EditData::order_` | src/core/edit_data.h:101 | `PersistentVector<int>` | 编辑数据 | src/core/edit_data.cpp:90（构造）；换序门 src/core/edit_data_write.cpp:499,522（with_the_order） | src/core/edit_data.cpp:120-122（model_at 用它把位置翻成槽）、src/core/edit_data_write.cpp:28,343,397,409,420,459,482,484,511 | 顺序是编辑数据的一格（app_state.h:26-28 的注释与它同说），进工程文件；同一份内容同一份字节要求它单独成格。 |
| `EditData::camera_track_` | src/core/edit_data.h:102 | `CameraTrackValue` | 编辑数据 | src/core/edit_data.cpp:90（构造）；门 src/core/edit_data_write.cpp:347-411（write_a_camera_key、write_the_camera_track） | src/core/edit_data.cpp:103（进身份）、src/core/edit_data_write.cpp:343,353,397,398,409,420,434、src/session/app_session_load.cpp:584、src/session/row_model.cpp:133,134、src/session/timeline.cpp:352,353,359,372,898,899,904,910、src/session/timeline.h:710,726,728、src/session/timeline_edit.cpp:372,377,433,531,569,570,612 | 场景相机的镜头键是编辑事实（进工程文件、进撤销栈），与 View::editor_camera_ 不是一件事。 |
| `EditData::profile_` | src/core/edit_data.h:103 | `PhysicsProfile` | 编辑数据 | src/core/edit_data.cpp:81（只在这里落 builtin_physics_profile()）、:91（形参；参数化构造的四个调用点全给 old.profile()：src/core/edit_data_write.cpp:399,409,421,435） | src/core/edit_data.cpp:83,93（算身份）、:26（身份载荷）、src/core/edit_data_write.cpp:397,399,409,421,435 | handoff 的说法成立：唯一能把别的档写进来的门 write_the_profile（src/core/edit_data_write.cpp:340）全仓零调用者（`grep -rn 'write_the_profile' --exclude-dir=build --exclude-dir=.dsh --exclude-dir=.git .` 只命中声明与定义，见死格一节）。于是这一格恒等于 builtin。它仍是编辑数据的一叶（进身份），不是宿主的档位（宿主那一格是 AppSession::profile_choice_，A1 表）。见 6.3。 |
| `EditData::profile_identity_` | src/core/edit_data.h:104 | `Identity` | 编辑数据 | src/core/edit_data.cpp:84,94（两个构造） | src/core/edit_data.cpp:104（EditData::compute 的子） | 它是 profile_ 的身份，随 profile_ 走：一处事实（档）的两个读法（值 + 身份），不是两处来源。访问器 edit_data.h:85 全仓零调用者（compute 里用的是成员本身）。见 6.3。 |
| `EditData::project_` | src/core/edit_data.h:105 | `ProjectValue` | 编辑数据 | src/core/edit_data.cpp:81,91（构造）；门 src/core/edit_data_write.cpp:413-422（write_the_project），调用点 src/session/timeline.cpp:451,467,533,588,989 | src/core/edit_data.cpp:105（进身份）、src/core/edit_data_write.cpp:344,399,410,417,446,460-464,499,522、src/session/timeline.cpp:445,470,527,533,589,955,956,957,962,985,989,1071,1140、src/session/timeline.h:801,804,805,806、src/session/timeline_digest.cpp:700、src/session/timeline_edit.cpp:399,426,594,601,633、src/session/timeline_world.cpp:92、src/session/app_export.cpp:475、src/session/readings.cpp:129 | 工程文件里除模型与镜头之外的一切（时间线起止与 fps、重力、对象表、档位、视口纵横比）都在这一格里（core/project_value.h:17-30）；它直接决定"同一份内容同一份字节"。 |
| `ModelValue::identity_` | src/core/edit_data.h:59 | `Identity` | 编辑数据 | src/core/edit_data.cpp:71（构造，唯一写点） | src/core/edit_data.cpp:43（写入 PersistentVector 的元素字节）、:101（进 EditData 的身份）、src/session/timeline.cpp:165（resident 版本表）、src/session/timeline_world.cpp:374 | 模型这一层的身份：四个子（静态半、动作、图、记录）加自己的号（edit_data.cpp:74-79）。 |
| `ModelValue::model_identity_` | src/core/edit_data.h:60 | `int` | 编辑数据 | src/core/edit_data.cpp:69（构造） | 34 处（`grep -rn --include='*.cpp' --include='*.h' -E '(\.|->)model_identity\(\)' src`）：src/core/edit_data_write.cpp:65,302,314,336,448,518,528、src/operators/edit_actions.cpp:654、src/operators/gizmo_actions.cpp:130、src/operators/session_actions.cpp:270、src/session/app_session_edit.cpp:169,170,224,312、src/session/app_session_load.cpp:300,312、src/session/asset_cache.cpp:164、src/session/gizmo_session_ops.cpp:982、src/session/model_assets.cpp:28、src/session/row_model.cpp:429、src/session/timeline_edit.cpp:179,217,218,272,280,357,362,454、src/session/timeline_frame_cache.cpp:65,86,96、src/session/undo.cpp:102、src/session/viewport_scene.cpp:269,1093 | 号是模型的身份的一部分（进身份载荷），也是撤销跨模型落点的把手；它随模型值走，不在别处存第二份。 |
| `ModelValue::static_half_` | src/core/edit_data.h:61 | `StaticValue` | 编辑数据 | src/core/edit_data.cpp:69（构造）；门 src/core/edit_data_write.cpp:306（write_the_model_static，全仓零调用者） | src/core/edit_data.cpp:75（进身份）、src/core/edit_data_write.cpp:65,302,314,336,455、src/session/model_assets.cpp:27,42、src/session/timeline_edit.cpp:455 | 模型的静态半（实例变换）是编辑数据；今天只有装载时写它（唯一能改它的门零调用者），所以它是"门死格不死"，见死格一节。 |
| `ModelValue::motion_` | src/core/edit_data.h:62 | `MotionValue` | 编辑数据 | src/core/edit_data.cpp:69（构造）；门 src/core/edit_data_write.cpp:70-337 的七个键写（每个都造新 ModelValue） | src/core/edit_data.cpp:75,130（进身份、转给读者）、src/core/edit_data_write.cpp:78,116,150,161,195,206,257,266,283,314,336,455、src/operators/collapse_controllers.cpp:216,630、src/operators/gizmo_actions.cpp:488,680、src/session/app_export.cpp:356、src/session/app_session_edit.cpp:173,174、src/session/app_session_keys.cpp:82、其余经 src/core/edit_data.h:128（motion_of）与 edit_data.h:80 读同一格 | 动作是编辑数据的主体：一颗键就是这一格里的一片叶子，写门全是造新值。 |
| `ModelValue::graph_` | src/core/edit_data.h:63 | `GraphValue` | 编辑数据 | src/core/edit_data.cpp:69（构造）；门 src/core/edit_data_write.cpp:318（write_the_graph，调用点 src/session/timeline_controllers.cpp:192、src/session/timeline_digest.cpp:524,540） | src/core/edit_data.cpp:75,135、src/core/edit_data_write.cpp:65,302,314,323,455,496、src/session/asset_cache.cpp:99、src/session/timeline_edit.cpp:458,460,461、src/session/undo.cpp:103 | 约束图的字节与来源是编辑数据的一叶（它进工程文件、进撤销 delta）。 |
| `ModelValue::record_` | src/core/edit_data.h:64 | `ModelRecord` | 编辑数据 | src/core/edit_data.cpp:69（构造） | src/core/edit_data.cpp:75（进身份）、src/core/edit_data_write.cpp:65,300,301,314,336,456,495、src/eval/motion_edit.cpp:559,760、src/session/app_export.cpp:356,412、src/session/app_session_load.cpp:650、src/session/asset_cache.cpp:97,98,100、src/session/model_assets.cpp:8、src/session/readings.cpp:102,103,104、src/session/timeline_edit.cpp:457,464,465,588,600、src/session/undo.cpp:102 | 记录（源路径、引用、动作源、未知成员）是编辑数据的一格；见下一行。 |
| `ModelRecord::identity_` | src/core/edit_data.h:36 | `Identity` | 编辑数据 | src/core/edit_data.cpp:46,52（两个构造，唯一写点） | src/core/edit_data.cpp:75（ModelValue 身份的子） | 记录的身份只把源路径与未知成员写进去，引用与动作源刻意不进（edit_data.cpp:55-57 的注释：存一次盘不改身份）。 |
| `ModelRecord::source_path_` | src/core/edit_data.h:37 | `std::string` | 编辑数据 | src/core/edit_data.cpp:50（构造） | src/core/edit_data.cpp:60（进身份）、src/core/edit_data_write.cpp:300、src/session/app_export.cpp:412、src/session/app_session_load.cpp:650、src/session/asset_cache.cpp:97、src/session/model_assets.cpp:8、src/session/readings.cpp:103、src/session/timeline_edit.cpp:464,588、src/session/undo.cpp:102 | 模型站在哪里是一处事实（edit_data.h:18-20），引用只是它写下来的一份；存盘不改它。 |
| `ModelRecord::reference_` | src/core/edit_data.h:38 | `std::string` | 编辑数据 | src/core/edit_data.cpp:50（构造） | src/core/edit_data.cpp:60 之外不进身份、src/core/edit_data_write.cpp:300,495、src/session/asset_cache.cpp:97、src/session/timeline_edit.cpp:588 | 工程文件里那串引用：与 source_path_ 是同一件事的两种写法（存盘时从源重写），所以它不进身份（edit_data.cpp:55-57）。 |
| `ModelRecord::motion_source_` | src/core/edit_data.h:39 | `std::string` | 编辑数据 | src/core/edit_data.cpp:50（构造）、src/core/edit_data_write.cpp:287-303（write_the_motion 带进来） | src/eval/motion_edit.cpp:559,760、src/session/app_export.cpp:356、src/session/asset_cache.cpp:98、src/session/readings.cpp:102,104、src/session/timeline_edit.cpp:465,600 | 动作是从哪个文件来的：与动作同一个事实（一次装载同时写两格），不进身份。 |
| `ModelRecord::unknown_` | src/core/edit_data.h:40 | `std::vector<ProjectUnknownMember>` | 编辑数据 | src/core/edit_data.cpp:51（构造） | src/core/edit_data.cpp:61（进身份）、src/core/edit_data_write.cpp:301、src/session/asset_cache.cpp:100、src/session/timeline_edit.cpp:457 | 记录里这一版不懂的成员：不丢、原样写回，所以它必须进身份（否则改一个未知成员不会让身份变）。 |
| `EditStack::entries_` | src/session/undo.h:62 | `std::vector<UndoEntry>` | 编辑史 | src/session/undo.cpp:205,212（推格）、:211,217（裁尾与截顶）、:270（start_the_history_over）、:275（clear） | src/session/undo.cpp:226,232,238,244,249,259（top/above/below/history 身份） | 史是"一串值 + 游标"：每一格是一份完整编辑数据（undo.h:19-21）。它的写点全在一个文件里。 |
| `EditStack::cursor_` | src/session/undo.h:63 | `std::size_t` | 编辑史 | src/session/undo.cpp:206,214,218（推格）、:263（set_cursor）、:271（start_the_history_over）、:276（clear） | src/session/undo.cpp:22,23（can_step_*）、:230,236,242,248,258（above/below/身份）、:224（top_serialized）、src/session/timeline.h:733、src/session/timeline_edit.cpp:135,197,486,491、src/session/timeline_digest.cpp:599、src/session/gizmo_session_ops.cpp:783 | 游标就是"手上的值站在史的哪一格"；不变量是 edit_.identity() == history_cell_identity()（timeline_edit.cpp:139）。 |
| `EditStack::unclaimed_` | src/session/undo.h:64 | `std::vector<EditDelta>` | 编辑史 | src/session/undo.cpp:193（note_the_delta_of_this_scope）、:200（作废）、:212,213（推格时收走）、:277（clear） | src/session/undo.cpp:212（推格时交给新格）、:47（unclaimed_deltas()）→ src/session/timeline_digest.cpp:594 | 这一步写下、还没收尾的那几笔账：写门记它（timeline_digest.cpp:580 每笔写都经 take_the_edit），收尾时并进新格（spec:71 一步一层作用域）。它是史的一部分，不是某一步的答案（答案只带"这一步写了哪几格"）。 |
| `UndoEntry::label` | src/session/undo.h:23 | `std::string` | 编辑史 | src/session/undo.cpp:205（第一格空标签）、:212（推格时移入） | src/session/undo.cpp:186（serialized）、src/session/timeline_edit.cpp:164（撤销答案里报它） | 一格的名字是"这一步叫什么"（算子名或脚本给的名）：史的一格自带，不进编辑数据。 |
| `UndoEntry::deltas` | src/session/undo.h:24 | `std::vector<EditDelta>` | 编辑史 | src/session/undo.cpp:205（第一格空）、:212（把 unclaimed_ 移进来） | src/session/undo.cpp:187（serialized，逐笔拼文本）、src/session/timeline_edit.cpp:165（报几笔） | 这一格背的那几笔账，只为读数（标签、几笔、主语）留住（undo.h:30-33）；它不是判据，也不是编辑数据。 |
| `UndoEntry::value` | src/session/undo.h:25 | `EditData` | 编辑史 | src/session/undo.cpp:205,212（推格）、:269（start_the_history_over 的第一格） | src/session/undo.cpp:259（history_cell_identity）、:244,249（value_above/below）→ src/session/timeline_edit.cpp:152（撤销落点） | 史的一格就是那一份编辑数据本身：撤销就是把那一份整份落回去（timeline_edit.cpp:181）。同一份内容同一份字节靠它。 |
| `EditHistory::values_` | src/session/edit_history.h:35 | `std::vector<EditData>` | 删 | 只有 src/session/edit_history.cpp:8,12,18,35 它自己的成员函数；而 EditHistory 全仓零实例化 | 零 | 第二本史：与 EditStack::entries_ 重复，但没有标签、没有 delta、没有上限（kUndoHistoryCells 只在 EditStack 里生效），且没有任何调用者。留 EditStack，删它。 |
| `EditHistory::cursor_` | src/session/edit_history.h:36 | `std::size_t` | 删 | src/session/edit_history.cpp:8,13,20,26,31,37（同上，零实例化） | 零 | 同上：与 EditStack::cursor_ 重复的第二份游标。 |
| `SavePoint::value` | src/session/edit_history.h:42 | `EditData` | 删 | 零（没有任何代码构造 SavePoint） | 零 | 存盘点是"上一份存下去的编辑数据的身份"，今天住在 ProjectLayer::save_point_（src/session/project_layer.h:64，写点 src/session/app_session_load.cpp:124,177,544，读点 src/session/readings.cpp:42,139）。把整份 EditData 再存一遍是第二个来源；留那个 Identity，删它。 |

三次内容哈希的补充（问题四的答案落在上面 29-31 行）：View 的三格哈希都在两个构造函数里急算——默认构造 src/session/view.cpp:87,88,89 与九参构造 src/session/view.cpp:96,97,98；全仓一共 11 个构造点（默认构造 1 处 src/session/timeline.cpp:204，九参构造 10 处，全在 src/session/view_write.cpp:11,16,21,26,31,36,41,46,51,58），所以每一次视图写都算三遍 merkle（view.cpp:107-136）。读者：identity_ 一处（src/session/readings.cpp:46，状态答案的缓存戳）、frame_key_ 九处（src/session/timeline.cpp:161,205、src/session/timeline_digest.cpp:620、src/session/timeline_frame_cache.cpp:20、src/session/timeline_gesture.cpp:80,123、src/session/timeline_world.cpp:360,464）、picture_key_ 一处（src/session/app_session_view.cpp:60）。

## 结果

"结果"这一类在这片里有三处，写清楚它们不该进三份值：

1. `GizmoSession::log_`（表第 3 行）：某一步的拒绝文本（refuse_the_write / refuse_takeover / gesture_scope_refusal_text 都往里压）与装载那一刻的观察（gizmo_session.cpp:179-215 的模型数、场景相机来源、有没有约束图、"pick 用的像素不在会话里"那几句）。它是那一步说了什么，不是会话是什么；而且它零读者。去处：删，内容随那一步的答案（spec:72）。
2. `GizmoSession::timeline_log_seen_`（第 4 行）：一条"另一本账抄到哪儿了"的书签，随上一格一起死；它的入口函数全仓零调用者。
3. 判词与自证：我这一片没有别的"结果"格了。真正的那几处今天住在别处，不在本表：`TimelineSession::last_error_`（timeline.h）与 `AppVerdict`（A1 表里判为删的那一族）——本表里凡是"这一步的判词"都只出现在按调用造的结构体里（GizmoOpResult 的 ok/error/refuse 系列字段、UndoOutcome、CheckpointOutcome），它们不是对象图上的格，本来就不进三份值。这也说明一件事：拒绝文本今天已经有一半在正确的位置（答案里），只有 gizmo 那一本 log_ 还在会话上存一份。

另有一格是"半结果"，我按它的用处归了史：`EditStack::unclaimed_`（表第 52 行）——它是这一步写下的那几笔账的暂存，唯一读者是推检查点时报"这一格背了几笔"（timeline_digest.cpp:594）。它必须活在"写"与"收尾"两次调用之间，答案带不走它（spec:69 说答案只带它写的那几格），所以留在史里而不是删。见 6.5。

## 重复

4.1 选择只有一处家，"选择住在拾取会话里"是一句过期的副本。证据：GizmoSession 的六个成员（src/session/gizmo_session.h:444-450）里没有选择；`selection()` 是转发（:353 返回 `timeline().view().selection()`，const 引用，没有第二份）；全仓唯一持有 Selection 的格是 `View::selection_`（`grep -rn 'Selection [a-z_]*;' src` 只命中 src/session/view.h:91）。所有写都走同一个门：

```bash
$ grep -rn --include='*.cpp' --include='*.h' -E 'write_the_selection\(' src
src/operators/edit_actions.cpp:356
src/operators/gizmo_actions.cpp:136,247,611
src/session/app_session_keys.cpp:54
src/session/gizmo_session.cpp:177,391,396
src/session/gizmo_session_ops.cpp:61,72,85,116,119,123,974,982,989
src/session/view_write.cpp:15（定义）
src/session/view_write.h:15（声明）
```

（17 个实调用 + 声明与定义。选择上门的那一次写自己也在这 17 个里：src/session/app_session_keys.cpp:54。）于是"选择"这一件事的写者是 View 一个人；读者全是从它身上读的投影（readings.cpp:80,81 的 AppState、session_state 的 selected_* 格、bone_overlay 的 selected_controller、viewport_scene 的 selected_bones、GizmoOpResult 的 selected_controller），它们都是按调用造出来的答案，不是第二处状态。留：`View::selection_`（以及它里面的六格）。要改的只有 src/session/project_layer.h:33 那句注释——它说的是反的。

4.2 两本编辑史：`EditStack`（src/session/undo.h:34）与 `EditHistory`（src/session/edit_history.h:14）。留 EditStack，删 EditHistory。证据（写者只剩一个）：

```bash
$ grep -rn 'EditHistory' --exclude-dir=build --exclude-dir=.dsh --exclude-dir=.git .
./src/session/edit_history.cpp:1,6,8,10,23,29,35
./src/session/edit_history.h:14,16,17
```

除它自己的 .h/.cpp 之外全仓零命中（连 tests/ 也零命中）。而 EditStack 有五个活的写点：src/session/undo.cpp:195（push_the_checkpoint）、:262（set_cursor）、:193（note_the_delta_of_this_scope）、:266（start_the_history_over）、:274（clear）。

4.3 两个存盘点：`ProjectLayer::save_point_`（Identity，src/session/project_layer.h:64）与 `SavePoint::value`（整份 EditData，src/session/edit_history.h:42）。留 Identity，删 SavePoint。证据：

```bash
$ grep -rn 'SavePoint' --include='*.cpp' --include='*.h' src tests
src/session/edit_history.h:41（声明本身）
```

零构造、零读者；而 Identity 那一个有三个写点（src/session/app_session_load.cpp:124,177,544）与两个读点（src/session/readings.cpp:42,139）。

4.4 两本日志：`TimelineSession::log_` 与 `GizmoSession::log_`。两本都没有能被执行到的读者——`grep -rn --include='*.cpp' --include='*.h' -E '\.log\(\)' src` 在会话与算子两侧只有一处命中：src/session/gizmo_session.cpp:165，而它所在的 drain_timeline_log 全仓零调用者。也就是说第二本（gizmo 的）本来是为了抄第一本而生的，抄的那一步没人调。留：都不留——那一步说了什么是答案的事（spec:72）；两格都删。

4.5 不是重复、但要说清的两组：`EditData::identity_` 与 `EditData::profile_identity_` 是同一处事实的两个读法（值 + 它的身份，后者是前者的一个子，edit_data.cpp:104），不是两处来源；`View::identity_`/`frame_key_`/`picture_key_` 是三份载荷不同的投影，不是三份副本。真正值得问的是"值要不要自带急算的哈希"，见 6.2。

## 死格

判据：这个格在全仓（src/ 与 tests/，排除 build/、.dsh/、.git/）找不到任何能被执行到的写点。读数如下。

```bash
$ grep -rn 'EditHistory' --exclude-dir=build --exclude-dir=.dsh --exclude-dir=.git .
./.scratch/session-as-values/issues/02-migrate-the-session-layer.md:111: ... 宿主持有的那一份值 `EditHistory`（`src/session/edit_history.h:14`）零调用者。
./src/session/edit_history.cpp:1:#include "session/edit_history.h"
./src/session/edit_history.cpp:6:EditHistory::EditHistory() = default;
./src/session/edit_history.cpp:8:EditHistory::EditHistory(const EditData &value) : values_(1, value), cursor_(0) {}
./src/session/edit_history.cpp:10:void EditHistory::note_the_value_after_a_write(const EditData &value) {
./src/session/edit_history.cpp:23:const EditData &EditHistory::step_back() {
./src/session/edit_history.cpp:29:const EditData &EditHistory::step_forward() {
./src/session/edit_history.cpp:35:void EditHistory::clear() {
./src/session/edit_history.h:14:class EditHistory {
./src/session/edit_history.h:16:    EditHistory();
./src/session/edit_history.h:17:    explicit EditHistory(const EditData &value);
```

死格两名，同一个类：`EditHistory::values_`（src/session/edit_history.h:35）与 `EditHistory::cursor_`（:36）。它们的写点只在这个类自己的成员函数里，而这个类没有一处实例化——没有对象，就没有写点。

```bash
$ grep -rn 'SavePoint' --include='*.cpp' --include='*.h' src tests
src/session/edit_history.h:41:struct SavePoint {
```

死格一名：`SavePoint::value`（src/session/edit_history.h:42）。同上，零实例化。

两种"近似死格"，如实交代（它们有写点，所以不算死格，但去处要写明白）：

- 只写不读：`GizmoSession::log_`（写点 gizmo_session.cpp:162,175，读者零）与它那一族的两本日志（见 4.4）。去处：删。
- 门死格不死：`EditData::profile_` 唯一的换档门 `write_the_profile`（src/core/edit_data_write.cpp:340）零调用者：

```bash
$ grep -rn 'write_the_profile' --exclude-dir=build --exclude-dir=.dsh --exclude-dir=.git .
./.scratch/session-as-values/issues/26-save-and-open-return-the-same-identity.md:61: ... `write_the_profile` 没有调用者 ...
./src/core/edit_data_write.cpp:340:EditData write_the_profile(const EditData &old, const PhysicsProfile &profile, EditDelta *out) {
./src/core/edit_data_write.h:119:EditData write_the_profile(const EditData &old, const PhysicsProfile &profile, EditDelta *out);
```

  同形的还有 `ModelValue::static_half_` 那一扇门：`write_the_model_static`（src/core/edit_data_write.cpp:306）全仓零调用者（`grep -rn 'write_the_model_static' src` 只命中定义与声明）。这两格不是死格（构造时写得到），但它们今天"只能装装载 / 内建给的那一份值"——这一条是"值里有一格恒量"的读数，不是死格。

## 存疑

6.1 `View::preview_` 是视图事实还是"跑的方式"，我拿不准，而且这是这一片最贵的一处。两句话今天同时为真：(a) 它不进工程文件（project_file*.cpp 里 preview 零命中）、不进撤销栈，写着"看的方式"；(b) 它是 `the_start_point_of_the_preview()`（src/session/timeline.h:619）的唯一来源，也就是求值世界从哪里起跑——换一下预览档，同一份编辑数据烘焙出来的字节就变了。而 spec 要"同一份内容永远给出同一份答案"（用户故事 1）与"存一次盘不改变任何语义"（用户故事 3）。这两句只有在"预览档要么进编辑数据、要么是每一次调用的显式参数"时才同时成立；留在视图里则意味着"同一份内容 + 不同的看"能出两份答案。需要用户拍板。相邻的 `View::attached_` 也改写入目标（gizmo_session_camera.cpp:19-24：附着时回车写镜头键），但它只改"写哪儿"、不改"算什么"，所以我按视图记了，风险比 preview 小。

6.2 三份值要不要自带急算的哈希（`EditData::identity_`、`View::identity_`、`frame_key_`、`picture_key_`、`ModelValue::identity_`、`ModelRecord::identity_`、`profile_identity_`）。我按"它属于那份值本身"记了去处，理由是身份在今天的每一处判据里都是值的一部分（存盘、脏、缓存键、撤销不变量）。但目标形状里有派生存储，另一条路是：值不带哈希，派生存储按值的内容缓存哈希（`EditData` 的哈希本来就是这个值的函数）。两种都对，代价不同：前者每次构造算三遍（View 11 个构造点 × 3 次 merkle），后者每次要一次查找且"缓存失效"成为第二处要说的事。需要用户拍板；我这张表按前者记。

6.3 `EditData::profile_` 恒等于 builtin——这一格该删还是该留，我拿不准。事实是硬的：唯一的换档门零调用者，参数化构造的四个调用点全给 old.profile()（见主表第 36 行），所以今天它是一格恒量。但删它会改编辑数据的身份字节（它进 compute 的子，edit_data.cpp:104），于是所有既有工程文件的 identity 与"脏/不脏"都变——按"名字、数字、身份可以改，但要带版本"，这得连同工程格式的版本一起做。另一个方向是把它当"文档里要有的那一叶"留着等物理档真正进门。需要用户拍板。顺带：`profile_identity()` 访问器（edit_data.h:85）零调用者，删它不影响任何字节。

6.4 `EditStack::unclaimed_` 的归属（编辑史 / 删）我按"它必须活在两次调用之间"记了编辑史，但 spec 的算子答案只带"它写的那几格"，而 delta 也不是那几格之一（spec:69、:71）。如果下一票决定"作用域收尾"由口自己记（而不是会话的史记），这一格就变成口那一次的局部。需要用户点头的是"delta 从写门走到检查点，走哪条路"。

6.5 两本日志都删，会不会丢掉装载那一刻的观察？今天装载的观察（gizmo_session.cpp:179-215）与 timeline 的那一本（九个 timeline_*.cpp 里 58 处 log_.push_back：timeline.cpp 42、timeline_edit.cpp 8、timeline_world.cpp 3、timeline_world_snapshot.cpp 3、timeline_controllers.cpp 1、timeline_ik_graph.cpp 1）都没有读者，说明它们已经不在产品面上；但 A1 的 6.5 也提到判词只剩两格是不是太小。若用户想把"最近一条答案说了什么"留在宿主，那么删的是会话这两本，不是那一格。

6.6 与 A1 的两处口径要对齐：(a) A1 把 `ProjectLayer::playing_` 记为视图、把 `playback_runs_` 归入三条缝里的"回调"（4.7 第三条），我按同一结论记了删——但若用户把"在不在播"判成宿主的"跑的方式"，A1 的 playing_ 与我这格要一起改；(b) A1 把 GizmoGesture 记成 23 格，我数是 30 格（命令见口径末），合并时以哪个为准要核一次。

6.7 窗口那一侧的副本不算第二处来源，但要说出来：`TimeView::selected_rows_`（src/gui/time_view.h）每一拍都从 AppState 重建（src/gui/time_view.cpp:567-591），所以它每次都被覆盖；它住在窗口里，符合"界面层持有窗口自己的事"。如果下一票要求"选择的画法与选择的真源只有一处"，这里就得改成"画的时候现读"。这一条不在我的文件范围里，只记录。
