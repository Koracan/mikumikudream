# 12: 固定轴骨的标记是圈里一个叉

**What to build:** 写了固定轴的骨，标记把中间那块实心换成一个叉：两条约 2 逻辑像素宽的斜杠成 45 度，从圆心伸到描边的内缘，颜色不变；于是标记有四档（圆、方、圆里叉、方里叉）。读数报出画了几个叉。

**Blocked by:** 无

**Status:** resolved

- [x] 带固定轴的骨：读数里叉的计数等于带固定轴的骨数，实心块计数相应为 0
- [x] 不带固定轴的骨一切不变：既有的方圆判据仍绿（正控）
- [x] 像素：叉的两条斜杠各约 2 逻辑像素宽、成 45 度、伸到描边内缘（半径 5.5）；中心没有实心块；外径 15、描边 2、空隙 2 不变
- [x] 四档都能造出来：不能平移又不带固定轴（圆）、能平移不带固定轴（方）、不能平移带固定轴（圆里叉）、能平移带固定轴（方里叉）
- [x] 反证：注入"固定轴不画叉"，像素与读数两条都必须红

## 今天的样子

标记的形状只读**能平移**这一位：能平移是方、不能是圆，中间一块实心；固定轴的骨与普通的旋转骨长得一模一样。

## 判不了什么

不判"与 MMD 的截图逐像素相同"：判的是那组量出来的数（外径、描边、空隙、叉宽、叉的伸到哪儿）。

## Comments

### 做了什么

一、标记的中间那块多出一档。`src/session/bone_overlay.h`：`BoneOverlayBoneFacts` 多一格 `fixed_axis`（资产写下了非零的固定轴）、`BoneOverlayFacts` 多一格 `crosses`，并加两个数——`kCrossStrokeLogicalPixels = 2`（叉宽）与 `kCrossReachLogicalPixels = 外半径 - 描边 = 5.5`（叉伸到描边的内缘）。形状仍只读"能平移"那一格：`marker_shape_of` 一个字没动，所以四档是同一个枚举的两种形状 × 中间那块两种记号。

二、装配（`src/session/selection.cpp` 的 `bone_overlay_facts_of`）：`one.fixed_axis = length(the_fixed_axis_of(bone)) > 0 && !drop_crosses`——与旋转手势读的是同一处事实（零向量的固定轴位不算"写下了轴"）。计数上，带叉的那几根记进 `crosses`、不再记进 `solids`，于是 `crosses + solids` 仍是画出来的标记数（控制器那几块菱形照旧只记 `solids`）。

三、画（`src/gpu_render/render_core.cpp` 的标记落笔处）：`push_cross` 两条 `push_line_quad`，方向 45 度、半宽 `叉宽/2`、两端到半径 5.5；圆与方两档都调它，中间那块实心（`push_circle_disc` / `push_square_solid`）只在没有固定轴时画。颜色用的仍是原来那块实心的那支（`selected ? kSelectedColour : kPlainColour`），于是"颜色不变"是同一格。

四、读数（`src/session/viewport_scene.cpp`）：`[OVERLAY]` 那一行在 `squares` 与 `centre solids` 之间多一格 `crosses`；`the_same_bone_overlay` 也把 `crosses` 与每一根的 `fixed_axis` 算进"同一份事实"。

五、反证缝（`src/session/bone_overlay.h` / `.cpp`）：`cross_markers_dropped_by_injection`，`$MMDM_OVERLAY_SKIP_CROSSES=1` 时把这一位在装配处清掉，于是读数与像素一起退回"一块实心"，并自己报一行 `[WARN]`。只认 `"1"`，写错的值报"没注入"。

### 判据在哪

新模块 `tests/test_270_the_fixed_axis_bone_draws_a_cross.py`（6 例，全绿，两次窗口启动）。样机由 `tests/bone_overlay_models.py` 从票面那两位（MOVE 与 FIXED_AXIS）写出来：一份四根骨（圆、方、圆里叉、方里叉各一），一份只有那两根固定轴的骨；期望值全部来自资产的那两位与票面量出来的那组数，不来自实现。像素从既有的离屏读回那一缝来（`tests/bone_overlay_pixels.py`，dpr = 1，逻辑像素 == 设备像素），从不从截屏来。五条各一臂：

1. 读数 → `test_the_reading_counts_one_cross_for_each_fixed_axis_bone`：四根骨那一臂 `circles 2, squares 2, crosses 2, centre solids 2, drawn 4`；只有固定轴的两根那一臂 `crosses 2, centre solids 0, drawn 2`——"叉的计数等于带固定轴的骨数，实心块计数相应为 0"。
2. 不带固定轴的骨不变 → `test_a_bone_without_a_fixed_axis_keeps_its_solid_centre`（同一张图里的正控：中间那块 7 宽、轴线 2.0 处有漆、行/列仍是 2/2/7/2/2）；另加既有的方圆判据 `test_221` 的窄跑仍绿（见下）。
3. 像素 → `test_the_cross_is_two_strokes_at_45_degrees_reaching_the_inner_edge` 与 `test_a_marker_with_a_cross_keeps_its_outer_diameter_and_stroke`：四条对角线上 3.5/4.0/4.5 处都是标记本色 (100,100,230)（45 度、颜色未变）；偏离每条斜杠 30 度的四个方向（半径 4.0/4.5）一个漆点都没有（是两条窄杠，不是圆盘、也不在轴上）；轴线 3.0..5.0 全空（中心没有实心块）；横向扫过的宽度 1.5..2.25 像素（票面 2）；方的臂端读自像素栅格 4.9/5.0、6.0 起为空（叉停在 5.5，没被拉去贴方的内角 7.78），圆的臂与从 5.5 起的描边连成一片（半径 6.5 处有漆）；行/列仍是"描边 2 / 空 4 / 中间 3 / 空 4 / 描边 2"，跨 15 像素——外径 15、描边 2 不变，中间那块从 7 变成 3。
4. 四档 → `test_the_four_tiers_are_four_different_marks`：轮廓那一格（对角伸长 7.75 对 10.50）与中间那一格（行/列中段 7 对 3）两根两位各读一次，四根骨读出四个互不相同的名字，且四档的轴线都伸到 7.5（外径不变）。
5. 反证 → `test_counter_evidence_a_fixed_axis_that_draws_no_cross_is_caught`：先断言未注入那一臂这两条判据都绿（前置），再在 `$MMDM_OVERLAY_SKIP_CROSSES=1` 下重跑同一份骨架，读数与像素都必须红，且红里分别点名 `crosses` 与 `cross`。

量出来的那组数（200% 参考图的逻辑像素；这次离屏帧 dpr = 1，逻辑像素 = 设备像素）：

```
[T270] circle-with-cross row: centre (416.81, 264.50) [('paint', 2), ('space', 4), ('paint', 3), ('space', 4), ('paint', 2)]
[T270] circle-with-cross column: centre (416.81, 264.50) [('paint', 2), ('space', 4), ('paint', 3), ('space', 4), ('paint', 2)]
[T270] square-with-cross row: centre (548.43, 264.50) [('paint', 2), ('space', 4), ('paint', 3), ('space', 4), ('paint', 2)]
[T270] square-with-cross column: centre (548.43, 264.50) [('paint', 2), ('space', 4), ('paint', 3), ('space', 4), ('paint', 2)]
[T270] circle-with-cross bone 2: arm paint at 4.5 [True, True, True, True], stroke widths [2.25, 2.25, 1.5, 1.5], arm ends [6.15, 6.15, 5.87, 5.87], paint at 6.0 [True, True, True, True]
[T270] square-with-cross bone 3: arm paint at 4.5 [True, True, True, True], stroke widths [1.75, 1.75, 2.0, 2.0], arm ends [5.0, 5.0, 4.9, 4.9], paint at 6.0 [False, False, False, False]
[T270] bone 0: circle-with-solid, diagonal 7.75, axial reach [7.25, 7.5, 7.25, 7.5], middle widths [7, 7]
[T270] bone 1: square-with-solid, diagonal 10.50, axial reach [7.75, 7.0, 7.25, 7.5], middle widths [7, 7]
[T270] bone 2: circle-with-cross, diagonal 8.75, axial reach [7.0, 7.75, 7.25, 7.5], middle widths [3, 3]
[T270] bone 3: square-with-cross, diagonal 10.50, axial reach [7.5, 7.25, 7.25, 7.5], middle widths [3, 3]
[T270] tiers reading {'bones': 4, 'drawn': 4, 'filtered': 0, ..., 'circles': 2, 'squares': 2, 'crosses': 2, 'solids': 2, 'cone_lines': 2, ...}
[T270] only_fixed reading {'bones': 2, 'drawn': 2, 'filtered': 0, ..., 'circles': 1, 'squares': 1, 'crosses': 2, 'solids': 0, 'cone_lines': 2, ...}
```

（`circle-with-cross` 的对角伸长 8.75 比无叉的那根 7.75 大，是这根骨没有子骨、固定轴那条锥线从外半径起沿轴走 25 像素造成的；它在这一层本来就有，判据取的采样点都在半径 6.5 以内，够不着它。）

### 先红后绿

红：同一份新模块（现在这份）跑在基线产品上（`d2410bf8`，工作树 dirty=yes 只是因为判据文件还没提交，产品侧是基线，`exe-sha256=66bf71cd...`）：

```
mise run test --no-build --pattern 'test_270_*.py' -j 3
[RESULT] passed 1, failed 5, errored 0, skipped 0, unknown 0
#20261028T103338Z-pattern-j3 pattern ...@d2410bf8 ... exe-sha256=66bf71cdafe719f37af892827d214e5954e3c4c014d03961c8b5246d27b90c00 ... counts: cases=6 passed=1 failed=5 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TheFixedAxisBoneDrawsACrossTest.test_a_marker_with_a_cross_keeps_its_outer_diameter_and_stroke: square-with-cross: along the centre column the middle mark is 7 pixels wide where a cross measures 2..4 (a cross is two 2-wide strokes at 45 degrees, 2.8 pixels of a row)
[FAIL] ...TheFixedAxisBoneDrawsACrossTest.test_counter_evidence_a_fixed_axis_that_draws_no_cross_is_caught: ... : precondition: the untouched run counts one cross for every fixed-axis bone
[FAIL] ...TheFixedAxisBoneDrawsACrossTest.test_the_cross_is_two_strokes_at_45_degrees_reaching_the_inner_edge: the square marker's middle mark is [7, 7] pixels wide where a cross measures 2..4 ...
[FAIL] ...TheFixedAxisBoneDrawsACrossTest.test_the_four_tiers_are_four_different_marks: this skeleton asks for four tiers (circle, square, circle with a cross, square with a cross) and the picture holds ['circle-with-solid', 'square-with-solid']
[FAIL] ...TheFixedAxisBoneDrawsACrossTest.test_the_reading_counts_one_cross_for_each_fixed_axis_bone: only_fixed: the bone overlay reading line carries no crosses cell (it reads '[INFO] viewport: bone overlay: bones 2, drawn 2, filtered 0, ik bones 0, ik links 0, selected 0, main bone -1, circles 1, squares 1, centre solids 2, cone lines 2, ik fills 0, diamonds 0, controller markers 0, selected controller none, overlay model 0')
```

通过的那一条是正控那一臂（`test_a_bone_without_a_fixed_axis_keeps_its_solid_centre`）：今天不带固定轴的骨本来就该是那样；它要是红了，说明判据读偏了，而不是产品坏了。

产品级反证：`$MMDM_OVERLAY_SKIP_CROSSES=1`（注入"固定轴不画叉"，两次启动里的第二次），同一条命令，绿跑里那一臂自己打出来的红：

```
[T270] with MMDM_OVERLAY_SKIP_CROSSES=1: reading ["no_cross: the layer's own reading says crosses=0 where this asset has 2", "no_cross: the layer's own reading says solids=4 where this asset has 2"], picture ["the circle marker's centre holds no cross along one diagonal: it paints none of [4.0, 4.5] of the way out ...", "the circle marker's strokes measure [0.0, 0.0, 0.0, 0.0] pixels across where the spec says about 2 (tolerance 1.4..3.0)", "the circle marker still holds a centre solid: it paints [((1.0, 0.0), 3.0), ...] along its axes ...", "the circle marker's middle mark is [7, 7] pixels wide where a cross measures 2..4 ...", "the square marker's arms end at [4.29, 4.29, 4.19, 4.19] pixels from the centre where the spec says 5.5 (tolerance 4.4..5.7; the square's inner corner is at 7.78, so an arm stretched to the outline would end there)", "the square marker's strokes measure [1.0, 1.0, 0.75, 0.75] pixels across ...", "the square marker still holds a centre solid: ...", "the square marker's middle mark is [7, 7] pixels wide ..."]
```

读数两条（`crosses=0`、`solids=4`）与像素两条（两档都没有叉、中间那块退回 7 宽）同时红，正是票面要的那两条。

绿：产品改动提交之后（`4e256f0f`，`dirty=no`）同一条命令，新模块与既有那几族一起窄跑（`-j 3`，一次跑）：

```
mise run test --no-build --pattern 'test_270_*.py|test_189_*.py|test_196_*.py|test_220_*.py|test_221_*.py|test_231_*.py|test_243_*.py|test_261_*.py|test_262_*.py|test_run_all_cold_start_budget.py' -j 3
[RESULT] passed 57, failed 0, errored 0, skipped 0, unknown 0
#20261028T103724Z-pattern-j3 pattern ...@4e256f0f ... exe-sha256=e2bf055bdf1150ae9fc365211daa962edd5a3ebb553c67bd27bcfbd5d47610be ... counts: cases=57 passed=57 failed=0 errored=0 skipped=0 unknown=0 => green
```

那 57 例里：新模块 6 例；既有的标记形状（`test_221`）、标记尺寸与拾取（`test_220`）、标记颜色（`test_231`）、锥形骨线（`test_189`）、控制器标记（`test_243`）、叠加层跟着哪一份模型（`test_261`）、固定轴手势（`test_262`）、菜单里那一行（`test_196`）全绿；窗口冷启账（`test_run_all_cold_start_budget`）也绿——新模块在 `WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 各有一条（预算 2：一次载四档与只含固定轴的那份，一次带注入）。整档快档没有自己跑（调度者做）。

### 判不了什么

- "空隙 2"只在没有叉的那两档上直接量得到（同一张图里的正控仍是 2/2/7/2/2）。带叉的标记上，两条斜杠按设计就穿过那圈空隙，于是那格只能读"描边的内缘在 5.5、外径 15、描边 2 不变"，读不出"空隙 2"——它还在，只是被叉穿过去了。
- 叉的伸到哪儿只能读到像素栅格的精度：方的臂端量到 4.9/5.0，判据的窗口是 4.4..5.7。画成 5.0 与画成 5.5 在这一档分辨率上分不开；"压根没有叉"与"拉去贴方的内角（7.78）"两件事分得开，而且红。
- 颜色只判了未选中那一臂的标记本色（100,100,230）：选中红与 IK 橙下带叉的骨没有单独判（那是标记颜色判据的地盘，它读的是同一支颜色指针）。
- 拾取：叉不是第二块拾取面积（拾取只读外半径，这一票没改它），这一条仍由尺寸与拾取那条判据回答。
- 视图菜单那一行的提示文字仍写"不能平移的骨画圆、能平移的画方"（i18n 目录里那一条）：文字的事实不在这一票的边界内，没动。
- 固定轴骨的锥线：没有子骨的固定轴骨会沿自己那条轴画 25 像素的锥线（这一层既有的行为），它从外半径起画；本判据的采样都在半径 6.5 以内，够不着，但"固定轴骨旁边那两根线"本身不由这一票判。
- 不判"与 MMD 的参考图逐像素相同"：判的是上面那组数（外径、描边、叉宽、叉的伸到哪儿、中间那块的宽度、颜色）。

### 越界与跨票

- `src/session/selection.cpp`（计数那一处）是 [OVERLAY] 那一行读数的装配处，随这一票改了：`fixed_axis` 一位、`crosses` 一格的来源在这里。
- `tests/window_ledger.py`：`WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 各加一条 `test_270`（预算 2），别的行一个字节没动。
- `tests/bone_overlay_pixels.py`：`READING` 多一格 `crosses`（既有读者只按名字取格，不受影响）；新增 `overlay_line_of`（读数行读不出来时点名是哪一行缺了格子）；`arms_to_facts(arms, environment=None)` 让同一条窗口跑可以带注入（反证那一臂要一次自己的启动），默认调用不变。
- 没有碰手柄 / gizmo（票 11）、`project_file*`、动作写回。
