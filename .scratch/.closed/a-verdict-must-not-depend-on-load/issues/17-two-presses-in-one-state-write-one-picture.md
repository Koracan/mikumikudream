# 17: 同一状态下两次快门必须逐字节相同 —— 现在它**偶发**不同

**What happened（用户自己跑的一趟快档，红）**：`build/test-results/20261017T022608Z-fast-j8.jsonl`（头部：`@dd14caa1`、`dirty=no`、`stale=no`、`cpus=14`；`cases=2800 passed=2798 failed=2`），两条都红在 `tests/test_110_first_press_shows_the_session.py`：

- `test_the_first_press_after_a_cursor_move_writes_the_sessions_own_state`：*the first press after the cursor moved to frame 40: the two files on disk differ as well (5f2280… vs 098f18…)*
- `test_a_first_press_that_photographs_an_unhanded_window_turns_that_criterion_red`：*the control arm is red to begin with: […] the first picture is not the session's state as it stands now*

**现场读数**（那一份 `.txt` 孪生里 `[T110]` 那几行；下面的 JSON 片段里引号我写成单引号）：

```
[T110] press at-40-first.png  reported sha256=5f228070… bytes=80058 1345x800; on disk sha256=5f228070… (80058 bytes)
[T110] press at-40-second.png reported sha256=098f1853… bytes=80093 1345x800; on disk sha256=098f1853… (80093 bytes)
[T110] press at-0-first.png   reported sha256=c023e589… bytes=76848 1345x800; on disk sha256=c023e589… (76848 bytes)
[T110] press at-0-second.png  reported sha256=c023e589… bytes=76848 1345x800; on disk sha256=c023e589… (76848 bytes)
[T110]   viewport before the first press: {… 'frame': 0, 'identity': '', 'instances': 0}   <- 窗口那时手上什么都没有
[T110]   viewport after the first press:  {… 'frame': 40, 'identity': 'frame:40/start:0/…', 'instances': 1}
[T110] cursor -> frame 40  session says frame=40 end_frame=40; handovers 1 -> 2 -> 3
```

⇒ **frame 40 上两次快门差了 35 字节**；frame 0 上两次逐字节相同。两次报告里的会话状态（帧号、几何、handovers 的走向）都一致 —— 差的是**像素**。

**我（lead）复现的全部尝试都是绿的**，所以这是一条**偶发**：模块单跑 3 趟（8/0 各一次）、8 个 CPU 忙进程压着再跑 2 趟、整趟快档（j8，2800/0）1 趟 —— 全绿，且我这几趟的 at-40 两次快门逐字节相同。

**但我抓到一处与用户那一趟不同的量**：**他那趟的照片是 `1345x800`，我这边的都是 `1280x800`**。快门的尺寸跟着窗口走（那条命令只给 `path=`），所以那一趟**窗口的几何**与我这边的不同 —— 65 px 之差只可能来自窗口里某个**更宽的控件**（Qt 的布局会为一段更长/更短的文字把窗口撑开）。这条线索值得先查：那扇窗里有没有会随状态变化的文字 / 滑杆 / 行高。

**机制上已经排除/收窄的**：`src/gui/screenshot.cpp` 的 `capture_screenshot` 是 `window.grab()`（**整棵控件树同步渲染** ⇒ 遮挡、DWM、别的窗口都解释不了）+ 必要时 `image.scaled(..., SmoothTransformation)`（抓到的尺寸 ≠ 请求尺寸时才重采样）+ PNG。也就是说：两次不同的字节只可能来自**控件树在那两个时刻画的东西不同**（文字、滑杆位置、相机、某一格读数），或者**重采样被喂进了不同的源像素**。`grab()` 是同步的 ⇒ 不是「屏幕没刷新好」。

**要的是什么**

1. **先复现**（这是这一票的一半）：把那条臂反复跑到红为止（建议循环 `mise run test --no-build --pattern test_110_first_press_shows_the_session`），并且在**窗口几何不同**的条件下跑（例如让状态栏/标签显示一段更长或更短的文字把窗口撑到别的宽度，或直接改请求尺寸触发 `scaled()` 那条路）；**红的时候把两张 PNG 留下来**（别被下一趟覆盖）并**逐像素 diff**：差在哪一块、差多少像素、那一块是视口还是界面边缘。
2. **找出「同一状态下两次快门之间到底变了什么」**，然后让产品**确定**下来：同一会话状态、同一窗口几何 ⇒ 两次快门逐字节相同。如果那点差异来自某段「随时间变」的界面读数（计数器、耗时、节拍数、滑杆动画、插值中的相机），那么**照片不该把它画进去**（或者它必须在快门那一刻被钉住），而不是让判据放过它 —— 这条判据（同一状态两次照相逐字节相同）是「一条判据的结论不许取决于这台机器有多忙」这一族的核心断言之一，**不许放宽、不许加重试、不许跳过**。
3. **反证**：修好之后要有一条**构造出来**的臂，让「两次不同」这件事真的会发生（例如把那个会变的元素按构造改成两次不同 ⇒ 判据必须红并点名），修掉之后它必须绿；再加一趟**忙机器**上的读数（8 个 CPU 忙进程压着跑那条模块）作为证据，而不是判据。
4. 如果查下来**判据的前提本身**有问题（例如它默认窗口尺寸固定），把证据带回来给我，**不要自己放宽判据**。

**Own files：** `src/gui/screenshot.cpp`、那个会变的界面元素所在的文件（`src/gui/**`）、以及 `.scratch/a-verdict-must-not-depend-on-load/**`（落地账）。`tests/test_110_first_press_shows_the_session.py` **只在必须构造前提时**动，先跟我说。

**Status:** ready-for-agent
### 用户自己复现到了，而且给出了像素级的现场（lead 收进票面）

用户单跑一次就复现（结果 `build/test-results/20261017T023814Z-pattern-j8.txt`，图在 `build/test-tmp/t110-first-press/`）：

```
at-40-first.png  79804 bytes   sha 6b1b7fa2…
at-40-second.png 79839 bytes   sha e24dd263…      <- 同一状态，差 35 字节
at-0-first.png   76594 bytes   sha fc94f341…
at-0-second.png  76594 bytes   sha fc94f341…      <- 逐字节相同
[T110] cursor -> frame 40  session says frame=40 end_frame=40; handovers 1 -> 2 -> 3
viewport identity: preview:start-frame/sequence:4/…  （frame 40 那一对）→ sequence:5（frame 0 那一对）
```

**我把两张图逐像素解出来比过**（自带一个不依赖 PIL 的 PNG 解码器，`build/test-tmp/pngdiff.py`）：

```
differing pixels 1845 of 1076000
bbox  x 768..823   y 427..481      <- 55x56 的一小块，在画面**中央**（视口里，不是界面边缘）
worst channel delta 143
(789,427) [90,96,106,255] vs [23,26,31,255]      <- 前者是内容，后者是那个纯背景色
(782,428) [57,62,70,255]  vs [23,26,31,255]
(779,429) [56,61,69,255]  vs [23,26,31,255]
```

**读出来的形状**：差的那一小块是一条**斜向的边**（像素值沿对角线递减，像一段斜边被抗锯齿过）—— 第二次快门那里是纯背景（23,26,31），第一次快门那里**有东西**。也就是说：**两次快门的画面里，那根摆臂的角度不一样**（或者相机取景差了一点），不是界面文字、也不是缩放的痕迹。

**据此收窄的假设（交给实现的人去证实）**：这一对的**第一次**快门，是这扇窗**第一次**被交上任何东西之后紧接着的一次抓取（`viewport before the first press` 里 `identity` 是空串、`instances: 0`）；`capture_screenshot` 是 `window.grab()`（同步渲染整棵控件树）。所以嫌疑是：**交接 / 相机取景 / RHI 那一帧还没有落定，抓取已经把像素拿走了** —— 于是第一次快门拍到的是「还没到位的画面」，第二次（管线已经热了）就是稳的。frame 0 那一对两次都一样，正好与「只有刚交接之后那一次不稳」吻合。

**另一条还没解释的观察**（值得注意，但不是判据）：用户那两趟的窗口是 **1345x800**，我这边每一趟都是 **1280x800**（同一台机器、同一条判据）；而**红只出现在 1345 那两趟**。窗口尺寸跟着窗口走（那条命令只给 `path=`），1345 与 1280 之差说明那扇窗的布局宽度不同 —— 也许与「第一次抓取赶上没落定」是同一件事的两个表现（更大的窗口 = 更多要画的像素）。

### 1345 与 1280 的那 65 px 追到了哪一步（lead 查的，别在这上面绕）

| 试的 | 结果 |
| --- | --- |
| 从我这边用 **PowerShell** 跑同一条模块 | 仍 `1280x800`、绿 ⇒ **shell 程序本身不是因子**（用户那边不同的是他那个**交互会话**，不是 pwsh） |
| `MMDM_UI_LANG=en` / `=zh` | 字节省略差（75896 / 75901，界面文字确实进画面），**窗口仍 1280** |
| `QT_OPENGL=software` / `QT_RHI_BACKEND=null` | 仍 1280、绿 |

**判据的尺寸从哪来**：`ScreenshotRequest` 的默认值是 `kDefaultScreenshotWidth/Height = 1280x800`（`src/gui/screenshot.h:11`），而 `src/gui/shell.cpp:254` 的 `resize(1280, 800)` 只是**请求** —— Qt 不会把窗口压到布局最小宽以下。所以用户那两趟的 **1345 = 那扇窗的布局最小宽超过了 1280**（某个控件要 65 px 更多：一段更长的文字或一套更宽的字体），而**会话那一格的画面宽高比跟着窗口走**，于是照片也就 1345。

⇒ **1345 是用户那套环境的指纹，不一定是这个 bug 的一环**。真正要修的是像素差那一半：**画面中央一条斜边，两次快门的摆臂角度不同**，而且只发生在「这扇窗第一次被交上东西之后紧接的那一次快门」。
### 根因（作者用插桩定下来的；我那句「第一次快门赶上交接没落定」是**错的**，记在这里）

`window.grab()` **同步重渲染**（每一次 `grab begin` 后面都跟着一条 `render #n` 才 `grab end`）⇒ 不存在「抓到旧纹理」的窗口期，与载入、CPU、相机插值都无关。真相是：

- **1345 来自界面语言**：这台机器系统 locale 是中文 ⇒ 缺省 `zh` ⇒ 窗口 `1280x800`（我这几趟都绿）；把它设成 `en` ⇒ 面板要更多宽度 ⇒ Qt 把窗口撑到 **1345x800** ⇒ 那条模块**每次都红**（frame 40 上 79910 vs 79946 字节），frame 0 照旧绿 —— 与用户那两趟的形状一致。（我自己设 `MMDM_UI_LANG=en` 没看到 1345，是因为起窗口那一层会**把它从环境里刷掉**，见 `tests/control_port_support.py`；作者是在那一层之前设的。）
- **真缺陷**：一次交接交给视口的批，**带着它被装配那一刻的宽高比**；视口自己的像素对后来变了，却没有任何东西重新装配它。插桩逐字：第一次快门期间视口从 **767 宽掉到 761**（第一次交接才把面板的文字填进去，布局动了一次），而批是按 767 装配的 ⇒ 用 1.192846 的投影画到 761 宽的目标上 ⇒ **0.8% 的拉伸**，正好落在模型轮廓上，正是我逐像素量到的那条斜边。第二次快门之前 `sync_viewport_size()` 把 761 读进去了，所以第二次稳、frame 0 那一对逐字节相同。
- **修法（事件形状，无 sleep / 无重试）**：`Viewport` 长出 `resizeEvent` 报「我的像素对动了」⇒ 窗口重新同步那一对、重新装配、把批交过去（既有的「同一批？」比较按相机哈希判，只在宽高比真变了时才重传）。它买到的不变量值得写进 ADR/准则：**视口手上的那一批，永远带着视口当前像素的宽高比** ⇒ 快门（它会重渲染）于是是（会话状态, 窗口几何）的纯函数。**它顺手还修掉一个肉眼可见的 bug**：用户拉一下窗口，模型会一直保持拉伸，直到下一条命令。

**我已批的具体要求**（作者去落）：①构造出来的臂（注入坏法 ⇒ 红并点名两个 sha256；还原 ⇒ 绿）+ 用它那条确定性复现（`MMDM_UI_LANG=en`）做端到端臂；②**不许振荡**：`resizeEvent` 里重新装配可能自己又推动布局 —— 要证明它收敛（像素对稳定时一次也不重传，且说清什么给「面板越变越宽」封顶）；③**给那个肉眼可见的 bug 单独立一条判据**（读产品自报的 `identity` / `camera_matrix_sha256`，不看像素、不取时间）；④在报告里写清「`MMDM_UI_LANG` 是在哪一层设的才撑出 1345」，并在判据 docstring 里写明**照片尺寸跟着窗口走，任何臂都不许假定 1280x800**。
### 用户把触发放到一个终端上，我用一行环境变量复现了（lead，2026-10-17）

用户自己量到：**Windows Terminal 里（pwsh 与 git bash 都是）pass、窗口 `1280x720`；Zed 的集成终端里 fail、窗口 `1345x800`，稳定复现。**

我据此在本机一行复现（同一条模块、同一份代码）：

```
（我的 shell 里 LANG=C.UTF-8，OS locale 是中文）      -> 1280x800, 绿
env LANG=en_US.UTF-8         mise run test …          -> 1345x800, 红（79825 vs 79860）
env LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8  mise run …   -> 1345x800, 红（79930 vs 79965）
```

**完整的链**：Zed 给它派生的 shell 设了 `LANG`（Windows Terminal 不设）⇒ Qt 的 `QLocale::system()` 认这个变量 ⇒ 界面语言变成**英文**（这一族的文字比中文长）⇒ 面板要更多宽度 ⇒ 布局最小宽超过 `resize(1280,800)` 那条请求 ⇒ 窗口 **1345 宽**；而**第一次交接**才把面板的文字填进去，于是内层布局在「批已装配、快门还没抓」之间动了 6 px ⇒ 批带着旧宽高比 ⇒ 第一次快门被拉伸 0.8%（就是我逐像素量到的那条斜边）⇒ 红。`frame 0` 那一对在第二次之后，所以永远逐字节相同。

⇒ **同一份代码，换个终端跑就换颜色**，因为**界面语言跟着调用者的 `LANG` 走**，而窗口几何又跟着界面语言走。这一条与票 17 的产品修复是两件事，另开一票（见 `18`）。
## tech lead 复核与收账（landed）

**Status: landed** —— main 上 `b433625e`（rebase 到 `5ee00336` 后快进；**rebase 前那份分支会把票 18 的文件删掉**，因为它是从我开票 18 之前切的 —— rebase 之后 7 个文件、198 行，票 18 完好）。

- **根因我认**（作者插桩，不是推断）：`window.grab()` 同步重渲染 ⇒ 不存在纹理窗口期；两串字节不同是因为**两次快门拿到的是同一个状态的两份装配** —— `identity` 与 `batch_sha256` 相同（`a7960d8b…`）、`camera_matrix_sha256` 不同，而相机是**宽高比**的函数，宽高比取的是**控件自己那一对像素**，那一对在「装配之后、快门之前」动了（第一次交接让大纲那条 dock 从 250 长到 256 ⇒ 控件少了 6 px）⇒ 投影按 767 画到 761 上 ⇒ 0.8% 拉伸 ⇒ **正好是我逐像素量到的那条斜边**（1845 像素、55x56、画面中央）。
- **我独立验证的三条**（在 main 上跑）：①**构造出来的臂** `MMDM_WINDOW_PANE_STEP=24 MMDM_VIEWPORT_IGNORE_GEOMETRY=1` ⇒ `passed 6, failed 3`，且新判据点名两个数：`the batch the viewport holds was assembled for 702x643 while the widget's own pixels are 678x643`；②**只开注入**（真的把内层像素对推动，产品照旧重装）⇒ `9/0`；③**曾经每次都红的那套环境** `LANG=en_US.UTF-8`（窗口 `1345x800`）⇒ **`9/0` 绿**。
- **不变量我读了代码**：`Viewport::resizeEvent` 只说一句（控件不自己装配），`MainWindow::the_viewport_pixels_moved()` 走**既有那条唯一入口** `show_the_session_now`，三条早退（注入 / 还没有像素 / 这一对已经交过）+ `resyncing_pixels_` 挡自引发 ⇒ 像素对稳定时**一次也不重装**（作者量到整趟默认会话 `geometry_handovers = 1`，每次快门 0 次）。**不变量**：控件手上那一批永远配得上它当前那一对像素 ⇒ 快门是（会话状态, 窗口几何）的纯函数。
- **顺手修掉的肉眼可见的 bug**（我在票面上认它是最强证据）：以前拉一下窗口，模型会一直保持拉伸到吓一条命令；现在跟着走。
- **两本账分开**（我认可这个设计）：`handovers` = 命名自己几次（`test_92` 的 1:1 钉住不变），`geometry_handovers` = 同一状态为另一对像素重装几次；`pixel_*` / `batch_*` 进按需读数，且在 `control_port_declaration.cpp` 与 harness 的字段表里都登记了。
- **我这条闸抓到的一处连带**（`3ec914db`，我修）：`test_106` 那条**双向**的「活控件块里就那么几部分」当场红了 —— 它正是为了拦住悄悄多一格才存在。处置是**登记**（把 `geometry_handovers` 写进那条 pin，并说明两本账的区别），不是放宽。核过：`test_106` + `test_110` + `test_92` 一起 `42/0`。
- **注入是测试注入**（缺省不存在、产品逐字不变）：`MMDM_VIEWPORT_IGNORE_GEOMETRY`（走修复前那条路）与 `MMDM_WINDOW_PANE_STEP=<px>`（把大纲分隔线推开 —— 用户拖那条线做的同一件事）。**这两条要留着**：它们不靠语言、不靠终端，所以票 18 钉住语言之后它们照旧看得见这个 bug。
- **作者诚实说明的**：一个检出里两趟整跑会撞 `build/test-tmp/run-all.lock`（它撞了一次、改串行）；照片尺寸跟着窗口走这件事已写进模块 docstring，任何臂都不许假定 `1280x800`。
- **集成读数**：自检档 `386/0/0/0/0`；快档见下一节（这一笔修完重跑）。
- **最终集成读数（含我那条 `3ec914db` 之后）**：自检档 **`386/0/0/0/0`**、快档 **`2801/0/0/0/0`**（比 17 之前多 1 条 —— 它新加的那条不读像素、不取时间的装配判据）。