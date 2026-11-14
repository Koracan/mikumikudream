# 11c 报告：旧三层删掉（纯删除）

分支 `stageii/11c-the-old-layers-go`，基线 `2bb3bc74`，代码终态 `7bf782a9`（本报告是它之后的一条 scratch 提交，HEAD）。

| 提交 | 内容 | 体量 |
| --- | --- | --- |
| `2a3e8099` | 三个旧目录整个走掉 | 129 files, 28001 行删除 |
| `0c2c3677` | 根 `CMakeLists.txt` 里指向旧层的三行 `add_subdirectory` 与上面那两段注释；`cmake/mmdm_common.cmake` 的 `mmdm_register_module` 与 9 处调用 | 11 files, +2/−35 |
| `84825389` | 垫片两件、`core/operator_call_ticket.h`、`src/eval` 的写回半支（连同只有它读的私有名字） | 6 files, 1288 行删除，零新增 |
| `3973157f` | `tests/probes/probe.h` 里那一行 `#include "session/frame_cells.h"` | 1 file, 1 行删除 |
| `7bf782a9` | 变成假话的注释与文档路径，以及 `src/cli/CMakeLists.txt` 那两句 | 5 files, +5/−6 |

票面要求「一次提交一个概念（删目录一条、删垫片与 eval 半支一条、改 CMake 一条）」。前三条就是那三条；后两条是编译器与事实逼出来的两件小事，单独成条、在这里点名（见第六节）。

## 一、删了什么（逐条对票面）

### 1 三个目录

`src/session/`（86 份）、`src/operators/`（35 份）、`src/render/`（8 份），合计 129 份、28001 行。
三个目标 `mmdm_session` / `mmdm_operators` / `mmdm_render` 随目录消失，构建图里不再有它们（第三节有读数）。

### 2 根 `CMakeLists.txt`

删掉的三行与它们上面那两段注释：

- `add_subdirectory(src/operators)`；
- 「票 01（clihost）：会话实现搬进一个不链 Qt 的库（src/session）……」两行 + `add_subdirectory(src/session)`；
- 「渲染那一侧：render_frame 那一条算子……」两行 + `add_subdirectory(src/render)`。

### 3 `src/core/__TO_REMOVE_operator_call.{h,cpp}`

11e 报告第五节第 1 条。改前 8 个读者全在三个旧目录里，目录一走它一个读者都不剩。

### 4 `src/eval` 的写回半支

先量：票面列的 11 个名字（票面写「六个写入口」，实际列了七个），改前**三个旧目录之外**的读者只有 `src/eval` 自己（定义那一处）。

| 名字 | 改前的活读者（都在三个旧目录里） |
| --- | --- |
| `apply_bone_key_edit` | `operators/collapse_controllers.cpp`、`operators/ik_takeover_operator.cpp`、`operators/motion_edit_operator.cpp` |
| `apply_bone_key_restore` | `operators/motion_edit_operator.cpp` |
| `apply_morph_key_edit` | `operators/motion_edit_operator.cpp` |
| `apply_morph_key_restore` | `operators/motion_edit_operator.cpp` |
| `apply_bone_key_curve` | `session/app_session_keys.cpp` |
| `set_controller_value` | `session/app_session_keys.cpp` |
| `set_ik_switch` | `operators/collapse_controllers.cpp` |
| `EditOutcome` | `operators` 11 份 + `session/app_session_keys.cpp`（`session/edit_seam.h` 里那个同名型是另一个型） |
| `ControllerEditOutcome` | `session/app_session_keys.cpp` |
| `IkSwitchEditOutcome` | `operators/collapse_controllers.cpp` |
| `TheEditsThisCall` | 旧层读的是它的成员 `the_edit`：`operators/ik_takeover_operator.cpp`、`operators/registry.cpp` |

**一条活读者都没有**，于是全删。跟着一起走的是「只有它们读」的那一串（逐个核过读者，都在被删的那几段里）：

- `motion_edit.cpp`：`the_asset_named`、`the_motion_named`、`refused_frame_text`、`bone_name_list`、`fill_inserted_curves`、`same_vec3`/`same_vec4`/`same_curve`/`same_keyframe`、IK 判词那一串（`ik_joint_list`、`ik_append_path_text`、`ik_solved_refusal_text`、`IkKeyVerdict`、`ik_translation_only_note`、`judge_ik_solved_key`）、`the_model_carries_morph`/`same_morph_key`/`morph_name_list`、`controller_name_list`、`bone_key_edit_operator_name`、`kTheAbsurdFrameBound`（连同它上面那句「写回缝只拒两类帧」）；
- `motion_edit.h`：四个型、七个声明、`BoneKeyCurveEdit`、六个算子名常量（`kMorphSetKey…`、`kMorphRestoreRecord…`、`kEditOperatorSet…`、`kEditOperatorDelete…`、`kEditOperatorName`、`kTakeover…`）、`kMotionRestoreRecordOperatorName`、`bone_key_edit_operator_name` 的声明，以及每个声明上面那句说明；
- `motion_curve_edit.cpp`：`apply_bone_key_curve` 与它自己的四个私有件（`channel_curve`、`same_curve`、`curve_text`、`key_frames_text`）、两条只被它用的 include。

**留下、并告诉你的**：有四个名字在本票之前就已经没有读者了（不是这一票让它们死的），所以没删：`add_controller_track`（+ `ControllerTrackCreate`）、`the_motion_with_the_controller_restore`（+ `ControllerKeyRestore`）、`the_motion_with_the_ik_switch_restore`（+ `IkSwitchRestore`）、`bone_curve_channel_name`。证据：`git grep -c <名字> 2bb3bc74 -- src/session src/operators src/render` 对这四张都是零输出。

### 5 `MMDM_MODULE_LIBS` 的写入方

11b 报告第七节第 4 条：有写者、无读者。这一票把写者拿掉：`cmake/mmdm_common.cmake` 的 `mmdm_register_module`（连同它上面那句注释）与 9 份 `CMakeLists` 里的调用（bake、core、cpu_render、eval、host_next、io、physics、report、runtime）。改完整棵树上 `MMDM_MODULE_LIBS` 与 `mmdm_register_module` 各零命中。

### 6 `src/core/operator_call_ticket.h`

11e 报告第五节第 2 条。它的最后两个读者是垫片与 eval 写回半支，两者都在第 3、4 条里走掉，于是它也走。

### 7 `tests/probes/probe.h` 那一行 include（票面没有，编译器抓到的）

```
tests/probes/probe.h:33:#include "session/frame_cells.h"
```

删掉 `src/session` 之后 `mise run build` 当场红在 `probe_the_fold.cpp` 上：`fatal error: 'session/frame_cells.h' file not found`。判据 2 的 grep 只扫 `-- src`，而它在 `tests/`，所以 11a–11e 与本票的判据都没照到它。
它是**纯删除**：探针里一处都没用到那个头的 `mmdm::session::TimelineFrame*`（它们用的是 `mmdm::values::TimelineFrameState`，从 `operators_next/derived_store.h` 那条路进来），它就是一条空边。删掉之后构建绿。

## 二、哪些注释/文档因为变成假话而改

1. 根 `CMakeLists.txt` 第 63–64 行：「……宿主那一层是产品的宿主（界面层与命令行都链它），**另两层没有产品读者**。」
   → 「……三个也都进产品：宿主那一层链另外两层，命令行与界面层链这三个。」（票面点名的这一句）
2. 根 `CMakeLists.txt` 第 47–48 行：「……装配（**src/session**）与渲染那一侧读的因此是同一份。」→ 「装配（**src/operators_next**）……」：装配那一半在 11a 之后住在 `operators_next`（`viewport_scene.cpp`），旧路径跟着目录一起没了。
3. 根 `CMakeLists.txt` 第 59–60 行（session 那段：说它排在算子层之后、产品两枚不链它）与第 69–70 行（render 那段：说它依赖会话所以排在会话之后）：**整段删除**——它们描述的目标不存在了。
4. `src/cli/CMakeLists.txt` 第 8–9 行：「它的链接行里不出现 mmdm_session / mmdm_operators / mmdm_control —— 那三个库是下一票要删的东西」→ 「它的链接行里只有这三个：这一枚可执行文件存在的意义之一就是不经过别的层。」（后半句的主语消失了；判据 3 也要求这三个名字在 `CMakeLists` 里零命中）
5. `src/eval/motion_curve_edit.cpp` 第 8–10 行那段文件头注释（说这一份 TU 是「写一条键的一条插值曲线的唯一实现」）随那唯一一份实现一起删；第 21 行「写回缝只拒两类帧……四条写回路径读同一处常量」那句同理。
6. `docs/build/qt-gui.md` 第 52 行：去掉「这里没有 `mmdm_register_module`（注册进 `MMDM_MODULE_LIBS` 会把 Qt 推进 `mmdm.exe` 的链接闭包）」那半句——那个函数与那条属性都不在了。
7. `cmake/mmdm_common.cmake` 里 `mmdm_register_module` 上面那句「各模块目录在 add_library 之后调用，登记给 CLI 链接」随函数删除。

另外两处是**路径**变成死路径（不是句子变假），一并改成新家：

8. `docs/adr/0028-layout-and-row-model.md:5`：`src/session/row_model.h` → `src/session_next/row_model.h`。
9. `benchmarks/two_models_one_move.py:18`：`src/session/model_usage_cells.h` → `src/operators_next/model_usage_cells.h`。

## 三、判据读数

| 判据 | 读数 |
| --- | --- |
| 1 三个目录不存在 | `git ls-files src/session src/operators src/render \| wc -l` → `0`；`ls src` 只剩 `bake cli core cpu_render eval fixtures gpu_render gui host_next io mmd operators_next physics python_scripts report runtime session_next` |
| 1 三个目标不在构建图里 | `build/build.ninja` 里的库文件共 15 个（`mmdm_bake` `mmdm_core` `mmdm_cpu_render` `mmdm_eval` `mmdm_fixtures` `mmdm_gui` `mmdm_host_next` `mmdm_io` `mmdm_io_selftest` `mmdm_operators_next` `mmdm_physics` `mmdm_python_host` `mmdm_report` `mmdm_runtime` `mmdm_session_next`），没有 `mmdm_session` / `mmdm_operators` / `mmdm_render`；`grep -oE '(^\|[^_a-z])mmdm_(session\|operators\|render)([^_a-z]\|$)' build/build.ninja` 零输出 |
| 2 旧层 include | `git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src` → 空（rc=1） |
| 3 CMakeLists 里的旧库名 | `git grep -n 'mmdm_operators\b\|mmdm_session\b\|mmdm_render\b' -- "*/CMakeLists.txt" CMakeLists.txt` → 空（rc=1） |
| 4 `--api-json` | `mmdm.exe` 72 条 `c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6`（65724 字节）、`mmdm_gui.exe` 111 条 `a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92`（83290 字节）；两份与删除前 `cmp` 逐字节相同 |
| 4 器械 | `./build/shadow_tree_runs.exe` → `instrument done steps=483 failures=0`，exit 0（删除前同一支也是 483/0） |
| 4 三档 | fast 134/134（`20261113T224334Z-fast-j8`，@7bf782a9，dirty=no，stale=no）；self-test 383/383（`20261113T224624Z-self-test-j8`，@7bf782a9，dirty=no，stale=no）；full 196/196（`20261113T230055Z-full-j8`，@7bf782a9，dirty=no，stale=no，exe-sha256 `fcb34c8c…`） |
| 4 `mise run pack` | 绿：77 entries，29467486 bytes，sha256 `ea026ab6eb1fa11667d23216505c0c2a89645259208a9e890e173858df31160f`（90.05s） |
| 5 没有第三样东西 | 代码侧 `git diff --stat 2bb3bc74..7bf782a9`：151 files changed, 7 insertions(+), 29331 deletions(-)；那 7 行新增逐条见第四节（之后只有一条 scratch 提交，就是这份报告本身，`.scratch/` 下的 `.md`） |

「删除前」那一份是同一棵树在基线 `2bb3bc74` 上 `mise run build` 打出来的两枚 exe 自己答的（`build/tmp/11c/base-api-*.json`），删除后是 `7bf782a9` 这一版（`build/tmp/11c/after/api-*.json`）。两枚 exe 的字节变了（`mmdm.exe` `fcb34c8c…`、`mmdm_gui.exe` `c7ea207f…`，基线是 `28987589…` / `b9f40a57…`）：静态库里少了 29331 行，链接器眼里的输入变了，这不奇怪；产品对同一份输入答出来的字节没变。

## 四、没有第三样东西

```
git diff --stat 2bb3bc74..7bf782a9
```

（`7bf782a9` 是本票最后一个动代码的提交；`HEAD` 比它多一条 scratch 提交，就是这份报告，它只加了一个 `.scratch/` 下的 `.md`。）

```
 CMakeLists.txt                               |   16 +-
 benchmarks/two_models_one_move.py            |    2 +-
 cmake/mmdm_common.cmake                      |    5 -
 docs/adr/0028-layout-and-row-model.md        |    2 +-
 docs/build/qt-gui.md                         |    2 +-
 src/bake/CMakeLists.txt                      |    2 -
 src/cli/CMakeLists.txt                       |    3 +-
 src/core/CMakeLists.txt                      |    2 -
 src/core/__TO_REMOVE_operator_call.cpp       |   10 -
 src/core/__TO_REMOVE_operator_call.h         |   11 -
 src/core/operator_call_ticket.h              |   72 --
 src/cpu_render/CMakeLists.txt                |    2 -
 src/eval/CMakeLists.txt                      |    2 -
 src/eval/motion_curve_edit.cpp               |  150 ---
 src/eval/motion_edit.cpp                     |  938 -------------------
 src/eval/motion_edit.h                       |  107 ---
 src/host_next/CMakeLists.txt                 |    2 -
 src/io/CMakeLists.txt                        |    2 -
 src/operators/CMakeLists.txt                 |   41 -
 src/operators/camera_edit.cpp                |  292 ------
 src/operators/camera_edit.h                  |   46 -
 src/operators/camera_key_edit.cpp            |  154 ----
 src/operators/camera_key_edit.h              |   16 -
 src/operators/collapse_controllers.cpp       |  672 --------------
 src/operators/content_digest_operator.cpp    |  181 ----
 src/operators/content_digest_operator.h      |   12 -
 src/operators/derived_store_operator.cpp     |   78 --
 src/operators/edit_actions.cpp               |  650 -------------
 src/operators/edit_actions.h                 |   44 -
 src/operators/gizmo_actions.cpp              |  668 --------------
 src/operators/ik_takeover_operator.cpp       |  238 -----
 src/operators/interface_layer_operators.h    |   11 -
 src/operators/motion_edit_operator.cpp       |  456 ----------
 src/operators/operator_call.h                |  234 -----
 src/operators/operator_list.cpp              |   35 -
 src/operators/operator_list.h                |   11 -
 src/operators/phases_operator.cpp            |   33 -
 src/operators/reading_operators.cpp          |  163 ----
 src/operators/reading_operators.h            |   15 -
 src/operators/registry.cpp                   |  750 ---------------
 src/operators/registry.h                     |  288 ------
 src/operators/row_model_operator.cpp         |   66 --
 src/operators/session_actions.cpp            |  499 ----------
 src/operators/session_decls.cpp              |  978 --------------------
 src/operators/session_decls.h                |   87 --
 src/operators/session_open_operator.cpp      |  157 ----
 src/operators/session_operator_list.cpp      |   82 --
 src/operators/session_operator_list.h        |   22 -
 src/operators/session_rows.cpp               | 1254 --------------------------
 src/operators/session_rows.h                 |   61 --
 src/operators/the_readings.cpp               |  378 --------
 src/operators/the_readings.h                 |   30 -
 src/operators/world_diagnostics_operator.cpp |   55 --
 src/physics/CMakeLists.txt                   |    2 -
 src/render/CMakeLists.txt                    |   12 -
 src/render/frame_image.cpp                   |  119 ---
 src/render/frame_image.h                     |   50 -
 src/render/operator_list.cpp                 |   13 -
 src/render/operator_list.h                   |   11 -
 src/render/render_frame_declaration.cpp      |   37 -
 src/render/render_frame_declaration.h        |   19 -
 src/render/render_frame_session_operator.cpp |   92 --
 src/report/CMakeLists.txt                    |    2 -
 src/runtime/CMakeLists.txt                   |    2 -
 src/session/CMakeLists.txt                   |   21 -
 src/session/app_export.cpp                   |  579 ------------
 src/session/app_export.h                     |   62 --
 src/session/app_session.cpp                  |  684 --------------
 src/session/app_session.h                    |  742 ---------------
 src/session/app_session_derived.cpp          |   28 -
 src/session/app_session_edit.cpp             |  531 -----------
 src/session/app_session_internal.h           |   61 --
 src/session/app_session_keys.cpp             |  191 ----
 src/session/app_session_load.cpp             |  689 --------------
 src/session/app_session_readings.cpp         |  475 ----------
 src/session/app_session_view.cpp             |  438 ---------
 src/session/app_state.h                      |  125 ---
 src/session/asset_cache.cpp                  |  173 ----
 src/session/asset_cache.h                    |   77 --
 src/session/bone_overlay.cpp                 |   23 -
 src/session/bone_overlay.h                   |  122 ---
 src/session/content_digest.cpp               |   64 --
 src/session/content_digest.h                 |   31 -
 src/session/derived_bytes.h                  |   45 -
 src/session/derived_store.cpp                |  350 -------
 src/session/derived_store.h                  |  223 -----
 src/session/digest_sources.cpp               |  173 ----
 src/session/digest_sources.h                 |   61 --
 src/session/edit_seam.cpp                    |   97 --
 src/session/edit_seam.h                      |   97 --
 src/session/file_dialogs.cpp                 |  132 ---
 src/session/file_dialogs.h                   |   65 --
 src/session/frame_cache.cpp                  |  138 ---
 src/session/frame_cache.h                    |   99 --
 src/session/frame_cells.h                    |   51 --
 src/session/gizmo.cpp                        |  618 -------------
 src/session/gizmo.h                          |  193 ----
 src/session/gizmo_session.cpp                |  477 ----------
 src/session/gizmo_session.h                  |  466 ----------
 src/session/gizmo_session_camera.cpp         |  118 ---
 src/session/gizmo_session_controllers.cpp    |  255 ------
 src/session/gizmo_session_internal.h         |   39 -
 src/session/gizmo_session_ops.cpp            | 1058 ----------------------
 src/session/gizmo_upload_evidence.cpp        |   35 -
 src/session/model_address.cpp                |   78 --
 src/session/model_address.h                  |   31 -
 src/session/model_assets.cpp                 |   49 -
 src/session/model_assets.h                   |   28 -
 src/session/model_usage_cells.cpp            |  116 ---
 src/session/model_usage_cells.h              |   61 --
 src/session/offscreen_session.h              |   31 -
 src/session/phase_ledger.cpp                 |   88 --
 src/session/phase_ledger.h                   |   69 --
 src/session/project_file.cpp                 |  473 ----------
 src/session/project_file.h                   |   73 --
 src/session/project_file_internal.h          |  635 -------------
 src/session/project_file_json.cpp            |  863 ------------------
 src/session/project_layer.cpp                |   34 -
 src/session/project_layer.h                  |   57 --
 src/session/reading_json.cpp                 |  181 ----
 src/session/reading_json.h                   |   20 -
 src/session/readings.cpp                     |  147 ---
 src/session/readings.h                       |   27 -
 src/session/row_model.cpp                    |  776 ----------------
 src/session/row_model.h                      |  110 ---
 src/session/scene_camera.cpp                 |  151 ----
 src/session/scene_camera.h                   |   64 --
 src/session/screenshot_limits.h              |    9 -
 src/session/session_borrow.cpp               |   50 -
 src/session/session_borrow.h                 |   41 -
 src/session/session_state_json.cpp           |  127 ---
 src/session/session_state_json.h             |   29 -
 src/session/the_answer.cpp                   |   51 --
 src/session/the_answer.h                     |   28 -
 src/session/timeline.cpp                     | 1060 ----------------------
 src/session/timeline.h                       |  836 -----------------
 src/session/timeline_controllers.cpp         |  226 -----
 src/session/timeline_digest.cpp              |  712 ---------------
 src/session/timeline_edit.cpp                |  601 ------------
 src/session/timeline_frame_cache.cpp         |  102 ---
 src/session/timeline_gesture.cpp             |  123 ---
 src/session/timeline_ik_graph.cpp            |   78 --
 src/session/timeline_internal.h              |   25 -
 src/session/timeline_world.cpp               |  545 -----------
 src/session/timeline_world_snapshot.cpp      |   58 --
 src/session/viewport_backends.cpp            |   12 -
 src/session/viewport_backends.h              |   12 -
 src/session/world_key.cpp                    |   57 --
 src/session/world_key.h                      |   30 -
 src/session/world_start.h                    |   11 -
 tests/probes/probe.h                         |    1 -
 151 files changed, 7 insertions(+), 29331 deletions(-)
```

整份 diff 只有 7 行新增，逐条就是第二节的第 1、2、4、6、8、9 条（第 3、5、7 条都在删除侧）：

```
+#           装配（src/operators_next）与渲染那一侧读的因此是同一份。
+#  影子树：新会话层、新算子层、新宿主层。三个目标都进默认构建，于是编译器一定看过它们；三个也都进产品：
+#  宿主那一层链另外两层，命令行与界面层链这三个。
+  （唯一来源 src/operators_next/model_usage_cells.h；蒙皮那一格属于 appearance，不在这里）；`model_usage_before` 是这一臂
+两块视图读同一份会话侧的行模型（`src/session_next/row_model.h`：身份、层级、这一行在哪些帧有键），行按身份寻址而不是按可见位置。结构视图只选不删；时间视图点菱形选中那个键并跳帧，删除只删选中的键。
+文件夹不是 target。它没有自己的库目标，也没有声明 `Qt6::Gui` 的静态库（那会让「全树只有一个 target 链接工具链」变假）。它与 `src/cpu_render/` 刻意不对称：后者是一个不链 Qt 的静态库，前者只是一组源文件。
+#   这一枚只认识新三层：会话、算子、宿主。它的链接行里只有这三个：这一枚可执行文件存在的意义之一就是不经过别的层。
```

## 五、一处仍然指着死文件的活动字符串（没改，报备）

```
src/operators_next/project_file_json.cpp:282:            " in src/session/project_file_json.cpp checks)";
```

这是一句**产品会印出来的拒绝理由**里的指针，指向本票删掉的 `src/session/project_file_json.cpp`（基线时两份同名文件都在）。它现在指着一份不存在的文件。
没改的理由：改它是改一行**活代码**（会改产品的字节，也可能改到某条按这句话断言的用例），那正是判据 5 不许进这一票 diff 的东西。它该由一条自己的小票改（改成 `src/operators_next/project_file_json.cpp`，或者改说「the same checks that guard the project file」）。

## 六、与票面/预期不同的地方

1. **提交是五条，不是三条**：前三条是票面的三条概念；`3973157f` 是编译器逼出来的那一行 include（第一节第 7 条），`7bf782a9` 是第二节那些变成假话的注释与死路径（票面要求「单独一条提交并在报告里点名」，就在这里点名）。
2. **判据 2 的射程不够**：`-- src` 照不到 `tests/probes/probe.h`，而它正含着一个旧层头。这一票把它删了；建议 11 之后的收尾 grep 把 `tests scripts tools benchmarks` 一起扫。
3. **eval 写回半支删的比票面列的多**：多出来的是「只有那六个写入口读」的私有名字（逐个列在第一节第 4 条）。票面说「有一条活读者就留下并告诉我」——一条也没有；本票之前就已经没有读者的四个名字留下了（同一条里点名）。
4. **`core/operator_call_ticket.h` 也走了**（11e 报告第五节第 2 条），它不在票面的四条里，但它是那两条边的尽头。
5. **`vec3_text`/`float_text` 那条判据的答案是否**：票面写「确认 `src/io/text_spelling.*` 仍是唯一一份」。它从来不是唯一一份：改前全树 12 处定义/声明（含旧层 `session/gizmo.cpp`、`session/gizmo_session.cpp`、`session/gizmo_session.h`、`operators/camera_edit.cpp` 四处），改后 8 处，都不在旧层（`core/instance_transform.cpp`、`io/text_spelling.*`、`operators_next/camera_family.cpp`、`session_next/gizmo.cpp`×2、`session_next/selection.cpp`、`session_next/undo.cpp`）。这一票只带走旧层那 4 处；「只剩一份」是一件比这一票更大的事。

## 七、卫生

- 整份 diff 里 `src/` 的唯一一行新增是 `src/cli/CMakeLists.txt` 的一句注释；`src/` 里其余的改动全是删除（含第二节第 5 条那两段注释）。
- `mise run lint` exit 0。新增的 CJK 全在注释与 `.md` 里，没有新增字符串字面量；没有 TODO；没有 `git stash`；没有 `git mv`/`cp` 把旧文件搬回来。
- `mise run build` exit 0，改动过的 TU 零 warning（`mise run build` 的输出里 warning 零条）。
- 中间态不保证可构建：`2a3e8099`（目录没了、CMake 还没改）与 `0c2c3677` 之间的树 configure 会红。**终态 `7bf782a9` 全绿**，四档读数都在第三节。
