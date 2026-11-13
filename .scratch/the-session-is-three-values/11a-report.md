# 11a 报告：新层最后一次从旧层拿东西

分支 `stageii/11a-the-last-shared-pieces`，基线 `6a6c4663`。

| 提交 | 内容 |
| --- | --- |
| `347eeb60` | 旧宿主那一族删掉（AppSessionHost、HostSessionLender、检查点监听者），端口只留它问的那几样 |
| `f2886fdc` | 写回缝只剩一个值：`EditProductEvidence` 搬到存它的那一格身边 |
| `1ee3bfaa` | 新层共享的那些值从旧层搬出来（11 个头 + 它们的实现） |
| `94850852` | 两处注释点名的头仍在旧层，改成它今天在的地方 |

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
| `session/row_model.h` | 5 | 搬 | `src/session_next/row_model.{h,cpp}`（行模型不是一个算子，是会话那一格值） |
| `session/phase_ledger.h` | 4 | 搬（票面写"杀"，见第五节） | `src/session_next/phase_ledger.{h,cpp}`：Phase、kPhaseCount、PhaseReading、PhaseTotals、phase_totals、phase_totals_reset、phase_totals_json、phase_name、PhaseTimer |
| `session/app_state.h` | 3 | 搬（票面写"杀"，见第五节） | `src/session_next/app_state.h`：AppState 逐字不动；`AppStateStamp` 没搬（新层自 09a 起有自己的 StateStamp） |
| `session/world_key.h` | 2 | 搬 | `src/operators_next/world_key.{h,cpp}`（世界那一把键与它读的求值投影） |
| `session/project_file.h` | 2 | 搬 | `src/operators_next/project_file.{h,cpp}` + `project_file_json.cpp` + `project_file_internal.h`（它那句"只有会话库能 include"的 `MMDM_SESSION_LIBRARY` 闸门随旧库一起去掉，守卫宏改名 `MMDM_NEXT_PROJECT_FILE_INTERNAL_H`） |
| `session/frame_cells.h` | 2 | 搬 | `src/operators_next/frame_cells.{h,cpp}`（三份帧记事本的值；`TimelineFrameIdentity::text()` 的定义从 `session/timeline_digest.cpp` 搬进 `frame_cells.cpp`） |
| `session/screenshot_limits.h` | 1 | 搬 | `src/operators_next/screenshot_limits.h` |
| `session/model_usage_cells.h` | 1 | 搬（票面写"杀"，见第五节） | `src/operators_next/model_usage_cells.{h,cpp}`：ModelUsageRow、ModelUsageTotals、model_usage_rows、model_usage_totals、model_usage_rebuild_json、model_usage_rebuild_columns |
| `session/asset_cache.h` | 1 | 搬（票面写"杀"，见第五节） | `src/session_next/asset_cache.{h,cpp}`：ParsedAssetCache 与它四个方法 |
| `session/edit_seam.h` | 1 | 杀 | 唯一还活着的一格 `EditProductEvidence` 进 `operators_next/derived_store.h`（见第三节） |
| `session/app_session.h` | 3 | 杀 | 随 `AppSessionHost` 一族一起没了（见第三节） |
| `operators/registry.h` | 3 | 杀 | 新层自己的 `operators_next/registry.h` / `answer.h` / `door.h`（见第三节） |
| `session/offscreen_session.h` | 2 | 杀 | 设备由窗口持有（10e2）（见第三节） |
| `session/session_borrow.h` | 1 | 杀 | 宿主自己的 `PortErrands` + `host::SessionHost`（见第三节） |
| `operators/session_decls.h` | 1 | 杀 | 算子层的家族注册 + `history_family.h` 的检查点名（见第三节） |
| `session/gizmo.h` | 7 | **没搬**（见第五节） | 还在旧层；13 个 include 点里的 7 个指着它 |
| `session/bone_overlay.h` | 4 | **没搬**（见第五节） | 还在旧层；5 个 include 点指着它 |
| `session/world_start.h` | 1 | **没搬**（见第五节） | 还在旧层；1 个 include 点指着它 |

搬过去的类型**接口逐字不改**，只换了文件夹与命名空间：一次搬一族（相机、行模型与资产、内存与状态、
工程文件、帧与世界的那几个小头、相位账）。搬过去的文件是"内容搬过去、旧文件留着"——旧文件在 11b 删。

## 三、杀掉的：它原来给谁用、现在谁接替了它

1. **`session/app_session.h`**：原来给 `host_next::AppSessionHost`（老宿主、它的借条源与检查点监听者）
   与 `control_port_internal.h` 的三处 include 用。接替它的是 `host::SessionHost`（10b3 起两台前端各自
   一份）与三份值。本票把 `app_session_host.{h,cpp}`、`host_session_lender.{h,cpp}` 整个删掉——10c2 之后
   它们不进任何产品入口，一个调用者都没有。
2. **`operators/registry.h`**：原来给同一个老宿主（声明、借条、口）与端口那两个 .cpp 用。接替它的是
   `operators_next/registry.h`、`answer.h`、`operator.h`、`door.h`。端口那一处唯一的旧符号是
   `mmdm::exit_code_refused()`，改成 `operators::kRefused`——同一个数 2（10c2 把四个出口码搬进算子层时
   就是这么搬的）。
3. **`session/offscreen_session.h`**：原来给老宿主的 `offscreen()` 与 `let_go_of_the_offscreen_session()`
   用。接替它的是窗口自己：10e2 之后设备、目标与渲染核心由 `MainWindow` 持有、关窗时点名还回去。
   老宿主的两个入口随它一起没了；`session::the_offscreen_session()` 在仓库里今天零调用者。
4. **`session/session_borrow.h`**：原来给 `control_port_internal.h`（也就是老宿主那一族）用。
   接替它的是每台宿主自己实现的 `PortErrands`（`src/gui/window_gesture.cpp`、`src/cli/session_gesture.cpp`）
   与 `host::SessionHost` 借出去的调用现场；借条这个类型随旧层在 11b 消失。
5. **`operators/session_decls.h`**：原来给 `app_session_host.cpp` 的检查点用（`kPushCheckpointOperatorName`
   与那张声明表）。接替它的是算子层的家族注册与 `operators_next/history_family.h` 的
   `kCheckpointOperatorName`；"最外层作用域收尾时推一次检查点"这件事今天由 `operators_next/door.cpp` 说。
6. **`session/edit_seam.h`**：原来给旧会话的写回缝用——一次写的请求（`EditRequest`、`MorphEditRequest`、
   `CameraKeyRequest`、`IkTakeoverRequest`）、载体对账（`CarrierVerdict` 与两条文本）、结果（`EditOutcome`）。
   接替它们的是新层写者各自从算子参数拼出来那一条（`edit_writes`、`key_writes`、`camera_family`、
   `ik_writes`）与算子层的 `Answer`。新层唯一还用它的一格是 `EditProductEvidence`（evidence 读数那一份
   值），它搬进 `operators_next/derived_store.h`，就在存它的那一格 `ProductEvidenceSlot` 身边。

## 四、判据

### 1 新层对旧层零 include（这一条**不空**）

```sh
git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src/session_next src/operators_next src/host_next src/gui src/cli
```

```
src/operators_next/gizmo_gesture.cpp:13:#include "session/gizmo.h"
src/operators_next/gizmo_machine.h:7:#include "session/gizmo.h"
src/operators_next/gizmo_machine_detail.h:7:#include "session/gizmo.h"
src/operators_next/picture.cpp:18:#include "session/bone_overlay.h"
src/operators_next/reading_text.h:5:#include "session/gizmo.h"
src/operators_next/scene_camera.cpp:6:#include "session/bone_overlay.h"
src/operators_next/view_writes.cpp:15:#include "session/gizmo.h"
src/operators_next/viewport_scene.h:12:#include "session/bone_overlay.h"
src/operators_next/viewport_scene.h:14:#include "session/world_start.h"
src/session_next/gizmo_gesture.h:5:#include "session/gizmo.h"
src/session_next/selection.cpp:7:#include "session/bone_overlay.h"
src/session_next/selection.h:8:#include "session/bone_overlay.h"
src/session_next/view_write.h:3:#include "session/gizmo.h"
```

13 处 / 12 个文件（开工前 60 处 / 33 个文件）：`gizmo.h` 7、`bone_overlay.h` 5、`world_start.h` 1。
这三个头为什么搬不动，见第五节；这一步不是我漏了，是这一票在"旧层一个字不改"这条约束下到此为止。

### 2 行为不变

| 判据 | 读数 |
| --- | --- |
| 器械 | `instrument done steps=483 failures=0` |
| fast | `cases=134 passed=134 failed=0 errored=0 skipped=0`（`20261113T190723Z-fast-j8`，`@94850852`，dirty=no，stale=no，exe-sha256 `d336e841…`） |
| full | `cases=196 passed=196 failed=0 errored=0 skipped=0`（`20261113T190302Z-full-j8`，`@94850852`，dirty=no，stale=no） |
| self-test | `cases=383 passed=383 failed=0 errored=0 skipped=0`（`20261113T190528Z-self-test-j8`，`@94850852`） |
| `--api-json` 命令 | 72 条，与改前逐字节相同（sha256 `c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6`，65724 字节） |
| `--api-json` 界面 | 111 条，与改前逐字节相同（sha256 `a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92`，83290 字节） |

"改前"那一份是同一棵树在 `6a6c4663` 上用 `mise run build` 打出来的 `build/mmdm.exe` 与 `build/mmdm_gui.exe`
自己答的（`build/baseline-11a/`）。同一个 exe、同一份输入，两次的字节相同；两份 exe 的 72/111 条与改前
逐字节相同，就是"字节一致只在一份可执行文件之内"那句话要的那条承诺。

### 3 构建与卫生

- `mise run build` exit 0；改动过的 TU 零 warning（既有的 `core/persistent_key_map.h:91` 那条照旧）。
- `mise run lint` exit 0（新层里没有冠词名、没有 CJK 字面量、注释里没有票号与文档指针）。
- `mise run portable-build` exit 0。
- 旧层**零改动**：`git diff 6a6c4663 -- src/session src/operators src/render` 是空的。
- 没有 `cp` / `git mv` 把旧文件搬回来：搬过去的每一份都是"内容搬过去"，旧文件还在原地等 11b。
- 搬过去的文件最长 863 行（`project_file_json.cpp`），新层最长 925 行（`gizmo_gesture.cpp`，不是本票的文件）。

## 五、与票面不同的四处，连同为什么

### 1 搬过去的类型住 `mmdm::values`，不是 `mmdm::session`

票面说"只换文件夹与命名空间"，但没说过新命名空间叫什么。叫 `mmdm::session` 是**编译不过**的：
旧层的同名类型还在（本票不许改旧层），而旧层反过来 include 新层的头（`session/app_session.h` →
`operators_next/derived_store.h`、`session/gizmo_session.h` → `session_next/*`），于是一个旧层的 TU 里
同一个类型有两份定义：

```
..\src\session/gizmo.h(13,12): error: redefinition of 'GizmoHandle'
..\src\session/gizmo.h(25,12): error: redefinition of 'GizmoSpace'
```

于是搬过去的类型住 `mmdm::values`：**接口逐字不改**（字段、函数签名、注释都照抄），只换命名空间。
11b 删掉旧层之后，把这些名字折回 `mmdm::session` 是一次机械改名（一次 sed，不需要动实现）。

### 2 三个头没搬：`gizmo.h`、`bone_overlay.h`、`world_start.h`

它们三个的类型是**新层自己那些值的成员**，而旧层今天还在写这些成员：

- `session_next/gizmo_gesture.h` 的 `GizmoGesture` 带着 `GizmoTransform` / `GizmoDragRequest` /
  `GizmoHandleMode`，旧层的 `gizmo_session*.cpp` 直接给它赋值；
- `session_next/selection.h` 的 `PickCandidate` 带着 `BoneMarkerShape`、`ViewportScene` 带着
  `BoneOverlayFacts`，旧层同样直接读写；
- `SessionSceneRequest::world_start` 是 `WorldStartPoint`，旧层给它赋值。

把这三个换成另一个命名空间，旧层那几行就是类型错误；换成同名同命名空间，就是上面那条重定义。实测
（把三个头按 `values` 搬过去、不改旧层时的编译器原文）：

```
..\src\session/gizmo_session.h(327,33): error: assigning to 'values::GizmoHandleMode' from incompatible type 'GizmoHandleMode'
..\src\session/gizmo_session.h(364,54): error: no viable conversion from returned value of type 'const values::GizmoTransform' to function return type 'const GizmoTransform'
..\src\session/gizmo_session_ops.cpp(206,20): error: invalid operands to binary expression ('const values::GizmoSpace' and 'mmdm::session::GizmoSpace')
..\src\session/gizmo_session_controllers.cpp(218,11): error: unknown type name 'BoneOverlayFacts'; did you mean 'values::BoneOverlayFacts'?
..\src\session/gizmo_session.cpp(406,38): error: assigning to 'values::WorldStartPoint' from incompatible type 'WorldStartPoint'
```

规模：`gizmo.h` 一族在 5 个旧文件里约 90 处、`bone_overlay.h` 一族 2–3 处、`world_start.h` 1 处
（`src/session/gizmo_session.h`、`gizmo_session_ops.cpp`、`gizmo_session_controllers.cpp`、
`gizmo_session_camera.cpp`、`gizmo_session.cpp`）。那 5 个文件 11b 会整个删掉。

两条出路，都不该由我替用户选：

1. **允许改旧层那 5 个文件约 90 行**（纯改名，语义一字不动），这一票当场满足判据 1；
2. **让 11b 先删旧层，再补一次搬迁**（三个头 + 13 个 include 点；实现已经写好在旧层里，搬一次约半小时）。
   代价是 11b 变成"删除 + 三条 include 的收尾"，不再是纯删除。

### 3 四个"该杀"的其实还活着，只能搬

| 票面说杀 | 实测 | 处置 |
| --- | --- | --- |
| `phase_ledger` | 4 处读者全活（`derived_store.cpp`、`row_model.cpp`、`state_family.cpp` 两处、`viewport_scene.cpp`），而且 `phases` 这条 Internal 算子在 `--api-json` 里逐字出现——删了就不可能"逐字节相同" | 搬 `session_next/phase_ledger.{h,cpp}`；同头里零读者的四处（`kPhasesOperatorName`、`content_digests_computed`、`note_a_content_digest_was_computed`、`phase_epoch`）没搬（摘要计数今天是 `SessionDigest` 的一格） |
| `app_state` | `state` 读数与派生存储的快照以它作答案形状（`derived_store.h` 的 `StateSnapshot`、`reading_text.h` 的 `StateReading`） | 搬 `session_next/app_state.h`；`AppStateStamp` 零读者没搬 |
| `asset_cache` | `ParsedAssetCache` 是派生存储的资产缓存（`DerivedStore::assets`，`asset_for` / `the_asset_parsed_for` 都有读者） | 搬 `session_next/asset_cache.{h,cpp}`（类与四个方法）；同头里的四张账（`asset_bytes_of`、`asset_bytes`、`model_bytes`、`asset_slot_rows`、`model_asset_rows`）零读者，没搬 |
| `model_usage_cells` | `model_usage` 读数读它（rows / totals / 两格 rebuild） | 搬 `operators_next/model_usage_cells.{h,cpp}`；`model_usage_json` 与 `model_usage_columns`（整份账的另外两种拼法）零读者，没搬 |

"杀"在这里的准确含义是：旧头不再被新层引用（该杀的五条里四条如此，见第三节），而它里面**活着的那一半**
有了新家。四张账与两处拼法确实是死的，它们留在旧层随 11b 一起删。

### 4 `app_state` 的四格没删

票 11 的清单里有一句"AppState 搬进新层时一起删掉那四格（会话代号、存盘点、工程路径、渲染设备）"。这一票
没做：那四格今天都进 `state` 那条读数的答案（`project_path`、`render_device` 是答案自己的格，
存盘点与代号是 `StateStamp` 的输入），删了就是行为变化，而这一票的判据是"行为不变"。留一句在下一位
手里：要删它们，得连着答案文本一起改，那是 15 那一类票。

## 六、撞到的别人的文件

- `src/gui/window.cpp`、`src/gui/window.h`：除了 include 行，还有 5 处类型改名（`session::RowKind` /
  `session::RowModel` / `session::Row` → `values::…`）。不跟不行：行模型这一族搬了家，这两个文件是它的
  读者。其余一行没动。
- `src/gui/operator_table.cpp`、`i18n/catalog.tsv`、`README.md`：没碰。
- 另外 `tests/probes/` 里 4 个探针有同样的机械改名（`session::RowIdentity` 等 → `values::`）：器械读的
  就是这些类型。

## 七、末次读数

| 判据 | 读数 |
| --- | --- |
| 新层对旧层零 include | **13 处 / 12 个文件**（开工前 60 处 / 33 个文件），全在 `gizmo.h`、`bone_overlay.h`、`world_start.h` 上 |
| 器械 | `instrument done steps=483 failures=0` |
| fast | 134 / 134 |
| full | 196 / 196 |
| self-test | 383 / 383 |
| `--api-json` | 72 / 111，两份都与改前逐字节相同 |
| `mise run build` | exit 0，改动 TU 零 warning |
| `mise run lint` | exit 0 |
| 旧层 | 零改动（`git diff 6a6c4663 -- src/session src/operators src/render` 空） |
