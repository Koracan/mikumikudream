# 01: 会话搬进窗口（默认窗口就是编辑器）

**What to build:** 让**无参数启动的窗口**自己持有一个会话，并把 File / Edit / View / Help 的菜单项**真的接到会话的命令上**；再给它一条把菜单项真触发一遍的无头判据。

**Blocked by:** —

**Status:** done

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

- [x] `AppSession` 命令面（这一票做**前四条**，其余留给 02–05 各自的票）：
      `new_project()` / `open_model(path)` / `open_motion(path)` / `set_frame(frame)` / `undo()` / `redo()` /
      `select_bone(...)` / `status_text()`；每条返回 `ok + 点名文本 + 可判据的量`，并往命令日志追加**恰好一行**。
- [x] 菜单标签去掉「（票 N）」；`File` = 新建工程 / 导入 PMX · VMD / 打开工程 / 保存工程 / 导出烘焙 VMD / 退出，
      `Edit` = 撤销 / 重做 / 打关键帧，`View` = 视口 / 时间轴 / 面板，`Help` = 用法 / 关于。
      （02/05 才实现对话框与导出；这一票里**没实现的项不许是死项**：触发时返回 ok=false + 点名"这一票还没做（票 0X）"，探针对这些项要求**恰好**这种结论 —— 于是它们既不会静默、也不会被误当成已完成。）
- [x] 每个菜单项**都有 objectName**（`mmdm_action_new_project` 这种稳定名字，不许用中文文本当键），并进 `key_widgets()` 之外的一份**动作清单**（唯一一份，探针与文档都取它）。
- [x] `MainWindow` 持有 `AppSession`：`--smoke-test` 下**仍然是只读**（不装载、不写盘、不等待）。
- [x] `--window-probe`（无头，offscreen）：
      `--window-op` 可重复，op 语法：`trigger:<动作的稳定名>`（**真的** `QAction::trigger()`）、`open-model:<path>`、`open-motion:<path>`、`frame:<n>`、`undo`、`redo`。
      判据三样：① 每条 `trigger` **恰好产生一行**命令日志（没接上 ⇒ 0 行 ⇒ 红）；② 会话状态（有没有模型/动作、当前帧、末帧、撤销 depth/cursor）；③ 视口**上传字节的 sha256**（`ViewportScene` 的指纹；"画面跟着动"的通货）。
      （实现里多一个 `select:<骨下标>` op 与一条 `[PANEL]` 行 —— 理由见 Comments §11.5）
- [x] 文件对话框**注入**（02 会用，这一票先立规矩）：`$MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...]`
      是**测试注入**，注入时对话框包装器返回队列里的下一个路径并打一行 `[INFO] 文件对话框注入：...`；
      队列空了 ⇒ **点名拒绝**（不许静默当成"用户取消了"）。写进 `docs/build/qt-gui.md`。
- [x] 反证 A：注掉 `新建工程` 那一处 `connect` ⇒ 探针**点名**那个动作、rc=1。
- [x] 反证 B：把 `新建工程` 接到一个空 lambda ⇒ **同样红**（证明判的是"接上了"，不是"对象存在"）。
      A 与 B 必须共用**同一个**判据函数（`trigger` 的"恰好一行"规则）。
- [x] 失败路径（每条都要有用例）：打开不存在的模型 / 不存在的动作 / 没模型就 `frame:10` / 空栈 `undo` / 未知 op 文本 ⇒ **点名**、rc 非零、且**不留下半个产物**。
- [x] `key_widgets()` 若增加控件，**全仓**搜索 `key widgets=13` 与 `13/13` 的每一处钉（已知 5 个测试文件 + `tests/test_13_gui_shell.py` 的 objectName 清单 + 便携包用例），逐个更新并在票面里**解释每一处数字变化**。
      （本票**没有**给 `key_widgets()` 加东西 ⇒ 那 13 条与它的钉**一个数字都没动**；动作清单是**另一张**表。见 Comments §10）
- [x] 全量测试：`MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"` ⇒ `OK`、`[SKIP-CENSUS] 跳过 0 条`；票面里贴原始输出行。
      （★ 实测：跑之前 `tests/test_doc_verify_manifest.py` 的两条在 master 上就是红的 —— 它守的 `docs/verify/` 已被 `a091df6 chore: minimal docs` 删掉，那是**漏删的安全网**（控制组的原始输出见 Comments §9）。tech lead 当场裁决："docs_verify 这个测试是我弄坏的，我不想要它但是忘删测试了" ⇒ 本票**删掉** `tests/test_doc_verify_manifest.py`（登记在 Comments §7），删后全量绿 + 跳过 0 条。）
- [x] 不许新增 skip；需要 miku / lamb 的用例按 `docs/agents/dsh-layout.md` 的纪律**红 + 取回命令**，不 skip。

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

## Comments（实现轮；分支 `impl/gui01-session-in-window`；worktree `.dsh/wt/t-gui01`）

**基线**：`master` @ `03ce376`（worktree 从它开出来；**主检出的 HEAD 全程没动**）
**实现 commit**：`e766f7b`（全 sha `e766f7b53d5403ac23ca177656b68c117916bf65`；本文件之外的全部改动）
**票面 commit**：本文件的那一个提交（票面装不下它自己的 sha —— 回报里给出）

**做法**：新增 `src/gui/app_session.{h,cpp}` —— 会话的所有者 + 一组命令 + 一份**点名结论**
（`AppOutcome`：ok + 人话 + 可判据的量 + **恰好一行**命令日志）；`MainWindow` 持有它；菜单项来自
**动作清单** `app_actions()`（唯一一份，14 项），每项有稳定 `objectName`（`mmdm_action_*`）并**真的**
`connect` 到一条命令；`main.cpp` 加 `--window-probe`（真的 `QAction::trigger()` 一遍 + 判据
`check_window_op()`）。`key_widgets()`（票 13 的 13 条）**一个字都没动**。

### 1. 交付物（与票面那张表的出入都在 §11 逐条说明）

| 文件 | 状态 | 作用 |
|---|---|---|
| `src/gui/app_session.h` | 新 | 动作清单 `app_actions()`（14 项）/ `AppOutcome` / `AppState` / `FileDialogAnswers` / `WindowOp` 解析 / `AppSession` 命令面 |
| `src/gui/app_session.cpp` | 新 | 上面那份的实现：装载 / 擦洗 / 撤销重做 / 选择 / 视图显隐 / 用法关于退出 / 文件对话框答案队列 / **装配"要上传的那批字节"** |
| `src/gui/shell.{h,cpp}` | 改 | `MainWindow` 持有 `AppSession`；菜单来自动作清单并接上命令；状态栏 / 时间轴 / 视口 / 面板读**同一份**结论；删掉「（票 N）」与「属性占位（票 18 起接编辑控件）」化石文本；新增 `action_report()` |
| `src/gui/main.cpp` | 改 | `--window-probe` / `--window-op`（解析 + 探针 + 判据函数 `check_window_op()`）；既有模式的语义**一个字都没变** |
| `tests/test_59_window_wiring.py` | 新 | 31 条：动作清单**双向**契约 / 每条 trigger 恰好一行 / 没实现的项点名票号 / 会话状态 + 上传字节指纹 / 真资产（miku+lamb）/ 失败路径 / 对话框注入 |
| `docs/build/qt-gui.md` | 改 | 新增「窗口接线（票 01）」一节（用法 / 判据 / 注入 / 反证 / 实测）+ 用例数那一行加 31 |
| `tests/test_doc_verify_manifest.py` | **删** | 见 §7（tech lead 授权的漏删件） |

### 2. 动作清单（唯一一份，探针与文档都取它）

`--smoke-test`（票 13 的键位契约**一个字都没变**：13/13 + 四个菜单）：

```text
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
rc=0
```

探针逐条报清单（`[OK] window action ...`，14 行；schema 固定）：

```text
[INFO] gui window probe: platform=offscreen window=1280x800 key widgets=13/13 menus=File,Edit,View,Help
[PANEL] window properties objectName=mmdm_properties_state found=1 text=还没有会话：File → 新建工程 / 导入 PMX · VMD
[OK]   window action mmdm_action_new_project found=1 objectName=mmdm_action_new_project menu=mmdm_menu_file command=new_project ticket=0 label=新建工程
[OK]   window action mmdm_action_import_pmx_vmd found=1 objectName=mmdm_action_import_pmx_vmd menu=mmdm_menu_file command=open_model ticket=2 label=导入 PMX · VMD
[OK]   window action mmdm_action_open_project found=1 objectName=mmdm_action_open_project menu=mmdm_menu_file command=open_project ticket=2 label=打开工程
[OK]   window action mmdm_action_save_project found=1 objectName=mmdm_action_save_project menu=mmdm_menu_file command=save_project ticket=2 label=保存工程
[OK]   window action mmdm_action_export_baked_vmd found=1 objectName=mmdm_action_export_baked_vmd menu=mmdm_menu_file command=export_baked_vmd ticket=5 label=导出烘焙 VMD
[OK]   window action mmdm_action_quit found=1 objectName=mmdm_action_quit menu=mmdm_menu_file command=quit ticket=0 label=退出
[OK]   window action mmdm_action_undo found=1 objectName=mmdm_action_undo menu=mmdm_menu_edit command=undo ticket=0 label=撤销
[OK]   window action mmdm_action_redo found=1 objectName=mmdm_action_redo menu=mmdm_menu_edit command=redo ticket=0 label=重做
[OK]   window action mmdm_action_keypose found=1 objectName=mmdm_action_keypose menu=mmdm_menu_edit command=keypose ticket=3 label=打关键帧
[OK]   window action mmdm_action_view_viewport found=1 objectName=mmdm_action_view_viewport menu=mmdm_menu_view command=toggle_viewport ticket=0 label=视口
[OK]   window action mmdm_action_view_timeline found=1 objectName=mmdm_action_view_timeline menu=mmdm_menu_view command=toggle_timeline ticket=0 label=时间轴
[OK]   window action mmdm_action_view_panels found=1 objectName=mmdm_action_view_panels menu=mmdm_menu_view command=toggle_panels ticket=0 label=面板
[OK]   window action mmdm_action_help_usage found=1 objectName=mmdm_action_help_usage menu=mmdm_menu_help command=help_usage ticket=0 label=用法
[OK]   window action mmdm_action_help_about found=1 objectName=mmdm_action_help_about menu=mmdm_menu_help command=help_about ticket=0 label=关于
[OK] gui window probe: actions=14 ops=1 log_lines=1（每条 trigger 恰好一行；会话状态与要上传的那批字节的 sha256 见上）
rc=0
```

判据在 `tests/test_59_window_wiring.py` 里**独立**写着同一份名单（稳定名 → 菜单 / 命令 / 票号），
**双向**比：少一条、多一条、挂错菜单、接错命令、票号台账不对都红；显示文本里出现「（票」也红。

### 3. 每条 trigger **恰好一行**命令日志（14 项全触发一遍）

跑法：`MMDM_TIMELINE_SHRINK_LAST_FRAME=1`（**测试注入**：装载期做一次真实编辑 ⇒ 栈非空，
撤销/重做这两项走"会成功"的那条路）+ 打开 fixture 模型/动作 + 14 个 `trigger:` op。

```text
op 2 trigger:mmdm_action_undo ok=1 status=ok action=mmdm_action_undo command=undo log_delta=1
op 3 trigger:mmdm_action_redo ok=1 status=ok action=mmdm_action_redo command=redo log_delta=1
op 4 trigger:mmdm_action_new_project ok=1 status=ok action=mmdm_action_new_project command=new_project log_delta=1
op 5 trigger:mmdm_action_import_pmx_vmd ok=0 status=not-implemented action=mmdm_action_import_pmx_vmd command=open_model log_delta=1
op 6 trigger:mmdm_action_open_project ok=0 status=not-implemented action=mmdm_action_open_project command=open_project log_delta=1
op 7 trigger:mmdm_action_save_project ok=0 status=not-implemented action=mmdm_action_save_project command=save_project log_delta=1
op 8 trigger:mmdm_action_export_baked_vmd ok=0 status=not-implemented action=mmdm_action_export_baked_vmd command=export_baked_vmd log_delta=1
op 9 trigger:mmdm_action_quit ok=1 status=ok action=mmdm_action_quit command=quit log_delta=1
op 10 trigger:mmdm_action_keypose ok=0 status=not-implemented action=mmdm_action_keypose command=keypose log_delta=1
op 11 trigger:mmdm_action_view_viewport ok=1 status=ok action=mmdm_action_view_viewport command=toggle_viewport log_delta=1
op 12 trigger:mmdm_action_view_timeline ok=1 status=ok action=mmdm_action_view_timeline command=toggle_timeline log_delta=1
op 13 trigger:mmdm_action_view_panels ok=1 status=ok action=mmdm_action_view_panels command=toggle_panels log_delta=1
op 14 trigger:mmdm_action_help_usage ok=1 status=ok action=mmdm_action_help_usage command=help_usage log_delta=1
op 15 trigger:mmdm_action_help_about ok=1 status=ok action=mmdm_action_help_about command=help_about log_delta=1
[OK] gui window probe: actions=14 ops=16 log_lines=16（每条 trigger 恰好一行；会话状态与要上传的那批字节的 sha256 见上）
rc=0
```

（`log_delta=1` 在**每一条** op 上；摘要是 `log_lines=16` = 2 条 open + 14 条 trigger。撤销/重做
真的动了游标：`undo_depth=1 undo_cursor=1` → 撤销后 `cursor=0` → 重做后 `cursor=1`，
消息里点名 `撤销 'shrink-last-frame-keys'：1 条 delta；depth 1 -> 1，cursor 1 -> 0`。）

### 4. 没实现的菜单项**不是死项**（点名票号）

```text
导入 PMX · VMD：这一票还没做（票 02）—— File：导入 PMX / VMD（真对话框与错误面 = 票 02）
打开工程：这一票还没做（票 02）—— File：打开工程文件（= 票 02）
保存工程：这一票还没做（票 02）—— File：保存工程文件（= 票 02）
导出烘焙 VMD：这一票还没做（票 05）—— File：导出烘焙 VMD（走算子，与 CLI 逐字节对账 = 票 05）
打关键帧：这一票还没做（票 03）—— Edit：打关键帧（位姿就地编辑 + 写回缝 = 票 03）
```

探针自己**要求**这五项"恰好"给出这种结论（`check_window_op()` 的第 ③ 条；`ok=false` +
消息里逐字含 `not_implemented_text()`），而且它们**不算红**（设计好的拒绝）；除它们之外的任何
点名拒绝都算红（见 §6）。

### 5. 会话状态 + 上传字节指纹（"画面跟着动"的通货）

fixture（`single-joint-pendulum`，4 根骨）：装载 → 第 0 帧 → 第 5 帧 → 选中骨 #3。

```text
[STEP] window op 0 open-model:assets/fixtures/single-joint-pendulum.pmx ok=1 status=ok action=open_model command=open_model log_delta=1 log_lines=1 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 viewport=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=0 frame=0 start=0 end=0 load_end=0 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=4 commands=1 model='単関節振り子' upload_error=- message=打开模型 'assets/fixtures/single-joint-pendulum.pmx'：模型名 '単関節振り子'，4 根骨；还没有动作
[STEP] window op 1 open-motion:assets/fixtures/single-joint-pendulum.vmd ok=1 status=ok action=open_motion command=open_motion log_delta=1 log_lines=2 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 viewport=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=4 commands=2 model='単関節振り子' upload_error=- message=打开动作 'assets/fixtures/single-joint-pendulum.vmd'：第 0..40 帧（41 帧；末帧是**活**范围）
[STEP] window op 3 frame:5 ok=1 status=ok action=set_frame command=set_frame log_delta=1 log_lines=4 upload=1f65c5fffcdf58ab2fd099218bc6cd8e3feab725403b93fbc7b8de0642c374a2 viewport=1f65c5fffcdf58ab2fd099218bc6cd8e3feab725403b93fbc7b8de0642c374a2 upload_vertices=24 upload_indices=72 upload_frame=5 state=has_session=1 has_model=1 has_motion=1 frame=5 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=4 commands=4 model='単関節振り子' upload_error=- message=set_frame(5)：会话停在第 5 帧（cache=miss）
[STEP] window op 4 select:3 ok=1 status=ok action=select_bone command=select_bone log_delta=1 log_lines=5 upload=1f65c5fffcdf58ab2fd099218bc6cd8e3feab725403b93fbc7b8de0642c374a2 viewport=1f65c5fffcdf58ab2fd099218bc6cd8e3feab725403b93fbc7b8de0642c374a2 upload_vertices=24 upload_indices=72 upload_frame=5 state=has_session=1 has_model=1 has_motion=1 frame=5 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 selected_bone=3 selected_name='先端' bones=4 commands=5 model='単関節振り子' upload_error=- message=选中骨 #3 '先端'（视口/大纲的双向同步是票 03 的活；这里先有那个状态）
rc=0
```

* 第 0 帧 `459c46be…` ≠ 第 5 帧 `1f65c5ff…` ⇒ **画面跟着帧动**（指纹 = `ViewportScene` 的顶点字节 +
  索引字节 sha256，与 `--viewport-dump` / `--gizmo-dump` 同一条口径）。
* 每一行里 `viewport=<sha>`（控件里那一份）与 `upload=<sha>`（结论里那一份）**逐字相同** ——
  控件与探针读的是同一个对象（探针自己也在 `check_window_op()` 第 ④ 条上判它）。

真资产（`require_miku()` / `require_lamb()`：**缺了红**，不 skip —— 本机两份都在）：

```text
[STEP] window op 0 open-model:…\.dsh\tda\miku.pmx ok=1 … upload=ca62b70f94492129ab6f100c2f90203c100c91a1d031c4f06b8d0a353ae0673a viewport=ca62b70f… upload_frame=0 state=has_session=1 has_model=1 has_motion=0 frame=0 … bones=206 commands=1 model='Tda式ミク・アペンド' …
[STEP] window op 1 open-motion:…\.dsh\lamb\lamb-long.vmd ok=1 … upload=c37785b7a2df51a5c62933b71269c5f06eba2c7c58d9729ec35d35dfb742a5da viewport=c37785b7… upload_frame=0 state=… has_motion=1 frame=0 start=0 end=7191 load_end=7191 … bones=206 commands=2 …
[STEP] window op 3 frame:10 ok=1 … upload=8e7ce3932728f8457bfc646abae9387589aaebbc75786eab690717b02dcc4569 viewport=8e7ce393… upload_frame=10 state=… frame=10 … commands=4 …
rc=0
```

（miku 的实例 0：**206 根骨 / 25164 顶点 / 100233 索引**；lamb-long 的**活**末帧 `7191`。
第 0 帧 `c37785b7…` ≠ 第 10 帧 `8e7ce393…`。）

### 6. 失败路径（点名 + **rc 非零** + 不留下半个产物）

```text
### 打开不存在的模型（前一条会话必须原样留着）
rc=1
[STEP] window op 3 open-model:assets/fixtures/no-such-model-anywhere.pmx ok=0 status=refused action=open_model command=open_model log_delta=1 log_lines=4 … state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 selected_bone=3 selected_name='先端' bones=4 commands=4 model='単関節振り子' … message=打开模型 'assets/fixtures/no-such-model-anywhere.pmx' 失败：读不了模型 'assets/fixtures/no-such-model-anywhere.pmx'：file not found: assets/fixtures/no-such-model-anywhere.pmx
[FAIL] gui window probe: 上面逐条点名的那一条没过（rc=1）

### 打开不存在的动作
rc=1
[FAIL] window op 1 open-motion:assets/fixtures/no-such-motion.vmd：命令点名拒绝了（rc=1）：打开动作 'assets/fixtures/no-such-motion.vmd' 失败：读不了动作 'assets/fixtures/no-such-motion.vmd'：file not found: assets/fixtures/no-such-motion.vmd

### 没有会话就 frame:10
rc=1
[FAIL] window op 0 frame:10：命令点名拒绝了（rc=1）：set_frame(10)：还没有会话（先新建工程 / 导入模型）—— 帧号无处可放

### 越界帧 frame:41
rc=1
[STEP] window op 2 frame:41 ok=0 status=refused action=set_frame command=set_frame log_delta=1 log_lines=3
[FAIL] window op 2 frame:41：命令点名拒绝了（rc=1）：set_frame(41) 被拒绝：[FAIL] timeline: 第 41 帧不在 [start, end] = [0, 40] 里（时间轴只有这一段；越界的擦洗不许静默夹取。这里的 end 是**活**范围：装载记录是 40，编辑之后两者会不同）

### 空栈 undo
rc=1
[FAIL] window op 1 undo：命令点名拒绝了（rc=1）：撤销没有做成：撤销栈：没有可撤销的一步（depth=0，cursor=0）。注意：撤销的是**编辑**（一次手势 = 一步），擦洗不进栈 —— 擦洗之后栈当然还是原样

### 未知 op 文本（解析期拒绝）
rc=2
[FAIL] --window-op：op 'bogus-op:text' 认不出来：只认这些前缀。语法：trigger:<动作稳定名> | open-model:<path> | open-motion:<path> | frame:<n> | undo | redo | select:<骨下标>

### 未知动作名
rc=2
[FAIL] --window-op：op 'trigger:mmdm_action_no_such_action' 认不出来：动作稳定名 'mmdm_action_no_such_action' 不在动作清单（app_actions()）里；清单：mmdm_action_new_project, … mmdm_action_help_about

### 与别的模式互斥
rc=1
[FAIL] --smoke-test 不能与 --window-probe 同时用（本模式只认 --window-probe / --window-op；各模式见 --help）
```

"不留下半个产物"的字据是上面第一段：失败的 `open-model` 之后，会话仍然是**上一条**那个
（`has_model=1 model='単関節振り子' frame=0 selected_bone=3`）—— 装载进一个**新** `TimelineSession`，
成功了才换上来（`AppSession::load()`）；越界的擦洗之后游标还在第 0 帧（`go_to` 越界时先返回、
一个字段都不写）。

### 7. 我改了谁、为什么

* **只删了一个别人的文件**：`tests/test_doc_verify_manifest.py`（65 行）。它守的 `docs/verify/` 已被
  `a091df6 chore: minimal docs` 删掉 ⇒ 这两条在 master 上就是红的（控制组原文见 §9）。
  tech lead 当场裁决："docs_verify 这个测试是我弄坏的，我不想要它但是忘删测试了" ⇒ 本票删掉它。
  全仓只有这一处引用它（`grep` 过；其余提到 `docs/verify/` 的地方都是注释）。
* 其余 6 个路径都是本票的交付物（§1），**没有改任何既有测试**。
* 主检出的 HEAD 没动过（`git -C <主检出> rev-parse HEAD` 仍是 `03ce376`）。

### 8. 反证 A / B（先红 → 还原 → 绿；两条共用**同一个**判据函数）

**反证 A：注掉「新建工程」那一处 `connect`**（`src/gui/shell.cpp` 的 `build_menus()` 里那个
`QObject::connect(action, &QAction::triggered, …)`，只对 `mmdm_action_new_project` 跳过）→ 重新 build：

```text
[FAIL] window op 0 trigger:mmdm_action_new_project：op 'trigger:mmdm_action_new_project' 让命令日志长了 0 行（期望**恰好 1 行**）：这一项**没有接到会话上**（connect 被摘掉了？接到一个空 lambda 了？命令里忘了记账？）。这一条就是票 01 的头号判据 —— 反证 A（注掉一处 connect）与反证 B（把它接到空 lambda）都靠它红。
[STEP] window op 0 trigger:mmdm_action_new_project ok=0 status= action= command= log_delta=0 log_lines=0 upload=- viewport=- … commands=0 model='' upload_error=- message=
[FAIL] gui window probe: 上面逐条点名的那一条没过（rc=1）
rc=1
```

**反证 B：把它接到一个空 lambda**（`QObject::connect(action, &QAction::triggered, this, []() {});`）
→ 重新 build：**逐字相同**的红（同一条 `[FAIL]`、同样 `log_delta=0`、`rc=1`）：

```text
[FAIL] window op 0 trigger:mmdm_action_new_project：op 'trigger:mmdm_action_new_project' 让命令日志长了 0 行（期望**恰好 1 行**）：…（同上）
[STEP] window op 0 trigger:mmdm_action_new_project ok=0 status= action= command= log_delta=0 log_lines=0 … commands=0 …
[FAIL] gui window probe: 上面逐条点名的那一条没过（rc=1）
rc=1
```

**还原那一行 connect → 重新 build → 绿**：

```text
[STEP] window op 0 trigger:mmdm_action_new_project ok=1 status=ok action=mmdm_action_new_project command=new_project log_delta=1 log_lines=1 … state=has_session=0 … commands=1 model='' … message=新建工程：本来就是空会话（这一步仍然是一条命令，照样记一行）
[OK] gui window probe: actions=14 ops=1 log_lines=1（每条 trigger 恰好一行；会话状态与要上传的那批字节的 sha256 见上）
rc=0
```

反证三问：① 这个改动让被测的那个数变了吗 —— 变：`log_delta` 1 → 0（命令日志一行都不长）；
② 它只动了被测的那一样吗 —— 只动 `mmdm_action_new_project` 那一处 connect（其余 13 项照旧绿）；
③ 不写这段代码这条判据会红吗 —— 会：没有 `--window-probe` 的"恰好一行"这条规则，
"菜单项是死项"在无头下与"接上了"看起来一模一样（这正是 spec 的 Problem Statement）。

### 9. 全量（原始输出行）+ 控制组

三次跑都是 `MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"`（带 `MMDM_QT_ROOT=…\.dsh\qt\6.11.2\msvc2022_64`），
都在 worktree `.dsh/wt/t-gui01` 里：

**跑①（只 build 了开发构建）**：`Ran 1295 tests in 564.140s` / `FAILED (failures=2, errors=8, skipped=3)`
/ `[SKIP-CENSUS] 跳过 3 条` —— 10 条红 + 3 条 skip **全是**"`build/portable-build` / `docs/verify` 这种
不在工作树里的东西"，与 GUI 无关（工作树里没有便携构建；它在主检出里）。

**跑②（先 `tools\pack.bat --build-only` 建出本工作树的便携构建）**：

```text
Ran 1332 tests in 726.477s

FAILED (failures=2)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 1332 个用例，2 个失败/出错
```

只剩 §7 那两个漏删安全网的红。

**控制组**（判据在控制组上也红 ⇒ 那是仪器的性质，不是产品缺陷）：在**主检出**
（`master` @ `03ce376`，未改一行）上跑同一个模块：

```text
FAIL: test_the_readme_says_how_to_run_it_and_keeps_the_zero_skip_baseline (test_doc_verify_manifest.TheDocVerifySuiteIsStillThereTest…)
FAIL: test_the_runner_exists_and_lists_its_modules (test_doc_verify_manifest.TheDocVerifySuiteIsStillThereTest…)
Ran 2 tests in 0.004s
FAILED (failures=2)
```

**跑③（删掉那个漏删的安全网之后；最终验收）**：
~~~text
Ran 1330 tests in 703.429s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1330 个用例全部通过
[OK] tests
~~~


### 10. 每个数字的来源与变化

| 数字 | 来源（命令 / file:line） | 本票的变化 |
|---|---|---|
| `key widgets=13/13` | `mmdm_gui --smoke-test`（输出在 §2） | **没变**：`key_widgets()` 一条都没加（`src/gui/shell.cpp` 的那张表原样）。全仓 `13/13` 与 `key widgets=13` 的 7 处钉（`tests/test_06_portable_package.py:388`、`test_15_timeline.py:672`、`test_16_selection.py:897`、`test_18_keyframing_loop.py:588`、`test_34_session_camera.py:653`、`docs/build/portable.md:61`、`docs/build/qt-gui.md` 的冒烟那节）**一个都没动** —— 动作清单是**另一张**表（`app_actions()`） |
| `actions=14` | 探针（§3） | 新：File 6 + Edit 3 + View 3 + Help 2 |
| `log_lines=16` | 探针（§3） | 新：2 条 open + 14 条 trigger，每条 +1 |
| `459c46be…` / `1f65c5ff…` | 探针（§5，第 0 帧 / 第 5 帧） | 新：装配指纹（`ViewportScene`） |
| `ca62b70f…` / `c37785b7…` / `8e7ce393…` | 探针（§5，miku 装载 / +lamb 帧 0 / 帧 10） | 新 |
| miku：`bones=206` / `25164 顶点` / `100233 索引` | 探针（§5）+ `mmdm inspect` 同源 | 新转记（真资产，来自 `.dsh/tda/miku.pmx`） |
| lamb：`end=7191 load_end=7191` | 探针（§5） | 新转记（真资产，来自 `.dsh/lamb/lamb-long.vmd`） |
| `tests/test_59_window_wiring.py` 31 条 | `python tests\run_all.py --pattern "test_59_window_wiring.py"` | 新：`Ran 31 tests in 10.711s` / `OK` / `[SKIP-CENSUS] 跳过 0 条` |
| 全量 `1332` / `1330` 条 | §9 的三次跑 | 新：本票 +31 条（1295 → 1332；删掉 2 条漏删件之后 1330） |

### 11. 没做成的事 / 偏离（如实）

1. **`GizmoSession` 没有持有**：票面写"持有 `TimelineSession` + `GizmoSession`"，本票只做到前一半。
   理由：`GizmoSession` 自己**内部**装一份 `TimelineSession`（`GizmoSession::open` 会再读一遍盘），
   窗口同时持有两个 = 两份 `Scene` 必然漂（本仓点名的缺陷形状）；而它的 `open()` 还要求"非空 ops +
   视口宽高"。本票的命令面不需要拾取（`select_bone` 只记下标 + 骨名）。**03/04 接拾取时**要么给
   `GizmoSession` 一个"借用会话"的口子，要么在它里面加一个 `timeline()` 访问器 —— 那是那一票的设计决定；
   本票的选择状态（`selected_bone` + 骨名）已经放在 `AppSession` 里，03 直接用它。
2. **`status_text()` 是只读出口**（`AppSession::state_text()` / `state()`），**不**追加命令日志行：
   它是 getter，"每命令恰好一行"由每条命令自己负责（写得写在 `app_session.h` 的 ①③ 两条注里）。
   控件（状态栏 / 属性面板）与探针读的就是它 —— 一份拼写。
3. **会话 profile = `none`**：交互会话求"姿态 + IK"（空步进器），与 `--gizmo-window` 的会话默认一致。
   "窗口里要不要真的推进物理"本票不做决定（登记在此）。
4. **装配尺寸固定 1280x800**（`app_session.cpp` 的 `kAppSessionViewportWidth/Height`）：真窗口控件的
   实际像素尺寸要 **票 04** 接上（本票的指纹只用于"字节变了没有"，与像素尺寸无关）。
5. **探针多了两个东西**（票面 op 语法之外的）：`select:<骨下标>` 与一条 `[PANEL]` 行。理由：
   `select_bone` 是命令面的一员，票面那 6 个 op 里没有一条能走到它 ⇒ 它会**一条判据都没有**
   （正是本票要消灭的"没被执行"）；`[PANEL]` 行让"属性面板不再写化石文本"这条票面要求有一个
   **活控件**级判据（读 `QLabel::text()`，不是 grep 源码）。两者都写进了 `--help` 与
   `docs/build/qt-gui.md`。
6. **真窗口（D3D11）那条路**本票没做手工验收：`--window-probe` 按设计是 offscreen（无头下的判据）；
   真窗口那条路是"用眼睛看"的产品路径（菜单 / 面板 / 视口都在真窗口里），要手工跑
   `build\mmdm_gui.exe`（`docs/build/qt-gui.md` 那一节给了命令）。本票不声称手工看过它。
7. **没有在真窗口里量 `Viewport::uploads()`**：offscreen 拿不到 RHI ⇒ 上传账本是空的；本票的③用的是
   "**要上传的那批字节**"的 sha256（同一条装配实现、真窗口 `set_scene()` 交出去的也是这一份），
   与 `--gizmo-dump` / `--viewport-dump` 同一条口径。真正的 `uploads()` 断言属于 **票 04**。


### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：`2098ec5`（no-ff；基线 `03ce376`）。全量在**主检出**上自己跑了一遍（顺序 =
`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`，日志 `build/logs/gui01-accept.log`）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1330 tests in 731.236s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1330 个用例全部通过
TEST_RC=0
```

**票面数字的独立复现**（我自己的命令，不是抄 §2/§3/§5；全量日志不回声子进程 banner，所以单独跑）：

| 票面说法 | 我复现到的 |
|---|---|
| `--smoke-test` 的 `key widgets=13/13` | `key widgets=13/13`、`menus=File,Edit,View,Help` |
| 探针 `actions=14` | `actions=14`（14 项的 objectName / menu / command / ticket 逐项打印） |
| 单关节振子 fixture：帧 0 `459c46be…` ≠ 帧 5 `1f65c5ff…` | `459c46be2dc6c7f1…` / `1f65c5fffcdf58ab…` **逐字相同** |
| miku：`ca62b70f…`，206 骨 / 25164 顶点 / 100233 索引 | 同（模型名 `Tda式ミク・アペンド`） |
| lamb：帧 0 `c37785b7…` ≠ 帧 10 `8e7ce393…`，活末帧 7191 | 同（`end=7191 load_end=7191`） |
| 每行 `viewport=` 与 `upload=` 逐字相同 | 同（两路取的是同一个 `ViewportScene`） |

**计数账（逐条闭合）**：

| 步骤 | 数 | 出处 |
|---|---|---|
| `docs/verify/` 那一轮收口之后 | 1306 | `.scratch/verify-suite/issues/01` / `02` 的拆账 |
| 后来的 `dc892f7 chore: minimal docs 02` 删掉 `tests/test_02_discipline_docs.py` | −5 | `git show dc892f7^:tests/test_02_discipline_docs.py` 数出 5 个 `def test_` |
| = 本合并**之前**的 master | **1301** | |
| 本合并：删 `tests/test_doc_verify_manifest.py`（tech lead 裁决） | −2 | 控制组原文 §9 |
| 本合并：新 `tests/test_59_window_wiring.py` | +31 | `Ran 31 tests in 10.711s` |
| = 本合并**之后**实测 | **1330** | 上面那次全量 |

`git log --diff-filter=A/D -- tests/ d2cdc0f..HEAD` 里除这三处外**没有别的**测试文件增删 ⇒ 账闭合
（`.scratch/verify-suite` 那张 1306 不是错的，它记的是它自己那一轮收口时的数）。

**一条使用性质（不是缺陷，记下来免得误判）**：`--window-op` 的脚本必须是**合法脚本** ——
某一条 op 自己失败（空栈上 `trigger:mmdm_action_undo`、没有模型就 `frame:10`）会让探针 rc=1，
这正是 §6 要的判决。写脚本时别把「先在空会话上 undo」这种顺序当成无害的暖场。
