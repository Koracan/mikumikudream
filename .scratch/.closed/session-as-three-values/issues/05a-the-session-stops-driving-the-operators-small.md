# 05a: 会话不再驱动算子（小的一半）

**What to build:** 会话里那几处「按名调用算子」搬到宿主：内容摘要两处、读数一处。**按今天的实测**（不是旧票里的 12）：会话层一共 13 处算子口使用（11 处按名调用 + 2 处读作用域），其中视图记账两处已被早前的改动删掉；这一票搬完是 **13 → 9**：搬掉 4 处（两处零调用者的摘要路径、两格零读者的作用域格），剩下 9 处 = 编辑那条缝 7 + `set_controller_value` 1（都归 05b）+ `digest` 那一条读数 1（归票 13）。原写"13 → 8"是把 `digest` 那处也算进了本票，链接器证明它搬不动：`digest` 这一行的**实现住在会话库里**，它只能经口够到实现层里的 `content_digest`，反向链会成环。旧的「12 → 5」是上一轮票面的数，已作废——**按形状走，不按旧数字凑**。

**Blocked by:** 04

**Status:** done

- [x] 读数：`grep` 会话层里算子口使用的次数（13 → 9）与文件清单；每一处搬到哪个宿主、为什么是它；`digest` 那一处写明为什么本票做不到（分层由链接器判，见 Comments）
- [x] 两处没有读者的作用域格（`AppCarriedEvidence::door_scope`、`AppWriteBack::door_scope`）：只有定义与赋值、没有读者 → **删掉，不搬**（搬一格死格等于给它续命）
- [x] 三条宿主路（界面动作 / 控制口分发 / 命令行）各自行为不变：引用票 04 的对照表，逐条说明
- [x] 三样绿；`--api-json` 两跑逐字节不变
- [x] 件数：这一票是重构，**净增减必须 ≤ 0**；红在「它判的形状没了」的判据按规矩删，并在报告里列一行「它判什么、今天由什么保证」
- [x] 不许新增转发函数、不许新增一格状态、不许把「搬走」做成「加一层薄壳还留在会话上」

## Comments

拆票理由：会话里 12 处按名调用里，7 处是「读一个读数、记一次账」，5 处是编辑那条大缝（`edit_seam` 443 行）。前者一票能做完且低风险，后者要重排三个宿主的编辑路径，单独立 05b。

## Comments

`digest` 那一处为什么搬不动：`mmdm_operator_implementations` 链会话，会话链声明那一摊（只链内核）。所以会话够得到口，够不到任何一条实现。`digest` 这一行的实现（会话里那一份读数）要算摘要，就只能经口去够 `content_digest` 的实现——这是分层事实，不是疏忽。让它不经口只有两条路：把 `digest` 这条读数本身搬进实现层（票 13 的形状），或在会话上留一个"算好了交回来"的薄壳（禁止）。所以它归票 13。

这也是哲学「编译器和解释器是最可靠的伙伴」的一条实证：分层不靠纪律，链接器会替你说不。

## 量到了什么

改动前 `grep -rn 'OperatorDoor::instance()' src/session` 共 13 处（11 处 `.call` + 2 处 `the_scope_of_this_call`），改动后 9 处（全是 `.call`）。逐处：

| 处 | 改动前的位置 | 谁是发起者 | 去向 |
| --- | --- | --- | --- |
| 内容摘要一 | `src/session/digest_sources.cpp:208` `named_frame_digest`（免费函数） | 没有。整棵树零调用者；`TimelineSession::named_frame_digest()` 是另一个函数，仍在、仍在直接算，不经口 | 删函数与声明（连带只为这两条存在的 `verdict_of`） |
| 内容摘要二 | `src/session/digest_sources.cpp:240` `named_edit_data_digest` | 没有。唯一调用者是 `run_gizmo_session`，它在整棵树零调用者（`grep run_gizmo_session` 只剩声明与定义） | 删函数与声明；那条无人发起的探针改成直接读会话自己的编辑数据身份 `TimelineSession::edit_digest_now()`——它正是 `content_digest(scope=edit_data)` 的来源，同一处事实，不是第二个来源 |
| 视图记账两处 | `src/session/app_session_view.cpp` 的两处口状态记账（`note_the_one_of_this_call_is_taken` / `the_one_of_this_call_is_taken`） | —— | 改动前就已经不在：ef66c709 把"手里那一张"收成一格、那两处记账随之删掉。票面把它算进 12 是旧数 |
| 作用域一 | `src/session/app_session.cpp:784` `carried_.door_scope` | 没有读者：`door_scope` 全树只有两个定义与两处赋值 | 删 `AppCarriedEvidence::door_scope` 与这一处赋值 |
| 作用域二 | `src/session/app_session_edit.cpp:1126` `write_back_.door_scope` | 同上 | 删 `AppWriteBack::door_scope` 与这一处赋值 |
| 读数一 | `src/session/app_session_readings.cpp:277` `digest_command` | 宿主：界面脚本探针、控制口、命令行都只按名调 `digest` 这一行一次 | 本票做不到，归票 13（见 Comments 与「做不到的」） |

四条搬掉的都没有宿主可搬：它们的发起者是"没有"。给死代码造宿主就是给死代码续命。

## 剩下 9 处（05b 与票 13 的派单依据）

`grep -rn 'OperatorDoor::instance()' src/session`：

| 文件 : 行 | 算子 | 谁发起 | 归 |
| --- | --- | --- | --- |
| `src/session/edit_seam.cpp:207` `apply_edit_request` | `motion_set_key` / `motion_delete_key` | 编辑动作：界面拖拽的 Return 与面板落笔、脚本 `edit_pose` / `keypose` 那几行、撤销重放 | 05b |
| `src/session/edit_seam.cpp:247` `apply_restore_request` | `motion_restore_record` | 撤销 / 重做 | 05b |
| `src/session/edit_seam.cpp:286` `apply_morph_edit_request` | `motion_set_morph_key` | 形态那一条编辑（界面与脚本同一条行） | 05b |
| `src/session/edit_seam.cpp:311` `apply_camera_delete_request` | `motion_delete_camera_key` | 删镜头键（界面与脚本） | 05b |
| `src/session/edit_seam.cpp:350` `apply_morph_restore_request` | `motion_restore_morph_record` | 撤销 / 重做 | 05b |
| `src/session/edit_seam.cpp:379` `apply_camera_key_request` | `motion_set_camera_key` | 镜头键那一步（界面 Return 与脚本同一行） | 05b |
| `src/session/edit_seam.cpp:404` `apply_takeover_request` | `ik_takeover` | IK 接管那一步（界面手势与脚本） | 05b |
| `src/session/gizmo_session_controllers.cpp:311` | `set_controller_value` | 界面拾取会话：选中一个控制器按 Return 落一笔键（与脚本 `set_controller_value` 同一行） | 05b |
| `src/session/app_session_readings.cpp:277` | `content_digest` | 宿主对 `digest` 那一条读数的一次调用 | 13 |

## 三条宿主路（引票 04）

票 04 量到的结构：控制口与命令行是同一份代码（同一个 `ScriptInterpreter`、同一个 `mmdm` 模块，逐字相同是结构保证）；界面动作 = `app_actions()` 那一张表的一行 + 窗口把自己的门交给 `OperatorDoor`。所以"三条路行为不变"在这一票里是两句：

- 搬掉的四处不在任何一条路上：两处摘要路径三条路都不经过（一个零调用者，一个只在零调用者的探针里）；两格作用域是三条路每一次会话动作 / 编辑都会写到的账，但写的是一个没有读者的号——三条路上少的是那一格字节，不是一次调用、也不是一句答案。会话动作与编辑的落地（`finish` / `fill_edit`）一字未动。
- `digest` 那一条一个字都没动：三条路各自那一次 `digest` 调用、它的答案（`data_json`、按类型的 `AppDigest`、`record`）与拒绝句逐字不变。看着它的三条判据在快档里原样绿：`test_104`（编辑摘要点名一次）、`test_127`（拒绝那一句）、`test_341`（同一版本点名不再算）。

## 判据

0 增 0 删。没有一条判据红在"形状没了"上，因为四处都没有判据看着它们：`grep -rn 'door_scope\|named_frame_digest\|named_edit_data_digest' tests` 零命中。

票面要的那一行（删掉的判据它判什么、今天由什么保证）：这一票没有删判据可列。就那两格而言，它今天由"没有任何读者"保证——不需要保证；它判过的东西从来没人判。

## 三样绿（原文）

    [OK] build                                                    （mise run build，rc=0）
    [RUN] tier=fast jobs=6 elapsed=206.1s cases=1493 pass=1493 fail=0 error=0 skip=0 unknown=0
    [RUN] tier=self-test jobs=8 elapsed=116.2s cases=402 pass=402 fail=0 error=0 skip=0 unknown=0

`--api-json` 两跑逐字节相同（两次都是同一份 exe、相隔一次进程）：

    mmdm.exe     --api-json  67763 B  71 条  sha256 a9aa73ede40bf69ff866217a65805c0f60bf628ab30a5b4c92527df29e86952a（两跑相同）
    mmdm_gui.exe --api-json  92021 B 111 条  sha256 9fc5e235a3e43fd3e14f4feebd3d3d642e9454d95dc0c58e6e1d01cb54992cd1（两跑相同）

这一票没有动任何声明、参数、可见性或写面，所以那两张表与票 02/03 记下的字节数（67763 B / 71 条，92021 B / 111 条）和 `a9aa73ed…` 那一枚都对得上。

## 做不到的

`digest` 那一处（归票 13）。我按计划先试过"直调那一条实现"：编译过，链接红。

    mmdm_session.lib(app_session_readings.cpp.obj) : error LNK2019: 无法解析的外部符号
      "struct mmdm::OperatorResult ... mmdm::session::run_content_digest_invoke(...)"
      ，函数 "AppSession::digest_command" 中引用了该符号
    same_frame_beat_test.exe : fatal error LNK1120: 1 个无法解析的外部命令
    frame_keys_follow_the_view_test.exe : 同上

凡是只链会话的器械立刻红——这就是分层本身在说话（`mmdm_operator_implementations PUBLIC` 链 `mmdm_session`，`mmdm_session` 只链声明那一摊）。这条红同时替我否掉了两条歪路：把 `content_digest` 的实现搬回会话库（同层直调，链接上可行，但那是把票 03 的成果往回搬一格），或在会话上留"算好了交回来"的入口（薄壳）。

## 最可能被推翻的一个决定

两处零调用者的摘要路径，我删了函数、把那条无人发起的探针改成直接读 `edit_digest_now()`，但没有删那条探针（`run_gizmo_session` / `gizmo_run_json` / `gizmo_run_summary` 与 `GizmoRun`，约 570 行，整棵树零调用者）。留它的理由：这一票收的是"会话里那几处调用"，删一整条无人调用的探针是另一个判断（它可能是还没接上的器械）；但反过来说，"留着一份零调用者的代码、还替它把读法改对"本身就是一处可疑。要推翻它就把那条探针整条删掉，或把它接回宿主——两条都不是这一票的活。
