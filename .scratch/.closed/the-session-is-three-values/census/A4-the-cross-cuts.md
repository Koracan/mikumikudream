# A4：跨切、死格、「结果」与链接面

HEAD `6144fd50`，工作树干净。这份报告只做普查，没有改动任何源码、测试、构建或文档。

它不产出逐格表的主体（AppSession / ProjectLayer / TimelineSession / GizmoSession 那 54 格归 A1/A2/A3），它产出的是跨切点名：同一件事住在两处以上的格、全仓零写点的格、"结果被当成状态"的格、以及借条与落地点接口这两条会一起死掉的链接面。

## 普查口径

### 两套口径，先说清它们不是一回事

- 全会话的口径（A1/A2/A3 的主表）：一行 = 一个数据成员声明（成员变量、struct 字段）。函数、访问器、`constexpr` / `static const` 常量、`using` 别名不算格。四个 owner 一起数出 54 格。
- 本报告的口径（A4 的横切格）：同一把尺子，但只收"跨切"的那部分——借条的持有者与其两张借条、宿主那一格上一句判词、"谁在问"这个字符串的六份、物理档在值/文档/机器上的三份。数出 40 格。

两套口径不重叠计数：40 行里没有一行是那 54 格中的一格（唯一擦边的是 `EditData::profile_` 与 `EditData::profile_identity_`，它们住在编辑数据那一份值里，不在四个 owner 的成员表上；四个 owner 里提到物理档的 `TimelineSession::world_profile_`、`AppSession::profile_choice_`、`AppSession::physics_profile_` 只在"重复"与"读数"里点名，不进主表）。

### 四个 owner 的格数（交付给 A1/A2/A3 对齐）

命令原文（判据：以 `class Owner` 那一行起、到顶格 `};` 止，缩进四空格、以 `;` 收尾、不是 `friend`、不是以 `)` 收尾的函数签名、不是 `= delete/default`）：

```
cells() { awk "/^class $1[ :{]/,/^\};/" "$2" \
  | grep -E '^    [A-Za-z_].*;[[:space:]]*$' \
  | grep -v '^    friend ' \
  | grep -vE '\)([[:space:]]+(const|override|noexcept|final))*;[[:space:]]*$' \
  | grep -vE '= *(delete|default);'; }
cells AppSession       src/session/app_session.h    | wc -l   # 14
cells ProjectLayer     src/session/project_layer.h  | wc -l   #  9
cells TimelineSession  src/session/timeline.h       | wc -l   # 25
cells GizmoSession     src/session/gizmo_session.h  | wc -l   #  6
```

读数：AppSession 14、ProjectLayer 9、TimelineSession 25、GizmoSession 6，合计 54。

与 handoff 旧数字的差：handoff 说「AppSession 14 格」——今天仍是 14，一格没动（`host_`、`derived_`、`the_picture_`、`the_verdict_`、`borrow_`、`the_project_`、`profile_choice_`、`physics_profile_`、`render_device_`、`the_device_was_asked_`、`export_mutex_`、`export_last_`、`export_jobs_`、`export_hold_taken_`）。handoff 没有给另外三个 owner 的数，这三个数是我这一遍新量的。

### 本报告主表的格数（40）

九条命令，每组一条，可分别复现：

```
cells() { awk "/^(class|struct) $1[ :{]/,/^\};/" "$2" \
  | grep -E '^    [A-Za-z_].*;[[:space:]]*$' \
  | grep -v '^    friend ' \
  | grep -vE '\)([[:space:]]+(const|override|noexcept|final))*;[[:space:]]*$' \
  | grep -vE '= *(delete|default);'; }
cells SessionBorrow    src/session/session_borrow.h            #  5
cells ReadingContext   src/core/__TO_REMOVE_operator_call.h   # 13
cells WritingContext   src/core/__TO_REMOVE_operator_call.h   #  2
cells AppVerdict       src/session/app_session.h               # 13
grep -nE '^    (PhysicsProfile profile_|Identity profile_identity_);' src/core/edit_data.h   #  2
grep -n 'std::string profile = "stable";' src/core/project_value.h                          #  1
grep -n 'std::vector<std::string> surfaces_;' src/operators/registry.h                      #  1
grep -nE '^    std::string (surface_|borrowed_surface_);' src/gui/session_executor.h         #  2
grep -n '^    std::string surface_;' src/control/host_session_lender.h                      #  1
```

5 + 13 + 2 + 13 + 2 + 1 + 1 + 2 + 1 = 40。主表这就是 40 行；行数证据在下一小节。

### 旧数字里那两个需要重测的

「约 256 个形参位」：按"这两个类型的名字出现在形参位上"重数，今天是 262（同一行 250 处 + 换行续写的 12 处）。拆开是 `WritingContext &` 91 处（26 个 src 文件 + 2 个 test 文件）、`ReadingContext &` 171 处（20 个 src 文件 + 5 个 test 文件）。命令：

```
grep -rnE '[(,][[:space:]]*(const[[:space:]]+)?(mmdm::)?(Writing|Reading)Context[[:space:]]*&' src tests --include=*.h --include=*.cpp | wc -l   # 250
grep -rnE '^[[:space:]]+(const[[:space:]]+)?(mmdm::)?(Writing|Reading)Context[[:space:]]*&' src tests --include=*.h --include=*.cpp | wc -l      #  12
```

旧读 256 与今天的 262 差 +6。如果换成更松的尺子（凡是 `WritingContext &` / `ReadingContext &` 都算，不问是不是形参位）则是 97 + 171 = 268，差 +12。旧数落在两者之间，看起来是旧尺子数出来的约数；本报告以 262 为准，因为那是"形参位"的字面口径。

「AppSession 14 格」：14，没变（见上）。

### 主表行数证据

```
grep -c '^| `' .scratch/the-session-is-three-values/census/A4-the-cross-cuts.md    # 40
```

（每一行表格数据行的第一格都以反引号包住格名，所以这个模式数的就是主表的数据行；表头是 `| 格 |`、分隔行是 `| --- |`，都没有反引号。）

## 主表

| 格 | 文件:行 | 类型 | 去处 | 写者 | 读者 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| `SessionBorrow::session_` | src/session/session_borrow.h:34 | `AppSession &` | 删 | src/session/session_borrow.cpp:23（构造唯一） | src/session/session_borrow.cpp:41,42 | 借条是宿主借给一次调用的东西；将来三份 const 值按形参递进算子，借条不再需要一根指向会话聚合的引用。 |
| `SessionBorrow::surface_` | src/session/session_borrow.h:35 | `std::string` | 删 | src/session/session_borrow.cpp:23；src/session/session_borrow.h:28 | src/session/session_borrow.cpp:24,35 | 「谁在问」是随一次调用进来的参数；它与另外五处同义（见"重复"第 4 条），此处不留。 |
| `SessionBorrow::operator_name_` | src/session/session_borrow.h:36 | `std::string` | 删 | src/session/session_borrow.cpp:32 | src/session/session_borrow.cpp:47,48 | 它只服务 `the_project_is_now` 的"重铺借条"；新会话里换项目就是换一份值，没有重铺这回事。 |
| `SessionBorrow::digests_` | src/session/session_borrow.h:37 | `AppSessionDigests` | 派生存储 | src/session/session_borrow.cpp:23（构造） | src/session/session_borrow.cpp:25,39 | 摘要是派生量，规格把派生量判给 DerivedStore；它自己那两格 `last_value_` / `last_frame_digests_` 还是"结果"（见"结果"）。 |
| `SessionBorrow::ticket_` | src/session/session_borrow.h:38 | `WritingContext` | 删 | src/session/session_borrow.cpp:23（构造）,24,25,27,35,37,38 | src/session/session_borrow.cpp:42,48（当参数递出） | 借条整条死；它的可写半就是"绕过算子读写会话"那条缝。 |
| `ReadingContext::session` | src/core/__TO_REMOVE_operator_call.h:41 | `const AppSession &` | 删 | 同文件:39（构造）；:69（WritingContext 构造） | src/gui/interface_reading_operators.cpp:37,40；src/operators/derived_store_operator.cpp:27,51；src/operators/reading_operators.cpp:21,62,83；src/operators/registry.cpp:696,708,725,741,745；src/operators/row_model_operator.cpp:24；src/operators/session_open_operator.cpp:69,75；src/operators/session_operator_list.cpp:50；src/operators/session_rows.cpp:456,564,600；src/operators/world_diagnostics_operator.cpp:27；src/render/render_frame_session_operator.cpp:38 | 三份值按 const 递进去之后，算子不需要一根指向会话聚合的引用；这条引用正是"实现看得见会话"的形状。 |
| `ReadingContext::verdict` | src/core/__TO_REMOVE_operator_call.h:44 | `AppVerdict *` | 宿主面 | src/session/session_borrow.cpp:27 | src/operators/session_rows.cpp:632,639,652,704,743,757,890,895,922,928,950,1187 | 上一句判词住在宿主（下面那 13 格）；借条只是把它借进来，借条死后由口直接写宿主那一格。 |
| `ReadingContext::edit` | src/core/__TO_REMOVE_operator_call.h:48 | `const EditData *` | 删 | src/session/session_borrow.cpp:16；src/operators/collapse_controllers.cpp:354,487,594；tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:96 | src/eval/motion_curve_edit.cpp:84,86,90,93,156；src/eval/motion_edit.cpp:293,297,313,315,322,387,424,448,470,471,479,522,548,618,620,627,677,698,700,707,749,881,883,890,934,1008,1145,1147,1154,1224；src/operators/camera_edit.cpp:91,93,106,158；src/operators/camera_key_edit.cpp:84,86,93,126,135；src/operators/ik_takeover_operator.cpp:148,149,152,155,166 | 它就是编辑数据本身，将来是第一个 const 形参；借条上这一格是到同一份值的第二条路。 |
| `ReadingContext::view` | src/core/__TO_REMOVE_operator_call.h:51 | `const View *` | 删 | src/session/session_borrow.cpp:17 | src/gui/interface_reading_operators.cpp:554,565 | 视图本身，将来是第二个 const 形参；全仓只有这两处读它，说明算子今天绕开它去问会话。 |
| `ReadingContext::assets` | src/core/__TO_REMOVE_operator_call.h:52 | `std::vector<const ModelAsset *>` | 派生存储 | src/session/session_borrow.cpp:18；src/operators/collapse_controllers.cpp:355,488,595；tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:97 | src/eval/motion_curve_edit.cpp:89；src/eval/motion_edit.cpp:293；src/operators/ik_takeover_operator.cpp:152,153,165 | 资产缓存是派生量（`TimelineSession::assets_` 同一份）；规格的第四形参是派生存储，不是一张裸指针表。 |
| `ReadingContext::ik_graph_read` | src/core/__TO_REMOVE_operator_call.h:53 | `const IkConstraintGraph *` | 派生存储 | src/session/session_borrow.cpp:19 | src/operators/ik_takeover_operator.cpp:158,182,190,195,205 | 图是解析/派生出来的（与 `TimelineSession::derived_graphs_` 同一事实），它不该被当成调用的一张形参表带进来。 |
| `ReadingContext::active_model` | src/core/__TO_REMOVE_operator_call.h:54 | `std::size_t` | 删 | src/session/session_borrow.cpp:19（读后又落）,41；src/operators/collapse_controllers.cpp:356,489,596；src/operators/edit_actions.cpp:96,164,237,261；src/operators/gizmo_actions.cpp:540；src/session/app_session_keys.cpp:92,156；src/operators/session_rows.cpp:730 | src/eval/motion_edit.cpp:886,887,889,916,937,945,997,1150,1151,1153,1190,1205,1216；src/operators/edit_actions.cpp:279；src/operators/gizmo_actions.cpp:540；src/operators/ik_takeover_operator.cpp:152,153,154,165,166,168,194,204；src/operators/motion_edit_operator.cpp:129,323；src/operators/session_rows.cpp:879；src/session/session_borrow.cpp:19；tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:98 | 这是"这一次调用点名哪一份模型"，是一次调用的参数（`ModelAddress` 已经存在），不是会话的格。 |
| `ReadingContext::restore` | src/core/__TO_REMOVE_operator_call.h:55 | `const BoneKeyRestore *` | 删 | 零 | src/operators/motion_edit_operator.cpp:187,188,194,196,197,202,208,209,214,215,216,217,218 | 全仓零写点（见"死格"）；它守的那条算子因此永远走拒绝分支，删格与删算子一起做。 |
| `ReadingContext::morph_restore` | src/core/__TO_REMOVE_operator_call.h:56 | `const MorphKeyRestore *` | 删 | src/operators/edit_actions.cpp:168 | src/operators/motion_edit_operator.cpp:358,360,365,367,368,372,377,378,384,385,386 | 一次撤销项的内容，是那一步的输入；把它做成形参（或让 undo 直接把值交回来），借条上不留第二份。 |
| `ReadingContext::digest_sources` | src/core/__TO_REMOVE_operator_call.h:57 | `DigestSources *` | 派生存储 | src/session/session_borrow.cpp:25；src/operators/session_rows.cpp:731 | src/operators/content_digest_operator.cpp:72 | 派生量；规格把它当第四形参递进每一次调用，所以它不该是借条上的一格。 |
| `ReadingContext::surface` | src/core/__TO_REMOVE_operator_call.h:58 | `std::string` | 删 | src/session/session_borrow.cpp:24,35；tests/test_405_the_generation_says_the_call_changed.cpp:46 | src/gui/interface_action_operators.cpp:187；src/gui/interface_input_operators.cpp:848,870,893,905,923,1003,1018,1032,1055,1076；src/gui/interface_layer_operators.cpp:244,256,261,395,420；src/gui/interface_reading_operators.cpp:86,93,99,105,138,141,148,202,206,234,333,353,356,371,375,383,410,444,462,466,476,554,565,576,659,695,796,798；src/operators/reading_operators.cpp:126,138；src/operators/registry.cpp:709；src/operators/session_open_operator.cpp:71；src/operators/session_operator_list.cpp:26；src/operators/session_rows.cpp:570,611,633,640,653,705,744,757,769,773,780,785,789,793,799,803,807,810,815,820,826,830,834,838,844,848,853,857,865,869,875,879,883,892,897,901,911,915,924,929,933,940,944,952,956,964,969,978,988,997,1001,1005,1010,1014,1018,1023,1029,1042,1050,1056,1060,1074,1078,1086,1090,1098,1102,1111,1115,1126,1135,1139,1153,1157,1165,1169,1173,1177,1183,1187,1191,1196；src/render/render_frame_session_operator.cpp:41,51,66,68,85；src/session/session_borrow.cpp:24,35 | 「谁在问」是每一份绑定自己的那一格（宿主面），借条上这一格是它的第三份副本；删副本，读绑定。见"重复"第 4 条。 |
| `ReadingContext::viewport` | src/core/__TO_REMOVE_operator_call.h:60 | `ViewportSite` | 宿主面 | src/session/session_borrow.cpp:37；src/operators/session_rows.cpp:729 | src/gui/interface_input_operators.cpp:802,821；src/gui/interface_reading_operators.cpp:95,139；src/operators/reading_operators.cpp:63,74,75；src/operators/session_rows.cpp:658,718,874,1073；src/render/render_frame_session_operator.cpp:49；src/session/session_borrow.cpp:37 | 这一对像素属于窗口/控件手里那一张画面（宿主那一格），会话一个像素也不拥有。 |
| `ReadingContext::gesture` | src/core/__TO_REMOVE_operator_call.h:62 | `GizmoGesture *` | 宿主面 | src/session/session_borrow.cpp:38；src/operators/gizmo_actions.cpp:539 | src/gui/interface_reading_operators.cpp:95,139；src/operators/reading_operators.cpp:63,84；src/operators/session_rows.cpp:434,458,460,863,874,895,940,997,1001,1055,1165 | 头文件自己的注释写着"它属于调用者，会话一个字节都不留"——那就是宿主面的定义。 |
| `WritingContext::read` | src/core/__TO_REMOVE_operator_call.h:71 | `ReadingContext` | 删 | 同文件:69（构造） | 158 处 `X.read`（全部算子实现与读数） | 组合出来的"半张借条"；新签名把三份 const 值与派生存储直接列在形参上，不需要这个中间类型。 |
| `WritingContext::session` | src/core/__TO_REMOVE_operator_call.h:72 | `AppSession &` | 删 | 同文件:69（构造） | src/gui/interface_reading_operators.cpp:37,40；src/operators/derived_store_operator.cpp:27,51；src/operators/reading_operators.cpp:21,62,83；src/operators/registry.cpp:696,708,725,741,745；src/operators/row_model_operator.cpp:24；src/operators/session_open_operator.cpp:69,75；src/operators/session_operator_list.cpp:50；src/operators/session_rows.cpp:456；src/operators/world_diagnostics_operator.cpp:27；src/render/render_frame_session_operator.cpp:38 | 可写的那一份会话；规格里写会话只有落地口一条路，算子手里不能有它。 |
| `AppVerdict::generation` | src/session/app_session.h:415 | `long long` | 宿主面 | src/session/the_answer.cpp:57 | src/gui/session_executor.cpp:279,347；src/gui/interface_input_operators.cpp:290,292,704,722（`the_last_verdict().generation`） | 判词的版本号；它答"上一次收尾是哪一次"，是宿主要跨调用留住的那一格。 |
| `AppVerdict::notes` | src/session/app_session.h:416 | `std::vector<std::string>` | 宿主面 | src/session/the_answer.cpp:58 | src/gui/session_executor.cpp:355 | 上一次答案的附注，宿主跨调用留一份给窗口那一侧续写。 |
| `AppVerdict::product_summary` | src/session/app_session.h:417 | `std::string` | 宿主面 | src/session/the_answer.cpp:59 | src/gui/session_executor.cpp:356 | 产物摘要；它是那一步的答案，宿主留作状态行。 |
| `AppVerdict::export_progress` | src/session/app_session.h:418 | `AppExportProgressReport` | 宿主面 | src/session/the_answer.cpp:60 | src/gui/session_executor.cpp:357 | 导出进度是作业表（宿主）的读数，不是会话值。 |
| `AppVerdict::file_path` | src/session/app_session.h:419 | `std::string` | 宿主面 | src/session/the_answer.cpp:61 | src/gui/session_executor.cpp:280,351 | 上一次落下的文件路径，宿主那一侧（对话框来源）的事实。 |
| `AppVerdict::file_source` | src/session/app_session.h:420 | `std::string` | 宿主面 | src/session/the_answer.cpp:62 | src/gui/session_executor.cpp:281,352 | 同上：这个路径从哪来（人点的、队列里的）。 |
| `AppVerdict::file_from_queue` | src/session/app_session.h:421 | `bool` | 宿主面 | src/session/the_answer.cpp:63 | src/gui/session_executor.cpp:282,353 | 同上，一个开关。 |
| `AppVerdict::log_line` | src/session/app_session.h:422 | `std::string` | 宿主面 | src/session/the_answer.cpp:64 | src/gui/session_executor.cpp:358 | 上一次画出来的那一行日志：结果是日志，日志是宿主的输出。 |
| `AppVerdict::status` | src/session/app_session.h:423 | `std::string` | 宿主面 | src/session/the_answer.cpp:65 | src/gui/session_executor.cpp:359；src/gui/shell.cpp:1092；src/operators/reading_operators.cpp:105 | 上一次的判据词；状态行读它，读的是宿主那一份。 |
| `AppVerdict::message` | src/session/app_session.h:425 | `std::string` | 宿主面 | src/session/the_answer.cpp:66 | src/gui/shell.cpp:1094；src/operators/reading_operators.cpp:106 | 判词正文；它是上一步返回值的副本（见"结果"），但家已经在宿主这一格。 |
| `AppVerdict::view_nav` | src/session/app_session.h:427 | `AppView` | 宿主面 | src/session/the_answer.cpp:69 | src/gui/session_executor.cpp:349 | 这一步的手势现场；注释说"算子面只有文本与数据两半，带不走它"，带不走的东西就该由宿主拿着。 |
| `AppVerdict::help_kind` | src/session/app_session.h:429 | `std::string` | 宿主面 | src/session/the_answer.cpp:67 | src/gui/session_executor.cpp:283,360 | 帮助那一条写进状态行的类别，同一个理由。 |
| `AppVerdict::help_payload` | src/session/app_session.h:430 | `std::string` | 宿主面 | src/session/the_answer.cpp:68 | src/gui/session_executor.cpp:284,361 | 帮助的正文；它是那一步的答案，宿主留一份给状态行。 |
| `EditData::profile_` | src/core/edit_data.h:103 | `PhysicsProfile` | 编辑数据 | src/core/edit_data.cpp:81,91（构造）；src/core/edit_data_write.cpp:343（`write_the_profile`，全仓零调用） | src/core/edit_data.cpp:83,93,104；src/core/edit_data_write.cpp:399,409,421,435；src/core/edit_data.h:84 | 物理档是文档的一格（换档是一次值变换），三处里留这一处；今天它被冻在 builtin 上，因为唯一的换档写门没人调。 |
| `EditData::profile_identity_` | src/core/edit_data.h:104 | `Identity` | 编辑数据 | src/core/edit_data.cpp:84,94 | src/core/edit_data.cpp:104 | 它是编辑数据根下的一个叶身份；跟着上面那一格一起走，不单独留第二处。 |
| `ProjectSessionOptions::profile` | src/core/project_value.h:24 | `std::string` | 删 | src/core/project_value.cpp:92（`the_project_with_the_run_options`，调用者 src/session/timeline.cpp:589）；src/session/project_file.cpp:452；src/session/timeline_edit.cpp:441 | src/session/project_file.cpp:149；src/session/timeline.cpp:286 | 它是"这份文档用哪一档"在文件里的写法，与值里那一格是同一件事；留一处（值），存盘时从值里投影出名字。今天它与 `meta_.profile_request` 已经漂了（见"重复"第 1 条）。 |
| `OperatorDoor::surfaces_` | src/operators/registry.h:280 | `std::vector<std::string>` | 删 | src/operators/registry.cpp:624,635 | src/operators/registry.cpp:615,634 | 口只需要知道"这一段跑在哪个前台"；那是随这一层作用域进来的一个值，不是摞起来的一叠。 |
| `WindowSessionLender::surface_` | src/gui/session_executor.h:67 | `std::string` | 宿主面 | src/gui/session_executor.cpp:469 | src/gui/session_executor.cpp:481 | 绑定的默认前台名（谁在问的默认值），属于端口/宿主那一层。 |
| `WindowSessionLender::borrowed_surface_` | src/gui/session_executor.h:68 | `std::string` | 宿主面 | src/gui/session_executor.cpp:469,479,481 | src/gui/session_executor.h:61；src/gui/session_executor.cpp:474 | 此刻借出去的前台名（控制台借外层那一段临时改它）；宿主面，不是会话格。 |
| `HostSessionLender::surface_` | src/control/host_session_lender.h:37 | `std::string` | 宿主面 | src/control/host_session_lender.h:18 | src/control/host_session_lender.cpp:6 | 控制端口那一跑的前台名，同一个事实的又一份（见"重复"第 4 条）。 |

## 读数（逐条重测）

1. 抽象会话：不在了。handoff 说的"抽象会话"是 `mmdm::Session`（三个虚函数：`note_what_this_call_did`、`session_generation`、`the_call_ended`），在提交 `16840012`（"session: the borrow names the session and the abstract one dies"）里被删，`ReadingContext::session` 从 `const Session &` 改成 `const session::AppSession &`。今天搜不到：

```
grep -rnE '^(struct|class) Session\b' src --include=*.h                            # 无输出，退出码 1
grep -rn 'static_cast<AppSession' src tests --include=*.h --include=*.cpp           # 无输出，退出码 1
```

那三个虚函数的"功能"还在，但已经不是抽象调用，而是 `AppSession` 上的普通方法：`note_what_this_call_did` 10 处（`src/gui/interface_input_operators.cpp:333,435,756`、`src/gui/shell.h:226,228`、`src/gui/structure_menu.cpp:170`、`src/operators/registry.cpp:696`、`src/operators/session_rows.cpp:1045`、定义与声明 `src/session/app_session.cpp:601` / `src/session/app_session.h:472`）；`the_call_ended` 4 处（`src/operators/registry.cpp:741,745`、`src/session/app_session_derived.cpp:8`、`src/session/app_session.h:505`）；`session_generation()` 见第 5 条。

今天这一条缝上剩下的抽象不是"会话"，是"借条源"：`mmdm::SessionLender`（`src/operators/registry.h:64-79`），69 处引用、23 个文件。它有四个虚函数，不是三个：`borrow_writing_context`（纯）、`the_landing_pad`（纯）、`set_the_borrowed_surface`（默认空）、`restore_the_borrowed_surface`（默认空），加一个虚析构。经抽象调用的点：`borrow_writing_context` 4 处 src（`src/cli/embedded_python_module.cpp:366`、`src/control/control_port.cpp:74`、`src/gui/session_executor.cpp:269,328`）+ 2 处 test（`tests/test_122_the_answer_shape_is_one_declaration.cpp:135,139`）；`the_landing_pad` 3 处 src（`src/cli/embedded_python_module.cpp:367`、`src/control/control_port.cpp:75`、`src/control/host.cpp:32`）+ 2 处 test（同文件 :136,140）；`set_the_borrowed_surface` / `restore_the_borrowed_surface` 各 1 处（`src/gui/interface_action_operators.cpp:130,139`）。

2. 借条的两个类型：`mmdm::WritingContext` 2 格（`read`、`session`），`mmdm::ReadingContext` 13 格。跨文件见"普查口径"里那两条 262 的分解：`WritingContext &` 91 个形参位跨 28 个文件（26 src + 2 test），`ReadingContext &` 171 个形参位跨 25 个文件（20 src + 5 test）。

   借条里"全仓零写入"的格今天仍是 `ReadingContext::restore`（`const BoneKeyRestore *`，`src/core/__TO_REMOVE_operator_call.h:55`）。它旁边的 `morph_restore` 有写者（`src/operators/edit_actions.cpp:168`），所以不是它。零写者证据：

```
grep -rnE '(\.|->)restore[[:space:]]*=' src tests --include=*.h --include=*.cpp
# 只有两行，且都是比较而非赋值：
# src/operators/motion_edit_operator.cpp:187:    if (ctx.read.restore == nullptr) {
# src/operators/motion_edit_operator.cpp:188:        return fail(op + ": the interactive context carries no restore payload (ctx.read.restore == nullptr). "
```

   13 处读全部在同一个算子（`src/operators/motion_edit_operator.cpp:187..218`），于是那条算子永远走"carries no restore payload"这一句。上一次的提交 `6cf6eceb` 的题目就是"the restore payload nobody fills"。

3. 判词：会话里"收尾一条调用"的调用点 172 处（10 个文件），另有 1 处定义（`src/session/the_answer.cpp:50`）。命令与分布：

```
grep -rnE '[^a-z_]finish\(' src --include=*.cpp | grep -v 'AppOutcome finish(' | wc -l   # 172
grep -rnE '[^a-z_]finish\(' src --include=*.cpp | grep -v 'AppOutcome finish(' | cut -d: -f1 | sort | uniq -c
#   23 src/operators/edit_actions.cpp        31 src/operators/session_actions.cpp
#    6 src/operators/session_rows.cpp         8 src/session/app_export.cpp
#    5 src/session/app_session.cpp           25 src/session/app_session_edit.cpp
#    9 src/session/app_session_keys.cpp      25 src/session/app_session_load.cpp
#   24 src/session/app_session_readings.cpp  16 src/session/app_session_view.cpp
```

`AppVerdict` 成员引用 41 处：13 处写（全部在 `src/session/the_answer.cpp:57,58,59,60,61,62,63,64,65,66,67,68,69`，一条 `finish` 里一次抄 12 格 + 号加一）、22 处读（`carried.`），另有 6 处读 `the_last_verdict().generation`。命令：

```
grep -rn 'verdict->' src tests --include=*.cpp | wc -l                        # 13
grep -rnE 'carried\.(generation|notes|product_summary|export_progress|file_path|file_source|file_from_queue|log_line|status|message|view_nav|help_kind|help_payload)\b' src | wc -l   # 22
grep -rn 'the_last_verdict()\.' src | wc -l                                   #  6
```

4. 物理档三处：

   - `EditData::profile()` → `src/core/edit_data.h:84`，成员在 `:103`。写者只有两个构造函数（`src/core/edit_data.cpp:81` 用 `builtin_physics_profile()`、`:91` 收参），加上 `write_the_profile`（`src/core/edit_data_write.cpp:343`，全仓零调用：`grep -rn 'write_the_profile' src tests --include=*.h --include=*.cpp` 只有声明 `src/core/edit_data_write.h:119` 与定义 `src/core/edit_data_write.cpp:340,343` 三行）。读者只有 `src/core/edit_data_write.cpp:399,409,421,435`（重建值时原样搬运）与 `src/core/edit_data.cpp:83,93,104`（算身份）。也就是说这一格今天恒等于 builtin。
   - 文档叶里的名字 → `ProjectSessionOptions::profile`，`src/core/project_value.h:24`。写者 `src/core/project_value.cpp:92`（`the_project_with_the_run_options`，唯一调用者 `src/session/timeline.cpp:589`）、`src/session/project_file.cpp:452`（装载工程）、`src/session/timeline_edit.cpp:441`（存盘时被 `meta_.profile_request` 覆盖）。读者 `src/session/project_file.cpp:149`（写进文件）、`src/session/timeline.cpp:286`（读回来当 `requested_profile`）。
   - 解析出来的内容 → `TimelineSession::world_profile_`（`src/session/timeline.h:904`，类型 `PhysicsProfile`）。写者 `src/session/timeline.cpp:552`（open）、`:979`（switch_profile 从 fresh 拷）。读者 `src/session/timeline.h:683`（`seed_preroll`）、`src/session/timeline_world.cpp:77`（`seed_preroll_for`）、`:92`（`resolve_physics_inputs`）。

   留哪一处：留 `EditData::profile_`（连 `profile_identity_`）。理由与证据见"重复"第 1 条。

5. 两个会话代号各数一份：

   - `ProjectLayer::session_generation_`（`src/session/project_layer.h:65`）。写者只有一处函数 `note_the_generation_moved`（定义 `src/session/project_layer.cpp:19`，构造 `:23` 也发号），调用点 3 处（`src/session/app_session_load.cpp:392,423`、`src/session/app_session_readings.cpp:203`），号由 `src/session/project_layer.cpp:14` 的静态序号发。读者 4 处（`src/operators/reading_operators.cpp:26`、`src/operators/registry.cpp:708,725`、`src/session/readings.cpp:41`），全部经 `AppSession::session_generation()`（`src/session/app_session.h:564`）。
   - `TimelineSession::session_sequence_`（`src/session/timeline.h:928`）。写者只有一处函数 `begin_a_new_session_generation`（定义 `src/session/timeline.cpp:180`），调用点 2 处（`open` `:193`、`switch_profile` `:1003`），号由 `src/session/timeline.cpp:173` 的另一个静态序号发。读者 7 处（`src/session/gizmo_session.cpp:253,258` 经别名 `session_generation()`、`src/session/edit_seam.cpp:86`、`src/session/readings.cpp:28,32,45`、`src/session/timeline.cpp:1080`、`src/session/timeline_digest.cpp:605,624`、`src/session/timeline_frame_cache.cpp:21`），其中 `timeline_digest.cpp:624` 与 `timeline_frame_cache.cpp:21` 是把它当帧身份/缓存键用。

   两个不同的数共用一个名字：`src/session/timeline.h:549` 的 `long long session_generation() const { return session_sequence_; }` 就是那个别名。留哪一份见"重复"第 2 条。

6. `src/core/__TO_REMOVE_operator_call.h` / `.cpp` 今天被谁引用：

```
grep -rn '__TO_REMOVE_operator_call' src tests --include=*.h --include=*.cpp
```

12 个文件 include 它（外加它自己）：`src/eval/motion_edit.h:5`、`src/fixtures/fixtures_operator.cpp:3`、`src/gui/session_executor.cpp:27`、`src/operators/reading_operators.cpp:4`、`src/operators/registry.h:5`、`src/operators/session_operator_list.cpp:8`、`src/session/app_session.cpp:20`、`src/session/app_session.h:4`、`src/session/app_session_load.cpp:19`、`src/session/session_borrow.h:4`、`src/session/timeline.h:14`、`tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:6`。

它里面每一个类型/字段：

   - `class LandTheEdit`（:27-34）：一个纯虚 `take_the_edit(EditData, const EditDelta &)`，加虚析构。——落地点接口。
   - `struct ReadingContext`（:38-63）：一个构造函数（`session` 落在那里），13 个字段：`session`(:41)、`verdict`(:44)、`edit`(:48)、`view`(:51)、`assets`(:52)、`ik_graph_read`(:53)、`active_model`(:54)、`restore`(:55)、`morph_restore`(:56)、`digest_sources`(:57)、`surface`(:58)、`viewport`(:60)、`gesture`(:62)。——借条的只读半。
   - `struct WritingContext`（:68-73）：2 个字段 `read`(:71)、`session`(:72)。——借条的可写半。
   - `std::string missing_interface_layer_reason(const std::string &what)`（声明 :75，定义 `.cpp:5-8`）。——那句拒绝文本。

   三样残余在这份文件里的位置：借条 = `ReadingContext` + `WritingContext`（:38-73，15 格）；落地点接口 = `LandTheEdit`（:27-34）；那句拒绝文本 = `missing_interface_layer_reason`（:75 / `.cpp:5-8`，正文是 "…refusing: this front end has no window layer at all … and nothing was done"，两个读者：`src/session/app_session.cpp:614`（Help → Usage）、`src/session/app_session_load.cpp:469`（文件对话框））。

7. 落地点接口今天是什么类型、谁实现、谁调用：

   类型 `mmdm::LandTheEdit`，声明 `src/core/__TO_REMOVE_operator_call.h:27-34`：

```
class LandTheEdit {
  public:
    virtual ~LandTheEdit() = default;
    virtual void take_the_edit(EditData edit, const EditDelta &delta) = 0;
};
```

   实现四个：`TimelineSession`（`src/session/timeline.h:505`，`take_the_edit` 声明 `:534`、定义 `src/session/timeline_digest.cpp:579`）、`ProbeValue`（`src/operators/collapse_controllers.cpp:32`，`take_the_edit` `:36`），以及两个测试壳（`tests/no_session_lender.h:13`、`tests/test_384_every_call_reaches_the_door.cpp:26`）。调用两条路：口那一条 `src/operators/registry.cpp:690`，库里自己那一条 `src/eval/motion_edit.h:31`（`TheEditsThisCall::land`，7 个调用点：`src/operators/collapse_controllers.cpp:364,375,506,603`、`src/session/app_session_keys.cpp:104,169`、`tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:112`）。原文（`src/operators/registry.cpp:689-690`）：

```
    for (TheEditThisCall &one : out.the_edits)
        landing.take_the_edit(std::move(one.value), one.delta);
```

8. 三个 owner 的零写者普查：54 格里没有一格是零写者。命令与原文见"死格"。

9. 四个 owner 的格数：AppSession 14、ProjectLayer 9、TimelineSession 25、GizmoSession 6（合计 54），可复现的命令在"普查口径"。

## 结果

这些格/类型是"结果"，不是状态。规格把它们一一判死：某一步的拒绝文本是那一步的返回值、装载那一刻的自证随它守的那份承诺一起消失、上一句判词归宿主。它们不该进三份值。

- `AppVerdict` 的 13 格（`src/session/app_session.h:415-430`）：它就是"上一句判词"，是最近一条答案的副本（`src/session/the_answer.cpp:50-70` 一次往 12 格里抄 + 号加一）。规格说"判词在宿主，由口写"，所以去处是宿主面；但它在任何一张表里都不许被当成"会话的状态"。
- `TimelineSession::carrier_`（`src/session/timeline.h:903`，类型 `CarrierVerdict` `src/session/edit_seam.h:28-38`）：装载那一刻的复现自证（两条装载路各写一遍：`src/session/timeline.cpp:373-379`、`:826-832`），读者是写回门（`src/operators/edit_actions.cpp:70-81` 拿它判拒）。它守的是"这一份动作写回去还能不能是同一份字节"那条承诺，承诺走了它就该走——删，改成装载那一步的返回值。
- `TimelineSession::meta_`（`src/session/timeline.h:893`，`TimelineRun` 见 `src/session/timeline.h:340-447`）：这一跑的自报（`profile_sha256`、`profile_handover`、`project` 那份 `ProjectEvidence`、`samples`、`log`……）。去处是宿主面（读数）或删；它现在是一格挂住了一整份 dump。
- `TimelineSession::last_error_`（`src/session/timeline.h:916`）：上一条失败的文本，写者 6 处、读者 10 处。规格："某一步的拒绝文本是那一步的返回值"——删，进返回值。
- `TimelineSession::log_`（`src/session/timeline.h:909`）：日志行是结果；宿主面（日志是宿主/端口那一侧的输出），不进三份值。
- `AppSessionDigests::last_value_`（`src/session/digest_sources.h:35`）与 `TimelineSessionDigests::last_value_` / `last_frame_digests_`（`:56,57`）：一次求摘要的结果被留在借条的持有者身上；派生存储里该留的是"键"，这三格是结果。
- 那句拒绝文本 `missing_interface_layer_reason`（`src/core/__TO_REMOVE_operator_call.h:75` / `.cpp:5-8`）：它是一句"没有界面层"的文本副本，两个读者（`src/session/app_session.cpp:614`、`src/session/app_session_load.cpp:469`）。随头文件一起死，或者变成那两条调用自己的拒绝返回值。

## 重复

1. 物理档三处：`EditData::profile_`（值）、`ProjectSessionOptions::profile`（文档叶的名字）、`TimelineSession::world_profile_`（机器手上解析出来的那一份）。留 `EditData::profile_`（连 `profile_identity_`），删另两处；存盘时从值里投影出名字，物理机器用的时候从值里取。

   证据一，三处今天已经不互相同步：`switch_profile`（`src/session/timeline.cpp:938`）只把 `fresh` 的 `meta_` 与 `world_profile_` 拷过来（`:970-979`），不写 `edit_.project().session().profile`；而存盘时 `doc->session.profile = meta_.profile_request`（`src/session/timeline_edit.cpp:441`）又把值里那一格盖掉。于是同一个事实在会话里同时有两个名字：值说旧的、meta 说新的，落盘写的是 meta。这不是"记得同步"，这是两个来源。

   证据二，"全仓写者只剩一个"：`EditData::profile_` 的换档写门 `write_the_profile` 全仓零调用（`grep -rn 'write_the_profile' src tests --include=*.h --include=*.cpp` → 只有 `src/core/edit_data_write.h:119` 与 `src/core/edit_data_write.cpp:340,343` 三行），所以那一格今天恒等于 builtin；`world_profile_` 2 个写点（`src/session/timeline.cpp:552,979`，都在"重开一份会话"那一条路上）；文档叶 3 个写点（`src/core/project_value.cpp:92`、`src/session/project_file.cpp:452`、`src/session/timeline_edit.cpp:441`）。留下 `EditData::profile_` 之后，唯一写者就是 `write_the_profile`（今天零调用，正好由"换档"那一条算子调它），另两处一个都不剩。

   顺带点名（在 A1 的表里，不重复计数）：`AppSession::profile_choice_`（`src/session/app_session.h:745`）是"跑的方式"，宿主面；`AppSession::physics_profile_`（`:746`）是 `profile_choice_` 的函数（`profile_choice_ == "none" ? kAppSessionProfileDefault : profile_choice_`，见 `src/session/app_session.cpp:531-532`；另一个写点 `:457` 收 `RunMode::on_profile`，而 `RunMode::on_profile` 的两个构造处都恒为 `kAppSessionProfileDefault`：`:443-445`、`:450`）——它是派生值，删格，在唯一读者 `src/session/app_session_readings.cpp:224` 现算。

2. 会话代号两份：`ProjectLayer::session_generation_` 与 `TimelineSession::session_sequence_`。留 `ProjectLayer::session_generation_`（规格把"会话代号"列在宿主面，它也是口与读数都在读的那一个），把 `TimelineSession::session_generation()` 这个别名删掉（`src/session/timeline.h:549`），`session_sequence_` 改叫"这一份文档的序号"，只当派生存储的键。

   证据：改名之后，"会话代号"这个事实的写者只剩一个函数——`ProjectLayer::note_the_generation_moved`（`src/session/project_layer.cpp:19` + 构造 `:23`；调用点 3 处：`src/session/app_session_load.cpp:392,423`、`src/session/app_session_readings.cpp:203`），读者只有 4 处（`src/operators/reading_operators.cpp:26`、`src/operators/registry.cpp:708,725`、`src/session/readings.cpp:41`）。今天两个数都叫 `session_generation()` 的证据就是那一行别名，加上 `src/session/gizmo_session.cpp:253,258`（它读的是时间线那一个，而 `src/session/app_session.h:564` 读的是层那一个）。

3. 借条上两个 `session`：`ReadingContext::session`（const）与 `WritingContext::session`（可写）是同一份会话的两格。两格都删（三份 const 值当形参、写只有落地口）。证据：`grep -rnE '(ctx|ticket|ticket_|context)\.session\b' src tests --include=*.h --include=*.cpp` 与 `grep -rnE 'read\.session\b' src tests --include=*.h --include=*.cpp` 打出同一批站点（20 处 / 2 处，后者全被前者包含），grep 分不出是哪一个 owner——这本身就是"两个名字一件事"的读数。留哪一处：不留；新签名里没有"会话"这个形参。

4. "谁在问"（surface）六份：`SessionBorrow::surface_`（`src/session/session_borrow.h:35`，2 个写点）、`ReadingContext::surface`（`src/core/__TO_REMOVE_operator_call.h:58`，3 个写点）、`OperatorDoor::surfaces_`（`src/operators/registry.h:280`，写 `src/operators/registry.cpp:624,635`）、`WindowSessionLender::surface_`（`src/gui/session_executor.h:67`，写 `src/gui/session_executor.cpp:469`）、`WindowSessionLender::borrowed_surface_`（`:68`，写 `:469,479,481`）、`HostSessionLender::surface_`（`src/control/host_session_lender.h:37`，写 `:18`）。

   留哪一处：留每一份绑定自己那一格（宿主面：两个绑定的三个字段），删三处"每次调用抄一份"的副本（`SessionBorrow::surface_`、`ReadingContext::surface`、`OperatorDoor::surfaces_`）。

   证据一，口那一叠是同一句话的第二份：`surfaces_` 在每一次调用里都压一份（`src/operators/registry.cpp:624`），压进去的值就是借条上那一格（`src/operators/registry.cpp:709` `open_the_scope(context.read.surface, true)`），于是同一次调用里"谁在问"有两个家，而 `the_surface_of_this_call()`（`:613-620`）读的是后者。口上另一格 `lenders_`（`registry.h:282`）记的是"这一段脚本跑在哪一份绑定上"（压/弹在 `registry.cpp:590,594`），那是另一件事——删掉 `surfaces_` 不会碰它。

   证据二，今天为了让"谁在问"自洽，得靠控制台那一段临时改外层那一份再改回来（`src/gui/interface_action_operators.cpp:130,139` 调 `set_the_borrowed_surface` / `restore_the_borrowed_surface`）——"记得同步"的另一种写法。删掉三处副本之后，这个事实的写者只剩"给绑定起名"的那两处（`src/gui/session_executor.cpp:469`、`src/control/host_session_lender.h:18`），一处副本都不剩。

5. `TheEditThisCall` 与 `TheEditsThisCall` 是两个不同名字的类型（前者是"一笔"，`src/operators/operator_call.h:32-35`，`EditData value;` + `EditDelta delta;`；后者是"这一次的那一摞"，`std::vector` 加 `land`/`hand_over`/`take_all_into`，`src/eval/motion_edit.h:22`），差一个字母、住在两个层里。它不是重复，只是搬家时会被认错，记在这里。

## 死格

1. `ReadingContext::restore`（`src/core/__TO_REMOVE_operator_call.h:55`）——全仓零写点。

```
grep -rnE '(^|[^A-Za-z_])restore[[:space:]]*=' src tests --include=*.h --include=*.cpp
# src/core/__TO_REMOVE_operator_call.h:55:    const BoneKeyRestore *restore = nullptr;      ← 声明里的默认值
# src/operators/motion_edit_operator.cpp:187:    if (ctx.read.restore == nullptr) {            ← 比较，不是赋值
# src/operators/motion_edit_operator.cpp:188:        return fail(op + ": the interactive context carries no restore payload …
```

读者 13 处全在 `src/operators/motion_edit_operator.cpp:187,188,194,196,197,202,208,209,214,215,216,217,218`。结论：这一格 + 它守的那条算子（`apply_bone_key_restore`）一起删。

2. 三个 owner 的"有无写点"普查：54 格里没有零写者。命令与原文：

```
for n in host_ derived_ the_picture_ the_verdict_ borrow_ the_project_ profile_choice_ physics_profile_ \
         render_device_ the_device_was_asked_ export_mutex_ export_last_ export_jobs_ export_hold_taken_ \
         gizmo_ project_path_ format_note_ reference_note_ frame_note_ save_point_ session_generation_ playing_ \
         meta_ the_graph_file_this_load_names_ edit_ assets_ view_ undo_stack_ carrier_ world_profile_ evaluator_ \
         poses_ log_ the_channel_is_behind_the_picture_ evaluations_ cache_hits_ cache_misses_ last_error_ \
         resident_edit_identity_ resident_model_identities_ derived_graphs_ log_parse_problems_ ik_half_ \
         ik_half_totals_ resident_frame_key_ session_sequence_ the_operator_session_ timeline_log_seen_ \
         playback_runs_ gesture_assembly_; do
  w=$(grep -rnE "\b${n}(\.[A-Za-z_]+)?[[:space:]]*(\+|-|\*|/|\||&|<<|>>)?=[^=]|[:,][[:space:]]*${n}\(|&${n}\b|${n}\.(push_back|emplace_back|clear|erase|assign|insert|swap|reset|store|release|append|set|resize|pop_back)" src tests --include=*.h --include=*.cpp | wc -l)
  printf "%-38s %s\n" "$n" "$w"
done
```

读数（写点数，逐格）：host_ 10、derived_ 10、the_picture_ 3、the_verdict_ 145、borrow_ 1、the_project_ 1、profile_choice_ 5、physics_profile_ 2、render_device_ 3、the_device_was_asked_ 4、export_mutex_ 0、export_last_ 1、export_jobs_ 3、export_hold_taken_ 2、gizmo_ 3、project_path_ 1、format_note_ 1、reference_note_ 1、frame_note_ 1、save_point_ 1、session_generation_ 3、playing_ 4、meta_ 39、the_graph_file_this_load_names_ 2、edit_ 2、assets_ 1、view_ 3、undo_stack_ 2、carrier_ 15、world_profile_ 2、evaluator_ 2、poses_ 0、log_ 66、the_channel_is_behind_the_picture_ 6、evaluations_ 2、cache_hits_ 2、cache_misses_ 2、last_error_ 6、resident_edit_identity_ 2、resident_model_identities_ 3、derived_graphs_ 3、log_parse_problems_ 1、ik_half_ 10、ik_half_totals_ 5、resident_frame_key_ 3、session_sequence_ 2、the_operator_session_ 2、timeline_log_seen_ 3、playback_runs_ 1、gesture_assembly_ 2。

只有两个 0，逐一看过，都不是死格：

- `poses_`：写点是"按非 const 引用递出去"——`src/eval/skeleton_evaluator.h:80` 的 `void evaluate(const std::vector<EvaluationModelSource> &models, PoseSet &poses, …)`，调用在 `src/session/timeline_world.cpp:324`（另有 `:410` 的 `publish_the_pose_the_world_reads`、`:414` 的 `place_the_anchors`、`:415` 的 `continue_substeps`、`src/session/timeline_world_snapshot.cpp:21` 的 `restore_nearest_snapshot`），还有 `PoseSet &poses()` 这个可变访问器（`src/session/timeline.h:695`）。它是真的被写。
- `AppSession::export_mutex_`（`src/session/app_session.h:751`）：它不是数据格，是一把锁。全仓 6 处 `std::lock_guard<std::mutex> lock(export_mutex_)`（`src/session/app_export.cpp:244,255,280,291,300,540`）与 1 处 `src/operators/the_readings.cpp:244`，没有一处赋值。它的家是宿主面（导出线程表那三格 `export_last_` / `export_jobs_` / `export_hold_taken_` 的锁），随那三格一起搬。

3. 只由构造函数写、之后再无写点的格（不是死格，但是"冻住"的格，值得 A1/A3 知道）：`AppSession::borrow_`（1）、`AppSession::the_project_`（1，只在 `swap_the_project` 换整份）、`ProjectLayer::timeline_` / `gizmo_`、`GizmoSession::timeline_`、`TimelineSession::assets_` / `undo_stack_` / `derived_`。它们不是"没人写"，是"只有出生那一下写"。

4. 由写门冻住的格：`EditData::profile_`。它的换档写门 `write_the_profile` 全仓零调用（见"重复"第 1 条），于是一份从没被换过档的值与一个"从不换档的产品"今天长得一模一样。这是"死格"的近亲：格有写点（构造函数），但把新值送进来的那条路是死的。

## 存疑

1. 借条死后，"上一句判词"怎么递到口手上。判词是宿主的格（13 行都在宿主面），写它的是 `src/session/the_answer.cpp` 的 `finish`，而今天把它递给 `finish` 的是借条上的 `verdict` 指针（`src/session/session_borrow.cpp:27`）。新签名是"参数 + 三份 const 值 + 派生存储"，里面没有判词。需要拍板：判词指针作为口的第五个形参，还是让 `finish` 只交返回值、由口自己去写宿主那一格。这一条会定下 WritingContext 死后口长什么样。

2. `AppSessionDigests::last_value_` 与 `TimelineSessionDigests::last_value_` / `last_frame_digests_`（`src/session/digest_sources.h:35,56,57`）：它们是"结果"，我判给派生存储；但派生存储是"按值为键的缓存"，而这两个字段是"上一次问出来的那一份"。如果一次调用只答一次摘要，它们就该只活在这一次调用里（删）；如果要多处读同一份，就留在存储里。我没有把握，需要拍板。

3. 文档叶那个 profile 名字与 `meta_.profile_request` 不是同一句话：前者是读回来的 `project.session.profile`（`src/session/timeline.cpp:286`），后者是这一跑点名的原文（可能是路径，`src/session/timeline.cpp:511`），存盘写的是原文（`src/session/timeline_edit.cpp:441`）。我按"一处事实"判文档叶该删、由值投影；但若产品要求"存盘回放用户当初写的那串原文"，那串原文就是独立的一格，而且是编辑数据的一格（不是 `TimelineRun` 的一格）。需要用户拍板。

4. `session_sequence_` 除了当"代号"（2 处）还被当帧身份与缓存键（`src/session/timeline_digest.cpp:624`、`src/session/timeline_frame_cache.cpp:21`）。我判"会话代号"归宿主面，那派生存储的键就从宿主递进来；这会动到帧身份的算法，属于票 05/09 的射程。需要那两张票的作者确认。

5. `WindowSessionLender::surface_` 与 `borrowed_surface_` 是"默认值 / 借出去的那一刻"一对。我按"宿主面"处理（都不删）；但若"借出去的那一刻"只是一次调用的副本，它就与 `ReadingContext::surface` 同命（删）。这一对是不是真的两件事，我没有把握。

6. 同一类病在工程文件那一叶还有两份没展开：`ProjectSessionOptions::substeps` 与 `meta_.substeps`（`src/session/timeline_edit.cpp:442` 的存盘同样用 meta 覆盖值）、`ProjectSessionOptions::frame_cache` 与 `meta_` 那边对应的格。它们不在"物理档三处"那一问的射程里，但读法一模一样，建议票 02 一起看。
