# 01: 会话搬进窗口（默认窗口就是编辑器）

**What to build:** 让**无参数启动的窗口**自己持有一个会话，并把 File / Edit / View / Help 的菜单项**真的接到会话的命令上**；再给它一条把菜单项真触发一遍的无头判据。

**Blocked by:** —

**Status:** ready-for-agent

## 为什么这一票存在（先读）

便携包没有问题（包内 `MikuMikuDream.exe` 与源同一份构建）。**问题是默认窗口是个空壳**：
`src/gui/shell.cpp` 自票 13/14/15 之后没再改过，`src/gui/**` 里只有**一处** `connect()`（退出），
菜单项是 `menu->addAction(文本)` 出来的**死**项，属性面板写着「属性占位（票 18 起接编辑控件）」。
阶段二把逻辑都做成了无头接缝 + 探针（`TimelineSession` / `GizmoSession` / `Viewport::set_scene` /
`TimelinePanel::attach_session`），**唯独"窗口持有会话并接线"没有人做过** —— 用户点菜单于是什么都不发生。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/app_session.{h,cpp}`（新） | **会话的所有者**：持有 `TimelineSession` + `GizmoSession`，对外是一组命令 + 一份**点名结论** + 一份命令日志 |
| `src/gui/shell.{h,cpp}`（改） | `MainWindow` 持有 `AppSession`；菜单项接到命令上；状态栏显示会话状态；删掉「（票 N）」与「属性占位」这些化石文本 |
| `src/gui/main.cpp`（改） | 新增 `--window-probe`（无头把菜单项真触发一遍）；既有模式语义**一个字都不许变** |
| `tests/test_59_window_wiring.py`（新） | 探针的正控 + 逐条失败路径 + 两条反证（见下） |
| `docs/build/qt-gui.md`（追加一节） | 新窗口怎么用、探针怎么跑、文件对话框注入是什么 |

## 验收清单

- [ ] `AppSession` 命令面（这一票做**前四条**，其余留给 02–05 各自的票）：
      `new_project()` / `open_model(path)` / `open_motion(path)` / `set_frame(frame)` / `undo()` / `redo()` /
      `select_bone(...)` / `status_text()`；每条返回 `ok + 点名文本 + 可判据的量`，并往命令日志追加**恰好一行**。
- [ ] 菜单标签去掉「（票 N）」；`File` = 新建工程 / 导入 PMX · VMD / 打开工程 / 保存工程 / 导出烘焙 VMD / 退出，
      `Edit` = 撤销 / 重做 / 打关键帧，`View` = 视口 / 时间轴 / 面板，`Help` = 用法 / 关于。
      （02/05 才实现对话框与导出；这一票里**没实现的项不许是死项**：触发时返回 ok=false + 点名"这一票还没做（票 0X）"，探针对这些项要求**恰好**这种结论 —— 于是它们既不会静默、也不会被误当成已完成。）
- [ ] 每个菜单项**都有 objectName**（`mmdm_action_new_project` 这种稳定名字，不许用中文文本当键），并进 `key_widgets()` 之外的一份**动作清单**（唯一一份，探针与文档都取它）。
- [ ] `MainWindow` 持有 `AppSession`：`--smoke-test` 下**仍然是只读**（不装载、不写盘、不等待）。
- [ ] `--window-probe`（无头，offscreen）：
      `--window-op` 可重复，op 语法：`trigger:<动作的稳定名>`（**真的** `QAction::trigger()`）、`open-model:<path>`、`open-motion:<path>`、`frame:<n>`、`undo`、`redo`。
      判据三样：① 每条 `trigger` **恰好产生一行**命令日志（没接上 ⇒ 0 行 ⇒ 红）；② 会话状态（有没有模型/动作、当前帧、末帧、撤销 depth/cursor）；③ 视口**上传字节的 sha256**（`ViewportScene` 的指纹；"画面跟着动"的通货）。
- [ ] 文件对话框**注入**（02 会用，这一票先立规矩）：`$MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...]`
      是**测试注入**，注入时对话框包装器返回队列里的下一个路径并打一行 `[INFO] 文件对话框注入：...`；
      队列空了 ⇒ **点名拒绝**（不许静默当成"用户取消了"）。写进 `docs/build/qt-gui.md`。
- [ ] 反证 A：注掉 `新建工程` 那一处 `connect` ⇒ 探针**点名**那个动作、rc=1。
- [ ] 反证 B：把 `新建工程` 接到一个空 lambda ⇒ **同样红**（证明判的是"接上了"，不是"对象存在"）。
      A 与 B 必须共用**同一个**判据函数（`trigger` 的"恰好一行"规则）。
- [ ] 失败路径（每条都要有用例）：打开不存在的模型 / 不存在的动作 / 没模型就 `frame:10` / 空栈 `undo` / 未知 op 文本 ⇒ **点名**、rc 非零、且**不留下半个产物**。
- [ ] `key_widgets()` 若增加控件，**全仓**搜索 `key widgets=13` 与 `13/13` 的每一处钉（已知 5 个测试文件 + `tests/test_13_gui_shell.py` 的 objectName 清单 + 便携包用例），逐个更新并在票面里**解释每一处数字变化**。
- [ ] 全量测试：`MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"` ⇒ `OK`、`[SKIP-CENSUS] 跳过 0 条`；票面里贴原始输出行。
- [ ] 不许新增 skip；需要 miku / lamb 的用例按 `docs/agents/dsh-layout.md` 的纪律**红 + 取回命令**，不 skip。

## 纪律（都写进代码旁边的注释里）

1. **ADR-0007**：窗口里每个动作都是算子或无头函数 —— 不许有"只有点了菜单才会跑"的逻辑。
2. **唯一的写回点**是 `gui/edit_seam.h` 的 `apply_edit_request()`；GUI 里直接改 Scene/Motion 是缺陷（票 16 的反证钉着这条）。
3. 控件与探针读**同一个**结论对象；不许控件一套、探针一套。
4. 目标文件有改动就**重新构建**（陈旧二进制守卫）；日志用**仓库相对**路径（cmd 重定向里绝对盘符会被 shell 吞掉）。
5. 提交前把票面写完（决策 / 实测原始输出 / 反证先红后绿 / 没做成的事），按既有票面的形状。

## 提示（省得重新发明）

- 真窗口怎么接会话：`src/gui/viewport_cli.cpp` 的 `ViewportMode::Render`（`viewport->set_scene(scene)`）与
  `src/gui/gizmo_cli.cpp` 的真窗口那一段（`set_gizmo_session` / `run_gizmo_ops` / `assemble_upload_scene`）。
- 时间轴怎么绑：`TimelinePanel::attach_session(TimelineSession*, start, end, initial)`（`src/gui/timeline_panel.h`）。
- 会话怎么开：`TimelineSession::open(TimelineRequest, &error)`（`src/gui/timeline.h`）。
- 上传字节的指纹：`build_viewport_scene_from_session()`（`src/gui/viewport_scene.h`）+ `upload_evidence_of()`（`src/gui/gizmo_session.h`）。
