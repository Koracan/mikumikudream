# 14: 界面级动作搬到宿主

**What to build:** 打开、装载、指针、导航、选行、步进、播放这些一次用户动作合成好几步调用的串，从会话搬到三个宿主，按 04 统一之后的那一份写法。

**Blocked by:** 04, 09

**Status:** ready-for-agent

- [ ] 每条动作在界面、控制口、命令行三条路上给出同一份读数（举三处可复核的例子）
- [ ] 读数：会话上这类动作方法归零
- [ ] 行为判据（拖动、播放、选行、步进、打开装载）原样绿

## 票 05b 的第二半并进来了（实测之后）

要让会话里那 8 处按名调用消失，必须先让「谁发起」那段代码离开会话。它比票面写的大：约 2500 行、18 个文件。

- `AppSession` 六个动作体：`delete_key`（105 行）、`hold_morph_weight`（110）、`camera_set_key`（50）、`edit_camera`（65）、`keypose`（80）、`collapse_controllers`（60），外加 `edit_pose`（50）
- `GizmoSession` 写入那一半：`run_keypose_op`（280）、`key_the_camera`（35）、`key_the_controller`（90）、`edit_pose_component`（100）、`run_takeover_for`（30）
- `TimelineSession::collapse_controllers` 里那一处（函数本身 500 行）
- 两张声明表（`session_decls.cpp` / `session_rows.cpp`，1978 行）指着的实现也要跟着上去，否则循环链接
- `edit_seam` 那 6 个活的缝函数跟着上去；13 个活调用点跟着各自的动作体上去

**形状只准一种**：发起写的那段代码住在会话之上；`GizmoSession` 那一半拆成「说写什么（一个值）/ 谁写 / 写完收尾」（答案文本、日志行序、`--api-json` 字节一个不许动）。不许 friend、不许回调钩子、不许「稍后再写」的挂点。

验收：会话里按名调用 8 → 1（剩 `digest`，归票 13）；`edit_seam.h` 不再被 `src/session` 下任何文件 include。


## Comments：这一票落了三条，第四件（编辑动作体）卡在哪，量成一张表

### 落了的三条（每条单独提交、各自三样绿）

1. `operators: the two declaration tables move above the arrow`（7f6ca57d）
   两张声明表 `session_decls.{h,cpp}` + `session_rows.{h,cpp}`（2162 行）从 `src/session` 搬进 `src/operators`，
   进已有的 `mmdm_operator_implementations`（没有新目标、没有动层）；会话侧 7 处只在 include、不用的 include 删掉。
   读数：`grep -rn 'session_decls.h\|session_rows.h' src/session` 无输出（搬前 7 处）；按名调用仍是 8（这一条不改行为）。
2. `session: the pointer's phases leave the session; a view takes one gesture and a delta`（25ad17b9）
   `AppSession::navigate_view` 整条删掉：四条相位规则（左键不是导航 / 右键谁也没接 / 拖动要先按下 / 松开只是收尾）
   搬进窗口的 `view_mouse`，相位与按钮两格的所有者改成宿主；会话只剩 `move_view`（一次手势 + 增量），
   窗口也按名走口调它，与脚本那条路同一条算子。`apply_the_view_gesture` / `apply_view_gesture` 不再收相位与按钮。
   读数：`grep -rn 'navigate_view' src/session` 与 `grep -rn 'ViewNavigationEvent\|ViewPointerPhase\|view_navigation_gesture' src/session` 都是无输出。
   夹具的那一处改动：`tests/test_148` 的库外"宿主面"清单里删掉 `session_.navigate_view(...)` 一类（那个方法已经不在了）；
   主张（清单里每个名字都能在库外编过）一字未动，反向那一半（每个会话动作的地址在库外拿不到）照旧。
3. `session: play is one operator; the beat stays in the window's clock`（2f8ae20f）
   `play_pause` 从"只活在窗口里的算子"变成声明表的一行（`kWritesTheView`，答案形状 Text），实现落在
   `operators/session_rows.cpp`；窗口那一侧的同名算子与其"手还按着"的门口检查一起上移（拒绝改成这一行的
   `refusal`，它拿到的那一半借条上有手势现场）。钟仍在窗口：`the_playback_walks_a_beat` 与
   `the_world_goes_on_one_beat` 由窗口的拍子问，走到末帧就停也仍由它说。
   写面读数（`build/mmdm.exe --api-json` 原文）：
       "name": "play_pause", "visible": true, "writes": ["view"], "params": []
   三条路的读数（同一份脚本内容，三处逐字相同；探针 `build/probe/three_paths.py`，不进仓库）：
       [CLI]    SAID [OK] play_pause: the playback runs (it was stopped; the cursor stands on frame 0)
       [PORT]   SAID [OK] play_pause: the playback runs (it was stopped; the cursor stands on frame 0)
       [WINDOW] SAID [OK] play_pause: the playback runs (it was stopped; the cursor stands on frame 0)
   第二、第三处（同一支探针的另外两条动作，三条路逐字相同）：
       step_frame   SAID [OK] step_frame(1): the step went from frame 0 to frame 0, asked for frame 1 and clamped to the first frame)
       attach_view  SAID [OK] attach view: attached=true - the view now looks through the scene camera's own framing at frame 0 (source vmd-key-defaults); …
   控制口与命令行在改之前没有这个门（`--api-json` 里没有 `play_pause`，控制口按名喊它答 refusal）：这一条把门给了三条路。

### 第四件：编辑那一族的动作体（票 05b 的第二半）没有搬，卡点是一对私有的函数

八个动作体、`edit_seam` 六个活缝、13 个活调用点，一个字节都没动。不是工作量的问题：

| 函数 | 它逐项做什么 | 谁读得到 |
| --- | --- | --- |
| `begin(command, action)` | 只写两格：`outcome.command`、`outcome.action`；不读会话任何一格 | 私有，但可以变成值头里的自由函数（它本来就没有会话） |
| `finish(outcome)` | (a) `outcome.state = state()`（`state()` 已是公开读数）；(b) `outcome.log_line = "[OK\|FAIL] command: message \| " + describe_state(state)`（纯格式化）；(c) 往 `carried_` 写 12 格：generation / notes / product_summary / export_progress / file_path / file_source / file_from_queue / log_line / status / message / help_kind / help_payload / view_nav | 私有 |

八个体各自真正用到的私面（脚本量出来的，除 `begin`/`finish` 之外）：
`delete_key`、`camera_set_key`、`edit_camera` 一个也没有；`hold_morph_weight`、`collapse_controllers`、
`set_controller_value` 再加 `the_model_this_call_names`；`edit_pose` 再加 `fill_edit`、`selected_bone_name`；
`keypose` 再加 `fill_edit`、`selected_bone_name`、`candidate_morph_names`、`finish_the_camera_key`。

也就是说八个里有四个的全部障碍就是 `finish()` 一个函数。把它搬上去只有两条路：`friend`，或在会话上开一个公开的
记账/转发口 —— 两条都被本票禁止，而且两条都是票 07/08 的"写面等于返回类型 / 返值化"要撤掉的东西。

所以下一张票的第一步是：把 `carried_`（最后一句判词那几格）搬到宿主（spec 已把它列在宿主事实里：
"上一句错"）。之后 `finish()` 只剩 (a) 一次公开读数 + (b) 一次纯格式化，变成落在会话之上的自由函数，
八个体就能整体搬走，不用 friend、不用转发口。**这一步没有做。**

### 这一票没做到的，明写

- 会话上"这类动作方法"没有归零：`step_frame`、`select_row`、`select_bone`、`pick`、`add_model`、
  `open_motion`、`open_project`、`note_playback` 这些体还在会话里（它们是会话的落地点而不是界面协议，
  但它们每一个都还用 `begin`/`finish`，所以与上面八个体同一个卡点）。
- 按名调用仍是 8（A 不动它；B 移走的是相位规则，那 6 处在 `edit_seam`）；`edit_seam.h` 仍被 14 个会话文件 include。
- 拍子的那一半（`the_playback_walks_a_beat` / `the_world_goes_on_one_beat`）仍在会话上：它们是"走一格"的语义，
  钟与"到末帧就停在哪判"已经在窗口，把它们搬走要另一次的读法（谁持有世界）。

