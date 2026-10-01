# Qt GUI：构建与运行速查

## 版本 pin
| 项 | 值 | 写在哪份文件 |
|---|---|---|
| Qt | **6.11.2**（arch **win64_msvc2022_64**、archives **{qtbase}**：Core / Gui / Widgets 都在里面，不用 QML） | `tools/fetch_qt.bat`（装）＋ `tools/verify_qt.py`（收） |
| 安装位置 | `<repo>\.dsh\qt\6.11.2\msvc2022_64` | `tools/fetch_qt.bat` |
| 安装器 | aqtinstall commit `7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4`（= `3.3.1.dev79`），GitHub 归档 tarball sha256 `aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57` | `fetch_qt.bat`（装）＋ `verify_qt.py`（只收这个） |
| 运行时库 | **/MD**（`MultiThreadedDLL`），Debug 配置同样成立 | `CMakeLists.txt` + `cmake/mmdm_common.cmake` 的 `mmdm_assert_md_runtime_library()` |
| 许可正文 | `licenses/Qt-LGPL-3.0.txt` = `da7eabb7…`、`licenses/Qt-GPL-3.0.txt` = `8ceb4b9e…` | `verify_qt.py`（构建时校验，改一个字就红） |
| 逐文件清单 | 13 个文件 sha256（记进 `mmdm_qt_stamp.json`） | `verify_qt.py` |

## 装 Qt
```bat
cmd //c "tools\fetch_qt.bat"      rem 首装约 120 MB：17 MB 安装器 + 约 100 MB Qt
set MMDM_QT_FORCE=1                rem 已装且通过校验时的重装开关
```

* 已装且通过校验 ⇒ 打印 `[INFO] … already installed and verified` 且 rc=0；任何一步失败都不写 `mmdm_qt_stamp.json`。`fetch_qt.bat` 里钉死 `--arch win64_msvc2022_64`、`--archives qtbase`、`--index-url https://pypi.org/simple`、`SETUPTOOLS_SCM_PRETEND_VERSION` 与 tarball 的 sha256。
* 退出码：`1` 缺 python、`2` 缺校验脚本、`3` venv、`4` pip、`5` 缺 aqt.exe、`6` aqt 安装失败、`7` 装出来的 Qt 没通过校验、`8` 下载失败、`9` tarball 哈希不符、`10` 建目录失败、`11` 安装器版本不符。

## 构建
```bat
set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64
cmd //c "tools\build.bat"          rem 透传成 -DMMDM_QT_ROOT
cmd //c "tools\test.bat"
cmake -DCMAKE_BUILD_TYPE=Debug …    rem Debug 配置同样成立
```

* `MMDM_QT_ROOT` **未设或空串** ⇒ GUI 整体跳过、退出码 0：`-- [INFO] 跳过 GUI：未设置 MMDM_QT_ROOT（缺钉死的 Qt 6.11.2 win64_msvc2022_64；装法见 docs/build/qt-gui.md）`，随后 `[OK] …mmdm.exe`。指向**通过校验**的安装 ⇒ `-- [OK] Qt 校验通过：…（Qt 6.11.2 / win64_msvc2022_64 / archives=['qtbase'] / aqtinstall git+7e5a5c3d95cf (=3.3.1.dev79) / 13 个文件逐字节一致 / 许可正文 2 份 sha256 一致）` ＋ `find_package(Qt6)` ＋ 产出 `build/mmdm_gui.exe`。
* `MMDM_QT_ROOT` 指向**不存在的目录** ⇒ configure 红（rc≠0）：`CMake Error … MMDM_QT_ROOT 指向的不是一个目录：…`；指向**存在但校验不过**的目录 ⇒ configure 红（rc≠0）：`CMake Error … MMDM_QT_ROOT 没通过钉死的 Qt 校验（tools/verify_qt.py rc=2）：…` ＋ 每条 `[FAIL]`。两种情况都不许退化成「跳过 GUI」。
* `mmdm_gui.exe` 的构建输入覆盖 `bake / cli / core / eval / export / fixtures / gui / io / operators / physics / report` 这 11 个 `src/<dir>`；改 GUI 依赖要同步 `tests/run_all.py` 的 `SOURCE_DIR_OWNERS` 里 `mmdm_gui.exe` 那一行（`tests/test_run_all_stale_guard.py::test_directory_census_forces_a_decision` 要求构建图与登记表精确相等）。
* 陈旧守卫把 `build\mmdm_gui.exe` 当受守卫的二进制：改过源码必须先 `cmd //c "tools\build.bat"` 再跑测试，否则 `tests\run_all.py` 以 rc=2 拒绝。

## 跑 GUI
```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
build\mmdm_gui.exe --version                  rem 编译期 / 运行期 Qt 版本
build\mmdm_gui.exe --self-test                rem 无头自检：window=320x200 / label(visible=1)=302x182
build\mmdm_gui.exe --smoke-test               rem 无头冒烟：整棵控件树 + 按 objectName 的断言
build\mmdm_gui.exe --python script.py -- a b  rem 无头建起外壳后跑嵌入 CPython 脚本
```

`QT_QPA_PLATFORM` 为空时进程自己设 `offscreen`；要看真窗口由调用者显式 `set QT_QPA_PLATFORM=windows`（此时 `--self-test` ⇒ `platform=windows, window=320x200, label=302x182`、rc=0）。只依赖 `Qt6Core.dll` / `Qt6Gui.dll` / `Qt6Widgets.dll`（动态链接）；SDK 布局下把 `<Qt>\bin` 放进 `PATH` 即可，`plugins/`（含 `platforms/qoffscreen.dll`）不用额外设置。

## 冒烟 `--smoke-test`
* 无头、不显示窗口；建整棵控件树 + `show()` + 事件处理；只按 `objectName` 断言（清单唯一来源 `src/gui/shell.cpp` 的 `key_widgets()`，13 条），`menus=File,Edit,View,Help`。全绿时每个控件印一行；不通过 ⇒ 点名那个 objectName 且 **rc=1**。判据三类：`Node`（菜单栏 / 菜单判挂了几项，不判几何）、`Widget`（可见 + 尺寸非零 + 在父控件的布局里）。
* 测试入口 `tests/test_13_gui_shell.py`：子进程 `mmdm_gui --smoke-test` / `mmdm_gui --python`，看 rc 与 stdout/stderr；Qt 从 `$MMDM_QT_ROOT` 取，测试自己把 `<Qt>\bin` 前置到子进程 PATH。
* 找不到 exe 时 **skip**，理由里列出：缺哪个文件、按顺序的全部候选路径（`$MMDM_GUI_EXE` → `<树根>\build\mmdm_gui.exe`；`$MMDM_QT_ROOT` → `<主检出>\.dsh\qt\6.11.2\msvc2022_64` → `<树根>\.dsh\qt\6.11.2\msvc2022_64` → 祖先链上的 `.dsh\qt\...`）、以及取回命令 `cmd //c "tools\fetch_qt.bat"` + 带 `MMDM_QT_ROOT` 重建；显式给了 `$MMDM_GUI_EXE` / `$MMDM_QT_ROOT` 却指空 ⇒ **红**。
* 本机跑法：`set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64` ＋ `cmd //c "tools\test.bat"`。失败路径（源码级，改完必须重建）：注掉 `src/gui/shell.cpp` 里 `new TimelinePlaceholder` / `setObjectName` / `addWidget` ⇒ rc=1 且点名 `mmdm_timeline`；注掉 `central_layout->addWidget(viewport, 1);` ⇒ rc=1 且点名 `mmdm_viewport`（「不在父控件的布局里」）。

## 窗口接线（票 01：会话搬进窗口）
```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
build\mmdm_gui.exe                            rem 不带参数 = **产品窗口**（真窗口；菜单就是真的）
build\mmdm_gui.exe --window-probe --window-op trigger:mmdm_action_new_project
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op frame:0 --window-op frame:5 --window-op select:3 --window-op undo --window-op redo
set MMDM_FILE_DIALOG_ANSWERS=assets\fixtures\single-joint-pendulum.pmx;assets\fixtures\single-joint-pendulum.vmd
build\mmdm_gui.exe --window-probe --window-op open-model: --window-op open-motion:
build\mmdm_gui.exe --window-probe --window-op trigger:mmdm_action_export_baked_vmd
```

* **默认窗口（不带参数）自己持有会话**：`MainWindow` 里是 `AppSession`（`src/gui/app_session.{h,cpp}`）——
  它持有 `TimelineSession`（装载 / 逐帧求值 / 撤销栈）+ 选择状态，对外是一组**命令**，每条命令返回一份
  **结论**（`AppOutcome`：ok + 点名文本 + 可判据的量 + **恰好一行**命令日志）。状态栏 / 时间轴 / 视口 /
  属性面板 / 探针读的都是**同一份**结论（控件与探针不会漂）。
* **动作清单只有一份**：`src/gui/app_session.h` 的 `app_actions()`（★票 10★ 起 **16 项**：票 09 的 15 项 + 「对齐会话相机」；票 09 自己那一步是 14 -> 15 = 「物理预览」）。中文只是显示文本，
  **稳定名**（`mmdm_action_*`，= `QAction::objectName`）才是键；探针按它 `QAction::trigger()`。
  它与 `key_widgets()`（票 13 的 13 条）是**两张表**：本票**没动** key_widgets（13/13 照旧）。
  菜单里没有「（票 N）」这种化石后缀；**还没实现**的那两项（导出烘焙 VMD = 票 05 / 打关键帧 = 票 03）
  **不是死项**：触发时 ok=false + 点名「这一票还没做（票 0X）」。
  （★ 票 02 ★ 把「导入 PMX · VMD / 打开工程 / 保存工程」变成真的了：ticket 从 2 变成 0，见下面那一节。）
* `--window-probe`（无头、offscreen）：按顺序跑 `--window-op` 的脚本。op 语法：
  `trigger:<动作稳定名>`（**真的** `QAction::trigger()`，不是直接调命令）/ `open-model:<path>` /
  `open-motion:<path>` / `open-project:<path>` / `save-project:<path>`（**路径留空 = 走文件对话框**，
  答案来自下面的注入 —— 工程文件那两个 op 是票 02 加的）/ `frame:<n>` / `undo` / `redo` /
  `select:<骨下标>`；未知 op 文本 ⇒ rc=2 并点名（不猜）。
* 判据三样：① 每条 op 让命令日志长**恰好一行**（没接上 ⇒ 0 行 ⇒ **点名**那个动作、rc=1）；
  ② 会话状态（`has_session / has_model / has_motion / frame / start / end / load_end / undo_depth /
  undo_cursor / selected_bone / bones`）；③ **要上传的那批字节**的 sha256（`ViewportScene` 指纹）。
  offscreen 拿不到 RHI ⇒ 上传账本是空的，这里印的是"要上传的那份"——与真窗口 `set_scene()` 交出去的
  是**同一份装配实现**（`build_viewport_scene_from_session`，与 `--viewport-dump` / `--gizmo-dump`
  同一条口径）；探针另外要求"控件里那份指纹 == 结论里那份"（逐字相同）。
  命令自己**点名拒绝**的 op（打不开的文件 / 越界帧 / 空栈撤销 / 对话框答案队列空）⇒ **rc=1**；
  没实现的菜单项是**这一轮设计好的**拒绝 ⇒ 不算红（判据函数 `check_window_op()` 里那一格）。
* `$MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...]`（**测试注入**；唯一实现在 `app_session.cpp` 的
  `FileDialogAnswers`）：路径留空的文件动作按顺序取下一个答案，并打一行 `[INFO] 文件对话框注入：…`
  （这一行**不进**命令日志 —— 否则"每条 trigger 恰好一行"会被它污染）；**队列空 ⇒ 点名拒绝**
  （不许静默当成「用户取消了」）。★ 票 02 之后 ★：**没注入**时的裁决搬到对话框薄壳那一层
  （`gui/file_dialogs.cpp`）：真窗口 ⇒ 弹真 `QFileDialog`；无头 ⇒ 点名拒绝（见下面那一节）。
* 反证（改了源码必须重新 build，否则是陈旧二进制；原始输出在票面 Comments）：**A** 注掉
  `src/gui/shell.cpp` 的 `build_menus()` 里那一行 `QObject::connect(...)`；**B** 把它接到一个
  **空 lambda** —— 两种都让 `trigger:mmdm_action_new_project` 报 `log_delta=0`、**点名**那个动作、
  rc=1。A 与 B 共用**同一个**判据函数（`src/gui/main.cpp` 的 `check_window_op()` 的「恰好一行」规则）。
* 实测（本机，offscreen）：14 个动作全触发一遍 ⇒ `log_lines=16`（每条 op 恰好 +1，rc=0）；
  `single-joint-pendulum` 第 0 帧 vs 第 5 帧的指纹不同（`459c46be…` vs `1f65c5ff…`，全长见票面）；
  `.dsh/tda/miku.pmx`（206 根骨 / 25164 顶点）+ `.dsh/lamb/lamb-long.vmd`（0..7191 帧）装载后
  第 0 帧 vs 第 10 帧的指纹也不同。`tests/test_59_window_wiring.py`（31 条，
  `Ran 31 tests / OK / 跳过 0 条`）。

## 文件动作的真对话框与错误面（票 02）
```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
rem ① 无头：路径从**注入队列**来（票 01 立的规矩；票 02 把它接到了菜单上）
set MMDM_FILE_DIALOG_ANSWERS=assets\fixtures\single-joint-pendulum.pmx;assets\fixtures\single-joint-pendulum.vmd
build\mmdm_gui.exe --window-probe ^
    --window-op trigger:mmdm_action_import_pmx_vmd ^
    --window-op trigger:mmdm_action_import_pmx_vmd
rem ② 无头：工程文件（打开 / 保存都走**既有**的工程文件实现）
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op frame:5 --window-op save-project:build\logs\demo.project.json
build\mmdm_gui.exe --window-probe ^
    --window-op open-project:build\logs\demo.project.json ^
    --window-op save-project:build\logs\demo-again.project.json
rem ③ 失败面（两条点名：包装器那一层 / 命令那一层）
build\mmdm_gui.exe --window-probe --window-op open-model:        rem 没注入 + 无头 ⇒ 点名拒绝
set MMDM_FILE_DIALOG_ANSWERS=assets\fixtures\no-such-model.pmx
build\mmdm_gui.exe --window-probe --window-op open-model:        rem 注入了一个不存在的文件 ⇒ 包装器点名拒绝
rem ④ 真窗口（**交互路**：这里弹的是**真** QFileDialog）
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe
```

* **薄壳一层**（`src/gui/file_dialogs.{h,cpp}`）：`ask_file()` 是"路径从哪来"的**唯一**入口 —— 两条路
  从这里分岔，然后交出**同一个** `FileDialogResult`（两条路也走**同一条命令**）：
  * **注入路**：`$MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...]`（读那个环境变量的地方仍然只有票 01 的
    `FileDialogAnswers` 一处 —— `file_dialogs.cpp` 里一行 `getenv` 都没有），按顺序取下一个答案；
  * **交互路**：**真** `QFileDialog`（`getOpenFileName` / `getSaveFileName`；标题 / 过滤器 / 默认名都
    来自 `file_dialog_request(kind)`）；
  * **无头（platform=offscreen）+ 没注入 ⇒ 点名拒绝**：无头下**绝不**弹模态框 —— 没有人可点，
    `QFileDialog::exec` 会永远等下去（那是"挂住"，比红更坏：它没有结论）。报错里给出两条驱动办法。
  * **交出去之前做存在性检查**：打开 ⇒ 文件必须在、且是普通文件；保存 ⇒ 目标**目录**必须在、目标不是
    目录。这一层就是票 02 的**反证 A** 钉的那一条：摘掉它，"对话框包装器点了名"这条判据当场红
    （rc 非零 / 不留半成品那两条由命令那一层兜底 —— 这是如实登记）。
  * 探针每问一次路打一行
    `[DIALOG] kind=… what='…' filter='…' source=queue|dialog|offscreen|cancel|*-rejected path='…'`
    （外加注入那条 `[INFO] 文件对话框注入：…`）。两行都**不进**命令日志。
* **`导入 PMX · VMD` = 一个对话框 + 按扩展名分支**：过滤器 `模型 / 动作 (*.pmx *.vmd)`；
  `.pmx` ⇒ 新会话 + 装上模型（`open_model` 那条命令）；`.vmd` ⇒ 装进**当前**会话的动作
  （`open_motion`；**没有模型 ⇒ 点名拒绝**）；别的扩展名 ⇒ 点名拒绝（不猜"大概是想导入模型"）。
* **`打开工程` / `保存工程` 走既有的工程文件实现**：`open_project(path)` = `TimelineSession::open()` 的
  `project_load_path` 那一支；`save_project(path)` = `TimelineSession::save_project()` —— 本票**没有**
  第二份读写实现。判据（`tests/test_60_file_actions.py`）：① 与
  `--timeline-dump --project-load <同一个文件>` 的会话状态**逐字段对账**（start / 活末帧 / 装载记录 /
  模型名 / 骨数 / 帧 / 撤销 depth+cursor / `project.loaded` / `load_path` / `record_end`）；
  ② 存 → 读 → 再存**逐字节相同**（sha256 由 Python 自己算）。另外两条：工程文件那条路**要上传的那批
  字节**与"模型 + 动作"那条路**逐字相同**；`.dsh/tda/miku.pmx` + `.dsh/lamb/lamb-long.vmd` 的真资产
  （206 根骨 / 活末帧 7191）也一样逐字节往返。
* 工程文件里记的**游标帧**（`viewport.frame`）在装载时被恢复（读出口 `TimelineSession::project_frame()`，
  票 02 加的那一格）；不在活范围里 ⇒ 停在起始帧并**点名**，不静默夹取。
* **错误面**：失败写进**状态栏**（`失败：<点名文本>` —— 带文件名与原因）+ **stderr 一行**（同一句）
  + 结论的 `AppOutcome.message`。探针每条 op 之后打一行
  `[STATUS] window op <i> path=<…> from_queue=<0|1> statusbar=<活控件此刻的文本>`（判据读的是**活控件**，
  不是源码里 grep 一句话）。
  **本票不弹模态消息框**：无头下没有人可点它（探针会挂住），真窗口下状态栏 + 那句点名已经够用 ——
  模态框还会把"失败"变成"等人点一下"。
* 新 op：`open-project:<path>` / `save-project:<path>`（**路径留空 = 走文件对话框**）—— 于是"打开 /
  保存工程"这两条命令在无头下也有判据。
* 反证（真做；原始输出在票面 Comments）：**A** 让包装器**不做存在性检查**就交出去 ⇒「不存在的文件必须
  点名」那条红；**B** 让「没有模型就导入 VMD」**静默当成成功** ⇒ 那条红。A 与 B 走**同一个**判据函数
  （`tests/test_60_file_actions.py` 的 `assert_named_refusal()`）。
* 实测（本机，offscreen，原始输出见票面）：一个对话框两次导入（过滤器同时收两种扩展名）；
  `[DIALOG]` / `[STATUS]` 行；工程文件逐字节往返（夹具 + 真资产）；失败路径逐条点名 + rc 非零。
  `tests/test_60_file_actions.py`（27 条，`Ran 27 tests / OK / 跳过 0 条`）。

## 会话归一 + 大纲 + 属性面板（票 03）
```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
rem ① 会话归一：经视口拖一次 —— 两边的摘要与"要上传的那批字节"必须**逐字**相同
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op frame:0 --window-op select:1 ^
    --window-op grab:translate:world:axis:0:640,780:640,700
rem ② 大纲：点第 r 行（0 = 模型，r = 骨 r-1）；行数 = 1 + 骨数（现读会话）
build\mmdm_gui.exe --window-probe --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op outline:3 --window-op outline:0 --window-op pick:640,780
rem ③ 属性面板：改一个数 -> 写回缝 -> 一步撤销（^ 是 cmd 的行继续符）
build\mmdm_gui.exe --window-probe --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op select:1 --window-op pose:pz:2 --window-op undo --window-op redo
rem ④ 打关键帧（菜单项；ticket 已经从 3 变成 0）；失败路径：没有选中骨 ⇒ 点名拒绝
build\mmdm_gui.exe --window-probe --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op select:3 --window-op trigger:mmdm_action_keypose --window-op undo --window-op redo
build\mmdm_gui.exe --window-probe --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd --window-op pose:pz:1
rem ⑤ 真窗口（眼睛看的那一路）
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe
```

* **为什么先做"会话归一"**：`GizmoSession` 原来**自己**装一份 `TimelineSession`（`open()` 会再读一遍盘）。
  窗口再持有它 = **两份 Scene 必然漂**（本仓点名的缺陷形状）。票 03 把它改成**借用**：
  `GizmoSession::adopt(TimelineSession&, request)` + `TimelineSession& timeline()`，会话的**所有者**
  是 `AppSession::session_`（唯一一份）。无头 / CLI 那两条路（`run_gizmo_session`、`--gizmo-window`）
  自己在**栈上**开一份交给它（`open_own_gizmo_session()`）—— 那两条路形状不变。
  判据（`[GIZMO]` 行）：拖一次之后 `gizmo_digest == conclusion_digest`、`gizmo_upload ==
  conclusion_upload`，而且**两边与拖之前都不同**（"真的写了"才算判据，不然是空转）。
  谁再自建一份（或在 `AppSession` 里另开一个）⇒ 这两格当场变 0（票面反证 1 的原始输出）。
* **选择状态只有一份**：住在 `GizmoSession::selection_`。大纲点一行（`select_bone` / 模型那一行
  `select_model`）与视口拾取（`pick`）落地的是**同一个** `selected_bone`、**同一个**结论
  （`AppSession::select_index()` 是唯一一份结论拼写）—— `AppSession` 里**没有**第二份
  `selected_bone_` 成员。
* **大纲**（`src/gui/outliner.{h,cpp}`）：粘在既有的 `mmdm_outliner_tree` 上（票 13 的键位契约一个
  字都没动）。行**现读会话**：行 0 = 模型、行 r ≥ 1 = 骨 r-1（`1 + N` 行）。点一行 = **一条命令**
  （控件只把"点了第几行"交给回调；程序化刷新不触发回调 —— 否则会成环）。行号不存在 ⇒ **点名拒绝**
  （"活控件里现在有 N 行"），不静默。
* **属性面板**（`src/gui/properties_panel.{h,cpp}`）：七个数值框（`mmdm_prop_px` … `mmdm_prop_rw`，
  名单 = `gui/gizmo_session.h` 的 `pose_components()`，**唯一一份**）+ 票 01 那个
  `mmdm_properties_state` 标签（还在原处）。显示的是选中骨**当前帧**的**键空间**位姿
  （`GizmoSession::pose_fields()`：现读求值器 + 与 keypose/拖拽**同一份**换算）。敲一个数（或探针
  `pose:<分量>:<值>`）⇒ 回调 ⇒ **一条命令** `AppSession::edit_pose()` ⇒ `apply_edit_request()`
  ⇒ 一步撤销。**面板不碰 Scene**（`$MMDM_EDIT_BYPASS=direct-write` 那条用例钉着它：面板要是自己
  改 Scene，缝的守卫就没机会拒绝 ⇒ 红）。
* **打关键帧**（`mmdm_action_keypose`，ticket **3 → 0**）：把**这一帧看见的姿态**写成键
  （`GizmoSession` 的 keypose op，键空间换算同一份）⇒ 第 0 帧姿态一个 bit 都不变、要上传的字节也
  不变（"看见什么就写下什么"），undo/redo 走既有栈。动作清单里**只有这一格**从 3 变成 0
  （台账在 `tests/test_59_window_wiring.py` 与 `test_61` 里**双向**判）。
* **探针新增的三行**（每条 op 一行，读的都是**活控件**）：
  `[PROPS] window op <i> bone=… name='…' frame=… has_bone=… fields=7 matched=… live=[px:…,…]
  conclusion=[…] pose_line=…`（控件里的七个数 vs 结论里的七个数；`matched` 比的是**面板显示精度**
  —— QDoubleSpinBox 的 6 位小数）、
  `[OUTLINE] window op <i> rows=… session_bones=… rows_matched=… selected_row=… row_bone=…
  conclusion_bone=… selected_name='…' matched=…`、
  `[GIZMO] window op <i> gizmo_digest=… conclusion_digest=… digest_same=… gizmo_upload=…
  conclusion_upload=… upload_same=… edit_attempted=… edit_wrote=… edit_bypassed=… edit_operator=…
  edit_translation=… edit_rotation=…`。`[STEP]` / `[STATUS]` / `[PANEL]` 三行的 schema 一个字没变。
* 新 op：`pick:<px>,<py>` / `outline:<行号>` / `pose:<分量>:<值>` / `keypose[:<骨名>[:<帧>]]` /
  `drag:…` 与 `grab:…`（与 `--gizmo-op` **同一套**语法，走 `parse_gizmo_op()`，不抄第二份）。
  视口鼠标那一路驱动的是控件要喂进去的**那几个像素**（Qt 事件本身接到控件上是票 04 的活）。
* 实测（本机，offscreen；原始输出见票面）：`pick:640,780` 命中骨 #1 `支点`（判据 `bone`、
  t=26.5543613，候选 4 根 / 命中 1 根）；`grab:translate:world:axis:0:640,780:640,700` 之后
  `edit_wrote=1`、栈 0→1、上传指纹 `459c46b…` → `bc92c1f…`，而两边的摘要/字节**逐字相同**；
  `pose:pz:2` ⇒ 面板上 `live=[px:0,py:0,pz:2,…]`、`motion_set_key`、栈 1/1，`undo` ⇒ 回到
  `pz=0` 且上传指纹回到 `459c46b…`；`trigger:mmdm_action_keypose`（选中骨 #3）⇒ `edit_wrote=1`、
  栈 1/1、第 0 帧七个数**逐字不变**。失败路径逐条点名 + rc 非零（没有选中骨就改数 / 打键 /
  不存在的骨名 / 越界帧 / 不存在的行 / 不认识的分量 / 空栈 undo）。
* `tests/test_61_outliner_and_properties.py`（35 条，`Ran 35 tests / OK / 跳过 0 条`）；
  `key_widgets()` **一条都没加**（13/13 照旧：两块面板粘在既有的 `mmdm_outliner_tree` /
  `mmdm_properties_body` 上）。

## 嵌入 CPython `--python`
```python
import mmdm
print(mmdm.execute_operator("version")["ok"])          # True
mmdm.execute_operator("dump_bones", model="...", motion="...",
                      start="0", end="10", output="...")
mmdm.execute_operator("no_such_operator_at_all")       # 进程非零 + unknown operator + 点名
mmdm.execute_operator("dump_bones", ..., substeps="4")  # 不给 --profile ⇒ rc=2 + 点名 --substeps / --profile
```

`mmdm_gui` 与 `mmdm` 复用 `src/cli/embedded_python.cpp` 与同一套算子注册表（`/WHOLEARCHIVE` 整档链接）；`mmdm.FlagScopeError` 与退出码约定在两条路上逐字相同。

## 截图（给眼睛，不是验收）
```bat
cmd //c "tools\gui_screenshot.bat"                         rem 默认 offscreen，落 build\screenshots\mmdm_gui.png（1280x800）
cmd //c "tools\gui_screenshot.bat" --screenshot-size 640x480
set MMDM_SCREENSHOT_OUT=D:\tmp\shell.png && cmd //c "tools\gui_screenshot.bat"
build\mmdm_gui.exe --screenshot build\screenshots\shell.png --screenshot-size 1280x800
```

* flag：`--screenshot <path.png>`、`--screenshot-size WxH`（默认 **1280x800**，`--help` 里同一个数）、`--help`；PNG 宽高必须等于请求尺寸、两边都 > 0（`0x0` ⇒ rc=1 点名尺寸非法）；失败一律 rc=1 点名（写不进去 / 尺寸非法 / 外壳冒烟先红 / 与别的模式混用），未知参数 rc=2。`tools\gui_screenshot.bat` 默认给 `QT_QPA_FONTDIR=%SystemRoot%\Fonts`；产物默认 `%MMDM_SCREENSHOT_OUT%`；相对 `--screenshot` 按**进程 cwd** 解析（报告印的仍是绝对路径）。
* `tools\gui_screenshot.bat` 退出码：`0` 好、`1` 缺 `mmdm_gui.exe`、`2` 建不出产物目录、`3` 找不到 Qt（列出全部候选）、`4` `$MMDM_QT_ROOT` 显式给了却没有 `bin\`；否则原样透传 `mmdm_gui.exe` 的码（1 = 截图失败、2 = 用法错）。
* 报告的字段 schema 固定（键名与顺序）：`path= size= requested= bytes= sha256= colors= nonblank= scaled= platform= fontdir=`： 示例：`[OK] gui screenshot: path=<绝对路径> size=1280x800 requested=1280x800 bytes=33378 sha256=335e52ef… colors=279 nonblank=true scaled=0 platform=offscreen fontdir=none`
* `tests/test_28_gui_screenshot.py`（18 条）：rc=0；PNG 魔数 + IHDR 宽高 == 请求尺寸；报告 sha256 / 字节数与盘上逐字节一致；路径绝对且就是落盘那个；`nonblank == (colors > 1)`；`requested=` / `scaled=` / `fontdir=` 必须在。失败路径：不可写路径 / 目标是目录 / `0x0` / 与别的模式混用 / bat 的 rc 透传 / bat 遇到错的 `$MMDM_QT_ROOT` / 删掉报告里的 `scaled=`。文档那一半在 `docs/verify/test_doc_qt_gui_screenshot.py`（默认不进全量套件）。

## 视口
```bat
build\mmdm_gui.exe --rhi-probe                                  rem 后端判定（无头）
build\mmdm_gui.exe --rhi-probe --rhi metal                      rem 没有的后端 ⇒ rc=1 点名 metal
set QSG_RHI_PREFER_SOFTWARE_RENDERER=1
build\mmdm_gui.exe --rhi-probe                                  rem WARP ⇒ rc=1 点名 Microsoft Basic Render Driver
set QSG_RHI_PREFER_SOFTWARE_RENDERER=

build\mmdm_gui.exe --viewport-dump build\vp.json --model <pmx> --motion <vmd> --viewport-print-vertices 0
build\mmdm_gui.exe --viewport-dump build\vp.json --model <pmx> --instances "1:t=12,0,0" --frame 5 --start 0

set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --viewport-render --model <pmx> --viewport-shot build\shot.png --viewport-dump build\vp-render.json
```

* flag：`--rhi-probe`、`--rhi <backend>`、`--viewport-dump <file.json>`、`--viewport-render`、`--viewport-shot <png>`、`--viewport-size WxH`、`--viewport-print-vertices <n>`、`--instances "<i>:t=..."`、`--frame` / `--start` / `--end` / `--profile` / `--substeps`。
* 后端判据（唯一实现 `src/gui/viewport_rhi.{h,cpp}`）：`QT_WIDGETS_RHI_BACKEND` 与请求不一致 ⇒ 红；`QSG_RHI_PREFER_SOFTWARE_RENDERER` 非零 ⇒ 红；`rhi->backend()` 必须逐字等于请求的后端；`driverInfo()` 的 `deviceType` 不许是 `CpuDevice`，适配器名含 WARP / Basic Render / Software 也拒。失败 rc≠0、点名、一个像素都不画。
* 注入：`MMDM_VIEWPORT_CORRUPT_VERTEX=<实例号>:<顶点号>:<dx>,<dy>,<dz>`、`MMDM_RHI_BACKEND`（`--rhi` 与它不一致 ⇒ rc=2）；认不出的后端名 ⇒ rc=2；offscreen 下 `--viewport-render` ⇒ rc≠0 点名「根本没有 RHI」且**不留 PNG**。
* 指纹：`viewport_scene_fingerprint()` = 全部实例顶点 float32 紧接索引 u32 的 sha256；dump 的 `fingerprint` 与渲染报告的 `uploaded_fingerprint=` 必须逐字相同（实测 `d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622`）；渲染报告另有 `viewport_pixels=` / `aspect=`。
* 对账与用例：`--viewport-dump` 的实例 0 顶点与 `dump_bones --vertices` 最后一行逐顶点相同；相机矩阵与 `camera_dump --aspect` 逐位相同；无相机键时 `camera_source` + WARN 都说出来。`tests/test_14_viewport.py`（25 个用例）：dump schema / 两个实例 / 实例矩阵能解释顶点 / 指纹独立重算 / `--viewport-size` 改 aspect 就改投影；反证：注入蒙皮顶点、注入语法错与越界、坏 `--instances`、`--rhi metal`、WARP、`QT_WIDGETS_RHI_BACKEND` 带偏、认不出的后端名、`--rhi` 与 `$MMDM_RHI_BACKEND` 不一致、offscreen 下 `--viewport-render`。

## 时间轴 / 擦洗 / 播放
```bat
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --timeline-play 0-24
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --timeline-scrub 30,10,10
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --timeline-scrub 0,1,2 --no-frame-cache
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --frame 7 --end 40 --profile stable --substeps 2
build\mmdm_gui.exe --timeline-probe --model <pmx> --motion <vmd> --timeline-scrub 5,3,5      rem 控件那半，无头
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --timeline-window --model <pmx> --motion <vmd> --frame 7 --timeline-shot build\shot.png
```

* flag：`--timeline-dump <json>`、`--timeline-play <首>-<末>`、`--timeline-scrub <帧号脚本>`、`--no-frame-cache`、`--timeline-probe`、`--timeline-window`、`--timeline-shot <png>`、`--camera-aspect <w/h>`（默认 `1.6f`，`0` ⇒ rc=2 点名，不静默夹取）。
* 注入（只走环境变量，默认不生效；生效时打一行 `[WARN]` 点名它是测试注入）：`MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`、`MMDM_TIMELINE_TIME_BASE=float-fps`、`MMDM_TIMELINE_WRITE_EDIT=<帧>`、`MMDM_TIMELINE_SHRINK_LAST_FRAME=1`；都不设时 dump 里是 `cache_corrupt=none / time_base=integer-frame-over-integer-fps / write_edit=none`。
* `--timeline-dump` 每请求一行，含六个独立 sha256（`bone_sha256` / `world_sha256` / `local_sha256` / `vertex_sha256` / `normal_sha256` / `pose_sha256`，float32 原始字节）+ 合成 `fingerprint`；`world_sha256` 对账 `dump_bones` 的 `{"frame","bone","idx","m"}` 流、`vertex_sha256` 对账 `dump_bones --vertices`；另有 `edit_sha256`、`edit_before_sha256 == edit_after_sha256`、`edit_records_after == 0`、`--timeline-probe` 每步 `edit_records=0`。
* 帧号 → 时刻：整数帧 + 30fps（`core/scene.h` 的 `kTimelineFPS`）；唯一映射 `gui/timeline.h` 的 `frame_time()` 返回有理数 `(frame, 30)`，dump 里 `time={"frame":N,"fps":30,"numerator":N,"denominator":30,"seconds":"%.17g"}`，`seconds` 一次除法算出；播放定时器 33ms（`playback_timer_interval_ms()` = 1000/30）不参与求值。
* 缓存只是加速器：`--timeline-probe --timeline-scrub 5,3,5` 实测 `evaluations=10`（1 次命中），加 `--no-frame-cache` ⇒ `evaluations=12`（0 次命中），两边 `fingerprint` 逐位相同；进程内守卫 `cache_mismatch` / `frame_mismatch` 违反即点名判红。
* 范围：播放 / 擦洗 / 越界的判据是**活**范围 `Scene::timeline.end`（dump 字段 `live_end_frame`），装载记录 `end_frame` 只作诊断、控件报告里那一格叫 `load_end=`；越界擦洗 rc=1、坏参数 rc=2、播放越过活末帧 rc=1（不回绕、不静默夹取）。`--profile` 默认值：时间轴 `stable`（物理真的推进），`dump_bones` 默认 `none`（纯 FK/IK）。`tests/test_15_timeline.py`（32 个用例）。

## 选择 / 拖拽 / 拾取（gizmo）
```bat
build\mmdm_gui.exe --gizmo-dump build\pick.json --model <pmx> --gizmo-op pick:640,300 --gizmo-op pick:100,100
build\mmdm_gui.exe --gizmo-dump build\drag.json --model <pmx> ^
    --gizmo-op drag:translate_x:world:axis:0:600,150:700,150 --gizmo-op drag:rotate_z:world:axis:0:600,150:700,150
build\mmdm_gui.exe --gizmo-probe --model <pmx> --gizmo-op drag:...
```

* op 语法（`--gizmo-op` 可重复、按顺序执行）：`pick:<x>,<y>`、`select:<骨下标>`、`hit:translate|<rotate>:<x>,<y>`、`drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>`、`grab:<同上五段>:<x0>,<y0>:<x1>,<y1>`、`setkey:<骨名>:<帧>:<tx,ty,tz>:<qx,qy,qz,qw>`、`delkey:<骨名>:<帧>`、`keypose:<骨名>:<帧>`、`scrub:<帧>`。handle：`translate_x/y/z`、`translate_yz/zx/xy`、`rotate_x/y/z`、`rotate_view`；space：`world` / `local`；constraint：`axis` / `plane` / `view`（`translate_yz/zx/xy` + `axis`、`rotate_view` + `axis|plane` ⇒ 点名拒绝）；`snap > 0` 时平移取步长整数倍、旋转取度数整数倍。
* flag：`--gizmo-dump <json>`、`--gizmo-op <op>`、`--gizmo-probe`、`--gizmo-window`、`--gizmo-shot <png>`、`--gizmo-shot-before <png>`、`--gizmo-radius <f>`（骨骼胶囊半径，默认 0.4 单位）、`--viewport-size WxH`；数据参数与时间轴同义（`--model / --motion / --start / --end / --frame / --profile / --substeps`）。`--gizmo-probe` 与 `--gizmo-window` 只跑鼠标 op（`pick` / `select` / `hit` / `drag` / `grab`）；数据路径 op（`scrub` / `setkey` / `delkey` / `keypose`）给了 ⇒ 点名拒绝 **rc=2**。
* 注入（只走环境变量，生效时 rc=1 并点名）：`MMDM_PICK_IGNORE_BOUNDS=1`、`MMDM_PICK_NEAREST_BONE=1`、`MMDM_GIZMO_FLIP_AXIS=x`、`MMDM_GIZMO_IGNORE_CONSTRAINT=1`、`MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel`、`MMDM_GIZMO_HIT_NEAREST=1`、`MMDM_EDIT_BYPASS=direct-write`、`MMDM_RESTORE_BYPASS=direct-write`、`MMDM_TAKEOVER_BYPASS=direct-write` / `-mark` / `-restore`。
* 拾取：候选 = `Bone::visible && Bone::user_handleable`（TDA ミク 206 根里 166 根可拾取）；判据 = 骨骼胶囊（射线与 `[head, tail]` 的最近距离 ≤ `radius`，`t` = 最近距离处的射线参数）∪ 世界空间 AABB（把权重指向该骨的蒙皮后顶点全部包进去）；命中集合 = 并集，胜者 = `t` 最小，`t` 相等时 `bone` 判据优先、再取下标小，都没命中 ⇒ `bone = -1`。
* 屏幕空间手柄命中：轴手柄线段 = `P_screen` 到 `project(P + axis * L)`，`L = handle_pixels * world_per_pixel`，`world_per_pixel = 2*z_cam/(p11*height)`（透视）或 `2/(p11*height)`（正交），`handle_pixels=90`；`rotate_view` = 半径 `handle_pixels` 的圆环；最小距离 > `tolerance_pixels`（默认 8）⇒ 未命中，平手按 `gizmo_handle_handles()` 顺序。平面手柄没有屏幕空间命中判据（也没暴露给用户）。
* 对账：`--gizmo-probe` 打出控件与无头孪生两路 `transform_sha256`（必须逐位相同，不一致 ⇒ rc=1 两路指纹并列）；`transform_sha256` = 实现印出来的那 7 个 float32 的 sha256；探针把视口控件 `setFixedSize` 到 `--viewport-size` 再读回真实几何，钉不住 ⇒ 点名失败（offscreen 下自然尺寸 790x665、窗口 1280x800）。CLI 独立生产者：`mmdm dump_bones`、`mmdm dump_bones --vertices`、`mmdm motion_set_key`、`mmdm motion_delete_key`。
* `tests/test_16_selection.py`（23 个）、`tests/test_18_keyframing_loop.py`（22 个）。

## 键空间：拖拽 / 打键交出去的数
* 平移：键 = 看见的局部平移 **−** 静置局部平移；换算唯一实现 `src/gui/gizmo_session.cpp` 的 `rest_local_translation()`：`bone.origin - (bone.parent >= 0 ? skeleton.bones[bone.parent].origin : Vec3{})`（与 `src/eval/skeleton_evaluator.cpp` 的 `initial_translate = origin - parent.origin` 同一份定义），拖拽与 `keypose` 共用。
* 旋转：共用定义 `Quat key_space_rotation(const BonePose &pose) { return pose.anim_rotate; }`（`src/eval/skeleton_evaluator.h:52`）。采样对旋转键做一次 float32 归一化（`quat_normalize`）：盘上的键 `0.382683426 / 0.923879504` → 交出去 `0.382683486 / 0.923879623`（**2 ulp**）；判据写成「float32 逐步模拟 `quat_normalize` 之后逐位相等」，不许放宽容差。交叉校验：CLI `motion_set_key` 的算子日志 `motion_edit.eval: … anim_rotate=(...) -> (...)` 报的旧值必须与 GUI 交出去的数逐位相同。
* 锚用例（`KeySpaceAnchorTest`，骨 `頭`，静置局部平移 = `(0, 0.857599, -0.00845)`）：沿 x 拖 100 像素世界只沿 +x 走；静止姿态打键 ⇒ 键里三个数必须是 0；帧 517 打键后姿态一个 bit 不变。
* 夹具与用例：`assets/fixtures/append-keys.vmd`（`回転付与子` 帧 20）、`assets/fixtures/single-joint-pendulum.pmx/.vmd`（3 个相机键）；`tests/test_19_ik_grab_key_space.py`、`tests/test_19_fold_integration.py`（8 条）。

## 会话相机
```bat
build\mmdm_gui.exe --timeline-dump out.json --model <pmx> --motion <带相机键的 vmd> --timeline-scrub 0,5,15,22,30 --camera-aspect 1.6
build\mmdm_gui.exe --viewport-dump vp.json --model <pmx> --motion <同一个 vmd> --frame 15 --viewport-size 1280x800
build\mmdm_gui.exe --gizmo-dump pick.json --model <pmx> --motion <同一个 vmd> --frame 15 --viewport-size 1280x800 --gizmo-op pick:640,400
build\mmdm.exe camera_dump --motion <同一个 vmd> --start 0 --end 30 --aspect 1.6 --output ref.jsonl
```

* 唯一实现 `src/gui/session_camera.{h,cpp}`：有相机轨 ⇒ `sample_camera(轨道, 帧)`；没有 ⇒ `viewport_default_camera(帧)`（`camera_source == "vmd-key-defaults"`，默认相机只跟 `frame` 字段）。视口侧另有 `--camera <vmd>`。
* 三条出口的 JSON 都有 `camera_source` / `camera_from_track` / 相机矩阵 / `camera_matrix_sha256`（= `view` 16 个 float32 + `projection` 16 个 float32 内存字节的 sha256）。
* 视野角单位是**度**：`camera_dump`（CLI schema）字段名 `fov`，`--gizmo-dump` 字段名 `fov_degrees`，两者是同一个量（`CameraParameters::fov_degrees`，来自 VMD 键的整数度）。读 JSON 判 -0.0 必须用 `json.loads(text, parse_int=float)`（`load_json_text()`），否则 `-0` 丢符号位。
* `tests/test_34_session_camera.py`（22 个用例）；真实产物用例读 `.dsh/ground/collect2/cam-authored.vmd`（5 个键、文件里乱序 0,15,7,26,30）：现场整体不在 ⇒ skip（带全部候选），现场在而文件缺 ⇒ **红**。

## 写回 / 关键帧闭环 / 上传账本
```bat
build\mmdm_gui.exe --gizmo-dump build\wb.json --model <pmx> --motion <vmd> --frame 518 ^
    --gizmo-op setkey:センター:518:1.5,-2.25,3.125:0.1825741858,0.3651483717,0.5477225575,0.7302967433
build\mmdm_gui.exe --gizmo-dump build\range.json --model <pmx> --motion <vmd> --frame 518 ^
    --gizmo-op delkey:センター:518 --gizmo-op delkey:右足ＩＫ:518 --gizmo-op scrub:515
build\mmdm.exe motion_set_key --model <pmx> --motion <vmd> --output out.vmd ^
    --bone センター --frame 518 --translation 1.5,-2.25,3.125 --rotation 0.1825741858,0.3651483717,0.5477225575,0.7302967433

set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --gizmo-window --model .dsh\tda\miku.pmx --motion <vmd> --frame 518 --viewport-size 1280x800 ^
    --gizmo-op "select:2" --gizmo-op "grab:rotate:world:axis:0:723,489:723,589" ^
    --gizmo-shot-before build\logs\t18-window-before.png --gizmo-shot build\logs\t18-window-after.png
```

* 缝 `src/gui/edit_seam.{h,cpp}` 的 `apply_edit_request(session, request, selection, carrier)`：一次 `run_operator_invoke("motion_set_key", params, ctx)`（删键用 `motion_delete_key`），参数 `bone/frame/translation/rotation`（**没有** `model/motion/output`，也**没有** interp）；可变 `Scene` 的唯一出口是 `TimelineSession::scene_for_write_back()`，调用点只有 `GizmoSession::release()` 那一行。
* 产物字节由宿主编码：`draft_from_motion(scene.models[0], camera_motion, UnkeyedPlacement::Anchored)` + `io::write_vmd_bytes(draft.to_vmd_file(), bytes, &write_error, &write_warnings)`，相机段来自 `Scene::camera_keyframes`；判据：GUI 印的 `product_sha256` == CLI 产物文件 sha256，且两边都不等于源。no-op 编辑没有产物（`product_sha256` 为空、`range_recomputed=false`）。
* 编辑之后：`TimelineSession::refresh_after_edit()` 重算并写回 `Motion::max_frame` 与 `Scene::timeline.end`（真实末帧 = 骨 / 形态 / IK 键与场景相机轨帧号的最大值），帧缓存失效，`world_frame_ = -1`（世界打回未建立 ⇒ 从起始帧连续跑到目标帧）；dump 里 `end` 与 `max_frame / timeline_end` 编辑之后不同。
* 上传账本 `Viewport::uploads()`：每次 `build_resources()` 记一条「顶点字节 + 索引字节的 sha256」（与 `--viewport-dump` 的 `scene_fingerprint` 同一实现）+ 缓冲区实际大小 vs 向量大小；要画的字节指纹 ≠ 最后一次上传 ⇒ 控件点名「有人换了场景却没让资源重传（`set_scene()` 才是那条路）。这一次画出来的是**旧几何**」（`Viewport::set_scene` 里 `resources_dirty_ = true`）。
* 逐位对账口径：比 `instances[0]` 的顶点字节 sha256（会话 1 个实例、`--viewport-dump` 2 个实例 ⇒ 聚合 `scene_fingerprint` 不同），相机矩阵 sha256 必须相同。`mmdm.exe inspect --model <pmx> --motion <vmd> --format json` ⇒ ` "max_frame": 515`。
* 真窗口报告：`投递失败=0`（每个按下 / 移动 / 释放都由 `QApplication::sendEvent` 投递，拖动中的移动事件带按下的键）；offscreen 下这条路必须红（`平台 offscreen 的顶层窗口根本没有 RHI（请求后端 d3d11）... 一个像素都没画`）且不留 PNG。`tests/test_33_write_back.py`（22 个）；源码级反证：不调 `run_operator_invoke` 直接改数据 / 产物从编辑前的 `Scene shadow` 取 / 不重算派生量 / 注掉 `world_frame_ = -1` / 注入 `$MMDM_EDIT_BYPASS=direct-write`。

## IK 抓取通道
```bat
build\mmdm_gui.exe --gizmo-dump out.json --model <pmx> --motion <vmd> --ik-graph <file.ikgraph> --ik-graph-out <file>
build\mmdm_gui.exe --timeline-dump out.json --model <pmx> --motion <vmd> --ik-graph <file.ikgraph>
build\mmdm.exe ik_graph_from_model                 rem 建图（独立生产者）
build\mmdm.exe ik_takeover --frame 20              rem CLI 侧对账
```

* `--ik-graph <file.ikgraph>`（`--gizmo-dump` 与 `--timeline-dump` 都认）：会话打开时读一次（唯一解析器 `ik_constraint_graph_from_text` + `ik_constraint_graph_matches_model`）；与模型对不上 ⇒ 装载失败 rc≠0 且点名。`--ik-graph-out <file>`（只在 `--gizmo-dump`）：跑完写会话那份图的文本；没有图却点名要写 ⇒ rc=1。
* 编辑摘要图那一格（`--timeline-dump` 的 JSON 字段 `edit_graph`）：没有图 ⇒ `graph=absent`（点名的取值，不是空字节）；有图 ⇒ `graph=<sha256>`（唯一序列化器写出的文本 sha256）。实测：无图 `b3bc7377…` / 有图 `ebf66548…`，图文本 `dc2fedfd…`。
* 抓 IK 骨自己的 translate 手柄（或对其 `setkey`）⇒ 该帧被接管：Motion 里一条键 + 图里一条标记，**一个事务**（一条撤销条目里两条 delta）；`keypose` / `delkey` 不触发接管。算「接管」的条件：骨是 `Bone::ik.enabled` 且是本会话图里某条约束的目标骨。
* 拒绝（都点名、rc=1、什么都没写）：这一帧 IK 关着（文本来自算子核心 `ik_takeover_ik_off_message`，`SWITCHED OFF` / `NOTHING was written`）、抓 IK 骨的**旋转**手柄、链节骨 + IK-on（由算子拒绝，`tests/test_37_refuse_ik_solved_keys.py`）。没有 `--ik-graph` ⇒ 只写键、不落标记 + 一行 INFO。
* 实测：抓 `左足ＩＫ` translate 手柄 20 像素 ⇒ `amount=0.500129879`，该骨世界矩阵沿手柄轴位移 `0.500129823`（差 5.6e-08）；会话图 == CLI 图 687 字节逐字节相同（sha256 `7ca2814d8b8ff1b7…`）；`.ikgraph` 读→写逐字节相同（fixture 667 字节、miku 10,668 字节）。`tests/test_40_ik_grab_gui.py`（12 条）；控制组 `--frames all` 标 31 帧 vs 单帧只标 `[20]`。

## 工程文件
```bat
build\mmdm_gui.exe --project-save <p.project.json> --model <pmx> --motion <vmd>
build\mmdm_gui.exe --project-load <p.project.json> --timeline-dump out.json
build\mmdm_gui.exe --project-write-motion <out.vmd> --project-load <p.project.json>
build\mmdm_gui.exe --project-write-graph <out.ikgraph> --project-load <p.project.json>
python tests\run_all.py --pattern "test_20_*.py"
```

* 格式：自有**文本 JSON**，`format = "mmdm.project/1"`；图那一格是不透明 blob，版本在 `ik_graph.format = "mmdm.project.ikgraph/1"`。`--project-load` 与会话数据那组旗标（`--model` / `--motion` …）互斥 ⇒ rc=2 点名。
* 成员：`format`、`scene.models[0].reference`（相对路径，基 = 工程文件所在目录，写出去一律 `/`）、`scene.models[0].motion_source`（诊断引用）、`scene.models[0].transform`、`scene.models[0].motion`（动作本身，逐键含 `file_record` / `raw_name_field` / `raw_interpolation`）、`scene.objects`、`scene.camera_keys`、`scene.timeline`（`fps` 钉死 30 / `start` / `end` / `end_live`）、`scene.physics.gravity`、`viewport`（`camera_aspect` / `frame`）、`session`（`profile` / `substeps` / `frame_cache`）、`ik_graph`（`present` / `format` / `source` / `text` 或 `text_hex` / `bytes` / `sha256`）。
* 版本：`format` 比程序新或认不出 ⇒ rc=1 点名两个版本号；缺必需字段（`format` / `ik_graph` / `start` / `motion` / 一条键的 `frame`）⇒ 5 处全部 rc=1 点名字段路径，不用默认值。
* 末帧：装载后从键重算活值（`true_max_key_frame()`），`scene_.timeline.end = 活值`、`scene_.models[0].motion.max_frame = 活值`；dump 判据只许读 `live_end_frame` / `live_max_frame`，`end_frame` 只作诊断。`start` 按文件里的值生效（`start=5` ⇒ 擦第 4 帧点名拒绝）；写盘时写出去的 `end` 是活值。行尾写出去是 LF、读入接受 CRLF（「存→读→再存逐字节相同」是对本程序写出去的文件说的）。
* 二进制字段两条通道：合法 UTF-8 ⇒ `name` / `source` / `text`；否则 ⇒ `name_hex` / `source_hex` / `text_hex`（小写 hex）（`json::quote` 会把不合法 UTF-8 换成 U+FFFD）。
* 未知成员：根 / `scene` / `scene.models[i]` / `scene.timeline` / `scene.models[i].transform` / `viewport` / `session` / `ik_graph` 原样逐字节写回；`motion` 子树、`scene.objects` 每一项、`scene.physics` 点名拒绝。
* 拒绝（rc=1）：`models.size() != 1`、动作 / 变换 / 重力 / 视口里的 NaN / Inf、`ik_graph.bytes` 或 `ik_graph.sha256` 与实际长度 / 摘要不符（点名「这份文件自相矛盾」）。图 blob 内容语义在读入侧不校验，装载那一刻才解析。
* 「没有结论」必须点名：`checked=false` 时 `carrier.unchecked_reason` 非空 —— ① 工程文件里的引用读不到 ② 工程文件没记引用 ③ 会话根本没有动作文件（`--model` 单跑）④ `--motion` 那条路的源字节读不到；`motion_source` 指的文件不在 ⇒ 装载照常。
* `tests/test_20_project_file.py`（18 条，跑法 `--pattern "test_20_*.py"`，实测 `Ran 18 tests / OK / 跳过 0 条`）；全量（带 Qt）`Ran 1138 tests in 454.412s / OK / 跳过 0 条`（基线 1120 + 18）。

## 撤销栈
* 栈 = `src/gui/undo.h` 的 `EditStack`（会话持有，一个 `EditJournal`），只存 delta；事务 = 宿主的一次手势 `begin_gesture(label)` … `end_gesture()`（RAII 的 `EditGesture`）；**0 条 delta 的事务不压栈**；事务外收到 delta ⇒ 点名 + 计数。
* 恢复 = 第二个缝入口 `apply_restore_request()` ⇒ 算子动词 `motion_restore_record`（只走 invoke，无 execute）；载荷 = 整条记录（`file_record` / `raw_name_field` / `raw_interpolation` / 四条曲线 / `physics`）+「这条轨建没建」这一位；任何一条被拒 ⇒ 点名 + **游标不动**。撤销 = `entries[cursor-1]` 的 delta 逆序、每条造一个目标状态（undo：`record_present=had_key`、`record=before`、`drop_track_if_empty=(!had_key && track_created)`；redo：`record_present=has_key`、`record=after`）⇒ **一次** `refresh_after_edit()` ⇒ 游标 ±1。
* 注入：`$MMDM_RESTORE_BYPASS=direct-write` ⇒ rc=1 点名「恢复之后**编辑数据变了**…可是算子 `motion_restore_record` 一次都没跑成 ⇒ 有人绕过了唯一的写回缝」。
* 编辑摘要：`scene_edit_digest()` 版本 `mmdm.edit-digest/2`，覆盖 `ModelInstance::motion.camera_keyframes` 与 `Scene::camera_keyframes`（`digest_camera_keys` 一份实现两处调用）+ 图那一格；`--timeline-dump --model assets\fixtures\single-joint-pendulum.pmx --motion assets\fixtures\single-joint-pendulum.vmd --timeline-scrub 5` 的 `edit_sha256`：旧 `e6cd3286…` → 新 `fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4`（重记一次）。
* `tests/test_17_undo.py`（20 个用例）：擦洗四段 depth 1/1/1/1、cursor 1/1/1/1、`record_calls` 1/1/1/1、栈顶 475 字节四段逐字相同；grab 一次手势 depth=1、`record_calls=1`；新会话空栈（第一条 op 是 `undo` ⇒ rc=1 点名 `没有可撤销的一步（depth=0，cursor=0）`）。

## 校验脚本 `tools/verify_qt.py`
```bat
<python> tools\verify_qt.py --self-test
<python> tools\verify_qt.py --root <repo>\.dsh\qt\6.11.2\msvc2022_64
```

* `--self-test` 把正控与每条反证都跑一遍（本机 14/14 符合预期）；退出码：`0` 通过（并打印 `[OK] Qt 校验通过：…`）、`2` 校验不过（逐条 `[FAIL]`）、`3` 用法错；`CMakeLists.txt` 的 `mmdm_setup_qt()` 把 rc 当**唯一**判据，非 0 就 `message(FATAL_ERROR)`。
* 五组断言与失败路径：① 安装根目录存在且含 `mmdm_qt_stamp.json` —— 目录不存在 / 记录被删。② stamp 的 `qt_version` / `qt_arch` / `archives` / `aqtinstall_commit` / `aqtinstall_version` / `schema` 与 pin 精确相等 —— 版本号改成 `6.11.1`、archives 改成 `[]` 或加一个 `qtdeclarative`、改 aqtinstall commit。③ 安装目录**自己**报的版本（`lib/cmake/Qt6*/Qt6*ConfigVersion.cmake` 的 `set(PACKAGE_VERSION …)`）与 pin 相等 —— 只改 stamp 逃不掉，改安装目录里的版本文件也会被这一条抓住。④ pin 列的 13 个文件都在、sha256 与 stamp 一致、stamp 键集合与 pin 精确相等 —— 删 `Qt6WidgetsConfig.cmake` / `Qt6Widgets.dll`、改一个字节、从 stamp 删一个必需模块、往 stamp 塞多余条目。⑤ `licenses/Qt-LGPL-3.0.txt` 与 `licenses/Qt-GPL-3.0.txt` 的 sha256 与 pin 相等 —— 改一个字节 / 删掉 / 把 `licenses/` 整个挪走。
* 命令级的红：把 `verify_qt.py` 的 `QT_VERSION` 改成 `"6.11.1"`（或改 stamp 里的 `qt_version`）⇒ `tools\build.bat` 在 configure 阶段红；`set MMDM_QT_ROOT=<不存在的目录>` ⇒ configure 红（**不是**跳过）；把 `CMakeLists.txt` 的 `set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")` 改成 `"MultiThreaded"` ⇒ configure 立刻红（`mmdm_assert_md_runtime_library()` 报出当前值）；给 `licenses/Qt-GPL-3.0.txt` 追加一个字节 ⇒ 红。
* `src/gui/CMakeLists.txt` 链了 `Qt6::GuiPrivate`（RHI 头住在 `include/QtGui/6.11.2/QtGui/rhi/qrhi.h`）；删掉这行会让 `src/gui` 编译不过（C1083: rhi/qrhi.h）。运行期仍只有 Qt6Core / Qt6Gui / Qt6Widgets 三个 DLL。

## 窗口的输入口径（票 07：像素只有一个来源 + `--window-shot`）

票 04 §7 登记过两条缺口（**不是**新发现）：① **拾取**（`GizmoSession` 的像素 -> 射线）还用票 01 那个
`1280x800` 常数，而**装配**（相机矩阵的 aspect）已经用视口控件的真几何 ⇒ 在真窗口里点一根骨，点中的
可能是**另一根**（用户看得见）；② `新建工程` 之后时间轴控件还在复述上一次的帧号与滑块位置。
这一节是这两件事的收口（判据在 `tests/test_64_window_input_parity.py`）。

### 1. 像素只有一个来源，两处用途

* **来源**：视口控件自己的 `width()/height()` —— `MainWindow::sync_viewport_size()` 在**每条命令之前**
  （+ 窗口缩放时）把它交给会话；会话只认调用方给的这一对（`AppSession::set_viewport_size`），
  **同一对**同时交给两处：
  * **装配**（`AppSession::assemble_viewport` -> `SessionSceneRequest` 的 width/height）——
    相机矩阵的 aspect；
  * **拾取 / 拖拽 / 手柄命中**（`GizmoSession::set_viewport_size` -> `request_.width/height`，
    也就是 `viewport_aspect()` / `pixel_ray()` / `hit_test()` 的输入）—— 像素 -> 射线的那台相机。
* **票 01 那个 1280x800 常数在窗口这条路上一个读点都没有了**（票 04 撤装配、票 07 撤拾取）。
  命令行那两条路（`--gizmo-dump` / `--gizmo-window`）仍然由 `--viewport-size` 给，语义一个字没变。
* 探针把三个数**并排**打在 `[PIXELS]` 行上（每一条 op 之后）：

  ```text
  [PIXELS] window op 2 widget=750x651 assembly=750x651 picking=750x651 matched=1 \
           assembly_aspect=1.15207374 picking_aspect=1.15207373
  ```

  判据是**逐字相同**（`widget == assembly == picking`，而且都不是 `0x0`）：任何一处回落到常数
  ⇒ `matched=0` ⇒ 红。为什么不能靠上传字节的指纹判：指纹只覆盖顶点 / 索引字节，**不含相机矩阵**
  ——"画的是另一台相机"在指纹上**看不见**。
* **没有像素就没有射线**：`GizmoSession::pixel_ray()` / `hit_test()` 在 0x0 时**点名拒绝**
  （不拿常数顶上）；`AppSession::load()` / `load_project()` 在"真控件像素还没交进来"时也点名拒绝
  （装载要那一对来建拾取会话）。测试注入 `$MMDM_WINDOW_ZERO_VIEWPORT=1`（默认关；生效时打一行
  `[WARN]` 点名它是测试注入）故意交一对 0x0，让这条失败路径有判据。

### 2. 真窗口：在骨投影到的像素上拾取

```bat
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --gizmo-dump build\pick.json --model assets\fixtures\pendulum-free.pmx \
    --motion assets\fixtures\pendulum-free.vmd --viewport-size 750x651 \
    --gizmo-op select:1 --gizmo-op hit:translate:0,0
rem 读 handle_hit.pivot_screen = (375, 568.456482) —— 骨 #1 '支点' 头部世界位置的屏幕投影
build\mmdm_gui.exe --window-probe \
    --window-op open-model:assets\fixtures\pendulum-free.pmx \
    --window-op open-motion:assets\fixtures\pendulum-free.vmd --window-op pick:375,568
```

* 判据用的像素**由投影算出来**（`--gizmo-dump` 的 `pivot_screen`；投影的唯一实现在 `gui/gizmo.h`），
  不是手抄的魔法数；测试把视口尺寸从 `--smoke-test` 现读（另一条独立来源）再喂给 dump。
* 实测（本机，真窗口 750x651）：`pick:375,568` ⇒ 命中骨 #1 `支点`（判据 `bone`、t=45.8878632）。
  把**拾取**那一对改回票 01 的 1280x800 ⇒ 这条当场红（射线换了相机；本机实测**一根都不命中**）；
  改成一个**别的**常数（离线几何 718x665）⇒ 同一条红，而且点名**另一根骨**（#2 `棒`）——
  那就是"你点在手上、选中的是别处"的用户可见形态。

### 3. `新建工程` 之后控件不复述旧状态

* `TimelinePanel::detach_session()` 把**控件侧**状态一起复位：游标 / 范围 / 装载记录 / 播放状态 /
  上一帧的指纹全清，滑块回 `0..0`，活标签直说"没有会话"（`没有会话：File → 新建工程 / 导入 PMX · VMD`）。
* 面板那一半同形状：没有骨可显示时七个数值框一起归零（并且是**禁用**的）；大纲 0 行。
* `[TIMELINE]` 的 `matched` 因此是"控件与结论是**同一份状态**"：有会话 ⇒ 控件游标 == 会话那一帧
  （票 04 的原义）；**没有会话 ⇒ 控件也必须是"没有会话"的样子**（游标 / 滑块回零 + 活标签原文）。
  探针另打一行 `[TIMELINE-LIVE]`，把控件**活标签**的原文交出去（判据读的是它，不是自己算出来的 0/1）：

  ```text
  [TIMELINE]      window op 5 slider=0 frame=0 session_frame=-1 matched=1 start=0 end=0 load_end=0 playing=0 has_session=0 cache=none error=-
  [TIMELINE-LIVE] window op 5 no_session=1 frame_label=没有会话 time_label=没有会话 data_label=没有会话：… slider=0 range=0..0
  ```

### 4. `--window-shot <png>`（★ 不是判据 ★）

```bat
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --window-probe \
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx \
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd \
    --window-op frame:5 --window-shot build\logs\window-frame5.png
```

* 它只在 `--window-probe` 下有意义；**三条前置**缺一条就点名拒绝（rc=1，不写一张空壳图）：
  ① 真窗口（offscreen 拿不到 RHI）；② 视口像素非零（`0x0` ⇒ 尺寸为零）；③ 有会话。
* 产物那一行**复用**票 28 的 schema（`[OK] gui screenshot: path=… size=… bytes=… sha256=… colors=…`）；
  `--window-shot` 打印的 PNG 与 `--screenshot` 是同一份 `capture_screenshot()`。
* **它不是判据**：不比对像素、不存基线 PNG、不进 `tools\test.bat` 的判定 —— 判据只有
  `--smoke-test` 与 `--window-probe`（GUI 的验收不看像素）。它存在的唯一理由是"**看起来对**"
  （票 04 §7 说过：那三张图里没有一张是**装着模型**的真窗口）。

### 5. 为什么 `tests/test_61_outliner_and_properties.py` 的像素被更新了

* 票 03 钉的 `PICK_PIXEL=(640,780)` 是**在旧口径（1280x800）下量出来的**输入：骨 #1 的枢轴投影在
  `(640, 804.591736)`，沿 `translate_y` 手柄往上 24 像素就是 `(640, 780)`。
* 本票把拾取也换成"视口控件的真像素"⇒ 那一对像素变成 `718x665`（离线）/`750x651`（真窗口），
  **同一个算法**给出的新值是 `(359, 645)`（枢轴投影 `(359, 668.816895)`，沿同一根手柄往上 24 像素）。
  差值的原因只有一个：aspect 从 1.6 变成 1.07969928（同一根骨投影到不同的像素）。
* 所以那一组数**不是**改成"另一个魔法数"，而是改成**由算法在运行时算出来**（`--smoke-test` 读控件几何
  -> `--gizmo-dump` 读 `pivot_screen` 与 `translate_y` 的屏幕线段 -> 沿它走 24 / 104 像素）——
  这样它不会再随字体 / DPI 假红，也不会成为第二个像素来源。

## 测试文件与用例数

GUI 相关的用例在这些文件里：tests/test_13_gui_shell.py、test_14_viewport.py、test_15_timeline.py、
test_16_selection.py、test_17_undo.py、test_18_keyframing_loop.py、test_19_fold_integration.py、
test_20_project_file.py、test_28_gui_screenshot.py、test_33_write_back.py、test_34_session_camera.py、
test_36_session_honesty.py、test_40_ik_grab_gui.py、test_42_ik_chain_matches_real_mmd.py、
test_59_window_wiring.py、test_60_file_actions.py、test_61_outliner_and_properties.py、
test_62_viewport_timeline_binding.py、test_63_export_baked_vmd.py、test_64_window_input_parity.py、
test_65_physics_in_the_window.py、test_66_viewport_navigation.py。

全量（带 Qt）：MMDM_QT_ROOT=<Qt 根> cmd //c "tools\test.bat"；**用例总数以它打印的实测行为准**
（这里不写死数字：写死的数会随每一票过期）。

## 视口与时间轴真的绑在会话上（票 04：真控件像素 + 真上传账本）

票 01 如实登记了两条偏离：装配尺寸固定 **1280x800**、"画面跟着动"判的是**要上传的那批字节**的
sha256（offscreen 拿不到 RHI ⇒ 上传账本是空的）。这一节就是这两件事的收口。

### 1. 装配用的是**视口控件自己的**像素（票 01 那个常数撤掉了）

* 唯一来源 = 控件自己的 `width()/height()`：`MainWindow::sync_viewport_size()` 在**每条命令之前**
  把它交给会话（`AppSession::set_viewport_size`），装配（`AppSession::assemble_viewport` →
  `build_viewport_scene_from_session`）用的就是这一对。窗口被缩放时 `resizeEvent` 再交一次
  （**不**重发命令 —— 那会凭空多出一行命令日志）。
* 为什么必须把**像素本身**交出来当判据：指纹只覆盖顶点/索引的**字节**，**不含相机矩阵** ——
  拿 1280x800 顶上去画出来的是另一台相机（aspect 1.6 vs 1.152），而这件事在指纹上**看不见**。
* 探针每一条 op 打一行 `[VIEWPORT]`，其中 `viewport=WxH` 就是控件自己的几何；
  `--smoke-test`（独立来源）里 `mmdm_viewport … size=WxH` 必须与它逐字相同。
* 同一条装配口径的第二个对账点：`--viewport-dump --viewport-size WxH` 的
  `aspect` / `camera_matrix_sha256` 与 `[VIEWPORT]` 的那两格必须逐字相同（两边都是
  `gui/session_camera.h` 的**同一台**会话相机）。
* 本机实测：offscreen ⇒ `viewport=718x665`（aspect `1.07969928`，相机 `c73b4ca8…`）；
  真窗口 ⇒ `viewport=750x651`（aspect `1.15207374`）—— **都不是** 1280x800。

### 2. 探针的两行新字据 + 两个新 op

每条 op 之后（`[STEP]` / `[STATUS]` / `[PROPS]` / `[OUTLINE]` / `[GIZMO]` 之后）还有两行：

```text
[VIEWPORT] window op <i> viewport=WxH session_frame=<n> scene_frame=<n> scene_upload=<sha|-> \
conclusion_frame=<n> conclusion_upload=<sha|-> aspect=<…> camera=<sha|-> uploads=<n> \
upload_fingerprint=<sha|-> upload_frame=<n> upload_vertex_bytes=<n> dirty=<0|1> ledger=<real|unavailable(offscreen)> flushed=<0|1>
[TIMELINE] window op <i> slider=<n> frame=<n> session_frame=<n> matched=<0|1> start=<n> end=<n> \
load_end=<n> playing=<0|1> has_session=<0|1> cache=<…> error=<…>
```

* `scene_upload` = 视口控件**手里**那一份的指纹（`Viewport::scene().fingerprint`）；
  `conclusion_upload` = 结论里那一份 —— 两者逐字相同是"控件与探针读同一份"的判据；
* `uploads` / `upload_fingerprint` / `upload_frame` = `Viewport::uploads()` 的**真账本**；
* `matched=1` = 时间轴控件的游标 == 会话此刻那一帧（**控件自己数帧**就是这一格变 0）；
* 两个新 op（**不是**菜单动作，动作清单一个字没动）：
  `assemble`（把此刻要交给视口的那份字节装配出来；没有会话 / 没有模型 / 尺寸没交进来 ⇒ **点名拒绝**）、
  `ledger`（读真账本；无头 ⇒ **点名说清"要真窗口"**，绝不把空账本当绿）、
  `play:<滴答数>`（**真的**驱动控件：`play()` → `tick()` × n → `pause()`，每一滴答走
  `TimelineSession::advance()`，然后**恰好一行**结论记下"控件跑了几个滴答、游标从哪到哪"）。

### 3. 真窗口那条路（**手工怎么跑**）

```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op frame:5 --window-op ledger ^
    --window-op trigger:mmdm_action_new_project --window-op ledger
```

* 真窗口下探针**先**把后端策略交给控件（`set_rhi_policy(request, enforce=true)`，必须在 `show()`
  之前），`show()` 之后**等** `initialize()` + 至少一帧：`[OK] gui viewport: requested=d3d11
  backend=D3D11 adapter="…"` —— D3D11 断言与 `--viewport-render` / `--gizmo-window` 同一条。
* 每条 op 之后**等一次真的上传**（`MainWindow::flush_viewport_uploads`：抽事件直到资源不再脏；
  超时 ⇒ 点名 + rc=1），然后才打 `[VIEWPORT]` 行。于是"擦到第 5 帧之后
  `Viewport::uploads()` 的**次数与指纹都变**"是有真账本的字据的。
* `trigger:mmdm_action_new_project` 之后：控件手里是**空**场景（`scene_upload=-`），账本里最后一批
  是**空**的那一批（`upload_vertex_bytes=0`、`upload_fingerprint=e3b0c442…` = sha256(空)）——
  "清空"这件事必须让 GPU 也看见（重传一次 0 字节），**旧几何一个字节都不在里面**。
* 想看窗口本身（不是探针）：`build\mmdm_gui.exe`（不带参数，真窗口里菜单就是真的），
  拖时间轴滑块 ⇒ 视口跟着重传（见下一条）。

### 4. 时间轴控件与视口的绑定（人是怎样"看见它动"的）

* 滑块被拖动（`QSlider::valueChanged`）与播放的每一滴答之后，控件**自己**已经让**同一份会话**
  `go_to()/advance()` 过了；它再通知窗口一次（`TimelinePanel::set_scrub_callback`），窗口
  （`MainWindow::sync_viewport_to_session`）把**会话此刻那一帧**的装配结果重新交给视口。
  这条**不是**命令（不追加命令日志 —— 一次擦洗只是视图刷新），但走的是**同一份**装配与同一个
  `set_scene()`：没有第二条装配、也没有第二条交出路径。
* 程序化的 `set_frame()` / `attach_session()` **不**触发那个回调（免得一次命令刷两次视口 /
  多标一次脏）：那条路的手交在 `apply_outcome()` 里（每条命令**最多一次** `set_scene` ——
  要画的东西**同一帧 + 同一批字节**（且资源已经不脏）时**不重传**：否则 `uploads()` 的次数会变成
  "命令数"，那条判据（"擦洗之后次数与指纹都变"）就空转了；取舍与 `--gizmo-window` 那条路一致）。
* 播放的每一滴答现在走 `TimelineSession::advance()`（= `go_to(会话上一帧 + 1)`，并且它自己按
  **活**范围守住"越过末帧"）；控件那一侧原有的纪律一个字没变：到末尾**暂停**、不回绕、不越界。
* 末帧**现读**：`sync_range_from_session()` 每个 `refresh()` 都看一次会话的**活**范围
  （`Scene::timeline.end`）—— 编辑删掉末帧的键之后，可见范围跟着变（票 36 的 (ii)，本节只是复用它）。

### 5. 本票在窗口那条路上**实测到并修掉**的一个假绿

```text
$ build\mmdm_gui.exe --window-probe --window-op open-model:… --window-op open-motion:… \
    --window-op frame:5 --window-op frame:8 --window-op frame:5
[STEP] window op 2 frame:5 … upload=1f65c5ff… upload_frame=5
[STEP] window op 3 frame:8 … upload=fb28799d… upload_frame=8
[STEP] window op 4 frame:5 … upload=fb28799d… upload_frame=5   ← 交出去的是**第 8 帧**的字节
（同一个序列、`set MMDM_WINDOW_NO_FRAME_CACHE=1` ⇒ op 4 是 1f65c5ff…，对的）
```

* 病根：帧缓存（票 15/36）存的是**哈希**，命中时"不碰求值器"是一条正当的加速 —— 而视口要上传的是
  求值器里的 `skinned_positions`。于是 `display_frame()` 跟着请求走（装配的旧守卫因此放行），
  求值器却还停在**上一次真正算过**的那一帧上。一句话：**`display_frame()` 只说明"请求到了这一帧"，
  不说明"求值器在这一帧"**。
* 修法：`TimelineSession::ensure_evaluation_at(frame, problem)`（**唯一**一条把两者对齐的口子，
  同一条 `go_to` / `seek_world`），由 `build_viewport_scene_from_session` 在装配**之前**调；
  它只在"缓存命中而求值器不在这一帧"时才真的重算，并且拿重算结果与缓存里那一份**逐位比**
  （不同 ⇒ 点名 + `violation_`，不静默改用新的那一份）。`--timeline-dump` 那条路一个字没动
  （票 15/36 的 `cache=hit` / `evaluations` 计数照旧）。
* 判据就是"擦到第 N 帧 == 从起始帧连续跑到第 N 帧"与"帧缓存只是加速器（关掉逐字节相同）"。

### 6. 只给**视口装配**用的两个注入（测试/反证）

* `$MMDM_WINDOW_NO_FRAME_CACHE=1` —— 让窗口会话的帧缓存**关掉**（票 15 的"缓存只是加速器"
  这条判据在窗口那条路上也要成立：同一条 op 脚本跑两遍，每一步的字节必须逐字节相同）。
  只在 `AppSession::load()` 那一支生效（工程文件里自带 `frame_cache` 那一格 —— 两个来源不许漂）。
* 真窗口那几条用例**不用**注入：`QT_QPA_PLATFORM=windows` 就是那条路（真起不来 = **红**，不是 skip：
  `Viewport::uploads()` 的账本只能在那条路上读，"拿不到真账本"正是本票要消灭的那件事）。

### 7. 判据与用例

* `tests/test_62_viewport_timeline_binding.py`（24 条；`Ran 24 tests / OK / [SKIP-CENSUS] 跳过 0 条`）：
  正控（真控件像素 / 同一条装配口径 / 擦洗 / 擦洗 == 连续跑到 / 缓存关掉逐字节相同 / 播放 /
  末帧现读 / 编辑与撤销同一帧重算 / **真窗口的真账本**）+ 失败路径（没有会话就装配 / 帧越界 /
  无会话就播放 / **无头要真账本** / 解析期的坏 op）+ 契约（13/13、动作清单 15 项〔★票 09★ 14 -> 15〕、`--help`）。
（★ 票 10 之后那一格是 **16 项**〔15 -> 16 = 「对齐会话相机」〕；这一行的数字是**那一节当时的实测**，
本票在自己的那一节里写了新值，没有回头改别人的历史行。）
* 三条反证（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；原始输出在票面 Comments）**共用同一个
  判据函数** `assert_viewport_and_timeline_invariant`：
  ① 恰好一行命令日志；② ok/status/点名；③ **帧变了字节必须变**（参照是**会话**那一帧）；
  ④ 帧号一致（结论里的 = 控件手里的 = 会话那一帧，`[TIMELINE] matched=1`）+ 播放的 n 滴答必须
  **真的**推着会话走；⑤ **aspect 就是控件那一对像素的比**；⑥ 控件手里的字节 == 结论里的字节；
  ⑦ 真账本那三格（真窗口：`ledger=real` 且控件不再脏）。
  A `set_scene` 早于帧号更新（交出去的是旧帧字节）⇒ ③ 红（8 条用例）；
  B 时间轴自己数帧（不同步会话）⇒ ④ 的那半（"n 个滴答推着会话走"）红（1 条用例）；
  C 装配尺寸改回 1280x800 ⇒ ⑤ 红（11 条用例）。
* `key_widgets()` **一条都没加**（13/13 与它的每一处钉照旧）；动作清单一个字没动。

## 导出烘焙 VMD 走算子（票 05：与 CLI 逐字节对账）

`File → 导出烘焙 VMD` 现在是**真的**：把这个**会话**的动作经**算子入口**（`run_operator("bake", …)` ——
与 CLI 的 `mmdm bake` **同一条路、同一批参数语义**）塌陷成纯 FK，产物的字节与 CLI 那条命令**逐字节
相同**（ADR-0010 的交付面：未修改的 PMX + 一份烘焙 VMD）。

```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
rem ① GUI 那一侧（无头；offscreen）
rem   ★ 票 09 ★：会话默认 profile 是 stable（窗口默认真的跑物理）⇒ 这一段要判"none -> --physics off"
rem   那一条映射，所以显式给 --profile none（不给就是 stable，见下面的「物理真的跑起来」一节）。
build\mmdm_gui.exe --window-probe --profile none ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op export-baked-vmd:build\logs\exported.vmd
rem ② CLI 那一侧（**同一条算子**、同一批参数语义：会话 profile=none ⇒ --physics off）
build\mmdm.exe bake --model assets\fixtures\single-joint-pendulum.pmx ^
    --motion assets\fixtures\single-joint-pendulum.vmd --output-dir build\logs\cli-bake ^
    --start 0 --end 40 --physics off
rem ③ 对账：两条命令的产物必须同一个 sha256（实测 26bce40f…）
certutil -hashfile build\logs\exported.vmd SHA256
certutil -hashfile build\logs\cli-bake\single-joint-pendulum_baked.vmd SHA256
rem ④ 菜单那一项（真窗口弹真 QFileDialog；无头下要注入答案）
set MMDM_FILE_DIALOG_ANSWERS=build\logs\exported-from-menu.vmd
build\mmdm_gui.exe --window-probe --profile none ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op trigger:mmdm_action_export_baked_vmd
```

* **命令面**：`AppSession::export_baked_vmd(path)`；路径留空 = 走文件对话框（与票 02 **同一个**包装器
  `ask_file()`，新的 kind = `export-baked-vmd`，**保存类**：目标目录必须在、目标不能是目录）。
  探针的新 op：`export-baked-vmd:<path>`（留空 = 走对话框）。
* **它做什么**（三个决定；理由逐条写在 `src/gui/app_session.cpp` 那一段注释里）：
  1. 交给算子的动作是**这个会话的动作**（不是"源 VMD 文件"）：算子只吃文件路径，而会话里的动作住在内存里
     —— 从**工程文件**打开的会话根本没有源 VMD（动作内嵌在文件里）⇒ 先把它物化成一个临时 VMD。物化用的是
     仓库**唯一**的 VMD 编码器 `TimelineSession::write_motion_bytes`（= `eval/vmd_draft.h` 的
     `reproduce_motion`）⇒ "模型 + 动作"与"从工程文件打开"两条路在同一次输入下交给算子的是同一批字节；
  2. 产物的字节来自**算子自己写出来的那份文件**（算子里的写出路径 = `io::write_vmd`），原样搬到人选的
     路径 —— 一个字节都不重编码。**为什么不用 `reproduce_motion` 编码产物**：那是"把会话那份草稿编码
     一遍"，写不出烘焙的结果（逐帧稠密的物理 / IK 键、帧 0 的 IK 关闭键、付与的逆变换都是算子算出来的）；
  3. 落盘是"先写 `<path>.part`，再改名"：写盘中途失败 ⇒ 把 `.part` 删掉 ⇒ **不留半个产物**，
     盘上原有的那个文件也一个字节都没动。
* **参数语义**（唯一一份映射在 `AppSession::do_export_baked_vmd`）：`model` = 这个会话的 PMX
  （工程文件那条路是**解析之后**的路径）；`motion` = 物化出来的会话动作；`output-dir` = 临时目录；
  `start` / `end` = 会话的**【活】**范围（起始帧 ADR-0009、末帧是编辑之后重算出来的活值）；
  会话 profile 是 `none` ⇒ `--physics off`（没有步进器 ⇒ 烘出来的就是窗口里看见的那份 FK / IK），
  别的 profile ⇒ `--profile <名> --substeps <n> --physics on`。
  ★ 票 09 ★：**窗口会话的默认 profile 是 `stable`**（不再是 `none`）⇒ 默认这条路上导出交给算子的就是
  `--profile stable --substeps 2 --physics on`，也就是"烘的就是窗口里真的跑过物理的那一份"；
  要那条老的 FK/IK 分支就显式 `--profile none`（或者用 View → 物理预览关掉）。
  **不给** `--substeps` 配 `--physics off`：bake 自己拒绝那个组合（flag 适用域表）。
* **不给什么**：**不写源 VMD**（GUI 从不写源 VMD）、**不写 .pmm**、**不落地 manifest.json**（算子顺手写的
  manifest 在**临时目录**里、随它删）—— 产物目录里只多产物那一个文件。
* **状态栏**：成功的导出在会话状态那一行**后面**接一句产物账（路径 + 字节数 + sha256）—— 票 01/02 的
  "成功 = 会话状态那一行"契约不动（前缀逐字未变；没有产物的命令文本一个字都没变）。
* **判据**（`tests/test_63_export_baked_vmd.py`）：① GUI 产物 sha256 == CLI 产物 sha256（期望值来自
  **CLI 那条命令**的产物，不是被测实现自报的）；② 源 PMX / 源 VMD 导出前后逐位不变、产物目录里只多产物
  那一个文件（没有 `.part`、没有 manifest）；③ 工程文件那条路 == 模型 + 动作那条路（逐字节相同）；
  ④ 失败路径（没有会话 / 没有动作 / 目标目录不存在 / 路径是目录 / 路径被占用（只读目标）/ 队列空 /
  没注入就点菜单）逐条点名 + rc 非零 + 不留半个产物；⑤ 真资产 miku + lamb-long（`require_miku()` /
  `require_lamb()`：缺了**红**）真的导出一次并与 CLI 对账。
* **两条反证**（真做：改源码 → 重建 → 红 → 还原 → 再建 → 绿；两条共用 `assert_exported_product()`）：
  **A** 让 GUI 走"未烘焙的 FK 直出"（跳过烘焙算子）⇒ 与 CLI 的字节对账红；**B** 让写盘失败被吞掉
  （返回 ok=1 但不写文件）⇒「产物必须存在且字节数非零」红。原始输出在票面 Comments。
* 实测（本机，offscreen；原始输出见票面）：
  * `--profile none`（= 票 05 立的映射）：夹具 **9398 字节 `sha256=26bce40f…`（GUI == CLI，--physics off）**；
  * 默认 profile（= 票 09）：夹具 **`sha256=2c9d822e…`（GUI == CLI `--physics on --profile stable --substeps 2`）**
    且与上面那一份**逐字节不同**（票 09 的判据 ②，`tests/test_65_physics_in_the_window.py`）；
  真资产 miku + lamb-long **83098461 字节 `sha256=13560604…`（GUI == CLI）** —— 真实动作不能逐字节
  复现，所以 CLI 那一侧喂的是**同一批**物化出来的动作字节（`--timeline-dump --project-write-motion`，
  与窗口那条路**同一条**编码器）。
  `tests/test_63_export_baked_vmd.py`（29 条，`Ran 29 tests / OK / 跳过 0 条`）。

## 物理真的跑起来（票 09：默认 profile + 看得见的开关 + 骨骼出口）

病根（票面 §为什么，原始数字在那一票里）：窗口会话的 profile 原来被钉成常数 `none` ⇒ **没有物理
步进器**（预览纯 FK/IK），导出那一段又写着"会话 profile 是 none ⇒ --physics off" ⇒ 产物**忠实再现了
一个没有物理的会话**（用户报的"预览与导出几乎无物理，只有发梢轻微晃动"）。

引擎没坏（同一模型 + 同一动作下 `--physics off` 与 `--physics on --profile stable --substeps 2` 的两份
产物有 18586 个位置键不同），**病在接线**。票 09 只改接线，三条：

1. **会话默认 profile = `stable`**（`kAppSessionProfileDefault`，与 CLI 的默认同一份）：解析仍然只有
   **一处**实现 `resolve_physics_profile()` —— 找到 `profiles/stable.json` 就用它（`[INFO]` 记来源
   `exe-relative-profiles`），找不到就用**内置等价物 + 那条 `[WARN]`**（bake 不给 `--profile` 时的同一
   个兜底；两者数值等价由 `tests/test_06_bake.py` 钉着）。于是预览**默认真的推进物理**。
2. **看得见的开关**：`View → 物理预览`（`mmdm_action_view_physics`，命令 `toggle_physics`）。切的是
   **会话的** profile（不是"只影响预览的影子开关"）：切一次 = 用新 profile **重建会话**
   （`TimelineSession::open()` 现建步进器/求值器）⇒ 预览与导出永远是同一份。代价如实写在结论里：
   重建 = 撤销栈与选择清空、游标回到起始帧。状态在**状态栏**那一行（`state_text()` 的 `profile=` /
   `profile_origin=` / `physics=` / `substeps=` 四格）与 `Help → 关于` 里现读；菜单那一项是
   **可勾**的（勾 = 现在跑不跑物理）。
3. **导出按会话的 profile/substeps 传参**（票 05 那条路一个字没改，只是默认值变了）。

```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
rem ① 默认会话（不给 --profile = stable = 真的跑物理）在真资产下预览与"物理关"的**同一帧同一批骨**对比
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:..\..\tda\miku.pmx ^
    --window-op open-motion:..\..\lamb\lamb-long.vmd ^
    --window-op frame:120 --window-op dump-bones:build\logs\real-on.jsonl
build\mmdm_gui.exe --window-probe --profile none ^
    --window-op open-model:..\..\tda\miku.pmx ^
    --window-op open-motion:..\..\lamb\lamb-long.vmd ^
    --window-op frame:120 --window-op dump-bones:build\logs\real-off.jsonl
rem ② 开关：菜单那一项触发两次（stable -> none -> stable）
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op trigger:mmdm_action_view_physics --window-op trigger:mmdm_action_view_physics
```

* **`--profile <name|path>`**（只在 `--window-probe` 下有意义）：这一次运行的会话 profile；
  `none` = 纯 FK/IK。名字在这里就用**唯一**的 `resolve_physics_profile()` 判一次：
  `.json` 路径不存在 / 打错的名字（`stable` / `builtin` / `builtin-mmd` 之外的名字找不到文件）
  ⇒ **点名拒绝、rc=2、一个会话都不建**（打错字不许静默退回内置默认）。
* **新 op `dump-bones:<path>`**：把**这个会话此刻那一帧**的每骨世界矩阵写成 JSONL —— 字段与数值格式
  与 `mmdm dump_bones --format json` **同一批**（`frame` / `bone` / `idx` / `m`，数值走
  `io/json_writer` 的 `json::number`）。没有会话 / 没有模型 / 写不出去 ⇒ 点名拒绝、**不留半个产物**
  （`.part` + 改名，与导出同一条形状）。
* **每一条 op 之后一行 `[PHYSICS]`**（`AppSession::physics()` 现读）：`has_session / profile / origin /
  substeps / step_seconds / stepper / advanced / frame / bones / world_sha256 / bone_sha256 / pose_sha256 /
  vertex_sha256`。`stepper=1` = 这个会话**有**物理步进器（装载时就定下来）；`advanced` 是"**这一次
  求值**真的推进了 substep"（缓存命中时是 0 —— 命中就说明这一次没有求值；不要把它当"物理坏了"）。
* **判据**（`tests/test_65_physics_in_the_window.py`，25 条，实测 `Ran 25 tests / OK`，本机 16.5 s）：
  ① 真资产（miku + lamb-long，0..120 帧）默认会话 vs `--profile none`：同一帧同一批骨的平移差
  **最大 224.392275 MMD 单位 @ しっぽ１０(#163)**（旋转差 166.724610 度；> 1 单位的骨 **37 根**），
  阈值 1.0 单位 ⇒ **余量 224.4 倍**；夹具（单摆，第 20 帧）**1.112921 @ 先端(#3)** ⇒ 余量 5.6 倍；
  ② 默认会话导出的产物与 CLI `bake --physics on --profile stable --substeps 2` **逐字节相同**
  （夹具 `2c9d822e…`）且与 `--physics off`（`26bce40f…`）**逐字节不同**；
  ③ 开关真的换掉会话的 profile（`[PHYSICS]` + `state=` + 状态栏 + 关于），工程文件那条路也能切
  （走 `TimelineRequest::profile_override` 那**同一条**装载路径）；
  ④ 忠实性：窗口那一帧与 `bake --ground-truth` 那一帧**逐字节相同**（第 20 帧 4 根骨），而把**产物**
  当纯 FK 再求值时最大分量差 **2.390e-07**（VMD 的键是 float32 ⇒ 一两个 ulp；容差 1e-5）；
  ⑤ 失败路径（没有会话就切物理 / 未知 profile 名 / `--profile` 指不存在的路径 / 工程文件里记的
  profile 不存在（装载那一层）/ 没有会话就 dump-bones / `dump-bones:` 没有路径）逐条点名 + rc 非零 + 不留半个产物；
  ⑥ 内置兜底与具名那一份**同数值**（见下面那条 bullet）："没有 `profiles/stable.json`" 的环境里跑同一条 op 序列，
  与"找得到文件"的那一次比同帧同批骨的 world/bone/vertex/pose 指纹**逐位相同**，并且退到内置默认有一条 `[WARN]` 点名、
  状态栏里 `profile_origin=builtin-default` 看得见。
* **内置兜底也必须与具名那一份**同数值（票面「与 CLI 默认同一份」）：找得到 `profiles/stable.json` 用它
  （`origin=exe-relative-profiles`），找不到就用**内置的等价物**（`origin=builtin-default`）—— 原来这句话
  **不成立**：结构默认值 `solver.split_impulse` 是 Bullet 的引擎默认 `true`（`physics_profile.h`），而文件
  里显式写 `false`；bake 的缺省路径在**调用方**就地对齐过，窗口这条兜底没有 ⇒ "bake 不给 --profile" 与
  "窗口 profile 定位失败"会得出两份不同的结果。修在"内置默认"的**定义处**（`src/physics/physics_profile.cpp`
  的 `builtin_physics_profile()`，★票 09 多改的一个文件★：那是唯一一处"内置默认"的定义，bake 那三行对齐
  留着成了无害的重复），并用 `test_the_builtin_fallback_is_the_same_profile_as_the_named_one` 把"两条路的
  同帧同批骨指纹逐位相同"钉住。
* **那条 `[WARN]` 不许静默**：`resolve_physics_profile()` 的日志（含"用了内置默认、不是具名 profile"）原来
  只落在会话的 `meta().log` 里，窗口一个出口都没打出来 —— 现在装载之后把它交给命令结论的 notes
  （`AppSession::carry_session_log()`，探针原样打印），交互路看状态栏 / 「关于」里的 `profile_origin=`
  （`builtin-default` 一眼可见）。
* **反证**（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿；两条共用上面那两个判据函数
  `assert_preview_physics_runs()` / `assert_export_is_the_physics_one()`）：
  **A** 把 `kAppSessionProfileDefault` 改回 `"none"` ⇒ ①与②**同时**红；
  **B** 让导出永远 `--physics off` ⇒ ② 的逐字节对账红；
  **C** 把内置默认的 `solver.split_impulse` 改回引擎默认 `true` ⇒ ⑥ 红（`7d7972f0… != ec33aacd…`）。
  原始输出在票 09 的 Comments。
* **顺手修掉的一个洞**（同一类接线毛病，`src/gui/properties_panel.{h,cpp}`）：`refresh()` 是程序化刷新，
  可是它把七个数值框 `setEnabled(false)` 时也会让 Qt 发 `editingFinished`（控件**被禁用** = 失去焦点）
  ⇒ "选中骨 → 清空选择"这条路会凭空发一条 `edit_pose` 命令（命令日志长**两行**）。加了 `refreshing_`
  守卫：刷新期间 `fire()` 一条命令都不发（探针的 `commit_field()` 在刷新之外，判据不受影响）。

## 视口的鼠标导航（票 10：对标 Blender 的转 / 推 / 缩）

用户报的是"预览窗口不能左、右、中键拖拽，我们的预操作对标 Blender"。**病在接线**：相机原来只有
**会话相机**（动作里的相机轨 / 默认相机，票 34），它是**只读**的（导出契约那一头），没有任何人能用
鼠标改它。票 10 加上**编辑器相机**（"看的方式"），键位与 Blender 一致：

| 鼠标 | 手势 | 效果 |
|---|---|---|
| 中键拖 | orbit（轨道旋转） | 绕 pivot 转：`yaw += dx*0.01`、`pitch -= dy*0.01`（弧度 / 像素） |
| Shift + 中键拖 | pan（平移） | pivot 沿相机自己的 right/up 走，比例 = 一个像素在世界里有多长 |
| 滚轮 | zoom（推拉） | `distance /= 1.2^格数`（正 = 上滚 = 推近） |
| **左键** | **选中 / 操作器** | **不是导航**：照旧走票 16 的 press/move/release（一个字节没动） |

### 谁在赢（一台相机）

"用哪台相机"只有**一处**决定：`gui/session_camera.h` 的 `view_camera_at(keys, label, frame, editor)`。

* `editor.active == false`（没导航过 / 刚"对齐会话相机"）⇒ **会话相机**（`session_camera_at()`，一行不多）；
* `editor.active == true` ⇒ **编辑器相机**，`source = "editor-camera"`（**说出来的**来源，与
  `vmd-key-defaults` 同一条纪律：来源必须说出来，不许让"用错了相机"看起来像绿的）。

两台的成果都是 `eval/camera.h` 的 `CameraParameters` —— **同一个类型**，所以下游（矩阵
`camera_view_projection` / 像素->射线 `viewport_pixel_ray` / 投影 `project_world_to_pixel` /
指纹 `session_camera_matrix_sha256`）根本不认识"编辑器相机"这三个字。装配
（`build_viewport_scene_from_session`）与拾取（`GizmoSession::camera_view()`）走的是**同一个**
`TimelineSession::camera_at()` ⇒ "画出来的画面"与"点下去的射线"是**同一台**相机在**结构上**成立
（探针的 `[NAV]` 行把两个矩阵指纹 `assembly=` / `picking=` **并排**打出来，判据是逐字相同）。

* **会话相机不许被污染**：`session_camera_at()` / `TimelineSession::session_camera_only()` 永远是那一台，
  导出（`write_motion_bytes` → 场景相机轨）读的就是它；`[NAV]` 的 `session=` 那一格导航前后必须逐字不变。
* **"看的方式"不是编辑数据**：编辑器相机的状态住在会话里（`TimelineSession::editor_camera_`），但
  **不进** `Scene` / `edit_digest` / 撤销栈 / 工程文件。判据：导航前后 `[NAV]` 的 `undo_depth=0`、
  `undo_cursor=0`、`digest=` 逐字相同；同一份会话"导航过"与"没导航过"存出来的工程文件**逐字节相同**
  （`tests/test_66_viewport_navigation.py` 的 `NavigationIsNotAnEditTest`）。
* **不跨会话**：`TimelineSession::open()` 把编辑器相机复位 ⇒ 新建工程 / 换 profile（票 09 的重建）/
  打开另一个工程之后，相机回到**会话相机**。
* **回路**：`View → 对齐会话相机`（`mmdm_action_view_align_camera`，命令 `align_camera`，也是
  `--window-op align-camera`）。它做两件事：`active=false`（回到会话相机）+ 把编辑器相机的几个数
  **重新播种**成会话相机此刻那一帧的值（下一次导航从你正在看的地方接着走，不跳）。判据是 round-trip：
  导航之前那一台相机的矩阵指纹，导航之后按一下它回来 —— **逐字相同**。

### 到界要点名（不许静默夹取）

俯仰夹在 ±`kEditorCameraPitchLimit`（1.5 弧度 ≈ 85.94°，不许翻过去），距离夹在
`[kEditorCameraMinDistance, kEditorCameraMaxDistance]` = `[5, 400]` MMD 单位（下限 > 0 ⇒ 不翻转、
不穿过 pivot；上限 < 远裁剪面 500）。到界时**夹取 + 点名**（同一件事的两个面）：结论的消息里有
"★到界★ …"，`[NAV]` 行有 `clamped=1` 与 `clamp=distance-near` / `distance-far` / `pitch`。

### 探针（`--window-probe`）的新字据与新 op

```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
set QT_QPA_PLATFORM=offscreen
rem ① 三条手势 + 对齐（无头）：看 [NAV] 行的 assembly / picking / session 三格
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\pendulum-free.pmx ^
    --window-op open-motion:assets\fixtures\pendulum-free.vmd ^
    --window-op orbit:40,-20 --window-op pan:30,-10 --window-op zoom:3 --window-op align-camera
rem ② 真鼠标事件（中键 / Shift+中键 / 滚轮）+ 一张给眼睛的 PNG（★不是判据★）
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\pendulum-free.pmx ^
    --window-op open-motion:assets\fixtures\pendulum-free.vmd ^
    --window-op view-mouse:press:middle --window-op view-mouse:move:430,290 ^
    --window-op view-mouse:release:middle --window-op view-mouse:wheel:3 ^
    --window-op view-mouse:press:left ^
    --window-shot build\test-tmp\t66-viewport-navigation\navigation-frame.png
```

* `[NAV]`（每一条 op 一行；老行的 schema 一个字没动）：`active=` / `source=` / `session_source=` 是
  "谁在赢"；`pivot=` / `yaw=` / `pitch=` / `distance=` 是编辑器相机的状态；`gesture=` / `phase=` /
  `button=` / `dx=` / `dy=` / `steps=` / `clamped=` / `clamp=` 是**这一次事件**；`assembly=` /
  `picking=` / `session=` / `cameras_matched=` 是头号判据；`widget_camera=` 是**控件手里**那一份
  （它必须等于 `assembly=` —— 否则画面不会跟着相机动）；`nav_events=` / `handled=` /
  `fell_through=` / `delivery_failures=` 是**控件那一侧**这一次的字据（左键 ⇒ `handled=0`、
  `fell_through=+1`；中键 ⇒ `handled=+1`）。
* `[PIXEL-OF]`（`--window-op pixel-of:<骨下标>`）：那根骨的**世界位置投影到的像素**（投影的唯一实现在
  `gui/gizmo.h` 的 `project_world_to_pixel`），并把 `view` / `projection` 两个矩阵也打出来 ——
  判据可以从 `world + view + projection` **独立重算**那个像素（与拾取的反解 `gui/selection.h` 是
  两支独立实现，票 07 的同一形状）。"导航之后在骨投影到的像素上拾取必须命中那根骨"用的就是它。
* 新 op：`orbit:<dx>,<dy>` / `pan:<dx>,<dy>` / `zoom:<格数>` / `align-camera` / `pixel-of:<骨下标>` /
  `view-mouse:press:<left|middle|right>[:shift]` / `view-mouse:move:<x>,<y>` /
  `view-mouse:release[:<键>]` / `view-mouse:wheel:<格数>[:<x>,<y>]`。
  最后四条**真的**把一次鼠标 / 滚轮事件交给视口控件（控件 -> 回调 -> 一条命令）：真窗口那条路用
  Qt 自己的投递链，无头下走 `Direct`（实测 offscreen 里非自发事件不会被投递）—— 投递没进 handler 时
  `delivery_failures` 会涨，那一条 op 点名拒绝（不静默退回直接调用）。
* **每一个鼠标事件 = 一条命令 = 恰好一行日志**（这条与票 04 的擦洗**不同**：擦洗只是重读会话里已经
  有的那一帧，而导航**真的改了会话的视图状态**）。代价如实登记：一次拖拽会留下 n 行日志（n = 事件数）。
* `set_scene()` 的去重把**相机矩阵指纹**也算进去了（`MainWindow::apply_outcome`）—— 否则"顶点字节
  没变、只是相机变了"会被当成同一份跳过 `set_scene`，画面就不跟鼠标走了（"转了半天没反应"）。

### 失败路径（都点名）

```text
$ build\mmdm_gui.exe --window-probe --window-op orbit:10,0
[STEP] … ok=0 status=refused … message=轨道旋转（orbit）：还没有会话（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）—— 没有会话就没有相机可以动（会话相机也不存在）
$ MMDM_WINDOW_ZERO_VIEWPORT=1 … --window-op orbit:10,0
[STEP] … ok=0 status=refused … message=轨道旋转（orbit）：视口的**真控件像素**是 0x0（尺寸为零）—— 导航会改相机矩阵的 aspect 并重新装配，没有像素就没有那一步（票 04/07：0x0 一律点名拒绝，不拿一个常数顶上）
$ … --window-op view-mouse:move:400,300        （**没有按下过**就拖）
[STEP] … ok=0 status=refused … message=视图导航（drag:middle）被拒绝：**没有按下过**——一次拖拽要从 press 开始（没有锚点就没有位移；不猜上一次在哪）
$ … --window-op zoom:0
[FAIL] --window-op：op 'zoom:0' 认不出来：zoom:0 是**空操作**，不接受（…）   （rc=2）
```

判据在 `tests/test_66_viewport_navigation.py`（正控 + 失败路径 + 两条反证 A / B 共用**同一个**判据函数
`assert_view_navigation_invariant`）：

* 反证 A：让**拾取**回退到会话相机（`GizmoSession::camera_view()` 改回 `session_camera_at(...)`）
  ⇒ `cameras_matched=0` 那条红，而且"在骨投影到的像素上拾取"命中的不再是那根骨；
* 反证 B：让**中键**走左键那条路（`view_navigation_gesture` 把 `Middle` 判成 `Select`）
  ⇒ 导航判据红且点名（`gesture` 不是 `orbit` / `handled=0` / 相机没动）。


## 会话诚实（载体自检 `carrier`）
* 装载时跑一次载体自检 `reproduce_motion(model, camera_motion, source_bytes, UnkeyedPlacement::Anchored)`（`eval/vmd_draft.h`，与 CLI 同一份实现、同一个枚举值），结论在 `--timeline-dump` 的 `carrier` 对象里：`checked` / `ok` / `matches_source` / `not_reproducible`（= `checked && ok && !matches_source`）/ `reencoded_bytes` / `source_bytes` / `first_difference` / `error` / `problem`；`--gizmo-dump` 每次写回的 `edit` 对象有 `carrier_checked` / `carrier_not_reproducible` / `carrier_problem`。
* 不可复现时 GUI **照样保存**（`status=ok`、`wrote_edit=true`、`product_bytes>0`），点名首差与两个长度；可复现时打 INFO（两行原文）：`[WARN] motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit gives 379 bytes against the source file's 416, and the first difference is at byte 367. The GUI does NOT refuse the save … [INFO] motion_edit.carrier: re_encoded=N bytes source=N bytes identical=true`
* 运行时注入 `MMDM_TIMELINE_SHRINK_LAST_FRAME=1`：装载的最后一步删掉末帧上的全部骨键（走唯一写回缝 `gui/edit_seam.h` 的 `apply_edit_request` + `refresh_after_edit()`），只在 `TimelineSession::open()` 里注入一次 ⇒ 活范围 518 → 515、`edit_records_after == 2`、装载记录不动；播放到 516 ⇒ rc=1 点名 `end=515` 与「装载记录是 518」。
* `tests/test_36_session_honesty.py`（8 个用例）：可复现 ⇒ `matches_source=true` + `motion_edit.carrier` INFO；不可复现（`cam-authored.vmd`）⇒ `not_reproducible=true`、367 / 379 / 416 三个数、`source_bytes == os.path.getsize()`、`[WARN] motion_edit.source_not_reproducible`；写回那次 rc=0 且**没拒绝保存**；控件探针每项 report 里 `end=515` / `load_end=518` 且帧号不超过 515。

## 真 MMD 腿链对账（`tests/test_42_ik_chain_matches_real_mmd.py`，13 条）
* 帧 15..29（15 帧 × 6 骨），实测最差 vs 界：目标到达 `|左足首 − 左足ＩＫ|` 真 MMD **1.223e-04**（f22）<= 2.0e-04、我们 **1.708e-04**（f24）<= 2.0e-04、两边之差 **9.2253e-05**（f23）<= 1.5e-04；膝内角（左足–左ひざ–左足首）两边之差 **0.028488°**（f27）<= 0.05°；锚骨 `全ての親` / `左足` 的世界位置 **0.000000000**（逐位相同）<= 1e-06；链节世界位置（4 骨里最差）**4.127201e-03**（f15 `左ひざ`）<= 6e-03。
* 真值在入库的 `assets/oracle/single-leg-ik/**`（git 跟踪）：缺了 ⇒ **红**（失败，不是 skip）；本机工作副本 `.dsh/ground/oracle/single-leg-ik/**` 与入库副本逐字节相同（`oracle.jsonl` sha256 `885dedc5…`、`provenance.json` `532adcb3…`）。窗口外（帧 0..14 与 30）实测差 **0.876862**（界 6e-03），只证这条判据有牙，**不许**当 IK 结论读；`mmdm camera_dump` 在本份动作上是 **3 键**（帧 0/15/30）。
* 窄跑（还原后）：`Ran 13 tests / OK`、`[SKIP-CENSUS] 跳过 0 条`。反证：`solve_link` 的单轴限位投影早退 ⇒ 链节位置 **0.0825863892** > 0.006；`kAngleEpsilon` 1e-6 → 1e-2 ⇒ 膝内角 **0.770480°** > 0.05°、到达 **3.71195854e-03** > 2e-04、两边差 **3.64371631e-03** > 1.5e-04。

## 窗口的用法一页（票 01–05 + 07：菜单项 → 命令 → 判据在哪）

**默认窗口就是编辑器**：双击 `MikuMikuDream.exe`（无参数）起来的那个窗口**自己持有一个会话**
（模型 + 动作 + 图 + 撤销栈 + 选择 + 帧），菜单里的每一项都是一层**薄接线** —— 接到 `AppSession` 的
一条**命令**上（ADR-0007：GUI 里不许有"只有点了菜单才会跑"的逻辑；决定与理由见 ADR-0017）。
控件与探针读的是**同一份**结论（`AppOutcome`），所以"探针报的"就是"状态栏 / 面板显示的那一份"。

| 菜单项（显示文本 · 稳定名） | 命令 | 人点的时候 | 无头怎么驱动 | 判据 |
|---|---|---|---|---|
| 新建工程 · `mmdm_action_new_project` | `new_project` | 直接做 | `--window-op trigger:mmdm_action_new_project` | `test_59`（每项恰好一行）/ `test_64`（控件复位）/ `test_06`（窗口路径第 8 条 op） |
| 导入 PMX · VMD · `mmdm_action_import_pmx_vmd` | `open_model` / `open_motion`（**按扩展名**分支） | 真 `QFileDialog`（**一个**对话框，过滤器同时收 `*.pmx *.vmd`） | `$MMDM_FILE_DIALOG_ANSWERS=<路径>` + 上面的 trigger | `test_60` / `test_06`（窗口路径第 1、2 条 op） |
| 打开工程 · `mmdm_action_open_project` | `open_project` | 真对话框 | 注入 + trigger | `test_60` / `test_06`（第 6 条 op） |
| 保存工程 · `mmdm_action_save_project` | `save_project` | 真对话框 | 注入 + trigger | `test_60` / `test_06`（第 4 条 op） |
| 导出烘焙 VMD · `mmdm_action_export_baked_vmd` | `export_baked_vmd` | 真对话框 | 注入 + trigger / `--window-op export-baked-vmd:<path>` | `test_63`（与 CLI 产物逐字节对账） |
| 退出 · `mmdm_action_quit` | `quit` | 直接做 | trigger | `test_59` |
| 撤销 / 重做 · `mmdm_action_undo` / `_redo` | `undo` / `redo` | 直接做 | `--window-op undo` / `redo` | `test_59` / `test_17` / `test_61` |
| 打关键帧 · `mmdm_action_keypose` | `keypose` | 直接做 | `--window-op keypose[:<骨名>[:<帧>]]` | `test_61` |
| 视口 / 时间轴 / 面板 · `mmdm_action_view_*` | `toggle_viewport` / `toggle_timeline` / `toggle_panels` | 直接做 | trigger | `test_59` |
| 物理预览 · `mmdm_action_view_physics`（★票 09★，可勾） | `toggle_physics`（切**会话的** profile = 重建会话） | 直接做 | trigger（两次 = 切回来） | `test_65`（`[PHYSICS]` + `state=` + 状态栏 + 关于） |
| 对齐会话相机 · `mmdm_action_view_align_camera`（★票 10★） | `align_camera`（相机回到**会话相机**） | 直接做 | trigger / `--window-op align-camera` | `test_66`（`[NAV]` 的 round-trip） |
| 用法 / 关于 · `mmdm_action_help_*` | `help_usage` / `help_about` | 直接做 | trigger | `test_59` |

* **动作清单只有一份**（`app_actions()`，★票 10★ 起 **16 项**：票 09 的 15 项 + 「对齐会话相机」）：探针逐条报
  `[OK] window action … label=…`；
  包内 `README.txt` 的"照着做"那一节也是按它**生成**的（`docs/build/portable.md` 有账）。
* **对话框只有一层壳**（`gui/file_dialogs.cpp`）：交互路弹真 `QFileDialog`；无头下**绝不**弹模态框
  （没有人可点 ⇒ 会挂住），而是走注入队列 —— 两条路交出**同一个**结果、走**同一条**命令。
* **验收仍然是无头、不看像素**：`--smoke-test`（控件树 13/13）+ `--window-probe`（真的 `trigger()` 一遍，
  判会话状态与**要上传的那批字节**的 sha256）。
* **便携包验收跑的就是这条窗口路径**（`tests/test_06_portable_package.py` +
  `tools/check_portable.py` 的 `check_window_path()`）：解压出来的那个 exe 在**净化环境**里走一遍
  导入 / 擦洗 / 存读工程 / 新建；**打包时也跑**这条（菜单没接上 ⇒ 打不出包）。
