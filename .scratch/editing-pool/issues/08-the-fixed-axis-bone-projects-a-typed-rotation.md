# 08: 固定轴骨的旋转数值输入投影到它自己那一根

**What to build:** 在写了固定轴的骨上，属性面板四格写下去的旋转一律投影到那一根轴上；预览与落笔共用同一处投影；被丢掉的 swing 分量报出来，面板下一次刷新显示的是投影后的值。

**Blocked by:** 无

**Status:** resolved

- [x] 在固定轴骨上把四格打成一条不在它轴上的姿态，落笔之后键里的旋转只绕那一根（读数给出轴与角）
- [x] 答案与读数报出被丢掉的 swing 角度
- [x] 面板下一次刷新显示投影后的值，不是所打的数
- [x] 预览与落笔给出同一个结果
- [x] 没写固定轴的骨一字不变：同样的输入写进去就是原样（正控）
- [x] 反证：把投影那一处去掉，第一条必红

## 今天的样子

数值输入问的是"这一次手势点名了哪根轴"，而这条件在数值输入上永远是"没点名"，于是固定轴的骨永远放行；四元数的四个分量被逐个写进键里，可以指向任何姿态。

## 判不了什么

拖动那一门上一批已经判过，本票不重判。

## Comments

### 做了什么

投影只有一处：`src/session/selection.cpp` 的 `project_onto_the_fixed_axis`，就摆在 `the_fixed_axis_of` 旁边，读的正是它那一格（旋转手势与票 12 的叉标记读的也是它）。q = swing * twist：留下绕那一根的 twist（写进键里的那一份）与它转了多少，丢掉的是 swing 的角度；没写下固定轴的骨 applied=false、原样返回、一个字节都不改。轴外一百八十度那一格（标量与沿轴那一半同时为零，twist 在那里没有定义）折成"什么都没绕、丢掉 180 度"。

预览与落笔都从它拿旋转：`preview_pose_component`（`src/session/app_session_edit.cpp`，把入参换进这一格之后折一次）与 `edit_pose_component`（`src/gui/gizmo_session_panel.cpp`，同一处、交给写回缝之前折一次）。`GizmoOpResult` 带一份 `FixedAxisProjection projection`，落笔那一路把它原样交给答案与账；`AppWriteBack` 多一格 `FixedAxisProjection projection`，`fill_edit` 在 `edit_attempted` 时落账。

答案：`edit_pose` 与 `preview number` 那句话的尾巴（`the_projection_clause`）说轴、留下的角、丢掉的 swing。两臂说的是同一组数（预览用局部的 projection，落笔用 result.projection）。

读数：`[GIZMO]` 那一行末尾多四格 `edit_projection` / `edit_fixed_axis` / `edit_kept_degrees` / `edit_dropped_degrees`（`src/gui/window_probe.cpp`），读的是会话自己那份写回账；没有写回的拍（打字那一下）报 0，那一拍的产出是它自己那句话。

面板下一次刷新：落笔那一下 `finished()` 把 active_ 清掉，刷新于是把投影后的四个数写回那四格——没有静默改，改的那一份就是账行与答案报出来的那一份。

一处越界（见「越界」）：`src/gui/properties_panel.cpp` 的 `typed` / `stepped` 把"正在打字的这一格归用户"挪到问预览之前。原先它在预览返回之后才认下这一格，而预览那一下会在它自己里面把这个窗口的面板刷新一遍（每一条算子之后刷新一次），于是刷新按"没人正在打字"处理，把这一格的字换成了预览折算出来的数——回车落下的就不是用户打的数，第四条（预览与落笔同一份旋转）在去掉这一处修之后是红的。

### 判据在哪

新模块 `tests/test_278_the_typed_rotation_follows_the_fixed_axis.py`（6 例，一次 offscreen 窗口跑完整串）。样机由 `tests/bone_overlay_models.py` 写：twist（PLAIN|FIXED_AXIS，fixed_axis = (0.6, 0, 0.8)）、arm（twist 的子骨，看画面跟不跟手）、plain（一个字节的固定轴都没写，正控）。那一根轴既不是世界上的任何一根也不是坐标轴：于是打一格 rx=0.5 既不等于原样写下去的那一份，又真的留下一个绕它的角、丢掉一个不为零的 swing（取 (0, 0, 1) 时打 rx 折算之后与原姿态相同，产品会说"什么都没改"，那一格判不出东西来）。

1. 第一条 → `test_the_written_rotation_turns_only_around_the_axis_the_asset_wrote`：落笔之后面板那四个数只绕资产写下的 (0.6, 0, 0.8)，且就是"这一根轴 + 打进去的 rx=0.5"按四元数算出来的那一份（期望值在测试这一侧算，不读产品的数）。
2. 第二条 → `test_the_answer_and_the_reading_report_the_swing_that_was_dropped`：`[GIZMO]` 那四格（projection=1、轴、(kept, dropped)）与那条落笔答案里的数都等于期望（这一臂 kept 约 33.4 度、dropped 约 41.9 度），而且答案是同一组数——丢掉的 swing 必须说出来，不许静默改。
3. 第三条 → `test_the_next_refresh_shows_the_projected_value_and_not_the_typed_one`：打字那一拍这一格拿着 0.5（前提，判"这一臂不是空转"），落笔之后的下一次刷新读的是折算之后的那一份（rx 不再是 0.5），且与期望逐格相同。
4. 第四条 → `test_the_preview_is_the_rotation_the_commit_writes`：打字那一拍答案里的 (kept, dropped) 与落笔那一拍账行说的是同一组，而且子骨的世界位置在打字之后与落笔之后相同（预览看见的就是写下去的那一份）。
5. 第五条 → `test_a_bone_without_a_fixed_axis_writes_the_numbers_as_typed`：plain 两格落笔之后写下去的就是所打的这一份旋转（求值那一侧按四元数的长度归一，与改动之前同一条路），账行说 projection=0、kept=dropped=0。
6. 第六条 → `test_the_judgements_turn_red_on_bad_readings`：把坏读数喂给同一台判据（未折算的那一份、什么都不转的那一份、projection=0、dropped=0、kept=0、另一根轴、干脆没有这一行），每条都红；真读数那一次绿。

期望值来自样机写下的那根轴、脚本自己打进去的数与产品自报的那几格；不读 `src/` 下的文本，不取钟。

### 先红后绿

红：新模块对着基线 `692f8709` 的产品（测试文件已是最终那一份，`git stash push -- src` 之后重新 build）：

```
mise run test --no-build --pattern "test_278*" -j 3
[FAIL] ...test_a_bone_without_a_fixed_axis_writes_the_numbers_as_typed: AssertionError: window op 18 (properties_field component=rz phase=commit) printed no [GIZMO] line carrying the projection cells: the reading a typed rotation lands is not reported at all
[FAIL] ...test_the_answer_and_the_reading_report_the_swing_that_was_dropped: AssertionError: window op 9 (properties_field component=rx phase=commit) printed no [GIZMO] line carrying the projection cells: the reading a typed rotation lands is not reported at all
[FAIL] ...test_the_judgements_turn_red_on_bad_readings: AssertionError: window op 9 (properties_field component=rx phase=commit) printed no [GIZMO] line carrying the projection cells: the reading a typed rotation lands is not reported at all
[FAIL] ...test_the_next_refresh_shows_the_projected_value_and_not_the_typed_one: the panel's next refresh: the four numbers read [0.447214, 0, 0, 0.894427] where the asset's axis [0.6, 0.0, 0.8] and the typed rotation [0.5, 0.0, 0.0, 1.0] give [0.17240873133980722, 0.0, 0.22987830845307633, 0.9578262852211514]
[FAIL] ...test_the_preview_is_the_rotation_the_commit_writes: AssertionError: window op 9 (properties_field component=rx phase=commit) printed no [GIZMO] line carrying the projection cells: the reading a typed rotation lands is not reported at all
[FAIL] ...test_the_written_rotation_turns_only_around_the_axis_the_asset_wrote: the rotation a fixed-axis bone was given through the panel: the four numbers read [0.447214, 0, 0, 0.894427] where the asset's axis [0.6, 0.0, 0.8] and the typed rotation [0.5, 0.0, 0.0, 1.0] give [0.17240873133980722, 0.0, 0.22987830845307633, 0.9578262852211514]
counts: cases=6 passed=0 failed=6 errored=0 skipped=0 unknown=0 => not green
[FAIL] tests failed (exit 1)
```

第一条的判词就是这一票的那句话：打进去的 rx=0.5 落成了 [0.447214, 0, 0, 0.894427]（绕 x 转 53 度），而它该落成 [0.1724…, 0, 0.2299…, 0.9578…]（只绕 (0.6, 0, 0.8) 转 33.4 度）。正控那一臂今天只有"账行那几格"是红的（那几格今天还不存在），它判的数一格没变——这正是正控该有的样子。

产品级反证（只把投影那两处赋值去掉、读数照旧报：`gizmo_session_panel.cpp` 的 `key_space.rotate = result.projection.rotation;` 与 `app_session_edit.cpp` 的 `entry.rotation = projection.rotation;`）：

```
mise run test --no-build --pattern "test_278*" -j 3
[FAIL] ...test_the_next_refresh_shows_the_projected_value_and_not_the_typed_one: the panel's next refresh: the four numbers read [0.447214, 0, 0, 0.894427] where the asset's axis [0.6, 0.0, 0.8] and the typed rotation [0.5, 0.0, 0.0, 1.0] give [0.17240873133980722, 0.0, 0.22987830845307633, 0.9578262852211514]
[FAIL] ...test_the_written_rotation_turns_only_around_the_axis_the_asset_wrote: the rotation a fixed-axis bone was given through the panel: the four numbers read [0.447214, 0, 0, 0.894427] where the asset's axis [0.6, 0.0, 0.8] and the typed rotation [0.5, 0.0, 0.0, 1.0] give [0.17240873133980722, 0.0, 0.22987830845307633, 0.9578262852211514]
counts: cases=6 passed=4 failed=2 errored=0 skipped=0 unknown=0 => not green
[FAIL] tests failed (exit 1)
```

第一条（与第三条）红，正控、第二条、第四条仍绿：第二、第四条判的是"报出来的数"，投影没落笔它们照样绿——第一条存在的理由就是这个（去掉投影那一处，它是唯一挡得住的那一条）。

绿（还原之后，同一个提交）：

```
mise run test --no-build --pattern "test_278*" -j 3
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

固定轴 + 属性面板 + 数值输入那一批（一次跑）：

```
mise run test --no-build --pattern "test_278*|test_262*|test_275*|test_197*" -j 3
counts: cases=28 passed=28 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

属性面板 / 输入那几族与 [GIZMO] 那一行的读者（各一次跑，全绿）：

```
mise run test --no-build --pattern "test_64*|test_116*|test_249*|test_278*|test_109*" -j 3
counts: cases=35 passed=35 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern "test_270*|test_234*" -j 3
counts: cases=24 passed=24 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern "test_202*|test_264*|test_59*" -j 3
counts: cases=30 passed=30 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern "test_160*|test_192*" -j 3
counts: cases=13 passed=13 failed=0 errored=0 skipped=0 unknown=0 => green
```

`test_61_the_structure_view_and_properties` 在这个工作树上本来就红（缺 `build/python` 运行时、KeyError），与这一票无关：同一个过滤在基线 `692f8709` 的产品上是同样那六条（`cases=12 passed=6 failed=3 errored=3`），改完之后是同一批名字（`cases=47` 那一跑里同样六条）。整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 写进键里那四个 float 是否逐字节等于投影值：这一票的读数是面板那四格（印到小数点后第六位）与账行（九位），不是 VMD 的字节；"键里存了什么"由 `motion_set_key` 那条既有判据与导出那一族回答。
- 轴外一百八十度那一格（twist 没有定义、折成"什么都没绕、丢掉 180 度"）没有判据：样机打的数离它很远。
- 打字途中那一格显示什么，本模块只判"它拿着用户打的数"（第三条的前提），不判提示文案与 tooltip 该说什么。
- 面板那四格开不开是票 09 的判据（test_275），拖动那一门是上一批的（test_262），本票都不重判。
- 平移三格不看这一位（投影只对旋转分量做）：没有为它新写一条，既有那条位置格的正控在 test_275 里。

### 越界

- `src/gui/properties_panel.cpp`（`typed` / `stepped` 各两行 + 一处注释）：把"这一格归用户"挪到问预览之前。不修它，第四条（预览与落笔同一份旋转）在固定轴的骨上就是红的——预览折算出来的数会在刷新里把用户打的字换掉，回车落下的是那个折算过的数（不是他打的数），于是落笔再折一次、两次折算不是同一份旋转。这一处不碰开关（票 09 的那一位），只碰"谁是这一格的主人"。
