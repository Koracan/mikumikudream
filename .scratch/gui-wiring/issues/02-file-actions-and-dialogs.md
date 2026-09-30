# 02: 文件动作的真对话框与错误面（新建 / 导入 PMX · VMD / 打开工程 / 保存工程）

**What to build:** 让 File 菜单里那三项（`导入 PMX · VMD`、`打开工程`、`保存工程`）**真的做事**：人点的时候弹真对话框，无头的时候走注入队列，**两条路走同一条命令**；失败点名、不留半成品。

**Blocked by:** 01（已完成，master `488d32b`）

**Status:** ready-for-agent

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

- [ ] `导入 PMX · VMD`：一个对话框，过滤器同时收 `*.pmx` 与 `*.vmd`；PMX ⇒ 新建会话 + 装上模型；VMD ⇒ 装进**当前**会话的动作。**设计（一个对话框还是两个、先模型后动作还是按扩展名分支）由你定，但必须在票面写清并有无头判据。**
- [ ] 没有模型就导入 VMD ⇒ **点名拒绝**（不许静默成功、不许留下半个会话）。
- [ ] `打开工程` / `保存工程`：走**既有**的工程文件路径（`TimelineSession::open()` 的 `project_load_path` 那一支 / `save_project()`），**不许**另写一份读/写实现。判据：① 与 CLI 的 `--project-load` 在同一个文件上的会话状态逐字段对账；② 存 → 读 → 再存**逐字节相同**（复用票 20 的既有判据）。
- [ ] **对话框的二分**：交互路（真窗口）弹真 `QFileDialog`；无头（offscreen）**绝不**弹模态框 —— 弹了会挂住无人可点的探针。两条路**走同一条命令**（票 01 的 `FileDialogAnswers` 是唯一入口，别开第二处读环境变量的地方）。
- [ ] **错误面**：失败写进**状态栏**（可见、带文件名与原因）+ stderr 一行 + `AppOutcome.message` 点名（文件 / 原因 / 怎么办）。**本票不弹模态消息框**（理由写进 `docs/build/qt-gui.md`：无头下无人可点；真窗口下状态栏够用）。
- [ ] 失败路径（每条都要用例）：不存在的 PMX / 不存在的 VMD / 不存在的工程文件 / 坏 JSON 的工程文件 / 保存到不存在的目录 / 注入队列为空 / 没注入却在无头下点了菜单 ⇒ 全部**点名 + rc 非零 + 不留下半个产物**（保存失败不许留下半个文件）。
- [ ] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 让对话框包装器**不做存在性检查**就交出去 ⇒ 「不存在的文件必须点名」那条红；
      B 让「没有模型就导入 VMD」静默当成成功 ⇒ 那条红。
- [ ] 契约不动：`--smoke-test` 仍 `key widgets=13/13`；动作清单只有那三处 `ticket` 从 2 变 0（其余 11 项一字不改）；`--window-probe` 的「每条 trigger 恰好一行」判据继续；**不许新增 skip**。
- [ ] 上限：`导出烘焙 VMD`（票 05）与 `打关键帧`（票 03）**继续**点名拒绝 —— 本票不许顺手实现它们。
- [ ] 全量 `MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"` ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面贴原始行 + 计数账（本票 = 旧数 + 新模块的条数；删/改别人的用例要单列）。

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
