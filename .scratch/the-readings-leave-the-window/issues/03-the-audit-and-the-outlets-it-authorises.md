# 03: 审计：还剩哪些判据借了界面层的车，以及它授权的小出口

**What to build:** 逐模块核一遍「这条判据要的那几格，今天有没有算子层的出口」，产出一张处置表：

- 有出口 ⇒ 登记成搬迁（由 04–06 各族执行，本票只登记）。
- 没有出口、而**来源在会话层** ⇒ 本票补一条**出口**，并把读它的那条判据搬过去；一处一行点名。
- 没有出口、来源在界面层 ⇒ 留窗口，写非空理由。

**若补出口要改一条既有答案的形状**（给状态读数加格、给信封加块、加按需块）⇒ **不在本票做**：写进理由表、点名缺哪一格，另开一票。

已知两处：**世界推进**（免费 —— 出口今天就有，登记成搬迁即可）、**节拍日程**（要补出口，只收会话层那三样事实：名义周期、它的毫秒文本、due 序列；入口那侧写死的两个展示格不进去）。出口形状按读数大小分：**小读数进答案、不进文件**。

**Blocked by:** None (can start immediately)

**Status:** landed（待 lead 复核）

- [x] 处置表逐模块一行：搬 / 留（理由非空）/ 缺哪一格。 → 见「处置表（73 行）」。
- [x] 节拍日程那条小读数落地（内部算子、纯算式、不需要会话），读它的那几条判据改过去、**期望值不动**。 → 见「本票补的那条出口」。
- [x] 本票不碰任何既有答案的形状；撞上的都登记成「另开一票」并点名。 → 实测**没有一行**要改既有答案的形状（0 条「缺哪一格」）；测试侧被牵动的两处账本在「撞上的 / 越界处」点名。
- [x] 留窗口的那些理由写进理由表（本票只增不改类词；类词在收尾票里瘦身）。 → **理由表这一票一个字没动**（73 行 / 73 条预算逐键对上；类词与归属留给 04–06 与 09，本票「不要做的事」明写只增不改）。下面第三栏就是那 65 行留下的理由正文，09 照它逐行重写。
- [x] 快档 + 自检档绿（**全量档整跑不在本票**：3541175c 的裁定是 feature 结尾由 lead 跑一次；本票没有动只收在全量档的模块）。

## 处置表（73 行，一行一个模块）

**口径**（spec 那一行，原样执行）：「能不能搬」由**被判的事实住在哪一层**判；「省了多少」由被计数的进程数判。两者分开记账，谁也不顶替谁。名单的机器可读来源是 `tests/run_all_collect.py` 的 `WINDOW_HOST_REASONS`（今天 73 行），与 `WINDOW_COLD_START_BUDGETS` 逐键对上（73 / 73，实测）。

**证据怎么读**：第三栏写的是**实测** —— 把该模块起的每一次窗口都按入口点名（`timeline_dump` / `gizmo_dump` / `viewport_dump` / `timeline_probe` / `gizmo_probe` / `window_probe` / `python --script` / `--smoke-test` / `--screenshot` …）；只有 mmdm.exe 的那种起法算「不起窗口」（它不链 Qt，不占冷启账）。

**计数**（73 个模块行 + 1 条读数行）：搬 **8**、**留 65**、缺哪一格 **0**；另有 **1 条读数级的处置**——「本票补出口并搬」（节拍日程那三样事实，落在 `test_15_timeline` 里，所以那一行的模块处置仍是「留」）。

### 一、搬（8 条 —— 只登记，04–06 执行）

| 模块 | 它今天读的那几格 | 由哪一票执行 / 换成什么启动器 |
| --- | --- | --- |
| `test_17_undo` | 只起 `timeline_dump` 与 `gizmo_dump`：撤销 / 重做的读数就是那两份 JSON 里的帧字节与摘要 | **04**（timeline_dump 半）+ **05**（gizmo_dump 半）；启动器换成 `mmdm timeline_dump …` / `mmdm gizmo_dump …`（名字与参数逐字沿用） |
| `test_19_ik_grab_key_space` | 只起 `gizmo_dump`（3 串 op：keypose / drag-probe / drag） | **05**；`mmdm gizmo_dump …` |
| `test_20_project_file` | 只起 `timeline_dump`（工程读写 + 9 条 flag 冲突臂），其余是 mmdm.exe | **04**；`mmdm timeline_dump …`。**理由表那句「窗口的工程面（状态栏 / 对话框 / 菜单）」实测已不在这个模块里** —— 它一次窗口都没为那些面起过 |
| `test_29_silent_flags` | 23 次 mmdm.exe；唯一一次窗口是矩阵那一格 `mmdm_gui timeline_dump` | **04**；`mmdm timeline_dump …`。搬完这一行的预算该归零 ⇒ 它该离开窗口清单（**归属由 04 改**，本票只登记） |
| `test_38_append_translation_key_space` | 全部 6 次 `gizmo_dump` | **05**；`mmdm gizmo_dump …` |
| `test_40_ik_grab_gui` | 全部 `gizmo_dump`（22 处 op 串） | **05**；`mmdm gizmo_dump …` |
| `test_77_rewind_and_the_layer` | 三次 `timeline_dump`（backwards / forward / profile=none）；其余是只读源码的文本判据（不起进程） | **04**；`mmdm timeline_dump …` |
| `test_77_step_inputs_one_source` | 唯一一次窗口是 `timeline_dump` 的 substeps 那一格；其余五格是 mmdm.exe 的入口 | **04**；`mmdm timeline_dump …` |

> 八条的共同形状：它们要的每一格都已经在会话层算出来、今天只由**界面层那个入口**印出来；04–06 把入口变成算子之后它们只换启动器（**期望值一个字节不动**）。

### 二、本票补出口并搬（1 条）

| 模块 / 读数 | 为什么是「来源在会话层、今天没出口」 | 本票做了什么 |
| --- | --- | --- |
| `test_15_timeline` / `test_probe_without_session_still_has_the_widget` 里那两行 `[BEAT]` | 那三样事实的唯一出处是 `src/session/timeline.h` 的 `kBeatPeriodNs`、`src/session/timeline.cpp` 的 `nominal_beat_period_ms_text()` 与 `beat_due_ns(anchor, ordinal)` —— 全是会话层、不链 Qt 的纯算式；而今天只有 `mmdm_gui timeline_probe` 印得出它们，判它们于是得起一个窗口进程 | 新增**内部算子** `beat_schedule`（纯算式、不需要会话、不写文件），判据改读它；**期望值与判定函数一个字没动**（见下一节）。窗口探针那两行 `[BEAT]` **留着**（人读读数，没有判据读它了；也没有为它写判据） |

### 三、留（65 条 —— 理由非空，逐条点名判的是什么）

| 模块 | 它今天读的那几格（实测的入口） | 留下的理由（点名） / 其中可随哪一票搬的那半 |
| --- | --- | --- |
| `test_13_gui_shell` | 被测对象就是窗口那个程序：`--smoke-test` 的平台名与键控件表、`--version`、`--screenshot`、`python --script`、`--self-test` | 判的是**窗口那个程序自己**（这些入口在一个没有 Qt 的程序里根本不存在） |
| `test_14_viewport` | `viewport_render` 真的画一帧并写 PNG、`rhi_probe` 判这个平台的后端、`--screenshot`、`--smoke-test`，另有 6 处 `viewport_dump` | 判的是**像素**与**这台机器的 RHI**；`viewport_dump` 那半随 **06** |
| `test_15_timeline` | 探针的**活面板行**（面板行 / `has_session` / 播放与末帧）与 `timeline_window` 写的 PNG | 判的是**活控件**与**像素**；`timeline_dump` 那半随 **04**；节拍那三条已由本票的算子出口接管 |
| `test_16_selection` | `gizmo_probe` 的活控件臂 + `--smoke-test`，另有 9 处 `gizmo_dump` 与一次 `viewport_dump` | 判的是**活控件**（探针那一臂）与窗口本身（smoke）；`gizmo_dump` 半随 **05**、`viewport_dump` 半随 **06** |
| `test_18_keyframing_loop` | `gizmo_window` 真的画一个视口并写 PNG（4 臂 + 3 张 PNG）、`--smoke-test`，另有 `gizmo_dump` / `gizmo_probe` | 判的是**像素**（真窗口那一臂）；dump 半随 **05** |
| `test_28_gui_screenshot` | 三份截图产物（尺寸 / 字体目录 / 写出的 PNG）+ 几何与像素那一跑 + 无头平台的具名拒绝 | 判的是**像素与窗口本身**（一台没有窗口的宿主没有画可写） |
| `test_33_write_back` | 一条臂判 `gizmo_probe` 这条**探针入口**拒绝数据路径的 op（rc=2 且点名 gizmo_dump），另有 18 处 `gizmo_dump` | 判的是**界面层那条探针入口自己的契约**；`gizmo_dump` 那 18 处随 **05** |
| `test_34_session_camera` | 一条 `--smoke-test` 臂读 15 个键控件与四个菜单，其余是 `timeline_dump` / `gizmo_dump` / `viewport_dump` | 判的是**活控件与菜单**（smoke 那一臂）；相机那几格随 **04** / **05** / **06** |
| `test_36_session_honesty` | 两条臂读 `timeline_probe` 的**面板行**（播放 / 活末帧 / `load_end`：那是控件自己的回放），其余是 `timeline_dump` / `gizmo_dump` | 判的是**活控件**（面板的回放行为）；dump 半随 **04** / **05** |
| `test_59_window_wiring` | 判的就是会话与它那些控件之间的**接线**：每次 op 前后的活控件行、按 objectName 找控件、无会话窗口的拒绝臂（12 次 `window_probe`） | 判的是**被测对象本身就是那条接线**（活控件） |
| `test_60_file_actions` | 菜单行与对话框（`[DIALOG]` 行按 op 下标读）+ 一次 `--smoke-test` | 判的是**菜单与模态对话框** |
| `test_61_outliner_and_properties` | 大纲 / 属性面板的活行（panel 84 处）+ 截图 | 判的是**活控件与像素** |
| `test_62_viewport_timeline_binding` | 游标 → 时间轴行 → 视口重画这条**控件级**事实 + 截图（另有 `viewport_dump` / `window_probe`） | 判的是**活控件与像素**；`viewport_dump` 半随 **06** |
| `test_63_export_baked_vmd` | 菜单行与探针，逐帧一个窗口 | 判的是**菜单**（逐帧-ness 就是判据） |
| `test_64_window_input_parity` | 活窗口对鼠标 / 键盘的反应（逐族）+ PNG | 判的是**活控件对输入的像素与行为** |
| `test_65_physics_in_the_window` | 窗口自己那些行与探针（每次 op 之后活窗口显示什么） | 判的是**活控件** |
| `test_66_viewport_navigation` | 活视口里的输入 + 截图 | 判的是**活控件与像素** |
| `test_67_help_is_visible` | 窗口程序的帮助文本与菜单行（`--help` / `--version` / 状态栏） | 判的是**窗口那个程序自己**（用户看得见、摸得到的那些行） |
| `test_68_export_progress` | 窗口自己的进度行，逐点采样 | 判的是**活控件**（进度行） |
| `test_69_strings_point_at_real_things` | `[packaged-artifact]`：包里那份文本命名的东西与窗口菜单 | 判的是**包里的产物**（这一版的证据是打包那一跑，不是一次会话） |
| `test_70_atomic_bake_products` | 窗口的入口与状态行 + 中途失败那条真窗口路径 | 判的是**活控件与窗口** |
| `test_82_i18n_catalog` | 语言目录按**窗口那个程序**渲染出来的样子：每个语言一个窗口 + 菜单行 + `window_probe` | 判的是**窗口的菜单与活控件** |
| `test_87_gui_entries` | 每一臂都是**窗口程序自己的**一次运行（18 个入口的每个参数与拒绝） | 判的是**被测对象就是窗口那个程序**（per-entry-ness 就是判据；票 07 换写法只降 O(n)） |
| `test_88_viewport_entries` | `viewport_render` 的像素 + `rhi_probe` 的后端 + 四条 `--help` 渲染，另有 `viewport_dump` | 判的是**像素、这台机器的 RHI 与那几条入口自己的帮助**；`viewport_dump` 半随 **06** |
| `test_89_session_source_group` | 那个会话来源参数组在 9 个**窗口入口**上的参数表与 `--help` 渲染 | 判的是**窗口那几条入口的声明面**；三条 dump 入口的那几行随 **04–06** 换算子面，其余入口留在界面层 |
| `test_90_help_matches_the_binary` | 帮助里起行的每个长名都真的跑那个**窗口二进制**一次 | 判的是**被测对象就是窗口那个程序**（per-name-ness 就是判据，票 07 换写法） |
| `test_91_console_and_executor` | 窗口里的控制台前端（文本是那个窗口捕获的）+ 执行器族的探针行 + 脚本入口 | 判的是**活控件与那个程序自己的控制台** |
| `test_92_control_port` | 端口号读自**状态栏那一格**；普通答案的字段集在按需的 `widgets` / `window` 两块上判 | 判的是**活控件**（状态栏与按需块：没有窗口的宿主两块都没有） |
| `test_92_kill_and_the_control_class` | `window` 块自己的 send-fault 计数 + 窗口线程被卡死时的 kill + 需要那条启动开关的那一臂 | 判的是**窗口自己的计数器与那个卡死的线程** |
| `test_92_limits_and_preferences` | 窗口程序自己的命令行偏好开关与它自己的报告行 + `window` 块的大响应计数 | 判的是**窗口那个程序的命令行与它那块读数** |
| `test_92_what_the_port_runs` | invoke-edit 那几臂读按需的 `widgets` 块（活控件读数） | 判的是**活控件**（没有窗口的宿主没有 `widgets` 块） |
| `test_92_window_follows_the_port` | 整族就是**窗口跟着端口**：每次请求前后读活控件 + 一个模态框 | 判的是**活控件与模态框** |
| `test_98_mcp_can_act` | `real-display` 那一臂证明截图真的把那个窗口写成 PNG、且像素跟着走 | 判的是**像素**（没有窗口的宿主没有画可写）；其余 run_script 臂本来就不起窗口 |
| `test_99_mcp_kill` | `op=window` 那两处（`event_polls` / `statusbar_port` 只在按需 `window` 块里回来）+ 线程真卡死时的 kill | 判的是**窗口自己的计数器与那个线程** |
| `test_102_command_phases` | `[judged-shape]`：一条命令 = 一次脚本请求那个括号 + 同一会话上读 `widgets` 块 | 判的是**答案形状本身** + **活控件**（两条理由都不在宿主那一维上） |
| `test_103_world_start_points` | 11 条 `timeline_dump` 臂 + **三条脚本入口的编辑臂**（各是对方的对照） | 判的是**界面层的进程入口**（脚本入口）；`timeline_dump` 那几臂随 **04** |
| `test_105_evidence_leaves_the_ordinary_answer` | `[judged-shape]`：普通答案的顶层键集 | 判的是**答案形状本身**（不是宿主问题） |
| `test_106_the_appearance_leaves_the_ordinary_answer` | 一次 `run_script` 的整串请求（读 `widgets` 块）+ 一次 headless python 入口的进程内计时 | 判的是**活控件** + **界面层进程入口** |
| `test_107_nothing_replays_unless_someone_names_it` | 一条 `window_probe` 臂（frame:5 + 两次 select，逐 op 对账帧、世界的 sha256 与要上传的字节） | 判的是**界面层的进程入口**（探针） |
| `test_110_first_press_shows_the_session` | `real-display` 端口上四次快门 + 它写出的 PNG | 判的是**活控件与像素**（无头平台按名拒绝，没有画可比） |
| `test_111_one_world_machinery_two_policies` | 8 条 `timeline_dump` 臂 + **4 条脚本入口臂**（每条注入每进程读一次） | 判的是**界面层的进程入口**（脚本入口）；dump 那 8 臂随 **04** |
| `test_112_the_mode_is_a_session_cell` | `real-display` 端口 + `window_probe` 点菜单动作并读状态栏 + 两条脚本入口 | 判的是**活控件与菜单** + **界面层进程入口** |
| `test_113_the_viewport_entries_take_the_preview` | 两次 `gizmo_dump` + 一次被拒的 `--preview` + **四次 `--help` 渲染**（读每个入口真印出来的参数表） | 判的是**那几条入口自己的帮助**；`gizmo_dump` 臂随 **05** |
| `test_114_the_world_keeps_running` | `real-display` 端口（隐藏窗口注入 + 常驻那一拍）+ 一次 `window_probe` 的 play op | 判的是**活控件与真显示** |
| `test_115_menu_face` | 一次 `window_probe` 点菜单项（那一面只有探针读得到） | 判的是**菜单**（活控件） |
| `test_115_seed_transient` | 两条 `timeline_dump` 臂 + **两条点名一帧的脚本入口臂** | 判的是**界面层的进程入口**；dump 臂随 **04** |
| `test_115_start_frame_hint` | 三条**脚本入口**（三种开场声明 = 三个会话） | 判的是**界面层的进程入口** |
| `test_115_switching_and_resetting` | 一个无头端口承担整族 + `the_from_the_start_arm()` 那条**脚本入口**臂（那一臂的打印格与骨 dump 是参照） | 判的是**界面层的进程入口** |
| `test_116_edits_read_the_pose_before_physics` | 三条 `gizmo_dump` 臂 + 两条 grab 臂 + **两条 panel 编辑的脚本入口臂** | 判的是**界面层的进程入口**；gizmo 臂随 **05** |
| `test_117_the_real_time_criteria_and_their_anchors` | `real-display` 端口（实时预览自己的拍）+ 两条脚本入口臂，读数含 `widgets` 块 | 判的是**活控件与真显示** + **界面层进程入口** |
| `test_119_nothing_replays_unless_named_in_real_time` | `[judged-shape]`：每个命令 = 一次请求，相位括号就套在那一次请求上 | 判的是**答案形状本身** |
| `test_121_the_digest_operator` | 无头端口 + 一次 `timeline_dump`（那一帧摘要只有它印）+ 一次 `window_probe`（把同一个探针喂给控制台前端） | 判的是**界面层的进程入口**（探针）；`timeline_dump` 那半随 **04** |
| `test_122_the_beat_clock_keeps_its_schedule` | `real-display` 端口：窗口线程被一条 `run_script` 占住（3 s / 6 s 两档），读 `widgets` 块里钟自己那两个数（`beat_count` / `schedule_lag_ms` 是控件自己的历史） | 判的是**活控件与真显示**；名义周期那一格本票已有算子出口，但这条判据判的是「被占住的钟回来时不补上丢掉的时间」—— 那是那一台钟自己的历史 |
| `test_124_session_actions_are_operators` | 一条**脚本入口**（mmdm 模块从那条会话绑定里造出交互上下文）+ 一个无头端口按名拒绝两条窗口动作 | 判的是**界面层的进程入口** |
| `test_126_the_account_and_the_front_end_record` | 一次 `window_probe` 读活的状态栏格 + 一次 `run_script` | 判的是**活控件**（状态栏那一格） |
| `test_127_the_answer_says_it_refused` | 一个无头端口 + 两条 `$MMDM_OPERATOR_ANSWER_REFUSAL` 进程（每进程读一次）+ 一条脚本入口的进程码 | 判的是**界面层的进程入口**（环境只读一次、进程码只有那一个进程给得出） |
| `test_128_two_python_exports` | 五次 `mmdm_gui.exe` 的 python 出口（机器可读出口 / 脚本入口 / 空工作目录 / 平台名起不来 / 真建窗口那一臂） | 判的是**被测对象就是窗口那个程序的 python 出口** |
| `test_129_one_name_two_paths` | 两条脚本入口 + 一次 `window_probe`（控制台前端的 invoke）+ 一个无头端口 | 判的是**界面层的进程入口** |
| `test_130_quit_with_save_prompt` | 模态的退出询问 + 菜单行触发内置脚本（九次启动各读一步历史） | 判的是**模态对话框与菜单** |
| `test_131_the_old_face_is_deleted` | 一条脚本入口跑探针（声明表的拒绝）+ 一次 `window_probe` 把同一个探针喂给控制台前端 + 一个无头端口 | 判的是**界面层的进程入口** |
| `test_132_typed_operator_parameters` | 一个无头端口 + 一条**脚本入口**（拒绝以进程码逃出来） | 判的是**界面层的进程入口**（那个进程码） |
| `test_134_the_port_declares_what_this_host_serves` | 窗口程序的机器可读出口（界面层那一半只有那里读得到）+ 一个 offscreen 窗口的三种按需请求 | 判的是**窗口那一侧的声明面**（缺的那一半要从**有**那一层的宿主读） |
| `test_135_the_windowless_host_edits` | 一台后台宿主（mmdm.exe）+ 一个 offscreen 窗口：判的是**同一句拒绝逐字相同** | 判的是**有窗口那一侧的对照臂**（两台宿主各一句，少一台就没有比较） |
| `test_138_run_script_really_runs_on_a_windowless_host` | 一台后台宿主 + 一个 offscreen 窗口：判的是同一个脚本在两台宿主上同一结论 | 判的是**两台宿主的对照**（其中一台有界面层） |
| `test_77_world_advance` | 「关于」框那条结论文本（活窗口的 QAction 触发）+ 探针逐 op 的 `[PHYSICS]` 行；判的是**只读的状态查询没推进世界** | 判的是**活控件与那个程序的「关于」文本**。票面原本把它记为「免费搬」：`physics_advanced` 那一格 **04** 确实有 —— 但那一格答的是「这一帧推进过没有」，而这条判据判的是「查询路径没动世界，且「关于」说的是同一件事」，那两半只有那一跑给得出 ⇒ **实测不是免费搬**（见「撞上的 / 越界处」） |
### 四、缺哪一格（0 条）

**0 条** —— 逐行核完，今天**没有**一条判据需要的读数要先给某份既有答案加格 / 加块才搬得动（所以本票不另开票）。这一格为什么空得起：

- 会话侧那 25 格（`src/operators/session_state.h` 的 `SessionStateCells`）连同点名才给的三族读数已经覆盖了所有「状态读数」类需求；
- 相位账（`op=phases`）、按需的 `widgets` / `window` 两块、`content_digest` / `appearance` / `evidence` 三条点名读数都已在；
- 剩下没出口的那一样（节拍的三条事实）**不是**既有答案缺格，而是一条**新答案** —— 加一条新算子不改任何既有答案的形状（spec 那一行正是这么分的）。
### 五、撞上的 / 越界处（点名）

1. **世界推进不是「免费搬」**（票面「已知两处」里那一处）：`tests/test_77_world_advance.py` 的窗口冷启（2 次，两档 profile 各一次）来自 `TheStateQueryIsReadOnlyTest` —— 它读 `window_probe` 逐 op 的 `[PHYSICS]` 行**加上「关于」框自己那句结论文本**（`trigger:mmdm_action_help_about`）。`physics_advanced` 那一格 04 确实有，但「查询路径没推进世界 + 「关于」说的是同一件事」是那一跑自己的历史 ⇒ 这一行本票登记成**留**。
2. **`test_29_silent_flags` 的类词与事实不符**：类词是 `[window-run]`，实测 23 次 mmdm.exe + 1 次 `timeline_dump`（矩阵那一格）—— 本票只登记「搬 / 04」，类词归 09，本票不动。
3. **`test_20_project_file` 的理由有一句已经假了**：它说读数来自「窗口的工程面（状态栏 / 对话框 / 菜单）」，实测这个模块只起 `timeline_dump`（其余是 mmdm.exe）。09 重写理由时按这条改。
4. **一条内部算子逼出两处测试侧账本**（不是新判据，是既有判据的名单跟着事实走）：

   - `tests/test_27_invalid_params_exit_code.py`：`OPERATOR_NAMES` +1（44 → 45），且「内部入口照样可被调用」那条从「一份 ik_takeover_probe 的实参」改成**逐入口一份实参**（`internal_invocation()`，漏登记一个内部入口 = KeyError）。参数不是同一个形状，只能逐入口点名。
   - `tests/test_32_invoke_identity.cpp`：`want_internal` +1。这一条逼出一处**构建图**改动：那份器械链的是 `mmdm_operators mmdm_eval`，而新算子住在 `mmdm_session`（库图要求：调会话层符号的工厂必须住会话侧）⇒ 它看不见新算子就成了「另一份注册表」，`test_84` 的可见性两向对账立刻红。所以 `src/operators/CMakeLists.txt` 把 `mmdm_session` 加进那条链接行，`tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 相应把 `motion_edit_invoke_identity_test.exe` 记进 `session` 与 `report` 两格（构建图说了算，不是期望值）。

5. **没有动的**：`WINDOW_HOST_REASONS` / `WINDOW_COLD_START_BUDGETS` / `WINDOW_HOST_CLASSES` 一个字没动；三条 dump 入口的实现、声明与行为没动；没有新 ADR、没有新术语、`CONTEXT.md` 没动。
## 本票补的那条出口：`beat_schedule`

**它是什么**：一条**内部算子**（`OperatorVisibility::Internal`；全仓今天第二条，先例是 `src/eval/ik_takeover_probe_operator.cpp`），住 `src/session/beat_schedule_operator.cpp`。住会话侧是**库图**的要求：`src/session/CMakeLists.txt` 让 `mmdm_session` 链 `mmdm_eval`，一个去调 `session/timeline.h` 符号的工厂若住 `src/eval` 就是库循环。注册照 `camera_dump` 那一族的形状（工厂 `make_beat_schedule_operator()` + 文件末尾 `add_operator`）。

**参数（两个，都是调用方的事实）**：

- `--anchor_ns`（integer，必填）：日程的锚，整纳秒；第 0 拍就到这一刻。
- `--ordinals`（integer，必填）：日程覆盖到第几拍（报 0..N 的到点时刻，N ≥ 0）。

入口那侧写死的两个**展示格**（`src/gui/timeline_cli.cpp` 的 `print_beat_schedule()`：`ordinals` 硬码 30、`anchor_ns` 字面量 0）**不进口** —— 条数与锚点由调用方传参。

**答案里带哪几格**（`answer_carries_data = true`，走 `data_json`，**不写文件**）：

| 格 | 值 |
| --- | --- |
| `anchor_ns` | 回显参数（这一份读数是关于哪一条日程的） |
| `ordinals` | 回显参数（0..N 一共几条 due） |
| `nominal_period_ns` | `kBeatPeriodNs`（30fps 的一拍 = 1e9/30 纳秒） |
| `interval_ms` | `nominal_beat_period_ms_text()`（那一位毫秒文本，四位小数） |
| `due_ns` | 0..N 的到点时刻，按 `beat_due_ns(anchor, ordinal)` 逐拍算（不逐拍累加） |

那三样事实各自只有一处来源（上面点名的那三个符号），这条算子不抄一份常量、也不抄一份算式。拒绝按「什么都没做」（rc=2）：缺参 / 不是整数 / 负数拍 / 「锚 + 拍号 × 名义周期」放不进 64 位。
**读它的判据**：`tests/test_15_timeline.py` —— 从 `test_probe_without_session_still_has_the_widget` 里**拆出** `test_the_beat_schedule_is_read_without_a_window`（原文那条仍然起窗口，读的是活控件那几格；拆出来是为了让「这条读数不需要窗口」这句话可读）。换掉的是**读者**：`parse_beat_schedule()` 从前用正则读探针的两行 `[BEAT]`，现在经 `mmdm -b --python` 读算子答案的 `data` 那一半。

**期望值一个字节不动**（怎么核的）：

- `NOMINAL_NS` / `NOMINAL_MS_TEXT` 两行原文未动；
- `beat_schedule_problems()` 与 `accumulated_and_rounded_schedule()` 两个判定函数原文未动；反证臂（「逐拍累加 floor(1e9/30) + 每拍四舍五入」必须红、且点名 `33000000 ns` 与 `%d ns` 两个数）与那四条 `assertIn` 原文未动；
- 拆出去的那条用例里四个 `assertEqual(...)` 的**判词串**也逐字未动（`head` 的键名仍叫 `nominal_ns` / `interval_ms` / `ordinals` / `anchor_ns`）；
- `git diff` 里这几块只是**缩进搬家**（从一个方法移到另一个）：数值、判词、喂进去的判定函数一个字符没变。

**窗口探针那两行 `[BEAT]` 留着**（`src/gui/timeline_cli.cpp` 的 `print_beat_schedule()` 一个字没动）：它是那条探针自己的人读读数，现在没有判据读它了 —— 不删，也不为它写判据。

**别夸收益（实测）**：那条探针用例本来就要起窗口（它读活控件那几格），所以这一票**省下的窗口启动 = 0**。多付的是**一次 mmdm.exe 启动**（`-b --python`，不链 Qt，不占冷启账）。

## 实测（本票这一跑）

| 场 | 数 |
| --- | --- |
| `test_15_timeline` 的窗口冷启 | **71**，预算 71（`build/test-results/20261017T052930Z-pattern-j8.txt` 的 `[MODULE] … window_cold_starts=71 window_cold_start_budget=71`）—— 与预算表记的实测 71 相同 ⇒ **省 0** |
| 新增的命令行启动 | `test_15_timeline` 每次跑多 **1** 次 mmdm.exe（那条新用例），不计入窗口冷启账 |
| 快档 / 自检档 | 读数路径与 verdict 见本票回报（lead 收账时那一趟） |