# A1 普查：AppSession、项目层与宿主面

只读普查。没有改动 src/、tests/、CMakeLists、docs/ 与任何产品代码；本次只写了这一个文件。

## 普查口径

格 = 一个数据成员声明（成员变量、struct 字段），一行算一格（同一行声明两个字段的算一格）。访问器、`constexpr` 常量、`using` 别名、函数声明不算。

本表数的"有主人的对象类型"十个，覆盖会话聚合、它的借条、项目层，以及宿主面的定义面：AppSession、ProjectLayer、ProjectLayer::Hosting、SessionBorrow、SessionHost、HostSessionLender、CheckpointOnScopeClose、HostFacts、AppVerdict、AppPictureInHand。

数格的命令原文（在仓库根跑）：

```bash
c() { printf '%-24s %-40s %s\n' "$1" "$2 $3" "$(sed -n "$3" "$2" | grep -cE '^ *[A-Za-z_].*;$')"; }
c AppSession             src/session/app_session.h          736,754p
c ProjectLayer           src/session/project_layer.h         58,66p
c Hosting                src/session/project_layer.h         22,24p
c SessionBorrow          src/session/session_borrow.h        34,38p
c SessionHost            src/control/host.h                 121,134p
c HostSessionLender      src/control/host_session_lender.h   36,41p
c CheckpointOnScopeClose src/control/host.h                  67,69p
c HostFacts              src/session/app_session.h          433,442p
c AppVerdict             src/session/app_session.h          414,431p
c AppPictureInHand       src/session/app_picture.h           41,45p
```

它的读数（行号区间只框住成员块，块里的注释行不以字母开头，因此不计数）：

| 类型 | 区间 | 格数 |
| --- | --- | --- |
| AppSession | app_session.h 736-754 | 14 |
| ProjectLayer | project_layer.h 58-66 | 9 |
| ProjectLayer::Hosting | project_layer.h 22-24 | 1 |
| SessionBorrow | session_borrow.h 34-38 | 5 |
| SessionHost | host.h 121-134 | 10 |
| HostSessionLender | host_session_lender.h 36-41 | 5 |
| CheckpointOnScopeClose | host.h 67-69 | 1 |
| HostFacts | app_session.h 433-442 | 5 |
| AppVerdict | app_session.h 414-431 | 13 |
| AppPictureInHand | app_picture.h 41-45 | 3 |
| 合计 | | 66 |

主表行数（写完之后数的本文件自己）：

```
$ grep -cE '^\| `[A-Za-z]' .scratch/the-session-is-three-values/census/A1-app-session-and-project-layer.md
66
```

与旧数字的差：handoff 说 AppSession 14 格，我数出来也是 14，不差。差在别处：handoff 把"AppSession 的格"当成这一片的全部，而项目层还有 10 格（含 Hosting），宿主面的定义面还有 37 格（SessionHost 10、HostSessionLender 5、CheckpointOnScopeClose 1、HostFacts 5、AppVerdict 13、AppPictureInHand 3），借条 5 格（14 + 10 + 37 + 5 = 66）。handoff 的另一句"约 256 个形参位"不是这一片的读数（它是算子签名的参数位，在算子层），我不宣称，也没有复核它。

不数的三类，附读数，理由是它们不是"今天住在会话对象、项目层、时间线对象、手柄对象上的格"：

1. 值载荷：一次装配、一次读数、一次调用的载荷。AppViewport 7 条声明（8 个字段，`int width = 0, height = 0;` 同一行）、AppPictureVersion 5、AppState 47、AppStateStamp 16、FileDialogAnswers 4、GizmoGesture 23、AppOutcome 等各读数 struct。它们的家是持有它的那一格（AppPictureInHand::view、DerivedStore::state 等），不是独立的一处事实。
2. 端口机器：ControlPort::Impl 27 格（socket、队列、线程、连接）。control_port.h:26 自己说它 "does not hold the session"，没有一格会被搬进三份值。
3. 派生存储自己的格：DerivedStore 及其六种槽的每一格，去处都是"派生存储"这一格本身；逐格入表只会得到一整列同名结论，不提供判断。若用户要，可以补一张附表。

宿主面的定义面（问题二的答案，落在口径里）：SessionHost 恰好持 10 格 —— DerivedStore、AppPictureInHand、AppVerdict、AppSession（按值！）、FileDialogAnswers、HostSessionLender、CheckpointOnScopeClose、ControlPort、OffscreenSession、GizmoGesture（host.h:121-134）。派生存储产品的持有者是两处：`src/control/host.h:121` 与 `src/cli/temporary_session.cpp:43`（临时会话那一条在栈上自己造一份）；借它的是 `src/session/app_session.h:738` 与 `src/session/timeline.h:908` 两条 const 引用。手里那张画面（AppPictureInHand）与上一句判词（AppVerdict）同样各有两个持有者：host.h:123 / host.h:125 与 temporary_session.cpp:45 / :47。

## 主表

| 格 | 文件:行 | 类型 | 去处 | 写者 | 读者 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| `AppSession::host_` | src/session/app_session.h:736 | HostFacts | 宿主面 | src/gui/session_executor.cpp:74,75,76,77,78（session_host_facts 造出五格）、src/session/app_session.cpp:431（构造整份接下） | src/session/app_session.cpp:445,446,447,611,621,642,643、src/session/app_session_load.cpp:464,465 | 这五格说的是"这一台宿主能做什么"（有没有窗、帮助文本与问人从哪来），不是文档内容；运行方式那两格正是由 real_window、has_a_window 推出来的（app_session.cpp:443-448），会话零行为之后它不能再持一份。 |
| `AppSession::derived_` | src/session/app_session.h:738 | const DerivedStore & | 删 | src/session/app_session.cpp:431（只在构造时绑定；穿过它写的是存储自己的格） | src/session/app_session.h:547,549,550,552、src/session/app_session.cpp:484,485,486、src/session/app_session_derived.cpp:8,10,12,14,23、src/session/app_session_edit.cpp:186、src/session/app_session_load.cpp:90,164、src/session/app_session_readings.cpp:205、src/session/app_session_view.cpp:107、src/session/readings.cpp:25,65 | 借来的引用：存储由宿主唯一持有，口当第四形参递进每一次调用（spec:68）。与宿主那一格 `SessionHost::derived_`（host.h:121）重复，留宿主，这一条是缝进来的线。 |
| `AppSession::the_picture_` | src/session/app_session.h:740 | AppPictureInHand & | 删 | src/session/app_session.cpp:431（构造时绑定） | src/session/app_session.h:544、src/session/app_session_view.cpp:70,71,75,76,80,85-113 | 与宿主那一格 `AppPictureInHand::view/version/the_widget_has_it`（app_picture.h:42,43,44，持有者 host.h:123）重复；画面是宿主交给控件的那一张（app_picture.h:38-40），留宿主，会话这一条是借。 |
| `AppSession::the_verdict_` | src/session/app_session.h:742 | AppVerdict & | 删 | src/session/app_session.cpp:431（构造时绑定） | src/session/app_session.cpp:525、src/session/app_session.h:529、src/gui/interface_input_operators.cpp:290,292,704,722、src/gui/session_executor.cpp:270,278,279,329,346,347、src/operators/reading_operators.cpp:103 | 与宿主那一格 `SessionHost::verdict_`（host.h:125）重复；判词归宿主、由口写（spec:72），会话这一条是借。 |
| `AppSession::borrow_` | src/session/app_session.h:743 | std::unique_ptr<SessionBorrow> | 删 | src/session/app_session.cpp:525、src/session/app_session.cpp:491,492（换项目后重指） | src/session/app_session.cpp:524,525,526,527 | 借条机器本身：新签名是"本次调用的参数 + 三份 const 值 + 宿主持有的派生存储"（spec:69），借条没有位置；它里面那五格也一样（见下）。 |
| `AppSession::the_project_` | src/session/app_session.h:744 | std::unique_ptr<ProjectLayer> | 删 | src/session/app_session.cpp:489,490、src/session/app_session_load.cpp:130,180 | src/session/app_session.h:517,518,527,530,531,561,564、src/session/app_session_load.cpp:135,137,392,423,503,507,511,543,544、src/session/readings.cpp:42,139 | 层这一层要消失：三份值由会话按值持有、宿主按值持有会话（spec:19），层的十格逐个另有去处，只留指针就是留兼容口。 |
| `AppSession::profile_choice_` | src/session/app_session.h:745 | std::string | 宿主面 | src/session/app_session.cpp:456,531,532、src/session/app_session_load.cpp:44、src/session/app_session_readings.cpp:234,237 | src/session/app_session.h:498、src/session/app_session_load.cpp:73,85,163、src/session/app_session_readings.cpp:233 | 跑的方式：代码自己说 "The profile is machine state"（app_session_readings.cpp:215），换档换的是求值器与步进器、不动场景（:198-217）。它是否同时是文档内容，见 存疑 6.1。 |
| `AppSession::physics_profile_` | src/session/app_session.h:746 | std::string | 宿主面 | src/session/app_session.cpp:457,532 | src/session/app_session_readings.cpp:224 | 同"跑的方式"的另一半：物理关掉时回到哪个档，由宿主形状派生（app_session.cpp:443-448 与 kAppSessionProfileNone 的注释 app_session.h:34）。 |
| `AppSession::render_device_` | src/session/app_session.h:748 | mutable std::string | 宿主面 | src/session/app_session.cpp:458,473、src/session/app_session_readings.cpp:299 | src/session/app_session.cpp:465,471,476、src/session/readings.cpp:51,86、src/session/app_session.h:500 | 渲染设备：spec:20 点名归宿主面；答案自己说它不是编辑、不进工程文件、下一次运行按宿主形状重新取（app_session_readings.cpp:303-305）。 |
| `AppSession::the_device_was_asked_` | src/session/app_session.h:749 | mutable bool | 宿主面 | src/session/app_session.cpp:459,464、src/session/app_session_readings.cpp:300 | src/session/app_session.cpp:463 | 设备那一格的"这一问问过没有"的备忘录（app_session.h:732-734），随设备格一起搬；它是一条懒问的闩，不是会话事实。 |
| `AppSession::export_mutex_` | src/session/app_session.h:751 | mutable std::mutex | 宿主面 | 就地构造（锁它就是写它） | src/session/app_export.cpp:244,255,280,291,300,540、src/operators/the_readings.cpp:244 | 导出线程表的锁：spec:20 把导出线程表归宿主面。 |
| `AppSession::export_last_` | src/session/app_session.h:752 | mutable std::shared_ptr<AppExportMailbox> | 宿主面 | src/session/app_export.cpp:543 | src/session/app_export.cpp:246、src/operators/the_readings.cpp:245 | 最后一次导出的进度信箱（作业放手之后留下的上一份），与线程表同一族，归宿主面。 |
| `AppSession::export_jobs_` | src/session/app_session.h:753 | mutable std::vector<std::shared_ptr<AppExportJob>> | 宿主面 | src/session/app_export.cpp:542,275,287 | src/session/app_export.cpp:257,268,281,283,292,301 | 导出线程表本体。 |
| `AppSession::export_hold_taken_` | src/session/app_session.h:754 | mutable bool | 删 | src/session/app_export.cpp:544、src/operators/the_readings.cpp:249 | src/operators/the_readings.cpp:249 | 判据的开关：只服务 `$MMDM_EXPORT_HOLD`（the_readings.cpp:27-63），产品行为不读它；spec:78 判据面整批删，这一格随那一趟走。见 存疑 6.6。 |
| `ProjectLayer::timeline_` | src/session/project_layer.h:58 | std::unique_ptr<TimelineSession> | 删 | src/session/project_layer.cpp:23 | src/session/project_layer.h:31,32、src/session/project_layer.cpp:23 | 三份值本身就住在这份会话里，新形状由会话按值持有它们（spec:19），层的这一条指针没有可指的东西了。 |
| `ProjectLayer::gizmo_` | src/session/project_layer.h:59 | GizmoSession | 删 | src/session/project_layer.cpp:23,25,27,28 | src/session/project_layer.h:34,35、src/session/app_session.h:530,531 | 手柄机器的家是算子层（spec:64：两台机器是"落在会话上的操作的实现"）；层这一格只是它今天挂的地方。 |
| `ProjectLayer::project_path_` | src/session/project_layer.h:60 | std::string | 宿主面 | src/session/app_session_load.cpp:119,543（经 project_layer.h:38） | src/session/project_layer.h:37、src/session/app_session.h:561、src/session/readings.cpp:52、src/session/app_session_load.cpp:71,144,147 | 盘上"这一份文档是哪个文件"：与存盘点同生同死（同一处装载/保存写，load.cpp:119 与 :543 相邻于 :124 与 :544），且它不进任何字节产物 —— 把它当编辑数据，同一份内容存到两个路径就成了两份内容。 |
| `ProjectLayer::format_note_` | src/session/project_layer.h:61 | std::string | 删 | src/session/app_session_load.cpp:120 | src/session/app_session_load.cpp:503 | 装载那一刻的观察（"format=..."），只在 open_project 那一条答案里用一次；结果不是状态（spec:72）。 |
| `ProjectLayer::reference_note_` | src/session/project_layer.h:62 | std::string | 删 | src/session/app_session_load.cpp:121 | src/session/app_session_load.cpp:507 | 同一个理由：装载那一刻记下的"文件里写的那串 reference"，只是那一条答案的一段。 |
| `ProjectLayer::frame_note_` | src/session/project_layer.h:63 | std::string | 删 | src/session/app_session_load.cpp:122 | src/session/app_session_load.cpp:511 | 同一个理由：文件里的游标越界、于是站到起始帧 —— 那是装载这一步的自证，进那条答案。 |
| `ProjectLayer::save_point_` | src/session/project_layer.h:64 | Identity | 宿主面 | src/session/app_session_load.cpp:124,177,544 | src/session/project_layer.h:47、src/session/readings.cpp:42,139 | 存盘点：spec:20 点名归宿主面。脏/不脏就是它与编辑数据身份的相等（readings.cpp:139），它不是编辑数据的一部分。 |
| `ProjectLayer::session_generation_` | src/session/project_layer.h:65 | long long | 宿主面 | src/session/project_layer.cpp:19,23 | src/session/project_layer.h:50、src/session/app_session.h:564、src/session/readings.cpp:41、src/operators/reading_operators.cpp:26 | 会话代号：spec:20 点名归宿主面，它是宿主那一问"我挂的还是不是这一份"的答案（app_session.h:562-563）。与 TimelineSession::session_sequence_ 是同一件事的两份计数，见 重复 4.1。 |
| `ProjectLayer::playing_` | src/session/project_layer.h:66 | bool | 视图 | src/session/project_layer.h:55、src/session/app_session.h:518（经它：src/gui/interface_action_operators.cpp:82,85、src/operators/session_rows.cpp:1033、src/session/app_session_view.cpp:142,147） | src/session/project_layer.h:54、src/session/app_session.h:517、src/gui/the_beat.cpp:102、src/gui/interface_input_operators.cpp:535、src/gui/interface_reading_operators.cpp:473,542、src/operators/edit_actions.cpp:418,476、src/operators/session_actions.cpp:310、src/operators/session_rows.cpp:458,1032,1034、src/session/app_session_keys.cpp:137、src/session/app_session_view.cpp:139、src/session/gizmo_session_ops.cpp:151 | 它由 play_pause 那条算子写，而算子只收三份 const 值、答案的六种写面里只有"写视图"容得下它；它不进工程文件（project_file.cpp 无 playing）、不进撤销栈、不改编辑数据，只改"此刻怎么看这一份文档"。见 存疑 6.3。 |
| `ProjectLayer::Hosting::the_operator_session` | src/session/project_layer.h:23 | AppSession & | 删 | src/session/app_session.cpp:479（the_layer_hosting） | src/session/project_layer.cpp:27（写进手柄机器） | 为够到会话而缝的线之一（spec:37 第 10 条）：手柄机器写控制器值时借这份会话去开那条算子调用（src/operators/gizmo_actions.cpp:383,400,457,538,648,711）。 |
| `SessionBorrow::session_` | src/session/session_borrow.h:34 | AppSession & | 删 | src/session/session_borrow.cpp:23 | src/session/session_borrow.cpp:41,42 | 借条上的会话引用：借条整体要死（spec:69），它没有读者了。 |
| `SessionBorrow::surface_` | src/session/session_borrow.h:35 | std::string | 删 | src/session/session_borrow.cpp:23、src/session/session_borrow.h:28 | src/session/session_borrow.cpp:24,35 | 它是"这一次谁在问"的缓存：调用者每次进来都重说一遍（session_borrow.h:28 set_surface、host.cpp:67 的 surface 形参），所以它属于这次调用，不是跨调用的格。 |
| `SessionBorrow::operator_name_` | src/session/session_borrow.h:36 | std::string | 删 | src/session/session_borrow.cpp:32 | src/session/session_borrow.cpp:47,48 | 同上：这一次调用的算子名，唯一用途是换项目后照原名再借一遍（:46-49），借条死了它一起走。 |
| `SessionBorrow::digests_` | src/session/session_borrow.h:37 | AppSessionDigests | 删 | src/session/session_borrow.cpp:23、src/session/session_borrow.cpp:39（the_site_is） | src/session/session_borrow.cpp:25（把地址挂上借条） | 摘要来源那台机器：它随借条活、随借条走；读数成为算子（spec:46）之后它是那一次读数调用里的局部，不再是一条跨调用的状态。 |
| `SessionBorrow::ticket_` | src/session/session_borrow.h:38 | mmdm::WritingContext | 删 | src/session/session_borrow.cpp:24,25,27,35,36,38 | src/session/session_borrow.cpp:33,43,48 | 借条那张纸本身：新签名用三份 const 值与派生存储，没有借条，也没有那块"读的一半/写的一半"的壳。 |
| `SessionHost::derived_` | src/control/host.h:121 | DerivedStore | 宿主面 | src/control/host.cpp:52（构造，交给会话的是引用） | src/control/host.cpp:52 | 派生存储由宿主唯一持有（spec:68）：它比会话先出生、比会话后消失（host.h:120 的注释），换一份项目也不换它。它是这一族里唯一的产品持有者之一，第二个见 重复 4.4。 |
| `SessionHost::the_picture_` | src/control/host.h:123 | AppPictureInHand | 宿主面 | src/control/host.cpp:52 | src/control/host.cpp:52、src/session/app_session_view.cpp:85（经会话手上那条引用） | 手里那张画面归宿主（host.h:122 的注释、app_picture.h:38-40）：常驻拍把它交给控件，装配往它里面落。 |
| `SessionHost::verdict_` | src/control/host.h:125 | AppVerdict | 宿主面 | src/control/host.cpp:52 | src/control/host.cpp:52、src/session/the_answer.cpp:57-69（口收尾时写它） | 上一句判词归宿主：跨调用留住的那几格与"内层调用落下了没有"那个号都在这一处（host.h:124）。 |
| `SessionHost::session_` | src/control/host.h:126 | AppSession | 宿主面 | src/control/host.cpp:52（构造） | src/control/host.cpp:53,60,67、src/control/host.h:83 | 宿主按值持有一份会话（spec:19）；宿主自己的管道（常驻拍的钟、控制端口的分派、收尾）从这里取它（host.h:110-111）。 |
| `SessionHost::answers_` | src/control/host.h:127 | FileDialogAnswers | 宿主面 | 就地构造（对象自己在 file_dialogs.cpp 里读注入的 `$MMDM_FILE_DIALOG_ANSWERS`） | src/control/host.cpp:76 | "这一跑怎么问"住在宿主上（host.h:87 的注释），不是会话的一格；它是无人值守驱动者注入的那一串答案。 |
| `SessionHost::session_lender_` | src/control/host.h:128 | std::unique_ptr<HostSessionLender> | 删 | src/control/host.cpp:53 | src/control/host.cpp:54,55,64,67,93,98,103 | 出借方（借条源）：它的两个出口就是造借条与交落地点（host_session_lender.h:31,33），借条与"落地点"都随新签名消失（spec:69、spec:67 的移动式落地），它跟着死。 |
| `SessionHost::checkpoint_` | src/control/host.h:130 | CheckpointOnScopeClose | 宿主面 | src/control/host.cpp:54（构造，构造体里注册成口上的监听者） | 零（没有一处读它：它的作用是构造与析构那两下，host.cpp:18-22） | 编辑史的作者只有三个算子，其中"作用域收尾时推一次检查点"由口上的监听者做（spec:71）；监听者是宿主面的东西，不是会话的一格。 |
| `SessionHost::port_` | src/control/host.h:131 | std::unique_ptr<ControlPort> | 宿主面 | src/control/host.cpp:54,55 | src/control/host.cpp:62,94、src/cli/session_host.cpp:603、src/gui/control_port.cpp:301 | 控制端口是宿主的一台机器（control_port.h:26 自己说它不持会话）；它搬不走，也不必搬。 |
| `SessionHost::offscreen_` | src/control/host.h:132 | std::unique_ptr<OffscreenSession> | 宿主面 | src/control/host.cpp:80,88 | src/control/host.cpp:79,81,85,87 | 离屏那几张图要的设备与目标由这一台宿主持有（host.h:95-99），渲染设备在宿主面，它的实现也就在宿主面。 |
| `SessionHost::gesture_` | src/control/host.h:134 | GizmoGesture | 宿主面 | src/gui/interface_viewport_input_operators.cpp:442,510（拿引用直接改） | src/control/host.cpp:53,67、src/control/host_session_lender.h:39 | 手势现场由宿主握着、会话一个字节都不留（host.h:77 的注释、gizmo_gesture.h:46-48）；它是"跑的方式"的现场，不是值。 |
| `HostSessionLender::session_` | src/control/host_session_lender.h:36 | AppSession & | 删 | src/control/host.cpp:53、src/cli/temporary_session.cpp:51 | src/control/host_session_lender.h:33、src/control/host_session_lender.cpp:6 | 借条源上那条"够到会话"的引用：它与 session_lender_ 同生同死。 |
| `HostSessionLender::surface_` | src/control/host_session_lender.h:37 | std::string | 删 | src/control/host_session_lender.h:18、src/control/host.cpp:53、src/cli/temporary_session.cpp:51 | src/control/host_session_lender.cpp:6 | 这一次调用的前台名（`kControlPortSurface` / `script`）：它是调用的参数，不该是一条驻留的格。 |
| `HostSessionLender::gesture_` | src/control/host_session_lender.h:39 | GizmoGesture & | 删 | src/control/host.cpp:53 与 src/cli/temporary_session.cpp:51（构造时绑定） | src/control/host_session_lender.cpp:6 | 与 `SessionHost::gesture_`（host.h:134）重复的同一条引用（host_session_lender.h:38 的注释："这里只借用，不另存一份"）；留宿主那一处。 |
| `HostSessionLender::view_` | src/control/host_session_lender.h:40 | HostView * | 宿主面 | src/control/host_session_lender.h:20（attach_the_view，来自 src/control/host.cpp:93,100） | src/control/host_session_lender.h:28,29、src/control/host.cpp:98 | 这一跑挂着的窗口：宿主比窗口活得久（host.h:90 的注释），所以它是宿主的事实；借条源死了以后它搬回 SessionHost。 |
| `HostSessionLender::canvas_` | src/control/host_session_lender.h:41 | mmdm::ViewportSite | 宿主面 | src/control/host_session_lender.h:22-25（the_canvas_is，来自 src/control/host.cpp:103 与 src/cli/temporary_session.cpp:52） | src/control/host_session_lender.h:28 | 没有窗口那一跑自己的画布（1280x800，cli/session_host.h:9,10）：它是宿主这一跑的像素那一对，不是会话事实。 |
| `CheckpointOnScopeClose::lender_` | src/control/host.h:68 | mmdm::SessionLender & | 删 | src/control/host.cpp:18 | src/control/host.cpp:32 | 监听者手里那条"够到会话"的引用：它靠出借方去借一张借条、按名喊检查点那条算子；新形状里值得留下的是"收尾时推一次检查点"这件事，不是这条引用。 |
| `HostFacts::has_a_window` | src/session/app_session.h:437 | bool | 宿主面 | src/gui/session_executor.cpp:74 | src/session/app_session.cpp:447 | 这一台宿主有没有自己的一扇窗，直接决定渲染设备该是 gpu 还是 cpu（app_session.h:434-436 的注释）。 |
| `HostFacts::real_window` | src/session/app_session.h:438 | bool | 宿主面 | src/gui/session_executor.cpp:75 | src/session/app_session.cpp:445,446 | 那扇窗是不是真的画得出来（离屏平台画不出来），决定 profile 与 preview 两格（app_session.cpp:443-448）。 |
| `HostFacts::usage_text` | src/session/app_session.h:439 | std::function<std::string()> | 宿主面 | src/gui/session_executor.cpp:76 | src/session/app_session.cpp:611,621 | 帮助文本是界面层的事（app_session.cpp:622-623 说它就是 `mmdm_gui --help` 那一份）；会话只借来转手，宿主面才是它的家。 |
| `HostFacts::about_environment_lines` | src/session/app_session.h:440 | std::function<std::string()> | 宿主面 | src/gui/session_executor.cpp:77 | src/session/app_session.cpp:642,643 | 同一个理由：环境那几行只界面层说得出来（gui/session_executor.cpp:62）。 |
| `HostFacts::ask_a_path` | src/session/app_session.h:441 | AskAPerson | 宿主面 | src/gui/session_executor.cpp:78 | src/session/app_session_load.cpp:464,465 | 问人是宿主的半件事（host.h:87）；没有界面层时它缺席，会话按名拒绝（load.cpp:466-470）。 |
| `AppVerdict::generation` | src/session/app_session.h:415 | long long | 删 | src/session/the_answer.cpp:57 | src/gui/interface_input_operators.cpp:290,292,704,722、src/gui/session_executor.cpp:270,279,329,347 | 它是"这一步里有没有内层调用落在会话上"的探针（三个读者都在问这一句）：结果，不是状态。新形状里那一步的返回值就是那个答案，这个号没有存在的理由。 |
| `AppVerdict::notes` | src/session/app_session.h:416 | std::vector<std::string> | 删 | src/session/the_answer.cpp:58 | src/gui/session_executor.cpp:355 | 这一次调用里对话框那几条注记：那一步的答案带着它们（AppOutcome::notes），不该跨调用留住。 |
| `AppVerdict::product_summary` | src/session/app_session.h:417 | std::string | 删 | src/session/the_answer.cpp:59 | src/gui/session_executor.cpp:356 | 这一步产物的那一条摘要：同一次调用的结果，答案里已经有这一格（AppOutcome::product_summary）。 |
| `AppVerdict::export_progress` | src/session/app_session.h:418 | AppExportProgressReport | 删 | src/session/the_answer.cpp:60 | src/gui/session_executor.cpp:357 | 导出进度那份快照是这一步的读数（app_export.cpp:546），不是跨调用的判词。 |
| `AppVerdict::file_path` | src/session/app_session.h:419 | std::string | 删 | src/session/the_answer.cpp:61 | src/gui/session_executor.cpp:280,351 | 这一步问过的那个路径：结果。 |
| `AppVerdict::file_source` | src/session/app_session.h:420 | std::string | 删 | src/session/the_answer.cpp:62 | src/gui/session_executor.cpp:281,352 | 同上一格：那个路径是谁给的（对话框/队列/命令行），是这一步的结果。 |
| `AppVerdict::file_from_queue` | src/session/app_session.h:421 | bool | 删 | src/session/the_answer.cpp:63 | src/gui/session_executor.cpp:282,353 | 同上一格。 |
| `AppVerdict::log_line` | src/session/app_session.h:422 | std::string | 删 | src/session/the_answer.cpp:64 | src/gui/session_executor.cpp:358 | 这一步那一行日志：它属于答案（一次调用只有一处写这一行，the_answer.cpp:34-56），不属于判词。 |
| `AppVerdict::status` | src/session/app_session.h:423 | std::string | 宿主面 | src/session/the_answer.cpp:65 | src/operators/reading_operators.cpp:105、src/gui/session_executor.cpp:359 | 判词的两格之一：状态行读的就是它（reading_operators.cpp:101-117 说"the last verdict this session carries"），判词在宿主、由口写（spec:72）。 |
| `AppVerdict::message` | src/session/app_session.h:425 | std::string | 宿主面 | src/session/the_answer.cpp:66 | src/operators/reading_operators.cpp:106 | 判词的另一格：状态行那一句正文，从这一份证据里取、不从答案取（app_session.h:424 的注释）。注意它今天同时是"上一次拒绝的文本"，见 结果 3.2。 |
| `AppVerdict::view_nav` | src/session/app_session.h:427 | AppView | 删 | src/session/the_answer.cpp:69 | src/gui/session_executor.cpp:349 | 这一步是哪条手势、挪了多少：算子面只有文本与数据两半，带不走它（app_session.h:426 的注释），于是它借判词这条道走 —— 这是结果走状态的路，新形状里回到那一步的答案。 |
| `AppVerdict::help_kind` | src/session/app_session.h:429 | std::string | 删 | src/session/the_answer.cpp:67 | src/gui/session_executor.cpp:283,360 | 帮助那一条的类别：同一条理由，是那一步的答案（app_session.h:428 的注释）。 |
| `AppVerdict::help_payload` | src/session/app_session.h:430 | std::string | 删 | src/session/the_answer.cpp:68 | src/gui/session_executor.cpp:284,361 | 同上一格。 |
| `AppPictureInHand::view` | src/session/app_picture.h:42 | AppViewport | 宿主面 | src/session/app_session_view.cpp:86,89,90,93,94,96,101,107,109,112、src/session/app_session.cpp:487（换文档时清） | src/session/app_session.h:544、src/session/app_session_view.cpp:70,71,75、src/gui/the_beat.cpp:113、src/operators/the_readings.cpp:257 | 宿主手里那一张画面：装配往它里面落、常驻拍那个闸按它答（app_picture.h:38-40）。 |
| `AppPictureInHand::version` | src/session/app_picture.h:43 | AppPictureVersion | 宿主面 | src/session/app_session_view.cpp:87,113、src/session/app_session.cpp:487 | src/session/app_session_view.cpp:76 | 同一张画面的版本（与画面同生共死），是宿主答"这一拍要不要装配"的那一半。 |
| `AppPictureInHand::the_widget_has_it` | src/session/app_picture.h:44 | bool | 宿主面 | src/session/app_session_view.cpp:88 | src/session/app_session_view.cpp:80 | "交给控件了没有"是另一件事（app_picture.h:39）：为一条答案装的那一张不是控件手里那一张，这个区别只有宿主知道。 |

## 结果

结果 = 某一步的返回值，或那一步自己的观察；它们不是状态，不该进三份值，也不该以格的形式活过那一步。

3.1 装载那一刻的观察（三格，去处"删"，进 open_project 那一条答案）：`ProjectLayer::format_note_`、`reference_note_`、`frame_note_`（project_layer.h:61,62,63）。它们在 load_project 里被写（app_session_load.cpp:120,121,122），唯一读点是 open_project 拼那一条答案的三处（:503,:507,:511）。spec:72："装载那一刻的自证随它守的那份承诺一起消失"。

3.2 某一步的拒绝文本：它今天有两个家 —— `AppOutcome::message`（答案，app_session.h:330）与 `AppVerdict::message`（判词，the_answer.cpp:66，同一次收尾的两行）。spec:72 说"某一步的拒绝文本是那一步的返回值"，所以拒绝文本随答案走；判词只留"最近一句"（status + message）供状态行读。两者的边界今天没有分开，是"一处事实两处来源"的一个现成例子：同一句话既在答案里又被判词抄了一份。

3.3 自证类：`from_project`。它不是 ProjectLayer 的格，但它是这一片最典型的一格自证 —— `TimelineSession::from_project()` 读的是 `!edit_.project().format().empty()`（timeline.h:801），即"这份文档的 format 标签非空"，于是 `AppState::from_project`（app_state.h:58）与机读状态那一格（session_state.h:169、session_state.cpp:276）都在回答"这份文档是不是从工程文件里开出来的"。这是装载那一刻的观察被当成状态挂在读数上的样子，去处是删。

3.4 判词里那十一格是"结果的搬运"：`generation`、`notes`、`product_summary`、`export_progress`、`file_path`、`file_source`、`file_from_queue`、`log_line`、`view_nav`、`help_kind`、`help_payload`。它们存在的原因写在读者自己嘴里：`src/gui/session_executor.cpp:348` —— "算子回不了这一步的读数（答案只有文本与数据两半），所以它跟着世代号走这条既有的取法"。新形状里答案是那一步的返回值（spec:69 "答案带它写的那几格"），这十一格回答案，判词只剩两格。

3.5 不是"结果"但容易被误当结果的一格：`AppSession::export_hold_taken_`。它不描述会话，也不描述某一步的答案，它是判据那一侧伸进产品的一只手（`$MMDM_EXPORT_HOLD`，the_readings.cpp:27-63）。spec:78 判据面整批删，它跟着删。

## 重复

4.0 宿主面的唯一持有者（这一节的总账）：派生存储 `SessionHost::derived_`（host.h:121）、手里那张画面 `SessionHost::the_picture_`（host.h:123）、上一句判词 `SessionHost::verdict_`（host.h:125）。会话上那三条同名引用（app_session.h:738,740,742）是借，去处都是删。

4.1 会话代号有两份计数（重复的格：`ProjectLayer::session_generation_` 与 `TimelineSession::session_sequence_`）。第二个还有两个名字：timeline.h:548 与 :549 —— 同一个 `session_sequence_` 一格两读，其中一个就叫 `session_generation()`。读数（grep，范围 src/）：

```
src/session/timeline.h:549:    long long session_generation() const { return session_sequence_; }
src/session/timeline.h:548:    long long session_sequence() const { return session_sequence_; }
src/session/app_session.h:564:    long long session_generation() const { return the_project_->session_generation(); }
src/session/project_layer.h:50:    long long session_generation() const { return session_generation_; }
src/session/gizmo_session.cpp:253:    if (gesture.session_generation == timeline().session_generation())
src/session/gizmo_session.cpp:258:    gesture.session_generation = timeline().session_generation();
src/session/readings.cpp:41:    stamp.session_generation = session.session_generation();
src/session/readings.cpp:45:    stamp.session_sequence = live.session_sequence();
src/operators/reading_operators.cpp:26:    reading.generation = session.session_generation();
```

两个发号处各有一个从不复用的静态计数器：project_layer.cpp:12-15 与 timeline.cpp:173-176，两边都写着"永不复用"。留哪一处：留 `ProjectLayer::session_generation_` 这一个作为会话代号（它今天才是控件读者真正拿到的那一个：app_session.h:564 → operators/reading_operators.cpp:26；spec:20 也把会话代号归宿主面）。`TimelineSession::session_sequence_` 降回"这份值自己的序号"，不许再被叫 `session_generation`；它今天那三个读者（row_model 的键 readings.cpp:28,32、手势新鲜度 gizmo_session.cpp:253,258、帧记名的 sequence timeline_digest.cpp:624 与 timeline_frame_cache.cpp:21）改读三份值自己的身份。这一条要时间线那一侧的人点头。

4.2 手里那张画面有两个持有者（重复的格：`AppSession::the_picture_` 与 `SessionHost::the_picture_`）。留宿主那一处（host.h:123），会话那一条引用删。产品里画面的持有者是 `src/control/host.h:123` 与 `src/cli/temporary_session.cpp:45`（两个宿主各一份，不是两份事实）。

4.3 上一句判词有两个持有者（重复的格：`AppSession::the_verdict_` 与 `SessionHost::verdict_`）。留宿主那一处（host.h:125）；写它的只有一处：`src/session/the_answer.cpp:57-69`（十三格一次写完，全仓没有第二个写点）。

4.4 派生存储有两个持有者 —— 这是"宿主唯一持有"今天唯一的破口：

```
$ grep -rn "DerivedStore" src --include=*.h --include=*.cpp
src/control/host.h:121:    mmdm::session::DerivedStore derived_;
src/cli/temporary_session.cpp:43:    session::DerivedStore derived;
src/session/app_session.h:738:    const DerivedStore &derived_;
src/session/timeline.h:908:    const DerivedStore &derived_;
src/session/derived_store.h:81:struct DerivedStore {
src/session/app_session.h:452, src/session/timeline.h:508（只出现在形参表里）
```

两处是持有者（host.h:121 与 temporary_session.cpp:43），两处是 const 引用（app_session.h:738、timeline.h:908）。第二个持有者不是"第二份事实"，而是第二个宿主：`mmdm python <script>` 那一条不起 SessionHost，自己造一份存储、一份画面、一份判词（temporary_session.cpp:43-52）。这一条要用户拍板：临时会话算不算一台宿主（见 存疑 6.7）。

4.5 播放这一格有两个写者（重复的格：`ProjectLayer::playing_` 与 `TimeView::playing_` 控件自己那一份）：

```
src/session/project_layer.h:55:    void note_the_playback(bool playing) { playing_ = playing; }   ← 会话这一份的写点
src/gui/time_view.cpp:560:    playing_ = playing;                                          ← 控件那一份的写点
src/gui/time_view.h:364:    bool playing_ = false;
```

留会话那一处（去处是"视图"，见主表），控件那一份降为读者：它今天已经在读会话（gui/time_view.cpp:850 报出去的 report_.playing 取自自己那份，正是两处来源的样子）。

4.6 档位那一格有两处（重复的格：`AppSession::profile_choice_` 与 `TimelineSession` 里那份运行记录）。后者的一个读法被写进了工程文件：project_file.cpp:149 写 `doc.session.profile`、project_file.cpp:452 读它，而写进去的值取自 `meta_.profile_request`（timeline_edit.cpp:441）。这一条不是"留哪一处"能了的，见 存疑 6.1。

4.7 为够到会话而缝的三处线（点名）：

- 项目层承载结构里的会话引用：`ProjectLayer::Hosting::the_operator_session`（src/session/project_layer.h:23）。造它的是 `AppSession::the_layer_hosting()`（src/session/app_session.cpp:479），用它的是一处：`gizmo_.set_the_operator_session(hosting.the_operator_session)`（src/session/project_layer.cpp:27）。用途：手柄机器写控制器值时借这份会话去开算子调用（src/operators/gizmo_actions.cpp:383,400,457,538,648,711）。
- 手柄机器的会话指针：`GizmoSession::the_operator_session_`（src/session/gizmo_session.h:445，写它的 setter 在 :228，读它的 getter 在 :229，全仓读者就是上面那七处 gizmo_actions）。用途同上：一台"落在会话上的操作的实现"为了开另一条算子调用，手里攥着会话的地址。
- 播放回调：`GizmoSession::playback_runs_`（src/session/gizmo_session.h:448），由 `set_the_playback_runs`（:288）挂在 `src/session/project_layer.cpp:25` 的 `[this] { return playing_; }` 上，唯一的读点是 `src/session/gizmo_session_ops.cpp:151`（`if (!playback_runs_ || !playback_runs_())`）。用途：手柄机器要知道"此刻在不在播"来决定要不要拒绝一条手势 —— 这件事在新形状里由视图那一格直接回答（玩法：视图是 const 值，机器拿得到它），回调与它包住的那个 `this` 一起死。

另外提一句区别：借条那条链（AppSession::borrow_ → SessionBorrow::session_ → HostSessionLender::session_）也是"够到会话"的线，但它是这一版被认可的调用路（spec 的新签名要替掉它），spec 数的三处缝不含它。

## 死格

结论：本片 66 格里没有死格 —— 每一格都至少有一处写点。判据是"这个名字在整个 src/ 下至少出现两次（声明 + 写点）"，命令与读数：

```bash
$ for n in host_ derived_ the_picture_ the_verdict_ borrow_ the_project_ profile_choice_ physics_profile_ \
    render_device_ the_device_was_asked_ export_mutex_ export_last_ export_jobs_ export_hold_taken_ \
    timeline_ gizmo_ project_path_ format_note_ reference_note_ frame_note_ save_point_ session_generation_ \
    playing_ the_operator_session operator_name_ digests_ ticket_ surface_ answers_ session_lender_ checkpoint_ \
    port_ offscreen_ gesture_ view_ canvas_ lender_ real_window has_a_window usage_text about_environment_lines \
    ask_a_path product_summary view_nav help_kind help_payload file_from_queue the_widget_has_it ; do
      c=$(grep -rnw --include=*.h --include=*.cpp -- "$n" src | wc -l); printf '%4d %s\n' "$c" "$n"
  done | sort -n
   2 answers_
   2 checkpoint_
   3 export_hold_taken_
   3 format_note_
   3 frame_note_
   3 has_a_window
   3 lender_
   3 project_path_
   3 reference_note_
   3 save_point_
   3 the_widget_has_it
   4 ask_a_path
   ...（其余各格 4 到 147 命中）
```

最小那两格说明一下，免得被读成死格：`answers_` 的两次是声明（host.h:127）与读点（host.cpp:76），它的内容是对象自己在构造时从 `$MMDM_FILE_DIALOG_ANSWERS` 读进来的；`checkpoint_` 的两次是声明（host.h:130）与构造（host.cpp:54），它没有读者 —— 它的作用是构造体里注册成口上的监听者（host.cpp:18-22）。这两格都不是死格，但 `checkpoint_` 是"写点有、读者零"的那一个，所以我在主表里把它的读者写成"零"并说明理由。

三种"近似死格"的如实交代：`export_hold_taken_` 的唯一读者是判据那一侧（the_readings.cpp:249）；`format_note_`、`reference_note_`、`frame_note_` 的唯一读者是一条答案的拼装（load.cpp:503,507,511）；`the_device_was_asked_` 的唯一读者是它自己守的那一问（app_session.cpp:463）。三者去处已分别写成删、删、宿主面。

## 存疑

6.1 `AppSession::profile_choice_`（以及时间线那一侧的档位格）到底是宿主事实还是编辑事实 —— 这是这一片最贵的一处拿不准。两句话今天同时为真：(a) 代码说 "The profile is machine state"（app_session_readings.cpp:215），换档不是一笔编辑、不进撤销栈、不改脏；(b) 工程文件的 session 块里有 profile（project_file.cpp:149 写、:452 读），写进去的值来自运行记录（timeline_edit.cpp:441），于是换一次档再存盘，字节就变了 —— 而"同一份内容同一份字节"要求字节是编辑数据的函数。两者不可能同时成立。需要用户拍板：要么档位是编辑数据（进编辑数据的身份、进撤销、进文件），要么它完全离开文件（只剩宿主面这一格）。拍板之前我按 spec:20 把它写成宿主面，但那只是 spec 的说法，不是这条矛盾的解。

6.2 `ProjectLayer::project_path_` 我写的是宿主面，理由是它不进字节产物、且与存盘点同一处写。另一个说得通的去处是视图（"这一份文档在盘上的哪个位置"像看的方式）。它不该是编辑数据（同一份内容存两个路径会变成两份内容，当场破"同一份内容同一份字节"）。需要用户点头。

6.3 `ProjectLayer::playing_` 我写的是视图，理由写在主表里（play_pause 是算子、算子只收三份 const 值、答案只有"写视图"容得下它）。另一个说得通的去处是宿主面的"跑的方式"：如果"在不在播"算这一跑怎么跑，它就该跟 profile / preview / render device 住在一起 —— 但那样 play_pause 就得交给宿主去写，算子的写面里就没有它了。需要用户点头："播放算不算看的方式"。

6.4 `AppSession::host_` 我写的是宿主面（把它从会话搬回宿主）。如果下一步干脆让宿主自己去做那三件事（帮助文本、环境那几行、问人），而不是借会话转手，那这五格就变成"删 + 宿主自己调"，`HostFacts` 这个类型也会消失。这一条取决于用户要不要保留"会话替界面层问人"这条路。

6.5 判词只剩两格（status + message）是不是太小。`log_line` 那一格我写的是删（它属于答案），但状态行今天也读它（gui/session_executor.cpp:358）。要用户定：判词是"最近一条答案的那两句"，还是"最近一条答案的整条记录"。

6.6 `export_hold_taken_` 我写的是删，删它要连 `$MMDM_EXPORT_HOLD` 那套模拟一起删（the_readings.cpp:27-63）。我在 src/ 里找不到这套模拟的第二处用处，也没有去 tests/ 里找它的读者（本仓约定实现前不读 tests/），所以"它还有没有人用"我不宣称。要用户确认那一趟判据还在不在。

6.7 临时会话（`src/cli/temporary_session.cpp:43-52`）算不算一台宿主。它自己造存储、画面、判词、借条源、检查点监听者，一样不少，只是没有窗口、不起 SessionHost。如果算，那"派生存储由宿主唯一持有"这句话今天有两条落点，主表里那三格宿主面的"唯一持有者"就要改写成"一台宿主一份"。如果不算（它只是"一个没有宿主的进程自己的会话"），那它今天就是在复制宿主面。需要用户拍板。

6.8 `SessionHost::session_lender_` 我写的是删，但它同时是"界面层与命令行不拿到会话"这条承诺的实现（host.h:101-105）。删它要先在新层里立起等价的那一条（宿主把三份 const 值 + 存储递进去）。这不是拿不准，而是顺序：先立新路，再删旧线，不要中途留兼容口。
