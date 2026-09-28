# 13: GUI 外壳与无头冒烟

**What to build:** 一个能起来的主窗口骨架，以及一条不显示窗口就能验证它没坏的冒烟。

**Blocked by:** 12

**Status:** done（**1 处跨票守卫登记待裁决**：`tests/run_all.py` 的 census 见 Comments §6 —— 那条守卫专门
"逼人做决定"，而那个文件在本票的禁改清单里）

- [x] 主窗口骨架：菜单、面板、时间轴占位、视口占位
- [x] **无头冒烟**：不显示窗口地构建整个控件树、跑一次布局，断言关键控件存在且没有崩溃
- [x] 冒烟可被 tools 的测试入口调用，失败时非零退出码
- [x] 反证：删掉一个关键控件，冒烟必须红（A：删时间轴 ⇒ 点名 `mmdm_timeline`；B：视口不进布局 ⇒ 点名 `mmdm_viewport`）
- [x] 覆盖 CPython 的嵌入：无头下能执行一段脚本并调用算子（`mmdm_gui --python`）；**代价**是 census 需要你裁决一次（§6）

## Comments

**分支:** `impl/t13-gui-shell`　**基线:** master @ `76f5bbd`
**实现 commit:** `7745c2bc8dcb58f0c0eb6e5b3415912764bce0e6`　**票面 commit:** 本条提交
**解释器:** `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`（3.14.6）
**Qt:** `D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64`（装在与各工作树共享的**主检出** `.dsh` 下；
工作树里用绝对路径指过去 —— 本票的测试默认也会找到那里，见 §3）
**说明:** 所有命令都在工作树 `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t13` 下跑；日志在 `build\logs\`（gitignore）。

### 交付物（都在本票拥有的文件里）

| 文件 | 作用 |
|---|---|
| `src/gui/shell.h`（新） | 骨架的公开面：`MainWindow`、关键控件清单 `key_widgets()`、`menu_titles()`、`smoke_report()`、`widget_dump()` |
| `src/gui/shell.cpp`（新） | 骨架本体：菜单栏 File/Edit/View/Help、两个 dock 面板、时间轴占位、**视口占位**（空的 `resizeGL`/`paintGL` 等价实现，本票不画 3D）；冒烟的三类判据 |
| `src/gui/main.cpp`（改） | 新增 `--smoke-test` 与 `--python <script> [-- args...]`；`--version`/`--self-test` **原样不动**；不带参数开骨架窗口 |
| `src/gui/CMakeLists.txt`（改） | GLOB 收本目录 `.cpp`；**复用** `src/cli/embedded_python.cpp`；算子与模块库 `/WHOLEARCHIVE` 整档链接；Python 链接 + `MMDM_PYTHON_HOME` + 拷 `python3*.dll` |
| `tests/test_13_gui_shell.py`（新） | 8 条用例：冒烟（名字/尺寸/菜单/offscreen）、票 12 数字回归钉、嵌入 CPython 的正控 + 两条反证；skip 纪律（全部候选路径 + 取回命令） |
| `docs/build/qt-gui.md`（**只追加** §11） | 骨架与冒烟怎么跑、`objectName` 契约、skip 的分界、嵌入 CPython、四条反证怎么复现 |

### 1 骨架真的成树（票面第 1 条）

`src/gui/shell.cpp` 的 `MainWindow`：`QMenuBar`（File/Edit/View/**Help**）+ central（视口占位撑满 + 时间轴占位）
+ 两个 `QDockWidget`（大纲 / 属性）+ `QStatusBar`。关键控件**每一个都有 objectName**，清单只有一份
（`key_widgets()`，13 条）—— 冒烟只按名字找控件（`findChild`），不靠指针、下标或截图。

视口 = `ViewportPlaceholder : QWidget`，`resizeGL(w,h)`/`paintGL()` 是**空的**（"等价的空实现"），
`resizeEvent`/`paintEvent` 只是把这两个钩子接上 —— 票 14 换实现（QRhiWidget + D3D11 断言）、不动控件树；
时间轴同理（票 15）。

### 2 无头冒烟（票面第 2 条）：`--smoke-test`

命令与**原始输出**（`build\mmdm_gui.exe --smoke-test`，子进程 `QT_QPA_PLATFORM=offscreen`，
PATH 已前置 `<Qt>\bin`）：

```
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
[OK]   mmdm_menubar [菜单栏]: found=1 menus=4
[OK]   mmdm_menu_file [File 菜单]: found=1 actions=5
[OK]   mmdm_menu_edit [Edit 菜单]: found=1 actions=3
[OK]   mmdm_menu_view [View 菜单]: found=1 actions=3
[OK]   mmdm_menu_help [Help 菜单（票面要求：必须有帮助菜单）]: found=1 actions=2
[OK]   mmdm_central [中央区]: visible=1 size=790x761
[OK]   mmdm_viewport [视口占位]: visible=1 size=790x665
[OK]   mmdm_timeline [时间轴占位]: visible=1 size=790x96
[OK]   mmdm_dock_outliner [面板：大纲（dock）]: visible=1 size=256x761
[OK]   mmdm_outliner_tree [面板内容：大纲树]: visible=1 size=256x745
[OK]   mmdm_dock_properties [面板：属性（dock）]: visible=1 size=222x761
[OK]   mmdm_properties_body [面板内容：属性体]: visible=1 size=222x745
[OK]   mmdm_statusbar [状态栏]: visible=1 size=1280x22
```

判据分三类（写在 `shell.h` 的 `KeyKind` 里，理由也写在代码里）：**Node**（菜单栏/菜单）判"挂了几项"，
**不判几何**（QMenu 只有弹出时才有几何，拿它做尺寸断言等于断言 Qt 的内部时机）；**Widget** 判
"可见 + 尺寸非零 + **在父控件的布局里**"。

> 第三条不是多余的 —— 反证 B 实测：把视口从布局里摘掉，Qt 给它一个默认几何（`visible=1 size=100x64`），
> 只判"尺寸非零"是**绿**的。加了布局归属判定之后它才红（见 §4）。

票 12 的 `--self-test` **一个字都没改**（`tests/test_13_gui_shell.py` 有一条测试钉 `window=320x200` /
`label(visible=1)=302x182` / `top-level widgets=1`）；票 12 那行 printf 里既有的 C4477 警告也**没动**
（它是基线就有的，改别人的行要单独说）。

### 3 冒烟从测试入口可跑 + skip 的纪律（票面第 3 条）

`tests/test_13_gui_shell.py`（新模块，8 条用例）跑的是**子进程**：只断言 rc 与 stdout/stderr，不看像素。
两条环境纪律：

* **自己把 `<Qt>\bin` 前置到子进程 PATH**（本机 PATH 上还有另一份 Qt 会遮蔽 ⇒ 假红）；Qt 位置从 `$MMDM_QT_ROOT` 取，
  按顺序回落：`$MMDM_QT_ROOT` → `<树根>\.dsh\qt\6.11.2\msvc2022_64` → `<主检出>\.dsh\qt\...`（git worktree 共享 `.dsh`）。
* `build\mmdm_gui.exe` 不在 ⇒ **skip**，理由里给全：缺哪个具体文件、**按顺序的全部候选路径**
  （`$MMDM_GUI_EXE`、`<树根>\build\mmdm_gui.exe`；上面那三条 Qt 候选）、取回命令
  （`cmd //c "tools\fetch_qt.bat"` + 带 `MMDM_QT_ROOT` 重建）；**显式指定了 `$MMDM_GUI_EXE`/`$MMDM_QT_ROOT` 却指空 ⇒ 红**。

本机实测（带 Qt 的全量测试入口）——**skip 0 条**：

```
[INFO] mmdm = D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t13\build\mmdm.exe
…
Ran 737 tests in 193.290s
…
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
```

（737 = master 基线 729 + 本票新增 8。**没有新增任何 skip**，所以 `docs/agents/test-disciplines.md`
的基线那行与 `tests/test_02_discipline_docs.py` 的数字都没动。）

### 4 反证 A / B（票面第 4 条：先红 → 还原 → 绿）

驱动脚本 `build/logs/proof-driver.py`（**不进 git**）逐轮"改源码 → 重新 build → 跑冒烟 → 还原"，
四轮全中（完整日志 `build/logs/proof-all.txt`）：

```
[control]      build rc=0
[control-green] mmdm_gui --smoke-test rc=0        <- 正控：正常的树必须绿
[a]            build rc=0                          <- 反证 A：注掉时间轴那三行（new / setObjectName / addWidget）
[a-red]        mmdm_gui --smoke-test rc=1
[FAIL] gui smoke: 1/13 个关键控件没通过（只按 objectName 找，清单在 src/gui/shell.cpp 的 key_widgets()）:
[FAIL]   mmdm_timeline [时间轴占位]: 按 objectName 找不到这个控件（findChild 返回 null：被删了 / 被改名了 / 没挂到窗口这棵树上？）
[FAIL] gui smoke: 见上面逐条点名（rc=1）
[a-restored]   build rc=0
[a-restored-green] mmdm_gui --smoke-test rc=0      <- 还原后转绿
[b]            build rc=0                          <- 反证 B：注掉 central_layout->addWidget(viewport, 1);
[b-red]        mmdm_gui --smoke-test rc=1
[FAIL]   mmdm_viewport [视口占位]: 不在父控件的布局里（有 parent ≠ 进了布局：Qt 会给这种子控件一个默认几何，看起来又有尺寸又可见，但真窗口里它不在该在的位置上）
[b-restored]   build rc=0
[b-restored-green] mmdm_gui --smoke-test rc=0      <- 还原后转绿
```

B 的"先红"在加布局归属判定**之前**是**绿**的（实测 `visible=1 size=100x64`）：这条记录在 `shell.cpp`
的注释里，说明为什么"尺寸非零"不足以代表"真的进了布局"。

### 5 嵌入 CPython（票面第 5 条）：`mmdm_gui --python <script>`

无头建起外壳 + 跑冒烟（冒烟红就不跑脚本），然后执行脚本；`mmdm_gui` 与 `mmdm` **复用同一份实现**
（`src/cli/embedded_python.cpp`）与**同一套算子注册表**（`/WHOLEARCHIVE` 整档链接），所以
`execute_operator`、`FlagScopeError`、退出码约定在两条路上逐字相同（ADR-0007）。

**正控**（`build/test-tmp/t13-gui-shell/drive-operators.py`，调用 `version` 与 `dump_bones`）：

```
[INFO] gui shell 无头建起（13 个关键控件按 objectName 全在）；下面跑脚本：…
[INFO] embedded CPython 3.14.6 (tags/v3.14.6:c63aec6, Jun 10 2026, 10:26:10) [MSC v.1944 64 bit (AMD64)] (home=C:/Users/korac/AppData/Local/Programs/Python/Python314)
GUI_PY_OK version dump_bones 7
RC=0                          （产物 build\test-tmp\t13-gui-shell\dump-bones.jsonl 9950 字节）
```

**反证 C**（脚本调一个不存在的算子）⇒ **rc=1**，stderr 点名那个算子：

```
KeyError: 'unknown operator: no_such_operator_at_all'
[FAIL] python script failed: …proof-unknown-operator.py (exit 1)
```

**反证 D**（越界 flag：`dump_bones … substeps="4"` 而不给 `--profile`）⇒ **rc=2**（与 CLI 同码），点名
flag 与它需要什么，且**不留下半个产物**：

```
mmdm.FlagScopeError: [FAIL] dump_bones: refusing to run because these flags would have no effect here, … : --substeps (it needs --profile <name|path>: …). Add --profile <name|path>, or drop --substeps. The CLI exits 2: rc is the judgement, not 'the run finished'.
[FAIL] python script failed: …proof-refused-flag.py (exit 2)
$ ls …\must-not-exist.jsonl
ls: cannot access '…\must-not-exist.jsonl': No such file or directory
```

### 6 ★ 待裁决：census 守卫要一次"登记决定"（这是本票唯一的红）★

**现象**（带 Qt 的全量入口 `cmd //c "tools\test.bat"`）：

```
FAIL: test_directory_census_forces_a_decision (test_run_all_stale_guard.RealBuildGraphTest.test_directory_census_forces_a_decision)
★ census（票 22：从后缀扩到**目录**）★ src/ 下出现没归类的目录 ⇒ 红；
AssertionError: Items in the first set but not the second: 'core' 'bake' 'export' 'io' 'fixtures' 'physics' 'eval' 'report' 'operators' 'cli' :
  mmdm_gui.exe 的构建图与 SOURCE_DIR_OWNERS 对不上
  （图=['bake','cli','core','eval','export','fixtures','gui','io','operators','physics','report'] 登记=['gui']）
Ran 737 tests in 193.290s
FAILED (failures=1)
```

**为什么**：票面第 5 条要求"无头下能执行一段脚本并**调用算子**"。要调用算子，`mmdm_gui` 就必须链接算子与模块库
（`/WHOLEARCHIVE`，与 `mmdm.exe` 同一条纪律），而 **`src/cli/embedded_python.cpp` 也要编进这个目标** —— 于是
`mmdm_gui.exe` 的构建输入里出现了 11 个 `src/<dir>`，而 `tests/run_all.py` 的 `SOURCE_DIR_OWNERS` 里
`mmdm_gui.exe` 只登记了 `gui`。**这是守卫按设计在工作**：它的报错文本就写着"到 tests/run_all.py 的
SOURCE_DIR_OWNERS 里做决定"。**但那个文件在本票的禁改清单里**（`tests/run_all.py`、`tests/test_run_all_stale_guard.py`），
所以我没有动它，而是把决定摆在这里。

**决定 = 一句话**：`mmdm_gui.exe` 现在消费 `bake/cli/core/eval/export/fixtures/io/operators/physics/report`
（因为它嵌入 CPython 并调用算子，ADR-0007 的同一条路）。

**补丁**（10 行，只在 `tests/run_all.py` 的 `SOURCE_DIR_OWNERS` 里给那 10 个目录加上 `mmdm_gui.exe`；
`gui` 那行不动）——**已验证**：把补丁应用到一份**副本**（`build/logs/run_all_patched.py`，原文件一个字没动），
再用**真的构建图**重放 census 的比较逻辑（`build/logs/census-simulate.py`）：

```
mmdm.exe                                 图=10 登记(现状)=10 ok    登记(补丁后)=10 ok
mmdm_gui.exe                             图=11 登记(现状)=1  RED   登记(补丁后)=11 ok
mmdm_io_selftest.exe                     图=4  登记(现状)=4  ok    登记(补丁后)=4  ok
motion_sampler_key_order_test.exe        图=5  登记(现状)=5  ok    登记(补丁后)=5  ok
补丁后仍对不上的二进制数 = 0
```

```diff
--- a/tests/run_all.py
+++ b/tests/run_all.py
`
-    "bake": ("mmdm.exe",),
-    "cli": ("mmdm.exe",),
-    "core": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe"),
-    "eval": ("mmdm.exe", "motion_sampler_key_order_test.exe"),
-    "export": ("mmdm.exe",),
-    "fixtures": ("mmdm.exe", "mmdm_io_selftest.exe"),
+    "bake": ("mmdm.exe", "mmdm_gui.exe"),
+    "cli": ("mmdm.exe", "mmdm_gui.exe"),
+    "core": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe", "mmdm_gui.exe"),
+    "eval": ("mmdm.exe", "motion_sampler_key_order_test.exe", "mmdm_gui.exe"),
+    "export": ("mmdm.exe", "mmdm_gui.exe"),
+    "fixtures": ("mmdm.exe", "mmdm_io_selftest.exe", "mmdm_gui.exe"),
     "gui": ("mmdm_gui.exe",),
-    "io": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe"),
-    "operators": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe"),
-    "physics": ("mmdm.exe", "motion_sampler_key_order_test.exe"),
-    "report": ("mmdm.exe",),
+    "io": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe", "mmdm_gui.exe"),
+    "operators": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe", "mmdm_gui.exe"),
+    "physics": ("mmdm.exe", "motion_sampler_key_order_test.exe", "mmdm_gui.exe"),
+    "report": ("mmdm.exe", "mmdm_gui.exe"),
```

**替代方案**（如果你更想要"现在就是全绿"）：把 `src/gui/CMakeLists.txt` 里那三块（`embedded_python.cpp` 源、
`mmdm_operators + MMDM_MODULE_LIBS` 的整档链接、Python 链接）删掉、`main.cpp` 的 `--python` 一并删掉，
子树就只剩 `src/gui`，census 当场转绿 —— 代价是票面第 5 条**不交付**。我选了交付功能、把决定交给你。

> 我**没有**选择的两条路，理由写在这里免得被当成没想过：
> ① 把"能调算子的那一半"做成运行时加载的 DLL/插件 —— 那样 `mmdm_gui.exe` 确实不消费那些目录、census 也绿，
> 但那是一个**不受陈旧守卫保护的二进制**（`guarded_binaries` 只收 `*.exe`）：改了 `src/eval` 之后
> `mmdm_gui --python` 会拿旧 DLL 跑出假绿。用一个盲区换一条绿，不划算。
> ② 把模块源码拷到 `build/` 下再编进 GUI（图的目录就只剩 `gui`）—— 那是**把真实依赖藏起来**，
> 正好是这条守卫要防的事。

### 7 没做成 / 没证到 / 需要你知道的

* **census 那一条红**（§6）：功能交付完整，但守卫登记要你裁决。带 Qt 的全量入口现在是
  `Ran 737 tests … FAILED (failures=1)`，那 1 条就是它。
* **骨架的"真窗口"样子我没看过**（原因**不是**环境，是**默认值**）：本机**有**交互式桌面会话
  （`SESSIONNAME=Console`；`query session` = `console korac 1 Active`；`explorer.exe 988 Console` 在跑），
  但 `src/gui/main.cpp`（票 12 写的）在 `QT_QPA_PLATFORM` **为空时自己设成 `offscreen`** ⇒ **默认路径就是
  offscreen** —— 那是默认值，不是能力，也不是"这台机器没有桌面"。显式要 windows 平台就能建出真窗口：
  ```
  $ QT_QPA_PLATFORM=windows build\mmdm_gui.exe --self-test
  [OK] gui self-test: … platform=windows, window=320x200, label(visible=1)=302x182, top-level widgets=1    rc=0
  $ QT_QPA_PLATFORM=windows build\mmdm_gui.exe --smoke-test
  [OK] gui smoke: … platform=windows, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help    rc=0
  [OK]   mmdm_viewport [视口占位]: visible=1 size=820x651      # 真窗口下几何也是非零的
  [OK]   mmdm_timeline [时间轴占位]: visible=1 size=820x96
  [OK]   mmdm_dock_outliner [面板：大纲（dock）]: visible=1 size=256x747
  [OK]   mmdm_dock_properties [面板：属性（dock）]: visible=1 size=196x747
  [OK]   mmdm_statusbar [状态栏]: visible=1 size=1280x20
  ```
  **仍然没证到的**是"用眼睛看"：我没截过图、没比对过像素，骨架在真窗口里长得好不好看没人看过
  （那是票 28 的活）。验收走的仍然是 **offscreen**（本票的冒烟是无头冒烟），`main.cpp` 的默认值
  **一个字没改**（票 12 的决定，有测试钉 `platform=offscreen`）。
* **`mmdm_gui` 的构建输入现在包含 `src/cli/embedded_python.cpp`**（复用而非抄第二份）：改它会让
  `mmdm.exe` 与 `mmdm_gui.exe` 都变旧 —— 这是对的（两者真的都消费它），也是 §6 那个 census 的另一半原因。
* 视口/时间轴是**占位**：`resizeGL`/`paintGL` 是空的，本票不画 3D（票 14/15）。占位 widget 里的
  提示文字（`mmdm_viewport_hint` / `mmdm_timeline_hint`）**不在**关键控件清单里（它们不是骨架的契约）。
* 票 12 那行 printf 的 **C4477 警告（qsizetype 当 %d 用）保留原样**：它在基线就存在，改它就是改别人的行；
  本票新写的 printf 都做了 `static_cast<int>`，所以构建警告数**没有增加**（仍是 1 条）。

### 8 skip 与红的分界：现场（票面第 3 条最容易做错的地方）

**skip 的现场**：把本模块拷到一棵"没有 `build/mmdm_gui.exe`"的树里跑（`build/logs/skipdemo/`，
就是干净克隆 / 没装 Qt 机器的形态）——**每条用例各自 skip 一次**，8 条**理由完全一样**且都带全：

```
test_smoke_is_green_and_names_every_key_widget (...) ... skipped '缺 D:\Koracan\…\skipdemo\build\mmdm_gui.exe（或它运行所需的 <Qt>/bin）：GUI 目标只在 MMDM_QT_ROOT 通过 tools/verify_qt.py 的钉死校验并被构建过之后才存在 —— 干净克隆 / 没装 Qt 的机器上它本来就不该在。
     <树根>/build/mmdm_gui.exe 的候选路径（按顺序找）：
       1) D:\…\skipdemo\build\mmdm_gui.exe -> 不存在（<树根>/build/mmdm_gui.exe（tools\build.bat 的产物））
     <Qt 安装根> 的候选路径（按顺序找）：
       1) D:\…\skipdemo\.dsh\qt\6.11.2\msvc2022_64 -> 不存在（<树根>/.dsh/qt/6.11.2/msvc2022_64（docs/build/qt-gui.md §1 的安装位置））
       2) D:\Koracan\…\mikumikudream\.dsh\qt\6.11.2\msvc2022_64 -> 存在（<主检出>/.dsh/qt/6.11.2/msvc2022_64（git worktree 与主检出共享 .dsh））
     怎么补：
       1) cmd //c "tools\fetch_qt.bat"        （装钉死的 Qt 6.11.2 / win64_msvc2022_64；<repo>\.dsh 已 gitignore，不进 git）
       2) set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\build.bat"
       3) set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\test.bat"'
…
Ran 8 tests … OK (skipped=8)
```

（形态取舍：8 条各自 skip 一次、理由逐字重复，而不是"1 条 skip + 7 条静默返回" —— 后者会让 7 条用例
在环境缺失时**看起来是绿的**，正是纪律第 2 条要防的事。如果你嫌日志长，可以把 8 条收成 1 条 + `subTest`，
那是一句改动。本机（Qt 在）实测 **8 条全跑、0 条 skip**。）

**红的两条现场**（`$MMDM_GUI_EXE` / `$MMDM_QT_ROOT` **显式指定却指空**）：

```
$ MMDM_GUI_EXE=D:/no/such/mmdm_gui.exe <python> tests/test_13_gui_shell.py
AssertionError: $MMDM_GUI_EXE 显式指定了，但它不是一个文件：D:/no/such/mmdm_gui.exe
**显式指定却指空 = 红**（不是 skip）：要嘛改成真的路径，要嘛 unset 它。
     build/mmdm_gui.exe 的候选路径（按顺序找）：
       1) D:/no/such/mmdm_gui.exe -> 不存在（$MMDM_GUI_EXE（显式指定））
       2) D:\Koracan\…\t13\build\mmdm_gui.exe -> 存在（<树根>/build/mmdm_gui.exe（tools\build.bat 的产物））
Ran 8 tests … FAILED (failures=8)     # 退出码 1

$ MMDM_QT_ROOT=D:/no/such/qt <python> tests/test_13_gui_shell.py
AssertionError: $MMDM_QT_ROOT 显式指定了，但它下面没有 bin/：D:/no/such/qt
**显式指定却指空 = 红**（不是 skip）：换机器时路径写错必须当场看得见。
     <Qt 安装根> 的候选路径（按顺序找）：
       1) D:/no/such/qt -> 不存在（$MMDM_QT_ROOT（显式指定））
       2) D:\…\t13\.dsh\qt\6.11.2\msvc2022_64 -> 不存在（<树根>/.dsh/qt/…）
       3) D:\Koracan\…\mikumikudream\.dsh\qt\6.11.2\msvc2022_64 -> 存在（<主检出>/.dsh/qt/…）
Ran 8 tests … FAILED (failures=8)
```

顺带验一次文档里写的那条命令行形状（`--` 之后的参数进脚本的 `sys.argv`）：

```
$ build\mmdm_gui.exe --python …/args.py -- alpha beta
[INFO] gui shell 无头建起（13 个关键控件按 objectName 全在）；下面跑脚本：…
[INFO] embedded CPython 3.14.6 … (home=C:/Users/korac/AppData/Local/Programs/Python/Python314)
ARGV ['alpha', 'beta']
RC=0
```

**最终全量（带 Qt 的测试入口，committed HEAD 上重跑一次）**：

```
$ set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64
$ cmd //c "tools\test.bat"
…
Ran 737 tests in 196.671s
FAILED (failures=1)          <- 就是 §6 那条 census
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 737 个用例，1 个失败/出错
```

### 9 tech lead 裁决落地（2026-09-28）：补登记 + 三处补强 + 先合 master 再验

**裁决一（授权选项 1）**：补 `tests/run_all.py` 的 `SOURCE_DIR_OWNERS` —— 给
bake/cli/core/eval/export/fixtures/io/operators/physics/report 各加 `mmdm_gui.exe`（含原有的 gui 共 11 个目录），
并**在表旁留一句为什么**（GUI 链算子注册表 + 嵌 CPython ⇒ ADR-0007 的算子表在 GUI 里是同一套）。
裁决二（砍掉 CPython 换全绿）**否决** —— 第 5 条勾选项保留。裁决三：先合 master。裁决四：三处补强。
（详细裁决文本见本票的会话记录；下面只记**做了什么 + 原始输出**。）

#### 9.1 合 master（master 已前进到 `813f841`）

```
$ git merge --no-edit master
Merge made by the 'ort' strategy.
 .scratch/gui-motion-editing/issues/11-cli-and-operator-closure.md | 208 +++++++-
 .scratch/gui-motion-editing/issues/25-interleaved-tracks.md       |  17 +
 .scratch/gui-motion-editing/issues/27-invalid-params-exit-code.md |  42 ++
 docs/agents/test-disciplines.md                                   |   5 +
 docs/build/fk-ik-edit-pipeline.md                                 |  78 +++
 tests/test_11_cli_closure.py                                      | 581 +++++++++++++++++++++
 tools/fk_ik_edit_pipeline.bat                                     |  28 +
 tools/fk_ik_edit_pipeline.py                                      | 320 ++++++++++
 8 files changed, 1275 insertions(+), 4 deletions(-)
```

零冲突（票 11 那一坨与 `src/gui/**` / `tests/test_13_gui_shell.py` 零重叠）。

#### 9.2 补登记之后：census 的两个集合**直接印出来**（可重放）

```
$ <python> build/logs/census-report.py         # 用仓库里那份 run_all.py + 真的构建图
ninja 候选：$MMDM_NINJA（未设）; C:\Program Files\Microsoft Visual Studio\18\…\Ninja\ninja.exe -> …
mmdm.exe                               图=10 ok   登记=10  节点=1265  一致
mmdm_gui.exe                           图=11 ok   登记=11  节点=1511  一致
mmdm_io_selftest.exe                   图= 4 ok   登记= 4  节点= 193  一致
motion_sampler_key_order_test.exe      图= 5 ok   登记= 5  节点= 637  一致

对不上的二进制数 = 0（0 = census 用例的 assertEqual 会通过）
```

（补登记之前那一组：`mmdm_gui.exe 图=11 登记=1 RED`，其余三个 exe 不变 —— 见 §6 的模拟输出；
现在 `图=11 登记=11 ok`。）

#### 9.3 守卫的会失败的路径**一个字都没松**（三次原始输出 ×2）

跑的是**真的** census 用例（`<python> tests/run_all.py --pattern test_run_all_stale_guard.py`，
23 条全跑），驱动 `build/logs/ruling1-driver.py` / `ruling1b-driver.py`（**不进 git**）：

**① 正控 → 从 11 个里删掉一个（eval）→ 还原**
```
[patched-green]               rc=0   ★…census… ... ok        Ran 23 tests / OK
[cp1-eval-unregistered-red]   rc=1
    AssertionError: Items in the first set but not the second: 'eval' :
      mmdm_gui.exe 的构建图与 SOURCE_DIR_OWNERS 对不上
      （图=['bake','cli','core','eval','export','fixtures','gui','io','operators','physics','report']
        登记=['bake','cli','core','export','fixtures','gui','io','operators','physics','report']）
    Ran 23 tests / FAILED (failures=1)
[cp1-restored-green]          rc=0   Ran 23 tests / OK
```

**② 造一个真的新依赖（新 src 目录 `src/gui_dep/` 进 `mmdm_gui` 的源表）→ 还原**
```
[cp2-new-dep]                 build rc=0
[cp2-new-dep-red]             rc=1
    File "…\tests\test_run_all_stale_guard.py", line 487, in test_directory_census_forces_a_decision
      "src/ 下出现了没归类的目录：到 tests/run_all.py 的 SOURCE_DIR_OWNERS 里做决定"
    AssertionError: Lists differ: ['gui_dep'] != []
    Ran 23 tests / FAILED (failures=1)
[cp2-restored]                build rc=0
[cp2-restored-green]          rc=0   Ran 23 tests / OK
```

（第一次做②时我把新源码写在 `add_executable(...)` 的**右括号之后** ⇒ cmake 语法错、build rc=2 ——
那是我的脚本写错，不是守卫在红；改正后才有上面这组。原始记录留在 `build/logs/ruling1-all.txt` 里，
免得下次有人把"脚本写错"当"守卫抓到了"。）

#### 9.4 三处补强

1. `tests/test_13_gui_shell.py` 新增 `test_script_arguments_after_the_separator_reach_the_script`：
   `mmdm_gui --python script.py -- alpha beta` ⇒ 脚本 `sys.argv[1:] == ['alpha','beta']` 且 rc=0
   （手工证据不算证据，这条现在有测试）。
2. 没装 Qt 的机器上**保持 8 条 skip**（不改成"1 条 skip + 7 条静默返回"）—— 裁决确认这个选择对。
3. `docs/build/qt-gui.md` 新增 **§11.4 构建图与守卫登记**：`mmdm_gui.exe` 的构建输入覆盖 11 个
   `src/<dir>`，census 要求构建图与 `SOURCE_DIR_OWNERS` 精确相等，改了 GUI 的依赖就顺手改登记
   （并指向票 22/22b 的那条守卫）。原 §11.4「反证」顺延为 §11.5。

#### 9.5 验收（合 master + 补登记 + 三处补强之后）：**全绿**

```
$ set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64
$ cmd //c "tools\test.bat"
…
test_directory_census_forces_a_decision (…RealBuildGraphTest…) ... ok
…
Ran 755 tests in 215.153s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 755 个用例全部通过
[OK] tests
```

（755 = 合 master 后的 746 + 本票 9 条：冒烟 5 + 嵌入 CPython 2 + 反证 2 + 新加的脚本参数 1。
预期你写的是 754 = 746 + 8；那 1 条差就是你裁决四里要的 `--python -- args` 用例。）

### 10 更正（tech lead 指出）+ 真窗口实测

**更正**：我在 §7 曾把"没看过骨架在真窗口里的样子"归因给"本机没有桌面会话" —— **那是错的**。
本机实测（我重跑了这三条）：
```
$ echo $SESSIONNAME                    ->  Console
$ query session                        ->  >console   korac   1  Active
$ tasklist | grep -i explorer          ->  explorer.exe   988 Console   1   286,288 K
```
真正的原因是**代码里的默认值**：`src/gui/main.cpp` 在 `QT_QPA_PLATFORM` 为空时自己设 `offscreen`
（票 12 的决定，注释写着"无头：qtbase 自带 offscreen 平台插件"），所以**默认路径**永远是 offscreen。
显式要 windows 平台就能建出真窗口 —— 我按这个跑了 `--self-test` 与 `--smoke-test`，两条都 rc=0
且几何非零（原始输出见 §7 的那段）。**没有改 `main.cpp` 的默认值**，验收也**继续走 offscreen**
（本票的冒烟是无头冒烟）；要真窗口的调用者显式 `set QT_QPA_PLATFORM=windows` 即可。
