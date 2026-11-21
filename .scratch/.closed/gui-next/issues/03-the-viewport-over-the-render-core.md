# 03: 视口：QQuickRhiItem 宿主与相机拖动

**What to build:** 视口换宿主不换引擎：复用第一轮已验证的 QQuickRhiItem 宿主与 ViewportRenderer，渲染核心一行不改；相机环绕、平移、缩放在 Quick 的输入事件上重挂，手感与旧界面一致。视口读回图与旧 exe 在同一帧同一相机下逐字节相同。

**Blocked by:** 02

**Status:** resolved

- [x] 新窗口把世界画出来，画面随帧、相机与显示选项变化
- [x] 环绕/平移/缩放的手感与旧界面一致（同一段手势脚本两套 GUI 各跑一遍，画面与读数一致）
- [x] 同一帧同一相机下视口读回图逐字节相同（一次性验收，读数进票面）
- [x] 渲染核心那几处文件在本票里没有差异
- [x] 七步脚本的「拖帧」一步能跑通并把画面截下来
- [x] 票面含「有意为之 / 框架机械工作」清单

## Comments

### 1. 交付

分支 gui-next/03-the-viewport-over-the-render-core，工作树 .dsh/wt/r2/g03（父 2fd6c142）。三条提交：功能的（视口宿主 + 9 条算子 + beat_viewport + --canvas）、壳的分隔条修复、票面。

改动的文件（本票的边界 + 四处报备过的越界）：

| 文件 | 性质 |
|---|---|
| src/gui_next/viewport.h / viewport.cpp | 本票正文：QQuickItem 占位换成 QQuickRhiItem + ViewportRenderer |
| src/gui_next/interface_viewport.cpp | 9 条算子逐条搬回 + beat_viewport |
| src/gui_next/qml/Main.qml | 分隔条（壳的缺陷；lead 裁决把这一份划给本票） |
| src/gui_next/main.cpp | --picture 的可选 --canvas WxH（lead 裁决） |
| src/gui_next/picture_probe.h / picture_probe.cpp | 同上：把一个画布交给视口项，--picture 在它上面落字节 |
| src/gui_next/interface_support.cpp | the_canvas_of_the_window 改问视口项（一处事实一处来源，见 §8） |
| .dsh/scratch/gui-next/round2/pictures.py | 加一个可选的第三个参数（画布）；不给时行为不变 |
| .dsh/scratch/gui-next/round2/seven_steps.py | 把第 4 步（拖帧）接进 WALKED |
| .dsh/scratch/gui-next/round2/g03-gestures.py、g03-switches.py、g03-repeat.py、g03-grab.py、g03-rd.py | 我的读数脚本（只加文件） |

### 2. 像素：同一块画布上才是可比的字节

画布是调用者的数（ADR 0064），不是会话的一格，也不是产品里的常量：

    python .dsh/scratch/gui-next/round2/pictures.py build/mmdm_gui_next.exe <目录> 756x543

--canvas 756x543 是旧 exe 在 offscreen、1280x800 下自己落到的那块画布（旧 QWidget 版式的产物）。

| 例 | 新 exe --canvas 756x543 | pics-old / 旧 exe | 结论 |
|---|---|---|---|
| empty | 7e45e55a100c46d6dc4408f715aa05228283a73896e3ff5fec783780b3b18af7，1,232,225 B，756x543 | 同左 | 逐字节相同 |
| posed（add_model / open_motion / set_frame 12） | 8ad0c1cb2379595a40c4d65d02e2713982223a48651cccf62d8a896b6977a1a8，1,232,225 B | 同左 | 逐字节相同 |
| posed + select_bone 1（gizmo 画出来） | a52bdabd04da7f91781620a80781498f896c2b086cc4c0c61be6207dabfafd67 | 同左（同一段调用在旧 exe 上现跑） | 逐字节相同 |

第三行是这一票最硬的一条：手柄线要落在同一像素上，才算「同一批、同一相机、同一画布」。

四个显示开关，同一段调用（add_model / open_motion / set_frame 12 / select_bone 1 / render_display ...），两套 exe 并排：

| 开关 | 新 exe | 旧 exe |
|---|---|---|
| 全开 | a52bdabd… | a52bdabd… |
| gizmo=off | 8ad0c1cb… | 8ad0c1cb… |
| grid=off | c1d254fe579433175a3b1eec641b0e4c4c29bd578b2e21309c3d0d74db9eadb9 | 同左 |
| axes=off | 04a170e483076791d31442ce0501b0f53d6a9ae4eccbc466c1a7c989fd544758 | 同左 |
| overlay=off | a52bdabd…（与全开同字节） | 同左（也同字节） |

overlay 这一格两套 exe 都不改变字节：这个场景里装配出来的骨骼叠加层没有可画的东西。两套 exe 在这件事上一模一样，所以它是场景的事实，不是本票的缺口；格子确实被写进视图（答案的 log 逐字给出 overlay=on/off）。

活画布（不给 --canvas 时）由 QML 版式决定，不属于逐字节承诺：修好分隔条之后是 716x540（修之前 716x144，见 §3），empty 一例 bdf26d4d8273f8fc9235b46f9fcf9efcb4c12b1493c5b0ea5b34a1f97bb23e85，1,160,613 B。旧 exe 的活画布是 756x543（offscreen）/ 702x529（真窗口、200%），差的就是版式，那是规格里明说「不承诺」的那一条。

### 3. 分隔条：一个壳的缺陷，本票修（lead 裁决把 Main.qml 划给本票）

现象：Main.qml 的 place_the_divider() 在第一次 onHeightChanged（那时 theMiddle.height 还是 200）就把 the_divider_is_placed 置真并按 72/28 摆了一次；窗口长到 750 之后再没摆过，视口只剩 716x144 的一条带子。旧树的等价物是 QSplitter 的 stretch factor：窗口变大时它自己按 72/28 重分，所以旧窗口不会这样。

规则（写进 Main.qml）：

- 只要分隔条还没被人拿过，每次 height 变化都按 72/28 重新按比例摆（place_the_divider()）；
- 人拿过之后（the_divider_was_taken：SplitHandle.onPressedChanged 里按下那一刻置真；或者 divider 算子 pane_requested 到 viewport/timeline）就不再自动重摆，绝对值是人的选择；
- 复位入口 the_divider_goes_back_to_its_default()（清那一格 + 重摆）留给票 09 的 divider 复位去接。

证据：修前 --picture 给 716x144，修后 716x540；真窗口截图 .dsh/scratch/gui-next/round2/verify-g03-seven/viewport.png 里视口占中央的大部分（72/28）。

### 4. 手势读数（真窗口，两套 GUI 同一段脚本）

    python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
      python .dsh/scratch/gui-next/round2/g03-gestures.py build/mmdm_gui.exe build/mmdm_gui_next.exe <目录>

脚本：import → open_motion → set_frame 12 → view_mouse 中键 press / move / move+shift / release / wheel(2) / wheel(-1) → 四个 render_display → viewport_ledger → close_window。每个 exe 一扇真窗口，控制端口驱动，不移动桌面指针、不合成点击、按 PID 关。

读数（.dsh/scratch/gui-next/round2/verify-g03-gestures/gestures.log）：

    [walk] old exit_code=0
    [walk] new exit_code=0
    press same / move same / move_shift same / release same / wheel_in same / wheel_out same
    gesture answers word for word: 6/6

六条 view_mouse 的答案（含 shift 平移那条，它要画布高度）逐字相同。截图并排：verify-g03-gestures/old-before.png 与 new-before.png，以及四个开关各一张。

viewport_ledger 里两处必然不同的格子，写在这里以免被当成差：picture_pixels 是渲染目标的对数（旧 1404x1058、新 1432x1080，差的是版式），beats / beats_due / cost_* 是时钟与机器速度。其余（picture、frame、instances、draws、drawn、draw_failure、mouse_tracking、device_pixel_ratio）两套一致。

### 5. render_display 四个开关在真窗口里改变画面

    python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
      python .dsh/scratch/gui-next/round2/g03-switches.py build/mmdm_gui_next.exe <目录> new

每个开关一张整窗截图（screenshot 算子）与一张视口自己的读回图（viewport_picture_shot）；offscreen 那一条逐字节的表在 §2（两套 exe 四个开关全对）。

真窗口里取到的四张整窗截图（同一段脚本，每次都从空会话起：import + select_bone 1 + set_frame 12，再逐个关掉开关）：

| 开关 | 新 exe 整窗截图 sha256（前 12） |
|---|---|
| 全开 | 71a7472917f6 |
| gizmo=off | 5094285fedb0 |
| grid=off | 3f313dffd287 |
| axes=off | 547d8402ca88 |

四张互不相同：视口里的网格、坐标轴与手柄确实跟着开关变。旧 exe 同一段脚本（old-switches.json）：全开 cdac354d41d8、gizmo=off 5688bf850ddf、grid=off fc18005cbe9f、axes=off 6f5d83bd65b8、overlay=off 与 axes=off 同字节。

### 6. 算子表与整档

- api-compare.py build/mmdm_gui.exe build/mmdm_gui_next.exe：operators: old=114 new=85、only in the new front end: 0、declared differently: 0、missing in the new front end: 29。本票交的 10 条（viewport_picture_shot、viewport_ledger、camera_gizmo、pixel_of、view_mouse、gizmo_mouse、viewport_pointer、viewport_key、properties_field、beat_viewport）名字、参数、写面、判词逐字照旧树（beat_viewport 从 interface_time.cpp 搬来，见 §8）。
- 渲染核心没有差异：git diff main -- src/gpu_render 为空（0 行）。
- mise run build 绿。
- mise run test --tier fast --no-build -j 4：counts: cases=92 passed=92 failed=0 errored=0 skipped=0 unknown=0 => green。
- mise run pack 绿：261 entries, 37855800 bytes, sha256=f9dac37a8aba80121f69d222506d43936cc5b94acda0d7d2f7a74dcf3478dc5f（新 exe 不进包，产品仍是 mmdm_gui.exe）。
- 七步脚本（七步里属于视口的第 4 步「拖帧」已接进 WALKED）：
  python .dsh/scratch/gui-next/round2/seven_steps.py build/mmdm_gui_next.exe windows --shots <目录> --steps 1,2,3,4 --shot <目录>/viewport.png
  → STEP1..STEP4 全 ok、EXITCODE: 0 (0x0)；截图 verify-g03-seven/viewport.png（2520x1600 设备像素，
  sha256 a351bc8add5d4d581e70114953f50ba180c464d54154e73c1b36ca8858bae0c1），画面里网格、坐标轴与选中骨的手柄都在。

### 7. 逐行通读：有意为之 / 框架机械工作

#### 7.1 src/gui/viewport.h（130 行）+ viewport.cpp（377 行）

- V1 h L20-28 PointerEvent（phase / button / x / y / steps / shift / ctrl）→ 保留逐字：相位名、按钮名与滚轮刻度是界线 b 的读数面。
- V2 h L36 类 = QRhiWidget → 变 QQuickRhiItem（只换宿主：同一批字节、同一台设备、同一个 RenderCore）。
- V3 h L41-52 set_pointer_callback / take_the_batch / holds_the_batch → 后两条逐字保留；回调不复刻（见 V24 与 §8）。
- V4 h L54-61 Report（ok / frames / pixels / failure）→ 保留逐字（四个格子与读数名不变）。
- V5 h L66-73 BeatCost 与 beat_cost() / beat_rounds() → 保留；跨线程读改成带锁拷贝（绘制在场景图的线程上）。
- V6 h L75-79 report()、last_picture / last_frame / last_instances / handovers / pointer_events / last_pointer / scene() → 保留（report() 同上改成带锁拷贝）。
- V7 h L86 the_frame_of_the_batch() → 保留（一批字节 → 绘制帧；--picture 走的就是这一条）。
- V8 h L88-95 initialize / render / releaseResources（QRhiWidget 的三个虚函数）→ 变：QQuickRhiItemRenderer 的 initialize / synchronize / render（Quick 把设备的东西放在 renderer 对象里；等价：设备一处、每回合交接一次）。
- V9 h L97-127 私有：reset_resources / build_resources / upload_the_batch / the_pixels / the_device_ratio / hand_over + 成员 → the_pixels 保留（有目标用目标的对数，否则逻辑对×像素比）；the_device_ratio 变（§8）；其余搬进 ViewportRenderer。
- V10 cpp L22-31 a_button_name → 保留（none / left / right / middle 四个名字）。
- V11 cpp L34-36 the_clear_colour → 保留（读 cpu 渲染器那一份常量：窗口里的底色与写出的文件同一层）。
- V12 cpp L38-57 the_wire_of / the_handle_wire_of → 保留；比例参数的来源变了（§8）。
- V13 cpp L61-72 构造（setApi(Direct3D11)、objectName、最小 64x64、StrongFocus、MouseTracking）→ 变：设备由场景图自己选（没有 setApi）；objectName 由 QML 给；setImplicitSize(64,64)、setActiveFocusOnTab(true)、setAcceptHoverEvents(true) 与旧的三条一一对应。
- V14 cpp L74 析构 = default → 保留。
- V15 cpp L77-96 take_the_batch（未装配时把理由留在报告里、标脏、update()）→ 保留；resources_dirty_ 换成回合编号 batch_serial_（等价：只有交过新批的那一回合才上传）。
- V16 cpp L98-101 holds_the_batch → 保留逐字（键 + 画布对数一起比）。
- V17 cpp L103-110 the_pixels → 保留；目标的对数由绘制线程写进两个原子格再读（那台目标属于别的线程）。
- V18 cpp L112-118 the_device_ratio → 变：比例是「目标像素 / 画布像素」（§8）。
- V19 cpp L122-171 the_frame_of_the_batch（顶点、蒙皮属性、形态偏移、骨矩阵、形变权重、索引流、材质段、贴图表、世界线、手柄线、骨骼叠加层）→ 保留逐字，抽成 the_frame_at(pair)，同一份代码供「窗口那一帧」与「文件那一帧」。
- V20 cpp L173-202 reset_resources / build_resources / upload_the_batch → 保留（搬进 ViewportRenderer；uploaded_batch_ 记住传上去的是第几号批：贴图因此跨帧活着，不每拍重解重传）。
- V21 cpp L204-235 initialize → 变：设备层只在设备或目标真的换了时建（幂等），并且不在这里上传任何东西；形状的账与那条死锁见 §11。
- V22 cpp L237-244 releaseResources → 保留（报告与目标对数一起清，句子逐字）。
- V23 cpp L247-303 render → 保留（无设备 / 无目标 / 0x0 三种拒绝句逐字；设备或目标换了就重建；有脏批才上传；画；三笔计时 + 相位账）。相位账那三笔从绘制线程排队回 GUI 线程（旧版在同一线程上直接写）。上传只在这一处（§11）。
- V24 cpp L305-310 hand_over → 变：不再调回调，直接把这一个 PointerEvent 交给本跑窗口的 the_pointer_arrived（§8）。
- V25 cpp L312-374 四个鼠标与滚轮处理 → 保留逐字（相位、按钮、坐标、shift / ctrl、angleDelta/120；press 拿焦点并 grabMouse，release ungrabMouse）；新增 hoverMoveEvent：旧控件的 MouseTracking 在 Quick 里就是 acceptHoverEvents + 这个函数，g / r 拖动跟随指针那一条靠它。
- V26（新增，无对应旧行）构造里不再 setObjectName：名字是 QML 的 objectName，一处事实一处来源。


#### 7.2 src/gui/interface_viewport.cpp（1037 行）

- I1 L33-54 the_handle_along_the_axis → 保留逐字。
- I2 L56-64 the_selection_turns_around_a_fixed_axis → 保留逐字。
- I3 L66-78 a_component_of_the_pose → 保留逐字。
- I4 L80-98 the_size_of / kTheShortestRotation / ThePoseHeld / the_cell_number → 保留逐字。
- I5 L101-157 the_pose_candidate_held → 保留逐字（界线 d 的语义原样：打字即预览、固定轴在打字期间投影、确认才单位化）；格子语义的复核与修正是票 06 的活，本票一行没改。
- I6 L159-205 the_projection_kept_nothing / the_projection_cells / the_rotation_cells / the_projection_line / show_the_confirmed_pose → 保留逐字。
- I7 L207-269 the_navigation_answered（自由相机与挂相机两条路、读数键逐字）→ 保留逐字。
- I8 L277-307 viewport_picture_shot → 声明逐字；实现变：旧的是控件自己的 grabFramebuffer()，Quick 的项没有那个门，所以取一次整窗 grab 并按项在场景里的矩形裁下来（同一张画面，同一台设备，不另开一张目标）。拒绝句逐字保留。
- I9 L309-374 viewport_ledger（19 格）→ 保留逐字；三处形状变化见 §8（report / beat_cost 拷贝、device_pixel_ratio 从窗口读、mouse_tracking 读 acceptHoverEvents()）。
- I10 L376-412 camera_gizmo → 保留逐字（它走 window->call("handles", {width,height})，画布同一处来源）。
- I11 L414-470 pixel_of → 保留逐字。
- I12 L472-584 view_mouse → 保留逐字（相位 / 按钮 / 滚轮 / 锚点 / 拒绝句）。
- I13 L586-678 gizmo_mouse → 保留逐字。
- I14 L680-763 viewport_pointer → 保留（mapToGlobal 换成 QPointF 重载：项没有 QPoint 的那一个）。
- I15 L765-889 viewport_key → 保留逐字（按键语义由票 07 复核，本票照搬）。
- I16 L891-1033 properties_field → 保留逐字（格子语义由票 06 复核，本票照搬）。
- I17（新增）beat_viewport：从 src/gui/interface_time.cpp L329-438 逐行搬来（名字、摘要、11 格 AnswerData、走拍 / 世界推进 / 闸门键 / 装配 / 手柄线 / take_the_batch / 读数逐字）。唯一变了的是画布那一对数从哪里读：旧版 the_canvas_of_the_window()（窗口算）→ 现在 viewport->the_canvas()（项答，§8），拒绝句逐字保留。

#### 7.3 src/gui/window.cpp 里属于视口的那几处

- W-V1 L121-128 the_viewport_site（控件逻辑尺寸）→ 旧版答的是逻辑对；本票没有改 window.cpp（02 的文件），视口层改问项（§8 / §9），这一处作为转交写在 §9。
- W-V2 L1206-1250 the_pointer_arrived（相位与按钮 → 算子名、gizmo 的 move / release 无拖动就丢、参数逐条拼）→ 02 已经逐字落进新树，本票只负责让 PointerEvent 走到它（V24）。
- W-V3 L1267-1310 the_beat_arrived / beat_once（绝对网格、丢拍、一拍只调 beat_viewport 加挪播放头）→ 02 已落；本票把 beat_viewport 注册上，于是钟的那一拍真的装配并交接（beat_once 里「没有这条名就跳过」那一段从此走真路）。
- W-V4 L1320-1329 place_the_default_divider（首帧按 72/28 摆一次 + resizeEvent 再摆）→ 变：Main.qml 的 place_the_divider，规则见 §3。

#### 7.4 第一轮已经验证过的宿主：复用而不是重写

ViewportRenderer、批次交接、batch_serial_、目标对数的原子格、相位账的排队回投、synchronize() 里的交接计时、指针事件到 PointerEvent 的映射，全部照 gui-next/rewrite 那一版搬来（include 前缀改回 gui_next/）。这一票在它上面加了三样：the_canvas()（画布由谁答，§8）、the_frame_of_the_picture()（文件那一帧的对数）、--canvas 那条路。

### 8. 形状变了的四处，等价在哪里

1. 指针的座位（V24）：旧树的座位在 MainWindow 的构造里（viewport_->set_pointer_callback([this]{ the_pointer_arrived })）；新树的项是 QML 造的、窗口后来才认它，所以座位移进项里：Viewport::hand_over 直接取 the_window_of_this_run() 并调 the_pointer_arrived。等价：一个 PointerEvent 仍然只走一次 the_pointer_arrived，那一个函数一行没动；删掉的是回调那一层（没有人设它的死接口）。票 07 若要把它搬回 window.cpp，落点是同一个函数。
2. 跨线程的读数（V5 / V6 / V17 / V23）：QRhiWidget 的 render() 与 GUI 线程是同一线程；QQuickRhiItem 的 render() 在场景图的绘制线程上。所以报告与计时改成「写的人加锁、读的人拷贝」，目标对数用两个原子格发布。等价：viewport_ledger 的 19 格语义不变（读到的永远是最近一个画完的回合）。
3. 画布是谁答的（I17 / V18）：旧树 the_viewport_site() 答控件逻辑对，手柄线与拾取都按逻辑像素摆，视口绘制时再乘像素比。新树 02 版 the_viewport_site() 答的是设备对（宽×DPR），与指针事件（逻辑像素）不在一个空间，于是 200% 屏上手柄会被画到 2 倍处（本票实测真窗口里 gizmo 整圈跑到画面外；offscreen 一例也因此与旧 exe 差 5.6%）。处置：视口层立一条 Viewport::the_canvas()（画布 = 项的逻辑对；一跑若点了画布，就是点的那一对），the_canvas_of_the_window() 改问它，手柄线的比例改成「目标像素 / 画布像素」。等价：与旧树的空间关系逐条相同，实测四个显示开关的字节与旧 exe 完全一致（§2）。
4. --picture 的画布（新增）：产品里没有 756x543 这个常量；--canvas WxH 是调用者的数，缺省仍是项自己的对数。

### 9. 转交 / 未决

- MainWindow::the_viewport_site()（window.cpp，02 的文件）仍答设备对，与 Viewport::the_canvas() 是同一个事实的两处写法。本票按 discipline 没有动 window.cpp；建议票 08 / 09 把它改成 viewport()->the_canvas()（一行），让控制端报的也是这一对数。
- beat_viewport 归本票（lead 裁决，票 05 已对齐：05 不在 interface_time.cpp 注册这一条）。
- 分隔条的复位（divider 算子的「回到缺省」）留给票 09：Main.qml 里已经有 the_divider_goes_back_to_its_default()。
- viewport_picture_shot 的读法：整窗 grab 裁到项。这项读数当初被那条偶发挂起污染过，根因与修见 §11：现在同一段脚本 8/8 轮全部应答。


### 10. 一次真窗口挂起（已被 §11 定位并修掉，这一节留作当时的读数）

新窗口上把小段脚本连续跑时，出现过三次 180 s 无应答：\`.dsh/scratch/gui-next/round2/verify-g03-switches/new.log\`
（三段 traceback）里分别是「render_display 之后紧接 viewport_picture_shot」两次、「第四次 render_display 本身」一次。
同一段脚本在旧 exe 上跑完（\`old-switches.json\`）。单独复现的脚本（\`g03-rd.py\`、\`g03-grab.py\`：render_display 与两种
grab 交替 2–3 轮）每次都在 0.1–0.4 s 内应答，复现不出来。两种 grab 都走 \`QQuickWindow::grabWindow()\`（02 的
\`screenshot\` 与本票的 \`viewport_picture_shot\`），所以这条读数是壳那一层的稳定性，记在这里交给 02/10 去盯；
本票的四条验收各自用少于三张 grab（§2 一条 grab 都不用）。


### 11. 这条死锁是什么、怎么证的、修在哪

**现象**：真窗口里偶发永久无应答（GUI 线程停在场景图同步等渲染线程，渲染线程停在条件变量等 GUI 线程），
`hang_rate.py` 在 02 的壳上 0/4、在旧 exe 上 0/5，在本票的第一版上 5/5。

**根因一：`initialize()` 不是「每台设备一次」，是「每一帧一次」。**
Qt 的 `QQuickRhiItemNode::sync()` 在每次同步里都调 `m_renderer->initialize(cb)`（源码里无条件），
而 `QRhiWidget::initialize()` 只在设备/目标重建时调。第一版照 `QRhiWidget` 的契约写，于是每一帧：

1. `reset_resources()` 把整层设备资源（管线、采样器、贴图表）删掉；
2. `core_.prepare()` 重新建着色器与管线；
3. 顺手把手上那一批 `core_.upload()` 记进这一帧的命令缓冲。

读数（`MMDM_DEBUG_VIEWPORT=1` 的临时探针，已删）：40 次 `render` 配 40 次 `initialize`；挂之前那两次调用正好
1.01 s / 1.02 s —— 每帧重建管线就是那个 1 s。修后同一条脚本每次调用 0.06–0.13 s。

**根因二（致命的那一半）：在场景图的同步里记上传。**
`core_.upload()` 做的是 `graphics->nextResourceUpdateBatch()` + `cb->resourceUpdate(batch)`，而 `cb` 是渲染线程
正在记的那一帧的命令缓冲。GUI 线程每帧从 `initialize()` 里记一次、渲染线程再从 `render()` 里记一次，两边就握在
了一起（在这台机器上有时表现为挂住，有时表现为进程直接被结束）。

**2x2 的读数**（每格都是真窗口 + `hang_rate.py`，同一份 exe 上用两个临时环境开关切换形状）：

| `initialize()` 的形状 | 同步里记上传 | 结果 |
|---|---|---|
| 每帧 prepare + 每帧上传（第一版 = a81416e1） | 是 | lead 的读数 5/5 挂；我这里 2 轮里 1 次进程被结束 |
| 每帧 prepare，同步里不上传 | 否 | 0/3 |
| 每设备 prepare 一次，同步里上传 | 是 | 0/3 |
| 每设备 prepare 一次，同步里不上传（本票的修） | 否 | **0/8** |

**修在哪**（全部在 `src/gui_next/viewport.cpp`；渲染核心一行不改，`prepare`/`upload`/`draw` 的调用姿势不变）：

- `ViewportRenderer::initialize()` 变成幂等：`core_.prepared_for(graphics, target)` 成立就直接返回，只有设备或
  目标真的换了才 `reset_resources()` + `prepare()`；`initialize()` 从此不记任何上传。
- `synchronize()` 只在批号变了或画布对数变了时才把批次翻成绘制帧（第一版每帧都翻），于是 GUI 线程的同步段里
  没有分配、也没有设备动作。
- 上传只留在 `render()`（渲染线程）那一处：`batch_ != uploaded_batch_` 才 `upload_the_batch()`。

**验收读数（这一版）**：

    python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
      python .dsh/scratch/gui-next/round2/hang_rate.py <exe> 8 3 03fixed
    => 8/8 轮全部应答（每轮 26 个调用），0/8 挂

- `pictures.py <exe> <dir> 756x543`：empty `7e45e55a…`、posed `8ad0c1cb…`，两例 1,232,225 B 与基线逐字节相同。
- 七步 1,2,3,4,7 全 ok，`EXITCODE: 0 (0x0)`；截图 `verify-g03-seven/viewport.png`。
- 快档 92/92；`api-compare` 仍然 `only in the new front end: 0` / `declared differently: 0`。

> 号码注记（2026-11-18）：ADR 目录被重编成 0001–0034 一段连续号。本文里旧的 `0064`（两层各自怎么够到窗口）与 `0065`（窗口是投影不是副本）现在在 `docs/adr/0020-the-window-is-a-projection.md`；旧的 `0063`（批的名字）在 `0032`；旧的 `0066`（身份是 XXH3）在 `0014`。以 `docs/adr/summary.md` 为准。
