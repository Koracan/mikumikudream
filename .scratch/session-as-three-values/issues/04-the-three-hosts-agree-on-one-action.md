D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v04\.scratch\session-as-three-values\issues\04-the-three-hosts-agree-on-one-action.md
# 04: 三个宿主的「一个动作 → 一次调用」先统一

**What to build:** 界面动作、控制口分发、命令行今天各自把用户动作翻译成算子调用。先量这三条是否等价：同一个动作（打开、装载、指针、导航、选行、步进、播放）在三条路上的参数与收尾是否逐项相同。不等价先统一成一处，再谈搬家。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 一张对照表：每个动作在三条路上的参数、收尾与失败处理，逐项标出相同与不同
- [x] 不同的那些给出统一方案：一处第二个来源已删（动作表那一行的 path 参数），一处判据落地（430），两处形状改动留给票 14
- [x] 不新增转发函数、不新增一格状态
- [x] 读数：判据 430 自己印出来的那几行（见「读数」）

## 量到了什么

三条路只在**入口**分家，落地已经是一处：

- 界面动作 = `app_actions()` 那一张表（一行说：哪个菜单、落到哪个算子、每个参数从哪里来）+ 窗口把自己的门（菜单行、键位表、控件回调、鼠标）都交给 `OperatorDoor`。
- 控制口 = `run_script` → `ScriptInterpreter` → `mmdm` 模块的 `invoke_operator` → 同一个 `OperatorDoor`。
- 命令行 = `mmdm python <script.py>` → 同一个 `ScriptInterpreter`、同一个模块（只是自己那份临时会话，前台名是 `script`）。

所以「控制口 vs 命令行」逐字相同是**结构保证**（同一份代码、同一个模块），量出来也确实逐字相同；
不一样的只可能是界面动作那一侧，而它今天在七个动作里有五个已经落在同一个算子、同一份句子上。

## 对照表

记号：同 = 三条路一处；异 = 逐项写明。

| 动作 | 参数怎么来 | 调了哪几个算子 | 落地在哪一步 | 失败怎么处理 | 答案怎么回到调用者 |
| --- | --- | --- | --- | --- | --- |
| 打开工程 | 窗口：动作表那一行说这个 path 从 `OpenProject` 对话框来（这一格就是这次删掉的第二个来源），答案队列里没有就在**调用之前**拒绝、一个算子都不叫；另两条路由脚本点名 `path` | 同：`open_project` | 同：`AppSession::open_project` → 换一份工程层 | 异：窗口的拒绝是 `AppOutcome.status=refused`（不是算子的答案）；另两条路是拒绝异常 / rc=2 | 异形同句：窗口读出 `AppOutcome`（message = 算子那一句），控制口与命令行拿到同一个算子的答案（state + 那一句）；前台名各是各的 |
| 装载（模型 / 动作） | 同上（`OpenModel` / `OpenMotion` 各是那一行自己的一格） | 同：`add_model` / `open_motion` | 同：`session.add_model` / `session.open_motion` | 同上；"这一场景没有模型可挂动作"这一类是**算子的具名拒绝**，三条路同一句 | 同上 |
| 指针 / 拖拽 | 异：窗口交给它的是**一次指针事件**（相位、按钮、像素、修饰键），相位与"拖拽先要按下"的判定在窗口算子那一侧；脚本交给它的是**一个像素对** | 异名同一处：窗口 `gizmo_mouse` / `view_mouse`（每次事件一次调用），脚本 `pick`。窗口的左键按下最终也走到拾取那一步 | 同：选中集（`select_bone` 那一格）与手上那条拖拽（手势现场在宿主手上） | 异：窗口的具名拒绝说"这一拖没有按下"；脚本那一侧没有相位可拒 | 异：窗口答它自己的对象（相位 / 按钮 / 手势 / landed），脚本答会话状态 + 它自己那一句 |
| 视图导航 | 异：窗口收事件（按下 / 拖动 / 松开，锚点是控件自己记的上一个像素，增量在会话里算）；脚本收 `gesture` + 增量 | 异名同一处：窗口 `view_mouse` → `session.navigate_view`，脚本 `move_view` → `orbit_view` / `pan_view` / `zoom_view`；两条都落到 `apply_the_view_gesture` | 同：编辑相机（`attach` 之后是场景相机的候选） | 异：窗口的"没有按下就没有增量"、松开的收尾句都在 `navigate_view` 里；脚本那一侧只有像素为零这一条 | 同模板：量到的两句只差起始数（同一个增量给同一份相机）；`view_nav.phase/button` 窗口是 press/drag/release，脚本是 `-` |
| 选行 | 同：`row`（身份，不是位置）+ `mode` | 窗口多一跳：`structure_row`（控件那一层的门）→ 控件自己的回调 → `select_row`；真的点一下行只有 `select_row` 这一次。另两条路直接 `select_row` | 同：`session.select_row`（选中集） | 异：窗口多两条具名拒绝（活动现场没有画这一行；组行只折叠不改选中） | 同句：量到的两行逐字相同（内层那一份就是窗口那一份） |
| 步进 | 同：`frames`（菜单行那一格写死 `1`，方向键走同一行） | 同：`step_frame` | 同：`session.step_frame`（夹在首末帧之间） | 同 | 同句，三份逐字相同 |
| 播放 | 窗口：菜单行 / P 键 / 时间视图那个按钮都是 `play_pause`；`play(ticks)` 要一个正整数 | 窗口两条：`play_pause`（写会话那一格 + 刷控件）、`play`（一次调用里走 N 拍）；命令行**没有这个门** | 窗口：`the_project_->note_the_playback` + 时间视图；拍子是 `session.the_playback_walks_a_beat` | 窗口：手还按着的时候开播在门口拒绝（手势在现场）；命令行：`unknown operator: play_pause` | 窗口：它自己的对象（`playing` / `was_playing` / 控件那一帧）；命令行：没有 |

三条路的**答案形状**本来就不一样（窗口那一侧是 `AppOutcome` + 控件跟上，控制口是五格里的 result，
命令行是 rc + 它印出来的行），这不是要统一的东西：三个调用者是三种协议。要统一的是它们**读到的值**。

## 落地的两件事

先说一句这一票量出来的、比判据更有用的话：**控制口与命令行是同一份代码（同一个 `ScriptInterpreter`、同一个
`mmdm` 模块），它们逐字相同是结构保证，不需要判据**。所以没有一条臂去比这两条路之间的一致性；判据只把
窗口的门摆到算子自己的落地旁边，期望值来自声明。

一、动作表那一行现在是 path 参数的唯一来源。原先 `params_of_the_row` 里有一张按算子名认对话框的小表
（`if (command == "open_motion") … if (command == "open_project") …`，其余落到 `OpenModel`），它与动作表
里"这一行有一个 path 参数"说的是同一个事实的两半。现在这一格写在那一行自己身上
（`AppActionArg::dialog`，只有 `from == Path` 读它），窗口那一侧不再按名字认一遍。行为一个字节没变：
四行各要的 kind 与从前逐字相同。三份文件的 diff 是 `+7 / -12`（净 -5 行）：`app_session.h` +2、
`app_session.cpp` 4 处参数（+4 / -4）、`session_executor.cpp`（+1 / -8）。

二、判据 430（`tests/test_430_the_three_paths_leave_one_value.py`）把「一个动作在三条路上留下同一份值」变成
可复核的读数。它的**每一臂的期望值都来自声明**，不来自另一条路：

| 臂 | 期望值来源 | 判什么 |
| --- | --- | --- |
| 打开工程 | 动作表那一行（`open_project` + path 从 `OpenProject` 来，队列里放的就是那份路径） | 三条路各打开一次：`project_path` / `model_path` / 帧范围 / 骨数都兑现那一份 |
| 装载模型 | 同上（`add_model` + `OpenModel`） | 三条路各追加一次：场景一份、路径一份、帧 0 |
| 装载动作 | 同上（`open_motion` + `OpenMotion`）+ 资产的帧范围 | 三条路各装一次：动作路径一份、0..40、游标 0 |
| 步进 | 菜单行那一格写死的 `frames=1` 与开场（游标 0） | 三条路各一步都走到第 1 帧 |
| 选行 | `row` 那个身份自己的语法（`bone:1` 就是第 1 把骨）与资产里的骨名 | 三条路都选中同一把 |
| 视图导航 | 会话里唯一的落地（`apply_the_view_gesture`）：两条入口（事件门 / 手势门）读同一处 | 相机 `yaw` / `pitch` / `distance` / `pivot` 三条路一份（不判具体数） |
| 播放 | 动作表那一行（View 菜单落到 `play_pause`，它开播） | 窗口两条入口（菜单行 / 控制端口）都留下 `playing` |

件数：4 例（2 正控 + 2 反证），7 行动作（6 个动作 × 三条路 + 播放那一格 × 两条入口）；新增 4 例，0 例被删
（这一条是全新的判据）。

删掉过两处，各写一行它判什么、今天由什么保证：

- 指针那一臂（"窗口的左键按下与脚本的 pick 在 (4,4) 都没有拾到骨"）：两个宿主的视口与控制口画布不是同一对
  像素，那个像素对不是同一件事，删。今天"指针落在同一处"由会话里唯一的落地（选中集那一格）保证，由
  `test_160` / `test_220` 看着；"两条入口读同一处"这个形状由导航那一臂看着。
- 播放的"命令行没有这个门"那一半（`unknown operator: play_pause`）：那是"某个算子不存在"，票 14 会给命令行
  补上它的门，那时这一臂会咬合法改动，删。这一版"命令行没有播放的门"这件事写在票 14 的正文里。

第一版里还有一条"只断言两个手写 dict 不相等"的自证式反证，也删了（它什么也没判）。

## 读数

判据 430 这一跑（`mise run test --tier fast --no-build -j 5 --pattern test_430_the_three_paths_leave_one_value`）：

    4 passed, 0 failed, 0 errored, 0 skipped

它印出来的每一臂（三条路一份，取控制端口那一份作代表）：

    [R430] open project: from_project True, has_model True, instances 1, project_path '…/one-action.mmdm',
           model_path '…/single-joint-pendulum.pmx', bones 4, start_frame 0, end_frame 40, frame 0, cursor 0
    [R430] load model: instances 1, has_model True, has_motion False, model_path '…/single-joint-pendulum.pmx',
           bones 4, frame 0
    [R430] load motion: instances 1, has_motion True, motion_path '…/single-joint-pendulum.vmd', start_frame 0,
           end_frame 40, frame 0
    [R430] step: frame 1, cursor 1, start_frame 0, end_frame 40
    [R430] select a row: selected_bone 1, selected_bones ['支点'], selected_camera False
    [R430] navigate the view: editor_camera True / the same place: yaw 1, pitch 0.5, distance -45, pivot [0, 10, 0]
    [R430] the playback switch: the window's row True, the control port True

反证那一例里的三剂与播放那一剂（读数里的红，逐字）：

    [R430] step: the command line arm does not fulfil what that row declares: 'cursor' should be 1 and is 99
    [R430] navigate the view: 'yaw' is not one value at the one place it lands: control port 1, window 1,
           command line 3.5
    [R430] select a row: the window arm was never read
    [R430] the playback switch: the window arm left it False, and that row lands on play_pause, which switches it on

量的 before（票面前的探针，三条路各叫一次，只取句子）：

- 步进：控制口 `[OK] step_frame(1): the step went from frame 0 to frame 1)`；窗口 File/View 菜单那一行
  `[OK] step_frame(1): the step went from frame 0 to frame 1)`；命令行同一句。
- 选行：控制口 `[OK] selected bone #1 '支点' of model 0 …`；窗口 `structure_row` 同一句。
- 导航：窗口的 `view_mouse` 按下 + 拖动（(300,250) → (400,300)）`[OK] view navigation (orbit, middle button):
  yaw 1 -> 2, pitch 0.5 -> 0.99999994 (100, 50 pixels) …`；脚本 `move_view(orbit, 100, 50)`
  `[OK] view navigation (orbit, middle button): yaw 0 -> 1, pitch -0 -> 0.5 (100, 50 pixels) …` —— 同一份模板、
  同一个增量。

## 留给票 14 的两处形状问题

不是"两种写法"，是"一个类型站错了层"，所以这一票不动：

- 导航：`AppSession::navigate_view` 是会话面上唯一一个收界面事件类型（`ViewNavigationEvent`）的公开方法，
  它握着指针的相位规则（拖动必须先按下、松开收尾、左键不是导航），而它的唯一调用者是界面层的 `view_mouse`。
  形状对的样子是：宿主拿事件与相位，会话只拿"一次相机手势 + 增量"（`move_view` 已经是那一格）。要动的
  是一整个类型（`ViewNavigationEvent` / `ViewPointerPhase` / `view_navigation_gesture` 一族）从会话层搬到
  界面层，外加 `view_nav.phase/button` 这两格记录的所有者（产品的探针行 `[NAV]` 今天从
  `outcome.view_nav.phase` 读它们）。
- 播放：`playing` 是会话的一格，写它的却是一个只存在于界面层的算子，于是命令行根本没有这个门。形状对的
  样子是：开关本身是会话的算子（它写视图那一份），拍子仍旧是窗口的（钟是宿主事实）。这会改掉 `play_pause`
  答案里那一帧的来源（今天读控件），并把 `playback` 那条读数搬走。

## 受影响的判据

- 新判据 `test_430`：6 例（两条正控 + 四条反证），窗口预算两笔（`tests/window_ledger.py` 的两张表）原样绿。
- 动作表那四行（打开工程 / 装载模型 / 装载动作 / 导出烘焙）的 path 参数改读那一行自己的 kind：
  `test_59`（窗口接线，含打开工程那一行要的那份工程文件）、`test_124`（会话动作是算子）、`test_128`（一个模块
  与两个问人的算子）、`test_130`（退出时保存那一问）、`test_199`（能力表逐格点一遍）原样绿——它们要的
  kind 与从前逐字相同。
- 其余动作各自的判据原样绿：步进 `test_153` / `test_184`；选行 `test_202` / `test_204` / `test_396`；
  导航 `test_66` / `test_399` / `test_394`；指针 `test_160` / `test_220`；播放 `test_420`。

三样绿（原文）：

    [OK] build/mmdm.exe                                    （mise run build，ccache 63 miss）
    counts: cases=1493 passed=1493 failed=0 errored=0 skipped=0 unknown=0 => green   （tier=fast；主干 1489 + 这一条 4 例）
    counts: cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green     （tier=self-test）

没跑 `--tier full`：这一票的验收是上面三样（派单口径），整档留给收尾。
(End of file - total 140 lines)