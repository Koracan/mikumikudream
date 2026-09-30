# 28: 窗口截图接口（**给眼睛用的**，不是验收）

**What to build:** 一条最小接口：把 GUI 主窗口渲染成一张 PNG 落到盘上，用来「看起来对」地核对。
**验收仍然只有 spec 里的无头 UI 冒烟**（票 13 的 `--smoke-test`）；本票**不参与判定**。

**Status:** 已实施 —— 分支 `impl/t28-screenshot`，基线 `42ea8cc`（= 票 13 的尖），已 `git merge master`（吃进票 13 的 census 登记补丁 `b218b2b` 与票 29 的 TDA 必需资产用例 `0628fde`）。落地记录与原始输出见本文件 `## Comments`。

**Blocked by:** 13（要有可截的主窗口骨架）

## 为什么它不是验收（写进代码注释与营建文档）

像素字节依赖 **Qt 版本 / 字体 / DPI / 平台插件** ⇒ 拿 PNG 做**金值比对**必然跨机假红。按测试准则第 1 条，
一条会假红的检查比没有检查更糟（它会训练人忽略红）。所以：

* **不做、永远不做**像素级/金值比对；**不往仓库里放基线 PNG**；
* 只钉**接口本身成立**（文件写出来了、PNG 头合法、尺寸等于请求的尺寸、画面不是纯色）；
* 「看起来对不对」由人看图判断 —— 这是它存在的**唯一**目的。

## 要做的事

- [ ] `mmdm_gui --screenshot <path.png>`：建**整棵**骨架（与 `--smoke-test` **同一棵树**，不许另建一份）、
      `show()` + 事件循环跑到布局稳定、然后 `grab()` 主窗口存成 PNG，**rc=0**。
- [ ] `--screenshot-size WxH`（可选；默认给一个明确值）：截图前按它设定窗口尺寸。
- [ ] 打印可核对的一行：**绝对路径、PNG 尺寸、字节数、sha256、以及画面里的不同颜色数**（`QImage` 数一遍即可）
      和 `nonblank=true/false`。颜色数是给"是不是一片空白"用的**弱**判据，别拿它当验收。
- [ ] **失败要响亮**：输出目录不可写 / 尺寸非法（0 或负） / 截图失败 ⇒ **rc=1 并点名是哪一种**，
      **不许**留一个 0 字节或 1x1 的半成品。
- [ ] `tools/gui_screenshot.bat`：把 `<Qt>/bin` 前置到 PATH（本机 PATH 上那个 Qt 6.8.1 会**遮蔽**，
      票 12 的 `--version` 会因此 rc=1）、按 `$MMDM_QT_ROOT` 找 Qt、再调 `mmdm_gui --screenshot`。
      没有桌面会话时用 `QT_QPA_PLATFORM=offscreen`（**本机就是这种情况**）。
- [ ] 营建文档 `docs/build/qt-gui.md` 追加一节：怎么跑、PNG 落到哪（**别落到仓库根**；默认 `build/screenshots/`）、
      以及一句**「这不是验收，验收是无头冒烟」**。

## 反证（测试准则第 1 条：每条检查都要有会失败的路径）

- [ ] **接口的结构检查**（`tests/test_28_gui_screenshot.py`，新模块）：跑一次 `--screenshot` ⇒ rc=0；
      文件存在；**PNG 魔数 + IHDR 里的宽高等于请求的尺寸**（stdlib `struct` 就能读，别引第三方库）；
      报告的 sha256 与文件实际 sha256 一致。
- [ ] 反证 A：把输出指到一个**不可写**的路径 ⇒ **rc=1** 且点名"写不进去"（原始输出）。
- [ ] 反证 B：`--screenshot-size 0x0` ⇒ **rc=1** 且点名尺寸非法。
- [ ] 反证 C（**源码级**）：让实现存一张**固定尺寸**的图（或把 `grab()` 换成抓一个空 widget）
      ⇒ 上面那条"尺寸等于请求"的断言**必须红**；先红 → 还原 → 绿，三次原始输出。
- [ ] 不许弄红：`tests/test_13_gui_shell.py`（8 条）、`--version`/`--self-test` 的既有输出（302x182 那些数字有测试钉着）。

## 边界

- **拥有**：`src/gui/**`、`tools/gui_screenshot.bat`（新）、`tests/test_28_gui_screenshot.py`（新）、
  `docs/build/qt-gui.md`（只许追加）、`.scratch/gui-motion-editing/issues/28-*.md`。
- **不许碰**：`src/**` 里 `src/gui/` 以外的一切、`cmake/**`、`tools/build.bat`、`tools/test.bat`、
  `tools/fetch_qt.bat`、`tools/verify_qt.py`、`tests/run_all.py`、`tests/test_run_all_stale_guard.py`、
  `tests/test_13_gui_shell.py`、`tests/ground_truth.py`、`assets/**`、`profiles/**`、`docs/adr/**`、
  `docs/agents/**`、`AGENTS.md`、`THIRD_PARTY_NOTICES`、`licenses/**`、别人的票面。

## 备注

* 没有桌面会话**不是**障碍：`QT_QPA_PLATFORM=offscreen` 下 `grab()` 照样把控件树画进 `QPixmap`（票 13 的 `--self-test` 已经在 offscreen 下把 320x200 的窗口与 label 量出来了）。
* 有桌面会话的机器上它会抓**真窗口**，同一份实现，不需要分支。
* 截图产物**不进 git**（默认写到 `build/screenshots/`，那已在 gitignore 里）。

## Comments

**验收仍然只有 `--smoke-test`**：本票**不做**像素金值比对、**不往仓库放基线 PNG**、**不接进**
`tools\test.bat` 的判定。颜色数 / nonblank 只是"是不是一片纯色"的**弱**判据 —— 测试只钉它的**定义**
（`nonblank == (colors > 1)`），不钉数字；「看起来对不对」由**人看图**判断。

### 1) 交付

| 文件 | 干什么 |
|---|---|
| `src/gui/screenshot.{h,cpp}`（新） | `grab()` 主窗口 → **内存里**编 PNG → `QSaveFile` 原子落盘（要么整份都在，要么一份都不留）→ **从盘上读回来**算字节数 / sha256 / 颜色数 → 一行可核对报告 |
| `src/gui/main.cpp` | `--screenshot <path.png> [--screenshot-size WxH]`（默认 **1280x800**，写进 `--help`）；建**与 `--smoke-test` 同一棵**控件树（同一个 `MainWindow`，清单只有 `shell.cpp` 的 `key_widgets()`） |
| `tools/gui_screenshot.bat`（新） | 默认 offscreen（调用者设过 `QT_QPA_PLATFORM` 就不覆盖 ⇒ 真窗口**同一份实现**）、按 `$MMDM_QT_ROOT` → `<树>\.dsh\qt\...` → `<主检出>\.dsh\qt\...` 找 Qt 并把 `bin` 前置到 `PATH`、默认产物 `build\screenshots\mmdm_gui.png`、**rc 原样透传** |
| `tests/test_28_gui_screenshot.py`（新，19 条） | 只钉**接口**：rc / PNG 魔数 / **IHDR 宽高 == 请求尺寸** / sha256 与字节数与盘上那份一致 / 弱判据只钉定义 / **报告字段 schema**（`requested=` `scaled=` `fontdir=` 必须在）/ 相对路径按 cwd 解析（后三条是 tech lead 裁决补的，见 §11） |
| `docs/build/qt-gui.md` §12（追加） | 怎么跑 / 产物落哪 / 两条平台路 / 失败语义 / 反证 / 「这不是验收，验收是无头冒烟」 |

流程：`resize(请求尺寸)` → `show()` → 抽干事件队列（布局落定，报告里印抽了几轮）→
**先跑一遍外壳冒烟**（树都没建好时截图没有意义，与 `--python` 同一条纪律）→ `grab()` →
编 PNG → 原子落盘 → 读回来算 sha256。参数纪律：与别的模式**互斥**（同时给 = rc=1 并点名，不许悄悄忽略）、
未知参数 rc=2、`--python` 之后的参数仍归脚本自己。

### 2) 接口原始输出（`tools\gui_screenshot.bat` 端到端）

```
$ MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd //c "tools\gui_screenshot.bat"
[INFO] mmdm_gui --screenshot "D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t28\build\screenshots\mmdm_gui.png"    platform=offscreen
[INFO] QT_QPA_FONTDIR=C:\WINDOWS\Fonts
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
[OK] gui screenshot: path=D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t28\build\screenshots\mmdm_gui.png size=1280x800 requested=1280x800 bytes=33378 sha256=335e52ef51af246af4b4ad682a01d2d23c5f3880f1c89ff4e28120ba9d525996 colors=279 nonblank=true scaled=0 platform=offscreen
[INFO] 这不是验收（验收 = --smoke-test）：这张 PNG 只用来「看起来对」地核对；布局落定抽了 2 轮事件。换机器时像素本来就不一样 —— 不比对、也没有基线。
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t28\build\screenshots\mmdm_gui.png
BAT_RC=0
$ sha256sum build/screenshots/mmdm_gui.png
335e52ef51af246af4b4ad682a01d2d23c5f3880f1c89ff4e28120ba9d525996 *build/screenshots/mmdm_gui.png      <= 与报告里的 sha256 逐字符相同
```

产物：`build\screenshots\mmdm_gui.png`（`build\` 已 gitignore ⇒ **没有 PNG 进 git**；`git status` 干净）。

### 3) 反证 A：输出不可写 ⇒ **rc=1** 且点名（正控：同一份实现、路径可写 ⇒ rc=0）

```
===== A: 输出指向不可写路径（父目录不存在）=====
### ./build/mmdm_gui.exe --screenshot build/test-tmp/t28-proof/no-such-dir/a.png --screenshot-size 320x240 ###
rc=1
--- stdout ---
--- stderr ---
This plugin does not support propagateSizeHints()
[FAIL] --screenshot 写不进去：D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t28\build\test-tmp\t28-proof\no-such-dir\a.png（系统找不到指定的路径。）
[FAIL] gui --screenshot: 没有产物落下（rc=1；失败种类见上一行）

ls: cannot access 'build/test-tmp/t28-proof': No such file or directory      <= 一份都没留（连目录都没造）
===== A 还原（同一份实现，路径可写）=====
### ./build/mmdm_gui.exe --screenshot build/test-tmp/t28-proof/a-ok.png --screenshot-size 320x240 ###
rc=0
[OK] gui smoke: … window=517x240, key widgets=13/13 …
[OK] gui screenshot: path=…\a-ok.png size=320x240 requested=320x240 bytes=21174 sha256=06705543ad61… colors=325 nonblank=true scaled=1 platform=offscreen
```

（`scaled=1` 是因为请求的 320 **小于窗口最小宽度**（本机实测 517）：实现把它缩回请求尺寸 ⇒ 「PNG 宽高 == 请求尺寸」这条契约仍然成立，报告里如实写了。）

### 4) 反证 B：`--screenshot-size 0x0` ⇒ **rc=1** 且点名尺寸非法（正控：320x240 ⇒ rc=0）

```
===== B: --screenshot-size 0x0 =====
### ./build/mmdm_gui.exe --screenshot build/test-tmp/t28-proof/b.png --screenshot-size 0x0 ###
rc=1
--- stderr ---
[FAIL] --screenshot 尺寸非法：“0x0”：宽和高都必须 > 0（0 和负数都不行 —— 那截不出图）

$ ls build/test-tmp/t28-proof
a-ok.png                      <= 只有正控留下的那张；0x0 那次什么也没写
===== B 还原（同一个命令，尺寸合法）=====
### ./build/mmdm_gui.exe --screenshot build/test-tmp/t28-proof/b-ok.png --screenshot-size 320x240 ###
rc=0
[OK] gui screenshot: path=…\b-ok.png size=320x240 requested=320x240 …
```

其它非法形态也在测试里逐个点名过：`320x0 / 0x240 / -320x240 / abc / 320 / 320x / x240 / 16777216x10` ⇒ 全部 rc=1 且点名"尺寸非法"、不留文件。

### 5) 反证 C（源码级）：让实现存一张**固定尺寸**的图 ⇒「尺寸等于请求」那条断言**必须红**

源码改动（只在反证现场存在，已还原）：`src/gui/screenshot.cpp` 在 `convertToFormat` 之后加一行
`image = image.scaled(333, 222);`。

**① 先红**（重建后跑那条断言）：

```
$ cd tests && python -m unittest -v test_28_gui_screenshot.ScreenshotInterfaceTest.test_png_is_written_with_the_requested_size_in_its_ihdr
FAIL: test_png_is_written_with_the_requested_size_in_its_ihdr (...)
  File "...\tests\test_28_gui_screenshot.py", line 308, in test_png_is_written_with_the_requested_size_in_its_ihdr
    self.assertEqual((width, height), (320, 240),
AssertionError: Tuples differ: (333, 222) != (320, 240)

First differing element 0:
333
320

- (333, 222)
+ (320, 240) : IHDR 里的宽高必须等于请求的尺寸（--screenshot-size 320x240）：
[OK] gui screenshot: path=…\requested-320x240.png size=333x222 requested=320x240 bytes=6525 sha256=e463a5b09659… colors=298 nonblank=true scaled=1 platform=offscreen
Ran 1 test in 1.012s
FAILED (failures=1)
```

**② 还原**（⚠️ Windows 的 `CopyFile` / `cp` 会让"复制回去"不触发重链 ⇒ **必须 `touch`**）：

```
$ cp build/test-tmp/t28-patch/screenshot.cpp.orig src/gui/screenshot.cpp && touch src/gui/screenshot.cpp
$ sha256sum src/gui/screenshot.cpp
9b85f0e542ad41aea2c283599c948ac88fc7c7597c70aa04b51b9958c861fc46 *src/gui/screenshot.cpp     <= 与改动前逐字节相同
$ MMDM_QT_ROOT=… cmd //c "tools\build.bat"     => [OK] build\mmdm.exe
```

**③ 转绿**：

```
$ cd tests && python -m unittest -v test_28_gui_screenshot.ScreenshotInterfaceTest.test_png_is_written_with_the_requested_size_in_its_ihdr
test_png_is_written_with_the_requested_size_in_its_ihdr (...) ... ok
Ran 1 test in 1.043s
OK
```

### 6) 既有自证**没有**被弄红（票 12/13 的数字一字未改）

```
$ ./build/mmdm_gui.exe --version
mmdm_gui 0.1.0 (MikuMikuDream)
Qt: build 6.11.2 / runtime 6.11.2
rc=0

$ env -u QT_QPA_PLATFORM ./build/mmdm_gui.exe --self-test          # 默认 offscreen
[OK] gui self-test: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=320x200, label(visible=1)=302x182, top-level widgets=1
rc=0

$ QT_QPA_PLATFORM=windows ./build/mmdm_gui.exe --self-test         # 同一份实现，真窗口
[OK] gui self-test: Qt build 6.11.2 / runtime 6.11.2, platform=windows, window=320x200, label(visible=1)=302x182, top-level widgets=1
rc=0

$ ./build/mmdm_gui.exe --smoke-test                               # 票 13 的验收，13/13
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
（13 行 [OK] <objectName> … 逐条在位）
rc=0
```

### 7) 全量（**合 master 之后**）

```
$ MMDM_QT_ROOT=… cmd //c "tools\test.bat"
…
Ran 783 tests in 227.428s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 783 个用例全部通过
[OK] tests
```

本票自己那 19 条单独跑：`Ran 19 … OK … [SKIP-CENSUS] 0 条`；
**按裁决补完 §11 的三处之后**再全量一次：`Ran 786 tests in 225.285s / OK / [SKIP-CENSUS] 0 条`；
票 22 的 census（`test_directory_census_forces_a_decision`）在合并后是 **ok**（见下）。

**合 master 之前那条 census 红是"基线陈旧"，不是本票的**（我做了源码级实验，结论与 tech lead 一致）：
本票基线 `42ea8cc` 的 `SOURCE_DIR_OWNERS` 只给 `"gui": ("mmdm_gui.exe",)`，而
`src/gui/CMakeLists.txt`（票 13 的 `/WHOLEARCHIVE`，本票一个字没动）把全部模块库整档链进
`mmdm_gui` ⇒ 它的构建图里有 11 个 `src/<dir>` ⇒ census 红。实验：
`git stash push -u -- src/gui`（藏起本票改动、拿走 screenshot.cpp/h）→ 重建 → 那条 census **同样红**
（图里仍是那 11 个目录）；`git stash pop` + 重建 → 同样的红。master 的 `b218b2b` 补了登记表 ⇒ 合完
转绿（`Ran 770 / 1 失败` → `Ran 783 / OK`）。

### 8) 两条实测发现（都写进了 §12）

1. **offscreen 插件没有字体库**（Qt 6.11 不带字体）⇒ 不加提示时画面里的文字全是**豆腐块**：同一个 640x480 窗口
   实测 `4269 字节 / 102 色`；把 `QT_QPA_FONTDIR` 指到 `%SystemRoot%\Fonts` 之后
   `27011 字节 / 282 色`、文字可读。`tools\gui_screenshot.bat` 在 offscreen 下默认这么设
   （调用者设过就不覆盖）。**这是"看起来对"能不能真的看的关键**，所以我把它做进了默认路。
2. **本机有桌面会话**：`QT_QPA_PLATFORM=windows` 下 `--self-test` 是 `platform=windows` /
   `window=320x200` / `label(visible=1)=302x182` / rc=0；截图走**同一行** `grab()`（没有分支），
   本机 125% 缩放下 `scaled=1` 并缩回请求尺寸（实测 `28630 字节 / 231 色`，主题也与 offscreen 不同）。
   三种底片都不一样 —— 这正是**不能**做金值比对的理由。

### 9) 没做成 / 没证到

* 三条**防御性**错误路径没有可复现的触发方式 ⇒ **没证**：`grab()` 返回空 pixmap / `QImage::save(PNG)`
  失败（把 PNG 插件拿掉）/ 产物读回来大小不一致。它们的作用是"失败时不留半成品"，不是本票的判据。
* **真窗口那条路没有进自动化测试**（只在验收里手工跑）：CI / 无桌面机器上它会变成假依赖 ⇒ 测试一律强制
  `offscreen`。这是有意的取舍，请知悉。
* `QT_QPA_FONTDIR` 那个回退：**已按裁决补上**（报告里的 `fontdir=` 字段 + 它自己的用例，见 §11 第 2 条）。
  仍然**不**断言"颜色数变多" —— 那依赖机器，钉它会假红。
* 请求尺寸**小于窗口最小宽度**时画面是被**缩过**的（本机最小宽 517：请求 320x240 得到 `window=517x240`、
  `scaled=1`）。契约（PNG 尺寸 == 请求）成立、报告如实写了 `scaled`，但"看起来对"的忠实度不如
  1:1。要不要改成"请求过小就响亮失败"，我倾向保留现状（**请裁决**）。
* 相对路径的 `--screenshot` 按进程 cwd 解析：**已按裁决补上**（见 §11 第 3 条）。
* 没有在第二台机器上跑过；offscreen 的像素在别的字体 / 主题下会不一样（这正是本票不做金值比对的原因）。

### 10) 三个实测坑（记账，免得下一个人再踩）

1. **cmd 的 `( )` 块里不许出现裸的 `)`**（哪怕在 `echo` 的文本里）：块会被提前结束，
   后面的行**泄漏到顶层**。实测：`tools\gui_screenshot.bat` 的 `mmdm_gui.exe not found` 提示块里
   有一句带括号的提示 ⇒ 那句之后的 `exit /b 1` 变成无条件执行 ⇒ exe 明明在却 rc=1、而且两条提示一行都没打。
   修法：块内提示文本不用圆括号。
2. **复制回去不触发重链**（Windows `CopyFile` 保 mtime；`cp` 某些顺序也一样）⇒ 源码级反证必须
   `cp` + **`touch`** + 重建（见 §5 ②），否则测的是旧二进制。
3. **offscreen 的字体**（见 §8 第 1 条）：不设 `QT_QPA_FONTDIR` 时"布局对、文字全是方块"，很容易被
   误读成"控件树没建好"。

### 11) 裁决落地（tech lead：维持"缩回请求尺寸 + scaled=1"，但补三处小东西）

裁决原文的要点：截图是**给人看**的，拿一张 320x240 的缩略图是合法请求 ⇒ 不为它报错；
关键是**不许默默和请求不一样** —— 报告里 `size=` 与 `requested=`/`scaled=` 都在，人一眼能看出被缩过，
**"如实报告偏离"就是这个契约的正确形状**。

**(1) 报告字段 schema 钉住（钉字段，不钉值）** —— 新用例
`test_the_report_line_keeps_the_deviation_fields_verbatim`：那一行必须同时带
`path= size= requested= bytes= sha256= colors= nonblank= scaled= platform= fontdir=`。
**值不钉**（窗口最小尺寸依赖字体度量：本机实测 517，换个字体就变 ⇒ 钉值就是跨机假红）。

反证（**源码级**：把报告里的 `scaled=%8` 与 `.arg(scaled ? 1 : 0)` 删掉 = 变成**默默缩放**）⇒ 重建 ⇒

```
FAIL: test_the_report_line_keeps_the_deviation_fields_verbatim (...)
AssertionError: 'scaled=' not found in '[OK] gui screenshot: path=…\schema-320x240.png size=320x240
requested=320x240 bytes=6940 sha256=cf0ebd10ada5… colors=299 nonblank=true platform=offscreen fontdir=none'
: 报告那一行缺字段 'scaled='（schema 固定；删掉它 = 默默把偏离藏起来）：
Ran 1 test in 0.986s
FAILED (failures=1)
```

还原（`cp` + **`touch`** + 重建；`sha256sum src/gui/screenshot.cpp` 回到
`9657984b884e9bf4be5e2a84a8ed78de5e1b1e484bf35c3dbe54a2d70c4b51ab`）⇒ 转绿：

★ 口径（2026-09-30 追记）★ 上面那个还原值（`src/gui/screenshot.cpp`）是**当时的检出字节**（CRLF 时代）：**历史转抄、不是判据**。
这类字节今天由 ADR-0016 的**逐路径行尾规则**决定；同一份内容在不同 `core.autocrlf` 下检出的字节不同 —— 这正是行尾政策那一轮要消灭的那件事，所以这种 raw 值**既复算不出来、也不该拿来当判据**（要按字节判它，先给它一条规则）。

```
test_the_report_line_keeps_the_deviation_fields_verbatim (...) ... ok
Ran 1 test in 1.043s
OK
```

**(2) 报告里加 `fontdir=<路径|none>`**（**如实回显**调用者给 Qt 的提示，原样不改分隔符）：

```
$ ./build/mmdm_gui.exe --screenshot … --screenshot-size 640x480                  # 没设 → none
[OK] gui screenshot: path=…\schema-demo-640x480.png size=640x480 requested=640x480 bytes=4269 sha256=01710112d832… colors=102 nonblank=true scaled=0 platform=offscreen fontdir=none

$ QT_QPA_FONTDIR=C:/Windows/Fonts ./build/mmdm_gui.exe --screenshot … --screenshot-size 640x480
[OK] gui screenshot: path=…\schema-demo-fontdir-640x480.png size=640x480 requested=640x480 bytes=27011 sha256=b449d08398de… colors=282 nonblank=true scaled=0 platform=offscreen fontdir=C:/Windows/Fonts

$ cmd //c "tools\gui_screenshot.bat"                                            # bat 的默认路
[INFO] QT_QPA_FONTDIR=C:\WINDOWS\Fonts
[OK] gui screenshot: path=…\mmdm_gui.png size=1280x800 requested=1280x800 bytes=… colors=279 nonblank=true scaled=0 platform=offscreen fontdir=C:\WINDOWS\Fonts
```

用例：`test_the_report_says_which_font_directory_it_was_given`（没给 ⇒ `none`；给了 ⇒ 原样写出来）。
注意这两行的对比（4269 B/102 色 vs 27011 B/282 色）就是"豆腐块 vs 可读" —— 但**没有**断言它（依赖机器）。

**(3) 相对路径按进程 cwd 解析**（文档承诺 ⇒ 现在也钉了）：

```
$ cd build/test-tmp/t28-proof/rel-cwd && <exe> --screenshot rel.png --screenshot-size 320x240
[OK] gui screenshot: path=D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t28\build\test-tmp\t28-proof\rel-cwd\rel.png size=320x240 requested=320x240 bytes=6940 sha256=cf0ebd10ada5… colors=299 nonblank=true scaled=1 platform=offscreen fontdir=none
$ ls -la rel.png   →   -rw-r--r-- … 6940 … rel.png
```

用例：`test_a_relative_path_resolves_against_the_working_directory`（产物落在 cwd 下 / 报告里是绝对路径且就是它 / `sha256` 与那份文件一致）。

**补完后的全量**：`Ran 786 tests in 225.285s / OK / [SKIP-CENSUS] 0 条`（本票 19 条）。
