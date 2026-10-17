# 02: 文件动作的真对话框与错误面（新建 / 导入 PMX · VMD / 打开工程 / 保存工程）

**What to build:** 让 File 菜单里那三项（`导入 PMX · VMD`、`打开工程`、`保存工程`）**真的做事**：人点的时候弹真对话框，无头的时候走注入队列，**两条路走同一条命令**；失败点名、不留半成品。

**Blocked by:** 01（已完成，master `488d32b`）

**Status:** done

## 为什么

用户拿到便携包后点「导入 PMX · VMD」什么反应都没有 —— 那是上一轮的病根（死项）。票 01 已经把
「菜单 → 命令 → 会话」这条线接上，并且**故意**让本票这三项暂时**点名拒绝**（`ok=false` + 「这一票还没做（票 02）」）。
本票就是把它们变成真的。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/file_dialogs.{h,cpp}`（新） | 文件对话框的**薄壳**：交互时 = 真 `QFileDialog`；`$MMDM_FILE_DIALOG_ANSWERS` 注入时 = 队列（票 01 立的规矩）；**两条路交出同一个结果**（一条命令） |
| `src/gui/app_session.{h,cpp}`（改） | 新命令：`open_project(path)` / `save_project(path)`；`导入 PMX · VMD` 的动作实现（PMX ⇒ 新会话 + 模型；VMD ⇒ 装进当前会话的动作） |
| `src/gui/shell.{h,cpp}`（改） | 三项的 `ticket` 从 2 变 0（**只有这一格变**）；状态栏显示失败点名 |
| `src/gui/main.cpp`（改） | 新 op：`open-project:<path>` / `save-project:<path>`；既有语义不变 |
| `tests/test_60_file_actions.py`（新） | 正控 + 失败路径 + 两条反证 |
| `docs/build/qt-gui.md`（追加一节） | 对话框包装器、注入与真对话框的分界、错误面（为什么不弹模态框） |

## 验收清单

- [x] `导入 PMX · VMD`：一个对话框，过滤器同时收 `*.pmx` 与 `*.vmd`；PMX ⇒ 新建会话 + 装上模型；VMD ⇒ 装进**当前**会话的动作。**设计（一个对话框还是两个、先模型后动作还是按扩展名分支）由你定，但必须在票面写清并有无头判据。**
- [x] 没有模型就导入 VMD ⇒ **点名拒绝**（不许静默成功、不许留下半个会话）。
- [x] `打开工程` / `保存工程`：走**既有**的工程文件路径（`TimelineSession::open()` 的 `project_load_path` 那一支 / `save_project()`），**不许**另写一份读/写实现。判据：① 与 CLI 的 `--project-load` 在同一个文件上的会话状态逐字段对账；② 存 → 读 → 再存**逐字节相同**（复用票 20 的既有判据）。
- [x] **对话框的二分**：交互路（真窗口）弹真 `QFileDialog`；无头（offscreen）**绝不**弹模态框 —— 弹了会挂住无人可点的探针。两条路**走同一条命令**（票 01 的 `FileDialogAnswers` 是唯一入口，别开第二处读环境变量的地方）。
- [x] **错误面**：失败写进**状态栏**（可见、带文件名与原因）+ stderr 一行 + `AppOutcome.message` 点名（文件 / 原因 / 怎么办）。**本票不弹模态消息框**（理由写进 `docs/build/qt-gui.md`：无头下无人可点；真窗口下状态栏够用）。
- [x] 失败路径（每条都要用例）：不存在的 PMX / 不存在的 VMD / 不存在的工程文件 / 坏 JSON 的工程文件 / 保存到不存在的目录 / 注入队列为空 / 没注入却在无头下点了菜单 ⇒ 全部**点名 + rc 非零 + 不留下半个产物**（保存失败不许留下半个文件）。
- [x] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 让对话框包装器**不做存在性检查**就交出去 ⇒ 「不存在的文件必须点名」那条红；
      B 让「没有模型就导入 VMD」静默当成成功 ⇒ 那条红。
- [x] 契约不动：`--smoke-test` 仍 `key widgets=13/13`；动作清单只有那三处 `ticket` 从 2 变 0（其余 11 项一字不改）；`--window-probe` 的「每条 trigger 恰好一行」判据继续；**不许新增 skip**。
- [x] 上限：`导出烘焙 VMD`（票 05）与 `打关键帧`（票 03）**继续**点名拒绝 —— 本票不许顺手实现它们。
- [x] 全量 `MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"` ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面贴原始行 + 计数账（本票 = 旧数 + 新模块的条数；删/改别人的用例要单列）。

## 纪律

1. **ADR-0007**：窗口里每个动作都是算子或无头函数；对话框只是"路径从哪来"的那一层壳。
2. **ADR-0006**：工程文件是自研 JSON、外部资产用相对路径引用；**GUI 从不写源 VMD**。
3. **编辑数据的唯一写回点**仍是 `gui/edit_seam.h` 的 `apply_edit_request()`。
4. 路径在日志里一律**仓库相对**（cmd 重定向里绝对盘符会被 shell 吞掉）。
5. 目标文件有改动就重新构建；日志别写进仓库（`build/logs/` 已被 gitignore 覆盖）。
6. 需要完整人物模型 / 标准动作的用例：用 `.dsh/tda/miku.pmx` 与 `.dsh/lamb/lamb-long.vmd`，缺了就**红**并给 bowlroll 取回命令（不 skip、不提交）。

## 提示

- 票 01 的成果：`AppSession`（命令面 + `AppOutcome` + `FileDialogAnswers`）、`app_actions()` 那张表、`--window-probe` 与 `check_window_op()`。本票**接着它们走**，别另起一套。
- 工程文件的既有实现：`src/gui/project_file.h`、`src/gui/timeline.h` 的 `save_project()` 与 `TimelineRequest` 的 `project_load_path`；用例参考 `tests/test_20_project_file.py`。
- 真窗口那条路要手工跑一次（`build\mmdm_gui.exe`，`QT_QPA_PLATFORM=windows`），并把"手工看到什么"如实写进票面（做了什么 / 没做什么）。

## Comments（实现轮；分支 `impl/gui02-file-actions`；worktree `.dsh/wt/t-gui02`）

**基线**：`master` @ `9c26215`（worktree 从它开出来；**主检出的 HEAD 全程没动**）
**实现 commit**：`d7777fa`（全 sha `d7777fa9a00a85ad44247facf15efd8629492a22`；本文件之外的全部改动）
**票面 commit**：本文件的那一个提交（票面装不下它自己的 sha —— 回报里给出）

**做法**：新增 `src/gui/file_dialogs.{h,cpp}` —— 文件对话框的**薄壳**（`ask_file()`：注入了就走票 01
的答案队列；没注入 + 真窗口 ⇒ 真 `QFileDialog`；没注入 + 无头 ⇒ 点名拒绝。两条路交出**同一个**
`FileDialogResult`，并且在交出去**之前**做存在性检查）。`AppSession` 加三条命令
（`import_file` / `open_project` / `save_project`）：打开 / 保存工程走**既有**实现
（`TimelineSession::open()` 的 `project_load_path` / `TimelineSession::save_project()`），
不另写读写。`MainWindow::apply_outcome()` 成为失败面的**唯一**写点（状态栏 + stderr 一行）；
`main.cpp` 加 `open-project:` / `save-project:` 两个 op 与一条 `[STATUS]` 行；
`key_widgets()` 一个字都没动。

### 1. 交付物（与票面那张表的出入逐条说清）

| 文件 | 状态 | 作用 |
|---|---|---|
| `src/gui/file_dialogs.h` / `.cpp` | 新 | 对话框薄壳：`file_dialog_request(kind)`（标题 / 过滤器 / 默认名的**唯一一份**）+ `ask_file()`（两条路的**唯一**入口）+ `file_dialog_answer_is_usable()`（存在性检查 = 反证 A 摘的那一条） |
| `src/gui/app_session.{h,cpp}` | 改 | 新命令 `import_file` / `open_project` / `save_project` + `load_project`（走既有 `project_load_path`）+ `FileDialogResult` → 结论的搬运；`AppState` 加 `from_project` / `project_path`；`AppOutcome` 加 `file_path` / `file_from_queue` / `file_source`；**动作清单那三项 ticket 2 → 0** |
| `src/gui/shell.{h,cpp}` | 改 | `apply_outcome()` 的失败面（状态栏「失败：…」+ stderr 一行）；`run_window_op()` 认两个新 op。**偏离**：票面把"三项 ticket 从 2 变 0"记在 `shell.{h,cpp}` 上，实际那张表（`app_actions()`）住在 `app_session.cpp` —— 本票改的就是它；`shell.cpp` 里一个 ticket 数字都没出现 |
| `src/gui/main.cpp` | 改 | 两个新 op 的用法 + 每条 op 之后一行 `[STATUS] window op <i> path=… from_queue=… statusbar=…`（错误面的**活控件**判据） |
| `src/gui/timeline.h` | 改（**票面没列**） | 加一个只读出口 `TimelineSession::project_frame()`（= 工程文件里记的游标帧 `ProjectViewport::frame`）。理由：这一格过去**只有写没有读**（写好了没人用），而"打开工程 ⇒ 回到上次停的那一帧"需要一个读出口；加在会话上是**一处实现**，比在 AppSession 里再读一遍 JSON 强（那是第二份读） |
| `tests/test_60_file_actions.py` | 新 | 27 条：一个对话框 / 扩展名分支 / 打开保存工程两条判据 + 字节等价 / 真资产往返 / 失败路径八条 / 错误面 / 契约与上限 / **两条反证共用的判据函数** |
| `tests/test_59_window_wiring.py` | 改 | **只改了两处**（见 §7） |
| `docs/build/qt-gui.md` | 改 | 追加「文件动作的真对话框与错误面（票 02）」一节；顺手把票 01 那一节里三处**已经过期**的话改真（"没实现的那几项"名单 / op 列表 / "没注入 ⇒ 也点名拒绝（本票不开真对话框）"）；用例数那一行加 `tests/test_60_file_actions.py 27（票 02）` |

### 2. 「导入 PMX · VMD」= **一个**对话框 + 按扩展名分支（设计 + 无头判据）

票面把这一条交给我定，这里写死：**一个**对话框（过滤器同时收 `*.pmx` 与 `*.vmd`），拿到路径
之后**按扩展名**分支 —— `.pmx` ⇒ 与 `open_model` 同一条路（**新会话** + 装上模型）；
`.vmd` ⇒ 与 `open_motion` 同一条路（装进**当前**会话的动作；没有模型 ⇒ 点名拒绝）；
别的扩展名 ⇒ 点名拒绝（不猜）。原因：人只需要知道"导入一个东西"；而"先模型后动作"那种两步向导会把
"这个动作挂在哪个模型上"变成隐式的（我们的会话是单实例形状）。

原始输出（`$MMDM_FILE_DIALOG_ANSWERS=….pmx;….vmd`，两次 `trigger:mmdm_action_import_pmx_vmd`）：

```text
[DIALOG] kind=import-pmx-vmd what='导入 PMX / VMD' filter='模型 / 动作 (*.pmx *.vmd);;PMX 模型 (*.pmx);;VMD 动作 (*.vmd);;全部文件 (*)' source=queue path='assets/fixtures/single-joint-pendulum.pmx'
[INFO] 文件对话框注入：导入 PMX / VMD -> 'assets/fixtures/single-joint-pendulum.pmx'（$MMDM_FILE_DIALOG_ANSWERS 的第 1/2 个答案）
[STEP] window op 0 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok action=mmdm_action_import_pmx_vmd command=open_model log_delta=1 log_lines=1 upload=459c46be… viewport=459c46be… upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=0 … bones=4 commands=1 model='単関節振り子' from_project=0 project='' upload_error=- message=打开模型 'assets/fixtures/single-joint-pendulum.pmx'：模型名 '単関節振り子'，4 根骨；还没有动作
[STATUS] window op 0 path=assets/fixtures/single-joint-pendulum.pmx from_queue=1 statusbar=会话：has_session=1 has_model=1 has_motion=0 … model='単関節振り子' …
[DIALOG] kind=import-pmx-vmd … source=queue path='assets/fixtures/single-joint-pendulum.vmd'
[STEP] window op 1 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok action=mmdm_action_import_pmx_vmd command=open_motion log_delta=1 log_lines=2 … state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=40 load_end=40 … message=打开动作 'assets/fixtures/single-joint-pendulum.vmd'：第 0..40 帧（41 帧；末帧是**活**范围）
[OK] gui window probe: actions=14 ops=2 log_lines=2（每条 trigger 恰好一行；会话状态与要上传的那批字节的 sha256 见上）
rc=0
```

读法：**一个** `kind=import-pmx-vmd`（两次触发两行，一行一次问路）、过滤器里 `*.pmx` 与
`*.vmd` **同时**在、第二次的 `command=open_motion`（真的按扩展名分派了）、两条 `log_delta=1`。
`tests/test_60_file_actions.py` 把这些逐条钉住，并且另外钉住：`open-model:`（票 01 那个 op）的过滤器
**只**收 `*.pmx`（两个 kind 不混）—— 两条路（菜单那一项 / 探针的 op）走的是**同一个** `ask_file()`
（各自都打 `[DIALOG]` 行）。

### 3. 打开 / 保存工程：走**既有**工程文件实现（两条判据 + 两条加固）

**判据 ①（与 CLI 的 `--project-load` 在同一份文件上逐字段对账）**

GUI 侧（`--window-probe --window-op open-project:build/logs/t60.project.json`）：

```text
[STEP] window op 0 open-project:build\logs\t60.project.json ok=1 status=ok action=open_project command=open_project log_delta=1 log_lines=1 upload=1f65c5ff… viewport=1f65c5ff… upload_frame=5 state=has_session=1 has_model=1 has_motion=1 frame=5 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 bones=4 commands=1 model='単関節振り子' from_project=1 project='build\logs\t60.project.json' … message=打开工程 'build\logs\t60.project.json'：format='mmdm.project/1'，模型引用 '../../assets/fixtures/single-joint-pendulum.pmx'（解析成 '…\t-gui02\build\logs\..\..\assets\fixtures\single-joint-pendulum.pmx'），4 根骨，第 0..40 帧（**活**范围；装载记录 load_end=40），停在第 5 帧
```

同一个 exe 的 CLI 侧（`--project-load build/logs/t60.project.json --timeline-dump … --timeline-scrub 5`）：

```text
start_frame=0 live_end_frame=40 end_frame=40 model_name=単関節振り子 bones=4 frame=5 undo_depth=0 undo_cursor=0 project.loaded=True load_path=build\logs\t60.project.json record_end=40
```

逐字段：`start` / `end`（活末帧）/ `load_end`（装载记录）/ `model` / `frame` / `bones` /
`undo_depth` / `undo_cursor` / `from_project` / `project`（= `load_path`）/
`record_end` / `live_end` 十二对**逐字相同**（test_60 里那十二条断言；红了会点名是哪一对）。

**判据 ②（存 → 读 → 再存**逐字节相同**，sha256 由 Python 自己算）**

```text
[STEP] window op 3 save-project: ok=1 … message=保存工程 'build\logs\t60.project.json'：3443 字节 sha256=50e2e8de75227cca313e6e237ee5971c6d25206562722f04f1c9fe1d87455cc0；模型引用 '../../assets/fixtures/single-joint-pendulum.pmx'；动作**内嵌**（骨键 0 / 形态键 0 / 相机键 0）；末帧：装载记录 end=40 活值 end_live=40；存盘不是可撤销动作（栈 depth 0 -> 0 逐位不变）
[STEP] window op 1 save-project:build\logs\t60-again.project.json ok=1 … message=保存工程 'build\logs\t60-again.project.json'：3443 字节 sha256=50e2e8de75227cca313e6e237ee5971c6d25206562722f04f1c9fe1d87455cc0；…
t60.project.json       50e2e8de75227cca313e6e237ee5971c6d25206562722f04f1c9fe1d87455cc0
t60-again.project.json 50e2e8de75227cca313e6e237ee5971c6d25206562722f04f1c9fe1d87455cc0
same= True
```

（第二跑的第一条 op 是 `open-project:` 那一份；它的 state 与存盘前**逐字段相同** —— 包括
`frame=5`：工程文件里记的游标帧被恢复了。这就是 `timeline.h` 那个读出口的用途。）

**加固两条**（同一件事的另一面）：
* **工程文件那条路 == 模型 + 动作那条路**：两条会话在同一个（模型 / 动作 / 帧 5）上要上传的那批字节
  **逐字相同**（`1f65c5fffcdf58ab2fd099218bc6cd8e3feab725403b93fbc7b8de0642c374a2`）——
  "装载没有另写一份"这件事由此有一个**画面**级的判据。
* **真资产**：`.dsh/tda/miku.pmx`（206 根骨）+ `.dsh/lamb/lamb-long.vmd`（活末帧 7191）存 → 读 → 再存
  **逐字节相同**（test_60 的 `test_a_real_miku_and_lamb_project_round_trips`，用 `require_miku()` /
  `require_lamb()`：缺了**红**，不 skip）。

### 4. 失败路径（每条**点名 + rc 非零 + 不留半个产物**）

八条（`tests/test_60_file_actions.py` 每条一个用例；下面是手跑的原始输出，节选）：

a) **不存在的 PMX**（注入了一个不在盘上的路径 ⇒ **包装器**点名拒绝）
```text
rc=1
[DIALOG] kind=open-model what='导入 PMX / VMD：打开模型' filter='PMX 模型 (*.pmx);;全部文件 (*)' source=queue-rejected path='build\logs\no-such-model.pmx'
[STEP] window op 0 open-model: ok=0 status=refused action=open_model command=open_model log_delta=1 log_lines=1 … state=has_session=0 … message=文件对话框（导入 PMX / VMD：打开模型）：选的文件**不存在**：'build\logs\no-such-model.pmx' —— '…\build\logs' 里没有这个名字（打错了？文件被挪走了？）。换一个存在的文件；$MMDM_FILE_DIALOG_ANSWERS 注入进来的路径也要真的在盘上。
[STATUS] window op 0 path=- from_queue=1 statusbar=失败：文件对话框（导入 PMX / VMD：打开模型）：选的文件**不存在**：… 换一个存在的文件；$MMDM_FILE_DIALOG_ANSWERS 注入进来的路径也要真的在盘上。
[FAIL] gui window probe: 上面逐条点名的那一条没过（rc=1）
```

b) **不存在的 VMD**（走"导入"那一项的对话框；包装器在按扩展名分支**之前**就拒了）
```text
rc=1
[DIALOG] kind=import-pmx-vmd … source=queue-rejected path='build\logs\no-such-motion.vmd'
[STEP] window op 1 trigger:mmdm_action_import_pmx_vmd ok=0 status=refused … log_delta=1 … state=has_session=1 has_model=1 has_motion=0 … message=文件对话框（导入 PMX / VMD）：选的文件**不存在**：'build\logs\no-such-motion.vmd' —— …
```
（上一条 op 是 `open-model:单关节振子.pmx` ⇒ 会话**原样留着**：`has_model=1` / `has_motion=0`。）

c) **不存在的工程文件** ⇒ 同 a 的形状（`文件对话框（打开工程）：选的文件**不存在**…`），会话不变。

d) **坏 JSON 的工程文件**（文件在、内容坏 ⇒ 这一条由**命令**点名）
```text
rc=1
[STEP] window op 1 open-project:build\logs\bad.project.json ok=0 status=refused … state=has_session=1 has_model=1 has_motion=0 … message=打开工程 'build\logs\bad.project.json' 失败：工程文件 'build\logs\bad.project.json' 用不了：[FAIL] project: 读工程文件失败：第 1 行第 3 列：这里应当是一个字符串（缺开引号）
```
（会话还是上一条那个 —— `has_model=1`；装载进**新对象**、成功了才换上来。）

e) **保存到不存在的目录**（包装器点名；盘上**没有**半个文件、也**没有**那个目录）
```text
rc=1
[DIALOG] kind=save-project what='保存工程' filter='工程文件 (*.project.json *.json);;全部文件 (*)' source=queue-rejected path='build\logs\no-such-dir\half.project.json'
[STEP] window op 1 save-project: ok=0 status=refused … state=has_model=1 … message=文件对话框（保存工程）：要写进去的**目录**不存在：'…\build\logs\no-such-dir'（目标 'build\logs\no-such-dir\half.project.json'）—— 先建目录再存；这一层**不**替你建目录，也**不留**下半个文件。
[STATUS] window op 1 path=- from_queue=1 statusbar=失败：文件对话框（保存工程）：要写进去的**目录**不存在：…
no-such-dir 不在盘上（没留下半个文件 / 半个目录）
```
另有一条：路径**显式**给（不经对话框）时由命令那一层兜底 —— 同样点名、同样不留半成品
（`打不开输出文件 …（写不进去）`）。两层都判，于是"摘掉包装器检查"不会静默变成坏数据。

f) **注入队列空** ⇒ 票 01 那条规矩（点名 + rc 非零）
```text
rc=1
[FAIL] window op 0 trigger:mmdm_action_import_pmx_vmd：命令点名拒绝了（rc=1）：导入 PMX / VMD：$MMDM_FILE_DIALOG_ANSWERS=';' 的答案队列**空了**（已经取走 0 个，队列一共 0 个）—— 队列空 = **点名拒绝**，不许静默当成「用户取消了」（「点了没反应」会看起来像绿）。
[DIALOG] kind=import-pmx-vmd … source=queue-exhausted path=-
```

g) **没注入 + 无头下点菜单** ⇒ 三项各自点名（**绝不**弹模态框）
```text
rc=1
[DIALOG] kind=import-pmx-vmd … source=offscreen path=-
[STEP] window op 0 trigger:mmdm_action_import_pmx_vmd ok=0 status=refused … message=文件对话框（导入 PMX / VMD）：要一个**真**文件对话框，可是现在是**无头**（platform=offscreen）—— 无头下**绝不**弹模态框（没有人可点，QFileDialog 会永远等下去，那会变成「挂住」而不是一个有结论的红），也**不假装**用户取消了。要驱动这条路：① 无头判据设 $MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] 注入答案（唯一入口是 FileDialogAnswers）；② 真窗口（set QT_QPA_PLATFORM=windows）下这一项会弹真 QFileDialog。
[STEP] window op 1 trigger:mmdm_action_open_project ok=0 status=refused … message=文件对话框（打开工程）：要一个**真**文件对话框，可是现在是**无头**…
[STEP] window op 2 trigger:mmdm_action_save_project ok=0 status=refused … message=保存工程：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— 没有东西可存，也没有半个文件可留下。
```
（第三项先点名"没有会话"而不是"没有对话框" —— 那更贴近事实；两条都是点名的拒绝。）

h) **没有模型就导入 VMD**（反证 B 的落点）
```text
rc=1
[STEP] window op 0 trigger:mmdm_action_import_pmx_vmd ok=0 status=refused action=mmdm_action_import_pmx_vmd command=open_motion log_delta=1 … state=has_session=0 has_model=0 has_motion=0 … message=打开动作 'assets\fixtures\single-joint-pendulum.vmd'：还没有模型 —— 动作是挂在模型上的（先 File → 导入 PMX · VMD 导入一个 .pmx，或者用一个工程文件打开会话）；这一条**点名拒绝**，不许静默成功、也不留半个会话。
```
还有一条"打开一个**目录**"（`open-project:assets/fixtures`）⇒ `不是普通文件（是个目录？）`。

### 5. 错误面（状态栏 + stderr 一行 + 结论点名；**不弹**模态消息框）

规则（实现只有一处：`MainWindow::apply_outcome()`）：
* **成功** ⇒ 状态栏 = 会话状态那一行（票 01 的契约不动）；
* **失败** ⇒ 状态栏 = `失败：<点名文本>`（**带文件名与原因**）+ **stderr 一行**（同一句）+ 结论的
  `AppOutcome.message`。
* 判据读的是**活控件**：探针每条 op 之后打 `[STATUS] window op <i> path=… from_queue=… statusbar=…`
  （`QStatusBar::currentMessage()` 的原文），不是源码里 grep 一句话。

失败那一条（§4 的 a）：
```text
[STATUS] window op 0 path=- from_queue=1 statusbar=失败：文件对话框（导入 PMX / VMD：打开模型）：选的文件**不存在**：'build\logs\no-such-model.pmx' —— … 换一个存在的文件；$MMDM_FILE_DIALOG_ANSWERS 注入进来的路径也要真的在盘上。
```
成功那一条：
```text
[STATUS] window op 0 path=assets/fixtures/single-joint-pendulum.pmx from_queue=0 statusbar=会话：has_session=1 has_model=1 has_motion=0 frame=0 start=0 end=0 load_end=0 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=4 commands=1 model='単関節振り子' from_project=0 project=''
```
* **为什么不弹模态消息框**（票面要求把理由写进 docs，已写进 `docs/build/qt-gui.md`）：无头下没有人可点它
  （探针 / 冒烟 / `--python` 会永远等下去 —— 那是"没有结论"，比红更坏）；真窗口下状态栏 + 那句点名
  已经够用；模态框还会把"失败"变成"等人点一下"。字据：`grep -rn "QMessageBox" src/gui/` ⇒ **空**
  （这一段实现里没有任何模态消息框；`src/gui` 里整个 `QDialog` 字样都没有）。

### 6. 反证 A / B（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿；两条共用**同一个**判据函数）

判据函数 = `tests/test_60_file_actions.py` 的
`assert_named_refusal(self, proc, words=…, path=…, state=…)`，四条：① `ok=0` + `status=refused`；
② 点名文本里含约定的词（文件名 / 原因 / 怎么办）——**包装器那一层**；③ rc 非零；④ 上一条会话 / 盘上的
东西原样没动。八条失败路径用例都调用**它**。

**反证 A：让对话框包装器不做存在性检查就交出去**（`src/gui/file_dialogs.cpp` 的那一行检查改成
`if (false)`）⇒ 重建（`[OK] D:\…\.dsh\wt\t-gui02\build\mmdm.exe`）⇒
`python tests\run_all.py --pattern "test_60_file_actions.py"`：

```text
FAIL: test_a_refused_file_action_is_written_into_the_status_bar_and_on_stderr (…ErrorSurfaceTest…)
AssertionError: '不存在' not found in "失败：打开模型 '…\no-such-model-anywhere.pmx' 失败：读不了模型 '…'：file not found: …" : {'index': '0', 'path': '…', 'from_queue': '1', 'statusbar': "失败：打开模型 …"}
--
FAIL: test_a_non_existent_model_from_the_dialog_is_refused_by_the_wrapper (…FailurePathsTest…)
AssertionError: '文件对话框' not found in "打开模型 '…\no-such-model-anywhere.pmx' 失败：读不了模型 '…'：file not found: …" : 点名文本里没有 '文件对话框'（要求：文件名 + 原因 + 怎么办）：[STEP] window op 0 open-model: ok=0 status=refused …
--
FAIL: test_a_non_existent_project_from_the_dialog_is_refused_by_the_wrapper (…)
AssertionError: '文件对话框' not found in "打开工程 '…\no-such-project-anywhere.json' 失败：读不了工程文件 '…'：file not found: …" …
--
FAIL: test_a_save_into_a_directory_that_does_not_exist_is_refused_by_the_wrapper (…)
AssertionError: '文件对话框' not found in "保存工程 '…\no-such-dir-anywhere\half.project.json' 失败：打不开输出文件 '…half.project.json'（写不进去）…" …
--
FAIL: test_an_open_of_a_directory_is_refused_by_name (…)
AssertionError: '不是普通文件' not found in "打开工程 'assets/fixtures' 失败：读不了工程文件 'assets/fixtures'：cannot open file: assets/fixtures" …

Ran 26 tests in 17.140s

FAILED (failures=5)
```

**如实登记**：红的是判据的**第 ② 条**（"是**包装器**点的名"）；第 ③ 条（rc 非零）与第 ④ 条（不留半成品）
在摘掉这个检查之后**仍然成立** —— 那是下面读盘 / 写盘那一层的兜底，不是包装器的功劳。第 ② 条是唯一
能把"这一层点了名"与"更下面报了个错"分开的判据，也正是它让"包装器到底做不做检查"这件事**真的被测到**。
（A 三问：① 这个改动让被测的那个数变了吗 —— 变，5 条从绿变红；② 它只动了被测的那一样吗 —— 只动
`file_dialogs.cpp` 那一行，其余 21 条照旧绿；③ 不写这段代码这条判据会红吗 —— 会，见上。）

**还原那一行 ⇒ 重建 ⇒ 绿**：`Ran 26 tests in 18.5s / OK / [SKIP-CENSUS] 跳过 0 条`（连同 §10 那次全量）。

**反证 B：让「没有模型就导入 VMD」静默当成成功**（`app_session.cpp` 的 `do_open_motion()` 里那一支
直接 `ok=true` 返回）⇒ 重建 ⇒：

```text
FAIL: test_a_vmd_without_a_model_is_refused_by_name (…ImportPmxVmdTest…)
票面的失败路径 + 反证 B 的落点 ：没有模型就导入 VMD ⇒ 点名拒绝，不许静默成功。
----------------------------------------------------------------------
Traceback (most recent call last):
  File "…\tests\test_60_file_actions.py", line 251, in test_a_vmd_without_a_model_is_refused_by_name
    step = assert_named_refusal(self, proc, words=("还没有模型",), path=FIXTURE_MOTION,
  File "…\tests\test_60_file_actions.py", line 168, in assert_named_refusal
    test.assertEqual(step["ok"], "0", "失败的动作必须 ok=0（不许静默成功）：%s" % step["raw"])
AssertionError: '1' != '0'
- 1
+ 0
 : 失败的动作必须 ok=0（不许静默成功）：[STEP] window op 0 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok action=mmdm_action_import_pmx_vmd command=open_motion log_delta=1 log_lines=1 … state=has_session=0 has_model=0 has_motion=0 … message=打开动作 'assets\fixtures\single-joint-pendulum.vmd'：装好了（静默成功 —— 反证 B）

Ran 26 tests in 16.835s

FAILED (failures=1)
```

（B 三问：① 变了吗 —— 变，1 条红，`ok` 从 `0` 变 `1`；② 只动被测的那样吗 —— 只动那一支守卫，
其余 25 条照旧绿；③ 不写这段代码这条判据会红吗 —— 会。这也是"不许静默成功"那一条的**唯一**判据。）
**还原 ⇒ 重建 ⇒ 绿**：`Ran 27 tests in 17.715s / OK / [SKIP-CENSUS] 跳过 0 条`。

A 与 B 是**同一个**函数红的两面：A 红在第 ② 条，B 红在第 ① 条。

### 7. 我改了谁、为什么

* `tests/test_59_window_wiring.py` —— **只改了四处**（`+30 / -5`；`git diff HEAD~1 HEAD -- tests/test_59_window_wiring.py`
  的四段就是它们）：
  1. 它的模块 docstring 里"没实现的那几项"名单（那三项已经不是没实现了）；
  2. **它自己那份**动作清单里那三个 ticket：`2 → 0`（票面要求"只有那三项从 2 变 0"必须落在这份
     独立写下的清单上 —— 它就是"票号台账"的判据）；
  3. 新增一个 `TMP` 常量（下面那个正控要一个可写的临时目录；产物落在 `build/`，gitignore 覆盖）；
  4. `EveryTriggerProducesExactlyOneLogLineTest.setUpClass()`：那三项现在是**真的**命令 ⇒ 它们要路径 ——
     先自己用 `--timeline-dump --project-save` 存一份工程文件当"打开工程"的答案，再按触发顺序喂
     `$MMDM_FILE_DIALOG_ANSWERS=夹具.pmx;那份工程文件;一个产物路径`。**判据一个字没动**（"每条 trigger
     恰好一行"仍是那一条），跟着产品变的只是"要不要发答案"。
  其余 11 项动作、其余每一个用例**一字未改**。
* **没有删任何用例、没有新增 skip**；`key_widgets()` 一个字都没动（13/13 照旧）。
* `src/gui/timeline.h` 加了一个只读出口（§1 说了为什么）。
* `docs/build/qt-gui.md` 里票 01 那三处**已经过期**的话改真（"没实现的那几项"名单 / op 列表 /
  "没注入 ⇒ 也点名拒绝（本票不开真对话框）"）—— 它们现在与代码不符了，留着就是下一轮的地雷。
* **我没有动主检出**（一个字的改动都没有）。两条如实登记：
  ① 开局我手滑在主检出里跑过一次 `tools\build.bat`（本该在 worktree 里跑）：它只做了 configure + build，
     而那里 ninja 报 `no work to do`（没有改动、没有产物变化）；此后所有构建 / 测试都在
     `.dsh/wt/t-gui02` 里跑。
  ② 主检出的 HEAD **在我这一轮里被别人推走了**：会话开始时它是 `9c26215`，现在是 `c40a1f7`
     （`ticket 03 face (gui wiring)`，只加了一个新文件 `.scratch/gui-wiring/issues/03-session-unification-outliner-properties.md`）——
     **不是我的提交**（我的提交在分支 `impl/gui02-file-actions` 上，从 `9c26215` 长出来，与它无关）。
     `git -C <主检出> status --porcelain` 是空的。
     这一条对合并有影响：本票合并时 master 已经不在 `9c26215` 上了（见回报里的提醒）。

### 8. 契约不动 / 上限

`--smoke-test`（票 13 的键位契约**一个字都没变**）：
```text
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
rc=0
```
动作清单（`[OK] window action …` 14 行；只有那三项的 `ticket` 变了）：
```text
[OK]   window action mmdm_action_new_project found=1 objectName=mmdm_action_new_project menu=mmdm_menu_file command=new_project ticket=0 label=新建工程
[OK]   window action mmdm_action_import_pmx_vmd found=1 objectName=mmdm_action_import_pmx_vmd menu=mmdm_menu_file command=open_model ticket=0 label=导入 PMX · VMD
[OK]   window action mmdm_action_open_project found=1 objectName=mmdm_action_open_project menu=mmdm_menu_file command=open_project ticket=0 label=打开工程
[OK]   window action mmdm_action_save_project found=1 objectName=mmdm_action_save_project menu=mmdm_menu_file command=save_project ticket=0 label=保存工程
[OK]   window action mmdm_action_export_baked_vmd found=1 objectName=mmdm_action_export_baked_vmd menu=mmdm_menu_file command=export_baked_vmd ticket=5 label=导出烘焙 VMD
[OK]   window action mmdm_action_keypose found=1 objectName=mmdm_action_keypose menu=mmdm_menu_edit command=keypose ticket=3 label=打关键帧
…（其余 8 项一字未改）
```
14 项全触发一遍（票 59 的正控 + 那三项的答案），那三项现在是**真的**：
```text
[STEP] window op 5 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok action=mmdm_action_import_pmx_vmd command=open_model log_delta=1 log_lines=6 … has_model=1 has_motion=0 … bones=4 model='単関節振り子' … message=打开模型 'assets\fixtures\single-joint-pendulum.pmx'：模型名 '単関節振り子'，4 根骨；还没有动作
[STEP] window op 6 trigger:mmdm_action_open_project ok=1 status=ok … command=open_project log_delta=1 log_lines=7 … from_project=1 project='build\test-tmp\t59-window-wiring\trigger-all.project.json' … message=打开工程 '…'：format='mmdm.project/1'，模型引用 '../../../assets/fixtures/single-joint-pendulum.pmx'（解析成 '…'），4 根骨，第 0..40 帧（**活**范围；装载记录 load_end=40），停在第 0 帧
[STEP] window op 7 trigger:mmdm_action_save_project ok=1 status=ok … command=save_project log_delta=1 log_lines=8 … message=保存工程 '…\trigger-all-saved.project.json'：3017 字节 sha256=9297d25cf46e2360f27625b98058acbf7fa1ce4132494cb893841de4778d743e；…存盘不是可撤销动作（栈 depth 1 -> 1 逐位不变）
[OK] gui window probe: actions=14 ops=16 log_lines=16（每条 trigger 恰好一行；会话状态与要上传的那批字节的 sha256 见上）
rc=0
```
（这一跑带着 `MMDM_TIMELINE_SHRINK_LAST_FRAME=1`：装载期那次真实编辑让 `undo_depth=1`；工程文件那一步在
`open_project` 之后 `undo_depth=1` 也是同一件事 —— 那个注入在**装载**时做一次编辑，与"打开工程"这条命令无关，
票 36 的口径。`frame=0` 那一份工程文件也是这么存的（游标 0）。）

**上限**（本票不许顺手实现它们）：
```text
[STEP] window op 8 trigger:mmdm_action_export_baked_vmd ok=0 status=not-implemented action=mmdm_action_export_baked_vmd command=export_baked_vmd log_delta=1 … message=导出烘焙 VMD：这一票还没做（票 05）—— File：导出烘焙 VMD（走算子，与 CLI 逐字节对账 = 票 05）
[STEP] window op 10 trigger:mmdm_action_keypose ok=0 status=not-implemented action=mmdm_action_keypose command=keypose log_delta=1 … message=打关键帧：这一票还没做（票 03）—— Edit：打关键帧（位姿就地编辑 + 写回缝 = 票 03）
```

### 9. 真窗口手工跑（`build\mmdm_gui.exe`，`QT_QPA_PLATFORM=windows`）—— 看到了什么 / 没看到什么

① **真窗口起来了，我看到了产品窗口**（同一棵控件树；`--screenshot` 只是给眼睛用）：
```text
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=windows, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
[OK] gui screenshot: path=…\build\logs\gui02-real-window.png size=1280x800 requested=1280x800 bytes=31896 sha256=e8a900f947980d9fb8c3e9974a4a6405260c278a3bc4026df47a6a7863b65cbd colors=238 nonblank=true scaled=1 platform=windows fontdir=none
```
我**看到了**（读那张 PNG）：菜单栏 `File / Edit / View / Help`、左边"大纲 / Outliner"dock（空表头
`对象 / 类型`）、右边"属性 / Properties"dock 写着 `还没有会话：File → 新建工程 / 导入 PMX · VMD`、
底部时间轴 `播放 [滑块] 帧 0 / [0,0] t = 0 s (= 0 帧 / 30 fps)`、中间视口是**黑的**（没有装载模型 ⇒ 没有几何）。
**没看到**任何"（票 N）"占位文本（那张图里没有），也**没有用手去点**那几项 —— 见下。

② **真窗口 + 注入：不弹任何对话框，直接 rc=0**：
```text
[INFO] gui window probe: platform=windows window=1280x800 key widgets=13/13 menus=File,Edit,View,Help
[DIALOG] kind=import-pmx-vmd what='导入 PMX / VMD' filter='模型 / 动作 (*.pmx *.vmd);;PMX 模型 (*.pmx);;VMD 动作 (*.vmd);;全部文件 (*)' source=queue path='assets\fixtures\single-joint-pendulum.pmx'
[STEP] window op 0 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok … command=open_model log_delta=1 log_lines=1 … state=has_session=1 has_model=1 has_motion=0 … bones=4 model='単関節振り子' …
[STATUS] window op 0 path=assets\fixtures\single-joint-pendulum.pmx from_queue=1 statusbar=会话：has_session=1 has_model=1 …
[OK] gui window probe: actions=14 ops=1 log_lines=1（…）
rc=0
```

③ **真窗口 + 没注入：它真的去开对话框了，然后等人点**（这一条我只报**行为**，没有**看到**框子）：
```text
[INFO] gui window probe: platform=windows window=1280x800 key widgets=13/13 menus=File,Edit,View,Help
[PANEL] window properties objectName=mmdm_properties_state found=1 text=还没有会话：File → 新建工程 / 导入 PMX · VMD
[OK]   window action …（14 行动作清单）
[INFO] gui window probe: 下面是每一条 --window-op 的**原始结论**…
（到此为止：**没有** [DIALOG] 行、**没有** [STEP] 行；进程 10 秒后仍在）
TIMEOUT_RC=124
taskkill: ERROR: The process "mmdm_gui.exe" not found.（timeout -k 5 已经把它杀了 ⇒ 桌面上没留窗口）
```
读法：无头那条路的形状是"**立刻**点名 + rc=1"，这里**不是** —— 它在 `ask_file()` 里进了**真**
`QFileDialog` 并**阻塞**等一个人点（10 秒都没退出，被 `timeout -k 5 10` 杀掉）。这是"交互路真的弹框"的
**行为**证据。**我没有看到**那个对话框长什么样，也**没有**用手点过它（我没有眼睛；也不在用户的桌面上
留一个没人关的模态框）。"人点确定之后命令照常跑"这件事与 ② 是**同一段代码**（`answered=true` 之后走
`do_open_model`），但**手工**那一半没有做 —— 如实登记在 §11。

### 10. 全量（原始输出行）+ 计数账

命令顺序按票面纪律：**先** `tools\pack.bat --build-only`（否则便携构建相关用例会红 / 跳），**再** `tools\test.bat`；
两次都在 worktree `.dsh/wt/t-gui02` 里跑（`MMDM_QT_ROOT=<主检出>\.dsh\qt\6.11.2\msvc2022_64`）：

```text
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat" --build-only
[2/3] Linking CXX executable mmdm_gui.exe; copy …python3.dll next to mmdm_gui.exe; …
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui02\build\portable-build\mmdm.exe
[OK] portable build only

$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"          （日志：build\logs\gui02-full-test2.log）

Ran 1357 tests in 643.914s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1357 个用例全部通过
[OK] tests
TEST_RC=0
```
（`[OK] tests` 是 `tools\test.bat` 的收尾 —— 它只在 rc=0 时打这一行。）

**单模块**（目标文件有改动 ⇒ 先重建，再跑）：

```text
$ python tests\run_all.py --pattern "test_60_file_actions.py"
Ran 27 tests in 17.715s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 27 个用例全部通过

$ python tests\run_all.py --pattern "test_59_window_wiring.py"
Ran 31 tests in 8.164s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 31 个用例全部通过
```

**计数账（逐条闭合）**：

| 步骤 | 数 | 出处 |
|---|---|---|
| 基线 `master` @ `9c26215`（票 01 收口后的实测） | 1330 | 票 01 的验收 §12（同一个 `test.bat` 的形状、跳过 0 条） |
| 本票：新 `tests/test_60_file_actions.py` | **+27** | `Ran 27 tests in 17.715s / OK / 跳过 0 条` |
| 本票：改 `tests/test_59_window_wiring.py`（三格 ticket + 正控喂答案） | **±0** | `Ran 31 tests in 8.164s / OK`（票 01 也是 31） |
| 本票：删 / 改别人的用例 | **0** | 见 §7（只改了 test_59 的那四处） |
| 本票：新增 skip | **0** | `[SKIP-CENSUS] 跳过 0 条` |
| = 本票之后**实测** | **1357** | 上面那次全量 `Ran 1357 tests in 643.914s` |

本票的提交里只有 10 个文件（3 新 + 7 改，见 §1 / `git show --stat d7777fa`）：**没有**动任何别的用例，
**没有**新增 / 删除别的测试文件，**没有**提交 `.dsh/tda/miku.pmx` 与 `.dsh/lamb/lamb-long.vmd`
（那两个只是**读**；票面纪律里"绝不提交这两个文件"照办）。

### 11. 没做成的事 / 偏离（如实）

1. **票面的交付物表把"三项 ticket 从 2 变 0"记在 `src/gui/shell.{h,cpp}` 上**：实际那张表
   （`app_actions()`）住在 `src/gui/app_session.cpp` —— 本票改的就是它；`shell.cpp` 里一个 ticket
   数字都没出现（本票对 shell.cpp 的改动只有：失败面 + 两个新 op 的分派）。票面的"只有这一格变"照办了
   （那三个数以外，清单里 11 项一字未改）。
2. **`src/gui/timeline.h` 加了一个读出口**（`project_frame()`），票面的交付物表**没列**它。理由见 §1。
   用它换来的是"打开工程 ⇒ 回到上次停的那一帧"这一条**真的成立**（§3 判据 ② 里 `frame=5` 那一格），
   也把格式里那一格从"只写不读"救活了。
3. **反证 A 的"红"红在哪一条，如实说**：红在判据的第 ② 条（"是**包装器**点的名" + `source=queue-rejected`）；
   第 ③ 条（rc 非零）与第 ④ 条（不留半成品）在没有这个检查时**仍然成立** —— 那是命令那一层的兜底。
   我没有把这条反证写成"没有检查就会写出坏文件"（那会是假的）。
4. **真窗口那条路：我没有用手点过真 `QFileDialog`**。做了三件事（§9）：真窗口截图（看到了产品窗口）、
   无注入时它**弹框并等人点**（10 秒被 `timeout` 杀掉，行为证据）、注入时**不弹框**直接 rc=0。
   **没有看到**那个对话框长什么样，也**没有**验证"人点了确定之后"那一步（那段代码与注入路是同一条）。
5. **`project_frame()` 越界那一条分支没有单独的用例**：现有工程文件都是本程序写出去的，游标必然落在活范围
   里；要构造"文件里记的游标越界"就得手改文件（那是另一件事的现场）。那条分支的代码写了、点名文本写了，
   但**没有被判据看着** —— 登记。
6. **保存失败"不留半个文件"的边界**：包装器拒绝那条路是**保证**（什么都没建，见 §4e）；命令那一层
   （`write_binary_file` 失败）只有**既有实现**的兜底 —— 本票没有宣称原子写，也没有为它加注入 / 反证。
   "不留半个物件"这句话在本票里是**在这一条测试路径上**验证过的，不是对文件系统任何失败模式的全称保证。
7. **探针多了两行输出**（票面没写）：每次问路一行 `[DIALOG] kind=… filter=… source=… path=…`，每条 op 之后
   一行 `[STATUS] window op <i> path=… from_queue=… statusbar=…`。理由：本票两条最关键的判据
   （"**一个**对话框收两种扩展名"与"失败面写进了状态栏"）需要**活控件 / 结构化**的证据，而不是源码里
   grep 一句话。两行都**不进**命令日志（"每条 trigger 恰好一行"不受影响）。
8. **票 01 的一句话被我改真了**：`FileDialogAnswers::next()` 的 "not armed" 那一条文本原文说
   "这一票**没有**接它（票 02 的菜单路径会接）"。现在正常路径走不到它（调用方先看 `armed()`：注入了才
   取答案，没注入由薄壳决定弹框还是拒绝），文本改成了防御性说明；票 59 里那两条断言（"队列**空了**"、
   "不许静默当成「用户取消了」"）**逐字未动**、仍然绿。
9. **"无头"的判据是 `QGuiApplication::platformName() == "offscreen"`**：别的平台（`minimal` / `vnc` 之类）
   会去弹真对话框。本票只在 `offscreen` 与 `windows` 两个平台上验过 —— 登记。
10. **"导入 PMX · VMD" 是"一个对话框 + 按扩展名分支"，不是两步向导**（设计选择与理由见 §2）。如果 tech lead
   要的是"先选模型再选动作"那种向导，那与本票的判据形状不同（本票的 `[DIALOG]` 判据要求"每次触发
   恰好一行 `[DIALOG]`"）。
11. **保存工程的默认文件名**是 `未命名.project.json`（已经在一个工程文件上时沿用它的文件名）；模型名不进
    文件名（可能含 `/` 之类）。这是"人读建议"，不是真值。
12. **`docs/build/qt-gui.md` 里我顺手改了票 01 那三处已经过期的话**（"没实现的那几项"名单 / op 列表 /
    "没注入 ⇒ 也点名拒绝（本票不开真对话框）"）—— 不是本票新增的内容，但留着就是下一轮的地雷（票 01 的
    作者写的是当时的真相）。
13. **主检出被动过（不是我）**：见 §7 第 ② 条 —— 我这一轮里 master 从 `9c26215` 走到了 `c40a1f7`
    （票 03 的票面提交）。本票的分支从 `9c26215` 长出来，合并时请按"master 已经有票 03 的票面"来合
    （两边的文件不重叠，但合并顺序 / 谁先谁后要由 tech lead 定）。




### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：`cae8bb7`（no-ff；基线 `9c26215`）。全量在**主检出**上自己跑了一遍
（`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`，日志 `build/logs/gui02-accept.log`）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1357 tests in 658.157s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1357 个用例全部通过
TEST_RC=0
```

**计数账**：1330（票 01 收口后的实测）+ 27（本票新模块）= **1357 实测** ⇒ 与票面一致；
`tests/test_59_window_wiring.py` 只是被改了行为（`def test_` 条数 **±0**：30 增 / 5 删都在用例体内），
没有删/改别人的用例，没有新增 skip。

**我自己复现到的（不是抄 §2/§3）**：`$MMDM_FILE_DIALOG_ANSWERS` 注入下，探针逐条 op 的原文：

```text
ok=1 cmd=open_model    log_delta=1 upload=459c46be  state=has_model=1 has_motion=0 frame=0 end=0
ok=1 cmd=open_motion   log_delta=1 upload=459c46be  state=has_model=1 has_motion=1 frame=0 end=40
ok=1 cmd=set_frame     log_delta=1 upload=1f65c5ff  state=frame=5 end=40（活末帧）
ok=1 cmd=save_project  log_delta=1 upload=1f65c5ff  msg=保存工程 'build/test-tmp/gui02-accept-check/proj2.json'：3449 字节 sha256=f4fa9a1f…
ok=1 cmd=open_project  log_delta=1 upload=1f65c5ff  msg=format='mmdm.project/1'，模型引用 '../../../assets/fixtures/single-joint-…'（相对路径，ADR-0006）
ok=1 cmd=new_project   log_delta=1 upload=-          state=has_session=0 frame=-1
[OK] gui window probe: actions=14 ops=6 log_lines=6（每条 trigger 恰好一行）
```

两条值得记下来的性质（都是**用法**，不是缺陷）：

1. **一次 `导入 PMX · VMD` = 一个文件**（这正是票面允许并写清的设计：一个对话框、按扩展名分支）。
   要"模型 + 动作"就点/触发两次 —— 我第一次自己复现时按"一次导入两个"写脚本，于是 `frame:5` 被
   点名拒绝（会话当时只有模型、活范围 `[0,0]`），那是我的脚本错、不是命令错。
2. 工程文件往返之后**画面是同一批字节**：`save → open` 之后 `frame=5` 那一行的 `upload=` 与保存前
   **逐字相同**（`1f65c5ff…`）—— 这比"字段一致"更强一点：重开之后画出来的还是那一帧。

**我接受的一条披露**（§11 ⑤）：真 `QFileDialog` 没有被人手点过 —— 只做了行为实验（不注入时它真的
开框并阻塞到被 `timeout` 杀掉；注入时不弹框 rc=0）。"人点对话框"这条要等便携包（票 06）里由人亲眼试；
本票的判据不声称覆盖它（本票也不许在无头下弹模态框，这条**已**被用例钉着）。

**全量档收尾（分支 `green/full-tier`）：本模块的窗口冷启预算 31 → 21（形状改了，量出来的数也变了）**

全量档量出来的真相：本模块 `started 34 windows (budget 31)` ⇒ 这个模块的结论作废。34 = 那些"每条断言起一次窗口"的写法再加上几处 setUpClass 级的窗口（本模块的用例条数今天仍是 29，一条没删、一条没加）。机制给的要求就是本模块该改的那件事：把"每条断言起一次窗口"改成**一个家族跑一串 op、一次窗口**，断言读那一串的逐 op 读数。

改法（`tests/test_60_file_actions.py`；判据一条没放宽、一条没删 —— 两版里所有断言表达式逐条对过，少的那些全是同一个意思的新写法）：

* 新增 `family(*ops, env=...)`：一个家族的一次窗口调用，按 (op 串, 注入) 记忆 —— 同一串 op 只起一次窗口，家族里任何一条用例来要它，拿到的都是**同一次**读数。短的那一条请求用的是家族串的**前缀**（或其中几条 op）：`[STEP]` / `[STATUS]` 都带 op 序号，所以每条断言读自己那一条 op 的格子。
* `[DIALOG]` 那一行没有 op 序号 ⇒ 新增 `dialogs_of(proc, op_indices)`：**调用方点名**哪几条 op 会问对话框（那是判据自己的口径），行的先后 = op 的先后，条数对不上当场红（缺行 / 多行都不许溜过去）。
* 合并的家族（原先各自起窗口的条数 → 现在）：导入两项 + 同两项上"喂错文件"的两条 = 2 → 1；四条"没有会话时什么都不做"（错误面那条 + 包装拒绝三条）= 5 → 1；"工程文件坏掉 / 动作文件不存在"两条 = 2 → 1；"存进一个不存在的目录"两条 = 2 → 1；"打开那个工程 + 再装一份动作"（三条用例读它的逐 op 读数）= 3 → 2；契约那两条读**同一条命令行** = 2 → 1。
* 另有两处改成读**已经跑过的那一次**（不是新实验，是同一批字节再读一遍）：`test_the_project_session_uploads_the_same_bytes_as_the_model_and_motion_session` 的两支分别读"造工程文件那一次"的第 2 条 op 与"打开工程"那一族的第 0 条 op（旧写法读的是各自那一次窗口的 `last_step` 序号 —— 今天这两条 op 的序号正好还是 2 与 0，读数逐位相同）。

* 数出来的结果：`[MODULE] module=test_60_file_actions cases=29 blocks=1 window_cold_starts=21`（29 条用例，与本模块原来一模一样）。预算是这一支**真正的数**，不是"上限给宽一点"；`tests/run_all_collect.py` 那一笔的 31 改成了 21，并把"哪几支不能共用"逐条写进它的理由里。
* 为什么不能再少：写**新产物**的那几次各自要一份新产物（内置脚本存一份 + 旁路 op 存另一份，判据比的正是两份的字节）；save→load→save 那一趟；真夹具来回两趟；与窗口装载对账的那一次 `timeline_dump`；空答案队列那一族（注入不同）；没有注入的三下无头点击；两次一次性探针（`--smoke-test` 与解析期拒绝）；以及"成功那一下的状态栏"那一次（它要在 rc=0 的进程里读 —— 带拒绝的家族不能当它那一支）。

跑过的命令与结果：`mise run test --pattern "test_60_file_actions"`（带构建）⇒ `[RESULT] passed 29, failed 0, errored 0, skipped 0, unknown 0`；同一支在结果文件里的那一行就是上面那条 `[MODULE]`（预算 31 时是 `window_cold_starts=34`）。


- tech lead 复核（`green/full-tier` 落地 `2bed6ca4`）：本条：`test_60_file_actions` 的窗口预算与重构（34 冷启 → 21，29 条用例一条没少）。
  我自己在**落地内容**上整跑了全量档 —— **除票 09 那 4 条散文红之外 0 红 / 0 error / 0 unknown**
  （读数 `build/test-results/20261013T174555Z-full-j8.txt`：非 pass 只有 `test_108`×2 与 `test_118`×2）；
  快档整跑前后都是 `passed 2552, failed 4`（同上那 4 条）、自检档 `passed 260`。
  另：`test_66` 里「同一个数（20）」的来历注释已与 `test_61/62/63` 对齐（同一份按 commit 量的口径），断言一字未动。