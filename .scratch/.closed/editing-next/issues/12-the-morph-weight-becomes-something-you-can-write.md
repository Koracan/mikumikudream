# 12: 形态的权重成为一件写得下去的东西

**What to build:** 形态的写入纵切，五段一次打通：候选姿态多一格形态权重；编辑记录多一种形态键；写回缝多一条形态写算子；撤销认它；工程往返与导出带它。手感沿用骨骼那一套：拖动出候选、松手不落笔、回车落笔、一次手势一个事务、播放中整条拒绝。

**Blocked by:** 05

**Status:** resolved

- [x] 把某一形态的权重从 0 拖到 1：画面跟着变（顶点读数或像素可判），答案报出候选里有几条形态
- [x] 松手之后一个字节都没写：键数不变、撤销栈两格不动
- [x] 回车之后那一帧多一条形态键，权重与拖到的值逐位相同，撤销栈 +1
- [x] 撤销一次：那条键消失，帧上与之前逐位相同
- [x] 存盘再打开：那条键还在（工程往返）
- [x] 导出 VMD 里有那一条形态键，权重逐位相同；烘焙产物里的形态段与源动作逐字节相同（形态键是透传，不参与采样）
- [x] 播放中回车整条拒绝，撤销栈不动
- [x] 同时握着骨候选与形态候选：回车一次事务、一条撤销项、两个都落
- [x] 只有骨候选时行为与今天逐格相同

## 今天的样子

候选姿态只有骨与控制器（`src/eval/gesture_override.h:37-39`）；编辑记录只有四种、没有形态（`src/operators/interaction_context.h:28,83-89`）；撤销只认骨键（`src/session/timeline_edit.cpp:37,184-190`）；写算子只有 `motion_set_key` / `motion_delete_key` / `motion_restore_record` 且全是骨。形态权重今天只有一处来源：采样（`src/eval/skeleton_evaluator.cpp:283`）。

## 判不了什么

- 哪种形态拖了会真的改变画面由 14 回答；本票用一条顶点型形态做样机，其余类型不判。
- 形态没有插值曲线，所以不判"键间的缓动"（VMD 的形态键本来也没有这个字段）。

## Comments

### 做了什么

五段一次打通，每一段都只有一处实现：

- 候选姿态多一格（`gesture_override.h`）：`GestureOverrideMorph{name, weight}`，`GestureOverride::morphs` 与
  `morph_at` / `put_morph`；`holds()` 也认这一档。求值（`skeleton_evaluator.cpp` 的 `prepare_frame`）在采样之后、
  组形态传播之前把它盖上——于是"握着同一个数看到的画面"与"把这个数写成键之后看到的画面"是同一张。
- 编辑记录多一种（`interaction_context.h`）：`MorphKeyEdit` / `MorphKeyDelta` / `EditDeltaKind::MorphKey` /
  `EditDelta::morph` / `MorphKeyRestore`；`undo.cpp` 的 `edit_delta_text` 认识它（撤销栈的记账行有内容）。
- 写回缝多一条算子：`motion_set_morph_key`（`morph` + `frame` + `weight`）与它的撤销孪生
  `motion_restore_morph_record`，实现只有一处（`motion_edit.cpp` 的 `apply_morph_key_edit` /
  `apply_morph_key_restore`）：名字必须是这个模型自己写下的形态（写键从不新建形态）、帧不许越过动作的
  max_frame、同一帧两条记录按名拒绝、同一帧已有键就换权重并记下 before/after。两条都只走 invoke（窗口那一路），
  参数表与另外三条骨算子同形。`edit_seam` 多了 `apply_morph_edit_request` / `apply_morph_restore_request`
  （与骨那条同一个形状：借会话、开一次 `EditGesture` 之外的记账、把 `$MMDM_EDIT_BYPASS` /
  `$MMDM_RESTORE_BYPASS` 都认下来）。
- 撤销认它（`timeline_edit.cpp`）：`undo_subject` 认 `MorphKey`（模型 + 名字 + 帧），
  `morph_restore_target` 按方向取 before/after，`morph_restore_target` 记的那条"这一笔新建的轨道要跟着撤销"
  也照骨那条办；`UndoSubject` 多一格 `morph`。
- 手感那一半在会话与 gizmo 上：新门 `edit_morph(morph, weight)`（`AppSession::hold_morph_weight`）把权重握成候选
  ——它只在 `[0,1]`、只认这个模型自己有的形态，把这一格**加到**手上那份候选上（骨与形态可以同时握着），
  不写键、不涨撤销栈、不进工程文件。回车（`keypose`）在**同一个** `EditGesture` 里先写骨候选、再写形态候选：
  一次回车一条撤销项；只有形态候选没有选中骨时回车也成立（形态的名字就是它的身份），播放中整条拒绝照旧。
- 读数：`state` 多两格 `gesture_morphs`（名字数组）与 `candidate_morphs`（计数，与 `gesture_bones` /
  `candidate_poses` 那一对同形），按当前模型回答；状态行那句话也带上 `candidate_morphs`。
- 工程往返与导出不用改：形态键住在 `Motion::morph_tracks` 里，工程存盘/装载与烘焙的形态段本来就按它整段透传
  （`project_file_json.cpp`、`bake_operator.cpp`）；本票只负责把那一格数字写进去。

### 判据在哪

新模块 `tests/test_257_the_morph_weight_becomes_something_you_can_write.py`（10 例，全绿）。样机是仓库里现成的
`assets/fixtures/single-leg-ik.pmx` 自带的那一条顶点型形态（名字与类型从资产字节里读，不写死），动作
`single-leg-ik.vmd` 一个形态键都没有，所以采样出来的权重是 0。"画面"读的是产品自报的顶点流摘要
（`digest scope=viewport_batch`），键数读的是行模型的 `key_frames`，导出的字节由 `tests/fixture_bytes.py` 解。

1. 一 → `test_the_picture_follows_the_held_weight_and_no_key_is_written`：握 1.0 时摘要与不握时不同；换成 0.0
   与 1.0 不同、且与不握（采样权重 0）逐位相同；这两次握着期间 `candidate_morphs=1`、`gesture_morphs=[名字]`、
   撤销栈两格不动、形态行 `key_frames` 还是空的。
2. 二/三 → `test_the_return_writes_the_key_and_undo_takes_it_back`：松手之后（回车之前）键数为 0、栈不动；回车
   之后深度与游标各 +1、形态行多出那一帧、候选交出去（`candidate_morphs=0`），顶点流摘要与握着同一个数时
   逐位相同（同一个数，两条路同一张画面）；撤销一次之后那一帧消失、游标回到原处、摘要回到握候选之前。
3. 三（续）→ `test_the_saved_project_carries_the_morph_key`：落笔后存盘，另一台会话打开那份工程，形态行那一帧
   还在，摘要与落笔之后逐位相同（权重逐位回来了）。
4. 五 → `test_the_export_carries_the_morph_key_and_passes_the_section_through`：两帧写两个不同的权重
   （1.0 与 0.25），烘焙产物里形态键的条数与动作那一份相同（两条，不是逐帧采样的 31 条）、帧、名字与权重
   逐位相同。
5. 六 → `test_a_bone_and_a_morph_land_in_one_transaction`：骨候选与形态候选同时握着 -> 回车写两个键、撤销深度
   只 +1；撤销一次两个都回去、摘要回到原处。
6. 六（续）→ `test_a_bone_only_candidate_is_what_it_was`：只有骨候选时 `candidate_morphs=0`、回车一条撤销项、
   形态行一格不动。
7. 七 → `test_the_return_is_refused_while_the_beat_runs`（唯一一条起窗口的手臂）：握上候选、`play_pause` 起节拍、
   把键盘交给视口之后按回车 —— 答案拒绝，撤销栈两格与形态行键数都不动。
8. 反证一/三 → `test_a_write_that_bypasses_the_seam_is_named` / `test_the_restore_that_bypasses_the_seam_is_named`：
   `$MMDM_EDIT_BYPASS=direct-write` / `$MMDM_RESTORE_BYPASS=direct-write` 之上，键真的落/真的退，但答案说
   bypassed、`ok=0`，并且那一条"经算子落下"的断言必须红。
9. 反证二 → `test_the_two_pictures_cannot_be_swapped_for_one_another`：两份摘要本来就不同；把改坏的期望值喂进
   同一台判据必须红。

### 先红后绿

三份原始输出都是真跑，都是整份模块。

一、红（把求值里那一格形态候选拿掉：`prepare_frame` 里读候选权重的那一段删掉、重编、跑模块，跑完还原并重编）：

    $ mise run build && mise run test --no-build --pattern 'test_257*' -j 3
    [RESULT] passed 7, failed 3, errored 0, skipped 0
    [FAIL] ...test_the_picture_follows_the_held_weight_and_no_key_is_written: AssertionError:
      'ea87e470...f4bd' == 'ea87e470...f4bd' : the motion carries no morph key, so the sampled weight is 0 and holding
      1.0 has to change the vertex stream; it answered the same digest (ea87e470...f4bd)
    [FAIL] ...test_the_return_writes_the_key_and_undo_takes_it_back: ... (+ ea87e470...f4bd)
    [FAIL] ...test_the_two_pictures_cannot_be_swapped_for_one_another: AssertionError: 'ea87e470...f4bd' ==
      'ea87e470...f4bd' : the two pictures this arm compares are the same digest
    counts: cases=10 passed=7 failed=3 errored=0 skipped=0 unknown=0 => not green

  - 判什么：握着形态权重时画面跟着变。期望顶点流摘要变；实际与不握时逐位相同（求值没读那一格）。
  - 判什么：落笔之后画面是握着那个数时的画面。期望两边摘要相同；实际落笔那一臂读到的是没变的摘要
    （"+"那一行是断言差值的原始输出）。
  - 判什么：反证那一台判据的前提（两份摘要必须不同）。实际两份相同，于是它拒绝在空转上给绿。

二、红（产品级反证：把写回缝绕过，`MMDM_EDIT_BYPASS=direct-write`）：

    $ MMDM_EDIT_BYPASS=direct-write mise run test --no-build --pattern 'test_257*' -j 3
    [RESULT] passed 4, failed 6, errored 0, skipped 0
    [FAIL] ...test_the_return_writes_the_key_and_undo_takes_it_back: AssertionError: False is not true : the Return was
      refused: "key pose ... was refused:the edit data CHANGED after the write-back, and someone bypassed the only
      write-back seam to do it ($MMDM_EDIT_BYPASS=direct-write): expected the operator 'motion_set_morph_key' to be the
      one that writes ..., actual = the Motion was written directly without it."
    counts: cases=10 passed=4 failed=6 errored=0 skipped=0 unknown=0 => not green

  - 判什么：这一次形态写是不是经算子落下的。期望走 `motion_set_morph_key`；实际被绕过，答案点名它、`ok=0`。

三、绿（`mise run build` 之后）：

    $ mise run test --no-build --pattern 'test_256*|test_257*' -j 3
    [RESULT] passed 15, failed 0, errored 0, skipped 0
    counts: cases=15 passed=15 failed=0 errored=0 skipped=0 unknown=0 => green

    相邻面（撤销、关键帧、工程、导出、写回、行模型、摘要、会话动作、API 文档、能力表）：
    $ mise run test --no-build --pattern 'test_17_undo*|test_18_keyframing*|test_20_project_file*|test_63_export*|test_33_write_back*|test_190*|test_191*|test_121*|test_124*|test_127*|test_132*|test_84_api*' -j 3
    counts: cases=114 passed=114 failed=0 errored=0 skipped=0 unknown=0 => green
    $ mise run test --no-build --pattern 'test_201*|test_203*|test_210*|test_247*|test_250*|test_252*|test_197*|test_202*|test_16_selection*' -j 3
    counts: cases=74 passed=74 failed=0 errored=0 skipped=0 unknown=0 => green

### 判不了什么

- 哪一种形态被拖了会真的改变画面由 14 的那一格（逐形态）回答；本模块只用一条顶点型形态，材质 / UV / 翻转 / 脉冲
  四类不判。
- 形态没有插值曲线，所以不判"键间的缓动"。
- 面板上那一排滑块与形态表本身不在本票：本票交付的是它背后那条写路径与会话门 `edit_morph`（脚本、端口、窗口
  三个面都通），滑块是 14 的形态表与 13 的行那两笔的消费者。

### 越界与跨票

- 没有越界改 13 / 14 的文件：形态行的选中与删除（13）与"逐形态会不会改变画面"（14）都没碰，行模型那一句
  "本层没有形态求值支持"也照旧（那是 14 要换的断言）。
- 顺带改了 `src/session/app_session.h` 里一句注释：它写着 "（ADR 0026）"，命中了 pre-commit 的源码卫生检查，
  我去掉了那半句、意思没变（那个文件本来就在本票的改动里）。
