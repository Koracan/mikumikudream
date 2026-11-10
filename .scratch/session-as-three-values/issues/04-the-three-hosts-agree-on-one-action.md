# 04: 三个宿主的「一个动作 → 一次调用」先统一

**What to build:** 界面动作、控制口分发、命令行今天各自把用户动作翻译成算子调用。先量这三条是否等价：同一个动作（打开、装载、指针、导航、选行、步进、播放）在三条路上的参数与收尾是否逐项相同。不等价先统一成一处，再谈搬家。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 一张对照表：每个动作在三条路上的参数、收尾与失败处理，逐项标出相同与不同
- [x] 不同的那些给出统一方案：动作表那一行的 path 参数（第二个来源）已删；两处形状改动留给票 14（理由见下）
- [x] 不新增转发函数、不新增一格状态
- [x] 读数：三条路各一次调用的对照（见「读数」）；这一票**不新增判据**（理由见「这一票为什么一条判据也不加」）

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

## 落地的一件事

动作表那一行现在是 path 参数的唯一来源。原先 `params_of_the_row` 里有一张按算子名认对话框的小表
（`if (command == "open_motion") … if (command == "open_project") …`，其余落到 `OpenModel`），它与动作表
里"这一行有一个 path 参数"说的是同一个事实的两半。现在这一格写在那一行自己身上
（`AppActionArg::dialog`，只有 `from == Path` 读它），窗口那一侧不再按名字认一遍。行为一个字节没变：
四行各要的 kind 与从前逐字相同。三份文件的 diff 是 `+7 / -12`（净 -5 行）：`app_session.h` +2、
`app_session.cpp` 4 处参数（+4 / -4）、`session_executor.cpp`（+1 / -8）。

这一格还是个**编译期**事实：改完之后"这一行要的 kind 是不是一个合法的 kind"由枚举保证，不再是运行期判据。

## 这一票为什么一条判据也不加

我写过一版 4 例的判据（`test_430`：六个动作在三条路上兑现声明、菜单行留下 `playing`、两条反证），审过之后
整条删掉了。逐例答"它拦的是哪件真实会出错的事，今天没有别的判据拦它吗"：

| 那一例 | 它拦什么 | 今天谁拦 | 判决 |
| --- | --- | --- | --- |
| 六个动作在三条路上兑现声明 | 某个动作在窗口上落成别的值 | 控制口那两路是同一份代码（结构保证，不该占件数）；窗口那一路 = "这一行的参数凑对了没有"，而凑参数的三族各有判据：开关族 `test_161` / `test_196` / `test_394`，路径族 `test_59`（打开工程那一行要的工程文件真被读进来）/ `test_130`（保存那一问），帧族 `test_153`；"点下去落的就是表里那个算子"由 `test_199` 判 | 删 |
| 菜单行留下 `playing=True` | 播放那一行没开播 | `test_199` 判那一行落到 `play_pause`；`test_201` / `test_276` 判 `play_pause` 让 `playing` 变真 | 删 |
| 两条反证 | 判据自己会叫 | 没有正控就不需要反证 | 删 |

剩下**唯一**没被别处拦的事实是"这一行的 kind 与它落的那条算子相配"（`open_project` 要 `OpenProject`、
`add_model` 要 `OpenModel` …）。它今天确实没有判据拦，但它**判不了**：

- 答案队列不认 kind（`FileDialogAnswers::next_answer` 只按顺序取），所以 kind 错了，那一行照样拿到答案、
  照样打开正确的文件——行为上看不出来；
- 它唯一的可见痕迹是对话框自己的标题与过滤器（要真窗口、要人去点）与 `report` 那一行（那一行的答案不带
  `notes`），后者产品自己也不交给调用者；
- 要在判据里判它，就得把"哪一行配哪个 kind"这张表**在判据里再抄一份**，那正是「两处要保持同步」；而换一种
  同样正确的写法（给 kind 换名并带版本）会让它红，它咬的是合法改动。

所以这一票不加判据。**这不是"没东西可判"，是"这件事今天只能靠看"**：它在 diff 里是四行枚举，审阅时一眼
可核；行为那一半（每一行打开/保存的是不是它该打开的那个文件）已经由上面那几条判据拦着。

## 读数

三条路各一次调用（探针：一扇离屏窗口 + 它的控制端口 + `mmdm python`，同一份开场、同一个动作）。量的
before（票面前）与 after（改完这一格之后）逐字相同——这一票没有改任何行为：

    [OK] step_frame(1): the step went from frame 0 to frame 1)                控制口
    [OK] step_frame(1): the step went from frame 0 to frame 1)                窗口的 View 菜单那一行
    [OK] step_frame(1): the step went from frame 0 to frame 1)                命令行

    [OK] selected bone #1 '支点' of model 0 …                                 控制口 select_row
    [OK] selected bone #1 '支点' of model 0 …                                 窗口 structure_row

    [OK] view navigation (orbit, middle button): yaw 1 -> 2, pitch 0.5 -> 0.99999994 (100, 50 pixels) …   窗口拖拽 (300,250)→(400,300)
    [OK] view navigation (orbit, middle button): yaw 0 -> 1, pitch -0 -> 0.5 (100, 50 pixels) …           脚本 move_view(orbit, 100, 50)

    [OK] play_pause: the playback runs (it was stopped; the cursor stands on frame 0)      控制口
    [OK] play_pause: the playback is stopped (it was running; the cursor stands on frame 1)  窗口的菜单行

最后两行是同一个算子被两条入口各按一次：一次开、一次停（开关类算子说目标不说变化量，两条入口都读同一格）。

四条 path 行在无答案队列下的具名拒绝（kind 就在句子里，这也是它唯一能被读到的场合）：

    [FAIL] file dialog (open-model): …        import PMX 那一行
    [FAIL] file dialog (open-motion): …       import VMD 那一行
    [FAIL] file dialog (open-project): …      open project 那一行
    [FAIL] file dialog (export-baked-vmd): …  export 那一行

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

- 这一票没有新增、修改或删除任何判据；三份产品文件的改动只把"哪一行配哪个 kind"从窗口那一侧搬进动作表，
  行为逐字不变。
- 动作表那四行（打开工程 / 装载模型 / 装载动作 / 导出烘焙）的 path 参数改读那一行自己的 kind：
  `test_59`（窗口接线，含打开工程那一行要的那份工程文件）、`test_124`（会话动作是算子）、`test_128`（一个模块
  与两个问人的算子）、`test_130`（退出时保存那一问）、`test_199`（能力表逐格点一遍）原样绿。
- 其余动作各自的判据原样绿：步进 `test_153` / `test_184`；选行 `test_202` / `test_204` / `test_396`；
  导航 `test_66` / `test_399` / `test_394`；指针 `test_160` / `test_220`；播放 `test_420` / `test_201`。

三样绿（原文，rebase 到 main 之后、工作树干净时）：

    [OK] build/mmdm.exe
    counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green   （tier=fast；主干 1489 + 这一条 0 例）
    counts: cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green     （tier=self-test）

没跑 `--tier full`：这一票的验收是上面三样（派单口径），整档留给收尾。
