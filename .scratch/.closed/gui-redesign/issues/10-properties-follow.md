# 10: 属性面板跟手

**What to build:** 属性面板里的数值输入走与拖动同一条手势覆盖：输入过程中预览跟手，回车或失焦落一次事务。非法输入点名拒绝，预览回到原值。

**Blocked by:** 09 拖动 = 一拍

**Status:** done（实现 commit `86b3e6b5`，合入 main 时 rebase）

- [x] 改数字时预览跟手（同一条覆盖，不是另写一条路）
- [x] 回车或失焦落一次事务；连续输入只留一条撤销项
- [x] 非法输入点名拒绝，预览回到原值，会话不被写坏

## Comments

判据 `tests/test_197_the_properties_follow_the_number.py`（真窗口两次启动：一次 python 脚本走完整条手势，一次控制端口窗口读相位账）。逐条读数（同一次跑内，不与任何存盘基线比）：

1. 输入中画面跟手：上传账 `uploads 3 → 4 → 5 → 6`（两个打字帧各 +1、回车 +1），三批上传的 `skin_count` 是 1 / 1 / 1；被改那根骨（#1 支点）的子骨世界位置 `0.300000012, 0.699999988, 0` → `0.800000012, …` → `1.04999995, …`，回车之后读到的仍是 `1.04999995, …`（写下的键复现了你看见的那一份）。面板活控件那一格在打字中就读着打进去的数，世界全程停在导出预览那一帧（`world_frame` 0）。
2. 覆盖只喂求值：打字期间撤销栈 `0 / 0 / 0`、编辑数据摘要 `63cca757 → 63cca757` 不动，而子骨照样跟着动；落笔那一下摘要才变（→ `407743b4`）。
3. 一次编辑一条撤销项：连打几个字 0 条，回车恰 1 条；紧接着失焦仍是 1（不是 +2）；另一次编辑失焦之后 2；一个步进键仍是 2、回车 3。写回缝只在两次回车那两拍各写一次（`[GIZMO] edit_wrote` 落在 op 22 与 op 82，两个 blur 里第一个 0、第二个 1）。
4. 非法输入：先打 `2`（预览动到 `2.29999995, …`），再打成 `2x` 然后回车 ⇒ 答案点名这一格与这一串字：`change number (px = '2x'): that is not a number - NOTHING was written (no key, no undo entry), and the picture is back on the number this frame has`；画面回到打这串字之前那一份（`1.79999995, …`），撤销栈 `2 → 2`、编辑数据摘要 `06e9141a` 不变，控件里的字回到 `1.500000`。
5. 取消（Esc）不写任何东西：子骨 `1.79999995 → 3.29999995 → 1.79999995`，撤销栈 2 不动。
6. 相位账（控制端口）：两次打字各 `evaluation_replay = 0`、`viewport_assembly ≥ 1`；回车那一拍 `evaluation_replay = 2`（重放与整模型摘要只在那一下）。
7. 步进键（`|` 与箭头）走同一条路：子骨 `1.79999995 → 1.9000001`，面板 `1.6`，撤销栈 2（不涨）、摘要不变；回车之后 3、摘要 `06e9141a → 2b2bb37b`。

跑过的注入（各改一处、重编、跑本模块，跑完改回去；两次都在最终代码上重跑过，逐字读数在判据的文件头里）：

- 预览绕开手势覆盖（`app_session_edit.cpp` 的 `preview_pose_component` 不再 `set_gesture_override` / `beat_the_gesture`，只把这一帧交出去）⇒ 七条里六条红；第一条红在"画面跟着走"：`uploads [3, 3, 3, 4]`（两个打字帧一格都没交），子骨一动不动 `[0.3, 0.7, 0] -> [0.3, 0.7, 0]`；"覆盖只喂求值"那一条红在 `this arm judges nothing: the child bone never moved while typing`。这条注入就是"同一条覆盖 / 第二条只蒙皮不评估的路"的对照，判据分得开。
- 去掉"一次编辑只落一笔"那条闸（`properties_panel.cpp` 的 `finished` 里 `dirty_` 那两行），并让失焦那一下再把同一个槽走一次（Qt 在一次回车之后再失焦时真的会再发一次 `editingFinished`）⇒ 第三条红：`the script drove no two successful blurs at all: []`（那一次调用落了两笔事务，被"一次调用一行账"点名拒绝）。带闸时同一个脚本、同一个第二个信号是绿的。

判不了的（记在这里，免得被当成"已经判过"）：

- 跟随的帧率与落后：只进 `mise run bench`，绝对读数只记不判。
- 覆盖进不进工程文件、导出里看不看得见：那是导出那几条判据的射程；这里判的是"不是编辑数据、不进撤销栈、不重放"。
- 付与与 IK 各自跟着重解：本票的样机（`single-joint-pendulum`）既没有付与链也没有 IK 链，判的是子骨世界位置。覆盖进求值的位置（动作之后、付与与 IK 之前）与拖动读的是同一处代码（`set_gesture_override` / `beat_the_gesture`），这一票的读数不能替"付与与 IK 一定跟着动"作证。
- 面板把这一串字显示成什么样子（i18n、排版）：不是事实，不判。

偏离（点名）：

- 在允许改的那几处之外动了六个文件：`src/gui/interface_input_operators.{cpp,h}`、`src/gui/interface_layer_operators.{cpp,h}`（新窗口入口 `properties_field`：ADR-0051 那条"这一档要在无头驱动那条路上触达得到"要求面板的数值格有能驱动的入口，形状照 `structure_row` / `viewport_key`）；`src/session/session_rows.cpp`、`src/session/session_decls.cpp`（`edit_pose` 多一格可选 `phase = commit | preview`）；`src/session/app_session_edit.cpp` 与 `src/session/session_action_door_internal.h`（预览那一条的实现与它的门）。`app_session.h` 的类声明只追加了一处（末尾、一个连续 hunk：`preview_pose_component`）。
- 落笔那一条现在先 `clear_gesture_override()` 再进写回缝（`edit_pose` 的落笔分支）：与拖动松手同一个形状，写回缝读的是编辑数据。
- 回车与失焦怎么判：`properties_field` 的 `commit` 把回车交给控件自己，`blur` 把同一个离开事件交给控件（同一条槽）。这条路口不碰焦点：一扇不在前台的窗口会因为别的窗口抢走前台账而收到离开事件，判据不能靠那个。
