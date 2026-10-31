# 15: 固定轴的骨只绕它那一根轴转

**What to build:** `has_fixed_axis` 的骨在旋转手势里只允许绕它写下的那一根轴转；换轴手势落在别的轴上时按具名理由拒绝，不静默改写。求值与导出仍不据此限制旋转。

**Blocked by:** 02

**Status:** resolved

- [x] 一根带固定轴的骨上按 r 并绕它的轴转：姿态变了，且绕的是那一根轴（读数可判）
- [x] 同一根骨上换到另一根轴：具名拒绝，候选 0
- [x] 一组里夹杂一根固定轴的骨与普通骨：普通骨不受影响（按 02 的筛选口径）
- [x] 求值与交付不变：同一条动作改前改后求出的姿态逐位相同、导出的 VMD 逐字节相同
- [x] 标记朝向的既有兜底行为不变（既有判据不红）

## 今天的样子

`has_fixed_axis` 只在标记朝向的兜底里用过（`src/session/selection.cpp:298-299`），求值不据此限制旋转，r 也不限制。

## 判不了什么

- 本地轴（`kLocalAxis`）不在这一票：它今天只进读数，用它与不用它是另一件事。
- 本票改的是换轴手势本身，比 02 贵，所以排在本批末位。

## Comments

### 做了什么

判定与 02 的 `the_gesture_applies_to` 并排放进 `src/session/selection.h` 那一族（**一处判定，没有第二处**）：

- `the_fixed_axis_of(bone)`：骨自己写下的那一根固定轴，方向在它的键空间里（没写下它是零向量）。
- `the_gesture_scope_of(bone, the_gesture_rotates, the_key_axis)` 与它上面的 `the_gesture_applies_to`：
  平移读"能平移"、旋转读"能旋转"，旋转还多一条——这一次手势要绕的那一根（键空间）必须是骨自己写下的那一根
  （同一条线，两个方向都算）。不成立时给出理由两档：`TheBitsSayNo` / `AnotherAxis`。
  轴参数默认零向量 = "这一次手势没点名轴"，于是属性面板那两格（`edit_pose_component` 与
  `preview_pose_component`）照旧只读那两位，行为一格未动。

"这一次手势绕哪一根轴"只有一处：`src/session/gizmo.cpp` 的 `gizmo_rotation_axis(request, &named)`，
拖拽（`gizmo_drag`）与"这根骨让不让绕"（`begin_drag` 的筛选）读的是同一个答案。它按这个次序说：
请求自己点名了轴（握了某一根手柄 / 按了换轴键）就是那一根；`GizmoDragRequest::turn_around` 有值（骨自己
写下的固定轴）就是它；都没有就是视线。世界↔键空间那一份换算抽成 `gizmo_key_axis` / `gizmo_world_axis`
一对，`gizmo_key_space` 也改读它，于是"旋转的轴"与"键空间里那一份数"不会是两份换算。

两条入口都从这一处走：

- 按键那条路（按 r / 换轴键）：没点名轴的那一档取**主选中那根骨**写下的固定轴（它没有就是原来的视线），
  于是"在一根固定轴的骨上按 r"真的绕它那一根转；换轴键点名了另一根时按 `AnotherAxis` 拒绝。
- 拖拽那条路（`begin_drag`）：选中的一组里每根骨按自己那一根判，对之不成立的不进候选、名字进
  `GizmoOpResult::skipped`（02 的筛选口径），一根都不剩时整条拒绝。跳过的理由与它自己那一根轴一起报：
  `skipped` 从名字数组变成"名字 + 哪一条说的 + 它自己那一根轴"，`skipped_why` 是同一件事的一句人话
  （`gizmo_dump` 的 JSON 形状没变，仍是名字数组）；窗口那条答案的 message 也换成这一句。

求值、付与、IK、物理写回、VMD 编码、烘焙一处没动（`src/eval/**`、`src/physics/**`、`src/export/**`、
`src/bake/**` 零改动）。标记朝向的兜底（`bone_overlay_facts_of`）一个字节没动。

### 判据在哪

新模块 `tests/test_262_the_fixed_axis_bone_only_turns_around_its_axis.py`（7 例，全绿；一次离屏窗口 +
六份 CLI 读数）。样机用 `tests/bone_overlay_models.py` 的 fixture DSL 写字节——那张表多了 `FIXED_AXIS` 这一位
与它后面那三个 float（加得进、别的模块一位都不写它）。三份骨架逐字段相同、只有"轴固定"那几位不同：

- `(0, 0, 1)`：视线那一根，正对相机拖得动，Z 键点得中的正是它；
- `(0.6, 0, 0.8)`：不是世界上的任何一根（与视线差 37 度），拖得动，但没有哪一个换轴键点得中它；
- 一个字节都没写：求值与交付那一半拿它当"改之前"的同一份骨架。

指针那几格全部来自产品自己投出来的像素（窗口的 `pixel_of`、dump 的拾取读数 `marker`），起手点偏开支点
5 像素、落点在它下面 30 像素，于是判据不依赖窗口多大、也不撞上"指针正好落在支点上"那条几何拒绝。

1. 一 → `test_the_fixed_axis_bone_turns_around_its_own_axis`：`(0.6, 0, 0.8)` 那根上按 r 并拖：候选恰一根、
   撤销栈两格与 `dirty` 一格没动；属性面板那四个数转的轴与资产写下的那一根是同一条线（`ry` 为零、
   `rx`/`rz` 都不为零）；拖拽答案里那两份读数（`drag.axis_vector` 与它自己那份候选四元数）各判一次；
   `upload_changed` 为真（这一帧的画面真的变了）。
2. 二 → `test_another_axis_is_refused_by_name_and_leaves_no_candidate`：两根样机各一次——`(0.6, 0, 0.8)` 那根上
   按 z、`(0, 0, 1)` 那根上按 x：都具名拒绝（答案里点名那根骨）、候选 0、名单空、`dirty` 与撤销栈不动；
   同一条手势在 `gizmo_dump` 里也是 `ok=false`、`group` 空、`skipped=["twist"]`、判词点名它。
3. 三 → `test_the_key_that_names_its_own_axis_is_the_same_turn`（正控）：`(0, 0, 1)` 那根上换到它自己那一根
   （按 z）成立、候选一根；同一串像素下"按 r 那一拖"与"按 z 那一拖"给出的候选四元数逐位相同。
4. 四 → `test_a_group_keeps_the_bones_the_gesture_applies_to`：一组 [`twist`, `plain`]、主选中是 `plain`
   按 r 并拖：候选只 `plain` 一根、答案点名跳过的 `twist`、`plain` 面板那四个数是绕视线转的；
   再把面板切回 `twist`，它这一帧的旋转是 (0, 0, 0, 1)——被跳过的那根一格没动（02 的筛选口径）。
5. 五 → `test_a_group_whose_main_bone_is_the_fixed_axis_bone_takes_both`：同一个组、主选中换成 `twist`：
   两根骨都进候选，`plain` 面板那四个数与 `twist` 的那一份逐格相同（一次刚性手势，绕它那一根轴）。
6. 六 → `test_evaluation_and_delivery_do_not_read_the_fixed_axis`：同一条动作（第 0 帧一条绕 X 的键，两份样机的
   固定轴都不是 X）在两份只差那几位的骨架上求出的 `pose_sha256` 逐位相同（`facb80a2…`）、导出的 VMD 逐字节
   相同（296 字节）；顺带判"被拒的那条手势一个键都没写"：行模型那两行前后相同、撤销栈与 `dirty` 不动。
7. 七（反证）→ `test_the_judgements_turn_red_on_bad_readings`：把第 1、2、4 条那几台判据逐格喂坏读数
   （候选多一根、转的轴换成另一根、画面没变、拒绝却说成了、拒绝不点名、跳过名单空着、面板那一格抹成零、
   面板转的是另一根轴、撤销栈动了、`dirty` 变真）各红一次，正控那一次必须绿。

"产品换一种同样快的正确写法时仍然绿"：转的轴只判"与资产写下的那一根是同一条线"（不判名字、不判那几个 float
怎么算出来的），容差 2e-3 只用来吸收归一化；两根样机的轴相差 37 度以上，所以换轴那条判据也不依赖容差取多大。
"姿态变了"读的是产品自报的 `upload_changed`（要上传的字节变了），不是某个内部数。

配套的窄跑（都在这棵工作树上、`--no-build -j 3`）：test_249 9/9、test_250 10/10、test_251 7/7、test_252 4/4、
test_253 9/9、test_16_selection 12/12、test_17_undo 9/9、test_19_ik_grab_key_space 2/2、test_200 8/8、
test_201 8/8、test_202 8/8、test_203 9/9、test_220 4/4、test_221 2/2、test_231 3/3、test_189 2/2、test_116 4/4、
test_247 9/9、test_195 14/14、test_239 15/15、test_243 17/17、test_245 24/24、test_160 5/5、test_197 7/7、
test_38 2/2、test_62 14/14、test_65 14/14、test_10 8/8；自检档 test_run_all_cold_start_budget 5/5、
test_run_all_blocks 18/18、test_run_all_tiers 11/11。

### 先红后绿

三份原始输出（都是真跑；红那一次的产品是 HEAD 那一份，从 `git stash` 里换回来，跑完装回）：

一、红（产品 = HEAD，也就是"今天的样子"；同一份判据）：

    $ git stash push -- src && mise run build && mise run test --no-build --pattern test_262_... -j 3
    [RESULT] passed 2, failed 5, errored 0, skipped 0, unknown 0
    [FAIL] ...test_a_group_keeps_the_bones_the_gesture_applies_to: the fixed-axis bone of that group, read back
        after re-selecting it: the panel reads (0, 0, -0.646375, 0.76302) where a bone that did not turn reads
        (0, 0, 0, 1)
    [FAIL] ...test_a_group_whose_main_bone_is_the_fixed_axis_bone_takes_both: the plain bone of that group (the
        numbers the panel shows): the candidate rotation [0, 0, -0.646375, 0.76302] turns around (0.0, 0.0, -1.0)
        and the asset's fixed axis is (0.6, 0.0, 0.8)
    [FAIL] ...test_another_axis_is_refused_by_name_and_leaves_no_candidate: the z key on a bone whose fixed axis
        is (0.6, 0, 0.8): it was not refused (ok=True, "... a modal drag was started on bone #0 'twist' ...");
        the x key on a bone whose fixed axis is (0, 0, 1): the refusal does not name 'twist' ('[FAIL] gizmo: the
        rotation plane (normal (1, 0, 0)) is parallel to the ray or its intersection is behind - no angle can be
        determined.')
    [FAIL] ...test_evaluation_and_delivery_do_not_read_the_fixed_axis: AssertionError: True is not False : the
        axis key was not refused with a motion open
    [FAIL] ...test_the_fixed_axis_bone_turns_around_its_own_axis: the r drag on the bone whose fixed axis is
        (0.6, 0, 0.8): the drag says it turned around [0, 0, 1] where the asset's fixed axis is (0.6, 0.0, 0.8)
    counts: cases=7 passed=2 failed=5 errored=0 skipped=0 unknown=0 => not green
    （build/test-results/20261027T125643Z-pattern-j3.txt）

  绿着的两条正是两只正控：第三条（换到自己那一根轴成立）与第七条（反证那台判据自身）。判的是"固定轴的骨只绕
  它自己那一根转、换到别的轴上具名拒绝"，期望是"绕 (0.6, 0, 0.8)、z 被拒并点名"，拿到的是"绕视线 (0, 0, 1)、
  z 照收、拒绝不点名"。

二、绿（产品 = 本提交；`tests:` 那条提交之后照 clang-format 的结果重建再跑）：

    $ mise run build && mise run test --no-build --pattern test_262_... -j 3
    [RESULT] passed 7, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
    （build/test-results/20261027T131113Z-pattern-j3.txt，dirty=no）

三、同一条命令下模块自己印的那几行（从读数文件里摘）：

    [T262] slant panel: {'px': 0, 'py': 0, 'pz': 0, 'rw': 0.775872, 'rx': -0.378534, 'ry': 0, 'rz': -0.504712}
    [T262] slant z refused: "... refusing to start a rotate gesture: 'twist' (they only turn around their own
        fixed axis (0.600000024, 0, 0.800000012), and this gesture turns around (0, 0, 1)) - this gesture would
        move nothing; NOTHING was written and the undo stack did not move."
    [T262] control x refused: "... 'twist' (they only turn around their own fixed axis (0, 0, 1), and this
        gesture turns around (1, 0, 0)) ..."
    [T262] group skipped: "... a modal drag was started on bone #1 'plain' ...; this gesture does not apply to 1
        of the selected bones: 'twist' (they only turn around their own fixed axis (0.6..."
    [T262] z control: (0, 0, -0.040992, 0.999159)
    [T262] pose 'facb80a2677c9c1fe277f5e446f270e3fba8e17d5c05a10344807f459e20f3e5' /
        'facb80a2677c9c1fe277f5e446f270e3fba8e17d5c05a10344807f459e20f3e5'

### 判不了什么

- **标记朝向的既有兜底今天没有自己的判据**：此前没有任何一份样机写下固定轴（`assets/fixtures` 全量扫过，
  一份都没有），所以那条兜底（`bone_overlay_facts_of` 里"没有尾骨、没有父骨、没有偏移时按固定轴画"）
  只剩"既有判据不红"这一种读法。本模块的样机确实走到它（`twist` 三样都没有），但这里没有读像素；
  要判它得另立一条画像素的判据（test_189 那一族的手艺）。
- **轴那条容差本身没有判据**：两根轴夹角约 0.8 度以内算同一条线（`1 - 1e-4` 的余弦下界）。样机写下的两根轴
  差 37 度以上，所以判据不依赖这个数取多大；它取多少没有人判。
- **属性面板的旋转数值格不在这一票里**：它写的是四元数的某一个分量，不是"绕某一根轴的旋转"，所以它照旧只读
  "能旋转"那一位（`the_gesture_applies_to` 的轴参数默认零向量）。这条缝留着，谁要封它得先有"面板上怎么点名一根
  非世界轴"的形状。
- **一组里两根固定轴骨写下不同的轴**：整条手势只有一根轴（主选中那根说的），另一根会被跳过并点名——但"该不该
  让每一根各自绕自己的轴转"（那样一组就不是一次刚性手势了）没有判据；样机里只有一根固定轴骨。
- **"指针正好落在支点上"**时产品拒的是几何（no angle can be determined），不是这一票的判定；本模块的起手点一律
  从骨自己投出来的像素偏开，所以那条拒法没有被判。
- 本地轴（`kLocalAxis`）不在这一票（票面已经说了）：它今天只进读数，用它与不用它是另一件事。

### 越界与跨票

- `src/session/selection.h`：`the_gesture_applies_to` 多一个轴参数（有默认值），另多 `the_fixed_axis_of` 与
  `the_gesture_scope_of`。属性面板那两处调用一个字节没改（默认零向量 = 只读那两位）。
- `src/session/gizmo.h`：`GizmoDragRequest` 多一格 `turn_around`，另多三个函数 `gizmo_rotation_axis` /
  `gizmo_key_axis` / `gizmo_world_axis`。这是给后面票据的契约：**"一次旋转绕哪一根轴"从此只有那一处说**，
  谁再自己算一遍就是第二份来源。反证缝（`MMDM_GIZMO_FLIP_AXIS`）也跟着搬进那一处（`flip_the_axis`），
  行为不变（test_16 / test_200 里那几臂全绿）。
- 给读者的契约：`GizmoOpResult::skipped` 从名字数组变成"名字 + 哪一条说的 + 它自己那一根轴"的结构（JSON 里
  仍只印名字，形状不变）；多一格 `skipped_why`（一句人话，只在答案的 message 与判词里用，不进 JSON）；
  `grab` 那一条答案的 `axis` 在"骨自己写下的轴说了算"的那一档报 `"fixed"`（其余档一字未动）。
  `app_session_edit.cpp` 里那句"`this gesture does not apply to N of the selected bones (their own bits forbid it)`"
  换成读 `skipped_why`——原文在固定轴那一档会说谎。
- `tests/bone_overlay_models.py` 多 `FIXED_AXIS` 一位与它后面那三个 float（只在置了这一位时写）；别的模块一个
  字节都不写它，所以既有样机的字节不变。
- `tests/window_ledger.py` 多两行（本模块的冷启动预算 1 与它的 `[window-run]` 理由）：这份表在边界之外，
  但没有它 runner 会拒跑整趟。
- 三处形状问题留给上游拍板（本票按字面做了，都没有判据）：
  1. **按 r 那一拖在固定轴的骨上由骨自己的轴接管**（不是拒绝）。票面第一条要求"按 r 并绕它的轴转、姿态变了"，
     所以没点名轴的那一档取了骨自己写下的轴；代价是"景物平面的自由旋转"在这几根骨上没有了。
     另一种读法是"没点名轴就拒绝，用户必须先按对它那一根键"——那样真资产上绝大多数固定轴骨就完全转不动。
  2. **换轴键在非世界轴的骨上永远点不中**：`miku.pmx` 里那四根固定轴骨的轴是 (-0.79, -0.61, 0.02) 这一类，
     而换轴键点的是世界 X / Y / Z，于是那四根骨上按 x / y / z 一律具名拒绝，只剩按 r 能转。
     这一票把它当成"不静默改写"的代价；要不要给"绕它自己那一根"单独一个键/一档手柄，是另一张票。
  3. **一组的轴取自主选中那根骨**：夹着两根轴不同的固定轴骨时，只有主选中那根说了算，另一根被跳过并点名。
