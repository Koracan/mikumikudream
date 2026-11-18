# 02: 壳与配色：ApplicationWindow、三栏 SplitView、六格面板与角色映射调色板

**What to build:** QML 的 `ApplicationWindow` + `MenuBar` + `StatusBar`；三栏用 `SplitView`；六格面板由菜单与关闭按钮开关，关闭在口深不为 0 时延后到作用域收尾；没有浮动面板。样式用 Qt Quick Controls 的 Fusion，并把它调成一份从旧 `QPalette` 角色映射出来的调色板：Window / WindowText / Mid / Link / Highlight / HighlightedText / Text 各自仍用在旧界面用它的地方。这一张票交第一张真窗口截图，作为界线 c 的第一次验收。

**Blocked by:** 01

**Status:** resolved

- [x] 窗口在真窗口与 offscreen 下都开得起来，菜单栏、状态行、三栏与六格面板就位
- [x] 六格面板可开关、可关闭；口深不为 0 时关闭延后到作用域收尾（脚本可复现）
- [x] 主题为 Fusion + 角色映射调色板；暗底、灰分隔、蓝高亮的配色关系与旧界面一致（截图对截图）
- [x] 标题、状态行跟着会话变（未存盘那颗星、判词）
- [x] 七步脚本的前三步（开窗 → 导入 pmx → 选骨）在真窗口里跑通，截图进票面
- [x] 票面含「有意为之 / 框架机械工作」清单

## Comments

### 1. 只读通读的产物（写代码之前，2026-11-16）

这一节是票 02 动手之前对旧实现的逐行通读结果。编号稳定：后面写代码、评审问「这一条去哪了」，按编号答。
每一条的处置只有三种：保留（照搬）、保留但形状变（写明等价在哪）、不复刻（写明理由）。

尺子：旧树没有任何一处 setPalette，暗色是平台的 QPalette（截图取样：Window=(30,30,30)、Base=(45,45,45)、
alternateBase=(57,57,57)、墨=(243,243,243)、选中主行=(51,77,128)=0x334d80、成员行=(29,49,77)=0x1d314d、字白）。
所以界线 c 的「一处来源」是 QGuiApplication::palette() 与 selection_paint.h，不是任何常量表。

#### A. src/gui/window.cpp（1347 行）

- W1 L61,110-117 进程级窗口指针 `g_the_window` + `the_window_of_this_run/note/forget`：界面算子从环境取窗口的唯一条路 → 保留（QObject 版的同一个指针；构造里 note，析构里 forget）。
- W2 L65 缺省窗口 1280x800 逻辑像素（注释：默认值不是承诺，字体会把它撑大）→ 保留（QML 根的 width/height）。
- W3 L69-70 中央分隔 72/28 → 保留（首帧按比例摆一次，之后不再干预）。
- W4 L75 拍周期 = 1000/kTimelineFPS 纳秒（整周期网格，不是两次拍之间的暂停）→ 保留。
- W5 L84-87 `the_wait_ms`：四舍五入、至少 1 ms → 保留。
- W6 L93 `the_run_has_a_real_window`（platformName != offscreen）→ 保留：它决定 SessionHost 生在实时预览还是导出预览上，是产品语义。
- W7 L95-99 `add_a_menu`（objectName + 目录标题）→ 保留为菜单表：四个菜单各自 objectName 与 catalog key。
- W8 L101-105 状态行语言格那句（"language.<code>" 套进 "status.language"）→ 保留。
- W9 L108 `kTheWindowName = "mmdm_main_window"` → 保留（QML 根对象名）。
- W10 L119-128 `modal_is_up` / `the_viewport_site`（HostView 两问）→ 保留；视口那对数改由视口项的逻辑尺寸×DPR 算（票 03 交 QQuickRhiItem，票 02 先给占位项的尺寸）。
- W11 L130-171 构造顺序：先建控制台 dock（底部区域先存在）→ 离屏设备与 provider → 菜单/中央/两侧/状态行 → 挂 door 监听 → 拍定时器（PreciseTimer、singleShot、由上一拍续下一拍）→ 全应用事件过滤器 → retranslate → catch_up → 保留顺序语义；离屏设备那一格是 03 的，事件过滤器那一格是 07 的（02 留入口）。
- W12 L137-146 控制台先建、起始隐藏、关闭回调、行回调（走 `console` 算子）→ 保留。
- W13 L148-150 一窗一台离屏设备 + provider → 03。
- W14 L165-167 `QCoreApplication::instance()->installEventFilter(this)`：每个键先过窗口 → 不复刻这条全应用过滤（Quick 按键按焦点投递）；等价入口是窗口级的键处理，表由 07 填。
- W15 L173-190 析构：停拍、摘监听、forget、释放离屏并把 release 那一行打到 stdout → 保留（那一行是「这一跑真建过什么」的读数）。
- W16 L192-221 建菜单：标题取自 the_menus()、行取自 the_menu_actions()、`separator_before`、标签 an_action_label、objectName=行名、`the_row_holds_a_cell` 决定可勾、快捷键取自 keymap（WidgetShortcut：只是提示，不是第二条进路）、triggered → trigger(name)、rows_ 记次序 → 除快捷键那条（见 §3 D4）外全部保留。
- W17 L223-257 中央：竖向 splitter、禁止折叠、视口 + 时间视图、四组回调（指针、换帧→set_frame、播放/暂停→trigger、格子点击→select_key、删除→delete_key）、stretch 72/28 → 保留（SplitView + 同名回调走 C++ 方法）。
- W18 L259-280 结构 dock：ClosableDock(目录标题)、objectName、关闭回调、QTreeWidget 上的 StructureView、行点击→select_row、行菜单两回调 → 保留（面板框 + 行模型；关闭回调同名同路）。
- W19 L282-311 属性 dock：右、QScrollArea(widgetResizable, NoFrame, 最小宽 320)、body、三个回调（commit/typing 都进 `land_a_field`、cancel 进 properties_field phase=cancel 且带选中 morph）→ 保留；最小宽 320 变成面板的最小宽。
- W20 L313-323 帮助 dock：底部、隐藏、只读文本 → 保留。
- W21 L325-367 状态行：objectName、端口格（永久右）、语言按钮（NoFocus、autoRaise、高度=字体高、点击切语言走 set_language）、进度条（0..1、显示文字、最小宽 240、隐藏）、取消按钮（隐藏、点击→cancel_export）→ 保留各格的身份与行为；「高度=字体高」是控件几何，不复刻。
- W22 L369-401 retranslate：每个目录键重读一遍到菜单/面板标题/各面板/语言格/标题 → 保留（C++ 把目录文本写进模型格与属性；QML 里不许留目录字面量）。
- W23 L403-415 `the_row_action`（findChild<QAction*>）/ set_the_row_tick / the_row_tick → 等价：菜单模型按名字取行、勾取自模型。
- W24 L417-432 the_menu_titles（去 '&'、逗号连接）与 rows_in_the_menu → 保留（从菜单模型读）。
- W25 L434-446 `call`：host_.call、记 last_answer_command_/text_、!ok 时往 stderr 打 `[FAIL] …`（refusal 优先、否则 log 首行）→ 保留。
- W26 L452-462 `the_text_of_a_report`：拒绝句 / 正文+traceback / "(no output)" → 保留（逐字）。
- W27 L466-483 run_the_console_line：开脚本作用域、跑解释器、把 ">>> code" 与结果 append 进控制台 → 保留。
- W28 L485-514 run_a_script_under_the_data_root：只收相对且不含 ".." 的路径、数据根必须存在、文件必须存在、三种拒绝句逐字、一次作用域 → 保留。
- W29 L516-528 the_path_asked_for：按名字取 kind、未知的拒绝句列出全部 kind、对话框期间 a_dialog_is_up_ 置真/假 → 保留（对话框换成 Quick FileDialog，见 §3 D6）。
- W30 L530-613 `trigger`：查行；Script 落地（拒绝/失败句、stderr、`say("failed: …")`）；五个参数来源（Literal/Frame/DisplaySwitch/PanelSwitch/PhysicsSwitch/Path）逐条；路径空则拒绝并 say；调用后按 status/ok 决定 say(the_status_text()) 还是 "failed: …" → 逐行保留。
- W31 L615-630 `say` 与 `the_status_text()` 的五格（undo_depth/undo_cursor/physics/preview/candidate_poses，preview 空则 "-"）→ 逐字保留（一格都不许改写法）。
- W32 L632-653 the_marked_rows / the_main_mark（走 selection_rows_of）/ the_timeline_rows（RowModel→TimelineRow）→ 保留。
- W33 L655-669 apply_the_panels：六个格子 → 六个可见性 → 保留（写成 backend 的六个 bool）。
- W34 L671-693 `the_panel_was_closed`：口深不为 0 → `QTimer::singleShot(0)` 且回调里先查 `the_pane_is_shown(panel)`（期间被人重新打开就不关），否则读格子、已关则什么都不做、否则 `switch_panel(panel, off)` → 逐字保留（本票硬约束之一）。
- W35 L695-704 the_cell_of_a_dock：四个名字↔六个面板格（默认落到 Console）→ 保留（名字表仍是一处）。
- W36 L706-748 refresh_the_menus：可勾的行按 view 的五种来源算 checked（set_preview 的名字、switch_physics、attach_view、switch_panel 的目标格、render_display 的四开关），再 setEnabled(the_row_can_act) → 保留（写进菜单模型的 checked/enabled 两格）。
- W37 L750-757 the_row_can_act：undo/redo 看历史游标；其余看 registry 有没有这个命令或它是脚本行 → 保留。
- W38 L762-772 refresh_the_properties：属性面板可见才做；两次 `state`+`properties` 调用都 Ran 才 refresh → 保留（可见性改读 panels.properties）。
- W39 L776-784 the_title_follows_the_save_point：调 `state`，标题=目录标题 + dirty 时的 " *"，只在变了才写 → 保留。
- W40 L786-847 `land_a_field`：三条落地路（morph→edit_morph、夹取[0,1]、phase=preview、确认时回写格子；camera→edit_camera、确认时把角度折进[-180,180]、as_stored 换算、phase=preview、回写；其余→properties_field、只在确认时带 text、打字时不带 text 的理由注释保留）；失败填 problem；show_the_confirmed → 逐行保留（06 用）。
- W41 L849-886 the_menu_of_the_row / run_the_row_menu_item：模型行→delete_model 项；相机行→attach_view 项；运行项→trigger 或 delete_model("#id") → 保留（04 的行菜单走这里）。
- W42 L888-932 the_pane_extent：同一根 splitter 的两格共享一条长度，本格最小值是下界、对面最小值决定上界、上界不得小于下界；四类格各自的来源（中央高-手柄宽、dock 宽+中央宽）→ 保留算术，来源改成 SplitView 的像素与各项最小尺寸。
- W43 L934-968 the_pane_pixels / the_pane_is_shown：六个格的像素与可见性 → 等价：像素读命名项的宽/高，可见性读 backend 的六个 bool。
- W44 L970-1006 put_the_pane_at：先算 extent、越界或不可见则 false；视口/时间视图写 setSizes（并记 the_divider_was_placed_）、三个 dock 走 resizeDocks → 等价：写 SplitView 的 preferred 尺寸（QML 侧一个信号，参数是两段像素）；边界仍由 the_pane_extent 判。
- W45 L1008-1016 the_focus_is_a_text_input：焦点是 QLineEdit/QPlainTextEdit/QTextEdit/QAbstractSpinBox → 等价：焦点项是 TextInput/TextEdit/SpinBox（类型判定），并保留「文本输入自己留着键」这条规则。
- W46 L1018-1020 the_widget_named：findChild<QWidget*> → 等价：命名表按名字取（这是 CONTRACT §4 默认的那条）。
- W47 L1022-1042 the_dock_names_text / the_dock_named：四个名字一份清单（structure,properties,help,console）→ 保留（菜单模型与拒绝句共用这一处）。
- W48 L1044-1081 the_focusable_names（六项且次序是视口、时间网格、帧框、结构树、属性 body、控制台输入）/ set_the_focus_to（未知或禁用→拒绝并列出可去的地方）/ the_focus_name（focusWidget 的 objectName，退化到窗口自己的 focusWidget）→ 保留次序与拒绝句；实现改 activeFocusItem + 命名表。
- W49 L1085-1095 show_the_help：先把文本放进帮助面板，若帮助格是关的就把它写成开（write_the_panels）→ 保留。
- W50 L1101-1131 eventFilter：只接 KeyPress 且必须是本窗口/其后代；popup/modal/对话框/文本输入在焦点时一律放行；只有「可打印字母数字 + space/escape/return」这一批从焦点手里抢走；接住则 run_a_key_row → 07 填表；02 保留入口与两条判定。
- W51 L1136-1150 keyPressEvent：文本输入在焦点时放行；查表、接住、run_a_key_row → 07。
- W52 L1152-1162 run_a_key_row：MenuRow→trigger；ViewportKey→call(带 key)；Call→call；三态文本 → 保留（07 填表）。
- W53 L1164-1201 catch_up：重入守卫 → ++refreshes_ → 行模型给结构视图（rows/marked/main）→ 时间视图（set_marked；end 取 timeline.start_frame、最大键帧、相机键帧、pinned_end；show_rows(行, start, end, cursor, playing, fps)）→ apply_the_panels → refresh_the_menus → refresh_the_properties → the_title_follows_the_save_point → say(the_status_text()) → 逐条保留，次序不动（这是本票的脊梁，见 §2.6）。
- W54 L1203-1216 `the_call_of_this_pointer`：wheel/中键→view_mouse；左右键→gizmo_mouse；模态拖动中的 move→gizmo_mouse；其余无 → 03/07。
- W55 L1218-1250 the_pointer_arrived：gizmo 的 move/release 在没有拖动时丢掉；参数逐条（phase/x/y；gizmo 的 ctrl 与 button；view 的 button/steps/shift）→ 03/07；02 留方法形状。
- W56 L1252-1292 拍的时刻表：起点、序号、丢拍（整周期超时才丢，丢则重锚并把 lag 归零）、lag_ms、下一拍由这一拍续；别的调用开着作用域时不进拍、直接续下一拍 → 逐字保留。
- W57 L1294-1310 beat_once：++beats_、in_the_beat_ 置真、call("beat_viewport")、只把播放头那一格挪到游标（时间视图 show_frame）→ 保留：钟只动播放头，不刷控件、不重建模型。
- W58 L1312-1318 note_the_call（空）/ note_the_scope_closed（catching_up_ 或 in_the_beat_ 时不刷，否则 catch_up）→ 保留（这就是 ADR 0064 的「一次作用域收尾一次刷新控件」）。
- W59 L1320-1329 place_the_default_divider：只摆一次；总量不大于两边最小值之和就不摆；下段=总量*28/100 → 保留（QML 侧一个一次性标志）。
- W60 L1331-1339 showEvent：摆分隔 → catch_up → the_beat_arrived（第一张画面走钟的门，拍号与真跑的拍对齐）→ 保留。
- W61 L1341-1344 resizeEvent：摆分隔（摆过之后是空动作）→ 等价：只在第一次尺寸确定时摆。

#### B. src/gui/action_table.cpp（183 行）

- A1 L9-153 `the_table()`：32 行，次序就是菜单次序；每行是 name/menu/landing/command/separator_before/args → 逐字保留（这是窗口自己的知识，不是会话的一格）。
- A2 L11-37 File 八行：new_project；import_pmx→add_model(path=Path,"open-model")；import_vmd→open_motion(Path,"open-motion")；open_project(Path,"open-project")；save_project→Script `python_scripts/save_project.py`；export_baked_vmd(Path,"export-baked-vmd")；quit→Script `python_scripts/close_window.py`（分隔线在前）。
- A3 L39-47 Edit 四行：undo、redo、keypose(bone=None, frame=Frame)、build_controllers（分隔线在前）。
- A4 L49-147 View 行：六条 switch_panel（viewport/timeline/structure/properties/console）、attach_view、switch_physics(on=PhysicsSwitch)、set_preview(export|real-time，按名字勾)、render_display(gizmo|grid|axes|overlay)、reset_physics、play_pause、step_frame ±1/±10 → 逐字保留。
- A5 L149-150 Help 两行：help_usage、help_about。
- A6 L157-170 两个查询 + `the_row_holds_a_cell`（五个命令带勾：set_preview/switch_physics/render_display/attach_view/switch_panel）→ 保留（菜单模型的可勾格从这里来）。
- A7 L172-180 `the_menus()`：四个菜单的 objectName 与 catalog key → 保留（QML 四个 Menu 与菜单模型的分组都读这一处）。
- A8 行数 8/5/22/2 与菜单数 4 是 key_widgets 的绊线：改表必须同步改那五个数字（旧实现如此，保留）。

#### C. src/gui/closable_dock.cpp / .h（29+33 行）

- C1 L13-16 `the_closes_of`：每个 dock 自己的关闭计数，非本类答 -1 → 不复刻为控件计数（Quick 没有 QCloseEvent）；关按钮走同一条回调，计数改由 backend 记（见 §3 D2）。
- C2 L18-26 closeEvent：++closes_；只有 isVisible() 时的显式关闭才回调；View 的 hide() 不发 close、所以不被读回成第二次写；已隐藏的 dock 关闭无事可做 → 保留这条规则本身（关按钮→the_panel_was_closed；可见性绑定不回写）。
- C3 QDockWidget 的标题栏、浮动、tabify、close 按钮对象名 qt_dockwidget_closebutton → 不复刻（本票明确没有浮动面板）。

#### D. src/gui/console_panel.cpp / .h（119+53 行）

- N1 L21-25 五个 objectName（dock/output/input/run/prompt）→ 保留。
- N2 L27-64 构造：dock 标题 dock.console、输出只读并带 console.hint 占位、提示符 ">>>"、输入行、Run 按钮、起始隐藏 → 保留名字、提示符、占位文本与按钮文案；QVBoxLayout/QHBoxLayout 的 4/2 间距不复刻（QML 布局）。
- N3 L62-63 回车与按钮都交出行 → 保留（TextInput.onAccepted + Button.onClicked → backend）。
- N4 L66-80 `hand_the_typed_line_over`：trim 后为空则不动；先清输入框再 ++lines_ 再回调 → 保留（次序重要：先清再跑，否则回调里 append 输出会与输入框状态打架）。
- N5 L82-96 visible/set_visible/set_close_callback 经由它自己的 dock → 等价：backend 的 consoleVisible + 共用关闭路径。
- N6 L98-105 append/output_text（appendPlainText / toPlainText）→ 保留为一个文本格（一处）。
- N7 L107-116 retranslate：dock 标题、Run 文案、两个占位 → 保留。

#### E. src/gui/file_dialogs.cpp / .h（107+39 行）

- F1 L27-36 五种对话框（open-model/open-motion/open-project/save-project/export-baked-vmd）带 caption_key/filter_key/globs/saving → 逐字保留（参数默认值 "open-model,open-motion,…" 也读这张表）。
- F2 L15,19-23 过滤串 "<目录名> (<globs>);;All files (*)" → 保留形状（Quick FileDialog 的 nameFilters 是两条：同名同 glob）。
- F3 L38-51 按名字查 + 全部名字拼一行 → 保留。
- F4 L53-78 `the_chosen_path_is_usable`：空路径拒绝；保存类要求目录存在且目标不是目录；打开类要求存在且是普通文件；每句都点出 kind、引原路径、说 "nothing was done" → 逐字保留（这是拒绝文本）。
- F5 L80-88 offscreen：按名字拒绝并说「这个平台没有人在，对话框永远等不到答案」→ 逐字保留。
- F6 L89-99 QFileDialog::getOpenFileName/getSaveFileName（原生模态）→ 换成 QtQuick Dialogs 的 FileDialog（CONTRACT §6）；取消那句 "the person cancelled" 逐字保留。
- F7 参数是 QWidget *parent → 换成 backend 自己持有的 QML FileDialog（见 §3 D6）。
- F8 原生对话框的记忆目录/最近位置 → 不复刻（Quick Dialogs 自己的行为）。

#### F. src/gui/platform.cpp / .h（139+18 行）

- P1 L101-131 `the_platform_refusal`：读 QT_QPA_PLATFORM、按 Qt 自己的语法拆（';' 分项、':' 后是选项）、搜四个来源（QT_QPA_PLATFORM_PLUGIN_PATH、exe/platforms、QT_PLUGIN_PATH/platforms、QLibraryInfo）、把候选与搜过的目录全部点名 → 逐字保留。
- P2 L133-136 `start_on_the_offscreen_platform_unless_one_was_named`：入口先调它 → 保留。
- P3 L42-49 add_once/split/trimmed（'/'→'\\'、去重）→ 保留。
- P4 L53-71 平台名解析（去重、冒号后截断、空则回落原名）→ 保留。
- P5 QLibraryInfo::path(PluginsPath) 与 executable_dir()：Quick 版不变 → 保留。

#### G. src/gui/language.cpp / .h（190+49 行）

- Q1 L19-22 两个环境名（MMDM_UI_LANG、MMDM_I18N_CATALOG）与 i18n/catalog.tsv → 保留。
- Q2 L73-106 `read_the_catalog`：跳注释与空行、必须三个 TAB 字段、键的字符集、语言码 2..5 小写、值非空、重复算不可用；记 loaded/entries/skipped/problem → 逐字保留。
- Q3 L108-119 `the_line_for`：这一种语言 → en → 键本身；空键给空 → 保留。
- Q4 L122-133 `the_records`：只在第一次问时决定（环境或 QLocale::system()，zh 前缀→中文）→ 保留。
- Q5 L142-159 the_language/language_code/choose_the_language/supported_languages/a_language_is_named → 保留。
- Q6 L161-176 tr(key) 与三个名字换算（action.* / action_tip.* / menu.*）→ 保留。
- Q7 L178-187 the_catalog/catalog_notice（"[!] i18n catalog not loaded (tried …)" 等两句）→ 保留。
- Q8 L57-66 目录候选走 QCoreApplication::applicationDirPath → 保留（QGuiApplication 仍是 QCoreApplication）。
- Q9 语言切换的落地：QML 里不许留目录字面量；retranslate() 把每一句重读进模型格与 backend 属性 → 设计约束，写进 §2.7。

#### H. src/gui/key_widgets.cpp / .h（197+46 行）

- K1 L48-69 十八个键控件表（名字、kind、说明、菜单的期望条目数 4/8/5/22/2）→ 保留名单与数字（只按 objectName 找）。
- K2 L72-79 `the_size_checked_count`（Widget 类计数）→ 保留（smoke 那一行要印）。
- K3 L81-99 findChild<QObject*> 按名找 → 等价：命名表按名找（QML 侧仍设同一个 objectName）。
- K4 L100-127 Node：菜单栏 4 个菜单、每个菜单 N 个条目（行+分隔线）→ 等价：计数读菜单模型（表是来源，五个数字是绊线）。
- K5 L128-164 Widget：可见、宽高>0、被父控件布局摆过（the_layout_holds，dock 例外）→ 等价：QQuickItem 可见 && 宽高>0 && parentItem()!=nullptr；`the_layout_holds` 在 QML 没有对应问法（定位器不回答「这个孩子是不是我的」），以 parentItem() 代替，差异记在这里（08 判 smoke 那一行）。
- K6 L167-194 `the_smoke_report` / `the_widget_dump` 的行形状（"[OK]   name [what]: …"、"[FAIL]   …"、"[FAIL] gui smoke: k/n …"）→ 保留（这是读数）。
- K7 HiddenPanel：构建完必须还是隐藏的 → 等价：QML 面板的 visible 绑 backend 的 consoleVisible/helpVisible，起始为 false。

#### I. src/gui/probes.cpp / .h（52+11 行）

- R1 L21-49 `the_self_test`：先 offscreen/先拒绝句 → QApplication → 一扇 320x200 的朴素窗口 + 一个标签 → processEvents → 印 Qt 构建/运行时/平台/窗口尺寸/标签可见与尺寸/顶层数 → 保留入口与这一行的字段；「朴素窗口」变成最小 ApplicationWindow + Label；「顶层 widgets 数」变成 QGuiApplication::topLevelWindows()。
- R2 退出码 kRefused / kJudgedYes → 保留。
- R3 QApplication → QGuiApplication（无 widgets）；platformName 是同一个调用。

#### J. src/gui/smoke.cpp / .h（64+11 行）

- S1 L21-49 次序：offscreen/拒绝 → app → MainWindow → show → processEvents → beat_once → processEvents → 目录检查 → 键控件报告 → 印 [OK] 行与 dump → 保留次序（先走一拍再查，是「设备/目标/管线真的起来了」的证明；03 接上真视口后这一条才完整）。
- S2 L39-43 目录检查并进报告 → 保留。
- S3 L50-56 [OK] 行字段（Qt 构建/运行时、平台、键控件 n/n、size>0 的个数、菜单数、顶层数、目录计数）→ 保留字段；顶层数换 topLevelWindows（08 对齐整行文本）。
- S4 退出码 kJudgedYes / kJudgedNo → 保留。

#### K. src/gui/picture_probe.cpp / .h（118+16 行）

- T1 入口：路径 + '--' 分组的调用（每组第一词是名字、其余 name=value）→ 保留。
- T2 L37-43 offscreen/拒绝句 → app + window + show + processEvents → 保留。
- T3 L47-68 每组调用按次序走窗口的 call；不是 name=value 就按名拒绝；调用失败印 [FAIL] 与 refusal 并 kJudgedNo → 保留。
- T4 L70-93 走一拍、读视口场景；没有视口或没有批次时两句拒绝句；在本跑的离屏设备上按视口的对数画一次 → 视口那一格是 03 的；02 保留文件形状，批次没接上之前如实给「this beat's batch was not assembled」并 kJudgedNo（本票验收不要求 --picture 出像素，记在票面）。
- T5 L95-114 写 PNG、回读字节与 sha256、印 [OK] 行（path/bytes/sha256/width/height/frame/instances/draws/backend/adapter/devices/targets/pipelines/static_geometry_uploads）→ 保留。
- T6 `the_offscreen_frame_in_hand()` provider → 03。

#### L. src/gui/call_entry.cpp / .h（68+15 行）

- E1 L28-33 表里没有这个算子名 → "[FAIL] there is no operator '%s' in this front end's table; nothing was done" + kNoSuchName → 保留。
- E2 L34-43 name=value 解析，裸词拒绝 → 保留。
- E3 L44-65 app + window + show + processEvents → 一次 call → 印 [OK/FAIL] 行与 refusal/text/log → 按 status/ok 返回退出码 → 保留；新树要多泵一轮事件（QML 场景完成、命名表填好）再执行那次调用，见 §2.3。

#### M. src/gui/script_entry.cpp / .h（42+15 行）

- X1 `the_script_this_line_names(args)` 先跑：命令行坏了在造 app 之前就拒绝 → 保留次序。
- X2 offscreen/拒绝句 → 保留。
- X3 app + window + show + processEvents → 保留。
- X4 在这扇窗口的 host 上开一个最外层脚本作用域 → 跑文件 → 保留。

#### N. src/gui/interface_operators.cpp（16 行）与 operator_table.cpp（62 行）

- I1 L8-13 四个注册钩子的次序（window/structure/time/viewport）→ 保留；本票四个都落成空注册（函数存在、0 条算子）。
- O1 `install_the_renderers`：界面层多出来的 renderer + 贴图解码器装进注册表 → 03 需要 gpu 那几张源；02 先照搬（若 01 的 CMake 没链 gpu_render，这一处由 03 接）。
- O2 `install_the_operators`：19 个 family + register_the_interface_operators，同一处装 → 保留。

#### O. src/gui/reading_text.cpp / .h（93+21 行）、image_decoder（44+14）、catalog_check（65+37）

- D1 reading_text 七个读者（section/text/number/has/truth/numbers/integer+fallback）与括号深度扫描 → 逐字保留（纯文本，无 Qt）。
- M1 image_decoder：QImage::load → Format_RGBA8888 → 逐行拷贝；两句拒绝句 → 保留（QImage 在 QtGui 里，Quick 版仍有）。
- Z1 catalog_check 四个函数：菜单键与动作键逐语言查缺、计数行、失败行 → 保留。

#### P. src/gui/main.cpp（144 行，不是本票的清单文件，但入口面由本票保活）

- G1 L24-40 两个拒绝句（no_such_name / a_flag_that_takes_nothing_else）→ 保留。
- G2 L48-69 --help 文本与 --version → 保留（01 的 main.cpp 里若已有，按 01 的）。
- G3 L80-144 分派：--port/--no-port→开窗；--help/--version；python；--api-json；--self-test；--call；--smoke-test；--picture（'--' 分组，分组前的词拒绝）→ 保留全部入口与退出码。

#### Q. 框架的机械工作（不复刻，逐条给理由）

- M1 QMainWindow 作为基类（menuBar()/statusBar()/addDockWidget/resizeDocks/setCentralWidget/dock 区域协商）→ 不复刻：Quick 没有这层基类；版式由 ApplicationWindow + SplitView 表达。除 72/28 与 1280x800 这两个产品数字外没有语义留在这里。
- M2 QDockWidget（标题栏、浮动、tabify、关闭按钮对象名、minimumSizeHint）→ 不复刻：本票明确没有浮动面板；关闭是 QML 按钮，最小尺寸是 SplitView 的 minimum。
- M3 QSplitter（handleWidth、setChildrenCollapsible、setStretchFactor、setSizes）→ 不复刻：手柄宽 4 是样式数字；等价物是 SplitView 的 preferred 尺寸与 minimum。
- M4 QMenu/QMenuBar/QAction、findChild<QAction*>、setStatusTip、QKeySequence+WidgetShortcut → 不复刻：菜单行改由 QAbstractListModel + QML Menu 渲染；提示文本进模型（status_tip 一格），快捷键只作提示（见 D4）。
- M5 QStatusBar::showMessage/addPermanentWidget、QProgressBar、QToolButton::setAutoRaise/setFixedHeight(fontMetrics) → 不复刻：StatusBar + Label/Button/ProgressBar；「高度=字体高」是控件几何。
- M6 QPlainTextEdit/QLineEdit（readOnly、appendPlainText、toPlainText、setPlainText、returnPressed、clear、placeholder）→ 不复刻：TextArea/TextField；文字度量、光标与选择在 1:1 之外（规格明说）。
- M7 QScrollArea(widgetResizable/NoFrame/setMinimumWidth) → 不复刻：ScrollView；最小宽 320 保留为面板 minimum。
- M8 QTreeWidget/QTreeView/QStyledItemDelegate/QStyleOptionViewItem/QStyle::PE_IndicatorBranch 补画/QTreeWidgetItem 生命周期/QModelIndex/visualRect → 不复刻：ListView + delegate（04）；「填色后重画展开符号」这个补丁随委托一起消失。
- M9 QFontMetrics::elidedText（时间视图与结构视图的省略）→ 不复刻：Text 的 elide（规格把文字度量与省略号列在 1:1 之外）。
- M10 QApplication 级 installEventFilter、activePopupWidget/activeModalWidget/focusWidget、isAncestorOf 过滤 → 不复刻：Quick 按焦点投递；模态/弹窗由 backend 自己的 a_dialog_is_up_ 与 QML Popup 状态回答。
- M11 QRhiWidget / QQuickRhiItem 的 initialize/render/releaseResources 与 «尺寸×DPR» 的换算 → 03 的活，不在本票。
- M12 QTimer 与 processEvents：QTimer 保留（不是控件）；入口处的 processEvents 保留，但 QML 场景需要多一轮（见 §2.3）。
- M13 QApplication::topLevelWidgets()（self-test/smoke 的读数）→ 换 topLevelWindows()。
- M14 QtWidgets 模块整体：新树不出现任何 <QtWidgets/…>（唯一允许的例外没有——文件对话框也走 Quick）。

### 2. 脊梁设计（CONTRACT 七条在本票里怎么落地）

#### 2.1 类、文件、谁拥有什么

`src/gui_next/` 本票落的文件（01 已建的 `main.cpp`、`CMakeLists.txt`、`qml/Main.qml` 由本票改写或补齐）：

| 文件 | 承担 | 备注 |
|---|---|---|
| `window.h/.cpp` | `MainWindow`：QObject、HostView、OperatorCallListener。持有 SessionHost、五个面板、菜单表、状态行、命名表、catch_up、拍 | 名字保留（interface_*.cpp 与 the_window_of_this_run() 都用它）；对 QML 它就是 context property `backend`（见 §3 D1） |
| `rows_model.h/.cpp` | 本会话的行模型（QAbstractListModel），结构视图与时间视图共用 | roles 见 §2.3 |
| `menu_model.h/.cpp` | 菜单行模型（name/menu/label/status_tip/shortcut/checkable/checked/enabled/separator_before） | §2.5 |
| `action_table.h/.cpp` | 逐行照搬旧表 | A1-A8 |
| `structure_view.h/.cpp` | `StructureView`：QObject；04 换实现 | 本票：空模型、空 delegate 占位 |
| `time_view.h/.cpp` | `TimeView`：QObject；05 换实现 | 本票：播放/帧框/标尺占位，行表绑 rowsModel |
| `properties_panel.h/.cpp` | `PropertiesPanel`：QObject；06 换实现 | 本票：空模型，画出来是占位 |
| `console_panel.h/.cpp` | `ConsolePanel`：QObject | 输出文本一格 + 输入 |
| `viewport.h/.cpp` | `Viewport` 占位（QQuickItem 的纯色块；03 换成 QQuickRhiItem） | 方法表面照旧 |
| `named_items`（并在 window.cpp） | 命名表：`register_named` / `the_widget_named` / `the_focusable_names` / `the_focus_name` / `set_the_focus_to` | §2.4 |
| `palette.h/.cpp` | 把 QPalette 的九个角色 + 三格选中色读成 QColor，供 backend 的 Q_PROPERTY | §2.7 |
| `platform/language/reading_text/image_decoder/catalog_check/operator_table/key_widgets/probes/smoke/picture_probe/call_entry/script_entry/file_dialogs` | 从旧树搬 + 适配（清单见 §1） | 无转发别名、无兼容层 |
| `interface_operators.cpp`、`interface_support.h/.cpp` | 四个注册钩子（空注册）+ 本层的回答构造器 | 见 §3 D1 |
| `interface_window.cpp` | 只放 `register_the_window_calls()`；本票里它只注册 `screenshot` 与 `close_window` 两条 | 见 §3 D1，其余归 08 |
| `qml/*.qml` | 见 §2.2 | |

五个面板的持有方式：`std::unique_ptr` 或值成员都行，但**只能是 MainWindow 的成员**，且 QML 通过 `backend.timeView` 这类属性取到它们（类型用 `qmlRegisterUncreatableType` 注册，QML 里只读）。

#### 2.2 QML 文件与对象名

- `qml/Main.qml`：`ApplicationWindow`，`objectName: "mmdm_main_window"`，`title: backend.title`，`width: 1280`、`height: 800`（逻辑像素），`color: backend.colorWindow`。
  - `menuBar: MenuBar { objectName: "mmdm_menubar"; ... 四个 Menu }`（§2.5）。
  - 内容：竖向 `SplitView`，上段是横向三栏 `SplitView`（左结构 / 中竖向 SplitView{视口,时间视图} / 右属性），下段是控制台面板、再下是帮助面板；控制台与帮助 `visible` 绑 backend 的两个 bool（默认 false，所以它们不占地方）。
  - `footer: StatusBar { objectName: "mmdm_statusbar" }`：状态文本 Label、端口 Label（`mmdm_statusbar_port`，今天没有一处写它）、语言 Button（`mmdm_statusbar_language`）、ProgressBar（`mmdm_progress`，隐藏）、取消 Button（`mmdm_progress_cancel`，隐藏）。
  - `Component.onCompleted: backend.attach_window(root)`（只交窗口本身，不猜对象树）。
  - 72/28 的默认分隔：第一次尺寸确定时把中段两格按 0.72/0.28 摆一次，之后不再写（一个 QML 局部的一次性标志，等价 W59/W61）。
- `qml/PanelFrame.qml`：一个面板框（标题行 + 关闭 Button + `default property alias contentData`）。关闭 Button 的 `onClicked` → `backend.close_the_panel("structure")` 一类，落到 `the_panel_was_closed`。
- `qml/ShellMenuBar.qml`：菜单栏 + 四个 Menu（每个读 menuModel 的同一份行，按 `menu` 那一格分组）。
- `qml/StructurePanel.qml`（`mmdm_dock_structure` 框 + `ListView objectName: "mmdm_structure_tree"`）、`qml/PropertiesPanel.qml`（`mmdm_dock_properties` + `ScrollView objectName: "mmdm_properties_body"`）、`qml/ViewportPanel.qml`（`Item objectName: "mmdm_viewport"`；03 把里面的子项换成 Viewport）、`qml/TimeViewPanel.qml`（`mmdm_time_view`；子项 `mmdm_time_view_play`/`mmdm_time_view_frame`/`mmdm_time_view_grid`）、`qml/ConsolePanel.qml`（`mmdm_dock_console`/`mmdm_console_output`/`mmdm_console_input`/`mmdm_console_run`/`mmdm_console_prompt`）、`qml/HelpPanel.qml`（`mmdm_dock_help`/`mmdm_help_text`）。
- `mmdm_central`：中段那根横向 SplitView 自己。
- 进命名表的 18 个名字（与旧树逐字相同）：`mmdm_menubar`、`mmdm_menu_file/edit/view/help`、`mmdm_central`、`mmdm_viewport`、`mmdm_time_view`、`mmdm_time_view_grid`、`mmdm_time_view_frame`、`mmdm_time_view_play`、`mmdm_dock_structure`、`mmdm_structure_tree`、`mmdm_dock_properties`、`mmdm_properties_body`、`mmdm_statusbar`、`mmdm_dock_console`、`mmdm_console_output`（=18）；另有不进 roster 但要有名字的：`mmdm_main_window`、`mmdm_dock_help`、`mmdm_help_text`、`mmdm_console_input/run/prompt`、`mmdm_statusbar_port/language`、`mmdm_progress`、`mmdm_progress_cancel`、`mmdm_properties_state`、`mmdm_prop_*`（06 的格子名）。
- 登记时机：每个 QML 文件的 `Component.onCompleted` 里 `backend.register_named("<name>", item)`。C++ 不 findChild、不遍历对象树。

#### 2.3 backend 的属性与模型（QML 见到的全部格子）

`MainWindow` 的 Q_PROPERTY（名字即 QML 名字，全部带 NOTIFY）：

```
title            QString      tr("window.title") + dirty 时的 " *"        （W39）
statusText       QString      五格判词，逐字                            （W31）
languageText     QString      tr("status.language").arg(tr("language.<code>"))  （W8）
viewportVisible  bool         六个面板格 ← view.panels()                （W33）
timelineVisible  bool
structureVisible bool
propertiesVisible bool
consoleVisible   bool
helpVisible      bool
helpText         QString      帮助正文（show_the_help 先写它再开格）      （W49）
rowsModel        QAbstractListModel*   CONSTANT                        （§2.3 末）
menuModel        QAbstractListModel*   CONSTANT                        （§2.5）
structureView    StructureView*        CONSTANT
timeView         TimeView*             CONSTANT
propertiesPanel  PropertiesPanel*      CONSTANT
consolePanel     ConsolePanel*         CONSTANT
colorWindow/colorWindowText/colorMid/colorLink/colorHighlight/colorHighlightedText/colorText
colorBase/colorAlternateBase/colorSelectionMain/colorSelectionMember/colorSelectionText  QColor CONSTANT （§2.7）
```

面板上的格子（QML 经 `backend.x` 读）：
- `TimeView`：`frame`（播放头，只有拍会写）、`playing`、`startFrame`、`endFrame`、`fps`、`rowsModel`（05 的过滤代理之前先直接绑共享模型）、`markedRows`/`mainRow`（选择）。
- `StructureView`：`rowsModel`、`currentRow`、`markedRows`、`mainRow`。
- `PropertiesPanel`：`model`（component/value/text/enabled/page），`poseLine`、`problem`。
- `ConsolePanel`：`outputText`、`prompt`（">>>"）。
- `Viewport`（占位）：`colorWindow`（画布底色）、`siteWidth/siteHeight`（03 换成真实 QQuickRhiItem 之后由它自己回答）。

行模型（`rows_model.*`）：一行一格，roles：`identity`、`name`、`kindText`、`indent`、`expanded`、`marked`、`main`、`hasChildren`、`keyFrames`（QVariantList）。
刷新：`show_rows(RowModel, marked, main)` 先按 identity 比新旧行；身份序列不同则 `beginResetModel/endResetModel`（并 ++rebuilds），相同则逐格比、只对变了的 roles 发 `dataChanged`。**不因为 marked/main 变了就 reset**（这是「重建计数可证」的依据）。

#### 2.4 命名表与 roster（CONTRACT §4）

```cpp
void register_named(const QString &name, QObject *item);          // QQuickItem 或 QQuickPopup 都收
QObject *the_widget_named(const std::string &name) const;         // 表里按名取，空则 nullptr
std::vector<std::string> the_focusable_names() const;             // 六项，旧次序，缺的跳过
std::string the_focus_name() const;                               // activeFocusItem 往上第一个带 objectName 的
bool set_the_focus_to(const std::string &name, std::string *problem);  // 未知/禁用→拒绝并列出可去的地方
void attach_window(QQuickWindow *window);                         // 焦点与几何的唯一来源
```

- 表是 `QHash<QString, QPointer<QObject>>`，`destroyed` 时摘掉（QML 会重建项）。
- roster 的一格 `{name, class, visible, width, height}`：`class` = `metaObject()->className()`（QML 类型真实名，不伪造 QLabel）；`QQuickItem` 给可见与宽高；`QQuickPopup`（Menu）只给可见，宽高报 0；菜单的条目数由菜单模型回答。
- `the_focusable_names()` 的次序 = 视口、`mmdm_time_view_grid`、`mmdm_time_view_frame`、`mmdm_structure_tree`、`mmdm_properties_body`、`mmdm_console_input`（W48）。
- 全部为「名字存在但项不在时跳到下一个」；一个都没有时拒绝句说 none。

#### 2.5 菜单：模型 + trigger

- `menu_model` 由 `the_menu_actions()` 填：index 顺序即表顺序；roles `name`、`menu`、`label`、`statusTip`、`shortcutText`、`checkable`、`checked`、`enabled`、`separatorBefore`。
- QML：每个 Menu 用 `Instantiator { model: backend.menuModel }` + 过滤（`menu === "mmdm_menu_view"`），delegate 是 `MenuItem`（`text`、`checkable`、`checked`、`enabled`、`onTriggered: backend.trigger(name)`），`separatorBefore` 为真的前面插一条 `MenuSeparator`。
- 快捷键：模型里只有文本（`shortcutText`），渲染成条目右侧的提示；**不用** `Action.shortcut`（那会在 Quick 里注册一条真快捷键，绕过焦点规则，见 §3 D4）。
- `refresh_the_menus()` 只写模型的 checked/enabled 两格（W36/W37）；`retranslate()` 只写 label/statusTip 与菜单标题。
- `trigger(name)` 逐行照搬 W30。

#### 2.6 catch_up() 的次序与它写的每一格

```
 0  if (catching_up_) return;  catching_up_ = true;  ++refreshes_;
    （08 在这里开始测 GUI 线程 CPU 时间）
 1  rows = operators::the_rows_of(host_.the_session().edit())   // 直读它持有的会话，不经门（沿用旧实现）
    marked = the_marked_rows(); the_main = the_main_mark();
    rowsModel->show_rows(rows, marked, the_main)                // identity 判等；变的是 dataChanged，不是 reset
    structureView->show_rows(rows, marked, the_main)            // currentRow 钉到 the_main；04 填绘制
 2  timeView->set_marked(marked, the_main)                      // markedRows/mainRow 两格
    end = timeline.start_frame() → 最大键帧 → 最大相机键帧 → pinned_end（若 end_pinned）   // W53 逐条
    timeView->show_rows(timeline_rows, start, end, cursor, playing, fps)
                                                                // 写 startFrame/endFrame/frame/playing/fps 与行集
 3  apply_the_panels(): 六个 bool ← session::the_panel_cell(panel) 六格            // W33
 4  refresh_the_menus(): menu_model 的 checked（五种来源）+ enabled（the_row_can_act）// W36/W37
 5  refresh_the_properties(): 只有 propertiesVisible 为真时，两次调用 state+properties
    propertiesPanel->refresh(state.reading.text, properties.reading.text)          // W38
 6  the_title_follows_the_save_point(): 调 state → title ← tr("window.title") + (" *" if dirty)  // W39
 7  say(the_status_text()): statusText ← 五格                                     // W31
 8  catching_up_ = false;
```

写进去的东西只有 backend 的属性与三个模型（QML 绑定读它们）。所以 catch_up 在 QML 场景还没建好时调用也是安全的（写的是属性，不是控件）；`attach_window` 只记窗口，不参与刷新。

`the_status_text()` 的五格逐字：`session: undo_depth=<d> undo_cursor=<c> physics=<on|off> preview=<名字或 -> candidate_poses=<n>`。

#### 2.7 调色板（界线 c）

- `QQuickStyle::setStyle("Fusion")` 在 engine 建好之前调（main 或 MainWindow 构造最前）。
- 不 `setPalette`：旧树的暗色就是平台调色板；新树读同一份 `QGuiApplication::palette()`，Fusion 的控件也读它。`palette.h` 只做「角色 → QColor」的读取，是唯一映射处。
- backend 的十二个 QColor 属性（§2.3）在 QML 里被这样用（每一格都对应旧实现的一处）：

| 角色 | 旧实现用在哪 | 新界面用在哪 |
|---|---|---|
| Window | 窗口/面板底 | ApplicationWindow.color、PanelFrame 底 |
| WindowText | 时间视图手绘的标尺、名字、偶数行字（time_view.cpp L250/L276） | 时间视图与结构视图的文字、状态行文字 |
| Text | 委托/控件样式的文字（structure_view.cpp L124） | 面板框标题、一般 Label |
| Mid | 时间视图的行分隔线与名字栏竖线（L281/L284） | 面板之间的分隔线、标尺 |
| Link | 时间视图的键菱形（L288） | 键菱形；若 05 画活动区间，也用这一格 |
| Highlight | 时间视图的当前帧线（L305） | 当前帧线、焦点框 |
| HighlightedText | 选中行文字（structure_view.cpp L125） | 选中行文字（与 selection_paint.h 的白同值） |
| Base | 时间网格底（L242） | 时间网格底 |
| AlternateBase | 偶数行底色（L245/L268） | 时间视图的隔行底色 |
| 选中色三格 | selection_paint.h L21-29 的 0x334d80 / 0x1d314d / 白 + 主行加粗 | 结构视图与时间视图的选中行（一格来源，不写进 QML） |

- 结论：CONTRACT §7 的七角色不够用（漏 Base/AlternateBase），且把「选中底」记在 Highlight 名下会与 selection_paint.h 的第二处来源冲突——见 §3 D5。

#### 2.8 拍与两条自动调用（ADR 0064）

- 钟：`QTimer`（PreciseTimer、singleShot），`start_the_beat/arm_the_next_beat/the_beat_arrived` 逐字照搬（W56）；`beat_once` = `call("beat_viewport")` + 只写 `timeView.frame`（W57）。
- 作用域收尾：`note_the_scope_closed` 在 `catching_up_ || in_the_beat_` 时不刷，否则 `catch_up()` 一次（W58）。`refreshes_` 只在过了重入守卫之后 ++（08 的「一次收尾一次」按这个数）。
- 收尾不刷画面、钟不刷控件：两条各自只有一处（W56/W58），别处不许调 `beat_once`（自检/画面探针/一次调用那三个入口按旧实现调用一次，是它们自己的入口，不是自动调用）。

#### 2.9 五个面板类的 C++ 表面（签名必须变的每一处）

保留的公开方法名与语义（interface_*.cpp 调的就是这些）：见 §1 里 W17/W18/W19/W31/W36-W41/W53 与四个面板头文件。必须换形状的：

| 旧签名 | 新签名 | 等价在哪 / 理由 |
|---|---|---|
| `MainWindow(QWidget *parent)` + `: QMainWindow` | `explicit MainWindow(QObject *parent = nullptr)` + `: QObject, host::HostView, operators::OperatorCallListener` | Quick 没有 QMainWindow；窗口本身由 QML 建，C++ 拿到的是 `attach_window` 交来的 QQuickWindow |
| `QDockWidget *dock_structure/properties/help()`、`QSplitter *central_splitter()`、`QPlainTextEdit *help_text()`、`QToolButton *language_button()`、`QProgressBar *progress_bar()`、`QToolButton *progress_cancel_button()` | 删掉；改由命名表 `the_widget_named("mmdm_…")` 取 | 这些访问器只给判据看控件，控件不再是 QWidget；名字仍是同一条路 |
| `QAction *the_row_action(const std::string&)` | `const MenuRow *the_row(const std::string&)`（模型里的一行） | QAction 不存在了 |
| `StructureView(QTreeWidget *tree)` | `explicit StructureView(QObject *parent = nullptr)`（或 `MainWindow &`） | 树由 QML 建；04 换实现 |
| `StructureView::live_reading()` 里 `QRect indicator_rect/text_rect`、`Columns columns()`、`Scrollbar hscroll` | 保留结构体形状，数值来源改成 QML 委托/ListView 的读数（04 定） | 量的是「控件画出来的那一格」，Quick 里那一格归 delegate |
| `TimeView(QWidget *parent)`；`TimeGrid *grid()`；`QLineEdit *frame_box()` | `explicit TimeView(QObject *parent = nullptr)`；两个取控件的方法删掉（名字仍在命名表：`mmdm_time_view_grid`/`mmdm_time_view_frame`） | TimeGrid 这个类随自绘网格一起消失（05 的 ListView 委托画行内键） |
| `PropertiesPanel(QWidget *body)`；`QWidget *body()` | `explicit PropertiesPanel(QObject *parent = nullptr)`；`body()` 删掉 | 面板 body 是 QML 的 `mmdm_properties_body` |
| `ConsolePanel(QWidget *parent)`；`QDockWidget *dock()`；`QLineEdit *input_widget()`；`set_visible/visible` | `explicit ConsolePanel(QObject *parent = nullptr)`；`dock()`/`input_widget()` 删掉；可见性改 backend 的 `consoleVisible` | 同上 |
| `Viewport(QWidget *parent)`、`QRhiWidget` 基类 | `Viewport(QQuickRhiItem *parent)`（03） | 宿主换成 RHI 项；方法表面（take_the_batch/holds_the_batch/report/beat_cost/last_*/handovers/pointer_events/last_pointer/scene/the_frame_of_the_batch）不动 |
| `check_a_key_widget(const QMainWindow &, …)`、`the_smoke_report(const QMainWindow &)`、`the_widget_dump(const QMainWindow &)` | `const MainWindow &` | 没有 QMainWindow 了 |
| 入口里的 `QApplication` | `QGuiApplication`（+ `QQmlApplicationEngine`） | 无 widgets |

### 3. CONTRACT.md 里说不通的地方，与本文档的处置

- D1 CONTRACT §1 叫 `MainWindow`、§2 叫 `WindowBackend`。两处若落成两个类，其中一个必然是另一个的转发别名（规格明禁「中间形态」）。
  处置：一个类，名字 `MainWindow`（`the_window_of_this_run()` 与 interface_*.cpp 用它），对 QML 就是 context property `backend`。
  「`WindowBackend`」读作「那个 backend 对象」，不另立类型。
- D2 CONTRACT §4 写 `register_named(objectName, QQuickItem*)`。`mmdm_menu_*` 收不进去：QML 的 `Menu` 是 `QQuickPopup`（QObject），不是 QQuickItem；`mmdm_statusbar` 是 Item 但状态行里还有非 Item 的格。
  处置：表收 `QObject*`；roster 一格 `{name, class, visible, width, height}` 里，Item 给宽高，Popup 只给 visible、宽高报 0。
- D3 CONTRACT §3「结构视图与时间视图共用一份行模型」与旧时间视图的三档行过滤（Selected/WithKeys/All，`TimeView::Display.filter`）不合成：
  ListView 没法把共享模型里的行藏起来。处置：`RowsModel` 是共享的行表；时间视图自己拿一份过滤代理（05 的活，形状先在这里定：`QSortFilterProxyModel` 或自定义代理，过滤格住在 TimeView）。
- D4 CONTRACT §3 让菜单模型带 `shortcut`，§2 又说「每个动作都落到 C++ 的同名方法」。Quick 的 `Action.shortcut` 会注册一条真 QShortcut（WindowShortcut），
  按下去不看焦点——这正好破掉旧实现「文本输入在焦点时键位表不进」那条（W50/W51），也是第二条键盘进路。
  处置：模型里的 shortcut 只是文本（`shortcutText`），QML 渲染成条目右侧的提示；键位只从 C++ 那一处进（07 填表）。
- D5 CONTRACT §7 的七角色不够，而且有一格指错了来源：
  - 旧时间视图还用 `Base`（网格底，time_view.cpp L242）与 `AlternateBase`（隔行底，L245/L268），七角色里没有它们，时间视图的条纹无法复现。
  - 选中行的底色不是 `Highlight`：`selection_paint.h` L21-29 给的是字面值 0x334d80（主）/0x1d314d（成员）+ 白字 + 主行加粗；`Highlight` 在旧树里是当前帧线（L305）。
    把「选中底」记在 Highlight 名下就是给同一个事实开第二处来源。
  - `Link` 在旧时间视图里画的是键菱形（L288），不是「活动区间」；旧界面没有活动区间的色块。若 05 要画区间，用 Link 可以，但票面不能声称旧界面画过它。
  处置：§2.7 的表为准——九个角色 + 三格选中色，QML 不写死十六进制色。
- D6 CONTRACT §6：`the_path_asked_for(kind, problem)` 是同步返回路径的；QtQuick Dialogs 的 `FileDialog` 是异步的（accepted/rejected 两个信号）。
  处置：一个嵌套 `QEventLoop`，accepted/rejected 各退出一次，`a_dialog_is_up_` 围在外面——这正是旧 `QFileDialog::getOpenFileName` 的形态（原生模态也是嵌套循环）。
  风险与旧实现同形：拍定时器会在嵌套循环里照常跑（旧的原生模态里也在跑），单发定时器由上一拍续，不会叠。
  若 lead 更愿意让对话框异步化（调用立刻回来、路径随后落地），那就改了 `trigger` 的语义（菜单行不再等答案），属于规格改动，不在本票。
- D7 本票的验收（真窗口截图、关窗退出码 0）要两条算子：`screenshot` 与 `close_window`，它们住在 `interface_window.cpp`，而那个文件按 PLAN 归 08；
  `--picture` 只画视口的批次，画不出壳；控制端口也没有别的路（脚本只能发算子）。
  处置建议：02 建 `interface_window.cpp`，`register_the_window_calls()` 里恰好注册这两条（其余 0 条），08 接手这个文件补齐其余。
  这一条要 lead 裁决（见 §4 Q1）。
- D8 `dock_close` 的答案带 `closes_before/closes_after`（`ClosableDock::the_closes_of`）。Quick 里没有 QCloseEvent，没有这个计数器。
  处置建议：backend 记一个「显式关闭被按下过几次」的计数，关按钮与 `dock_close` 都经过它；数的身份与旧实现相同（「这一格被显式关过几次」），不是控件计数。08 决定这两格留不留。
- D9 CONTRACT §3 把 `expanded` 放进共享行模型。折叠状态在旧实现里是结构视图私有的（`folded_rows()`，刷新不替人展开）。
  处置：`expanded` 只有一份，住在 `RowsModel`（结构与时间两个视图都从它读），结构视图不再留第二份。
- D10 CONTRACT §5 没说 QML 场景还没建好时 `catch_up()` 怎么办。处置：catch_up 只写 backend 的属性与模型，所以任何时候都安全；`attach_window` 不参与刷新（已写进 §2.6）。
- D11 CONTRACT §8 的「缺省 1280x800 逻辑像素」与截图读数要分清：旧窗口在 200% 屏上 `resize(1280,800)` 得到的是 2560x1600 设备像素（基线截图即此）。
  截图对比是设备像素对设备像素，逻辑尺寸对逻辑尺寸，票面别混。

### 4. 需要 lead 裁决的（动手前）

- 问题1（D7）：`screenshot` 与 `close_window` 由 02 落进 `interface_window.cpp`，08 接手补齐其余——可以吗？不许的话，本票的截图与退出码只能用别的手段取，票面验收要改。
- 问题2（D3）：时间视图的过滤用代理模型（我按这个写）还是给时间视图第二份行表？04/05 要照同一个答案写。
- 问题3（D8）：`dock_close` 的 `closes_before/after` 两格保留（backend 计数）还是删掉？
- 问题4（端口循环）(`the_window_runs`，旧树在 window_gesture.cpp，PLAN 归 07) 由谁落：票 01 的 `main.cpp` 已经开窗并起端口吗？若没有，02 得把端口循环一并落下（否则本票开不了真窗口、也取不到截图），07 之后再把手势拆出去。

### 5. 落地与读数（写代码之后）

八条裁决按 `.dsh/scratch/gui-next/round2/CONTRACT.md` 末尾那一节落了；与本文档 §3 的不一致同源。

#### 5.1 新树里落下来的文件

- 壳与后端：`window.h/.cpp`（MainWindow：SessionHost、五个面板、菜单模型、命名表、catch_up、拍、端口循环与 errands/drain）、`qml/Main.qml`、`qml/PanelFrame.qml`、`qml/ShellMenuBar.qml`、六个面板 qml。
- 模型：`rows_model.h/.cpp`（identity 判等、逐格 dataChanged、rebuilds 计数）、`menu_model.h/.cpp`（一张表 + 四份过滤视图 + checked/enabled 两格）。
- 面板：`viewport.*`（QQuickItem 占位，方法表面照旧）、`structure_view.*`、`time_view.*`（含 TimeRowsFilter 与三档 RowFilter）、`properties_panel.*`（含 PropertiesModel 与七个纯函数）、`console_panel.*`。
- 搬进来的通用外壳：`action_table.*`、`language.*`、`platform.*`、`reading_text.*`、`catalog_check.*`、`selection_paint.h`、`key_widgets.*`、`file_dialogs.*`、`probes.*`、`smoke.*`、`picture_probe.*`、`call_entry.*`、`script_entry.*`、`interface_support.h/.cpp`、`interface_window.cpp`、`palette.h/.cpp`。
- `CMakeLists.txt` 加两处：`AUTOMOC ON`（这个 target 是树里唯一带 Q_PROPERTY/signals 的）、qml 用 glob 收进资源（`FILES ${MMDM_GUI_NEXT_QML}`）。01 那份 `find_package` 与便携构建 `return()` 一字未动。

#### 5.2 八条裁决的落点

- 1 `register_named(QString, QObject*)`；roster 一格 `{name, class, visible, width, height}`，QQuickItem 给宽高、Popup 只给 visible、宽高 0（Popup 没有控件几何）。
- 2 `TimeRowsFilter`（`QSortFilterProxyModel`）住在 TimeView 里，行源是同一份 `RowsModel`；换档与 `set_marked` 都走 `refilter()`（Qt 6.11 的 `begin/endFilterChange` 是 protected，包了一层）。
- 3 菜单行只有 `shortcutText`（今天为空，07 填），不用 `Action.shortcut`：键位只从 C++ 那一处进。
- 4 十二个颜色格见 §5.5。
- 5 `the_path_asked_for` 仍是同步签名：里面一个 `QEventLoop`，`accepted/rejected` 各退一次，答案取自对话框自己的 `result`（Accepted=1）与 `selectedFile`；`a_dialog_is_up_` 围在外面；offscreen 仍按名字拒绝。
- 6 `interface_window.cpp` 的 `register_the_window_calls()` 落了三条：`screenshot`、`close_window`（最终实现），外加 `dock_close`——见 §5.7 偏差一。
  `dock_close` 的**声明面逐字是旧表的**（summary、params 的 help、AnswerData 的 purpose 与九个字段），实现是本窗口的：
  返回 `AnswerWith<session::View>`（`answer.view() = view` 原样交回，不写它），于是写面回到 `['view']`；真正落笔的是收尾那一次
  `switch_panel`。「延后」与旧表的写面因此同时成立。
  `python .dsh/scratch/gui-next/api-compare.py build/mmdm_gui.exe build/mmdm_gui_next.exe`：
  `operators: old=114 new=75` / `missing in the new front end: 39` / `only in the new front end: 0` / `declared differently: 0`。
- 7 `dock_close` 的 `closes_before/after` 是「这个面板的关闭被要求过几次」：请求一进来 +1，延后那条路不再计数；`how` 恒为 `button`；`before/after` 是请求两侧的六格。等价：旧树数 `ClosableDock::closeEvent` 的次数，新树数同一次请求在 backend 的那一格。
- 8 `the_window_runs` 扩成 MainWindow + `TheWindowErrands` + `TheDrain`（端口在窗口自己那一轮转），07 只管键/指针与 window_gesture。

#### 5.3 命令与读数

```
mise run build                 -> build/mmdm_gui_next.exe（+ python3*.dll）
--smoke-test                   -> 18/18 键项全过；menus=4（条目 4/8/5/22/2 逐个核对）；
                                  catalog: menu.*=4 action.*=32 languages=en,zh gaps=0；top-level windows=1；
                                  size>0 on 11 of them；rc=0（offscreen）
--self-test                    -> Qt 6.11.2/6.11.2, platform=offscreen, window=320x200,
                                  label(visible=1)=276x12, top-level windows=1；rc=0
--api-json                     -> 75 条（01 的 72 + screenshot/close_window/dock_close）
mise run test --tier fast      -> 92/92 绿（#20261116T055006Z-fast-j8，exe-sha256=4c16e8f4…，stale=no）
mise run pack                  -> 绿：261 条目，37,855,801 字节，
                                  sha256=f62b8bcece4ba157a1bb04cb9771354cf71bfae3aeb93863582108f2e50ef223
```

七步脚本（票 01 那一份，本票加宽成走第 2、3 步；`--shot` 是本票加的一步，用窗口自己的 screenshot 算子）：

```
python .dsh/scratch/gui-next/round2/seven_steps.py build/mmdm_gui_next.exe windows \
    --shots .dsh/shots/02-shell --shot <abs>/.dsh/shots/02-shell/1-shell.png --steps 1,2,3
  STEP1 open 2.5s；STEP2 import_pmx ok；STEP3 select_bone ok（左足）；SHOT ok；EXITCODE: 0 (0x0)
python … seven_steps.py build/mmdm_gui_next.exe offscreen --shots .dsh/shots/02-offscreen --steps 1,2,3
  STEP1/2/3 ok；EXITCODE: 0 (0x0)
```

面板与关闭（`.dsh/scratch/gui-next/round2/panel_close.py`，真窗口、先拿锁、只用控制端口）：

```
console_on           switch_panel console=on；日志 before … console=off → now … console=on
close_inside_a_call  dock_close console → was_visible=true, closes 0→1, visible=true,
                     before 与 after 的六格都是 console=true（写等这一次作用域收尾）
shot_closed          作用域收尾后再抓一张：控制台不见了（3-console-closed.png）
close_again          dock_close console → was_visible=false, closes 1→2, before/after console=false
close_unknown        dock_close nowhere → ContextRefusedError，拒绝句点出四个名字
close_window         closed=true；EXITCODE: 0
```

缩放（`.dsh/scratch/gui-next/round2/window_resize.py`：按 pid 找窗口、只用 SetWindowPos 与窗口自己的截图，不动指针、
不合成点击）：1000x700 与 1280x800 各一张，两次都不崩；`EXITCODE: 0`。

标题与状态行（`.dsh/scratch/gui-next/round2/title_and_state.py`：标题用 GetWindowTextW 读顶层窗口那一个字符串，
状态行看窗口自己的截图）：

```
title_before    MikuMikuDream
add_model       ok（model 0）
title_after     MikuMikuDream *
state           dirty=true undo_depth=1 undo_cursor=1
shot            4-status-star.png：状态行 session: undo_depth=1 undo_cursor=1 physics=on preview=real-time
                candidate_poses=0（五格逐字与旧实现相同）
EXITCODE: 0
```

#### 5.4 截图与观感（界线 c 的第一次验收）

- `.dsh/shots/02-shell/1-shell.png`（2560x1600 设备像素 = 1280x800 逻辑像素）：导入 content-rich.pmx、选中「左足」
  之后的第一张真窗口。四个菜单、左结构树（选中行蓝底白字、主选中加粗）、中间视口占位 + 时间视图（播放/帧框/
  两格读数/三档过滤）、右属性面板、状态行五格与语言格，全都在。
- `.dsh/shots/02-shell/2-console.png`：控制台由 `switch_panel` 打开（标题「Python 控制台」、>>>、运行按钮）。
- `.dsh/shots/02-shell/3-console-closed.png`：延后关闭收尾之后的同一扇窗口，控制台不见了，三栏长回来。
- `.dsh/shots/02-shell/resized.png`、`restored.png`：1000x700 与 1280x800。
- `.dsh/shots/02-shell/4-status-star.png`：导入之后的那一窗，状态行五格从 0/0 走到 1/1（标题栏不在截图里，
  星号由上面 GetWindowTextW 的读数作证）。
- 与 `.dsh/scratch/gui-next/round2/baseline-old/1-imported.png` 并排：底色同为系统暗 Window (30,30,30)，面板与控件底
  同为 (45,45,45) 一档，分隔与标尺同为 Mid 的灰，选中行同为 0x334d80 蓝底白字，当前帧线仍取 Highlight、键菱形仍取
  Link。差别只在 1:1 明说不管的地方：文字度量与省略、行高、按钮圆角、面板标题栏的画法。
- 自己读图确认过：真窗口开得起来、三栏比例对、选中行是蓝的、状态行五格逐字与旧实现相同、控制台开了又关、
  缩到 1000x700 不裁剪不崩（时间视图的那一排控件改成了 Flow，窄窗换行而不是被切掉）。

#### 5.5 角色 → 用在哪（本票的十二格）

| backend 属性 | 角色 / 来源 | QML 里用在哪 |
|---|---|---|
| `colorWindow` | Window | 窗口底、各面板底、状态行底 |
| `colorWindowText` | WindowText | 时间视图两格读数与底部数据行、状态行文字、控制台提示符 |
| `colorText` | Text | 面板标题、结构视图行名与类型格、属性/帮助正文 |
| `colorMid` | Mid | 面板边框与内部分隔线、时间网格边、占位文字 |
| `colorLink` | Link | 留给键菱形（05） |
| `colorHighlight` | Highlight | 留给当前帧线与焦点框（05/07） |
| `colorHighlightedText` | HighlightedText | 留给选中行字色（与下一格同值） |
| `colorBase` | Base | 时间网格底、控制台/帮助正文底 |
| `colorAlternateBase` | AlternateBase | 留给时间视图隔行底色（05） |
| `colorSelectionMain` | selection_paint.h Main | 结构视图主选中行底 |
| `colorSelectionMember` | selection_paint.h Member | 同组其他选中行底 |
| `colorSelectionText` | selection_paint.h 字色 | 选中行字 |

QML 里没有一处十六进制颜色。

#### 5.6 §2.9 之外、实现中定下的形状变化

- `the_widget_named` 返回 `QObject*`；`viewport()` 从命名表取 `mmdm_viewport` 再 `qobject_cast<Viewport*>`（视口项由 QML 建，窗口不拥有它）。
- `put_the_pane_at` 改成发 `pane_requested(QString, int)`，由 Main.qml 写 SplitView 的 preferred 尺寸（版式归 QML）。
- `the_pane_extent` 的最小值暂取 0、上界取所在 SplitView 的长度（QML 的最小尺寸不是能从 C++ 读的一格）；边界语义留 08/09 收紧。
- `ConsolePanel::hand_the_typed_line_over` 改收 `QString`（旧实现自己读输入框；QML 先清框再交，次序与旧一致）。
- `TimeView` 多 `set_the_rows_model(RowsModel*)` 与 `Q_INVOKABLE submit_the_frame/play_pause_pressed/choose_the_filter`；`frame_text()` 由帧号拼出。
- `MainWindow` 的 QML 入口：`attach_window`、`register_named`、`menu_row_triggered`、`close_the_panel`、`console_line_entered`、`language_pressed`、`progress_cancel_pressed`（后两个接状态行的语言格与取消格）。
- `key_widgets` 的检查函数收 `MainWindow&`；`the_layout_holds` 换成 `parentItem()!=nullptr`。
- `the_status_text()` 的五格逐字与旧实现相同（`session: undo_depth=… undo_cursor=… physics=… preview=… candidate_poses=…`）。

#### 5.7 偏差与要 lead 裁决的两条

- 偏差一（裁决 6，已按 lead 的复核改回）：`interface_window.cpp` 落了**三条**，多的那条是 `dock_close`。理由：口深不为 0 时的
  延后关闭只能由「一次调用里按下的关闭」触发，而按关闭的只有 QML 按钮与 `dock_close`。第一版把声明面也按新树的词改了
  （summary/params/purpose 改成 "panel …close button"，写面掉了），api-compare 报 `declared differently: 1`；现在声明面逐字照旧表、
  实现返回 `AnswerWith<session::View>` 且原样交回那一个 view，两件事同时成立，`declared differently: 0`。
- 偏差二：`StatusBar` 在这个 Qt（6.11.2-with-quick）里不是 Quick Controls 的类型（各样式目录的 qmldir 里都没有），
  状态行因此是 `footer: Rectangle` + RowLayout 的自持项，`objectName` 与各格名字照旧。换回 StatusBar 只动 Main.qml 的 footer 一处。
- 三条没能由控制端口驱动（都不在本票的算子表里）：「空会话下在格子里打字」要 `window_focus`/`window_key`（07/08）；
  「视口里拖动」要 03 的画面与 07 的指针入口；「键位不进文本输入」要 07 的键表。真正的判据留给那两张票。

#### 5.8 留给下一票的接缝

- 三个 interface_* 仍是空注册；`beat_once` 在表里没有 `beat_viewport` 时跳过那次调用（注释写明理由），**票 05 一注册
  就自动开始走**。
- `StructureView` 的绘制、`TimeView` 的网格与行、`PropertiesPanel` 的格子都只有表面（能编译、能刷新、画出来是占位）。
- `TheDrain`/`TheWindowErrands` 在 window.cpp 里：端口是窗口自己的一轮，07 若要拆手势，只动 `the_window_runs`。

#### 5.9 明写的三笔欠账

- **「一次收尾一次刷新、钟不刷控件」目前只有读代码这一条证据。** 这条的读数是 `refresh_widgets` 的 `refreshes` 与
  `widgets.refreshes`，那两条算子还没注册（它们跟着 `interface_window.cpp` 的其余 19 条走票 08）。两处自动调用本身已经
  各自只有一处（`note_the_scope_closed` 与 `the_beat_arrived`），`refreshes_` 只过了重入守卫才 ++；但「一次作用域收尾
  只调一次」这句话要等 08 把计数读出来才算证明。
- **`the_pane_extent` 的最小值暂取 0。** QML 的最小尺寸不是能从 C++ 读到的一格，所以本票只判了「越界即 false」与
  「不可见即 false」，上界取所在 SplitView 的长度。真正的边界（两块共用一条长度、对面最小值决定上界）由票 09 的分隔条
  算子收紧，那时把最小值接回 SplitView 的 minimumWidth/minimumHeight。
- **`beat_once` 在没有 `beat_viewport` 的构建里跳过那次调用。** 钟一秒三十次，缺失的命令若每次都走门会变成三十行
  拒绝噪音；跳过是这一刻的事实（这一版还没有画面），票 05 一注册那条命令，钟就自动开始走，不必回改这一处。






> 号码注记（2026-11-18）：ADR 目录被重编成 0001–0034 一段连续号。本文里旧的 `0064`（两层各自怎么够到窗口）与 `0065`（窗口是投影不是副本）现在在 `docs/adr/0020-the-window-is-a-projection.md`；旧的 `0063`（批的名字）在 `0032`；旧的 `0066`（身份是 XXH3）在 `0014`。以 `docs/adr/summary.md` 为准。
