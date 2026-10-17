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