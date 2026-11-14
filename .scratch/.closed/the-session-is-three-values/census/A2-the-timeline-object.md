# A2 普查：时间线对象（TimelineSession）

只读普查。没有改动 src/、tests/、CMakeLists、docs/ 与任何产品代码；本次只写了这一个文件。

范围：`src/session/timeline.h`、`src/session/timeline*.cpp`、`src/session/frame_cache.h/.cpp`、`src/session/asset_cache.h/.cpp`、`src/session/world_start.h`、`src/session/derived_store.h`（只读它的持有关系）与 eval/physics 的边界（只读它们的声明来决定谁写谁，不判内部）。

## 普查口径

格 = 一个数据成员声明（成员变量、struct 字段），一行算一格（同一行声明两个字段的算一格）。函数、访问器、`constexpr`/`static const` 常量、`using` 别名不算。与 A1 同一口径，并与 A1 口径里那条「值载荷/读数载荷不逐行入表，它们的家是持有它的那一格」保持一致：`TimelineRun` 的 85 个字段、`DerivedGraph` 的 3 个字段、`IkHalfTotals` 的 5 个字段、以及 `TimelineFrameSample`/`UndoOutcome`/`ProjectEvidence` 那一族读数 struct，都是载荷，逐格读数写在 §死格 与 §重复，不占主表行。

数格的命令原文（在仓库根跑；号段只框住 `class TimelineSession` 的成员块，块里的注释行不以字母开头，因此不计数）：

```bash
c() { printf '%-24s %-30s %s\n' "$1" "$2" "$(sed -n "$3" "$2" | grep -cE '^[[:space:]]+[A-Za-z_].*;[[:space:]]*$')"; }
c TimelineSession src/session/timeline.h 893,928p
```

它的读数：`TimelineSession` 25 格。

主表行数（写完之后数的本文件自己，与 A1 同一条判据）：

```bash
$ grep -cE '^\| `[A-Za-z]' .scratch/the-session-is-three-values/census/A2-the-timeline-object.md
25
```

与旧数字的差：handoff 给的例子是「AppSession 14 格」与「约 256 个形参位」，前一句 A1 已经数过（14，不差），后一句是算子签名的参数位、不在这一片，我不宣称也不复核。时间线这一侧**没有任何旧数字**可以对照——旧文档里最接近的是 `.scratch/session-as-three-values/issues/09-the-session-holds-three-values.md:15,30` 的「AppSession 17 格降到 13 格」，那是另一个对象。我数出来 25 格；另外 `TimelineRun` 这一个读数结构自己就带 85 个字段（其中 66 个全仓零触碰），它们按上面的口径不算会话的格，但它们是这一片最大的一块死物，单列在 §死格。

写者/读者怎么分的（免得读者以为清单是手挑的）：写者 = 整格赋值、成员赋值（`x_.f =`）、容器改动（push_back/clear/erase/resize/reset）、自增、或经可变引用被写（`poses_` 被 `evaluate`/`republish*`/`hold_the_frame`/`continue_substeps`/`restore_nearest_snapshot` 这六个出参写，它们的形参表 `PoseSet &` 见 `src/eval/skeleton_evaluator.h:80,88,96,101,110` 与 `src/core/physics_stepper.h:111,169`）；读者 = 其余每一处命中。accessor 的调用点是另外一趟 grep，接在直读清单后面。`const` 引用（`carrier()`）上的 `&` 取址不算写。

## 主表

| 格 | 文件:行 | 类型 | 去处 | 写者 | 读者 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| `TimelineSession::meta_` | src/session/timeline.h:893 | TimelineRun（85 个字段的读数结构） | 宿主面 | src/session/timeline.cpp:194,211,212,232,234,291,352,353,437,438,511,512,513,515,517,559,560,568,569,570,574,575,580,628,629,633,634,715,716,717,853,898,899,900,971,972,973,974,975,976,977,978、src/session/timeline_world.cpp:242 | src/session/timeline.cpp:236,518,723,724,958,959,997,1014,1036,1094,1115,1235、src/session/timeline.h:515、src/session/timeline_digest.cpp:605、src/session/timeline_edit.cpp:441,442、src/session/timeline_world.cpp:92,415,416；accessor `meta()` 23 处：src/operators/edit_actions.cpp:386,427、src/operators/the_readings.cpp:69,93,329、src/session/app_export.cpp:460、src/session/app_session.cpp:127、src/session/app_session_edit.cpp:53、src/session/app_session_readings.cpp:48,162,208,222,376、src/session/app_session_view.cpp:180,274,396、src/session/digest_sources.cpp:20、src/session/gizmo_session.cpp:180,270、src/session/gizmo_session.h:234、src/session/readings.cpp:53,88、src/session/viewport_scene.cpp:971 | 这一跑的读数：open() 一进门先清成空（timeline.cpp:194），装载那一路一格一格填，之后只被几个读者抄出去。85 个字段里 66 个全仓零触碰、4 个只写不读、2 个只被写它的那一行日志自己读（§死格）；活着的 13 格里 4 个是值里已有那一份的副本（start_frame、end_frame、preview、substeps，§重复 4.2），world_start 与 physics_advanced 是投影，真正算宿主事实的只有物理档那 5 格（profile_request、profile、profile_origin、profile_handover、profile_sha256）与 time_base、step_seconds。spec:20 把「跑的方式」归宿主面；整格拆开搬：宿主那几格留，副本、投影与死格删。 |
| `TimelineSession::the_graph_file_this_load_names_` | src/session/timeline.h:895 | std::string | 删 | src/session/timeline.cpp:215,713 | src/session/timeline.cpp:696,698 | 它是这一次装载的参数（request.ik_graph_path）被寄存在会话上：open() 写（timeline.cpp:215）、append_the_model 里读一次（:696,698）、装上去就清空（:713），此后恒为空。参数该从 open 递给那个落点，不该在会话上留一格。 |
| `TimelineSession::edit_` | src/session/timeline.h:897 | EditData | 编辑数据 | src/session/timeline_digest.cpp:585 | src/operators/collapse_controllers.cpp:198,201,203,214,248,274,594,595,630,646、src/session/edit_seam.cpp:85、src/session/timeline.cpp:159,163,164,341,350,352,353,359,371,372,418,445,452,467,470,477,480,527,533,588,589,609,659,774,776,806,823,854,897,898,899,904,910,920,921,930,931,953,955,956,957,962,985,989,1015,1071,1079,1086,1091,1140,1223、src/session/timeline.h:519,523,524,525,526,527,530,612,699,705,710,726,728,743,765,767,788,789,790,801,804,805,806、src/session/timeline_controllers.cpp:48,52,55,142、src/session/timeline_digest.cpp:413,433,461,475,503,507,524,532,540,546,553,566,567,587,595,604,606,618,625,626,700,706,711、src/session/timeline_edit.cpp:139,178,186,188,191,192,193,213,216,221,228,266,270,271,275,279,285,286,300,301,302,307,308,311,329,332,338,348,360,372,377,386,390,391,399,402,426,429,433,439,448,450,531,545,549,569,570,585,594,595,599,600,601,612,613,633、src/session/timeline_frame_cache.cpp:19,22,30,61,62,63,84,85,94,95、src/session/timeline_gesture.cpp:16,25,81,105、src/session/timeline_ik_graph.cpp:22,28、src/session/timeline_world.cpp:92,93,96,102,103,104,105,106,146,230,256,299,324,359,366,373,381,410,413,423,425,436,464,491、src/session/timeline_world_snapshot.cpp:17；accessor `edit()` 45 处：src/operators/edit_actions.cpp:608,653、src/operators/gizmo_actions.cpp:130、src/operators/session_actions.cpp:91,211,269、src/operators/the_readings.cpp:304、src/session/app_export.cpp:355,412,475、src/session/app_session.cpp:564、src/session/app_session_edit.cpp:167,219,312,486,507,519、src/session/app_session_keys.cpp:76、src/session/app_session_load.cpp:123,124,176,177,300,312,544,584,649、src/session/app_session_readings.cpp:72,130,386、src/session/app_session_view.cpp:63、src/session/gizmo_session.cpp:373、src/session/gizmo_session.h:244,254、src/session/gizmo_session_ops.cpp:978、src/session/readings.cpp:26,29,44,89、src/session/session_borrow.cpp:16,18、src/session/viewport_scene.cpp:993,1131、tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:96,97 | 三份值之一，而且它就是那份值本身、不是副本。写点只有一个：land_the_value（timeline_digest.cpp:585）；take_the_edit（:579）先记这一笔未认领的增量再落到这里。换一份值也是整份替换（移动式）。 |
| `TimelineSession::assets_` | src/session/timeline.h:899 | ParsedAssetCache | 派生存储 | src/session/timeline.cpp:200 | src/session/timeline.cpp:649,659,661、src/session/timeline.h:530,699,705,763,764,765,767、src/session/timeline_digest.cpp:706,711、src/session/timeline_frame_cache.cpp:30、src/session/timeline_gesture.cpp:81、src/session/timeline_world.cpp:93,102,324,410,413,423,425,491、src/operators/collapse_controllers.cpp:248,278,355,488,595；accessor `assets()` 4 处：src/session/readings.cpp:29、src/session/session_borrow.cpp:18、src/session/viewport_scene.cpp:993、tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:97 | 解析过的资产 = 按盘上文件算出来的东西，不是编辑事实：按文件身份（路径、字节、写入时刻）为键，开一份会话清一次（timeline.cpp:200），并自带 parses/hits 两格账。它与派生存储里那些格同一种东西（缓存，键是它读到的那份输入的身份），今天却是唯一一个不住在存储里的派生量。 |
| `TimelineSession::view_` | src/session/timeline.h:901 | View | 视图 | src/session/timeline.h:628 | src/session/timeline.cpp:161,183,187,204,205,233,1026,1029,1039,1057,1140、src/session/timeline.h:551,609,619,625,656,657,683,712,717,723、src/session/timeline_digest.cpp:619,620、src/session/timeline_frame_cache.cpp:20、src/session/timeline_gesture.cpp:29,57,66,80,81,94,96,109,123、src/session/timeline_world.cpp:225,240,324,346,360,426,464,503；accessor `view()` 51 处：src/operators/edit_actions.cpp:354,356,400、src/operators/gizmo_actions.cpp:136,247,611、src/operators/the_readings.cpp:347、src/session/app_session.cpp:569,585、src/session/app_session.h:499,523,525,533、src/session/app_session_keys.cpp:52,54、src/session/app_session_load.cpp:137,140、src/session/app_session_readings.cpp:267,316、src/session/app_session_view.cpp:36,50,60,414,422,427,434,435,440、src/session/gizmo_session.cpp:177,391,396、src/session/gizmo_session.h:290,353、src/session/gizmo_session_ops.cpp:61,72,85,117,120,123,974,982,989、src/session/readings.cpp:16,46,83,115、src/session/session_borrow.cpp:17、tests/test_418_the_frame_keys_follow_the_view.cpp:39,40,41,112 | 三份值之一。唯一写点是 take_the_view（timeline.h:628），即 spec:19 的落地口；游标、选择、候选、预览起点、视角附着、编辑器相机都住在它里面。 |
| `TimelineSession::undo_stack_` | src/session/timeline.h:902 | EditStack | 编辑史 | src/session/timeline.cpp:210、src/session/timeline_controllers.cpp:202、src/session/timeline_digest.cpp:580,595、src/session/timeline_edit.cpp:195 | src/session/timeline.cpp:1018、src/session/timeline.h:730,731,732,733,734、src/session/timeline_digest.cpp:593,594,598,599、src/session/timeline_edit.cpp:134,135,136,139,151,152,196,197,198,485,486,487,490,491,492；accessor `undo_stack()` 8 处：src/session/app_session_load.cpp:123,176、src/session/gizmo_session.h:262,263、src/session/gizmo_session_ops.cpp:781,809、src/session/readings.cpp:60,124 | 三份值之一。五个写点：open 清栈（timeline.cpp:210）、记未认领增量（timeline_digest.cpp:580、timeline_controllers.cpp:202）、推检查点（timeline_digest.cpp:595）、挪游标（timeline_edit.cpp:195）。每格的值与游标都由它自己持有，撤销因此不必另存一份值。 |
| `TimelineSession::carrier_` | src/session/timeline.h:903 | CarrierVerdict | 删 | src/session/timeline.cpp:373,374,375,376,377,378,379,394,403,408,413,826,827,828,829,830,831,832,847 | src/session/timeline.cpp:388,390,399,406,410,416,841,843,849、src/session/timeline.h:796；accessor `carrier()` 6 处（const 引用，只读）：src/operators/edit_actions.cpp:335,346、src/operators/gizmo_actions.cpp:383,400,648、src/operators/session_actions.cpp:244 | 装载那一刻的自证：把源动作重编一遍、与源文件字节比一次，结论写进这 8 个字段（timeline.cpp:373-379 与 :826-832 两处，都是装载路径）。它与编辑/视图/史无关，也不由三份值算出来；6 个产品读者都是把它当只读判词抄进写回答案（§结果 3.1）。spec:72：装载那一刻的自证随它守的那份承诺一起消失——它是那一步的返回值。 |
| `TimelineSession::world_profile_` | src/session/timeline.h:904 | PhysicsProfile | 宿主面 | src/session/timeline.cpp:552,979 | src/session/timeline.cpp:554、src/session/timeline.h:683、src/session/timeline_world.cpp:77,92 | 物理档 = 跑的方式（spec:20）。它是 resolve 之后的那一份档位对象（名字、子步、预滚、声明的重力），三个消费者全是「怎么跑世界」：建步进器（timeline.cpp:554）、种预滚（timeline_world.cpp:77）、算世界键（:92）。与 A1 主表里 AppSession::physics_profile_ 是同一件事的两半（那边记「关掉时回到哪个档」），见 重复 4.3。 |
| `TimelineSession::evaluator_` | src/session/timeline.h:905 | std::unique_ptr<SkeletonEvaluator> | 派生存储 | src/session/timeline.cpp:582,980 | src/session/timeline.cpp:583,941,1119,1174,1192、src/session/timeline.h:696,704,705、src/session/timeline_digest.cpp:637,707,711,712、src/session/timeline_frame_cache.cpp:28,30,45、src/session/timeline_gesture.cpp:13,15,23,70,81,105、src/session/timeline_world.cpp:226,289,324,358,367,382,410,423,425,441,503；accessor `evaluator()` 27 处：src/operators/edit_actions.cpp:629、src/operators/session_rows.cpp:603,604、src/operators/the_readings.cpp:225、src/session/app_session_readings.cpp:387、src/session/app_session_view.cpp:61、src/session/gizmo_session.cpp:94,311,416、src/session/gizmo_session_controllers.cpp:84,135,196,207、src/session/gizmo_session_ops.cpp:91、src/session/readings.cpp:49、src/session/viewport_scene.cpp:994,996,1017,1117,1131、tests/test_176_the_same_frame_beat.cpp:78、tests/test_265_the_beat_keeps_its_state.cpp:130,169,409,487,566,646 | 求值器是机器（算法对象），带驻留状态（驻留帧、姿态序号、蒙皮的那一张）。spec:36 说两台机器不持所有权、spec:64 说机器的家是算子层；世界今天已经这么住了（derived_.world.stepper，derived_store.h:30,169），求值器还留在会话上——两台机器的家不一致。它不是按次借用：随会话建（timeline.cpp:582）、换档时整份换掉（:980）。落到哪里见 存疑 6.1。 |
| `TimelineSession::poses_` | src/session/timeline.h:906 | PoseSet | 派生存储 | src/session/timeline_frame_cache.cpp:30、src/session/timeline_gesture.cpp:81、src/session/timeline_world.cpp:324,410,415,423,425,503、src/session/timeline_world_snapshot.cpp:21 | src/session/timeline.h:694,695,699,705,765、src/session/timeline_digest.cpp:395,396、src/session/timeline_frame_cache.cpp:52,53,54、src/session/timeline_world.cpp:414；accessor `poses()` 11 处：src/session/gizmo_session_ops.cpp:713、tests/test_265_the_beat_keeps_its_state.cpp:129,349,354,355,373,378,379,410,484,565 | 驻留的那一份姿态表：求值器按引用写它（timeline_world.cpp:324,503、timeline_gesture.cpp:81）、世界按引用读它（place_the_anchors，timeline_world.cpp:414）、快照按引用写回它（timeline_world_snapshot.cpp:21）。它是最典型的派生量（一帧算出来的字节），键是 resident_frame_key_ 与 resident_edit_identity_ 那一对。 |
| `TimelineSession::derived_` | src/session/timeline.h:908 | const DerivedStore & | 删 | src/session/timeline.cpp:153（构造初始化列表，唯一绑定） | src/session/timeline.cpp:554,555,556,571,572,573,964,1008,1009,1045,1047,1072,1078,1079,1107,1108,1109,1144,1149,1161,1162,1164、src/session/timeline.h:630,643,680,690、src/session/timeline_digest.cpp:417,425,426,587,702、src/session/timeline_edit.cpp:373,374,382,387,388,395、src/session/timeline_frame_cache.cpp:56,73,77,78,86,96、src/session/timeline_world.cpp:133,137,138,139,140,151,164,189,195,200,201,204,216,217,218,236,237,243,247,249,262,263,316,318,319,330,333,399,416,419,465,476,487,507,514,518、src/session/timeline_world_snapshot.cpp:47,54,55、src/session/edit_seam.cpp:87,101 | 借来的引用：存储由宿主唯一持有（spec:68；A1 重复 4.4 已点名两处持有者、两处 const 引用），会话不拥有、也不能整份换掉它。新形状里存储当第四形参递进每一次调用，这一格没有位置；今天经它写存储自己格的几处（timeline.cpp:1007,1065 这类）本来就是存储的事。 |
| `TimelineSession::log_` | src/session/timeline.h:909 | std::vector<std::string> | 宿主面 | src/session/timeline.cpp:195,219,235,355,381,383,388,390,391,399,406,410,416,423,458,483,491,495,537,545,561,576,595,601,616,685,718,814,834,836,841,843,844,849,861,902,908,996,1013,1129,1169,1209,1237、src/session/timeline_controllers.cpp:222、src/session/timeline_edit.cpp:200,318,362,481,496,527,561,580、src/session/timeline_ik_graph.cpp:74、src/session/timeline_world.cpp:282,347,498、src/session/timeline_world_snapshot.cpp:24,33,58、src/operators/collapse_controllers.cpp:191,235,378,542,684 | src/session/timeline.h:692；accessor `log()` 的唯一调用点：src/session/gizmo_session.cpp:165（`GizmoSession::log()` 再往上交给 `log` 那条读数算子） | 这一跑自己记的账：装载、换档、换帧、世界重建的理由都往这里 push（64 处写点），它不是编辑/视图/史的任何一格，也不由三份值算出来。读者只有一处：GizmoSession::log()（时间线侧唯一 accessor 调用是 gizmo_session.cpp:165），再往上是 `log` 那条读数算子；账属于这一跑，不属于这份值。 |
| `TimelineSession::the_channel_is_behind_the_picture_` | src/session/timeline.h:912 | bool | 派生存储 | src/session/timeline_frame_cache.cpp:33、src/session/timeline_gesture.cpp:85、src/session/timeline_world.cpp:328,411,509 | src/session/timeline_world.cpp:409 | 「画面换过、世界还没读过它」的脏位：两侧（驻留姿态通道 poses_ 与手里那张画面）都在宿主/存储这一侧，它不是值；5 个写点、1 个读者（timeline_world.cpp:409）。它必须和它描述的那条通道同住，见 存疑 6.2。 |
| `TimelineSession::evaluations_` | src/session/timeline.h:913 | long long | 宿主面 | src/session/timeline.cpp:1004、src/session/timeline_world.cpp:326,505 | src/session/timeline.cpp:1122,1128,1172,1173,1184,1186,1189,1193,1215、src/session/timeline.h:681、src/session/timeline_world.cpp:235,261,302,332；accessor `evaluations()` 零调用 | 诊断计数（与派生存储里的 WorldLedger 同类）：这一跑求值了几次。产品读者只有日志行；另有三处写进 TimelineFrameSample::evaluations，而那一格全仓零读者（§结果 3.3），accessor `evaluations()` 也零调用。它答的是「跑了多少」，归宿主面。 |
| `TimelineSession::cache_hits_` | src/session/timeline.h:914 | long long | 删 | src/session/timeline.cpp:1005,1163 | src/session/timeline.h:684；accessor `cache_hits()` 的唯一调用点：tests/test_418_the_frame_keys_follow_the_view.cpp:42（产品零读者） | 与派生存储的 frames_answered（derived_store.h:179）是同一件事的两份计数：同一个事件（timeline.cpp:1149 note_a_frame_query 与 :1163 cache_hits_++）。产品零读者，唯一调用点是判据（tests/test_418:42）。留存储那一处，见 重复 4.4。 |
| `TimelineSession::cache_misses_` | src/session/timeline.h:915 | long long | 删 | src/session/timeline.cpp:1006,1181 | src/session/timeline.h:685；accessor `cache_misses()` 的唯一调用点：tests/test_418_the_frame_keys_follow_the_view.cpp:42（产品零读者） | 同上，等于 frames_asked 减 frames_answered（derived_store.h:178,179）；产品零读者。留存储那一对，见 重复 4.4。 |
| `TimelineSession::last_error_` | src/session/timeline.h:916 | std::string | 删 | src/session/timeline.cpp:218,1118,1120,1126,1230、src/session/timeline_edit.cpp:482,497 | src/session/timeline.cpp:1129,1237、src/session/timeline.h:691、src/session/timeline_gesture.cpp:121,122、src/session/timeline_world.cpp:251,252,401；accessor `last_error()` 25 处：src/operators/edit_actions.cpp:624,626、src/session/app_session_edit.cpp:40,42,65,67、src/session/app_session_keys.cpp:47,50、src/session/app_session_load.cpp:105,107,168,170、src/session/app_session_readings.cpp:210,212,378,381、src/session/app_session_view.cpp:146、src/session/digest_sources.cpp:69,70,143,144、src/session/gizmo_session.cpp:228,230、src/session/viewport_scene.cpp:977,978、tests/test_265_the_beat_keeps_its_state.cpp:223,225,257,259、tests/test_351_the_same_frame_rerun_belongs_to_export.cpp:67,69,115,117、tests/test_418_the_frame_keys_follow_the_view.cpp:134,135 | 某一步的拒绝文本（spec:72）。go_to 一进门清空（timeline.cpp:1118），失败时写下（:218、:1120、:1126、:1230；timeline_edit.cpp:482,497），8 个直读与 25 个 accessor 读者问的都是「这一步失败了没有、说了什么」，而答案里已经有 outcome.message（edit_actions.cpp:624-626 就是把它抄进答案）。新形状里它是那一步的返回值，见 结果 3.2。 |
| `TimelineSession::resident_edit_identity_` | src/session/timeline.h:919 | Identity | 派生存储 | src/session/timeline.cpp:159,206 | src/session/timeline_world.cpp:359,381,464 | 驻留状态的键之一：「这份驻留姿态是按哪一份编辑数据算的」。它只在比较里用（timeline_world.cpp:359,381,464），而 edit_.identity() 是值自己的那一格（core/edit_data.h:36）。键必须与它守的那份驻留状态同住，见 重复 4.6。 |
| `TimelineSession::resident_model_identities_` | src/session/timeline.h:920 | std::vector<Identity> | 派生存储 | src/session/timeline.cpp:162,165,208 | src/session/timeline_world.cpp:370 | 同一把键的逐模型那一半，唯一读者 the_models_whose_pose_moved（timeline_world.cpp:365-390）。它是「上一刻每个模型自己的号」的副本，见 重复 4.6。 |
| `TimelineSession::derived_graphs_` | src/session/timeline.h:922 | mutable std::vector<DerivedGraph> | 派生存储 | src/session/timeline.cpp:201、src/session/timeline_digest.cpp:455,456 | src/session/timeline_digest.cpp:437,438,454,457 | 按资产派生出来的 IK 图，键是资产指针（timeline_digest.cpp:439），四个读者全在 the_derived_graph 一个函数里。派生量加缓存，且与存储里的 DerivedStore::parsed_graphs（derived_store.h:164）是同一族的第二处；搬进存储、键改成资产的身份而不是地址，见 重复 4.5 与 存疑 6.4。 |
| `TimelineSession::log_parse_problems_` | src/session/timeline.h:923 | mutable std::vector<std::pair<std::size_t, std::string>> | 删 | src/session/timeline.h:562 | 零 | 写点 1、读者 0（全仓命中只有声明与写点两处，§死格）。图解析失败已经由 the_document_graph 交 nullptr 与那一步的拒绝文本说了；这一格是死读者。 |
| `TimelineSession::ik_half_` | src/session/timeline.h:924 | IkApplyReadings | 派生存储 | src/session/timeline_gesture.cpp:12,38,41,42,43,44,45,46,48,49 | src/session/timeline.h:583、src/session/timeline_gesture.cpp:37,47,51；accessor `ik_half()` 2 处：src/session/gizmo_session_controllers.cpp:79,185 | 上一次求值那一半的读数（控制器解了几条、残差多少）：求值后立刻合并写（timeline_gesture.cpp:12,38-51），由控制器的读数算子隔一拍读（gizmo_session_controllers.cpp:79,185）。它是「那一帧的结果」，要留就必须有键（今天是一格、无键、只答最近一次）；否则就是结果被当成状态，见 存疑 6.5。 |
| `TimelineSession::ik_half_totals_` | src/session/timeline.h:925 | IkHalfTotals（5 个字段） | 删 | src/session/timeline_gesture.cpp:32,33,34,35,36 | src/session/timeline.h:594；accessor `ik_half_totals()` 零调用 | 累加出来的成本计数（5 个字段各一处 +=，timeline_gesture.cpp:32-36），读者零——accessor `ik_half_totals()` 全仓零调用（§死格）。成本读数今天真正的出口是 ModelUsageRow（模型自己的行）。 |
| `TimelineSession::resident_frame_key_` | src/session/timeline.h:927 | Identity | 派生存储 | src/session/timeline.cpp:161,205、src/session/timeline_gesture.cpp:123 | src/session/timeline_gesture.cpp:80、src/session/timeline_world.cpp:360,464 | 驻留状态另一把键（视图的帧键）：与 view_.frame_key() 比较（timeline_gesture.cpp:80、timeline_world.cpp:360,464）。View 自己在每次写时就算好 frame_key_（view.cpp:89,98），会话这一格是「我按哪一版算的」的副本，见 重复 4.6。 |
| `TimelineSession::session_sequence_` | src/session/timeline.h:928 | long long | 宿主面 | src/session/timeline.cpp:180 | src/session/timeline.cpp:1080、src/session/timeline.h:548,549、src/session/timeline_digest.cpp:605,624、src/session/timeline_frame_cache.cpp:21；accessor 读者：`session_sequence()` src/session/edit_seam.cpp:86、src/session/readings.cpp:28,32,45；`session_generation()`（同一个格）src/session/gizmo_session.cpp:253,258 | 会话代号（spec:20 归宿主面）。唯一写点是 begin_a_new_session_generation（timeline.cpp:180，发号器 :173-176），且它一格两个名字（timeline.h:548 的 session_sequence() 与 :549 的 session_generation()）。时间线这一侧只有这一格；AppSession::session_generation() 走的是工程层的另一个号（project_layer.h:50,65）——同名两号，见 重复 4.1。 |

主表读出来的两件事，先放在这里，因为它们是问题二的答案：

机器（求值器、姿态表、世界）的所有权。时间线持有求值器与姿态表，不持有世界：

```cpp
src/session/timeline.h:903    CarrierVerdict carrier_;
src/session/timeline.h:904    PhysicsProfile world_profile_;
src/session/timeline.h:905    std::unique_ptr<SkeletonEvaluator> evaluator_;
src/session/timeline.h:906    PoseSet poses_;
src/session/timeline.h:630    PhysicsStepper *the_world() const { return derived_.world.stepper.get(); }
src/session/derived_store.h:30    std::unique_ptr<PhysicsStepper> stepper;      （WorldResource 的第一格）
src/session/derived_store.h:169   mutable WorldResource world;                  （存储里那一格）
```

世界是宿主那份存储里的一格，时间线只借到一个裸指针（`the_world()`）；求值器是会话的一格（`unique_ptr`，open 里建、switch_profile 里整份换）；姿态表是会话的一格（按值，求值器与步进器都按引用写它）；物理档按值持有一份。按次借用还是持有：世界 = 不持有（存储持有，时间线经 `derived_` 借）；求值器 = 持有且拥有；物理档 = 按值持有一份；步进器从不按次构造——全仓唯一的构造点是 `timeline.cpp:554`（`make_bullet_physics_stepper`），profile 为 none 时是 `:571` 的 `reset()`。另有一处按次构造的机器：`collapse_controllers` 里各造一份局部 `SkeletonEvaluator` 与 `PoseSet`（`src/operators/collapse_controllers.cpp:249,250,275,276`），它不碰会话那一份。

三个内容键在时间线这一侧有没有缓存副本。`identity_`：值自己急算——`EditData`/`ModelValue`/`GraphValue` 在构造时就把 `identity_` 算好（`src/core/edit_data.h:36,59,99`），时间线不重算；副本是 `resident_edit_identity_`（上一刻那一份）。`frame_key`：`View` 在每次写时算好 `frame_key_`（`src/session/view.cpp:89,98`，声明 `view.h:100`），时间线不重算；副本是 `resident_frame_key_`；查询用的键（`FrameCacheBeatKey::view`、`TimelineFrameIdentity::view`）每次现拼、不驻留。`picture_key`：时间线这一侧**没有副本**——画面那一版由宿主现拼（`src/session/app_session_view.cpp:58-62` 取 `view().picture_key()` + `evaluator().pose_serial()` + `world_steps()`），时间线只被读。

## 结果

结果 = 某一步的返回值，或那一步自己的观察；它们不是状态，不该进三份值，也不该以格的形式活过那一步。时间线这一侧有五格装的是这一类东西（`carrier_`、`last_error_`、`ik_half_`、`ik_half_totals_`、`meta_`，另加 `log_` 这一跑自己的账），还有一个自证函数：

3.1 装载那一刻的自证：`carrier_`（8 个字段，`src/session/edit_seam.h:28-37`）。它在两条装载路径里各写一次（`timeline.cpp:373-379` 开工程、`:826-832` 装动作），内容是一次重编比对（`reproduce_motion`）的结论，之后被写回缝当只读判词抄进答案（`edit_actions.cpp:74-80`、`:149-155`、`:221-227`，经 `carrier()` 传进去）。`TimelineRun` 里还有一格 `carrier`（`timeline.h:418`）是同一个结论的死副本：全仓零触碰（§死格）。去处：删——它是装载那一步的返回值。

3.2 某一步的拒绝文本：`last_error_`。写点 7 处（`timeline.cpp:218,1118,1120,1126,1230`、`timeline_edit.cpp:482,497`），读者 33 处（8 直读 + 25 个 accessor），全部在问「这一步失败了没有」。它今天已经被抄进答案（`edit_actions.cpp:624-626`），所以它是一次答案的第二份。spec:72：某一步的拒绝文本是那一步的返回值。去处：删。

3.3 上一次求值那一半的读数：`ik_half_`、`ik_half_totals_`，以及 `evaluations_` 写出去的那一格。`ik_half_` 每次求值先清再合并（`timeline_gesture.cpp:12,38-51`），被隔一拍的读数算子读（`gizmo_session_controllers.cpp:79,185`）——它是「那一帧的结果」，今天没有键（只有一格，只答最近一次）；`ik_half_totals_` 是它的成本累加，读者零；`evaluations_` 的样本格 `TimelineFrameSample::evaluations`（`timeline.h:302`）写 5 处、读者零。去处：`ik_half_` 挪派生存储并补键，另外两个删。

3.4 这一跑的账：`log_`（64 个写点）与 `meta_` 整格。`log_` 里每一行都是「这一步/这一跑发生了什么」，读者只有 `GizmoSession::log()` 一处；`meta_` 里装载那一刻写下的那几格（`start_frame`、`end_frame`、`camera_track_source`、`camera_keyframes`、`edit_graph`、`ik_graph_text_*`）是装载那一步的观察被留在会话上：`camera_track_source`、`camera_keyframes`、`edit_graph` 三格连一个读者都没有，`ik_graph_text_bytes`/`ik_graph_text_sha256` 两格只被写它的那一行日志自己读。账归宿主面（`log_`），装载的观察回那一步的答案（`meta_` 里那几格删）。

3.5 自证类：`from_project()`（`timeline.h:801`，读 `!edit_.project().format().empty()`）。它不是格，但它是这一片最典型的自证——装载那一刻的观察（「这份文档是从工程文件里开出来的」）被当成一条读数挂着，A1 已经点名（A1 3.3）。同一族的还有 `meta_.end_frame` 与 `ProjectEvidence::record_end/live_end` 那一对「文件里记的末尾」：它们是装载那一步的读数，不是时间轴的事实（活着的末尾由 `timeline_end()` 现算，`timeline_edit.cpp:398-405`）。

不进表的那些读数 struct 本身就是返回值，没有格可搬：`TimelineFrameSample`、`UndoOutcome`、`CheckpointOutcome`、`ProjectEvidence`、`PreviewSwitchReadings`、`PhysicsResetReadings`、`IkGraphBuildReport`、`IkControllerBuildReport`、`ControllerFoldReport`、`MotionInstall`、`CameraTrackInstall`、`UndoSubject`、`SameFrameConditions`、`SessionFiles`、`TimelineRequest`。它们该做的是「那一步交出去」，不是「挂在会话上」；今天挂上会话的只有 `meta_`、`carrier_`、`last_error_`、`ik_half_` 四个。

## 重复

4.1 会话代号有两份计数（与 A1 的 4.1 同一条，这一节补时间线侧的完整读数）。两个发号器各有一个从不复用的静态计数器：`timeline.cpp:173-176`（`the_next_session_sequence`）与 `project_layer.cpp:12-15`（`the_next_generation`）；两个格是 `TimelineSession::session_sequence_`（`timeline.h:928`）与 `ProjectLayer::session_generation_`（`project_layer.h:65`），而且**两个同名的 accessor 指向不同的号**：`TimelineSession::session_generation()` 返回 `session_sequence_`（`timeline.h:549`），`AppSession::session_generation()` 返回工程层那一格（`app_session.h:564` → `project_layer.h:50`）。时间线这一侧还有第二个名字：`session_sequence()`（`timeline.h:548`）——一格两读。

时间线这一格的读者（全仓，`src/` 与 `tests/`）：

```
src/session/timeline.cpp:1080             （frame_state 判记名还算不算答案）
src/session/timeline_digest.cpp:605,624    （frame_identity 文本、frame_identity_cells 的 sequence）
src/session/timeline_frame_cache.cpp:21    （FrameCacheBeatKey::sequence）
src/session/edit_seam.cpp:86               （产物证据的键，session_sequence()）
src/session/readings.cpp:28,32,45          （行模型的键、AppStateStamp）
src/session/gizmo_session.cpp:253,258      （手势新鲜度，经 session_generation()）
```

留哪一处：留工程层那一格作为「会话代号」（spec:20 归宿主面，产品里控件读到的也是它：`app_session.h:564` → `reading_operators.cpp:26`）。时间线的 `session_sequence_` 降回「这份值自己的序号」，不许再被叫 `session_generation`；它今天那六个键要改成读三份值自己的身份——这一条与 A1 4.1 是同一个拍板，见 存疑 6.6。

4.2 `TimelineRun`（`meta_` 的 85 个字段）里有一批副本与死副本，读者数都很少：除 `start_frame` 那 22 处经 `meta()` 的读者（读数都要一个起始帧）之外，被碰过的每一格的读者都在 0 到 5 处之间。逐格读数（总命中 = 写 + 时间线内读 + 经 `meta()` 读；命令见 §死格）：

| 字段 | 总命中 | 写 | 时间线内读 | 经 meta() 读 | 值里那一处 | 留哪一处 |
| --- | --- | --- | --- | --- | --- | --- |
| start_frame | 26 | 3 | 1 | 22 | `edit_.start_frame()` | 留值 |
| end_frame | 8 | 3 | 2 | 3 | 装载那一刻的记录（真末尾由 `timeline_end()` 现算） | 删（装载的观察回那一步的答案） |
| profile | 10 | 3 | 2 | 5 | 无（宿主面） | 留宿主面一格 |
| substeps | 10 | 3 | 4 | 3 | `edit_.project().session().substeps`（读者零） | 见 4.3 |
| step_seconds | 6 | 3 | 1 | 2 | 无（由档位与子步算出来） | 留宿主面（与档位同格） |
| physics_advanced | 5 | 2 | 0 | 3 | `the_world() != nullptr` | 删（由有没有世界回答） |
| profile_origin | 5 | 3 | 0 | 2 | 无（宿主面） | 留宿主面 |
| preview | 4 | 1 | 2 | 1 | `view_.preview()` | 留视图 |
| profile_request | 4 | 3 | 1 | 0 | 无（宿主面；存盘那一处见 6.7） | 留宿主面 |
| profile_sha256 | 4 | 2 | 1 | 1 | 无（宿主面） | 留宿主面 |
| world_start | 3 | 2 | 1 | 0 | `the_world_start_of(view_.preview())` | 删（视图那一格算出来） |
| time_base | 3 | 1 | 2 | 0 | 无（跑的方式） | 留宿主面 |
| profile_handover | 3 | 1 | 0 | 2 | 无（宿主面） | 留宿主面 |
| ok | 1 | 1 | 0 | 0 | 无 | 删（只写不读） |
| camera_track_source | 2 | 2 | 0 | 0 | `edit_.camera_source()` | 删（只写不读） |
| camera_keyframes | 2 | 2 | 0 | 0 | `edit_.camera_keys().size()` | 删（只写不读） |
| edit_graph | 2 | 2 | 0 | 0 | `edit_graph_slot()` | 删（只写不读） |
| ik_graph_text_bytes | 3 | 2 | 1 | 0 | 那份图的文本 | 删（唯一读点是写它的那行日志） |
| ik_graph_text_sha256 | 3 | 2 | 1 | 0 | 同上 | 删（同上） |

这 19 个被碰过的字段按归宿分四堆：宿主面 7 格（物理档那 5 格、`time_base`、`step_seconds`——最后这一格由档位与子步算出来，跟档位同格）；值里那一份的副本 4 格（`start_frame`、`end_frame`、`preview`、`substeps`，留值）；投影 2 格（`world_start` 由 `view_.preview()` 算出来、`physics_advanced` 由「有没有世界」回答，都删）；死格 6 格（`ok`、`camera_track_source`、`camera_keyframes`、`edit_graph` 只写不读，`ik_graph_text_bytes`、`ik_graph_text_sha256` 只被写它的那行日志自读，都删）。A1 4.6 已就「档位算不算编辑数据」提了同一个拍板，见 6.7。

4.3 物理档与子步今天有三处。档位对象 `world_profile_`（`timeline.h:904`，时间线这一侧唯一的活的一份）、子步 `meta_.substeps`（读数结构里的一份，被世界键与世界步进读：`timeline_world.cpp:92,415,416`）、值里 `edit_.project().session().substeps`（`core/project_value.h:25`，由 `the_project_with_the_run_options` 写：`timeline.cpp:588-592` → `core/project_value.cpp:93`）。

值里那一处**读者零**：

```bash
$ grep -rn --include=*.h --include=*.cpp -E 'session\(\)\.substeps|\.session\.substeps' src
src/core/project_value.cpp:93:    session.substeps = substeps;                       ← 写
src/session/project_file.cpp:150:    add_member(&session, "substeps", j_int(doc.session.substeps));   ← 写文件（读的是 ProjectDocument，不是值）
src/session/project_file.cpp:457:        doc.session.substeps = static_cast<int>(number);               ← 读文件
```

公式：同一个数（`inputs.substeps`，`timeline.cpp:502`）写进两处，世界键读的是读数结构里的那一份，值里那一份只有存盘会把它抄出去（`timeline_edit.cpp:442` 写的也是 `meta_.substeps`）。留哪一处：留值里 `edit_.project().session().substeps`（它才是随文档活下去的那一格），世界的键改读它，`meta_.substeps` 删。语料里 `substeps` 的另一半在 `PhysicsProfile::substeps`（档位的默认值），那是档位的格，不是第三份。

4.4 帧缓存的命中与未命中各有一对计数。派生存储那一对是 `frames_asked`/`frames_answered`（`derived_store.h:178,179`，写点 `derived_store.cpp:301,303`，读数 `derived_store.cpp:318,324,325,339`）；会话那一对是 `cache_hits_`/`cache_misses_`（`timeline.h:914,915`，写点 `timeline.cpp:1005,1163,1006,1181`）。同一个事件：`timeline.cpp:1149` 的 `note_a_frame_query(held_the_frame)` 与 `:1163/:1181` 的两次自增。留哪一处：留存储那一对（它们进的是存储自己的账与 `derived_store_ledger_*`），会话那两格删；逐模型的 `cache_hits_by_model`/`cache_invalidations_by_model`（`timeline.h:688,689`）不是副本，它们答的是「哪一份模型」，来源是 `derived_.frames.hits_of/invalidations_of`（`timeline_frame_cache.cpp:86,96`）。

4.5 解析过的图有两处缓存。存储里 `DerivedStore::parsed_graphs`（`derived_store.h:164`，键是那份文本的身份，`timeline_digest.cpp:417,425`）；会话上 `derived_graphs_`（`timeline.h:922`，键是资产指针，`timeline_digest.cpp:439`）。两者输入不同（文档自己那一格的文本对模型资产骨架），不是同一个事实的两份；但它们是同一族的两个缓存，一个在存储、一个在会话。留哪一处：两格都进存储（键分别是文本身份与资产身份），会话上不留缓存。另有一格死副本：`DerivedGraph::text`（`timeline.h:822`）是那份图的序列化副本，读者只有 `ik_graph_text` 一处（`timeline_digest.cpp:479`）。

4.6 驻留状态的三把键都是值里已有那一份的副本：`resident_edit_identity_`（对 `edit_.identity()`）、`resident_model_identities_`（对每个模型的 `identity()`）、`resident_frame_key_`（对 `view_.frame_key()`）。三格都只在比较里用（`timeline_world.cpp:359,360,370,381,464`、`timeline_gesture.cpp:80`）。它们不是「第二份事实」，而是「这一份驻留状态是按哪一版算的」的键——键必须与它守的那份状态同住。留哪一处：留驻留状态那一处（`poses_` 与求值器搬到哪里，这三格就跟到哪里），值里那三处不动。

4.7 世界的读数有两处，会话那一处是死的。真读数在 `PhysicsWorldReadings`/`PhysicsReportBuilds`/`PhysicsSnapshotReadings`（`the_world()->readings()`、`report_builds()`、`snapshot_readings()`，`timeline_world.cpp:167-177`）与存储里的 `WorldLedger`（`derived_store.h:39-46`）。会话的读数结构里另有一整套世界格（`world_inputs_digest`、`world_substeps`、`world_snapshots`、`world_restores`、`world_restored_frame`、`world_replayed_frames`、`world_snapshot_*` 六格、`world_steps`、`world_builds`、`report_builds`、`box_snapshots`、`joint_geometry_*`、`world_edits_*`）——**全部零触碰**（§死格）。留哪一处：留世界自己与 `WorldLedger`，读数结构里那一整套删。

4.8 三个内容键的副本，见主表后面那一段：`identity_` 的副本是 `resident_edit_identity_`，`frame_key` 的副本是 `resident_frame_key_`，`picture_key` 时间线这一侧没有副本。

## 死格

25 格里有几格是死的？按「全仓搜不到写点」这一条，答案是零：每一格都至少有一处写点。命中最少的几格（这条命令数的是格名在 `src/` 下出现的次数，声明算一次）：

```bash
$ for n in meta_ the_graph_file_this_load_names_ edit_ assets_ view_ undo_stack_ carrier_ world_profile_ evaluator_ poses_ derived_ log_ the_channel_is_behind_the_picture_ evaluations_ cache_hits_ cache_misses_ last_error_ resident_edit_identity_ resident_model_identities_ derived_graphs_ log_parse_problems_ ik_half_ ik_half_totals_ resident_frame_key_ session_sequence_; do
    printf '%4d %s\n' "$(grep -rnw --include=*.h --include=*.cpp -- "$n" src | wc -l)" "$n"
  done | sort -n
   2 log_parse_problems_
   4 cache_hits_
   4 cache_misses_
   5 resident_model_identities_
   5 the_graph_file_this_load_names_
   6 resident_edit_identity_
   7 ik_half_totals_
   7 resident_frame_key_
   7 the_channel_is_behind_the_picture_
   7 world_profile_
   8 derived_graphs_
   8 session_sequence_
  15 ik_half_
  16 last_error_
  18 evaluations_
  21 poses_
  29 assets_
  30 carrier_
  31 undo_stack_
  35 evaluator_
  47 view_
  63 meta_
  70 log_
 111 derived_
 211 edit_
```

两处最小格的解释，免得被读成死格：`log_parse_problems_` 的两次是声明与写点（`timeline.h:923` 与 `:562`），写的是图解析失败的理由，**没有任何读者**——它是有写点、零读者的那一类；`cache_hits_`/`cache_misses_` 的两次是声明与 accessor（`timeline.h:914,915` 与 `:684,685`），accessor 的唯一调用点在判据里（`tests/test_418:42`）。`70` 那一行的 `log_` 里还有 4 处属于 `GizmoSession::log_`（`gizmo_session.h:446`），`111` 那一行的 `derived_` 里有 23 处属于 `AppSession::derived_` 与 `SessionHost::derived_`（另外两个对象各自的格）。

真正的死格在读数结构里。`TimelineRun` 85 个字段，逐字段数「谁写过它、谁读过它」：

```bash
$ for f in ok error instances physics_bodies start_frame end_frame profile_request profile profile_origin profile_handover profile_sha256 world_inputs_digest world_substeps world_snapshots world_snapshot_interval world_restores world_restored_frame world_replayed_frames world_snapshot_measured world_snapshot_bytes world_snapshot_retained world_snapshot_capture_ms world_snapshot_restore_ms substeps step_seconds physics_advanced preview world_start time_base camera_track_source camera_keyframes camera_aspect evaluations world_steps seed_preroll_blend_steps seed_preroll_hold_steps cache_hits cache_misses cache_hits_by_model cache_invalidations_by_model rewinds world_builds report_builds box_snapshots joint_geometry_builds joint_geometry_reuses world_edits_touched world_edits_untouched edit_key cache_size edit_before_sha256 edit_after_sha256 edit_unchanged edit_records_before edit_records_after edit_graph ik_graph_constraints ik_graph_driven_frames ik_graph_text_bytes ik_graph_text_sha256 undo_depth undo_cursor undo_top_bytes undo_top_sha256 carrier live_end_frame live_max_frame project samples named_digests digests_computed model_usage usage_totals asset_parses asset_parse_hits ik_half_pose_copies ik_half_sampler_builds ik_half_controller_samples internal_ik_hierarchy_builds internal_ik_pose_copies asset_bytes_shared asset_bytes_exclusive asset_slots model_assets log; do
    n=$(grep -rn --include=*.h --include=*.cpp -E "(meta_|\\bmeta(\\(\\))?)\\.$f\\b" src | wc -l); printf '%3d %s\n' "$n" "$f"
  done | sort -n
      0 asset_bytes_exclusive   0 asset_bytes_shared   0 asset_parse_hits   0 asset_parses   0 asset_slots   0 box_snapshots   0 cache_hits   0 cache_hits_by_model   0 cache_invalidations_by_model   0 cache_misses   0 cache_size   0 camera_aspect   0 carrier   0 digests_computed   0 edit_after_sha256   0 edit_before_sha256   0 edit_key   0 edit_records_after   0 edit_records_before   0 edit_unchanged   0 error   0 evaluations   0 ik_graph_constraints   0 ik_graph_driven_frames   0 ik_half_controller_samples   0 ik_half_pose_copies   0 ik_half_sampler_builds   0 instances   0 internal_ik_hierarchy_builds   0 internal_ik_pose_copies   0 joint_geometry_builds   0 joint_geometry_reuses   0 live_end_frame   0 live_max_frame   0 log   0 model_assets   0 model_usage   0 named_digests   0 physics_bodies   0 project   0 report_builds   0 rewinds   0 samples   0 seed_preroll_blend_steps   0 seed_preroll_hold_steps   0 undo_cursor   0 undo_depth   0 undo_top_bytes   0 undo_top_sha256   0 usage_totals   0 world_builds   0 world_edits_touched   0 world_edits_untouched   0 world_inputs_digest   0 world_replayed_frames   0 world_restored_frame   0 world_restores   0 world_snapshot_bytes   0 world_snapshot_capture_ms   0 world_snapshot_interval   0 world_snapshot_measured   0 world_snapshot_restore_ms   0 world_snapshot_retained   0 world_snapshots   0 world_steps   0 world_substeps
      1 ok   2 camera_keyframes   2 camera_track_source   2 edit_graph   3 ik_graph_text_bytes   3 ik_graph_text_sha256   3 profile_handover   3 time_base   3 world_start   4 preview   4 profile_request   4 profile_sha256   5 physics_advanced   5 profile_origin   6 step_seconds   8 end_frame   10 profile   10 substeps   26 start_frame
```

读数：66 个字段全仓零写零读（含 `TimelineRun::carrier` 这一格——判词在读数结构里的死副本，与 `carrier_` 是同一个结论）、4 个只写不读（`ok`、`camera_track_source`、`camera_keyframes`、`edit_graph`）、2 个只被写它的那一行日志自己读（`ik_graph_text_bytes`、`ik_graph_text_sha256`），真的被读的只有 13 个。`TimelineFrameSample::evaluations`（`timeline.h:302`）同一条命：写 5 处、读者零。

补充一条同向的读数：`grep -rn 'ik_half_totals()' src` 只命中 `timeline.h:594`、`grep -rn 'evaluations()' src` 只命中 `timeline.h:681`、`asset_parse_hits()` 只命中 `timeline.h:764`、`cache_size()` 只命中 `timeline.h:680`——四条 accessor 全仓零调用，命中的都是声明那一行。

## 存疑

6.1 求值器与姿态表（`evaluator_`、`poses_`）的家。我写的是派生存储，理由是：世界今天就在那里（`derived_store.h:30,169`），而姿态表本来就是「一帧算出来的派生量」，键已经在 `resident_*` 那三格里。另一个同样说得通的去处是宿主面（把两者当「跑的方式」的现场，跟渲染设备、导出线程表住在一起），或者按 spec:64 让算子层按次建。三者对「会话只剩三份值」是等价的，对「谁在什么时候淘汰它」不一样：存储有预算与淘汰（`DerivedStore::settle`），宿主面没有。需要用户拍板。

6.2 `the_channel_is_behind_the_picture_` 能不能直接删。它记的是「姿态通道落后于画面」，而这两侧都能读到：通道就是 `poses_`，画面那一份的姿态水印在 `derived_.frames` 的条目里（`FrameCacheEntry::state.pose_sha256`）。但帧缓存关着的时候没有条目可比（`timeline.cpp:1140` 的 `cache_in_play` 为假），那时这一格就是唯一的答案。我按「与它描述的通道同住」写成派生存储；要不要改成一次比较、删掉这一格，要用户定。

6.3 `derived_graphs_` 的键。今天键是 `const ModelAsset *`（`timeline_digest.cpp:439`），注释（`timeline.h:815-818`）自己说它是「指向本会话解析资产的一根指针」，于是开一份新会话必须清空它（`timeline.cpp:201`）。搬进存储之后键应当是资产的身份而不是地址（存储里的 `ParsedGraphSlot` 就是按身份键的），否则「同一个地址被下一份资产占去」这条风险要跟着搬。改键要不要动 `asset_of`/`the_derived_graph` 的签名，需要与资产那一格（`assets_`）一起定。

6.4 `assets_` 算不算派生。我按「派生存储」写，但它与存储里其它格有一个区别：别的格的键是三份值的身份，`assets_` 的键是盘上文件（路径、字节、写入时刻）。如果用户认为「解析过的资产是输入的一部分」，那它就该跟宿主面（跑的方式）走，或者成为第四份值。这一条与 spec 的「三份值之外无编辑事实」不冲突（资产不是编辑事实），但与「存储里每一格都记着自己按哪一份值算出来」那句冲突。需要拍板。

6.5 `ik_half_` 补什么键。它今天是一格、只答「最近一次」，而读者是隔一拍来的（控制器读数算子）。补键的最小形状是（帧号、编辑身份、视图帧键），与帧缓存那一条同源；也可以干脆不缓存、让那条读数算子自己算一遍。前者省一次解算，后者少一格状态。需要用户定。

6.6 `session_sequence_` 降级之后，它今天那六个键怎么改：帧缓存那一格（`timeline_frame_cache.cpp:21`）、每帧记名（`timeline_digest.cpp:624`）、`frame_identity` 的文本（`:605`）、`frame_state` 的判据（`timeline.cpp:1080`）、产物证据的键（`edit_seam.cpp:86`）、行模型与 `AppStateStamp`（`readings.cpp:28,32,45`）。这些键要的是「这是哪一份会话/哪一次开档」，而编辑数据的身份回答不了「同一个文件重新打开之后还是同一份值」这件事。所以降级不是改一个名字：要么承认「会话代号」是宿主的格、这些键读宿主的号，要么给值一个「打开序号」。与 A1 4.1 同一个拍板。

6.7 档位与子步在存盘里的那一份。`timeline_edit.cpp:441-442` 把 `meta_.profile_request` 与 `meta_.substeps` 写进工程文件（`project_file.cpp:149` 写、`:452` 读回来），于是「换一次档再存盘，字节就变了」。这要么让档位成为编辑数据（进身份、进撤销、进文件），要么让它完全离开文件。A1 4.6 与 6.1 已经从会话那一侧提了同一件事；从时间线这一侧补一句：值里还有一格 `edit_.project().session().substeps` 读者零（4.3），所以「档位进值」这件事今天只做了一半。需要用户拍板。

6.8 物理那几个格我判它们不在这张表上：世界的每一格在 `DerivedStore::world`（`derived_store.h:29-35`）与步进器自己（`PhysicsWorldReadings`、快照环、`WorldLedger`），时间线经 `the_world()` 借一个裸指针。物理档按值在会话上（`world_profile_`）我判宿主面。如果用户认为「物理档属于编辑数据」（它会改变同一帧的字节），那 `world_profile_` 与 `edit_.project().session().profile` 就要合并成一格、进值的身份；那一格今天的读者是 `timeline_edit.cpp:441`（存盘）与 `timeline_world.cpp:92`（世界键）。
