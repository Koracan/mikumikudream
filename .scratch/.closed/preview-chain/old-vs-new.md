# 预览全链条：旧实现与当前实现的逐处对照

旧 = .dsh/wt/base（999b9de7，重构前的检出）；新 = 仓库根。行号取自实读，标了「实测」的条目我在真窗口上量过。

## 0. 一句话

两边都只有**一个**世界对象。规则（用哪一套预览）两边都只有一处权威：会话的 View。差别在于**谁来把世界按这条规则摆正**：旧把「哪一套预览」当成每帧施加在世界身上的动作，并把切换预览做成一笔世界操作（清键、重设预滚、把世界摆到游标）；新只在读的时候把 View 的规则与缓存里那份世界的身份比一比，切换预览本身只写视图那一格。再加上旧有一拍推世界、新的没有，你看到的「切过去变了、然后不动」就同时被这两件事解释。

## 1. 世界：几个，谁摆它，谁推它

旧：

- the_world() 返回 derived_.world.stepper.get()（.dsh/wt/base/src/session/timeline.h:629），头注释写明「世界只有一份，它住在那份存储里；会话手上没有第二份」（同文件 628）。
- 只在开会话时造一次（timeline.cpp:554），之后所有重建都是 request_rebuild 落在同一个对象上。
- 「哪一套规则」不记在世界上：advance_world_policy 每走一帧第一行就 apply_seed_preroll(world_start)（timeline_world.cpp:185）；切预览（:248）、reset（:305）各再设一次。

新：

- DerivedStore 里只有一格 WorldSlot.stepper（src/operators/derived_store.h:137-140），the_derived_store() 进程内一份。
- 只在第一次重建时造（src/operators/world.cpp:155-156）。
- 规则本身不在这份缓存里：每一次读、每一拍都从 View 取（the_world_starts_over(view) = view.preview() != real-time，world.cpp:28、210、299）。世界槽里那两格只是**缓存的有效性记账**——「手里这份结果当初是按哪条规则、哪把键算出来的」（built_on、walked_from_the_start_frame，world.cpp:37、278），只在「这份缓存还答不答得了这一次读」里出现，判断的另一半永远来自 View。
- 预滚与快照开关住在 stepper 上（也就是缓存里），因为它们影响结果，缓存就得记下上次是按哪条规则设的（seeded_from_the_start_frame，world.cpp:52-54）；规则一换，那把键被置空，下一次读只好重放。设的时机也只有重建那一刻（world.cpp:159-161）。

差异：

- W1 旧每帧重设预滚与快照开关；新只在重建时设一次 → 同一个世界在实时预览下仍带着导出那套预滚与快照环（改动无害但确凿：实时下不会用到快照，环白留）。
- W2 旧的切换会 go_to(游标)（timeline_world.cpp:250），把世界当场摆到游标上并按新规则重建或重放；新什么都不摆。
- W3 旧的切到导出把世界键置空（:246-247），保证下一次读一定重放；新要靠缓存里那份世界当初是不是从起始帧走出来的（world.cpp:37 的第二格，写点 :278），而它记的是「上一次读走的是哪条规则」，所以切到导出是否重放取决于那份缓存的历史，不是「切到导出」这个动作。规则的权威仍在 View。
- W4 同帧再读：旧有两支命中，第二支 republish_the_frame 就地重算、零子步（timeline_world.cpp:474-484 + timeline_gesture.cpp:69-91）；新键一旧就落进 frame==here 支（world.cpp:231-232）走完整一帧 begin_frame/substep/end_frame（:253-256）→ 同一帧多走一拍物理。
- W5 没有世界时：旧把 here 退回求值器驻留帧（timeline_world.cpp:438-441），第一次建世界从起始帧走到游标（:446-447）；新 here=-1（world.cpp:203），实时规则下只在游标那一帧种下（:216-218）→ 实时预览的第一份世界没有前史。
- W6 重建判词：旧在重放循环里逐帧判，一帧内还能因 NoSnapshot 再重建一次（timeline_world.cpp:496 -> 191-194，计数 :218）；新一次读最多重建一次且在走之前（world.cpp:248-249），can_rewind_to 在 src 已无调用点，原因也只剩布尔（答不出为什么重建）。
- W7 物理骨集：旧有备忘且文档图不 present 就跳过（timeline_world.cpp:101-141）；新每次算键都重算、无 present 门（world.cpp:47-72）。
- W8 reset_physics：旧任何预览都执行，写 built_on、置 walked_from_the_start_frame=false、request_rebuild(游标帧)，并就地 evaluate+IK+清记事（timeline_world.cpp:287-349）；新非实时直接拒绝（ledger_family.cpp:95-104），只 reset_world()+清键，不请求重建、不重算这一帧（world.cpp:264-280）→ 重置后 rig 键没变，the_pose_at 直接返回重置前那份结果，画面不会因重置而换（derived_store.cpp:97）。
- W9 实时那一拍：旧有独立路径 place_the_anchors + continue_substeps（不 evaluate）+ 快慢两条 republish + IK（timeline_world.cpp:393-433）；新全树没有一拍，continue_substeps 与 place_the_anchors 只有定义没有调用点。
- W10 求值器：旧求值器手里有世界，物理在 evaluate 内推进（timeline.cpp:582；eval/skeleton_evaluator.cpp:1061-1083）；新用 nullptr 建（derived_store.cpp:89-90），物理由 world.cpp 在外面推（:135-144）→ 新每次求值都走 eval.physics_not_advanced 那条警告分支（skeleton_evaluator.cpp:1041-1047）。
- W11 控制器 IK 半场：旧在四处跑（timeline_world.cpp:325、429、504、timeline_gesture.cpp:83），写进 results_；新 apply_controller_ik 全树只有定义没有调用点（src/eval/ik_apply.cpp:162）。

## 2. 一拍（钟）

旧：

1. TheBeatClock：PreciseTimer、setSingleShot(true)（gui/the_beat.cpp:23-33）；到点若 OperatorDoor::depth()!=0 就让开（:37-45）；日程绝对，落后一格重锚。
2. 一拍 = 一条 beat_viewport 调用（gui/shell.cpp:506-511）→ run_the_beat_viewport（gui/the_beat.cpp:92-143）：
   - 走一格：playing ? the_playback_walks_a_beat() : the_world_goes_on_one_beat()（:102）；
   - QCoreApplication::sendPostedEvents()（:106）；
   - take_the_picture_of_this_beat（:74-90）：site 不在或「手里这张就是这一刻这张」→ 整拍跳过，只交显示开关（:79-84）；
   - viewport->update()；再一次 sendPostedEvents()（:108-109）；答案读 frames/uploads/pixels_matched。
3. 这一条算子自己声明 kWritesTheView（interface_reading_operators.cpp:789-790）→ 每拍都跑一次全套控件刷新（the_catch_up_seam.cpp:81、112-147）。

新：

1. QTimer setInterval(kTheBeatMillis) + start()，非单发（gui/window.cpp:133-138）。
2. beat_once：++beats_ → in_the_beat_=true → call(beat_viewport) → 只补时间视图游标（window.cpp:1033-1049）。
3. beat_viewport（gui/interface_time.cpp:284-364）：playing 时游标 +1；闸 = edit 身份 + picture_key（:325-326）；装配 → take_the_batch → draw_the_batch（同步画）→ update()。
4. 作用域收尾被 in_the_beat_ 挡掉（window.cpp:1054-1055）→ 一拍刷新零个控件；note_the_call 是空函数（:1051）。

差异：

- B1 旧一拍二选一「播放走一格 / 世界走一格」；新只有播放那一条。
- B2 旧一拍刷新全部控件；新一拍刷新零个。
- B3 跳过的判据：旧比 view.picture_key + 姿态序号 + 世界步数 + 编辑版本 + 相机矩阵摘要（app_session_view.cpp:58-67、75-81、41-44）；新只比 edit 身份 + picture_key + 像素对（interface_time.cpp:325-327、viewport.cpp:77-80）。
- B4 旧跳过的一拍仍交显示开关并 update()（the_beat.cpp:79-84、the_catch_up_seam.cpp:178-183）；新跳过就什么都不做，一个像素都不动。
- B5 旧一拍在装配前后各泵一次事件队列；新没有（也没有 flush_viewport_uploads 那种等上传落地的帮手，旧 shell.cpp:998-1013）。
- B6 旧钟在别人调用开着时让开；新钟不让开。
- B7 到末帧：旧停播（app_session_view.cpp:141-152）；新回到起始帧（interface_time.cpp:296-299）。

## 3. 世界行走（seek / 播种 / 预滚 / 快照 / 重建）

旧（timeline_world.cpp）：

- seek_world 分支梯：无位置→起始帧；导出且答不起→起始帧；目标在前→here+1；同帧→该帧；导出且往回→put_the_world_back 取快照（timeline_world_snapshot.cpp:14-39）；实时且往回→target（:459，不回退物理）。
- 命中两支见 W4。
- 重放循环：每帧 advance_world_policy → evaluate → run_the_ik_half → 记 substeps → 快照尾校验（:495-511）；收尾 walked_from_the_start_frame = starts_over（:514）。
- go_to 前面还有一道帧缓存（timeline.cpp:1140-1176），命中完全不碰世界。

新（world.cpp）：

- 唯一门口 the_world_stands_on_the_frame（:176），调用点只有 set_frame/step_frame（frame_family.cpp:70、110）、装配（viewport_scene.cpp:557）、出图（picture.cpp:43-44）、gizmo（gizmo_gesture.cpp:107）。
- 分支梯（:216-247）与旧的对应关系见 W4-W6；没有帧缓存，只有 rig 那一格「这一帧的姿态算在哪里」（derived_store.cpp:76-107）。

差异：W4-W8 已在第 1 节列出；另有两处：

- S1 旧帧缓存命中时 hold_the_cached_frame 把姿态行 adopt 回通道并清通道落后标志（timeline_frame_cache.cpp:27-35）；新无帧缓存，同一帧在两个视图键之间来回问要各算一次。
- S2 旧有元信息记「帧到过、pose 水印、physics_advanced」（timeline.cpp:1055-1066，身份见 timeline_digest.cpp:615-634）；新的 DerivedStore::frames 有读者无写者（derived_store.cpp:44-56）→ state/appearance 里 physics_advanced 与 pose_sha256 永远是默认值（实测：appearance 的 pose_sha256 为空串、physics_advanced=false）。

## 4. 求值与姿态通道

旧：

- evaluate 内：publish_pose 把本帧 FK 写进通道 poses_（skeleton_evaluator.cpp:1056-1057）→ 世界用同一个 poses_ 走子步并写回（:1061-1083）→ 写回后的 trip 把 physics_driven 的行折进 results_（:597-634、:1008）。
- 画面与读数读同一个 results_（viewport_scene.cpp:1017、app_session_readings.cpp:387）。
- 通道落后标志 the_channel_is_behind_the_picture_ 与唯一追上它的写点 publish_the_pose_the_world_reads（timeline_world.cpp:409-412、skeleton_evaluator.cpp:1131-1175）。
- 姿态序号 pose_serial 进了场景身份（viewport_scene.cpp:270）与画面版本（app_session_view.cpp:61）。

新：

- 机器用 nullptr 建、物理在外面推（见 W10）；写回行由 hold_the_write_back 收进 world.written_back（derived_store.cpp:111-126），再由 the_write_back_folds_into_the_pose 折回通道并 republish、最后把通道恢复成折叠前的行（world.cpp:95-121，尤其 119-120）。
- rig 键 = edit_version + frame_key + frame（derived_store.cpp:76-78）；frame_key 含 preview（session/view.cpp:201-206）。
- 场景身份里没有姿态（operators/viewport_scene.cpp:201-213）。

差异：

- C1 画面版本含姿态序号（旧）vs 只含视图键（新，见 B3）。
- C2 通道落后那条时序在新里没有对应机制；折叠末尾反而把通道恢复成折叠前的行（world.cpp:119-120）→ 世界下一次读到的通道是折叠前那份，settled 行只活在 world.written_back 与 results_ 里。
- C3 折叠的守卫里没有「世界站在这一帧」这一项（world.cpp:99-104），旧有（timeline_gesture.cpp:74）。
- C4 慢路在新里恒为重算全部模型（world.cpp:116 传空名单），旧是逐模型判（timeline_world.cpp:365-391）。
- C5 rig 键含 profile/substeps，换了就换机器并令 holds=false（derived_store.cpp:85-94）；旧只在开会话时定一次（timeline.cpp:582）。
- C6 装配读 the_pose_at(edit, 世界视图, frame)（viewport_scene.cpp:557-559），pixel_of/pick 固定把视图换成 export 再读同一个槽（picture.cpp:41-46、566）→ preview 不是 export 时，画与拍是同一格姿态缓存上的两个键，后一次覆盖前一次。

## 5. 装配与视口

旧：

- 装配 → take_the_batch（the_catch_up_seam.cpp:163-176）：无条件 set_display_options；arm_beat_present；the_window_already_holds 且 !scene_dirty() 就不交，否则 set_scene（置 resources_dirty_ + update()）。
- 上传与画在 Qt 的 render 回合（gui/viewport.cpp:378-413），像素对取 renderTarget()->pixelSize()（:187）。
- 像素比只有一处来源 to_device_pixels = pixelSize.width()/width()（:244-246）；**手柄屏幕线乘它**（:176-181、247），骨骼叠加层也取它（:249）；全仓没有 devicePixelRatio。
- 尺寸变了：重读手柄与显示开关那两条答案，只重交手里那一批（shell.cpp:947-969）。

新：

- beat_viewport 装配 → take_the_batch → draw_the_batch 同步画进离屏 → update() 只排一次 paintEvent（gui/viewport.cpp:62-75、84-107、164-181）。
- frame.pixels = qRound(width()*devicePixelRatioF())（:113-114）；手柄线原样进 on_the_screen（:156-157）；bone_overlay_scale = devicePixelRatioF()（:160）。
- 尺寸变了只 draw_the_batch 重画手里那一批（:184-188）。

差异：

- V1 **手柄屏幕线不乘设备像素比**（实测：dpr=2，转轴逻辑像素 (369.24, 202.70)，屏幕线落在设备像素 (369, 203)，整族线画在应到位置的一半处，往上左偏）。
- V2 像素对来源：旧是目标本人的 pixelSize；新是算出来的 qRound(w*dpr)，与离屏目标实际尺寸没有互相校验。
- V3 尺寸变化：旧重读手柄答案（画与点用同一对像素）；新只重画手里那一批，手柄停在旧像素对上算出来的位置直到下一拍重装。
- V4 一批字节的身份：旧含每条实例的姿态文本（viewport_scene.cpp:255-262）；新只有帧/起始帧/预览/编辑版本/条数（operators/viewport_scene.cpp:201-213）。
- V5 上传记账：旧每次上传 push 一条 UploadRecord 并在答案里报 uploads/pixels_matched（gui/viewport.cpp:300-313、the_beat.cpp:121-131）；新只有 draws_，每拍都 core_.upload（offscreen_frame.cpp:230）。
- V6 离屏目标：新里控件与 render_frame 共用窗口那一台 OffscreenFrame（window.cpp:124-126、200），一次渲染帧换像素对就会把控件那张目标拆了重建（offscreen_frame.cpp:157-159）；旧两处目标互不相干。
- V7 装配失败：旧清空手里那一格（attempted/ok=false，app_session_view.cpp:86-88），于是下一拍必重装；新只拒绝这一拍、留着上一批（interface_time.cpp:343-347）。
- V8 render_frame 会经同一格装配（旧），所以一次出图之后下一拍必定重装；新出图走自己的 request 与离屏，不碰控件的键。
- V9 picture_key 的成分：旧只写候选（GestureOverride）；新写整份 GizmoGesture，含 pointer_held/pointer_x/pointer_y（session/view.cpp:208-219、74-139）→ 指针一动就令下一拍重装。

## 6. 控件刷新与状态

旧：

- 一次调用收尾由 note_the_call 判四条（the_catch_up_seam.cpp:67-81）之一才 refresh_the_widgets；脚本作用域还要值动过或进度亮（:84-92）。
- refresh_the_widgets 发 9 条读数算子（state/display/panel/playback/rows/timeline/handles/properties/status，:112-136），再挂时间视图、标题、状态行、菜单勾选、面板标志、导出进度、refresh_panels（:137-147）。
- apply_outcome 只说话，不碰格子（shell.cpp:1113-1129）。

新：

- note_the_scope_closed 无条件 catch_up()（window.cpp:1053-1057），不看值动没动；catch_up 直接读会话值、只对属性面板与标题再发 host_.call（:957-994、690-705）。
- MainWindow::call 对每条不 ok 的调用打 [FAIL]（:398-410）。

差异：

- R1 旧「值动了才刷」；新每作用域收尾必刷。
- R2 旧一拍刷全部控件；新一拍刷零个（B2）。
- R3 旧一次刷新 9 条读数调用；新 0-3 条（结构/时间视图直接读会话值）。
- R4 旧导出进度格每次刷新都写（the_catch_up_seam.cpp:142-146、shell.cpp:1170-1227）；**新全树只有构造时建它（window.cpp:303-319），此后无人写** → 进度条不会亮（代码读出来的，未实跑确认）。
- R5 状态行：旧只在刷新里写（the_catch_up_seam.cpp:139）；新 say() 在 trigger（:514、572）与 catch_up（:992）各写一次。
- R6 [FAIL] 打印面：旧五个入口汇到 apply_outcome 一处（shell.cpp:671/678/685/698/492）；新三处（window.cpp:406、552、567），菜单调用没跑起来时会打两行（406 一次、567 一次）。
- R7 脚本行失败：旧带 [FAIL] 前缀；新是裸句子（window.cpp:510）。
- R8 refresh_widgets 一次让 refreshes_ 涨 2（interface_window.cpp:432 自己 catch_up 一次 + 收尾再 catch_up 一次）；旧把它列在 a_catch_up_reading 里只刷一次。
- R9 属性面板：旧吃结构化三份且不看 dock 可见性（shell.cpp:1302-1305）；新先看可见性，收起时一条调用都不发（window.cpp:690-698）。
- R10 时间视图：旧按 generation 决定重挂还是只移游标；新每次刷新都重灌行与端点（window.cpp:968-987）。

## 7. 切换预览：整条链

旧：菜单行 → run_named_action（shell.cpp:608）→ run_menu_action → host.call(set_preview) → AppSession::set_preview → TimelineSession::switch_preview（timeline_world.cpp:222-250）：写预览格与 meta_.world_start → 清 records →（去导出时）清世界键 → 重设 seed preroll → 清帧缓存 → go_to(游标)（当场重建或重放）→ note_the_call 判「写了视图」→ **就在这一次点击里**刷全部控件 → 下一拍按新规则装配并交付画面。世界切不动时整条拒绝并声明格仍是旧的（app_session.cpp:502-519）。

新：菜单行 → trigger → call(set_preview) → 只写视图格（view_writes.cpp:580-604）→ 作用域收尾 catch_up 刷控件 → 下一拍 picture_key 变了 → 装配，装配时世界按 the_world_stands_on_the_frame 自己判命中/重建/重放。没有「世界没切成」这条拒绝。

差异（前六条是这件事的全部）：

- P1 旧的切换是同步的世界操作；新的是一次视图写（W2）。
- P2 旧切换时清帧记名与帧缓存；新不清（靠 frame_key 里的 preview 自己失效）。
- P3 旧切换时重设预滚与快照；新不设（W1）。
- P4 旧切到导出必重放（清键）；新取决于 walked_from_the_start_frame（W3）。
- P5 旧切回实时有明确承诺「键没换，世界一步不动，接着当前状态走」；新没有这一句，也没有这一步。
- P6 旧在点击里就重建世界并刷控件，画面在下一拍；新的重建与装配都推迟到下一拍装配那次读。

## 8. 这些差异能解释什么（分条，标注确定度）

1. 「实时预览物理完全不动」——**确定**：没有一拍（B1、W9）。实测：停着放 2 秒、约 60 拍，world_diagnostics 的 steps 从 242 到 242，最后一拍 hit=true。
2. 「就算动了画面也不换」——**确定**：闸里没有姿态与世界步数（B3、C1、V4），世界走了画面也不会重装。
3. 「切到实时之后画面变了，而且之后不动」——**机制确定、方向取决于历史**：切换本身不碰世界（P1），所以切过去看到的是这个槽上一次被谁走过的样子；接上是靠键没变而命中（W3），接上之后又没有拍（W9）。
4. 「手柄画在错的位置」——**确定**：V1，实测 dpr=2。
5. 「点骨头点不中 / 每次左键都印 FAIL」——**确定**：press 把「指针下没有手柄」当成武装拖拽（interface_viewport.cpp:434-440），旧只在 g/r 键或抓到手柄时武装（旧 gizmo_session.h:308-315、gizmo_session_ops.cpp:124）。「点空白」和「点一根不能平移的骨」因此都变成拒绝，而拒绝会经 call() 打 [FAIL]（R6）。
6. 「c/g/r 与 Ctrl/Shift 点选坏了」——**确定**：旧在 QCoreApplication 上装事件过滤器，在焦点控件之前收下键（旧 shell.cpp:310、722-745，注释直说结构视图会吃掉可打印键）；新只有 keyPressEvent（window.cpp:929-943）。点选那条是结构视图把 currentItemChanged 也接到了选择上（structure_view.cpp:185-194），按下的替换语义盖掉松开时的加选与范围。
7. 「导出预览不可复现」——**有风险、需实测**：新里切到导出是否重放取决于缓存里那份世界当初是不是从起始帧走出来的，也就是取决于上一次读走过哪条规则（W3/P4）；规则本身每次从 View 读，所以这不是「规则存错了」，而是「缓存的有效性只由一把旧键管着」；旧由清键保证。
8. 「重置物理没反应」——**确定**：W8（重置不重算这一帧，rig 键没变，the_pose_at 直接返回旧结果）。
9. 「进度条不亮」——**代码确定，未实跑**：R4。

## 9. 需要跑起来才能定的（实验设计）

1. 旧基线同序列：export@N → 切实时 → 实时里 0→60→0，读世界账（rebuild 数、steps、snapshot_restores）与骨位置。目的：确认旧的「切回实时接着走」与「实时后退不回退物理」这两条，以及它们与新的差。
2. 新树的键敏感性：在实时预览下依次只改 physics 开关、起始帧、profile、substeps，各读一次 world_diagnostics。目的：定出「切回实时会变成重建」的具体触发面（W3 的输入半）。
3. 同帧再读多走一拍（W4）的代价：同一帧连续读两次装配，比较 steps 增量与画面 sha。
4. 通道折叠（C2）是否造成「读数对、画面不对」：在同一帧交替调 assembly 与 pixel_of，比较骨矩阵与像素。
5. 手柄：dpr=2 下截图量手柄中心与 pixel_of 的比，确认 V1 的比例就是 2（已初步量到）。
6. 进度条：跑一次导出，读进度格与控件可见性（R4）。
7. 旧一拍刷新全部控件的代价（R2）：旧基线播放 1 秒，读 phase 累计与帧率。

## 10. 段落来源

第 1、3、4 段由世界行走与求值通道两份分段核对合成；第 5 段由装配与视口那份合成；第 2、6、7 段由一拍与刷新那份合成，并与我自己的实读交叉过。凡标「实测」的三条（世界不动、手柄位置、appearance 空 water mark）是我在真窗口上量的。
