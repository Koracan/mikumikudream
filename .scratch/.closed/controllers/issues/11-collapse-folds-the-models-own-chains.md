# 11: 折叠折得动模型自带的那一半（IK 开关的写入者）

**What to build:** 会话里缺一个写 `motion.ik_tracks`（每帧每根 IK 骨的开关记录）的写入者。有了它，
`collapse_controllers` 才能折模型自带 IK 驱动的那一半：在折叠的帧上把那条 IK 关掉、在区间之后那一帧把它按源动作恢复，
于是纯 FK 重放不再被消费者重解。

**为什么这不是可选项：** 今天 `motion_edit` 的 IK 守卫（正确地）拒绝在 IK 开着的链上写 FK 旋转键——消费者会重解。
而真实动作几乎都在动 `左足ＩＫ`，于是「交付之前的一切变成纯 FK」在最常见的资产上直接按名拒绝。票 07 只折得动
`source=controller` 那一半（生成的链），派生的那一半是空的。

**Blocked by:** 05, 07

**Status:** resolved

- [x] `motion_edit` 有一条写 IK 开关的唯一入口（名字自定），值按「帧 + 骨 + 开关」落进 `Motion::ik_tracks`；
      同一个名字读得回来（读数报得出这一帧那根 IK 骨是开还是关）
- [x] `collapse_controllers` 在 IK 开着的那一帧上折派生链：链上的骨有 FK 键、那一帧的 IK 开关写成关、
      区间之后那一帧按源动作恢复；重放的姿态与折叠前所见一致（末端残差 ≤ 1e-4 m，产品自报）
- [x] 写入器进撤销账：撤销一次，链上骨键与 IK 开关键一起回来
- [x] 折两次的产物逐字节等于折一次
- [x] 工程往返：写过的 IK 开关随工程存、读回来逐格相同（`motion_to_json` 的 `ik_tracks` 那一支已经在）
- [x] 不碰模型自带的关节限位与迭代数（折叠只写骨键与开关，PMX 的东西一个字节不动）

## Comments

### 做了什么

写入者只有一处：`src/eval/motion_edit.{h,cpp}`。

```
IkSwitchReading read_ik_switch(model, bone, frame)      // bone_found / is_ik_bone / has_key / enabled
IkSwitchEditOutcome set_ik_switch(ctx, bone, frame, on) // 写 Motion::ik_tracks 的唯一入口
bool apply_ik_switch_restore(scene, IkSwitchRestore, err) // 撤销/重做那一笔落下去
IkSwitchConcession ik_switch_concession(frame, on_at_frame, on_at_restore) // 折叠的语义，唯一一份
BoneIndex ik_bone_driving(skeleton, sampled, bone)      // 这一帧这条骨上的旋转键被哪条模型自带 IK 盖掉
```

- `set_ik_switch` 的规矩：名字不是这份模型的骨 / 那根骨不带 IK / 帧在 `[0, max_frame]` 之外 / 同一帧已有两条记录
  → 按名拒绝，一处不写；已有记录就换值（值一样 = `changed=false`，不落 delta，不动一个字节）；没有就建轨道
  （`track_created`），键**按帧序插**（工程文件按这个顺序写盘，「折两次 = 折一次」的字节才等得起来）。
- `ik_switch_concession` 就是 CLI 那条路原来写死的那套语义：折叠那一帧关掉、区间之后（`frame + 1`）那一帧按
  源动作恢复；源动作在折叠帧上已经关着时什么也不写。`collapse_operator.cpp` 的 `concede_frame_ik` 现在读它、
  会话折叠也读它（两处都不再自己算 `frame + 1` 与恢复值），行为不变（CLI 的 IK 段逐字节同前）。
- 折叠的用法（`timeline_collapse.cpp`）：每帧先算出「这一帧要写的那几根骨被哪几条模型自带 IK 盖着」——
  问的是**守卫自己那一处判定**（`ik_bone_driving`），不是另抄一份「哪条 IK 碰这条链」；盖着的那些在这一帧关掉，
  区间之后按源动作恢复。开关写在骨键之前（写入者在同一帧问的是这份动作自己的 IK 状态），三笔（开关、骨键、
  控制器键）同一个 `EditGesture`。
- 撤销那一档是新的：`EditDeltaKind::IkSwitch` + `IkSwitchDelta`（`src/operators/interaction_context.h`，
  `EditDelta` 只住那里）+ `IkSwitchRestore`；`timeline_edit.cpp` 的 undo 循环加一个分支，`undo.cpp` 加它的文本。
- 报告与日志：`ControllerFoldReport` 加 `ik_switches` / `ik_bones` 两格，折叠那行 INFO 现在报「写了几条开关、
  在哪几根骨上」。
- `Motion::empty()` **已经**算上 `ik_tracks`（`src/core/scene.h`），所以一条开关记录本来就让动作不空；
  照票 04 那条判据给了同形的一条（`AnOnlySwitchMotionIsNotEmptyTest`），把它钉住。
- 折叠帧就是动作最后一帧时不写恢复记录（日志点名）：那一帧之后没有源动作可恢复，而写一条区间外的记录会把动作
  撑长一帧（`max_frame` 是派生的）。CLI 那条路照旧写（它的帧是文件记录，不是会话那条派生的区间），行为不变。

## 派生那一半为什么原来被守卫挡住、这次凭什么放行

守卫读的是**这份动作自己的** `ik_tracks`：折叠帧上那条 IK 开着 → `ik_local_owner` 说这条骨的局部旋转由 IK 解出来
→ 拒绝写旋转键（消费者会重解，票 19 在同一个样机上量过 31/31 帧、最差 0.79 MMD units）。这次能放行，是因为同一份
动作在同一帧上多了一条「这条 IK 关掉」的记录：消费者拿到的这一帧 IK 不参与，链上的姿态就是那些 FK 键本身——正是
守卫要保护的那个性质。守卫**没有放宽一个字符**：它仍然只看 `ik_tracks` 的采样值，没有第二处来源，也没有「有折叠
标记就放行」那一类口子。会话的干跑（影子场景）也照旧先过一遍守卫，所以「不留半份折叠」这条没变。

### 在哪被判

`tests/test_245_the_fold_writes_the_models_own_ik_switch.py`（24 例，全绿；`-j 7` 一条 module 一个 block）。
样机是 `assets/fixtures/single-leg-ik.pmx` + `single-leg-ik.vmd`：它自己的 IK 段是 **0 关 / 15 开 / 30 关**，
`左足ＩＫ` 只在 0/30 上有键——所以「IK 开着、又带着键」的那一帧由判据先抓：`set_controller_value(左足ＩＫ, 22, 0.3,-0.3,0)`。

一、`TheSwitchIsWrittenAndReadBackTest`：折叠之后工程里 `ik_tracks` 那条轨道是
`{0:关, 15:开, 22:关, 23:开, 30:关}`——折叠帧写成关、区间之后按源动作恢复、源动作自己那三条一格没动；
「开还是关」由判据按 VMD 的 IK 段规范自己读（最近一条不晚于该帧的记录）。反证：把那一条改成「开」再读回来，
读回来就是「开」（读的不是常量）。
二、`TheModelsOwnChainFoldsIntoPlainFkTest`：折叠前在 22 帧上给 `左ひざ` 写旋转键被守卫按名拒绝（正控：那一帧 IK 真开着）；
折叠后链上两节（`左足`、`左ひざ`）都有 22 帧的键、开关记录是关、链末端落在 `左足ＩＫ` 自己的世界位置上
（目标 `[0.800000012, 0.449999988, 0]`，落点 `[0.800003409, 0.449996471, 1.19e-07]`，误差 4.9e-6，判据自己算几何；
折叠前那一帧所见与重放的差是 2.4e-4——那是求值器自己那条 IK 的收敛残差，判据不拿它当判词，只打出来）。
「不再被重解」判的是行为：折叠之后再动 `左足ＩＫ` 的键，折叠帧的链末端一动都不动（0），区间之后那一帧照旧跟着动
（0.354）——恢复写对了才成立。反证：把折叠写下的肘键换成静置，链末端离开目标 0.526。
三、`OneUndoPutsTheBoneKeysAndTheSwitchBackTest`：撤销一次，工程逐字节回到折叠之前（5061 → 6378 → 5061 字节），
开关记录与骨键都不在了，光标回到原位（3 → 2）。反证：只让骨键回来的那份工程是 4626 字节，不同于折叠之前。
四、`FoldingTwiceIsFoldingOnceTest`：第二次折叠说 `0 of 3`、不落账、工程字节与自报的动作 sha256 都相同。
反证：把折叠帧那一条开关翻成「开」就是另一份字节。
五、`TheSwitchTravelsWithTheProjectTest`：折叠后的工程换一个会话读进来再存，逐字节相同、开关逐格相同；
反证：把一条记录挪到别的帧，读回来就是挪过的那一帧。
六、`TheFoldWritesOnlyBoneKeysAndSwitchesTest`：PMX 的 sha256 不变；工程里 `ik_graph`（`iterations=40`、
`link.1.limit=on` 那份文本与它的 sha256）逐字节不变；整份工程的叶子级差异 75 条全落在 `motion.bone_tracks` 与
`motion.ik_tracks` 里，别处 0 条。反证：把图文本的迭代数改一格（sha256 一并改），工程读回来后那张图就不同了。
一（同一条语义）另有一处：`BothPathsWriteTheSameSwitchTest` 用命令行 `ik_graph_from_model` + `motion_set_key` +
`collapse --pmx_ik_fold off` 折同一份动作，从交付的 VMD 的 IK 段读出来 `{0:关, 15:开, 22:关, 23:开, 30:关}`，
与会话写进工程的那一份逐格相同。
`AnOnlySwitchMotionIsNotEmptyTest`：只带一条开关记录的动作 `controller_motion_empty=false`，把那条记录删掉是 `true`。

### 先红后绿（三种坏法各一次，原始读数）

1. **IK 开关没写**（`blocking` 恒空 = 没有写入者时的那份行为）：`collapse_controllers` 在 22 帧上按名拒绝——
   `the fold would have to write a key on '左足' (index 1) at frame 22 and the one write point refuses it:
   motion_set_key: refusing to write a key on '左足' ... which THIS motion has SWITCHED ON at frame 22 ... a consumer
   RE-SOLVES it with ITS OWN solver`；判据点的是「期望折叠写成键并关掉这一帧、实际拿到按名拒绝」。8 failed / 12 errored。
2. **撤销只回来骨键**（开关那一笔不记 journal）：`undoing the fold did not put the project back byte for byte
   (5061 -> 5266 bytes): the bone keys and the IK switch keys are one transaction` —— 只有这一条红。
3. **折两次两份答案**（跳过条件读成下一帧的状态，于是折过的帧被再折一次）：
   `folding twice is not folding once: the project is 6378 bytes after one fold and 6375 after two`
   （写下去的解在最后几位数字上不同）与 `the second fold landed an undo step: 3 -> 4` —— 两条红。

收尾读数（提交之后的树上真跑）：见下面「跑法与读数」。

### 判不了什么

- 「唯一入口」是代码结构，判据判不到源码；判到的是它的三个产品面：写进去/读回来（工程里的 `ik_tracks`、
  并且守卫在折叠帧上放行、在区间之后拒绝）、两条路（CLI 的 VMD IK 段与会话的工程）逐格相同、
  以及「折叠帧上这条 IK 不再驱动任何骨」（动 IK 骨的键，折叠帧的链末端不动）。
- 写入者自己的拒绝词（不是 IK 的骨、区间外、同一帧两条记录）今天没有会话行，脚本走不到它们，**没有判据**；
  它们只由实现自己覆盖。
- 「折两次 = 折一次」的字节相等按构造成立：折叠只在开关开着的地方动手、动手就把那条关掉，第二次一处都不碰。
  让它红的是「第二次又去解了一遍」（注入 3）；字节比较本身的反证是把折叠帧的开关翻成「开」。
- 交付的 VMD（`export_baked_vmd`）不携带这些开关：bake 照旧只写一条 0 帧的 off（老行为），所以判据读的是
  工程文件里的 `motion.ik_tracks` 与命令行 `collapse` 写出的 VMD 的 IK 段，不是交付面。
- 「折叠帧就是最后一帧时不写恢复记录」这一支没有判据造这种现场（样机抓的 22 不在末尾）。
- 恢复记录落在区间之后那一帧的**值**只有一个来源（源动作），但「源动作在那一帧是开还是关」在样机上恒为开；
  「恢复成关」这一支（源动作在下一帧本来关着）只有实现自己的分支，没有单独的样机。

### 留了什么旧账 / 给后面票的契约

- 边界之外只碰了一处：`src/operators/interaction_context.h`（`EditDeltaKind::IkSwitch`、`IkSwitchDelta`、
  `EditDelta::ik_switch`）——`EditDelta` 只住那里，没有它这一档无处可加。
- `session_decls.{h,cpp}` / `session_rows.{h,cpp}` / `app_session*.cpp` 一行没动（这票不需要新的会话行）。
  `timeline.h` 只给 `ControllerFoldReport` 加了两格（`ik_switches`、`ik_bones`），没有重排既有声明；
  `undo.*` 只加了这一档的文本；`timeline_edit.cpp` 的 undo 循环在 `ControllerKeys` 那一支之后加了一个分支。
- 骨键的插入顺序仍是 append（票 07 的旧账）：`左足ＩＫ` 在 22 帧上的那个键排在 0/30 之后；开关记录按帧序插。
- 给 06 / 08 的契约：「在某一帧把一条模型自带 IK 关掉/打开」的写入只有 `set_ik_switch` 一处，一次调用一笔
  `IkSwitchDelta`，撤销一次回来；要长出手势也落它，不要再写第二个写入点。
- 想读「这一帧那条 IK 开不开」的唯一读法是 `read_ik_switch`（或 `ik_switch_on` 的采样，两者同一份采样）。

### 跑法与读数

- `mise run build` → 绿。
- `mise run test --pattern 'test_245*' --no-build -j 7` → `passed 24, failed 0, errored 0, skipped 0, unknown 0`。
- 相邻模块 `--pattern 'test_245*|test_244*|test_242*|test_241*|test_240*|test_237*|test_193*|test_20_project*|test_19_*|test_10_*|test_08b*|test_41_*|test_40_*|test_03_motion*'`
  → 202 passed / 0 failed。
- 整档快档（收尾那一次，真跑一次，`--no-build -j 7`，跑在提交之后、`dirty=no` 的树上）：
  `counts: cases=1796 passed=1796 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261026T221412Z-fast-j7.txt`，`@6bf7c3dc`，exe-sha256=f236b363…，stale=no）。这一趟之后
  树里只多了这一段 `docs:` 的话，`src/` 与 `tests/` 一个字节没动。
- 同一份整档快档在更早的 `@0082a941` 上也跑过一次，同样 1796/1796 绿
  （`build/test-results/20261026T220621Z-fast-j7.txt`）。
