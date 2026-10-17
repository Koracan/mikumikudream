# 18: 测试机器自己钉住界面语言（窗口几何不许跟着调用者那条 shell 走）

**What happened**：同一份代码、同一条判据，在 **Windows Terminal** 里跑是 **`1280x720`、绿**，在 **Zed 的集成终端**里跑是 **`1345x800`、红**（稳定复现）。一行环境变量即可互换：`LANG=en_US.UTF-8` ⇒ 1345 宽、红；不设（OS locale 中文）⇒ 1280 宽、绿。链是：调用者的 `LANG` ⇒ Qt 的 `QLocale::system()` ⇒ **界面语言** ⇒ 面板文字宽度 ⇒ 窗口布局最小宽 ⇒ 窗口几何 ⇒ 照片尺寸与投影。

**Why it belongs to this feature**：这就是「一条判据的结论不许取决于这台机器有多忙」的同一个病 —— 这里的「机器有多忙」换成了「**你从哪个终端跑**」。窗口几何是**判据的前提**，它必须由测试机器**构造**出来，不能跟着调用者的环境走。

**What to build**：起窗口的那一层（`tests/control_port_support.py` 的 `Port`，它现在只是把 `MMDM_UI_LANG` **从环境里刷掉**）改成**显式钉住**这一格（例如 `MMDM_UI_LANG=en` 或 `zh`，**写死一个并写明理由**），于是同一棵树在任何终端里跑出同一套几何。同时把 `LANG`/`LC_ALL` 一并纳入「起窗口前环境是怎么定的」那一份清单（那里已经有 `MMDM_UI_LANG`、`QT_QPA_PLATFORM` 等名字，读它、顺着它的形状加）。

**Two things that must not be lost**（这条票最容易做坏的地方）：

1. **钉住语言会把票 17 那个 bug 从套件里藏起来**（窄面板 ⇒ 布局不动 ⇒ 永不红）。所以本票必须与票 17 那条**构造出来的几何臂**配套：票 17 的臂要能自己把「内层像素对变了」造出来（不靠语言、不靠终端），钉住语言之后它照旧能红。本票落地时**先确认票 17 那条臂在钉住的语言下仍然看得见那个 bug**。
2. **照片尺寸跟着窗口走**：任何判据都不许假定 `1280x800`（票 17 的 docstring 已经写这一句）。钉住语言只是让几何**可复现**，不是让它是常量。

**Acceptance**

- 同一棵树、同一条模块，在**两个不同 `LANG` 的 shell 里**跑出**同一套**几何与同一种颜色（贴两趟读数）。
- 起窗口那一层的清单里写明：哪些格是被钉住的、为什么；哪些是被刷掉的、为什么。
- 反证：把钉的那一格去掉（回到「跟着调用者走」）⇒ 上面那条「两个 shell 同一套几何」的判据红并点名（**证据来自判据自己**，不是靠人换终端）。
- 不取时间、不设界（这一族的规矩）；窄 `--pattern`；一笔提交，prefix `load:`。

**Own files：** `tests/control_port_support.py`、`tests/test_92_control_port.py`（若它的判据要跟进）、`.scratch/a-verdict-must-not-depend-on-load/**`。**Off limits：** `src/**`（那是票 17 的）。

**Status:** landed（`6f7061b1`）

## 落地账（作者）

**做了什么**（只动 `tests/control_port_support.py` + `tests/test_92_control_port.py`，`src/**` 一个字没碰）

1. 起窗口那一层原来只是**刷掉**一列名字。现在它是一张**写下来的表**：`WINDOW_ENVIRONMENT = ((名字, 给的值 或 None 表示"不在", 为什么), …)`，唯一一份实现是 `window_environment(caller=None)`（调用者的环境 → 这张表之后的那一份），`Port` 只用它起进程，并把交出去的那一份留在 `Port.environment` 上给判据读。
   - **钉住的**：`MMDM_UI_LANG=zh`、`LANG=zh_CN.UTF-8`、`LC_ALL=zh_CN.UTF-8`、`QT_QPA_PLATFORM=offscreen`（原来这一格就是钉的，只是不在那张清单里）。
   - **刷掉的**（每一格在表里各写一句为什么）：`MMDM_UI_LANG_CLICKS`（按几次语言开关 —— 调用者带进来会**在这个窗口起来之后**改掉它的语言；不在 = 产品自己的 0 次）、`MMDM_CONTROL_PORT_MODAL`、`MMDM_CONTROL_PORT_SEND_FAULT`、`MMDM_EXPORT_HOLD`、`MMDM_FILE_DIALOG_ANSWERS`、`MMDM_DATA_MODE`、`MMDM_DATA_DIR`（后一格由这一层按窗口另给值）。
   - 没有往这张表里**加**任何名字（除了票面点名的 `LANG`/`LC_ALL`）：这几位就是"会改文字或几何"的那一族，别的注入留在原位。
2. **为什么钉中文**（写在 `WINDOW_LANGUAGE` 上面）：①这个套件里读窗口的判据大多数读的是**像素与几何**，而布局宽度跟着文案长度走 ⇒ 前提不许是"哪一种语言"；②钉在两种里**文案更短**的那一种，于是布局最小宽落在请求的 `1280x800` 之内，窗口的几何就是**请求的那一对**（一个不依赖字体度量的数）；钉在英文上窗口的宽就成了"文案有多长"的函数（字体/DPI ⇒ 又是另一台机器上的东西）；③与仓里既有的窗口判据同一口径 —— 读像素/几何的 `test_62` / `test_68` 本来就自己钉 `zh`，按语言分别判文案的是 `test_82`（它自己点名语言）。
3. **判据**（`tests/test_92_control_port.py`，都不起窗口，所以不占窗口冷启预算、不进那张表的改动）：
   - `TheWindowsEnvironmentIsWrittenDownTest`：①**两个要求相反的 shell（英文 + 三下语言开关 + 要像素平台 / 中文 + 不按 + 离屏）+ 跑这一趟的那条 shell**，三份交出去的环境在被判的那几格上**逐格相同**；②那几格**有值**（缺了 `MMDM_UI_LANG` 就是让产品回去问 `QLocale::system()`）；③那张表自己说清哪一格被钉、哪一格被刷、为什么（名单型判据双向判）。
   - `TheClientGetsAResponseTest.test_the_window_was_started_with_the_environment_this_layer_states`：读**这一台真的起了的窗口**交出去的那一份（`Port.environment`），并与"跑这一趟的这条 shell"那一份对齐 ⇒ "那一层算对了、起进程时没用它"这种坏法也红。

**机理那一环（我量到的，补上票面没写的那半）**：Windows 上 Qt **认 `LANG`**，但只认**解析得出来**的值 —— `C.UTF-8` 解析不了 ⇒ 回落成 OS 的 `zh_CN`（所以我这边的 shell 一直是中文、一直绿），`en_US.UTF-8` 解析得了 ⇒ `locale=en_US` ⇒ 英文。探针那一行原样（`mmdm_gui.exe window_probe --op undo`，离屏）：

    [INFO] gui window probe: platform=offscreen window=1280x800 viewport=698x662 … menus=文件,编辑,视图,帮助
    [I18N] window i18n: language=zh requested=zh_CN locale=zh_CN fallback="" catalog=loaded entries=302 skipped=0 notice=""
    ---- LANG=en_US.UTF-8 ----
    [INFO] gui window probe: platform=offscreen window=2154x800 viewport=1572x662 … menus=File,Edit,View,Help
    [I18N] window i18n: language=en requested=en_US locale=en_US fallback="" catalog=loaded entries=302 skipped=0 notice=""
    ---- LANG=zh_CN.UTF-8 ----
    [INFO] gui window probe: platform=offscreen window=1280x800 viewport=698x662 … menus=文件,编辑,视图,帮助
    [I18N] window i18n: language=zh requested=zh_CN locale=zh_CN fallback="" catalog=loaded entries=302 skipped=0 notice=""

⇒ `LANG` 在这台机器上**真的是活的输入**（不是"设了也不理"），所以把它和 `LC_ALL` 一起钉住不是仪式；而 `MMDM_UI_LANG` 一旦有值就赢过它（`requested=` 那一格就是它，产品自报）。

**Acceptance 1：两个 `LANG` 的 shell，一套几何、一种颜色**（`--no-build --pattern test_110_first_press_shows_the_session`，同一棵树）

改之前（把这一票的两份文件从 `HEAD` 复原之后跑）：

    （LANG=C.UTF-8）[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0   -> green   （20261017T032522Z-pattern-j8.txt）
    [T110] press at-40-first.png  sha256=58052d02… bytes=75943   1280x800
    [T110] press at-40-second.png sha256=58052d02… bytes=75943   1280x800
    [T110] press at-0-first.png   sha256=c54a541b… bytes=72597   1280x800
    [T110] press at-0-second.png  sha256=c54a541b… bytes=72597   1280x800

    （LANG=en_US.UTF-8）[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0 -> green   （20261017T032542Z-pattern-j8.txt）
    [T110] press at-40-first.png  sha256=999e8281… bytes=80014   1345x800      ← 几何跟着 shell 走
    [T110] press at-40-second.png sha256=999e8281… bytes=80014   1345x800
    [T110] press at-0-first.png   sha256=69b6bb4e… bytes=76758   1345x800
    [T110] press at-0-second.png  sha256=69b6bb4e… bytes=76758   1345x800

改之后（这一票落地）：

    （LANG=C.UTF-8）[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0   -> green   （20261017T032354Z-pattern-j8.txt）
    [T110] press at-40-first.png  sha256=4f0e77b2… bytes=75677   1280x800
    [T110] press at-40-second.png sha256=4f0e77b2… bytes=75677   1280x800
    [T110] press at-0-first.png   sha256=6407cf44… bytes=72330   1280x800
    [T110] press at-0-second.png  sha256=6407cf44… bytes=72330   1280x800

    （LANG=en_US.UTF-8）[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0 -> green   （20261017T032423Z-pattern-j8.txt）
    [T110] press at-40-first.png  sha256=d0abf4c8… bytes=75883   1280x800      ← 同一个 1280x800
    [T110] press at-40-second.png sha256=d0abf4c8… bytes=75883   1280x800
    [T110] press at-0-first.png   sha256=7e34c586… bytes=72536   1280x800
    [T110] press at-0-second.png  sha256=7e34c586… bytes=72536   1280x800

上面四趟是在**提交之前**那棵树（同一份内容、结果文件头记 `dirty=yes`）上跑的。提交之后再各跑一次确认（`dirty=no`、同一份 1280x800）：

    （LANG=C.UTF-8）[RESULT] passed 9, failed 0 … -> green   （20261017T033657Z-pattern-j8.txt）  [T110] press at-40-first.png … 1280x800 / at-0-first.png … 1280x800
    （LANG=en_US.UTF-8）[RESULT] passed 9, failed 0 … -> green（20261017T033711Z-pattern-j8.txt） [T110] press at-40-first.png … 1280x800 / at-0-first.png … 1280x800

两趟之间**照片的 sha256 不同**是应该的、也是**不可消掉**的：状态栏那一格印着**这一跑自己的控制端口号**（判据每趟都让产品现挑一个空闲号）。逐像素量过：同一状态、同一几何的两扇不同的窗，像素差**215 个（共 1024000）**，bbox `x 1124..1151  y 781..790` —— 就是状态栏右下那一格。所以"两个 shell 同一套几何"这条判据只能是**尺寸 + 颜色**，不能是"两串字节相同"（票面要的也正是尺寸）。

**Acceptance 2：反证来自判据自己**（把钉住的那三行从一个 `cp` 出来的副本里删掉 ⇒ 回到"跟着调用者走"）

    FAIL: test_the_two_shells_and_this_one_hand_the_window_one_and_the_same_environment
    AssertionError: Lists differ: [...] != []
    MMDM_UI_LANG follows the caller's shell: "en" (an English shell) vs "zh" (a Chinese shell) vs null (this shell)
    LANG follows the caller's shell: "en_US.UTF-8" (an English shell) vs "zh_CN.UTF-8" (a Chinese shell) vs "C.UTF-8" (this shell)
    LC_ALL follows the caller's shell: "en_US.UTF-8" (an English shell) vs "zh_CN.UTF-8" (a Chinese shell) vs "C.UTF-8" (this shell)
    MMDM_UI_LANG is not stated in the environment this window is started with (absent means the product falls back to this machine's own locale …): {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "MMDM_UI_LANG": null, …}
    FAILED (failures=2)

（副本 = `tests/` + `tools/` + `i18n/` 的一份拷贝，只删那三行；同一个判据在真树里绿：`test_92_control_port` 30/0，见下。）另一半坏法（把钉住的格换成"刷掉"）写在同一条用例的第二臂里：那一份环境两个 shell 一样、但值是空的 ⇒ `stated_environment_problems` 红并点名 `MMDM_UI_LANG`。

**Acceptance 3：钉住语言没有把票 17 那个 bug 藏起来**（`MMDM_WINDOW_PANE_STEP=24 MMDM_VIEWPORT_IGNORE_GEOMETRY=1`）

    before（复原之后）[RESULT] passed 6, failed 3 … -> not green   （20261017T032617Z-pattern-j8.txt）
      the viewport after the first press at frame 40: the batch … was assembled for 702x643 while the widget's own pixels are 678x643
      the two files on disk differ as well (3e67953f… vs 80923cac…)
    after（这一票落地）[RESULT] passed 6, failed 3 … -> not green   （20261017T032449Z-pattern-j8.txt）
      the viewport after the first press at frame 40: the batch … was assembled for 702x643 while the widget's own pixels are 678x643
      the two files on disk differ as well (12b97e3c… vs 860cab25…)

两对数与两条 sha 前后都点名；照片尺寸那一路**不参与**（窗口还是 `1280x800`，动的是内层视口那一对）⇒ 语言与那条臂是两根轴。

**Acceptance 4：没有照片尺寸的假设**：这一票没有给任何一条判据加"照片多大"，也没有加"窗口多宽"。仓里确实有几条判据碰几何/像素，但它们比的都是**同一扇窗**（`test_28` 的 `normalization_problems` / `test_the_png_is_the_window_of_the_same_run`、`test_15_packaged_acceptance_extended` 那条 shim 拿响应里的 `window_width` 与同一次 `op=window` 的读数对账）；**没有一条判据跨两扇窗比照片或几何**。上面那条像素差（215 个）也正是"跨窗比照片"做不到的原因。

**Acceptance 5：跑过的与没跑的**

- `mise run build` **rc=0**（`[OK] …\build\mmdm.exe`）。
- `--no-build --pattern test_110_first_press_shows_the_session`：9/0（plain）、9/0（`LANG=en_US.UTF-8`）、6/3（票 17 那条臂，见上）。
- `--pattern test_92_control_port`：**30/0**（plain）与 **30/0**（`LANG=en_US.UTF-8` —— 判据自己站在敌意 shell 里也绿）。`[T92]` 那两行原样：`this live window was started with: {"LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8", "MMDM_UI_LANG": "zh", "MMDM_UI_LANG_CLICKS": null, "QT_QPA_PLATFORM": "offscreen"}`。
- `--pattern test_59_window_wiring` 52/0（plain）与 52/0（`LANG=en_US.UTF-8`）；`--pattern test_28_gui_screenshot` 30/0（plain）与 30/0（`LANG=en_US.UTF-8`）；`--pattern test_92_window_follows_the_port` 43/0。
- 自检档那三条结构判据：`test_140_the_criteria_take_no_time` 15/0、`test_94_cjk_literals` 17/0、`test_scratch_files_have_one_root` 8/0（本票动了 `tests/`）。
- **没有碰** `tests/run_all_*` / `tests/test_tools_mise_*`（窗口冷启预算不变：这一票没多起一次窗口），所以假仓库那一族没有跑的必要。

**具名边界（我没做的 / 判不了的）**

1. 那条判据判的是**这几格归谁**（是不是这一层写下来的），**不判它的值是哪一个**。有人把 `WINDOW_LANGUAGE` 改成别的语言、同时照旧钉住 ⇒ 判据绿。给它加一条"窗口是 1280 宽"就等于把票 17 那句"照片尺寸跟着窗口走"作废 —— 所以这一格的值是**写下来的决定**（上面第 2 点那三条理由），不是判据。
2. **控制端口今天报不出"这个窗口说哪种话"**：没有这一格读数（那条读数是窗口探针的 `[I18N]` 行，端口这条路不印它）。所以"钉住的那一格真的是 zh"在**窗口里**看不见，只能靠上面那几格环境 + 探针的一次读数。想让它在窗口里也看得见，得让端口多报一格 —— 那是产品侧的事，另开票。
3. **只有 `Port` 这一层钉住**：别的起窗口口子（`test_13_gui_shell.run_gui`、`test_59` / `test_62` / `test_68` 各自那些探针）照旧继承调用者的 `LANG`，除非那个模块自己钉（`test_62` / `test_68` 钉了 `zh`）。我量了 `test_59`/`test_28`/`test_92` 在 `LANG=en_US.UTF-8` 下都还是 30/52 全绿，但**没有一条判据判它们**。
4. 中文文案**短于** 1280 的那 65 px 余量是**这台机器字体**下量到的；换一套字体度量理论上仍可能把布局最小宽顶过请求的宽（那时窗口会跟着变宽，判据照旧只判"配得上自己那一对像素"，不会红也不会假绿）。

（lead 收账时钉 sha；票 17 已落地，它那条臂是**构造出来**的 —— `MMDM_WINDOW_PANE_STEP` + `MMDM_VIEWPORT_IGNORE_GEOMETRY`，不靠语言、不靠终端 ⇒ 钉住语言不会把那个 bug 藏起来。）

- **最终集成读数（含我解的那次 rebase 之后）**：自检档 **`386/0/0/0/0`**、快档 **`2805/0/0/0/0`**（比之前多 4 —— 这一票在 `test_92` 里新加的三条 + 一条读真窗口那一份的）。