# 05b: 会话不再驱动算子（编辑那条大缝）

**What to build:** 只做第一半：把编辑那条缝里**已经没有调用者的三处**删掉（`edit_seam.cpp` 的 `apply_restore_request`、`gizmo_session_ops.cpp` 里 `run_edit_op` 那条（`parse_gizmo_op` 零调用者）、`timeline_edit.cpp` 的 `write_the_asked_edit`），会话里按名调用 9 → 8。

**不做的那一半**：剩下 6 个活的缝函数、13 个活调用点、以及它们背后的动作体（`AppSession` 六个、`GizmoSession` 写入那一半、声明表两张），**并入票 14**——因为那正是"动作搬到宿主"。在这里重复一遍等于做两次。

**Blocked by:** 05a

**Status:** done

- [x] 读数：会话里按名调用 9 → 8；三处死路的调用者清单（各自零调用者）；`edit_seam` 的每一段去了哪一处（界面动作 / 控制口分发 / 命令行），逐段说明（见「剩下 6 段」）
- [x] 落地仍是唯一一处：新的编辑数据交给会话的那一下，与撤销史的检查点那一处的关系写清（见「落地与检查点」）
- [x] 三样绿；`--api-json` 两跑逐字节不变；`mise run readings -- compare` 与基线对照（见「三样绿」）
- [x] 件数：净增减 ≤ 0（-270 行、0 增）；没有判据被删，所以那张表只有一行理由（见「判据」）
- [x] 不许把 `edit_seam` 原样搬成一个「谁的宿主都调它」的新共享层——这一票一段都没搬，缝原地不动，只删了没有发起者的三处

## Comments

这是这一轮最危险的一刀：三个宿主今天各自有「用户动作 → 算子调用」的一半，票 04 的对照表说明控制口与命令行是同一份代码、界面那一侧五个动作已经落在同一处，所以这一刀主要是在界面那一侧做，但要逐段核。

## Comments

原票面写「`edit_seam` 443 行搬到宿主」，实测是错的：那 443 行里 6 个活的缝函数被 13 个活调用点调用，而**这些调用点全在会话库里**（`AppSession` 六个动作体、`GizmoSession` 写入那一半、`TimelineSession::collapse_controllers`）。缝一搬上去，调用它的会话函数就链不动（与票 05a 的 `digest` 同一个墙）。要让 door 调用离开会话，得先让「谁发起」那段代码离开会话——那是约 2500 行、18 个文件，也就是票 14 的形状。

所以这一票只做能立刻做完的那一半：删三处死路。其余并入票 14。

## 量到了什么

    grep -rn 'OperatorDoor::instance()' src/session | wc -l                       9 -> 8
    grep -rn 'apply_*_request(' src/session | grep -v edit_seam.cpp | wc -l      15 -> 12（调用点）

| 处（改动前） | 算子 | 谁是发起者 | 处置 |
| --- | --- | --- | --- |
| `edit_seam.cpp:219 apply_restore_request` | `motion_restore_record` | 没有。全树零调用者：撤销 / 重做读的是撤销栈里的记录（`TimelineSession::undo/redo`），不走这条；另一支 `apply_bone_key_restore` 由 `motion_restore_record` 的实现自己调 | 删函数与声明；这就是 9 -> 8 的那一处 |
| `timeline_edit.cpp:410 TimelineSession::write_the_asked_edit` | `motion_set_key` | 没有。零调用者；它读的 `TimelineRequest::edit_key` 全树没有写者 | 删函数、声明、`TimelineEditKey` 与该格；连带 `edit_records_written` 那一格（唯一读者是它自己，永远是 0） |
| `gizmo_session_ops.cpp:1074 GizmoSession::run_edit_op` | `motion_set_key` / `motion_delete_key` | 没有。`SetKey` / `DeleteKey` 两种 op 只在 `parse_gizmo_op` 里造，而它零调用者（上一票把 `run_gizmo_session` 删了） | 删函数、它的派发那一臂、`GizmoOp` 的那两个 kind、语法解析的两臂、语法说明里那两句，以及只为这两臂存在的 `parse_vec3_text` / `parse_quat_text` |

三处都没有判据看着（`grep -rn 'write_the_asked_edit\|edit_records_written\|apply_restore_request\|gizmo_op\|setkey\|delkey' tests` 零命中）。

## 剩下 6 段：谁发起、该去哪一处、今天卡在哪

先记一条判准的结论：「界面动作 / 控制口分发 / 命令行」这三个名字在这一条缝上分成两类入口，不是三类。界面那几条（Return、属性面板、菜单删键）与控制口、命令行**进的是同一个算子名**（`keypose` / `edit_pose` / `delete_key` / `edit_camera` / `collapse`），也就是同一行声明、同一份实现。所以这些段的去处不是某一个宿主，而是「那一行自己的实现」那一层；三个宿主只按同一个名字进来。这一层今天住在会话库里（`session_rows.cpp` 的跳板 + `AppSession` 的动作体），于是段也跟着住在那里——这正是票 14 要搬的那一批。

| 段 | 算子 | 谁发起 | 该去哪 | 今天卡在哪（调用点） |
| --- | --- | --- | --- | --- |
| `edit_seam.cpp:207 apply_edit_request` | `motion_set_key` / `motion_delete_key` | 界面 Return（菜单行 `mmdm_action_keypose` 与键盘 Return 是同一行）、属性面板那一笔（`edit_pose`）、删键（`delete_key`）、脚本的同一批行、`collapse` 折链 | 上面那几行的实现（keypose / edit_pose / delete_key / collapse）在宿主那一层 | `app_session_keys.cpp:253`（delete_key）、`gizmo_session_keypose.cpp:222`（keypose，每根骨一条）、`gizmo_session_panel.cpp:101`（edit_pose）、`timeline_collapse.cpp:614`（collapse） |
| `edit_seam.cpp:246 apply_morph_edit_request` | `motion_set_morph_key` | 形态滑杆落笔（`edit_morph`）、Return 带着候选形态权重（keypose 同一笔） | 同上两行的实现 | `app_session_edit.cpp:761`、`gizmo_session_keypose.cpp:239` |
| `edit_seam.cpp:271 apply_camera_delete_request` | `motion_delete_camera_key` | 删键落在镜头行（`delete_key`） | `delete_key` 那一行的实现 | `app_session_keys.cpp:244` |
| `edit_seam.cpp:310 apply_morph_restore_request` | `motion_restore_morph_record` | 删键落在形态行（`delete_key`） | `delete_key` 那一行的实现 | `app_session_keys.cpp:242` |
| `edit_seam.cpp:339 apply_camera_key_request` | `motion_set_camera_key` | 界面 Return 落在场景相机、属性面板的镜头格（`edit_camera`）、脚本 `camera_set_key` | 上面那两行的实现 | `app_session_camera_edit.cpp:102`、`app_session_edit.cpp:919`、`gizmo_session_keypose.cpp:296` |
| `edit_seam.cpp:364 apply_takeover_request` | `ik_takeover` | Return 落在一条 IK 链上（keypose 同一笔里的第二半） | keypose 那一行的实现 | `gizmo_session.cpp:769` 的 `run_takeover_for` |
| `gizmo_session_controllers.cpp:311` | `set_controller_value` | Return 落在控制器上（`key_the_controller`，界面与脚本同一个名字） | keypose / set_controller_value 那一行的实现 | 它在 `GizmoSession` 里就地建参数、调口、收尾 |

撤销 / 重做不在上面：它们今天就是算子（`session_rows.cpp` 的 `run_undo` / `run_redo` → `AppSession::undo/redo` → `TimelineSession::undo/redo`），调的是撤销栈，不是这条写回缝；这一票没有把它们从算子表里摘掉，票 14 也不该摘。

## 为什么整段搬不动：链接器说的那一句

`mmdm_operator_implementations` PUBLIC 链 `mmdm_session`，而 `mmdm_session` 只链声明那一摊 `mmdm_operators`。所以「把 edit_seam 搬进实现层、调用方留在会话库」不是风格问题，是 LNK2019——与票 05a 的 `digest` 同一条。要搬段，先搬发起段的那段代码：六个动作体（约 470 行）、GizmoSession 的写半（约 535 行）、`TimelineSession::collapse_controllers` 里那一处、以及声明表两张（1978 行，因为上面那些动作体正是这张表指着的实现；它们不上去，实现层反过来链会话库就成环）。合计约 2500 行、18 个文件。

## 落地与检查点（票面第 2 条）

- 落地唯一一处：`Session::take_the_edit(EditData, EditDelta)`（声明在 `operators/interaction_context.h`）→ `AppSession::take_the_edit`（`app_session.cpp:746`）→ `TimelineSession::take_the_edit`（`timeline_digest.cpp:581`，`edit_ = std::move(edit)` 是新值唯一的落点）。写回缝的每一次调用都把新值交给它，没有第二条路。
- 检查点唯一一处：口的 `run_the_call`（`registry.cpp:633` 起）在声明了 `writes` 的每一次调用两头调 `begin_an_edit_gesture` / `end_an_edit_gesture`；`AppSession` 只在最外层开合撤销栈的手势（`edit_gestures_ == 1` 且没有别人开着时），所以缝里那一次内层调用（keypose 里的 `motion_set_key` 等）并进外层同一个手势——一次回车一条撤销。
- 两者的关系：`TimelineSession::take_the_edit` 只在「此刻有一层手势开着」时把 delta 记进撤销史。于是「这一下算不算一次编辑」由口那一处说，「新值是什么」由落地那一处接。缝搬到哪一层都不改这句话：只要发起的那一次调用仍是声明了 `writes` 的那个算子，落地一处、检查点一处。

## 判据

0 增 0 删。三处删除都没有判据看着（见上的 grep 零命中），所以票面要的那一行只有一句：这一票没有删判据，也没有一条判据红在「它判的形状没了」上。

## 三样绿（原文，收尾那次 rebase 之后、工作树干净时）

    [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v5b\build\mmdm.exe            （mise run build）
    [RUN] tier=fast jobs=6 elapsed=309.6s
    counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green
    [RUN] tier=self-test jobs=8 elapsed=202.2s
    counts: cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green

件数：快档 1489（主干 1489，净 0），自检 402（主干 402，净 0）。源码净 -270 行、0 增（两个提交合计）。

`mise run readings -- compare` 对基线（主检出 `20261110T132034Z-fast-j6`，7221f900，dirty=no）：

    counts: a[passed=1489 failed=0 errored=0 skipped=0 unknown=0] -> b[passed=1489 ...]   （逐项相同）
    value: different (1489 case(s) identical and folded; 0 case(s) only in a; 0 only in b)
    —— 不同的只有 transcript 里的 [BLOCK] pid 与 elapsed（跨工作树的 pid 必然不同）；把 pid / elapsed
       抹掉之后，[CASE] / [MODULE] / [SKIP] / counts 四类行逐字节相同（diff 0 行，1489 对 1489）
    outside: perf record count 1 -> 4、perf[0] floor 208.6 -> 272.0、perf[0] work 1251.8 -> 1632.2
    —— 三格在契约之外（PERF 只提示、不判）。这一票一行没进热路径（删的全是零调用者的函数），
       差的是同一台机器上这几次整档互相压着跑的读数（orchestrating.md 第 3 条说的那件事）

`--api-json`：`mmdm.exe --api-json` 两跑逐字节相同，67763 B / 71 条，sha256 `a9aa73ed…6952a`，与票 05a 记下的那一枚、与主检出基线逐字节相同（这一票没动任何声明、参数、可见性或写面）。界面那一份由 `test_124`（两个前端的算子表逐条比）与 `test_128` 看着，两条原样绿。

## 最可能被推翻的一个决定

`run_edit_op` 那一条我除了删函数，还把 `GizmoOp` 的 `SetKey` / `DeleteKey` 两个 kind、语法那两臂、语法说明里那两句，以及只为那两臂存在的 `parse_vec3_text` / `parse_quat_text` 一起删了。这是「连根拔」而不是「只摘那一条调用」：留着两个 kind 与两臂语法，等于留着一条没有实现的名字。反过来说，`parse_gizmo_op` 本身（以及 `gizmo_op_syntax_text`）仍在、仍然零调用者——它是上一票那条探针的遗物，删它是另一处的事（它现在少了两个名字，语法说明也跟着少了两个）。
