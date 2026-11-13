# 11a 报告：新层最后一次从旧层拿东西

分支 `stageii/11a-the-last-shared-pieces`，基线 `6a6c4663`。

| 提交 | 内容 |
| --- | --- |
| `347eeb60` | 旧宿主那一族删掉（AppSessionHost、HostSessionLender、检查点监听者），端口只留它问的那几样 |
| `f2886fdc` | 写回缝只剩一个值：`EditProductEvidence` 搬到存它的那一格身边 |
| `1ee3bfaa` | 新层共享的那些值从旧层搬出来（11 个头 + 它们的实现） |
| `94850852` | 两处注释点名的头仍在旧层，改成它今天在的地方 |
| `7fbe7979` | 最后三个头搬进新层；旧层那 16 个文件只做改名（外加 1 个头的别名） |

## 一、开工前重跑的清单

```sh
git grep -h '#include "session/\|#include "operators/\|#include "render/' -- src/session_next src/operators_next src/host_next src/gui src/cli | sed 's/.*#include //' | sort | uniq -c | sort -rn
```

```
      8 "session/scene_camera.h"
      8 "session/model_assets.h"
      7 "session/gizmo.h"
      5 "session/row_model.h"
      4 "session/phase_ledger.h"
      4 "session/bone_overlay.h"
      3 "session/app_state.h"
      3 "session/app_session.h"
      3 "operators/registry.h"
      2 "session/world_key.h"
      2 "session/project_file.h"
      2 "session/offscreen_session.h"
      2 "session/frame_cells.h"
      1 "session/world_start.h"
      1 "session/session_borrow.h"
      1 "session/screenshot_limits.h"
      1 "session/model_usage_cells.h"
      1 "session/edit_seam.h"
      1 "session/asset_cache.h"
      1 "operators/session_decls.h"
```

与票面那张表逐行相同，没有漂移。计数的口径差一点：这张表数的是**出现次数**（合计 60），票面说的
"33 个 include 点"是**文件数**（`git grep -l | wc -l` = 33）。

## 二、二十个头逐条的去处

| 旧头 | 引用 | 处置 | 去处 |
| --- | --- | --- | --- |
| `session/scene_camera.h` | 8 | 搬 | `src/operators_next/scene_camera.{h,cpp}`（求值/相机那一族，读数与装配都读它） |
| `session/model_assets.h` | 8 | 搬 | `src/session_next/model_assets.{h,cpp}`（三张表的拼法：位置、求值、物理） |
| `session/gizmo.h` | 7 | 搬 | `src/session_next/gizmo.{h,cpp}`（手柄几何、拾取与拖拽换算） |
| `session/row_model.h` | 5 | 搬 | `src/session_next/row_model.{h,cpp}`（行模型不是一条算子，是会话那一格值） |
| `session/phase_ledger.h` | 4 | 搬（票面写"杀"，见第五节） | `src/session_next/phase_ledger.{h,cpp}`：Phase、kPhaseCount、PhaseReading、PhaseTotals、phase_totals、phase_totals_reset、phase_totals_json、phase_name、PhaseTimer |
| `session/bone_overlay.h` | 4 | 搬 | `src/session_next/bone_overlay.{h,cpp}`（叠加层的事实、形状与那一句拒绝） |
| `session/app_state.h` | 3 | 搬（票面写"杀"，见第五节） | `src/session_next/app_state.h`：AppState 逐字不动；`AppStateStamp` 没搬（新层自 09a 起有自己的 StateStamp） |
| `session/world_key.h` | 2 | 搬 | `src/operators_next/world_key.{h,cpp}`（世界那一把键与它读的求值投影） |
| `session/project_file.h` | 2 | 搬 | `src/operators_next/project_file.{h,cpp}` + `project_file_json.cpp` + `project_file_internal.h`（"只有会话库能 include"那道闸门随旧库去掉，守卫宏改名 `MMDM_NEXT_PROJECT_FILE_INTERNAL_H`） |
| `session/frame_cells.h` | 2 | 搬 | `src/operators_next/frame_cells.{h,cpp}`（三份帧记事本的值；`TimelineFrameIdentity::text()` 的定义从 `session/timeline_digest.cpp` 搬进 `frame_cells.cpp`） |
| `session/world_start.h` | 1 | 搬 | `src/operators_next/world_start.h`；旧头变成一句别名（见第六节） |
| `session/screenshot_limits.h` | 1 | 搬 | `src/operators_next/screenshot_limits.h` |
| `session/model_usage_cells.h` | 1 | 搬（票面写"杀"，见第五节） | `src/operators_next/model_usage_cells.{h,cpp}`：ModelUsageRow、ModelUsageTotals、model_usage_rows、model_usage_totals、model_usage_rebuild_json、model_usage_rebuild_columns |
| `session/asset_cache.h` | 1 | 搬（票面写"杀"，见第五节） | `src/session_next/asset_cache.{h,cpp}`：ParsedAssetCache 与它四个方法 |
| `session/edit_seam.h` | 1 | 杀 | 唯一还活着的一格 `EditProductEvidence` 进 `operators_next/derived_store.h`（见第三节） |
| `session/app_session.h` | 3 | 杀 | 随 `AppSessionHost` 一族一起没了（见第三节） |
| `operators/registry.h` | 3 | 杀 | 新层自己的 `operators_next/registry.h` / `answer.h` / `door.h`（见第三节） |
| `session/offscreen_session.h` | 2 | 杀 | 设备由窗口持有（10e2）（见第三节） |
| `session/session_borrow.h` | 1 | 杀 | 宿主自己的 `PortErrands` + `host::SessionHost`（见第三节） |
| `operators/session_decls.h` | 1 | 杀 | 算子层的家族注册 + `history_family.h` 的检查点名（见第三节） |

搬过去的类型**接口逐字不改**，只换了文件夹与命名空间：一次搬一族（相机、手柄与叠加层、行模型与资产、
内存与状态、工程文件、帧与世界的那几个小头、相位账）。搬过去的文件是"内容搬过去、旧文件留着"——
旧文件在 11c 删。

## 三、杀掉的：它原来给谁用、现在谁接替了它

1. **`session/app_session.h`**：原来给 `host_next::AppSessionHost`（老宿主、它的借条源与检查点监听者）
   与 `control_port_internal.h` 的三处 include 用。接替它的是 `host::SessionHost`（10b3 起两台前端各自
   一份）与三份值。本票把 `app_session_host.{h,cpp}`、`host_session_lender.{h,cpp}` 整个删掉——10c2 之后
   它们不进任何产品入口，一个调用者都没有。
2. **`operators/registry.h`**：原来给同一个老宿主（声明、借条、口）与端口那两个 .cpp 用。接替它的是
   `operators_next/registry.h`、`answer.h`、`operator.h`、`door.h`。端口那一处唯一的旧符号是
   `mmdm::exit_code_refused()`，改成 `operators::kRefused`——同一个数 2。
3. **`session/offscreen_session.h`**：原来给老宿主的 `offscreen()` 与 `let_go_of_the_offscreen_session()`
   用。接替它的是窗口自己：10e2 之后设备、目标与渲染核心由 `MainWindow` 持有、关窗时点名还回去。
   老宿主那两个入口随它一起没了；`session::the_offscreen_session()` 今天零调用者。
4. **`session/session_borrow.h`**：原来给 `control_port_internal.h`（也就是老宿主那一族）用。
   接替它的是每台宿主自己实现的 `PortErrands`（`src/gui/window_gesture.cpp`、`src/cli/session_gesture.cpp`）
   与 `host::SessionHost` 借出去的调用现场。
5. **`operators/session_decls.h`**：原来给 `app_session_host.cpp` 的检查点用（`kPushCheckpointOperatorName`
   与那张声明表）。接替它的是算子层的家族注册与 `operators_next/history_family.h` 的
   `kCheckpointOperatorName`；"最外层作用域收尾时推一次检查点"这件事今天由 `operators_next/door.cpp` 说。
6. **`session/edit_seam.h`**：原来给旧会话的写回缝用——一次写的请求（`EditRequest`、`MorphEditRequest`、
   `CameraKeyRequest`、`IkTakeoverRequest`）、载体对账（`CarrierVerdict` 与两条文本）、结果（`EditOutcome`）。
   接替它们的是新层写者各自从算子参数拼出来那一条（`edit_writes`、`key_writes`、`camera_family`、
   `ik_writes`）与算子层的 `Answer`。新层唯一还用它的一格是 `EditProductEvidence`（evidence 读数那一份
   值），它搬进 `operators_next/derived_store.h`，就在存它的那一格 `ProductEvidenceSlot` 身边。

## 四、判据

### 1 新层对旧层零 include（**空**）

```sh
git grep -l '#include "session/\|#include "operators/\|#include "render/' -- src/session_next src/operators_next src/host_next src/gui src/cli
```

```
（没有输出；退出码 1 就是 git 那句"没有命中"）
```

开工前 60 处 / 33 个文件 → 现在 0 处 / 0 个文件。

### 2 行为不变

| 判据 | 读数 |
| --- | --- |
| 器械 | `instrument done steps=483 failures=0` |
| fast | ``20261113T195203Z-fast-j8`，`@7fbe7979`，dirty=yes（唯一未提交的是本报告），stale=no，exe-sha256 `e1939c52…`` |
| full | ``20261113T195955Z-full-j8`，`@7fbe7979`，dirty=yes（同上），stale=no，exe-sha256 `e1939c52…`` |
| self-test | ``20261113T200225Z-self-test-j8`，`@7fbe7979`，dirty=yes（同上），stale=no，exe-sha256 `e1939c52…`` |
| `--api-json` 命令 | 72 条，与改前逐字节相同（sha256 `c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6`，65724 字节） |
| `--api-json` 界面 | 111 条，与改前逐字节相同（sha256 `a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92`，83290 字节） |

"改前"那一份是同一棵树在 `6a6c4663` 上用 `mise run build` 打出来的两个 exe 自己答的
（`build/baseline-11a/`）；"改后"是这一版的两个 exe 拿同一份输入答的。同一份可执行文件、同一份输入，
字节不变。

### 3 构建与卫生

- `mise run build` exit 0；改动过的 TU 零 warning（既有的 `core/persistent_key_map.h:91` 那条照旧）。
- `mise run lint` exit 0。
- `mise run portable-build` exit 0。
- 没有 `cp` / `git mv` 把旧文件搬回来：搬过去的每一份都是"内容搬过去"，旧文件还在原地等 11c。
- 搬过去的最长文件 863 行（`project_file_json.cpp`）；新层最长 925 行（`gizmo_gesture.cpp`，不是本票的文件），全在 1500 以内。

## 五、与票面不同的四处，连同为什么

### 1 搬过去的类型住 `mmdm::values`，不是 `mmdm::session`

票面说"只换文件夹与命名空间"，但没说过新命名空间叫什么。叫 `mmdm::session` 是**编译不过**的：
旧层的同名类型还在，而旧层反过来 include 新层的头（`session/app_session.h` →
`operators_next/derived_store.h`、`session/gizmo_session.h` → `session_next/*`），于是一个旧层的 TU 里
同一个类型有两份定义：

```
..\src\session/gizmo.h(13,12): error: redefinition of 'GizmoHandle'
..\src\session/gizmo.h(25,12): error: redefinition of 'GizmoSpace'
```

于是搬过去的类型住 `mmdm::values`：**接口逐字不改**（字段、函数签名、注释都照抄），只换命名空间。
`values` 这个名字在 11c 之后仍然说得通（它们本来就是值）；要不要改名是另一件事，不是欠账。

### 2 最后三个头也搬了，代价是旧层 17 个文件只做改名

`gizmo.h` / `bone_overlay.h` / `world_start.h` 的类型是新层自己那些值的成员，而旧层今天还在写这些成员；
它们的名字一换，旧层每一处**带着这些类型的声明**都要跟着指到新家。这是"让新层干净"的一次性税，
不是投资——旧层的实现一行没改。逐条在第六节。

### 3 四个"该杀"的其实还活着，只能搬

| 票面说杀 | 实测 | 处置 |
| --- | --- | --- |
| `phase_ledger` | 4 处读者全活（`derived_store.cpp`、`row_model.cpp`、`state_family.cpp` 两处、`viewport_scene.cpp`），而且 `phases` 这条 Internal 算子在 `--api-json` 里逐字出现——删了就不可能"逐字节相同" | 搬 `session_next/phase_ledger.{h,cpp}`；同头里零读者的四处（`kPhasesOperatorName`、`content_digests_computed`、`note_a_content_digest_was_computed`、`phase_epoch`）没搬 |
| `app_state` | `state` 读数与派生存储的快照以它作答案形状（`derived_store.h` 的 `StateSnapshot`、`reading_text.h` 的 `StateReading`） | 搬 `session_next/app_state.h`；`AppStateStamp` 零读者没搬 |
| `asset_cache` | `ParsedAssetCache` 是派生存储的资产缓存（`DerivedStore::assets`，`asset_for` / `the_asset_parsed_for` 都有读者） | 搬 `session_next/asset_cache.{h,cpp}`（类与四个方法）；同头里的四张账（`asset_bytes_of`、`asset_bytes`、`model_bytes`、`asset_slot_rows`、`model_asset_rows`）零读者，没搬 |
| `model_usage_cells` | `model_usage` 读数读它（rows / totals / 两格 rebuild） | 搬 `operators_next/model_usage_cells.{h,cpp}`；`model_usage_json` 与 `model_usage_columns` 零读者，没搬 |

### 4 `app_state` 的四格没删

票 11 的清单里有一句"AppState 搬进新层时一起删掉那四格（会话代号、存盘点、工程路径、渲染设备）"。这一票
没做：那四格今天都进 `state` 那条读数的答案，删了就是行为变化，而这一票的判据是"行为不变"。

## 六、旧层的改动：17 个文件，逐条

这些类型一换家，旧层每一处**带着它们的声明**都得指到新家：成员、参数、返回类型、调用点的限定名。
旧层的实现一行没改——每个旧 .cpp 定义的那几个函数都还在原处，只是参数的型跟着名字走。

| 旧文件 | 改了哪几个名字 |
| --- | --- |
| `src/session/gizmo_session.h` | GizmoHandle、GizmoSpace、GizmoConstraint、SelectMode、GizmoTransform、GizmoDragOutcome、GizmoKeySpace、GizmoHandleMode、GizmoHitRequest、GizmoHandleGeometry、GizmoHandleHit、GizmoHandleDrawing、GizmoHandleFamilyReading |
| `src/session/gizmo_session.cpp` | GizmoTransform、SelectMode、GizmoHandleMode、GizmoHandleDrawing、GizmoHandleFamilyReading、gizmo_handle_name、gizmo_space_name、gizmo_constraint_name |
| `src/session/gizmo_session_ops.cpp` | GizmoDragRequest、GizmoDragOutcome、GizmoTransform、GizmoKeySpace、GizmoSpace、GizmoHandle、GizmoHandleMode、GizmoHandleGeometry、GizmoHandleHit、GizmoHitRequest、GizmoHitCandidate、SelectMode、gizmo_drag、gizmo_key_space、gizmo_handle_geometry、gizmo_handle_mode_name、gizmo_handle_name、gizmo_handle_is_rotate、gizmo_hit_handle、gizmo_transform_sha256、gizmo_key_axis、gizmo_world_axis、gizmo_rotation_axis、gizmo_constraint_name |
| `src/session/gizmo_session_camera.cpp` | GizmoTransform、GizmoDragRequest、GizmoDragOutcome、gizmo_transform_sha256、gizmo_handle_name、gizmo_constraint_name |
| `src/session/gizmo_session_controllers.cpp` | GizmoTransform、GizmoDragRequest、GizmoDragOutcome、GizmoKeySpace、GizmoSpace、BoneOverlayFacts、gizmo_key_space、gizmo_transform_sha256、gizmo_handle_name、gizmo_handle_is_rotate、gizmo_constraint_name |
| `src/session/app_session.h` | SelectMode、GizmoHandleDrawing |
| `src/session/edit_seam.h` | GizmoTransform |
| `src/session/reading_json.cpp` | GizmoHandleDrawing、GizmoHandleFamilyReading、GizmoHandleGeometry、GizmoHitCandidate、gizmo_handle_mode_name |
| `src/session/the_answer.cpp` | 只换 include 那一行 |
| `src/operators/gizmo_actions.cpp` | GizmoTransform、gizmo_transform_sha256 |
| `src/operators/reading_operators.cpp` | GizmoHandleDrawing |
| `src/operators/session_actions.cpp` | SelectMode、select_mode_name |
| `src/operators/session_rows.cpp` | SelectMode、parse_select_mode、select_mode_list |
| `src/operators/the_readings.cpp` | kOuterRadiusLogicalPixels，与一处 bone overlay 的事实类型 |
| `src/operators/edit_actions.cpp` | 只换 include 那一行 |
| `src/render/frame_image.cpp` | 只换 include 那一行 |
| `src/session/world_start.h` | 整个 enum 换成 `using WorldStartPoint = values::WorldStartPoint;`——一个类型搬家那天，旧名字能做的只有这一件事（旧会话状态那个头借 `CurrentModel` 是同一个做法） |

**"只改名"怎么验**：把每个旧文件的现值里所有 `values::` 去掉、把两处 include 路径改回旧拼法，再和
`git show 6a6c4663:<同一个文件>` 比字节——16 个文件逐个相同（`world_start.h` 是上面那句别名，单独算）：

```
files checked: 16 pure renames: 16 not: 0
```

`git diff --stat 6a6c4663 -- src/session src/operators src/render`：

```
 src/operators/edit_actions.cpp            |  2 +-
 src/operators/gizmo_actions.cpp           | 16 ++---
 src/operators/reading_operators.cpp       |  4 +-
 src/operators/session_actions.cpp         | 19 +++---
 src/operators/session_rows.cpp            | 12 ++--
 src/operators/the_readings.cpp            |  6 +-
 src/render/frame_image.cpp                |  2 +-
 src/session/app_session.h                 | 10 ++--
 src/session/edit_seam.h                   |  4 +-
 src/session/gizmo_session.cpp             | 26 ++++----
 src/session/gizmo_session.h               | 59 +++++++++---------
 src/session/gizmo_session_camera.cpp      | 18 +++---
 src/session/gizmo_session_controllers.cpp | 24 ++++----
 src/session/gizmo_session_ops.cpp         | 99 ++++++++++++++++---------------
 src/session/reading_json.cpp              | 14 ++---
 src/session/the_answer.cpp                |  2 +-
 src/session/world_start.h                 |  9 +--
 17 files changed, 165 insertions(+), 161 deletions(-)
```

## 七、撞到的别人的文件

- `src/gui/window.cpp`、`src/gui/window.h`：除了 include 行，还有 5 处类型改名（`session::RowKind` /
  `session::RowModel` / `session::Row` → `values::…`）。不跟不行：行模型这一族搬了家，这两个文件是它的
  读者。其余一行没动。
- `src/gui/operator_table.cpp`、`i18n/catalog.tsv`、`README.md`：没碰。
- `tests/probes/` 里 5 个探针有同样的机械改名（`session::RowIdentity`、`session::GizmoHandleMode` 等
  → `values::`）：器械读的就是这些类型。

## 八、末次读数

| 判据 | 读数 |
| --- | --- |
| 新层对旧层零 include | **0 处 / 0 个文件**（开工前 60 处 / 33 个文件） |
| 器械 | `instrument done steps=483 failures=0` |
| fast | 134 / 134（`20261113T195203Z-fast-j8`） |
| full | 196 / 196（`20261113T195955Z-full-j8`） |
| self-test | 383 / 383（`20261113T200225Z-self-test-j8`） |
| `--api-json` | 72 / 111，两份都与改前逐字节相同 |
| `mise run build` | exit 0，改动 TU 零 warning |
| `mise run lint` | exit 0 |
| 旧层 | 17 个文件、只改名（16 个逐字节可逆 + 1 个别名） |
